"""Install fixed reviewed entry scripts on an inactive runtime; never start them."""

import argparse

from scripts import install_agent_native as native

ERROR = "Inactive launcher installation unconfirmed; retain partial output for review"
NAMES = ("approved-coordinator", "approved-credential-source")


def require(value):
    if not value:
        raise ValueError(ERROR)


def expected(revision):
    files = native.native.release.review.committed_files(revision)
    result = {}
    for name in NAMES:
        raw = files["deploy/agent-controller/launchers/" + name]
        module = "agent_single_call_installed" if name == NAMES[0] else "agent_installed_operator"
        require(
            raw
            == (
                '#!/bin/sh\n[ "$#" -eq 0 ] || exit 125\n'
                "exec /usr/bin/env -i LANG=C.UTF-8 /opt/cashlessiq-agent/venv/bin/python "
                "-I -B -m ciq_api." + module + "\n"
            ).encode()
        )
        result[name] = raw
    return result


def verify(revision, wheel_digest, native_digest):
    native.verify(revision, wheel_digest, native_digest)
    for name, raw in expected(revision).items():
        path = native.runtime.INSTALL / name
        native.protected(path, 0o555)
        require(native.native.release.dependencies.read_regular(path, 4096) == raw)


def install(revision, wheel_digest, native_digest):
    native.verify(revision, wheel_digest, native_digest)
    native.inactive()
    files = expected(revision)
    # Preflight all destinations; an existing/partial install is never repaired.
    for name in NAMES:
        native.host.absent(native.runtime.INSTALL / name)
    for name, raw in files.items():
        native.write(native.runtime.INSTALL / name, raw, 0o555)
    native.inactive()
    native.host.sync_directory(native.runtime.INSTALL)
    verify(revision, wheel_digest, native_digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "verify"))
    parser.add_argument("--revision", required=True)
    parser.add_argument("--wheel-manifest-sha256", required=True)
    parser.add_argument("--native-manifest-sha256", required=True)
    args = parser.parse_args()
    try:
        (install if args.action == "install" else verify)(
            args.revision, args.wheel_manifest_sha256, args.native_manifest_sha256
        )
        print("Verified fixed launchers; activation disabled.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
