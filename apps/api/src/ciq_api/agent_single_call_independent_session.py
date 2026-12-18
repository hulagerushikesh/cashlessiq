"""Inactive composition: independent claim BEFORE any original host preparation.

No application/service selects this. Engine authentication, protected platform
authority, separate custody and externally supervised execution are prerequisites.
Remote claim survives a product-only restore; it cannot defend against restoring
the independent store or a snapshot containing this live process's memory.
"""

import os
from threading import Lock

from ciq_api.agent_coordinator_diagnostic import remember_refusal
from ciq_api.agent_single_call_authority import ClaimedSingleCallAuthority
from ciq_api.agent_single_call_session import OwnedSingleCallSession
from ciq_api.agent_single_call_supervisor import SupervisionResult

ERROR = "single_call_independent_session_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


class IndependentSingleCallSession:
    """Own remote claim first and release it LAST, after original local owners.

    An uncertain claim is never retried. Any uncertain local/remote cleanup makes
    the result quarantined. A comparison may already be published; this neither
    retracts it nor permits retry/refund. Serialize operations under root custody.
    """

    def __init__(self):
        self._pid = os.getpid()
        self._authority = self._session = None
        self._closed = self._used = False
        self._lock = Lock()

    @classmethod
    def prepare(cls, engine, pin, platform, allocator, *, store_id, attempt=None,
                material_factory=None, **material):
        owned = cls()
        try:
            if attempt is not None:
                from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
                require(type(attempt) is OwnedSingleCallBoundary and attempt.check())
            owned._authority = ClaimedSingleCallAuthority.claim(
                engine, pin, store_id=store_id, platform=platform)
            if material_factory is not None:
                require(callable(material_factory) and not material)
                # The independent claim commits BEFORE protected private reads.
                require(attempt is not None and attempt.check())
                material = material_factory()
                require(type(material) is dict and "attempt" not in material)
            owned._session = OwnedSingleCallSession.prepare(
                pin, owned._authority, allocator,
                **({"attempt": attempt} if attempt is not None else {}), **material)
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

    def run(self):
        require(self._pid == os.getpid())  # BEFORE any inherited lock/owner.
        with self._lock:
            require(not self._used and not self._closed and self._session is not None)
            self._used = True
        result, interrupted = None, None
        try:
            result = self._session.run()  # Always closes its original ownership chain.
        except BaseException as error:
            remember_refusal(error)
            if not isinstance(error, Exception):
                interrupted = error
        finally:
            self._session = None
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
        require(self._pid == os.getpid())
        if self._closed:
            return False
        self._closed = True
        clean, interrupted = True, None
        for name in ("_session", "_authority"):
            owner = getattr(self, name)
            setattr(self, name, None)
            if owner is None:
                continue
            try:
                clean = (owner.close() is True) and clean
            except BaseException as error:
                clean = False
                if not isinstance(error, Exception) and interrupted is None:
                    interrupted = error
        if interrupted is not None:
            raise interrupted
        return clean
