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
HELPER_REVISION = "875ab75d700d22ce380a6b1043f82abe9a487c3e"
HELPER_RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50979609492"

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
)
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


def prepare(artifacts, previous, sealed, output):
    require(not output.exists(), "successor bundle already exists")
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
    profile["older_retired_witness"] = original_profile["retired_witness"]

    output.mkdir(parents=True, mode=0o700)
    (output / "profile.json").write_text(json.dumps(profile, sort_keys=True) + "\n")
    shutil.copyfile(sealed / "interrupted-input.json", output / "interrupted-input.json")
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
    stage = replace_once(stage,
        "write(BASE/'retired-evidence.sql',(BASE.parent/'20261217-evidence-preparation/history-evidence.sql').read_bytes())",
        "from scripts.agent_gcp_full_history import selection, retired_evidence_sql\n"
        "prior_input=json.loads((BASE/'interrupted-input.json').read_text())\n"
        "pin=selection(prior_input['ready'],prior_input['approval_sha256'])\n"
        "origin=alignment.receipt(identity)\n"
        "write(BASE/'retired-evidence.sql',retired_evidence_sql(pin,"
        "profile['identity']['installation']['store_id'],"
        "int(origin['installation']['database_oid']),"
        "origin['database_system_identifier']).encode())")
    # This build script is offline and may run on a later local commit. The guest
    # helpers stay pinned to their rehearsed commit and the runtime to its release;
    # only the session ledger, which never leaves this machine, is current source.
    (output / "stage.py").write_text(stage)

    cloud = (previous / "cloud.py").read_text()
    cloud = replace_once(cloud, "DELEGATOR='ciq-followup-dec18-delegator'",
                         "DELEGATOR='ciq-successor-dec24-delegator'")
    cloud = replace_once(
        cloud,
        "'scope':'preserve retired synthetic evidence then fresh installed publication "
        "and denied logical recovery'",
        "'scope':'preserve latest retired synthetic evidence then fresh installed "
        "publication and denied logical recovery'",
    )
    cloud = with_session_ledger(cloud)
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
    cloud = cloud.replace("ciq-followup-dec18-", "ciq-successor-dec24-")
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
    print("PASS: private successor bundle, pinned runtime, latest SQL history, "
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
