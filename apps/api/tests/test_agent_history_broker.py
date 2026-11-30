"""Offline failure/ownership contracts; real credentials/exec/systemd tested in CI."""

import array
import os
import struct
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from ciq_api import agent_history_broker as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


@pytest.fixture
def setup(monkeypatch):
    class Connection:
        def __init__(self):
            self.close = Mock()
            self.settimeout = Mock()
            self.recvmsg = Mock()
        def __enter__(self):
            return self
        def __exit__(self, *_):
            self.close()
    s = SimpleNamespace(connection=Connection(), end=102)
    s.selected = m.binding("a"*64, "b"*64,
        "ciq-single-attempt-"+"c"*32+".service", "d"*32, os.getpid())
    s.attempt = OwnedSingleCallBoundary()
    s.attempt.broker_binding = Mock(return_value=(s.selected["unit"], "d"*32, os.getpid()))
    s.closed = []
    s.os = SimpleNamespace(close=Mock(side_effect=s.closed.append), get_inheritable=lambda _: False,
                           getpid=os.getpid)
    s.socket = SimpleNamespace(socket=Connection, SOL_SOCKET=1, SCM_RIGHTS=2,
        SCM_CREDENTIALS=3, MSG_CMSG_CLOEXEC=4, CMSG_SPACE=lambda n: n+8)
    monkeypatch.setattr(m, "os", s.os)
    monkeypatch.setattr(m, "socket", s.socket)
    monkeypatch.setattr(m.time, "monotonic", lambda: 100)
    s.root = Mock()
    s.peer = Mock()
    s.inspect_socket = Mock()
    monkeypatch.setattr(m, "_root", s.root)
    monkeypatch.setattr(m, "_socket", s.inspect_socket)
    monkeypatch.setattr(m, "peer_alive", s.peer)
    return s


def acquire(s):
    return m.acquire(s.connection, peer_pidfd=555, peer_pid=123,
        attempt=s.attempt, pin_sha256="a"*64, enrollment_sha256="b"*64)


def test_client_owns_connection_borrows_pidfd_and_binds_nonce_to_original_invocation(
        setup, monkeypatch):
    s = setup
    send, receive = Mock(), Mock(return_value=777)
    monkeypatch.setattr(m, "_send", send)
    monkeypatch.setattr(m, "_receive", receive)
    assert acquire(s) == 777
    assert not s.closed and s.connection.close.called
    assert s.peer.call_count == 2 and s.attempt.broker_binding.call_count == 2
    wanted = receive.call_args.kwargs["wanted"]
    assert len(wanted["nonce"]) == 64
    assert wanted == s.selected | {"protocol": m.RESPONSE, "nonce": wanted["nonce"]}
    assert [call.args[1]["protocol"] for call in send.call_args_list] == [m.REQUEST, m.ACCEPTED]
    assert "password" not in repr(send.call_args_list)


@pytest.mark.parametrize("fault", ["root", "boundary", "socket", "peer", "receive", "changed",
                                  "post-peer", "ack", "cancel"])
def test_client_denies_once_closes_response_and_preserves_cancel(setup, monkeypatch, fault):
    s = setup
    send, receive = Mock(), Mock(return_value=777)
    monkeypatch.setattr(m, "_send", send)
    monkeypatch.setattr(m, "_receive", receive)
    if fault == "root":
        s.root.side_effect = ValueError()
    elif fault == "boundary":
        s.attempt.broker_binding.side_effect = ValueError()
    elif fault == "socket":
        s.inspect_socket.side_effect = ValueError()
    elif fault == "peer":
        s.peer.side_effect = ValueError()
    elif fault == "receive":
        receive.side_effect = ValueError("DUMMY private")
    elif fault == "changed":
        s.attempt.broker_binding.side_effect = [s.attempt.broker_binding.return_value,
                                              (s.selected["unit"], "e"*32, 123)]
    elif fault == "post-peer":
        s.peer.side_effect = [None, ValueError()]
    elif fault == "ack":
        send.side_effect = [None, OSError("DUMMY private")]
    else:
        s.peer.side_effect = [None, KeyboardInterrupt()]
    with pytest.raises(KeyboardInterrupt if fault == "cancel" else ValueError,
                       match=None if fault == "cancel" else "^"+m.ERROR+"$"):
        acquire(s)
    assert s.connection.close.called
    assert s.closed == ([777] if fault in ("changed", "post-peer", "ack", "cancel") else [])
    assert receive.call_count <= 1 and send.call_count <= 2


def packet(s, raw=None, rights=(), credentials=None, flags=0, extra=()):
    controls = [(1, 3, credentials or struct.pack("3i", 123, 0, 0))]
    if rights:
        controls += [(1, 2, array.array("i", rights).tobytes())]
    s.connection.recvmsg.return_value = (raw or canonical_json(s.selected).encode(),
                                        controls + list(extra), flags, None)


@pytest.mark.parametrize("fault", ["uid", "gid", "pid", "truncated", "extra-fd", "no-fd",
    "extra-control", "duplicate-key", "noncanonical", "wrong-binding", "oversized", "empty"])
