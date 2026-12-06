# xsim-linux

An experimental port of Apple's iOS Simulator runtime to Linux. Apple's own
simulator processes (iOS 26.5, Intel x86_64) run directly as Linux processes
through Darling and a patched darlingserver. SpringBoard's screen is shown in a
Linux Qt window, and pointer input flows back. There is no macOS VM and no drawn
imitation of the iOS screen. Apple's files are never modified.

## Status (2026-11-10)

All four acceptance checks in [the porting record](docs/PORTING.md) are marked
passed. They are coordinator decisions, not an independent sign-off:

1. **Original processes run on Linux.** 70 lifetimes of original launchd_sim,
   SpringBoard, backboardd, lsd, Preferences and the rest are recorded with
   command lines and image SHA-256s read from the read-only runtime image
   ([evidence](.cache/evidence/acceptance-checks-1-2-20261110/report.md)).
2. **Services start and shut down cleanly.** Startup and startup failures are
   recorded. At shutdown every service exits at once, with no launchd timeout
   fallback.
3. **The real iOS screen appears in a Linux GUI.** Original SpringBoard's home
   screen reaches the Qt window through CA commit, a software renderer,
   IOSurface and SFB (2026-11-09).
4. **Input drives a real app.** A Qt tap opens Apple's Settings app; a tap on
   General shows the General page; after a shutdown, a second boot from saved
   data opens Settings again
   ([evidence](.cache/evidence/display-settings-progress-20261110-r28/report.md)).

What this is not yet:

- The Qt window runs on the display container's private Xvfb by default, not the desktop.
- Warm boot to Home Screen currently takes `56.299 s` (`M10-warm3`), meeting the labs `<= 60 s` target; the `10–20 s` boot target is deferred to the Stage 4 clean-product (`StackFlip`) build.
- Interactive transitions currently render at `3–5 fps` (`~321 ms` median frame interval) because the prototype IPC/Vulkan path serializes submits and reads pixels back to Qt; the `30–60 fps` zero-copy/async display pipeline is deferred to Stage 4 clean product after one measure-only attribution trace.
- In Wave 6.24 (`0` launchd crashes), `MobileSafari`, `Photos`, `Contacts`, `Files`, `Fitness` harness (Wave 6.25), and `Maps` + Simulator networking (Wave 6.26) remain active before third-party app / XCTest release guarantees (clean product).
- The signature adapter does not enforce Apple's trust policy (AMFI) or check code pages on page-in.
- Live `run_clean_boot.py` runs default to Metal when a frozen Metal snapshot is present (`DEFAULT_METAL_SNAPSHOT`), though updating a container bundle's frozen `controller/` snapshot or running `--diagnostic` is required for live default-runner Metal execution (and `tools/run_simulator_bootstrap.py` remains the older `xsim-bootstrap` runner).

### v1 Metal & full-Simulator roadmap (2026-12-06)

Metal is in scope for v1 ([metal-plan.md](docs/metal-plan.md); interactive map in `.cache/visuals/xsim-plan.html`). Current status:

- **Verified through Step 6d & Wave 6.24 (component/trace runs on NVIDIA Vulkan and CPU Mesa `lavapipe`):**
  - **Steps 1–5c & `op = 8` (`iconservicesagent`, `SpringBoard`, `backboardd`, `Preferences` on Vulkan + `lavapipe`):** Mapped `MTLSimDriver` / `MetalSerializer` / `MTLCompiler` (`functionIR` `MTLB`), built `XsimMetalHostSim.dylib` + `XsimXPCShmemWire.dylib` + `metal-sim-server` + native Linux `metal-vulkan-host`, fixed `darlingserver`'s thread-state race and `00ff3bf8` runner stack leak, added `op = 8` texture views (`14/14` live) and compute encoders (`392/392` submits on `lavapipe`), and integrated frozen `/mnt/DATA/xsim-linux-cache/metal-host-snapshot-v1`.
  - **Step 6a–6d (Settings/General icons, Widgets, Wallpaper & `56.299 s` warm boot):** Fixed vivid Settings/General row icons, Home Screen widgets (`chronod` + `pkd` + `WidgetRenderer_Default`), `PosterBoard` wallpaper (`LaunchAngels`), and sub-60 s warm boot (`56.299 s` `M10-warm3`; `68.733 s` Settings → General → Back video in [step6-visuals-and-sub60s-summary.md](docs/step6-visuals-and-sub60s-summary.md)).
  - **Wave 6.24 (bundled apps progress):** Added `IOSurface.Remote` `SetPurgeable` (method `13`) + `useCount` tracking (eliminating icon flash on transition), sandbox token calls `5–7`, and Linux VFS vnode kevent fallback.
- **Next — Step 6e–6g (remaining bundled apps + networking) & Clean-Product Roadmap:**
  - **6e–6f Bundled apps & networking:** Land Wave 6.25 (`MobileSafari`, `Photos`, `Contacts`, `Files`, `Fitness` harness) and Wave 6.26 (`Simulator networking` for `Maps` tiles and `Safari`) so all `17` bundled apps run cleanly.
  - **6g Attribution trace:** Capture one bounded measure-only frame-time split across guest submit, IPC, Vulkan, and Qt readback.
  - **Stage 4 Clean Product (`StackFlip`, council-approved 2026-12-06):** Build the `30–60 fps` zero-copy/async display pipeline, hit the `10–20 s` boot target, and enforce the **3-Tier compatibility contract & 5-Part release guarantee** (unified refusal ledger with zero silent refusals, static iOS 26.5 binary scan, XNU contract tests, `30–50` third-party open-source apps + XCTests on GPU Vulkan + `lavapipe`, and published compatibility table).

