# Prepared single-call launch coordination — 27 November 2026

## Assembled original host session — 30 November 2026

`ciq_api.agent_single_call_session.OwnedSingleCallSession` now assembles the
reviewed installed-runtime guard, original coordinator lease, private-input
delivery and shared three-role host in that order. Trusted callers provide
separately authenticated release anchors, exact reviewed pin, protected in-memory
plans/credentials, an independently current host authority and externally bounded
allocator. There is no CLI, application route, installed service or automatic
activation path. This is reusable host integration code, not a complete admitted
production host.

Preparation samples independent authority before runtime access or publication.
Every inner check continues through the same original session to that authority;
any observed recovery, denial, invalid answer or fault permanently fences it.
Matching runtime bytes, a local ready row or a held recovery assessment cannot
override that decision. Recovery discovered after allocating a waiter is checked
before its original START gate. Detection cannot retract a previously admitted
provider call; original cleanup and fully held accounting remain necessary.

For the fixed original host implementation, a role start already performs its
own fresh authority checks, including immediately before and after START. The
supervisor samples its clocks around that call without issuing duplicate
remote checks. Each observation group takes a fresh admission, polls the
independent receipt-history bridge, reads its original role snapshots and
checks authority again before returning any observation. This replaces repeated
external samples around individual read-only snapshots of the same peers. The
generic prepared-host interface retains its original checks. Individual member
identity, output, readiness, clocks, process bounds and cleanup are still checked;
the independent issue/observe transaction envelopes remain unchanged.

Only the creator process may use this session. It retains each successfully
transferred owner before acquiring the next. Failure/cancellation attempts every
transferred cleanup in reverse: host roles, private input handles, original
coordinator gate, installed-runtime handles last. Helpers remain responsible for
their own partial acquisitions before transfer. No path is removed, repaired or
adopted. Cleanup does not depend on an authority answer.

`run()` consumes the session once and always closes that ownership chain. A
cleanup failure changes the result to quarantined, including after an advisory
was published; it never retracts publication or authorizes retry. Cancellation
propagates after every cleanup attempt. A second run or a forked process is
refused. Closed handles cannot establish a new quiescence confirmation. Source
coordinates from the supervisor remain bounded public diagnostics without private
exceptions or plans.

The independent authority is still an integration requirement: no off-host
latest-history service, consent issuer, restore detector or production external
allocator is implemented here. A dishonest/stale upstream fresh answer remains
unsafe, and a newly constructed session is not renewed consent. Root serialization,
exclusion of remounters/nonparticipants, OS provenance, protected acquisition and
external bounds must be established before any production entry selects this.
The agent remains inactive.

`ciq_api.agent_single_call_supervisor` coordinates one original attempt through
an independently prepared trusted host adapter. It has no executable entry,
process launcher, service installer, secret delivery, journal provisioning,
SQL activation or application wiring. No installed host adapter selects it.
The [manual process entries](agent-single-call-runtime.md) remain inactive.

The adapter contract requires independently checked owner consent, exclusive
host ownership, matching full private pins, original ready history, exact
installed identities and effective containment. `check()` must freshly verify
those conditions throughout the launch. Returning true is a trusted adapter
assertion, not proof issued by this module or an approval mechanism. No browser,
request body, readiness message or injected untrusted object may supply it.

## Original launch and completion

The coordinator consumes its entry before preflight, including failed preflight.
It first requires all three roles quiescent, then starts receipt and waits for its
exact original readiness marker. It starts provider and requires its exact marker
while receipt remains ready and alive. It rechecks both peers and current host
authority before starting custody. No plan, body, credential, path or timing
selector enters the coordinator. Readiness does not authorize a provider call;
protected SQL admission and the independently retained issue still govern that.

Each start transfers cleanup ownership before allocation. A missing or malformed
start acknowledgment still causes cleanup of that potentially allocated role.
Original incarnation identifiers must be distinct 32-character lowercase hex;
observations from another incarnation are rejected. Only bounded cumulative
stdout containing the exact fixed readiness/success marker is accepted. Output
cannot disappear after acknowledgment. Any stderr, extra output, failed exit,
changed identity or early peer exit fences successful delivery.

