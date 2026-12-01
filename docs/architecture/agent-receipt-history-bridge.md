# Receipt history barrier — 1 December 2026

`OwnedReceiptHistoryBridge` adds an inactive, serialized barrier between the
network-isolated receipt process and its original root coordinator. It does not
issue credentials, install a coordinator, create a journal or activate a provider.
The coordinator retains the guarded history writer; the receipt UID receives no
SQL password, cloud token, inherited network connection or engine.

## Commit order

For each original `issued` and `observed` phase:

1. The receipt peer commits its local journal transaction and reads back status.
2. The receipt client captures that original journal under its existing cooperating
   lock. It connects to the fixed pathname Unix stream socket
   `/run/ciq-agent-single-call/ipc/history.sock` and authenticates the selected
   root PID using kernel credentials, a live pidfd and original unit membership
   **before sending a payload**.
3. The root coordinator services one exchange from its serialized host observation
   loop. It authenticates receipt UID/GID 53003, retains its live pidfd before
   reading, and checks that the kernel peer is the sole member of the original,
   already STARTed receipt role's retained cgroup. Both phases must use that same
   live PID and original role owner. This peer PID is never cleanup authority.
4. Exact canonical framing binds the reviewed full-pin digest, original unit,
   invocation, coordinator PID, original nonce, separately enrolled ready digest,
   next phase and record digest. Unknown fields, trailing frames, ancillary
   descriptors, wrong phases and stale identities fail closed.
5. Root independently captures the journal through its original admitted directory
   descriptor and cooperating lock. It does not accept record bytes from IPC.
   The phase and digest must match. The original ready record was checked against
   the separately selected enrollment digest before any private input delivery.
6. Root calls `append_single_call_history` with the **guarded writer**, current
   store UUID and original predecessor digest. Outside pending CAS precedes SQL;
   SQL COMMIT and matching outside ready confirmation precede the bridge reply.
7. The receipt client verifies the exact reply and original live root again.
   Only after it returns does the receipt peer send its ordinary custody ACK.
   Thus the independent issued record precedes provider dispatch, and the
   independent observed record precedes candidate publication.

There is no thread racing host claims against history CAS. An idle bridge poll
is nonblocking; an accepted exchange keeps the existing two-second frame budget.
The supervisor still checks its two-second sample gap and the original manager
still bounds the entire attempt to 38 seconds. These clocks detect late returns;
they do not preempt a blocked kernel call. Actual off-host latency is unmeasured,
and none of these limits has been widened to make integration pass.

## Ownership and failure

`ProtectedSingleCallSession` requires private material to supply an admitted
`journal_directory_fd` and separately selected `ready_sha256`. It injects the
original guarded writer and store itself. The material callback cannot replace
that writer or choose a local-only receipt fallback. Local session preparation
acquires runtime and lease, then the bridge, publishes a v2 receipt plan carrying
its exact binding, and creates the shared host with that original bridge.

The v1 receipt plan remains for older component fixtures. It is not selected by
the protected entry. Missing bridge inputs fail after the committed claim and
attempt remote retirement; they never silently downgrade the receipt plan.

Every uncertain exchange consumes/fences the original client and root bridge.
No reconnect, repeated append, predecessor adjustment, reset or journal repair
is attempted. A lost ACK can leave local and independent history committed;
that retains the full allowance and cannot authorize another call. Outside
pending state can also prevent confirmation of later remote retirement.

Retire original roles first, then release input handles and the bridge, then
lease/runtime and remote claim, and only then outer history engines, witness,
credentials and boundary. Bridge close attempts every original handle even after
cancellation. It leaves socket/journal paths intact and proves neither remote
DENY nor process retirement. PID 1 retains whole-unit cleanup responsibility.

The trusted platform must still admit protected journal ancestry, exclude
nonparticipating same-UID/root writers, protect enrollment/current OS/runtime,
and exclude live-memory cloning. A digest, pathname, pidfd or matching ready
journal alone establishes none of those deployment conditions. A receipt-UID
writer can remove its IPC socket and deny service; a replacement socket cannot
impersonate the selected root PID. Root also rechecks original socket identity.

## Acceptance scope

Offline checks use real protected temporary journals and Unix framing with
simulated OS/cgroup and SQL boundaries. They cover order, current capture,
wrong binding/digest/member/peer, outside ambiguity, lost ACK, cancellation,
creator loss, fixed guarded writer selection and original cleanup order.

Disposable original-unit Linux cases join the actual owned broker, sealed
consumer, TLS/SCRAM history connections, restricted guarded SQL, real receipt
runner, UIDs, kernel peer credentials, retained pidfds and original receipt
cgroup. They exercise success, outside denial, and lost issued/observed bridge
ACKs. Journal captures supply actual records rather than fictional phase advances.
The conditional outside store, enrollment and credential issuer remain fixtures.
Direct test cgroup staging bypasses the native START gate, and a synthetic
custody client sends receipt commands without clinical SQL or provider HTTPS.
Exact-source CI must pass before treating these as accepted checks.

Still pending: installed production coordinator/live issuer/current platform
acceptance; the **complete native clinical/provider journey** under this protected
entry and barrier; real off-host SQL/GCS/IAM, independent restore/denial, latency
and external host-loss STOP. The agent remains inactive. No paid resource or Mac
Docker startup is needed for the offline or disposable-CI checks.
