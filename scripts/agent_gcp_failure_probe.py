"""Exercise authentication and scope failures inside one original PID 1 unit.

Standalone and test-only. It runs with `python -I` against the installed release, with
no enrolled attempt, no provider and no patient data, so a refusal can never become a
publication. Every case uses the installed one-shot issuer with its limits unchanged.
Observers count real SQL logins, token requests and Google status codes; they never
change an answer. Output names stages and counts only, never a value.

Phases, each its own unit with its own credential window:
  refusals  one ordinary issue as the control, then each refused variation of it
  expiries  logins whose database expiry is too far away, too near or already past
"""

import gc
import http.client
import json
import re
import secrets
import sys
import time
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import psycopg
from ciq_api import agent_history_live_backend as live
from ciq_api.agent_history_broker import binding
from ciq_api.agent_history_connection import AuthenticatedHistoryEngine, HistoryConnectionProfile
from ciq_api.agent_history_credentials import enrollment_digest
from ciq_api.agent_history_gcs_witness import (
    WRITE_SPACING_SECONDS,
    GCSHistoryWitness,
    GCSWitnessProfile,
)
from ciq_api.agent_history_issuer import ERROR, SECONDS, OwnedHistoryCredentialIssuer
from ciq_api.agent_linux_abi import os
from ciq_api.agent_single_call_boundary import OwnedSingleCallBoundary
from pydantic import SecretStr
from sqlalchemy import text

BASE = Path("/run/ciq-failure-live")
CHANNELS = ("writer", "recovery", "host")
INPUT = {"passwords", "expiries", "token"}
HOLD = SECONDS + 0.2


class Failure(Exception):
    pass


def check(value, reason):
    if not value:
        raise Failure(reason)


class Observer:
    """Count what really left this process; pass every call and answer through."""

    def __init__(self):
        self.logins, self.mints, self.statuses, self.hold = [], 0, [], 0.0
        connect, mint = psycopg.connect, live.mint_witness_token
        getresponse = http.client.HTTPSConnection.getresponse

        def counted_connect(*args, **kwargs):
            try:
                connection = connect(*args, **kwargs)
            except BaseException:
                self.logins.append(False)
                raise
            self.logins.append(True)
            return connection

        def counted_mint(*args, **kwargs):
            self.mints += 1
            # Lateness only: the real request still runs and its answer is returned.
            time.sleep(self.hold)
            return mint(*args, **kwargs)

        def counted_response(connection):
            response = getresponse(connection)
            self.statuses.append(response.status)
            return response

        psycopg.connect, live.mint_witness_token = counted_connect, counted_mint
        http.client.HTTPSConnection.getresponse = counted_response

    def take(self):
        seen = (self.logins, self.mints, self.statuses)
        self.logins, self.mints, self.statuses = [], 0, []
        return seen


def descriptors():
    return len(list(Path("/proc/self/fd").iterdir()))


