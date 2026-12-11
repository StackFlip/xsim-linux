# Cross-Arch 2×2 Matrix (Post-v1 Architecture & Readiness)

Status: **Post-v1 design note (2026-12-10)**. Clean-product `xsim` v1 targets `x86_64` Linux hosting unmodified iOS 26.5 `x86_64` Simulator slices. This note documents the full 4-cell **Host Linux Arch × Guest iOS Simulator Slice Arch** matrix, the local read-only translation clones (`azahar-emu/dynarmic` and `FEX-Emu/FEX`), empirical findings from inspecting Apple's iOS 26.5 `arm64` Simulator slices (plus Apple's public iOS 27 catalog), the Cell (4) translator evaluation in [arm64-to-x64-translators-research-20261210.md](arm64-to-x64-translators-research-20261210.md), and why **ARM64-on-ARM64 does not "just work" out of the box** without targeted Darling/adapter work.

## Core Architectural Invariant

Across all four cells, the Stage 4 host-service split stays identical:

- **Host Rust services compile and execute natively for the host CPU (`x86_64` or `aarch64`):** `xsim`, `xsim-simctl`, `xsim-runtime`, `xsim-gpud` (`metal2vulkan`), `xsim-serve`, and `xsim-viewer`. Vulkan rendering, `dma-buf`/`memfd` surface ownership, headless streaming, and desktop presentation always stay native with zero emulation in the GPU/display path.
- **Only the guest Simulator execution backend inside the OCI container changes per cell** (communicating over little-endian Unix sockets + `dma-buf`/`memfd` FDs).

## 2×2 Matrix

| Cell (Host × Guest) | Guest Execution Backend | Host GPU / Display | Status & Primary Path |
| --- | --- | --- | --- |
| **1. `x86_64` Host × `x86_64` Guest** (iOS 26.5) | Native StackFlip Darling + `darlingserver` (`x86_64` OCI runtime) | Native `x86_64` `xsim-gpud` (`metal2vulkan`) + `xsim-serve` / `xsim-viewer` | **v1 Verified / Shipping** |
| **2. `ARM64` Host × `x86_64` Guest** (iOS 26.5) | **`FEX-Emu/FEX`** (`/home/sal/repo/FEX-Emu/FEX`, `MIT`) running the `x86_64` OCI container (`mldr` + Darling + `darlingserver` + iOS 26.5 `x86_64` slices) | Native `aarch64` `xsim-gpud` (`metal2vulkan`) + `xsim-serve` / `xsim-viewer` | **Post-v1; fastest path to ARM64 Linux hosts** (reuses existing `x86_64` container) |
| **3. `ARM64` Host × `ARM64` Guest** (iOS 26.5 `arm64` / ARM64-only iOS 27+) | Native StackFlip Darling `arm64-support` (optional `AFK-surf/xnulinux` `xnu.ko` kernel alternative) | Native `aarch64` `xsim-gpud` (`metal2vulkan`) + `xsim-serve` / `xsim-viewer` | **Post-v1; does NOT just work today** (7 concrete gaps below) |
| **4. `x86_64` Host × `ARM64` Guest** (iOS 26.5 `arm64` / `arm64`-only iOS 27+) | **`x86sim/dynarmic`** (`e3ab5d90`, `0BSD` fork of `azahar-emu/dynarmic@a4660158`) embedded in a Darling `mldr-arm64-jit` runner, with **QEMU v11.1.0 TCG** (`qemu-aarch64`, GPLv2) as instruction oracle & initial bringup lane ([research](arm64-to-x64-translators-research-20261210.md)) | Native `x86_64` `xsim-gpud` (`metal2vulkan`) + `xsim-serve` / `xsim-viewer` | **Post-v1; critical because Apple's public iOS 27.0–27.2 / 27.3 Simulator downloads are `arm64`-only** |

---

## Empirical Findings on Unmodified iOS 26.5 `arm64` Simulator Slices & iOS 27 Catalog

