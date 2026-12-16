#!/bin/sh
# Disposable CI container only. No host installer, provider, real credentials or TCP.
set -eu
export DEBIAN_FRONTEND=noninteractive
test "${GITHUB_ACTIONS:-}" = true
test "${GITHUB_REPOSITORY:-}" = hulagerushikesh/cashlessiq
test "${CIQ_POSTGRES_OFFLINE_TEST:-}" = 1
test "$(id -u)" = 0
test -f /.dockerenv
test "$(dpkg --print-architecture)" = amd64
. /etc/os-release
test "$ID:$VERSION_ID" = debian:12
test "$(cat /proc/1/comm)" != systemd
test "$(ls /sys/class/net)" = lo
test ! -e /usr/lib/postgresql
test ! -e /etc/postgresql-common/createcluster.conf
# The official minimal image can already supply Docker's deny-start policy.
# Replace that public fixture-owned regular file with our exact policy; never
# follow an unexpected link or adopt any PostgreSQL installation/configuration.
test ! -L /usr/sbin/policy-rc.d

printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
mkdir -p /etc/postgresql-common
printf 'create_main_cluster = false\nstart_conf = disabled\n' > /etc/postgresql-common/createcluster.conf
mkdir -p /etc/systemd/system
ln -s /dev/null /etc/systemd/system/postgresql.service
ln -s /dev/null /etc/systemd/system/postgresql@.service
# trusted=yes is ONLY for this local index after the independent signature/hash
# verifier on the runner. There is no remote source and no network interface.
printf 'deb [trusted=yes] file:/bundle ./\n' > /tmp/offline.list
apt_opts='-o Dir::Etc::sourcelist=/tmp/offline.list -o Dir::Etc::sourceparts=- -o Acquire::Retries=0 -o Dir::Cache::archives=/tmp/pg-package-cache'
rm -f /var/lib/apt/lists/*Packages* /var/lib/apt/lists/*InRelease
apt-get $apt_opts update
# A fresh slim image need not contain /var/cache/apt/archives, and its Docker
# cleanup hooks own that path. Use a separate disposable, explicitly owned cache.
mkdir /tmp/pg-package-cache
cp /bundle/packages/*.deb /tmp/pg-package-cache/
# Prove dependency resolution with no installed-package assumptions too; do not
# actually replace the fixture's essential OS packages.
: > /tmp/empty-status
apt-get $apt_opts -o Dir::State::status=/tmp/empty-status --simulate \
    --no-install-recommends --no-remove install $(cat /bundle/roots.txt)
apt-get $apt_opts --no-download --no-install-recommends --no-remove -y \
    install "postgresql-17=$PG_SERVER_VERSION" "postgresql-client-17=$PG_CLIENT_VERSION"
test -z "$(dpkg --audit)"
test -z "$(pg_lsclusters --no-header)"
test "$(readlink /etc/systemd/system/postgresql.service)" = /dev/null
test "$(readlink /etc/systemd/system/postgresql@.service)" = /dev/null
test -z "$(find /var/lib/postgresql -name PG_VERSION -print)"
test "$(dpkg-query -W -f='${Version}' postgresql-17)" = "$PG_SERVER_VERSION"
test "$(dpkg-query -W -f='${Version}' postgresql-client-17)" = "$PG_CLIENT_VERSION"
/usr/lib/postgresql/17/bin/postgres --version | grep -E '^postgres \(PostgreSQL\) 17\.'

# A fresh, disposable, manual Unix-socket-only cluster proves the installed loader
# and server, including the SQL schemas. No automatic cluster or TCP listener.
mkdir /tmp/pg-probe /tmp/pg-socket
chown postgres:postgres /tmp/pg-probe /tmp/pg-socket
chmod 700 /tmp/pg-probe /tmp/pg-socket
runuser -u postgres -- /usr/lib/postgresql/17/bin/initdb \
    -D /tmp/pg-probe --no-locale --encoding=UTF8 --auth-local=peer --auth-host=reject
cat >> /tmp/pg-probe/postgresql.conf <<'CONF'
listen_addresses = ''
unix_socket_directories = '/tmp/pg-socket'
shared_buffers = '16MB'
max_connections = 10
password_encryption = 'scram-sha-256'
ssl = off
CONF
trap 'runuser -u postgres -- /usr/lib/postgresql/17/bin/pg_ctl -D /tmp/pg-probe -m immediate -w stop || true' EXIT
runuser -u postgres -- /usr/lib/postgresql/17/bin/pg_ctl \
    -D /tmp/pg-probe -l /tmp/pg-probe.log -w start
sql() { runuser -u postgres -- /usr/lib/postgresql/17/bin/psql \
    -h /tmp/pg-socket -U postgres -d postgres -X -v ON_ERROR_STOP=1 "$@"; }
test "$(sql -Atc 'SHOW listen_addresses')" = ''
test "$(sql -Atc 'SHOW password_encryption')" = scram-sha-256
test "$(sql -Atc 'SHOW server_version_num')" -ge 170000
test "$(sql -Atc 'SHOW server_version_num')" -lt 180000
# Kernel table must have no TCP listener, including inside the network namespace.
test "$(awk 'NR>1 && $4=="0A" {n++} END {print n+0}' /proc/net/tcp /proc/net/tcp6)" = 0
for schema in history connection credential-lease authority witness; do
    sql -f "/schemas/$schema.sql"
done
test "$(sql -Atc 'SELECT count(*) FROM ciq_probe_history.installation')" = 0
test "$(sql -Atc 'SELECT count(*) FROM ciq_probe_history.attempt')" = 0
owner_login=$(sql -Atc "SELECT rolcanlogin FROM pg_roles WHERE rolname='ciq_probe_owner'")
test "$owner_login" = f
sql -Atc 'SELECT 17' | grep -x 17
runuser -u postgres -- /usr/lib/postgresql/17/bin/pg_ctl -D /tmp/pg-probe -m fast -w stop
trap - EXIT
test ! -e /tmp/pg-probe/postmaster.pid
test -z "$(pg_lsclusters --no-header)"
printf '%s\n' 'PASS: network-none PG17 install; no automatic cluster; manual socket-only server and five SQL schemas; server stopped'
