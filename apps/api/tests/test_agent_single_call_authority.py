"""Synthetic independently authenticated SQL replies; no network or live consent."""

import hashlib
import os
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from single_call_fixtures import call_material

from ciq_api import agent_single_call_authority as m


@pytest.fixture
def setup():
    pin = call_material()[2].model_copy(update={
        "protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1"})
    s = SimpleNamespace(pin=pin, store=uuid4(), engine=Mock(), db=Mock(), events=[],
                        platform=Mock(), status="fresh", alter=lambda a: a)
    s.platform.admit.side_effect = lambda p: s.events.append("platform") or "fresh"
    def scalar(statement, params):
        s.events.append(params["action"])
        assert str(statement) == (
            "SELECT ciq_agent_history.host(:pin,:store,:capability,:nonce,:action)")
        assert params["pin"] == pin.canonical() and params["store"] == s.store
        answer = {"protocol": "single-call-host-authority-v1", "store_id": str(s.store),
                  "pin_sha256": hashlib.sha256(pin.canonical().encode()).hexdigest(),
                  "capability_sha256": hashlib.sha256(params["capability"].encode()).hexdigest(),
                  "nonce": params["nonce"], "action": params["action"], "status": s.status,
                  "activation": "disabled", "dispatch_allowed": False}
        return s.alter(answer)
    s.db.scalar.side_effect = scalar
    @contextmanager
    def begin():
        s.events.append("begin")
        yield s.db
        s.events.append("commit")
    s.engine.begin.side_effect = begin
    return s


def claim(s):
    return m.ClaimedSingleCallAuthority.claim(
        s.engine, s.pin, store_id=s.store, platform=s.platform)


def test_original_claim_checks_fresh_challenges_commit_and_retirement(setup):
    s = setup
    owned = claim(s)
    assert s.events == ["platform", "begin", "claim", "commit", "platform"]
    assert owned.admit(s.pin) == owned.admit(s.pin) == "fresh"
    params = [call.args[1] for call in s.db.scalar.call_args_list]
    assert len({p["nonce"] for p in params}) == 3
    assert len({p["capability"] for p in params}) == 1
    assert params[0]["capability"] not in repr(owned)
    s.platform.admit.side_effect = AssertionError("cleanup cannot consult platform")
    s.status = "retired"
    assert owned.close() and owned._capability is None
    assert not owned.close() and owned.admit(s.pin) == "denied"
    assert s.db.scalar.call_count == 4


@pytest.mark.parametrize("phase", ["claim", "check"])
@pytest.mark.parametrize("status", ["recovery", "denied", "retired"])
def test_denial_never_becomes_fresh_after_later_good_reply(setup, phase, status):
    s = setup
    if phase == "claim":
        s.status = status
        with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
            claim(s)
        assert s.events[-2:] == ["commit", "platform"]
    else:
        owned = claim(s)
        s.status = status
        assert owned.admit(s.pin) == "denied"
        count = s.db.scalar.call_count
        s.status = "fresh"
        assert owned.admit(s.pin) == "denied" and s.db.scalar.call_count == count


@pytest.mark.parametrize("field,value", [
    ("nonce", "0"*64), ("capability_sha256", "f"*64), ("store_id", str(uuid4())),
    ("pin_sha256", "a"*64), ("dispatch_allowed", 0), ("activation", "enabled"),
    ("action", "claim"), ("protocol", "unknown"), ("extra", True), ("status", True),
])
def test_wrong_or_coercible_reply_permanently_denies_before_commit(setup, field, value):
    s = setup
    owned = claim(s)
    s.events.clear()
    s.alter = lambda answer: {**answer, field: value}
    assert owned.admit(s.pin) == "denied" and "commit" not in s.events
    assert owned.admit(s.pin) == "denied" and s.db.scalar.call_count == 2


@pytest.mark.parametrize("fault", [OSError("PRIVATE failure"), KeyboardInterrupt()])
@pytest.mark.parametrize("phase", ["claim", "check", "retire"])
@pytest.mark.parametrize("where", ["execute", "commit"])
def test_uncertain_commit_or_cancellation_never_retries(setup, fault, phase, where):
    s = setup
    owned = claim(s) if phase != "claim" else None
    before = s.db.scalar.call_count
    if where == "execute":
        s.db.scalar.side_effect = fault
    else:
        @contextmanager
        def begin():
            yield s.db
            raise fault
        s.engine.begin.side_effect = begin
    def run():
        if phase == "claim":
            return claim(s)
        return owned.admit(s.pin) if phase == "check" else owned.close()
    if isinstance(fault, KeyboardInterrupt):
        with pytest.raises(KeyboardInterrupt):
            run()
    elif phase == "claim":
        with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
            run()
    else:
        assert run() in (False, "denied")
    assert s.db.scalar.call_count == before+1
    if owned is not None:
        assert owned.admit(s.pin) == "denied"
        if phase == "retire":
            assert owned._capability is None and not owned.close()


def test_original_process_loss_precedes_engine_and_platform_access(setup, monkeypatch):
    s = setup
    owned = claim(s)
    s.events.clear()
    monkeypatch.setattr(m, "os", SimpleNamespace(getpid=lambda: os.getpid()+1))
    assert owned.admit(s.pin) == "denied" and not s.events
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        owned.close()
    assert not s.events


@pytest.mark.parametrize("bad", ["pin", "store", "platform"])
def test_invalid_scope_or_platform_denies_before_engine(setup, bad):
    s = setup
    if bad == "pin":
        s.pin = s.pin.model_copy(update={"protocol": "prepared-single-provider-call-v1"})
    elif bad == "store":
        s.store = s.pin.database_id
    else:
        s.platform.admit.side_effect = lambda p: "recovery"
    with pytest.raises(ValueError, match="^"+m.ERROR+"$"):
        claim(s)
    s.engine.begin.assert_not_called()


@pytest.mark.parametrize("kind", ["elapsed", "backwards", "wall"])
def test_late_or_discontinuous_reply_never_grants_admission(setup, monkeypatch, kind):
    s = setup
    owned = claim(s)
    times = iter([100, 103 if kind == "elapsed" else 99 if kind == "backwards" else 100])
    walls = iter([100, 102 if kind == "wall" else 100])
    monkeypatch.setattr(m.time, "monotonic", lambda: next(times))
    monkeypatch.setattr(m.time, "time", lambda: next(walls))
    assert owned.admit(s.pin) == "denied"
    assert s.events[-1] == "commit"  # Late detection does not claim rollback/preemption.


def test_post_commit_platform_revocation_never_grants_admission(setup):
    s = setup
    owned = claim(s)
    s.platform.admit.side_effect = ["fresh", "recovery"]
    assert owned.admit(s.pin) == "denied" and s.events[-1] == "commit"
