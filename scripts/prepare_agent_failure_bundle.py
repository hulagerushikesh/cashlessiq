"""Build the private one-use controller that runs the failure probe on the live pair.

Offline only: this does not contact GCP, approve a start or alter either VM. The
session before it finished completely, so its retained SQL state is rebuilt from its
own receipts instead of a paid collection, and the live audit compares it first.
"""

import argparse
import json
import os
import secrets
import subprocess
from pathlib import Path

from scripts.agent_published_state import published_history
from scripts.prepare_agent_successor_bundle import HELPER_REVISION as PREVIOUS_HELPER_REVISION
from scripts.prepare_agent_successor_bundle import (
    OLDER_HISTORIES,
    PINS,
    SESSION_RECEIPTS,
    digest,
    match_heads,
    replace_once,
    require,
    require_inherited_fixes,
    with_session_ledger,
)
from scripts.prepare_agent_successor_bundle import TAG as PREVIOUS_TAG
from scripts.verify_agent_acceptance_artifacts import pinned_source, verify

# This commit's free run drove the packaged session code, guest script and launcher.
HELPER_REVISION = "b6f5b435814b90155304677fd8bce1cccde3a842"
HELPER_RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/51799295638"
TAG = "ciq-successor-r5-"
SCOPE = "authentication and scope failure probe on the installed release without any publication"
# Existing, enabled and without any right over the witness account, so asking for that
# account through it must be refused. The session never changes it.
UNAUTHORISED = "ciq-preview-builder@cashlessiq-dev-rush.iam.gserviceaccount.com"
SESSION = "failure_session.{}(SimpleNamespace(**globals()))"
# Everything that could enrol an attempt or write an outside record leaves the controller.
REMOVED = (
    ("def scoped_ready(", "def history_step("),
    ("def start_fixture(", "def retired_history("),
    ("def archive_interrupted_execution(", "def run_window("),
)
WRITERS = ("def write_head(", "def deny_current(", "def credential_message(", "PairStream",
           "seed_sql", "/upload/storage", "app.sh fixture", "arm_sql(")
FAILURE_FILES = '''failure=delivery/'failure'
for name in ('probe','invoke'):
    write(failure/f'{name}.py',committed(f'scripts/agent_gcp_failure_{name}.py'))
write(failure/'unit.example',(delivery/'unit.example').read_bytes())
write(failure/'history-ca.crt',(ORIGIN/'ca.crt').read_bytes())
write(failure/'profile.json',(BASE/'failure-profile.json').read_bytes())
'''


def without(cloud, start, end):
    require(cloud.count(start) == cloud.count(end) == 1 and cloud.index(start) < cloud.index(end),
            "controller template changed: " + start)
    return cloud[:cloud.index(start)] + cloud[cloud.index(end):]


def failure_controller(cloud):
    """Turn the publication controller into one that can only run the failure probe."""
    require_inherited_fixes(cloud)
    cloud = with_session_ledger(cloud)
    require(cloud.count(PREVIOUS_TAG) == 6, "historical temporary names changed")
    cloud = cloud.replace(PREVIOUS_TAG, TAG)
    for start, end in REMOVED:
        cloud = without(cloud, start, end)
    for old, new in (
        ("from scripts.agent_test_pair_protocol import PairStream\n",
         "from scripts import agent_gcp_failure_session as failure_session\n"
         "from types import SimpleNamespace\n"),
        ("'preserve latest retired synthetic evidence then fresh installed publication and "
         "denied logical recovery'", repr(SCOPE)),
        ("            if re.fullmatch(r'(PASS|FAIL): [A-Za-z0-9 .,:/;()_-]{1,220}',line)]",
         "            if failure_session.MARKER.fullmatch(line)]"),
        ("        archive_interrupted_execution()\n", ""),
        ("                remote(vm,'fixture-preflight','sudo -n /bin/bash '+base+"
         "'/app.sh preflight-fixture',timeout=45)\n", ""),
        ("        execute_journey()\n", f"        {SESSION.format('journey')}\n"),
        ("clean('outside denial',deny_current)",
         f"clean('outside record check',lambda:{SESSION.format('outside_unchanged')})"),
        ("before outside CAS denial", "before the outside record is checked"),
    ):
        cloud = replace_once(cloud, old, new)
    for name in WRITERS:
        require(name not in cloud, "failure controller can still write: " + name)
    return cloud


def failure_staging(stage):
    """The same runtime and history SQL, plus the probe directory and session code."""
    stage = replace_once(stage, f"revision={PREVIOUS_HELPER_REVISION!r}",
                         f"revision={HELPER_REVISION!r}")
    stage = replace_once(stage, "('agent_gcp_full_history','agent_test_pair_protocol')",
                         "('agent_gcp_full_history','agent_gcp_failure_session')")
    anchor = "identity=json.loads((ORIGIN/'host-acceptance-private.json').read_text())\n"
    stage = replace_once(stage, anchor, FAILURE_FILES + anchor)
    return replace_once(stage, "'cloud.py','profile.json',",
                        "'cloud.py','profile.json','failure-profile.json',")


