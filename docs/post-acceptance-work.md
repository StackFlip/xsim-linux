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

Real-partition measurements on 2026-11-16 used verified copies of `fs1/b1`
on the internal ext4 SSD and external xfs SSD, two corrected attempts each.
Ext4 reached home in 624.861 and 562.467 seconds; xfs reached home in
553.566 seconds in one attempt and lost SpringBoard to SIGSEGV before home
in the other. All three home runs delivered a Qt Settings tap, then Preferences
exited with SIGSEGV before its list was recognized. Registration took
10.034–10.886 seconds. All four corrected attempts reaped their owned
processes without missing the server cleanup deadline. Initial setup failures
included a missing validator root certificate; restoring its unchanged bytes
removed the lsd crash loop. No ExecWitness errno 95 appeared on ext4 or xfs.
These runs establish neither a complete Settings lifetime nor a speedup:
disk, filesystem, installed-tool placement and host load differ from the
btrfs hard-disk baseline. Detailed attempts, pressure counters, crash counts,
validation and cleanup are recorded in
`.cache/evidence/robustness/20261116-filesystems-r3/report.md`.

## Metal host service (v1 scope)

On 2026-11-20 the user decided Metal is in scope for v1 (software rendering is
not acceptable as the final answer), and on 2026-12-03 confirmed the
`metal2vulkan` + Mesa `lavapipe` host-service plan in
[docs/metal-plan.md](metal-plan.md).

- **Verified component/trace milestones (2026-12-03, not GPU execution or
  full-color icons yet):** Steps 1 & 1b mapped `MTLSimDriver`, `MetalSerializer`,
  `MTLSimImplementation`, and `MTLCompiler` (`simulatorDummyPlugin`, inline
  `MTLB` `"functionIR"`). Steps 2 & 2b (`XsimMetalHostSim.dylib` +
  `XsimXPCShmemWire.dylib` + `metal-sim-server`) completed all three
  `messageType = 0` handshakes and zero-copy `xpc_shmem` buffer transfers
  (`messageType = 1`) in standalone probes and isolated booted
  `iconservicesagent` traces before truthfully returning unsupported
  (`.cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/report.md`).
  Step 3's offline readiness check verified Rust `1.100.1`, out-of-tree
  `metal2vulkan` (`d8735b75f`), Mesa `lavapipe` (`1.4.354`), and `121/121`
  Apple `.metallib` bitcode decodes
  (`.cache/evidence/metal/20261203-m2v-lavapipe-check-r1/report.md`).
- **Pending implementation (not built yet):** **Step 3a** (native Linux
  `metal2vulkan-runtime` + `lavapipe` worker + Darling `AF_UNIX` bridge for
  `messageType = 0, 1, 7, 14` and `12/op=37` to unblock booted
  `iconservicesagent` past `messageType = 1` and capture live shaders/ops),
  **Step 3b** (remaining RenderBox/IconRendering shader, pipeline, texture, and
  command execution -> full-color `.isdata` icon verification), and **Step 4**
  (widen to QuartzCore and remove `XsimCASoftwareSim.dylib`; `backboardd` still
  uses QuartzCore software rendering today).
