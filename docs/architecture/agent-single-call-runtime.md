# Prepared manual single-call entries — 27 November 2026

The next native acceptance extension assembles runtime -> original coordinator
lease -> private inputs -> shared host through `OwnedSingleCallSession`. The
guarded fixture now owns a dedicated tmpfs in a private mount namespace and
remounts the actual filesystem read-only before runtime review/admission. All
installed interpreter/dependency/native files are within the existing inventory
scope; public changing test expectations live outside that runtime. Per-scenario
trust/DNS/fault hooks are written only between retired sessions. No inventory
limit, launch deadline, provider timeout or cleanup bound is increased.

Twenty-four scenarios retain the prior twenty journeys and add writeability loss
during provider allocation plus independent recovery signals at receipt/provider/
custody allocation. These must stop before the affected original START gate,
without a receipt issue, provider connection, SQL publication or human mutation.
An exact-source passing CI run is required before recording this extension as
accepted. The fixture's authority, selected inventory and wheel anchor are still
synthetic; its Popen allocator is not externally supervised production allocation.
It establishes real kernel/read-only/runtime composition with the full journey,
not independent build/OS provenance or production activation.

Three entries now wire the tested components. **No installer, service unit,
application route or generic worker selects them.** This is source preparation,
not an installed supervisor or approval to activate a provider.

| Entry | Exact UID/GID | Fixed private plan | Process alarm |
| --- | --- | --- | --- |
| `ciq_api.agent_single_call_runner` | 53002 custody | `/run/ciq-agent-custody/single-call.json` | 25 seconds |
| `ciq_api.agent_single_call_receipt_runner` | 53003 receipt | `/run/ciq-agent-single-call/receipt.json` | 25 seconds |
| `ciq_api.agent_single_call_provider_runner` | 53004 provider | `/run/ciq-agent-provider/plan.json` | 15 seconds |

All require Linux, isolated Python with bytecode disabled, no arguments, exact
real/effective/saved UID/GID, empty supplementary groups, zero core limits,
NoNewPrivs, no effective/inheritable/ambient/permitted capabilities and only
locale environment variables. Fixed private files retain descriptor-based
ancestor, owner, mode, size, link and duplicate-key checks. There are no stdin,
environment or CLI selectors. Errors are fixed redacted messages. SIGALRM and
SIGTERM stop the entry; the future supervisor must enforce whole-group cleanup.

The strict `ciq-single-call-custody-v1` plan contains database/login names and OIDs,
a custody-only password and the full reviewed pin. It cannot supply a host, port,
DSN, SQL schema, command, candidate, response, path, timeout or retry option.
Only loopback PostgreSQL port 5432 is used with fixed connect/statement/lock/idle
limits and NullPool. Every physical connection verifies the exact database/login
and rejects owner/privileged roles and memberships. Protected SQL checks the
independent installation, authorization and clinical scope again.

Custody constructs the exact two clients bound to the full pin and runs one
original `ProductSingleCall`. It cannot reconstruct a checkpoint, claim a generic
job, create history or read a provider credential. Engine disposal runs on all
outcomes. Success means original local advisory publication completed; it does
not reconcile usage/cost. Lost acknowledgments remain uncertain without retries.