Custody's success marker alone is insufficient. All three original processes must
exit successfully with their exact output before the coordinator can report
`published`. This is local supervised completion, not provider cost verification
or independent source parity. `unavailable` includes uncertain publication; it
must never be interpreted as permission to retry.

Each peer has a three-second readiness allowance. The whole sequence has a
thirty-second elapsed ceiling; the original 18-second clinical, 12-second provider,
22-second receipt pair and 25/15-second process bounds are unchanged. Sampling
rejects backwards/nonfinite clocks, observation gaps over two seconds and wall
versus elapsed drift over one second. Checks occur before and after trusted
adapter calls. The fixed original adapter also samples at its admitted launch
checkpoints, after receiving the original native gate, and between the receipt
bridge and peer observations. A single stalled checkpoint still refuses START
or delivery at the same two-second sampling bound. The three-second readiness,
thirty-second supervision and original whole-attempt bounds remain independent.
Generic adapters retain their enclosing before/after sampling. These checks
detect delay after a call returns, rather than preempting a
blocked adapter: each adapter method needs its own external bound, and process
lifetimes need effective cgroups and external supervision. These checks cannot
retract an already issued request or establish a durable clock fence.

## Cleanup and recovery

Every outcome attempts all submitted roles in reverse order, even after clock,
lease, readiness or cancellation faults. The adapter must kill/reap the entire
owned cgroup, including separate-session descendants, and verify it empty. The
coordinator checks quiescence again. Any unconfirmed cleanup yields `quarantined`,
even after a success marker; private state must be retained for operator review.
Cancellation is propagated only after all owned cleanup has been attempted.

No stop path removes an endpoint, history, private plan, failed-unit evidence or
credential. No path resets an issue, recreates history, restarts a process,
reuses an entry or creates recovery authority. A new coordinator object cannot
supersede the independent SQL/history/host gates. Quiescence observed without
exclusive ownership is insufficient to avoid racing a different invocation.

## Evidence and next host work

Offline tests exercise launch ordering, uncertain start ownership, stale and
malformed observations, revoked preflight, readiness loss, clock faults, total
timeout, cancellation and cleanup quarantine. Disposable network-disabled Linux
CI runs the actual three runner `main()` functions under UIDs 53002/53003/53004,
with private dummy plans and a dummy provider PAT. It uses the actual one-listener
receipt issue/observe pair, provider identity validation and custody assembly.
The fixture substitutes SQL and the HTTPS process and maps journal storage into
its owned `/run` tree. Its successful result tests coordinator/runner composition,
not actual PostgreSQL publication, real HTTPS, systemd or restored-host acceptance.
Actual protected PostgreSQL publication remains separate evidence.

### Combined runner, restricted SQL and fixture HTTPS journey — 29 November

`test_agent_single_call_journey_linux.py` adds the next composition target to the
existing disposable peer/database sandbox. It executes all three actual `main()`
entries after the permanent identity transition, with the real fixed SQL adapter,
OID/name checks, separate private plans, original SQLite journal/lock pair and
authenticated issue/observe IPC. The provider reads a generated dummy token and
launches the actual bounded private-pipe HTTPS worker. The worker now uses its
unchanged pinned TCP, TLS and HTTP implementation against a synthetic server on
`1.1.1.1:443`, assigned only to loopback in the invocation-owned, unrouted network
namespace. An ephemeral CA is trusted only by that test worker. Certificate and
hostname verification remain mandatory; DNS functions are tripwires. Interpreter
selection, receipt journal location and test trust root are explicit fixture
substitutions. No exchange/connect/send/receive method is replaced.

