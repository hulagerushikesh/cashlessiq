# CashlessIQ engineering overview — updated 30 November 2026

The private workflow MVP is built and has previously been deployed and tested on
GCP. The live agent-enabled MVP is still in development. Recent engineering has
mostly strengthened the agent's execution and recovery foundation; it has not
updated the deployed app or added new customer-facing screens.

## Completed capabilities

| Area | What is built and tested |
| --- | --- |
| Application | Next.js/React frontend, FastAPI API, PostgreSQL, typed contracts, seven roles and tenant-scoped access. |
| Requests and human review | Intake, queues/search, priority/SLA, assignment, queries/corrections, referral, final decisions and reopening. |
| Policy workflow | Synthetic PDF intake/quarantine, extraction revisions, rules/clauses, regression checks, second-person approval, activation and rollback. |
| Operations | Background jobs, audit/outbox, encrypted 22-table backup/restore, restart and browser reopening of saved workflows. |
| Private hosting | The small GCP preview and stable test hostname have been tested. The last recorded deployed revision is `7940886` / schema `0003_mvp`; newer source remains undeployed. |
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
Exact-source CI is required before accepting this extension. The fixture uses
two databases on one disposable PostgreSQL service, including a product-only
restore. It proves separate restore scope, not off-host durability or production
IAM. No production history service, credentials or restore hook is provisioned.

The last recorded successful preview workflow was
[run 46406134857](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46406134857)
at `69c6b49`, including encrypted restore, browser reopening and owned cleanup.
The three later changed native/probe files in `c66f92d` were outside preview
inputs. CI evidence applies to its exact source; it does not verify the current
cloud host, a live provider or later edits. Earlier failing runs remain failed;
a later pass does not establish an earlier failure's cause without diagnostics.

## Major goals still ahead

| Goal | Completion means | Current position |
| --- | --- | --- |
| 1. Complete agent integration | One reviewed synthetic attempt runs through the trusted host, three processes, restricted SQL, retained issue, HTTPS and advisory publication; failures cannot create a second call or change a human decision. | The assembled session, joined read-only native runtime and terminal product SQL quarantine passed CI. The independent history database/adapter is the current prepared extension awaiting exact-source acceptance. Production current authority, runtime/OS provisioning, external allocation bounds, protected credentials, off-host history custody and restore detection/enforcement before ingress remain unfinished. |
| 2. Validate the governed source and provider | Current app request and approved policy match the governed source; exact provider identity/model are reviewed; citations, amounts, latency and interrupted calls are checked. | Still pending fresh source/provider acceptance. Existing captures and synthetic responses do not satisfy this goal. |
| 3. Deploy and jointly test the integrated MVP | An approved build passes migrations/restore, runs at `cashlessiq-test.hulage.in`, and owner/engineering compare suggestions with deterministic calculations and human decisions. | Hosting foundation exists. Fresh image deployment and integrated acceptance remain. A workflow-only preview can be tested before the agent is ready. |
| 4. Prepare for customers | Production identity, real-data handling/storage, malware scanning, monitoring/support and agreed operational policies pass acceptance. | Later milestone; outside the current synthetic private-testing release. Marketing/SEO and commercial rollout follow a separate product plan. |

There is no weighted backlog supporting an honest overall percentage. The useful
status is: **workflow MVP complete; live agent integration unfinished; latest
integrated deployment pending; customer launch later**. Finishing many component
checks does not make the remaining integration a small percentage or establish a
reliable launch date.

## Next engineering sequence

1. Accept the separate history database and recovery composition on exact-source
   CI: restricted identities, monotonic records, concurrent writers, terminal
   fencing, missing baselines and product-only restore. Keep the already passing
   24 native scenarios and existing mount/deadline/cleanup gates unchanged.
   Keep synthetic-only execution in disposable CI and Mac Docker off.
2. Finish production host admission/allocation and protected credential acquisition.
   Integrate current consent, exclusion of nonparticipating activation/writers,
   protected installed files/plans, runtime/OS provenance, external process bounds
   and cleanup. Provision independently retained history and classify every
   restore before ingress. The prepared history database and host/SQL denial do
   not detect a rollback of the independent service itself or supply current
   consent. A cooperating file lock or matching old backup cannot replace them.
3. Run governed source/provider acceptance once its exact inputs, identities,
   model, test allowance and owner approval are available.
4. Prepare the exact release and migration/restore handoff; request a bounded GCP
   build/testing window and complete joint UI tests, then fix observed issues.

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
