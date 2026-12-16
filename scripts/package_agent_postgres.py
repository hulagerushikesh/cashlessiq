"""Public Debian 12/amd64 PG17 bundle. Build only in disposable CI; never install.

APT solves against an EMPTY dpkg status, including Debian's required/essential
packages, so a populated builder cannot silently supply missing dependencies.
Verification binds every deb to Packages -> signed InRelease -> trusted key.
The resulting bundle is not a replacement OS image or permission to upgrade it.
"""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

ERROR = "Offline PostgreSQL bundle unconfirmed"
PG_KEY = "B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8"
DEBIAN_KEYRING = Path("/usr/share/keyrings/debian-archive-keyring.gpg")
TARGET_IMAGE = "debian-cloud/debian-12-bookworm-v20261215"
SOURCES = (
    ("debian", "https://deb.debian.org/debian", "bookworm", "deb.debian.org_debian"),
    ("updates", "https://deb.debian.org/debian", "bookworm-updates", "deb.debian.org_debian"),
    ("security", "https://security.debian.org/debian-security", "bookworm-security",
     "security.debian.org_debian-security"),
    ("pgdg", "https://apt.postgresql.org/pub/repos/apt", "bookworm-pgdg",
     "apt.postgresql.org_pub_repos_apt"),
)
MAX_TOTAL = 300_000_000


def require(value):
    if not value:
        raise ValueError(ERROR)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(*args, **kwargs):
    # Public, fixed packaging commands only; no credentials in this program.
    print(f"RUN: {Path(args[0]).name}", flush=True)
    return subprocess.run(args, check=True, timeout=240, **kwargs)


def paragraphs(raw):
    """Deb822 fields, preserving continuation lines needed in dependency metadata."""
    for paragraph in raw.decode("utf-8").strip().split("\n\n"):
        fields = {}
        key = None
        for line in paragraph.splitlines():
            if line.startswith((" ", "\t")):
                require(key is not None)
                fields[key] += "\n" + line
            else:
                key, sep, value = line.partition(":")
                require(sep and key not in fields)
                fields[key] = value.removeprefix(" ")
        if fields:
            yield fields


def signed_index(directory, source, keyring):
    """Use operator/system Debian trust and a pinned PGDG primary fingerprint."""
    name, _uri, suite, _prefix = source
    with tempfile.TemporaryDirectory(prefix="ciq-pg-signature-") as temporary:
        release = Path(temporary) / "Release"
        result = run("gpgv", "--status-fd", "1", "--keyring", str(keyring),
                     "--output", str(release), str(directory / f"{name}.InRelease"),
                     capture_output=True)
        if name == "pgdg":
            valid = [line.split() for line in result.stdout.decode().splitlines()
                     if line.startswith("[GNUPG:] VALIDSIG ")]
            require(any(PG_KEY in (line[2], line[-1]) for line in valid))
        values = list(paragraphs(release.read_bytes()))
    require(len(values) == 1 and values[0].get("Codename") == suite)
    now = datetime.now(UTC)
    require(parsedate_to_datetime(values[0]["Date"]) <= now + timedelta(seconds=10))
    if "Valid-Until" in values[0]:
        require(parsedate_to_datetime(values[0]["Valid-Until"]) > now)
    index = (directory / f"{name}.Packages").read_bytes()
    entries = [line.split() for line in values[0]["SHA256"].splitlines() if line.strip()]
    require([digest(index), str(len(index)), "main/binary-amd64/Packages"] in entries)
    result = list(paragraphs(index))
    print(f"PASS: signed {name} index, {len(result)} stanzas", flush=True)
    return result


def inventory(directory):
    records = {}
    for path in sorted(directory.rglob("*")):
        require(not path.is_symlink())
        if path.is_dir():
            continue
        require(path.is_file())
        if path.name == "manifest.json":
            require(path.parent == directory)
            continue
        raw = path.read_bytes()
        records[path.relative_to(directory).as_posix()] = {
            "sha256": digest(raw), "size": len(raw)}
    require(sum(item["size"] for name, item in records.items()
                if name.startswith("packages/")) <= MAX_TOTAL)
    return records


def resolution_roots(metadata):
    return sorted({p["Package"] for p in metadata if p.get("Essential") == "yes"
                   or p.get("Priority") == "required"}
                  | {"apt", "ca-certificates", "gpgv", "postgresql-17", "postgresql-client-17"})


