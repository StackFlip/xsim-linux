# Metal on Linux: decision and starting plan

Written 2026-11-20 so that a later thread can start this work without the
conversation it came from. On 2026-12-03, Steps 1, 1b, 2, 2b, 3, 3a, and
Step 3b Passes 1–4 completed (`iconservicesagent` full-color `.isdata` icons on
Mesa `lavapipe`). On 2026-12-04, Step 4 completed on **both** NVIDIA and Mesa
`lavapipe` after fixing a `darlingserver` thread-state atomic race (`b-fix`,
`cf9cf1e5`), building release `metal-vulkan-host`, and extending Metal targeting
to `SpringBoard`: `backboardd`, `SpringBoard`, and `iconservicesagent` all
render via Vulkan and display crisp full-color Liquid Glass Home Screen icons.
**Steps 5a (NVIDIA), 5b (Mesa `lavapipe` parity after `00ff3bf8` stack-leak fix),
`op = 8` (`newTextureViewWithPixelFormat:textureType:levels:slices:`, NVIDIA),
Step 5c (default display clean-boot Metal integration + frozen `metal-host-snapshot-v1`),
and Step 6a–6d (Settings/General icons, Home Screen widgets, PosterBoard wallpaper,
`56.299 s` warm boot, and `68.733 s` interactive video) are now verified.
Step 6e (`17/17` bundled apps, Wave 6.26), Step 6f (Layer 0+1+2 Simulator
networking + Waves 6.27a–6.27e full vector Maps, textured 3D Earth globe, and
live MobileSafari HTTPS rendering of `stackflip.dev`),
and Step 6g (measure-only frame-time attribution trace across `295` interactive
frames on NVIDIA Vulkan) are now verified; next is Stage 4 clean product
(`StackFlip`); visual roadmap: `.cache/visuals/xsim-plan.html`.**

## Status

Blocker: Synchronous SFB frame export (`167.88 ms/frame`: `100.38 ms` trace-origin SHA-256 + `63.06 ms` 11.7 MiB Unix socket write) plus Metal-on-Vulkan GPU->CPU IOSurface readback (`18.29 ms/frame`) and synchronous `wait_until_completed` (`12.05 ms/frame`) hold the prototype Step 6 display path at a `279.19 ms` median frame interval (`273.20 ms` active burst / `3.66 fps`) in `Step 6g`, while Stage 4's zero-copy clean-product rewrite (`30 fps` bare min / `60 fps` expected min / `120 fps` stretch) has not started.
Evidence: .cache/evidence/metal/20261206-step6g-frame-attribution/run3/run-receipt.json
Next: Keep labs frozen (`<= 60 s` warm-boot baseline `56.299 s`) and begin Stage 4 clean-product (`StackFlip`) work when authorized: zero-copy dma-buf/memfd IOSurface display off Xvfb, async Metal command submission, GPU-direct Qt Vulkan/EGL present, `10–20 s` boot, and 3-Tier / 5-Part compatibility guarantee.

## The decision

On 2026-11-20 the user decided that **Metal is in scope for v1**. Software
rendering is not acceptable as the final answer. A proposal to "keep software
rendering for v1 and treat Metal as a later, separate workstream" was rejected
outright. Do not propose deferring Metal past v1.

On 2026-12-03 the user confirmed the recommended Vulkan/`metal2vulkan` + Mesa
`lavapipe` host-service approach below (`Rust 1.98+`,
`GPL-2.0-or-later OR LGPL-3.0-or-later`) and authorized Step 1b disassembly,
Step 2 handshake bringup, and Step 3 toolchain verification.

## What exists today

- Historically, QuartzCore on `backboardd` declined Metal via
  `XsimCASoftwareSim.dylib` (`XSIM_CA_SOFTWARE_RENDERER=1`) and the default
  boot composition failed `com.apple.metal.simulator*` lookups (24–30 per
  lifetime, `.cache/evidence/robustness/20261120-token-service-race/compare-claude/report.md`),
  keeping all four initial acceptance checks on QuartzCore's software renderer.
- **Step 5c default display clean-boot integration (2026-12-04):** Frozen
  read-only `/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1` (`f4a45fb6...`)
  and `tools/metal_host_config.py` are now wired into the default `xsim-display`
  clean-boot stack (`tools/prepare_clean_boot.py`,
  `tools/run_display_host_services.py`, `tools/run_clean_boot.py`; `74`
  targeted unit tests passing). `tools/run_simulator_bootstrap.py` is the
  separate legacy `xsim-bootstrap` runner, and live `run_clean_boot.py`
  invocations against older frozen container `controller/` directories use
  `--diagnostic` or a rebuilt controller snapshot.
