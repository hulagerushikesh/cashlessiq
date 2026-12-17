"""Prepare and retain a synthetic clinical database for the isolated CI pair.

Only the test operator uses the full product dependencies and migration fixtures.
The two installed entry units use the unchanged, independently pinned runtime.
"""

import json
import os
import socket
import sys
from contextlib import ExitStack, contextmanager
from pathlib import Path
from types import SimpleNamespace

from scripts.test_agent_single_call_cgroup import guard

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = "postgresql+psycopg://postgres:ciq-disposable-agent-ledger@127.0.0.1:5432/postgres"


def main(target, workspace):
    guard()
    assert os.environ.get("CIQ_AGENT_INSTALLED_PAIR_TEST") == "1"
    assert os.environ.get("TEST_DATABASE_URL") == EXPECTED
    assert set(name for _, name in socket.if_nameindex()) == {"lo"}
    assert not Path("/proc/net/route").read_text().splitlines()[1:]
    assert workspace.parent == Path("/run") and workspace.name.startswith("ciq-pair-")
    assert target == workspace / "clinical.json" and not target.exists()
    sys.path.insert(0, str(ROOT / "apps/api/tests"))

    from pytest import MonkeyPatch
    from single_call_fixtures import response_bytes
    from sqlalchemy import text
    from test_agent_controller_capture import controller_database, engine, scope, setup
    from test_agent_single_call_product_linux import installed, ready, single_call_material

    with ExitStack() as owned:
        monkeypatch = owned.enter_context(MonkeyPatch.context())
        database = owned.enter_context(contextmanager(controller_database.__wrapped__)())
        product_engine = owned.enter_context(
            contextmanager(engine.__wrapped__)(database, monkeypatch)
        )
        seeded = setup.__wrapped__(product_engine, monkeypatch, workspace)
        capture = owned.enter_context(contextmanager(scope.__wrapped__)(seeded))
        material = single_call_material.__wrapped__(capture, SimpleNamespace(param="pinned"))
        clinical = owned.enter_context(
            contextmanager(installed.__wrapped__)(
                capture, material, SimpleNamespace(param="fixed-schema")
            )
        )
        ready.__wrapped__(clinical)
        snapshot, _, pin, body = material
        with clinical.admin.connect() as db:
            database_oid = db.scalar(
                text("SELECT oid FROM pg_database WHERE datname=current_database()")
            )
            login_oid = db.scalar(
                text("SELECT oid FROM pg_roles WHERE rolname=:name"), {"name": clinical.login}
            )
            tables = ("mvp_event", "review_audit", "review_outbox", "analytics_event")
            counts = {name: db.scalar(text(f'SELECT count(*) FROM "{name}"')) for name in tables}
        doc = {
            "custody": {
                "protocol": "ciq-single-call-custody-v1",
                "database": database.database,
                "database_oid": database_oid,
                "login": clinical.login,
                "login_oid": login_oid,
                "password": clinical.runtime.url.password,
                "pin": json.loads(pin.canonical()),
            },
            "body": body.decode(),
            "response": response_bytes(snapshot, pin.operation_id).decode(),
            "product_schema": capture.product,
            "counts": counts,
        }
        # Only synthetic test material, in the fresh root-owned /run directory.
        temporary = target.with_suffix(".pending")
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "w") as stream:
            json.dump(doc, stream)
        # Close idle connections before the fixture operator makes a backup.
        clinical.runtime.dispose()
        capture.runtime.dispose()
        product_engine.dispose()
        temporary.rename(target)
        sys.stdin.buffer.read(1)  # Keep the original synthetic setup until retirement.


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
