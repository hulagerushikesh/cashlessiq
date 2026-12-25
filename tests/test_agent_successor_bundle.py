"""The next agent test bundle, checked with fictional sessions and no cloud access."""

import copy
import json
import shutil
import sys
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from scripts import agent_session_ledger as ledger
from scripts import check_agent_gcp_window as window
from scripts import check_agent_successor_bundle as bundle
from scripts import gcp_preview_usage as usage
from scripts import prepare_agent_successor_bundle as successor

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)
# Offsets differ on purpose: GCE reports Pacific time, the receipts do not.
AGENT = {
    "ciq-private-test": {"start": "2026-12-21T10:55:49-08:00",
                         "stop": "2026-12-21T10:57:24-08:00", "seconds": 95},
    "ciq-history-test": {"start": "2026-12-21T10:55:48-08:00",
                         "stop": "2026-12-21T10:59:21-08:00", "seconds": 213},
}
GUEST_SOURCE = (
    "install_agent_acceptance", "install_agent_inactive", "install_agent_launcher",
    "install_agent_native", "package_agent_dependencies", "package_agent_native",
    "package_agent_python", "package_agent_release", "package_agent_review",
    "prepare_agent_host", "verify_agent_acceptance_artifacts", "verify_agent_runtime",
    "check_domain_package", "agent_gcp_full_guest", "agent_test_clinical",
    "agent_test_pair_units", "agent_test_tcp_relay",
)


def preview(*sessions):
    sessions = sessions or (
        ("2026-12-22T11:01:45+00:00", "2026-12-22T11:13:31+00:00"),
        ("2026-12-24T09:14:03+00:00", "2026-12-24T09:26:29+00:00"),
    )
    return {
        "version": 1, "project_id": "cashlessiq-dev-rush",
        "instance_id": ledger.PREVIEW_ID, "timezone": "Asia/Kolkata",
        "daily_limit_seconds": 14400, "evidence": "live_read_only",
        "observed_at": NOW.isoformat(),
        "sessions": [{
            "started_at": start, "stopped_observed_at": stop,
            "automatic_stop_deadline": (
                datetime.fromisoformat(start) + timedelta(seconds=1800)).isoformat(),
        } for start, stop in sessions],
    }


def rows(start="2026-12-24T01:14:03-08:00", stop="2026-12-24T01:26:07-08:00"):
    history = AGENT["ciq-history-test"]
    return {
        "ciq-private-test": {"lastStartTimestamp": start, "lastStopTimestamp": stop},
        "ciq-history-test": {"lastStartTimestamp": history["start"],
                             "lastStopTimestamp": history["stop"]},
    }


def test_preview_session_explains_the_last_start_and_counts_today():
    assert ledger.reconcile(rows(), [AGENT], preview(), NOW) == 746
    # The next Kolkata day starts with a full allowance.
    assert ledger.reconcile(rows(), [AGENT], preview(), NOW + timedelta(days=1)) == 0


def test_agent_only_history_would_have_refused_the_recorded_preview_session():
    with pytest.raises(RuntimeError, match="unexpected VM session"):
        ledger.match_last(rows()["ciq-private-test"],
                          [ledger.agent_session(AGENT["ciq-private-test"])])


@pytest.mark.parametrize(("start", "stop"), [
    # Started again after the last receipt.
    ("2026-12-24T02:14:03-08:00", "2026-12-24T02:26:07-08:00"),
    # Same start, but GCE stopped later than anyone observed.
    ("2026-12-24T01:14:03-08:00", "2026-12-24T01:26:30-08:00"),
    # Readback older than the newest receipt.
    ("2026-12-21T10:55:49-08:00", "2026-12-21T10:57:24-08:00"),
    ("2026-12-24T01:14:03-08:00", "2026-12-24T01:14:03-08:00"),
])
def test_any_start_or_stop_without_its_receipt_is_refused(start, stop):
    with pytest.raises(RuntimeError, match="unexpected VM session"):
        ledger.reconcile(rows(start, stop), [AGENT], preview(), NOW)


