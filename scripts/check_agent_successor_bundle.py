"""Rehearse the private successor controller without cloud access or paid starts."""

import argparse
import ast
import hashlib
import importlib.util
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts import prepare_agent_history_alignment as alignment
from scripts.prepare_agent_successor_bundle import (
    HELPER_REVISION,
    HELPER_RUN,
    OLDER_HISTORIES,
    PINS,
    RELEASE,
    SESSION_RECEIPTS,
    match_heads,
)

# No program on this path: packaged code is only asked which names it accepts.
NO_PROGRAMS = {"PATH": "/nonexistent", "LANG": "C.UTF-8"}


def require(value: object, label: str) -> None:
    if not value:
        raise RuntimeError(label)


def guest_accepts(guest: Path) -> None:
    """Ask the packaged guest files themselves whether they accept the release.

    Matching hashes only prove that the intended files were packaged. An earlier
    bundle passed every hash check while all three of these would have refused
    the release on the paid VM.
    """
    require((guest / "runtime-release").read_bytes() == RELEASE.encode() + b"\n",
            "packaged release name differs")

    script = (guest / "app.sh").read_text()
    start, end = "\ninstall)\n", "\n    phase=runtime-absence\n"
    require(script.count(start) == 1 and script.count(end) == 1, "packaged launcher changed")
    # Run only the launcher's own release selection; nothing after it. The guest's
    # bash stops when a [[ ]] test fails, but macOS bash 3.2 carries on, so make
    # that stop explicit or a refusal would look like acceptance on a Mac.
    selection, tests = re.subn(r"(?m)^(\s*\[\[ .* \]\])$", r"\1 || exit 1",
                               script[script.index(start) + len(start):script.index(end)])
    require(tests == 1, "packaged launcher changed")
    chosen = subprocess.run(
        ["/bin/bash", "-c", 'set -euo pipefail\nbase="$1"\n' + selection
         + "\nprintf %s \"$release\"\n", "ciq-release-check", str(guest)],
        env=NO_PROGRAMS, capture_output=True, text=True, timeout=10)
    require(chosen.returncode == 0 and chosen.stdout == RELEASE,
            "packaged launcher refuses the release")

    source = guest / "source"
    pins = subprocess.run(
        [sys.executable, "-B", "-c",
         "import json,sys\nfrom dataclasses import asdict\n"
         "from scripts import verify_agent_acceptance_artifacts as accepted\n"
         "print(json.dumps(asdict(accepted.RELEASES[sys.argv[1]])))", RELEASE],
        cwd=source, env=NO_PROGRAMS, capture_output=True, text=True, timeout=30)
    require(pins.returncode == 0 and json.loads(pins.stdout) == asdict(PINS),
            "packaged verifier does not know the release")
    # A missing directory must be the installer's reason to stop, not the name.
    installer = subprocess.run(
        [sys.executable, "-B", "-m", "scripts.install_agent_acceptance", "verify",
         str(guest / "no-artifacts"), "--release", RELEASE],
        cwd=source, env=NO_PROGRAMS, capture_output=True, text=True, timeout=30)
    require(installer.returncode == 1 and installer.stderr
            == "FAIL: pinned inactive runtime installation or inventory refused\n",
            "packaged installer refuses the release")

    tree = ast.parse((source / "scripts/agent_gcp_full_guest.py").read_text())
    allowed = [
        {item.value for item in node.comparators[0].elts if isinstance(item, ast.Constant)}
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Name)
        and node.left.id == "release" and isinstance(node.ops[0], ast.In)
        and isinstance(node.comparators[0], ast.Set)
    ]
    require(len(allowed) == 1 and RELEASE in allowed[0], "packaged guest refuses the release")


def daily_ledger(controller, bundle: Path) -> None:
    """The controller must know preview sessions and still refuse unknown starts."""
    ledger = controller.session_ledger
    for module in (ledger, controller.history_sql):
        require(Path(module.__file__).resolve().is_relative_to(bundle / "operator-source"),
                "controller loaded code from outside its bundle")
    now = datetime.now(UTC)
    receipts = [json.loads(path.read_text())["sessions"] for path in (
        bundle.parent / SESSION_RECEIPTS[-1] / "session-result.json",)]
    preview = json.loads((bundle.parents[1] / "gcp-preview/usage.json").read_text())
    rows = {}
    for vm in (controller.APP, controller.HISTORY):
        last = ledger.recorded(vm, receipts, preview, now)[-1]
        rows[vm] = {"lastStartTimestamp": last.start.isoformat(),
                    "lastStopTimestamp": last.stop.isoformat()}
    saved = {}
    controller.save = lambda name, value: saved.update({name: value})
    controller.reconcile_daily(rows)
    require(saved["daily-usage-before.json"]["used_seconds"] >= 0, "daily use missing")
    for vm, row in rows.items():
        later = {name: (datetime.fromisoformat(value) + timedelta(seconds=1)).isoformat()
                 for name, value in row.items()}
        try:
            controller.reconcile_daily({**rows, vm: later})
        except RuntimeError as error:
            require(str(error) == "unexpected VM session; reconcile ledger",
                    "unrecorded start refused for another reason")
        else:
            raise RuntimeError("unrecorded VM start was accepted")


