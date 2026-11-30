# Independent host authority: deployment preparation

Status: inactive. No resources, credentials, grants or services are provisioned.
Product preview approval does not authorize a separate service's charges.

## Resource and custody boundary

The prepared PostgreSQL 17 backend needs a separately administered server outside
the execution VM and product backup/restore scope. Install `history.sql` followed
by `connection.sql` and `authority.sql` using the same separately selected NOLOGIN owner and fixed
`ciq_agent_history` schema. These are not application migrations. Two databases
on one disposable CI server test SQL/restore semantics, not physical independence.

Select the service, region, disk/backup retention and administrator before
estimating charges and requesting approval. No API enablement, creation, billing
change or paid test is authorized here. Idle storage/database services may still
bill while the product VM is stopped. Workflow preview can remain agent-disabled.

Keep server/CA identity, store UUID, restricted principal names/OIDs, consent,
administrator recovery, latest-generation evidence and credentials outside
product images/backups. Never put real pins, history, capabilities, passwords or
private plans in Git, build arguments, artifacts or application logs.

## Installation and enrollment sequence

1. Obtain approval for the exact service, ongoing/storage estimate and bounded
   acceptance window. Independently configure restricted ingress, administrator
   recovery, backups and a latest-generation anchor outside this database.
2. Create a fresh dedicated database. Revoke PUBLIC CONNECT/TEMP and public
   schema privileges; review effective/default ACLs. Install both templates with
   safely quoted identifiers. Enroll actual database OID/name and a separately
   selected store UUID. Keep installation disabled until acceptance.
3. Admit three distinct LOGIN NOINHERIT principals without elevated attributes
   or memberships in either direction. Enroll their exact OID/name as writer,
   recovery and host. Grant only CONNECT, schema USAGE and corresponding commands:
   writer append; recovery fence/latest; host host. No tables, internal functions,
   owner membership, DDL or TEMP. Each login also needs EXECUTE on
   `connection(uuid,text,text)`. Only the independent administrator enables consent.
4. Require reviewed `hostssl ... scram-sha-256` login rules and explicit
   `hostnossl ... reject` rules before generic host rules for every admitted
   channel/address. Validate effective HBA rules and reject plaintext logins.
   The SQL identity probe is not a substitute for server ingress policy; do not
   give its owner monitoring privileges to inspect other sessions' statistics.
   Authenticate the server and restricted login on every physical connection.
   Require verified TLS names and separately protected CA material, no fallback,
   owner engine or automatic command retry. SQLAlchemy must hide parameters and
   disable echo. Protect server/proxy/audit logs too. PostgreSQL
   `log_parameter_max_length=0` and `log_parameter_max_length_on_error=0` suppress
   bind values in the corresponding logs, not arbitrary extension/statement logs.
5. The prepared `AuthenticatedHistoryEngine` requires Linux/libpq >=17 and a
   separately reviewed profile: one IPv4 address and TLS DNS name, port, database
   OID/name, restricted login OID/name, store UUID, channel and CA digest. Pass
   protected CA bytes and the password directly; no product-restored config,
   URL, environment, `.pgpass`, service discovery or fallback. The CA is copied
   into a sealed original memfd. A fresh NullPool connection requires verify-full
   TLS >=1.2, SCRAM with channel binding and a committed exact-nonce identity
   probe before application SQL. Every transaction reconnects and rechecks enabled
   enrollment, role attributes/memberships and installation. Failures permanently
   deny that engine owner. This is a connector, not a credential issuer, latestness
   anchor, platform authority or installed service. Python secrets still require
   external dump/swap/live-snapshot exclusion.
   Connections use one 2 s libpq timeout, statement/lock <=1 s, idle transaction
   <=2 s, synchronous commits and fsync. The psycopg connection path enforces a
   2 s minimum; the previous 1 s setting was not a 1 s bound. The host authority still
   rejects whole samples taking over 2 s and clock discontinuities after return;
   this can reject a slow successful connect and cannot preempt blocked calls.
   Admit an independent whole-attempt supervisor as specified below.
6. Under exclusive custody enroll the exact reviewed v2 pin, an independently
   captured ready record and separate consent row. History/attempt enabled is not
   consent. Review the owner, source, provider, limits, window and current clinical
   authority before enabling consent. No request handler may enroll/enable it.