class Session:
    def __init__(self, boundary, config, private, history_ca, google_ca):
        principals = {p["channel"]: p for p in config["identity"]["principals"]}
        installation = config["identity"]["installation"]
        self.profiles = tuple(HistoryConnectionProfile(
            config["hostname"], config["history_ip"], config["port"],
            installation["database_name"], int(installation["database_oid"]),
            principals[channel]["login_name"], int(principals[channel]["login_oid"]),
            UUID(installation["store_id"]), channel, config["ca_sha256"],
        ) for channel in CHANNELS)
        google = sha256(google_ca).hexdigest()
        self.witness = GCSWitnessProfile(
            config["bucket"], UUID(installation["store_id"]), config["pin"], google)
        self.missing = replace(self.witness, pin_sha256=config["missing_pin"])
        self.iam = live.IAMWitnessTokenProfile(config["witness"], google)
        self.unauthorised = live.IAMWitnessTokenProfile(config["unauthorised"], google)
        self.boundary, self.history_ca, self.google_ca = boundary, history_ca, google_ca
        self.passwords = [private["passwords"][channel] for channel in CHANNELS]
        self.expiries = [private["expiries"][channel] for channel in CHANNELS]
        self.token, self.seen = private["token"], Observer()

    def issue(self, *, profiles=None, passwords=None, expiry=None, token=None, iam=None,
              request_sha256=None, hold=0.0):
        """One fresh one-shot issuer. Returns (issuer, selected, descriptor, grants, seconds)."""
        profiles = profiles or self.profiles
        grants = []

        def bootstrap(request):
            return live.DelegatedCredentialBootstrap(
                request_sha256 or request.sha256, expiry or self.expiries[0],
                tuple(map(SecretStr, passwords or self.passwords)),
                SecretStr(token or self.token))

        backend = live.DelegatedHistoryCredentialBackend(
            self.boundary, history_profiles=profiles, witness_profile=self.witness,
            history_ca_pem=self.history_ca, iam_profile=iam or self.iam,
            iam_ca_pem=self.google_ca, acquire_bootstrap=bootstrap)

        def issue(request):
            grant = backend(request)
            grants.append(grant)
            return grant

        enrollment = enrollment_digest(profiles, self.witness)
        issuer = OwnedHistoryCredentialIssuer(
            self.boundary, pin_sha256=self.witness.pin_sha256, enrollment_sha256=enrollment,
            issue=issue, admit=lambda: "fresh")
        selected = binding(self.witness.pin_sha256, enrollment, *self.boundary.broker_binding())
        self.seen.take()
        self.seen.hold, before, started = hold, descriptors(), time.monotonic()
        try:
            descriptor = issuer(selected)
        except ValueError as error:
            check(str(error) == ERROR, "refused outside the issuer")
            descriptor = None
        finally:
            self.seen.hold = 0.0
            backend.close()
        if descriptor is None:
            # An unread refusal owns its socket until the error that names it is released.
            gc.collect()
            check(descriptors() == before, "a refused issue left a descriptor open")
        return issuer, selected, descriptor, grants, time.monotonic() - started

    def refuse(self, label, *, logins, mints, statuses, completed=False, **variation):
        issuer, selected, descriptor, grants, seconds = self.issue(**variation)
        if descriptor is not None:
            os.close(descriptor)
            raise Failure("a capsule was issued")
        seen = self.seen.take()
        check(seen == (logins, mints, statuses), "unexpected activity " + repr(seen))
        check(bool(grants) is completed, "unexpected backend completion")
        # A refused issuer is spent: asking again must reach nothing at all.
        try:
            os.close(issuer(selected))
        except ValueError:
            check(self.seen.take() == ([], 0, []), "a spent issuer tried again")
        else:
            raise Failure("a spent issuer issued")
        issuer.close()
        print(f"PASS: {label}: logins {logins.count(True)} accepted, {logins.count(False)} refused,"
              f" token requests {mints}, Google {statuses}, {seconds * 1000:.0f} ms", flush=True)

    def control(self):
        """Prove the same inputs work, so a later refusal is about its one change."""
        issuer, selected, descriptor, grants, seconds = self.issue()
        seen = self.seen.take()
        check(descriptor is not None, "the ordinary issue was refused " + repr(seen))
        os.close(descriptor)
        check(seen == ([True] * 3, 1, [200]) and len(grants) == 1,
              "unexpected control activity " + repr(seen))
        try:
            os.close(issuer(selected))
        except ValueError:
            check(self.seen.take() == ([], 0, []), "a used issuer tried again")
        else:
            raise Failure("a used issuer issued twice")
        issuer.close()
        print(f"PASS: ordinary issue in {seconds * 1000:.0f} ms; its second use refused",
              flush=True)
        return grants[0].access_token.get_secret_value()

    def client(self, profile, token):
        return GCSHistoryWitness(profile, ca_pem=self.google_ca, access_token=lambda: token)

    def fenced(self, label, client, action, expected):
        self.seen.take()
        try:
            action()
        except ValueError:
            pass
        else:
            raise Failure("the outside record client accepted it")
        statuses = self.seen.take()[2]
        check(len(statuses) == 1 and statuses[0] in expected,
              "unexpected Google status " + repr(statuses))
        try:
            client.read()
        except ValueError:
            check(self.seen.take()[2] == [], "a fenced client asked again")
        else:
            raise Failure("a fenced client answered")
        print(f"PASS: {label}: Google {statuses[0]}, client fenced without another request",
              flush=True)

    def outside_record(self, token):
        client = self.client(self.missing, token)
        try:
            # Google answers 403 when the caller may not even learn that it is missing.
            self.fenced("missing outside record", client, client.read, (403, 404))
        finally:
            client.close()
        reader = self.client(self.witness, token)
        try:
            original = reader.read()
        finally:
            reader.close()
        # Rewriting identical denied content: harmless even if a precondition were ignored.
        check(original.head.status == "denied", "the outside record is not a retired one")
        for label, stale in (
            ("wrong generation", replace(original, generation=original.generation + 1)),
            ("wrong metageneration", replace(original, metageneration=original.metageneration + 1)),
        ):
            # Google limits writes to one name; a 429 would hide the answer being tested.
            time.sleep(WRITE_SPACING_SECONDS)
            client = self.client(self.witness, token)
            try:
                self.fenced(label, client, lambda c=client, s=stale: c.replace(s, original.head),
                            (412,))
            finally:
                client.close()
        reader = self.client(self.witness, token)
        try:
            check(reader.read() == original, "the outside record changed")
        finally:
            reader.close()
        print("PASS: outside record unchanged and still denied", flush=True)


