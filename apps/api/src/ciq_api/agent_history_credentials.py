"""Inactive sealed-descriptor credential delivery, not a credential issuer.

A separately protected broker must authenticate the original invocation and
selected enrollment. Seals prevent mutation, not forgery or privileged memory
cloning. No pathname, environment lookup, metadata identity or token refresh.
"""

import hashlib
import json
import os
import re
import stat
import sys
import time

from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_witness import digest
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary

ERROR = "single_call_history_credentials_unavailable"
MAX_BYTES = 16384
CHANNELS = ("writer", "recovery", "host")


def require(value):
    if not value:
        raise ValueError(ERROR)


def credential_document(raw, *, pin_sha256, enrollment_sha256, wall,
                        invocation_sha256=None):
    """Validate exact canonical bytes, without retaining/logging private values.

    A v2 consumer independently selects its current invocation digest; never
    infer the required protocol or original invocation from incoming bytes.
    This validation alone is not issuer authentication or credential minting.
    """
    require(type(raw) is bytes and 1 <= len(raw) <= MAX_BYTES)
    def pairs(items):
        answer = {}
        for key, value in items:
            require(key not in answer)
            answer[key] = value
        return answer
    doc = json.loads(raw, object_pairs_hook=pairs)
    fields = {"protocol", "pin_sha256", "enrollment_sha256", "issued_at", "expires_at",
              "passwords", "access_token", "activation", "dispatch_allowed"}
    bound = invocation_sha256 is not None
    if bound:
        digest(invocation_sha256)
        fields |= {"invocation_sha256", "nonce"}
    require(type(doc) is dict and set(doc) == fields)
    require(canonical_json(doc).encode() == raw
            and doc["protocol"] == ("single-call-history-credentials-v2" if bound else
                                    "single-call-history-credentials-v1")
            and doc["pin_sha256"] == pin_sha256
            and doc["enrollment_sha256"] == enrollment_sha256
            and doc["activation"] == "disabled" and doc["dispatch_allowed"] is False
            and type(doc["issued_at"]) is int and type(doc["expires_at"]) is int)
    if bound:
        require(doc["invocation_sha256"] == invocation_sha256)
        digest(doc["nonce"])
    require(0 <= wall-doc["issued_at"] <= 5
            and 45 <= doc["expires_at"]-wall <= 300
            and doc["expires_at"]-doc["issued_at"] <= 300)
    passwords = doc["passwords"]
    require(type(passwords) is dict and set(passwords) == set(CHANNELS))
    for password in passwords.values():
        require(type(password) is str and 16 <= len(password.encode()) <= 1024
                and "\x00" not in password)
    token = doc["access_token"]
    require(type(token) is str and 16 <= len(token) <= 8192
            and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", token))
    return doc


class SealedHistoryCredentials:
    """Copy one bounded anonymous sealed FD, then close that transferred FD.

    Call only after original boundary acquisition, in serialized protected root
    custody. A valid descriptor number transfers ownership on entry, including
    on boundary denial; closing it is cleanup, never admission. Never retry it.
    Python strings cannot be securely erased; host dump/swap/clone exclusion and
    broker authentication remain requirements. Close releases references only.
    """

    def __init__(self):
        self._pid = os.getpid()
        self._closed = True
        self._passwords = self._token = self._attempt = None

    @classmethod
    def receive(cls, descriptor, *, attempt, pin_sha256, enrollment_sha256,
                invocation_bound=False):
        require(type(descriptor) is int and descriptor >= 3)
        owned = cls()
        try:
            # No read/inspection before original custody; cleanup still owns FD.
            require(sys.platform == "linux" and os.getresuid() == (0, 0, 0)
                    and os.getresgid() == (0, 0, 0)
                    and type(attempt) is OwnedSingleCallBoundary and attempt.check())
            digest(pin_sha256)
            digest(enrollment_sha256)
            require(type(invocation_bound) is bool)
            invocation_sha = None
            if invocation_bound:
                from ciq_api.agent_history_broker import binding
                selected = binding(pin_sha256, enrollment_sha256, *attempt.broker_binding())
                invocation_sha = hashlib.sha256(canonical_json(selected).encode()).hexdigest()
            before = os.fstat(descriptor)
            require(stat.S_ISREG(before.st_mode) and before.st_uid == before.st_gid == 0
                    and stat.S_IMODE(before.st_mode) == 0o600 and before.st_nlink == 0
                    and 1 <= before.st_size <= MAX_BYTES and not os.get_inheritable(descriptor))
            seals = (fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK
                     | fcntl.F_SEAL_SEAL)
            require(fcntl.fcntl(descriptor, fcntl.F_GET_SEALS) == seals)
            raw = os.pread(descriptor, MAX_BYTES+1, 0)
            def identity(item):
                return tuple(getattr(item, field) for field in (
                    "st_dev", "st_ino", "st_mode", "st_uid", "st_gid", "st_nlink",
                    "st_size", "st_mtime_ns", "st_ctime_ns"))
            require(len(raw) == before.st_size
                    and identity(os.fstat(descriptor)) == identity(before))

            wall, mono = time.time(), time.monotonic()
            doc = credential_document(raw, pin_sha256=pin_sha256,
                enrollment_sha256=enrollment_sha256, wall=wall, invocation_sha256=invocation_sha)
            require(attempt.check())
            owned._passwords, owned._token = doc["passwords"], doc["access_token"]
            owned._attempt = attempt
            owned._wall, owned._mono, owned._expires = wall, mono, doc["expires_at"]
            owned._closed = False
            return owned
        except BaseException as error:
            owned.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None
        finally:
            interrupted = sys.exception()
            try:
                os.close(descriptor)  # Never close/reuse this transferred number again.
            except BaseException as error:
                owned.close()
                if interrupted is not None and not isinstance(interrupted, Exception):
                    raise interrupted from None
                if not isinstance(error, Exception):
                    raise
                raise ValueError(ERROR) from None

    def _check(self):
        try:
            require(os.getpid() == self._pid and not self._closed)
            wall, mono = time.time(), time.monotonic()
            require(mono >= self._mono and wall >= self._wall
                    and abs((wall-self._wall)-(mono-self._mono)) <= 1
                    and wall+2 < self._expires and self._attempt.check())
        except BaseException as error:
            # Forked copies may not release inherited owners or use credentials.
            if os.getpid() == self._pid:
                self.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def password(self, channel):
        self._check()
        require(type(channel) is str and channel in CHANNELS)
        return self._passwords[channel]

    def access_token(self):
        self._check()  # Revalidate this short-lived token before EVERY request.
        return self._token

    def close(self):
        require(os.getpid() == self._pid)
        self._closed = True
        self._passwords = self._token = self._attempt = None


def enrollment_digest(history_profiles, witness_profile):
    """Bind protected endpoint/OID/CA inputs, never an enrollment authority."""
    from dataclasses import asdict

    from ciq_api.agent_history_connection import HistoryConnectionProfile
    from ciq_api.agent_history_gcs_witness import GCSWitnessProfile

    require(type(history_profiles) is tuple and len(history_profiles) == 3
            and type(witness_profile) is GCSWitnessProfile)
    witness_profile.validate()
    docs, scope, names, oids = [], None, set(), set()
    for channel, profile in zip(CHANNELS, history_profiles, strict=True):
        require(type(profile) is HistoryConnectionProfile)
        profile.validate()
        require(profile.channel == channel and profile.store_id == witness_profile.store_id)
        current = (profile.hostname, profile.address_ipv4, profile.port, profile.database_name,
                   profile.database_oid, profile.store_id, profile.ca_sha256)
        require(scope is None or scope == current)
        require(profile.login_name not in names and profile.login_oid not in oids)
        scope = current
        names.add(profile.login_name)
        oids.add(profile.login_oid)
        doc = asdict(profile)
        doc["store_id"] = str(profile.store_id)
        docs.append(doc)
    witness = asdict(witness_profile)
    witness["store_id"] = str(witness_profile.store_id)
    raw = canonical_json({"history": docs, "witness": witness}).encode()
    return hashlib.sha256(raw).hexdigest()
