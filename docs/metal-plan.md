# Metal on Linux: decision and starting plan

Written 2026-11-20 so that a later thread can start this work without the
conversation it came from. Nothing in this note has been built or run yet.

## Status

Blocker: in a live booted clean display tree, `iconservicesagent` (`MTLSimDevice newBufferWithLength:options:`, `messageType = 1`) aborts with `SIGABRT`/`SIGILL` when our Step 2 trace server truthfully returns `"Unsupported in Step 2 trace server"` and `newBufferWithLength:options:` returns `nil`, preventing progression to `MTLB` shader compilation (`messageType = 15`) and command buffer submission (`messageType = 6`).
Evidence: .cache/evidence/metal/20261203-step2b-shmem-and-iconservices-r1/report.md
Next: implement the Step 3 `metal2vulkan` + Mesa `lavapipe` host service (starting with `messageType = 0, 1, 7, 15, 12, 9/10/13, 14, 6` and completion replies `16`) and trace/render `iconservicesagent`'s full RenderBox workload at full color.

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

- QuartzCore is made to decline Metal. The adapter `XsimCASoftwareSim.dylib`
  (enabled by `XSIM_CA_SOFTWARE_RENDERER=1`) returns "no Metal context" at
  QuartzCore's `CAMetalContextCreate`, so the screen is composited by
  QuartzCore's own software renderer. Record: `docs/ui-bringup-plan.md:167`.
- The screen path is: CoreAnimation commit, QuartzCore software renderer,
  IOSurface, SimFramebuffer, Qt. All four acceptance checks passed on this path.
- No process in the runtime gets a Metal device. Lookups of
  `com.apple.metal.simulator*` fail (24 to 30 failed lookups per lifetime in the
  2026-11-20 comparison runs,
  `.cache/evidence/robustness/20261120-token-service-race/compare-claude/report.md`).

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
Step 2 below tests it directly.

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
3. **Cover the icon renderer's subset (toolchain/lavapipe verified 2026-12-03).**
   Implement only the operations RenderBox uses (`~1,500-3,000 LOC` Rust +
   `~300-600 LOC` XPC/IOSurface/shmem adapter), with its shaders translated to
   SPIR-V via `metal2vulkan` on Mesa `lavapipe`
   (`.cache/evidence/metal/20261203-m2v-lavapipe-check-r1/report.md`).
   Gate: the cached `.isdata` icon files come out at full colour.
4. **Widen to QuartzCore.** Remove the software selector (`XsimCASoftwareSim.dylib`)
   so the whole screen is composited through the service.

## Step 1 / 1b / 2 / 3 findings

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
  size of step 3 and is unknown until step 1.
  - *Partially answered offline + Step 2b initial live trace (`20261203-step2b-shmem-and-iconservices-r1`).*
    Statically mapped all `19` `messageType`s / `66` D->H sites plus all
    `MetalSerializer` `op = 1..48` and Render/Compute/Blit/Event encoder opcodes,
    confirmed RenderBox ships `82` functions (`24` vertex, `36` fragment,
    `22` `Visible` helpers) alongside `IconRendering`'s `14` `Visible` helpers
    (`.cache/evidence/robustness/20261120-token-service-race/faded/report.md`
    also noted 4 `RBShader` names). Live booted trace showed `iconservicesagent`
    connects on all 3 connections (`messageType = 0`) and immediately allocates a
    `1032`-byte `uint16_t` quad index buffer (`messageType = 1`, `bufferIndex = 0`,
    `sharedMem`), aborting (`SIGABRT`/`SIGILL`) if `newBufferWithLength:options:`
    returns `nil`. Full dynamic shader/draw message capture requires implementing
    buffer allocation (`messageType = 1`) in Step 3 (`metal2vulkan` + `lavapipe`).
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
    can receive a Metal device in Steps 2–3 before Step 4.
- Which owner takes it? It sits closest to the display workstream.
  - *Answered with citation.* Display owner (`xsim-display`), with any
    Darling XPC/shmem kernel gaps (such as `mach_make_memory_entry_64` `0x400043`
    for `xpc_shmem_create`) handed to `xsim-native`.

## Rules that apply

- Never modify, patch or copy-edit an Apple file (CLAUDE.md rule 1). Apple's
  `SimMetalHost.xpc` may be read and decompiled, not run or altered.
- Do not fake kernel or service answers (rule 5). A device that claims
  features the backend cannot execute is a fake answer; report a truthful
  feature profile.
- Decompile before the live run that traces it (rule 9).
- Evidence for every claim under `.cache/evidence/<topic>/` (rule 3).