- **Verified Steps 4, 5a, 5b & `op = 8` (2026-12-04, trace harness on both
  NVIDIA and Mesa `lavapipe`):** With leak-fixed `darlingserver` `b-fix`
  (`/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix`,
  `00ff3bf8`, `65b71ea5`), release `metal-vulkan-host` (`78a84937`),
  `metal-sim-server` (`ed9f3311`), `XSIM_CA_SOFTWARE_RENDERER=0`, and
  `XSIM_METAL_HOST_TARGET_PROG=backboardd,iconservicesagent,SpringBoard,Preferences`,
  all four processes render concurrently over Metal-on-Vulkan through interactive
  Home Screen -> **Settings** -> **General** on **both** NVIDIA (`op = 8`
  `r1`: `413/413` submits `status = 4, error = 0`, `14/14` `op = 8`, `0`
  unsupported) and Mesa `lavapipe` (`fix-r2`: `392/392` submits
  `status = 4, error = 0`, `32` compute dispatches, `VmData 0.03 -> 0.075 GiB`,
  `interactive-settings.json` `passed: true`). Remaining full-Simulator gaps
  (`Preferences` grey row icons, `Waiting...` widgets, black wallpaper, and
  cutting `~188 s` boot to `<= 60 s`) form **Step 6a–6d** below.

## How Apple's simulator does Metal

The simulator runtime does not contain a GPU driver. Recorded in
`docs/archive/native-display-progress-before-2026-11-08.md:8832`, with
disassembly under `.cache/evidence/runtime-render-boundary/`
(`Metal-disassembly.txt`, `Metal-imports.txt`, `CAMetalContextCreate.txt`):

1. Inside the simulator, Metal loads the runtime's `MTLSimDriver` and calls its
   `_MTLCreateSimulatorDevice`.
2. The driver checks `bootstrap_look_up` for `com.apple.metal.simulator.<getprogname()>`
   and falls back to bare `com.apple.metal.simulator`, opens a sim2host Mach
   XPC connection (`xpc_connection_enable_sim2host_4sim`), and completes a
   `messageType = 0` handshake returning `processRef`, `version`,
   `registryID`, and optional `hostFeatureProfile`.
3. It then sends serialized GPU operations (`MetalSerializer` + direct `MTLSimDriver`
   commands) and inline compiled bitcode (`messageType = 15`) over up to three
   connections (`main`, `resource`, `compiler`).
4. On a Mac the service is `SimMetalHost.xpc`, shipped in Apple's
   SimRenderingServices plugin. It links real macOS Metal and IOSurface and
   replays the operations. Its plist requires an NSApplication run loop
   (`docs/runtime-bootstrap.md:128`).

So the missing piece on Linux is the host service. The question "Metal to
Vulkan translation?" is answered by where the translation sits: in our own host
service, not inside the Apple processes.

## Why this matters now: the faded icons

In the 2026-11-20 runs the home screen icons that did render looked washed out
(News pale pink instead of red).

**Verified (coordinator, independent decode):** the fading is already in the
image file that `iconservicesagent` writes to the icon cache. The decoded News
`.isdata` file matches the screenshot with an average error of 0.367 out of
255, and 95.3% of pixels within ±1. The centre pixel is `[245, 208, 213]` in
both. So SpringBoard, CoreAnimation, IOSurface, SimFramebuffer and Qt show
exactly what they receive.

