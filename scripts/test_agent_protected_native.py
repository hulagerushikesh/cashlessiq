"""Disposable CI only: original systemd unit through the complete native journey.

The existing namespace/runtime harness provisions public fixture bytes before
each bounded unit starts. Each unit owns its broker, coordinator and all native
waiters/roles. The credential backend, platform and outside store remain synthetic;
the provider is ephemeral unrouted HTTPS, not Snowflake. Nothing is installed.
"""

import os
import re
import shutil
import sys
from pathlib import Path
from time import monotonic, sleep
from uuid import uuid4

from scripts import test_agent_history_broker as units
from scripts import test_agent_native_journey as native

MODES = ("success", "outside", "issue-ack", "observe-ack", "allocation-ack")
PUBLIC = re.compile(r"PUBLIC: protected native phase: ("+"|".join(MODES)+r"):"
                    r"(entered|journal|prepare|material|reviewed|prepared|running|finished):[0-9.]+")
TEST = ("apps/api/tests/test_agent_protected_native_linux.py::"
        "test_original_unit_native_journey_commits_history_before_dispatch_and_publication")


def guard():
    native.admission()  # Exact repository, root CI, dummy endpoint and fresh paths.
    if os.environ.get("CIQ_PROTECTED_NATIVE_TEST") != "1":
        raise SystemExit("Protected native acceptance requires explicit disposable CI")


def run_original_unit():
    assert os.environ.get("CIQ_PROTECTED_NATIVE_TEST") == "1"
    container = os.environ["CIQ_AGENT_RECOVERY_CONTAINER"]
    revision = os.environ["CIQ_AGENT_NATIVE_REVISION"]
    manifest = os.environ["CIQ_AGENT_NATIVE_MANIFEST_SHA256"]
    assert len(container) == len(manifest) == 64 and len(revision) == 40
    assert all(c in "0123456789abcdef" for c in container+revision+manifest)
    assert os.environ["TEST_DATABASE_URL"] == native.EXPECTED
    for mode in MODES:
        nonce = uuid4().hex
        unit = "ciq-single-attempt-"+nonce+".service"
        target = Path("/run/systemd/system") / unit
        directory = Path("/run/ciq-protected-native-"+nonce)
        group = Path("/sys/fs/cgroup/system.slice") / unit
        try:
            directory.mkdir(mode=0o700)
            # nsenter execs the coordinator without PID namespace/fork selection.
            # These original namespace handles belong to the public fixture
            # operator; no clinical/provider work runs in that outer operator.
            command = (f"/usr/bin/nsenter --net=/proc/{os.getpid()}/ns/net "
                f"--mount=/proc/{os.getpid()}/ns/mnt {sys.executable} -I -B -m pytest "
                f"{native.ROOT / TEST} -x --tb=short -s -p no:cacheprovider -W error")
            content = units.SOURCE.read_text().replace(
                "ExecStart=/opt/cashlessiq-agent/approved-coordinator", "ExecStart="+command)
            content += ("\nEnvironment=GITHUB_ACTIONS=true "
                "GITHUB_REPOSITORY=hulagerushikesh/cashlessiq "
                "CIQ_AGENT_CONTROLLER_TEST=1 CIQ_HISTORY_CREDENTIAL_TEST=1 "
                "CIQ_HISTORY_BROKER_JOIN=1 CIQ_AGENT_NATIVE_JOURNEY_TEST=1 "
                "CIQ_SINGLE_CALL_CGROUP_TEST=1 CIQ_AGENT_RECEIPT_PEER_TEST=1 "
                "CIQ_AGENT_PEER_DATABASE_TEST=1 CIQ_PROTECTED_NATIVE_TEST=1 "
                f"CIQ_PROTECTED_NATIVE_MODE={mode} "
                f"CIQ_AGENT_NATIVE_REVISION={revision} "
                f"CIQ_AGENT_NATIVE_MANIFEST_SHA256={manifest} "
                f"CIQ_AGENT_RECOVERY_CONTAINER={container} TEST_DATABASE_URL={native.EXPECTED}\n"
                f"WorkingDirectory={native.ROOT}\nStandardOutput=file:{directory / 'result'}\n")
            # Original service limits, including RuntimeMaxSec=38, stay intact.
            with target.open("x") as stream:
                stream.write(content)
            units.run("/usr/bin/systemctl", "daemon-reload")
            units.run("/usr/bin/systemd-analyze", "verify", "--man=no", str(target))
            units.run("/usr/bin/systemctl", "start", "--no-block", unit)
            end = monotonic()+50  # Manager's 5+38+2 allowances, then observation.
            while units.state(unit)["ActiveState"] not in ("inactive", "failed"):
                assert monotonic() < end, "protected native unit failed to retire"
                sleep(.05)
            result = (directory / "result").read_text()
            for line in result.splitlines():
                # Pytest can prefix progress with its test-node display.
                marker = line.find("PUBLIC: protected native phase:")
                if marker >= 0 and PUBLIC.fullmatch(line[marker:]):
                    print(line[marker:], flush=True)
            final = units.state(unit)
            print("PUBLIC: protected native unit: "+mode+":"+final["Result"], flush=True)
            sites = re.findall(r"(?:/|^)((?:test_agent_[a-z_]+|agent_[a-z_]+|"
                               r"single_call_[a-z_]+)\.py):([0-9]{1,5}): in ([a-z_]+)", result)
            if sites:
                print("PUBLIC: protected native sites: "+",".join(
                    name+":"+line+":"+function for name, line, function in sites[-8:]), flush=True)
            # Dummy fixture assertions use only bounded public diagnostics.
            assert "1 passed" in result and "1 failed" not in result, result[-8000:]
            assert "PASS: complete protected native journey: "+mode in result, result[-8000:]
            assert final == {
                "ActiveState": "inactive", "SubState": "dead", "MainPID": "0",
                "ControlGroup": "", "Result": "success", "NRestarts": "0"}
            assert not group.exists()
            assert not any(p.exists() or p.is_symlink() for p in native.PRIVATE
                           if p != Path("/run/ciq-native-fixture"))
            print("PASS: protected native original-unit acceptance: "+mode, flush=True)
        finally:
            if target.exists():
                units.run("/usr/bin/systemctl", "stop", unit, check=False)
                assert not group.exists()
                target.unlink()
                units.run("/usr/bin/systemctl", "reset-failed", unit, check=False)
                units.run("/usr/bin/systemctl", "daemon-reload")
            if directory.exists():
                shutil.rmtree(directory)
    print("SCOPE: synthetic credential backend/platform/outside store; actual coordinator, "
          "invocation-bound issuer, native START, clinical SQL, receipt history "
          "and unrouted fixture HTTPS", flush=True)


def main():
    guard()  # Before native harness creates database, files, namespaces or units.
    native.main(protected=True)


if __name__ == "__main__":
    main()
