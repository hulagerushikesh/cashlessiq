# CashlessIQ engineering overview — updated 30 November 2026

The private workflow MVP is built and has previously been deployed and tested on
GCP. The live agent-enabled MVP is still in development. Recent engineering has
mostly strengthened the agent's execution and recovery foundation. That code
reached the private preview in the 24 December upgrade, where it stays inactive.

## Completed capabilities

| Area | What is built and tested |
| --- | --- |
| Application | Next.js/React frontend, FastAPI API, PostgreSQL, typed contracts, seven roles and tenant-scoped access. |
| Requests and human review | Intake, queues/search, priority/SLA, assignment, queries/corrections, referral, final decisions and reopening. |
| Policy workflow | Synthetic PDF intake/quarantine, extraction revisions, rules/clauses, regression checks, second-person approval, activation and rollback. |
| Operations | Background jobs, audit/outbox, encrypted 22-table backup/restore, restart and browser reopening of saved workflows. |
| Private hosting | The small GCP preview and stable test hostname have been tested. The deployed revision is `dc58704` / schema `0005_agent_admission` since the [24 December upgrade](gcp-upgrade-2026-12-24.md). |
| Agent components | Restricted SQL commands and a separate advisory reader; distinct process identities; one-attempt receipts; bounded provider transport; Linux containment; offline release/runtime verification; retained-history comparison and cooperating journal locks. These remain inactive. |

The accepted assembled-session baseline is source `c66f92d`. Its
[product workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46407386885)
passed all eleven jobs, including 24 native three-role/SQL/history/TLS scenarios,
joined read-only runtime checks and 77 restricted single-call SQL checks. Runtime,
lease, private inputs and original process owners are retired as one session.
Recovery observed at a START gate is terminal; SQL quarantine commits before
history review and cannot be cleared through ordinary table updates.

The prepared independent-history extension adds a separately enrolled database
with restricted writer/recovery commands, monotonic predecessor-checked records,
terminal recovery fencing and protected latest-head selection. Its coordinator
commits independent denial before product quarantine and local comparison.
The extension passed all eleven jobs at `10543d7` in
[run 46414531331](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46414531331),
including 112 restricted SQL/history checks and 24 native scenarios. The fixture uses
two databases on one disposable PostgreSQL service, including a product-only
restore. It proves separate restore scope, not off-host durability or production
IAM. No production history service, credentials or restore hook is provisioned.

The same-source preview workflow also passed at `10543d7` in
[run 46414531374](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46414531374),
including encrypted restore, browser reopening and owned cleanup. This is CI,
not a new cloud deployment or live-provider acceptance.

The accepted host-claim extension adds independently enrolled manual consent and an
immutable original host claim: a new claim after product/host disk restore
commits recovery fencing rather than fresh authority. Its composed session owns
the claim before runtime access and retires it after local cleanup. Offline
owner-chain checks and restricted SQL acceptance passed at `88c7506` in
[run 46433004967](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46433004967):
all eleven jobs, 4,377 API tests, 132 restricted SQL checks and 24 native scenarios.
The same-source preview also passed. These are prepared components, not deployment.
The authenticated connector passed all eleven jobs at `2834a4e` in
[run 46443305161](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46443305161),
including 18 actual TLS/SCRAM, identity, revocation and host lifecycle tests.
The same-source preview passed. It checks sealed CA material and enrolled
store/database/login identity on every fresh transaction, without production enrollment.
The enclosing external systemd boundary passed all twelve jobs at `4552cb7` in
[run 46452124787](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46452124787),
including actual startup hang, blocked authority, coordinator death and runtime
deadline cleanup of the coordinator, blocked allocator, original native waiters
and nested role descendants. The same-source preview also passed. It remains
uninstalled in production; manager/host-loss STOP is a separate pending gate.
The outside rollback checkpoint extension passed all twelve jobs and same-source
preview at `79a434a` in
[run 46460395499](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46460395499),
including 24 actual SQL restore/ambiguity/concurrency cases. The outside store is
an in-memory conditional fixture, not live GCS or off-host durability.
The fixed authenticated GCS adapter and deny-first provisioning inputs are prepared.
The next [protected entry composition](../architecture/agent-protected-entry.md)
joins sealed credential consumption, authenticated channels and lazy private
material after committed independent claim. Exact-source joined Linux checks
must pass before reporting acceptance. No broker/executable is installed.
No production authority server, restore hook, live connection enrollment, credentials
or external whole-attempt supervisor is provisioned. The
[deployment plan](../../deploy/agent-history/PROVISIONING.md) records the pending
custody boundary and the optional enclosing supervision branch. Its inactive
example is not a protected installed launcher or manager/host-loss backstop.

