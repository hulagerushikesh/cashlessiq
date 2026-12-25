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
from types import SimpleNamespace
from urllib.parse import quote, urlencode
from uuid import UUID, uuid4

from scripts import agent_gcp_failure_invoke as invoke
from scripts import agent_gcp_failure_session as failure_session
from scripts import test_agent_gcp_full_bundle as bundle
from scripts import test_agent_installed_pair as pair
from scripts.agent_test_pair_units import INSTALL, RUNTIME_PYTHON, UNIT_TEMPLATE, run, write
from scripts.test_agent_single_call_cgroup import guard, prepare_controllers
from scripts.test_agent_single_call_runtime import mount, unmount

BASE = invoke.BASE
BUCKET = "ciq-offline-pair-witness"
OTHER_ACCOUNT = "ciq-offline-other@cashlessiq-dev-rush.iam.gserviceaccount.com"
LIVE = Path("/run/ciq-full-live")
APP = pair.ROOT / "deploy/agent-history/off-host/full-test-app.sh"
# Only the fixture network and /opt differ from the live unit; the launcher is unchanged.
DROP = Path("/run/systemd/system/ciq-single-attempt-.service.d")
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


class Controller:
    """Stand in for the private live controller: same calls, one disposable runner."""

    def __init__(self, folder, history, google, identity, retained, statements, local):
        folder.mkdir()
        self.APP, self.HISTORY, self.BASE, self.events = "app", "history", folder, []
        self.PROFILE = {"identity": identity, "retired_witness": google.saved,
                        "older_retired_witnesses": [{"name": "older"}]}
        self.ORIG = {"service_account": pair.ACCOUNT}
        self.history_sql, self.scope = statements, iter([(403, 403), (200, 200), (403, 403)])
        self.database, self.google, self.retained, self.local = history, google, retained, local
        self.pair = ()
        self.save("interrupted-input.json", {"selection": {
            "key": google.saved["name"], "store": identity["installation"]["store_id"]}})

    def check(self, ok, label):
        if not ok:
            raise RuntimeError(label)

    def say(self, line):
        print("  " + line, flush=True)

    def save(self, name, value):
        (self.BASE / name).write_text(json.dumps(value))

    def selected(self):
        return json.loads((self.BASE / "selection.json").read_text())

    def retained_histories(self):
        return self.retained

    def mint_delegator(self):
        return pair.DELEGATION

    def head_path(self, key):
        return key

    def read_head(self, selection):
        assert selection["key"] == self.google.saved["name"]
        return self.google.saved, SimpleNamespace(status="denied")

    def stage_scope(self, selection):
        self.events.append("scope")

    def fire(self, enabled):
        self.events.append(f"fire-{enabled}")

    def gcp_request(self, host, path, token, body=None):
        if body is not None:
            assert token == pair.DELEGATION
            expiry = datetime.now(UTC) + timedelta(seconds=119)
            return 200, {"accessToken": pair.WITNESS_TOKEN,
                         "expireTime": expiry.strftime("%Y-%m-%dT%H:%M:%SZ")}
        # A scope that is still spreading gives mixed answers first.
        if path != "older":
            self.pair = next(self.scope, (200, 403))
        status = self.pair[path == "older"]
        return status, self.google.saved if status == 200 else {}

    def history_step(self, label, action, query):
        self.events.append(label)
        answer = pair.sql(self.database, self.local(query) if action == "arm" else query)
        assert action == "arm" or answer == "t"

    def remote(self, vm, label, command, *, data=None, timeout=25, expect=True):
        self.events.append(label)
        if label == "open":
            assert vm == self.HISTORY and command == failure_session.HISTORY_OPEN
            return 0
        prefix = f"sudo -n /bin/bash {LIVE}/app.sh "
        assert vm == self.APP and command.startswith(prefix)
        result = subprocess.run(["/bin/bash", str(APP), command.removeprefix(prefix)],
                                input=data, capture_output=True, timeout=timeout, check=False)
        lines, private = result.stdout.decode().splitlines(), json.loads(data)
        # The live receipt keeps only matching lines, so every one must match.
        assert lines and failure_session.markers(result.stdout) == lines, lines
        assert not any(value.encode() in result.stdout + result.stderr for value in (
            *private["passwords"].values(), private["token"], pair.WITNESS_TOKEN))
        for line in lines:
            self.say(line)
        if result.returncode and result.stderr:
            print(result.stderr.decode()[-2000:], flush=True)
        return result.returncode


