"""The joined privileged fixture must refuse before host/network mutation."""

import pytest

from scripts import test_agent_native_journey as fixture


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
