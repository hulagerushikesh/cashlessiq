"""Canned Google and Anthropic sign-in replies for the disposable pair rehearsal.

Everything here is made up. The servers listen only inside a private network that has no
route out, so neither company is contacted. They check each request exactly, but they do
not show that either company would accept it.
"""

import base64
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, HTTPServer
from threading import Thread
from time import time

METADATA_ADDRESS = "169.254.169.254"
PASS = "sk-ant-oat01-" + "DUMMY-installed-pair-pass"
ACCESS = {
    "organization_id": "00000000-0000-4000-8000-000000000001",
    "federation_rule_id": "fdrl_DUMMYrule",
    "service_account_id": "svac_DUMMYaccount",
    "workspace_id": "wrkspc_DUMMYworkspace",
    "google_email": "ciq-offline-only@cashlessiq-dev-rush.iam.gserviceaccount.com",
    "google_subject": "1" * 21,
    "instance_name": "ciq-offline-rehearsal",
}
IDENTITY = (
    "/computeMetadata/v1/instance/service-accounts/default/identity"
    "?audience=https://api.anthropic.com&format=full"
)
ASKED, EXCHANGED = "google-identity", "anthropic-exchange"
EXCHANGE_EVENTS = [ASKED, "provider-tls", EXCHANGED]
_APPROVED = {"anthropic_access": ACCESS}
# Name: what the input holds, how the canned servers behave, and all that may happen.
REFUSALS = {
    "pasted-key": ({"provider_token": PASS}, {}, []),
    "unapproved-workspace": (
        {"anthropic_access": {**ACCESS, "workspace_id": "wrkspc_DUMMYother"}}, {}, [],
    ),
    "another-server": (_APPROVED, {"instance_name": "ciq-history-test"}, [ASKED]),
    "anthropic-refuses": (_APPROVED, {"status": 401}, EXCHANGE_EVENTS),
    "pass-too-short": (_APPROVED, {"expires_in": 75}, EXCHANGE_EVENTS),
    "wider-permission": (_APPROVED, {"scope": "workspace:developer"}, EXCHANGE_EVENTS),
}


def _segment(document):
    return base64.urlsafe_b64encode(json.dumps(document).encode()).rstrip(b"=").decode()


def statement(instance_name=ACCESS["instance_name"], *, now=None):
    """Google's shape with a dummy signature; only Anthropic could check a real one."""
    now = int(time() if now is None else now)
    claims = {
        "iss": "https://accounts.google.com",
        "aud": "https://api.anthropic.com",
        "azp": ACCESS["google_subject"],
        "sub": ACCESS["google_subject"],
        "email": ACCESS["google_email"],
        "email_verified": True,
        "iat": now,
        "exp": now + 3600,
        "google": {
            "compute_engine": {
                "project_id": "cashlessiq-dev-rush",
                "project_number": 1,
                "zone": "asia-south1-a",
                "instance_id": "1",
                "instance_name": instance_name,
                "instance_creation_timestamp": 1,
            }
        },
    }
    header = {"alg": "RS256", "kid": "DUMMY", "typ": "JWT"}
    return ".".join((_segment(header), _segment(claims), "DUMMY-signature"))


def _send(handler, status, content_type, data, extra=()):
    handler.send_response(status)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    for name, value in extra:
        handler.send_header(name, value)
    handler.end_headers()
    handler.wfile.write(data)


def reply_to_exchange(handler, events, control):
    """Anthropic's sign-in address: one exact request, one pass or one refusal."""
    length = int(handler.headers.get("Content-Length", "0"))
    asked = json.loads(handler.rfile.read(length)) if 0 < length < 8192 else None
    # The exact statement the metadata server just gave, and never a key.
    expected = {
        "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
        "assertion": control.get("issued"),
        **{
            name: ACCESS[name]
            for name in (
                "federation_rule_id", "organization_id", "service_account_id", "workspace_id",
            )
        },
    }
    if (
        handler.headers.get("Host") != "api.anthropic.com"
        or handler.headers.get("Content-Type") != "application/json"
        or handler.headers.get("Authorization") is not None
        or handler.headers.get("x-api-key") is not None
        or asked != expected
        or not expected["assertion"]
    ):
        events.append("unexpected-exchange")
        handler.send_error(400)
        return
    control["issued"] = None  # Each statement is exchanged once.
    events.append(EXCHANGED)
    status = control.get("status", 200)
    document = {"error": "invalid_grant"} if status != 200 else {
        "access_token": PASS,
        "token_type": "Bearer",
        "expires_in": control.get("expires_in", 600),
        "scope": control.get("scope", "workspace:inference"),
    }
    _send(handler, status, "application/json", json.dumps(document).encode())


@contextmanager
def metadata_server(events, control, run, *, bind=(METADATA_ADDRESS, 80)):
    """Google's metadata address, added to the private network's own loopback only."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if (
                self.path != IDENTITY
                or self.headers.get("Metadata-Flavor") != "Google"
                or self.headers.get("Host") != METADATA_ADDRESS
            ):
                events.append("unexpected-metadata")
                self.send_error(403)
                return
            events.append(ASKED)
            control["issued"] = statement(control.get("instance_name", ACCESS["instance_name"]))
            _send(self, 200, "text/html", control["issued"].encode(),
                  [("Metadata-Flavor", "Google")])

    run("ip", "address", "add", METADATA_ADDRESS + "/32", "dev", "lo")
    try:
        server = HTTPServer(bind, Handler)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(timeout=3)
            server.server_close()
            assert not thread.is_alive()
    finally:
        run("ip", "address", "del", METADATA_ADDRESS + "/32", "dev", "lo")
