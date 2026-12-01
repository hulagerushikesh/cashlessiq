"""Real journal capture and Unix frames; OS/root/cgroup and SQL are fixtures.

No production issuance, external service, native executable or Mac privilege use.
The separate Linux acceptance must prove actual kernel identities and commits.
"""

import os
import select
import tempfile
import threading
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from test_agent_single_call_peer import DIGEST, USAGE, reviewed_pin

from ciq_api import agent_single_call_history_bridge as m
from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from ciq_api.agent_single_call_history_files import capture_single_call_history
from ciq_api.agent_single_call_journal import SingleCallJournal
from ciq_api.agent_single_call_role import OwnedSingleCallRole


@pytest.fixture
def setup(tmp_path, monkeypatch):
    socket_root = tempfile.TemporaryDirectory(prefix="ciq-barrier-", dir="/tmp")
    monkeypatch.setattr(m, "ENDPOINT", Path(socket_root.name) / "history.sock")
    s = SimpleNamespace(pin=reviewed_pin().model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1"}),
        events=[], records=[], fault=None, threads=[], clients=[])
    s.journal = SingleCallJournal.provision(tmp_path / "retained", s.pin)
    s.directory = os.open(s.journal.directory, os.O_RDONLY | os.O_DIRECTORY)
    s.store = uuid4()
    def capture(fd, *, owner_uid, pin):
        assert owner_uid == 53003
        return capture_single_call_history(fd, owner_uid=os.getuid(), pin=pin)
    monkeypatch.setattr(m, "capture_single_call_history", capture)
    monkeypatch.setattr(m, "_guard", lambda uid: None)
    monkeypatch.setattr(m, "_parents", lambda: None)
    monkeypatch.setattr(m, "_directory_identity", lambda fd: (
        os.fstat(fd).st_dev, os.fstat(fd).st_ino))
    monkeypatch.setattr(m, "_socket_identity", lambda item: (item.st_dev, item.st_ino))
    monkeypatch.setattr(m, "_alive", Mock())
    monkeypatch.setattr(m, "peer_alive", Mock())
    s.ready = recovery.digest(capture(s.directory, owner_uid=53003, pin=s.pin).record)
    s.boundary = OwnedSingleCallBoundary()
    s.boundary.check = Mock(return_value=True)
    s.boundary.broker_binding = lambda: ("ciq-single-attempt-"+"a"*32+".service",
                                        "b"*32, os.getpid())
    s.writer = m.WitnessedHistoryEngine(Mock(), Mock(), s.pin, store_id=s.store, channel="writer")
    s.role = OwnedSingleCallRole("receipt")
    s.role.receipt_member = Mock(return_value=True)
    class Kernel:
        def __getattr__(self, key):
            return getattr(os, key)
        def getresuid(self):
            return (0, 0, 0)
        getresgid = getresuid
        def pidfd_open(self, pid, flags):
            s.events.append("pidfd")
            return os.open("/dev/null", os.O_RDONLY)
    monkeypatch.setattr(m, "os", Kernel())
    def peer(connection, uid, pid=None):
        s.events.append("root-auth" if uid == 0 else "receipt-auth")
        if s.fault == "peer":
            raise PermissionError("DUMMY rejected OS identity")
        return os.getpid() if uid == 0 else 42001
    monkeypatch.setattr(m, "_peer", peer)
    def append(writer, pin, *, store_id, record, previous_sha256):
        assert writer is s.writer and pin == s.pin and store_id == s.store
        assert previous_sha256 == (recovery.digest(s.records[-1]) if s.records else s.ready)
        s.events.append("append")
        if s.fault == "before-commit":
            raise OSError("DUMMY outside reservation failed")
        s.records.append(record)
        s.events.append("commit")
        if s.fault == "after-commit":
            raise OSError("DUMMY lost committed ACK")
    monkeypatch.setattr(m, "append_single_call_history", append)
    s.bridge = m.OwnedReceiptHistoryBridge.prepare(s.pin, writer=s.writer, store_id=s.store,
        attempt=s.boundary, journal_directory_fd=s.directory, ready_sha256=s.ready)
    def client(binding=None):
        value = m.ReceiptHistoryClient(s.pin, binding or s.bridge.binding, s.directory)
        s.clients.append(value)
        return value
    def exchange(client, phase, *, denied=False):
        errors = []
        def run():
            try:
                client.commit(phase)
                s.events.append("receipt-ack")
            except BaseException as error:
                errors.append(error)
        thread = threading.Thread(target=run)
        s.threads.append(thread)
        thread.start()
        assert select.select([s.bridge._listener], [], [], 1)[0]
        if denied:
            with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
                s.bridge.poll(s.role)
        else:
            assert s.bridge.poll(s.role)
        thread.join(3)
        assert not thread.is_alive()
        assert bool(errors) == denied
        if errors:
            assert type(errors[0]) is ValueError and str(errors[0]) == m.ERROR
        return errors
    s.client, s.exchange = client, exchange
    yield s
    for thread in s.threads:
        thread.join(3)
        assert not thread.is_alive()
    for client in s.clients:
        client.close()
    s.bridge.close()
    os.close(s.directory)
    socket_root.cleanup()


