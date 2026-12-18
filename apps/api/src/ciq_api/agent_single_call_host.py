"""Inactive original-owner host coordination, with separate trusted admission.

No allocator, consent issuer, credential delivery, installed admission or service
entry is supplied. Integrators must externally bound every authority, allocation
and filesystem/kernel operation. An in-process deadline cannot preempt a blocked
allocator. Neither this adapter nor a retained recovery assessment grants consent.
"""

from typing import Literal, Protocol

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_role import NativeInvocation, OwnedSingleCallRole
from ciq_api.agent_single_call_supervisor import ROLES, Observation, Role

ERROR = "single_call_host_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


class HostAuthority(Protocol):
    """Trusted installed implementation only; never HTTP/IPC supplied authority.

    admit() freshly verifies current consent for the exact pin, exclusive host
    lease, matching protected private plans/credentials, immutable installed
    identities/containment and original history provenance. 'fresh' means this
    original host attempt, not a ready row found in a restored backup. It must
    tolerate the legal ready -> issued -> observed progression without treating
    recovered evidence as permission. Missing/uncertain evidence returns denied;
    any restored host returns recovery regardless of the recovery assessment.
    No implementation of those checks is supplied by this protocol.
    """

    def admit(self, pin: ReviewedCallPin) -> Literal["fresh", "recovery", "denied"]: ...


class NativeAllocator(Protocol):
    """Exclusive, externally bounded allocator; no numeric PID cleanup authority.

    Use only invocation.argv/pass_fds and supplied separate output writers, null
    stdin, cwd=/, env={LANG:C.UTF-8}, close other FDs and a new session. Return
    exactly True only after unambiguous allocation; false/exception is uncertain.
    Retain independent supervision of the allocator, loader and privileged
    waiter. Return must not imply START, readiness, EOF, reaping or group cleanup.
    The caller already retained its original role owner before this handoff.
    """

    def allocate(self, role: Role, invocation: NativeInvocation) -> bool: ...