**Not verified (from a Gemini swarm's decompile, `faded/decompile/`):** the
cause. The claim is that with no Metal device, Apple's icon renderer
(IconRendering, using RenderBox) switches to a software path, and on that path
the coloured "glass" layers are clipped to roughly 11 to 50% opacity without
the refraction pass Metal would add. Check this claim before relying on it.
Measured Step 2b result
(`.cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/report.md`):
once `MTLSimDevice` is present, `iconservicesagent` immediately takes the Metal
path rather than falling back, issuing `messageType = 1` for a `1032`-byte
buffer and aborting (`SIGABRT`/`SIGILL`) when `messageType = 1` returns
unsupported, so testing full-color `.isdata` icons awaits Steps 3a/3b.

## Options considered

| Option | What it means | Verdict |
| --- | --- | --- |
| Stay on software rendering | What exists today. | **Rejected by the user for v1.** |
| Our own host service on Vulkan | A Linux service answers `com.apple.metal.simulator` and replays the driver's operations on Vulkan. Apple's `MTLSimDriver` stays untouched. | **Recommended.** Local references: `/home/sal/repo/steelbrain/metal2vulkan` (Rust AIR-to-SPIR-V + `ash` Vulkan Metal runtime, GPL-2.0+/LGPL-3.0+) and `/home/sal/repo/AFK-surf/xnulinux` (`gpu/xnu-m2v-remote/`, `gpu/xnu-cpu-metal/`). |
| The same service on a CPU Vulkan driver | Same work, run first on lavapipe so it needs no GPU, then on a real GPU. | Recommended as the first target of the option above. |
| Replace Metal inside the runtime | Put a Metal-on-Vulkan framework in place of Apple's. Darling has such a project (believed to be named Indium, with Iridium for shaders; names from memory, check them). | Not recommended: the runtime would no longer be Apple's real one. Its shader translator may still be useful as a reference. |

## Recommended steps

1. **Map the protocol (offline — done 2026-12-03, Step 1 + Step 1b).**
   - Step 1 (driver half, `.cache/evidence/metal/20261203-protocol-map-r1/report.md`):
     mapped `MTLSimDriver` (`822203a2...`), `SimMetalHost` (`d864de79...`), and `Metal`
     compiler RPCs offline.
   - Step 1b (serializer/compiler/host half,
     `.cache/evidence/metal/20261203-serializer-map-r1/report.md`): mounted the
     runtime DMG read-only and mapped `MetalSerializer`, `MTLSimImplementation`,
     `MTLSimDriverHost`, `MTLCompiler`, and `MTLCompilerService` offline.
2. **Answer the handshake & shmem wire (done 2026-12-03, Step 2 + Step 2b).**
   - Built `native/xpc_shmem_wire.c` (`XsimXPCShmemWire.dylib`),
     `native/display/metal_sim_server.c`, `native/display/metal_sim_probe.c`,
     `native/display/metal_host_compat.{h,c}` +
     `native/display/metal_host_trampoline.S` (`XsimMetalHostSim.dylib`),
     `tools/build_metal_sim_step2.py`, `tools/run_metal_boot_trace.py`, and
     `tests/test_metal_sim_step2.py`
     (`.cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/report.md`).
   - Phase 1 cross-process `xpc_shmem` result (`xsim-metal-step2`, UID-0
     `darlingserver`): Build C's `darlingserver` already supports
     `mach_make_memory_entry_64` flags `0x400043` via `/proc/<pid>/map_files`
     when running as root; paired with `XsimXPCShmemWire.dylib` (`0xc000`
     deserializer + `xpc_shmem_map` via `mach_vm_map`), both Run A and Run B
     (`XsimXPCShmemSim.dylib:XsimMetalHostSim.dylib`) exit `0` and transfer
     `4096`-byte `sharedMem` (`"XSIM-SHMEM-2026\0"`) zero-copy to
     `metal-sim-server` (`errno=0`).
   - Phase 2 booted display-tree result (`xsim-clean-metal-step2` /
     `metal-boot-r1`): tail-jump `.S` trampolines + `&_xpc_type_connection`
     fix avoid clobbering `XsimIOSurfaceHostSim` / `XsimHIDHostSim` caller
     return addresses; `backboardd` and `SpringBoard` boot cleanly, and two
     `iconservicesagent` spawns (`pid=1089`, `pid=1323`) connect live to
     `com.apple.metal.simulator.iconservicesagent`, complete all three
     `messageType=0` handshakes, and send `messageType=1` (`1032`-byte quad
     index buffer `sharedMem` mapped `4096B`, `errno=0`) before aborting when
     `metal-sim-server` returns its truthful Step 2 unsupported error.
     Component/trace results are not a Simulator boot or full-color icon claim.
3. **Cover the icon renderer's subset on `metal2vulkan` + Mesa `lavapipe`
   (Done 2026-12-03 — Step 3 / 3a / 3b Passes 1–4 verified).** Offline
   readiness verified Rust `1.100.1`, `metal2vulkan` (`d8735b75f`), Mesa
   `lavapipe` (`1.4.354`), and `121/121` Apple `.metallib` bitcode decodes
   (`.cache/evidence/metal/20261203-m2v-lavapipe-check-r1/report.md`). Split the
   live work into:
   - **Step 3a (core worker & live capture — done 2026-12-03):** Built native
     Linux `native/metal-vulkan-host` (`metal2vulkan-runtime` on Mesa
     `lavapipe`) and bridged Darling's `metal-sim-server` over `AF_UNIX`
     (`native/display/metal_vulkan_ipc.h`) for `messageType = 0, 1, 7, 14` and
     `12/op=37`. In live clean boot `metal-boot-r2`, `iconservicesagent[1052]`
     stayed alive cleanly until shutdown, received `bufferRef = 1` (`1032B`)
     and `commandQueueRef = 2, 3`, exercised `delete_object` (`1008, 1000`),
     and issued `374` `messageType = 8` calls (`op = 1` texture `x 366` across
     10 2D shapes `R8Unorm`/`BGRA8Unorm`/`RGB10A2Unorm`, `op = 3` sampler `x 8`)
     before reaching unsupported Step 3a boundaries
     (`.cache/evidence/metal/20261203-step3a-vulkan-buffers-and-trace-r1/report.md`).
   - **Step 3b Pass 1 (done — `.cache/evidence/metal/20261203-step3b-pass1-textures-samplers-r1/report.md`):**
     Implemented `messageType = 8` (`op = 1` texture, `op = 3` sampler,
     `op = 4` depth-stencil returning `4B` `replyData`), `messageType = 9`
     (`op = 2` `replaceRegion:`), `messageType = 10` (`getBytes:`),
     `messageType = 15` (`op = 15` `newFunctionWithRequest:` via
     `metal2vulkan::Library::parse`), `messageType = 12` `op = 1..4` serializer
     dispatch, and `op = 1001..1003, 1005` deletes with per-process
     `IndexPool` reclaim (`92ba95d5`, `578a6277`, `2688dd29`), unblocking `13`
     live textures, sampler `ref = 31`, `512B` pixel upload, `16` deletes, and
     `17/17` live `MTLB` shader parses on Mesa `lavapipe`.
   - **Step 3b Pass 2 (done — `.cache/evidence/metal/20261203-step3b-pass2-render-pipelines-r1/report.md`):**
     Guarded `event == NULL` (`type=0x0`) and per-peer `process_ref` lifetimes in
     `metal-sim-server`, added `MACH_MSG_TYPE_PORT_SEND` (`> 16 KiB`)
     `OS_xpc_data` deserialization in `XsimXPCShmemWire.dylib`, added
     `--profile .../lavapipe.json` to `translate_function_ir_blobs`, and
     implemented `messageType = 12, op = 14` (`CompactPropertyList` decode +
     `newRenderPipelineStateWithDescriptor:` + `op = 1007` delete,
     `5e284e1d`, `4125def8`, `c769389e`), compiling all `24/24` live render
     pipelines cleanly on Mesa `lavapipe` (`12` labels) and advancing live
     `iconservicesagent[1254]` to `3` `messageType = 6` command buffer
     submissions (`60` `64 KiB` segments) plus `2` `op = 7` texture-view calls.
   - **Step 3b Pass 3 (done — `.cache/evidence/metal/20261203-step3b-pass4-zero-diag-r1`):**
     Implemented `messageType = 12, op = 7` (`newTextureViewWithPixelFormat:`),
     `op = 33/34` texture alignment queries, command-buffer segment trimming
     (`header.h0`) & Vulkan `Render`/`Blit` command execution on
     `metal-vulkan-host` (`lavapipe`), buffer `sync_in`/`sync_out`, and
     unsolicited `messageType = 100/101` completion replies (`52d4a457`,
     `209b9aad`, `acef6bf5`, `5ee76ad9`, `c62a81c8`, `92d4a95f`), producing `47`
     non-zero compressed `ISTC` `layerData` textures via `getBytes:` and
     isolating empty flattened `.isdata` bitmaps to missing `IOSurface.Remote`
     + `messageType = 13` support.
   - **Step 3b Pass 4 (done — `.cache/evidence/metal/20261203-step3b-pass4-iosurface-r1/report.md`):**
     Activated `XsimIOSurfaceHostSim` + `XsimXPCShmemSim` inside
     `metal_host_compat.c` for `iconservicesagent`, added RenderBox packed
     formats (`'RGhA'`, `'R10k'`, etc.) and truthful `IOSurfaceGetBytesPerElement`
     in `XsimIOSurface.dylib` / `iosurface-remote-server` (`snapshot 0bf5f7ed`),
     and added `messageType = 13` (`newTextureWithDescriptor:iosurface:plane:`),
     `Shared` storage forcing, GPU-written texture tracking, and pre/post-submit
     IOSurface sync/writeback (`2a974028`, `c28376b5`, `3654b1cf`). Live
     `metal-boot-r8` passed with `0` errors across `942` messages, `27/27`
     command buffers (`status = 4`), `11/11` non-zero `RGhA` IOSurface
     writebacks, `0` `IOSurface.Remote` lookup errors, `0` SpringBoard
     `"layer data size zero"` warnings, and **verified full-color `192x192`
     Liquid Glass `.isdata` icons** (`Messages` `3D0A9CB9` + `Safari`
     `537BE18E` with `[255, 40, 61]` red needle and crisp `[255, 255, 255]`
     glass bubble).
4. **Step 4 — Widen to QuartzCore & SpringBoard (done 2026-12-04 on NVIDIA and
   Mesa `lavapipe`).**
   - Diagnosed and fixed two blockers discovered during initial Step 4 attempts:
     (1) `Thread::kernelAsync()` / `dtape_thread_exiting` /
     `dtape_thread_entering` non-atomic `xnu_thread.state` RMW race and
     `dtape_mutex_try_lock` unbalanced unlock in `darlingserver`
     (`native/patches/darlingserver-thread-state-atomics.patch`, frozen `b-fix`
     `cf9cf1e5`, eliminating 9–10 s server freezes with `freeze_samples: 0`);
     (2) `SpringBoardHome` / `IconFoundation` (`-[IFConcreteImage ICRIconLayer]`)
     requires `[RBDevice sharedDefaultDevice]` **inside `SpringBoard`**, so
     excluding `SpringBoard` from `XSIM_METAL_HOST_TARGET_PROG` left Home
     Screen icons as grey placeholders (`0` color pixels in `nv-fix-r1` despite
     60 full-color `.isdata` files on disk, compounded by slow `opt-level=0`
     `debug` `metal-vulkan-host` taking `410.78 s` pre-caching).
   - Updated `tools/run_metal_boot_trace.py` to include `SpringBoard`
     (`backboardd,iconservicesagent,SpringBoard`), patch
     `ui-configuration/jobs/com.apple.SpringBoard.plist`, and run `--release`
     `metal-vulkan-host` (`d9fd307a`).
   - Verified both **NVIDIA** (`20261204-step4-nvidia-fix-r2`: `8,292` messages,
     `408/408` submits `status = 4, error = 0`, `201/204` non-zero IOSurface
     writebacks, `0` software `IconRendering` fallbacks, `107,868` color px in
     `frames/000015-39-last.png`) and **Mesa `lavapipe`**
     (`20261204-step4-lavapipe-fix-r1`: `8,040` messages, `401/401` submits
     `status = 4, error = 0`, `204/207` non-zero IOSurface writebacks, `0`
     software `IconRendering` fallbacks, `107,876` color px in
     `frames/000014-47-last.png`) display all 10 visible full-color Liquid Glass
     Home Screen icons.
5. **Step 5 — Interactive Settings on NVIDIA + `lavapipe`, `op = 8`, and default integration (done 2026-12-04).**
   - **Step 5a (verified on NVIDIA, `.cache/evidence/metal/20261204-step5a-settings-nvidia-r3/report.md`):**
     Implemented Metal compute pipeline creation/deletion (`op = 11 / 1006`,
     `XSIM_MVH_OP_NEW_COMPUTE_PIPELINE`) and compute command encoding
     (`encoderType = 1`, commands `134, 135, 200..215`) across `metal-sim-server`
     and `metal-vulkan-host` (fixing the `r1` `backboardd` `compute_average_luma`
     `SIGABRT` blocker). Live NVIDIA Vulkan (`--target-prog
     backboardd,iconservicesagent,SpringBoard,Preferences --tap-settings`)
     completed `419/419` Vulkan submits (`status = 4, error = 0`, including `30`
     compute dispatches for `com.apple.coreanimation.compute_average_luma` and
     `compute_sum_luma`) and proved Qt + Indigo pointer navigation from Home Screen
     -> `Settings` (`Preferences[2292]`) -> `General` (`44` frames, OCR + visual
     frame checks passed).
   - **Step 5b (verified on Mesa `lavapipe` after `darlingserver` stack-leak fix,
     `.cache/evidence/metal/20261204-step5b-dserver-stack-pileup/fix-r2/harness/report.md`):**
     Initial `lavapipe` run `r1` (`.cache/evidence/metal/20261204-step5b-settings-lavapipe-r1/report.md`)
     hit host OOM kill after `darlingserver`'s `kernelAsyncRunnerThreadWorker`
     leaked `1.95M` × `64 KiB` stacks (`17.8 GiB` RSS + `26.2 GiB` swap). Claude
     Fable 5.2 fixed the self-reference leak (`00ff3bf8`,
     `native/patches/darlingserver-kernel-runner-self-reference.patch`; canonical
     bundle `/mnt/DATA/xsim-linux-cache/metal-dserver-runner-leak-fix-r2/b-fix`,
     `darlingserver` `65b71ea5`, `snapshot.json` `55125897`), keeping `VmData`
     flat at `31,544 -> 78,404 KiB` (`0.03 -> 0.075 GiB`, `VmSwap: 0`) across
     `394 s`. Mesa `lavapipe` `fix-r2` passed interactive `Settings -> General`
     in `402.91 s` (`12` peers across `SpringBoard`, `backboardd`,
     `iconservicesagent`, `Preferences`, `7,582` messages, `392/392` submits
     `status = 4, error = 0`, `32` compute dispatches, `0` host errors, `55`
     frames, `interactive-settings.json` `passed: true`).
   - **`op = 8` (`newTextureViewWithPixelFormat:textureType:levels:slices:`)
     verified on NVIDIA (`.cache/evidence/metal/20261204-step5c-op8-nvidia-r1/report.md`):**
     Added `XSIM_MVH_OP_NEW_TEXTURE_VIEW_EX = 19` (`xsim_mvh_texture_view_ex_req_t`,
     52B serializer request -> 8B reply) across `native/display/metal_vulkan_ipc.h`,
     `native/display/metal_sim_server.c`, and `native/metal-vulkan-host/src/{protocol.rs,backend.rs,main.rs}`
     (`26/26` `cargo test` passed; release `metal-vulkan-host` `78a84937`,
     `metal-sim-server` `ed9f3311`). Live NVIDIA interactive boot on `00ff3bf8`'s
     `b-fix` passed in `454.65 s` (`12` peers, `8,138` messages, `14/14` `op = 8`
     succeeded, `0` `unsupported_error_set=1`, `413/413` submits `status = 4, error = 0`,
     `24` compute dispatches, `0` errors, `48` frames, `interactive-settings.json`
     `passed: true`).
   - **Step 5c (default display clean-boot Metal integration + frozen snapshot):**
     Created `tools/metal_host_config.py`, updated
     `tools/{build_metal_sim_step2.py,prepare_simulator_bootstrap.py,prepare_clean_boot.py,run_display_host_services.py,run_clean_boot.py,run_metal_boot_trace.py}`
     and unit tests (`74` targeted Python tests passing), and froze read-only
     `/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1` (`snapshot.json` SHA
     `f4a45fb65164e01fafcfc5f81a8f808e4d48761b40466d67d1767baca34d0e20`, `12`
     verified files). Note: `tools/run_simulator_bootstrap.py` is the legacy
     `xsim-bootstrap` runner, whereas `xsim-display` boots through
     `prepare_clean_boot.py` + `run_display_host_services.py` + `run_clean_boot.py`
     (live default `run_clean_boot.py` runs use `--diagnostic` or a refreshed
     bundle `controller/` snapshot).

6. **Step 6 — Full iOS Simulator Polish, `<= 60 s` Warm Boot, Bundled Apps, Networking & Attribution (`6a–6g` Done):**
   - **6a–6d (Done — 2026-12-06):** Settings/General vivid Liquid Glass icons,
     Home Screen widgets (`chronod` + `pkd` + `WidgetRenderer_Default`),
     Home Screen wallpaper (`LaunchAngels/com.apple.PosterBoard.plist`), and
     sub-60 s warm boot (`56.299 s` verified on `M10-warm3`; `68.733 s`
     interactive Settings → General → Back video in
     [step6-visuals-and-sub60s-summary.md](step6-visuals-and-sub60s-summary.md)
     and [native-display-progress.md](native-display-progress.md)).
   - **6e Bundled iOS 26.5 apps (Done — Waves 6.20–6.26):**
     Cleared JSC VM traps, `RLIMIT_NOFILE=16384`, `1 GiB` IOSurface pool,
     `EVFILT_VNODE`/`EVFILT_FS`, `IOSurfaceClientSetPurgeable`, writable
     missing-leaf tokens, full `_sandbox_check_common` filters, `0x10000`
     PID-only + `com.apple.tcc.kTCCService*` tokens, `proc_info_extended_id`
     (`356`), `SampleContent` upgrade migration (`LastSystemVersion=20A1`),
     and guarded-FD syscalls (`441–444, 484–487`) + `pthread_fchdir`. All
     **17/17** bundled apps open, render UI (`Photos` 6 sample photos,
     `Contacts` 6 contacts, `Files` `"Recents / No Recents"`, `Safari` Start
     Page, `Fitness`, `Shortcuts`, etc.), and return Home cleanly on NVIDIA
     Vulkan (`10/10` Batch 1, `7/7` Batch 2-r3, `0` `Metal/Vulkan warnings`,
     `0` `launchd` crashes).
   - **6f Simulator networking, Maps 3D globe & live Safari (Done — Waves 6.27a–6.27e):**
     Cleared Layer 0 accounts/DNS config (`_trustd`, `_securityd`, `_distnote`,
     `resolv.conf`), Layer 1 kernel networking (`PF_ROUTE`, Apple interface
     ioctls, `connectx`/`disconnectx`, `NECP`, `accept(NULL, NULL)` fix,
     `nw_path` satisfied `status=1`), and Layer 2 daemons + kqueue fixes
     (`xsim_mdns_bridge` + live overlayfs `/var/run/mDNSResponder`,
     `xsim_configd_host` + `configd_sim`, `trustd`, `distnoted`, `geod`, and
     `EVFILT_SOCK`/`EVFILT_WRITE`/`EVFILT_READ`). Verified `5/5` checks
     including live `NSURLSession` HTTPS (`l2-probe-r6b` `12.746 s`), `geod`
     downloading `86` live `DvMt` map tiles (`0` failed), and `3/3` warm
     `Maps`/`News`/`Safari` launches. Wave 6.27c (`commit 5cffb338`) added XNU
     cooperative workqueue dispatch, `512 MiB` `main_image_join` cap, WebKit
     sandbox extensions, SFB Present Callback (`msgh_id=12`), and IOSurface
     texture min-clamp, verifying full unobstructed Lebanon vector rendering +
     pan in Apple `Maps` and `GeneralMapsWidget` (`safari-maps-coop-r3`, `2/2`
     opened/home, `0` crashes). Waves 6.27d–6.27e (`commit 43d70ece`, frozen
     `wave6_27e-filero/b-fix` `cf51c4b9`) added read-only file-backed
     `MAP_PRIVATE` VM sharing (`native/private_vm_share.h`), fixed the
     `DarlingServer::Thread::Thread` dangling reference (`src/thread.cpp:239`),
     returned `KERN_NOT_SUPPORTED` from `mach_memory_entry_ownership`
     (`duct-tape/src/memory.c:794`), unshifted `Meta_L` on Xvfb for `Cmd + -`
     zoom, and seeded `AFPreferences` dictation plists + typed-URL quiescence,
     verifying the **live textured 3D Earth globe** in Apple `Maps` (`run5`,
     `zoom_steps=18`, `color_pixels=788236`, `0` fatals/crashes) and **live
     HTTPS rendering** of `https://stackflip.dev` in `MobileSafari` (`run11`,
     `scroll_delta=12.5`, `mean_luma=246.75`, `0` fatals/crashes;
     `.cache/evidence/metal/20261207-maps-globe-safari-stackflip/run{5,11}/audit-report.md`).
   - **6g Measure-only frame-time attribution trace (Done — `commit 385bee1d`):**
     Opt-in `XSIM_FRAME_TRACE=1` (`--frame-trace`, default `OFF`) using
     `mach_absolute_time()` (`metal_step2-snapshot-step6g-r2` `628ca1e8`).
     Verified clean NVIDIA Vulkan capture (`run3`, `maps,settings,calendar`,
     `3/3` opened/home, `0` crashes, `0` warnings, `0` wrap outliers) over
     `295` interactive frames / `543` submits (`279.19 ms` median `dt`,
     `273.20 ms` active `dt` / `3.66 fps`, `210.75 ms/frame` host critical
     work): `sfb_listener` export is `167.88 ms/frame` (`61.4%` active `dt`:
     `100.38 ms` synchronous `--trace-origin 1` SHA-256 + `63.06 ms` `11.7 MiB`
     Unix socket write), `metal-sim-server` + `metal-vulkan-host` is
     `38.92 ms/frame` (`14.2%`: `18.29 ms` GPU->CPU IOSurface readback across
     `3.86 GiB`, `12.05 ms` `wait_until_completed`, `2.07 ms` buffer hashing,
     `2.91 ms` XPC status reply), `capture` relay is `4.02 ms/frame` (`1.5%`,
     plus `229.98 ms/frame` async PNG thread), and `62.45 ms/frame` (`22.9%`)
     is guest CPU/XPC/VSync wait
     (`.cache/evidence/metal/20261206-step6g-frame-attribution/run3/frame-attribution.md`).

7. **Stage 4 / Clean-Product Roadmap (`StackFlip` — Next / Not Started; Council Decisions 2026-12-06, synced in `.cache/visuals/xsim-plan.html`):**
   - **Perf & Boot (`3–0` Fable 5.2 / Neon 4 / Astra 6.2 High):** Defer the
     zero-copy/async display pipeline rewrite (`30 fps` bare minimum,
     `60 fps` expected minimum, `120 fps` stretch on ProMotion-capable
     displays; removing the serial Metal queue, whole-buffer dirty hashing,
     synchronous `cb.wait_until_completed()`, and CPU pixel readback to Qt)
     and the `10–20 s` boot target to the **Stage 4 clean-product (`StackFlip`)
     build**. Keep a `<= 60 s` warm-boot regression budget (`56.299 s`
     baseline) in labs.
   - **Coverage & Compatibility Guarantee (`2–0` Fable 5.2 / Neon 4 High):**
     Defer the **3-Tier compatibility contract** (Tier 1 release-blocking 100%,
     Tier 2 targeted v1.x, Tier 3 explicit hardware/macOS-host-only refusals per
     Hard Rule 5) and **5-Part release guarantee** (unified refusal ledger with
     zero silent refusals, static iOS 26.5 binary symbol scan, XNU contract
     tests, `30–50` third-party open-source apps + XCTests on NVIDIA Vulkan +
     `lavapipe`, and published compatibility table) to Stage 4 clean product.

## Step 1 / 1b / 2 / 2b / 3 readiness findings

- **Wire & serializer surface (`MTLSimDriver` + `MetalSerializer` + `MTLSimImplementation`):**
  - 19 distinct numeric `messageType` values across 20 directional roles
    (17 driver-to-host, 3 host-to-driver with `16` bidirectional) from 66
    driver-to-host call sites, over 4 physical XPC send sites (2 sync, 2 async)
    and 3 connection roles (`0` main, `1` resource, `2` compiler).
  - `MetalSerializer` (`4c2bb84c...`) frames requests with `{ u32 op, u32 totalSize }`
    across `op = 1..48` (`_MTLDeserializer`) and delete ops `1000..1013`
    (`messageType = 14`), plus `CompactPropertyList` (`op = 11, 14` pipelines).
  - Command-buffer stream segments (`8B` header with `encoderType = 0..3`: Render,
    Compute, Blit, Event; ResourceState unsupported) frame `cmdID` opcodes
    (`Render 0..29, 101..152`, `Compute 134, 135, 200..215`, `Blit 300..318`,
    `Event 400..402`, including pass descriptor `cmd 26` = `584B` and known Apple
    quirks at `cmd 106` and `cmd 305, 310..315`).
- **Compiler & `"functionIR"` framing (`MTLCompiler` + `MTLCompilerService`):**
  - `simulatorDummyPlugin` is compiled directly inside `MTLCompiler` via
    `strncmp(path, "simulatorDummyPlugin", 0x15)` in `MTLCompilerPluginInterface::init`.
  - `_MTLSimCompilerBuildRequestWithOptions` downgrades AIR (`_MTLDowngradeAIRModule(mod, 2, 2, 0)`)
    and serializes a **complete single-function `MTLB` container** under
    `CompilerOutputType = 0`. `MTLSimDriver` sends that `MTLB` payload verbatim
    as XPC key `"functionIR"` (`messageType = 15`) with **no custom prefix header**.
- **Step 2 live handshake & XPC boundary (`XsimMetalHostSim.dylib`):**
  - Standalone iOS 26.5 `libxpc.dylib` fails `bootstrap_look_up` (`0x10000003`
    when `XPC_SIMULATOR_LAUNCHD_NAME` is unset, or `rc = 5` `EIO` from modern XPC
    routine `0xcf` hitting Darling `host-launchd`), and Darling's host
    `libxpc.dylib` stubs `xpc_connection_enable_sim2host_4sim` and accepts only
    mode-0 `@XPC` v5.
  - Interposing `MTLSimDriver` lookups/connects with `XsimMetalHostSim.dylib`
    (MIG `404` + mode-0 reset matching `XsimIOSurfaceHostSim.dylib`, paired with
    `XsimXPCStringWire.dylib` on `metal-sim-server`) completes all 3 `messageType = 0`
    handshakes and returns `MTLSimDevice` without touching Apple binaries.
  - Returning `"version" = 3` skips `_deserializerVersion >= 4`'s immediate
    `op = 37` (`msgType = 12`) compute/threadgroup limits query (`32B` reply
    `{ u64 w, h, d, maxTGMem }`). Under UID-0 `darlingserver` +
    `XsimXPCShmemWire.dylib` (`0xc000`), `xpc_shmem_create` (`0x400043`) and
    `xpc_shmem_map` transfer `4096B` buffers zero-copy (`errno=0`). In a booted
    clean display tree, tail-jump trampolines (`metal_host_trampoline.S`) and
    `&_xpc_type_connection` keep `XsimIOSurfaceHostSim`/`XsimHIDHostSim` intact
    while `iconservicesagent` completes handshakes (`0`) and reaches
    `messageType = 1` (`1032B` quad index buffer) before aborting on Step 2's
    unsupported error.
- **Step 3 `metal2vulkan` & Mesa `lavapipe` readiness (`20261203-m2v-lavapipe-check-r1`):**
  - Updated host Rust toolchain to `1.100.1`; built `/home/sal/repo/steelbrain/metal2vulkan`
    (`d8735b75f`, target cache `/mnt/DATA/xsim-linux-cache/m2v-target`) cleanly
    (`GPL-2.0-or-later OR LGPL-3.0-or-later`, clean repo status).
  - Mesa `lavapipe` (`libvulkan_lvp.so`, ICD `1.4.354`, loader `1.3.280`) exposes
    Vulkan 1.3 and all 4 required extensions (`VK_KHR_swapchain`, `VK_EXT_robustness2`,
    `VK_EXT_calibrated_timestamps`, `VK_EXT_line_rasterization` `bresenhamLines`),
    passing `metal2vulkan_runtime` floor/device/headless-swapchain checks with
    `0` runtime driver failures (`601` runtime tests passed on `m2v_cpu_icd`; all
    `253` runtime and `2` air test failures are due solely to host `llvm-as` `19.1.1`
    on LLVM `21+` `.ll` test fixtures).
  - Offline translation of mounted Apple `.metallib` files decoded `121/121`
    functions (100%): `SimStreamProcessorObjects` (`8/8` kernels compiled),
    `RenderBox` (`24/24` vertex + `31/36` fragment compiled; `5` `custom_fn`
    fragments require linked-function pipeline inputs; `22` `Visible` helpers),
    `IconRendering` (`14` `Visible`), and `CoreUI` (`17` `Extern`).

## Open questions

- How many message types and shaders does the icon renderer use? This sets the
  size of step 3.
  - *Answered through Step 3b Pass 4 (`20261203-step3b-pass4-iosurface-r1`).*
    Across all 4 passes, `iconservicesagent` uses `messageType` `0, 1, 6, 7, 8,
    9, 10, 12, 13, 14, 15` (plus unsolicited host->driver `100/101`). Pass 4
    exercised `942` messages, `159` `MTLB` functions, `20` `messageType = 13`
    IOSurface-backed `'RGhA'` textures, `27/27` executed command buffers
    (`status = 4, error = 0`), `11/11` non-zero GPU->IOSurface writebacks, and
    produced verified full-color `192x192` Liquid Glass `.isdata` icons on Mesa
    `lavapipe` (`Messages` `3D0A9CB9` + `Safari` `537BE18E`, non-empty `BOMStore`
    `layerData`). QuartzCore's compositor message/shader subset awaits Step 4.
- Are shaders sent as Metal bitcode, as source, or by reference to a cache?
  - *Answered with citation (`20261203-protocol-map-r1` + `20261203-serializer-map-r1`).*
    Sent inline in `messageType = 15` under XPC key `"functionIR"` as a complete
    single-function `MTLB` executable container produced by `MTLCompiler`'s
    compiled-in `simulatorDummyPlugin` (`_MTLSimCompilerBuildRequestWithOptions`)
    and `MTLCompilerService`, with **no custom prefix header**, never as source or
    cache path references.
- Does the host service need to be an XPC service in the parent bootstrap
  domain, like the existing IOSurface and SimFramebuffer host services?
  - *Answered with citation.* Yes: a sim2host Mach XPC service registered under
    `com.apple.metal.simulator.<getprogname()>` with fallback to
    `com.apple.metal.simulator`, bridged in iOS 26.5 clients via
    `XsimMetalHostSim.dylib` (MIG `404` lookup + mode-0 `@XPC` v5 reset) and
    `XsimXPCStringWire.dylib` on the host side. Because `XsimCASoftwareSim.dylib`
    only suppresses Metal on `backboardd`'s `QuartzCore` path, `iconservicesagent`
    can receive a Metal device in Steps 2–3b before Step 4.
- Which owner takes it? It sits closest to the display workstream.
  - *Answered with citation.* Display owner (`xsim-display`). Under UID-0
    Build C `darlingserver` + `XsimXPCShmemWire.dylib`,
    `mach_make_memory_entry_64` `0x400043` for `xpc_shmem_create` is already
    verified; any remaining Darling XPC/shmem kernel gaps (such as non-root
    shmem) go to `xsim-native`.

## Rules that apply

- Never modify, patch or copy-edit an Apple file (CLAUDE.md rule 1). Apple's
  `SimMetalHost.xpc` may be read and decompiled, not run or altered.
- Do not fake kernel or service answers (rule 5). A device that claims
  features the backend cannot execute is a fake answer; report a truthful
  feature profile.
- Decompile before the live run that traces it (rule 9).
- Evidence for every claim under `.cache/evidence/<topic>/` (rule 3).
