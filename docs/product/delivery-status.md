# Product delivery — owner dashboard

Updated 24 December 2026. This page summarizes the current product plan; the
[progress index](progress.md) and phase checklists retain detailed evidence.
Hackathon submission is finished and is not counted as product delivery.

For a short view of completed capabilities, remaining engineering and the next
deployment milestone, read the [29 November engineering overview](engineering-overview-2026-11-29.md).

### Private preview upgraded on the real VM — 24 December

The owner approved one build and one 60-minute window. The preview now holds
release `dc58704` on schema `0005_agent_admission`, with its earlier records
unchanged. All 42 HTTPS and 18 browser checks passed through the private address,
and a workflow saved before the upgrade reopened afterwards and after a restart.
The VM ran for about 12 minutes and is stopped again; the site is offline between
approved windows. The [live upgrade record](gcp-upgrade-2026-12-24.md) lists what
was and was not tested. Rollback on this VM was not needed and remains untested.

### Safe preview upgrade and rollback — 24 December

The private preview then ran release `7940886`. Moving it to current source
changes its database in a way the old release cannot read, so the earlier idea of
switching images back was not a rollback. A guarded upgrade now proves a backup
restores before migrating, checks that existing records are unchanged and can
return both the database and the old release. A full
[rehearsal on a disposable GitHub runner](https://github.com/hulagerushikesh/cashlessiq/actions/runs/51538550565)
upgraded a populated database, passed all 18 browser checks and rolled back with
the earlier completed workflow intact.

The [upgrade plan](preview-upgrade-plan.md) gives the exact build, VM window,
costs and stop rules. The agent remains inactive.

### Journal writer and capture exclusion — 29 November

The actual single-call journal transactions and protected capture now share one
protected, nonblocking lock file. Contention fails before SQLite or journal reads;
transactions retain ownership through SQLite close/rollback, and capture retains
it through its final checks. Missing, changed or unsafe locks and pending SQLite
sidecars are refused without repair. Fresh provisioning creates the journal/lock
pair exclusively; existing history is never automatically upgraded or adopted.

All 468 focused journal/lock/file/recovery/runner/peer/supervisor/role checks and
113 packaging/integrity checks pass, as do repository Ruff and diff checks.
Forty-one new checks include actual separate-process contention in both
directions, SIGKILL before/during/after commit, hot-sidecar preservation, lock
replacement and cancellation/close acknowledgment loss. The [recovery review](../architecture/agent-single-call-recovery.md#cooperation-with-actual-journal-writers)
records the exact lock layout, compatibility change and evidence limits.

This closes cooperation between the current journal and capture implementations.
It does not exclude old binaries or other SQLite clients, establish protected
host/path admission or supply the trusted adapter's host lease. Off-host latest
history retention, enforced quarantine, complete host integration, governed
source/provider acceptance and an approved build/deploy remain. The core workflow
MVP remains built and the agent inactive. No owner action, Docker or paid service
is needed for this batch.

### Protected history capture and storage — 29 November

The inactive recovery path now captures a private journal through original,
protected file handles, rejecting sidecars, links, namespace races and content or
permission changes. A separate fresh-directory writer retains canonical evidence
with exclusive creation, file/directory fsync and readback. Partial writes and
uncertain syncs preserve evidence and refuse overwrite. A joined read-only check
validates independently selected retained evidence before accessing current
history; rollback, missing or unsafe current history quarantines the full
allowance. Matching evidence still grants no dispatch, retry or refund.

All 427 focused file/recovery/journal/runner/peer/supervisor/role checks and
repository Ruff pass. Actual child exits after write and each fsync boundary are
covered using synthetic temporary files. The [recovery review](../architecture/agent-single-call-recovery.md#protected-capture-and-retained-files)
records the API, privacy, filesystem assumptions and evidence boundaries.

This closes the file-operation component gap, not trusted host admission,
exclusion of actual writers, off-host durability/latest-record selection or
enforced quarantine. Those integrations, governed source/provider acceptance and
an approved build/deploy remain. The core workflow MVP remains built and the
agent remains inactive; no owner action, Docker or paid service is needed here.

### Retained history comparison — 29 November

The inactive agent now has an offline recovery comparison against independently
selected private evidence. Actual SQLite backup rollback, abrupt process exits,
missing/corrupt history and changed issue/response associations keep the complete
allowance held. Even matching ready history cannot become permission to retry.
The comparison opens only in-memory database copies and changes no original
files. The [recovery review](../architecture/agent-single-call-recovery.md) records
the independent digest requirement, private capture prerequisites and limits.
All 338 focused recovery/journal/runner/peer/supervisor/role checks and repository
Ruff pass. Disposable CI checks the current source separately.

This is recovery assessment, not off-host retention or host quarantine enforcement.
Protected stable capture, durable external custody/latest-history selection,
complete trusted host admission, governed source/provider acceptance and an
approved build/deploy still remain. The workflow MVP remains built; the agent is
inactive and this batch requires no owner action, paid service or Docker startup.

### Composed role ownership — 29 November

The prepared single-call path now joins original cgroup, waiter gate and bounded
output ownership into one role lifecycle. Handoffs are consumed once; uncertain
allocation/START acknowledgments cannot authorize another launch. Completion
requires original zero exit, both output EOFs and an empty original group.
Cleanup retires that group before collecting its original root waiter and keeps
uncertain outcomes closed. All 216 focused role/component/supervisor checks and
repository Ruff pass. The [role ownership review](../architecture/agent-single-call-launch.md#composed-original-role-ownership--29-november)
records the exact sequence and limits; disposable Linux CI now tests the actual
composition using the retained Debian executable.

This joins lifecycle ownership, not admission or activation. There is still no
product allocator or complete trusted host adapter. Current consent/exclusive
lease, private plans, immutable runtime/OS provenance, external process bounds,
ingress/Unix visibility and history recovery remain. After governed source/provider
acceptance, an approved build/deploy and joint preview follow. The workflow MVP
remains built; no paid service or local Docker startup is needed for this batch.

### Installed runtime integrity — 29 November

The inactive installation now has a separately retained integrity record covering
all installed interpreter, dependency and native files, their modes and internal
links. Read-only verification requires the independently selected baseline digest
and rechecks the actual tree without executing its Python. Byte changes, injected
modules, missing files, ownership/mode changes and unsafe links are refused without
repair or activation. Separate host unit/receipt contents remain outside this
record and still need host admission checks. The [runtime integrity review](../architecture/agent-single-call-launch.md#installed-runtime-integrity-record--29-november)
records the scope, fixture and limits.

Focused offline checks pass; disposable Debian acceptance now retains the public
record and requires deliberate byte/mode/import injection to be rejected. Current
CI evidence is tracked by the product workflow. This closes the installed-byte
comparison gap, not build provenance, filesystem immutability or complete trusted
host integration. The private workflow MVP is built; the agent remains inactive.
Retained-history recovery and governed provider/source acceptance still follow,
then an approved build/deploy and joint preview. No owner action is needed for
this preparation; Docker and paid services stay off.

### Retained native artifact and inactive installation — 29 November

The single-call launcher now has a fixed public release bundle and offline
verification against an independently selected build receipt. Its inactive
installer binds to the existing runtime revision, snapshots verified bytes,
checks account/unit collisions, installs root-only files and refuses partial or
repeated installs. It never starts the binary, an agent, a service or a provider.
Debian CI exports that exact binary for review; the dependent kernel/TLS fixture
verifies the upstream build digest and uses the same executable for real Linux
containment checks. The [native release review](../architecture/agent-single-call-launch.md#retained-native-release-and-inactive-installation--29-november)
records the boundaries and remaining provenance requirements. Focused local
packaging/install/host checks and repository Ruff pass; target acceptance is
tracked by the product workflow at each commit.

This completes artifact retention and inactive install preparation, not live
agent admission. Complete host integration, installed runtime/build provenance,
ingress/Unix visibility, retained-history recovery and governed provider/source
acceptance remain before an approved deployment. The workflow MVP is already
built; no paid resource or local Docker startup is needed for this preparation.

### Destination-bound provider integration — 29 November

The inactive single-call path now binds one reviewed public IPv4 address into the
full retained call pin. The private provider entry validates that complete pin
before opening its credential and selects DNS-free HTTPS. The native root gate
derives its one destination from the same pin and installs a kernel TCP/443 policy
before provider Python starts. Protected SQL checkpoint/publication accepts the
destination-bearing format; missing, malformed and downgraded destination pins
are denied. Original retained v1 bytes stay compatible with their inactive path.

Acceptance joins native launch, permanent identity, resource caps, read-only
mounts, the actual isolated HTTPS worker and real pinned TLS in an unrouted CI
namespace. Separate actual UID/private-plan/paired-receipt and restricted SQL
checks cover the new format. The [launch review](../architecture/agent-single-call-launch.md#destination-bearing-call-pins-and-native-provider-policy--29-november)
records the fixture substitutions and boundaries; current CI reports remain in
the [product workflow](https://github.com/hulagerushikesh/cashlessiq/actions/workflows/product.yml).
Local focused component and package checks pass. No provider, GCP VM or Mac Docker
was started, and this source is not installed or deployed.

Remaining for the agent-enabled milestone: complete trusted host admission and
immutable native/runtime installation; provider ingress/Unix visibility; retained
history recovery/quarantine; fresh governed source/provider identity/model/timing
acceptance; then an approved build, migration/restore rehearsal and joint preview.
The core private workflow MVP is already built. There is no supported overall
percentage or fixed agent launch date. No owner action is needed for offline
preparation; any paid build/VM/provider test still needs an exact spend/window.

### Prepared single-call containment and provider transport — 28 November

The private workflow MVP remains built and previously tested. This batch advances
the **inactive agent integration**; it adds no deployed screen or live provider
call and does not update the existing GCP image.

- Native role allocation now waits for a private controller gate and transfer of
  the original bootstrap pidfd. The fixed deadline, controller-loss retirement,
  whole-group descendant cleanup and one-shot controller handle survive uncertain
  start acknowledgment without permitting a second launch.
- Each role receives a read-only private mount view. Only receipt's socket/history
  leaves and provider's socket leaf are writable; custody has no writable leaf.
  Receipt's separate network namespace preserves pathname IPC and SQLite while
  denying host/IP connectivity.
- Custody's kernel cgroup policy allows only IPv4 TCP to `127.0.0.1:5432` and
  denies UDP/DNS/IPv6. A permanent syscall filter denies inbound listener calls.
  Policy remains attached after unexpected waiter death; stale policy is refused.
- A separate provider transport can use one reviewed public IPv4 address without
  runtime DNS, while preserving the original TLS hostname/SNI and HTTP Host.
  Its IP pin can travel through the isolated worker's private stdin control.
  Invalid pinned controls never fall back to DNS. No current runner selects it.

The changes are separated into commits `c4acb8e`, `0dbfc07`, `8d8e6d4`, `d335348`,
`1a6ba85`, `7f93699`, `039e82e` and `db4e408`. All 370 focused offline checks,
99 source/release/interpreter/Debian checks and repository Ruff pass. Actual
[Linux kernel containment acceptance](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46166967338/job/141046544165)
passes the gate, limits, mounts, receipt namespace, custody policy/lifetime and
cleanup controls. Final broader CI remains separately tracked by the workflow;
focused acceptance must not be reported as complete live integration.

The [launch review](../architecture/agent-single-call-launch.md) records the exact
boundary and evidence. Remaining engineering includes provider destination policy
and its binding to the full private plan; the complete trusted host with current
consent/exclusive lease/immutable installation checks; external bounds around
bootstrap creation and blocked host calls; and retained-history rollback/off-host
recovery acceptance. Fresh governed-source/provider identity, usage and timing
acceptance still follow. The legacy unit installer must not activate this path.
Docker stays off; paid deployment/provider testing still needs a separately
reviewed build, exact attempt and spend/window approval. No larger VM is assumed.

### Inactive host identities and units — 26 November

Fresh-host preparation now follows the offline runtime installation: three locked,
noninteractive accounts and exact reviewed static units, with collision/permission
checks, offline unit analysis and a completion receipt written last. It performs
no service activation and creates no private credentials, plans or receipt journal.
Partial failures are retained without repair or adoption. At `695801c`, the
[Debian CI job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45851635029/job/140019216152)
passes actual preparation, repeat refusal and owned cleanup. All 70 focused checks
and changed-file Ruff pass. The [progress index](progress.md) records the receipt.
Retained storage, Debian systemd execution and governed live agent integration
remain next. Docker and paid resources stay off; no owner action is needed yet.

### Offline inactive installer — 26 November

A fresh Debian runtime installer now consumes the verified Python archive and
complete wheel release without uv or bootstrap downloads. It uses pip from the
pinned interpreter, a private snapshot of verified requirements/wheels, bounded
filtered extraction and post-install source/import checks. It creates no accounts,
units, private inputs, database state or provider calls. Existing installations
are refused; partial failures are retained with no completion receipt. All 72
focused installer/release/interpreter/Debian checks and changed-file Ruff pass.
At `f9d063b`, the [Debian target-OS installation](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45846780384/job/140002405176)
passes a real install from exported artifacts, installed-code/import probes,
inactive checks and owned cleanup. Both the [Ubuntu package](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45846780384/job/140002405214)
and [complete installed-service journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45846780384/job/140002405230)
also pass. All ten jobs passed. The previous interpreter workflow passed all ten jobs. Docker and paid resources stay off. Inactive artifact
installation does not finish identity/unit/private-retention or live-agent work.

### Retained offline interpreter archive — 26 November

Interpreter preparation now fetches only the Git-pinned CPython archive, bounds
its size and verifies SHA-256 before publishing a completion manifest. Offline
verification rederives the archive identity and original metadata from Git.
The installed-runtime fixtures now consume a verified local archive with uv
offline mode and no cache. Debian CI exports only the three public archive
bundle files; invocation-local paths are excluded. No archive is extracted
or executed by the packaging commands themselves.
All 62 focused interpreter/package/Debian checks and changed-file Ruff pass.
At `222b484`, the [Debian archive installation/export](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45840309844/job/139979908974),
[Ubuntu installed package](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45840309844/job/139979909555)
and [complete service journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45840309844/job/139979909720)
all pass. The downloaded Debian interpreter artifact also verifies offline:
three files, 30,890,011 bytes. Broader CI is still running at this checkpoint.
The previous wheel workflow passed all ten jobs. The independently attested
installer executable and inactive host installer remain next. Docker and paid
resources stay off; no owner action is needed yet.

### Combined offline wheel release — 26 November

One reviewed directory now combines the source-matched API/domain wheels, all 32
locked runtime wheels, a source archive and hash-pinned installation requirements.
Verification requires the independently selected commit and manifest digest from
the reviewed build receipt; incoming metadata cannot select files or dependencies.
The installed-runtime fixtures consume all 34 wheels in one offline, hash-locked
installation with dependency resolution disabled. Debian CI retains only the
public wheel release for one day after successful inactive installation.
All 145 focused checks, changed-file Ruff and workflow YAML parsing pass.
The previous committed-source workflow completed all ten jobs successfully.
At `623c43c`, the [Debian artifact job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45831682027/job/139949783732)
and both Ubuntu package/service journeys pass with their generated releases.
The downloaded Debian artifact also verifies independently: 34 wheels, 37 files,
20,442,487 bytes. All ten jobs passed. Interpreter/tool
bootstrap, inactive host installation and Debian service acceptance remain open;
the bundle enables no live provider or service. Docker and paid resources stay off.

### Pinned first-party build source — 25 November

Release preparation stages exact allowlisted Git blobs into a fresh source tree.
Both installed-runtime fixtures build and verify their API/domain wheels against
that selected commit, including the domain initializer, rather than the checkout.
Dirty, untracked and newer checkout content is excluded. All 83 focused checks and
changed-file Ruff pass. Previous interpreter-pin CI passed all nine jobs; the
previous Debian-rehearsal workflow now passes all ten. At `1a3fa37`, the updated
[Debian artifact job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45645686702/job/139315963584)
passes the commit-based build, installed verification and cleanup. Updated Ubuntu
package/service journeys also pass; all ten CI jobs passed. Complete release
artifacts, inactive host installation and Debian
service acceptance remain open. Docker and paid resources stay off.

### Inactive Debian runtime rehearsal — 25 November

The pinned interpreter/build-tool change now passes both the Ubuntu installed
package job and complete service journey. The next target-OS job installs that
same runtime in a fresh Debian 12/glibc 2.36 CI container under explicit memory,
CPU, PID and time bounds. It checks that no agent identities, units or private
state exist before/after artifact installation, then removes its own artifacts.
No agent service, database or provider is started. All 20 new offline checks,
47 combined focused checks, changed-file Ruff and workflow YAML parsing pass.
At `64e33ec`, the [Debian package job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45644026747/job/139310026130)
passes installation, source verification, inactive-state checks and owned cleanup.
This is an artifact-only rehearsal; Debian systemd acceptance and production
inactive installation remain open.
Local Docker stays off and no paid cloud action is needed.

### Interpreter and build-tool pins — 25 November

The disposable installed-service fixture now selects one CPython 3.11.15 Linux
artifact, standalone build `20260623`, with its upstream SHA-256. Six build-tool
dependencies are version/hash locked in a separate builder environment; both
source-matched first-party wheels build offline. Effective pins are staged from
committed Git blobs, and build tools are absent from the service runtime.
The local two-wheel build, all 105 focused checks and changed-file Ruff pass;
both updated Linux jobs pass
with the exact interpreter and complete service journey. This remains CI-only,
with preparation downloads and inactive installation work still outstanding.
No Docker, GCP or provider activation occurred.

For completed MVP capabilities, remaining gates and the next private deployment,
see the [25 November overview](engineering-overview-2026-11-25.md).

### Locked Linux dependency bundle — 25 November

The [dependency bundle](../../deploy/agent-controller/README.md#linux-dependency-bundle)
selects the API runtime graph from an independently pinned Git lockfile: 32
CPython 3.11/Linux x86-64 wheels, 20,086,288 bytes. Downloads require the lock's
exact size/hash; offline verification rejects changed or unexpected inputs.
Developer dependencies, optional Snowflake execution and source builds are excluded.
The existing Linux package/journey fixtures now install the bundle with indexes
and cache disabled, then check dependency consistency. All 100 focused offline
checks and changed-file Ruff pass. The previous review-package workflow completed
all nine jobs successfully. At `e04d72c`, the
[installed-package job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45639811705/job/139295015283)
and [full service journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45639811705/job/139295015253)
both pass, including the offline dependency installation and source-matched code
checks. All nine workflow jobs have now completed successfully.

This completes third-party dependency bundling, not the full release runtime.
Next: exact interpreter and first-party build-tool pins, followed by inactive host
installation. Docker/GCP/provider activation remains off and requires its separate
operating approvals.

### Pinned operator review package — 25 November

The [activation handoff](../../deploy/agent-controller/README.md) now includes a
credential-file-free source review artifact and a bounded offline verifier.
The package reads fixed allowed blobs directly from an independently selected
Git commit; dirty/untracked files and owner media cannot enter it. Verification
compares the entire canonical archive with that commit, rejecting altered bytes,
self-consistent forged manifests, links, duplicates and hidden trailing entries.
All 21 focused packaging checks and changed-file Ruff pass. The prior source
handoff workflow has now completed successfully across all nine jobs.

This packages rebuild/review inputs, not an installed runtime. The handoff lists
remaining runtime, identity, secret-custody, retained-storage and activation
evidence. It grants no execution authority and starts no Docker/GCP/provider.
Next: pinned Linux runtime artifacts and an inactive installation design, then
governed source/provider integration under separately approved live scopes.

### Protected startup-plan handoff — 24 November

The [root-only source handoff](../architecture/agent-service-source.md) separates
credential acquisition from service-owned atomic delivery. Unsafe or changing
sources deny delivery; lease and stopped-service evidence are renewed after
acquisition. Direct credential bodies cannot bypass intake. Linux journeys now
require actual permission denials for all three service UIDs against each source.
All 151 focused offline checks, including 34 new source checks, and changed-file
Ruff pass. The previous coordinated-activation workflow finished all nine jobs
successfully. This step remains synthetic CI; no live secret store, provider or
GCP activation is configured. The
[Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45445006623/job/138626232014)
passes all three workflows, 27 source-read permission denials, retirement/rotation
and confirmed cleanup at `89fdc5d`. The complete workflow has passed all nine jobs. The existing
containment probe also passes on this revision.

### Coordinated synthetic service activation — 24 November

The [service supervisor](../architecture/agent-service-coordination.md) now holds
one cooperative lifecycle lock through installation, private delivery, explicit
activation, retirement and teardown. Uncertain delivery/start permanently blocks
further activation; custody requires both confirmed plans. All 117 focused local
checks and changed-file Ruff pass. The previous retirement workflow at `3a61eba`
has now finished successfully across all nine jobs. Production protected credential
acquisition and live activation remain separate work; Docker/GCP stay off.
The [Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45440469846/job/138609853225)
passes all three scenarios, 21 service invocations and confirmed cleanup at
`dfcc53f`. The complete workflow has now passed all nine jobs.

### Installed-service credential retirement rehearsal — 24 November

The [full journey extension](../architecture/agent-service-journey.md#retirement-and-password-rotation-extension)
checks committed credential retirement after actual service shutdown, loss of
access on existing connections, pool/session closure and dummy password rotation
without restoring approval. Old private plans remain unchanged and must fail
under the installed service units. Product accounting, human records and retained
receipts must remain unchanged. The 19 local harness checks and changed-file Ruff
pass. At `3a61eba`, the corrected
[Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45387810147/job/138423238026)
passes all three scenarios, 21 service invocations and confirmed cleanup. A new
old-password probe exposed localhost trust in the dummy database; explicit SCRAM
host authentication fixes that fixture gap. The complete workflow has now passed all nine jobs. Production credential delivery, activation
coordination and explicit reauthorization remain separate work. No Docker/GCP
startup occurred.

### Atomic private-plan delivery — 24 November

The [complete-journey fixture](../architecture/agent-service-plan-delivery.md)
now stages complete private files atomically, refuses overwrites and retains
evidence on uncertain delivery. Stopped-service checks precede staging. All 126
focused local checks and changed-file Ruff pass. This remains disposable CI;
production credential source, rotation and retirement are still open.
The [Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45382439775/job/138404649536)
passes all three scenarios and confirmed cleanup at source `f074b8f`; the whole
workflow has now passed all nine jobs.
The previous [quiescence workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45380455242)
has finished with all nine jobs green at source `5622a92`.

### Stronger stopped-service evidence — 24 November

The [new read-only verifier](../architecture/agent-service-quiescence.md) requires
stable stopped-unit identity/state, no pending jobs/PIDs, no restarts and direct
recursive cgroup emptiness before the synthetic journey removes private files.
Uncertain evidence retains state. All 92 focused offline checks and changed-file
Ruff pass. The [Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45380455242/job/138397815240)
passes three scenarios and fifteen service invocations with owned-resource cleanup
at source `5622a92`. This is one lifecycle prerequisite; production credential rotation,
account retirement and activation coordination remain open. No local Docker or
GCP resource was started.

### Complete synthetic journey under service limits — 24 November

The [combined service acceptance](../architecture/agent-service-journey.md)
now connects authenticated HTTP intent, installed clinical claim, independently
assigned custody, separate receipt UID, bounded canned child and validated HTTP
result under the unchanged manual units. The three actual Linux scenarios pass:
valid publication, invalid money output held without publication, and disabled
custody assignment denied before an attempt. Explicit replay probes cannot create
a second attempt/comparison; human review and its outbox remain unchanged.

The trusted fixture stages confirmed claim and independent custody authority
before starting the short receipt idle window. Readiness requires the current
invocation's exact marker and an active service. All fifteen service invocations
finish with empty cgroups/no restarts. Retained receipt checkpoints and allowance
counters match, and quiescence precedes private-file/database teardown.

The [journey job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45358107478/job/138320934456)
passes at source `60b4d66`; installed runtime, owned services/accounts/files and
the loopback-only dummy database/tmpfs data are confirmed removed. All 54 local
service checks and Ruff pass. No application module, unit policy, migration,
runtime bundle, local Docker or GCP deployment changed.

The [full product run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45358107478)
passes all nine jobs on that source: 1,081 root checks, 2,554 API checks, 44 combined
agent/restore cases and eighteen MVP journeys, with stack cleanup confirmed.
The separate private-preview workflow passes eighteen MVP journeys plus saved
workflow checks after restart and encrypted fresh-volume restore; all 22 restored
tables match and both disposable previews are removed.

Next: production private credential/account lifecycle, explicit quiescence and
rotation/retirement/restore handling; then governed source/provider integration
and a separately approved GCP testing window. This CI fixture is not production
credential delivery or service activation.

### Installed services and private plans — 24 November

The [installed-service acceptance](../architecture/agent-service-credentials.md)
now runs actual API wheel modules under byte-identical manual service policies.
A private root-owned interpreter and frozen/hash-checked dependencies replace
editable imports and the hosted Python toolcache; installed code bytes and
permissions are verified. No identity, command or resource-policy override is used.

All 25 Linux invocations pass: seven unsafe-file faults per role, two valid-plan
password controls and receipt readiness/idle/stale-endpoint checks. Actual module
output must match fixed markers in private memory; no plan/password/raw journal
is printed to Actions. The dummy authentication control always denies and cannot
execute SQL. Retained history remains unchanged and owned services, credentials,
fixture journal, installation and accounts are confirmed removed. All 36 local
service checks and repository Ruff pass.

Accepted source `0feb310` passes all eight jobs in
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45352266042),
including 1,063 root checks, 2,554 API checks, 44 combined agent/restore cases and
eighteen MVP journeys. Stack shutdown and owned-resource cleanup pass.

This private-plan milestone is separate from the later
[complete service journey](../architecture/agent-service-journey.md), which now
connects the HTTP-to-result path and trusted fixture launch order under systemd.
Production credential/account/quiescence lifecycle and restore reauthorization
remain next, then governed source/provider integration and approved GCP testing.
No local Docker, GCP, real credential or provider action was taken.

### External process resource limits — 24 November

The [manual service examples](../architecture/agent-service-supervision.md) add
separate fixed identities, shared parent/child cgroup limits, no swap, bounded
shutdown and no automatic restart. Eight actual Linux probes pass: three role
sandboxes, custody main-process SIGKILL, forced stop, timeout, out-of-memory
termination and task exhaustion. Each leaves an empty owned cgroup; disposable
services, accounts and files are confirmed removed. Fourteen new local checks,
ten existing harness checks and repository Ruff pass.

Accepted code `07b4f9d` passes all seven jobs in
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45335195636),
including 2,554 API checks, 44 combined agent/restore scenarios, eighteen MVP
journeys and confirmed stack cleanup. No application or preview runtime changed.

This prepares host supervision; it is not deployed activation. The CI payload is
a trusted dummy process, separate from the existing packaged HTTP-to-result
acceptance. Exact unit-backed module/retained-state acceptance and private
credential/account lifecycle remain next, then governed source/provider work
and an approved GCP test. No local Docker or paid resources were started.

### Bounded receipt process — 24 November

The [receipt launcher](../architecture/agent-receipt-runner.md) opens the original
private retained journal under its separate UID, validates the active epoch and
serves only the fixed authenticated endpoint. Startup cannot provision or reset
history. Fixed lifetime, idle and connection limits close the listener; stale
socket names require explicitly quiescent operator cleanup, with no auto-restart.

The two app-to-result journeys now use all three packaged processes. Seven new
Linux scenarios cover restart denials and idle exit without changing committed
history; all 44 combined cases pass with owned cleanup. Local verification passes
217 tests (26 new) and repository Ruff. Accepted source `eca6b32` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45326398663)
and [private-preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45326398601):
2,554 API checks and eighteen MVP journeys in each workflow. Saved-workflow
reopening after restart and encrypted restore, restricted authority/retirement
checks and both stack cleanup steps also pass.
Operator resource supervision, credential/UID lifecycle, quiescence and restore
reauthorization remain next, then governed source/provider integration and an
approved GCP build/test. No local Docker or paid resource was started.

### Bounded custody process — 24 November

The [one-shot custody runner](../architecture/agent-custody-runner.md) now replaces
the interactive test helper in the real-UID HTTP-to-result journeys. Its private
plan pins the original restricted DB identity, reserved claim and independent
receipt UID. One original coordinator verifies history, checkpoints, issues,
runs the fixed canned child and validates publication. No scanning, permission
creation, owner fallback, live provider call or automatic retry is introduced.

All 37 combined scenarios pass, including eight new pre-attempt denials and a
missing child fixture that stays held after issue and relaunch. All 59 new
offline checks pass, along with existing custody checks and repository Ruff.
Accepted source `a874285` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45321964685)
and [private preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45321964801):
2,528 API checks, 69 client checks and eighteen MVP journeys in each workflow.
Saved-workflow reopening after restart and encrypted restore, existing restricted
commands/installation/restore checks and owned cleanup also pass.

This remains source/CI preparation. Trusted operator/receipt-process supervision,
resource/quiescence and production credential/restore handling remain next,
then governed Snowflake/source/provider integration and an approved GCP test.
The canned child shares custody's trusted UID; it does not prove hostile-child
isolation. No local Docker or GCP resource was started, and the deployment is
unchanged. No owner action or paid approval is needed for the next source work.

### Bounded clinical claim process — 24 November

The [one-shot runner](../architecture/agent-claim-runner.md) replaces the test-only
clinical claim helper with a packaged process. It reads one fixed private plan,
checks Linux UID/capabilities/environment and exact database/login OIDs, claims
one saved intent and exits with a small committed receipt. It cannot scan,
submit, retry, configure approval or use the owning application connection.

This is one activation component, not deployed execution. Original-custody
startup and trusted operation assignment, receipt-peer supervision, production
secret delivery and restore/reauthorization remain next. Governed Snowflake
source/provider integration and an approved GCP build/testing window follow.
No local Docker, paid cloud resource or provider call was started.

Accepted `b700d89` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45318975136)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45318975106):
2,469 API checks, 28 combined process/database/restore cases and eighteen MVP
journeys in each workflow. Encrypted restoration, saved-workflow reopening and
owned cleanup also pass. Local verification passes 107 focused offline checks
and repository Ruff.

### App request to validated synthetic result — 23 November

The [one-shot execution bridge](../architecture/agent-request-execution.md)
consumes one exact held intent through a restricted clinical login, atomically
reserves/leases the approved fake operation and prevents duplicate claims. A
separately configured original custody coordinator performs one fixed exchange
and validates publication. Disposable acceptance now exercises the real HTTP
request and result endpoints with separate clinical, custody and receipt UIDs;
invalid money stays held without result or retry. Human records are unchanged.

This is source/CI engineering, not a deployed worker. Explicit operator custody
binding remains required; no scanner, runtime self-grant, provider call or paid
resource was activated. Next prepare bounded operator installation/activation
and finish governed source/provider integration before an approved rebuild and
joint GCP testing. The existing private deployment remains unchanged.

Accepted code `c980ff8` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45219672723)
and [private-preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45219672827):
2,407 API checks, 69 client checks, eighteen MVP journeys in each workflow,
313 restricted command cases (23 new), 53 installation/ACL/retirement checks,
27 restricted restore cases and 22 combined peer/execution/restore cases.
Encrypted preview restoration, saved-workflow reopening and owned cleanup pass.

### App comparison request queue — 23 November

The [request-intent workflow](../architecture/agent-request-intent.md) adds the
medical officer's request action with fresh assignment/version checks,
idempotent retries and concurrent-request deduplication. Requests remain visibly
held for the inactive dedicated executor. Generic workers, job pages and manual
retry cannot consume them; saving never changes allowance or a human decision.
Dedicated dispatch/execution and live source/provider integration remain open.
No migration, local Docker, GCP startup or paid call is involved.

Accepted code `7f79a942353d63681ce1c8d0ff811dd8e4d354c7` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45181407995)
and [private-preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45181407884):
2,388 API checks, 69 client checks and eighteen MVP journeys in both workflows.
The preview restores all 22 tables and reopens saved workflows after restart and
restore. Product and preview stack cleanup succeeds. The combined peer job
initially timed out building its disposable image, before tests; only that job
was rerun on unchanged code, and it passed. Dedicated execution remains open.

### App-facing synthetic comparison view — 23 November

The [read-only agent view](../architecture/agent-result-view.md) connects existing
fake operation status and validated comparisons to the request/reviewer screens.
Only medical officers can access the endpoint/panel. Fresh owned context and all
input/policy/evidence/review fences are checked; stale, revoked or completed
reviews withhold prior output. Synthetic provenance, money, evidence and an
escaped explanation remain distinct from the deterministic assessment and final
human decision. Refresh cannot execute, retry, recover or settle allowance.
Execution/job integration and live source/provider work remain open. This source
change has not been deployed; no GCP, Docker or paid call is required.

Accepted code `63b3c71` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45178031035)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45178030888):
2,358 API checks, 66 client checks, eighteen MVP journeys in each workflow and
the existing twenty combined agent/restore scenarios. Preview encrypted restore
matches 22 tables and saved workflows reopen after restart/restore. Owned stacks
are stopped successfully. The new coverage includes twenty HTTP/database cases,
57 offline projection cases and eight rendering checks.

