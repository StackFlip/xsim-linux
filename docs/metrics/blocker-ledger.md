# Blocker ledger

Source for `blockers.csv`. Dates are local (`git log --date=format-local:%Y-%m-%d`).

Counting rule: a blocker is a distinct runtime obstacle that an original Apple
binary (or the host path serving it) hits, taken from the `Blocker:` lines in
`docs/*-progress.md`. It is **new** on the first day it is recorded and
**cleared** on the day a measured run gets past it. A narrower diagnosis of the same
obstacle, wording changes, a duplicate across notes, "remains unverified", and
dormant/offline source gates are not counted.

The CSV retains the recorded daily counts and adds four derived columns:

- `net_change` is `new_blockers - blockers_cleared`. Positive means the
  recorded backlog grew that day; negative means it shrank.
- `cumulative_new_blockers` sums `new_blockers` through that date.
- `cumulative_cleared_blockers` sums `blockers_cleared` through that date.
- `remaining_blockers` is `cumulative_new_blockers - cumulative_cleared_blockers`.
  It also equals the previous day's remaining count plus today's `net_change`.

The opening balance is zero before the first recorded day, 2026-10-12.
For example, 27 new and 20 cleared on 2026-10-13 adds seven to the one
already remaining, leaving eight. The recorded totals through 2026-10-17
are 45 new and 35 cleared, leaving ten.

These balances describe the existing ledger, whose historical counts are
unchanged. They are not a reconciled inventory of current unique bugs or an
estimate of undiscovered blockers. Older progress notes contain stale and
duplicate status lines. When adding a day or correcting historical counts,
recalculate the derived columns for that row and every later row.

The [current inventory](current-blockers.md) is reconciled through 2026-10-29,
using display result `58bfae8` and metrics checkpoint `132666d`, including
owner results `6370606`, `70bf2e4`, `54434f5`, auxiliary r2 `9447833` and kernel
r2 `642f8e1`, plus auxiliary r3 `3f53b82`, display r2 `8c546ec` and committed kernel
parent-operation r3 `5dd7873` and auxiliary receive-owner r4 `cd7871c`, plus display directory-error r3 `58bfae8`. Kernel bootstrap-request r4 `7b546aa` is committed but queued for the next refresh;
this output retains kernel `5dd7873`. Auxiliary receive-owner r5, display backend r4
and kernel helper-first-send r5 are live/uncommitted and excluded. Historical rows through October 26 remain unchanged. The balance is 74 new, 63 cleared and 11 remaining;
it is not the number of current index rows or tree nodes. All four GUI acceptance
checks remain false. The r33 historical audit and stale review below retain their
original scopes; later component passages add no historical clears.

## 2026-10-12 (cleared 0, new 1)
New: host endpoint registration into live launchd_sim (11ee568)

## 2026-10-13 (cleared 20, new 27)
Cleared: host endpoint registration (af1d8a0); Mach timer allocation (5a5bd17);
null prepare/fork hook (db713d7); host lookup 1102 / idle-shutdown namespace loss
(7acf687); dispatch MACH_RECV callback (d473196); IOSurfaceCreate missing
MemoryObject (1957c66); inherited libkqueue mutex / xpcproxy abort (4cc6fd7);
host teardown saved-reply invariant (eb03b19); dataless spawnattr export
(ab96f55); process-event ENOTSUP45 (6ec5c9d); unload SIGSEGV kills server
(2961a52); IOSurface.Remote queue-map fault (0f6810c); fileport_makeport
unsupported (19149fd); manager QoS/TSD4 loss (ddd57cb); SFB reuse fence timeout
(502ae42); IOSurface host zombie (1aa27ab); READ close/delete ENOENT (8455c3a);
logd FULLPATH EINVAL (9383ad4); host context helper wait (c86d7cd); host child
SETEXEC type3 unsupported (c86d7cd)
New: Mach timer allocation; core startup null worker / iOSUser domain rejects;
IOHID TSD27 workloop fault; host lookup 1102; null prepare hook; xpcproxy
SIGABRT; idle-shutdown namespace loss; MACH_RECV callback; libkqueue mutex;
IOSurfaceCreate MemoryObject; saved-reply invariant; dataless export; SFB fence
timeout; process-event ENOTSUP45; send-dead source callbacks; unload server
SIGSEGV; IOSurface.Remote fault; fileport_makeport; imports unfinished /
distnoted survives unload; manager QoS/TSD4; host zombie; READ close/delete;
logd FULLPATH; logd null Task4 check-in; host context helper wait; SETEXEC
type3; WATCHPORTS unsupported45

## 2026-10-14 (cleared 0, new 0)
No Blocker: line changed.

## 2026-10-15 (cleared 6, new 10)
Cleared: WATCHPORTS unsupported (0763056, db1dc54); logd null Task4 check-in
(97c2f60); kern.bootsessionuuid ENOENT (7dd8c13); memory-entry server abort, now
a truthful error (dd52e47); HID ctl530 parameterized workloop (01c67e3); managed
host job-submission timeout / HID fault before registration (be25cb8)
New: ctl530 parameterized workloops (263caa4); bootsessionuuid ENOENT (97c2f60);
memory-entry server abort (7dd8c13); managed host job-submission timeout
(01c67e3); SpringBoard SETEXEC Task4 receive-immovable rejection (efe3a4d to
f2e2687); HID runloop wake / SIGSEGV in IONotificationPortSetDispatchQueue
(d69f97f to 2152253); UI Nano/default-role policy (c94b24f); unexplained v26
WATCHPORTS EPERM (c94b24f); default-signal redelivery broadcast to process group
(03fe297); logd anonymous RW mapping with inheritance NONE (cf3e171)

## 2026-10-16 (cleared 3, new 2)
Cleared: SpringBoard SETEXEC Task4 receive-immovable rejection, measured by the
original v31 replay (7cdc9f2, 0c07b25); UI Nano/default-role policy including
the SpringBoard APP_DEFAULT ENOTSUP45, measured by the original v32 replay
(855db89, 202d8a6); launchd_sim explicit crash-path SIGILL before UI spawns,
recorded and passed the same day by the prepared-prefix v35 replay (978e414,
9bd79bf)
New: original launchd_sim parent Mach channel / RunningBoard out-of-line
receive stalls on the server-to-client copyout (8b8803f, ae50c86; narrowed
only by 001324e to 0983bd9); launchd_sim crash-path SIGILL (978e414)
Not counted: HID close RDI-zero narrowing (47a38ec); v36 duct-tape panic and
SIGPIPE (same OOL stall); v33 ordinary-kevent component pass (stall persists on
original); v35 selector HOLD and source-only gates; unreaped-children cleanup;
unexplained v26 WATCHPORTS EPERM (dropped from Blocker: line, not measured)

## 2026-10-17 (cleared 6, new 5)
Cleared: original launchd_sim's RunningBoard out-of-line Mach receive stalls
at the server-to-client copyout. Kernel v37 first passes the same-task component
control, all18 and BANK, capture62504e91. The original warm replay then completes
24,576/61,440-byte copyouts and real parent replies, independently reviewed in
capturee33c621f and frozen with the original run in67990a6c. This is one obstacle
and one clear, not a second count for independent verification. The warm run's
system-logger EADDRINUSE48 fallback is explicit; logging, service lifecycle and
GUI acceptance remain open.
Cleared: original backboardd purgeable anonymous firehose map returning 46 with
a NULL firehose buffer and the bad 0x800 metadata pointer, recorded in d32d04b
and cleared the same day by the warm same-prefix replay's strict hardware
passage, capture2cb9966b with kernel review cf659421. Counted once across
bootstrap and kernel notes.
New: original backboardd purgeable anonymous firehose map (d32d04b; recorded
and cleared the same day).
New: original core daemons exit with SIGILL right after logging metadata
initialization completes, backboardd 175 and respawn 224, runningboardd 168
and 215, and system logd 182, all before unload, faulting PC unresolved
(2cb9966b).
Not counted: repeated original logging backpressure already recorded on v17;
notification readiness and unreaped or killed children remain under measurement;
observed logd notify_register_tz/localtime_r wait and SpringBoard dyld
dependency loading at 90 seconds are waits, not unsupported calls; the third
warm fault-observer run (5a056af1) is a narrower diagnosis of the same SIGILL
obstacle, confirming the termination gives an attached tracer no stop event
or registers, with the passage itself re-verified; the captured fault
(1a87ecf3) names the exact mechanism of that same SIGILL obstacle, libdispatch's
"Unable to make memory port" client crash on truthful error 46, so it is a
narrower diagnosis and not a second count, and the obstacle stays uncleared
until a real memory-port backend passes a measured original replay.
Cleared: original backboardd and logd SIGILL startup crashes from the
libdispatch "Unable to make memory port" client crash on truthful error 46
and the logd read/write-maximum allocation failure. Kernel's accepted
named-entry/read-write provider 7540acf7 passes all 18 gates, BANK 111/111/0
and exact OOL on one server 2767, and bootstrap's warm replay on the accepted
ten bytes measures backboardd's make-entry returning 0 with real port 4099 and
logd's six maximum-read/write mappings returning 0, capture d3cbaeb5. Counted
once for the accepted backend's measured original passage.
New: original logd's launch socket-activation path calls fileport_makefd with
a null Mach port and the compatibility kernel's unimplemented legacy-module
route executes its deliberate ud2 instead of the EINVAL that XNU
bsd/kern/kern_descrip.c:6035-6049 returns for a null port name, killing logd
during startup; runningboardd and backboardd exit in the same startup,
backboardd via the firehose reconnect make-entry returning 46 (d3cbaeb5).
Not counted: logd's earlier tolerated 56,216-byte private file-backed
make-entry 46 remains an open backend demand but did not kill the process;
the cold run's teardown libunwind SIGSEGV with a non-canonical call target is
an unload-time observation with no established cause; notifyd cleanup and
service readiness remain under measurement.
Cleared: original logd's null fileport_makefd SIGILL startup crash. Kernel's
accepted v42 provider validates null and dead port names with EINVAL 22 and
passes all 18 gates, BANK and exact OOL on one server, and bootstrap's warm
replay on the accepted ten bytes measures original logd advancing past the
launch_activate_socket return site with return 0 and running the whole
window without SIGILL (capture ec5463ed). Counted once for the accepted
correction's measured original passage.
New: original backboardd exits with SIGSEGV during startup about 6.8 seconds
after logd's measured advance, before unload, with no observer attached so
the faulting instruction and cause are uncaptured (ec5463ed).
Cleared: original backboardd's NSInvalidArgumentException during CMCapture
camera-model initialization. The v43 staging adds the ten child-environment
variables derived from original CoreSimulator, and the measured replay shows
getenv("SIMULATOR_PRODUCT_CLASS") returning V159 and the camera-model block
returning without a throw (capture e02afc17, attempts 2 and 3).
Cleared: original backboardd's SIGILL at libdispatch
__dispatch_ios_simulator_memorypressure_init.cold.1+0x24, which trapped when
open(SIMULATOR_MEMORY_WARNINGS, O_EVTONLY) returned ENOENT; creating the empty
memory-warning file as CoreSimulator does at device creation lets the
initializer and the CoreAnimation window-server start pass (e02afc17,
attempt 3).
New: original backboardd faults with SIGSEGV, si_addr 7, at libdispatch
__dispatch_kevent_mach_msg_recv+0x38 on a new workloop worker thread: the
Mach-port kevent delivered through libxsim_kernel _deliver carries a udata
whose unote owner reference is zero (e02afc17, attempt 3). The libunwind
personality-target item stays open and uncounted.