The ten scenarios cover success, wrong database identity, disabled SQL authority,
lost issue acknowledgment, lost observation acknowledgment, invalid clinical
output, wrong-host and untrusted certificates, truncated response and HTTP error.
They assert SQL phase/comparison count, retained full uncertainty, actual server
TCP/HTTP counts and SNI, exact request/token/body and successful binding/response
digest, unchanged human review/audit/outbox/analytics and refusal by a new custody
process using the same plan. Certificate failures reach TLS but send no HTTP
request. Transport failures leave the issue uncertain without an observation or
comparison. A lost receipt acknowledgment never becomes permission to repeat.

The sandbox shares only an unrouted loopback namespace with its disposable
PostgreSQL service. One short-lived bootstrap with only `NET_ADMIN` adds the
synthetic loopback address, then exits before test execution. Neither PostgreSQL
nor the test/peer processes receive that capability. Tests check there are no
external routes or interfaces before binding the server. It uses generated data
and private files, capped resources, no host data mounts and invocation-owned
cleanup. CI requires all 54 combined checks to pass. This does not supply a native
cgroup allocator, independently retained off-host history, current owner consent,
installed service policy or a production
`PreparedHost`. Those integrations remain separate release requirements.

### Native three-role/SQL/history/TLS journey — 30 November

The dedicated `agent-native-journey` job runs those same ten scenarios with
`OwnedSingleCallRole` and the independently verified Debian ELF from the upstream
package job. Each role retains its original cgroup, output pipes and gate before
the fixture allocator starts the fixed native command. Original pidfds provide
waiter observation and reaping. Successful completion requires both output EOFs,
zero exit and an empty original cgroup. Reverse cleanup attempts every owner;
independent fixture teardown cannot turn failed product cleanup into success.

The native launcher supplies atomic cgroup placement, permanent identities,
read-only mount namespaces, exact writable IPC/history leaves, receipt network
isolation and custody/provider kernel egress policy. A test startup hook checks
actual cgroup membership, network identity, read-only/writable paths and absence
of extra inherited descriptors before the identity, role and worker entries.
Custody uses actual restricted PostgreSQL; receipt uses its fixed retained path;
provider uses its fixed interpreter and unchanged private-pipe worker. There is
no SQL, exchange, connect or native-policy replacement. Only the worker's public
fixture trust root/DNS tripwire and the explicit lost-ACK scenarios alter modules
in a fresh test runtime. A second complete native launch sequence is refused
without another TLS/HTTP request or a changed comparison/history state.

PostgreSQL runs in a capped, read-only, network-none container with tmpfs data,
no host mounts and no published ports. The guarded root fixture joins only that
container's fresh network namespace; it refuses external interfaces/routes and
assigns the synthetic server address solely to loopback. This requires an
explicit disposable Linux/systemd CI runner and independent native build digest;
ordinary local checks refuse it before Docker, runtime or network changes.
Its separate 180-second test bound avoids adding scenarios to the older
54-check sandbox's existing 300-second budget.

This closes a composition gap when the exact-revision job passes. It does not
establish a production `PreparedHost`: fixture admission remains synthetic
authority, allocation syscalls still require production external bounds, and
the test runtime uses CI dependencies plus explicit test hooks. Immutable
installed admission, current consent/exclusive lease, credential delivery,
independent latest-history retention and enforced recovery quarantine remain
release gates. No service/application entry selects this fixture or activates
provider work.

### Shared host coordination and admission fencing — 30 November

`ciq_api.agent_single_call_host.PreparedSingleCallHost` now supplies the shared
supervisor/role coordination previously located only in the native fixture. It
retains each original owner before preparation, accepts roles only once in the
fixed receipt/provider/custody order, releases gate/output handoffs in `finally`,
and accepts only an exact `True` allocation acknowledgment. It receives the
original credential-checked waiter pidfd through the gate, then checks authority
again immediately before START and after authorization. Fresh authority is also
required around observations. Zero exit remains pending until both output EOFs
and original group emptiness; a nonzero exit is never hidden as pending.