def failure_profile(profile, selection):
    """What the probe reads on the guest: public identifiers, no outside records."""
    return {key: profile[key] for key in (
        "identity", "hostname", "history_ip", "bucket", "witness", "ca_sha256")} | {
        "port": 5432, "pin": selection["pin_sha256"], "missing_pin": secrets.token_hex(32),
        "unauthorised": UNAUTHORISED}


def finished(previous):
    """Return the retained state of a session that ran to its end, from its receipts."""
    def read(name):
        return json.loads((previous / name).read_text())

    receipt, result = read("bundle-receipt.json"), read("session-result.json")
    for name, expected in receipt["sha256"].items():
        require(digest((previous / name).read_bytes()) == expected, "prior bundle changed")
    require(receipt["runtime_revision"] == PINS.revision
            and result["probe_started"] is True and len(result["sessions"]) == 2,
            "prior session did not finish")
    profile, selection = read("profile.json"), read("selection.json")
    denied, ready = read("outside-denied.json"), read("ready-fixture.json")
    final = read("final-witness.json")
    require(final == {"present": True, "status": "denied", "generation": denied["generation"],
                      "metageneration": denied["metageneration"]}
            and denied["name"] == selection["key"]
            and digest(selection["pin"].encode()) == selection["pin_sha256"]
            and selection["pin"] == ready["pin"], "prior outside record differs")
    newest = published_history(profile["identity"], ready, read("published-fixture.json"),
                               read("history-recovered.json"))
    older = [*read(OLDER_HISTORIES), read("interrupted-input.json")["history"]]
    heads = [*profile["older_retired_witnesses"], profile["retired_witness"]]
    ahead = match_heads([*older, newest], [*heads, denied])
    require(ahead[-1] == 0, "a finished session leaves both records at the same step")
    profile |= {"older_retired_witnesses": heads, "retired_witness": denied}
    return profile, older, {
        "history": newest, "ready": ready, "selection": selection,
        "approval_sha256": digest((previous / "approval.json").read_bytes())}


def unused_names(sessions):
    for controller in sessions.glob("*/cloud.py"):
        require(TAG not in controller.read_text(),
                "temporary access names were already used by " + controller.parent.name)


def prepare(artifacts, previous, output):
    require(not output.exists(), "failure bundle already exists")
    require(previous.name == SESSION_RECEIPTS[-1], "prior session is not the newest listed")
    unused_names(previous.parent)
    with pinned_source(artifacts, PINS):
        verify(artifacts, PINS)
    profile, older, prior = finished(previous)
    cloud = failure_controller((previous / "cloud.py").read_text())
    stage = failure_staging((previous / "stage.py").read_text())
    require(f"ARTIFACTS=Path({str(artifacts.resolve())!r})" in stage, "artifact folder differs")

    output.mkdir(parents=True, mode=0o700)
    for name, value in (
        ("profile.json", profile), (OLDER_HISTORIES, older), ("interrupted-input.json", prior),
        ("failure-profile.json", failure_profile(profile, prior["selection"])),
        ("offline-ci.json", {"conclusion": "success", "headSha": HELPER_REVISION,
                             "status": "completed", "url": HELPER_RUN}),
    ):
        (output / name).write_text(json.dumps(value, sort_keys=True) + "\n")
    (output / "stage.py").write_text(stage)
    (output / "cloud.py").write_text(cloud)
    root = Path(__file__).resolve().parents[1]
    staged = subprocess.run(
        [os.sys.executable, "-B", str(output / "stage.py")], capture_output=True, text=True,
        timeout=180, env={**os.environ, "PYTHONPATH": os.pathsep.join(
            map(str, (root, root / "apps/api/src", previous / "operator-source")))})
    require(staged.returncode == 0, "private staging failed: " + staged.stderr[-1200:])
    receipt = json.loads((output / "bundle-receipt.json").read_text())
    require(receipt["runtime_revision"] == PINS.revision
            and receipt["helper_revision"] == HELPER_REVISION
            and receipt["offline_ci"] == HELPER_RUN
            and receipt["paid_start_authorized"] is False
            and receipt["live_acceptance"] is False, "failure bundle receipt differs")
    for name in ("agent_gcp_full_history.py", "agent_gcp_failure_session.py"):
        require((output / "operator-source/scripts" / name).read_bytes()
                == (root / "scripts" / name).read_bytes(),
                "pinned helpers differ from this checkout; rehearse and pin a newer commit")
    print("PASS: private failure bundle for", len(older) + 1,
          "retained SQL attempts and their denied records; no approval")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("artifacts", "previous", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    prepare(args.artifacts, args.previous, args.output)


if __name__ == "__main__":
    main()
