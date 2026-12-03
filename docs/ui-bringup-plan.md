# UI bring-up plan: runningboardd, backboardd, SpringBoard

Read-only plan written 2026-10-12. Nothing in it was executed; no job was
loaded, no process started, no file outside this document changed. Every
statement is tagged **[V]** (verified: path, string offset or disassembly
address) or **[I]** (inferred). Offsets from `strings -t x` are offsets in the
fat file; disassembly addresses are x86_64-slice addresses (slice base 0x4000
for the platform-7 SimFramebuffer image). No SpringBoard frame is claimed.

Abbreviations:

- `$RT` = `/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot`
- `$LD` = `$RT/System/Library/LaunchDaemons`
- `$CS` = `/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A`
- `$DEV` = `.cache/large/device26-bootstrap-isolated` (staged device, UDID `e945552f-…`)
- `$EV` = `.cache/evidence`

## 0. How launchd_sim decides which jobs exist

- The runtime ships `$RT/System/Library/xpc/launchd.plist` (a launchd cache:
  368 `LaunchDaemons` entries, 506 `AppExtensions`, version 7) **[V]**. It is
  *not* what launchd_sim reads: `strings` on `$RT/sbin/launchd_sim` contains
  no `/System/Library/xpc` or `launchd.plist` path; the only `launchd.plist`
  strings are log text ("Root node of launchd.plist is not a dictionary"
  @0x48c37) **[V]**.
- The real selector is the per-device `launchd_bootstrap.plist` that
  CoreSimulator writes to `dataPath/var/run` **[V]** (`$EV/runtime-bootstrap.json`,
  method `createLaunchdJobWithBinpref…`: `/var/run` @0x3facb,
  `/launchd_bootstrap.plist` @0x3faf0, `Paths` @0x40aa3 filled from
  `launchDaemonsPaths` @0x40aae). `launchDaemonsPaths` enumerates
  `LaunchDaemons` and `LaunchAngels` (plus `NanoLaunchDaemons` by feature)
  under `/System/Library`, `/Library`, `/AppleInternal/Library`,
  `/Developer/Library` of the runtime root and `dataPath` **[V]** (@0x415c6…0x4178c).
  Jobs are *deselected* through `/private/tmp/<launchd-name>/disabled.plist`
  **[V]** (CoreSimulator @0x40f42/@0x40f72; launchd_sim `%s/disabled.plist`
  @0x57971, `ForceEnabledServices` @0x57bd5).
- launchd_sim reads `Bootstrap.{Self,Child,ChildDefaults,Paths,SupplementalPaths,
  UserPaths,SimulatorRuntimeRoot,BinaryOrderPreference,
  CheckedAllocationsPosixSpawnFlagsGlobal}` **[V]** (@0x57983, @0x57988,
  @0x57cb3, @0x57c46, @0x57c4c, @0x57c7b, @0x57d1c, @0x48a56, @0x57d40).
- Consequence: the staged UI stage already *is* the selection mechanism.
  `$DEV/ui/configuration/launchd_bootstrap.plist` sets `Paths` to
  `$DEV/ui/configuration/jobs`, which holds exactly three plists **[V]**. The
  minimal set below is realised by copying further original plists into that
  directory (same `Program/ProgramArguments[0]` root rewrite and
  `EnvironmentVariables` merge that `tools/prepare_simulator_bootstrap.py`
  applies to `GUI_JOBS`) **[I]** (the tool currently hard-codes three labels).
- Per-job filters launchd_sim evaluates: `LimitLoadToSessionType` @0x49a13,
  `_LimitLoadToVariant` @0x49b0a, `_LimitLoadFromVariant` @0x49b1e;
  `LimitLoadToHardware`/`LimitLoadFromHardware`/`_LimitLoadToClarityMode`/
  `_LimitLoadToDeviceTree` are logged as "does not make sense for this launchd
  instance" and ignored **[V]** (@0x49a3e, @0x49aae, @0x49b78, @0x49c20).
  `GroupName is not supported by the domain, ignoring.` @0x48f02 **[V]**.
  `UserName` @0x48ecc is parsed, but launchd_sim imports no `setuid`,
  `seteuid`, `getpwnam` or `getpwuid` (`llvm-nm --undefined-only`) **[V]**; the
  related failure string is `Could not find uid associated with service:
  %d: %s %u` @0x4fc4d **[V]**. So `UserName=mobile` cannot switch identity
  and is at most a lookup that may log **[I]**. The Darling prefix passwd
  (`bootstrap-proc-identity-prefix/private/etc/passwd`) has only `root` and
  `ubuntu:1000`; the runtime has no `/private/etc/passwd` **[V]**.
