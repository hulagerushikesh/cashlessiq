"""Once-only invocation-bound issuance from an independently trusted backend.

This component checks the backend grant and publishes the sealed capsule. It
does not mint cloud tokens/SQL logins, enroll consent or authenticate an arbitrary
backend. Those operations require a separately accepted protected implementation;
no environment, file, metadata identity, SDK discovery or refresh fallback exists.
"""

import hashlib
import math
import sys
import time
from dataclasses import dataclass
from secrets import token_hex
from threading import Lock

from pydantic import SecretStr

from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_broker import binding
from ciq_api.agent_history_broker_runner import _sealed
from ciq_api.agent_history_credentials import CHANNELS, MAX_BYTES, credential_document
from ciq_api.agent_history_witness import digest
from ciq_api.agent_linux_abi import os
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary

ERROR = "single_call_history_issuer_unavailable"
SECONDS = 2.0


def require(value):
    if not value:
        raise ValueError(ERROR)


@dataclass(frozen=True, repr=False)
class HistoryCredentialRequest:
    """Public original-invocation challenge; not consent or an auth token."""

    pin_sha256: str
    enrollment_sha256: str
    unit: str
    invocation: str
    coordinator_pid: int
    nonce: str

    def selected(self):
        return binding(self.pin_sha256, self.enrollment_sha256,
                       self.unit, self.invocation, self.coordinator_pid)

    def document(self):
        digest(self.nonce)
        return {"protocol": "single-call-history-issuance-v1", **self.selected(),
                "nonce": self.nonce}

    @property
    def sha256(self):
        return hashlib.sha256(canonical_json(self.document()).encode()).hexdigest()


@dataclass(frozen=True, repr=False)
class HistoryCredentialGrant:
    """Backend assertion, never self-authenticating approval or DB expiry proof.

    The trusted backend must authenticate the request, independently select
    enrollment/consent and bind usable credentials to it before returning. Its
    response must echo the complete challenge digest. SecretStr hides repr only;
    Python/libpq retention, dump/swap/clone exclusion remain deployment duties.
    """

    request_sha256: str
    issued_at: int
    expires_at: int
    passwords: tuple[SecretStr, SecretStr, SecretStr]
    access_token: SecretStr


def _publish(raw):
    require(type(raw) is bytes and 1 <= len(raw) <= MAX_BYTES)
    fd = os.memfd_create("ciq-history-issued", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    try:
        require(fd >= 3)
        os.fchmod(fd, 0o600)
        require(os.write(fd, raw) == len(raw))
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                    | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)
        _sealed(fd, MAX_BYTES)
        require(os.pread(fd, MAX_BYTES+1, 0) == raw)
        return fd
    except BaseException as error:
        try:
            os.close(fd)  # Original owned handle only; never retry a failed close.
        except BaseException as cleanup:
            if isinstance(error, Exception) and not isinstance(cleanup, Exception):
                raise
        raise


class OwnedHistoryCredentialIssuer:
    """Inert until the original broker calls; consume before backend access.

    The backend and admission callback are trusted root implementation code,
    not request/IPC-selected plugins. Calls must be serialized; PID 1 bounds
    blocked callbacks/kernel calls. The two-second check is after return, not
    preemption. No error, expiry or uncertain return permits a second issuance.
    """

    def __init__(self, attempt, *, pin_sha256, enrollment_sha256, issue, admit):
        require(type(attempt) is OwnedSingleCallBoundary and callable(issue) and callable(admit))
        digest(pin_sha256)
        digest(enrollment_sha256)
        self._pid, self._attempt = os.getpid(), attempt
        self._pin, self._enrollment = pin_sha256, enrollment_sha256
        self._issue, self._admit, self._lock = issue, admit, Lock()

    def __call__(self, selected):
        require(os.getpid() == self._pid)  # BEFORE inherited synchronization.
        with self._lock:
            issue, self._issue = self._issue, None
            require(issue is not None)
        fd = None
        try:
            require(sys.platform == "linux" and os.getresuid() == (0, 0, 0)
                    and os.getresgid() == (0, 0, 0) and self._attempt.check())
            coordinates = self._attempt.broker_binding()
            expected = binding(self._pin, self._enrollment, *coordinates)
            require(type(selected) is dict and canonical_json(selected) == canonical_json(expected))
            request = HistoryCredentialRequest(self._pin, self._enrollment,
                                               *coordinates, token_hex(32))
            request.document()  # Validate challenge BEFORE the backend sees it.
            wall, mono = time.time(), time.monotonic()
            require(all(type(v) in (int, float) and math.isfinite(v) for v in (wall, mono)))
            admitted = self._admit()
            require(type(admitted) is str and admitted == "fresh")
            grant = issue(request)
            require(type(grant) is HistoryCredentialGrant)
            digest(grant.request_sha256)
            require(grant.request_sha256 == request.sha256
                    and type(grant.passwords) is tuple and len(grant.passwords) == 3
                    and all(type(v) is SecretStr for v in (*grant.passwords, grant.access_token)))
            invocation_sha = hashlib.sha256(canonical_json(expected).encode()).hexdigest()
            doc = {"protocol": "single-call-history-credentials-v2",
                "pin_sha256": self._pin, "enrollment_sha256": self._enrollment,
                "invocation_sha256": invocation_sha, "nonce": request.nonce,
                "issued_at": grant.issued_at, "expires_at": grant.expires_at,
                "passwords": {c: p.get_secret_value() for c, p in zip(
                    CHANNELS, grant.passwords, strict=True)},
                "access_token": grant.access_token.get_secret_value(),
                "activation": "disabled", "dispatch_allowed": False}
            raw = canonical_json(doc).encode()
            credential_document(raw, pin_sha256=self._pin, enrollment_sha256=self._enrollment,
                                wall=time.time(), invocation_sha256=invocation_sha)
            admitted = self._admit()
            require(type(admitted) is str and admitted == "fresh"
                    and self._attempt.broker_binding() == coordinates)
            fd = _publish(raw)
            require(self._attempt.check())
            final_wall, final_mono = time.time(), time.monotonic()
            require(all(type(v) in (int, float) and math.isfinite(v)
                        for v in (final_wall, final_mono))
                    and 0 <= final_mono-mono <= SECONDS and final_wall >= wall
                    and abs((final_wall-wall)-(final_mono-mono)) <= 1)
            credential_document(raw, pin_sha256=self._pin, enrollment_sha256=self._enrollment,
                                wall=final_wall, invocation_sha256=invocation_sha)
            result, fd = fd, None
            return result  # The broker owns this original descriptor on return.
        except BaseException as error:
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            self._admit = None
            if fd is not None:
                interrupted = sys.exception()
                try:
                    os.close(fd)
                except BaseException as error:
                    if interrupted is not None and not isinstance(interrupted, Exception):
                        raise interrupted from None
                    if not isinstance(error, Exception):
                        raise
                    raise ValueError(ERROR) from None

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            self._issue = self._admit = self._attempt = None
        return False  # Reference release is not credential revocation or STOP.
