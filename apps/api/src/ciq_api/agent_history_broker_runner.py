"""Inactive fixed-FD, one-shot broker relay executable; never a secret issuer.

Run only by a protected launcher beneath an already acquired attempt boundary:
python -I -B -m ciq_api.agent_history_broker_runner
FD 3: connected AF_UNIX SEQPACKET with SO_PASSCRED already enabled;
FD 4: sealed anonymous public binding selected independently by the launcher;
FD 5: sealed anonymous fresh credential capsule, consumed only after peer auth.
The original coordinator owns process/pidfd retirement. No installed service or
application route selects this entry. Cloud credentials must be separately issued.
The protected launcher may instead pass --fds followed by three distinct public
descriptor numbers; the runner remaps ONLY those inherited handles to slots 3-5.
"""

import resource
import signal
import socket
import stat
import sys
from contextlib import suppress

from ciq_api import agent_history_broker as broker
from ciq_api import agent_linux_seals as fcntl
from ciq_api.agent_linux_abi import os
from ciq_api.agent_single_call_boundary import POLICY, manager, membership

ERROR = b"single_call_history_broker_unavailable\n"


def _sealed(fd, maximum):
    item = os.fstat(fd)
    broker.require(stat.S_ISREG(item.st_mode) and item.st_nlink == 0
        and item.st_uid == item.st_gid == 0 and stat.S_IMODE(item.st_mode) == 0o600
        and 0 < item.st_size <= maximum and not os.get_inheritable(fd))
    broker.require(fcntl.fcntl(fd, fcntl.F_GET_SEALS) == (
        fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL))
    return item.st_size


def _alarm(*_):
    raise TimeoutError(broker.ERROR)


def _handoff(owned):
    """Remap inherited descriptors without preexec_fn or secret argv/env data.

    Duplicate all inputs before closing any: originals may collide with slots
    3-5. The caller retains every original/copy/slot through partial failure.
    No descriptors are opened by pathname and no contents are read here.
    """
    if len(sys.argv) == 1:
        owned.update((3, 4, 5))
    else:
        broker.require(len(sys.argv) == 5 and sys.argv[1] == "--fds")
        inputs = []
        for value in sys.argv[2:]:
            broker.require(value.isascii() and value.isdecimal() and len(value) <= 10)
            number = int(value)
            broker.require(str(number) == value and number >= 3)
            inputs.append(number)
        broker.require(len(set(inputs)) == 3)
        owned.update(inputs)
        for fd in inputs:
            os.set_inheritable(fd, False)
        copies = []
        for fd in inputs:
            duplicate = fcntl.fcntl(fd, fcntl.F_DUPFD_CLOEXEC, 6)
            owned.add(duplicate)
            copies.append(duplicate)
        for fd in inputs:
            owned.remove(fd)
            os.close(fd)
        for fd, target in zip(copies, (3, 4, 5), strict=True):
            os.dup2(fd, target, inheritable=False)
            owned.add(target)
        for fd in copies:
            owned.remove(fd)
            os.close(fd)
    for fd in owned:
        os.set_inheritable(fd, False)


def main():
    connection, pidfd = None, None
    owned = set()
    try:
        broker._root()
        broker.require(sys.flags.isolated and sys.dont_write_bytecode
            and not set(os.environ) - {"LANG", "LC_CTYPE"})
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        signal.signal(signal.SIGALRM, _alarm)
        signal.alarm(5)  # Original 38s unit remains the independent outer bound.
        _handoff(owned)
        size = _sealed(4, broker.MAX_PACKET)
        raw = os.pread(4, broker.MAX_PACKET+1, 0)
        broker.require(len(raw) == size)
        selected = broker._parse(raw)
        broker.require(selected == broker.binding(selected["pin_sha256"],
            selected["enrollment_sha256"], selected["unit"], selected["invocation"],
            selected["coordinator_pid"]))
        broker.require(selected["coordinator_pid"] == os.getppid())
        pidfd = os.pidfd_open(selected["coordinator_pid"], 0)
        connection = socket.socket(fileno=3)
        owned.remove(3)  # Socket object now owns the original slot.
        def check():
            broker.require(membership() == "/system.slice/"+selected["unit"]+"/coordinator")
            state = manager(selected["unit"])
            broker.require(all(state[key] == value for key, value in POLICY.items())
                and state["Id"] == selected["unit"]
                and state["ControlGroup"] == "/system.slice/"+selected["unit"]
                and state["InvocationID"] == selected["invocation"]
                and state["MainPID"] == str(selected["coordinator_pid"]))
            return True
        def deliver():
            _sealed(5, 16384)  # Never read credential bytes in the relay.
            owned.remove(5)
            return 5  # serve_once takes/closes it, including on failed send.
        broker.serve_once(connection, peer_pidfd=pidfd, selected=selected,
                          check=check, deliver=deliver)
        return 0
    except Exception:
        with suppress(OSError):
            os.write(2, ERROR)
        return 1
    finally:
        signal.alarm(0)
        if connection is not None:
            connection.close()
        for fd in owned | ({pidfd} if pidfd is not None else set()):
            with suppress(OSError):
                os.close(fd)


if __name__ == "__main__":
    sys.exit(main())
