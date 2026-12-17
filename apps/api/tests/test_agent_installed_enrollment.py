"""Protected selection schema and original file identity; no OS attestation."""

import hashlib
import json
import os
import stat
from dataclasses import asdict, replace
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from single_call_fixtures import call_material
from test_agent_history_credentials import profiles

from ciq_api import agent_installed_enrollment as m


@pytest.fixture
def public(monkeypatch):
    s = SimpleNamespace()
    pin = call_material()[2].model_copy(
        update={"protocol": "prepared-single-provider-call-v2", "address_ipv4": "1.1.1.1"}
    )
    sql, witness = profiles()
    ca = "DUMMY public CA"
    ca_sha = hashlib.sha256(ca.encode()).hexdigest()
    sql = tuple(replace(p, ca_sha256=ca_sha) for p in sql)
    witness = replace(
        witness, pin_sha256=hashlib.sha256(pin.canonical().encode()).hexdigest(), ca_sha256=ca_sha
    )
    s.record = b"DUMMY public installed inventory"
    s.document = {
        "schema": "ciq-installed-enrollment-v1",
        "boot_id": str(uuid4()),
        "os_release_sha256": "a" * 64,
        "pin": json.loads(pin.canonical()),
        "history_profiles": [{**asdict(p), "store_id": str(p.store_id)} for p in sql],
        "witness_profile": {**asdict(witness), "store_id": str(witness.store_id)},
        "iam_profile": {
            "service_account": "ciq-witness@cashlessiq-dev-rush.iam.gserviceaccount.com",
            "ca_sha256": ca_sha,
        },
        "history_ca_pem": ca,
        "witness_ca_pem": ca,
        "iam_ca_pem": ca,
        "runtime": {
            "revision": "b" * 40,
            "wheel_manifest_sha256": "c" * 64,
            "native_manifest_sha256": "d" * 64,
            "record_sha256": hashlib.sha256(s.record).hexdigest(),
        },
        "ready_sha256": "e" * 64,
        "operator": {
            "unit": "ciq-single-attempt-" + "f" * 32 + ".service",
            "invocation_id": "a" * 32,
        },
    }
    s.attempt = Mock(check=Mock(return_value=True))
    s.owner = m.InstalledEnrollment()

    def opened(parent, name, *, directory, maximum=None):
        if directory:
            return 999, None
        return 999, s.record if name == "runtime.json" else json.dumps(s.document).encode()

    monkeypatch.setattr(s.owner, "_open", opened)
    # Observable OS custody is tested separately below; schema test must remain
    # portable and cannot label this synthetic answer production attestation.
    monkeypatch.setattr(s.owner, "admit", Mock(return_value="fresh"))
    monkeypatch.setattr(m, "sys", SimpleNamespace(platform="linux"))
    monkeypatch.setattr(
        m, "os", SimpleNamespace(getresuid=lambda: (0, 0, 0), getresgid=lambda: (0, 0, 0))
    )
    return s


def test_fixed_schema_parses_all_pins_and_no_code_selector(public):
    s = public
    assert s.owner.load(s.attempt) is s.owner
    assert s.owner.pin.canonical() == json.dumps(
        s.document["pin"], sort_keys=True, separators=(",", ":")
    )
    assert [p.channel for p in s.owner.history_profiles] == ["writer", "recovery", "host"]
    assert s.owner.record == s.record and s.owner.admit.call_count == 1


@pytest.mark.parametrize(
    "fault",
    [
        "extra-code",
        "missing",
        "swapped-channel",
        "wrong-ca",
        "wrong-pin",
        "wrong-store",
        "wrong-account",
        "wrong-record",
        "wrong-boot-format",
        "zero-invocation",
    ],
)
def test_substituted_or_incomplete_enrollment_denies_before_admission(public, fault):
    s = public
    doc = s.document
    if fault == "extra-code":
        doc["module"] = "attacker.run"
    elif fault == "missing":
        del doc["operator"]
    elif fault == "swapped-channel":
        doc["history_profiles"].reverse()
    elif fault == "wrong-ca":
        doc["iam_ca_pem"] += " changed"
    elif fault == "wrong-pin":
        doc["pin"]["approval_sha256"] = "f" * 64
    elif fault == "wrong-store":
        doc["history_profiles"][0]["store_id"] = str(uuid4())
    elif fault == "wrong-account":
        doc["iam_profile"]["service_account"] = "ciq-witness@unrelated.iam.gserviceaccount.com"
    elif fault == "wrong-record":
        doc["runtime"]["record_sha256"] = "f" * 64
    elif fault == "wrong-boot-format":
        doc["boot_id"] = "unknown"
    else:
        doc["operator"]["invocation_id"] = "0" * 32
    with pytest.raises((ValueError, TypeError)):
        s.owner.load(s.attempt)
    assert not s.owner.admit.called


def test_original_file_replacement_is_denied_even_with_identical_bytes(tmp_path, monkeypatch):
    path = tmp_path / "enrollment.json"
    path.write_bytes(b"original")
    path.chmod(0o600)
    original_stat, original_fstat = os.stat, os.fstat

    def root(info):
        return SimpleNamespace(
            **{
                name: 0 if name in ("st_uid", "st_gid") else getattr(info, name)
                for name in dir(info)
                if name.startswith("st_")
            }
        )

    monkeypatch.setattr(os, "stat", lambda *a, **kw: root(original_stat(*a, **kw)))
    monkeypatch.setattr(os, "fstat", lambda *a, **kw: root(original_fstat(*a, **kw)))
    owner = m.InstalledEnrollment()
    try:
        owner._open(None, str(path), directory=False, maximum=64)
        owner.document, owner.pin, owner.attempt = {}, object(), Mock(check=Mock(return_value=True))
        # Exercise original identity checks without reaching any OS file reads.
        pin_type = type(owner.pin)
        monkeypatch.setattr(m, "ReviewedCallPin", pin_type)
        replacement = tmp_path / "replacement"
        replacement.write_bytes(b"original")
        replacement.chmod(0o600)
        replacement.replace(path)
        with pytest.raises(ValueError):
            owner.admit(owner.pin)
    finally:
        owner.close()


def test_journal_selects_receipt_owned_retained_leaf(monkeypatch):
    owner = m.InstalledEnrollment()
    owner.pin = object()
    monkeypatch.setattr(owner, "admit", lambda _: "fresh")
    opened = []

    def open_path(parent, name, *, directory, receipt_directory=False):
        opened.append((parent, name, directory, receipt_directory))
        return len(opened), None

    monkeypatch.setattr(owner, "_open", open_path)
    monkeypatch.setattr(os, "fstat", lambda _: SimpleNamespace(st_mode=stat.S_IFDIR | 0o755))
    assert owner.journal() == len(m.JOURNAL.parts)
    assert [entry[1] for entry in opened] == list(m.JOURNAL.parts)
    assert opened[-1] == (len(opened) - 1, "retained", True, True)
    assert not any(entry[3] for entry in opened[:-1])


def test_receipt_directory_identity_allows_transaction_changes_and_refuses_replacement(tmp_path):
    retained = tmp_path / "retained"
    retained.mkdir(mode=0o700)
    original = m.identity(retained.stat(), mutable_directory=True)
    (retained / "single-call.sqlite3-journal").touch()
    assert m.identity(retained.stat(), mutable_directory=True) == original
    (retained / "single-call.sqlite3-journal").unlink()
    retained.rename(tmp_path / "old-retained")
    retained.mkdir(mode=0o700)
    assert m.identity(retained.stat(), mutable_directory=True) != original
