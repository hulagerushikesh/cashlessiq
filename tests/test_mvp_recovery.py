"""Recovery refuses accidental service restarts and incomplete restores."""

import hashlib
import json
import shutil

import pytest

from scripts import check_mvp_recovery as recovery
from scripts.verify_mvp_backup import verify_package


def test_stage_failure_keeps_only_fixed_stage_and_preserves_innermost_failure(capsys):
    with (
        pytest.raises(recovery.RecoveryStageError) as caught,
        recovery.recovery_stage("encrypted-transfer"),
        recovery.recovery_stage("fresh-volume"),
    ):
        raise RuntimeError("PRIVATE command/password/database output")
    assert str(caught.value) == "MVP recovery failed at stage: fresh-volume"
    assert caught.value.__suppress_context__
    assert "PRIVATE" not in capsys.readouterr().out


@pytest.mark.parametrize("stage", ["PRIVATE", True, None, ["preview-restart"]])
def test_unknown_stage_is_refused_before_work_or_public_output(stage, capsys):
    reached = []
    with (
        pytest.raises(ValueError, match=r"^Unknown recovery stage$"),
        recovery.recovery_stage(stage),
    ):
        reached.append(True)
    assert reached == [] and capsys.readouterr().out == ""


def test_stage_cancellation_propagates_without_becoming_failure():
    with pytest.raises(KeyboardInterrupt), recovery.recovery_stage("preview-restart"):
        raise KeyboardInterrupt


def test_restart_is_disallowed_outside_disposable_preview_ci(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    with pytest.raises(ValueError, match="disposable GitHub CI"):
        recovery.require_restart_permission("preview")
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    with pytest.raises(ValueError, match="disposable GitHub CI"):
        recovery.require_restart_permission("product")
    monkeypatch.delenv("GITHUB_ACTIONS")
    with pytest.raises(ValueError, match="disposable GitHub CI"):
        recovery.fresh_volume_preview(None, {})


def test_fresh_volume_uses_separate_port_and_project():
    assert recovery.fresh_compose_prefix()[2:4] == ["-p", "cashlessiq-recovery-ci"]
    assert recovery.fresh_preview_env()["CIQ_PREVIEW_PORT"] == "3081"
    assert recovery.fresh_preview_env()["CIQ_WEB_ORIGIN"] == "http://127.0.0.1:3081"


def test_restore_rejects_missing_or_changed_table_rows():
    verified = {"review_audit": {"rows": 4, "sha256": "a" * 64}}
    recovery.verify_manifest(verified, verified)
    with pytest.raises(RuntimeError, match="do not match"):
        recovery.verify_manifest(verified, {})
    with pytest.raises(RuntimeError, match="do not match"):
        recovery.verify_manifest(verified, {"review_audit": {"rows": 3, "sha256": "a" * 64}})


def _sample_package(tmp_path):
    directory = tmp_path / "backup"
    directory.mkdir(mode=0o700, parents=True)
    dump = directory / "current.dump"
    contents = b"PGDMP" + b"synthetic fixture" * 20
    dump.write_bytes(contents)
    dump.chmod(0o600)
    manifest = {
        "schema": "0003_mvp",
        "tables": {
            f"table_{index}": {
                "columns": [["id", "integer", True]],
                "rows": index,
                "sha256": "a" * 64,
            }
            for index in range(10)
        },
        "dump": {
            "file": "current.dump",
            "bytes": len(contents),
            "sha256": hashlib.sha256(contents).hexdigest(),
        },
    }
    descriptor = directory / "verified.json"
    descriptor.write_text(json.dumps(manifest))
    descriptor.chmod(0o600)
    return directory, manifest


@pytest.mark.parametrize(
    "schema", ["0003_mvp", "0004_agent_ledger", "0005_agent_admission", "0006_synthetic_input"]
)
def test_copied_backup_verifies_without_database_or_docker(tmp_path, schema):
    source, manifest = _sample_package(tmp_path)
    manifest["schema"] = schema
    (source / "verified.json").write_text(json.dumps(manifest))
    copied = tmp_path / "copied"
    shutil.copytree(source, copied)
    copied.chmod(0o700)
    assert verify_package(copied) == manifest


def test_copied_backup_rejects_unknown_schema(tmp_path):
    source, manifest = _sample_package(tmp_path)
    manifest["schema"] = "0006_unknown"
    (source / "verified.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError):
        verify_package(source)


def test_disposable_transfer_supplies_verified_dump_for_volume_restore(tmp_path, monkeypatch):
    if shutil.which("gpg") is None or shutil.which("gpgconf") is None:
        pytest.skip("GPG is not installed")
    source, manifest = _sample_package(tmp_path)
    monkeypatch.setattr(recovery, "require_restart_permission", lambda stack: None)
    with recovery.recovered_transfer_dump(source, manifest["tables"]) as restored_dump:
        assert restored_dump.read_bytes() == (source / "current.dump").read_bytes()
        assert restored_dump.parent != source
        assert verify_package(restored_dump.parent) == manifest
    assert not restored_dump.exists()


def test_copied_backup_rejects_damage_and_missing_hash(tmp_path):
    source, _ = _sample_package(tmp_path)
    dump = source / "current.dump"
    changed = bytearray(dump.read_bytes())
    changed[-1] ^= 1
    dump.write_bytes(changed)
    with pytest.raises(ValueError, match="do not match"):
        verify_package(source)
    source, manifest = _sample_package(tmp_path / "second")
    del manifest["dump"]
    (source / "verified.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="complete"):
        verify_package(source)


def test_copied_backup_refuses_public_or_linked_files(tmp_path):
    source, _ = _sample_package(tmp_path)
    (source / "current.dump").chmod(0o644)
    with pytest.raises(ValueError, match="private"):
        verify_package(source)
    (source / "current.dump").chmod(0o600)
    (source / "verified.json").unlink()
    (source / "verified.json").symlink_to(source / "current.dump")
    with pytest.raises(ValueError, match="private regular"):
        verify_package(source)
