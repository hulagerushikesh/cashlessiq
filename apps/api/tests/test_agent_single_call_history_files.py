"""Real protected temporary files, synthetic pins; no provider or live journal."""

import os
import stat
import subprocess
import sys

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
    assert {p.name for p in retained.directory.iterdir()} == {files.JOURNAL, files.HISTORY_LOCK}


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
    assert sorted(owned) == sorted(closed) and len(owned) == 3
    assert stat.S_ISDIR(os.fstat(directory).st_mode)


@pytest.mark.parametrize("descriptor,uid", [(True, 0), (-1, 0), (0, True), (0, -1)])
def test_invalid_handle_arguments_never_open_a_source(pin, monkeypatch, descriptor, uid):
    def no_open(*args, **kwargs):
        pytest.fail("invalid capture arguments must not open a source")

    monkeypatch.setattr(os, "open", no_open)
    denied(lambda: files.capture_single_call_history(descriptor, owner_uid=uid, pin=pin))


@pytest.fixture
def destination(tmp_path):
    path = tmp_path / "separate-private-retention"
    path.mkdir(mode=0o700)
    descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        yield path, descriptor
    finally:
        os.close(descriptor)


def store(raw, descriptor, pin):
    return files.store_single_call_history(raw, descriptor, owner_uid=os.getuid(), pin=pin)


def read(descriptor, pin, digest):
    return files.read_single_call_history(descriptor, owner_uid=os.getuid(), pin=pin,
                                          retained_sha256=digest)


@pytest.mark.parametrize("phase", ["ready", "issued", "observed"])
def test_retained_round_trip_then_older_journal_restore_never_reissues(retained, directory,
                                                                    destination, phase):
    original = retained.path.read_bytes()
    if phase != "ready":
        retained.issue(now=NOW)
    if phase == "observed":
        retained.observe(RAW, provider_run_id="private", usage=USAGE)
    captured = capture(directory, retained)
    path, fd = destination
    # In this fixture the parent independently retains the expected digest.
    # A real operator needs external custody/latest selection, not this variable.
    expected = recovery.digest(captured.record)
    assert store(captured.record, fd, retained._pin) == expected
    record_path = path / files.RECORD
    assert stat.S_IMODE(record_path.stat().st_mode) == 0o600
    assert read(fd, retained._pin, expected) == captured.record
    result = recovery.assess_single_call_history(
        original, pin=retained._pin, retained=read(fd, retained._pin, expected),
        retained_sha256=expected,
    )
    assert result.outcome == "quarantined" and not result.dispatch_allowed
    assert result.uncertain_units == retained._pin.reserved_units
    before = record_path.read_bytes(), files.identity(record_path.stat())
    denied(lambda: store(captured.record, fd, retained._pin))
    assert (record_path.read_bytes(), files.identity(record_path.stat())) == before


@pytest.mark.parametrize("fault", ["invalid", "mutable", "oversize", "wrong-pin", "wrong-owner",
                                  "directory-mode", "nonempty", "symlink"])
def test_invalid_record_or_destination_never_creates_or_overwrites(retained, directory,
                                                                 destination, fault):
    raw = capture(directory, retained).record
    path, fd = destination
    pin, uid = retained._pin, os.getuid()
    if fault == "invalid":
        raw = b'{"dispatch_allowed":true}'
    elif fault == "mutable":
        raw = bytearray(raw)
    elif fault == "oversize":
        raw = b"x" * (recovery.MAX_RECORD + 1)
    elif fault == "wrong-pin":
        pin = pin.model_copy(update={"reserved_units": 21})
    elif fault == "wrong-owner":
        uid += 1
    elif fault == "directory-mode":
        path.chmod(0o750)
    elif fault == "nonempty":
        (path / "unrelated").write_bytes(b"private")
    elif fault == "symlink":
        (path / files.RECORD).symlink_to(retained.path)
    before = sorted(p.name for p in path.iterdir())
    denied(lambda: files.store_single_call_history(raw, fd, owner_uid=uid, pin=pin))
    assert sorted(p.name for p in path.iterdir()) == before


@pytest.mark.parametrize("fault", ["write", "short-write", "file-sync", "directory-sync",
                                  "readback", "replace", "extra-entry", "cancellation"])
