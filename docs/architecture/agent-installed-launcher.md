# Installed launcher and delegated credential backend

Prepared source, inactive by default. Neither installation nor a passing fixture
activates an agent, grants consent, provisions an account, or authorizes spend.
The existing application, worker and Snowflake agent route do not select this entry.

## Fixed installation and execution

After the verified interpreter/wheel and native artifact installs, run the
reviewed `scripts.install_agent_launcher` installer with the same full revision,
wheel manifest digest and native manifest digest. This installs two exact
root-owned mode-0555 scripts under `/opt/cashlessiq-agent`:

- `approved-coordinator` executes only `ciq_api.agent_single_call_installed`.
- `approved-credential-source` executes only `ciq_api.agent_installed_operator`.

Both refuse arguments, clear the environment, use the installed interpreter in
isolated mode and disable bytecode writes. The scripts are required runtime
inventory entries. Previous four-root runtime records must be regenerated and
independently reviewed; a missing or modified launcher is rejected. Installation
refuses existing destinations, never repairs a partial install, and never starts,
enables or reloads a unit. The pinned portable interpreter omits newer Linux seal, memfd and pidfd Python
interfaces. A fixed Linux x86-64 ABI adapter uses actual kernel syscalls through
the accepted host's fixed libc, and the documented UAPI seal command values.
There is one implementation; unsupported hosts and kernel errors deny without
retry. There is no temporary-file, software-seal or numeric-PID signaling fallback.
The package job exercises real sealed memory, original pidfd signaling with signal
zero, and waitid of its original public dummy child using the installed interpreter.
The actual joined Linux fixtures also use this adapter. OS/libc provenance remains
an independent deployment prerequisite.
The runtime must subsequently be on an actual read-only
filesystem and mount, as required by the existing runtime gate.

The coordinator first acquires its original PID-1-supervised 38-second unit.
Only then does it open fixed root-custodied configuration and connect the
credential source. Configuration, source and backend ownership are retained
before acquisition can fail, and released before the original boundary closes.
No caller-selected executable, Python module, endpoint discovery, credential
file, environment fallback, ADC, metadata token, static service-account key,
retry or refresh is supported.

## Independent administrative enrollment

An independent administrator must create `/etc/cashlessiq-agent` and these
root:root mode-0600 regular, single-link files, outside product backups:

- `single-call.json`, schema `ciq-installed-enrollment-v1`.
- `runtime.json`, the separately reviewed canonical installed runtime inventory.

The exact JSON schema is enforced by `InstalledEnrollment.load`. It selects the
full v2 pin, ordered writer/recovery/host SQL profiles, GCS witness profile,
explicit CA PEMs and SHA-256 pins, witness service account, runtime revision and
manifest/record digests, original ready-history digest, current host boot UUID,
reviewed `/usr/lib/os-release` digest, and the separate operator unit/invocation.
No passwords, delegation token, provider token or clinical plan belongs there.
The installed reader retains original file/parent handles and rejects replacement,
even if replacement bytes match. A new boot needs fresh administrative acceptance.

These files are **trusted administrative input**, not self-authenticating
approval. A matching OS-release digest is not kernel/image attestation. Before
accepting them, independently establish current exact-pin consent, reviewed build
and OS provenance, serialized root/manager custody, exclusion of remounters,
backing-store writers, dumps, snapshots and live-memory cloning. The entry checks
observable boot/OS/file identity, disabled swap, zero soft/hard core limit,
`suid_dumpable=0` and the original boundary on admission. The independent SQL
claim and current outside witness remain mandatory; retained local data cannot
approve a restore. Protection against a privileged party restoring both independent
stores or cloning live memory is outside this design.

## Short-lived source and real backend

The credential source runs in its own fresh root Type=exec original unit with the
same 38-second/no-restart/recursive-kill policy. Its MainPID and original invocation
must match protected enrollment. Set LimitCORE=0, no swap, UMask=0077, null stdout
and stderr, and deliver one bounded JSON object through private stdin over an
approved encrypted operator connection. Do not put secrets in argv, environment,
files, shell history, terminal logs, chat, the Git repository or build artifacts.
There is no always-on issuer service. The source never creates its parent
`/run/cashlessiq-agent` (root:root 0700), adopts a stale socket or starts another unit.

