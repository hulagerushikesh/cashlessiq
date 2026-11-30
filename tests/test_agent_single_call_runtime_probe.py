"""The mount acceptance helper must refuse ordinary operator machines first."""

from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace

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


@pytest.mark.parametrize("busy", [False, True])
def test_inner_cleanup_never_traverses_the_live_public_tool_alias(monkeypatch, tmp_path, busy):
    base, view = tmp_path / "outer-owned", tmp_path / "private-opt"
    base.mkdir(mode=0o700)
    view.mkdir()
    class OuterOwned:
        def is_dir(self):
            return base.is_dir()
        def is_symlink(self):
            return base.is_symlink()
        def iterdir(self):
            return base.iterdir()
        def stat(self):
            return SimpleNamespace(st_uid=0, st_mode=base.stat().st_mode)
        def chmod(self, mode):
            base.chmod(mode)
        def __truediv__(self, name):
            return base / name
    def mount(*args):
        if args[0] == "--bind":
            tool = args[-1] / "public-tool"
            tool.mkdir()
            (tool / "must-survive").write_text("DUMMY public shared tool")
    calls = []
    def unmount(path):
        calls.append(path)
        if busy:
            raise OSError("busy shadow mount")
    monkeypatch.setattr(probe, "mount", mount)
    monkeypatch.setattr(probe, "unmount", unmount)
    monkeypatch.setattr(probe, "Path", lambda value: view if value == "/opt" else Path(value))
    def retire():
        with ExitStack() as cleanup:
            probe.protect_fixture_opt(cleanup, OuterOwned())
    if busy:
        with pytest.raises(OSError, match="busy shadow"):
            retire()
    else:
        retire()
    assert calls == ["/opt"]  # Original tool bind lives until namespace exit.
    assert (base / "original/public-tool/must-survive").read_text() == "DUMMY public shared tool"
    assert (view / "public-tool").is_symlink()