## 2026-10-18 (cleared 2, new 3)
New: once original launchd_sim binds its system-logger socket (fresh
parent_service control), its own log sends and SpringBoard's block in Linux
unix_wait_for_peer on that socket's full datagram queue. Darwin drops the
datagram and continues instead (XNU uipc_usrreq.c:565-582). Because of this,
launchd_sim never answers the libxpc start-up of logd, backboardd and
runningboardd, and logd never reaches launch_activate_socket (capture
6d9d2b9d, attempts 2 and 3). The successful first bind is a namespace control
and is not counted as cleared: repeated launches still meet EADDRINUSE 48
until the kernel fixes the 103-byte truncation.
Cleared: the same datagram back-pressure deadlock. On accepted kernel v45, the
bootstrap replay with the original label (capture a82d07b0, two launches) has
no original thread in unix_wait_for_peer at any sample. Both imports finish,
all five services reach running and logd reaches launch_activate_socket. The
103-byte truncation was never counted as its own blocker. Its full-path bind
and same-label rebind pass in the same capture, which adds no count.
New: when original logd activates BSDSystemLogger, original launchd_sim calls
fileport_makeport through libxpc xpc_fd_create. The compatibility
libsystem_kernel executes its old-LKM ud2 (nr 4158), launchd_sim dies with
SIGILL, and backboardd then aborts registering PurpleWorkspacePort (a82d07b0).
This is distinct from the 2026-10-13 fileport_makeport item: that one was the
spawn diagnostic's unsupported return, and this is the real activation path of
the original launchd_sim.
Cleared: the same launchd_sim fileport_makeport trap. On accepted kernel v46,
the bootstrap replay with the original label (capture 9557ddd7, two launches
plus a logd-unobserved control) measures original libxpc fileport_makeport
returning 0 with a real port name. launchd_sim stays alive to unload. Original
logd's launch_activate_socket returns 0 with descriptor 40, and its
SO_RCVBUF, O_NONBLOCK, read source and handler all run.
New: about 15 s later, original logd takes SIGILL in libdispatch
_dispatch_event_loop_ensure_ownership ("Unexpected error from kevent"). Its
EVFILT_WORKLOOP NOTE_WL_SYNC_WAKE|NOTE_WL_DISCOVER_OWNER change gets EALREADY
37 from our workloop backend (native/workloop.c:233), where XNU accepts the
touch (kern_event.c:2654-2760). The SpringBoard, backboardd and runningboardd
SIGILLs that follow include the already-recorded firehose "Unable to make
memory port" 46 crash on reconnect, which adds no count.

## 2026-10-19 (cleared 7, new 7)

Cleared: original logd's repeated workloop ownership wake EALREADY 37 / SIGILL.
On accepted v47, the original replay records 604 logger read callbacks over
53.135 seconds and logd alive at 300 seconds, beyond its previous 15-second
failure window (5cf0aeb, capture a2d89235). The original ownership-kevent return
is not directly captured.

New and cleared: original SpringBoard aborts because a successful close changes
its entitlement-sizing errno from ERANGE 34 to ENOENT 2 (1d0b404). The platform-7
correction preserves 34, Security retries 47,889 bytes successfully and the
genuine entitlement result becomes 1 (e6053b7, 78f0719, capture 92572ac7).
The separate host public-close route remains unaccepted; this clear covers the
measured original Simulator failure.

New and cleared: original launchd_sim's synchronous IPC handoff returns 45 and
libdispatch traps (1d0b404). Accepted current-servicer attachment returns 0
with a real retained note, and original launchd_sim survives the 300-second
observation (ba1c993, 978a37a, capture 5baf61eb). Port-role and current-servicer
captures narrow this same obstacle and add no counts.

New and cleared: original SpringBoard receives zero display/configuration
bounds and throws its valid-bounds assertion before faulting in libunwind
(78f0719, 978a37a, capture 595db370). The combined mode/allocation replay
measures native bounds 1170 by 2532, pointScale 3 and logical/stored bounds
390 by 844, without the empty-mode or bounds-assertion sites firing
(2333acc, capture a536386f). The standalone original CA padding measurements
in 3fbfd09 are component qualification, not an additional clear.

New: original backboardd exits with SIGILL after display initialization, before
any frame arrives (2333acc, capture a536386f). The original launchd_sim log
records that exit at 12:44:42.508996 and SpringBoard exit(0) about 221
milliseconds later. The faulting operation and SpringBoard exit caller remain
unobserved. Count this newly recorded post-display failure once; the later
SpringBoard exit is not a separate blocker or proof of causality. No particular
kernel operation or historical firehose failure is established as its cause.
Cleared later the same day: captures narrow it to backboardd's synchronous IPC
request against a workloop served by another thread, which receives error 45
and traps in libdispatch (a049ed8, 8be5f33, e5e7848). On the accepted
foreign-servicer provider (084cad7), original backboardd and SpringBoard both
stay alive after display swapchain creation for the 300-second observation
(ad6bed7). That run's no-frame result is the symptom the next two entries
narrow, not a separate count.

New and cleared: original backboardd waits for an AccessibilityUtilities
synchronous reply (f31901f). Running it with genuine emulated numeric Darwin
credentials clears that wait (676d51e, snapshot
bootstrap-v53-original-numeric-credentials-capture-v1).

New and cleared: original SpringBoard waits for BackBoardServices system-shell
check-in while the migration path is still running (f31901f). Captures narrow
the wait to a backboardd worker waiting on DataMigration and then to
datamigrator waiting on its original migration plugins (676d51e, 02ae480); these
add no counts. In the longer replay datamigrator exits 0 after the final
DataMigration reply and SpringBoard proceeds past the wait (4cc43e5, snapshot
bootstrap-v53-migration-exit-replacement-capture-v1).

New: original SpringBoard traps (SIGTRAP), and the processes launchd restarts in
its place exit with status 78, before any frame (4cc43e5). The trap is in
FrontBoard's process event source registration (fd9a5d4): the RBSProcessHandle
returned by currentProcess is non-null but reports pid -1 (64a914d). The handle
producer is unknown. The narrowings add no counts.

Not counted: historical firehose reconnect failures already in the ledger;
CARenderServer lookup failures during parent death and subsequent display
diagnosis; observer preparation; filter checkpoints; standalone SFB/IOSurface
qualification and mixed-version controls; the relocated host's library-path
preparation failure and metadata retry (091391d), which did not become a
separate Blocker: line; the display note's copy of the migration wait
(3762a11), which duplicates the bootstrap line; the local CAContext component
probe whose rendering completion stays false (3762a11); the Qt viewer's
stale-frame marking (8ce3d47, 3f8bd53); the interrupted workloop tuple capture
(7c989ce). The native-kernel note's Blocker line still names the cleared
foreign-servicer IPC failure and the display note's still names the cleared
migration wait. Both lines are stale, not open obstacles. No frame, clean
lifecycle or Simulator acceptance check passes. The day's seven new and seven
cleared obstacles leave the recorded balance at 55 new, 44 cleared and 11
remaining.

## 2026-10-20 (cleared 0, new 0)

The xsim-display IOSurface.Remote host now serves
surface values (methods 9-12) and bulk attachments (20, 21). Original CA's 18
swapchain-surface metadata requests now succeed where they returned unsupported,
but CA's rendered counter stays at zero and no SFB presentation or Qt frame
arrives (420b05f, capture f9222831). That rules out IOSurface metadata as the
cause of the render gap. It is not counted because it never appeared on a
Blocker: line. 1ae6a4f checkpoints unfinished display probe diagnostics at the
user's shutdown, with no gate change.

