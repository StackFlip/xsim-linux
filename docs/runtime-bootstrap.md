# Runtime bootstrap inventory

The supplied iOS 26.5 runtime declares 351 launch jobs. Its screen requires a
simulator bootstrap domain and host-facing display services as well as Apple
processes. The evidence supports a small initial bootstrap experiment; it does
not prove that all declared jobs must run or that SpringBoard has booted.

`tools/inventory_runtime_bootstrap.py` reads the original plists and x86_64
binary slices without modifying them. `.cache/evidence/runtime-bootstrap.json`
contains full job dictionaries and hashes, executable paths, runtime profile,
CoreSimulator plugin metadata, imports, binary constants and service-name
matches. Raw constants and selected CoreSimulator method disassembly are in
`.cache/evidence/runtime-bootstrap-tools/`. A string match establishes a
candidate relationship, not a mandatory startup dependency.

## Initial service path

| Role | Actual executable | Declared job and relevant Mach services |
| --- | --- | --- |
| Simulator bootstrap | `/sbin/launchd_sim_trampoline`, then `/sbin/launchd_sim` | A per-device parent job declares the same Mach service named by `XPC_SIMULATOR_LAUNCHD_NAME`; child launchd also uses `com.apple.xpc.launchd.simhost`. |
| Process lifecycle | `/usr/libexec/runningboardd` | `com.apple.runningboardd` declares `com.apple.runningboard` and `com.apple.runningboard.resource_notify`. |
| Render and input | `/usr/libexec/backboardd` | `com.apple.backboardd` declares `com.apple.CARenderServer`, `com.apple.backboardd.virtualframebuffer`, display services, HID services, `PurpleWorkspacePort` and `PurpleSystemEventPort`. |
| System application | `/System/Library/CoreServices/SpringBoard.app/SpringBoard` | `com.apple.SpringBoard` declares `com.apple.frontboard.systemappservices`, `com.apple.springboard.services` and `PurpleSystemAppPort`. |
| Notifications | `/usr/sbin/notifyd` | `com.apple.notifyd` declares `com.apple.system.notification_center`. |
| Preferences | `/usr/sbin/cfprefsd daemon` | Two declared jobs supply `com.apple.cfprefsd.daemon` and `com.apple.cfprefsd.daemon.system`. |
| App registration | `/usr/libexec/lsd` | `com.apple.lsd` declares open, installation, mapdb, modifydb and other LaunchServices endpoints. |
| App containers | `/usr/libexec/containermanagerd`, `/usr/libexec/containermanagerd_system` | Agent and privileged jobs declare `com.apple.containermanagerd` and `com.apple.containermanagerd.system` with different container-mode arguments. |
| Installation | `/usr/libexec/installd` | `com.apple.mobile.installd` declares the corresponding installation endpoint. It need not be started merely to run an already available executable. |

RunningBoard, backboardd and SpringBoard have `RunAtLoad=true` and
`KeepAlive=true`. Backboardd and SpringBoard declare `UserName=mobile`.
SpringBoard sets `CA_ASSERT_MAIN_THREAD_TRANSACTIONS=1` and an underlying
RunningBoard UI assertion. The original dictionaries also contain simulator
feature-condition and policy fields, so copying only a label and executable
does not reproduce their complete configuration.

The BackBoardServices framework contains exact references to backboardd's
display, HID, system-app and touch-delivery endpoints. RunningBoardServices
references the runningboard and resource-notification endpoints. Backboardd
links both IOSurface and QuartzCore. The SpringBoard app is a small launcher
which loads `SpringBoard.framework`; inspecting only that app executable would
miss most of its framework dependencies.

## Launchd's actual startup contract

The stripped trampoline's x86_64 entry point is at `0x100000745`. Its
disassembly in `.cache/evidence/launchd-sim-trampoline-disassembly.txt` proves
these requirements:

1. The first positional argument is the absolute `launchd_sim` executable.
   The second is an existing bootstrap plist whose root is a dictionary.
2. That plist contains a `Bootstrap` dictionary. The trampoline also accepts
   the lowercase key. Inside it, `Self` is a dictionary, with lowercase also
   accepted, and contains the string `XPC_SIMULATOR_LAUNCHD_NAME`.
3. Before spawning, the trampoline calls `bootstrap_check_in` with the parent
   bootstrap port and that name. The parent job must therefore declare the
   service beforehand. A direct shell launch without a declared service cannot
   complete that handshake.

CoreSimulator's `createLaunchdJobWithBinpref:...` constructs a parent job with
`Label`, `MachServices`, `LaunchOnlyOnce`, executable and arguments. It writes
`launchd_bootstrap.plist` under `dataPath/var/run`. Its inner `Bootstrap`
dictionary contains `Self`, `Child`, `ChildDefaults`, `BinaryOrderPreference`,
`Paths`, `SimulatorRuntimeRoot` and checked-allocation flags. `Paths` comes from
`launchDaemonsPaths`; the runtime root comes from `runtime.root`. This is a
generated per-device configuration, not a missing static plist from the DMG.

