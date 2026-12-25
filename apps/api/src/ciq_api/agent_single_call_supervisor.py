"""One original launch sequence for an independently prepared, exclusive host.

No entry point, process launcher, approval issuer, credential/history writer or
deployment wiring. The trusted host adapter must enforce bounded calls, exclusive
ownership, current consent, exact installed identities and whole-cgroup cleanup.
This coordinator cannot establish those properties from readiness messages.
"""

import math
import re
from dataclasses import dataclass, field
from threading import Lock
from time import monotonic, sleep, time
from typing import Literal, Protocol

from ciq_api.agent_coordinator_diagnostic import remember_late_start, remember_refusal

Role = Literal["receipt", "provider", "custody"]
ROLES: tuple[Role, ...] = ("receipt", "provider", "custody")
READY = {
    "receipt": b"single_call_receipt_ready\n",
    "provider": b"single_call_provider_ready\n",
    "custody": b"single_call_advisory_published\n",
}
STARTUP_SECONDS = 3.0
TOTAL_SECONDS = 30.0
MAX_GAP_SECONDS = 2.0
CLOCK_DRIFT_SECONDS = 1.0
ERROR = "single_call_supervision_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


@dataclass(frozen=True)
class Observation:
    incarnation: str
    running: bool
    exit_code: int | None
    stdout: bytes = field(repr=False)
    stderr: bytes = field(repr=False)


class PreparedHost(Protocol):
    """Trusted adapter, not an interface exposed to HTTP/IPC or untrusted code.

    check() freshly verifies the exclusive lease and previously staged consent,
    matching private plans, retained history and effective installed containment.
    Every method must be externally bounded. observe() returns cumulative output
    from only the original invocation, bounded to 128 bytes per stream. start()
    must transfer cleanup ownership BEFORE allocation, even if it raises. stop()
    kills/reaps the whole owned cgroup and verifies it empty, including after a
    partially acknowledged start. No method may restart/reset/remove authority.
    """

    def check(self) -> bool: ...
    def quiescent(self, role: Role) -> bool: ...
    def start(self, role: Role) -> str: ...
    def observe(self, role: Role) -> Observation: ...
    def stop(self, role: Role) -> bool: ...


@dataclass(frozen=True)
class SupervisionResult:
    outcome: Literal["published", "unavailable", "quarantined"]
    cleanup_confirmed: bool


