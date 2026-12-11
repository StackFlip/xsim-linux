# StackFlip v1.0 Baseline Plan (2026-12-11 — Council 2 Adoption & Post-v1 Promotion)

Status: **Adopted 2026-12-11**. Following two independent three-provider architecture councils comparing **StackFlip (`xsim` + `xtoolbox` + `xdev`)** against `x86Sim` (`/home/sal/repo/x86sim/x86sim`), all four **Council 2 clean-room architectural moves** are adopted and **all previously deferred `Post-v1` tracks across `xsim`, `xtoolbox`, and `xdev` are promoted into the `v1.0` baseline**.

> [!IMPORTANT]
> **Active `xsim` safety note:** On `2026-12-11`, another session ([Metal Step 1](t3-thread://v2/db40c555-d0fd-4a60-8536-52e62934957b/mcp:launch:eb59745306cb333cf04bda11b7d3454ad4f797a905e00c4bdd1982215061fcb5)) holds active uncommitted Wave E4e edits inside `/home/sal/dev/stackflip/xsim/`. Per multi-session isolation rules, `/home/sal/dev/stackflip/xsim/docs/roadmap.md` was left untouched; the drop-in `Stages F–I` table below is staged here for immediate sync once Wave E4e commits.

> [!NOTE]
> **Clean-room independence rule:** StackFlip must contain **zero** code copied from or depending on `x86sim/*` (`x86sim/x86sim` is `GPL-3.0-or-later`, and `x86sim/dynarmic` is excluded as a direct dependency so there is zero ambiguity). `x86sim/x86sim` serves strictly as an external read-only parity/feature checklist. For Cell (4) (`ARM64`-on-`x86_64`), StackFlip implements clean-room ARMv8.1–v8.3 extensions directly on upstream `0BSD` [`azahar-emu/dynarmic`](https://github.com/azahar-emu/dynarmic) (local clone `/home/sal/repo/azahar-emu/dynarmic`, or evaluates `Apache-2.0` `Digitalis`), validated differentially against `QEMU v11.1.0` TCG as an instruction oracle.

---

## 1. Architecture Council Summary (2026-12-11)

Both councils ran strictly read-only across three independent frontier models (`Claude Opus 5.5`, `OpenAI GPT-6.2 Sol`, `Google Gemini 4 Neon`) at high reasoning effort, neutrally labeled **Architecture A (`StackFlip`)** and **Architecture B (`x86Sim`)**.

### Council 1 — Independent 8-Dimension Ratings (No Winner Picked)

| # | Dimension | GPT-6.2 Sol (A / B) | Claude Opus 5.5 (A / B) | Gemini 4 Neon (A / B) | Mean (A / B) | Leader |
|---|---|---:|---:|---:|---:|---|
| 1 | Process execution, isolation & runtime boundary | 8.0 / 7.5 | 8.0 / 6.0 | 9.0 / 7.0 | **8.3 / 6.8** | **StackFlip (3–0)** |
| 2 | Graphics, display & frame pipeline | 8.5 / 8.0 | 8.0 / 7.5 | 8.5 / 8.0 | **8.3 / 7.8** | **StackFlip (3–0)** |
| 3 | Apple platform horizon & cross-arch longevity | 4.5 / 8.0 | 3.0 / 7.5 | 5.5 / 8.5 | **4.3 / 8.0** | **`x86Sim` (3–0)** |
| 4 | License architecture & legal/ecosystem hygiene | 9.0 / 8.0 | 9.0 / 7.0 | 9.5 / 7.5 | **9.2 / 7.5** | **StackFlip (3–0)** |
| 5 | Developer experience, CLI parity & toolchain breadth | 7.0 / 9.0 | 6.0 / 9.0 | 6.5 / 9.0 | **6.5 / 9.0** | **`x86Sim` (3–0)** |
| 6 | Performance, boot & standby architecture | 8.5 / 8.5 | 8.0 / 7.0 | 8.5 / 8.0 | **8.3 / 7.8** | **StackFlip (2–0–1)** |
| 7 | Codebase modularity, safety & maintainability | 8.5 / 7.0 | 7.0 / 5.5 | 8.5 / 6.0 | **8.0 / 6.2** | **StackFlip (3–0)** |
| 8 | Distribution, onboarding & operational friction | 7.0 / 8.5 | 4.5 / 8.5 | 6.5 / 8.0 | **6.0 / 8.3** | **`x86Sim` (3–0)** |
| | **Overall** | **7.6 / 8.1** | **6.5 / 7.5** | **7.8 / 7.8** | **7.3 / 7.8** | **`x86Sim` (2–0–1)** |

### Council 2 — Fresh Head-to-Head Verdict

| Judge | Weighted Overall (A / B) | Platform Weight | Overall Winner | Better Today (Q4 2026) | Better 12–24m Foundation | Better Cross-Platform & Commercial |
|---|---:|---|---|---|---|---|
| Claude Opus 5.5 | 6.6 / 7.4 | 20% | **`x86Sim`** | **`x86Sim`** | **`x86Sim`** *(narrowly)* | **StackFlip** |
| GPT-6.2 Sol | 7.1 / 8.0 | 22% | **`x86Sim`** | **`x86Sim`** | **`x86Sim`** | **StackFlip** |
| Gemini 4 Neon | 7.4 / 7.6 | 16% | **`x86Sim`** *(narrowly)* | **`x86Sim`** | **StackFlip** *(decisively)* | **StackFlip** |
| **Mean / Tally** | **7.0 / 7.7** | — | **`x86Sim` (3–0)** | **`x86Sim` (3–0)** | **`x86Sim` (2–1)** | **StackFlip (3–0)** |

### Source-Verified Findings Requiring Action in `xsim`

1. **ARM64 & Multi-OS Apple Horizon:** Apple's public iOS 27.0–27.3 Simulator catalogs ship `arm64`-only packages ([cross-arch-matrix.md](cross-arch-matrix.md)), while `xsim` executes `x86_64` iOS 26.5 only — and `x86Sim` already runs iOS, iPadOS, tvOS, watchOS (+ paired Watch), and visionOS 27. Closing ARM64 + multi-OS + multi-screen behind the existing OCI/IPC seam is the #1 post-Stage-E priority.
2. **Docker / ADR-0002 privilege drift:** `/home/sal/dev/stackflip/xsim/crates/xsim-runtime/src/manifest.rs:239-264` emits `--user 0:0`, `--device /dev/fuse`, `SYS_ADMIN`, `SYS_PTRACE`, `SYS_NICE`, `apparmor=unconfined`, and `seccomp=unconfined` without `--userns=keep-id`, and omits `--memory` / `--cpus` / I/O cgroup caps.
3. **Graphics, streaming & fleet scaling limits:** `xsim-gpud` spawns one process per device (`/home/sal/dev/stackflip/xsim/crates/xsim-simctl/src/session.rs:702`), 90°/270° viewer rotation falls back to CPU `frames.shm` transposition (`/home/sal/dev/stackflip/xsim/crates/xsim-viewer/src/app.rs:320`), `xsim-serve` shells out to external `ffmpeg` over CPU frames (`encode.rs`), GPU verification covers NVIDIA + Lavapipe only (missing AMD RADV `/dev/udmabuf` and Intel ANV), warm full boot (`23.77–24.72 s`) still trails `< 15 s`, and multi-device `jetsam` + multi-GPU benchmarks are absent.
4. **Developer/agent tooling, `simctl` verbs & Mac parity:** Missing `simctl` verbs (`clone`, `pair`/`unpair`, `keychain`, `listapps`, `getenv`); no WebKit Remote Web Inspector, guest `perf_event_open` CPU profiler, XCTest `.profdata`/lcov coverage + sharding, WCAG accessibility audit, or zero-proxy network mocking; `72/72` corpus relies on Swift OSS packages/framework probes without shipping open-source iOS apps or a Mac-reference differential suite; `xtoolbox` lacks unauthenticated MobileAsset/Pallas downloads; `xdev` Stage 4.2 + broader ecosystem builders remain gated; and public CI/GitHub Action runs are untested.
5. **Minor pin, ADR & supply-chain drift:** `portability-matrix.md:3-5` cites `wave6.27e` while `pins/oci.toml:3` & `pins/forks.toml` are at `xsim-wave6.28` / Wave E4d; `ADR-0001:20-21` lags `xsim-simctl`'s `prewarm`/`standby`/`template`/`--standby`/`--no-template` verbs; and every adapter/OCI binary needs reproducible source-built CI provenance (zero opaque committed Mach-Os) with continuous hosted CI generation of compatibility/parity matrices.

---

## 2. Drop-In `xsim` v1.0 Baseline Addendum (`Stages F–I`, Sync After Wave E4e)

Add the following section to `/home/sal/dev/stackflip/xsim/docs/roadmap.md` immediately after **Stage E** and update **Stage 5 — Joint v1.0** to depend on **Stages A–I**:

```markdown
## v1.0 Baseline Architecture & Ecosystem Expansion Track (Stages F–I — Required Before Joint v1.0)

Adopted 2026-12-11 (promotes all former Post-v1 tracks plus Council 2 clean-room moves into the v1.0 baseline; zero code copied from `x86sim/*`):

| Milestone | Status | Scope | Exit Criteria |
| --- | --- | --- | --- |
| **Stage E (Wave E4e Target)** | **Active** | Finish remaining inline Mach / kqchan / boot paths, frame pacing, and drive warm full boot below **`< 15 s`** (beating ADR-0004 `<= 20 s` and `x86Sim` ~14–16 s) alongside `39–110 ms` freeze resume, zero-`Xcode.xip` interactive touch/keyboard, and read-only APFS DMG mount (no 45 GB unpack). | Warm full boot `< 15 s`, `120 Hz` animations smooth (`0/0/0` audit) -> unlocks Stage F immediately. |
| **Stage F — ARM64 Guest Execution, Multi-OS Runtimes & Cross-Arch 2×2** | **Planned (v1.0 Baseline · Priority #1 after Stage E)** | Define a clean guest execution backend ABI behind the OCI/IPC seam (Mach-O loading, Darwin ABI / `TPIDRRO_EL0`, Mach traps, signal delivery) while keeping all host Rust crates (`xsim-gpud`, `xsim-viewer`, `xsim-serve`, `xsim-simctl`, `xtoolbox`, `xdev`) native on `x86_64` and `aarch64` with zero GPU/display emulation. Implement Cell (2) (`ARM64` host × `x86_64` guest via `FEX-Emu/FEX`, `MIT`), Cell (3) (`ARM64` host × `ARM64` guest via Darling `arm64-support` merge + Stage H M2 folding + unmodified `dyld_sim` `TPIDRRO_EL0` handling + `4K`/`16K` page-size qualification + `linux/arm64` OCI image), and Cell (4) (`x86_64` host × `ARM64` guest for `arm64`-only iOS 27+: local iOS 27 DMG subtype/ISA scan, clean-room `mldr-arm64-jit` adding clean-room LSE/CASP/LDAPR/FP16/`FJCVTZS` + cold interpreter + shared-page AOT directly onto upstream `0BSD` `azahar-emu/dynarmic` — or `Apache-2.0` `Digitalis` — validated differentially against `QEMU v11.1.0` TCG oracle with zero in-memory Apple text patching). Explicitly bring up **iOS, iPadOS, tvOS, watchOS (+ paired Watch+iPhone), and visionOS** runtimes plus **multi-display surface routing** in `xsim-gpud`/`xsim-viewer`. | Unmodified iOS 26.5 `arm64` and iOS/iPadOS/tvOS/watchOS (+ paired Watch)/visionOS 27+ `arm64` boot cleanly to interactive UI + app launches with `0/0/0` Refusal Ledger audits across Cells (2)–(4). |
| **Stage G — Fleet Governance, Shared GPU, Zero-Dep Web Hub, `jetsam` & Isolation Hardening** | **Planned (v1.0 Baseline)** | Multiplex one `xsim-gpud` per Vulkan `deviceUUID` across concurrent booted devices (per-client quotas + deterministic drain/completion retirement); qualify vendor-neutral buffer import (`/dev/udmabuf` + `VK_EXT_external_memory_dma_buf`) on **AMD RADV** and **Intel ANV** alongside NVIDIA and Lavapipe; move 90°/270° rotation into `xsim-viewer`'s Vulkan pass (no CPU `frames.shm` fallback); replace external `ffmpeg` in `xsim-serve` with **in-process OpenH264/VA-API/NVENC + Opus encoding** over shared/zero-copy buffers plus a **multi-device browser hub, token/OAuth remote sharing, and HTTP MCP**; fix `xsim-runtime/src/manifest.rs` Docker/ADR-0002 drift (`--userns=keep-id` on Podman, non-root UID/capability/seccomp posture on Docker) and enforce per-device OCI `--memory`, `--cpus`, and I/O cgroup caps; add a supervisor with `flock`-coordinated host admission, atomic device leases, reset policies, optional KSM, **userspace `jetsam`** memory reclamation, and warm standby pools atop Stage C/E freeze + templates; publish a **multi-GPU (`NVIDIA`/`RADV`/`ANV`/`Lavapipe`) × multi-device (`1/4/8`) × cross-arch Mac-compared benchmark matrix**. | Multi-device pooled boots pass resource/isolation/jetsam enforcement; all 4 Vulkan backends render rotated & unrotated GPU-direct desktop + zero-dependency browser hub streams; multi-device benchmark matrix published. |
| **Stage H — M2 Adapter Folding, Darling Rebase, `-O2`, ADR/Pin Sync & Source Provenance** | **Planned (v1.0 Baseline · Former `P.1`)** | Fold adapter dylibs into StackFlip Darling forks (**M2 folding**, eliminating x86_64-only ASM trampolines such as `anonymous_vm_forward.S` ahead of Cell 3 ARM64), rebase Darling forks onto Waypoint 2+ upstream (`arm64-support`), resolve libkqueue/server clear-type fixes where triggered, enable whole-build `-O2`, enforce **reproducible source-built CI provenance for every adapter and OCI binary** (zero opaque committed Mach-O binaries), reconcile `ADR-0001` / `pins/` / matrix drift, and run **automated weekly/PR hosted-CI smoke suites** keeping compatibility/parity matrices continuously generated. | Zero drift across ADRs, `pins/`, and matrices; 100% reproducible source-built CI provenance; M2-folded Darling builds cleanly on `x86_64` and `aarch64`. |
| **Stage I — Complete `simctl`, Unified CLI/RPC/MCP, Full DX Suite & Mac-Ref Parity** | **Planned (v1.0 Baseline)** | Complete missing `simctl` verbs (`clone`, `pair`/`unpair`, `keychain`, `listapps`, `getenv`); drive `xsim-simctl`, `xtoolbox serve` RPC, and an **MCP server** from one unified typed command/schema table; ship clean-room **XCTest/XCUITest + Swift Testing** with `.xcresult`/JUnit + **`.profdata`/lcov code coverage + Stage G multi-device test sharding**, semantic **Accessibility tree + WCAG audit + pure-Rust OCR** snapshots, **WebKit Remote Web Inspector** (Safari/`WKWebView`), **guest `perf_event_open` CPU profiler** (flamegraphs), **zero-proxy network capture + mocking/fault injection**, Swift-aware simulator **LLDB** attach over GDB stub, real **shipping open-source iOS apps** in the corpus, and an automated **Mac-reference differential parity suite** (SDK framework coverage + `simctl` JSON/exit codes vs macOS). | Agents, CI test suites, and developers drive the exact same typed surface end-to-end across Linux and macOS passthrough, matching/exceeding Mac-ref parity & tooling breadth. |
| **Stage 5 — Joint v1.0 Public Release & Hosted GitHub Action** | **Planned (v1.0 Gate)** | Re-sync polished `xsim` (Stages A–I) + `xdev` (Stages 4.2–5.3) into `xtoolbox` (Stages 4.2–4.5); publish and **live-verify official `stackflip/setup-xsim` GitHub Action on hosted runners** (`x86_64` Linux, `ubuntu-24.04-arm`, macOS passthrough) keeping read-only APFS DMG mounting (no 45 GB unpack) & zero-`Xcode.xip` interactive input; sign 4-target Linux musl & macOS releases. | Hosted CI/release runs and `setup-xsim` GitHub Action pass live across all targets with zero manual-only verification gaps. |
```

---

## 3. Promoted v1.0 Baseline Across `xtoolbox` and `xdev`

- **`/home/sal/dev/stackflip/xtoolbox/docs/roadmap.md`:** All former Post-v1 tracks promoted directly into **Stages 4.2–4.5**:
  - **4.2:** Clean-room unauthenticated Apple MobileAsset v2 / Pallas (`gdmf.apple.com/v2/assets` -> `updates.cdn-apple.com`) simulator runtime downloader with architecture filtering (`universal` vs `arm64`-only) and **fail-closed cryptographic digest verification** into `DATA/apple/blobs/sha256/`, plus Linux Swift/LLDB onboarding, crash symbolication, USB/Tailnet workflows, multi-distro polish, and optional experimental `no-xcode` stub onboarding (`MIT` ref: `joshuaswarren/omarchy-apple-dev`).
  - **4.3:** `xtoolbox` GPUI desktop app over `0600 STATE/rpc.sock` + unified CLI/RPC/MCP + browser hub/HTTP MCP parity with `xsim` Stages G/I.
  - **4.4:** `.zsync` delta transfers for `xtool` + native App Store distribution signing.
  - **4.5:** StackFlip Joint v1.0 Public Release (re-sync `xsim` Stages A–I + `xdev` Stages 4.2–5.3, `PRODUCTION_MINISIGN_PUBKEY`, live-verified `stackflip/setup-xsim` GitHub Action across `ubuntu-latest`/`ubuntu-24.04-arm`/macOS, reproducible CI provenance, read-only DMG mount + zero-`Xcode.xip` interactive touch gate, plus Stage 2.2/2.3 `upload` at the end pending Apple Developer Account).
- **`/home/sal/dev/stackflip/xdev/docs/roadmap.md`:** Stage 4.2 expands to `x86_64` + `arm64` multi-OS simulator targets against `xsim` Stages A–I, and all former Post-v1 tracks promote into **Stage 5 (v1.0 Baseline)**:
  - **5.1:** Multi-framework Linux iOS builders beyond Expo/RN/NitroUI (`SwiftBuild` `.xcodeproj`/`.xcworkspace`, Flutter, KMP, Rust `Tauri`/`Dioxus`/`Bevy`, .NET iOS, CocoaPods, Carthage, Fastlane; `MIT` ref: `omarchy-apple-dev`, transparent macOS passthrough).
  - **5.2:** Managed Linux Swift/LLDB debugging (isolated private `libpython`), USB & iOS 27 Tailnet wireless deploy/debug + simulator LLDB attach, guest CPU profiler / WebKit Web Inspector / zero-proxy network mocking alignment with `xsim` Stage I, crash symbolication, and optional experimental `no-xcode` (`sdk-free`) link-stub mode.
  - **5.3:** Release `.ipa` pipeline (`xdev build --release` -> `xtoolbox upload`), XCTest coverage/multi-device sharding + CI GitHub Action workflow, optional shared remote SwiftPM/XCFramework build cache, and live controls in the `xtoolbox` GPUI app.

---

## 4. Visual Plan Dashboards Updated (Gitignored)

- [xsim-plan.html](../.cache/visuals/xsim-plan.html)
- [xtoolbox-plan.html](../.cache/visuals/xtoolbox-plan.html)
- [xdev-plan.html](../.cache/visuals/xdev-plan.html)