Inspected read-only from `/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot` on 2026-12-10 (`23F77`, DMG SHA-256 `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`; full 13-image, `19,986,963`-row audit in [arm64-to-x64-translators-research-20261210.md](arm64-to-x64-translators-research-20261210.md#ios-265-runtime-evidence)):

1. **Plain `arm64` Mach-O subtype (`CPU_SUBTYPE_ARM64_ALL` / no PAC or BTI observed):**
   - `usr/lib/dyld_sim`, `sbin/launchd_sim`, `usr/lib/system/libsystem_sim_kernel.dylib`, `usr/lib/system/libsystem_sim_pthread.dylib`, `usr/lib/system/libdispatch.dylib`, `usr/lib/libobjc.A.dylib`, and `System/Library/CoreServices/SpringBoard.app/SpringBoard` all carry `CPU_TYPE_ARM64` (`0x0100000c`), `CPU_SUBTYPE_ARM64_ALL` (`0x0`), and `16 KiB` (`16384`) slice alignment.
   - Differential disassembly across 13 images (`llvm-objdump --macho -d --no-show-raw-insn --arch=arm64` comparing `--mcpu=apple-m4` vs `--mcpu=generic`) found **0** `PAC*`, `AUT*`, `XPAC*`, `BLRA*`, `BRA*`, `RETA*`, `BTI`, `FRINT32*`/`FRINT64*`, `SVE`, or `SME` instructions.
2. **Zero raw `svc` syscalls in core Simulator binaries:**
   - `dyld_sim`, `launchd_sim`, and `libsystem_sim_kernel.dylib` contain **0** `svc` instructions; Simulator userland delegates kernel calls through host `libsystem_kernel.dylib` (`Darling`).
3. **Wider ARMv8.1–v8.5 feature footprint across the 13-image scan:**
   - **ARMv8.1 LSE (`46,143` sites):** `CAS*`, `CASP/CASPAL`, `LDADD*`, `LDCLR*`, `LDEOR*`, `LDSET*`, `SWP*` — heavily in `JavaScriptCore` (`42,208`), `QuartzCore` (`2,092`), `libdispatch.dylib` (`671`), `Foundation` (`405`), `CoreFoundation` (`283`), `Metal` (`264`), `UIKitCore` (`137`), `libobjc.A.dylib` (`61`), `dyld_sim` (`15`), `launchd_sim` (`4`), and `SpringBoard` framework (`3`). (`libobjc.A.dylib` also uses `80` `LDXR`, `39` `STXR`, `32` `STLXR`.)
   - **ARMv8.3 RCpc (`2,368` sites):** `LDAPR` and `LDAPRB` (`2,217` in `JavaScriptCore`, `59` in `QuartzCore`, `28` in `libobjc.A.dylib`, `24` in `Metal`, `18` in `UIKitCore`, `9` in `libdispatch.dylib`, `7` in `CoreFoundation`, `3` in `dyld_sim`, `3` in `launchd_sim`).
   - **ARMv8.2 FP16 extension (`830` sites beyond baseline `FCVT*`):** `551` in `JavaScriptCore` and `279` in `QuartzCore` (scalar half arithmetic/compares/conversions plus vector half `FMUL`/`FMLA`/`FADDP`/`FSUB`/`FMINNM`/`FMAXNM`/`FRSQRT*`/`FCM*`).
   - **ARMv8.3 `FJCVTZS` (`463` sites):** all in `JavaScriptCore`.
   - **ARMv8.2 DotProd (`171` `UDOT` sites):** `157` in `JavaScriptCore`, `12` in `UIKitCore`, `2` in `CoreFoundation`.
   - **ARMv8.2 Crypto (`159` `SHA512`/`SHA3` sites):** `144` in `dyld_sim` (`SHA512H/H2/SU0/SU1`), `8` in `JavaScriptCore`, `5` in `UIKitCore`, `1` in `Foundation`, `1` in `Metal` (`EOR3`/`BCAX`).
   - **ARMv8.5 MTE (`14` sites):** `4 IRG`, `9 STG`, `1 LDG` in `dyld_sim` allocator code behind branches (reachability under truthful guest feature discovery must be checked).
4. **Exact `TPIDRRO_EL0` / `TPIDR_EL0` & sysreg usage:**
   - `libsystem_sim_kernel.dylib`, `libsystem_sim_pthread.dylib`, `libsystem_sim_platform.dylib`, `libsystem_c.dylib`, `libsystem_malloc.dylib`, `libdispatch.dylib`, `libobjc.A.dylib`, `CoreFoundation`, `Foundation`, `QuartzCore`, `Metal`, and `SpringBoard` all contain **0** `TPIDRRO_EL0` and **0** `TPIDR_EL0` reads (Simulator dylibs call host Darling `libsystem_pthread` / `libsystem_platform` for TSD).
   - Unmodified `usr/lib/dyld_sim` contains **2** `TPIDRRO_EL0` reads (`0` `TPIDR_EL0` reads): `_os_unfair_lock_assert_owner` (`0x35408`) and `_os_unfair_lock_assert_not_owner` (`0x35434`), called from `lsl::Lock::lock()` (`0x32b9c`) and `0x32bf0`:
     ```asm
     mrs x8, TPIDRRO_EL0
     and x8, x8, #0xfffffffffff8
     ldr w8, [x8, #0x18]
     ```
   - `JavaScriptCore` accesses Apple-specific JIT-permission sysregs `S3_4_C15_C2_7` and `S3_6_C15_C1_5` (`50` times each) alongside `24` `NZCV` reads/writes and `1` `FPSR` read/write.
5. **iOS 27 Simulator Catalog Status:**
   - Apple's public runtime catalog (`index2.dvtdownloadableindex`) lists **only `arm64`** packages for iOS 27.0 (`24A434`), 27.1, 27.2 (`24B8117`), and 27.3 prereleases (no `x86_64` package), and Xcode 27 documents prebuilt Simulator dyld caches plus opt-in `arm64e.x1` device guidance. Per-image Mach-O subtype (`ARM64_ALL` vs `arm64e`), PAuth/BTI, and minimum ISA on iOS 27 remain **unverified** until a local iOS 27 Simulator DMG is acquired and scanned.

---

## Cell (3): ARM64-on-ARM64 — Why It Does Not "Just Work" Yet

### What Is Already Ready

1. **Plain `arm64` Simulator target:** iOS 26.5 Simulator `arm64` slices are `CPU_SUBTYPE_ARM64_ALL` (no `arm64e`/PAC) and delegate syscalls rather than issuing raw `svc`.
2. **Architecture-portable Rust host stack (`/home/sal/dev/stackflip/xsim`):** `xsim-core`, `xsim-simctl`, `xsim-runtime`, `xsim-serve`, `xsim-viewer`, and `xsim-cli` carry no x86_64-only assumptions; `crates/xsim-gpud/src/backend/state.rs:62-76` already gates SSE4.2 CRC32C behind `#[cfg(target_arch = "x86_64")]` with a portable fallback, and `metal2vulkan` already supports `aarch64` Linux (`crates/metal2vulkan-conformance/src/case.rs:769-775`).
3. **Upstream Darling `arm64-support` groundwork:** Local remotes already include `darling` `origin/arm64-support` (`ae67f65e6`) and `darlingserver` `origin/arm64-support` (`9426bfb`) with `TARGET_ARM64`, ARM64 `mldr` loading, ARM64 `commpage.c`, ARM64 `darlingserver` thread-state paths, and VibeDarling TSD/`libpthread` fixes (`bcd2af07a`, `c64a0d7a1`).

### Seven Concrete Blockers Remaining

1. **Darling / `darlingserver` `xsim` forks have not merged `arm64-support`:**
   - `/home/sal/dev/stackflip/darling` branch `xsim` is `64` commits behind `origin/arm64-support` (`57` ahead): `CMakeLists.txt:152-153` lacks `TARGET_ARM64`, `src/startup/mldr/mldr.c:265,480` stops on `#error TODO: aarch64`, and `src/startup/mldr/commpage.c:12,18` hardcodes `<cpuid.h>` and `<i386/cpu_capabilities.h>`.
   - `/home/sal/dev/stackflip/darlingserver` branch `xsim` is `5` commits behind `origin/arm64-support` (`100` ahead) and gates 15+ register/signal paths in `src/thread.cpp` behind `#ifdef __x86_64__`.
2. **Unmodified `dyld_sim` `TPIDRRO_EL0` reads on stock ARM64 Linux:**
   - Stock ARM64 Linux leaves `TPIDRRO_EL0 == 0` in EL0 (using `TPIDR_EL0` for Linux TLS) and `mrs x8, TPIDRRO_EL0` does not trap. When `dyld_sim` enters `lsl::Lock::lock()`/`unlock()`, `ldr w8, [x8, #0x18]` dereferences `0x18` (`SIGSEGV`).
   - Unlike Darling's own recompiled `libpthread` (`bcd2af07a`), `xsim` must not modify Apple's `dyld_sim` on disk. Unprivileged options: a targeted `SIGSEGV` fault handler in `mldr`/host shim that recognizes `[0x18]` dereferences from `dyld_sim`'s `_os_unfair_lock_assert*` stubs, emulates the load against Darling's TSD slot, and advances `PC` by `4` (runs in rootless Podman on stock kernels), or optional kernel support (`TPIDRRO_EL0` `prctl` / `xnulinux` `xnu.ko`).
3. **`x86_64`-only `xsim` adapters and assembly (`/home/sal/dev/stackflip/xsim/adapters/`):**
   - `adapters/kernel/anonymous_vm_forward.S` (81 lines of x86_64 continuation prologues), `adapters/display/metal_host_trampoline.S` (53 lines of x86_64 tail-jump trampolines), `adapters/kernel/kernel_init.c:221` (inline x86_64 `movq _mach_msg@GOTPCREL(%rip), %rax`), plus `#if defined(__x86_64__) || defined(__i386__)` / x86_64 struct assumptions in `anonymous_vm.c:133`, `credentials.c:46`, `xpc_shmem_wire.c:148`, `iosurface_cpu.m:446,647`, `codesign.c:223,299`, `spawnattr.h:7,29`, `pthread_compat.c:21`, `iokit_power_bridge.h:3`, `bootstrap_spawn_interpose.c:1`, and `xsim_mdns_bridge.c:1`.
   - Folding kernel adapters directly into Darling forks (`xsim-plan.html` Post-v1 `P.1` M2) eliminates `anonymous_vm_forward.S` rather than porting assembly trampolines to ARM64.
4. **`x86_64`-hardcoded OCI / adapter / codesign tooling:**
   - `/home/sal/dev/stackflip/xsim/oci/build_adapters.py` (`--target=x86_64-apple-*`, `-arch x86_64`, `CPU_TYPE_X86_64`), `runtime/adhoc_codesign.py`, `runtime/common.py`, `runtime/scan_ios_symbols.py`, and building/pinning a `linux/arm64` OCI image in `pins/oci.toml`.
5. **`4 KiB` vs `16 KiB` host page size:**
   - Apple `arm64` Mach-O slices align to `16 KiB`. `16 KiB` Linux kernels (Asahi/Apple Silicon, default Raspberry Pi 5; see `brackish/docs/runtime.md:5`) match natively; `4 KiB` ARM64 Linux kernels (standard cloud/server Ubuntu/Fedora) can map `16 KiB`-aligned segments, but `_COMM_PAGE_USER_PAGE_SHIFT`, `vm_page_size`, `mach_vm_*`, and `libmalloc` must be qualified against `4 KiB` host pages.
6. **ARM64 Linux signal stack (no red zone) & thread-state ABI:**
   - Linux ARM64 does not preserve Darwin's 128-byte red zone below `sp` on signal delivery (`darling` `bcd2af07a`), and `darlingserver` `ucontext_t`/`arm_thread_state64_t` + StackFlip `xsim/` extensions need full ARM64 qualification.
7. **ARM64 `commpage` pinning:**
   - `_COMM_PAGE64_BASE_ADDRESS` on ARM64 is `0x0000000FFFFFC000ULL` (`darling-xnu/osfmk/arm/cpu_capabilities.h:120`, 36-bit VA — fits both 39-bit and 48-bit ARM64 Linux VA spaces cleanly), still needing `MAP_FIXED_NOREPLACE` hardening matching `darling/src/startup/mldr/commpage.c:57-68`.

---

## Cell (4): ARM64-on-x86_64 via `x86sim/dynarmic` & QEMU Reference Oracle

Full primary-source evaluation across Dynarmic forks and alternative ARM64→x86_64 engines is in [arm64-to-x64-translators-research-20261210.md](arm64-to-x64-translators-research-20261210.md).

- **Local baseline clone:** `/home/sal/repo/azahar-emu/dynarmic` (`master` at `a46601580d5512d324104f985b5f0209dc980ddc`, `0BSD` license). In `azahar-emu/dynarmic` (and Switch forks such as `Eden`/`Suyu`/`yuzu` descendants), LSE (`CAS*`/`CASP`/`LDADD*`/`SWP*`/`LDSET*`/`LDCLR*`) and RCpc (`LDAPR*`) remain commented out in `a64.inc`.
- **Primary candidate to qualify — `x86sim/dynarmic` (`e3ab5d90`, `0BSD`, 82 commits over Azahar `a4660158`):**
  - **Already implements:** ARMv8.1 LSE RMW (`LDADD*`/`LDCLR*`/`LDEOR*`/`LDSET*`/`SWP*`/min/max), `CAS`/`CASP` (`CMPXCHG16B`), ARMv8.3 RCpc `LDAPR`/`B`/`H`, RCpc2 `LDAPUR`/`STLUR`, scalar FP16 arithmetic/compares, and half vector `FMLA` (`7ad774af`, `61ff8067`, `c4832354`), plus a shared translation cache, per-thread TLS slots, cold interpreter tier, and AOT.
  - **Boundary rule:** Qualify only the `0BSD` CPU translator library cleanly separated from the `GPL-3.0-or-later` `x86sim/x86sim` product's in-memory `dyld_sim` text patching (`linux/arm64jit/dyldsim.cpp`), which conflicts with `xsim`'s unmodified-Apple-binary rule. Leave `Unsafe_IgnoreGlobalMonitor` disabled initially because host `xsim-gpud` shares `memfd` memory concurrently.
  - **Why Dynarmic's embedding model fits `xsim`:**
    - `fastmem_pointer = uintptr_t{0}` (`config.h:244`, since v6.7.0) enables a 1:1 shared host/guest virtual address space (`memfd`/`IOSurface` buffers + guest Mach-O pages share VAs without software MMU translation on the fast path).
    - Per-thread `TPIDRRO_EL0` slot injects Darling's host TSD pointer directly into JIT code (solving `dyld_sim`'s `mrs x8, TPIDRRO_EL0` without kernel patches or `SIGSEGV` traps).
    - `CallSVC` (`config.h:122`), `ExclusiveMonitor` (`config.h:142`), `fastmem_exclusive_access` (`config.h:264`), up to `2 GiB` JIT `code_cache_size` on `x86_64` (`config.h:288-290`), and `InvalidateCacheRange` (`a64.h:49`) for WebKit/JSC JIT.
    - Keeps `darlingserver` and `xsim-gpud`/display native `x86_64` while supporting optional HLE thunking of host Darling shims.
- **Remaining measured gaps on `x86sim/dynarmic@e3ab5d90`:**
  1. **`463` `FJCVTZS` sites** in `JavaScriptCore` and missing **vector FP16 forms** (`FMUL`, `FADDP`, `FSUB`, `FMINNM`/`FMAXNM`, vector `FCVTZS`/`SCVTF`/`UCVTF`) used by `QuartzCore` and `JavaScriptCore`.
  2. **Reachability & sysreg/MTE gates:** Verify `dyld_sim`'s `14` MTE instructions (`IRG`/`STG`/`LDG`) and `JavaScriptCore`'s Apple-specific sysregs (`S3_4_C15_C2_7`, `S3_6_C15_C1_5`) under truthful guest feature discovery; add real `PAC*`/`BTI` only if local iOS 27 DMG inspection shows `arm64e` is required.
  3. **Process/thread runner (`mldr-arm64-jit`):** ARM64 Mach-O loading, ARM64 `commpage` (`0x0000000FFFFFC000ULL`), per-Darwin-thread `pthread` + JIT loop, `darlingserver` RPC / thunks, signal & Mach exception delivery, `fork`/`exec`/`pthread_create`, and `sys_icache_invalidate` → `InvalidateCacheRange`.
- **Evaluated alternative engines (see [research report](arm64-to-x64-translators-research-20261210.md#alternative-translators)):**
  - **QEMU v11.1.0 TCG (`qemu-aarch64`, `GPLv2`):** Broadest ISA coverage (LSE/LSE2/LSE128, LRCPC/LRCPC2, PAuth/PAuth2, BTI, FP16, JSCVT, FRINTTS, MTE, SVE/SVE2); best independent **instruction oracle** and **first Cell (4) bringup lane** running Cell (3)'s ARM64 OCI container in a separate tool/container boundary.
  - **`Digitalis` (`DigitalisX64/platform_frameworks_libs_binary_translation`, `Apache-2.0`):** Strongest permissive non-Dynarmic alternative. Open AOSP Berberis publicly supports only RISC-V64→x86_64 (its ARM bridge `libndk_translation` and Intel `libhoudini` are closed-source); `Digitalis` adds an open ARM64 decoder/interpreter/lite JIT covering LSE/`CASP`, `LDAPR`, FP16, `FJCVTZS`, and `FRINTTS`, though its runtime is Android/AOSP-coupled (`TPIDR_EL0` only, no `TPIDRRO_EL0`) and PAC-blind/BTI-NOP.
  - **`ScarletNX` (`scarletnx/ScarletNX`, `GPL-3.0-or-later`, container-only):** C recompiler with x86_64 AOT + lazy JIT, flat memory base, `TPIDRRO_EL0`, LSE/`CASP`/`LDAPR`/`FJCVTZS`/`FRINT32/64`/FP16/PAuth/MTE encodings — viable container-only fallback if Dynarmic's FP16/JSCVT gap proves large.
  - **Unsuitable as primary Cell (4) JIT:** `azahar-emu/dynarmic` & Switch forks (`Eden`/`Suyu`/`yuzu` descendants, missing LSE/`LDAPR`), `Ryujinx ARMeilleure` (`MIT`, missing LSE/`LDAPR`, requires `.NET 10/11`), `Unicorn 2.1.4` (`GPLv2`, lacks process/monitor/signal semantics), `Instrew`/`Rellume` (`LGPL-2.1+`, skips `FJCVTZS` & full LSE), `Remill` (static LLVM lifter only), `Arancini` (x86→ARM64, opposite direction), and `FEX`/`Box64`/`Rosetta 2` (x86→ARM64).

---

## Cell (2): x86_64-on-ARM64 via `FEX-Emu/FEX`

- **Local clone:** `/home/sal/repo/FEX-Emu/FEX` (`main` at `c9e672c3d550fa855c0e07cc218346c2b0e3fbe1`, `MIT` license, blobless partial clone with submodules uninitialized).
- **Role:** Full Linux `x86_64`→`ARM64` userspace emulator (`FEXInterpreter`, `FEXCore`, `LinuxEmulation`, `ThunkLibs`, `binfmt_misc`; requires ARMv8.0-A + `FEAT_FP` + `FEAT_CRC32`).
- **Integration model:** Native `aarch64` host Rust binaries (`xsim`, `xsim-gpud` + `metal2vulkan`, `xsim-serve`, `xsim-viewer`) drive the proven `x86_64` `xsim-runtime` OCI container under `FEXInterpreter`/`binfmt_misc` (keeping `darlingserver` co-emulated inside the container initially so `x86_64` `ucontext`/register/RPC structs match 1:1; only little-endian Unix sockets and `dma-buf`/`memfd` FDs cross to the native `aarch64` host).
- **Verified caveats to qualify:**
  1. **`commpage` & 48-bit host VA:** Darling maps `x86_64` `commpage` at `0x00007fffffe00000` (`darling/src/startup/mldr/commpage.c:57-68`). `FEX` caps guest VA at `min(GetHostVABits(), 47)` (`Source/Tools/FEXInterpreter/ELFCodeLoader.h:457-466`) and allocates stack at `(1ULL << VABits) - FULL_STACK_SIZE`, requiring a `48-bit` VA ARM64 Linux kernel (ruling out `39-bit` VA kernels) and verifying no collision with `Setup48BitAllocatorIfExists` (`FEXInterpreter.cpp:154`).
  2. **`4 KiB` vs `16 KiB` host page size:** `x86_64` guest `4 KiB` mappings on `16 KiB` ARM64 Linux kernels (Apple Silicon Asahi, default Raspberry Pi 5) hit `4 KiB`-on-`16 KiB` page-granularity limits, requiring either a `4 KiB` ARM64 kernel or a microVM (`muvm`/`krun`).
  3. **Signals, TSO & ioctls:** Qualify Darling's `SIGRTMIN` suspension signals, `HalfBarrierTSOEnabled` (`SignalDelegator.h:191`) overhead, `seccomp`, and `PROCMAP_QUERY` ioctl pass-through under FEX.

---

## Recommended Post-v1 Bringup Order

1. **Native `aarch64` host build of Rust crates + Cell (2) `FEX-Emu/FEX`:** Unlocks ARM64 Linux hosts fastest by reusing the verified `x86_64` iOS 26.5 OCI container while keeping Vulkan/`xsim-gpud` native.
2. **Cell (3) Native `ARM64`-on-`ARM64`:** Merge Darling `arm64-support` + Post-v1 `P.1` M2 adapter folding + `dyld_sim` `TPIDRRO_EL0` handling + `linux/arm64` OCI image.
3. **Cell (4) `ARM64`-on-`x86_64` (`x86sim/dynarmic` + QEMU v11.1.0 oracle):** Acquire and scan a local iOS 27 Simulator DMG (`24B8117`/latest) to pin `arm64` vs `arm64e` requirements, qualify `x86sim/dynarmic@e3ab5d90` differentially against QEMU v11.1.0 on LSE/FP16/`FJCVTZS`, close `FJCVTZS`/vector-FP16 gaps, and bring up `qemu-aarch64` alongside `mldr-arm64-jit` (since Apple's public iOS 27 Simulator packages are `arm64`-only).

---

## Cross-Platform Goal & Ecosystem References

- **Cross-platform `xtoolbox` scope:** Unlike Linux-`x86_64`-only simulators (`x86sim/x86sim`), StackFlip preserves `xtoolbox`'s cross-platform contract (`/home/sal/dev/stackflip/xtoolbox/docs/adr/0001-product-scope-hard-boundary-and-simctl-parity.md`): Linux `x86_64` and `aarch64` (across the 2×2 matrix via `xsim`) plus native macOS (`aarch64` and `x86_64`) transparent passthrough to Apple's `xcrun simctl` and Xcode.
- **Read-only ecosystem & parity clones:** See [host-tooling.md](host-tooling.md#ecosystem--parity-references-added-2026-12-11) for `/home/sal/repo/joshuaswarren/omarchy-apple-dev` (`MIT`, Linux iOS toolchain/SDK onboarding & multi-ecosystem builders) and `/home/sal/repo/x86sim/x86sim` (`GPL-3.0-or-later`, strictly clean-room test corpus and developer testing/debugging feature parity checklist — **never** copy code from `x86sim/x86sim` into StackFlip's `MIT OR Apache-2.0` crates, and keep `0BSD` `x86sim/dynarmic` strictly separate).
