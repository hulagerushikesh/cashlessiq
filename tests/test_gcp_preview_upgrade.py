"""The retained preview is never migrated or rolled back without a proven backup.

A fake Compose stands in for Docker and PostgreSQL: these tests fix the order of
operations and the refusals. The disposable CI rehearsal runs the real thing.
"""

import io
import json
import stat
import subprocess
import tarfile

import pytest

from scripts import check_preview_upgrade as rehearsal
from scripts import gcp_preview_runtime as runtime
from scripts import gcp_preview_upgrade as preview
from scripts import package_gcp_build_source as source
from scripts import package_gcp_preview as package
from tests.test_gcp_preview_delivery import image, private_environment

PRIOR = (image("api", "a"), image("web", "b"))
NEXT = (image("api", "c"), image("web", "d"))


def table(rows=3, digest="1"):
    return {"columns": [["id", "text", True]], "rows": rows, "sha256": digest * 64}


OLD_TABLES = {**{f"t{n}": table() for n in range(10)}, "alembic_version": table(1, "3")}
NEW_TABLES = {
    **OLD_TABLES,
    "alembic_version": table(1, "5"),
    **{name: table(0, "e") for name in preview.ADDED_TABLES},
}
BEFORE = {"schema": preview.PRIOR_SCHEMA, "manifest": OLD_TABLES}
AFTER = {"schema": preview.TARGET_SCHEMA, "manifest": NEW_TABLES}


class FakeStack:
    """Databases, running services and selected images, with an ordered event log."""

    def __init__(self, fail=None):
        self.databases = {preview.DATABASE: BEFORE}
        self.running = {"db", "api", "web", "gateway"}
        self.events, self.fail = [], fail
        self.migrated = AFTER

    def selected(self):
        return preview.images_of(runtime.validate())

    def compose(self, environment, *args, timeout=180, stdout=None, stdin=None, **kwargs):
        event = self.name(args)
        self.events.append(event)
        if event == self.fail:
            if event == "start":
                self.running |= {"api", "web"}  # Compose can fail after starting some services.
            raise subprocess.CalledProcessError(1, ["docker", "secret-argument"])
        if event == "ps":
            return "\n".join(self.running).encode()
        if event == "stop":
            self.running -= set(args[1:])
        elif event == "start-db":
            self.running.add("db")
        elif event == "start":
            self.running |= {"api", "web", "gateway"}
        elif event == "probe":
            target = preview.DATABASE if args[-1] == "checkpoint" else args[-1]
            return json.dumps(self.databases[target]).encode()
        elif event == "createdb":
            self.databases[args[-1]] = None
        elif event == "dropdb":
            assert args[-1].startswith("ciq_rehearsal_"), "Only an owned copy may be dropped"
            self.databases.pop(args[-1])
        elif event == "pg_dump":
            stdout.write(b"PGDMP" + json.dumps(self.databases[preview.DATABASE]).encode())
        elif event == "pg_restore":
            self.databases[args[-1]] = json.loads(stdin.read()[5:])
        elif event == "swap":
            for statement in args[-3], args[-1]:
                _, _, old, _, _, new = statement.split()
                assert new not in self.databases
                self.databases[new] = self.databases.pop(old)
        elif event == "migrate":
            assert self.selected() == NEXT
            self.databases[preview.DATABASE] = self.migrated
        return b""

    @staticmethod
    def name(args):
        if args[0] == "exec":
            return "swap" if args[3] == "psql" else args[3]
        if args[0] == "run":
            return "migrate" if args[-1] == "migrate" else "probe"
        if args[0] == "up":
            assert "--no-build" in args and args[args.index("--pull") + 1] == "never"
            return "start-db" if args[-1] == "db" else "start"
        return args[0]


@pytest.fixture
def stack(tmp_path, monkeypatch):
    def build(fail=None):
        fake = FakeStack(fail)
        env = tmp_path / ".env.owner-preview.local"
        private_environment(env)
        monkeypatch.setattr(runtime, "ENV_FILE", env)
        runtime.set_images(*PRIOR)
        monkeypatch.setattr(runtime, "check", lambda: runtime.validate())
        monkeypatch.setattr(preview, "compose", fake.compose)
        monkeypatch.setattr(preview, "require_cached", lambda images: None)
        monkeypatch.setattr(preview, "require_free_disk", lambda: None)
        monkeypatch.setattr(preview, "BACKUPS", tmp_path / "backups")
        return fake

    return build


# --- Registry sign-in ------------------------------------------------------


class Response(io.BytesIO):
    def __init__(self, payload, flavor="Google"):
        super().__init__(json.dumps(payload).encode())
        self.headers = {"Metadata-Flavor": flavor}


class Opener:
    def __init__(self, response):
        self.response, self.request = response, None

    def open(self, request, timeout):
        self.request = request
        return self.response


GOOD_TOKEN = {"access_token": "ya29.fictional-token-value", "token_type": "Bearer",
              "expires_in": 3000}


