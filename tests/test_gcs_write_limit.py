"""The rehearsal must refuse what Google refuses, and must never do so silently less."""

from pathlib import Path

import pytest

from scripts.gcs_write_limit import BURSTS, ENVIRONMENT, SameNameWriteLimit, configured_limit

WORKFLOW = Path(__file__).resolve().parents[1] / (
    ".github/workflows/offline-agent-acceptance-install.yml"
)


class Clock:
    now = 100.0

    def __call__(self):
        return self.now


def writes(limit, clock, times, name="history/one.json"):
    answers = []
    for at in times:
        clock.now = 100.0 + at
        answers.append(limit.admit(name))
    return answers


def test_documented_limit_accepts_one_write_per_second():
    clock = Clock()
    limit = SameNameWriteLimit(1, clock=clock)
    assert writes(limit, clock, [0, 0.5, 1.0, 1.9, 2.0]) == [True, False, True, False, True]
    assert (limit.accepted, limit.refused) == (3, 2)


def test_quiet_time_never_buys_more_than_the_burst():
    clock = Clock()
    limit = SameNameWriteLimit(1, clock=clock)
    assert writes(limit, clock, [0, 60, 60.1]) == [True, True, False]


def test_two_writes_per_step_are_refused_early_in_an_attempt():
    # The 25 December design: two writes per history step, about four a second.
    clock = Clock()
    limit = SameNameWriteLimit(BURSTS["8"], clock=clock)
    answers = writes(limit, clock, [step * 0.27 for step in range(126)])
    assert all(answers[:10]) and answers.index(False) in {10, 11, 12}


def test_other_object_names_have_their_own_allowance():
    clock = Clock()
    limit = SameNameWriteLimit(1, clock=clock)
    assert limit.admit("history/one.json") and limit.admit("history/two.json")
    assert not limit.admit("history/one.json")


def test_rehearsals_are_strict_unless_another_allowance_is_named(monkeypatch):
    monkeypatch.delenv(ENVIRONMENT, raising=False)
    assert configured_limit().burst == 1
    monkeypatch.setenv(ENVIRONMENT, "unlimited")
    assert configured_limit().burst is None
    monkeypatch.setenv(ENVIRONMENT, "0")
    with pytest.raises(KeyError):
        configured_limit()


def test_every_rehearsal_command_receives_the_selected_allowance():
    text = WORKFLOW.read_text()
    block = text.split("      storage_write_burst:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "default: '1'" in block
    commands = text.count("/usr/bin/python3 -B -m scripts.test_agent_")
    assert commands == text.count('CIQ_GCS_WRITE_BURST="$CIQ_GCS_WRITE_BURST"') == 5
