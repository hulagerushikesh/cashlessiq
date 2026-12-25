"""The read-only collection session, built from fictional sessions without cloud access."""

import io
import json
import tarfile

import pytest

from scripts import check_agent_evidence_window as rehearsal
from scripts import prepare_agent_evidence_window as window

REVISION = "a" * 40
RUN = {"conclusion": "success", "status": "completed", "headSha": REVISION,
       "url": "https://github.com/hulagerushikesh/cashlessiq/actions/runs/1"}
ANCESTOR, PREVIOUS = "20261218-followup-preparation", window.SESSION_RECEIPTS[-1]
STORE = "b06c5528-e759-4b4c-994f-1f419df887fc"
# Only the lines the generator changes or insists on.
COLLECTOR = f"""import sys
from datetime import UTC, datetime
PRIOR=BASE.parent/'{ANCESTOR}'
verify_prior()


def current_approval():
    check({{'max_seconds_per_vm':1800,'max_starts_per_vm':1,
        'scope':'{window.SCOPE}'}})


def reconcile(rows):
    old_count()


def baseline():
    pass


def analyze(history,execution):
    outside=m.witness_head(read('outside-denied.json')); checkpoint=history['checkpoint']
    return {{'cursor_matches':checkpoint['sequence']==outside.sequence """ + \
"""and checkpoint['epoch']==outside.epoch,}


def watchdog(pid):
    deadline=monotonic()+480


def test():
    signal.alarm(420)
    try: pass
    finally:
        signal.alarm(0); stop(); say('STOP requested')
"""


def write(folder, files):
    folder.mkdir(parents=True, exist_ok=True)
    for name, value in files.items():
        raw = value if isinstance(value, bytes) else json.dumps(value).encode()
        (folder / name).write_bytes(raw)


def seal(folder, names):
    write(folder, {"bundle-receipt.json": {
        "sha256": {name: window.digest((folder / name).read_bytes()) for name in names}}})


@pytest.fixture
def sessions(tmp_path, monkeypatch):
    template, previous = tmp_path / "20261218-followup-evidence", tmp_path / PREVIOUS
    write(tmp_path / ANCESTOR, {"bundle-receipt.json": {"sha256": {}}})
    inspector = (window.ROOT / "scripts/agent_test_interrupted_fixture.py").read_bytes()
    write(template, {
        **dict.fromkeys(window.TOOLS, b"reviewed tool\n"),
        "agent_test_interrupted_fixture.py": inspector,
        "cloud.py": COLLECTOR.encode(),
        "prior-input.json": {"prior_bundle_sha256": window.digest(
            (tmp_path / ANCESTOR / "bundle-receipt.json").read_bytes())},
    })
    seal(template, [*window.TOOLS, "cloud.py", "prior-input.json"])
    head = {"status": "denied", "reservation": None, "pin_sha256": "1" * 64, "store_id": STORE}
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode="w:gz") as stream:
        entry = tarfile.TarInfo("artifacts/runtime/agent-runtime.json")
        entry.size = 7
        stream.addfile(entry, io.BytesIO(b"runtime"))
    write(previous, {
        "original.sha256": b"hashes\n", "execution.tgz": archive.getvalue(),
        "outside-denied.json": {"name": "history/key.json",
                                "metadata": {"checkpoint": json.dumps(head)}},
        "profile.json": {"identity": {"installation": {"store_id": STORE}}},
        "ready-fixture.json": {"pin": "pin", "pin_sha256": "1" * 64},
        "selection.json": {"pin": "pin", "pin_sha256": "1" * 64, "store": STORE,
                           "key": "history/key.json"},
        "approval.json": {"owner_approved": True}, "start-intent": b"",
        "session-result.json": {"sessions": {"ciq-private-test": {}, "ciq-history-test": {}}},
    })
    seal(previous, ["execution.tgz", "profile.json"])
    # The statement itself is tested against PostgreSQL with the API package.
    monkeypatch.setattr(window, "evidence_sql", lambda *_: "SELECT 'three attempts';\n")
    return template, previous, tmp_path / "next-evidence"


