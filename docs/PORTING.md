# Direct Linux Simulator port

The goal is a real Apple iOS Simulator runtime executing as Linux processes,
with its screen and input connected to a Linux GUI. The user accepts any actual
Apple Simulator version and prefers Qt or Rust for the display bridge. A macOS
VM and a drawn imitation of the iOS screen do not satisfy the goal.

The [current blocker index](metrics/current-blockers.md) is the authoritative
short navigation for current dependencies, passed scopes and frozen receiving.
The current balance is 110 new / 96 cleared / 14 remaining. Acceptance check 3
passes by coordinator decision recorded in commit `2c5cf03c`: original
SpringBoard's home screen appears in the Qt window, with the window, original
processes and graphics transfer path captured in
`.cache/evidence/display-springboard-frames-20261109-r4/report.md`.
That capture used the display container's headless Xvfb; the app icons remain
SpringBoard's placeholders. R9 displayed the viewer on the user's desktop and
kept the minute clock and presentations updating after kernel `0faf6d92`.

Real Qt pointer taps now reach original SpringBoard and start app launches.
The named-create HID queue (`hiddrop`), FrontBoard workqueue delivery
(`bootstrapstall`) and Settings focal-role trampoline spawn (`role1spawn`)
blockers were measured and cleared in r11, r13 and r14 respectively. The
current goal path is acceptance check 4 → `xpcproxyexec`: runningboardd's
Settings request reaches original xpcproxy_sim, whose `posix_spawn` of
Preferences fails with 45; the proxy exits 78. No Settings UI appears. Dataless
iopolicy 2 is the predicted refused attribute; kernel `cb54fdc0` is being
measured in r15, with no result included here. See
`.cache/evidence/display-springboard-launch-20261109-r14/report.md`.
Checks 1, 2 and 4 remain open; no new acceptance is decided.

The futex workloop lock and warning rate-limiting reduce SpringBoard CPU from
about 644 % to 80 % and home time from 34m50s to 12m47s in the paired run;
R13/r14 second boots reach home in about 13–14 min. This is performance
progress, not a blocker clear; the baseline host conditions differed. See
`.cache/evidence/perf-springboard-cpu-20261109-r1/report.md`.
The startup minute timer delivered 497.8 s late, iconservicesagent SIGSEGV,
the one SpringBoard SIGILL from semaphore RPC ECOMM in the close hook, and
Spotlight's unadmitted Darwin role 6 remain uncounted side items.

The narratives below retain their original dates, evidence and ownership. Earlier
SQLite waits, nil stateControl and forced-shutdown requirements describe their
historical compositions, not the current assignment. Use the index before choosing
a run and [the coordinator workflow](coordinator-workflow.md)
when qualifying observers. The gate table and acceptance anchors remain below.

## Volume-ID constructor and exact FSNode error, 2026-10-28

The selected URL reaches authenticated CoreServicesInternal createVolumeIDValue
at0x1980b with a zero32-bit input at attributes+0x70. Its actual caller return
is AL1/null. The field's capture name does not identify a backend device.
FSNode calls _LSMakeNSErrorImpl with NSOSStatusErrorDomain/-10813 and returns
that exact error object through its caller slot. Registration later returns-10813;
matching codes alone do not prove the final error-object conversion. The selected
URL's preparer, textual path and mount identity remain unsampled. Static zero-store
and MountInfoGetMountID branches are preparation for that capture, not a diagnosis.
See `.cache/evidence/bootstrap-volume-id-producer-20261028-r1/report.md`.

The CF error-out argument is nonnull and its pointee null, correcting earlier
prose without changing the raw receipt. Twenty qualification and45 affected
checks pass. Both binds reverse; accepted3935360/start3106252 passes settled31
and independent owner/Mach checks after retained membership failures. Candidate
3934892/start3035926 remains a zombie. No backend, count or acceptance change.

## Actual user return and volume-property failure, 2026-10-28

Original userContainerURL returns its decoded InternalDaemon path and a nonnull
object to the saved external caller. Its first observed registration resource,
NSURLIsDirectoryKey, returns AL1/non-null from CF and FSNode. The first failed
FSNode request is _NSURLVolumeIDKey: CF AL1/null value, then FSNode AL0/null and
a nonnull caller error object. Actual _LSFindOrRegisterBundleNode EAX-10813 and
the fresh registration log are separate evidence. The volume-property producer
and error construction remain unmeasured; no CSI/FILEID/CFData claim follows.
See `.cache/evidence/bootstrap-user-resource-result-20261028-r1/report.md`.

Qualified observation spans the user return,26 resource calls and registration
return. Fresh system reply body equality passes; fresh user equality and separate
user error output remain unmeasured. Fifty focused tests pass. Both binds reverse
and accepted3934447/start2962481 passes settled/independent checks after retained
membership refusals. Candidate3933980/start2895464 remains a zombie. No ledger or
acceptance check changes; next measures the missing volume value and FSNode error.

## Original container payload and later registration diagnostic, 2026-10-28

On unchanged800519f4/bprp, qualified observation captures original lsd's System
container path for com.apple.lsd. The raw frame cell1 is not a decoded status.
All4260 user-manager reply body bytes match lsd's4352-byte receive at offset24,
followed by Mach0. The outer observer detaches eight seconds before this reply;
decoded user output/error and resource API consumption are unmeasured. Lsd then
logs registration-10813 for MobileCoreTypes.bundle before cleanup. This is a
fresh diagnostic, not a sampled API return or proof of CSI/CFData consumption.
See `.cache/evidence/bootstrap-container-result-20261028-r1/report.md`.

Both binds reverse, candidate stops, accepted3866341/start2793324 passes settled
and independent owner/Mach checks after a retained immediate membership failure.
Final39 focused tests pass; interrupted broad discovery is not a full-suite pass.
No ledger or acceptance check changes. Next spans decoded user return and the
following resource API result in one authenticated original lsd lifetime.

## Raw platform return and manager continuation, 2026-10-28

Bootstrap receives frozen diagnostic c2b8c013 as complete composition800519f4
on new owned bprp, changing only the two adapters over corrected28610be8.
Authenticated system and user managers each call call2/flavor30/target82/arg0/
size4 and return raw-45. PID/TID/sequence, monotonic pairs and mapped caller
bytes join the raw results. Both managers continue on their request threads into
container filesystem operations. The public return registers and numeric active-
platform fallback are not dynamically sampled. Validator ACCEPT/crypto_error0/
valid1 and four audited IDENTITY0 replies preserve successful scoped identity.
Outer container reply, resource registration and CSI consumption remain unmeasured.
Evidence: `.cache/evidence/bootstrap-platform-return-20261028-r1/report.md`.

Genuine helper spawn0/child47/wait0/status0 precedes cleanup. Both binds reverse
and the candidate stops. Immediate accepted-membership verification fails;
final-settled and independent owner/Mach checks pass on3864016/start2674499,
with ten providers,72 assets, inventory/accounts, bridge and quiet census.
Final42 focused tests pass. Historical timeout/raw-22 and all GUI acceptance
checks remain unchanged. Next captures the matching outer container reply.

## Fresh scoped identity success and remaining platform observation, 2026-10-28

On unchanged receiving composition28610be8, the isolated pinned validator accepts
original lsd in1.8107seconds and fresh live validation records crypto_error0/valid1.
Two audited IDENTITY requests now return0 with22-byte com.apple.lsd copyout.
Preserved historical requests are joined to raw-22 twice. The earlier timeout
remains unexplained; no prerequisite, policy or timeout change is justified.
Platform errno45 persists. Pinned original consumer instructions retain an active
platform fallback, but raw syscall arguments/return and its dynamic effect remain
unmeasured. The manager continues into xattr102/sandbox-extension78 diagnostics;
outer container/resource/registration results remain unmeasured. See
`.cache/evidence/bootstrap-client-identity-20261028-r1/report.md`.

Both binds and211 links reverse. Fresh accepted server3862419/start2095088 passes
providers/assets/inventory/accounts/bridge/Mach/census checks. Final33 tests pass.
A tested frozen kernel diagnostic handoff is needed for raw platform and validator
launch/wait correlation; the successful scoped identifier behavior is preserved.
This result changes no ledger count or GUI acceptance check.

## Corrected-provider parent and identity boundary, 2026-10-28

A reversible authored overlay-link correction restores the original parent and
lsd on receiving composition28610be8. The failed numeric wrapper directly reports
exec ENOENT through brip/ios-mount-root; relative links preserve host escape and
recover authenticated original launchd_sim, helper spawn0/wait0/status0, original
lsd and containermanagerd_system. The manager then reports unsupported pidinfo
flavor30 and platform lookup45, followed by client-identity failure. Original lsd
receives NOT_CODESIGNED for its system-container request before cleanup. Raw
proc_info arguments/return and the later signing-identifier query are not joined;
these diagnostics do not establish one backend cause or any fabricated status.
The literal corrected attribute request remains unmeasured. Evidence is
`.cache/evidence/bootstrap-receiving-parent-start-20261028-r1/report.md`.

All211 links and both binds reverse exactly. Fresh accepted
server3861105/start1892234 is verified, with provider/assets/inventory/accounts/
bridge/Mach/census checks passing. Final29 focused tests pass; failed synthetic
debugger qualification is retained and no original attach occurs. Kernel must
identify the actual platform/client-identity producer before assigning a repair.
No ledger count or GUI acceptance changes.

## Original runtime mount staging, 2026-10-28

The later namespace capture corrects the initial open/stat inference below.
Original lsd first reopened the covering overlay, inode98/device159. A reversible
post-start bind above that overlay makes its next request reopen the read-only
FUSE runtime root on fd22, inode1/device126, statx mask0x17ff and FSID0. It takes
the common FILEID/PARENTID mask0x06000000 rejection at adapter0x2e74 to0x3483;
fork rejection is not reached. Resource false/null and registration-10813
persist. Internal table-slot selection and authenticated CSI decoded consumption
remain unmeasured. Both staging layers are reversed and accepted85fc6aad/r45/v83
is verified. See `.cache/evidence/bootstrap-lsd-attribute-boundary-20261028-r1/report.md`.

A reversible read-only exposure of the genuine runtime under retained b54p
advances the same volume-node resource request past ENOENT: original lsd6899
records openat fd14 and statx0, then adapter ENOTSUP45, resource false/null and
NSOSStatusErrorDomain/registration-10813. getfsstat supplies the host mount names
during volume lookup. Individual required attributes remain unmeasured; no provider
semantics change. Staging is reversed. Evidence is
`.cache/evidence/bootstrap-lsd-mount-path-20261028-r1/report.md`. All four GUI checks and metrics stay unchanged.

## Original agent user-container reply and registration boundary, 2026-10-28

Bootstrap's fresh run authenticates original lsd923/start552965 and agent
containermanagerd1072/start574549. Agent KQ137 consumes the later userContainerURL
request and replies before cleanup;4260 payload bytes match,4352bytes copy out,
and Mach returns0. Receive options0x700420e, request ID0x40000000/288bytes and
userContainerURL's caller chain are measured. Registration then succeeds at
NSURLVolumeURLKey and fails at the volume node's NSURLFileResourceIdentifierKey
lookup, returning false/null before original registration-43 with Cocoa260/POSIX2.
The later resource-identifier diagnostic joins that request to successful path expansion and Linux openat of `/mnt/DATA/xsim-linux-cache/b54p/mnt/DATA/xsim-linux-cache/runtime26-mount`, flags 0x2a0000, returning ENOENT. The first missing component is b54p/mnt. See `.cache/evidence/bootstrap-lsd-resource-identifier-20261028-r1/report.md`. No repair or later mask support is established. Keep the separate
Cocoa256/POSIX45 directory-enumeration diagnostic distinct. See
`.cache/evidence/bootstrap-lsd-user-container-20261028-r1/report.md` for original
identity, queue/reply, restoration and test evidence. No backend change, metric
clear or GUI acceptance follows.


## Previous bootstrap system-container exchange, measured 2026-10-27

Original containermanagerd_system826498/start11384374 and original
lsd826441/start11375055 are independently image-authenticated. The manager
consumes lsd's system-container queue and replies with a com.apple.lsd path;
4352-byte copyout and Mach return0 precede unload by179.031seconds. The4072
sampled payload bytes overlap exactly. Functional service ownership is proved;
bootstrap_check_in's return register and the container API return pointer are
unsampled. Lsd continues, then waits in a later call38 with options/ID/caller
unknown. Agent containermanagerd's original exec/check-in and that later
user-container exchange remain unproved. Its post-unload error is cleanup;
a pre-cleanup Cocoa256/POSIX45 directory-enumeration diagnostic has no captured
concrete failing call. Registration observation has zero events, so no fresh
volume-resource lookup or registration-43 result is claimed.

One original run, no replay, exits0 with no watchdog signal. Accepted85fc6aad/
r45/v83 restoration and post-suite provider/72asset/full22inventory/accounts/
bridge/census checks pass on historical server826794/start11415300. The exact
observer bytes pass11 focused tests and the retained954-test zero-skip suite;
the raw whole-tree stability receipt still records four documentation changes.
Today's later committed hook/launcher changes are outside that full-suite claim.
Offline recovery preserves source bytes, verifies the request/reply join and
reruns11 focused tests. Fifty-five permission-denied manifest entries remain
unverified. See `.cache/evidence/bootstrap-container-manager-startup-20261027-r1/report.md`
and `.cache/evidence/coordinator-recovery-bootstrap-20261028-r1/report.md`.
Next is original agent authentication and the live user-container request/reply.
All prior closed windows/stops remain; no backend repair, ledger clear or GUI
acceptance follows. Display's caller-only initializer comparison remains unmeasured.

## Previous original lsd-start validation, 2026-10-27

The tested account data is staged on candidate b54p/frozen6ae15b23. The genuine
Darwin1000 request now records original launch_sim_spawn returning0/PID43.
The child joins Linux622988/start10097259 and a verified original launchctl
image with argv start com.apple.lsd. It is sampled waiting in recvmsg, and
the helper records no launch_sim_waitpid return before command exit1 after
121.931 seconds. Command exit1 is not errno1. Original lsd startup/first
failure/exit remain unproved, and the exact Darwin request is unknown.

The one authorized window is1/1 closed after275.228143/600seconds, with one
request and no replay. Accepted85fc6aad/r45/v83 is restored on server623111/
start10109361. Settled strict checks pass ten providers,72assets, all22 equal
inventory entries and bridge35539/start232788, with no original/tracer
survivor. Earlier startup-member refusals remain separate and unchanged.
Account configuration is retained. See
`.cache/evidence/bootstrap-lsd-account-data-validation-20261027-r1/measurement-summary.json`.

The retained join identifies the child's final mach_msg_overwrite as a
24-byte header-only send to launchd_sim/task19/KQ58. Cleanup later interrupts
the receive. Its message ID and caller are unknown; event-channel processing
does not prove a start handler or reply. See
`.cache/evidence/bootstrap-launchctl-post-spawn-20261027-r1/report.md`.
Next is minimal bounded header/caller capture preparation with a synthetic
signal/fault check, no original attach or new live authority. This is original
launchctl progress, not proof that lsd runs. Metrics remain69/60/9 and all
four GUI checks stay false; display and kernel-aux remain parked.

## Earlier council and host prerequisites, 2026-10-27

Fresh Kimi's additional authorized window is now 1/1 closed after 251.070
seconds, with no replay. One direct Darwin-1000 request printed the original
liblaunch_sim spawn call; the command exited 1 after 121.654 seconds without
spawn/PID/wait returns. Original lsd startup, operation-4 passage and getuid's
provider remain unproved. The candidate account/home configuration did not
establish startup. Kimi then hit `Go usage limit exceeded` and returned no
final verdict. The coordinator preserved the retained facts and stopped under
the user's no-substitution instruction. The user now authorizes GLM 5.3 to
finish recovery and retained-result analysis on Z.ai because Go is exhausted;
all original windows remain closed.

Kimi's initial accepted-server recovery failed the output-path check. GLM10
completed it using fresh bootstrap-owned paths. Accepted server 621153/start
9090800 now passes final, settled and post-analysis strict checks on
85fc6aad/bootstrap-r45-prefix/v83, with ten providers, 72 assets, all 22
inventory entries and bridge 35539/start 232788. No original or tracer
survives. The retained request waits on host Darling launchd before sending
the simulator spawn message; a related host child dies before exec, with
its exit reason unknown. The per-user MIG identity remains an inference.
The receive ends with MACH_RCV_INTERRUPTED, not a timeout error. See
`.cache/evidence/bootstrap-glm10-kimi-recovery-20261027-r1/coordinator-addendum.md`.
GLM11 built an authored host-only client but reached Z.ai's five-hour capacity
before its live transaction. The provider names reset time 2026-10-28 02:32:10
without a timezone. Go is also exhausted. The client and static reconstruction
are preserved under `.cache/evidence/bootstrap-glm11-host-lookup-20261027-r1/`;
Codex then ran that single authored transaction on the accepted host. It
measures lookup1099, context0/port2307, and no final lookup return before
timeout exit124 after61.384 seconds. The new per-user launchd job reports
exit3; its exact exit site and pre-exec lifetime remain unproved. Cleanup
passes on unchanged server621153/start9090800 with10providers/72assets,
all22inventory entries and the bridge. See
`.cache/evidence/bootstrap-host-lookup-codex-20261027-r1/report.md`.
The distinct root account probe now measures getpwuid(1000) and its UID0
control both returning NULL/ENOENT. Installed root file lookup selects
/etc/master.passwd, absent in the actual host mount view. The earlier child
exit site remains unproved. See
`.cache/evidence/bootstrap-host-pwlookup-codex-20261027-r1/report.md`.
The real master.passwd/passwd/group correction passes the unchanged account
probe and is retained. After the bounded Darling package-origin check, the
host lookup now completes in3.400431 seconds:1099, context0/port2563, then
1102 UNKNOWN_SERVICE for the unregistered control. Cleanup passes on the
unchanged accepted owner. Per-user Linux lifetime/images and exact exit site
remain unproved. See
`.cache/evidence/bootstrap-host-account-validation-codex-20261027-r1/report.md`.
A concrete one-request/600-second original lsd-start proposal is ready under
`.cache/evidence/bootstrap-lsd-account-data-validation-20261027-r1/`; it has
no authority or counter yet. All earlier original windows remain closed.
No metric or GUI clear follows.

## Previous council bootstrap validation, 2026-10-27

The user's one direct Darwin-1000 window sends a genuine lsd-start request
without the optional prelookup gate. The helper command exits 1 after
122.524 seconds without recorded spawn/wait returns. Original lsd startup,
operation-4 passage, getuid provider and the next lsd operation are unproved.
Receiver authentication refused before attachment; the existing direct
unobserved fallback ran, with no weakened identity check.

The original window is 253.990 seconds and 1/1 closed, no replay. Accepted
85fc6aad/bootstrap-r45-prefix/v83 is restored on server 620265/start 8498100;
settled strict checks, ten provider hashes, 72 assets, all 22 inventory entries
and bridge 35539/start 232788 pass. Immediate transient hostlaunchctl refusals
remain separate. All prior budgets/sources/providers remain unchanged.
Evidence: `.cache/evidence/council-lsd-start-20261027-r1/sol/measurement-summary.json`.
No metric or GUI acceptance clear follows. The user's next conditional
authority assigns fresh Kimi K3.1 Pro one additional direct window, following
recording of this outcome and accepted restoration. No further question is
required for that approved window.

## Previous bootstrap validation, 2026-10-27

R57 spends the user's separately authorized corrected-caller window and
closes after 9.533 seconds, 1/1 used with no replay. The unchanged numeric
wrapper verifies actual Darwin UID/GID 1000, with Linux root unchanged.
The helper's gate directory is real Linux owner 1000, but its published
`ready` record is owner 0. The strict controller refuses before GO; no
corrected original start request, policy result, getuid binding or lsd
startup is measured. The original r56 policy blocker below is not cleared.

Four focused suite-v1 tests pass on exact new evidence-local controls;
the synthetic fixture missed the dual-credential publication ownership.
Tracked source is unchanged and the exact 938-test zero-skip receipt is
reused. Accepted 85fc6aad/r45/v83 is restored on server 3809632/start
7769871. Later strict checks pass after separately preserved transient
host launchctl refusals, with ten hashes, 72 assets, full 22-entry
inventory and no originals/tracers. R54 3/3 and r56 1/1 budgets remain
byte-identical. Metrics stay 69/60/9; all four acceptance checks stay false.
See `.cache/evidence/bootstrap-matching-caller-live-20261027-r57/report.md`.
Next is separately scoped helper publication/component proof; another
original window requires new explicit authority. Downstream holds remain.

## Previous bootstrap receiver measurement, 2026-10-27

Bootstrap r56 spends the user's explicitly authorized single additional
receiver window (<=600 seconds; r54 stays closed at 3/3 with its budget
hash unchanged) and identifies the receiving operation behind 0xc001.
Original launchd_sim's operation-4 domain policy callback returns 1 (EPERM)
at handler result site 0x100027090, whose retained bytes store the
out-error, skip the spawn/import path at 0x100027241 and OR the value with
0xC000, sending the 36-byte direct error reply (id 804, retcode 0xc001,
output PID null). The captured distinguishing values are audit-token euid
word 0, uid word 0, pid word 23 (the helper's NSpid), capability-probe
result 0, receiver getuid() 1000 and domain uid 1000; the getuid return
site encodes `cmp [audit+4],eax; setne`, so the inequality between the
request's audit EUID word 0 and the receiver's getuid 1000 is the last
comparison before the callback returns. Dispatch at 0x100027279 is never
reached and no original lsd starts (helper exit 78, outer 1/PID -1). No
entitlement, signing, ABI or backend cause is inferred; the
setne-to-return micro-step awaits offline same-image verification.

The window is closed at 1/1 with no replay. Accepted 85fc6aad/r45/v83 is
restored on server 2603670/start 7080333; the three in-round strict-owner
refusals were the transient host `launchctl bootstrap -S System` startup
member, and the unchanged strict check now passes, with ten provider
hashes, 72 assets, all 22 inventory entries, no original/tracer survivors
and candidate b54p retained as a zombie. The focused observer test passes;
the 935-test zero-skip full suite and qualification receipts are reused on
unchanged tracked source. Display and kernel-aux lsd stay parked. Metrics
remain 69/60/9 and all four acceptance checks remain false. Evidence is
`.cache/evidence/bootstrap-spawn-receiver-20261027-r56/measurement-summary.json`
with `glm7-finalization-20261027-r1/` receipts. No further window or replay
is authorized.

## Historical measured narratives

### Earlier r47/r36 navigation snapshot

Current daemon-lifecycle measurement r47 passes the activated six-job shutdown and
retained-prefix relaunch gate. Two normal windows record actual parent exit with raw
status 0 and child statuses 15 for notifyd, RunningBoard and distnoted, and 0 for both cfprefsd
instances and logd. Host unload takes 1.617789 and 3.323432 seconds at the unchanged
deadline. A separately labeled third diagnostic, with a collector handoff before unload
on the same graph, captures all six call 7 returns 15, public wrappers return 0 with
output 15, all original child waits and parent exit with raw status 0 in 9.881139
seconds. Its extended hold is not normal-gate proof. Measured shutdown-worker pauses
total at least 7.794514 seconds; r46's SIGKILL sender and exact parent failure remain
unresolved because they do not recur. No failing backend request/result or backend
change is claimed. Retain composition 85fc6aad, bootstrap-r45-prefix, v83, server
3425339/start 3007288, real power bridge and startup device/data. After cleanup, 765
sequential tests pass with zero skips and owner checks pass. Startup Status,
held work and all four GUI acceptance checks remain unchanged. Evidence is
`.cache/evidence/bootstrap-shutdown-tail-20261025-r47/report.md`.

The reconciled [current blocker inventory](metrics/current-blockers.md) separates
current measured dependencies, held work and stale historical Status lines. Its
historical balance is 68 recorded new minus 58 cleared, or 10, after one bounded
original unload-survival clear in r47. This is not a count of current unique bugs.
Bootstrap r36 consumes three controller slots with one actual
original window and one attachment. SpringBoard is in a current busy callback
while preparing authenticated `PRAGMA journal_mode=WAL;`, but an observer guard
failure leaves intermediate Pager/UnixFile/inode reads unsaved. The separately authenticated open
applicationState.db FD is not joined to that connection. Actual lock request,
range, result/errno, queue/Mach identity, backend and holder remain unknown. Two
later controllers refuse before original load, first for missing output topology
and then because the live census adds iokitd. The corrected d51abb3f observer
passes qualification/review but never executes on an original. No fourth
controller runs. Final-3 owner checks pass 20/20 on unchanged server
3238691/start 4346428 and retained providers. Natural lsd SIGSEGV, SpringBoard's
post-cleanup raw 139 and seven explicit original cleanup signals stay separate.
The r35 no-hit traces and r34 concurrent waits/semaphore panic remain historical
evidence. Evidence is `.cache/evidence/bootstrap-sqlite-lock-20261024-r36/report.md`.
The parent integrated suite remains pending. No original gate, provider, metric
or acceptance check advances; kernel validity r6, signing and mapdb stops stay held.

## Earlier: SpringBoard aborts while loading its application list

Frozen composition `a3ad1953` changes only the installed `display/sfb-listener` executable to `cd5ed9f7` over retained v83 `255d73dc`, using display handoff `b50f3f30` and new short prefix `bootstrap-v84-prefix`. One untraced window lasts 900.506 seconds after registration. First original backboardd 2334632/start 2314645, Darwin 61/generation 95, survives the whole observation. Its 292-byte SimulatorHID check-in, message 1/segment 14, receives segment 18 and an independent session UUID while CAWindowServer retains its rendering swapchain. The following display query is answered. Backboardd logs no throw and has no natural exit or SIGSEGV. This clears the measured connection assertion; the original GraphicsOrientation value and its actual application remain unobserved.

Original SpringBoard 2334630/start 2314608, Darwin 59, reaches display control, creates its system-shell scene and enters `_completeStartupAfterMainSceneConnect:`, `SBMainWorkspace` and `FBSystemService` initialization. It then raises `NSInvalidArgumentException`, reason `*** -[__NSSetM removeObject:]: object cannot be nil`, from `-[SBApplicationController _loadApplications:remove:]` at VM `0x2ed627`. Its printed original frames authenticate through live map_files hashes. Launchd records its first SIGABRT at 2026-10-23 23:40:38.930894 UTC, 421.297 seconds after registration. The nil input's producer is unmeasured. Natural original exits and their launchd timestamps are in `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/measurement-summary.json`. The six exact survivor SIGKILLs and the parent's directly observed cleanup SIGKILL are recorded separately in `original-exit-signals.json` beside it; cleanup exits use recorded command/proc timestamps because the original launchd_sim was already stopped.

Qt captures show waiting text and later black, with zero original SFB exports, Qt receipts or original pixel payloads. The post-exit capture is `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/frame-after-springboard-exit/qt-window.png`; it is a viewer window without original-pixel provenance. Indigo accepts first backboardd's registration. The first original SimulatorHID mapping has SHA `0647ca27`; map_files fstat matches canonical-file fstat, with the separate Btrfs maps-device discrepancy preserved. No debugger attaches. All 440 unit tests pass before measurement in 189.627 seconds. All 20 post-run owner checks pass. Controller and recovery exit 0; no original or managed survivor remains. Retain composition `a3ad1953`, prefix `bootstrap-v84-prefix`, logging configuration `device26-bootstrap-v84-r13/ui/configuration-numeric`, server 2334379/start 2305058 and power bridge 46064/start 105206 with its inhibitor. All four acceptance checks remain false.

## Earlier: backboardd throws while SimulatorHID initializes touch-service properties

One original replay with libobjc's own logging records backboardd throwing an NSException from SimulatorHID's `SimHIDMainScreenTouchServiceCallbackProvider setProperty:value:service:` dispatch_once block, cold.2 return VM `0xdb85`. BackBoard's persistent HID property update calls it. The runtime prints 31 frames; its exception name/reason and actual property value are unobserved. Datamigrator exits 0 at 352.148 s, backboardd SIGSEGV at 384.273 s and SpringBoard SIGKILL at 438.252 s. The authenticated namespace guard permits the full requested interval, ending after both exits at 438.823 s. SpringBoard logs duplicate-class diagnostics and no throw. Qt shows waiting then black with zero original exports. This narrows the existing UI fault and clears no gate.

RuntimeRoot frames have live map_files hashes. The external SimulatorHID hash comes from a surviving replacement with the same mapped device/inode; fstat's device differs, so strict first-process authentication remains incomplete. Display receives the assertion site and this limitation in `.cache/evidence/bootstrap-backboardd-exception-log-20261024-r12/display-handoff.md`. All 440 tests pass before measurement; settled owner checks pass 20/20 after cleanup. Retain v83 composition `255d73dc`, prefix `bootstrap-v83e-prefix`, logging configuration `device26-bootstrap-v83e-r12/ui/configuration-numeric`, server 1070483/start 2074946 and power bridge 46064/start 105206. All four acceptance checks remain false.

## Earlier: persisted migration metadata skips the long second-boot pass; UI still fails

Frozen v83 composition `255d73dc` preserves original cfprefsd's first PrototypeTools preference, 146 parsed bytes, and 7285 bytes of migration metadata through both replay cleanups. The migration plist SHA is `8f5686fc4d34516158dca103534bcadba30df94faa91c4ca19d37749cffdcc5e`, LastSystemVersion is `23F77`, and DMLastMigrationResults.success is false. The first window lasts 1750.529 seconds. Its initial datamigrator exits 0 after 1227.003 seconds; all recorded wrapper results and exit signals remain in the evidence. First backboardd and SpringBoard exits are SIGSEGV at 1459.161 s and SIGKILL at 1509.769 s. The first listener exports 3125 presentations, including 3119 matching partial updates, all matched to Qt receipts and fresh paints. Authenticated captures show progress and black.

The conditional second replay reuses the same prefix and server without reinstalling. Its measured window is 600.703 seconds for a nominal 600-second bound. SpringBoard first spawns at 36.700 seconds. No migrationpluginwrapper spawns; the two completed datamigrator checks take 59.887 and 47.528 seconds and exit 0. A third check and replacement SpringBoard are still advancing near the boundary. This is a bounded skip of the 1227.003-second plugin pass, despite the stored false success flag. Backboardd still exits SIGSEGV at 292.865 and 507.837 seconds; SpringBoard exits SIGKILL at 343.379 and 558.672 seconds. SFB checks in and creates swapchains but exports no frame. Qt shows only `Waiting for a runtime framebuffer`, captured at `.cache/evidence/bootstrap-v83-20261023-r10/frame-second-waiting/qt-window.png`. The capture has the viewer and original process identities; no original payload exists to hash. No home screen, app, input effect, fault site or backlight-service return is established.

Both controllers, unregister/unload commands and recovery complete with exit 0; no original or managed survivor remains. Cleanup records six exact original SIGKILLs in the first replay and seven in the second. The second parent has directly observed Linux wait status 9/SIGKILL. The first parent was reaped before its passive status read, so its exact exit signal remains uncaptured rather than inferred. No debugger attaches to an original. Twelve original Apple images authenticate by hash and mapped device/inode. All 439 unit tests pass with 0 skips in 191.127 seconds using normal TMPDIR and bootstrap-only container fixtures. All 20 owner checks pass before this commit. Retain prefix `bootstrap-v83-prefix`, server container 1736292/host 2343219/start 1651494, live executable SHA `f6a7f7d9`, and power bridge 46064/start 105206 with its inhibitor. No other owner's container is entered or changed. Evidence is `.cache/evidence/bootstrap-v83-20261023-r10/final-summary.json`. The remaining preference clear is counted once on 2026-10-24, one cleared and zero new, 11 remaining. The second-boot gate adds no metric delta. All four acceptance checks remain false.

## Earlier: some original preference bytes persist; migration completion and UI still fail

Bootstrap composition `a0fa6129` adopts server-only release `33e0b408` over `b2202604`, on `bootstrap-v82-prefix`. The first PrototypeTools plist still disappears after 15.010 ms although original cfprefsd's call 12 replies 0. Later real writes and renames persist Accessibility, EmojiPreferences and Preferences plists with 92, 85 and 241 parsed bytes. The final subject diagnostic has 95 authenticated original replies of 0, no drops and one separate readiness EBADF record. This clears the bounded no-preference-bytes obstacle. The next failing CoreFoundation instruction remains untraced.

The original replay lasts 1752.754 seconds after registration. Datamigrator exits 0 at 1571.499 s, after 1252.057 s and fifteen wrappers with eleven exit-0 results, one SIGSEGV and three SIGKILLs. The migration-completion plist still has only create/delete cycles and no bytes after completion or cleanup, so the conditional second boot is not run. Backboardd exits SIGSEGV at 1595.231 s and SpringBoard SIGKILL at 1645.871 s; the fault site and kill sender remain unobserved. All 3357 successful exports, including 3348 matching partial updates, reach Qt receipts and fresh paints. Captures show progress, black, then progress again from replacement backboardd. No home screen, app, input effect or backlight-service return is established, and all four acceptance checks remain false.

Bootstrap retains v82 and its live server 953/start 105289 after exact cleanup and 20 passing owner checks. The reboot-lost power bridge is replaced by user-systemd-managed bootstrap bridge 46064/start 105206 with its inhibitor. No other owner's container is entered or changed. The evidence is `.cache/evidence/bootstrap-v82-20261023-r6/replay-summary.json`; exact captures, image hashes, exit records and the preserved UNQUALIFIED exception-capture state are beside it. All 436 unit tests pass on unchanged source with normal TMPDIR and fresh fixture evidence; both earlier environment-related failed runs are preserved. Final closure is `.cache/evidence/bootstrap-v82-20261023-r6/final-summary.json`.

## Earlier: integrated provider completes migration; original UI processes then fail

Bootstrap composition `b2202604` combines integrated kernel release `ca313a28`
and display listener handoff `4809c9d6` over accepted `227055fc`, on the new
short `bootstrap-v80-prefix`. One untraced original replay lasts 1856.524 seconds.
Datamigrator exits 0 at 1555.231 seconds after registration, after fifteen
wrappers, with no darlingserver panic. The server remains live after cleanup.
This is a bounded advance past the previous migration-time server failure,
without a general semaphore-fix claim.

Original cfprefsd's first preference write still creates and deletes an empty
plist, now after 23.325 ms. No preference bytes persist. Fanotify records 114
creates and 114 deletes with no MODIFY event or queue overflow; fresh reads
find no migration plist. Launchd starts another datamigrator generation within
the same replay. The condition for a separate short second boot is not met.

The exact fourth partial rectangle exports successfully. One listener serves
3641 successful original exports, including 3632 qualifying partial updates,
all matched to Qt receipts and fresh paints. Captures show a progress bar,
then an original black frame after migration, then progress again from a
replacement backboardd. No home screen, app or input effect is established.

Original backboardd exits SIGSEGV at 1571.808 seconds and SpringBoard exits
SIGKILL at 1627.036 seconds. The fault PC and kill sender are uncaptured, and
the available launchd, info-level server log and runningboardd outputs do not
name the sender. No debugger attaches. Absence of a SpringBoard SIGTRAP does
not establish `_prepareBacklightServices` passage. Its earlier backlight
assertion is not proved passed, and all four acceptance checks remain false.

Evidence, original image authentication, lifecycle records and Qt captures are
under `.cache/evidence/bootstrap-v80-20261023-r3/`. Bootstrap retains the new
composition with server container 436571/host 939615/start 17809395 and power
bridge 215275/start 5065655. No other owner's container is entered or changed.

## Earlier: original SpringBoard reaches the backlight assertion after migration

One original replay on unchanged provider `227055fc` directly captures
SpringBoard progressing from a logging-related futex wait into
`_prepareBacklightServices`, then executing BacklightServicesHost's original
`int3` at VM `0x7170a`. The stopped PC is `0x7170b`; the original image SHA,
mapped inode/device and 64 live bytes match. Its saved return PC and original
branch identify the nil `_displayStateControl` assertion. The field and
`stateControl` return are not directly sampled, and the assertion's entitlement
text is not proof of a missing entitlement. No CA reply or memory port is
recaptured. The existing memory-entry/state-sharing implementation stays stopped.

Datamigrator exits 0 at 1248.6 seconds. The exact observer passes the required
isolated signal, int3, fault and detach cases before attaching at 1249.7.
The direct main-thread trap occurs at 1260.8. GDB later aborts internally while
handling further signals after a thread exit. Three completed snapshots survive;
there is no final GDB result, completed SIGILL snapshot or clean detach.
Launchd separately records a SIGTRAP exit. The executor lasts 19.0 seconds,
including 12.9 seconds in completed stopped captures, so observer effects remain
unisolated. No repeated full migration runs just to repair the observer.

The passive preference record again shows 74 create/delete cycles, 17 names and
no writes or persisted migration plist. This round does not trace Sandbox call
12. SFB creates its swapchain but sends no presentation, and Qt retains its
waiting text. One incidental key event reaches Indigo without a screen change.
All four acceptance checks remain false. No bootstrap staging fix is proved,
and no kernel/display implementation brief is resubmitted.

The first controller attempt stops before loading any original because a
transient owned iokitd changes its immediate baseline. Both attempts and their
cleanup remain recorded. The only original replay cleans up successfully on
the same server. Owner checks pass 21/21 with nine live baseline processes,
72 defunct and no tracers; all 17 recorded round handles are inactive.
Evidence is `.cache/evidence/bootstrap-springboard-state-20261022-sol-r1/final-summary.json`.
Receiving capsule `bootstrap-springboard-state-20261022-sol-r1-receiving-v1`
retains the source, qualification, complete snapshots and debugger failure.
Its separate verification and post-freeze inventory are beside the evidence.
No provider, gate row or metric changes.

## Original cfprefsd's Sandbox call 12 subject is its process credential, UID and GID 1000

Bootstrap adopts the independently reviewed v78 Sandbox subject diagnostic (kernel provider
`60e2e171`, bootstrap composition `cf16325b`) on a new prefix for one short original replay
with no debugger. A probe warmup first proves the trace ready. Original cfprefsd
1765652/start 15027271 (Darwin 184, image `ab021660`) then sends its first call 12 at
207.0 s. The quiescent trace holds 36 completed records, none dropped. The selected record,
sequence 2, joins the Linux thread 1766493/start 15032000 (Darwin TID 219), process birth
105, task generation 228 and credential version 1. It carries argument bytes
`19000000000000000201000000000000` (fd 25, mode 0x102) and raw reply -78/value 0. The server
selects the process credential, with no thread override. Its real, effective and saved UID and
GID are all 1000. Groups and membership are unknown, and the profile state is NONE, which is not
an access grant. All 35 cfprefsd records carry the same subject.

This is a component diagnostic. No call-12 backend, authorization, preference persistence,
frame, Qt screen or input result follows. The rollback restores provider `227055fc`, the v75
prefix, its exact host metadata, the power bridge and its inhibitor. A stale zombie
`.init.pid` is set aside first. Final owner checks pass 20/20. Evidence is
`.cache/evidence/bootstrap-cfprefsd-sandbox-subject-v78-20261023-r1/final-summary.json`;
the receiving capsule `bootstrap-cfprefsd-sandbox-subject-v78-20261023-r1-receiving-v1`
has snapshot `96b7df0a`. The SpringBoard blocker above is unchanged. No gate row or metric
changes, and all four acceptance checks remain false.

## Earlier: original cfprefsd's captured preference writes fail at Sandbox call 12

On unchanged provider `227055fc`, prefix `bootstrap-v75-prefix` and server
container 1678442/start 10005962, bootstrap runs one original replay with one
qualified GDB observer on original cfprefsd and a passive fanotify recorder on
the v42 preferences directory. The observer arms hardware sites only. Its exact
bytes first pass three isolated synthetic cases with SIGRTMIN+1, an int3 trap, a
fault, detach after the request and detach on a SIGINT time bound.

Original cfprefsd (container 1693088/start 10578916, Darwin 3102) is the writer.
For two writes of `com.apple.PrototypeTools.plist` at 214 s, CoreFoundation's
`cacheFileInfoForWriting` creates the plist under its final name (Linux `openat`
with `O_CREAT`, fd 25) and resolves it with `F_GETPATH` (result 0). It then calls
`sandbox_passthrough_access(25, 0x102)`, which original libsystem_sandbox sends
as `__sandbox_ms("Sandbox", 12, {25, 0x102})`. One darlingserver request returns
raw -78, errno 78 (ENOSYS, XNU `bsd/sys/errno.h:211`). cfprefsd replies
`Path not accessible`, and its cleanup's `unlinkat` deletes the empty plist
(result 0). Nothing is written, renamed or synced. The observer stays attached
29.3 s and detaches cleanly; cfprefsd keeps running with TracerPid 0.

Across the whole replay, fanotify attributes all 74 create/delete cycles in the
directory, over 17 plist names, to that cfprefsd process, with no write, rename
or temporary file. Original datamigrator exits 0 at 1188 s. cfprefsd creates and
deletes `com.apple.migration.plist` at 288.6, 1177.4, 1181.3 and 1181.4 s.
Those four cycles were not debugger-captured; the same Sandbox cause is an
inference. No completion plist persists.
Original SpringBoard runs from 38 s to cleanup at 1801 s without the SIGTRAP seen
in the v75 replay, for an unmeasured reason. SFB checks in and creates its
swapchain at 224 s, no presentation arrives and Qt shows only its waiting text.

The captured calls establish no bootstrap staging or path correction. The
documented darlingserver Sandbox backend supports only call 2
(`docs/sandbox-none-backend.md`); measured call 12 returns error 78. Kernel receives
interim capsule `bootstrap-preference-write-20261022-r1-kernel-receiving-v2`,
manifest `48832d7ab7e81e1d3a3c3cebfee2607aa82ea90aa3d58b3a74a1a96bc22f2e95`. The
server branch, cfprefsd's Sandbox state and call 12's correct semantics remain
unmeasured. Cleanup unloads and kills six exact original survivors. Final checks
pass 21/21 with nine live and 65 defunct processes, zero tracers and both manager
results 0. Power bridge 215275, its inhibitor and the other owners remain. No
provider, gate row or metric changes, and all four acceptance checks remain false.
Evidence is `.cache/evidence/bootstrap-preference-write-20261022-r1/final-summary.json`.
The full-round capsule is
`/mnt/DATA/xsim-linux-cache/bootstrap-preference-write-20261022-r1-receiving-v1`;
`receiving-verification.json` in that evidence directory records its manifest
SHA and separate verification. Opus failed from capacity after the measured
cleanup. Sol finishes preservation and documentation without a new replay.
The qualified source hashes still match; the working observer directory's
generated Python cache is preserved as an explicit packaging limit in
[bootstrap progress](bootstrap-progress.md). The two frozen interim capsules
remain unchanged. Recovery and final read-only checks are recorded separately.

## Earlier: reused workloop threads let original data migration finish; preference writes never persist

Bootstrap adopts kernel release `d845c816` (receiving capsule `f6159482`) as
frozen provider `227055fc`, which is v70 `a365f493` with only the host and
simulator `libxsim_kernel` adapters replaced (`a4a4361d`, `2ccc49f6`). It runs on a new
47-byte prefix, `bootstrap-v75-prefix`, so a five-digit per-user launchd socket
path needs 85 bytes. One untraced original replay then runs with the real
listener, Qt viewer and Indigo bridge. No debugger or observer attaches.

The thread burst is gone. Through 1200 s after registration, original
launchd_sim creates 77 threads, notifyd 15 and logd 258. The untraced accepted
runs created about 28,000, 32,000 and 29,000. No ten-second window reaches 200
creations, and all 2370 inner IDs the server log covers belong to registered
threads or processes. Median thread lifetimes in notifyd, launchd_sim and logd
were 2.5, 6.2 and 26.7 ms; they are now 88, 15.5 and 9.6 s. `/proc` samples show
long-lived notifyd threads gaining up to 2.76 million voluntary context switches.
Six originals map the `2ccc49f6` adapter, whose live header matches its file.

Original datamigrator spawns at 234 s, runs twelve plugin wrappers (nine exit 0,
one SIGSEGV, two SIGKILL) and exits 0 at 1226 s. The unchanged 94000 guard
estimate peaks at 2463. The completion does not reach disk. The v42 preferences
directory changes 17 times, once 3.3 s before that exit, but never holds a
plist. A passive inotify watch names the pattern for SpringBoard's later writes.
Each plist is created under its final name, opened at size 0 and deleted about
56 ms later with no write or rename, then retried (32 cycles). The failing call
and the writer process are unmeasured.

Original SpringBoard exits by SIGTRAP 8 s after migration ends, then 104 to 108 s
into each of four relaunches. The site was not re-captured; its last capture is
nil stateControl after a null memory port in the CA display-state reply. No SFB
presentation arrives and Qt shows only its waiting text. Two uncontrolled Qt key
events reached backboardd's Indigo port; nothing on screen could change.

The agent harness stopped the replay command at its 30-minute background limit,
1771 s after registration, before the controller's cleanup ran. A recorded
recovery unloads (exit 0), kills five exact original survivors and removes the
host jobs and round sockets. Final checks pass 21/21 on server container 1678442,
host 3781358/start 10005962, with nine live and 58 defunct processes, zero
tracers and both manager results 0. Power bridge 215275, bus `:1.4848` and its
inhibitor remain. The independent review of `6bebc39`
(`.cache/evidence/review-workloop-lifecycle-6bebc39-20261022-r1/summary.json`)
reports one low fork-child nice finding and no blocking regression.

Evidence is `.cache/evidence/bootstrap-workloop-lifecycle-v75-r1/final-summary.json`.
Frozen receiving `bootstrap-workloop-lifecycle-v75-r1-receiving-v1`, manifest
`fa1c2161c713ffebe5bd73e6345da7dbe06bb489d55c6167fb1ffd0735180016`, has 478
verified read-only payloads with no extras. No gate row or metric changes, and
all four acceptance checks remain false. Stopped kernel briefs stay stopped.

## Earlier: rate-triggered captures trace the thread burst to one adapter thread per delivery

The server's own thread check-in lines account for every inner namespace ID in
both earlier 94,000-ID runs, with none unaccounted. Notifyd, logd and
launchd_sim create about 32,500, 29,400 and 28,300 short-lived threads in each.
Both bursts start about 151 seconds after registration, after the earlier
130-second replays had stopped.

One bounded original replay on unchanged provider `a365f493` reproduces the
burst 153.0 seconds after registration. Captures start only after the direct
namespace counter grows at least 20 IDs/s in three consecutive five-second
windows. The target must also create at least 10 threads/s in the server's
lines and pass a read-only readiness probe. Three captures record 207 notifyd,
170 logd and 323 launchd_sim creations, matching the server's own counts in
each window. All are CLONE_THREAD clone3 calls made by the accepted simulator
adapter `0b8e5007`. Callback workers come from manager's `pthread_create`, VM
0xc3d4, `native/workloop.c:801`. New managers come from creator, VM 0xbb70,
line 839. Every job carries one delivered event. Notifyd receives 104-byte
messages on port 0x1103. Logd and launchd_sim receive workloop thread requests,
and launchd_sim also receives messages on port 0x1d03. Each delivery costs one
new Linux thread.

Live call-site bytes match the mapped file but are identical in both adapter
variants. In each capture the first 4096 live adapter bytes equal the simulator
file and carry iOS-simulator platform 7, differing from host `754ac4f0` at all
406 positions. Tracing slows notifyd and logd by 24 to 36 percent, and they
recover after detach. Their thread counts track each other in every
window, and that link is unexplained. The Apple senders remain unnamed.

Kernel receives this measured path for review against XNU's idle
workqueue-thread reuse (`bsd/pthread/pthread_workqueue.c:3001-3029`). No
provider change, kernel implementation, restart, Blocker change, gate advance
or metric change occurs, and all four acceptance checks remain false. Final
checks pass 20/20 on unchanged server container 1658756, host 3406975/start
8940172, with nine live and 66 defunct processes, zero tracers and both
manager results 0. Evidence is
`.cache/evidence/bootstrap-burst-creation-20261022-r1/final-summary.json`.
Frozen receiving `bootstrap-burst-creation-20261022-r1-receiving-v1`, manifest
`1a86da0c234a18da68ac647445b1b28d80a37452d465859d34f9b1ae94790d72`, has 9801
verified read-only payloads in 85 read-only directories, with no extras.

## Earlier: short task-creation captures leave the high-rate burst unobserved

Three bounded attachments across two short original replays record eleven
launchd_sim thread births in one eight-second window, then zero births in
later eight-second launchd_sim and logd windows. Each of the eleven clone3
events has CLONE_THREAD, the same original process Tgid and a joined exit 0.
Actual child inner IDs 104 through 114 match the direct counter's complete
103-to-114 increase inside that first window. No process birth is captured
in the armed windows. This does not reproduce the historical high-rate burst.

Eight saved frame chains map to the accepted simulator adapter's callback
worker creation at VM `0xc3d4`, source `native/workloop.c:801-802`. Three map
to workloop-manager creation at VM `0xbb70`, source line 839. The installed
simulator variant is `0b8e5007`, even though its loaded path is named
`libxsim_kernel.dylib`. The source hash matches accepted build provenance.
Direct live adapter bytes were not retained after a device comparison refused
them. The mapping-based attribution uses inode/path, installed hashes before
and after, exact frame links and frozen simulator disassembly. The lower
Linux creation frames have matching accepted image hashes and live bytes.

The selected-image observer corrects that diagnostic limitation and passes
isolated signal, trap, fault and bounded-detach tests before the later captures.
Logd is still a single thread in disk sleep, so its mapped original image does
not prove main entry. Passive direct-counter controls and the three captured
windows do not establish the cause of the earlier high rate, a material
reduction or a safe completion window. The first controller's logging error
and its curtailed passive-after interval remain explicit in the records.

One authorized same-prefix restart preserves provider and exact user data.
Final checks pass 20/20 on server container 1658756, host 3406975/start 8940172,
with nine live and 59 defunct processes, zero tracers, matching 10/72/14 hashes
and both manager results 0. The power bridge, inhibitor and other owners remain.
Evidence is `.cache/evidence/bootstrap-thread-creation-20261022-r1/final-summary.json`.
Frozen receiving `bootstrap-thread-creation-20261022-r1-receiving-v1`, manifest
`5bc8f17771fa904f8e459fefe5c83372d6d65f7890e5f83943cd7f124106d0cc`, has 6824
verified read-only payloads and directories, with no extras.
Bootstrap must observe sustained direct allocation growth and original daemon
readiness before another short creation-stack capture. Kernel receives the
measured paths for review only. No provider change, kernel implementation,
Blocker change, gate advance or metric change occurs. All four acceptance
checks remain false, and stopped kernel briefs remain stopped.

## Earlier: original runtime thread IDs consume the bootstrap observation window

A read-only audit of frozen completion capture `3d19f883`, followed by a
bounded live control, finds no proven bootstrap correction or safe completion
window. Of 494 original-run PID samples, 348 select non-leader Linux threads.
Original launchd_sim remains Darwin process 48 while one of its Linux threads
reaches inner ID 93972, only 2.495 seconds before the estimated 94000 guard
ends the run at 94363. The earlier untraced replay independently records an
actual inner ID of 93800 near its stop. The exact creating call paths and
final allocation counter remain uncaptured.

The guard estimates an inner namespace counter from the largest visible
thread ID and the outer namespace's `ns_last_pid`. A 39.415-second live control
shows that eighteen frozen polling commands consume no inner IDs while this
estimate rises by 103. Three existing manager helpers consume six IDs and
return both manager results 0. Passive intervals add four process IDs; a
23.012-second follow-up identifies periodic host iokitd respawns. This proves
an estimate error, without establishing a useful completion window. No new
original replay, debugger attachment, guard change or server restart follows.

Accepted host launchd `cedfb834` contains the new-anonymous-caller comparison
against 100000 at VM `0x10001ec93`, matching build source `core.c:1719-1747`.
It is a host userspace check. No captured branch joins historical result 1105
to it, and it is not a proven Linux or Darling kernel ceiling. The next
measurement needs the responsible compatibility owner to join original-process
thread creation to its creating call path. Stopped kernel briefs stay stopped.

Final live checks pass 20/20 on unchanged server container 1552040, host
3125917/start 8553290, with nine live and 56 defunct processes, zero tracers,
matching 10/72/14 hashes and both manager results 0. Power bridge
215275/start 5065655, its inhibitor and other owners remain unchanged.
Evidence is `.cache/evidence/bootstrap-pid-window-20261022-r1/final-summary.json`.
Frozen receiving capsule
`/mnt/DATA/xsim-linux-cache/bootstrap-pid-window-20261022-r1-receiving-v1`,
manifest `4e5d46bd22b0f76e0c7ad85cc760c42a79541bff5dc9cbe871de968632ca6eb2`,
has 5504 verified read-only payloads and no extras. The SpringBoard Blocker,
gate rows, metrics and all four acceptance checks remain unchanged. Completion
write, reply, synchronization and persistence remain unmeasured.

## Earlier: original migration completion capture ends before completion

One qualified capture on unchanged provider `a365f493` watches original
datamigrator 1565102/start 8591892, Darwin PID 10631. Its completion entry at
VM `0x100007a23` and DataMigration's `LastSystemVersion` value call at VM
`0x4dfd` have no hits during 973.446 seconds. The later scoped XPC and
synchronization sites are never armed. The unchanged 94,000 PID capture guard
ends the replay at an upper bound of 94,363, before migration finishes.

The observer detaches cleanly. Datamigrator remains alive with TracerPid 0
before unload. Disk inventories before completion, immediately after detach
and after cleanup find no migration plist. This bounded run establishes no
completion write attempt, write rejection, lost write or staging cause.
The earlier cfprefsd ENOENT stays a missing-file read with its client/key
unjoined. The next observable is the original completion method, value call,
scoped reply and synchronization return in a window that reaches completion.

An authorized same-prefix restart preserves provider, data and host power
bridge. Final server is container 1552040/host 3125917/start 8553290, with nine
live and 56 defunct processes, zero tracers, matching 10/72/14 hashes and both
manager results 0. Other owners are unchanged. Three final isolated observer
cases pass; preliminary qualification failures and startup-helper reconciliation
remain in evidence. Broad discovery is withheld because it executes stopped,
unqualified code. The SpringBoard Blocker line, gate rows, metrics and all four
acceptance checks remain unchanged. No provider adoption or kernel fix occurs.

Evidence:
`.cache/evidence/bootstrap-migration-completion-write-20261022-r1/final-summary.json`.
Frozen receiving capsule:
`/mnt/DATA/xsim-linux-cache/bootstrap-migration-completion-write-20261022-r1-receiving-v1`,
manifest `3d19f883d9b29227953c48627d8a7ae22c6b5eb213b0584a2d7c33d566c33f05`,
with 5294 verified read-only payloads and directories, no extras.

## Earlier: original cfprefsd migration preference read reaches the expected host path

Two bounded captures on unchanged provider `a365f493` measure original
cfprefsd opening the v42 preferences directory as fd 28, then failing to open
`com.apple.migration.plist`. Linux `lstat` and `openat` on the expected full
host path return -2, ENOENT. Original `_openat` returns -1, and original
CoreFoundation reads errno 2 after directory-close cleanup. The second capture
returns to `acceptMessage` at VM `0x19309c` with `_actualPath` 0 on that same
source object. It exits 0 in 108.289 seconds. The first capture's bounded
exit 124 and uncaptured later return remain explicit limits.

This closes the read-path operation and errno gap. It does not establish why
completion state failed to persist. The requesting client/key and original
completion write/synchronize result are not captured. No staging correction,
provider adoption or kernel fix is justified. Bootstrap's next action is to
measure that original write, reply and disk outcome. The SpringBoard blocker,
gate rows, metrics and all four acceptance checks remain unchanged.

An authorized same-prefix restart permits these early captures under the
unchanged PID guard. Final server is 1501280/start 8318400, with nine live and
61 defunct processes, zero tracers, matching 10/72/14 hashes and both manager
results 0. Power bridge 215275/start 5065655, bus `:1.4848`, its inhibitor and
other owners remain. Two isolated signal/path/fault cases pass before each
attachment. Broad discovery is withheld because it would execute stopped,
unqualified code. No Qt frame or migration completion is claimed. Evidence:
`.cache/evidence/bootstrap-cfprefsd-path-resolution-20261022-r1/final-summary.json`.
Frozen receiving capsule:
`/mnt/DATA/xsim-linux-cache/bootstrap-cfprefsd-path-resolution-20261022-r1-receiving-v1`,
manifest `74fb67ac`, with 4290 verified read-only payloads and directories.

## Earlier read-only migration diagnosis records an unresolved preferences path

The completed datamigrator run and its later repeat both record the same v42
`data/Library/Preferences/com.apple.migration.plist` with `Path not accessible`
in saved unified log content. Current staging reuses that data root, and this
diagnosis finds no bootstrap deletion or forced-migration request. Original
CoreFoundation emits that reason when cfprefsd's `_actualPath` stays null after
`cacheFileInfo`. At that point its failing filesystem call and errno were unmeasured.
Datamigrator's earlier exit 0 does not prove persisted completion state.

No fix or original replay follows this read-only result. Final owner inventory
passes with server 1396072/start 6541891, the same v70 provider, nine live and
49 defunct processes, matching installed hashes and both manager results 0.
The next bootstrap action is to measure that original cfprefsd path-resolution
failure. The SpringBoard blocker below, gate rows, metrics and all four
acceptance checks stay unchanged. Evidence:
`.cache/evidence/bootstrap-repeated-migration-20261022-r1/final-summary.json`.

## Clean original SpringBoard replay stops at the process-ID capture limit

On unchanged v70 provider `a365f493` and server 1396072/start 6541891, one clean
replay without a debugger repeats the existing bootstrap flow. Original backboardd
[1377] checks in to the SFB listener as LCD and creates its swapchain at 09:29:45
UTC, and original SpringBoard [1371] runs. Data migration starts at 09:30:24, and
twelve wrappers start by 09:45:56, one ending with SIGSEGV and two with SIGKILL.
At 09:46:09 the upper bound on the newest Darwin process ID reaches 94,221, and
the controller's capture limit of 94,000 ends observation. Migration has not
finished, and SpringBoard has not reached its earlier nil stateControl point.
No frame reaches Qt. The SFB listener receives no presentation, and the viewer
shows only its waiting text.

The capture limit keeps cleanup helpers below host launchd's anonymous-job
comparison at 100,000. It is not a gate or a kernel fix, and the link between
1105 results and high process IDs remains a hypothesis. Unregistration, unload
and the exit manager lookups return 0, and seven surviving originals receive
exact-identity SIGKILL after unload. The read-only exit check passes with the
same nine baseline identities and 49 defunct processes. This server's Darwin
process IDs now sit near 95,500, so another replay on it would reach the capture
limit almost at once.

Evidence: `.cache/evidence/bootstrap-v70-acceptance-revalidation-20261022-r1/final-summary.json`.
Frozen capture `/mnt/DATA/xsim-linux-cache/bootstrap-v70-acceptance-revalidation-capture-v1`,
manifest `05b99a5b03ebbbd23ed1b6318d943ea6a1e10105ac56b6339a314cb6f5dfaeed`, holds
4607 read-only payloads. The runtime DMG hashes to `e27aaecf`. The last measured
SpringBoard failure below stays the current blocker, and fixing it needs the
stopped kernel memory-entry export. No provider, Apple file, overlay or prefix
changes, and all four acceptance checks remain false.

## Earlier: original SpringBoard receives a null CA display-state memory port

On unchanged v70 provider `a365f493`, original SpringBoard
1381849/start 6499153, Darwin 91088, receives default CA server port 26627,
sends request `0x9d52` for display 1 and receives transport result 0. The
56-byte `0x9db6` reply contains one null port descriptor and length 6.
Original `stateControl` returns 0 at BacklightServicesHost VM `0x683e`, with
the caller chain reaching `_prepareBacklightServices`, SpringBoard VM
`0xd7f89`. Launchd records this original's SIGTRAP at 05:36:56.335479 UTC.

Separately, original backboardd 1283275/start 6341504, Darwin 90, receives
`0x9d52`/display 1 in original QuartzCore. Within that handler scope it calls
`mach_make_memory_entry_64` with size 6, address `0x7c37ac84c000`, permission
`0x500003`, task 259, parent 0 and initial object 0. It receives 46, size 6
and object 0, then constructs a null-port, length-6 reply. The staged
backboardd job assigns `com.apple.CARenderServer` to this process.

The two measurements are different transactions, about 134 seconds apart.
The server request's sending task and cross-task right identity are not
joined. They prove the production six-byte export refusal and, separately,
the original client's null-port reply and nil return. They do not prove that
this particular export produced this particular client reply. No entitlement
denial is measured. Both use compatibility server 1283049/start 6323154,
binary `21c09915`, with the accepted provider and production job environment.

All three original attachments are used. Backboardd's four-site observer
completes a bounded detach. The first client attachment fails before arming
because QuartzCore is not mapped yet. The final client attachment verifies
the exact live PID/start, both original image hashes, inodes and slides before
using the unchanged qualified observer; it exits 0 in 31.216 seconds.
The server observer's launcher OS wait status is unavailable, while its raw
179.815-second result and detach are complete. Controller and cleanup failures
remain explicit in [bootstrap progress](bootstrap-progress.md).

The first 600-second clean attempt ends before SFB check-in or migration,
with no original debugger attachment. Its naturally observed dead server,
panic log offsets, complete runtime log, failed manager namespace and the
43.919-second synthetic-suite/runtime overlap are separately frozen as
`bootstrap-v70-cadisplay-service-failed-clean-v1`, manifest `c99054df`,
2253 read-only payloads. No cause is inferred from overlap or timeout alone.
Authorized same-prefix/provider recovery precedes replay 2, which runs after
all synthetic work finishes. Fifteen migration wrappers include one SIGSEGV
and one SIGKILL; datamigrator exits 0 and untraced SpringBoard [84] SIGTRAPs.

Final cleanup exposes semantic manager results 1105 despite helper OS exit 0.
One final baseline-only recovery restores **server 1396072/start 6541891**,
nine live processes, 41 defunct processes, TracerPid 0, matching 10/72/14 hashes
and both manager results 0. The same host bridge 215275/start 5065655, bus
`:1.4848` and bootstrap inhibitor remain. Namespace handles are preserved before
each recovery and released afterward. No original replay follows the last one.
The completion audit briefly sees host iokitd 1396232/start 6638686 and fails its
exact nine-process check; the process disappears before a passive identity read.
No signal or restart is used. A fresh completion check exits 0 in 1.265 seconds
with the same nine identities, 41 defunct processes, zero tracers, manager results
0 and matching hashes. Its raw records and both audit failures are separately
frozen in `bootstrap-v70-cadisplay-service-completion-v1`.

The unchanged code passes **389 tests, no skips, in 130.322 seconds**. The compact
kernel receiving capsule is
`/mnt/DATA/xsim-linux-cache/bootstrap-v70-cadisplay-service-kernel-receiving-v1`,
manifest `5b4849066487d5167e727f8ed419d97c04f668002bcc867ee76d45323e02d050`,
127 verified read-only payloads with no extras. It includes raw captures, exact
hashes, address/decoder provenance, qualifications and the transaction limit.
The complete round is separately frozen under
`/mnt/DATA/xsim-linux-cache/bootstrap-v70-cadisplay-service-round-v1`, manifest
`4c848aa88ab8c02d0f4f446fcd4f44ffdf35e8b7056d020b470e9af12c4fed45`,
6497 read-only payloads with no extras.
Complete hash/mode/no-extras verification passes for all three snapshots.
Evidence: `.cache/evidence/bootstrap-cadisplay-service-v70-20261022-r1-replay2/final-summary.json`.

No Apple file, provider, overlay or prefix changes. The kernel candidate stays
unqualified and unadopted. Stopped kernel work remains stopped pending legitimate
other-provider resumption after the user's 2026-10-22 06:00 UTC hold. This narrows
the existing blocker without changing metrics counts. All four acceptance
checks remain false; the historical startupInterfaceOrientation call remains
unmeasured, and no rendered iOS screen or input acceptance is established.

## Earlier: original SpringBoard mainDisplay is non-nil and stateControl returns nil

On unchanged frozen v70 provider `a365f493`, original SpringBoard
3096012/start 5978537 (Darwin 61548) returns mainDisplay `0x6000035f0250`, then
stateControl `0x0` on that receiver during `_prepareBacklightServices`.
Four hardware caller sites in original BacklightServicesHost `0241496d` record
raw selectors/returns at VMs `0x6823`/`0x6826` and `0x683b`/`0x683e`.
The original SpringBoard framework `388cafac` caller is VM `0xd7f89`, +0x95.
No Apple instruction, getter, argument, result or general register changes.
The underlying service or entitlement cause remains unmeasured.

Clean, untraced datamigrator exits 0 after 15 wrappers at 04:03:18.595183 UTC;
SpringBoard [100] SIGTRAPs at 04:03:22.864517. Capture 1 fails during setup with no
getter result: an inaccessible host FUSE path is masked by uninitialized signal
state. Both errors remain. The repair verifies mapped backing and records initial
state; five complete synthetic signal/value/fault/setup cases pass before
capture 2. Capture 2 exits 0/107.140 s, detaching after the nil return; launchd records
SIGTRAP shortly afterward. Two of three captures are used. The first replay's
premature post-migration cleanup remains a failed observation.

User-authorized recovery replaces server 3173908/start 5065702, verified gone first,
with **2153313/start 5771360** on the same prefix, provider, overlay and data.
Only server startup receives `XSIM_IOKIT_POWER_BRIDGE`. Original jobs have it,
`IOS_SIMULATOR_IOKITSIMD` and `CA_FORCE_LOCAL_SERVER` absent. Final cleanup restores
nine baseline processes, TracerPid 0, matching 10/72/14 hashes and the same host
bridge 215275/start 5065655, bus `:1.4848` and bootstrap inhibitor. Both managed
context lookups return 0. Owned masters, observers, viewer, mover and round sockets
are gone; 40 defunct processes remain (entry brief: 36). No new provider or prefix.

The repaired source passes **385 tests, no skips, in 124.110 s**. The earlier
376-test failure remains preserved; display's synchronization repair is separately
committed. The precise historical startupInterfaceOrientation call remains
unmeasured and all four acceptance checks stay false. Evidence:
`.cache/evidence/bootstrap-springboard-getters-v70-r1-replay2/final-summary.json`
and [bootstrap progress](bootstrap-progress.md). Verified early diagnostic:
`/mnt/DATA/xsim-linux-cache/bootstrap-v70-springboard-getters-diagnostic-v1`,
manifest `defcfc024c726e09a9ae1240aa02f1fdafb7d2df2ac380639294fdc8b95d0d0c`,
112 read-only payloads. Its cleanup field records early freeze time; final evidence
records completion. Next: correlate an original state-control service request and
reply before attributing a cause or choosing a provider change.

## Earlier: original SpringBoard on v70: backboardd registers power; SpringBoard traps on a nil display-state controller

Bootstrap verified terminal kernel commit 121c488 and display commit c6fabea, including their
full manifests and raw gates, then composed them over `4028fec0`. Frozen provider
`/mnt/DATA/xsim-linux-cache/bootstrap-power-hid-v70-provider-r1` has 32 read-only payloads,
manifest `a365f493085d5c9b6c94918121448fe8d960702e72ab24d1c611ae120548a1cf`.
It includes server `21c09915`, Indigo `58441f0a` and the real host power bridge, retaining
listener `0e2d2771 --display-name LCD`, IOSurface `076fb4fb` and both adapters. Adoption
finished in the new v70 prefix before recovery; no second prefix or replay was created.

Original backboardd [112], Linux 246126/start 5103639, sends the first HID registration
accepted by Indigo at 202.8 s, checks in to LCD and creates a swapchain. It opens the real
power-root user client and registers IOAppPowerStateInterest at 208.8 s. It stays alive,
untraced, beyond the old SystemWake assertion through the last driver stack scan at
1736.8 s and the later recovery audit. Original logd also registers power. This clears
the measured SystemWake registration failure. One backboardd lifetime ran, so repeated
original HID replacement/retirement is not established by this run. No real host sleep ran.

SpringBoard [106] passes the main-screen-information wait, then waits for original migration.
Datamigrator exits 0 after 14 wrapper runs at 02:04:51 UTC; SpringBoard SIGTRAPs ten seconds
later. Two qualified signals-only captures on natural replacements identify BacklightServicesHost
`0241496d`, `-[BLSHBacklightOSInterfaceProvider initWithPlatformProvider:].cold.1`, source
`BLSHBacklightOSInterfaceProvider.m:234`, called by `-[SpringBoard _prepareBacklightServices]`.
The original `int3` is VM `0x7170a`, with captured SIGTRAP RIP `0x7170b`. Original bytes
resolve `+[CADisplay mainDisplay]`, then `-stateControl`, whose result is stored in
`self->_displayStateControl` and tested for nil. Nil mainDisplay versus nil stateControl
remains unresolved. The assertion's entitlement text is not a measured entitlement denial.
The v67 `startupInterfaceOrientation` nil-CADisplay gate is neither reproduced nor cleared
at its precise call by reaching this different assertion.

Capture 1 wrote two raw snapshots before gdb's internal failure, exit 134, leaving its final
observation incomplete. Capture 2 completed with observer exit 0. Both used the observer
qualified before attach, zero breakpoints and the original signal disposition. The outer
Claude background tool killed the replay at its actual 1800000 ms limit, about offset 1768 s,
before the selected 1963 s end. Normal master-exit and driver-verification records are absent.
Later natural respawns in the retained launchd log are outside the clean driver observation.

Separate recovery preserves every failed attempt, unloads the parent with exit 0 in 20.9 s,
and kills five original survivors by exact PID/start/command/image identity. Endpoint
unregistration exited 1 because Indigo was gone before the helper's service precheck;
managed removals reported no such job. Subsequent job lists and inventories find no original
parent or managed host. Unbound frame/input sockets are removed. The same server
3173908/start 5065702, nine baseline processes with TracerPid 0, 10 installed/72 bridge/14
configuration hashes and host bridge 215275/start 5065655 with its bootstrap inhibitor remain.
365 tests passed without skips in 113.6 s; all covered tool/test bytes still match.

Display's frozen diagnostic capsule is
`/mnt/DATA/xsim-linux-cache/bootstrap-v70-display-state-control-diagnostic-v1`, manifest
`7878beb2820dc67f392201dad5f8f2d92a16d62e4d21b4ea20d7550063e90c41`, 39 read-only
payloads with no unlisted files. Display owns direct mainDisplay/stateControl measurements
in its own container. No frame reaches Qt or actual iOS screen accepts input. All four
acceptance checks remain false. Evidence:
`.cache/evidence/bootstrap-power-hid-v70-r1-recovery-r1/final-summary.json` and
[bootstrap progress](bootstrap-progress.md). The full frozen capture is
`/mnt/DATA/xsim-linux-cache/bootstrap-v70-power-hid-recovered-capture-v1`,
manifest `9e8c181ba4f66ef3aa44746968a9ea6c64734dc8150e8e23119238b1c6f03021`,
1112 read-only payloads, including the interrupted attempts and final live baseline.

## Earlier: original backboardd on v69: one listener serves six backboardd generations; the SIGTRAP stays and a seventh waits in HID start

Display froze listener `0e2d2771` (handoff `239d5448`), which retires a client when its callback port dies. Bootstrap
re-checked the handoff and display's raw before, after and frozen-byte records, then composed it over `20b83771`. The
result is frozen composition `4028fec0` (`.cache/large/bootstrap-listener-recheckin-v69-provider-r1`, 22 read-only
payloads). Only three display payloads differ. Server `85af6719`, both adapters and `XsimIOSurface.dylib` `076fb4fb`
stay, and the listener keeps `--display-name LCD`. It is installed in the new prefix `bootstrap-ui-replay-v69-prefix`
with no host file written. The v68 server was shut down first; the new server is 1876096. 347 tests pass with no
skips.

The gate replay ran with no debugger. Six original backboardd generations, [102], [5518], [7681], [10098], [13717] and
[15835], each checked in to the same listener process (Darwin 56, Linux 3144819), got display `LCD` and created a
swapchain (ids 1 to 6). Each then exited with SIGTRAP. After each exit the listener received the kernel's dead-name
notification and retired that callback before the next check-in. The listener printed one ready line, and no
backboardd exited with SIGILL. In v68 the second check-in stopped the listener and that backboardd exited with SIGILL.
This round did not re-capture the SIGTRAP site. v68's capture put it in SystemWake after `IORegisterForSystemPower`
returned no connection, and that stays the primary blocker, owned by kernel in `xsim-native-aux`.

SpringBoard's main thread waits in `BKSDisplayServicesStart` for backboardd's main-screen information in every scan
that read it. Two generations exit with `exit(255)` after a backboardd exits, and none with SIGTRAP, so the
nil-CADisplay trap is neither reproduced nor cleared. The seventh backboardd generation never checks in. It waits in
original SimulatorHID's `mach_msg_send` of its `IndigoHIDRegistrationPort` registration, and our Indigo bridge never
receives on that port after its first handshake. v68's seventh generation waited at the same place. A full
registration queue would explain this, but the queue state was not read. The coordinator assigned this to display:
`.cache/evidence/bootstrap-listener-recheckin-v69-r1/display-hid-handoff.md`. The server survived, and cleanup
restores the nine-process baseline and the 10/72/14 hashes. No frame reaches Qt, and all four acceptance checks remain
false.
Evidence: `.cache/evidence/bootstrap-listener-recheckin-v69-r1/measured-summary.json`.

## Earlier: original backboardd on v68: the display is named LCD, and backboardd traps in SystemWake's power registration

Display found that original QuartzCore picks a main display only if its name is
`LCD`, and froze listener `5f34f6ab` with a `--display-name` option (handoff
`d6b7d963`). Bootstrap re-checked that handoff and display's raw before, after
and control records, then composed it over `b8875e46`. The result is frozen
composition `20b83771` (`.cache/large/bootstrap-main-display-name-v68-provider-r1`,
22 read-only payloads). Only three display payloads differ; server `85af6719` and
both adapters stay. It is installed in the new prefix
`bootstrap-ui-replay-v68-prefix` with no host file written, and the listener job
gains `--display-name LCD`. The v67 server was shut down first. The new server is
574538. 345 tests pass with no skips.

The gate replay ran with no debugger. No data migration ran this time. The
listener prints `SFB display name: LCD` on each completed check-in. Original
backboardd then exits with SIGTRAP 0.5 to 1.8 s after it creates its swapchain,
in both untraced generations that checked in ([115], [6728]). In v67, under the
old name, backboardd did not exit in the 21 minutes its log covers.

A qualified signals-only trap capture (1 of 3) on a third such generation puts
the trap in SystemWake's
`-[SWSystemSleepMonitorProvider registerForSystemPowerOnQueue:withDelegate:]`.
`IORegisterForSystemPower` returned 0, and SystemWake asserts
`_lock_systemPowerConnection != IO_OBJECT_NULL`. The call comes from
`-[SWSystemActivityAssertion initWithIdentifier:]`, which backboardd's boot UI
overlay code calls with `BKBootUIPresenter`. Which IOKit request fails inside
`IORegisterForSystemPower` is not measured.

SpringBoard never reaches `startupInterfaceOrientation` in this run. Its main
thread waits in `BKSDisplayServicesStart` for backboardd's main-screen
information. It exits with `exit(255)` after backboardd dies, never with
SIGTRAP, so the nil-CADisplay trap is neither reproduced nor cleared. Respawned
backboardd generations also show two host-service limits. The listener keeps one
client, so a second check-in stops it, and that backboardd exits with SIGILL. A
seventh generation stays in HID start. The handoff is
`.cache/evidence/bootstrap-main-display-name-v68-r1/next-owner-handoff.md`.
Kernel now owns the power registration (in `xsim-native-aux`) and display owns
the listener's re-check-in after a backboardd restart (`owner-assignment.md` in
the same directory); the HID wait is not assigned. The server survived, and
cleanup restores the nine-process baseline and the 10/72/14 hashes. No frame
reaches Qt, and all four acceptance checks remain false.
Evidence: `.cache/evidence/bootstrap-main-display-name-v68-r1/measured-summary.json`.

## Earlier: original SpringBoard on v67: runningboardd's relinked attach succeeds, migration finishes, SpringBoard traps on a nil CADisplay

Bootstrap composed kernel v67 (`770faadd`, darlingserver `d84d97b2` to
`85af6719`) over `d3894022`. The result is frozen composition `b8875e46`
(`.cache/large/bootstrap-sync-ipc-relink-v67-provider-r1`, 22 read-only
payloads), installed in the new prefix `bootstrap-ui-replay-v67-prefix` with the
v66 overlay and a byte copy of the v66 bridge. The v66 server was shut down
first. 345 tests pass with no skips, including a new read-only reader of the
adapter's loop table.

The gate replay ran with no debugger. migrationpluginwrapper reached
`job state = running` 330.6 s after registration. Original runningboardd then
attached reply 54291 on three loops in turn, at 331.29, 331.43 and 331.45 s.
Each attach answered 0. No refusal record appears and runningboardd never
exits. The 35 migration plugins ran one wrapper at a time, and datamigrator
exited 0 about 20 minutes after registration.

Original SpringBoard then exits with SIGTRAP about 95 s after each launch (three
generations). A qualified signals-only trap capture shows BackBoardServices'
`BKSDisplayServicesGetRenderOverlayForDisplay` failing its nil-argument check
("Value for 'display' was unexpectedly nil. Expected CADisplay."), called from
`-[SpringBoard startupInterfaceOrientation]` inside `-[SpringBoard init]`.
SpringBoard has no CADisplay, and it commits no CA context. The display handoff
is `.cache/evidence/bootstrap-sync-ipc-relink-v67-r1/display-handoff.md`.

darlingserver panicked (`duct-tape/src/semaphore.c:50`) 0.48 s after the traced
SpringBoard exited. Untraced trap exits did not crash it. The kernel handoff is
`kernel-handoff.md` in the same directory. Bootstrap restarted its own server
(574089) on the same prefix. Runtime hosts reach mask 7; backboardd creates an
SFB swapchain but presents nothing, and no Qt frame arrives. All four acceptance
checks remain false.
Evidence: `.cache/evidence/bootstrap-sync-ipc-relink-v67-r1/measured-summary.json`.

## Earlier: original runningboardd on v66: the BIND refusal is gone at migrationpluginwrapper's check-in; the server now refuses the sync-IPC attach and runningboardd crashes with SIGILL

Bootstrap composed kernel v66 (`2ec5b3d7`) and display's partial-update
listener `d8ffd59c` (handoff `f006273a`) over `0e6667ab`. The result is
frozen composition `d3894022`
(`.cache/large/bootstrap-workloop-worker-creation-v66-provider-r1`, 22
read-only payloads; only the host and overlay `libxsim_kernel` change). It is
installed in the new prefix `bootstrap-ui-replay-v66-prefix`. The v65 server
was shut down first, and no server ran at install. New server
3157100/start 3217015. 342 tests pass with no skips.

The replay had no debugger, and its window was driven by milestones: 1200 s,
covering 858 s after the trigger. A `/proc` sampler on each runningboardd
generation read the refusal record and v66's lineage. migrationpluginwrapper
reached `job state = running` 341.6 s after registration. 0.77 s later,
original runningboardd recorded branch 6: darlingserver's sync-IPC attach
(backend op 1) answered ENOTSUP 45. The port was special reply port 54023,
flags 9, fflags `0x80000100`, in link state 2 (`PORT_SYNC_LINK_WORKLOOP_KNOTE`).
At that point the loop had an active callback and a bound servicer at nice 12.
runningboardd then exited with SIGILL. Six sampled generations repeat the
branch-6 refusal, launchd_sim logs 13 SIGILL exits, and no generation records
branch 8. So v66 clears the donor-nice BIND refusal at the trigger.

XNU relinks a special reply port that is already linked to a workloop knote
(`osfmk/ipc/ipc_pset.c:611-666`, `osfmk/ipc/ipc_port.c:2101-2107,2126-2128`).
Our server answers 45 for any state but `NO_LINKAGE`
(`native/patches/darlingserver-workloop-sync-ipc-backend-v51.patch:335-336`).
The kernel handoff is
`.cache/evidence/bootstrap-workloop-worker-creation-v66-r1/attempt1-kernel-handoff.md`.
Runtime hosts reach mask 7, and no frame arrives. Cleanup restores the
nine-process baseline and the 10/72/14 hashes. All four acceptance checks
remain false.
Evidence: `.cache/evidence/bootstrap-workloop-worker-creation-v66-r1/measured-summary.json`.

## Earlier: original runningboardd without a debugger: no BIND refusal in the window, base nice 12 comes from the host; v66 replay is next

Bootstrap replayed the unchanged v65 composition `0e6667ab` on prefix
`bootstrap-ui-replay-v65-prefix` (server 2447264) with no debugger attached.
A plain `/proc` reader (`tools/sample_thread_nice.py`, fixture tested on the
host and inside `xsim-bootstrap`) sampled original runningboardd 2897677 for
531 s at 5 ms. Attempt 1 exits 0 in 748.3 s, and 341 tests pass with no skips.

runningboardd runs at nice 12 with RLIMIT_NICE 0/0 and no CAP_SYS_NICE, so it
can raise a thread's nice but never lower it. The 12 is the host's: the host's
system76-scheduler sets `/system.slice/*` to nice 12
(`/usr/share/system76-scheduler/config.kdl:62-64`). That includes containerd
and dockerd, so every container process inherits 12.

Thread counts:
- 187 threads in total: 117 first seen at 12, 70 at 16.
- All 70 nice-16 threads came in a 14-second burst while backboardd and
  SpringBoard reached job state running, and each lived at most 1.37 s.
- 65 of them appeared while another thread was already at 16.
- No thread ever lowered its nice.

The refusal record stayed all zeros. This run's migration lifecycle differed
from v65's. The first migrationpluginwrapper exited after launchd_sim
assertions. Its respawn reached service running only 29 s before the window
ended, before the point where v65 refused. The BIND refusal is therefore
neither reproduced nor cleared.

The kernel has since frozen v66 (`2ec5b3d7`, commit c4334e9; component row
below, original replay owed). It creates every workloop manager from one
thread held at the process nice. The next bootstrap integration composes v66
and display's partial-update listener `d8ffd59c` (snapshot `f006273a`) over
`0e6667ab` in a new prefix. That run needs a window long enough to cover
migrationpluginwrapper's check-in. All four acceptance checks remain false.
Evidence: `.cache/evidence/bootstrap-runningboard-worker-nice-v65-r2/measured-summary.json`.

## Earlier: original runningboardd's refused servicer BIND is named: the worker is stuck at an inherited nice 16

Bootstrap adopted the kernel's frozen release `7dc88648` (source commit
3633eaf) over `6c57465e`, as full composition `0e6667ab`
(`.cache/large/bootstrap-runningboard-bind-v65-provider-r1`, 17 payloads).
Exactly three payloads change: darlingserver (`2fb865a6` to `d84d97b2`), the
host adapter (`4a4f8b43` to `630ea141`) and the overlay adapter (`f430671e` to
`84dff9ca`). Host launchd `cedfb834` and every other accepted byte are kept.
The v64 server was shut down first. The new prefix
`bootstrap-ui-replay-v65-prefix` runs server 2447264/start 1884234 (executable
`d84d97b2`). It keeps the seven numeric jobs, the UUID, the v42 data and the
72 bridge bytes.

339 tests pass with no skips, and the observer's rule-10 fixtures pass inside
`xsim-bootstrap` (12 tests). Attempt 1 exits 0 in 715.6 seconds with a
600-second observation. The kernel's frozen request/return observer is the
only debugger on original runningboardd 2614914 (namespace PID 93).

282.7 seconds after the attach, the v64-shape registration (port 75539, a loop
with no active callback, no servicer and a pending request) again answers
**0**. 5.3 ms later the version-2 record (count 1) shows the same loop's BIND
refused again (branch 8, 45), now with its cause:
- server check 6, donor nice below the servicer's;
- the callback request asked for nice 12 (runningboardd's base), and the
  adapter asked Linux for 12, the donor's nice;
- Linux answered EACCES, so the worker (Darling TID 12690) stayed at the
  nice 16 it already had;
- turnstile and base priority are both 0.

The donor is a thread of original migrationpluginwrapper 2624946 (namespace
PID 9407). From 3.8 s to 275.2 s after the refusal it sits in `recvmsg` with no
context switch.

So, unlike the kernel's background-QoS probe, the original's nice 16 does not
come from the request. Which thread created the worker at nice 16 is not
measured. The originals lack CAP_SYS_NICE; RLIMIT_NICE was not read.

No runningboardd fault in the window. The runtime hosts reach mask 7. No frame
arrives, and all four acceptance checks remain false. Cleanup unloads (0,
20.62 s) and SIGKILLs eight originals by exact identity. It restores the
nine-process baseline on server 2447264 and the 10, 72 and 14 hashes. The next
step belongs to the kernel. Evidence:
`.cache/evidence/bootstrap-runningboard-bind-v65-r1/measured-summary.json`.

## Earlier: original runningboardd's synchronous-IPC registration now attaches; the loop's next servicer cannot bind

Bootstrap adopted the kernel's frozen release `67bc8a9c` over `3a6e492f`, as
full composition `6c57465e`
(`.cache/large/bootstrap-runningboard-sync-ipc-v64-provider-r1`, 17 payloads).
Exactly three payloads change: darlingserver (`4f434f95` to `2fb865a6`), the
host adapter (`9af1a306` to `4a4f8b43`) and the overlay adapter (`ad9abf46` to
`f430671e`). The v63 server was shut down first. The new prefix
`bootstrap-ui-replay-v64-prefix` runs server 1598223/start 1611717 (executable
`2fb865a6`). It keeps the seven numeric jobs, the UUID, the v42 data and the
72 bridge bytes.

337 tests pass with no skips, and the observer's rule-10 fixtures pass inside
`xsim-bootstrap`. Attempt 1 ran no original: its driver preflight refused a
stale configuration path. Attempt 2 exits 0 in 565.3 seconds. The kernel's
frozen request/return observer is the only debugger on original runningboardd
1768355 (namespace PID 96).

283 seconds after the attach, the registration that trapped in v63 arrives on
a workloop with no active callback, no servicer and a pending thread request.
It uses the same call chain, from `__dispatch_mach_ipc_handoff_async` through
`__dispatch_sync_ipc_handoff_begin`. The adapter answers it with **0** and
keeps the note. runningboardd does not exit or fault for the rest of the
window (v63: three SIGILL exits).

8.2 ms later, the adapter record (count 1) shows a new refusal on the same
loop: **branch 8, BIND refused, ENOTSUP 45**. The loop's next worker (Darling
TID 12966, Linux nice 16, runningboardd base nice 12) cannot become the
servicer. By the adapter source, that callback is then skipped.

Which BIND check refuses, the donor thread and any runtime effect of the
skipped callback are not measured. The observer was attached for nearly the
whole window.

Both runtime-host constructors reach mask 7. No frame arrives, and all four
acceptance checks remain false. Cleanup unloads (0, 20.68 s) and SIGKILLs
eight originals by exact identity. It restores the nine-process baseline on
server 1598223 and the 10, 72 and 14 hashes. The next step belongs to the
kernel. Evidence:
`.cache/evidence/bootstrap-runningboard-sync-ipc-v64-r1/measured-summary.json`.

## Earlier: original runningboardd's synchronous-IPC ENOTSUP comes from our adapter's loop gate: no active callback, no servicer

Bootstrap adopted the kernel's frozen diagnostic release `042ad5a4` over
`25942cb8`, as full composition `3a6e492f`
(`.cache/large/bootstrap-runningboard-sync-ipc-v63-provider-r1`, 15 payloads).
Only the host and overlay `libxsim_kernel` change (`9af1a306`, `ad9abf46`),
and they change no answer. The v62 server was shut down first. The new prefix
`bootstrap-ui-replay-v63-prefix` runs server 1234601/start 1297128 and keeps
the seven numeric jobs, the UUID, the v42 data and the 72 bridge bytes.

The suite passes 335 tests with no skips. The frozen record observer passes its
rule-10 fixtures inside `xsim-bootstrap`. One measured attempt exits 0 in
563.2 seconds with a 450-second final observation. The record observer is the
only debugger on original runningboardd 1234889 (namespace PID 86).

At the SIGILL (`__dispatch_sync_ipc_handoff_begin.cold.1`, VM `0x38bdf`, rax
45), the adapter's record belongs to the trap:
- count is 1;
- its thread is the trapping thread (Darling TID 19440);
- its port 75279 equals the trapping port in r12;
- it was written 35 ms before the trap stop.

The record shows branch 4, the adapter's own loop gate, with gate mask 6:
there is no active callback and no bound servicer. Owner, servicer and
scheduling priority are 0. The server's eligibility check passed, and the
backend was never asked. The port is a send-once right to a special reply
port with link state 4 (no linkage).

Read-only XNU attaches this shape with no active-callback or servicer
precondition (`osfmk/ipc/ipc_pset.c:611-667`). This rules out the owner gate,
the priority gate and every server-attach refusal. The record describes the
handoff's target workloop, which had no active callback and no servicer. That
is not necessarily the loop the trapping worker was draining; which loop, if
any, the worker served was not measured. Why the target loop was in that state
was the kernel's question (answered in v64, above).

runningboardd exits with SIGILL three times in the window. No frame arrives,
and all four acceptance checks remain false. Cleanup unloads (0, 20.69 s) and
SIGKILLs four originals by exact identity. It restores the nine-process
baseline on server 1234601 and the 10, 72 and 14 hashes. Evidence:
`.cache/evidence/bootstrap-runningboard-sync-ipc-v63-r1/measured-summary.json`.

## Earlier: original runningboardd passes the ownership-wait point and traps on a synchronous-IPC kevent ENOTSUP

Bootstrap adopted the kernel owner's frozen ownership-wait release `fa78e37b`
over its accepted composition `34089d60`, as full composition `25942cb8`
(`.cache/large/bootstrap-workloop-ownership-v62-provider-r1`, 15 payloads).
Only two payloads change: the host `libxsim_kernel.dylib` (`dd0ef838` to
`78eff323`) and the overlay adapter (`d8aec107` to `f6bd98ff`). darlingserver
stays `4f434f95`. The owned v61 server was shut down first, and only then was
the delta installed. The new prefix `bootstrap-ui-replay-v62-prefix` runs
server 682500/start 911554. It keeps the seven original numeric jobs, the
original UUID, the v42 data and the 72 bridge bytes.

The repository suite (332 tests OK, no skips, 74.2 seconds, sources unchanged)
re-qualified the observers on the new composition before attaching. Attempt 1
of the complete driver exits 0 in 1038.6 seconds. Original runningboardd
853379/start 947345 (namespace PID 105) repeats the v61 lifecycle for
SpringBoard 853376 (namespace PID 102, audit version 157). The task-name call
returns 0 with port `0x400b`, the audit token matches, and the forwarded result
is non-nil.

In v61 the ownership-wait trap came about 2 seconds after this point. Here it
does not: runningboardd keeps serving for 124.9 seconds and completes another
client's check-in, process lookup and properties query. Then a workloop worker
thread receives SIGILL at a `ud2` in libdispatch
`__dispatch_sync_ipc_handoff_begin.cold.1` (VM `0x38bdf`). The message is the
same literal, `BUG IN LIBDISPATCH: Unexpected error from kevent`, but the
error is 45 (ENOTSUP). The call came from `__dispatch_mach_ipc_handoff_async`
under `__dispatch_mach_msg_invoke` on the workloop. It registers one
`EVFILT_WORKLOOP` knote with `EV_ADD|EV_DISABLE` and fflags `0x80000100`
(`NOTE_WL_SYNC_IPC|NOTE_WL_IGNORE_ESTALE`). Our sync-IPC backend answers that
registration with ENOTSUP, which is its documented truthful answer when no real
turnstile backend exists. Which of its ENOTSUP branches answered is not
captured.

launchd_sim records runningboardd `exited due to SIGILL` ten times, about once
a minute. The other originals stay alive. Both runtime-host constructors reach
ready mask 7, no frame arrives in 27 samples, and all four acceptance checks
remain false. Completion of SpringBoard's assertion commit is not proven by a
site; it rests on the v61 trap not recurring. This new obstacle belongs to the
kernel workstream.

Cleanup: unload exits 0 in 20.97 seconds, followed by four exact-identity
SIGKILLs. The eight-process baseline on server 682500 is restored plus the
runtime FUSE daemon, and the 10 installed, 72 bridge and 14 configuration
hashes match. Evidence: `.cache/evidence/bootstrap-ownership-v62-r1/measured-summary.json`.

## Earlier original runningboardd acquires SpringBoard's task-name right and traps on a kevent EACCES

On the frozen composition `34089d60` (accepted `ee66a3dd` plus the kernel
owner's task-name policy delta `957ec8dd`, only `/usr/bin/darlingserver`
changing) and the v61 prefix, original runningboardd 179476/start 142862
(namespace PID 96) now passes the point that blocked it. Its cold initializer's
`sandbox_check(self, "mach-task-name", 0x40000000)` returns 0/errno 0. For
selected SpringBoard checkin 2 (namespace PID 91, audit version 138) the
lifecycle cache misses, addProcess calls `taskNameForPID:91`, the
RunningBoardServices precheck reads cached allowed byte 01 and returns low AL 1,
the real Mach task-name call returns 0 with name port 31499, and `task_info`
flavor 15 on that right returns audit PID 91/version 138, equal to the checkin
token. Task-name object, audit token, addProcess and the forwarded lifecycle
result are non-nil. The task-name sandbox denial is cleared.

About two seconds later another runningboardd thread traps on a `ud2` in
libdispatch `__dispatch_event_loop_wait_for_ownership` with the literal `BUG IN
LIBDISPATCH: Unexpected error from kevent` and cause errno 13 (EACCES). The
frame chain runs from libxpc's connection event handler through
`-[RBConnectionClient handleMessage:]` (activity `acquireAssertionWithDescriptor`),
`acquireAssertionForDescriptor:withReply:`,
`-[RBAssertionManager acquireAssertionWithContext:completion:]` and
`commitBatchWithContext:completion:` into `dispatch_sync`,
`__dispatch_sync_f_slow` and `___DISPATCH_WAIT_FOR_QUEUE__`. SpringBoard's first
assertion request therefore makes runningboardd wait for queue ownership through
a workloop kevent, and the kernel backend answers EACCES. launchd_sim records
`exited due to SIGILL` and respawns runningboardd; each generation dies the same
way about 41 seconds after it is marked running. SpringBoard and backboardd stay
alive waiting. This is a new obstacle owned by the kernel workstream.

The measurement comes from attempt 1, whose host-side driver was killed by a
harness restart while the in-container observer completed and self-detached;
recovery restored the same eight-process baseline and server 44133/start 118084
with 16 installed, 72 bridge and 14 configuration hashes matching. Attempt 2
stopped at preflight because the host read-only runtime mount is absent after
the reboot; a third attempt was not run. No frame arrives and all four
acceptance checks remain false.

Evidence: `.cache/evidence/bootstrap-task-name-v61-r1/measured-summary.json`,
`attempt-1-interrupted.json`, `selected-lifecycle-chain.json` and
`attempt1-recovery/`. See [bootstrap progress](bootstrap-progress.md) for exact
identities, limits and the next bounded work.

## Earlier original process lookup blocked by its task-name sandbox precheck

On the unchanged frozen composition `ee66a3dd` and v59 prefix, original
runningboardd 554401/start 7012284 obtains SpringBoard's properties, resolver
handle and identity. Selected SpringBoard checkin 7 uses actual PID 12354/audit
version 640. The synchronous lifecycle cache misses; addProcess calls
`taskNameForPID:12354`. Its original RunningBoardServices precheck reads cached
allowed 0 with a completed once token, returns low AL 0 and takes the actual
denial branch. Task-name, audit, addProcess and forwarded/lower results are nil.
Four selected scopes agree. Before them, the same original runningboardd's cold
initializer calls `sandbox_check` for self PID 12358, `mach-task-name`, flags
`0x40000000`, and returns -1/actual Darwin errno 78. No sandbox RPC is captured;
the selected scopes never execute the real Mach task-name or task-audit backend.

The observer's immutable snapshots now exactly match all 2118 live SITE records.
The final source-stable suite passes 329 tests without skips in 71.435 seconds.
Attempt 1 stops before original load on staged viewer execute mode; eight
same-hash executable modes and generated plan paths are corrected. Attempt 2
returns 0 in 499.923 seconds, its observer detaches 0, and unload returns 0 in
20.552 seconds. Four exact-identity SIGKILLs restore the same eight-process
baseline and server; 16 installed, 72 bridge and 14 configuration hashes match.
Both constructors reach 1/1/0, no frame arrives, and all acceptance checks remain
false. The existing process-handle obstacle remains open; its next bounded work
is a truthful `mach-task-name` operation on the existing policy backend.

Evidence: `.cache/evidence/bootstrap-lifecycle-v60-r1/measured-summary.json` and
`verified-chain.json`. The frozen result is
`.cache/large/bootstrap-lifecycle-v60-result-capture-r1/snapshot.json`.
See [bootstrap progress](bootstrap-progress.md) for exact
images, separate cold/selected scopes, all attempts, cleanup and proof limits.

## Earlier original manager status and properties passage

The resumed bootstrap owner has adopted full frozen composition `ee66a3dd`,
combining accepted `2ef48088` with qualified status delta `3319cf63` while
preserving bootstrap host launchd `cedfb834`. Exact rollback and stopped
restoration preflights pass. The owned prefix is now
`/mnt/DATA/xsim-linux-cache/bootstrap-ui-replay-v59-prefix`, with matching
overlay/device, seven original numeric jobs, unchanged UUID and v42 data root.
The 72-file display composite remains `24c52c9f`.

Original launchd_sim's selected SpringBoard request now passes the actual status
check. Requestor runningboardd audit PID 94/version 133 is separate from target
SpringBoard PID 90. The exact four-byte query returns 0/`0x24000000`; the
original mask `0x04000000` produces helper low AL 1 and the actual positive
continuation. Five selected parent scopes prove this. Same-run original
RunningBoard routine 712 returns 0 with non-null attributes and properties.
Its resolver and identity are also non-null, but the subsequent lower process
lookup returns nil and `processForAuditToken:` still cannot supply SpringBoard's
process. The inner cause remains unmeasured. The status subgate passes; the
existing process-handle obstacle remains open.

The original driver returns 0 in 589.285 seconds after a 450.193-second final
observation. Unload returns 0 in 20.675 seconds, followed by four exact-identity
SIGKILLs at the cleanup bound. Both observers detach with status 0. The exact
eight-process pre-UI baseline and same server 87/start 6778591 survive, with
16 installed, 72 bridge and 14 configuration hashes matching. The source-stable
suite passes 322 tests without skips in 70.391 seconds. Both runtime-host
constructors reach 1/1/0; no frame arrives and all four acceptance checks remain
false. No clean lifecycle or Simulator GUI is claimed.

Evidence is `.cache/evidence/bootstrap-status-adoption-v59-r1/measured-summary.json`.
The 647-payload read-only aggregate is
`.cache/large/bootstrap-status-adoption-v59-result-capture-r1/snapshot.json`, SHA
`3641a40572c7c2abbc758ce3fda7ddb7650039ecee0eb2f2f9a6e8aef3686213`. Independent chain and
closure review accepts the original passage within its recorded limits.
See [bootstrap progress](bootstrap-progress.md) for original identities, frozen
provider SHA, observer limits, exact commands, preserved historical host paths
and the next bounded lifecycle/task-name observation. The historical filter
checkpoint below is superseded by this resumed measured result.

## Earlier first-filter stop after auxiliary status observations

Technical work stopped after a kernel-agent cybersecurity filter rejection,
under the user's instruction to commit completed work and stop at the first
rejection. No retry, rephrasing or model fallback follows. Only administrative
preservation and checkpoint notes continue. No provider is adopted into
`xsim-bootstrap` and no original manager is replayed.

Before that stop, the auxiliary owner measured public plain and audited
cross-task status queries for unchanged original runningboardd returning 0
with flags `0x24000000`. Natural audited self queries on the original main and
ordinary worker also succeed. The diagnostic provider is `d8dc2c2f`; actual
raw foreign/short/extra-descriptor refusals, continued positive target status,
duplicate-own-main Checkin eligibility retirement and equal 46-descriptor
server inventories are recorded. These are completed auxiliary observations,
not a final released status provider. The original daemon still ends at the
unsupported `memorystatus_control` syscall 440; wrapper success does not prove
daemon initialization.

The source-r3 failed-exec correction and tracked/raw exec lifecycle work remain
preparation without final live qualification. No final source-stable suite or
accepted bootstrap handoff follows. The earlier qualified 316-test suite belongs
to the previous image/verdict component, not these changed status sources.
The existing last auxiliary run records restored host baseline files and a
stopped owner; no fresh shutdown, baseline or test is claimed after the filter.
Existing cross-task evidence is
`.cache/evidence/native-csops-status-v59-aux-run-r7/public-csops-cross-task.json`;
natural main/worker self results are in
`.cache/large/native-csops-status-v59-aux-run-r7/server-component-log.stdout`.
The kernel checkpoint preserves 1393 read-only payloads in
`.cache/large/native-csops-status-v59-filter-stop-capture-r1/snapshot.json`, SHA
`e2bdb8e6180c9c8ba63e29401e33c99a6836b5ffe00ea3f986b48542272cd3ee`.
The administrative summary is
`.cache/evidence/native-csops-status-v59-filter-stop/checkpoint.json`.
See [kernel auxiliary progress](native-kernel-aux-progress.md) for the exact
completed observations and unqualified source limits. Kernel source is committed
as `a31dbefb`; that checkpoint does not qualify the final provider.

Bootstrap's receiving plan remains preparation only. It identifies a full frozen
composition from accepted `2ef48088` plus final qualified deltas, exact rollback,
preserved seven numeric jobs and v42 data/UUID, and fresh observer address/frame
qualification before any attachment. Final provider fields remain unset. The
copied baseline script was never executed, and this receiving dispatch performs
no new bootstrap baseline, tests, observer qualification, live-prefix change or
original replay. The latest measured baseline remains the previous image/verdict
integration evidence.

The seven-payload receiving checkpoint is
`.cache/large/bootstrap-status-provider-receiving-v59-first-filter-stop-capture-r1/snapshot.json`,
SHA `cf7d4ac730cf63a8a008364962b16f8474770384961257ad10271d1fdf9a5e9e`.
Its note is
`.cache/evidence/bootstrap-status-provider-receiving-v59-r1/receiving-plan.md`.
The original launchd_sim Blocker and Evidence remain unchanged. All original
operation gates and metrics stay unchanged, and all four Simulator acceptance
checks remain false.

## Earlier original runningboardd startup image matches the frozen verdict

One auxiliary startup receipt binds original runningboardd to server process
identity 70, exec epoch 3 and audit PID 81/version 145. The actual object is
device 149/inode 759597, file size 134336 bytes, slice offset 16384/length 35776
and mapped header 0x100000000. Before guest entry, its full image and four
file-backed mapped segments totaling 35776 bytes match the frozen approved
verdict `c9877c23`, policy `71dbe4d4` and validator `75f2eb56`. The original
executable remains SHA
`808ddfa7f8e255655ed1d6a0ff8e24ba8c6d602715b3117c3ce2238cb4579592`.

This is a historical startup comparison. The runtime mount is read-only, but
backing persistence remains `UNKNOWN` and status authority remains 0. Mapping
protection checks establish required bits only; exact protections remain unproved.
No signing-status classification, platform flag or current status answer follows
from this join. A read-only mount observation does not establish ongoing
backing stability. No fresh whole-DMG hash was measured.

The frozen component provider is
`.cache/large/native-main-image-join-v58-provider-r1/snapshot.json`, SHA
`2067feaa774fd3aa0b79acb278f7851b3ee5585a6548666cac397f1bb4cd7564`.
Its original truncate, callback, original LibXPC, real fork/exec and
late/malformed/failed-exec controls exit 0 in 25.327, 22.024, 20.722, 40.641
and 26.657 seconds. Twelve refusal RPCs return closed acknowledgments; paired
server descriptor inventories remain exactly equal at 28. The subsequent
original runningboardd command emits `Unimplemented syscall (440)`. The local
read-only XNU names syscall 440 `memorystatus_control` at
`bsd/kern/syscalls.master:667`. Its wrapper exits 0 in 22.023 seconds; that
exit does not establish daemon initialization or service readiness.

Exact evidence is
`.cache/evidence/native-main-image-join-v58-aux-run-r1/measured-summary.json`,
`actual-runningboardd-receipt.json` and `actual-runningboardd-join.json`.
The auxiliary owner is stopped after restoring all nine host provider files
and archived metadata. Bootstrap and display providers remain unchanged.
The final source-stable suite passes 316 tests without skips in 68.586 seconds,
with synthetic observers explicitly confined to `xsim-native-aux`. Its exact
commands and hashes are in
`.cache/evidence/native-main-image-join-v58-owner-suite-r1/repository-tests.json`
and `source-stability.json`. The complete 576-payload read-only capture is
`.cache/large/native-main-image-join-v58-result-capture-r1/snapshot.json`, SHA
`53ee191063cd6b8b1bb0f1c08529662c02a150b7f371539e0e981bd2b4013451`.

The original launchd_sim platform-status rejection remains the bootstrap
Blocker and its original evidence stays current. No provider is adopted,
no original manager is replayed, no original-operation gate or metric advances,
and all four Simulator acceptance checks remain false.

A final read-only bootstrap baseline check exits 0 in 0.609 seconds, preserving
the same nine processes, 16 installed provider hashes, 72 bridge hashes,
regular server sinks, read-only mount and three original image hashes. No
original process runs and no bootstrap prefix, provider or configuration changes.
The fourteen configuration files are not rehashed. Independent verification
checks the aggregate and provider payloads, actual receipt/verdict association
and source-stable test evidence. Commands and consistency checks are in
`.cache/evidence/bootstrap-main-image-join-v58-integration-r1/`, frozen at
`.cache/large/bootstrap-main-image-join-v58-integration-r1-capture-v1/snapshot.json`.

## Earlier startup descriptor receipt passes auxiliary controls

The server now opens a loader startup phase for an actual process and witnessed
exec generation. Before guest entry, the pinned loader transfers the descriptor
that loaded the main image, selected fat slice and mapped header. The actual
original truncate receipt binds server process identity 9, exec epoch 3 and
audit PID 14/version 28 to device 149/inode 758707, file size 101392 bytes,
slice offset 16384/length 27472 and header 0x100000000.
It is a historical receipt whose mapped-byte proof covers the header and load
commands. It grants no signing classification, status answer or platform flag.
It supplies no current full-file or all-segment content proof, and its constrained
pre-guest loader witness is not arbitrary-process address-space equality.

The frozen auxiliary provider is
`.cache/large/native-startup-binding-v57-provider-r1/snapshot.json`, SHA
`7cb4d83b8ec9b913227d8c09a9e6016c2b26ff52ba85c7e5463484bef5b25146`.
Its server `36d5d830` pins loader `60088e1d`; client/server ABI hashes match.
Original truncate, static callbacks, original LibXPC, real fork/exec and the
late/malformed/failed-exec control all exit 0 in 26.728, 23.225, 23.226, 43.252
and 26.797 seconds. Twelve real refusal RPCs return closed acknowledgments;
paired server descriptor inventories remain exactly equal at 28 descriptors.
Public failed exec preserves the actual task audit generation. Unknown host
mappings return ESTALE and a closed acknowledgment; missing transport
acknowledgment exits 125 before guest entry.

Exact runtime evidence is
`.cache/evidence/native-startup-binding-v57-aux-run-r1/measured-summary.json`,
`server-component-records.json` and `startup-fd-count-comparison.json`. All nine
auxiliary host provider files and archived metadata are restored; the auxiliary
owner is stopped and its new provider-specific prefix is preserved. Bootstrap
and display providers remain unchanged. The final source-stable suite passes
304 tests without skips in 70.811 seconds, with synthetic observers explicitly
confined to `xsim-native-aux`. Evidence is
`.cache/evidence/native-startup-binding-v57-owner-suite-r2/repository-tests.json`
and `source-stability.json`. The failed Python-helper preflight remains recorded;
the temporary helper is removed after qualification. The complete 657-payload
read-only capture is
`.cache/large/native-startup-binding-v57-result-capture-r1/snapshot.json`, SHA
`239d37c4cf935ed3bff760c170b2bd0e5ac708e2e8e39cb715797504ac85be8c`.
Independent verification checks all payload hashes and read-only metadata.

The original launchd_sim status-mask rejection remains the current bootstrap
blocker. No provider is adopted and no original manager is replayed. Truthful
signing classification and status lifetime qualification remain prerequisites.
Original-operation gates and metrics remain unchanged; all four Simulator
acceptance checks remain false. See
[kernel auxiliary progress](native-kernel-aux-progress.md) for the startup
protocol's measured bounds and remaining work.

A final read-only bootstrap baseline check exits 0 in 0.585 seconds. The same
nine processes, 16 provider hashes, 72 bridge hashes, regular output sinks,
read-only original mount and three Apple image hashes match. No original
process executes and no bootstrap prefix, provider or configuration changes.
This check does not rehash the fourteen configuration files. Commands and
independent consistency checks are in
`.cache/evidence/bootstrap-startup-binding-v57-integration-r1/`, frozen at
`.cache/large/bootstrap-startup-binding-v57-integration-r1-capture-v1/snapshot.json`.

## Earlier signing-status preparation

The user resumed work after the first-filter checkpoint below. The current
original blocker remains launchd_sim's code-signing status check of its requestor,
runningboardd. No new status answer or bootstrap provider is adopted. The next
handoff requires truthful authority bound to the actual executable descriptor,
immutable mapped backing, current task and audit generation. Kernel auxiliary
work and its measured limits are recorded in
[kernel auxiliary progress](native-kernel-aux-progress.md).

The auxiliary loader now retains the actual main-image descriptor and selected
executable slice until a late close. The retained-descriptor candidate passes
original truncate, static callbacks, original LibXPC and real fork/exec controls
on one auxiliary witness server, exiting 0 in 24.727, 23.530, 25.478 and
45.545 seconds. Truncate grows a real file from 19 to 4097 bytes. The forked
child keeps unique identity 54 through exec and its audit generation changes
from 104 to 105. This qualifies the loader component; there is no descriptor
commit to the server, signing-status authority or original manager advancement.
The measured summary is
`.cache/evidence/native-main-image-v56-aux-run-r8/measured-summary.json`, and the
frozen component provider is
`.cache/large/native-main-image-v56-retain-provider-r2/snapshot.json`, SHA
`de1f3fd7d87788c01c201527b988d06bbbef9a65da3f401a62cb33a1ed224d3b`.
All nine auxiliary host provider files are restored with their recorded metadata,
the auxiliary container is stopped, and the separate candidate prefix is preserved.
Bootstrap and display providers remain unchanged.

The preceding diagnostic loader fails the LibXPC route in three measured
attempts. A qualified observer places host bash in MIG routine 404 lookup of
`com.apple.system.notification_center`. The prior static loader with the same
exec-witness server build passes that control. Removing the diagnostic helper
and fprintf together passes while descriptor retention and late close remain. The individual
cause within those removed diagnostics remains unproved. Their wrappers return
137 after 247.059, 127.107 and 127.070 seconds. These stalls occur before the
LibXPC target starts; they are not LibXPC failures after entry.

The final source-stable repository suite passes 294 tests without skips in
69.189 seconds, with synthetic observers explicitly confined to `xsim-native-aux`.
The temporary matching Python helper is removed and that owner is stopped.
Exact suite and source hashes are in
`.cache/evidence/native-main-image-v56-owner-suite-r3/repository-tests.json` and
`source-stability.json`. The aggregate preserves 1330 read-only payloads at
`.cache/large/native-main-image-v56-result-capture-r1/snapshot.json`, SHA
`730b87ac38189b79ec49ef95bfde4e40ddd0e287129a788c40f5e186c31ee184`.

A fresh read-only bootstrap check exits 0 in 37.962 seconds. It preserves the
same nine processes, server 1303754/start3193483, host 1303769/start3193486,
all 16 installed provider and 72 bridge hashes, and persistent regular output
sinks. The original mount is read-only; launchd_sim, runningboardd and SpringBoard
hashes match the accepted manager capture. The accepted `2ef48088` snapshot's
716 payloads verify. A final read-only inventory exits 0 in 0.110 seconds and
again finds the exact baseline with no original process or debugger. This check
does not rehash the fourteen configuration files. No original process executes,
and no prefix, provider or configuration changes.

Readiness evidence is
`.cache/evidence/bootstrap-status-readiness-r1/handoff-readiness.md`.
Its 14-payload frozen capture
`.cache/large/bootstrap-status-readiness-r1-capture-v2/snapshot.json` has SHA
`ccc04e3482b6c8bb756f52ca2bacefebd70dc933310cf851da9b68f73d3460d4`.
The two historical driver defects have corrected offline copies with exact
diffs and AST/compile checks, frozen as six payloads in
`.cache/large/bootstrap-manager-replay-preparation-r1-capture-v1/snapshot.json`,
SHA `832d39d04ef666ca419338d73725f0fae8f64f611e05aec68aed6b53349df3de`.
Those copies are not a runnable receiving package. A qualified candidate still
needs fresh provider-site addresses, synthetic observer qualification and a
measured original parent status/helper replay. No original-operation gate or
metric advances, and all four Simulator acceptance checks remain false.

A final integration check repeats the full read-only bootstrap baseline, exiting
0 in 3.171 seconds with the same identities and hashes. Independent kernel
capture verification passes. Commands and consistency checks are preserved in
`.cache/evidence/bootstrap-main-image-v56-integration-r1/`, frozen at
`.cache/large/bootstrap-main-image-v56-integration-r1-capture-v1/snapshot.json`.

## Earlier first-filter stop checkpoint

At that checkpoint, technical work stopped after a kernel-agent cybersecurity
filter rejection, under the user's instruction to commit completed work and stop. No fallback or
retry was attempted. The completed auxiliary exec-witness and fork/exec controls
pass, but no main-image signing authority or new status answer is implemented.
The original launchd_sim platform-status rejection below remains current, and
all four Simulator acceptance checks remain false. Completed source, failed
attempt history and measured evidence are preserved in
`.cache/large/native-exec-witness-v55-first-filter-stop-capture-r2/snapshot.json`
(SHA `fc1b2ade6537e3f3583b3efe5597908c2dcbf13b26d6e634a725c68b6aa39119`,
248 read-only payloads). See [kernel auxiliary progress](native-kernel-aux-progress.md).

## Earlier original manager platform-status rejection on 2026-10-20

The actual original launchd_sim routine-712 handler queries the code-signing
status of its requestor, original runningboardd, separately from the requested
SpringBoard PID. Current-target scope2 identifies requestor NSpid30207/audit
version504 and target NSpid30203. The exact four-byte output starts0; actual
backend/raw public/public status all return0 with output1. The original helper
then tests mask0x04000000 (`CS_PLATFORM_BINARY`, read-only XNU
`osfmk/kern/cs_blobs.h:68`), returns lowAL0 and takes the denial branch that
serializes error144. This is not a failed syscall or a measured named entitlement
check. Truthful requestor task/executable status is the next backend boundary.

The unchanged v54 prefix/provider2ef and recovered1303754/1303769 remain intact.
The first parent attachment safely refuses13bad-base sites/arms3, then detaches.
Corrected full-VM metadata qualifies with7focused controls/all242tests/no skips;
attachment2 on the SAME original validates16guards. Eight complete current-target
15-site chains and8other-target entry/PID/close-only scopes are retained; all16
close,59scope-limit suppressions/no event/byte drops. Host coordinator discovery
errors/manual routes are explicit. The late53-site peer sees only create/connect;
no new same-run authenticated peer chain is claimed or borrowed from40a3e04.

Fixed1200s budget is shortened after accepted parent proof. Driver1008.345s/
outer1008.548s/master1008.850s/unload20.385s exit0, with4exactSIGKILL/Qt-15 and
post-unload133/134 limits retained. Finalexact9baseline/16+72+14hashes/inodes
match. Eight empty frames through900s leave all four acceptance checks false.
Evidence: `.cache/evidence/bootstrap-v54-manager-properties-r1/measured-summary.json`,
`.cache/large/bootstrap-v54-manager-properties-capture-v1/snapshot.json`.
The immutable capture has 1016 payloads, manifest SHA `3a020b2f`.

## Earlier original manager properties-query boundary on 2026-10-20

Original runningboardd's resolver reads SpringBoard PID18246 and takes its
positive path into original AppServerSupport. The actual `pid` request field
is18246; validated `__xpc_service_routine`712 returns144/null reply object.
Scoped original interface/Mach captures prove a successful receive with serialized
error144 and a full audit trailer. Its senderPID18215 matches the live original
parent launchd_sim2055574/start3620728, rather than a guessed endpoint or local
port-name equality. Pipe status0 precedes interface error144. Properties and
resolver raw returns are0, before the earlier retained-nil/cancel/reject chain.
Original libxpc statically names144 "Requestor lacks required entitlement";
the specific key, check result and serving handler/backend remain unmeasured.

The same provider `2ef48088`, recovered server1303754/host1303769, prefix,
configuration and device data remain unchanged.53 peer/13 client guards validate;
21 focused controls and235 repository tests/no skips pass on stable sources.
Forty-one complete36-site chains include19 current-client matches; the2048-record
cap leaves partial scope42 and1021 event drops. Internal62begun/closed counters,
58 pending non-check-in contexts/five overwrites and all host path/controller
failures remain explicit. Actual SIGINT detaches0 precede early stop.

Primary driver559.035s/outer559.386s/master559.687s/unload20.417s exit0;
four exact forced daemon cleanups, Qt-15 and post-unload133/134 remain. Final
inventory equals the recovered nine-process baseline and all16/72/14 hashes plus
preserved inodes match. Five empty frames through450s establish no GUI result;
all four acceptance checks remain false. Actual manager entitlement handling
is next; no provider/configuration change follows from static error text.
Evidence and frozen exact attempts: `.cache/evidence/bootstrap-v54-resolver-r1/measured-summary.json`,
`.cache/large/bootstrap-v54-resolver-capture-v1/snapshot.json`.

## Earlier original RunningBoard resolver boundary on 2026-10-20

The actual lower lookup finds no cached SpringBoard process. It dispatches
`_resolveProcessWithIdentifier:auditToken:properties:` on a non-null receiver
with the same identifier/audit object and a proven stack out-pointer. At the
subsequent `identity` dispatch, retained resolver handle and actual receiver are
both nil; the separately read out-properties slot is0. Retained identity is nil,
then the actual nil branch/common lower return/enclosing nil/cancel/reject follows.
The raw resolver return before retain and its internal failure remain unmeasured.
Three of13 complete26-site scopes match current SpringBoard NSpid10873/version246;
no independent original self/task-audit version query is claimed. The final14th
scope ends after resolver call, with its pending contexts explicit.

This run keeps the recovered server1303754/host1303769, prefix/data/configuration
and provider `2ef48088` unchanged. All41 peer/13 client guards validate. Eighteen
focused controls and232 repository tests/no skips pass on stable final sources.
The new frame-reuse/out-pointer guards qualify before original attachment.
No provider/configuration change or backend cause follows from this component.

Qualified detaches0/227.757s/190.113s precede early stop after the300s sample.
Driver0/411.323s, wrapper0/411.613s, master0/411.914s and unload0/20.351s preserve
four forced daemon cleanups, Qt-15 and cleanup-era SpringBoard133/backboard134.
Three helper removes return1/ENOENT; exact live inventory equals the recovered
nine-process baseline. All16/72/14 hashes and preserved inodes match. Four empty
frames through300s establish no frame; all four acceptance checks remain false.
Frozen `549`-payload capture `0d72f38a`:
`.cache/large/bootstrap-v54-lower-method-capture-v1/snapshot.json`.

## Earlier original RunningBoard lower lookup result on 2026-10-20

Original runningboardd enters its actual `processForAuditToken:` implementation,
creates a non-null identifier with `identifierWithPid:` for SpringBoard PID93,
then dispatches `_processForIdentifier:withAuditToken:forceStartTracking:` with
that identifier, opaque audit object and flag1. Its common retained result is
nil, followed by the previously measured cancellation/rejection. Twenty-two of
48 complete19-site chains match current SpringBoard;26 carry separately observed
PID99. One final scope is unfinished at the lower call on detach, with its pending
outer dispatch/method/check-in counts explicit. All34 peer/13 client guards
validate; the existing229-test/15-focused qualification matches current sources.
The lower implementation's actual cache/resolver/identity path remains unmeasured.
No backend cause or provider change is inferred.

An intentional unchanged-prefix restart recovers the prior owned helper survivors,
with an explicit inner PID namespace reset, no provider adoption and no container
or read-only mount change. Normal shutdown0 removes the old live namespace.
Initial startup fails on stale zombie95 metadata; a reviewed rename preserves
only the exact `.init.pid` marker, then one accepted startup retry succeeds.
New server1303754/start3193483 and host1303769/start3193486 use unchanged bytes
and persistent regular sinks. A single public control matches self/audit/proc/
NSpid22 and all required context calls return0. This is low-PID recovery, not
proof of a fixed high-PID ceiling. Historical1105/respawn/incomplete cleanup stays
in frozen checkpoints `877fd1cb` and `c175ffc8` below.

Driver0/572.034s, wrapper0/572.432s, master0/572.734s and unload0/20.418s preserve
four exact forced daemon cleanups, Qt-15 and post-unload SpringBoard133/backboard134.
Three helper removes return1/ENOENT; final live inventory equals the nine-process
recovered baseline, without owned originals/debuggers/bridges/extra managers.
All16/72/14 hashes and preserved root/data inodes match. Five empty frame samples
through450s establish no frame; all four acceptance checks remain false.
Combined `563`-payload capture `2c680d90` includes recovery and original proof:
`.cache/large/bootstrap-v54-method-implementation-capture-v1/snapshot.json`.

## Earlier public caller context control and offline method preparation

The unchanged old v54 prefix's single public diagnostic matched actual self,
audit and proc PID102541 while genuine MIG418/bootstrap_parent returned1105.
The serving anonymous-job rejection branch and original RunningBoard nil cause
were unmeasured. Manager/helper survivors and transition hold remained at that
checkpoint. Six method sites qualified offline with229 tests/15 focused controls;
no original attach occurred in that preparation. Startup CLONE_NEWPID was correctly
identified as an inner PID reset even in the same container. Subsequent recovery
above deliberately chooses that reset, with unchanged installed providers.
Frozen257-payload checkpoint `c175ffc8`:
`.cache/large/bootstrap-v54-context-identity-capture-v1/snapshot.json`.
Original nil-dispatch/incomplete-closure536-payload checkpoint `877fd1cb` remains:
`.cache/large/bootstrap-v54-process-result-capture-v1/snapshot.json`.

## Earlier original RunningBoard cancellation caller on 2026-10-20

The actual cancellation of SpringBoard's new peer occurs inside original RunningBoard
`___29-[RBConnectionListener start]_block_invoke_2`, return VM3f86d. The captured
cancel entry matches the active callback's peer and worker. Five actual RBP links
reach the enclosing handler; six captured caller windows match immutable image
SHA/file offsets. Saved mappings/raw bytes establish this bounded caller evidence,
without a fresh mapped-fd guard at every frame or a complete-stack claim.
Fifty-five retained scopes complete the same cancellation/rejection chain,26 matching
current original SpringBoard80074. Actual preceding lookup result and branch remain
unmeasured. No backend or policy cause follows from the caller's name.

All23 peer/13 client mapped guards validate;225 tests pass without skips. Exact
bounds, suppressed paths and cleanup are in [bootstrap progress](bootstrap-progress.md).
Five frame samples through450s are empty; all four acceptance checks remain false.
Frozen448-payload capture `4b8dc2de`:
`.cache/large/bootstrap-v54-cancel-caller-capture-v1/snapshot.json`.

## Earlier original RunningBoard application listener rejection on 2026-10-20

Original runningboardd receives SpringBoard's authenticated check-in and its
peer-requirement returns AL1. The application listener callback returns with the
actual new peer's byte at+0x60 equal1. Original copied reason is the terminated
`xpc_connection_cancel()`, followed by actual rejection branch102ae and common1008a.
Thirty of64 retained complete scopes match current original SpringBoard67260;
version800 remains observed only. The cancellation caller and its triggering
condition remain unknown; no policy or kernel backend cause is inferred.

All22 peer/13 client mapped guards validate and223 tests pass without skips.
Exact limits, detaches, main waits and teardown are in [bootstrap progress](bootstrap-progress.md).
Six frame samples through600s are empty; all four acceptance checks remain false.
Frozen444-payload capture `53ab1955`:
`.cache/large/bootstrap-v54-listener-callback-capture-v1/snapshot.json`.

## Earlier original RunningBoard authenticated check-in boundary on 2026-10-20

One unchanged-provider replay captures the original runningboardd handler receiving
SpringBoard's52-byte check-in. Its actual120-byte returned extent contains the
complete declared68-byte trailer. A fresh32-byte token read within that trailer
matches current SpringBoard namespace PID53133; version669 remains observed only.
Original peer-requirement low AL1 precedes the common continuation. Thirty of64
retained complete scopes match the current client;34 carry another observed PID.
Application listener acceptance and handshake completion remain unmeasured.
The common continuation also serves rejected peers, so it does not prove acceptance.

All17 peer/13 client mapped image guards validate;221 tests pass without skips.
Scope-cap suppressions, one beyond-cap open scope, pending non-check-in contexts,
actual detaches/main waits and exact cleanup remain in [bootstrap progress](bootstrap-progress.md).
Six frame samples through600s are empty. All four acceptance checks remain false.
Frozen447-payload evidence `f470e99e`:
`.cache/large/bootstrap-v54-authenticated-checkin-capture-v1/snapshot.json`.

## Earlier original RunningBoard listener activation boundary on 2026-10-20

One unchanged-provider replay captures original runningboardd394958/start2373937
internal endpoint activation for `com.apple.runningboard` and resource_notify:
type6/handle0/flags0, actual routine0x325 request/reply, original Mach/pipe/error/
interface/final0 and copied receive names18951/14339. The same captured RunningBoard
object/channel then connects receive18951/send18951 within that peer task. All12
peer mapped guards, including original libdispatch, and13 client guards validate.
The client separately completes46 successful modern lookup/send cycles.

Peer names containing the captured client namespace PID38628 are strings;
actual received-message/audit evidence remains absent. No cross-task port equality,
current receive-right ownership, failing backend or handshake cause is inferred.
All219 tests pass without skips; exact-source synthetic ABI, identity, scope,
signal/trap/fault and budget controls pass before attachment. Qualified detaches,
the actual main waits, suppressed operations and exact teardown remain in
[bootstrap progress](bootstrap-progress.md). Six frame samples over600s are empty;
all four Simulator acceptance checks remain false.
Frozen462-payload listener/channel capture `a28f6e1d` preserves the exact
qualification, original operations, observer limits and final closure.

## Earlier original RunningBoard modern lookup boundary on 2026-10-20

One fresh unchanged-provider replay captures original SpringBoard277640/
start2176519 modern `com.apple.runningboard` lookup: type7, zero handles,
flags8, routine0x324, actual172-byte request/116-byte reply, original pipe/error/
interface/public returns0 and task-local port13315. The following52-byte complex
XPC check-in send to that local name also returns0. Fifty-three complete cycles,
636 records and all13 mapped original/provider guards validate. The reply audit
PID24507 matches captured parent launchd_sim namespace PID, not runningboardd's
24545; no independent task audit version query or peer receipt is claimed.

Original runningboardd277645/start2176525 remains live with9 threads but yields
no selected listener records. Filtered other-name operations and unselected
receives are explicit observation limits, not failed registration. Qualified
interrupts detach both observers; actual main stacks show peer CFRunLoop Mach
receive and the client's RBSConnection/dispatch ownership wait. Registration
path, receive-right owner, actual check-in receipt and failing backend remain
unknown. See [bootstrap progress](bootstrap-progress.md) for qualification,
early termination and exact cleanup. All217 tests pass without skips. Six frame
samples over600s remain empty; the later full process snapshot is at602.788s.
All four Simulator acceptance checks remain false.
Frozen513-payload capture `12deb336` preserves the exact sources, qualification,
both original attachments, successful lookup/send and settled closure.

## Earlier original RunningBoard XPC handshake boundary on 2026-10-20

On the same accepted v54 prefix/providers, original SpringBoard62059/
start1941599 creates XPC `com.apple.runningboard` and invokes its handshake.
A separate worker receives genuine mapped `XPC_ERROR_CONNECTION_INTERRUPTED`
for the same RBS connection/state1; the original handshake returns NULL with
an opaque nonnull error. Fifty-seven complete cycles establish the repeated
symptom. All38 mapped guards and the actual libxpc singleton anchor validate.
The previous original Sandbox query success remains accepted.

Original runningboardd62062/start1941603 is still live sleeping with9 threads.
Original launchd logs DarwinPID10585 running in user/1000, and its staged job
declares the expected MachServices; stdout/stderr point to `/dev/null`.
Actual service-port registration, lookup result, request receipt, error code
and failing backend remain unmeasured. No missing-job, deadlock or entitlement
cause is inferred. See [bootstrap progress](bootstrap-progress.md) for exact
peer snapshots, early termination and cleanup. Frozen 199-payload capture
`6c7a76e6` preserves the accepted result. All four Simulator acceptance checks
remain false.

## Earlier original RunningBoard query and connection boundary on 2026-10-20

Receiving bootstrap adopts independently accepted kernel `2ef48088` in a new
owned v54 prefix, preserving the v53 prefix and exact v42 device data. Original
SpringBoard8760/start1814849 now queries actual self PID110 for `mach-lookup`,
filter0x40000002 and `com.apple.runningboard`: exact provider syscall381 returns
raw 0, original public/RBS return 0 with errno 0, and helper AL1. All eleven mapped
original/provider identities and both actual caller windows validate. The
previous unsupported-query blocker is cleared for this call.

The same observer's actual selected-main chain subsequently waits through
FBSystemShellInitialize, RBSAssertion acquisition, RBSConnection `_connection`
VM0x43548 and dispatch queue ownership into kevent_id/semaphore waiting. No
failing backend or deadlock is established. Independent review accepts this
sample and the exact query. No frame arrives during 600s; all four Simulator
acceptance checks remain false. See [bootstrap progress](bootstrap-progress.md)
for frozen202-payload capture `a7607121`, two launch attempts, bounded discovery/extension race,
qualification, normalization limits and exact cleanup evidence.

## Kernel Sandbox component on 2026-10-20

Kernel now implements a limited Sandbox backend for tasks it actually creates
without an installed profile, plus explicit authenticated delegation through
the real fork wrapper. Exact self NULL and mach-lookup queries return zero
only for that state. Unknown imports, cross-process queries, unsupported
operations and profile installation remain truthful errors. This is a new
policy backend grounded in actual task state, not a grant inferred from XNU's
missing-policy error or the existence of a Mach service.

Frozen component `.cache/large/native-sandbox-provider-v54-accepted-r1/snapshot.json`,
SHA `2ef48088c042a169450ce9e0dd200f49d5054dd51bc5145f32762280666b3385`,
contains 716 verified read-only payloads. Only darlingserver, the host kernel
provider and the two kernel adapters change from accepted v53. Measured
original platform-7 Sandbox/libc controls cover self queries, real fork and
exec, ordinary and role/apptype public posix_spawn children, concurrent forks,
UNKNOWN tasks, one-shot delegation and truthful errors. The same owned server
survives; all ten installed production hashes match. All 214 tests pass without
skips. BANK 111/111/0, anonymous VM 140 lifecycles, foreign-servicer IPC and
unchanged original truncate also pass.

Functional regression coverage retains fifteen default-bound passes and
three original timeouts. Those three gates then exit normally with every
required marker under explicit wider bounds: spawn 201.193 seconds within
300, bootargs 49.181 within 150 and ulock 45.042 within 150. Default timing is
not accepted and the slowdown's cause is not established. A qualified bounded
observation locates one child PC in the unchanged signature verifier; it does
not prove cumulative verifier cost. Exec/death token negatives demonstrate
rejection and no accidental promotion; source review establishes retirement
rules, while expiry and an unbound orphan cookie limit runtime isolation.

Receiving-owner adoption and the fresh original query above establish this
narrow runtime advancement. No frame, GUI or any of the four Simulator
acceptance checks is established. See
[the kernel progress note](native-kernel-progress.md) and
[the backend contract](sandbox-none-backend.md).

## Earlier original SpringBoard Sandbox syscall boundary on 2026-10-20

A fresh unchanged-provider replay captures original SpringBoard's exact
RunningBoard `sandbox_check` for PID88309, `mach-lookup`, filter0x40000002
and `com.apple.runningboard`. Its unchanged original header reaches the exact
mapped installed provider's syscall381. The raw result is-78; original public
and RBS returns are-1 with actual same-thread Darwin errno78, ENOSYS. Helper
AL0 and the same worker's direct disconnect caller then precede a state1-to3
transition on the same connection. Independent review accepts all eleven
mapped validations and the twelve ordered target records.

The missing Sandbox policy backend now belongs to kernel ownership. XNU
`bsd/kern/syscalls.master:563` identifies syscall381, `bsd/sys/errno.h:211`
identifies ENOSYS78, and `security/mac_base.c:1564-1618` routes real named
policy handlers. That reference does not include the Sandbox policy itself.
No successful placeholder or provider change follows the diagnosis.

The qualified observer detaches; driver and master exit0 in about418 seconds.
All210 tests pass without skips. All16 installed and72 bridge hashes match;
final inventories retain only server54 and baseline host69 with TracerPid0.
Four daemons need forced cleanup, Qt is reaped-15 and no frame arrives by300s.
Frozen212-payload capture `0d208403` and exact limits are in
[bootstrap progress](bootstrap-progress.md). Broad backend breakpoints also
capture unrelated startup queries and perturb timing; the full raw round is
preserved. All four Simulator acceptance checks remain false.

## Earlier original SpringBoard RunningBoard helper boundary on 2026-10-20

A fresh unchanged-provider replay observes RunningBoardServices' sandbox-access
helper return false on SpringBoard's worker and main threads, followed by the
same worker disconnecting the same connection and storing its state from 1
to 3. Original helper code writes only AL, and its caller tests that low byte;
worker EAX 23552 has AL zero and is not the sandbox_check result. All 38
mapped sites validate, and independent review accepts the five ordered records.
The actual sandbox_check arguments, result, errno and backend remain unmeasured.
The direct disconnect caller is also unobserved. No provider patch is justified.

The qualified observer detaches through the bounded SIGINT path; driver and
master exit 0 after about 561 seconds. Unregister and unload return 0, but
four daemons need forced cleanup. Final independent inventories are clear;
server54/start252939 and baseline host69/start252941 survive with TracerPid0.
All16 installed and72 composite bridge hashes match. Frozen 201-payload
capture `aaaa8804` and exact summary are in [bootstrap progress](bootstrap-progress.md).
All209 tests pass without skips. No frame arrives by450 seconds, and all four
Simulator acceptance checks remain false.

## Historical connection-observer safety-filter checkpoint on 2026-10-20

The parent coordinator reports a bootstrap cybersecurity filter rejection.
The user's commit-and-stop instruction applies. Only exact-identity cleanup,
source-hash bookkeeping and a local checkpoint commit follow. No retry,
fallback, test, build, probe, observer, original replay, provider freeze or
installation follows the stop.

The accepted original handle-initialization measurement at `254bf931` below
remains valid. The pending 38-site connection observer is preparation only.
Its first synthetic control fails executable-image validation because fixture
assembly lands in a data section. The source adds an explicit text section,
and a pre-stop rerun starts; later contents remain unread and unaccepted.
Qualification of the pending source is unknown. The earlier accepted 208-test
pass does not qualify this checkpoint HEAD, and no post-stop test runs.

Cleanup finds no pending synthetic fixture, debugger or qualification wrapper.
Final live inventories preserve server54/start252939 and baseline host69/start252941
with TracerPid0. Prefix, device data and accepted providers remain unchanged.
Exact evidence is `.cache/evidence/bootstrap-rbs-connection-v53-20261020-r1/filter-stop/summary.json`.
No gate or metric advances. All four Simulator acceptance checks remain false.

Display also checkpoints its pending input integration without accepting it.
Accepted component result `74b8397` and corrected frozen handoff `f006273a`
remain preserved; no receiving-owner adoption occurs. Its final live inventory
has no task, Qt or Xvfb, while baseline server55 and host launchd70 survive.
Exact checkpoint is `.cache/evidence/display-remote-ca-qt-hid-v1/filter-stop/summary.json`.

## Earlier original SpringBoard handle initialization result on 2026-10-20

A fresh unchanged-provider capture identifies the original fallback that builds
SpringBoard's invalid handle. Original getpid returns positive 93 and passes
93 into `identityForExecutablePath:pid:auid:`. `initWithIdentity:` receives the
nonnull identity and returns the same new handle whose pid field changes from
0 before the call to -1 at its return. That pointer passes through forwarded
byref, currentProcess, registration and the original getter into FrontBoard.
All 26 mapped sites validate, all 56 records run on the same main thread and
independent review accepts the final ordered chain. Identity internals,
initializer branch and responsible backend still need measurement.

The initial replay captures a before-main transport failure after its server
dies from SIGPIPE with inherited pipe output descriptors. Owned recovery
preserves providers and the existing prefix, and the new bootstrap startup
helper verifies persistent regular-file output sinks. The second replay
advances through original startup and preserves the recovered server. No frame
arrives by 2250.390 seconds. Four daemons need forced cleanup; final independent
inventories show no live run processes. Frozen 603-payload capture `a059bed7` and the measured
summary are in [bootstrap progress](bootstrap-progress.md). All 208 tests pass
without skips. No Simulator gate, metric or acceptance check advances.

## Coordination restart on 2026-10-19

The requested first round on Anthropic `claude-opus-5-5` stopped at a provider
safety filter after read-only discovery. It changed no files and ran no tests,
builds, probes or original replays. The second round on OpenAI `gpt-6.1-sol`
records that stop and the current alternating-model policy in
[the coordination handoff](coordination-2026-10-19.md). It performs only
read-only source/document inspection and checkpoint bookkeeping. The stopped
runtime investigation remains stopped. Accepted blocker, gates, metrics and
all four Simulator acceptance checks are unchanged.

## Historical handle-producer safety-filter checkpoint on 2026-10-19

The bootstrap subagent returned `This content was flagged for possible
cybersecurity risk.` The user's commit-and-stop rule applies. Later producer
contents remain unread and unaccepted. Only identity-checked shutdown and
checkpoint bookkeeping follow; no retry, fallback, test, build, probe, new
observer, replay, provider freeze or installation follows the rejection.

The accepted original SpringBoard nonnull handle with PID -1 at commit
`64a914d` remains the runtime blocker. Before the stop, the corrected 48-byte
producer observer passes 202 tests with one existing skip in 50.658 seconds;
the pending source hashes still match that qualification. This is preparation,
not an accepted producer measurement. Cleanup freezes and terminates the exact
run wrappers, detaches the existing debugger, unregisters and unloads the
original parent with exit 0, and clears remaining owned processes. Final
independent inventories are clear. Baseline server 40/starttime 5581110 and host
launchd 55/starttime 5581111 survive with TracerPid 0; all 16 installed and 72 composite
bridge hashes match. The existing prefix, device data and accepted providers
remain preserved. Exact evidence is
`.cache/evidence/bootstrap-current-process-v53-resume-r2/filter-stop/summary.json`.
No gate or metric advances. All four Simulator acceptance checks remain false.

## Accepted original SpringBoard handle PID result on 2026-10-19

A fresh unchanged-provider replay captures original RBSProcessHandle
`currentProcess` returning a nonnull handle. The same main-thread pointer
passes through FrontBoard registration and the original getter, whose field
at offset `0x40` and signed EAX return are -1. FrontBoard receives that exact
-1. Independent review accepts the ordered call chain, pointer equality,
original image hashes, mapped identities and all thirteen live instruction
validations. Nil messaging is excluded for this tuple. The producer of the
handle's -1 field and the responsible backend remain unobserved.

The observer detaches before the assertion branch. Fresh launchd logs
separately record this SpringBoard's SIGTRAP exit. No frame arrives by
1650.253 seconds. Cleanup needs forced original and managed-host termination;
final inventories are clear, server45/start4915432 and baseline host launchd60
survive, and accepted providers remain unchanged. Unregister/removal result1105
requires an owned managed-context check before the next replay. Frozen
216-payload capture `0d41c203` and the exact measured summary are in
[bootstrap progress](bootstrap-progress.md). All 201 tests complete with one
existing skip. All four Simulator acceptance checks remain false.

## Historical safety-filter checkpoint on 2026-10-19

The bootstrap diagnosis subagent returned `This content was flagged for possible
cybersecurity risk.` The user's commit-and-stop instruction applies. No retry,
fallback, build, test, probe, new observer, original replay, freeze or install
follows the stop. Later tuple results are unknown and unaccepted. Only
identity-checked shutdown of the existing capture and checkpoint bookkeeping
follow. The previously accepted original SpringBoard FrontBoard nonpositive
pid assertion remains the runtime blocker.

Pre-stop observer qualification and 200 tests with one existing skip pass;
the pending source hashes match that qualification. One original replay was
in progress. Cleanup preserves all three existing attachment attempts without
accepting later diagnostic contents. Ordinary unregister and unload both
return 0; exact-identity termination clears remaining owned processes and
run wrappers. Final inventory is clear; baseline supervisor and bootstrap
server 45/starttime 4915432, the existing prefix and accepted provider bytes
remain preserved. Exact checkpoint is
`.cache/evidence/bootstrap-current-process-v53-r1/filter-stop/summary.json`.
No gate or metric advances. All four Simulator acceptance checks remain false.
See [bootstrap progress](bootstrap-progress.md).

## Earlier original SpringBoard FrontBoard assertion on 2026-10-19

The final replay captures original SpringBoard's main-thread int3 in
FrontBoard process-source registration. The signed low-32-bit return from a
`pid` message is nonpositive on the exact branch reaching the original
`invalid pid for %@` assertion. The receiver, exact value and producer remain
unknown; a valid RBSProcessHandle is not established and nil messaging is not
excluded. The saved chain reaches real SpringBoard `_SBSystemAppMain`.

The overall observer subsequently aborts in GDB with an exited-thread
assertion. Only the completed trap record, independently checked against
original image identity, instruction bytes and static branches, is accepted.
No final SIGILL PC or earlier loader exit-78 caller is claimed. All six loader
sites now validate through the mapped inode and accepted hash before arming.

A failed host-only preparation requires recovery of owned `xsim-bootstrap`
on the same prefix and unchanged providers. The actual replay runs on server
45/starttime 4915432, receives no frame in 1353.476 seconds and ends with four
forced daemon cleanups. Final independent inventory is clear; the server
survives. Frozen 371-payload capture `a4bea201` preserves failures, measured
evidence, independent review and cleanup. All 199 tests pass with one existing
skip. This capture round has used all three original replays. All four
acceptance checks remain false. See [bootstrap progress](bootstrap-progress.md).

## Historical migration exits and SpringBoard replacement boundary on 2026-10-19

A 2550-second unchanged-provider observation reaches original datamigrator
exit(0), after thirteen wrapper exits including one SIGSEGV and two SIGKILL.
Additional original plugin maps prove continued loading, not successful
migration of every plugin. The initial SpringBoard exits from SIGTRAP with
its caller unobserved; launchd then automatically starts genuine replacements
that repeatedly exit 78. Their executable mappings are verified, but actual
SpringBoard main entry and exit caller remain unknown. Three qualified
same-replay observers capture exit 78 without a caller. The last loader
request arms zero sites because `/proc/123726/root/usr/lib/dyld` is absent,
although its recorded maps contain `/usr/lib/dyld`. That diagnostic remains
unaccepted; the next capture must validate the file alias in the actual
namespace before attachment.

Accepted kernel `9e851811`, display `300c98f1`, numeric helper `c8330269`,
the v53 prefix/server and persistent device data remain unchanged. Frozen
351-payload capture `150c89f8` preserves exact outcomes and forced
cleanup. No frame arrives in 2550 seconds. All original, bridge and debugger
processes are stopped; the same server survives. All 198 tests pass with one
existing skip. Two original replays are used and one remains in this capture
round. All four acceptance checks remain false. See
[bootstrap progress](bootstrap-progress.md).

## Historical safety-filter checkpoint on 2026-10-19

The kernel subagent hit a cybersecurity filter rejection. The user's
commit-and-stop instruction applies. Only existing evidence inspection,
documentation and a local checkpoint commit follow; no retry, fallback,
probe, test, build, freeze, installation or original replay follows the stop.

Before the stop, the changed foreign-servicer candidate passes 18 focused
controls, all 18 regression gates and 195 repository tests without skips.
Completed BANK, OOL, repeated-wake, original truncate and final platform-7
controls are preserved. These component results do not advance the original
backboardd boundary below. The accepted freeze fails with PermissionError
copying `workloop_sync_ipc_backend_v53.c`; the partially populated
`native-sync-ipc-provider-v53-accepted-r1` directory is unaccepted and must
not be installed or handed off. The earlier component-summary acceptance
flag does not establish a valid frozen handoff. Existing artifacts and the
last recorded kernel server state remain preserved without container changes.
Exact checkpoint is `.cache/evidence/native-sync-ipc-foreign-v53-r1/filter-stop-summary.json`;
see [kernel progress](native-kernel-progress.md). All four Simulator acceptance
checks remain false.

## Historical original backboardd boundary on 2026-10-19

A resumed measured run on unchanged accepted providers identifies the actual
backboardd synchronous IPC refusal. Its active workloop has owner 0 and
scheduler priority 0, but bound servicer 76803 differs from the calling
worker's real Mach thread 76299. A supported request with matching debounce
returns 45, then the same original worker traps in libdispatch. Server RPC 83
and thread-self replies independently corroborate the tuple; no backend RPC 84
from that worker precedes the fault. The 300-second managed observation still
receives no frame. Frozen capture `8b372c6c` and cleanup are in
[bootstrap progress](bootstrap-progress.md). All four acceptance checks remain
false; changed-provider original replay remains unmeasured.

## Historical tuple-capture safety-filter stop on 2026-10-19

The parent coordinator reports a bootstrap subagent cybersecurity filter
rejection during the next original backboardd workloop tuple capture. The
user's commit-and-stop rule applies. The tuple result is unknown and
unaccepted; no diagnostic contents are processed after the rejection.
No retry, fallback, build, test, observer or original replay follows the stop.
Only identity-checked shutdown of the existing capture and checkpoint
bookkeeping follow. Final inventory has no live original, managed host or
debugger. Bootstrap server 43/starttime 2824516, its existing v51-r3 prefix
and all accepted provider bytes remain preserved. Exact cleanup and checkpoint
are `.cache/evidence/bootstrap-backboardd-sync-tuple-v51-r1/filter-stop/summary.json`.

The measured result below remains valid. Original backboardd's error 45,
subsequent SpringBoard exit(0), valid display geometry and absent frame remain
the observed runtime boundary. This stop resolves no eligibility predicate
and advances no gate, metric or Simulator acceptance check.

## Historical mode-addon safety-filter checkpoint on 2026-10-19

The bootstrap subagent returned `This content was flagged for possible
cybersecurity risk.` during the third, mode-addon original capture. The user's
commit-and-stop rule applies. No retry, fallback, new build, test or capture
runs after this stop. The capture is incomplete and establishes no new runtime
gate. Bootstrap's new `bootstrap-ui-replay-v51-r2-prefix` is shut down; its
runners and Qt process are terminated. Final inventory has no live original,
managed host or debugger, with only historical zombies and the read-only APFS
mount remaining. Exact cleanup and checkpoint:
`.cache/evidence/bootstrap-sfb-mode-v51-r1/filter-stop/summary.json`.

That interrupted capture established no new runtime gate. The user's later
resumption and the measured result below supersede this stopped state while
preserving the stopped prefix and partial evidence.

## Earlier valid-geometry result on 2026-10-19

Original SpringBoard now receives actual native display bounds 1170x2532,
pointScale 3.0 and valid logical configuration bounds 390x844. The measured
managed replay uses accepted kernel `108bb9e4` and frozen display addon
`300c98f1`, with exact installed hashes in bootstrap's new owned v51-r3 prefix.
The prior empty-mode and invalid-bounds assertion sites do not fire. Original
SFB check-in and swapchain creation also succeed. Original logs then record
backboardd SIGILL, followed by SpringBoard exit(0). The final narrow capture
identifies backboardd's actual libdispatch synchronous IPC handoff trap with
error 45, following RPC 83 validation and before any backend request from
that worker. SpringBoard actually calls libc exit(0) from BackBoardServices.
The later capture above identifies the rejecting field as a foreign bound
servicer. No frame arrives during the 300-second observation,
cleanup needs forced daemon termination and all four Simulator acceptance
checks remain false. Frozen geometry capture `a536386f` and the exact
commands/results are in [bootstrap progress](bootstrap-progress.md).

## Historical safety-filter checkpoint on 2026-10-19

Work stopped after the bootstrap subagent returned
`This content was flagged for possible cybersecurity risk.`, following the
user's explicit commit-and-stop rule. At that checkpoint the current-servicer
synchronous IPC candidate was unaccepted: eight dedicated controls, BANK and
OOL passed, while its new-server regression had 11 passes, one unresolved
timeout and six incomplete gates. No accepted handoff or original replay ran with those bytes.
The owned kernel prefix was shut down. All four Simulator acceptance checks
remained false; that stop advanced no gate or metric. See the
[kernel checkpoint](native-kernel-progress.md) and `.cache/evidence/native-sync-ipc-v51-preparation/filter-stop-summary.json`.

## Verified state on 2026-10-13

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
| Mach message ABI and vouchers | `.cache/evidence/mach-msg2-roundtrip.txt`, `.cache/evidence/voucher-clear-callback.txt` | Real scalar/vector message payloads return intact; voucher clearing reaches the registered callback. |
| Work-interval instance state | `.cache/evidence/work-interval-installed-kernel.txt`, [module notes](work-interval-progress.md) | Original kernel exports now allocate real metadata and preserve full-width setters. Unsupported scheduling returns errno 45. |
| pthread and platform adapters | `.cache/evidence/pthread-compat-installed.txt`, [kernel notes](native-kernel-progress.md) | A registered workgroup callback creates and joins a real Darwin pthread. Yield forwards to Linux; cooperative workqueues remain unsupported. |
| Supplied libSystem spawn callbacks | `.cache/evidence/native-spawn-hooks-acceptance/summary.json`, `.cache/evidence/native-spawn-hooks-acceptance/posix-spawn.json`, `.cache/evidence/native-spawn-hooks-acceptance/bank-voucher-lifetime/verification.json`, `.cache/evidence/bootstrap-v7-runningboard/warm/` | Accepted frozen v7 (snapshot SHA `2c60f01d`) observes the genuine libc initializer and forwards its supplied version2 prepare/parent/child hooks with documented flag1. Real public spawn/spawnp, fd actions, multithreaded exec, failure errno, spawn client-atfork suppression and ordinary-fork callbacks pass. All18 gates plus BANK lifetime pass on one server. Original launchd_sim now creates mapped unchanged xpcproxy_sim children for RunningBoard and distnoted; their later SIGABRT leaves both service mains/lifecycles unverified. |
| Spawn kqueue fork lifecycle | `.cache/large/native-kqueue-spawn-provider-v10/snapshot.json`, `.cache/evidence/native-kqueue-spawn-abi-regression/summary.json`, `.cache/evidence/native-kqueue-spawn-abi-regression/bank-voucher-lifetime/verification.json`, `.cache/evidence/native-kqueue-fork/abi-layout-verification.json`, `.cache/evidence/bootstrap-v10-abi-core/verification.json`, [fork notes](kqueue-spawn-progress.md) | Accepted frozen v10 (snapshot SHA `de7a968d`, 65 read-only files) closes inherited queue descriptors and aliases in the spawn child before real fd actions and exec, while preserving queued and in-flight parent events. The creation/publication barrier also covers failure cleanup. Tail bookkeeping preserves every existing structure offset. All 18 component gates and BANK 111 created/released with zero live pass on server 6186; 67 repository tests pass. Bootstrap independently executes unchanged xpcproxy_sim with identical provider bytes, then captures dyld SIGABRT on missing posix_spawnattr_setdataless_iopolicy_np. No original daemon main or lifecycle is proved. |
| Filesystem adapters | `.cache/evidence/filesystem-installed.txt`, [access_extended component](../.cache/evidence/native-access-extended-20261103-r7/report.md) | Real directory-relative FIFO/node operations work; authenticated-open data protection reports unsupported. November3 syscall284 component passes the static one-descriptor WRITE_OK/1040-byte destination request, malformed EINVAL22 and per-entry missing ENOENT2. Actual XNU ignores the uid argument and uses real credentials; unknown groups and unsupported rights return45. Frozen native-access-extended-v88/snapshot-r2 manifest ea082ecd26f150f13714da958cccd5dc8ade93cbffbc031bfad37b070dc358ad; only xsim-native receives it. Three attempts retained, including a final fixture-creation failure; original lsd receiving/persistence remains unverified. Full discovery2305 tests/40 expected skips passes with zero failures/errors. |
| Distinct credentials and short-BSD metadata | `.cache/evidence/native-proc-credentials-regression-corrected/summary.json`, `.cache/evidence/native-proc-credentials-regression-corrected/bank-voucher-lifetime-corrected/verification.json`, `.cache/evidence/native-proc-credentials-install/public-lifecycle-linux-leader-proof.json`, `.cache/evidence/native-proc-credentials-install/public-lifecycle-simulator-linux-leader-proof.json`, [credential notes](credentials-progress.md) | Accepted frozen v8 (snapshot SHA `33b53528`, 46 read-only files) initializes parentless tasks from actual Linux real/effective/saved UID/GID and preserves distinct Darwin credentials across fork/exec with truthful permission failures. Public host/platform-7 transitions, saved-ID exec reset and permanent privilege drop pass; privileged actors use genuine Linux root with no sudo exception. Actual target short-BSD returns64 bytes and status3 while its Linux leader is Z and a worker survives. All18 regressions plus BANK221 created/released, zero live, pass on one server3033. Host libc setreuid is a legacy shim; syscall126 verifies that backend. Original core service lifecycle and GUI acceptance remain unverified. |
| Original iOS executable main | `.cache/evidence/ios26-truncate-main-proof.json`, `.cache/evidence/bootstrap-truncate-main-proof.json` | Apple's unchanged truncate exits zero and grows a real file from 19 to 4,097 bytes, repeated in the isolated bootstrap container. |
| Simulator workqueue/kqueue | `.cache/evidence/workqueue-simulator-provider.txt` | Original Apple libc remains loaded while real workers deliver maintenance scheduling, pipe and intact Mach-message events. That bounded proof advertises 0x50 and does not cover named workloops. |
| Named workloop baseline | `.cache/evidence/workloop-installed-simulator-provider.json`, [workloop notes](workloop-progress.md) | Installed public platform7 kevent_id delivers actual keyed callbacks, pipe and Mach payloads, debounce and sync wait/wake. Modern bound-servicer data/poll behavior is being extended. Cooperative scheduling and turnstile IPC remain unsupported. |
| Auxiliary Mach transport | `.cache/evidence/native-aux-timer-acceptance/summary.json`, `.cache/evidence/original-calayer-v6/verification.json`, [aux notes](mach-aux-progress.md) | Nonempty modern auxiliary vectors and complete required-size metadata pass with the real queued message on server `7e40f702`, frozen as `native-aux-provider-v6` (snapshot SHA `28394753`). All seventeen component gates and BANK lifetime pass on one live server. The unchanged original CALayer diagnostic now renders into an actual bitmap and sends all256 pixels to Qt with zero mismatches. SpringBoard, an iOS app and GUI boot remain unverified. |
| Preallocated Mach timers | `.cache/evidence/native-aux-timer-allocator/verification.json`, `.cache/evidence/native-aux-timer-acceptance/summary.json`, `.cache/evidence/original-calayer-v6/verification.json` | V6 restores the original preallocation capacity after auxiliary metadata enlarged ipc_kmsg. Real timer creation, expiration, cancellation and destruction pass alongside the complete provider regression. The original CALayer diagnostic crosses the prior timer assertion and completes normal rendering and cleanup; no Simulator screen is claimed. |
| Boot-argument property | `.cache/evidence/bootargs3-installed-simulator.json`, `bootargs3-registry-installed-simulator.json` | Actual Apple libc resolves the emulation-owned numeric property and reads a truthful NUL-terminated empty Darwin boot-argument string; buffer/errors and original properties pass. |
| BANK routing lifetime | `.cache/evidence/bank-voucher-lifetime/verification.json`, [BANK notes](bank-voucher-progress.md) | Genuine voucher recipes preserve actual donor/recipient task identity; abandoned ports and departed-donor survivor references all release in one live server. Accounting/persona remain unsupported. |
| Original bootstrap main | `.cache/evidence/bootstrap-launchd-sim-main-proof.json`, `.cache/evidence/bootstrap-v6-local-host/verification.json`, [bootstrap progress](bootstrap-progress.md) | Original trampoline parent check-in succeeds and original launchd_sim reaches its actual main. On v6, its original child and same-server frozen host listeners remain alive for a bounded observation exceeding 12 minutes; actual endpoint requests complete. Original daemon startup and full bootstrap completion remain unverified. |
| Host endpoint registration | `.cache/evidence/bootstrap-v8-managed-host/verification.json`, `.cache/evidence/bootstrap-v8-managed-host/original-forwarded.log`, `.cache/evidence/bootstrap-v8-managed-host/original-endpoint.log` | Genuine root accepted v8 runs unchanged liblaunch_sim and launchd_sim. Original register/find/unregister and actual returned-right delivery pass. All three frozen managed v2a services resolve through the original child's returned context with the same rights as direct lookup; endpoint and context refs restore. Focused forwarding exits 0. The retained initial combined probe exits10 solely because its separate bootstrap_register(name,NULL) self-registration cleanup returns1103. |
| Original System and user import | `.cache/evidence/bootstrap-v5-system-only/verification.json`, `.cache/evidence/bootstrap-v7-runningboard/warm/launchd.log` | Both genuine System and iOSUser import phases finish on the v7 warm core retry. Error134 rejects the opposite session's jobs as expected. Earlier v5 on-demand import also passed. This establishes domain import, not an original daemon lifecycle. |
| Dataless spawn attributes and I/O policy | `.cache/large/native-spawnattr-iopolicy-provider-v13/snapshot.json`, `.cache/evidence/native-spawnattr-iopolicy-regression/summary.json`, [attribute notes](spawnattr-progress.md) | Accepted frozen v13 (SHA `b0d52d47`, 118 read-only files) provides real dataless attribute storage while preserving the pinned object layout. Unknown policies reject with EINVAL22 and explicit unsupported process policies with ENOTSUP45 before spawn; direct I/O-policy GET/SET also return truthful errno45 with thread-local checks. Original security-transition resolution remains intact. Host/platform7, default-spawn and SETEXEC checks pass, as do all18 gates and BANK111/111/0 on server9401; 68 tests pass. Original xpcproxy crosses the missing binding, but its requested policy remains unobserved. |
| Original core job scheduling and daemon main | `.cache/large/bootstrap-core-v14-capture/snapshot.json`, `.cache/evidence/bootstrap-core-v14-survivors/main-verification.json`, [bootstrap progress](bootstrap-progress.md) | On accepted v14 production bytes, unchanged RunningBoard and distnoted reach their actual main functions. Original SHA/UUID identities and 336 live main bytes match; actual frame returns are0x10000084a and0x10000369a. Both original executable maps replace xpcproxy. System/iOSUser imports remain unfinished during 90 seconds. Original unload exits 0 after 20.28 seconds, but server 51 receives SIGSEGV/wait 139 and daemon/host survivors remain. The container is not OOM-killed; no dump is recovered. Service lifecycle and clean shutdown remain false. Frozen capture SHA `5f9c41a4` preserves exact reproduction inputs. |
| Process events and actual stale receipts | `.cache/large/native-process-events-provider-v14/snapshot.json`, `.cache/evidence/native-process-events-acceptance/verification.json`, [process notes](process-events-progress.md) | Accepted v14 SHA `a90f98bd` contains137 read-only files with production bytes identical to provisional v14f. Workqueue/workloop modules call their linked engine directly. Real child exec/death and original Simulator libdispatch registration/event/cancel callbacks plus actual wait/reaping pass. Actual ESTALE70 reaches the registered callback, which retries deletion and cleans the manager. Supported EXIT/FORK/EXEC use real process channels; unsupported exit status/details return45 and absent PID returns3. All18 regressions and BANK111/111/0 pass on server11992;74 tests pass. Original daemon lifecycle, muxed Mach-send source and GUI remain unverified; bootstrap separately verifies RunningBoard/distnoted main. |
| Accepted process-event bootstrap installation | `.cache/evidence/bootstrap-process-events-v14f-install/verification.json`, `.cache/evidence/bootstrap-process-events-v14f-install/accepted-equivalence.json`, [bootstrap progress](bootstrap-progress.md) | All nine installed production hashes equal accepted v14 SHA `a90f98bd`, identical to provisional v14f SHA `293bcec2`. Only host/simulator xsim adapters differ from v13; the same owned prefix is reused. Unchanged original truncate exits 0 in 21.92 seconds and grows 19 to 4097 bytes. Original core mains are verified separately; installation does not establish a GUI result. |
| Retired-parent unload crash and server evidence | `.cache/large/bootstrap-core-v14-unload-capture/snapshot.json`, `.cache/evidence/bootstrap-core-v14-unload-trace/core-parent.stdout`, [bootstrap progress](bootstrap-progress.md) | Frozen capture SHA `64ffdda9` contains the real server core and exact accepted ELF. A live child check-in after original launchd_sim parent death calls dtape_semaphore_up(NULL), SIGSEGV at0x8. The parent dead flag is true and its task/fork semaphore are null. Original unload still returns zero; server survival and clean shutdown fail. The runner records raw server stat/status and attributes zombie wait139/signal11 only to the original PID/starttime. The serialized lifecycle correction is pending kernel acceptance. |
| Bounded bootstrap launch and host rendezvous | `tools/run_simulator_bootstrap.py`, `.cache/large/bootstrap-host-rendezvous-v13-capture/snapshot.json`, `.cache/large/bootstrap-on-demand-rendezvous-v13-capture/snapshot.json`, [capture plan](simulator-acceptance-capture.md) | Preflight verifies immutable snapshots, installed provider/Apple hashes, staged plist modes and the owned live server. Qt starts before SFB and its lifetime is recorded. Original on-demand bootstrap imports both domains; unchanged liblaunch_sim registers/finds/unregisters all four real host/context rights. The first20-second unload expires; a120-second container bound permits subsequent original unload 0 after20.25 seconds, runtime/host absence and Qt reaping on unchanged server57. Genuine modern-libxpc child initializer, core daemon main and all four GUI acceptance checks remain unverified. |
| Provisional v16 canonical rendezvous and cleanup | `.cache/large/bootstrap-v16-rendezvous-capture/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen39-file capture SHA `7e0bd7b9` verifies actual canonical registration/find/unregistration and all three current managed service rights with combined provisional provider `08c9b08a`. Original on-demand unload0 completes in20.38 seconds, same server51/starttime survives, runtime/host absence and Qt reaping pass. Original spawn diagnostic exits1 in unsupported fileport_makeport4158 before spawn returns; child logs are empty. Positive initializer, original UI and combined kernel acceptance remain pending. |
| Original daemon shutdown after parent unload | `.cache/evidence/bootstrap-shutdown-tail-20261025-r47/report.md`, `.cache/evidence/bootstrap-core-daemon-lifecycle-20261025-r46/report.md`, `.cache/large/bootstrap-proc-terminate-20261025-r45/provider/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | PASS for bounded activated-six-job shutdown and retained relaunch on unchanged composition 85fc6aad, server ab12ac16 and kernel c0639e7f. Two normal windows authenticate all six identities/readiness and actual terminal statuses. Original paired waits on relaunch reap notifyd, RunningBoard and distnoted with status 15, both cfprefsd instances and logd with status 0, then parent exits 0. Host unload takes 1.617789 and 3.323432 seconds at the unchanged deadline. A separately labeled held third diagnostic captures six call 7 returns of 15, public wrappers 0/output 15, six original waits and parent 0; unload takes 9.881139 seconds. Its extended hold is not normal-gate proof. The worker has at least 7.794514 seconds of observer pauses. Historical r46 status 9 sender and complete cause remain unresolved; no failing backend operation is captured or changed. No original cleanup signals or provider/Apple changes. Collector fixes qualify; 45 focused checks plus a ledger regression and 765 sequential tests pass with zero skips. Final owner checks retain the prefix, server, v83, power bridge and startup data with no original/managed/tracer survivors. Startup Status, metrics, held work and four GUI checks are unchanged. |
| V17c core startup and logging receiver wait | `.cache/large/bootstrap-core-v17-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | All nine installed production hashes from provisional `5137ecea` equal accepted v17c `d82a072f`; original truncate exits0 and grows19 to4097. Fresh original launchd main starts both imports, but neither finishes in120 seconds. A30-second post-main trace captures a215-byte logging send blocked from socket inode3670581 to peer3667805; the live fd-holder scan finds both endpoints in launchd193. Receiver registration and queue state remain unmeasured. Original unload completes and server51/start3855179 survives; distnoted357 remains, so full cleanup and all GUI acceptance checks remain false. Frozen122-file capture SHA `acae0f4d` preserves the result. |
| Original logd and named READ close/delete | `.cache/large/bootstrap-logd-close-v17-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Adding the original SystemLoggingSocket claimant logd to the five core jobs, then isolating logd alone, still leaves original logd main and imports unverified. Actual launchd READ ADD `0x385` succeeds, actual close(9) notification follows, and matching DELETE `0x186` returns one EV_ERROR receipt/data2. This identifies the retained VANISHED/DISPATCH2 lifecycle boundary; kernel owns the fix. Frozen543-file capture SHA `3c52fe39` passes shared verification. Final minimal run unloads with no original or managed survivors, reaps Qt and preserves server51/start3855179. Earlier distnoted survival and all four UI acceptance limits remain. |
| Named VANISHED/DISPATCH2 close lifecycle | `.cache/large/native-vanished-provider-v18/snapshot.json`, [vanished notes](vanished-progress.md) | Accepted301-file v18 SHA `58015e6f` retains real named notes across descriptor close until the required lifecycle completes. Six lifecycle modes, all18 component gates, original Mach-send and PROC cleanup, manager priority, concurrent setup,83 tests and BANK111/111/0 pass on server16211/start4106963. All nine production hashes equal provisional `1a38b916`. Bootstrap independently observes original READ ADD, actual close and matching DELETE return0, advancing the child to original logd loading; service main/import completion and UI remain unverified. |
| FULLPATH backend and original API lifecycle | `.cache/large/native-fullpath-provider-v19d/snapshot.json`, [FULLPATH notes](fullpath-progress.md) | Accepted402-file v19d SHA `0f38b35b` passes all18 component gates,83 tests,BANK111/111/0 and focused original API namespace/buffer/lifecycle controls. All nine production hashes equal provisional `430c7b9a`; no reinstall is needed. Bootstrap independently verifies actual original FULLPATH request and logd main. Original child Task4 returns success with NULL, causing check-in refusal; that later authority-transfer boundary remains separate. Permission-test limits are recorded in the component notes. |
| Original logd FULLPATH initializer | `.cache/large/bootstrap-v19d-logd-main-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional v19d `430c7b9a` passes independent original API namespace, bounds and lifecycle cases. Actual original logd FULLPATH1036/options0 returns0, then hardware observation records LC_MAIN `0x10000739e`; original process subsequently exits1. Frozen129-file capture SHA `c486d9d9` passes verification. Minimal unload is clean and server survives. Full kernel acceptance was pending; original logd readiness/import completion, six-job full cleanup and GUI acceptance remain unverified. |
| Provisional SETEXEC Task4 actions and rollback | `.cache/large/native-spawn-port-provider-v20d-provisional/snapshot.json`, [spawn action notes](spawn-port-actions-progress.md) | Provisional493-file provider `90c88e47` passes real special-port transfer, explicit NULL, ordered actions, rollback/right-lifetime and concurrent-admission controls, all18 component gates, BANK111/111/0 and83 tests. Ordinary nonempty port actions remain unsupported45. Original integration is held at the host per-user context RPC; no accepted-provider or original logd authority-transfer claim is made. |
| Default-signal source and offline integration | `.cache/large/native-signal-redelivery-source-v2/snapshot.json`, `.cache/large/native-signal-offline-provider-v1c/snapshot.json`, [signal notes](signal-redelivery-progress.md) | Reviewed source `5a378447` uses checked raw Linux TGID/TID and tgkill in default-fatal/stop branches, with no group fallback; failure first attempts exit_group(127) without a write. Offline candidate `a90bb42c`, independently reviewed `b84be5dc`, links host/platform7 adapters and a checked redirect of the original registered handler, sharing the original signal state/converters/restorer. Enabled same-path builds reproduce byte-for-byte; option-off outputs match the committed builder. Full source compilations and 91 tests pass. No provider is installed or executed. Signal return/mask restoration, actual fatal/stop isolation, fork/wait and HID causality remain unverified. Nonzero apptype and SETEXEC Nano/role refusals remain; task/thread policy, AF_UNIX, new VM effects and original UI acceptance stay disabled or unverified. |
| Source-only received-descriptor ownership | `.cache/large/bootstrap-message-receive-source-v30-v2/snapshot.json`, [receive notes](message-receive-progress.md) | Reviewed dormant source `cb90bcff` with independent GO `e9e70130` inventories all successful recvmmsg results before any throwable processing, with ownership separate from malformed raw views. Real local socket/pipe UBSan controls cover allocation failures, batch/truncation cleanup, sender-copy survival and sync-pipe-only outbound transfer; both full pinned translation units and 96 repository tests pass. The inherited empty-outbound null-header expression is fixed. The subsequent offline composition links this code; installation and runtime behavior remain unverified. Server continuation after receive exceptions, full Call validation/interrupted-RPC behavior, lifecycle cleanup and registry/ROOT integration remain unverified or absent. No original runtime or GUI acceptance follows. |
| Offline dormant-server compile/link | `.cache/large/native-dormant-server-composition-v30/snapshot.json`, [composition notes](server-composition-progress.md) | Frozen `f5ef8648` composes the reviewed task/thread, fresh-launch, retained-admission and received-ownership patches against retained v27 inputs. All 120 translation units rebuild, both archives are recreated and the complete server links offline as ELF `28db901c`. Trusted launch configuration remains empty, ROOT creation is rejected and task/thread leases return unsupported. No server execution, installation, runtime behavior, scheduling effect or UI acceptance is proved. |
| Source-only retained policy operations | `.cache/large/native-policy-admission-source-v29-v2/snapshot.json`, [admission notes](policy-admission-progress.md) | Dormant source `53fe9883`, independently reviewed `41f58752`, retains exact task/thread identities through post-end publication or rejection, cancels observations before mutation invalidation, and rejects invalid eternal IDs. Controlled production-function tests, four full pinned translation units and 92 repository tests pass. No lifecycle callers, helper lease wiring, ROOT admission or scheduling effects are activated. Existing kernelAsync cleanup allocation failure is fatal; allocation-failure recovery and actual concurrent lifecycle remain unverified. The live v27 UI HOLD remains. |
| Source-only fresh-launch provenance | `.cache/large/bootstrap-fresh-launch-source-v29-v1/snapshot.json`, [fresh-launch notes](fresh-launch-progress.md) | Dormant source `f4a18ce6`, independently reviewed `0660e56d`, checks the held-child gate, retained pidfd/chain identity, bounded initial check-in envelope and one-use loader claim. Production-function controls, three full pinned C++ translation units and 91 tests pass. Only the initial loader stage is established by the source contract; pinned vchroot/dyld/init files do not prove execution. No trusted manifest or registry/ROOT consumer exists. Actual Binding provenance, outer record lock order, collision-atomic publication, lifecycle retirement and dtape retention remain required. No provider integration/runtime or scheduling effects are accepted; initproc and nonzero-policy refusals remain. |
| Source-only main-thread policy helper | `.cache/large/bootstrap-thread-policy-v28-source-candidate-v2/snapshot.json`, [thread policy notes](thread-policy-progress.md) | Dormant helper `7cb67536`, reviewed `81a04df1`, fixes exact getter count, static default/dead semantics, stale-cache invalidation and unique-attempt publication. Isolated controls, both full translation-unit compilations and 90 repository tests pass. Actual bounded main-thread observation preserves SCHED_OTHER/inherited nice; stored LEGACY and USER_INITIATED ceiling do not establish scheduling effects. A real retained-identity lease and lifecycle/policy/scheduler epoch invalidation before mutation and publication remain mandatory. No provider activation or runtime acceptance is claimed; the live v27 HOLD remains. |
| Source-only spawn policy refusal and task state | `.cache/large/native-task-policy-source-v28b/snapshot.json`, [spawn policy notes](spawn-policy-progress.md) | Reviewed dormant v28b `bdc3326d` rejects explicit nonzero apptype with ENOTSUP 45 before action reads, Mach references or backend delegation. Task provenance distinguishes requested/effective knowledge and implemented effects; selected XNU inheritance, category/default/count/reference semantics and transient exec-copy publication pass local controls. Full task/process translation units compile and 90 repository tests pass; independent review `b5660d42` approves this source scope. No provider is linked, installed or activated. ROOT, scheduling capabilities and leases remain unavailable; Daemon policy and role/Nano transactions remain unimplemented; actual UI acceptance remains unverified. The live v27 HOLD is unchanged. |
| Measured UI app, daemon and Nano spawn state | `.cache/large/native-app-default-provider-v32/snapshot.json`, `.cache/evidence/native-app-default-v32/exact184-app-default.json`, [UI spawn notes](ui-spawn-state-progress.md) | Frozen component v32 SHA `dedb41ca` contains 352 read-only payloads and the ten tested production files. The exact original SpringBoard outer 184-byte request (flags 0x400c, APP_DEFAULT 0x100, Darwin role 2, clamp 0, no port actions) changes measured ENOTSUP 45 to real child success 0, stored type 5/public role 7 and actual IPC donor/live/denap bits 11 with receiver false; Nano remains 0. App fork, app-to-Adaptive exec, clamp 45 and failed-exec 2 preservation pass. Prior v31 inner SETEXEC/Nano/Adaptive/STANDARD controls, all 18 regressions and BANK 111/111/0 pass on unchanged server 1837/starttime 714237; 155 repository tests pass. Scheduler promotion remains none; no donated-boost delivery or original UI/GUI acceptance is claimed. Original UI/GUI acceptance is measured separately. |
| Caller Mach-port copyout component | `.cache/large/native-s2c-wake-identity-v37-capture-v1/snapshot.json`, `.cache/large/native-s2c-wake-identity-v37-components-v1/snapshot.json`, `.cache/large/native-v37-original-s2c-review-capture-v1/snapshot.json`, [kernel notes](native-kernel-progress.md) | V37 server `44e99f6d`, provisional `fdf4c805` and identical-production component-status successor `47de7449`, returns impersonation during S2C so the executor owns its actual wait and the client can answer. Same-task OOL transfers two descriptors and 24,576 exact bytes; inline, all18, BANK111/111/0 and159 repository tests pass. Fresh component control repeats0/20.396s. Independent original review `e33c621f` verifies completed24,576/61,440-byte asynchronous copyouts into unchanged launchd_sim on bootstrap server33/start584954. That warm original run takes the explicit system-logger EADDRINUSE48 fallback. Logging, original service lifecycle and all four GUI checks remain open. Historical v33/v35/v36 failures and HOLD limits remain in the notes. |
| Host spawn diagnostic pipe lifetime | `.cache/large/native-spawnattr-stderr-provider-v38/snapshot.json`, `.cache/large/native-spawnattr-stderr-v38-capture-v1/snapshot.json`, [kernel notes](native-kernel-progress.md) | Accepted v38 `470b21d7` removes optional adapter diagnostic writes that killed the real per-user host launchd with SIGPIPE when inherited stderr had no reader. Only host/simulator libxsim changes; the eight other production files retain accepted v37 bytes. All 18 gates pass in 500.947 seconds, BANK 111/111/0 and exact OOL pass on the same aux server 1973. Managed-context list exits 0 in 0.580 seconds. Ordinary writes retain SIGPIPE 13. Display independently passes the unchanged original-library bridge without a persistent stderr sink. Original simulator logger sockets and all four acceptance checks remain separate. |
| Original six-job UI spawn and initializer boundary | `.cache/large/bootstrap-ui-v37-first-capture-v1/snapshot.json`, `.cache/large/bootstrap-ui-v37-warm-capture-v1/snapshot.json`, `.cache/large/native-v37-original-s2c-review-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen75-file first capture `2ac0e4b6` installs exact v37 and passes original truncate0/22.323s. Its original six-job run samples two actual parent sendto waits on logging fd10 and unchanged child initializer RPCs; unload0 leaves child zombies. Frozen89-file warm capture `67990a6c` reuses the same provider/prefix after owned debug-server recovery. Original logger bind reports EADDRINUSE48; both imports finish and independent raw-log review verifies two complete original asynchronous S2C/copyout chains. Actual RunningBoard/backboardd frames reach notification setup; the live main-byte comparison is still pending. Notifyd maps but remains in the loader at120s. Warm run0/199.963s and unload0/20.290s preserve server33/start584954, while child zombies134/0/139 and forced notifyd cleanup9 fail clean lifecycle. No managed host or Qt is submitted in these narrow runs. Service readiness and all four GUI acceptance checks remain false. |
| Original backboardd firehose mapping and startup crash | `.cache/large/bootstrap-v38-trace-firehose-causal-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen capture with 86 files `8a65aca0` on accepted v38 `470b21d7` records original backboardd hardware entry with metadata pointer 0x800 before proc_pidinfo. The latter returns 56 with RBX unchanged. A separate original libdispatch capture measures mach_vm_map(size0x40000, flags0x4e000003, object0, copy0, protections3/7, inheritNONE2) returning 46 with output 0x1000 unchanged. Actual firehose and voucher returns are NULL; the original caller adds 0x800 before metadata initialization. This explains the observed startup SIGSEGV and demands a real anonymous mapping backend. Original logd check-in passes separately; logger EADDRINUSE fallback remains unresolved. Bounded original unload preserves the server but requires notifyd SIGKILL, so service readiness, clean lifecycle and all four acceptance checks remain open. |
| First v39 original replay and pre-firehose initializer wait | `.cache/large/bootstrap-v39-original-mapping-passage-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 74-payload capture `afb2f562` on accepted v39 `6aa07b00` replays the exact seven-job stage with genuine logd on the new bootstrap prefix with the unchanged 256-byte loader and no display insertions. Load 0, unload 0 in 20.939 seconds, no originals live after the 45-second cleanup, no forced SIGKILL, and server 33/start 990777 survive; the passive monitor records the original SpringBoard executable mapping untraced at 32.2 seconds. The hardware observer places all four verified libdispatch sites in untraced backboardd 758 but no site hits in 120 seconds because the main thread waits in `__xpc_init_pid_domain` inside the dyld initializer chain for a Mach reply the logging-blocked parent cannot send, before the firehose call. The anonymous mapping fix is therefore not yet measured in an original process. The first run bound the system-logger socket at the truncated 103-byte host path, so the warm replay meets EADDRINUSE 48 like the v38 causal baseline. Service readiness, clean lifecycle and all four acceptance checks remain open. |
| Warm v39 firehose strict passage and immediate post-metadata SIGILL | `.cache/large/bootstrap-v39-warm-firehose-passage-capture-v1/snapshot.json`, `.cache/large/native-v39-original-passage-review-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 82-payload capture `2cb9966b` on accepted v39 `6aa07b00` with the kernel strict observer handoff `032dfddb` records original backboardd 2758's actual map tuple, size 262144 with flags 0x4e000003, protections 3/7, inheritance NONE 2 and copy 0, returning 0, a readable zeroed mapping at 0x72e4c4e2b000, port construct 0, the same non-NULL voucher pointer and metadata pointer 0x72e4c4e2b800 with entry, completed store and intended callback-return on one thread. The original launchd_sim explicitly logs system-logger bind EADDRINUSE 48 at 09:03:04.290374. Kernel review `cf659421` verifies the same seven events, counted once. This clears the 46-to-NULL-to-0x800 startup blocker. About 0.2 seconds after the passage, backboardd 175 exits due to SIGILL at 09:04:15.783788, with respawn 224, runningboardd 168 and 215, and system logd 182 all exiting due to SIGILL before the 09:06 unload, so the faulting instruction is the next measured target under the unchanged 256-byte loader. Load 0, unload 0 in 20.412 seconds, notifyd requires SIGKILL, and server 33/start 990777 survives its second full original run. Service readiness, clean lifecycle and all four acceptance checks remain open. |
| Actual firehose memory-port SIGILL fault captured | `.cache/large/bootstrap-v39-sigill-fault-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 88-payload capture `1a87ecf3` on accepted v39 `6aa07b00` with the kernel's measured fault observer `7428ad24` (explicit signal catchpoint, no code patched) records the real SIGILL as a SignalEvent on original backboardd 7014/guest 636 at 09:24:40.644. RIP 0x7c43f627c040 is libdispatch vm+0x3a040, a deliberate ud2 crash stub; RAX and RDI hold 46 and the string at RCX is Apple's own "BUG IN CLIENT OF LIBDISPATCH: Unable to make memory port". Frames run from the stub through libdispatch+0x2a452/0x29049/0x29333/0x29357 from libsystem_trace+0x6f10 inside the dyld_sim initializer chain. The causal chain is complete: the anonymous map fix and metadata init pass, then firehose buffer creation fails to make the memory port, receives truthful KERN_NOT_SUPPORTED 46, and Apple's DISPATCH_CLIENT_CRASH executes ud2, killing backboardd, runningboardd and logd during startup. This resolves the memory-entry notes' open question: the firehose path is a deliberate client crash, not a graceful branch. Kernel owns the real memory-port backend. Load 0, unload 0 in 20.322 seconds, notifyd requires SIGKILL, server 33/start 990777 survives its fourth full original run. The fault is captured, not fixed; service readiness, clean lifecycle and all four acceptance checks remain open. |
| Provisional original firehose named-entry passage | `.cache/large/bootstrap-v40-provisional-original-passage-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen143-payload capture `c844e2c0` installs exact provisional provider `e2120753` in a new owned prefix with the unchanged256-byte loader and the same seven original jobs. Unchanged Apple truncate exits0 in20.692s and grows19 to4097 bytes. The cold run measures logger-blocked sendto and original initializer waits before make-entry, not a failed backend request. The warm run records original backboardd2457 calling libdispatch+0x29dae on the same thread with target259, size0x40000, permission0x400001, parent0 and a real shared memfd source, returning0 with port4099. This is provisional original passage only; source VM serialization, maximum-protection enforcement and registered-port handoff remain unaccepted, so no accepted gate or metric changes. Original logd exitsSIGILL before unload and is the next diagnostic target. The later backboarddSIGILL occurs during unload and is not a startup failure. Warm run0/260.482s, unload0/20.409s and server39/start517126 survive, but notifyd requiresSIGKILL. Service readiness, clean lifecycle and all four acceptance checks remain false. |
| Original logd read/write maximum mapping boundary | `.cache/large/bootstrap-v40-provisional-logd-map-ceiling-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen76-payload capture `407de832` retains the same provisional `e2120753` provider, owned prefix, unchanged256-byte loader and seven original jobs. Corrected hardware observer `fa10ce05` captures34 complete same-thread map call/return pairs in original logd4313/start584254 and no make-entry call. Its actual anonymous mach_vm_map(target259,address0,size0x40000,mask0,flags0x4e000001,object0,offset0,copy0,current3,maximum3,inheritNONE2) returns46 at originalVM0x100010237 and leaves address0; the same thread takes SIGILL/si_code2 at originalVM0x1000103c6 two milliseconds later. The original ud2 and surrounding64 bytes match imageSHA42b47338. The fault precedes unload by11.146s, so it is a startup failure requiring a genuinely enforced read/write ceiling rather than the existing all-protection allocation. Run0/265.434s, unload0/20.474s and server39/start517126 survive, but notifyd requiresSIGKILL. Provider acceptance, service lifecycle and all four Simulator acceptance checks remain false; no accepted gate or metric changes. |
| Original anonymous VM allocation boundary | `.cache/large/bootstrap-memory-entry-v24b-warm-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 175-file capture `e488211a` on reviewed v24b `cfbdcf8d` observes original logd Task 4, main, check-in and real UUID success. It then traps at original VM 0x1000103c6 with result 46 from a different anonymous mach_vm_map call, size 0x40000/object 0/flags 0x4e000001. The optional cache make-entry site is unhit, so its runtime fallback remains unverified. Normal unload now leaves no original/managed survivors, reaps Qt and preserves server 57/start 1186992. The six-job UI set is staged without making optional logd sharing a prerequisite. Readiness and GUI acceptance remain false. |
| Truthful memory-entry errors | `.cache/large/native-memory-entry-errors-provider-v24b-provisional/snapshot.json`, `.cache/large/native-memory-entry-errors-v24-review-v1b/snapshot.json`, [memory-entry notes](memory-entry-progress.md) | Reviewed provisional v24b `cfbdcf8d` changes only the server from v23b. Actual make-entry and fixed/anywhere map requests return KERN_NOT_SUPPORTED 46; public output sentinels and all 56216 source bytes remain unchanged. A subsequent genuine Mach allocate/destroy succeeds, and server 2211/start 1059794 survives all 18 regressions, BANK 111/111/0 and 88 repository tests. No named object, mapping or genuine shared-memory backend is implemented. Original logd's static error branch logs and returns without an unconditional trap; actual fallback behavior remains unverified. |
| Original UUID passage and memory-entry boundary | `.cache/large/bootstrap-bootsessionuuid-original-capture-v2/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Independently installed v23b `061624c3` records five actual original logd watches, paired check-in success and original libtrace UUID return 0 with the actual Linux boot ID and length 37. Frozen 124-file capture `9fcd5a6e` preserves the later real MIG 4817 request: size 56216, target 259, parent 0, permission 0x400001 and an unlinked read-only private file mapping. The server aborts on unsafe `_mach_make_memory_entry`, wait 134; original parent/logd survive and normal unload fails. Only explicit owned-container recovery clears them. Sustained readiness and all four acceptance checks remain false. |
| Original system-logger pathname | `.cache/large/bootstrap-system-logger-socket-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen `509fe55d` proves silent expanded AF_UNIX truncation to 103 bytes and a stale socket inode that full guest unlink misses. Original v23b bind returns 0, but its reused configuration again returns EADDRINUSE 48. Pinned prior-node removal was recovery only; full pathname mapping and genuine unlink/rebind lifecycle remain pending. |
| Real boot-session UUID backend | `.cache/large/native-bootsessionuuid-provider-v23b-provisional/snapshot.json`, [watchports notes](watchports-progress.md) | Frozen 1,426-file provisional v23b `061624c3` preserves tested candidate `1e268440` production bytes and changes only two adapters from v22d. The read-only kern.bootsessionuuid property uses actual Linux kernel boot_id and passes original libc/public/raw/numeric, fork/exec/error controls, all 18 component regressions, BANK 111/111/0 and 88 repository tests. Existing five-watch spawn also passes. Original libtrace UUID passage now passes independently; later memory-entry abort prevents sustained service readiness. |
| Public boot-session UUID contract | `.cache/large/bootstrap-bootsessionuuid-public-verification-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen public fixture `d84d4a85` passes original platform 7 libc and host ABI on provisional candidate `1e268440`. Name2oid/public/numeric/raw agreement, exact 37-byte string, short-buffer atomicity, EFAULT/EPERM, fork and exec consistency match externally recorded actual Linux boot_id. Independent verification `eb144dd7` pins fixture/candidate hashes and actual host/container boot-ID reads. Independent original logd UUID passage now passes; its later memory-entry request aborts the server. |
| Original WATCHPORTS ownership and logd check-in | `.cache/large/bootstrap-watchports-v22d-checkin-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Same provisional v22d `fe214248`: actual server registry shows five real watches on original logd ns173/Linux1164. Hardware observation records Task 4 return 0/port 1799, original main, and paired com.apple.logd check-in return 0/port 4871. It then traps in original libtrace at VM 0x18a81 because kern.bootsessionuuid fails with ENOENT. Frozen 146-file capture `558ec7f7` passes verification. Minimal unload leaves no original/managed survivors and preserves server 39/start 715210; reused configuration logs system-logger socket EADDRINUSE, so filesystem cleanup remains limited. Service readiness, full imports and GUI acceptance remain unverified. |
| Original WATCHPORTS Task 4 transfer | `.cache/large/bootstrap-watchports-v22d-original-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Independently installed provisional v22d `fe214248` maps untouched original logd PID 331/start 727682. Hardware observation at verified original libxpc bytes records managed Task 4 return 0/port 1799. Main/check-in breakpoints do not fire during the 70-second window; blocked RPC identity, import completion and service readiness remain unverified. Frozen 138-file capture `84aaab17` passes verification. Minimal unload leaves no original/managed survivors, reaps Qt and preserves server 39/start 715210. Full UI cleanup and all four acceptance checks remain unverified. |
| Scoped WATCHPORTS kernel gate | `.cache/large/native-watchports-provider-v22d-provisional/snapshot.json`, [watchports notes](watchports-progress.md) | Frozen 1,290-file provisional v22d `fe214248` preserves the ten production hashes tested in v22c `575e57c6`, including host launchd. Real watch lifetime and authenticated parent/child transactions pass eleven public controls, five admission controls, authentication, EINTR/EFAULT and three allocation-failure cleanup controls, all 18 regressions, BANK delta 111/111/0 (final 219/219/0), and 86 repository tests. Scheduling matches XNU prioritize_launch=0. Original five-watch, Task 4 and logd check-in integration passes in capture `558ec7f7`; full provider acceptance and service readiness remain pending. |
| Public WATCHPORTS lifetime controls | `.cache/large/bootstrap-watchports-public-verification-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional candidate `575e57c6` passes eleven public platform 7 spawn controls: five watches, null/dead/duplicate/invalid names, exec transfer, fork noninheritance, requested SIGDEF, failed-exec preservation, replacement, receive-right destruction and queued receive-right movement. Independent verification `d67327a7` pins each executed fixture and actual child pipe report validation. Parent Task 4 stays unchanged and transactions return to zero. Separate admission verification `9e57e906` adds five passing controls for unsupported apptype/flags/QoS, mixed actions and rejection of binding another transaction to an already watched child. Current v1f adds report logging and is build-verified only. Kernel regression gates and original five-watch/Task 4/check-in integration pass; sustained service readiness remains pending. |
| Original launchd WATCHPORTS spawn boundary | `.cache/large/bootstrap-v21b-original-watch-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Actual original launchd1208 calls xpcproxy_sim spawn with flags0x400c,184-byte attributes and five type3 watch actions. Frozen offline contract `22617971` decodes apptype0x400/Interactive: the adaptive assertion branch is not selected. The October14 scope decision selects real watch lifetime with XNU prioritize_launch=0 scheduling; scheduler donation is a separate gate. The first adjacent same-thread entry/return pair returns-45; later shared-dispatcher return hits are excluded from spawn claims. Frozen121-file capture `1d7e0ec7` passes verification. Original unload leaves no runtime/host survivors and preserves server39/start4986687. A genuine watch backend is required; original logd readiness and coherent acceptance remain pending. |
| Explicit host importance-watch capability | `.cache/large/bootstrap-host-launchd-provider-v21b-provisional/snapshot.json`, `.cache/large/bootstrap-v21b-host-context-capture-v1/snapshot.json` | Pinned Darling host `cedfb834` omits only optional watch-right acquisition/action construction through an explicit unavailable capability; kernel type3 remains unsupported45. Reviewed provisional10-file composition `6cc4374a` keeps all native9 bytes unchanged. Actual host context/submission and original minimal load/unload pass existing bounds, server39/start4986687 survives and no runtime/host survivors remain. Original logd does not map during120 seconds; Task4/check-in and coherent acceptance remain pending. Frozen capture `06db70a8`;86 tests pass. |
| V20d host context request boundary | `.cache/large/bootstrap-v20d-peruser-action-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional `90c88e47` reaches the host helper's manager PID RPC. The host manager dispatches other requests and forks children. Actual child705 requests `/sbin/launchd` with SETEXEC flags0x40 and one type3/new_port2051 action; the adapter returns-45 and child exits45 before exec. Frozen26-file capture `b9a3c799` passes verification. Kernel owns this measured action contract; original logd replay and provider acceptance remain pending. |
| Original logd Task4 and check-in | `.cache/large/bootstrap-v19d-port-actions-capture-v1/snapshot.json`, `.cache/large/bootstrap-v19d-logd-context-capture-v1/snapshot.json` | Original xpcproxy setter requests Task4 port1799 and returns0. Actual spawn backend receives flags `0x4040` and a32-byte block with one PSPA_SPECIAL action/new_port1799/which4, then same-PID exec succeeds. Separate original child initializer receives Task4NULL and check-in returns141. Frozen246-file action capture SHA `15d7061e` passes verification. Final unload preserves server but leaves respawned logd4037, later a zombie; full cleanup and service/UI readiness remain unverified. Kernel owns real action transfer and right lifetimes. |
| Default workqueue manager priority and original Mach-send lifecycle | `.cache/large/native-manager-priority-provider-v17c/snapshot.json`, [manager notes](manager-priority-progress.md) | Accepted232-file v17c SHA `d82a072f` preserves actual requested QoS and serving TSD4, including the original manager request `0x02000000`. Unchanged original Mach-send registration, real send-dead data1 and cancellation pass. Actual fd-close/reuse metadata cleanup and eight-thread concurrent setup pass, along with all18 component gates, BANK111 created/released and0 live, original PROC lifecycle and83 repository tests on server15399/start3833517. Production bytes equal provisional `5137ecea`; no owner reinstall is needed. Bootstrap import/logging wait and distnoted survivor, display host zombie and original UI acceptance remain separate limits. |
| Local frozen display hosts | `.cache/evidence/bootstrap-v8-managed-host/verification.json`, `.cache/evidence/display-managed-host-v2a/verification.json`, `.cache/evidence/display-managed-original-wire-v6/verification.json` | Frozen managed host v2a (snapshot SHA `9299042e`, 48 read-only files) uses inherited task context and ordinary launchctl submit. Bootstrap independently verifies genuine root v8 manager/host lifetime and public/raw/transferred-context lookup after22 seconds. All three services now also resolve through unchanged liblaunch_sim and the original launchd_sim child's returned context. Those endpoint checks did not prove original allocation, frame or input. Frozen runtime-host-init v1 (SHA `97457592`) stages an opt-in constructor using UUID/byte-checked original modern libxpc, actual parent rights and original platform7 SFB. Disabled and negative checks pass; positive genuine child startup remains unverified. Modern libxpc requires its process-global initialized pipe, so Task4 alone is insufficient evidence. Accepted-v14-equivalent integration then captures an actual owned IOSurface host SIGSEGV in map_lookup at0xdd14, NULL for descriptor3; its callback is absent while server33 survives. Frozen fault/provenance capture SHA `021c1140` preserves exact bytes and environment. Host stability on current v14 is not established. |
| Frozen UI host-bridge component | `.cache/large/display-ui-bridge-handoff-v1/snapshot.json`, `.cache/large/display-ui-bridge-handoff-capture-v2/snapshot.json`, [display notes](native-display-progress.md) | Frozen 68-file handoff `6e325cbf` passes fresh parent-domain verification in 118-file capture `45bcccec` on unchanged v6 provider `457ec3fa`. Platform7 probe exits0 in30.72s; complete run36.87s. Software-renderer selection, parent-legacy SFB/Indigo lookup, original IOSurface sim-to-host XPC and original CALayer/IOSurface/SFB delivery pass with 256 correct pixels and reuse fence. Qt receives the component frame and original HID receives keyboard down/up and digitizer callbacks; continuous Indigo registration succeeds after finite-host removal. HID Close is deliberately skipped. Server22/start380341 survives; a subsequent Mach callback passes and the diagnostic Qt receiver exits0. Child-domain routing, backboardd, original SpringBoard/app frame and all four Simulator acceptance checks remain unverified. Independent v37 component provider `47de7449` repeats original CALayer/IOSurface/SFB256 exact pixels and HID mask7 on display, frozen in `display-v37-host-startup-capture-v1`, SHA `c50ac545`. Accepted trace-free provider `470b21d7` independently repeats the unchanged handoff with the original ephemeral stderr and original helper. Frozen51-file capture `display-v38-tracefree-bridge-capture-v1`, SHA `85dbd5b1`, records probe0/23.726s, original256 exact pixels, reuse fence, normal graphics cleanup and HID mask7. Server47 survives and the next Mach callback passes in0.223s. This closes the provider diagnostic failure. APFS original-file readiness must precede Darling namespace creation. Accepted anonymous mapping provider `6aa07b00` independently repeats the unchanged handoff on a new display prefix with the original stderr pipe; frozen 44-file capture `display-v39-anonymous-vm-bridge-capture-v1` SHA `0701bb25` records the original-library probe 0 in 21.734 seconds, all 256 pixels, HID mask 7, a reuse fence and normal cleanup in 25.169 seconds total, and the same server 48 with start counter 996237 surviving a following Mach call 0 in 0.221 seconds. The measured 4096-byte loader composition `cbe244a7`, with only dyld `96b882bf` changed from accepted `6aa07b00` and the nine other production hashes unchanged, passes the same original graphics and HID component in capture `97b07a7f`, probe 0 in 18.308 seconds against the 21.734-second single-run baseline with identical 256 pixels, hashes, HID mask 7, reuse fence and cleanup, and the same server surviving a following Mach call 0 in 0.197 seconds; the full 18 gates were not rerun on the new loader and no daemon, GUI or general speedup is claimed. All four acceptance checks remain open. Frozen48-file Qt-to-original-HID capture `.cache/large/display-qt-original-hid-capture-v1/snapshot.json`, SHA `abd6614f`, uses the unchanged production Indigo bridge from handoff `6e325cbf`. Actual XTEST keyboard and pointer input enters Qt, crosses four real Mach sends and reaches original IOHIDEventSystem callbacks with key down/up, digitizer x0.25/y0.75 and mask7. The sender and registrant audit PID47/generation74 agree. The original component exits0 in18.529s, total31.197s, with server113 surviving a following real Mach call0/0.243s;159 repository tests pass. This is a parent-domain component; child initialization, backboardd and the actual iOS screen remain unverified. |
| Public dispatch Mach receive | `.cache/evidence/native-event-manager-regression/summary.json`, `.cache/evidence/native-event-manager-regression/frozen-verification.json`, `.cache/evidence/native-event-manager/worker-tsd-linux-nice.json`, `.cache/evidence/native-event-manager/mach-source-simulator.json`, [kernel notes](native-kernel-progress.md) | Accepted frozen v9 (snapshot SHA `c8611ef7`, 64 read-only files) creates the actual event-manager worker with exact manager priority/TSD state and real kevent polling. Public host and platform-7 Mach-receive callbacks run; both delayed-dispatch modes fire after25 seconds. All18 regressions, credential checks and BANK111 created/released with zero live pass on one server. Independent display integration crosses the original IOSurface handshake; the later host string-wire add-on allocation result and teardown failure are recorded below. |
| Loader retirement and wait publication | `.cache/large/native-wait-publication-provider-v12/snapshot.json`, `.cache/evidence/native-wait-publication-regression/summary.json`, [wait notes](wait-publication-progress.md), [loader notes](mldr-lifecycle-progress.md), `.cache/large/display-wait-v12-capture/snapshot.json` | Accepted frozen v12 (SHA `b81a9d64`, 91 read-only files) combines safe retired-main RPC descriptor/signal handling with atomic wait publication and corrected termination lock ordering. Deterministic early-wake and termination fixtures, real 1/10/100/500 ms sleeps and retired-main signal/Mach tests pass. All 18 component gates pass on server8617, with BANK111 created/released and zero live before and after the suite; 67 repository tests pass. Independent display capture (SHA `797becae`) on identical candidate bytes verifies original allocation, 256 correct Qt pixels, managed-host absence and a subsequent same-server Mach RPC. Fence, HID and original daemon entry remain separate blockers. |
| Static loader auxiliary callback, LibXPC and fork/exec component | `.cache/large/native-static-mldr-v55-aux-runtime-r3-verified/snapshot.json`, `.cache/evidence/native-static-mldr-v55-aux-runtime-r3/measured-summary.json`, [auxiliary progress](native-kernel-aux-progress.md) | Verified capture `36666de0` preserves 200 unchanged payloads and the Apple-file preservation attestation. Three controls exit 0 in 46.989/38.078/63.875s on one auxiliary server: actual static callback, held original LibXPC with live mapped backing proof, and real fork/exec with stable identity and audit generation 100 to 101. Prior timing failure and exact stopped rollback remain recorded. Candidate remains in stopped auxiliary storage; no signing-status authority, original manager advance or Simulator acceptance. |
| Genuine exec replacement witness component | `.cache/evidence/native-exec-witness-v55-aux-runtime-r2/measured-summary.json`, `.cache/large/native-exec-witness-v55-first-filter-stop-capture-r2/snapshot.json`, [auxiliary progress](native-kernel-aux-progress.md) | Frozen candidate `19a0361c` uses true pidfd/start-time and retained old-address-space EOF; no signature flags or main-image authority. Own witness and positive fork/exec controls exit 0 in 31.819/48.828s on auxiliary server 30/start4756114. Failed exec permits pthread and preserves audit version; held-writer failure, stale callback and false-EOF refusal pass. Both checkpoints bind exact mapped provider bytes/device/inode. Child unique identity 32 stays stable as generation 61 changes to 62. Only EOF-before-checkin order is measured. Existing 292-test suite passes without skips in 88.096s; final diagnostic binding was corrected, compiled and measured afterward. Failed pre-main attempt and cleanup-import error remain preserved. Normal shutdown returns 0 but retains marker 30; candidate is stopped auxiliary only. Monitor writer lifetime and existing rejected-Checkout client descriptor leak remain limits. Stop capture `fc1b2ade` preserves 248 payloads; work ended at the first filter rejection. Original manager blocker and all four acceptance checks remain unchanged. |
| Original IOSurface allocation component | `.cache/large/display-host-string-wire-v1/snapshot.json`, `.cache/evidence/display-v9-allocation-production/server-exit.json`, `.cache/evidence/display-mldr-v11-allocation/verification.json`, `.cache/large/display-wait-v12-capture/snapshot.json` | Frozen host string-wire add-on (SHA `4057c71b`) enables unchanged IOSurface allocation, mapping and 256 diagnostic pixels in Qt with zero mismatches. The historical v9 run aborted134 during teardown with a saved-reply collision. Provisional loader v11 (candidate SHA `de4bde03`) repeats allocation and pixels, then normal managed removal returns1/ENOENT but actual hosts are absent; the same server PID/starttime survives and a subsequent real Mach RPC passes. That provisional v11 acceptance was held for the separate short-sleep/BANK failure. Accepted v12 resolves wait publication and repeats allocation, pixels and cleanup on identical independently tested candidate bytes. No SpringBoard, iOS app, input or Simulator boot is proved. |
| Apple framebuffer protocol | `.cache/large/display-v17c-fence-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | On accepted v17c `d82a072f`, production-identical to provisional `5137ecea`, installed display set `81e3594c`, unchanged original CALayer/IOSurface/SFB transfers all256 diagnostic pixels to Qt. Actual UseFences is true, a nonzero reuse fence completes and normal CF cleanup runs; original client exits0 in27.58 seconds. Corrected v4 observer `59b6b6a1` verifies original SFB sequence1 and audit PID47/generation73, payload `5e446768` and PNG `81f61f2b`. The43-file capture SHA is `0bd5e069`. This supersedes the earlier diagnostic fence timeout; no original iOS screen or application input is proved. |
| Accepted queue display component recovery | `.cache/large/display-v19d-fence-reaping-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Accepted v19d `0f38b35b`, production-identical to provisional `430c7b9a`, installed display set `43b0a777`, preserves original allocation,256 diagnostic pixels, actual reuse fence and normal client CF cleanup. Original client exits0 in29.918 seconds and Qt exits0. Corrected diagnostic supervisor records actual wait child46/raw15, and both host and supervisor are absent afterward; server27/start4465667 survives. Frozen39-file capture SHA `aa71677d` passes shared verification. This joint component result does not establish original UI startup or application input. |
| Qt frame provenance recording | `.cache/large/display-provenance-host-v3a/snapshot.json`, `.cache/large/display-provenance-v14-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Frozen kit SHA `b5ab6fb1` contains24 read-only payloads, identical to v3 with explicit Apple preservation metadata. Opt-in SFB audit logs real sender identity, surface/lock seed, original and transport sequence, and exact locked payload SHA. Qt independently hashes received payload and converted RGBA output; padded-row protocol tests pass. Production runtime flags and fences remain unchanged. Build/control checks pass; actual frame provenance, original screen and GUI remain unverified. The diagnostic supervisor is excluded from UI jobs. |
| Original HID component | `.cache/large/display-workloop-runtime-capture-v6/snapshot.json`, `.cache/large/display-hid-close-signal-capture-v2/snapshot.json`, `.cache/large/display-hid-close-field-capture-v1/snapshot.json`, `.cache/large/display-hid-natural-teardown-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Historical v18 BASE_ANON/TSD27 = -4 failure and v19d ctl530 ENOSYS are crossed by reviewed v5 scheduling/lifecycle controls, preserved in complete 1,507-file v6 capture `587bb046`. Provider `9fa6d36f` keeps the nine passing v5 artifacts and adds corrected host launchd `cedfb834`; actual context acquisition now passes in 0.407 seconds. Unchanged SimulatorClient/SimHIDSystem/IOKit receives real keyboard page 7/usage 4 down/up and digitizer x 0.25/y 0.75/range 1/touch 1 callbacks. The first CFRunLoopRunInMode(default, 0.05, true) does not return before timeout 137, so normal HID completion and application input remain false. Actual UID/GID 0, capabilities `a82c25fb` without CAP_SYS_NICE and rtprio 63:63 support verified RR63/restoration, scheduler-error retirement, live-note release and ordinary/callback fork. Same v6 passes original 256-pixel CALayer/IOSurface/SFB, real reuse fence, CF cleanup, Qt readback and host reaping; server 45/start 1225279 survives. Accepted v19d frame evidence remains preserved. This v22c-based component requires kernel composition with current UUID/memory-entry providers before UI staging; no SpringBoard frame is claimed. Independent original CoreFoundation control capture `7bb85087` contains 18 verified read-only files and passes an actual source callback (return 4), retained valid source 0.05-second timeout (return 3), real 20-millisecond timer callback and Stop (return 2), and normal release; its one execution exits 0 in 22.609 seconds. The HID-conditioned RunInMode wait remains; a generic CF timer failure is not proved. Frozen public observer capture `2970fd00` records main-thread entry/before-timers/before-sources/before-waiting, with no after-wait or return before the 75-second bound; actual keyboard/digitizer callbacks complete on non-main Darwin threads with masks 1/3/7. No teardown operation is reached, and the exact internal wait remains unmeasured. Separate public-stop capture `11a50ba1` records the actual mask 7 callback invoking CFRunLoopStop after before-wait, followed by main after-wait/exit and RunInMode STOPPED 2. Callback removal returns, but no IOHIDEventSystemClose return marker appears before outer command status 1; actual child status/cause and normal cleanup remain unverified. The same server survives and a subsequent actual Mach callback passes. Baseline timed-wait correctness remains unresolved. Identity capture `2c35e90c` contains 114 verified read-only files and matches observer/HID container PIDs 1348/1351, start times 1803086/1803106 and inner NSpid values 449/452. Each retained identity has one task, state Z and raw Linux stat field 52 equal to 139, establishing terminal SIGSEGV 11 with the core flag. This does not establish an available core, internal fault location, common cause or normal teardown. The initial JSON::PP collector failure is preserved; the dependency-free reader supplies the retained status and passes its identity controls. Baseline timed wait and application input remain unresolved. Frozen wait controls `c387c72c` verify the same observer/context route reaps a normal child with raw status 0 and a source-owned, explicitly unblocked self-SIGTERM child with raw status 15. The latter observer returns its existing normal exit 5, independently matched by retained Linux status 1280; outer CLI status 1 is separate. These controls do not establish handling of status 139, the prior HID/observer fault locations or cause, baseline timeout correctness or normal HID cleanup. Separate close-interval recorder capture `f4898bca` preserves callbacks/public stop and records supplied SIGSEGV 11 and siginfo signal 11. Exact original IOKit UUID/slide maps the delivered RIP to `IONotificationPortSetDispatchQueue+0x11`, VM `0x7988`. Actual wait proves deliberate diagnostic exit 211, not natural cleanup. Pointer value, faulting thread, dynamic caller and original pre-conversion cause remain unknown; the server survives and the next Mach callback passes. Baseline timed wait and GUI/application-input limits remain. Frozen richer close-interval capture `ad8c3508` contains 111 verified read-only files and records supplied RDI0 and siginfo address0x18 at original IOKit VM0x7988, whose recorded movq0x18(%rdi) bytes agree with that effective address. Actual wait proves diagnostic exit211/raw54016; dynamic caller, faulting thread, earlier cause and natural cleanup remain unverified. Server22/start380341 survives and a subsequent real Mach callback passes. Close-field capture `ea3941df` (133 verified read-only files, fixture `b751c3d4`, container DMG `e27aaecf`) reads the event-system object's notification-port field at six lifecycle points: it is always0. The full original IOKit disassembly shows IOHIDEventSystemCreate zero-fills that field and nothing in the image assigns it, while IOHIDEventSystemClose passes it unguarded to IONotificationPortSetDispatchQueue; the Close fault is deterministic user-space behavior of the original IOKit, not a kernel or darlingserver result. No IOKit function and no original backboardd/SpringBoard/BackBoardServices/SimulatorClient/SimulatorHID binary references IOHIDEventSystemClose, so the probe's cleanup must skip Close. Server143/start211390 survives and a subsequent real Mach callback passes in 0.189 seconds. No backboardd startup, frame or GUI is claimed. Natural-teardown capture `5bbc5166` (fixture `2bbb4b87`): with Close removed from the probe's default cleanup, the original client exits0 in 21.107 seconds with callbacks mask 7, original CFRelease returning, raw wait status0, no signal record and no diagnostic exit; server143/start211390 survives and the next real Mach callback passes in 0.187 seconds. Display has no local HID blocker; backboardd startup, frame and GUI remain unverified. |
| XPC/shared storage | [module contract](xpc-shmem-progress.md), `.cache/evidence/iosurface-remote-final/verification.json`, `.cache/evidence/xpc-shmem-installed.txt` | Independent Darwin client/server processes exchange a typed compatibility dictionary and map the same real POSIX allocation; writeback, lifetime, failures and all 256 Qt pixels pass. This is not native SHMEM wire support or an iOS frame. |
| Accepted named-entry and read/write mapping provider | `.cache/large/native-named-entry-max-rw-provider-v41/snapshot.json`, `.cache/evidence/native-memory-entry-share-v41-r2-regression/summary.json`, [memory-entry notes](memory-entry-progress.md) | Accepted 178-payload provider `7540acf7` extracts the actual Linux shared backing without copying pages or replacing the source mapping, holds it in a real IKOT_NAMED_ENTRY port until no-senders destruction, and backs the original logd maximum-read/write tuple with a fresh unlinked O_TMPFILE on `/dev/shm` whose actual fstatfs NOEXEC flag is checked, while maximum-ALL allocations keep executable-capable memfd backing. Named-map rollback uses a private local output slot and real MIG removal after failed advice/copyout, verified by 140 failed fixed-address copyouts followed by successful direct MIG EXEC protection on the reused range. Self-task MAP_MEM_VM_SHARE, named-entry capability and descriptor lifetime, per-process and per-map barriers, and XNU `vm_memory_entry.c:742-751`, `:780-786`, `:848-860` and `vm_map.c:4182-4199` protection semantics pass. All 18 component gates, BANK 111/111/0, exact 24,576-byte OOL copyout and 159 tests pass on one server 2767/start 659129. Component acceptance only; private dirty mappings, partial alias mutation and raw-Linux maximum bypasses remain explicit limitations. Private SHARE remains unsupported; the separate v85 COPY component below now supports anonymous and private-file snapshots. |
| CSStore COPY named-entry component (v85) | `.cache/large/native-memory-entry-file-v85/snapshot-r2/snapshot.json`, `.cache/evidence/native-memory-entry-store-reply-20261103-r4/report.md`, [kernel notes](native-kernel-progress.md) | Frozen `784fbf91` changes only darlingserver and the paired base adapters from v84. Decompilation corrects the store reply to XPC DATA from an anonymous copy; libdispatch requests 0x200043 and libxpc changes a NULL result to DEAD/MOVE_SEND17. Baseline make-entry46/NULL and receivedDEAD/map46 become make-entry0, sender0xc03, received0x1203/17 and two map0 results with correct isolated bytes. A complete1MiB original-libxpc roundtrip passes. Unallocated MOVE_SEND returns MACH_SEND_INVALID_RIGHT; private-file SHARE/shmem remains46. Shared-entry rollback/protection/lifetime,500 concurrent replacements, maximum-RW, five focused tests and full2241-test discovery (40 expected skips) pass. Kernel alone installs in nme85r2p; display must independently receive and replay original lsd/SpringBoard. Component scope; original4097 clearance and all acceptance checks remain unproved. |
| Accepted-provider graphics and input composition | `.cache/large/display-v41-qt-original-hid-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Frozen 305-payload composition `9df7da3b` includes the full accepted provider `7540acf7` and the unchanged production bridge `6e325cbf`. Original CALayer, IOSurface and SFB transfer all 256 component pixels with zero mismatches, a completed reuse fence and normal graphics cleanup; Qt keyboard and pointer events cross the production continuous Indigo bridge as four actual Mach messages and reach the original HID callbacks with mask 7. The frame sender and HID registrant share audit PID 48 and generation 76. Component-only: original child-domain endpoint routing, backboardd startup, a SpringBoard frame and all four Simulator acceptance checks remain unverified. |
| Original make-entry and read/write maximum passages on the accepted provider | `.cache/large/bootstrap-v41-original-passage-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | The accepted ten bytes install into the new owned prefix with the unchanged 256-byte loader and seven original jobs; all ten installed hashes equal accepted `7540acf7` and candidate `3874d968` with identical production bytes, and unchanged truncate exits 0 in 20.594 seconds. The warm same-prefix replay under the system-logger EADDRINUSE 48 condition measures both previously demanded passages: original backboardd's `mach_make_memory_entry_64` at libdispatch +0x29dae returns 0 with real port 4099 from the shared memfd region on one thread, and original logd's six `mach_vm_map` maximum-read/write tuples (flags 0x4e000001, current 3, maximum 3, inheritance NONE 2) all return 0, alongside 31+ ordinary maximum-ALL-7 mappings returning 0. The first startup exit moves to original logd's `launch_activate_socket("BSDSystemLogger")` path, whose inner `fileport_makefd(MACH_PORT_NULL)` call, BSD number 4159, reaches the compatibility facade's `_lkm_call` deliberate ud2 at libsystem_kernel VM 0x4f150 and kills logd with SIGILL, where XNU `bsd/kern/kern_descrip.c:6035-6049` returns EINVAL for a null port name. Logd's earlier 56,216-byte private file-backed make-entry 46 is tolerated and kept distinct; backboardd's later reconnect-path SIGILL carries Apple's "Unable to make memory port" ud2 at +0x3a05a with RAX/RDI 46, its second call site identified by disassembly inference rather than a measured tuple. Cold run 0/213.337 s, warm run 0/260.346 s, unload 0/20.384 s, notifyd requires SIGKILL, and server 33/start 720123 survives both runs. Service readiness, clean lifecycle and all four Simulator acceptance checks remain false. |
| Null fileport correction clears logd's startup crash; backboardd SIGSEGV is next | `.cache/large/bootstrap-v42-fileport-correction-original-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md), [memory-entry notes](memory-entry-progress.md) | The accepted v42 provider (component `79630a24`, complete replay metadata `01272243`, installed candidate `618a067e`, identical ten production bytes, no reinstall) validates MACH_PORT_NULL and MACH_PORT_DEAD fileport requests with XNU EINVAL 22 instead of the obsolete LKM trap, with truthful ENOTSUP 45 for other names; all 18 gates, BANK 111/111/0, exact OOL and 159 tests pass on one kernel server. The retained bootstrap prefix replays the unchanged seven originals: the cold run reproduces only the known logger-blocked wait, and the warm run measures original logd 4651 advancing past the `launch_activate_socket` return site at VM 0x10000c31b with return 0 and running the whole window without SIGILL/SIGABRT/SIGSEGV, clearing the previous first startup failure. The old `_sys_fileport_makefd` site records zero executions because the correction routes syscall 431 through a new handler adapter, so the raw boundary return was not captured in-process; the -1/errno22 evidence there is the kernel's accepted component probes. The next startup exit is original backboardd's SIGSEGV at 15:05:51.897 before unload, uncaptured by any observer and not inferred; runningboardd, logd and notifyd require SIGKILL at the cleanup bound. Cold 0/213.642 s, warm 0/263.073 s, unload 0/20.449 s, server 33/start 903443 survives both. Service readiness, clean lifecycle and all four Simulator acceptance checks remain false. |
| Original backboardd exception origin and unwind page | `.cache/large/bootstrap-v42-backboardd-exception-capture-v5/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Two same-prefix captures measure original backboardd throwing NSInvalidArgumentException, reason `*** +[NSString stringWithCString:]: NULL cString`, during CMCapture camera-model initialization reached from AttentionAwareness. Original instructions call getenv for SIMULATOR_PRODUCT_CLASS immediately before conversion; a live environment read confirms that variable is absent. Libunwind then faults at __Unwind_RaiseException+0x18f, call *%rax, RAX 0x20019008070c10. A read watchpoint proves getEncodedP loads that value from libdispatch VM 0x43c5e, an unaligned indirect CIE target in private executable __TEXT,__eh_frame, file offset 0x47c5e. Its whole 4 KiB page matches disk and the slot matches live logd/SpringBoard mappings; the original CIE has encoding 0x9b and displacement 4 into its own frame instructions, with no __TEXT chained-fixup chain. This does not establish lost private __DATA writes. Attempt 3 broad syscall tracing records 721,828 stops and no throw before cleanup, so the last syscall return remains uncaptured. Drivers exit 0/260.126, 0/260.436 and 0/260.935 seconds; server 33/start 903443 survives, cleanup still requires SIGKILL. Frozen 239-file snapshot SHA 3ef1a785 passes verification; 164 tests pass and one independent observer test skips. No Simulator acceptance check advances. |
| v43 environment staging clears the camera-model exception and the memory-pressure trap | `.cache/large/bootstrap-v43-environment-memorypressure-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | The child environment is derived from original CoreSimulator (`-[SimDeviceType environment]`, `-[SimRuntime environment]`, `-[SimDevice environment]`) and the iPhone 17e and iOS 26.5 profiles; ten variables are added, including `SIMULATOR_PRODUCT_CLASS=V159`. Two same-prefix captures measure original backboardd reading that value, returning from the CMCapture camera-model block without throwing, then (attempt 2) trapping with SIGILL in libdispatch `__dispatch_ios_simulator_memorypressure_init.cold.1+0x24` because `open$NOCANCEL(SIMULATOR_MEMORY_WARNINGS, O_EVTONLY)` returned ENOENT while `+[CAWindowServer serverWithOptions:]` started the CoreAnimation render server, and (attempt 3, empty file created as CoreSimulator does) faulting with SIGSEGV at si_addr 7 in `__dispatch_kevent_mach_msg_recv+0x38` on a workloop worker thread whose delivered Mach-port kevent udata names a unote with a zero owner reference, delivered through `libxsim_kernel _deliver`. The earlier session's attempt 1 was invalidated by its own observer kill. Drivers exit 0/260.547 and 0/248.019 seconds; server 33/start 903443 survives; cleanup still needs SIGKILL. Frozen 231-file snapshot SHA e02afc17 passes verification; 165 tests pass, one skips. No Simulator acceptance check advances. |
| Original Mach registration deletion race | `.cache/large/bootstrap-v44-mach-unote-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen192-payload capture `cc96c4de` verifies actual v44 timer provider `23e8b2b8`, preserving the previously unrecorded prefix installation. Original backboardd3224 registers port26115/udata0x7f8ee8711ef0, thread9248 requests DELETE0x192, thread9252 receives an already copied event0x191 with a live owner, DELETE returns0, and original Mach reception sees64 zero unote bytes before libdispatch+0x26b9b faults at address7. All350 emitted event records and fault registers survive an explicitly incomplete observer finalizer. Driver0/262.975s, original parent-context registration0/21.837s and server209/start1676917 survival pass; cleanup requires four daemon SIGKILLs. Frozen display hosts are ready and an offscreen Qt receiver gets no frame. Corrected observer passes165 tests with one skip. Runtime-host constructor readiness, service lifecycle and all four acceptance checks remain unverified. |
| Kernel-corrected Mach-lifetime original replay | `.cache/large/bootstrap-v44-mach-lifetime-replay-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | The frozen metadata-only composition (192 payloads, SHA `e0444f92`; ten production bytes equal accepted kernel v44 `fd703e31` plus the timer provider's host-launchd provenance, no binary change) reuses the owned v44-r2 prefix; unchanged truncate exits0 and grows19 to4097. The rejected first preflight (missing provenance) is preserved as a no-UI run. The complete corrected replay stages the same seven jobs and shared data with a real Qt xcb window on DISPLAY=:1 (window27262982, geometry and before-original screenshot recorded) and the frozen display bridge beside the prefix; all three bridge hosts report ready and parent-context rendezvous returns0 in19.947s. launchd_sim, SpringBoard, runningboardd, backboardd and logd all survive the full180-second window — the captured zero-owner unote race no longer faults backboardd. At the last sample the daemons idle in Mach receive while SpringBoard (564 MB resident, 1.79 GB libraries) is blocked sending a 745-byte log datagram on fd4; launchd_sim has no reader thread, two of its own workers block sending on fd10, and its launchd.log keeps only twelve startup lines. No original contacts IOSurface.Remote, SimFramebufferServer or Indigo, no frame arrives and the Qt viewer exits on SIGTERM without a runtime screenshot. Unload0/20.377s, all four daemons exit on their own within the cleanup bound with no SIGKILL, server60/start1809033 survives; 165 tests pass with one skip. Runtime-host constructor state, service readiness, the SpringBoard frame and all four acceptance checks remain unverified. |
| System-logger reader diagnostic | `.cache/large/bootstrap-v44-logger-reader-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 357-payload capture `c4549df4` on the same accepted provider bytes, owned v44-r2 prefix, seven staged jobs, frozen bridge and Qt xcb window. The new rule-10-gated read-only logger observer (`tools/observe_logger_reader.py` + `tools/bootstrap_logger_observer.gdb.in`, offline fixture `tests/test_logger_observer.py`) measures both sides of the simulator system-logger socket on live originals: launchd_sim binds `<parent_service>/syslogsock` (SOCK_DGRAM, sockaddr 106), stores its fd global (0x10005ec00) and claim path, while logd arms a DISPATCH_SOURCE_TYPE_READ reader after `launch_activate_socket("BSDSystemLogger")`, SO_RCVBUF 128K and O_NONBLOCK. Measured: after the first bind in a server lifetime succeeds (a3 run, no bind error, fresh 103-byte truncated node), every replayed run fails both bind attempts with EADDRINUSE 48 even with the stale node removed pre-load and no live binding at the path, so the fd global stays -1 ("not opened during early boot"), logd's activate returns -1 ("Failed to open syslog socket") and no reader is ever armed — the measured origin of the undrained producers' unix_wait_for_peer sends. EADDRINUSE without a node or binding cannot come from Linux bind; it is Darling socket-layer state that survives the holder's death, so the fix belongs to the kernel owner's darlingserver/LKM bind translation. Load0/unload0, server60/start1809033 survives; 166 tests pass, one skips. No acceptance check advances. |
| Fresh parent_service syslogsock control | `.cache/large/bootstrap-syslogsock-fresh-bind-r1-capture-v1/snapshot.json`, `.cache/large/native-syslogsock-bind-lifetime-evidence-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 198-payload capture `6d9d2b9d` uses the same server, prefix and provider `e0444f92`, and a byte-identical configuration in which only the parent_service label changes. With a never-bound name, original launchd_sim's syslogsock `bind` returns 0 and its socket global ends at 7. The earlier EADDRINUSE came from a real node at the 103-byte truncated path that only the server's private mount namespace can see; it was not registry state. launchd_sim's own log socket and SpringBoard's are connected to that receiver, and both block in Linux `unix_wait_for_peer` once its queue is full (XNU drops the datagram instead, `uipc_usrreq.c:565-582`). The libxpc start-up of logd, backboardd and runningboardd then waits on launchd_sim forever: logd never calls `launch_activate_socket`, the runtime-host constructor is not reached (status 0/0/0), and no frame arrives. Unload is clean in 20.35 s. This is a control, not a path-backend fix. Next: the kernel adds Darwin's full-receiver datagram behaviour. |
| Accepted AF_UNIX full-path and full-receiver datagram provider | `.cache/large/native-afunix-provider-v45/snapshot.json`, `.cache/evidence/review-afunix-v45-live-r1/`, `.cache/evidence/native-afunix-v45/summary.md` | Accepted 194-payload v45 `be121dac` changes four production files from v44: darlingserver `d3ab2acf`, libsystem_kernel `d9958c0c`, host libxsim `16d96a30` and simulator libxsim `fff7f4d1`. Inside the server-private mount namespace, a `/v` bind alias of the prefix keeps the BSD sockaddr length, so the guest path is no longer cut at 103 bytes and canonical unlink/rebind finds the bound node. Names that cannot be represented return ENOTSUP 45. Datagram `sendto`/`sendmsg` to a full receiver return ENOBUFS 55 without waiting, with no descriptor-flag change and no faked success (XNU `uipc_usrreq.c:565-582`). All 18 gates, BANK 111/111/0, exact 24,576-byte OOL and original truncate pass on one server. This is component scope only, with these limits: write/writev datagrams still block; the receiver holds 11 datagrams (`max_dgram_qlen` 10) where XNU allows 4,096 bytes; sender-buffer exhaustion is untranslated, and a small SO_SNDBUF or higher qlen may move the wait to `sock_alloc_send_pskb`/`sock_wait_for_wmem`; the alias is not recursive; the separate recvfrom Darwin-flag defect is unchanged. |
| Original logger bind/rebind, finished imports and constructor readiness; launchd_sim fileport trap | `.cache/large/bootstrap-afunix-v45-r1-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 182-payload capture `a82d07b0` installs v45 into a new owned prefix (ten hashes match, server 42/start 2831132 has the `/v` alias, truncate 0/21.336 s). It launches the original label twice on one server with the frozen bridge and a Qt xcb window on `:1`. Original launchd_sim's 106-byte syslogsock `bind` returns 0 both times; the second launch replaces the surviving node with a new inode, with no EADDRINUSE. Both domain imports finish, and runningboardd, backboardd, logd, SpringBoard and notifyd reach "running". `max_dgram_qlen` is 10, launchd_sim's sender holds a constant 9,472 bytes and no original ever waits in `unix_wait_for_peer`, so the logging deadlock is cleared. Original backboardd's runtime-host constructor returns 0 with ready/attempted/last_result 1/1/0 (ready_mask 7). Original logd then calls `launch_activate_socket("BSDSystemLogger")`. Within 10 ms, launchd_sim takes SIGILL at libsystem_kernel `_lkm_call` `ud2` (old LKM nr 4158) from `_sys_fileport_makeport` ← libxpc `_xpc_fd_create` (XNU `kern_descrip.c:5879-5955`). logd's activation fails with 5, and backboardd aborts (wait 134) in GraphicsServices `_GSRegisterPurpleNamedPortInPrivateNamespace` for PurpleWorkspacePort. Drivers exit 0/262.945 s and 0/264.480 s, unload 0, logd and notifyd need SIGKILL and the server survives. No frame arrives; all four acceptance checks remain false. |
| Accepted fileport_makeport/makefd provider (component scope) | `.cache/large/native-fileport-provider-v46/snapshot.json`, `.cache/evidence/native-fileport-v46/summary.md`, `.cache/evidence/native-fileport-v46-review/summary.md` | Accepted 207-payload v46 `860ef609` changes four production files from v45: darlingserver `9db00c1c`, libsystem_kernel `3aafe276`, host libxsim `9e082ea8` and simulator libxsim `e0b05271`. `fileport_makeport` (BSD 430) and `fileport_makefd` (BSD 431) use XNU's fileport port with no-senders handling, carrying actual Linux SCM_RIGHTS descriptors. The file and socket survive the sender's exit across processes. Original platform-7 libxpc `xpc_array_set_fd` → `xpc_pipe` → `xpc_array_dup_fd` passes, and the receiver's fcntl, SO_RCVBUF, poll, kevent and reads all work. The 11 error/lifetime gates, all 18 gates, BANK 111/111/0, exact OOL, original truncate and the AF_UNIX regressions pass. Limits: makefd sets CLOEXEC only after the descriptor arrives, and the makeport type check is not atomic with the SCM send (safe only while the receiver does not spawn). Guarded/confined metadata is untracked. RPC failures return EIO. The server holds one descriptor per live fileport. proc_info listing and spawn actions are unsupported. Global fileport semantics are not claimed. |
| Original fileport activation: launchd_sim survives, logd receives and reads its logger socket; workloop EALREADY kills logd | `.cache/large/bootstrap-fileport-v46-r1-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 268-payload capture `9557ddd7` installs v46 into a new owned prefix (ten hashes match, server 61/start 3292445 with the `/v` alias, truncate 0/21.415 s). It launches the original label three times on one server with the frozen bridge and a Qt xcb window on `:1`: two observed launches and a control with logd unobserved. Each launch rebinds syslogsock to a new inode. When logd activates, original libxpc `_fileport_makeport` returns 0 with a real port name (84483, 44551, 84739), and launchd_sim stays alive until unload, which clears the v45 SIGILL. Original logd's `fileport_makefd` receives the right, and `launch_activate_socket("BSDSystemLogger")` returns 0 with descriptor 40. SO_RCVBUF and O_NONBLOCK return 0, the read source resumes, and the handler runs 188 and 130 times; the logger head datagram changes. About 15 s later, logd takes SIGILL in libdispatch `_dispatch_event_loop_ensure_ownership` ("Unexpected error from kevent", 37). Its EVFILT_WORKLOOP `NOTE_WL_SYNC_WAKE\|DISCOVER_OWNER` change gets EALREADY from `native/workloop.c:233`, where XNU `kern_event.c:2654-2760` accepts the touch. The unobserved control logd also dies on SIGILL. SpringBoard, backboardd and runningboardd follow; backboardd's crash is the firehose reconnect "Unable to make memory port" 46. backboardd's constructor reads ready_mask 7, but no original contacts the display hosts and no frame arrives. Unload 0 in about 20.3 s, notifyd needs SIGKILL, the server survives, and server socket descriptors return to 22 after each launch (no fileport leak). All four acceptance checks remain false. |

| Accepted repeated workloop sync-wake touch provider (component scope) | `.cache/large/native-workloop-sync-wake-provider-v47-r1/snapshot.json`, `.cache/evidence/native-workloop-sync-wake-v47/summary.md`, [workloop notes](workloop-progress.md) | Accepted 219-payload v47 `cb4e59d2` has the same production bytes as provisional `c5cca993` and changes only the host/simulator adapters from v46 (`0ae558bc`/`6fae4f97`); server and syscall table are unchanged. An existing signalled EVFILT_WORKLOOP SYNC_WAKE touch now succeeds while preserving sticky wake state, actual debounce and owner discovery, matching read-only XNU `kern_event.c:2166-2177,2654-2760`. Public host/platform-7 probes reproduce EALREADY 37 on v46 and pass repeated wakes before gated waiter deletion on v47, including owner update, sticky later wait and cleanup. All 18 gates pass on one live server; BANK 111/111/0, exact 24,576-byte OOL, unchanged Apple truncate and 183 tests with one skip pass. Original startup progress is measured separately below; all four acceptance checks remain false. |
| Workloop ownership wait keeps a refused Linux nice change out of the kevent result (component scope; bootstrap replay below) | `/mnt/DATA/xsim-linux-cache/native-workloop-ownership-v62-provider-r1/snapshot.json` (`fa78e37b`), `.cache/evidence/native-workloop-ownership-v62-aux-run-r3/summary.json`, [kernel auxiliary progress](native-kernel-aux-progress.md) | On `xsim-native-aux` our probe contends for a serial queue on an original iOS 26.5 libdispatch workloop from a thread raised to nice 19. On v61 `957ec8dd` the callback thread's Linux `setpriority` to nice 12 fails with EACCES, the parked ownership wait returns EV_ERROR 13, and original libdispatch dies on SIGILL. On the delta (host `libxsim_kernel` `78eff323`, overlay adapter `f6bd98ff`) the same refusal leaves the inherited nice, both contenders complete and the child exits 0. Other setpriority errors and real-time requests still fail; XNU has no failure path for servicer priority (`osfmk/kern/thread_policy.c:864-898`). Five existing workloop/workqueue gates match v61. No original runningboardd replay, Simulator boot or acceptance check. |
| Original runningboardd passes the ownership-wait point; synchronous-IPC kevent ENOTSUP traps it | `.cache/large/bootstrap-workloop-ownership-v62-provider-r1/snapshot.json` (`25942cb8`), `.cache/evidence/bootstrap-ownership-v62-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Full composition `25942cb8` is `34089d60` plus kernel release `fa78e37b`; only the host and overlay `libxsim_kernel` change. It runs in the new v62 prefix on server 682500 after the v61 server was shut down. Observers re-qualified with 332 tests, no skips. Original runningboardd 853379 repeats the v61 SpringBoard lifecycle (task-name 0, audit PID 102/version 157, non-nil result) and no longer traps about 2 seconds later. After 124.9 seconds a workloop worker hits SIGILL in libdispatch `__dispatch_sync_ipc_handoff_begin.cold.1`: its `EVFILT_WORKLOOP` `NOTE_WL_SYNC_IPC` registration returns ENOTSUP 45 from our backend. launchd_sim records 10 SIGILL exits. Driver exits 0 in 1038.6 seconds, unload exits 0, the baseline is restored and all hashes match. No frame arrives; all four acceptance checks remain false. |
| Synchronous-IPC refusal branch diagnostic for original runningboardd (component scope; bootstrap replay below) | `/mnt/DATA/xsim-linux-cache/native-runningboard-sync-ipc-v63-provider-r1/snapshot.json` (`042ad5a4`), `.cache/evidence/native-runningboard-sync-ipc-v63-aux-r1/summary.json`, [kernel aux progress](native-kernel-aux-progress.md) | The trap literal means the 45 is an error receipt for the registration. Three of our checks can give it: the adapter's contract check, its loop gate (owner, inactive, no servicer, scheduling priority), and the server attach. On v62 `fa78e37b` our probe reproduces two with runningboardd's exact tuple (flags 9, fflags `0x80000100`): a loop with a discovered owner, and a current servicer at Linux nice 19 above its donor. Both return receipt 45, and nothing outside tells them apart. The release changes only host/overlay `libxsim_kernel` (`9af1a306`/`ad9abf46`; only `workloop.o` differs) and records each fatal answer and its branch in an exported 184-byte record and one stderr line. No answer changes: receipts stay 0/45/45. The records read branch 6 (server attach, nice 19) and branch 4 (owner gate) correctly, and a breakpoint-free observer read the record from a live process. Regression is the same as on v62 (four pass, inherited exit 18). 335 tests pass with 3 skips. No original process ran; all four acceptance checks remain false. |
| Original runningboardd sync-IPC refusal attributed to the adapter loop gate (inactive, no servicer) | `.cache/large/bootstrap-runningboard-sync-ipc-v63-provider-r1/snapshot.json` (`3a6e492f`), `.cache/evidence/bootstrap-runningboard-sync-ipc-v63-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Full composition `3a6e492f` is `25942cb8` plus kernel diagnostic `042ad5a4`; only the host and overlay `libxsim_kernel` change, and no answer changes. It runs in the new v63 prefix on server 1234601 after the v62 server was shut down. 335 tests pass with no skips, and the frozen record observer passes rule 10 in `xsim-bootstrap`. The observer is the only debugger on original runningboardd 1234889 (namespace PID 86). At its SIGILL in `__dispatch_sync_ipc_handoff_begin.cold.1` (rax 45), the 184-byte record (count 1) matches the trap thread (Darling TID 19440), the trapping port (75279 = r12) and the error. It reads branch 4 with gate 6 (no active callback, no servicer), owner 0, sched priority 0, validation eligible (45), backend not asked, and port state `0x10400040000` (special reply send-once, link state 4). XNU attaches this shape (`osfmk/ipc/ipc_pset.c:611-667`). The record describes the handoff's target loop, not necessarily the loop the trapping worker drained; why that target had no active callback or servicer was the kernel's question. Unload 0/20.69 s, four exact-identity SIGKILLs, baseline and hashes restored. The ENOTSUP trap is not cleared, and all four acceptance checks remain false. |
| Synchronous-IPC registration on a workloop with no callback or servicer attaches unbound (component scope; bootstrap replay owed) | `/mnt/DATA/xsim-linux-cache/native-runningboard-sync-ipc-v64-provider-r1/snapshot.json` (`67bc8a9c`), `.cache/evidence/native-runningboard-sync-ipc-v64-aux-r1/summary.json`, [kernel aux progress](native-kernel-aux-progress.md) | The gated loop is the handoff's target. libdispatch `_dispatch_mach_ipc_handoff_async` first pushes the handoff onto the target queue, which sends an immediate thread request to that queue's workloop. It then registers the reply port on the same workloop. Our adapter starts that loop's callback asynchronously, so the registration sees no active callback and no servicer. A thread that is a loop's servicer always has that loop active, so the trapping thread was not serving the target; which loop, if any, it served is not recorded. XNU attaches without consulting any thread (`osfmk/ipc/ipc_pset.c:611-668`). With no owner and no bound servicer, the workloop turnstile has no inheritor (`bsd/kern/kern_event.c:2036-2054`) until a servicer binds (`:5611,5662-5668`). On v63 `042ad5a4` our probe reproduces runningboardd's record exactly (branch 4, gate 6, port state `0x10400040000`). In libdispatch's push-then-register order, v63 refuses 16 of 16 registrations. v64 changes the adapter gate and one server file. Host/overlay `libxsim_kernel` become `4a4f8b43`/`f430671e` (only `workloop.o` differs). darlingserver becomes `2fb865a6` (only `sync-ipc-backend.c.o` differs; a v61 control rebuild shows MIG objects vary per build). Such a registration now attaches with no inheritor (receipt 0, link state 2). The target's own worker binds as inheritor, sends the real reply and deletes the note, and state returns to zero. The race attaches 16 of 16. The owner gate and the server priority refusal still answer 45. A refused BIND is now recorded as branch 8. Four regression gates pass, with the inherited exit 18. 337 tests pass with 3 skips. Limit: until a servicer binds, nothing receives the reply port's push. No original process ran; all four acceptance checks remain false. |
| Original runningboardd synchronous-IPC registration attaches; the next servicer's BIND is refused | `.cache/large/bootstrap-runningboard-sync-ipc-v64-provider-r1/snapshot.json` (`6c57465e`), `.cache/evidence/bootstrap-runningboard-sync-ipc-v64-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Full composition `6c57465e` is `3a6e492f` plus kernel release `67bc8a9c`; exactly darlingserver `2fb865a6` and host/overlay `libxsim_kernel` `4a4f8b43`/`f430671e` change. It runs in the new v64 prefix on server 1598223 after the v63 server was shut down. 337 tests pass with no skips, and the request/return observer passes rule 10 in `xsim-bootstrap`. Attempt 1 stops at the driver preflight (stale configuration path) with no original run. In attempt 2 (exit 0, 565.3 s) the observer is the only debugger on original runningboardd 1768355 (namespace PID 96). 283 s after attach, the registration from `__dispatch_mach_ipc_handoff_async`/`__dispatch_sync_ipc_handoff_begin` (port 54279, flags 9, fflags `0x80000100`) on a loop with no active callback, no servicer and a pending request answers 0, and the note is retained. 8.2 ms later the record (count 1) reads branch 8: BIND refused (45) for the loop's next worker (TID 12966, nice 16; base nice 12; owner 0; server inheritor 0). Which BIND check refused and the donor are unmeasured (kernel). No runningboardd exit or fault in the window (v63: three SIGILL); runtime hosts reach mask 7; no frame. Unload 0/20.68 s, eight exact-identity SIGKILLs, baseline and hashes restored. All four acceptance checks remain false. |
| Refused servicer BIND named: donor nice below the new servicer's; the servicer now takes the donor's nice before binding (component scope; bootstrap replay below) | `/mnt/DATA/xsim-linux-cache/native-runningboard-bind-v65-provider-r1/snapshot.json` (`7dc88648`), `.cache/evidence/native-runningboard-bind-v65-aux-r1/summary.json`, [kernel aux progress](native-kernel-aux-progress.md) | Our probe reproduces runningboardd's v64 record field for field: an idle-loop handoff whose thread request has background QoS gets a servicer at nice 16 (base 12 + 4) while the waiting sender stays at 12. On v64 `67bc8a9c`, BIND is refused (branch 8, 45). The callback never runs, the sender's 5 s receive times out (`0x10004003`) with no reply, and the loop latches 45. XNU runs a pushed workloop request at the push (`bsd/pthread/pthread_workqueue.c:3312-3318,4331-4336`) and binds with no failure path (`bsd/kern/kern_event.c:5611-5668`). v65 server `d84d97b2` keeps every BIND answer and now names the refusing check. A new read-only query reports the linked donors. Host/overlay adapters are `630ea141`/`84dff9ca`. A callback worker no longer raises its nice above the most urgent linked donor's before BIND. Result: the same handoff binds at nice 12, the callback sends the real reply, and state returns to zero (two runs). Control: a worker that inherits nice 16 from its loop's creating thread asks Linux for 12, gets EACCES, and is still refused. The record names check 6 (donor nice 12 below the servicer's 16), with turnstile priority and base priority both 0. The 184-byte record (version 2, VM `0x26410`) keeps its layout. All 16 v64 controls give the same exit codes, and the regression gates are unchanged (inherited exit 18). 339 tests pass, 3 skipped. Unknown for the original: request nice versus inherited nice 16, the donor's identity, and any client stall. No original process ran. All four acceptance checks remain false. |
| Original runningboardd's refused servicer BIND named: inherited nice 16, Linux EACCES, migrationpluginwrapper donor | `.cache/large/bootstrap-runningboard-bind-v65-provider-r1/snapshot.json` (`0e6667ab`), `.cache/evidence/bootstrap-runningboard-bind-v65-r1/measured-summary.json`, `.cache/evidence/bootstrap-runningboard-bind-v65-r1/decoded-registration-and-bind-record.json`, [bootstrap progress](bootstrap-progress.md) | Full composition `0e6667ab` is `6c57465e` plus kernel release `7dc88648`. Exactly darlingserver `d84d97b2` and the host/overlay `libxsim_kernel` `630ea141`/`84dff9ca` change; host launchd `cedfb834` is kept. It runs in the new v65 prefix on server 2447264, after the v64 server was shut down. 339 tests pass with no skips, and the request/return observer passes rule 10 in `xsim-bootstrap` (12 tests). Attempt 1 (exit 0, 715.6 s, 600 s observation) has the observer as the only debugger on original runningboardd 2614914 (namespace PID 93). 282.7 s after attach, registration of port 75539 on the v64-shape loop answers 0. 5.3 ms later the version-2 record (count 1) reads branch 8, BIND refused (45): check 6 (donor nice), request nice 12, asked nice 12, `setpriority` EACCES, servicer TID 12690 still at nice 16, donor raw priority 8 (nice 12), turnstile 0/base 0, inheritor 0. Donor TID 2627294 is a thread of original migrationpluginwrapper 2624946 (namespace PID 9407). It stays in `recvmsg` with no context switch from 3.8 s to 275.2 s after the refusal. Not measured: why the worker already runs at nice 16 (kernel), RLIMIT_NICE, and what the donor's receive waits on. No runningboardd fault; runtime hosts reach mask 7; no frame. Unload 0/20.62 s, eight exact-identity SIGKILLs, baseline and hashes restored. All four acceptance checks remain false. |
| Callback workers created at the process nice: one creator thread at the base nice creates every workloop manager, so a loop first named by a nice-16 thread still gets nice-12 workers (component scope; bootstrap replay owed) | `/mnt/DATA/xsim-linux-cache/native-workloop-worker-creation-v66-provider-r1/snapshot.json` (`2ec5b3d7`), `.cache/evidence/native-workloop-worker-creation-v66-aux-r1/summary.json`, [kernel aux progress](native-kernel-aux-progress.md) | Our probe reproduces runningboardd's v65 record field for field (BIND check 6, request and asked nice 12, `setpriority` EACCES, servicer 16, donor 12): the servicer of a background request (nice 16) is the first thread to name an idle loop, so the adapter created that loop's manager, and through it the worker, at 16. XNU creates workqueue threads at the task priority (`osfmk/kern/thread.c:1871-1897,1712,1512`) and resets each from its request (`bsd/pthread/pthread_workqueue.c:4629,697`). v66 host/overlay adapters `754ac4f0`/`0b8e5007` create every manager from one thread held at the process nice; server `d84d97b2` and every BIND answer are unchanged. Result: the worker starts at 12, binds as inheritor and sends the real reply, with no record and state back to zero (two runs). 17 of 18 v65 modes keep their exit codes; `--background-inherited-refusal` now exits 0 because its nice-16 helper no longer creates the manager. Regression gates unchanged (inherited exit 18). 341 tests pass, 4 skipped. A remaining branch-8 record now carries the refused loop's thread lineage. No original process ran. All four acceptance checks remain false. |
| Synchronous-IPC attach of a reply port already linked to another workloop relinks it as XNU does (component scope; bootstrap replay owed) | `/mnt/DATA/xsim-linux-cache/native-sync-ipc-relink-v67-provider-r1/snapshot.json` (`770faadd`), `.cache/evidence/native-sync-ipc-relink-v67-aux-r1/summary.json`, [kernel aux progress](native-kernel-aux-progress.md) | Our probe reproduces runningboardd's v66 record field for field (branch 6, server attach op 1, 45/45/45, gate 0, active 1, port state `0x10200040000`, special reply in link state 2 `WORKLOOP_KNOTE`): a loop's servicer registers a waiting client's reply on its own loop, then on a second loop whose servicer is active. Darling's Mach-port receive cannot link a reply, so the earlier link is our own attach on another loop. XNU refuses only link state ANY (`osfmk/ipc/ipc_pset.c:643-651`) and relinks any other state to the new knote (`:653-658`; `osfmk/ipc/ipc_port.c:2085-2089,2106-2107,2129-2133,2150-2155`); the old knote's detach clears only its own link (`ipc_pset.c:507-513,543-548`). v67 changes only darlingserver (`d84d97b2` to `85af6719`): attach accepts `NO_LINKAGE` or `WORKLOOP_KNOTE`, with every liveness, owner and donor-nice check unchanged and before the link changes; other linked states still answer 45. Result: the second registration answers 0, the donor moves to the new loop, removing the old note keeps the new link, the target servicer binds and sends the real reply, and state returns to zero (two iterations, two runs). A target servicer at nice 19 above the donor is still refused and keeps the first link. All 19 v66 probe modes and the regression gates are unchanged (inherited exit 18). 343 tests pass, 4 skipped (host gdb and container-only observer tests, as on v66). No original process ran. All four acceptance checks remain false. |
| Original runningboardd replayed on v65 with no debugger: no refusal recorded; nice-16 workers measured; base nice 12 comes from the host (reproduction; v66 replay still owed) | `.cache/large/bootstrap-runningboard-bind-v65-provider-r1/snapshot.json` (`0e6667ab`), `.cache/evidence/bootstrap-runningboard-worker-nice-v65-r2/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same composition, prefix and server 2447264 as v65; nothing installed. 341 tests pass with no skips. The new `/proc` reader `tools/sample_thread_nice.py` attaches nothing; its fixture passes on the host and in `xsim-bootstrap`. Attempt 1 exits 0 in 748.3 s, and the sampler covers original runningboardd 2897677 (namespace PID 20161) for 531 s at 5 ms. runningboardd and launchd_sim run at nice 12 with RLIMIT_NICE 0/0 and no CAP_SYS_NICE. The whole container runs at 12 because the host's system76-scheduler sets `/system.slice/*` (containerd, dockerd) to nice 12 (`/usr/share/system76-scheduler/config.kdl:62-64`). Of 187 runningboardd threads, 117 were first seen at 12 and 70 at 16. Two raised themselves from 12 to 16, and none ever lowered its nice. All 70 nice-16 threads appeared 256 to 270 s into the window, as backboardd and SpringBoard reached job state running, and lived at most 1.37 s. 65 of them appeared while another thread was already at 16. The thread table did not change after 270.4 s. The 184-byte refusal record stayed all zeros. The first migrationpluginwrapper exited with exit(0) after launchd_sim assertions at `+235998`/`+235841`. Its respawn reached service running 29 s before the window ended, and no migrationpluginwrapper reached job state running (the v65 refusal came 0.57 s after that). So the BIND refusal is neither reproduced nor cleared. Runtime hosts reach mask 7; no frame. Unload 0/21.74 s, eight exact-identity SIGKILLs, and the second baseline recheck restores the nine processes and the 10/72/14 hashes. All four acceptance checks remain false. |
| Original runningboardd on v66: BIND refusal gone at migrationpluginwrapper check-in; server sync-IPC attach of a knote-linked special reply port answers ENOTSUP and runningboardd exits SIGILL | `.cache/large/bootstrap-workloop-worker-creation-v66-provider-r1/snapshot.json` (`d3894022`), `.cache/evidence/bootstrap-workloop-worker-creation-v66-r1/measured-summary.json`, `.cache/evidence/bootstrap-workloop-worker-creation-v66-r1/attempt1-kernel-handoff.md`, [bootstrap progress](bootstrap-progress.md) | Composition `d3894022` is `0e6667ab` plus kernel release `2ec5b3d7` (host/overlay `libxsim_kernel` `754ac4f0`/`0b8e5007`; server `d84d97b2` unchanged) plus display listener `d8ffd59c`, viewer `eef95c3f` and the listener's `XsimIOSurface.dylib` `076fb4fb` from handoff `f006273a`. New prefix `bootstrap-ui-replay-v66-prefix`; v65 server shut down before install, none running at install; server 3157100/start 3217015; original truncate 4097. 342 tests pass, no skips. No debugger. The window was 1200 s (858 s after the trigger). A UTC parsing bug in the master's log rules was corrected live by `control_supervisor.py`; no raise was needed. migrationpluginwrapper 9452 reaches job state running at 341.6 s. 0.77 s later, runningboardd (namespace PID 95) records branch 6 (server attach, backend op 1), error 45: port 54023, flags 9, fflags `0x80000100`, port_state `0x10200040000` (special reply, link state 2 `WORKLOOP_KNOTE`), loop active 1, servicer TID 12938 at nice 12, inspection 1 loop/0 notes/2 bound. It then exits SIGILL. Six sampled generations repeat branch 6/45, with 13 SIGILL exits and no branch-8 record. XNU relinks such a port (`osfmk/ipc/ipc_pset.c:611-666`, `osfmk/ipc/ipc_port.c:2101-2107,2126-2128`); our server refuses any state but `NO_LINKAGE` (`backend-v51.patch:335-336`). Runtime hosts mask 7; no frame in 37 samples. Unload 0/22.9 s, four exact-identity SIGKILLs, baseline and hashes restored. All four acceptance checks remain false. |
| Original runningboardd on v67: the relinked sync-IPC attach answers 0 at migrationpluginwrapper check-in, migration completes, original SpringBoard traps on a nil CADisplay | `.cache/large/bootstrap-sync-ipc-relink-v67-provider-r1/snapshot.json` (`b8875e46`), `.cache/evidence/bootstrap-sync-ipc-relink-v67-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Server `85af6719` over `d3894022` in new prefix `bootstrap-ui-replay-v67-prefix`; 345 tests, no skips. No-debugger replay: 0.67-0.83 s after migrationpluginwrapper `job state = running` (330.6 s), runningboardd attaches reply 54291 on three loops in turn, each answering 0 (adapter loop-table reader, `tools/sample_workloop_notes.py`). There is no refusal record, no SIGILL and one runningboardd generation. 35 plugins run, and datamigrator exits 0 at about 1198 s. SpringBoard then traps with SIGTRAP in `BKSDisplayServicesGetRenderOverlayForDisplay` (nil display, from `-[SpringBoard startupInterfaceOrientation]`) in three generations; qualified signals-only capture 1 of 3. The server panicked (semaphore.c:50) after the traced exit and was restarted. No frame; all four acceptance checks remain false. |
| Original client main display name (component scope; bootstrap replay below) | `.cache/evidence/display-cadisplay-main-name-v1/summary.json`, `.cache/large/display-main-display-name-host-handoff-v1/snapshot.json`, [display notes](native-display-progress.md) | Original SpringBoard's `-[SpringBoard startupInterfaceOrientation]` passes `+[CADisplay mainDisplay]` to `+[BKSDisplayRenderOverlay existingOverlayForDisplay:]`, which traps on nil. Original QuartzCore sets `mainDisplay` only for a display whose `kCADisplayName` is `LCD`, and its SimDisplay render server takes that name from `SFBDisplayGetName`. On xsim-display, the original client query against bootstrap's listener `d8ffd59c` returns one display named `Linux CPU display` and a nil `mainDisplay`. Listener `5f34f6ab` with `--display-name LCD` returns one display named `LCD` as `mainDisplay`. Without the option it still returns nil. The same listener still delivers the original remote-context red and blue frames to Qt. Frozen handoff SHA `d6b7d963`. SpringBoard was not run in this component gate. Bootstrap v70 later reaches a different display-state-control assertion, without a measured return from the precise startupInterfaceOrientation call; all four acceptance checks remain false. |
| Auxiliary original backboardd HID | [Report](../.cache/evidence/display-backboardd-hid-20261029-r1/report.md), [artifacts](../.cache/evidence/display-backboardd-hid-20261029-r1/artifacts.json), [coordination](coordination-2026-10-29.md#four-owner-committed-checkpoint-and-dispatched-continuations) | Committed `c5c5340` records three original launchd_sim execs on private xsim-display-aux with frozen 8249ce4f, but live parent mapping, exit cause, backboardd startup and Qt input proof remain missing, with host lookup -308 and registration 1102. Its private prefix/overlay/server/power bridge and live server 2545/host launchd 2560 remain isolated from protected display; seven pre-attach checks differ from four staged checks, and all four GUI acceptance checks remain false. |
| Original SpringBoard display-state getter and FrontBoard SQLite receiving (display r5/r7) | `.cache/evidence/display-ofd-receiving-20261026-r7/report.md`, `.cache/evidence/display-state-control-20261025-r5/report.md`, `.cache/evidence/display-state-control-20261025-r5/provenance-and-attempt-ledger.json`, [display notes](native-display-progress.md) | Same prefix `display-state-control-r3-prefix`, provider `8249ce4f` (canonical `d3e03571`), server 3227 with the display-owned logind power bridge. Original backboardd passes SystemWake in all three windows. With the generated lsd job omitted, migration completes in 1755.23 s. Original SpringBoard's mainDisplay `0x600000a1c090` and stateControl `0x600002b0e030` follow backboardd request 40274 → memory entry 0/size 4096/port 64299 → reply 40374 with length 6. Later application-list exception overlaps teardown. No frame; all four acceptance checks remain false. Display r7 separately receives only host client 8a2a96f9 in frozen capsule 425701eb on new display-ofd-r7-prefix, retaining the other nine provider hashes, old overlay and real power bridge. Original FrontBoard WAL reaches ROW 100/DONE 101 and both cleanup DELETEs reach DONE 101; both timed OFD SHM byte-120 locks return 0. The later allObjectsForKeys: return is unmeasured. A transient CoreTelephony lookup advances to a single captured BackBoardServices HID-observer synchronous reply wait during root-window construction in _prepareBacklightServices. No returned backend error or next sustained failure is identified. Three controller attempts are exhausted; final original cleanup and 842 tests pass. No GUI acceptance or metric delta. |
| Original backboardd on v68: the display is named LCD, backboardd traps in SystemWake's power registration; SpringBoard's nil-CADisplay trap not reached | `.cache/large/bootstrap-main-display-name-v68-provider-r1/snapshot.json` (`20b83771`), `.cache/evidence/bootstrap-main-display-name-v68-r1/measured-summary.json`, `.cache/evidence/bootstrap-main-display-name-v68-r1/next-owner-handoff.md`, [bootstrap progress](bootstrap-progress.md) | Bootstrap re-checked display's handoff `d6b7d963` (4 read-only payloads; source equals e91f6fe) and display's before/after/control records (probe exits 10, 0, 10; `mainDisplay` `0x0`, `LCD`, `0x0`). Composition `20b83771` is `b8875e46` with only `display/sfb-listener` (`d8ffd59c` to `5f34f6ab`) and the two handoff records changed. It is installed in the new prefix `bootstrap-ui-replay-v68-prefix` with no host file written; the listener job gains `--display-name LCD`. The v67 server was shut down first; new server 574538. 345 tests, no skips. No-debugger replay, no data migration: the listener prints `SFB display name: LCD` on each completed check-in. backboardd [115] and [6728] exit with SIGTRAP 0.5 and 1.8 s after creating their swapchains (v67 under the old name: no exit in 21 minutes). Qualified signals-only capture 1 of 3 on [11667]: `int3` at SystemWake (`10d3b401`) VM `0x53d8` in `-[SWSystemSleepMonitorProvider registerForSystemPowerOnQueue:withDelegate:]` after `IORegisterForSystemPower` returned 0 (`_lock_systemPowerConnection != IO_OBJECT_NULL`, `SWSystemSleepMonitor.m:567`), from `-[SWSystemActivityAssertion initWithIdentifier:]` with `BKBootUIPresenter` in backboardd's boot UI overlay code. The failing IOKit request is not measured. SpringBoard waits in `BKSDisplayServicesStart` for backboardd's main-screen information and exits `exit(255)`, never SIGTRAP. Restarted backboardd generations whose check-in reaches a listener that already has a client stop it (`sfb_listener.c:278`) and exit with SIGILL; a seventh stays in HID start. Server survives; unload 0/20.8 s, five exact-identity SIGKILLs, baseline and 10/72/14 hashes restored. No frame; all four acceptance checks remain false. |
| Original SimFramebuffer listener accepts a restarted client (component; original backboardd replay owed) | `.cache/large/display-sfb-recheckin-host-handoff-v1/snapshot.json`, `.cache/evidence/display-sfb-recheckin-v1/summary.json`, [display progress](native-display-progress.md) | Frozen handoff `239d5448`, listener `0e2d2771`. Before: an original SimFramebuffer client exits holding its swapchain; the next check-in kills the listener and client B SIGILLs at original VM `0x1124f`, verified by a qualified zero-breakpoint capture. After: seven client lifetimes on listener 946, two dead-name references released per retired callback, old swapchain/canvas cleared, real EBUSY/EINVAL replies for live contenders and expired sessions/handles, original CA red/blue Qt paints and mainDisplay LCD retained. Two final frozen-byte lifetimes pass on listener 1116. 347 tests/no skips. Same ten live processes, server 164/start 128354 and ten provider hashes/TracerPid 0; ten defunct Linux mldr children remain, three inherited and seven from before-runs/cleanup. No provider installed. Original backboardd/SpringBoard replay owed; SystemWake power registration remains kernel-owned and all four acceptance checks stay false. |
| Original backboardd on v69: one listener serves six backboardd generations, each retired on exit; the SIGTRAP after the swapchain stays; a seventh waits in HID start | `.cache/large/bootstrap-listener-recheckin-v69-provider-r1/snapshot.json` (`4028fec0`), `.cache/evidence/bootstrap-listener-recheckin-v69-r1/measured-summary.json`, `.cache/evidence/bootstrap-listener-recheckin-v69-r1/display-hid-handoff.md`, [bootstrap progress](bootstrap-progress.md) | Bootstrap re-checked display's handoff `239d5448` (4 read-only payloads; source `cbcd8e12` equals 4ae4716) and its raw records: before, two listener ready lines and client B "Framebuffer Server Died" in three runs; after, one listener retiring seven clients; frozen bytes, two clients on listener 1116. Composition `4028fec0` is `20b83771` with only `display/sfb-listener` (`5f34f6ab` to `0e2d2771`) and the two handoff records changed, installed in the new prefix `bootstrap-ui-replay-v69-prefix` with no host file written; the listener keeps `--display-name LCD`. The v68 server was shut down first; new server 1876096. 347 tests, no skips. No-debugger replay: backboardd [102], [5518], [7681], [10098], [13717] and [15835] each check in to listener Darwin 56 (Linux 3144819, one ready line, TracerPid 0), get `LCD`, create swapchains 1 to 6 and exit with SIGTRAP; after each exit the listener retires the callback (two dead-name references, name invalid) before the next check-in. No refusal, restart or backboardd SIGILL (v68: second check-in stopped the listener, SIGILL). SIGTRAP site not re-captured; v68 placed it in SystemWake after `IORegisterForSystemPower` returned 0 (kernel-owned). SpringBoard [95], [7741], [15886] wait in `BKSDisplayServicesStart`; two exit `exit(255)`, none SIGTRAP; nil-CADisplay trap neither reproduced nor cleared. Seventh generation [18566] waits in original SimulatorHID `mach_msg_send` (return VM `0x55dc`) of its `IndigoHIDRegistrationPort` registration in four scans; our Indigo bridge is in `read()` on its Qt socket and never receives on that port again; queue saturation inferred, not measured; handed to display. Unload 0/20.6 s, five exact-identity SIGKILLs, server survives, baseline and 10/72/14 hashes restored. No frame; all four acceptance checks remain false. |
| Kernel power backend and original IOKit registration component | `.cache/large/native-iokit-power-v68-provider-r1/snapshot.json`, `.cache/evidence/native-iokit-power-registration-v68-aux-r1/summary.json`, [auxiliary progress](native-kernel-aux-progress.md) | Terminal kernel commit 121c488, frozen provider `8f2a2150`, server `21c09915`, host bridge `ad2695df`. Before and without a bridge, original IORegisterForSystemPower gets no main port or connection and exits 1; with a real system-logind delay inhibitor, the final original gate exits 0 in 20.331 s and port names settle 11 to 14 to 11. Labeled synthetic events exercise original callbacks, acknowledgement and cleanup. No real host sleep. No CanSystemSleep, WillNotSleep, shutdown or restart events, cancellation never vetoes, host delay is at most 5 s, and there is no backend reconnect. Other IOKit requests return MIG_BAD_ID. Empty physical-copy out-of-line descriptors are accepted per read-only XNU `osfmk/ipc/ipc_kmsg.c:2293-2302,2324`, a message-copyin change for every process. Bootstrap's original-process measurement is below. |
| Indigo bridge receives original registrations throughout its lifetime, component and first integrated registration | `.cache/large/display-hid-registration-host-handoff-v2/snapshot.json`, `.cache/evidence/display-hid-registration-lifecycle-v1/summary.json`, [display progress](native-display-progress.md) | Terminal display commit c6fabea, authoritative v2 handoff `dd585f14`, bridge `58441f0a`; superseded v1 `2c4d0b08` is not adopted. Before, G2-G6 fill the old bridge's queue to 5 of 5 and G7 waits in original SimulatorHID VM 0x55dc. After, one candidate bridge receives 11 registrations, accepts 10, refuses one dead client, replaces a live client and retires nine; 20 real Qt events reach only the current client and eight without a live client are refused. Final frozen v2 run exits 0 in 215.2 s with nine registrations and preserved original CA red/blue Qt paints; a forced race fails v1 and passes v2. 360 tests, no skips, unchanged display baseline. Bootstrap v70 measures the first real backboardd registration, audit PID 112/generation 164, at 202.8 s. Backboardd stays alive, so repeated original-backboardd lifetimes are not measured. No Simulator frame or input acceptance. |
| Original preference bytes persist after corrected Sandbox call 12 | `.cache/evidence/bootstrap-v83-20261023-r10/preference-persistence-answer.json`, `.cache/evidence/bootstrap-v83-20261023-r10/final-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen v83 composition `255d73dc` preserves the first PrototypeTools write, 146 parsed bytes in repeated fresh reads with no DELETE, and 7285 bytes of migration completion metadata after datamigrator exits and cleanup. Authenticated original call 12 answers 0. LastSystemVersion is `23F77`; the migration success flag is false. The remaining preference rejection is cleared, counted once. The same-prefix second boot skips the long plugin pass, with two short checks and no wrapper spawn; all four acceptance checks remain false. |
| Original SimulatorHID second framebuffer connection and SpringBoard application loading | `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/final-summary.json`, `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/measurement-summary.json`, `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/symbolized-exceptions.json`, [bootstrap progress](bootstrap-progress.md) | Composition `a3ad1953` over `255d73dc`, display handoff `b50f3f30`, listener `cd5ed9f7`, new short v84 prefix. First backboardd survives 900.506 s, accepts an independent SimulatorHID connection with segment-18 UUID reply and following display query, no throw or natural exit. Clears that connection assertion only; orientation value/application unobserved. SpringBoard reaches main-scene startup and application loading, then NSInvalidArgumentException from removeObject:nil at VM 0x2ed627 and SIGABRT at 421.297 s. Zero original exports/Qt receipts; captures waiting then black. Indigo registration accepted. First SimulatorHID mapping authenticates by canonical fstat and SHA. 440 tests pass, exact cleanup and owner checks recorded, server retained. All four acceptance checks false. Bootstrap r38 separately clears FrontBoard WAL initialization on frozen OFD snapshot `e88b627c`, new `bootstrap-w38-prefix`: original SpringBoard prepares the pragma with result 0 and the same statement reaches ROW 100 / DONE 101; the header changes to WAL and actual OFD locks appear. The subsequent cleanup DELETE returns SQLite busy 5. Evidence: `.cache/evidence/bootstrap-sqlite-wal-20261025-r38/wal-result.json`. Bootstrap r40 captures command 93/-22 on SHM byte 120 with no overlapping holder, then clears both cleanup DELETEs on frozen `664fe3ee`, new `bootstrap-w40-prefix`: actual timed locks return 0 and exact statement SQL reaches DONE 101. BEGIN and the application-state SELECT also complete. The next bounded main wait is `_LSContextInitCommon` unfair-lock acquisition during `FBSApplicationLibrary _load`; owner/backend unmeasured. Two 960-second-bound original observers detach; 716 sequential tests pass and final owner hashes/cleanup pass. All four acceptance checks remain false. Evidence: `.cache/evidence/bootstrap-sqlite-delete-20261025-r40/report.md`. |
| Same-prefix second boot skips the long migration pass | `.cache/evidence/bootstrap-v83-20261023-r10/final-summary.json`, `.cache/evidence/bootstrap-v83-20261023-r10/replay-2-final-lifecycle.json`, [bootstrap progress](bootstrap-progress.md) | On the same retained v83 prefix/server, a 600.703-second nominal-600 window records no migration wrapper spawn. Datamigrator exits 0 after 59.887 and 47.528 seconds, replacing the first pass of 1227.003 seconds. Persisted migration metadata still says success=false. SpringBoard spawns at 36.700 s; backboardd SIGSEGV at 292.865 s and SpringBoard SIGKILL at 343.379 s remain. No SFB export reaches Qt, whose captured window shows waiting text. The r12 logging replay narrows the later fault to NSException in SimulatorHID touch-service property initialization, VM 0xdb85, with the external-image authentication limitation recorded in `.cache/evidence/bootstrap-backboardd-exception-log-20261024-r12/final-summary.json`. This gate adds no duplicate metric clear or Simulator acceptance claim. |
| Original partial presentations reach Qt; migration completes but UI processes fail | `.cache/evidence/bootstrap-v83-20261023-r10/replay-1-summary.json`, [bootstrap progress](bootstrap-progress.md) | On v83 composition `255d73dc`, datamigrator exits 0 at 1445.655 s after 1227.003 s. Migration metadata persists. Backboardd exits SIGSEGV at 1459.161 s and SpringBoard SIGKILL at 1509.769 s. The 1750.529-second untraced window exports 3125 original presentations, 3119 matching partial updates, with Qt receipt/paint joins. Captures show progress and black; no home screen, app, input effect, backlight-service return or fault site is established. Exact cleanup succeeds and the server survives. All four acceptance checks remain false. |
| Original backboardd power registration advances; SpringBoard traps on a nil display-state controller | `.cache/large/bootstrap-power-hid-v70-provider-r1/snapshot.json`, `.cache/evidence/bootstrap-power-hid-v70-r1-recovery-r1/final-summary.json`, `.cache/large/bootstrap-v70-display-state-control-diagnostic-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Composite `a365f493`, 32 read-only payloads, includes kernel `8f2a2150` and display `dd585f14` over `4028fec0`. Original backboardd [112] checks in to LCD, creates a swapchain, registers a real root-domain user client and notifier at 208.8 s, and stays alive/untraced past the former SystemWake trap through the last driver stack scan at 1736.8 s and recovery. The first original HID registration succeeds; repeated lifetimes remain unmeasured. Original datamigrator exits 0 after 14 wrappers on unchanged shared v42 data; SpringBoard [106] SIGTRAPs ten seconds later. Qualified capture 2 completes at BacklightServicesHost int3 VM 0x7170a, RIP 0x7170b, BLSHBacklightOSInterfaceProvider.m:234, from _prepareBacklightServices. Exact selectors are mainDisplay then stateControl; self->_displayStateControl is nil. Which producing call returns nil and any entitlement/service cause are unmeasured. The historical startupInterfaceOrientation nil-CADisplay gate stays unproved. Capture 1's gdb exit 134 and the outer 30-minute tool interruption remain explicit; no normal driver verification or exit is synthesized. Recovery unload 0/20.9 s and five exact-identity SIGKILLs restore the same nine-process server/bridge/inhibitor baseline and 10/72/14 hashes; unregister fails its missing-Indigo precheck and removals find no jobs. Frozen 39-payload display capsule `7878beb2`; 365 tests/no skips, covered source bytes unchanged. No frame or actual iOS input; all four acceptance checks false. |
| Original CA state-control service boundary (diagnosis, unchanged provider) | `.cache/evidence/bootstrap-cadisplay-service-v70-20261022-r1-replay2/final-summary.json`, `.cache/large/bootstrap-v70-cadisplay-service-kernel-receiving-v1/snapshot.json` (`5b484906`, 127 payloads), `.cache/large/bootstrap-v70-cadisplay-service-round-v1/snapshot.json` (`4c848aa8`, 6497 payloads), [bootstrap progress](bootstrap-progress.md) | On provider `a365f493`, original SpringBoard 1381849/start 6499153 sends `0x9d52`/display 1, receives transport 0 and a null-port/length-6 reply, then returns stateControl 0 during _prepareBacklightServices. Separately, original backboardd 1283275/start 6341504 receives that request shape, attempts a six-byte memory-entry export with permission `0x500003`, receives 46/object 0 and constructs a null-port/length-6 reply in the same handler scope. These are different transactions; their sending task/right identity is not joined and no entitlement denial is measured. All three original attachments are used, including the QuartzCore-not-mapped setup failure. The first failed clean attempt and natural server failure are separately frozen (`c99054df`, 2253 payloads); synthetic overlap is a limit, not a cause. All synthetic work finishes before replay 2. 389 tests pass, no skips; code stays unchanged. Measured manager failures authorize baseline-only recoveries on the same prefix/provider. Final server 1396072/start 6541891, nine live/41 defunct, TracerPid 0, manager results 0 and 10/72/14 hashes match. No provider/candidate adoption, metrics count or acceptance advance; all four checks remain false. |
| Earlier original SpringBoard backlight getter source (diagnosis, unchanged provider) | `.cache/evidence/bootstrap-springboard-getters-v70-r1-replay2/final-summary.json`, `.cache/large/bootstrap-v70-springboard-getters-diagnostic-v1/snapshot.json` (`defcfc02`), [bootstrap progress](bootstrap-progress.md) | Clean SpringBoard [100] SIGTRAPs4.27 s after datamigrator exits 0, with all sampled originals untraced. Capture 1 fails at setup without measuring getters; five repaired synthetic cases pass before capture 2. Original SpringBoard [61548], Linux 3096012/start 5978537, same-thread sites return mainDisplay `0x6000035f0250` then stateControl `0x0` on that receiver, from _prepareBacklightServices (framework VM 0xd7f89). Four hardware breakpoints; no Apple/result/general-register edits. Capture 2 exits 0/107.140 s and detaches after nil; two of three attempts used. Underlying service/entitlement cause unmeasured in this earlier capture. Authorized same-provider recovery retains prefix/bridge; then-final server 2153313/start 5771360, nine baseline processes, TracerPid 0, 10/72/14 hashes.385 tests/no skips/124.110 s; failures retained. Narrows the existing blocker; all four acceptance checks false and the precise historical startupInterfaceOrientation call remains unmeasured. |
| Original logd sustained draining and original backboardd display-host contact | `.cache/large/bootstrap-workloop-v47-r1-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 241-payload capture `a2d89235` proves candidate/accepted ten-production-hash and host-launchd-provenance equivalence on the new owned v47 prefix, server 41/start 682316, with the same seven jobs and original label. Original truncate exits 0 in 25.631 seconds. The first 180-second run activates logd only during unload and is inconclusive for startup. The second observation extends to 300 seconds: original logd activates before unload, receives fd 40, successfully sets SO_RCVBUF/O_NONBLOCK and runs 604 read-handler entries over 53.135 seconds without the prior EALREADY/SIGILL, remaining alive at 300 seconds. The ownership-kevent return itself is not captured. Original backboardd Linux 6855/start 724800 is guest/audit PID 1793, generation 233 in SFB messages 1/2; the host reports Apple client check-in. Indigo registers send right 5123 and Qt receives the input sender connection. No frame arrives. Original SpringBoard aborts before unload, and launchd_sim disappears before the 300-second sample; both faulting operations remain uncaptured. Repeated missing diagnosticd/distributed-notifications lookups are not proved causal. Drivers exit 0 in 293.615/396.697 seconds, unload returns 0, daemon cleanup needs SIGKILL and the same server survives. Logd activation near the 220-second parent-observer detach is a possible observer effect. All four acceptance checks remain false. |

| Original startup failure diagnosis: close errno clobber and synchronous IPC handoff refusal | `.cache/large/bootstrap-v47-close-errno-failure-capture-v1/snapshot.json`, `.cache/large/bootstrap-v47-sync-ipc-failure-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen handoffs `46e9d4f8` and `c4012315` preserve actual original failures on unchanged accepted v47. A zero-breakpoint signal observer captures launchd_sim SIGILL in libdispatch synchronous IPC handoff with error 45; the actual fault-time workloop event has flags 0x9 and fflags 0x80000100. Narrow subsequent observers capture original SpringBoard's genuine op7 sizing header, original Simulator helper errno 34 after its store and free, then successful close returning 0 while the same cell changes to 2; Security reads that cell, the entitlement result is false and SpringBoardUI aborts. The original Simulator __TEXT entitlement is true; no missing metadata, fabricated grant or Apple-file edit is involved. The inner close callback remains a source-based suspect pending an installed probe/fix. Three drivers exit 0, unload returns 0, four daemon survivors require SIGKILL, Qt is reaped and server 41/start 682316 survives; final cleanup finds no live original runtime process. All observer gates and 183 tests with one skip pass. Work stops on the user's request after provider credit rejection; all four acceptance checks remain false. |
| Original SpringBoard entitlement sizing retry and main progress | `.cache/large/bootstrap-close-errno-v49-main-capture-v1/snapshot.json`, `.cache/large/native-close-errno-provider-v49-platform7-r3/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 133-payload capture `92572ac7` independently runs platform-7 close provider `4647ee62` in the bootstrap owner's new v49 prefix with the same seven jobs, environment and canonical label. All ten installed hashes match; only host/simulator libxsim change from accepted v47. Global component acceptance remains false because the separate original host public-close route still clobbers errno. Original SpringBoard's genuine op7 sizing call preserves ERANGE 34 through free and successful close, Security retries 47,889 bytes with actual Apple XML and return 0, and the UI entitlement result is 1. The saved original frame chain reaches `_SBSystemAppMain`, system-shell and display initialization. The next actual fault is SIGSEGV in libunwind during an Objective-C throw from `SBMainDisplayConfigurationTransformer transformDisplayConfiguration:.cold.1`; checked original disassembly identifies its valid-bounds assertion, while actual CGRect dimensions and mode remain unmeasured. Original backboardd again contacts SFB/Indigo, but no frame arrives. The driver exits 0 in 386.186 seconds, unload returns 0 in 0.259 seconds, four daemon survivors need SIGKILL, Qt is reaped and server 42/start 1622397 survives. Parent launchd_sim disappears before 180 seconds with its current fault uncaptured. Final inventory has no live runtime or managed service. All 184 tests pass with one skip; all four acceptance checks remain false.  Follow-up display captures in `.cache/evidence/bootstrap-display-bounds-r1/` reach an empty CADisplay assertion; the second records eleven original CARenderServer lookups returning raw 32 with port 0 and no CASGetDisplays call while launchd_sim disappears between the 90/180-second samples. Bounds remain unmeasured. The tested observer sources and 186-test/one-skip result are preserved at the user's filter stop; no diagnostic provider is installed and no acceptance advances. |

| Original synchronous IPC request port role | `.cache/large/bootstrap-v50-original-sync-ipc-port-state-v1/snapshot.json`, `.cache/evidence/bootstrap-sync-ipc-v50-managed-r1/`, [bootstrap progress](bootstrap-progress.md) | Frozen 31-payload handoff `927ab09b` matches original launchd_sim Linux696/Darwin59's actual RPC83/name944655 to the server's real special-reply send-once state `0x10400040000`, result45, and original SIGILL in libdispatch VM0x38bdf milliseconds later. Link-state4 is NO_LINKAGE, not an active inheritance chain or attachment proof. All ten frozen diagnostic production hashes match provider `dd0a3644` in a new bootstrap-owned prefix; the same seven jobs/environment and canonical label are preserved. One 300-second managed observation receives no frame; driver0/394.393s, master0/395.589s and unload0/0.284s. Four daemon survivors require SIGKILL, Qt is reaped, no original/managed/debugger remains and server60/start1841168 survives with TracerPid0. Both observer fixtures pass before attach and all186 tests pass. A warm second capture in frozen `095d1376` reads actual loop owner0, active1 and bound servicer1036295 equal to the current real pthread Mach thread; all72 event bytes and actual masked debounce match, and independent server thread-self replies confirm that worker. Matching port974091 again receives45 and the same worker traps. Driver0/396.262s, master0/397.407s, unload0/0.455s; four survivors need cleanup, no frame arrives and the same server survives. All188 tests pass after the second capture. Kernel owns the next real current-servicer attachment backend; no third replay is made, the diagnostic provider remains unaccepted and all four acceptance checks remain false. |



| Accepted current-servicer synchronous IPC attachment component | `.cache/large/native-sync-ipc-provider-v51-accepted-r1/snapshot.json`, `.cache/evidence/native-sync-ipc-v51-resume/`, [kernel progress](native-kernel-progress.md) | Frozen 353-payload provider `108bb9e4` has candidate3 production bytes `b0b61819`. All 18 gates, eight actual host/platform-7 controls, both repeated-wake controls, BANK 111/111/0, exact two-descriptor 24,576-byte OOL and unchanged truncate 19-to4097/exit0 pass on server11102/start2438785. All190 tests pass with one skip. The historical process-identity timeout does not reproduce in two unchanged 90-second controls; its cause remains unknown. The backend retains an actual knote/turnstile and current-thread inheritor; unsupported shapes and required Linux priority promotion still return45. No runtime activation environment is needed. This is component acceptance. |
| Original synchronous IPC attachment succeeds and parent survives managed observation | `.cache/large/bootstrap-v51-original-sync-ipc-success-v1/snapshot.json`, `.cache/evidence/bootstrap-sync-ipc-v51-managed-r1/`, [bootstrap progress](bootstrap-progress.md) | Frozen 12-payload handoff `5baf61eb` records original launchd_sim423/start2523655 worker6649's actual request887047 and return0 with retained real sync note; loop owner0/active1/servicer948999 equals the actual pthread Mach name and debounce matches. All ten installed production hashes match accepted `108bb9e4` on new owned v51 prefix/server42/start2519701. The same seven jobs/environment and canonical label are preserved. Original truncate exits0/26.118s. Parent lives through300s and stops on unload SIGTERM15. Original SpringBoard896 reaches display configuration but faults in libunwind during its actual assertion chain at VM0xc52f51. Driver0/410.227s, master0/414.045s, unload0/20.672s; restarted SpringBoard plus four daemons need SIGKILL, Qt is reaped, no frame arrives, no original/managed/debugger remains and the same server survives with TracerPid0. Full lifecycle and all four Simulator acceptance checks remain false. |

| Original CA registration and display discovery succeed; actual display/configuration geometry is zero | `.cache/large/bootstrap-v51-sync-success-zero-geometry-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-sync-ipc-v51-managed-r1/`, [bootstrap progress](bootstrap-progress.md) | Frozen 237-payload capture `595db370` preserves two measured attempts and passes the verifier. A second narrow capture reuses the same v51 prefix/server/provider/jobs/environment. Original backboardd14786 finds one SFB display, completes detection, checks in CARenderServer using bootstrap1799 with return0/receive32263 and adds that right to the actual port set with return0. Original SpringBoard14775's real lookup returns0/send36611; its actual `__CASGetDisplays` reply is a329-byte binary plist containing one display. Selected CADisplay is nonnull. The actual display frame/bounds, computed logical bounds and SpringBoard configuration getter/storage are all CGRect(0,0,0,0), selected `_emptyMode`, pointScale1.0. SpringBoard then faults in libunwind during its valid-bounds assertion. This replaces the earlier missing-service diagnosis for current bytes. Driver0/414.699s, unload0/20.720s, four daemon survivors need SIGKILL; Qt is reaped, no frame arrives and final inventory is clean on the same server. Backboardd gdb exits0 with14 recorded sites; its wrapper and master exit1 because cleanup ends the process without a fault, so outcome remains incomplete. All191 final repository tests pass with no skip. No third replay or Simulator acceptance advances. |

| Original SFB mode metadata component | `.cache/large/display-sfb-mode-addon-v1/snapshot.json`, `.cache/evidence/display-sfb-mode-v1/`, [display progress](native-display-progress.md) | Frozen listener-only addon `85e76ca5` has 15 read-only payloads and retains accepted kernel provider `108bb9e4`. The original SFB consumer changes from exit20 with zero scale/format/refresh to exit0 with 1170x2532, scale3, BGRA, sRGB and14388 centihertz. Dimensions/scale match the original selected iPhone17e profile; refresh is measured from the viewer's Qt backend. All192 tests pass with one skip at that component checkpoint. The managed third capture is interrupted by the filter stop; no SpringBoard geometry, frame, lifecycle or GUI acceptance is claimed for this addon. |
| Original CA padded IOSurface geometry component | `.cache/large/display-sfb-iosurface-padding-addon-v2/snapshot.json`, `.cache/evidence/display-iosurface-padding-r2/`, [display progress](native-display-progress.md) | Accepted frozen addon `300c98f1` contains 20 read-only payloads, retains accepted kernel `108bb9e4` and SFB mode `85e76ca5`, and replaces every IOSurface framework copy. Original local CA geometry changes from zero to 1170x2532 with the real 392-byte request and 1024 bytes of allocation padding. Original CA exits 0 in 23.157s and the frozen-path run exits 0 in 21.795s. Four old/new allocator/importer pairs pass; old importers report 320 pixel bytes for a new 4096-byte backing while preserving pixels and padding. All 192 repository tests pass with one existing skip. The metadata successor requires an explicit IOSurface-host `DYLD_LIBRARY_PATH` after bootstrap observes an unresolved relative dependency before original load. Production bytes are unchanged; the explicit-path original CA control exits 0 in 22.107s. Original managed geometry is measured separately below; frame, input and all four Simulator acceptance checks remain unverified. |
| Original local CA transaction synchronization control | `.cache/large/display-ca-transaction-sync-capture-v1/snapshot.json`, `.cache/evidence/display-ca-transaction-sync-v1/verification.json`, [display progress](native-display-progress.md) | Frozen 43-payload capture `5d71365f` preserves three component runs on unchanged display v41 provider `7540acf7`, addon `300c98f1` and owned server53/start641914. Original CALayer draw callbacks and transaction flushes complete twice. In the final run, original local CAContext rendering waits return false in1.316/1.225ms while read-only committed/updated/rendered counters advance1/0/0 to1/1/0 and2/1/0 to2/2/0, matching original synchronization reply processing. Rendering completion stays false; no SFB presentation or Qt frame occurs. Final probe exits10 in23.963s after normal original cleanup, hosts are absent despite removal ENOENT, the same server survives a following actual Mach callback0/0.227s and all197 tests pass/skip1. This local control does not qualify bootstrap kernel `9e851811`, remote MIG40201, original datamigrator or a persistent graphics stall. Follow-up frozen captures `a4a19e7b` and `136dda7e`, including `.cache/large/display-ca-context-admission-capture-v1/snapshot.json` and `.cache/evidence/display-ca-context-admission-v1/verification.json`, sample the original local Render Context flags0xa and mask0 at three points. These fail the original Server::context_created admission predicate `(flags & 0x4200) == 0x4000`. Original display enabled1/disabled0/disablesUpdates0 and optional original render/order calls return, but no presentation occurs. This local fixture is not a qualified display-composition test and establishes no SpringBoard cause or backend defect; callback/context insertion are untraced. Independent frozen interpretation review accepts this scope. Final202 tests pass without skips on owned xsim-display, all ten provider hashes match and baseline server55/start162903 survives with an empty task inventory. No provider, gate, metric or Simulator acceptance advance. |
| Original remote CA render-context and SFB transport component | `.cache/large/display-ca-remote-context-capture-v1/snapshot.json`, `.cache/evidence/display-ca-remote-context-v1/verification.json`, [display progress](native-display-progress.md), `.cache/large/display-remote-ca-qt-hid-resume-capture-v1/snapshot.json` | Independently reviewed frozen capture `2c27739f` uses unchanged display provider `7540acf7` and addon `300c98f1`. Original GetPort returns a borrowed endpoint with actual send/receive refs1 each before and after; original remoteContextWithOptions with port_number registers context264617955. Original server lookup observes flags0x40420a/display1. Both original rendering waits return true, and counters advance1/1/1 then2/2/2; client exits0 in41.792s. SFB exports three original1170x2532 BGRA surfaces, stride4864/payload12315648/SHA47c34cee, with successful socket writes. The initial run leaves Qt receipt and content unverified because it omits report/frame-save arguments. Follow-up independently reviewed capture `89edff45` at `.cache/large/display-ca-qt-receipt-geometry-capture-v1/snapshot.json` and `.cache/evidence/display-ca-presentation-geometry-v1/verification.json` records three Qt receipts and a saved1170x2532 PNG with256 opaque red pixels in its upper-left16x16 area. SFB and Qt payload hashes match. A fourth original presentation has equal raw rectangle tuples0,0,16,16; the unchanged listener rejects it and the original client exits1 with Framebuffer Server Died. New zombie1728/start383573 is retained. Widget painting and normal lifecycle remain unverified. The initial full suite passes202 tests without skips in71.848s. Subsequent independently reviewed capture `24274a0c` at `.cache/large/display-ca-identity-rect-capture-v1/snapshot.json` and `.cache/evidence/display-ca-identity-rect-v1/verification.json` supports the fourth equal zero-origin16x16 update after a full-surface seed. Original client exits0 in45.060s with its normal cleanup marker; both rendering waits return true and counters advance1/1/1 then2/2/2. Qt records four receipts and four fresh sequence/hash-specific completed paint calls. Differing or nonzero-origin tuples, flags other than24, layout changes and a partial first update remain unsupported. All208 tests pass without skips in68.622s. Inherited zombie1728, Qt termination-15 and managed removal ENOENT remain explicit; baseline server55/start162903 and all ten provider hashes stay unchanged. No physical visibility, SpringBoard, iOS app or input claim; no provider install, new prefix, Simulator gate, metric or acceptance advance. Fresh independently reviewed parent-host overlap capture `c7c8a444` records six original CA exports and matching fresh actual Qt paints. Actual Qt keyboard and pointer down/up reach separate original HID consumer audit676/691 with mask15 while original renderer677/692, Linux3829/start1061038 remains alive with context3165023767 before its20.117s hold ends. Renderer0/64.040s with normal cleanup; HID0/44.877s; master0/68.261s;209tests pass. Failed first observer predicate, five dead entries including3576, viewer-15, ENOENT removals and skipped HID Close remain explicit. Fresh identity scope is diskSHA and mappedLC_UUID guards, without fresh mapped inode/text hash; DMG digest is inherited and CoreGraphics disk hash is post-run. No child-domain, BackBoard, iOS screen/input response, physical visibility or Simulator acceptance claim. Fresh independently reviewed frozen distinct-color capture `96cb12fb` at `.cache/large/display-ca-distinct-colors-capture-v1/snapshot.json` preserves one driver0/76.042s, original CA0/70.729s and HID0/51.320s. Six same-audit SFB exports match Qt receipts and fresh completed paints. The first red and final blue RGBA hashes independently match the diagnostic16x16 CALayer content; sequences3/4 retain one unclassified intermediate hash with no decoded-pixel or cause claim. The strict endpoint-only verifier failure is retained. Actual HID callbacks mask15 overlap the original CA source/context hold, without an input-caused color-change claim. Provider10/10, prefix, baseline server/host and five old dead tasks stay unchanged; Qt-15, ENOENT removals and skipped HID Close remain explicit. No child-domain, BackBoard, application-screen, physical-visibility or Simulator acceptance advance.  Latest display account probes prove UID1000 missing while UID0 already resolves. Adding real display Linux account/group records only on the candidate prefix makes the unchanged host lookup complete1099/context0/1102. Original spawn then returns0/children79and192, but the authored LS client disappears without its first logging witness; lsd/registration/lookup remain unproved. Explicit stdio separately returns45/PID-1 and a later wait returns3/status-1, neither proving the client exit site. The injected opt-in UI constructor requires omitted endpoints, a lead for a caller-only XSIM_RUNTIME_HOST_INIT=0 comparison. Prior original SetCallback flags24/matching Qt component pixels remain scoped, with callback invocation/pointer-up missing. Accepted425701eb/report0fe34c85/display-ofd-r7-prefix is restored on server20081/start11418177 under persistent subreaper20074/start11418163, ten hashes/687assets/real bridge/same six zombies. See `.cache/evidence/display-liblaunch-spawn-contract-20261027-r1/report.md`. |

| Original managed SpringBoard valid display geometry | `.cache/large/bootstrap-v51-original-valid-geometry-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-sfb-surface-v51-r1/measured-geometry-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 136-payload capture `a536386f` verifies accepted kernel `108bb9e4` and display addon `300c98f1` in the new owned v51-r3 prefix, preserving stopped v51-r2. Ten kernel and 71 composite bridge hashes match; original truncate exits 0. Attempt 1 fails host dependency resolution before original load or attachment; metadata-only explicit server library path fixes it without changing bytes or prefix. Attempt 2 original SpringBoard Linux 4564/start 2855788 receives actual native frame/bounds 1170x2532, pointScale 3.0, logical bounds 390x844 and matching stored configuration. Empty-mode and invalid-bounds/assertion sites do not fire. Actual SFB check-in and swapchain creation occur. Original logs record backboardd SIGILL then SpringBoard exit(0) about 221ms later; both restart, and the faulting operation and exit caller remain unobserved. Sixteen successful sites are retained despite observer outcome incomplete/process-exited-without-fault, gdb 0, wrapper/master 1. Driver 0/413.160s, master 414.227s, unload 0/20.387s; four daemon survivors need SIGKILL. No frame arrives during 300 seconds, Qt is reaped and final inventory has no live original/managed/debugger; server 43/start 2824516 survives with TracerPid 0. All 192 tests pass with one existing skip. All four Simulator acceptance checks remain false. |

| Original backboardd synchronous IPC rejection and downstream SpringBoard exit | `.cache/large/bootstrap-v51-backboardd-sync-ipc-exit-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-sfb-surface-v51-r1/measured-fault-exit-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 233-payload full round `0d20b055` preserves all three attempts on unchanged accepted kernel `108bb9e4`, display `300c98f1`, r3 prefix and server 43/start 2824516. The final signal-only observer captures original backboardd Linux13568/worker20184 SIGILL at libdispatch VM0x38bdf, synchronous IPC handoff cold path, RAX/RDI45 and R12port76043. The same worker's real Mach thread is75527; its RPC83 validation reply reports45/state0x10400040000 with no RPC84 backend request from that worker before the trap. Actual workloop owner/active/servicer/priority fields remain unmeasured. The 845-line server window is preserved with source and slice hashes. Original SpringBoard then calls libc exit(0) from BackBoardServices VM0x516a6 and reaches the low-level exit stub with status0; gdb records actual exit0. Both observers and master exit0; driver0/404.829s, master405.551s and unload0/20.499s. Three daemon survivors need SIGKILL, no frame arrives in300s, Qt is reaped, final inventory is clean and the same server survives with TracerPid0. The new exit-caller observer passes synthetic signals/fault/normal-exit fixtures before attachment. All193 tests pass with one existing skip. No fourth replay in this round and all four Simulator acceptance checks remain false. |

| Current and foreign servicer synchronous IPC component controls | `.cache/evidence/native-sync-ipc-backboardd-v52-r1/`, `.cache/large/native-sync-ipc-backboardd-observer-v52-r2/snapshot.json`, [kernel progress](native-kernel-progress.md) | On the unchanged accepted kernel production bytes and one owned server11102/start2438785, an active loop with owner0, scheduler priority0 and actual current thread3075 equal to servicer3075 returns0 in24.905s. An active foreign-servicer loop with owner0, scheduler priority0, servicer10243 and actual current thread9987 returns45 in24.685s while preserving its real Mach reply, send-once state and references. These controls distinguish the truthful current-servicer backend from an unsupported foreign-servicer request; they do not establish original backboardd's actual predicate fields. The qualified observer follows successful requests until45 with bounded history and records the actual tuple/return/caller without installing providers. No original runtime or Simulator acceptance gate advances from these controls. |


| Original backboardd foreign-servicer synchronous IPC predicate | `.cache/large/bootstrap-v52-original-backboardd-foreign-servicer-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-backboardd-sync-tuple-v52-r1/measured-tuple-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 120-payload capture `8b372c6c` verifies one resumed attempt with unchanged kernel `108bb9e4`, display `300c98f1`, owned v51-r3 prefix and server43/start2824516. Original backboardd35025/start3381206 worker40995 has actual owner0/active1/priority0 and bound servicer76803 different from current pthread Mach76299. Supported filter-17/flags9/fflags0x80000100/xflags0 and full debounce match precede a paired return45 with no retained note. Same worker then faults SIGILL at original libdispatch VM0x38bdf, RAX/RDI45/R12request74759. Same-worker thread-self reply independently returns76299; RPC83 returns45/state0x10400040000, with no RPC84 before the fault. Exact-current five observer fixtures and all195 repository tests pass with one existing skip. Raw PID-namespace warning is retained; all-stop observation may perturb scheduling and establishes one tuple, not its frequency. Driver0/410.252s, master0/411.780s, unload0/23.281s; three daemon survivors need SIGKILL, Qt is reaped and final inventory is clean on the same server with TracerPid0. No frame arrives in300s; all four acceptance checks remain false. Kernel owns the real authenticated bound-servicer attachment and lifetime backend. |


| Accepted foreign-servicer synchronous IPC attachment component | `.cache/large/native-sync-ipc-provider-v53-accepted-r2/snapshot.json`, `.cache/evidence/native-sync-ipc-foreign-v53-resume-r1/summary.json`, [kernel progress](native-kernel-progress.md) | Frozen 505-payload provider `9e851811` passes independent packaging verification with all payloads and manifest mode 0444 and directories mode 0555. Production bytes match measured candidate `0c5024f2`; only darlingserver and the two libxsim_kernel adapters differ from accepted v51. The resumed dispatch reuses server13375/start3436794, SHA `34c9fad6`, existing prefix and overlay with no provider install or restart. Existing 18 focused controls and 18 regression gates, BANK111/111/0, two OOL descriptors/24576 bytes, repeated-wake controls and unchanged truncate19-to4097/exit0 remain preserved. Fresh 195 repository tests pass with one existing skip in30.017s. Fresh host/platform-7 controls observe actual foreign target linkage and replies with zero final backend state; final platform-7 control exits0 in20.398s after accepted-snapshot and installed-hash verification, and the same server survives with TracerPid0. The freeze repair stages writable directories in new accepted-r2 before freezing them; historical partial accepted-r1 remains untouched and unaccepted. Required Linux priority promotion remains unsupported45. Each 16-iteration death control observes 16 attachments and zero refusals; both race outcomes and allocation-window interleaving are unproved. Bootstrap measures the changed-provider original replay separately below; this component result advances no Simulator acceptance check and all four remain false. |
| Original SpringBoard and backboardd survive changed-provider managed observation | `.cache/large/bootstrap-v53-original-survival-baseline-v1/snapshot.json`, `.cache/evidence/bootstrap-foreign-sync-v53-r1/baseline-measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 95-payload baseline `c4ef2689` independently verifies accepted kernel `9e851811` with unchanged display addon `300c98f1` in new owned v53 prefix. Ten kernel and 71 composite bridge hashes match; unchanged truncate exits0/19-to4097 bytes. Same original parent250/start4246689, SpringBoard465/start4248742 and backboardd471/start4248750 survive full300s; SpringBoard has16 threads and backboardd40. Actual SFB check-in,1170x2532/scale3 mode and swapchain creation succeed; Indigo registration connects Qt input. No frame arrives. Original launchd reports demanded datamigrator/migrationpluginwrapper startup and wrapper exit0; their mains/lifecycles remain unverified. No original sync-IPC call/return is captured, so that specific gate is unproved. Driver0/408.329s, unload0/20.643s; four daemons require SIGKILL, Qt is reaped, final inventory clean and same server61/start4242721 survives with TracerPid0. All195 tests pass/skip1. All four Simulator acceptance checks remain false. |
| Original SpringBoard system-shell and backboardd accessibility synchronous reply waits | `.cache/large/bootstrap-v53-original-reply-waits-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-foreign-sync-v53-r1/attempt-2-normalized-stacks.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 128-payload capture `c25890d5` reuses accepted kernel `9e851811`, display `300c98f1`, v53 prefix/stage and server61/start4242721. Qualified unchanged signal-only observers arm0 breakpoints, report bounded SIGINT stalls and detach. Original backboardd16603/start4291231 has40 threads; its main waits in actual mach_msg_overwrite RPC from AccessibilityUtilities AXIPCSendData VM0xcbd6c, AXIPCClient sendMessage and AXBackBoardServer accessibilityPreferenceAsMobile:domain: VM0x2e27a, while handling AX IPC. Original SpringBoard16598/start4291225 has16 threads; main waits through dispatch_mach_send_and_wait_for_reply VM0x1cb4b, synchronous XPC/BoardServices and BackBoardServices system-shell check-in VM0x51323. Actual AX recipient, request and causal relationship remain unidentified; no deadlock or missing-job inference is established. Original images and symbol normalization hashes are retained, with raw namespace warning/all-stop timing caveat. Observer wrappers0/306.329s and0/330.552s despite expected timeout124. Driver0/388.930s, master0/389.462s, unload0/0.923s; four daemon survivors need SIGKILL, Qt reaped, inventory clean and same server survives/TracerPid0. No frame in300s; all four acceptance checks remain false. |
| Genuine original numeric credentials clear backboardd accessibility wait; migration reply remains | `.cache/large/bootstrap-v53-original-numeric-credentials-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-foreign-sync-v53-r1/capture3-measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 313-payload capture `1052faec` preserves all three attempts on unchanged kernel `9e851811`, display `300c98f1`, v53 prefix/server61/start4242721. Owned frozen helper `c8330269` uses real Darwin setgid/setuid1000; public getter/proc/audit/fork/exec controls, denied root regain, truthful ENOENT, numeric original truncate0/21.855s and19-to4097 bytes pass. Registrar retains actual root host rights, temporarily selects verified euid1000 for original liblaunch_sim register/find/unregister and restores root; live missing-domain1102 cleanup passes. Direct64-byte original backboardd26028/SpringBoard26022 queries confirm all six IDs1000; Linux UID remains0. Host ps0/0 with unsupported539 remains a separate unresolved metadata discrepancy. Backboardd31699/start4429830 main advances to actual CFRunLoop and original VM0x10000e107, clearing its observed root-only AX wait. SpringBoard31693/start4429824 still waits in BKS system-shell check-in VM0x51323; backboardd worker38057 waits in DataMigration sendMessageSync/migrateCheckingNecessity/DMPerformMigration. No deadlock or missing-job claim. Qualified zero-breakpoint observers detach after bounded stalls. Driver0/410.967s, master0/411.444s, unload0/20.728s; four daemon survivors need SIGKILL, Qt reaped, final inventory clean and same server survives/TracerPid0. No frame in300s; all197 tests pass/skip1. Round exhausted and all four acceptance checks remain false. |

| Original datamigrator handlers, wrapper main and successive plugin loading | `.cache/large/bootstrap-v53-migration-plugin-progression-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-migration-reply-v53-r1/attempt1-measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 167-payload capture `93d9544d` reuses kernel `9e851811`, display `300c98f1`, numeric helper `c8330269`, v53 prefix/server61/start4242721 and persistent device data. Original wrapper63402 maps 00LaunchServicesMigrator/ContainerMigrator at300s, wrapper70621 maps WebBookmarks at450s and wrapper72701 maps MobileSafari at600s. Original datamigrator59658/Darwin45722 runs actual DMMigrator handlers; worker62712 waits synchronous runPluginAtPath XPC and worker62630 queues behind migration state. A separate main snapshot waits in original QuartzCore backing-store synchronization from NSRunLoop, without proving persistent stall. Wrapper70621 main reaches original VM0x100003251 and XPC NSRunLoop; worker71867 reads through actual dyld read_nocancel while WebBookmarks is mapped. No unsupported call/fault is captured. Backboardd48844 main remains CFRunLoop, worker58678 waits DMPerformMigration and SpringBoard48839 waits BKS system-shell check-in. Zero-breakpoint qualified observers detach; two initial180s migration-image discovery expirations remain preserved. Driver0/707.644s, master1/708.427s due those expirations, unload0/20.425s; four daemon survivors need SIGKILL, Qt reaches650s no-frame timeout/exit5, final inventory clean and same server survives/TracerPid0. All197 tests pass/skip1. One replay used, two remain. No frame in600s and all four acceptance checks remain false. |
| Original SpringBoard nonnull current-process handle returns PID -1 | `.cache/large/bootstrap-v53-current-process-pid-minus-one-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-current-process-v53-resume-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 216-payload capture `0d41c203` preserves fresh unchanged kernel `9e851811`, display `300c98f1`, numeric helper `c8330269`, existing v53 prefix and server45/start4915432. Third qualified attachment to original SpringBoard719451/start5365112 validates thirteen original sites and records the twelve intended ordered calls on main ptid719451. RBSProcessHandle currentProcess returns nonnull handle105553144594624; raw/retained returns, registration RSI, pid-send RDI and original getter all match. ISA matches the original class; object+0x40 is ffffffff and both original getter/FrontBoard signed EAX are-1. Independent review accepts this narrow tuple and excludes nil messaging; producer branch/getpid/identity initialization/backend remain unobserved. Observer0/169.240s detaches before the assertion; fresh launchd separately records initial SpringBoard SIGTRAP. Two earlier clean bounded windows have zero hits and selected chains in actual BKS system-shell check-in. One original replay, three attachments, no provider changes. Migration has ten wrapper exit0/oneSIGSEGV/twoSIGKILL; datamigrator exits0 without proving all plugin success. No frame by1650.253s. Driver0/1749.821s, unregister1/result1105, unload0/0.212s and removals3/result1105; five original survivors and remaining owned host processes need forced cleanup. Qt reaped-15; final inventories clear, server45 and baseline launchd60 preserved; sixteen installed and seventy-two bridge hashes match. All201 tests complete/skip1. Metrics unchanged and all four Simulator acceptance checks remain false. Historical producer round stopped at a bootstrap filter rejection; `.cache/evidence/bootstrap-current-process-v53-resume-r2/filter-stop/summary.json` records identity-checked shutdown without accepting later producer contents. Pre-stop202-test/skip1 qualification is preserved. Final owned inventories are clear, baseline server40/start5581110 and host launchd55/start5581111 survive with TracerPid0, and provider hashes match. Accepted PID-1 blocker and all acceptance checks remain unchanged. |
| Original SpringBoard fallback handle initialization changes PID field to -1 | `.cache/large/bootstrap-v53-handle-producer-20261020-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-handle-producer-v53-20261020-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Independently reviewed frozen603-payload capture `a059bed7` preserves two fresh unchanged-provider original replays. Final original SpringBoard36227/start269467 records56 main-thread sites with26 checked mapped validations and no errors. FrontBoard chain32-55 uses connection105553136222368 with empty current handle/state3 and original fallback. Original getpid and identity pid argument are93; `identityForExecutablePath:pid:auid:` returns nonnull identity105553174006976. `initWithIdentity:` returns the same newly allocated handle105553122700640 whose field0x40 changes0 to-1 across the call; field0x48 matches the identity. Forwarded byref, currentProcess, registration and getter preserve that pointer; both original getter and FrontBoard return-1. Identity internals/initializer branch/backend remain unknown. Observer0/2186.440s, clean detach before assertion; fresh launchd separately logs SpringBoard SIGTRAP. No third capture. Datamigrator0 after17wrapper exits,14exit0/1SIGSEGV/2SIGKILL, without proving all plugins. No frame2250.390s. Driver0/2365.447s, master0/2366.386s, unregister0/unload0/20.747s; four daemon survivors need SIGKILL, managed removal ENOENT, Qt reaped-15. Independent final inventories have only server54/start252939 and baseline host69/start252941, both TracerPid0;16installed/72bridge hashes match. Initial before-main SIGABRT follows server21 SIGPIPE with inherited output pipes; owned recovery preserves prefix/providers and qualifies the new persistent-output startup helper. All208 tests pass/no skips50.634s. No Simulator gate, metric or acceptance advance. |
| Original SpringBoard RunningBoard sandbox helper and disconnect | `.cache/large/bootstrap-v53-rbs-sandbox-helper-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-rbs-connection-v53-20261020-resume-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Independently reviewed frozen201-payload capture `aaaa8804` preserves one fresh unchanged-provider replay on existing v53 prefix/server54. Original SpringBoard492679/start1053772 validates38 mapped sites and records5 sites without errors. Worker500025 and main492679 receive helper AL0 on connection105553152491840, state1; worker raw EAX23552 is unspecified upper bits, not a sandbox_check result. Same worker enters original disconnect on the same object and captures actual state1-to3 across VM0x44b1b/0x44b26. Direct disconnect caller, sandbox_check args/result/errno/backend and final fallback remain unmeasured. No create/event/handshake hits in bounded window. QualifiedSIGINT detaches; observer0/455.497s, driver0/561.126s, master0/561.794s, unregister0/unload0/20.607s. Four daemons needSIGKILL; Qt-15/removalsENOENT; final inventory clean and server54/host69 preserved.16installed/72bridge hashes match;209tests pass/no skips54.860s. No frame450s; no gate, metric or Simulator acceptance advance. |
| Sandbox self queries for actual unconfined tasks | `.cache/large/native-sandbox-provider-v54-accepted-r1/snapshot.json`, `.cache/evidence/native-sandbox-v54-r1/final-closure.json`, [kernel progress](native-kernel-progress.md) | Bounded component backend records actual no-profile root state and authenticated real-fork delegation; exact self NULL/mach-lookup queries succeed, UNKNOWN/profile/crosspid/unsupported stay errors. Genuine public fork/exec and both ordinary and role/apptype public spawn children query zero. 214 tests/no skips and 18 functional regressions pass; three original default timeouts remain, with separately documented wider-bound normal exits. BANK111/111/0 and VM140 pass on the same server. Original SpringBoard query success is measured below; all four Simulator acceptance checks remain pending. Latest server-only v84 component adds the exact audit-self file-read-data/filter1/flags3 shape for recorded NONE tasks; UNKNOWN/foreign/unaligned45 and unsupported/profile78 preserve output. Six focused tests and one original-library probe pass; retained six-job logs establish lsd NONE. Frozen `.cache/large/native-sandbox-file-read-v84/snapshot-r2/snapshot.json` SHA `1c4859bb`; [report](../.cache/evidence/native-sandbox-file-read-20261102-r3/report.md). Independent bootstrap original receiving remains required.  Latest v89 component adds self-PID ipc-posix-shm-read-data/write-create, public0x40000011/internal filter5/flags1, names1–31 bytes; NONE0, UNKNOWN/foreign/unaligned45, unsupported78. One live attempt and2320-test full discovery/40 skips pass. Complete v88-based frozen `.cache/large/native-sandbox-posix-shm-v89/snapshot/snapshot.json` SHA `2a5d782f1945fe80ef9e73539ce1a7bb97255cc77c981b5f314b8b5d2c6881e3` retains access_extended; [report](../.cache/evidence/native-sandbox-posix-shm-20261103-r8/report.md). Original FrontBoard receiving remains required. |
| Original manager status/properties pass; task-name sandbox denial blocks process lookup | `.cache/evidence/bootstrap-lifecycle-v60-r1/measured-summary.json`, `.cache/evidence/bootstrap-status-adoption-v59-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen ee66a3dd retains actual status/helperAL1 passage and routine712 properties success. Latest original current SB12354/version640 checkin7 has nonnull properties/resolver/identity. Lifecycle cache0→addProcess→taskNameForPID12354→cached allowed00/once allones→precheckAL0/actual denial26f9f→tasknil/auditnil→shared nil branch→add/forwarded/lowernil. Four scopes agree. Earlier same-process cold sandbox_check self12358/mach-task-name/flags0x40000000 returns-1/TLSerrno78 outside selected scope; no sandbox RPC captured, selected Mach backends unexecuted. Immutable2118live/finalevents match; lifecycle4scopes70events0open, bootstrap2048/1275eventdrops/0bytedrops.329noskiptests0/71.435s; attempt1 pre-load mode failure retained, attempt2driver0/499.923s/observation390.207s, observerdetach0, unload0/20.552s+4SIGKILL. Same8baseline/server87 preserved,16/72/14hashes match. Both constructors1/1/0/no frame/all4acceptance false. |
| Original manager properties query returns error 144 | `.cache/large/bootstrap-v54-resolver-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-resolver-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same2ef48088/recovered1303754+1303769/prefix/data/jobs/72bridgefiles; no reset/adoption. CurrentSB2055707/start3622759/NSpid18246/version374(observed) scope9: actual rbs_pid18246/positive propertiesForPid:→AppSrv samePID/pidrequest→validated712→Mach resize then receive0/64byte serialized error144+52byteauditPID18215/version363→pipe0/interface144/service144/nullreply→rawproperties0/rawresolver0→retainednil/cancel/reject. Fresh liveoriginalparent2055574/start3620728/NSpid18215 matches reply sender. Static libxpc144 names entitlement rejection only; actualkey/check/handler/backend unknown, no NSError/domain inference.53/13 mappedguards incl AppSrvSHA/caller48bytes;235noskiptests/21focused.41complete36sitechains19current/22other18252/version373; partialretained42sixsites,2048cap/1021eventdrops/no bytedrops; counters62begun/closed/allchildframesempty/58pendingnoncheckin/fiveoverwrites. Controller path miss/guard refusal/correction preserved; no second replay.2048/360records/detaches0/267.405s/251.972s. Driver559.035/outer559.386/master559.687/unload20.417 all0;4SIGKILL/Qt-15/SB133BB134cleanup-only/3removeENOENT. Finalexact9baseline/noownedruntime/debugger/bridge/extramanager;16/72/14hashes+inodesmatch. Fiveemptyframes450/raw450.271;all4false. |
| Original RunningBoard cache miss and nil retained resolver handle | `.cache/large/bootstrap-v54-lower-method-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-lower-method-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same2ef48088/recovered1303754+1303769/v54prefix/data/jobs/72bridge; no reset/adoption. ActualcurrentSB1677913/start3393648/NSpid10873/version246(observed) scope9: guarded lowerentry→cache0→nonnullreceiver _resolveProcessWithIdentifier:auditToken:properties: with sameid/audit/recordedexactR8frame-e0→retainedhandleR14/identityreceiverRDI0/outprops8bytes0→retainedidentity0/takennilbranch53ecd/lowerR15zero/outerzero/cancel/reject. RawresolverRAXbefore retain unmeasured, no nonnullidentityfailure/backendcause.13complete26sitechains3current/10other10878/version244; scope14 partialatresolve with1outer/1method/1lowerpending/1lowerframe/1checkin/14pendingnoncheckin contexts.41/13guards,436/48records,nobudget/capdrops,detaches0/227.757s/190.113s.232noskiptests/18focused onfinalhashes inclreal41site signal/trap/fault/detach. Driver411.323/outer411.613/master411.914/unload20.351 all0;4SIGKILL/Qt-15/SB133BB134cleanup-only/3removeENOENT. Finalexact9baseline/noownedruntime/debugger/bridge/extramanager;16/72/14hashes+inodes match. Fouremptyframes300/raw300.229/full304.045; all4false. Capture0d72f38a/549payloads. |
| Original RunningBoard identifier succeeds before lower lookup nil | `.cache/large/bootstrap-v54-method-implementation-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-method-implementation-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Combined recovery/original capture 2c680d90/563 payloads. Same2ef48088/v54prefix/overlay/data/UUID/7jobs/72bridge. Intentional namespace reset3912→4323 clears old helpers; exact stale PID marker preserved after initial pre-server failure, one unchanged startup retry0/1.792s. New server1303754/start3193483/host1303769/start3193486; public self/audit/proc22 and context calls0, no high-PID fix. Actual SB1304261/start3214057/NSpid93 tokenversion115 observed-only matches scope10. Guarded processForAuditToken entry→identifierWithPid: EDX93/non-null identifier→same-receiver lower selector/id/object/flag1→commonR14nil→outerzero/cancel/reject.48 complete19-sitechains22current/26other99/version116; scope49 unfinished with1outer/1method/1check-in pending.34/13 mapped guards,1147/276 records,no event/byte drops,detaches0/310.277s/263.557s. Driver572.034/outer572.432/master572.734/unload20.418 exits0;4SIGKILL/Qt-15/SB133+BB134 cleanup-only;3remove1/ENOENT explicit. Final nine-process newbaseline/no owned live runtime/debugger/bridge/extra manager;16/72/14 hashes/inodes match. Same229/no-skip suite+15focused controls. Five emptyframes450s; lower cache/resolver/identity cause unmeasured,all4checksfalse. |
| Earlier public high-PID caller context failure and method observer preparation | `.cache/large/bootstrap-v54-context-identity-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-context-identity-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Frozen31payload diagnostic86d52efd/binc3b5261e, one ownerv54commandexit1/0.961s: actualself102541/TASK_AUDIT_TOKEN0/count8/PID102541/version1409/proc13=64errno0/PID102541 matchLinux1053265/start3081508/NSpid102541. taskbootstrap4=0/right1799; genuineMIG418+bootstrap_parent1105errno0/nulloutputs, managerqueries skipped, rightreleases0. No servingbranch/OOM/originalRBSnilcause inferred. Same16/72hashes/baseline95/110; existing996653/1009419/1009420survivors unchanged,helpercleanupfalse/noApple/debugger/liveprobe. Sixmethodsites preparedoffline only,229tests/no skips62.726s/15focused controls incl34sitesignal/trap/fault fixture. StartupCLONE_NEWPID means samecontainernewserver resetsinnerPID; transitionunresolved/no shutdown/restart/adoption ororiginalreplay. All4runtimeacceptancefalse. |
| Earlier original RunningBoard process lookup returns nil | `.cache/large/bootstrap-v54-process-result-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-process-result-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Originalpeer996907/start2909555 scope10 actualblockpeer140519232524176 dispatches processForAuditToken: to nonnullreceiver130369743529120 with opaqueobject140518695677120. Actualgetterframe32token equalsfreshreceivedSB91012/version1055; namespacePIDcorrelationonly, no self/taskaudit query. RawRAX0/retainedR12=0/actualzero3f81c→cancel/reject.64complete14sitechains:30currentSB996903/start2909552,34other91018/version1057. Dynamicreceiverclass/IMP/internalcauseunknown.28peer+13clientmappedguards validate.1207peer/396clientrecords,33clientcycles0;70begun/closed,6capsuppressions/unselectedcounters,onependingoverwrite/70pendingcontexts/noopen/budgetdrops explicit. Detach0/350.252s/299.792s; hostreadonlyverificationIO resolvesnaturally. Primary568.460s/outer568.904s/master569.206s exit0; unload0/0.344s pluserror1105,7exactSIGKILL,SB/BBraw9/Qt-15.16/72hashesmatch; baseline95/110 untraced/nooriginal/debugger. Helperclosurefalse:3remove3/context1105,3exactSIGTERM→respawn,verifiedmanagerbsexec1; finalmanager996653+indigo1009419+iosurface1009420/all3labelsunremoved. No neworiginaluntilcleanup.227tests/no skips64.696s+13focusedcontrols. Fiveemptyframes450s; all4acceptancefalse. |
| Original RunningBoard callback cancellation caller | `.cache/large/bootstrap-v54-cancel-caller-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-cancel-caller-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Originalpeer805249/start2787387 worker809626 scope9 cancels actualcallbackpeer140533241543520 afterauthenticatedSBcheck-in/AL1. ActualdirectreturnPC maps originalRunningBoard listenerblock_invoke_2 VM3f86d+793; fiveactualRBP links reach enclosinghandler. Sixactual48bytecallerwindows matchimmutableSHA/fileoffsets, savedmapping scope/no freshperframefdguard.55complete9sitechains/55samecaller/enclosingframe:26currentSB805245/start2787383/audit80074/version926,29other80081/version927; versionsobservedonly. Allbyte1/reason xpc_connection_cancel()/reject102ae/common1008a. Actualprecedingresult/branch/backendunknown.23peer+13clientmappedguards validate.746peer/312clientrecords,26clientcycles0;55begun/closed/noopenscopes/nodrops,onependingoverwrite/55pendingnoncheckincontexts explicit. Qualifieddetach0/289.498s/245.304s. Primarydriver0/567.127s/outer567.527s/master0/567.828s,unload0/20.478s+4SIGKILL,Qt-15,SB133/BB134postunloadonly. Finalonly95/110,16/72hashesmatch.225tests/no skips63.517s+11focusedcontrols. Fiveemptyframes through450s; all4acceptancefalse. |
| Original RunningBoard application listener peer rejection | `.cache/large/bootstrap-v54-listener-callback-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-listener-callback-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Original peer658377/start2673775 worker663381 scope12 actual authenticated check-in/requirementAL1, callback with listener140233776591712/newpeer140234313455504, actual postcallbackbyte[peer+0x60]=1, terminatedcopiedreason xpc_connection_cancel(), rejection102ae/common1008a.64complete eight-site chains:30currentSB658373/start2673771/audit67260/version800,34other67267/version798; versionsobservedonly. Cancellationcaller/condition/backendunknown.22peer+13clientmappedguards validate.831peer/408clientrecords,34clientcycles0;72begun/closed,8cap suppressions/unmatched counters,73pendingnoncheckincontexts/noopenscopes/nobudgetdrops explicit. Qualifieddetach0/424.777s/370.892s; prioractualmainwaits unchanged. Primarydriver0/724.858s/outerwrapper725.153s/master0/725.454s,unload0/21.555s+4SIGKILL,Qt-15,SB133/BB134post-unloadonly. Finalonly95/110,16/72hashesmatch.223tests/no skips61.223s+9focusedcontrols. Sixemptyframes through600s; all4acceptancefalse. |
| Original RunningBoard authenticated check-in receipt and peer requirement | `.cache/large/bootstrap-v54-authenticated-checkin-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-checkin-handler-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Original peer529322/start2552947 worker534035 scope12 receives actual52-byte ID0x77303074/two-descriptor check-in; returned120-byte extent contains complete declared68-byte trailer, captured52-byte audit prefix and fresh bounded32-byte getter token. AuditPID53133 matches current original SpringBoard529319/start2552944; version669 observed/unqueried. Original requirementAL1 thencommon1008a.64retained complete scopes:30current-client53133/version669,34other53139/version667; no application callback acceptance/handshake inference.17peer+13clientmappedguards validate.613peer/468clientrecords,39clientlookup/sendcycles0;82begun/81closed,18scope-limit suppressions/onebeyond-capopen and pending non-check-in contexts explicit. Nobudgetdrops. Qualifieddetach0/375.917s/323.363s; selectedmain peerCFRunLoopreceive/clientRBS_connectionownershipwait. Driver0/719.417s/master0/720.105s,unload0/20.718s+4SIGKILL,Qt-15,SB133/BB134post-unloadonly. Finalonly95/110,16/72hashesmatch.221tests/no skips63.890s+7focusedcontrols. Sixemptyframes through600s; all4acceptancefalse. |
| Original RunningBoard listener activation and channel setup | `.cache/large/bootstrap-v54-peer-channel-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-peer-channel-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Original peer394958/start2373937 internalactivation com.apple.runningboard+resource_notify type6/handle0/flags0/routine0x325, requests144/160/replies72, Mach/pipe/error/interface/final0, copiedreceive18951/14339. Exact RunningBoardobject140487288704864/channel140487288705136 subsequentlyconnectsreceive/send18951.12peer+13clientmappedguards validate.220peerrecords=100creates/100connects/2activationchains;552clientrecords=46lookup/sendcycles0. No budget drops/open scopes;3125unselectedMachresults,1491unscopedcalls/interface,1unassociatedconnect explicit. Peer[38628]names only, no authenticated message receipt/currentrightownership/globalportidentity/backend cause. Peer/clientqualifieddetach0/424.309s/369.782s; actualmainCFRunLoopreceive/clientRBS_connectionownershipwait. Driver0/733.767s/master0/734.435s,unload0/20.724s+4SIGKILL,Qt-15,SB133/BB134cleanup-eraonly. Finalonly95/110host/server,16/72hashesmatch.219tests/no skips61.437s+5focused controls pass. Sixemptyframes over600s; all4acceptancefalse. |
| Original modern RunningBoard lookup and client send | `.cache/large/bootstrap-v54-modern-bootstrap-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-modern-bootstrap-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/prefix/data/jobs/72bridge. Original SpringBoard277640/start2176519 worker281660 modernlookup com.apple.runningboard type7/zerohandles/flags8, routine0x324, actual172-byte request/116-byte reply, pipe/error/interface/public0, extracted/output local13315; following52-byte complex XPC check-in send to same task-local name returns0.53cycles/636records,13mapped guards validate. Reply auditPID24507 matches captured parent namespacePID; no independent task auditversion query. Peer277645/start2176525 alive9threads but0selectedservice records;1543other-name lookups/1665unscopedinterfacecalls/3450unselectedreceives explicit. No actual listener registration/receipt/globalportidentity/backend cause. Qualifiedpeer/clientdetach0/428.935s/387.022s; actualmain peerCFRunLoopMachreceive and clientRBS_connection/dispatchownership. Driver0/722.125s/master0/722.771s, unload0/20.590s+4SIGKILL,Qt-15,SB133/BB134postunloadonly. Initial extra hostlaunchd277379 settles absent without signal; final only95/110,16/72hashesmatch.217tests/no skips,3focused controls+oldscoped regressions pass. Sixemptyframes over600s; fullsnapshot602.788s; all4acceptancefalse. |
| Original RunningBoard XPC handshake interrupted with live peer | `.cache/large/bootstrap-v54-rbs-connection-interrupted-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-v54-rbs-connection-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Same accepted2ef48088/v54prefix/data/jobs/72bridge. Original SpringBoard62059/start1941599 worker66243 helperAL1→XPCcreate com.apple.runningboard returns140330933439712→handshake; eventworker66320 receives genuine mapped XPC_ERROR_CONNECTION_INTERRUPTED on same RBSconn105553183211840/state1→NULLresponse/opaqueerror105553117294928.57cycles/342sites,38mapped guards+singleton validate, no disconnect/fallback/fault observed. Original peer62062/start1941603 aliveS/9threads; launchd DarwinPID10585 in user/1000/running,3configured MachServices,stdio/devnull. Actual registration/lookup/request receipt/Macherror/backend and queueowner unproved. Qualified detach0/369.460s, driver0/708.555s/master0/709.258s, unload0/20.402s+4SIGKILL,Qt-15; SB133/BB134 after unload only, bothS/raw0 at600s. Final inventory clean except exact95/110 baselines;16/72hashes match. Fresh focused1/1/1.079s; same-source214suite/skipresolution retained. No frame600s; all4acceptance false. |
| Original SpringBoard Sandbox query succeeds; connection acquisition remains | `.cache/large/bootstrap-v54-original-sandbox-success-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-sandbox-v54-replay-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | New owned v54 prefix adopts accepted kernel2ef48088, preserving v53 prefix/v42data/UUID/numeric jobs/72bridge bytes. Original SpringBoard8760 worker44551 selfPID110/mach-lookup/filter0x40000002/com.apple.runningboard returns mapped syscall381 raw0, public/RBS0+errno0, helperAL1 on same state1 connection; one scope,23sites,11mapped guards. Qualified observer0/332.616s detaches; actual selected main waits FBSystemShellInitialize→RBSAssertion→RBSConnection _connection0x43548→dispatch ownership/kevent_id/semaphore. No failing backend inferred. Attempt1 prelaunch Qt mode failure, unattached discovery expiry and later canceled unattached discovery/600s extension race retained. Driver0/722.608s, master1(discovery expiry), unload0/21.164s+4SIGKILL, Qt-15, final inventory clean, server95/host110 preserved;16/72hashes match.214tests green with1skip, exact skipped timer separately passes; fresh scoped2/2. No frame600s; all four acceptance checks false. |
| Original SpringBoard RunningBoard Sandbox syscall boundary | `.cache/large/bootstrap-v53-rbs-sandbox-check-capture-v1/snapshot.json`, `.cache/evidence/bootstrap-rbs-sandbox-check-v53-20261020-r1/measured-summary.json`, [bootstrap progress](bootstrap-progress.md) | Independently reviewed frozen212-payload capture `0d208403` preserves one fresh unchanged-provider replay. Original SpringBoard600539/start1173120 validates11 mapped sites with no arm/capture errors. Worker608520 target records607-618 capture sandbox_check PID88309/mach-lookup/filter0x40000002/com.apple.runningboard, identical Sandbox/call2/header/type6/flags1 at exact installed provider, syscall381 raw-78 and public/RBS-1 with same GSerrno78. Raw-return errno0 precedes the genuine error conversion. HelperAL0 and sameconnection105553136173216 directdisconnect callerRBS0x21be7 precede actualstate1→3. Kernel owns a real policy-query backend; no placeholder is accepted. QualifiedSIGINT detach; observer0/328.601s/attached203.570s, driver0/416.205s/master0/418.284s, unregister0/unload0/20.892s. Four exactSIGKILL; Qt-15/removalsENOENT; final inventory clean except same server54/host69,16/72hashes match.210tests pass/no skips52.880s. Full759 records include unrelated queries and timing overhead; full raw capture preserved. No frame300s; no Simulator gate, metric or acceptance advance. |
| Original display cfprefsd activates its listener and returns a complete preferences reply; lsd consumption remains unmeasured | `.cache/evidence/display-listener-reply-20261029-r1/report.md`, `.cache/evidence/coordinator-display-listener-integration-20261029-r1/verification.json`, [display progress](native-display-progress.md) | Original cfprefsd2340/birth704057 executes listener activation operation6/result0/port10243. The request peer's parent joins that listener and its receive port6915. All3404 inline request-body bytes match exactly one daemon receive; all1404 reply-body bytes match exactly one lsd receive. Both full Mach extents have zero OOL descriptors. Peer connection and reply-right6407 join request to reply. Client serialization precedes final send-port installation, so it is not a final Mach send-trap header capture. Lsd2253/birth688800 returns an authenticated OS_xpc_dictionary. Shared-memory references are serialized, but their contents and later consumption remain unmeasured; per-thread birth ticks were not sampled.101 pre-capture checks pass on577 frozen files. Whole-controller observation_qualified stays false. Scoped cleanup precedes daemon SIGTERM/exit0 and lsd SIGKILL. Independent accepted supervisor2577/server2585/birth719913 owner/Mach/bridge/input checks pass with ten providers/687 assets and quiet census. Next follows dictionary/shared-memory consumption through registration. No ledger or GUI clear. |
| Original lsd system-container IPC on bootstrap | `.cache/evidence/bootstrap-container-manager-startup-20261027-r1/measurement-summary.json`, [bootstrap progress](bootstrap-progress.md) | Authenticated original system manager consumes the exact request queue and replies with com.apple.lsd system-container path; 4072 sampled payload bytes match and Mach return0 precedes cleanup by179.031seconds. Check-in register/API pointer remain unsampled. Later lsd call38, agent exec/check-in, user-container reply and registration remain unproved. Accepted85fc6aad/r45/v83 restoration and historical954-test suite pass; recovery11 focused tests pass on unchanged observer bytes. No ledger or GUI clear. |
| Original lsd user-container path exchange on the bootstrap receiving candidate | `.cache/evidence/bootstrap-lsd-user-manager-20261026-r52/report.md`, `.cache/evidence/bootstrap-lsd-registration-20261026-r53/report.md`, [bootstrap progress](bootstrap-progress.md) | Frozen receiver `8388ea94` and the image's genuine user-manager job produce endpoint success 0, a path-bearing manager reply and a nonnull internal lazy-load return inside userContainerURL. Independent review leaves the external API caller return uncaptured. NULL token is tolerated and directory creation succeeds. R53 measures the registration failure's full chain across three closed windows: _LSFindOrRegisterBundleNode returns -50 for the actual MobileCoreTypes.bundle node after its NSURLVolumeURLKey/options1 lookup issues one actual `getattrlistat` (dirfd-2, common mask 0xd01f9e0d, volume 0, count 5, options 0x25, capacity 930) that the installed provider `c0639e7f` rejects at its common-mask check (allowed 0x4010) returning raw -22; buffers stay zero, original conversion reads Cocoa256/underlying POSIX22 to -50, then lsd continues through getEXEnumeratorClass into ExtensionKit. The producer is measured and handed to kernel compatibility for a truthful common-attributes backend; no kernel/staging repair is made in r53 and no authored input defect is established. Incoming-manager receive is not captured. R52's final lsd Linux wait is SIGKILL after unload, sender unknown; no orderly lifecycle or GUI acceptance. All three r52 and all three r53 slots are closed with clean observer detach and empty explicit cleanup lists. The post-run suite passes 874 tests with stable frozen sources. Accepted composition `85fc6aad` on bootstrap-r45-prefix and the real bridge are restored; candidate prefix retained stopped. |
| Original CSI consumes zero FSID; authored getfsstat interposition reaches its real lower route | `.cache/evidence/native-filesystem-identity-20261029-r1/report.md`, `.cache/evidence/coordinator-filesystem-identity-implementation-review-20261029-r1/report.md`, `.cache/evidence/bootstrap-stat-device-route-20261029-r1/report.md`, `.cache/evidence/bootstrap-filesystem-interposition-20261029-r1/report.md`, [bootstrap progress](bootstrap-progress.md) | Real descriptor retention/reuse is sampled in two disposable runs, with bounded lifetime/source-build limits. New original lsd3956567 executes six authored wrapper/public/syscall347/private entry-return chains with identical arguments and results. Row40/fd14/device126 still consumes zero FSID and VolumeID remains null, registration-10813. Host fixture covers21 names; direct private bypass and extended-stat/original alias coverage remain explicit limits.74 capture qualification and17 focused tests pass. Broad discovery times out124; three narrowed shared signal assertions fail. Independent accepted3956805/birth6023796 restores and injected staging is removed. No shared identity backend or green current-suite/GUI claim. Next measures the original stat/extended-stat source of this URL st_dev. Fresh selected-URL observation reaches getattrlist and successful Linux statx/fstatfs, with188-byte common attributes excluding DEVID. Device89 is an independent fd observation; statx output and Darwin stat/st_dev remain unobserved. No filtered stat dispatch hits the staged path-to-adapter interval; earlier/private/other-thread calls remain outside coverage. The zero-FSID row match is byte equality only.25 qualification checks and independent accepted1094/birth186051 owner/Mach/bridge/72-asset restoration pass; protected connections88/89 remain unchanged. No new backend, ledger or GUI clear. Separate kernel v54 diagnostic implements an FD registry/RPC; two component starts and mapped fstat share ID1, while public stat bypasses with Linux139 and mixed enumeration fails-45.49 affected and10 FUSE-registry tests pass within their scopes. Its call86 conflicts with recipient main_image_commit86; host/private coverage and complete enumeration remain blocked. All19 returned sources/782 snapshot files verify, but qualified_for_receiving=false. Original lsd only completes initial Mach setup before a21.339-second timeout. Byte/lifetime restoration returns kernel stopped; initial timestamp restoration is unproved. Preserve this diagnostic; do not install into bootstrap. |
| Auxiliary parent executes its real entry and activates its event queue; fresh lsd caller return remains unmeasured | `.cache/evidence/native-parent-entry-readiness-20261029-r1/report.md`, `.cache/evidence/coordinator-native-parent-entry-integration-20261029-r1/verification.json`, [auxiliary progress](native-kernel-aux-progress.md) | Original launchd_sim94/birth646296 executes its authenticated real program entry49.680seconds after watcher readiness, then calls and returns from dispatch_activate on its event queue at50.686/50.692seconds. Raw RAX7 is a void-return register, not status; external publication and dispatch_main callee execution remain unproved. Public launch_sim_spawn reports0/child42. Fresh lsd187/birth671332 arms userContainerURL but records zero executed events in6.304seconds; the existing completion validator refuses unfinished registration. Historical userContainerURL execution remains separate.136 qualification checks pass on1099 frozen files. Initial cleanup and restoration refusals stay retained; final independent provider/device/exposure/account equality passes after recovery and aux stops with exit137. Next follows fresh lsd's actual operation through the existing continuation. Full current-suite failures remain open; no ledger or GUI clear. |
| Auxiliary original lsd main entry executes; user-container return remains unmeasured, 2026-10-29 | `.cache/evidence/native-lsd-current-operation-20261029-r2/report.md`, `.cache/evidence/native-lsd-current-operation-20261029-r3/report.md`, [auxiliary progress](native-kernel-aux-progress.md) | Committed 9447833 retains authenticated attachment with zero executed events and a pread64 sample, without a read return or atomic fd lineage. Warm replay 3f53b82 executes original lsd 164/birth2246020 LC_MAIN at 0x100000718. Five tasks sample recvmsg and one epoll_wait; incomplete stacks do not identify the original caller or a backend failure. Fresh userContainerURL request/reply, external return, volume receiving and registration completion remain unmeasured. Each result verifies 594 frozen files and six returned hashes; unchanged retry passes 137 focused tests. Failed qualifications, namespace warning and missing worker births remain limits; no broad discovery or full-suite pass. Independent provider/device/exposure/account restoration passes and auxiliary ends stopped, exit 137; full mutable-prefix equality is not claimed. Next receive-owner r4 measures the actual caller and user-container request/return. No numerical blocker or acceptance clear. |
| Kernel authored public filesystem table and packed FSID pass; original parent waits without observed lsd, 2026-10-29 | `.cache/evidence/filesystem-identity-recipient-route-20261029-r2/report.md`, `.cache/evidence/filesystem-identity-recipient-route-20261029-r2/finalization.json`, [filesystem identity progress](filesystem-identity-progress.md) | Committed 642f8e1 executes 46 public table rows and a packed 12-byte FSID [1,91493] agreeing with the registry for an authored runtime-mount URL. Candidate 8f06def6 stays receiving-unqualified, with no handoff to another owner. Final original launchd_sim 65/start2222215 completes check-in; helper exits1 after 121.442seconds. Twelve samples show main 65 in rt_sigsuspend, workers 81/87 in recvmsg, worker 82 running and worker 88 in rt_sigsuspend. No lsd child, selected-URL request or original CSI selection/VolumeID/FSNode receiving is observed; initialization caller and pending operation remain unmeasured. Earlier SIGILL, path/setup and broad-route failures remain separate history. Host stat-family results remain raw 156 and legacy statfs ENOENT 2; private/extended dispatch, other attachments and surviving clients across real restart remain unqualified. All 933 frozen files and eight returned hashes verify. 56 focused executions pass with 14 lifecycle skips; full discovery is interrupted after 1039.778seconds, exit -15, and separate discovery reproduces three signal-observer failures in four tests. No green full suite. Independent provider/dependency restoration passes and kernel ends stopped; initial timestamp gap and reused-verifier label correction remain limits. Next parent-operation r3 measures initialization/request completion before original same-URL receiving. No numerical blocker or acceptance clear. |
| Original display lsd directory enumeration returns nil and preserves its error after logging, 2026-10-29 | `.cache/evidence/display-preferences-core-services-20261029-r2/report.md`, `directory-failure-join.json` and `lifecycle-summary.json`, [display progress](native-display-progress.md) | Committed 8c546ec preserves 6370606's nine current shared-memory entries and generation10. A qualified128-frame walk finds CoreServices at frame37; actual RAX0xe0a306393565d33e after __os_log_error_impl at+0x1cb05d is a void logging return, not status. Original lsd6211/birth2261796 returns nil/error137321822316128 from contentsOfDirectoryAtURL:includingPropertiesForKeys:options:error: at+0x170149. After preferences lookup during error formatting, the helper return into+0x1701bf retains nil and exactly that error on the same main-thread birth. URL text, NSError domain/code, lower producer and next registration request/result remain unknown; no preferences application is proved. Hold enumeration as a possible duplicate of earlier bootstrap Cocoa256/POSIX45 scopes, without a measured identity join or new count.109 normal staged checks pass, separately from105 checks before each capture and29 affected checks; both587-file generations verify. Controllers finish with failure null and observation_qualified false; cleanup signals are not natural exits. Staging reverses; backend logs truncate at128MiB. Historical bridge39733 loss has unknown cause. Replacement2975466 and server reconnection retain intermediate failures; final independent restoration passes supervisor6505/birth2292142, server6513/birth2292152, ten providers,687 assets, Mach/input/bridge and quiet census. Metrics28b91d3 holds this scope after e20fa78's auxiliary refresh. Next live evidence is display-directory-error-producer-20261029-r3; no full-suite, numerical or acceptance clear. |
| Original kernel-owned launchd_sim has five sampled threads and successful semaphore RPCs; bootstrap request and callback remain unidentified, 2026-10-29 | `.cache/evidence/filesystem-identity-parent-operation-20261029-r3/report.md`, `.cache/evidence/filesystem-identity-parent-operation-20261029-r3/finalization.json`, [filesystem identity progress](filesystem-identity-progress.md) | Committed5dd7873 reuses frozen8f06def6/fir5p. The authored46-row component passes with packed FSID [1,3460063467] in the new epoch; receiving and stat/private/extended exclusions remain. Original launchd_sim87/start2291707 checks in; helper exits1 after122.150933seconds without an observed lsd child. Two qualified observer attempts include a timeout, then successful capture/detach of five threads. Main's sampled dispatch/pthread teardown path and successful event-manager semaphore signal/wait RPCs identify neither the pending bootstrap envelope/destination nor original callback entry/return; no backend failure or framework initialization hang is diagnosed. Timed attachment is not an authenticated bootstrap receipt. Parent identity authenticates, but mapped-provider frame names use nearest frozen-input symbols; the mapped hash read fails ENOENT and mapped-provider-hashes.json is empty. Namespace warning and unreliable automatic unwinding remain limits.10 normal staged checks pass; report records8 runner and2 final observer checks and compilation. No full discovery repeats; earlier suite failures remain. Independent restoration while stopped verifies ten provider hashes/modes/owners and accepted marker, with added dependency absent; kernel ends stopped. Historical timestamp gap remains. Candidate stays receiving-unqualified and original same-URL CSI/VolumeID/FSNode receiving stays unmeasured. Next live evidence is filesystem-identity-bootstrap-request-20261029-r4. The metrics child independently refreshes this committed scope; counts74/63/11 and all four acceptance checks false remain unchanged. |
| Auxiliary original libxpc caller and transport return measured | [Auxiliary report](../.cache/evidence/native-lsd-receive-owner-20261029-r5/report.md), [progress](native-kernel-aux-progress.md) | Committed `6a66dd6` proves the original libxpc call, two joined transport exchanges and actual caller return 0 in each of two qualified runs; 86 staged checks pass separately from final 140-check qualification. userContainerURL and volume receiving remain unreached in this round; failed generations/restoration scopes stay in the report, and live continuation is `.cache/evidence/native-user-container-continuation-20261029-r6/`. |
| Display installed FULLPATH option rejection and next container return measured | [Display report](../.cache/evidence/display-getattrlist-backend-20261029-r4/report.md), [progress](native-display-progress.md) | Committed `80ebb11` measures local rejection of options 0x29's FSOPT_PACK_INVAL_ATTRS bit 0x8 before metadata/copyout, unchanged 1084-byte output and subsequent nonnull systemContainerURL; 113 staged checks pass separately from 109 pre-attach checks. Registration return remains unmeasured; failed/restoration evidence stays linked in the report and live continuation is `.cache/evidence/display-database-bootstrap-20261029-r5/`. |
| Kernel helper lookup enqueued on host launchd receiver; dequeue unobserved | [Kernel report](../.cache/evidence/filesystem-identity-lookup-receiver-20261029-r6/report.md), [finalization](../.cache/evidence/filesystem-identity-lookup-receiver-20261029-r6/finalization.json), [prior scope](../.cache/evidence/filesystem-identity-helper-first-send-20261029-r5/report.md) | Committed `b9ab82e` authenticates fresh helper-local 2307 to host launchd receive 6663, exact helper/server bodies and enqueue 0/msgcount 1 without final copy-out; 17 pre-capture checks and 12 normal staged checks pass separately, with two independent stopped restorations. Handler, spawn 704, lsd and filesystem receiving remain unqualified; candidate 8f06def6 exclusions, retained minus 13 enumeration without fresh proof and historical failed/missing-output/restoration limits persist, while live `.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/` measures receive-set membership and dequeue. |
| Packed-layout implementation queued separately from live receiver measurement | [Measured demand](../.cache/evidence/display-getattrlist-backend-20261029-r4/report.md), [packing contract](kernel-fullpath-pack-inval-contract-20261029.md) | Receiver dequeue remains the immediate live kernel measurement; separate FULLPATH+RETURNED_ATTRS+FSOPT_PACK_INVAL_ATTRS implementation is queued against read-only contract `30ae81a`, with partial-data acceptance and exact relink provenance still unproved. Accepting or stripping bit 0x8 alone cannot prove packed-layout support; installed-provider and receiving qualification remain pending. |
| Display packed-attribute rejection counted | [Current blocker index](metrics/current-blockers.md), [counting rationale](metrics/blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29) | The authenticated local options rejection establishes one distinct obstacle on October29, yielding75 new/63 cleared/12 remaining. Earlier unjoined enumeration scopes stay held without duplicate counts; no additional clear or GUI acceptance follows. |
| Display container object release and false defaults result measured | [Display report](../.cache/evidence/display-database-bootstrap-20261029-r5/report.md), [coordination note](coordination-2026-10-29.md#display-defaults-result-and-kernel-receive-observation-checkpoints) | Committed `2166b3e` joins the exact systemContainerURL object to objc_release and measures isLightweightSystemServer returning AL 0; full RAX is not an object or status, and unchanged errno 0 is not an API error result. No textual URL or registration return is captured, helper exit 1 is not API status, and the predecessor output-directory reuse limitation remains recorded. |
| Kernel receive-set membership and zero-size receive observation checkpoint | [Kernel report](../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/report.md), [finalization](../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/finalization.json) | Committed `bc7f30d` authenticates membership and executed add returning 0, then an actual zero-size receive selecting the pending queue with MACH_RCV_TOO_LARGE requiring 188 bytes and leaving the same message queued. These captures are observation checkpoints without original process advancement or blocker clears; delivery, handler execution, lsd advancement and a backend diagnosis remain unproved. |
| Auxiliary next libxpc pairs measured; user-container and volume results remain unmeasured | [Report](../.cache/evidence/native-user-container-continuation-20261029-r6/report.md), [verification](../.cache/evidence/native-user-container-continuation-20261029-r6/final-verification.json), [diagnosticd join](../.cache/evidence/native-user-container-continuation-20261029-r6/diagnosticd-join.json), [coordination](coordination-2026-10-29.md#auxiliary-next-libxpc-pairs-and-committed-tree-reconciliations) | Committed `1f1ed47` measures 36 next libxpc pairs, including the exact 172-byte diagnosticd request and 108-byte declared response with transport/caller return 0 but undecoded service status; 141 qualification checks differ from 87 staged checks. Three original attempts plus one preparation refusal and independent stopped restoration limits remain recorded; no userContainerURL/volume result or backend diagnosis follows, and metrics `2cbf0e3` retains 75 new, 63 cleared, 12 remaining and GUI 0/4. |
| Kernel public demand event and job-start callback measured | [Report](../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/report.md), [finalization](../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/finalization.json), [coordination](coordination-2026-10-29.md#host-demand-callback-and-synchronous-database-bootstrap-checkpoints) | Committed `4a574b2` authenticates the internal zero-size receive caller and public demand event, successful port attributes with msgcount 1, job start and the void callback return. Demand-child identity/outcome and a consuming receive remain unmeasured, with no original advancement or backend error established; the server's 57.723-second event ceiling is distinct from the 143.258-second host interval. |
| Display user-container path and synchronous database bootstrap measured | [Report](../.cache/evidence/display-false-branch-database-20261029-r6/report.md), [coordination](coordination-2026-10-29.md#host-demand-callback-and-synchronous-database-bootstrap-checkpoints) | Committed `5b55edc` joins actual userContainerURL/path/object release and database context through the synchronous bootstrap callback, whose output changes from 00 to 01; asynchronous completion remains unmeasured. Actual registration Boolean 0, Cocoa4097 mapdb failure and the INVALID proxy remain distinct from helper exit 1, with no successful registration or GUI acceptance. |
| Auxiliary system-container path, copy and URL initializer return measured | [Report](../.cache/evidence/native-container-system-path-20261029-r7/report.md), [verification](../.cache/evidence/native-container-system-path-20261029-r7/final-verification.json), [coordination](coordination-2026-10-29.md#auxiliary-system-path-return-and-corrected-display-reconciliation) | Committed `27cbbf2` measures the actual 167-byte system-container path, exact copy and nonnull URL initializer return; the next consumer and userContainerURL remain unmeasured, with 143 final qualification checks distinct from 89 staged checks. Three attempts retain the second failed clean detach, three frozen 594-file source generations exclude incidental Python caches, and independent stopped restoration passes; metrics `55bda1e` includes display `5b55edc` with Cocoa4097 held and counts 75/63/12 and GUI 0/4 unchanged, while the auxiliary refresh remains active. |
| Kernel per-user demand children exit before intended host launchd exec | [Report](../.cache/evidence/filesystem-identity-demand-child-20261029-r9/report.md), [finalization](../.cache/evidence/filesystem-identity-demand-child-20261029-r9/finalization.json), [coordination](coordination-2026-10-29.md#per-user-demand-child-exit-and-auxiliary-tree-checkpoint) | Committed `f24bb3d` authenticates ten UID 1000 per-user demand children exiting 3 on the failed account-lookup branch before exec. The actual getpwuid call/result, backing lookup and consuming receive remain unmeasured; r9 counting awaits the tree refresh, with no original advance or repair established. |
| Display asynchronous enumeration returns false and worker finishes with incomplete seeding | [Report](../.cache/evidence/display-async-seeding-mapdb-20261029-r7/report.md), [returned hashes](../.cache/evidence/display-async-seeding-mapdb-20261029-r7/returned-hashes.json), [coordination](coordination-2026-10-29.md#asynchronous-seeding-return-and-kernel-metrics-checkpoint) | Committed `ce6e239` measures actual worker enumeration returning Boolean 0, consumed as setSeedingComplete:NO before the worker returns; the callback's nil error does not establish success. The lower cause, mapdb namespace and causal join remain unmeasured; kernel metrics `093685a` integrates `f24bb3d` with zero new/zero cleared and the backing account cause held, preserving 75/63/12 and GUI 0/4 while full committed-result coverage awaits the active display refresh. |
| Kernel actual UID 1000 guest account lookup returns null before exec | [Report](../.cache/evidence/filesystem-identity-account-lookup-20261029-r10/report.md), [finalization](../.cache/evidence/filesystem-identity-account-lookup-20261029-r10/finalization.json), [coordination](coordination-2026-10-29.md#guest-account-lookup-and-auxiliary-url-operation-checkpoints) | Committed `f5aafb8` joins actual getpwuid(1000) NULL to successful guest master.passwd open/FD identity, two UID 0 parser misses, EOF and exit 3 before exec. No repair, exec or receiving advance follows in that scope; authorized provisioning replay is pending, and coordination retains distinct namespaces, discovery/query limits, separate qualification/staged checks and both restoration outcomes. |
| Auxiliary URL consumer, append and directory operation return measured | [Report](../.cache/evidence/native-url-consumer-continuation-20261029-r8/report.md), [verification](../.cache/evidence/native-url-consumer-continuation-20261029-r8/final-verification.json), [coordination](coordination-2026-10-29.md#guest-account-lookup-and-auxiliary-url-operation-checkpoints) | Committed `9447687` measures exact URL consumption, append and directory creation returning Boolean 1 in two attempts; the corrected outer caller remains unmeasured after three attempts. Qualification, frozen-source, hashing and independent restoration limits remain in coordination; metrics `8442571` retain prior-result counts 75/63/12 and GUI 0/4 while the kernel Opus refresh is active and auxiliary reconciliation is queued. |
| Kernel provisioned guest account resolves before incomplete exec capture | [Report](../.cache/evidence/filesystem-identity-account-provisioning-20261029-r11/report.md), [finalization](../.cache/evidence/filesystem-identity-account-provisioning-20261029-r11/finalization.json), [coordination](coordination-2026-10-29.md#four-owner-committed-checkpoint-and-dispatched-continuations) | Committed `2bc9eaf` measures matching xsim getpwuid success and spawn entry in all three attempts after reversible guest account staging, with execve entry in two. Stale parent breakpoints leave completed exec/check-in, consuming lookup and lsd unproved; three independent provider/account restorations pass, and coordination retains the r10 correction to eleven exit-3 chains. |
| Auxiliary executed system-container caller and nested receive | [Report](../.cache/evidence/native-system-url-outer-continuation-20261029-r9/report.md), [verification](../.cache/evidence/native-system-url-outer-continuation-20261029-r9/final-verification.json), [coordination](coordination-2026-10-29.md#four-owner-committed-checkpoint-and-dispatched-continuations) | Committed `433b7b8` authenticates actual outer call 0x16ff9b and nested 0xc0f99 before receive-only pending work, without an outer return or complete next operation. Independent stopped restoration passes; coordination separates 144 qualification from 90 staged checks and retains the new r8 output receipt without rewriting historical omissions or claiming full DATA equality. |
| Display installation-registration error causes incomplete seeding | [Report](../.cache/evidence/display-bundle-enumeration-producer-20261029-r8/report.md), [returned hashes](../.cache/evidence/display-bundle-enumeration-producer-20261029-r8/returned-hashes.json), [coordination](coordination-2026-10-29.md#four-owner-committed-checkpoint-and-dispatched-continuations) | Committed `b46688c` joins the com.apple.mobile.installd connection/proxy/request error callback through the same error/context and result-cell change from 01 to 00 to enumeration 0, setSeedingComplete:NO and worker return, with 17 causal checks. Foundation/transport error production and the separate mapdb endpoint causal join remain missing; independent restoration passes, qualification/affected/staged counts remain separate, and metrics `ee16edf` still await the active kernel r11 refresh and queued HID r1/auxiliary r9/display r8 refreshes with counts 75/63/12 and GUI 0/4 unchanged. |
| Auxiliary original parent abort names a missing runtime mount alias | [Report](../.cache/evidence/display-backboardd-hid-parent-20261029-r2/report.md), [artifacts](../.cache/evidence/display-backboardd-hid-parent-20261029-r2/artifacts.json), [coordination](coordination-2026-10-29.md#hid-parent-dependency-capture-and-mount-alias-continuation) | Committed `c0fb0c7` authenticates original launchd_sim and captures SIGABRT in dyld with a missing `/ios-mount` dependency while this owner mounts the runtime at `/ios-mount-root`. Three original loads are consumed; initialization, backboardd startup and pointer delivery remain unproved, independent provider/input/power/server checks pass, and a new owned mount-alias replay is dispatched with counting reconciliation queued. |
| Kernel original exec, per-user check-in and helper lookup return measured | [Report](../.cache/evidence/filesystem-identity-exec-isolation-20261029-r12/report.md), [finalization](../.cache/evidence/filesystem-identity-exec-isolation-20261029-r12/finalization.json), [coordination](coordination-2026-10-29.md#original-per-user-exec-consuming-lookup-and-runtime-spawn-checkpoint) | Committed `47c0d0c` measures completed exec, per-user check-in, exact helper lookup404 consumption/reply504/return0 and spawn704/reply804 success with returned child PID48. Request705 completion, that PID’s Linux identity and original lsd birth remain unproved; 25 qualification checks and 23 staged checks pass separately, independent stopped restoration passes, and blocker counting awaits Opus reconciliation. |
| Auxiliary HID parent retains a relative runtime alias and waits before main | [Report](../.cache/evidence/display-backboardd-hid-alias-20261029-r3/report.md), [artifacts](../.cache/evidence/display-backboardd-hid-alias-20261029-r3/artifacts.json), [coordination](coordination-2026-10-29.md#hid-relative-runtime-alias-and-pending-loader-operation) | HID r3 retains `/ios-mount -> ios-mount-root`; two later original captures continue loading frameworks without proving parent main or registration, and registrar exit1 is not an API error result. Three original attempts, prior absolute-alias abort and cleanup interruptions remain recorded; independent provider/input/power/server checks pass, while the exact loader read, registration operation, backboardd startup and pointer delivery remain unmeasured. |
| Auxiliary original outer system-container URL and path/file return measured | [Report](../.cache/evidence/native-system-container-response-20261029-r10/report.md), [verification](../.cache/evidence/native-system-container-response-20261029-r10/final-verification.json), [coordination](coordination-2026-10-29.md#auxiliary-outer-url-return-and-complete-pathfile-operation) | Auxiliary r10 authenticates the actual outer systemContainerURL object, complete path operation and fileExistsAtPath: returning Boolean1. Pointed-to request bytes and userContainerURL remain unmeasured; one checked detach and two missing attachments, all four frozen source generations and independent stopped restoration remain recorded without a backend diagnosis or acceptance claim. |
| Kernel fresh spawn outputs join actual child namespaces; later lookup remains pending | [Report](../.cache/evidence/filesystem-identity-runtime-start-20261029-r13/report.md), [finalization](../.cache/evidence/filesystem-identity-runtime-start-20261029-r13/finalization.json), [coordination](coordination-2026-10-29.md#kernel-fresh-spawn-namespace-join-and-pending-post-spawn-lookup) | Kernel r13 joins guest spawn outputs50/47 to Linux children173/177 with authenticated births, parents and inherited original launchd_sim mappings. Both attempts stop at a later post-spawn404 before705; child exec and original lsd remain unproved, qualifications25/26 and both independent stopped restorations pass, and R12’s farther705/PID48 witnesses remain separate. |
| Auxiliary HID loader reads progress while registrar reaches SIGALRM | [Report](../.cache/evidence/display-backboardd-hid-loader-20261029-r4/report.md), [artifacts](../.cache/evidence/display-backboardd-hid-loader-20261029-r4/artifacts.json), [coordination](coordination-2026-10-29.md#hid-paired-loader-reads-and-registrar-alarm-boundary) | HID r4 authenticates74564 completed loader reads across two originals and the registrar’s119.901653-second pending server receive ending in SIGALRM, without a captured service reply or Apple library return. Main, backboardd startup and input remain unmeasured;14/14 qualification and independent restoration pass, while full discovery times out at600 seconds without a final count or completion. |
| Auxiliary HID endpoint-find message and Apple caller measured; receiver and main remain unknown | [Report](../.cache/evidence/display-backboardd-hid-registrar-20261029-r5/report.md), [artifacts](../.cache/evidence/display-backboardd-hid-registrar-20261029-r5/artifacts.json), [review](../.cache/evidence/display-backboardd-hid-registrar-20261029-r5/coordinator-review.json) | HID r5 captures request38’s actual 160-byte Mach message702 for com.apple.CoreSimulator.host.bootstrap_port and joins attempt2’s authenticated Apple launch_sim_find_endpoint callsites, with both registrars ending in actual SIGALRM and no pending-find reply or registration completion. Receiver ownership, parent main under reduced tracing, backboardd startup and input remain unmeasured; 16/17 pre-attach checks and final18 offline checks remain distinct from the pending staged hook, independent restoration passes, r4’s full-suite timeout remains, and all four acceptance checks stay false. |
| Kernel exact post-spawn queue selection and authenticated launchctl wait, 2026-10-29 | [Report](../.cache/evidence/filesystem-identity-post-spawn-lookup-20261029-r14/report.md), [finalization](../.cache/evidence/filesystem-identity-post-spawn-lookup-20261029-r14/finalization.json), [review](../.cache/evidence/filesystem-identity-post-spawn-lookup-20261029-r14/coordinator-review.json) | R14 selects the exact pending post-spawn404 queue without captured copyout/reply/return and freshly joins returned guest48 to Linux176 later mapping original launchctl in recvmsg. Neither attempt reaches705 or original lsd; separate trampoline704 wait, qualified26/26/final26, interrupted discovery with failure markers, attempt2 controller interruption/recovery, both stopped restorations and all predecessor limits remain, with no acceptance or numerical blocker clear. |
| Auxiliary outer system-container return remains frontier; pointed-request capture incomplete | [R10 report](../.cache/evidence/native-system-container-response-20261029-r10/report.md), [R11 report](../.cache/evidence/native-pointed-container-request-20261029-r11/report.md), [review](../.cache/evidence/native-pointed-container-request-20261029-r11/coordinator-review.json), [progress](native-kernel-aux-progress.md) | R11 measures earlier lsd entry and27 transport entries/26 returns without the system-path bracket, pointed request/response or userContainerURL; committed85ed83f/r10 outer URL/path/fileExistsAtPath: Boolean1 remains the frontier. Three attempts preserve two missing attachments and one raw detach without a checked pass, source2/145 used qualification versus source4/final146 preparation, and independent stopped137 restoration, with no backend diagnosis or acceptance claim. |
| Auxiliary HID receiver observer incident; original boundary unchanged | [R6 report](../.cache/evidence/display-backboardd-hid-receiver-20261029-r6/report.md), [review](../.cache/evidence/display-backboardd-hid-receiver-20261029-r6/coordinator-review.json), [last original R5](../.cache/evidence/display-backboardd-hid-registrar-20261029-r5/report.md) | One R6 reservation is interrupted by server SIGTRAP before authenticated original capture, and live receiver attachment stays disabled pending multithread qualification and current-lifetime verification. Historical2545/2560 lifetimes are lost; unchanged-byte/same-prefix readback records new6816/6831 while legacy lifetime/alias gates fail, final20 remains offline-only, and R5’s message702/caller remains the frontier without receiver/main/backboardd/input or acceptance proof. |
| Original installation error and endpoint lookup measured; lower producer open | [r9 report](../.cache/evidence/display-installation-error-backend-20261029-r9/report.md), [review](../.cache/evidence/display-installation-error-backend-20261029-r9/coordinator-review.json) | Foundation NSCocoaErrorDomain/4099 joins the actual callback and incomplete seeding; same-connection routine804 raw3/lookup port0 leaves pipe transport versus internal reply error unresolved. Retain all three originals/failures and broader observation false; independent restoration verifies supervisor16405/server16414, ten providers/687 assets/Mach/input and replacement bridge3620498 without lifetime continuity, backend repair, metric or acceptance change. |
| Kernel selected trampoline receive observed; pending RPC ownership remains unmeasured | [Report](../.cache/evidence/filesystem-identity-post-selection-receive-20261029-r15/report.md), [review](../.cache/evidence/filesystem-identity-post-selection-receive-20261029-r15/coordinator-review.json) | R15 retains two attempts,27/28 qualification receipts and both stopped restorations; attempt2 joins the704 destination to authenticated trampoline73/birth3962088 in pending recvmsg, with timer-interrupted raw states and no normal reply, final404 replay,705 or lsd. R14 final404 selection/authenticated launchctl wait, R12 farther705 and R13 namespace/exec frontiers remain separate; RPC ownership, normal completion before teardown and capture latency require measurement, with no backend diagnosis or acceptance clear. |
| Auxiliary original outer URL/path return remains frontier; R12 export dependency stop | [R12 report](../.cache/evidence/native-pointed-container-request-20261029-r12/report.md), [review](../.cache/evidence/native-pointed-container-request-20261029-r12/coordinator-review.json), [progress](native-kernel-aux-progress.md) | R12 has zero original launches: missing frozen disk_floor.py caused guard exit2 before candidate-start; 148-check preparation was used, corrected596-file/155-check preparation unused, and recorded restoration/stopped137 pass with one cleanup stdout receipt mismatch against its later scoped hash. Keep R10/85ed83f outer URL/path/fileExistsAtPath: Boolean1 frontier, unchanged lsd blocker and R11's two historical unreadable review outputs; no live round, metric or acceptance advance. |
| Auxiliary HID receiver qualification refused; original boundary unchanged | [R7 report](../.cache/evidence/display-backboardd-hid-receiver-20261029-r7/report.md), [review](../.cache/evidence/display-backboardd-hid-receiver-20261029-r7/coordinator-review.json), [last original R5](../.cache/evidence/display-backboardd-hid-registrar-20261029-r5/report.md) | R7 reserves/launches no original: concurrent qualification records rt4/trap12 against exact4/4 and refuses, production attach stays guarded, and ordinary21 includes one expectedFailure rather than qualification success. Independent idle checks authenticate current6816/6831 with unchanged providers/resources but cannot restore lost2545/2560 or prove functionality; receiver/parent operation remains unmeasured, no gate clears and all four acceptance checks remain false. |
| Original installation pipe succeeds; server namespace reply-error producer open | [r10 report](../.cache/evidence/display-installation-pipe-result-20261029-r10/report.md), [review](../.cache/evidence/display-installation-pipe-result-20261029-r10/coordinator-review.json) | Same-request pipe0/internal reply/error3/release joins outer3/port0 and the bounded Foundation4099/incomplete-seeding chain; server receiver/backend and exact3-to4099 translation remain unmeasured. Retain125 events/24 joins, both114-check preparations, all failures/broader observation false, and independent accepted17765/server17774/bridge3620498-birth3907814 restoration, with no mapdb/FULLPATH/metric or acceptance clear. |
| Auxiliary HID endpoint registration succeeds; parent continuation and backboardd remain unmeasured | [R8 report](../.cache/evidence/display-backboardd-hid-receiver-20261029-r8/report.md), [review](../.cache/evidence/display-backboardd-hid-receiver-20261029-r8/coordinator-review.json) | Strict26 precedes one original attempt joining both Mach702 requests to server copyout entries and registrar find-before3/register0/find-after0, with distinct trampoline257/parent253 destination joins and independent idle verification of current6816/6831. Parent main, backboardd startup and HID delivery remain unproved; the bounded Network-framework pread establishes neither backend failure nor storage latency, intentional controller254/cleanup failures and historical lost lifetimes remain, and all four acceptance checks stay false. |
| Kernel trampoline RPC completes normally; helper704 consuming receive remains unmeasured | [R16 report](../.cache/evidence/filesystem-identity-trampoline-rpc-owner-20261029-r16/report.md), [review](../.cache/evidence/filesystem-identity-trampoline-rpc-owner-20261029-r16/coordinator-review.json) | R16 retains three attempts,29/29/29 qualifications and independent stopped restorations; run3 joins call38/result0 to fd1023 recvmsg8 and trampoline exit0 before teardown, while initial client send/public API return and queued704 consumption remain unproved. Preserve R14 final404 and R12/R13 farther witnesses and failures, with no backend diagnosis, blocker clear or acceptance advance. |
| Auxiliary pointed system request and post-existence continuation through defaultManager measured | [R13 report](../.cache/evidence/native-pointed-container-request-20261029-r13/report.md), [review](../.cache/evidence/native-pointed-container-request-20261029-r13/coordinator-review.json), [progress](native-kernel-aux-progress.md) | Two attempts yield one authenticated lsd lifetime joining the complete292-byte pointed request to a separate4284-byte reply inside its16384-byte buffer, outer URL/path/fileExistsAtPath: AL1 and paired defaultManager caller call/return, with checked all-task detach and independent stopped137 restoration. userContainerURL and registration remain unmeasured; preserve R13/R12 stdout discrepancies, R11 unreadable/incomplete captures and R10/R12 distinction, with no backend, metric or acceptance advance. |
| Auxiliary HID parent continuation remains unmeasured; registrar selection boundary open | [R9 report](../.cache/evidence/display-backboardd-hid-continuation-20261029-r9/report.md), [review](../.cache/evidence/display-backboardd-hid-continuation-20261029-r9/coordinator-review.json) | Auxiliary HID R9 preserves R8 original registration0 and both message702 copyout-entry witnesses; three registrars exit1 before credential-selection/original endpoint output, with two exact27 qualifications, no LC_MAIN hit and no authenticated backboardd startup or HID measurement. Independent idle receipts retain current server6816/host6831 and owned resources; measure actual registrar credential-selection entry/return before its helper-owned alarm next, without inferring a backend failure or changing any acceptance check. |
| Kernel original parent consumes transferred spawn704 and later705 | [r17 report](../.cache/evidence/filesystem-identity-704-consuming-receive-20261029-r17/report.md), [integration review](../.cache/evidence/filesystem-identity-704-consuming-receive-20261029-r17/coordinator-review.json) | Two captures join receive-right transfer to original launchd_sim704 consumption and actual helper804/result0, returning guest48/run1 and guest47/run2; the [dated correction](../.cache/evidence/filesystem-identity-704-consuming-receive-20261029-r17/coordinator-correction.md) supersedes the immutable report’s both-PID48 wording. Parent705 consumption is measured, while805 emission, caller completion, fresh child exec and lsd birth remain unproved; prior farther witnesses, failures, qualification/restoration limits and unchanged counts/acceptance remain preserved. |
| Original installation lookup resolves namespace; empty service bucket emits reply error3 | [r11 report](../.cache/evidence/display-installation-namespace-20261029-r11/report.md), [review](../.cache/evidence/display-installation-namespace-20261029-r11/coordinator-review.json) | Authenticated original launchd_sim resolves lsd's com.apple.mobile.installd request to its current namespace, finds bucket4 empty/redirect0, returns record0/status3 and emits error3;27 joins retain client pipe0/internal3/outer3-port0 and the bounded Foundation4099/incomplete-seeding chain. Keep117-check qualification/two8-test passes, all failures/broader observation false/cleanup and truncation limits, independent accepted18860/server18869/bridge3620498-birth3907814 restoration, missing transfer/translation/byref joins and the original job/endpoint lifecycle question; no mapdb/FULLPATH/metric/GUI clear. |
| Auxiliary pending system-container receive; farther caller frontier retained | [R14 report](../.cache/evidence/native-post-default-manager-20261029-r14/report.md), [review](../.cache/evidence/native-post-default-manager-20261029-r14/coordinator-review.json) | R14 attempt3 authenticates original lsd146/birth4385442 with a receive pending inside systemContainerURL and checked detach; attempts1/2 miss lsd, while corrected additional caller sites remain unexecuted preparation (evidence: `.cache/evidence/native-post-default-manager-20261029-r14/report.md`). R13 retains the farther completed defaultManager caller-return frontier; no post-defaultManager operation, userContainerURL, backend, registration, metric or acceptance advance is established. |
| Auxiliary HID parent main executes; backboardd mapping authenticated | [R10 report](../.cache/evidence/display-backboardd-hid-credential-selection-20261029-r10/report.md), [review](../.cache/evidence/display-backboardd-hid-credential-selection-20261029-r10/coordinator-review.json) | Strict28 over16 exact inputs precedes an authored helper calling mapped Darling seteuid(1000) with return0, original parent LC_MAIN execution and independently authenticated backboardd mapping. Endpoint lookup has no observed return before SIGALRM and lower bootstrap_look_up remains static preparation; startup, production Qt/Indigo input, HID delivery and all four acceptance checks remain unproved, with failed preparation/cleanup and idle-lifetime limits preserved. |
| Kernel original parent704 reply measured; R18 stops before705 | [R18 report](../.cache/evidence/filesystem-identity-parent-705-operation-20261029-r18/report.md), [integration review](../.cache/evidence/filesystem-identity-parent-705-operation-20261029-r18/coordinator-review.json) | Two R18 captures join original parent704 consumption to804 wire49305/PID-1 and separately printed API153/PID-1, with exact30/30 qualifications and both independent stopped restorations; corrected R17 remains farther with successful804/body0 and run1 guest48/run2 guest47 followed by705 consumption. Full discovery times out at1200s with an unidentified failure marker and no final summary; preserve all prior failures and limits, with805/caller completion/child exec/lsd, whole-suite green, backend cause, blocker clear and acceptance advance unproved. |
| Auxiliary HID lower parent lookup returns0; backboardd loader return observed | [R11 report](../.cache/evidence/display-backboardd-hid-initialization-20261029-r11/report.md), [review](../.cache/evidence/display-backboardd-hid-initialization-20261029-r11/coordinator-review.json), [HID progress](display-hid-progress.md) | Two attempts authenticate original parent LC_MAIN and lower parent-service bootstrap_look_up ABI0/output4611/2819, while the enclosing endpoint-find return remains absent before SIGALRM; authenticated backboardd has two host-dyld pread64 return256 snapshots with descriptor backing file/read offset/caller chain and main/startup unproved. Preserve strict30/16 separately from historical qualifications, all failures/cleanup/idle-lifetime limits and R10/R8 witnesses; no latency/backend, Qt/Indigo/HID, metric or acceptance advance follows. |
| Auxiliary system receive and post-defaultManager directory-contents return measured | [R15 report](../.cache/evidence/native-post-default-manager-20261029-r15/report.md), [review](../.cache/evidence/native-post-default-manager-20261029-r15/coordinator-review.json), [progress](native-kernel-aux-progress.md) | Three attempts include one authenticated lsd144 system receive26 and five post-defaultManager caller/return pairs through directory-contents null, with fresh155 qualification, checked detach and three scoped stopped restorations. Later defaults/userContainerURL execution, NSError output and backend cause remain unmeasured; preserve the URL-owner PC mismatch, R13/R14 distinctions and historical evidence limits, with no registration, metric or acceptance clear. |
| Original installation job constructor and service-table insertion | [r12 report](../.cache/evidence/display-installation-lifecycle-20261029-r12/report.md), [review](../.cache/evidence/display-installation-lifecycle-20261029-r12/coordinator-review.json), [r11 lookup](../.cache/evidence/display-installation-namespace-20261029-r11/report.md) | Authenticated original launchd_sim returns a nonnull installd constructor/error0 and inserts its service into a measured bucket;11 joins and final frozen121 checks pass with accepted restoration. Completed import, actual activation/birth/check-in/removal and fresh lookup namespace ownership remain open with LS lookup withheld, full suite1684/44 failures/16 skips red and caller/ABI/cleanup limits retained; no provider, mapdb/FULLPATH, metric or GUI clear. |
| Completed full-suite failures classified; suite remains red | [Classification](../.cache/evidence/coordinator-display-r12-suite-classification-20261029/report.md), [Pinned details](../.cache/evidence/coordinator-display-r12-suite-classification-20261029/classification.json) | The r12 run remains1684 tests/44 failure entries/16 skips/exit1; all44 entries and assertion conditions recur in an earlier1504/44/2 completed run with matching relevant retained test/fixture bytes. Complete executed-input/environment equivalence and absence of additional contribution remain unproved, with no directly demonstrated r12-caused regression or whole-suite green claim; one host-fixture signal-status contract check is next. |
| Auxiliary HID parent continuation to backboardd remains unmeasured | [R12 report](../.cache/evidence/display-backboardd-hid-loader-identity-20261029-r12/report.md), [review](../.cache/evidence/display-backboardd-hid-loader-identity-20261029-r12/coordinator-review.json), [R11 witness](../.cache/evidence/display-backboardd-hid-initialization-20261029-r11/report.md) | Three attempts observe parent main in two and lower parent-service lookup ABI0 in all, but no backboardd candidate or new loader/caller-hook execution; preserve R11 mapped backboardd and dyld return256 witnesses, late-main ambiguity and the missing enclosing endpoint-find return before SIGALRM. Strict32/16 is separate from supplied staged30, prior strict30/16 and the 300-second full-suite timeout; all failure/cleanup/idle-lifetime limits remain, hooks alone are preparation, and no backend, regression, startup, input, metric or acceptance advance follows. |
| Original kernel-owned launchd_sim spawn704 succeeds; wait705 completion unmeasured | [R19 report](../.cache/evidence/filesystem-identity-spawn704-result-producer-20261029-r19/report.md), [review](../.cache/evidence/filesystem-identity-spawn704-result-producer-20261029-r19/coordinator-review.json), [filesystem identity progress](filesystem-identity-progress.md) | Three qualified attempts measure dependency0, wire804/body0/transport0 and original API EAX0/PID45,46,46, authenticate sampled original launchctl child lifetimes, and consume705 without captured805/caller completion or lsd birth. R18 wire49305/printedAPI153 producer/conversion remain unmeasured and corrected R17 guest48/47 remains distinct; exact30 checks per revision and stopped restorations pass, whole-suite green and timestamp restoration remain limited, and no causal regression, numerical or acceptance clear follows. |
| Auxiliary post-directory observer qualified; R15 frontier retained | [R16 report](../.cache/evidence/native-post-directory-null-20261029-r16/report.md), [review](../.cache/evidence/native-post-directory-null-20261029-r16/coordinator-review.json), [R15 frontier](../.cache/evidence/native-post-default-manager-20261029-r15/report.md) | R16 exhausts three bounded attempts with one zero-event lsd capture and two missed attachments; fresh155 qualification tests exact six-byte URL-owner and five-byte retain caller/return semantics with checked detach and scoped restoration/stopped receipts. R15 directory-contents null remains the frontier with its failed strict assertion and independent proof retained; no next-operation, NSError, backend, userContainerURL, registration, metric or acceptance advance, and historical hash/stdout/detach limits persist. |
| Original installation job import and cleanup service-table removal | [r13 report](../.cache/evidence/display-installation-import-activation-20261029-r13/report.md), [review](../.cache/evidence/display-installation-import-activation-20261029-r13/coordinator-review.json), [suite classifier](../.cache/evidence/coordinator-display-r12-suite-classification-20261029/report.md) | Authenticated original launchd_sim completes attachment0 and outer import/job/error0 with service ownership and populated bucket joined, then explicit controller cleanup removes that job and empties its bucket;16 joins, final frozen123 and independent accepted restoration pass. No delivered demand, natural activation, original installd birth/check-in or repeated lookup is proven: retain fresh namespace/caller/cleanup limits, red1684/44/16, broader observation false and all acceptance checks open while allowing a policy-preserving original LSd/XPC demand after admission in r14. |
| Auxiliary HID parent spawn returns join the backboardd proxy | [R13 report](../.cache/evidence/display-backboardd-hid-parent-continuation-20261029-r13/report.md), [review](../.cache/evidence/display-backboardd-hid-parent-continuation-20261029-r13/coordinator-review.json), [fixture report](../.cache/evidence/cadisplay-fixture-status-20261029-hid-r13/report.md) | Two attempts record four authenticated parent spawn returns0 and namespace/parent census joins including backboardd proxy19313/birth4893236, without original backboardd exec/main/startup or enclosing endpoint-find return before SIGALRM; preserve R11/R12 witnesses and all failure/cleanup/idle limits. Strict32/16, fixture8 and supplied historical normal staged32 remain separate with the coordinator normal staged hook pending, all44 global failures unresolved and no backend/input/metric/acceptance clearance. |
| CADisplay host fixture uses backend-correct signal expectation | [Fixture proof](../.cache/evidence/cadisplay-fixture-status-20261029-hid-r13/report.md), [integration review](../.cache/evidence/display-backboardd-hid-parent-continuation-20261029-r13/coordinator-review.json) | Caller uses existing signal_status with the shared helper unchanged; targeted red reproduces before8 passing tests with native signal/normal139, env/PID/parent and independent waitpid proofs while raw returns remain intact. Host proof does not establish live container semantics, repair historical provenance gaps or clear all44 global failures; coordinator combined staged checks remain a separate scope. |
| Original kernel-owned launchd_sim wait705 returns MIG_NO_REPLY; deferred805 completion unmeasured | [R20 report](../.cache/evidence/filesystem-identity-parent-705-completion-20261029-r20/report.md), [review](../.cache/evidence/filesystem-identity-parent-705-completion-20261029-r20/coordinator-review.json), [progress](filesystem-identity-progress.md) | One qualified attempt joins spawn EAX0/PID47 to Linux159/birth4923659 and selected705 lookup/raw35/wrapper-305/temporary36-byte805, with focused4/pre-attach30 and stopped restoration passing. Actual reply-right retention,805 send,wait completion,fresh exec/main/lsd and cause remain unproved; preserve R18 unexplained49305/153,R19 separate45/46/46 and prior limits, with no numerical or acceptance clear. |
| Auxiliary post-directory watcher qualified; R15 frontier retained | [R17 report](../.cache/evidence/native-post-directory-null-20261029-r17/report.md), [review](../.cache/evidence/native-post-directory-null-20261029-r17/coordinator-review.json), [R15 frontier](../.cache/evidence/native-post-default-manager-20261029-r15/report.md) | R17 records fresh159 qualification and early watcher readiness before load-original, but all three bounded attempts miss lsd attachment, with checked parent detach and scoped restoration plus separate stopped receipts. R15 directory-contents null remains the frontier and the immediate retain pair is unmeasured; preserve the six-byte URL-owner correction, failed strict assertion/independent proof and historical limits, with no registration, backend, metric or acceptance advance. |
| Original installation import permits client demand; installation lookup unobserved | [r14 report](../.cache/evidence/display-installation-demand-activation-20261029-r14/report.md), [review](../.cache/evidence/display-installation-demand-activation-20261029-r14/coordinator-review.json) | Fresh original parent import/error0, genuine registration0 and service ownership permit the existing client without prior installd birth; two frozen125 qualifications and independent accepted restoration pass, preserving staged127/frozen123, red1684/44/16, pinned classifier limits and three managed cleanup errors. No installation lookup/delivery/activation/birth is observed, directory errno45/Cocoa256 has no joined activation causality, cleanup removal follows controller SIGTERM, and partial caller/namespace/observation limits and all acceptance checks remain open. |
| Auxiliary filtered r18 transaction preserved; R15 frontier retained | [preservation report](../.cache/evidence/native-post-directory-null-20261029-r18/preservation/report.md), [filter attempt](../.cache/evidence/coordinator-auxiliary-r18-filter-20261029/attempt.json) | The existing transaction completes with a late zero-event lsd attachment after159 qualified checks, while same-birth detach and scoped plus independent stopped restoration pass. No replay or next caller/return is measured; provider-filter and saved routing constraints hold, with R15 unchanged and no acceptance clear. |
| Auxiliary HID proxy host-loader reads authenticated during cleanup | [R14 report](../.cache/evidence/display-backboardd-hid-proxy-exec-20261029-r14/report.md), [coordinator review](../.cache/evidence/display-backboardd-hid-proxy-exec-20261029-r14/coordinator-review.json) | Attempt3 authenticates Darling dyld syscall execution and four dyld_sim descriptor/read/caller-return joins after cleanup begins, with strict34/16 and final-source private staged34 kept separate and the round exhausted3/3. Original proxy/dyld_sim instruction execution, natural startup, backboardd exec/LC_MAIN, enclosing endpoint-find return and HID delivery remain unproved; preserve failed attempts, historical R11/R13 witnesses, independent idle limits and all four false acceptance checks. |
| Kernel last404 lookup before705 remains pending; R21 observation checkpoint | [R21 report](../.cache/evidence/filesystem-identity-reply-right-child-completion-20261029-r21/report.md), [review](../.cache/evidence/filesystem-identity-reply-right-child-completion-20261029-r21/coordinator-review.json) | R21 closes3/3 with run1 wire804/API0/PID49, fresh Linux161 mapped identity and last404 pending before705; exact31/32/32 qualifications, retained failed32 with identical-source retry,19 floors and three stopped restorations are verified. R20 remains farther selected705/raw35/-305; retention/805/wait completion, actual Apple child next instruction, exec/main/lsd, timing cause, regression and acceptance advance remain unproved, preserving R18/R19/corrected R17 scopes. |
| Auxiliary HID post-read measured during cleanup; parent operation remains open | [R15 report](../.cache/evidence/display-backboardd-hid-post-read-20261029-r15/report.md), [addendum](../.cache/evidence/display-backboardd-hid-post-read-20261029-r15/coordination-addendum.md) | Stopped1/3 with strict35/16, four host-dyld read/caller pairs and following pread64(fd3,offset656340,requested64/returned64) are joined after cleanup, with proxy birth ordering unproved. Apple proxy/dyld_sim/backboardd instruction execution, exec/LC_MAIN/startup, endpoint-find return and HID remain unproved; preserve polling, qualification, cleanup and independent6816/6831 idle limits with all acceptance checks false. |
| Original lsd saved caller and outer return measured; pending lookup unresolved | [R15 report](../.cache/evidence/display-post-error-installation-caller-20261029-r15/report.md), [review](../.cache/evidence/display-post-error-installation-caller-20261029-r15/coordinator-review.json) | Fresh saved caller0xcaf62 and outer0x1706ed execute, sync returns Boolean0 and builder call site follows, with final125 qualification and independent accepted25277/server25286 restoration passing. Pending logging/XPC symbols prove no endpoint/request/reply/receiver, builder causal frame or installation activation; retain three attempts, run2 observer refusal, cleanup errors, partial qualification, red1684/44/16 and all acceptance checks open. |
| Kernel final404 forwarded delivery and selected705 reply-name store observed | [R22 report](../.cache/evidence/filesystem-identity-last404-owner-completion-20261029-r22/report.md), [review](../.cache/evidence/filesystem-identity-last404-owner-completion-20261029-r22/coordinator-review.json), [addendum](../.cache/evidence/filesystem-identity-last404-owner-completion-20261029-r22/coordination-addendum.md) | R22 stops1/3 with fresh ordinal29→43 forwarding through185 to39, actual504 producer/helper delivery and original705 raw35/-305 with selected store0→9487; strict35 and independent stopped restorations verify, with parent timeout and helper SIGALRM limits preserved. Actual right liveness/owner, later consumer,805/helper return and child completion remain unproved; retain R20/R21/R18/R19/correctedR17 and global red-suite limits without backend diagnosis, blocker clear or acceptance advance. |
| Auxiliary HID selected parent operation remains uncovered | [R16 report](../.cache/evidence/display-backboardd-hid-parent-operation-20261029-r16/report.md), [review](../.cache/evidence/display-backboardd-hid-parent-operation-20261029-r16/coordinator-review.json) | Stopped1/3 with strict38/16 and no selected read/return/caller/spawn/proxy hit; readiness precedes arming, leaving pre-arming operations uncovered, while SIGTERM, zombies, unregister1/unload0 and independent6816/6831 idle limits remain. The planned R17 control defers parent stop/attachment until fresh registration succeeds on unchanged composition; no selected-operation, root-cause, startup, HID, GUI or acceptance proof follows. |
| Kernel retained705 send-once sample; deferred completion unmeasured | [R23 report](../.cache/evidence/filesystem-identity-retained-right-805-20261029-r23/report.md), [review](../.cache/evidence/filesystem-identity-retained-right-805-20261029-r23/coordinator-review.json) | One stopped1/3 attempt samples fresh parent79 name9739/gen11/send-once/urefs1 with typed active reply object and preserved forwarding/copyout attribution; scoped36 and restoration verify, with generation-mismatch and negative-index controls added only after capture for separate staged validation. Later consumer/805/helper return/child completion, exact helper alarm timing and historical callback cause remain unproved; preserve R22 and older scopes, parent timeout, red-suite/timestamp limits and all acceptance checks. |
| Original lsd diagnosticd lookup returns API3 after transport0; consumer and receiver remain unjoined | [R16 report](../.cache/evidence/display-pending-lookup-name-wire-20261029-r16/report.md), [review](../.cache/evidence/display-pending-lookup-name-wire-20261029-r16/coordinator-review.json) | Fresh same-thread entry name,172/108-byte Mach extents and saved return join transport0/API3 with null reply-out, without decoded XPC name/error or receiver, namespace, builder or installation causality. Preserve two attempts126/127, automatic and independent accepted ten-provider/687-asset restoration, retained bridge, cleanup errors, partial observation and inherited red1684/44/16; all acceptance checks remain open. |
| Original lsd post-directory-null continuation (component) | [R18 review](../.cache/evidence/native-post-directory-null-20261029-r18/claude-continuation/coordinator-review.json), [corrections](../.cache/evidence/native-post-directory-null-20261029-r18/claude-continuation/coordination-addendum.md) | R18 closes at2/3 attempts with17 verified directory-null to nil-retain0x17014c/151 joins; defaults0x1706ce/d4 and receiving/NSError/backend/userContainerURL/registration remain open. Scoped161 qualification passes, retained discovery1705/41 stays red, and no Simulator acceptance follows. |
| Auxiliary HID registration before deferred parent observation | [R17 report](../.cache/evidence/display-backboardd-hid-registration-first-20261029-r17/report.md), [review and ownership correction](../.cache/evidence/display-backboardd-hid-registration-first-20261029-r17/coordinator-review.json) | Registration exits0/27.565s with both genuine helper flags before parent observation; fresh mapped backboardd and four host-dyld read/caller pairs are joined, while original main/startup remains unproved in240s, strict45/16 and hook45 pass, independent6816/6831 restoration passes, and broad300 remains incomplete. R17 closes1/3; root separately integrates child-issued39d2 with overlap exclusion unproved, and the next measurement selects offset656340/count64 before cleanup without a backend/input/GUI/acceptance claim. |
| Original kernel-owned launchd_sim retains705 reply; selected wake pair remains unobserved | [R24 report](../.cache/evidence/filesystem-identity-wake-entry-20261029-r24/report.md), [review](../.cache/evidence/filesystem-identity-wake-entry-20261029-r24/coordinator-review.json) | Exact frozen14-input strict38 qualifies before originals; fresh705/raw35/handler-305 and unlocked active send-once sample precede two helper alarm stops, while selected caller/entry/consumer/805/wait completion remain unobserved. Parent timeout/no final detach, scoped stopped restoration, R24/R23 stopped1/3 and historical red suites persist; static event5 producer preparation changes no backend, gate, metric or acceptance check. |
| Original lsd directory attribute producer (component, unreached) | [R19 report](../.cache/evidence/native-directory-attribute-producer-20261029-r19/report.md), [review](../.cache/evidence/native-directory-attribute-producer-20261029-r19/coordinator-review.json) | R19 exhausts3/3 before the directory-to-actual-attrlist-to-installed-producer join; attempt2 reaches the System-path caller with19 transport entries/18 returns, and both strict163 qualifications pass within frozen-input scopes. Preserve R18 as the farther nil-retain frontier, historical red suites, unreadable/rehash and restoration limits, and all four unpassed acceptance checks. |
| Original lsd diagnosticd internal reply consumes error3; receiver and producer unjoined | [R17 report](../.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/report.md), [review](../.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/coordinator-review.json) | One fresh same-thread chain joins transport0/lower0, distinct internal reply, executed int64 error getter3, release, API3 and saved endpoint3, with exact final128 qualification and automatic/independent ten-provider/687-asset accepted restoration. Retain cleanup errors, partial observation, separate historical qualifications and inherited red1684/44/16; wire decoding, receiver/producer, namespace/delivery, builder/installation causality and all four acceptance checks remain open. |
| Auxiliary HID selected loader header before startup | [R18 report](../.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/report.md), [review](../.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/coordinator-review.json) | R18 closes1/3 with original dyld_sim header offset656340/count64 read and actual host caller return64 before cleanup, exact strict50/16 and independent unchanged restoration, while main/startup remain unproved. Preserve preparation failures, historical broad300/ownership/cleanup limits and read-data versus original-execution scope; next is a same-composition startup-first observer-placement control without input or acceptance claim. |
| Original kernel-owned launchd_sim selected event5 submission unobserved | [R25 report](../.cache/evidence/filesystem-identity-event5-submission-20261029-r25/report.md), [coordinator review](../.cache/evidence/filesystem-identity-event5-submission-20261029-r25/coordinator-review.json) | Exact14-input strict39 qualifies after a retained unchanged Demand failure; fresh705/raw35/-305 and an unlocked LOCAL send-once sample are measured, with zero selected submission/dispatcher/branch/805/wait completion observations before parent SIGINT. R25/R24/R23 remain stopped1/3 with timeout, red-suite and restoration limits; retained child49 call38/header-only submission motivates a distinct caller/entry-return question without backend, metric or acceptance clearance. |
| Native auxiliary installed System-path issuer | [R20 report](../.cache/evidence/native-system-path-issuer-20261029-r20/report.md), [review](../.cache/evidence/native-system-path-issuer-20261029-r20/coordinator-review.json) | R20 closes1/3 with authenticated installed issuer and paired transport/immediate/adapter returns0, while40 bytes with size31048 prove no valid complete request or higher API/System-path completion. Keep R18 farther, R19 exhausted3/3, exact167 qualification, later stack refusal/controller1 and scoped independent restoration/unreadable limits; next is explicit send-record pointers and separately paired higher completion without backend or acceptance claim. |
| Auxiliary HID startup-first bounded observation | [R19 report](../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/report.md), [review](../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/coordinator-review.json) | R19 closes1/3 with registration0/both flags1, strict53/16 and81 passive original executable-map samples, while the early backboardd debugger is withheld and no fresh startup diagnostic is observed within the inherited window. Keep mocked-authentication, log/fd-routing, lifetime/cleanup/red-suite limits and no original main/backend/input/GUI claim; next isolate the retained parent observer placement on the same composition without assuming interference. |
| Original lsd diagnosticd transaction-binding hold | [R18 report](../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/report.md), [blocked review](../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordinator-review.json) | R18 closes1/3 with a candidate reply85.625328213s before the selected send, equal148-byte bodies within different172-byte messages, and no authenticated sender/delivery or producer join; original strict131 and accepted restoration retain their actual scopes. Root adds no-setter host-fixture coverage only after capture for separate staged validation, while future producer/serializer capture stays held pending a concrete identity backend and fresh strict qualification; no backend/installation/acceptance claim follows. |
| Auxiliary HID parent-withheld bounded observation | [R20 report](../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/report.md), [review](../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/coordinator-review.json) | R20 closes1/3 with registration0/both flags1, strict56/16 and94 passive original-map samples while parent and early backboardd observers remain withheld; fresh configured-log main-display text has no startup-complete or authenticated original caller witness. Preserve independent6816/6831 restoration and authentication/log-routing/cleanup/red-suite/ownership limits, retain R19/R18/R17 closed1/3 and all acceptance checks false, and prepare exact marker/log/process/caller identity before selecting a following operation. |
| Auxiliary full-path attribute rejection, 2026-10-30 | Measured component failure; repair pending | [R21 review](../.cache/evidence/native-explicit-send-record-20261029-r21/coordinator-review.json) joins original lsd directory enumeration to installed options0x29 rejection of packed-invalid bit0x8, raw-45, errno45 and public-1 before the null directory result. Error-object construction and receiving remain unproved; frozen packing preparation is next and all four GUI checks remain false. |
| Kernel selected-child Mach snapshot, 2026-10-30 | Component snapshot; API/RPC pair pending | [R26 review](../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/coordinator-review.json) verifies original libnotify caller and header1023 in a stopped snapshot, with no exact RPC join or paired API return. R26 closes3/3; returned43 is offline-only and exact-image ABI plus real selected-mode qualification remain prerequisites for the next capture. |
| HID post-marker timeout, 2026-10-30 | Failure checkpoint; snapshot pending | [R22 review](../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/coordinator-review.json) verifies the late marker and GDB timeout with lost original partial output and no live all-task detach proof. R22 closes1/3; shared deadline, PC-first output and real attached-timeout qualification are required before a new original, with no startup/input/GUI advance. |
| Kernel selected notify API and nested transport, 2026-10-30 | Component entry join; response pending | [R27 review](../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/coordinator-review.json) verifies the original ID1023 caller-to-API and nested transport entries, both still pending at detach. R27 closes2/3; exact server occurrence and API return remain unmeasured, with no805 or acceptance advance. |
| Kernel original selected client recvmsg pending; send route correction prepared, 2026-10-30 | Component receive entry only | R29 closes1/3 with strict46/all14 and stopped restorations, one original recvmsg47/fd1023/iovec48/control24 pending at detach and no send/primitive/API return, server response or805 proof. Pinned c063 selects sendmsg46 call/return0x6a85c/0x6a861; correction and real route qualification precede a distinct client-only capture, with no Blocker/count/acceptance clearance and all older stops preserved. |
| HID original marker wait and qualified material controls, 2026-10-30 | Bounded absence; startup/current PC pending | [R25 report](../.cache/evidence/display-backboardd-hid-material-controls-20261030-r25/report.md) records a fresh owned process but no main-display marker or backboardd attachment, closing1/3 with independent restoration. Original qualification3 and final corrected68/18/component controls remain separate; earlier authenticated startup sampling is next, with no startup/input/GUI advance. |
| Kernel selected client send returns56; receive remains pending, 2026-10-30 | [R30 report](../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/report.md), [review](../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/coordinator-review.json) | Two attempts close2/3 with exact47/all14 qualification and independent stopped restoration; authenticated original launchctl sends raw RPC56 at0x6a85c/0x6a861 with signed56 and peer110, then same-fd recvmsg47 remains pending19.435413s within full capture36.424139s. Receive/API/transport completion, server transaction/delivery,805 and acceptance remain unproved; retain all preparation/provenance/red-suite/closed-round limits and separately qualify receive-to-client-continuation observation before another distinct dispatch. |
| Frozen AUX48 packed-attribute repair, 2026-10-30 | Offline comparison/freeze passed; original receiving pending | [R27 review](../.cache/evidence/native-fullpath-complete-comparison-20261030-r27/coordinator-review.json) verifies complete paired comparison and frozen764cbe71 with846 read-only payloads/five replacements, unchanged public helper/server/protocols and truthful DEVID absence. No original ran; a separately qualified new-prefix auxiliary receiving capture is next, with display47/identity/receiving/GUI holds preserved. |
| HID authenticated startup-process host dyld snapshot, 2026-10-30 | Component current PC; syscall and Apple startup pending | [R26 review/site analysis](../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/coordinator-review.json) verifies the one-task PC in Darling host dyld _linux_syscall+9, with independent live detach/reap and closed2/3 restoration. The ret instruction/static receive-message candidate proves no normal return, syscall number, Apple main/startup, HID or GUI result; separately qualified syscall/argument/caller sampling is next. |
| Kernel qualified receive continuation with original receive pending, 2026-10-30 | Component send56; receive/transport/API completion pending | [R31 report/review](../.cache/evidence/filesystem-identity-receive-continuation-20261030-r31/coordinator-review.json) verifies the saved-return handoff fixture and original send56 followed by recvmsg pending24.003657s, closing2/3 with independent stopped restorations. Attempt1 E2BIG precedes attachment; final48/all14/hashed-file qualification is separate from earlier47, and selected backend ingress/completion is next with no805/backend/GUI clear. |
| HID startup syscall-state sample, 2026-10-30 | Component Apple loader PC; selected host syscall pending | [R27 review](../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/coordinator-review.json) verifies the Apple dyld_sim Universal::isUniversal+19 sample with orig_rax-1/RAX0, not the requested host syscall or a normal return. Qualified71/18 and scoped restoration pass; compatibleSlice+71 remains a stack candidate, and selected hardware entry/caller-return observation is next with no startup/HID/GUI advance. |
| Native auxiliary private runtime and parent exec, 2026-10-30 | Component exposure/unwind passes; parent exec errno2 remains unlocated | [R29 review](../.cache/evidence/native-fullpath-private-runtime-20261030-r29/coordinator-review.json) verifies private read-only exposure and final settled equality, but no raw failing call, missing component or lsd receiving execution. Strict all-write quiet/tracer barriers and metadata-only recovery need qualification before the next instrumented exec attempt; capture121/final122 are separate narrow scopes. |
| Kernel selected backend readiness, 2026-10-30 | Component observer qualified; container debugger rejects nested type before readiness | [R32 review](../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/coordinator-review.json) verifies51/all14 and receiver detach/restoration, but ptype fails before backend-ready or a selected original child. Exact container-debugger type/address readback needs qualification; queue-to-Call ownership and TLS binding remain separate unimplemented joins. |
| Kernel exact debugger and selected boundary, 2026-10-30 | Component type/site readback passes; boundary JSON reader fails before ingress | [R33 review](../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/coordinator-review.json) verifies exact container debugger fixtures3 and strict52/all14, actual send56 and stopped restoration. Final boundary JSON is valid, but failed-read bytes were not retained; complete no-clobber readiness/boundary publication needs concurrent-reader qualification before another capture. |
| Auxiliary restoration and parent exec observation, 2026-10-30 | Component restore controls pass; observer setup stops before parent load | [R30 review](../.cache/evidence/native-parent-exec-path-20261030-r30/coordinator-review.json) verifies capture126/final127 and provider metadata/tree/quiet equality, retaining raw mount inequality across restart. Final self-symlink and later mapped-path filter fixes are preparation; original exec and lsd receiving remain unmeasured. |
| Kernel native rendezvous preparation, 2026-10-30 | Partial qualification; native fixture compiler absent before original launch | [R34 review](../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/coordinator-review.json) retains strict57 and two native fixtures, but missing gcc stops the client rendezvous and prematurely started controller before any original parent/attachment. Root cache correction is later preparation; complete final qualification must precede controller startup. |
| HID selected host receive and caller return, 2026-10-30 | Component recvmsg47 returns12 through authenticated caller; startup unproved | [R28 review](../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/coordinator-review.json) accepts final74/18 and matched call/entry/caller-return, with entry-stack bytes checked but not retained. Three attempts close3/3 with independent restoration; reply header, executed successor, main/startup and GUI remain unmeasured. |
| Auxiliary actual original-path Linux open, 2026-10-30 | Component trampoline-path openat returns ENOENT; missing component unproved | [R31 review](../.cache/evidence/native-parent-exec-path-20261030-r31/coordinator-review.json) authenticates PID63/birth7540791 openat-1/ENOENT and exit126, with qualification128 and independent restoration. Failure-time child root/namespace/component visibility and original Apple execution remain unmeasured; no directory receiving or acceptance clear follows. |
| Kernel selected raw backend ingress, 2026-10-30 | Component56-byte ingress/credentials and matching Call entry; transaction unjoined | [R35 review](../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/coordinator-review.json) verifies ordered native controls then59/all14, complete publication and raw ingress, with selected Call ownership/result/reply/retirement unproved. Same-birth server/lookup readbacks were zombies/TracerPid0, not live-detach proof; stopped restoration passes with existing census/tail limits. |
| HID actual receive successor and raw bytes, 2026-10-30 | Component executed jge target and bounded12 bytes; consumer unobserved | [R29 review](../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/coordinator-review.json) verifies matched call/entry/return/jge0x105095/target0x1050a8 and raw240000000000000003020000, with75/all18 and independent restoration. Observation stops before target execution, and the next consumer, byte meaning and main/startup/HID/GUI remain unproved. |
| Auxiliary direct-open observer progress, 2026-10-30 | Component observer deadline failure; failure-time visibility absent | [R32 review](../.cache/evidence/native-open-visibility-20261030-r32/coordinator-review.json) accepts137/all28 and17-task detach/restoration, while the selected open remains unobserved and parent-progress qualification is missing. Root fixes mutable event snapshots prospectively; R31 ENOENT frontier and all receiving/GUI holds remain. |
| Kernel selected-child authentication, 2026-10-30 | Component ownership observer qualified; selected authentication exceeds ceiling | [R36 review](../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/coordinator-review.json) verifies ordered native controls/59-all14 but139.759s authentication overrun yields no selected publication or handoff. Fresh child179 differs from historical log205; R35 ingress stays farther and bounded phase-authentication is next, without deadline increase or backend/GUI clear. |
| Auxiliary child-only pre-open transfer, 2026-10-30 | Host preparation passes; owner identity and production contract held | [R33 review](../.cache/evidence/native-child-only-open-20261030-r33/coordinator-review.json) verifies143/all28 host checks but owned three tests/six subcases refuse backing identity before selection, with several negative controls masked. Held-descriptor/consumer validation and production load-request rendezvous remain missing; restored/stopped owner passes, no original or acceptance advance. |
| HID first returned-byte comparison, 2026-10-30 | Component comparison executed; jne successor and enclosing return unobserved | [R30 review](../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/coordinator-review.json) verifies the same-invocation CALL/syscall47/return12/length-fallthrough/four-byte comparison and nextPC0x1050cc with qualified76/all18 and scoped restoration. The next jne successor and saved caller return require fresh conditional qualification; startup/HID/GUI/backend/count and all acceptance checks remain unproved. |
| Kernel selected-child stopped mapping validation, 2026-10-30 | Current child authenticated; full-map refusal before publication | [R37 review](../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/coordinator-review.json) verifies65/all14 and current179/birth8036072 selection in99.068s, then changed maps refuse before any selected ownership join. Root retains rejecting buffers prospectively without weakening the check; actual lost extent, stopped backing/site validation,805 and acceptance remain unproved. |
| Auxiliary authored child transfer, 2026-10-30 | Owned transfer passes; production request join held | [R34 review](../.cache/evidence/native-child-backing-contract-20261030-r34/coordinator-review.json) verifies144/all28 host checks and three owned methods/fifteen trace receipts with descriptor-backed identity and parent/worker progress. Root prospectively fixes empty contracts and lost consumer refusal diagnostics; no original, production readiness, receiving or acceptance advance follows. |
| HID chosen-branch and caller observer preparation, 2026-10-30 | Host focused controls pass; strict invocation refused | [R31 review](../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/coordinator-review.json) accepts four focused tests and saved-caller preparation, with strict exit2 caused by wrapper output-name collision before tests and zero originals. Root supplies a disjoint-path invocation for fresh all18/production controls; original readiness and all acceptance remain unproved. |
| Auxiliary production request seam, 2026-10-30 | Authored checkpoint qualified; production request-to-child witness absent | [R35 review](../.cache/evidence/native-production-request-seam-20261030-r35/coordinator-review.json) accepts unchanged-code146/all28 and owned7-method/15-variant detach/reap controls, preserving first146/two errors and restart mount inequality. Originals remain0 under the unconditional guard; authenticated SubmitJob-item/job-object/fork-PID observation is next, while R31 ENOENT and all receiving/backend/GUI holds remain. |
| Kernel stopped-map rejection publication, 2026-10-30 | Original diagnostic lost; corrected preparation retained | [R38 review](../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/coordinator-review.json) accepts one original truncation/emitter-collision failure and separately qualified corrected70/all14, with no original on corrected bytes. Root composes the actual stopped-child rejection/emitter control without relaxing refusal; actual lost extent, selected ownership,805 and acceptance remain unproved. |
| Auxiliary HID comparison successor and receive-hook caller | `.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/report.md`, `coordinator-review.json` | Corrected strict77/all18 and production5 pass, but one original closes1/3 timeout without fresh selected CALL; R30 remains the furthest actual comparison, with jne choice and enclosing return/caller unmeasured. Independent live30-task detach/reap and retained owner/provider10/config17 restoration pass before forced cleanup; next qualify attach-thread/stack and pre-arming coverage, with no Blocker/metrics/acceptance clearance. |
| Auxiliary semantic request static candidates, 2026-10-30 | Static refusal qualified; executed send-to-import edge missing | [R36 review](../.cache/evidence/native-semantic-producer-20261030-r36/coordinator-review.json) accepts165/all29 and owned12-method static/refusal controls, with no executed client/import association or original load. Root prevents refusal-receipt overwrite; fresh qualification and controlled authored send/import observation are next, with all later job/fork/receiving/acceptance holds unchanged. |
| HID authenticated loader attach continuation, 2026-10-30 | Unrelated continuation executed; selected receive ownership unproved | [R33 review](../.cache/evidence/coordinator-hid-attach-continuation-20261030-r33/coordinator-review.json) verifies strict78/all18 and actual host continuation0xf3d28 after authenticated stack CALL context, unrelated to selected receive0x10508c. Pathname, fd object and enclosing caller remain unmeasured; R30 selected comparison and all startup/HID/GUI acceptance holds remain. |
| Kernel live-child selection map drift, 2026-10-30 | Selection refused before stopped observer; exact rejected maps lost | [R39 review](../.cache/evidence/filesystem-identity-composed-map-publication-20261030-r39/coordinator-review.json) accepts fresh70/all14 and one earlier selection-time mapping refusal, with no stopped publication. Root fixes all-phase rejection retention prospectively; qualified stop-before-full-authentication, selected ownership,805 and acceptance remain unproved. |
| HID selected comparison and enclosing receive return, 2026-10-30 | Same-invocation unequal successor and saved caller measured | [Original R35 run](../.cache/evidence/coordinator-hid-comparison-successor-20261030-r35/report.md) captures jne0x1050cc to0x1057b1, ret0x1057ca and authenticated saved caller0x10f46c with RAX12 after strict80/all18 and five production controls. Independent detach/reap and owner restoration pass; later caller consumption, startup, HID and GUI remain unproved. |
| HID original task-self RPC completion, 2026-10-30 | Reply consumed; output259 and RPC status0 measured | [Original R36 run](../.cache/evidence/coordinator-hid-receive-caller-result-20261030-r36/report.md) joins the selected receive to executed ID/length checks, output store259 and operation return0 to dserver_rpc_task_self_trap after strict80/all18 and five production controls. Independent live detach/reap and owner restoration pass; Mach-right validity, later loader initialization, Apple main/startup, HID and GUI remain unproved. |
| Bootstrap descriptor-backed filesystem identity receiving, 2026-10-30 | Packed FSID nonzero; CSI mount-table mismatch keeps VolumeID null | [Original lsd run](../.cache/evidence/bootstrap-descriptor-filesystem-identity-20261030-r1/report.md) receives immutable handoff4d3a67f1 into new bdfip and measures packed FSID[3,1747791406], an actual48-row table without low3, failed preparation, AL1/null VolumeID and registration-10813 after65 qualification checks. Clean detach and accepted provider/metadata/bridge/protected-mount restoration pass; private-unmount EBUSY retires with the candidate namespace, and the executed enumeration route remains to be authenticated. |
| Display current diagnosticd request and candidate receiver, 2026-10-30 | Current candidate inside send/consume interval; transaction identity unproved | [Original R19 run](../.cache/evidence/display-diagnosticd-current-receiver-20261030-r19/report.md) measures original lsd31932 consuming error3 while a fresh launchd_sim diagnosticd candidate executes within its request interval after strict133/133 and bounded readiness coordination. Sender-audit and unique-delivery witnesses remain missing; independent accepted10-provider/687-asset/bridge restoration passes with inherited cleanup refusals retained, and no producer or GUI claim follows. |
| HID genuine backboardd executable entry, 2026-10-30 | Authenticated LC_MAIN reached on final R37 attempt | [Original attempt3](../.cache/evidence/coordinator-hid-original-entry-20261030-r37/report.md) hits original backboardd LC_MAIN0x10000d802 after77.646737s armed, using the existing startup deadline after strict81/all18 and five production controls. All three attempts and failed client-loss controls remain preserved; independent live detach/reap and owner restoration pass, while later startup, HID callbacks and GUI remain unproved. |
| Display diagnosticd sender lifetime association, 2026-10-30 | Live Process/Task audit identity matches receiver; unique delivery open | [Original R20 run](../.cache/evidence/display-diagnosticd-transaction-identity-20261030-r20/report.md) binds original lsd33061/birth8931248 through reciprocal server Process/Task objects to audit PID130/pidversion183 matching the receiver trailer, while lsd consumes error3 after strict134/134 and exact native controls. Sixteen copyins/sends reuse three message addresses, leaving selected Call, dequeue and consumed-reply ownership unproved; independent accepted restoration passes and GUI remains unproved. |
| Bootstrap original mount-table producer binding, 2026-10-30 | Base getfsstat binding supplies zero-FSID table; authored adapter bypassed | [Original R2 run](../.cache/evidence/bootstrap-filesystem-table-producer-20261030-r2/report.md) follows CSI through original libc getmntinfo_r_np and Simulator shim into base host getfsstat$INODE64, count49/fill48; all104064 returned bytes match CSI while runtime FSIDs stay zero beside packed[3,4112590828], leaving VolumeID null and registration-10813. Final67 qualification, actual detach/observer TracerPid0 and accepted restoration pass; later independent PID read is ENOENT, private347 body is not dynamically sampled, and both EBUSY namespace retirements remain explicit. |
| HID continued original startup after Apple main, 2026-10-30 | Main-display diagnostic reached; startup-complete marker absent at bound | [Original R38 run](../.cache/evidence/coordinator-hid-service-startup-20261030-r38/report.md) reaches genuine main, detaches/resumes the same birth and observes149.149063s of remaining startup time; fresh configured stderr reaches StartWindowServer main-display information but no startup-complete marker after strict85/all18 and five production controls. Settled owner restoration passes with two original zombies and forced cleanup retained; an out-of-scope broad suite emits failures then is interrupted, and startup/HID/GUI remain unproved. |
| Bootstrap authored enumeration binding receiving, 2026-10-30 | New getfsstat binding executes; count returns-1 before a table | [Original R3 run](../.cache/evidence/bootstrap-filesystem-binding-repair-20261030-r3/report.md) receives frozen259dbaa0 into bfr3p and executes authored bridge9c8e8b6c at0x7b0, but all seven counts return-1 with no fill; the earlier bundle URL retains packed[13,3418449081], VolumeID AL1/null and registration-43 after69 checks. Independent accepted restoration passes; lower producer/errno and later runtime consistency remain unmeasured, and native NOT_CODESIGNED/unwind failure is a separate context. |
| Kernel explicit enumeration bridge candidate and earlier native failure, 2026-10-30 | Experimental259dbaa0 frozen; native lsd rejects system-container identity | [R42 measured continuation](../.cache/evidence/kernel-filesystem-enumeration-binding-20261030-r42/continuation/report.md) captures original lsd NOT_CODESIGNED98/NSException and an indirect personality target before observed enumeration, while complete readonly259dbaa0 changes only the authored getfsstat bridge export and passes16 focused checks. Controller readiness tests pass after a retained initial failure; accepted state restores independently, and bootstrap R3 separately proves the new binding executes but count returns-1, leaving FSID/VolumeID and GUI unproved. |
| Kernel original lsd System-container lookup, 2026-10-30 | Existing validation staging restores actual path result | [Original R43 run](../.cache/evidence/kernel-system-container-identity-20261030-r43/report.md) captures original lsd137 returning its System-container path after the native controller supplies the existing validator runtime/output settings; the unchanged server records audited IDENTITY replies0 after real validation, without provider or policy changes. Four observer controls and18 controller tests pass, accepted state restores independently, and the later directory-contents errno45 remains a separate unmeasured operation; enumeration, VolumeID and GUI remain unproved. |
| Display selected diagnosticd Call and message lifetime, 2026-10-30 | Selected request reaches queue removal and delivery entry; consumed reply ownership open | [Original R21 runs](../.cache/evidence/display-diagnosticd-delivery-ownership-20261030-r21/report.md) bind original lsd35343 through its live TLS Thread and reciprocal active Call to one message through copyin, send, queue removal, put entry and free, retaining pointer-lifetime guards after strict135/135. Delivery uses a PID/TID-1 worker with an impersonated Thread; its destination remains unjoined to the original receiver buffer and consumed serialized reply, while independent accepted restoration passes with inherited cleanup errors and all GUI checks open. |
| HID original initialization-entry observation after main, 2026-10-30 | Three genuine main hits; selected initialization entry unobserved | [Original R39 runs](../.cache/evidence/coordinator-hid-post-display-init-20261030-r39/report.md) reach authenticated Apple main in three fresh originals but never hit the selected enclosing initialization entry within the unchanged bound after strict85/all18 and five production controls; these runs do not establish the separate R38 main-display diagnostic occurred. Accepted resources restore independently with original zombies and82 namespace gdb zombies retained, so no failed operation, complete namespace reaping, startup or GUI result follows and no fourth unchanged attempt is granted. |
| Bootstrap original getfsstat stale-mount failure, 2026-10-30 | Successful Linux statx exposes row/descriptor mount-ID mismatch | [Original R4 run](../.cache/evidence/bootstrap-enumeration-count-error-20261030-r4/report.md) joins row1451 to opened fd14 whose successful statx reports1455, then actual Simulator producer-70, real errno2-to70 write and public-1 on unchanged259dbaa0; no table or VolumeID success follows. Two attempts retain the fifth-site refusal, pre-attach71 checks and post-run frozen-source fixture/closing72 remain separate, and independent accepted restoration passes with transient membership refusals and candidate namespace retirement rather than reaping preserved. |
| HID original current operation after main, 2026-10-30 | Pending main-thread receive sampled; no post-display cause established | [Original R40 run](../.cache/evidence/coordinator-hid-post-main-live-operation-20261030-r40/report.md) reaches genuine main, resumes untraced for121.484882s and samples recvmsg/orig_rax47 with stopped restart-state RAX-512 and bounded semaphore-wait/kevent/libdispatch frame candidates; these are neither an executed unwind nor a failed receive, and its369 fresh log bytes contain no main-display diagnostic. Strict86/all18 and five production controls pass and accepted restoration is independently verified, while82 prior plus2 new namespace gdb zombies remain and no startup/HID/GUI claim follows. |
| Kernel covered-mount descriptor candidate, 2026-10-30 | Frozen373d7d57 retains visible failures; original count still-1 | [Original R44 run](../.cache/evidence/kernel-filesystem-visible-mounts-20261030-r44/report.md) records31 count calls from one original lsd lifetime, all public-1, after a positive same-table covering-mount proof is added without relabeling descriptors; the explicit pathname-visible domain is narrower than XNU mount-object enumeration and inaccessible or unsupported visible rows still refuse the whole query. The complete readonly373d7d57 recipient is experimental, focused/real stacked-mount controls and independent restoration pass, while signed producer error, first lower failure, fill/table consistency, VolumeID and GUI remain unproved. |
| Bootstrap original consistent table and nonnull VolumeID, 2026-10-30 | Selected namespace/property result passes; file-resource identifier remains open | [Original R5 run](../.cache/evidence/bootstrap-covered-mount-repair-receiving-20261030-r5/report.md) joins signed/public count47/fill47 and101896-byte CSI equality to packed/table FSID[13,1700611636], actual MountInfo ID13 and constructor/CF/FSNode _NSURLVolumeIDKey AL1 with the same nonzero opaque value on frozen373d7d57; type/tag is undecoded and pathname-visible semantics remain narrower than XNU mount-object enumeration. Final78 pre-attach checks and independent accepted restoration pass, while the later FileResourceIdentifier AL0/null/error0 and event-bound1024 leave its producer, registration and all GUI checks unproved. |
| Display original diagnosticd receiver owner and copyout, 2026-10-30 | Selected delivery reaches identified launchd_sim owner and copyout return0 | [Original R22 run](../.cache/evidence/display-diagnosticd-receiver-copyout-20261030-r22/report.md) binds the delivery worker impersonated Thread to original launchd_sim36387/TID36431 with reciprocal Process/Task and lifetime checks, then observes the selected message through copyoutmsg return0 and free after strict136/136. Handler invocation and consumed error3 reply ownership remain unjoined, while automatic and independent accepted restoration pass with inherited managed cleanup errors and GUI checks still open. |
| Display interrupted handler handoff preserved, 2026-10-30 | R22 copyout frontier retained; R23 filtered at three attempts | [Preservation](../.cache/evidence/display-r23-filter-preservation-20261030/report.md) retains two actual installed-layout refusals and a third cancelled run with an original lsd fault and zero selected ownership events; strict137/137/139 and known source generations remain distinct from original success, and automatic/independent accepted restoration pass. Exact Codex filter/brief records and the isolated installation-fixture correction are preserved, while the handler/serialized-reply edge, fault cause and all GUI checks remain unproved with no fourth R23 original authorized. |
| Kernel native filesystem count/fill after private staging, 2026-10-30 | Actual statx-13 corrected in private namespace; original count46/fill46 | [Original R45 runs](../.cache/evidence/kernel-enumeration-first-lower-error-20261030-r45/report.md) join successful O_PATH open then actual descriptor statx-13 to signed producer-13/real errno13/public-1, and resolve that failure by initial nonrecursive private cache projection before Darling startup on unchanged373d7d57; the repaired original returns count46/fill46 and99728 table bytes without suppressing visible errors or changing protected host mounts. Five observer and21 controller checks plus independent accepted restoration pass, while native CSI/packed-URL consumption, VolumeID, registration and GUI remain unmeasured and bootstrap R5 stays a separate namespace result. |
| Bootstrap original Preboot file-resource-identifier failure, 2026-10-30 | Actual pathname open returns ENOENT; registration causality remains open | [Original R6 runs](../.cache/evidence/bootstrap-file-resource-identifier-20261030-r6/report.md) join the selected /private/preboot request to Linux openat-2, Simulator adapter-2, actual errno22-to2 store, public getattrlist-1 and CF/FSNode AL0/null after81 qualification checks; both error-output arguments are NULL, so earlier error0 wording did not sample an output slot. Registration later returns-10817 without a measured causal join, independent accepted restoration passes with transient membership refusals and candidate zombies retained, and no provider-wide or GUI qualification follows. |
| Kernel original native table identity and VolumeID, 2026-10-30 | Exact native CSI table and packed identity reach nonnull property | [Original R46 runs](../.cache/evidence/kernel-native-identity-consumption-20261030-r46/report.md) join count46/fill46 and all99728 CSI bytes to same-URL packed/table FSID[12,3223518976], actual MountInfo getter/store12 and identical nonzero constructor/CF/FSNode VolumeID bits after7 final qualification controls. Two original attempts and independent accepted restoration are retained on unchanged373d7d57, while object type/tag and registration remain unmeasured and bootstrap results stay a separate namespace scope. |
| HID original QuartzCore verifier return and input prerequisites, 2026-10-30 | Actual signature-verifier return0; genuine input dispatch remains open | [Original R43 continuation](../.cache/evidence/coordinator-hid-startup-pending-call-20261030-r43/continuation/report.md) adopts an authenticated current QuartzCore verifier call on descriptor4 and observes both its actual ret and saved caller return0 with5607888 covered bytes; entry and whole-call timing remain unobserved. Strict93/all18 and five production controls pass, while prior R41/R42 measured prerequisite absences, first R43 optimized-frame refusal, independent restoration and86 unchanged historical GDB zombies remain explicit, with no startup, input-dispatch or GUI clear. |
| Kernel original Preboot pathname contract, 2026-10-30 | Translation is correct; final preboot leaf and runtime backing are absent | [Original R47 run](../.cache/evidence/kernel-preboot-path-contract-20261030-r47/report.md) follows the actual selected /private/preboot open through held-descriptor component checks, proving all parents exist and the final leaf is absent in both the owned prefix and read-only RuntimeRoot, then joins open-2, actual errno2, public-1 and CF/FSNode false/null. Ten focused controls and independent accepted restoration pass without fabricated backing, provider or staging changes; registration causality remains unmeasured. |
| Bootstrap original registration error conversion, 2026-10-30 | Existing NSError code-10817 reaches actual outer registration return | [Original R7 run](../.cache/evidence/bootstrap-registration-error-origin-20261030-r7/report.md) observes the actual code getter, OSStatus conversion and R15/EAX copies carrying-10817 through the matched registration frame after86 focused checks, while the earlier Preboot failure returns isEqual false to its flags-building caller. The NSError creator and prior error-output store remain unsampled, so no Preboot causal join or provider repair follows; independent accepted restoration passes with pre-launch marker refusal, transient membership refusals and candidate namespace retirement retained. |
| Bootstrap original registration NSError creation and store, 2026-10-30 | Server item-information status produces the consumed error object | [Original R8 run](../.cache/evidence/bootstrap-registration-error-producer-20261030-r8/report.md) joins actual LSServerItemInfoRegistration-10817 through the executed failure branch to LSMakeNSErrorImpl(NSOSStatusErrorDomain/-10817), its fresh object store, callee AL0 and unchanged-object conversion to outer-10817 after91 focused pre-attach checks. The null fourth argument producer and earlier overwritten error-slot object remain unsampled, no Preboot or backend cause is assigned, and independent accepted restoration passes with the transient membership refusal and candidate namespace-retirement limit preserved. |
| Kernel original FULLPATH preparation rejection, 2026-10-30 | Adapter rejects actual packed-invalid option before directory enumeration | [Original R48 runs](../.cache/evidence/kernel-directory-enumeration-producer-20261030-r48/report.md) follow original lsd directory initialization into common0x8800000a/capacity1084/options0x29, actual FULLPATH guard rejection-45, executed errno45 write/read, public-1 and null Foundation result carrying the same error pointer after12 focused checks. No entry enumeration or provider repair is claimed; two actual originals, separate prelaunch refusal and independent accepted restoration remain recorded, with registration causality unassigned. |
| Bootstrap filtered registration-data capture preserved, 2026-10-30 | Existing cleanup and accepted restoration complete; technical result held | [Preservation](../.cache/evidence/bootstrap-r9-filter-preservation-20261030/report.md) retains exact owned sources,98 recorded qualification checks and the existing original/observer outputs after the Codex filter stop; the already-running controller completes naturally and independent accepted checks verify providers, metadata, assets72/inventory22, exact mounts and no originals/tracers. Technical interpretation and unchanged-brief fallback remain held under provider restrictions, R8 stays the measured frontier, and no registration, provider, metric or GUI advance is claimed. |
| Kernel original FULLPATH packed-invalid repair, 2026-10-30 | Producer/public0 and exact reply consumed; zero-DEVID caller decision is next | [Original R49 runs](../.cache/evidence/kernel-fullpath-packed-invalid-repair-20261030-r49/report.md) receive frozen1ea05f88 and observe producer/public0 for common0x8800000a/options0x29, with the same116-byte path/type/invalid-DEVID reply consumed; original CSI then takes its zero-device branch and constructs NSPOSIXErrorDomain/2 before entry enumeration. Packing/build44, identity15 and observer12 checks remain separate, accepted restoration passes, and truthful DEVID, registration and GUI qualification remain open without fabricated identity. |
| Bootstrap original bundle-helper access failure, 2026-10-30 | Actual read check returns false before bundle creation; null data rejected | [User-authorized R9 original](../.cache/evidence/bootstrap-registration-data-failure-20261030-r9/attempt2-report.md) follows successful node creation/isDirectory into copyCFBundleWithError, whose actual canReadFromSandboxWithAuditToken returns0 for its null-token call and forces null data; the item-information operation then takes its null-argument rejection-10817 after100 focused controls. The earlier Cocoa256 resource error store is separate, the access check internal failing condition/backend remains unsampled, and independent accepted restoration passes without provider changes or GUI qualification. |
| Kernel descriptor-backed guest DEVID reaches original directory consumer, 2026-10-30 | Coherent real registry identity passes zero test; DirEnumOpen root request is next | [Original R50 runs](../.cache/evidence/kernel-truthful-device-identity-20261030-r50/report.md) join held fd17 through the real filesystem registry/client pair[1,433810187] to valid DEVID1, exact116-byte consumption and the original nonzero branch on frozenb35ad03b, preserving stat.dev/FSID coherence and truthful refusals. The next same-directory root request common0xa004000d/directory4/options0x25 returns producer-45, actual errno45/public-1 and DirEnumOpen null before entry enumeration; targeted coherence65/build3/observer12 and independent accepted restoration pass, with registration and GUI unmeasured. |
| HID genuine runtime compositor output reaches Qt, 2026-10-30 | Real progress frames during original SpringBoard startup; Home Screen open | [Original R46](../.cache/evidence/coordinator-hid-original-springboard-output-20261030-r46/report.md) authenticates original backboardd compositor output through SFB/peer/payload to Qt actual paint during the same original SpringBoard startup, with first presentation near+633s and52 received frames; the retained final sequence52 PNG shows a progress bar, while the first PNG was overwritten and direct SpringBoard drawing/Home Screen remain unproved. Real input R44/R45 and strict105/all18 plus five controls remain distinct evidence, the failed hooks and owner fixture correction are preserved, accepted restoration passes with86 historical GDB zombies unchanged, and GUI remains0/4. |
| Display original selected request reaches message object and error handler, 2026-10-30 | Partial copyout/fill/merge/handler chain; reply-thread ownership unjoined | [Authorized R23 original4](../.cache/evidence/display-diagnosticd-receiver-handler-20261030-r23/report.md) observes selected buffer copyout/fill and its libdispatch object retained through the routine804/error3 handler, after148 focused checks; the server impersonates TID41224 while the merge/handler use41438, leaving actual channel-reply delivery and other-thread refill coverage unjoined. The reply path back to lsd is unmeasured, automatic/independent restoration passes with three inherited cleanup errors retained, and no installation, backend or GUI clear is claimed. |
| Bootstrap original access-helper first false condition, 2026-10-30 | Own-token fallback succeeds; actual canonical-path CF resource returns false | [Original R10 run](../.cache/evidence/bootstrap-bundle-access-condition-20261030-r10/report.md) follows the same prepared MobileCoreTypes URL through successful own-token fallback into the exact NSURLCanonicalPathKey CF request, AL0/null and executed branch0x13314 before the real-path or sandbox backend stages; no policy/backend cause is assigned. Focused102 checks and independent accepted restoration pass, while the canonical property lower producer remains unmeasured and the earlier Cocoa256 store remains separate, with no provider or GUI advance claimed. |
| Kernel original directory root packet and legacy fstat mismatch, 2026-10-30 | Actual60-byte root reply accepted and directory opens; entry device mismatch remains | [Original R51 runs](../.cache/evidence/kernel-directory-root-attributes-20261030-r51/report.md) consume the complete backed root request, parserAL1 and nonnull DirEnumOpen/openfd17 on frozen86cbca6b; the actual Simulator339 route reaches legacy fstat64/device58 against guest FSID1 and original CSI stores EXDEV18 before entry enumeration. The outer directory object is nonnull/error0 with type/count unmeasured, targeted70 and observer13 checks plus independent accepted restoration pass, and no enumeration, registration or GUI qualification follows. |
| Bootstrap R11 filtered-source preservation, 2026-10-30 | Held incomplete; accepted state restored | [Preservation and exact attribution](../.cache/evidence/bootstrap-r11-filter-preservation-20261030/report.md) retain run1, failed108-test attempt2 qualification and post-run partial receiving source without accepting a new diagnosis; the original brief stays unchanged and held, previous R9/R23 Claude exceptions are consumed, and GUI remains0/4. |
| Display original lsd installation seeding, 2026-10-30 | Diagnosticd error3 is followed by successful installd registration and seeding | [Original R24 continuation](../.cache/evidence/display-post-diagnosticd-installation-20261030-r24/report.md) executes the null-pipe consumer, successful installd lookup and registration callback/error0, then setSeedingComplete:YES and worker return; no blocking operation is observed through that boundary. R23 channel-thread/reply ownership remains unjoined, later SpringBoard startup is unmeasured, strict116 and independent accepted restoration pass, and GUI remains0/4. |
| Kernel public fstat and first bulk directory request, 2026-10-30 | Original device check passes; actual bulk enumeration returns unsupported45 | [Original R52 run](../.cache/evidence/kernel-public-fstat-identity-20261030-r52/report.md) executes the new canonical fstat bridge on frozen334211c8 and consumes identical144-byte descriptor-backed records/device3 matching root FSID3. The first getattrlistbulk request common0xa004000d/dir4/capacity16440/options0x20 reaches dispatch461 and producer-45, actual errno45/public-1, leaving contents null; targeted69/build5/observer13 and independent restoration pass. No successful entries, registration or GUI acceptance follows.  Later [stat-family component qualification](../.cache/evidence/native-kernel-stat-family-device-20261102-r2/report.md) returns the exact cfprefsd cwd through fast getcwd with coherent device3/3 on frozen66527e47;279 traced syscalls miss the tens target, and [bootstrap independent receiving](../.cache/evidence/bootstrap-stat-family-receiving-20261102-r2/report.md) now consumes the matching1284-byte original preferences reply in2.696s/Mach0 on new bsfr2p; R2 original lsd then returns-43 registering MobileCoreTypes.bundle. [R3 bootstrap measurement](../.cache/evidence/bootstrap-lsd-bundle-node-20261102-r3/report.md) traces that failure to statx-13 on the exposed host analysis FUSE mount; an owned read-only cover in the private server namespace makes volume-ID and volume-URL lookups succeed, after which original registration returns-10817. The cover reverses and providers remain unchanged. Mapdb listener activation and SpringBoard lookup remain unproved. [R5 bootstrap v84 receiving](../.cache/evidence/bootstrap-sandbox-v84-receiving-20261102-r5/report.md) receives the server-only delta into new bsv84p: original lsd Sandbox returns0, bundle/data become nonnull and dictionary validation passes18/18. Registration then waits in diagnostic logging endpoint lookup; no registration return, mapdb listener activation or SpringBoard launch is proved. [R6 diagnostic lookup capture](../.cache/evidence/bootstrap-diagnosticd-lookup-20261102-r6/report.md) measures two CSStore::extend routine804 lookups completing in0.341/0.346s with Mach0/API3 and original launchd_sim missing-endpoint replies. Current and October29 compositions both omit diagnosticd. The final lsd stack reaches localized-string prewarming, with registration return and mapdb activation still unproved; the R5 indefinite receive is not reproduced or explained.  [Bootstrap direct-stderr measurement](../.cache/evidence/bootstrap-diagnostic-mode-removal-20261102-r8/report.md) now passes original lsd bundle registration (MobileCoreTypes,491.238582s, return0) and com.apple.lsd.mapdb Mach-listener activation, followed by the server runloop. The next original declaring-framework lookup fails ENOENT for ManagedSettings.framework; later catalog scans report Applications ENOTDIR and getattrlistbulk45. [Bootstrap filter publication](../.cache/evidence/bootstrap-diagnosticd-filter-20261102-r10/report.md) creates the missing writable Logging directory; original diagnosticd's startup self-client writes the 62-byte filter (mkstemp 14/rename 0), original lsd reads mask 9/control 7 and registers MobileCoreTypes.bundle in 8.755426 s. The next measured Linux openat 257 returns raw -2 for the framework under bsv84p/System/Library/Frameworks/ManagedSettings.framework, while its unchanged runtime directory exists. No second successful bundle registration or mapdb client exchange is proved in that run. [Bootstrap SpringBoard staging](../.cache/evidence/bootstrap-springboard-mapdb-20261102-r11/report.md) decompiles that framework error as tolerated: the extension enumeration continues, and the retained R10 main thread reaches its ordinary idle runloop. No path fix is applied. The next composition adds the original SpringBoard job with all seven previous job bytes and providers unchanged. Original SpringBoard reaches shell initialization but fails to find the main CADisplay after CARenderServer reports unknown service, before any mapdb request is observed. Mapdb serving/4097 clearance remain unproved; no lsd-ready snapshot or GUI acceptance follows. |
| Auxiliary HID original progress and application-catalog failure, 2026-10-30 | Genuine progress persists; SpringBoard reports mapdb lookup and enumeration failures | [Original R47 startup](../.cache/evidence/coordinator-hid-progress-to-springboard-ui-20261030-r47/report.md) retains immutable source/payload/Qt progress frames through one1200-second registration-relative lifetime, with no identified Home Screen transition. Original SpringBoard logs com.apple.lsd.mapdb error3 and application-enumeration failure; its separate pending receive is not joined as the cause. Final passive probe expires/controller1, strict107/all18 and production5 pass, accepted state restores with86 historical GDB zombies unchanged, and GUI remains0/4. |
| Bootstrap original canonical-path mixed FULLPATH producer, 2026-10-30 | Real backing opens/stats; actual combined-attribute guard returns unsupported45 | [User-authorized R11 original run2](../.cache/evidence/bootstrap-canonical-resource-receiving-20261030-r11/report.md) reaches the exact R10 bundle URL on frozenb35ad03b, requests common0xd81f9e0d/dir5/file1/extended0x240/options0x25/capacity1962 and observes backing open/stat success before the FULLPATH guard rejects0x501f9e05 with raw-45, actual errno45/public-1 and canonicalCF false/null. The early code256 object reaches its error slot; domain text stays unread. Fresh108 checks and independent accepted restoration pass; the one Claude allowance is exhausted, no sandbox policy cause/provider success/GUI claim follows. |
| Display original SpringBoard shell initialization, 2026-10-30 | Actual display-transform assertion and natural SIGSEGV after successful seeding | [Original R25 UI startup](../.cache/evidence/display-springboard-after-seeding-20261030-r25/report.md) stages original UI jobs after lsd seeding and reaches SBSystemAppMain/FBSystemShellInitialize; SpringBoard reports SBMainDisplayConfigurationTransformer.m:62 and launchd records natural SIGSEGV before cleanup. The assertion inputs, predicate and fault instruction remain unmeasured; strict128 and independent accepted restoration pass. R23 component gaps remain unproved and GUI remains0/4. |
| Kernel bulk directory enumeration provider, 2026-11-03 | Original Foundation EOF passes; exact catalog scanner mask passes a component probe | [Original R53 run](../.cache/evidence/kernel-bulk-directory-enumeration-20261030-r53/report.md) on frozen9a14d955 consumes actual dot-only EOF and returns nonnull contents/error0. [November3 catalog component](../.cache/evidence/native-catalog-getattrlistbulk-20261103-r5/report.md) decompiles InstalledContentLibrary's common0xa0000009/dir6/options0/16384 request and its abort-on-error branch. V86 adds real names/types, independent child counts and mount status alongside the existing Foundation tuple. One xsim-native run returns CoreServices39/host39 and Applications245/host245, actual EOF and zero error rows; supplemental inode/mode/mtime agree with the read-only runtime. Frozen native-catalog-bulk-v86/snapshot manifest bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c changes only the paired top adapters over v85.45 focused checks pass. Subsequent [bootstrap R13](../.cache/evidence/bootstrap-applications-regular-files-20261103-r13/report.md) consumes this provider through the ordinary scanner after a read-only Applications directory bind: Applications158/CoreServices16 and numApplications174, with MobileSMS registration success. Store persistence stops at getattrlist metadata preflight; no GUI acceptance clear follows. |
| Display original zero-width configuration producer, 2026-10-30 | Same zero bounds reach SpringBoard and fail positive-width predicate | [Original R26 capture](../.cache/evidence/display-transformer-input-20261030-r26/report.md) joins original immutable-display bounds, FrontBoard publication and SpringBoard getter through the same configuration and32zero bytes. Actual pointScale1 and first mode-enumeration count0 precede width0 below2^-52 at branch0xa93cec; upstream metadata/host reply remains unjoined. Observer130 and separate controller14 checks plus independent accepted restoration pass; no geometry repair, signal-cause or GUI claim follows. |
| Bootstrap original Applications regular-file validation, 2026-11-03 | Original lsd registers Applications and scans158; store replacement now stops at unavailable supplementary groups | [Bootstrap R13](../.cache/evidence/bootstrap-applications-regular-files-20261103-r13/report.md) independently receives frozen v86 into owned bar86p. A read-only original Applications directory bind satisfies InstalledContentLibrary's lstat/S_IFREG/size check, mode0100664; original diagnostics build/register com.apple.MobileSMS. Both lifecycles scan Applications158/CoreServices16/Frameworks28/PrivateFrameworks126/ExtensionKit172, numApplications174. Replay captures getattrlist on the existing SystemDataOnly CSStore with options0x25/capacity1310 and native return-45; conditional renamex_np is not reached. Exact masks/path go to the kernel owner. Immutable display composition snapshot6146a6de contains no Apple copies or live database. Full suite2270 passes/40 skips and final focused21 tests pass three consecutive times. No persisted store, SpringBoard consumption or GUI acceptance is proved. November4 [v89 original replay](../.cache/evidence/bootstrap-v89-receiving-20261104-r1/report.md) captures both initial and matched seeded1040-byte/one-descriptor WRITE_OK requests: typed groups-45 at UID/GID1000, syscall284 raw0/per-entry45/public0, replacement/write false and Cocoa513/POSIX13 before rename. Installd lookup0/targetUID1000/nil reply and setterYES are retained; getter unobserved. No swap or persistence pass; strict accepted restoration and independent closing checks pass. |
| Kernel original mixed FULLPATH consumption, 2026-10-30 | Original FULLPATH consumed; writable-store preflight and atomic swap pass a component probe | [Original R54 native run](../.cache/evidence/kernel-mixed-fullpath-repair-20261030-r54/report.md) on frozen83d46f48 executes common0xd81f9e0d/dir5/file1/extended0x240/options0x25/capacity1962 with producer/public0 and the same424-byte packet consumed by original parser and canonical creatorAL1/nonnull. Targeted84/observer16 and independent accepted restoration pass. Bootstrap receiving and outer CF remain unqualified; [current payload hashes](../.cache/evidence/kernel-mixed-fullpath-repair-20261030-r54/coordinator-current-payload-authentication.json) identify repaired bytes despite inherited stale summaries. No registration/nonempty-bulk/GUI acceptance follows. [November3 writable-store component](../.cache/evidence/native-store-replace-getattrlist-20261103-r6/report.md) recognizes CSI common0xd7dfde0d/file0x3601/extended0x350/options0x25/capacity1310 on regular writable-prefix files. One xsim-native launch returns312bytes with masks0x82039e0d/0/0/0x601/0x50, actual fileid/timestamps/mode and data size13/allocation4096; unavailable metadata keeps clear validity bits. The previously empty Darwin syscall488 slot now invokes Linux renameat2: SWAP exchanges both actual inodes and cross-filesystem tests retain EXDEV. Frozen native-store-replace-v87/snapshot manifest d4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366 changes only the host client and paired top adapters; bootstrap original replacement/session-save receiving remains pending. Thirty-one focused checks pass; final full discovery passes2281 tests/40 expected skips, zero failures/errors (2637.538s). No original Blocker, metrics or GUI acceptance change follows. |
| Auxiliary HID R48 provider-filter preservation, 2026-10-30 | Technical hold; exact source/evidence sealed and accepted state verified | [Preservation report](../.cache/evidence/coordinator-hid-r48-filter-preservation-20261030/report.md) retains three controller attempts/four qualification generations and three attributed changed sources matching generation4; no task-completion or acceptance claim follows. Provider10/config17 and retained lifetimes match with no live capture. Historical86 GDB zombies are unchanged;21 new namespace zombies include20 receipt-authenticated and one unattributed lifetime. No new original, cleanup replay, namespace retirement or reaping is claimed; R47 stays the measured frontier. |
| Bootstrap original canonical-property receiving, 2026-10-30 | Repaired combined request returns public0 and actual CF true/nonnull | [Original R12 receiving](../.cache/evidence/bootstrap-mixed-fullpath-repair-receiving-20261030-r12/report.md) on frozen83d46f48/derived25ad679f consumes identical396-byte packets for the exact retained R10 request and later canonical-path URL object, with parser/creator/CF/NSURL true and nonnull outputs. Observer read0xbf then fails before the following path stage, so controller completion/registration stay unqualified; actual live detach is independently verified. Fresh111 tests and independent accepted restoration pass; the separate next R13 brief is filtered before any source/runtime change and remains held, with no provider-wide or GUI claim. |
| Bootstrap original post-canonical registration call entry, 2026-11-01 | Call entry only; return and receive port/peer unknown; capture incomplete | [R13 continuation](../.cache/evidence/bootstrap-post-canonical-registration-20261030-r13/continuation-20261101/report.md) records original lsd521/birth1231310 calling _LSFindOrRegisterBundleNode at CoreServices0xabfdb near+174s; its nested bundle-copy call is unobserved for the remaining306s. The480.1s bounded capture has one event/no observer error, detaches live with TracerPid0 and completed:false. Call return, receive port/peer and whether the wait is inside that call remain unknown; the receive returns0x10004005 only during shutdown. Scalar -length191 at0x13264/0x132a3 and C-string capture only at0x132c0 pass116 exact qualification tests, but the corrected site is not reached live. Run1 starts no original and reverses its refused staging; run2 consumes the one-original normal-speed Claude exception (inner0/884.9s, outer1/985.4s). Automatic final-settled0 does not replace absent independent closing/provider/account/asset/inventory/mount/bridge/retirement checks after the storage hold; fresh original pins are not re-read. Next is the distinct Codex call-return/receive-peer question after storage and owner recovery; no unchanged Claude retry, backend cause, registration success or GUI acceptance follows. |
| Kernel original nonempty bulk consumer, 2026-10-30 | Two real authored entries and EOF consumed by original lsd | [Original R55 run](../.cache/evidence/kernel-nonempty-bulk-consumption-20261030-r55/report.md) reuses unchanged83d46f48, reads real getdents and child metadata, and returns count2/168bytes with both packets parsedAL1 before actual EOF/count0/status2 and nonnull contents/error0. These are declared authored file/directory entries in owned data, not runtime/application catalog content; outer object type/count is unmeasured. Qualification40 and independent accepted restoration pass; no provider, registration or GUI claim follows. |
| Display original CADisplay getter/storage binding, 2026-10-30 | Real class, getter targets and _impl pointer joined; metadata producer unmeasured | [R27 original evidence](../.cache/evidence/display-zero-bounds-metadata-20261030-r27/report.md) binds original CADisplay availableModes/bounds and live _impl to the same zero-width configuration and assertion. Three captures across two lifecycles retain one25-event component result, one cleanup-overlapping0-event capture and one readiness observer error; final executable-mapping correction passes136 offline checks but is not attached. Automatic and independent accepted restoration pass; no host-reply, geometry repair or GUI claim. |
| Kernel genuine runtime directory records, 2026-10-30 | Original lsd consumes four genuine entries through explicit read-only projection | [R56 measured run](../.cache/evidence/kernel-runtime-directory-consumption-20261030-r56/report.md) records bulk4/272 identical bytes, parserAL1 for _CodeSignature, SystemIntents, Info.plist and PkgInfo, then actual EOF0. The real immutable app directory is diagnostically bound at the owned database pathname; unprojected catalog discovery/registration remain unmeasured. R54 provider unchanged;44 qualification checks and independent accepted restoration pass, both projection views reverse. |
| Display original CADisplay metadata update and immutable publication, 2026-11-01 | Update transport returns0 but storage stays empty/zero; reply validation/application unmeasured | [R29 original evidence](../.cache/evidence/display-earlier-storage-publication-20261101-r29/report.md) joins29 events/43 live site validations through construction, update request0x9d28, immutable-copy publication and the same failing configuration. The488-byte complex reply returns through transport0; no executed validator or field application is established. Exact138/138 pre-attach checks pass, with the short power socket connected before original startup. Accepted restoration and independent687-asset checks pass; cleanup-deadline, managed-removal and cache-export I/O limits remain recorded. Natural exit signal, geometry repair and all four acceptance checks remain unproved. [R28](../.cache/evidence/display-cadisplay-storage-update-20261030-r28/continuation-20261101/report.md) remains the earlier getter-only capture with its disconnected-socket limitation; full frozen suite validation is separate. |

| Display corrected SFB listener and installed allocator, 2026-11-02 | Three remote allocations succeed; backboardd starts at 1170x2532; SpringBoard reports mapdb connection error 4097 | [R32 owned replay](../.cache/evidence/display-iosurface-padding-installed-20261101-r32/report.md) reuses R31 frozen sources, qualification and candidate server. The listener advertises 1170x2532/scale3/refresh14388 and creates Apple's swapchain. IOSurface.Remote method 2 returns 0 three times with 12320768-byte increments; its log omits request dimensions, corroborated by original backboardd's matching display/framebuffer diagnostics and startup completion. No allocation-failure or zero-main-screen diagnostic appears. SpringBoard's BKSDisplayServicesStart return, CADisplay mode count and rectangle remain unmeasured: the existing observer records zero selected events, unsigned-conversion overflow and detach. Original SpringBoard's mapdb connection fails with error 4097 and enumeration returns zero apps. Automatic and independent accepted restoration pass ten providers and 687 assets. All four acceptance checks remain unproved. |
| Display original migration check-in, 2026-11-03 | Seeding and original shell check-in pass | [R6 original lifecycle and targeted job replay](../.cache/evidence/display-migration-complete-20261103-r6/report.md) retain installd lookup0, lsd174 apps/setSeedingComplete:YES/header1, backboardd reply/error0, SpringBoard completion/NSError0 and shell status2 on unchanged v87. The first completion falls in a documented observer gap; the replay captures its arguments directly. Persisted-store receiving remains separate. |
| Display original SpringBoard application enumeration, 2026-11-03 | Consumed application records pass | [R6 SpringBoard4072](../.cache/evidence/display-migration-complete-20261103-r6/report.md) logs161 distinct added records, including com.apple.MobileSMS, com.apple.Preferences and com.apple.mobilesafari. This consumed-record count is not a raw LSEnumerator batch return; lsd's separate catalog total is174. |
| Display original CPU render and allocator presentation, 2026-11-03 | Component path observed on three allocator surfaces | [R7 decompile and original replay](../.cache/evidence/display-render-present-20261103-r7/report.md) join2887 CA::OGL::SWContext renderer entries to allocator mappings+4096/stride4864 and2873 successful SFB submissions on IDs1376257–9. The three received contexts belong to backboardd103 or client430 and bind to display1; they do not establish a SpringBoard frame. SFB and Qt match sequence2873/payload aeae40e7. |
| Display SpringBoard render submission and acceptance check3, 2026-11-03 | Server panic prevents the post-commit capture; check3 remains open | [R7](../.cache/evidence/display-render-present-20261103-r7/report.md) corrects R6's QuartzCore0x11adee entry to a static context sweep, not proof of a submitted context. The replay captures no SpringBoard migration reply or actual send0x11ed88 before darlingserver panics in semaphore_convert_wait_result (ELF0x17c9c0, panic0x17ca29) and exits by SIGABRT. Clients report internal RPC-111; the bad wait value/caller remain unknown. Qt shows the Apple logo and progress bar. No acceptance check clears. |

No SpringBoard-originated screen or iOS application frame has been captured. A passing command-line
probe or a compiled display bridge is insufficient evidence of a Simulator boot.

The signature adapter validates SHA-256 page integrity and the covered range.
It does not implement Apple's certificate trust policy. Its patcher checks the
original Darling x86_64 loader prologue and writes a separate binary. The Apple
runtime files remain unchanged.

## Current blockers and ownership

Use the [current index](metrics/current-blockers.md) for current assignments and
each owner's Status for its live prefix. The ownership snapshot below is
historical and retains its original evidence and scope.

### Historical ownership at the partial-rectangle replay

At that time bootstrap retained composition `2a9ad2c5` on `bootstrap-v7p-prefix`,
configuration `device26-bootstrap-v7p/ui/configuration-numeric`, overlay
`bootstrap-v7p-overlay` and shared v42 data. It combines accepted `227055fc`,
kernel memory-entry release `f9badbb4` and frozen partial-rectangle listener
handoff `4809c9d6`. Listener `020db828 --display-name LCD` changes; Indigo
`58441f0a` and IOSurface `076fb4fb` remain unchanged. After the measured server
panic, recovery retains those bytes on the same prefix, with server container
3446475/host 3903344/start 17674027. Host power bridge 215275/start 5065655,
bus `:1.4848` and its inhibitor reconnect. The accepted v75 prefix and stopped
v76 prefix remain preserved. The latest evidence is
`.cache/evidence/bootstrap-v76-partial-rect-20261023-r2/final-summary.json`.

Historical UI blocker: original SpringBoard loses its compatibility server during
data migration when darlingserver panics in `semaphore_block`. The original
backboardd partial-update passage and filling progress bar are verified, but
migration has not completed and the requested 1,600-second window is not met.
The earlier direct BacklightServicesHost assertion through
`_prepareBacklightServices` remains an unproved later gate on this composition.
The panic's actual wait result and original caller remain uncaptured; kernel
receives the exact records in `kernel-panic-handoff.json` beside the evidence.

At that time preference persistence was also unresolved. In the earlier preference round,
cfprefsd's two captured writes receive raw -78 from
`__sandbox_ms("Sandbox", 12, {fd, 0x102})`, delete the empty plists and reply
`Path not accessible`. The newest passive record again has 74 cfprefsd
create/delete cycles and no persisted completion. It does not capture their
failing call. The kernel diagnostic authenticates the accepted server's static
call-2-only branch; the independent review finds no justified call 12 backend
(`.cache/evidence/native-sandbox-contract-review-20261022-sol-r2/report.md`).
Keep ENOSYS and existing authorization behavior. The preference round's
SpringBoard survival remains unexplained.

Earlier host scans found three live processes in `xsim-native`, four live and
77 defunct in `xsim-native-aux`, no live server or tracer in either, and the
same display server host 188323/container 164/start 128354. This round makes no
changes in those domains and does not independently rehash their installed
files or establish continuity of temporary helper lists. The kernel round
`native-workloop-lifecycle-20261022-r1` previously retired the orphaned p74b
server and v74 host bridge by exact identity. The only host power bridge in
the new inventory is bootstrap's.
Commit `0d18753` still preserves the stopped r5b task's 12 recovered files as an
unqualified checkpoint
(`.cache/evidence/native-kernel-v74-authenticated-checkpoint-20261022-r1/summary.json`).
Test discovery and default adapter builds from this checkout include that
unqualified code. The accepted kernel container `xsim-native` runs no
darlingserver. Display runs its own server, container 164/start 128354, on
`display-handoff-prefix-v3`.

Earlier: bootstrap owned `bootstrap-ui-replay-v70-prefix` on provider `a365f493`,
server container 1658756, host 3406975/start 8940172. Its replays stopped at the
process-ID capture limit during data migration, after a burst of one new Linux
thread per delivered workloop event
(`.cache/evidence/bootstrap-burst-creation-20261022-r1/final-summary.json`).

Earlier: bootstrap owned `bootstrap-ui-replay-v69-prefix` on provider`4028fec0`,
server 1876096/start 4467226. Its listener served six backboardd generations, which
still trapped after swapchain creation; v70 later clears the measured SystemWake
power-registration failure. The seventh HID wait and historical SpringBoard
nil-CADisplay gate remain separate in [bootstrap progress](bootstrap-progress.md).

Earlier: bootstrap owned `bootstrap-ui-replay-v68-prefix` on composition `20b83771` and server 574538/start 3984685.
There, each restarted backboardd whose check-in reached a listener that already had a client stopped the listener and
exited with SIGILL (`.cache/evidence/bootstrap-main-display-name-v68-r1/measured-summary.json`).

Earlier: bootstrap owned `bootstrap-ui-replay-v64-prefix` and its matching overlay, with
active configuration `device26-bootstrap-ui-replay-v64/ui/configuration-numeric`.
It uses frozen full composition `6c57465e`, which is `3a6e492f` plus the kernel
unbound synchronous-IPC attach release `67bc8a9c`. darlingserver
(`2fb865a6`) and the host and overlay `libxsim_kernel` (`4a4f8b43`,
`f430671e`) differ. It keeps the unchanged 72 bridge payloads, the exact v42
device data and the original device UUID. Server 1598223/start 1611717 has
persistent regular output sinks and an eight-process pre-UI baseline, plus the
in-container runtime FUSE daemon 371451. The v63 prefix and overlay and the
rollback archive
(`.cache/evidence/bootstrap-runningboard-sync-ipc-v64-r1/rollback-host-provider.tar`)
are preserved, and the v63 server is shut down.

Earlier blocker (v64): in original runningboardd, the synchronous-IPC registration
attaches, but that workloop's next worker thread cannot become its servicer.
Our adapter's BIND is refused with ENOTSUP 45 (record branch 8), so that
loop's callback is skipped (kernel workstream). Evidence is
`.cache/evidence/bootstrap-runningboard-sync-ipc-v64-r1/measured-summary.json`.

Earlier: bootstrap owned `bootstrap-ui-replay-v63-prefix` on composition
`3a6e492f` and server 1234601/start 1297128. There, original runningboardd
trapped with SIGILL because the registration's target loop had no active
callback and no servicer
(`.cache/evidence/bootstrap-runningboard-sync-ipc-v63-r1/measured-summary.json`).

Earlier: bootstrap owned `bootstrap-ui-replay-v62-prefix` on composition
`25942cb8` and server 682500/start 911554, where the same trap's refusing branch
was not captured (`.cache/evidence/bootstrap-ownership-v62-r1/measured-summary.json`).

Earlier: bootstrap owned `bootstrap-ui-replay-v61-prefix` on composition
`34089d60` and server 44133/start 118084. There, original runningboardd trapped
with SIGILL because the ownership-wait kevent returned EACCES
(`.cache/evidence/bootstrap-task-name-v61-r1/measured-summary.json`). The
paragraphs below are earlier history.

Earlier: bootstrap owned `bootstrap-ui-replay-v54-prefix` and its matching overlay,
with active configuration `device26-bootstrap-ui-replay-v54/ui/configuration-numeric`.
It uses accepted kernel `2ef48088`, the unchanged72 bridge payloads, exact v42
device data and original device UUID. Frozen numeric helper selects real Darwin
UID/GID1000; Linux host credentials remain root. After intentional unchanged-prefix
recovery, server1303754/start3193483 and baseline host1303769/start3193486 use persistent regular output sinks. The new
inner PID namespace is a recovery reset, not a high-PID cap fix. The v53 and earlier
prefixes remain preserved; their former installed provider composition must
not be assumed after this owned adoption.

The original Sandbox query, modern lookup/send, listener activation and authenticated
check-in succeed. RunningBoard resolves SpringBoard's actual PID and asks original
launchd_sim for its properties with routine 712. That manager queries its requestor
RunningBoard's code-signing status and receives success with flags 1. The required
platform-binary bit 0x04000000 is absent, so the original helper returns false and
the manager serializes error 144. The earlier nil resolver and peer cancellation
follow this measured denial. Truthful status tied to the requestor's executed
image and actual task audit generation is the next backend boundary. Current
evidence is in [bootstrap progress](bootstrap-progress.md). Historical `0d208403`
preserves the earlier raw-78/public-1/errno78 Sandbox failure; it is not the
installed result. A fresh read-only baseline check preserves the same nine live
processes and all 16 installed and 72 bridge hashes at
`.cache/evidence/bootstrap-status-readiness-r1/summary.json`. Its frozen capture
`ccc04e34` also retains the final exact-baseline inventory. This is unchanged
owner readiness, with no original replay or provider adoption. All four Simulator
acceptance checks remain false.

The bootstrap starter now appends server output to a persistent regular file
and verifies its type and inode through both inherited descriptors. The first
replay's server died from SIGPIPE with pipe output descriptors; the exact
faulting write is unobserved. Owned recovery leaves provider bytes, prefix and
device data unchanged, and the corrected server survives the second original
run. Preserve that server and its log for further measurements.

### Snapshot handoffs and historical boundaries

Owners can run `python3 tools/verify_snapshot.py SNAPSHOT_DIRECTORY` before
announcing a frozen handoff. It uses the bootstrap runner's read-only schema,
path confinement, SHA-256 and file-mode checks. The manifest must explicitly
state `runtime_apple_files_modified: false`. A metadata-only correction uses
a new frozen directory with identical payload bytes and preserves the live
prefix. This packaging check does not establish runtime acceptance.

The original iOS command now passes libSystem initialization and performs its
real filesystem operation. The version-5 kernel callback translation,
Simulator host initializer bridge, real unfair locks and required runtime-root
environment resolved the observed initializer failures without changing
Apple's framework files or falsifying a macOS version. The original launchd_sim
also reaches its actual main entry in an isolated bootstrap container. It then
required named-workloop kevent_id behavior beyond the default kqueue/workqueue
backend. The separate [workloop module](workloop-progress.md) now passes the
installed simulator route, and original launchd advances into configuration
initialization. Its captured next fatal message was `no bootargs string` because
the compatibility kernel lacked kern.bootargs. [The boot-argument module](bootargs-progress.md)
and new numeric registry now pass through actual Apple libc. The next bootstrap
attempt passes original configuration parsing after its missing temporary
parent directory was supplied. The scoped host-trampoline SETEXEC adapter now
applies the real bootstrap-port action; the unchanged holding tank receives
MIG 708 and returns complex reply 808. Original launchd_sim reaches
dispatch_main and answers a genuine bridge request 703 with reply 803 and
error `0xc003`. Host endpoint registration (MIG 703, operation 4) into the live
child's iOSUser domain now succeeds through the unchanged `liblaunch_sim`: the
child returns the forwarded host-bootstrap send right and a message round-trips
through it. The `launchd_sim` simulator-domain policy grants operation 4 iff the
caller holds `com.apple.private.xpc.launchd.app-server`/`storage-mounter`
(fetched via `csops` `CS_OPS_ENTITLEMENTS_BLOB`) or its audit uid equals the
child's `getuid()`; Darling implements no `csops` entitlements blob, so the fix
runs the registrar at the same real Darwin uid (0) as the child, satisfying the
uid branch with genuine identity state and no fabricated entitlement. The
entitlement branch, required for the eventual non-root host service, still needs
a Darling `csops` cross-process implementation. Original job staging now uses
the original device geometry, HID bundle directory, explicit Child environment
and RootedSimulatorPath for already rooted executables. Selecting only original
on-demand notifyd/cfprefsd jobs lets both System and iOSUser import phases finish
on v5; error134 is expected rejection of the opposite session's jobs. A separate
RunAtLoad attempt reaches RunningBoard's actual launch transition on a correctly
registered named dispatch callback. V5's Darling _sys_posix_spawn calls its null
posix_spawn_prepare entry at offset0x70 before fork. Accepted v7 now observes the
genuine libc initializer and invokes its supplied callbacks with the documented
libSystem-only flag. All18 component gates plus BANK lifetime pass on one server.
The original v7 warm retry completes both domain imports and logs SPAWNED for
RunningBoard and distnoted. Linux maps identify the unchanged xpcproxy_sim in
both new children. The children later exit with SIGABRT and the original parent
disappears; neither daemon main nor its lifecycle has been verified.

Bootstrap's earlier v6 experiment runs the 35-file frozen display handoff on
one owned server. Its original on-demand child and host tasks survive more than
12 minutes, and the original uid0 endpoint roundtrip completes in0.452s, but
all three anonymous host registrations later return1102. Paired actual manager
queries and Linux process states now establish launchd's genuine ten-second
per-user idle shutdown, including in the UID0 control; the host listener rights
remain alive. Ordinary managed host jobs add the source's normal runtime
references. Display's frozen v2a production IOSurface/SFB/continuous Indigo
hosts and their real per-user manager pass public/raw/transferred-context
lookups immediately and after22 seconds. An unchanged original platform-7
consumer also resolves IOSurface. Accepted v9 now creates a real event-manager worker and delivers the public
Mach-receive callbacks for host and platform-7 clients. Exact manager
priority/TSD state, actual polling and both 25-second delayed-dispatch modes
are verified. Display's frozen host string-wire add-on crosses original IOSurface
allocation and verifies 256 diagnostic pixels in Qt. The historical v9 teardown
aborted with a saved-reply collision. Provisional loader v11 preserved the
same server through managed-host removal and a subsequent Mach RPC, but its
acceptance was held when short sleeps and the BANK survivor stalled. Accepted
v12 corrects the separate wait-publication race and termination lock ordering.
All 18 gates, real short sleeps and BANK111/111/0 pass on one server; independent
display allocation, host absence and continuing Mach RPC also pass. The original CALayer/CoreGraphics/IOSurface/SFB path
also delivers 256 correct diagnostic pixels, but its client exits11 at the
reuse-fence wait before later CF cleanup. Original HID opens virtual services
then faults with SIG11 before any verified input callback. Its current original
dispatch callback registration is captured; the faulting workloop route remains
unresolved. No SpringBoard,
iOS app or input acceptance exists. Bootstrap's genuine-root v8 endpoint roundtrip and all three
managed host lookups through the original child's context passed, with actual
right identity and reference cleanup checked. Its inherited libkqueue mutex
stop is resolved by accepted v10. Accepted v13 now supplies real dataless
attribute storage and truthful unsupported policy errors. The historical v13 RunningBoard xpcproxy waits for its parent's process-filter
registration, which returns ENOTSUP45. Accepted v14 moves both RunningBoard and
distnoted into their actual original main functions, verified by live frame
chains and matching original text. Their lifecycles and the System/iOSUser
imports remain unfinished. Original unload exits 0 after 20.28 seconds but kills
the owned server with SIGSEGV and leaves daemon/host survivors. Exact evidence
and the frozen reproduction inputs are recorded in
[bootstrap progress](bootstrap-progress.md). The receive timer
correction also passes actual finite-to-infinite and MIG418-to-eight-second
receive checks.
[Bootstrap progress](bootstrap-progress.md) records the exact calls, replies
and current isolated state. Original UI jobs remain staged and inactive.
Separately, original XPC now passes BANK_CREATE and requests actual named-workloop
Mach polling with a 32KiB receive region; that richer route now passes its
installed public simulator and combined-lifetime gates. A complete simulator
bootstrap and GUI boot remain unproven.
The native kernel work owns Mach client exports, provider/table integration,
the audit identity patch and live
`xsim-native` container. Apple's dyld_sim needs
an iOS Simulator library;
Darling's host dyld needs a macOS library. Separate builds and the overlay at
`/mnt/DATA/xsim-linux-cache/ios26-native-overlay` now let the actual loader pass
the event-link exports. [The ABI inventory](runtime-abi-inventory.md) records
the historical kernel subset and the broader provider scan. Initial system
coverage excludes Foundation, C++, Swift and bootstrap framework dependencies;
it cannot establish runtime completeness. A separate C++/ABI/unwind snapshot
verifies the ten previously excluded Objective-C imports against the supplied
Apple libraries, with no strong binding gaps in that bounded closure. Native
exception/unwind behavior remains unverified. The recursive Foundation and
bootstrap scan now covers 1,455 images and 822,864 ordinary bindings with no
strong name gaps in the frozen provider model. Seventeen absent weak names,
five unavailable weakly loaded providers with 72 weak imports, and special
namespace bindings remain explicit. [The provider inventory](runtime-provider-inventory.md)
records its scope and image identities. Actual mapped files and implementation
behavior still need runtime verification.

The native display work owns the graphics host services and display/input
bridge. Auxiliary HID owns `xsim-display-aux` and its independent prefix,
overlay, server, Qt/Indigo sockets and power bridge. Its current paths and
measured lifecycle are in [display HID progress](display-hid-progress.md).
The existing `xsim-display` owner and bridge2975466 remain protected. The current Apple IOSurface client needs `com.apple.IOSurface.Remote`
and simulator-to-host XPC routing. Sixteen same-surface SFB presentations now
pass with real consumer reuse fences, normal CF cleanup and exact final
pixel checks; a held fence produces the expected timeout. The result proves transport,
but no runtime or SpringBoard frame exists. [The bootstrap graph](runtime-bootstrap.md)
records launchd_sim configuration, service paths and namespace requirements.
Reproduction work owns execution in the separate `xsim-bootstrap` container,
the BANK manager and task-death IPC patch;
native kernel work retains exclusive ownership of `xsim-native` and its prefixes.
Host CoreSimulator also requires
OSLog and Swift Foundation exports absent from the installed Darling userland.
That is evidence against assuming the extracted host Simulator app can launch
before these interfaces are implemented.

The reproduction work owns this document, README, source preparation, build
containers, the isolated bootstrap configuration/container and their checks.
It freezes proven providers before installing them in its own container and
does not replace another owner's live kernel server. Keep the active runtime and its prefix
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

## Local XNU source reference

The user-provided checkout `/home/sal/repo/apple-oss-distributions/xnu` is
available for read-only kernel contract research. On 2026-10-13 it is clean,
on branch `main`, at commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`,
tag `xnu-12377.1.9`. This is a reference checkout, not a pinned build input
or proof that its version matches the running Simulator. Do not pull or
modify it as part of provider builds; record the exact revision when using
its semantics as evidence. The build inputs above retain their existing pins.

Host decompilers (Ghidra, Hopper, IDA Free, Binary Ninja, rizin), dyld
shared cache tools (ipsw, ktool, LIEF), tracers (gdb, bpftrace, perf, rr),
the analysis venv and the darling-cocotron reference clone are listed with
verified versions in `docs/host-tooling.md`.

The user-provided GNUstep `libs-quartzcore`, `libs-base` and `libs-xcode`
checkouts, with current and future uses and revision pins, are listed under
[GNUstep references](host-tooling.md#gnustep-references).

[The Apple Wiki](https://theapplewiki.com/wiki/Main_Page) is a community
Apple-platform reference for devices and software. The read-only XNU checkout
above remains our source for kernel semantics.

### Research references and architecture stages

The current target is the original Intel iOS 26.5/23F77 Simulator on this
x86-64 Linux machine, with SpringBoard in Qt and real input. After it meets
the four acceptance checks, the user intends to investigate Xcode 27 and an
ARM Simulator on the same machine, possibly with ARM-to-x86 translation.
That future stage has no qualified translator or runtime here. ARM64e
comparisons inform research questions; they do not prove Intel behavior.

- [Sigreturn's sandbox article](https://sigreturn.com/blog/ios-sandbox/)
  and [Apple-internals index](https://sigreturn.com/blog/) are third-party
  background. The sandbox article supplies no passthrough-access call 12,
  fd/mode `0x102`, parent-vnode or current-context contract for cfprefsd.
- [Lelegard's ARM64e note](https://github.com/lelegard/arm-cpusysregs/blob/main/docs/arm64e-on-macos.md)
  records M1/Ventura experiments and explicit speculation.
  [Apple's PAC guidance](https://developer.apple.com/documentation/security/preparing-your-app-to-work-with-pointer-authentication)
  distinguishes supported-hardware ARM64e testing from Simulator testing.
- [Theos docs](https://theos.dev/docs/) and its
  [ARM64e deployment history](https://theos.dev/docs/arm64e-deployment), plus
  local `/home/sal/repo/theos/theos` and `/home/sal/repo/xtool-org/xtool`, are
  build, ABI, signing and deployment references. Their inspected target
  settings name Intel Simulator architectures. They establish no ARM-to-x86
  runtime translation or CADisplay solution. xtool's SDK recipe edits
  extracted Apple platform metadata and is not adopted under our preservation
  rule. Reference repositories remain read-only to project work.

[The bootstrap assessment](bootstrap-reference-assessment-20261022.md) pins
source revisions, hashes and line citations, records concurrent xtool source
drift, and links the verified terminal ARM64e kernel research. That comparative
handler selects parent-vnode write authorization using the current thread's
context for `0x102`; Intel applicability and the same-image gateway crosscheck
remain unproved. Keep ENOSYS and the stop on backend implementation. No gate,
metric or acceptance check changes.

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

The original DMG lives on the external NVMe partition `/dev/sdb2` (XFS, UUID
`e68d6ba3-d975-474d-b87d-c01031d6341e`, label `MacVM`), at
`/media/sal/MacVM/home/sal/Downloads/iOS_26.5_Universal_Simulator_23F77.dmg`
(10597197700 bytes, SHA-256
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`).

2026-10-31: the partition was given the label `MacVM`, so it now mounts at
`/media/sal/MacVM` instead of `/media/sal/e68d6ba3-d975-474d-b87d-c01031d6341e`;
the old path no longer exists and has no compatibility symlink. The DMG hash
was re-measured at the new path and matches the pin. `xsim-native`,
`xsim-bootstrap`, `xsim-display` and `xsim-display-aux` were recreated with
`tools/recreate_container_mounts.py`: each old container was committed to
`xsim-preserve/<name>:pre-macvm-20261031`, kept as `<name>-pre-macvm`, and
recreated under its original name, hostname and config with only the
`/runtime-image.dmg` bind source changed. Every path listed by the old
container's `docker container diff` was confirmed present in the new one, and
`/runtime-image.dmg` read 10597197700 bytes inside each; all four were left
Exited. No darlingserver or Apple process was started. `xsim-native-aux`
binds a cache copy of the DMG and was not touched. Evidence: `.cache/evidence/container-macvm-recreate-20261031/`.

2026-10-31 (evening): the large cache moved from the internal disk to the
external HDD `/dev/sdc1` (btrfs, UUID `d13ed447-97d8-4cb1-9d01-dcf36b7ee6b6`,
mounted at `/media/sal/Expansion`, directory `xsim-linux-cache` with zstd
compression; 1.43 TB of data in 161 GiB on disk). The copy was made with
`rsync -aHAXS --numeric-ids` while every container was stopped (5 h 4 min), and
a second dry run listed zero differences. On the host
`/media/sal/Expansion/xsim-linux-cache` is bind-mounted at
`/mnt/DATA/xsim-linux-cache` (`.cache/large` still links there), so that name
stays canonical for tools, prefixes and the absolute links inside the cache. A
symlink was tried first and rejected the same evening: the debugger observers
match the configured binary path against `/proc/<pid>/maps`, which reports the
resolved path, and 47 observer tests failed with `StopIteration` until the
bind mount replaced it (`observer-test-after-bind.txt`). The bind is not in
fstab by the owner's choice; `tools/recover_environment.sh` now refuses to
start containers until it is present. All five containers (`xsim-native`,
`xsim-native-aux`, `xsim-bootstrap`, `xsim-display`, `xsim-display-aux`) were
recreated with `tools/recreate_container_mounts.py` so their cache bind source
is the Expansion directory, target unchanged; each was committed to
`xsim-preserve/<name>:pre-expansion-20261031` first, started once, read
`runtime26-original-readonly.dmg` at 10597197700 bytes through the new bind,
and stopped. The `-pre-macvm` and `-pre-expansion` backup containers were
deleted; the preserve images stay because they are the live containers' base
layers. The old copy on the internal disk was renamed to
`/mnt/DATA/xsim-linux-cache.pre-expansion` and its deletion started the same
evening (result in the evidence directory). Runs need both external drives
mounted; without Expansion the containers' bind source is missing and `docker
start` fails with "bind source path does not exist", and without the host bind
mount the recovery script stops before starting anything. No
darlingserver or Apple process ran. Evidence:
`.cache/evidence/cache-expansion-switch-20261031/`.

2026-11-01: cache returned to the internal disk. The Expansion HDD
(`0bc2:2037`, bus-powered at 896 mA on the same self-powered USB hub as the
MacVM NVMe enclosure, USB path `2-3.2`) began failing at 08:53 with UAS
resets, 180-second command timeouts answering "Logical unit is in process
of becoming ready", and btrfs forced its filesystem read-only at 12:52. By
16:00 it completed no reads at all and every process touching the bind
mount sat in uninterruptible sleep. The owner asked for everything to move
back to `/mnt/DATA` and for the containers to be stopped; all five were
already Exited. Done on the host (root through
`docker run --privileged --pid=host ... nsenter -t 1 -m`, the same path the
10-31 bind used): lazy-unmounted the two host apfs-fuse mounts, the bind
and `/media/sal/Expansion`; set the runtime `usb-storage` quirk
`0bc2:2037:u` so the drive re-enumerates under `usb-storage` instead of
`uas`; re-authorized the device and later power-cycled its hub port. Each
time the drive spins up for 100 s, answers READ CAPACITY, then reports
"Spinning up disk" again and cannot read sector 0, so no copy could start
from software alone; a direct motherboard port or a powered connection is
the owner's physical step. `tools/restore_cache_from_expansion.sh` (test
`tests/test_restore_cache_from_expansion.py`) runs detached as the
`xsim-cache-restore` container in the host mount namespace: it waits for
the Expansion UUID, mounts it read-only, and repeats
`rsync -aHAXSx --numeric-ids --partial` from
`/media/sal/Expansion/xsim-linux-cache/` to `/mnt/DATA/xsim-linux-cache/`
(the internal btrfs disk, `compress=zstd:3` in fstab, 674 GiB free for the
161 GiB compressed tree) until a pass exits 0 and a dry-run comparison
lists nothing; receipts go to `/mnt/DATA/xsim-cache-restore-logs/`.
On a direct motherboard port the drive read cleanly: attempt 77 copied for
2 h 21 min at about 170 MB/s, attempt 78 picked up the remainder in 86 s,
and the dry-run comparison listed zero differences at 20:06 local
(`result.json`, `verify.txt`, `attempts.tsv` copied into the evidence
directory). The internal copy of `runtime26-original-readonly.dmg` hashes
to the recorded pin `e27aaecf...4a29` (`internal-dmg-sha256.txt`). The
Expansion filesystem was unmounted afterwards and is no longer needed.
`tools/recover_environment.sh` refuses to start anything until that job's
`result.json` says complete, and refuses a bind mount at the cache path.
The five containers were recreated with `tools/recreate_container_mounts.py`
mapping `/media/sal/Expansion/xsim-linux-cache` to
`/mnt/DATA/xsim-linux-cache` (tag `internal-20261101`, backups
`<name>-pre-internal` kept, each started once, read the DMG copy at
10597197700 bytes, stopped; `recreate/result.json`). The first attempt
refused before any change because the MacVM drive had been unplugged with
the hub (`recreate-attempt1-macvm-absent/`). `xsim-native` is now
`39196d617eb4...`, recorded as `OWNER_ID` in
`tools/run_filesystem_identity_kernel.py`; the two host apfs-fuse mounts
came back with `tools/recover_environment.sh --host-only`. No darlingserver or Apple
process ran. Evidence: `.cache/evidence/cache-return-to-internal-20261101/`.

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

1. **Open.** Apple's simulator processes load and initialize through the Linux
   compatibility layer with the required Mach, syscall and library behavior.
   Capture command lines, process identities and logs that distinguish genuine
   Apple runtime execution from host test programs.
2. **Open.** Runtime bootstrap starts the services required by SpringBoard and an iOS
   application. Verify their lifecycle, startup failures and clean shutdown.
3. **Passed (coordinator decision, 2026-11-09, commit `2c5cf03c`).** The actual
   rendered iOS screen appears in a Linux GUI. Capture the window,
   its originating simulator process and the graphics transfer path.
   Evidence: [r4 report](../.cache/evidence/display-springboard-frames-20261109-r4/report.md)
   and [home-screen frame](../.cache/evidence/display-springboard-frames-20261109-r4/large/frames/000073-12212-periodic.png).
   Original backboardd presents original SpringBoard's home-screen layers through
   CA commit → QuartzCore software renderer → IOSurface → SFB → Qt; all 207
   captured pairs have matching SFB payload, Qt payload and decoded RGBA hashes.
   Scope: the Qt window was on the display container's headless Xvfb, not the
   host desktop; icons are SpringBoard's placeholders because
   `com.apple.iconservices` lookups fail. Presentations stop after 06:45 UTC
   with the clock frozen at 5:55; SpringBoard keeps committing until shutdown
   at 08:09. This pass does not establish continued rendering or input response.
4. **Open.** Pointer or touch input changes that iOS screen. Open an actual iOS app,
   interact with it and record the result. Confirm that rendering continues
   and that another launch succeeds after shutdown.

Keep the full goal active until these checks pass. Loader, kernel and display
unit tests verify their own scope; they do not replace these runtime checks.
Preserve the supplied archives and the stopped VM experiment artifacts. The
native work does not resume VM downloads or builds.
