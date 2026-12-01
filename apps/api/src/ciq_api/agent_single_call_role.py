"""Join original cgroup/gate/output ownership, without allocation or admission.

A trusted host retains this owner before prepare/creation. It must independently
verify current consent, lease, private plans/history and immutable installation,
and externally bound every operation including its allocator. No entry point,
process creation, service/route wiring, retry or cleanup by PID/name exists here.
"""

import math
from contextlib import suppress
from dataclasses import dataclass, field
from time import monotonic, sleep
from uuid import uuid4

from ciq_api.agent_single_call_cgroup import OwnedSingleCallCgroup
from ciq_api.agent_single_call_launch import OwnedSingleCallLaunch, WaiterStatus
from ciq_api.agent_single_call_output import CapturedOutput, OwnedSingleCallOutput
from ciq_api.agent_single_call_supervisor import READY

ERROR = "single_call_role_unavailable"
BINARY = "/opt/cashlessiq-agent/native/single-call-launch"


def require(value):
    if not value:
        raise ValueError(ERROR)


@dataclass(frozen=True)
class NativeInvocation:
    # Private in-process handoff only. Never serialize or accept one over IPC.
    argv: tuple[str, ...] = field(repr=False)
    pass_fds: tuple[int, int] = field(repr=False)
    stdout: int = field(repr=False)
    stderr: int = field(repr=False)


@dataclass(frozen=True)
class RoleObservation:
    incarnation: str
    waiter: WaiterStatus
    output: CapturedOutput
    quiescent: bool

    @property
    def completed(self):
        return (self.waiter == WaiterStatus(False, 0) and self.output.drained
                and self.quiescent)