Reconciled after the day ended (this section was first written at 00:20, before
the day's work). Twenty-two Blocker: line changes all narrow the one open
SpringBoard process-handle obstacle recorded on 2026-10-19 (RBSProcessHandle
pid -1). In order, the bootstrap line moves from the handle initializer
(254bf93) to SpringBoard's RunningBoardServices sandbox helper (ecaaa19) and
its sandbox_check syscall 381 returning -1/errno 78 (d96a468). The sandbox
query then passes on a measured original run (68a4293, d16360d), and the line
follows the RunningBoard handshake: connection acquisition wait (d16360d),
connection-interrupted events (9a957c6), lookup and send succeed (0e8efbc),
listener activation (d0ab2a4), authenticated check-in accepted (4c3aaa5), the
listener cancels the peer (dbdeec7, adc0ec1), processForAuditToken: returns nil
(5b31f01), the lower lookup returns nil (cb3a5ae), a cache miss leaves a nil
resolver handle (0771ee7), original launchd_sim answers the properties query
with error 144 (40a3e04), and that rejection comes from csops_audittoken status
flags 1 without the platform-binary bit (397f522). The kernel and auxiliary
lines follow the same chain (68a4293, f696db6, 24ffddd, 2bc2db3, 3b87927,
cd0bf16).

Passing the sandbox query is a subgate inside this obstacle, not a separate
clear: SpringBoard still gets no valid process handle from RunningBoard. This
follows the 2026-10-19 rule for the migration wait, where narrowings added no
counts and the clear came only when the original symptom was passed.

Display: original remote CA rendering and SFB transport (b2da46c), Qt receipt
of the original SFB rectangle (b8fa38b), a restricted original CA update painted
in Qt (74b8397), CA-to-Qt with parent-host HID overlap (48fea59), and six
distinct original CA color updates presented in Qt (e5e12b9) are component
gates. The local CA display-context admission measurement (0433349) is a
diagnosis. e5e12b9 replaces the display note's stale copy of the pid -1 line
with "SpringBoard has not supplied an iOS screen"; it duplicates the bootstrap
obstacle and is not counted. Static loader and LibXPC qualification (cd0bf16,
13f0a9f), the exec witness (56f0522), the auxiliary PID-ceiling attempt and
host gate (c04b92a, 3b87927, d87ae45), the offline SoftwareSigning verdict
(30f4921), the full-image verifier join (90d9bd4), the main-descriptor loader
and receipt gates (a00f162, 9c21de5) and the filter checkpoints (7c1df1f,
1b9b496, 8e80beb) add no counts. No frame of an iOS screen or Simulator
acceptance check passes. The balance stays at 55 new, 44 cleared and 11
remaining.

## 2026-10-23 (cleared 2, new 2)

Cleared: the original preference-persistence obstacle. In the measured v82 replay, original cfprefsd writes and renames `com.apple.Accessibility.plist`, and two fresh reads return the same stable 92-byte binary plist with parsed values. Its initial PrototypeTools write still fails after the now-successful call-12 reply; neither that narrower failure nor the still-running migration adds a new blocker. Evidence is `.cache/evidence/bootstrap-v82-20261023-r6/preference-persistence-answer.json`. Add one cleared to the earlier cleared 1/new 2 daily row, giving cleared 2/new 2 and cumulative 64 new/52 cleared/12 remaining. No Simulator acceptance check changes. The earlier results below retain their historical scope.


Cleared: the migration-time compatibility-server failure counted earlier today.
On integrated v80 composition `b2202604`, original datamigrator exits 0 at
1555.231 seconds and the server remains live throughout the 1856.524-second
untraced replay and cleanup, without the prior `semaphore_block` panic. This
counts measured passage in one bounded original run, not a general semaphore
fix. New: original backboardd exits SIGSEGV after migration, leaving a black
Qt frame; original SpringBoard later exits SIGKILL. The current Blocker names
this post-migration UI lifecycle failure. Count one new obstacle for the
backboardd crash, not another for the later kill. The same signals appeared in
today's first v76 replay but were not counted then, because its backlight
Blocker remained unchanged. The old backlight assertion is still not proved
passed. The still-failing preference writes narrow known evidence and add no
second count. Evidence is
`.cache/evidence/bootstrap-v80-20261023-r3/final-summary.json`.

The earlier partial-rectangle round first counted darlingserver's
`semaphore_block` panic during original migration as today's first new obstacle.
It ended at about 850 seconds before migration completed, and it cleared none.
Its exact fourth presentation and 1424 partial updates reached Qt. Evidence is
`.cache/evidence/bootstrap-v76-partial-rect-20261023-r2/final-summary.json`.
Neither replay changes or counts display's separately owned Status block.
All four Simulator acceptance checks remained false. Before the v82 persistence
result above, the daily row was one cleared and two new, with 64 new,
51 cleared and 13 remaining.

The scheduled review pass at 18:00 local confirms the row above instead of
duplicating it: no `Blocker:` line changed in a commit after `af0ab27`, and
the orphan capture (Codex preservation, `ce602b5`) that named
backboardd's post-migration fault site — siginfo address 0 at original
libunwind.dylib offset `0x6c8f` — and cfprefsd's real call-12 reply, measured
118 times as EACCES against the root-owned v42 Preferences directory, only
narrows the two obstacles already counted today, so it commits no clear and
no new count. Checkpoint and coordination commits since (e20f775, 307e3bf,
ce602b5 and the notes) are preservation or offline work and count zero.
Balance stays 64 new, 51 cleared and 13 remaining. When unsure, zero is the
count; nothing measured since changed it.

## 2026-10-22 (cleared 2, new 3)

No count change: later original SpringBoard measurement on unchanged provider
`a365f493` returns mainDisplay `0x6000035f0250`, then stateControl `0x0` on the
same receiver during `_prepareBacklightServices`. Clean SIGTRAP and observed
getter results are separate; failed capture 1 and premature-cleanup replay remain.
Five repaired synthetic cases pass before successful capture 2, then the full
post-repair suite passes 385 tests without skips. Frozen diagnostic`defcfc02`
narrows the counted display-state-controller blocker. No original service reply
or entitlement denial is established, the precise startupInterfaceOrientation
gate remains unmeasured, and all four acceptance checks stay false. Balance:
62 new, 50 cleared, 12 remaining. Evidence:
`.cache/evidence/bootstrap-springboard-getters-v70-r1-replay2/final-summary.json`.

The earlier integrated result for this day follows.

Cleared: original backboardd's SystemWake power-registration SIGTRAP. On frozen
composition `a365f493`, server `21c09915` and its real bootstrap logind bridge,
original backboardd [112] opens the root-domain user client and registers
IOAppPowerStateInterest at 208.8 s. It creates its LCD swapchain and remains alive
through the last driver stack scan at 1736.8 s and the separate recovery audit,
with TracerPid 0. New: original SpringBoard traps while preparing backlight
services because `[[CADisplay mainDisplay] stateControl]` leaves its
`_displayStateControl` nil. Qualified capture 2 confirms BacklightServicesHost
`int3` at VM `0x7170a`, SIGTRAP RIP `0x7170b`, source
`BLSHBacklightOSInterfaceProvider.m:234`. Whether mainDisplay or stateControl
returns nil, and the real failing service or entitlement operation, remain
unmeasured. Capture 1's gdb failure and the interrupted outer replay remain
explicit. The earlier startupInterfaceOrientation nil-CADisplay gate is not
cleared merely because this is a different trap. No count change for the first
original HID registration or terminal kernel/display component gates; restart
effects were not counted earlier and only one backboardd lifetime ran here.
Evidence: `.cache/evidence/bootstrap-power-hid-v70-r1-recovery-r1/final-summary.json`.
The balance becomes 62 new, 50 cleared and 12 remaining. The earlier entries
for this day follow.

No count change: bootstrap round `bootstrap-listener-recheckin-v69-r1` composes display's
listener `0e2d2771` (handoff `239d5448`) over `20b83771` as `4028fec0` in a new v69
prefix. Six original backboardd generations check in to one listener, and after each
exits the listener retires its callback before the next check-in. No backboardd exits
with SIGILL. The listener stopping on a second check-in was recorded earlier today as a
host-service restart effect and not counted, so clearing it is not counted either. The
seventh generation's wait in its HID registration send was likewise not counted in v68;
this round hands it to display. backboardd's SIGTRAP after its swapchain stays counted.
Also not counted: display's listener component result (4ae4716) and kernel's diagnosis
of the null IOKit main port (124485b), a narrower diagnosis of that SIGTRAP. Evidence:
`.cache/evidence/bootstrap-listener-recheckin-v69-r1/measured-summary.json`. The
balance stays 61 new, 49 cleared and 12 remaining. The earlier entries for this day
follow.

New: original backboardd exits with SIGTRAP right after creating its framebuffer
swapchain on the display now named `LCD`. SystemWake's `IORegisterForSystemPower`
returns no connection when backboardd's boot UI overlay takes a
`BKBootUIPresenter` system activity assertion. On composition `20b83771`
(`b8875e46` plus display listener `5f34f6ab` with `--display-name LCD`, new v68
prefix) this happens in two untraced generations and one traced capture.
Cleared: none. SpringBoard waits for backboardd's main-screen information and
never reaches `-[SpringBoard startupInterfaceOrientation]`, so its nil-CADisplay
trap stays counted. Not counted: display's main-display name result
(e91f6fe), a narrower diagnosis of that SpringBoard trap measured with a probe.
Also not counted: two restart effects of the host services, the listener
stopping on a second check-in (backboardd SIGILL) and a seventh backboardd
generation waiting in HID start. Evidence:
`.cache/evidence/bootstrap-main-display-name-v68-r1/measured-summary.json`.
The balance becomes 61 new, 49 cleared and 12 remaining. The earlier entry for
this day follows.

Cleared: darlingserver's sync-IPC attach answering ENOTSUP 45 for a special reply
port already linked to a workloop knote, and original runningboardd's SIGILL
after it. On composition `b8875e46` (`d3894022` plus kernel release `770faadd`,
server `85af6719`, new v67 prefix), runningboardd attaches reply 54291 on three
loops in turn 0.67-0.83 s after migrationpluginwrapper's `job state = running`,
and each attach answers 0. No refusal record appears and runningboardd never
exits. Data migration completes. New: original SpringBoard traps with SIGTRAP
about 95 s after each launch, because BackBoardServices'
`BKSDisplayServicesGetRenderOverlayForDisplay` receives a nil CADisplay from
`-[SpringBoard startupInterfaceOrientation]` (three generations). Not counted: a
darlingserver panic (semaphore.c:50), seen once, 0.48 s after a traced
SpringBoard exited. It is handed to kernel. Evidence:
`.cache/evidence/bootstrap-sync-ipc-relink-v67-r1/measured-summary.json`.
The balance becomes 60 new, 49 cleared and 11 remaining.

## 2026-10-21 (cleared 4, new 4)

Cleared: original runningboardd's refused servicer BIND (adapter record branch
8, donor-nice check, ENOTSUP 45). On composition `d3894022` (`0e6667ab` plus
kernel release `2ec5b3d7` and display listener `d8ffd59c`, new v66 prefix), no
branch-8 record appears in six runningboardd generations past
migrationpluginwrapper's `job state = running`. When the next refusal comes,
the loop has an active callback and a bound servicer at nice 12. New:
darlingserver's sync-IPC attach (record branch 6, backend op 1) answers
ENOTSUP 45 for a special reply port already linked to a workloop knote (link
state 2), and runningboardd exits with SIGILL 0.77 s after the check-in, 13
times in 1200 s. Evidence:
`.cache/evidence/bootstrap-workloop-worker-creation-v66-r1/measured-summary.json`.
The balance becomes 59 new, 48 cleared and 11 remaining. The earlier entries
for this day follow.