def test_agent_receipt_must_match_the_stop_exactly_and_covers_the_history_machine():
    changed = rows()
    changed["ciq-history-test"]["lastStopTimestamp"] = "2026-12-21T10:59:20-08:00"
    with pytest.raises(RuntimeError, match="unexpected VM session"):
        ledger.reconcile(changed, [AGENT], preview(), NOW)
    # A preview session can never explain a start of the other machine.
    changed = rows()
    changed["ciq-history-test"] = dict(changed["ciq-private-test"])
    with pytest.raises(RuntimeError, match="unexpected VM session"):
        ledger.reconcile(changed, [AGENT], preview(), NOW)
    with pytest.raises(RuntimeError, match="incomplete VM readback"):
        ledger.reconcile({"ciq-private-test": rows()["ciq-private-test"]},
                         [AGENT], preview(), NOW)


def test_open_overlapping_future_or_miscounted_sessions_are_refused():
    value = preview()
    value["sessions"][-1]["stopped_observed_at"] = None
    with pytest.raises(RuntimeError, match="no stop receipt"):
        ledger.reconcile(rows(), [AGENT], value, NOW)
    overlap = preview(("2026-12-21T18:56:00+00:00", "2026-12-21T19:10:00+00:00"))
    with pytest.raises(RuntimeError, match="invalid earlier"):
        ledger.reconcile(rows(), [AGENT], overlap, NOW)
    with pytest.raises(RuntimeError, match="invalid earlier"):
        ledger.reconcile(rows(), [AGENT], preview(), NOW - timedelta(hours=4))
    wrong = copy.deepcopy(AGENT)
    wrong["ciq-private-test"]["seconds"] = 94
    with pytest.raises(RuntimeError, match="invalid earlier"):
        ledger.reconcile(rows(), [wrong], preview(), NOW)


def test_daily_limit_leaves_room_for_both_machines_or_refuses():
    start = "2026-12-24T06:00:00+00:00"
    for seconds, allowed in ((10800, True), (10801, False)):
        stop = (datetime.fromisoformat(start) + timedelta(seconds=seconds)).isoformat()
        value = preview((start, stop))
        if allowed:
            assert ledger.reconcile(rows(start, stop), [AGENT], value, NOW) == seconds
        else:
            with pytest.raises(RuntimeError, match="insufficient remaining"):
                ledger.reconcile(rows(start, stop), [AGENT], value, NOW)


def test_session_across_midnight_counts_only_todays_part():
    # 18:30 UTC is midnight in Kolkata.
    start, stop = "2026-12-23T18:20:00+00:00", "2026-12-23T18:45:00+00:00"
    assert ledger.reconcile(rows(start, stop), [AGENT], preview((start, stop)), NOW) == 900


@pytest.mark.parametrize("change", [
    {"instance_id": "1"}, {"evidence": "historical_snapshot_only"},
    {"timezone": "UTC"}, {"daily_limit_seconds": 86400},
    {"project_id": "another-project"}, {"version": 2}, {"sessions": []},
])
def test_only_the_live_ledger_of_this_machine_is_trusted(change):
    with pytest.raises(RuntimeError, match="identity or policy"):
        ledger.reconcile(rows(), [AGENT], {**preview(), **change}, NOW)


def test_fixture_is_a_ledger_the_preview_tool_itself_accepts():
    usage.validate(preview())
    assert (usage.LIMIT, usage.ZONE, usage.PROJECT) == (ledger.LIMIT, ledger.DAY, ledger.PROJECT)