`launchDaemonsPaths` uses LaunchDaemons and LaunchAngels beneath the runtime's
System, Library and Developer directories, plus overlay jobs. The inspected
runtime has those directories. A first experiment should pass absolute paths
to a small selected job set; `launchd_sim` explicitly rejects relative service
paths. CoreSimulator rewrites overlay job executables using their supplied root
and the `RootedSimulatorPath` field.

## Root, data and environment

The read-only runtime and writable device data are separate. The current
runtime overlay is
`/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-native-overlay` inside
Darling. Allocate a separate writable per-device data directory. CoreSimulator's
actual `environment` method establishes these values:

| Variable | Source-backed value |
| --- | --- |
| `HOME`, `CFFIXED_USER_HOME` | Device `dataPath`. |
| `SIMULATOR_SHARED_RESOURCES_DIRECTORY`, `IPHONE_SHARED_RESOURCES_DIRECTORY` | The same `dataPath`. |
| `TMPDIR` | `dataPath/tmp/`, including the final slash. |
| `SIMULATOR_UDID` | Device UUID string. |
| `SIMULATOR_ARCHS` | Supported architecture strings joined with spaces. |
| `SIMULATOR_LOG_ROOT` | Device `logPath`. |
| `SIMULATOR_HOST_HOME` | The host's real home path. |
| `XPC_SIMULATOR_LAUNCHD_NAME` | Per-device launchd job name. |

Runtime environment constants also include `DYLD_ROOT_PATH`, `SIMULATOR_ROOT`,
`IPHONE_SIMULATOR_ROOT`, runtime version/build and display geometry. The runtime
profile adds `LS_ENABLE_BUNDLE_LOCALIZATION_CACHING=1`. Its image profile supports
both x86_64 and arm64. Use x86_64 on this host.

The data layout needs writable `tmp`, `var/run`, `Library/Logs` and application
data. The real `ensureRequiredPathsWithError:` method creates `Library/Logs`,
diagnostic-log paths and `var/db/com.apple.dt.automationmode`, and manages log
symlinks. `SampleContent` in the runtime provides seed Library and Media content.
These are evidence for layout, not a claim that copying samples is mandatory
for the first executable. Keep data, bootstrap files and logs outside the
read-only Apple mount. Verify actual absolute-path resolution before assuming
that loader environment alone routes every filesystem access correctly.

## Simulator-to-host display routing

`portsToRegisterWithLaunchd` first looks up host services from the runtime
profile's `requiredHostServices` map, then registers those ports through
`launch_sim_register_endpoint`. It also registers
`com.apple.CoreSimulator.host.bootstrap_port`. Plugin-created endpoints are
separate from the profile's generic host-service list.

The actual IOSurface client connects to `com.apple.IOSurface.Remote`, enables
`xpc_connection_enable_sim2host_4sim` and uses shared-memory XPC replies through
`xpc_shmem_map`. This host service must be reachable from the child simulator
bootstrap domain. Its handshake and create/lookup protocol are under display
work; evidence is `.cache/native-display/runtime-iosurface-disassembly.txt`.
Setting `IOSURFACE_REMOTE_EMULATED` cannot supply the required cross-process
Mach-port behavior because the inspected emulated operations return zero ports.

The framebuffer endpoint is `com.apple.CoreSimulator.SimFramebufferServer`.
The display work has verified Apple's public Connect, CopyDisplays, CreateSwapchain
and Submit calls against its service in an isolated Darwin bootstrap domain.
The original SimRenderingServices plugin normally supplies host XPC processes
`SimRenderServer` and `SimMetalHost`; their plists require NSApplication run loops.
Their existence is not proof that either host AppKit process runs on Linux.

The evidence-led routing model is a parent Darling bootstrap domain containing
the host display services and a child simulator domain that forwards those
services or the parent bootstrap port. Actual child-to-host IPC under Apple's
libxpc still needs runtime verification. A nonzero lookup port alone is
insufficient; test the real service handshake, shared-memory mapping and a
presented frame.

## Next execution experiments and ownership

Bootstrap work now owns the separate `xsim-bootstrap` container and prefix;
native kernel work retains `xsim-native`. [The execution note](bootstrap-progress.md)
records real parent check-in and original launchd_sim main, followed by the
actual named-workloop failure. Start by verifying
the actual trampoline handshake against a declared parent job, with isolated
device data and the generated bootstrap configuration. Load the original
runningboardd, backboardd and SpringBoard jobs after their executable and service
paths resolve. Register IOSurface.Remote and the framebuffer host bridge before
starting clients. Keep notifyd and preferences endpoints available on demand;
add app registration and container jobs when an actual missing-service request
demonstrates that they are needed. Do not start all 351 jobs by assumption.

Capture the first concrete missing import, syscall, filesystem path or Mach
service and adapt that boundary. This document's proposed order is an
experiment based on the declarations; no complete minimal boot set is proven.
The static inventory changed no job or container; subsequent execution uses
the isolated generated configuration described in that note. The display work owns
the host display protocols. [PORTING.md](PORTING.md) retains the complete GUI
acceptance criteria.

```bash
python3 tools/inventory_runtime_bootstrap.py \
  --runtime-root '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
```
