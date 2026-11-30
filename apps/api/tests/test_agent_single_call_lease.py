"""Original lease on real private files/locks; only root ownership is simulated."""

import fcntl
import json
import os
import select
import signal
import subprocess
import sys
from datetime import timedelta
from types import SimpleNamespace

import pytest
from test_agent_single_call_inputs import setup as input_setup  # noqa: F401

from ciq_api import agent_single_call_lease as m


@pytest.fixture
def setup(request, monkeypatch):
    s = request.getfixturevalue("input_setup")
    s.parent = s.root / "run" / m.PARENT
    s.parent.mkdir(mode=0o700)
    s.path = s.parent / m.FILE
    monkeypatch.setattr(m, "os", s.fs)
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux"))
    return s


def acquire(s):
    return m.OwnedSingleCallHostLease.acquire(s.pin, s.authority)


def denied(call):
    with pytest.raises(ValueError, match="^" + m.ERROR + "$") as caught:
        call()
    assert caught.value.__suppress_context__


def released(s):
    for fd in set(s.opened):
        with pytest.raises(OSError):
            os.fstat(fd)


def contender(path):
    # A separate interpreter/open description; no inherited lease descriptor,
    # application import, elevated identity, network or service.
    result = subprocess.run((sys.executable, "-I", "-B", "-c", """
import fcntl,os,sys
fd=os.open(sys.argv[1],os.O_RDONLY|os.O_NOFOLLOW)
try:
    try: fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError: sys.exit(7)
finally: os.close(fd)
""", str(path)), stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    assert not result.stdout and not result.stderr
    return result.returncode


def test_real_kernel_exclusion_original_metadata_and_evidence_prevent_readoption(setup):
    s = setup
    owned = acquire(s)
    try:
        assert owned.admit(s.pin) == "fresh"
        value = json.loads(s.path.read_bytes())
        assert value == {"protocol": "ciq-original-host-lease-v1", "activation": "disabled",
                         "pin_sha256": m.hashlib.sha256(s.pin.canonical().encode()).hexdigest()}
        assert s.path.stat().st_mode & 0o7777 == 0o600 and s.path.stat().st_nlink == 1
        assert not os.get_inheritable(owned._fd)
        assert contender(s.path) == 7
        denied(lambda: acquire(s))
        assert owned.admit(s.pin) == "fresh"
    finally:
        owned.close()
    released(s)
    assert contender(s.path) == 0  # Lock release is NOT renewed execution authority.
    assert owned.admit(s.pin) == "denied"
    before = m.identity(s.path.stat()), s.path.read_bytes()
    denied(lambda: acquire(s))
    assert (m.identity(s.path.stat()), s.path.read_bytes()) == before
    owned.close()


@pytest.mark.parametrize("fault", ["platform", "uid", "pin-type", "legacy", "corrupt", "window"])
def test_invalid_acquisition_never_touches_authority_or_files(setup, monkeypatch, fault):
    s = setup
    if fault == "platform":
        monkeypatch.setattr(m.sys, "platform", "darwin")
    elif fault == "uid":
        monkeypatch.setattr(s.fs, "geteuid", lambda: 501)
    elif fault == "pin-type":
        s.pin = s.pin.model_dump()
    elif fault == "legacy":
        s.pin = s.pin.model_copy(update={"protocol": "prepared-single-provider-call-v1",
                                        "address_ipv4": None})
    elif fault == "corrupt":
        s.pin = s.pin.model_copy(update={"reserved_units": True})
    else:
        s.pin = s.pin.model_copy(update={"ends_at": s.pin.starts_at + timedelta(seconds=1)})
    denied(lambda: acquire(s))
    assert not s.opened
    s.authority.admit.assert_not_called()


@pytest.mark.parametrize("answer", ["recovery", "denied", None, True, 1, "fresh "])
def test_external_authority_denies_before_paths(setup, answer):
    s = setup
    s.authority.admit.return_value = answer
    denied(lambda: acquire(s))
    assert not s.opened


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling", "hardlink", "extra"])
def test_retained_or_unknown_parent_entry_blocks_before_new_evidence(setup, kind, tmp_path):
    s = setup
    if kind == "directory":
        s.path.mkdir()
    elif kind in ("symlink", "dangling"):
        target = tmp_path / "private-target"
        if kind == "symlink":
            target.write_bytes(b"PRIVATE")
        s.path.symlink_to(target)
    else:
        (s.parent / "unknown" if kind == "extra" else s.path).write_bytes(b"PRIVATE")
        if kind == "hardlink":
            os.link(s.path, tmp_path / "alias")
    before = list(s.parent.iterdir())
    denied(lambda: acquire(s))
    assert list(s.parent.iterdir()) == before
    released(s)


@pytest.mark.parametrize("fault", ["parent-mode", "run-mode", "parent-symlink", "missing"])
def test_protected_original_ancestry_required(setup, monkeypatch, fault):
    s = setup
    if fault == "parent-mode":
        s.parent.chmod(0o755)
    elif fault == "run-mode":
        s.parent.parent.chmod(0o777)
    else:
        s.parent.rmdir()
        if fault == "parent-symlink":
            s.parent.symlink_to(s.root / "run/ciq-agent-custody", target_is_directory=True)
    denied(lambda: acquire(s))
    assert not s.path.exists()
    released(s)


@pytest.mark.parametrize("fault", ["write", "zero-write", "chmod", "sync", "readback", "lock"])
@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_partial_failure_retains_evidence_releases_every_handle_and_never_retries(
    setup, monkeypatch, fault, failure,
):
    s = setup
    with monkeypatch.context() as patch:
        def fail(*args):
            raise failure("PRIVATE acquisition failure")

        if fault == "lock":
            patch.setattr(m.fcntl, "flock", fail)
        elif fault == "zero-write":
            patch.setattr(s.fs, "write", lambda *args: 0)
        elif fault == "readback":
            patch.setattr(s.fs, "pread", lambda *args: b"PRIVATE incorrect readback")
        else:
            patch.setattr(s.fs, {"write": "write", "chmod": "fchmod", "sync": "fsync"}[fault], fail)
        if failure is KeyboardInterrupt and fault not in ("zero-write", "readback"):
            with pytest.raises(KeyboardInterrupt):
                acquire(s)
        else:
            denied(lambda: acquire(s))
    assert s.path.is_file()
    released(s)
    before = s.path.read_bytes(), m.identity(s.path.stat())
    denied(lambda: acquire(s))
    assert (s.path.read_bytes(), m.identity(s.path.stat())) == before


def test_short_writes_are_completed_before_admission(setup, monkeypatch):
    s = setup
    original = os.write
    monkeypatch.setattr(s.fs, "write", lambda fd, raw: original(fd, raw[:3]))
    owned = acquire(s)
    try:
        assert owned.admit(s.pin) == "fresh"
        assert json.loads(s.path.read_bytes())["activation"] == "disabled"
    finally:
        owned.close()
    released(s)


@pytest.mark.parametrize("fault", ["replacement", "mode", "hardlink", "rewrite", "parent",
                                   "extra", "unlock", "inheritable", "pid", "pin", "expired"])
def test_observed_ownership_loss_permanently_fences_even_after_repair(setup, monkeypatch, fault):
    s = setup
    owned = acquire(s)
    original = s.path.read_bytes()
    try:
        with monkeypatch.context() as patch:
            if fault == "replacement":
                s.path.unlink()
                s.path.write_bytes(original)
                s.path.chmod(0o600)
            elif fault == "mode":
                s.path.chmod(0o640)
            elif fault == "hardlink":
                os.link(s.path, s.root / "alias")
            elif fault == "rewrite":
                before = s.path.stat()
                s.path.write_bytes(original)
                os.utime(s.path, ns=(before.st_atime_ns, before.st_mtime_ns))
            elif fault == "parent":
                s.parent.rename(s.parent.with_name("old-host"))
                s.parent.mkdir(mode=0o700)
                s.path.write_bytes(original)
                s.path.chmod(0o600)
            elif fault == "extra":
                (s.parent / "extra").touch()
            elif fault == "unlock":
                fcntl.flock(owned._fd, fcntl.LOCK_UN)
            elif fault == "inheritable":
                os.set_inheritable(owned._fd, True)
            elif fault == "pid":
                patch.setattr(s.fs, "getpid", lambda: owned._pid + 1)
            elif fault == "expired":
                patch.setattr(m, "datetime", SimpleNamespace(now=lambda zone: s.pin.ends_at))
            pin = s.pin.model_copy(update={"reserved_units": s.pin.reserved_units + 1}) if (
                fault == "pin") else s.pin
            assert owned.admit(pin) == "denied"
        # Even restoring the inode/lock/authority cannot revive this object.
        if fault == "unlock":
            assert contender(s.path) == 0  # Probe did not reacquire the original lock.
            fcntl.flock(owned._fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        elif fault == "mode":
            s.path.chmod(0o600)
        elif fault == "inheritable":
            os.set_inheritable(owned._fd, False)
        s.authority.admit.return_value = "fresh"
        assert owned.admit(s.pin) == "denied"
    finally:
        owned.close()
    released(s)


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_authority_loss_after_create_does_not_return_an_admission_object(setup, failure):
    s = setup
    s.authority.admit.side_effect = ["fresh", "fresh", failure("PRIVATE authority")]
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            acquire(s)
    else:
        denied(lambda: acquire(s))
    assert s.path.is_file()
    released(s)


@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_close_fault_attempts_all_releases_without_removing_evidence(setup, monkeypatch, failure):
    s = setup
    owned = acquire(s)
    expected = [owned._fd, *(entry[2] for entry in reversed(owned._directories))]
    closed = []

    def close(fd):
        closed.append(fd)
        os.close(fd)
        if len(closed) == 1:
            raise failure("PRIVATE release failure")

    monkeypatch.setattr(s.fs, "close", close)
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            owned.close()
    else:
        denied(owned.close)
    assert closed == expected
    assert s.path.is_file() and owned.admit(s.pin) == "denied"
    released(s)


def test_unprepared_object_cannot_admit_or_create_evidence(setup):
    owned = m.OwnedSingleCallHostLease()
    assert owned.admit(setup.pin) == "denied"
    owned.close()
    assert not setup.path.exists()


@pytest.mark.skipif(not hasattr(os, "fork"), reason="original process ownership is POSIX-only")
def test_inherited_object_cannot_admit_and_child_close_does_not_release_parent_lock(setup):
    s = setup
    owned = acquire(s)
    read, write = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            os.close(read)
            allowed = owned.admit(s.pin)
            owned.close()
            os.write(write, allowed.encode())
            os._exit(0)
        except BaseException:
            os._exit(1)
    os.close(write)
    try:
        assert select.select([read], [], [], 5)[0] == [read]
        assert os.read(read, 32) == b"denied"
        waited, code = os.waitpid(child, 0)
        child = None
        assert waited > 0 and code == 0
        assert contender(s.path) == 7 and owned.admit(s.pin) == "fresh"
    finally:
        if child is not None:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        os.close(read)
        owned.close()


@pytest.mark.skipif(not hasattr(os, "fork"), reason="original process ownership is POSIX-only")
def test_sigkill_releases_kernel_lock_but_retained_evidence_still_blocks_new_host(setup):
    s = setup
    read, write = os.pipe()
    command_read, command_write = os.pipe()
    child = os.fork()
    if child == 0:
        try:
            os.close(read)
            os.close(command_write)
            owned = acquire(s)
            os.write(write, b"ready" if owned.admit(s.pin) == "fresh" else b"denied")
            os.read(command_read, 1)  # Parent kills the original owner after ACK.
            os._exit(2)
        except BaseException:
            os._exit(1)
    os.close(write)
    os.close(command_read)
    try:
        assert select.select([read], [], [], 5)[0] == [read]
        assert os.read(read, 32) == b"ready" and contender(s.path) == 7
        before = m.identity(s.path.stat()), s.path.read_bytes()
        os.kill(child, signal.SIGKILL)
        waited, code = os.waitpid(child, 0)
        child = None
        assert waited > 0 and os.WIFSIGNALED(code) and os.WTERMSIG(code) == signal.SIGKILL
        assert contender(s.path) == 0
        denied(lambda: acquire(s))
        assert (m.identity(s.path.stat()), s.path.read_bytes()) == before
    finally:
        if child is not None:
            os.kill(child, signal.SIGKILL)
            os.waitpid(child, 0)
        os.close(read)
        os.close(command_write)


def test_cleanup_cancellation_takes_precedence_and_every_release_is_attempted(setup, monkeypatch):
    s = setup
    owned = acquire(s)
    expected = [owned._fd, *(entry[2] for entry in reversed(owned._directories))]
    closed = []

    def close(fd):
        closed.append(fd)
        os.close(fd)
        if len(closed) == 1:
            raise OSError("PRIVATE first failure")
        if len(closed) == 2:
            raise KeyboardInterrupt("PRIVATE cancellation")

    monkeypatch.setattr(s.fs, "close", close)
    with pytest.raises(KeyboardInterrupt):
        owned.close()
    assert closed == expected and s.path.exists()
    released(s)