Cleared: original runningboardd SIGILL in libdispatch
`__dispatch_sync_ipc_handoff_begin` on the synchronous-IPC registration's
ENOTSUP. On full composition `6c57465e` (`3a6e492f` plus kernel release
`67bc8a9c`, new v64 prefix) the same registration, from the same call chain, on
a loop with no active callback and no servicer, answers 0. runningboardd does
not exit or fault for the rest of the window (v63: three SIGILL exits). New:
the next worker of that loop cannot become its servicer. The adapter's BIND is
refused with ENOTSUP 45 (record branch 8), and that callback is skipped. No
frame arrives. Evidence:
`.cache/evidence/bootstrap-runningboard-sync-ipc-v64-r1/measured-summary.json`.
The balance becomes 58 new, 47 cleared and 11 remaining. The earlier entries
for this day follow.

No count change: bootstrap round `bootstrap-runningboard-sync-ipc-v63-r1` reads
the kernel diagnostic record at original runningboardd's sync-IPC SIGILL. The
ENOTSUP comes from the adapter loop gate (branch 4, gate 6: no active callback,
no servicer). This narrows the sync-IPC obstacle counted above without clearing
it or adding a new one. Evidence:
`.cache/evidence/bootstrap-runningboard-sync-ipc-v63-r1/measured-summary.json`.
The balance stays 57 new, 46 cleared and 11 remaining.

Cleared: original runningboardd SIGILL at the ownership-wait kevent EACCES. On
full composition `25942cb8` (`34089d60` plus kernel release `fa78e37b`, new
v62 prefix) the same selected SpringBoard lifecycle completes, and the trap
that v61 hit about 2 seconds later does not occur. runningboardd serves for
124.9 seconds more. New: original runningboardd SIGILL in libdispatch
`__dispatch_sync_ipc_handoff_begin`, because its `EVFILT_WORKLOOP`
`NOTE_WL_SYNC_IPC` registration returns ENOTSUP (45) from the kernel backend.
Evidence: `.cache/evidence/bootstrap-ownership-v62-r1/measured-summary.json`.
The balance becomes 57 new, 46 cleared and 11 remaining. The earlier entry
for this day follows.

Cleared: original runningboardd task-name sandbox precheck denial. On the frozen
composition `34089d60` (kernel task-name policy delta `957ec8dd` over
`ee66a3dd`) the cold `sandbox_check` returns 0/0, the taskNameForPID precheck
returns AL 1, the real task-name right and matching audit token are acquired and
addProcess and the forwarded lifecycle result are non-nil. Measured by the
attempt-1 observer of round `bootstrap-task-name-v61-r1`; its driver was
interrupted by a harness restart and the cleanup was recovered with records.
New: original runningboardd SIGILL trap in libdispatch while committing
SpringBoard's assertion request, because the ownership-wait kevent returns
EACCES (errno 13) from the kernel backend. Evidence:
`.cache/evidence/bootstrap-task-name-v61-r1/measured-summary.json`.
The balance becomes 56 new, 45 cleared and 11 remaining. The earlier notes for
this day follow.

The subsequent original lifecycle replay narrows the same process-handle
obstacle to the cached mach-task-name sandbox denial in RunningBoardServices:
current SpringBoard's taskNameForPID precheck returns AL 0, then task-name,
audit and lower results remain nil. The cold initializer returns -1/errno 78.
No runtime obstacle is newly cleared or separately introduced by this diagnosis.
Evidence: `.cache/evidence/bootstrap-lifecycle-v60-r1/measured-summary.json`.


The original launchd_sim status/properties subgate passes on bootstrap receiving
composition `ee66a3dd`. Its real query returns 0/0x24000000, the original platform
mask and helper take the positive continuation, and the same-run RunningBoard
properties request returns 0 with non-null attributes. The subsequent lookup
still returns no SpringBoard process despite a non-null resolver handle and
identity. This narrows the existing process-handle/pid-1 obstacle recorded on
2026-10-19; it does not clear that obstacle or add a distinct one. The earlier
status-mask narrowing was not separately counted. Exact evidence is
`.cache/evidence/bootstrap-status-adoption-v59-r1/measured-summary.json`.

Provider adoption, observer qualification, the auxiliary memorystatus diagnosis
and the display receiving audit add no distinct blocker counts. No frame or
Simulator acceptance check passes. The recorded balance remains 55 new,
44 cleared and 11 remaining.

Checked at 14:36 local: there are no commits after 8fe0e83 (03:16), so the row
stays at 0 and 0 for now. The native-kernel note's Blocker line
(processForAuditToken: returns nil) is stale. The bootstrap and auxiliary notes
supersede it with the task-name sandbox denial, so it is not an open obstacle.


## 2026-10-24 (cleared 2, new 1)

Cleared: original cfprefsd rejects the remaining preference writes after successful Sandbox call 12, deleting PrototypeTools and migration placeholders. Server-only v83 composition `255d73dc` gets past the measured rejection for the first PrototypeTools write. Original-writer MODIFY/rename records and two fresh stable parsed reads prove 146 bytes with no following DELETE. This is one remaining preference obstacle, distinct from v82's earlier no-preference-bytes clear; migration completion and a second-boot skip are still under observation. Evidence: `.cache/evidence/bootstrap-v83-20261023-r10/preference-persistence-answer.json`. No new obstacle or acceptance check passes. The balance is 64 new, 53 cleared and 11 remaining.

The completed v83 first replay preserves 7,285 bytes of migration metadata through cleanup. The conditional same-prefix second replay records no wrapper spawn in 600.703 seconds, with 59.887- and 47.528-second datamigrator checks instead of the initial 1,227.003-second pass. This completion and second-boot gate belong to the same remaining preference clear already counted above, with no additional cleared or new obstacle. The stored migration success flag remains false, and backboardd SIGSEGV and SpringBoard SIGKILL recur. Final evidence is `.cache/evidence/bootstrap-v83-20261023-r10/final-summary.json`; the balance stays 64 new, 53 cleared and 11 remaining.


Cleared: original backboardd's SimulatorHID touch-service initialization assertion when a second framebuffer connection was refused with EBUSY. On frozen composition `a3ad1953`, listener `cd5ed9f7` returns a real independent segment-18 session UUID and display query reply, and the first original backboardd survives the complete 900.506-second observation without a throw or SIGSEGV. New: original SpringBoard aborts with NSInvalidArgumentException while SBApplicationController loads applications, because NSMutableSet removeObject: receives nil. Authenticated original frames place its caller at VM 0x2ed627; the producer of nil is unmeasured. Evidence: `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/final-summary.json` and `symbolized-exceptions.json` beside it. One cleared and one new in this round; the day's row becomes 2 cleared and 1 new. The balance is 65 new, 54 cleared and 11 remaining. Zero original exports reach Qt; all four Simulator acceptance checks remain false.

## 2026-10-24 daily review (Claude Haiku 5.5 reporter, no measurement)

Review-only pass at the scheduled 18:00 run. The row stays at 2 cleared and 1 new, and the balance stays 65 new, 54 cleared and 11 remaining. No commit since yesterday changed a `Blocker:` line on the strength of a new measured live run that this review could confirm as a fresh clear. The Preferences `CASGetDisplays` wait on the display Status line was already named by earlier commits today (662d751, 7a2bf29), so it counts zero. The SpringBoard application-list abort is the one already counted as new. Offline, compile-only and preservation commits count zero. Evidence for the day's counted rows is unchanged: `.cache/evidence/bootstrap-hid-touch-property-20261024-r13/final-summary.json` and `.cache/evidence/bootstrap-v83-20261023-r10/final-summary.json`.

## 2026-10-24 daily review, second pass (Claude Haiku 5.5 reporter, no measurement)

