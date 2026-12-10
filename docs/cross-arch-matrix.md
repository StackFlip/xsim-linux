# Cross-Arch 2×2 Matrix (Post-v1 Architecture & Readiness)

Status: **Post-v1 design note (2026-12-10)**. Clean-product `xsim` v1 targets `x86_64` Linux hosting unmodified iOS 26.5 `x86_64` Simulator slices. This note documents the full 4-cell **Host Linux Arch × Guest iOS Simulator Slice Arch** matrix, the local read-only translation clones (`azahar-emu/dynarmic` and `FEX-Emu/FEX`), empirical findings from inspecting Apple's iOS 26.5 `arm64` Simulator slices, and why **ARM64-on-ARM64 does not "just work" out of the box** without targeted Darling/adapter work.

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
| **4. `x86_64` Host × `ARM64` Guest** (iOS 26.5 `arm64` / ARM64-only iOS 27+) | **`azahar-emu/dynarmic`** (`/home/sal/repo/azahar-emu/dynarmic`, `0BSD`) embedded in a Darling `mldr-arm64-jit` runner (`qemu-aarch64` as bringup oracle) | Native `x86_64` `xsim-gpud` (`metal2vulkan`) + `xsim-serve` / `xsim-viewer` | **Post-v1; critical before Apple drops `x86_64` Simulator slices** |

---

## Empirical Findings on Unmodified iOS 26.5 `arm64` Simulator Slices

Inspected read-only from `/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot` on 2026-12-10:

1. **Plain `arm64` (NOT `arm64e` / no PAC or BTI):**
   - `usr/lib/dyld_sim`, `sbin/launchd_sim`, `usr/lib/system/libsystem_sim_kernel.dylib`, `usr/lib/system/libsystem_sim_pthread.dylib`, `usr/lib/system/libdispatch.dylib`, `usr/lib/libobjc.A.dylib`, and `System/Library/CoreServices/SpringBoard.app/SpringBoard` all carry `CPU_TYPE_ARM64` (`0x0100000c`), `CPU_SUBTYPE_ARM64_ALL` (`0x0`), and `16 KiB` (`16384`) slice alignment.
   - Disassembly (`llvm-objdump --macho -d --arch=arm64 --mcpu=apple-m4`) found **0** `PAC*`, `AUT*`, `XPAC*`, `BLRA*`, `BRA*`, `RETA*`, or `BTI` instructions across `dyld_sim`, `launchd_sim`, `libsystem_sim_kernel.dylib`, `libsystem_sim_pthread.dylib`, `libdispatch.dylib`, `libobjc.A.dylib`, `CoreFoundation`, and `SpringBoard`.
2. **Zero raw `svc` syscalls in core Simulator binaries:**
   - `dyld_sim`, `launchd_sim`, and `libsystem_sim_kernel.dylib` contain **0** `svc` instructions; Simulator userland delegates kernel calls through host `libsystem_kernel.dylib` (`Darling`).
3. **Heavy ARMv8.1-A LSE atomics and ARMv8.3-A `LDAPR` (`FEAT_LRCPC`):**
   - `libdispatch.dylib`: `240 ldadd`, `98 cas`, `77 ldaddl`, `55 casl`, `52 casa`, `47 swpl`, `25 ldclr`, `21 swp`, `20 ldset`, `11 ldeora`, `7 ldadda`, `3 ldsetl`, `3 ldclrl`, `2 ldsetb`, `2 casb`, `2 casal`, `1 swpa`, `1 ldxr`, `1 ldeorl`, `1 ldclrb`, `1 casp`, `1 caslh`, `1 cash`.
   - `CoreFoundation`: `216 casal`, `39 ldadd`, `16 ldaddal`, `6 ldapr`, `3 swpalb`, `3 swpal`, `3 ldsetalb`, `2 cas`, `1 ldclralb`, `1 ldaprb`.
   - `libobjc.A.dylib`: `28 ldapr`, `18 cas`, `13 ldseth`, `11 casl`, `9 casal`, `4 ldclrh`, `3 ldaddal`, `2 ldset`, `1 ldclr` (plus LL/SC `80 ldxr`, `39 stxr`, `32 stlxr`).
   - `dyld_sim`: `8 ldadd`, `6 ldset`, `3 ldapr`, `1 ldaddal`.
