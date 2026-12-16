"""Disposable Debian 12 CI: offline runtime and fresh host setup, never activation."""

import hashlib
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from scripts import install_agent_inactive as installer
from scripts import install_agent_launcher as launcher_installer
from scripts import install_agent_native as native_installer
from scripts import package_agent_native as native
from scripts import prepare_agent_host as host
from scripts import test_agent_service_packages as packages
from scripts import verify_agent_runtime as integrity

ERROR = "Inactive Debian agent installation unconfirmed"


def require(value):
    if not value:
        raise ValueError(ERROR)


def guard():
    # A separate container job, never a way to bypass the systemd fixture guard
    # on an operator machine. It never starts services or creates private plans.
    require(sys.platform == "linux" and os.geteuid() == 0
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
            and os.environ.get("CIQ_AGENT_DEBIAN_PACKAGE_TEST") == "1")
    release = platform.freedesktop_os_release()
    require(release.get("ID") == "debian" and release.get("VERSION_ID") == "12"
            and platform.machine() == "x86_64" and platform.libc_ver() == ("glibc", "2.36"))
    require(Path("/proc/1/comm").read_text().strip() != "systemd")
    require(not packages.INSTALL.exists() and not packages.INSTALL.is_symlink())
    verify_inactive()


def verify_inactive():
    for name, uid in packages.ACCOUNTS:
        for lookup, key in ((packages.pwd.getpwnam, name), (packages.pwd.getpwuid, uid),
                            (packages.policy.grp.getgrnam, name),
                            (packages.policy.grp.getgrgid, uid)):
            try:
                lookup(key)
            except KeyError:
                continue
            raise ValueError(ERROR)
    paths = [*packages.policy.PLANS, Path("/run/ciq-agent-supervisor"), installer.STORAGE]
    for parent in ("/etc/systemd/system", "/run/systemd/system",
                   "/usr/lib/systemd/system", "/lib/systemd/system"):
        paths.extend(Path(parent) / f"ciq-agent-{role}.service" for role in packages.policy.ROLES)
    require(not any(path.exists() or path.is_symlink() for path in paths))


def native_rehearsal(base, revision):
    """Guarded caller's fresh Debian CI base only; never install or allocate."""
    raw = packages.release.review.committed_files(revision)[native.SOURCE]
    directory = base / "native"
    directory.mkdir(mode=0o700)  # Never reuse or adopt an incoming build directory.
    source, binary = directory / "launch.c", directory / "launch"
    with source.open("xb") as stream:
        stream.write(raw)
    result = subprocess.run(
        [native.COMPILER, *native.FLAGS, str(source), "-o", str(binary)],
        cwd=directory, env={"PATH": "/usr/bin:/bin", "LANG": "C"},
        capture_output=True, timeout=20,
    )
    require(result.returncode == 0)
    payload = binary.read_bytes()
    require(64 <= len(payload) <= 1_000_000 and payload[:7] == b"\x7fELF\x02\x01\x01"
            and struct.unpack_from("<HH", payload, 16) == (3, 62))  # PIE, x86-64.
    require(not binary.is_symlink() and binary.stat().st_mode & 0o7022 == 0)
    # No arguments reaches the bootstrap's first deny, BEFORE clone, runtime,
    # cgroup, credential or identity inspection. This tests the target loader.
    native_refusal(binary)
    print(f"PASS: Debian 12 native bootstrap; revision {revision}; "
          f"source SHA-256 {hashlib.sha256(raw).hexdigest()}; "
          f"ELF SHA-256 {hashlib.sha256(payload).hexdigest()}")
    print("PASS: target native loader refuses missing arguments before any allocation")
    # Retained only through a separately verified inert release below. A build
    # receipt is not proof of compiler/linker provenance or activation authority.
    return binary


def native_refusal(binary):
    refused = subprocess.run([str(binary)], cwd="/", env={"LANG": "C.UTF-8"},
                             capture_output=True, timeout=3)
    require(refused.returncode == 125 and refused.stdout == b""
            and refused.stderr == b"single_call_launch_unavailable\n")



