"""Once-only trusted coordinator entry; no route, discovery or host activation.

Selection, independent credential backend, platform authority and private material
must be accepted trusted root code. They are selected beneath the original
boundary, never loaded from argv/environment/backup or an application request.
The fixed installed launcher is a separate entry. Real off-host acceptance remains required.
"""

import os
from collections.abc import Callable
from dataclasses import dataclass
from threading import Lock

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_history_connection import HistoryConnectionProfile
from ciq_api.agent_history_gcs_witness import GCSWitnessProfile
from ciq_api.agent_history_issuer import HistoryCredentialGrant, HistoryCredentialRequest
from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_protected_session import ProtectedSingleCallSession
from ciq_api.agent_single_call_runtime import RuntimeHostAuthority
from ciq_api.agent_single_call_supervisor import SupervisionResult

ERROR = "single_call_coordinator_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


@dataclass(frozen=True, repr=False)
class SingleCallSelection:
    """Protected in-process selection, not serializable approval or a plugin.

    The selector returns borrowed immutable configuration and inert trusted
    callbacks only. Resource-owning preparation belongs to the protected session
    and private material is accessed only after confirmed independent claim.
    """

    pin: ReviewedCallPin
    history_profiles: tuple[
        HistoryConnectionProfile, HistoryConnectionProfile, HistoryConnectionProfile]
    witness_profile: GCSWitnessProfile
    history_ca_pem: bytes
    witness_ca_pem: bytes
    credential_source: Callable[[HistoryCredentialRequest], HistoryCredentialGrant]
    material_factory: Callable[..., dict]
    platform: RuntimeHostAuthority

    def arguments(self):
        require(callable(self.credential_source) and callable(self.material_factory)
                and callable(self.platform.admit))
        # No alternate allocator, acquired capsule, raw engine or boundary field.
        return {name: getattr(self, name) for name in self.__dataclass_fields__}


class SingleCallCoordinator:
    """Inert construction; original boundary FIRST, native/issuer path mandatory.

    run consumes once before invoking trusted selection. All preparation failure
    is conservatively quarantined; it cannot prove absent remote effects. The
    protected owner retires in reverse acquisition order, including cancellation.
    No retry, refresh, host installation, consent enrollment or activation here.
    """

    def __init__(self, select, *, selection_owner=None):
        require(callable(select))
        self._pid, self._select = os.getpid(), select
        self._selection_owner = selection_owner
        self._lock, self._running, self._used = Lock(), False, False

    def run(self):
        require(os.getpid() == self._pid)
        with self._lock:
            require(not self._used)
            select, self._select = self._select, None
            self._used = self._running = True
        owner, result, interrupted, clean = None, None, None, True
        try:
            def selected(attempt):
                selection = select(attempt)
                require(type(selection) is SingleCallSelection)
                return selection.arguments()
            owners = ({"selection_owner": self._selection_owner}
                      if self._selection_owner is not None else {})
            owner = ProtectedSingleCallSession.prepare_selected(selected, **owners)
            result = owner.run()
        except BaseException as error:
            remember_refusal(error)
            if not isinstance(error, Exception):
                interrupted = error
        finally:
            # Cover cancellation/failure after preparation but before run enters
            # its cleanup. The exact protected owner's lifecycle flag is local
            # bookkeeping, never a substitute for role/remote retirement. A
            # completed run has already closed it; do not repeat released work.
            if owner is not None and not owner._closed:
                try:
                    clean = owner.close() is True
                except BaseException as error:
                    clean = False
                    if interrupted is None and not isinstance(error, Exception):
                        interrupted = error
            with self._lock:
                self._running = False
        if interrupted is not None:
            raise interrupted
        if clean and type(result) is SupervisionResult and result.cleanup_confirmed:
            return result
        return SupervisionResult("quarantined", False)

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            require(not self._running)
            self._select, self._used = None, True
        return False  # Drop unused selection only, never claim STOP/revocation.
