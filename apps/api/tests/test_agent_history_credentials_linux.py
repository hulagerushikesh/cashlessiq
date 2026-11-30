"""Actual anonymous Linux seals with public dummy credentials; no services/I/O."""

import os
import sys

import pytest

if (sys.platform != "linux" or os.geteuid() != 0
        or os.environ.get("GITHUB_ACTIONS") != "true"
        or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
        or os.environ.get("CIQ_HISTORY_CREDENTIAL_TEST") != "1"):
    pytest.skip("disposable Linux credential acceptance only", allow_module_level=True)

import fcntl
import time
from unittest.mock import Mock

from test_agent_history_credentials import document

from ciq_api import agent_history_credentials as m
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary


@pytest.fixture
def capsule():
    doc = document()
    doc.update(issued_at=int(time.time()), expires_at=int(time.time())+120)
    raw = canonical_json(doc).encode()
    fd = os.memfd_create("ciq-dummy-history-credentials", os.MFD_CLOEXEC | os.MFD_ALLOW_SEALING)
    os.fchmod(fd, 0o600)
    assert os.write(fd, raw) == len(raw)
    original = os.fstat(fd)
    boundary = OwnedSingleCallBoundary()
    boundary.check = Mock(return_value=True)  # Real boundary accepted in its separate systemd job.
    yield fd, doc, boundary
    # receive transfers/closes the original FD. Never close a reused number here.
    try:
        current = os.fstat(fd)
    except OSError:
        pass
    else:
        if (current.st_dev, current.st_ino) == (original.st_dev, original.st_ino):
            os.close(fd)


def seal(fd):
    fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW
                | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL)


def receive(capsule):
    fd, doc, boundary = capsule
    return m.SealedHistoryCredentials.receive(fd, attempt=boundary,
        pin_sha256=doc["pin_sha256"], enrollment_sha256=doc["enrollment_sha256"])


def test_actual_seals_preserve_bytes_not_shared_offset_and_close_transferred_fd(capsule):
    fd, doc, _ = capsule
    seal(fd)
    os.lseek(fd, 7, os.SEEK_SET)
    for mutate in (lambda: os.pwrite(fd, b"x", 0), lambda: os.ftruncate(fd, 0),
                   lambda: os.ftruncate(fd, os.fstat(fd).st_size+1)):
        with pytest.raises(OSError):
            mutate()
    owner = receive(capsule)
    with pytest.raises(OSError):
        os.fstat(fd)
    assert owner.access_token() == doc["access_token"]
    assert owner.password("host") == doc["passwords"]["host"]
    owner.close()


@pytest.mark.parametrize("fault", ["unsealed", "partial", "inheritable", "permissions"])
def test_actual_exposed_or_mutable_descriptor_refused_and_closed(capsule, fault):
    fd, _, _ = capsule
    if fault == "partial":
        fcntl.fcntl(fd, fcntl.F_ADD_SEALS, fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK)
    elif fault != "unsealed":
        seal(fd)
    if fault == "inheritable":
        os.set_inheritable(fd, True)
    elif fault == "permissions":
        os.fchmod(fd, 0o644)
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        receive(capsule)
    with pytest.raises(OSError):
        os.fstat(fd)


def test_actual_boundary_denial_still_closes_transferred_descriptor(capsule):
    fd, _, boundary = capsule
    seal(fd)
    boundary.check.return_value = False
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        receive(capsule)
    with pytest.raises(OSError):
        os.fstat(fd)
