# Prepared protected entry composition

Updated 15 December 2026. The composition remains inactive. The complete native
CI acceptance below is distinct from production issuance and off-host acceptance.

`SingleCallCoordinator` now selects `ProtectedSingleCallSession`, the capsule
issuer and the default supervised native allocator beneath one original boundary.
The coordinator is an inactive callable entry for trusted root integration. No
application route/job, host installer, service or provider activation selects it.
The unit's `approved-coordinator` executable is still absent. A live authenticated
credential backend and current platform authority are not supplied by these
adapters; this is not a deployed production launcher.

## Acquisition and retirement

1. Acquire the original `OwnedSingleCallBoundary` first. All later callbacks,
   connections and allocators remain beneath its original coordinator leaf.
   When no explicit trusted allocator is supplied, prepare
   `SupervisedNativeAllocator` with that same borrowed boundary. Its creation
   starts nothing; it is retained for fencing before the boundary is released.
2. Invoke the trusted enrollment selector only after acquiring that boundary.
   It returns the exact `SingleCallSelection`, borrowed configuration and inert
   trusted callbacks. It cannot choose an alternate allocator, acquired capsule,
   raw engine or outer boundary. Validate the independently selected full pin and three SQL profiles
   in writer/recovery/host order. They must share one TLS name/address/port,
   database OID/name, store UUID and CA digest, with distinct login OIDs/names.
   The witness profile must select that same store and exact full-pin digest.
3. Invoke the separately authenticated broker under the original boundary. The
   prepared `OwnedBrokerAcquisition` callback lazily launches the isolated relay,
   proves original-child zero exit/reap and an otherwise empty coordinator leaf,
   then transfers the response. The coordinator selects
   `OwnedHistoryCredentialIssuer`, described below, with an explicitly supplied
   trusted backend. Only that backend can mint live SQL/cloud credentials. The issuer
   returns one transferred anonymous sealed descriptor, never a pathname,
   environment variable, command argument, static key or default metadata token.
4. `SealedHistoryCredentials.receive` verifies Linux root custody and the current
   original boundary before reading anything. It requires a regular anonymous
   root:root 0600, non-inheritable descriptor of at most 16 KiB and all four seals:
   WRITE, GROW, SHRINK and SEAL. Bounded `pread` ignores shared file offsets;
   original identity is checked again, excluding access time. The descriptor is
   closed exactly once on success, denial, malformed input or cancellation.
   Ownership transfers for valid descriptor numbers >=3 even if admission fails;
   callers must not close or reuse the transferred number afterward.
5. Require canonical duplicate-free JSON, exact protocol, disabled activation,
   exact full-pin and independently computed enrollment digests, three bounded
   SQL passwords and a bounded OAuth token. Issuance may be at most five seconds
   old; at least 45 seconds and at most 300 seconds of validity must remain.
   The coordinator requires v2 with the independently recomputed digest of this
   original unit/invocation/coordinator PID and a 256-bit issuance nonce. It
   cannot negotiate down to v1. Explicit acquired-capsule v1 component callers
   remain supported separately. These fields, times and digests are backend
   assertions, **not signed approval evidence**.
6. Construct the fixed authenticated GCS witness, then three authenticated SQL
   engines, each behind `WitnessedHistoryEngine` and sharing one outside
   reservation for the whole attempt. There is no raw-engine or
   `attempt=None` branch in this entry. The token supplier rechecks creator PID,
   original boundary, expiry and wall/monotonic drift on every HTTP request. It
   does not refresh or mint credentials; expiry is terminal.
7. `IndependentSingleCallSession` commits the outside/SQL host claim before
   invoking the lazy private-material callback or preparing any local runtime,
   lease, inputs or role. That trusted callback receives only guarded writer
   and recovery channels, never underlying SQL engines. It cannot replace
   the original boundary. These callbacks are protected implementation code,
   not user plugins, HTTP input or an isolation boundary against malicious Python.
8. Require the material callback's admitted journal directory FD and separately
   selected ready-record digest. Inject the original guarded writer/store into
   the local session's receipt bridge. Prepare it after runtime/lease and before
   private inputs. Publish the v2 receipt plan; missing bridge material cannot
   fall back to local-only history. The serialized host loop mirrors independently
   captured issued/observed records before their receipt ACKs. See
   [the receipt history barrier](agent-receipt-history-bridge.md).
9. Run once. Retire local owners and the remote claim before guarded wrappers,
   authenticated engines, witness, credential references, broker/issuer callbacks,
   allocator and boundary, in reverse
   acquisition order. Attempt every retained owner even after an ordinary error
   or cancellation; preserve cancellation. Uncertain cleanup returns quarantine.
   Releasing handles is not outside-store denial or proof that the unit stopped;
   PID 1 owns whole-subtree retirement; independent STOP covers host loss.

Failure before confirmed claim never invokes the private-material callback.
Failure after confirmed claim attempts remote retirement before closing its
connections. Lost acknowledgments/pending checkpoints are not retried, reset or
re-enrolled. No result creates fresh consent, refunds units, retracts a published
comparison or permits a second provider call.

## Coordinator and invocation-bound capsule issuer

