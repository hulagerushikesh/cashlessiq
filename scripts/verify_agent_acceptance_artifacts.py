"""Verify saved public acceptance artifacts offline; never install or execute them.

Pins come from the original accepted Debian package job, not incoming manifests.
CI's installed inventory is an expected byte baseline, not target-host acceptance.
"""

import argparse
import hashlib
import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from scripts import package_agent_native as native
from scripts import package_agent_python as interpreter
from scripts import package_agent_release as wheels

REVISION = "e4974c3dc701c11bd7d1435285937f7c6e285f23"
RUN = "https://github.com/hulagerushikesh/cashlessiq/actions/runs/49710141718"
WHEELS = "a2db254407c927fc456b19883aaaaefda450865c74a6a97bc3c555adc03b0900"
NATIVE = "e896e4357d6af29d7d06e1a748a243a829cfa554b1f3c0884b431d6c8f3d2c70"
ELF = "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003"
RUNTIME = "8f7c3c552b583ea4bf0b0f49d6a84faecd059c6c9f11d1e9e313e0a4133c047f"
ERROR = "Offline acceptance artifacts unconfirmed; no runtime installed or executed"


@dataclass(frozen=True)
class ReleasePins:
    revision: str
    run: str
    wheels: str
    native: str
    elf: str
    runtime: str


ORIGINAL = ReleasePins(REVISION, RUN, WHEELS, NATIVE, ELF, RUNTIME)
PAIR_FIX = ReleasePins(
    "71ee956bfe288fe7b3fe9d88d5defa3751202695",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/49871481367",
    "397d44aeeb1d830545c3ce1ee6ced7cac4c92108a6f4937f25f842927ae73918",
    "dc59b45710fabdc5f3bc7f9803c80cbe8f2ade614189b44177e151149713c820",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "d20d36b32d144cb13473a4300053bb58f0da17dfba966c137ad6c0f442970d0b",
)
JOURNAL_FIX = ReleasePins(
    "31fad84511ee9f9b8c9c1190128201e4a1a67dc3",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/49984012856",
    "483f7c3b6d0cc68268a0ef8cb52da06f7f1bb4e3be323548882bf75819a1c3f2",
    "34c6a77479370ebd62c3f5af3a6555998e170e9e818789de5fffcf68d0726c33",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "7af1ea10ff3ca16d5948247f9c7ef020ab5287464bc917cacd53eba61bf8a3fc",
)
COMPOSED_FIX = ReleasePins(
    "b522bdeeb84e05bd01a16ae8273e6b45c4cc2e1e",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/49986445520",
    "0d4fd15b82bf9be4fb6ba601e2064b3e41df14703f5b7d5159291164a39f8376",
    "25506bcfeef8c2d132756ac31c747c376a87befd3f74079a8855433223172517",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "36f2cb85af9138ba70231019b6fb972e5b5939b140a56e7c9711c3c07e295ee0",
)
LATENCY_FIX = ReleasePins(
    "c597ef13d49565d918f29b5cffcfdbb06dc799a5",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50198973650",
    "69952e286254b4f4e7cf534afdf782a2855c86437865da8cb7e04f291a245a3b",
    "76d2be542b4f44efc7b04e5849f1913a6c8c66e0398a746501da7fbd77a8778f",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "0dcc355733315dfd83fbe0ea277a4b3fb2f5d3b2a82459eff20c2344180cc7f8",
)
CURSOR_FIX = ReleasePins(
    "2ca26d6b8d6a86ad140108669adc1215fbd259e4",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50269777692",
    "c74182e9f8595836e329d17ac0218ff6b32acf3a2cbb891ff3fc858fdeca0082",
    "79649de06af852d41b284bf34889e3a0901e4590f8effb09b972630d5e293849",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "f9b9ad1ae66cc160bd6e215f74ea95b31cf99fb37b6e7981c89181f5e134a5fb",
)
BRACKET_FIX = ReleasePins(
    "9925fd12b6e3b757e3c60036c1862d21e993b542",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50291093866",
    "502e68946692a4313f2aa1ac9dce6ed26dd25b26beba79861c96781571c3c736",
    "f4f7b2fc0a787e7c372640da241aa705d4c156544dc4f19e0c0979143a7c8a87",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "51e9ed3aee66120c1a3392bf7f5dc85c40f66f657b2eff3a25c3fa0338118078",
)
CHECKPOINT_FIX = ReleasePins(
    "eafb8aec96cba70ca78776b9f4d49aa3f147a6e0",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50292131321",
    "6c3adc2b2b636cfc8e7a0a6ed861afa1528a126d9082228dcd734a6be8c20416",
    "8c6a4174286d94bc693a87cb29ae4ec203a55ea9c5f78697c906f0131a1a766a",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "de8f8be390e3a25461e6aff56cacd5e75f40ae7c31075735784f29a7d7a18192",
)
SOURCE_CLOSE_FIX = ReleasePins(
    "9c624f486c7cdf2cb379676e7df8740c9b8411ad",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/50878125026",
    "f3e5ad20d33a124599106c28cbb9ecf391dbf0a82f672849bd4dcb2db46fa028",
    "e6d9a597a54d28ce041346ca06735be063ad226ca5590ae2806e017b622ead8f",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "06bc1cbd81b6921ad7d1132b15a14cb61fe1d918105be9b6e163e629489e5396",
)
RESERVATION_FIX = ReleasePins(
    "d99aecc78a3a7955e2b5c7ed8cfda598a0131718",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/51727895361",
    "46bb43db6fb2f1ccd9efdc67dbb6b09507522eec7884d8d61f8681125a7a8660",
    "9d27f5cb0901db31eb4eab99722c0eed696ce05c7ab9fdd557b1c980f0c3ec92",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "1f16ece1fd231168358857194504f14485d9f2402dcae8ce2ef7de3807434e11",
)
FAST_START_FIX = ReleasePins(
    "b9c0305a7c109020ad45c5d8b09576c76e23b1c7",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/51763819302",
    "d629c5e775050fd6aa07542cf9da9f167d42f6bab265277f5411a95ccb33ffed",
    "78a95def5779434b894ac2cea8e1f8150b1121d046063753de90deb7e394c480",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "6628dd5c89b50b1a35cef35cb306a2c70cc280c7afe1a450e2aa40837fa13dc6",
)
ANTHROPIC_PASS = ReleasePins(
    "f655670cb9593564fb992bad6869af69d7d96e2a",
    "https://github.com/hulagerushikesh/cashlessiq/actions/runs/53335251512",
    "34a6b82f5c343539562f827751d03db13cc8d5c450fb77ed7bc87da293690644",
    "f54c3ebf8c69a71b32ffcb2fe6bd752634d6fb39308e3d5e5629f68496887ab8",
    "8bc8a4a9bac430ff5f80c2c7f26b233a74f2e110c706dd3e40288f87f21c5003",
    "8b823c5056a32b372f31655ba75fff81d06648928cd3810e404cb020757628e5",
)
RELEASES = {"original": ORIGINAL, "pair-fix": PAIR_FIX, "journal-fix": JOURNAL_FIX,
            "composed-fix": COMPOSED_FIX, "latency-fix": LATENCY_FIX, "cursor-fix": CURSOR_FIX,
            "bracket-fix": BRACKET_FIX, "checkpoint-fix": CHECKPOINT_FIX,
            "source-close-fix": SOURCE_CLOSE_FIX, "reservation-fix": RESERVATION_FIX,
            "fast-start-fix": FAST_START_FIX, "anthropic-pass": ANTHROPIC_PASS}


