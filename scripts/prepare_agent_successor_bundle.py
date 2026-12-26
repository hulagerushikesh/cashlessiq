"""Build a private successor controller from the sealed, retired test state.

Offline only: this does not contact GCP, approve a start, or alter either VM.
The controller and synthetic history stay under ignored output/.
"""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

from scripts.agent_retained_state import steps_ahead
from scripts.verify_agent_acceptance_artifacts import RELEASES, pinned_source, verify

# The release this bundle installs, and the one the inherited bundle installed. The
# sealed state always belongs to the inherited one. The other live tools read these.
RELEASE, PREVIOUS_RELEASE = "fast-start-fix", "reservation-fix"
PINS, PREVIOUS_PINS = RELEASES[RELEASE], RELEASES[PREVIOUS_RELEASE]
# The installed runtime stays pinned to its release. The scripts that run it
# on the guests must come from a later commit: the runtime's own commit predates
# its release name, so its installer, launcher and guest all refuse that name.
# This commit's CI run rehearsed the staged guest bundle with this exact release.
HELPER_REVISION = "1a50c4dc90044951bcaf27d42afb6e5294de1221"
HELPER_RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/51776266920"
PREVIOUS_HELPER_REVISION = "ee09f3bf59cce8d21be40e4e72b871ef6edc87f3"

# Every private agent session that has already used either VM, oldest first.
SESSION_RECEIPTS = (
    "20261217",
    "20261217-retry-preparation",
    "20261217-compatibility-preparation",
    "20261217-full-preparation",
    "20261217-full-retry-preparation",
    "20261217-interrupted-preparation",
    "20261217-evidence-preparation",
    "20261218-followup-preparation",
    "20261218-followup-evidence",
    "20261224-successor-preparation",
    "20261224-successor-preparation-r2",
    "20261225-successor-evidence",
    "20261225-successor-preparation",
    "20261225-successor-evidence-r2",
    "20261225-successor-preparation-r2",
    "20261225-failure-preparation",
)
# Temporary account and IAM condition names. A finished session keeps its disabled
# account, so every session needs names of its own.
PREVIOUS_TAG = "ciq-successor-r3-"
TAG = "ciq-successor-r4-"
# Nothing deletes a retired SQL attempt. On 24 December 2026 the paid audit stopped
# because the bundle described only the newest of the two that are still there.
OLDER_HISTORIES = "older-retired-histories.json"
# The same margin the runtime uses between two writes of one outside record.
PACED_DENIAL = "    sleep(1.1)\n    denied=WitnessHead(head.store_id,"
OLDER_HEADS = """    for older in PROFILE['older_retired_witnesses']:
        older_item=items.pop(older['name'],None)
        check(older_item is not None and all(older_item[k]==older[k] for k in FIELDS.split(',')),
              'older retired outside head changed')
        check(WitnessHead.parse(json.loads(older_item['metadata']['checkpoint'])).status=='denied',
              'older retired outside head not denied')
"""
RECONCILE = f"""def reconcile_daily(rows):
    now=datetime.now(UTC)
    receipts=[json.loads((BASE.parent/folder/'session-result.json').read_text())['sessions']
              for folder in {SESSION_RECEIPTS!r}]
    preview=json.loads((BASE.parents[1]/'gcp-preview/usage.json').read_text())
    used=session_ledger.reconcile(rows,receipts,preview,now)
    save('daily-usage-before.json',{{'date':now.astimezone(ZoneInfo('Asia/Kolkata')).date().isoformat(),
                                    'used_seconds':used}})"""


def require(value, label):
    if not value:
        raise RuntimeError(label)


def replace_once(value, old, new):
    require(value.count(old) == 1, "controller template changed: " + old[:60])
    return value.replace(old, new)


def constant(release):
    return release.replace("-", "_").upper()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def with_session_ledger(cloud):
    """Tell the inherited daily count about every session that has now run."""
    start = "def reconcile_daily(rows):\n"
    end = "\n\n\ndef prepare():\n"
    require(cloud.count(start) == 1 and cloud.count(end) == 1
            and cloud.index(start) < cloud.index(end)
            and cloud.count("from scripts import agent_session_ledger as session_ledger\n") == 1,
            "controller daily count changed")
    return cloud[:cloud.index(start)] + RECONCILE + cloud[cloud.index(end):]


