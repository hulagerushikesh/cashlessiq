"""Inactive: get one short Anthropic pass without storing a key.

The server's own Google identity is exchanged for a pass that lasts about ten minutes:

1. Ask Google's metadata address, inside the server, for a signed statement of who the
   server is, addressed to Anthropic only.
2. Check that it names the one reviewed server, so nothing is sent from any other.
3. Exchange it with Anthropic for a pass that can only ask the model for an answer, in
   one workspace.

There is one attempt at each step, with no retry, stored file, cache, environment setting
or error detail. Anthropic verifies Google's signature; the check here is not proof.

Only the protected root step, agent_installed_operator, calls this, and only for an
approval that names Anthropic and these identifiers. Nothing supplies one yet. The pass
goes onward as `provider_token`.
Any other program on the server could ask Google for the same statement, so the server
also needs deploy/agent-controller/metadata-guard.nft. A pass is not permission to send a
claim, and claims not marked as made up are refused elsewhere, whatever pass is held.
"""

import base64
import json
import math
import os
import re
import sys
import time
from contextlib import closing
from dataclasses import dataclass, fields
from http.client import HTTPConnection, HTTPSConnection

from pydantic import SecretStr

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_https_transport import ANTHROPIC_HOST, _response_length, _tls_context
from ciq_api.agent_private_file import unique

ERROR = "anthropic_pass_unavailable"
PROJECT = "cashlessiq-dev-rush"
# The fixed address avoids a name lookup that could be pointed elsewhere.
METADATA_ADDRESS = "169.254.169.254"
AUDIENCE = "https://api.anthropic.com"
IDENTITY_PATH = (
    "/computeMetadata/v1/instance/service-accounts/default/identity"
    f"?audience={AUDIENCE}&format=full"
)
ISSUER = "https://accounts.google.com"
EXCHANGE_PATH = "/v1/oauth/token"
GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"
SCOPE = "workspace:inference"  # Answers only: no keys, files, members or settings.
METADATA_SECONDS = 2
EXCHANGE_SECONDS = 5
MIN_PASS_SECONDS, MAX_PASS_SECONDS = 60, 600
MIN_IDENTITY_SECONDS, MAX_IDENTITY_SECONDS = 120, 3660
CLOCK_SKEW_SECONDS = 30
MAX_REPLY_BYTES = 16_384

_PART = r"[A-Za-z0-9_-]+"
_JWT = re.compile(rf"{_PART}\.{_PART}\.{_PART}")
_PASS = re.compile(r"sk-ant-oat01-[A-Za-z0-9_-]{16,4096}")
_ACCESS = {
    "organization_id": r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
    "federation_rule_id": r"fdrl_[A-Za-z0-9]{1,64}",
    "service_account_id": r"svac_[A-Za-z0-9]{1,64}",
    "workspace_id": r"wrkspc_[A-Za-z0-9]{1,64}",
    "google_email": rf"[a-z][a-z0-9-]{{4,28}}[a-z0-9]@{PROJECT}\.iam\.gserviceaccount\.com",
    "google_subject": r"[0-9]{15,25}",
    "instance_name": r"[a-z](?:[a-z0-9-]{0,61}[a-z0-9])?",
}


def _require(condition):
    if not condition:
        raise ValueError(ERROR)


@dataclass(frozen=True)
class AnthropicAccess:
    """Reviewed identifiers, none of them secret. Never taken from a request."""

    organization_id: str
    federation_rule_id: str
    service_account_id: str
    workspace_id: str
    google_email: str
    google_subject: str
    instance_name: str

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            _require(type(value) is str and re.fullmatch(_ACCESS[field.name], value))


@dataclass(frozen=True, repr=False)
class AnthropicPass:
    token: SecretStr
    expires_at: int


def _protected_step():
    _require(sys.platform == "linux"
             and os.getresuid() == (0, 0, 0) and os.getresgid() == (0, 0, 0))


def _metadata_connection(timeout):
    return HTTPConnection(METADATA_ADDRESS, 80, timeout=timeout)


def _anthropic_connection(timeout):
    return HTTPSConnection(ANTHROPIC_HOST, 443, timeout=timeout, context=_tls_context())


