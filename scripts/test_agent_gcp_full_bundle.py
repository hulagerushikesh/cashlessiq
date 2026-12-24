"""Rehearse the live guest protocol using two isolated disposable databases.

The actual guest operator, pinned runtime, SQL renderers, original unit pair,
descriptor relay, restore and operator protocol run together. Only the Google
endpoint and history machine are modeled by local disposable TLS services.
"""

import hashlib
import json
import os
import secrets
import subprocess
import sys
from contextlib import ExitStack
from pathlib import Path
from time import time
from urllib.parse import quote, urlencode
from uuid import UUID, uuid4

from scripts import agent_gcp_full_guest as guest
from scripts import test_agent_installed_pair as pair
from scripts.agent_test_pair_protocol import PairStream
from scripts.agent_test_pair_units import INSTALL, RUNTIME_PYTHON, run, write
from scripts.agent_test_tcp_relay import IsolatedRelay
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_runtime import mount, unmount
from scripts.verify_agent_acceptance_artifacts import fixture_release

BASE = guest.BASE
PINS = fixture_release()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def stage(record):
    from scripts.package_agent_review import committed_files

    for name, raw in committed_files(PINS.revision).items():
        if name.startswith("apps/api/migrations/") or name in {
            "deploy/agent-controller/scope-capture.sql",
            "deploy/agent-controller/single-call.sql",
            "deploy/agent-controller/systemd/ciq-single-attempt.service.example",
        }:
            path = guest.REVIEWED / name
            path.parent.mkdir(parents=True, exist_ok=True)
            write(path, raw)
    guest.RECORD.parent.mkdir(parents=True)
    write(guest.RECORD, record.read_bytes())
    write(BASE / "operator-approval.json", b'{"fixture":true}')


def interrupted_fixture_rehearsal(pin, ready):
    """Review and preserve the separate synthetic journal from an interrupted run."""
    import base64
    import shutil
    from unittest.mock import patch

    from ciq_api.agent_single_call_journal import SingleCallJournal
    from ciq_api.agent_single_call_recovery import retain_single_call_history

    from scripts import agent_test_interrupted_fixture as interrupted

    rehearsal = BASE / "interrupted-rehearsal"
    rehearsal.mkdir(mode=0o700)
    runtime, config, journal = (rehearsal / name for name in ("runtime", "config", "journal"))
    runtime.mkdir(mode=0o755)
    runtime.chmod(0o755)
    config.mkdir(mode=0o700)
    write(config / "runtime.json", guest.RECORD.read_bytes())
    journal.mkdir(mode=0o755)
    journal.chmod(0o755)
    parent = journal / "single-call"
    parent.mkdir(mode=0o755)
    parent.chmod(0o755)
    leaf = parent / "retained"
    SingleCallJournal.provision(leaf, pin)
    for path in (leaf, *leaf.iterdir()):
        os.chown(path, 53003, 53003)
    with (
        patch.multiple(interrupted, RUNTIME=runtime, CONFIG=config, JOURNAL=journal, VOLATILE=()),
        patch.object(interrupted, "fixture_identities", return_value=[]),
        patch.object(interrupted, "stopped_container", return_value=None),
        interrupted.capture() as receipt,
    ):
        image = base64.b64decode(receipt["journal_image"], validate=True)
        assert retain_single_call_history(image, pin) == ready["record"].encode()
        assert receipt["runtime_sha256"] == PINS.runtime
        try:
            interrupted.archive(receipt, "0" * 64)
        except RuntimeError:
            assert journal.exists() and config.exists() and runtime.exists()
        else:
            raise AssertionError("Incorrect archive digest accepted")
        digest = sha(interrupted.canonical(receipt))
        interrupted.archive(receipt, digest)
        assert not any(path.exists() for path in (runtime, config, journal))
        archived = rehearsal / (journal.name + "-interrupted-" + digest[:24]) / journal.name
        assert (archived / "single-call/retained/single-call.sqlite3").read_bytes() == image
    shutil.rmtree(rehearsal)
    print("PASS: exact interrupted READY journal archived; mismatched digest refused", flush=True)


def refused(action, label):
    try:
        action()
    except RuntimeError:
        return
    raise AssertionError(label)


