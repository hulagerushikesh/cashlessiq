"""Rehearse the real preview upgrade and rollback on a disposable GitHub runner.

Builds the deployed revision and the current one from their packaged build source,
serves them from a password-protected registry on loopback, and drives the same
helper the VM uses. Refuses to run anywhere except this repository's CI.

This cannot show the VM's own identity token, its memory, the tunnel or the
images already in the cloud registry; base images are resolved at rehearsal time.
"""

from __future__ import annotations

import argparse
import base64
import io
import json
import secrets
import subprocess
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from scripts import check_gcp_preview_plan, package_gcp_build_source
from scripts import gcp_preview_runtime as runtime
from scripts import gcp_preview_upgrade as preview
from scripts.check_mvp_recovery import require_restart_permission
from scripts.verify_mvp_backup import verify_package

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "output/preview-upgrade-rehearsal"
STATE = WORK / "state.json"
CHECKPOINT = ROOT / "output/owner-preview/recovery-checkpoint.json"
DEPLOYED = "79408862a15454565f09744edd90c25b3d4df1d4"
REGISTRY = "localhost:5000/ciq-preview"
CONTAINER = "ciq-upgrade-registry"
ORIGIN = "http://127.0.0.1:3080"


def run(*args: str, **kwargs) -> subprocess.CompletedProcess:
    kwargs.setdefault("check", True)
    return subprocess.run(args, cwd=ROOT, **kwargs)


def output(*args: str) -> str:
    return run(*args, stdout=subprocess.PIPE, text=True).stdout.strip()


def state() -> dict:
    return json.loads(STATE.read_text())


def save(**values) -> None:
    current = state() if STATE.exists() else {}
    STATE.write_text(json.dumps({**current, **values}))
    STATE.chmod(0o600)


def use_rehearsal_registry() -> None:
    """Change only the registry address and browser origin; keep every other check."""
    plan = json.loads(check_gcp_preview_plan.PLAN.read_text())
    plan["build"]["registry"] = REGISTRY
    path = WORK / "plan.json"
    path.write_text(json.dumps(plan))
    check_gcp_preview_plan.PLAN = path
    original = runtime.compose_environment
    runtime.compose_environment = lambda values: {**original(values), "CIQ_WEB_ORIGIN": ORIGIN}


def start_registry() -> str:
    token = secrets.token_hex(24)
    auth = WORK / "auth"
    auth.mkdir()
    (auth / "htpasswd").write_text(
        output(
            "docker", "run", "--rm", "--entrypoint", "htpasswd", "httpd:2.4-alpine",
            "-Bbn", "oauth2accesstoken", token,
        )
        + "\n"
    )
    run(
        "docker", "run", "--detach", "--name", CONTAINER,
        "--publish", "127.0.0.1:5000:5000", "--volume", f"{auth}:/auth:ro",
        "--env", "REGISTRY_AUTH=htpasswd", "--env", "REGISTRY_AUTH_HTPASSWD_REALM=rehearsal",
        "--env", "REGISTRY_AUTH_HTPASSWD_PATH=/auth/htpasswd", "registry:2",
        stdout=subprocess.DEVNULL,
    )
    return token


def build_release(revision: str, token: str) -> dict[str, str]:
    """Build exactly the packaged inputs with the Cloud Build arguments, then push."""
    images = {}
    with tempfile.TemporaryDirectory(prefix="ciq-build-") as source, \
            tempfile.TemporaryDirectory(prefix="ciq-push-") as config:
        with tarfile.open(
            fileobj=io.BytesIO(package_gcp_build_source.build(revision)), mode="r:gz"
        ) as archive:
            archive.extractall(source, filter="data")
        credential = base64.b64encode(f"oauth2accesstoken:{token}".encode()).decode()
        Path(config, "config.json").write_text(
            json.dumps({"auths": {REGISTRY.split("/")[0]: {"auth": credential}}})
        )
        for service, options in (("web", ("--target=production",)), ("api", ())):
            tag = f"{REGISTRY}/{service}:{revision[:12]}"
            run(
                "docker", "build", "--quiet", "--platform=linux/amd64", *options,
                "-f", f"{source}/apps/{service}/Dockerfile", "-t", tag, source,
            )
            run("docker", "--config", config, "push", "--quiet", tag, stdout=subprocess.DEVNULL)
            digests = json.loads(
                output("docker", "image", "inspect", "--format", "{{json .RepoDigests}}", tag)
            )
            images[service] = next(d for d in digests if d.startswith(f"{REGISTRY}/{service}@"))
            # Drop the local copy so the helper really has to pull it by digest.
            run("docker", "image", "rm", "--force", tag, stdout=subprocess.DEVNULL)
    return images


