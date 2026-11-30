"""The mount acceptance helper must refuse ordinary operator machines first."""

import pytest

from scripts import test_agent_single_call_runtime as probe


def test_host_guard_precedes_environment_paths_and_processes(monkeypatch):
    def denied():
        raise SystemExit("unsupported host")
    monkeypatch.setattr(probe, "guard", denied)
    monkeypatch.setattr(probe.os.environ, "get", lambda *a: pytest.fail("environment inspected"))
    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **kw: pytest.fail("process started"))
    with pytest.raises(SystemExit, match="unsupported host"):
        probe.main()


def test_explicit_opt_in_precedes_path_access(monkeypatch):
    monkeypatch.setattr(probe, "guard", lambda: None)
    monkeypatch.delenv("CIQ_SINGLE_CALL_RUNTIME_TEST", raising=False)
    monkeypatch.setattr(probe.Path, "exists", lambda *a: pytest.fail("path inspected"))
    with pytest.raises(SystemExit, match="requires explicit disposable CI"):
        probe.admission()


@pytest.mark.parametrize("kind", ["directory", "dangling"])
def test_existing_runtime_or_alias_refuses_before_processes(monkeypatch, tmp_path, kind):
    monkeypatch.setattr(probe, "guard", lambda: None)
    monkeypatch.setenv("CIQ_SINGLE_CALL_RUNTIME_TEST", "1")
    path = tmp_path / "runtime"
    if kind == "directory":
        path.mkdir()
    else:
        path.symlink_to(tmp_path / "missing")
    monkeypatch.setattr(probe, "INSTALL", path)
    monkeypatch.setattr(probe, "LEASE", tmp_path / "lease")
    monkeypatch.setattr(probe.subprocess, "run", lambda *a, **kw: pytest.fail("process started"))
    with pytest.raises(SystemExit, match="refuses occupied paths"):
        probe.main()
    assert path.is_dir() if kind == "directory" else path.is_symlink()


def test_failure_coordinates_keep_only_bounded_public_source_lines():
    namespace = {}
    try:
        try:
            exec(compile("raise ValueError('DUMMY PRIVATE INPUT')",
                         "/private/agent_runtime_inventory.py", "exec"), namespace)
        except ValueError:
            raise ValueError("redacted") from None
    except ValueError as error:
        assert probe.failure_coordinates(error) == ["agent_runtime_inventory.py:1"]
    try:
        exec(compile("raise ValueError('DUMMY PRIVATE INPUT')",
                     "/private/arbitrary.py", "exec"), namespace)
    except ValueError as error:
        assert probe.failure_coordinates(error) == []
