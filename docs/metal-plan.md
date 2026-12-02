# Metal on Linux: decision and starting plan

Written 2026-11-20 so that a later thread can start this work without the
conversation it came from. Nothing in this note has been built or run yet.

## Status

Blocker: no Linux service answers `com.apple.metal.simulator`, so every original Apple process that asks for a Metal device gets none and falls back to software rendering.
Evidence: `.cache/evidence/robustness/20261120-token-service-race/faded/report.md`
Next: decompile `MTLSimDriver` and `SimMetalHost.xpc` offline and list the messages, the handshake and how textures and buffers are shared (step 1 below).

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
   `MTLCreateSimulatorDevice`.
2. The driver does a bootstrap lookup and opens the host service
   `com.apple.metal.simulator`, with a profile or variant suffix. It asks the
   host for a feature profile.
3. It then sends serialized GPU operations to that service.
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

1. **Map the protocol (offline).** Decompile `MTLSimDriver` in the runtime and
   `SimMetalHost.xpc` in the SimRenderingServices plugin. List: every message
   type; the handshake and the feature profile; how textures, buffers and
   IOSurfaces are shared; how shaders reach the host (compiled Metal bitcode,
   and whether a compiler service is involved). This needs no live container.
2. **Answer the handshake.** Build a minimal service on the display owner's
   container that makes `MTLCreateSystemDefaultDevice` return a device.
   Measure which messages the icon renderer sends next. This is also the test
   of the unverified fading cause.
3. **Cover the icon renderer's subset.** Implement only the operations RenderBox
   uses, with its shaders translated to SPIR-V. Gate: the cached icon files
   come out at full colour.
4. **Widen to QuartzCore.** Remove the software selector so the whole screen is
   composited through the service.

## Open questions

- How many message types and shaders does the icon renderer use? This sets the
  size of step 3 and is unknown until step 1.
- Are shaders sent as Metal bitcode, as source, or by reference to a cache?
- Does the host service need to be an XPC service in the parent bootstrap
  domain, like the existing IOSurface and SimFramebuffer host services?
- Which owner takes it? It sits closest to the display workstream.

## Rules that apply

- Never modify, patch or copy-edit an Apple file (CLAUDE.md rule 1). Apple's
  `SimMetalHost.xpc` may be read and decompiled, not run or altered.
- Do not fake kernel or service answers (rule 5). A device that claims
  features the backend cannot execute is a fake answer; report a truthful
  feature profile.
- Decompile before the live run that traces it (rule 9).
- Evidence for every claim under `.cache/evidence/<topic>/` (rule 3).