### Combined encrypted agent restore — 23 November

The [restored-peer checkpoint](../architecture/agent-receipt-peer.md#combined-encrypted-restore--23-november)
passes **twenty combined cases** at `e51fbc1`, including nine new encrypted
restores. Actual restricted runtime children use the original separately owned
receipt history. First attempts finish once; older backups cannot erase later
history, reconstruct execution permission or refund uncertain usage. Submitted
expiry stays conservative; final comparisons and human workflows are preserved.
The [dedicated job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45172957077/job/137686868262)
also verifies successful owned database/container/image cleanup.
The same exact code passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45172957077)
and [private-preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45172956844),
including eighteen MVP journeys, encrypted restore and saved-workflow reopenings.

This closes the combined fake restored-state test gap. Live source/provider
integration, agent job/status and comparison UI, production credential delivery
and independent retention remain open. Deployed code remains `7940886`/`0003_mvp`;
no paid service or local Docker session was started for this checkpoint.

### Combined agent process/database acceptance — 3 November

The [combined disposable acceptance](../architecture/agent-receipt-peer.md#combined-restricted-database-acceptance--3-november)
now passes **eleven cases** at `e973c4c`: actual restricted clinical/custody
PostgreSQL logins, independently owned retained receipts, bounded fake child,
validated private publication and conservative recovery. Lost ACKs, revoked
scope, replacement processes, peer outages and invalid money fail without
duplicate execution or uncertain-usage refunds. Runtime owner/direct-journal
fallback fails the test; human workflow rows remain unchanged.

The [dedicated job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41681911155/job/126077487485)
requires eleven passes, actual isolation/exit/no-OOM checks and successful owned
process/file/database/container/image cleanup. Related local checks pass 213
cases with two guarded Linux skips. Combined restored-state journeys, production
custody/secret delivery and governed Snowflake/provider integration remain open.
The deployed image/schema remain `7940886`/`0003_mvp`; GCP and Docker stay off.

The same exact code passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41681911155)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41681911168),
including the existing agent/restricted-login/restore suites, eighteen MVP
journeys, matched encrypted 22-table restoration and saved-workflow reopenings
after restart/restored-volume replacement. All owned cleanup succeeds. No paid
build/start, live provider/source call, migration or service activation occurred.

