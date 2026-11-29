"""Independent receipt authority and inert native artifact boundaries."""

import os
import struct

import pytest

from scripts import package_agent_native as native


def elf():
    data = bytearray(80)
    data[:7] = b"\x7fELF\x02\x01\x01"
    struct.pack_into("<HH", data, 16, 3, 62)
    return bytes(data)


@pytest.fixture
def source(monkeypatch):
    revision, code = "a" * 40, b"/* independently selected committed public source */\n"

    def committed(selected):
        assert selected == revision
        return {native.SOURCE: code}

    monkeypatch.setattr(native.release.review, "committed_files", committed)
    monkeypatch.setattr(native.release.review.subprocess, "run",
                        lambda *_a, **_k: pytest.fail("Artifact executed or compiled"))
    return revision, code


@pytest.fixture
def bundle(source, tmp_path):
    binary = tmp_path / "compiled"
    binary.write_bytes(elf())
    directory = tmp_path / "bundle"
    digest = native.create(directory, source[0], binary)
    return directory, digest


def test_public_bundle_roundtrip_uses_selected_source_and_never_executes(source, bundle):
    directory, digest = bundle
    assert native.verify(directory, source[0], digest) == native.release.review.sha256(elf())
    assert (directory / native.SOURCE_FILE).read_bytes() == source[1]
    assert set(p.name for p in directory.iterdir()) == {
        native.SOURCE_FILE, native.BINARY, native.MANIFEST}
    assert all(p.stat().st_mode & 0o7777 == 0o644 for p in directory.iterdir())


@pytest.mark.parametrize("fault", ["binary", "source", "revision", "target", "flags", "extra"])
def test_incoming_self_consistent_replacement_cannot_override_independent_digest(
    source, bundle, fault,
):
    import json

    directory, digest = bundle
    receipt = json.loads((directory / native.MANIFEST).read_bytes())
    if fault in ("binary", "source"):
        name = native.BINARY if fault == "binary" else native.SOURCE_FILE
        payload = (directory / name).read_bytes() + b"replacement"
        (directory / name).write_bytes(payload)
        receipt["files"][name] = {"size": len(payload),
                                  "sha256": native.release.review.sha256(payload)}
    elif fault == "extra":
        (directory / "owner-password.txt").write_bytes(b"excluded private input")
    elif fault == "flags":
        receipt["recipe"]["flags"] = []
    else:
        receipt[fault] = "replacement"
    (directory / native.MANIFEST).write_bytes(native.release.canonical(receipt))
    with pytest.raises(ValueError):
        native.verify(directory, source[0], digest)


@pytest.mark.parametrize("fault", ["manifest", "symlink", "hardlink", "fifo", "oversize"])
def test_missing_special_or_oversized_files_are_never_followed_or_loaded(
    source, bundle, tmp_path, fault,
):
    directory, digest = bundle
    path = directory / (native.MANIFEST if fault == "manifest" else native.BINARY)
    if fault == "manifest":
        path.unlink()
    elif fault == "hardlink":
        os.link(path, tmp_path / "other")
    elif fault == "oversize":
        path.write_bytes(b"x" * (native.MAX_BINARY + 1))
    else:
        path.unlink()
        if fault == "symlink":
            path.symlink_to(tmp_path / "compiled")
        else:
            os.mkfifo(path)
    with pytest.raises((ValueError, OSError)):
        native.verify(directory, source[0], digest)


@pytest.mark.parametrize("fault", ["directory", "symlink", "dangling"])
def test_existing_destination_and_partial_bundle_are_never_adopted(source, tmp_path, fault):
    directory, owner, binary = tmp_path / "bundle", tmp_path / "owner", tmp_path / "compiled"
    binary.write_bytes(elf())
    if fault == "directory":
        directory.mkdir()
    else:
        if fault == "symlink":
            owner.mkdir()
            (owner / "private").write_bytes(b"owner")
        directory.symlink_to(owner)
    with pytest.raises(FileExistsError):
        native.create(directory, source[0], binary)
    if fault == "symlink":
        assert (owner / "private").read_bytes() == b"owner"


@pytest.mark.parametrize("fault", ["short", "class", "endian", "type", "arch"])
def test_wrong_target_binary_denied_before_release_creation(source, tmp_path, fault):
    data = bytearray(elf())
    if fault == "short":
        data = data[:63]
    elif fault in ("class", "endian"):
        data[4 if fault == "class" else 5] = 0
    else:
        struct.pack_into("<H", data, 16 if fault == "type" else 18, 2 if fault == "type" else 183)
    binary, directory = tmp_path / "compiled", tmp_path / "bundle"
    binary.write_bytes(data)
    with pytest.raises(ValueError):
        native.create(directory, source[0], binary)
    assert not directory.exists()


@pytest.mark.parametrize("digest", [None, "", "a" * 63, "A" * 64, "../owner"])
def test_explicit_canonical_manifest_digest_is_required_before_artifact_reads(
    source, monkeypatch, tmp_path, digest,
):
    monkeypatch.setattr(native.release.review, "committed_files",
                        lambda *_: pytest.fail("Inputs inspected"))
    with pytest.raises(ValueError):
        native.verify(tmp_path, source[0], digest)
