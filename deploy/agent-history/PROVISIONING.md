# Independent host authority: deployment preparation

Status: agent inactive. The separately approved 16 December history-only setup
installed the private PostgreSQL server and disabled schema/principals, and
provisioned witness/delegation IAM. Both VMs are stopped; see the
[dated setup result](off-host/SETUP-RESULT-20261216.md). Product preview approval
does not authorize another service's charges or another paid start.

## Resource and custody boundary

The prepared PostgreSQL 17 backend needs a separately administered server outside
the execution VM and product backup/restore scope. Install `history.sql` followed
by `connection.sql`, `credential-lease.sql`, `authority.sql` and optional
`witness.sql` using the same NOLOGIN owner and fixed schema (the dedicated test
deployment selected `ciq_history`). These are not application migrations. Two
databases on one disposable CI server test SQL/restore semantics, not physical
independence.

The owner selected the small dedicated GCP option; the
[setup and cost proposal](off-host/GCP-SETUP.md) records exact resources, estimates,
private package delivery and the remaining custody/approval gates. The
[offline PG17 package verification](off-host/OFFLINE-POSTGRES.md) passed on a
disposable Debian fixture and on the actual pinned GCE host during the approved
first setup. The owner holds SQL administration and off-host CA custody; there
are no runtime passwords, enabled principals, consent or provider calls. Further
paid tests require their own bounded approval. Idle storage/database services may
still bill while the product VM is stopped. Workflow preview can remain agent-disabled.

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
   `connection(uuid,text,text)` and `credential_lease(uuid,text,text,bigint)`.
   The separate administrator pre-issues passwords with the same exact whole-second
   VALID UNTIL; the delegated backend verifies but cannot administer these roles.
   Only the independent administrator enables consent.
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
The connector, fixed installed-entry source, sealed credential delivery and delegated
backend are prepared. Password issuance remains a separate administrator operation.
The private history server is installed with TCP closed. Live execution-host
installation, authenticated SQL/IAM connections and latestness/recovery
acceptance remain pending; see the
[installed launcher contract](../../docs/architecture/agent-installed-launcher.md).

The [prepared outside witness](../../docs/architecture/agent-history-witness.md)
adds a reserve-before-SQL checkpoint and changes the SQL cursor on every command,
including no-op checks. Pending/denied checkpoints never reset automatically.
The optional Cloud Storage adapter binds both current generation and metageneration;
all history commands must use its trusted envelope. A new empty bucket and
restricted delegation bindings exist; there is no initial head, OAuth acquisition
or production chain. See the concrete
[small off-host preparation](off-host/README.md) for deny-first server/IAM inputs,
independent custody, enrollment and actual cloud acceptance still required.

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

Without the optional outside witness, independent-database restore can erase
the claim. With it, retained outside pending/denial or SQL cursor/content mismatch
denies the next command. It requires protected outside custody and denial BEFORE
administrative edits/restores. Both authorities rolled back together, privileged
rewrites and live process/capability snapshots still defeat that guarantee.
OID/name/store UUID alone do not establish latestness. Enforce no-live-clone policy.

## Prepared whole-attempt supervision; production enrollment still pending

The optional `OwnedSingleCallBoundary` branch now places the coordinator,
allocator, original waiters and role groups inside one fresh original systemd
service. The protected manager remains outside. It checks effective Type=exec,
5 s startup / 38 s runtime / 2 s stop, recursive SIGKILL and no restart; original
InvocationID and kernel-directory checks fence changed/recovered admission.
It enables controllers only on its original empty delegated unit root.

The default fixture branch still places roles beside an ordinary service under
`system.slice`. It is not covered by that service's kill policy. A production
entry MUST acquire the reviewed boundary first and pass it through every prepared
owner; all allocator work must inherit its coordinator leaf. Never migrate work
outside it, adopt old groups or restart an invocation. The prepared example
references the fixed approved coordinator launcher; its installer and the
credential-source entry are prepared, but neither unit is installed or enabled.

See the [whole-attempt boundary](../../docs/architecture/agent-single-call-boundary.md)
for exact placement, lifecycle policy, disposable real-systemd acceptance and
limits. No process timeout commits a remote fence or creates permission to retry.
Independent quarantine/latestness custody is still required after abrupt death.
Manager/host loss and uninterruptible kernel work also require a separately
managed infrastructure STOP backstop; that provisioning is not supplied here.

## Production acceptance still required

- Restricted TLS/ACLs, logging privacy, credential rotation and revocation.
- Concurrent hosts, lost ACKs, revocation and exact-pin separation.
- Actual product-only and execution-VM disk restore/reboot with remote state
  retained: no runtime/private reads before denial of a second claim.
- Independent-store rollback detected from custody outside that store, with
  ingress denied until latestness is established and terminal denial committed.
- Install and attest the prepared enclosing service with the protected production
  launcher; test full live-host allocation/loader faults and manager/host loss.
  Deadline and cleanup uncertainty keep units held, never a second provider call.
- Protected OS/runtime/private credentials and governed source/provider acceptance.

No application route or installed service selects this session. The agent remains
inactive. These deployment gates are pending, not evidence of a production release.
