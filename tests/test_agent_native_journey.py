"""The joined privileged fixture must refuse before host/network mutation."""

import pytest

from scripts import test_agent_native_journey as fixture
from scripts import test_agent_protected_native as protected


def test_explicit_ci_guard_precedes_artifact_and_provider_namespace(monkeypatch):
    def deny():
        raise SystemExit("disposable CI required")
    monkeypatch.setattr(fixture, "guard", deny)
    monkeypatch.setattr(fixture, "reviewed_binary", lambda: pytest.fail("artifact inspected"))
    monkeypatch.setattr(fixture, "prepare_network", lambda: pytest.fail("network mutated"))
    monkeypatch.setattr(fixture, "docker", lambda *a, **k: pytest.fail("Docker accessed"))
    with pytest.raises(SystemExit, match="disposable CI"):
        fixture.main()


@pytest.mark.parametrize("invalid", ["opt-in", "database", "artifact", "occupied"])
def test_missing_independent_prerequisite_precedes_any_allocation(monkeypatch, tmp_path, invalid):
    monkeypatch.setattr(fixture, "guard", lambda: None)
    monkeypatch.setenv("CIQ_AGENT_NATIVE_JOURNEY_TEST", "1" if invalid != "opt-in" else "0")
    monkeypatch.setenv("TEST_DATABASE_URL", fixture.EXPECTED if invalid != "database" else "bad")
    runtime = tmp_path / "runtime"
    if invalid == "occupied":
        runtime.mkdir()
    monkeypatch.setattr(fixture, "RUNTIME", runtime)
    monkeypatch.setattr(fixture, "PRIVATE", ())
    def missing():
        assert invalid == "artifact"
        raise ValueError("missing independent artifact identity")
    monkeypatch.setattr(fixture, "reviewed_binary", missing)
    monkeypatch.setattr(fixture, "prepare_network", lambda: pytest.fail("network mutated"))
    monkeypatch.setattr(fixture, "docker", lambda *a, **k: pytest.fail("Docker accessed"))
    with pytest.raises((SystemExit, ValueError)):
        fixture.main()


def test_protected_journey_cannot_bypass_original_native_admission(monkeypatch):
    def deny():
        raise SystemExit("original admission denied")
    monkeypatch.setattr(fixture, "admission", deny)
    monkeypatch.setattr(fixture, "main", lambda **kw: pytest.fail("fixture started"))
    monkeypatch.setenv("CIQ_PROTECTED_NATIVE_TEST", "1")
    with pytest.raises(SystemExit, match="original admission denied"):
        protected.main()


@pytest.mark.parametrize("selected", [None, "0", "true"])
def test_protected_journey_requires_its_own_explicit_opt_in(monkeypatch, selected):
    monkeypatch.setattr(fixture, "admission", lambda: None)
    monkeypatch.setattr(fixture, "main", lambda **kw: pytest.fail("fixture started"))
    if selected is None:
        monkeypatch.delenv("CIQ_PROTECTED_NATIVE_TEST", raising=False)
    else:
        monkeypatch.setenv("CIQ_PROTECTED_NATIVE_TEST", selected)
    with pytest.raises(SystemExit, match="explicit disposable CI"):
        protected.main()
