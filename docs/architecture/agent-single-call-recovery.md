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
the selected record is the latest. No automatic copy, upload or retention service
is implemented. An old checkpoint cannot prove that a later submission never ran.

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

Still required: protected stable capture and durable off-host retention, trusted
latest-history selection and restoration, host/SQL quarantine enforcement and
separately reviewed operator recovery. The [launch coordinator](agent-single-call-supervision.md)
still needs a complete trusted host adapter, current consent/lease/private plans,
immutable runtime and OS provenance, external bounds and complete ingress/Unix
visibility. Neither recovery assessment nor a ready journal grants those checks.