- Every child is spawned through `/usr/libexec/xpcproxy_sim` @0x57789 **[V]**.
  xpcproxy_sim weakly imports `_posix_spawnattr_set_use_sec_transition_shims_np`
  (one of the 17 absent weak names in `runtime-provider-inventory.md`); the
  call at 0x100001149 is reached only when the 16-bit checked-allocation
  spawn-flags field (+0x7e of the spawn context) is non-zero (`testl %esi,%esi;
  je` at 0x100001142) **[V]**. Keep `CheckedAllocationsPosixSpawnFlagsGlobal`
  omitted, otherwise the absent weak symbol is called through a null stub
  **[I]**.

## 1. Minimal ordered job set

| # | Label | Plist | Why it must precede the next wave |
| --- | --- | --- | --- |
| 0 | launchd_sim parent | `$DEV/ui/configuration/parent-job.plist` | Already at `dispatch_main` (bootstrap-progress.md) **[V]**. |
| 1a | `com.apple.notifyd` | `$LD/com.apple.notifyd.plist` | `com.apple.system.notification_center` is referenced by `libsystem_notify` @0xfa47 and `libxpc` @0x3be4d; `notify_register_dispatch` is imported by backboardd, RunningBoard, SpringBoard.framework, BackBoardServices and QuartzCore **[V]**. |
| 1b | `com.apple.cfprefsd.xpc.daemon` and `.daemon.system` | `$LD/com.apple.cfprefsd.xpc.daemon*.plist` | CoreFoundation references `com.apple.cfprefsd.daemon` @0x326a89 and `.daemon.system` @0x326a49; `CFPreferencesCopyAppValue` imported by backboardd and QuartzCore **[V]**. |
| 1c | `com.apple.distnoted.xpc.daemon` | `$LD/com.apple.distnoted.xpc.daemon.plist` | CoreFoundation references `com.apple.distributed_notifications@1v3` @0x30b4af **[V]**; UIKit/SpringBoard post distributed notifications at start **[I]**. |
| 1d (optional) | `com.apple.logd`, `com.apple.diagnosticd` | `$LD/com.apple.logd.plist`, `$LD/com.apple.diagnosticd.plist` | `libsystem_trace` references `com.apple.logd` @0x1fafe, `.events` @0x1f05e, `com.apple.diagnosticd` @0x1faa1; `os_log_create` imported by every UI binary **[V]**. libtrace buffers locally when logd is absent **[I]**; defer unless a hang on log connection is observed. |
| 2 | `com.apple.runningboardd` | `$LD/com.apple.runningboardd.plist` | `RunningBoardServices` references `com.apple.runningboard` @0x56fe6 and `.resource_notify` @0x595b0 **[V]**; linked by backboardd and SpringBoard.framework **[V]**; SpringBoard's job carries `_AdditionalProperties.RunningBoard.UnderlyingAssertion=UnderlyingDarwinRoleUI` **[V]** so launchd_sim asks RunningBoard for an assertion before/while launching it **[I]**. |
| 3 | host display/input bridge (section 4), then `com.apple.backboardd` | `$LD/com.apple.backboardd.plist` | Provides `com.apple.CARenderServer`, `com.apple.iohideventsystem`, `com.apple.backboard.display.services`, `com.apple.backboard.system-app-server`, `PurpleWorkspacePort`, `PurpleSystemEventPort` (21 services) **[V]**; all are looked up by SpringBoard's frameworks (BackBoardServices @0x9b01a/@0x9ae13, GraphicsServices @0xe110/@0xe050, QuartzCore @0x349a4c, IOKit @0xa0152) **[V]**. |
| 4 | `com.apple.SpringBoard` | `$LD/com.apple.SpringBoard.plist` | Target. Its own services (`com.apple.frontboard.systemappservices`, `PurpleSystemAppPort`, …) are also looked up by backboardd @0xd979d and RunningBoard @0xa756c, so those two tolerate its absence until it checks in **[I]**. |
| 4+ (on demand) | `com.apple.lsd`, `com.apple.splashboard`, `com.apple.iconservices.iconservicesagent`, `com.apple.containermanagerd` | see section 5 | Start only when SpringBoard's log shows a blocked lookup. |

Not needed for the first frame and therefore not in the set: `installd`,
`securityd`/`trustd`, `tccd`, `configd_sim`, `iokitsimd`, `mobilegestalt.xpc`,
`CoreSimulator.bridge`, all LaunchAngels/LaunchAgents (section 5).