The separate trusted `HostAuthority.admit(full_pin)` contract must freshly admit
the exact original attempt. Only the exact string `fresh` is accepted. Recovery,
denial, malformed values, authority failures, role faults and any stop permanently
fence this adapter; a new coordinator or a later `fresh` response cannot reuse it.
`recovery` is refused even if an offline assessment says history is held. This
enforces the reported recovery classification at the coordination boundary; it
does **not** detect a restored host, independently select latest evidence or make
an authority implementation trustworthy. Revocation after START cannot retract
an already issued request. SQL/history uncertainty remains retained, never reset.

Stop/close never depend on live authority. They attempt every retained original
owner in reverse order, including partially acknowledged allocation; unconfirmed
cleanup remains quarantined. Cancellation is propagated after all cleanup and
descriptor releases have been attempted. No cleanup removes history, plans,
credentials or cgroup evidence, and released handles cannot supply a fresh cleanup
confirmation. Independent fixture emergency removal is never counted as product
cleanup evidence.

The native journey now uses this shared adapter with an explicitly synthetic
authority and a test-only `Popen` allocator. Six additional cases report recovery
or denied admission before allocation, revoke admission after allocation of each
of the three waiters but before its START, and lose the provider allocation ACK.
Each requires original-owner cleanup, no TCP/HTTP request, unchanged ready
receipt/SQL/human state and refusal by a new coordinator even after the fixture
authority returns `fresh` again. All sixteen native scenarios and the offline
shared-host suite must pass for the exact revision. The older ten-scenario
runner/SQL/TLS sandbox remains unchanged at 54 combined checks.

This module supplies neither a production authority nor a production allocator.
Admission of immutable installed files/private credentials, current owner consent,
exclusive lease, independent history provenance and externally bounded
allocation/loader/kernel calls remain required. The fixture still uses public CI
dependencies and explicit test hooks; no service or application route selects the
shared adapter. A synthetic `fresh` answer is not evidence of those requirements.

### Original private-input handoff — 30 November

`ciq_api.agent_single_call_inputs.DeliveredSingleCallInputs` supplies the inactive
private-file portion of host admission. The trusted root caller supplies a full
v2 pin, a strict custody plan with its separate SQL credential, a provider token
wrapped in `SecretStr`, and the independent host authority. No browser, argument,
environment variable or supplied JSON selects a path, UID or executable. All
material is validated before filesystem access: the custody pin must match,
transport token/host rules must pass without a connection, fixed byte limits
apply, and at least eighteen seconds must remain in the reviewed window.
The underlying `InputHostAuthority` checks the independent conditions, excluding
the not-yet-delivered private files; the returned wrapper adds that portion of
admission. It is not the complete host authority asserting that absent input
files already match. Its implementation remains a separate production gate.

The helper opens and retains original, protected root-owned directory descriptors
for `/`, `/run` and the three fixed plan parents. Parents must already exist;
it never creates or adopts an installation, account, endpoint or journal. Every
final destination must be absent before the first publication. Retained staging
leaves or any unknown parent entry also deny a new delivery, including after an
interrupted write that never published a final name. It publishes the
receipt plan, custody plan/password, provider plan and finally provider token,
each at its existing fixed path and role UID/GID with exact `0600` permissions.
Short writes are handled; file sync precedes an exclusive hard-link publication;
temporary-name retirement, directory sync and bounded byte readback follow.
Existing files, hard links, directories and dangling symlinks cannot be replaced.

Only original read-only, non-inheritable file descriptions and metadata remain
in the returned object; no secret or private digest is returned or logged. Each
subsequent `admit()` composes the independent authority with the current window
and original directory/file identity, ownership, protection, link count, size,
mtime and ctime checks. Byte-identical replacement is still replacement. A fault
permanently fences the object; restoring a mode or returning to a fresh external
classification cannot revive it. The shared host uses these checks before and
after allocation and immediately before its original START gate.

Publication of four files is **not** one filesystem transaction. A failure after
any publication returns no usable object, releases all original descriptors and
retains temporary/final evidence. There is no rollback, removal, rotation, retry,
repair or adoption path. `close()` attempts every retained release, including
after cancellation, and leaves every private path untouched. The caller retains
the object until original process cleanup and must treat uncertain release as a
failure; releasing handles is not deletion or secure erasure.

