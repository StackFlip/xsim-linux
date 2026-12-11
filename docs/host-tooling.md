# Host analysis tooling

Read-only analysis tools installed on the host on 2026-10-25 for reading
Apple binaries and observing our own processes. They never modify, patch or
re-sign an Apple file (CLAUDE.md rule 1). Decompiling the mounted runtime is
ordinary research; cite tool, binary SHA-256 and address in evidence.

Every path below was verified by running the binary on 2026-10-25.
`~/.nix-profile/bin` must be on `PATH` for the Nix-installed tools; the
T3/Claude shell already has it.

## Host mount of the runtime image

The original DMG is
`/media/sal/MacVM/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg`
(path since 2026-10-31; see `docs/PORTING.md` "Runtime container
requirements"). The large cache is `/mnt/DATA/xsim-linux-cache` on the
internal btrfs disk (back there since 2026-11-01 after one day on the
Expansion HDD), with `.cache/large` linking there, so every path below works
without any bind mount. The containers bind it at `/runtime-image.dmg` and mount it
with apfs-fuse at `/ios-mount`. For host-side
analysis mount the same read-only copy as your own user; no `allow_other`,
because `/etc/fuse.conf` does not enable it:

```sh
mkdir -p /mnt/DATA/xsim-linux-cache/host-runtime-mount
.cache/large/apfs-fuse/build/apfs-fuse -o ro \
  /mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg \
  /mnt/DATA/xsim-linux-cache/host-runtime-mount
# unmount: fusermount3 -u /mnt/DATA/xsim-linux-cache/host-runtime-mount
```

RuntimeRoot is then
`host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot`.
The mount does not survive a reboot. `tools/recover_environment.sh` now restores
it idempotently as the invoking user, using `-o ro` without `allow_other`.
It refuses an absent DMG copy or an unreadable/existing writable mount.
For host-only recovery without container changes, run:

```sh
bash tools/recover_host_analysis_mount.sh \
  /mnt/DATA/xsim-linux-cache/apfs-fuse/build/apfs-fuse \
  /mnt/DATA/xsim-linux-cache/runtime26-original-readonly.dmg \
  /mnt/DATA/xsim-linux-cache/host-runtime-mount
```

Coordinators can restore only the host mounts with
`bash tools/recover_environment.sh --host-only`; this mode issues no Docker
commands. Each owner can then run `bash tools/recover_environment.sh --container
NAME` for its own container: `xsim-native`, `xsim-native-aux`, `xsim-bootstrap`,
`xsim-display`, or `xsim-display-aux`. Container selection restricts startup,
mount-view repair and per-container mounts to that owner. No arguments retains
the historical four-container recovery; auxiliary HID is included only when
explicitly selected. Host-only readiness and commands are recorded in
`../.cache/evidence/coordinator-red-suite-20261101-r1/recovery-ready.json`.

The host suite (`python3 -m unittest discover -s tests`) uses host GDB when
available. Container-only namespace, credential-publication and frozen-server
checks require an explicit `XSIM_OBSERVER_TEST_CONTAINER`; the bootstrap-specific
checks require `xsim-bootstrap`. Without that context they report a skip. The
fanotify actor-PID qualification also skips on a host without `CAP_SYS_ADMIN`;
unprivileged fanotify hides actor PIDs. The staged pre-commit qualifier follows the same backend selection and preserves
explicitly selected owners. Its staged host check accepts only the named
unavailable container/capability skips; unknown skips and all-skipped suites
refuse. Direct observer qualification keeps its zero-skip contract. Selecting a
container runs the original
assertions and does not start or repair that container.

Rule 8 validation on 2026-11-01: 2,087 host-suite tests, zero failures/errors,
39 explicit skips. The before run had 85 failures and 22 errors in 2,083 tests.
[Commands, causes and receipts](../.cache/evidence/coordinator-red-suite-20261101-r1/report.md).

Facts verified on 2026-10-26 (evidence:
`.cache/evidence/host-tooling-20261026/report.md`):

- **There is no dyld shared cache in this image.** `dyld_sim` names
  `dyld_sim_shared_cache_x86_64`, but a search of the whole mount finds no
  cache. The bundle ships `Contents/Resources/update_dyld_sim_shared_cache`
  and `dylib-order.txt` instead: CoreSimulator builds the cache on the Mac
  after install, so it is a host-side optimisation, not part of the
  runtime. Our Darling runs load the loose dylibs, which is the same path
  `dyld_sim` takes when no cache exists. Nothing needs extracting from a
  Mac. libxpc,
  libdispatch, CoreFoundation and every other library are loose files under
  `usr/lib/system/` and the frameworks directories. No extraction step is
  needed.
- **Every binary is a universal file** with x86_64 and arm64 slices. Pass
  `--arch x86_64` to ipsw, `-a x86 -b 64` to rizin, and
  `-processor x86:LE:64:default -loader MachoLoader` to Ghidra headless.
  Without it ipsw refuses in a non-interactive shell.
- **`dyld_sim` is `PROJECT:dyld-1378`**, so the dyld clone below matches the
  runtime exactly.
- **The Simulator kernel shim is `libsystem_sim_kernel.dylib`** plus
  `libsystem_sim_kernel_host.dylib`; there is no `libsystem_kernel.dylib` in
  the image. The host-side syscalls those two make are what darlingserver
  answers.

Ghidra projects live in `/mnt/DATA/xsim-linux-cache/ghidra-projects/`
(project `xsim-runtime26`).

## Decompilers and disassemblers

| Tool | Version | Command | Notes |
| --- | --- | --- | --- |
| Ghidra (upstream) | 12.1.4 | `ghidra-analyzeHeadless`, `ghidraRun` (wrappers in `~/.local/bin` that set `JAVA_HOME` to the host JDK 21 and exec `~/.local/opt/ghidra (symlink to ghidra_12.1.4_PUBLIC)`) | Projects under `.cache/large/ghidra-projects/` (project `xsim-runtime26`), scripts under `.cache/large/ghidra-scripts/` (`DecompileAt.java ADDR` prints C for the function containing ADDR). Verified: logd import plus decompile in 32 s. |
| Ghidra (Nix `ghidra-bin`) | removed | | Removed from the Nix profile on 2026-10-26: its `decompile` and `sleigh` binaries segfaulted in the Nix glibc loader on this host, so every decompile failed with "Decompiler process died". Do not reinstall it. Ghidra 12.2 needs JDK 25, which the host lacks. |
| Hopper (official) | 6.6.0 demo | via REA only: `rea decompile FILE ADDR --provider hopper` | Official signed Linux package, installed system-wide with `apt install` from the verified package to `/opt/hopper/` (launcher SHA-256 matches the publisher feed; package, signature and key kept in `~/.local/opt/hopper-pkg/`). REA runs it in demo mode under a private display; demo sessions are 30 minutes, no saving, which REA does not need. Needs the x86_64 slice like Ghidra. Verified: logd decompile in 23 s. |
| Hopper (Nix) | removed | | Removed 2026-10-26; REA rejected it because Nix patches the binary. The official package provides the `hopper` menu entry. |
| IDA Free | 9.3 | `ida` (wrapper in `~/.local/bin` forcing `QT_QPA_PLATFORM=xcb`; install at `/opt/ida-free-9.3`); via REA: `rea decompile FILE ADDR --provider ida` | Bundled Qt crashes in its Wayland decoration loader on this host, hence the X11 wrapper. Free license file lives in `~/.idapro/`. No IDAPython or idalib in the Free edition, so REA talks to the `ida_mcp.so` bridge plugin in `~/.idapro/plugins/` inside a running IDA GUI: open the x86_64 slice in IDA, press Ctrl+Alt+M to start the bridge on port 13337, then call REA. Its cloud decompiler needs network. Best output of the three on logd: it recovered the "BUG IN LIBTRACE" crash string. Verified: 60 s. |
| Binary Ninja Free | 6.0.10601 | `binaryninja` | Shared cache loading needs the cache extracted to a flat directory. |
| rizin | 0.9.1 | `rizin`, `rz-bin -I/-s/-i`, `rz-asm`, `rz-diff` | Scriptable; first choice inside a delegated brief for symbols and xrefs. |

## Mach-O, dyld shared cache and Objective-C metadata

| Tool | Version | Command | Notes |
| --- | --- | --- | --- |
| ipsw (blacktop) | 3.1.736 | `ipsw macho info --arch x86_64 [-d] FILE`, `ipsw macho objc`, `ipsw dyld ...` | Load commands, entitlements, dependencies and ObjC classes of any runtime binary. The `dyld` subcommands are unused here because the image has no shared cache. Parses Apple `.ips` crash logs. |
| ktool (`k2l`) | 2.0.0 | `ktool dump/list/symbols/cs` | class-dump and otool replacement in Python. Lives in the venv below. |
| LIEF | 1.0.0 | `import lief`, `lief.dsc` | Python library for Mach-O and dyld cache parsing; use it in `tools/` inventory scripts. |
| llvm-otool, llvm-objdump, llvm-nm | LLVM 19 | `/usr/lib/llvm-19/bin/` | Already in use across the docs; otool-compatible output. |

Python venv: `/mnt/DATA/xsim-linux-cache/venv` (`.cache/large/venv`), CPython
3.12.3 with system site packages. Activate with
`source /mnt/DATA/xsim-linux-cache/venv/bin/activate.fish` or call
`/mnt/DATA/xsim-linux-cache/venv/bin/python` directly. Installed: `frida`
17.24.3 and `frida-tools` 14.11.0, `k2l` 2.0.0, `lief` 1.0.0. The `ktool`
entry point is in the venv `bin`, not on the global `PATH`.

Frida is installed but expected not to work against Darling-hosted Apple
processes: its Linux injector loads a Linux shared object into a process that
runs Apple's dyld. Do not spend a measured round on it without a recorded
reason.

## Runtime observation of our own processes

| Tool | Version | Command | Notes |
| --- | --- | --- | --- |
| gdb | 17.2 | `gdb`, `gdbserver`, `gcore`, `gstack` | Host copy, so the rule-10 observer tests in `tests/` can run outside the containers. The bootstrap and display containers carry their own gdb. |
| strace | system | `strace` | Already core to evidence capture. |
| ltrace | 0.7.91 | `ltrace` | Library-call tracing of host-side helpers. |
| bpftrace, bcc | 0.20.2 | `bpftrace`, `/usr/sbin/*-bpfcc` | Kernel-side syscall and signal tracing of darlingserver without ptrace-attaching, which matters where attaching an observer changed signal delivery (backboardd SIG35). Needs root. |
| perf | 7.2.6 | `perf` | Sampling where launchd_sim stalls. |
| rr | 5.7.0 | `rr record`, `rr replay` | Deterministic record-and-replay. Needs hardware perf counters, which Docker may not expose; test on the host first. |

## Reference sources

- XNU: `/home/sal/repo/apple-oss-distributions/xnu`, tag `xnu-12377.1.9`.
  See `docs/PORTING.md` "Local XNU source reference". The iOS 26.5-era
  kernel tags on the same repo are `xnu-12377.121.6` and
  `xnu-12377.101.15`; the local clone is the 26.0 tag.
- dyld: `/home/sal/repo/apple-oss-distributions/dyld`, clean clone of
  `https://github.com/apple-oss-distributions/dyld` at tag `dyld-1378`
  (commit `fd8d0c4`, 2026-06-15), the newest tag and the nearest to iOS
  26.5. Read-only like the XNU clone; never pull or modify it. Verified
  on 2026-10-26: the runtime's `dyld_sim` carries
  `@(#)PROGRAM:dyld_sim  PROJECT:dyld-1378`, an exact match. Use it for the shared-cache format, `dyld_sim` start-up, and the
  `__dyld` syscall and `shared_region` contracts the server must answer.
- darling-cocotron: `/home/sal/repo/darlinghq/darling-cocotron`, clean
  clone of `https://github.com/darlinghq/darling-cocotron.git` at
  `d89d7aa0` (2026-10-17). Darling's open-source AppKit, CoreGraphics,
  CoreText and Onyx2D. Reference for how Darling draws to a host surface;
  not a build input, and not a substitute for the Apple frameworks in the
  runtime.
- xtool: `/home/sal/repo/xtool-org/xtool`, clean clone at `aa6ba75`
  (2026-10-20, branch `main`). Cross-platform Xcode replacement that
  builds, signs and installs iOS apps from Linux with SwiftPM. Reference
  for acceptance check 4 (building a real iOS app to open in the Simulator)
  and for how it unpacks Apple SDK tarballs on Linux; not a build input.

### GNUstep references

All three local checkouts below are read-only implementation or tooling
references, rechecked clean on 2026-10-30. Their revisions and inspected source
hashes are recorded in
[the local inventory](../.cache/evidence/coordinator-gnustep-reference-index-20261030/metadata.json).
They are not currently provider build inputs or evidence that an Apple private
API works on Linux.

- **libs-quartzcore:** `/home/sal/repo/gnustep/libs-quartzcore`, `master` at
  `25f73e6a8b152dc7dad1ed076a444e7a058775f1` (2026-09-25).
  Core Animation implementation reference: `Source/CALayer.m`,
  `Source/CARenderer.m`, `Source/CATransaction.m`, public headers under
  `Headers/QuartzCore/`, and the `CAAppKitBridge/` view bridge. Useful for layer
  geometry, transactions, animation timing and future renderer/host integration;
  `Tests/headless/` supplies test-design examples. The README's feature-status
  section is dated 2012, so inspect current source/tests before relying on a
  stated limitation. This does not implement Apple's private compositor,
  IOSurface or Simulator display protocol.
- **libs-base:** `/home/sal/repo/gnustep/libs-base`, `master` at
  `9acebf6e1962aa7a5dccac3ce2a65baf84273b91` (2026-10-28).
  Foundation implementation reference for URL parsing/resource getters,
  `NSFileManager`, bundle/defaults lookup, errors, collections and run loops.
  [The existing source review](gnustep-base-reference-20261028.md) records
  `Source/NSURL.m`, `Source/NSBundle.m` and GNUstep additions with exact
  implementation limits. Volume/file identity getters and file-reference/alias
  stubs do not establish Apple's CSI/VolumeID or cfprefsd contracts. Useful for
  current API comparisons and future Foundation/host-tool behavior.
- **libs-xcode:** `/home/sal/repo/gnustep/libs-xcode`, `master` at
  `b76ebbdb763015b261965ab8ad4fce5d182da98e` (2026-10-26).
  Xcode project/workspace models and build tooling: `XCode/PBXProject.h:38`,
  `XCode/XCWorkspaceParser.m:69`, `Tools/buildtool/ToolDelegate.m:40`,
  `Generators/` (Makefile/CMake/ProjectCenter/ProjectBuilder) and the Ycode IDE.
  Useful for future project ingestion, dependency/build-setting inspection and
  Linux-side app build orchestration. Command-line compatibility options such
  as `-sdk`/`-destination` being accepted do not establish an Apple SDK build
  backend. It supplies no SDK, Simulator service or runtime framework; consult
  implementation/tests rather than old roadmap statements. Library/framework
  and tool/application licenses are distinct as documented in its README.

### SpringBoard and Simulator host references (reviewed 2026-10-30)

These user-supplied local repositories are read-only references for current
measurements and future design. Recheck the pinned source before reuse; neither
static review changes an owner Blocker or supplies acceptance evidence.

- **SpringBoardTS:** `/home/sal/repo/khanhduytran0/SpringBoardTS`, clean `ios18`
  at `34bc62bd41c27da2c5a8bf3bdbc2bb3c12ff2656` (2025-06-10).
  [Source review](../.cache/evidence/coordinator-springboardts-relevance-20261030/report.md).
  `main.m:33` documents an in-process LaunchServices/SpringBoard entry sequence;
  `SBLCSceneDelegate.m:13` exposes the scene binder, root window, reciprocal
  screen scale and bounds. Useful now as display-geometry observation landmarks
  and later for scene/window attachment, LS container/store selectors and
  lifecycle integration. Theos defaults to ARM64/iPhoneOS; its optional Simulator
  metadata path stays ARM64. Assertion/dependency suppression and LS redirects
  are not backend implementations. The fishhook submodule is uninitialized at
  `ab23646149fd8594545668754a1b7ded56a1b9af`. There is no project-wide tracked
  license; individual ElleKit BSD-3-Clause and bundled Substrate GPLv3-or-later
  notices need separate consideration before code reuse.
- **LiveSimBooter:** `/home/sal/repo/khanhduytran0/LiveSimBooter`, clean `main`
  at `3562b77a12b3cc521265fbc9f11e161af5e0eebf`
  (2026-10-29T22:11:52+07:00), no tracked submodules.
  [Source review and exact source pins](../.cache/evidence/coordinator-livesimbooter-relevance-20261030/report.md).
  `Host/DeviceType.m:11` selects primary-display render capabilities;
  `Host/FramebufferServer.m:357` publishes geometry/mode/scale/DPI. Compare those
  contracts with actual original display-transformer inputs. Framebuffer fence,
  stale-generation/dirty-rectangle and Indigo contact/backpressure tests are
  useful for graphics/input validation. `Host/Broker.m:2214` currently selects
  17 extra services; its launchd handshake/endpoints provide boot-sequence
  references, while generated job policy differs from stock. Future references
  include actual LS registration/proxy verification (`Guest/ApplicationRegistration.m:30`),
  compiler-service discovery (`Guest/MetalCompilerRegistration.c:109`), confirmed
  session draining before relaunch (`Host/Broker.m:2383`) and separation of
  compositor/transport/presentation/compiler/GPU execution. It targets ARM64
  Simulator26.0/23A343 on a native iPhone with Xcode/signing and Apple GPU
  frameworks. Darwin syscall forwarding supplies no Linux FULLPATH backend.
  Apple binary patches/re-signing and entitlement/status substitutions conflict
  with this project's constraints and are not adopted. Original code is MIT;
  identified Apple-derived components retain APSL2.0 and separate Apple assets
  are outside those licenses. No dependency between these two repos was found.

### Darwin-on-Linux and Metal-on-Vulkan references (added 2026-12-02; updated 2026-12-03)

All four local checkouts below are read-only clones under `/home/sal/repo/`;
never pull or modify them. `xnulinux`, `brackish`, and `PureDarwin` remain
design/implementation references rather than provider build inputs; on
2026-12-03 the user confirmed `metal2vulkan` + Mesa `lavapipe` for the Metal
host service (still kept as a read-only clone and built out-of-tree into
`/mnt/DATA/xsim-linux-cache/m2v-target`).

- **metal2vulkan:** `/home/sal/repo/steelbrain/metal2vulkan`, clean `master` at
  `d8735b75f08b42544c610bf86999dafd00c3c54d` (2026-12-02), dual-licensed
  GPL-2.0-or-later OR LGPL-3.0-or-later. Rust workspace (`metal2vulkan-air`
  metallib/AIR bitcode frontend, `metal2vulkan` AIR-to-SPIR-V pipeline compiler
  with typed refusals and bounded compile budgets, and `metal2vulkan-runtime`
  implementing the Metal API on Vulkan via `ash`). Confirmed 2026-12-03 for
  `docs/metal-plan.md` Steps 3a–3b and 4; built out-of-tree into
  `/mnt/DATA/xsim-linux-cache/m2v-target` on host Rust `1.100.1`, with Mesa
  `lavapipe` (`1.4.354`, `601` runnable `m2v_cpu_icd` tests passing; `253`
  runtime and `2` air `.ll` fixture failures from host `llvm-as` `19.1.1`) and
  `121/121` Apple `.metallib` function decodes verified
  (`.cache/evidence/metal/20261203-m2v-lavapipe-check-r1/report.md`). GPU
  execution (`Steps 3a–3b`) and QuartzCore Metal compositing (`Step 4`) are not
  built yet.
- **xnulinux:** `/home/sal/repo/AFK-surf/xnulinux`, clean `main` at
  `ecdf8e571222681b34f1846cc4d654159073dece` (2026-12-03), multi-licensed by
  directory (`LICENSES/`; `gpu/xnu-cpu-metal/` and `gpu/xnu-m2v-remote/` are
  GPL-2.0-or-later). Hosts arm64 XNU as a Linux kernel module (`xnu.ko` +
  `fki.ko`), so its kernel architecture differs from our x86_64 userspace
  Darling path, but `gpu/xnu-cpu-metal/src/xnu-m2v-bridge/` (166-function C
  bridge to `metal2vulkan`) and `gpu/xnu-m2v-remote/` (`server.c`, `proto.h`,
  `client.c`, running `libxnu_m2v.so` on Linux x86_64 Vulkan) provide a working
  reference for remote/host Metal-to-Vulkan replay and buffer/texture sync.
- **brackish:** `/home/sal/repo/LilithSemi/brackish`, clean `main` at
  `6172e63282db4d47549fc486fba0ae9d7b8a0f13` (2026-12-01), Apache-2.0. Zig
  runtime for Darwin userland on Linux (AArch64 and x86_64) with Mach-O loading,
  commpage/startup stack setup, Wayland virtual desktop (`src/desktop.zig`,
  `docs/wayland.md`), PipeWire-to-CoreAudio, Asahi/lavapipe GPU passthrough
  (`docs/graphics.md`), and Nix-built Darwin derivations. Useful reference for
  clean unprivileged Darwin startup, Wayland/desktop presentation, audio
  bridging, and Nix packaging.
- **PureDarwin:** `/home/sal/repo/PureDarwin/PureDarwin`, clean `main` at
  `5d15668e65d0f3acf5dcd0cad5492a7a1a525505` (2026-12-01), multi-licensed
  (`LICENSES/`, `NOTICE`). Open-source Darwin userland, Cocoa frameworks,
  Wayland desktop (`Argon`), and Nix flakes (`flake.nix`, `build.nix`,
  `image.nix`) for x86_64 and arm64. Useful reference for open-source Darwin
  userland components and Nix-based image assembly.

### Cross-architecture translation references (added 2026-12-10)

Both local checkouts below are read-only clones under `/home/sal/repo/` for the
Post-v1 Cross-Arch 2×2 Matrix ([cross-arch-matrix.md](cross-arch-matrix.md));
never pull or modify them, and neither is a v1 build input:

- **dynarmic:** `/home/sal/repo/azahar-emu/dynarmic`, clean `master` at
  `a46601580d5512d324104f985b5f0209dc980ddc` (2026-09-26), `0BSD` license.
  C++20 embeddable AArch64→x86_64 dynamic recompiler library
  (`Dynarmic::A64::Jit`, `UserConfig::fastmem_pointer = nullptr`,
  `UserConfig::tpidrro_el0`) targeted for Cell (4) (`ARM64` guest on `x86_64`
  host via a Darling `mldr-arm64-jit` runner, keeping `darlingserver` and
  `xsim-gpud`/display native). Verified gap in
  `src/dynarmic/frontend/A64/decoder/a64.inc`: ARMv8.1-A LSE atomics
  (`CAS*`/`CASP`/`LDADD*`/`LDCLR*`/`LDEOR*`/`LDSET*`/`SWP*`, lines 185–188,
  242–270) and ARMv8.3-A `LDAPR*` (lines 251, 261, 271) are currently
  commented out and required by iOS 26.5 Simulator `arm64` slices; `PAC*`/`BTI`
  (lines 66–76, 125–128, 312–326) are not required for iOS 26.5
  `CPU_SUBTYPE_ARM64_ALL` slices but would be needed if iOS 27+ moves Simulator
  to `arm64e`.
- **FEX:** `/home/sal/repo/FEX-Emu/FEX`, clean `main` at
  `c9e672c3d550fa855c0e07cc218346c2b0e3fbe1` (2026-12-10, blobless partial
  clone with submodules uninitialized), `MIT` license. Full Linux
  `x86_64`→`ARM64` userspace emulator (`FEXInterpreter`, `FEXCore`,
  `LinuxEmulation`, `ThunkLibs`, `binfmt_misc`) targeted for Cell (2) (`x86_64`
  iOS 26.5 OCI guest container running on an `ARM64` Linux host alongside
  native `aarch64` `xsim-gpud`/display). Key caveats to qualify: `commpage`
  (`0x00007fffffe00000`) requires a 48-bit host VA ARM64 kernel
  (`ELFCodeLoader.h:457-466`), and `4 KiB` guest vs `16 KiB` host page kernels
  (e.g. Apple Silicon Asahi / RPi 5) require a `4 KiB` kernel or microVM.

### Ecosystem & parity references (added 2026-12-11)

Both local checkouts below are read-only clones under `/home/sal/repo/`; never
pull or modify them, and neither is a build input:

- **omarchy-apple-dev:** `/home/sal/repo/joshuaswarren/omarchy-apple-dev`, clean
  `main` at `acc1ece48ca05a67d2e185b0114cce2d060056f4` (`v0.4.10`, 2026-12-08),
  `MIT` license. Linux iOS build/deploy workflow targeting Apple Silicon
  (Omarchy/Arch) and `x86_64` (Ubuntu/Fedora/NixOS) via Swift 6.4, `xtool`,
  `pymobiledevice3`, LLDB over USB/Tailnet (`docs/OVER-TAILNET.md`), TestFlight
  upload, multi-ecosystem adapters (`cocoapods/`, `carthage/`, `bazel/`,
  `flutter/`, `kmp/`, `dotnet/`, `rust/`, `swiftbuild/`, `fastlane/`),
  experimental `no-xcode` link-stub mode (`sdk-free/`, `docs/TEST-MATRIX.md`),
  distro notes (`docs/DISTROS.md`), crash symbolication
  (`docs/CRASH-SYMBOLICATION.md`), and early simulation/UI research
  (`docs/IOS-SIMULATION-LINUX.md`, `simview/`). Useful reference for
  `xtoolbox` and `xdev` toolchain/SDK onboarding and ecosystem coverage.
- **x86sim (reference-only — `GPL-3.0-or-later`, do NOT copy code):**
  `/home/sal/repo/x86sim/x86sim`, clean `main` at
  `ba474554a7bdbe87d788752833b9d2800c439fdd` (`Merge pull request #266 from
  x86sim/pause-resume`, 2026-12-10), `GPL-3.0-or-later` (submodules
  `external/darling`, `external/metal2vulkan`, `external/dynarmic` left
  uninitialized; note that `x86sim/dynarmic` is a separate `0BSD` repo tracked
  in [arm64-to-x64-translators-research-20261210.md](arm64-to-x64-translators-research-20261210.md)).
  - **License & clean-room rule:** Never copy code from `x86sim/x86sim` into
    StackFlip's `MIT OR Apache-2.0` crates (`xtoolbox`, `xdev`, `xsim-core`,
    `xsim-simctl`, `xsim-runtime`, `xsim-serve`, `xsim-viewer`, `xsim-cli`) or
    adopt its in-memory Apple `dyld_sim` text patching (which conflicts with
    `xsim` Hard Rule 1).
  - **Allowed reference scope (test corpus & feature parity checklist):** Use
    only as a clean-room test and capability benchmark so StackFlip's own
    implementations and test suites match or exceed parity:
    - *Parity & test suites:* `docs/PARITY.md` (iOS/iPadOS/tvOS/watchOS/visionOS
      27.x vs Apple's Simulator on a Mac mini), `tests/apps/` (`sdkcov`,
      `XCTestDemo`, `MetalDemo`, `SpriteDemo`, `AudioDemo`, `SwiftUIDemo`,
      `HelloUIKit`, `flutter_demo`, `x86a11ybad`, `x86webinspect`, `x86wcpair`,
      `x86dyldfail`, `x86net`/`x86netcap`, `x86forms`/`x86input`/`x86perm`/
      `x86signin`/`x86games`/`x86unity`), `tests/web/webcov` (`261` Safari
      checks), `tests/dev/*_e2e.py` (toolchain matrix), `tests/xctest-parity/`,
      `tests/lldb/`, `tests/profile/`, and `tests/cli/test_simctl_gaps.py`.
    - *Developer testing & debugging feature checklist:* `docs/TESTING.md`
      (`XCTest`/`XCUITest`, `.xctestrun`, `libXCTestBundleInject`,
      `testmanagerd`, JUnit XML, `--coverage`, `.xcresult`, Swift Testing),
      `docs/DEBUGGING.md` (LLDB over GDB remote stub / `lldb-dap`, Swift
      `frame variable`/`po`/`expression`, CPU Time Profiler via
      `perf_event_open`, WebKit `webinspectord`/Web Inspector, Accessibility
      Inspector & audit), `docs/AGENT-TOOLS.md`, and `docs/CI.md`.
  - **Cross-platform scope difference:** `x86sim/x86sim` targets Linux `x86-64`
    only (`AppImage`); StackFlip retains `xtoolbox`'s cross-platform goal
    (`/home/sal/dev/stackflip/xtoolbox/docs/adr/0001-product-scope-hard-boundary-and-simctl-parity.md`:
    Linux `x86_64` and `aarch64` via `xsim` + native macOS `aarch64`/`x86_64`
    transparent passthrough to Apple `xcrun simctl` / Xcode).

