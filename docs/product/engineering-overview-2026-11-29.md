# CashlessIQ engineering overview — 29 November 2026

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

The completed baseline recorded here is source `cabf627`. Its
[product workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46394358354)
passed all eleven jobs, including the twenty native three-role/SQL/history/TLS
scenarios, original coordinator lease, private-input delivery, shared host coordination
and the separate read-only runtime kernel probe. The
[private preview workflow](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46393530562)
passed encrypted restore, browser reopening and cleanup at `687e716`; the two
later changed test/probe files were outside preview inputs. These are evidence for those revisions, not a
claim that later edits, the current cloud host or a live provider have been tested.
An earlier encrypted recovery run failed without an established cause; the latest
run passed with stage diagnostics. Its cause remains unconfirmed. An earlier
native run also stopped after allocating only receipt. Later pre-cleanup
diagnostics identified a receipt readiness timeout in one reproduction. Removing
unneeded SQL/ledger imports from receipt/provider startup preserved the unchanged
deadlines and passed the complete native gate. Earlier failures without those
diagnostics remain unconfirmed. One artifact setup failure also remains
unexplained; later passing runs do not establish its cause.

## Major goals still ahead

| Goal | Completion means | Current position |
| --- | --- | --- |
| 1. Complete agent integration | One reviewed synthetic attempt runs through the trusted host, three processes, restricted SQL, retained issue, HTTPS and advisory publication; failures cannot create a second call or change a human decision. | The next prepared extension assembles runtime, coordinator lease, private inputs and shared host as one session, joins the read-only runtime to the full native journey, and adds terminal SQL quarantine before recovery assessment. Its exact-source CI is required before acceptance. Independent current authority, runtime/OS provisioning, external allocation bounds, protected credential acquisition, latest off-host history and restore enforcement before ingress remain unfinished. |
| 2. Validate the governed source and provider | Current app request and approved policy match the governed source; exact provider identity/model are reviewed; citations, amounts, latency and interrupted calls are checked. | Still pending fresh source/provider acceptance. Existing captures and synthetic responses do not satisfy this goal. |
| 3. Deploy and jointly test the integrated MVP | An approved build passes migrations/restore, runs at `cashlessiq-test.hulage.in`, and owner/engineering compare suggestions with deterministic calculations and human decisions. | Hosting foundation exists. Fresh image deployment and integrated acceptance remain. A workflow-only preview can be tested before the agent is ready. |
| 4. Prepare for customers | Production identity, real-data handling/storage, malware scanning, monitoring/support and agreed operational policies pass acceptance. | Later milestone; outside the current synthetic private-testing release. Marketing/SEO and commercial rollout follow a separate product plan. |

There is no weighted backlog supporting an honest overall percentage. The useful
status is: **workflow MVP complete; live agent integration unfinished; latest
integrated deployment pending; customer launch later**. Finishing many component
checks does not make the remaining integration a small percentage or establish a
reliable launch date.

## Next engineering sequence

1. Complete exact-source acceptance of the assembled session and SQL quarantine.
   Keep the existing separate kernel mount probe and require all twenty-four
   joined native scenarios, including recovery at every START gate and runtime
   writeability loss during allocation. Host/process and input cleanup precede
   lease release; runtime handles release last. Quarantine commits before any
   history review and never re-enables an installation. The CI authority/release
   anchors remain synthetic; this is not independent production provenance.
   Keep synthetic-only execution in disposable CI and Mac Docker off.
2. Finish production host admission/allocation and protected credential acquisition. Integrate
   current consent/exclusion of nonparticipating activation, protected installed files/plans,
   original history, external process bounds and cleanup. Establish independently
   retained latest history and classify every restore before ingress. The prepared
   terminal host/SQL denial does not implement that independent detector. A cooperating file
   lock or a matching old backup cannot substitute for these requirements.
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

## Next prepared extension — independent retained-history database

The assembled-session baseline `c66f92d` passed all 11 Product jobs in
[run 46407386885](https://github.com/hulagerushikesh/cashlessiq/actions/runs/46407386885),
including 24 native joined scenarios and 77 restricted single-call SQL checks.
That is the accepted baseline; it does not make the agent active or deployed.

The next extension adds a separate inactive history database package with
restricted writer/recovery commands, monotonic predecessor-checked history,
terminal recovery fencing and protected latest-head selection. Its coordinator
commits independent denial before product quarantine and history comparison.
Exact-source CI must pass before this extension is accepted. The real-database
fixture exercises a product-only database restore; its two databases share one
disposable server and do not prove off-host durability.

The remaining major work is production authority/consent and restore detection,
independent history provisioning/retention, runtime and OS provisioning, externally
bounded host allocation/supervision, protected credential acquisition and governed
provider/source acceptance. A fresh approved GCP build/test and joint human
acceptance follow those gates. No paid resource or Mac Docker is needed for this
prepared extension. The agent remains inactive.
