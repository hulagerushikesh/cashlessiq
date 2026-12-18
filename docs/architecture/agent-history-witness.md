# Prepared independent history rollback detection

Inactive: no route, bucket, credentials, launcher or production enrollment.

The history store's own claim, consent and fences do not survive rollback of that
store. `WitnessedHistoryEngine` adds one separately protected checkpoint per full
pin/store. Its outside state contains a sequence, random commit epoch and digest
of the installation, enrolled principals, attempt, records, consent, host claim
and SQL cursor. A no-op host check also changes the cursor. Merely retaining a
database UUID, timestamp, WAL position or content digest is not latestness.

## Transaction order

1. Read the current outside head. Missing, malformed, pending or denied means no
   database access, including the connector's identity transaction. The fixed
   protected composition may carry the exact generation and metageneration of
   its previous fully acknowledged ready replacement across its three serialized
   channels. In that case step 2 independently proves that version is still
   current. A conflict fences the owner without reading a replacement head or
   opening SQL. The first transaction always reads the current outside object.
2. Conditionally replace that exact object generation with `pending`, retaining
   its old SQL checkpoint and adding a fresh reservation nonce.
3. Open a fresh authenticated SQL transaction. `checkpoint_open` locks the exact
   attempt/configuration, compares its sequence/epoch, and returns the current
   state digest. It must match the old outside head before the command runs.
4. Execute exactly one existing writer/recovery/host command and validate its ACK.
   `checkpoint_close` advances the SQL cursor with a fresh random epoch, clears
   transient markers and returns the resulting state digest.
5. Finish SQL COMMIT, then conditionally replace the original pending generation
   with the resulting ready checkpoint. Only an exact successful acknowledgment
   of both stores permits the command's caller to receive its result.

Any failure or cancellation permanently fences this engine owner. No automatic
retry, pending reset, initialization, alternate generation read or repair exists.
The shared original cursor also fences every channel on uncertainty. It retains
only an acknowledged version for the next exact conditional reservation. Each
command still advances the remote and SQL commit cursor and requires both ACKs.
An external pending checkpoint after lost SQL COMMIT acknowledgment is deliberately
unavailable, whether the database committed or rolled back. Lost final outside ACK
may leave ready committed; the original caller still receives failure, never a
second host claim permit. Existing SQL duplicate-claim fencing remains in force.
Concurrency uses outside CAS: one wins; a loser does not reset the winner's head.

`witness.sql` is an optional private template installed after history/authority,
under exclusive maintenance. It replaces `_context` in place, retaining its OID,
so original commands require an opened, unused envelope in the same transaction.
The cursor is not automatically enrolled. Restricted roles receive their original
commands plus only the two checkpoint commands; no private functions/table access.
SQL cannot authenticate the outside CAS by itself: credentials, the trusted
envelope and production entry must exclude raw SQL bypass. This is not protection
against a compromised history owner, privileged runtime or hostile SQL code.

## Independent custody and administrative denial

The outside checkpoint, its identity/profile/CA, access-token acquisition and
recovery policy must remain outside product **and history** backup/restore scope.
An independent administrator exclusively enrolls the initial SQL cursor and
matching outside ready head before ingress; runtime code cannot bootstrap one.

Before any consent/principal/configuration edit, backup restore, restart after
uncertainty or other maintenance: deny ingress, retire original execution and
call `deny_history_witness` BEFORE changing SQL. Denial can replace either ready
or pending and prevents a concurrently finishing CAS from overwriting it. A CAS
conflict requires operator quarantine, not automatic retry. An already completed
check cannot retract an earlier START. Never turn a denied/pending pin back into
ready; preserve its allowance and evidence. Recovery is an explicit independent
quarantine/review process, not an execution or refund path.

Uncheckpointed changes are detected if they remain present at the next command.
A privileged SQL change and exact rollback between checks cannot be observed;
the required outside denial before administrative changes is therefore essential.
The fingerprint does not attest function bodies, ACL/catalog provenance, physical
server identity or OS. Protected administrators, authenticated connections, current
platform authority and writer exclusion remain necessary. Both stores rolled back
together, reused outside authority, cloud administrator compromise or live memory
clone/restore are outside this guarantee and must be excluded independently.

