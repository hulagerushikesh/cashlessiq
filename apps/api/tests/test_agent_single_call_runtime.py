"""Real no-follow files with simulated root/proc/mount facts on the Mac.

The separate opted-in Linux probe checks actual mount IDs and read-only kernel
semantics. No test loads an installed interpreter or invokes a provider.
"""

import hashlib
import json
import os
from datetime import timedelta
from types import SimpleNamespace

import pytest
from test_agent_single_call_inputs import setup as input_setup  # noqa: F401

from ciq_api import agent_runtime_inventory as inventory
from ciq_api import agent_single_call_lease as lease
from ciq_api import agent_single_call_runtime as m

VALUES = {"revision": "a" * 40, "wheel_manifest_sha256": "b" * 64,
          "native_manifest_sha256": "c" * 64}
MOUNT = b"7 1 0:1 / /opt/cashlessiq-agent ro,nosuid,nodev - tmpfs dummy ro,size=2m\n"


@pytest.fixture
def setup(request, monkeypatch):
    s = request.getfixturevalue("input_setup")
    root = s.root / "opt/cashlessiq-agent"
    root.mkdir(parents=True, mode=0o755)
    for name in ("python", "python/bin", "venv", "native"):
        (root / name).mkdir(mode=0o755)
    for name in ("agent-install.json", "python/bin/python3.11", "venv/module.py",
                 "native/single-call-launch", "approved-coordinator", "approved-credential-source"):
        (root / name).write_bytes(b"DUMMY public reviewed bytes; never execute")
        (root / name).chmod(0o644)
    (root / "python/bin/python").symlink_to("python3.11")
    (s.root / "run/ciq-agent-host").mkdir(mode=0o700)
    s.runtime, s.mounts, s.namespace, s.readonly, s.mount_id = root, MOUNT, "mnt:[7]", True, b"7"
    original_stat = s.fs.stat

    def mapped_stat(name, *args, **kwargs):
        if name == m.INSTALL:
            name = root
        return original_stat(name, *args, **kwargs)

    def readlink(name, *args, **kwargs):
        if name == "/proc/self/ns/mnt":
            return s.namespace
        return os.readlink(name, *args, **kwargs)

    def read_proc(name, maximum):
        if name == "/proc/self/mountinfo":
            return s.mounts
        assert name.startswith("/proc/self/fdinfo/") and maximum == 4096
        return b"pos:\t0\nmnt_id:\t" + s.mount_id + b"\n"

    monkeypatch.setattr(s.fs, "stat", mapped_stat)
    monkeypatch.setattr(s.fs, "readlink", readlink)
    monkeypatch.setattr(s.fs, "fstatvfs",
                        lambda fd: SimpleNamespace(f_flag=os.ST_RDONLY if s.readonly else 0))
    for module in (m, inventory, lease):
        monkeypatch.setattr(module, "os", s.fs)
    for module in (m, lease):
        monkeypatch.setattr(module, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(m, "read_proc", read_proc)
    descriptor = s.fs.open(root, m.DIRECTORY_FLAGS)
    try:
        entries = inventory.inventory(descriptor, m.INSTALL)
    finally:
        os.close(descriptor)
    s.record = json.dumps({
        "schema": "agent-installed-runtime-v1", **VALUES, "activation": "disabled",
        "scope": sorted(inventory.ROOTS), "entries": entries,
    }, sort_keys=True, separators=(",", ":")).encode() + b"\n"
    s.digest = hashlib.sha256(s.record).hexdigest()
    s.opened.clear()
    return s


def prepare(s, **updates):
    values = {**VALUES, "record": s.record, "record_sha256": s.digest, **updates}
    return m.OwnedSingleCallRuntime.prepare(s.pin, s.authority, **values)


def released(s):
    for descriptor in set(s.opened):
        with pytest.raises(OSError):
            os.fstat(descriptor)


def test_reviewed_runtime_is_retained_and_composes_beneath_original_host_lease(setup):
    s = setup
    runtime = prepare(s)
    owned = lease.OwnedSingleCallHostLease.acquire(s.pin, runtime)
    try:
        assert runtime.admit(s.pin) == owned.admit(s.pin) == "fresh"
        assert all(not os.get_inheritable(entry[2]) for entry in runtime._directories)
        # Runtime admission loss propagates through the existing lease. A later
        # repaired mount response cannot revive either original object.
        s.readonly = False
        assert owned.admit(s.pin) == "denied"
        s.readonly = True
        assert runtime.admit(s.pin) == owned.admit(s.pin) == "denied"
    finally:
        owned.close()
        runtime.close()
    released(s)
    assert (s.root / "run/ciq-agent-host/single-call.lease").exists()


@pytest.mark.parametrize("fault", ["platform", "uid", "pin-type", "pin-corrupt", "v1",
                                   "expired", "revision", "record-digest", "wheel-digest",
                                   "native-digest", "record-type", "record-size", "wrong-record"])
def test_invalid_review_is_rejected_before_authority_or_filesystem(setup, monkeypatch, fault):
    s = setup
    updates = {}
    if fault == "platform":
        m.sys.platform = "darwin"
    elif fault == "uid":
        monkeypatch.setattr(s.fs, "getuid", lambda: 501)
    elif fault == "pin-type":
        s.pin = s.pin.model_dump()
    elif fault == "pin-corrupt":
        s.pin = s.pin.model_copy(update={"address_ipv4": "127.0.0.1"})
    elif fault == "v1":
        s.pin = s.pin.model_copy(update={"protocol": "prepared-single-provider-call-v1",
                                      "address_ipv4": None})
    elif fault == "expired":
        s.pin = s.pin.model_copy(update={"ends_at": s.pin.starts_at + timedelta(seconds=1)})
    elif fault in ("revision", "record-digest", "wheel-digest", "native-digest"):
        updates[{"revision": "revision", "record-digest": "record_sha256",
                 "wheel-digest": "wheel_manifest_sha256",
                 "native-digest": "native_manifest_sha256"}[fault]] = "invalid"
    elif fault == "record-type":
        updates["record"] = s.record.decode()
    elif fault == "record-size":
        monkeypatch.setattr(inventory, "MAX_RECORD", 1)
    else:
        updates["record"] = b"different record"
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s, **updates)
    assert not s.opened
    s.authority.admit.assert_not_called()


