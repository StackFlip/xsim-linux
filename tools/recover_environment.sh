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

# No arguments retains the historical four-container recovery. Owners should
# select their own container; coordinators recover the host before dispatch.
usage() { echo "Usage: $0 [--host-only | --container {xsim-native|xsim-native-aux|xsim-bootstrap|xsim-display|xsim-display-aux}]"; }
mode=all
selected_container=
while [ "$#" -gt 0 ]; do
    case "$1" in
        --help|-h) usage; exit 0 ;;
        --host-only) [ "$mode" = all ] || { usage >&2; exit 2; }; mode=host; shift ;;
        --container)
            [ "$mode" = all ] && [ "$#" -ge 2 ] || { usage >&2; exit 2; }
            case "$2" in xsim-native|xsim-native-aux|xsim-bootstrap|xsim-display|xsim-display-aux) ;; *) usage >&2; exit 2 ;; esac
            mode=container; selected_container=$2; shift 2 ;;
        *) usage >&2; exit 2 ;;
    esac
done
# Overrides also let the recovery tests use a private synthetic filesystem.
CACHE=${XSIM_RECOVERY_CACHE:-/mnt/DATA/xsim-linux-cache}
APFS=${XSIM_RECOVERY_APFS:-$CACHE/apfs-fuse/build/apfs-fuse}
DMG=${XSIM_RECOVERY_DMG:-/media/sal/MacVM/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg}
HOST_MOUNT=$CACHE/runtime26-mount
RT="$HOST_MOUNT/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
AUX_DMG=$CACHE/runtime26-original-readonly.dmg
AUX_CRED_MOUNT=$CACHE/native-credentials-runtime-mount
AUX_RUNTIME_MOUNT=$CACHE/native-aux-runtime-mount
CONTAINERS=(xsim-native xsim-native-aux xsim-bootstrap xsim-display)
if [ "$mode" = container ]; then CONTAINERS=("$selected_container"); fi
selected() { local candidate; for candidate in "${CONTAINERS[@]}"; do [ "$candidate" = "$1" ] && return 0; done; return 1; }
DISPLAY_FUSE_LIB=$CACHE/display-root-runtime-environment-v5/fuse-lib
HOST_MOUNT_UNIT=xsim-runtime26-mount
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
# Since 2026-11-01 the cache is again a plain directory on the internal btrfs
# disk /mnt/DATA (it spent 2026-10-31 to 2026-11-01 on the Expansion HDD,
# which failed with USB resets and a forced read-only Btrfs; docs/PORTING.md
# "2026-11-01: cache returned to the internal disk"). Refuse to start
# anything while that restore is still running, while CACHE is empty, or
# while CACHE is still a mount of something else.
RESTORE_LOGS=${XSIM_RECOVERY_RESTORE_LOGS:-/mnt/DATA/xsim-cache-restore-logs}
if [ -d "$RESTORE_LOGS" ] && ! grep -q '"status":"complete"' "$RESTORE_LOGS/result.json" 2>/dev/null; then
    fail "cache restore from the Expansion HDD has not completed ($RESTORE_LOGS/result.json); wait for tools/restore_cache_from_expansion.sh"
    exit 1
fi
if mountpoint -q "$CACHE" 2>/dev/null; then
    fail "$CACHE is a mount point; since 2026-11-01 it must be a plain directory on /mnt/DATA"
    exit 1
fi
if [ -z "$(ls -A "$CACHE" 2>/dev/null)" ]; then
    fail "$CACHE is missing or empty"
    exit 1
