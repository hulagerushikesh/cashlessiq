# CashlessIQ product delivery checklist

Last updated: 24 December 2026
Current engineering scope: **synthetic MVP workflows (M3–M5), private testing**.
Governed live-source P2 and production gates remain separate.

Current operation: the private preview was [upgraded on 24 December](gcp-upgrade-2026-12-24.md)
in one approved window and is stopped again. The first private GCP test and a
separately approved named-host test completed on 2 November.
At the close of that test, the VM was verified stopped, its ephemeral IP
released and the daily usage session closed. Retained storage remains; Docker Desktop stays off on the operator Mac. The
[1 November handoff](gcp-first-run-2026-11-01.md) retains quota/billing history;
the [operator guide](../../deploy/gcp-preview/README.md) records operating steps.
Earlier localhost, eight-hour and preparation-only entries below are historical.

### Persistent receipt namespace — 26 November

The synthetic receipt runner now opens its fixed journal under `/var/lib`, outside
temporary `/run` plans and IPC. Fresh inactive Debian host setup creates and syncs
only root/private receipt directories, records disabled storage metadata, and
refuses existing or partial storage. It creates no journal or epoch authority.
Clinical/custody units cannot access this tree. Journal provisioning also syncs
the newly created directory's parent. No migration, fallback, reset or disposal
is automatic. The installed-package CI fixture now recreates temporary receipt
runtime and requires the original journal, including an issued receipt, to reopen
with unchanged bytes. All 228 focused offline checks and changed-file Ruff pass.
At `7bb11b5`, [nine product jobs pass](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45855935241),
including Debian preparation, service supervision, installed packages, full
HTTP-to-service journeys and restricted peer/database acceptance. The older
combined-peer harness needed a fixed-path update and a bounded CI-only tmpfs;
its memory/process/network limits remain unchanged. Superseded runs were
cancelled. The unrelated foundation containment probe failed its lifecycle
scenario twice, including a failed-job-only retry. Its successful-path window
was only 50 ms. At `475099f`, the test-only window is one second and expiry cases
wait past the actual operation deadline; production code/limits are unchanged.
Ten focused offline containment checks pass, and all five actual Linux process
scenarios [pass the revised foundation step](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45857170098/job/140038460128).
Broader CI remains in progress with no failures at this checkpoint.
The [private owner preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45855935188)
also passes.
Real volume/reboot retention, reviewed journal handoff and live source/provider
integration remain open. Docker and paid resources stay off.

### Inactive host identities and units — 26 November

Fresh Debian host preparation now creates locked service identities and installs
exact reviewed static units after offline analysis, without starting or enabling
them. Existing identities, unit/drop-in/boot-link state and private runtime paths
are refused; root-owned installed inputs and the original artifact receipt must
match. Failures retain partial state; completion is recorded last. No credentials,
plans, sockets, journal or database/provider authority are created. The earlier
runtime guard also now refuses the actual plural `ciq-agent-receipts` path.
All 70 focused host-preparation/runtime/Debian checks and changed-file Ruff pass.
At `695801c`, the [Debian CI job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45851635029/job/140019216152)
passes actual fresh identities/units, repeat refusal and owned cleanup. Initial
acceptance exposed an unsupported `useradd` defaults override; it was removed
without changing account locking. Bounded code-location diagnostics retain no
exception values or command output. Superseded runs were cancelled. Previous installer CI
passed all ten jobs. The [Ubuntu package job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45851635029/job/140019216029)
and [complete installed-service journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45851635029/job/140019215880)
also pass at the corrected revision. The earlier containment failure passes in
this run; all ten jobs have now passed.
Retained receipt storage, Debian systemd execution and live
source/provider integration remain separate. Docker and paid resources stay off.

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

Release preparation now assembles both source-verified first-party wheels and all
32 Git-locked third-party wheels into one directory with a source review archive,
explicit hash-pinned requirements and disabled-activation manifest. The verifier
requires an independently reviewed manifest digest and full commit, rederives the
inventory/source/lock expectations, and rejects unexpected executable installation
paths, duplicate ZIP members, invalid records and linked or altered artifacts.
Both Ubuntu installed-service fixtures and the Debian inactive artifact fixture
now install the entire wheel set offline with hashes and no dependency resolution.
Debian exports only the public release directory for one day of CI review.
All 145 focused release/dependency/source/domain/package/Debian checks,
changed-file Ruff and workflow YAML parsing pass.
The previous committed-source workflow passed all ten jobs. At `623c43c`, the
[Debian installation/export](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45831682027/job/139949783732),
[Ubuntu package](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45831682027/job/139949783677)
and [complete service journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45831682027/job/139949783805)
all pass with their generated releases. The downloaded Debian artifact also
passes independent offline verification: 34 wheels, 37 files, 20,442,487 bytes.
The default uv build sidecar is suppressed; strict input inventory is retained.
All ten jobs in that workflow passed. This is a complete wheel set; pinned
interpreter/tool bootstrap and inactive host installation remain separate work.
No Docker, GCP or provider was started, and no owner action is needed yet.

### Pinned first-party build source — 25 November

Release preparation stages exact allowlisted Git blobs into a fresh source tree.
Both installed-runtime fixtures build and verify their API/domain wheels against
that selected commit, including the domain initializer, rather than the checkout.
Dirty, untracked and newer checkout content is excluded. Existing staging paths
are refused and partial output is retained without completion metadata. All 83
focused source/domain/package/Debian checks and changed-file Ruff pass. The prior
interpreter-pin workflow completed all nine jobs successfully; the previous
Debian-rehearsal workflow now passes all ten. At `1a3fa37`, the updated
[Debian artifact job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45645686702/job/139315963584)
passes commit-based wheel construction, installation, inactive-state verification
and cleanup. Updated Ubuntu package/service journeys also pass; all ten workflow
jobs passed.
No local Docker, cloud start or provider call was made. Complete release artifacts,
inactive host installation and Debian service acceptance remain open.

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

The [complete journey](../architecture/agent-service-journey.md#retirement-and-password-rotation-extension)
now continues each scenario through stopped-service verification, committed
clinical/custody revocation, denial on existing idle connections, explicit pool
closure and bounded session-absence checks. Dummy password rotation restores
transport/command ACLs but no approvals; fresh authentication and installed-module
denial probes check that old credentials and disabled authority stay unusable.
All product tables, private plans and retained journal bytes must stay unchanged.
Local verification passes 19 harness checks and changed-file Ruff. The corrected
[Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45387810147/job/138423238026)
passes all three scenarios, 21 service invocations and owned-resource cleanup at
`3a61eba`. The new password-denial probe exposed default localhost trust in the
disposable database; its initialization now explicitly requires SCRAM host
authentication. The complete workflow has now passed all nine jobs.
Production secret delivery/activation coordination and
reauthorization remain open. No local Docker or GCP resource was started.

### Atomic private-plan delivery — 24 November

The [synthetic delivery helper](../architecture/agent-service-plan-delivery.md)
publishes complete, synced private plans without replacing existing entries.
The service journey checks quiescence before staging; uncertain delivery retains
evidence and denies activation. All 126 focused local checks and changed-file
Ruff pass. Production credential source, rotation and retirement remain open.
The [Linux integration job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45382439775/job/138404649536)
passes three scenarios, fifteen service invocations and owned-resource cleanup
at source `f074b8f`; the broader workflow has now passed all nine jobs.
The preceding [quiescence workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45380455242)
has now completed successfully across all nine jobs at source `5622a92`.

### Stronger stopped-service evidence — 24 November

The [read-only quiescence helper](../architecture/agent-service-quiescence.md)
checks exact stopped-unit identity, pending jobs/PIDs, restart/kill policy,
recursive cgroup emptiness and stable before/after snapshots. The disposable
complete-journey supervisor uses it before private-file teardown and retains
state on uncertain evidence. Local verification passes 92 focused checks and
changed-file Ruff. The [Linux journey](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45380455242/job/138397815240)
passes all three scenarios, fifteen actual service invocations and confirmed
owned-resource cleanup at source `5622a92`.
Production activation exclusion, credential/UID retirement,
rotation and restore reauthorization remain open; no Docker/GCP startup occurred.

### Complete synthetic journey under service limits — 24 November

The [full service journey](../architecture/agent-service-journey.md) passes valid
publication and two conservative held cases through actual HTTP, restricted
PostgreSQL logins, installed claim/custody/receipt modules, a separate retained
journal UID and the bounded canned child under exact unchanged unit contents.
Trusted claim/independent-assignment staging precedes current-invocation receipt
readiness. Human review/outbox remain unchanged; explicit replay probes produce
no second attempt or comparison. Fifteen real unit invocations leave empty
cgroups/no restarts, with exact retained receipt and allowance assertions.

Accepted source `60b4d66` passes the
[new service journey job](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45358107478/job/138320934456)
and existing 25-case private-plan job; all owned services, credentials, retained
fixtures, identities, installed runtime and dummy database/tmpfs data are removed.
Local verification passes 54 focused cases, including eighteen new guards,
readiness/quiescence and actual-report acceptance checks, plus repository Ruff.
Production credential/UID lifecycle, verified quiescence, rotation/retirement,
restore reauthorization and governed source/provider work remain open.
No local Docker, GCP, live source/provider, application or deployed runtime changed.

The [full product workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45358107478)
passes all nine jobs at that source: 1,081 root checks, 2,554 API checks, 44 combined
agent/restore cases and eighteen MVP journeys; stack and owned-resource cleanup
pass. The separate private-preview workflow passes eighteen MVP journeys, both
saved-workflow restart/restore checks, encrypted recovery of all 22 tables and
preview cleanup. These are disposable CI receipts, not a new GCP deployment.

### Installed services and private plans — 24 November

The [packaged-service/private-plan suite](../architecture/agent-service-credentials.md)
connects root-owned, source-matched API/domain wheels and hash-checked locked
dependencies to the actual modules under unchanged service unit contents. All
25 Linux cases pass: 21 private-file denials, two fixed-loopback dummy password
controls and two receipt idle/stale-endpoint cases. No SQL/provider/authority
execution occurs in this job. Output is compared to fixed markers without
printing private values, and retained journal bytes stay unchanged.

All invocation-owned units/cgroups, plans, journal fixture, install and accounts
are confirmed cleaned. Local verification passes 22 new cases, fourteen existing
service cases and Ruff. The later
[complete service journey](../architecture/agent-service-journey.md) now connects
HTTP-to-result acceptance and trusted fixture readiness/launch order under these
exact units. Production credentials, UID/quiescence/restore lifecycle and governed
live-source work remain open.
No local Docker or paid resource was started; deployed code is unchanged.

Accepted source `0feb310` passes all eight jobs in
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45352266042):
1,063 root checks, 2,554 API checks, 44 combined scenarios and eighteen MVP
journeys, with successful stack and owned-resource cleanup. Private-preview CI
was not retriggered because application/preview runtime source is unchanged.

### External process resource limits — 24 November

The [manual service supervision package](../architecture/agent-service-supervision.md)
prepares resource ceilings, clean identities/environment, fixed network/path
restrictions and whole-cgroup cleanup without installation or automatic startup.
All eight disposable Linux scenarios pass, including a child in a separate
session after main SIGKILL, stop/timeout, OOM and task exhaustion. Owned services,
dummy accounts and files are removed. Local checks pass fourteen new cases,
ten existing harness cases and repository Ruff. Accepted source `07b4f9d` passes
all seven jobs in [product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45335195636):
2,554 API checks, 44 combined scenarios, eighteen MVP journeys and successful
owned stack/container/image cleanup. No preview runtime changed.

Exact packaged-module acceptance under these units, private credential delivery,
quiescence and account/restore lifecycle remain open. No GCP or local Docker
resource was started, and deployed code is unchanged.

### Bounded receipt process — 24 November

The [packaged receipt launcher](../architecture/agent-receipt-runner.md) replaces
receipt's test helper in the HTTP-to-result journeys. It opens existing private
fake-only history, checks the epoch before readiness and serves the fixed
kernel-authenticated endpoint with hard-coded lifetime/idle/connection limits.
No provisioning, journal reset, stale endpoint adoption or automatic restart is
available. All three fake process stages now have packaged entry points.

Local verification passes 217 focused tests, including 26 new cases, and Ruff.
The combined Linux suite passes all 44 scenarios, adding six conservative
restart denials and actual idle exit while preserving prepared history. CI
acceptance for `eca6b32` is green in
[product](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45326398663)
and [private preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45326398601):
2,554 API checks, eighteen MVP journeys in each workflow, saved workflows after
restart/encrypted restore and owned cleanup. Production operator supervision,
quiescence/credential lifecycle and restore reauthorization remain next, followed
by governed source/provider integration and separately approved GCP testing.
No local Docker or paid resource was started; the deployed image is unchanged.

### Bounded custody process — 24 November

The [packaged custody process](../architecture/agent-custody-runner.md) consumes
one independently assigned reserved claim through a private fixed startup plan,
original restricted login/OID pins and the fixed receipt endpoint. One original
coordinator performs verification, checkpoint/issue, fixed canned exchange and
fresh validated publication. No worker, scanner, permission creation, owner
fallback, provider call, recovery or retry is activated.

The combined actual-UID/DB/HTTP/restore suite passes all 37 cases and confirms
owned container/image cleanup. Eight added pre-attempt denials and a missing
canned file after durable issue retain allowance correctly without replay.
Local verification passes all 59 new offline checks, existing selected custody
checks and repository Ruff. Accepted code `a874285` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45321964685)
and [private-preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45321964801):
2,528 API checks, 69 client checks and eighteen MVP journeys in each workflow.
Saved workflows reopen after restart and encrypted restore; existing restricted
commands, installation/retirement, encrypted recovery and owned cleanup pass.

The deployed image remains unchanged. Bounded operator and receipt-process
supervision, quiescence/credential rotation and restore reauthorization remain
next, followed by governed Snowflake/source/provider integration and separately
approved GCP testing. The same-UID canned child is a trusted fixture, not live
provider containment. Local Docker and paid resources were not started.

### Bounded clinical claim process — 24 November

The [packaged one-shot runner](../architecture/agent-claim-runner.md) consumes
one operator-pinned intent through a private credential plan and a separately
authenticated clinical login. Fixed process/identity checks precede the command;
there is no queue loop, owner fallback, retry, submission or permission creation.
The real-UID HTTP-to-result journeys now launch this module directly. Six new
process denials cover replaced identity pins, unsafe credentials/environment,
the wrong UID and root, without consuming an intent or allowance.

Custody/supervisor/operator activation remains next, followed by governed live
source/provider integration and separately approved GCP joint testing. The
deployed image remains unchanged. Local Docker and paid resources were not used.

Accepted code `b700d89` passes
[product](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45318975136)
and [private-preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45318975106)
CI: 2,469 API checks, all 28 combined process/database/restore cases and eighteen
MVP journeys in each workflow. Existing restricted commands, installation,
encrypted recovery, saved-workflow reopening and owned cleanup pass. All 62 new
offline runner checks join 45 reservation checks in the local 107-case pass.

### App request to validated synthetic result — 23 November

The [restricted one-shot bridge](../architecture/agent-request-execution.md)
connects a saved app intent to an atomic clinical claim, explicit trusted custody
assignment and one original-custody fake execution/publication. The combined
22-case PostgreSQL/UID/peer/restore suite now includes successful HTTP result
display and invalid-money withholding, with no human-state change or retry.
Generic workers remain excluded. This does not activate a deployed executor,
live source/provider integration or new cloud resources. Bounded operator
installation/activation and governed source/provider work remain next.

Accepted code `c980ff8` passes
[product](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45219672723)
and [private-preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45219672827)
CI: 2,407 API checks, 69 client checks and eighteen MVP journeys in each workflow.
All 23 new restricted claim cases pass; the combined peer/execution/restore job
passes all 22 cases. Installation/retirement, encrypted recovery, saved-workflow
reopening and owned stack cleanup also pass. No local Docker or paid GCP action
was performed for this batch.

### App comparison request queue — 23 November

The [request-intent workflow](../architecture/agent-request-intent.md) adds a
medical-officer action for assigned current reviews. Duplicate commands and
simultaneous requests share one held job; changed versions conflict. The app
clearly shows that the dedicated executor is inactive. Generic job claim,
completion, retry and job pages exclude agent intent. Saving consumes no
allowance and leaves human decisions unchanged. Dedicated restricted dispatch
and live source/provider integration remain next; the deployment is unchanged.

Accepted code `7f79a94` passes
[product](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45181407995)
and [private-preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45181407884)
CI: 2,388 API checks, 69 client checks, eighteen MVP journeys in each workflow,
22-table encrypted restore, saved-workflow reopenings and owned stack cleanup.
The peer image-build timeout passed on a single unchanged-code job rerun.

### App-facing synthetic comparison view — 23 November

The [read-only clinical agent panel](../architecture/agent-result-view.md) now
shows existing synthetic status/comparisons on request and reviewer screens.
The medical-only endpoint rechecks owned current facts, policy approval,
assignment and review versions, revalidates money/evidence and withholds stale
results. Other roles cannot read private comparisons; refresh cannot start or
retry execution or alter allowance. Synthetic execution/job wiring and governed
live source/provider integration remain next. The cloud deployment is unchanged.
Accepted code `63b3c71` passes
[product](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45178031035)
and [private-preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/45178030888)
CI, including 2,358 API checks, 66 client checks, eighteen MVP journeys in both
workflows, matched encrypted 22-table restoration and successful owned cleanup.

### Combined encrypted agent restore — 23 November