def build() -> None:
    WORK.mkdir(parents=True)
    token = start_registry()
    revisions = {"prior": DEPLOYED, "current": output("git", "rev-parse", "HEAD")}
    with ThreadPoolExecutor(2) as pool:
        jobs = {
            name: pool.submit(build_release, revision, token)
            for name, revision in revisions.items()
        }
        save(token=token, **{name: job.result() for name, job in jobs.items()})
    anonymous = run(
        "docker", "pull", "--quiet", state()["prior"]["api"], check=False, capture_output=True
    )
    assert anonymous.returncode, "The rehearsal registry must refuse an anonymous pull"
    print("Both releases built from packaged source and pushed; anonymous pull refused.")


def release(name: str) -> tuple[str, str]:
    return state()[name]["api"], state()[name]["web"]


def fetch(name: str) -> None:
    preview.fetch(*release(name), token_source=lambda: state()["token"])


def start_prior() -> None:
    fetch("prior")
    runtime.set_images(*release("prior"))
    preview.start(runtime.check())
    frame = preview.probe(runtime.check())
    assert frame["schema"] == preview.PRIOR_SCHEMA
    print(f"Deployed release is running on {frame['schema']} with {len(frame['manifest'])} tables.")


def upgrade() -> None:
    fetch("current")
    directory = preview.upgrade(*release("current"))
    save(backup=str(directory))
    environment = runtime.check()
    frame = preview.probe(environment)
    CHECKPOINT.write_text(json.dumps(frame["sample"]))
    CHECKPOINT.chmod(0o600)
    rows = sum(table["rows"] for table in verify_package(directory)["tables"].values())
    assert rows > 50, "Expected a populated database, not an empty rehearsal"
    print(f"Upgrade kept {rows} rows across the earlier tables.")


def refuse_image_only_rollback() -> None:
    """Show why the database must return with the images: the old release cannot migrate."""
    environment = runtime.check()
    prior = dict(zip(runtime.IMAGE_KEYS, release("prior"), strict=True))
    result = subprocess.run(
        runtime.compose_command("run", "--rm", "--no-deps", "-T", "migrate"),
        cwd=ROOT, env={**environment, **prior}, capture_output=True, timeout=120, check=False,
    )
    assert result.returncode, "The prior image unexpectedly accepted the newer schema"
    assert b"0005_agent_admission" in result.stdout + result.stderr
    assert preview.probe(environment)["schema"] == preview.TARGET_SCHEMA
    print("Prior image refuses the upgraded database; it was left unchanged.")


def rollback() -> None:
    directory = Path(state()["backup"])
    retired = preview.rollback(directory)
    environment = runtime.check()
    names = preview.in_database(
        environment, "psql", "-U", "ciq", "-d", "postgres", "-At",
        "-c", "SELECT datname FROM pg_database ORDER BY 1",
    ).decode().split()
    assert retired in names and not [n for n in names if n.startswith("ciq_rehearsal_")]
    kept = preview.in_database(
        environment, "psql", "-U", "ciq", "-d", retired, "-At",
        "-c", "SELECT version_num FROM alembic_version",
    ).decode().strip()
    assert kept == preview.TARGET_SCHEMA
    print("Rollback kept the replaced database and left no temporary copy.")


def main() -> None:
    actions = {
        "build": build,
        "start-prior": start_prior,
        "upgrade": upgrade,
        "refuse-image-only-rollback": refuse_image_only_rollback,
        "rollback": rollback,
    }
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=tuple(actions))
    args = parser.parse_args()
    require_restart_permission("preview")
    if args.action != "build":
        use_rehearsal_registry()
    actions[args.action]()


if __name__ == "__main__":
    main()