class SingleCallSupervisor:
    """Consume once, require both original peers ready, finish all three, stop all.

    A second call never invokes the host, even after a preflight failure. A new
    object is not replay authority: independent SQL/history/host gates remain
    mandatory. Unavailable includes uncertain publication; it never grants retry.
    Clock checks fence delivery but cannot retract an already submitted request.
    """

    def __init__(self, host: PreparedHost):
        from ciq_api.agent_single_call_host import PreparedSingleCallHost

        self._host = host
        # Only the fixed original implementation establishes fresh admission
        # inside start/observe_roles. Generic adapters retain the supervisor's
        # before/after authority checks and original method contract.
        self._original_host = type(host) is PreparedSingleCallHost
        self._lock, self._used = Lock(), False
        self._owned: list[Role] = []
        self._incarnations: dict[Role, str] = {}
        self._outputs: dict[Role, bytes] = {}
        self._last = self._origin = None
        self._failure_site: tuple[str, int] | None = None

    @property
    def failure_site(self):
        """Public source coordinate before cleanup, never an authorization signal.

        A later waiter exit can be caused by cleanup rather than the first fault.
        Keep only this module's fixed function/line, without retaining exception
        objects, private host diagnostics, frame locals or traceback references.
        """
        return self._failure_site

    def _remember_failure(self, error):
        frame = error.__traceback__
        while frame is not None:
            code = frame.tb_frame.f_code
            if code.co_filename == __file__ and code.co_name != "require":
                self._failure_site = (code.co_name, frame.tb_lineno)
            frame = frame.tb_next

    def _sample(self):
        sample = (monotonic(), time())
        require(all(type(v) in (float, int) and math.isfinite(v) for v in sample))
        if self._last is not None:
            require(0 <= sample[0] - self._last[0] <= MAX_GAP_SECONDS
                    and sample[1] >= self._last[1])
            require(abs((sample[0] - self._origin[0])
                        - (sample[1] - self._origin[1])) <= CLOCK_DRIFT_SECONDS)
        else:
            self._origin = sample
        self._last = sample
        require(sample[0] - self._origin[0] < TOTAL_SECONDS)
        return sample[0]

    def _check(self):
        self._sample()
        require(self._host.check() is True)
        return self._sample()

    def _start(self, role):
        if self._original_host:
            self._sample()
        else:
            self._check()
        # Register the role BEFORE start: a lost start ACK can hide a live cgroup.
        self._owned.append(role)
        incarnation = (self._host.start(role, sample=self._sample) if self._original_host
                       else self._host.start(role))
        require(type(incarnation) is str and re.fullmatch(r"[a-f0-9]{32}", incarnation)
                and incarnation not in self._incarnations.values())
        self._incarnations[role] = incarnation
        if self._original_host:
            self._sample()
        else:
            self._check()

    def _observe(self, role, *, before_custody=False):
        self._check()
        observation = self._host.observe(role)
        self._check()
        return self._validate_observation(role, observation, before_custody=before_custody)

    def _observations(self, roles, *, before_custody=False):
        if not self._original_host:
            for role in roles:
                yield self._observe(role, before_custody=before_custody)
            return
        # One fresh host admission brackets the serialized group of original
        # observations (and its receipt-history poll). Clock/identity checks
        # and the independent issue/observe commits remain mandatory.
        selected = tuple(roles)
        self._sample()
        observations = self._host.observe_roles(selected, sample=self._sample)
        self._sample()
        require(type(observations) is tuple and len(observations) == len(selected))
        for role, observation in zip(selected, observations, strict=True):
            yield self._validate_observation(role, observation, before_custody=before_custody)

    def _validate_observation(self, role, observation, *, before_custody):
        require(type(observation) is Observation
                and observation.incarnation == self._incarnations[role]
                and type(observation.running) is bool
                and type(observation.stdout) is bytes and len(observation.stdout) <= 128
                and type(observation.stderr) is bytes and observation.stderr == b"")
        require(observation.stdout in (b"", READY[role]))
        require(observation.stdout.startswith(self._outputs.get(role, b"")))
        self._outputs[role] = observation.stdout
        if observation.running:
            require(observation.exit_code is None)
        else:
            require(not before_custody and type(observation.exit_code) is int
                    and observation.exit_code == 0 and observation.stdout == READY[role])
        return observation

    def _ready(self, role):
        started, checks = self._sample(), 0
        while True:
            # Earlier peers must remain ready and alive while the next starts.
            observations = self._observations(self._owned, before_custody=True)
            for previous in self._owned[:-1]:
                require(next(observations).stdout == READY[previous])
            observation = next(observations)
            elapsed, checks = self._sample() - started, checks + 1
            if elapsed >= STARTUP_SECONDS:
                remember_late_start(role, observation.stdout == READY[role], elapsed, checks)
            require(elapsed < STARTUP_SECONDS)
            if observation.stdout == READY[role]:
                return
            sleep(0.02)

    def _cleanup(self):
        clean = True
        # Cleanup must run even when clocks, authorization or the lease failed.
        # It must not delete files, clear failures, rotate credentials or rebind.
        for role in reversed(self._owned):
            try:
                stopped = self._host.stop(role) is True
                quiet = self._host.quiescent(role) is True
                clean = stopped and quiet and clean
            except BaseException:
                clean = False
        return clean

    def run(self):
        with self._lock:
            require(not self._used)
            self._used = True
        published = False
        interrupted = None
        try:
            self._check()
            for role in ROLES:
                require(self._host.quiescent(role) is True)
                if not self._original_host:
                    self._check()
            if self._original_host:
                self._check()
            for role in ("receipt", "provider"):
                self._start(role)
                self._ready(role)
            peers = ("receipt", "provider")
            for role, observation in zip(
                peers, self._observations(peers, before_custody=True), strict=True
            ):
                require(observation.stdout == READY[role])
            self._start("custody")
            while True:
                states = list(self._observations(ROLES))
                if all(not state.running for state in states):
                    self._check()
                    published = True
                    break
                sleep(0.02)
        except BaseException as error:
            remember_refusal(error)
            self._remember_failure(error)
            if not isinstance(error, Exception):
                interrupted = error
        finally:
            clean = self._cleanup()
        if interrupted is not None:
            # Preserve cancellation after attempting every owned cleanup.
            raise interrupted
        return SupervisionResult(
            "quarantined" if not clean else "published" if published else "unavailable", clean,
        )
