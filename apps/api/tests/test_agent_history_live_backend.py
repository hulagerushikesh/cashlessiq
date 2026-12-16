"""Fixed IAM endpoint and once-only backend checks; dummy material, no network."""

import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from pydantic import SecretStr

from ciq_api import agent_history_live_backend as m
from ciq_api.agent_history_connection import HistoryConnectionProfile
from ciq_api.agent_history_gcs_witness import GCSWitnessProfile
from ciq_api.agent_history_issuer import HistoryCredentialRequest
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


@pytest.fixture
def backend(monkeypatch):
    s = SimpleNamespace(events=[], wall=1000.5)
    s.ca = b"DUMMY public CA"
    digest = hashlib.sha256(s.ca).hexdigest()
    s.store = uuid4()
    s.profiles = tuple(
        HistoryConnectionProfile(
            "history.ciq.example",
            "127.0.0.1",
            5432,
            "history",
            50000,
            "ciq_" + c,
            50001 + i,
            s.store,
            c,
            digest,
        )
        for i, c in enumerate(("writer", "recovery", "host"))
    )
    s.witness = GCSWitnessProfile("ciq-dummy-witness", s.store, "a" * 64, digest)
    s.iam = m.IAMWitnessTokenProfile(
        "ciq-witness@cashlessiq-dev-rush.iam.gserviceaccount.com", digest
    )
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.check = Mock(return_value=True)
    s.coordinates = ("ciq-single-attempt-" + "b" * 32 + ".service", "c" * 32, os.getpid())
    s.attempt.broker_binding = Mock(return_value=s.coordinates)
    s.request = HistoryCredentialRequest(
        "a" * 64, m.enrollment_digest(s.profiles, s.witness), *s.coordinates, "d" * 64
    )
    s.bootstrap = m.DelegatedCredentialBootstrap(
        s.request.sha256,
        1090,
        tuple(SecretStr("DUMMY-password-" + c) for c in ("writer", "recovery", "host")),
        SecretStr("DUMMY-delegation-token"),
    )
    s.acquire = Mock(side_effect=lambda request: s.bootstrap)
    monkeypatch.setattr(m.time, "time", lambda: s.wall)
    s.engines = []

    def prepare(profile, *, ca_pem, password):
        assert ca_pem == s.ca and password == "DUMMY-password-" + profile.channel
        s.events.append("open-" + profile.channel)
        ack = {
            "protocol": "single-call-history-credential-lease-v1",
            "store_id": str(profile.store_id),
            "channel": profile.channel,
            "nonce": s.request.sha256,
            "expires_at": 1090,
            "database_oid": profile.database_oid,
            "database_name": profile.database_name,
            "login_oid": profile.login_oid,
            "login_name": profile.login_name,
            "activation": "disabled",
            "dispatch_allowed": False,
        }
        db = SimpleNamespace(scalar=Mock(return_value=ack))

        @contextmanager
        def begin():
            yield db
            s.events.append("commit-" + profile.channel)

        engine = SimpleNamespace(
            begin=begin,
            close=Mock(side_effect=lambda: s.events.append("close-" + profile.channel)),
            db=db,
        )
        s.engines.append(engine)
        return engine

    s.prepare = Mock(side_effect=prepare)
    monkeypatch.setattr(m.AuthenticatedHistoryEngine, "prepare", s.prepare)
    s.mint = Mock(
        side_effect=lambda *args: (
            s.events.append("mint"),
            (SecretStr("DUMMY-minted-witness-token"), 1120),
        )[1]
    )
    monkeypatch.setattr(m, "mint_witness_token", s.mint)
    s.make = lambda **kw: m.DelegatedHistoryCredentialBackend(
        s.attempt,
        **(
            {
                "history_profiles": s.profiles,
                "witness_profile": s.witness,
                "history_ca_pem": s.ca,
                "iam_profile": s.iam,
                "iam_ca_pem": s.ca,
                "acquire_bootstrap": s.acquire,
            }
            | kw
        ),
    )
    s.owner = s.make()
    return s


