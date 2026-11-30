# Prepared external whole-attempt boundary — 30 November 2026

The inactive `OwnedSingleCallBoundary` closes the placement gap in the prepared
host chain. Its optional branch puts role cgroups **inside the original
coordinator service**, rather than beside it under `system.slice`. PID 1 remains
outside and owns retirement of the complete subtree. No service, entry point,
credential delivery or application route is installed or activated.

A protected launcher must exclusively create a new
`ciq-single-attempt-<uuid32>.service` from the reviewed example. Its coordinator
must acquire this boundary first, before connecting to authority, reading private
material or allocating any role. The example deliberately references an absent
`approved-coordinator`; it is a review input, not an executable deployment.
Do not enable a template, reuse a unit, restart an attempt or wrap the old sibling
groups and assume coverage.

## Original identity and placement

Acquisition derives the unit from current kernel cgroup membership; it accepts
no unit, path or numeric PID selector. It verifies root identities, systemd PID 1,
a single-threaded main, exact effective manager policy and a nonzero InvocationID.
Empty auxiliary command arrays are checked through typed D-Bus properties;
missing text from `systemctl show` is never interpreted as proof of absence.
It opens the original protected kernel directories without following symlinks,
requires the unit root to contain only this main and no child groups, then
exclusively creates its coordinator leaf. It moves only itself there before
enabling cpu/memory/pids controllers on the original now-empty delegated unit
root. Shared ancestors are never modified or adopted.

Each role duplicates that original unit directory, creates a fresh child and
retains its own original group/gate/output ownership. Allocators and privileged
native waiters inherit the coordinator leaf; native `CLONE_INTO_CGROUP` places
role children in the corresponding sibling **within the same enclosing unit**.
New sessions and forks remain inside it. No trusted allocator may migrate work
outside the boundary or delegate it to another service. Every subprocess used by
boundary verification inherits the same outer supervision.

The session and shared host freshly verify this original boundary before remote
claim/local preparation and throughout admission. Fresh checks require the same
creator, original directory identities, coordinator membership, empty unit root,
controllers, effective manager settings and InvocationID. Any observed fault or
cancellation permanently denies admission; a later valid answer cannot reopen it.
Local cleanup can still use original parent/group handles after denial. Keep the
boundary alive until all sessions, roles and authority handles have been retired;
closing it only releases handles and never confirms cleanup.

The default `attempt=None` branch remains for existing component fixtures. It is
not externally bounded production execution. A future production entry must
supply the original boundary to the complete chain; an arbitrary adapter or a
matching path is refused. The enclosing boundary is not consent, independent
latestness, current platform provenance or an off-host recovery authority.

## Enforced manager policy and limits

The reviewed unit uses Type=exec, ExitType=main, no notification access, no extra
start/stop commands, no automatic restart and control-group SIGKILL on stop.
Startup is limited to 5 seconds, runtime to 38 seconds and stop to 2 seconds:
45 seconds of configured lifecycle allowances. No application callback, blocked
Popen, loader or privileged waiter must return for PID 1 to enforce that policy.
The service also has fixed 768 MiB memory, zero swap, 128 tasks and one CPU;
existing smaller per-role limits remain unchanged.

Coordinator death triggers service retirement even if a waiter was stopped or a
separate-session descendant remains. START/issue uncertainty remains uncertainty;
external process retirement does not commit SQL retirement, retract a published
comparison, refund units, create fresh consent or permit another provider call.
On interrupted execution, an independent operator must fence remote/product
state and review retained evidence before any later admission.

This relies on a protected running system manager, kernel and mount/cgroup
namespace, root serialization and exclusion of privileged policy changes or
migration. It cannot force an uninterruptible kernel task to exit, survive loss
of PID 1/the host or defend live-memory snapshot cloning. A separately managed
infrastructure STOP backstop and independent recovery/latestness custody remain
production gates. Read systemd's
[service timeouts](https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html),
[recursive kill policy](https://www.freedesktop.org/software/systemd/man/latest/systemd.kill.html)
and [controller delegation](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html).
The typed command checks use the documented
[systemd D-Bus service properties](https://www.freedesktop.org/software/systemd/man/latest/org.freedesktop.systemd1.html).

## Acceptance scope

Offline checks cover manager-policy/InvocationID drift, terminal membership or
original-directory loss, cancellation, inherited-process refusal and propagation
through the prepared session/role chain. A dedicated disposable Linux/systemd CI
job must pass on the exact source revision before claiming acceptance.

The guarded CI job creates only fresh test units and public dummy work. It checks
an injected startup hang before main exec, a blocked dummy authority call stopped
externally, coordinator SIGKILL, and the full runtime deadline. The populated
cases hold three actual reviewed native root waiters before START, plus nine
unprivileged dummy processes spanning all role groups and nested separate-session
descendants. The runtime case also blocks Popen waiting for a child stuck before
exec, before any allocation PID handle can be handed back. Outside the service,
CI retains original pidfds, verifies all sampled processes dead, no restart and
manager removal of the original empty subtree. Emergency fixture cleanup never
counts as passing retirement evidence.

No provider role is STARTed by this test, and it does not repeat the separate
native SQL/history/TLS journey under a production launcher. Full protected host
provisioning, actual OS startup/loader faults, independent-store rollback,
manager/host loss and infrastructure STOP acceptance remain pending. Mac Docker
and paid cloud resources are not required for this acceptance.