def test_identity_token_uses_only_the_vm_metadata_service():
    opener = Opener(Response(GOOD_TOKEN))
    assert preview.identity_token(opener) == GOOD_TOKEN["access_token"]
    assert opener.request.full_url.startswith("http://metadata.google.internal/")
    assert opener.request.get_header("Metadata-flavor") == "Google"


@pytest.mark.parametrize(
    "response",
    [
        Response(GOOD_TOKEN, flavor=None),
        Response({**GOOD_TOKEN, "expires_in": 30}),
        Response({**GOOD_TOKEN, "expires_in": True}),
        Response({**GOOD_TOKEN, "token_type": "Basic"}),
        Response({**GOOD_TOKEN, "access_token": "line\nbreak-in-the-token-value"}),
        Response({}),
    ],
)
def test_identity_token_rejects_unusable_answers_without_showing_them(response):
    with pytest.raises(ValueError) as error:
        preview.identity_token(Opener(response))
    assert "token-value" not in str(error.value)


def test_pull_keeps_the_token_out_of_arguments_and_removes_it(monkeypatch):
    seen = []

    def run(command, **kwargs):
        config = command[2]
        path = preview.Path(config) / "config.json"
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert list(json.loads(path.read_text())["auths"]) == ["us-central1-docker.pkg.dev"]
        assert "fictional-token" not in " ".join(command)
        seen.append((config, command[-1]))

    monkeypatch.setattr(preview.subprocess, "run", run)
    preview.pull(NEXT, "fictional-token")
    assert [name for _, name in seen] == list(NEXT)
    assert not preview.Path(seen[0][0]).exists()


def test_fetch_changes_nothing_but_the_image_cache(stack, monkeypatch):
    fake = stack()
    pulled = []
    monkeypatch.setattr(preview, "pull", lambda images, token: pulled.append((images, token)))
    preview.fetch(*NEXT, token_source=lambda: "fictional-token")
    assert pulled == [(NEXT, "fictional-token")]
    assert not fake.events and fake.selected() == PRIOR


# --- Migration comparison --------------------------------------------------


def test_migration_accepts_only_the_reviewed_empty_tables():
    assert preview.verify_migration(BEFORE, AFTER) == 10
    assert preview.verify_migration(AFTER, AFTER) == len(NEW_TABLES)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"schema": preview.PRIOR_SCHEMA}, "expected schema"),
        ({"manifest": {**NEW_TABLES, "t1": table(3, "2")}}, "records changed"),
        ({"manifest": {**NEW_TABLES, "t1": table(4)}}, "records changed"),
        ({"manifest": {**NEW_TABLES, "surprise": table(0)}}, "table inventory"),
        ({"manifest": {k: v for k, v in NEW_TABLES.items() if k != "t1"}}, "table inventory"),
        ({"manifest": {**NEW_TABLES, "synthetic_input": table(1)}}, "start empty"),
    ],
)
def test_migration_refuses_any_other_difference(change, message):
    with pytest.raises(ValueError, match=message):
        preview.verify_migration(BEFORE, {**AFTER, **change})


# --- Upgrade ---------------------------------------------------------------


def test_upgrade_proves_a_restore_before_selecting_the_new_release(stack, capsys):
    fake = stack()
    directory = preview.upgrade(*NEXT)
    steps = [event for event in fake.events if event != "ps"]
    assert steps == [
        "stop", "start-db", "probe", "pg_dump", "createdb", "pg_restore", "probe", "dropdb",
        "migrate", "probe", "start",
    ]
    assert fake.selected() == NEXT
    assert list(fake.databases) == [preview.DATABASE]
    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert all(stat.S_IMODE(path.stat().st_mode) == 0o600 for path in directory.iterdir())
    assert json.loads((directory / "release.json").read_text()) == {
        "api": PRIOR[0], "web": PRIOR[1],
    }
    assert f"rollback --backup {directory}" in capsys.readouterr().out


@pytest.mark.parametrize("fail", ["stop", "start-db", "pg_dump", "createdb", "pg_restore"])
def test_failure_before_migration_leaves_the_prior_release_selected(stack, fail, capsys):
    fake = stack(fail)
    with pytest.raises(preview.UpgradeError) as error:
        preview.upgrade(*NEXT)
    assert "secret-argument" not in str(error.value)
    assert "migrate" not in fake.events and fake.selected() == PRIOR
    assert fake.databases == {preview.DATABASE: BEFORE}
    assert "prior release and its database are unchanged" in capsys.readouterr().out


def test_backup_that_restores_differently_blocks_the_upgrade(stack, monkeypatch):
    fake = stack()
    original = fake.compose

    def corrupt(environment, *args, **kwargs):
        result = original(environment, *args, **kwargs)
        if fake.name(args) == "pg_restore":
            fake.databases[args[-1]] = {**BEFORE, "manifest": {**OLD_TABLES, "t1": table(2)}}
        return result

    monkeypatch.setattr(preview, "compose", corrupt)
    with pytest.raises(preview.UpgradeError, match="does not match the backup manifest"):
        preview.upgrade(*NEXT)
    assert "migrate" not in fake.events and list(fake.databases) == [preview.DATABASE]


