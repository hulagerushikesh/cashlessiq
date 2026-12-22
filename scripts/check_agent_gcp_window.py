"""Read-only gate for the next installed-agent GCP rehearsal.

No instance start, IAM change, storage write, or approval is performed here.
The latest stopped session receipt must match GCE's last start/stop timestamps.
"""

import argparse
import json
import subprocess
from datetime import datetime
from pathlib import Path

from scripts.verify_agent_acceptance_artifacts import SOURCE_CLOSE_FIX, pinned_source, verify

PROJECT = "cashlessiq-dev-rush"
ZONE = "us-central1-a"
HOSTS = {
    "ciq-private-test": ("5303916470462691972", "e2-small", "10.42.0.2"),
    "ciq-history-test": ("6438181079538975246", "e2-micro", "10.42.0.3"),
}


def require(ok: bool, label: str) -> None:
    if not ok:
        raise RuntimeError(label)


def inspect_host(name: str, row: dict, session: dict) -> dict:
    identity, machine, private_ip = HOSTS[name]
    schedule = row["scheduling"]
    nic, = row["networkInterfaces"]
    disk, = row["disks"]
    require(row["status"] == "TERMINATED", name + " is running")
    require(str(row["id"]) == identity, name + " instance identity changed")
    require(row["machineType"].endswith("/" + machine), name + " machine changed")
    require(nic["networkIP"] == private_ip
            and nic["subnetwork"].endswith("/ciq-preview-us-central1"),
            name + " private network changed")
    require(disk["source"].endswith("/" + name), name + " disk changed")
    require(schedule.get("instanceTerminationAction") == "STOP"
            and str(schedule["maxRunDuration"]["seconds"]) == "1800"
            and schedule.get("automaticRestart") is False,
            name + " STOP backstop changed")
    require(not any(config.get("natIP") for config in nic.get("accessConfigs", [])),
            name + " retains external IP")
    if name == "ciq-history-test":
        require(not nic.get("accessConfigs") and not row.get("serviceAccounts"),
                "history host gained public IP or attached identity")
    start = datetime.fromisoformat(row["lastStartTimestamp"])
    stop = datetime.fromisoformat(row["lastStopTimestamp"])
    previous_start = datetime.fromisoformat(session["start"])
    previous_stop = datetime.fromisoformat(session["stop"])
    require(start == previous_start and stop == previous_stop,
            name + " has an unrecorded later start or stop")
    require(start < stop and abs((stop - start).total_seconds() - session["seconds"]) < .002,
            name + " session duration differs")
    return {"status": "TERMINATED", "machine": machine,
            "last_session_seconds": session["seconds"], "stop_backstop_seconds": 1800}


def describe(*parts: str) -> dict:
    command = ["gcloud", *parts, "--project=" + PROJECT, "--format=json"]
    return json.loads(subprocess.check_output(command, timeout=25))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--artifacts", type=Path, required=True)
    parser.add_argument("--last-session", type=Path, required=True)
    args = parser.parse_args()
    with pinned_source(args.artifacts, SOURCE_CLOSE_FIX):
        verify(args.artifacts, SOURCE_CLOSE_FIX)
    receipt = json.loads(args.last_session.read_text())
    require(set(receipt["sessions"]) == set(HOSTS), "incomplete latest session receipt")
    result = {}
    for name in HOSTS:
        row = describe("compute", "instances", "describe", name, "--zone=" + ZONE)
        result[name] = inspect_host(name, row, receipt["sessions"][name])
    firewall = describe("compute", "firewall-rules", "describe",
                        "ciq-history-sql-coordinator")
    require(firewall.get("disabled") is True
            and firewall.get("direction") == "INGRESS"
            and firewall.get("sourceRanges") == ["10.42.0.2/32"]
            and firewall.get("targetTags") == ["ciq-history-test"]
            and firewall.get("allowed") == [{"IPProtocol": "tcp", "ports": ["5432"]}],
            "history SQL ingress is not in the reviewed denied state")
    print(json.dumps({"project": PROJECT, "release": "source-close-fix",
                      "result": result, "paid_start_authorized": False}, sort_keys=True))


if __name__ == "__main__":
    main()
