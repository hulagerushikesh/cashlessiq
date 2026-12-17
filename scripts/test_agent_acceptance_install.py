"""Rehearse the original inactive runtime in disconnected disposable Debian CI."""

import argparse
import errno
import os
import shutil
import socket
import subprocess
import tarfile
from pathlib import Path

from scripts import install_agent_acceptance as acceptance
from scripts import install_agent_inactive as installer
from scripts import install_agent_launcher as launchers
from scripts import install_agent_native as native
from scripts import verify_agent_acceptance_artifacts as accepted

ARTIFACTS = Path("/ciq-artifacts")
RUNTIME = installer.INSTALL
PINS = accepted.fixture_release()


def guard():
    installer.host_guard()
    if (os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
            or os.environ.get("CIQ_AGENT_ACCEPTANCE_INSTALL_TEST") != "1"
            or Path("/proc/1/comm").read_text().strip() == "systemd"
            or set(name for _, name in socket.if_nameindex()) != {"lo"}
            or not os.statvfs(ARTIFACTS).f_flag & os.ST_RDONLY
            or not os.statvfs(Path(__file__)).f_flag & os.ST_RDONLY):
        raise RuntimeError("Requires the disconnected disposable Debian acceptance job")
    native.inactive()
    if shutil.which("git") is not None:
        raise RuntimeError("The fixture must verify/install without Git")


def verify_inventory():
    acceptance.verify_inventory(ARTIFACTS, PINS)


def install():
    # Reproduce the older Debian guest's missing backport and the private
    # staging shell's restrictive umask without changing artifact bytes.
    if hasattr(tarfile, "data_filter"):
        del tarfile.data_filter
    previous = os.umask(0o077)
    try:
        acceptance.install(ARTIFACTS, PINS)
    finally:
        os.umask(previous)
    verify_inventory()
    native.inactive()
    print("PASS: Git-free fresh installation matches the original six-root runtime inventory",
          flush=True)


def expect_refusal(entry, *arguments, error=b""):
    result = subprocess.run([str(entry), *arguments], cwd="/", env={"LANG": "C.UTF-8"},
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=5)
    if (result.returncode, result.stdout, result.stderr) != (125, b"", error):
        raise RuntimeError(f"Unexpected inactive exit of {entry.name}: {result.returncode}")


def exercise_read_only():
    if not os.statvfs(RUNTIME).f_flag & os.ST_RDONLY:
        raise RuntimeError("Fixture runtime is writable")
    try:
        (RUNTIME / ".fixture-write-probe").touch(exist_ok=False)
    except OSError as exc:
        if exc.errno != errno.EROFS:
            raise
    else:
        raise RuntimeError("Fixture write probe unexpectedly succeeded")
    verify_inventory()
    expect_refusal(RUNTIME / "native" / native.native.BINARY,
                   error=b"single_call_launch_unavailable\n")
    for name in launchers.NAMES:
        expect_refusal(RUNTIME / name, "unexpected-argument")
        expect_refusal(RUNTIME / name)
    verify_inventory()
    native.inactive()
    print("PASS: native binary and both original launchers refuse inactive invocation "
          "with runtime bytes unchanged on a read-only mount", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("install", "read-only"))
    args = parser.parse_args()
    guard()
    if args.phase == "install":
        install()
    else:
        exercise_read_only()


if __name__ == "__main__":
    main()