fi
log "ok    $CACHE is a plain directory"
require_file "$APFS" "apfs-fuse binary" || exit 1
require_file "$DMG" "original runtime DMG" || exit 1
require_file "$AUX_DMG" "byte-verified DMG copy for xsim-native-aux" || exit 1
log "ok    apfs-fuse, DMG, DMG copy"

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
        # Launch under the user's systemd manager so the FUSE daemon outlives
        # whatever shell or agent harness ran this script. On 2026-10-21 a
        # harness restart killed a host mount started directly from a tool
        # shell and every running container kept a disconnected view of it
        # (docs/coordination-2026-10-21.md). Fall back to a direct launch
        # when the user manager is unreachable.
        if command -v systemd-run >/dev/null 2>&1 && systemctl --user show -p Version >/dev/null 2>&1; then
            systemctl --user reset-failed "$HOST_MOUNT_UNIT.service" 2>/dev/null || true
            log "run   systemd-run --user --unit=$HOST_MOUNT_UNIT -p Type=forking -p KillMode=process $APFS $DMG $HOST_MOUNT"
            host_mount_cmd=(systemd-run --user --unit="$HOST_MOUNT_UNIT" -p Type=forking -p KillMode=process --quiet "$APFS" -o ro "$DMG" "$HOST_MOUNT")
        else
            log "run   $APFS $DMG $HOST_MOUNT (user systemd manager unreachable; direct launch)"
            host_mount_cmd=("$APFS" -o ro "$DMG" "$HOST_MOUNT")
        fi
        if "${host_mount_cmd[@]}"; then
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

# Restore the separate user-readable analysis mount before container work.
# This helper never touches containers or prefixes.
if ! bash "$(dirname "${BASH_SOURCE[0]}")/recover_host_analysis_mount.sh" \
    "$APFS" "$AUX_DMG" "$CACHE/host-runtime-mount"; then
    fail "host analysis mount recovery failed"
fi

if [ "$mode" = host ]; then
    if [ "$failures" -gt 0 ]; then log "RESULT: $failures failure(s)"; exit 1; fi
    log "RESULT: host recovery complete (no container commands issued)"
    exit 0
fi
if ! docker info >/dev/null 2>&1; then
    fail "docker daemon not reachable"
    exit 1
fi

# --- 2. containers ----------------------------------------------------------
log "== 2. docker start"
container_running() { [ "$(docker inspect -f '{{.State.Running}}' "$1" 2>/dev/null)" = true ]; }

# repair_container_host_view <container>
# The cache bind is rprivate, so once the host FUSE daemon behind HOST_MOUNT
# dies a running container keeps a stale "Transport endpoint is not
# connected" view of that path, and a fresh host mount never propagates in.
# Replace the stale view with an in-container mount of the same image at the
# same path. This never restarts the container and never touches a prefix,
# server or Apple file.
repair_container_host_view() {
    local c=$1 src user=ubuntu opts=() env=() read_args=()
    # Bootstrap stages the runtime as root; the inherited user FUSE view can
    # be readable to the default user while denying that actual reader.
    [ "$c" = xsim-bootstrap ] && read_args=(--user root)
    if docker exec "${read_args[@]}" "$c" sh -c "ls \"$HOST_MOUNT\" >/dev/null 2>&1 && test -r \"$RT/sbin/launchd_sim\""; then
        skip "$c sees $RT/sbin/launchd_sim through $HOST_MOUNT"
        return
    fi
    case $c in
        xsim-native-aux) src=$AUX_DMG ;;
        *) src=/runtime-image.dmg ;;
    esac
    case $c in
        xsim-bootstrap) user=root; opts=(-o ro,allow_other) ;;
        # the display image has no fusermount3 for non-root users; use the
        # same root allow_other form as its /ios-mount-root
        xsim-display|xsim-display-aux) user=root; opts=(-o ro,allow_other); env=(--env "LD_LIBRARY_PATH=$DISPLAY_FUSE_LIB") ;;
    esac
    log "run   $c: umount -l $HOST_MOUNT; apfs-fuse ${opts[*]-} $src $HOST_MOUNT (as $user)"
    docker exec --user root "$c" sh -c "umount -l \"$HOST_MOUNT\" 2>/dev/null; true"
    if [ -n "$(docker exec "${read_args[@]}" "$c" sh -c "ls -A \"$HOST_MOUNT\" 2>/dev/null")" ]; then
        fail "$c: $HOST_MOUNT still non-empty after lazy unmount; not mounting over it"
        return
    fi
    if docker exec -d --user "$user" "${env[@]}" "$c" "$APFS" "${opts[@]}" "$src" "$HOST_MOUNT"; then
        :
    else
        fail "$c: apfs-fuse private-view repair exited $?"
        return
    fi
    for _ in $(seq "$MOUNT_WAIT_SECONDS"); do
        docker exec "${read_args[@]}" "$c" sh -c "test -r \"$RT/sbin/launchd_sim\"" 2>/dev/null && break
        sleep 1
    done
    if docker exec "${read_args[@]}" "$c" sh -c "test -r \"$RT/sbin/launchd_sim\"" 2>/dev/null; then
        done_ "$c: in-container $HOST_MOUNT restored ($(docker exec "${read_args[@]}" "$c" sh -c "grep \" $HOST_MOUNT \" /proc/mounts | cut -d' ' -f4"))"
    else
        fail "$c: $HOST_MOUNT not readable within ${MOUNT_WAIT_SECONDS}s"
    fi
}

