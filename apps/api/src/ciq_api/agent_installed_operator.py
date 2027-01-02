"""Once-only root handoff source; short-lived stdin input, no issuer daemon.

Run only in a separately bounded original root unit. No GCP/SQL provisioning,
credential files, static service-account keys, retries or automatic activation.

For Anthropic the input holds reviewed identifiers, never a key. They are exchanged
for one short pass before the socket opens, because the other side waits two seconds.
"""

import hashlib
import json
import os
import resource
import socket
import stat
import sys
import time
from dataclasses import asdict

from ciq_api.agent_anthropic_pass import AnthropicAccess, anthropic_pass
from ciq_api.agent_history_broker import binding
from ciq_api.agent_history_issuer import HistoryCredentialRequest
from ciq_api.agent_https_transport import ANTHROPIC_HOST
from ciq_api.agent_installed_handoff import (
    DIRECTORY,
    MAXIMUM,
    SOCKET,
    canonical,
    peer,
    require,
    send_handoff,
)
from ciq_api.agent_private_file import unique
from ciq_api.agent_single_call_boundary import POLICY, manager, membership, read_path
from ciq_api.agent_single_call_journal import ReviewedCallPin

# This unit and the coordinator started during it each end within 38 seconds.
MINIMUM_PASS_SECONDS = 90


def bounded(pid, unit, invocation=None):
    doc = manager(unit)
    require(
        all(doc[k] == v for k, v in POLICY.items())
        and doc["MainPID"] == str(pid)
        and doc["ControlGroup"] == "/system.slice/" + unit
        and doc["Id"] == unit
        and (invocation is None or doc["InvocationID"] == invocation)
        and read_path(f"/proc/{pid}/cgroup")
        in (
            ("0::/system.slice/" + unit + "\n").encode(),
            ("0::/system.slice/" + unit + "/coordinator\n").encode(),
        )
    )
    return doc["InvocationID"]


def receive(sock):
    data, ancillary, flags, _ = sock.recvmsg(MAXIMUM + 1, socket.CMSG_SPACE(4 * 16))
    handles = []
    import array

    for level, kind, payload in ancillary:
        if level == socket.SOL_SOCKET and kind == socket.SCM_RIGHTS:
            values = array.array("i")
            values.frombytes(payload[: len(payload) - len(payload) % values.itemsize])
            handles.extend(values)
    for fd in handles:
        os.close(fd)
    require(not flags and not ancillary and 0 < len(data) <= MAXIMUM)
    doc = json.loads(data, object_pairs_hook=unique)
    require(
        type(doc) is dict
        and canonical(doc) == data
        and set(doc) == {"protocol", "phase", "challenge"}
        and doc["protocol"] == "ciq-installed-handoff-v1"
    )
    return doc


def access_sha256(access):
    """What an approval's provider_identity_sha256 must be for Anthropic."""
    return hashlib.sha256(canonical(asdict(access))).hexdigest()


def with_provider_token(document):
    """Check the input, and fetch the pass if this approval is for Anthropic.

    Anthropic accepts only identifiers named by the approval, so a key pasted into the
    input is refused. Identifiers are refused for any other provider.
    """
    require(
        type(document) is dict
        and set(document) == {"pin_sha256", "enrollment_sha256", "credentials", "material"}
    )
    material = document["material"]
    require(type(material) is dict and type(material.get("custody")) is dict)
    pin = material["custody"].get("pin")
    if type(pin) is not dict or pin.get("hostname") != ANTHROPIC_HOST:
        require(set(material) == {"custody", "provider_token"})
        return document
    require(set(material) == {"custody", "anthropic_access"})
    pin = ReviewedCallPin.model_validate_json(canonical(pin))
    require(hashlib.sha256(pin.canonical().encode()).hexdigest() == document["pin_sha256"])
    require(pin.starts_at.timestamp() <= time.time() < pin.ends_at.timestamp())
    access = AnthropicAccess(**material["anthropic_access"])
    require(access_sha256(access) == pin.provider_identity_sha256)
    fetched = anthropic_pass(access)  # One attempt; any failure ends this unit.
    require(fetched.expires_at - time.time() >= MINIMUM_PASS_SECONDS)
    return {**document, "material": {
        "custody": material["custody"], "provider_token": fetched.token.get_secret_value(),
    }}


