"""Explicit delegated IAM minting and server-verified expiring SQL credentials.

Operator-assisted: passwords must already have matching PostgreSQL VALID UNTIL.
The bootstrap is a private original-request-bound handoff, never ADC, metadata,
environment/URL credentials, a static service-account key or a refresh source.
Actual cloud setup, scoped IAM and off-host acceptance remain deployment gates.
"""

import hashlib
import http.client
import json
import os
import re
import ssl
import sys
import time
from dataclasses import dataclass
from datetime import datetime
from threading import Lock
from urllib.parse import quote

from pydantic import SecretStr
from sqlalchemy import text

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_broker import binding
from ciq_api.agent_history_connection import AuthenticatedHistoryEngine
from ciq_api.agent_history_credentials import enrollment_digest
from ciq_api.agent_history_issuer import HistoryCredentialGrant, HistoryCredentialRequest
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_history_store import exact

ERROR = "single_call_live_credentials_unavailable"
IAM_HOST = "iamcredentials.googleapis.com"
SCOPE = "https://www.googleapis.com/auth/devstorage.read_write"
MAX_REPLY = 16384


def require(value):
    if not value:
        raise ValueError(ERROR)


def bearer(value):
    require(
        type(value) is str
        and 16 <= len(value) <= 8192
        and re.fullmatch(r"[A-Za-z0-9._~+/-]+=*", value)
    )
    return value


@dataclass(frozen=True, repr=False)
class DelegatedCredentialBootstrap:
    request_sha256: str
    expires_at: int
    passwords: tuple[SecretStr, SecretStr, SecretStr]
    delegation_token: SecretStr


@dataclass(frozen=True, repr=False)
class IAMWitnessTokenProfile:
    service_account: str
    ca_sha256: str

    def validate(self):
        require(
            type(self.service_account) is str
            and re.fullmatch(
                r"[a-z][a-z0-9-]{4,28}[a-z0-9]@cashlessiq-dev-rush\.iam\.gserviceaccount\.com",
                self.service_account,
            )
        )
        require(type(self.ca_sha256) is str and re.fullmatch(r"[a-f0-9]{64}", self.ca_sha256))


def mint_witness_token(profile, ca_pem, delegation_token):
    """One fixed Google API POST, no delegates/redirect/retry/discovery/cache."""
    require(type(profile) is IAMWitnessTokenProfile)
    profile.validate()
    require(
        type(ca_pem) is bytes
        and 1 <= len(ca_pem) <= 262144
        and hashlib.sha256(ca_pem).hexdigest() == profile.ca_sha256
    )
    token = bearer(delegation_token)
    connection = None
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.minimum_version = ssl.TLSVersion.TLSv1_2
        context.load_verify_locations(cadata=ca_pem.decode("ascii"))
        connection = http.client.HTTPSConnection(IAM_HOST, context=context, timeout=2)
        path = "/v1/projects/-/serviceAccounts/" + quote(profile.service_account, safe="")
        connection.request(
            "POST",
            path + ":generateAccessToken",
            body=canonical_json({"scope": [SCOPE], "lifetime": "120s"}).encode(),
            headers={
                "Authorization": "Bearer " + token,
                "Content-Type": "application/json",
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                "Cache-Control": "no-store",
            },
        )
        response = connection.getresponse()
        require(
            response.status == 200
            and response.getheader("Content-Type", "").split(";")[0] == "application/json"
            and response.getheader("Content-Encoding", "identity") == "identity"
        )
        raw = response.read(MAX_REPLY + 1)
        require(len(raw) <= MAX_REPLY)

        def pairs(items):
            answer = {}
            for key, value in items:
                require(key not in answer)
                answer[key] = value
            return answer

        doc = json.loads(raw, object_pairs_hook=pairs)
        require(
            type(doc) is dict
            and set(doc) == {"accessToken", "expireTime"}
            and type(doc["expireTime"]) is str
            and re.fullmatch(
                r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{3}(?:\d{3})?(?:\d{3})?)?Z",
                doc["expireTime"],
            )
        )
        token = bearer(doc["accessToken"])
        # Google returns Z-normalized RFC3339; truncate sub-second precision
        # conservatively. Never extend a returned token's expiry.
        expiry = int(datetime.fromisoformat(doc["expireTime"].replace("Z", "+00:00")).timestamp())
        require(45 <= expiry - time.time() <= 120)
        return SecretStr(token), expiry
    except BaseException as error:
        if not isinstance(error, Exception):
            raise
        raise ValueError(ERROR) from None
    finally:
        if connection is not None:
            interrupted = sys.exception()
            try:
                connection.close()
            except BaseException as error:
                if interrupted is not None and not isinstance(interrupted, Exception):
                    raise interrupted from None
                if not isinstance(error, Exception):
                    raise
                raise ValueError(ERROR) from None