The [restored-peer checkpoint](../architecture/agent-receipt-peer.md#combined-encrypted-restore--23-november)
passes twenty combined scenarios at `e51fbc1`, including nine encrypted restores
using the original separate-UID receipt history and actual restricted runtime
children. An older backup cannot erase later execution evidence, replay work or
release uncertain allowance. Human workflows and the source manifest match;
owned process/database/container/image cleanup succeeds. Related offline checks
pass 213 cases with two guarded skips. Production custody/secret delivery and
live source/provider plus app job/status/comparison integration remain open.
No deployed migration, provider call, paid service or local Docker was started.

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
See the [short engineering overview](engineering-overview-2026-11-03.md) for
completed capabilities and the remaining product milestones.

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

### Restricted fake reservations and unsubmitted leases — 3 November

Prepared the [restricted reservation/lease package](../architecture/agent-controller-reservation.md).
It binds exact operator-staged fake scope to the authenticated login and exposes
only fake allowance holds and reserved-only claim/heartbeat commands. The runtime
has no direct table access, grant creation, attempt/publication or refund/reset
command. Duplicate/concurrent requests hold allowance once; original deadlines,
fresh scope, version/fence checks and mapping replacement guards remain enforced.
The scope defaults disabled; no deployed operator or runtime authority is provisioned.

All 50 new actual-login cases and 27 offline checks pass. The dedicated job also
passes the existing 59 capture cases, 476 agent checks and fourteen encrypted
recovery cases. The latter still exercise the owning ledger connection; restricted
admission/checkpoint/publication/recovery integration is not claimed. Revision
`a5a0e87` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41582984895)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41582984446).
Full regression passes 1,027 root, 2,038 API (seventeen expected skips),
72 membership, 58 client, 26 browser, 15 source UI and all eighteen MVP journeys.
Catalog, transport isolation, containment, contracts/types/lint/build and owned
cleanup pass. Preview separately passes eighteen journeys, encrypted 22-table
restoration and both saved-workflow browser reopenings. Initial fixtures were
corrected to create new immutable approvals/historical rows; no trigger was
disabled. The superseded product run was cancelled and cleaned up.

Next implement independently authenticated receipt verification that cannot be
bypassed by invoking runtime SQL directly, then the remaining restricted execution
commands. A local epoch match alone cannot detect a same-epoch stale restore.
Live source/provider integration and reviewed production custody remain later
gates. No deployed images/schema/identity changed. GCP remains TERMINATED with
the existing 1,800-second STOP; no paid build/run, local Docker or source call.

### Controller capture and current scope — 3 November

Prepared the [principal-bound database capture](../architecture/agent-controller-capture.md)
and actual restricted-login CI suite. It permits only a bound owned case read
under fresh clinical locks; no ledger writes, workflow writes or provider
permission. All 59 actual-login cases and thirteen offline client checks pass;
revision `89586d4` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41576247892)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41576247912).
Full regression includes 1,027 root, 2,011 API (sixteen expected skips), 72 membership,
58 client, 26 browser, 15 source UI and all eighteen MVP journeys. The existing
476 agent checks and fourteen populated encrypted recoveries pass. Preview
acceptance includes eighteen journeys, 22-table encrypted restoration and both
saved-workflow browser reopenings; owned cleanup passed. The owner-level fake
ledger still needs restricted commands/accounting. Independent source capture,
live transport/custody and approved comparison follow.

The synthetic MVP workflows and private hostname testing are complete; live
agent integration and customer/real-data readiness are separate unfinished
milestones. See the [current scope table](delivery-status.md#how-much-is-finished).
The 23 October scoreboard/percentage below is historical and superseded.
A 3 November read-only check confirms GCP remains TERMINATED; no local Docker,
paid build/run or Snowflake execution was started.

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

### Named-host acceptance and inactive fake-only ledger — 2 November

The stable private hostname has now passed all 18 deployed browser journeys and
35 direct HTTPS owner-gate/origin/cookie/role/cache checks on the existing images.
The owner approved at most 30 minutes; the VM's automatic STOP was shortened to
1,800 seconds. No new build, larger VM or local Docker was needed. The named
connector is manual-only and keeps its token in a root-private systemd credential.
The public demo remains independent. See the
[run and shutdown receipt](gcp-named-host-2026-11-02.md).

Implemented the [fake-only durable ledger](../architecture/agent-run-ledger.md)
and migration `0004_agent_ledger`, with 72 database tests for concurrent duplicate
commands, allowance accounting, crash checkpoints, fencing/lease expiry,
revocation/stale reviews, retained receipts and transactional private comparison
storage. The 146 offline contract tests remain green. Live grants are forbidden
by the schema and no API/worker/transport activates the stage. Readiness and new
backup manifests advance with the migration, while historical backup package
verification remains supported. Existing cloud images/data are unchanged.

Next prepare/review the governed source mapping, clinical execution privileges,
provider checkpoint/lookup and latency budget, plus stale-backup reconciliation.
The later populated recovery acceptance above supersedes that earlier open item.
Only then plan a separately approved live golden comparison and human UI
acceptance. An inactive fake stage does not establish actual Cortex parity.

Accepted source revision `2433424` passes
[product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41419930718)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41419930694):
1,026 root, 1,740 API, 72 membership, 35 catalog, 58 client, 26 browser,
15 source UI and 18 MVP checks, plus the separate 218 agent checks. Preview
recovery matched 21 tables and reopened the saved workflow after restart and
fresh-volume restore; its agent tables were empty. The live named-host window
closed with TERMINATED/no external IP/reservations at 14:58:06 IST. The ledger
retains 2,780 seconds of today's observed use with no open session. The private
hostname is offline again by design; the public demo remains HTTP 200.

### Inactive agent contract and fault simulation — 2 November

Implemented the [versioned internal comparison contract](../architecture/agent-comparison-contract.md),
minimal immutable request/policy snapshots and fake-stage lifecycle. All 146
offline tests pass: thirty golden examples with full calculation equivalence,
binding/revocation/final-review fences, strict per-line and total money,
owned/versioned citation matching, bad responses, QUERY/REFER null semantics,
uncertain completion, automatic second-call denial and deadline/fence failures.
Policy payloads exclude other members' regression examples. The stage remains
outside routes and the MVP worker; no Snowflake or paid runtime was activated.
The existing root suite passes (1,018 checks, three skips), as do Python lint
and whitespace checks.
Durable run uniqueness/checkpoints, real lease renewal, cost approval and
source/tool identity/version mapping remain open before any live adapter.
The [durable-stage proposal](../architecture/agent-run-ledger-design.md) now
specifies operation uniqueness, submission checkpoints, reconciliation,
publication fences and the crash/concurrency matrix for the next fake-only
database implementation. No ledger migration or live executor is applied.

Accepted engineering revision `2878ff7`: [product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41415294397)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41415294434)
both pass. Product checks include 1,668 API (one skip, two existing warnings),
1,018 root (three skips), 72 membership, 35 catalog, 58 client, 26 browser,
15 source UI and 18 MVP journeys, plus contracts/types/lint/build and containment.
Preview passed 18 journeys and encrypted 17-table recovery with both saved-review
browser reopenings. Owned cleanup passed. The VM remains TERMINATED on a fresh
read; no new paid image build/runtime or local Docker was started.

### Stable private address and intelligence handoff — 2 November

Cloudflare's owner-authenticated dashboard confirmed the full-setup Free
`hulage.in` zone. A dedicated managed tunnel and proxied CNAME now route
`cashlessiq-test.hulage.in` to the existing owner gateway at `127.0.0.1:3080`.
The connector remains inactive and GCP remains stopped; no paid add-on was
purchased. The [stable-domain handoff](stable-private-domain.md) contains the
saved route, private token custody, bounded manual service template and next
approved-window checks. The browser harness permits this one exact custom
hostname with the existing double opt-in and password-file requirements.

The [agent integration sequence](../architecture/product-agent-integration.md)
distinguishes tested deterministic workflows from pending Cortex integration.
It records the PostgreSQL/Snowflake request and policy-version gap, current
lease/agent timeout mismatch and duplicate-cost concerns before any live calls.
The root README now reflects completed private GCP testing and the remaining
intelligence boundary instead of the historical preparation-only state.

Revision `aaecef5` passes [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41389177084)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41389176994),
including all 58 client checks, existing API/browser/MVP suites and 17-table
encrypted recovery with browser reopening after restart and on a fresh restore.
The new hostname's HTTPS request reaches Cloudflare with expected offline 530;
the public demo remains 200. Its live app/origin/gate checks await the next
separately approved VM window. Existing app image digests remain unchanged.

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

### Policy wording upload continuity — 1 November

Optional wording uploads no longer reload the policy authoring page and discard
the proposal. Confirmed uploads clear only their own file/confirmation controls,
rotate only their own command ID and request a bounded extraction update. The
proposal, selected source and authoring edits remain mounted. Uncertain upload
responses retain the file and command ID for an identical retry. Requested reads
also resume after hidden/offline pauses when previously loaded data was complete.
All 55 local client checks, types and lint pass. Revision `7940886` passes the
[private preview run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41277424414):
37 HTTP checks, all 18 MVP browser journeys, encrypted 17-table recovery,
browser reopening after restart/fresh-volume restoration and owned cleanup.
The real-upload journey and committed-upload/lost-response/idempotent-retry
scenario both pass. The
[full product run](https://github.com/hulagerushikesh/cashlessiq/actions/runs/41277424482)
also passes at that revision: 1,018 root checks (three skips), 1,522 API (one skip,
two existing warnings), 72 membership, 35 catalog, 55 client, 26 browser, 15 source
UI and all 18 MVP journeys, plus contracts/types/lint/build/containment and cleanup.
Docker stays off and no paid cloud action is authorized. The earlier Saturday
date is historical; the prepared sequence applies to the next approved window.

### Daily usage accounting accepted — 29 October

The preview handoff adds persistent operator receipts for starts/completed stops
and cumulative four-hour usage across restarts in Asia/Kolkata. The report gives
the remaining allowance and earlier stop deadline, while unclosed sessions keep
counting. Missing STOP receipts and replaced/mixed-evidence histories fail without
resetting prior usage. It is an operator aid, not cloud-enforced daily limits or
a bill estimate. The operator guide and Saturday sequence include the commands;
no Docker or paid GCP action was started. Revision `3735e6f` passes both
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40910782084)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40910782236):
1,018 root checks, 1,522 API checks, all 16 MVP browser journeys, encrypted
17-table recovery, browser reopening after restart/fresh-volume restore and
owned cleanup, plus the existing contracts/types/lint/build/containment checks.
All 88 focused local checks pass. The refreshed archive's checksum and fresh
temporary extraction pass the checker and historical usage CLI; the temporary
ledger was removed. The delivery dashboard records its exact checksum.

### Saturday build preparation accepted — 29 October

The owner will test on Saturday, 31 October. Revision `1adafa8` adds bounded
progress updates for request assessments, supporting PDFs, policy regressions
and policy wording while keeping forms and action versions mounted. Specific
background jobs have inspect/retry pages; metadata reads avoid full job payloads
and deprecated SQL. Successful-save browser checks wait for navigation before
looking for a new assessment.

Both [full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40906659813)
and [private preview CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40906659753)
pass. This includes all 16 MVP browser checks, 51 client checks, 1,522 API checks,
encrypted 17-table recovery, browser reopening after restart/fresh-volume
restore and owned cleanup. The [Saturday handoff](saturday-testing-2026-10-31.md)
records the archive checksum, verification and remaining actual-host acceptance.
No Docker or paid cloud resource was started. GCP remains preparation only until
explicit approval of the spend and testing window.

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

**25 October scope expansion:** the owner explicitly selected full MVP workflows,
including reviewer actions, background jobs, uploads and policy management, before
GCP deployment and joint testing. Continue that synthetic implementation while
keeping governed live-source/production activation gates separate. GCP remains
preparation-only; no billing linkage or paid service use is authorized.