def _call(connect, seconds, method, path, headers, body=None, *, check):
    """One bounded request. No proxy, redirect or retry; a slow drip is cut off too."""
    end = time.monotonic() + seconds

    def remaining():
        value = end - time.monotonic()
        _require(value > 0)
        return value

    with closing(connect(remaining())) as connection:
        connection.set_debuglevel(0)
        connection.connect()
        sock = connection.sock
        sock.settimeout(remaining())
        connection.request(method, path, body=body, headers={
            **headers, "Accept-Encoding": "identity", "Connection": "close",
        })
        sock.settimeout(remaining())
        with closing(connection.getresponse()) as response:
            _require(response.status == 200)
            check(response)
            raw = b""
            while not response.isclosed():  # Reading the last byte closes it.
                sock.settimeout(remaining())
                chunk = response.read1(MAX_REPLY_BYTES + 1 - len(raw))
                if not chunk:
                    break
                raw += chunk
                _require(len(raw) <= MAX_REPLY_BYTES)
            remaining()
            # A connection cut short must not pass as a complete reply.
            _require(raw and not response.length)
            return raw


def _document(raw):
    document = json.loads(raw, object_pairs_hook=unique)
    _require(type(document) is dict)
    return document


def _segment(text):
    return _document(base64.b64decode(text + "=" * (-len(text) % 4), altchars=b"-_", validate=True))


def _identity(access, now):
    """Google's statement, refused unless it names exactly the reviewed server."""
    def from_google(response):
        _require(response.getheader("Metadata-Flavor") == "Google")

    statement = _call(
        _metadata_connection, METADATA_SECONDS, "GET", IDENTITY_PATH,
        {"Metadata-Flavor": "Google"}, check=from_google,
    ).decode("ascii")
    _require(_JWT.fullmatch(statement))
    header, claims = map(_segment, statement.split(".")[:2])
    _require(header.get("alg") == "RS256")
    _require(claims.get("iss") == ISSUER and claims.get("aud") == AUDIENCE
             and claims.get("email") == access.google_email
             and claims.get("email_verified") is True
             and claims.get("sub") == access.google_subject)
    server = claims["google"]["compute_engine"]
    _require(server["project_id"] == PROJECT and server["instance_name"] == access.instance_name)
    issued, expires = claims.get("iat"), claims.get("exp")
    _require(type(issued) is int and type(expires) is int)
    _require(issued <= now + CLOCK_SKEW_SECONDS
             and MIN_IDENTITY_SECONDS <= expires - now <= MAX_IDENTITY_SECONDS)
    return statement


def anthropic_pass(access: AnthropicAccess, *, clock=time.time) -> AnthropicPass:
    """One pass for the one reviewed server, or one plain refusal with no detail."""
    try:
        _protected_step()  # Before any connection.
        _require(type(access) is AnthropicAccess)
        started = clock()
        _require(type(started) in (int, float) and math.isfinite(started))
        statement = _identity(access, started)
        reply = _document(_call(
            _anthropic_connection, EXCHANGE_SECONDS, "POST", EXCHANGE_PATH,
            {"Content-Type": "application/json", "Accept": "application/json"},
            canonical_json({
                "grant_type": GRANT,
                "assertion": statement,
                "federation_rule_id": access.federation_rule_id,
                "organization_id": access.organization_id,
                "service_account_id": access.service_account_id,
                "workspace_id": access.workspace_id,
            }).encode(),
            check=_response_length,
        ))
        _require(set(reply) == {"access_token", "token_type", "expires_in", "scope"})
        _require(reply["token_type"] == "Bearer" and reply["scope"] == SCOPE)
        # A longer pass means the rule at Anthropic is not the one that was reviewed.
        _require(type(reply["expires_in"]) is int
                 and MIN_PASS_SECONDS <= reply["expires_in"] <= MAX_PASS_SECONDS)
        _require(type(reply["access_token"]) is str and _PASS.fullmatch(reply["access_token"]))
        # Counted from before the first call, so the recorded time is never too late.
        return AnthropicPass(SecretStr(reply["access_token"]),
                             math.floor(started) + reply["expires_in"])
    except Exception:
        # Never pass on the statement, the pass, addresses or a server's error text.
        raise ValueError(ERROR) from None
