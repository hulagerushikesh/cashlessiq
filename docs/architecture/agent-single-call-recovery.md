# Retained single-call history comparison — 29 November 2026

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
The operator must admit protected ancestors, stop/exclude every journal writer,
establish directory provenance and externally bound potentially blocked OS calls.
Metadata checks do not replace those requirements or defend against hostile root,
the kernel, a lying filesystem or later changes after capture.

`capture_single_call_history` duplicates the admitted journal directory handle.
Its sole entry must be `single-call.sqlite3`: sidecars, including empty rollback,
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
not live host/SQL enforcement of quarantine or a backup restorer.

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

Still required: protected host/path admission and exclusion of actual writers,
durable off-host retention, trusted latest-history selection and restoration,
host/SQL quarantine enforcement and
separately reviewed operator recovery. The [launch coordinator](agent-single-call-supervision.md)
still needs a complete trusted host adapter, current consent/lease/private plans,
immutable runtime and OS provenance, external bounds and complete ingress/Unix
visibility. Neither recovery assessment nor a ready journal grants those checks.
