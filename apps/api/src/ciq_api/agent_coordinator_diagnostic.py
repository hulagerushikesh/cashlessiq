"""First refusal coordinates for the original installed coordinator only."""

import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass


@dataclass
class Refusal:
    location: str | None = None
    late_start: str | None = None

    def report(self):
        # Fixed code coordinates only. No exception messages, local variables,
        # paths, private material or traceback objects reach the system journal.
        try:
            import syslog

            syslog.syslog(syslog.LOG_NOTICE, "ciq_agent_coordinator_refusal "
                          + (self.location or "unconfirmed")
                          + (" " + self.late_start if self.late_start else ""))
        except Exception:
            pass  # Diagnostics cannot affect authorization or cleanup.


_refusal: ContextVar[Refusal | None] = ContextVar("original_coordinator_refusal", default=None)


@contextmanager
def capture_refusal():
    refusal = Refusal()
    token = _refusal.set(refusal)
    try:
        yield refusal
    finally:
        _refusal.reset(token)


def remember_late_start(role, ready, seconds, checks):
    """Keep which fixed role missed its start limit; numbers and fixed words only."""
    refusal = _refusal.get()
    if (refusal is None or refusal.late_start is not None
            or role not in ("receipt", "provider") or not 0 <= seconds < 100
            or not 0 < checks < 10_000):
        return
    refusal.late_start = (f"{role} {'ready' if ready else 'waiting'} "
                          f"{round(seconds * 1000)}ms {checks}checks")


def remember_refusal(error):
    refusal = _refusal.get()
    if refusal is None or refusal.location is not None:
        return
    # Errors deliberately suppress their public cause. Inspect the bounded
    # original chain in-process, choosing the deepest reviewed caller of a
    # failed assertion (rather than the shared require() helper).
    location = None
    for _ in range(8):
        if error is None:
            break
        frame = error.__traceback__
        for _ in range(64):
            if frame is None:
                break
            module = frame.tb_frame.f_globals.get("__name__", "")
            code = frame.tb_frame.f_code
            if (type(module) is str and re.fullmatch(r"ciq_api\.agent_[a-z_]+", module)
                    and code.co_name != "require"):
                location = f"{module.removeprefix('ciq_api.')}:{frame.tb_lineno}"
            frame = frame.tb_next
        error = error.__cause__ or error.__context__
    refusal.location = location
