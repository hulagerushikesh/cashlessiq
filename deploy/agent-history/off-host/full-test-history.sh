#!/bin/bash
set -euo pipefail
umask 077
base=/run/ciq-full-history-input
unit=ciq-history-postgres.service
drop=/run/systemd/system/ciq-history-postgres.service.d
cfg=/etc/cashlessiq-history
psql() { runuser -u postgres -- /usr/lib/postgresql/17/bin/psql -h /run/cashlessiq-history -U postgres -XAtq -v ON_ERROR_STOP=1 -d ciq_history "$@"; }
ready() {
    for i in {1..40}; do
        if psql -c 'SELECT 1' >/dev/null 2>&1; then return; fi
        sleep 0.2
    done
    return 1
}
case "$1" in
align)
    /usr/bin/python3 -B "$base/check_agent_acceptance_host.py" history
    test ! -e "$drop"
    test -z "$(ss -lntH 'sport = :5432')"
    sha256sum --check --status "$base/original.sha256"
    openssl verify -CAfile "$cfg/tls/ca.crt" -verify_hostname ciq-history-test.internal "$cfg/tls/server.crt" >/dev/null
    trap 'systemctl stop ciq-history-postgres.service' EXIT
    systemctl start "$unit"
    ready
    catalog() { psql -c "SELECT jsonb_agg(to_jsonb(q) ORDER BY kind,oid) FROM (SELECT 'routine' AS kind,oid,proowner owner,proacl::text acl FROM pg_proc WHERE pronamespace=to_regnamespace('$1') UNION ALL SELECT 'relation',oid,relowner,relacl::text FROM pg_class WHERE relnamespace=to_regnamespace('$1') UNION ALL SELECT 'schema',oid,nspowner,nspacl::text FROM pg_namespace WHERE oid=to_regnamespace('$1')) q"; }
    namespace=$(psql -c "SELECT CASE
      WHEN to_regnamespace('ciq_history') IS NOT NULL AND to_regnamespace('ciq_agent_history') IS NULL THEN 'original'
      WHEN to_regnamespace('ciq_agent_history') IS NOT NULL AND to_regnamespace('ciq_history') IS NULL THEN 'aligned'
      ELSE 'unknown' END")
    case "$namespace" in
        original)
            psql <"$base/audit-original.sql" >/dev/null
            echo 'PASS: original disabled history and exact grant audit'
            original=$(catalog ciq_history)
            test "$original" != '' && test "$original" != null
            psql <"$base/alignment.sql" >/dev/null
            test "$original" = "$(catalog ciq_agent_history)"
            printf 'PASS: guarded schema correction committed; original relation/routine/schema OIDs, owners and ACLs preserved\n'
            ;;
        aligned)
            echo 'PASS: previously aligned namespace selected for read-only audit'
            ;;
        *)
            echo 'FAIL: unexpected history namespace state'
            exit 1
            ;;
    esac
    psql <"$base/audit-aligned.sql" >/dev/null
    echo 'PASS: aligned inactive history and exact grant audit'
    systemctl stop "$unit"
    trap - EXIT
    touch "$base/aligned"
    printf 'PASS: SQL socket-only alignment audit complete and service stopped\n'
    ;;
align-retired)
    /usr/bin/python3 -B "$base/check_agent_acceptance_host.py" history >/dev/null
    test ! -e "$drop"
    test -z "$(ss -lntH 'sport = :5432')"
    sha256sum --check --status "$base/original.sha256"
    openssl verify -CAfile "$cfg/tls/ca.crt" -verify_hostname ciq-history-test.internal "$cfg/tls/server.crt" >/dev/null
    trap 'systemctl stop ciq-history-postgres.service' EXIT
    systemctl start "$unit"
    ready
    psql <"$base/audit-retired.sql" >/dev/null
    psql <"$base/retired-evidence.sql"
    systemctl stop "$unit"
    trap - EXIT
    test -z "$(ss -lntH 'sport = :5432')"
    touch "$base/aligned"
    ;;
open)
    test -f "$base/aligned"
    test ! -e "$drop"
    trap '/bin/bash /run/ciq-full-history-input/history.sh cleanup' ERR
    install -d -o root -g postgres -m750 /run/ciq-full-history-config
    awk '/^host    all   all   0[.]0[.]0[.]0/ {
         print "hostssl ciq_history ciq_history_writer 10.42.0.2/32 scram-sha-256"
         print "hostssl ciq_history ciq_history_recovery 10.42.0.2/32 scram-sha-256"
         print "hostssl ciq_history ciq_history_host 10.42.0.2/32 scram-sha-256"
    } {print}' "$cfg/pg_hba.conf" >/run/ciq-full-history-config/pg_hba.conf
    chown root:postgres /run/ciq-full-history-config/pg_hba.conf
    chmod 0640 /run/ciq-full-history-config/pg_hba.conf
    mkdir -m755 "$drop"
    cat >"$drop/ciq-full-auth.conf" <<'UNIT'