def live_session(controller, lines):
    """Run the real live session code through the real guest script and launcher."""
    LIVE.mkdir(mode=0o700)
    DROP.mkdir(parents=True)
    try:
        write(DROP / "fixture.conf", ("[Service]\n" + "\n".join(lines) + "\n").encode(), 0o644)
        run("systemctl", "daemon-reload")
        for name in ("operator-approval.json", "owns-mountpoint"):
            write(LIVE / name, b"{}")
        failure_session.journey(controller)
    finally:
        shutil.rmtree(DROP)
        run("systemctl", "daemon-reload")
        shutil.rmtree(LIVE)
    assert not (BASE / "unit-name").exists()


def guest_script():
    """The parts of the guest script that the mounted rehearsal cannot reach."""
    assert not BASE.exists() and not LIVE.exists()
    LIVE.mkdir(mode=0o700)
    unit = f"ciq-single-attempt-{uuid4().hex}.service"

    def app(action):
        return subprocess.run(["/bin/bash", str(APP), action], capture_output=True, text=True,
                              timeout=60, check=False)

    try:
        (LIVE / "failure").mkdir()
        write(LIVE / "failure/invoke.py", b"import sys\nprint('PASS: stub', *sys.argv[1:])\n")
        assert app("probe-refusals").returncode != 0 and not BASE.exists()
        for name in ("operator-approval.json", "owns-mountpoint"):
            write(LIVE / name, b"{}")
        assert app("probe-refusals").stdout == "PASS: stub refusals\n"
        assert not (LIVE / "failure").exists()
        assert b"BEGIN CERTIFICATE" in (BASE / "google-ca.crt").read_bytes()
        assert app("probe-expiries").stdout == "PASS: stub expiries\n"
        # A lost connection leaves the unit running; cleanup must find and stop it.
        run("systemd-run", "--quiet", "--unit=" + unit, "/bin/sleep", "300")
        write(BASE / "unit-name", unit.encode() + b"\n")
        (LIVE / "owns-mountpoint").unlink()
        result = app("cleanup")
        assert result.returncode == 0, result.stdout + result.stderr
        assert not BASE.exists() and not LIVE.exists()
        assert not (Path("/sys/fs/cgroup/system.slice") / unit).exists()
    finally:
        subprocess.run(["systemctl", "stop", unit], capture_output=True, timeout=20, check=False)
        shutil.rmtree(BASE, ignore_errors=True)
        shutil.rmtree(LIVE, ignore_errors=True)
    print("PASS: guest script staged the probe once and cleaned up a lost unit", flush=True)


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
                      ("probe.py", probe.read_bytes()),
                      ("invoke.py", Path(invoke.__file__).read_bytes())):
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
    lines = (f"NetworkNamespacePath={namespace}", f"BindReadOnlyPaths={hosts}:/etc/hosts",
             f"BindReadOnlyPaths={opt}:/opt:rbind")
    extra = [part for line in lines for part in ("--property", line)]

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
        google.requests.clear()
        order = ["scope", "open", "fire-True", "arm-refusals", "probe-refusals",
                 "retire-refusals", "arm-expiries", "probe-expiries", "retire-expiries"]
        for weak in (None, "token"):
            google.weak = weak
            controller = Controller(BASE / f"controller-{weak}", history, google, identity,
                                    retained, statements, local)
            try:
                live_session(controller, lines)
            except RuntimeError as error:
                assert weak and str(error) == "failure probe reported a finding in refusals"
            else:
                assert weak is None and google.requests == [
                    200, 401, 403, 200, 403, 200, 412, 412, 200], google.requests
            assert controller.events == [*order, "fire-False"], controller.events
        google.weak = None
        print("PASS: live session code ran both phases, and reported a finding only when real",
              flush=True)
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
    guest_script()
    print("PASS: disposable failure probe rehearsal retired", flush=True)


if __name__ == "__main__":
    main()
