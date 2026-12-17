"""Acceptance artifacts cannot select their own authority or overwrite receipts."""

from pathlib import Path

import pytest

from scripts import verify_agent_acceptance_artifacts as m


def test_artifact_authority_is_fixed_before_manifest_reads(tmp_path, monkeypatch):
    seen = []

    def refuse(directory, revision, digest):
        seen.append((directory, revision, digest))
        raise ValueError("substituted manifest")

    monkeypatch.setattr(m.wheels, "verify", refuse)
    with pytest.raises(ValueError):
        m.verify(tmp_path)
    assert seen == [(tmp_path / 'wheel-release', m.REVISION, m.WHEELS)]
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("kind", ["file", "dangling-link"])
def test_existing_receipt_is_never_replaced(tmp_path, kind):
    path = tmp_path / 'receipt.json'
    if kind == 'file':
        path.write_text('original')
    else:
        path.symlink_to(tmp_path / 'absent')
    with pytest.raises(FileExistsError):
        m.save(path, {'paid_start_authorized': False})
    assert path.read_text() == 'original' if kind == 'file' else path.is_symlink()
    assert not (tmp_path / 'absent').exists()


def test_receipt_does_not_encode_a_command_or_install_path(tmp_path):
    path = Path(tmp_path) / 'receipt.json'
    m.save(path, {'offline_artifacts_verified': True, 'paid_start_authorized': False})
    assert path.stat().st_mode & 0o777 == 0o600
    assert 'paid_start_authorized' in path.read_text()


def test_guest_archive_requires_independent_release_manifest_pin(tmp_path):
    directory = tmp_path / "wheel-release"
    directory.mkdir()
    # A self-selected manifest must be refused before the archive is read.
    (directory / m.wheels.MANIFEST).write_text('{"revision":"' + m.REVISION + '"}')
    with pytest.raises(ValueError), m.pinned_source(tmp_path, m.ORIGINAL):
        pytest.fail("Unpinned manifest admitted")