## Major goals still ahead

| Goal | Completion means | Current position |
| --- | --- | --- |
| 1. Complete agent integration | One reviewed synthetic attempt runs through the trusted host, three processes, restricted SQL, retained issue, HTTPS and advisory publication; failures cannot create a second call or change a human decision. | The assembled session, joined native runtime, terminal product quarantine, independent history and original host claims passed CI. The authenticated connector passed actual TLS CI. Enclosing external supervision passed exact-source CI; it is not installed. Live endpoint enrollment/current platform policy, protected host/service provisioning, credentials, off-host custody and restore enforcement before ingress remain unfinished. |
| 2. Validate the governed source and provider | Current app request and approved policy match the governed source; exact provider identity/model are reviewed; citations, amounts, latency and interrupted calls are checked. | Still pending fresh source/provider acceptance. Existing captures and synthetic responses do not satisfy this goal. |
| 3. Deploy and jointly test the integrated MVP | An approved build passes migrations/restore, runs at `cashlessiq-test.hulage.in`, and owner/engineering compare suggestions with deterministic calculations and human decisions. | Hosting foundation exists. Fresh image deployment and integrated acceptance remain. A workflow-only preview can be tested before the agent is ready. |
| 4. Prepare for customers | Production identity, real-data handling/storage, malware scanning, monitoring/support and agreed operational policies pass acceptance. | Later milestone; outside the current synthetic private-testing release. Marketing/SEO and commercial rollout follow a separate product plan. |

There is no weighted backlog supporting an honest overall percentage. The useful
status is: **workflow MVP complete and deployed privately; live agent integration
unfinished; agent-enabled deployment pending; customer launch later**. Finishing many component
checks does not make the remaining integration a small percentage or establish a
reliable launch date.

## Next engineering sequence

Updated 25 December 2026.

1. Stage a new live bundle offline. The approved test on 25 December installed the agent
   and then
   [stopped during its first publication](../../deploy/agent-history/off-host/ACCEPTANCE-PLAN.md#25-december-2026-live-result-google-refused-the-outside-record-writes),
   because Google allows about one write per second to the same record. The agent now
   writes that record four times per attempt instead of about 126, and the
   [new release passes the free rehearsal](../../deploy/agent-history/off-host/ACCEPTANCE-PLAN.md#the-redesign-tested-offline-on-25-december-2026)
   with that limit enforced. The live bundle tools must next accept this release and
   account for the unfinished 25 December attempt. Another paid test needs fresh owner
   approval and is not useful before that.
2. When a live publication passes, complete the remaining live scenarios in the
   acceptance plan: refused handoffs, lost acknowledgements, restore with entry closed,
   and abrupt process or host loss.
3. Run governed source/provider acceptance once its exact inputs, identities,
   model, test allowance and owner approval are available.
4. Prepare the agent-enabled release and its migration/restore handoff; request a
   bounded GCP build/testing window and complete joint UI tests, then fix observed
   issues. The workflow-only release is already on the private preview.

Use these integration gates to choose work. Freeze already passing primitives
unless integration reveals a concrete defect or an unmet requirement; do not
expand the foundation indefinitely while the complete journey remains missing.

## When owner help is needed

No action is needed for offline integration work. The next concrete requests may
be source-account access/mapping confirmation and selection of the provider
identity/model. Ask before any billable source/provider test, cloud build or VM
start, with the exact scope and window. Existing approvals do not authorize a new
paid session. Keep GCP testing on demand, at most four cumulative hours per day,
stop early when finished and retain automatic STOP as a backstop. Storage can
remain billable while the VM is stopped.

The public `cashlessiq.hulage.in` demo is separate from the private test address.
The private address serves the application only while its VM/app/tunnel are
running. This overview does not assert that either is currently running; no cloud
state was queried to produce it.
