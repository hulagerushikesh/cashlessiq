"""Rehearse the authentication and scope failure probe on one disposable runner.

The installed release, a disposable PostgreSQL that keeps four retired attempts and a
synthetic Google service stand in for the live pair. Two deliberately permissive
services at the end prove that the probe reports a control that does not hold.
No VM, cloud account, provider or patient data is involved.
"""

import json
import os
import secrets
import shutil
import ssl
import subprocess
import sys
from contextlib import ExitStack
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from time import sleep, time
from urllib.parse import quote, urlencode
from uuid import UUID

from scripts import agent_gcp_failure_invoke as invoke
from scripts import test_agent_gcp_full_bundle as bundle
from scripts import test_agent_installed_pair as pair
from scripts.agent_test_pair_units import INSTALL, RUNTIME_PYTHON, UNIT_TEMPLATE, run, write
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_runtime import mount, unmount

BASE = invoke.BASE
BUCKET = "ciq-offline-pair-witness"
OTHER_ACCOUNT = "ciq-offline-other@cashlessiq-dev-rush.iam.gserviceaccount.com"
ADDRESS = "listen_addresses') <> '10.42.0.3'"


class Google:
    """Answer as Google documents, count every request, optionally hold no control."""

    def __init__(self, leaf, key, saved, fields, delay):
        self.saved, self.requests, self.weak, self.missing = saved, [], None, 404
        name = quote(saved["name"], safe="")
        listing = f"/storage/v1/b/{BUCKET}/o/"
        mint = "/v1/projects/-/serviceAccounts/{}:generateAccessToken"
        google = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def answer(self, status, doc):
                google.requests.append(status)
                raw = json.dumps(doc).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(raw)
                self.close_connection = True

            def do_GET(self):
                sleep(delay)
                if self.headers.get("Authorization") != "Bearer " + pair.WITNESS_TOKEN:
                    self.answer(401, {})
                elif self.path == listing + name + "?" + urlencode({"fields": fields}):
                    self.answer(200, google.saved)
                elif self.path.startswith(listing):
                    self.answer(google.missing, {})
                else:
                    self.answer(400, {})

            def do_POST(self):
                sleep(delay)
                self.rfile.read(int(self.headers.get("Content-Length", "0")))
                bearer = self.headers.get("Authorization")
                if self.headers.get("Host") == pair.IAM_HOST:
                    if bearer != "Bearer " + pair.DELEGATION and google.weak != "token":
                        self.answer(401, {})
                    elif self.path == mint.format(quote(OTHER_ACCOUNT, safe="")):
                        self.answer(403, {})
                    elif self.path == mint.format(quote(pair.ACCOUNT, safe="")):
                        expiry = datetime.now(UTC) + timedelta(seconds=119)
                        self.answer(200, {"accessToken": pair.WITNESS_TOKEN,
                                          "expireTime": expiry.strftime("%Y-%m-%dT%H:%M:%SZ")})
                    else:
                        self.answer(400, {})
                    return
                current = f"/upload/storage/v1/b/{BUCKET}/o?" + urlencode({
                    "uploadType": "multipart", "ifGenerationMatch": saved["generation"],
                    "ifMetagenerationMatch": saved["metageneration"], "fields": fields})
                if bearer != "Bearer " + pair.WITNESS_TOKEN:
                    self.answer(401, {})
                elif self.path != current and google.weak != "precondition":
                    self.answer(412, {})
                else:
                    google.saved = saved | {"generation": str(int(saved["generation"]) + 2)}
                    self.answer(200, google.saved)

        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(leaf, key)
        self.server = HTTPServer(("127.0.0.1", 443), Handler)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.server.socket.settimeout(2)
        self.thread = Thread(target=self.server.serve_forever,
                             kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(3)
        assert not self.thread.is_alive()


def refused(history, query, label):
    try:
        pair.sql(history, query)
    except RuntimeError:
        return
    raise AssertionError("arming accepted " + label)


def outer(history, namespace, opt):
    from ciq_api.agent_contracts import canonical_json
    from ciq_api.agent_history_gcs_witness import FIELDS, GCSWitnessProfile
    from ciq_api.agent_history_witness import WitnessHead

    from scripts import agent_gcp_full_history as statements

    tls = BASE / "outer-tls"
    tls.mkdir()
    ca, leaf, key = pair.certificates(tls)
    store = pair.setup_database(history, leaf, key, enrolled=True)
    identity = json.loads(pair.sql(
        history,
        "SELECT jsonb_build_object('installation',"
        "(SELECT to_jsonb(i) FROM ciq_agent_history.installation i),'principals',"
        "(SELECT jsonb_agg(to_jsonb(p) ORDER BY channel) FROM ciq_agent_history.principal p));"))
    retained = bundle.retained_before_guest(history, store)
    ca_sha, pin = bundle.sha(ca.encode()), bundle.sha(retained[-1]["attempt"]["pin"].encode())
    witness = GCSWitnessProfile(BUCKET, UUID(store), pin, ca_sha)
    checkpoint = retained[-1]["checkpoint"]
    head = WitnessHead(UUID(store), pin, checkpoint["sequence"], checkpoint["epoch"],
                       secrets.token_hex(32), "denied")
    write(BASE / "profile.json", json.dumps({
        "identity": identity, "hostname": pair.PG_HOST, "history_ip": "127.0.0.1",
        "port": pair.HISTORY_PORT, "bucket": BUCKET, "pin": pin,
        "missing_pin": secrets.token_hex(32), "witness": pair.ACCOUNT,
        "unauthorised": OTHER_ACCOUNT, "ca_sha256": ca_sha}).encode())
    probe = pair.ROOT / "scripts/agent_gcp_failure_probe.py"
    for name, raw in (("history-ca.crt", ca.encode()), ("google-ca.crt", ca.encode()),
                      ("unit.example", UNIT_TEMPLATE.read_bytes()),
                      ("probe.py", probe.read_bytes())):
        write(BASE / name, raw)
    hosts = BASE / "hosts"
    write(hosts, b"127.0.0.1 localhost iamcredentials.googleapis.com storage.googleapis.com\n",
          0o644)
    delay_ms = int(os.environ.get("CIQ_GCP_LATENCY_MS", "0"))
    assert delay_ms in (0, 20, 50, 100, 200)
    google = Google(leaf, key, {
        "bucket": BUCKET, "name": witness.key, "generation": "7", "metageneration": "1",
        "cacheControl": "no-store", "metadata": {"checkpoint": canonical_json(head.document())},
    }, FIELDS, delay_ms / 1000)
    print(f"PASS: synthetic Google HTTPS service delay {delay_ms} ms per request", flush=True)
    extra = []
    for line in (f"NetworkNamespacePath={namespace}", f"BindReadOnlyPaths={hosts}:/etc/hosts",
                 f"BindReadOnlyPaths={opt}:/opt:rbind"):
        extra += ["--property", line]

    def arm(skewed, previous=retained):
        now, passwords = int(time()), {role: secrets.token_hex(32) for role in statements.ROLES}
        expiries = ({"writer": now + 200, "recovery": now - 60, "host": now + 43} if skewed
                    else dict.fromkeys(statements.ROLES, now + 112))
        query = statements.arm_refusal_probe_sql(passwords, expiries, skewed=skewed,
                                                 previous=previous)
        return passwords, expiries, query

    def local(query):
        # Only this loopback fixture swaps the one reviewed listening address.
        assert query.count(ADDRESS) == 1
        return query.replace(ADDRESS, ADDRESS.replace("10.42.0.3", "127.0.0.1"))

    def retire():
        assert pair.sql(history, statements.retire_sql(retained)) == "t"
        assert pair.sql(history, statements.disarm_sql()) == "t"

    def phase(name, *, skewed=False):
        """Return (exit code, printed lines, Google statuses) for one bounded unit."""
        passwords, expiries, query = arm(skewed)
        refused(history, query, "another listening address")
        pair.sql(history, local(query))
        google.requests.clear()
        try:
            refused(history, local(arm(skewed)[2]), "logins that were already open")
            result = invoke.launch(name, extra, input=json.dumps({
                "passwords": passwords, "expiries": expiries, "token": pair.DELEGATION}).encode(),
                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        finally:
            retire()
        output = result.stdout.decode()
        private = (*passwords.values(), pair.DELEGATION, pair.WITNESS_TOKEN)
        assert not any(value in output or value in result.stderr.decode() for value in private)
        if result.stderr:
            print(result.stderr.decode()[-2000:], flush=True)
        print("\n".join("  " + line for line in output.splitlines()), flush=True)
        return result.returncode, output, list(google.requests)

    try:
        refused(history, local(arm(False, retained[:-1])[2]), "a history that left one out")
        retire()
        print("PASS: arming refused another address, an incomplete history and open logins",
              flush=True)
        for missing in (404, 403):
            google.missing = missing
            code, _, seen = phase("refusals")
            # The server's own count proves that nothing was retried.
            assert code == 0 and seen == [200, 401, 403, 200, missing, 200, 412, 412, 200], seen
        code, _, seen = phase("expiries", skewed=True)
        assert code == 0 and seen == [], seen
        for weak, stage in (("token", "FAIL: token (a capsule was issued)"),
                            ("precondition",
                             "FAIL: record (the outside record client accepted it)")):
            google.weak = weak
            code, output, _ = phase("refusals")
            assert code != 0 and output.splitlines()[-1] == stage
            google.weak = None
            print(f"PASS: probe reported a service without its {weak} control", flush=True)
        totals = pair.sql(history, "SELECT count(*)||'/'||count(*) FILTER (WHERE fenced)"
                                   " FROM ciq_agent_history.attempt;")
        assert totals == f"{len(retained)}/{len(retained)}"
        print("PASS: retired attempts unchanged, none enrolled, logins closed", flush=True)
    finally:
        google.close()


def main():
    guard()
    assert os.environ.get("CIQ_FAILURE_PROBE_TEST") == "1"
    bundle.BASE = BASE
    if sys.argv[1:2] == ["--outer"]:
        outer(*sys.argv[2:])
        return
    staging, record = map(Path, sys.argv[1:])
    assert (staging.parent.parent == Path("/var/lib/docker/volumes")
            and bundle.sha(record.read_bytes()) == bundle.PINS.runtime)
    assert not BASE.exists() and not INSTALL.exists()
    BASE.mkdir(mode=0o700)
    with ExitStack() as owned:
        owned.callback(shutil.rmtree, BASE)
        pair.disable_fixture_swap(owned)
        for name, wanted in (("fs.suid_dumpable", "0"), ("kernel.core_pattern", "core")):
            before = Path("/proc/sys/" + name.replace(".", "/")).read_text().strip()
            if before != wanted:
                run("sysctl", "-w", f"{name}={wanted}")
                owned.callback(run, "sysctl", "-w", f"{name}={before}")
        prepare_controllers()
        opt = BASE / "opt"
        opt.mkdir(mode=0o755)
        opt.chmod(0o755)
        runtime = opt / INSTALL.name
        runtime.mkdir(mode=0o755)
        mount("-t", "tmpfs", "-o", "size=320m,mode=755,nosuid,nodev", "ciq-failure-ci", runtime)
        owned.callback(unmount, runtime)
        run("cp", "-a", str(staging / INSTALL.name) + "/.", str(runtime))
        mount("-o", "remount,ro,nosuid,nodev", runtime)
        history, namespace = owned.enter_context(pair.postgres())
        subprocess.run(
            ("nsenter", "--net=" + str(namespace), "unshare", "--mount", "--propagation",
             "private", "/bin/bash", "-euc", 'mount --rbind "$1" /opt; shift; exec "$@"',
             "ciq-gcp-opt", str(opt), str(RUNTIME_PYTHON), "-B", "-m",
             "scripts.test_agent_gcp_failure_probe", "--outer", history, str(namespace),
             str(opt)),
            cwd=pair.ROOT, check=True, timeout=300)
    print("PASS: disposable failure probe rehearsal retired", flush=True)


if __name__ == "__main__":
    main()
