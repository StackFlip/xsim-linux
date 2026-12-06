# Step 6 Visuals & Sub-60s Boot Summary

- **Scope note (`AGENTS.md` rule 4):** This note summarizes Step 6 UI/performance milestones; the four acceptance checks in [`docs/PORTING.md`](PORTING.md) remain unchanged.
- **Verified continuous `.mp4` recording:** [`ios26_5-boot-settings-general-back.mp4`](../.cache/evidence/metal/20261206-step6-sub60s-video/ios26_5-boot-settings-general-back.mp4) (`68.733 s`, `368x800`, 30 fps H.264, `486,835` bytes, SHA-256 `710fd76c730da9c561476dab7c5d1422f14bc72d5bc05cef3f15266292404789`, `0` fatal signals; summary [`video-summary.json`](../.cache/evidence/metal/20261206-step6-sub60s-video/video-summary.json)). It captures Apple logo boot -> Home Screen (live `MercuryPoster` wallpaper, `Calendar` widget, full Home + Dock icons) -> Settings tap (9/9 colored row icons) -> General tap (header gear + 8/8 rows) -> edge swipe back to Settings -> Hardware Home Button (`MainScreenButtonsService` `target = 51` / `Qt::Key_Home`) back to Home Screen, with no X11 cursor or pillarboxes.

## 1. What Was Wrong With Wallpapers, Icons, and Widgets (and What Fixed Them)

### Wallpapers (Black Home Screen -> Live `MercuryPoster` Gradient)
- **`LaunchAngels` & Metal access:** `com.apple.PosterBoard` lives under `System/Library/LaunchAngels` (not `LaunchDaemons`), so it was neither staged nor given Metal host access (`PosterBoard`, `MercuryPosterExtension`, and `*Poster*` extensions).
- **FinderInfo & directory enumeration (`ENOTSUP`):** `PosterBoard` failed saving `PRBPosterExtensionDataStore` because `ATTR_CMN_FNDRINFO` (`setattrlist`/`getattrlist` `user.com.apple.FinderInfo`) and later `bsd_syscall_table[461]` (`xsim_sys_getattrlistbulk` under the shared cache) returned `ENOTSUP`.
- **Large out-of-line (`> 16 KiB`) `@XPC` replies:** Mach-trailer messages carrying OOL `@XPC` bodies returned `<null>` until Mach-trailer OOL unpacking was added in `XsimXPCShmemWire.dylib`.
- **`MercuryPosterExtension` `SIGILL` (`ud2`):** `mldr`'s commpage omitted CPU cache-line bits (`kCache64` / `_COMM_PAGE_CACHE_LINESIZE`), making `vImage_Buffer.createCGImage` (`libswiftAccelerate.dylib`) compute `rowBytes = 0` and trap.

### Icons (Grey Placeholders / Squircles -> Full-Color Liquid Glass Icons)
- **Home & Dock icons:** Software icon rendering looked washed out, and `SpringBoard` (`ICRIconLayer`) returned `nil` placeholders unless `[RBDevice sharedDefaultDevice]` (Metal in `SpringBoard` itself) was available. Bringing up Metal-on-Vulkan (`metal2vulkan` + NVIDIA Vulkan) for `backboardd`, `SpringBoard`, and `iconservicesagent`, plus `IOSurface.Remote` `UseCount` methods (`15/16/17/22/23`) and `IOSurfaceColorSpace` preservation, restored vivid Liquid Glass icons.
- **Settings root & General row icons:** `iconservicesagent` purged `IconsCache` on boot without `_iconservices` (`240:240`) directory ownership, teardown `SIGKILL`ed `iconservicesagent` before `.isdata` caches flushed, and fast navigation left Settings ~1.3 s after first draw before all row icons finished generating. Fixing `_iconservices` ownership (`240:1000` `0775`/`0664`), removing the teardown `SIGKILL`, and warming `IconsCache` (`93–94` files) gave full-color 9/9 Settings root icons and General header + 8/8 row icons.

### Widgets (`Waiting...` Cards & Crashes -> Live `Calendar` Widget)
- **Daemon staging & Metal targeting:** `com.apple.chronod`, `com.apple.pluginkit.pkd`, and `com.apple.FileCoordination` had to be staged alongside Metal access for `WidgetRenderer_Default`, `chronod`, and widget extensions.
- **VM sharing & workloop QoS crashes:** Widget extensions crashed in `libdispatch+0x1cd02` and `libxpc+0x988a` until `anonymous_vm` accepted share masks `0x400043`/`0x400041` and read-only `region.protection == 1` (slot limit raised `128 -> 4096`) and `workloop.c` implemented `POLICY_TIMESHARE`/`RR`/`FIFO` + `CPU_PERCENT` QoS instead of returning `ENOTSUP`.
- **Navigation/background `darlingserver` & workloop crashes:** `darlingserver` `task_info(TASK_NULL)` (`SIGSEGV`) was guarded per XNU, and Wave 6.19 added `UPDATE_INHERITOR = 9` turnstile inheritance for external workloop owners under active sync-IPC, clearing `backboardd`/`runningboardd` `SIGILL` (`ENOTSUP = 45`).
- **Offline `Maps` widget note:** The `Calendar` widget updates and renders live (`SUNDAY 6 / No Events Today`). The offline `Maps` widget remains a plain pale-green card without online map tiles (`--stage-maps-services` was tested in `m10-maps-r1`, regressed boot to `70.4 s`, still rendered no tiles, and hit a `SpringBoard` `SIGSEGV`, so it was kept off).

