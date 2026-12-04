# Metal on Linux: decision and starting plan

Written 2026-11-20 so that a later thread can start this work without the
conversation it came from. On 2026-12-03, Steps 1, 1b, 2, 2b, 3, 3a, and
Step 3b Passes 1–4 completed (`iconservicesagent` full-color `.isdata` icons on
Mesa `lavapipe`). On 2026-12-04, Step 4 completed on **both** NVIDIA and Mesa
`lavapipe` after fixing a `darlingserver` thread-state atomic race (`b-fix`),
building release `metal-vulkan-host`, and extending Metal targeting to
`SpringBoard`: `backboardd`, `SpringBoard`, and `iconservicesagent` all render
via Vulkan and display crisp full-color Liquid Glass Home Screen icons.
**Step 5a is also verified on NVIDIA Vulkan** (`20261204-step5a-settings-nvidia-r3`):
adding compute pipeline (`op = 11 / 1006`) and compute encoder (`encoderType = 1`)
support unblocked `backboardd` (`compute_average_luma` / `compute_sum_luma`,
`30` dispatches), and interactive Qt + Indigo pointer input tapped **Settings**
to spawn untouched `Preferences[2292]` and navigated to **General**
(`419/419` submits `status = 4, error = 0`).

## Status

Blocker: Home Screen widgets in original `WidgetRenderer_Default` still fail `com.apple.metal.simulator*` lookup (`Waiting...`), `Preferences` row icons still show grey placeholders while `op = 8` returns unsupported in `metal-sim-server`, and default `xsim-display` interactive boots still run QuartzCore software rendering until `b-fix` and `metal-vulkan-host` are wired into `run_simulator_bootstrap.py`.
Evidence: .cache/evidence/metal/20261204-step5a-settings-nvidia-r3/report.md
Next: Verify Step 5b Mesa `lavapipe` interactive `Settings -> General` parity (plus `Check 4` acceptance recording), wire `b-fix` + release `metal-vulkan-host` into default `run_simulator_bootstrap.py`, and investigate `WidgetRenderer_Default`, `op = 8`, and `darlingserver` throttled mutex warnings.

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

- QuartzCore on `backboardd` is still made to decline Metal today. The adapter
  `XsimCASoftwareSim.dylib` (enabled by `XSIM_CA_SOFTWARE_RENDERER=1`) returns
  "no Metal context" at QuartzCore's `CAMetalContextCreate`, so the screen is
  composited by QuartzCore's own software renderer. Record:
  `docs/ui-bringup-plan.md:167`.
- The screen path is: CoreAnimation commit, QuartzCore software renderer,
  IOSurface, SimFramebuffer, Qt. All four acceptance checks passed on this path.
- In the default boot composition, no process in the runtime gets a Metal
  device: lookups of `com.apple.metal.simulator*` fail (24 to 30 failed lookups
  per lifetime in the 2026-11-20 comparison runs,
  `.cache/evidence/robustness/20261120-token-service-race/compare-claude/report.md`).
- **Verified Step 4 Metal GUI compositing & full-color Home Screen icons (2026-12-04):**
  With `darlingserver` `b-fix` (`cf9cf1e5`), release `metal-vulkan-host`
  (`d9fd307a`), `XSIM_CA_SOFTWARE_RENDERER=0` on `backboardd`, and
  `XSIM_METAL_HOST_TARGET_PROG=backboardd,iconservicesagent,SpringBoard`, all
  three processes connect concurrently to `com.apple.metal.simulator` (`9`
  peers) and render on **both** NVIDIA (`nvidia_icd.json`: `408/408` submits
  `status = 4, error = 0`, `201/204` non-zero IOSurface writebacks,
  `.cache/evidence/metal/20261204-step4-nvidia-fix-r2/report.md`) and CPU Mesa
  `lavapipe` (`lvp_icd.json`: `401/401` submits `status = 4, error = 0`,
  `204/207` non-zero IOSurface writebacks,
  `.cache/evidence/metal/20261204-step4-lavapipe-fix-r1/report.md`). Both runs
  display all 10 visible full-color Liquid Glass Home Screen icons (`107,868` /
  `107,876` saturated pixels vs `0` in `nv-fix-r1` when `SpringBoard` was
  excluded and fell back to `-[IFConcreteImage ICRIconLayer] == nil`). Interactive
  Settings app navigation (`Check 4`) and `WidgetRenderer_Default` widgets on
  Metal remain pending Step 5+ integration.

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
5. **Step 5 — Interactive Settings on NVIDIA (5a done) & `lavapipe` / default wiring / widgets (next).**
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
     frame checks passed; `Preferences` row icons remain grey placeholders).
   - **Step 5b+ (remaining):** Run Mesa `lavapipe` parity for interactive
     `Settings -> General`, promote `b-fix` + release `metal-vulkan-host` into
     the default `xsim-display` launch flow (`tools/run_simulator_bootstrap.py`),
     and investigate `WidgetRenderer_Default` Metal + remaining `op = 8`
     (`unsupported_error_set=1` in `17` messages) + `darlingserver` `~16.5M`
     throttled mutex warnings from `Thread::kernelAsync()`.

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
