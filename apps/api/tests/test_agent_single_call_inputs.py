"""Private handoff using real disposable files, without privilege or processes.

Only ownership/platform are simulated here. Native CI exercises actual fixed
paths, UIDs and readers; neither fixture represents consent or credential proof.
"""

import fcntl
import json
import os
from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import SecretStr
from single_call_fixtures import call_material

from ciq_api import agent_single_call_inputs as m
from ciq_api.agent_single_call_runner import SingleCallPlan


@pytest.fixture
def setup(tmp_path, monkeypatch):
    root = tmp_path / "root"
    root.mkdir()
    (root / "run").mkdir()
    for parent in dict.fromkeys(target[0] for target in m.TARGETS):
        (root / "run" / parent).mkdir()
    ownership, opened = {}, []

    class FileSystem:
        def __getattr__(self, key):
            return getattr(os, key)

        def getuid(self):
            return 0

        geteuid = getuid

        def open(self, name, flags, mode=0o777, *, dir_fd=None):
            fd = os.open(root if name == "/" else name, flags, mode, dir_fd=dir_fd)
            opened.append(fd)
            return fd

        def info(self, item):
            result = SimpleNamespace(**{key: getattr(item, key) for key in dir(item)
                                        if key.startswith("st_")})
            result.st_uid = result.st_gid = ownership.get((item.st_dev, item.st_ino), 0)
            return result

        def fstat(self, fd):
            return self.info(os.fstat(fd))

        def stat(self, *args, **kwargs):
            if args[0] == "/":
                args = (root, *args[1:])
            return self.info(os.stat(*args, **kwargs))

        def fchown(self, fd, uid, gid):
            assert uid == gid
            item = os.fstat(fd)
            ownership[item.st_dev, item.st_ino] = uid

    fs = FileSystem()
    monkeypatch.setattr(m, "os", fs)
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux"))
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })
    custody = SingleCallPlan(protocol="ciq-single-call-custody-v1", database="dummy",
                             database_oid=10, login="dummy_custody", login_oid=11,
                             password=SecretStr("DUMMY-SQL-SECRET"), pin=pin)
    authority = Mock()
    authority.admit.return_value = "fresh"
    paths = [root / "run" / parent / name for parent, name, _, _ in m.TARGETS]
    return SimpleNamespace(root=root, fs=fs, opened=opened, pin=pin, custody=custody,
                           token=SecretStr("DUMMY-PROVIDER-TOKEN"), authority=authority,
                           paths=paths)


def deliver(s):
    return m.DeliveredSingleCallInputs.deliver(s.pin, s.custody, s.token, s.authority)


def assert_released(s):
    for fd in set(s.opened):
        with pytest.raises(OSError):
            os.fstat(fd)


