"""Shared original unit, identity and retained-journal helpers for synthetic tests."""

import grp
import os
import pwd
import re
import shutil
import subprocess
from contextlib import ExitStack, contextmanager
from pathlib import Path
from time import monotonic, sleep

ROOT = Path(__file__).resolve().parents[1]

INSTALL = Path("/opt/cashlessiq-agent")

RUNTIME_PYTHON = INSTALL / "venv/bin/python"

ETC = Path("/etc/cashlessiq-agent")

RUN = Path("/run/cashlessiq-agent")

SOCKET = RUN / "operator.sock"

JOURNAL = Path("/var/lib/cashlessiq-agent")

UNIT_TEMPLATE = ROOT / "deploy/agent-controller/systemd/ciq-single-attempt.service.example"


def run(*args, input=None, timeout=10):
    return subprocess.run(
        args, input=input, capture_output=True, check=True, timeout=timeout
    ).stdout


def wait_for(condition, message, *, seconds=8):
    end = monotonic() + seconds
    while monotonic() < end:
        result = condition()
        if result:
            return result
        sleep(0.03)
    raise RuntimeError(message)


def write(path, data, mode=0o600):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def systemctl(*args):
    return run("/usr/bin/systemctl", *args).decode().strip()


PROPERTIES = (
    "ActiveState",
    "SubState",
    "Result",
    "MainPID",
    "ExecMainPID",
    "ExecMainCode",
    "ExecMainStatus",
    "ControlGroup",
    "InvocationID",
    "NRestarts",
    "RuntimeMaxUSec",
)


def state(unit):
    data = systemctl("show", "--all", "--no-pager", "--property=" + ",".join(PROPERTIES), unit)
    return dict(line.split("=", 1) for line in data.splitlines())


def unit(
    name,
    namespace,
    hosts,
    fifo=None,
    diagnostic=None,
    trust=None,
    *,
    template=UNIT_TEMPLATE,
    opt_alias=None,
):
    assert re.fullmatch(r"ciq-single-attempt-[0-9a-f]{32}\.service", name)
    for path in (namespace, hosts, fifo, diagnostic, trust, opt_alias):
        if path is not None:
            assert Path(path).is_absolute() and not any(char.isspace() for char in str(path))
    path = Path("/run/systemd/system") / name
    content = template.read_text()
    if fifo is not None:
        content = content.replace(
            "ExecStart=/opt/cashlessiq-agent/approved-coordinator",
            "ExecStart=/opt/cashlessiq-agent/approved-credential-source",
        )
        content = content.replace("StandardInput=null", f"StandardInput=file:{fifo}")
    if diagnostic is not None:
        assert os.environ.get("GITHUB_ACTIONS") == "true"
        entry = "approved-credential-source" if fifo is not None else "approved-coordinator"
        role = "source" if fifo is not None else "coordinator"
        probe = ROOT / "scripts/trace_agent_pair_fixture.py"
        content = content.replace(
            f"ExecStart={INSTALL}/{entry}", f"ExecStart={RUNTIME_PYTHON} -I -B {probe} {role}"
        )
        content = content.replace("StandardError=null", f"StandardError=file:{diagnostic}")
    content += f"\nNetworkNamespacePath={namespace}\nBindReadOnlyPaths={hosts}:/etc/hosts\n"
    if trust is not None:
        content += f"BindReadOnlyPaths={trust}:/etc/ssl\n"
    if opt_alias is not None:
        content += f"BindReadOnlyPaths={opt_alias}:/opt:rbind\n"
    write(path, content.encode(), mode=0o644)
    return path


def feed(fifo, payload):
    def connect():
        try:
            return os.open(fifo, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC | os.O_NOFOLLOW)
        except OSError as error:
            import errno

            if error.errno != errno.ENXIO:
                raise
            return None

    fd = wait_for(connect, "Original source did not open its stdin FIFO", seconds=4)
    try:
        assert len(payload) < os.fpathconf(fd, "PC_PIPE_BUF")
        assert os.write(fd, payload) == len(payload)
    finally:
        os.close(fd)


def finished(name):
    value = state(name)
    if value["ActiveState"] in {"inactive", "failed"} and value["ExecMainPID"] != "0":
        return value


def assert_retired(value, name):
    expected = {
        "ActiveState": "failed",
        "MainPID": "0",
        "ControlGroup": "",
        "Result": "exit-code",
        "ExecMainCode": "1",
        "ExecMainStatus": "125",
        "NRestarts": "0",
        "RuntimeMaxUSec": "38s",
    }
    summary = {key: value.get(key) for key in expected}
    assert summary == expected, f"Unexpected original unit result: {summary}"
    assert not (Path("/sys/fs/cgroup/system.slice") / name).exists()


