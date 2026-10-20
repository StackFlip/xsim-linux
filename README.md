# xsim-linux

An experimental port of Apple's iOS Simulator runtime to Linux. The target is
direct process execution through Darwin compatibility, followed by a Linux
display and input bridge. A macOS VM is outside the project scope.

The latest original SpringBoard replay clears its measured Sandbox blocker:
its exact `com.apple.runningboard` query now returns 0/errno 0 through the real
backend, and the original access helper returns true. A fresh replay also
completes modern service lookup and the next Mach send for that service.
Original runningboardd also successfully activates its listener and connects
the returned receive port. Its original handler receives SpringBoard's check-in
with a matching sender audit PID and a true peer-requirement result. The
application listener then rejects the peer with copied reason
`xpc_connection_cancel()`. The actual caller is its original RunningBoard
listener callback. Its actual `processForAuditToken:` implementation creates a
non-null identifier for SpringBoard's PID, then calls
`_processForIdentifier:withAuditToken:forceStartTracking:` and gets nil.
The resolver reads a positive SpringBoard PID and reaches the original
properties service. The original manager checks the requesting RunningBoard
process with `csops_audittoken`. That call succeeds with status flags `1`, which
lack the manager's required platform-binary bit. The actual handler takes its
denial branch and replies with error `144`; the resolver returns nil and its
listener cancels the peer. A truthful status backend remains to be qualified. A reviewed restart of the unchanged owned prefix clears the helper survivors and resets the inner PID
namespace. The public bootstrap-context control then succeeds at PID22; this
is recovery, not a fix for the separate high-PID context failure at PID102541.
All 242 tests pass without skips in the owned container. All four Simulator
acceptance checks remain false.
Exact attempts, provider adoption and cleanup are in
[the porting record](docs/PORTING.md).

The Simulator is not booting yet. No SpringBoard screen or iOS app has been
rendered. Apple's unchanged iOS `truncate` initializes and resizes a real file
from 19 to 4,097 bytes with exit status zero. Original `launchd_sim` runs as a
Linux process and starts unchanged UI executables. Accepted kernel `2ef48088`
and display addon `300c98f1` let original SpringBoard receive native display
bounds 1170x2532, pointScale 3.0 and logical bounds 390x844. Original framebuffer
check-in and swapchain creation succeed; shutdown still requires forced cleanup
of surviving daemons.

Separate original CALayer and HID diagnostics verify graphics and input
components. Original remote CA contexts now complete rendering and export
original full-size surfaces through SFB. Those component results do not
establish a SpringBoard frame or an iOS application interaction. The current
commands, process identities and evidence are in
[bootstrap progress](docs/bootstrap-progress.md) and
[display progress](docs/native-display-progress.md).

## Verified progress

- Selectively extract Xcode XIP and embedded resource packages with checksum
  checks, hard links, symlinks, and cached archive indexes.
- Xcode 26.6's Simulator and CoreSimulator executables have x86_64 slices.
- The supplied iOS 26.5 universal DMG mounts read-only through `apfs-fuse`.
  Its SpringBoard executable and iOS frameworks are accessible.
- Darling runs Darwin command-line processes directly on this Linux host.
- The original iOS command and launchd main-entry evidence is recorded in
  [the bootstrap progress note](docs/bootstrap-progress.md).
- The native loader adapter implements the covered-range and SHA-256 page
  checks needed for `F_ADDFILESIGS_FOR_DYLD_SIM`. It passes against the supplied
  Apple `dyld_sim` and rejects altered pages.
- With that adapter, Apple's `dyld_sim` reaches iOS library loading and exposes
  the runtime's missing host-kernel interfaces.
- A source patch initializes Darling's event-link allocation zone. The real
  kernel server now handles create, associate, disassociate and destroy requests
  without the previous creation crash. A private MIG transport also verifies
  signal and wait through the real XNU operations, including an observed count
  of 1 and send-right cleanup.
- Separate macOS and iOS Simulator adapters let Apple's actual loader pass the
  event-link exports in a runtime overlay. Real scalar/vector Mach message
  transport, voucher callback dispatch, work-interval metadata, pthread
  callbacks and directory-relative FIFO/node operations now have native probes.
  Scheduling features without a backend report unsupported results.
- Apple's framebuffer API has sent a diagnostic surface into Linux Qt. An
  unchanged original CALayer diagnostic also renders 256 pixels into an actual
  Qt window, with every pixel checked. These component results establish no
  SpringBoard screen or rendered iOS app.
- The patched kernel server rebuilds from pinned official sources in an
  independent Linux container, with source and build provenance recorded.

See [the porting status and rebuild instructions](docs/PORTING.md) for current
blockers, component ownership and the evidence required for GUI completion.

The signature adapter checks integrity. It does not implement Apple's
certificate trust policy. The experimental patch applies only to Darling's
x86_64 loader, validates the original function prologue, and writes a separate
file. Apple runtime files remain unchanged.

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

To check the current staged bootstrap without launching it:

```bash
python3 tools/run_simulator_bootstrap.py \
  --configuration .cache/large/device26-bootstrap-ui-replay-v53/ui/configuration-numeric \
  --provider-snapshot .cache/large/native-sync-ipc-provider-v53-accepted-r2 \
  --host-snapshot .cache/large/bootstrap-managed-context-v31-v1 \
  --display-provenance-snapshot .cache/large/display-provenance-host-v4 \
  --evidence .cache/evidence/bootstrap-launch-plan
```

The evidence directory must be new. Preflight requires the matching live owned
server. `plan.json` contains exact Qt, managed host, original bootstrap and
cleanup commands. When starting an already installed bootstrap prefix, use
`tools/start_bootstrap_native.py` with an owned large-cache evidence directory
and persistent log. It validates the recorded frozen providers and read-only
runtime mount, appends to the log, and checks that both server output descriptors
refer to that regular file. An earlier restart inherited ephemeral output pipes
and the server died from SIGPIPE during original startup. The helper never
stops a container or installs providers. Current measurements and exact owned
paths are in [bootstrap progress](docs/bootstrap-progress.md).

`tools/replay_ui_snapshot.py <frozen-provider-directory> --execute` verifies
the frozen provider, reuses the owned prefix when its production bytes match,
and records the fixed six-job replay and spawn requests. Changed providers
receive a new owned prefix. Replays use Qt's offscreen platform by default;
`--show-window` opts into one diagnostic viewer. A diagnostic viewer is not
evidence of an original iOS screen. The current baseline and retained observer
failures and exact scope are recorded in [bootstrap progress](docs/bootstrap-progress.md).
See [the four-check capture plan](docs/simulator-acceptance-capture.md). Original
RunningBoard/distnoted main is verified separately. Service lifecycle, original
iOS screen and input still need direct evidence.

`native/codesign.c` has no allocation, libc, or crypto-library dependencies, so
it can run before libSystem initializes. `native/darling_fcntl.c` adapts it to
Darling's existing syscall implementation. Other fcntl commands enter the
original function through a checked trampoline.

`native/eventlink_probe.c` sends the published Mach event-link creation message
to Darling's real kernel server. It is a diagnostic for the next porting step,
not an implementation of event links.

## Local runtime setup

The current development host stores large files under
`/mnt/DATA/xsim-linux-cache`; `.cache/large` points there. The original archives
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
