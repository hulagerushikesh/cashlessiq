"""Create the fresh fictional clinical database using the pinned installed wheel.

This synthetic operator fixture needs no pytest, editable application checkout,
database from the preview, or network route outside its loopback namespace.
The caller owns the disposable PostgreSQL container and its externally bounded
retirement. Reviewed migration/SQL inputs come from the pinned public archive.
"""

import hashlib
import json
import os
import secrets
import socket
import sys
from contextlib import ExitStack, contextmanager
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from importlib.resources import files
from pathlib import Path
from uuid import UUID, uuid4

ADMIN = "postgresql+psycopg://postgres:ciq-disposable-agent-ledger@127.0.0.1:5432/postgres"
PROVIDER_HOST = "reviewed-account.snowflakecomputing.com"
PROVIDER_ADDRESS = "1.1.1.1"
PROVIDER_TOKEN = "DUMMY-installed-pair-provider"
ANTHROPIC_HOST = "api.anthropic.com"
REQUEST = "REQ-FAKE-0"
TABLES = ("mvp_event", "review_audit", "review_outbox", "analytics_event")
ERROR = "synthetic clinical fixture unavailable"


def require(value):
    if not value:
        raise RuntimeError(ERROR)


def seed(engine, *, made_up=False):
    from ciq_api.assessment import calculate, fingerprint
    from ciq_api.auth import LOCAL_ISSUER
    from ciq_api.models import AppUser, Membership, Tenant
    from ciq_api.mvp_models import CaseInputRevision, MvpEvent, PolicyVersion, SubmittedCase
    from ciq_api.review_models import ReviewCase
    from ciq_api.seed import PROFILES, TENANT_ID
    from sqlalchemy.orm import Session

    actor = UUID(PROFILES["medical_officer"][0])
    policy = json.loads(files("ciq_api").joinpath("fixtures/policy-template.json").read_text())
    policy_id = uuid4()
    facts = deepcopy(policy["examples"][0]["facts"])
    facts["member_reference"] = "SYN-FAKE-0"
    with Session(engine) as db, db.begin():
        db.add(Tenant(id=TENANT_ID, name="Synthetic test TPA"))
        db.flush()
        for profile, (identity, name) in PROFILES.items():
            uid = UUID(identity)
            db.add(AppUser(id=uid, issuer=LOCAL_ISSUER, subject=profile, display_name=name))
            db.flush()
            db.add(Membership(tenant_id=TENANT_ID, user_id=uid, role=profile))
        db.flush()
        db.add(
            PolicyVersion(
                id=policy_id,
                tenant_id=TENANT_ID,
                product_id=policy["product_id"],
                version=policy["version"],
                author_id=actor,
                command_id=uuid4(),
                fingerprint=fingerprint(policy),
                proposal=policy,
            )
        )
        db.flush()
        db.add(
            MvpEvent(
                id=uuid4(),
                tenant_id=TENANT_ID,
                actor_id=actor,
                actor_role="medical_officer",
                command_id=uuid4(),
                action="policy_approve",
                subject_id=str(policy_id),
                fingerprint="0" * 64,
                payload={},
            )
        )
        db.add(
            SubmittedCase(
                tenant_id=TENANT_ID,
                request_id=REQUEST,
                actor_id=actor,
                command_id=uuid4(),
                fingerprint=fingerprint(facts),
                policy_id=policy_id,
                inputs=facts,
                record=calculate(REQUEST, facts, policy),
                priority="normal",
                due_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        db.flush()
        db.add(
            CaseInputRevision(
                tenant_id=TENANT_ID,
                request_id=REQUEST,
                revision=0,
                actor_id=actor,
                inputs=facts,
                digest=fingerprint(facts),
            )
        )
        db.add(ReviewCase(tenant_id=TENANT_ID, request_id=REQUEST, version=0, state="DRAFT_READY"))
        if made_up:  # Earlier pinned releases have no such table.
            from ciq_api.mvp_models import SyntheticInput

            db.flush()
            db.add(SyntheticInput(tenant_id=TENANT_ID, request_id=REQUEST, revision=0))
    return TENANT_ID, actor


def restricted(raw, database, schema, login, password, signatures):
    from psycopg import sql

    raw.execute(
        sql.SQL(
            "CREATE ROLE {} LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE "
            "NOREPLICATION NOBYPASSRLS PASSWORD {}"
        ).format(sql.Identifier(login), sql.Literal(password))
    )
    raw.execute(
        sql.SQL("GRANT CONNECT ON DATABASE {} TO {}").format(
            sql.Identifier(database), sql.Identifier(login)
        )
    )
    raw.execute(
        sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(
            sql.Identifier(schema), sql.Identifier(login)
        )
    )
    for signature in signatures:
        raw.execute(
            sql.SQL("GRANT EXECUTE ON FUNCTION {}.{} TO {}").format(
                sql.Identifier(schema), sql.SQL(signature), sql.Identifier(login)
            )
        )


def anthropic_reply(snapshot, operation, result):
    """The short answer a correct model would give, in Anthropic's message shape."""
    from ciq_api.agent_brief_answer import reply_code
    from ciq_api.agent_contracts import canonical_json

    return canonical_json(
        {
            "id": "msg_DUMMYinstalledpair",
            "type": "message",
            "role": "assistant",
            "model": "claude-haiku-5-5",
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "content": [
                {
                    "type": "text",
                    "text": canonical_json(
                        {
                            "a_reply_code": reply_code(snapshot.binding, operation),
                            "b_outcome": result["outcome"],
                            "c_claimed_inr": result["claimed_inr"],
                            "d_payable_inr": result["payable_inr"],
                            "e_clause_ids": sorted(set(result["clause_ids"])),
                            "f_explanation": "Synthetic fake explanation; human review required.",
                        }
                    ),
                }
            ],
            "usage": {"input_tokens": 1000, "output_tokens": 100},
        }
    )


def material(snapshot, approval_sha256, provider_sha256, *, anthropic=False):
    from ciq_api.agent_contracts import AgentContext, canonical_json
    from ciq_api.agent_one_shot import CapturedOneShotConfig, prepare_captured_one_shot
    from ciq_api.agent_single_call_custody import captured_call_source_sha256
    from ciq_api.agent_single_call_journal import ReviewedCallPin
    from ciq_api.assessment import calculate_rules, fingerprint

    config = CapturedOneShotConfig(
        **(
            {"profile": "anthropic-synthetic-brief-v1", "model": "claude-haiku-5-5"}
            if anthropic
            else {"model": "reviewed-test-model-v1"}
        ),
        seconds=8,
        tokens=2048 if anthropic else 256,
    )
    context = AgentContext(
        binding=snapshot.binding,
        tenant_active=True,
        policy_approved=True,
        clinical_authorized=True,
        review_open=True,
        **({"synthetic_data": True} if anthropic else {}),
    )
    operation = uuid4()
    request = prepare_captured_one_shot(snapshot, context, operation, config)
    now = datetime.now(UTC)
    pin = ReviewedCallPin(
        protocol="prepared-single-provider-call-v2",
        grant_id=uuid4(),
        database_id=uuid4(),
        epoch_id=uuid4(),
        operation_id=operation,
        submission_id=uuid4(),
        approval_sha256=approval_sha256,
        binding_sha256=fingerprint(snapshot.binding.model_dump(mode="json")),
        request_sha256=request.request_digest,
        config_sha256=request.config_digest,
        source_sha256=captured_call_source_sha256(snapshot),
        provider_identity_sha256=provider_sha256,
        hostname=ANTHROPIC_HOST if anthropic else PROVIDER_HOST,
        address_ipv4=PROVIDER_ADDRESS,
        starts_at=now - timedelta(seconds=5),
        ends_at=now + timedelta(minutes=5),
        reserved_units=20,
        provider_seconds=8,
        max_tokens=config.tokens,
    )
    facts, policy = snapshot.snapshots()
    result = calculate_rules(
        REQUEST, facts, {name: policy[name] for name in ("product_id", "version", "rules")}
    )
    if anthropic:
        return config, pin, request.body_json, anthropic_reply(snapshot, operation, result)
    refs = {(ref.kind, ref.source_id): ref.model_dump(mode="json") for ref in snapshot.evidence()}
    candidate = {
        "binding": snapshot.binding.model_dump(mode="json"),
        "run_id": str(operation),
        "outcome": result["outcome"],
        "claimed_inr": result["claimed_inr"],
        "payable_inr": result["payable_inr"],
        "lines": [
            {
                **{
                    name: line[name]
                    for name in ("item", "claimed_inr", "payable_inr", "deduction_inr")
                },
                "citations": [refs[(cite["type"], cite["id"])] for cite in line["citations"]],
            }
            for line in result["payable"]["lines"]
        ]
        if result["payable"]
        else [],
        "citations": [
            refs[("record", REQUEST)],
            *(refs[("clause", cid)] for cid in result["clause_ids"]),
        ],
        "explanation": "Synthetic fake explanation; human review required.",
    }
    response = canonical_json(
        {
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "text", "text": canonical_json(candidate)}],
            "metadata": {"run_id": "opaque-observed-id", "usage": {"tokens_consumed": []}},
        }
    )
    return config, pin, request.body_json, response


