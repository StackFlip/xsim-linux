# Host analysis tooling

Read-only analysis tools installed on the host on 2026-10-25 for reading
Apple binaries and observing our own processes. They never modify, patch or
re-sign an Apple file (CLAUDE.md rule 1). Decompiling the mounted runtime is
ordinary research; cite tool, binary SHA-256 and address in evidence.

Every path below was verified by running the binary on 2026-10-25.
`~/.nix-profile/bin` must be on `PATH` for the Nix-installed tools; the
T3/Claude shell already has it.

## Decompilers and disassemblers

| Tool | Version | Command | Notes |
| --- | --- | --- | --- |
| Ghidra | 12.1.4 | `ghidra` (GUI), `ghidra-analyzeHeadless` | JDK 21 bundled by Nix. Keep Ghidra projects under `.cache/large/ghidra/`, never on the root disk. Has Mach-O and dyld shared cache loaders. |
| Hopper | 5.19.4 | `hopper` | Evaluation build, time-limited sessions until licensed. Best Objective-C awareness. |
| IDA Free | 9.3 | `ida` | Free edition; cloud decompiler for x86_64. Dyld cache loading in the Free edition is unverified. |
| Binary Ninja Free | 6.0.10601 | `binaryninja` | Shared cache loading needs the cache extracted to a flat directory. |
| rizin | 0.9.1 | `rizin`, `rz-bin -I/-s/-i`, `rz-asm`, `rz-diff` | Scriptable; first choice inside a delegated brief for symbols and xrefs. |

## Mach-O, dyld shared cache and Objective-C metadata

| Tool | Version | Command | Notes |
| --- | --- | --- | --- |
| ipsw (blacktop) | 3.1.736 | `ipsw dyld info/extract/symaddr/objc`, `ipsw macho info` | Extracts single dylibs from the Simulator's `dyld_sim_shared_cache_x86_64`; dumps load commands, entitlements, ObjC classes. Parses Apple `.ips` crash logs. |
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
  26.5. Read-only like the XNU clone; never pull or modify it. The match
  to the runtime is unverified until someone reads the version string in
  the runtime's `dyld_sim` with `strings dyld_sim | grep -m1 'dyld-'`.
  Use it for the shared-cache format, `dyld_sim` start-up, and the
  `__dyld` syscall and `shared_region` contracts the server must answer.
- darling-cocotron: `/home/sal/repo/darlinghq/darling-cocotron`, clean
  clone of `https://github.com/darlinghq/darling-cocotron.git` at
  `d89d7aa0` (2026-10-17). Darling's open-source AppKit, CoreGraphics,
  CoreText and Onyx2D. Reference for how Darling draws to a host surface;
  not a build input, and not a substitute for the Apple frameworks in the
  runtime.
- gnustep libs-quartzcore: `/home/sal/repo/gnustep/libs-quartzcore`, clean
  clone at `25f73e6` (2026-09-25, branch `master`). GNUstep's open-source
  Core Animation (CALayer, CARenderer, CAAppKitBridge). Reference for the
  display owner's CA software renderer and layer-tree semantics; not a
  build input.
- xtool: `/home/sal/repo/xtool-org/xtool`, clean clone at `aa6ba75`
  (2026-10-20, branch `main`). Cross-platform Xcode replacement that
  builds, signs and installs iOS apps from Linux with SwiftPM. Reference
  for acceptance check 4 (building a real iOS app to open in the Simulator)
  and for how it unpacks Apple SDK tarballs on Linux; not a build input.

## Not installed yet

- REA (`rea-agents`, `https://github.com/morluto/rea`): MCP wrapper over
  Ghidra, Hopper and IDA so delegated agents can request pseudocode with
  evidence attached. Planned for 2026-10-26. Adds nothing without the
  decompilers above.