def test_malformed_or_unauthenticated_packets_close_all_received_descriptors(setup, fault):
    s, raw, rights, creds, flags, extra = setup, None, (777,), None, 0, ()
    if fault in ("uid", "gid", "pid"):
        creds = struct.pack("3i", 124 if fault == "pid" else 123,
                            1 if fault == "uid" else 0, 1 if fault == "gid" else 0)
    elif fault == "truncated":
        flags = 8
    elif fault == "extra-fd":
        rights = (777, 778)
    elif fault == "no-fd":
        rights = ()
    elif fault == "extra-control":
        extra = ((1, 9, b"DUMMY"),)
    elif fault == "duplicate-key":
        raw = b'{"x":1,"x":1}'
    elif fault == "noncanonical":
        raw = canonical_json(s.selected).encode()+b"\n"
    elif fault == "wrong-binding":
        raw = canonical_json(s.selected | {"invocation": "e"*32}).encode()
    elif fault == "oversized":
        raw = b"x"*(m.MAX_PACKET+1)
    packet(s, raw, rights, creds, flags, extra)
    if fault == "empty":
        current = s.connection.recvmsg.return_value
        s.connection.recvmsg.return_value = (b"", *current[1:])
    with pytest.raises((ValueError, TypeError)):
        m._receive(s.connection, peer_pid=123, wanted=s.selected, descriptor=True, end=s.end)
    assert s.closed == list(rights)


def test_authenticated_packet_transfers_one_cloexec_descriptor_without_closing_it(setup):
    s = setup
    packet(s, rights=(777,))
    assert m._receive(s.connection, peer_pid=123, wanted=s.selected,
                      descriptor=True, end=s.end) == 777
    assert not s.closed
    assert s.connection.recvmsg.call_args.args[2] == s.socket.MSG_CMSG_CLOEXEC


@pytest.mark.parametrize("fault", [None, "request", "check", "delivery", "send", "ack", "cancel"])
def test_server_authenticates_before_delivery_and_releases_capsule(setup, monkeypatch, fault):
    s = setup
    request = s.selected | {"protocol": m.REQUEST, "nonce": "e"*64}
    receive = Mock(side_effect=[request, {}])
    check, deliver, send = Mock(return_value=True), Mock(return_value=777), Mock()
    monkeypatch.setattr(m, "_receive", receive)
    monkeypatch.setattr(m, "_send", send)
    if fault == "request":
        receive.side_effect = ValueError("DUMMY unauthenticated")
    elif fault == "check":
        check.side_effect = [True, False]
    elif fault == "delivery":
        deliver.side_effect = ValueError("DUMMY source")
    elif fault == "send":
        send.side_effect = ValueError("DUMMY send")
    elif fault == "ack":
        receive.side_effect = [request, ValueError("DUMMY ack")]
    elif fault == "cancel":
        receive.side_effect = [request, KeyboardInterrupt()]
    def serve():
        m.serve_once(s.connection, peer_pidfd=555, selected=s.selected,
                     check=check, deliver=deliver)
    if fault:
        with pytest.raises(KeyboardInterrupt if fault == "cancel" else ValueError):
            serve()
    else:
        serve()
    assert deliver.call_count == int(fault not in ("request", "check"))
    assert s.closed == ([] if fault in ("request", "check", "delivery") else [777])
    assert s.connection.close.called


def test_cleanup_attempts_both_releases_and_does_not_mask_active_cancellation(setup):
    s = setup
    s.os.close.side_effect = OSError("DUMMY close")
    try:
        raise KeyboardInterrupt()
    except KeyboardInterrupt:
        m._cleanup(s.connection, 777)
    assert s.connection.close.called
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        m._cleanup(s.connection, 777)


def test_delivery_callback_consumes_socket_before_exchange_and_rejects_fork(setup, monkeypatch):
    s = setup
    exchange = Mock(side_effect=ValueError("DUMMY exchange"))
    monkeypatch.setattr(m, "acquire", exchange)
    delivery = m.BrokerDelivery(s.connection, peer_pidfd=555, peer_pid=123)
    with pytest.raises(ValueError):
        delivery(s.attempt, "a"*64, "b"*64)
    with pytest.raises(ValueError):
        delivery(s.attempt, "a"*64, "b"*64)
    exchange.assert_called_once()
    unused = m.BrokerDelivery(s.connection, peer_pidfd=555, peer_pid=123)
    s.os.getpid = lambda: os.getpid()+1
    with pytest.raises(ValueError):
        unused(s.attempt, "a"*64, "b"*64)
    with pytest.raises(ValueError):
        unused.close()
    assert unused._connection is s.connection
    s.os.getpid = os.getpid
    unused.close()
    assert unused._connection is None and s.connection.close.called


def test_socket_close_failure_never_transfers_response_descriptor(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(m, "_send", Mock())
    monkeypatch.setattr(m, "_receive", Mock(return_value=777))
    s.connection.close.side_effect = OSError("DUMMY socket close")
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        acquire(s)
    assert s.closed == [777]


def test_cancellation_keeps_priority_over_socket_close_failure(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(m, "_send", Mock())
    monkeypatch.setattr(m, "_receive", Mock(side_effect=KeyboardInterrupt()))
    s.connection.close.side_effect = OSError("DUMMY socket close")
    with pytest.raises(KeyboardInterrupt):
        acquire(s)
