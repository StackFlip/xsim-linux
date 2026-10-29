# Cache size ledger

Source for `cache-size.csv`. One row per measurement day of the large cache
(`.cache/large`, the btrfs directory `/mnt/DATA/xsim-linux-cache` that the
owner containers bind-mount at the same path). Written by
`python3 tools/cache_inventory.py`; a second run on the same date replaces
that day's row. The receipt column points at the per-entry `du` listings,
the darlingserver log list and the command record for that row.

Columns:

- `entries`: top-level entries in the cache root (prefixes, overlays, round
  and capture directories, frozen snapshots, images, loose files).
- `apparent_bytes`: `du --apparent-size` over every entry. This is what the
  files hold and what the project's storage cost is; btrfs compression does
  not change it.
- `allocated_bytes`: plain `du`, what the disk actually gives up. The gap to
  `apparent_bytes` is compression plus sparse files, minus reflink sharing.
- `dserver_log_files`, `dserver_log_apparent_bytes`: every `dserver*.log*`
  under the cache. These are darlingserver debug logs inside prefixes; on
  2026-10-29 they were 56 percent of the cache.
- `disk_used_bytes`, `disk_avail_bytes`: the whole filesystem holding the
  cache, from `statvfs`, including anything else on it (`/mnt/DATA/timeshift`).

Space is recovered by compressing cold logs in place with
`python3 tools/cache_compress_logs.py` (plan) and
`sudo python3 tools/cache_compress_logs.py --execute` (rewrite with
`btrfs filesystem defragment -czstd`). A log modified within the last hour
belongs to a running darlingserver and is skipped. Each run leaves a receipt
under `.cache/evidence/cache-compress-logs-<stamp>/`. Archiving cold entries
to another disk is shelved as of 2026-10-29; the containers would not see a
symlink into a different mount.