def test_three_committed_expiry_proofs_precede_one_real_backend_mint(backend):
    s = backend
    assert not s.acquire.called and not s.prepare.called and not s.mint.called
    grant = s.owner(s.request)
    assert s.events == [
        event + "-" + c
        for c in ("writer", "recovery", "host")
        for event in ("open", "commit", "close")
    ] + ["mint"]
    assert grant.request_sha256 == s.request.sha256 and grant.expires_at == 1090
    assert grant.access_token.get_secret_value() == "DUMMY-minted-witness-token"
    assert "DUMMY" not in repr(grant) + repr(s.bootstrap) + repr(s.owner)
    assert s.acquire.call_args.args == (s.request,)
    for engine, profile in zip(s.engines, s.profiles, strict=True):
        query, args = engine.db.scalar.call_args.args
        assert (
            str(query)
            == "SELECT ciq_agent_history.credential_lease(:store,:channel,:nonce,:expires)"
        )
        assert args == dict(
            store=s.store, channel=profile.channel, nonce=s.request.sha256, expires=1090
        )
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        s.owner(s.request)
    assert s.acquire.call_count == s.mint.call_count == 1
    assert s.owner.close() is False and not s.attempt._closed


@pytest.mark.parametrize(
    "fault",
    [
        "binding",
        "bootstrap-binding",
        "expired",
        "too-long",
        "boolean-expiry",
        "password-type",
        "bad-bearer",
        "source",
        "sql",
        "ack",
        "token-expiry",
        "boundary",
    ],
)
def test_failure_consumes_source_and_withholds_grant(backend, fault):
    s = backend
    request = s.request
    if fault == "binding":
        request = replace(request, coordinator_pid=999999)
    elif fault == "bootstrap-binding":
        s.bootstrap = replace(s.bootstrap, request_sha256="e" * 64)
    elif fault in {"expired", "too-long", "boolean-expiry"}:
        s.bootstrap = replace(
            s.bootstrap,
            expires_at={"expired": 1000, "too-long": 1200, "boolean-expiry": True}[fault],
        )
    elif fault == "password-type":
        s.bootstrap = replace(s.bootstrap, passwords=("PRIVATE",) * 3)
    elif fault == "bad-bearer":
        s.bootstrap = replace(s.bootstrap, delegation_token=SecretStr("PRIVATE\ninvalid"))
    elif fault == "source":
        s.acquire.side_effect = OSError("PRIVATE source")
    elif fault == "sql":
        s.prepare.side_effect = OSError("PRIVATE SQL")
    elif fault == "ack":
        original = s.prepare.side_effect

        def prepare(*a, **kw):
            engine = original(*a, **kw)
            engine.db.scalar.return_value["login_oid"] = 1
            return engine

        s.prepare.side_effect = prepare
    elif fault == "token-expiry":
        s.mint.return_value = None
        s.mint.side_effect = lambda *a: (SecretStr("DUMMY-witness-token"), 1080)
    else:
        s.attempt.check.return_value = False
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        s.owner(request)
    with pytest.raises(ValueError):
        s.owner(s.request)
    if fault != "token-expiry":
        assert not s.mint.called
    for engine in s.engines:
        assert engine.close.call_count == 1


@pytest.mark.parametrize("site", ["source", "sql", "mint"])
def test_cancellation_preserved_without_retry(backend, site):
    s = backend
    getattr(
        s, {"source": "acquire", "sql": "prepare", "mint": "mint"}[site]
    ).side_effect = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        s.owner(s.request)
    with pytest.raises(ValueError):
        s.owner(s.request)
    assert all(e.close.call_count == 1 for e in s.engines)


@pytest.mark.parametrize("field", ["history_ca_pem", "iam_ca_pem"])
def test_mismatched_ca_denied_before_bootstrap(backend, field):
    with pytest.raises(ValueError):
        backend.make(**{field: b"Wrong CA"})
    assert not backend.acquire.called