def followup_eligibility(history, old_pin, evidence):
    """Enroll two more synthetic pins without modifying any retired attempt.

    The second round starts with two retained attempts. That is what the live
    history database holds, and what no earlier rehearsal had covered.
    """
    retained = [evidence]
    for name in ("followup-journal", "second-followup-journal"):
        retained.append(enroll_after(history, old_pin, retained, BASE / name))
    print("PASS: two fresh synthetic enrollments preserved all prior retired SQL evidence; "
          "a history that left one out was refused", flush=True)


def enroll_after(history, old_pin, retained, directory):
    import shutil
    from copy import deepcopy

    from ciq_api.agent_single_call_journal import SingleCallJournal
    from ciq_api.agent_single_call_recovery import retain_single_call_history

    from scripts import agent_gcp_full_history as statements

    store = retained[0]["installation"]["store_id"]
    new_pin = old_pin.model_copy(update={name: uuid4() for name in (
        "grant_id", "database_id", "epoch_id", "operation_id", "submission_id"
    )})
    journal = SingleCallJournal.provision(directory, new_pin)
    record = retain_single_call_history(journal.path.read_bytes(), new_pin).decode()
    epoch = secrets.token_hex(32)
    changed = deepcopy(retained)
    changed[0]["checkpoint"]["epoch"] = secrets.token_hex(32)
    # Every wrong account of what the database still holds must be refused.
    wrong = {"changed retired cursor": changed}
    if len(retained) > 1:
        wrong |= {"only the newest": retained[-1:], "only the oldest": retained[:1]}

    def audit(previous):
        return pair.sql(history, statements.retired_audit_sql(
            f"SELECT NOT (false {statements.EMPTY_HISTORY})", previous, store))

    def seed(previous):
        return json.loads(pair.sql(history, statements.seed_sql(
            new_pin, record, store, epoch, previous=previous)))

    def arm(previous):
        # Exercise the scoped SQL admission guard in the offline loopback fixture.
        passwords = {role: secrets.token_hex(32) for role in statements.ROLES}
        query = statements.arm_sql(new_pin, passwords, int(time()) + 112,
                                   recovery=False, previous=previous)
        pair.sql(history, query.replace("<> '10.42.0.3'", "<> '127.0.0.1'"))

    def deny(previous):
        return pair.sql(history, statements.deny_consent_sql(new_pin, previous=previous))

    def retire(previous):
        return pair.sql(history, statements.retire_sql(previous=previous))

    system_identifier = pair.sql(history,
                                 "SELECT system_identifier::text FROM pg_control_system();")

    def capture(previous):
        query = statements.retired_evidence_sql(
            new_pin, store, int(retained[0]["installation"]["database_oid"]),
            system_identifier, previous=previous,
        )
        return json.loads(pair.sql(history, query.replace(
            "current_setting('listen_addresses')<>''",
            "current_setting('listen_addresses')<>'127.0.0.1'",
        ).replace("'ciq_history'", f"'{pair.DATABASE}'")))

    proof = "SELECT " + statements.retained_attempts(retained, store).proof
    assert audit(retained) == "t"
    for label, account in wrong.items():
        assert audit(account) == "f", label
        refused(lambda value=account: seed(value), label + " accepted for enrollment")
    initial = seed(retained)
    assert initial["sequence"] == 0 and initial["epoch"] == epoch
    current = json.loads(pair.sql(history, statements.readback_sql(new_pin, store)))
    assert current["records"] == 1 and current["claims"] == 0 and current["consent"] is True
    assert current["record"] == record
    assert pair.sql(history, proof) == "t"
    for label, account in wrong.items():
        refused(lambda value=account: arm(value), label + " accepted for admission")
    arm(retained)
    assert pair.sql(history, statements.disarm_sql()) == "t"
    assert deny(retained) == "t"
    assert retire(retained) == "t"
    # Both statements only repeat their own idempotent stop before they answer.
    for label, account in wrong.items():
        assert deny(account) == "f" and retire(account) == "f", label
        refused(lambda value=account: capture(value), label + " accepted as evidence")
    captured = capture(retained)
    assert captured["attempt"]["pin"] == new_pin.canonical()
    assert captured["attempt"]["fenced"] and not captured["consent"]
    assert [item["raw"] for item in captured["records"]] == [record]
    assert captured["checkpoint"]["sequence"] == 0 and captured["claims"] == 0
    assert pair.sql(history, proof) == "t"
    shutil.rmtree(journal.directory)
    return captured


