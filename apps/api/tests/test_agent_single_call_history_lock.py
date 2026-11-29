"""Real competing processes and private synthetic journals; no external services."""

import fcntl
import os
import select
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import pytest
import test_agent_single_call_journal as fixtures
from test_agent_single_call_journal import NOW, RAW, USAGE

from ciq_api import agent_single_call_history_files as files
from ciq_api import agent_single_call_journal as journal

pin = fixtures.pin
retained = fixtures.retained


def child_code(retained):
    # Dummy fixture paths/pins only; no production entry accepts these selectors.
    return f"""
import os, sys
sys.path.insert(0, {str(Path(journal.__file__).resolve().parents[1])!r})
from pathlib import Path
from datetime import datetime
from ciq_api.agent_single_call_journal import SingleCallJournal, ReviewedCallPin, ReportedTokenUsage
pin = ReviewedCallPin.model_validate_json(sys.stdin.buffer.readline())
journal = SingleCallJournal(Path({str(retained.directory)!r}), pin)
now = datetime.fromisoformat({NOW.isoformat()!r})
"""


def competing(retained, action):
    code = child_code(retained) + f"""
try:
    if {action!r} == 'issue':
        journal.issue(now=now)
    elif {action!r} == 'observe':
        journal.observe(b'dummy', provider_run_id='dummy',
                        usage=ReportedTokenUsage(input_tokens=0, output_tokens=None))
    else:
        journal.status()
except ValueError as error:
    assert str(error) == 'single_call_journal_unavailable'
    os.write(1, b'denied')
else:
    os.write(1, b'allowed')
"""
    result = subprocess.run((sys.executable, '-I', '-B', '-c', code),
                            input=retained._pin.model_dump_json().encode() + b'\n',
                            capture_output=True, timeout=5, env={'LANG': 'C.UTF-8'}, cwd='/')
    assert result.returncode == 0 and result.stderr == b''
    assert result.stdout in (b'allowed', b'denied')
    return result.stdout


@contextmanager
def held_transaction(retained, phase='before-update'):
    code = child_code(retained) + f"""
with journal._connection() as db:
    if {phase!r} != 'before-update':
        db.execute("UPDATE single_call SET phase='issued',issued_at=? WHERE id=1",
                   (now.isoformat(),))
    if {phase!r} == 'after-commit':
        db.commit()
    os.write(1, b'locked\\n')
    assert sys.stdin.buffer.read(1) == b'x'
"""
    process = subprocess.Popen((sys.executable, '-I', '-B', '-c', code),
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, env={'LANG': 'C.UTF-8'}, cwd='/')
    try:
        process.stdin.write(retained._pin.model_dump_json().encode() + b'\n')
        process.stdin.flush()
        assert select.select([process.stdout], [], [], 3)[0]
        assert os.read(process.stdout.fileno(), 7) == b'locked\n'
        yield process
        if process.poll() is None:
            process.stdin.write(b'x')
            process.stdin.flush()
        output, diagnostic = process.communicate(timeout=5)
        assert output == diagnostic == b''
        assert process.returncode in (0, -9)
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)


