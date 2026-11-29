"""Retain/verify an inert native release against an independent build receipt.

The manifest digest must be selected from the reviewed build, never discovered
in the incoming directory. Source matching and an ELF header are not proof that
a binary implements that source. Compiler/linker provenance remains a separate
review obligation. Neither command compiles, loads, installs or executes bytes.
"""

import argparse
import re
import struct
from pathlib import Path

from scripts import package_agent_release as release

SOURCE = "deploy/agent-controller/native/single-call-launch.c"
SOURCE_FILE = "single-call-launch.c"
BINARY = "single-call-launch"
MANIFEST = "agent-native.json"
TARGET = "debian-12-glibc-2.36-linux-x86_64"
COMPILER = "/usr/bin/gcc-12"
FLAGS = ("-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", "-Wconversion",
         "-fstack-protector-strong", "-D_FORTIFY_SOURCE=2", "-fPIE", "-pie",
         "-Wl,-z,relro,-z,now")
MAX_BINARY = 1_000_000
ERROR = "Agent native release unconfirmed"


def require(value):
    if not value:
        raise ValueError(ERROR)


def elf(payload):
    # Compatibility screening only. Never invoke an incoming ELF or its loader.
    require(64 <= len(payload) <= MAX_BINARY and payload[:7] == b"\x7fELF\x02\x01\x01"
            and struct.unpack_from("<HH", payload, 16) == (3, 62))


def manifest(revision, source, binary):
    return release.canonical({
        "schema": "agent-native-release-v1", "revision": revision,
        "target": TARGET, "activation": "disabled",
        "recipe": {"compiler": COMPILER, "flags": list(FLAGS)},
        "files": {name: {"size": len(data), "sha256": release.review.sha256(data)}
                  for name, data in ((SOURCE_FILE, source), (BINARY, binary))},
    })


def verified_files(directory, revision, manifest_sha256):
    require(type(manifest_sha256) is str and re.fullmatch(r"[a-f0-9]{64}", manifest_sha256))
    source = release.review.committed_files(revision)[SOURCE]
    release.inventory(directory, {SOURCE_FILE, BINARY, MANIFEST})
    raw = release.dependencies.read_regular(directory / MANIFEST, release.MAX_METADATA)
    require(release.review.sha256(raw) == manifest_sha256)
    # Fixed names and limits; incoming metadata cannot select any path or size.
    require(release.dependencies.read_regular(directory / SOURCE_FILE, len(source)) == source)
    binary = release.dependencies.read_regular(directory / BINARY, MAX_BINARY)
    elf(binary)
    require(raw == manifest(revision, source, binary))
    return {SOURCE_FILE: source, BINARY: binary, MANIFEST: raw}


def verify(directory, revision, manifest_sha256):
    return release.review.sha256(verified_files(directory, revision, manifest_sha256)[BINARY])


def create(directory, revision, binary):
    source = release.review.committed_files(revision)[SOURCE]
    payload = release.dependencies.read_regular(binary, MAX_BINARY)
    elf(payload)
    raw = manifest(revision, source, payload)
    directory.mkdir()  # Never adopt or overwrite an earlier/partial release.
    # Export as inert regular files. Root execution belongs to the separately
    # reviewed installer, not an executable bit on a downloaded artifact.
    for name, data in ((SOURCE_FILE, source), (BINARY, payload), (MANIFEST, raw)):
        with (directory / name).open("xb") as stream:
            stream.write(data)
        (directory / name).chmod(0o644)
    digest = release.review.sha256(raw)
    verify(directory, revision, digest)
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("create", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--revision", required=True)
    parser.add_argument("--binary", type=Path)
    parser.add_argument("--manifest-sha256")
    args = parser.parse_args()
    if args.action == "create":
        if args.binary is None or args.manifest_sha256 is not None:
            parser.error("create requires --binary only")
    elif args.binary is not None or args.manifest_sha256 is None:
        parser.error("verify requires --manifest-sha256 only")
    try:
        if args.action == "create":
            digest = create(args.directory, args.revision, args.binary)
        else:
            digest = args.manifest_sha256
            verify(args.directory, args.revision, digest)
        print(f"Verified inert native release; manifest SHA-256 {digest}; activation disabled.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
