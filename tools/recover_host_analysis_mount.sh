#!/usr/bin/env bash
# Restore the read-only host analysis mount as the invoking user, without Docker.
set -euo pipefail
apfs=$1
image=$2
mountpoint=$3
runtime="$mountpoint/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/sbin/launchd_sim"
if findmnt -rn -M "$mountpoint" >/dev/null; then
    if [ -r "$runtime" ] && findmnt -rn -M "$mountpoint" -O ro >/dev/null; then
        echo "SKIP  host analysis mount present and read-only: $mountpoint"
        exit 0
    fi
    echo "FAIL  existing host analysis mount is unreadable or not read-only: $mountpoint" >&2
    exit 1
fi
[ -f "$image" ] || { echo "FAIL  missing read-only runtime DMG copy: $image" >&2; exit 1; }
[ -x "$apfs" ] || { echo "FAIL  missing apfs-fuse executable: $apfs" >&2; exit 1; }
mkdir -p "$mountpoint"
[ -z "$(ls -A "$mountpoint")" ] || { echo "FAIL  refusing to cover nonempty directory: $mountpoint" >&2; exit 1; }
if command -v systemd-run >/dev/null && systemctl --user show -p Version >/dev/null 2>&1; then
    systemctl --user reset-failed xsim-host-analysis-mount.service 2>/dev/null || true
    systemd-run --user --unit=xsim-host-analysis-mount -p Type=forking -p KillMode=process --quiet "$apfs" -o ro "$image" "$mountpoint"
else
    "$apfs" -o ro "$image" "$mountpoint"
fi
for ((attempt=0; attempt<20; attempt++)); do
    if [ -r "$runtime" ] && findmnt -rn -M "$mountpoint" -O ro >/dev/null; then
        echo "DONE  read-only host analysis mount: $mountpoint"
        exit 0
    fi
    sleep 1
done
echo "FAIL  host analysis mount did not become readable and read-only: $mountpoint" >&2
exit 1