class PreparedSingleCallHost:
    """One original role sequence; revocation/recovery/fault permanently fences it.

    A trusted entry must retain this object before calling SingleCallSupervisor,
    then close it in finally. Calls require serialized exclusive host ownership.
    Dependencies are trusted code, not interchangeable untrusted adapters. This
    implements coordination but is not a complete production PreparedHost until
    installed authority, allocation bounds and independent recovery enforcement
    are implemented and admitted. No product/service entry selects it.
    """

    def __init__(self, pin: ReviewedCallPin, authority: HostAuthority, allocator: NativeAllocator,
                 *, attempt=None, receipt_history=None):
        try:
            require(type(pin) is ReviewedCallPin)
            self._pin = ReviewedCallPin.model_validate(
                pin.model_dump(mode="python", warnings=False))
            require(self._pin.protocol == "prepared-single-provider-call-v2")
        except Exception:
            raise ValueError(ERROR) from None
        if attempt is not None:
            from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
            require(type(attempt) is OwnedSingleCallBoundary and attempt.check())
        self._attempt = attempt
        if receipt_history is not None:
            from ciq_api.agent_single_call_history_bridge import OwnedReceiptHistoryBridge
            require(type(receipt_history) is OwnedReceiptHistoryBridge and attempt is not None)
        self._receipt_history = receipt_history  # Borrowed; session closes AFTER role retirement.
        self._authority, self._allocator = authority, allocator
        self._owners: dict[Role, OwnedSingleCallRole] = {}
        self._fenced = self._closed = False

    def check(self):
        if self._fenced or self._closed:
            return False
        try:
            require(self._attempt is None or self._attempt.check())
            admitted = self._authority.admit(self._pin)
            require(type(admitted) is str and admitted == "fresh")
            return True
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            return False

    def quiescent(self, role: Role):
        require(type(role) is str and role in ROLES and not self._closed)
        owner = self._owners.get(role)
        return owner is None or owner.quiescent()

    def _admission_checkpoint(self, sample):
        require(self.check())
        if sample is not None:
            sample()

    def start(self, role: Role, *, sample=None):
        try:
            require(type(role) is str and len(self._owners) < len(ROLES)
                    and role == ROLES[len(self._owners)])
            self._admission_checkpoint(sample)
            owner = OwnedSingleCallRole(
                role, provider_pin=self._pin if role == "provider" else None,
                **({"attempt": self._attempt} if self._attempt is not None else {}))
            self._owners[role] = owner  # Cleanup ownership BEFORE prepare or allocation.
            owner.prepare()
            self._admission_checkpoint(sample)
            invocation = owner.offer()
            confirmed = False
            try:
                # No re-offer, adoption or retry after an uncertain allocator ACK.
                confirmed = self._allocator.allocate(role, invocation) is True
            finally:
                owner.allocation_finished(confirmed=confirmed)
            require(confirmed)
            self._admission_checkpoint(sample)
            # The original launch owner validates credentials and its pidfd. A
            # successful allocator return is never used as process identity.
            require(owner.receive_bounded())
            if sample is not None:
                sample()
            self._admission_checkpoint(sample)  # Fresh fence immediately BEFORE native START.
            owner.authorize()
            self._admission_checkpoint(sample)
            return owner.incarnation
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def observe(self, role: Role):
        return self.observe_roles((role,))[0]

    def observe_roles(self, roles: tuple[Role, ...], *, sample=None):
        """Read original peer state in one freshly admitted, serialized sample."""
        try:
            require(type(roles) is tuple and 0 < len(roles) <= len(ROLES)
                    and all(type(role) is str and role in self._owners for role in roles)
                    and len(set(roles)) == len(roles))
            self._admission_checkpoint(sample)
            if self._receipt_history is not None:
                # Serialized with every host/authority call. Receipt blocks on
                # this independent COMMIT before allowing custody/provider I/O.
                self._receipt_history.poll(self._owners.get("receipt"))
                if sample is not None:
                    sample()
            values = tuple(self._owners[role].observe() for role in roles)
            if sample is not None:
                sample()
            self._admission_checkpoint(sample)
            # A zero-exit waiter remains pending until both EOFs and original
            # group emptiness. A nonzero exit is never disguised as pending.
            observations = []
            for value in values:
                running = value.waiter.running or (
                    value.waiter.exit_code == 0 and not value.completed
                )
                observations.append(Observation(value.incarnation, running,
                                                None if running else value.waiter.exit_code,
                                                value.output.stdout, value.output.stderr))
            return tuple(observations)
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def stop(self, role: Role):
        # Cleanup remains available after consent/lease/admission failure. No
        # authority callback is allowed to withhold retirement of owned work.
        self._fenced = True
        require(type(role) is str and role in ROLES and not self._closed)
        owner = self._owners.get(role)
        return owner is None or owner.stop()

    def close(self):
        """Attempt every original stop/quiet/close, even after cancellation.

        Returns false for unconfirmed cleanup and retains all paths/evidence.
        Releases descriptors only after attempting original-owner retirement;
        release alone never turns uncertainty into confirmed cleanup.
        """
        if self._closed:
            return False  # Released handles cannot provide a fresh confirmation.
        self._fenced = True
        clean, interrupted = True, None
        try:
            for role, owner in reversed(tuple(self._owners.items())):
                try:
                    stopped = self.stop(role) is True
                    quiet = self.quiescent(role) is True
                    clean = stopped and quiet and clean
                except BaseException as error:
                    clean = False
                    if not isinstance(error, Exception) and interrupted is None:
                        interrupted = error
                finally:
                    try:
                        owner.close()
                    except BaseException as error:
                        clean = False
                        if not isinstance(error, Exception) and interrupted is None:
                            interrupted = error
        finally:
            self._closed = True
        if interrupted is not None:
            raise interrupted
        return clean