def verify(directory, expected, debian_keyring=DEBIAN_KEYRING):
    print("VERIFY: manifest, inventory and signed archive chain", flush=True)
    require(re.fullmatch(r"[0-9a-f]{64}", expected) and not directory.is_symlink())
    raw = (directory / "manifest.json").read_bytes()
    require(digest(raw) == expected)
    manifest = json.loads(raw)
    require(manifest["schema"] == "ciq-postgres-offline-v1"
            and manifest["target"] == TARGET_IMAGE
            and manifest["architecture"] == "amd64"
            and manifest["files"] == inventory(directory))
    prepared = datetime.fromisoformat(manifest["prepared_at"])
    now = datetime.now(UTC)
    require(prepared.tzinfo == UTC and now-timedelta(days=7) <= prepared <= now
            and re.fullmatch(r"[0-9a-f]{40}", manifest["source_revision"])
            and re.fullmatch(r"debian@sha256:[0-9a-f]{64}", manifest["ci_base_image"]))
    metadata = []
    for source in SOURCES:
        key = directory / "evidence/pgdg.gpg" if source[0] == "pgdg" else debian_keyring
        metadata.extend(signed_index(directory / "evidence", source, key))
    lookup = {(p["Package"], p["Version"], p["Architecture"], p["SHA256"], p["Size"])
              for p in metadata if "SHA256" in p}
    names = set()
    local = list(paragraphs((directory / "Packages").read_bytes()))
    require(len(local) == len(manifest["packages"]) and 10 < len(local) < 250)
    for item, stanza in zip(manifest["packages"], local, strict=True):
        filename = item["file"]
        require(re.fullmatch(r"packages/[A-Za-z0-9_.+%:~\-]+\.deb", filename))
        require(item["architecture"] in {"amd64", "all"} and item["name"] not in names)
        names.add(item["name"])
        identity = (item["name"], item["version"], item["architecture"],
                    manifest["files"][filename]["sha256"],
                    str(manifest["files"][filename]["size"]))
        require(identity in lookup)
        # All dependency/control fields must match one authenticated index entry;
        # only Filename is rewritten to the bundle's local package path.
        require(stanza["Filename"] == filename and any(
            {k: v for k, v in original.items() if k != "Filename"}
            == {k: v for k, v in stanza.items() if k != "Filename"}
            for original in metadata if original.get("SHA256") == identity[3]))
    require({"postgresql-17", "postgresql-client-17", "apt", "dpkg", "libc6"} <= names
            and "postgresql" not in names)
    require(manifest["roots"] == resolution_roots(metadata)
            and set(manifest["roots"]) <= names
            and (directory / "roots.txt").read_text() == "\n".join(manifest["roots"])+"\n"
            and {item["file"] for item in manifest["packages"]}
            == {name for name in manifest["files"] if name.startswith("packages/")})
    print(f"PASS: {len(names)} authenticated packages; manifest SHA-256 {expected}", flush=True)
    return manifest


