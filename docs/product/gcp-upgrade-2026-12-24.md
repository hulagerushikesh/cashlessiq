# Private preview upgraded on the real VM — 24 December 2026

The owner approved one cloud build and one 60-minute window on the existing
e2-small VM, quoted at about ₹10 in total. Both are now used and closed. The
steps followed the [upgrade plan](preview-upgrade-plan.md). Fictional data only;
this is not readiness for real patient claims.

## Outcome

| | Before | Now |
| --- | --- | --- |
| Release | `79408862a154` | `dc58704bbaa4` |
| Database schema | `0003_mvp` | `0005_agent_admission` |
| Web address | `cashlessiq-test.hulage.in` | unchanged |
| Agent | absent | five new tables; still inactive |

- Build `6a1c59f1-fb99-4915-a975-71b3b1f40570` succeeded in 122 seconds.
  - api `sha256:2de62d4743795713ccd9502ec0e868ee2783e1bf71af9dd6263b86ce2eb38b57`
  - web `sha256:b293a15b81b21b31c5a6eaa45feb7b8467bb4473f5aa8c2c875b7b40807ecbe1`
- The VM ran for 746 recorded seconds (12 minutes 26 seconds) of the 60 minutes.
- Estimated charge for both is roughly US$0.02, before traffic, logs and tax. This
  is an estimate from list prices, not a bill.

## Timeline (UTC)

| Time | Observation |
| --- | --- |
| 09:13:51 | Start requested; live check found RUNNING, 60-minute STOP and no reserved address. |
| 09:15:03–09:15:17 | Both exact images pulled in 14 seconds with the VM's own read-only identity. |
| 09:15:30–09:16:58 | Upgrade finished in 88 seconds. The app was down for about 86 of them. |
| 09:17:23 | Loopback and outside `/login` both returned 401; the named tunnel was ready. |
| 09:17:30–09:18:22 | HTTPS checks, then the workflow saved before the upgrade reopened. |
| 09:18:30–09:23:22 | Full browser suite. |
| 09:24:08–09:25:16 | App stopped and started again; the same earlier workflow reopened. |
| 09:26:08 | VM stopped. |

## What was observed

- **Backup and migration.** The backup was restored and matched on all 17 tables
  before migration. Afterwards the 16 earlier data tables were unchanged; the
  seventeenth only records the schema version and is expected to change.
- **Earlier work.** 20 earlier requests were listed and five were reopened over
  HTTPS. One completed journey, including its decision, PDF and pinned policy,
  opened in a fresh browser after the upgrade and again after the restart.
- **HTTPS.** All 42 checks passed: owner gate, origins, assets, roles, cookies,
  sign-out and caching.
- **Browser.** All 18 checks passed in 4.9 minutes with one worker and no retries.
- **Restart.** `down` followed by `up --cached-images` was healthy in 44 seconds
  with no registry sign-in and the same 1,288 rows.
- **Capacity.** The lowest available memory in any sample was 1,079 MiB on
  this 2 GB machine, and disk use was 28% after both images were pulled. No container restarted, ran out of memory or
  logged a server error. These are samples, not load guarantees.

## Shutdown

The tunnel and app were stopped and the database volume kept. The live checker
then reported TERMINATED, no external address and no reserved address, and the
usage ledger was closed. The automatic stop is back at 30 minutes. The private
address returns 530, as expected while offline; the public demo returned 200.

Kept until the owner agrees to remove them: the previous images, the previous
release directory and the verified backup at
`/opt/cashlessiq-preview/releases/dc58704bbaa4/output/preview-upgrade/b08846ea93194febbcf64bf68ddb863f`.

## Not tested

- **Rollback on this VM.** Nothing failed, so it was not needed. It has passed only
  in the [disposable rehearsal](https://github.com/hulagerushikesh/cashlessiq/actions/runs/51538550565).
- Several people using the preview at once, long running time, or loss of the VM.
  The backup is on the same disk as the database.
- The owner's own look at the upgraded preview.
- Real claims, customer sign-in, the live agent or Snowflake. None was involved.

## Next start

Run every command from `/opt/cashlessiq-preview/releases/dc58704bbaa4`. The older
directory still selects the previous images, which refuse the upgraded database.
Use `up --cached-images`; no build or registry sign-in is needed. Any new window
still needs the owner's approval.

Ignored operator receipts are in `output/gcp-preview/upgrade-2026-12-24/`.
