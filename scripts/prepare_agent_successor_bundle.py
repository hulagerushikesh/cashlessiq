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

from scripts.verify_agent_acceptance_artifacts import SOURCE_CLOSE_FIX, pinned_source, verify

# The installed runtime stays pinned to SOURCE_CLOSE_FIX. The scripts that run it
# on the guests must come from a later commit: the runtime's own commit predates
# its release name, so its installer, launcher and guest all refuse that name.
# This commit's CI run rehearsed the staged guest bundle with this exact release.
HELPER_REVISION = "23b061a388d82e8a1db8aca97cfc7d05330a04f1"
HELPER_RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/51599281645"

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
)
# Temporary account and IAM condition names. A finished session keeps its disabled
# account, so every session needs names of its own.
TAG = "ciq-successor-r2-"
# Nothing deletes a retired SQL attempt. On 24 December 2026 the paid audit stopped
# because the bundle described only the newest of the two that are still there.
OLDER_HISTORIES = "older-retired-histories.json"
RETAINED = f"""def retained_histories():
    return [*json.loads((BASE/{OLDER_HISTORIES!r}).read_text()),retired_history()]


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


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def with_session_ledger(cloud):
    """Replace the agent-only daily count with the one that knows preview sessions."""
    start = "def reconcile_daily(rows):\n"
    end = "\n\n\ndef prepare():\n"
    require(cloud.count(start) == 1 and cloud.count(end) == 1
            and cloud.index(start) < cloud.index(end), "controller daily count changed")
    cloud = cloud[:cloud.index(start)] + RECONCILE + cloud[cloud.index(end):]
    imported = "from scripts import agent_gcp_full_history as history_sql\n"
    return replace_once(cloud, imported,
                        imported + "from scripts import agent_session_ledger as session_ledger\n")


def with_retained_audit(stage):
    """Make the staged audit, evidence and retirement SQL cover every retained attempt."""
    imported = "from scripts.agent_gcp_full_history import retire_sql, retired_guard\n"
    stage = replace_once(stage, imported,
        "from scripts.agent_gcp_full_history import (\n"
        "    retire_sql, retired_audit_sql, retired_evidence_sql, selection)\n")
    start = "prior=json.loads((BASE/'interrupted-input.json').read_text())['history']\n"
    end = "write(BASE/'audit-retired.sql',audit.replace(empty,replacement).encode())\n"
    require(stage.count(start) == 1 and stage.count(end) == 1
            and stage.index(start) < stage.index(end), "staged history audit changed")
    stage = (stage[:stage.index(start)]
        + "prior_input=json.loads((BASE/'interrupted-input.json').read_text())\n"
        f"older=json.loads((BASE/{OLDER_HISTORIES!r}).read_text())\n"
        "retained=[*older,prior_input['history']]\n"
        "store=profile['identity']['installation']['store_id']\n"
        "write(BASE/'audit-retired.sql',retired_audit_sql("
        "(BASE/'audit-aligned.sql').read_text(),retained,store).encode())\n"
        + stage[stage.index(end) + len(end):])
    stage = replace_once(stage,
        "write(BASE/'retired-evidence.sql',(BASE.parent/'20261217-evidence-preparation/history-evidence.sql').read_bytes())",
        "pin=selection(prior_input['ready'],prior_input['approval_sha256'])\n"
        "origin=alignment.receipt(identity)\n"
        "write(BASE/'retired-evidence.sql',retired_evidence_sql(pin,store,"
        "int(origin['installation']['database_oid']),"
        "origin['database_system_identifier'],previous=older).encode())")
    stage = replace_once(stage, "retire_sql(previous=prior)", "retire_sql(previous=retained)")
    return replace_once(stage, "'interrupted-input.json','agent_test_interrupted_fixture.py'",
                        f"'interrupted-input.json',{OLDER_HISTORIES!r},"
                        "'agent_test_interrupted_fixture.py'")


def with_retained_histories(cloud):
    """Tell every live enrollment, credential and denial step about every retained attempt."""
    newest = "previous=retired_history()"
    require(cloud.count(newest) == 3, "controller history steps changed")
    cloud = cloud.replace(newest, "previous=retained_histories()")
    return replace_once(cloud, "def archive_interrupted_execution():\n",
                        RETAINED + "def archive_interrupted_execution():\n")


def match_heads(histories, heads):
    """Each retained SQL attempt must have its own denied outside record, in order."""
    described = [(digest(item["attempt"]["pin"].encode()), item["checkpoint"]["sequence"],
                  item["checkpoint"]["epoch"], "denied") for item in histories]
    outside = [json.loads(head["metadata"]["checkpoint"]) for head in heads]
    require(len(set(described)) == len(described) and described == [
        (item["pin_sha256"], item["sequence"], item["epoch"], item["status"])
        for item in outside], "retained SQL attempts differ from the denied outside records")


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
            and manifest["release_revision"] == SOURCE_CLOSE_FIX.revision
            and manifest["outside_denied"] is True
            and manifest["paid_start_authorized"] is False
            and manifest["live_acceptance"] is False, "successor state differs")
    for name, expected in manifest["private_sha256"].items():
        require(digest((sealed / name).read_bytes()) == expected,
                "sealed successor state changed")
    with pinned_source(artifacts, SOURCE_CLOSE_FIX):
        verify(artifacts, SOURCE_CLOSE_FIX)

    original_profile = json.loads((previous / "profile.json").read_text())
    profile = json.loads((sealed / "profile.json").read_text())
    require(profile["retired_witness"] != original_profile["retired_witness"]
            and profile["identity"] == original_profile["identity"],
            "successor witness did not advance")
    require("older_retired_witness" not in original_profile
            and not (previous / OLDER_HISTORIES).exists(),
            "prior bundle holds older attempts that this builder would drop")
    profile["older_retired_witness"] = original_profile["retired_witness"]
    older, newest = (json.loads((folder / "interrupted-input.json").read_text())["history"]
                     for folder in (previous, sealed))
    match_heads([older, newest],
                [profile["older_retired_witness"], profile["retired_witness"]])

    output.mkdir(parents=True, mode=0o700)
    (output / "profile.json").write_text(json.dumps(profile, sort_keys=True) + "\n")
    shutil.copyfile(sealed / "interrupted-input.json", output / "interrupted-input.json")
    (output / OLDER_HISTORIES).write_text(json.dumps([older], sort_keys=True) + "\n")
    (output / "offline-ci.json").write_text(json.dumps({
        "conclusion": "success", "headSha": HELPER_REVISION,
        "status": "completed", "url": HELPER_RUN,
    }, sort_keys=True) + "\n")

    stage = (previous / "stage.py").read_text()
    stage = replace_once(stage,
                         "ARTIFACTS=REPO/'output/agent-auth-preparation/20261218-cursor-fix'",
                         "ARTIFACTS=Path(" + repr(str(artifacts.resolve())) + ")")
    stage = replace_once(stage, "PINS=accepted.CURSOR_FIX", "PINS=accepted.SOURCE_CLOSE_FIX")
    stage = replace_once(
        stage,
        "revision=subprocess.check_output(['git','rev-parse','HEAD'],"
        "cwd=REPO,text=True).strip()",
        "revision=" + repr(HELPER_REVISION),
    )
    stage = replace_once(stage, "b'cursor-fix\\n'", "b'source-close-fix\\n'")
    stage = replace_once(stage, "'--release','cursor-fix'", "'--release','source-close-fix'")
    operator_loop = ("for name in ('agent_gcp_full_history','agent_test_pair_protocol'):\n"
                     "    write(operator/'scripts'/f'{name}.py',committed(f'scripts/{name}.py'))\n")
    stage = replace_once(stage, operator_loop, operator_loop
        + "write(operator/'scripts/agent_session_ledger.py',"
        "(REPO/'scripts/agent_session_ledger.py').read_bytes())\n")
    stage = replace_once(stage, "'controller-check.py',", "")
    stage = replace_once(
        stage,
        "if k not in ('previous_diagnostic','retired_witness')",
        "if k not in ('previous_diagnostic','older_retired_witness',"
        "'retired_witness')",
    )
    stage = with_retained_audit(stage)
    # This build script is offline and may run on a later local commit. The guest
    # helpers stay pinned to their rehearsed commit and the runtime to its release;
    # only the session ledger, which never leaves this machine, is current source.
    (output / "stage.py").write_text(stage)

    cloud = (previous / "cloud.py").read_text()
    cloud = replace_once(cloud, "DELEGATOR='ciq-followup-dec18-delegator'",
                         f"DELEGATOR='{TAG}delegator'")
    cloud = replace_once(
        cloud,
        "'scope':'preserve retired synthetic evidence then fresh installed publication "
        "and denied logical recovery'",
        "'scope':'preserve latest retired synthetic evidence then fresh installed "
        "publication and denied logical recovery'",
    )
    cloud = with_retained_histories(with_session_ledger(cloud))
    cloud = replace_once(cloud,
        "    retained=PROFILE['retired_witness']\n    prior=items.pop(retained['name'],None)",
        "    older=PROFILE['older_retired_witness']\n"
        "    older_item=items.pop(older['name'],None)\n"
        "    check(older_item is not None and all(older_item[k]==older[k] "
        "for k in FIELDS.split(',')),\n"
        "          'older retired outside head changed')\n"
        "    check(WitnessHead.parse(json.loads(older_item['metadata']"
        "['checkpoint'])).status=='denied',\n"
        "          'older retired outside head not denied')\n"
        "    retained=PROFILE['retired_witness']\n    prior=items.pop(retained['name'],None)")
    require(cloud.count("ciq-followup-dec18-") == 5,
            "historical IAM condition tags changed")
    cloud = cloud.replace("ciq-followup-dec18-", TAG)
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
    require(staged["runtime_revision"] == SOURCE_CLOSE_FIX.revision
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
          "three denied heads; no approval")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("artifacts", "previous", "sealed", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    prepare(args.artifacts, args.previous, args.sealed, args.output)


if __name__ == "__main__":
    main()
