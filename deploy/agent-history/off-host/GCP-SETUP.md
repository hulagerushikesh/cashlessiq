# Small dedicated GCP history host: setup and cost proposal

Prepared 16 December 2026. The owner subsequently approved the first **one-hour
history-only setup** at these estimates, with immediate stop on completion.
See the [dated setup result](SETUP-RESULT-20261216.md) for executed scope and
remaining acceptance. That window does not authorize another start, a combined
test, a build or provider activation. The agent remains inactive. This runbook
does not execute commands or replace the [acceptance gates](README.md).

## Resource selection

| Item | Proposed setting |
| --- | --- |
| Project | `cashlessiq-dev-rush`, explicitly selected on every command |
| History VM | `ciq-history-test`, on-demand `e2-micro`, 1 GiB RAM, shared CPU |
| Location | `us-central1-a`, same zone and custom VPC as the existing preview |
| OS | Debian 12 amd64, exact image `debian-12-bookworm-v20261215` in `debian-cloud`; recheck availability before execution, do not substitute a moving family |
| Disk | One 10 GiB zonal `pd-standard` boot/data disk, retained on VM deletion; no automatic snapshots |
| Network | Existing `ciq-preview-us-central1` subnet; automatically allocated private IPv4, enrolled after creation; no external IP, attached service account or cloud scopes |
| Administration | Owner's authenticated IAP SSH connection; OS Login, blocked project SSH keys, no public SSH; no product/CI administrator credential on the history host |
| SQL | PostgreSQL **17**, narrow manual service, TLS/SCRAM; initial remote TCP denied |
| Witness | New flat-namespace, regional Standard bucket in `us-central1`, separate from build/product/SQL backup storage; unique name selected and recorded privately |
| Witness retention | Uniform bucket access, public access prevention, explicit seven-day soft delete, versioning off; no automatic deletion/rollback of the active checkpoint |
| Witness identity | New dedicated service account, exact-object get/create/delete only; never attached to either VM; no user-managed key |
| Delegation | Only `iam.serviceAccounts.getAccessToken` on that witness service account for the accepted operator; no project-wide token-creator binding |
| Runtime bounds | First setup: history VM at most **3,600 seconds**, STOP, no automatic restart/start schedule; stop early and verify `TERMINATED` |

One small host is enough to try the sparse synthetic history workload; actual
memory, disk and TLS latency acceptance is still required. A capacity failure
means stop and report, not silently resize. This database is separate to preserve
history during execution-host/product restores, not to handle customer load.

The same project/owner is still a shared administrative trust boundary. Separate
VMs, IAM identities and backup scopes do not protect against an owner deliberately
rewriting both the SQL store and witness. Excluding that action and live-memory
clones remains an explicit custody assumption.

## Estimate before discounts and tax

These are public USD list prices checked on 16 December 2026, not a bill quote,
hard cap or assumption of free-tier eligibility. Local-currency SKUs, taxes,
account-wide allowances and other projects' consumption can change the bill.

| Charge | Rate used | Proposed usage / estimate |
| --- | --- | --- |
| New history VM compute | $0.008376428/hour | 1 hour: **$0.0084**; 4 hours: **$0.0335** |
| New history disk | About $0.04/GiB-month | 10 GiB: **$0.40/month**, prorated while retained, including when stopped |
| Witness storage | About $0.02/GiB-month | Model up to 1 GiB total live + soft-deleted data: **$0.02/month**; actual bytes determine cost |
| Witness requests | Class A $0.005/1,000; Class B $0.0004/1,000 | Example allowance of 1,000 each: **$0.0054**, rounded to $0.01 for planning; no enforced request cap |
| History public IP / NAT | Neither provisioned | **$0** for those resources |
| Existing app VM compute | $0.016752855/hour | Stays stopped for the first setup; future 4-hour run: **$0.0670** |
| Existing app ephemeral IPv4 | $0.005/hour while running | Future 4-hour run: **$0.0200** |
| Existing app disk | About $0.04/GiB-month | Existing 20 GiB: **$0.80/month**, already retained |