4. **Exact `TPIDRRO_EL0` / `TPIDR_EL0` usage:**
   - `libsystem_sim_kernel.dylib`, `libsystem_sim_pthread.dylib`, `libsystem_sim_platform.dylib`, `libsystem_c.dylib`, `libsystem_malloc.dylib`, `libdispatch.dylib`, `libobjc.A.dylib`, `CoreFoundation`, `Foundation`, `QuartzCore`, `Metal`, and `SpringBoard` all contain **0** `TPIDRRO_EL0` and **0** `TPIDR_EL0` reads (Simulator dylibs call host Darling `libsystem_pthread` / `libsystem_platform` for TSD).
   - Unmodified `usr/lib/dyld_sim` contains **2** `TPIDRRO_EL0` reads (`0` `TPIDR_EL0` reads): `_os_unfair_lock_assert_owner` (`0x35408`) and `_os_unfair_lock_assert_not_owner` (`0x35434`), called from `lsl::Lock::lock()` (`0x32b9c`) and `0x32bf0`:
     ```asm
     mrs x8, TPIDRRO_EL0
     and x8, x8, #0xfffffffffff8
     ldr w8, [x8, #0x18]
     ```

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

## Cell (4): ARM64-on-x86_64 via `azahar-emu/dynarmic`

- **Local clone:** `/home/sal/repo/azahar-emu/dynarmic` (`master` at `a46601580d5512d324104f985b5f0209dc980ddc`, `0BSD` license — compatible with both `MIT OR Apache-2.0` and `GPL-3.0`).
- **Role:** `dynarmic` is an embeddable C++20 AArch64→x86_64 **JIT library** (`Dynarmic::A64::Jit` in `src/dynarmic/interface/A64/a64.h:21`, `UserConfig`/`UserCallbacks` in `config.h:84-294`), not a standalone Linux process emulator. We embed it inside a Darling ARM64-on-x86_64 JIT runner (`mldr-arm64-jit`), using `qemu-aarch64` running Cell (3)'s ARM64 OCI container as a bringup oracle.
- **Why it fits `xsim` cleanly:**
  - `fastmem_pointer = 0` (`nullptr`, supported since v6.7.0, `README.md:46-48`, `config.h:244`) supports a 1:1 shared host/guest virtual address space so host `memfd`/`IOSurface` buffers and guest Mach-O pages share addresses with zero MMU translation on the fast path.
  - `UserConfig::tpidrro_el0` (`config.h:197`) injects Darling's host TSD pointer directly into JIT code, solving `dyld_sim`'s `mrs x8, TPIDRRO_EL0` without kernel patches or `SIGSEGV` traps.
  - Provides `CallSVC` (`config.h:122`), `ExclusiveMonitor` (`config.h:142`), `fastmem_exclusive_access` (`config.h:264`), up to `2 GiB` JIT `code_cache_size` on `x86_64` (`config.h:288-290`), and `InvalidateCacheRange` (`a64.h:49`) for WebKit/JSC JIT.
  - Keeps `darlingserver` and `xsim-gpud`/display native `x86_64` and enables optional HLE thunking of host Darling shims.
- **Verified gaps to close before booting iOS 26.5+ `arm64`:**
  1. **ARMv8.1-A LSE & ARMv8.3-A `LDAPR` missing in `a64.inc`:** `src/dynarmic/frontend/A64/decoder/a64.inc` currently comments out `CAS*`/`CASP` (`lines 185-188`), `LDADD*`/`LDCLR*`/`LDEOR*`/`LDSET*`/`SWP*` (`lines 242-270`), and `LDAPR*` (`lines 251, 261, 271`), which are pervasive in iOS 26.5 `arm64` slices (`libdispatch`, `CoreFoundation`, `libobjc.A`, `dyld_sim`). Under `fastmem` on `x86_64`, LSE atomics lower to `LOCK CMPXCHG`/`LOCK XADD`/`XCHG` and `LDAPR*` lowers to ordinary `x86_64` TSO loads. Extend `scan_ios_symbols.py` with an ARM64 opcode scan across all Simulator binaries to catch any other ARMv8.2+ instructions (`FJCVTZS`, `FRINT32*`/`FRINT64*`, FP16) up front. `PAC*`/`BTI` (`a64.inc:66-76,125-128,312-326`) are not needed for iOS 26.5 `CPU_SUBTYPE_ARM64_ALL` slices, but will be needed if iOS 27+ moves Simulator to `arm64e`.
  2. **Process/thread runner (`mldr-arm64-jit`):** Needs ARM64 Mach-O loading, per-Darwin-thread Linux `pthread` + `Dynarmic::A64::Jit` loop, `darlingserver` RPC / thunking, signal & Mach exception delivery, `fork`/`exec`/`pthread_create`, and `sys_icache_invalidate` → `InvalidateCacheRange`.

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
3. **Cell (4) `ARM64`-on-`x86_64` (`azahar-emu/dynarmic`):** Implement `dynarmic` LSE/`LDAPR` decoding + `mldr-arm64-jit` (verified against `qemu-aarch64` on Cell (3)) before Apple ships ARM64-only Simulator runtimes (iOS 27+).
