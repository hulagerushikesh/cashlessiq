"""Build the private read-only session that collects the newest retained attempt.

Offline only: this does not contact GCP, approve a start, or alter either VM. The
session reads two stopped machines once and writes nothing to the retained state.
It descends from one successful earlier collection and from the used bundle whose
attempt is still uncollected. Everything stays under ignored output/.
"""

import argparse
import io
import json
import os
import re
import shutil
import subprocess
import tarfile
from pathlib import Path

from scripts.prepare_agent_successor_bundle import (
    OLDER_HISTORIES,
    SESSION_RECEIPTS,
    digest,
    replace_once,
    require,
)

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "read-only latest retained synthetic evidence capture"
COMPARISON = "agent_retained_state.py"
# Reviewed tools that ran unchanged in the earlier collection.
TOOLS = ("agent_test_interrupted_fixture.py", "history-evidence.sh",
         "history-unit-evidence.py", "launch_detached_agent_test.py", "unit-evidence.py")
# The attempt being collected, exactly as its own session recorded it.
RECORDS = ("original.sha256", "outside-denied.json", "profile.json",
           "ready-fixture.json", "selection.json")
RUNTIME_RECORD = "runtime/agent-runtime.json"
RECONCILE = f"""def reconcile(rows):
    receipts=[json.loads((BASE.parent/folder/'session-result.json').read_text())['sessions']
              for folder in {SESSION_RECEIPTS!r}]
    preview=json.loads((BASE.parents[1]/'gcp-preview/usage.json').read_text())
    used=m.session_ledger.reconcile(rows,receipts,preview,datetime.now(UTC))
    save('daily-usage-before.json',{{'used_seconds':used,
        'date':datetime.now(ZoneInfo('Asia/Kolkata')).date().isoformat()}})"""


def sealed(folder):
    """Check every file one private receipt names, and return the receipt bytes."""
    raw = (folder / "bundle-receipt.json").read_bytes()
    for name, expected in json.loads(raw)["sha256"].items():
        require(digest((folder / name).read_bytes()) == expected, "sealed input changed: " + name)
    return raw


def controller(source, template_prior, previous_name):
    """Point the earlier collector at the new attempt; its limits stay as they were."""
    source = replace_once(source, f"PRIOR=BASE.parent/'{template_prior}'",
                          f"PRIOR=BASE.parent/'{previous_name}'")
    start, end = "def reconcile(rows):\n", "\n\n\ndef baseline():\n"
    require(source.count(start) == 1 and source.count(end) == 1
            and source.index(start) < source.index(end), "collector daily count changed")
    source = source[:source.index(start)] + RECONCILE + source[source.index(end):]
    source = replace_once(
        source, "\n\n\ndef current_approval():\n",
        "\nsys.path.insert(0,str(BASE))\nfrom agent_retained_state import steps_ahead"
        "\n\n\ndef current_approval():\n")
    # SQL may be ahead of the outside record. Behind it is a rollback and refuses.
    source = replace_once(
        source, "    outside=m.witness_head(",
        "    ahead=steps_ahead(history,read('outside-denied.json'))\n"
        "    outside=m.witness_head(")
    source = replace_once(
        source, "'cursor_matches':checkpoint['sequence']==outside.sequence "
        "and checkpoint['epoch']==outside.epoch,", "'cursor_matches':ahead==0,")
    for limit in ("signal.alarm(420)", "deadline=monotonic()+480", "'max_seconds_per_vm':1800",
                  "'max_starts_per_vm':1", f"'scope':'{SCOPE}'",
                  "finally:\n        signal.alarm(0); stop();"):
        require(source.count(limit) == 1, "collector limit changed: " + limit)
    compile(source, "cloud.py", "exec")
    return source


def runtime_digest(archive):
    """The runtime inventory the used session installed, from its own transfer file."""
    with tarfile.open(archive, "r:gz") as stream:
        found = [item for item in stream.getmembers()
                 if item.name.removeprefix("./").endswith(RUNTIME_RECORD)]
        require(len(found) == 1 and found[0].isfile(), "installed runtime record not found")
        return digest(stream.extractfile(found[0]).read())


def transfer(files):
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w:gz") as stream:
        for name, data in files:
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode = len(data), 0o600
            stream.addfile(entry, io.BytesIO(data))
    return raw.getvalue()


def evidence_sql(previous, profile, ready, approval):
    """Read the newest attempt only while every older one is still exactly there."""
    # Needs the API package on the path; the rest of this module does not.
    from scripts import agent_gcp_full_history as statements

    identity = profile["identity"]
    installation = identity["installation"]
    older = [*json.loads((previous / OLDER_HISTORIES).read_text()),
             json.loads((previous / "interrupted-input.json").read_text())["history"]]
    return statements.retired_evidence_sql(
        statements.selection(ready, approval), installation["store_id"],
        int(installation["database_oid"]), identity["database_system_identifier"],
        previous=older)