The frontend production dependency audit found `fast-uri` 3.1.8 through AJV.
The lockfile now resolves the compatible patched 3.1.9; all 41 client contract
tests pass and a fresh `npm audit --omit=dev` reports zero known vulnerabilities.
The [maintainer advisory](https://github.com/advisories/GHSA-w74x-v6f9-j3xg)
identifies 3.1.9 as patched. The local web runtime now uses a checksum-verified read-only 3.1.9 mount;
the underlying image is unchanged and fresh builds use the lockfile. This scan is not a claim of zero application risk.

This is the current-status index. The migration plan defines sequence; phase
checklists contain verification evidence. Earlier entries in those checklists
are historical checkpoints, not the latest status. Hackathon submission is done;
demo-video work is not part of this product plan.

[Short owner dashboard: completed work, remaining phases and next decision](delivery-status.md).

**Owner decision — 25 October:** keep local testing; GCP preparation only.
The owner declined the proposed paid eight-hour test. Billing linkage, cloud
builds, registry storage and VM deployment are not authorized. Keep the existing
unbilled GCP project and prepared files for a future decision; continue current
application testing locally without a second complete stack.

## Historical engineering checkpoints

The entries below retain earlier evidence and scope restrictions. The current
synthetic MVP scope and delivery summary above supersede their earlier P3–P5
status and percentage estimates; the spend restrictions still apply.

### Local review navigation refreshed — 25 October

**Engineering continuation:** full allocator/private-helper physical acceptance
now [passes on disposable Linux CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40187526295)
at `f9807d7`: 18 internal networks, 17 volumes, eight material bundles, seven state
stores and database material/data/initdb/bootstrap through 19 helper pairs;
exact owned teardown and reopened journal checked. The shared module/type and
private-frame handoff defects are fixed. All 913 root tests and 198 focused API
tests pass locally (the physical test skips outside its dedicated runner).
This is the earlier allocator checkpoint. The complete physical chain now passes
as recorded above; governed source and operational custody remain open. See the [integration evidence](../architecture/p2-ci-integration-plan.md).

Filtered queue → case → queue navigation now retains the reference,
recommendation and page. Unknown case IDs show a recovery link without a
substitute record. Implementation `8aa2511` passed
[full product CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40185775870)
and the [37-check production preview](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40185775770).
The existing local development web container was then refreshed without an image
build or pull, using a read-only mount of `apps/web/src`. Its API, database and
Redis container IDs are unchanged, and all 26 browser checks passed locally in
34.7 seconds with one worker. These source changes are visible on localhost;
dependencies/build configuration still require rebuilds. No duplicate stack,
cloud deployment or new spend. P2's governed-source/integration exits remain open.

### Two-person runtime verified; dedicated GCP target prepared — 25 October

The owner clarified that this is private development/testing before an MVP,
with hardly two testers. Local Docker is sufficient for current testing; a
second local app/database stack is unnecessary. A read-only snapshot found the
current development web server at about 2.4 GiB versus API 82 MiB, PostgreSQL
38 MiB and Redis 10 MiB. This is not evidence that the application needs a large
server; the development compiler and a duplicate stack drove the local concern.

The built preview at `f28cb66` passed [37 HTTP checks under explicit small-runtime limits](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40180267477).
Final observed usage: web 74.13 MiB, API 73.82 MiB, PostgreSQL 30.03 MiB and
gateway 11.53 MiB — about 190 MiB combined. These are post-check snapshots,
not peak-load measurements. Steady container ceilings total 1,152 MiB; builds
remain separate. [Full product regression 40180267473 passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40180267473).
The first bounded run found a Compose JSON string/number mismatch in the
configuration assertion; it was corrected without changing the resource limits.

The owner chose a dedicated GCP project. `cashlessiq-dev-rush` now exists as
CashlessIQ Private Test, and billing was independently confirmed disabled. The
CLI default Atlas RAG project was not changed. [The reviewable GCP plan](gcp-private-testing.md)
proposes one e2-small/2 GiB VM, 20 GiB standard disk, private app/backend and
an initial eight-hour automatic STOP. Full-month base estimate is about
US$16.68 before variable usage/tax; the initial eight-hour VM/IPv4 estimate is
about US$0.18 plus build/storage. Financial approval is still required before
billing linkage, remote builds, image storage or VM provisioning. No paid
resources, Snowflake queries or customer activation were performed.

### Mac owner-preview package accepted in CI — 25 October

Rushikesh chose the existing Mac first, without hosting spend. The separate
[owner-preview package](mac-owner-preview.md) now builds a non-root Next.js
standalone server, requires an owner password on every gateway route and keeps
web/API/database ports unpublished. Only the gateway publishes 127.0.0.1:3080;
backend services stay on an internal network. Independent generated secrets and
a separate database volume preserve the existing localhost:3000 app.

Implementation `536e1b5` passed both [private-preview CI 40165607337](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40165607337)
and [full product CI 40165607340](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40165607340).
The preview run passed **37 HTTP checks** covering anonymous/wrong-password
rejection, protected built assets, all three roles, origin rejection, Secure
session-cookie headers, logout and published-port restrictions. Non-root
runtime and absence of web source files in the standalone image also passed.
Full regression: **885 root tests** (three CI skips), 72 membership, 41 client,
1,469 backend, 26 browser, 15 source UI and 35 catalog cases; lint, types,
contracts, build and supervisor containment passed. All 15 new local preview
policy tests, web lint and TypeScript checks passed as well.

CI caught and fixed Caddy executable capability compatibility, gateway entry
network publication and private response headers on authentication errors.
The successful final run includes those fixes and confirmed disposable cleanup.
These HTTP checks use an explicit HTTPS origin through a loopback gateway;
they do not prove end-to-end browser TLS or a live online address.

Actual Mac startup remains deferred by a fresh read-only resource check:
pressure 2, one-minute load 12.18 on eight CPUs and approximately 1.29 GiB
Docker memory headroom (below the required 2 GiB). No Mac containers were
created, rebuilt, stopped or changed. Existing login still returns 200 and API
readiness is ready. No Snowflake query, purchase, payment action or remote
exposure occurred. The next delivery check is admitted Mac startup followed by
the authenticated HTTPS tunnel, exact origin, remote denial and stop checks.
This does not close the separate governed-source/eight-service P2 gates.

### Private owner preview before a customer MVP — 25 October

The next integration handoff is repaired offline: explicit database mode accepts
the fully observed 35-resource allocator journal instead of expecting the older
33-resource batch. It refuses absent/header-only authority or a mismatched batch
and rechecks both database volume identities/options before app creation. All
180 focused launcher/resource/journal/controller/engine tests pass (11 new cases),
with Ruff/format checks. These use real private journals and fake Docker metadata;
full Linux headroom and physical eight-service lifecycle acceptance remain open.
The full implementation at 47341f6 subsequently
[passed product CI 40163767366](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40163767366):
870 root (three CI skips), 72 membership, 41 client, 1,469 backend, 26 browser,
15 source UI and 35 catalog tests, plus lint/contracts/types/build/containment.
The owner-preview copy at 59f42d8 also passed its full run (40163582801).

“Go live” now explicitly means personal owner testing, with engineering and human
acceptance before a customer MVP. The [joint checklist](owner-preview-acceptance.md)
records the test scope and expected screens. Rushikesh now confirms he has
already tested the current app and explained its state to two friends. The
general local human-testing checkpoint is complete by owner report; per-row
results and independent feedback from the friends are not reported. Do not
require a repeat general walkthrough before continuing development. Local login
returns 200 and the API is ready. Owner-only online hosting/access remains to be
configured; no paid action or deployment occurred. This synthetic preview does
not require closing the separate governed-source or later reviewer-write gates.
Full [product CI 40161931233 at 6cb02c1 passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40161931233);
the formerly pending 40161796216 and 40161676816 also passed.

The engineering walkthrough exposed stale overview/sign-in descriptions. The current
web source describes the working read-only alpha, links directly to its state
preview and describes role-specific clinical visibility. Local browser checks
passed 24/26 initially; the two intermittent sign-out/mobile-navigation cases
passed unchanged on a focused rerun (2/2, 6.6 seconds). A subsequent complete run
passed all 26 cases in 33.8 seconds. Web lint and TypeScript pass.
The local Docker-built app has not been rebuilt for the copy change;
changed-source CI acceptance is recorded separately when available. No human
acceptance is inferred from these checks.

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

### Real database helper acceptance on Linux — 25 October

The [manual image/lifecycle run 40159814345](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40159814345)
passed all three real-container cases at add3318 (59-second job). Fresh named
volumes now exercise actual material install/read-back, UID/GID 10002 data
preparation/probe, PostgreSQL 16 initdb/structural probe and private-socket
schema/grant/catalog bootstrap. Valid completion is independently read back;
SQL and catalog failures retain ATTEMPTED. Fresh containers deny repeat initdb
and bootstrap, preserving the completed/failed marker and stopped cluster.

Live Docker inspection exposed canonical CAP_CHOWN spelling. The shared helper
coordinator accepts only that exact alias for the existing CHOWN singleton;
six regression cases reject privilege expansion or ambiguous capability values.
All 854 local root tests pass, with two CI-only modules skipped; repository Ruff
checks pass. Follow-up 08c8caf redacts request-frame repr/tracebacks and disables
uv cache export; [run 40159947450](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40159947450)
also passed all three real-container cases. Full product CI passed c1fead5
(40159627351); the broader run for 08c8caf is still pending at this checkpoint.

The CI harness checks exact images, users, mounts, network-none, capability and
resource settings plus stopped exit state. It removes only its own acknowledged
labeled CI resources. It is not full journal/allocator recovery acceptance.
Membership TLS, Linux full-allocator observations and integrated eight-service
readiness/containment remain open. No Mac Docker mutation or paid access.

### Linux CI alternative and spending boundary — 25 October

The owner requested an alternative to repeated Mac memory-pressure deferrals.
Use standard GitHub-hosted Linux CI for disposable synthetic integration;
Mac execution is optional and operational hosting remains a separate decision.
The public repository qualifies for free standard runner compute under GitHub's
documented terms. The [concrete sequence](../architecture/p2-ci-integration-plan.md)
started with a new manual, time-bounded cluster/bootstrap image smoke;
[run 40158980750 passed](https://github.com/hulagerushikesh/cashlessiq/actions/runs/40158980750)
at df213a7 on Ubuntu 24.04 in 27 seconds. Both image recipes built and passed
configuration plus restricted account/binary runtime checks against exact IDs.
That initial run was image smoke only; real initialization/bootstrap evidence
is recorded in the newer checkpoint above. TLS/full composition remain open.
No larger runner, paid host, artifact upload or registry push
is introduced by that workflow. Linux route/headroom collectors and full
container lifecycle/TLS acceptance still need implementation.

All preceding product CI runs passed (40107078653, 40107013580, 40106920950).
The owner reports adding Snowflake payment details; ask before payment-related
actions or new spend. Account status and usage have not been independently
checked. This decision does not authorize paid queries or alter P2 exit gates.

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

### Private-socket schema bootstrap — 24 October

Added an explicit one-shot bootstrap helper and journaled two-container
bootstrap/structural-probe coordinator. It requires the initialized cluster and
verified material, durably records an exclusive ATTEMPTED marker inside PGDATA,
then starts the owned PostgreSQL process with TCP listeners disabled. A new
0700 Unix-socket directory lives inside the writable data volume; the helper
root filesystem stays read-only and container networking stays `none`.

A bounded read-only `SELECT 1` connection probe may retry connection failures.
Database creation and the generated schema/grant/seed transaction run once via
psql stdin with `--no-psqlrc`, `--no-password` and `ON_ERROR_STOP=1`; no credentials
or SQL diagnostics are emitted. The generated material supplies the fixed local
admin HBA rule. This private admin probe is not membership TLS/grant acceptance.
The owned supervisor must exit zero after SIGINT fast shutdown before a
BOOTSTRAPPED completion marker can be written. Failed SQL/startup/shutdown and
partial markers remain ineligible for retry; forced shutdown retains failure.
The outer owner still owes invocation-wide watchdog and container containment.
See the PostgreSQL 16 [psql](https://www.postgresql.org/docs/16/app-psql.html),
[connection](https://www.postgresql.org/docs/16/runtime-config-connection.html)
and [shutdown](https://www.postgresql.org/docs/16/server-shutdown.html) references.

The separate read-only probe checks material, cluster structure and the exact
completion marker; it does not inspect live catalogs or independently prove
SQL/grant correctness. A bootstrap image wrapper requires an explicit built
cluster base and inherits its nonroot runtime. Neither image has been built or
pinned locally. The preceding runtime checkpoint passed CI (40100083540).
Fresh host preflight remains DEFER (pressure 2, load 4.97, less than 2 GiB Docker
headroom, four existing containers); no PostgreSQL/container process was run.

Offline tests cover marker retention/tampering, no duplicate bootstrap, private
SQL transport, startup/SQL/shutdown failures, read-only probe retry limits and
the shared coordinator's daemon uncertainty matrix. All 847 root tests passed;
Ruff and `git diff --check` passed. Physical image acceptance,
actual SQL/catalog validation, service startup, membership TLS/grant readiness
and integrated lifecycle acceptance remain pending.

### PostgreSQL 16 image candidate and runtime preflight — 24 October

Added `scripts/Dockerfile.database-cluster-test` with a narrowly allowlisted
build context, Python 3.11 and PGDG PostgreSQL 16 server/client packages.
The recipe disables automatic Debian cluster creation and package service
starts, requires an empty package data directory, and creates the real
`ciqdb` account at UID:GID 10002:10002. It declares no volumes, exposed ports,
healthcheck or service startup. Its default entrypoint remains the explicit
cluster helper; it is **an unbuilt candidate, not a pinned acceptance image**.
Repository/package inputs float; the physical owner must build, inspect and
pin the resulting image ID before use through the existing strict coordinator.
The package source follows the [official PGDG Debian instructions](https://www.postgresql.org/download/linux/debian/).

A closed runtime preflight runs at image build time and before cluster CLI
request parsing or volume mutation. It verifies the current OS account,
root-owned non-writable regular binaries at the fixed PostgreSQL 16 paths,
and successful major-version output for initdb, postgres and psql. Each command
has a five-second timeout, fixed environment and redacted failure diagnostics.
This establishes package/account compatibility only; it does not prove schema,
TLS, grants, readiness or process containment by the outer owner.

Both preceding commits passed CI (40080642100 and 40080314225). The fresh host
gate still returns DEFER: memory pressure level 2 and less than 2 GiB estimated
Docker headroom (load 3.66, four existing containers). No image build or database
process was attempted. Physical build/inspection, schema bootstrap, bounded
service startup, authenticated TLS/grant probes and full lifecycle acceptance
remain pending. Offline validation: all 802 root tests passed, including 13
new runtime/CLI rejection cases; Ruff and `git diff --check` passed.

### Nonroot PostgreSQL cluster initialization — 24 October

Added an explicit PostgreSQL 16 `initdb` helper using UID:GID 10002:10002,
verified DB-only material and the previously prepared empty data directory.
It durably writes an exclusive ATTEMPTED marker before spawning; any partial,
failed or interrupted attempt remains ineligible for retry/adoption. Fixed
arguments use a private password file, reject local/host authentication during
initialization, enable checksums and retain partial initdb files. The child has
a fixed environment, discarded diagnostics and a 30-second wait with owned
process-group termination on timeout; the outer owner still owes its watchdog.
[PostgreSQL 16 initdb option reference](https://www.postgresql.org/docs/16/app-initdb.html).

The separate probe checks the invocation marker, version, ownership/modes,
control-file shape, absence of a PID file and fresh material hashes. This is
**structural read-back only**, not catalog integrity, stopped-process proof,
schema/grant bootstrap or authenticated readiness. No PostgreSQL binary was run
in this checkpoint; command/process fixtures and temporary files are offline evidence.

The journaled coordinator now checks both exact volumes, mounts material
read-only in both containers, allows data writes only during initialization,
and runs both modes nonroot without added capabilities. Existing app/material/
state helper contracts retain their defaults. Unknown outcomes fence and remain
for explicit containment/review.

Validation: all 789 root tests passed; Ruff and diff checks passed. The earlier
allocation commit CI passed; the data-directory commit CI was still running
at this checkpoint.

Host gate remains DEFER (pressure 2, load 9.06); no Docker build/start or settings
change. Still owed: PostgreSQL image packaging/digest inspection, physical initdb,
closed schema/bootstrap, bounded service startup, TLS/grant probes and full
lifecycle acceptance. Product phase estimates are unchanged.

### Empty DB data directory preparation — 24 October

Added a DB-only helper that exclusively creates `pgdata` inside the allocated
data volume, sets both directories to mode 0700 / UID:GID 10002:10002, and leaves
partial failures intact. A separate nonroot, read-only probe requires exactly
that empty directory and ownership/mode contract. Existing contents, symlinks,
wrong ownership/modes, duplicate request fields and wrong CLI identities deny.
This is empty-directory preparation, **not PostgreSQL initdb or readiness**.

The bounded coordinator requires the observed data-volume resource journal,
uses separate preparation/probe containers and exact image/mount inspection,
and retains the existing one-attempt fencing/containment behavior. An offline
allocator-to-helper test covers the actual resource journal handoff. The image
recipe is a candidate, not built or digest-pinned acceptance evidence.

Validation: full root suite 741 passed; after adding the data-volume handoff
case, all 79 data-helper/resource checks passed. Ruff and diff checks pass.
These are host filesystem and fake daemon checks, not mounted Linux proof.

Host recheck: pressure 2 and one-minute load 14.70; Docker acceptance still
DEFER. No containers/settings changed. Next: pinned PostgreSQL packaging,
nonroot cluster initialization, bounded startup, TLS/grant readiness and physical
lifecycle acceptance. Phase estimates unchanged.

## Historical phase scoreboard — 23 October

Superseded by the [current scope table](delivery-status.md#how-much-is-finished).
Synthetic reviewer, job and policy workflows were subsequently implemented and
private GCP testing completed. This table preserves the earlier phase checkpoint.

| Phase | Status | Exit gate |
| --- | --- | --- |
| P0 — product direction | Complete, approved | Scope, boundaries, initial policy and synthetic pilot decisions agreed |
| P1 / M0–M1 — foundation | Engineering complete; research deferred explicitly | Local authenticated stack and CI pass; five interviews still owed before customer rollout |
| P2 / M2 — read-only workspace | **In progress** | Governed source adapter and verified queue/case/member/decision/evidence views |
| P3 / M3 — reviewer commands | Not started | Assignment, comments, concurrency, transactional audit/outbox; full synthetic review |
| P4 / M4 — asynchronous assessment | Not started | Validated assessment survives worker restart and safe retry |
| P5 / M5 — ingestion and policy management | Not started | Secure ingestion; second supported policy onboarded through approval/regression gates |
| P6 / M6 — prototype retirement | Not started | Parallel reconciliation passes; no operational dependency on Streamlit/user credentials |

### Completion estimate — reviewed 23 October

Owner-facing planning estimate: **35–40% of the full P0–P6 migration; P2 about
60%**. P0 is complete, P1 engineering is complete under the explicitly deferred
research gate, and P3–P6 have not started. As a transparent, rough phase indicator,
equal weighting gives `(100 + 100 + 60 + 0 + 0 + 0 + 0) / 7 ≈ 37%`.
Phases are not equal in effort or risk, so this is **not** an earned-effort,
time-remaining, customer-readiness or production-security percentage. Counting
historical checklist entries or passing tests would exaggerate completion.

P2's implemented local workspace/contracts, bounded operator reads and extensive
offline boundary tests explain the partial estimate. Remaining acceptance is
substantial: lifecycle/clock/custody/readiness, exact Snowflake isolation and
service identities, governed financial/clinical evidence, live authenticated
API/UI parity and final remote verification. Current backend-only increments
do not change the public website or make the disabled live route available.

## Completed foundations

- [x] Approved Indian TPA / hybrid deployment / PostgreSQL / Next.js + FastAPI direction.
- [x] Frozen canonical decision contract and 30 golden rule results.
- [x] Local web/API/PostgreSQL stack, migrations, identity and tenant membership.
- [x] Authenticated API contracts and generated TypeScript types.
- [x] Three-role synthetic queue and case UI, responsive layouts and browser tests.
- [x] API isolation/revocation tests and no-Snowflake CI for the implemented slice.
- [x] Separate source-alpha identities and immutable TPA001/TPA003 ownership scopes.
- [x] Bounded metadata/history/decision/clause inspection code; unknown scopes do no I/O.
- [x] Pure-Python saved-decision/citation and member-history validators with offline tests.
- [x] Approved inspection grants independently verified: 13 direct USAGE/SELECT grants,
  no grant option, only RUSHIKESH2001 as grantee. PUBLIC caveat remains open.

## P2 remaining work — in order

Current sequence after the 25 October membership-DB TLS acceptance:

1. Add explicit Linux resource/headroom observations and connect the reviewed
   allocator/journal to the complete eight-service disposable lifecycle. Linux
   route collection is implemented and used by the member-DB CI edge.
2. Verify the integrated readiness barrier, tenant/role behavior, revocation,
   bounded stop, uncertain outcomes and containment with the real services.
3. Approve operational host/custody separately; review governed source views,
   projections and restricted runtime identities before paid/live acceptance.
4. Complete authenticated API/UI evidence for both tenants/all roles and review
   P2 exit. P3 remains unauthorized until that exit review.

Earlier implementation checkpoints below retain their original evidence and
counts; their next-step notes are superseded by this sequence and the latest
checkpoint above.

### Explicit DB resource allocation — 24 October

`Resources(database=True)` now reserves all 35 intentions before discovery:
18 internal networks, 15 app volumes and separate DB material/data volumes.
The default remains the existing 33-object app inventory. DB names and exact
local-driver/label validation are shared with the material helper. Duplicate
inspection JSON keys, option/label/name/scope drift and unknown observations
fail closed. A lost create acknowledgement can be independently observed but
still fences the invocation; it never permits retry or further allocation.

An offline integration test now connects the real allocator journal and returned
network IDs to DB material helper installation/probing. This proves the authority
handoff with fake daemon metadata, not physical volume ownership or DB readiness.
The host recheck deferred Docker acceptance (pressure level 2, load 15.86).
No containers or host settings changed. Remaining sequence: UID/GID 10002 data
initialization, pinned PostgreSQL packaging, bounded startup and TLS/grant probes,
then full physical lifecycle/containment acceptance. P2 estimates stay unchanged.

Validation: the full root suite passed 699 cases before the final two lost-ack
cases were added; the complete 38-case resource file then passed, covering all
701 collected root cases across those runs. Ruff, formatting and whitespace
checks pass. The broad targeted API run passed 408/409: the existing blocked-stop
watchdog case lacked its callback marker. All six actor cases passed in an
isolated rerun (11.10 seconds), without changing deadlines or assertions. Host
load is a possible contributor, not a diagnosed cause; the initial failure is
retained here and no all-green broad API run is claimed.

### Journaled DB material helpers — 24 October

The inactive DB coordinator now reuses bounded engine commands and the shared
one-attempt helper lifecycle. It requires DB-specific staging bound to the
invocation/member-db topology, a separately observed exact DB material volume
and a fresh helper ledger. Both container intentions precede engine execution.
The installer is root with CHOWN only; the independent read-only probe is
UID/GID 10002 with no capabilities. Image, mount, labels, receipt and successful
exit must all match. Headroom and resource authority are rechecked before create.

Lost acknowledgements fence admission and retain UNKNOWN. Explicit containment
inspects only acknowledged exact CIDs and cannot turn an unattempted verifier
into success. No retries, name adoption, removal or database-readiness claims.
Fake daemon tests cover metadata corruption, ambiguous outcomes and wrong
volume/binding authority; the real bounded subprocess transport also runs the DB
contract against a fake CLI. No actual Docker or PostgreSQL execution occurred.

Validation: the root regression suite plus the final two constructor checks
pass (681 collected tests), as do 409 targeted API tests, repository lint and
changed-file formatting. No remote CI run is claimed. Next: allocate/journal the
DB-specific material/data resources, supply the pinned UID-10002 PostgreSQL
image and bounded launch/readiness probes, then physical unified lifecycle and
cleanup when host headroom permits. P2 and completion estimates are unchanged.

### Disposable DB volume installer and probe — 24 October

A separate inactive DB helper now converts verified host staging into bounded
private stdin, validates a canonical five-file archive before mutation, installs
only into an empty explicit directory and supports independent read-back.
The DB wire contract requires UID/GID 10002; the application contract remains
10001 and its parser rejects database frames. Traversal, links, changed bytes,
wrong archive ownership and trailing data deny before writes. Existing partial
state is retained without retry or adoption. CLI identity and target directory
are fixed; receipts contain no credentials or hashes.

The candidate helper image has an allowlisted three-file build context and no
credential generation dependency. It is not a PostgreSQL service image. The
future pinned PostgreSQL image must independently establish UID/GID 10002.
The owner still owes bounded journaled helper coordination, exact image/mount
inspection, independent probe exit, PostgreSQL startup/TLS/grants and the full
DB/controller/eight-service lifecycle. No image was built, no Docker was run,
and host filesystem tests do not prove Linux ownership or mounted acceptance.

Validation: 643 root tests and 409 targeted API tests pass, with repository
lint, changed-file formatting and whitespace checks. Nine new regressions cover
DB archive/install/read-back and CLI identity/receipt boundaries. No remote CI
run or physical Docker acceptance is claimed for this checkpoint.

### Private disposable DB staging — 24 October

The generated DB-only bundle can now be staged in a fresh owner-private host
folder, bound to an invocation fingerprint. The existing checked file path is
shared through explicit material-class contracts; application role allowlists
and archive ownership stay unchanged. Database staging requires exactly the
five server files, a private parent, exclusive creation and durable writes.
Verification checks original directory identity, exact names, ownership, modes,
single links, sizes and byte digests. Failed writes remain private and cannot
be silently retried or adopted. No secret bytes or hashes are logged.

The database contract refuses the application UID 10001 archive. This completes
host staging only: PostgreSQL image ownership, bounded volume installation,
DB/controller launch and readiness, request actors/watchdog and physical
all-eight lifecycle/removal remain pending. No Docker or source access occurred.

Validation: 634 root tests and 409 targeted API tests pass, including ten new
DB staging regressions; repository lint, changed-file formatting and whitespace
checks pass. Physical acceptance and remote CI are not claimed.

### Controller lifecycle and disposable DB preparation — 24 October

The inactive owner-side controller now joins the journaled launcher to the
existing serialized supervisor. Explicit readiness receipts must also pass
fresh exact runtime inspection; polling/admission and result completion recheck
all eight runtimes. Requests are admitted separately from transport, so the
future bounded request actor and independent watchdog remain external duties.
Validated summaries must match the original operation object and request ID;
late, duplicate, changed-runtime and closed-delivery results cannot escape.

Stop includes launcher-owned partial allocations that never returned a handle
to the supervisor. Unconfirmed request cancellation retains capacity even after
container exit; unknown journal intentions remain UNKNOWN. This is containment
of app/request work, not removal or proof that DB/controller auxiliaries stopped.
The real loopback TLS chain passes through this bridge for both tenants/all
three roles, using fake daemon observations and explicitly supplied test receipts.

Disposable DB preparation now generates matching one-hour TLS material and a
fresh restricted membership credential for the exact member-db edge. Its HBA
permits only that membership IPv4 address, and its single bootstrap transaction
creates narrow column grants plus all six synthetic identities. Only membership
receives its credential/CA; the DB leaf key, admin password and bootstrap SQL
remain in the separate in-memory server bundle. No files, DB objects, images or
containers are created by preparation. Existing explicit seed behavior is reused.

624 root and 409 targeted API tests pass, with lint and changed-file formatting. Mac memory pressure remains 2, so physical acceptance is deferred.
Next: privately install the DB bundle, wire bounded DB/controller auxiliary
launch/probes and request actors, then run the unified eight-service lifecycle
and exact cleanup once headroom permits. PostgreSQL TLS/grants, mounted ownership,
actual readiness, watchdog/exit/removal and operational custody remain unproven.
No P2 exit, completion-estimate change, normal activation, deployment or Snowflake
work is implied by these offline integration results.

### Journaled state-helper coordination — 23 October

The inactive state coordinator now reuses the material coordinator's bounded
engine, strict image/container/mount inspection, separate helper journal and
explicit containment. Both state-helper intentions precede engine work; the
initializer runs as root/CHOWN only and the independent verifier as UID 10001
with no capabilities. Only the exact observed state-volume intention can
authorize this attempt. A material-volume observation or membership role cannot.
Both helpers have no network or host mounts and use RW retained state.

Each receipt must match role/generation, followed by exact successful exit proof.
Unknown create/start, changed configuration, bad receipts, nonzero exit or lost
headroom fence the attempt without retry/adoption. Containment uses only known
full CIDs and fresh exit inspection; an unattempted/unknown verifier stays
UNKNOWN, and no resource-journal mutation, readiness or removal follows.
Shared material tests still require a read-only verifier. Real bounded actor/CLI
tests exercise both paths against fake metadata; no Docker daemon was used.

Mac pressure remains 2. Physical state/image/ownership acceptance and the unified
restricted DB/controller/eight-role lifecycle/cleanup runner remain next. This
does not close operational custody/clock-health, Snowflake isolation or live
API/UI parity. No deployment, Snowflake spend, normal activation or P3 changes;
P2 and the completion estimate remain unchanged. Prior helper commit `1997813`
and seven-state checkpoint `4634f8c` now have successful remote CI runs.

### Disposable state-volume helper candidate — 23 October

An explicit test-only helper now accepts a small closed role/generation request
for one of the seven canonical authorities. Initialization requires an empty
directory, uses the existing frozen-time fixture, and retains partial outcomes.
The separate probe checks UID/GID, private modes, exact regular single-link
files, canonical SQLite/config/authority and signed fictional health. It never
initializes or repairs state. Replay remains spent across repeated probes.

The candidate image derives from a caller-supplied, independently verified pinned
broker-test image and adds only the helper; its deny-by-default build context
excludes credentials. Initialization must run as root with only CHOWN; the
independent probe runs as UID/GID 10001. Both use the explicit state mount;
verification requires RW because health observations may persist high-water
marks. Neither receipt is service readiness or proof of a stopped container.

Thirty-three new host tests cover the helper and CLI boundary. No image was
built or volume mounted: Mac pressure remains 2. Bounded journaled state-helper
coordination, actual Linux ownership/read-back, restricted DB/controller and
eight-role lifecycle/cleanup remain next. No source flags, normal startup,
deployment, Snowflake spend or P3 changes. P2 and its estimate remain unchanged.

### Seven-state/material preflight integration — 23 October

An inactive host-side test fixture now joins all seven canonical retained guard
stores with the eight staged role bundles. Explicit initialization requires an
empty private root, creates exactly the plan's state-volume names, and uses the
existing frozen-time initializer once. Membership has no state. Failed/partial
initialization is retained; neither the same nor a new fixture may overwrite it.

Reload checks exact inventory, private directories, regular single-link files,
modes, authority/generation binding and SQLite integrity before any canonical
health observation. Health observations may persist high-water marks; this is
not a read-only filesystem probe. Missing/corrupt/swapped/latched state, wrong
generation, extra paths or changed material deny. Replay remains spent after
reload. A real launcher preflight with fake daemon metadata now requires the
combined gate and denies missing state before any container create/start.

This is host-directory/SQLite integration, not named-volume installation,
Linux UID/chown proof, operational clock health or physical eight-service
acceptance. Mac pressure remains 2. Mounted retained-state transport, restricted
DB/controller and full lifecycle/cleanup remain next. No normal startup,
Snowflake, deployment or P3; the completion estimate is unchanged.

### Explicit helper containment — 23 October

The inactive helper coordinator now has an explicit containment method using
only acknowledged full CIDs and its existing bounded inspect/stop slots. It
fences admission, rechecks exact configuration before stopping, and requires a
fresh created/exited, PID-zero observation afterward. Lost stop acknowledgements
are resolved by inspection, not assumed successful. Other known helpers still
receive containment attempts if one inspection or the journal fails; the result
stays false when durable observations or any intention are unresolved.

Containment does not certify material or erase failure: nonzero exited helpers
may be stopped but never become verified. Missing create acknowledgements remain
UNKNOWN; no name adoption, retry, removal, resource-journal change or automatic
startup follows. Twenty new offline cases cover these boundaries. Physical
Docker acceptance remains deferred at Mac pressure 2; seven retained states,
restricted DB/controller, all-eight-role lifecycle and exact cleanup remain next.
No deployment, Snowflake spend or P3. P2 remains open; completion estimate unchanged.

### Material-helper coordinator — 23 October

An inactive one-role coordinator now joins staged material, bounded private-input
transport and two independently inspected helper containers. It reserves both
intentions before engine work, refuses existing names, checks the observed named
volume and pinned helper image, and checks exact configuration before sending
input. Installer success alone cannot pass: a separate UID-10001, read-only,
capability-free verifier must return the expected receipt and independently
exit successfully. Helpers have no network or host mounts; only the installer
receives CHOWN. Failures fence and retain ambiguous outcomes for owner inspection;
there is no automatic retry, removal or daemon-exit claim.

Each role uses a dedicated helper journal under a separate private parent and
a separate bounded engine registration set; the observed resource journal is
checked but not modified. Application launcher journals/admission are unchanged.
Tests cover all eight roles with fake daemon metadata and real disposable
staging/journals, plus a real bounded subprocess/fake-CLI success and failed-exit
round trip. This is not physical mounted-file/chown proof. Mac pressure remains
2; mounted acceptance, seven retained states and full lifecycle remain next.
No normal startup, Snowflake access, public deployment or P3 is enabled.

### Private helper-input transport — 23 October

The bounded actor now accepts an explicit, at-most-2-MiB private byte body over
anonymous pipes, separate from its small control/result frames. The engine uses
that channel only for an exactly inventoried attached/interactive start of a
registered full container ID. No payload is placed in argv, environment, files
or journal. Unknown/blocked/early-exit outcomes fence admission; this does not
prove daemon-side cancellation. Real subprocess tests use synthetic bodies and
fake CLI executables only. Mounted material installation/read-back, Linux UID
transitions, seven retained states and eight-role lifecycle remain pending.
Mac memory pressure remains 2, so no Docker build/allocation was attempted.
P2 remains open; no website, Snowflake or normal runtime change.

### Bounded Mac/Docker subnet collision gate — 23 October

The disposable provisioner's collision callback now has a concrete collector:
bounded numeric Mac IPv4 routes plus full-ID Docker network/IPAM inspection,
with no ambient CLI context or credentials. It rejects overlap (including host
routes and enclosing subnets), malformed/incomplete metadata, duplicate IDs,
unbounded inventories and changes in host routes or Docker network membership
between snapshots. The default route is excluded, not other occupied networks;
there is no own-namespace exemption, automatic subnet search or allocation.
Discovered network IDs authorize only bounded metadata inspection, not container
operations or ownership. Fresh checks are required; successful results are not
cached. Snapshots are not atomic reservations: a trusted stable host/daemon is
still required during acceptance, and same-ID IPAM changes after inspection are
not excluded by these snapshots.

Offline tests compose this gate with real disposable journals: conflicts prevent
all provisioning engine calls and retain UNKNOWN intentions. A bounded read-only
check also passed on this Mac against four actual Docker networks and eighteen
proposed `10.81.*.0/29` subnets. The initial check safely denied Docker Desktop's
null IPAM on its built-in host/none networks; explicit support for null or empty
IPAM is now limited to those two non-IPAM drivers and regression-tested. No
network/container/volume was created, modified or stopped. Temporary empty CLI
configuration was removed automatically; no credential files were accessed.

Verification: **478 root tests**, **169 targeted API composition tests**, lint,
changed-file formatting and whitespace checks pass. Mac pressure remains 2, so
image builds and physical mounted-helper/eight-role acceptance remain deferred.
Next: bounded private helper input, actual mounted-material installation/readback
and retained-state integration, then auxiliary DB/controller and eight-role
lifecycle acceptance. No Snowflake spend, public deployment, normal startup
change or P3; P2 and the overall completion estimate remain unchanged.

### Disposable resource provisioning integration — 23 October

`composition_resources.py` prepares eighteen internal bridge networks and fifteen
local volumes (eight material/seven state), within the existing disposable scope.
All 33 exact names/configuration fingerprints are journaled before engine I/O.
Explicit headroom and route-collision callbacks must approve before allocation;
headroom is checked again before each create. Existing target names deny rather
than adopt. Exact independent inspection checks names/labels, network ID/subnet/
gateway/empty endpoints and volume driver/options before recording PRESENT.
A create acknowledgement alone is insufficient. Lost acknowledgements reconcile
only attempted exact names with matching metadata; uncertainty fences the batch,
retains UNKNOWN and prevents retry. No removal/prune or fallback storage exists.

The same open journal can feed the inactive launcher only after all 33 expected
resource identities are observed; partial/fenced/mismatched records deny before
engine calls. Container intentions are appended without resetting the resource
history. Tests use real private journals and fake engine/headroom/collision input,
not physical resources. The bounded transport accepts the exact provisioner
command inventory; no default CLI or normal entrypoint is activated.

The actual route-collision collector, private mounted-material helper, seven
retained stores, auxiliary DB/controller and eight-container readiness/cleanup
acceptance remain owed. No helper build, Linux UID transition, Docker mutation,
live source, website deployment or P3 occurred. Mac pressure remains 2, deferring
heavy execution; existing four product services remain untouched.
Verification: **432 root tests**, **169 targeted API composition tests**, lint,
changed-file formatting and whitespace checks pass. Prior transport commit
`a2f130b` passed remote CI ([run 39982829113](https://github.com/hulagerushikesh/cashlessiq/actions/runs/39982829113)).
P2 and the readiness estimate remain unchanged; these are integration plumbing
checks, not production isolation or physical resource acceptance.

### Bounded engine/launcher integration — 23 October

The explicit disposable transport now runs a closed Docker command inventory
through the existing owned actor/watchdog. It requires an explicit Unix endpoint,
absolute trusted executable and empty private CLI configuration, with no ambient
context, shell, credentials, retry or image pull. Time/output/exit failures latch
admission closed; independently bounded inspection/stop remain available. Returned
full container IDs can fill only predeclared final-ID command slots, not arbitrary
operations. Registration is not ownership attestation: the launcher/journal still
checks exact owner/attempt metadata before recording observations or stopping.

New tests use actual subprocesses, disposable local sockets and fake executables;
launcher tests replay fake metadata through the real process transport and private
journal. A killed create retains UNKNOWN reservations/fence; successful partial
cleanup records only the observed stopped container and leaves seven UNKNOWN.
No Docker mutation, transport-to-daemon acceptance, mounted-volume/UID transition,
network isolation or
canonical eight-container readiness is proven. Physical resource provisioning,
helper installation/read-back and full composition remain next. Mac pressure is
still 2; heavy builds were deferred and four existing product services untouched.
Verification: **416 root tests**, **165 targeted API composition tests**, whole-
repository lint, changed-source formatting and whitespace checks pass. These
results do not close P2 or increase the readiness estimate. No source/AI spend,
public deployment, P3 or operational credential change occurred.

### Journal-backed launcher lifecycle — 23 October

The inactive launcher now accepts an explicit fresh private journal. It durably
reserves all eight container names/configuration fingerprints before any engine
call, checks the writer before admission/create, and rejects reused or foreign
journals. A create acknowledgement alone cannot record ownership: an exact
name/image/attempt/owner observation is required before network attachment/start.
Ambiguous creates reconcile only against that same attempt; failed inspection
leaves UNKNOWN rather than inferring absence. Launch failure and stop close
admission and persist a fence when storage remains healthy.

Confirmed stop is recorded only after observing zero PID, stopped state and the
same full container identity. Repeated cleanup does not duplicate transitions.
Write failure still permits containment of an independently known container but
cannot report durable success. Unattempted reservations remain UNKNOWN, so even
successful containment of a partial launch does not report the whole attempt
clean. No removal, journal repair, replacement or retained-attempt adoption is
introduced. Historical no-journal callers remain model-only tests.

**18 new integration cases combine real private files with FakeDocker, not a
real daemon.** They cover all-eight stop, ambiguous creation, foreign ownership,
failed inspect/start/stop, closed/replaced/reused journals and reserve/observe/
stop/fence write failures. This connects the journal to lifecycle callbacks;
it does **not** yet provide bounded real Docker transport, resource provisioning,
helper-volume acceptance or eight-container readiness. Those remain next.
Mac pressure is still `2`; no builds, new containers, Snowflake spend, public
deployment or UI changes. P2/overall estimates are unchanged.

Verification: 392 root regression tests, 163 targeted API lifecycle/material/
supervisor cases, lint, changed-file formatting and diff checks pass.

### Retained disposable ownership/recovery journal — 23 October

Added an explicitly created, owner-private journal outside actor/service mounts.
It fsyncs each exact UUID-namespaced reservation before a trusted caller may
mutate the engine. Container/network IDs, volume names and image digests have
closed formats and bind a public configuration fingerprint; arbitrary payloads,
credentials and engine errors are not accepted. Exclusive writer locking,
canonical bounded records, no-follow opens and file/directory identity checks
reject concurrent writers, aliases, replacement and malformed/truncated records.
Short writes are completed; write/fsync uncertainty permanently closes that
writer. Nothing is overwritten, repaired, retried or deleted.

A separate inspection-only recovery API reopens the retained file after process
death. Unobserved reservations stay **UNKNOWN**, never absent or stopped. Trusted
engine observations may be recorded after a fence; no new resource reservations
may be added. A container cannot be recorded removed before confirmed stop, and
one engine identity cannot be assigned to two reservations. **These are journal
transition checks, not Docker attestations or automatic removal authorization.**
There is no reopen/resume writer, operational rollback protection or independent
generation authority. Same-owner rewriting/complete rollback remains trusted.

Real disposable filesystem tests include abrupt writer exit, failed fsync and
partial writes. Composition with the existing real actor/watchdog retains all
eight UNKNOWN reservations after blocked/late fake workloads; successful process
exit also cannot promote them to stopped. Docker is not called by these tests.
The journal remains excluded from normal and service-image startup. Actual engine
callbacks are **not yet wired**: next compose the journal with bounded real-engine
creation/inspection/reconciliation and exact cleanup, then run helper/volume and
eight-role acceptance when Mac headroom permits. Current pressure is still `2`;
no new Docker resources, local UI changes, Snowflake spend or deployment.

**40 new journal tests pass; 392 root regression tests, 145 targeted API
launcher/actor/material/supervisor tests and lint/format checks pass.**
P2 and overall completion estimates remain unchanged; physical acceptance and
operational source gates are not satisfied by this filesystem checkpoint.

### Disposable volume installer/read-back implementation — 23 October

Added a separately invoked, standard-library material helper and closed two-file
test-image context. It has no default action or normal-service wiring. Its CLI
accepts only `install` (root) or `verify` (UID 10001), fixes `/material` and final
UID/GID 10001, and receives bounded private stdin frames rather than credential
arguments/environment. Output contains only state, role and inventory fingerprint;
denials are redacted and report an unknown outcome, not successful cleanup.

Installation validates the entire archive before touching the target: exact
role allowlist, sizes/hashes, owner/modes, flat members and canonical USTAR bytes.
Traversal, links, devices/FIFOs, duplicates, PAX/compression/trailing payloads and
noncanonical metadata deny. It never calls tar extraction. Only an empty,
current-owner target is accepted; files are created exclusively, synchronized
and assigned final mode/owner. The directory is finalized last. Failure retains
partial state with no automatic retry, overwrite or deletion.

The separate read-only checker verifies every regular file's ownership, mode,
size/hash, link count and stable metadata plus root identity. Installer success
is not read-back success or readiness. Tests exercise all eight inventories on
real temporary host directories using the host's unprivileged UID/GID, **not Linux
UID-10001 transitions or named Docker volumes**. CLI fixed paths/UID policy are
unit-tested; the helper image has not been built/run. Proposed root CHOWN-only
installation and a separate capability-free UID-10001 read-only probe still need
physical verification in independently owned/bounded helper containers.

**50 new volume tests and two packaging boundary tests pass**; root regression
**352 passing**, targeted API regression **596 passing**, lint/format checks pass.
Prior `d055a0c` is green in CI. Host pressure remains `2`; no new Docker resources,
existing app changes, Snowflake calls, deployment or P3 work. The local API and
website remain unchanged. Next: retained ownership/recovery journal and bounded
engine wiring, then actual helper/volume and eight-role acceptance when host
headroom permits. P2/completion estimates remain unchanged.

### Private per-role material staging and verified archives — 23 October

Implemented the local file-material prerequisite for the approved disposable
composition. Each role has an exact file allowlist: broker alone receives the
assertion signer/local-test identity secret; membership alone receives fictional
DB configuration/CA; validators alone receive their tenant's synthetic source;
readers receive only assertion verification material and their own TLS identity.
The test builder checks each certificate pin and matching private key against
the explicit inventory. Missing source decisions remain empty, not demo copies.
The controller's key is never copied into an application-role bundle.

The inactive standard-library helper creates new role directories only under an
explicit private owner directory. It refuses existing directories and never
repairs, adopts or removes partial state. fd-relative exclusive/no-follow writes,
file/directory fsync, mode 0700 directories and mode 0400 files precede an in-memory
receipt binding expected hashes, role fingerprint and root device/inode.
Read-only snapshot verification bounds file sizes and rejects extra/missing files,
changed content/security metadata, insecure modes, symlinks (including parents),
hard links, FIFOs and root replacement. A first run exposed legitimate access-time
updates; comparison now excludes atime but retains content/security timestamps.

Archive export uses only the verified byte snapshot, without rereading files.
It emits an exact flat USTAR inventory with UID/GID 10001, directory mode 0500
and file mode 0400, with no links/host paths. Archive bytes are secrets and must
remain on private bounded input, never argv/logs/public artifacts. Hash manifests
are not persisted/printed; expected/staged object representations omit contents.
This is not encryption, memory zeroization, same-user hostile mutation prevention
or operational credential custody. PKI/source/DB semantics are not inferred by
the generic staging helper; its caller is trusted disposable test provisioning.

Tests use real temporary files and generated test PKI, prepare all seven canonical
broker/worker handlers and parse the eight-edge membership configuration. They
also replace the launcher's fake material callback with the actual local snapshot
checker; Docker observations remain fake. No DB factory/connection is opened.
**35 new root tests and 4 API tests pass**; root regression is **300 passing**,
expanded targeted API regression **596 passing**, plus lint/format checks.
Prior `bb47829` is green in CI. All helpers stay out of normal/service images.

Host preflight remains pressure `2`; no Docker build/new resources or existing
app changes were made. **Actual named-volume installation/read-back, independent
ownership/recovery records, bounded real-engine actors and physical eight-role
acceptance remain next.** A verified host bundle/tar is not proof of mounted file
ownership, live TLS/DB connectivity or container cleanup. P2/completion estimates
are unchanged; no public deployment, live Snowflake use or P3 work.

### Bounded process/watchdog around the fake-engine launcher — 23 October

Added an opt-in, one-use process boundary and a separate watcher, then composed
it with the actual inactive launcher/supervisor using the fake Docker engine.
Healthy all-eight model start/readiness/admit/stop and partial-start fencing run
inside an owned actor process. Blocked create/stop callbacks and valid-looking
output followed by a blocked actor are interrupted and denied. Disposable marker
files prove those callbacks were reached, rather than treating an import timeout
as successful containment evidence. No real Docker engine is used by these cases.

The caller sets one immutable elapsed deadline; framing is bounded and rejects
duplicate keys, non-finite JSON, extra output, non-object results and failed exits.
Child errors/output on denial are discarded, not leaked. Actor arguments contain
only a closed test mode and disposable marker path; no credentials or tokens.
The watcher owns/reaps its direct actor. The caller bounds and forcibly stops/
reaps the watcher in its separately owned process group before reaping that group
leader. Unknown cleanup denies, with no automatic retry or replacement attempt.
The fake-case wrapper reserves all eight names outside the actor and retains its
test slot/name reservations on unknown completion. This is not a durable Docker
ownership journal or a guarantee of container absence after process termination.

The first run exposed a raw macOS `EPERM` cleanup path after a watcher exited;
the watcher now remains alive until owner termination and syscall/cleanup errors
remain redacted, fenced outcomes. A separately run partial fixture produced the
expected FENCED/stopped metadata; subsequent integrated checks pass. Stalled-
watcher, late-result and malformed-output cases also deny. PID-group ownership
requires default SIGCHLD disposition, exclusive child reaping and closed test
actors that do not escape the process group; unknown SIGCHLD handling denies.
Same-host suspension still pauses this mechanism. It is not external deadline,
clock-domain continuity, arbitrary descendant containment or operational safety
proof. Explicit Linux containment acceptance remains a separate evidence set.

**21 root tests** cover process/framing/policy/cleanup behavior; **6 API tests**
cover the real actor/watcher around the fake-engine lifecycle and reservation
handling. The expanded targeted API suite has **592 passing tests** and root
regression has **265 passing tests**, plus lint/format checks.
Previous `77e1260` is green in CI. No service image/default startup includes the
actor/watchdog or closed test-case helpers. Existing app containers/settings are
unchanged; host preflight again reports pressure `2`. No Docker resources,
auth material, Snowflake use, public deployment or P3 work was added.

**Next: material provisioning/verification and physical all-eight composition**,
including bounded real Docker callbacks, independent retained ownership/recovery
records, canonical service readiness/delivery and confirmed exact cleanup. This
process fixture alone does not close those gates or advance the completion estimate.

### Inactive eight-role inventory and owner-side launch adapter — 23 October

Added a pure, no-I/O launch inventory covering all eight application roles,
three pinned test image digests, nine distinct public certificate pins, fifteen
per-role named volumes (eight read-only material plus seven writable state),
and **eighteen separately enumerated private links**: the fourteen worker links,
two broker-membership links, membership-DB and controller-broker. No host bind,
shared ledger, direct broker-validator link or public port is generated. The
controller and disposable DB remain explicitly registered auxiliaries, not
extra signing authorities or replacements for the eight-role readiness barrier.

Generated configs pass the actual broker/worker/membership configuration parsers.
Service fingerprints bind image, configuration, own public pin, network/subnet
inventory, role volumes and fixed test resource/security limits. Inspection
checks refuse foreign labels, external networks, unknown endpoints, volume
driver/bind aliases, extra mounts/ports, privilege/restart changes and resource
limit mismatches. This is a strict engine-metadata contract, not measured file
ownership, clock health, TLS custody or readiness attestation.

The **inactive test-only owner-side adapter** connects this inventory to the
existing supervisor interface with injected engine and mandatory material-check
callbacks. It verifies stopped metadata before start, then checks the full
running container incarnation. Every attempted name is reserved before create;
a failed/unknown create is reconciled only by exact name, image, ownership and
attempt/fingerprint labels. Existing names are never adopted. Failed launch or
stop closes the adapter to replacement launches; unknown stop retains ownership
and the supervisor's fence/capacity. Cleanup confirms stops only, preserving
containers and all volumes for explicit owner-side incident/removal handling.
It does not prune, erase state, initialize material or manufacture readiness.

**124 new tests pass using a fake Docker engine**, including all-eight model
adoption/stop, partial creation, network failures, unknown start/stop and foreign
ownership. The expanded targeted API suite has **586 passing tests** and the root
suite has **244 passing tests**; lint/format and whitespace
checks pass. Three explicit test image entrypoints now set `CMD []` to exclude
inherited default arguments; normal image targets/startup remain unchanged.
Previous `e2efe87` is green in remote CI.

These tests invoke no real Docker commands and create no network, volume,
container, key or credential. Host preflight still reports pressure `2`; existing four containers
are untouched. **This adapter is not the independent actor/watchdog or complete
eight-container runner.** Mandatory material verification is injected/fake, not
an implemented custody provider. Provisioning, measured Docker metadata behavior,
bounded actor/watchdog wiring, confirmed resource removal and real restricted-DB/
all-eight physical acceptance remain next. No public deployment, Snowflake spend
or P3 work; completion estimate unchanged.

### Private broker test ingress and isolated packaging — 23 October

Added `apps/api/Dockerfile.broker-test`, an explicitly selected synthetic test
artifact, not a new normal API entry point. It copies a closed canonical module
set and the disposable broker/health helpers, runs as UID/GID 10001, and omits
normal API startup, migrations, source gateway, source fixtures and membership
DB adapter. Its import closure is tested in a subprocess from only those copied
sources; this is not a successful Docker build/run. The broker's existing
`ALPHA_REFERENCES` import now points directly at its canonical identity module
rather than pulling the same re-export through the source repository/gateway.

The private mTLS ingress accepts only a pinned test-controller certificate and
strict `{token, request_id, nonce}` JSON. It calls the canonical broker, returning
only a nonce-bound validated summary. Caller tenant/role/destination/signer
settings, duplicate fields, wrong paths, foreign peers and widened/mismatched
responses deny without source access. The response nonce binds a transport
exchange; it is not an idempotency key or replay ledger for user sessions.
Both loopback and explicit private-endpoint clients are test-only.

Trusted configuration fixes four reader destinations and two broker-membership
destinations; it permits no caller URL, shared peer identity, DB fallback or
validator shortcut. Runtime material is only the broker's own TLS files, own
existing guard state, disposable assertion signer and disposable local-auth
verification secret. Verifier settings do not read ambient CIQ authentication/
DB settings. Missing/weak/invalid material never discovers or generates keys.
The test service owns socket/thread cleanup and suppresses READY on partial
startup/stop; the external controller still owes readiness receipts, operation
deadlines and confirmed process termination.

The shared chain now enters through this actual TLS broker listener, bringing
the fixture to **ten real loopback TLS listeners under eight logical roles**.
It still uses fictional health/source, a synthetic identity registry and fake
membership storage in one Python process. This is not real OIDC, restricted
PostgreSQL or eight-container acceptance. **55 new broker ingress/packaging tests
pass**; the expanded targeted API suite has **462 passing tests** and the root
suite has **243 passing tests**. Lint/format and whitespace
checks pass. Previous `24d541b` is now green in remote CI.

Mac preflight initially passed at pressure `1`, then the required pre-build
recheck returned pressure `2`; no image build or new container was started.
Four existing containers/settings remain unchanged. No public deployment or
Snowflake spend occurred. **Next: assemble the bounded all-eight container
launcher/watchdog and run physical acceptance when headroom permits.** Custody,
health provider/current-generation authority, governed source identities and
live API/UI acceptance remain separate P2 gates. Completion estimate unchanged.

### Broker's separate fresh-membership edges — 23 October

The disposable membership test target now supports **two additional broker-only
endpoints**, fixed to TPA001 and TPA003 respectively. They reuse the strict
nonce/internal-UUID lookup contract without accepting a tenant, issuer or role
on the wire. The existing six-worker allowlist is unchanged; broker certificates
cannot enter it, and worker/foreign certificates cannot enter broker endpoints.
The future launcher must isolate these two edges on separate exact networks.

The shared logical-role TLS composition now routes broker membership checks over
these endpoints rather than reading its fixture dictionary directly. Its closed
synthetic identity registry maps verified local principals to internal UUIDs,
not roles; every resolve fetches current membership remotely. This is a test
registry, not production OIDC identity provisioning. The broker receives no DB
password and has no cached-membership or outage-to-MISSING fallback.

**50 new broker-edge/configuration/lifecycle tests pass**. Six additional shared
chain tests verify that revocation, downgrade or outage after a successfully
validated reader result still blocks broker delivery across both tenants.
The expanded targeted API suite has **407 passing tests** and the root suite
remains **242 passing tests**, with lint/format and whitespace checks
passing. Previous `e643f3d` and `b2f470b` are now independently **green in CI**.

The membership command-line test target requires the explicit broker endpoint
configuration; missing/null configuration cannot silently start worker-only.
All eight membership endpoint binds precede serving/diagnostic READY, and partial
broker bind failures close owned worker endpoints and the DB factory. Shared
tests exercise nine real loopback TLS listeners under eight logical roles;
this is still not eight independently supervised containers or restricted-DB
acceptance. Broker HTTP ingress/image packaging and bounded all-eight launcher/
watchdog wiring remain next. Normal app startup/source flags are unchanged.

Host preflight still defers heavy Docker work: memory pressure `2`, roughly
6.39 GiB allocated swap, four running containers using about 741 MiB. Allocated
swap is not proof of active swapping or a fault. Existing services/settings are
untouched. No public deployment, live Snowflake use or purchase occurred, and
the completion estimate is unchanged.

### Six-worker restricted membership test service — 23 October

Added the membership image's explicit `composition-test` target. Six pinned
worker certificate audiences map to the two fixed source tenants; the service
accepts no caller tenant, broker peer, fallback store or schema/grant option.
The command-line path pins the existing verified-TLS DB factory and canonical
restricted membership store. Every lookup remains fresh; it adds no prefetch or
positive cache. The shared real-TLS suite now uses the same server builder.

The disposable PostgreSQL helper can explicitly seed the six canonical source
profiles in one additive transaction. Re-seeding does not overwrite inactive or
downgraded rows, change grants or alter the old single-tenant smoke by default.
The service itself never provisions rows/schema. No actual DB was seeded here.

**29 new service/configuration/lifecycle tests pass**, including pre-credential
refusal, exact tenant mapping, partial startup, stop suppression and factory/
listener cleanup. Seed registry and portable INSERT semantics have offline tests;
these do not establish PostgreSQL/TLS privileges. **351 targeted API tests and
242 root tests pass**, plus lint/format/whitespace checks. Earlier `b2f470b` remote
CI was still running when checked; it is not yet claimed green.

The Mac still reports pressure `2`; the existing four-container app is healthy
and untouched. No Docker build/run, separate membership DB acceptance, public
deployment or Snowflake spend. Diagnostic `READY` means listeners started, not
DB availability or a supervisor readiness receipt. Broker transport/identity
resolution, all-eight launcher/watchdog wiring and actual container acceptance
remain open. P2 and its completion estimate remain unchanged.

### Separately runnable worker test handlers — 23 October

Added an explicit worker `composition-test` image target for the four readers
and two validators. It assembles canonical v3 authorities/relays/validators with
fixed tenant/disclosure mappings, fresh pinned membership clients and existing
own guard state. Readers receive no source callback/file or assertion signer;
validators read only their tenant's synthetic fixture and reject mismatched rows.
The shared TLS tests now call this same handler builder instead of maintaining a
second assembly. Normal worker/membership candidates and API flags are unchanged.

Configuration rejects unknown roles, extra authority settings, public endpoints,
foreign/extra peer audiences and malformed pins before binding. Partial bind
failure closes the listeners already owned; orderly stop shuts down serving
threads and closes sockets. Stop during startup suppresses `READY`. That output
is only a diagnostic, not an attempt/configuration/incarnation-bound supervisor
receipt. External process deadlines and exit confirmation are still required.

**37 new service/configuration/lifecycle tests pass**, plus the existing shared
TLS and supervisor regressions: **322 targeted tests and 239 root tests** in this
batch. Service cleanup tests use injected listener/thread doubles; actual TLS
handler behavior is exercised by the shared loopback suite. No separate process,
Docker build/run or mount/network isolation acceptance is inferred. Earlier
commits `cf59c3f` and `c24f421` now both have confirmed green remote CI.

Mac pressure is still warning (`2`); four existing product containers are healthy
and remain running. Eight-container broker/membership composition, restricted DB
seeding, bound readiness and launcher/watchdog wiring remain open. No Snowflake
spend, public deployment, P2 exit or completion-estimate increase in this batch.

### Supervised logical-role delivery — 23 October

The shared TLS fixture now has independent, idempotent listener closers and a
test-only bridge to `OfflineSupervisor`. The model adopts the already-created
eight logical roles; it does not launch independent processes/containers. The
supervised call path admits no work until all eight bound readiness receipts
match, and returns a validated summary only after model completion permits it.
The model/audit receive opaque receipts, not recommendation payloads. Raw Python
fixture access remains trusted test internals, not a security isolation boundary.

**11 new tests pass** for readiness barrier and stale receipts, both tenants/all
roles, duplicate completion, expiry at the deadline, stopped delivery, readiness
or approval loss, unknown cancellation, source outage and partial adoption.
Stop closes actual loopback listeners; outer fixture cleanup owns any listener
not yet adopted during a partial failure. Missing/corrupt-state and TLS checks
remain covered by the preceding shared composition suite.

Clock, approval, cancellation confirmation and artifact marker are fictional.
The model bridge stops its test world on a failed request; this does not decide
the product's source-outage policy. No hard deadline/independent watchdog,
container-launch readiness, restricted DB or real custody acceptance is claimed.
Mac pressure remains warning (`2`), so the approved multi-container run is still
deferred. P2 estimate and exit remain unchanged; no deployment or source spend.

Verification: **285 targeted supervisor/TLS/guard/fixture tests and all 238 root
tests pass**; Ruff, changed Python formatting and whitespace checks pass. Four
existing product containers remain healthy. No Docker builds or full DB/browser
regression locally; latest remote CI completion is not yet confirmed.

### Shared logical-role TLS composition — 23 October

The canonical broker, four readers, two validators and membership now share one
explicit test world, rather than testing each tenant/disclosure path separately.
Signed local-test JWT verification selects fixed source identities; six workers
check fresh membership over pinned loopback TLS. Seven listeners use real TLS,
while broker membership resolution, membership storage, source and frozen health
remain test fixtures. Seven independent authority stores retain replay/latches.
The broker is an in-process call, not a public/private HTTP service.

**21 new shared-composition tests** cover all three roles and both tenants,
SAVED INR 95,000/MISSING, privacy-safe summary payloads, replay, revocation and
downgrade during source work, outages, invalid health, foreign/direct-hop denial
and listener cleanup after three partial-start failures. An affected reader's
failure does not poison the other tenant's independent state. Existing fixture
commit `e9f0083` passed [remote CI](https://github.com/hulagerushikesh/cashlessiq/actions/runs/39903446086).

No Docker build, independent service-process/custody proof, restricted membership
DB, supervisor readiness/deadline wiring, live-source/UI activation or deployment
is claimed. The Mac still reports warning pressure, so the multi-container run
remains deferred. Continue the approved container/supervisor composition next;
P2 exit and the rough completion estimate are unchanged.

Verification for this batch: **169 targeted TLS/guard/fixture tests and all 238
root tests pass**; repository Ruff, changed Python formatting and whitespace
checks pass. The full PostgreSQL/backend/browser suites and Docker acceptance
were not rerun locally. Remote CI for this batch is pending until independently
observed; the earlier green run above does not stand in for it.

### Integration fixture preparation — 23 October

Continued lightweight source work while the Mac's heavy-run preflight still
reports warning pressure (`2`). The explicit test-only helper now maps all seven
supervisor authorities to independent disposable v3 stores: broker, four readers
and two validators. Membership has no v3 store. Clinical role names map explicitly
to the `medical` wire audience; tenant indices map to the frozen source tenants.
Existing single-tenant test aliases remain compatible. Initializing over either
existing fixture file refuses, including a public-only partial fixture; loading
missing/corrupt state never repairs it. No real key, default entry point, normal
API/source flag or public UI changed.

**31 focused tests pass (19 new)**, including all seven role bindings, retained
replay, restrictive file modes, cross-authority claims and partial-state refusal.
This prepares the all-role harness; the eight-service container composition,
supervisor wiring and restricted-DB acceptance remain unimplemented/unrun.
No P2 exit or completion-percentage increase follows from fixture tests.

### Mac resource gate — 23 October

Owner approved the disposable canonical-service integration batch, subject to a
Mac load/configuration check. [Read-only observations and policy](mac-resource-check.md)
show 8 GiB RAM, about 3.82 GiB Docker allocation and elevated Mac pressure. The
new bounded metrics-only `make product-host-check` correctly returns DEFER;
no extra containers/builds or host settings/process changes. Existing four
services remain healthy. **25 new tests; all 238 root tests**, Ruff/format and
whitespace pass. Heavy backend/browser/container runs deferred. The eight-role
composition is not implemented/run or accepted yet; approval remains valid once
headroom allows it. No source/AI spend, activation, public deployment or P3.

### Next integration design — Mac/Docker, 23 October

Owner approved preparing the [local operational integration design](../architecture/p2-mac-docker-integration-design.md).
The design fixes the eight-role/seven-state mapping, private network/material
ownership, proposed owner-unlocked encrypted-image storage and fail-closed
clock/activation limits. Real storage, health policy and independent generation
authority are not proven or provisioned. One separately approvable 15-minute
disposable all-role canonical-service composition batch is specified; no actual
credential, encrypted image, container, source activation or deployment created.
No implementation/test-count or completion-percentage increase is claimed.

### Current owner-testing milestone — local synthetic alpha, 23 October

Owner has no additional Linux host and approved a usable local-only synthetic
alpha rather than hosting/provisioning. The Mac's existing Docker stack is rebuilt
and healthy at `http://localhost:3000`; DB data is retained. No website change,
Snowflake/AI call, purchase, source activation or P3. This is not a UI redesign.

[Start the 10-minute owner checklist](local-alpha-testing.md). Verification:
**26 browser, 15 source API/UI fake-gateway, 41 client, 213 root and 1,003 backend
tests pass**; typecheck, production build, lint, contract/no-drift and whitespace
checks pass. Three new browser tests verify sign-out blocks protected case access
for each role. One existing intentional backend serializer warning remains.
Prior containment commit `2d10fcc` passed remote CI. Local-alpha implementation
`c6a4b03` also passed [remote CI run 39895921707](https://github.com/hulagerushikesh/cashlessiq/actions/runs/39895921707),
independently checked on 23 October. The owner subsequently reported manual
checks working as expected and welcomed the synthetic sign-in role categories.
This closes the local owner-testing checkpoint, not P2's live acceptance gates.

P2's governed live acceptance and public release are still open. Continue local
owner testing without depending on trial renewal or treating synthetic snapshots
as live records. Customer SSO, hosting and real custody/source integration require
their own configuration and approval; do not expose the development role selector.

### Latest integration — disposable process containment, 23 October

The owner authorized the bounded Linux process harness. Five actual-process
scenarios now verify the supervisor model's readiness/partial cleanup, deadline
and stop denial, confirmed escalation/reaping, sticky unconfirmed cancellation,
and an independent watchdog killing a blocked launch actor plus its descendant.
No actual product service, source route or secret is activated. Ten runner safety
regressions bring root verification to **213**; backend remains **1,003 passed**
(rerun), with the existing intentional serializer warning. Ruff/whitespace pass.
The explicit CI containment step is added; its new remote result is pending.

See [acceptance and limitations](../architecture/p2-process-containment-acceptance.md).
Owned test resources were removed. Actual custody/health/activation authority,
governed identities/projection, authenticated live acceptance and hosting remain
the deployment blockers. No Snowflake/AI spend or website change; no trial
availability assumed on 23 October. P2 remains in progress, not release-ready.

### Latest implementation — inactive supervisor, 22 October

The owner explicitly approved fake processes and disposable state only. The
standalone offline controller now models exact eight-role/seven-state inventory,
full readiness, partial startup cleanup, admission/capacity/deadline denial,
shutdown fencing and externally approved stopped-generation recovery. It does
not launch services or read credentials; no application or website wiring changed.
See [acceptance and limits](../architecture/p2-offline-supervisor-acceptance.md).

Verification: **105 focused supervisor tests; full backend/PostgreSQL 1,003;
root 203**. Ruff/changed-Python format/whitespace and both isolated worker/
membership package/default-refusal checks pass. One known intentional serializer
warning remains. No frontend/browser/build or real container topology rerun
locally. Remote product CI for `8b2ab24` passed (run `39785213296`), checked on
23 October. This is regression evidence, not acceptance of real operational wiring.

The [deployment checklist](deployment-readiness.md) groups remaining work into
three coherent bundles: operational integration, governed live source, then
authenticated release acceptance/hosting. Avoid more isolated primitive guard
increments unless integration reveals a concrete defect. Actual host/store,
health-provider policy, durable fence, live identities/projection and acceptance
remain open; no supported deployment date or P2 exit is claimed.

The subsequently approved disposable Linux process-containment batch is recorded
above. Actual host/custody/service activation is not implicitly authorized.

Latest owner evidence is **$193 remaining / trial ends in 1 day**, with today
identified as the final usable day. No exact expiry/balance API refresh or
Snowflake/AI spend in this batch. Preserve verified recovery/source evidence;
do not provision in haste or consume credits for their own sake. No purchase,
trial extension, deployment or P3 is assumed. P2 estimate remains about 60%.

### Current completion gates (latest summary)

The local application and bounded operator source checks are implemented. P2 is
**not complete**: the live product path is still disabled and must not reuse the
operator's credentials or raw-input API adapter.

| Remaining gate | What closes it |
| --- | --- |
| Worker security | Private mTLS/delegation, retained replay, package/network/mount, restricted DB/TLS and healthy container signing transition tests pass; enforced recovery, custody/clock/readiness/deadline controls and service wiring remain |
| Snowflake isolation | Exact tenant views/coherent validation query, six runtime identities, secret custody/rollback and relevant PUBLIC/MFA/live-definition gaps reviewed; separately approved provisioning and negative tests |
| Governed evidence display | Approve the financial-trace/clinical projection and verify calculation/citation presentation; current source contract intentionally returns summary/reference metadata only |
| Local live acceptance | Both tenants/all roles through authenticated API/UI; foreign/base-table denial, role revocation/downgrade, true missing states and source failure, with bounded spend/evidence |
| Final delivery verification | Full regression/browser/build/contract checks, push verified commits under standing approval, remote CI and P2 exit review |

**30-hour trial priority:** the owner requested immediate useful live tests.
The [bounded single-statement operator check](single-statement-source-evidence.md)
now passes GOL001 SAVED, then GOL024/GOL027 MISSING with canonical validation.
Two source statements total, no retries/AI/new grants/credentials or activation;
redacted reports only. Eighteen new offline controls and **193 root tests** pass.
Final CIQ_WH check confirmed SUSPENDED/zero running/queued. A fresh private
offline code archive also passed integrity verification; it is not a DB backup.
This verifies the operator query shape, not the governed runtime/service boundary;
all five gates above remain open. Backend stays at its prior **590** result, not
rerun here. Completion estimate and public UI unchanged. Exact balance/expiry
now have owner screenshot evidence of **$194 / trial ends in two days**, but no
exact expiry timestamp; retain the stricter owner-stated 30-hour planning window.
Remaining live work must not bypass security
gates just to exhaust credits; preserve useful evidence and avoid paid purchase.

**Retained-state checkpoint:** the approved host-health prototype now retains
versioned epoch/sequence/digest and clock/measurement high-water marks in its
own explicit test-only SQLite state. Unsafe evidence latches across new
connections and separate Python processes; no silent v1 migration/reset.
This is not integrated clock/nonce authorization or stopped-generation recovery.
See [continuity checkpoint](../architecture/p2-clock-health-proposal.md).
Verification: **104 health tests** (23 new), full API/PostgreSQL **613** and
root **193** pass; Ruff/format/whitespace pass. No browser/build/container/CI rerun.
P2 remains about 60%; public UI and disabled source routes are unchanged.

**Latest offline increment:** bounded collection now checks a fixed monitoring
request with injected fake subprocesses only. It limits output/time, rejects
diagnostics and failed exits, and cleans up disposable process groups/pipes.
Bracketed clock/boot checks precede returning unsigned evidence. A retained-
consumer regression now samples after delivery to reject evidence that becomes
stale during delivery. Real daemon/version/host custody, hard synchronous-call
deadlines and worker authorization/wiring remain unaccepted. See the
[collection checkpoint](../architecture/p2-clock-health-proposal.md).
Verification: **130 health tests** (26 new), full API/PostgreSQL **639** and
root **193** pass, with Ruff/format/whitespace. No browser/build/container/CI rerun.
No Snowflake calls, grants, real credentials, deployment, push or P3.

**Signed health composition — 22 October:** the two-hop mTLS test now checks
independently signed synthetic health through a retained consumer for broker,
reader and validator, rather than returning a constant healthy flag. Across both
tenants/all three roles it preserves SAVED/MISSING, replay denial and rollback
checks; new signature and stale-at-delivery failures deny and remain latched.
Six additional loopback/private pre-bind checks deny without binding or source
work. The bridge is test-local only, with separate health and clock/nonce files:
it does **not** establish atomic state, real host health or runtime readiness.
Verification: 84 composition/pre-bind tests (42 additional), full backend 681,
root 193 and Ruff/format/whitespace pass. No browser/build/container/remote CI
rerun, Snowflake call, deployment or push. P2 remains about 60%.
The [unified state/lifecycle proposal](../architecture/p2-unified-guard-proposal.md)
defines one transaction, fresh conservative time bounds,
explicit claim interface, retained denial and stopped-generation recovery.
**Offline implementation approved:** the owner directed pushing the completed
commits and continuing. All 14 prior commits were pushed through `baf7849`.
The v3 state foundation now implements strict configuration, explicit new-file
test provisioning and bounded exact-schema/row inspection with no repair or
reset. A separate inactive signed-health observation primitive now uses that
same state boundary, with a pinned key, post-verification freshness, bounded
integer uncertainty and retained denial. Invalid health never advances prior
high-water marks or modifies nonce rows; reopening cannot clear its latch.
The next bundled milestone adds explicit already-verified claim consumption:
health/high-water marks and a single hashed nonce commit atomically. Whole
uncertainty intervals must fit `iat`/exclusive `exp` and the existing 30-second
lifetime. Safe pruning, capacity and ordinary rejection preserve truthful state;
unsafe health never prunes. Fresh-process races/replay/latch, lock and write/commit
fault tests cover conservative denial, including an ambiguous committed nonce.
Stopped primitive recovery tests retain old files and reject old assertion
generations/health trust. Assertion-signature rotation and full authority recovery
remain integration work, not proven by constructing internal verified claims.
Verification: 28 additional consumption/recovery tests; full backend 792, root
193 and Ruff/format/whitespace pass. One expected serializer warning is emitted
by an intentionally invalid copied-model negative test.
No browser/build/container/remote CI rerun locally.
No Snowflake spend, live credential, startup change or deployment. P2 remains
about 60% pending the live/operational gates below.

**Latest bundled integration:** explicit inactive v3 broker/reader/validator
classes now use the unified guard directly, not a legacy seconds-clock/replay
adapter. Generation-bound parent/child assertions are signature/schema/scope
checked before nonce spend, with fresh membership and conservative health/time
checks before delivery. Local two-hop TLS covers both tenants/all three roles,
SAVED ₹95,000 / MISSING, replay, peer/domain/child binding, permission changes,
source failure and retained health denial. Stopped offline recovery rotates both
assertion/health keys and generations/epoch, rejects old UNUSED capabilities and
preserves old files. Explicit v3 pre-bind checks deny before socket binding.
See the [latest phase checkpoint](phase-p2-checklist.md#unified-v3-broker-authority-tls-and-stopped-recovery--22-october).
Latest verification: **94 new integration tests; backend 886, root 193**, lint,
changed-Python formatting and whitespace pass. Existing negative-model serializer
warning remains; no browser/build/container/remote CI rerun in this milestone.

**Latest artifact checkpoint:** v3 broker was split into an API-only module to
remove accidental API/SQLAlchemy imports from workers. The minimal wheel/image
now packages and imports the canonical v3 authority/guard/health/transport only,
with no broker/DB/Snowflake/collector dependencies. A network-free two-container
Linux probe verifies still-unexpired replay and retained denial across restart;
default startup remains disabled. See [packaging evidence and limits](../architecture/p2-worker-packaging.md#latest-v3-artifactdomain-checkpoint--22-october).
Verification: **backend 886, root 200**, isolated worker package checks and both
v3/legacy Linux container probes pass. Lint/format/whitespace pass; invocation-owned
resources removed. Existing negative-model warning remains. No full private
mTLS/DB-TLS topology, browser/frontend build or remote CI rerun this milestone.

**Latest combined container checkpoint:** canonical v3 reader/validator guards now
pass in the five-container private mTLS + restricted membership DB-TLS topology,
including still-valid restart replay, DB trust/revocation/outage, retained unsafe
denial and pre-bind refusal. The membership image build context was corrected for
the newly packaged canonical modules. Explicit frozen fictional health/time and
a test signing driver are used; this is not actual host health or API activation.
See [acceptance scope and limits](../architecture/p2-unified-container-acceptance.md).
Twelve fixture and two package regressions added; **backend 898, root 202** pass.
Worker isolated package/default-refusal check and combined v3 container run pass.
Legacy combined replay/DB TLS, actual-Linux v3 clock/artifact, membership isolated
package/default-refusal and lint/format/whitespace also pass; owned test resources
removed. Existing negative-model warning remains; browser/build/remote CI not
rerun in this internal-only milestone.
No Snowflake/AI calls, live credential/account changes or deployment. P2 estimate
remains about 60% because the operational/live gates are not closed by test counts.

Next remaining P2 work is operational, not more primitive nonce increments.

The [operational control design](../architecture/p2-operational-control-design.md)
now specifies the next bundled milestone: an inactive supervisor with exact
eight-role/seven-state inventory, all-or-nothing readiness, bounded admission and
late-result denial, partial-start cleanup, stopped recovery and an external
generation fence. It explicitly distinguishes mock behavior from real process
containment/hard deadlines and lists unresolved host/store/health choices.
**That design-only checkpoint is now superseded by the approved offline
implementation above**; no host, daemon, secret store, provisioning or runtime
wiring is selected/activated. The model does not close real operational gates.

Remaining execution order: review real-host lifecycle/health-provider/custody/readiness/deadline/fencing and
service wiring; independently complete approved Snowflake governance/service
identity provisioning and negative acceptance, then authenticated source UI and
final regression/remote verification. No real-host provisioning or live activation
is implied by completing these offline tests. Website/default startup unchanged.
Owner permits pushing completed verified commits without another prompt;
deployment/live account changes remain separate gates.

No website deployment or P3 is included. User interviews/customer rollout and
real-data operational gates remain separate; synthetic-alpha permission does
not waive them. Detailed evidence and next actions are below.

1. [x] Complete Python reader authentication and bounded live source inspection.
2. [x] Compare all three cases against independent metadata/history expectations;
   validate available saved decisions and every citation; explicitly preserve
   absent recommendations under the approved gate revision below. Record discrepancies, never hide
   them with fixture fallback, fresh AI output or changed golden expectations.
   Live repository check passed on 19 October: GOL001 SAVED, GOL024/GOL027
   MISSING, no compared-field differences. This is summary/reference parity,
   not full calculation-trace or narrative-grounding/UI parity.
3. [x] Establish the explicit shared-domain package boundary for the API.
4. [x] Implement and test the preliminary v2 repository adapter, including source
   failure, missing data, separate tenant ownership and condition disclosure.
   Default HTTP reads remain disabled; this is not full workspace parity.
5. [x] Review source identity/effective privileges with CoCo. Operator table
   grants and disabled secondary roles are not production tenant RLS; inherited
   PUBLIC capabilities are unresolved. No account-wide revocations are approved.
   CoCo report and policy-reference follow-up received; see
   [reconciled findings](source-access-findings.md). Review is complete, but
   remediation/service identity/isolation approval and implementation remain open.
   None of the eight source tables has a row-access policy; only CLINICAL_NOTE
   has the reported masking policy. No unattended/customer deployment is approved.
   CoCo subsequently reports the approved reader/empty-secondary user defaults
   applied with grants unchanged. The reader/NONE worksheet context is verified
   after explicit USE commands; automatic fresh-login context remains unverified.
   Next: [bounded MFA/PUBLIC/isolation follow-up](source-hardening-followup.md).
   Local follow-up independently confirmed stored defaults, zero enrolled MFA
   methods and 109 visible PUBLIC grants; CIQ_WH remained suspended at inspection.
   [Results/design proposal](source-hardening-results.md) records enforcement and
   dependency visibility gaps. No new service/views or PUBLIC changes applied.
   Subsequent owner passkey enrollment is independently verified: one PASSKEY,
   HAS_MFA true; stored defaults unchanged. This supersedes the zero-method
   observation. Effective policy enforcement and second interactive login remain
   unverified; administrative dependency review is still pending.
6. [ ] Opt in separate local source identities and exercise authenticated API/UI
   parity. Keep the existing mixed offline demo and public site unchanged.
   Presentation groundwork: the authenticated local `/source-preview` now renders
   fictional v2 fixtures for SAVED/MISSING, saved QUERY/REFER and source failure.
   It does not call `/v2/cases` or Snowflake, seed source tenants, or establish
   source parity. No source access has been activated. See the latest P2 checkpoint.
   The Evidence fixture now exercises searchable clause-reference metadata and
   page links; it does not retrieve PDF content or establish narrative grounding.
   The offline v2 HTTP-client boundary is implemented with exported-schema
   validation and 41 no-network tests. It is now exercised through gated
   `/source-cases` routes in an isolated contract-test stack: real API/PostgreSQL
   identity checks, fake source gateways, two tenants and all three roles.
   Fifteen browser integration tests pass; this is not live source parity.
   Normal local startup and production return 404 for these routes. No
   persistent source identities or live connections have been activated.
7. [ ] Run regression/API/PostgreSQL/browser/build/contract checks, push verified
   commits under standing approval, then verify remote CI. Review P2 exit evidence before P3.
   - [x] Full local regression, API/PostgreSQL, client, offline source integration,
     web build/typecheck/lint, domain-wheel and contract-drift checks rerun.
   - [x] Standing owner approval to push completed verified local commits.
   - [ ] Verify remote CI for the resulting commits.
   - [ ] Live security/source acceptance and full financial-trace/evidence gates.

## Remaining P2 blockers (not website deployment)

- [x] Receive CoCo administrative follow-up report (28 metadata statements,
  owner-supplied; not independently rerun). Review found policy/count
  inconsistencies and unsafe proposed auth restrictions; receipt is not acceptance.
- [ ] Resolve effective MFA/PUBLIC dependency and live-definition gaps identified
  in the [corrected review-only proposal](p2-isolation-proposal.md).
- [ ] Review/approve the narrow service-authentication and database tenant/
  clinical-isolation implementation before provisioning anything.
- [ ] Approve a governed financial-trace/clinical projection and verify the
  calculation/citation display; the current v2 contract deliberately omits prose.
- [ ] Bounded live API/UI parity after those security gates, then review P2 exit.

Rushikesh approved the corrected architecture on 19 October. It separates tenant
projections, clinical validation, service authentication and human login changes.
The [bounded metadata preflight](p2-isolation-preflight.md) was separately approved;
CoCo reports 21 attempts with no changes/data reads/AI. Its column inventory was
compared with repository DDL; [report limitations](p2-isolation-preflight-results.md)
include missing query IDs/time evidence, policy scope and inherited-role checks.
No independent rerun or isolation acceptance is claimed. Validation hosting and
credential custody must be settled before the implementation package. Architecture
approval is not provisioning approval. No new SQL, credentials, source activation
or account changes.

Next design prepared: [local validation/credential boundary](../architecture/p2-validation-boundary.md).
It proposes four read workers plus two tenant validators, with no Snowflake
credentials in the API. Rushikesh approved the design including the two extra
validator identities. First [offline boundary slice](p2-worker-boundary-checklist.md)
is implemented: asymmetric assertions, fresh injected membership/replay guards
and canonical summary-only validator handler, with 34 new tests. Peer transport,
delegation, restart-safe replay, packaging/secret custody and live SQL/isolation
remain open. Nothing is provisioned or live; P2 remains open.

Next offline increment adds a token-verifying summary broker, fresh PostgreSQL
membership adapter, internal-user UUID subjects and immutable tenant/disclosure
routing. Broker delivery rechecks session/membership and validates response
scope. Seventeen additional disposable-database/fake-source tests pass; latest
API total is **196**, root regression **145**, with Ruff/format/whitespace checks
passing. This in-process summary composition is not the read-worker delegation
or authenticated transport implementation. No HTTP startup integration, live
source access, persistent identities, push or website deployment was added.

The website must remain unchanged per Rushikesh's latest instruction. Completing
offline tests does not waive these gates or authorise P3, public deployment,
new grants, account-wide restrictions or reuse of human OAuth in a server.

## Gates that remain open

- [ ] Five target-user interviews and reconciliation of workflow findings.
- [ ] Customer identity/SSO deployment, real-data privacy/security/residency gates.
- [ ] Pilot integration format and owner-agreed quality/latency thresholds.
- [ ] Production service authentication and database-enforced tenant isolation.
- [ ] Backup/restore, incident response and operational launch readiness.

These are not waived by synthetic-alpha permission. No real patient data,
customer rollout, autonomous denial or unsupported executable rule activation.
Policy activation continues to require explicit human approval.

## Verification and delivery checkpoint

- Latest offline integration checkpoint: root **145**, API/PostgreSQL **145**,
  client **41**, source API-to-UI **15**, normal browser **23** tests pass. Typecheck/lint/production
  build, isolated domain wheel and contract regeneration without drift pass.
  The test stack uses loopback ports 8003/3003 and a disposable PostgreSQL schema;
  no source-alpha tenants were seeded into the persistent sandbox. Graceful
  shutdown cleanup was verified after fixing Uvicorn signal replay; the three
  earlier disposable test schemas were removed explicitly, and the latest run
  leaves zero. Fixtures can recreate them; no sandbox volume/data was removed.
  Production-mode source routes return 404 even with the contract-test flag set.
  The normal local stack also verifies both source routes return 404; its web
  container was rebuilt and is healthy without enabling the contract-test flag.
  No Snowflake/AI, grants, push, remote CI or website deployment ran.

- Latest client increment: **41 no-network client tests pass**; client/web
  typecheck and lint pass, as does the web production build. No source route
  was enabled or connected. Canonical API/domain and database behaviour are
  unchanged; their Python suites were not rerun for this increment.
  Local web Docker rebuild/readiness and all **22 browser regressions** pass
  with the new locked client dependencies. No remote CI run is claimed.

- Latest presentation increment: **22 browser tests pass**, web typecheck/lint
  and production build pass. Local-only fixture route returns 404 in production
  mode in the prior checkpoint; its environment/auth guards are unchanged.
  Clause filter/title/ID matching, reset, page-link attributes and mobile layout
  are now covered. Desktop screenshot visually inspected. This tests presentation,
  not real source API/UI or service isolation.
  Python/API suites were not rerun for this frontend-only increment.

- Root regression: **145 passed** after domain-packaging regressions; root/API
  lint, API formatting and git whitespace checks pass.
- Targeted metadata/inspection boundary suite: **39 passed** this checkpoint.
- API/PostgreSQL suite: **145 passed** after the v2 source-adapter increment,
  including 44 new repository/HTTP tests. This supersedes the earlier unavailable-Docker
  test attempt. Local PostgreSQL was started for disposable test schemas, then
  stopped with its data volume retained. No volume was deleted.
- Isolated domain wheel: byte identity with all four canonical modules, frozen
  schema and missing/invalid-state smoke pass without the legacy package,
  Snowflake, Streamlit or FastAPI installed. API Docker build and non-root image
  smoke pass with network disabled for the smoke. The normal image has no
  Snowflake/Streamlit runtime dependency. API OpenAPI regenerated with no drift.
- Generated v2 OpenAPI/TypeScript contracts and web typecheck pass. All previous
  paths and component schemas are unchanged. New source routes authenticate but
  return 503 unless a repository is injected explicitly in local/test. No default
  connection, source UI/login or staging/production activation is enabled.
- Updated API Docker build and network-disabled non-root v2 schema smoke pass.
- Browser/UI and remote CI have not been rerun for this backend increment.
- Remote CI: last verified passing `d3623da`; newer local commits are not covered
  by that run. Recheck the branch before reporting an ahead count or pushing.
- Python source authentication now completed. All three independent history
  comparisons pass. GOL001's saved decision validates and matches the snapshot;
  GOL024/GOL027 have no saved decision rows, so full decision parity is open.
- All three cases have 35 scoped product-clause references. Counts are not proof
  of narrative grounding or retrieved clause text. No source backfill/AI ran.
- Final warehouse check: CIQ_WH SUSPENDED, zero clusters/running/queued queries.
- Public demo and authenticated Streamlit remain separate from the local product
  alpha. Product source integration has not been deployed.
- Preserve the untracked submission video; do not include it in product commits.

### Approved missing-recommendation scope revision — 19 October

Rushikesh approved an explicit missing-recommendation state rather than source
backfill. P2 must faithfully show an absent recommendation for GOL024/GOL027;
it must not reproduce the demo QUERY/REFER as live decisions. This revises the
original expectation of three matching saved decisions, not the remaining
source, isolation, clinical-disclosure or UI integration gates.

- [x] Pure-Python immutable SAVED/MISSING source observations and offline tests.
- [x] Missing state has only validated context and the supplied estimate; no
  invented outcome/payable/calculation/query/referral. Invalid saved rows and
  ambiguous reads remain errors, never missing-state fallback.
- [x] Explicit shared-domain package boundary (`cashlessiq-domain`).
- [x] Versioned source-read API with tested opt-in adapter; v1 is unchanged.
- [ ] UI distinguishes no saved recommendation from QUERY/REFER, source error
  and zero payable; end-to-end coverage with separate source-alpha tenants.
  Local fixture presentation is implemented; real source-alpha integration and
  its live owner/clinical-access tests remain open. The isolated real-HTTP fake-
  gateway integration now tests both tenant scopes and all three roles, not
  Snowflake enforcement or live parity. The fixture preview is explicitly
  labelled, authenticated and unavailable outside local/local-auth mode.

The existing v1 API requires an outcome, so it is unchanged. The v2 adapter uses
the new observation, but HTTP reads stay disabled by default and the UI is not
integrated. The first source view omits raw clinical prose and calculation text;
full financial trace/citation display remains open. Live repository verification
subsequently passed as recorded below. No source writes, AI calls, deployment or
historical schema changes ran.

### Live repository verification — 19 October

One operator connection explicitly used CIQ_PRODUCT_READER with secondary roles
disabled. The actual repository composed the metadata and inspection gateways;
two queue reads and three detail reads made five bounded metadata SELECTs and
twelve bounded inspection SELECTs. All three cases matched the frozen seven-field
metadata baseline and independent member/history constants, including conditions.
The frozen files were comparison inputs only, never source fallback.

GOL001's saved recommendation passed fresh canonical/citation validation and
matched outcome/claimed/payable. GOL024/GOL027 returned only the approved MISSING
state, without invented outcome/payable. Each detail contained 35 validated,
scoped clause-register references; this does not prove retrieved text/narrative
grounding. No source writes, AI, grants, persistent identity seeds, HTTP/UI
activation or deployment ran. This check exercises the repository directly,
not authenticated browser parity. Source identity/PUBLIC and UI gates remain open.
Final SHOW under the reader role confirmed CIQ_WH SUSPENDED, zero started
clusters/running/queued queries, X-Small and 60-second auto-suspend unchanged.
Incremental dollars and current trial balance were not measured.

## Latest offline increment — restart-aware replay

- [x] Optional same-host atomic replay ledger and authority integration, not
  imported into startup. Eleven new tests cover concurrent spawned processes,
  retained consumption after restart, shared capacity, expiry and fail-closed
  missing/corrupt/locked/full storage. No raw tokens or source payloads persisted.
- [x] 207 API/PostgreSQL tests, 145 root tests, root/API lint and API formatting
  pass. Existing local stack only; test schemas/files are disposable.
- [ ] Read-worker delegation, authenticated private peer transport, lifecycle/
  secret mounts, exact Snowflake isolation package and live acceptance remain.
  The replay candidate requires retained shared local state and lifecycle review;
  it is not distributed-host or deployed isolation. Default replay is unchanged.

No Snowflake/AI use, source activation, new credentials/grants, push or deployment.
The two-day credit plan is committed; actual balance/expiry remain unverified.

### Subsequent offline delegation increment

Broker-authenticated requests can now take a fixed read-relay -> tenant-validator
path in disposable tests. The broker signs separate audience/operation-bound
parent/summary capabilities with identical subject, tenant, disclosure, case and
lifetime, plus a parent nonce binding. Readers hold no signing key and forward
the enclosed summary capability unchanged. Reader and validator independently
consume replay guards and check fresh membership; broker checks again on delivery.

The endpoint checks a fixed reader/disclosure pairing against **injected fake
peer context**, not real TLS authentication. Real transport, remote membership,
packaging and credential isolation remain open. This relay returns summary only,
not a complete queue/detail read worker or approved financial-trace projection.
All HTTP startup, source/UI activation and public v2 contracts remain unchanged.

Latest verification: **255 API/PostgreSQL tests and 145 root tests** pass; root/API
lint, API formatting and whitespace checks pass. The increment adds 32 delegation
tests and reruns 16 existing broker scenarios through the delegated path. Web/
browser/build/remote CI were not rerun for these internal-only changes. No
Snowflake/AI calls, keys saved to disk, grants, provisioning, push or deployment.

## Latest transport checkpoint

The two local worker hops now have an explicitly constructed mTLS transport
candidate: required client certificates, explicit CA, IP SAN verification,
certificate pins/URI identities and certificate-derived peer context. Twenty-three
real loopback TLS tests pass, including both-hop composition, missing/foreign/
untrusted/expired/wrong-purpose credentials, spoofed headers, malformed requests,
replay and generic failure handling. Temporary test PKI is deleted by fixtures.

Latest backend total: **278 API/PostgreSQL tests**, plus **145 root tests**, with
root/API lint, API formatting and whitespace checks passing. Web/browser/build/
remote CI were not rerun for this internal-only increment. No Snowflake/AI calls,
real credentials, grants, source activation, ordinary startup, push or deployment.

This closes loopback peer authentication, not deployed isolation. Remote
membership, separate packaging/mounts, CA/signing-key custody/rotation, replay
lifecycle and exact Snowflake/live acceptance gates remain. See the
[transport checkpoint](../architecture/p2-worker-transport.md). Next: authoritative
remote membership and worker packaging preparation; do not give workers general
operational DB credentials or activate human OAuth as a shortcut.

## Latest membership checkpoint

The narrow authoritative membership service/client now passes loopback mTLS tests
without giving workers general DB credentials. Certificate identity pins the
tenant; UUID/nonce-bound responses contain only the fresh current role or null.
Revocation, lookup outages and medical downgrade deny before delivery. Both tenant
scopes/all roles compose with fake source inputs; no source endpoint was activated.

Latest verification: **312 API/PostgreSQL tests**, **145 root tests**, root/API
lint, API formatting and whitespace checks. Web/browser/build/remote CI not rerun
for this internal-only change. No Snowflake spend, real credentials, grants, push,
ordinary startup or deployment. See [evidence/limits](../architecture/p2-worker-membership.md).

Next: separate worker/membership packaging, private network and mount-isolation
tests, then reviewed secret/replay lifecycle and exact Snowflake package. P2 is
not complete; the live product path and public website remain unchanged.

## Latest packaging checkpoint

A separate minimal worker artifact now builds without API startup, DB modules or
Snowflake connector. The default image refuses activation. An explicit test-only
image passed eight-container/14-private-network checks: permitted edges work;
forbidden peers fail by hostname/direct IP; non-root/read-only/dummy-secret mount
boundaries hold. All disposable resources were cleaned up; normal local stack and
website are untouched. See [packaging evidence/limits](../architecture/p2-worker-packaging.md).

312 API/PostgreSQL and 145 root tests remain green. No Snowflake/AI, real keys,
service provisioning, live source activation, push or deployment. Deployment is
paused again at the owner's request. Next: actual container mTLS using temporary
PKI, trusted membership-service packaging/DB policy and secret/replay lifecycle.
The topology probes are not application handlers; P2 remains incomplete.

## Latest private-container transport checkpoint — 21 October

Four disposable containers now exercise the canonical delegated relay/validator
and remote membership adapters over exact private IPs with pinned temporary mTLS
identities. The synthetic SAVED summary is correct; replay, wrong identity,
cross-tenant/direct-hop access and revoked/unavailable membership deny. Per-role
read-only test key mounts hold; the eight-container topology/package smoke also
passes. See [scope/evidence/limits](../architecture/p2-worker-container-mtls.md).

342 API/PostgreSQL and 145 root tests pass; lint/format/whitespace pass and public
OpenAPI is unchanged. Disposable resources are removed. No website/normal startup,
Snowflake/AI use, real keys/grants, push or P3. This supersedes the container-mTLS
next action above, not the broader live-acceptance gates. Next: retained replay
volume/restart lifecycle using disposable keys, then trusted membership-service
packaging and narrow DB access review. P2 remains in progress.

## Latest retained replay checkpoint — 21 October

The disposable private-mTLS harness now has an explicit retained-volume variant.
Both validator and reader container restarts reject their original consumed
capabilities while still unexpired; fresh capabilities succeed afterward. Exact
per-authority mounts, file ownership/modes, hash/expiry-only contents and refused
reinitialization are checked. Missing state denies requests and listener startup
without recreating the file or falling back to memory. All test volumes are
removed after the run. See [evidence/limits](../architecture/p2-worker-replay-lifecycle.md).

342 backend and 145 root tests remain green. No production code/API/startup,
real credentials, Snowflake/AI, push, deployment or P3 changes. This closes the
offline container restart test, **not** production replay/key recovery policy.
Next: separately packaged trusted membership service and narrow DB policy, using
bounded disposable tests; retain the remaining P2 live/isolation/evidence gates.

## Latest membership package checkpoint — 21 October

Separate locked membership wheel and narrow DB adapter are implemented locally.
The adapter uses only role/ID/active columns in a fresh schema-qualified read-only
transaction with statement/lock timeouts. Artifact checks exclude API/auth/broker/
models/Snowflake and default startup refuses activation. Twenty new disposable-
schema/mocked tests pass; backend **362**, root **145**. See
[DB boundary and review proposal](../architecture/p2-membership-db-boundary.md).

This is not dedicated-principal privilege or container DB isolation acceptance:
tests use the existing local test admin connection. No persistent role/grant,
credential, source activation, Snowflake/AI, deployment or P3. Next: separately
package the membership container and verify column-grant/DB-network denial in a
disposable environment; exact production provisioning stays separately gated.
No push or remote CI is claimed.

## Latest membership container/DB checkpoint — 21 October

The membership image and disposable PostgreSQL restricted-principal test pass.
Real point lookup succeeds; 18 forbidden reads/writes/DDL/admin/function actions
fail by grants even in read-write transactions. Committed role downgrade and
user/tenant/membership deactivation are observed; required-grant revocation and
DB outage deny without missing-state fallback. Private pair networks and exact
per-service read-only secret mounts exclude DB drivers/credentials/reachability
from reader/validator containers. Default membership image refuses startup and
excludes its probe. All test resources/data/credentials are discarded; normal DB
and website unchanged. See [scope/evidence/limits](../architecture/p2-membership-container-db.md).

This is a disposable mirrored schema, not production grant acceptance. DB TLS,
real secret custody and actual mTLS-server/DB composition remain open. Next:
compose pinned membership transport with the restricted DB lookup, then continue
the remaining P2 security/source/evidence gates. No Snowflake/AI, persistent
provisioning, deployment, push or P3.

## Latest lifecycle/configuration review — 21 October

The [runtime lifecycle proposal](../architecture/p2-runtime-lifecycle.md) now
specifies the next offline fixed DB factory, material-by-service ownership,
maintenance-window rotation and lost-replay-state recovery. It identifies a
remaining clock-jump/rollback hazard: expiry pruning plus later backward time is
not protected by the current ledger. Trusted clock enforcement/recovery must be
implemented and negatively tested before activation; no automatic protection is
claimed. Stop-and-restart rotation matches the current single-key/static-pin
implementation; hot reload and zero-downtime renewal are not assumed.

Next bounded implementation: strict membership-only connection configuration and
fixed verified-TLS factory, with dummy inputs, no startup wiring and no real
secrets or network calls. Then reuse disposable DB acceptance and combine it with
retained replay. Exact encrypted secret-store/delivery and production readiness
remain separate review/approval gates. This is a documentation checkpoint only;
prior test counts are unchanged, not rerun. No Snowflake/AI, spend, provisioning,
deployment, push or P3.

## Spend guardrails

Latest recovery checkpoint, 21 October: a private ignored metadata/rebuild bundle
has been captured and integrity-verified. Eleven explicit bounded statements
(three source SELECTs) completed in 25.062 seconds with five retained query IDs.
Counts remain 2/0/0 saved rows and 35 clause references per case. The archived
canonical code passed 127 tests from a separate restored tree with no Snowflake
calls; working-tree root regression is now 155 passed. Final warehouse check is
SUSPENDED/zero clusters/running/queued. See [scope and evidence](recovery-checkpoint.md).
This is not raw-source/full database recovery, fresh decision validation or P2
exit. No runtime/API/UI activation, new credentials/grants, deployment or push.
Next: review the remaining raw recovery/live-definition disclosure scope before
expanding exports; continue offline security prerequisites if that scope is not
approved. Exact balance/expiry and live isolation gates remain unresolved.

The [bounded replay-input export scope](recovery-export-scope.md) is now reviewed
and written: staged GOL001 then GOL024/GOL027, 14 source SELECTs total, private
latest-decision JSON/condition inputs only after explicit persistence approval.
No new source reads or exports ran for this review. Live definitions/rules/grants
are excluded; the current reader does not have POLICY_RULE access. Exporter
implementation, payload guards, capture and offline replay were subsequently
completed after approval: **175 root tests pass**, including 20 exporter tests.
Stage A (12.698s) and B (9.136s) used 14 source SELECTs / 38 explicit statements;
GOL001 SAVED and GOL024/GOL027 MISSING independently replay successfully offline.
Restricted inputs are private/ignored, not committed or publicly uploaded.
See [evidence and limitations](recovery-inputs-evidence.md). No AI, grants,
source writes, runtime activation, deployment or push; P2 remains open.

21 October live checkpoint: the explicit reader/NONE connection works; eight
metadata statements confirm 13 direct grants/eight visible source tables and
suspended CIQ_WH/two visible pools. The reader reports `resource_monitor=null`,
unlike the historical CIQ_RM baseline. Source reads/exports are paused pending
targeted administrative confirmation, not an automatic monitor/grant repair.
The subsequent owner-supplied ACCOUNTADMIN/NONE report resolves this discrepancy:
CIQ_RM exists and is attached; quota 10 warehouse credits/month, 2.27 used,
notifications 50/75%, suspend 90%. No repair was made. Search returned no visible
rows, not proof of absence/suspension. See the
[inventory, limitations and bounded CoCo prompt](snowflake-expiry-inventory.md).
No source-row reads, AI, account changes or deployment ran. Exact expiry/balance
and incremental cost remain unverified; no recovery export is yet claimed.

After that confirmation, a local reader/NONE batch ran three bounded source
SELECTs: case metadata, saved-row counts and clause-reference counts for exactly
GOL001/TPA001 and GOL024/GOL027/TPA003. All expected pairs were returned;
GOL001 has two saved rows, the other cases zero, and all have 35 clause refs.
No raw decision/clinical data was read and no new canonical validation pass is
claimed. See [captured observations and limits](snowflake-expiry-source-evidence.md).
This is supervised evidence, not a coherent snapshot or API/UI/service acceptance.

Latest planning baseline: **$195 remaining and two days until expiry**, reported
by Rushikesh on 21 October, not independently verified. There is no budget for
purchasing credits afterward. Prioritize bounded source verification and private
synthetic recovery/evidence capture before further offline infrastructure work;
do not wait for every worker gate to close before preserving permitted evidence.
Use the [revised sprint budget](snowflake-budget.md): maximum $145 ordinary work
plus $50 reserve. This supersedes earlier $203/four-day and $205/18-day estimates.
Necessary bounded reads are approved; service/credential/grant packages and live
activation retain their separate exact approval gates.
Do not upgrade or incur out-of-pocket charges. Do not start agents, extraction,
search or Streamlit just to use expiring credits. Confirm exact expiry and
balance before larger batches; historical billing lags.
After expiry, continue local fixture/domain/API/UI development with live source
routes disabled. Local tests do not close outstanding live isolation gates.
No purchase, upgrade, real secret provisioning or deployment is authorized by
this budget update. No Snowflake calls were made for the planning checkpoint.

## Latest local delivery — 21 October

The prior 51 commits were pushed with owner approval; remote/local `main` matched
`1f81e76` at that checkpoint. No remote CI success is claimed for that push.

The next offline P2 increment implements the inactive fixed membership DB
connection factory: immutable/redacted configuration, single private endpoint,
fixed TLS policy, fresh connections and generic denial. Ambient `PG*` settings
deny before connection rather than being silently interpreted. **55 new offline
tests and 175 root tests pass**, with an added CI step for the new suite.
Repository Ruff, changed-file formatting and whitespace checks pass. A fresh
non-editable membership wheel includes the exact factory source and preserves
API/auth/Snowflake exclusions; the default executable still refuses activation.
The packaging check now bypasses cached local wheels after detecting one that
omitted the newly added module. Full API/DB/browser and remote CI were not rerun.
See [implementation limitations and next acceptance](../architecture/p2-runtime-lifecycle.md).
Normal startup, public UI and API contracts are unchanged. No Snowflake spend,
real credential reads, service/grant changes, deployment or P3 work.
Subsequent disposable restricted PostgreSQL/TLS acceptance now uses the fixed
factory inside the running membership service. TLS-1.3/empty-search-path,
hostname/CA/missing-CA, hostile ambient configuration, trust restoration,
disclosure/deactivation/grant changes and outage checks pass. Root **175**,
factory **55** and API/PostgreSQL **362** tests pass; lint/format/whitespace checks
pass. [Evidence and limits](../architecture/p2-membership-db-tls.md) record the
initial assertion-format correction and successful rerun. No Snowflake, normal
runtime activation, browser/build/remote CI, push or deployment for this step.
The combined retained replay/fixed-factory TLS test now passes using
`make product-worker-replay-tls`: unexpired restart replay rejection, restored
trust, disclosure/deactivation/grant changes, paused-DB outage/resume and
missing-ledger delivery/startup denial in one disposable environment. No reset
under an old signing key is attempted. The initial tmpfs DB stop/start harness
failure and corrected successful run are recorded in the
[replay lifecycle evidence](../architecture/p2-worker-replay-lifecycle.md).
All owned test resources were removed; **175 root / 55 factory / 362 API/DB**
tests and lint/format/whitespace checks pass. No normal activation, real secrets,
Snowflake, website deployment or remote CI claim.
Offline signing-generation acceptance now adds **18 cases**, covering both
tenants/all three roles and healthy/missing/corrupt ledgers. Unused, unexpired
old parent/child signatures deny after new-key construction; absent replacement
state denies even fresh signatures until explicit test-only provisioning.
Damaged state is preserved; healthy ledgers are retained; fresh new-generation
requests and restart replay rejection pass. **380 API/DB and 175 root tests**
pass, with lint/format/whitespace checks. See the
[scope and operational limits](../architecture/p2-runtime-lifecycle.md#offline-signing-generation-recovery-acceptance--21-october).
This is an offline primitive test, not container rotation, a recovery controller
or clock-safety implementation. No Snowflake, real secrets, runtime/website
activation or remote CI claims. Next: container-level signing-generation
acceptance and clock-safety design/negative tests, then secret-delivery/readiness/
deadline gates. Live isolation/evidence/P2 exit remain open.

The subsequent healthy container signing-transition increment adds
`make product-worker-generation-tls`: both authorities stop before test signing
trust changes, healthy replay files remain byte-identical, unused/unexpired old
parent and child deny independently, and new-key requests succeed. Existing
new-key restart replay, DB-TLS, trust, revocation, outage/resume and missing-state
checks are composed in the same disposable environment. See
[evidence and limitations](../architecture/p2-worker-replay-lifecycle.md#healthy-signing-generation-transition--21-october).
The initial dynamic-address invariant failure was corrected by explicitly
reserving test addresses before certificates/listeners, not weakening trust.
The corrected full container run passes and cleans up; **175 root / 380 API/DB /
55 factory** tests and lint/format/whitespace checks pass. Browser/frontend-build/remote
CI were not rerun. This increment is committed locally, not deployed or pushed.
Next: lost-state container recovery and reviewed clock-safety design, followed
by custody/readiness/deadline controls. P2 remains open; no normal/public
activation, Snowflake/AI, real credentials or P3.

The next disposable recovery acceptance adds `make product-worker-recovery-tls`.
Reader loss and validator corruption deny independently under old trust; both
authority processes stop before the new signing generation is installed. New
fixed-path ledger absence refuses startup; explicit UID-10001/no-capability
provisioning creates new files only, after mounted new trust is verified.
Fresh SAVED and unexpired old-parent/child rejection, restart replay, DB-TLS/
revocation/outage and unchanged original damaged evidence all pass. The first
initializer permission failure and corrected passing run are recorded in
[recovery evidence](../architecture/p2-worker-replay-lifecycle.md#lostcorrupt-state-container-recovery-candidate--21-october).
Root **175**, API/DB **380**, factory **55**, lint/format/whitespace pass. No
production recovery controller or corrupt-content startup detection is claimed.
Next is reviewed durable clock safety, followed by actual custody, readiness,
deadlines/shutdown and generation control. Snowflake isolation, governed evidence,
live API/UI and P2 exit remain open. No deployment, source/AI spend or P3.

## References

Latest checkpoint: the seven increments through `7c761e2` are pushed; later
local commits have not been pushed. The owner approved offline clock-safety
design/implementation. The [inactive guard and signed-path tests](../architecture/p2-clock-safety.md#offline-implementation-checkpoint--21-october)
now pass: **449 API/PostgreSQL tests (69 new clock cases)** and **175 root tests**,
repository lint, changed-file formatting and whitespace checks. Separate broker/
authority files preserve high-water and unsafe latches, serialize replay and
deny unsafe authorization/delivery across both tenants/all roles. Healthy and
unsafe separate-process restart cases pass with fake host time/health.

No real health provider/operational thresholds, container clock-domain proof,
worker packaging, readiness/recovery controller or service wiring is claimed.
Default startup/public UI/contracts and legacy ledger are unchanged; no browser,
frontend build, container or remote CI rerun in this increment. Next is the
host-health/provider and boot/suspend contract plus bounded container packaging
acceptance, then custody/readiness/deadlines. Snowflake isolation, governed
evidence and live API/UI acceptance remain open. No Snowflake/AI, secrets,
deployment or P3; completion estimate remains P2 ~60%, overall 35–40%.

The subsequent [clock-domain/artifact probe](../architecture/p2-clock-safety.md#disposable-linux-clock-domainartifact-checkpoint--21-october)
passes in two disposable network-free Linux containers with retained state:
shared boot/monotonic domain, restart replay rejection and sticky unsafe latch.
The normal artifact includes the exact guard source, excludes the test probe/API
startup and still refuses activation. Health is explicitly fake; this is not
signed/mTLS clock composition or deployment-host synchronization/suspend proof.
Both successful test runs cleaned up their owned containers/volume. Root **175**,
API/DB **449**, lint/format/whitespace checks pass. No source/AI spend, normal
runtime activation, public change, browser/build/remote CI, deployment or P3.

The next opt-in pre-bind clock-readiness candidate adds **18 tests**: both
summary listener variants deny missing/corrupt/legacy/version/generation/latch/
health/rollback failures before socket binding. Healthy loopback bind/close
requires a successful clock check and performs no source work. Full **467
API/DB** and **175 root** tests, lint/format/whitespace and isolated membership
wheel/activation-refusal checks pass. Membership Docker now copies the clock
module required by its canonical worker dependency. No normal startup change.
The [provider review](../architecture/p2-clock-health-review.md) records Linux
suspend and synchronization-evidence limits; real host-health/delivery policy,
full custody/readiness/deadlines and private signed-clock composition remain
open. No real provider, threshold, paid service, deployment or P3 is selected.
Existing combined replay/DB-TLS regression passed on sequential rerun with exact
cleanup; the first run's unexplained initial delegated-request denial is retained
in the [clock checkpoint](../architecture/p2-clock-safety.md#opt-in-pre-bind-clock-readiness--21-october),
not represented as a diagnosed/fixed defect. It does not prove guarded private
clock/mTLS composition. No security check or timeout was relaxed.

The subsequent [guarded two-hop loopback mTLS checkpoint](../architecture/p2-clock-safety.md#signed-two-hop-loopback-mtls-composition--21-october)
adds **42 cases** across both tenants/all roles. Actual signed parent/child,
clock-checked listeners, durable guard/replay and both TLS hops now compose in
one test. Truthful SAVED/MISSING and replay denial pass; unsafe clocks prevent
reads or delivery at the selected broker/reader/validator boundary. A healthy
sample cannot clear the retained latch. **509 API/DB** and **175 root** tests,
lint/format/whitespace checks pass. Normal startup/runtime code did not change;
only the shared disposable test PKI was expanded. Health, app identity/membership
and source data are still fake. This closes the loopback composition test gap,
not real host health/suspend or private-container/custody/controller/live-source
acceptance. No container/browser/build/remote CI rerun, Snowflake/AI, deployment,
push or P3 for this increment. P2 remains open.

Next decision: review the [bounded host-health prototype](../architecture/p2-clock-health-proposal.md).
The proposed Linux/Chrony collector and separately signed, boot/suspend-aware
evidence require a new explicit contract and versioned state before integration.
The earlier guard approval did not authorize operating a collector or creating
real trust material. This proposal requests offline-only implementation with
fake/recorded source input and temporary keys; no daemon installation, host
purchase, production thresholds, Snowflake spend or deployment. Current tests
remain **509 API/DB / 175 root**, not rerun for this documentation-only step.
Completion estimate stays unchanged; no real provider is claimed.

The owner subsequently approved the offline host-health prototype. Its first
[parser/signature checkpoint](../architecture/p2-clock-health-proposal.md#first-implementation-checkpoint--21-october)
adds **81 offline cases** using fake pinned-format daemon responses and temporary
independent keys. Strict bounds/source allowlists, exact upward uncertainty
rounding, signature/header/duplicate-key and domain/freshness checks pass.
Full **590 API/DB** and **175 root** tests, lint/format/whitespace checks pass.
No process/clock/file/key discovery or source access is implemented. The result
is explicitly stateless and has no v1 guard-health adapter; persisted epoch/
sequence/conflict/latch handling, bounded collection and provider/TLS integration
are next. Real host/daemon/policy/custody and activation remain separate. No
worker packaging/container/browser/build/remote CI rerun, Snowflake/AI,
deployment, push or P3. P2 remains open; completion estimate unchanged.

- [Migration sequence](../architecture/migration-plan.md)
- [P0 decisions](phase-p0-checklist.md)
- [P1 evidence and research deferral](phase-p1-checklist.md)
- [P2 evidence](phase-p2-checklist.md)
- [Snowflake integration](../architecture/snowflake-read-integration.md)
- [Budget](snowflake-budget.md)