def test_actual_capture_commits_original_next_records_before_both_receipt_acks(setup):
    s = setup
    client = s.client()
    assert not s.bridge.poll(s.role) and not s.events and not s.records
    for phase in ("issued", "observed"):
        if phase == "issued":
            s.journal.issue(now=datetime.now(UTC))
        else:
            s.journal.observe_digest(DIGEST, provider_run_id="DUMMY-provider", usage=USAGE)
        s.exchange(client, phase)
        assert s.events[-2:] == ["commit", "receipt-ack"]
        assert recovery.retained_history(s.records[-1], recovery.digest(s.records[-1]), s.pin
                                         ).phase == phase
    assert len(s.records) == 2 and s.events.count("pidfd") == 3  # Two client, one root.
    assert s.bridge._role is s.role
    assert not s.bridge.close() and not s.bridge.close()
    assert m.ENDPOINT.exists()  # Original evidence is never unlinked by close.


@pytest.mark.parametrize("fault", ["before-commit", "after-commit", "member", "peer",
    "wrong-binding", "wrong-digest", "boundary", "lost-ack", "cancel"])
def test_uncertainty_never_replies_or_retries_and_keeps_local_issue(setup, monkeypatch, fault):
    s = setup
    s.journal.issue(now=datetime.now(UTC))
    binding = s.bridge.binding
    if fault == "wrong-binding":
        binding = binding.model_copy(update={"nonce": "c"*64})
    client = s.client(binding)
    if fault == "member":
        s.role.receipt_member.side_effect = ValueError("DUMMY foreign role leaf")
    elif fault == "wrong-digest":
        original = s.bridge._capture
        s.bridge._capture = lambda phase: original(phase).replace(b'"issued"', b'"ready"')
    elif fault == "boundary":
        s.boundary.check.return_value = False
    elif fault == "lost-ack":
        original = m._send
        def send(connection, marker, value, end):
            if marker == m.RESPONSE:
                raise OSError("DUMMY lost outside ACK")
            return original(connection, marker, value, end)
        monkeypatch.setattr(m, "_send", send)
    elif fault == "cancel":
        monkeypatch.setattr(m, "append_single_call_history", Mock(side_effect=KeyboardInterrupt()))
    else:
        s.fault = fault
    if fault == "peer":
        s.fault = None  # Deny the root's receipt authentication only.
        original = m._peer
        def peer(conn, uid, pid=None):
            if uid == 53003:
                raise PermissionError()
            return original(conn, uid, pid)
        monkeypatch.setattr(m, "_peer", peer)
    if fault == "cancel":
        errors = []
        thread = threading.Thread(target=lambda: _client_error(client, errors))
        s.threads.append(thread)
        thread.start()
        assert select.select([s.bridge._listener], [], [], 1)[0]
        with pytest.raises(KeyboardInterrupt):
            s.bridge.poll(s.role)
        thread.join(3)
        assert not thread.is_alive() and len(errors) == 1
    else:
        s.exchange(client, "issued", denied=True)
    assert s.journal.status().phase == "issued" and "receipt-ack" not in s.events
    assert len(s.records) == int(fault in {"after-commit", "lost-ack"})
    before = list(s.events)
    with pytest.raises(ValueError):
        s.bridge.poll(s.role)
    with pytest.raises(ValueError):
        client.commit("issued")
    assert s.events == before


def _client_error(client, errors):
    try:
        client.commit("issued")
    except BaseException as error:
        errors.append(error)


def test_changed_listener_and_original_directory_deny_before_payload(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(m, "_socket_identity", lambda item: ("replacement",))
    with pytest.raises(ValueError):
        s.bridge.poll(s.role)
    assert not s.records and not s.events


def test_fork_denies_before_original_owner_or_synchronization(setup, monkeypatch):
    s = setup
    client = s.client()
    original_pid = os.getpid()
    monkeypatch.setattr(m.os, "getpid", lambda: original_pid+1)
    for method in (lambda: s.bridge.poll(s.role), s.bridge.close,
                   lambda: client.commit("issued"), client.close):
        with pytest.raises(ValueError):
            method()
    assert not s.bridge._closed and not client._closed and not s.events
    monkeypatch.setattr(m.os, "getpid", lambda: original_pid)


def test_raw_writer_or_wrong_enrollment_never_binds(setup):
    s = setup
    for change in ({"writer": Mock()}, {"ready_sha256": "e"*64}, {"store_id": uuid4()}):
        kwargs = dict(writer=s.writer, store_id=s.store, attempt=s.boundary,
                      journal_directory_fd=s.directory, ready_sha256=s.ready)
        with pytest.raises(ValueError, match=m.ERROR):
            m.OwnedReceiptHistoryBridge.prepare(s.pin, **(kwargs | change))
    assert s.bridge.poll(s.role) is False and not s.records


def test_same_receipt_pid_and_original_role_required_for_second_phase(setup):
    s = setup
    client = s.client()
    s.journal.issue(now=datetime.now(UTC))
    s.exchange(client, "issued")
    s.journal.observe_digest(DIGEST, provider_run_id="DUMMY-provider", usage=USAGE)
    impostor = OwnedSingleCallRole("receipt")
    impostor.receipt_member = Mock(return_value=True)
    s.role = impostor
    s.exchange(client, "observed", denied=True)
    assert len(s.records) == 1 and s.journal.status().phase == "observed"