class OwnedSingleCallRole:
    """One role: prepare -> offer -> allocation_finished -> receive -> authorize.

    The allocator must use the fixed argv, original pass_fds, null stdin, separate
    supplied output writers, close all other FDs, cwd=/ and env={LANG:C.UTF-8}.
    It must call allocation_finished in finally, reporting False for any uncertain
    allocation outcome. That permanently denies START even if the original pidfd
    is later recovered. Allocator return is not readiness or cleanup evidence.

    Calls are serialized under the host's exclusive lease. stop() always tries
    original group cleanup and original waiter collection, even after faults.
    Missing/uncertain ownership quarantines; close() alone proves no cleanup.
    """

    def __init__(self, role, *, provider_pin=None, attempt=None):
        require(type(role) is str and role in READY)
        try:
            if role == "provider":
                from ciq_api.agent_single_call_journal import ReviewedCallPin
                require(type(provider_pin) is ReviewedCallPin)
                provider_pin = ReviewedCallPin.model_validate(
                    provider_pin.model_dump(mode="python", warnings=False))
                require(provider_pin.protocol == "prepared-single-provider-call-v2")
            else:
                require(provider_pin is None)
        except Exception:
            raise ValueError(ERROR) from None
        self._role, self._pin = role, provider_pin
        self._incarnation = uuid4().hex
        # Retain all owners before anything can allocate resources/processes.
        self._group = (OwnedSingleCallCgroup(role) if attempt is None else
                       OwnedSingleCallCgroup(role, attempt=attempt))
        self._launch = OwnedSingleCallLaunch()
        self._output = OwnedSingleCallOutput(role)
        self._used = self._prepared = self._offered = self._finished = False
        self._output_offered = self._gate_offered = self._confirmed = False
        self._authorized = self._failed = self._stopping = self._clean = self._closed = False
        self._collected = None

    @property
    def incarnation(self):
        return self._incarnation

    @property
    def collected_status(self):
        return self._collected

    def prepare(self):
        require(not self._used and not self._closed)
        self._used = True
        try:
            self._group.prepare()
            self._output.prepare()
            self._launch.prepare()
            self._prepared = True
        except BaseException as error:
            self._failed = True
            if isinstance(error, Exception):
                raise ValueError(ERROR) from None
            raise

    def offer(self):
        require(self._prepared and not self._offered and not self._failed
                and not self._stopping and not self._closed)
        self._offered = True
        try:
            group = self._group.take_descriptor()
            self._output_offered = True
            output, diagnostic = self._output.take_writers()
            self._gate_offered = True
            gate = self._launch.take_descriptor()
            return NativeInvocation((BINARY, self._role, str(group), str(gate)),
                                    (group, gate), output, diagnostic)
        except BaseException as error:
            self._failed = True
            if isinstance(error, Exception):
                raise ValueError(ERROR) from None
            raise

    def allocation_finished(self, *, confirmed):
        require(self._offered and not self._finished and not self._closed)
        self._finished = True  # Consume before any close can be uncertain.
        valid = type(confirmed) is bool and confirmed
        interrupted = None
        for offered, release in ((self._gate_offered, self._launch.release_descriptor),
                                 (self._output_offered, self._output.release_writers)):
            if offered:
                try:
                    release()
                except BaseException as error:
                    valid = False
                    if not isinstance(error, Exception) and interrupted is None:
                        interrupted = error
        self._confirmed = bool(valid) and not self._failed
        self._failed = not self._confirmed
        if interrupted is not None:
            raise interrupted
        require(self._confirmed or confirmed is False)

    def receive(self):
        # Recovery remains available after a lost allocation acknowledgment.
        require(self._finished and not self._closed and not self._stopping)
        return self._launch.receive()

    def receive_bounded(self):
        """Poll only the original gate, with the fixed one-second clock bound.

        Individual kernel calls still require the trusted host's external bound.
        A false result never permits allocation or authorization to be repeated.
        """
        return self._poll(self.receive)

    def authorize(self):
        require(self._confirmed and not self._authorized and not self._failed
                and not self._stopping and not self._closed)
        self._authorized = True
        try:
            require(self._group.resource_limited() and self._group.quiescent())
            self._launch.authorize(provider_pin=self._pin)
        except BaseException as error:
            self._failed = True
            if isinstance(error, Exception):
                raise ValueError(ERROR) from None
            raise

    def observe(self):
        require(self._authorized and not self._failed and not self._stopping and not self._closed)
        try:
            require(self._group.resource_limited())
            status = self._launch.observe()
            output = self._output.observe()
            quiet = self._group.quiescent()
            # Preserve separate waiter/EOF/group evidence. Exited does not mean
            # drained, and a marker alone never proves application completion.
            return RoleObservation(self._incarnation, status, output, quiet)
        except BaseException as error:
            self._failed = True
            if isinstance(error, Exception):
                raise ValueError(ERROR) from None
            raise

    def quiescent(self):
        """Fresh original-group observation, including after a fenced start."""
        require(not self._closed)
        return self._group.quiescent()

    def receipt_member(self, pid):
        """Check a live kernel peer in the original, already STARTed receipt role."""
        require(self._role == "receipt" and self._authorized and not self._failed
                and not self._stopping and not self._closed)
        return self._group.sole_member(pid)

    @staticmethod
    def _poll(predicate):
        origin = previous = monotonic()
        require(type(origin) in (int, float) and math.isfinite(origin))
        for _ in range(51):
            now = monotonic()
            require(type(now) in (int, float) and math.isfinite(now)
                    and previous <= now and now - origin <= 1.0)
            previous = now
            if predicate():
                final = monotonic()
                require(type(final) in (int, float) and math.isfinite(final)
                        and now <= final and final - origin <= 1.0)
                return True
            sleep(0.02)
        return False

    def stop(self):
        require(not self._closed)
        if self._stopping:
            return self._clean and self._group.quiescent()
        self._stopping = True
        clean, interrupted = False, None
        # No replacement handles, process-name/PID fallback or second kill.
        try:
            if self._offered and not self._finished:
                self.allocation_finished(confirmed=False)
            if self._finished:
                # An exited original pidfd may still be collectible.
                with suppress(Exception):
                    self._poll(self._launch.receive)
            self._launch.disconnect()
        except BaseException as error:
            if not isinstance(error, Exception):
                interrupted = error
        try:
            quiet = self._group.stop() is True and self._group.quiescent() is True
            if quiet:
                if not self._offered:
                    clean = True  # No invocation was handed to an allocator.
                else:
                    if self._launch.observe().running:
                        self._launch.terminate()  # Only AFTER original group retirement.
                    require(self._poll(lambda: not self._launch.observe().running))
                    self._collected = self._launch.reap()
                    clean = not self._collected.running and self._group.quiescent() is True
        except BaseException as error:
            if not isinstance(error, Exception) and interrupted is None:
                interrupted = error
        self._clean = clean
        if interrupted is not None:
            raise interrupted
        return clean

    def close(self):
        self._closed = True
        # All owners are attempted even if a descriptor close fails. These
        # releases never delete group names, plans, journals or retained evidence.
        try:
            self._launch.close()
        finally:
            try:
                self._output.close()
            finally:
                self._group.close()