The first **one-hour history-only** setup models about **$0.02 compute + witness
requests**, plus new retained disk/storage of about **$0.42/month**. Counting a
whole first month of that new storage gives about **$0.44**, before the extras
below. Existing app storage is additional, not a new charge caused by this plan.

For a later separately approved **four-hour combined test**, both VMs plus the
app's ephemeral IPv4 total **$0.1205**, approximately **$0.12**, before storage
and extras. Running that combination four hours on each of 30 days would be
**$3.62 active usage + $1.20 for both disks = $4.82/month**, before witness storage,
requests and the extras below. This is a usage illustration, not approval for
daily starts. The new history host alone at that schedule is about $1.41/month
including its disk, before witness usage and extras.

Not included in those subtotals: internet/IAP data transfer, retained build
artifacts and images, logs, future snapshots/restore disks, taxes, foreign-exchange
effects, or existing account resources. Private VM-to-VM traffic within the same
zone and VPC has no data-transfer charge. No Cloud Build, Cloud NAT, load balancer,
Cloud DNS zone, managed database, KMS key or larger VM is requested in this stage.
A separately needed paid build or recovery snapshot requires another estimate
and approval before use. Budget alerts do not stop billing.

Pricing references:
[E2 shared-core pricing](https://cloud.google.com/products/compute/pricing/general-purpose),
[standard persistent disk](https://cloud.google.com/compute/disks-image-pricing),
[IPv4 and same-zone networking](https://cloud.google.com/vpc/network-pricing),
[regional Standard storage and operations](https://cloud.google.com/storage/pricing),
[IAP pricing](https://cloud.google.com/security/products/iap).

## Preparation before starting the paid clock

1. Retain the accepted source revision, review archive and original successful
   CI references. This infrastructure plan does not accept a different runtime.
   Preserve the existing app VM's stopped state and deployment.
2. Prepare an independently verified Debian 12 amd64 PostgreSQL 17 dependency
   bundle on a disposable public CI runner, not on the owner's Mac or a new GCP
   build host. Use Debian and the official PostgreSQL repository's signed indexes,
   record exact package versions/hashes and signature verification, and include
   the full transitive dependency closure for the selected image. Do not use the
   unversioned `postgresql` metapackage. Block package service auto-start and default
   cluster creation in the installation fixture. Prove network-disconnected install
   and server version/configuration before the VM is created. This disposable
   preparation gate passed; see the
   [verified package record](OFFLINE-POSTGRES.md). Recheck its original hashes and
   freshness before use. The minimal Debian fixture is not the exact GCE image;
   the actual target's offline package plan remains an installation gate.
3. Transfer that public bundle through explicit IAP SSH/SCP after approved boot,
   checking hashes on the target before installation. IAP supports private-only
   VMs; it does not supply package repository internet access. Do not work around
   a missing dependency by adding public IP, NAT, a proxy or broad egress. No
   database/CA private key, password, token or owner media goes in CI artifacts.
4. Review effective project/inherited IAM and network policy, not just this
   runbook. Already-enabled APIs do not imply permission to change resources.
   Select the independent administrator/recovery custody and exact witness object
   scope privately. Keep SQL CA private keys off both VMs and out of backups.
5. Before approval/execution record the exact start window, allowed elapsed time,
   resource names, retained storage and that day's previous active usage. No
   start may extend the four-hour daily working window by resetting the timer.

## Network rules to prepare before VM creation

Use the new VM's dedicated target tag `ciq-history-test`, never an all-VM SQL
allow rule. Inspect effective/hierarchical rules before accepting these priorities.

| Direction | Priority | Rule |
| --- | --- | --- |
| Ingress | 900 | Allow TCP 22 only from IAP `35.235.240.0/20` to the history tag |
| Ingress | 900 | Prepare **disabled** TCP 5432 allow from the independently rechecked coordinator's private IPv4 `/32` to the history tag |
| Ingress | 1100 | Deny other IPv4 ingress to the history tag; the existing IAP-only SSH rule may still match at 1000 |
| Egress | 1000 | Deny initiated IPv4 egress from the history tag; accepted connection replies are statefully allowed |

Use an IPv4-only NIC. Account separately for platform metadata/DNS/time traffic:
VPC rules do not filter all link-local platform traffic. No attached service
account means no witness credentials can come from this VM's metadata service.
Review guest firewall, guest agent, OS Login, clock synchronization, swap/dumps
and administrator access on the actual host. A packet firewall is not host custody.

Keep TCP listening disabled during installation. After SQL/certificate/ACL
acceptance, bind only the enrolled private IPv4 and enable only the narrow /32
rule; verify plaintext and unapproved source/role rejection. TLS name verification
uses the protected profile's host name plus hostaddr, so this plan needs no paid
DNS zone. Do not open 5432 to IAP, a subnet, product users or the public internet.

## Post-approval execution and acceptance

Provisioning is deliberately not automated by this document. After the verified
dependency bundle and explicit owner spend/window approval, a reviewed VM create
request must include the exact image and these settings:

```text
name: ciq-history-test
project: cashlessiq-dev-rush
zone: us-central1-a
machineType: e2-micro
imageProject: debian-cloud
image: debian-12-bookworm-v20261215
bootDisk: {sizeGiB: 10, type: pd-standard, autoDelete: false}
subnetwork: ciq-preview-us-central1
externalAddress: none
serviceAccount: none
scopes: []
tags: [ciq-history-test]
shielded: {secureBoot: true, vTPM: true, integrityMonitoring: true}
metadata: {enable-oslogin: TRUE, block-project-ssh-keys: TRUE, serial-port-enable: FALSE}
automaticRestart: false
maxRunDurationSeconds: 3600
instanceTerminationAction: STOP
```

Creation starts billing immediately. Verify actual API readback, original resource
identity, absence of external address/service account and effective STOP policy
before package or credential work. Do not assume a submitted request succeeded.
Install with TCP/service auto-start disabled. Apply the deny-first server inputs,
reviewed TLS and private log policy; record original identities outside the app.

Install SQL in this order: `history.sql`, `connection.sql`,
`credential-lease.sql`, `authority.sql`, `witness.sql`. No product migration or
restored application configuration may grant authority. Enroll distinct restricted
principals disabled; no owner fallback, product role membership or SQL-admin
password in the launcher. Do not enable consent or issue a real provider token.

Create the new witness bucket only under the same approval. Explicitly select
retention settings and inspect inherited grants. Bind a reviewed custom storage
role with exactly get/create/delete and an exact-object resource-name condition;
no list, bucket admin, restore or wildcard prefix. The ordinary product and SQL
identities must lack this access. Bind a getAccessToken-only custom issuer role
on the witness service account, not on the project. Acceptance must prove allowed
exact-object access and denial on another object and bucket. Never claim IAM
revocation is an immediate protocol fence. No long-lived service-account key.

First-stage success means installed PostgreSQL 17, accepted local server identity,
deny-first network/ACL configuration and reviewed witness/delegation provisioning.
The existing app VM remains stopped. Remote SQL expiry proofs, real two-unit
credential handoff, Google minting, native journey, rollback/lost-ACK and host-loss
tests remain a subsequent separately approved combined test. The unchanged issuer
two-second bound must pass on the actual network; do not increase it to hide
latency. There is no real Snowflake/provider activation in this setup approval.

On error or completion stop the history VM immediately and verify actual
`TERMINATED`; record start/stop timestamps, elapsed usage and retained objects/disks.
Do not automatically retry a start, delete evidence, reset a pending checkpoint
or destroy retained disks. If setup cannot finish inside one hour, stop and report
what remains. No new paid resources may be added to finish silently.

Operational references: [IAP TCP forwarding](https://docs.cloud.google.com/iap/docs/using-tcp-forwarding),
[PostgreSQL's Debian repository](https://www.postgresql.org/download/linux/debian/),
[VM runtime STOP](https://docs.cloud.google.com/compute/docs/instances/limit-vm-runtime),
[GCS soft delete](https://docs.cloud.google.com/storage/docs/soft-delete).
