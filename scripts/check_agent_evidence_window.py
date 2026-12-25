"""Rehearse the private read-only collection session against a pretend cloud.

Run this file directly, not as a module: the staged controller must load its own
sealed `scripts` package. Each case runs the real staged controller, with only the
`gcloud` process, the storage request, and the watchdog process replaced. Nothing
contacts GCP, and the staged folder and the sessions it reads are not written to.
"""

import argparse
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
RUN_FILES = ("approval.json", "start-intent", "detached-intent.json", "session-result.json")
UNUSED_EPOCH = "0" * 64


def require(value, label):
    if not value:
        raise RuntimeError(label)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def older_heads(profile):
    """Every denied outside record before the last one; early sessions kept only one."""
    several = profile.get("older_retired_witnesses")
    return [profile["older_retired_witness"]] if several is None else several


class Cloud:
    """Two stopped machines, one bucket and the policies the controller compares."""

    def __init__(self, base, ahead):
        self.base, self.calls, self.running = base, [], False
        self.previous = base.parent / json.loads((base / "rehearsal.json").read_text())
        self.ready = json.loads((base / "ready-fixture.json").read_text())
        self.outside = json.loads((base / "outside-denied.json").read_text())
        self.ahead, self.sessions, self.failures = ahead, {}, {}
        stopped = json.loads((self.previous / "stopped-vms.json").read_text())
        self.rows = stopped
        self.newest = datetime.now(UTC) - timedelta(minutes=4)

    def attach(self, module):
        self.m = module.m
        self.m.gc = self.gc
        self.m.gcp_request = self.request
        self.m.ctoken = lambda: "rehearsal"
        # Signals and the second process belong to the live run only.
        module.subprocess = type("Processes", (), {
            "Popen": lambda *a, **k: type("Child", (), {"terminate": lambda s: None})(),
            "DEVNULL": subprocess.DEVNULL})
        module.signal = type("Signals", (), {
            "SIGALRM": signal.SIGALRM, "signal": lambda *a: None,
            "alarm": lambda seconds: self.calls.append(("alarm", seconds))})

    def history(self):
        """What the read-only query returns for the newest retained attempt."""
        used = json.loads((self.previous / "interrupted-input.json").read_text())["history"]
        head = json.loads(self.outside["metadata"]["checkpoint"])
        pin = json.loads(self.ready["pin"])
        return {**used, "attempt": {
            **used["attempt"], "pin": self.ready["pin"], "operation_id": pin["operation_id"],
            "head_sha256": self.ready["ready_sha256"], "sequence": 1, "fenced": True,
        }, "records": [{"operation_id": pin["operation_id"], "raw": self.ready["record"],
                        "sequence": 1, "sha256": self.ready["ready_sha256"]}],
            "checkpoint": {**used["checkpoint"], "sequence": head["sequence"] + self.ahead,
                           "epoch": UNUSED_EPOCH if self.ahead else head["epoch"]}}

    def execution(self):
        from ciq_api.agent_single_call_journal import _SCHEMA
        with contextlib.closing(sqlite3.connect(":memory:")) as db:
            db.executescript(_SCHEMA)
            db.execute("INSERT INTO single_call VALUES(1,?,'ready',NULL,NULL,NULL,NULL)",
                       (self.ready["pin"],))
            db.commit()
            image = db.serialize()
        prior = json.loads((self.base / "prior-input.json").read_text())
        return {"container": None, "identities": [], "runtime_empty": False,
                "journal_image": base64.b64encode(image).decode(),
                "runtime_sha256": prior["runtime_sha256"]}

    def request(self, host, path, token, body=None):
        require(host == "storage.googleapis.com" and body is None, "unexpected storage write")
        if "?maxResults=" in path:
            profile = self.m.PROFILE
            diagnostic = {**self.outside, "name": profile["previous_diagnostic"]["key"],
                          **{key: profile["previous_diagnostic"][key]
                             for key in ("generation", "metageneration")}}
            return 200, {"items": [diagnostic, *older_heads(profile),
                                   profile["retired_witness"], self.outside]}
        return 200, self.outside

    def readback(self, vm):
        row = json.loads(json.dumps(self.rows[vm]))
        if vm in self.sessions:
            start, stop = self.sessions[vm]
            row |= {"lastStartTimestamp": start, "lastStopTimestamp": stop}
        row["status"] = "RUNNING" if self.running else "TERMINATED"
        return row

    def gc(self, *args, data=None, timeout=18, ok=(0,)):
        words = tuple(word for word in args if not word.startswith("--"))
        self.calls.append(words)
        done = lambda value, code=0: subprocess.CompletedProcess(  # noqa: E731
            args, code, value if isinstance(value, bytes) else json.dumps(value).encode(), b"")
        m = self.m
        if words[:3] == ("compute", "instances", "describe"):
            return done(self.readback(words[3]))
        if words[:3] == ("compute", "instances", "start"):
            require(set(words[3:]) == set(m.FIXED), "unexpected machine start")
            self.running = True
            for vm in m.FIXED:
                self.sessions[vm] = (self.newest.isoformat(),
                                     (self.newest + timedelta(minutes=3)).isoformat())
            return done(b"")
        if words[:3] == ("compute", "instances", "stop"):
            require(set(words[3:]) == set(m.FIXED), "a machine was left out of the stop")
            self.running = False
            return done(b"")
        if words[:3] == ("compute", "disks", "describe"):
            return done({"id": m.FIXED[words[3]][3], "type": "zones/x/pd-standard"})
        if words[:3] == ("compute", "firewall-rules", "describe"):
            return done({"disabled": True, "direction": "INGRESS", "network": "x/ciq-preview",
                         "sourceRanges": ["10.42.0.2/32"], "targetTags": ["ciq-history-test"],
                         "allowed": [{"IPProtocol": "tcp", "ports": ["5432"]}]})
        for prefix, path in (
            (("storage", "buckets", "get-iam-policy"), self.previous / "original-bucket.json"),
            (("iam", "service-accounts", "get-iam-policy"),
             self.previous / "original-witness.json"),
            (("projects", "get-iam-policy"), m.FIRST / "project-iam-after.json"),
        ):
            if words[:len(prefix)] == prefix:
                return done(path.read_bytes())
        if words[:2] == ("compute", "ssh"):
            return self.guest(words[2], next(a for a in args if a.startswith("--command=")),
                              data, done)
        raise RuntimeError("unexpected cloud command: " + " ".join(words[:4]))

    def guest(self, vm, command, data, done):
        require(self.running, "guest reached while its machine was off")
        self.calls.append(("guest", vm, command))
        for text, code in self.failures.items():
            if text in command:
                return done(b"", code)
        if command.endswith("history-evidence.sh"):
            return done(self.history())
        if command.endswith("- inspect"):
            require(data == (self.base / "agent_test_interrupted_fixture.py").read_bytes(),
                    "another journal inspector was sent")
            return done(self.execution())
        return done({"rehearsal": True} if "python3 -B - '" in command else b"")


