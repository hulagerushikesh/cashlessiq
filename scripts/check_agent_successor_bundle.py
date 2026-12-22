"""Rehearse the private successor controller without cloud access or paid starts."""

import argparse
import hashlib
import importlib.util
import json
import tarfile
from pathlib import Path

from scripts import prepare_agent_history_alignment as alignment
from scripts.verify_agent_acceptance_artifacts import SOURCE_CLOSE_FIX


def check(bundle: Path) -> None:
    receipt = json.loads((bundle / "bundle-receipt.json").read_text())
    assert receipt["runtime_revision"] == SOURCE_CLOSE_FIX.revision
    assert receipt["paid_start_authorized"] is False
    assert receipt["live_acceptance"] is False
    for name, expected in receipt["sha256"].items():
        assert hashlib.sha256((bundle / name).read_bytes()).hexdigest() == expected
    assert not (bundle / "approval.json").exists()
    assert not (bundle / "start-intent").exists()

    spec = importlib.util.spec_from_file_location("ciq_successor_controller", bundle / "cloud.py")
    assert spec is not None and spec.loader is not None
    controller = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(controller)

    # Check the bytes that will actually be transferred to the guests, not
    # just the outer tarball hashes recorded by the staging script.
    with tarfile.open(bundle / "execution.tgz", "r:gz") as archive:
        assert archive.extractfile("runtime-release").read() == b"source-close-fix\n"
        assert archive.extractfile("app.sh") is not None
    with tarfile.open(bundle / "history.tgz", "r:gz") as archive:
        actual_sql = archive.extractfile("retired-evidence.sql").read()
        assert archive.extractfile("history.sh") is not None
    prior = json.loads((bundle / "interrupted-input.json").read_text())
    pin = controller.history_sql.selection(prior["ready"], prior["approval_sha256"])
    identity = json.loads((controller.FIRST / "host-acceptance-private.json").read_text())
    origin = alignment.receipt(identity)
    expected_sql = controller.history_sql.retired_evidence_sql(
        pin,
        controller.PROFILE["identity"]["installation"]["store_id"],
        int(origin["installation"]["database_oid"]),
        origin["database_system_identifier"],
    ).encode()
    assert actual_sql == expected_sql

    def no_cloud(*args, **kwargs):
        raise AssertionError("unexpected cloud command")

    controller.gc = no_cloud
    try:
        controller.test_window()
    except RuntimeError as error:
        assert str(error) == "explicit current bounded GCP approval missing"
    else:
        raise AssertionError("missing approval was accepted")

    latest = json.loads(
        (bundle.parent / "20261218-followup-evidence" / "session-result.json").read_text()
    )["sessions"]
    rows = {
        vm: {"lastStartTimestamp": item["start"], "lastStopTimestamp": item["stop"]}
        for vm, item in latest.items()
    }
    saved = {}
    controller.save = lambda name, value: saved.update({name: value})
    controller.reconcile_daily(rows)
    assert saved["daily-usage-before.json"]["used_seconds"] >= 0

    profile = controller.PROFILE
    diagnostic = profile["previous_diagnostic"]
    older = profile["older_retired_witness"]
    retained = profile["retired_witness"]
    diagnostic_item = {
        "name": diagnostic["key"],
        "generation": diagnostic["generation"],
        "metageneration": diagnostic["metageneration"],
        "metadata": {"checkpoint": older["metadata"]["checkpoint"]},
    }
    items = [diagnostic_item, older, retained]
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
    items[2] = {**retained, "generation": "999999999"}
    try:
        controller.empty_or_denied("offline")
    except RuntimeError as error:
        assert str(error) == "retired outside head changed"
    else:
        raise AssertionError("changed retained witness was accepted")
    items[2] = retained
    items[1] = {**older, "generation": "999999999"}
    try:
        controller.empty_or_denied("offline")
    except RuntimeError as error:
        assert str(error) == "older retired outside head changed"
    else:
        raise AssertionError("changed older witness was accepted")
    print("PASS: transfer bytes, approval gate, daily ledger, and denied-head inventory")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    args = parser.parse_args()
    check(args.bundle.resolve())


if __name__ == "__main__":
    main()