---

## 2. How Boot Went From ~20 Minutes Down to `< 60 s` (`56.299 s`)

### Verified Progression

| Date | Run | Wall Time | What Changed |
| --- | --- | ---: | --- |
| 2026-11-09 | `r9` / `r12` | `18.5–24.5 min` (`1,111–1,468 s`) | Software CA, 256 B signature reads, 10 s log pauses, workqueue/lock stalls |
| 2026-11-10 | `r28` | `~8.5 min` (`505–513 s` to Home) | Metadata-only signature verifier, futex locks, workqueue growth, `vm_remap` fix |
| 2026-12-04 | Step 5b / 5c | `~6.7–7.6 min` (`403–455 s`) | Metal-on-Vulkan (`lavapipe`/NVIDIA) + `darlingserver` thread-state atomics & runner stack-leak fix |
| 2026-12-05 | Wave 6.7 `K2` | `292.14 s` | Warm tree, 64 KiB buffered `codesign`, parallel host services, zero widget crashes |
| 2026-12-05 | Wave 6.8 `K4` | `181.17 s` | 63.5% Metal dirty-buffer skip (`hash_buffer_128`), `--metal-fast`, quiet logging |
| 2026-12-05 | Wave 6.9 `L2-nocache` | `156.91 s` | `kqchan` callback spinlock (zero teardown `SIGSEGV`), adaptive General capture |
| 2026-12-05 | Wave 6.10 `M2` | `81.65 s` | Uncompressed `dyld_sim` shared cache, shared-cache-safe display bridges, `--no-dumps` |
| 2026-12-05 | Wave 6.13 `M5` | `72.35 s` | `xpcproxy_sim` shared cache, `F_ADDFILESIGS_RETURN` RPC cache, `OS_ACTIVITY_MODE=off`, custom x86-64 fibers, direct `sendmsg` |
| 2026-12-05 | Wave 6.15 `M7-warm2-r2` | `64.88 s` | Inline non-blocking RPCs, 16-item worker batching, inline message control buffers, `XSIM_FAST_SHUTDOWN=1` |
| 2026-12-06 | Wave 6.18 `M10-warm3` | **`56.299 s`** (`53.553 s` interactive, `0` fatals) | 64-entry `filesystem_identity` cache, x86-64 fast string ops, wait-free bitset kqueue map, POSIX `/proc` I/O |

### What Got Fixed
- **Code signature & `dyld_sim` shared-cache loading:** Replaced 256 B per-page hashing and 1-byte `pin()` copies with metadata hashing / 64 KiB buffered hashing and page-bounded `copy()`, added a cached `F_ADDFILESIGS_RETURN` RPC (`0x5853000AU`), built an uncompressed `dyld_sim` shared cache with shared-cache-safe XPC/IOSurface/Metal bridge validators, and enabled `DYLD_SHARED_CACHE_DIR` in `Bootstrap.Self` so every `xpcproxy_sim` spawn also uses the shared cache.
- **GPU offloading & buffer dedup:** Moved rendering off CPU software paths onto NVIDIA Vulkan via `metal2vulkan`, and skipped re-uploading unchanged Metal buffers with `hash_buffer_128()` (~63–68% buffer syncs skipped).
- **`darlingserver` runtime & concurrency bottlenecks:** Eliminated 9–10 s server freezes (thread-state atomics + `dtape_mutex_try_lock` fix) and the `kernelAsync` 64 KiB stack leak; set `OS_ACTIVITY_MODE=off` (cutting `diagnosticd` CPU to `0 s` without breaking `_os_state_add_handler`); replaced `getcontext`/`setcontext` with custom x86-64 fibers (`xsim_fiber_*`); added `trySendDirect` `sendmsg` + inline `_inlineControl[64]` buffers; ran 35 non-blocking RPCs inline on the epoll loop with 16-item worker batching; gated `Kprintf` behind debug logging; and replaced C++ `/proc` streams with stack-buffered POSIX reads (`proc-short-bsd.cpp`).
- **Hot guest kernel-adapter calls:** Added a 64-entry `filesystem_identity` cache (`-94.5%` calls), replaced `libsystem_platform.dylib` generic loops with x86-64 `rep stosq` / SSE2 / `tzcntq` string ops, and replaced `libxsim_kernel_base.dylib:_map_foreach`'s linear 524,288-slot scan with a wait-free 2-level bitset (`tzcntq`).
- **Harness & teardown trim:** Tightened frame/manifest polling, enabled adaptive frame-change capture + single-decode Home checks + parallel service startup/archival, stopped writing per-call debug dumps under `--no-dumps`, and enabled `XSIM_FAST_SHUTDOWN=1` (~1–2 s teardown).