Review-only pass after 98fd74b. The row stays at 2 cleared and 1 new; the balance stays 65 new, 54 cleared and 11 remaining. Several owner Status lines changed, and I count none of the changes:
- Display: the blocker is now SpringBoard receiving nil from CADisplay stateControl during _prepareBacklightServices. This may be a new original obstacle, but I could not confirm it differs from the SpringBoard application-list abort already counted, so it counts zero until the owner confirms. Evidence: `.cache/evidence/display-state-control-20261024-r2/report.md`.
- Native kernel: the blocker is now SpringBoard waiting in FrontBoard's SQLite repository dispatch before the system-application lookup. That is a narrowing of the same SpringBoard lookup, so it counts zero.
- Kernel aux: the blocker is now lsd's system-container request rejected with error 98. Earlier notes named that rejection as a Next step, not a Status blocker. Counts zero.
- Mach aux: the blocker is now distnoted surviving the parent unload for 45 seconds. It restates the earlier unload survival blocker for a different process. Counts zero.
Bootstrap's Blocker line is unchanged. No acceptance check changed; all four stay false.

## 2026-10-25 (cleared 4, new 3)

Heading reconciled to the existing CSV and final measured daily balance below;
the earlier interim narratives retain their original scope. No historical count
changes.

Cleared: original SpringBoard's FrontBoard `PRAGMA journal_mode=WAL;` busy wait on
applicationState.db. Unsupported Darwin OFD fcntl commands 90/91/92 returned EINVAL,
so SQLite fell back to its dotlock VFS and reported busy on the stale empty lock
directory. Backing those commands with Linux OFD locks (commit 0c1cf86, frozen
provider e88b627c, bootstrap-w38-prefix) lets original SpringBoard 83204 prepare and
step the pragma to ROW/DONE and switch the header to WAL. Evidence:
`.cache/evidence/bootstrap-sqlite-wal-20261025-r38/wal-result.json`.

New: original SpringBoard's following cleanup DELETE from application_identifier_tab
returns SQLITE_BUSY (5); the lock command, range, errno and holder are unmeasured.
Evidence: `next-failure.txt` beside the report above.

Not counted: display r4 measured original backboardd trapping on SystemWake's null
system-power-connection assertion before the stateControl getter. The display server
had been launched without `XSIM_IOKIT_POWER_BRIDGE`; this is a launch prerequisite
the bootstrap container already satisfies, not a new original obstacle. Display r5
connects the bridge and remeasures. Evidence:
`.cache/evidence/display-state-control-20261025-r4/report.md`.

The balance is 66 new, 55 cleared and 11 remaining. All four acceptance checks
remain false. Recorded by the coordinator (Claude Fable 5.1) from the owners'
measured reports; no measurement in this entry.

### 2026-10-25, second clear (row becomes cleared 2, new 2)

Cleared: original SpringBoard's FrontBoard cleanup DELETE SQLITE_BUSY. Bootstrap r40
captured Darwin fcntl command 93 (timed OFD lock) on SHM byte 120 returning EINVAL
with no holder; a real timed OFD acquisition in the adapter (commit d6ef685, frozen
provider 664fe3ee, bootstrap-w40-prefix) lets both original DELETEs reach DONE.
Evidence: `.cache/evidence/bootstrap-sqlite-delete-20261025-r40/report.md`.

New: original SpringBoard's main thread waits on the LaunchServices context lock in
`_LSContextInitCommon` during application-library load; owner thread and its blocked
operation are unmeasured. Same evidence path, replay-2/symbolized-stops.json.

The balance is 67 new, 56 cleared and 11 remaining. All four acceptance checks remain
false. Recorded by the coordinator (Claude Fable 5.1) from the owner's report.

### 2026-10-25, third clear (row becomes cleared 3, new 3)

Cleared: original SpringBoard's `_prepareBacklightServices` getting nil from CADisplay
`stateControl`. Display r5 (commit 06b4923, Claude Opus 5.5 with a Codex read-only
child) started a display-owned logind power bridge before the server, original
backboardd passed its SystemWake power-connection assertion, and original SpringBoard's
getter returned nonnull `0x600002b0e030`; the server-side memory entry returned 0 and
the reply carried the port. Evidence:
`.cache/evidence/display-state-control-20261025-r5/report.md`. The backboardd power
assertion found in r4 was a launch omission and is not counted either way.

New: original lsd aborts in `-[_LSDefaults systemContainerURL]` because original
containermanagerd_system rejects its system-container request with error 98 (logged
as not code-signed). It was a kernel-aux Status line before but never counted; it is
now the stop for bootstrap (data migration never completes while lsd crash-loops)
and display (application list has no LaunchServices with lsd omitted), so it is
counted once here. Same evidence path; kernel-aux round
`.cache/evidence/native-lsd-container-20261025-r1/` is dispatched on it.

The balance is 68 new, 57 cleared and 11 remaining. All four acceptance checks remain
false. Recorded by the coordinator (Claude Fable 5.1) from the owner's report.

### 2026-10-25, fourth clear (row becomes cleared 4, new 3)

Cleared: original distnoted survives host unload of its original launchd_sim parent
job. This is the single "imports unfinished / distnoted survives unload" obstacle
counted on 2026-10-13. The logging deadlock cleared on 2026-10-18 was a separate
count; the 2026-10-24 unload-survival restatement added no new count. The original
unload and separate public-signal control are retained in
`.cache/evidence/bootstrap-springboard-system-record-20261024-r33/unload-fanout-prep/report.md`.

Bootstrap r47, commit `66d4759cae52b6a1874163ff1d5b5a3d41df4b50`, passes two normal
activated-six-job lifecycles on the same prefix and provider set. The first records
seven actual terminal waits. The retained relaunch joins each original child to
the original parent's wait, including distnoted with raw status 15, and records
parent terminal status 0. No controller cleanup signal reaches an original.
Evidence: `.cache/evidence/bootstrap-shutdown-tail-20261025-r47/report.md` and
`attempt-1/verdict.json`, `attempt-2/verdict.json` beside it.

This clears bounded unload survival once, with zero new obstacles. R46's logd and
parent SIGKILL cause remains unresolved; the third r47 diagnostic supplies no
normal-lifecycle credit. General runtime startup and all four GUI acceptance
checks remain unproved. The balance is 68 new, 58 cleared and 10 remaining.
Recorded by the coordinator (OpenAI gpt-6.1-sol) after an independent read-only
same-model audit; this reconciliation runs no new original process.

## 2026-10-26 (cleared 2, new 1)

Cleared: original lsd's system-container error 98, counted on October 25.
Corrected r3 provider a4dd62c9 captures the actual system-container API path
return and subsequent original lsd execution. Independent runtime review
accepts this bounded return and the tolerated extension error 78. Rejected
r2's wrong cdhash, unsupported lifetime claims and missing terminal wait earn
no credit. Evidence: `.cache/evidence/coordinator-resume-20261026/lsd-runtime-review-result.json`,
review checkpoint `ac5aa0d`.

New and cleared: original lsd's MobileCoreTypes volume-resource lookup reaches
the installed provider's common-attribute rejection and returns raw -22,
which original code converts through Cocoa256/POSIX22 to registration -50.
R53's third capture establishes this producer. The auxiliary implementation
then returns 0 with 196 independently decoded bytes from the real Linux
object, and original NSURLVolumeURLKey returns true/error0 with a nonnull
volume node. Count this causal chain once, not each nested diagnosis.
Evidence: `.cache/evidence/bootstrap-lsd-registration-20261026-r53/attempt-3-measured-results.json`
and `.cache/evidence/native-getattrlist-common-20261026-r1/measurement-summary.json`;
commits `71aa54c` and `01e0cf3`. Independent review accepts the selected original
request. The separate short-buffer P2 correction, its static acceptance and
882-test suite do not add another runtime count.

Hold the later Cocoa260/POSIX2/registration -43 identity for a measured
producer join. The preceding resource succeeds, but the later operation is
not yet distinguished from continuing registration failure. Earlier tolerated
inner ENOENT queries do not establish its cause. No new count is assigned yet.
Likewise, display r8's semaphore panic is not established as distinct from
the previously counted panic; READY-only r9 records clear neither scope.

Missing user-manager job staging follows the existing launch-omission
precedent and adds no count. R52's bounded path exchange does not establish
the external userContainerURL caller return. Display r7 repeats existing OFD
clears, and r9's nil lookup with lsd omitted proves no lookup defect. R10
controller/lifecycle defects and the revised auxiliary explicit-start setup
failure add no distinct runtime blocker or clear here. Aux slot2 measured
spawn1/PID-1/helper78, with no launchctl child/wait or lsd resource execution.

The confirmed balance is 69 new, 60 cleared and 9 remaining. All four GUI
acceptance checks remain false. This entry changes no older date or count and
adds no original run. The read-only audit and coordinator disposition are in
`.cache/evidence/coordinator-resume-20261026/oct26-blocker-count-audit-result.json`.
The held identities can revise this day's row when a distinct obstacle is
actually established; they are not assumed absent.


## 2026-10-27 (cleared 0, new 0)

Original notifyd consumes/replies to the notification-center check-in and original
lsd executes on bootstrap (`83c9baf`). Account staging also permits actual original
launchctl spawn (`76eeb31`) and display client spawn (`9ef3943`). These advance the
explicit-start setup scope excluded on October 26, without adding a numeric clear.
Operation-4 EPERM and its later callback/UID diagnosis narrow that same excluded
setup. Authored host-lookup controls do not establish a new original-consumer
blocker. The later unidentified Mach wait remains unclassified; cleanup-time
container errors do not identify a new failure. Evidence:
`.cache/evidence/bootstrap-notify-proxy-exec-20261027-r1/measurement-summary.json`,
`.cache/evidence/bootstrap-lsd-account-data-validation-20261027-r1/measurement-summary.json`
and `.cache/evidence/display-liblaunch-spawn-contract-20261027-r1/report.md`.
Balance: 69 new, 60 cleared, 9 remaining.

## 2026-10-28 (cleared 2, new 5)

