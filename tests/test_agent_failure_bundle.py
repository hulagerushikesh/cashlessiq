"""The failure bundle can only probe: no publication, no outside write, no reused name."""

import json
import re
import sys
from types import ModuleType

import pytest


@pytest.fixture
def failure(monkeypatch):
    # The real rebuild needs the API package; the free PostgreSQL rehearsal proves it.
    module = ModuleType("scripts.agent_published_state")
    module.published_history = lambda identity, ready, published, readback: readback
    monkeypatch.setitem(sys.modules, module.__name__, module)
    monkeypatch.delitem(sys.modules, "scripts.prepare_agent_failure_bundle", raising=False)
    from scripts import prepare_agent_failure_bundle
    yield prepare_agent_failure_bundle
    sys.modules.pop("scripts.prepare_agent_failure_bundle", None)


CLOUD = '''from scripts import agent_session_ledger as session_ledger
from scripts.agent_test_pair_protocol import PairStream
NAMES='ciq-successor-r4-delegator ciq-successor-r4-owner ciq-successor-r4-witness'
MORE='ciq-successor-r4-owner ciq-successor-r4-witness ciq-successor-r4-scope'
SCOPE='preserve latest retired synthetic evidence then fresh installed publication and denied logical recovery'
def reconcile_daily(rows):
    raise AssertionError('agent receipts only')


def prepare():
    pass


def safe_lines(raw):
    return [line for line in raw.decode('utf-8',errors='replace').splitlines()
            if re.fullmatch(r'(PASS|FAIL): [A-Za-z0-9 .,:/;()_-]{1,220}',line)]


def empty_or_denied(owner):
    gcp_request('storage.googleapis.com','/o?maxResults=50',owner)
@OLDER@

def scoped_ready(selection):
    pass


def write_head(selection,head):
    return '/upload/storage'


def deny_current():
    sleep(1.1)
    denied=WitnessHead(head.store_id,'denied')
    return write_head(denied)


def history_step(label):
    pass


def start_fixture():
    return 'app.sh fixture'


def credential_message():
    return arm_sql(previous=retained_histories()),seed_sql(previous=retained_histories())


def execute_journey():
    return PairStream(previous=retained_histories())


def retired_history():
    pass


def retained_histories():
    pass


def archive_interrupted_execution():
    pass


def run_window():
        archive_interrupted_execution()
        if vm==APP:
                remote(vm,'fixture-preflight','sudo -n /bin/bash '+base+'/app.sh preflight-fixture',timeout=45)
        execute_journey()
        # before outside CAS denial
        clean('outside denial',deny_current)
'''  # noqa: E501
STAGE = '''revision='@HELPER@'
for name in ('agent_gcp_full_history','agent_test_pair_protocol'):
    pass
identity=json.loads((ORIGIN/'host-acceptance-private.json').read_text())
files=['cloud.py','profile.json','stage.py']
'''


@pytest.fixture
def cloud():
    from scripts.prepare_agent_successor_bundle import OLDER_HEADS
    # The indented run_window body is only text here.
    return CLOUD.replace("@OLDER@", OLDER_HEADS)


def test_controller_keeps_no_way_to_publish_or_write_outside(failure, cloud):
    result = failure.failure_controller(cloud)
    assert not any(name in result for name in failure.WRITERS)
    for gone in ("execute_journey", "archive_interrupted_execution", "deny_current",
                 "fixture", "ciq-successor-r4-"):
        assert gone not in result
    assert result.count(failure.TAG) == 6
    assert result.count("failure_session.journey(SimpleNamespace(**globals()))") == 1
    assert "lambda:failure_session.outside_unchanged(SimpleNamespace(**globals()))" in result
    assert "failure_session.MARKER.fullmatch(line)" in result
    assert failure.SCOPE in result and "fresh installed publication" not in result
    assert "20261225-successor-preparation-r2" in result


@pytest.mark.parametrize("text", [
    "        execute_journey()\n", "def start_fixture(", "def run_window(",
    "clean('outside denial',deny_current)", "ciq-successor-r4-scope", "    sleep(1.1)\n"])
def test_changed_controller_is_refused(failure, cloud, text):
    with pytest.raises(RuntimeError):
        failure.failure_controller(cloud.replace(text, ""))


def test_a_new_writer_in_the_inherited_controller_is_refused(failure, cloud):
    with pytest.raises(RuntimeError, match="still write"):
        failure.failure_controller(cloud + "\nEXTRA='/upload/storage/v1'\n")