@pytest.mark.parametrize("fail", ["migrate", "start"])
def test_failed_upgrade_leaves_the_application_stopped(stack, fail):
    fake = stack(fail)
    with pytest.raises(preview.UpgradeError, match="Stopped at stage"):
        preview.upgrade(*NEXT)
    assert fake.running == {"db"}


def test_changed_records_stop_the_upgrade_before_the_application_starts(stack):
    fake = stack()
    fake.migrated = {**AFTER, "manifest": {**NEW_TABLES, "t1": table(2)}}
    with pytest.raises(preview.UpgradeError, match="records changed"):
        preview.upgrade(*NEXT)
    assert "start" not in fake.events and fake.running == {"db"}


def test_upgrade_requires_a_different_release(stack):
    fake = stack()
    with pytest.raises(ValueError, match="already selects"):
        preview.upgrade(*PRIOR)
    assert not fake.events


# --- Rollback --------------------------------------------------------------


def test_rollback_restores_the_prior_pair_and_keeps_the_newer_database(stack):
    fake = stack()
    directory = preview.upgrade(*NEXT)
    fake.events.clear()
    retired = preview.rollback(directory)
    assert fake.selected() == PRIOR
    assert fake.databases == {preview.DATABASE: BEFORE, retired: AFTER}
    steps = [event for event in fake.events if event != "ps"]
    assert steps == [
        "stop", "start-db", "createdb", "pg_restore", "probe", "swap", "probe", "start",
    ]


@pytest.mark.parametrize("fail", ["migrate", "start"])
def test_rollback_recovers_from_an_interrupted_upgrade(stack, fail, tmp_path):
    fake = stack(fail)
    with pytest.raises(preview.UpgradeError):
        preview.upgrade(*NEXT)
    fake.fail = None
    (directory,) = (tmp_path / "backups").iterdir()
    preview.rollback(directory)
    assert fake.databases[preview.DATABASE] == BEFORE
    assert fake.selected() == PRIOR and "gateway" in fake.running


def test_interrupted_swap_cannot_run_the_newer_release(stack):
    fake = stack()
    directory = preview.upgrade(*NEXT)
    fake.fail = "swap"
    with pytest.raises(preview.UpgradeError, match="switch-release"):
        preview.rollback(directory)
    assert fake.selected() == PRIOR and fake.running == {"db"}
    assert fake.databases[preview.DATABASE] == AFTER


def test_altered_backup_is_refused_before_anything_stops(stack):
    fake = stack()
    directory = preview.upgrade(*NEXT)
    with (directory / "current.dump").open("ab") as file:
        file.write(b"x")
    fake.events.clear()
    with pytest.raises(preview.UpgradeError, match="preflight"):
        preview.rollback(directory)
    assert not fake.events and fake.selected() == NEXT


# --- Packaging and rehearsal guard -----------------------------------------


def test_runtime_command_cannot_skip_the_verified_upgrade(monkeypatch):
    arguments = ["set-images", "--api-image", NEXT[0], "--web-image", NEXT[1], "--replace"]
    monkeypatch.setattr("sys.argv", ["gcp_preview_runtime", *arguments])
    with pytest.raises(SystemExit):
        runtime.main()


def test_runtime_bundle_carries_every_module_the_upgrade_imports():
    assert {
        "scripts/gcp_preview_upgrade.py",
        "scripts/mvp_recovery_probe.py",
        "scripts/verify_mvp_backup.py",
    } <= set(package.FILES)


def test_build_source_holds_only_committed_image_inputs(tmp_path):
    revision = source.git("rev-parse", "HEAD").decode().strip()
    data = source.build(revision)
    assert data == source.build(revision)
    path = tmp_path / "source.tar.gz"
    path.write_bytes(data)
    assert source.verify(path, revision) > 100
    with tarfile.open(path) as archive:
        names = archive.getnames()
    assert not [name for name in names if source.UNSAFE.search(name)]
    assert not [name for name in names if name.startswith(("tests/", "scripts/", "docs/"))]


def test_build_source_rejects_altered_content_and_loose_revisions(tmp_path):
    revision = source.git("rev-parse", "HEAD").decode().strip()
    path = tmp_path / "source.tar.gz"
    files = source.committed_files(revision)
    files["package.json"] += b" "
    with tarfile.open(path, "w:gz") as archive:
        for name, content in files.items():
            package.add_bytes(archive, name, content)
    with pytest.raises(ValueError, match="does not match"):
        source.verify(path, revision)
    with pytest.raises(ValueError, match="exact 40-character"):
        source.build("HEAD")


@pytest.mark.parametrize("name", [".env.local", "apps/web/.env", "output/x", "keys/a.pem"])
def test_unsafe_build_inputs_are_recognised(name):
    assert source.UNSAFE.search(name)


def test_rehearsal_refuses_to_run_outside_disposable_ci(monkeypatch):
    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)
    monkeypatch.setattr("sys.argv", ["check_preview_upgrade", "build"])
    with pytest.raises(ValueError, match="disposable GitHub CI"):
        rehearsal.main()
