"""Run one failure-probe phase as a reviewed, bounded transient PID 1 unit.

Standalone. The private input passes from this process's standard input to the unit;
it is never written, logged or placed in an argument. The unit keeps every limit of
the reviewed single-attempt template.
"""

import subprocess
import sys
from pathlib import Path
from uuid import uuid4

BASE = Path("/run/ciq-failure-live")
PYTHON = "/opt/cashlessiq-agent/venv/bin/python"
REPLACED = {"ExecStart", "StandardInput", "StandardOutput", "StandardError"}


def properties(template):
    answer = []
    for line in template.split("[Service]\n", 1)[1].splitlines():
        if line and not line.startswith("#") and line.split("=", 1)[0] not in REPLACED:
            answer += ["--property", line]
    return answer


def launch(phase, extra=(), **streams):
    unit = f"ciq-single-attempt-{uuid4().hex}.service"
    template = (BASE / "unit.example").read_text()
    # If this process dies, the guest cleanup finds and stops the unit by this name.
    marker = BASE / "unit-name"
    marker.write_text(unit + "\n")
    try:
        return subprocess.run(
            ["systemd-run", "--unit=" + unit, "--pipe", "--wait", "--quiet",
             *properties(template), *extra, PYTHON, "-I", "-B", str(BASE / "probe.py"), phase],
            env={"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, timeout=44, check=False, **streams)
    finally:
        for action in ("stop", "reset-failed"):
            subprocess.run(["systemctl", action, unit], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=8, check=False)
        if (Path("/sys/fs/cgroup/system.slice") / unit).exists():
            raise SystemExit("FAIL: bounded probe cgroup still present")
        marker.unlink()


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("refusals", "expiries"):
        raise SystemExit(125)
    code = launch(sys.argv[1]).returncode
    print("PASS: bounded probe cgroup and invocation retired", flush=True)
    raise SystemExit(code)
