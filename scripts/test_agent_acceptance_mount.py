"""Probe the original runtime gate using the installed interpreter in offline CI."""

import hashlib
import json
import os
import socket
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from ciq_api.agent_single_call_journal import ReviewedCallPin
from ciq_api.agent_single_call_runtime import OwnedSingleCallRuntime

RECORD_SHA256 = "8f7c3c552b583ea4bf0b0f49d6a84faecd059c6c9f11d1e9e313e0a4133c047f"
INSTALL = "/opt/cashlessiq-agent"


class SyntheticAuthority:
    def __init__(self, expected):
        self.expected = expected

    def admit(self, pin):
        return "fresh" if pin == self.expected else "denied"


def synthetic_pin():
    now = datetime.now(UTC)
    return ReviewedCallPin(
        protocol="prepared-single-provider-call-v2", grant_id=uuid4(), database_id=uuid4(),
        epoch_id=uuid4(), operation_id=uuid4(), submission_id=uuid4(), approval_sha256="a" * 64,
        binding_sha256="b" * 64, request_sha256="c" * 64, config_sha256="d" * 64,
        source_sha256="e" * 64, provider_identity_sha256="f" * 64,
        hostname="offline-fixture.snowflakecomputing.com", address_ipv4="1.1.1.1",
        starts_at=now - timedelta(seconds=1), ends_at=now + timedelta(seconds=90),
        reserved_units=20, provider_seconds=8, max_tokens=256,
    )


def main(record, expected, record_digest):
    if (os.getuid() != 0 or os.environ.get("GITHUB_ACTIONS") != "true"
            or os.environ.get("GITHUB_REPOSITORY") != "hulagerushikesh/cashlessiq"
            or sys.prefix != INSTALL + "/venv"
            or set(name for _, name in socket.if_nameindex()) != {"lo"}
            or not os.statvfs(INSTALL).f_flag & os.ST_RDONLY):
        raise RuntimeError("Requires the isolated original-runtime mount fixture")
    raw = record.read_bytes()
    if hashlib.sha256(raw).hexdigest() != record_digest:
        raise RuntimeError("Fixture runtime record digest changed")
    identity = json.loads(raw)
    pin = synthetic_pin()
    try:
        runtime = OwnedSingleCallRuntime.prepare(
            pin, SyntheticAuthority(pin), record=raw, record_sha256=record_digest,
            revision=identity["revision"], wheel_manifest_sha256=identity["wheel_manifest_sha256"],
            native_manifest_sha256=identity["native_manifest_sha256"],
        )
    except ValueError:
        if expected == "refuse":
            print("PASS: installed runtime gate refused a read-only bind on a writable filesystem")
            return
        raise
    try:
        if expected != "accept" or runtime.admit(pin) != "fresh":
            raise RuntimeError("Unexpected original runtime mount admission")
        print("PASS: installed runtime gate accepted the original bytes on a read-only filesystem")
    finally:
        runtime.close()


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4) or sys.argv[2] not in {"refuse", "accept"}:
        raise SystemExit("Usage: test_agent_acceptance_mount.py RECORD refuse|accept [DIGEST]")
    main(Path(sys.argv[1]), sys.argv[2], sys.argv[3] if len(sys.argv) == 4 else RECORD_SHA256)