### Separate retained receipt process — 3 November

The [inactive Linux receipt peer](../architecture/agent-receipt-peer.md) moves
retained-file ownership away from the original custody coordinator. Both ends
check kernel OS identity before transferring receipt history. Clinical and fake
transport UIDs cannot use its commands or read retained files. The protocol has
no reset/provision/epoch-change/credential/path or execution-permission API.
Lost or malformed acknowledgments preserve committed markers and close that
client; restart and concurrent calls cannot issue the same marker twice.

Revision `2f7444c` passes **33 actual separate-UID cases** in the
[dedicated CI job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41676442415/job/126058232809),
plus **38 new offline protocol cases** and 270 related local checks. The harness
requires all 33 cases, actual exit/OOM/isolation metadata, unprivileged peers and
successful process/file/container/image cleanup. It copies only required source
and dummy helpers into an isolated, bounded CI runtime; no runner credentials or
host directories are mounted. The existing agent/restricted-login/restore suites
and private preview also pass on the same revision.

The same exact code passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41676442415)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41676442365):
1,027 root, 2,281 API, 72 membership, 58 client, 26 browser, fifteen source UI
and eighteen MVP journeys, with expected skips/two existing API warnings.
The preview independently passes eighteen journeys, matched encrypted 22-table
restore and saved-workflow reopenings after restart/restored-volume replacement.
All service, stack, fresh-volume, peer-process and image cleanup succeeds.