The native journey now delivers its actual dummy inputs through this helper,
retains it as the shared host's authority wrapper, and exercises the unchanged
role readers. Two added scenarios replace the provider token with byte-identical
material before preflight, or change a plan after provider allocation but before
START. Both require no issue, no TCP/POST, unchanged human state, original cleanup
and refusal by a second coordinator. The complete native gate requires eighteen
scenarios; the older combined sandbox remains fifty-four. A replay test borrows
the still-held original input descriptions under the fixture's synthetic lease;
it never redelivers or adopts published inputs, and retained history still denies
a second provider attempt.

Native failure diagnostics include the coordinator's fixed function/source line
captured before cleanup, alongside the original-owner checkpoints. A collected
waiter status can reflect subsequent gate disconnection or retirement; it is not
by itself the initial failure cause. The coordinator retains no exception,
traceback, frame locals or arbitrary private diagnostic, and this source location
never affects admission, retry, process bounds or cleanup decisions. Initial
acceptance reproduced the earlier receipt-only startup failure; its cause must
not be inferred from the later exit code. The added checkpoint caught a receipt
readiness timeout at the unchanged three-second gate. Receipt/provider imported
the clinical claim's SQLAlchemy and fake-ledger stack merely for process guard
helpers. Those unchanged guards now live in the stdlib-only
`agent_process_guard` module, reused by the legacy claim and both native peers.
Fresh-interpreter import tripwires reject SQL/ledger dependencies in peer startup.
This removes unnecessary startup work without increasing readiness time, resource
limits or retries. Earlier failures without pre-cleanup checkpoints remain
unconfirmed; exact-revision native acceptance is still required.

The authority remains synthetic in CI. This helper does not authenticate the
credential source, actual provider identity, current consent, exclusive host
lease, original versus restored history, or immutable installed runtime. Root
and all same-UID writers/activation must be independently excluded throughout
delivery and use. Metadata detects observed changes; it does not eliminate a
check/use race, preempt a blocked syscall or defend against a compromised host.
Production source acquisition, external allocation bounds and independently
enforced recovery remain unfinished. No route, service or installed entry selects
the helper or enables agent work, and no real credential is used by acceptance.

### Original coordinator ownership — 30 November

`ciq_api.agent_single_call_lease.OwnedSingleCallHostLease` adds the fixed local
ownership portion of admission. A trusted Linux root coordinator supplies the
full v2 pin and an independent authority for conditions excluding this lease and
the not-yet-delivered inputs. Only exact current `fresh` authority is accepted;
recovered/uncertain history cannot become fresh through a lock. Current consent,
immutable installed identity/effective containment, original history and exclusion
of nonparticipating activation/writers remain independent requirements.

Acquisition retains protected original `/`, `/run` and root-only `0700`
`/run/ciq-agent-host` directory descriptions. The parent must already exist and
be empty. The helper exclusively creates `single-call.lease`, takes a nonblocking
exclusive flock on its original non-inheritable description, writes only a fixed
disabled record and the full-pin digest, then syncs and reads it back. Existing
files, links, directories, unknown entries and partial acquisition evidence are
never adopted, overwritten, repaired or removed. Neither the record nor its
digest authenticates consent or permits dispatch.

Admission requires the original coordinator PID, current exact-pin independent
authority, current window, original protected ancestry and full original lease
inode/metadata. A separate open description must immediately encounter lock
contention. A successful probe instead fences the object and releases the probe;
the helper never reacquires the original lock to conceal a loss. Flock supplies
no holder query: contention alone cannot authenticate a holder. The original
description must stay private to trusted code; root/same-UID outsiders and
nonparticipating entries still require independent exclusion. Metadata checks
and the probe do not make filesystem inspection atomic or bound blocked syscalls.