def build(directory, revision, base_image):
    # This is deliberately not a target host installer or local Docker command.
    require(os.geteuid() == 0 and platform.machine() == "x86_64"
            and platform.freedesktop_os_release().get("VERSION_ID") == "12"
            and platform.freedesktop_os_release().get("ID") == "debian"
            and os.environ.get("GITHUB_ACTIONS") == "true"
            and os.environ.get("GITHUB_REPOSITORY") == "hulagerushikesh/cashlessiq"
            and os.environ.get("CIQ_POSTGRES_BUNDLE_BUILD") == "1"
            and Path("/proc/1/comm").read_text().strip() != "systemd"
            and re.fullmatch(r"[0-9a-f]{40}", revision)
            and re.fullmatch(r"debian@sha256:[0-9a-f]{64}", base_image))
    directory.mkdir()  # Never merge or adopt a previous artifact.
    print("BUILD: disposable Debian 12 amd64 guard accepted", flush=True)
    evidence = directory / "evidence"
    evidence.mkdir()
    packages = directory / "packages"
    packages.mkdir(mode=0o755)
    run("curl", "--fail", "--silent", "--show-error", "--location",
        "--proto", "=https", "--proto-redir", "=https",
        "https://www.postgresql.org/media/keys/ACCC4CF8.asc", "-o",
        str(evidence / "pgdg.asc"))
    with (evidence / "pgdg.asc").open("rb") as source, \
            (evidence / "pgdg.gpg").open("xb") as stream:
        run("gpg", "--batch", "--dearmor", stdin=source, stdout=stream)
    require((evidence / "pgdg.gpg").stat().st_size > 0)
    sources = []
    for name, uri, suite, _prefix in SOURCES:
        key = evidence / "pgdg.gpg" if name == "pgdg" else DEBIAN_KEYRING
        sources.append(f"deb [arch=amd64 signed-by={key}] {uri} {suite} main\n")
    source_file = directory / "online.sources.list"
    source_file.write_text("".join(sources))
    options = ("-o", f"Dir::Etc::sourcelist={source_file}", "-o", "Dir::Etc::sourceparts=-",
               "-o", "APT::Get::List-Cleanup=0", "-o", "Acquire::Retries=0",
               "-o", "Acquire::AllowInsecureRepositories=false",
               "-o", "APT::Get::AllowUnauthenticated=false")
    # Clear only disposable builder lists so every retained index is this update.
    for path in Path("/var/lib/apt/lists").iterdir():
        if path.is_file():
            path.unlink()
    with (evidence / "apt-update.log").open("xb") as stream:
        run("apt-get", *options, "-o", "APT::Update::Error-Mode=any", "update",
            stdout=stream, stderr=subprocess.STDOUT)
    metadata = []
    for source in SOURCES:
        name, _uri, suite, prefix = source
        base = Path("/var/lib/apt/lists") / f"{prefix}_dists_{suite}"
        shutil.copyfile(str(base) + "_InRelease", evidence / f"{name}.InRelease")
        candidates = list(base.parent.glob(base.name + "_main_binary-amd64_Packages*"))
        require(len(candidates) == 1)
        with (evidence / f"{name}.Packages").open("xb") as stream:
            run("/usr/lib/apt/apt-helper", "cat-file", str(candidates[0]), stdout=stream)
        key = evidence / "pgdg.gpg" if name == "pgdg" else DEBIAN_KEYRING
        metadata.extend(signed_index(evidence, source, key))
    shutil.copyfile(DEBIAN_KEYRING, evidence / "debian-archive-keyring.gpg")
    roots = resolution_roots(metadata)
    print(f"BUILD: empty-status solve, {len(roots)} roots", flush=True)
    (directory / "roots.txt").write_text("\n".join(roots)+"\n")
    empty = directory.parent / "empty-dpkg-status"
    empty.write_bytes(b"")
    with (evidence / "apt-download.log").open("xb") as stream:
        run("apt-get", *options, "-o", f"Dir::State::status={empty}",
            "-o", f"Dir::Cache::archives={packages}", "--download-only",
            "--no-install-recommends", "--no-remove", "-y", "install", *roots,
            stdout=stream, stderr=subprocess.STDOUT)
    # Keep no lock/partial content or arbitrary installed builder files.
    shutil.rmtree(packages / "partial", ignore_errors=True)
    (packages / "lock").unlink(missing_ok=True)
    print(f"BUILD: {len(list(packages.glob('*.deb')))} package downloads complete", flush=True)
    records, local_index = [], []
    for path in sorted(packages.glob("*.deb")):
        raw = path.read_bytes()
        sha256, size = digest(raw), str(len(raw))
        fields = run("dpkg-deb", "-f", str(path), "Package", "Version", "Architecture",
                     capture_output=True).stdout.decode()
        control = dict(line.split(": ", 1) for line in fields.strip().splitlines())
        matches = [p for p in metadata if p.get("SHA256") == sha256
                   and p.get("Size") == size and all(
                       p.get(k) == control[k] for k in ("Package", "Version", "Architecture"))]
        require(matches)
        filename = "packages/" + path.name
        stanza = dict(matches[0], Filename=filename)
        local_index.append("\n".join(f"{k}: {v}" for k, v in stanza.items()) + "\n\n")
        records.append({"name": control["Package"], "version": control["Version"],
                        "architecture": control["Architecture"], "file": filename})
    (directory / "Packages").write_text("".join(local_index))
    manifest = {"schema": "ciq-postgres-offline-v1", "target": TARGET_IMAGE,
                "architecture": "amd64", "source_revision": revision,
                "prepared_at": datetime.now(UTC).isoformat(),
                "ci_base_image": base_image, "roots": roots, "packages": records,
                "files": inventory(directory)}
    raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    (directory / "manifest.json").write_bytes(raw)
    verify(directory, digest(raw))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "verify"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--revision")
    parser.add_argument("--base-image")
    parser.add_argument("--debian-keyring", type=Path, default=DEBIAN_KEYRING)
    args = parser.parse_args()
    if args.action == "build":
        build(args.directory.resolve(), args.revision, args.base_image)
    else:
        verify(args.directory.resolve(), args.sha256, args.debian_keyring)


if __name__ == "__main__":
    main()
