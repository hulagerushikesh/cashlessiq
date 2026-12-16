# Offline PostgreSQL 17 preparation

This is public-package preparation for the [dedicated host proposal](GCP-SETUP.md),
not permission to provision or install on an owner's host. The agent stays inactive.

After the owner separately approved the first one-hour setup, the original archive
and all signatures/freshness were reverified on the pinned GCE host. Its offline
solver added 16 packages with no upgrades/removals, and the installed server/schema
checks passed. See the [target setup result](SETUP-RESULT-20261216.md). The disposable
record below remains packaging evidence; it does not itself establish live TLS/IAM
or installed execution-host acceptance.

The manual `Offline PostgreSQL 17 bundle` GitHub workflow uses a standard public
runner. Docker runs only on that disposable runner. It never accesses GCP,
Snowflake, application data, owner media or repository secrets. Workflow permissions
are read-only; checkout does not persist its credential. Only the public package
bundle, signed metadata, checksums and acceptance log are retained, for seven days.

## Verified record: 16 December 2026

[Run 49788111034, attempt 1](https://github.com/hulagerushikesh/cashlessiq/actions/runs/49788111034)
passed all preparation, independent signature/tampering, disconnected installation
and manual server/schema/shutdown checks in 1 minute 9 seconds. Source revision:
`52990c20eefe2a844f2f94db45fd56b7628aa317`. Nine local package guard/parsing checks,
Python lint and shell/workflow syntax checks also passed. No product runtime or SQL
template changed; the separate accepted agent runtime remains at `e4974c3`.

| Recorded item | Accepted value |
| --- | --- |
| Packages | 139; 117,244,812 total `.deb` bytes |
| PG server/client | Both `17.12-1.pgdg12+1` |
| Shared client library | `libpq5` `19.0-2.pgdg12+1`, selected by the official repository's dependency solver; this does not install a PG19 server |
| PostgreSQL common utilities | `297.pgdg12+1` |
| CI base | `debian@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e`, explicitly amd64 |
| Archive | `agent-postgres-offline.tar.gz`, 131,529,181 bytes |
| Archive SHA-256 | `fed834b3f38a4a6b6e8f4917d8810e9eb39c18830033a3770bf86307aaef85da` |
| Manifest SHA-256 | `1a433a1a4df45e8897634a7328dc4edcfb83d1b2aa6bcf9425d4ddebafdbb4f2` |
| GitHub artifact ID / ZIP digest | `16995620793` / `c038b1fab4a212fd3216db7701ba2f85ea055ae02d607d6c264a31ccf3d86dc8` |
| Bundle preparation time | `2026-12-16T11:40:55.627813+00:00` |
| Earliest recorded signed expiry | Security index: **23 December 2026, 11:33:07 UTC**; recheck the seven-day bundle age and all repository validity before use |

The public archive and original receipt were downloaded to ignored
`output/agent-postgres/49788111034/`. After download, the archive hash, manifest
hash, every file's size/SHA-256, exact inventory and safe regular-file/directory
members were checked without extraction or installation. The manifest hash matches
the original successful CI log, not merely a checksum supplied beside the download.
Local record: `local-verification.json`. Retain those originals outside Git.

The real PG17 process had no TCP listener, SCRAM password encryption, no automatic
cluster, masked packaged services and a clean dpkg audit. The five SQL templates
loaded in order with a NOLOGIN dummy owner, zero installation rows and zero
attempts. The manually created server was explicitly stopped and its container
discarded. These facts accept **offline packaging only**. The GCE image, actual
host memory/latency, OS Login, guest containment, protected TLS identity, real
restricted logins/expiry, IAM minting, installed two-unit journey and recovery
remain unaccepted. No GCP resource, IAM binding, real credential, consent or provider
call was created for this proof. Provisioning still requires owner approval.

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