def test_partial_write_or_uncertain_sync_is_retained_without_success_or_retry(
        retained, directory, destination, monkeypatch, fault):
    raw = capture(directory, retained).record
    path, fd = destination
    original_write, original_sync, original_read = os.write, os.fsync, os.pread
    synced, closed, owned = [], [], []
    original_open, original_dup, original_close = os.open, os.dup, os.close

    def opening(*args, **kwargs):
        result = original_open(*args, **kwargs)
        owned.append(result)
        return result

    def duplicate(*args):
        result = original_dup(*args)
        owned.append(result)
        return result

    def close(number):
        closed.append(number)
        original_close(number)

    def write(number, data):
        if fault == "write":
            raise OSError("private write failed")
        return original_write(number, data[:7] if fault == "short-write" else data)

    def sync(number):
        synced.append(number)
        is_directory = stat.S_ISDIR(os.fstat(number).st_mode)
        if ((fault == "file-sync" and not is_directory)
                or (fault == "directory-sync" and is_directory)):
            raise OSError("private sync failed")
        if fault == "cancellation":
            raise KeyboardInterrupt
        original_sync(number)
        if is_directory and fault == "replace":
            (path / files.RECORD).unlink()
            (path / files.RECORD).write_bytes(raw)
            (path / files.RECORD).chmod(0o600)
        if is_directory and fault == "extra-entry":
            (path / "extra").touch()

    def pread(*args):
        return b"wrong" if fault == "readback" else original_read(*args)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", opening)
        patch.setattr(os, "dup", duplicate)
        patch.setattr(os, "close", close)
        patch.setattr(os, "write", write)
        patch.setattr(os, "fsync", sync)
        patch.setattr(os, "pread", pread)
        if fault == "cancellation":
            with pytest.raises(KeyboardInterrupt):
                store(raw, fd, retained._pin)
        else:
            denied(lambda: store(raw, fd, retained._pin))
    assert sorted(owned) == sorted(closed) and len(owned) >= 2
    assert (path / files.RECORD).exists()
    before = (path / files.RECORD).read_bytes()
    denied(lambda: store(raw, fd, retained._pin))
    assert (path / files.RECORD).read_bytes() == before


@pytest.mark.parametrize("fault", ["wrong-digest", "missing-digest", "changed", "symlink",
                                  "hardlink", "mode", "extra", "missing", "wrong-pin"])
def test_retained_read_requires_independent_selection_and_original_private_file(
        retained, directory, destination, tmp_path, fault):
    raw = capture(directory, retained).record
    path, fd = destination
    expected = recovery.digest(raw)
    store(raw, fd, retained._pin)
    target = path / files.RECORD
    pin = retained._pin
    if fault == "wrong-digest":
        expected = "0" * 64
    elif fault == "missing-digest":
        expected = None
    elif fault == "changed":
        target.write_bytes(raw + b"\n")
    elif fault == "symlink":
        target.unlink()
        target.symlink_to(retained.path)
    elif fault == "hardlink":
        os.link(target, tmp_path / "retention-alias")
    elif fault == "mode":
        target.chmod(0o644)
    elif fault == "extra":
        (path / "adjacent-self-selected-digest").write_text(expected)
    elif fault == "missing":
        target.unlink()
    elif fault == "wrong-pin":
        pin = pin.model_copy(update={"max_tokens": 257})
    before = sorted(p.name for p in path.iterdir())
    denied(lambda: read(fd, pin, expected))
    assert sorted(p.name for p in path.iterdir()) == before


