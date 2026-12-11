# StackFlip v1.0 Baseline Plan (2026-12-11 — Council 2 Adoption & Post-v1 Promotion)

Status: **Stages E–I Complete (2026-12-11 — Synced at `5854196`)**. Following two independent three-provider architecture councils comparing **StackFlip (`xsim` + `xtoolbox` + `xdev`)** against `x86Sim` (`/home/sal/repo/x86sim/x86sim`), all four **Council 2 clean-room architectural moves** and previously deferred `Post-v1` tracks across `xsim` Stages **F–I** are now implemented, verified, and landed on local `/home/sal/dev/stackflip/xsim` `main` (`5854196`, unpushed), with 4 external hardware/CI follow-ups explicitly parked (`aarch64` physical host runner, physical AMD `RADV` / Intel `ANV` GPUs, optional `iPadOS`/`tvOS`/`watchOS`/`visionOS` DMGs, hosted GitHub Actions CI).

> [!NOTE]
> **`xsim` roadmap complete across Stages E–I:** Stage E closed on `4f5c66a` (6/6 NVMe NVIDIA Podman gates `0/0/0`), and Stages **F, G, H, and I** completed across Waves A/B/C onto `5854196` in `/home/sal/dev/stackflip/xsim/docs/roadmap.md` (`just check` green across `9` `oci`, `65` `runtime`, `5` `packaging`, and `236` Cargo tests plus `--locked --offline` and `aarch64-unknown-linux-gnu --offline`), unlocking **Stage 5 — Joint v1.0**.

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

## 2. `xsim` v1.0 Baseline Addendum (`Stages E–I` Complete at `5854196`)

Synced with `/home/sal/dev/stackflip/xsim/docs/roadmap.md` (`5854196`) following **Stage E** (`4f5c66a`) and **Stages F–I** verification, leaving **Stage 5 — Joint v1.0** as the active integration gate:

```markdown
## v1.0 Baseline Architecture & Ecosystem Expansion Track (Stages F–I — Complete Across Wave A/B/C)

Adopted and completed 2026-12-11 (strictly clean-room, zero code copied from `x86sim/*`; 4 external HW/CI follow-ups explicitly parked):

| Milestone | Status | Scope | Exit Criteria |
| --- | --- | --- | --- |
| **Stage E (Wave E4e)** | **Done (`4f5c66a`)** | `IPC-23`/`IPC-24` (`16 KiB` `host_import`, safe kqchan inline guards), `MEM-1`, `GPU-6`, `BOOT-7` (`darlingserver` `e9498774`, `darling-xnu` `e46c601b`, `darling` `4bedc1ed9`). Verified across 6 NVMe NVIDIA Podman gates (`0/0/0` audits): `120 Hz` `overall 95.38 FPS` (`p90 20.95 ms`, `84.3–85.5%` inline `mach_msg_overwrite`), `60 Hz` `68.51 FPS`, warm `24.90–27.60 s`, templated cold `25.67 s`, standby `0 us` CPU / `46.96–86.43 ms` resume. | Closed cleanly `6/6` gates `0/0/0`; unlocked Stage F–I. |
| **Stage F — ARM64 Guest Execution, Multi-OS Runtimes & Cross-Arch 2×2** | **Done (Cross-Arch & iOS 27.2 Scan Verified; Physical ARM64 Host & Other OS DMGs Parked)** | `#![forbid(unsafe_code)]` guest ABI & multi-OS contracts (`xsim-core` + `xsim-runtime`, `aarch64 --offline` green); Cell 2 `FEX-Emu` checks & Cell 3 `4K`/`16K` + unmodified `dyld_sim` `TPIDRRO_EL0` `#~7` ABI (`clang-19 -O2` + `QEMU v11.1.0` against `darling@d8f2c439`/`darling-xnu@85ed5ec6`); Cell 4 clean-room `0BSD` `mldr-arm64-jit` (`guest/arm64-jit/` atop `azahar-emu/dynarmic@a4660158` adding LSE, RCpc, FP16, `FJCVTZS`, cold interp, SHA-256 AOT) passing Release CTest + `15/15` `QEMU v11.1.0` diff (`6bd3951`, `410cb82`, `27ce574`); multi-OS + multi-display routing; and read-only `apfs-fuse` scan (`docs/ios27-arm64-scan.md`, `2bd6c4d`) of unmodified Apple `iOS 27.2` (`24B8117`, `2,064` Mach-Os + `1,789` shared-cache dylibs) confirming `0` `x86_64`, `0` non-`16 KiB` slices, `0` userland `arm64e`/`PAuth`/`BTI` blockers (`runtime.test_cross_arch` `12/12`). | Physical `aarch64` host runner & optional `iPadOS`/`tvOS`/`watchOS`/`visionOS` DMGs parked pending hardware/storage allocation. |
| **Stage G — Fleet Governance, Shared GPU, Zero-Dep Web Hub, `jetsam` & Isolation Hardening** | **Done (Live NVIDIA Podman Verified; Physical RADV/ANV GPUs Parked)** | Multiplexed per-`deviceUUID` `xsim-gpud` (client quotas/drain, `display_id` routing, `/dev/udmabuf` + `VK_EXT_external_memory_dma_buf` cascade across `NVIDIA`/`RADV`/`ANV`/`Lavapipe`); GPU-pass 90°/270° SPIR-V rotation in `xsim-viewer`; zero-`ffmpeg` `xsim-serve` (`codec_ffi` `dlopen` `NVENC -> VA-API -> OpenH264`, `libjpeg.so.8`, `libopus.so.0` `Ogg/Opus`, browser hub, OAuth2, HTTP `POST /mcp`, clean `ldd`); `FleetSupervisor` `flock` leases, `jetsam`, standby pools, hardened Podman `--userns=keep-id` + `--cap-drop ALL` + cgroup `io.weight` gating + `xsim-seccomp.json` + Docker non-root enforcement (`79c6a7c0`); `docs/fleet-benchmarks.md` (`NVIDIA 315.61 FPS`, `8` clients `+0.10 MiB` RSS). Wave A live NVIDIA Podman verified concurrent 2-device boots (`25.55 s` / `10.01 s`) sharing one `xsim-gpud`, `0/0/0` audit. | Physical AMD RADV & Intel ANV GPU runs parked (qualified in code and unit/protocol tests). |
| **Stage H — M2 Adapter Folding, Darling Rebase, `-O2`, ADR/Pin Sync & Source Provenance** | **Done (Live M2 `-O2` OCI Verified; Hosted CI Runners Parked)** | Folded 62 adapter/ASM files into StackFlip Darling forks via C `__attribute__((musttail))` (`85d6f1c`, `39` `-O2` OCI artifacts in `adapters/MANIFEST.toml`), rebased all 8 forks + `libxpc` (`2d88594`) onto Waypoint 2+ / `arm64-support`, fixed `#~7` TSD decode (`1af9425`) and truthful `EVFILT_PROC` Darwin wait status (`NOTE_EXITSTATUS` from `/proc/<pid>/stat`, `NOTE_REAP` `ENOTSUP`, `kevent_copyin_one_internal` `NOTE_PASSINGFD`/`ext[]` hardening in `darlingserver@124ca9a5` + `darling-libkqueue@506707b` + `darling@d8f2c439`), enabled `-O2`, multi-arch `oci/`, zero opaque Mach-Os, synced ADRs/pins/matrices (`e68c2c6`, `b6de6e6`). Wave B promoted `localhost/xsim-runtime:wave6.28` (`5d1ec48ce814`) passing host+guest `EVFILT_PROC` tests & live hardened Podman smoke (`160` apps, `0/0/0` audit, `just check` green). | Hosted GitHub Actions weekly/PR CI smoke runs parked for remote runner enablement. |
| **Stage I — Complete `simctl`, Unified CLI/RPC/MCP, Full DX Suite & Mac-Ref Parity** | **Done (Verified Offline + Live Hardened Podman Verb Smoke)** | Completed `clone`, `pair`/`unpair`/`pair_activate`/`list_pairs`, `keychain`, `listapps`, and `getenv` with Apple fixtures (`72b7d67`, `stage_i_parity` `7/7`); unified 44-verb command table driving `xsim-simctl`, `xsim rpc`, and `xsim mcp` (`42ea2ed`); clean-room XCTest/Swift Testing runner with `.xcresult`/JUnit, LCOV thresholds, and `flock` LPT sharding (`4d81eae`, `5b3f176`, `xctest_suite` `6/6`); semantic AX tree + WCAG audit + pure-Rust OCR (`6cbe4b6`, `0bc456f`); WebKit Remote Web Inspector, `perf_event_open` profiler, `net_mock`, Swift-aware GDB-stub LLDB (`0bc456f`); `6` OSS iOS apps (`42` corpus), `288`-framework SDK matrix, `mac_ref_parity.py` (`e4c00ce`), plus live Wave A verb smoke (`getenv`, `listapps`, `a11y snapshot`, `POST /mcp`). | Mac-hosted CI differential execution & downstream `xtoolbox`/`xdev` re-sync proceed in Stage 5. |
| **Stage 5 — Joint v1.0 Public Release & Hosted GitHub Action** | **Next (Unlocked by `xsim` Stages A–I)** | Re-sync polished `xsim` (Stages A–I, `5854196`) + `xdev` (Stages 4.2–5.3) into `xtoolbox` (Stages 4.2–4.5); publish and **live-verify official `stackflip/setup-xsim` GitHub Action on hosted runners** (`x86_64` Linux, `ubuntu-24.04-arm`, macOS passthrough) keeping read-only APFS DMG mounting (no 45 GB unpack) & zero-`Xcode.xip` interactive input; sign 4-target Linux musl & macOS releases. | Hosted CI/release runs and `setup-xsim` GitHub Action pass live across all targets with zero manual-only verification gaps. |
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
