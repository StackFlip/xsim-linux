# Metal on Linux: decision and starting plan

Written 2026-11-20 so that a later thread can start this work without the
conversation it came from. Nothing in this note has been built or run yet.

## Status

Blocker: no Linux service answers `com.apple.metal.simulator`, so every original Apple process that asks for a Metal device gets none and falls back to software rendering.
Evidence: .cache/evidence/metal/20261203-protocol-map-r1/report.md
Next: build a minimal `com.apple.metal.simulator` Mach XPC handshake service on `xsim-display` (step 2) so `MTLCreateSystemDefaultDevice` returns a device and measures the dynamic command subset.

## The decision

On 2026-11-20 the user decided that **Metal is in scope for v1**. Software
rendering is not acceptable as the final answer. A proposal to "keep software
rendering for v1 and treat Metal as a later, separate workstream" was rejected
outright. Do not propose deferring Metal past v1.

The approach below is the coordinator's recommendation. The user has not yet
confirmed it. Confirm it with the user before building anything.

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

1. **Map the protocol (offline — driver half done 2026-12-03).** Mapped
   `MTLSimDriver` (`822203a2...`), `SimMetalHost` (`d864de79...`, Swift launcher
   that `dlopen`s `MTLSimImplementation`), and `Metal` compiler RPCs offline in
   `.cache/evidence/metal/20261203-protocol-map-r1/report.md`. Host-side
   `MTLSimImplementation` and `MetalSerializer.framework` remain on the
   unmounted DMG (`/media/sal/MacVM`) and are marked *not determinable from
   driver half*.
2. **Answer the handshake.** Build a minimal service on the display owner's
   container (`~300-500 LOC`) that makes `MTLCreateSystemDefaultDevice` return a
   device. Measure which messages the icon renderer sends next (and disassemble
   `MTLSimImplementation` / `MetalSerializer` once the runtime DMG is mounted).
   This is also the test of the unverified fading cause noted in
   `.cache/evidence/robustness/20261120-token-service-race/faded/report.md`.
3. **Cover the icon renderer's subset.** Implement only the operations RenderBox
   uses (`~1,500-3,000 LOC` Rust + `~300-600 LOC` XPC/IOSurface/shmem adapter),
   with its shaders translated to SPIR-V via `metal2vulkan` on Mesa `lavapipe`.
   Gate: the cached icon files come out at full colour.
4. **Widen to QuartzCore.** Remove the software selector so the whole screen is
   composited through the service.

## Step 1 findings & Step 2–3 sizing

- **Wire surface:** 19 distinct numeric `messageType` values across 20
  directional roles (17 driver-to-host, 3 host-to-driver with `16` bidirectional)
  from 66 driver-to-host call sites, over 4 physical XPC send sites (2 sync,
  2 async) and 3 connection roles (`0` main, `1` resource, `2` compiler).
- **Handshake shortcut for Step 2:** return a non-zero `processRef`,
  `version = 3` (skips the `_deserializerVersion >= 4` immediate `messageType = 12`
  compute-limits probe during `-[MTLSimDevice init]`), `registryID`, and a
  truthful `hostFeatureProfile`.
- **Resource & command transport:** `xpc_shmem_create` (`MAP_SHARED` buffers and
  texture `getBytes:` readback), `IOSurfaceCreateXPCObject` (`messageType = 13`),
  Mach send rights (`17, 18, 21`), `xpc_data_create_with_dispatch_data` (`segments`
  command chunks of `0x10000` bytes with direct command IDs `0x190..0x192`;
  draw/compute/blit encoder opcodes sit inside `MetalSerializer.framework`).
- **Step 2–3 stack & confirmation checkpoint:** `/home/sal/repo/steelbrain/metal2vulkan`
  (`d8735b75f`) accepts `MTLB`, universal metallibs (`0xCBFEBABE` / `0xCAFEBABE` /
  `0xCAFEBABF`), AIR-wrapped bitcode (`0x0B17C0DE`), and raw LLVM bitcode
  (`BC 0xC0DE`) without external LLVM tools, targeting Vulkan 1.3 (`VK_KHR_swapchain`,
  `VK_EXT_robustness2`, `VK_EXT_calibrated_timestamps`, `VK_EXT_line_rasterization`
  `bresenhamLines`) on Mesa `lavapipe` (as in `/home/sal/repo/AFK-surf/xnulinux`
  `ecdf8e5`). Before Step 3 starts, Sal must confirm the Vulkan/`lavapipe` host
  approach above, noting `metal2vulkan` requires **Rust `1.98+`** and is
  licensed **`GPL-2.0-or-later OR LGPL-3.0-or-later`**.

## Open questions

- How many message types and shaders does the icon renderer use? This sets the
  size of step 3 and is unknown until step 1.
  - *Partially answered offline; dynamic subset not determinable from driver
    half.* Bounded statically at 19 distinct `messageType` values / 66 call
    sites plus 3 direct command IDs (`0x190..0x192`), with encoder opcodes inside
    `MetalSerializer.framework` (and 4 `RBShader` names noted in `faded/report.md`);
    exact `iconservicesagent` dynamic subset awaits Step 2 measurement.
- Are shaders sent as Metal bitcode, as source, or by reference to a cache?
  - *Answered with citation.* Sent inline as compiled AIR/LLVM bitcode
    (`OS_dispatch_data`) in `messageType = 15` under XPC key `"functionIR"`,
    produced by `MTLCompiler` (`pluginPath = "simulatorDummyPlugin"`,
    `compilerFlags = 0x60`) via `com.apple.MTLCompilerService`
    (`targetLLVMBitcodeVersion = 0`, `runFrameworkPasses = true`), never as source
    or cache path references. Any inner framing header inside `"functionIR"` is
    not determinable from driver half.
- Does the host service need to be an XPC service in the parent bootstrap
  domain, like the existing IOSurface and SimFramebuffer host services?
  - *Answered with citation.* Yes: a sim2host Mach XPC service registered as
    `com.apple.metal.simulator.<getprogname()>` with fallback to
    `com.apple.metal.simulator` (`xpc_connection_enable_sim2host_4sim`). Because
    `native/display/ca_software_compat.c` only suppresses Metal on the `backboardd`
    QuartzCore path, `iconservicesagent` can receive a Metal device in Steps 2–3
    without moving `backboardd` off QuartzCore software rendering until Step 4.
- Which owner takes it? It sits closest to the display workstream.
  - *Answered with citation.* Display owner (`xsim-display`), with any
    Darling XPC/Mach kernel gaps (such as `xpc_connection_enable_sim2host_4sim`
    or `xpc_shmem_create`) handed to `xsim-native`.

## Rules that apply

- Never modify, patch or copy-edit an Apple file (CLAUDE.md rule 1). Apple's
  `SimMetalHost.xpc` may be read and decompiled, not run or altered.
- Do not fake kernel or service answers (rule 5). A device that claims
  features the backend cannot execute is a fake answer; report a truthful
  feature profile.
- Decompile before the live run that traces it (rule 9).
- Evidence for every claim under `.cache/evidence/<topic>/` (rule 3).