This is fake process-boundary acceptance, not production custody. Next combine
the peer with actual restricted PostgreSQL logins, bounded child exchange,
private publication, conservative recovery and restored-state journeys in one
disposable acceptance. Production retained custody, secret delivery/rotation,
deployed restoration and governed Snowflake/provider integration remain open.
No service is activated. The deployed preview remains `7940886`/`0003_mvp`;
GCP is stopped, Docker Desktop is off, and no paid/live action or owner assistance
was needed.

### Installation, permission review and credential retirement — 3 November

The [inactive operator rehearsal](../architecture/agent-controller-installation.md)
now installs all six existing fake SQL packages in one transaction with empty
private registries. Effective catalog checks cover runtime/definer permissions,
PUBLIC and additive creator defaults, unrelated third-role/private-helper grants,
exact routine sources and explicit columns. OID/name pins, fixed operator search
path and SAVEPOINT rollback prevent accidental adoption or partial installation.

Revocation is epoch-first and atomic with a bounded lock wait. Existing idle
sessions and original prepared/issued/private-candidate work lose further command
capability; independent custody status remains available after clinical retirement.
Password rotation requires prior retirement and does not restore disabled
bindings or pending issue permission. No accounting, receipt, human record,
original deadline or epoch is reset. This is a disposable fake rehearsal, not a
production installer or automatic reauthorization.

Revision `3b6b3aa` passes **53 new lifecycle cases** in the
[dedicated job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41667545689/job/126026809738),
plus 290 existing restricted-login cases, 27 restricted encrypted restores,
476 existing agent checks and fourteen owner-fixture restore baselines.
Local lint and 175 related offline checks pass; the guarded new module skips
before connecting on the Mac. The existing browser test now waits for its new
login cookie before checking role authorization, fixing a 401/403 timing race.

The same exact code passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41667545689)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41667545933).
Regression passes 1,027 root (three expected skips), 2,243 API (twenty-four expected
skips/two existing warnings), 72 membership, 58 client, 26 browser, 15 source UI
and eighteen MVP journeys. The preview independently passes eighteen journeys,
matched encrypted 22-table restoration and saved-workflow browser reopenings
after restart and restored-volume replacement. All owned service/stack/fresh-volume
cleanup succeeds.

Next: independent production peer/process/credential isolation and retained
receipt custody, followed by deployed restore/rebinding/retirement checks and
independent Snowflake source/provider contract acceptance. The deployed preview
is still `7940886`/schema `0003_mvp`. GCP remains TERMINATED with a 1,800-second
STOP; Docker Desktop is off. No paid build/start, source/provider use, live
principal/schema/credential change or owner assistance was needed.

### Populated encrypted restore through restricted credentials — 3 November

The [inactive restricted restore suite](../architecture/agent-custody-restore.md)
now passes **27 cases**, including all fourteen populated journeys previously
covered only by the owner ledger. Restored runtime uses actual separate clinical
and custody logins; invoking any owner-ledger method fails the test. A trusted
disposable harness explicitly recreates/binds private authorization registries
and ACLs, which the normal 22-table backup does not restore automatically.

The suite covers first-attempt completion with the original deadline, no replay
of submitted work, forgotten execution retained outside an older backup, exact
bindings/history faults, concurrent settlement and dropped/recreated same-name
logins. Immutable receipts and human-record hashes remain unchanged where
required. Revision `001241b` passes the
[dedicated job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41645239219/job/125948726097),
including 290 existing restricted-login cases, 476 existing agent checks and
fourteen retained owner-fixture restore baselines. Local lint and 205 related
offline checks pass.

The same exact `001241b` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41645239219)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41645239508).
Full regression passes 1,027 root, 2,243 API (twenty-three expected skips),
72 membership, 58 client, 26 browser, 15 source UI and eighteen MVP journeys.
The preview independently passes eighteen journeys, matched encrypted 22-table
restoration and both saved-workflow browser reopenings. All owned service,
stack and fresh-volume cleanup succeeds. The two restricted steps total
**317 actual-login cases**, including the 27 new restored-database cases.

Next: review/test the exact forward, revoke and credential-rotation procedure and
effective PUBLIC/default ACLs. Deployed restoration/rebinding, independent
production custody/process/credential/peer isolation and live source/provider
gates remain separate. The deployed preview still selects `7940886`/schema
`0003_mvp`; these tests activate no installer or agent route. GCP is freshly
verified TERMINATED with its unchanged 1,800-second STOP and Docker Desktop off.
No paid build/run or source/provider call was needed; no assistance is needed now.

### Conservative restricted status recovery — 3 November

Prepared the [inactive restricted recovery path](../architecture/agent-custody-recovery.md).
Expired submitted work moves reserved allowance to uncertain while keeping its
concurrency slot, even with missing/closed/contradictory external history. Unused
reservation refund requires available agreeing full epoch history. Recovery uses
exact custody identity/assignment without current clinical capability or clinical
locks, and never reconstructs a lost response/issue, retries, resets custody or
automatically reconciles unknown work. Explicit concurrent/repeated status checks
settle once; commit failure rolls back accounting.

All **61 new checks** pass: 22 offline and 39 actual-login cases. Revision
`b773410` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41633083440)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41633083591).
Dedicated CI passes **290 restricted-login checks**, 476 existing agent checks
and fourteen encrypted recoveries on the owning fixture. Full regression passes
1,027 root, 2,243 API (twenty-two expected skips), 72 membership, 58 client,
26 browser, 15 source UI and eighteen MVP journeys. The preview independently
passes eighteen journeys, matched encrypted 22-table restoration and both saved-
workflow browser reopenings. All owned container/fresh-volume cleanup succeeds.

Next: move all fourteen populated encrypted restore journeys through the intended
restricted commands. Their current owning fixture remains a baseline, not that
acceptance. Production custody/peer/credential isolation, deployed restore/revoke/
rotation and effective PUBLIC/default ACL review, independent live source capture
and supported provider semantics remain separate gates. GCP is freshly verified
TERMINATED with its unchanged 1,800-second STOP; Docker Desktop stays off. No paid
build/run, source/provider call or deployed image/schema/role/binding changed.
No assistance or paid window is needed for the next engineering step.

### Restricted private comparison publication and heartbeat — 3 November

Prepared the [inactive private publication path](../architecture/agent-custody-publication.md).
The original custody coordinator rechecks full independently retained issued
history and current clinical scope on one restricted transaction. It validates
strict money, deterministic results and exact owned citation content before
atomically saving a private comparison and settling its allowance. Human review,
audit and outbox stay unchanged. Submitted heartbeat preserves the attempt/fence,
original deadline and pre-I/O budget; errors sacrifice the private candidate
without replay/refund. Restricted recovery/restore acceptance remains next.

All **129 new checks** pass: 83 offline and 46 actual-login cases. Revision
`c9a985f` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41630406968)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41630407338).
Dedicated CI passes **251 restricted-login checks**, 476 existing agent checks
and fourteen encrypted recoveries on the owning fixture. Full regression passes
1,027 root, 2,221 API (twenty-one expected skips), 72 membership, 58 client,
26 browser, 15 source UI and eighteen MVP journeys. The preview independently
passes eighteen journeys, a matched encrypted 22-table restore and both saved-
workflow browser reopenings. Owned container/fresh-volume cleanup succeeds.

Next: conservative restricted recovery and all fourteen populated restore
journeys through that intended path. The existing owning-fixture recoveries are
not that acceptance. Production custody/peer isolation and live source/provider
gates remain separate. GCP is freshly verified TERMINATED with its unchanged
1,800-second STOP and Docker Desktop off; no paid build/run, source/provider call
or deployed image/schema/role/binding was changed. No assistance is needed now.

### Original-custody restricted fake exchange — 3 November

Prepared the [fixed fake exchange](../architecture/agent-custody-dispatch.md).
Only the original custody coordinator can consume issue and run one bounded
fake child after both external issue and local commit. It independently builds
the exact request envelope and checks the remaining deadline/lease and both
principal windows. No DB lock spans child I/O; ambiguous commit, timeout, replay,
changed clinical scope or lost custody fails without resubmission/refund. The
unvalidated reply stays private and does not alter human review or accounting.

All **63 new checks** pass: 39 offline and 24 actual-login cases. The combined
offline suite passes 491 checks; dedicated CI passes 205 restricted-login cases,
476 existing agent checks and fourteen encrypted recoveries on the owner fixture.
Revision `5a4b91c` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41627015668)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41627015530):
1,027 root, 2,138 API (twenty expected skips), 72 membership, 58 client,
26 browser, 15 source UI and all eighteen MVP journeys. Catalog, transport
isolation, process containment, contracts/types/lint/build and owned cleanup pass.
The preview also passes eighteen journeys, matched encrypted 22-table restoration
and both saved-workflow browser reopenings, with fresh-volume/stack cleanup.

Next: narrow submitted heartbeat, private validated comparison publication and
conservative restricted recovery, including those fourteen restore journeys.
Authenticated peer/process/secret custody and live source/provider remain later
gates. No normal route, worker or startup activates this code. GCP is freshly
verified TERMINATED with its 1,800-second STOP and Docker Desktop is off; no paid
build/run, source/provider call or deployed image/schema/role change was made.

### Restricted custody checkpoint and single-use issue — 3 November

Prepared the [inactive fake custody transaction path](../architecture/agent-custody-submission.md).
A separate custody login can checkpoint only an exact operator-bound operation,
using the pinned clinical principal and fresh clinical locks. Independent full
history verification, the protected checkpoint and external prepare stay on one
custody transaction. Original-process pending state is created only after local
commit; issue independently rechecks history/scope and consumes one retained
external marker. Restart, failed/ambiguous commit, replay, changed bindings,
revoked access and expired locks fail conservatively without refunds. No I/O
permit is returned and no transport/provider is dispatched.

The **31 new offline checks** pass in a combined **452-check** suite. Dedicated
CI passes **181 actual-login cases**, including **35 new custody cases**, the
existing 476 agent checks and all fourteen encrypted recoveries. Those recoveries
still use the owning fixture path; restricted dispatch/publication/recovery
integration and authenticated process/peer custody remain the next work.
Revision `9010fe9` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41617111433)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41617111576):
1,027 root, 2,099 API (nineteen expected skips), 72 membership, 58 client,
26 browser, 15 source UI and all eighteen MVP journeys. Catalog, transport
isolation, process containment, contracts/types/lint/build and owned cleanup pass.
The preview separately passes eighteen journeys, matched encrypted 22-table
restoration and both saved-workflow browser reopenings, with successful owned
fresh-volume/stack cleanup. No route, worker, startup or deployed image activates this
package. GCP is freshly verified TERMINATED with its 1,800-second STOP and Docker
Desktop is off; no paid build/run or source/provider call was made.

### Independent restricted receipt observation — 3 November

Prepared the [fake receipt observer](../architecture/agent-receipt-observer.md)
with a separate authenticated database login, protected default-disabled epoch
binding and a no-argument history command. It reads the entire bounded epoch,
including cases outside the clinical controller's allowlist, then compares the
shared canonical checkpoint identities against retained fake custody while the
epoch lock remains held. Runtime has no direct table access or history reset;
clinical controller cannot invoke this observer. Oversized/missing/contradictory
history, expiry and wrong identities fail closed. A successful observation returns
no ticket or execution permission.

All **67 new checks** pass: 30 offline and 37 actual-login cases. The combined
offline suite passes 421 checks; dedicated CI passes all 146 restricted-login
cases, the existing 476 agent checks and fourteen populated encrypted recoveries.
The latter still use the owner-connected execution path, rather than a restricted
submission service. Revision `499a6c7` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41612481036)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41612481048):
1,027 root, 2,068 API (eighteen expected skips), 72 membership, 58 client,
26 browser, 15 source UI and all eighteen MVP journeys. Catalog, transport
isolation, process containment, contracts/types/lint/build and owned cleanup pass.
The preview separately passes eighteen journeys, encrypted 22-table restoration
and both saved-workflow browser reopenings, with fresh-volume/stack cleanup.

The next step is a custody-controlled restricted checkpoint/issue transaction
path, followed by private publication and conservative recovery. Independent
source capture, authenticated process/secret custody and live-provider integration
remain later gates. No API, worker, executor or startup enables the new observer.
The product's synthetic MVP and tested private hosting remain complete; live agent
and customer/real-data readiness are separate unfinished milestones.

No deployed schema, roles, binding, image or source was changed. A fresh read-only
3 November check confirms GCP is TERMINATED with its existing 1,800-second STOP.
No paid build/run, Snowflake call or local Docker startup was performed.

### Restricted fake reservation and leases — 3 November