for c in "${CONTAINERS[@]}"; do
    if ! docker inspect "$c" >/dev/null 2>&1; then
        fail "container $c does not exist"
        continue
    fi
    if container_running "$c"; then
        skip "$c already running"
        repair_container_host_view "$c"
    else
        if docker start "$c" >/dev/null; then
            done_ "started $c"
            [ "$c" = xsim-bootstrap ] && repair_container_host_view "$c"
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
    [[ "$c" = xsim-display || "$c" = xsim-display-aux ]] && exec_args+=(--env "LD_LIBRARY_PATH=$DISPLAY_FUSE_LIB")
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
selected xsim-native && ensure_mount xsim-native - /ios-mount /ios-mount \
    /runtime-image.dmg /ios-mount

# xsim-bootstrap: root-owned reader at /ios-mount-root; /ios-mount is a relative
# symlink to it (bootstrap-v8-install/install.json, bootstrap-host-v21b-install/commands.json).
selected xsim-bootstrap && ensure_mount xsim-bootstrap root /ios-mount-root /ios-mount \
    -o ro,allow_other /runtime-image.dmg /ios-mount-root

# xsim-native-aux has no DMG bind. Its /ios-mount is a relative symlink to the
# root-readable mount of the byte-verified DMG copy (docs/credentials-progress.md).
selected xsim-native-aux && ensure_mount xsim-native-aux root "$AUX_CRED_MOUNT" /ios-mount \
    -o allow_other "$AUX_DMG" "$AUX_CRED_MOUNT"

# Its earlier uid-1000 mount is still documented in docs/native-kernel-progress.md
# (native-aux-runtime-remount/verification.json records this exact command).
selected xsim-native-aux && ensure_mount xsim-native-aux ubuntu "$AUX_RUNTIME_MOUNT" "$AUX_RUNTIME_MOUNT" \
    "$AUX_DMG" "$AUX_RUNTIME_MOUNT"

# xsim-display: root-owned reader at /ios-mount-root like bootstrap, but the
# container image lacks libfuse3, so apfs-fuse needs the recorded library path
# (display-ui-bridge-recovery-v2/container-mount.json).
selected xsim-display && ensure_mount xsim-display root /ios-mount-root /ios-mount \
    -o ro,allow_other /runtime-image.dmg /ios-mount-root

# Auxiliary HID uses the same image/FUSE library recipe in run_display_hid_aux.py.
# It is recovered only when explicitly selected, never added to default recovery.
selected xsim-display-aux && ensure_mount xsim-display-aux root /ios-mount-root /ios-mount \
    -o ro,allow_other /runtime-image.dmg /ios-mount-root

# --- summary ----------------------------------------------------------------
log "== docker ps"
docker ps --filter "name=${selected_container:-xsim}" --format 'table {{.Names}}\t{{.Status}}'
if [ "$failures" -gt 0 ]; then
    log "RESULT: $failures failure(s)"
    exit 1
fi
log "RESULT: environment restored (no darlingserver started; owners start their own)"
