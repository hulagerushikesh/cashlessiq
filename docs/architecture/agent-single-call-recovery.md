# Retained single-call history comparison — 29 November 2026

## Prepared authenticated history connections — 30 November 2026

`AuthenticatedHistoryEngine` supplies the previously missing prepared connection
creator. Linux/libpq >=17, an independently reviewed endpoint/CA/store/channel and
database/login OIDs are required. Every transaction uses a new verified TLS/SCRAM
channel-bound connection and commits an exact challenge-bound enrollment probe
before application SQL. The optional `connection.sql` extension checks effective
restricted login attributes/memberships, enabled installation/principal, actual
database identity and synchronous local commits. The client and server login
rules enforce TLS; the SQL probe alone is not a transport policy. It creates no identities or
grants and is not a product migration. CA bytes are sealed in an original memfd;
passwords are absent from URLs. Failure permanently denies that engine owner.

Connection identity is not latestness: an independently restored database can
return the same identities and an old enabled enrollment. Protected credential
delivery, external generation custody, current platform authority, off-host
provisioning and whole-attempt supervision are still required. No service or route
selects the connector. Real TLS/revocation/host-command acceptance uses synthetic
credentials and certificates only on the opted-in disposable PostgreSQL 17 job.

## Independent original-host claims — 30 November 2026

The optional inactive `authority.sql` extension now prepares separate disabled
manual consent and an immutable original host claim. A repeated claim commits
terminal recovery fencing, even with the same capability or a restored local
ready copy. `ClaimedSingleCallAuthority` uses an original memory-only capability,
fresh challenges, fresh committed checks, original PID and terminal local denial.
It detects late replies after return; it cannot preempt blocking calls.

`IndependentSingleCallSession` commits that claim before the original runtime,
lease and private input chain, and retires it only after local cleanup. A lost
claim ACK touches no runtime and is not retried. A lost retirement ACK cannot
report completed success. Recovery/revocation at the real host's allocation gate
prevents START and still attempts original cleanup. The ordinary product remains
agent-disabled and selects neither class.

This detects second host claims against retained independent state. It does not
detect rollback of that store or a resumed live-memory snapshot. Independent
generation custody, protected current platform policy/OS provenance, live
connection enrollment and whole-attempt external bounds remain required. In
particular, current sibling role cgroups are outside a coordinator service's own
kill boundary. The [provisioning/acceptance plan](../../deploy/agent-history/PROVISIONING.md)
records that unresolved integration explicitly; no paid resource is provisioned.

## Prepared host and SQL enforcement — 30 November 2026

The assembled `OwnedSingleCallSession` samples independently current host
authority before runtime access and through the runtime/lease/input checks at
each role's START gate. Observed recovery permanently fences that session;
restored ready history and a matching read-only runtime do not override it. Its
whole original ownership chain is closed after one run. This enforces an upstream
recovery classification locally; no independent latest-history/restore detector
or off-host retention service has been provisioned. The prepared separate-database
backend below supplies monotonic history and a terminal independent fence; it is
not a restore detector or current-consent authority.

The inactive `single-call.sql` review package adds a separate, disabled-by-default
`recovery_principal` and `quarantine(text)` command. Only a separately admitted
operator login may receive that command. It checks the current database OID/name,
exact original full pin/database/epoch/operation, recovery login OID/name, absence
of elevated privileges or role memberships, and separation from custody,
clinical and API reader identities. Ordinary role runners receive no new grant.
No migration, login, credential or live operator is provisioned by this change.

Quarantine locks installation then authorization, commits installation disabled
and terminally quarantined, and disables authorization without changing its phase,
timestamps, saved comparison or accounting/history. The installation latch cannot
be cleared, enabled, deleted or rewritten through ordinary table updates after
commit. Checkpoint/publication/advisory reads all refuse it. Re-enabling just the
authorization cannot bypass the latch. A separately authenticated later denial
may be idempotent; no command enables a quarantined installation or refunds units.

`ciq_api.agent_single_call_quarantine.quarantine_single_call` uses a fixed SQL
selector and a trusted dedicated engine, validates the exact disabled ACK and
waits for the transaction context to commit. No automatic retry or alternate
engine is used. Invalid ACK/failed or ambiguous commit produces a fixed error;
it does not prove rollback. Cancellation remains cancellation. Connection identity,
engine/credential provenance and external connect/lock/statement bounds remain
the trusted operator's responsibility.