## REA (MCP front end for the decompilers)

`rea` 6.8.0 (`~/.bun/bin/rea`, `https://github.com/morluto/rea`) is
registered as an MCP server for Claude Code, Codex and OpenCode, with the
`reverse-engineer-anything` skill installed. Each registration carries
`GHIDRA_INSTALL_DIR=/opt/ghidra_12.1.4_PUBLIC` and
`HOPPER_LAUNCHER_PATH=/opt/hopper/bin/Hopper`;
without them REA reports no decompiler. `rea doctor` and `rea capabilities`
and `REA_IDA_MCP_CONFIG=~/.config/rea/ida-mcp.json`; without them REA
reports no decompiler. `rea doctor` and `rea capabilities` show the
current state. Pick the engine with `--provider ghidra`, `--provider
hopper` or `--provider ida`. Ghidra and Hopper run headless on demand; IDA
needs its GUI open on the file with the bridge started (see the table). On
logd, Hopper kept the full `mach_vm_map` argument list that Ghidra lost,
and IDA additionally recovered the crash string.

REA's Ghidra provider rejects universal Mach-O files. Give it the x86_64
slice, extracted unmodified into the read-only analysis directory
`/mnt/DATA/xsim-linux-cache/thin-x86_64/`:

```sh
ipsw macho lipo --arch x86_64 --output /mnt/DATA/xsim-linux-cache/thin-x86_64 \
  "$RUNTIMEROOT/usr/libexec/logd"
chmod 444 /mnt/DATA/xsim-linux-cache/thin-x86_64/logd
rea decompile /mnt/DATA/xsim-linux-cache/thin-x86_64/logd 0x1000103c6 --provider ghidra
```

A slice is a byte-identical analysis copy, never an overlay or prefix input
(rule 1). Record the slice SHA-256 alongside the original file's in
evidence. Verified 2026-10-26: logd slice decompiled in 32 s, output
identical to the direct Ghidra run.