Prepared the [reservation/lease capability](../architecture/agent-controller-reservation.md)
after the restricted capture step. A protected, disabled-by-default operator scope
pins the exact login, case, fake grant, epoch, snapshot and configuration. Runtime
commands can hold approved fake allowance and claim/heartbeat an unsubmitted
operation without direct table access. Concurrent duplicates hold allowance once;
leases retain the original deadline and reject stale versions/fences. The command
path cannot submit, publish, refund, create a grant or reset cost history.

All **50 new actual restricted-login cases** pass, together with the existing
59 capture cases, 476 agent checks and fourteen populated encrypted recoveries.
The latter still use the owner-level ledger and do not establish restricted
submission/recovery integration. **27 new offline checks** pass (391 combined
offline agent/contract/controller cases). Revision `a5a0e87` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41582984895)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41582984446):
1,027 root, 2,038 API (seventeen expected skips), 72 membership, 58 client,
26 browser, 15 source UI and all eighteen MVP journeys. Catalog, transport
isolation, process containment, contracts/types/lint/build and owned cleanup pass.
The preview separately passes eighteen journeys, encrypted 22-table restoration
and both saved-workflow browser reopenings. The earlier fixture was corrected to
respect immutable approval/operation identities; no safeguard was removed.

The next step is independently authenticated receipt/admission verification and
restricted checkpoint, issue, publication and conservative recovery commands.
A caller-supplied "journal checked" flag/digest is insufficient. This reservation
package does not replace the existing owner-connected fake executor/ledger.
Independent source capture and provider/credential integration follow. Synthetic
MVP workflows and tested private hosting remain complete; live agent and
customer/real-data readiness remain separate unfinished milestones.

No deployed migration, role, binding, image or source was changed. A read-only
3 November check confirms GCP is TERMINATED with its existing 1,800-second STOP.
No paid build/run, Snowflake call or local Docker startup was performed.

### Current scope and controller capture — 3 November

The complete **synthetic MVP workflow set** is implemented: request intake and
fact correction, deterministic background assessment, human review, audit/outbox,
PDF quarantine/extraction, policy regression/approval/activation and access controls.
Private GCP hosting and the stable hostname were tested on 2 November. They stay
offline between approved windows. This is not completion of live agent integration
or customer/real-data readiness; the [scope table](#how-much-is-finished) distinguishes them.

Prepared the [principal-bound controller capture](../architecture/agent-controller-capture.md):
a database login-bound exact case allowlist/window, fresh clinical locks and
selected policy projection, with shared strict Python validation. The runtime
receives one function capability and no clinical/ledger table grants. Tests use
real restricted PostgreSQL logins on disposable CI: all **59 pass**, alongside
the existing 476 agent checks and fourteen populated encrypted recoveries.
Thirteen new offline client checks also pass. Revision `89586d4` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41576247892)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41576247912):
1,027 root, 2,011 API (sixteen expected skips), 72 membership, 58 client, 26 browser,
15 source UI and all eighteen MVP journeys. Catalog, transport isolation,
containment, contracts/types/lint/build and owned cleanup passed. The preview
separately passed all eighteen journeys, encrypted 22-table restoration and both
saved-workflow browser reopenings. Earlier superseded runs were cancelled after
correcting two test collection/name-resolution assumptions; they are not the
accepted revision.
No production role/binding or migration is installed. The existing ledger's write
methods still use their owner-level test connection; the later reservation-only
extension above does not replace that execution path.
Independent source capture, provider execution, live custody/credentials and
approved live comparison/clinical UI acceptance follow.

A new read-only check on 3 November confirms GCP is TERMINATED with its existing
1,800-second STOP backstop. No new paid build/run, Snowflake call or local Docker
startup was performed. Existing deployed images and data are unchanged.

### Default-closed fake admission and old-backup quarantine — 2 November

Implemented the [fake admission gate](../architecture/agent-admission-quarantine.md).
Migration `0005_agent_admission` creates an immutable fake epoch anchor without a
default row. Ordinary ledger construction cannot admit work. Explicit disposable
provisioning binds an empty ledger to a separate private SQLite test journal;
missing, changed or closed custody denies admission. Exact checkpoint history and
single-use issue markers persist before fake child I/O; restart never reconstructs
permission. Cross-store commit failures retain uncertainty and have no reset path. Expired
reservations also keep allowance when independent history cannot be verified;
a stale backup is not evidence that no attempt occurred.

Added 27 offline journal checks, 22 PostgreSQL gate cases and four encrypted
restore cases whose backups precede a later checkpoint/issue/publication/quarantine.
The original ten populated recoveries now include all 22 tables. Actual-child
checks also require the independently committed issue marker before startup.
Revision `93abcdd` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41459570300)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41459570298).
The dedicated job passed **476 agent checks** and **all fourteen populated encrypted
recoveries**. Full CI passed **1,027 root**, **1,998 API** (fifteen expected skips),
72 membership, 58 client, 26 browser, 15 source UI and all eighteen MVP journeys;
catalog, transport isolation/owned cleanup, contracts/types/lint/build and process
containment also passed. The private preview separately passed all eighteen
journeys, encrypted **22-table recovery** and both saved-workflow browser reopenings.
A final recovery review added refusal to release expired reservation allowance
when history is unverified; that fix is included in the accepted revision.
Earlier superseded full runs were cancelled and are not the accepted revision.

The controller still has an owner-level test connection. Next restrict its database
commands and accounting permissions, then finish independent source capture and
the bounded provider adapter. The SQLite adapter is fake-only; live independent
receipt custody, secrets and reviewed reconciliation remain unconfigured. No route,
worker or service activates this seam. No GCP build/start, Snowflake usage or local
Docker startup was performed; the old deployed images/schema remain unchanged.

### Inactive fake executor and transport isolation — 2 November

Implemented a [bounded fake process executor](../architecture/agent-executor-boundary.md)
with **56 offline protocol/process tests** and **13 additional PostgreSQL tests**.
The durable submission checkpoint commits before child startup. Exact request,
attempt/submission IDs, mapping/configuration pins and the effective lease are
bound across IPC; returned candidates still pass fresh clinical scope and rule
validation before private storage. No human review/final amount is changed.
Child crashes, timeout, bad framing and excessive output retain uncertain
allowance and cannot obtain another coordinator submission.

The stdlib-only fake image has no database/provider SDK, network or database
credential in its disposable container test. Separate numeric identities and
exact read-only dummy mounts deny access to the other component's identity;
read-only root, dropped capabilities and resource/namespace limits are inspected.
All invocation-owned containers and the image are removed. The harness refuses
execution outside its explicit Linux CI job before contacting Docker. Ordinary
Mac checks do not start local containers. The canned fixture tests framing and
isolation, not independent source capture, actual credentials or provider parity.

The controller still uses a schema-owning test connection. Next implement narrow
controller database commands with protected accounting and fresh scope locks,
then restore quarantine/external receipt handling. Independently captured source
mapping, governed source identities, a supported bounded provider adapter and
separately approved live golden comparisons/clinical UI acceptance remain.
No API route or worker activates this fake seam; no production role or secret
was provisioned and no schema migration was added.

Revision `ad38848` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41434111010)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41434110762).
The dedicated job passed **427 checks** (146 contract, 122 mapping, 90 original
ledger, 56 process/protocol and 13 process/ledger integration), followed by all
ten populated encrypted recovery cases. The separate container job passed and
removed all owned resources. Full CI passed 1,026 root, 1,949 API (eleven expected
skips), 72 membership, 58 client, 26 browser and 15 source UI checks, plus catalog,
contracts/types/lint/build/containment and all eighteen MVP journeys. The preview
also passed all eighteen journeys, encrypted 21-table restore and both saved
workflow browser reopenings. A process-reaping observation race in the new test
was corrected before this acceptance; the bounded descendant-cleanup assertion
remains enforced. Earlier superseded runs are not the accepted revision.

A read-only GCP check confirms the VM remains TERMINATED with its 1,800-second
STOP backstop. No new GCP build/run, Snowflake call, live grant or Mac Docker
startup was performed. Existing deployed images and data remain unchanged.

### Inactive source validation and replacement protection — 2 November

Implemented the [versioned mapping validator](../architecture/agent-source-mapping.md)
and **122 offline checks**. Existing golden IDs and captured product snapshots
have separate namespaces; tenant, request, policy/rules/evidence, source capture,
registry and tool/search definition drift fail closed. Strict integer money and
explicit nulls are retained. The validation receipt grants no execution authority;
independent source capture, governed privileges and transport remain unconnected.

The fake-only ledger now has **90 PostgreSQL tests**, adding eighteen cases for
changed mapping/configuration replacements, unresolved input amendments, concurrent
admission and rechecking old reservations at the submission boundary. Completed
or uncertain work cannot be repurchased by changing a digest/grant. Only an
expired, never-submitted reservation can be replaced under a new exact fake grant.
The ten populated encrypted recovery cases also reject changed-digest attempts
against a retained published result. No schema migration or live activation was added.

Prepared the [clinical executor boundary package](../architecture/agent-executor-boundary.md):
separate controller/transport identities, database capabilities, secret custody,
restore quarantine and a concrete denial-test matrix. It is a review package;
no service, principal, credential or grant was provisioned. Next implement the
disposable database/process boundary, then independently captured source mapping
and a provider adapter with reviewed checkpoint/lookup and latency budgets.
Stale-backup reconciliation and separately approved live golden comparisons remain.

Revision `3436411` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41425980997)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41425980837).
The dedicated job passed **358 agent checks** (146 contract, 122 mapping and 90
ledger), followed by all ten populated encrypted recovery cases. Full CI passed
1,026 root checks, 1,880 API checks (eleven expected skips), 35 catalog, 72 membership,
58 client, 26 browser and 15 source UI checks, plus all eighteen MVP journeys.
The private preview separately passed 37 HTTP checks, all eighteen MVP journeys,
encrypted 21-table recovery and both saved-workflow browser reopenings. Types,
lint, build, contract drift, containment and owned cleanup also passed.
A fresh read-only GCP check confirms the VM is TERMINATED with a 1,800-second
STOP backstop and no external IPv4. No paid build/run, Snowflake call or local
Docker startup was needed; existing deployed images and retained data are unchanged.

### Populated agent recovery completed; source mapping prepared — 2 November

Revision `ac48b19` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41423257127)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41423257133).
The dedicated agent job passed 218 existing checks and **ten populated encrypted
recovery cases**. Each backup restores all 21 tables, including nonempty grant,
operation, attempt and comparison records. Stable submission IDs, private results,
allowance accounting, database guards and no-resubmission behaviour survive the
restore; valid unsubmitted work can finish once within its original deadline.
The original schema remains unchanged and temporary restored databases are removed.
See the [recovery details](../architecture/agent-run-ledger.md).

Full CI also passes 1,026 root checks, 1,740 API checks (the ten CI-only restores
are skipped here and run in their dedicated job), all 18 MVP journeys in each
workflow, and encrypted preview recovery/browser reopening on the restored volume.
Types, lint, build, contract drift, containment and owned cleanup pass.

Prepared the [source mapping review](../architecture/agent-source-mapping.md)
from repository definitions: legacy and product request/policy IDs, policy
versions, evidence hashes, strict monetary/null handling and remaining-cover
snapshots require explicit mapping. No source transport or permissions are applied.
Next implement offline mapping fixtures and prepare the clinical execution
boundary, then review the bounded provider adapter/latency budget. Recovery from
a backup older than an actual submission needs reconciliation or quarantine
before live execution. Live golden comparison and joint human acceptance remain.

No GCP build/start, Snowflake call or operator Mac Docker start was needed.
A read-only cloud check confirms the VM remains TERMINATED with its 1,800-second
STOP backstop. Existing deployed images/data and the closed usage ledger remain
unchanged; the private hostname stays offline between approved windows.

### Named hostname tested; fake-only agent ledger implemented — 2 November

The owner approved a new 30-minute GCP window using the existing accepted images.
`cashlessiq-test.hulage.in` now reaches the owner-gated app with the correct HTTPS
origin: all **18 deployed browser journeys** and **35 direct HTTPS checks** pass.
The smoke harness now waits for role-switch sign-in navigation before making a
shared-cookie request. The public fixed-example demo remains independent. See
the [named-host receipt](gcp-named-host-2026-11-02.md); the private site is expected
to be offline between approved windows under the stop-between-tests policy.
The VM was verified TERMINATED at **14:58:06 IST**, with no external IP or
reserved addresses. This second session used about 15 observed minutes; today's
conservative recorded total is 2,780 seconds (about 46 minutes), with no open
session. DNS/token/origin configuration and the database volume are retained.

