# Upgrading the private preview safely

Prepared 24 December 2026 and carried out the same day after the owner approved
one build and one 60-minute window. Both are used: see the
[live upgrade record](gcp-upgrade-2026-12-24.md). **Nothing here is approved for
another run.** A later upgrade needs the owner's clear yes to its own stated cost.
Fictional data only; a successful run is not readiness for real patient claims.

The sections below describe the position before that upgrade. Reuse the steps for
the next release with its own revision, digests, schema and cost.

**2 January 2027:** the helper and its free rehearsal now go from the release that is really on the preview
(`dc58704bbaa4`, schema `0005_agent_admission`) to `0006_synthetic_input`, which adds one empty table. The preview
itself has not been upgraded.

## Why this is not just "deploy the new images"

The stopped VM holds release `79408862a154` with its database on schema
`0003_mvp`. Current source adds two migrations (`0004_agent_ledger`,
`0005_agent_admission`: five new, empty tables for the inactive agent).

- Starting newer images migrates the kept database immediately, with no backup.
- Those migrations are forward-only by design.
- The deployed release refuses the newer schema, so putting the old images back
  leaves the preview down. **Images and database have to go back together.**
- The VM's registry sign-in has expired, so new images cannot be pulled with it.

The runtime helper used to offer `--replace`, which walked straight into this.
It is removed. `scripts.gcp_preview_upgrade` is the only supported path.

## What is prepared

| Need | How it is met |
| --- | --- |
| Exact image build | `scripts.package_gcp_build_source` packages only committed build inputs from Git. No tests, docs, credentials, output or media can enter. |
| Registry sign-in | `fetch` uses the VM's own read-only identity: a short-lived token, held in a private temporary file and removed. No password or key is copied to the VM. |
| Migration | `upgrade` stops the app, backs up, **restores that backup and compares every table**, migrates, then requires every earlier table to be unchanged and the five new ones empty. |
| Failure | Before migration, the old release stays selected. After it, the app stays stopped until rollback. |
| Rollback | `rollback` restores the backup beside the live database, checks it, swaps the two and starts the old images. The newer database is renamed and kept. |

Rollback returns the preview to the moment of upgrade. Anything saved afterwards
stays only in the renamed database. Backups stay on the VM disk; losing the VM
loses both, which is acceptable for fictional data only.

## Rehearsal evidence

The [rehearsal of 24 December](https://github.com/hulagerushikesh/cashlessiq/actions/runs/51538550565)
ran the same helper on a disposable GitHub runner, with no cloud account:

- Both releases were built from packaged source and pulled by exact digest from a
  password-protected registry that refuses anonymous pulls.
- The deployed release was filled by its own 18 browser checks, then upgraded:
  17 tables backed up, restored and matched; 254 earlier rows unchanged.
- The current release reopened the earlier completed workflow and passed its
  own 18 browser checks on the upgraded database.
- The old release refused the upgraded database, as expected.
- Rollback restored all 17 tables, and the old release reopened the same workflow.

The app was down for about 45 seconds during the upgrade and 35 during rollback.
Expect the small VM to be several times slower. The rehearsal rebuilt the deployed
revision from source with current base images; it did not use the exact images in
the cloud registry. It reruns whenever migrations, seed data, images, Compose
files or these helpers change.

## Step 1 — one build (needs approval)

At most 15 minutes on Cloud Build's `e2-standard-2`; the last one took 2½. Charge
is at most **US$0.09** at [US$0.006 per minute](https://cloud.google.com/build/pricing),
and the monthly free minutes may cover it. The VM stays off.

```sh
python3 -m scripts.package_gcp_build_source create
python3 -m scripts.package_gcp_build_source verify PATH_TO_ARCHIVE

gcloud builds submit PATH_TO_ARCHIVE \
  --project=cashlessiq-dev-rush --region=us-central1 \
  --config=deploy/gcp-preview/cloudbuild.yml \
  --substitutions=_REVISION=FIRST_12_OF_COMMIT \
  --service-account=projects/cashlessiq-dev-rush/serviceAccounts/ciq-preview-builder@cashlessiq-dev-rush.iam.gserviceaccount.com \
  --gcs-source-staging-dir=gs://cashlessiq-dev-rush-build-source/source \
  --machine-type=e2-standard-2 --timeout=900s

gcloud builds describe BUILD_ID \
  --project=cashlessiq-dev-rush --region=us-central1 \
  --format='value(status,substitutions._REVISION,results.images[].name,results.images[].digest)'
```

Accept only `SUCCESS`, the expected revision and two new `sha256` digests. If it
fails, stop: a second build is a new approval.

## Step 2 — one VM window (needs approval)

Existing `ciq-private-test`, e2-small. Running cost is about **US$0.022 per hour**
([VM](https://cloud.google.com/products/compute/pricing/general-purpose) plus
[external IPv4](https://cloud.google.com/vpc/network-pricing)), before traffic,
logs and tax. The disk already accrues storage while stopped.

The VM currently stops itself after 30 minutes. Earlier test-only windows used 12
to 32 minutes, so an upgrade plus tests plus a possible rollback does not fit
comfortably. The proposal is a **60-minute limit**, changed while it is stopped:

```sh
gcloud compute instances set-scheduling ciq-private-test \
  --project=cashlessiq-dev-rush --zone=us-central1-a \
  --max-run-duration=60m --instance-termination-action=STOP
```

| Minute | Action |
| --- | --- |
| 0–5 | Start; run the live checker; record the start in the existing usage ledger. Copy the new runtime bundle through IAP, compare its SHA-256 and extract it to a **new** private directory. Copy `.env.owner-preview.local` from the old directory (mode 0600). |
| 5–12 | `fetch` both exact digests. Nothing is started yet. |
| 12–20 | `upgrade` with the same digests. Note the backup directory it prints. |
| 20–25 | Loopback `/login` returns 401; sample host memory. Start the named tunnel. |
| 25–45 | Browser suite and HTTPS checks from outside, then the owner's own look. |
| by 45 | Stop testing. Roll back now if anything is wrong. |
| by 50 | Stop the tunnel and the app, stop the VM, confirm `TERMINATED` with no external address, close the ledger. |

```sh
python3 -m scripts.gcp_preview_upgrade fetch   --api-image API_DIGEST --web-image WEB_DIGEST
python3 -m scripts.gcp_preview_upgrade upgrade --api-image API_DIGEST --web-image WEB_DIGEST
python3 -m scripts.gcp_preview_upgrade rollback --backup BACKUP_DIRECTORY
```

**Stop rules.** `fetch` failing: stop the VM, nothing changed. `upgrade` not healthy
by minute 25: roll back. Rollback failing: leave the app stopped, stop the VM and
review offline; the backup and both databases are kept. If the automatic STOP
interrupts an upgrade, the next approved start begins with `rollback`, not `up`.
Do not extend the limit, resize the VM or build again inside the window.

After acceptance, keep the old images, the backup and the old release directory
until the owner agrees to remove them.

## Settled by the live window, and still open

The [live upgrade record](gcp-upgrade-2026-12-24.md) settles the registry pull with
the VM's own identity, the time, memory and disk use on the small VM, and the
named tunnel and outside browser checks against the new release.

Rollback on the real VM remains unproven. It was not needed, and has passed only
in the disposable rehearsal.
