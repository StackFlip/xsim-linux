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

1. **ARM64 / iOS 27+ existential gap:** Apple's public iOS 27.0–27.3 Simulator catalogs ship `arm64`-only packages ([cross-arch-matrix.md](cross-arch-matrix.md)), while `xsim` executes `x86_64` iOS 26.5 only. Closing this immediately behind the existing OCI/IPC seam is the #1 post-Stage-E priority.
2. **Docker / ADR-0002 privilege drift:** `/home/sal/dev/stackflip/xsim/crates/xsim-runtime/src/manifest.rs:239-264` emits `--user 0:0`, `--device /dev/fuse`, `SYS_ADMIN`, `SYS_PTRACE`, `SYS_NICE`, `apparmor=unconfined`, and `seccomp=unconfined` without `--userns=keep-id`, and omits `--memory` / `--cpus` / I/O cgroup caps.
3. **Graphics & fleet scaling limits:** `xsim-gpud` spawns one process per device (`/home/sal/dev/stackflip/xsim/crates/xsim-simctl/src/session.rs:702`), 90°/270° viewer rotation falls back to CPU `frames.shm` transposition (`/home/sal/dev/stackflip/xsim/crates/xsim-viewer/src/app.rs:320`), and GPU verification covers NVIDIA + Lavapipe only (missing AMD RADV `/dev/udmabuf` and Intel ANV).
4. **Developer/agent tooling & public onboarding:** `xsim`/`xtoolbox` lack unified MCP/AX/OCR/network/LLDB/XCTest surfaces, `xtoolbox` lacks unauthenticated MobileAsset/Pallas downloads, `xdev` Stage 4.2 + broader ecosystem builders remain gated/deferred, and all repos are unpushed `0.1.0-dev`.
5. **Minor pin & ADR drift:** `portability-matrix.md:3-5` cites `wave6.27e` while `pins/oci.toml:3` & `pins/forks.toml` are at `xsim-wave6.28` / Wave E4d; `ADR-0001:20-21` lags `xsim-simctl`'s `prewarm`/`standby`/`template`/`--standby`/`--no-template` verbs.

---

## 2. Drop-In `xsim` v1.0 Baseline Addendum (`Stages F–I`, Sync After Wave E4e)

Add the following section to `/home/sal/dev/stackflip/xsim/docs/roadmap.md` immediately after **Stage E** and update **Stage 5 — Joint v1.0** to depend on **Stages A–I**:

