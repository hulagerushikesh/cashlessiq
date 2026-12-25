import importlib.util
import subprocess
import sys

import pytest

from ciq_api import agent_runtime_precompile as precompiler


def tree(root):
    package = root / "ciq_api"
    package.mkdir(parents=True)
    (package / "one.py").write_text(
        "NAMES = {'a', 'b', 'c'}\ndef f(x):\n    return x in {'d', 'e'}\n")
    for skipped in ("tests", "pip"):
        (root / skipped).mkdir()
        (root / skipped / "never.py").write_text("X = 1\n")
    (root / "linked.py").symlink_to(package / "one.py")
    return package / "one.py"


def test_compiled_code_is_source_checked_and_skips_unused_trees(tmp_path):
    source = tree(tmp_path)
    count, total = precompiler.precompile([tmp_path])
    compiled = list(tmp_path.rglob("*.pyc"))
    assert count == 1 and [importlib.util.cache_from_source(source)] == [str(compiled[0])]
    raw = compiled[0].read_bytes()
    assert total == len(raw) and raw[4:8] == b"\x03\0\0\0"  # Hash-based, checked on import.
    assert raw[8:16] == importlib.util.source_hash(source.read_bytes())


def test_result_does_not_depend_on_hash_order_or_file_times(tmp_path):
    results = set()
    for seed in ("1", "2", "3"):
        root = tmp_path / "same"
        source = tree(root)
        subprocess.run(
            [sys.executable, "-c", "import sys; from pathlib import Path; "
             "from ciq_api.agent_runtime_precompile import precompile; "
             "precompile([Path(sys.argv[1])])", str(root)],
            check=True, env={"PYTHONHASHSEED": seed, "PYTHONPATH": ":".join(sys.path)})
        with open(importlib.util.cache_from_source(source), "rb") as stream:
            results.add(stream.read())
        root.rename(tmp_path / seed)
    assert len(results) == 1


def test_limits_and_broken_agent_source_fail_closed(tmp_path, monkeypatch):
    source = tree(tmp_path)
    monkeypatch.setattr(precompiler, "MAX_TOTAL", 10)
    with pytest.raises(ValueError, match=precompiler.ERROR):
        precompiler.precompile([tmp_path])
    monkeypatch.undo()
    source.write_text("def broken(:\n")
    with pytest.raises(ValueError, match=precompiler.ERROR):
        precompiler.precompile([tmp_path])


def test_command_refuses_outside_the_isolated_installation():
    with pytest.raises(ValueError, match=precompiler.ERROR):
        precompiler.main()