def described(name, row):
    identity, machine, address = window.HOSTS[name]
    return {
        "status": "TERMINATED", "id": identity, "machineType": "zones/x/" + machine,
        "networkInterfaces": [{"networkIP": address, "subnetwork": "x/ciq-preview-us-central1"}],
        "disks": [{"source": "disks/" + name}],
        "scheduling": {"instanceTerminationAction": "STOP", "automaticRestart": False,
                       "maxRunDuration": {"seconds": "1800"}},
        **row,
    }


def test_read_only_window_gate_accepts_the_preview_session_and_names_an_unknown_one():
    name = "ciq-private-test"
    sessions = ledger.recorded(name, [AGENT], preview(), NOW)
    result = window.inspect_host(name, described(name, rows()[name]), sessions)
    assert result["last_session_seconds"] == 724
    later = rows("2026-12-24T03:14:03-08:00", "2026-12-24T03:26:07-08:00")[name]
    with pytest.raises(RuntimeError, match="ciq-private-test has an unrecorded later start"):
        window.inspect_host(name, described(name, later), sessions)


CONTROLLER = """import json
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo
BASE=Path(__file__).resolve().parent
from scripts import agent_session_ledger as session_ledger


def reconcile_daily(rows):
    raise AssertionError('agent receipts only')


def prepare():
    pass
"""


def test_generated_controller_reads_both_receipt_sources(tmp_path):
    text = successor.with_session_ledger(CONTROLLER)
    assert "agent receipts only" not in text
    for change in (CONTROLLER.replace("reconcile_daily", "other"), CONTROLLER * 2):
        with pytest.raises(RuntimeError, match="controller"):
            successor.with_session_ledger(change)

    base = tmp_path / "output/agent-auth-live/next"
    for folder in successor.SESSION_RECEIPTS:
        path = base.parent / folder / "session-result.json"
        path.parent.mkdir(parents=True)
        # One recorded session per day; the newest is the last tuple entry.
        age = timedelta(days=len(successor.SESSION_RECEIPTS)
                        - successor.SESSION_RECEIPTS.index(folder) - 1)
        path.write_text(json.dumps({"sessions": {vm: {
            "start": (datetime.fromisoformat(row["start"]) - age).isoformat(),
            "stop": (datetime.fromisoformat(row["stop"]) - age).isoformat(),
            "seconds": row["seconds"]} for vm, row in AGENT.items()}}))
    (tmp_path / "output/gcp-preview").mkdir()
    (tmp_path / "output/gcp-preview/usage.json").write_text(json.dumps(preview()))

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz)

    saved = {}
    scope = {"__file__": str(base / "cloud.py"), "save": saved.__setitem__}
    exec(compile(text, "cloud.py", "exec"), scope)
    scope["datetime"] = Clock
    scope["reconcile_daily"](rows())
    assert saved == {"daily-usage-before.json": {"date": "2026-12-24", "used_seconds": 746}}
    with pytest.raises(RuntimeError, match="unexpected VM session"):
        scope["reconcile_daily"](rows("2026-12-24T02:14:03-08:00", "2026-12-24T02:20:03-08:00"))


@pytest.fixture
def guest(tmp_path):
    scripts = tmp_path / "source/scripts"
    scripts.mkdir(parents=True)
    for name in GUEST_SOURCE:
        shutil.copyfile(ROOT / f"scripts/{name}.py", scripts / f"{name}.py")
    inventory = tmp_path / "source/apps/api/src/ciq_api/agent_runtime_inventory.py"
    inventory.parent.mkdir(parents=True)
    shutil.copyfile(ROOT / "apps/api/src/ciq_api/agent_runtime_inventory.py", inventory)
    shutil.copyfile(ROOT / "deploy/agent-history/off-host/full-test-app.sh", tmp_path / "app.sh")
    (tmp_path / "runtime-release").write_bytes(successor.RELEASE.encode() + b"\n")
    return tmp_path


def forget_release(path):
    """Restore the state of the runtime's own commit, which had no such release."""
    text = path.read_text()
    assert successor.RELEASE in text
    path.write_text(text.replace(successor.RELEASE, "not-yet-named"))


