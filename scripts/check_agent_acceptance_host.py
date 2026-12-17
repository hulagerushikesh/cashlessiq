"""Read-only named host readiness gates before transferring or executing runtime bytes."""

import argparse
import json
import os
import platform
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from time import monotonic, sleep

CONTROLLERS = {"cpu", "memory", "pids"}
ADDRESSES = {"execution": "10.42.0.2", "history": "10.42.0.3"}
RUNTIME = Path("/opt/cashlessiq-agent")


def command(*argv):
    result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True,
                            text=True, check=True, timeout=4,
                            env={"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "C.UTF-8"})
    return result.stdout.strip()


def read(path):
    with Path(path).open() as stream:
        value = stream.read(65537)
    if len(value) > 65536:
        raise ValueError("Host fact exceeds bound")
    return value.strip()


def clock_synchronized():
    until = monotonic() + 20
    while True:
        if command("/usr/bin/timedatectl", "show", "-p", "NTPSynchronized", "--value") == "yes":
            return True
        if monotonic() >= until:
            return False
        sleep(1)


def address_present(address):
    interfaces = json.loads(command("/usr/sbin/ip", "-j", "-4", "addr", "show"))
    return sum(a["local"] == address for interface in interfaces
               for a in interface.get("addr_info", [])) == 1


def protected_directory(path):
    info = Path(path).lstat()
    return stat.S_ISDIR(info.st_mode) and info.st_uid == 0 and not info.st_mode & 0o022


def available_memory():
    values = dict(line.split(":", 1) for line in read("/proc/meminfo").splitlines())
    size, unit = values["MemAvailable"].split()
    return unit == "kB" and int(size) >= 786432


def core_not_piped():
    pattern = read("/proc/sys/kernel/core_pattern")
    return bool(pattern) and not pattern.startswith("|")


def staging_space():
    info = os.statvfs("/run")
    return info.f_bavail * info.f_frsize >= 96 * 1024**2


def execution_checks():
    return {
        "debian-12": lambda: (
            platform.freedesktop_os_release().get("ID") == "debian"
            and platform.freedesktop_os_release().get("VERSION_ID") == "12"),
        "amd64-glibc": lambda: (platform.machine() == "x86_64"
                                and platform.libc_ver() == ("glibc", "2.36")),
        "tar-data-filter": lambda: hasattr(tarfile, "data_filter"),
        "protected-install-parent": lambda: protected_directory("/")
        and protected_directory(RUNTIME.parent),
        "runtime-absent": lambda: not RUNTIME.exists() and not RUNTIME.is_symlink(),
        "cgroup-v2-controllers": lambda: CONTROLLERS.issubset(
            read("/sys/fs/cgroup/cgroup.controllers").split()),
        "dumpable-zero": lambda: read("/proc/sys/fs/suid_dumpable") == "0",
        "no-piped-core": core_not_piped,
        "staging-space": staging_space,
        "google-trust-roots": lambda: any(
            Path("/usr/share/ca-certificates/mozilla").glob("GTS_Root_R*.crt")),
    }


def checks(role, after_preview_stop):
    result = {
        "root": lambda: os.geteuid() == 0,
        "systemd": lambda: read("/proc/1/comm") == "systemd",
        "swap-empty": lambda: len(read("/proc/swaps").splitlines()) == 1,
        "private-address": lambda: address_present(ADDRESSES[role]),
    }
    if role == "execution":
        result.update(execution_checks())
        if after_preview_stop:
            result["available-memory"] = available_memory
    result["clock-synchronized"] = clock_synchronized
    return result


def report(gates, emit=print):
    """Always report each named gate, including failures and unreadable facts."""
    passed = True
    for label, check in gates.items():
        try:
            valid = check() is True
        except Exception:
            valid = False
        emit(f"{'PASS' if valid else 'FAIL'}: readiness gate {label}")
        passed &= valid
    return passed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("role", choices=sorted(ADDRESSES))
    parser.add_argument("--after-preview-stop", action="store_true")
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() != 0:
        raise SystemExit("FAIL: readiness gate root-linux")
    if not report(checks(args.role, args.after_preview_stop),
                  emit=lambda message: print(message, flush=True)):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