def require_inherited_fixes(cloud):
    """The inherited controller must keep what earlier live attempts taught it."""
    # One diagnostic, every retained attempt and the new one must fit on one page:
    # the controller refuses a second page instead of reading it.
    require(cloud.count(OLDER_HEADS) == 1 and cloud.count("/o?maxResults=50'") == 1,
            "inherited outside inventory does not cover every older record")
    # The operator's own denial must stay inside Google's one write per second.
    require(cloud.count(PACED_DENIAL) == 1, "inherited operator denial is not paced")
    require(cloud.count("previous=retained_histories()") == 3,
            "inherited live steps do not cover every retained attempt")


def with_new_release(stage, artifacts):
    """Stage the current release for every retained attempt, however many there are."""
    artifacts_line = "ARTIFACTS=Path("
    require(stage.count(artifacts_line) == 1, "controller template changed: artifacts")
    inherited = stage[stage.index(artifacts_line):].split("\n", 1)[0]
    stage = replace_once(stage, inherited, f"ARTIFACTS=Path({str(artifacts.resolve())!r})")
    stage = replace_once(stage, f"PINS=accepted.{constant(PREVIOUS_RELEASE)}",
                         f"PINS=accepted.{constant(RELEASE)}")
    stage = replace_once(stage, f"revision={PREVIOUS_HELPER_REVISION!r}",
                         f"revision={HELPER_REVISION!r}")
    stage = replace_once(stage, f"b'{PREVIOUS_RELEASE}\\n'", f"b'{RELEASE}\\n'")
    stage = replace_once(stage, f"'--release','{PREVIOUS_RELEASE}'", f"'--release','{RELEASE}'")
    # The guest must never receive the outside records, whatever their number.
    require(stage.count("'previous_diagnostic','older_retired_witnesses','retired_witness'") == 1,
            "inherited guest profile names outside records")
    require(stage.count("retained=[*older,prior_input['history']]") == 1
            and stage.count("retire_sql(previous=retained)") == 1,
            "inherited staging does not cover every retained attempt")
    return stage


def with_next_session(cloud):
    """Give the inherited live controller its own names, records and session history."""
    require_inherited_fixes(cloud)
    cloud = with_session_ledger(cloud)
    require(cloud.count(PREVIOUS_TAG) == 6, "historical temporary names changed")
    return cloud.replace(PREVIOUS_TAG, TAG)


def match_heads(histories, heads):
    """Each retained SQL attempt must have its own denied outside record, in order."""
    pins = {item["attempt"]["pin"] for item in histories}
    require(len(pins) == len(histories) == len(heads),
            "retained SQL attempts differ from the denied outside records")
    return [steps_ahead(item, head) for item, head in zip(histories, heads, strict=True)]


def unused_names(sessions):
    """Refuse the temporary names of any session that already ran."""
    for folder in SESSION_RECEIPTS:
        controller = sessions / folder / "cloud.py"
        require(not controller.exists() or TAG not in controller.read_text(),
                "temporary access names were already used by " + folder)


