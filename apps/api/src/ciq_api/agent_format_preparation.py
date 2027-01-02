"""Inactive daily preparation of the Amazon answer format. No service calls this.

Amazon prepares an enforced answer format on first use, which it says can take about
90 seconds, and keeps it for 24 hours from that first use. A claim has 8 seconds. So
one short call without a claim goes first, and `format_ready` says whether a claim may
follow. When it is false, do not call Amazon: the claim goes to a person as usual.

Calling early does not extend the 24 hours, so a new call waits until the old format
has certainly expired. That leaves a gap of a few minutes a day that is not ready.

Every attempt is recorded before it is sent, so a crash cannot cause repeated calls.
A successful call is evidence of preparation only, never permission to send a claim.
A caller must still hold the separate approval to spend money and to use the key.
"""

import fcntl
import json
import os
import stat
import time
from contextlib import contextmanager
from dataclasses import dataclass

from ciq_api.agent_bedrock_response import parse_bedrock_message
from ciq_api.agent_contracts import canonical_json
from ciq_api.agent_https_transport import (
    BEDROCK_INDIA_HOST,
    BEDROCK_INDIA_MODEL,
    SinglePostHTTPS,
)
from ciq_api.agent_one_shot import (
    BEDROCK_INDIA_PROFILE,
    CapturedOneShotConfig,
    _provider_settings,
)
from ciq_api.agent_private_file import directory, private_object
from ciq_api.assessment import fingerprint

ERROR = "format_preparation_unavailable"
PREPARATION_SECONDS = 120  # Amazon's guide advises waiting at least this long.
PREPARATION_TOKENS = 256
PREPARATION_TEXT = (
    "This is a connection check with no claim. Use QUERY, null amounts, an empty clause "
    "list, the code 00000000 and the explanation: Connection check only, no claim was sent."
)
DAY = 24 * 60 * 60
# Stop trusting the format shortly before it can expire.
READY_SECONDS = DAY - 60
# The 24 hours start somewhere within the call itself, so allow for its full length.
RENEW_SECONDS = DAY + PREPARATION_SECONDS + 60
RETRY_SECONDS = 60 * 60
MAX_DAILY_ATTEMPTS = 3
STATE_FILE = "format-preparation.json"
MAX_STATE_BYTES = 4096


def _require(condition):
    if not condition:
        raise ValueError(ERROR)


@dataclass(frozen=True)
class FormatPreparation:
    body_json: str
    request_digest: str


def preparation_request():
    """The same model, settings and answer format as every claim, without a claim."""
    _, settings, _ = _provider_settings(CapturedOneShotConfig(
        profile=BEDROCK_INDIA_PROFILE, model=BEDROCK_INDIA_MODEL,
        seconds=1, tokens=PREPARATION_TOKENS,
    ))
    body = {**settings, "messages": [{"role": "user", "content": PREPARATION_TEXT}]}
    return FormatPreparation(canonical_json(body), fingerprint(body))


class FormatPreparationPost(SinglePostHTTPS):
    """One POST to Amazon in India that may wait longer, for this fixed request only."""

    __slots__ = ()
    _max_seconds = PREPARATION_SECONDS

    def __init__(self, *, token: str):
        super().__init__(hostname=BEDROCK_INDIA_HOST, token=token,
                         request_sha256=preparation_request().request_digest)

    def send(self, request: FormatPreparation) -> bytes:
        return self.exchange(request.body_json.encode(), timeout=PREPARATION_SECONDS)


def _format_digest():
    """A changed model or answer format needs its own preparation."""
    settings = json.loads(preparation_request().body_json)
    return fingerprint({"model": BEDROCK_INDIA_MODEL, "output_config": settings["output_config"]})


def _time(value):
    _require(type(value) in (int, float) and 0 < value < 1e11)
    return value


def _load(folder):
    """The recorded attempts, or none yet. A damaged record is refused, never repaired."""
    path = folder / STATE_FILE
    if not os.path.lexists(path):
        return [], None
    state = private_object(path, MAX_STATE_BYTES)
    _require(set(state) == {"format", "attempts", "prepared_at"}
             and type(state["format"]) is str and type(state["attempts"]) is list)
    attempts = [_time(value) for value in state["attempts"]]
    _require(len(attempts) <= MAX_DAILY_ATTEMPTS and attempts == sorted(attempts))
    prepared = state["prepared_at"]
    _require(prepared is None or _time(prepared) in attempts)
    if state["format"] != _format_digest():
        prepared = None  # Earlier calls still count towards the daily limit.
    return attempts, prepared


def _save(folder, descriptor, attempts, prepared):
    temporary = STATE_FILE + ".tmp"
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW | os.O_CLOEXEC,
                 0o600, dir_fd=descriptor)
    with os.fdopen(fd, "w") as out:
        out.write(canonical_json({
            "format": _format_digest(), "attempts": attempts, "prepared_at": prepared}))
        out.flush()
        os.fsync(out.fileno())
    os.replace(temporary, STATE_FILE, src_dir_fd=descriptor, dst_dir_fd=descriptor)
    os.fsync(descriptor)


@contextmanager
def _locked(folder):
    """One preparation at a time; yields None when another one is running."""
    _require(folder.is_absolute() and ".." not in folder.parts)
    uid = os.getuid()
    fd = directory(None, "/", uid)
    try:
        # Every folder above must be private too, exactly as reading the record requires.
        # Otherwise a call could be made whose result can never be read back.
        for name in folder.parts[1:]:
            child = directory(fd, name, uid)
            os.close(fd)
            fd = child
        item = os.fstat(fd)
        _require(item.st_uid == uid and stat.S_IMODE(item.st_mode) == 0o700)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield None
        else:
            yield fd
    finally:
        os.close(fd)


def format_ready(folder, now=None) -> bool:
    """Whether a claim may expect a prepared format. Any doubt means no."""
    try:
        now = _time(time.time() if now is None else now)
        _, prepared = _load(folder)
        return prepared is not None and 0 <= now - prepared < READY_SECONDS
    except (ValueError, TypeError, OSError, RecursionError):
        return False


def prepare_format(folder, send, clock=time.time) -> str:
    """Make at most one call, only when it is due. Safe to run every few minutes.

    Returns "not_due", "busy", "prepared" or "failed". `folder` is an existing private
    directory fixed by the operator; `send` is one fresh FormatPreparationPost.send.
    """
    try:
        with _locked(folder) as descriptor:
            if descriptor is None:
                return "busy"
            attempts, prepared = _load(folder)
            now = _time(clock())
            _require(not attempts or now >= attempts[-1])  # A clock set back is refused.
            recent = [value for value in attempts if now - value < DAY]
            if (
                (prepared is not None and now - prepared < RENEW_SECONDS)
                or len(recent) >= MAX_DAILY_ATTEMPTS
                or (recent and now - recent[-1] < RETRY_SECONDS)
            ):
                return "not_due"
            _save(folder, descriptor, [*recent, now], None)
            try:
                message = parse_bedrock_message(send(preparation_request()))
                _require(message.stop_reason in ("end_turn", "max_tokens"))
            except (ValueError, TypeError, OSError, RecursionError):
                return "failed"
            # Counted from before the call, so the format can only last longer than this.
            _save(folder, descriptor, [*recent, now], now)
            return "prepared"
    except (ValueError, TypeError, OSError, RecursionError):
        raise ValueError(ERROR) from None
