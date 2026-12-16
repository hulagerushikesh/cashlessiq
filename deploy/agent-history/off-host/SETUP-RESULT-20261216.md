# Dedicated history host: first setup result

The owner approved the first one-hour history-only setup on 16 December 2026 at
the [proposed costs](GCP-SETUP.md), with immediate stop after verification. This
record accepts the installed, disabled history service and provisioning below.
It does **not** accept the joined runtime or authorize another paid start.

Follow-up preparation found that the installed schema `ciq_history` differs from
the accepted connector's fixed `ciq_agent_history` namespace. The database name
may remain `ciq_history`, but this schema must be corrected before authentication
acceptance. An inactive-only transactional correction from the original templates passed
[disconnected PostgreSQL tests](https://github.com/hulagerushikesh/cashlessiq/actions/runs/49798440087);
it has **not** been applied to GCP. See the [acceptance plan](ACCEPTANCE-PLAN.md). Renaming the schema alone
would leave stale names inside function bodies. Preserve the original identities
and require the installation/principals to remain disabled and all operation
tables empty; any mismatch must refuse the correction. The earlier package/schema
smoke test did not establish compatibility with the fixed installed connector.

## Installed and checked

- One `e2-micro`, 1 GiB shared-CPU VM, 10 GiB retained standard disk, using the
  exact Debian 12 amd64 image `debian-12-bookworm-v20261215`. The actual disk's
  source image ID matches the independently read public image identity.
- Private IPv4 only, no external IP, attached service account or OAuth scopes;
  Shielded secure boot/vTPM/integrity, OS Login, blocked project SSH keys and
  disabled serial access. The GCE API confirmed a 3,600-second STOP policy and no
  automatic restart. No app VM start, build, NAT, load balancer, paid DNS or API
  enablement occurred.
- Effective firewall rules allow only IAP SSH, deny other IPv4 ingress and
  initiated IPv4 egress. The exact coordinator `/32` SQL allow rule remains
  **disabled**. An attempted public TCP connection timed out. Platform
  metadata/DNS/time exceptions remain; this is not full host attestation.
- IAP SSH/SCP worked. The actual guest supplied Python 3, `gpgv`, the Debian
  archive keyring, OpenSSL and APT. The current Google guest-agent manager,
  compatibility manager and OSConfig agent were running; the older standalone
  `google-guest-agent.service` name was inactive. Clock synchronization was active
  and swap empty. Neither local Docker nor Snowflake was used.
- The original [offline archive and manifest hashes](OFFLINE-POSTGRES.md), every
  package/index signature, file inventory and freshness passed **on this guest**.
  Its real offline solver proposed 16 new packages, zero upgrades, zero removals
  and no guest-agent/OS Login changes. Exactly that plan installed with cached
  packages, `--no-download`, remote sources excluded and a clean dpkg audit.
- PostgreSQL server/client `17.12-1.pgdg12+1` installed. Package start policy denied
  daemon startup; packaged services are masked and no default cluster exists.
  Package-update timers were disabled to avoid unattended work/races on a host
  without repository egress. Future updates require a reviewed offline bundle.
- A fresh manual cluster loaded `history`, `connection`, `credential-lease`,
  `authority`, then `witness` templates. The chosen database/schema is
  `ciq_history`. Original system/database/login identities and the new store UUID
  are retained privately outside both VM restore scopes.
- Installation and all three enrolled principals remain disabled. The principals
  are NOLOGIN/NOINHERIT, have no passwords, expired validity, elevated attributes
  or memberships. Their exact 16 total function grants match the reviewed three
  channels. PUBLIC database/schema/function access and runtime table access are
  absent. There are **no attempts, consent, claims or checkpoints**.
- The server loaded a separately signed certificate with `ssl=on`, SCRAM password
  encryption, fsync and synchronous commits. TCP listening remains entirely
  disabled; HBA has no remote allow rule and parses without errors. The private
  server key stays only on the history VM. The CA private key stays in the
  owner's restricted off-host custody directory, outside the product checkout;
  it was never delivered to either VM, Git or CI. The test server certificate
  expires **15 January 2027, 12:03:27 UTC**.
- The [manual SQL unit](ciq-history-postgres.service) is static, never enabled at
  boot, with no restart, 30-minute maximum runtime, control-group termination,
  zero core limit and 256 MiB memory bound. It passed `systemd-analyze verify` on
  the actual guest. During the small schema probe its cgroup used about 30 MiB;
  the host had about 547 MiB available and 6.3 GiB free disk. These are smoke-test
  observations, not workload/latency acceptance. The service was explicitly
  stopped; no postgres process, PID file or TCP listener remained.

## Witness and IAM provisioning

A new empty regional Standard bucket has uniform bucket access, public access
prevention, explicit seven-day soft delete, versioning/hierarchical namespace off
and no lifecycle deletion. A separate service account has no user-managed key and
is attached to neither VM. Its custom role contains only object get/create/delete,
bound with an exact `resource.name` equality condition to the selected object.
The owner has getAccessToken-only delegation **on that service account**, not a
project-wide token-creator binding. No witness object or ready checkpoint exists.
No delegated token was minted during this setup.

Default project Editor/Viewer convenience bucket grants were replaced by explicit
owner bucket administration and the exact-object witness binding. The existing
legacy Cloud Build builder's inherited object permissions would otherwise bypass
that restriction, so that one project binding now conditionally excludes this new
witness bucket. Other role/member bindings were preserved. Future build acceptance
must recheck that condition; no build was run to test it here.

Google-managed service agents still have inherited platform permissions, including
storage or token-minting powers. The same project owner and trusted Google control
plane remain shared administrative authorities. This is separation from product
restores and ordinary runtime identities, not protection against those authorities
rewriting both stores. Restricted-identity live API access/denial remains untested;
IAM readback alone does not prove it, and IAM revocation is not an immediate fence.

## Shutdown, receipts and remaining work

GCE confirmed both the history VM and existing app VM **TERMINATED**. The history
VM ran once, from **2026-12-16T11:58:32.144000+00:00** to
**2026-12-16T12:08:02.528000+00:00** (API start/stop
timestamps; **570.4 seconds**, about 9.5 minutes). The stop was
requested immediately after collecting the final guest receipts. The one-hour
approval is closed; there is no automatic start or approval for another session.
At the proposed list rate, this interval models about **$0.0013**
compute before rounding, transfer/operations/tax; actual billing can differ.

Private original cloud, IAM, package-plan, catalog, unit and shutdown receipts are
under ignored `output/agent-history-setup/20261216/`. They include the actual
bucket/object names, identities and custody paths; keep them out of public Git,
product images and ordinary product backups. No password, private key, owner media
or application data was copied into the public verification bundle.

The new 10 GiB disk remains billable at the estimated **$0.40/month** while
retained. The empty witness bucket has no stored object bytes; the earlier
**$0.42/month** planning figure models up to 1 GiB witness storage. Existing app
storage remains additional. VM usage, operations, transfer, logs and taxes must be
checked against billing; this setup receipt is not an invoice or hard cap.

Next, prepare a separately approved bounded combined test: recheck originals and
certificate validity; install the accepted execution runtime and original two
units; enroll protected profiles; prove actual TLS/SCRAM identities and expiring
credentials; prove exact-object/alternate-object/other-bucket API scope and
delegated issuance; then accept the full native journey, rollback/lost-ACK and
host-loss/STOP scenarios with fictional inputs. Bootstrap any initial checkpoint
only under exclusive custody before activation, never by resetting an existing
pending/denied operation. Remote SQL stays closed until those network/profile
gates are met. The unchanged two-second issuer bound must pass on the actual
network. No Snowflake/provider call or agent activation is authorized.

IAM background: [GCS project permissions are inherited by buckets](https://docs.cloud.google.com/storage/docs/access-control/iam).