@pytest.mark.parametrize("answer", ["recovery", "denied", True, None, "fresh "])
def test_enclosing_uncertain_host_denies_before_runtime_access(setup, answer):
    s = setup
    s.authority.admit.return_value = answer
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s)
    assert not s.opened


@pytest.mark.parametrize("fault", ["changed-bytes", "new-file", "unsafe-mode", "wrong-anchor",
                                   "noncanonical", "activated", "self-selected"])
def test_matching_digest_alone_does_not_admit_runtime_or_unreviewed_anchor(setup, fault):
    s = setup
    updates = {}
    if fault == "changed-bytes":
        (s.runtime / "venv/module.py").write_bytes(b"changed")
    elif fault == "new-file":
        (s.runtime / "venv/injected.pth").write_bytes(b"unreviewed")
    elif fault == "unsafe-mode":
        (s.runtime / "venv/module.py").chmod(0o666)
    elif fault == "wrong-anchor":
        updates["revision"] = "d" * 40
    elif fault == "noncanonical":
        s.record = json.dumps(json.loads(s.record), indent=2).encode()
        s.digest = hashlib.sha256(s.record).hexdigest()
    elif fault == "activated":
        s.record = s.record.replace(b'"activation":"disabled"', b'"activation":"enabled"')
        s.digest = hashlib.sha256(s.record).hexdigest()
    else:
        # A replacement record does not replace the independently selected digest.
        s.record = s.record.replace(b'"revision":"a', b'"revision":"d')
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s, **updates)
    released(s)


@pytest.mark.parametrize("fault", ["mount-rw", "super-rw", "bind-ro", "nested", "duplicate",
                                   "no-nodev", "no-nosuid", "subtree", "different-id",
                                   "missing", "malformed", "oversized"])
