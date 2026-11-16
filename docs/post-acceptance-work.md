# Post-acceptance work

Work deferred until all four checks in `docs/PORTING.md` "Acceptance evidence
still needed" pass. None of it changes a `Blocker:` line or a metrics row
before then.

## Host filesystem portability

Recorded 2026-10-30. Every measured run so far uses btrfs (`/mnt/DATA`). The
port should run on any ordinary Linux filesystem, the way Wine does: use the
generic kernel interfaces, and where a filesystem has no answer, give the
answer macOS gives for a filesystem without that feature. No code is needed
for each filesystem.

### What to change

1. **`attr_flags()` in `native/filesystem.c` (`ATTR_CMN_FLAGS`).** Remove the
   `f_type == btrfs` check. `FS_IOC_GETFLAGS` goes through the common VFS
   `fileattr_get` path (Linux 5.13+), and the `FS_*_FL` constants mean the same
   thing on ext4, xfs, btrfs, tmpfs, f2fs and overlayfs. Map them once:
   - `FS_IMMUTABLE_FL` (`0x10`) → `SF_IMMUTABLE` (`0x20000`)
   - `FS_APPEND_FL` (`0x20`) → `SF_APPEND` (`0x40000`)
   - `FS_NODUMP_FL` (`0x40`) → `UF_NODUMP` (`0x1`)
   - Ignore storage-only bits such as `FS_EXTENT_FL` (`0x80000`),
     compression and copy-on-write hints.

   If the ioctl is unsupported (`ENOTTY`/`EOPNOTSUPP`, e.g. some FUSE mounts),
   report flags 0. That is what macOS reports on a filesystem without BSD
   flags. Cite the XNU behavior when making the change.
2. **Observer and fixture device comparisons.** `DEVID`/`st_dev` already use
   a guest identity (`xsim_filesystem_identity`) and work on any filesystem.
   The btrfs-only problem is in test and observer code that expects the
   `/proc/<pid>/maps` device to equal the `stat` device. On btrfs, `stat`
   reports a per-subvolume device (`0:57`) and maps reports `00:56`
   (`docs/bootstrap-progress.md` 3578, 3588). Compare by inode plus content
   SHA, or accept either device number, so `TMPDIR` can be on any filesystem.
3. **Cleanup timing.** Btrfs teardown flushes through `write_all_supers` →
   `barrier_all_devices` (`docs/observer-suite-diagnosis-20261028.md`). This
   affects timing only and needs no filesystem-specific code. Keep the
   existing timeout limits.

### How to check it

Make an ext4 loopback image (`truncate -s 1G img; mkfs.ext4 img; mount -o loop`)
and run `python3 -m unittest discover -s tests` with `TMPDIR` on it. One
filesystem other than btrfs is enough to catch leftover btrfs assumptions.
Optionally repeat on xfs.


### Measured portability work — 2026-11-16

The flags adapter now uses the generic inode ioctl on every filesystem and
maps immutable, append-only and nodump. Unsupported flag interfaces return
zero, following XNU `bsd/vfs/kpi_vfs.c:2923–2924`; other errors, xattr refusal,
and object/stability checks remain. Cache-bind inventory aliases no longer
require btrfs. Tests now explicitly select outside-cache paths when that is
the property under test, instead of assuming `TMPDIR` is outside the cache.

Real attribute probes passed on btrfs, ext4, xfs and tmpfs. Full ext4/xfs
discovery exposed stale nodump and temporary-path assumptions, corrected in
this round; corrected affected suites passed 58 tests on each filesystem.
Namespace tests fail in the private container but pass on the host. The
ext4-only context-lock timeout also passed its host rerun. Complete initial
runs were not green: ext4 3107 tests/9 failures/1 error/42 skips; xfs 3110
tests/9 failures/42 skips. Counts differ because added tests were loaded
while the two runs were active. No full post-fix ext4/xfs pass is claimed.

GUI lifetimes on unchanged or rebuilt outputs remain unmeasured: the session's
mandatory T3 device tool reports iOS unavailable and has no device binding for
this Linux port. No acceptance, runtime portability or original-process flags
answer is claimed. Evidence and build/final-validation status:
`.cache/evidence/robustness/20261116-filesystems-r1/report.md`.

Final validation: host discovery passed 3,110 tests with 42 skips and no failures
or errors (1,959.531 s). Clean build `/mnt/DATA/xsim-linux-cache/fs1/b1` passed
all six stages; image `xsim-clean-fs:20261116-b1` was built. Private containers
are stopped and loop mounts/devices detached. The required unchanged/rebuilt
GUI lifetimes remain unperformed for the device-tool limitation above.