class DelegatedHistoryCredentialBackend:
    """One original bootstrap, three fresh TLS/SCRAM expiry proofs, one IAM mint.

    SQL credentials are pre-issued by a separate protected administrator; this
    backend cannot alter roles/grants/consent. Each password must expire at the
    exact independently selected bootstrap expiry. It exposes only the minted
    witness token, never the delegation token, in the returned issuer grant.
    """

    def __init__(
        self,
        attempt,
        *,
        history_profiles,
        witness_profile,
        history_ca_pem,
        iam_profile,
        iam_ca_pem,
        acquire_bootstrap,
    ):
        require(type(attempt) is OwnedSingleCallBoundary and callable(acquire_bootstrap))
        self._pid, self._attempt = os.getpid(), attempt
        self._profiles, self._witness = history_profiles, witness_profile
        self._enrollment = enrollment_digest(history_profiles, witness_profile)
        require(type(iam_profile) is IAMWitnessTokenProfile)
        iam_profile.validate()
        require(
            type(iam_ca_pem) is bytes
            and 1 <= len(iam_ca_pem) <= 262144
            and hashlib.sha256(iam_ca_pem).hexdigest() == iam_profile.ca_sha256
            and type(history_ca_pem) is bytes
            and 1 <= len(history_ca_pem) <= 65536
            and all(
                hashlib.sha256(history_ca_pem).hexdigest() == p.ca_sha256 for p in history_profiles
            )
        )
        self._iam, self._iam_ca, self._history_ca = iam_profile, iam_ca_pem, history_ca_pem
        self._acquire, self._lock = acquire_bootstrap, Lock()

    def __call__(self, request):
        require(os.getpid() == self._pid)
        with self._lock:
            acquire, self._acquire = self._acquire, None
            require(acquire is not None)
        try:
            require(type(request) is HistoryCredentialRequest and self._attempt.check())
            expected = binding(
                self._witness.pin_sha256, self._enrollment, *self._attempt.broker_binding()
            )
            require(request.selected() == expected)
            bootstrap = acquire(request)
            require(
                type(bootstrap) is DelegatedCredentialBootstrap
                and type(bootstrap.request_sha256) is str
                and bootstrap.request_sha256 == request.sha256
                and type(bootstrap.expires_at) is int
                and 45 <= bootstrap.expires_at - time.time() <= 120
                and type(bootstrap.passwords) is tuple
                and len(bootstrap.passwords) == 3
                and all(
                    type(value) is SecretStr
                    for value in (*bootstrap.passwords, bootstrap.delegation_token)
                )
            )
            bearer(bootstrap.delegation_token.get_secret_value())
            for profile, password in zip(self._profiles, bootstrap.passwords, strict=True):
                engine = AuthenticatedHistoryEngine.prepare(
                    profile, ca_pem=self._history_ca, password=password.get_secret_value()
                )
                try:
                    with engine.begin() as db:
                        ack = db.scalar(
                            text(
                                "SELECT ciq_agent_history.credential_lease("
                                ":store,:channel,:nonce,:expires)"
                            ),
                            {
                                "store": profile.store_id,
                                "channel": profile.channel,
                                "nonce": request.sha256,
                                "expires": bootstrap.expires_at,
                            },
                        )
                        wanted = {
                            "protocol": "single-call-history-credential-lease-v1",
                            "store_id": str(profile.store_id),
                            "channel": profile.channel,
                            "nonce": request.sha256,
                            "expires_at": bootstrap.expires_at,
                            "database_oid": profile.database_oid,
                            "database_name": profile.database_name,
                            "login_oid": profile.login_oid,
                            "login_name": profile.login_name,
                            "activation": "disabled",
                            "dispatch_allowed": False,
                        }
                        exact(ack, wanted)  # Require identity/expiry ACK before COMMIT.
                finally:
                    interrupted = sys.exception()
                    try:
                        engine.close()
                    except BaseException:
                        if interrupted is not None and not isinstance(interrupted, Exception):
                            raise interrupted from None
                        raise
            token, token_expiry = mint_witness_token(
                self._iam, self._iam_ca, bootstrap.delegation_token.get_secret_value()
            )
            require(token_expiry >= bootstrap.expires_at and self._attempt.check())
            return HistoryCredentialGrant(
                request.sha256, int(time.time()), bootstrap.expires_at, bootstrap.passwords, token
            )
        except BaseException as error:
            if not isinstance(error, Exception):
                raise
            raise ValueError(ERROR) from None

    def close(self):
        require(os.getpid() == self._pid)
        with self._lock:
            self._acquire = self._attempt = None
        return False