def test_packaged_guest_accepts_its_own_release(guest):
    bundle.guest_accepts(guest)


@pytest.mark.parametrize(("name", "label"), [
    ("app.sh", "launcher refuses"),
    ("source/scripts/verify_agent_acceptance_artifacts.py", "verifier does not know"),
    ("source/scripts/agent_gcp_full_guest.py", "guest refuses"),
])
def test_helpers_older_than_the_release_name_are_refused_offline(guest, name, label):
    forget_release(guest / name)
    with pytest.raises(RuntimeError, match=label):
        bundle.guest_accepts(guest)


def test_incomplete_guest_source_and_wrong_release_name_are_refused(guest):
    (guest / "source/scripts/install_agent_native.py").unlink()
    with pytest.raises(RuntimeError, match="installer refuses"):
        bundle.guest_accepts(guest)
    (guest / "runtime-release").write_bytes(b"checkpoint-fix\n")
    with pytest.raises(RuntimeError, match="release name differs"):
        bundle.guest_accepts(guest)


def test_helper_commit_is_separate_from_the_runtime_commit():
    assert successor.PINS.revision != successor.HELPER_REVISION
    assert len(successor.HELPER_REVISION) == 40
    assert successor.PINS.run != successor.HELPER_RUN


STAGE = '''ARTIFACTS=Path('/earlier/pinned-artifacts')
PINS=accepted.RESERVATION_FIX
revision='ee09f3bf59cce8d21be40e4e72b871ef6edc87f3'
write(BASE/'runtime-release',b'reservation-fix\\n')
command=['--release','reservation-fix']
kept={k:v for k,v in profile.items()
      if k not in ('previous_diagnostic','older_retired_witnesses','retired_witness')}
prior_input=json.loads((BASE/'interrupted-input.json').read_text())
older=json.loads((BASE/'older-retired-histories.json').read_text())
retained=[*older,prior_input['history']]
store=profile['identity']['installation']['store_id']
origin=alignment.receipt(identity)
write(BASE/'audit-retired.sql',retired_audit_sql(
    (BASE/'audit-aligned.sql').read_text(),retained,store).encode())
write(BASE/'retired-evidence.sql',retired_evidence_sql(
    selection(prior_input['ready'],prior_input['approval_sha256']),store,
    int(origin['installation']['database_oid']),origin['database_system_identifier'],
    previous=older).encode())
write(BASE/'retire.sql',retire_sql(previous=retained).encode())
'''
LIVE_STEPS = '''from scripts import agent_session_ledger as session_ledger
DELEGATOR='ciq-successor-r3-delegator'
NAMES=('ciq-successor-r3-owner','ciq-successor-r3-witness','ciq-successor-r3-witness',
       'ciq-successor-r3-owner','ciq-successor-r3-scope')


def reconcile_daily(rows):
    raise AssertionError('agent receipts only')


def prepare():
    pass


def steps():
    return [arm(previous=retained_histories()),seed(previous=retained_histories()),
            deny(previous=retained_histories())]


def retired_history():
    return json.loads((BASE/'interrupted-input.json').read_text())['history']


def retained_histories():
    return [*json.loads((BASE/'older-retired-histories.json').read_text()),retired_history()]


def archive_interrupted_execution():
    return retired_history()


def empty_or_denied(owner):
    code,doc=gcp_request('storage.googleapis.com','/o?maxResults=50',owner)
    items={item['name']:item for item in doc['items']}
    for older in PROFILE['older_retired_witnesses']:
        older_item=items.pop(older['name'],None)
        check(older_item is not None and all(older_item[k]==older[k] for k in FIELDS.split(',')),
              'older retired outside head changed')
        check(WitnessHead.parse(json.loads(older_item['metadata']['checkpoint'])).status=='denied',
              'older retired outside head not denied')
    retained=PROFILE['retired_witness']
    prior=items.pop(retained['name'],None)
    check(prior is not None and all(prior[k]==retained[k] for k in FIELDS.split(',')),
          'retired outside head changed')
    check(not items,'unexpected live object before enrollment')


def deny_current():
    head=read_head()
    sleep(1.1)
    denied=WitnessHead(head.store_id,'denied')
    return write_head(denied)
'''


