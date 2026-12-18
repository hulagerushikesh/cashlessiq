"""Inactive assembled host ownership; no entry, issuer, provisioner or allocator.

The trusted authority must independently establish current consent, latest original
history, release/OS provenance, writer exclusion and effective policy. A restored
host is recovery even with matching retained history. This composition enforces
that decision locally; it does not implement the independent off-host authority.
Every dependency and OS call requires external bounds and serialized custody.
"""

import os
from threading import Lock

from pydantic import SecretStr

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_https_transport import PinnedSinglePostHTTPS
from ciq_api.agent_single_call_authority import ClaimedSingleCallAuthority
from ciq_api.agent_single_call_host import NativeAllocator, PreparedSingleCallHost
from ciq_api.agent_single_call_inputs import DeliveredSingleCallInputs
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_lease import OwnedSingleCallHostLease
from ciq_api.agent_single_call_runner import SingleCallPlan
from ciq_api.agent_single_call_runtime import OwnedSingleCallRuntime, RuntimeHostAuthority
from ciq_api.agent_single_call_supervisor import SingleCallSupervisor, SupervisionResult

ERROR = "single_call_session_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


class _ComposedAuthority:
    """Bracket all original local proofs with current independent authority.

    The exact witnessed owner retains the remote transaction's consent locks
    during the local proof and requires outside completion afterward. Other
    owners keep their original two independent before/after checks.
    """

    def __init__(self, session, *owners):
        self._session, self._owners = session, owners

    def admit(self, pin):
        try:
            def local_proof():
                for owner in self._owners:
                    owner._check_local(pin)

            require(self._session.admit_bracketed(pin, local_proof) == "fresh")
            return "fresh"
        except BaseException as error:
            remember_refusal(error)
            self._session._fenced = True
            if not isinstance(error, Exception):
                raise
            return "denied"