Construction starts nothing. `SingleCallCoordinator.run()` consumes its selector
once, checks creator identity before synchronization, and delegates boundary
acquisition to `prepare_selected`. There is no pre-acquired boundary, duplicate
acquisition, command-line selector or environment discovery. Selection failures
and uncertain preparation conservatively return quarantined. Cancellation is
preserved after protected cleanup. Closing an unused coordinator only drops the
selector; closing while running is refused and never substitutes for PID 1 STOP.

The protected composition retains each issuer/broker owner immediately, before
the next acquisition. The issuer consumes its backend callback before any
authority or backend call. It requires Linux root custody, current original
boundary coordinates, exact selected pin/enrollment and fresh platform admission.
It creates a fresh 256-bit challenge; the trusted backend must independently
authenticate the request, check accepted enrollment/consent and return the exact
`HistoryCredentialGrant` echoing the complete request digest. A digest echo does
not authenticate an arbitrary backend: the callback is protected implementation
code, not a plugin selected by the application or incoming data.

After the backend responds, the issuer checks exact bounded credentials, time
window, admission and unchanged invocation. It publishes canonical v2 bytes to
an anonymous root:root 0600 non-inheritable memfd, adds all four seals and verifies
metadata/readback. A low standard-I/O descriptor is refused before private bytes
are written. The backend-through-publication phase must return within two seconds
with bounded wall/monotonic drift; this is an after-return check, not kernel or
callback preemption. Broker and whole-unit limits remain unchanged. Any fault
after publication closes that original descriptor exactly once and withholds it.
No refresh, replay, alternative source or second backend call follows uncertainty.

The v2 consumer independently computes its current invocation binding before
reading the descriptor and rejects a capsule issued for another invocation/PID.
Seals plus binding resist accidental/replayed delivery under the accepted trust
model; they do not authenticate a hostile same-root issuer or defend a cloned
live process. Capsule expiry is not proof that a SQL password or cloud token
expires at the backend. Backend authentication, effective expiry/revocation,
short-lived OAuth acquisition, current host/OS custody and privileged writer
exclusion require separate deployment implementation and acceptance.

The [fixed installed launcher and delegated backend](agent-installed-launcher.md)
now provide prepared source for protected enrollment, one-use sealed handoffs,
server-verified SQL expiry and explicit IAM token minting. They remain inactive;
real identities, accepted host custody and installed off-host acceptance are
required. Successful fixture execution is not accepted cloud credential minting
or an accepted production host.

## Custody remains mandatory

Seals prevent later byte/size mutation; they do not authenticate the creator,
endpoint, password, token or approval. The broker must authenticate the current
original invocation and independently accepted enrollment. A same-root attacker
can make another perfectly sealed capsule. The prepared relay authenticates
delivery from the original root peer; cloud impersonation, secret-manager access
and independently accepted issuance remain deployment responsibilities.

Credential bytes become Python strings and the SQL connector retains its
password. Clearing references is not secure erasure. Exclude privileged memory
inspection, dumps, swap, restored capsule files and live-memory clones. Restrict
descriptor delivery and never pass these FDs to the three role processes.
Credential bodies and tokens are not emitted to logs or Git.

## Acceptance and next integration gate

Offline tests join actual checkpoint/claim adapters with synthetic broker,
transport and local owners. Disposable Linux checks use real anonymous memfd
seals and join actual sealed delivery, TLS/SCRAM, enrolled identity, restricted
PostgreSQL commands and the outside checkpoint protocol. The outside store and
boundary are fixtures in this joined test; record progression is manually driven
with fictional inputs. Separate systemd/native jobs retain their original scope.
An additional original-unit scenario joins real broker launch/retirement with
that same authenticated-history fixture; the local records and outside store
remain simulated. Exact-source CI must pass before reporting acceptance.
Additional original-unit cases exercise the actual receipt UID, original role
cgroup/pidfd, kernel peer authentication and TLS/SCRAM history barrier, including
outside denial and lost ACKs. Direct fixture role staging bypasses the native
START gate; the custody client sends synthetic receipt commands without clinical
SQL or provider HTTPS. These are not full native-journey acceptance.

### Complete native acceptance — 15 December

`scripts.test_agent_protected_native` adds a guarded disposable acceptance path.
The outer fixture verifies the retained native build, creates an unrouted
network-none PostgreSQL service and prepares a fresh public runtime on its own
read-only filesystem. It then exclusively creates five original service units,
one each for success, outside denial, lost issued ACK, lost observed ACK and
lost provider-allocation ACK. The last case allocates the real native waiter,
then withholds its allocation acknowledgement: START is denied, custody never
starts, history stays ready, and no provider request or comparison is created.
The unchanged unit policy bounds each attempt to 38 seconds; the longer outer
fixture deadline covers setup and four separate units, not a larger attempt.

