"""Protected entry composition; no installation or activation.

The fixed launcher and delegated credential backend require independently
accepted enrollment/consent, live identities and current platform custody. Nothing
imports this from application routes/jobs. All callbacks are trusted root code.
"""

import hashlib
import os
from threading import Lock

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_history_broker_launch import OwnedBrokerAcquisition
from ciq_api.agent_history_connection import AuthenticatedHistoryEngine
from ciq_api.agent_history_credentials import SealedHistoryCredentials, enrollment_digest
from ciq_api.agent_history_gcs_witness import GCSHistoryWitness
from ciq_api.agent_history_issuer import OwnedHistoryCredentialIssuer
from ciq_api.agent_history_witness import OriginalWitnessCursor, WitnessedHistoryEngine
from ciq_api.agent_single_call_allocator import SupervisedNativeAllocator
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_history_store import inputs
from ciq_api.agent_single_call_independent_session import IndependentSingleCallSession
from ciq_api.agent_single_call_supervisor import SupervisionResult

ERROR = "single_call_protected_session_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


class ProtectedSingleCallSession:
    """Acquire boundary FIRST; release session, wrappers, SQL, witness, credentials,
    then boundary LAST. No default/raw-engine or unbounded attempt branch.

    Current platform attestation, live credential backend and off-host acceptance
    remain deployment gates. A successful fixture test of this assembly
    is not acceptance of a production clinical/provider journey.
    """

    def __init__(self):
        self._pid = os.getpid()
        self._owned, self._session = [], None
        self._closed = self._used = False
        self._lock = Lock()

    @classmethod
    def prepare(cls, pin, *, history_profiles, witness_profile, history_ca_pem,
                witness_ca_pem, material_factory, platform, acquire_credentials=None,
                credential_source=None, allocator=None):
        return cls.prepare_selected(lambda attempt: {
            "pin": pin, "history_profiles": history_profiles, "witness_profile": witness_profile,
            "history_ca_pem": history_ca_pem, "witness_ca_pem": witness_ca_pem,
            "material_factory": material_factory, "platform": platform,
            "acquire_credentials": acquire_credentials, "credential_source": credential_source,
            "allocator": allocator})

    @classmethod
    def prepare_selected(cls, select, *, selection_owner=None):
        """Select enrollment only AFTER acquiring the original outer boundary.

        The trusted selector must be inert before this call and return plain
        constructor arguments, never create an unretained resource. _compose
        owns issuer/broker/session resources before the next operation can fail.
        """
        owned = cls()
        try:
            attempt = OwnedSingleCallBoundary.acquire()
            owned._owned.append(attempt)
            if selection_owner is not None:
                require(callable(selection_owner.close))
                owned._owned.append(selection_owner)
            require(callable(select) and attempt.check())
            selected = select(attempt)
            require(type(selected) is dict and "attempt" not in selected and attempt.check())
            owned._compose(attempt, **selected)
            return owned
        except BaseException as error:
            try:
                owned.close()
            except BaseException as cleanup_error:
                if isinstance(error, Exception) and not isinstance(cleanup_error, Exception):
                    raise
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _compose(self, attempt, *, pin, history_profiles, witness_profile, history_ca_pem,
                 witness_ca_pem, material_factory, platform, acquire_credentials=None,
                 credential_source=None, allocator=None):
        if allocator is None:
            allocator = SupervisedNativeAllocator.prepare(attempt)
            self._owned.append(allocator)
        pin, _ = inputs(pin, witness_profile.store_id)
        pin_sha = hashlib.sha256(pin.canonical().encode()).hexdigest()
        enrollment_sha = enrollment_digest(history_profiles, witness_profile)
        require(witness_profile.pin_sha256 == pin_sha and callable(material_factory)
                and (credential_source is None) != (acquire_credentials is None)
                and attempt.check())
        bound = credential_source is not None
        if bound:
            issuer = OwnedHistoryCredentialIssuer(attempt, pin_sha256=pin_sha,
                enrollment_sha256=enrollment_sha, issue=credential_source,
                admit=lambda: platform.admit(pin))
            self._owned.append(issuer)
            acquire_credentials = OwnedBrokerAcquisition(issuer)
            self._owned.append(acquire_credentials)
        require(callable(acquire_credentials))
        fd = acquire_credentials(attempt, pin_sha, enrollment_sha)
        credentials = SealedHistoryCredentials.receive(fd, attempt=attempt,
            pin_sha256=pin_sha, enrollment_sha256=enrollment_sha,
            **({"invocation_bound": True} if bound else {}))
        self._owned.append(credentials)
        require(attempt.check())
        witness = GCSHistoryWitness(witness_profile, ca_pem=witness_ca_pem,
                                   access_token=credentials.access_token)
        self._owned.append(witness)
        cursor = OriginalWitnessCursor(witness, pin, store_id=witness_profile.store_id)
        self._owned.append(cursor)
        channels = {}
        for profile in history_profiles:
            require(attempt.check())
            engine = AuthenticatedHistoryEngine.prepare(profile, ca_pem=history_ca_pem,
                password=credentials.password(profile.channel))
            self._owned.append(engine)
            wrapper = WitnessedHistoryEngine(engine, witness, pin,
                store_id=witness_profile.store_id, channel=profile.channel, cursor=cursor)
            self._owned.append(wrapper)
            channels[profile.channel] = wrapper
        def material():
            selected = material_factory(writer=channels["writer"], recovery=channels["recovery"])
            require(type(selected) is dict and "receipt_history" not in selected)
            selected = dict(selected)
            selected["receipt_history"] = {
                "writer": channels["writer"], "store_id": witness_profile.store_id,
                "journal_directory_fd": selected.pop("journal_directory_fd"),
                "ready_sha256": selected.pop("ready_sha256")}
            return selected
        self._session = IndependentSingleCallSession.prepare(
            channels["host"], pin, platform, allocator, store_id=witness_profile.store_id,
            attempt=attempt, material_factory=material)

    def run(self):
        require(os.getpid() == self._pid)  # BEFORE inherited synchronization.
        with self._lock:
            require(not self._closed and not self._used and self._session is not None)
            self._used = True
        result, interrupted = None, None
        try:
            result = self._session.run()  # Retires local roles and remote claim.
        except BaseException as error:
            remember_refusal(error)
            if not isinstance(error, Exception):
                interrupted = error
        finally:
            self._session = None  # run() already retires its owner, never close twice.
            try:
                clean = self.close()
            except BaseException as error:
                clean = False
                if interrupted is None and not isinstance(error, Exception):
                    interrupted = error
        if interrupted is not None:
            raise interrupted
        if not clean or type(result) is not SupervisionResult or not result.cleanup_confirmed:
            return SupervisionResult("quarantined", False)
        return result

    def close(self):
        require(os.getpid() == self._pid)
        if self._closed:
            return False
        self._closed = True
        clean, interrupted = True, None
        session, self._session = self._session, None
        owners, self._owned = self._owned, []
        # Resource close(None/False) only releases descriptors/references. Only
        # the session's result asserts role/remote retirement; no false promise
        # that wrapper.close() fences the outside store or stops the unit.
        for owner in ([session] if session is not None else []) + list(reversed(owners)):
            try:
                answer = owner.close()
                if owner is session:
                    clean = (answer is True) and clean
            except BaseException as error:
                clean = False
                if interrupted is None and not isinstance(error, Exception):
                    interrupted = error
        if interrupted is not None:
            raise interrupted
        return clean
