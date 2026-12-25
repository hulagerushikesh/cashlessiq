# Protected off-host setup and remaining acceptance

The agent remains disabled. The separately approved 17 December combined
authentication test passed on the two existing GCP VMs. The pinned inactive
runtime, three live TLS/SCRAM lease commits, real restricted Google IAM
issuance, original two-second sealed credential handoff, exact-object GCS
scope and retirement checks passed. Both VMs are stopped, temporary SQL and
IAM access is removed, and the retained diagnostic object is permanently
denied. The subsequent paired installed publication, lost issue/observation
acknowledgements and logical product/journal rollback rehearsals also passed in
disposable CI on the independently pinned
`composed-fix` successor release. See the [dated results and acceptance plan](ACCEPTANCE-PLAN.md).
The remaining milestone is the actual off-host installed journey, independent
recovery and physical restore acceptance. Further paid testing requires a new approval.

The two-host synthetic deployment bundle has passed the integrated offline
rehearsal using the pinned original entries, cached PostgreSQL image, isolated
TCP relay and independent denial before logical restore. The next proposed
window uses the two existing stopped hosts for up to 30 minutes each, with
early STOP, temporary credentials and exact-object scope. Estimated additional
test usage is about US$0.03, plus existing storage and variable charges.
See the [rehearsal evidence and cost basis](ACCEPTANCE-PLAN.md).

The first installed-journey GCP attempt passed actual host installation and
the independent history audit, then retired early when the fixture exited
before readiness. Both hosts are stopped. The corrected cache-selection and
systemd preflight passed offline and are staged for a separately approved
retry. Live publication and recovery acceptance are pending.

The corrected live attempt subsequently reached synthetic readiness, but the
local controller was interrupted before independent enrollment. Both VMs are
stopped and the original IAM scope is restored. A detached controller and
guarded interrupted-evidence archive have passed offline and are prepared for
the next approved window.

The detached live test subsequently verified the previous journal archive,
fresh independent enrollment, live exact-object Google scope and short-lived
SQL admission. The original pair exited before reporting publication, and its
advanced outside head was permanently denied. Both VMs are stopped. The next
prepared step is read-only capture of the retained SQL history and execution
journal to locate the failure before further installed-runtime attempts.

That live capture passed. Both the local and independent records remained READY,
with one host claim and matching denied cursor 11; the original coordinator
exited before issue. Both hosts are stopped. The evidence directs engineering
toward the original bounded host's remote-check latency. A later live attempt
needs fresh independently enrolled authority and another explicit spend approval.

The owner selected a small dedicated GCP history host on 16 December 2026.
The [concrete setup and cost proposal](GCP-SETUP.md) selects a 1 GiB `e2-micro`,
10 GiB standard disk, private-only package delivery and a first one-hour setup
window. The [offline package verification](OFFLINE-POSTGRES.md) passed on
disposable Debian and was reverified on the actual pinned GCE image before
installation. The first setup, scoped authenticated connection test, and
offline paired publication/logical rollback rehearsal are complete. Live paired
coordinator/source and physical restore acceptance remain outstanding. See the
[history setup result](SETUP-RESULT-20261216.md)
for the original one-hour history-only session.

The acceptance plan records saved original runtime artifacts, the inactive
schema-name correction, authenticated SQL/IAM checks, full installed-journey
fixture gates and future session estimates.

## Proposed small testing layout

| Boundary | Prepared choice | Protection required before use |
| --- | --- | --- |
| Product/execution VM | Retain the existing small preview for future separately approved work. | Protected root launcher, accepted frozen runtime, original enclosing service, credential isolation and no live clones. Existing app metadata access must not expose witness/SQL credentials. |
| History SQL | Candidate: one separate `e2-micro`, PostgreSQL **17**, standard persistent disk, same region, private IPv4 only. Exact image/disk size and price remain a spend decision. | Separate administrator and restore scope, no public SQL/IP, no project Editor, no witness bucket permissions, no scheduled start/autoheal. Measure actual headroom before accepting this candidate; do not silently resize. |
| Latestness witness | A NEW private regional Standard Cloud Storage bucket, outside both VM/database backup tools. Never reuse the build-source bucket. | Uniform bucket access, public access prevention, no broad inherited product/SQL/backup writer access, protected exact-object credential custody and independently enrolled current heads. |
| Independent STOP | GCE maximum runtime with STOP on each approved VM, plus operator cumulative daily accounting. | At most the approved window/four hours total per day; verify actual TERMINATED, not merely containers down. No automatic starts. The 38 s original systemd boundary remains the attempt deadline; a VM runtime timer is not a 38 s watchdog. |

This avoids an always-running managed database for the current owner-only synthetic
test workload. It is a proposal, not a measured capacity result or an approved
price. Disks, retained objects/soft-deleted versions, images/logs and backups can
bill when both VMs are stopped. Check current regional pricing, retained storage,
operation charges, private connectivity/image delivery and tax before asking for
approval of exact resources and one bounded acceptance window. No Cloud NAT,
load balancer, Kubernetes cluster or larger VM is part of this proposal.

## Prepared inputs

- `postgresql.conf.example`: PostgreSQL 17 limits/TLS/commit/logging review input.
  TCP is intentionally disabled. It references absent protected TLS files; do not
  install/start it as a ready service. The proposed SQL host has no Docker stack.
- `pg_hba.conf.example`: local peer administration, explicit plaintext rejection
  and remote default denial. Add only three exact LOGIN/database/coordinator /32
  TLS SCRAM rules after enrollment; validate effective `pg_hba_file_rules`.
