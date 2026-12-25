#!/bin/bash
set -euo pipefail
umask 077
base=/run/ciq-full-live
runtime=/opt/cashlessiq-agent
failure=/run/ciq-failure-live
case "$1" in
headroom)
    /usr/bin/python3 -B "$base/check_agent_acceptance_host.py" execution
    if systemctl is-active --quiet ciq-preview-tunnel.service; then
        systemctl stop ciq-preview-tunnel.service
    fi
    if systemctl is-active --quiet docker.service; then
        # Stop only existing CashlessIQ preview containers; preserve volumes.
        mapfile -t owned < <(docker ps --format '{{.ID}} {{.Names}}' | awk '$2 ~ /^cashlessiq[-_]/ {print $1}')
        if (("${#owned[@]}")); then docker stop -t 8 "${owned[@]}" >/dev/null; fi
        if test -n "$(docker ps -q)"; then
            echo 'FAIL: readiness gate unexpected-running-containers'
            exit 1
        fi
        echo 'PASS: readiness gate containers-stopped' 
    fi
    if test -n "$(pgrep -x cloudflared || true)"; then
        echo 'FAIL: readiness gate tunnel-stopped'
        exit 1
    fi
    echo 'PASS: readiness gate tunnel-stopped' 
    /usr/bin/python3 -B "$base/check_agent_acceptance_host.py" execution --after-preview-stop
    ;;
install)
    release=composed-fix
    if test -f "$base/runtime-release"; then
        read -r release < "$base/runtime-release"
        [[ "$release" == composed-fix || "$release" == latency-fix || "$release" == cursor-fix || "$release" == bracket-fix || "$release" == checkpoint-fix || "$release" == source-close-fix || "$release" == reservation-fix || "$release" == fast-start-fix ]]
    fi
    phase=runtime-absence
    trap 'echo "FAIL: execution install phase $phase"' ERR
    test ! -e "$runtime" && test ! -L "$runtime"
    phase=runtime-tmpfs
    mkdir -m755 "$base/opt"
    mount -t tmpfs -o size=320m,mode=755,nosuid,nodev ciq-full-runtime "$base/opt"
    phase=pinned-install
    unshare --mount --propagation private /bin/bash -eu -c '
        mount --bind /run/ciq-full-live/opt /opt
        cd /run/ciq-full-live/source
        /usr/bin/python3 -B -m scripts.install_agent_acceptance install /run/ciq-full-live/artifacts --release "$1"
    ' ciq-install "$release"
    phase=immutable-mount
    mount -o remount,ro "$base/opt"
    mkdir -m755 "$runtime"
    touch "$base/owns-mountpoint"
    # The full original runtime gate requires the root of the backing
    # filesystem. A bind of the install subdirectory would have FSROOT
    # /cashlessiq-agent even when both mount flags are read-only.
    mount -t tmpfs -o size=320m,mode=755,nosuid,nodev ciq-full-installed "$runtime"
    cp -a -- "$base/opt/cashlessiq-agent/." "$runtime/"
    mount -o remount,ro,nosuid,nodev "$runtime"
    umount "$base/opt"
    rmdir "$base/opt"
    test "$(findmnt -n -M "$runtime" -o FSROOT)" = /
    findmnt -n -M "$runtime" -o VFS-OPTIONS | grep -Eq '(^|,)ro(,|$)'
    findmnt -n -M "$runtime" -o FS-OPTIONS | grep -Eq '(^|,)ro(,|$)'
    phase=immutable-inventory
    cd "$base/source"
    /usr/bin/python3 -B -m scripts.install_agent_acceptance verify "$base/artifacts" --release "$release"
    phase=inactive-launchers
    coordinator=0; source=0
    if "$runtime/approved-coordinator" </dev/null; then :; else coordinator=$?; fi
    if "$runtime/approved-credential-source" </dev/null; then :; else source=$?; fi
    test "$coordinator:$source" = 125:125
    printf 'PASS: pinned runtime exact RO mount and backing filesystem; both entries refused inactive invocation\n'
    phase=real-systemd-boundary
    /usr/bin/python3 -B "$base/invoke.py" --boundary-only </dev/null
    trap - ERR

    ;;
approval)
    test ! -e "$base/operator-approval.json"
    (set -o noclobber; cat > "$base/operator-approval.json")
    test "$(wc -c < "$base/operator-approval.json")" -le 2048
    printf 'PASS: approved private operator input staged\n'
    ;;
