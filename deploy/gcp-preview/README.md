# First private GCP test: operator sequence

This is a disposable, fictional-data test for the owner and engineering agent.
The dedicated project is `cashlessiq-dev-rush`. Billing linkage succeeded on
1 November after Google's quota approval. On 2 November the owner explicitly
moved the unused first build and four-hour test to today and confirmed
availability. Scoped identities, registry, regional source storage, INR cost
alerts and IAP-only network access are configured. The single approved build
succeeded; the owner and agent completed testing and stopped the preview early.
All 18 deployed browser checks subsequently passed in one uninterrupted run,
plus a manual missing-information/correction/review journey. Session/gate and
host-memory checks passed. At 09:34:46 IST on 2 November the live checker verified
TERMINATED, no assigned ephemeral IPv4 and no reserved addresses; the preserved
ledger closes today's session at 1,901 seconds. Retained disk/image/source storage
remains. The temporary preview is offline; do not restart or rebuild merely to
repeat these results. Agree the next test window before further paid operation. See the
[current first-run receipts](../../docs/product/gcp-first-run-2026-11-02.md)
for observed state and the [1 November handoff](../../docs/product/gcp-first-run-2026-11-01.md)
for quota/billing history and source checksums. The packaged `plan.json` retains
its historical preparation-only state; it is not authorization or live evidence.

The subsequent [stable private hostname handoff](../../docs/product/stable-private-domain.md)
records the configured `cashlessiq-test.hulage.in` route and inactive named
tunnel. Use its manual-start/token-file steps for the next separately approved
window; the quick-tunnel steps below remain the original first-run procedure.

**Changing to a newer release is a separate procedure.** A newer image migrates
the kept database as soon as it starts, and the old image cannot use the result.
Follow the [preview upgrade plan](../../docs/product/preview-upgrade-plan.md),
which backs up first and can return both. The steps below are for a new VM only.

The existing VM was [upgraded on 24 December](../../docs/product/gcp-upgrade-2026-12-24.md).
Its next start must use `/opt/cashlessiq-preview/releases/dc58704bbaa4`; the older
directory still selects images that refuse the upgraded database.

## Prepare offline before approval

1. Accept a single committed Git revision with the full product and private
   preview CI jobs green. Run `python3 -m scripts.check_gcp_preview_plan`.
2. After committing the runtime files, run
   `python3 -m scripts.package_gcp_preview create`. It refuses an uncommitted
   change to any packaged file. The ignored archive in `output/gcp-preview/`
   contains only the four Compose files, gateway configuration, plan and the
   runtime helpers. It contains no application source, owner video or
   credential. It includes the upgrade and rollback helper. Verify it with
   `python3 -m scripts.package_gcp_preview verify PATH_TO_ARCHIVE`.
   Exercise the VM acceptance checker with fictional data:

   ```sh
   python3 -m scripts.check_gcp_preview_instance --expect running \
     --snapshot tests/fixtures/gcp-preview/running.json
   ```

   This prints `historical_snapshot_only`; it is not cloud deployment evidence.
3. Record the accepted commit, archive SHA-256, proposed four-hour run window
   and an updated charge estimate. Get the owner's explicit approval before
   linking billing, enabling paid services, building or creating resources.

## Execute only after the spend decision

1. Specify `--project=cashlessiq-dev-rush` for **every** GCP CLI action; the
   machine's default project is unrelated. Link only the approved billing
   account. Set a cost alert, remembering it is not a hard cap. Create the
   reviewed network, IAP SSH rule, Artifact Registry repository and two service
   accounts: a builder with repository write and log write access, and a VM
   identity with repository read access. Do not grant project-wide Editor.