- `witness-role.json.example`: only object get/create/delete. Replacement requires
  delete permission. This is not immutable storage and does not stop a privileged
  writer from replacing an old checkpoint. Protected independent IAM custody is
  part of the authority, not something supplied by a digest or generation number.
- `ciq-history-postgres.service`: the installed manual SQL service, static with
  no boot enablement, no restart, 30-minute runtime limit, zero core limit and
  256 MiB memory bound. Its configuration/certificate paths must already exist.
  This is independent history service supervision, not the execution coordinator's
  38-second attempt boundary. Do not start it outside an approved test window.

Do not bind this role project-wide or give it to the product app, history server,
database owner, backup service or a default VM service account. Select the actual
object-level condition/binding and validate permissions against the live API.
The sealed-descriptor consumer and inactive root composition are prepared in
[the protected entry contract](../../../docs/architecture/agent-protected-entry.md).
Owned authenticated broker launch/delivery/retirement and the receipt history
barrier are prepared. The [fixed inactive launcher and delegated backend](../../../docs/architecture/agent-installed-launcher.md)
now provide source for protected enrollment, sealed handoff, SQL expiry verification
and explicit IAM token minting. Actual installation, live identities, accepted host
custody and off-host acceptance remain pending. Issuance must not use a broadly reachable metadata identity, product-restored files,
environment variables, command arguments, static user-managed keys or CI secrets.
No OAuth acquisition helper is installed by these inputs.

## Ordered installation and acceptance after approval

1. Accept exact-source CI and the committed review archive. Agree protected
   administrator identities, CA custody, region, exact images/disks, current
   estimated ongoing storage/operations and the timed test allowance with owner.
2. Create isolated identities, the private SQL host and private witness bucket.
   Review effective/inherited IAM, firewall ingress and plaintext denial. The
   SQL identity receives no witness/cloud administration permissions. Keep
   product/host/advisory ingress and SQL installation/consent disabled.
3. Deliver an independently verified PostgreSQL 17 artifact/image without opening
   general SQL-host internet ingress or silently adding a billable NAT service.
   Disable package auto-start until the protected server configuration, certificate
   and manual bounded service are accepted. CA private key remains off-host.
4. Install `history.sql`, `connection.sql`, `credential-lease.sql`, `authority.sql`, then `witness.sql` in a
   fresh private database under exclusive administration. Record original database,
   login OIDs/names and store UUID outside both backup scopes. Enroll principals
   disabled, original commands and only checkpoint open/close grants. Inspect
   effective/default ACLs; raw application/owner connection fallback is forbidden.
5. Under exclusive custody enroll the reviewed synthetic pin/cursor and capture
   `_checkpoint_state` using the independent administrator. Create the matching
   first outside ready object exactly once with create-only generation precondition,
   private metadata and `cacheControl=no-store`. Runtime has no bootstrap path.
   Protect its profile and CA digest independently. Consent/enrollment changes must
   finish before this initial capture; any later edits require outside denial first.
6. Acquire the original systemd boundary BEFORE token/password acquisition, the
   GCS witness, authenticated SQL engines and composed session. Inject only
   `WitnessedHistoryEngine` for every writer/recovery/host command. Acquire credentials
   without exposing them to other processes. Preserve original owner ordering and
   close witness/SQL/boundary LAST. `ProtectedSingleCallSession` prepares this
   ownership order with lazy private material after the committed claim. Both
   fixed installed entries and the delegated SQL-expiry/IAM backend are now
   prepared; actual installation and their joined live enrollment are pending.
   Accept real credential isolation, the receipt barrier and the full native
   journey; component fixtures are insufficient.
7. With fictional input and no provider activation, accept actual current-object
   GET, generation AND metageneration CAS, conflict/lost ACK, missing object, OAuth
   expiry/revocation, certificate failure, exact-object scope and hostile old-copy
   rejection. IAM removal is eventually consistent: use the strongly consistent
   denied object for immediate protocol denial, not IAM propagation as a timer.
   Cloud Storage also accepts only about one write per second to one object name:
   finish enrollment more than one second before the attempt, and let the denial
   tool's own pause run. A refused write is final, never retried.
8. Restore actual execution disk and history database snapshots separately while
   preserving the outside head. Verify denied ingress before classification,
   cursor/content mismatch before host claim/private access and no second call.
   Inject outside revocation during pending SQL, abrupt coordinator/manager/host
   loss and the independent STOP path. Never restore/clone both authorities or a
   live process; never clear pending/denied state to make a test pass.
9. Retire every original process, preserve uncertain units/evidence, stop both
   approved VMs early and verify their actual cloud state. Record ongoing retained
   storage and completed acceptance. A failed scenario keeps the agent inactive.

Resource provisioning requires the original offline bundle's hash/freshness checks,
exact custody/IAM selection and spend approval. Activation additionally requires live installed-entry
acceptance. Prepared launcher/backend source is not a deployed service. See
[the full protocol](../../../docs/architecture/agent-history-witness.md)
and [deployment gates](../PROVISIONING.md).

Primary references: [GCS permissions](https://docs.cloud.google.com/storage/docs/json_api/v1/objects/insert),
[GCS consistency/IAM propagation](https://docs.cloud.google.com/storage/docs/consistency),
[GCE runtime STOP](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime),
[PostgreSQL 17 TLS](https://www.postgresql.org/docs/17/runtime-config-connection.html),
[HBA](https://www.postgresql.org/docs/17/auth-pg-hba-conf.html) and
[logging](https://www.postgresql.org/docs/17/runtime-config-logging.html).