def fixture_release():
    return RELEASES[os.environ.get("CIQ_AGENT_FIXTURE_RELEASE", "original")]


@contextmanager
def pinned_source(directory, pins):
    """Select public review bytes from the independently pinned wheel manifest."""
    if pins not in RELEASES.values():
        raise ValueError(ERROR)
    directory = directory / "wheel-release"
    raw = wheels.dependencies.read_regular(directory / wheels.MANIFEST, wheels.MAX_METADATA)
    if hashlib.sha256(raw).hexdigest() != pins.wheels:
        raise ValueError(ERROR)
    manifest = json.loads(raw)
    if manifest["revision"] != pins.revision:
        raise ValueError(ERROR)
    entry = manifest["files"][wheels.SOURCE]
    data = wheels.dependencies.read_regular(directory / wheels.SOURCE,
                                            wheels.review.MAX_COMPRESSED)
    if len(data) != entry["size"]:
        raise ValueError(ERROR)
    with wheels.review.pinned_source(data, pins.revision, entry["sha256"]):
        yield


def verify(directory, pins=ORIGINAL):
    wheels.verify(directory / "wheel-release", pins.revision, pins.wheels)
    if native.verify(directory / "native", pins.revision, pins.native) != pins.elf:
        raise ValueError(ERROR)
    python = interpreter.verify(directory / "python", pins.revision)
    wheels.inventory(directory / "runtime", {"agent-runtime.json"})
    raw = wheels.dependencies.read_regular(directory / "runtime/agent-runtime.json", 8_000_000)
    if hashlib.sha256(raw).hexdigest() != pins.runtime:
        raise ValueError(ERROR)
    record = json.loads(raw)
    if (record["revision"] != pins.revision or record["wheel_manifest_sha256"] != pins.wheels
            or record["native_manifest_sha256"] != pins.native
            or record["activation"] != "disabled"
            or set(record["scope"]) != {"python", "venv", "agent-install.json", "native",
                                       "approved-coordinator", "approved-credential-source"}):
        raise ValueError(ERROR)
    return {
        "schema": "ciq-offline-acceptance-artifacts-v1", "revision": pins.revision,
        "original_run": pins.run, "wheel_manifest_sha256": pins.wheels,
        "native_manifest_sha256": pins.native, "native_elf_sha256": pins.elf,
        "runtime_record_sha256": pins.runtime,
        "python_archive_sha256": hashlib.sha256(python.read_bytes()).hexdigest(),
        "offline_artifacts_verified": True, "target_installation_accepted": False,
        "live_sql_iam_accepted": False, "full_installed_journey_accepted": False,
        "paid_start_authorized": False, "agent_activation_authorized": False,
    }


def save(path, report):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--release", choices=sorted(RELEASES), default="original")
    parser.add_argument("--pinned-source", action="store_true",
                        help="Use the pinned wheel package's review archive, without Git")
    args = parser.parse_args()
    try:
        pins = RELEASES[args.release]
        if args.pinned_source:
            with pinned_source(args.directory, pins):
                report = verify(args.directory, pins)
        else:
            report = verify(args.directory, pins)
        if args.output:
            save(args.output, report)
        print("PASS: independently pinned public artifacts verified offline; "
              "target/live acceptance pending; no paid start or activation authorized.")
    except Exception:
        raise SystemExit(ERROR) from None


if __name__ == "__main__":
    main()
