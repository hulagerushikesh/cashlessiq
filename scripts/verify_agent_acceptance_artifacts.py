"""Verify saved public acceptance artifacts offline; never install or execute them.

Pins come from the original accepted Debian package job, not incoming manifests.
CI's installed inventory is an expected byte baseline, not target-host acceptance.
"""

import argparse
import hashlib
import json
import os
from pathlib import Path

from scripts import package_agent_native as native
from scripts import package_agent_python as interpreter
from scripts import package_agent_release as wheels

REVISION = "e4974c3dc701c11bd7d1435285937f7c6e285f23"
RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/49710141718"
WHEELS = "a2db254407c927fc456b19883aaaaefda450865c74a6a97bc3c555adc03b0900"
NATIVE = "e896e4357d6af29d7d06e1a748a243a829cfa554b1f3c0884b431d6c8f3d2c70"
ELF = "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003"
RUNTIME = "8f7c3c552b583ea4bf0b0f49d6a84faecd059c6c9f11d1e9e313e0a4133c047f"
ERROR = "Offline acceptance artifacts unconfirmed; no runtime installed or executed"


def verify(directory):
    wheels.verify(directory / "wheel-release", REVISION, WHEELS)
    if native.verify(directory / "native", REVISION, NATIVE) != ELF:
        raise ValueError(ERROR)
    python = interpreter.verify(directory / "python", REVISION)
    wheels.inventory(directory / "runtime", {"agent-runtime.json"})
    raw = wheels.dependencies.read_regular(directory / "runtime/agent-runtime.json", 8_000_000)
    if hashlib.sha256(raw).hexdigest() != RUNTIME:
        raise ValueError(ERROR)
    record = json.loads(raw)
    if (record["revision"] != REVISION or record["wheel_manifest_sha256"] != WHEELS
            or record["native_manifest_sha256"] != NATIVE
            or record["activation"] != "disabled"
            or set(record["scope"]) != {"python", "venv", "agent-install.json", "native",
                                       "approved-coordinator", "approved-credential-source"}):
        raise ValueError(ERROR)
    return {
        "schema": "ciq-offline-acceptance-artifacts-v1", "revision": REVISION,
        "original_run": RUN, "wheel_manifest_sha256": WHEELS,
        "native_manifest_sha256": NATIVE, "native_elf_sha256": ELF,
        "runtime_record_sha256": RUNTIME,
        "python_archive_sha256": hashlib.sha256(python.read_bytes()).hexdigest(),
        "offline_artifacts_verified": True, "target_installation_accepted": False,
        "live_sql_iam_accepted": False, "full_installed_journey_accepted": False,
        "paid_start_authorized": False, "agent_activation_authorized": False,
    }


def save(path, report):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        report = verify(args.directory)
        if args.output:
            save(args.output, report)
        print("PASS: independently pinned public artifacts verified offline; "
              "target/live acceptance pending; no paid start or activation authorized.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