def refusals(session):
    accepted, wrong = [True] * 3, secrets.token_hex(32)
    writer, recovery, host = session.profiles
    swapped = (replace(writer, login_name=recovery.login_name, login_oid=recovery.login_oid),
               replace(recovery, login_name=writer.login_name, login_oid=writer.login_oid), host)
    first, second, third = session.passwords
    yield "control"
    token = session.control()
    yield "request"
    session.refuse("bootstrap for another request", logins=[], mints=0, statuses=[],
                   request_sha256=wrong)
    yield "channel"
    session.refuse("valid logins on each other's channel", logins=[True], mints=0, statuses=[],
                   profiles=swapped, passwords=(second, first, third))
    yield "password"
    session.refuse("wrong password after an accepted login", logins=[True, False], mints=0,
                   statuses=[], passwords=(first, wrong, third))
    yield "expiry"
    session.refuse("declared expiry differs from the database", logins=[True], mints=0,
                   statuses=[], expiry=session.expiries[0] - 1)
    yield "token"
    session.refuse("rejected delegation token", logins=accepted, mints=1, statuses=[401],
                   token=secrets.token_urlsafe(48))
    yield "authority"
    session.refuse("no authority over the account", logins=accepted, mints=1, statuses=[403],
                   iam=session.unauthorised)
    yield "late"
    session.refuse(f"completed after the {SECONDS:.0f}-second limit", logins=accepted, mints=1,
                   statuses=[200], completed=True, hold=HOLD)
    yield "record"
    session.outside_record(token)


def lease(session, index, declared):
    """Return whether the login was accepted; the lease itself must be refused."""
    profile, entered = session.profiles[index], False
    engine = AuthenticatedHistoryEngine.prepare(
        profile, ca_pem=session.history_ca, password=session.passwords[index])
    try:
        with engine.begin() as db:
            entered = True
            db.scalar(text("SELECT ciq_agent_history.credential_lease(:s,:c,:n,:e)"), {
                "s": profile.store_id, "c": profile.channel, "n": secrets.token_hex(32),
                "e": declared})
    except ValueError:
        return entered
    finally:
        engine.close()
    raise Failure("an out-of-range expiry was accepted")


def expiries(session):
    far, past, near = session.expiries
    yield "far"
    check(far - time.time() > 120, "the far expiry is not far")
    check(lease(session, 0, far), "the far login itself was refused")
    session.refuse("in-range claim over a login that lasts too long", logins=[True], mints=0,
                   statuses=[], expiry=int(time.time()) + 100)
    print("PASS: login that lasts too long cannot be leased", flush=True)
    yield "past"
    check(past < time.time(), "the past expiry is not past")
    check(not lease(session, 1, past), "an expired login was accepted")
    print("PASS: expired login refused by the database", flush=True)
    yield "near"
    check(near - time.time() < 45, "the near expiry is not near")
    # Either answer is a refusal; say which one the clock produced.
    entered = lease(session, 2, near)
    print("PASS: nearly expired login refused " + ("at its lease" if entered else "at login"),
          flush=True)
    check(session.seen.take()[1] == 0, "a token was requested")


PHASES = {"refusals": refusals, "expiries": expiries}


def protected(raw):
    check(0 < len(raw) <= 16000, "input size")
    private = json.loads(raw)
    check(type(private) is dict and set(private) == INPUT
          and set(private["passwords"]) == set(private["expiries"]) == set(CHANNELS)
          and all(type(v) is str and re.fullmatch(r"[0-9a-f]{64}", v)
                  for v in private["passwords"].values())
          and all(type(v) is int for v in private["expiries"].values()), "input shape")
    return private


def main():
    check(len(sys.argv) == 2 and sys.argv[1] in PHASES, "phase")
    boundary = OwnedSingleCallBoundary.acquire()  # Before any private input or network.
    stage, started = "protected host", time.monotonic()
    try:
        check(not any(key.startswith("PG") for key in os.environ), "database environment")
        check(Path("/proc/swaps").read_text().count("\n") == 1, "swap")
        check(Path("/proc/sys/fs/suid_dumpable").read_text().strip() == "0", "dumps")
        check(not Path("/proc/sys/kernel/core_pattern").read_text().startswith("|"), "core pipe")
        check(os.statvfs("/opt/cashlessiq-agent").f_flag & os.ST_RDONLY, "writable runtime")
        stage = "protected input"
        private = protected(sys.stdin.buffer.read(16001))
        session = Session(boundary, json.loads((BASE / "profile.json").read_text()), private,
                          (BASE / "history-ca.crt").read_bytes(),
                          (BASE / "google-ca.crt").read_bytes())
        steps = PHASES[sys.argv[1]](session)
        while (step := next(steps, None)) is not None:
            stage = step
        print(f"PASS: phase {sys.argv[1]} complete in {time.monotonic() - started:.1f} s",
              flush=True)
        return 0
    except Failure as error:
        print(f"FAIL: {stage} ({error})", flush=True)
    except Exception as error:
        print(f"FAIL: {stage} ({type(error).__name__})", flush=True)
    finally:
        boundary.close()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