def history(name, sequence):
    return {"attempt": {"pin": f'{{"operation_id":"{name}"}}'},
            "installation": {"store_id": STORE},
            "checkpoint": {"sequence": sequence, "epoch": name[0] * 64}}


STORE = "00000000-0000-4000-8000-000000000001"
OLDEST, SECOND = history("first", 63), history("second", 10)
OLDER, NEWEST = history("older", 11), history("newest", 9)
EVERY = [OLDEST, SECOND, OLDER, NEWEST]


def head(item, **changed):
    pin = successor.digest(item["attempt"]["pin"].encode())
    return {"name": pin, "generation": "1", "metageneration": "1",
            "metadata": {"checkpoint": json.dumps({
                "store_id": STORE, "pin_sha256": pin, "reservation": None,
                **item["checkpoint"], "status": "denied", **changed})}}


def statements():
    """Stands in for the SQL generators, which need the API package."""
    def text(name):
        return lambda *args, **options: json.dumps([name, args, options], sort_keys=True)
    module = ModuleType("scripts.agent_gcp_full_history")
    for name in ("retire_sql", "retired_audit_sql", "retired_evidence_sql"):
        setattr(module, name, text(name))
    module.selection = lambda ready, approval: [ready, approval]
    return module


@pytest.fixture
def staged(tmp_path, monkeypatch):
    """Stage and pack four retained attempts exactly as the generated scripts do."""
    module = statements()
    monkeypatch.setitem(sys.modules, module.__name__, module)
    origin = {"installation": {"database_oid": "7"}, "database_system_identifier": "42"}
    profile = {"identity": {"installation": {"store_id": STORE}},
               "older_retired_witnesses": [head(item) for item in EVERY[:-1]],
               "retired_witness": head(NEWEST)}
    (tmp_path / "interrupted-input.json").write_text(json.dumps(
        {"history": NEWEST, "ready": "ready", "approval_sha256": "approval"}))
    (tmp_path / successor.OLDER_HISTORIES).write_text(json.dumps(EVERY[:-1]))
    (tmp_path / "audit-aligned.sql").write_text("aligned")
    (tmp_path / "history.sh").write_text("history")
    scope = {"BASE": tmp_path, "json": json, "profile": profile, "identity": "identity",
             "write": lambda path, raw: path.write_bytes(raw),
             "alignment": SimpleNamespace(receipt=lambda identity: origin)}
    scope.update({name: value for name, value in vars(module).items() if name[0] != "_"})
    scope.update(Path=Path, accepted=SimpleNamespace(FAST_START_FIX="pins"))
    exec(compile(successor.with_new_release(STAGE, tmp_path), "stage.py", "exec"), scope)
    (tmp_path / "cloud.py").write_text(successor.with_next_session(LIVE_STEPS))
    steps = {"BASE": tmp_path, "json": json}
    exec(compile((tmp_path / "cloud.py").read_text(), "cloud.py", "exec"), steps)
    controller = SimpleNamespace(history_sql=module, PROFILE=profile,
                                 retained_histories=steps["retained_histories"])

    def check():
        with tarfile.open(tmp_path / "history.tgz", "w:gz") as archive:
            for name in ("history.sh", "audit-aligned.sql", "audit-retired.sql",
                         "retired-evidence.sql", "retire.sql"):
                archive.add(tmp_path / name, arcname=name)
        bundle.retained_sql(controller, tmp_path, origin)

    return SimpleNamespace(path=tmp_path, scope=scope, steps=steps,
                           controller=controller, check=check)


