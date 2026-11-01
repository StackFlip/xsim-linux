#!/usr/bin/env bash
# Copy the large cache back from the Expansion HDD to the internal disk,
# retrying across the HDD's USB resets and "becoming ready" timeouts.
#
# Usage (as root in the host mount namespace, see docs/PORTING.md
# "2026-11-01: cache returned to the internal disk"):
#   tools/restore_cache_from_expansion.sh
#
# Loop, at most MAX_ATTEMPTS times:
#   1. If SRC_MOUNT is not mounted and the Expansion filesystem (SRC_UUID)
#      is present as a block device, mount it read-only (a source only
#      needs reads; a read-only mount also keeps Btrfs from aborting a
#      write transaction on the next USB reset).
#   2. Wait until SRC/MARKER is readable (the drive answers).
#   3. rsync -aHAXSx --numeric-ids --partial SRC/ DST/ with a log per
#      attempt. Exit 0 means the tree is complete; any other exit (23/30 on
#      read errors, 20 on a timeout) sleeps SLEEP_SECONDS and retries; the
#      partial files already written are reused by the next attempt.
#   4. After a clean pass, a dry-run itemised comparison must list nothing
#      before the job reports success.
# Every attempt's exit code and elapsed time goes to LOG_DIR/attempts.tsv,
# the final verdict to LOG_DIR/result.json. The script never deletes
# anything, never writes under SRC, and never touches a container or a
# Darling prefix. Nothing in SRC is an Apple file we may edit: rsync only
# reads it.
set -uo pipefail

SRC_MOUNT=${SRC_MOUNT:-/media/sal/Expansion}
SRC=${SRC:-$SRC_MOUNT/xsim-linux-cache}
SRC_UUID=${SRC_UUID:-d13ed447-97d8-4cb1-9d01-dcf36b7ee6b6}
DST=${DST:-/mnt/DATA/xsim-linux-cache}
MARKER=${MARKER:-runtime26-original-readonly.dmg}
LOG_DIR=${LOG_DIR:-/mnt/DATA/xsim-cache-restore-logs}
MAX_ATTEMPTS=${MAX_ATTEMPTS:-500}
SLEEP_SECONDS=${SLEEP_SECONDS:-60}
WAIT_SECONDS=${WAIT_SECONDS:-30}
RSYNC=${RSYNC:-rsync}
RSYNC_EXTRA=${RSYNC_EXTRA:-}
# Set MOUNT_SOURCE=0 to skip step 1 (tests, or a source mounted by hand).
MOUNT_SOURCE=${MOUNT_SOURCE:-1}

mkdir -p "$LOG_DIR" "$DST" || exit 2
ATTEMPTS=$LOG_DIR/attempts.tsv
[ -s "$ATTEMPTS" ] || printf 'attempt\tstart\tend\texit\telapsed_s\n' > "$ATTEMPTS"

now() { date -Is; }
log() { printf '%s %s\n' "$(now)" "$*" | tee -a "$LOG_DIR/restore.log"; }

source_mounted() { findmnt -n "$SRC_MOUNT" >/dev/null 2>&1; }

ensure_source_mounted() {
    [ "$MOUNT_SOURCE" = 1 ] || return 0
    source_mounted && return 0
    local dev=/dev/disk/by-uuid/$SRC_UUID
    if [ ! -e "$dev" ]; then
        log "wait: $dev absent (drive not enumerated yet)"
        return 1
    fi
    mkdir -p "$SRC_MOUNT"
    log "run: mount -o ro,noatime $dev $SRC_MOUNT"
    timeout 600 mount -o ro,noatime "$dev" "$SRC_MOUNT"
    local rc=$?
    log "mount exit=$rc"
    [ "$rc" -eq 0 ]
}

source_readable() {
    timeout "$WAIT_SECONDS" head -c 4096 "$SRC/$MARKER" >/dev/null 2>&1
}

write_result() {
    local status=$1 attempt=$2 extra=${3:-}
    printf '{"status":"%s","attempts":%s,"src":"%s","dst":"%s","finished":"%s"%s}\n' \
        "$status" "$attempt" "$SRC" "$DST" "$(now)" "$extra" > "$LOG_DIR/result.json"
}

attempt=0
while [ "$attempt" -lt "$MAX_ATTEMPTS" ]; do
    attempt=$((attempt + 1))
    if ! ensure_source_mounted || ! source_readable; then
        log "attempt $attempt: source not readable; sleeping $SLEEP_SECONDS s"
        printf '%s\t%s\t%s\t%s\t%s\n' "$attempt" "$(now)" "$(now)" "unreadable" 0 >> "$ATTEMPTS"
        sleep "$SLEEP_SECONDS"
        continue
    fi
    start=$(date +%s)
    log "attempt $attempt: rsync start"
    # shellcheck disable=SC2086
    "$RSYNC" -aHAXSx --numeric-ids --partial --info=progress2,stats2 \
        --log-file="$LOG_DIR/rsync-attempt-$attempt.log" $RSYNC_EXTRA \
        "$SRC/" "$DST/" > "$LOG_DIR/rsync-attempt-$attempt.progress" 2>&1
    rc=$?
    end=$(date +%s)
    printf '%s\t%s\t%s\t%s\t%s\n' "$attempt" "$(date -Is -d @"$start")" "$(now)" "$rc" "$((end - start))" >> "$ATTEMPTS"
    log "attempt $attempt: rsync exit=$rc after $((end - start)) s"
    if [ "$rc" -eq 0 ]; then
        log "verify: dry-run itemised comparison"
        # shellcheck disable=SC2086
        "$RSYNC" -aHAXSx --numeric-ids --dry-run --itemize-changes $RSYNC_EXTRA \
            "$SRC/" "$DST/" > "$LOG_DIR/verify.txt" 2>&1
        vrc=$?
        lines=$(grep -c . "$LOG_DIR/verify.txt" || true)
        if [ "$vrc" -eq 0 ] && [ "$lines" -eq 0 ]; then
            log "verify: 0 differences; restore complete after $attempt attempt(s)"
            write_result complete "$attempt"
            exit 0
        fi
        log "verify: exit=$vrc, $lines line(s); retrying"
    fi
    sleep "$SLEEP_SECONDS"
done
log "gave up after $MAX_ATTEMPTS attempts"
write_result incomplete "$MAX_ATTEMPTS"
exit 1
