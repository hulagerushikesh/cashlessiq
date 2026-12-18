"""Fixed HTTP contract with a stub; no Google account, network or paid requests."""

import hashlib
import json
import ssl
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from uuid import UUID

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from ciq_api import agent_history_gcs_witness as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_history_witness import VersionedWitnessHead, WitnessHead


@pytest.fixture
def setup(monkeypatch):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Public dummy witness CA")])
    now = datetime.now(UTC)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key())
            .serial_number(1).not_valid_before(now-timedelta(days=1))
            .not_valid_after(now+timedelta(days=1))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(key, hashes.SHA256()))
    ca = cert.public_bytes(serialization.Encoding.PEM)
    profile = m.GCSWitnessProfile("ciq-dummy-witness", UUID(int=1), "b"*64,
                                  hashlib.sha256(ca).hexdigest())
    token = Mock(return_value="dummy-access-token-1234")
    witness = m.GCSHistoryWitness(profile, ca_pem=ca, access_token=token)
    head = WitnessHead(profile.store_id, profile.pin_sha256, 0, "c"*64, "d"*64)
    s = SimpleNamespace(witness=witness, profile=profile, ca=ca, token=token, head=head,
                        status=200, raw=None, content_type="application/json", encoding="identity",
                        will_close=True, complete=True)
    def metadata(head, generation=1):
        return {"bucket": profile.bucket, "name": profile.key, "generation": str(generation),
                "metageneration": "1",
                "cacheControl": "no-store", "metadata": {"checkpoint": canonical_json(
                    head.document())}}
    s.metadata = metadata
    s.answer = metadata(head)
    def read(limit):
        raw = s.raw if s.raw is not None else json.dumps(s.answer).encode()
        return raw[:limit]
    def response():
        return SimpleNamespace(status=s.status, read=read, will_close=s.will_close,
            isclosed=lambda: s.complete, getheader=lambda key, default=None:
            {"Content-Type": s.content_type, "Content-Encoding": s.encoding}.get(key, default))
    connection = Mock(getresponse=response)
    s.connection = connection
    s.factory = Mock(return_value=connection)
    monkeypatch.setattr(m.http.client, "HTTPSConnection", s.factory)
    return s


def test_current_authenticated_get_no_historical_generation_or_fallback(setup):
    s = setup
    result = s.witness.read()
    assert result == VersionedWitnessHead(1, s.head)
    args, kwargs = s.factory.call_args
    assert args == ("storage.googleapis.com",) and kwargs["timeout"] == 2
    context = kwargs["context"]
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert context.minimum_version == ssl.TLSVersion.TLSv1_2
    method, path = s.connection.request.call_args.args
    assert method == "GET" and "%2F" in path
    assert parse_qs(urlsplit(path).query) == {"fields": [m.FIELDS]}
    headers = s.connection.request.call_args.kwargs["headers"]
    assert headers["Authorization"] == "Bearer dummy-access-token-1234"
    assert headers["Cache-Control"] == "no-store"
    s.token.assert_called_once_with()
    s.connection.close.assert_called_once_with()


def test_conditional_multipart_post_exact_metadata_and_generation(setup):
    s = setup
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 2)
    assert s.witness.replace(VersionedWitnessHead(1, s.head), pending).head == pending
    method, path = s.connection.request.call_args.args
    assert method == "POST"
    assert parse_qs(urlsplit(path).query) == {
        "uploadType": ["multipart"], "ifGenerationMatch": ["1"],
        "ifMetagenerationMatch": ["1"], "fields": [m.FIELDS]}
    kwargs = s.connection.request.call_args.kwargs
    assert kwargs["headers"]["Content-Type"].startswith("multipart/related; boundary=ciq-witness-")
    assert b'"cacheControl":"no-store"' in kwargs["body"]
    assert len(kwargs["body"]) < 4096


def test_completed_keepalive_reuses_only_transport_with_fresh_token_and_cas(setup):
    s = setup
    s.will_close = False
    original = s.witness.read()
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.token.return_value = "second-fresh-token-1234"
    s.answer = s.metadata(pending, 2)
    assert s.witness.replace(original, pending) == VersionedWitnessHead(2, pending)
    assert s.factory.call_count == 1 and s.token.call_count == 2
    assert s.connection.request.call_args.kwargs["headers"]["Authorization"] == (
        "Bearer second-fresh-token-1234"
    )
    params = parse_qs(urlsplit(s.connection.request.call_args.args[1]).query)
    assert params["ifGenerationMatch"] == ["1"]
    s.connection.close.assert_not_called()
    assert s.witness.close() is False
    s.connection.close.assert_called_once_with()


@pytest.mark.parametrize("fault", ["lost-ack", "incomplete", "disconnected"])
def test_reused_connection_failure_fences_without_reconnect_or_replay(setup, fault):
    s = setup
    s.will_close = False
    original = s.witness.read()
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 2)
    if fault == "lost-ack":
        s.connection.getresponse = Mock(side_effect=OSError("PRIVATE lost response"))
    elif fault == "incomplete":
        s.complete = False
    else:
        s.connection.sock = None
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.replace(original, pending)
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.read()
    assert s.factory.call_count == 1
    assert s.connection.request.call_count == (1 if fault == "disconnected" else 2)
    s.connection.close.assert_called_once_with()


