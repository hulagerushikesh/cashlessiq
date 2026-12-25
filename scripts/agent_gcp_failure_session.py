"""Drive the two failure-probe phases on the live pair from the private controller.

The controller owns every cloud call and passes itself in as `ctl`. Nothing here
enrols an attempt, writes an outside record or contacts a provider, so the retained
records must read back exactly as they were before the session.
"""

import json
import re
import secrets
from datetime import UTC, datetime
from time import monotonic, sleep, time
from urllib.parse import quote

# The probe also prints quotes, apostrophes and square brackets. The receipt filter of
# the publication sessions would silently drop those lines, including most failures.
MARKER = re.compile(r"(PASS|FAIL): [A-Za-z0-9 .,:/;()'\"\[\]_-]{1,220}")
PHASES = ("refusals", "expiries")
APP_PROBE = "sudo -n /bin/bash /run/ciq-full-live/app.sh probe-"
HISTORY_OPEN = "sudo -n /bin/bash /run/ciq-full-history-input/history.sh open"
CONSISTENT, PROPAGATION_SECONDS = 3, 180


def markers(raw):
    if not isinstance(raw, bytes):
        return []
    return [line for line in raw.decode("utf-8", errors="replace").splitlines()
            if MARKER.fullmatch(line)]


def expiries(phase, now):
    """Database expiries inside the windows that `arm_refusal_probe_sql` admits."""
    if phase == "expiries":
        return {"writer": now + 200, "recovery": now - 60, "host": now + 36}
    return dict.fromkeys(("writer", "recovery", "host"), now + 112)


def witness_token(ctl):
    endpoint = ("/v1/projects/-/serviceAccounts/"
                + quote(ctl.ORIG["service_account"], safe="") + ":generateAccessToken")
    code, grant = ctl.gcp_request(
        "iamcredentials.googleapis.com", endpoint, ctl.mint_delegator(),
        {"scope": ["https://www.googleapis.com/auth/devstorage.read_write"],
         "lifetime": "120s"})
    ctl.check(code == 200 and set(grant) == {"accessToken", "expireTime"},
              "scoped setup probe issuance refused")
    return grant["accessToken"], datetime.fromisoformat(grant["expireTime"])


def scoped_ready(ctl):
    """Wait until the witness account reaches its own record and no older one.

    Google applies a changed scope gradually, so one good answer is not enough.
    """
    retained = ctl.PROFILE["retired_witness"]
    older = ctl.PROFILE["older_retired_witnesses"][-1]["name"]
    token, expiry = witness_token(ctl)
    until, agreed = monotonic() + PROPAGATION_SECONDS, 0
    while monotonic() < until:
        if (expiry - datetime.now(UTC)).total_seconds() < 20:
            token, expiry = witness_token(ctl)
        own, doc = ctl.gcp_request(
            "storage.googleapis.com", ctl.head_path(retained["name"]), token)
        other, _ = ctl.gcp_request("storage.googleapis.com", ctl.head_path(older), token)
        ctl.check(own in (200, 403) and other in (200, 403), "unexpected scope response")
        ctl.check(own == 403 or doc == retained, "retained outside record changed")
        agreed = agreed + 1 if (own, other) == (200, 403) else 0
        if agreed == CONSISTENT:
            ctl.save("scoped-ready.json", {"selected_read_verified": True,
                                           "previous_denied_by_scope": True})
            ctl.say("PASS: exact-object scope propagated; older record refused")
            return
        sleep(4)
    raise RuntimeError("exact object scope did not propagate within the bounded setup window")


def outside_unchanged(ctl):
    """Read only: this session never writes an outside record."""
    doc, head = ctl.read_head(ctl.selected())
    ctl.check(doc == ctl.PROFILE["retired_witness"] and head.status == "denied",
              "outside record changed during the failure session")
    ctl.save("outside-unchanged.json", doc)
    ctl.say("PASS: outside record is exactly the retained denied one")


def phase(ctl, name):
    """Arm, probe and retire one credential window. Returns the probe's exit code."""
    passwords = {role: secrets.token_hex(32) for role in ctl.history_sql.ROLES}
    # The expiry phase never calls Google, so it gets no real token at all.
    token = ctl.mint_delegator() if name == "refusals" else secrets.token_urlsafe(48)
    windows = expiries(name, int(time()))
    try:
        ctl.history_step("arm-" + name, "arm", ctl.history_sql.arm_refusal_probe_sql(
            passwords, windows, skewed=name == "expiries",
            previous=ctl.retained_histories()))
        return ctl.remote(
            ctl.APP, "probe-" + name, APP_PROBE + name,
            data=json.dumps({"passwords": passwords, "expiries": windows,
                             "token": token}).encode(), timeout=75, expect=False)
    finally:
        # A failed arming may still have committed, so always close what it could open.
        ctl.history_step("retire-" + name, "disarm",
                         ctl.history_sql.retire_sql(previous=ctl.retained_histories()))


def journey(ctl):
    selection = json.loads((ctl.BASE / "interrupted-input.json").read_text())["selection"]
    retained = ctl.PROFILE["retired_witness"]
    ctl.check(selection["key"] == retained["name"]
              and selection["store"] == ctl.PROFILE["identity"]["installation"]["store_id"],
              "selected record is not the retained one")
    ctl.save("selection.json", selection)
    outside_unchanged(ctl)
    ctl.stage_scope(selection)
    scoped_ready(ctl)
    ctl.remote(ctl.HISTORY, "open", HISTORY_OPEN, timeout=40)
    ctl.fire(True)
    # Both phases run even if the first reports a finding: one start, all the evidence.
    codes = {name: phase(ctl, name) for name in PHASES}
    ctl.fire(False)
    outside_unchanged(ctl)
    ctl.save("failure-probe-result.json", codes)
    failed = [name for name in PHASES if codes[name]]
    ctl.check(not failed, "failure probe reported a finding in " + " and ".join(failed))
    ctl.say("PASS: every failure case refused on the live pair; nothing was written outside")