The [inactive fake-only ledger](../architecture/agent-run-ledger.md) now has four
PostgreSQL tables, owned foreign keys, stable operation identity, atomic allowance
reservation and submission checkpoints, renewable fenced leases, conservative
unknown accounting and atomic private comparison publication. Its 72 database
fault/concurrency checks and the earlier 146 contract checks pass in disposable
CI. The migration cannot admit live grants; no route/worker/provider adapter is
connected. Source/CI changes do not upgrade the existing cloud app/database.

Revision `2433424` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41419930718)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41419930694):
1,026 root checks, 1,740 API checks, the separate 218 agent checks, all browser/MVP
journeys, encrypted 21-table recovery and both saved-workflow browser reopenings.
Contract drift, types, lint, build, containment and owned cleanup pass. Agent
tables were empty in that preview run; separate populated recovery is recorded above.

For the current synthetic app, deployment and workflow acceptance are established
by the checks above and the earlier manual owner session. Further testing follows
each change. Agent integration is still a separate milestone: governed identities/
database privileges, request-policy-evidence transport, remote checkpoint/lookup
and timeout budget, stale-backup reconciliation/quarantine, explicitly approved live golden
comparisons, clinical display and joint human acceptance remain. Production and
real-data gates remain separate; a project-wide testing percentage would hide
these materially different scopes.

### Inactive agent contract and offline fault tests — 2 November

The [v1 agent comparison contract](../architecture/agent-comparison-contract.md)
now binds the selected request/policy/evidence/review versions and validates
strict monetary lines and exact owned citations against the shared rules core.
The policy payload excludes other requests' regression examples. The fake-only
lifecycle checks stale scopes, closed reviews, lost fences and deadlines;
uncertain responses block automatic second attempts in the simulation.

All 146 offline contract tests pass, including the thirty canonical examples
and full equivalence between the existing and selected-policy calculation
entry points. The existing root regression also passes (1,018 checks, three
skips), together with repository Python lint and whitespace checks.
This is not live agent parity or durable duplicate-call protection.
No agent route, live adapter, schema migration or embedded-worker wiring was
added; GCP and Snowflake execution remain inactive. Remaining work includes the
durable run-ledger/lease/cost implementation and governed source-version mapping.
The [durable-stage proposal](../architecture/agent-run-ledger-design.md) records
the operation key, durable submission checkpoint, conservative reconciliation,
publication transaction and crash/concurrency acceptance matrix. It is design
only; the next implementation uses a fake gateway and disposable PostgreSQL.

Revision `2878ff7` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41415294397)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41415294434):
1,668 API checks (one skip, two existing warnings), 1,018 root checks (three
skips), 72 membership, 35 catalog, 58 client, 26 browser, 15 source UI and all
18 MVP journeys. The owner preview separately passed all 18 journeys, restored
and matched 17 tables, then reopened the saved workflow after restart and fresh
restore. Contracts/types/lint/build, containment and cleanup passed. A fresh
GCP read confirmed the VM remains TERMINATED; no new paid build/run was opened.
The existing deployed image remains unchanged; the inactive agent contract is
source/CI preparation only.

### Stable address configured; agent integration next — 2 November

The owner signed in to Cloudflare. The dedicated `cashlessiq-private-test`
managed tunnel and proxied CNAME `cashlessiq-test.hulage.in` are saved, routing
only that hostname to the password-protected loopback gateway on port 3080.
No connector or GCP VM was started; the new hostname is not yet end-to-end tested.
The public prototype remains at `cashlessiq.hulage.in`. The selected first-level
test hostname avoids the deeper-subdomain certificate issue in the earlier
suggestion. See the [configuration and next-window handoff](stable-private-domain.md).

The deployed rules/workflows do not yet call the retained Cortex Agent. The
[integration sequence](../architecture/product-agent-integration.md) records
request/policy version mapping, governed identities, input/output validation,
uncertain paid-call handling and the current 60-second job lease versus the
legacy agent's 120-second execution budget. Offline preparation does not close
live-source gates or authorize paid execution.

Revision `aaecef5` passes [full product regression](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41389177084)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41389176994):
58 client checks, all existing API/browser/MVP checks, owner gate and encrypted
17-table recovery with both browser reopenings. DNS/TLS reach Cloudflare;
HTTP 530 is expected while its connector is inactive. The public demo still
returns 200, and a fresh read confirms the GCP VM remains TERMINATED with no
external IPv4 or reserved addresses. No new GCP image was built or paid run opened.

### First GCP test completed; VM stopped — 2 November

The owner tested the private preview and requested another engineering browser
pass. All 18 deployed checks passed in one uninterrupted 4.8-minute run, without
retries, using a 240-second overall ceiling and unchanged action/navigation
limits. This includes the long journey that needed an isolated rerun during the
initial deployment. A separate manual UI journey verified missing diagnosis and
procedure → QUERY with no calculation → reviewer information request → corrected
facts → INR 95,000 reassessment → resumed and completed review, with five audit
versions. Processor access hid clinical details and the clinical correction note.
No blocking defect was observed in these checks; this is synthetic testing,
not production or load acceptance.

All steady containers were healthy with zero restarts/OOM state. During the
additional four-minute sample, minimum estimated host available RAM was
1,041.4 MiB and swap use stayed zero. No second build, resize or local Docker
was needed. The tunnel and app were shut down, retaining the database volume.
At **09:34:46 IST**, a live read verified the VM was **TERMINATED**, with no
assigned external IPv4, no active STOP deadline and zero reserved addresses.
The preserved usage ledger records 1,901 seconds (about 32 minutes) for today,
with the session closed. Disk/image/source retention continues; the temporary
preview is offline. See the [2 November receipts](gcp-first-run-2026-11-02.md).

### GCP billing linked; build and test next — 1 November

The owner approved the first bounded cloud test: billing linkage, one build,
at most four hours of VM use and retained disk/image/source storage. Google
rejected the billing link with `Cloud billing quota exceeded`; a fresh read
confirmed billing was disabled at that checkpoint. Five other projects are linked to the only
open billing account. No build or VM was started, and Docker stayed off.
At the owner's explicit request, the agent submitted the quota-increase form
for one additional billing-linked project. Google confirmed submission and
said a reply typically takes about two business days. Google subsequently
approved the request at 17:14 IST, with up to one hour for propagation. The
agent verified the approval email. After the owner asked to check again, the
approved billing link succeeded at approximately 21:08 IST; an independent read
confirmed billing enabled on Firebase Payment. At that checkpoint no build or VM had started. Offline Compose and
package/checksum checks pass; actual cloud acceptance was still outstanding.
Keep the existing dedicated project; no additional project is needed. The [first-run handoff](gcp-first-run-2026-11-01.md) records the
approval, exact failure, submission receipt, prepared inputs and next step. Earlier statements
below that paid actions were unapproved describe their historical checkpoints.

### Policy wording uploads preserve proposals — 1 November

Uploading optional policy wording previously navigated away from the authoring
page and discarded an already-started proposal. Confirmed wording uploads now
stay on that page, update only the extraction panel and clear only the upload
controls. The proposal fields, edited clauses/rules/examples, command ID and
selected source remain mounted. A confirmed upload receives a fresh command ID
for another file; a failed or uncertain response keeps the file and original ID
for an identical retry. An unavailable progress read is reported separately from
the confirmed upload. No draft values are written to browser storage.

Requested progress reads now survive a hidden/offline pause even when the last
loaded data was complete, while retaining the two-minute observation bound.
Local types, lint and all 55 client checks pass. Revision `7940886` passes the
[private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41277424414):
37 HTTP gate checks, all 18 MVP browser journeys, encrypted recovery matching
17 tables, browser reopening after restart/fresh-volume restoration and owned
cleanup. The new real-upload journey verifies retained authoring edits, repeated
uploads, selected wording and the final saved proposal. The lost-response test
commits an identical upload through authenticated HTTP before dropping the
browser response, then confirms that retry creates no duplicate document.
[Full product regression](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41277424482)
also passes at that revision: 1,018 root checks (three skips), 1,522 API checks
(one skip, two existing warnings), 72 membership, 35 catalog, 55 client, 26
browser, 15 source UI and all 18 MVP browser journeys, plus contracts, types,
lint, build, containment and owned cleanup. The runtime bundle below is unchanged;
the next separately approved API/web image build must use `7940886` or a later
accepted revision. Docker remains off and paid GCP actions remain unapproved.
The planned 31 October date has passed; the sequence below is the
handoff for the next owner-approved testing window, not evidence of deployment.

### Daily usage accounting prepared — 29 October

The GCP handoff now includes a persistent operator usage ledger: verified start
and completed-stop receipts, cumulative allowance across restarts, India workday
boundaries and an earlier `stop_by` deadline when some of the four hours have
already been used. Unclosed sessions continue counting until STOP is observed.
Missing receipts, replaced VMs, reversed time and mixed historical/live evidence
fail without replacing prior history. This is conservative local accounting,
not a billing meter or a cloud-enforced cap. No actual VM history, Docker start
or paid action was performed. Revision `3735e6f` passes 88 focused offline
usage/instance/package/measurement tests, repository Ruff and the Compose-only
preflight. The full
[product run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40910782084)
passes 1,018 root checks (three skips), 1,522 API checks (one skip, two existing
warnings), 72 membership, 35 catalog, 51 client, 26 browser, 15 source UI and all
16 MVP browser checks, plus contracts/types/lint/build/containment and cleanup. The
[private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40910782236)
passes 37 gate checks, all 16 MVP browser journeys, encrypted recovery matching
all 17 tables, both recovery browser checks and owned cleanup.

The refreshed minimal runtime archive is
`output/gcp-preview/cashlessiq-gcp-preview-3735e6f18f93.tar.gz`, SHA-256
`5233ca09a9ba10d9e825b793caeb1a1587b3c754357593241f4b4d69b65f2cea`.
Checksum/manifest verification and a fresh temporary extraction pass the instance
checker and historical usage record/status commands. That temporary ledger was
removed; no actual cloud-usage ledger was initialized. This replaces the earlier
runtime archive for the next handoff, while application behavior remains the
accepted workflow baseline below.

### Saturday testing preparation — 29 October

The owner selected **Saturday, 31 October** for joint testing and GCP use.
Engineering continues with Docker off and cloud spending unapproved until the
specific cost/window decision. The [Saturday sequence](saturday-testing-2026-10-31.md)
covers the remaining operational acceptance without repeating earlier owner tests.

A new usability increment updates read panels for assessments, supporting PDFs,
policy regressions and policy wording without reloading forms. Pending work has
bounded foreground checks; hidden/offline tabs pause, failures stop checking and
specific jobs have inspect/retry pages. Form entries and action versions remain
mounted. New tests exercise these limits, role projections, worker completion
races and browser form preservation. Final code `1adafa8` passes both
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40906659813)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40906659753).
Acceptance includes 982 root tests (three skips), 1,522 API (one skip), 72
membership, 35 catalog, 51 client, 26 browser, 15 source UI and all 16 MVP browser
checks, plus contracts/types/lint/build/containment. The preview also passes
encrypted restore matching all 17 tables, browser reopening after restart and
fresh-volume restoration, and owned cleanup. Successful-save browser checks now
wait for document navigation, avoiding stale results during a pending save.
The status query reads only metadata and adds no SQL deprecation warnings.

The accepted runtime archive is
`output/gcp-preview/cashlessiq-gcp-preview-1adafa88fbe7.tar.gz`, SHA-256
`a744de8e39ffce1ba51207d406df81ceb9b9c56b8d56c452c4d0623a313c75de`.
Its checksum, manifest and fresh temporary extraction pass the offline checker
and sampler import. It supersedes the older engineering archive below for this
handoff; it still contains no application source, credentials or owner media.
No Docker or paid GCP resource has been started. Actual GCP access, host fitness
and off-machine backup custody remain operational checks, not completed work.

### GCP handoff checks accepted in CI — 29 October

Final engineering revision `dd459e8` passes
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40841606501)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40841606646).
Product checks include 982 root tests (three skips), 1,521 API tests (one skip),
72 membership, 35 catalog, 41 client, 26 browser, 15 source UI and 13 MVP browser
checks, plus contracts/types/lint/build and containment. The preview passes all
13 MVP journeys, encrypted fresh-volume recovery, browser reopening after
restart and restore, and owned cleanup. All 52 focused instance/measurement/
package checks also pass locally without starting Docker.