@pytest.mark.parametrize("crash_after", ["write", "file-sync", "directory-sync"])
def test_actual_abrupt_writer_exit_cannot_overwrite_or_authorize_retry(
        retained, directory, destination, crash_after):
    retained.issue(now=NOW)
    raw = capture(directory, retained).record
    expected = recovery.digest(raw)
    path, fd = destination
    program = '''
import os, stat, sys
from ciq_api import agent_single_call_history_files as files
from ciq_api.agent_single_call_journal import ReviewedCallPin
write, sync = os.write, os.fsync
def interrupted_write(number, data):
    result = write(number, data)
    if sys.argv[3] == "write": os._exit(27)
    return result
def interrupted_sync(number):
    sync(number)
    stage = "directory-sync" if stat.S_ISDIR(os.fstat(number).st_mode) else "file-sync"
    if sys.argv[3] == stage: os._exit(27)
os.write, os.fsync = interrupted_write, interrupted_sync
directory = os.open(sys.argv[1], os.O_RDONLY | os.O_DIRECTORY)
files.store_single_call_history(sys.stdin.buffer.read(), directory, owner_uid=os.getuid(),
    pin=ReviewedCallPin.model_validate_json(sys.argv[2]))
raise SystemExit(99)
'''
    child = subprocess.run([sys.executable, "-c", program, str(path),
                            retained._pin.model_dump_json(), crash_after], input=raw,
                           capture_output=True, timeout=5)
    assert child.returncode == 27 and child.stdout == child.stderr == b""
    assert read(fd, retained._pin, expected) == raw
    denied(lambda: store(raw, fd, retained._pin))
    result = recovery.assess_single_call_history(
        retained.path.read_bytes(), pin=retained._pin,
        retained=read(fd, retained._pin, expected), retained_sha256=expected,
    )
    assert result.outcome == "held" and result.activation == "disabled"
    assert not result.dispatch_allowed and result.uncertain_units == 20


def test_storage_syncs_file_before_directory_and_verifies_readback(retained, directory,
                                                                 destination, monkeypatch):
    raw = capture(directory, retained).record
    _, fd = destination
    original_sync, original_pread = os.fsync, os.pread
    events = []

    def sync(number):
        events.append("directory-sync" if stat.S_ISDIR(os.fstat(number).st_mode)
                      else "file-sync")
        original_sync(number)

    def pread(*args):
        events.append("readback")
        return original_pread(*args)

    monkeypatch.setattr(os, "fsync", sync)
    monkeypatch.setattr(os, "pread", pread)
    assert store(raw, fd, retained._pin) == recovery.digest(raw)
    assert events == ["file-sync", "readback", "directory-sync"]


@pytest.mark.parametrize("fault", ["replacement", "symlink", "fifo"])
def test_source_replaced_between_named_stat_and_open_is_refused(
        retained, directory, monkeypatch, fault):
    original_stat = os.stat
    changed = False

    def stat_then_replace(name, *args, **kwargs):
        nonlocal changed
        result = original_stat(name, *args, **kwargs)
        if name == files.JOURNAL and kwargs.get("dir_fd") is not None and not changed:
            changed = True
            data = retained.path.read_bytes()
            retained.path.unlink()
            if fault == "replacement":
                retained.path.write_bytes(data)
                retained.path.chmod(0o600)
            elif fault == "symlink":
                retained.path.symlink_to("nonexistent-private-target")
            else:
                os.mkfifo(retained.path, 0o600)
        return result

    monkeypatch.setattr(os, "stat", stat_then_replace)
    denied(lambda: capture(directory, retained))
    assert changed