@contextmanager
def prepare(source, *, approval_sha256, provider_sha256, anthropic=False):
    from alembic import command
    from alembic.config import Config
    from ciq_api.agent_contracts import canonical_json
    from ciq_api.agent_controller_capture import ControllerCapture
    from psycopg import sql
    from sqlalchemy import create_engine, text

    require(
        sys.platform == "linux" and os.geteuid() == 0 and sys.prefix == "/opt/cashlessiq-agent/venv"
    )
    require(
        set(name for _, name in socket.if_nameindex()) == {"lo"}
        and not Path("/proc/net/route").read_text().splitlines()[1:]
    )
    source = Path(source)
    suffix = uuid4().hex[:24]
    database, product = "ciq_controller_" + suffix, "test_" + uuid4().hex
    capture, calls = "ciq_agent_capture_" + suffix, "ciq_agent_single_call"
    capture_owner, capture_login = "ciq_scope_owner_" + suffix, "ciq_scope_login_" + suffix
    call_owner, call_login = "ciq_call_owner_" + suffix, "ciq_call_login_" + suffix
    capture_password, call_password = secrets.token_hex(32), secrets.token_hex(32)
    with ExitStack() as owned:
        root = create_engine(ADMIN, isolation_level="AUTOCOMMIT")
        owned.callback(root.dispose)
        with root.connect() as db:
            require(db.scalar(text("SHOW server_version_num"))[:2] == "17")
            require(
                db.scalar(text("SELECT host(inet_server_addr())")) == "127.0.0.1"
                and db.scalar(text("SELECT current_database()")) == "postgres"
            )
            require(
                db.scalar(
                    text(
                        "SELECT count(*) FROM pg_database WHERE datname NOT IN "
                        "('postgres','template0','template1')"
                    )
                )
                == 0
            )
            db.execute(text(f'CREATE DATABASE "{database}" TEMPLATE template0'))
        admin = create_engine(
            root.url.set(database=database), connect_args={"options": f"-csearch_path={product}"}
        )
        owned.callback(admin.dispose)
        with admin.begin() as db:
            db.execute(text(f'REVOKE ALL ON DATABASE "{database}" FROM PUBLIC'))
            db.execute(text("REVOKE ALL ON SCHEMA public FROM PUBLIC"))
            db.execute(text(f'CREATE SCHEMA "{product}"'))
            config = Config()
            config.set_main_option("script_location", str(source / "apps/api/migrations"))
            config.attributes["connection"] = db
            command.upgrade(config, "head")
        tenant, actor = seed(admin, made_up=anthropic)
        with admin.begin() as db:
            raw = db.connection.driver_connection
            package = (source / "deploy/agent-controller/scope-capture.sql").read_text()
            raw.execute(
                sql.SQL(package).format(
                    owner=sql.Identifier(capture_owner),
                    capture=sql.Identifier(capture),
                    product=sql.Identifier(product),
                )
            )
            restricted(raw, database, capture, capture_login, capture_password, ("capture(text)",))
            raw.execute(
                sql.SQL("REVOKE EXECUTE ON ALL FUNCTIONS IN SCHEMA {} FROM PUBLIC").format(
                    sql.Identifier(product)
                )
            )
            now = datetime.now(UTC)
            raw.execute(
                sql.SQL(
                    "INSERT INTO {}.principal SELECT oid,rolname,%s,%s,%s,%s,%s,true "
                    "FROM pg_roles WHERE rolname=%s"
                ).format(sql.Identifier(capture)),
                (tenant, actor, [REQUEST], now, now + timedelta(minutes=5), capture_login),
            )
        capture_engine = create_engine(
            admin.url.set(username=capture_login, password=capture_password),
            connect_args={"options": "-cstatement_timeout=5000"},
        )
        try:
            snapshot = ControllerCapture(capture_engine, schema=capture).capture(REQUEST)
        finally:
            capture_engine.dispose()
        config, pin, body, response = material(
            snapshot, approval_sha256, provider_sha256, anthropic=anthropic
        )
        with admin.begin() as db:
            raw = db.connection.driver_connection
            package = (source / "deploy/agent-controller/single-call.sql").read_text()
            raw.execute(
                sql.SQL(package).format(
                    owner=sql.Identifier(call_owner),
                    calls=sql.Identifier(calls),
                    capture=sql.Identifier(capture),
                    product=sql.Identifier(product),
                )
            )
            restricted(
                raw,
                database,
                calls,
                call_login,
                call_password,
                ("checkpoint(uuid)", "publication_context(uuid)", "publish(uuid,jsonb,jsonb)"),
            )
            raw.execute(
                sql.SQL(
                    "INSERT INTO {}.installation(slot,database_oid,database_name,"
                    "database_id,epoch_id) "
                    "SELECT 1,oid,datname,%s,%s FROM pg_database WHERE datname=current_database()"
                ).format(sql.Identifier(calls)),
                (pin.database_id, pin.epoch_id),
            )
            raw.execute(
                sql.SQL(
                    "INSERT INTO {}.authorization(slot,operation_id,custody_oid,custody_name,"
                    "clinical_oid,clinical_name,tenant_id,actor_id,request_id,"
                    "pin,pin_sha256,snapshot,config) SELECT 1,%s,r.oid,r.rolname,c.oid,c.rolname,"
                    "%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb FROM pg_roles r,pg_roles c "
                    "WHERE r.rolname=%s AND c.rolname=%s"
                ).format(sql.Identifier(calls)),
                (
                    pin.operation_id,
                    tenant,
                    actor,
                    REQUEST,
                    pin.canonical(),
                    hashlib.sha256(pin.canonical().encode()).hexdigest(),
                    canonical_json(snapshot.model_dump(mode="json")),
                    canonical_json(config.model_dump(mode="json")),
                    call_login,
                    capture_login,
                ),
            )
            db.execute(text("UPDATE ciq_agent_single_call.installation SET enabled=true"))
            db.execute(text("UPDATE ciq_agent_single_call.authorization SET enabled=true"))
            database_oid = db.scalar(
                text("SELECT oid FROM pg_database WHERE datname=current_database()")
            )
            login_oid = db.scalar(
                text("SELECT oid FROM pg_roles WHERE rolname=:name"), {"name": call_login}
            )
            counts = {name: db.scalar(text(f'SELECT count(*) FROM "{name}"')) for name in TABLES}
        admin.dispose()
        yield {
            "custody": {
                "protocol": "ciq-single-call-custody-v1",
                "database": database,
                "database_oid": database_oid,
                "login": call_login,
                "login_oid": login_oid,
                "password": call_password,
                "pin": json.loads(pin.canonical()),
            },
            "body": body,
            "response": response,
            "product_schema": product,
            "counts": counts,
        }