New and cleared: original lsd's later volume-node file-resource-identifier request
opens the missing prefix runtime path and gets ENOENT before registration -43.
The measured producer (`6b23ae9`) resolves the identity held on October 26; record
it on the day established, leaving the held historical row unchanged. Reversible
runtime exposure then measures open/stat success (`707732a`); `53d26ff` corrects
that first open's overlay inference and authenticates the actual FUSE object.
Count one path obstacle and one clear, including the namespace correction.
Evidence: `.cache/evidence/bootstrap-lsd-resource-identifier-20261028-r1/report.md`,
`.cache/evidence/bootstrap-lsd-mount-path-20261028-r1/report.md` and
`.cache/evidence/bootstrap-lsd-attribute-boundary-20261028-r1/report.md`.

New, uncleared receiving scope: that original resource-identifier request reaches
the common FILEID/PARENTID mask 0x06000000 rejection, adapter -45, resource
false/null and registration -10813 (`53d26ff`). This is a later request than the
October 26 NSURLVolumeURLKey common-attribute clear. The corrected implementation
and authored fixtures (`6f13efe`) do not capture this exact original request's
successful response and consumer return. Later VolumeID measurements do not
supply that missing receiving evidence. Preserve this historical uncertainty
independently of the currently selected URL's zero-FSID failure.
Evidence: `.cache/evidence/bootstrap-lsd-attribute-boundary-20261028-r1/report.md`
and `.cache/evidence/native-lsd-resource-identifier-20261028-r1/report.md`.

New and cleared: original lsd's nested MountInfoPrepare request asks for volume
attributes, returns raw -45/public -1 with thread errno45, and preparation fails
(`f1058d3`, `91959c1`). On received provider 94d5b800, the primary runtime path's
request returns 0 with the truthful 140-byte conservative record and preparation
returns true (`a5513df`). This is a distinct request from FILEID/PARENTID above.
Evidence: `.cache/evidence/bootstrap-mount-attributes-20261028-r1/report.md` and
`.cache/evidence/bootstrap-volume-attributes-receiving-20261028-r1/report.md`.
The two later bv1p-path preparation failures remain unresolved receiving scopes;
primary-path success does not clear them. Their lower cause/distinctness is not
established, so they add no duplicate count.

New: after that successful primary preparation, original lsd's getter reads the
selected mount's zero FSID, stores zero, and VolumeID returns null before FSNode's
missing-value error and registration -10813 (`a5513df`, `5ba65c2`). This is the
remaining filesystem-identity obstacle. The earlier initialized zero was a
narrower symptom, not a separate counted failure. Evidence:
`.cache/evidence/bootstrap-volume-attributes-receiving-20261028-r1/report.md`
and `.cache/evidence/bootstrap-zero-fsid-consumer-20261028-r1/report.md`.

New: injected initialization in original display daemons fails the host-bootstrap
lookup with 1102 and exits 78 before service work. Client environment precedence,
notifyd/lsd/system-manager selector comparisons, and cfprefsd's actual parent-endpoint
lookup narrow one host-initializer obstacle. The final cfprefsd request/reply join
is in `7f62150`; it is not cleared on this date by disabling other selectors.
Evidence: `.cache/evidence/display-bootstrap-manager-20261028-r1/report.md` and
`.cache/evidence/display-user-preferences-request-20261028-r1/report.md`.

Not counted: repeated memory-warning-file failure/passage is the original
libdispatch initialization demand already counted and cleared on October 17;
repeated system-container error98/validated identity passage is the October 25/26
scope received on another composition. Notifyd/mapdb readiness, service staging,
uncaptured waits, observer qualification and full-suite repairs add no obstacle
or clear. WATCHPORTS component spawn0 and backboardd loading do not clear their
historical original-consumer scopes. Directory-enumeration POSIX45 and display
r8 panic remain held, with no proved distinct producer. Balance: 74 new,
62 cleared, 12 remaining. All four GUI checks remain false.

## 2026-10-29 (cleared 1, new 0)

Cleared: the display host-initializer endpoint lookup obstacle. Genuine managed
host authority is registered into the actual user-domain endpoint table;
original cfprefsd's consuming routine207 returns 0 with matching request/reply
bodies and the same transferred host object (`9f397e4`). Its initializer later
completes result0/ready_mask7 (`2c7bb71`); actual libxpc endpoint activation and
complete preferences request/reply bodies pass (`3394852`). Original lsd maps
the returned shared-memory name read-only and reads nine entries as current
(`6370606`). Count one clear across these successive observations. Evidence:
`.cache/evidence/coordinator-display-filter-preservation-20261029-r1/integration-report.md`,
`.cache/evidence/display-initializer-continuation-20261029-r1/report.md`,
`.cache/evidence/display-listener-reply-20261029-r1/report.md` and
`.cache/evidence/display-preferences-consumer-20261029-r1/report.md`.
The historical 32-frame os_log limit is superseded by display r2 `8c546ec`
below; the shared-memory consumption result remains intact.

No other count changes. Bootstrap still measures zero FSID/null VolumeID.
Auxiliary's original notifyd reply/public Mach return and lsd userContainerURL
entry (`f15424f`) advance previously excluded startup setup; its external user
return and volume receiving scope remain unmeasured. Parent LC_MAIN/event-queue
passage (`0fc84c0`) and later loader captures establish no failing backend.
The filesystem registry's authored component result remains receiving-held
(`d49ccb6`); recipient paired-build preparation (`70bf2e4`) runs no original.
Auxiliary's three attempts before its capacity stop (`54434f5`) attach to no lsd
and establish no operation passage. Evidence:
`.cache/evidence/native-parent-entry-readiness-20261029-r1/report.md`,
`.cache/evidence/native-filesystem-identity-20261029-r1/report.md`,
`.cache/evidence/filesystem-identity-recipient-route-20261029-r1/` and
`.cache/evidence/native-lsd-current-operation-20261029-r1/`.
Balance: 74 new, 63 cleared, 11 remaining. All four GUI checks remain false.
Auxiliary r2 (`9447833`) authenticates fresh lsd154/birth2149310 and arms
LC_MAIN before entry, with zero executed lsd events. Attachment samples our
mldr image-commit RPC in Linux recvmsg; detach samples pread64 fd4/count256/
offset0x1690000 beside a separate GeoServices fd sample. No read return, atomic
fd lineage, main entry, user-container request/reply/external return or volume
consumer is measured. The incomplete unwind, PID namespace warning and missing
independent task-stat birth remain limits. This observation clears no historical
obstacle and establishes no new runtime failure. Evidence:
`.cache/evidence/native-lsd-current-operation-20261029-r2/report.md` and its
`final-verification.json`, `returned-hashes.json`, `qualified-parent-retry.json`
and `independent-final.json`. The 594 frozen files, six returned source/test
hashes and 137-check qualification verify; independent restoration passes.
These checks do not certify a full suite or GUI acceptance.
The next warm replay is now committed as auxiliary r3 (`3f53b82`), below.
The r2 loader samples retain their historical limits.

Kernel r2 (`642f8e1`) executes the narrow public filesystem table component on
xsim-native. Count/fill, all three public getfsstat names and public getmntinfo64
return46 rows; the packed12-byte FSID [1,91493] agrees with the registry and
table for the authored runtime-mount URL. This does not measure original CSI
selected-row copying, VolumeID or FSNode receiving. Host stat-family calls
remain raw156; legacy statfs variants return ENOENT2. Private/extended dispatch,
other covered/inaccessible attachments and surviving clients across a real
server restart remain unqualified. Candidate
`8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053`
remains read-only and receiving-unqualified, with no handoff to another owner.

The final original launchd_sim65/start2222215 completes bootstrap check-in;
the helper issues its spawn request and exits1 after121.442s. Twelve subsequent
samples show main65 in rt_sigsuspend, workers81/87 in recvmsg, worker82 running
and worker88 in rt_sigsuspend. No lsd child or selected-URL request is observed.
The initialization caller and pending operation remain unmeasured. The earlier
SIGILL is a separate attempt, not the final run's blocker. This parent wait
establishes no new backend failure and clears no original receiving obstacle.

All933 frozen candidate files and eight returned hashes verify. Focused checks
pass56 executions with14 lifecycle skips; staged runner checks pass7. Full
discovery is interrupted after1039.778s, exit-15; separate discovery reproduces
three signal-observer failures in4 tests over map_files versus /proc/PID/root
hash-source expectations. No green full suite follows. Independent provider/
dependency restoration passes and the owner is stopped. Evidence:
`.cache/evidence/filesystem-identity-recipient-route-20261029-r2/report.md`
and `finalization.json`. The receipt's commit_pending describes its pre-commit
handoff; `642f8e1` is the committed result. Its frozen limits stay intact.

Kernel parent-operation r3 (`5dd7873`) reuses the same frozen candidate/fir5p
and passes the46-row public component with packed12-byte FSID [1,3460063467]
in a fresh server epoch. The earlier [1,91493] is not a cross-epoch identity.
Original launchd_sim87/start2291707 checks in. The helper exits1 after122.150933s
without an observed lsd child. Attachment is timed12seconds after helper invocation,
not an acknowledged bootstrap receipt. Helper entry into launch_sim_spawn does
not identify the pending wire payload, destination or original API return.

The first qualified original attach times out124 after30.103s; its in-memory
snapshot is not evidence. After correction and fresh synthetic qualification,
replay2 exits0 in0.175s and detaches with a snapshot of five threads87/118/119/124/125.
The namespace warning and unreliable automatic Mach backtrace remain recorded.
Bounded frame-pointer return PCs support nearest-symbol attribution from frozen
candidate segment offsets, not per-frame mapped-byte authentication. The virtual
path hash read fails ENOENT; mapped-provider-hashes.json is empty.

