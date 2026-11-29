"""Real protected temporary files, synthetic pins; no provider or live journal."""

import os
import stat

import pytest
import test_agent_single_call_journal as fixtures
from test_agent_single_call_journal import NOW, RAW, USAGE

from ciq_api import agent_single_call_history_files as files
from ciq_api import agent_single_call_recovery as recovery

pin = fixtures.pin
retained = fixtures.retained


@pytest.fixture
def directory(retained):
    descriptor = os.open(retained.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield descriptor
    finally:
        os.close(descriptor)


def capture(directory, retained, **kwargs):
    return files.capture_single_call_history(
        directory, owner_uid=os.getuid(), pin=retained._pin, **kwargs,
    )


def denied(call):
    with pytest.raises(ValueError, match=f"^{files.ERROR}$") as caught:
        call()
    assert caught.value.__suppress_context__


@pytest.mark.parametrize("phase", ["ready", "issued", "observed"])
def test_read_original_bytes_without_mutation_or_disclosing_them(retained, directory, phase):
    if phase != "ready":
        retained.issue(now=NOW)
    if phase == "observed":
        retained.observe(RAW, provider_run_id="private", usage=USAGE)
    original = retained.path.read_bytes()
    before = files.identity(retained.path.stat())
    result = capture(directory, retained)
    assert result.image == original
    assert result.record == recovery.retain_single_call_history(original, retained._pin)
    assert repr(result) == "CapturedHistory()"
    assert files.identity(retained.path.stat()) == before
    assert retained.path.read_bytes() == original
    assert os.fstat(directory).st_ino == retained.directory.stat().st_ino
    assert list(retained.directory.iterdir()) == [retained.path]


@pytest.mark.parametrize("fault", [
    "symlink", "hardlink", "directory", "fifo", "mode", "directory-mode", "missing",
    "short", "oversize", "corrupt", "wal", "rollback", "shm", "extra", "wrong-owner",
])
def test_refuse_unsafe_sources_and_sidecars_without_repair(retained, directory, tmp_path, fault):
    if fault in ("symlink", "directory", "fifo", "missing"):
        retained.path.unlink()
    if fault == "symlink":
        target = tmp_path / "private-target"
        target.write_bytes(b"private")
        retained.path.symlink_to(target)
    elif fault == "hardlink":
        os.link(retained.path, tmp_path / "alias")
    elif fault == "directory":
        retained.path.mkdir(mode=0o600)
    elif fault == "fifo":
        os.mkfifo(retained.path, 0o600)
    elif fault == "mode":
        retained.path.chmod(0o640)
    elif fault == "directory-mode":
        retained.directory.chmod(0o750)
    elif fault == "short":
        retained.path.write_bytes(b"x")
    elif fault == "oversize":
        retained.path.write_bytes(b"x" * (recovery.MAX_IMAGE + 1))
    elif fault == "corrupt":
        retained.path.write_bytes(b"x" * 4096)
    elif fault in ("wal", "rollback", "shm", "extra"):
        suffix = {"wal": "-wal", "rollback": "-journal", "shm": "-shm", "extra": ".extra"}
        (retained.directory / (files.JOURNAL + suffix[fault])).write_bytes(b"")
    before = sorted(p.name for p in retained.directory.iterdir())
    uid = os.getuid() + 1 if fault == "wrong-owner" else os.getuid()
    denied(lambda: files.capture_single_call_history(directory, owner_uid=uid, pin=retained._pin))
    assert sorted(p.name for p in retained.directory.iterdir()) == before


@pytest.mark.parametrize("fault", ["rewrite", "replace", "chmod", "sidecar", "short-reads"])
def test_changes_during_capture_are_refused(retained, directory, monkeypatch, fault):
    original_read = os.pread
    changed = False

    def mutate(fd, count, offset):
        nonlocal changed
        result = original_read(fd, 1 if fault == "short-reads" else count, offset)
        if not changed:
            changed = True
            if fault == "rewrite":
                info = retained.path.stat()
                data = retained.path.read_bytes()
                retained.path.write_bytes(data)
                os.utime(retained.path, ns=(info.st_atime_ns, info.st_mtime_ns))
            elif fault == "replace":
                data = retained.path.read_bytes()
                retained.path.unlink()
                retained.path.write_bytes(data)
                retained.path.chmod(0o600)
            elif fault == "chmod":
                retained.path.chmod(0o640)
            elif fault == "sidecar":
                (retained.directory / (files.JOURNAL + "-journal")).touch()
        return result

    monkeypatch.setattr(os, "pread", mutate)
    denied(lambda: capture(directory, retained))
    assert changed


@pytest.mark.parametrize("stage", ["read", "decode"])
@pytest.mark.parametrize("failure", [OSError, KeyboardInterrupt])
def test_failure_closes_owned_handles_and_preserves_cancellation(retained, directory,
                                                               monkeypatch, stage, failure):
    owned, closed = [], []
    original_open, original_dup, original_close = os.open, os.dup, os.close

    def remember_open(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        owned.append(fd)
        return fd

    def remember_dup(*args):
        fd = original_dup(*args)
        owned.append(fd)
        return fd

    def close(fd):
        closed.append(fd)
        original_close(fd)

    def fail(*args):
        raise failure("PRIVATE failure")

    monkeypatch.setattr(os, "open", remember_open)
    monkeypatch.setattr(os, "dup", remember_dup)
    monkeypatch.setattr(os, "close", close)
    if stage == "read":
        monkeypatch.setattr(os, "pread", fail)
    else:
        monkeypatch.setattr(recovery, "retain_single_call_history", fail)
    if failure is KeyboardInterrupt:
        with pytest.raises(KeyboardInterrupt):
            capture(directory, retained)
    else:
        denied(lambda: capture(directory, retained))
    assert sorted(owned) == sorted(closed) and len(owned) == 2
    assert stat.S_ISDIR(os.fstat(directory).st_mode)


@pytest.mark.parametrize("descriptor,uid", [(True, 0), (-1, 0), (0, True), (0, -1)])
def test_invalid_handle_arguments_never_open_a_source(pin, monkeypatch, descriptor, uid):
    def no_open(*args, **kwargs):
        pytest.fail("invalid capture arguments must not open a source")

    monkeypatch.setattr(os, "open", no_open)
    denied(lambda: files.capture_single_call_history(descriptor, owner_uid=uid, pin=pin))