Each unit's main process enters the fixture's original mount/network namespace
before Python starts. Its actual `SingleCallCoordinator` selects the actual
`ProtectedSingleCallSession`, which acquires its own boundary before the selector,
uses the actual invocation-bound capsule issuer, launches/retires the actual broker,
consumes v2 sealed credentials,
authenticates all three history connections with TLS/SCRAM, and commits its
independent claim before private material preparation. It does not substitute
the local session or directly stage role processes into cgroups. Actual local
runtime/lease/input delivery, native START, permanent identity transition, all
three role runners, clinical SQL and pinned HTTPS are joined to the actual
before-ACK receipt history bridge.

The shared native fixture now retains the complete role path beneath the
original enclosing unit for its public kernel assertions. Its public assertion
file is explicitly readable after UID loss despite the unit's 0077 umask. These
are fixture changes, not changes to production admission or private-file modes.

Assertions require actual captured phase/digest equality, exact independent
record counts, zero provider requests before confirmed issued history, zero
candidate publications after lost observed acknowledgement, one successful
publication on success, unchanged human-review/audit/outbox state, original
role cleanup, remote-retirement outcome, no owner reuse and final original-unit
retirement without restart. Only completed green exact-source CI establishes
acceptance; adding this test or passing offline checks alone does not.
The privileged unit disables pytest's cache provider so its 0077 umask cannot
create root-only checkout cache directories for later unprivileged regressions.

The credential backend, platform consent/provenance and conditional outside store
remain synthetic. Backend grants contain only the disposable fixture's SQL
passwords and dummy OAuth token. The joined test selects the actual default supervised
allocator. A fixture observer records only public kernel assertions, then calls
the original allocation method; it cannot substitute a launch or success value.
The older standalone 24-scenario fixture retains its own test allocator.
The provider is an ephemeral TLS fixture on an unrouted loopback address, not
Snowflake. Public test runtime hooks and trust roots are deliberately included
in its fixture inventory, not accepted as release/OS provenance. No production
coordinator executable or live credential backend is installed by this harness.
Fixture observers retain public preparation/role references for assertions; they
do not replace coordinator/issuer methods, authority decisions or launch results.

### Fixed supervised native allocation

`SupervisedNativeAllocator` supplies the previously missing production allocation
adapter; it is not an installed coordinator or authority. It requires the exact
already acquired boundary, Linux root custody, default SIGCHLD handling and
current effective unit policy. The creator PID is checked before its lock.
Roles are consumed once in receipt/provider/custody order. Any malformed handoff,
allocation fault, cancellation, changed descriptor or post-launch boundary denial
permanently fences the adapter. There is no launch retry.

Only the actual in-process `NativeInvocation` is accepted: the fixed native
binary/role/descriptor command, two distinct original pass descriptors and two
separate blocking write pipes, all non-inheritable and outside standard I/O.
The cgroup descriptor must name a cgroup2 directory directly beneath the retained
original unit. The adapter checks descriptor identity before and after allocation.
It borrows every handoff descriptor; the host still releases handoffs in finally.

The launch uses null stdin, the separate supplied writers, close_fds, exactly the
two pass FDs, cwd `/`, only `LANG=C.UTF-8`, and a new session. It has no shell,
preexec hook, selectable executable, inherited environment or private credential
FD. The role's kernel-authenticated original waiter pidfd remains the sole
post-launch observation/reaping authority. The Popen subclass deliberately has
no destructor poll or registration with the global delayed numeric-PID reaper;
no returncode is fabricated. Popen retains its own failed-exec housekeeping.
Trusted coordinator code must exclude competing child reapers.

The returned true value acknowledges allocation only. The host still checks
current authority, receives and authenticates the original gate, verifies the
role group and independently sends START. If allocation blocks or its ACK is
lost, the already retained role and PID 1 remain responsible for retirement.
Closing this adapter only fences/releases its borrowed reference; it cannot
claim cleanup, close the original boundary or reclaim a process by PID/name.
This does not widen the unchanged 38-second unit policy or establish host-loss
STOP, live issuer approval or current platform provenance.

Still required before provisioning/activation:

- Accepted installation of the prepared fixed coordinator and delegated credential
  backend, current platform/OS policy and effective credential isolation. Nothing may acquire credentials
  before the boundary or migrate work outside it.
- Green exact-source acceptance of the updated complete native clinical/provider
  fixture above, followed by installed coordinator/backend/platform acceptance.
  The five-scenario allocator baseline passed on `5ee5a00`; new
  source still needs its own acceptance. Narrower receipt cases alone do not
  prove the complete journey.
- Actual private SQL and GCS IAM/current-object CAS, off-host restore/denial,
  and manager/host-loss infrastructure STOP acceptance.
- Real-network latency within the existing two-second host sample and 38-second
  attempt. This composition does not relax either deadline.
- Exact resource/custody selection, fresh cost/window approval, governed source
  and provider acceptance, and a separate release/migration/restore handoff.

[The authenticated broker relay](agent-history-broker.md) now prepares fixed-FD
executable delivery and a once-only owned launch/retirement callback. It consumes
the capsule issuer's original descriptor. Fixed launcher/backend source is now prepared;
actual installation, live identities and the full joined off-host journey remain pending. The receipt history barrier has a
complete-native fixture baseline; actual off-host acceptance remains pending.

No paid resources, Mac containers or production services are needed for these
offline and disposable-CI checks. The agent remains inactive.
