"""Actual SQLite history copies with dummy pins; no paths accepted by recovery."""

import hashlib
import json
import sqlite3
from datetime import timedelta

import pytest
import test_agent_single_call_journal as fixtures
from test_agent_single_call_journal import NOW, RAW, USAGE

from ciq_api import agent_single_call_recovery as recovery

pin = fixtures.pin
retained = fixtures.retained


def capture(journal):
    return recovery.retain_single_call_history(journal.path.read_bytes(), journal._pin)


def assess(journal, baseline, *, image=None):
    return recovery.assess_single_call_history(
        journal.path.read_bytes() if image is None else image, pin=journal._pin,
        retained=baseline, retained_sha256=hashlib.sha256(baseline).hexdigest(),
    )


def denied(call):
    with pytest.raises(ValueError, match=f"^{recovery.ERROR}$") as caught:
        call()
    assert caught.value.__suppress_context__


def assert_held(result, *, quarantine=False):
    assert result.outcome == ("quarantined" if quarantine else "held")
    assert result.uncertain_units == 20
    assert result.activation == "disabled" and result.dispatch_allowed is False


@pytest.mark.parametrize("phase", ["ready", "issued", "observed"])
def test_matching_history_never_grants_dispatch_or_refund(retained, phase):
    if phase != "ready":
        retained.issue(now=NOW)
    if phase == "observed":
        retained.observe(RAW, provider_run_id="PRIVATE observed provider id", usage=USAGE)
    original = retained.path.read_bytes()
    baseline = capture(retained)
    assert_held(assess(retained, baseline), quarantine=phase == "ready")
    assert retained.path.read_bytes() == original
    assert list(retained.directory.iterdir()) == [retained.path]
    assert RAW not in baseline and b"PRIVATE" not in baseline
    assert retained._pin.hostname.encode() not in baseline
    assert str(retained._pin.operation_id).encode() not in baseline


def test_original_issued_history_can_gain_one_response_without_releasing_units(retained):
    retained.issue(now=NOW)
    baseline = capture(retained)
    retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    assert_held(assess(retained, baseline))
    observed = capture(retained)
    assert_held(assess(retained, observed))
    # Canonical evidence stores the opaque association as a digest, not raw ID.
    assert json.loads(observed)["provider_run_id_sha256"] == hashlib.sha256(b"dummy").hexdigest()
    assert json.loads(observed)["reported_usage"]["output_tokens"] is None


@pytest.mark.parametrize("baseline_phase,current_phase", [
    ("issued", "ready"), ("observed", "ready"), ("observed", "issued"),
])
def test_actual_older_database_backup_cannot_reconstruct_ready(retained,
                                                            baseline_phase, current_phase):
    ready_image = retained.path.read_bytes()
    retained.issue(now=NOW)
    issued_image = retained.path.read_bytes()
    if baseline_phase == "observed":
        retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    baseline = capture(retained)
    restored = ready_image if current_phase == "ready" else issued_image
    # This is a real SQLite backup with valid original schema and matching pin.
    assert_held(assess(retained, baseline, image=restored), quarantine=True)


@pytest.mark.parametrize("current_phase", ["ready", "issued", "observed"])
def test_ready_baseline_cannot_prove_absence_of_an_unrecorded_attempt(retained, current_phase):
    baseline = capture(retained)
    if current_phase != "ready":
        retained.issue(now=NOW)
    if current_phase == "observed":
        retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    assert_held(assess(retained, baseline), quarantine=True)