def test_staged_sql_and_live_steps_cover_every_retained_attempt(staged):
    def written(name):
        return json.loads((staged.path / name).read_text())
    assert written("audit-retired.sql") == [
        "retired_audit_sql", ["aligned", EVERY, STORE], {}]
    assert written("retired-evidence.sql") == [
        "retired_evidence_sql", [["ready", "approval"], STORE, 7, "42"],
        {"previous": EVERY[:-1]}]
    assert written("retire.sql") == ["retire_sql", [], {"previous": EVERY}]
    assert (staged.path / "runtime-release").read_bytes() == b"fast-start-fix\n"
    assert staged.scope["ARTIFACTS"] == staged.path.resolve()
    assert staged.scope["revision"] == successor.HELPER_REVISION
    # The outside records stay on this machine; the guest profile never names them.
    assert set(staged.scope["kept"]) == {"identity"}
    staged.steps.update({name: lambda previous: previous for name in ("arm", "seed", "deny")})
    assert staged.steps["steps"]() == [EVERY] * 3
    # Archiving the interrupted run still concerns the newest attempt alone.
    assert staged.steps["archive_interrupted_execution"]() == NEWEST
    staged.check()


@pytest.mark.parametrize(("name", "text"), [
    # The mistake of 24 December 2026: each script knew only the newest attempt.
    ("audit-retired.sql", ["retired_audit_sql", ["aligned", [NEWEST], STORE], {}]),
    ("retired-evidence.sql", ["retired_evidence_sql", [["ready", "approval"], STORE, 7, "42"],
                              {}]),
    ("retire.sql", ["retire_sql", [], {"previous": [NEWEST]}]),
])
def test_transferred_sql_that_names_only_the_newest_attempt_is_refused(staged, name, text):
    (staged.path / name).write_text(json.dumps(text, sort_keys=True))
    with pytest.raises(RuntimeError, match="transferred history SQL differs: " + name):
        staged.check()


def test_live_steps_that_know_only_the_newest_attempt_are_refused(staged):
    cloud = staged.path / "cloud.py"
    text = cloud.read_text()
    cloud.write_text(text.replace("retained_histories())", "retired_history())", 1))
    with pytest.raises(RuntimeError, match="live step describes only the newest"):
        staged.check()
    cloud.write_text(text + "arm(previous=retired_history())\n")
    with pytest.raises(RuntimeError, match="live step describes only the newest"):
        staged.check()
    cloud.write_text(text)
    staged.controller.retained_histories = lambda: [NEWEST]
    with pytest.raises(RuntimeError, match="live steps do not describe every"):
        staged.check()


def test_changed_controller_or_staging_template_is_refused(tmp_path):
    for old, new in (("deny(previous=retained_histories())", "deny()"),
                     ("ciq-successor-r3-scope", "other"), ("maxResults=50'", "maxResults=5'"),
                     ("    for older in PROFILE", "    for older in OTHER"),
                     ("    sleep(1.1)\n", "")):
        assert LIVE_STEPS.count(old) == 1
        with pytest.raises(RuntimeError, match=r"live steps|changed|inherited"):
            successor.with_next_session(LIVE_STEPS.replace(old, new))
    for old, new in (("RESERVATION_FIX", "OTHER"), ("ARTIFACTS=Path(", "ARTIFACTS=("),
                     ("ee09f3bf59", "0000000000"), ("b'reservation-fix", "b'other"),
                     ("'--release','reservation-fix'", "'--release'"),
                     ("'older_retired_witnesses',", ""),
                     ("[*older,prior_input['history']]", "[prior_input['history']]"),
                     ("retire_sql(previous=retained)", "retire_sql()")):
        assert STAGE.count(old) == 1
        with pytest.raises(RuntimeError, match=r"changed|inherited"):
            successor.with_new_release(STAGE.replace(old, new), tmp_path)


