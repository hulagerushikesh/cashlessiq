"""Actual Linux seals/SCM credentials; dummy material, no cloud or host activation."""

import os
import sys

import pytest

if (
    sys.platform != "linux"
    or os.geteuid() != 0
    or os.environ.get("GITHUB_ACTIONS") != "true"
    or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
    or os.environ.get("CIQ_HISTORY_CREDENTIAL_TEST") != "1"
):
    pytest.skip("disposable root Linux handoff only", allow_module_level=True)

import array
import hashlib
import socket
from unittest.mock import Mock

from ciq_api import agent_installed_handoff as m
from ciq_api.agent_history_issuer import _publish


@pytest.fixture
def pair():
    client, source = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
    client.settimeout(1)
    source.settimeout(1)
    client.setsockopt(socket.SOL_SOCKET, socket.SO_PASSCRED, 1)
    owner = m.InstalledHandoff()
    owner._socket, owner._peer = client, os.getpid()
    # Only external systemd peer admission is synthetic in this kernel test.
    # Real original boundaries remain covered by their separate systemd suite.
    owner.check = Mock()
    try:
        yield owner, source
    finally:
        owner.close()
        source.close()


def test_actual_root_rights_and_seals_ignore_shared_offset_and_consume_once(pair):
    owner, source = pair
    request = {
        "protocol": "ciq-installed-handoff-v1",
        "phase": "credentials",
        "challenge": {"nonce": "a" * 64},
    }
    doc = {"DUMMY": "ephemeral credential material"}
    m.send_handoff(source, request, doc)
    assert owner.exchange("credentials", {"nonce": "a" * 64}) == doc
    assert source.recv(2048) == m.canonical(request)
    assert owner.check.call_count == 2
    with pytest.raises(ValueError):
        owner.exchange("credentials", {})


@pytest.mark.parametrize(
    "fault", ["unsealed", "permissions", "extra-handles", "wrong-challenge", "extra-ancillary"]
)
def test_invalid_kernel_handoff_closes_every_delivered_handle(pair, monkeypatch, fault):
    owner, source = pair
    request = {"protocol": "ciq-installed-handoff-v1", "phase": "credentials", "challenge": {}}
    raw = m.canonical({"DUMMY": "private"})
    if fault == "unsealed":
        fd = os.memfd_create("ciq-dummy-unsealed", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
        os.fchmod(fd, 0o600)
        os.write(fd, raw)
    else:
        fd = _publish(raw)
    try:
        if fault == "permissions":
            os.fchmod(fd, 0o644)
        reply = m.canonical(
            {
                "protocol": "ciq-installed-handoff-v1",
                "request_sha256": "f" * 64
                if fault == "wrong-challenge"
                else hashlib.sha256(m.canonical(request)).hexdigest(),
            }
        )
        rights = [fd, fd] if fault == "extra-handles" else [fd]
        source.sendmsg([reply], [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", rights))])
        before = set(os.listdir("/proc/self/fd"))
        if fault == "extra-ancillary":
            # Wrong original sender identity rejects actual kernel credentials.
            owner._peer += 1
        with pytest.raises(ValueError):
            owner.exchange("credentials", {})
        assert set(os.listdir("/proc/self/fd")) == before
    finally:
        os.close(fd)


def test_actual_sealed_reader_owns_fd_on_invalid_json_and_preserves_cancellation(monkeypatch):
    fd = _publish(b'{"a":1,"a":2}')
    with pytest.raises(ValueError):
        m.read_sealed(fd)
    with pytest.raises(OSError):
        os.fstat(fd)
    fd = _publish(b'{"a":1}')
    monkeypatch.setattr(m.json, "loads", Mock(side_effect=KeyboardInterrupt()))
    with pytest.raises(KeyboardInterrupt):
        m.read_sealed(fd)
    with pytest.raises(OSError):
        os.fstat(fd)