def retained_sql(controller, bundle: Path, origin: dict, live_steps: int = 3) -> None:
    """The transferred SQL must describe every attempt the history database still holds.

    The outside records list the attempts independently of the SQL. On 24 December
    2026 a bundle named two of them outside and only one in its SQL, and the paid
    audit refused it.
    """
    statements, profile = controller.history_sql, controller.PROFILE
    prior = json.loads((bundle / "interrupted-input.json").read_text())
    older = json.loads((bundle / OLDER_HISTORIES).read_text())
    retained = [*older, prior["history"]]
    match_heads(retained, [*profile["older_retired_witnesses"], profile["retired_witness"]])
    require(controller.retained_histories() == retained,
            "live steps do not describe every retained attempt")
    source = (bundle / "cloud.py").read_text()
    require(source.count("previous=retained_histories()") == live_steps
            and "previous=retired_history()" not in source,
            "a live step describes only the newest retained attempt")

    # Check the bytes that will actually be transferred to the history host, not
    # just the outer tarball hashes recorded by the staging script.
    with tarfile.open(bundle / "history.tgz", "r:gz") as archive:
        actual = {name: archive.extractfile(name).read().decode() for name in (
            "history.sh", "audit-aligned.sql", "audit-retired.sql", "retired-evidence.sql",
            "retire.sql")}
    store = profile["identity"]["installation"]["store_id"]
    pin = statements.selection(prior["ready"], prior["approval_sha256"])
    expected = {
        "audit-retired.sql": statements.retired_audit_sql(
            actual["audit-aligned.sql"], retained, store),
        "retired-evidence.sql": statements.retired_evidence_sql(
            pin, store, int(origin["installation"]["database_oid"]),
            origin["database_system_identifier"], previous=older),
        "retire.sql": statements.retire_sql(previous=retained),
    }
    for name, text in expected.items():
        require(actual[name] == text, "transferred history SQL differs: " + name)


def packaged(bundle: Path) -> dict:
    """Verify the inventory, the missing approval and the packaged guest."""
    receipt = json.loads((bundle / "bundle-receipt.json").read_text())
    assert receipt["runtime_revision"] == PINS.revision
    assert receipt["paid_start_authorized"] is False
    assert receipt["live_acceptance"] is False
    for name, expected in receipt["sha256"].items():
        assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == expected
    assert not (bundle / "approval.json").exists()
    assert not (bundle / "start-intent").exists()
    with tempfile.TemporaryDirectory() as name:
        guest = Path(name)
        with tarfile.open(bundle / "execution.tgz", "r:gz") as archive:
            members = [item for item in archive.getmembers()
                       if item.name in ("app.sh", "runtime-release")
                       or item.name.startswith("source/")]
            archive.extractall(guest, members=members, filter="data")
        guest_accepts(guest)
    return receipt


def load(bundle: Path):
    spec = importlib.util.spec_from_file_location("ciq_successor_controller", bundle / "cloud.py")
    assert spec is not None and spec.loader is not None
    controller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controller)
    return controller


def approval_gate(controller) -> None:
    """Without a current approval nothing may reach the cloud."""
    def no_cloud(*args, **kwargs):
        raise AssertionError("unexpected cloud command")

    controller.gc = no_cloud
    try:
        controller.test_window()
    except RuntimeError as error:
        assert str(error) == "explicit current bounded GCP approval missing"
    else:
        raise AssertionError("missing approval was accepted")


def outside_inventory(controller) -> None:
    """Every retained outside record must be present and unchanged, and nothing else."""
    profile = controller.PROFILE
    diagnostic = profile["previous_diagnostic"]
    older = profile["older_retired_witnesses"]
    retained = profile["retired_witness"]
    diagnostic_item = {
        "name": diagnostic["key"],
        "generation": diagnostic["generation"],
        "metageneration": diagnostic["metageneration"],
        "metadata": {"checkpoint": older[0]["metadata"]["checkpoint"]},
    }
    items = [diagnostic_item, *older, retained]
    controller.gcp_request = lambda *args, **kwargs: (200, {"items": items})
    controller.empty_or_denied("offline")
    items.append({"name": "unexpected"})
    try:
        controller.empty_or_denied("offline")
    except RuntimeError as error:
        assert str(error) == "unexpected live object before enrollment"
    else:
        raise AssertionError("unknown witness was accepted")
    items.pop()
    items[-1] = {**retained, "generation": "999999999"}
    try:
        controller.empty_or_denied("offline")
    except RuntimeError as error:
        assert str(error) == "retired outside head changed"
    else:
        raise AssertionError("changed retained witness was accepted")
    items[-1] = retained
    for index, head in enumerate(older, 1):
        items[index] = {**head, "generation": "999999999"}
        try:
            controller.empty_or_denied("offline")
        except RuntimeError as error:
            assert str(error) == "older retired outside head changed"
        else:
            raise AssertionError("changed older witness was accepted")
        items[index] = head


def check(bundle: Path) -> None:
    receipt = packaged(bundle)
    require(receipt["helper_revision"] == HELPER_REVISION
            and receipt["offline_ci"] == HELPER_RUN, "guest helpers are not the rehearsed ones")
    controller = load(bundle)
    identity = json.loads((controller.FIRST / "host-acceptance-private.json").read_text())
    retained_sql(controller, bundle, alignment.receipt(identity))
    approval_gate(controller)
    daily_ledger(controller, bundle)
    outside_inventory(controller)
    print("PASS: guest accepts the packaged release, transfer bytes, approval gate, "
          "daily ledger with preview sessions, and denied-head inventory")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    check(args.bundle.resolve())


if __name__ == "__main__":
    main()
