#!/usr/bin/env bash
# Restore the xsim-linux host/container environment after a host reboot.
#
# Order is load-bearing:
#   1. host read-only APFS mount of the runtime DMG (runtime26-mount)
#   2. docker start of the four owner containers
#   3. per-container read-only APFS mounts
# A container that is already running when the host submount appears keeps
# an empty view of it (its cache bind was taken before the submount existed),
# so the host mount must exist before any container starts. This script never
# restarts a running container; it reports and fails instead so the owner can
# decide (docs/bootstrap-progress.md "Original core job scheduling on v5").
#
# Idempotent: every step checks before acting and prints SKIP/DONE/FAIL.
# Exit status is non-zero if any required state is missing at the end.
#
# Privileges: no sudo is needed. The host mount runs apfs-fuse as the invoking
# user without allow_other (the allow_other form fails on this host because
# /etc/fuse.conf lacks user_allow_other; see
# .cache/evidence/bootstrap-v5-runtime-remount/result.json). In-container root
# mounts use `docker exec --user root`, which only needs docker group access.
#
# This script never runs darling, never touches a Darling prefix, and never
# starts a darlingserver. Owners do that in their own containers.
#
# Evidence of the first use: .cache/evidence/environment-recovery-2026-10-14/
set -uo pipefail

APFS=/mnt/DATA/xsim-linux-cache/apfs-fuse/build/apfs-fuse
DMG=/media/sal/e68d6ba3-d975-474d-b87d-c01031d6341e/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg
CACHE=/mnt/DATA/xsim-linux-cache
HOST_MOUNT=$CACHE/runtime26-mount
RT="$HOST_MOUNT/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
AUX_DMG=$CACHE/runtime26-original-readonly.dmg
AUX_CRED_MOUNT=$CACHE/native-credentials-runtime-mount
AUX_RUNTIME_MOUNT=$CACHE/native-aux-runtime-mount
CONTAINERS=(xsim-native xsim-native-aux xsim-bootstrap xsim-display)
MOUNT_WAIT_SECONDS=20

failures=0
host_mount_created_this_run=0

log()  { printf '%s\n' "$*"; }
skip() { log "SKIP  $*"; }
done_() { log "DONE  $*"; }
fail() { log "FAIL  $*"; failures=$((failures + 1)); }

require_file() {
    if [ ! -e "$1" ]; then
        fail "missing $2: $1"
        return 1
    fi
}

# --- 0. preconditions -------------------------------------------------------
log "== preconditions"
require_file "$APFS" "apfs-fuse binary" || exit 1
require_file "$DMG" "original runtime DMG" || exit 1
require_file "$AUX_DMG" "byte-verified DMG copy for xsim-native-aux" || exit 1
if ! docker info >/dev/null 2>&1; then
    fail "docker daemon not reachable"
    exit 1
fi
log "ok    apfs-fuse, DMG, DMG copy, docker"

# --- 1. host mount ----------------------------------------------------------
log "== 1. host runtime26-mount"
host_mounted() { findmnt -n -o FSTYPE "$HOST_MOUNT" 2>/dev/null | grep -q fuse; }
host_ready()   { [ -r "$RT/sbin/launchd_sim" ]; }

if host_mounted && host_ready; then
    skip "host mount present: $(findmnt -n -o SOURCE,OPTIONS "$HOST_MOUNT")"
elif host_mounted; then
    fail "host mount exists but $RT/sbin/launchd_sim is unreadable; not touching it"
else
    if [ -n "$(ls -A "$HOST_MOUNT" 2>/dev/null)" ]; then
        fail "$HOST_MOUNT is not a mount but is not empty; refusing to mount over it"
    else
        log "run   $APFS $DMG $HOST_MOUNT"
        if "$APFS" "$DMG" "$HOST_MOUNT"; then
            for _ in $(seq "$MOUNT_WAIT_SECONDS"); do host_ready && break; sleep 1; done
            if host_mounted && host_ready; then
                done_ "host mount: $(findmnt -n -o SOURCE,OPTIONS "$HOST_MOUNT")"
                host_mount_created_this_run=1
            else
                fail "host mount did not expose $RT/sbin/launchd_sim within ${MOUNT_WAIT_SECONDS}s"
            fi
        else
            fail "apfs-fuse host mount exited $?"
        fi
    fi
fi

# --- 2. containers ----------------------------------------------------------
log "== 2. docker start"
container_running() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ]; }

