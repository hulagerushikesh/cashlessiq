"""Installed byte/link/mode drift is refused without loading installed Python."""

import hashlib
import os
from types import SimpleNamespace

import pytest

from scripts import verify_agent_runtime as integrity

VALUES = ("a" * 40, "b" * 64, "c" * 64)


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    root.mkdir(mode=0o755)
    for name in ("python", "python/bin", "venv", "venv/bin", "native"):
        (root / name).mkdir(mode=0o755)
    for name in ("python/bin/python3.11", "venv/module.py", "agent-install.json",
                 "native/single-call-launch", "approved-coordinator", "approved-credential-source"):
        (root / name).write_bytes(b"reviewed public bytes, never execute")
        (root / name).chmod(0o644)
    (root / "venv/bin/python").symlink_to(root / "python/bin/python3.11")
    (root / "python/bin/python").symlink_to("python3.11")
    monkeypatch.setattr(integrity.native.runtime, "INSTALL", root)
    monkeypatch.setattr(integrity.native, "verify", lambda *args: None)
    monkeypatch.setattr(integrity.native, "anchor", lambda *args: None)
    monkeypatch.setattr(integrity.native, "inactive", lambda: None)
    original_stat, original_fstat = os.stat, os.fstat

    def details(info):
        return SimpleNamespace(**{name: (0 if name in ("st_uid", "st_gid") else
                                         getattr(info, name))
                                  for name in dir(info) if name.startswith("st_")})
    # File operations and containment are real. Only root ownership is synthetic
    # on the Mac; actual ownership is checked by the disposable Debian fixture.
    monkeypatch.setattr(os, "stat", lambda *a, **kw: details(original_stat(*a, **kw)))
    monkeypatch.setattr(os, "fstat", lambda *a, **kw: details(original_fstat(*a, **kw)))
    monkeypatch.setattr(integrity.native.runtime, "run",
                        lambda *a, **kw: pytest.fail("Installed program executed"))
    return root, tmp_path / "inventory.json"


def baseline(runtime):
    root, path = runtime
    digest = integrity.create(path, *VALUES)
    assert digest == hashlib.sha256(path.read_bytes()).hexdigest()
    return root, path, digest


def test_exact_inventory_survives_new_inode_with_same_public_bytes(runtime):
    root, path, digest = baseline(runtime)
    assert integrity.verify(path, *VALUES, digest) == digest
    replacement = root / "venv/module.py"
    original = replacement.read_bytes()
    replacement.unlink()
    replacement.write_bytes(original)
    replacement.chmod(0o644)
    assert integrity.verify(path, *VALUES, digest) == digest
    assert b"reviewed public bytes" not in path.read_bytes()  # Only content hashes.


@pytest.mark.parametrize("fault", [
    "interpreter", "dependency", "native", "receipt", "extra-file", "extra-directory",
    "missing", "mode", "writable", "setuid", "hardlink", "symlink", "fifo", "loop",
    "external-link", "dangling-link", "escape-link", "directory-link", "link-target",
])
def test_runtime_drift_or_unsafe_shape_refuses_without_repair(runtime, fault):
    root, path, digest = baseline(runtime)
    module = root / "venv/module.py"
    if fault in ("interpreter", "dependency", "native", "receipt"):
        name = {"interpreter": "python/bin/python3.11", "dependency": "venv/module.py",
                "native": "native/single-call-launch", "receipt": "agent-install.json"}[fault]
        (root / name).write_bytes(b"changed installed bytes")
    elif fault == "extra-file":
        (root / "venv/injected.pth").write_bytes(b"import arbitrary")
    elif fault == "extra-directory":
        (root / "venv/extra").mkdir()
    elif fault == "missing":
        module.unlink()
    elif fault in ("mode", "writable", "setuid"):
        module.chmod({"mode": 0o600, "writable": 0o666, "setuid": 0o4644}[fault])
    elif fault == "hardlink":
        os.link(module, root / "venv/alias.py")
    elif fault == "fifo":
        module.unlink()
        os.mkfifo(module)
    else:
        target = {"symlink": "../python/bin/python3.11", "loop": "module.py",
                  "external-link": str(path), "dangling-link": "missing",
                  "escape-link": "../../owner", "directory-link": "../python",
                  "link-target": "../native/single-call-launch"}[fault]
        module.unlink()
        module.symlink_to(target)
    record = path.read_bytes()
    with pytest.raises((ValueError, OSError)):
        integrity.verify(path, *VALUES, digest)
    assert path.read_bytes() == record


@pytest.mark.parametrize("digest", [None, "", "A" * 64, "d" * 64])
def test_missing_or_wrong_independent_record_digest_precedes_runtime_inspection(
    runtime, monkeypatch, digest,
):
    _, path, _ = baseline(runtime)
    monkeypatch.setattr(integrity, "record", lambda *a: pytest.fail("Runtime inspected"))
    with pytest.raises(ValueError):
        integrity.verify(path, *VALUES, digest)


def test_self_consistent_new_baseline_cannot_replace_reviewed_digest(runtime):
    root, path, digest = baseline(runtime)
    (root / "venv/module.py").write_bytes(b"new baseline over changed runtime")
    path.write_bytes(integrity.record(*VALUES))
    with pytest.raises(ValueError):
        integrity.verify(path, *VALUES, digest)