## Prepared Cloud Storage adapter

`GCSHistoryWitness` uses fixed `storage.googleapis.com` verified HTTPS, protected
CA bytes/digest and a fresh caller-supplied OAuth token per request. It reads only
the current object's JSON metadata and writes a multipart replacement with
both `ifGenerationMatch` and `ifMetagenerationMatch`, so a metadata-only edit also
invalidates a competing replacement. Object name is derived from the enrolled store
UUID/full-pin digest; no arbitrary endpoint, historical selector, proxy, ADC,
environment credential, redirect, retry or missing-object creation is supplied.
Replies are bounded and exact; absent objects and HTTP 412/429/5xx fail closed.
Provider generations must differ after replacement; they are not monotonic
counters. The protocol's own sequence/epoch tracks SQL progress instead.
Each HTTP socket has a 2 s timeout; total callback/DNS/kernel latency still needs
the accepted outside whole-attempt manager. A completely consumed successful
HTTP reply may leave its original verified TLS connection available for the next
distinct request. Each request still obtains the current token and reads the
current object or makes an exact conditional replacement. A server-requested
close after a complete reply permits a new connection for a subsequent command.
An incomplete, unexpectedly disconnected or failed transport fences its owner
with no replay. No HTTP response or authorization answer is reused; the original
cursor retains only its exact acknowledged version for the next live CAS. The bounded live
diagnostic confirmed the retired SQL and outside cursor agreed after failure
before issue. Live publication acceptance remains pending.

Cloud Storage documents [strongly consistent current reads](https://docs.cloud.google.com/storage/docs/consistency)
and [generation-match preconditions](https://docs.cloud.google.com/storage/docs/request-preconditions).
The adapter's [multipart insert](https://docs.cloud.google.com/storage/docs/json_api/v1/objects/insert)
replaces the current object. This needs `storage.objects.get/create/delete` on
that exact object under separately protected custody; it is NOT immutable WORM
storage or a retention-locked append log. IAM must exclude database/backup owners,
product app identities and unattended restore tools. Never treat object versioning
or an old object copy as the current authority. No irreversible bucket lock is
proposed. Provider availability loss produces denial, not fallback.

The fixed composed host may verify its already retained local runtime, lease
and input handles within an original witnessed host-check transaction. The
external pending reservation precedes SQL, its exact authority response is
verified before local proofs, and the attempt/consent locks stay held through
the checkpoint close and SQL COMMIT. Exact outside completion must be confirmed
afterward. This replaces redundant separate host-check transactions for those
local proofs. A denied SQL response never executes the proof, a local refusal
never returns admission, and an uncertain outside completion fences the shared
cursor. The proof cannot issue/observe, allocate or launch a role, or enter a
second history command. Generic and standalone owners keep their established
independent admission brackets.

## Acceptance and remaining work

Offline tests check ordering, malformed heads, lost acknowledgments, cancellation,
forks, scope separation and the exact authenticated HTTP contract using a stub.
Disposable PostgreSQL tests exercise actual restricted commands, single-command
envelopes, CAS contention and real `pg_dump`/`pg_restore` of the history schema into
the SAME database, keeping database/login OIDs intact while retaining the newer
outside head. Cases include missing claims, later phases, terminal retirement,
outside denial and cursor-only advancement after a no-op check.

The outside fixture is in memory, not production GCS or off-host durability.
The [protected entry composition](agent-protected-entry.md) joins the sealed
credential consumer, authenticated channels and witness before lazy private
material. Its broker, executable and actual credential isolation remain absent.
Production credential delivery, effective IAM/ingress, independently retained
checkpoint enrollment, real cloud rollback/denial tests, protected full launcher
and manager/host-loss STOP remain uninstalled. The agent stays inactive.