def prepare(artifacts, previous, sealed, output):
    require(not output.exists(), "successor bundle already exists")
    unused_names(previous.parent)
    require((previous / "session-result.json").exists(), "prior session has no stop receipt")
    receipt = json.loads((previous / "bundle-receipt.json").read_text())
    for name, expected in receipt["sha256"].items():
        require(digest((previous / name).read_bytes()) == expected,
                "prior bundle changed")
    manifest = json.loads((sealed / "sealed-state.json").read_text())
    require(manifest["schema"] == "ciq-agent-successor-state-v1"
            and manifest["release_revision"] == PREVIOUS_PINS.revision
            and manifest["outside_denied"] is True
            and manifest["paid_start_authorized"] is False
            and manifest["live_acceptance"] is False, "successor state differs")
    for name, expected in manifest["private_sha256"].items():
        require(digest((sealed / name).read_bytes()) == expected,
                "sealed successor state changed")
    with pinned_source(artifacts, PINS):
        verify(artifacts, PINS)

    original_profile = json.loads((previous / "profile.json").read_text())
    profile = json.loads((sealed / "profile.json").read_text())
    require(profile["retired_witness"] != original_profile["retired_witness"]
            and profile["identity"] == original_profile["identity"]
            and profile["older_retired_witnesses"] == original_profile["older_retired_witnesses"],
            "successor witness did not advance")
    # A later session of either machine must be listed before a bundle is built.
    require(digest((previous.parent / SESSION_RECEIPTS[-1] / "session-result.json").read_bytes())
            == manifest["latest_session_sha256"],
            "sealed evidence session is not the newest listed")
    profile["older_retired_witnesses"] = [
        *profile["older_retired_witnesses"], original_profile["retired_witness"]]
    prior, newest = (json.loads((folder / "interrupted-input.json").read_text())["history"]
                     for folder in (previous, sealed))
    older = [*json.loads((previous / OLDER_HISTORIES).read_text()), prior]
    match_heads([*older, newest],
                [*profile["older_retired_witnesses"], profile["retired_witness"]])

    output.mkdir(parents=True, mode=0o700)
    (output / "profile.json").write_text(json.dumps(profile, sort_keys=True) + "\n")
    shutil.copyfile(sealed / "interrupted-input.json", output / "interrupted-input.json")
    (output / OLDER_HISTORIES).write_text(json.dumps(older, sort_keys=True) + "\n")
    (output / "offline-ci.json").write_text(json.dumps({
        "conclusion": "success", "headSha": HELPER_REVISION,
        "status": "completed", "url": HELPER_RUN,
    }, sort_keys=True) + "\n")

    stage = with_new_release((previous / "stage.py").read_text(), artifacts)
    # This build script is offline and may run on a later local commit. The guest
    # helpers stay pinned to their rehearsed commit and the runtime to its release;
    # only the session ledger, which never leaves this machine, is current source.
    (output / "stage.py").write_text(stage)

    cloud = with_next_session((previous / "cloud.py").read_text())
    (output / "cloud.py").write_text(cloud)
    subprocess.run([os.sys.executable, "-m", "py_compile", str(output / "stage.py"),
                    str(output / "cloud.py")], check=True, timeout=30)
    stage_run = subprocess.run([os.sys.executable, "-B", str(output / "stage.py")],
                               capture_output=True, text=True, timeout=180,
                               env={**os.environ, "PYTHONPATH": os.pathsep.join((
                                   str(Path(__file__).resolve().parents[1]),
                                   str(Path(__file__).resolve().parents[1] / "apps/api/src"),
                                   str(previous / "operator-source")))})
    require(stage_run.returncode == 0,
            "private successor staging failed: " + stage_run.stderr[-1200:])
    staged = json.loads((output / "bundle-receipt.json").read_text())
    require(staged["runtime_revision"] == PINS.revision
            and staged["helper_revision"] == HELPER_REVISION
            and staged["offline_ci"] == HELPER_RUN
            and "operator-source/scripts/agent_session_ledger.py" in staged["sha256"]
            and staged["paid_start_authorized"] is False
            and staged["live_acceptance"] is False, "successor receipt differs")
    for name, expected in staged["sha256"].items():
        require(digest((output / name).read_bytes()) == expected,
                "staged successor bundle changed")
    # The live controller renders its own SQL from the pinned helper commit. If that
    # is not the file that staged the audit, the two could disagree on a paid VM.
    name = "scripts/agent_gcp_full_history.py"
    require(OLDER_HISTORIES in staged["sha256"]
            and (output / "operator-source" / name).read_bytes()
            == (Path(__file__).resolve().parents[1] / name).read_bytes(),
            "pinned helpers predate the staged history SQL; rehearse and pin a newer commit")
    print("PASS: private successor bundle, pinned runtime, every retained SQL attempt, "
          "every denied head; no approval")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("artifacts", "previous", "sealed", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    prepare(args.artifacts, args.previous, args.sealed, args.output)


if __name__ == "__main__":
    main()
