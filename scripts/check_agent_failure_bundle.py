"""Rehearse the private failure-probe controller offline, without cloud access."""

import argparse
import ast
import json
import tarfile
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

from scripts import prepare_agent_history_alignment as alignment
from scripts.check_agent_successor_bundle import (
    approval_gate,
    daily_ledger,
    load,
    outside_inventory,
    packaged,
    require,
    retained_sql,
)
from scripts.prepare_agent_failure_bundle import (
    HELPER_REVISION,
    HELPER_RUN,
    UNAUTHORISED,
    WRITERS,
)

INPUTS = ("interrupted-input.json", "older-retired-histories.json")
GUEST_FILES = {"probe.py", "invoke.py", "unit.example", "history-ca.crt", "profile.json"}


def guest_files(bundle: Path) -> None:
    """The probe directory is complete and carries no outside record or credential."""
    with tarfile.open(bundle / "execution.tgz", "r:gz") as archive:
        packed = {item.name.removeprefix("failure/"): archive.extractfile(item).read()
                  for item in archive.getmembers()
                  if item.isfile() and item.name.startswith("failure/")}
        unit = archive.extractfile("unit.example").read()
        script = archive.extractfile("app.sh").read().decode()
    require(set(packed) == GUEST_FILES, "packaged probe files differ")
    require(packed["unit.example"] == unit, "probe does not use the reviewed unit")
    require("\nprobe-refusals|probe-expiries)\n" in script, "guest script cannot probe")
    for name in ("probe", "invoke"):
        source = Path(__file__).with_name(f"agent_gcp_failure_{name}.py").read_bytes()
        require(packed[name + ".py"] == source, "packaged probe differs from this checkout")
        ast.parse(source)
    private, profile = (json.loads(raw) for raw in (
        (bundle / "profile.json").read_bytes(), packed["profile.json"]))
    require(set(profile) == {"identity", "hostname", "history_ip", "port", "bucket", "pin",
                             "missing_pin", "witness", "unauthorised", "ca_sha256"}
            and all(profile[key] == private[key] for key in (
                "identity", "hostname", "history_ip", "bucket", "witness", "ca_sha256"))
            and private["retired_witness"]["name"].endswith(f"/{profile['pin']}.json")
            and profile["missing_pin"] not in json.dumps(private)
            and profile["unauthorised"] == UNAUTHORISED != profile["witness"],
            "packaged probe profile differs")


def session(controller, bundle: Path, codes: tuple = (0, 0)) -> list:
    """Run the packaged session through the packaged controller against stand-ins."""
    events, retained = [], controller.PROFILE["retired_witness"]
    names = [head["name"] for head in controller.PROFILE["older_retired_witnesses"]]

    def ssh(vm, command, *, data=None, timeout=28, ok=(0,)):
        action = command.rsplit(" ", 1)[1]
        events.append((vm, action))
        if action in ("probe-refusals", "probe-expiries"):
            code = codes[action == "probe-expiries"]
            line = f"{'FAIL' if code else 'PASS'}: each other's channel (Google [401])\n"
            return CompletedProcess([], code, line.encode(), b"")
        return CompletedProcess([], 0, {
            "arm": b"PASS: exact short-lived synthetic SQL credentials armed\n",
            "disarm": b"t\n"}.get(action, b"PASS: open\n"), b"")

    def request(host, path, token, body=None):
        if body is not None:
            seconds = int(body["lifetime"].removesuffix("s")) - 1
            expiry = datetime.now(UTC) + timedelta(seconds=seconds)
            return 200, {"accessToken": "synthetic",
                         "expireTime": expiry.strftime("%Y-%m-%dT%H:%M:%SZ")}
        if path == controller.head_path(retained["name"]):
            return 200, retained
        require(path in map(controller.head_path, names), "unexpected Google request")
        return 403, {}

    with tempfile.TemporaryDirectory() as name:
        controller.BASE = Path(name)
        for item in INPUTS:
            (controller.BASE / item).write_bytes((bundle / item).read_bytes())
        controller.ssh, controller.gcp_request = ssh, request
        controller.ctoken, controller.say = lambda: "synthetic", lambda line: None
        controller.stage_scope = lambda selection: events.append("scope")
        controller.fire = lambda enabled: events.append(enabled)
        controller.failure_session.sleep = lambda seconds: None
        try:
            controller.failure_session.journey(SimpleNamespace(**vars(controller)))
        except RuntimeError as error:
            require(any(codes) and str(error).startswith("failure probe reported a finding"),
                    "session stopped: " + str(error))
        else:
            require(not any(codes), "a reported finding was accepted")
        receipt = json.loads(
            (controller.BASE / f"{controller.APP}-probe-refusals.json").read_text())
        require(len(receipt["markers"]) == 1, "receipt dropped a probe line")
    return events


def check(bundle: Path) -> None:
    receipt = packaged(bundle)
    require(receipt["helper_revision"] == HELPER_REVISION
            and receipt["offline_ci"] == HELPER_RUN, "guest helpers are not the rehearsed ones")
    guest_files(bundle)
    source = (bundle / "cloud.py").read_text()
    require(not any(name in source for name in WRITERS), "controller can still write outside")
    controller = load(bundle)
    identity = json.loads((controller.FIRST / "host-acceptance-private.json").read_text())
    # The live steps are in the packaged session code, not in the controller itself.
    retained_sql(controller, bundle, alignment.receipt(identity), live_steps=0)
    packaged_session = bundle / "operator-source/scripts/agent_gcp_failure_session.py"
    require(Path(controller.failure_session.__file__).resolve() == packaged_session.resolve()
            and packaged_session.read_text().count("previous=ctl.retained_histories()") == 2,
            "session code does not cover every retained attempt")
    approval_gate(controller)
    daily_ledger(controller, bundle)
    outside_inventory(controller)
    app, history = controller.APP, controller.HISTORY
    expected = ["scope", (history, "open"), True,
                (history, "arm"), (app, "probe-refusals"), (history, "disarm"),
                (history, "arm"), (app, "probe-expiries"), (history, "disarm"), False]
    for codes in ((0, 0), (1, 0)):
        # A fresh controller each time: the checks above replaced some of its functions.
        require(session(load(bundle), bundle, codes) == expected, "live step order differs")
    print("PASS: guest accepts the packaged release and probe, transfer bytes, approval gate, "
          "daily ledger, denied-head inventory, and the whole session order")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    check(parser.parse_args().bundle.resolve())


if __name__ == "__main__":
    main()
