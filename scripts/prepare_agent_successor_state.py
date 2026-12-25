"""Seal the latest private, retired GCP evidence for a successor offline test.

This script does not contact GCP, grant an identity, start a VM, or authorize spend.
The output contains private synthetic history and stays under ignored output/.
"""

import argparse
import base64
import hashlib
import json
import os
import sys
from pathlib import Path

from scripts.agent_retained_state import steps_ahead
from scripts.verify_agent_acceptance_artifacts import RESERVATION_FIX, pinned_source, verify


def require(ok, label):
    if not ok:
        raise RuntimeError(label)


def read(path):
    return json.loads(path.read_text())


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def seal(artifacts, previous, evidence, output):
    require(not output.exists(), "successor output already exists")
    require((evidence / "start-intent").exists(),
            "latest evidence window lacks start receipt")
    with pinned_source(artifacts, RESERVATION_FIX):
        release = verify(artifacts, RESERVATION_FIX)

    prior_receipt = (previous / "bundle-receipt.json").read_bytes()
    for name, sha in json.loads(prior_receipt)["sha256"].items():
        require(digest((previous / name).read_bytes()) == sha,
                "prior private bundle changed")
    prior_input = read(evidence / "prior-input.json")
    require(digest(prior_receipt) == prior_input["prior_bundle_sha256"],
            "latest evidence does not descend from prior bundle")
    summary = read(evidence / "evidence-summary.json")
    history = read(evidence / "history-evidence.json")
    execution = read(evidence / "execution-evidence.json")
    ready = read(evidence / "ready-fixture.json")
    selection = read(evidence / "selection.json")
    outside = read(evidence / "outside-denied.json")
    session = read(evidence / "session-result.json")
    profile = read(previous / "profile.json")

    # Use the previously sealed operator package solely to validate the retired
    # evidence. The runtime itself is separately verified from the new pin above.
    sys.path.insert(0, str(previous / "operator-source"))
    from ciq_api.agent_history_witness import WitnessHead
    from ciq_api.agent_single_call_recovery import (
        assess_single_call_history,
        retain_single_call_history,
    )

    from scripts import agent_gcp_full_history as sql

    store = profile["identity"]["installation"]["store_id"]
    pin = sql.selection(ready, prior_input["approval_sha256"])
    sql.retired_guard(history, store)
    require(history["attempt"]["pin"] == pin.canonical(),
            "retired SQL attempt differs from selected original")
    require(selection["store"] == store and selection["pin_sha256"] == ready["pin_sha256"]
            and selection["pin"] == ready["pin"], "outside selection differs")
    head = WitnessHead.parse(json.loads(outside["metadata"]["checkpoint"]))
    checkpoint = history["checkpoint"]
    require(head.store_id.hex == store.replace("-", "")
            and head.pin_sha256 == ready["pin_sha256"], "outside denial differs")
    ahead = steps_ahead(history, outside)
    # The collector only reports what it saw; whether that is safe is decided above.
    require(summary["fenced"] is True and summary["consent"] is False
            and summary["cursor_matches"] is (ahead == 0)
            and summary["sql_sequence"] == checkpoint["sequence"]
            and summary["local_assessment"] == "quarantined"
            and summary["outside_denied_sequence"] == head.sequence,
            "latest evidence summary differs")
    image = base64.b64decode(execution["journal_image"], validate=True)
    require(len(image) <= 262144 and execution["runtime_sha256"] == prior_input["runtime_sha256"]
            and retain_single_call_history(image, pin) == ready["record"].encode()
            and assess_single_call_history(
                image, pin=pin, retained=history["records"][-1]["raw"].encode(),
                retained_sha256=history["records"][-1]["sha256"],
            ).outcome == "quarantined", "retained execution journal differs")
    require(set(session["sessions"]) == {"ciq-private-test", "ciq-history-test"},
            "latest stopped session is incomplete")

    output.mkdir(mode=0o700, parents=True)
    private = ("history-evidence.json", "execution-evidence.json", "ready-fixture.json",
               "selection.json", "outside-denied.json", "session-result.json",
               "evidence-summary.json", "prior-input.json")
    hashes = {}
    for name in private:
        target = output / name
        with target.open("xb") as stream:
            stream.write((evidence / name).read_bytes())
        hashes[name] = digest(target.read_bytes())
    new_profile = {**profile, "retired_witness": outside}
    with (output / "profile.json").open("x") as stream:
        json.dump(new_profile, stream, sort_keys=True)
        stream.write("\n")
    hashes["profile.json"] = digest((output / "profile.json").read_bytes())
    input_record = {
        "approval_sha256": prior_input["approval_sha256"],
        "history": history, "journal_sha256": digest(image),
        "prior_bundle_sha256": digest(prior_receipt), "ready": ready,
        "runtime_sha256": execution["runtime_sha256"], "selection": selection,
    }
    with (output / "interrupted-input.json").open("x") as stream:
        json.dump(input_record, stream, sort_keys=True)
        stream.write("\n")
    hashes["interrupted-input.json"] = digest((output / "interrupted-input.json").read_bytes())
    manifest = {
        "schema": "ciq-agent-successor-state-v1",
        "release_revision": release["revision"],
        "retired_sequence": checkpoint["sequence"],
        "outside_denied_sequence": head.sequence,
        "retired_records": len(history["records"]),
        "outside_denied": True,
        "latest_session_sha256": hashes["session-result.json"],
        "private_sha256": hashes,
        "paid_start_authorized": False,
        "live_acceptance": False,
    }
    with (output / "sealed-state.json").open("x") as stream:
        json.dump(manifest, stream, indent=2, sort_keys=True)
        stream.write("\n")
    print(json.dumps({k: v for k, v in manifest.items() if k != "private_sha256"},
                     sort_keys=True))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--previous", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    seal(args.artifacts, args.previous, args.evidence, args.output)


if __name__ == "__main__":
    main()