def test_window_is_sealed_private_and_never_approved(sessions):
    template, previous, output = sessions
    window.prepare(template, previous, output, RUN, REVISION)
    receipt = json.loads((output / "bundle-receipt.json").read_bytes())
    assert receipt["paid_start_authorized"] is False and receipt["scope"] == window.SCOPE
    assert {item.name for item in output.iterdir()} == {*receipt["sha256"], "bundle-receipt.json"}
    assert not (output / "approval.json").exists()
    assert output.stat().st_mode & 0o777 == 0o700
    assert all(item.stat().st_mode & 0o777 == 0o600 for item in output.iterdir())
    window.sealed(output)
    prior = json.loads((output / "prior-input.json").read_bytes())
    assert prior["approval_sha256"] == window.digest((previous / "approval.json").read_bytes())
    assert prior["runtime_sha256"] == window.digest(b"runtime")
    with tarfile.open(output / "history-evidence.tgz") as stream:
        assert {item.name: item.mode for item in stream} == dict.fromkeys(
            ("history-evidence.sh", "history-evidence.sql", "original.sha256"), 0o600)
    cloud = (output / "cloud.py").read_text()
    assert f"PRIOR=BASE.parent/'{PREVIOUS}'" in cloud and "old_count" not in cloud
    assert all(f"'{name}'" in cloud for name in window.SESSION_RECEIPTS)
    assert cloud.index("ahead=steps_ahead(") < cloud.index("'cursor_matches':ahead==0,")


def test_existing_window_is_never_replaced(sessions):
    window.prepare(*sessions, RUN, REVISION)
    with pytest.raises(RuntimeError, match="already exists"):
        window.prepare(*sessions, RUN, REVISION)


@pytest.mark.parametrize(("change", "label"), [
    ({"conclusion": "failure"}, "offline CI"), ({"headSha": "b" * 40}, "offline CI"),
    ({"url": "https://example.com/1"}, "offline CI"),
])
def test_ci_must_have_passed_for_the_exact_commit(sessions, change, label):
    with pytest.raises(RuntimeError, match=label):
        window.prepare(*sessions, {**RUN, **change}, REVISION)
    assert not sessions[2].exists()


def test_changed_or_mismatched_inputs_are_refused(sessions):
    template, previous, output = sessions

    def refuses(path, value, label):
        original = path.read_bytes()
        path.write_bytes(value)
        with pytest.raises(RuntimeError, match=label):
            window.prepare(template, previous, output, RUN, REVISION)
        path.write_bytes(original)
        assert not output.exists()

    refuses(template / "cloud.py", b"changed", "sealed input changed")
    refuses(previous / "profile.json", b"{}", "sealed input changed")
    outside = (previous / "outside-denied.json").read_bytes()
    refuses(previous / "outside-denied.json", outside.replace(b"denied", b"active"),
            "differs from its denied outside record")
    refuses(previous / "outside-denied.json", outside.replace(b"1" * 64, b"2" * 64),
            "differs from its denied outside record")
    refuses(previous / "session-result.json", b'{"sessions": {"ciq-private-test": {}}}',
            "incomplete")
    with pytest.raises(RuntimeError, match="not the newest"):
        window.prepare(template, template, output, RUN, REVISION)


@pytest.mark.parametrize("limit", [
    "signal.alarm(420)", "monotonic()+480", "'max_seconds_per_vm':1800",
    "'max_starts_per_vm':1", "signal.alarm(0); stop();", "ahead", "PRIOR=",
])
def test_a_collector_without_its_known_limits_is_refused(limit):
    changed = COLLECTOR.replace("outside=m.witness_head(" if limit == "ahead" else limit, "x=(")
    assert changed != COLLECTOR
    with pytest.raises(RuntimeError, match=r"collector|controller template"):
        window.controller(changed, ANCESTOR, PREVIOUS)


def test_rehearsal_reads_every_older_outside_record():
    older, newer = {"name": "older"}, {"name": "newer"}
    assert rehearsal.older_heads({"older_retired_witness": older}) == [older]
    assert rehearsal.older_heads({"older_retired_witnesses": [older, newer]}) == [older, newer]
    with pytest.raises(KeyError):
        rehearsal.older_heads({"retired_witness": newer})