@pytest.mark.parametrize("collision", ["file", "symlink"])
def test_exclusive_create_refuses_namespace_race_without_overwrite(
        retained, directory, destination, monkeypatch, collision):
    raw = capture(directory, retained).record
    path, fd = destination
    original_open = os.open

    def race(name, flags, *args, **kwargs):
        if name == files.RECORD:
            if collision == "file":
                (path / files.RECORD).write_bytes(b"original private evidence")
            else:
                (path / files.RECORD).symlink_to(retained.path)
        return original_open(name, flags, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(os, "open", race)
        denied(lambda: store(raw, fd, retained._pin))
    if collision == "file":
        assert (path / files.RECORD).read_bytes() == b"original private evidence"
    else:
        assert (path / files.RECORD).is_symlink()


@pytest.mark.parametrize("operation", ["capture", "read", "store"])
def test_unsafe_pin_is_revalidated_before_any_directory_access(retained, directory,
                                                             destination, monkeypatch, operation):
    raw = capture(directory, retained).record
    _, fd = destination
    unsafe = retained._pin.model_copy(update={"reserved_units": True})

    def no_directory(*args):
        pytest.fail("unsafe pin must be refused before directory access")

    monkeypatch.setattr(files, "directory_copy", no_directory)
    if operation == "capture":
        denied(lambda: files.capture_single_call_history(directory, owner_uid=os.getuid(),
                                                         pin=unsafe))
    elif operation == "read":
        denied(lambda: read(fd, unsafe, recovery.digest(raw)))
    else:
        denied(lambda: store(raw, fd, unsafe))


def assess_files(source, baseline, retained, digest):
    return files.assess_single_call_files(source, baseline, journal_owner_uid=os.getuid(),
                                          retained_owner_uid=os.getuid(), pin=retained._pin,
                                          retained_sha256=digest)


@pytest.mark.parametrize("baseline_phase", ["ready", "issued", "observed"])
@pytest.mark.parametrize("current_phase", ["ready", "issued", "observed"])
def test_joined_file_recovery_uses_independent_record_and_quarantines_rollback(
        retained, directory, destination, baseline_phase, current_phase):
    images = {"ready": retained.path.read_bytes()}
    retained.issue(now=NOW)
    images["issued"] = retained.path.read_bytes()
    retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    images["observed"] = retained.path.read_bytes()
    retained.path.write_bytes(images[baseline_phase])
    raw = capture(directory, retained).record
    path, baseline = destination
    expected = recovery.digest(raw)
    store(raw, baseline, retained._pin)
    retained.path.write_bytes(images[current_phase])
    before = [(file.read_bytes(), files.identity(file.stat()))
              for file in (retained.path, path / files.RECORD)]
    result = assess_files(directory, baseline, retained, expected)
    matching = baseline_phase == "issued" and current_phase in ("issued", "observed")
    matching |= baseline_phase == current_phase == "observed"
    assert result.outcome == ("held" if matching else "quarantined")
    assert result.uncertain_units == 20 and not result.dispatch_allowed
    assert result.activation == "disabled"
    assert [(file.read_bytes(), files.identity(file.stat()))
            for file in (retained.path, path / files.RECORD)] == before


@pytest.mark.parametrize("fault", ["missing", "corrupt", "sidecar", "permissions"])
def test_joined_recovery_quarantines_unavailable_source_without_repair(
        retained, directory, destination, fault):
    retained.issue(now=NOW)
    raw = capture(directory, retained).record
    _, baseline = destination
    expected = recovery.digest(raw)
    store(raw, baseline, retained._pin)
    if fault == "missing":
        retained.path.unlink()
    elif fault == "corrupt":
        retained.path.write_bytes(b"private corrupt history")
    elif fault == "sidecar":
        (retained.directory / (files.JOURNAL + "-wal")).touch()
    else:
        retained.path.chmod(0o644)
    before = sorted(p.name for p in retained.directory.iterdir())
    result = assess_files(directory, baseline, retained, expected)
    assert result.outcome == "quarantined" and result.uncertain_units == 20
    assert not result.dispatch_allowed
    assert sorted(p.name for p in retained.directory.iterdir()) == before


@pytest.mark.parametrize("fault", ["missing", "changed", "digest", "pin"])
def test_joined_recovery_checks_retained_evidence_before_any_current_history_access(
        retained, directory, destination, monkeypatch, fault):
    raw = capture(directory, retained).record
    path, baseline = destination
    expected = recovery.digest(raw)
    store(raw, baseline, retained._pin)
    if fault == "missing":
        (path / files.RECORD).unlink()
    elif fault == "changed":
        (path / files.RECORD).write_bytes(raw + b"\n")
    elif fault == "digest":
        expected = "0" * 64
    else:
        retained._pin = retained._pin.model_copy(update={"reserved_units": 21})

    def no_current(*args, **kwargs):
        pytest.fail("invalid baseline must be refused before source access")

    monkeypatch.setattr(files, "capture_single_call_history", no_current)
    denied(lambda: assess_files(directory, baseline, retained, expected))


def test_joined_recovery_preserves_cancellation_and_does_not_replace_evidence(
        retained, directory, destination, monkeypatch):
    raw = capture(directory, retained).record
    path, baseline = destination
    expected = recovery.digest(raw)
    store(raw, baseline, retained._pin)

    def cancelled(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(files, "capture_single_call_history", cancelled)
    with pytest.raises(KeyboardInterrupt):
        assess_files(directory, baseline, retained, expected)
    assert (path / files.RECORD).read_bytes() == raw
