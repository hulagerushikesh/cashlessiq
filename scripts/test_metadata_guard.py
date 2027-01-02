"""Load metadata-guard.nft in disposable CI networks and prove who can reach the address.

Three private network namespaces stand in for a container, the server and Google's metadata
address. Nothing here touches the runner's own network, a cloud account or a real identity.
"""

import os
import subprocess
import sys
from pathlib import Path

RULES = Path(__file__).resolve().parents[1] / "deploy/agent-controller/metadata-guard.nft"
CONTAINER, SERVER, GOOGLE = "ciqmg-container", "ciqmg-server", "ciqmg-google"
ADDRESS = "169.254.169.254"
LISTEN = """
import socket, threading
def serve(port):
    s = socket.create_server(("169.254.169.254", port))
    print("ready", flush=True)
    while True:
        c, _ = s.accept()
        c.sendall(b"identity")
        c.close()
for port in (80, 443, 53):
    threading.Thread(target=serve, args=(port,)).start()
"""
ASK = """
import socket, sys
try:
    with socket.create_connection(("169.254.169.254", int(sys.argv[1])), timeout=3) as s:
        s.settimeout(3)
        sys.exit(0 if s.recv(8) == b"identity" else 4)
except ConnectionRefusedError:
    sys.exit(3)
"""


def run(*command):
    subprocess.run(command, check=True, timeout=20)


def inside(name, *command):
    return ("ip", "netns", "exec", name, *command)


def ask(name, port, *, root):
    account = () if root else ("setpriv", "--reuid=65534", "--regid=65534", "--clear-groups")
    command = inside(name, *account, "/usr/bin/python3", "-I", "-c", ASK, str(port))
    code = subprocess.run(command, timeout=20).returncode
    return {0: "reached", 3: "refused"}.get(code, f"unexpected {code}")


def expect(label, actual, wanted):
    if actual != wanted:
        raise SystemExit(f"FAIL: {label}: {actual}, expected {wanted}")
    print(f"PASS: {label}: {actual}", flush=True)


def networks():
    for name in (CONTAINER, SERVER, GOOGLE):
        run("ip", "netns", "add", name)
        run(*inside(name, "ip", "link", "set", "lo", "up"))
    for left, right, a, b in (
        (SERVER, GOOGLE, "169.254.169.1/24", ADDRESS + "/24"),
        (SERVER, CONTAINER, "10.99.0.1/24", "10.99.0.2/24"),
    ):
        device = "to-" + right.split("-")[1]
        run("ip", "link", "add", device, "netns", left, "type", "veth",
            "peer", "name", "eth0", "netns", right)
        for name, link, address in ((left, device, a), (right, "eth0", b)):
            run(*inside(name, "ip", "address", "add", address, "dev", link))
            run(*inside(name, "ip", "link", "set", link, "up"))
    run(*inside(SERVER, "sysctl", "-qw", "net.ipv4.ip_forward=1"))
    run(*inside(CONTAINER, "ip", "route", "add", "default", "via", "10.99.0.1"))
    run(*inside(GOOGLE, "ip", "route", "add", "10.99.0.0/24", "via", "169.254.169.1"))


def main():
    if not (sys.platform == "linux" and os.geteuid() == 0
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("CIQ_METADATA_GUARD_TEST") == "1"):
        raise SystemExit("Only for the disposable CI runner")
    google = None
    try:
        networks()
        google = subprocess.Popen(inside(GOOGLE, "/usr/bin/python3", "-I", "-c", LISTEN),
                                  stdout=subprocess.PIPE, text=True)
        for _ in range(3):
            assert google.stdout.readline() == "ready\n"
        # Without the rules everyone gets through, so a refusal below is the rules' work.
        expect("no rules, ordinary account", ask(SERVER, 80, root=False), "reached")
        expect("no rules, container root", ask(CONTAINER, 80, root=True), "reached")
        for _ in range(2):  # Loading twice must be harmless.
            run(*inside(SERVER, "nft", "-f", str(RULES)))
        for port in (80, 443):
            expect(f"server root, port {port}", ask(SERVER, port, root=True), "reached")
            expect(f"ordinary account, port {port}", ask(SERVER, port, root=False), "refused")
            expect(f"container root, port {port}", ask(CONTAINER, port, root=True), "refused")
            expect(f"container account, port {port}", ask(CONTAINER, port, root=False), "refused")
        expect("ordinary account, name lookups", ask(SERVER, 53, root=False), "reached")
        expect("container, name lookups", ask(CONTAINER, 53, root=True), "reached")
    finally:
        if google is not None:
            google.kill()
            google.wait()
        for name in (CONTAINER, SERVER, GOOGLE):
            subprocess.run(("ip", "netns", "delete", name), check=False,
                           stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    main()