Main87's mldr/pthread teardown, Apple libdispatch and original main return
PC0x10001044d are consistent with dispatch_main, without proving full history.
Thread119 joins _event_manager/semaphore_signal frames to server operations58
signal and60 wait. Signal receive1793272390.137207 and reply0 at1793272390.137268
precede snapshot1793272390.185346; repeated signal/wait replies succeed. Threads118
and124 sample creator/manager semaphore waits;125 has BSD/libdispatch frames.
Neither recvmsg nor these samples diagnose a failing semaphore backend or an
unfinished framework initialization. Pending bootstrap bytes, destination and
callback ownership/entry/return remain unidentified. Helper exit1 is not a decoded
original return. No native fix or numerical clear is diagnosed.

Eight runner checks, two final synthetic observer checks and four changed Python
compiles pass. Report/patch and five returned committed hashes verify; the receipt's
commit_pending is the pre-commit state, now committed as5dd7873. Full discovery
is not repeated, retaining r2's interruption and three reproduced failures.
Independent stopped restoration verifies ten providers/modes/owners, accepted
marker and absence of the added dependency; no atime/ctime repair is claimed.
Sources: `.cache/evidence/filesystem-identity-parent-operation-20261029-r3/`
`report.md` and `finalization.json`. Original CSI/VolumeID/FSNode and all previous
receiving exclusions stay unqualified. Live bootstrap-request r4 next authenticates
the message destination, payload and original callback before changing a backend.
Counts and historical dates remain unchanged.

Auxiliary r3 (`3f53b82`) advances armed-only observation to authenticated
original lsd LC_MAIN at PC 0x100000718, with executed lifetime
[164,2246020,164,2246020]. Pre-attachment is 238.277652 seconds, observer loop
63.512021 seconds and main to final capture is 22.922651 seconds. Initial stack is
our mldr image-commit recvmsg; final samples show five tasks in Linux recvmsg
and one in epoll_wait. Incomplete stacks identify neither the original caller
nor a backend cause. No executed userContainerURL request/reply, decoded external
return, volume continuation or registration completion follows. Missing worker
task-stat births and the debugger namespace warning remain limits; the executed
leader lifetime is joined. No read return or atomic fd lineage is claimed.
All 594 frozen inputs and six returned code/test hashes verify. The unchanged
qualification retry passes 137 checks with zero skips; an incomplete launcher
and two earlier synthetic arm-check failures remain recorded. Independent
restoration passes and auxiliary ends stopped, exit 137. This is a focused scope,
not full-suite qualification. Sources are `docs/native-kernel-aux-progress.md`
and `.cache/evidence/native-lsd-current-operation-20261029-r3/` files
`report.md`, `measured-summary.json` and `final-verification.json`.
The counted userContainerURL external-return/volume obstacle remains unchanged.
Next, identify the original caller owning the receive and measure its real
request, reply and decoded caller return within unchanged bounds. Kernel bootstrap-request r4 `7b546aa` is committed but queued for the next refresh;
this output retains kernel `5dd7873`. Auxiliary receive-owner r5, display backend r4
and kernel helper-first-send r5 are live/uncommitted and excluded. Balance stays 74 new, 63 cleared, 11 remaining; all four
GUI checks remain false. Saved provider stops and the GLM small-task restriction
until 2026-11-02T10:00Z remain in force.

Auxiliary receive-owner r4 (`cd7871c`) preserves three original attempts and
one namespace preparation refusal. Attempt1 ends with ProcessLookupError before
lsd attachment after parent main/activation and public spawn0/wait0/status0.
Attempt2 launches no original process because the mount namespace is missing.
Attempt3 authenticates original lsd148/birth2358281 executing LC_MAIN0x100000718,
joined to the leader task birth. The sole debugger attaches163.352985seconds
after watcher readiness; its36.212144second interval ends in an observer
OverflowError before retaining any transport event. Raw detach is retained,
but completion refuses a clean-detach claim. Independent tracer-free restoration
passes. Attempt4 uses the corrected zero-return frame guard; helper exits1 after
122.134877seconds without public spawn/wait return or lsd attachment. Controller
exit0 is not startup success. The corrected transport path remains unmeasured;
there is no fourth original replay.

No executed transport entry, pending request/response, userContainerURL external
return, volume step, registration completion or original receive ownership is
established. Both mapped GDB frame candidates and bounded raw frame-pointer
candidates remain unvalidated; neither names an original caller. Namespace
warning, partial frames, sole sampled task stat and failed observer logs remain
limits. Source1/source2 each pass137 focused checks; final source3 passes138,
zero skips, including ordinary signal/trap/fault qualification. Separately,
84 normal staged checks pass at integration. Neither scope proves original
request ownership or a clear, and no full-suite claim follows. All three594-file
frozen generations, six returned hashes and125 unchanged predecessor files
verify. All four transaction restorations, both recovery equality checks and
independent final provider/device/exposure/account/quiet-census checks pass;
auxiliary ends stopped, exit137. Full mutable-prefix equality is not claimed.
The historical commit_pending receipt is superseded by committed `cd7871c`.
Sources: committed `docs/native-kernel-aux-progress.md` and
`.cache/evidence/native-lsd-receive-owner-20261029-r4/` files `report.md`,
`final-verification.json` and `measured-summary.json`.
The counted external-return/volume obstacle remains unchanged. Next trigger is
a committed corrected-observer capture joining authenticated original main to
transport entry, mapped original caller/task births, actual request/reply and
external return before the first volume step, within unchanged bounds.

Display r2 (`8c546ec`) preserves `6370606` and measures the CoreServices caller
at frame37 of a qualified 128-frame walk. Original lsd5300/birth2152565 stops
at CoreServices +0x1cb05d in __LSServerMain.cold.3 after __os_log_error_impl.
Actual RAX is 0xe0a306393565d33e; this API returns void, so it is no status
or success result. The enclosing helper returns into LSServerMain +0x1701bf.
The second original, lsd6211/birth2261796, executes
contentsOfDirectoryAtURL:includingPropertiesForKeys:options:error: at +0x170143.
Its actual return at +0x170149 is nil with error137321822316128. After generation10
and the logging return, +0x1701bf retains nil contents and exactly that error
object, joined on the same main-thread birth. Preferences lookup occurs during
formatting of the preceding directory failure. No preferences application is
proved. URL text, NSError domain/code, lower producer and the next registration
request/result remain unmeasured.

Hold this directory failure without a new numeric blocker. Earlier bootstrap
system-container reply `04ef4fb` logs Cocoa256/POSIX45 enumeration of var/db/lsd
before cleanup. The user-container reply `41d25dc`, resource-identifier producer
`6b23ae9` and attribute-boundary `53d26ff` retain separate enumeration POSIX45
scopes with uncaptured producers. Their resource ENOENT and FILEID/PARENTID joins
do not include enumeration. Display r2 now measures the enumeration nil/error
return, but lacks URL/error identity or a lower producer to establish either a
distinct obstacle or equality with those held scopes. An unidentified duplicate
stays held; no count or historical date changes. Sources are committed bootstrap
history and `.cache/evidence/display-preferences-core-services-20261029-r2/`
files `report.md`, `directory-failure-join.json` and `lifecycle-summary.json`.

Normal display hook109 checks pass separately from the two capture qualifications
of105 checks each and29 affected checks. Both frozen587-file generations verify.
Rejected preparations attach to no original. Both controllers finish with failure
null and observation_qualified false; cleanup signals are not natural exits.
Five staging transactions reverse per run; backend capture is truncated at128MiB.
Historical bridge39733 disappears for an unknown reason. Replacement bridge2975466
and accepted-server reconnection retain intermediate failed restoration receipts.
Final independent restoration passes supervisor6505/birth2292142 and
server6513/birth2292152, ten providers,687 assets, Mach/input/bridge and quiet
census. No whole-tree certification, receiving, numeric or GUI clear follows.
At the r2 checkpoint URL/domain/code remained unmeasured. Display r3 below
supersedes that measurement limit; backend producer and registration remain open.
Kernel bootstrap-request r4 `7b546aa` is committed but queued for the next refresh;
this output retains kernel `5dd7873`. Auxiliary receive-owner r5, display backend r4
and kernel helper-first-send r5 are live/uncommitted and excluded.
Balance remains74 new,63 cleared,11 remaining; all four GUI checks remain false.

Display directory-error r3 (`58bfae8`) authenticates original lsd7141/birth2402895
on unchanged202ba975/display-l10-prefix. Original CFURLGetFileSystemRepresentation
at CoreServicesInternal+0x2100b receives URL135014702416960, resolve1 and capacity1044;
its actual AL1 return supplies the staged path
`/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1/device/data/var/db/lsd`.
At+0x2105f that same path reaches _filtered_getattrlist with the24-byte attrlist
`050000000a00008800000000000000000000000000000000`, capacity1084 and options41.
Actual return at+0x21064 is EAX0xffffffff, minus one, with TSD errno45.
The wrapper tail-jumps to getattrlist in static disassembly; its executed filter
branch and backend error producer remain unmeasured. XNU's read-only
`libsyscall/os/tsd.h:37` defines errno slot1 and `bsd/sys/errno.h:146` names45 ENOTSUP.

At+0x211ac _FSURLCreateStandardError receives the same URL and the original mapped
POSIX-domain constant/code45. At+0x15077 CFErrorCreateWithUserInfoKeysAndValues
receives the original Cocoa-domain constant/code256 and three user-info entries.
Object140649239167376 returns at+0x1507c/+0x211b1 and equals the nonnull error
returned with nil directory contents at CoreServices+0x170149. Executed original
CFErrorGetDomain/CFErrorGetCode loads at CF+0x49af2/+0x49b32 independently return
the same object's Cocoa domain/code256. Imported constant slots authenticate domains;
private layouts and void logging registers supply no status. Other getter receivers
remain separate literal events. LSServerMain+0x1701bf retains exactly that error.
After directory-object releases, objc_autoreleasePoolPush at+0x17068e returns
nonnull token135014645796944 at+0x170693. All selected joins have ptid[7141,7141,0]
and sampled main-thread birth2402895. Registration request/result remain unmeasured;
`6370606` shared-memory consumption remains a separate preserved result.