def successful_retirement(name, invocation):
    # PID 1 can collect successful units before another systemctl show sees
    # ExecMainPID. Match its retained success event to the original invocation.
    current = state(name)
    if current["ActiveState"] == "failed":
        raise RuntimeError("Original unit exited with status " + current["ExecMainStatus"])
    if (
        current["ActiveState"] != "inactive"
        or current["MainPID"] != "0"
        or current["ControlGroup"]
        or (Path("/sys/fs/cgroup/system.slice") / name).exists()
    ):
        return False
    return bool(
        run(
            "journalctl",
            "-b",
            "--no-pager",
            "-o",
            "json",
            "-n",
            "1",
            "_PID=1",
            "UNIT=" + name,
            "INVOCATION_ID=" + invocation,
            "MESSAGE_ID=7ad2d189f7e94e70a38c781354912448",
        ).strip()
    )


@contextmanager
def retained_journal(pin, *, retain_paths=False):
    from ciq_api.agent_single_call_history_files import capture_single_call_history

    roots = (
        JOURNAL,
        Path("/run/ciq-agent-host"),
        Path("/run/ciq-agent-custody"),
        Path("/run/ciq-agent-single-call"),
        Path("/run/ciq-agent-provider"),
    )
    with ExitStack() as owned:
        for path in roots:
            assert not path.exists() and not path.is_symlink()
            path.mkdir(mode=0o700 if path.name == "ciq-agent-host" else 0o755)
            path.chmod(0o700 if path.name == "ciq-agent-host" else 0o755)
            if not retain_paths:
                owned.callback(shutil.rmtree, path)
        for name, uid in (("ciq-agent-single-call", 53003), ("ciq-agent-provider", 53004)):
            ipc = Path("/run") / name / "ipc"
            ipc.mkdir(mode=0o755)
            ipc.chmod(0o755)
            os.chown(ipc, uid, uid)
        parent = JOURNAL / "single-call"
        parent.mkdir(mode=0o700)
        os.chown(parent, 53003, 53003)
        leaf = parent / "retained"
        provision = subprocess.run(
            (
                str(RUNTIME_PYTHON),
                "-I",
                "-B",
                "-c",
                "from pathlib import Path\n"
                "from ciq_api.agent_single_call_journal import SingleCallJournal,ReviewedCallPin\n"
                f"SingleCallJournal.provision(Path({str(leaf)!r}),"
                f"ReviewedCallPin.model_validate_json({pin.model_dump_json()!r}))",
            ),
            user=53003,
            group=53003,
            extra_groups=[],
            cwd="/",
            env={"LANG": "C.UTF-8"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
        )
        assert provision.returncode == 0, "Receipt journal provisioning failed"
        os.chown(parent, 0, 0)
        parent.chmod(0o755)
        descriptor = os.open(leaf, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        owned.callback(os.close, descriptor)
        captured = capture_single_call_history(descriptor, owner_uid=53003, pin=pin)
        yield descriptor, captured


@contextmanager
def fixture_identities():
    def retire_group(name, uid):
        # userdel may already retire its same-named private group.
        try:
            group = grp.getgrnam(name)
        except KeyError:
            group = None
        if group is not None:
            assert group.gr_gid == uid and not group.gr_mem
            run("groupdel", name)
        for lookup in (pwd.getpwuid, grp.getgrgid):
            try:
                lookup(uid)
            except KeyError:
                continue
            raise RuntimeError("Fixture identity still present")

    with ExitStack() as cleanup:
        for name, uid in (
            ("ciq-agent-custody", 53002),
            ("ciq-agent-receipt", 53003),
            ("ciq-agent-provider", 53004),
        ):
            for lookup, key in (
                (pwd.getpwnam, name),
                (pwd.getpwuid, uid),
                (grp.getgrnam, name),
                (grp.getgrgid, uid),
            ):
                try:
                    lookup(key)
                except KeyError:
                    continue
                raise RuntimeError("Occupied fixture identity")
            run("groupadd", "--gid", str(uid), name)
            cleanup.callback(retire_group, name, uid)
            run(
                "useradd",
                "--no-create-home",
                "--no-user-group",
                "--uid",
                str(uid),
                "--gid",
                str(uid),
                "--shell",
                "/usr/sbin/nologin",
                "--home-dir",
                "/nonexistent",
                "--password",
                "!",
                name,
            )
            cleanup.callback(run, "userdel", name)
        yield