preflight-fixture|fixture)
    test -f "$base/operator-approval.json"
    test -f "$base/owns-mountpoint"
    unit=ciq-full-fixture.service
    args=()
    if [[ "$1" == preflight-fixture ]]; then
        unit=ciq-full-fixture-preflight.service
        args=(--preflight)
    fi
    test "$(systemctl show -p LoadState --value "$unit")" = not-found
    # Original runtime has its own independent 38-second bound per entry.
    # This unit also bounds the fixture operator, relays, and namespace child.
    printf 'PASS: synthetic fixture launch boundary selected\n'
    code=0
    systemd-run --quiet --wait --pipe --unit="$unit" \
        --property=Type=exec --property=RuntimeMaxSec=720s --property=TimeoutStopSec=8s \
        --property=KillMode=control-group --property=SendSIGKILL=yes --property=Restart=no \
        --property=LimitCORE=0 --property=MemoryMax=512M --property=MemorySwapMax=0 \
        --property=TasksMax=128 --property=UMask=0077 --property=WorkingDirectory="$base/source" \
        "$runtime/venv/bin/python" -B -m scripts.agent_gcp_full_guest "${args[@]}" || code=$?
    if ((code)); then
        printf 'FAIL: synthetic fixture systemd unit returned %s\n' "$code"
        exit "$code"
    fi
    printf 'PASS: synthetic fixture systemd unit finished\n'
    ;;
probe-refusals|probe-expiries)
    test -f "$base/operator-approval.json"
    test -f "$base/owns-mountpoint"
    # The probe has its own directory, moved out of the staging once.
    if ! test -e "$failure"; then
        cat /usr/share/ca-certificates/mozilla/GTS_Root_R*.crt >"$base/failure/google-ca.crt"
        test "$(wc -c < "$base/failure/google-ca.crt")" -ge 1024
        mv -- "$base/failure" "$failure"
    fi
    /usr/bin/python3 -B "$failure/invoke.py" "${1#probe-}"
    ;;
cleanup)
    if test -e "$failure"; then
        if test -f "$failure/unit-name"; then
            read -r owned < "$failure/unit-name"
            [[ "$owned" =~ ^ciq-single-attempt-[a-f0-9]{32}\.service$ ]]
            systemctl stop "$owned" || true
            test ! -e "/sys/fs/cgroup/system.slice/$owned"
            systemctl reset-failed "$owned" 2>/dev/null || true
        fi
        rm -rf -- "$failure"
        echo 'PASS: failure probe staging retired'
    fi
    # Close the owned fixture and independently bounded units before unmounting.
    for unit in ciq-full-fixture.service ciq-full-fixture-preflight.service; do
        if test "$(systemctl show -p LoadState --value "$unit")" != not-found; then
            systemctl stop "$unit"
            test ! -e "/sys/fs/cgroup/system.slice/$unit"
            systemctl reset-failed "$unit" || true
        fi
    done
    shopt -s nullglob
    for marker in "$base"/*.units; do
        mapfile -t units < "$marker"
        test "${#units[@]}" = 2
        for owned in "${units[@]}"; do
            [[ "$owned" =~ ^ciq-single-attempt-[a-f0-9]{32}\.service$ ]]
            systemctl stop "$owned"
            test ! -e "/sys/fs/cgroup/system.slice/$owned"
            systemctl reset-failed "$owned" || true
            if test -f "/run/systemd/system/$owned"; then rm -- "/run/systemd/system/$owned"; fi
        done
        systemctl daemon-reload
        rm -- "$marker"
    done
    if test -f "$base/clinical-container-id"; then
        read -r id < "$base/clinical-container-id" || test -n "$id"
        [[ "$id" =~ ^[a-f0-9]{64}$ ]]
        if docker inspect --format '{{.Name}}' "$id" >/dev/null 2>&1; then
            [[ "$(docker inspect --format '{{.Name}}' "$id")" =~ ^/ciq-full-clinical-[a-f0-9]{32}$ ]]
            docker rm -f "$id" >/dev/null
        fi
        test -z "$(docker ps -aq --no-trunc --filter "id=$id")"
        rm -- "$base/clinical-container-id"
    fi
    if test -f "$base/clinical-container-name"; then
        read -r name < "$base/clinical-container-name" || test -n "$name"
        [[ "$name" =~ ^ciq-full-clinical-[a-f0-9]{32}$ ]]
        id=$(docker ps -aq --no-trunc --filter "name=^/${name}$" --filter "label=ciq.synthetic-session=$name")
        if test -n "$id"; then
            [[ "$id" =~ ^[a-f0-9]{64}$ ]]
            docker rm -f "$id" >/dev/null
        fi
        test -z "$(docker ps -aq --no-trunc --filter "name=^/${name}$")"
    fi
    if test -e /var/lib/cashlessiq-agent; then
        echo 'FAIL: retained synthetic journal requires review; VM shutdown still required'
        # Keep the original persistent evidence. No reset, no new paid start.
    fi
    if test -e "$base/owns-mountpoint"; then
        if findmnt -n -M "$runtime" >/dev/null; then umount "$runtime"; fi
        rmdir "$runtime"
    fi
    if findmnt -n -M "$base/opt" >/dev/null; then umount "$base/opt"; fi
    test ! -e "$runtime"
    rm -rf -- "$base"
    printf 'PASS: execution runtime and test staging retired\n'
    test ! -e /var/lib/cashlessiq-agent
    ;;
*) exit 125 ;;
esac
