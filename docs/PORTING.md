# Direct Linux Simulator port

The goal is a real Apple iOS Simulator runtime executing as Linux processes,
with its screen and input connected to a Linux GUI. The user accepts any actual
Apple Simulator version and prefers Qt or Rust for the display bridge. A macOS
VM and a drawn imitation of the iOS screen do not satisfy the goal.

## Verified state on 2026-10-12

The Intel host can read the supplied Xcode 26.6 and iOS 26.5 universal archives.
Xcode 27's supplied host executables have no Intel slice. The working path uses
Darling's Mach-O loader and userspace Mach kernel, with the original Apple
runtime mounted read-only through APFS FUSE.

| Step | Evidence | What it proves |
| --- | --- | --- |
| Archive access | `tools/extract_xcode.py`, archive tests, `.cache/large/xcode26` | Selective extraction with packed-content checksum validation and hard-link handling. |
| Darwin process execution | `.cache/evidence/darling-shell.json` | Darling runs a real Darwin command-line process on Linux. |
| dyld_sim handoff | `.cache/evidence/ios26-truncate-signature-adapter.json` | Apple's dyld_sim advances past file-signature registration and starts loading actual iOS libraries. |
| Event-link server initialization | `native/patches/darlingserver-eventlink-init.patch`, `.cache/evidence/eventlink-lifecycle.txt` | Valid creation no longer crashes the server. Create, associate, disassociate and destroy return their expected kernel results. |
| Event-link signal/wait | `native/patches/darlingserver-eventlink-traps.patch`, `.cache/evidence/eventlink-lifecycle-traps-v3.txt` | The private MIG transport runs the real XNU operations. Signal and wait succeed with an observed count of 1, followed by port cleanup. |
| Isolated kernel-server rebuild | `.cache/large/native-server-rebuild/build-provenance.json`, `.cache/evidence/native-server-reproduction.log` | The recorded patch builds against the pinned official sources in an independent Linux builder container. |

No SpringBoard screen or iOS application has rendered. A passing command-line
probe or a compiled display bridge is insufficient evidence of a Simulator boot.

The signature adapter validates SHA-256 page integrity and the covered range.
It does not implement Apple's certificate trust policy. Its patcher checks the
original Darling x86_64 loader prologue and writes a separate binary. The Apple
runtime files remain unchanged.

## Current blockers and ownership

The current iOS library probe stops at the missing `_mach_msg2_internal` export.
The native kernel work owns the Mach client exports, server changes and live
`xsim-native` container. The signal/wait probe now passes. Apple's dyld_sim needs
an iOS Simulator library;
Darling's host dyld needs a macOS library. Separate builds and the overlay at
`/mnt/DATA/xsim-linux-cache/ios26-native-overlay` now let the actual loader pass
the event-link exports. The initial static host-kernel inventory finds three
further strong-import gaps, detailed in
[runtime-abi-inventory.md](runtime-abi-inventory.md).

The native display work owns runtime bootstrap, framework and graphics
dependencies, and the display/input bridge. Host CoreSimulator also requires
OSLog and Swift Foundation exports absent from the installed Darling userland.
That is evidence against assuming the extracted host Simulator app can launch
before these interfaces are implemented.

The reproduction work owns this document, README, source preparation, build
containers and their checks. It uses separate source and build directories and
does not replace the live kernel server. Keep the active runtime and its prefix
under one owner during experiments; do not share a live prefix across containers.

## Rebuild the patched kernel server

`tools/prepare_native_server.py` pins Darling's parent release and the two
component commits that release uses. It retrieves only the required parent
support files, keeps the upstream license, and verifies their SHA-256 hashes.
It refuses a different commit or extra local source changes. Repeated runs
accept the recorded initialization and trap patches and preserve unrelated
modifications by failing.

```bash
docker build -f runtime/NativeBuild.Dockerfile \
  -t xsim-native-builder:24.04 .

python3 tools/prepare_native_server.py
python3 tools/prepare_native_server.py --verify-only --build

python3 -m unittest discover -s tests -v
```

The default source directory is `.cache/large/native-server-sources`; the
default output is `.cache/large/native-server-rebuild/server/darlingserver`.
`--source-root`, `--build-dir` and `--jobs` override those choices. Building uses
two temporary Linux containers with the sources mounted read-only. It neither
installs a binary nor starts or stops Darling. The output provenance records the
source and patch hashes, builder image ID, package versions, wrapper hashes and
output hash. The source pins are exact; the output is not promised to be bitwise
identical across compiler updates or different debug paths.

The build cleans its own output before compiling because the pinned upstream
MIG commands omit `.defs` inputs from their dependency lists. This regenerates
the private event-link protocol after a patch changes its definition.

| Component | Pinned commit |
| --- | --- |
| Darling parent release | `e947f0d5a3c6bba27e3631d9bf0da2a9840e6894` |
| darlingserver | `89751e64bc6c2082f7725061824ee0e33395b0de` |
| bootstrap_cmds | `0f300a7a04bb1174a3b7db58b57d738aadc14e13` |

The official packaged loader stays the baseline. Apply
`tools/patch_darling_dyld.py` to a separate copy, stop the target Darling instance
before replacing its loader or server, and use a fresh isolated prefix afterward.
The experimental kernel export adapter has its own patcher and provenance.

## Runtime container requirements

Build `runtime/Dockerfile` with the official 20260608 release's Debian package
directory as the Docker context. It includes `fuse3` and `libfuse3-3`. The Linux
container needs `/dev/fuse`, `SYS_ADMIN` for Darling's namespaces and mounts,
and `SYS_PTRACE` for debugger experiments. The current experiments disable the
container's seccomp and AppArmor profiles. These privileges belong to the Linux
compatibility container, which contains no macOS installation.

Bind the repository at `/workspace`, the cache at its absolute host path, and
the original iOS DMG read-only at `/runtime-image.dmg`. Mount APFS inside the
container at `/ios-mount` as the same UID that runs Darling. A host FUSE mount
does not automatically work as a Docker bind source for another UID.

The working APFS reader uses `sgan81/apfs-fuse` commit
`66b86bd525e8cb90f9012543be89b1f092b75cf3`, with its LZFSE submodule at
`e634ca58b4821d9f3d560cdc6df5dec02ffc93fd`. Its CMake build requires FUSE 3,
zlib and bzip2 development headers. Run its read-only mount again after a
container restart. The resulting Darwin runtime path is:

```text
/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot
```

`tools/native_probe.py` requires an explicit `--prefix` or
`XSIM_DARLING_PREFIX`; stale prefix names are not baked into the tool. It records
the actual command, exit code, output and elapsed time under `.cache/evidence`.
It always treats GUI completion as unproven.

## Acceptance evidence still needed

1. Apple's simulator processes load and initialize through the Linux
   compatibility layer with the required Mach, syscall and library behavior.
   Capture command lines, process identities and logs that distinguish genuine
   Apple runtime execution from host test programs.
2. Runtime bootstrap starts the services required by SpringBoard and an iOS
   application. Verify their lifecycle, startup failures and clean shutdown.
3. The actual rendered iOS screen appears in a Linux GUI. Capture the window,
   its originating simulator process and the graphics transfer path.
4. Pointer or touch input changes that iOS screen. Open an actual iOS app,
   interact with it and record the result. Confirm that rendering continues
   and that another launch succeeds after shutdown.

Keep the full goal active until these checks pass. Loader, kernel and display
unit tests verify their own scope; they do not replace these runtime checks.
Preserve the supplied archives and the stopped VM experiment artifacts. The
native work does not resume VM downloads or builds.