`assess_quarantined_single_call` commits that denial **before** reading independent
retained evidence or current history. Missing/invalid baseline, capture failure,
held/quarantined assessments and cancellation cannot undo the already committed
latch. A lost commit ACK prevents assessment and keeps host admission denied.
Both assessment outcomes continue to hold the full allowance and forbid dispatch.

This is an explicit prepared recovery procedure, not an automatic restore hook.
Before using it, the operator must deny host admission, retire original roles and
exclude writers/ingress. Work already admitted under an earlier transaction may
finish before the latch obtains its outer lock; quarantine cannot retract an
issued provider call. A privileged administrator can bypass triggers, and an old
database restore can erase the local latch. Independent latest-history custody,
classification of every restored host, enforcement before ingress and supervised
operator execution remain required. Local SQL state is never rollback proof.

`ciq_api.agent_single_call_recovery` compares a private SQLite image against
separately retained evidence for the exact full reviewed call pin. It has no
entry point, path selector, filesystem writer, provisioner, transport or runner.
No service, application route or trusted host adapter selects it. This prepares
recovery assessment; it does not activate the agent or establish off-host custody.

## Private capture and independent selection

`retain_single_call_history(image, pin)` accepts at most 256 KiB of private SQLite
bytes and fully revalidates the supplied pin. A trusted operator must first stop
all writers, hold exclusive custody and capture a stable existing DELETE-mode
journal without pending WAL/rollback sidecars. This API receives bytes; it cannot
check source path ownership, a race during capture, missing sidecars or whether
the capture is current. Never take an arbitrary live-file read as a valid capture.

The decoder uses isolated in-memory SQLite connections, memory-only temporary
storage and query-only access to the copied database. It requires the exact
original table/trigger schema, a successful integrity check, one matching full
pin, canonical accounting values and an issue time inside the original window.
Unknown schema, corrupt bytes, WAL-format images and unsafe pins are rejected
with one fixed error. Caller cancellation remains cancellation.

The returned canonical record is at most 4 KiB. It retains the full pin's digest,
phase, original issue time, response digest, hashed opaque provider identifier
and unverified reported usage. It contains neither raw responses nor credentials,
clinical input, hostname or raw operation/provider identifiers. Treat even these
digests and associations as private. Do not add real records to Git, CI artifacts,
public review bundles or ordinary product backups.

The operator must retain this record under independent protected custody and
select its SHA-256 from that custody. The digest must not come from the restored
product database, an adjacent self-reported manifest or the incoming record.
Creating bytes or hashing them here proves neither external durability nor that
the selected record is the latest. The protected file helpers below can retain
one record in a separately admitted directory. No automatic upload, off-host
retention service or latest-record registry is implemented. An old checkpoint
cannot prove that a later submission never ran.

## Protected capture and retained files

`ciq_api.agent_single_call_history_files` supplies inactive file operations for an
exclusive trusted operator. It takes existing directory descriptors, expected
owner UIDs and the separately selected full pin. It discovers no paths, creates
no directories, obtains no lease and is selected by no route, service or runner.
The operator must admit protected ancestors, exclude nonparticipating journal
writers, establish directory provenance and externally bound potentially blocked OS calls.
Metadata checks do not replace those requirements or defend against hostile root,
the kernel, a lying filesystem or later changes after capture.

`capture_single_call_history` duplicates the admitted journal directory handle.
Its exact entries must be `single-call.sqlite3` and the protected empty
`single-call.lock` described below: SQLite sidecars, including empty rollback,
WAL and SHM files, are refused. The directory must belong to the expected UID
with mode 0700. The file must be a same-device, single-link regular file, owned
by that UID with mode 0600, between 100 bytes and 256 KiB. Descriptor-relative
no-follow/nonblocking open prevents a raced symlink or FIFO from becoming a
blocking read. Original inode/device/mode/owner/link/size/nanosecond modification
and change times are rechecked against both the open handle and named entry;
directory metadata and its exact namespace are rechecked too. Reads are bounded
to five calls. Source atime may change; no bytes, modes or original names are
written. All owned handles close on errors and cancellation; the caller's handle
remains open. The copied image is validated by the original in-memory decoder
and returned with its private record; neither field appears in the object's repr.

### Cooperation with actual journal writers

