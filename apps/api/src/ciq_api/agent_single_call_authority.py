"""Inactive original-process authority backed by separately retained SQL state.

No route, issuer, engine creator, credentials or service selects this. The engine
must authenticate the independent store/login on EVERY physical connection. The
platform authority must establish current host policy, runtime/OS provenance and
writer exclusion independently of product backups. Neither input is user supplied.
"""

import hashlib
import os
import secrets
import time
from uuid import UUID

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_history_store import command, exact, inputs
from ciq_api.agent_single_call_runtime import RuntimeHostAuthority

ERROR = "single_call_host_authority_unavailable"
MAX_SAMPLE_SECONDS = 2


def require(value):
    if not value:
        raise ValueError(ERROR)


class ClaimedSingleCallAuthority:
    """One original memory-only capability, never re-created from a ready copy.

    Every admit performs a fresh committed check with a new challenge. Any
    denial, recovery, stale reply or uncertainty permanently fences this object.
    A second SQL claim terminally fences the independent attempt too. Detection
    of late returns is NOT preemption: an external manager must bound this process
    and its allocator/loader/waiters. Calls require serialized trusted ownership.
    """

    def __init__(self):
        self._closed = self._fenced = True
        self._capability = None

    @classmethod
    def claim(cls, engine, pin, *, store_id: UUID, platform: RuntimeHostAuthority):
        owned = cls()
        try:
            pin, _ = inputs(pin, store_id)
            owned._pin, owned._store, owned._engine = pin, store_id, engine
            owned._platform, owned._pid = platform, os.getpid()
            owned._capability = secrets.token_hex(32)
            owned._closed = owned._fenced = False
            require(owned._sample("claim") == "fresh")
            return owned
        except BaseException as error:
            # A lost claim COMMIT ACK may have consumed the remote attempt.
            # Never retry, claim anew, or perform a dependent command here.
            owned._closed = owned._fenced = True
            owned._capability = None
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _sample(self, action, local_proof=None):
        require(self._pid == os.getpid() and self._capability is not None)
        start, wall = time.monotonic(), time.time()
        if action != "retire":
            answer = self._platform.admit(self._pin)
            require(type(answer) is str and answer == "fresh")
        nonce = secrets.token_hex(32)
        pin, params = inputs(self._pin, self._store)
        params.update(capability=self._capability, nonce=nonce, action=action)
        local_denied = False
        def validate(answer):
            nonlocal local_denied
            require(type(answer) is dict and type(answer.get("status")) is str
                    and answer["status"] in {"fresh", "recovery", "denied", "retired"})
            wanted = {"protocol": "single-call-host-authority-v1", "store_id": str(self._store),
                      "pin_sha256": hashlib.sha256(pin.canonical().encode()).hexdigest(),
                      "capability_sha256": hashlib.sha256(self._capability.encode()).hexdigest(),
                      "nonce": nonce, "action": action, "status": answer["status"],
                      "activation": "disabled", "dispatch_allowed": False}
            exact(answer, wanted)
            if answer["status"] == "fresh" and local_proof is not None:
                # The original witnessed transaction holds the attempt and
                # consent locks. The live outside reservation is confirmed
                # before this proof; checkpoint close, SQL COMMIT and its exact
                # reconfirmation must all succeed before any dependent action.
                try:
                    require(local_proof() is None)
                except Exception as error:
                    remember_refusal(error)
                    local_denied = True
            return answer["status"]
        answer = command(self._engine,
            "SELECT ciq_agent_history.host(:pin,:store,:capability,:nonce,:action)",
            params, validate)
        elapsed = time.monotonic() - start
        require(0 <= elapsed <= MAX_SAMPLE_SECONDS and abs(time.time()-wall-elapsed) <= 1)
        if action != "retire":
            platform_answer = self._platform.admit(self._pin)
            require(type(platform_answer) is str and platform_answer == "fresh")
        require(not local_denied)
        return answer

    def admit(self, pin):
        return self._admit(pin)

    def supports_bracketed_proof(self):
        from ciq_api.agent_history_witness import WitnessedHistoryEngine
        return type(self._engine) is WitnessedHistoryEngine

    def admit_bracketed(self, pin, local_proof):
        require(self.supports_bracketed_proof() and callable(local_proof))
        return self._admit(pin, local_proof)

    def _admit(self, pin, local_proof=None):
        if self._closed or self._fenced:
            return "denied"
        try:
            validated, _ = inputs(pin, self._store)
            require(validated == self._pin and self._pid == os.getpid())
            answer = self._sample("check", local_proof)
            require(answer == "fresh")
            return "fresh"
        except BaseException as error:
            remember_refusal(error)
            self._fenced = True
            if not isinstance(error, Exception):
                raise
            return "denied"

    def close(self):
        """Attempt remote retirement even after local denial; never relaunch.

        The host must first retire all original roles/inputs/runtime. Failure to
        confirm this independent fence is cleanup uncertainty, not a retry permit.
        A second close does not issue a second command. No credential is logged.
        """
        require(self._pid == os.getpid())  # Before inherited engine/locks/access.
        if self._closed:
            return False
        self._closed = self._fenced = True
        try:
            return self._sample("retire") in {"retired", "recovery"}
        except Exception as error:
            remember_refusal(error)
            return False
        finally:
            self._capability = None
