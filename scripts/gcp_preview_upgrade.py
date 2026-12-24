"""Upgrade the retained synthetic preview on its VM, or return it to the prior release.

Starting a newer image migrates the retained database at once, the migrations are
forward-only, and the older image refuses the newer schema. So changing images
back is not a rollback: the prior database has to come back with them.

    fetch     pull two exact digests with a short-lived VM identity token
    upgrade   stop the app, back up, prove the backup restores, migrate, compare, start
    rollback  restore that backup beside the live database, swap, start the prior images

Nothing here builds an image, calls a billing API or starts or stops a VM. The
migrated database is renamed and kept on rollback, never dropped.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile
import urllib.request
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from scripts import gcp_preview_runtime as runtime
from scripts.verify_mvp_backup import digest_file, verify_package

ROOT = Path(__file__).resolve().parents[1]
PROBE = (ROOT / "scripts/mvp_recovery_probe.py").read_text()
BACKUPS = ROOT / "output/preview-upgrade"
TOKEN_URL = (
    "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
)
DATABASE = "cashlessiq"
PRIOR_SCHEMA = "0003_mvp"
TARGET_SCHEMA = "0005_agent_admission"
ADDED_TABLES = frozenset({
    "agent_admission_epoch", "agent_attempt", "agent_comparison",
    "agent_execution_grant", "agent_operation",
})
APP_SERVICES = ("gateway", "web", "api")
MIN_FREE_BYTES = 3 * 1024**3


class UpgradeError(RuntimeError):
    """A fixed stage name only; never command output, credentials or row values."""


@contextmanager
def stage(name: str):
    print(f"Preview upgrade stage: {name}", flush=True)
    try:
        yield
    except UpgradeError:
        raise
    except Exception as error:
        # Our own ValueErrors carry fixed text and are safe to show.
        detail = f" ({error})" if type(error) is ValueError else ""
        raise UpgradeError(f"Stopped at stage: {name}{detail}") from None


def compose(environment: dict[str, str], *args: str, timeout: int = 180, **kwargs) -> bytes:
    kwargs.setdefault("stdout", subprocess.PIPE)
    return subprocess.run(
        runtime.compose_command(*args),
        cwd=ROOT,
        env=environment,
        check=True,
        timeout=timeout,
        stderr=subprocess.PIPE,
        **kwargs,
    ).stdout


# --- Exact image pull ------------------------------------------------------


def identity_token(opener=None) -> str:
    """Read the VM's own registry-reader token; nothing is copied to or kept on the VM."""
    opener = opener or urllib.request.build_opener(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(TOKEN_URL, headers={"Metadata-Flavor": "Google"})
    with opener.open(request, timeout=5) as response:
        if response.headers.get("Metadata-Flavor") != "Google":
            raise ValueError("Expected the VM metadata service")
        payload = json.loads(response.read(65536))
    token = payload.get("access_token")
    if (
        payload.get("token_type") != "Bearer"
        or type(payload.get("expires_in")) is not int
        or payload["expires_in"] < 120
        or type(token) is not str
        or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{20,4096}", token)
    ):
        raise ValueError("Expected a usable short-lived VM identity token")
    return token


def pull(images: tuple[str, str], token: str) -> None:
    """Pull with a private, temporary Docker config; the saved login stays unused."""
    registry = images[0].split("/", 1)[0]
    credential = base64.b64encode(f"oauth2accesstoken:{token}".encode()).decode()
    with tempfile.TemporaryDirectory(prefix="ciq-registry-") as directory:
        config = Path(directory) / "config.json"
        with os.fdopen(os.open(config, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
            json.dump({"auths": {registry: {"auth": credential}}}, file)
        for image in images:
            subprocess.run(
                ["docker", "--config", directory, "pull", "--quiet", image],
                cwd=ROOT,
                check=True,
                timeout=600,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )


def images_of(values: dict[str, str]) -> tuple[str, str]:
    return tuple(values[key] for key in runtime.IMAGE_KEYS)


def require_cached(images: tuple[str, str]) -> None:
    values = dict(zip(runtime.IMAGE_KEYS, images, strict=True))
    runtime.require_cached_images(values, os.environ.copy())


def expected_images(api_image: str, web_image: str) -> tuple[str, str]:
    return runtime.expected_image("api", api_image), runtime.expected_image("web", web_image)


def require_free_disk() -> None:
    if shutil.disk_usage(ROOT).free < MIN_FREE_BYTES:
        raise ValueError("At least 3 GiB of free disk is required")


def fetch(api_image: str, web_image: str, *, token_source=identity_token) -> None:
    images = expected_images(api_image, web_image)
    with stage("disk-headroom"):
        require_free_disk()
    with stage("registry-pull"):
        pull(images, token_source())
        require_cached(images)
    print("Both exact images are cached. Nothing was started or changed.")


# --- Database --------------------------------------------------------------


def probe(environment: dict[str, str], target: str = "checkpoint") -> dict:
    """Hash every table read-only from a one-off container on the private network."""
    return json.loads(
        compose(
            environment, "run", "--rm", "--no-deps", "-T", "api",
            "/app/apps/api/.venv/bin/python", "-c", PROBE, target,
        )
    )


def in_database(environment: dict[str, str], *args: str, **kwargs) -> bytes:
    return compose(environment, "exec", "-T", "db", *args, **kwargs)


def running(environment: dict[str, str]) -> set[str]:
    return set(compose(environment, "ps", "--services", "--status", "running").decode().split())


def stop_application(environment: dict[str, str]) -> None:
    active = running(environment)
    if names := [name for name in APP_SERVICES if name in active]:
        compose(environment, "stop", *names)


def quiesce(environment: dict[str, str]) -> None:
    """Leave only PostgreSQL running, so the backup and comparison see no writers."""
    stop_application(environment)
    compose(
        environment, "up", "--no-build", "--pull", "never", "--no-deps", "--detach",
        "--wait", "--wait-timeout", "90", "db",
    )
    if running(environment) != {"db"}:
        raise ValueError("Expected only the preview database to be running")


def restore_copy(environment: dict[str, str], dump: Path, expected: dict) -> str:
    """Restore beside the live database and return the matching copy's name."""
    name = "ciq_rehearsal_" + uuid4().hex[:24]
    in_database(environment, "createdb", "-U", "ciq", "-T", "template0", name)
    try:
        with dump.open("rb") as source:
            in_database(
                environment, "pg_restore", "-U", "ciq", "--no-owner", "--no-privileges",
                "--exit-on-error", "-d", name, stdin=source,
            )
        if probe(environment, name)["manifest"] != expected:
            raise ValueError("Restored copy does not match the backup manifest")
    except BaseException:
        in_database(environment, "dropdb", "-U", "ciq", "--if-exists", name)
        raise
    return name


def back_up(environment: dict[str, str], directory: Path, images: tuple[str, str]) -> dict:
    frame = probe(environment)
    dump = directory / "current.dump"
    with os.fdopen(os.open(dump, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as output:
        in_database(
            environment, "pg_dump", "-U", "ciq", "-d", DATABASE, "--format=custom",
            "--no-owner", "--no-privileges", "--lock-wait-timeout=5s", stdout=output,
        )
    copy = restore_copy(environment, dump, frame["manifest"])
    in_database(environment, "dropdb", "-U", "ciq", copy)
    write_private(
        directory / "verified.json",
        {
            "schema": frame["schema"],
            "tables": frame["manifest"],
            "dump": {
                "file": "current.dump",
                "bytes": dump.stat().st_size,
                "sha256": digest_file(dump),
            },
        },
    )
    write_private(directory / "release.json", dict(zip(("api", "web"), images, strict=True)))
    verify_package(directory)
    return frame


def write_private(path: Path, content: dict) -> None:
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as file:
        json.dump(content, file, indent=2)


def verify_migration(before: dict, after: dict) -> int:
    """Every earlier table must be byte-identical; only the reviewed empty ones may appear."""
    if after["schema"] != TARGET_SCHEMA:
        raise ValueError("Migration did not reach the expected schema")
    old, new = before["manifest"], after["manifest"]
    added = ADDED_TABLES if before["schema"] == PRIOR_SCHEMA else frozenset()
    if set(new) != set(old) | added or set(old) & added:
        raise ValueError("Unexpected table inventory after migration")
    if any(new[name]["rows"] for name in added):
        raise ValueError("New agent tables must start empty")
    unchanged = set(old) - ({"alembic_version"} if added else set())
    if any(old[name] != new[name] for name in unchanged):
        raise ValueError("Existing workflow records changed during migration")
    return len(unchanged)


def start(environment: dict[str, str]) -> None:
    compose(
        environment, "up", "--no-build", "--pull", "never", "--detach", "--wait",
        "--wait-timeout", "240", timeout=300,
    )


# --- Operations ------------------------------------------------------------


def upgrade(api_image: str, web_image: str) -> Path:
    images = expected_images(api_image, web_image)
    prior = images_of(runtime.validate())
    if images == prior:
        raise ValueError("The preview already selects these exact images")
    with stage("preflight"):
        # The prior images must stay cached too: rollback cannot depend on the registry.
        require_cached(prior)
        require_cached(images)
        require_free_disk()
        environment = runtime.check()
    directory = BACKUPS / uuid4().hex
    directory.mkdir(parents=True, mode=0o700)
    try:
        with stage("stop-application"):
            quiesce(environment)
        with stage("verified-backup"):
            before = back_up(environment, directory, prior)
    except UpgradeError:
        # Nothing has been migrated or reselected yet, so the old release can simply restart.
        print("The prior release and its database are unchanged. To start it again:")
        print("  python3 -m scripts.gcp_preview_runtime up --cached-images", flush=True)
        raise
    print(f"Backup restored and matched {len(before['manifest'])} tables.")
    print("To return to the prior release at any point from here:")
    print(f"  python3 -m scripts.gcp_preview_upgrade rollback --backup {directory}", flush=True)
    try:
        with stage("migrate"):
            runtime.set_images(*images, replace=True)
            environment = runtime.check()
            compose(environment, "run", "--rm", "--no-deps", "-T", "migrate")
        with stage("compare-records"):
            unchanged = verify_migration(before, probe(environment))
        print(f"Migration kept all {unchanged} earlier tables unchanged.")
        with stage("start-application"):
            start(environment)
    except UpgradeError:
        # Fail closed: nobody should work on a half-upgraded preview.
        try:
            stop_application(environment)
        except (subprocess.SubprocessError, OSError):
            print("The application may still be running; stop it before anything else.")
        raise
    print("Upgraded preview is healthy on the loopback gateway. No tunnel was started.")
    return directory


def rollback(directory: Path) -> str:
    directory = Path(directory).resolve()
    with stage("preflight"):
        manifest = verify_package(directory)
        release = json.loads((directory / "release.json").read_text())
        if set(release) != {"api", "web"}:
            raise ValueError("Expected the prior release's two exact images")
        prior = expected_images(release["api"], release["web"])
        require_cached(prior)
        require_free_disk()
        environment = runtime.check()
    with stage("stop-application"):
        quiesce(environment)
    with stage("restore-backup"):
        copy = restore_copy(environment, directory / "current.dump", manifest["tables"])
    retired = "ciq_retired_" + uuid4().hex[:24]
    with stage("switch-release"):
        # Select the prior images first. If this stops before the swap, they refuse
        # the newer schema, so nothing can run against or migrate the wrong database.
        runtime.set_images(*prior, replace=True)
        environment = runtime.check()
        in_database(
            environment, "psql", "-U", "ciq", "-d", "postgres", "-v", "ON_ERROR_STOP=1",
            "--single-transaction",
            "-c", f"ALTER DATABASE {DATABASE} RENAME TO {retired}",
            "-c", f"ALTER DATABASE {copy} RENAME TO {DATABASE}",
        )
        live = probe(environment)
        if (live["schema"], live["manifest"]) != (manifest["schema"], manifest["tables"]):
            raise ValueError("Live database does not match the verified backup")
    with stage("start-application"):
        start(environment)
    print(f"Prior release is healthy with all {len(manifest['tables'])} tables restored.")
    print(f"The replaced database is kept as {retired}; it holds anything saved after the upgrade.")
    return retired


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    actions = parser.add_subparsers(dest="action", required=True)
    for action in ("fetch", "upgrade"):
        command = actions.add_parser(action)
        command.add_argument("--api-image", required=True)
        command.add_argument("--web-image", required=True)
    actions.add_parser("rollback").add_argument("--backup", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.action == "rollback":
            rollback(args.backup)
        else:
            {"fetch": fetch, "upgrade": upgrade}[args.action](args.api_image, args.web_image)
    except (UpgradeError, ValueError) as error:
        print(error)
        print("Preview upgrade stopped. No backup, release image or live database was deleted.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
