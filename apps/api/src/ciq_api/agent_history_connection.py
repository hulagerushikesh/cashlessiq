"""Prepared Linux PostgreSQL 17 connector; no service, credentials or activation.

Profiles, CA digest/bytes and passwords require independent protected custody.
Verified TLS and enrolled OIDs establish identity, not store latestness. All calls
are serialized under an external process deadline, including connect and close.
"""

import hashlib
import ipaddress
import re
import secrets
import sys
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from uuid import UUID

from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_linux_abi import os
from ciq_api.agent_single_call_history_store import exact

ERROR = "single_call_history_connection_unavailable"
OPTIONS = ("-csearch_path= -cstatement_timeout=1000 -clock_timeout=1000 "
           "-cidle_in_transaction_session_timeout=2000 -csynchronous_commit=on "
           "-cdefault_transaction_isolation=read\\ committed")


def require(value):
    if not value:
        raise ValueError(ERROR)


@dataclass(frozen=True, repr=False)
class HistoryConnectionProfile:
    hostname: str
    address_ipv4: str
    port: int
    database_name: str
    database_oid: int
    login_name: str
    login_oid: int
    store_id: UUID
    channel: str
    ca_sha256: str

    def validate(self):
        require(type(self.hostname) is str and len(self.hostname) <= 253
                and re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?"
                                 r"(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+", self.hostname))
        require(type(self.address_ipv4) is str)
        address = ipaddress.IPv4Address(self.address_ipv4)
        require(str(address) == self.address_ipv4 and not address.is_unspecified
                and not address.is_multicast and self.address_ipv4 != "255.255.255.255")
        require(type(self.port) is int and 1 <= self.port <= 65535)
        for name in (self.database_name, self.login_name):
            require(type(name) is str and re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", name))
        for oid in (self.database_oid, self.login_oid):
            require(type(oid) is int and 0 < oid < 2**32)
        require(type(self.store_id) is UUID and self.store_id.int != 0
                and type(self.channel) is str and self.channel in {"writer", "recovery", "host"}
                and type(self.ca_sha256) is str
                and re.fullmatch(r"[a-f0-9]{64}", self.ca_sha256))


class AuthenticatedHistoryEngine:
    """Fresh authenticated connection per transaction, no pool reuse or retries.

    The CA is copied into an original sealed memfd; no mutable CA pathname is
    reopened. Passwords never enter a URL or logs. Python memory is not protected
    against privileged dumps/swap/live snapshots: the platform must exclude them.
    Any failure permanently denies this owner. Close after all dependent owners.
    """

    def __init__(self):
        self._closed = True
        self._ca = self._engine = self._password = None
        self._pid = os.getpid()

    @classmethod
    def prepare(cls, profile, *, ca_pem: bytes, password: str):
        owned = cls()
        try:
            require(sys.platform == "linux" and type(profile) is HistoryConnectionProfile)
            profile.validate()
            require(type(ca_pem) is bytes and 1 <= len(ca_pem) <= 65536
                    and hashlib.sha256(ca_pem).hexdigest() == profile.ca_sha256
                    and type(password) is str and 16 <= len(password.encode()) <= 1024
                    and "\x00" not in password)
            import psycopg
            from sqlalchemy import create_engine
            from sqlalchemy.pool import NullPool
            require(psycopg.pq.version() >= 170000)
            owned._profile, owned._password = profile, password
            owned._ca = os.memfd_create("ciq-history-ca", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
            require(os.write(owned._ca, ca_pem) == len(ca_pem))
            seals = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
            fcntl.fcntl(owned._ca, fcntl.F_ADD_SEALS, seals)
            require(fcntl.fcntl(owned._ca, fcntl.F_GET_SEALS) == seals
                    and not os.get_inheritable(owned._ca))
            owned._engine = create_engine("postgresql+psycopg://", creator=owned._connect,
                poolclass=NullPool, pool_pre_ping=False, hide_parameters=True, echo=False,
                echo_pool=False)
            owned._closed = False
            return owned
        except BaseException as error:
            # External supervision must resolve uncertain cleanup.
            with suppress(Exception):
                owned.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def _require_original(self):
        require(os.getpid() == self._pid and not self._closed)

    def _connect(self):
        import psycopg
        self._require_original()
        p, connection = self._profile, None
        try:
            # No libpq service/env fallback, including hidden options or credentials.
            require(not any(key.startswith("PG") for key in os.environ))
            connection = psycopg.connect(host=p.hostname, hostaddr=p.address_ipv4, port=p.port,
                dbname=p.database_name, user=p.login_name, password=self._password,
                sslmode="verify-full", sslrootcert=f"/proc/self/fd/{self._ca}",
                sslcertmode="disable", ssl_min_protocol_version="TLSv1.2",
                gssencmode="disable", channel_binding="require", require_auth="scram-sha-256",
                connect_timeout=2, target_session_attrs="read-write", options=OPTIONS,
                application_name="ciq-independent-history", client_encoding="UTF8",
                keepalives=1, keepalives_idle=1, keepalives_interval=1, keepalives_count=1,
                tcp_user_timeout=1000, prepare_threshold=None)
            require(connection.pgconn.ssl_in_use)
            nonce = secrets.token_hex(32)
            wanted = {"protocol": "single-call-history-connection-v1", "store_id": str(p.store_id),
                "channel": p.channel, "nonce": nonce, "database_oid": p.database_oid,
                "database_name": p.database_name, "login_oid": p.login_oid,
                "login_name": p.login_name, "activation": "disabled", "dispatch_allowed": False}
            with connection.transaction():
                answer = connection.execute(
                    "SELECT ciq_agent_history.connection(%s,%s,%s)",
                    (p.store_id, p.channel, nonce)).fetchone()
                require(type(answer) is tuple and len(answer) == 1)
                exact(answer[0], wanted)
            return connection  # Identity transaction COMMIT completed first.
        except BaseException as error:
            self._closed = True
            if connection is not None:
                # Never return/retry even if socket cleanup is uncertain.
                with suppress(Exception):
                    connection.close()
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    @contextmanager
    def begin(self):
        try:
            self._require_original()  # Before inherited engine/pool internals.
            with self._engine.begin() as connection:
                yield connection
        except BaseException as error:
            self._closed = True
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def close(self):
        require(os.getpid() == self._pid)
        self._closed = True
        self._password = None
        try:
            try:
                if self._engine is not None:
                    self._engine.dispose()
            finally:
                self._engine = None
                if self._ca is not None:
                    fd, self._ca = self._ca, None
                    os.close(fd)
        except Exception:
            raise ValueError(ERROR) from None
