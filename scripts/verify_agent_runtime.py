"""Retain/check an inactive installation inventory without executing its runtime.

A separately reviewed SHA-256 selects the baseline. Capturing today's installed
bytes is not build provenance, immutability, a live-host lease or authority to
start an agent. Requires an exclusive trusted root operator throughout the scan.
"""

import argparse
import hashlib
import os
import re
from pathlib import Path

from apps.api.src.ciq_api import agent_runtime_inventory as shared
from scripts import install_agent_native as native

ERROR = "Agent installed runtime integrity unconfirmed"
MAX_ENTRIES = 20_000
MAX_FILE = 32_000_000
MAX_TOTAL = 256_000_000
MAX_RECORD = 8_000_000
ROOTS = {"python", "venv", "agent-install.json", "native",
         "approved-coordinator", "approved-credential-source"}
HOST_METADATA = {"agent-host.json": "file", ".host-units": "directory"}


def require(value):
    shared.require(value)


def links_contained(entries):
    shared.links_contained(entries, native.runtime.INSTALL)


def inventory():
    """Retain legacy inventory format using the shared installed reader."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
    root = os.open(native.runtime.INSTALL, flags)
    try:
        return shared.inventory(root, native.runtime.INSTALL, max_entries=MAX_ENTRIES,
                                max_file=MAX_FILE, max_total=MAX_TOTAL)
    finally:
        os.close(root)


def record(revision, wheel_digest, native_digest):
    native.verify(revision, wheel_digest, native_digest)
    raw = native.native.release.canonical({
        "schema": "agent-installed-runtime-v1", "revision": revision,
        "wheel_manifest_sha256": wheel_digest, "native_manifest_sha256": native_digest,
        "activation": "disabled", "scope": sorted(ROOTS), "entries": inventory(),
    })
    require(len(raw) <= MAX_RECORD)
    return raw


def create(path, revision, wheel_digest, native_digest):
    native.anchor(revision, wheel_digest)  # Target guard precedes installed reads.
    # Resolve parent aliases too; the baseline cannot inventory itself.
    require(not path.parent.resolve(strict=True).is_relative_to(native.runtime.INSTALL))
    native.inactive()
    raw = record(revision, wheel_digest, native_digest)
    native.inactive()
    native.write(path, raw, 0o644)  # Fresh file only; no repair or replacement.
    native.host.sync_directory(path.parent)
    return hashlib.sha256(raw).hexdigest()


def verify(path, revision, wheel_digest, native_digest, record_digest):
    require(type(record_digest) is str and re.fullmatch(r"[a-f0-9]{64}", record_digest))
    raw = native.native.release.dependencies.read_regular(path, MAX_RECORD)
    require(hashlib.sha256(raw).hexdigest() == record_digest)
    # Incoming JSON selects no host paths, sizes, commands or expected values.
    require(raw == record(revision, wheel_digest, native_digest))
    return record_digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "verify"))
    parser.add_argument("path", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--wheel-manifest-sha256", required=True)
    parser.add_argument("--native-manifest-sha256", required=True)
    parser.add_argument("--record-sha256")
    args = parser.parse_args()
    if (args.record_sha256 is not None) != (args.action == "verify"):
        parser.error("only verify requires --record-sha256")
    try:
        values = (args.path, args.revision, args.wheel_manifest_sha256,
                  args.native_manifest_sha256)
        digest = (create(*values) if args.action == "create"
                  else verify(*values, args.record_sha256))
        print(f"Verified installed runtime inventory; record SHA-256 {digest}; "
              "activation disabled.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
