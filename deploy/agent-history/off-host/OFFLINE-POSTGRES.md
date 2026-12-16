# Offline PostgreSQL 17 preparation

This is public-package preparation for the [dedicated host proposal](GCP-SETUP.md),
not permission to provision or install on an owner's host. The agent stays inactive.

The manual `Offline PostgreSQL 17 bundle` GitHub workflow uses a standard public
runner. Docker runs only on that disposable runner. It never accesses GCP,
Snowflake, application data, owner media or repository secrets. Workflow permissions
are read-only; checkout does not persist its credential. Only the public package
bundle, signed metadata, checksums and acceptance log are retained, for seven days.

## What the workflow checks

1. Resolve an official Debian `bookworm-slim` amd64 image to an immutable digest.
   Record that digest separately from the proposed exact GCE image name. The CI
   container is **not** the GCE image and is not proof of guest-agent/OS Login behavior.
2. Fetch only Debian bookworm/updates/security and the official PostgreSQL
   bookworm-pgdg repository. APT must accept every signed index with its ordinary
   validity checks; unauthenticated repositories and retries are disabled. Pin the
   PostgreSQL primary key fingerprint to
   `B97B0AFCAA1A47F044F244A07FCC7D46ACCC4CF8`.
3. Independently verify each InRelease with `gpgv`, including the SHA-256 and size
   of the uncompressed Packages index. Reject expired Valid-Until fields, future
   signed dates and bundles prepared more than seven days ago. The Debian trust
   anchor comes from the
   system's archive keyring, not merely a key accepted from inside the bundle.
4. Resolve `postgresql-17`, its client, APT, certificates and **all required/essential
   Debian packages against an empty dpkg status**. This deliberately includes the
   essential runtime dependencies that Debian metadata can assume exist already.
   No installed builder dependency may satisfy that resolver. No unversioned
   `postgresql` metapackage is requested. Bound downloads to 300 MB and fewer than
   250 packages; exceeding either gate fails instead of widening limits silently.
5. Bind every downloaded `.deb` name/version/architecture/size/SHA-256 and its
   complete dependency metadata to an authenticated index entry. Construct a local
   index by rewriting only the package's Filename. Record exact versions, full file
   inventory, source revision and fixture digest in `manifest.json`.
6. Verify independently on the runner using its Debian archive keyring and reject
   changed package bytes before any installation. Resolve the complete essential
   closure again from the local index with an empty package database.
7. Install pinned PG17 server/client versions in a fresh minimal Debian container
   with `--network none`, read-only bundle mounts and no remote APT sources.
   Set package service policy to exit 101, mask the packaged systemd service and
   template, and set `create_main_cluster=false` before
   installation. Use cached package files with `--no-download`; reject dpkg audit
   failures or any automatically created cluster.
8. Manually initialize a fresh disposable cluster with TCP listening disabled,
   local peer authentication, rejected host authentication and SCRAM password
   encryption. This packaging probe uses no TLS or real credentials. Any package-
   generated default certificate stays in the discarded fixture and is not an
   accepted host identity or exported artifact.
   Check the actual PG17 server version/configuration, no TCP listeners, and the
   five templates in their documented order using fixed dummy schema/owner names.
   Stop the server explicitly and discard the container. This is not the later
   TLS/SCRAM principal-expiry, IAM, recovery or installed launcher acceptance.

The final archive has no installer that starts services. Its manifest SHA-256 and
archive SHA-256 must be retained separately from the archive, together with the
original successful run URL/source revision. Unsigned manifest hashes copied from
an untrusted archive alone are not provenance. A valid signature proves archive
publication, not that a package is free of defects or safe to activate.

References: [official PostgreSQL Debian repository and signing key](https://www.postgresql.org/download/linux/debian/),
[APT archive authentication](https://manpages.debian.org/bookworm/apt/apt-secure.8.en.html),
[Debian cluster creation/start controls](https://manpages.debian.org/bookworm/postgresql-common/pg_createcluster.1.en.html).

## After successful disposable acceptance

Download and verify the public artifact before starting a paid VM. Keep it under
ignored `output/`; do not put package binaries in Git or confuse it with the
separately accepted agent runtime archive. Retain only the public verification
record in the handoff, including package versions/count/bytes and exact CI digest.

**Owner spend/window approval is still required.** After approval, transfer through
IAP and reverify original archive/manifest hashes and signatures on the target.
Before installing, inspect the actual Debian 12 amd64 baseline, installed versions,
APT solver plan and missing dependencies using only the verified local index and
cache with remote sources disabled. Reject removals, downgrades, unrelated GCE
guest/OS Login changes, broken packages or a missing dependency. The full closure
in the bundle is availability insurance, not an instruction to reinstall every
essential package or replace the OS. Do not run `dpkg -i packages/*.deb` on the VM.

The target's baseline is not proven by a minimal container. Any mismatch stops the
setup; no public IP/NAT, unreviewed download, larger machine, automatic retry or
changed image may be introduced to finish. Installation must retain service-start
and automatic-cluster blocks. First-stage guest firewall, SQL TLS identity, disabled
principals and original host identity remain separate acceptance work.
