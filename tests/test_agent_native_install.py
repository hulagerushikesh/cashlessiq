"""Native install snapshot, collision and no-activation controls; no Docker."""

import os
import stat
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import install_agent_native as installer

ORIGINAL_MANAGER = installer.host.manager_inactive


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    root = tmp_path / "runtime"
    root.mkdir(mode=0o755)
    revision, wheels = "a" * 40, "b" * 64
    monkeypatch.setattr(installer.runtime, "INSTALL", root)
    monkeypatch.setattr(installer.runtime, "host_guard", lambda: None)
    monkeypatch.setattr(installer.runtime, "inactive", lambda: None)
    monkeypatch.setattr(installer.host, "fresh_units", lambda **_: None)
    monkeypatch.setattr(installer.host, "manager_inactive", lambda **_: None)
    monkeypatch.setattr(installer.host, "run", lambda *_a, **_k: pytest.fail("Host mutated"))
    monkeypatch.setattr(installer.runtime.python_bundle, "expected", lambda _: (
        "python", {"sha256": "c" * 64}, b""))

    def missing(_):
        raise KeyError

    for owner, name in ((installer.runtime.pwd, "getpwnam"),
                        (installer.runtime.pwd, "getpwuid"),
                        (installer.runtime.grp, "getgrnam"),
                        (installer.runtime.grp, "getgrgid")):
        monkeypatch.setattr(owner, name, missing)
    raw = installer.native.release.canonical({
        "schema": "agent-inactive-install-v1", "revision": revision,
        "wheel_manifest_sha256": wheels, "python_sha256": "c" * 64,
        "activation": "disabled",
    })
    (root / "agent-install.json").write_bytes(raw)
    (root / "agent-install.json").chmod(0o644)
    # Real contents/modes/links, synthetic root ownership on the operator Mac.
    # Actual UID/GID and target loader are exercised in disposable Debian CI.
    original = Path.lstat

    def details(path, *args, **kwargs):
        item = original(path, *args, **kwargs)
        if path.is_relative_to(root):
            values = list(item)
            values[4:6] = [0, 0]
            return os.stat_result(values)
        return item

    monkeypatch.setattr(Path, "lstat", details)
    source = b"/* selected source */\n"
    monkeypatch.setattr(installer.native.release.review, "committed_files",
                        lambda _: {installer.native.SOURCE: source})
    payload = bytearray(80)
    payload[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HH", payload, 16, 3, 62)
    binary = tmp_path / "compiled"
    binary.write_bytes(payload)
    directory = tmp_path / "release"
    digest = installer.native.create(directory, revision, binary)
    yield root, directory, revision, wheels, digest, bytes(payload)
    if (root / "native").is_dir() and not (root / "native").is_symlink():
        (root / "native").chmod(0o700)  # Fixture-owned directory, not an uninstall API.


def test_verified_snapshot_installed_root_only_without_running_any_artifact(prepared, monkeypatch):
    root, directory, revision, wheels, digest, payload = prepared
    original = installer.native.verified_files

    def verified(*args):
        files = original(*args)
        (directory / installer.native.BINARY).write_bytes(b"replaced after verification")
        return files

    monkeypatch.setattr(installer.native, "verified_files", verified)
    # Do not mutate the installed files during the final independent readback.
    installer.install(directory, revision, wheels, digest)
    native = root / "native"
    assert (native / installer.native.BINARY).read_bytes() == payload
    assert native.stat().st_mode & 0o7777 == 0o500
    assert (native / installer.native.BINARY).stat().st_mode & 0o7777 == 0o500
    assert (native / installer.native.MANIFEST).stat().st_mode & 0o7777 == 0o400
    assert set(p.name for p in root.iterdir()) == {"native", "agent-install.json"}
    assert installer.verify(revision, wheels, digest) == (
        installer.native.release.review.sha256(payload))


@pytest.mark.parametrize("fault", ["receipt", "wheel", "native-digest", "target", "active"])
def test_denials_precede_destination_creation(prepared, monkeypatch, fault):
    root, directory, revision, wheels, digest, _ = prepared
    if fault == "receipt":
        (root / "agent-install.json").write_bytes(b"wrong revision or active receipt")
    elif fault == "wheel":
        wheels = "d" * 64
    elif fault == "native-digest":
        digest = "e" * 64
    else:
        def deny():
            raise ValueError("denied")
        monkeypatch.setattr(installer.runtime,
                            "host_guard" if fault == "target" else "inactive", deny)
    with pytest.raises(ValueError):
        installer.install(directory, revision, wheels, digest)
    assert not (root / "native").exists()


@pytest.mark.parametrize("fault", ["directory", "symlink", "dangling"])
def test_existing_native_or_partial_install_is_retained_and_never_overwritten(prepared, fault):
    root, directory, revision, wheels, digest, _ = prepared
    destination, owner = root / "native", root / "owner"
    if fault == "directory":
        destination.mkdir()
        (destination / "partial").write_bytes(b"retained")
    else:
        if fault == "symlink":
            owner.mkdir()
            (owner / "private").write_bytes(b"owner")
        destination.symlink_to(owner)
    with pytest.raises(FileExistsError):
        installer.install(directory, revision, wheels, digest)
    if fault == "directory":
        assert (destination / "partial").read_bytes() == b"retained"
    elif fault == "symlink":
        assert (owner / "private").read_bytes() == b"owner"


@pytest.mark.parametrize("fault", ["write", "postflight"])
def test_failed_install_keeps_partial_output_without_completion_and_refuses_retry(
    prepared, monkeypatch, fault,
):
    root, directory, revision, wheels, digest, _ = prepared
    original = installer.write
    def write(path, *args):
        if path.name == installer.native.SOURCE_FILE:
            raise OSError("private diagnostic")
        original(path, *args)
    calls = []
    def inactive():
        calls.append(1)
        if len(calls) == 2:
            raise ValueError("changed during installation")
    monkeypatch.setattr(installer, "write" if fault == "write" else "inactive",
                        write if fault == "write" else inactive)
    with pytest.raises((ValueError, OSError)):
        installer.install(directory, revision, wheels, digest)
    assert (root / "native" / installer.native.BINARY).exists()
    assert not (root / "native" / installer.native.MANIFEST).exists()
    monkeypatch.setattr(installer, "inactive", lambda: None)
    with pytest.raises(FileExistsError):
        installer.install(directory, revision, wheels, digest)


@pytest.mark.parametrize("fault", ["uid", "gid", "writable", "setuid", "hardlink", "symlink"])
def test_installed_protection_rejects_owner_mode_and_link_changes(monkeypatch, fault):
    mode = stat.S_IFREG | 0o500
    if fault == "writable":
        mode |= 0o020
    elif fault == "setuid":
        mode |= 0o4000
    elif fault == "symlink":
        mode = stat.S_IFLNK | 0o500
    monkeypatch.setattr(Path, "lstat", lambda _: SimpleNamespace(
        st_mode=mode, st_uid=501 if fault == "uid" else 0,
        st_gid=20 if fault == "gid" else 0, st_nlink=2 if fault == "hardlink" else 1))
    with pytest.raises(ValueError):
        installer.protected(Path("native"), 0o500)


@pytest.mark.parametrize("lookup", ["getpwnam", "getpwuid", "getgrnam", "getgrgid"])
def test_provider_identity_collision_blocks_install(prepared, monkeypatch, lookup):
    root, directory, revision, wheels, digest, _ = prepared
    owner = installer.runtime.pwd if lookup.startswith("getpw") else installer.runtime.grp
    monkeypatch.setattr(owner, lookup, lambda _: object())
    with pytest.raises(ValueError):
        installer.install(directory, revision, wheels, digest)
    assert not (root / "native").exists()


def test_provider_held_by_manager_blocks_install(prepared, monkeypatch):
    root, directory, revision, wheels, digest, _ = prepared
    monkeypatch.setattr(Path, "read_text", lambda *_a, **_k: "systemd\n")
    # Exercise the real manager validator with a live provider after three quiet roles.
    seen = []
    def run(*args, **kwargs):
        seen.append(args[2])
        return SimpleNamespace(stdout=(
            "LoadState=not-found\nActiveState=inactive\nSubState=dead\nMainPID="
            + ("52" if args[2] == "ciq-agent-provider.service" else "0")
            + "\nControlPID=0\nJob=\n").encode())
    monkeypatch.setattr(installer.host, "manager_inactive", ORIGINAL_MANAGER)
    monkeypatch.setattr(installer.host, "run", run)
    with pytest.raises(ValueError):
        installer.install(directory, revision, wheels, digest)
    assert seen[-1] == "ciq-agent-provider.service" and len(seen) == 4
    assert not (root / "native").exists()