def test_live_inventory_checks_every_older_outside_record(staged):
    items = [head(item) for item in EVERY]

    def check(value, label):
        if not value:
            raise RuntimeError(label)

    def request(host, path, owner):
        assert path.endswith("maxResults=50")
        return 200, {"items": items}

    staged.steps.update(
        PROFILE=staged.controller.PROFILE, check=check, gcp_request=request,
        FIELDS="name,generation,metageneration,metadata",
        WitnessHead=SimpleNamespace(parse=lambda doc: SimpleNamespace(**doc)))
    inventory = staged.steps["empty_or_denied"]
    inventory("offline")
    for index, item in enumerate(EVERY):
        for changed in ({**head(item), "generation": "2"}, {**head(item), "name": "other"}):
            items[index] = changed
            with pytest.raises(RuntimeError, match="retired outside head changed"):
                inventory("offline")
        items[index] = head(item)
    items.append({"name": "unexpected"})
    with pytest.raises(RuntimeError, match="unexpected live object"):
        inventory("offline")


def test_operator_denial_waits_out_the_same_name_write_limit(staged):
    events = []
    staged.steps.update(
        read_head=lambda: SimpleNamespace(store_id=STORE),
        WitnessHead=lambda *values: values, sleep=lambda seconds: events.append(seconds),
        write_head=lambda denied: events.append(denied))
    staged.steps["deny_current"]()
    assert events == [1.1, (STORE, "denied")]


@pytest.mark.parametrize(("histories", "heads"), [
    ([NEWEST], [head(OLDER), head(NEWEST)]),
    ([OLDER, NEWEST], [head(NEWEST)]),
    ([NEWEST, OLDER], [head(OLDER), head(NEWEST)]),
    ([NEWEST, NEWEST], [head(NEWEST), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER), head(NEWEST, status="active")]),
    ([OLDER, NEWEST], [head(OLDER, status="active"), head(NEWEST, status="active")]),
    # The outside record is ahead, so the database lost steps it once had.
    ([OLDER, NEWEST], [head(OLDER, sequence=12, epoch="f" * 64), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER, sequence=12), head(NEWEST)]),
    # The same step with another epoch is another history.
    ([OLDER, NEWEST], [head(OLDER, epoch="f" * 64), head(NEWEST)]),
    # A different step can never share an epoch.
    ([OLDER, NEWEST], [head(OLDER, sequence=10), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER, pin_sha256="f" * 64), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER, store_id=STORE[:-1] + "2"), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER, reservation="{}"), head(NEWEST)]),
    ([OLDER, NEWEST], [head(OLDER, sequence=True, epoch="f" * 64), head(NEWEST)]),
])
def test_every_sql_attempt_needs_its_own_denied_outside_record(histories, heads):
    with pytest.raises(RuntimeError, match="outside record"):
        successor.match_heads(histories, heads)


def test_database_may_be_ahead_of_the_outside_record_but_never_behind():
    heads = [head(OLDEST), head(SECOND), head(OLDER, sequence=10, epoch="f" * 64),
             head(NEWEST, sequence=2, epoch="e" * 64)]
    assert successor.match_heads(EVERY, heads) == [0, 0, 1, 7]


def test_temporary_access_names_are_never_reused(tmp_path):
    successor.unused_names(tmp_path)
    controller = tmp_path / successor.SESSION_RECEIPTS[-1] / "cloud.py"
    controller.parent.mkdir()
    controller.write_text("DELEGATOR='ciq-another-session-delegator'")
    successor.unused_names(tmp_path)
    controller.write_text(f"DELEGATOR='{successor.TAG}delegator'")
    with pytest.raises(RuntimeError, match="already used by " + successor.SESSION_RECEIPTS[-1]):
        successor.unused_names(tmp_path)
    # Google refuses service account names longer than 30 characters.
    assert len(successor.TAG + "delegator") <= 30