class OwnedSingleCallSession:
    """One assembly/run, with original owners retired from inner to outer.

    Runtime -> lease -> inputs -> host. Retirement reverses that order even on
    preparation failure/cancellation. No retry, adoption, path removal or repair.
    Any observed denied/recovery/invalid authority permanently fences this
    original session, including during preparation, before acquiring outer files.
    The creator process alone may run/check/retire this instance; forked copies
    must exit without using it. A fresh Python object is not new external consent.
    """

    def __init__(self):
        self._pin = self._authority = self._pid = self._host = self._attempt = None
        self._owned = []
        self._lock, self._used = Lock(), False
        self._ready = self._fenced = self._closed = False
        self._failure_site = None

    @classmethod
    def prepare(cls, pin: ReviewedCallPin, authority: RuntimeHostAuthority,
                allocator: NativeAllocator, *, custody: SingleCallPlan, token: SecretStr,
                record: bytes, record_sha256: str, revision: str,
                wheel_manifest_sha256: str, native_manifest_sha256: str, attempt=None,
                receipt_history=None):
        session = cls()
        try:
            require(type(pin) is ReviewedCallPin)
            pin = ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))
            require(pin.protocol == "prepared-single-provider-call-v2")
            require(type(custody) is SingleCallPlan and type(token) is SecretStr)
            custody = SingleCallPlan.model_validate(
                custody.model_dump(mode="python", warnings=False))
            require(custody.pin == pin)
            PinnedSinglePostHTTPS(hostname=pin.hostname, address_ipv4=pin.address_ipv4,
                                  request_sha256=pin.request_sha256,
                                  token=token.get_secret_value())
            session._pin, session._authority, session._pid = pin, authority, os.getpid()
            if attempt is not None:
                from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
                require(type(attempt) is OwnedSingleCallBoundary and attempt.check())
            session._attempt = attempt
            require(session.admit(pin) == "fresh")  # BEFORE runtime reads or any publication.
            runtime = OwnedSingleCallRuntime.prepare(
                pin, session, record=record, record_sha256=record_sha256, revision=revision,
                wheel_manifest_sha256=wheel_manifest_sha256,
                native_manifest_sha256=native_manifest_sha256)
            session._owned.append(runtime)
            lease = OwnedSingleCallHostLease.acquire(pin, _ComposedAuthority(session, runtime))
            session._owned.append(lease)
            bridge = None
            if receipt_history is not None:
                from ciq_api.agent_single_call_history_bridge import OwnedReceiptHistoryBridge
                require(type(receipt_history) is dict and attempt is not None)
                bridge = OwnedReceiptHistoryBridge.prepare(pin, attempt=attempt, **receipt_history)
                session._owned.append(bridge)
            inputs = DeliveredSingleCallInputs.deliver(pin, custody, token,
                _ComposedAuthority(session, runtime, lease),
                **({"receipt_history": bridge.binding} if bridge is not None else {}))
            session._owned.append(inputs)
            host = PreparedSingleCallHost(
                pin, _ComposedAuthority(session, runtime, lease, inputs), allocator,
                **({"attempt": attempt} if attempt is not None else {}),
                **({"receipt_history": bridge} if bridge is not None else {}))
            session._host = host
            session._owned.append(host)
            require(host.check())
            session._ready = True
            return session
        except BaseException as error:
            try:
                session.close()
            except BaseException as cleanup_error:
                if isinstance(error, Exception) and not isinstance(cleanup_error, Exception):
                    raise
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def admit(self, pin):
        """Terminal original-process admission, beneath every assembled owner.

        Never interprets a recovery assessment, local ready row, digest or a
        previous fresh answer as current authority. The independent authority is
        sampled on every call, including the shared host's pre-START checks.
        """
        return self._admit(pin)

    def admit_bracketed(self, pin, local_proof):
        if (type(self._authority) is ClaimedSingleCallAuthority
                and self._authority.supports_bracketed_proof()):
            return self._admit(pin, local_proof)
        require(self.admit(pin) == "fresh")
        local_proof()
        return self.admit(pin)

    def _admit(self, pin, local_proof=None):
        if self._fenced or self._closed:
            return "denied"
        try:
            require(self._pid == os.getpid() and type(pin) is ReviewedCallPin and pin == self._pin)
            require(self._attempt is None or self._attempt.check())
            answer = (self._authority.admit(pin) if local_proof is None else
                      self._authority.admit_bracketed(pin, local_proof))
            require(type(answer) is str and answer == "fresh")
            return "fresh"
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            return "denied"

    @property
    def failure_site(self):
        return self._failure_site

    def run(self):
        """Consume once and always retire all owners; cleanup uncertainty wins.

        A published advisory may already exist if later cleanup fails. Returning
        quarantined does not retract it or grant another attempt. No returned
        value refunds/reissues units or modifies human review state.
        """
        # A fork can inherit a lock held by a vanished parent thread. Refuse
        # creator loss BEFORE attempting that inherited synchronization object.
        require(self._pid == os.getpid())
        with self._lock:
            require(self._ready and not self._used and not self._closed)
            self._used = True
        result, coordinator = None, SingleCallSupervisor(self._host)
        interrupted = None
        try:
            result = coordinator.run()
        except BaseException as error:
            remember_refusal(error)
            if not isinstance(error, Exception):
                interrupted = error
        finally:
            self._failure_site = coordinator.failure_site
            try:
                clean = self.close()
            except BaseException as error:
                clean = False
                if not isinstance(error, Exception) and interrupted is None:
                    interrupted = error
        if interrupted is not None:
            raise interrupted
        if not clean or result is None or not result.cleanup_confirmed:
            return SupervisionResult("quarantined", False)
        return result

    def close(self):
        """Attempt every retained owner; release runtime LAST, leave evidence.

        This cannot preempt a blocked kernel call. The independent root waiter
        and external bounds remain mandatory. No fresh authority check may stop
        cleanup; creator identity is checked to avoid use of inherited owners.
        """
        require(self._pid is None or self._pid == os.getpid())
        if self._closed:
            return False
        self._closed = self._fenced = True
        owners, self._owned = self._owned, []
        clean, interrupted = True, None
        for owner in reversed(owners):
            try:
                answer = owner.close()
                if owner is self._host:
                    clean = (answer is True) and clean
            except BaseException as error:
                clean = False
                if not isinstance(error, Exception) and interrupted is None:
                    interrupted = error
        if interrupted is not None:
            raise interrupted
        return clean