Compare the held bootstrap scopes `04ef4fb`, `41d25dc`, `6b23ae9` and `53d26ff`:
each records var/db/lsd enumeration Cocoa256/POSIX45 without a joined backend
producer. R3 now authenticates display's staged path and error conversion, but
those earlier scopes have no matched path/attrlist/options/backend tuple proving
either equality or a distinct runtime obstacle. Their separate resource ENOENT
and FILEID/PARENTID producers do not identify enumeration. Repeated path/domain/code
diagnosis adds neither a new blocker nor a clear. Both held tree nodes remain;
balance stays74 new,63 cleared,11 remaining, including October29's one clear/zero new.

Two589-file frozen generations and six returned hashes verify at integration.
Two stopped/refused preparations attach to no original; only original3 is an
original attempt. After environment scoping, all107 selected synthetic checks pass
before attachment, including ordinary signal/trap/fault transitions. Earlier107-check
qualification with two fixture errors and the workspace authentication exit127 remain
recorded. No broad discovery ran. Controller SIGTERM cleanup is not a natural exit;
phase finished/failure null/observation_qualified false and helper exit1 do not prove
lsd success. Five staging transactions reverse with exit0; candidate ECHILD is true.
Backend capture is capped/truncated at128MiB. Automatic and independent accepted
restoration pass supervisor7433/birth2429798, server7441/birth2429808, ten providers,
687 assets and Mach/input/bridge/quiet census. Bridge2975466/birth2197502 stays live;
historical bridge39733 loss and restoration failures remain preserved. No receiving,
full-suite, numerical or GUI clear follows. All four acceptance checks remain false.
Sources: committed `58bfae8:docs/native-display-progress.md` and
`.cache/evidence/display-directory-error-producer-20261029-r3/` files `report.md`,
`directory-error-join.json` and `lifecycle-summary.json`. Historical commit-pending
receipts are superseded by `58bfae8`. Next trigger is committed measurement joining
this exact path/attrlist/options/errno45 to the backend producer, then the next
registration request/result; compare held identities again before changing counts.
Saved provider stops and GLM's small-task restriction until2026-11-02T10:00Z persist.

## Stale review

Review date: 2026-10-28. These six annotations reconcile retained evidence only.
Historical daily counts and all CSV values stay unchanged. "Passed later" cites
an existing owner measurement and adds no new clear. Unverified questions are
queued after current work in the day's coordination note; no live task is started
for this review.

### Core startup null worker / iOSUser domain rejects

Counted 2026-10-13, bootstrap. **Superseded** by the separately counted null
prepare hook on 2026-10-13, cleared there as null prepare/fork hook by `db713d7`.
`af1d8a0` records the compound symptom; `148ceab` identifies the null spawn-hook
call and demonstrates dual-domain import. Evidence is
`.cache/evidence/bootstrap-v5-callback-capture/verification.json:8`, the null
`_sys_posix_spawn` table call at offset0x70. The later original spawn is in
`.cache/evidence/bootstrap-v7-runningboard/warm/launchd.log:25` and `:26`:
original xpcproxy is spawned and reports `SPAWNED, code = 0`.

The domain wording needs its original scope. That same log still records
cross-session error134 at lines17-18 and completes bootstrap import at lines19
and38. It proves completed dual-domain imports, not disappearance of rejection
messages, daemon main, full lifecycle or GUI acceptance. This annotation adds
no second clear for the already counted spawn-hook repair.

### Send-dead source callbacks

Counted 2026-10-13, kernel, origin `2f6b8ae`. **Unverified** for an original
process. `ddd57cb`'s
`.cache/evidence/native-manager-priority-v17c/send-dead.json` records successful
registration, send-dead and cancellation callbacks in its `stdout` field, but
its command runs the authored `mach-send-dead-probe-sim` with original Apple
libraries. `502ae42` establishes SFB fence completion without capturing those
original SFB callbacks. Neither is the missing original-consumer passage or a
later counted replacement blocker.

Queued question for display on `xsim-display`, after current work: does original
SFB execute its registration and send-dead handlers? Observe the actual original
consumer's handler entries/results. The historical component success remains
valid within its authored-probe scope; no new live task starts here.

### HID runloop wake / notification-port SIGSEGV

Counted 2026-10-15, display, `d69f97f` through `2152253`. **Unverified** as the
compound item. The runloop part passes later, but the faulting Close operation
does not. Linkage is `4dd5f03` public-stop wake, `47a38ec`/`02fc0aa` NULL-port
diagnosis, `2837b72` skipped Close, then `4ff961c` timed-wait passage.
`.cache/evidence/native-aux-dispatch-timer-20261017/summary.json:35` records
`timed_runloop_result=3`, line38 records `hid_probe_exit_code=0`, and line39 says
`public_stop_called=false`.

The unresolved call is explicit in
`.cache/evidence/display-hid-close-field-v1/result.json:51` and `:52`:
`close_entered=true`, `close_returned=false`; line48 captures SIGSEGV with
RDI0/address0x18. The later natural teardown is an original-library component
result that skips Close, not passage through it:
`.cache/evidence/display-hid-natural-teardown-v1/runtime-v1b/client.stdout:205`,
`:207` and `:216` record skipped Close, release return and exit0. No later
counted blocker establishes supersession.

Queued question for display, after current work on `xsim-display`: does original
backboardd's natural teardown execute this same Close call, or use another
release path? Capture the caller, argument and return without injecting the
invalid NULL operation. This review starts no live task.

### Unexplained v26 WATCHPORTS EPERM

Counted 2026-10-15, kernel, `c94b24f`; dropped from Status on 2026-10-16 without
measurement. **Unverified**. The retained authored five-watch exec in
`.cache/evidence/native-ctl-core-v26-runtime/watchports-exec.json` records public
result1 and harness exit5. The later
`.cache/evidence/native-task-special-v27/verification.json:154` still says
`original_v26_eperm_cause="unknown"`. Unsupported WATCHPORTS45 and Nano/default
role policy are separate ledger obstacles and supply no supersession or passage
of this unexplained result. The original-process inference is limited by its
authored fixture using original libc.

Queued question for kernel auxiliary on `xsim-native-aux`, after current work:
does the unchanged five-watch exec reproduce the same public result1, and which
branch returns it? Preserve the actual request, branch and error rather than
inferring a cause from a later policy failure. No live task starts here.

The queued auxiliary replay on 2026-10-28 runs the unchanged authored fixture
with authenticated original dyld/libc mappings on retained gc2p/252b3db0.
The bounded command ends after185.038seconds without a public spawn result;
startup RPC81 replies0 lack the five-watch arguments and do not settle result1.
The fixture's current wait and the historical result1 producer remain unmeasured.
This item stays **Unverified** and queued, with no count change. Evidence:
`.cache/evidence/native-watchports-stale-20261028-r1/report.md`.

The next replay reaches the unchanged authored fixture's public
`result=0 child=20 requested_count=5 cleanup=0`, with original-libc UUID output.
That public spawn passes within its component scope; the later child report and
exec/reexec checks do not complete. Passive observations capture child loader
reads through FUSE and independent DMG disk waits without joining one FUSE
request. This supplies no original-executable clear or producer for the earlier
result1, so the stale classification remains **Unverified**, counts unchanged.
See `.cache/evidence/native-watchports-wait-20261028-r1/report.md`.

### logd anonymous RW mapping with inheritance NONE

Counted 2026-10-15, kernel, `cf3e171`. **Passed later** in the measured original
warm replay, `9a7a5f6`, capture`d3cbaeb5`. The exact call/return pair is
`events.XSIM_LOGD_MEMORY_SITE[60]` and `[61]` in
`.cache/evidence/bootstrap-v41r2-original-replay-warm-r1-logd-hardware/verification.json`.
Lines5523-5534 record size262144, object0, current/maximum protections3 and
inheritance2, VM_INHERIT_NONE. Line5544 records `kr=0`; line5562 records nonzero
output138444380745728, with original return PC0x100010237 at line5543. Original
logd proceeds to the distinct fileport fault. This is exact original-operation
passage, not merely a different memory-map control. No count is changed and no
additional clear is added to the historical memory-backend accounting.

### backboardd zero-owner unote receive SIGSEGV

Counted 2026-10-17, kernel, `9e2136f`, capture`e02afc17` attempt3. **Unverified**.
The later `ccf6d7f` capture narrows the same operation in
`.cache/evidence/bootstrap-v44-mach-unote-capture-v1/original-udata-timeline.json`:
sequence341 starts deletion at line55 and returns0; sequence343 delivers at
line88; sequence348 receives at line132, with `owner_word=0` at line144.
`3b05250` gives passive survival, not a captured passage of this exact sequence.
No later counted blocker is established as the same obstacle.

Queued question for bootstrap on `xsim-bootstrap`, after current work: does
original backboardd retain the owner through disabled-DISPATCH2 deletion and
terminal acknowledgement? Capture that same delete/delivery/receive lifetime;
kernel owns any backend defect demonstrated by it. No new live task starts here.

The queued bootstrap replay on 2026-10-28 authenticates original backboardd
3863155/start2408745 and its mapped libdispatch sites, but samples only file
loading. The delete/acknowledgement/owner tuple remains unobserved, so this item
stays **Unverified** and queued. Both failed controller attempts are retained;
the separate settled restoration passes. See
`.cache/evidence/bootstrap-backboardd-unote-20261028-r1/report.json`.
No count changes or original-operation passage follow from this replay.
