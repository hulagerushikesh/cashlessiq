"""Reconcile every recorded VM session before an agent test may be started.

Two tools start `ciq-private-test`: the owner-preview operator and the private
agent controller. Each keeps its own receipts, so neither alone can explain the
last start and stop reported by GCE. This module merges both, refuses any start
that neither recorded, and counts all of today's use against the four-hour day.

Offline and read-only: it contacts nothing and authorizes nothing. It uses only
the standard library because a copy travels inside the private controller bundle.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, time
from zoneinfo import ZoneInfo

PROJECT = "cashlessiq-dev-rush"
PREVIEW_VM = "ciq-private-test"
PREVIEW_ID = "5303916470462691972"
HISTORY_VM = "ciq-history-test"
DAY = ZoneInfo("Asia/Kolkata")
LIMIT = 14400
# One further window: at most 1,800 seconds on each of the two machines.
WINDOW = 3600


@dataclass(frozen=True)
class Session:
    start: datetime
    stop: datetime
    # Agent receipts copy GCE's own stop. The preview ledger records when the
    # stop was observed, which is a conservative upper bound.
    exact: bool


def require(ok: bool, label: str) -> None:
    if not ok:
        raise RuntimeError(label)


def instant(value: str) -> datetime:
    result = datetime.fromisoformat(value)
    require(result.tzinfo is not None, "session timestamp has no timezone")
    return result


def agent_session(receipt: dict) -> Session:
    result = Session(instant(receipt["start"]), instant(receipt["stop"]), True)
    seconds = (result.stop - result.start).total_seconds()
    require(seconds > 0 and abs(receipt["seconds"] - seconds) < 0.002,
            "invalid earlier VM session receipt")
    return result


def preview_sessions(ledger: dict) -> list[Session]:
    require(ledger["version"] == 1
            and ledger["project_id"] == PROJECT
            and ledger["instance_id"] == PREVIEW_ID
            and ledger["timezone"] == DAY.key
            and ledger["daily_limit_seconds"] == LIMIT
            and ledger["evidence"] == "live_read_only"
            and bool(ledger["sessions"]),
            "preview usage ledger identity or policy differs")
    result = []
    for row in ledger["sessions"]:
        require(row["stopped_observed_at"] is not None,
                "preview session has no stop receipt")
        result.append(
            Session(instant(row["started_at"]), instant(row["stopped_observed_at"]), False)
        )
    return result


def recorded(vm: str, receipts: list[dict], preview: dict, now: datetime) -> list[Session]:
    """All known sessions of one machine, in order and without overlap."""
    require(vm in (PREVIEW_VM, HISTORY_VM), "unknown VM in session ledger")
    sessions = [agent_session(receipt[vm]) for receipt in receipts]
    # The preview never runs on the history machine.
    if vm == PREVIEW_VM:
        sessions += preview_sessions(preview)
    sessions.sort(key=lambda session: session.start)
    require(bool(sessions), "no recorded VM session")
    previous = None
    for session in sessions:
        require(session.start < session.stop <= now
                and (previous is None or previous <= session.start),
                "invalid earlier VM session receipt")
        previous = session.stop
    return sessions


def match_last(row: dict, sessions: list[Session]) -> tuple[datetime, datetime]:
    """Return GCE's last start/stop only when the newest receipt explains both."""
    start = instant(row["lastStartTimestamp"])
    stop = instant(row["lastStopTimestamp"])
    last = sessions[-1]
    explained = stop == last.stop if last.exact else start < stop <= last.stop
    require(start == last.start and explained, "unexpected VM session; reconcile ledger")
    return start, stop


def reconcile(rows: dict, receipts: list[dict], preview: dict, now: datetime) -> int:
    """Return today's used seconds across both machines, or refuse the window."""
    require(now.tzinfo is not None, "reconciliation time has no timezone")
    require(set(rows) == {PREVIEW_VM, HISTORY_VM}, "incomplete VM readback")
    midnight = datetime.combine(now.astimezone(DAY).date(), time(), DAY)
    used = 0.0
    for vm, row in rows.items():
        sessions = recorded(vm, receipts, preview, now)
        match_last(row, sessions)
        used += sum((session.stop - max(session.start, midnight)).total_seconds()
                    for session in sessions if session.stop > midnight)
    # Round up: a fraction of a second never becomes extra allowance.
    result = math.ceil(used)
    require(result + WINDOW <= LIMIT, "insufficient remaining daily runtime allowance")
    return result
