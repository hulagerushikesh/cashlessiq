"""The live failure session: always retire, never write outside, keep every probe line."""

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import agent_gcp_failure_session as session

ROLES = ("writer", "recovery", "host")
RETAINED = {"name": "history/store/pin.json", "generation": "7"}


def controller(tmp_path, *, codes=(0, 0), arm_fails=None, answers=()):
    events, answers = [], iter(answers)
    state = {"pair": ()}
    (tmp_path / "interrupted-input.json").write_text(json.dumps(
        {"selection": {"key": RETAINED["name"], "store": "store"}}))

    def check(ok, label):
        if not ok:
            raise RuntimeError(label)

    def history_step(label, action, query):
        events.append(label)
        if label == arm_fails:
            raise RuntimeError("history " + label + " refused")

    def remote(vm, label, command, *, data=None, timeout=25, expect=True):
        events.append(label)
        if label == "open":
            return 0
        private = json.loads(data)
        assert command.endswith(label) and not expect
        assert not any(value in command for value in (*private["passwords"].values(),
                                                      private["token"]))
        assert (private["token"] == "delegated") is (label == "probe-refusals")
        return codes[session.PHASES.index(label.removeprefix("probe-"))]

    def gcp_request(host, path, token, body=None):
        if body is not None:
            events.append("mint")
            expiry = datetime.now(UTC) + timedelta(seconds=119)
            return 200, {"accessToken": "t", "expireTime": expiry.strftime("%Y-%m-%dT%H:%M:%SZ")}
        if path != "older":
            state["pair"] = next(answers, (200, 403))
        status = state["pair"][path == "older"]
        return status, RETAINED if status == 200 else {}

    return SimpleNamespace(
        APP="app", HISTORY="history", BASE=tmp_path, events=events, check=check,
        say=lambda line: None, history_step=history_step, remote=remote,
        gcp_request=gcp_request, ORIG={"service_account": "witness"},
        PROFILE={"identity": {"installation": {"store_id": "store"}},
                 "retired_witness": RETAINED, "older_retired_witnesses": [{"name": "older"}]},
        save=lambda name, value: (tmp_path / name).write_text(json.dumps(value)),
        selected=lambda: None, head_path=lambda key: key, mint_delegator=lambda: "delegated",
        read_head=lambda selection: (RETAINED, SimpleNamespace(status="denied")),
        stage_scope=lambda selection: events.append("scope"),
        fire=lambda enabled: events.append(f"fire-{enabled}"),
        retained_histories=lambda: ["all"],
        history_sql=SimpleNamespace(
            ROLES=ROLES, retire_sql=lambda previous: "retire",
            arm_refusal_probe_sql=lambda *args, **kwargs: "arm"))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(session, "sleep", lambda seconds: None)


ORDER = ["mint", "open", "fire-True", "arm-refusals", "probe-refusals", "retire-refusals",
         "arm-expiries", "probe-expiries", "retire-expiries", "fire-False"]


@pytest.mark.parametrize("codes", [(0, 0), (1, 0), (0, 1), (1, 1)])
def test_both_phases_run_and_every_window_is_retired(tmp_path, codes):
    ctl = controller(tmp_path, codes=codes)
    if any(codes):
        with pytest.raises(RuntimeError, match="reported a finding"):
            session.journey(ctl)
    else:
        session.journey(ctl)
    assert ctl.events == ["scope", *ORDER]
    assert json.loads((tmp_path / "failure-probe-result.json").read_text()) == dict(
        zip(session.PHASES, codes, strict=True))


def test_refused_arming_still_retires_and_stops_the_session(tmp_path):
    ctl = controller(tmp_path, arm_fails="arm-refusals")
    with pytest.raises(RuntimeError, match="arm-refusals refused"):
        session.journey(ctl)
    assert ctl.events[-2:] == ["arm-refusals", "retire-refusals"]


def test_a_failed_retirement_stops_before_the_next_window(tmp_path):
    ctl = controller(tmp_path, arm_fails="retire-refusals")
    with pytest.raises(RuntimeError, match="retire-refusals refused"):
        session.journey(ctl)
    assert "arm-expiries" not in ctl.events


def test_changed_outside_record_stops_before_any_change(tmp_path):
    ctl = controller(tmp_path)
    ctl.read_head = lambda selection: (RETAINED | {"generation": "8"},
                                       SimpleNamespace(status="denied"))
    with pytest.raises(RuntimeError, match="outside record changed"):
        session.journey(ctl)
    assert ctl.events == []


def test_scope_needs_three_agreeing_answers_in_a_row(tmp_path):
    mixed = [(403, 403), (200, 403), (200, 403), (200, 200), (200, 403), (200, 403)]
    asked = []
    ctl = controller(tmp_path, answers=mixed)
    request = ctl.gcp_request
    ctl.gcp_request = lambda host, path, *a: (asked.append(path), request(host, path, *a))[1]
    session.scoped_ready(ctl)
    assert asked.count("older") == len(mixed) + 1


@pytest.mark.parametrize("answer", [(404, 403), (200, 404), (401, 401)])
def test_unexpected_scope_answer_is_refused(tmp_path, answer):
    with pytest.raises(RuntimeError, match="unexpected scope response"):
        session.scoped_ready(controller(tmp_path, answers=[answer]))


def test_scope_that_never_settles_stops(tmp_path, monkeypatch):
    clock = iter(range(0, 10_000, 5))
    monkeypatch.setattr(session, "monotonic", lambda: next(clock))
    ctl = controller(tmp_path, answers=[(200, 200)] * 1000)
    with pytest.raises(RuntimeError, match="did not propagate"):
        session.scoped_ready(ctl)


def test_receipt_keeps_the_probe_lines_and_nothing_else():
    kept = ["PASS: valid logins on each other's channel: logins 1 accepted, 0 refused,"
            " token requests 0, Google [], 12 ms",
            "FAIL: token (unexpected activity ([True, True, True], 1, [401]))",
            "FAIL: record (OperationalError)"]
    raw = "\n".join([*kept, "Traceback", "PASS: a{b}", "PASS: a=b", "note PASS: x"])
    assert session.markers(raw.encode()) == kept
    assert session.markers(None) == []


def test_windows_stay_inside_what_the_database_admits():
    source = (Path(__file__).resolve().parents[1]
              / "scripts/agent_gcp_full_history.py").read_text()
    skewed = dict((role, (int(low), int(high))) for role, low, high in re.findall(
        r'"(writer|recovery|host)": \((-?\d+), (-?\d+)\)', source))
    assert set(skewed) == set(ROLES)
    # Ten seconds may pass between choosing the expiry and the database checking it.
    for phase, limits in (("expiries", skewed), ("refusals", dict.fromkeys(ROLES, (45, 120)))):
        for role, value in session.expiries(phase, 0).items():
            low, high = limits[role]
            assert low <= value - 10 and value <= high
