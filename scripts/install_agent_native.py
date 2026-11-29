"""Install one reviewed native artifact on an inactive Debian runtime; never run it.

Requires a trusted exclusive root operator and independent revision/wheel/native
receipt digests. The runtime receipt anchors the revision; it does not re-attest
every installed interpreter/library byte or finish host admission. Install before
host account/unit preparation. Partial directories are retained, never repaired.
"""

import argparse
import os
import re
import stat
from pathlib import Path

from scripts import install_agent_inactive as runtime
from scripts import package_agent_native as native
from scripts import prepare_agent_host as host

ERROR = "Inactive native installation unconfirmed; retain partial output for review"


def require(value):
    if not value:
        raise ValueError(ERROR)


def protected(path, mode, *, directory=False):
    info = path.lstat()
    require((stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode))
            and info.st_uid == info.st_gid == 0 and stat.S_IMODE(info.st_mode) == mode
            and (directory or info.st_nlink == 1))


def anchor(revision, wheel_digest):
    runtime.host_guard()  # Before any input reads or destination mutation.
    require(type(wheel_digest) is str and re.fullmatch(r"[0-9a-f]{64}", wheel_digest))
    protected(runtime.INSTALL, 0o755, directory=True)
    receipt = runtime.INSTALL / "agent-install.json"
    protected(receipt, 0o644)
    _, pin, _ = runtime.python_bundle.expected(revision)
    expected = native.release.canonical({
        "schema": "agent-inactive-install-v1", "revision": revision,
        "wheel_manifest_sha256": wheel_digest, "python_sha256": pin["sha256"],
        "activation": "disabled",
    })
    require(native.release.dependencies.read_regular(receipt, 4096) == expected)


def inactive():
    runtime.inactive()
    # The older inactive service path has no provider account/unit. Refuse a
    # collision with the new role too; creating that role is not this installer's
    # job. No call plan, journal, token, unit or cgroup is created here.
    for lookup, key in ((runtime.pwd.getpwnam, "ciq-agent-provider"),
                        (runtime.pwd.getpwuid, 53004),
                        (runtime.grp.getgrnam, "ciq-agent-provider"),
                        (runtime.grp.getgrgid, 53004)):
        try:
            lookup(key)
        except KeyError:
            continue
        raise ValueError(ERROR)
    for path in (Path("/run/ciq-agent-provider"), Path("/run/ciq-agent-single-call")):
        host.absent(path)
    # Include hierarchical drop-ins, generated units and manager-held services.
    host.fresh_units(roles=(*runtime.ROLES, "provider"))
    host.manager_inactive(missing=True, roles=(*runtime.ROLES, "provider"))


def verify(revision, wheel_digest, native_digest):
    anchor(revision, wheel_digest)
    destination = runtime.INSTALL / "native"
    protected(destination, 0o500, directory=True)
    for name in (native.BINARY, native.SOURCE_FILE, native.MANIFEST):
        protected(destination / name, 0o500 if name == native.BINARY else 0o400)
    return native.verify(destination, revision, native_digest)


def write(path, payload, mode):
    with path.open("xb") as stream:
        stream.write(payload)
        stream.flush()
        os.fchmod(stream.fileno(), mode)
        os.fsync(stream.fileno())


def install(directory, revision, wheel_digest, native_digest):
    anchor(revision, wheel_digest)
    inactive()
    # Retain a verified snapshot, so concurrent changes in the input artifact
    # cannot swap executable bytes after verification. Excludes arbitrary files.
    files = native.verified_files(directory, revision, native_digest)
    destination = runtime.INSTALL / "native"
    destination.mkdir(mode=0o700)
    for name in (native.BINARY, native.SOURCE_FILE):
        write(destination / name, files[name], 0o500 if name == native.BINARY else 0o400)
        require(native.release.dependencies.read_regular(
            destination / name, len(files[name])) == files[name])
    inactive()
    write(destination / native.MANIFEST, files[native.MANIFEST], 0o400)  # Marker last.
    destination.chmod(0o500)
    host.sync_directory(destination)
    host.sync_directory(runtime.INSTALL)
    return verify(revision, wheel_digest, native_digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "verify"))
    parser.add_argument("--directory", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--wheel-manifest-sha256", required=True)
    parser.add_argument("--native-manifest-sha256", required=True)
    args = parser.parse_args()
    if (args.directory is not None) != (args.action == "install"):
        parser.error("only install requires --directory")
    try:
        values = (args.revision, args.wheel_manifest_sha256, args.native_manifest_sha256)
        digest = install(args.directory, *values) if args.action == "install" else verify(*values)
        print(f"Verified inactive native installation; ELF SHA-256 {digest}; activation disabled.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