```markdown
## v1.0 Baseline Architecture & Ecosystem Expansion Track (Stages F–I — Required Before Joint v1.0)

Adopted 2026-12-11 (promotes all former Post-v1 tracks plus Council 2 clean-room moves into the v1.0 baseline; zero code copied from `x86sim/*`):

| Milestone | Status | Scope | Exit Criteria |
| --- | --- | --- | --- |
| **Stage F — ARM64 Guest Execution & Cross-Arch 2×2 Matrix (iOS 26.5 `arm64` & iOS 27+)** | **Planned (v1.0 Baseline · Priority #1 after Stage E)** | Define a clean guest execution backend ABI behind the OCI/IPC seam (Mach-O loading, Darwin ABI / `TPIDRRO_EL0`, Mach traps, signal delivery) while keeping all host Rust crates (`xsim-gpud`, `xsim-viewer`, `xsim-serve`, `xsim-simctl`, `xtoolbox`, `xdev`) native on `x86_64` and `aarch64` with zero GPU/display emulation. Implement Cell (2) (`ARM64` host × `x86_64` guest via `FEX-Emu/FEX`, `MIT`), Cell (3) (`ARM64` host × `ARM64` guest via Darling `arm64-support` merge + Stage H M2 folding + unmodified `dyld_sim` `TPIDRRO_EL0` handling + `4K`/`16K` page-size qualification + `linux/arm64` OCI image), and Cell (4) (`x86_64` host × `ARM64` guest for `arm64`-only iOS 27+: local iOS 27 DMG subtype/ISA scan, clean-room `mldr-arm64-jit` adding clean-room LSE/CASP/LDAPR/FP16/`FJCVTZS` + cold interpreter + shared-page AOT directly onto upstream `0BSD` `azahar-emu/dynarmic` — or `Apache-2.0` `Digitalis` — validated differentially against `QEMU v11.1.0` TCG oracle with zero in-memory Apple text patching). Keep the guest ABI cleanly architected for multi-OS Simulator support. | Unmodified iOS 26.5 `arm64` and iOS 27+ `arm64` boot cleanly to interactive Home + app launches with `0/0/0` Refusal Ledger audits across Cell (2), Cell (3), and Cell (4). |
| **Stage G — Fleet Governance, Shared Per-GPU Multiplexing, Vulkan Rotation & Isolation Hardening** | **Planned (v1.0 Baseline)** | Multiplex one `xsim-gpud` per Vulkan `deviceUUID` across concurrent booted devices (per-client resource quotas + deterministic drain/completion retirement); qualify vendor-neutral buffer import (`/dev/udmabuf` + `VK_EXT_external_memory_dma_buf`) on **AMD RADV** and **Intel ANV** alongside NVIDIA and Lavapipe; move 90°/270° rotation into the `xsim-viewer` Vulkan blit/shader pass (eliminating CPU `frames.shm` fallback) and keep zero-copy buffers up to compatible encoders in `xsim-serve`; fix `xsim-runtime/src/manifest.rs` Docker/ADR-0002 drift (`--userns=keep-id` on Podman, strict non-root UID/capability/seccomp posture on Docker) and enforce per-device OCI `--memory`, `--cpus`, and I/O cgroup caps; add a supervisor with `flock`-coordinated host admission checks, atomic device leases, reset policies, optional KSM, and warm standby pools atop Stage C/E cgroup v2 freeze and golden templates. | Multi-device pooled boots pass resource/isolation enforcement; RADV + ANV + NVIDIA + Lavapipe all render rotated & unrotated frames GPU-direct without CPU rotation fallback. |
| **Stage H — M2 Adapter Folding, Darling Upstream Rebase, `-O2` & ADR/Pin Sync** | **Planned (v1.0 Baseline · Former `P.1`)** | Fold remaining adapter dylibs into StackFlip Darling forks (**M2 folding**, eliminating x86_64-only ASM trampolines such as `anonymous_vm_forward.S` ahead of Cell 3 ARM64), rebase Darling forks onto Waypoint 2+ upstream (`arm64-support`), land libkqueue/server clear-type fixes where triggered, enable whole-build `-O2`, and reconcile ADR/doc/pin drift (`ADR-0001` lifecycle verbs, `pins/oci.toml`, `pins/forks.toml`, `portability-matrix.md`, `compatibility-matrix.md`). | Zero drift across ADRs, `pins/`, and matrices; M2-folded Darling builds cleanly on both `x86_64` and `aarch64` with Stage B–E perf parity intact. |
| **Stage I — Unified CLI/RPC/MCP Command Surface, Testing, Observability & Simulator LLDB** | **Planned (v1.0 Baseline)** | Drive `xsim-simctl`, `xtoolbox serve` RPC, and an **MCP server** from a single typed command/schema table; add clean-room XCTest/XCUITest + Swift Testing runner with structured `.xcresult`/JUnit reports, semantic Accessibility tree inspection + pure-Rust OCR snapshots, app-scoped network traffic capture/inspection, and Swift-aware simulator LLDB attach over a clean GDB stub. | Agents, CI test suites, and interactive developers drive the exact same typed command surface end-to-end on Linux and macOS passthrough. |
```

---

## 3. Promoted v1.0 Baseline Across `xtoolbox` and `xdev`

- **`/home/sal/dev/stackflip/xtoolbox/docs/roadmap.md`:** All former Post-v1 tracks promoted directly into **Stages 4.2–4.5**:
  - **4.2:** Clean-room unauthenticated Apple MobileAsset v2 / Pallas (`gdmf.apple.com/v2/assets` -> `updates.cdn-apple.com`) simulator runtime downloader with architecture filtering (`universal` vs `arm64`-only) and **fail-closed cryptographic digest verification** into `DATA/apple/blobs/sha256/`, plus Linux Swift/LLDB onboarding, crash symbolication, USB/Tailnet workflows, multi-distro polish, and optional experimental `no-xcode` stub onboarding (`MIT` ref: `joshuaswarren/omarchy-apple-dev`).
  - **4.3:** `xtoolbox` GPUI desktop app over `0600 STATE/rpc.sock` + unified CLI/RPC/MCP command-surface parity with `xsim` Stage I.
  - **4.4:** `.zsync` delta transfers for `xtool` + native App Store distribution signing.
  - **4.5:** StackFlip Joint v1.0 Public Release (re-sync `xsim` Stages A–I + `xdev` Stages 4.2–5.3, `PRODUCTION_MINISIGN_PUBKEY`, hosted CI + 4-target Linux musl/macOS builds, plus Stage 2.2/2.3 `upload` at the end pending Apple Developer Account).
- **`/home/sal/dev/stackflip/xdev/docs/roadmap.md`:** Stage 4.2 expands to `x86_64` + `arm64` simulator targets against `xsim` Stages A–I, and all former Post-v1 tracks promote into **Stage 5 (v1.0 Baseline)**:
  - **5.1:** Multi-framework Linux iOS builders beyond Expo/RN/NitroUI (`SwiftBuild` `.xcodeproj`/`.xcworkspace`, Flutter, KMP, Rust `Tauri`/`Dioxus`/`Bevy`, .NET iOS, CocoaPods, Carthage, Fastlane; `MIT` ref: `omarchy-apple-dev`, transparent macOS passthrough).
  - **5.2:** Managed Linux Swift/LLDB debugging (isolated private `libpython`), USB & iOS 27 Tailnet wireless deploy/debug + simulator LLDB attach, crash symbolication, and optional experimental `no-xcode` (`sdk-free`) link-stub mode.
  - **5.3:** Release `.ipa` pipeline (`xdev build --release` -> `xtoolbox upload`), optional shared remote SwiftPM/XCFramework build cache, and live controls in the `xtoolbox` GPUI app.

---

## 4. Visual Plan Dashboards Updated (Gitignored)

- [xsim-plan.html](../.cache/visuals/xsim-plan.html)
- [xtoolbox-plan.html](../.cache/visuals/xtoolbox-plan.html)
- [xdev-plan.html](../.cache/visuals/xdev-plan.html)