The `ciq-single-call-receipt-v1` plan contains only the full reviewed pin. Receipt
startup checks the fixed existing journal and ancestors at
`/var/lib/cashlessiq-agent/single-call/retained/single-call.sqlite3`.
Fresh trusted provisioning now also creates the protected empty `single-call.lock`
in that directory. Every journal command and protected capture holds that
original lock while accessing history. Missing locks, unexpected entries and
pending SQLite sidecars are refused, not created or recovered by a runner.
Existing history is never automatically upgraded. The [history recovery review](agent-single-call-recovery.md#cooperation-with-actual-journal-writers)
records the cooperating-process contract and the separate host admission and
independent retention requirements.
Missing, invalid, issued or observed history prevents binding. Runtime never
provisions, repairs, deletes, adopts, resets or substitutes history.

New `serve_attempt()` uses one original listener for exactly `issue`, then
`observe`. It authenticates custody before either frame. Each accepted frame,
journal transaction and ACK keeps its two-second budget. A fixed 22-second outer
envelope includes waiting between connections for provider work; custody's
eighteen-second clinical deadline is unchanged. Status-first, observe-first,
duplicate issue, wrong identity/pin, framing faults and lost ACKs terminate the
pair. There is no reconnect loop, new listener, path unlink/rebind or recovery.
The existing `serve_once()` contract is unchanged.

Provider startup validates the existing private v2 full canonical pin before
binding. The provider identity checks that same plan and opens its provider-only
token only after authenticated complete v2 custody framing. This entry does not
open the token directly. The existing twelve-second exchange budget includes
waiting for custody; there are no retries, alternate credentials or redirects.

The destination-bearing `prepared-single-provider-call-v2` pin includes one public
IPv4 address in the full retained/IPC/SQL digest. This selects DNS-free pinned
HTTPS in the provider worker. Full canonical pin validation precedes PAT access.
The prepared native provider gate requires the same address from the trusted root
host and installs the original-cgroup TCP/443 allowlist before Python; missing or
mismatched configuration cannot fall back to DNS. Original v1 pins retain their
separate inactive compatibility path and cannot activate native provider without
the new gate packet. See [native policy and TLS acceptance](agent-single-call-launch.md#destination-bearing-call-pins-and-native-provider-policy--29-november).

Still required: a reviewed trusted supervisor must stage actual consent and
disabled SQL assignments, independent retained history, separate credentials and
matching full pins; validate actual provider/model and spend; create fresh IPC
directories with exact ownership; confirm receipt/provider readiness before
custody; and kill/reap every owned process on exit. Readiness is not consent.
Do not replace existing fake service units with these entries.

Installed host acceptance must verify read-only runtime, private files, cleared
groups, memory/CPU/task limits, no swap/core, whole-group cleanup, custody-only
loopback PostgreSQL and provider-only reviewed HTTPS egress without runtime DNS.
The prepared native socket policies still need complete host ingress/Unix visibility
and trusted admission integration. External clock fencing and retained-history rollback,
restore/quarantine and off-host retention remain necessary. SQLite alone is not
off-host recovery proof.

Offline tests check strict plans, fixed wiring, existing history only, consumed
history denial, cleanup and redacted outcomes. Disposable Linux UID tests check
one receipt endpoint across a provider-sized wait and reject reordered commands
before mutation. These do not substitute for host acceptance or a paid live call.

The prepared [single-call launch coordinator](agent-single-call-supervision.md)
now enforces original peer readiness, invocation-bound output, fresh host checks,
clock/elapsed limits and all-role cleanup through a trusted adapter contract.
It includes no installed host adapter or activation path. Disposable Linux tests
compose the actual three runner entries with substituted SQL/HTTPS work; they do
not establish installed host containment or off-host recovery.

## Retained installed-runtime admission — 30 November 2026

`OwnedSingleCallRuntime` adds a nonexecuting admission layer beneath original
coordinator ownership. The intended composition is independent trusted authority
→ original runtime → original coordinator lease → original private inputs →
shared host. Close the runtime last, after all process/input/lease cleanup. No
installed entry, unit, route or allocator selects this layer yet.

The trusted caller supplies the independently selected revision, wheel/native
manifest digests, complete public inventory bytes and its separately selected
SHA-256. Incoming bytes select no filesystem paths or expected values. The
record's size/type/digest and canonical v2 call pin are checked before authority
or filesystem access. Current exact-pin authority is required before inspection,
after inspection and around every later admission check. A matching checksum
does not authenticate a build, consent or latest history.

The same bounded inventory reader now serves the existing offline verifier and
installed admission. It preserves the existing `agent-installed-runtime-v1`
format and scope: interpreter, venv, install receipt and native files, including
contained links and exact public content/modes. Host-preparation metadata remains
outside runtime attestation. No installed interpreter or module is executed.

On Linux root, admission retains original no-follow, close-on-exec directory
handles for `/`, `/opt` and `/opt/cashlessiq-agent`, the creator PID and mount
namespace. It requires one exact mount at the fixed runtime root with root `/`,
read-only/nosuid/nodev mount flags, a **read-only underlying filesystem**, original
descriptor mount ID and no nested runtime mounts. A read-only bind over writable
storage fails: writes through another alias would otherwise invalidate an
inventory without changing the read-only bind's flags. The reader compares the
complete canonical inventory with the independent record between original-mount
checks. No mount or permission is changed by the admission object.

Later checks retain the original ancestor/inode/protection, mount namespace and
mount record; require read-only status; and open a temporary no-follow path
handle to compare both its inode **and mount ID** with the retained description.
An overmount may expose the same inode while changing its mount ID. Namespace,
mount, protection, pin, time, PID or enclosing-authority loss permanently fences
the object. Repairing flags or exposing the old mount again cannot revive it.
Every owned handle is released on errors/cancellation; explicit close attempts
all handles, preserves cancellation and changes no evidence path.

This checks an already prepared read-only installation. It does not create/seal
an image, independently authenticate release provenance, admit OS loader/shared
libraries/kernel/storage, prevent privileged remount/raw backing-store writes,
or preempt a blocked OS/authority call. Serialized exclusive trusted root custody
must exclude those writers and check/use races. Read-only storage by itself is
neither production host admission nor consent.

Offline tests compose the actual runtime wrapper beneath the actual coordinator
lease. A separate explicitly opted-in disposable Linux probe creates only tiny
dummy public files on invocation-owned tmpfs inside a private mount namespace.
It checks actual read-only-bind refusal, filesystem read-only enforcement,
original lease composition, remount loss, nested mounts and byte-identical
overmounts. It executes no installed code and has synthetic release/consent
anchors. This probe is separate from the native runner/SQL/history/TLS
scenarios; it does not establish their production runtime admission. Exact-source
CI must pass before claiming kernel acceptance.