def capture(retained):
    descriptor = os.open(retained.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        return files.capture_single_call_history(descriptor, owner_uid=os.getuid(),
                                                 pin=retained._pin)
    finally:
        os.close(descriptor)


@pytest.mark.parametrize('phase', ['before-update', 'after-update', 'after-commit'])
def test_actual_writer_excludes_capture_and_all_other_transactions(retained, monkeypatch, phase):
    with held_transaction(retained, phase):
        # Neither contender may open SQLite or attempt crash recovery while the
        # writer owns the lock. A pending rollback sidecar also denies capture.
        before = {p.name: p.read_bytes() for p in retained.directory.iterdir()}

        def no_sqlite(*args, **kwargs):
            pytest.fail('contending access reached SQLite')

        with monkeypatch.context() as patch:
            patch.setattr(journal.sqlite3, 'connect', no_sqlite)
            for action in (retained.status, lambda: retained.issue(now=NOW),
                           lambda: retained.observe(RAW, provider_run_id='dummy', usage=USAGE)):
                with pytest.raises(ValueError, match=f'^{journal.ERROR}$'):
                    action()
            with pytest.raises(ValueError, match=f'^{files.ERROR}$'):
                capture(retained)
        assert {p.name: p.read_bytes() for p in retained.directory.iterdir()} == before
    assert retained.status().phase == ('ready' if phase == 'before-update' else 'issued')
    capture(retained)


@pytest.mark.parametrize('action', ['status', 'issue', 'observe'])
def test_capture_excludes_actual_writer_until_original_handle_is_closed(retained,
                                                                      monkeypatch, action):
    if action == 'observe':
        retained.issue(now=NOW)
    original = retained.path.read_bytes()
    read, seen = os.pread, []

    def contender(fd, count, offset):
        if not seen:
            seen.append(competing(retained, action))
        return read(fd, count, offset)

    with monkeypatch.context() as patch:
        patch.setattr(os, 'pread', contender)
        assert capture(retained).image == original
    assert seen == [b'denied'] and retained.path.read_bytes() == original
    assert competing(retained, action) == b'allowed'
    assert retained.status().phase == {'status': 'ready', 'issue': 'issued',
                                       'observe': 'observed'}[action]


@pytest.mark.parametrize('phase', ['before-update', 'after-update', 'after-commit'])
def test_sigkill_releases_original_lock_but_never_repairs_hot_history(retained, phase):
    with held_transaction(retained, phase) as process:
        process.kill()
        process.wait(timeout=5)
    before = {p.name: p.read_bytes() for p in retained.directory.iterdir()}
    if phase == 'after-update':
        assert 'single-call.sqlite3-journal' in before
        # Missing acknowledgement and a hot rollback journal retain uncertainty.
        # Do not let SQLite automatically replay or clean the pending transaction.
        with pytest.raises(ValueError, match=f'^{journal.ERROR}$'):
            retained.status()
        with pytest.raises(ValueError, match=f'^{files.ERROR}$'):
            capture(retained)
        assert {p.name: p.read_bytes() for p in retained.directory.iterdir()} == before
    else:
        capture(retained)
        assert retained.status().phase == ('ready' if phase == 'before-update' else 'issued')
        if phase == 'after-commit':
            assert competing(retained, 'issue') == b'denied'
            assert retained.status().uncertain_units == 20
    # The kernel released the original description even on the hot-sidecar path.
    fd = os.open(retained.directory / journal.HISTORY_LOCK, os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    finally:
        os.close(fd)


@pytest.mark.parametrize('fault', ['missing', 'symlink', 'hardlink', 'fifo', 'directory',
                                  'mode', 'content', 'owner', 'extra'])
def test_unsafe_lock_denies_writer_and_capture_without_any_repair(retained, tmp_path, fault):
    path = retained.directory / journal.HISTORY_LOCK
    owner_uid = os.getuid()
    if fault in ('missing', 'symlink', 'fifo', 'directory'):
        path.unlink()
    if fault == 'symlink':
        target = tmp_path / 'dummy-target'
        target.write_bytes(b'')
        target.chmod(0o600)
        path.symlink_to(target)
    elif fault == 'hardlink':
        os.link(path, tmp_path / 'alias')
    elif fault == 'fifo':
        os.mkfifo(path, 0o600)
    elif fault == 'directory':
        path.mkdir(mode=0o600)
    elif fault == 'mode':
        path.chmod(0o640)
    elif fault == 'content':
        path.write_bytes(b'not empty')
    elif fault == 'owner':
        owner_uid += 1
    elif fault == 'extra':
        (retained.directory / 'unexpected').touch()
    before = sorted(p.name for p in retained.directory.iterdir())
    if fault != 'owner':
        assert competing(retained, 'issue') == b'denied'
    fd = os.open(retained.directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with pytest.raises(ValueError, match=f'^{files.ERROR}$'):
            files.capture_single_call_history(fd, owner_uid=owner_uid, pin=retained._pin)
    finally:
        os.close(fd)
    assert sorted(p.name for p in retained.directory.iterdir()) == before
    with pytest.raises(ValueError, match=f'^{journal.ERROR}$'):
        journal.SingleCallJournal.provision(retained.directory, retained._pin)


@pytest.mark.parametrize('failure', [OSError, KeyboardInterrupt])
@pytest.mark.parametrize('operation', ['capture', 'transaction'])
def test_failed_lock_closes_every_owned_handle_before_any_sqlite_or_read(retained,
                                                                      monkeypatch,
                                                                      failure, operation):
    opened, closed, attempts = [], [], []
    original_open, original_close = os.open, os.close

    def opening(*args, **kwargs):
        fd = original_open(*args, **kwargs)
        opened.append(fd)
        return fd

    def closing(fd):
        closed.append(fd)
        original_close(fd)

    def deny(fd, flags):
        attempts.append(flags)
        raise failure('PRIVATE lock failure')

    def forbidden(*args, **kwargs):
        pytest.fail('lock failure reached protected data')

    with monkeypatch.context() as patch:
        patch.setattr(os, 'open', opening)
        patch.setattr(os, 'close', closing)
        patch.setattr(fcntl, 'flock', deny)
        patch.setattr(os, 'pread', forbidden)
        patch.setattr(journal.sqlite3, 'connect', forbidden)
        error = KeyboardInterrupt if failure is KeyboardInterrupt else ValueError
        with pytest.raises(error):
            capture(retained) if operation == 'capture' else retained.status()
    # capture also duplicates one caller directory; account for its owned close.
    assert set(opened) <= set(closed)
    assert attempts == [fcntl.LOCK_EX | fcntl.LOCK_NB]
    assert competing(retained, 'status') == b'allowed'


@pytest.mark.parametrize('operation', ['capture', 'transaction'])
@pytest.mark.parametrize('failure', [OSError, KeyboardInterrupt])
def test_read_or_body_failure_releases_lock_and_rolls_back_before_release(retained,
                                                                       monkeypatch,
                                                                       failure, operation):
    original = retained.path.read_bytes()

    def deny(*args):
        assert competing(retained, 'status') == b'denied'
        raise failure('PRIVATE in-flight failure')

    with monkeypatch.context() as patch:
        if operation == 'capture':
            patch.setattr(os, 'pread', deny)
            error = KeyboardInterrupt if failure is KeyboardInterrupt else ValueError
            with pytest.raises(error):
                capture(retained)
        else:
            error = KeyboardInterrupt if failure is KeyboardInterrupt else ValueError
            with pytest.raises(error), retained._connection() as db:
                db.execute("UPDATE single_call SET phase='issued',issued_at=? WHERE id=1",
                           (NOW.isoformat(),))
                deny()
    assert retained.path.read_bytes() == original
    assert competing(retained, 'status') == b'allowed'
    assert retained.status().phase == 'ready'


@pytest.mark.parametrize('operation', ['capture', 'transaction'])
@pytest.mark.parametrize('fault', ['replace', 'symlink', 'fifo', 'chmod', 'rewrite', 'extra'])
def test_lock_changes_during_acquisition_deny_before_accessing_history(retained, tmp_path,
                                                                     monkeypatch,
                                                                     operation, fault):
    original_lock = fcntl.flock
    lock = retained.directory / journal.HISTORY_LOCK
    original = retained.path.read_bytes()
    held = []

    def mutate(fd, flags):
        original_lock(fd, flags)
        held.append(fd)
        if fault in ('replace', 'symlink', 'fifo'):
            lock.rename(tmp_path / 'original-lock')
        if fault == 'replace':
            lock.touch(mode=0o600)
        elif fault == 'symlink':
            lock.symlink_to(tmp_path / 'original-lock')
        elif fault == 'fifo':
            os.mkfifo(lock, 0o600)
        elif fault == 'chmod':
            lock.chmod(0o640)
        elif fault == 'rewrite':
            before = lock.stat()
            lock.write_bytes(b'changed')
            lock.write_bytes(b'')
            os.utime(lock, ns=(before.st_atime_ns, before.st_mtime_ns))
        else:
            (retained.directory / 'unexpected').touch()

    def forbidden(*args, **kwargs):
        pytest.fail('changed lock reached history')

    with monkeypatch.context() as patch:
        patch.setattr(fcntl, 'flock', mutate)
        patch.setattr(journal.sqlite3, 'connect', forbidden)
        patch.setattr(os, 'pread', forbidden)
        error = files.ERROR if operation == 'capture' else journal.ERROR
        with pytest.raises(ValueError, match=f'^{error}$'):
            capture(retained) if operation == 'capture' else retained.status()
    assert len(held) == 1
    with pytest.raises(OSError):
        os.fstat(held[0])
    assert retained.path.read_bytes() == original


@pytest.mark.parametrize('failure', [OSError, KeyboardInterrupt])
def test_sqlite_closes_before_unlock_even_when_commit_acknowledgement_is_lost(retained,
                                                                           monkeypatch, failure):
    connect = journal.sqlite3.connect
    evidence = []

    class ClosingConnection:
        def __init__(self, *args, **kwargs):
            self.db = connect(*args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.db, name)

        def close(self):
            self.db.close()
            evidence.append(competing(retained, 'status'))
            raise failure('PRIVATE lost close acknowledgement')

    with monkeypatch.context() as patch:
        patch.setattr(journal.sqlite3, 'connect', ClosingConnection)
        with pytest.raises(KeyboardInterrupt if failure is KeyboardInterrupt else ValueError):
            retained.issue(now=NOW)
    assert evidence == [b'denied']
    assert competing(retained, 'issue') == b'denied'
    assert retained.status().phase == 'issued' and retained.status().uncertain_units == 20


def test_retained_evidence_read_does_not_invent_a_journal_lock(retained, tmp_path, monkeypatch):
    raw = capture(retained).record
    destination = tmp_path / 'separate-evidence'
    destination.mkdir(mode=0o700)
    fd = os.open(destination, os.O_RDONLY | os.O_DIRECTORY)
    try:
        digest = files.store_single_call_history(raw, fd, owner_uid=os.getuid(), pin=retained._pin)

        def forbidden(*args):
            pytest.fail('immutable evidence attempted a journal lock')

        monkeypatch.setattr(fcntl, 'flock', forbidden)
        assert files.read_single_call_history(fd, owner_uid=os.getuid(), pin=retained._pin,
                                              retained_sha256=digest) == raw
        assert sorted(p.name for p in destination.iterdir()) == [files.RECORD]
    finally:
        os.close(fd)
