"""Explicit disposable root Linux CI: original read-only runtime mount admission.

Only small dummy public files are mounted; no installed interpreter is executed,
no role is launched, no database/credential/provider or network is involved.
The independently selected release inputs are synthetic, not build provenance.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import ExitStack
from pathlib import Path

from scripts.test_agent_single_call_cgroup import guard

INSTALL = Path("/opt/cashlessiq-agent")
LEASE = Path("/run/ciq-agent-host")
ROOT = Path(__file__).resolve().parents[1]
PASSES = (
    "PASS: read-only bind over writable filesystem refused",
    "PASS: reviewed read-only filesystem and original coordinator gate composed",
    "PASS: remount loss permanently fenced original runtime and lease",
    "PASS: nested runtime mount refused without revival",
    "PASS: byte-identical overmount refused without adoption",
    "PASS: invocation-owned runtime mounts and gate removed",
)


def admission():
    guard()
    if os.environ.get("CIQ_SINGLE_CALL_RUNTIME_TEST") != "1":
        raise SystemExit("Runtime mount acceptance requires explicit disposable CI")
    if any(path.exists() or path.is_symlink() for path in (INSTALL, LEASE)):
        raise SystemExit("Runtime mount acceptance refuses occupied paths")


def mount(*args):
    subprocess.run(("mount", *map(str, args)), check=True, capture_output=True, timeout=3)


def unmount(path):
    # No lazy/forced cleanup or adoption. Only mounts created by this invocation.
    subprocess.run(("umount", str(path)), check=True, capture_output=True, timeout=3)


def failure_coordinates(error):
    """Public fixture coordinates only, including sanitized error context.

    Never serialize exceptions, locals or arbitrary paths. Production errors
    remain redacted; this is an opted-in dummy-file CI diagnostic only.
    """
    allowed = {"agent_single_call_runtime.py", "agent_runtime_inventory.py"}
    points, seen = [], set()
    for _ in range(4):
        if error is None or id(error) in seen:
            break
        seen.add(id(error))
        trace = error.__traceback__
        for _ in range(32):
            if trace is None:
                break
            name = Path(trace.tb_frame.f_code.co_filename).name
            if name in allowed and 0 < trace.tb_lineno < 100_000:
                points.append(name + ":" + str(trace.tb_lineno))
            trace = trace.tb_next
        error = error.__context__
    return points[-6:]


def protect_fixture_opt(cleanup, base):
    """Private namespace only: do not chmod/chown the runner's shared /opt.

    Hosted runner /opt is writable by its runner user. Preserve tool visibility
    through an original bind alias, then shadow only this child's /opt with a
    fresh protected tmpfs. These tool aliases are outside runtime attestation.
    The outer process owns the fresh empty base and removes it ONLY after this
    private namespace exits. Loaded libraries can keep its original bind busy;
    never recursively delete through a live mount, force/lazy unmount or change
    shared tools. The kernel releases that private alias at namespace exit.
    """
    assert base.is_dir() and not base.is_symlink() and not list(base.iterdir())
    assert base.stat().st_uid == 0 and base.stat().st_mode & 0o7777 == 0o700
    # Public tool aliases must remain traversable after role UID loss. The
    # hosted interpreter may link OS libraries from its original tool prefix.
    # This changes only our fresh fixture ancestor, never shared tool/cache modes.
    # These libraries remain OUTSIDE runtime/OS provenance acceptance.
    base.chmod(0o755)
    original = base / "original"
    original.mkdir(mode=0o755)
    mount("--bind", "/opt", original)
    names = sorted(path.name for path in original.iterdir())
    assert len(names) <= 64 and "cashlessiq-agent" not in names
    mount("-t", "tmpfs", "-o", "size=1m,mode=755,nosuid,nodev", "ciq-private-opt", "/opt")
    cleanup.callback(unmount, "/opt")
    for name in names:
        (Path("/opt") / name).symlink_to(original / name)


def inside():
    assert os.readlink("/proc/self/ns/mnt") != os.environ["CIQ_RUNTIME_TEST_PARENT_MOUNT_NS"]
    sys.path.insert(0, str(ROOT / "apps/api/tests"))
    from ciq_api import agent_runtime_inventory as inventory
    from ciq_api.agent_single_call_lease import OwnedSingleCallHostLease
    from ciq_api.agent_single_call_runtime import OwnedSingleCallRuntime
    from single_call_fixtures import call_material

    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1",
    })

    class SyntheticAuthority:
        def admit(self, candidate):
            assert candidate == pin
            return "fresh"  # Dummy consent/provenance only; never production admission.

    authority = SyntheticAuthority()
    with ExitStack() as cleanup:
        protect_fixture_opt(cleanup, Path(os.environ["CIQ_FIXTURE_OPT_ALIAS_ROOT"]))
        INSTALL.mkdir(mode=0o755)
        cleanup.callback(INSTALL.rmdir)
        mount("-t", "tmpfs", "-o", "size=2m,mode=755,nosuid,nodev", "ciq-runtime-test", INSTALL)
        cleanup.callback(unmount, INSTALL)
        for name in ("python", "venv", "native"):
            (INSTALL / name).mkdir(mode=0o755)
        for name in ("agent-install.json", "python/dummy", "venv/dummy", "native/dummy",
                     "approved-coordinator", "approved-credential-source"):
            (INSTALL / name).write_bytes(b"DUMMY public file; never execute")
            (INSTALL / name).chmod(0o644)
        descriptor = os.open(INSTALL, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            entries = inventory.inventory(descriptor, INSTALL)
        finally:
            os.close(descriptor)
        values = {"revision": "a" * 40, "wheel_manifest_sha256": "b" * 64,
                  "native_manifest_sha256": "c" * 64}
        raw = json.dumps({
            "schema": "agent-installed-runtime-v1", **values, "activation": "disabled",
            "scope": sorted(inventory.ROOTS), "entries": entries,
        }, sort_keys=True, separators=(",", ":")).encode() + b"\n"

        def prepare():
            try:
                return OwnedSingleCallRuntime.prepare(
                    pin, authority, **values, record=raw,
                    record_sha256=hashlib.sha256(raw).hexdigest())
            except BaseException as error:
                print("Runtime check coordinates: " + ",".join(failure_coordinates(error)))
                raise

        def refused():
            try:
                unexpected = prepare()
            except ValueError:
                return
            unexpected.close()
            raise AssertionError("unsafe runtime admitted")

        with ExitStack() as bind:
            mount("--bind", INSTALL, INSTALL)
            bind.callback(unmount, INSTALL)
            mount("-o", "remount,bind,ro,nosuid,nodev", INSTALL)
            assert os.statvfs(INSTALL).f_flag & os.ST_RDONLY
            refused()  # This mount is ro, but its underlying tmpfs remains rw.
        print(PASSES[0])

        mount("-o", "remount,ro,nosuid,nodev", INSTALL)
        runtime = prepare()
        cleanup.callback(runtime.close)
        LEASE.mkdir(mode=0o700)
        cleanup.callback(shutil.rmtree, LEASE)
        owned = OwnedSingleCallHostLease.acquire(pin, runtime)
        cleanup.callback(owned.close)
        assert runtime.admit(pin) == owned.admit(pin) == "fresh"
        try:
            (INSTALL / "venv/dummy").write_bytes(b"must fail")
        except OSError as error:
            import errno
            assert error.errno == errno.EROFS
        else:
            raise AssertionError("reviewed filesystem writable")
        print(PASSES[1])

        mount("-o", "remount,rw,nosuid,nodev", INSTALL)
        assert owned.admit(pin) == "denied"
        mount("-o", "remount,ro,nosuid,nodev", INSTALL)
        assert runtime.admit(pin) == owned.admit(pin) == "denied"
        # A later matching scan cannot remove retained coordinator evidence.
        with ExitStack() as later:
            current = prepare()
            later.callback(current.close)
            try:
                competing = OwnedSingleCallHostLease.acquire(pin, current)
            except ValueError:
                pass
            else:
                competing.close()
                raise AssertionError("original coordinator evidence adopted")
        print(PASSES[2])

        with ExitStack() as nested:
            current = prepare()
            nested.callback(current.close)
            mount("-t", "tmpfs", "-o", "size=1m,ro,nosuid,nodev", "ciq-nested-test",
                  INSTALL / "venv")
            nested.callback(unmount, INSTALL / "venv")
            assert current.admit(pin) == "denied"
            refused()
        assert current.admit(pin) == "denied"
        print(PASSES[3])

        with ExitStack() as overmount:
            current = prepare()
            overmount.callback(current.close)
            before = INSTALL.stat()
            mount("--bind", INSTALL, INSTALL)
            overmount.callback(unmount, INSTALL)
            after = INSTALL.stat()
            assert (before.st_dev, before.st_ino) == (after.st_dev, after.st_ino)
            assert current.admit(pin) == "denied"
            refused()
        assert current.admit(pin) == "denied"
        print(PASSES[4])
    assert not INSTALL.exists() and not LEASE.exists()
    print(PASSES[5])


def main():
    admission()  # Before mount/subprocess/mutation, including direct --inside.
    if sys.argv[1:] == ["--inside"]:
        inside()
        return
    if sys.argv[1:]:
        raise SystemExit("Runtime mount acceptance accepts no operator selectors")
    # Parent cleanup sees no child-private mount and runs after child retirement.
    with tempfile.TemporaryDirectory(prefix="ciq-runtime-opt-") as alias:
        result = subprocess.run(("unshare", "--mount", "--propagation", "private", sys.executable,
                                 "-m", "scripts.test_agent_single_call_runtime", "--inside"),
                                cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=35,
                                env={**os.environ, "CIQ_FIXTURE_OPT_ALIAS_ROOT": alias,
                                     "CIQ_RUNTIME_TEST_PARENT_MOUNT_NS":
                                     os.readlink("/proc/self/ns/mnt")})
    import re
    lines = result.stdout.decode(errors="replace").splitlines()
    diagnostic = re.compile(
        r"Runtime check coordinates: (?:agent_(?:single_call_runtime|runtime_inventory)"
        r"\.py:[1-9][0-9]{0,4},?){0,6}")
    for line in lines:
        if line in PASSES or diagnostic.fullmatch(line):
            print(line)
    summaries = [line for line in lines if not diagnostic.fullmatch(line)]
    if result.returncode or summaries != list(PASSES):
        # No arbitrary error/output relay; these fixed public source coordinates
        # make a failed stage inspectable in the disposable job.
        coordinates = re.findall(r'File "[^"\n]*/test_agent_single_call_runtime.py", line (\d+)',
                                 result.stderr.decode(errors="replace"))
        print("Runtime probe failed at public source lines: " + ",".join(coordinates[-6:]))
        raise SystemExit("Runtime mount acceptance unconfirmed")


if __name__ == "__main__":
    main()