def outer(history, clinical, namespace):
    from ciq_api.agent_contracts import canonical_json
    from ciq_api.agent_history_gcs_witness import FIELDS, GCSHistoryWitness, GCSWitnessProfile
    from ciq_api.agent_history_witness import WitnessHead, deny_history_witness

    from scripts import agent_gcp_full_history as statements

    tls = BASE / "outer-tls"
    tls.mkdir()
    ca, leaf, key = pair.certificates(tls)
    store = pair.setup_database(history, leaf, key, enrolled=True)
    identity = json.loads(
        pair.sql(
            history,
            "SELECT jsonb_build_object('installation',"
            "(SELECT to_jsonb(i) FROM ciq_agent_history.installation i),'principals',"
            "(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel) FROM ciq_agent_history.principal p));",
        )
    )
    write(
        BASE / "profile.json",
        json.dumps(
            {
                "identity": identity,
                "hostname": pair.PG_HOST,
                "bucket": "ciq-offline-pair-witness",
                "witness": pair.ACCOUNT,
                "ca_sha256": sha(ca.encode()),
            }
        ).encode(),
    )
    write(BASE / "history-ca.crt", ca.encode())
    write(BASE / "fixture-google-ca.crt", ca.encode())
    outer_hosts = BASE / "outer-hosts"
    write(
        outer_hosts,
        b"127.0.0.1 localhost iamcredentials.googleapis.com storage.googleapis.com\n",
        0o644,
    )
    mount("--bind", outer_hosts, "/etc/hosts")
    events, expected = [], {}
    delay_ms = int(os.environ.get("CIQ_GCP_LATENCY_MS", "0"))
    assert delay_ms in (0, 20, 50, 100, 200)
    server, thread = pair.fake_services(leaf, key, events, expected,
        keep_alive=True, request_delay=delay_ms / 1000)
    print(f"PASS: synthetic Google HTTPS service delay {delay_ms} ms per request", flush=True)
    try:
        targets = {
            b"h": ("127.0.0.1", pair.HISTORY_PORT),
            b"i": ("127.0.0.1", 443),
            b"g": ("127.0.0.1", 443),
        }
        with IsolatedRelay(namespace, targets) as relay:
            child = subprocess.Popen(
                (
                    "nsenter",
                    "--net=" + namespace,
                    str(RUNTIME_PYTHON),
                    "-B",
                    "-m",
                    "scripts.agent_gcp_full_guest",
                    "--inside",
                    clinical,
                    namespace,
                ),
                cwd=pair.ROOT,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=None,
                env={**os.environ, "CIQ_GCP_FIXTURE_ONLY": "1"},
            )
            stream = PairStream(child)
            try:
                ready = stream.receive("READY", seconds=80)
                pin = statements.selection(
                    ready, sha((BASE / "operator-approval.json").read_bytes())
                )
                interrupted_fixture_rehearsal(pin, ready)
                checkpoint = json.loads(
                    pair.sql(
                        history,
                        statements.seed_sql(pin, ready["record"], store, secrets.token_hex(32)),
                    )
                )
                witness = GCSWitnessProfile(
                    "ciq-offline-pair-witness", UUID(store), ready["pin_sha256"], sha(ca.encode())
                )
                head = WitnessHead(
                    UUID(store),
                    ready["pin_sha256"],
                    0,
                    checkpoint["epoch"],
                    checkpoint["state_sha256"],
                )
                expected["object"] = (
                    f"/storage/v1/b/{witness.bucket}/o/{quote(witness.key, safe='')}?"
                    + urlencode({"fields": FIELDS})
                )
                expected["checkpoint"] = {
                    "bucket": witness.bucket,
                    "name": witness.key,
                    "generation": "1",
                    "metageneration": "1",
                    "cacheControl": "no-store",
                    "metadata": {"checkpoint": canonical_json(head.document())},
                }

                def arm(action, recovery):
                    passwords = {role: secrets.token_hex(32) for role in statements.ROLES}
                    expiry = int(time()) + 112
                    query = statements.arm_sql(pin, passwords, expiry, recovery=recovery)
                    # This isolated PG fixture listens on loopback. Exercise the
                    # original guard's refusal before selecting that one fixture address.
                    refused = subprocess.run(
                        (
                            "docker",
                            "exec",
                            "-i",
                            "-u",
                            "postgres",
                            history,
                            "psql",
                            "-XAtq",
                            "-v",
                            "ON_ERROR_STOP=1",
                            "-p",
                            str(pair.HISTORY_PORT),
                            "-d",
                            pair.DATABASE,
                        ),
                        input=query.encode(),
                        capture_output=True,
                        timeout=12,
                    )
                    assert refused.returncode != 0
                    pair.sql(history, query.replace("<> '10.42.0.3'", "<> '127.0.0.1'"))
                    stream.send(
                        {
                            "action": action,
                            "passwords": list(passwords.values()),
                            "expires_at": expiry,
                            "delegation_token": pair.DELEGATION,
                        }
                    )

                arm("run", False)
                published = stream.receive("PUBLISHED", seconds=55)
                final = json.loads(pair.sql(history, statements.readback_sql(pin, store)))
                assert (
                    final["records"] == 3
                    and final["claims"] == 1
                    and final["fenced"]
                    and final["consent"]
                )
                assert (
                    final["record_sha256"] == published["sha256"]
                    and final["record"] == published["record"]
                )
                assert pair.sql(history, statements.disarm_sql()) == "t"
                client = GCSHistoryWitness(
                    witness, ca_pem=ca.encode(), access_token=lambda: pair.WITNESS_TOKEN
                )
                try:
                    assert client.read().head.state_sha256 == final["checkpoint"]["state_sha256"]
                    deny_history_witness(client)
                    denied = client.read()
                finally:
                    client.close()
                assert pair.sql(history, statements.deny_consent_sql(pin)) == "t"
                stream.send({"action": "restore"})
                assert stream.receive("RESTORED", seconds=35)["clinical_phase"] == "staged"
                arm("run-recovery", True)
                recovered = stream.receive("RECOVERED", seconds=55)
                assert (
                    recovered["provider_posts"] == 1
                    and recovered["record_sha256"] == published["sha256"]
                )
                assert (
                    json.loads(expected["checkpoint"]["metadata"]["checkpoint"])
                    == denied.head.document()
                )
                assert pair.sql(history, statements.retire_sql()) == "t"
                system_identifier = pair.sql(
                    history, "SELECT system_identifier::text FROM pg_control_system();"
                )
                evidence_sql = statements.retired_evidence_sql(
                    pin, store, int(identity["installation"]["database_oid"]), system_identifier
                )
                try:
                    pair.sql(history, evidence_sql)
                except RuntimeError:
                    pass  # The real guard requires a socket-only history host.
                else:
                    raise AssertionError("Evidence guard accepted a TCP listener")
                evidence = json.loads(pair.sql(history, evidence_sql.replace(
                    "current_setting('listen_addresses')<>''",
                    "current_setting('listen_addresses')<>'127.0.0.1'",
                ).replace("'ciq_history'", f"'{pair.DATABASE}'")))
                assert evidence["claims"] == 1 and evidence["consent"] is False
                assert evidence["attempt"]["fenced"] is True and len(evidence["records"]) == 3
                assert evidence["records"][-1]["sha256"] == published["sha256"]
                assert evidence["checkpoint"]["sequence"] == final["checkpoint"]["sequence"]
                print("PASS: retired SQL evidence captured read-only; complete cursor",
                      evidence["checkpoint"]["sequence"], flush=True)
                stream.send({"action": "retire"})
                assert child.wait(timeout=20) == 0
                assert relay.counts[b"h"] > 0 and relay.counts[b"i"] == 2 and relay.counts[b"g"] > 0
                followup_eligibility(history, pin, evidence)
                print(
                    "PASS: complete staged guest, actual two-entry publication, denied recovery "
                    "and SQL retirement",
                    flush=True,
                )
            finally:
                print("Fixture relay connection counts:", relay.counts, flush=True)
                if "checkpoint" in expected:
                    head = json.loads(expected["checkpoint"]["metadata"]["checkpoint"])
                    print("Final synthetic outside cursor:", head["sequence"], head["status"],
                          flush=True)
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=45)
                child.stdin.close()
                child.stdout.close()
    finally:
        server.shutdown()
        thread.join(timeout=3)
        server.server_close()
        unmount("/etc/hosts")


