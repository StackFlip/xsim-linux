# Isolated simulator bootstrap execution

The original iOS 26.5 `launchd_sim` reaches its actual main entry on Linux.
It does not yet maintain a working simulator bootstrap domain. Its initial
libdispatch named-workloop failure is resolved by the installed backend. The
next original launchd fatal message is `no bootargs string`; [the adapter note](bootargs-progress.md)
records the exact syscall boundary and current implementation. No UI job or
SpringBoard frame is claimed.

## Direct evidence

- `.cache/evidence/bootstrap-truncate-main-proof.json`: unchanged Apple
  `truncate`, exit zero, real file growth from 19 to 4,097 bytes in this container.
- `.cache/evidence/bootstrap-parent-handshake.json` and its text witness:
  original trampoline `bootstrap_check_in` returns zero with a real receive
  port; the holding-tank spawn returns zero; SETEXEC selects original launchd_sim.
  `native/bootstrap_trace.c` observes the original functions and preserves
  their results. It records the child's actual runtime roots.
- `.cache/evidence/bootstrap-launchd-sim-main-proof.json` and its live stack:
  hardware breakpoint at original LC_MAIN `0x10000ffc3`, Linux PID 841.
  Original executable SHA-256 is
  `8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`;
  Intel UUID is `06B57277-DBF0-307F-8748-72D019EE8314`.
- `.cache/evidence/bootstrap-launchd-sim-workloop-failure.json`: actual child
  PID 913, SIGILL/UD2 in original Apple libdispatch `_dispatch_kq_poll` at image
  address `0x24951`. It reports `Unexpected error from kevent`, errno 78.
  The stack passes through original Swift Dispatch and launchd main.
- `.cache/evidence/bootstrap-kevent-id-contract.json`: direct capture of the
  original call, including ID, priority and every byte-level event field.
  Flags are `0x403` (WORKLOOP, IMMEDIATE, ERROR_EVENTS); one 72-byte change uses
  EVFILT_WORKLOOP (-17), ADD|ENABLE, priority `0x800008ff`, fflags `0x111`
  (THREAD_REQUEST, UPDATE_QOS, IGNORE_ESTALE). Its debounce address is ID+56;
  mask is `0x3700000001`. The captured expected value is kept in the JSON.

Earlier debugger samples of host signature hashing did not diagnose this
failure. Linux SETEXEC preserves the PID and remaps the original executable.
The symlink overlay resolves to `/ios-mount/.../RuntimeRoot/sbin/launchd_sim` in
live maps. Match that actual image, then refresh mappings after attachment;
canonical path strings and Linux `catch exec` alone do not prove the child's
identity. The fault capture script is `.cache/evidence/debug_bootstrap_child.py`;
`.cache/evidence/capture_bootstrap_kevent.py` records the original syscall ABI.

## Owned execution state

Bootstrap work owns only `xsim-bootstrap`, currently using the fresh
`/mnt/DATA/xsim-linux-cache/bootstrap-workloop-prefix`. Kernel work owns
`xsim-native`; display work owns `xsim-display`. The container's default prefix
variable is older, so all Darling invocations explicitly set DPREFIX.

The current immutable provider snapshot is
`.cache/large/bootstrap-workloop-provider-snapshot/snapshot.json`. Its four host
libraries and simulator adapter match a coherent native-build manifest. The
server and dyld came from `.cache/large/bootstrap-provider-snapshot`.
The prior kqueue snapshot's genuine simulator engine proof is
`.cache/evidence/workqueue-simulator-provider.txt`: original Apple libc remains
loaded, and actual maintenance scheduling, pipe and intact Mach-message events
pass with advertised features 0x50. That result did not cover named workloops.
[The separate workloop note](workloop-progress.md) records the installed named
backend proof and final-source lifecycle corrections.

The container mounts the original DMG read-only using APFS FUSE at `/ios-mount`.
Our separate `/mnt/DATA/xsim-linux-cache/ios26-bootstrap-overlay` contains
symlinks to it and copies of our adapters. Original Apple binaries are unchanged.
Device data and generated configurations are under
`.cache/large/device26-bootstrap-isolated`, sharing UUID
`e945552f-a866-4bb7-8c2f-2932a7b33516` across the bootstrap and UI stages.

## Concrete staging and remaining configuration gates

`tools/prepare_simulator_bootstrap.py` stages a declared parent Mach service,
original trampoline arguments and a minimal `Bootstrap.Self/Paths` plist.
All simulator roots belong to `Self`. The host trampoline's parent environment
contains only its HOME, TMPDIR, job name and optional diagnostic interposer.
Setting DYLD_ROOT_PATH on that host job selected incompatible runtime libdyld;
removing it allowed the genuine check-in and SETEXEC. Generated plists are mode
0644 because launchctl rejected the host umask's group-writable mode 0664.

`IPHONE_SIMULATOR_ROOT`, `SIMULATOR_ROOT` and the shared-resource directory are
required by original runtime initializers. The staged environment also supplies
CFFIXED_USER_HOME, HOME and TMPDIR from the isolated writable device data.
Child, ChildDefaults, binpref and checked-allocation fields remain omitted
until their precise types/values or an actual parsing failure justify them.

The UI stage preserves the complete original runningboardd, backboardd and
SpringBoard job dictionaries, including Mach services, mobile user, KeepAlive
and assertion policy. Only absolute executable roots and environment are
adapted. These three jobs are staged and inactive. Mobile account resolution,
filesystem routing and additional demanded services still need execution proof.

The supplied **platform7** SimFramebuffer binary is selected by
SIMULATOR_FRAMEBUFFER_FRAMEWORK under CoreSimulator's
`Resources/Platforms/iphoneos/Library/PrivateFrameworks`. Its Intel UUID is
`2558E10E-D037-3BED-ABCD-F81A7285E6C9`. The matching SimulatorHID binary under
`Resources/Platforms/iphoneos/Library/Frameworks` is supplied through
SIMULATOR_HID_SYSTEM_MANAGER, UUID `61C8520F-D962-31DE-A5C4-80BCD7A4EFC4`.
The display owner records these original initializer/provider boundaries in
`.cache/evidence/runtime-render-boundary` and `runtime-input-boundary`.
The macOS diagnostic SFB variant is unsuitable for dyld_sim.

Real parent-host endpoint registration remains necessary. CoreSimulator's
`portsToRegisterWithLaunchd` forwards actual send rights, including
`com.apple.CoreSimulator.host.bootstrap_port`, through liblaunch_sim.
Use original Apple bootstrap lookup in the child's modern namespace to get
that parent right; only then use bounded legacy MIG404 against the actual
Darling parent domain for IOSurface, framebuffer or HID services. A string in
an environment/plist does not create or forward a Mach right. The original
platform7 SFB's `SFBSetServerPort` can retain the resulting real service right.

```bash
python3 tools/prepare_simulator_bootstrap.py \
  --runtime-root '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot' \
  --output .cache/large/device26-bootstrap-isolated \
  --darwin-runtime-root /Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-bootstrap-overlay \
  --prefix /mnt/DATA/xsim-linux-cache/bootstrap-workloop-prefix \
  --container xsim-bootstrap \
  --trace-library /Volumes/SystemRoot/workspace/.cache/native-xpc-shmem/XsimBootstrapTrace.dylib
```

This prepares reviewable files; its generated start script loads the parent
job only when explicitly executed. The UI stage is a separate `--stage ui`
configuration, with the same data identity. Do not start both parent jobs at
once or install changing providers into a running prefix.