def serve(document):
    require(
        type(document) is dict
        and set(document) == {"pin_sha256", "enrollment_sha256", "credentials", "material"}
    )
    directory = DIRECTORY.lstat()
    require(
        stat.S_ISDIR(directory.st_mode)
        and directory.st_uid == directory.st_gid == 0
        and stat.S_IMODE(directory.st_mode) == 0o700
    )
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET | socket.SOCK_CLOEXEC)
    connection, named = None, None
    try:
        listener.settimeout(30)  # PID 1's original 38-second bound covers all work.
        listener.bind(str(SOCKET))  # Exclusive; never unlink/adopt an old socket.
        named = SOCKET.lstat()
        os.chmod(SOCKET, 0o600)
        named = SOCKET.lstat()
        listener.listen(1)
        connection, _ = listener.accept()
        connection.settimeout(30)
        listener.close()  # No second connection or reconnect.
        pid = peer(connection)
        first = receive(connection)
        require(first["phase"] == "credentials" and type(first["challenge"]) is dict)
        c = first["challenge"]
        request = HistoryCredentialRequest(
            c["pin_sha256"],
            c["enrollment_sha256"],
            c["unit"],
            c["invocation"],
            c["coordinator_pid"],
            c["nonce"],
        )
        require(
            canonical(c) == canonical(request.document())
            and request.coordinator_pid == pid
            and request.pin_sha256 == document["pin_sha256"]
            and request.enrollment_sha256 == document["enrollment_sha256"]
        )
        binding(
            request.pin_sha256, request.enrollment_sha256, request.unit, request.invocation, pid
        )
        bounded(pid, request.unit, request.invocation)
        credentials = document.pop("credentials")
        require(
            type(credentials) is dict
            and set(credentials) == {"expires_at", "passwords", "delegation_token"}
        )
        send_handoff(connection, first, {"request_sha256": request.sha256, **credentials})
        credentials = None
        second = receive(connection)
        require(
            second["phase"] == "material"
            and second["challenge"] == {"pin_sha256": request.pin_sha256}
        )
        bounded(pid, request.unit, request.invocation)
        material = document.pop("material")
        send_handoff(connection, second, material)
        material = document = None
        # Keep the original peer alive through client validation; no final ACK
        # authorizes retry. Early client close just ends this one-use source.
        require(connection.recv(1) == b"")
    finally:
        if connection is not None:
            connection.close()
        listener.close()
        if named is not None:
            current = SOCKET.lstat()
            require(
                (current.st_dev, current.st_ino) == (named.st_dev, named.st_ino)
                and (DIRECTORY.lstat().st_dev, DIRECTORY.lstat().st_ino)
                == (directory.st_dev, directory.st_ino)
            )
            SOCKET.unlink()  # Own original socket only; never remove evidence/config.


def main():
    try:
        require(
            len(sys.argv) == 1
            and sys.flags.isolated
            and sys.flags.dont_write_bytecode
            and sys.platform == "linux"
            and os.getresuid() == (0, 0, 0)
            and os.getresgid() == (0, 0, 0)
        )
        unit = membership().rsplit("/", 1)[1]
        bounded(os.getpid(), unit)  # BEFORE reading short-lived private stdin.
        from pathlib import Path

        require(
            resource.getrlimit(resource.RLIMIT_CORE) == (0, 0)
            and Path("/proc/swaps").read_text().splitlines()[1:] == []
            and Path("/proc/sys/fs/suid_dumpable").read_text().strip() == "0"
        )
        raw = sys.stdin.buffer.read(32769)
        require(0 < len(raw) <= 32768)
        document = json.loads(raw, object_pairs_hook=unique)
        raw = None
        document = with_provider_token(document)  # Before the socket exists.
        serve(document)
        return 0
    except Exception:
        return 125


if __name__ == "__main__":
    raise SystemExit(main())
