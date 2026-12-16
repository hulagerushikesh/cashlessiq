"""Offline package trust parsing, no-network build guard and inventory refusal."""

import subprocess
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path

import pytest

from scripts import package_agent_postgres as package


def test_deb822_preserves_dependency_continuations_and_empty_release_hash_field():
    raw = (b'Package: example\nDepends: libc6,\n dpkg\nSHA256:\n'
           b' abc 12 main/binary-amd64/Packages\n\n')
    assert list(package.paragraphs(raw)) == [{
        'Package': 'example', 'Depends': 'libc6,\n dpkg',
        'SHA256': '\n abc 12 main/binary-amd64/Packages'}]
    with pytest.raises(ValueError):
        list(package.paragraphs(b'Package: one\nPackage: two\n'))


def test_builder_denies_owner_machine_before_any_network_or_directory(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError('network or package command reached')

    monkeypatch.setattr(package, 'run', forbidden)
    monkeypatch.setattr(package.os, 'geteuid', lambda: 1000)
    with pytest.raises(ValueError):
        package.build(tmp_path/'bundle', 'a'*40, 'debian@sha256:'+'b'*64)
    assert not (tmp_path/'bundle').exists()


def test_inventory_refuses_symlinks_and_counts_package_bytes(tmp_path, monkeypatch):
    directory = tmp_path/'packages'
    directory.mkdir()
    (directory/'sample.deb').write_bytes(b'deb')
    assert package.inventory(tmp_path)['packages/sample.deb'] == {
        'sha256': package.digest(b'deb'), 'size': 3}
    monkeypatch.setattr(package, 'MAX_TOTAL', 2)
    with pytest.raises(ValueError):
        package.inventory(tmp_path)
    monkeypatch.setattr(package, 'MAX_TOTAL', 100)
    (directory/'alias.deb').symlink_to(directory/'sample.deb')
    with pytest.raises(ValueError):
        package.inventory(tmp_path)


@pytest.mark.parametrize('fault', [
    'wrong-key', 'changed-index', 'wrong-suite', 'signature', 'expired', 'future',
])
def test_signed_index_refuses_changed_metadata_or_wrong_pgdg_identity(tmp_path, monkeypatch, fault):
    content = b'Package: sample\nVersion: 1\n'
    (tmp_path/'pgdg.Packages').write_bytes(content)

    def fake_gpgv(*args, **kwargs):
        if fault == 'signature':
            raise subprocess.CalledProcessError(1, args)
        suite = 'trixie-pgdg' if fault == 'wrong-suite' else 'bookworm-pgdg'
        recorded = b'altered' if fault == 'changed-index' else content
        now = datetime.now(UTC)
        date = now+timedelta(days=1) if fault == 'future' else now-timedelta(hours=1)
        expiry = f'Valid-Until: {format_datetime(now-timedelta(seconds=1))}\n' \
            if fault == 'expired' else ''
        Path(args[args.index('--output')+1]).write_text(
            f'Codename: {suite}\nDate: {format_datetime(date)}\n{expiry}'
            f'SHA256:\n {package.digest(recorded)} '
            f'{len(recorded)} main/binary-amd64/Packages\n')
        key = 'A'*40 if fault == 'wrong-key' else package.PG_KEY
        return subprocess.CompletedProcess(args, 0, f'[GNUPG:] VALIDSIG {key}\n'.encode())

    monkeypatch.setattr(package, 'run', fake_gpgv)
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        package.signed_index(tmp_path, package.SOURCES[-1], tmp_path/'pgdg.gpg')