def test_staging_adds_the_probe_and_only_the_rehearsed_code(failure):
    result = failure.failure_staging(STAGE.replace("@HELPER@", failure.PREVIOUS_HELPER_REVISION))
    assert f"revision={failure.HELPER_REVISION!r}" in result
    assert "agent_test_pair_protocol" not in result and "agent_gcp_failure_session" in result
    assert "committed(f'scripts/agent_gcp_failure_{name}.py')" in result
    assert "'profile.json','failure-profile.json','stage.py'" in result
    with pytest.raises(RuntimeError, match="template changed"):
        failure.failure_staging(STAGE)


def test_rehearsal_is_a_real_pinned_commit_and_run(failure):
    assert re.fullmatch(r"[0-9a-f]{40}", failure.HELPER_REVISION)
    assert failure.HELPER_REVISION != failure.PREVIOUS_HELPER_REVISION
    assert re.fullmatch(r"https://github\.com/hulagerushikesh/cashlessiq/actions/runs/\d+",
                        failure.HELPER_RUN)


def test_guest_profile_names_no_outside_record(failure):
    profile = {key: key for key in (
        "identity", "hostname", "history_ip", "bucket", "witness", "ca_sha256",
        "retired_witness", "older_retired_witnesses", "previous_diagnostic")}
    result = failure.failure_profile(profile, {"pin_sha256": "p" * 64})
    assert not any("retired" in key or "diagnostic" in key for key in result)
    assert result["missing_pin"] != result["pin"] and result["unauthorised"] != result["witness"]


@pytest.fixture
def session(tmp_path, failure):
    """A finished prior session whose rebuilt state is its own readback."""
    store, pin = "00000000-0000-4000-8000-000000000001", "{}"
    pin_sha = failure.digest(pin.encode())
    denied = {"name": "key", "generation": "9", "metageneration": "1", "metadata": {
        "checkpoint": json.dumps({"store_id": store, "pin_sha256": pin_sha, "sequence": 63,
                                  "epoch": "e", "status": "denied", "reservation": None})}}
    earlier = {"attempt": {"pin": "older"}, "installation": {"store_id": store},
               "checkpoint": {"sequence": 5, "epoch": "o"}}
    head = {"metadata": {"checkpoint": json.dumps({
        "store_id": store, "pin_sha256": failure.digest(b"older"), "sequence": 5, "epoch": "o",
        "status": "denied", "reservation": None})}}
    files = {
        "bundle-receipt.json": {"runtime_revision": failure.PINS.revision, "sha256": {}},
        "session-result.json": {"probe_started": True, "sessions": {"app": 1, "history": 1}},
        "profile.json": {"identity": {}, "older_retired_witnesses": [], "retired_witness": head},
        "selection.json": {"key": "key", "pin": pin, "pin_sha256": pin_sha},
        "outside-denied.json": denied, "ready-fixture.json": {"pin": pin},
        "final-witness.json": {"present": True, "status": "denied", "generation": "9",
                               "metageneration": "1"},
        "published-fixture.json": {}, "approval.json": {},
        "history-recovered.json": {"attempt": {"pin": pin}, "installation": {"store_id": store},
                                   "checkpoint": {"sequence": 63, "epoch": "e"}},
        failure.OLDER_HISTORIES: [], "interrupted-input.json": {"history": earlier}}
    for name, value in files.items():
        (tmp_path / name).write_text(json.dumps(value))
    return tmp_path, files


def test_finished_session_becomes_the_newest_retained_attempt(failure, session):
    path, files = session
    profile, older, prior = failure.finished(path)
    assert profile["retired_witness"] == files["outside-denied.json"]
    assert len(profile["older_retired_witnesses"]) == len(older) == 1
    assert prior["history"] == files["history-recovered.json"]


@pytest.mark.parametrize("name,change", [
    ("final-witness.json", {"generation": "10"}),
    ("final-witness.json", {"present": False}),
    ("session-result.json", {"sessions": {"app": 1}}),
    ("session-result.json", {"probe_started": False}),
    ("ready-fixture.json", {"pin": "other"}),
    ("history-recovered.json", {"checkpoint": {"sequence": 64, "epoch": "f"}}),
])
def test_unfinished_or_changed_session_is_refused(failure, session, name, change):
    path, files = session
    (path / name).write_text(json.dumps(files[name] | change))
    with pytest.raises(RuntimeError):
        failure.finished(path)


def test_temporary_names_are_never_reused(failure, tmp_path):
    (tmp_path / "spent").mkdir()
    (tmp_path / "spent/cloud.py").write_text(f"DELEGATOR='{failure.TAG}delegator'")
    with pytest.raises(RuntimeError, match="already used by spent"):
        failure.unused_names(tmp_path)
