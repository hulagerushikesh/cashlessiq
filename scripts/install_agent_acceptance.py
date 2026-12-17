"""Install the independently pinned inactive runtime using its public source archive."""

import argparse
from pathlib import Path

from scripts import install_agent_inactive as installer
from scripts import install_agent_launcher as launchers
from scripts import install_agent_native as native
from scripts import verify_agent_acceptance_artifacts as accepted
from scripts import verify_agent_runtime as integrity


def verify_inventory(directory, pins):
    installer.host_guard()
    native.inactive()
    with accepted.pinned_source(directory, pins):
        integrity.verify(directory / "runtime/agent-runtime.json",
                         pins.revision, pins.wheels, pins.native, pins.runtime)
    native.inactive()


def install(directory, pins):
    installer.guard()
    native.inactive()
    with accepted.pinned_source(directory, pins):
        accepted.verify(directory, pins)
        installer.install(directory / "wheel-release", directory / "python",
                          pins.revision, pins.wheels)
        native.install(directory / "native", pins.revision, pins.wheels, pins.native)
        launchers.install(pins.revision, pins.wheels, pins.native)
        integrity.verify(directory / "runtime/agent-runtime.json",
                         pins.revision, pins.wheels, pins.native, pins.runtime)
    native.inactive()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--release", choices=sorted(accepted.RELEASES), required=True)
    args = parser.parse_args()
    try:
        action = install if args.action == "install" else verify_inventory
        action(args.directory, accepted.RELEASES[args.release])
        print("PASS: pinned inactive runtime inventory verified")
    except Exception:
        raise SystemExit(
            "FAIL: pinned inactive runtime installation or inventory refused"
        ) from None


if __name__ == "__main__":
    main()