def test_mount_shape_is_checked_before_inventory_reads(setup, monkeypatch, fault):
    s = setup
    if fault == "mount-rw":
        s.mounts = MOUNT.replace(b"ro,nosuid", b"rw,nosuid")
    elif fault == "super-rw":
        s.mounts = MOUNT.replace(b"dummy ro,", b"dummy rw,")
    elif fault == "bind-ro":
        s.readonly = False
    elif fault == "nested":
        s.mounts += MOUNT.replace(b"7 1", b"8 7").replace(
            b"/opt/cashlessiq-agent ", b"/opt/cashlessiq-agent/venv ")
    elif fault == "duplicate":
        s.mounts += MOUNT
    elif fault in ("no-nodev", "no-nosuid"):
        s.mounts = MOUNT.replace(b"," + fault.removeprefix("no-").encode(), b"")
    elif fault == "subtree":
        s.mounts = MOUNT.replace(b"0:1 / ", b"0:1 /subtree ")
    elif fault == "different-id":
        s.mount_id = b"8"
    elif fault == "missing":
        s.mounts = b""
    elif fault == "malformed":
        s.mounts = b"bad mountinfo"
    else:
        s.mounts = MOUNT * (m.MAX_MOUNTS // len(MOUNT) + 1)
    monkeypatch.setattr(inventory, "inventory", lambda *a: pytest.fail("inventory read"))
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        prepare(s)
    released(s)


@pytest.mark.parametrize("fault", ["namespace", "mount", "mount-id", "readonly", "pid", "pin",
                                   "authority", "ancestor", "root-replacement", "inheritable"])
def test_original_runtime_loss_fences_without_revival_or_implicit_close(setup, monkeypatch, fault):
    s = setup
    runtime = prepare(s)
    pin = s.pin
    try:
        if fault == "namespace":
            s.namespace = "mnt:[8]"
        elif fault == "mount":
            s.mounts = MOUNT.replace(b"size=2m", b"size=3m")
        elif fault == "mount-id":
            s.mount_id = b"8"
        elif fault == "readonly":
            s.readonly = False
        elif fault == "pid":
            monkeypatch.setattr(s.fs, "getpid", lambda: runtime._pid + 1)
        elif fault == "pin":
            pin = pin.model_copy(update={"operation_id": "different"})
        elif fault == "authority":
            s.authority.admit.return_value = "recovery"
        elif fault == "ancestor":
            (s.root / "opt").chmod(0o777)
        elif fault == "root-replacement":
            s.runtime.rename(s.runtime.with_name("old"))
            s.runtime.mkdir(mode=0o755)
        else:
            os.set_inheritable(runtime._directories[-1][2], True)
        assert runtime.admit(pin) == "denied"
        s.namespace, s.mounts, s.mount_id, s.readonly = "mnt:[7]", MOUNT, b"7", True
        s.authority.admit.return_value = "fresh"
        assert runtime.admit(s.pin) == "denied"
        assert runtime._directories  # Explicit caller retains release duty.
    finally:
        runtime.close()
    released(s)


def test_probe_cannot_substitute_identical_inode_on_another_mount(setup, monkeypatch):
    s = setup
    runtime = prepare(s)
    original = m.mount_id
    held = runtime._directories[-1][2]
    monkeypatch.setattr(m, "mount_id", lambda fd: original(fd) if fd == held else b"8")
    try:
        assert runtime.admit(s.pin) == "denied"
    finally:
        runtime.close()
    released(s)


@pytest.mark.parametrize("stage", ["inventory", "postflight", "admit", "close"])
def test_cancellation_releases_every_owned_handle_and_never_returns_fresh(
    setup, monkeypatch, stage,
):
    s = setup
    runtime = prepare(s) if stage in ("admit", "close") else None
    error = KeyboardInterrupt()
    if stage == "inventory":
        monkeypatch.setattr(inventory, "inventory", lambda *a: (_ for _ in ()).throw(error))
    elif stage in ("postflight", "admit"):
        s.authority.admit.side_effect = error
        if stage == "postflight":
            s.authority.admit.side_effect = ["fresh", error]
    else:
        original_close = s.fs.close
        called = []

        def close(fd):
            original_close(fd)
            called.append(fd)
            if len(called) == 1:
                raise OSError("DUMMY close lost ACK")
            if len(called) == 2:
                raise error
        monkeypatch.setattr(s.fs, "close", close)
    with pytest.raises(KeyboardInterrupt):
        if stage in ("inventory", "postflight"):
            prepare(s)
        elif stage == "admit":
            try:
                runtime.admit(s.pin)
            finally:
                runtime.close()
        else:
            runtime.close()
    if runtime is not None:
        assert runtime.admit(s.pin) == "denied"
    released(s)


@pytest.mark.parametrize("raw", [b"", b"mnt_id: 7\nmnt_id: 7\n", b"mnt_id: bad\n",
                                b"mnt_id: 7 extra\n"])
def test_ambiguous_descriptor_mount_identity_is_rejected(monkeypatch, raw):
    monkeypatch.setattr(m, "read_proc", lambda *a: raw)
    with pytest.raises(ValueError, match="^" + m.ERROR + "$"):
        m.mount_id(1)


def test_unprepared_and_closed_objects_never_admit(setup):
    s = setup
    runtime = m.OwnedSingleCallRuntime()
    assert runtime.admit(s.pin) == "denied"
    runtime.close()
    assert runtime.admit(s.pin) == "denied" and not s.opened