2. Submit `cloudbuild.yml` from the accepted revision using the builder
   identity and an archive from `scripts.package_gcp_build_source`; the exact
   command is in the [upgrade plan](../../docs/product/preview-upgrade-plan.md#step-1--one-build-needs-approval). Record the registry SHA-256 digest for each pushed image. A mutable
   tag is not accepted by the runtime helper. Do not build on the VM.
   Complete and accept the build before starting the VM. Keep it off during
   coding, build failures and time away from testing; reuse accepted digests
   until the code changes.
3. Create the reviewed e2-small Debian VM with a 20 GiB standard disk and only
   IAP SSH ingress. Set `--max-run-duration=4h
   --instance-termination-action=STOP` when creating it. Verify those fields on
   the created instance before proceeding. Stopping releases the ephemeral IP;
   the disk and retained images continue to accrue storage cost.
   From the operator's checkout, run the read-only acceptance check:

   ```sh
   python3 -m scripts.check_gcp_preview_instance --expect running --live
   ```

   It checks the dedicated project/instance, zone, reviewed machine type,
   four-hour duration and STOP action, active automatic-stop deadline, expected
   network/subnet, IPv4-only access and absence of attached resource policies or
   reserved external addresses. It uses only `gcloud compute instances describe`
   and `gcloud compute addresses list`, with the project fixed and prompts off.
   A missing API, absent VM or permission error fails without enabling or
   creating anything. The displayed deadline is for this start, not a daily cap.
   From the same persistent operator checkout, immediately record this first
   start using the usage commands below. Keep that ledger on the operator
   machine, outside the runtime bundle, and preserve it between testing days.
4. Install Docker Engine and its Compose plugin on the VM. Transfer the small
   archive and `.sha256` file through IAP SSH, compare its SHA-256, and extract
   into a private working directory. Run the commands below from that directory
   as the dedicated preview operator. Never copy the local development `.env`,
   source data, backup keys or owner credentials to the VM.

   ```sh
   python3 -m scripts.owner_preview prepare --origin https://pending.invalid
   python3 -m scripts.gcp_preview_runtime set-images \
     --api-image 'us-central1-docker.pkg.dev/cashlessiq-dev-rush/ciq-preview/api@sha256:REPLACE_WITH_64_HEX' \
     --web-image 'us-central1-docker.pkg.dev/cashlessiq-dev-rush/ciq-preview/web@sha256:REPLACE_WITH_64_HEX'
   python3 -m scripts.gcp_preview_runtime check
   python3 -m scripts.gcp_preview_runtime up
   ```

   `prepare` creates the private owner password and separate local database/auth
   secrets. The runtime check resolves all four Compose files and refuses a
   tag, a wrong project, an exposed backend port or a non-loopback gateway.
   `up` uses `--no-build` and pulls the exact accepted API/web digests.
   On a later start of the same VM with the same accepted digests already cached,
   `python3 -m scripts.gcp_preview_runtime up --cached-images` checks both exact
   digest references locally before using Compose `--pull never`. It fails
   before starting containers if either is missing. This avoids depending on
   an expired registry login for an unchanged build. New digests need an approved
   build, then `scripts.gcp_preview_upgrade fetch` and `upgrade`, never `set-images`
   and `up` by hand.
5. Confirm that `curl -s -o /dev/null -w '%{http_code}'
   http://127.0.0.1:3080/login` returns `401` on the VM. Download a pinned
   Linux amd64 `cloudflared` from its [official release](https://github.com/cloudflare/cloudflared/releases/tag/2026.10.5),
   verify its published SHA-256, then run its quick tunnel to **only**
   `http://127.0.0.1:3080`. The 2026.10.5 `cloudflared-linux-amd64` digest is
   `e1bc0cf084fd9e590554fe769a86b1db46701c3f847a43d902f7b974a4e16298`.
   Record the generated HTTPS hostname; do not tunnel port 3000 or 8000.
6. Set the exact assigned origin and restart only the web service. Substitute
   the actual `https://...trycloudflare.com` hostname for `HTTPS_ORIGIN`:

   ```sh
   python3 -m scripts.owner_preview set-origin --origin HTTPS_ORIGIN
   python3 -m scripts.gcp_preview_runtime restart-web
   python3 -m scripts.gcp_preview_runtime check
   ```

   Keep the owner password out of logs and URLs.
7. From a separate browser session, check anonymous denial, wrong-password
   denial, the three synthetic roles, request/policy/reviewer workflows, secure
   cookies, sign-out and the absence of exposed backend ports. Measure host
   memory under use. The bundle includes a bounded foreground sampler. On the
   VM, sample during a two-minute browser test from the other device:

   ```sh
   python3 -m scripts.measure_preview_resources --include-host -- \
     python3 -c 'import time; time.sleep(120)'
   ```

   It starts no containers. It reports service highs, Linux usable RAM, minimum
   estimated available RAM and initial/maximum observed swap use. Run this on
   the VM host, not inside a container. The Linux `MemAvailable` estimate
   includes reclaimable cache (see the [Linux counter definitions](https://docs.kernel.org/filesystems/proc.html#meminfo));
   raw `MemFree` is not a capacity verdict. Observe
   responsiveness, restarts and OOM events separately. Samples miss short peaks
   and this browser-only window excludes startup; a larger CI host's numbers
   cannot prove this VM fits. The foreground sampler exits with its command;
   it does not create a scheduled monitor or extend the VM window.
   If the 2 GiB VM is unhealthy, stop this run and review a
   larger VM and its price before changing size. Confirm the four-hour STOP
   setting is present, and verify the VM stops by that deadline if the run lasts
   that long. Stop early whenever testing finishes: stop the tunnel, then run
   `python3 -m scripts.gcp_preview_runtime down` and stop the VM. Retain or
   delete the fictional disk and images according to the agreed storage plan.
   Confirm completion from the operator's checkout:

   ```sh
   python3 -m scripts.check_gcp_preview_instance --expect stopped --live
   ```

   `STOPPING`, `SUSPENDED` and containers-down do not pass. Acceptance requires
   `TERMINATED`, no assigned external IP, no active stop deadline and no reserved
   external address in the dedicated project, including unattached reservations.
   If the VM is still stopping, wait briefly and rerun the read-only check.
   Record the completed stop in the same usage ledger before leaving or
   starting the VM again.

The initial GCP run establishes only private synthetic access and resource
fitness. It does not authorize real patient data or customer traffic.

Use at most four hours of total VM runtime per working day unless a longer
window is separately approved. There is no automatic daily start. Each start
resets the VM runtime limit, so the operator must track the day's cumulative
runtime and stop sooner after a restart. The per-start limit is not a daily
spend cap. Stopping containers alone does not stop VM billing: verify the GCP
instance is `TERMINATED` and its ephemeral external IPv4 has been released.

## Record cumulative daily usage

The read-only usage helper counts sessions across restarts in **Asia/Kolkata**,
using the existing fixed-project instance/address reads. It never starts or
stops a VM, changes a timer, enables an API or touches billing. Its reports are
an operator aid, not cloud enforcement or a bill estimate. They account only
for observed sessions; they cannot discover every intervening start/stop.

On the **first ever approved start**, after confirming that this VM has no
earlier unrecorded runtime, initialize once on the operator machine:

```sh
python3 -m scripts.gcp_preview_usage record --expect running --live \
  --initialize-no-earlier-usage
```

The default ledger is `output/gcp-preview/usage.json`, ignored by Git and
excluded from runtime/build packages. Preserve this single file; never create
a new ledger for a new day or to recover a larger allowance. The initialization
flag attests only to complete local usage history; it is not spend approval.
If earlier runtime exists, reconcile it before using a remaining-time report.

After **every later start** and **every completed stop**, respectively:

```sh
python3 -m scripts.gcp_preview_usage record --expect running --live
python3 -m scripts.gcp_preview_usage record --expect stopped --live
```

Before a proposed restart, check local history, then confirm live stopped state
with the stopped command above. A positive allowance does not authorize a new
testing window; owner spend approval remains separate.

```sh
python3 -m scripts.gcp_preview_usage status
```

For example, a recorded two-hour first session leaves two hours that day. A
second start at 12:30 India time reports `stop_by` no later than 14:30, even if
that start's cloud timer would allow four more hours. Follow the **earlier**
reported deadline and stop immediately if testing ends sooner. Zero remaining
time means no further same-day test without separate owner approval.

Runtime is counted from the VM's start timestamp through the observed
`TERMINATED` receipt, conservatively including shutdown/observation delay. An
unclosed session keeps counting even beyond its automatic deadline; timer
expiry is not proof of STOP. Repeated reads do not double-count. Midnight splits
the interval between India workdays and keeps the prior day's record. An open
session's suggested deadline also stops at the next India midnight.

The helper rejects an unrecorded restart, missing STOP receipt, reversed time,
replaced VM identity and mixing fictional/historical with live evidence.
Concurrent recording is locked; complete writes replace the file atomically.
Invalid observations leave prior history intact. Valid over-budget observations
are saved before exiting with code 2 for attention; ordinary errors exit 1.
Do not reset the ledger to clear a warning. Preserve it and reconcile gaps with
the actual VM history; the helper offers no automatic gap repair. A local status
report is not a fresh cloud observation or proof that a VM stayed stopped.

To exercise it **without GCP**, use a separate temporary test ledger:

```sh
python3 -m scripts.gcp_preview_usage record --expect running \
  --snapshot tests/fixtures/gcp-preview/running.json \
  --ledger output/gcp-preview/example-usage.json --initialize-no-earlier-usage
python3 -m scripts.gcp_preview_usage status \
  --ledger output/gcp-preview/example-usage.json --at 2026-10-29T05:00:00Z
```

These reports say `historical_snapshot_only`; never use this example ledger
for actual cloud usage. No foreground monitor or scheduled job is installed.

The instance checker records only the state observed during its two reads. It does not
stop a VM, prevent a later start, enforce cumulative daily hours, inventory all
other billable services, or verify firewall/IAM/disk settings. Those remain
operator acceptance steps. Saved snapshots are historical evidence only; use
`--live` at the beginning and end of the actual approved run. The implementation
follows Google's [VM time-limit semantics](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime)
and [Compute instance fields](https://docs.cloud.google.com/compute/docs/reference/rest/v1/instances).

## Run browser checks against the approved HTTPS preview

The same MVP browser suite can test the private deployed synthetic workspace.
After verifying the live fixed-project VM and exact tunnel origin, set
`MVP_BASE_URL` and `MVP_APPROVED_GCP_ORIGIN` to that identical HTTPS
`*.trycloudflare.com` origin or exactly `https://cashlessiq-test.hulage.in`, and
`MVP_OWNER_PASSWORD_FILE` to the separately
retrieved mode-0600 credential file. Then run
`npm run test:mvp -- --workers=1 --trace=off --timeout=240000`.
Do not put the password in a URL or command argument. Remote execution is
rejected without the exact opt-in and credentials, or for other hosts, paths,
URL credentials or unexpected ports. This opt-in does not authorize another
build, VM start, real data or customer traffic. The four-minute remote overall ceiling accommodates the long journey's
many HTTPS round trips; per-action/navigation limits remain unchanged. Traces are
off to avoid retaining authorization headers. The suite creates fictional
policies, requests and documents and should run before the owner's manual test.
