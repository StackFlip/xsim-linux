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

- **Verified component milestones (2026-12-03, not full Simulator Metal GUI
  compositing yet):** Steps 1 & 1b mapped `MTLSimDriver`, `MetalSerializer`,
  `MTLSimImplementation`, and `MTLCompiler` (`simulatorDummyPlugin`, inline
  `MTLB` `"functionIR"`). Steps 2–3b (`XsimMetalHostSim.dylib` +
  `XsimXPCShmemWire.dylib` + `metal-sim-server` + native Linux
  `metal-vulkan-host` on Mesa `lavapipe` + frozen `display-provider`
  `0bf5f7ed`) passed the `iconservicesagent` icon rendering check on live
  `metal-boot-r8`: `iconservicesagent[1040]` completed `27/27` Vulkan command
  buffers (`status = 4, error = 0`), `11/11` non-zero `RGhA` IOSurface
  writebacks (`messageType = 13`), `0` SpringBoard `"layer data size zero"`
  warnings, and persisted full-color `192x192` Liquid Glass `.isdata` icons
  (`Messages` `3D0A9CB9` + `Safari` `537BE18E`,
  `.cache/evidence/metal/20261203-step3b-pass4-iosurface-r1/report.md`).
- **Verified Step 4 Metal GUI compositing & full-color Home Screen icons
  (2026-12-04, trace harness on both NVIDIA and Mesa `lavapipe`):** Fixed the
  `darlingserver` thread-state atomic race + `dtape_mutex_try_lock` bug (`b-fix`,
  `cf9cf1e5`), built `--release` `metal-vulkan-host` (`d9fd307a`), and widened
  Metal targeting to `backboardd,iconservicesagent,SpringBoard` with
  `XSIM_CA_SOFTWARE_RENDERER=0` on `backboardd`. Both **NVIDIA**
  (`20261204-step4-nvidia-fix-r2`: `8,292` messages, `408/408` submits
  `status = 4, error = 0`, `201/204` non-zero IOSurface writebacks, `107,868`
  saturated pixels in `frames/000015-39-last.png`) and **Mesa `lavapipe`**
  (`20261204-step4-lavapipe-fix-r1`: `8,040` messages, `401/401` submits
  `status = 4, error = 0`, `204/207` non-zero IOSurface writebacks, `107,876`
  saturated pixels in `frames/000014-47-last.png`) display all 10 visible
  full-color Liquid Glass Home Screen icons (`0` software `IconRendering`
  fallbacks, `0` real `darlingserver` freezes).
- **Verified Step 5a NVIDIA, Step 5b Mesa `lavapipe`, `op = 8`, and Step 5c default clean-boot integration (2026-12-04, component/boot-trace scope):**
  - **Step 5a NVIDIA (`20261204-step5a-settings-nvidia-r3`):** Added Metal compute pipeline creation/deletion (`op = 11 / 1006`) and compute command encoding (`encoderType = 1`, commands `134, 135, 200..215`) across `metal-sim-server` and `metal-vulkan-host`, unblocking `backboardd`'s `compute_average_luma` / `compute_sum_luma` kernels (`30` compute dispatches; `419/419` submits `status = 4, error = 0` across `backboardd`, `SpringBoard`, `iconservicesagent`, and `Preferences[2292]`) and proving Qt + Indigo pointer navigation from Home Screen -> `Settings` -> `General` (`interactive-settings.json` `passed: true`, `44` frames).
  - **Step 5b Mesa `lavapipe` parity + `darlingserver` runner stack-leak fix (`00ff3bf8`):** After initial `lavapipe` `r1` (`20261204-step5b-settings-lavapipe-r1/report.md`) hit a host OOM kill from `1.95M` × `64 KiB` stack allocations in `darlingserver`'s `kernelAsyncRunnerThreadWorker`, Claude Fable 5.2 landed `native/patches/darlingserver-kernel-runner-self-reference.patch` (`00ff3bf8`; canonical server bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix`, `darlingserver` `65b71ea5`, flat `VmData 0.03 -> 0.075 GiB`, `VmSwap: 0`). Mesa `lavapipe` then passed interactive `Settings -> General` (`20261204-step5b-dserver-stack-pileup/fix-r2/harness/report.md`: `392/392` submits `status = 4, error = 0`, `32` compute dispatches, `0` host errors, `55` frames, `interactive-settings.json` `passed: true`).
  - **`op = 8` (`newTextureViewWithPixelFormat:textureType:levels:slices:`) & Step 5c default integration:** Implemented `XSIM_MVH_OP_NEW_TEXTURE_VIEW_EX = 19` (`26/26` `cargo test` passed; release `metal-vulkan-host` `78a84937`, `metal-sim-server` `ed9f3311`); live NVIDIA boot (`20261204-step5c-op8-nvidia-r1/report.md`) passed with `14/14` `op = 8` calls succeeding, `0` `unsupported_error_set=1` across `8,138` messages, `413/413` submits `status = 4, error = 0`, and `48` interactive frames. Froze `/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1` (`f4a45fb6...`) and wired Metal-on-Vulkan into the `xsim-display` clean-boot stack (`tools/metal_host_config.py`, `prepare_clean_boot.py`, `run_display_host_services.py`, `run_clean_boot.py`).
