# CashlessIQ

CashlessIQ is a cashless pre-authorisation review application with deterministic
calculations, policy evidence and human approval. The current private synthetic
MVP runs on Next.js, FastAPI and PostgreSQL. The original Snowflake Cortex Agent
prototype is retained; connecting it to new product requests is the next
intelligence milestone. It never asks an LLM to calculate money.

On 2 November, the first private GCP test passed all 18 deployed browser checks
and a separate manual correction/review journey. On 24 December the kept preview
was [upgraded to current source](docs/product/gcp-upgrade-2026-12-24.md) with its
earlier records intact. The VM is stopped between approved testing windows. See the [current delivery status](docs/product/delivery-status.md),
[short engineering overview](docs/product/engineering-overview-2026-11-03.md),
[stable private address](docs/product/stable-private-domain.md) and
[agent integration sequence](docs/architecture/product-agent-integration.md).
The [read-only synthetic comparison panel](docs/architecture/agent-result-view.md)
now connects existing fake status/results to medical-officer request and review
screens in source. The [comparison request workflow](docs/architecture/agent-request-intent.md)
also saves medical-officer requests in a held queue, with duplicate and stale
version checks. A [restricted one-shot bridge](docs/architecture/agent-request-execution.md)
now connects saved intent to the separate synthetic executor and app result in
disposable acceptance. Deployed activation and live-provider integration remain
separate work; the code is in the deployed release but remains inactive there.
The [one-shot clinical runner](docs/architecture/agent-claim-runner.md) prepares
private credential delivery and bounded process startup for one saved intent.
The [one-shot custody runner](docs/architecture/agent-custody-runner.md) prepares
the separately assigned original custody process and its fixed synthetic child.
The [bounded receipt runner](docs/architecture/agent-receipt-runner.md) prepares
separate-UID receipt startup against existing retained history, without resets.
The [manual service supervision examples](docs/architecture/agent-service-supervision.md)
prepare external resource ceilings and whole-cgroup shutdown, without deployment.
The [installed-service private-plan checks](docs/architecture/agent-service-credentials.md)
connect those exact policies to packaged modules in disposable Linux acceptance.
The [complete synthetic service journey](docs/architecture/agent-service-journey.md)
connects HTTP intent, restricted claim/custody, the separate receipt UID and
validated HTTP result under the same limits, including conservative held cases.
The inactive [agent comparison contract](docs/architecture/agent-comparison-contract.md)
has 146 offline golden/fault checks. The inactive
[fake-only database ledger](docs/architecture/agent-run-ledger.md) adds 90
PostgreSQL crash/concurrency checks and ten populated encrypted recovery cases.
The [source mapping review](docs/architecture/agent-source-mapping.md) has 122
offline validation checks and records integration gaps. The inactive
[fake executor](docs/architecture/agent-executor-boundary.md) adds 56 offline
process/protocol and 13 PostgreSQL integration checks, plus disposable container
isolation. The [fake admission quarantine](docs/architecture/agent-admission-quarantine.md)
adds a default-closed epoch and separately retained single-use test receipts.
The inactive [principal-bound capture package](docs/architecture/agent-controller-capture.md)
prepares the first restricted database read. Its separate
[reservation package](docs/architecture/agent-controller-reservation.md) adds exact
fake allowance holds and unsubmitted leases without direct runtime table access.
It grants no submission/refund authority and does not replace the owner-connected
fake ledger. Later inactive packages below add restricted submission, publication
and recovery. Production receipt/secret custody and live source/transport remain;
deployed workflows use deterministic rules.

