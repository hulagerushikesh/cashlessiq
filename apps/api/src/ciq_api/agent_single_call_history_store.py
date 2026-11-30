"""Inactive independent-history SQL adapter, never an execution authority.

Trusted engines must authenticate the separately administered history database,
its independently selected store UUID and restricted login on every connection.
Never derive those from a restored product backup. No engine creator, credentials,
network endpoint, provisioning, launch hook or retry is supplied here. External
connect/statement/lock/process bounds and off-host durability remain mandatory.
"""

from dataclasses import dataclass, field
from uuid import UUID

from ciq_api import agent_single_call_recovery as recovery
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_single_call_history_files import capture_single_call_history
from ciq_api.agent_single_call_quarantine import quarantine_single_call

ERROR = "single_call_history_store_unavailable"


def require(value):
    if not value:
        raise ValueError(ERROR)


def inputs(pin, store_id):
    pin = recovery.reviewed_pin(pin)
    require(pin.protocol == "prepared-single-provider-call-v2" and type(store_id) is UUID
            and store_id != pin.database_id)
    return pin, {"pin": pin.canonical(), "store": store_id}


def expected(protocol, pin, store_id):
    return {"protocol": protocol, "store_id": str(store_id),
            "pin_sha256": recovery.digest(pin.canonical().encode()),
            "activation": "disabled", "dispatch_allowed": False}


def exact(answer, wanted):
    require(type(answer) is dict and canonical_json(answer) == canonical_json(wanted))


def command(engine, statement, params, validate):
    from ciq_api.agent_history_witness import WitnessedHistoryEngine
    if type(engine) is WitnessedHistoryEngine:
        return engine.command(statement, params, validate)
    from sqlalchemy import text
    # A fresh transaction must finish COMMIT before any ACK is returned.
    # SQL additionally refuses retained snapshots and asynchronous local commits.
    with engine.begin() as connection:
        answer = connection.scalar(text(statement), params)
        result = validate(answer)
    return result


def append_single_call_history(engine, pin, *, store_id: UUID, record: bytes,
                               previous_sha256: str | None):
    """Append one canonical next phase with compare-and-swap; no automatic retry.

    Successful return contains no permit. A lost commit ACK may leave the new
    head committed. Keep the original allowance held and preserve that evidence;
    do not retry with an updated predecessor to make an uncertain append succeed.
    Capture freshness/exclusion and authenticated writer custody are prerequisites.
    """
    try:
        pin, params = inputs(pin, store_id)
        require(previous_sha256 is None or recovery.is_digest(previous_sha256))
        record_hash = recovery.digest(record) if type(record) is bytes else None
        item = recovery.retained_history(record, record_hash, pin)
        sequence = {"ready": 1, "issued": 2, "observed": 3}[item.phase]
        require((sequence == 1) == (previous_sha256 is None))
        params.update(previous=previous_sha256, record=record.decode("utf-8"))
        wanted = {**expected("single-call-history-append-v1", pin, store_id),
                  "sequence": sequence, "record_sha256": record_hash}
        command(engine, "SELECT ciq_agent_history.append(:pin,:store,:previous,:record)",
                params, lambda answer: exact(answer, wanted))
    except Exception:
        raise ValueError(ERROR) from None


def fence_single_call_history(engine, pin, *, store_id: UUID):
    """Commit independent terminal denial before any local SQL/history access.

    This is allowed with no retained baseline. Missing evidence or any later
    failure cannot undo the committed fence. No command re-enables or advances
    fenced history. An explicit later denial may be idempotent; no retry here.
    """
    try:
        pin, params = inputs(pin, store_id)
        wanted = {**expected("single-call-history-fence-v1", pin, store_id), "fenced": True}
        command(engine, "SELECT ciq_agent_history.fence(:pin,:store)", params,
                lambda answer: exact(answer, wanted))
    except Exception:
        raise ValueError(ERROR) from None


@dataclass(frozen=True)
class RetainedHistoryHead:
    """Private latest evidence from a committed fenced store, never a permit."""

    record: bytes = field(repr=False)
    sha256: str = field(repr=False)


def read_latest_single_call_history(engine, pin, *, store_id: UUID) -> RetainedHistoryHead:
    """Read the protected store's head; callers cannot select an older digest.

    The independent store MUST already be fenced, so a cooperating writer cannot
    advance it after this read. Independent restore detection and protecting the
    history service itself from rollback/privileged mutation remain external.
    """
    try:
        pin, params = inputs(pin, store_id)
        def validate(answer):
            require(type(answer) is dict and type(answer.get("record")) is str
                    and len(answer["record"]) <= recovery.MAX_RECORD)
            raw, digest = answer["record"].encode("utf-8"), answer.get("record_sha256")
            item = recovery.retained_history(raw, digest, pin)
            wanted = {**expected("single-call-history-head-v1", pin, store_id),
                      "sequence": {"ready": 1, "issued": 2, "observed": 3}[item.phase],
                      "record": raw.decode("utf-8"), "record_sha256": digest, "fenced": True}
            exact(answer, wanted)
            return RetainedHistoryHead(raw, digest)
        return command(engine, "SELECT ciq_agent_history.latest(:pin,:store)", params, validate)
    except Exception:
        raise ValueError(ERROR) from None


def assess_independently_quarantined_single_call(history_engine, product_engine, pin, *,
                                                 store_id: UUID, journal_directory_fd: int,
                                                 journal_owner_uid: int):
    """Independent fence COMMIT -> product denial COMMIT -> latest -> capture.

    The operator must FIRST deny host/reader ingress, retire original roles and
    exclude writers. This joins existing enforcement and assessment, not a restore
    detector or boot hook. No result permits launch, refunds units or repairs local
    history. If a prior stage is unavailable/ambiguous, dependent work never runs.
    A fence may be committed even when a later stage raises or is cancelled.
    """
    fence_single_call_history(history_engine, pin, store_id=store_id)
    quarantine_single_call(product_engine, pin)
    head = read_latest_single_call_history(history_engine, pin, store_id=store_id)
    try:
        image = capture_single_call_history(journal_directory_fd, owner_uid=journal_owner_uid,
                                            pin=pin).image
    except Exception:
        image = None
    return recovery.assess_single_call_history(image, pin=pin, retained=head.record,
                                               retained_sha256=head.sha256)
