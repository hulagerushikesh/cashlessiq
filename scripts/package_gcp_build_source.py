"""Package only the committed image inputs for one approved Cloud Build; no upload.

Content comes from Git objects, never the working tree, so ignored credentials,
generated output and owner media cannot enter. Archives carry no timestamps, so
one revision packages identically on one machine; `verify` compares content with
Git, not archive bytes. Submitting it is a separate, separately approved step.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import re
import subprocess
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "output/gcp-preview"
INPUTS = (
    ".dockerignore",
    "apps/api/Dockerfile",
    "apps/api/alembic.ini",
    "apps/api/migrations",
    "apps/api/pyproject.toml",
    "apps/api/src",
    "apps/api/uv.lock",
    "apps/web",
    "deploy/gcp-preview/cloudbuild.yml",
    "package-lock.json",
    "package.json",
    "packages/api-client",
    "packages/contracts",
    "packages/domain",
    "src/cashlessiq/decision_schema.py",
    "src/cashlessiq/rules",
    "src/cashlessiq/source_decision.py",
    "src/cashlessiq/source_history.py",
    "src/cashlessiq/source_recommendation.py",
)
UNSAFE = re.compile(r"(^|/)(\.env[^/]*|output|submission|node_modules)(/|$)|\.(pem|key|gpg|mp4)$")


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], cwd=ROOT, check=True, capture_output=True).stdout


def committed_files(revision: str) -> dict[str, bytes]:
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Use one exact 40-character revision")
    files = {}
    with tarfile.open(
        fileobj=io.BytesIO(git("archive", "--format=tar", revision, "--", *INPUTS))
    ) as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or UNSAFE.search(member.name):
                raise ValueError(f"Unexpected build input: {member.name}")
            files[member.name] = archive.extractfile(member).read()
    return files


def build(revision: str) -> bytes:
    plain = io.BytesIO()
    with tarfile.open(fileobj=plain, mode="w", format=tarfile.PAX_FORMAT) as archive:
        for name, data in sorted(committed_files(revision).items()):
            entry = tarfile.TarInfo(name)
            entry.size, entry.mode, entry.mtime = len(data), 0o644, 0
            archive.addfile(entry, io.BytesIO(data))
    return gzip.compress(plain.getvalue(), mtime=0)


def create(revision: str) -> Path:
    data = build(revision)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    path = OUTPUT / f"build-source-{revision[:12]}-minimal.tar.gz"
    with path.open("xb") as file:
        file.write(data)
    digest = hashlib.sha256(data).hexdigest()
    path.with_suffix(path.suffix + ".sha256").write_text(f"{digest}  {path.name}\n")
    print(f"Created build source: {path}")
    print(f"SHA-256: {digest}")
    print("Nothing was uploaded, built or started.")
    return path


def verify(path: Path, revision: str) -> int:
    """Compare every file with Git, so a stale or altered archive is not submitted."""
    expected = committed_files(revision)
    with tarfile.open(path, "r:gz") as archive:
        members = archive.getmembers()
        if any(not member.isfile() for member in members) or len(members) != len(expected):
            raise ValueError("Build source has unexpected entries")
        actual = {member.name: archive.extractfile(member).read() for member in members}
    if actual != expected:
        raise ValueError("Build source does not match the revision")
    print(f"Build source matches all {len(expected)} committed inputs at {revision[:12]}.")
    return len(expected)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=("create", "verify"))
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--revision", help="Defaults to the current commit")
    args = parser.parse_args()
    revision = args.revision or git("rev-parse", "HEAD").decode().strip()
    if args.action == "create":
        create(revision)
    elif args.path:
        verify(args.path, revision)
    else:
        parser.error("verify requires an archive path")


if __name__ == "__main__":
    main()