Twelve preview samples report individual container highs of database 48.2 MiB,
API 97.5 MiB, web 99.3 MiB and gateway 15.6 MiB, totaling 260.7 MiB before
rounding (the highs need not be simultaneous). The Linux **CI runner**, with
15,983.9 MiB usable RAM, reports a minimum available-memory estimate of
13,648.5 MiB and zero initial/sampled swap use. These validate host sampling;
they do not establish fitness of the proposed 2 GiB VM or capture short peaks.

The minimal runtime archive at `output/gcp-preview/cashlessiq-gcp-preview-dd459e823f93.tar.gz`
has SHA-256 `11c61c2bc61cdc0b1f79db9efc571b6f6b5ee04dde49b26d807444d073faefa5`.
Its checksum and file manifest pass, and a fresh temporary extraction runs the
offline instance check and sampler import. It includes no credentials, app
source or owner video. No local Docker or paid cloud resource was started.
The next operational milestone is the first explicitly approved four-hour GCP
test: actual host fitness, remote HTTPS, access controls, recovery and completed
VM shutdown. Billing approval and real off-machine backup custody remain open.

### Whole-host memory observation prepared — 29 October

The foreground preview sampler now has an explicit `--include-host` mode for
Linux: usable RAM, the minimum sampled `MemAvailable` estimate, initial swap
use and its sampled high, alongside the existing container observations. Missing
or malformed required counters fail rather than silently claiming evidence;
unavailable Linux counters prevent the wrapped command from starting. Browser
CI enables the mode, and the minimal runtime bundle includes it for the actual
VM. The operator guide has a bounded two-minute sample during cross-device
testing. All 51 focused measurement/instance/package checks pass locally; this
does not establish a whole-VM fit before a real approved GCP run. No local
Docker or cloud resource was started.

### Read-only GCP start/stop acceptance — 29 October

The operator now has a checker for the actual reviewed instance and its
four-hour STOP deadline, and a separate stopped-state acceptance requiring
`TERMINATED` with no assigned external IP or reserved external address in the
dedicated project. Wrong projects/sizes, longer timers, attached resource
policies, transitional/suspended states and retained external addresses fail.
Its live mode uses only fixed-project describe/list calls with prompts disabled;
offline fixtures are explicitly labelled historical and never contact GCP.
The [operator sequence](../../deploy/gcp-preview/README.md) includes both checks.
All 37 focused instance/runtime/package checks pass locally, along with Ruff and
the Compose-only preflight. No Docker daemon, cloud API, VM or paid build was
started for this work. Cumulative daily hours, disk/image retention costs and
firewall/IAM acceptance still need operator verification during an approved run.

The preceding four-hour plan at `27ade5c` passed both
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40814433252)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40814433298).
The new checker is prepared and offline-tested; no actual GCP VM is claimed.

### On-demand four-hour GCP policy — 29 October

The owner selected active testing only: finish code/builds before starting the
VM, use at most four hours total per working day, and stop early when done.
The current plan and operator sequence use a four-hour automatic STOP, with no
automatic daily start. Each restart resets that timer, so cumulative daily use
must be tracked separately. Billing linkage and provisioning still require
explicit approval; no paid resources have been started. Docker stays off on
the Mac. This supersedes the earlier eight-hour proposal recorded below.

### GCP private test handoff prepared — 29 October

A minimal runtime bundle and VM helper now connect the accepted CI revision to
the proposed first cloud run. The bundle lists and hashes only the four Compose
files, Caddy gateway, plan and runtime helpers. The helper refuses mutable image
tags and wrong-project digests, checks the private configuration and full
synthetic composition, and uses prebuilt images. The
[operator sequence](../../deploy/gcp-preview/README.md) covers the four-hour
STOP, tunnel, memory acceptance and cleanup. Local checks exercise the helper
without creating GCP resources. Billing remains disabled; the first paid test
still requires an approved spend and test window.
The earlier `f377278` bundle below used the superseded eight-hour plan; use a
new bundle from the committed four-hour plan for deployment.
The committed `f377278` bundle was extracted into a fresh temporary directory
and passed its own Compose-only runtime check. Its SHA-256 is
`343f85e93c26258da7327f938aff2570dea1a98fc26ae7a2b0a2154ddf4153c6`.
[Private owner preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40806424789)
and [product foundation CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40806424644)
both passed at that revision. This is package and disposable-CI evidence, not
an actual GCP VM or remote HTTPS acceptance.

### GCP MVP composition corrected — 28 October

The first GCP preview must include the synthetic MVP overlay as well as the
owner gateway, small-runtime and GCP image overlays. A no-cloud preflight now
checks the complete Compose configuration, exact digest placeholders, workflow
flags, loopback-only gateway and effective memory ceilings. The API/embedded
worker needs 512 MiB, making the steady container ceiling **1,408 MiB** on the
proposed 2 GiB VM. The first remote run still needs a current cost review,
explicit billing/provisioning approval and observed host-memory acceptance;
no GCP resource was started or charged by this correction.
The [private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40700195977)
passed the new preflight, full MVP browser workflow and encrypted fresh-volume
recovery at `f402286`. The separate
[product foundation run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40700195755)
passed its database, API and browser jobs at the same revision.

### Encrypted-to-volume CI integration — 28 October

The disposable owner-preview recovery now decrypts a verified GPG backup with
a separate temporary private keyring and restores the decrypted dump into its
second, empty PostgreSQL volume. Its browser check reopens the saved synthetic
workflow from that volume. The [private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40693580097)
passed the complete workflow, encrypted restore, both recovery browser checks
and owned cleanup at `c4b5fcc`. The separate
[product foundation run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40693580136)
passed its database, API and browser jobs. This remains same-runner testing,
not off-machine custody or a GCP deployment.

### Encrypted transfer preparation — 27 October

The verified synthetic backup can now be wrapped in a single private GPG file
for an owner-selected recipient key, then decrypted into a new directory with
archive-entry and manifest checks. This is an offline helper: no key was created
for the owner, no backup was uploaded, and no different-host recovery is claimed.
An ephemeral local test key encrypted and decrypted the current 17-table
synthetic backup; the recovered package passed independent verification and the
temporary key and copy were removed.
The [recovery guide](mvp-recovery-rehearsal.md) includes the exact transfer and
verification commands. The recipient key, off-machine destination and an actual
retrieval/recovery exercise remain to be chosen and performed.
The [full product CI run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40514442472)
passed at `0323f7c`, including root, database, API and browser workflow checks.

### Current backup integrity — 27 October

New synthetic MVP backups bind the verified table inventory to the exact dump
bytes with a SHA-256 digest. A standalone, Docker-free command checks a private
copied backup before it is considered for restore. The current local database
again restored and matched all 17 tables; a private copy of its new backup
passed offline verification and the owner app remained available. This detects
accidental copy damage. External encrypted custody and recovery on another host
remain unverified; no GCP or Snowflake action was taken.
The [private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40511629064)
and [full product run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40511628981)
both passed for `80fe291`.

### Current data recovery check — 26 October

The [current-MVP recovery rehearsal](mvp-recovery-rehearsal.md) now makes a
consistent private backup of the existing synthetic database, restores it into
a temporary database, and compares all table contents and schema columns.
The local owner app stays available. Disposable preview CI also exercises a
database/application restart and reopens the saved workflow in a browser. It now
restores the same backup into an independent, empty PostgreSQL volume in a
second disposable preview and reopens that workflow there too.
This is a private testing recovery check; GCP remains preparation only.
The [accepted preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40330569264)
passed all 17 table comparisons, the restart check and both fresh-browser
recovery checks. [Full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40331362155)
passed at `a64f8d1`, including 916 root, 1,521 API, 26 browser, 15 source UI
and 13 MVP browser checks. These are same-runner, synthetic recovery checks;
off-machine backup custody is still unverified.

### Current: easier synthetic testing — 26 October

Owner feedback exposed missing workflow navigation and confusing inactive-policy
intake. Those routes, role-specific links and errors are fixed. The next usability
batch at `7c1ea94` replaces JSON editing with normal controls for policy clauses,
supported rule parameters, regression examples and request fact corrections.
Failed saves retain entries in the open form; these are not durable drafts.
Policy/request lists now provide tenant-scoped search and previous/next pages.

Local verification passes 13 MVP browser, 26 existing browser, 41 client and 24
focused MVP API tests, plus types, lint, Ruff and generated contracts. The agent
also verified rejection/correction/retry in the actual app browser. See the
[current UI testing report](ui-testing-2026-10-26.md) for the evidence and limits.
The fresh [production preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40277868633)
passes all 37 gate checks and all 13 MVP browser tests on the standalone server.
The [full product run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40277868637)
also passes: 913 root, 1,521 API, 72 membership, 35 catalog, 41 client,
26 existing browser, 15 source UI and all 13 MVP browser tests, plus
contracts/types/lint/build/containment.

Local synthetic testing remains ready. GCP, billing, live data and paid gateways
remain unactivated; the owner can focus on usability rather than repeating the
technical test suite.

### Synthetic MVP workflows implemented locally — 25 October

The owner's expanded scope is now implemented for fictional private testing:
reviewer commands and immutable audit/outbox, durable assessment jobs and retries,
PDF quarantine/extraction, versioned fact correction, two-person policy approval
and activation, access administration and local reporting. See the
[workflow and recovery guide](synthetic-mvp-testing.md).

Final code `7c73d69` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40204698447):
913 root tests, 1,519 API tests, 72 membership checks, 35 database-catalog checks,
41 client tests, 26 existing browser checks, 15 source UI checks and two full MVP
browser checks, plus contracts/types/build/containment. The separate
[production preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40204698347)
passes all 37 owner-gate checks and the full MVP browser flow under constrained
container limits. Mobile review/request layouts, cached-identity revocation,
chunked request limits and transactional outbox rollback are covered.


The current localhost app uses the existing API/web images with read-only source
and locked pure Python/JavaScript dependencies. API readiness passes at migration
`0003_mvp`; the API and local worker share a 512 MiB container. Database and Redis
incarnations are unchanged. The owner-only pre-MVP backup was successfully
restored in a temporary database, migrated forward and seeded for all seven
roles, then the temporary database was removed. No second stack or heavy build
was started. Earlier local extraction failures were caused by isolated parser
imports not seeing the development dependency mount; the parser now receives
only that explicit trusted module path, with no database/auth environment.

The full synthetic eight-service source chain also
[passed physical Linux acceptance](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40201098649),
including fresh membership revocation/restore, outage denial and owned cleanup.
Operational source custody and real external gateways remain unactivated.
GCP billing, paid service use and deployment remain deferred by owner decision.

### Earlier checkpoint: local two-person testing; GCP preparation only — 25 October

Local navigation follow-up: filtered queue links now carry the bounded reference,
recommendation and page into case detail, and “Back to case queue” restores that
context. Unknown case IDs have a workspace recovery page with a queue link,
without a substitute recommendation. Existing browser journeys now check the
filtered round trip and unknown-case recovery. Local lint/types pass; all 26
browser checks passed against the refreshed local app (34.7 seconds, one worker).
The development composition now mounts only `apps/web/src` read-only, so source
edits reload without image builds. Only the existing web container was replaced
using its existing development image, with builds/pulls/dependency changes
disabled. API, database and Redis container IDs are unchanged; web remains healthy
and loopback-only. No second stack or cloud resource was started.
Implementation `8aa2511` passed
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40185775870)
and the [37-check production preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40185775770).

Local Docker already supports the current tests. The production-server preview
passed [37 HTTP checks under small limits](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40180267477),
with a final combined service snapshot of about 190 MiB, versus the current
local development web server alone at about 2.4 GiB. This is not a peak-load
measurement or a need for a large server. Full regression at `f28cb66` passed.

The owner selected a dedicated GCP project; `cashlessiq-dev-rush` is created
without billing. The [GCP review package](gcp-private-testing.md) proposes a
2 GiB e2-small VM and initial eight-hour STOP limit, not a customer platform.
The owner chose **keep local testing; GCP preparation only**. The proposed paid
eight-hour test is not authorized. Retain the prepared unbilled project and
files; do not link billing, submit cloud builds or provision cloud resources.
No VM, paid build, registry or cloud app has been deployed.

### Earlier Mac preview preparation — 25 October