7. Supply trusted platform authority for effective containment, current host
   policy, OS/runtime provenance and exclusion of other activation, writers,
   remounters and live-memory restores. SQL consent/hash checks do not replace it.
8. Within the admitted supervisor, use `IndependentSingleCallSession.prepare`.
   It commits one claim before runtime/lease/private-input access, checks remotely
   at subsequent gates and retires the claim after all original local owners.
   An ambiguous claim is consumed/uncertain, never retried.

See PostgreSQL [TLS options](https://www.postgresql.org/docs/17/libpq-connect.html)
and [parameter logging](https://www.postgresql.org/docs/17/runtime-config-logging.html),
and psycopg's [connection timeout implementation](https://github.com/psycopg/psycopg/blob/3.2.13/psycopg/psycopg/conninfo.py).
The connection creator is prepared. Credential delivery/rotation, live endpoint
enrollment, network policy, latestness authority and server provisioning are pending.

## Restore enforcement and limits

The host generates a 256-bit capability in process memory; only its digest is
stored remotely. Every repeated claim, even with the same capability, commits
terminal recovery fencing. Each check binds a new challenge. Lost COMMIT ACKs
never authorize a new claim. Committed consent revocation, recovery fencing,
wrong/missing capability or an expired window denies later checks. Legal retained
ready -> issued -> observed history does not renew consent or permit a second host.
Revocation after a completed check cannot retract an already authorized START/I/O.

Before restoring/restarting, deny host/advisory ingress, retire all original
processes, exclude writers and preserve evidence. Commit independent denial
before restoring local state, then run independent/product quarantine before
comparison. Product/host disk restore does not clear the independent claim.
Never re-enroll the same pin, clear claims, release units, reconstruct ready or
automatically restart from a recovery assessment.

Independent-database restore, privileged mutation or resuming a snapshot of the
live process/capability can defeat this protection. Enforce separate latestness/
generation custody and no-live-snapshot/no-clone policy. OID/name/store UUID do
not establish latestness. This detects a second host claim against retained
original state, not every possible rollback of every system.

## Bounded whole-host supervision: unresolved placement gate

The current role groups are directly under `/sys/fs/cgroup/system.slice` and
are siblings of an ordinary coordinator service. `KillMode=control-group` on
that service therefore does not cover them. Do not install a timeout-only unit
and call the whole host bounded. The fixture's Popen allocator is test-only.

Choose and accept one concrete integration before adding a production entry:

- Put coordinator, allocator, waiters and role groups under an original-owned
  attempt subtree supervised from outside; review controller delegation.
- Retain sibling groups but hand an outside supervisor every original group
  handle and waiter pidfd before potentially blocking allocation. A one-shot
  deadline denies START, kills original groups, retires/reaps original waiters
  and confirms quiet/EOF. No numeric-PID discovery, broad names or group adoption.

For a systemd implementation, review Type=exec, bounded startup, an outer 45 s
maximum and <=5 s stop escalation with SIGKILL, no automatic restart and no
notification timeout extension. These are requirements, not installed settings.
`RuntimeMaxSec` does not bound Type=oneshot; notify services can extend timeouts.
Check the target's installed version and effective manager properties and test
hangs before exec and in allocator/authority/privileged waiter. See
[service timeout semantics](https://www.freedesktop.org/software/systemd/man/256/systemd.service.html).
A same-kernel manager cannot guarantee completion of stuck kernel I/O; retain
the separately managed infrastructure STOP backstop too.

## Production acceptance still required

- Restricted TLS/ACLs, logging privacy, credential rotation and revocation.
- Concurrent hosts, lost ACKs, revocation and exact-pin separation.
- Actual product-only and execution-VM disk restore/reboot with remote state
  retained: no runtime/private reads before denial of a second claim.
- Independent-store rollback detected from custody outside that store, with
  ingress denied until latestness is established and terminal denial committed.
- Entire allocator/loader/root-waiter/role lifecycle externally bounded, including
  sibling groups; deadline, supervisor loss and cleanup uncertainty keep all
  units held and do not create a second provider attempt.
- Protected OS/runtime/private credentials and governed source/provider acceptance.

No application route or installed service selects this session. The agent remains
inactive. These deployment gates are pending, not evidence of a production release.