The lease wraps the independent authority underneath private-input delivery:
`independent conditions -> original lease -> original inputs -> shared host`.
The caller keeps it alive through reverse original-role cleanup and input
descriptor release, then closes it last. All close attempts preserve evidence;
cancellation takes precedence over ordinary release faults after every release
has been attempted. A forked copy cannot admit work, and closing its duplicate
descriptions does not release the parent's still-held kernel lock.

Process death releases the kernel lock, while the fixed retained file prevents
another acquisition on that boot's preserved namespace. This is local ownership,
not durable/off-host history. Reboot, loss/restoration of `/run`, privileged
removal, a new host or an old backup must never be treated as renewed consent.
Independent latest-history selection and enforced restore classification remain
unfinished. No cleanup path deletes the lease to permit another call.

The native fixture now acquires the actual gate before delivering dummy inputs,
refuses a competing otherwise-fresh acquisition, and keeps original lease/input
handles through cleanup. Two added scenarios replace the lease byte-for-byte
before preflight, or release its lock after provider waiter allocation but before
START. They require no issue/TCP/HTTP, unchanged SQL/human state and original-owner
cleanup. The complete native gate is now twenty scenarios. A replay borrows the
still-held original lease/input objects under synthetic consent; it cannot acquire
new ones or redeliver existing files. Actual production authority, immutable
runtime admission and externally supervised allocation are not supplied by this
fixture or the local gate. No service/application entry selects the helper.

Still needed: a reviewed installed host adapter, protected credential acquisition,
effective read-only filesystem/egress/cgroup policy, independent retained-history
restore quarantine/off-host retention, and explicitly approved provider testing.

The [offline history comparison](agent-single-call-recovery.md) now assesses
restored SQLite copies against independently selected retained evidence. Every
result holds the full allowance and denies dispatch; ready or contradictory
history quarantines. This does not supply off-host custody, a launch permit or
the host adapter's enforcement of quarantine.
Protected descriptor-based capture, exclusive fresh-directory record storage
with file/directory fsync and independent-digest readback now join that comparison
in an inactive file helper. It still requires externally established protected
ancestry, exclusive custody, exclusion of nonparticipating writers, independent latest-record selection and
filesystem I/O bounds. No supervisor or runner selects the helper yet.
The actual journal transactions and capture now cooperate through one original,
protected, nonblocking lock file. This prevents those transactions from racing a
capture; it does not provide the adapter's exclusive host lease. Missing locks
or pending SQLite rollback files are refused without reconstruction or recovery.
The old canned service examples are unchanged. They cannot simply select these
new entries: among other differences, the reviewed peer guards require **empty**
supplementary groups, while systemd normally initializes groups from the user
database ([systemd.exec](https://www.freedesktop.org/software/systemd/man/251/systemd.exec.html)).
The [prepared identity launcher](agent-single-call-identity.md) now supplies a
fixed permanent identity transition, exercised in the disposable composition
fixture without weakening those guards. New service policy still must be tested
with that exact boundary. No new service examples or host changes are installed,
and external provider egress remains unconfigured.

The [prepared original-cgroup cleanup primitive](agent-single-call-cgroup.md)
now reserves fresh kernel identities and verifies recursive termination,
including nested separate-session descendants in disposable CI. It supplies no
process allocation or installed service policy and does not yet implement this
coordinator's complete trusted host adapter.

### Prepared enclosing external boundary — 30 November

The optional original `OwnedSingleCallBoundary` branch now propagates through
independent session, local session, shared host and role ownership. It places
role groups inside a fresh Type=exec service whose manager owns startup/runtime
and recursive retirement, including allocator calls and waiters before handoff.
Fresh effective manager policy, InvocationID and original kernel handles govern
admission. Denial never prevents cleanup of retained original roles.

See [the external boundary](agent-single-call-boundary.md) for the exact inactive
unit policy and disposable systemd acceptance. Default fixture sibling placement
is unchanged and cannot be claimed as whole-attempt supervision. No production
launcher/service or credentials are installed; independent-store rollback,
protected platform enrollment and infrastructure STOP remain release gates.
