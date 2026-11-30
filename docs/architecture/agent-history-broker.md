# Prepared authenticated credential relay — 1 December 2026

The inactive `agent_history_broker_runner` executable delivers one already issued,
fresh sealed capsule to the original coordinator. `BrokerDelivery` fits
`ProtectedSingleCallSession`'s acquisition callback. No application route, job,
installer or enabled service selects either. The production coordinator,
credential issuer and accepted deployment/platform authority remain absent.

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
FD remapping shim and issuer are test-only. No cloud, SQL or provider is contacted.

The native receipt process still needs an authenticated coordinator bridge that
commits independent issued/observed records **before their receipt ACKs**. Remote
SQL credentials in the network-isolated receipt role or post-provider mirroring
would not satisfy this gate. Then accept the complete native clinical/provider
journey under the original unit, protected entry and authenticated delivery.
Keep the two-second host sample and 38-second attempt limits. Real off-host
SQL/GCS IAM, rollback/denial, host-loss STOP and fresh paid approval follow.
Activation remains disabled.

Protocol references: [Linux Unix sockets](https://man7.org/linux/man-pages/man7/unix.7.html),
[Python socket descriptor handling](https://docs.python.org/3.11/library/socket.html),
and [original Linux pidfds](https://man7.org/linux/man-pages/man2/pidfd_open.2.html).