def integrity_rehearsal(output, revision, wheel_digest, native_digest):
    """Fresh public record plus deliberate corruption of this owned CI runtime."""
    output.mkdir()  # No adoption of an earlier baseline.
    path = output / "agent-runtime.json"
    values = (revision, wheel_digest, native_digest)
    digest = integrity.create(path, *values)
    integrity.verify(path, *values, digest)
    module = packages.INSTALL / "venv/lib/python3.11/site-packages/fastapi/__init__.py"
    original = module.read_bytes()
    mode = module.stat().st_mode & 0o7777
    injection = module.parent.parent / "ciq_unreviewed.pth"
    require(not injection.exists() and not injection.is_symlink())
    for fault in ("bytes", "mode", "injected-module"):
        try:
            if fault == "bytes":
                module.write_bytes(original + b"\n# unreviewed CI mutation\n")
            elif fault == "mode":
                module.chmod(mode ^ 0o100)
            else:
                with injection.open("xb") as stream:
                    stream.write(b"import ciq_unreviewed\n")
            try:
                integrity.verify(path, *values, digest)
            except ValueError:
                pass
            else:
                raise ValueError(ERROR)
        finally:
            # Only original fixture-owned public bytes; no operator repair API.
            if fault == "bytes":
                module.write_bytes(original)
            elif fault == "mode":
                module.chmod(mode)
            elif injection.exists():
                injection.unlink()
        integrity.verify(path, *values, digest)
    print("PASS: installed interpreter/dependencies/native inventory; byte/mode/injection "
          "drift denied without runtime execution")
    print(f"PASS: public installed runtime record exported; SHA-256 {digest}")
    return path, digest