@pytest.mark.parametrize("limit", ["MAX_ENTRIES", "MAX_FILE", "MAX_TOTAL", "MAX_RECORD"])
def test_inventory_is_bounded_and_failure_creates_no_baseline(runtime, monkeypatch, limit):
    _, path = runtime
    monkeypatch.setattr(integrity, limit, 1)
    with pytest.raises(ValueError):
        integrity.create(path, *VALUES)
    assert not path.exists()


@pytest.mark.parametrize("fault", ["inside", "alias", "traversal", "existing", "symlink"])
def test_baseline_cannot_overwrite_owner_file_or_inventory_itself(runtime, fault):
    root, path = runtime
    owner = path.parent / "owner"
    owner.write_bytes(b"owner private bytes")
    if fault == "inside":
        path = root / "record.json"
    elif fault == "alias":
        alias = path.parent / "alias"
        alias.symlink_to(root, target_is_directory=True)
        path = alias / "record.json"
    elif fault == "traversal":
        path = root / "venv/../record.json"
    elif fault == "existing":
        path = owner
    else:
        path.symlink_to(owner)
    with pytest.raises((ValueError, OSError)):
        integrity.create(path, *VALUES)
    assert owner.read_bytes() == b"owner private bytes"
    assert not (root / "record.json").exists()


def test_capture_requires_inactive_state_but_read_only_check_does_not(runtime, monkeypatch):
    _, path, digest = baseline(runtime)
    def deny():
        raise ValueError("host active")
    monkeypatch.setattr(integrity.native, "inactive", deny)
    assert integrity.verify(path, *VALUES, digest) == digest
    path.unlink()
    with pytest.raises(ValueError, match="host active"):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_failed_postflight_retains_no_completion_record(runtime, monkeypatch):
    _, path = runtime
    calls = []
    def inactive():
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("host changed")
    monkeypatch.setattr(integrity.native, "inactive", inactive)
    with pytest.raises(ValueError, match="host changed"):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_directory_swap_between_stat_and_open_is_rejected(runtime, monkeypatch):
    root, path = runtime
    original = os.open
    def swapped(name, flags, *args, **kwargs):
        if name == "venv" and kwargs.get("dir_fd") is not None:
            (root / "venv").rename(root / "old-venv")
            (root / "venv").mkdir()
        return original(name, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", swapped)
    with pytest.raises(ValueError):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_symlink_resolution_uses_records_and_refuses_non_directory_parent():
    with pytest.raises(ValueError):
        integrity.links_contained({
            "file": {"kind": "file"},
            "alias": {"kind": "link", "target": "file/../file"},
        })


@pytest.mark.parametrize("field", ["st_uid", "st_gid"])
def test_foreign_ownership_denies_before_reading_file(runtime, monkeypatch, field):
    _, path = runtime
    original = os.stat
    def foreign(name, *args, **kwargs):
        info = original(name, *args, **kwargs)
        if name == "module.py":
            setattr(info, field, 501)
        return info
    monkeypatch.setattr(os, "stat", foreign)
    with pytest.raises(ValueError):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_file_replacement_before_open_refused_without_loading_replacement(runtime, monkeypatch):
    root, path = runtime
    original = os.open
    def swapped(name, flags, *args, **kwargs):
        if name == "module.py" and kwargs.get("dir_fd") is not None:
            module = root / "venv/module.py"
            module.rename(root / "venv/previous.py")
            os.mkfifo(module)
        return original(name, flags, *args, **kwargs)
    monkeypatch.setattr(os, "open", swapped)
    with pytest.raises(ValueError):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_unsupported_target_denies_before_any_baseline_or_inventory_read(runtime, monkeypatch):
    _, path = runtime
    def deny(*args):
        raise ValueError("unsupported host")
    monkeypatch.setattr(integrity.native, "anchor", deny)
    monkeypatch.setattr(integrity, "record", lambda *a: pytest.fail("Runtime inspected"))
    with pytest.raises(ValueError, match="unsupported host"):
        integrity.create(path, *VALUES)
    assert not path.exists()


def test_separate_host_preparation_metadata_is_not_runtime_attestation(runtime):
    root, path, digest = baseline(runtime)
    (root / "agent-host.json").write_bytes(b"separately verified host receipt")
    (root / "agent-host.json").chmod(0o644)
    (root / ".host-units").mkdir(mode=0o700)
    (root / ".host-units/ciq-agent-claim.service").write_bytes(b"separate host review")
    assert integrity.verify(path, *VALUES, digest) == digest
    (root / "unreviewed-root-sibling").write_bytes(b"deny")
    with pytest.raises(ValueError):
        integrity.verify(path, *VALUES, digest)


@pytest.mark.parametrize("name", ["agent-host.json", ".host-units"])
def test_excluded_host_metadata_cannot_be_a_link(runtime, name):
    root, path, digest = baseline(runtime)
    (root / name).symlink_to(path)
    with pytest.raises(ValueError):
        integrity.verify(path, *VALUES, digest)
