"""Fixed launchers use reviewed bytes; installation never starts a process."""

from pathlib import Path
from unittest.mock import Mock

import pytest

from scripts import install_agent_launcher as m

VALUES = ("a" * 40, "b" * 64, "c" * 64)


@pytest.fixture
def fixture(tmp_path, monkeypatch):
    monkeypatch.setattr(m.native.runtime, "INSTALL", tmp_path)
    monkeypatch.setattr(m.native, "verify", Mock())
    monkeypatch.setattr(m.native, "inactive", Mock())
    monkeypatch.setattr(m.native, "protected", Mock())
    monkeypatch.setattr(m.native.host, "sync_directory", Mock())
    files = {
        name: (Path("deploy/agent-controller/launchers") / name).read_bytes() for name in m.NAMES
    }
    monkeypatch.setattr(
        m.native.native.release.review,
        "committed_files",
        lambda revision: {
            "deploy/agent-controller/launchers/" + name: raw for name, raw in files.items()
        },
    )
    return tmp_path, files


def test_installs_exact_fixed_bytes_without_activation_and_refuses_repeat(fixture):
    root, files = fixture
    m.install(*VALUES)
    for name, raw in files.items():
        assert (root / name).read_bytes() == raw
        assert (root / name).stat().st_mode & 0o777 == 0o555
    with pytest.raises(ValueError):
        m.install(*VALUES)


def test_unsupported_host_refused_before_review_read_or_mutation(fixture, monkeypatch):
    root, _ = fixture
    monkeypatch.setattr(m.native, "verify", Mock(side_effect=ValueError("host refused")))
    review = Mock(side_effect=AssertionError("review read before host guard"))
    monkeypatch.setattr(m.native.native.release.review, "committed_files", review)
    with pytest.raises(ValueError):
        m.install(*VALUES)
    assert list(root.iterdir()) == [] and not review.called


def test_arbitrary_module_in_committed_launcher_is_refused(fixture, monkeypatch):
    root, files = fixture
    files[m.NAMES[0]] += b"python attacker.py\n"
    with pytest.raises(ValueError):
        m.install(*VALUES)
    assert list(root.iterdir()) == []
