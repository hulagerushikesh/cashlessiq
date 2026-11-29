"""The kernel fixture must consume the reviewed artifact before host mutation."""

import pytest

from scripts import test_agent_single_call_launch as fixture


def test_operator_guard_precedes_artifact_inspection(monkeypatch):
    def deny():
        raise SystemExit("disposable CI required")
    monkeypatch.setattr(fixture, "guard", deny)
    monkeypatch.setattr(fixture, "reviewed_binary", lambda: pytest.fail("Artifact inspected"))
    with pytest.raises(SystemExit, match="disposable CI"):
        fixture.main()


def test_missing_build_receipt_precedes_network_and_cgroup_mutation(monkeypatch):
    monkeypatch.setattr(fixture, "guard", lambda: None)
    monkeypatch.delenv("CIQ_AGENT_NATIVE_MANIFEST_SHA256", raising=False)
    monkeypatch.delenv("CIQ_AGENT_NATIVE_REVISION", raising=False)
    monkeypatch.setattr(fixture, "prepare_network", lambda: pytest.fail("Network changed"))
    monkeypatch.setattr(fixture, "prepare_controllers", lambda: pytest.fail("Cgroup changed"))
    with pytest.raises(ValueError):
        fixture.main()


@pytest.mark.parametrize("dirty", [False, True])
def test_independent_build_outputs_and_exact_source_are_required(monkeypatch, tmp_path, dirty):
    native = fixture.native
    source = tmp_path / "launch.c"
    source.write_bytes(b"dirty" if dirty else b"selected source")
    monkeypatch.setattr(fixture, "SOURCE", source)
    monkeypatch.setenv("CIQ_AGENT_NATIVE_REVISION", "a" * 40)
    monkeypatch.setenv("CIQ_AGENT_NATIVE_MANIFEST_SHA256", "b" * 64)
    def files(directory, revision, digest):
        assert directory == fixture.ROOT / "output/agent-native"
        assert revision == "a" * 40 and digest == "b" * 64
        return {native.SOURCE_FILE: b"selected source", native.BINARY: b"reviewed ELF"}
    monkeypatch.setattr(native, "verified_files", files)
    if dirty:
        with pytest.raises(ValueError, match="source differs"):
            fixture.reviewed_binary()
    else:
        assert fixture.reviewed_binary() == b"reviewed ELF"