[Service]
ExecStart=
ExecStart=/usr/lib/postgresql/17/bin/postgres -D /var/lib/cashlessiq-history/data -c config_file=/etc/cashlessiq-history/postgresql.conf -c listen_addresses=10.42.0.3 -c hba_file=/run/ciq-full-history-config/pg_hba.conf
UNIT
    chmod 0644 "$drop/ciq-full-auth.conf"
    systemctl daemon-reload
    systemctl start "$unit"
    ready
    test "$(psql -c 'SHOW listen_addresses')" = '10.42.0.3'
    test "$(psql -c "SELECT count(*)=3 AND bool_and(type='hostssl' AND database=ARRAY['ciq_history'] AND user_name IN (ARRAY['ciq_history_writer'],ARRAY['ciq_history_recovery'],ARRAY['ciq_history_host']) AND address='10.42.0.2' AND netmask='255.255.255.255' AND auth_method='scram-sha-256') FROM pg_hba_file_rules WHERE type<>'local' AND auth_method<>'reject'")" = t
    test "$(psql -c 'SELECT NOT EXISTS(SELECT 1 FROM pg_hba_file_rules WHERE error IS NOT NULL)')" = t
    test "$(ss -lntH 'sport = :5432' | awk '{print $4}')" = 10.42.0.3:5432
    test "$(psql -c 'SHOW password_encryption')" = 'scram-sha-256'
    systemd-run --quiet --unit=ciq-full-history-retire --on-active=8m /bin/bash "$base/history.sh" cleanup
    trap - ERR
    printf 'PASS: exact private /32, hostssl SCRAM only, cleanup timer armed; login roles remain disabled\n'
    ;;
seed|readback|disarm|deny-consent)
    test -f "$base/aligned"
    test -f "$drop/ciq-full-auth.conf"
    systemctl is-active --quiet ciq-full-history-retire.timer
    # The approved controller supplies bounded SQL over protected stdin.
    psql
    ;;
arm)
    test -f "$base/aligned"
    test -f "$drop/ciq-full-auth.conf"
    systemctl is-active --quiet ciq-full-history-retire.timer
    if ! psql >/dev/null 2>&1; then
        echo 'FAIL: temporary SQL admission transaction refused' >&2
        exit 1
    fi
    printf 'PASS: exact short-lived synthetic SQL credentials armed\n'
    ;;
cleanup)
    exec 9>"$base/cleanup.lock"
    flock -w 12 9
    systemctl stop ciq-full-history-retire.timer || true
    cleanup_ok=1
    remove_drop() {
        if test -f "$drop/ciq-full-auth.conf"; then
            rm -- "$drop/ciq-full-auth.conf" && rmdir "$drop"
            systemctl daemon-reload
        fi
        if test -f /run/ciq-full-history-config/pg_hba.conf; then
            rm -- /run/ciq-full-history-config/pg_hba.conf
            rmdir /run/ciq-full-history-config
        fi
    }
    # A previous timer may have stopped the original service. Independently
    # recheck retirement over its socket-only original configuration.
    if test -f "$base/aligned" && ! systemctl is-active --quiet "$unit"; then
        remove_drop
        test ! -e "$drop"
        sha256sum --check --status "$base/original.sha256"
        systemctl start "$unit"
        ready
    fi
    if systemctl is-active --quiet "$unit"; then
        if test -f "$base/aligned"; then
            if [ "$(psql <"$base/retire.sql" 2>/dev/null)" != t ]; then cleanup_ok=0; fi
        fi
        systemctl stop "$unit" || cleanup_ok=0
    fi
    remove_drop
    test -z "$(ss -lntH 'sport = :5432')"
    test ! -e /var/lib/cashlessiq-history/data/postmaster.pid
    test -z "$(pgrep -x postgres || true)"
    sha256sum --check --status "$base/original.sha256"
    test "$cleanup_ok" = 1
    printf 'PASS: SQL service stopped, listener absent, original unit/config intact\n'
    ;;
*) exit 125 ;;
esac