The inactive [receipt observer](docs/architecture/agent-receipt-observer.md)
compares independently read, epoch-wide submission history with retained fake
custody through a separate restricted identity. The later inactive
[custody checkpoint extension](docs/architecture/agent-custody-submission.md) keeps
independent history verification and the checkpoint on one custody transaction,
with an original-instance single-use external issue marker. Its
[fixed fake exchange](docs/architecture/agent-custody-dispatch.md) now stays inside
that original custody process, with fresh bounded deadlines and no returned
execution permission. The later [private publication extension](docs/architecture/agent-custody-publication.md)
validates the original response under fresh clinical locks and saves a private
comparison with atomic accounting; submitted heartbeat preserves the original
fence/deadline. [Conservative restricted recovery](docs/architecture/agent-custody-recovery.md)
retains submitted uncertain cost and releases unused reservations only with
agreeing full history. The [restricted encrypted restore suite](docs/architecture/agent-custody-restore.md)
adds the fourteen populated journeys through separately authenticated commands;
production restore/custody and real source/provider integration remain unfinished. No human review is finalized by
these inactive fake-only commands. The later
[installation and retirement rehearsal](docs/architecture/agent-controller-installation.md)
checks effective PUBLIC/default ACLs, exact command/definer permissions and
credential revocation/rotation in disposable CI; it enables no deployed authority.
The [Linux fake receipt peer](docs/architecture/agent-receipt-peer.md) separates
retained-file ownership from the coordinator and checks both OS identities before
receipt transfer. Its combined disposable acceptance now joins actual restricted
database logins, bounded fake exchange, private publication and conservative
recovery. Its [encrypted restore checkpoint](docs/architecture/agent-receipt-peer.md#combined-encrypted-restore--23-november)
also keeps original receipt history across older database backups and forbids
replay or uncertain-allowance release. Production custody, secret delivery and
governed source/provider integration remain open. This work stays inactive.

## Retained Snowflake prototype

The system combines staged pre-authorisation PDFs, Cortex document extraction,
a `MEMBER_360` semantic view, policy clauses in Cortex Search, deterministic
Snowpark tools backed by a pure-Python rules core, a Cortex Agent, and a
container-runtime Streamlit reviewer console. See
[the build plan](docs/build-plan.md) and the Phase 1 architecture document at
[docs/architecture.md](docs/architecture.md).

The decision path is deliberately split: Snowpark procedures call a pure-Python
rules core for waiting periods, sublimits, payable amounts, and SLA state;
Cortex Search retrieves policy evidence; the Cortex Agent orchestrates those
tools and returns strictly validated JSON. The reviewer remains responsible for
the final action, and `DENY` is not part of the output contract.

## Local setup

Requirements: Python 3.11, Snowflake CLI, CoCo CLI, and a Snowflake connection
named `cashlessiq` in `~/.snowflake/connections.toml`. Never put credentials in
this repository.

```bash
python3.11 -m venv .venv
. .venv/bin/activate
python -m pip install -e ".[dev]"
make test
make lint
```

Review the 10-credit warehouse resource-monitor quota and every
`VERIFY WITH COCO` marker before running account setup. The trial's dollar
balance is not a Snowflake credit quota, and Cortex/serverless usage needs a
separate budget. Then run `make setup` twice to prove idempotency.

## Tests

`make test` runs the pure-Python contract tests. `make lint` runs Ruff. No
Snowflake account is needed for either command.

## Build and deploy

Run phases in order against the `cashlessiq` Snowflake connection:

```bash
make setup       # account objects; safe to run twice
make data        # fixed-seed CSV/PDF data and public policy source
make documents   # extraction, clauses, search, semantic view, acceptance gate
make agent       # deterministic procedures and Cortex Agent
make deploy      # container Streamlit app and restricted caller grants
make eval        # all 30 golden cases into EVAL tables
```

The historical reviewer-console address is:
[CashlessIQ in Snowsight](https://app.snowflake.com/me-central2.gcp/ca31605/#/streamlit-apps/CASHLESSIQ_APP).

## Prototype measured results

The recorded 30-case live-agent evaluation produced 30/30 schema-valid decisions,
27/30 correct outcomes, 29/30 correct payable amounts, 55% strict citation
recall, and 41.4-second average latency. See
[docs/evaluation.md](docs/evaluation.md) for the documented gaps.

## Demo and governance

- [Three-minute demo script](docs/demo-script.md)
- [Dataset and policy-source register](docs/datasets.md)
- [CoCo prompt and approval playbook](docs/coco-playbook.md)
- [Human-reviewed policy rules](docs/policy-rule-review.md)

The three demo personas are medical officer, processor, and auditor. Snowflake
masking policies and restricted caller rights give them different visibility and
actions. The policy-onboarding skill requires an explicit human-approved diff
and rejects unsupported executable rule types.

## Project status

The hackathon submission is complete. Active work is product development;
video, deck, and submission packaging are no longer active milestones.
Product P0 is approved, and P1 engineering CI passes. Rushikesh approved
deferring interviews to begin the read-only P2 synthetic alpha; workflow
assumptions remain unvalidated and real patient data is not permitted.
The Snowflake/Streamlit setup above describes the retained prototype; the new
product workspace runs independently as described below.

## Product direction

For the current phase, completed work, remaining gates and next steps, use the
[product progress checklist](docs/product/progress.md).

The productization plan preserves the deterministic rules core and human
approval gate while separating the production web application, workflow API,
asynchronous workers, and Snowflake intelligence services. Start with the
[product requirements](docs/product/product-requirements.md),
[target architecture](docs/architecture/target-architecture.md), and
[migration plan](docs/architecture/migration-plan.md). Product Phase P0 status
is tracked in the [P0 checklist](docs/product/phase-p0-checklist.md).
P0 is approved; P1 progress is tracked in the
[P1 checklist](docs/product/phase-p1-checklist.md). Before restructuring, preserve
the [migration contracts](docs/architecture/contract-versioning.md) and follow the
[Snowflake budget plan](docs/product/snowflake-budget.md).

### Product workspace and private testing

The current focus is **private owner/engineering testing before a customer MVP**.
Use the [joint acceptance checklist](docs/product/owner-preview-acceptance.md)
to keep engineering results and Rushikesh's human feedback separate. The first
approved GCP test completed on 2 November with synthetic request intake, policy
authoring/approval/activation, background assessments, uploads and human review.
All 18 browser checks passed; the [test receipt](docs/product/gcp-first-run-2026-11-02.md)
records the manual journey, memory observations and verified early VM shutdown.

The public [CashlessIQ demo](https://cashlessiq.hulage.in) remains a fixed-example
prototype. `cashlessiq-test.hulage.in` is configured for the private application,
but its connector is inactive while the VM is stopped. New paid test windows
require owner approval; no daily automatic start is configured. Keep Docker
Desktop off on the operator Mac during ordinary engineering work; use offline
checks and disposable CI runners. The deployed application currently makes no
Snowflake or AI calls. Governed live-source and agent integration remain open.
The earlier [Mac preview package](docs/product/mac-owner-preview.md) remains an
optional route, not a prerequisite to keep developing.
The [case queue](http://localhost:3000/cases) now supports read-only exploration
of three golden scenarios, calculation traces, and policy source references.
See the [P2 checklist](docs/product/phase-p2-checklist.md) for scope and limits.
The local **UI preview** navigation opens `/source-preview`: authenticated,
fictional fixtures for saved, missing, query, referral and unavailable states.
Choose **Evidence** to try the clause-register ID/title filter, result count,
clear-filter state and page links. These fictional Example.org PDF links are
placeholders, not real policy documents or validated supporting evidence.
It exercises v2 presentation only, not source/API parity or tenant isolation;
it never calls Snowflake and returns 404 outside local/local-auth mode.
`npm run test:client` checks the not-yet-connected v2 HTTP-client boundary using
injected responses only; no browser, server or Snowflake credentials required.
`make product-test-source-ui` additionally exercises the gated source screens
through a real temporary API and PostgreSQL memberships with fake source gateways.
It uses ports 3003/8003 and disposable test identities; normal startup and the
public website remain unchanged. See the local-development guide for boundaries.
The stack runs Next.js, FastAPI, PostgreSQL, and Redis locally. It does not call
Snowflake or AI services. Stop it with `make product-down`; local database data
is retained. See [local development](docs/architecture/local-development.md)
for tests, generated API contracts, and identity configuration.
For an engineering test run, `make product-test-session` checks Mac headroom,
runs bounded API and browser checks, and attempts to stop the CashlessIQ stack
afterward, including when a check fails. A cleanup failure is reported and
requires a status check. It does not keep the app open for manual use.