def test_exact_plans_and_distinct_secrets_readonly_original_handles_then_no_adoption(setup):
    s = setup
    owned = deliver(s)
    try:
        assert owned.admit(s.pin) == "fresh"
        receipt, custody, provider = [json.loads(path.read_bytes()) for path in s.paths[:3]]
        assert receipt["pin"] == custody["pin"] == provider["pin"] == json.loads(s.pin.canonical())
        assert custody["password"] == "DUMMY-SQL-SECRET"
        assert s.paths[3].read_bytes() == b"DUMMY-PROVIDER-TOKEN"
        assert all("DUMMY-SQL-SECRET" not in path.read_text()
                   for path in s.paths if path != s.paths[1])
        assert all("DUMMY-PROVIDER-TOKEN" not in path.read_text() for path in s.paths[:3])
        for fd in [entry[2] for entry in owned._files]:
            assert fcntl.fcntl(fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY
            assert not os.get_inheritable(fd)
        for path, target in zip(s.paths, m.TARGETS, strict=True):
            assert path.stat().st_mode & 0o7777 == 0o600 and path.stat().st_nlink == 1
            assert s.fs.stat(path).st_uid == s.fs.stat(path).st_gid == target[2]
        assert all(call.args == (s.pin,) for call in s.authority.admit.call_args_list)
    finally:
        owned.close()
    assert_released(s)
    assert owned.admit(s.pin) == "denied"
    before = [path.stat() for path in s.paths]
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        deliver(s)
    assert [path.stat() for path in s.paths] == before
    assert not list(s.root.rglob(".pending-*"))


@pytest.mark.parametrize("fault", ["platform", "uid", "pin-type", "legacy", "invalid-pin",
                                   "custody-type", "custody-pin", "custody-corrupt",
                                   "token-type", "token-invalid", "expired", "oversized"])
def test_invalid_material_is_refused_before_authority_or_filesystem(setup, monkeypatch, fault):
    s = setup
    if fault == "platform":
        monkeypatch.setattr(m.sys, "platform", "darwin")
    elif fault == "uid":
        monkeypatch.setattr(s.fs, "getuid", lambda: 501)
    elif fault == "pin-type":
        s.pin = s.pin.model_dump()
    elif fault == "legacy":
        s.pin = call_material()[2]
    elif fault == "invalid-pin":
        s.pin = s.pin.model_copy(update={"address_ipv4": "127.0.0.1"})
    elif fault == "custody-type":
        s.custody = s.custody.model_dump()
    elif fault == "custody-pin":
        s.custody = s.custody.model_copy(update={"pin": call_material()[2]})
    elif fault == "custody-corrupt":
        s.custody = s.custody.model_copy(update={"database_oid": 0})
    elif fault == "token-type":
        s.token = "PRIVATE"
    elif fault == "token-invalid":
        s.token = SecretStr("PRIVATE\nHEADER")
    elif fault == "expired":
        s.pin = s.pin.model_copy(update={"ends_at": s.pin.starts_at + timedelta(seconds=1)})
        s.custody = s.custody.model_copy(update={"pin": s.pin})
    else:
        s.custody = s.custody.model_copy(update={"password": SecretStr("é" * 1024)})
        # Canonical escaped JSON can exceed the custody plan's fixed byte limit.
        monkeypatch.setattr(m, "TARGETS", tuple((*target[:3], 100) for target in m.TARGETS))
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        deliver(s)
    assert not s.opened
    s.authority.admit.assert_not_called()


@pytest.mark.parametrize("answer", ["denied", "recovery", True, 1, None, "fresh "])
def test_uncertain_authority_denies_before_opening_private_paths(setup, answer):
    s = setup
    s.authority.admit.return_value = answer
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        deliver(s)
    assert not s.opened


@pytest.mark.parametrize("kind", ["file", "directory", "symlink", "dangling", "hardlink"])
def test_any_existing_final_name_blocks_the_whole_delivery_before_first_publication(setup, kind):
    s = setup
    original = s.root / "original"
    original.write_bytes(b"PRIVATE-ORIGINAL")
    path = s.paths[-1]  # Even the last destination must block the first plan.
    if kind == "file":
        path.write_bytes(b"PRIVATE-EXISTING")
    elif kind == "directory":
        path.mkdir()
    elif kind in ("symlink", "dangling"):
        path.symlink_to(original if kind == "symlink" else s.root / "missing")
    else:
        os.link(original, path)
    before = path.lstat()
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        deliver(s)
    assert path.lstat() == before and original.read_bytes() == b"PRIVATE-ORIGINAL"
    assert not any(path.exists() for path in s.paths[:-1])
    assert not list(s.root.rglob(".pending-*"))
    assert_released(s)


def test_short_writes_deliver_complete_material(setup, monkeypatch):
    monkeypatch.setattr(setup.fs, "write", lambda fd, value: os.write(fd, value[:7]))
    owned = deliver(setup)
    assert owned.admit(setup.pin) == "fresh"
    owned.close()


@pytest.mark.parametrize("index", [0, 1, 2])
def test_retained_partial_or_unknown_entry_prevents_a_new_delivery(setup, index):
    s = setup
    pending = s.paths[index].parent / ".pending-prior-uncertain"
    pending.write_bytes(b"PRIVATE-PARTIAL")
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        deliver(s)
    assert pending.read_bytes() == b"PRIVATE-PARTIAL"
    assert not any(path.exists() for path in s.paths)
    assert list(s.root.rglob(".pending-*")) == [pending]
    assert_released(s)


def test_earlier_interrupted_write_cannot_resume_with_another_delivery_object(setup, monkeypatch):
    s = setup
    monkeypatch.setattr(s.fs, "write", lambda *_: 0)
    with pytest.raises(ValueError):
        deliver(s)
    evidence = list(s.root.rglob(".pending-*"))
    assert len(evidence) == 1
    monkeypatch.setattr(s.fs, "write", os.write)
    with pytest.raises(ValueError):
        deliver(s)
    assert list(s.root.rglob(".pending-*")) == evidence
    assert not any(path.exists() for path in s.paths)
    assert_released(s)


@pytest.mark.parametrize("failure", ["write", "zero-write", "fchown", "fchmod", "fsync",
                                     "link", "unlink", "directory-sync", "readback"])
def test_partial_failures_are_redacted_retain_evidence_and_return_no_authority(
    setup, monkeypatch, capsys, failure,
):
    s = setup
    def deny(*_args, **_kwargs):
        raise OSError("PRIVATE-SQL-AND-PAT")
    if failure == "zero-write":
        monkeypatch.setattr(s.fs, "write", lambda *_: 0)
    elif failure == "directory-sync":
        def sync(fd):
            if os.fstat(fd).st_mode & 0o170000 == 0o040000:
                deny()
            os.fsync(fd)
        monkeypatch.setattr(s.fs, "fsync", sync)
    elif failure == "readback":
        monkeypatch.setattr(s.fs, "pread", lambda *_: b"PRIVATE-WRONG")
    else:
        monkeypatch.setattr(s.fs, failure, deny)
    with pytest.raises(ValueError) as error:
        deliver(s)
    assert str(error.value) == m.ERROR and error.value.__suppress_context__
    assert list(s.root.rglob(".pending-*")) or s.paths[0].exists()
    assert not any(path.exists() for path in s.paths[1:])
    assert_released(s)
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("index", range(4))
@pytest.mark.parametrize("fault", ["replace", "modify", "mode", "link"])
def test_changed_original_file_permanently_fences_even_if_later_repaired(setup, index, fault):
    s = setup
    owned = deliver(s)
    path = s.paths[index]
    before = path.read_bytes()
    try:
        if fault == "replace":
            replacement = path.with_name("replacement")
            replacement.write_bytes(before)
            replacement.chmod(0o600)
            replacement.replace(path)
        elif fault == "modify":
            path.write_bytes(before[:-1] + b"X")
        elif fault == "mode":
            path.chmod(0o640)
        else:
            os.link(path, path.with_name("alias"))
        assert owned.admit(s.pin) == "denied"
        if fault == "mode":
            path.chmod(0o600)
        assert owned.admit(s.pin) == "denied"
    finally:
        owned.close()
    assert path.exists()  # Release never erases the evidence.
    assert_released(s)


@pytest.mark.parametrize("fault", ["replace", "symlink", "writable"])
def test_original_ancestor_replacement_or_protection_loss_fences(setup, fault):
    s = setup
    owned = deliver(s)
    parent = s.paths[0].parent
    try:
        if fault == "writable":
            parent.chmod(0o777)
        else:
            retained = parent.with_name("retained")
            parent.rename(retained)
            if fault == "symlink":
                parent.symlink_to(retained, target_is_directory=True)
            else:
                parent.mkdir()
        assert owned.admit(s.pin) == "denied"
    finally:
        owned.close()


@pytest.mark.parametrize("answer", ["denied", "recovery", OSError("PRIVATE"), KeyboardInterrupt()])
def test_revocation_and_cancellation_after_first_publication_release_all_handles(setup, answer):
    s = setup
    def authority(_pin):
        if s.paths[0].exists():
            if isinstance(answer, BaseException):
                raise answer
            return answer
        return "fresh"
    s.authority.admit.side_effect = authority
    with pytest.raises(KeyboardInterrupt if isinstance(answer, KeyboardInterrupt) else ValueError):
        deliver(s)
    assert s.paths[0].exists() and not any(path.exists() for path in s.paths[1:])
    assert_released(s)


def test_admission_consumes_wrong_pin_without_retry(setup):
    s = setup
    owned = deliver(s)
    other = s.pin.model_copy(update={"approval_sha256": "b" * 64})
    assert owned.admit(other) == owned.admit(s.pin) == "denied"
    owned.close()
    # A separate empty, unprepared object grants nothing.
    empty = m.DeliveredSingleCallInputs()
    assert empty.admit(s.pin) == "denied"
    empty.close()


def test_fresh_authority_never_overrides_expired_window(setup, monkeypatch):
    s = setup
    owned = deliver(s)
    monkeypatch.setattr(m, "datetime", SimpleNamespace(now=lambda _: s.pin.ends_at))
    assert owned.admit(s.pin) == "denied"
    owned.close()


@pytest.mark.parametrize("error", [OSError("PRIVATE"), KeyboardInterrupt()])
def test_close_releases_every_original_handle_after_one_close_error(setup, monkeypatch, error):
    s = setup
    owned = deliver(s)
    first = owned._files[-1][2]
    def close(fd):
        os.close(fd)
        if fd == first:
            raise error
    monkeypatch.setattr(s.fs, "close", close)
    expected = KeyboardInterrupt if isinstance(error, KeyboardInterrupt) else ValueError
    with pytest.raises(expected):
        owned.close()
    assert_released(s)
    assert owned.admit(s.pin) == "denied" and all(path.exists() for path in s.paths)


def test_cleanup_cancellation_is_not_hidden_by_an_earlier_ordinary_close_fault(setup, monkeypatch):
    s = setup
    owned = deliver(s)
    first, second = owned._files[-1][2], owned._files[-2][2]
    def close(fd):
        os.close(fd)
        if fd == first:
            raise OSError("PRIVATE")
        if fd == second:
            raise KeyboardInterrupt()
    monkeypatch.setattr(s.fs, "close", close)
    with pytest.raises(KeyboardInterrupt):
        owned.close()
    assert_released(s)
