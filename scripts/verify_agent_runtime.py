"""Retain/check an inactive installation inventory without executing its runtime.

A separately reviewed SHA-256 selects the baseline. Capturing today's installed
bytes is not build provenance, immutability, a live-host lease or authority to
start an agent. Requires an exclusive trusted root operator throughout the scan.
"""

import argparse
import hashlib
import os
import re
import stat
from collections import deque
from pathlib import Path, PurePosixPath

from scripts import install_agent_native as native

ERROR = "Agent installed runtime integrity unconfirmed"
MAX_ENTRIES = 20_000
MAX_FILE = 32_000_000
MAX_TOTAL = 256_000_000
MAX_RECORD = 8_000_000
ROOTS = {"python", "venv", "agent-install.json", "native"}
HOST_METADATA = {"agent-host.json": "file", ".host-units": "directory"}


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def links_contained(entries):
    """Resolve recorded links against recorded names, never through host paths."""
    for name, entry in entries.items():
        if entry["kind"] != "link":
            continue
        pending, resolved, followed = deque(PurePosixPath(name).parts), [], 0
        while pending:
            part = pending.popleft()
            if part == ".":
                continue
            if part == "..":
                require(resolved)
                resolved.pop()
                continue
            resolved.append(part)
            current = entries.get("/".join(resolved))
            require(current is not None)
            if current["kind"] == "link":
                followed += 1
                require(followed <= 40)
                target = PurePosixPath(current["target"])
                resolved.pop()
                if target.is_absolute():
                    require(target.is_relative_to(native.runtime.INSTALL))
                    target = target.relative_to(native.runtime.INSTALL)
                    resolved = []
                pending.extendleft(reversed(target.parts))
            elif pending:
                require(current["kind"] == "directory")


def inventory():
    """Descriptor-relative no-follow traversal with bounded, stable file reads."""
    entries, total = {}, 0
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    root = os.open(native.runtime.INSTALL, flags)
    try:
        device = os.fstat(root).st_dev

        def protection(info):
            require(info.st_dev == device and info.st_uid == info.st_gid == 0)
            if not stat.S_ISLNK(info.st_mode):
                require(not info.st_mode & 0o7022)

        def walk(directory, prefix, depth):
            nonlocal total
            require(depth <= 32)
            before = os.fstat(directory)
            protection(before)
            names = sorted(os.listdir(directory))
            require(len(entries) + len(names) <= MAX_ENTRIES)
            if not prefix:
                require(ROOTS <= set(names) <= ROOTS | HOST_METADATA.keys())
            for name in names:
                require(name not in (".", "..") and "/" not in name
                        and len(name.encode()) <= 255)
                relative = prefix + name
                require(len(relative.encode()) <= 4096 and len(entries) < MAX_ENTRIES)
                info = os.stat(name, dir_fd=directory, follow_symlinks=False)
                protection(info)
                mode = stat.S_IMODE(info.st_mode)
                if not prefix and name in HOST_METADATA:
                    # Separate host preparation creates these siblings. They
                    # are outside this runtime-only record, never loaded here.
                    require(stat.S_ISDIR(info.st_mode) if HOST_METADATA[name] == "directory"
                            else stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
                    continue
                if stat.S_ISLNK(info.st_mode):
                    target = os.readlink(name, dir_fd=directory)
                    require(0 < len(target.encode()) <= 4096)
                    entries[relative] = {"kind": "link", "target": target}
                elif stat.S_ISDIR(info.st_mode):
                    child = os.open(name, flags, dir_fd=directory)
                    try:
                        require(identity(os.fstat(child)) == identity(info))
                        entries[relative] = {"kind": "directory", "mode": mode}
                        walk(child, relative + "/", depth + 1)
                    finally:
                        os.close(child)
                else:
                    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1
                            and 0 <= info.st_size <= MAX_FILE)
                    total += info.st_size
                    require(total <= MAX_TOTAL)
                    descriptor = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                                         dir_fd=directory)
                    with os.fdopen(descriptor, "rb") as stream:
                        require(identity(os.fstat(stream.fileno())) == identity(info))
                        digest, size = hashlib.sha256(), 0
                        while chunk := stream.read(1_048_576):
                            size += len(chunk)
                            require(size <= info.st_size)
                            digest.update(chunk)
                        require(size == info.st_size
                                and identity(os.fstat(stream.fileno())) == identity(info))
                    entries[relative] = {"kind": "file", "mode": mode, "size": size,
                                         "sha256": digest.hexdigest()}
                require(identity(os.stat(name, dir_fd=directory, follow_symlinks=False))
                        == identity(info))
            require(identity(os.fstat(directory)) == identity(before))

        walk(root, "", 0)
        require(identity(os.stat(native.runtime.INSTALL, follow_symlinks=False))
                == identity(os.fstat(root)))
    finally:
        os.close(root)
    require(set(name.split("/")[0] for name in entries)
            == ROOTS)
    links_contained(entries)
    return entries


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
