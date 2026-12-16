"""Shared nonexecuting runtime inventory; caller owns the admitted root handle.

Content/mode/link review only. No consent, immutability, host admission or provenance.
The caller must exclude other writers and externally bound filesystem calls.
"""

import hashlib
import os
import stat
from collections import deque
from pathlib import PurePosixPath

ERROR = "Agent installed runtime integrity unconfirmed"
MAX_ENTRIES = 20_000
MAX_FILE = 32_000_000
MAX_TOTAL = 256_000_000
MAX_RECORD = 8_000_000
ROOTS = {"python", "venv", "agent-install.json", "native",
         "approved-coordinator", "approved-credential-source"}
HOST_METADATA = {"agent-host.json": "file", ".host-units": "directory"}


def require(value):
    if not value:
        raise ValueError(ERROR)


def identity(info):
    return (info.st_dev, info.st_ino, info.st_mode, info.st_uid, info.st_gid,
            info.st_nlink, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def links_contained(entries, install):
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
                    require(target.is_relative_to(install))
                    target = target.relative_to(install)
                    resolved = []
                pending.extendleft(reversed(target.parts))
            elif pending:
                require(current["kind"] == "directory")


def inventory(root, install, *, max_entries=MAX_ENTRIES, max_file=MAX_FILE,
              max_total=MAX_TOTAL):
    """Descriptor-relative no-follow traversal with bounded, stable file reads."""
    entries, total = {}, 0
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC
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
        require(len(entries) + len(names) <= max_entries)
        if not prefix:
            require(ROOTS <= set(names) <= ROOTS | HOST_METADATA.keys())
        for name in names:
            require(name not in (".", "..") and "/" not in name
                    and len(name.encode()) <= 255)
            relative = prefix + name
            require(len(relative.encode()) <= 4096 and len(entries) < max_entries)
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
                        and 0 <= info.st_size <= max_file)
                total += info.st_size
                require(total <= max_total)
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
    require(identity(os.stat(install, follow_symlinks=False))
            == identity(os.fstat(root)))
    require(set(name.split("/")[0] for name in entries)
            == ROOTS)
    links_contained(entries, install)
    return entries

