# Prepared authenticated credential relay — 15 December 2026

The inactive `agent_history_broker_runner` executable delivers one already issued,
fresh sealed capsule to the original coordinator. `OwnedBrokerAcquisition` now
lazily launches the relay and proves original-child retirement before returning
its response FD to `ProtectedSingleCallSession`. `BrokerDelivery` remains the
lower-level transport-only callback. No application route, job,
installer or enabled service selects either. The installed coordinator executable,
live credential backend and accepted deployment/platform authority remain absent.
The separate callable coordinator now selects an invocation-bound capsule issuer;
see [protected entry and issuance](agent-protected-entry.md). It does not supply
cloud/SQL credential minting or install a coordinator executable.

## Original process custody

The protected launcher must first acquire the original whole-attempt boundary.
Only then may it create a connected Unix SEQPACKET socketpair, enable SO_PASSCRED
on **both endpoints before queuing messages**, and start the relay as its direct
child in the same original coordinator leaf. It retains the original child
pidfd, waits/reaps it, and proves retirement before any role START. The transport
does not spawn, discover, reconnect, signal or adopt another process. Socket
closure or successful descriptor delivery is not proof of process retirement.

The fixed executable invocation is:

```
python -I -B -m ciq_api.agent_history_broker_runner
```

The launcher transfers these inherited descriptor slots:

| Slot | Required input |
| --- | --- |
| 3 | Connected Unix SEQPACKET endpoint, SO_PASSCRED already enabled |
| 4 | Anonymous root:root 0600, fully sealed canonical public binding |
| 5 | Anonymous root:root 0600, fully sealed fresh credential capsule |

The owned launcher uses `--fds SOCKET BINDING CAPSULE` with three distinct public
descriptor numbers. The runner marks them non-inheritable, duplicates all three
above slot 5 before closing any original, then remaps to slots 3–5. Partial failure
retains all remaining handles for cleanup. This replaces the previous CI-only
handoff shim; no capsule bytes, passwords, tokens or JSON enter argv/environment.

The public binding has exactly `pin_sha256`, `enrollment_sha256`, `unit`,
`invocation`, `coordinator_pid`, `activation: disabled`, and
`dispatch_allowed: false`. It selects independently accepted inputs; never
derive it from HTTP, the product database, an app backup or the peer's request.
Inherited slots become non-inheritable before inspection. The relay never reads
the secret capsule's bytes. The existing coordinator consumer still validates
content, binding, five-second issuance age, remaining lifetime and original
boundary, then closes the transferred descriptor.

Both sides require kernel-supplied root credentials on each received packet and
the exact selected live PID through its original pidfd. They verify the peer
remains in the original coordinator leaf. The relay independently checks current
manager policy, invocation ID and MainPID against its actual parent; the
coordinator freshly rechecks its retained boundary. Readiness strings and socket
paths are not identity. Privileged credential spoofing, root compromise, hostile
kernels, memory access, descriptor theft and live cloning remain excluded; this
does not isolate code from a hostile administrator.

## Owned lazy launch and retirement

Constructing `OwnedBrokerAcquisition(issue)` performs no issuance, filesystem or
process work. The protected session invokes it only after acquiring its original
boundary and validating the profiles. It consumes the trusted `issue(selected)`
callback once, passing independently selected public binding coordinates. The
callback must transfer one already issued sealed FD, and must clean up anything
it fails to transfer. It is trusted root implementation, not a user plugin or a
live issuer implementation supplied by this module.

The launcher checks an otherwise empty original coordinator leaf, validates
source metadata without reading its contents, creates the sealed public binding
and enables SO_PASSCRED on both connected socket endpoints. It requires one
thread and default SIGCHLD handling, and starts only the current interpreter with
`-I -B -m ciq_api.agent_history_broker_runner`. It supplies only the three handles,
clean LANG environment, `/` working directory and null standard streams. There
is no `preexec_fn`, shell, arbitrary executable selector or output pipe. The
current interpreter, loader and module installation still require independent
accepted platform custody; this does not provide an installed coordinator.

The original process handle and pidfd are retained immediately. Actual parentage
is checked before exchange, and the parent closes its source/binding/server
copies. After authenticated delivery, the response remains owned until the
original child exits **zero**, is reaped, its pidfd reports exit/hangup, and a
fresh check of the original cgroup contains only this coordinator. Only then may
the session consume the capsule, open history connections or allocate roles.