def sandbox(folder, root):
    """Copy the staged session; everything it only reads is a link to the original."""
    sessions = root / "output/agent-auth-live"
    sessions.mkdir(parents=True)
    for item in folder.parent.iterdir():
        if item.name != folder.name:
            (sessions / item.name).symlink_to(item)
    for name in ("agent-history-setup", "gcp-preview"):
        (root / "output" / name).symlink_to(folder.parents[1] / name)
    base = sessions / folder.name
    shutil.copytree(folder, base)
    return base


def approve(base, day):
    (base / "approval.json").write_text(json.dumps({
        "owner_approved": True, "date": day.isoformat(), "max_seconds_per_vm": 1800,
        "max_starts_per_vm": 1, "estimated_usage_usd": 0.01,
        "scope": "read-only latest retained synthetic evidence capture"}))


def run(folder, previous, change=lambda base, cloud: None, *, ahead=0, day=0, approved=True):
    """Run the staged controller once; return its folder, its calls and any refusal."""
    holder = tempfile.TemporaryDirectory(prefix="ciq-evidence-rehearsal-")
    base = sandbox(folder, Path(holder.name).resolve())
    (base / "rehearsal.json").write_text(json.dumps(previous))
    if approved:
        approve(base, datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=day))
    cloud = Cloud(base, ahead)
    sys.modules.pop("agent_retained_state", None)
    paths = list(sys.path)
    refusal = None
    output = io.StringIO()
    try:
        with contextlib.redirect_stdout(output):
            spec = importlib.util.spec_from_file_location("staged_collector", base / "cloud.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            cloud.attach(module)
            change(base, cloud)
            module.test()
    except Exception as error:  # Every refusal is compared by its own words below.
        refusal = str(error)
    finally:
        sys.path[:] = paths
    started = ("compute", "instances", "start") in [call[:3] for call in cloud.calls]
    if started:
        kinds = [call[:3] for call in cloud.calls]
        last_start = max(i for i, k in enumerate(kinds) if k == ("compute", "instances", "start"))
        require(kinds.count(("compute", "instances", "start")) == 1
                and ("compute", "instances", "stop") in kinds[last_start:]
                and not cloud.running, "machines were not stopped")
    return holder, base, cloud, refusal, started


def changed_input(base, cloud):
    path = base / "history-evidence.sql"
    path.write_text(path.read_text() + "--\n")


def unknown_start(base, cloud):
    row = cloud.rows["ciq-private-test"]
    for key in ("lastStartTimestamp", "lastStopTimestamp"):
        row[key] = (datetime.fromisoformat(row[key]) + timedelta(seconds=1)).isoformat()


def changed_outside(base, cloud):
    cloud.outside = {**cloud.outside, "generation": "1"}


def refused(text):
    def change(base, cloud):
        cloud.failures[text] = 1
    return change


def already_used(base, cloud):
    (base / "start-intent").touch()


def other_runtime(base, cloud):
    inspected = cloud.execution
    cloud.execution = lambda: {**inspected(), "runtime_sha256": "0" * 64}


REFUSALS = (
    ("no approval", {"approved": False}, "fresh evidence window approval missing", False),
    ("yesterday's approval", {"day": -1}, "fresh evidence window approval differs", False),
    ("changed sealed input", {"change": changed_input}, "evidence input hash changed", False),
    ("second use", {"change": already_used}, "evidence window already used", False),
    ("unrecorded start", {"change": unknown_start},
     "unexpected VM session; reconcile ledger", False),
    ("changed outside record", {"change": changed_outside},
     "retained outside denial differs", False),
    ("database refuses", {"change": refused("history-evidence.sh")},
     "retired socket history evidence refused", True),
    ("journal inspector refuses", {"change": refused("- inspect")},
     "execution evidence inspection refused", True),
    ("another runtime", {"change": other_runtime},
     "execution runtime inventory differs", True),
    ("rolled back database", {"ahead": -1}, "retained attempt and outside record: "
     "database is behind, which means a rollback", True),
)


def seal(artifacts, previous, base, output):
    """The next offline step must accept exactly what this session would collect."""
    done = subprocess.run(
        [sys.executable, "-B", "-m", "scripts.prepare_agent_successor_state",
         "--artifacts", str(artifacts), "--previous", str(previous),
         "--evidence", str(base), "--output", str(output)],
        cwd=ROOT, capture_output=True, text=True, timeout=300)
    require(done.returncode == 0, "sealer refused the rehearsed collection: "
            + (done.stderr.strip().splitlines() or ["no reason"])[-1])


def check(folder, artifacts):
    folder = folder.resolve(strict=True)
    require(not any((folder / name).exists() for name in RUN_FILES),
            "this session was approved or used")
    receipt = json.loads((folder / "bundle-receipt.json").read_text())
    require(receipt["paid_start_authorized"] is False
            and {item.name for item in folder.iterdir()}
            == {*receipt["sha256"], "bundle-receipt.json"}, "unsealed file in the session")
    for name, expected in receipt["sha256"].items():
        require(digest((folder / name).read_bytes()) == expected, "sealed file changed")
    source = (folder / "cloud.py").read_text()
    previous = source.split("PRIOR=BASE.parent/'", 1)[1].split("'", 1)[0]

    for ahead in (0, 2):
        holder, base, _, refusal, started = run(folder, previous, ahead=ahead)
        with holder:
            require(refusal is None and started, f"rehearsed collection refused: {refusal}")
            summary = json.loads((base / "evidence-summary.json").read_text())
            require(summary["cursor_matches"] is (ahead == 0)
                    and summary["local_assessment"] == "quarantined", "summary differs")
            seal(artifacts.resolve(strict=True), folder.parent / previous, base,
                 base.parent / "rehearsed-state")
            print(f"PASS: collected and sealed with the database {ahead} steps ahead")
    for label, options, expected, starts in REFUSALS:
        holder, _, _, refusal, started = run(folder, previous, **options)
        with holder:
            require(refusal is not None and expected in refusal and started is starts,
                    f"{label}: got {refusal!r}, started={started}")
            print(f"PASS: refused {label}; " + ("both machines stopped" if starts
                                                else "no machine started"))


def main():
    sys.dont_write_bytecode = True
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--window", type=Path, required=True)
    parser.add_argument("--artifacts", type=Path, required=True)
    options = parser.parse_args()
    check(options.window, options.artifacts)
    print("PASS: evidence window rehearsed offline; no start is authorized")


if __name__ == "__main__":
    main()