Its private input contains exact `pin_sha256`, `enrollment_sha256`, `credentials`
(`expires_at`, three ordered `passwords`, `delegation_token`) and `material`
(`custody`, `provider_token`). All values must already be independently approved.
For an approval that names Anthropic, `material` holds `anthropic_access` (reviewed identifiers, not secret) in place
of `provider_token`, and the source fetches a short pass itself before opening its socket. See
[the pass](agent-source-mapping.md#a-10-minute-anthropic-pass-with-no-stored-key--2-january-2027).
Before reading stdin the source verifies its own external bound and dump/swap
conditions. It exclusively creates mode-0600 `operator.sock`, accepts once,
authenticates the original coordinator's root kernel peer and current unit, and
serves only two ordered challenges. Replies transfer anonymous root-0600,
non-inheritable, fully sealed memory FDs with exact request digests and original
kernel sender credentials. Wrong identity, ancillary handles, challenge, shape or
seals fail without retry; every received handle is closed. The source waits for
client closure or its external deadline, then removes only its original socket.

The backend does not administer PostgreSQL roles. A separate administrator must
pre-issue three narrow login passwords with the same exact whole-second
`VALID UNTIL`, leaving 45–120 seconds at verification. Install inactive
`deploy/agent-history/credential-lease.sql` after connection.sql and grant only its
exact function to the three already enrolled restricted runtime principals.
It checks the real TLS/SCRAM identity and exact server-side password expiry in
three separate committed transactions. It cannot change roles, grants or consent.

Only after all three proofs does the backend make one fixed TLS POST to Google's
IAMCredentials `generateAccessToken` API for the independently selected witness
service account in `cashlessiq-dev-rush`, requesting 120 seconds and the storage
read/write OAuth scope. Supply a separately obtained short-lived delegation token
with permission to mint **only that service account**. Restrict the account's
storage IAM permissions to the accepted witness object; an OAuth scope is not an
IAM restriction. The returned Google token must outlive the selected SQL expiry.
The delegation token never enters the resulting credential capsule. The existing
issuer binds the grant to its fresh nonce and original invocation before sealing
and actual broker delivery. Its two-second issuance bound and PID 1's 38-second
attempt bound remain unchanged; remote latency failure does not relax them.

Clinical plan, provider token and journal access are requested by the coordinator
only after the independent host claim commits. The original native role gates,
receipt-history barriers, outside CAS/SQL commit ordering and human review
protections remain in force.

## Acceptance and owner setup gate

Portable tests cover issuer/backend ordering, strict IAM responses, installed
selection and cleanup, exact enrollment and original-file substitution. Disposable
root Linux CI checks real seals/SCM_RIGHTS/kernel credentials. Disposable PG17 CI
checks actual TLS/SCRAM and exact VALID UNTIL acceptance/denial. The Debian package
job installs/verifies both fixed scripts and checks argument refusal without
starting an agent. Existing joined native fixtures remain synthetic for the cloud
identity/platform/witness and do not establish installed off-host acceptance.

**Still required before any live attempt:** select/provision the independently
administered PostgreSQL history store, restricted GCS witness object and delegated
IAM identity; accept the host/enrollment and sealed private delivery; run the two
installed entries under their real original units; prove the full native journey,
expiry/rollback/ack-loss/cleanup behavior and off-host recovery. Obtain owner
approval of exact provisioning/build/test costs and window first. Keep the agent
inactive and GCP VM stopped until then. No current cloud setup or live acceptance
is implied by this source change.

Dated deployment status: the separately approved 16 December history-only setup
provisioned the private SQL host and empty witness bucket/IAM, then stopped both
VMs. It did not install these execution entries or accept authenticated live
composition. See the [next acceptance plan](../../deploy/agent-history/off-host/ACCEPTANCE-PLAN.md)
for the namespace correction, dedicated delegator, retained original artifacts
and remaining installed-journey gates. Another paid test needs a new approval.