def main():
    guard()
    assert os.environ.get("CIQ_GCP_BUNDLE_TEST") == "1"
    if sys.argv[1:2] == ["--outer"]:
        outer(*sys.argv[2:])
        return
    staging, record = map(Path, sys.argv[1:])
    assert (
        staging.parent.parent == Path("/var/lib/docker/volumes")
        and sha(record.read_bytes()) == PINS.runtime
    )
    assert not BASE.exists() and not INSTALL.exists()
    BASE.mkdir(mode=0o700)
    with ExitStack() as owned:
        import shutil

        owned.callback(shutil.rmtree, BASE)
        pair.disable_fixture_swap(owned)
        core = Path("/proc/sys/fs/suid_dumpable").read_text().strip()
        if core != "0":
            run("sysctl", "-w", "fs.suid_dumpable=0")
            owned.callback(run, "sysctl", "-w", "fs.suid_dumpable=" + core)
        prepare_controllers()
        stage(record)
        opt = BASE / "opt"
        opt.mkdir(mode=0o755)
        opt.chmod(0o755)
        runtime = opt / INSTALL.name
        runtime.mkdir(mode=0o755)
        mount("-t", "tmpfs", "-o", "size=320m,mode=755,nosuid,nodev", "ciq-full-gcp-ci", runtime)
        owned.callback(unmount, runtime)
        run("cp", "-a", str(staging / INSTALL.name) + "/.", str(runtime))
        mount("-o", "remount,ro,nosuid,nodev", runtime)
        history, history_ns = owned.enter_context(pair.postgres())
        # Exercise both preview shutdown states. Compose down removes the
        # original container while keeping its local image and named volume.
        cached = guest.cached_clinical_image()
        dummy = (
            pair.docker(
                "create",
                "--network",
                "none",
                "--name",
                "ciq-cache-fixture",
                "--tmpfs",
                "/var/lib/postgresql/data:rw,size=1m",
                "--label",
                "com.docker.compose.project=cashlessiq-owner-preview",
                "--label",
                "com.docker.compose.service=db",
                pair.PG,
            )
            .stdout.decode()
            .strip()
        )
        try:
            assert guest.cached_clinical_image() == cached
        finally:
            pair.docker("rm", "-f", "-v", dummy)
        assert guest.cached_clinical_image() == cached
        print("PASS: cached image selected with preview container removed", flush=True)
        # Exercise the actual transient systemd fixture launcher and protected
        # staging working directory before the two-namespace journey.
        source = BASE / "source"
        shutil.copytree(pair.ROOT / "scripts", source / "scripts",
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        write(BASE / "owns-mountpoint", b"")
        INSTALL.mkdir(mode=0o755)
        with ExitStack() as preflight:
            preflight.callback(INSTALL.rmdir)
            mount("--bind", runtime, INSTALL)
            preflight.callback(unmount, INSTALL)
            subprocess.run(
                ("/bin/bash", str(pair.ROOT / "deploy/agent-history/off-host/full-test-app.sh"),
                 "preflight-fixture"),
                check=True,
                timeout=45,
            )
        print("PASS: exact systemd fixture preflight and staged imports", flush=True)
        clinical, clinical_ns = owned.enter_context(guest.clinical_container())
        assert os.readlink(history_ns) != os.readlink(clinical_ns)
        subprocess.run(
            (
                "nsenter",
                "--net=" + str(history_ns),
                "unshare",
                "--mount",
                "--propagation",
                "private",
                "/bin/bash",
                "-euc",
                'mount --rbind "$1" /opt; shift; exec "$@"',
                "ciq-gcp-opt",
                str(opt),
                str(RUNTIME_PYTHON),
                "-B",
                "-m",
                "scripts.test_agent_gcp_full_bundle",
                "--outer",
                history,
                clinical,
                str(clinical_ns),
            ),
            cwd=pair.ROOT,
            check=True,
            timeout=180,
        )
    print("PASS: disposable full GCP bundle rehearsal retired", flush=True)


if __name__ == "__main__":
    main()