Fresh `SingleCallJournal.provision` creates both files exclusively, syncs the empty
lock file and retains any partial creation on failure. Every journal transaction
(status, issue and observation) and protected capture opens the existing lock
through its original directory descriptor, verifies a same-device, single-link,
empty regular file with the expected UID and mode 0600, and attempts one exclusive
`flock(LOCK_EX | LOCK_NB)`. Contention fails immediately, before opening SQLite or
reading journal bytes; there is no polling, fallback, retry or automatic repair.
The lock is a distinct inode: on macOS, flock on the database itself conflicts
with SQLite's own transaction locking. The separate file works without disabling
SQLite's existing FULL synchronization, DELETE journal or transaction guards.

Transactions retain their original lock description until SQLite has closed,
including rollback/DELETE sidecar cleanup on exceptions and cancellation.
Capture retains it through the bounded read and final namespace/identity checks.
Both paths recheck the original lock's inode, owner, mode, links, size and change
times against the named entry. Original journal and directory identities are
also checked around SQLite use. Closing the lock descriptor releases ownership;
there is no explicit unlock of a descriptor that may have been reused. Separate
competing owners must open separate descriptions; never share/duplicate/inherit
a locked description as proof of independent ownership.

This changes the prepared journal layout. A journal without its original lock
file is refused. No access path adds a lock to existing or restored history, and
provisioning never adopts an existing directory. There is no upgrade command;
any future migration needs a separately reviewed, quiescent operator procedure
that retains original history and cannot recreate ready authority.

A killed process releases its kernel lock. This does not resolve uncertain
history: committed issue remains fully held, and a surviving rollback sidecar
causes refusal before SQLite can replay or clean it. Preserve those originals
for independent recovery review. A ready-looking copy still cannot establish
absence of an unseen later issue. Immutable separately retained record reads do
not acquire or invent a journal lock.

This is cooperation among the current journal/capture implementations, not a
host-wide lease or protection from another SQLite client, an old uncooperative
binary, pathname replacement, hostile root/kernel or a lying/network filesystem.
The trusted operator must exclude those writers, preserve protected ancestors
and validate effective lock semantics on the admitted filesystem. The lock is
local, not independently retained execution history, approval or dispatch authority.

`store_single_call_history` first revalidates the canonical record against the
explicit pin, then duplicates a fresh, empty, separately admitted 0700 directory.
Its owner must equal the writer's effective UID. It creates only the fixed name
`single-call-history.json`, exclusively and without following links, with mode
0600. It requires a complete bounded write, file fsync, exact readback, directory
fsync and final original-file/namespace/protection checks before returning the
content digest. Directory link counts may include regular entries on APFS;
device, inode, owner and permissions must remain unchanged while the expected
new entry changes size/timestamps. No existing entry is overwritten, adopted or
repaired. Short writes, sync failures, changed files and cancellation leave all
created evidence in place and produce no success. A repeated call refuses that
nonempty directory. An operator must retain and review uncertain evidence.

The returned digest is a content checksum, **not** independent custody or an
acknowledgment that a remote store has committed the latest state. File/directory
fsync relies on the selected filesystem's durability guarantees; these helpers
implement neither replication nor protection against power/storage failure.
Keeping this directory on the same host or in an ordinary product backup does
not establish off-host retention. Real records remain private and must never be
added to review archives, public CI artifacts or Git.

`read_single_call_history` requires an independently retained digest and exact
pin, reads the fixed record using the same protected capture checks (4 KiB max),
and validates its canonical association before returning bytes. A digest found
beside the record or inside the restored product database is not independent.
There is no automatic choice of the latest directory or digest.

`assess_single_call_files` joins those operations: validate/read the independent
retained record **before accessing current history**, then capture and compare
the original journal. Invalid baseline custody produces a fixed error and no
assessment. Missing, unsafe, corrupt or changing current history produces a
quarantined assessment without repair. Cancellation propagates. Every successful
assessment, including matching issued/observed history, keeps activation disabled,
dispatch false and the entire allowance held. This is a read-only decision helper,
not itself live host/SQL enforcement or a backup restorer. The separate prepared
operator above commits SQL quarantine before invoking this comparison.

## Recovery decisions