## 2. Per-job detail

### 2.1 Core daemons (wave 1)

| Job | Executable (`$RT`-relative) | MachServices | Load filters in plist | Account |
| --- | --- | --- | --- | --- |
| notifyd | `/usr/sbin/notifyd` (`ASL_DISABLE=1`) | `com.apple.system.notification_center` | `LimitLoadToSessionType=System` | none |
| cfprefsd (daemon) | `/usr/sbin/cfprefsd daemon` | `com.apple.cfprefsd.daemon` | none (file limits 512) | none |
| cfprefsd (system) | same | `com.apple.cfprefsd.daemon.system` | `LimitLoadToSessionType=System` | none |
| distnoted | `/usr/sbin/distnoted daemon` | `com.apple.distributed_notifications@0v3`, `@1v3` | `LimitLoadToSessionType=System` only if feature flag `UserManagement/SystemSessionD1` | `UserName=_distnote`, `GroupName=_distnote` |
| logd | `/usr/libexec/logd` | `com.apple.logd`, `.admin`, `.cachedelete`, `.events`, `.realtime`; socket `BSDSystemLogger` | `LimitLoadToSessionType=System`, `_LimitLoadToVariant=HasFullLogging` | `UserName=_logd` |
| diagnosticd | `/usr/libexec/diagnosticd` | `com.apple.diagnosticd` | `LimitLoadToSessionType=System` | none |

All rows **[V]** from the plists. Whether launchd_sim treats its domain as
session type `System` so these load is **[I]** (on a real Simulator these
daemons do run under launchd_sim); the first evidence is launchd_sim's stderr
at `$DEV/data/Library/Logs/launchd_sim.stderr.log`. `_distnote`/`_logd` are
absent from the prefix passwd **[V]**; expected first failure is the uid
lookup message @0x4fc4d or a silent spawn as uid 1000 **[I]**. None of these
executables import the 17 absent weak names (checked for the UI set; the
daemons themselves were not scanned) **[I]**. Host endpoints: none.
Environment: the `Self` dictionary (inherited by every child) **[I]**.

### 2.2 `com.apple.runningboardd`

- Executable `$RT/usr/libexec/runningboardd`; `RunAtLoad`, `KeepAlive`,
  `POSIXSpawnType=Adaptive`, `ThrottleInterval=1`, no `UserName` **[V]**.
- Services: `com.apple.runningboard`, `.resource_notify`, `.watchdog` **[V]**.
- Links only Foundation, RunningBoard.framework, RunningBoardServices, libobjc,
  libSystem, CoreFoundation (`llvm-objdump --dylibs-used`) **[V]**.
- RunningBoard.framework imports `_proc_pidinfo`, `_memorystatus_control`,
  `_xpc_connection_create_mach_service`, `_notify_register_dispatch` **[V]**.
  `memorystatus_control` has no accepted backend in the provider notes
  **[I]**; expect truthful errors, possibly fatal, as the first failure.
- Host endpoints: none. Environment: `Self` only.

### 2.3 `com.apple.backboardd`

- Executable `$RT/usr/libexec/backboardd`; `RunAtLoad`, `KeepAlive`,
  `UserName=mobile`, `POSIXSpawnType=Interactive`, `_Conclave`,
  `HighPriorityIO`, `EnableTransactions=false` **[V]**. Staged copy
  `$DEV/ui/configuration/jobs/com.apple.backboardd.plist` keeps all 21
  services and adds the 18 `Self` variables **[V]**.
- Services (21) include `com.apple.CARenderServer`, `com.apple.iohideventsystem`,
  `com.apple.backboard.display.services`, `.hid.services`, `.system-app-server`,
  `PurpleWorkspacePort`, `PurpleSystemEventPort`, `com.apple.backboardd.virtualframebuffer`
  (`ResetAtClose` on the first six) **[V]**.
- Linked: SimulatorClient, GraphicsServices, IOSurface, IOKit, QuartzCore,
  Metal, RunningBoardServices, BackBoardServices, BackBoardHIDEventFoundation,
  BoardServices, CoreBrightness, AVFoundation, CoreMotion, Security,
  SystemConfiguration, Swift runtime; weak: `/usr/appleinternal/lib/liblinkguard.dylib`
  (absent image, `LC_LOAD_WEAK_DYLIB`), LightSourceSupport,
  libswiftCoreFoundation **[V]**.