- **Verified (Step 6a–6g visuals, `56.299 s` warm boot, `17/17` bundled apps, Simulator networking, `Maps` 3D globe, `MobileSafari` HTTPS & frame-time attribution on NVIDIA Vulkan):**
  - **6a–6d Complete:** Vivid Settings/General icons, Home Screen widgets (`chronod` + `pkd`), `PosterBoard` wallpaper (`LaunchAngels`), `56.299 s` warm boot (`M10-warm3`), and `68.733 s` Settings → General → Back video ([step6-visuals-and-sub60s-summary.md](step6-visuals-and-sub60s-summary.md)).
  - **6e Waves 6.24–6.26 Complete (`17/17` apps):** `IOSurface.Remote` `SetPurgeable` (method `13`), writable missing-leaf + `0x10000` TCC sandbox tokens, `proc_info_extended_id` (`356`), `datamigrator` upgrade migration, and guarded-FD + `pthread_fchdir` cleared `MobileSafari` (Start Page), `Photos` (6 sample photos), `Contacts` (6 contacts), `Files` (`"Recents / No Recents"`), `Fitness`, `Shortcuts`, and all other local bundled apps (`10/10` Batch 1, `7/7` Batch 2-r3, `0` `Metal/Vulkan` warnings, `0` `launchd` crashes).
  - **6f Waves 6.27a–6.27e Complete (Simulator networking, `Maps` 3D globe & live `Safari`):** Cleared Layer 0 accounts/DNS (`_trustd`, `_securityd`, `_distnote`, `resolv.conf`), Layer 1 kernel networking (`PF_ROUTE`, Apple interface ioctls, `connectx`/`NECP`, `nw_path` satisfied `status=1`), and Layer 2 bridges/daemons + `EVFILT_SOCK`/`EVFILT_WRITE`/`EVFILT_READ` (`xsim_mdns_bridge`, `xsim_configd_host` + `configd_sim`, `trustd`, `distnoted`, `geod`), passing `5/5` L2 checks including live `NSURLSession` HTTPS (`l2-probe-r6b` `12.746 s`), `geod` downloading `86` `DvMt` map tiles (`0` failed), and `3/3` warm `Maps`/`News`/`Safari` launches. Wave 6.27c (`commit 5cffb338`) added XNU cooperative workqueues, `512 MiB` image cap, WebKit sandbox extensions, SFB Present Callback (`msgh_id=12`), and IOSurface texture clamp (`safari-maps-coop-r3`: `2/2` opened/home, full vector `Maps` + `GeneralMapsWidget`, `0` crashes). Waves 6.27d–6.27e (`commit 43d70ece`, frozen `wave6_27e-filero/b-fix` `cf51c4b9`) added read-only file-backed `MAP_PRIVATE` VM sharing (`native/private_vm_share.h`), fixed the `DarlingServer::Thread::Thread` dangling reference (`src/thread.cpp:239`), returned `KERN_NOT_SUPPORTED` from `mach_memory_entry_ownership` (`duct-tape/src/memory.c:794`), unshifted `Meta_L` on Xvfb for `Cmd + -` zoom, and seeded `AFPreferences` dictation plists + typed-URL quiescence — verifying the **live textured 3D Earth globe** in Apple `Maps` (`run5`, `color_pixels=788236`, `0` fatals/crashes) and **live HTTPS rendering** of `https://stackflip.dev` in `MobileSafari` (`run11`, `scroll_delta=12.5`, `0` fatals/crashes).
  - **6g Measure-only frame-time attribution trace Complete (`commit 385bee1d`):** Opt-in `XSIM_FRAME_TRACE=1` (`run3`, `maps,settings,calendar`, `3/3` opened/home, `0` crashes, `0` warnings, `295` interactive frames / `543` Metal submits) measured `279.19 ms` median `dt` (`273.20 ms` active burst / `3.66 fps`): `167.88 ms/frame` (`61.4%`) synchronous SFB export (`100.38 ms` `--trace-origin 1` SHA-256 + `63.06 ms` `11.7 MiB` Unix socket write), `38.92 ms/frame` (`14.2%`) Metal/Vulkan (`18.29 ms` GPU→CPU readback + `12.05 ms` `wait_until_completed`), `4.02 ms/frame` (`1.5%`) capture relay, and `62.45 ms/frame` (`22.9%`) guest/XPC/VSync (`.cache/evidence/metal/20261206-step6g-frame-attribution/run3/frame-attribution.md`).
- **Clean-Product Roadmap (Stage 4 `StackFlip` — Next / Not Started; Council Decisions 2026-12-06, synced in `.cache/visuals/xsim-plan.html`):**
  - **Perf & Boot (`3–0` council):** Defer the zero-copy/async Metal display rewrite (`30 fps` bare min / `60 fps` expected min / `120 fps` stretch on ProMotion-capable displays) and `10–20 s` boot target to **Stage 4 clean product (`StackFlip`)**; hold `<= 60 s` warm-boot budget in labs.
  - **Coverage & Guarantee (`2–0` council):** Defer the **3-Tier compatibility contract** (Tier 1 release-blocking 100%, Tier 2 v1.x, Tier 3 explicit Rule 5 refusals) and **5-Part release guarantee** (unified refusal ledger with zero silent refusals, static iOS 26.5 binary scan, XNU contract tests, `30–50` third-party open-source apps + XCTests on GPU Vulkan + `lavapipe`, published compatibility table) to Stage 4 clean product.