There is a four-second monotonic launch/exchange/normal-retirement budget. It
cannot preempt blocked process creation or kernel operations: the original
38-second manager boundary is acquired first and remains mandatory. Any failure
withholds/closes the response, attempts one original-pidfd SIGKILL and a bounded
one-second reap, and attempts every retained socket/FD release. No numeric-PID
kill or process discovery is permitted. If original pidfd acquisition or reaping
cannot be confirmed, PID 1 must retire the original unit; no capsule is released.
Cancellation is preserved. Closing an unused callback only consumes the source;
it starts or issues nothing. There is no retry, refresh, reinstall or activation.

## One exchange, no issuance or retry

The request binds a fresh 256-bit nonce to full-pin/enrollment digests, original
unit/invocation and coordinator PID. Only after sender authentication and exact
independently selected binding does the relay expose slot 5 through SCM_RIGHTS.
The response must echo the binding and nonce. The coordinator checks the peer
and boundary again, then sends a delivery ACK. The relay waits for this ACK,
keeping its original pidfd live through response validation. This ACK is not
consent, SQL durability, dispatch or acceptance of the capsule's contents.

There is one two-second monotonic exchange budget. Unknown/duplicate keys,
noncanonical JSON, mismatches, extra controls/descriptors, truncation, timeouts,
disappearance and cancellation consume the exchange. All received descriptors
are collected before rejection and closed on failure. Received rights are
close-on-exec. Only the normal end-of-record and echoed MSG_CMSG_CLOEXEC flags
are allowed. There is no resend, reconnect, refresh, metadata lookup or secret
path. The executable has a five-second alarm; the unchanged original 38-second
manager limit independently bounds the entire subtree.

The relay consumes an already issued capsule. It does not implement OAuth
impersonation, secret-manager access, SQL password rotation, independent approval,
protected launch/retirement or production image provenance. A stored capsule is
not new consent. Production must obtain fresh credentials from a separately
accepted issuer and commit the outside/SQL claim before private provider reads.

## Acceptance scope and remaining integration

Offline checks cover ownership, binding, nonce, packet/control validation,
cleanup, cancellation and once-only callback consumption. Disposable Linux CI
creates an actual unit from the reviewed policy, acquires its original boundary
and executes the isolated relay with public dummy capsules. It checks successful
transfer, mismatched enrollment, a different live same-unit root PID, stale
content and an unsealed source. Children/unit must retire without restart. The
issuer is test-only. Four additional scenarios use the owned launcher: valid
delivery, stale content rejected by the consumer, unsealed source rejected before
launch, and issuer cancellation. They verify no reuse, original-child retirement
before consumption and no leaked source descriptor. These nine scenarios contact
no cloud, SQL or provider.

A separate original-unit CI scenario joins the actual boundary, owned launcher,
isolated runner and sealed consumer with TLS/SCRAM, restricted history commands
and outside checkpoint protocol. Enrollment and credentials are disposable test
fixtures, the conditional outside store is in memory, and local record advances
are manually driven by a dummy local session. This does not test real GCS, a live
issuer, native role allocation, receipt-before-ACK mirroring or provider I/O.

The [prepared receipt history barrier](agent-receipt-history-bridge.md) now joins
local COMMIT, independent capture, guarded outside/SQL COMMIT and receipt ACK.
Separate original-unit cases use real UIDs/pidfds/cgroup membership and actual
TLS/SCRAM history writes, including lost ACKs. Their direct test role staging and
synthetic custody commands do not exercise the native START gate, clinical SQL
or provider HTTPS. The complete native clinical/provider journey under the
original unit, protected entry and authenticated delivery remains required.
Keep the two-second host sample and 38-second attempt limits. Real off-host
SQL/GCS IAM, rollback/denial, host-loss STOP and fresh paid approval follow.
Activation remains disabled.

Protocol references: [Linux Unix sockets](https://man7.org/linux/man-pages/man7/unix.7.html),
[Python socket descriptor handling](https://docs.python.org/3.11/library/socket.html),
and [original Linux pidfds](https://man7.org/linux/man-pages/man2/pidfd_open.2.html).
