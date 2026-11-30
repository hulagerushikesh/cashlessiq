# Independent retained-history database — inactive review package

`history.sql` is a review template, not a product migration, installer, backup,
service or activation path. Its `owner` and `history` placeholders are identifiers;
the prepared Python adapter selects the fixed schema `ciq_agent_history`.
No login, credential, grants, enabled installation/principal/attempt, network
endpoint or cloud resource is provisioned. The agent remains inactive.

This database must be administered, authenticated, retained and restored
**separately from the product database and execution host**. A second schema in
the product database, a local directory, or a copy in the same backup is not
independent custody. No production database or service has been provisioned.
The disposable acceptance fixture uses two databases on one PostgreSQL service;
it proves that a product-only restore does not rewind the other database, not
physical independence, disaster durability or production access controls.

The optional inactive `authority.sql` extension and `ClaimedSingleCallAuthority`
add disabled manual consent and a single original-process host claim. Repeating
a claim terminally fences the independent attempt, including after a product/host
disk restore. Fresh checks bind new challenges and the original memory-only
capability. `IndependentSingleCallSession` owns the claim before runtime access
and retires it after the local chain. Protected platform authority, live connection
enrollment, independent-store restore control and external supervision remain
prerequisites. See [provisioning and acceptance](PROVISIONING.md).

The optional inactive `connection.sql` extension supplies a restricted enrolled
identity probe. `AuthenticatedHistoryEngine` prepares a Linux/libpq >=17 connector
with one pinned address, verified DNS name/CA, SCRAM channel binding, fresh
NullPool connections and exact committed store/channel/database/login checks.
It seals the reviewed CA bytes in an original memfd and keeps credentials out of
URLs. Failure permanently denies that engine owner; there is no fallback or retry.
This closes a prepared connection-creation gap, not deployment or credential
delivery. Install with the same owner after `history.sql`; each admitted channel
needs EXECUTE on `connection(uuid,text,text)` and no new table privileges.
Require TLS at server login too: reviewed `hostssl ... scram-sha-256` rules plus
explicit `hostnossl ... reject` rules before generic host rules. The SQL probe
does not inspect connection statistics or replace server ingress policy.

## Protected enrollment and command separation

A separately reviewed operator enrolls the exact full v2 pin and a separately
selected store UUID. Enrollment is manual and disabled by default. A pin/hash
or an enabled store row is neither current owner consent nor launch authority.
The schema has no product foreign keys or cross-database links.

The NOLOGIN owner owns all tables/functions. Trusted provisioning must revoke
PUBLIC database CONNECT/TEMP and schema CREATE on the new dedicated database,
review effective/default ACLs, and admit separate LOGIN NOINHERIT writer and
recovery principals. Each command checks session login OID **and** name, no
memberships in either direction, no elevated attributes, enabled scope and the
current database OID/name/store UUID. No API, clinical, custody, provider or
ordinary worker login should receive these credentials or command grants.

Only the writer may receive `append(text,uuid,text,text)`. Only the separate
recovery principal may receive `fence(text,uuid)` and `latest(text,uuid)`. Neither
gets table access, owner membership, `_context` execution, DDL, TEMP or another
channel's command. The history adapter uses fixed SQL and trusted supplied engines;
the separate prepared connector authenticates them. Production must enroll the
server/endpoint/store and restricted login on **every physical connection**, with
external connect/statement/lock/process deadlines and no owner-engine fallback.

## Retention and recovery order

There are at most three immutable records per enrolled attempt: ready, issued,
observed. The trusted writer validates the canonical private record against the
full reviewed pin before SQL. SQL serializes on the attempt row, checks the
expected predecessor digest, enforces phase progression, preserves the original
issue time and computes the stored digest itself. Concurrent writers with the
same predecessor cannot both advance it. Replays/skips/stale predecessors fail;
there is no overwrite, append retry, repair or reset command. The returned ACK
is accepted only after COMMIT. An uncertain ACK may leave a committed record;
retain the full allowance and investigate without resubmitting.

Recovery must first deny host/reader ingress, retire original roles and exclude
writers. `assess_independently_quarantined_single_call` then performs:

1. Commit the independent store's terminal fence, even with no baseline.
2. Commit the product SQL installation's terminal quarantine.
3. Read the independent store's own latest head in a fresh transaction.
4. Capture protected local history and compare it to that head.

A failed/ambiguous stage stops dependent work. Missing history cannot undo either
already committed denial. A fenced attempt cannot advance, clear its fence,
change scope or be deleted through ordinary table commands. Reading latest is
refused until that fence exists, so an admitted writer cannot advance the chosen
head afterward. No caller-selected sequence or digest can select an older record.
Read committed transactions and synchronous local commits/fsync are required;
these settings are not replication acknowledgments or off-host durability proof.

All results keep activation disabled, dispatch forbidden and the original full
allowance held. Ready evidence, a restored product ready row, a fresh process or
an old local lease never grants launch permission. This store is deliberately
**not** a current-consent issuer or a fresh-host authority.

## Limits and next integration

The SQL latch can be bypassed by the database owner/superuser or erased by
restoring the independent database itself. Its OID/name/store UUID checks do not
prove that independent history is latest after such a restore. Separate custody,
rollback detection, protected enrollment, durable off-host replication/retention,
operator authentication and a recovery hook before host/reader ingress remain
required. The new coordinator is not selected by a service, boot hook or route.
No successful comparison permits retry, refund, repair or an automatic restart.

Real records contain private associations even though responses/provider IDs are
hashed. Never place them in Git, public CI artifacts, review archives, ordinary
product backups or logs. Acceptance uses only dummy pins, responses and logins.
