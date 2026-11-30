"""Inactive trusted recovery operator: commit SQL denial BEFORE history review.

No authority issuer, host restore detector, off-host selector, credential source,
engine creator, route or service. The caller must first deny host launch, retire
all original roles/exclude other writers and independently authenticate the exact
database/epoch/pin and separate recovery login. All calls need external bounds.
"""

from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_single_call_history_files import assess_single_call_files
from ciq_api.agent_single_call_journal import ReviewedCallPin

ERROR = "single_call_quarantine_unavailable"


def quarantine_single_call(engine, pin: ReviewedCallPin):
    """Commit one fixed SQL latch; no result/permit, retry, re-enable or refund.

    The supplied dedicated engine must authenticate the pinned database and
    separately admitted recovery identity on EVERY physical connection. SQL
    additionally verifies OID/name/privileges/scope. No fallback owner engine.
    Missing package/authority or uncertain commit fails closed to the caller;
    that does not prove rollback. Keep host admission denied and retain evidence.
    """
    try:
        if type(pin) is not ReviewedCallPin:
            raise ValueError(ERROR)
        pin = ReviewedCallPin.model_validate(pin.model_dump(mode="python", warnings=False))
        if pin.protocol != "prepared-single-provider-call-v2":
            raise ValueError(ERROR)
        # Expired original windows remain eligible for denial, never dispatch.
        from sqlalchemy import text
        expected = {"protocol": "single-call-sql-quarantine-v1", "pin": pin.canonical(),
                    "activation": "disabled", "dispatch_allowed": False, "quarantined": True}
        with engine.begin() as db:
            answer = db.scalar(text("SELECT ciq_agent_single_call.quarantine(:pin)"),
                               {"pin": pin.canonical()})
            if type(answer) is not dict or canonical_json(answer) != canonical_json(expected):
                raise ValueError(ERROR)
        # The transaction context must finish successfully before any assessment.
    except Exception:
        raise ValueError(ERROR) from None


def assess_quarantined_single_call(engine, pin: ReviewedCallPin, *, journal_directory_fd: int,
                                  retained_directory_fd: int, journal_owner_uid: int,
                                  retained_owner_uid: int, retained_sha256: str):
    """Deny SQL first, then compare independently selected protected history.

    No invalid/missing baseline, held assessment or later read error can undo
    the committed latch. Assessment never runs after an uncertain quarantine
    ACK/commit. This is not an automatic restore hook or independent latestness
    proof; the operator must run it before admitting a restored host or reader.
    """
    quarantine_single_call(engine, pin)
    return assess_single_call_files(
        journal_directory_fd, retained_directory_fd, journal_owner_uid=journal_owner_uid,
        retained_owner_uid=retained_owner_uid, pin=pin, retained_sha256=retained_sha256)