- Host endpoints it needs (via its libraries):
  - `com.apple.CoreSimulator.SimFramebufferServer`: looked up by the platform-7
    `$CS/Resources/Platforms/iphoneos/Library/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer`
    (`_kSimServerPortName` @0x12300 slice = fat @0x16300) in
    `__SFBGetServerPort` 0x95a0 via `bootstrap_look_up(bootstrap_port, …)` at
    0x95d7, unless `__SFBSetServerPort` 0x9533 pre-seeded `__modernFramebufferPort`
    **[V]** (`$EV/runtime-render-boundary/runtime-SFB-disassembly.txt`).
    Reached from QuartzCore `CAWindowServer _detectSimDisplays` →
    `SFBConnectionCreate` 0x25c210 (native-display-progress.md) **[V]**.
  - `com.apple.IOSurface.Remote` (IOSurface @0x151b7) over XPC with
    `xpc_connection_enable_sim2host_4sim`, `Method=0` handshake and
    `xpc_shmem_map` **[V]** (native-display-progress.md §"Genuine runtime
    IOSurface integration boundary"). `IOSURFACE_REMOTE_EMULATED` @0x14fbb is
    not a substitute (emulated ports are zero) **[V]**.
  - `IndigoHIDRegistrationPort`: `-[SimHIDSystem initUsingHIDService:error:]`
    does `bootstrap_look_up(bootstrap_port, "IndigoHIDRegistrationPort")` at
    SimulatorHID 0x5584 (return 0x5589), then sends a 24-byte header with
    bits 0x1413 **[V]** (`$EV/runtime-hid-consumer/consumer-contract.json`).
    It also tries `com.apple.iphonesimulator.upstream` at 0x5420 and branches
    on error, so that one is optional **[V]**.
  - `com.apple.CoreSimulator.host.bootstrap_port`: registered by CoreSimulator
    (@0x4217f, through `launch_sim_register_endpoint` @0x41e9e) **[V]**; the
    runtime UI libraries contain no reference to it (string scan of
    backboardd, SpringBoard, IOSurface, SFB, SimulatorHID) **[V]**. It is the
    parent-domain handle the display owner's adapters consume **[V]**
    (`native/display/hid_host_compat.h`).
  - `com.apple.metal.simulator`: opened by `MTLSimDriver` from
    `MTLCreateSystemDefaultDevice` **[V]** (native-display-progress.md). No
    Linux backend exists; the checked `XsimCASoftwareSim.dylib`
    (`XSIM_CA_SOFTWARE_RENDERER=1`) declines Metal only at QuartzCore's
    `CAMetalContextCreate` return 0x2ed2a7 so `Server::sw_renderer` 0x280648
    is used **[V]**.
- Environment it reads directly: `SIMULATOR_FRAMEBUFFER_FRAMEWORK` via
  SimFramebufferClient 0x4775/`getenv` 0x477c/`dlopen` 0x4789 **[V]**;
  `SIMULATOR_HID_SYSTEM_MANAGER` via SimulatorClient `getenv` 0x2e48 then
  `NSBundle bundleWithPath:` (selref 0x44b8) and `principalClass` (0x44c0)
  **[V]**; `SIMULATOR_EXTENDED_DISPLAY_PROPERTIES` (backboardd and
  BackBoardServices) **[V]**; through libMobileGestalt:
  `SIMULATOR_MAINSCREEN_WIDTH/HEIGHT/SCALE/PITCH` (@0x373fb/@0x37416/@0x373e0/@0x37432),
  `SIMULATOR_MODEL_IDENTIFIER` @0x37562, `SIMULATOR_DEVICE_NAME` @0x3d226,
  `SIMULATOR_CAPABILITIES` @0x441e3 **[V]**; through libsystem_trace:
  `SIMULATOR_VERSION_INFO`, `SIMULATOR_DEVICE_NAME`, `SIMULATOR_UDID` **[V]**.
  **Gaps in the staged environment [V]:** none of the `SIMULATOR_MAINSCREEN_*`,
  `SIMULATOR_MODEL_IDENTIFIER`, `SIMULATOR_DEVICE_NAME`, `SIMULATOR_CAPABILITIES`,
  `SIMULATOR_VERSION_INFO`, `SIMULATOR_LEGACY_ASSET_SUFFIX`, `SIMULATOR_BOOT_TIME`
  values are present in `$DEV/ui/configuration/environment.json`. CoreSimulator
  derives them from the device-type profile (`deviceType environment`
  @0x4fecc/@0x4feea) and sets `SIMULATOR_BOOT_TIME` @0x40321,
  `SIMULATOR_VERSION_INFO` @0x50418, `SIMULATOR_DEVICE_NAME` @0x50456 **[V]**.
  A usable source exists read-only:
  `/mnt/DATA/xsim-linux-cache/apple-system26/Library/Developer/CoreSimulator/Profiles/DeviceTypes/iPhone 17e.simdevicetype/Contents/Resources/profile.plist`
  (`mainScreenWidth=1170`, `mainScreenHeight=2532`, `mainScreenScale=3.0`,
  `modelIdentifier=iPhone18,5`, `environment={SIMULATOR_LEGACY_ASSET_SUFFIX:iphone}`,
  `minRuntimeVersion=26.3`) **[V]**. Exact variable names for pitch and
  capabilities are the MobileGestalt strings above; their encoding is **[I]**.
  **Defect [V]:** `SIMULATOR_HID_SYSTEM_MANAGER` in the staged environment is
  the SimulatorHID *executable* path, while SimulatorClient passes the value
  to `NSBundle bundleWithPath:`; bootstrap-progress.md records that it must be
  the bundle directory. Restage with `--hid-system-manager …/SimulatorHID.framework`.
- Kernel interfaces: QuartzCore imports `_mach_make_memory_entry_64`
  (unsafe stub per native-display-progress.md), `_thread_policy_set`,
  `_sandbox_check`, `_bootstrap_check_in`, `_mach_port_construct/destruct`
  **[V]**; IOKit imports `_mach_msg2_internal`, `_task_get_special_port` **[V]**.
  `_IOMasterPort` consults `IOS_SIMULATOR_IOKITSIMD` (`getenv` 0x6a21) and only
  then looks up `com.apple.iokitsimd` (0x696e); otherwise it uses
  `host_get_io_master` (0x6997) **[V]**, so Darling's iokitd answers IORegistry
  and HID event-system calls **[I]**. The previously observed
  `filt_machportprocess` MOVE_RECEIVE assertion on `IOHIDEventSystemCreate` is
  recorded as fixed in v3a (native-display-progress.md) **[V]**. The
  `proc_pidinfo(flavor 17, size 56)` abort in libdispatch
  `__firehose_task_buffer_init` (`$EV/original-calayer-v3-fault/fault.json`)
  hits any process that logs, i.e. every job in this plan, unless the
  accepted process-identity provider is installed **[V]**; the staged UI
  manifest still names `bootstrap-workloop-prefix`, which predates it **[V]**.
  Auxiliary Mach vector transport for the original CALayer bitmap path is
  still unaccepted (`docs/mach-aux-progress.md`) **[V]**.

### 2.4 `com.apple.SpringBoard`

- Executable `$RT/System/Library/CoreServices/SpringBoard.app/SpringBoard`
  (links only SpringBoard.framework, Foundation, libobjc, libSystem) **[V]**;
  `SpringBoard.framework` pulls 219 dylibs **[V]**. Job: `RunAtLoad`,
  `KeepAlive`, `UserName=mobile`, `POSIXSpawnType=App`, `ThrottleInterval=5`,
  `EnvironmentVariables={CA_ASSERT_MAIN_THREAD_TRANSACTIONS:1}`,
  `_AdditionalProperties.RunningBoard.UnderlyingAssertion=UnderlyingDarwinRoleUI`,
  `LimitLoadFromHardware={osenvironment:[device-recovery,diagnostics]}`
  (ignored by launchd_sim, see §0), `_LimitLoadFromClarityMode`,
  `EmbeddedHomeScreen` **[V]**.
- Services: 43, including `com.apple.frontboard.systemappservices`,
  `com.apple.springboard.services` (`HideUntilCheckIn`), `PurpleSystemAppPort`,
  `com.apple.UIKit.statusbarserver`; three `com.apple.systemstatus*` entries
  are feature-flag conditional **[V]**.
- Needs from backboardd: `com.apple.backboard.system-app-server` @0x9ae13,
  `.display.services` @0x9b01a, `.hid.services` @0x9aff9,
  `.TouchDeliveryPolicyServer` @0x9ae6b (BackBoardServices);
  `PurpleWorkspacePort`/`PurpleSystemEventPort` (GraphicsServices);
  `com.apple.CARenderServer` (QuartzCore @0x349a4c); `com.apple.iohideventsystem`
  (IOKit @0xa0152) **[V]**. From runningboardd: `com.apple.runningboard`
  (RunningBoardServices) **[V]**.
- Other service strings present in its closure (defer until demanded):
  `com.apple.splashboard.launchimage` (SplashBoard @0x36ef3),
  `com.apple.iconservices` (IconServices @0x883e1), `com.apple.lsd.mapdb/open/xpc`
  (CoreServices @0x1f0554/@0x1f0603/@0x1f066d), `com.apple.tccd` (TCC @0x18344),
  `com.apple.securityd`/`com.apple.trustd` (Security @0x1a7b19/@0x193cbc),
  `com.apple.TextInput`/`.rdt` (UIKitCore @0x2270c3d/@0x2247775),
  `com.apple.containermanagerd` (libsystem_containermanager @0x3070d),
  plus ~40 app/daemon names in the launcher executable and framework **[V]**.
- Host endpoints: none directly; `IOSurfaceCreateMachPort` and IOKit
  registry imports go through backboardd/IOSurface.Remote **[V]**.
- Environment it reads: `SIMULATOR_CARRIER_STRING` (framework) **[V]** plus
  the MobileGestalt/libtrace set in §2.3 **[V]**.

## 3. Ordered start sequence with gates

Gate evidence is file-based so it can be recorded under `$EV/<topic>/` with
the command, exit code and provider SHA (CLAUDE.md rule 3). "First failure"
names the most likely stop on this port, given current evidence.

1. **Restage the UI stage on the accepted graphics prefix.** Re-run
   `tools/prepare_simulator_bootstrap.py --stage ui` with the current
   `xsim-bootstrap` prefix/overlay, `--hid-system-manager` set to the
   SimulatorHID bundle *directory*, and an extended `environment` (the
   device-type values of §2.3). Gate: `manifest.json` records the new prefix
   and `environment.json` contains `SIMULATOR_MAINSCREEN_WIDTH` and a bundle
   path for the HID manager. First failure: the tool refuses because
   generated files were edited (it checks hashes) — regenerate, do not edit.
2. **Parent + launchd_sim** (`$DEV/ui/configuration/start.sh`). Gate: Linux
   child alive after 45 s and the holding tank answered MIG 708 with 808
   (same proof as `bootstrap-v2-setexec-port-child-stack.txt`); stderr log
   shows no "missing or invalid self entry" (@0x57cc1). First failure:
   `could not retrieve service port` if the spawn adapter is not installed in
   the new prefix **[V]** (`$EV/bootstrap-v2-service-port-failure.json`).
3. **Wave 1 daemons.** Add `notifyd`, both `cfprefsd` jobs and `distnoted` to
   `jobs/`; they are on-demand (no `RunAtLoad`), so loading is passive.
   Gate: a bounded Darwin probe in the *child* domain (spawned as a jobs/
   plist with `RunAtLoad`, or via the existing host liblaunch_sim MIG703 route
   once endpoint lookup works) calls `notify_post`/`notify_register_check` and
   `CFPreferencesCopyAppValue`, exits 0, and `ps` in the container shows
   `notifyd`/`cfprefsd` children of `launchd_sim`. First failure: the
   `__firehose_task_buffer_init` abort if the proc-identity provider is
   missing **[V]**, else `xpcproxy could not exec: %d: %s` (@0x4f5b8) if
   `DYLD_ROOT_PATH`/SETEXEC does not apply to xpcproxy_sim **[I]**.
4. **runningboardd.** Gate: process alive > 30 s with `KeepAlive` not
   cycling (stderr shows no respawn throttling), and a probe that creates an
   `RBSProcessHandle`/`RBSAssertion` through RunningBoardServices returns.
   First failure: `memorystatus_control` or `proc_pidinfo` flavour it uses
   returning an unsupported error **[I]**.
5. **Host bridge up and registered (section 4).** Gate: from a child-domain
   probe, `bootstrap_look_up` of `com.apple.CoreSimulator.SimFramebufferServer`
   and `IndigoHIDRegistrationPort` return non-zero ports and an SFB
   `Connect`/`CopyDisplays` round trip succeeds (the display owner's
   `runtime-sfb-probe-sim` already does this in its own domain,
   `tools/verify_runtime_sfb.py`). First failure: `BOOTSTRAP_UNKNOWN_SERVICE`
   (1102) because registration into launchd_sim's domain is the unresolved
   gate owned by the other agent **[V]** (`launch_sim_register_endpoint` error 1).
6. **backboardd.** Gate: Qt viewer receives a frame whose header dimensions
   match the staged `SIMULATOR_MAINSCREEN_*` and the sfb-listener log shows a
   swapchain from a client whose PID is backboardd's; `bootstrap_look_up` of
   `com.apple.CARenderServer` and `PurpleWorkspacePort` from a child probe
   succeed (check-in happened). First failures in order: (a)
   `CAWindowServer _detectSimDisplays` finds no display if step 5 is not
   complete; (b) IOSurface `Method=0` reply missing if sim2host routing is not
   real; (c) `MTLCreateSystemDefaultDevice` → `com.apple.metal.simulator`
   lookup unless `XsimCASoftwareSim.dylib` is injected through the job's
   `EnvironmentVariables` (`DYLD_INSERT_LIBRARIES`), which needs the verified
   loader interposition-policy correction **[V]**; (d) aux Mach vector
   messages from the CA/XPC path (unaccepted) **[V]**.
7. **SpringBoard.** Gate: the viewer frame changes from backboardd's blank
   composite to a layer tree (non-uniform pixels) and `bootstrap_look_up` of
   `com.apple.frontboard.systemappservices` succeeds. First failure:
   RunningBoard refuses the `UnderlyingDarwinRoleUI` assertion (step 4), or
   a blocking lookup of `com.apple.lsd.mapdb`/`com.apple.splashboard.launchimage`
   — add that job to `jobs/` and repeat.
8. **Input.** Gate: `verify_qt_indigo.py`-style pointer events reach
   `com.apple.iohideventsystem` (backboardd) and SpringBoard reacts (pixel
   change). First failure: SimHIDSystem fell back to the plain event-system
   client (0x5c40) because step 5's `IndigoHIDRegistrationPort` was absent
   **[V]** for the fallback site, **[I]** for the symptom.

## 4. Where the Qt display bridge connects

- **Point in the sequence:** between step 4 and step 6, i.e. after
  launchd_sim and runningboardd are alive and *before* the backboardd plist is
  placed in `jobs/`. backboardd calls `SFBConnectionCreate` during
  CAWindowServer initialisation and spawns SimHIDSystem from
  `BackBoardHIDEventFoundation startHIDSystem` (0x2e2e0 → SimulatorClient
  spawn 0x2e35b) during start-up **[V]**; a late registration would be seen
  only after a `KeepAlive` respawn **[I]**.
- **Host processes (Darling parent domain, display owner's binaries):**
  `xsim-display --socket <sock>` (Linux Qt), then
  `iosurface-remote-server --service com.apple.IOSurface.Remote`, then
  `sfb-listener com.apple.CoreSimulator.SimFramebufferServer <sock> …`
  (readiness string `presentation listener ready`), then the Indigo
  registration receiver/`indigo-input-bridge` **[V]** (`tools/verify_runtime_sfb.py`
  lines 86-124; `native/display/*.c` headers). They register with real MIG418
  per-user context (`native-display-progress.md`, `$EV/host-per-user-register-v3`)
  **[V]**.
- **How backboardd's SimFramebuffer gets its server port.** Two routes:
  1. Name lookup: `__SFBGetServerPort` 0x95a0 → `bootstrap_look_up(bootstrap_port,
     "com.apple.CoreSimulator.SimFramebufferServer")` 0x95d7 **[V]**. The
     task's bootstrap port is launchd_sim's domain, so the host send right
     must be registered *into that domain* (CoreSimulator does this for
     plugin endpoints via `launch_sim_register_endpoint`; the profile's
     `requiredHostServices` list does not contain this name **[V]**,
     `$RT/../profile.plist`). This is the gate the other agent is fixing.
  2. Pre-seed: an injected platform-7 constructor obtains the parent right
     (`com.apple.CoreSimulator.host.bootstrap_port` through the child's
     modern bootstrap, then bounded legacy MIG404 lookup in the parent) and
     calls `_SFBSetServerPort` 0x9533 exactly once (it `mach_port_insert_right`s
     with `MACH_MSG_TYPE_COPY_SEND` 0x13 and releases the old right; setting
     the same port twice returns before unlocking) **[V]**. `SIMULATOR_FRAMEBUFFER_FRAMEWORK`
     must be the platform-7 `$CS/…/SimFramebuffer.framework/SimFramebuffer`
     path (UUID `2558E10E-…`), already staged **[V]**.
- **HID:** `SIMULATOR_HID_SYSTEM_MANAGER` = SimulatorHID bundle directory →
  `NSBundle bundleWithPath:` → `principalClass` `SimHIDSystem` →
  `initUsingHIDService:error:` → `bootstrap_look_up("IndigoHIDRegistrationPort")`
  0x5584 → 24-byte registration (bits 0x1413) carrying the guest receive
  right; events then arrive as 160-byte Indigo records at byte 32 **[V]**.
  Route 1 again needs the name in launchd_sim's domain; route 2 is
  `XsimHIDHostSim.dylib` with `xsim_hid_host_use_parent_port(parent_right)`
  before HID initialisation, which redirects only the 0x5589 return **[V]**
  (`.cache/native-display/indigo-system-probe-manifest.json`). The child's own
  `com.apple.iohideventsystem` check-in is untouched **[V]**.
- **IOSurface.Remote** is reached by XPC with sim2host enabled, not by
  `bootstrap_look_up`; the display owner's `XsimIOSurfaceHostSim.dylib`
  resolves the endpoint in a standalone domain, but child-to-host XPC routing
  under launchd_sim is unverified **[V]** (native-display-progress.md).

## 5. Deferrable for a first SpringBoard frame

| Item | Reason it can wait |
| --- | --- |
| `com.apple.CoreSimulator.bridge` (overlay job from `$CS/Resources/Platforms/iphoneos/Library/LaunchDaemons`) | Pasteboard/accessibility/host-support; its `/usr/libexec/CoreSimulatorBridge` is absent from the extracted iphoneos resources (only watchos/xros/appletvos copies exist) **[V]**. |
| `com.apple.iokitsimd` (`/usr/sbin/_iokitsimd`, 113-byte script) | Used only when `IOS_SIMULATOR_IOKITSIMD` is set **[V]**. |
| `com.apple.mobilegestalt.xpc` | libMobileGestalt contains no reference to the service name (string scan) **[V]**; answers come from environment **[I]**. |
| `configd_sim` | Needs host `com.apple.SystemConfiguration.configd` (profile `requiredHostServices`) **[V]**. |
| `securityd`, `trustd`, `tccd`, `installd`, `containermanagerd*`, `lsd`, `splashboardd`, `fontservicesd`, `iconservicesagent`, `TextInput.kbd`, `pasted`, `dasd`, `locationd`, `assetsd`, `nsurlsessiond`, `biomed` | On-demand MachServices; none is referenced by backboardd; SpringBoard references them but can be started reactively (step 7) **[V]** for references, **[I]** for tolerance. |
| All 9 LaunchAgents, all LaunchAngels, `Developer/Library/LaunchDaemons/com.apple.testmanagerd` | Not referenced by the three UI binaries **[V]**. |
| SpringBoard plist entries `LimitLoadFromHardware`, `_LimitLoadFromClarityMode`, `_ForceHardMemoryLimit`, feature-flag `com.apple.systemstatus*` services | Ignored or conditional in launchd_sim **[V]**; leave the original dictionary intact (rule 1). |
| backboardd services `com.apple.libEDR.Notification`, `com.apple.hid.PencilHaptics`, `com.apple.AttentionAwareness`, `com.apple.lightsourcesupport.lightstate`, `com.apple.backlightd`, accessibility names | Declared by backboardd itself; no client is in the minimal set **[V]**. |
| `logd`, `diagnosticd`, `syslogd` | See §1 row 1d. |
| `BinaryOrderPreference`, `Child`, `ChildDefaults`, `CheckedAllocationsPosixSpawnFlagsGlobal` | Already omitted and configuration parses **[V]**; the checked-allocation flag would route through an absent weak symbol (§0). |

## 6. Unknowns this read-only pass could not close

1. Whether launchd_sim loads `LimitLoadToSessionType=System` jobs in its
   domain (notifyd, cfprefsd.system, logd) and what it does with
   `UserName=mobile`/`_distnote`/`_logd` without setuid.
2. Whether child-to-host XPC (`xpc_connection_enable_sim2host_4sim`) for
   `com.apple.IOSurface.Remote` works once endpoint registration into
   launchd_sim's domain succeeds; the SFB and Indigo lookups are plain
   `bootstrap_look_up` and are covered by that registration, IOSurface is not.
3. Which process-identity, memorystatus and aux-Mach providers runningboardd
   and backboardd actually exercise first; only the libdispatch firehose
   `proc_pidinfo` abort is captured.
4. The exact device-type environment encoding (`SIMULATOR_MAINSCREEN_PITCH`,
   `SIMULATOR_CAPABILITIES`) CoreSimulator emits; values exist in the
   `.simdevicetype` profile but the serialisation was not disassembled.

## Status note (2026-12-03)

Lines 1–398 above remain the historical bringup plan anchor (`line 167` records
`XsimCASoftwareSim.dylib` declining Metal on `QuartzCore`, which `backboardd`
still uses today). For current post-acceptance Metal v1 progress — Steps 1–2b
component/trace milestones on `com.apple.metal.simulator*`, offline
`metal2vulkan`/Mesa `lavapipe` readiness, and the unbuilt Steps 3a/3b and 4
roadmap — see [docs/metal-plan.md](metal-plan.md).