The owner clarified that “go live” means a private preview for personal testing,
with engineering and human checks before a customer MVP. The existing local
synthetic workspace responds (login HTTP 200, API ready). Rushikesh confirms
that he has already tested the current app and explained it to two friends.
The general human-testing checkpoint is complete by owner report; individual
[joint checklist](owner-preview-acceptance.md) outcomes are not reported. A
repeat general walkthrough is not a prerequisite for continuing development.
An owner-only online address is not deployed. Rushikesh selected the existing
Mac first, without hosting spend. The [Mac preview package](mac-owner-preview.md)
prepares a separate built web server, owner-password gateway and internal
API/database. Its [37 HTTP checks and runtime acceptance passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40165607337)
at `536e1b5`; [full product CI also passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40165607340),
including 885 root, 1,469 backend and 26 browser tests. Actual Mac startup is
resource-deferred (pressure 2, high load, less than 2 GiB Docker headroom), and
HTTPS tunnel acceptance remains open. The checksum-verified native tunnel tool
is prepared locally; no tunnel is running. Ask before new spend/payment actions.

Synthetic owner testing can proceed before governed live-source P2 exit,
customer interviews or later reviewer-write features. Keep those scopes separate.
The revised frontend and database-resource handoff at 47341f6
[passed full CI 40163767366](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40163767366):
1,469 backend, 26 browser, 15 source UI, 870 root, 72 membership, 41 client and
35 catalog tests; lint/contracts/types/build and containment also pass. Fresh
local browser validation passed all 26 cases after an initial intermittent
24/26 run and unchanged focused rerun. Owner testing is recorded separately
from those automated checks. The local Docker-built app has not received the
new copy; no Mac rebuild/start occurred.
The 35-resource launcher handoff is tested with real journals/fake metadata;
full Linux resource admission/eight-service physical integration remains open.

The earlier full [product CI at 6cb02c1 passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161931233),
including the API/browser/source-contract checks. The previously pending
[40161796216 passed too](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161796216).

### Membership database TLS and clean shutdown accepted — 25 October

[Live Linux CI 40161796204](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161796204)
passed all four real-container cases at 4b385d0 (33.27-second test phase).
The new case uses the actual volume/initdb/bootstrap helpers and real canonical
membership factory/store on a fresh, explicit internal bridge. It proves TLS
1.3, all six fictional profiles, six cross-tenant absences, nine SQL privilege
denials, bad hostname/CA/missing-CA/password and ambient-setting denials,
plaintext rejection, unauthorized-source HBA rejection, and clean SIGINT stop
with a fresh read-only stopped-cluster/completion probe afterward.

The bridge passes the existing collision gate using real bounded Linux routes
and Docker network snapshots before creation. No host ports, external service,
real credentials or local Docker mutations are involved. This is member-DB edge
acceptance; full allocator/headroom, eight-service readiness/revocation/
containment and operational recovery/custody remain open. P2 is still open.

Negative probes now fail if a connection was accepted, even if cleanup then
fails. Assertions sit outside redacting contexts; database failure cannot become
membership absence. Same-issuer wrong-CA tests recognize a closed set of
certificate/RSA signature failures, while unrelated errors remain failures.
Only fixed stage/reason labels may appear in diagnostics. All 870 root tests
pass (three CI-only modules skipped), all 72 offline membership tests pass,
and Ruff/isolated wheel checks pass. Test probes stay outside default packaging.
The preceding [run 40161677145](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161677145)
also passed all four cases at cda2b94.

Full product CI passed fd67973 (40160954993), f0c552d (40161164066) and
6bca3a3 (40161313431) and 0979456 (40161499895). The final implementation's
[broader CI 40161796216](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161796216)
subsequently passed, as did the 6cb02c1 documentation checkpoint (40161931233).
No paid action or Snowflake query was performed. Ask before any new spend or
payment-related action. Next: Linux resource/headroom observation and the
integrated eight-service startup/readiness/shutdown batch.

**25 October execution decision:** move disposable integration work to standard
GitHub-hosted Linux CI, using synthetic inputs. The Mac is optional as a test
host; its memory-pressure gate must not block Linux image validation. See the
[CI integration sequence and spending boundary](../architecture/p2-ci-integration-plan.md).
All three preceding product CI runs, including ea18e45, passed. The new manual
helper image build/runtime smoke also
[passed on Linux](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40158980750)
at df213a7: both images built and passed restricted identity/binary checks.
Real initialization/bootstrap subsequently passed in
[run 40159814345](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40159814345)
at add3318: three cases cover successful completion, retained SQL/catalog
failures and denied repeat attempts, using fresh volumes and separate probes.
This also identified/fixed Docker's canonical CAP_CHOWN metadata spelling.
All 854 local root tests and repository Ruff checks pass (two CI modules skip
locally). Follow-up 08c8caf tightens test-frame redaction and disables cache
export; its [fresh lifecycle run passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40159947450).
Full product CI passed c1fead5 (40159627351); the broader run for 08c8caf is
still pending at this checkpoint. TLS readiness and full composition
acceptance remain pending; this CI harness is not the full allocator/recovery owner.
The owner reports adding Snowflake payment details and requires approval before
payment-related actions or new spend. No paid source access is authorized.

**23 October delivery focus:** the [next-demo and validation plan](next-demo-and-validation.md)
separates a supervised synthetic walkthrough (possible before live P2 exit) from
a public/real-data pilot. Start owner-led workflow conversations now; retain all
deployment and phase gates. The next engineering milestone is integrated
disposable container acceptance, not more unrelated security primitives.

**24 October follow-up:** DB material installation/probing now has a bounded,
journaled coordinator with separate volume authority and UID/GID 10002.
The explicit allocator now includes DB material/data volumes, with the real
resource journal tested through the material helper handoff using fake daemon
metadata. Empty DB data-directory preparation and its separate nonroot probe
are now implemented/tested offline. Nonroot initdb coordination and a separate
structural cluster probe are also implemented with offline fixtures. Actual
PostgreSQL image packaging now has an unbuilt candidate plus account/binary
preflight. Private-socket schema bootstrap and its separate structural probe
now have offline implementation/tests. Image build/inspection, physical
initialization/bootstrap, launch/readiness and
physical lifecycle acceptance remain pending; the host gate still defers Docker. Phase
estimates are unchanged.

### Bootstrap catalog gate — 24 October

Bootstrap now runs a fixed read-only catalog assertion after the schema/seed
transaction and before shutdown/completion. It requires a login-only SCRAM role
with no role memberships, CONNECT without CREATE/TEMPORARY, ops USAGE without
CREATE, no public-schema access, exactly the three expected ordinary tables
owned by postgres without RLS, and only the expected column SELECT privileges
without grant options. Missing columns, extra columns/tables and effective
PUBLIC/role grants fail closed. SQL uses a fixed pg_catalog search path and
3-second statement timeout; diagnostics remain suppressed and failures retain
ATTEMPTED. This is an admin catalog check, not a membership TLS connection or
exact seed/schema-type proof. The separate structural probe stays structural.

A dedicated PostgreSQL 16 CI service tests the valid generated bootstrap plus
24 privilege/schema mutations, plus an actual SET ROLE membership query over
all six profiles and nine permission-denied operations (SQLSTATE 42501).
All 35 live PostgreSQL cases passed in the database-catalog job of
[CI 40107013580](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40107013580)
at commit 2e9db27. The broader foundation job also passed. This uses local
admin SET ROLE, not password/TLS authentication.
Local runs skip that opt-in destructive suite;
it accepts no caller DSN and requires the dedicated GitHub Actions opt-in.
The service does not validate the unbuilt Mac helper image or physical owner.
The PostgreSQL [privilege inquiry reference](https://www.postgresql.org/docs/16/functions-info.html)
defines the effective table/column checks. Prior checkpoint CI 40103096427 passed.
Fresh local headroom remains DEFER (pressure 2, less than 2 GiB Docker headroom,
four existing containers); no local image build or PostgreSQL process was run.
All 848 local root tests and repository Ruff checks pass; the dedicated CI
integration module skips locally. The live catalog job also passed at the
preceding implementation commit 170bdb4 (25 cases before role-operation tests).
P2 remains open; image pinning, membership TLS readiness and full containment
acceptance remain pending. No deployment, paid source access or P3 activation.

## How much is finished?

The earlier 35–40% estimate described the read-only checkpoint and is no longer
current. The synthetic MVP workflow set is implemented and tested. Readiness for
real data or customers is a separate milestone; a percentage would obscure the
external approvals and validation still required.

| Phase | Finished for private synthetic testing | Still required before real operation |
| --- | --- | --- |
| P0: product direction | Approved initial scope, architecture and policy | Validate assumptions with design partners |
| P1: foundation | Frontend/API/database, seven roles, membership, contracts and CI | Deferred user interviews before customer rollout |
| P2: case/source reads | Golden case workspace and complete eight-service synthetic physical acceptance | Approved governed live sources and operational custody |
| P3: reviewer workflow | Assignment, comments, human actions, version conflicts, immutable audit and transactional outbox | Domain-owner acceptance and authorised external analytics delivery; local projection is working |
| P4: assessment jobs | Durable asynchronous rules assessment, leases, recovery, retries, dead-letter handling and validated persistence | Authorised live AI/search gateways and operational service monitoring |
| P5: ingestion/policies | Synthetic PDF extraction, input history, supported rules/clauses, regression, second-person approval, activation and rollback | Real-data storage/retention, malware scanning, OCR and customer policy validation |
| P6: migration completion | Prototype remains independently available | Parallel reconciliation and retirement after a real integration is proven |

## Earlier accepted local baseline — 25 October

- [x] Local Mac/Docker application rebuilt and verified; no separate Linux host needed.
- [x] Owner reports manual checks working and accepts the synthetic sign-in role categories.
- [x] Processor, medical officer and auditor identities are development test personas,
  not customer sign-up categories or production identity management.
- [x] Local automated checks: 26 browser, 15 fake-gateway source API/UI, 41 client,
  213 root and 1,003 backend tests; build/typecheck/lint/contracts pass.
- [x] Product CI for implementation `c6a4b03` passed:
  [run 39895921707](https://github.com/hulagerushikesh/cashlessiq/actions/runs/39895921707).
- [ ] Live-source P2 exit and public release are **not** accepted by these results.

The owner's general report is recorded as manual acceptance of the local
baseline, not an independently observed step-by-step security test report.

## Finish P2 in three coherent bundles

1. **Operational integration.** Select the actual host, encrypted state/key
   custody and unlock mechanism, health policy and durable generation authority.
   Integrate the reviewed controller with actual services and verify readiness,
   shutdown, recovery and closed delivery. Disposable test processes already
   pass; they are not actual service wiring.
2. **Governed source.** Review/approve exact tenant views and financial/clinical
   projection; provision six restricted runtime identities with custody and
   rollback. Verify base-table and foreign-tenant denials. Do not use the human
   Snowflake account as the application's runtime identity.
3. **End-to-end acceptance.** Both tenants and all roles through authenticated
   API/UI; saved/missing/unavailable states, revocation and evidence presentation;
   rerun full regression and remote CI, then review P2 exit explicitly.

These remain governed live-source exit gates. The owner's later expanded scope
authorized synthetic P3–P5 workflows while those real-source gates stay open;
their implementation does not imply a P2 production exit.

## Deployment and next decision

The private GCP app and [stable hostname](stable-private-domain.md) passed
synthetic testing on 2 November. The existing e2-small VM is stopped; local Docker
stays off. `cashlessiq-test.hulage.in` is expected to be offline between approved
windows. The public `cashlessiq.hulage.in` fixed-example demo remains independent.
The old temporary tunnel address is retired.

Since 24 December the deployed app uses revision `dc58704bbaa4` and schema
`0005_agent_admission` ([record](gcp-upgrade-2026-12-24.md)). Agent engineering in
that release and in disposable CI is inactive. Another image build or VM test needs
a concrete approval of charges/window; all previous paid windows are closed. No
larger VM is assumed necessary.

Continue offline/disposable engineering on controller commands/accounting,
independent source capture, provider transport and live custody. Then present the
exact synthetic cases, tools/configuration, credential scopes, attempts, latency
budget and expected charges for a bounded comparison and joint human test.
Customer identity/OIDC, real-data privacy/storage, operational custody and
design-partner acceptance remain separate release gates.

The owner reports adding Snowflake payment information on 25 October; account
status, balance and current resource usage have not been independently checked.
Ask before payment-related actions or new spend, including warehouse/query and
AI/serverless usage. Continued development uses synthetic fixtures without
depending on paid access. Preserve existing private recovery evidence; if
the source is unavailable, use labeled fixtures for development and report
unavailability truthfully. No bulk AI calls or credit-burning work is planned.