def main():
    try:
        guard()  # Before downloads, builds, interpreter installation or writes.
        base = Path("/run") / ("ciq-debian-package-" + uuid4().hex[:16])
        base.mkdir(mode=0o755)
        packages.INSTALL.mkdir(mode=0o755)
        release_directory, revision, digest = packages.install(base)
        native_binary = native_rehearsal(base, revision)
        verify_inactive()
        print("PASS: Debian 12/glibc 2.36 artifacts installed without agent identities or units")
        # Export only the already verified public wheel release, never the
        # private interpreter, builder, service inputs or arbitrary output tree.
        output = packages.policy.ROOT / "output/agent-release"
        output.parent.mkdir(exist_ok=True)
        shutil.copytree(release_directory, output)  # Refuse an existing destination.
        packages.release.verify(output, revision, digest)
        print("PASS: verified public wheel release exported without activation inputs")
        python_output = output.parent / "agent-python"
        shutil.copytree(base / "python-bundle", python_output)
        packages.python_bundle.verify(python_output, revision)
        print("PASS: pinned public interpreter archive exported without local paths")
        native_output = output.parent / "agent-native"
        native_digest = native.create(native_output, revision, native_binary)
        print(f"PASS: inert public native release exported; manifest SHA-256 {native_digest}")
        shutil.rmtree(packages.INSTALL)
        installer.install(output, python_output, revision, digest)
        verify_inactive()
        print("PASS: inactive host installer consumed only offline verified artifacts")
        native_installer.install(native_output, revision, digest, native_digest)
        native_installer.verify(revision, digest, native_digest)
        native_refusal(packages.INSTALL / "native" / native.BINARY)
        try:
            native_installer.install(native_output, revision, digest, native_digest)
        except FileExistsError:
            pass
        else:
            raise ValueError(ERROR)
        verify_inactive()
        print("PASS: reviewed native artifact installed root-only; repeat refused; no activation")
        launcher_installer.install(revision, digest, native_digest)
        launcher_installer.verify(revision, digest, native_digest)
        # Verify the actual pinned interpreter's kernel APIs, not the CI runner's
        # Python build. Public dummy descriptors only; no credentials or units.
        code = """
import socket, subprocess, sys
from ciq_api.agent_linux_abi import os, signal
required = ((socket, ('MSG_CMSG_CLOEXEC',)),)
missing = [name for module, names in required for name in names if not hasattr(module, name)]
if missing:
    print('MISSING:'+','.join(missing))
    raise SystemExit(1)
from ciq_api.agent_history_issuer import _publish
from ciq_api.agent_installed_handoff import read_sealed
fd = _publish(b'{"dummy":"public"}')
if read_sealed(fd) != {'dummy':'public'}: raise SystemExit(2)
pidfd = os.pidfd_open(os.getpid(), 0)
try:
    signal.pidfd_send_signal(pidfd, 0)
finally:
    os.close(pidfd)
child = subprocess.Popen([sys.executable, '-I', '-B', '-c', 'raise SystemExit(0)'],
    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    env={'LANG':'C.UTF-8'}, cwd='/')
pidfd = os.pidfd_open(child.pid, 0)
try:
    result = os.waitid(os.P_PIDFD, pidfd, os.WEXITED)
    if result.si_pid != child.pid or result.si_status != 0: raise SystemExit(3)
    child.returncode = 0  # Original child reaped by original pidfd, no PID reaping.
finally:
    os.close(pidfd)
"""
        result = subprocess.run([str(packages.INSTALL / 'venv/bin/python'), '-I', '-B', '-c', code],
            stdin=subprocess.DEVNULL, capture_output=True, timeout=5, cwd='/',
            env={'LANG':'C.UTF-8'})
        if result.returncode:
            missing = re.fullmatch(rb'MISSING:([A-Za-z0-9_,]+)\n', result.stdout)
            if missing:
                print('FAIL: installed interpreter lacks '+missing[1].decode('ascii'))
        require(result.returncode == 0 and not result.stdout and not result.stderr)
        print('PASS: installed interpreter performs actual seals and original pidfd operations')
        for name in launcher_installer.NAMES:
            result = subprocess.run([str(packages.INSTALL / name), "invalid-argument"],
                capture_output=True, timeout=5, cwd="/", env={"LANG": "C.UTF-8"})
            require(result.returncode == 125 and not result.stdout and not result.stderr)
            # Exercise the actual installed module/import path too. This Debian
            # packaging container has no original systemd unit or enrollment;
            # both fixed entries must refuse before private input or network.
            result = subprocess.run([str(packages.INSTALL / name)],
                stdin=subprocess.DEVNULL, capture_output=True, timeout=5,
                cwd="/", env={"LANG": "C.UTF-8"})
            if result.returncode != 125 or result.stdout or result.stderr:
                # This exact inactive, no-stdin fixture has no private config.
                # Report only fixed entry name/status and public stack coordinates,
                # never arbitrary subprocess output or exception messages.
                classes = re.findall(rb"^([A-Za-z_][A-Za-z0-9_]*Error):", result.stderr, re.M)
                points = re.findall(rb'File "[^"\n]*/([a-z_]+\.py)", line ([0-9]+)',
                                    result.stderr)
                tags = [name, str(result.returncode), str(len(result.stdout)),
                        str(len(result.stderr))]
                tags.extend(c.decode('ascii') for c in classes[-2:])
                tags.extend(n.decode('ascii')+":"+line.decode('ascii')
                            for n, line in points[-6:])
                print("FAIL: fixed inactive launcher coordinates "+" ".join(tags))
                raise ValueError(ERROR)
        try:
            launcher_installer.install(revision, digest, native_digest)
        except ValueError:
            pass
        else:
            raise ValueError(ERROR)
        print("PASS: fixed installed launchers refuse arguments; repeat refused; no activation")
        runtime_record, runtime_digest = integrity_rehearsal(
            output.parent / "agent-runtime", revision, digest, native_digest)
        host.prepare(revision, digest)
        integrity.verify(runtime_record, revision, digest, native_digest, runtime_digest)
        print("PASS: runtime integrity preserved across separate inactive host preparation")
        host.identities()
        for role in installer.ROLES:
            unit = host.UNITS / f"ciq-agent-{role}.service"
            source = packages.release.review.committed_files(revision)[
                f"deploy/agent-controller/systemd/ciq-agent-{role}.service.example"]
            require(unit.read_bytes() == source)
        try:
            host.prepare(revision, digest)
        except ValueError:
            pass
        else:
            raise ValueError(ERROR)
        print("PASS: fresh Debian locked identities and static units prepared without activation")
        info = (installer.STORAGE / "receipts").lstat()
        require(info.st_uid == info.st_gid == installer.ACCOUNTS[2][1]
                and info.st_mode & 0o7777 == 0o700
                and not any((installer.STORAGE / "receipts").iterdir()))
        require(not (installer.STORAGE / "receipts/retained").exists())
        print("PASS: fresh persistent receipt namespace prepared without journal authority")
        # Only the fixture's fresh identities/units; never an operator uninstall.
        for role in installer.ROLES:
            (host.UNITS / f"ciq-agent-{role}.service").unlink()
        shutil.rmtree(installer.STORAGE)  # Only this fresh empty CI fixture.
        for name, _uid in reversed(installer.ACCOUNTS):
            host.run("/usr/sbin/userdel", name)
            host.run("/usr/sbin/groupdel", name, allowed=(0, 6))  # userdel may remove its group.
        verify_inactive()
        # These are fresh invocation-owned directories. No services were launched,
        # no database was contacted, and no private credential/receipt was made.
        shutil.rmtree(packages.INSTALL)
        shutil.rmtree(base)
        require(not packages.INSTALL.exists() and not base.exists())
        print("PASS: inactive Debian artifact installation removed")
    except Exception as error:
        # The isolated job container is discarded on failure too. Never print
        # arbitrary subprocess diagnostics or attempt to adopt/repair a runtime.
        # A fixed source location permits diagnosis without exception values,
        # account/tool output, file contents or interpreter frame locals.
        frame, locations = error.__traceback__, []
        while frame is not None:
            name = Path(frame.tb_frame.f_code.co_filename).name
            if name in {"test_agent_debian_package.py", "prepare_agent_host.py",
                        "install_agent_inactive.py", "install_agent_native.py",
                        "package_agent_native.py", "verify_agent_runtime.py"}:
                locations.append((name, frame.tb_lineno))
            frame = frame.tb_next
        for location in locations[-8:]:
            print(f"FAIL: inactive Debian preparation at {location[0]}:{location[1]}", flush=True)
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