def passed(run, revision):
    require(set(run) == {"conclusion", "headSha", "status", "url"}
            and run["conclusion"] == "success" and run["status"] == "completed"
            and re.fullmatch(r"[0-9a-f]{40}", run["headSha"]) and run["headSha"] == revision
            and re.fullmatch(r"https://github\.com/hulagerushikesh/cashlessiq/actions/runs/[0-9]+",
                             run["url"]), "offline CI did not pass for this exact commit")


def committed_revision():
    """The commit whose CI passed must be the code that builds this session."""
    def git(*arguments):
        return subprocess.run(["git", *arguments], cwd=ROOT, check=True,
                              capture_output=True, text=True).stdout.strip()
    require(not git("status", "--porcelain", "--untracked-files=no"), "uncommitted source change")
    return git("rev-parse", "HEAD")


def prepare(template, previous, output, run, revision):
    require(not output.exists(), "evidence window already exists")
    require(output.resolve().parent == previous.resolve().parent == template.resolve().parent,
            "evidence window must sit beside the sessions it reads")
    require(previous.name == SESSION_RECEIPTS[-1], "previous session is not the newest one")
    passed(run, revision)
    sealed(template)
    receipt = sealed(previous)
    approval = digest((previous / "approval.json").read_bytes())
    require((previous / "start-intent").exists(), "previous session never started")
    session = json.loads((previous / "session-result.json").read_text())
    require(set(session["sessions"]) == {"ciq-private-test", "ciq-history-test"},
            "previous stopped session is incomplete")

    files = {name: (template / name).read_bytes() for name in TOOLS}
    files |= {name: (previous / name).read_bytes() for name in RECORDS}
    require(files["agent_test_interrupted_fixture.py"]
            == (ROOT / "scripts/agent_test_interrupted_fixture.py").read_bytes(),
            "journal inspector differs from the reviewed source")
    profile, ready, selection, outside = (json.loads(files[name]) for name in (
        "profile.json", "ready-fixture.json", "selection.json", "outside-denied.json"))
    head = json.loads(outside["metadata"]["checkpoint"])
    store = profile["identity"]["installation"]["store_id"]
    require(selection["pin"] == ready["pin"]
            and selection["pin_sha256"] == ready["pin_sha256"] == head["pin_sha256"]
            and selection["store"] == head["store_id"] == store
            and outside["name"] == selection["key"]
            and head["status"] == "denied" and head["reservation"] is None,
            "retained attempt differs from its denied outside record")

    template_prior = json.loads((template / "prior-input.json").read_text())
    ancestor = [name for name in SESSION_RECEIPTS
                if (template.parent / name / "bundle-receipt.json").is_file()
                and digest((template.parent / name / "bundle-receipt.json").read_bytes())
                == template_prior["prior_bundle_sha256"]]
    require(len(ancestor) == 1, "earlier collection has no single ancestor")
    files["cloud.py"] = controller(
        (template / "cloud.py").read_text(), ancestor[0], previous.name).encode()
    files[COMPARISON] = (ROOT / "scripts" / COMPARISON).read_bytes()
    files["history-evidence.sql"] = evidence_sql(previous, profile, ready, approval).encode()
    files["history-evidence.tgz"] = transfer(
        [(name, files[name]) for name in
         ("history-evidence.sh", "history-evidence.sql", "original.sha256")])
    for name, value in (
        ("offline-ci.json", run),
        ("prior-input.json", {
            "prior_bundle_sha256": digest(receipt), "approval_sha256": approval,
            "runtime_sha256": runtime_digest(previous / "execution.tgz")}),
    ):
        files[name] = (json.dumps(value, indent=2) + "\n").encode()
    files["bundle-receipt.json"] = (json.dumps({
        "sha256": {name: digest(raw) for name, raw in sorted(files.items())},
        "offline_ci": run["url"], "source_revision": revision, "scope": SCOPE,
        "paid_start_authorized": False, "live_evidence_pending": True,
    }, indent=2) + "\n").encode()

    output.mkdir(mode=0o700)
    try:
        for name, raw in files.items():
            descriptor = os.open(output / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as stream:
                stream.write(raw)
    except BaseException:
        shutil.rmtree(output)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("--template", "--previous", "--offline-ci", "--output"):
        parser.add_argument(name, type=Path, required=True)
    options = parser.parse_args()
    prepare(options.template, options.previous, options.output,
            json.loads(options.offline_ci.read_text()), committed_revision())
    print("PASS: private read-only evidence window prepared; no start is authorized")


if __name__ == "__main__":
    main()