@pytest.fixture
def iam(monkeypatch):
    s = SimpleNamespace(ca=b"DUMMY CA")
    s.profile = m.IAMWitnessTokenProfile(
        "ciq-witness@cashlessiq-dev-rush.iam.gserviceaccount.com", hashlib.sha256(s.ca).hexdigest()
    )
    s.raw = json.dumps(
        {"accessToken": "DUMMY-minted-token", "expireTime": "1970-01-01T00:18:40Z"}
    ).encode()
    s.reply = SimpleNamespace(
        status=200,
        getheader=lambda key, default: {"Content-Type": "application/json; charset=utf-8"}.get(
            key, default
        ),
        read=Mock(side_effect=lambda maximum: s.raw),
    )
    s.connection = Mock()
    s.connection.getresponse.return_value = s.reply
    s.factory = Mock(return_value=s.connection)
    s.context = Mock()
    monkeypatch.setattr(m.ssl, "SSLContext", Mock(return_value=s.context))
    monkeypatch.setattr(m.http.client, "HTTPSConnection", s.factory)
    monkeypatch.setattr(m.time, "time", lambda: 1000.5)
    s.call = lambda: m.mint_witness_token(s.profile, s.ca, "DUMMY-bootstrap-token")
    return s


def test_fixed_pinned_iam_post_no_discovery_or_delegation_chain(iam):
    s = iam
    token, expiry = s.call()
    assert token.get_secret_value() == "DUMMY-minted-token" and expiry == 1120
    assert s.factory.call_args.args == ("iamcredentials.googleapis.com",)
    assert s.factory.call_args.kwargs == {"context": s.context, "timeout": 2}
    args, kwargs = s.connection.request.call_args
    assert args == (
        "POST",
        "/v1/projects/-/serviceAccounts/"
        "ciq-witness%40cashlessiq-dev-rush.iam.gserviceaccount.com:generateAccessToken",
    )
    assert json.loads(kwargs["body"]) == {"scope": [m.SCOPE], "lifetime": "120s"}
    assert kwargs["headers"]["Authorization"] == "Bearer DUMMY-bootstrap-token"
    assert s.connection.close.call_count == 1


@pytest.mark.parametrize(
    "fault",
    [
        "redirect",
        "oversize",
        "duplicate",
        "extra",
        "expired",
        "far-expiry",
        "bad-token",
        "compressed",
        "wrong-content-type",
        "http",
        "cancel",
    ],
)
def test_iam_rejects_untrusted_reply_and_never_retries(iam, fault):
    s = iam
    if fault == "redirect":
        s.reply.status = 302
    elif fault == "oversize":
        s.raw = b" " * (m.MAX_REPLY + 1)
    elif fault == "duplicate":
        s.raw = (
            b'{"accessToken":"first","accessToken":"second","expireTime":"1970-01-01T00:18:40Z"}'
        )
    elif fault in {"compressed", "wrong-content-type"}:
        s.reply.getheader = lambda key, default: {
            "Content-Encoding": "gzip",
            "Content-Type": "text/html",
        }.get(key, default)
    elif fault in {"http", "cancel"}:
        s.connection.request.side_effect = (
            KeyboardInterrupt() if fault == "cancel" else OSError("PRIVATE")
        )
    else:
        doc = json.loads(s.raw)
        if fault == "extra":
            doc["unexpected"] = True
        elif fault == "bad-token":
            doc["accessToken"] = "PRIVATE\r\ninjection"
        else:
            doc["expireTime"] = "1970-01-01T00:" + ("16:41Z" if fault == "expired" else "30:00Z")
        s.raw = json.dumps(doc).encode()
    with pytest.raises(KeyboardInterrupt if fault == "cancel" else ValueError):
        s.call()
    assert (
        s.factory.call_count
        == s.connection.request.call_count
        == s.connection.close.call_count
        == 1
    )