for c in "${CONTAINERS[@]}"; do
    if ! docker inspect "$c" >/dev/null 2>&1; then
        fail "container $c does not exist"
        continue
    fi
    if container_running "$c"; then
        if [ "$host_mount_created_this_run" = 1 ]; then
            log "warn  $c was already running before the host mount was restored; its cache bind may hide the submount (owner must restart it)"
        fi
        skip "$c already running"
    else
        if docker start "$c" >/dev/null; then
            done_ "started $c"
        else
            fail "docker start $c"
        fi
    fi
done

# --- 3. per-container mounts ------------------------------------------------
log "== 3. in-container APFS mounts"

# in_container_mounted <container> <mountpoint>
in_container_mounted() {
    docker exec "$1" findmnt -n -o FSTYPE "$2" 2>/dev/null | grep -q fuse
}

# in_container_listing_ok <container> <path>  (as the container's default user)
in_container_listing_ok() {
    docker exec "$1" sh -c "ls \"$2\" >/dev/null 2>&1 && ls \"$2\" | grep -q ."
}

# ensure_mount <container> <exec-user or -> <mountpoint> <verify-path> <apfs args...>
ensure_mount() {
    local c=$1 user=$2 mp=$3 verify=$4; shift 4
    local label="$c:$mp"
    if ! container_running "$c"; then
        fail "$label: container not running"
        return
    fi
    if in_container_mounted "$c" "$mp"; then
        if in_container_listing_ok "$c" "$verify"; then
            skip "$label mounted: $(docker exec "$c" findmnt -n -o SOURCE,OPTIONS "$mp")"
        else
            fail "$label is mounted but $verify is empty or unreadable; not touching it"
        fi
        return
    fi
    local -a exec_args=(docker exec -d)
    [ "$user" != "-" ] && exec_args+=(--user "$user")
    exec_args+=("$c" "$APFS" "$@")
    log "run   ${exec_args[*]}"
    if ! "${exec_args[@]}"; then
        fail "$label: docker exec returned $?"
        return
    fi
    for _ in $(seq "$MOUNT_WAIT_SECONDS"); do
        in_container_mounted "$c" "$mp" && in_container_listing_ok "$c" "$verify" && break
        sleep 1
    done
    if in_container_mounted "$c" "$mp" && in_container_listing_ok "$c" "$verify"; then
        done_ "$label mounted: $(docker exec "$c" findmnt -n -o SOURCE,OPTIONS "$mp")"
    else
        fail "$label did not become readable within ${MOUNT_WAIT_SECONDS}s"
    fi
}

# xsim-native: README command, container default user (uid 1000).
ensure_mount xsim-native - /ios-mount /ios-mount \
    /runtime-image.dmg /ios-mount

# xsim-bootstrap: root-owned reader at /ios-mount-root; /ios-mount is a relative
# symlink to it (bootstrap-v8-install/install.json, bootstrap-host-v21b-install/commands.json).
ensure_mount xsim-bootstrap root /ios-mount-root /ios-mount \
    -o ro,allow_other /runtime-image.dmg /ios-mount-root

# xsim-native-aux has no DMG bind. Its /ios-mount is a relative symlink to the
# root-readable mount of the byte-verified DMG copy (docs/credentials-progress.md).
ensure_mount xsim-native-aux root "$AUX_CRED_MOUNT" /ios-mount \
    -o allow_other "$AUX_DMG" "$AUX_CRED_MOUNT"

# Its earlier uid-1000 mount is still documented in docs/native-kernel-progress.md
# (native-aux-runtime-remount/verification.json records this exact command).
ensure_mount xsim-native-aux ubuntu "$AUX_RUNTIME_MOUNT" "$AUX_RUNTIME_MOUNT" \
    "$AUX_DMG" "$AUX_RUNTIME_MOUNT"

# xsim-display mounts nothing: /ios-mount -> mnt/DATA/xsim-linux-cache/runtime26-mount
# through the cache bind, which only works if the container started after step 1.
if container_running xsim-display; then
    if in_container_listing_ok xsim-display /ios-mount/root; then
        skip "xsim-display:/ios-mount sees host runtime26-mount ($(docker exec xsim-display readlink /ios-mount))"
    else
        fail "xsim-display:/ios-mount is empty; it was running before the host mount existed. The display owner must restart xsim-display (docker restart xsim-display) and re-run this script."
    fi
else
    fail "xsim-display not running"
fi

# --- summary ----------------------------------------------------------------
log "== docker ps"
docker ps --filter name=xsim --format 'table {{.Names}}\t{{.Status}}'
if [ "$failures" -gt 0 ]; then
    log "RESULT: $failures failure(s)"
    exit 1
fi
log "RESULT: environment restored (no darlingserver started; owners start their own)"