`assess_single_call_history(image, pin=..., retained=..., retained_sha256=...)`
verifies the independently selected record before decoding the current image.
Malformed evidence, a different pin or a missing/wrong digest gives a fixed error.
The record cannot select a different pin, path, command or accounting allowance.

| Retained evidence and current image | Assessment |
| --- | --- |
| Issued row and same original issued row | Held |
| Issued row progressing to one observed row with its original issue time | Held |
| Observed row matching its complete original association | Held |
| Missing, corrupt, changed or older current history | Quarantined |
| Any ready baseline, even when the current image matches | Quarantined |

Every assessment holds **the entire original allowance**, sets activation to
disabled and dispatch permission to false. Zero reported tokens, a successful
response or an observed phase cannot release it. Held means only that the copied
history is compatible with the selected issued evidence. It does not authenticate
the provider identifier, reconcile financial usage or prove SQL publication.

No result permits reissue, retry, refund, reconstruction of ready history or
automatic provisioning/repair. Retain contradictory or incomplete originals for
operator review. This helper never changes those originals. A fresh object or
product backup restore cannot turn its result into a launch permit.

## Acceptance and remaining integration

Offline tests use real SQLite journals, actual abrupt child-process exits and
older valid database copies. They cover issue/observe rollback, missing/corrupt
history, changed pin/time/response/provider/usage, schema injection, independent
digest selection, zero-token accounting and cancellation. They assert that only
in-memory databases open and source bytes/metadata remain unchanged. Dummy pins
and responses are used; there is no provider, Snowflake, Docker or GCP I/O.

The protected file tests add actual no-follow handles, stat/open replacement
races, hardlinks, FIFOs, private permissions, source rewrites with restored mtime,
sidecars and bounded short reads. Separate-store tests cover exclusive-creation
races, short writes, file/directory fsync failures, wrong readback, replacement,
independent-digest refusal and real child exits immediately after write, file
fsync and directory fsync. These are process-crash tests on temporary fixture
storage, not power-loss or off-host durability acceptance. The joined path tests
all nine ready/issued/observed baseline/current combinations, older real SQLite
copies and refusal of invalid baseline evidence before current-source access.

Separate-process lock tests exercise capture versus each real journal command,
transactions paused before update, during update and after commit, SIGKILL with a
hot rollback sidecar, lock replacement/links/FIFOs/content/permissions, failures
and cancellation, and loss of the post-commit close acknowledgment. Cooperating
contenders reach neither SQLite nor source reads, interrupted cleanup releases
owned handles, and committed uncertainty never becomes permission to issue again.

Still required: protected host/path admission and exclusion of nonparticipating writers,
durable off-host retention, trusted latest-history selection and restoration,
production wiring of the prepared host/SQL quarantine before ingress and
separately reviewed operator recovery. The [launch coordinator](agent-single-call-supervision.md)
still needs a complete trusted host adapter, current consent/lease/private plans,
immutable runtime and OS provenance, external bounds and complete ingress/Unix
visibility. Neither recovery assessment nor a ready journal grants those checks.

## Prepared independent database retention — 30 November 2026

The inactive [history database package](../../deploy/agent-history/README.md)
implements restricted append, fence and latest commands in a separately enrolled
database. It has no product foreign keys, migrations or automatic provisioning.
The trusted Python adapter validates canonical records and exact committed ACKs.
At most ready -> issued -> observed records can be appended under a predecessor
compare-and-swap; original issue time is preserved. A recovery fence is terminal
and prevents later writes. Latest reads require that fence and select the
protected database head, rather than accepting a caller-selected older digest.

`assess_independently_quarantined_single_call` commits the independent fence,
then commits product SQL quarantine, then reads the independent latest record,
then captures and compares current local history. Missing/uncertain prior stages
stop dependent work. A missing baseline still leaves both already committed
fences intact. Both recovery outcomes hold the entire allowance with no dispatch.
The operator must exclude roles/writers/ingress before calling this composition.

Acceptance uses actual separate restricted logins and two PostgreSQL databases
on one disposable CI service, including concurrent predecessor contention and
restoring an actual older product database copy. This tests independent restore
scope, not separate physical storage, production IAM or off-device durability.
No production history store, engine/credentials, off-host replication, rollback
detector or ingress hook has been provisioned. A privileged restore of the
history database itself can erase its local fence; independent retention and
latestness of that service still require separate operational enforcement.
This package never classifies a host as fresh or supplies current owner consent.