def test_acknowledged_server_close_permits_new_transport_for_distinct_request(setup):
    s = setup
    upstream = s.witness.read()
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 2)
    assert s.witness.replace(upstream, pending).generation == 2
    assert s.factory.call_count == 2 and s.connection.close.call_count == 2


@pytest.mark.parametrize("status", [301, 302, 401, 403, 404, 408, 412, 429, 500, 503])
def test_any_status_fault_is_terminal_without_retry_redirect_or_bootstrap(setup, status):
    s = setup
    s.status = status
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.read()
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.read()
    assert s.factory.call_count == 1 and s.connection.request.call_count == 1


@pytest.mark.parametrize("fault", ["bucket", "name", "generation", "metadata", "cacheControl",
                                   "oversize", "duplicate", "encoding", "content-type"])
def test_malformed_response_fences_without_exposing_private_content(setup, fault):
    s = setup
    if fault == "oversize":
        s.raw = b"x"*(m.MAX_REPLY+1)
    elif fault == "duplicate":
        s.raw = b'{"bucket":"PRIVATE","bucket":"other"}'
    elif fault == "encoding":
        s.encoding = "gzip"
    elif fault == "content-type":
        s.content_type = "text/html"
    else:
        s.answer[fault] = "PRIVATE malformed value"
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        s.witness.read()
    assert s.witness._fenced


@pytest.mark.parametrize("generation", ["0", "01", "-1", "18446744073709551616", 1, True])
def test_generation_must_be_exact_unsigned_nonzero_decimal(setup, generation):
    setup.answer["generation"] = generation
    with pytest.raises(ValueError, match=m.ERROR):
        setup.witness.read()


@pytest.mark.parametrize("change", ["same-generation", "wrong-head", "wrong-scope"])
def test_write_requires_exact_fresh_cas_ack(setup, change):
    s = setup
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 1 if change == "same-generation" else 2)
    if change == "wrong-head":
        s.answer = s.metadata(s.head, 2)
    if change == "wrong-scope":
        pending = replace(pending, store_id=UUID(int=2))
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.replace(VersionedWitnessHead(1, s.head), pending)
    assert s.connection.request.call_count == (0 if change == "wrong-scope" else 1)


def test_denied_head_cannot_be_restored_to_ready(setup):
    s = setup
    denied = replace(s.head, status="denied")
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.replace(VersionedWitnessHead(1, denied), s.head)
    s.factory.assert_not_called()


def test_pending_can_be_denied_and_completion_cannot_overwrite_that_generation(setup):
    s = setup
    pending = replace(s.head, status="pending", reservation="f"*64)
    denied = replace(s.head, status="denied")
    s.answer = s.metadata(denied, 3)
    assert s.witness.replace(VersionedWitnessHead(2, pending), denied).generation == 3
    s.status = 412
    completed = replace(s.head, sequence=1, epoch="f"*64)
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.replace(VersionedWitnessHead(2, pending), completed)
    assert s.connection.request.call_count == 2


def test_metadata_only_change_is_bound_by_both_original_versions(setup):
    s = setup
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 2)
    assert s.witness.replace(VersionedWitnessHead(1, s.head, 7), pending).generation == 2
    query = parse_qs(urlsplit(s.connection.request.call_args.args[1]).query)
    assert query["ifGenerationMatch"] == ["1"] and query["ifMetagenerationMatch"] == ["7"]


def test_new_generation_need_not_be_numerically_greater(setup):
    s = setup
    pending = replace(s.head, status="pending", reservation="e"*64)
    s.answer = s.metadata(pending, 2)
    assert s.witness.replace(VersionedWitnessHead(100, s.head), pending).generation == 2


@pytest.mark.parametrize("token", ["", "short", "x\r\nPRIVATE: bad", "x"*8193, None])
def test_invalid_oauth_never_opens_connection(setup, token):
    setup.token.return_value = token
    with pytest.raises(ValueError, match=m.ERROR):
        setup.witness.read()
    setup.factory.assert_not_called()


def test_fork_and_closed_owners_never_access_token_or_network(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(m.os, "getpid", lambda: s.witness._pid+1)
    with pytest.raises(ValueError, match=m.ERROR):
        s.witness.read()
    s.token.assert_not_called()
    s.factory.assert_not_called()


@pytest.mark.parametrize("changes", [
    {"bucket": "https://other"}, {"bucket": "other/bucket"}, {"bucket": "UPPER"},
    {"store_id": UUID(int=0)}, {"pin_sha256": "bad"}, {"ca_sha256": "A"*64},
])
def test_profile_disallows_arbitrary_endpoints_or_objects(setup, changes):
    with pytest.raises(ValueError):
        replace(setup.profile, **changes).validate()


def test_ca_digest_mismatch_before_any_request(setup):
    with pytest.raises(ValueError):
        m.GCSHistoryWitness(setup.profile, ca_pem=setup.ca+b"bad", access_token=setup.token)
    setup.factory.assert_not_called()