Current work for each owner is in the `## Status` block of its progress note:
[display](docs/native-display-progress.md),
[kernel](docs/native-kernel-progress.md) and
[bootstrap](docs/bootstrap-progress.md). Superseded notes are in
[docs/archive](docs/archive/). `python3 tools/status.py` prints the current
blockers.

## How it works

- The original iOS 26.5 runtime DMG mounts read-only through `apfs-fuse`.
  Overlays hold symlinks to it plus our adapters.
- Darling loads the Mach-O binaries; a patched darlingserver supplies the Mach
  and BSD kernel behaviour, checked against XNU source (`xnu-12377.1.9`).
  Operations without a backend return their truthful unsupported error.
- Our `dyld_sim` signature adapter registers code signatures as XNU does:
  it validates the signature blob and metadata hashes at registration and
  returns the covered range; page hashes are deferred, as XNU defers them to
  page-in.
- Host services provide the framebuffer (SFB), IOSurface and HID; original
  backboardd composites with a CoreAnimation software renderer, and a Qt
  bridge shows frames and sends pointer events back as Indigo HID events.
- Kernel changes reach the display owner only as frozen provider snapshots
  (`snapshot.json` with every file's SHA-256). Each run records its commands,
  image hashes and provider SHA under `.cache/evidence/`.

## Development

```bash
python3 -m unittest discover -s tests -v

python3 tools/extract_xcode.py /path/to/Xcode_26.6_Universal.xip \
  --index .cache/large/xcode26-index.json \
  --destination .cache/large/xcode26

python3 tools/patch_darling_dyld.py \
  .cache/darling-root/usr/libexec/darling/usr/lib/dyld \
  .cache/native-adapter/dyld

python3 tools/native_probe.py --prefix /path/to/your/isolated-darling-prefix
```

The native probe requires the development container and the runtime mount
described below. It captures the real exit status and loader output; it does not
claim that a successful command-line probe means a Simulator boot.

The current display run is driven by `tools/run_display_fixedroot.py` and
`tools/display_settings_interact.py`. The exact environments, commands and
provider used by the passing round are in
`.cache/evidence/display-settings-progress-20261110-r28/` (`environment-a.json`,
`large/detached-launch.json`, `large/launch.json`). Each owner's prefix and
provider are recorded in its progress note.

`native/codesign.c` has no allocation, libc, or crypto-library dependencies, so
it can run before libSystem initializes. `native/darling_fcntl.c` adapts it to
Darling's existing syscall implementation. Other fcntl commands enter the
original function through a checked trampoline.

`native/eventlink_probe.c` sends the published Mach event-link creation message
to Darling's real kernel server. It is a diagnostic for the next porting step,
not an implementation of event links.

## Local runtime setup

The current development host stores large files on the internal btrfs disk at
`/mnt/DATA/xsim-linux-cache` (zstd-compressed, about 161 GiB on disk for
1.43 TB). `.cache/large` links there and the containers bind it at the same
path, so `/mnt/DATA/xsim-linux-cache` is the one name tools and containers
use. It was on the external Expansion HDD for one day (2026-10-31 to
2026-11-01) and came back after that drive failed with USB resets. The
original runtime DMG is on the external NVMe `/media/sal/MacVM`. The original archives
are read-only references. Extracted Apple files, patched loader binaries,
prefixes, downloads, and evidence live under the ignored `.cache` directory.

`runtime/Dockerfile` installs the official Darling 20260608 release packages in
an Ubuntu container. The container provides Linux namespaces and mount
permissions for Darling's userspace kernel. It contains no macOS installation.

The `xsim-native` container also needs `/dev/fuse`, `libfuse3-3`, `fuse3`, and
the original runtime DMG mounted at `/runtime-image.dmg`. Its read-only APFS
mount is `/ios-mount`, made with the locally built `apfs-fuse`:

```bash
docker exec xsim-native \
  /mnt/DATA/xsim-linux-cache/apfs-fuse/build/apfs-fuse \
  /runtime-image.dmg /ios-mount
```

The experimental loader is installed only in that development container, at
`/usr/libexec/darling/usr/lib/dyld`, while Darling is stopped. Keep the original
package extraction as the baseline. Use a fresh Darling prefix after changing
the loader. Never share a live prefix between separate containers.

## References

- [xtool](https://github.com/xtool-org/xtool) demonstrates replacing Xcode's
  build and deployment tooling on Linux. This project needs additional process,
  kernel, graphics, and input compatibility to run the Simulator.
- [Darling](https://github.com/darlinghq/darling) supplies the current Mach-O
  loader and Linux implementation of Darwin interfaces.
- [PureDarwin](https://puredarwin.org/) supplies open-source Darwin userland and
  build references. Its FAQ says graphical macOS and iOS applications are not
  supported by its current system.
- [Apple XNU](https://github.com/apple-oss-distributions/xnu) publishes the Mach
  event-link protocol used by the kernel probe.