@pytest.mark.parametrize("fault", [
    "missing", "empty", "short", "corrupt", "oversize", "mutable", "wal", "extra-table",
    "missing-trigger", "changed-pin", "changed-time", "changed-response", "changed-provider",
    "changed-usage", "invalid-time", "invalid-usage", "invalid-provider", "invalid-response",
])
def test_invalid_or_contradictory_current_history_quarantines_without_repair(retained, fault):
    retained.issue(now=NOW)
    retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    baseline = capture(retained)
    if fault in ("missing", "empty", "short", "corrupt", "oversize", "mutable", "wal"):
        image = {"missing": None, "empty": b"", "short": b"SQLite format 3\0",
                 "corrupt": b"x" * 128, "oversize": b"x" * (recovery.MAX_IMAGE + 1),
                 "mutable": bytearray(retained.path.read_bytes()),
                 "wal": retained.path.read_bytes()[:18] + b"\x02\x02"
                 + retained.path.read_bytes()[20:]}[fault]
    else:
        with sqlite3.connect(retained.path) as db:
            if fault == "extra-table":
                db.execute("CREATE TABLE injected(secret TEXT)")
            elif fault == "missing-trigger":
                db.execute("DROP TRIGGER forward_only")
            else:
                # Modify a real database, then restore the exact original trigger
                # so schema comparison alone cannot conceal contradictory rows.
                trigger = db.execute("SELECT sql FROM sqlite_master WHERE name='forward_only'")
                trigger = trigger.fetchone()[0]
                db.execute("DROP TRIGGER forward_only")
                column, value = {
                    "changed-pin": ("pin", retained._canonical.replace('"max_tokens":256',
                                                                      '"max_tokens":257')),
                    "changed-time": ("issued_at", (NOW + timedelta(seconds=1)).isoformat()),
                    "changed-response": ("response_sha256", "0" * 64),
                    "changed-provider": ("provider_run_id", "different"),
                    "changed-usage": ("usage", '{"input_tokens":0,"output_tokens":0}'),
                    "invalid-time": ("issued_at", "PRIVATE invalid"),
                    "invalid-usage": ("usage", '{"input_tokens":true,"output_tokens":0}'),
                    "invalid-provider": ("provider_run_id", "PRIVATE\n"),
                    "invalid-response": ("response_sha256", "G" * 64),
                }[fault]
                # Only this fixed test allowlist supplies the column.
                db.execute(f"UPDATE single_call SET {column}=?", (value,))
                db.execute(trigger)
        image = retained.path.read_bytes()
    before = retained.path.read_bytes()
    result = recovery.assess_single_call_history(
        image, pin=retained._pin, retained=baseline,
        retained_sha256=hashlib.sha256(baseline).hexdigest(),
    )
    assert_held(result, quarantine=True)
    assert retained.path.read_bytes() == before


@pytest.mark.parametrize("fault", ["digest", "self-selected", "uppercase", "short", "extra",
                                  "duplicate", "units-bool", "units-float", "unknown-pin"])
def test_invalid_independent_baseline_denies_before_decoding_current(retained, monkeypatch, fault):
    retained.issue(now=NOW)
    raw = capture(retained)
    digest = hashlib.sha256(raw).hexdigest()
    if fault == "digest":
        digest = "0" * 64
    elif fault == "self-selected":
        digest = None
    elif fault == "uppercase":
        digest = digest.upper()
    elif fault == "short":
        digest = "a" * 63
    else:
        value = json.loads(raw)
        if fault == "extra":
            value["dispatch_allowed"] = True
        elif fault == "units-bool":
            value["uncertain_units"] = True
        elif fault == "units-float":
            value["uncertain_units"] = 20.0
        elif fault == "unknown-pin":
            value["pin_sha256"] = "0" * 64
        raw = recovery.canonical_json(value).encode() + b"\n"
        if fault == "duplicate":
            raw = raw.replace(b'{', b'{"phase":"ready",', 1)
        digest = hashlib.sha256(raw).hexdigest()

    def no_image_access(*args):
        pytest.fail("Invalid independent evidence must be refused before image decoding")

    monkeypatch.setattr(recovery, "snapshot", no_image_access)
    denied(lambda: recovery.assess_single_call_history(
        b"PRIVATE", pin=retained._pin, retained=raw, retained_sha256=digest,
    ))


@pytest.mark.parametrize("phase", ["ready", "issued", "observed"])
def test_unsafe_pins_cannot_capture_or_assess_history(retained, phase):
    if phase != "ready":
        retained.issue(now=NOW)
    if phase == "observed":
        retained.observe(RAW, provider_run_id="dummy", usage=USAGE)
    baseline = capture(retained)
    bad = retained._pin.model_copy(update={"reserved_units": True})
    denied(lambda: recovery.retain_single_call_history(retained.path.read_bytes(), bad))
    denied(lambda: recovery.assess_single_call_history(
        retained.path.read_bytes(), pin=bad, retained=baseline,
        retained_sha256=hashlib.sha256(baseline).hexdigest(),
    ))


def test_schema_injection_is_rejected_without_executing_schema_code(retained):
    with sqlite3.connect(retained.path) as db:
        db.execute("CREATE VIEW injected AS SELECT load_extension('PRIVATE path')")
    denied(lambda: capture(retained))
