## Status
Blocker: Original xpcproxy_sim's posix_spawn of Settings now passes attribute admission (dataless policy 2 accepted) but returns ENOENT, because its persisted program path `.../display-recorder-composition-20261109-r8/overlay/Applications/Preferences` points into the r8 overlay, whose `Applications` is an empty mountpoint with no bind in second-boot runs.
Evidence: .cache/evidence/display-springboard-launch-20261109-r15/report.md
Next: Find from the decompile why runningboardd's job Program is `<r8 overlay>/Applications/Preferences` and not `.../Applications/Preferences.app/Preferences` (a bind at the r8 path alone leaves that file absent), then boot under a root path that matches the saved data and repeat the single Settings tap.

## Live: dataless-iopolicy kernel; Settings spawn reaches ENOENT on a persisted r8 overlay path, 2026-11-10

Evidence `.cache/evidence/display-springboard-launch-20261109-r15/report.md`
(OpenAI gpt-6.1-sol; commits 752a7646, ce844582, d447432e and 6c46a83f; brief
SHA 14993691…). Kernel cb54fdc0 (dataless iopolicy), on the new prefix
`display-dataless-r15-prefix`. Three lifetimes, each a fresh copy of r8's
pristine data. Two observer defects were fixed between attempts:
- pseudo-mappings;
- the adapter's six-argument ABI and the return-site mapping hashes.

The qualified spawn observer captured the Settings xpcproxy_sim's adapter
request:
- flags 0x4240 (SETEXEC);
- apptype 0, QoS clamp 0;
- Darwin role 1, options 0x4, dataless policy 2;
- path and argv0
  `/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r8/overlay/Applications/Preferences`.
The raw return was -2 (ENOENT). There is no attribute rejection any more.

Original xpcproxy (196575f6…) then checks the program with access(X_OK) at
0x100002e32. That fails with errno 2, xpcproxy logs INIT 111 and exits 78.

Coordinator observation: the host's r8 overlay `Applications` is an empty
directory. `prepare_applications_bind` stages it as a mountpoint for a
read-only bind of the original Applications, which each run installs only
on its own overlay. The migrated data persists r8's paths (the LS csstore
among them), so second boots look for apps at an unbound path. The r16
worker is verifying this. Cleanup: no live originals or server remain; 32
defunct GDB entries are left in xsim-display.

## Live: Darwin-roles kernel; Settings passes the trampoline spawn, xpcproxy's exec of Preferences fails with 45, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r14/report.md`
(OpenAI gpt-6.1-sol; commits f41b67c6, 4757e5ad and 526e18e5; brief SHA
e3b02093…). Kernel 7a0725a1, on the new prefix `display-roles-r14-prefix`.
Three outer attempts:
- attempt 1 failed before the runtime started;
- attempt 2's private Xvfb `:2` could not be opened; it was fixed with
  `-noreset`;
- attempt 3 is the measured lifetime.
Home came at 811 s. One Settings tap.

At +61.9 s, launchd_sim logged `xpcproxy_sim spawned with pid 2272`, with
SPAWNED code 0. The focal-role trampoline rejection from r13 is gone. At
+106.9 s, the original xpcproxy_sim (196575f6…, Linux 34373) logged
`Service could not initialize: posix_spawn(.../Applications/Preferences)`
and `xpcproxy_sim + 12007 ... 0x2d`, then exited 78. Runningboardd reported
`spawn failed, error=45`. The job dictionary is as in r13; the exact refused
attribute was not traced. No Settings UI appeared; the frames show black,
then home again with the clock at 8:27.

Spotlight:
- role-3 jobs also pass the trampoline and fail at the same xpcproxy stage;
- other Spotlight jobs carry Darwin role 6 (DARWIN_BG), which is not
  admitted, and fail with `trampoline spawn failed: 45`;
- no role-4 job was emitted.
Cleanup restored the providers.

## Live: workqueue kernel; Settings launch reaches runningboardd and fails with role-1 error 45, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r13/report.md`
(OpenAI gpt-6.1-sol; commits 6a0347fe, c02f3f81 and 3e945e4b; brief SHA
5fc15dc0…). Kernel 7374b1bc (workqueue worker growth), display 6a2b15f7, a
second boot from a copy of r8's pristine data, one Settings tap. Home was
received 820 s (13.7 min) after launch.

From the tap:
- +22.2 s: `Touches began`;
- +22.8 s: `Launching application com.apple.Preferences`;
- +26.8 s: `Asked to bootstrap`, then `Bootstrapping app<com.apple.Preferences>`;
- +26.9 s: RBS `Sending launch request`;
- +36.3 s: runningboardd builds the job (20 keys, including
  ProcessType=SystemApp, InitialTaskRole=1, UserName=mobile,
  MaterializeDatalessFiles=true, `_LaunchType`=3, RootedSimulatorPath and a
  Program in the overlay's `Applications/Preferences`);
- +36.7 s: `submitAndStart ... spawn failed, error=45`.

The workqueue samples are consistent with idle-worker reuse: the bucket had
15 workers and 10 busy, and the pool was at 42. Some observer coverage was
lost: the FrontBoard observer joined a widget's process instead of Settings',
and it stopped at its coverage-record limit. The frames show black with the
home indicator. The runtime exited 0 and the providers were restored.

The "bootstrap block never runs" blocker is cleared; its root cause was our
workqueue backend never growing for busy buckets.

## Live: futex kernel; tap handled in 1.3 s, FrontBoard's bootstrap block is enqueued but never runs, 2026-11-09

Evidence `.cache/evidence/display-springboard-launch-20261109-r12/report.md`
(OpenAI gpt-6.1-sol; commits 4593c3e3 and ad45855b; brief SHA 52e23c4c…).
Kernel 1e85f2cd (futex workloop lock plus warning rate limit), display
6a2b15f7, a second boot from a copy of r8's pristine data, prefix
`display-perf-after-prefix`. Private Xvfb, no mirror, one Settings tap, one
lifetime. Home was recognized at 24m28s; that is slower than the perf run's
12m47s, with observers and conditions differing.

The Settings tap went down at 18:51:24.05 UTC. SpringBoard logged `Touches
began` 1.3 s later (r11: about 50 s), `Launching application` at +1.7 s, and
`Asked to bootstrap` and `Creating process` at about +12.2 s.

The qualified FrontBoard observer (dc2664df, requalified 7/7) saw the
constructor return, then the enqueue call at FrontBoard 0x565ec 0.36 s
later, for manager 0x6000036b4210 and process 0x71d125d74b70. Block entry
(0x56639) never fired in the 180 s bracket, and neither did any later site:
manager lock, bootstrap, recursive lock, `_bootstrapAndExec` or RBS. At
enqueue and at the end, the manager lock word was 1287 and then 0, and the
process bootstrap and recursive locks were 0, so no FrontBoard lock is held.

The all-thread snapshot covers 162 threads, of which 161 have their top PC
at the same address (0x71d1bfe19f4b). It is not yet symbolized; per the perf
run it is plausibly the shim's syscall-return path. Frames after the tap are
black. No Settings bootstrap, RBS request or runningboardd job appeared. The
runtime exited 0 and the providers were restored. The outer wrapper hit a
PermissionError on an existing marker (fixed in ad45855b), and the HID
debugger had a cleanup error.

The touch lag is cleared by the futex lock: 1.3 s against about 50 s.

## Offline: both app launches stop after FrontBoard creates the process, before "Bootstrapping", 2026-11-09

Evidence `.cache/evidence/display-app-launch-trace-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 88fe99d0).

From r11's SpringBoard log (FrontBoard runs inside SpringBoard), both
launches got to the same point:
- `Asked to bootstrap a new process` for `app<com.apple.Preferences>` at
  16:56:33.6 UTC, and for mobilecal at 16:59:42.9;
- `Creating process (sync=false)`;
- a workspace created for the process with an `<invalid>` handle.
None reached `Bootstrapping ...`, and no runningboardd request followed.
Calendar's tap later interrupted the Settings transaction, which then logged
"Completed after 88.63s".

In original FrontBoard (14faf5ae…), the path after that log is:
- `_bootstrap_consumeLock_addProcess:` dispatch_asyncs a block (0x56591–0x565ec)
  to the concurrent queue `com.apple.frontboard.process-manager.bootstrap`;
- the block (0x56639) takes the manager lock (+0x48), then the process
  bootstrap lock (+0x7c), then the recursive lock (+0x70);
- `_bootstrapAndExec` (0x2a943) logs "Bootstrapping" and sends the
  `RBSLaunchRequest`.

So the stall is somewhere between the constructor tail or enqueue and
`_bootstrapAndExec`: queue delivery, the manager lock or the process locks.
Which one is unmeasured. Runningboardd shows a working connection from
SpringBoard (the Spotlight requests) and no Preferences or mobilecal request.
The SpringBoard CPU saturation observed during r11 (about 7.5 cores of user
time) is a candidate common cause, not established. A four-breakpoint
rotating observer is designed but not yet qualified.

## Live: taps reach SpringBoard on the named-create kernel; app launch starts, but no spawn reaches runningboardd, 2026-11-09

Evidence `.cache/evidence/display-springboard-input-20261109-r11/report.md`
(OpenAI gpt-6.1-sol; commits 59f43ba0, e70bda9f, 6e0b4243 and b809fc74; brief
SHA 075980d4…). Kernel 705d45a9 (named-create memory entries), on a fresh
prefix `display-recorder-r11-prefix`. Second boot from a copy of r8's
pristine shutdown data. Two original lifetimes: in attempt 1 the HID observer
missed IOKit's versioned path, so no tap was sent. Attempt 2 is the capture.

Backboardd no longer logs `unable to make mach memory entry`. For
SpringBoard's connection, CopyQueue returned a queue (0x7fcfa1707ac0), and
every enqueue and caller return was 0. Backboardd and SpringBoard map the
same 20 KiB `memfd:xsim-named-create`, and their queue head and tail advance
together. There was no "Digitizer event dropped".

Settings tap at 16:53:34 UTC. SpringBoard logged touch began at 16:54:24,
`Icon tapped` at 16:54:29, and `Launching application com.apple.Preferences`
at 16:54:30. The roughly 50 s handler lag fits the observed CPU saturation.
Calendar tap at 16:55:49: `Launching application com.apple.mobilecal` at
16:57:40.

Neither app produced a runningboardd spawn request, a generated job or a
spawn result. Two Spotlight jobs did reach runningboardd and failed with 45:
InitialTaskRole 3 at 16:53:49, and role 4 at 16:57:00.

Frames: the home screen, then a blurred zoom-out of the home screen, then
black with the home indicator (`000017-13`, `000019-18` and `000021-24` under
`/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r11-attempt2/frames/`).
No -70 abort. Cleanup restored the accepted providers.

The `Digitizer event dropped` blocker is cleared (root cause: refused
named-create memory entries).

## Offline: dropped taps trace to a missing HID event queue (named-create memory entry refused), 2026-11-09

Evidence `.cache/evidence/display-hid-dispatch-error-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 082bc517). In original IOKit (4cac30af…),
`IOHIDEventSystemConnectionDispatchEvent` (0x8a358) starts with
0xE00002BC. It returns that unchanged when `CopyQueue` gives null (0x8a3a2).
Queue-full, timeout and bad-port paths return other codes.

The queue is null because `IOHIDEventQueueCreate` (0x8769f) calls
`mach_make_memory_entry_64(..., 0x60003 = NAMED_CREATE|PURGABLE|RW, ...)`.
Backboardd logged that call failing with 0x2e. Our provider's
`duct-tape/src/memory.c:687-705` accepts only SHARE/COPY.
`_io_hideventsystem_queue_create` (0x8d865) still returns 0, so SpringBoard's
connection registers (bundleID com.apple.springboard, pid 100) without a
queue. The `(null)` destination name is a separate Sandbox-preflight label,
not a registration failure.

Kernel is implementing NAMED_CREATE truthfully (kernel r1, 2026-11-09).

## Live: first real taps reach backboardd; delivery to SpringBoard fails with 0xE00002BC, 2026-11-09

Evidence `.cache/evidence/display-springboard-input-20261109-r10/report.md`
(OpenAI gpt-6.1-sol; commits 00fdc14f, 95b0c2e1 and f1f5bbd6; brief SHA
5778dff8…). This is r9's composition: kernel 0faf6d92, display 6a2b15f7, the
IconServices job, and a second boot from a fresh copy of r8's pristine
shutdown data. The viewer ran on a private Xvfb `:2`, with a view-only
mirror on the user's `:1`. No input went to `:1`. Migration completed at
about 7.8 min and home at about 18.7 min. The first minute callback came at
15:40:47 UTC, before the taps.

Two XTEST taps went to the viewer: Settings at 15:41:05 (window 368,372,
normalized 0.848/0.465) and Calendar at 15:44:43. For each, Qt sent
down/up. The Indigo bridge sent the four packets, and original SimulatorHID
(0647ca27…) in original backboardd (f4e3c56c…, Darwin 99) decoded them as
type-11 digitizer events with matching coordinates. Backboardd logged the
contact, a hit test inside the 390×844 region, and the destination
`(null).100 contextID C5B4EDC1`, which is SpringBoard's Darwin PID. Then it
logged `IOHIDEventSystemConnectionDispatchEvent error:0xE00002BC -- Digitizer
event dropped`: four times per tap, two destinations per phase.

No launch request for Settings or Calendar appeared in the SpringBoard,
FrontBoard or runningboardd logs, and the frames show no zoom or app
content. 0xE00002BC is the generic kIOReturnError
(`iokit/IOKit/IOReturn.h:136-144`), so the failing backend is not yet
identified.

Separately, a Spotlight startup launch failed before the taps with POSIX 45
and `InitialTaskRole` 4. At 15:54:16, 13 minutes after the first tap,
SpringBoard took SIGILL in a CoreFoundation/Foundation/CoreUI/UIKitCore
chain. No link to the taps is shown. The minute clock kept ticking with
delays until then. 30 frame pairs were saved. Cleanup restored the accepted
providers; one orphaned GDB zombie was reaped by restarting only
xsim-display.

## Live: second boot reaches home in 18.5 min; SpringBoard's clock ticks every minute and the screen keeps updating, 2026-11-09

Evidence `.cache/evidence/display-springboard-secondboot-20261109-r9/report.md`
(OpenAI gpt-6.1-sol; commits e9f32ecd and 539156f7; brief SHA 0b6d8120…).

Unchanged r8 providers (kernel 0faf6d92, display 6a2b15f7, IconServices
job) on prefix `display-recorder-r8-prefix`. The device data was a reflink
copy of r8's shutdown snapshot; the snapshot itself was verified pristine
afterwards. Only generated paths were relocated; five Apple-written files
naming the r8 tree were left as they were. There was one attempt, with load
1.3 at launch and the viewer on the desktop `:1`.

Second boot, timed from launch:
- 127 s: SpringBoard is born;
- 395 s: `checkIn(first)`;
- 474 s: `FBSServiceMilestoneDataMigrationCompleted` (r8 took about 77 min,
  r7 38 min);
- 1,111 s (18.5 min): the home screen appears.
Original datamigrator ran, but no long plugin pass was seen.

All seven SpringBoardFoundation `mk_timer_arm_leeway` calls returned 0
(port 215835, flags 3, leeway 0). The first deadline was 14:52:59.97 UTC; CF
delivered it at 15:01:17.73, 497.761 s late. The first home image therefore
showed the stale time 2:52. Through that wait, the 2 s samples show the main
thread in Linux recvmsg on fd 1023; expiration and the queue are unmeasured.

Then, at each boundary from 15:02 to 15:06, the whole chain ran: CF delivery
(1.3–2.2 s late, including observer overhead), `_onMachTimer`, a re-arm
returning 0, and `_updateTimeItemsWithDate:`. Each minute had a new SFB
presentation, and the frames read 3:02, 3:03, 3:04, 3:05 and 3:06 (OCR and
visual check; for example `large/frames/000015-13-periodic.png` and
`000019-17-periodic.png`).

The r4 stop, where backboardd presented nothing new because SpringBoard
changed no layers, is cleared. Its root cause was Mach trap 95 missing from
our client library (kernel 0faf6d92). The server did not abort: zero
pending-call diagnostics in 6.8 M new log lines. The final census shows no
server, originals, debuggers or zombies.

## Live: trap-95 kernel lets SpringBoard's minute timer arm (0); run stopped before home, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r8/report.md`
(OpenAI gpt-6.1-sol; commits 36310289 and 0bf9c964; brief SHA 86ccc62c…).
Kernel 0faf6d92 (trap 95 routed), with both timer adapter libraries
installed. Original SpringBoard mapped the overlay adapter. Prefix
`display-recorder-r8-prefix`, fresh device data, one attempt, viewer on the
desktop `:1`.

Migration completed at 4,623 s, slower than r7's 2,306 s. At 14:25:22.705 UTC
SpringBoard armed with port 291639, flags 3, deadline 196295361577971 and
leeway 0, and the raw return was 0. In r7 the same call returned 5. The
deadline was 14:25:59.967 UTC. The controller's inherited ten-second
missing-delivery grace began cleanup at 14:26:13, 14 s after the deadline.
There was no CF callback, `_onMachTimer` or re-arm before that. The screen
still showed the Apple logo; the last presentation is in 14:21.

This is a premature stop by our controller, so callback delivery is
unmeasured and nothing is counted. The server did not abort: there are zero
pending-call diagnostics in 36.8 M new log lines. 11,833 presentations and
79 frame pairs, with no recorder errors. Migration-complete and shutdown
data snapshots are retained under `large/data-snapshots/`, in the r8 prefix
lineage.

## Live: SpringBoard's minute-timer arm returns KERN_FAILURE; home screen on the user's desktop, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r7/report.md`
(OpenAI gpt-6.1-sol; commits a5da8110, 5575477a and d8d94e56; brief SHA
4a96d527…). The composition is r6's with diagnostic kernel f6b20f0e, on
prefix `display-recorder-r7-prefix`. There was one runtime attempt; the
controller exited 0 after 3,412 s.

The server did not abort this time, so the pending-call diagnostic did not
fire. Migration completed at 2,306 s. The home screen was recognized at Unix
1794227799.97; the user watched it on the host desktop (`:1`).

The qualified SpringBoard observer recorded:
- the deadline sample, from continuous time 189078073367465 with timebase
  1/1;
- the arm at 0x1f666: port 280347, flags 3, deadline 189095361578095,
  leeway 0;
- the raw return at 12:25:42.810 UTC: 5, which is KERN_FAILURE
  (`osfmk/mach/kern_return.h:94`).

There was no second arm, no CF callback (0x1f5c6) and no `_onMachTimer` at the
12:37, 12:38 and 12:39 boundaries. A later `_updateTimeItemsWithDate:` from an
uncaptured caller moved the clock from 12:25 to 12:37 at 12:37:09. Main-thread
samples sit in recvmsg on fd 1023. The queue reader failed all three
attachments on GDB C++ type lookup, so the queue count is unmeasured; with a
failed arm it is moot.

Frames: 50 frame/window pairs from 5,133 presentations, with no recorder
errors. Migration-complete and shutdown reflink snapshots of the device data
are retained under `large/data-snapshots/` for a later second-boot round.

IconServices:
- iconservicesagent ran four times; three of those runs exited with SIGSEGV;
- SpringBoard's `com.apple.iconservices` connection failed with
  NSCocoaErrorDomain 4097;
- SpringBoard's iconscache container query succeeded, so the code-signing
  identity fix worked for that query;
- the icons remain placeholders.

Cleanup: zero servers and originals. Three orphaned GDB-helper zombies were
cleared by restarting only xsim-display.

## Live: server abort during migration ends r6; IconServices spawns, crashes once, restarts, 2026-11-09

Evidence `.cache/evidence/display-springboard-minutetimer-20261109-r6/report.md`
(OpenAI gpt-6.1-sol; commits 405fb48c, 51afa576, 24f82f39, fbbcf21a and
f1f348c4; brief SHA 8e5cb01f…).

Composition `display-recorder-composition-20261109-r6` (display 6a2b15f7,
kernel 0858ed08, IconServices job; prefix `display-recorder-r6-prefix`). There
were two attempts. Attempt 1 was stopped after 151 s because the daemon
loader/home paths still named the r4 tree. The paths were relocated and attempt
2 ran.

At 3,258 s, darlingserver PID 110797 aborted with SIGABRT: `terminate ...
std::runtime_error: Thread's pending call overwritten while active`. That
exception is thrown by `Thread::setPendingCall` when a call that is not
InterruptEnter arrives while the thread already has a pending, undispatched
call. The calling thread and the call were not captured. Original SpringBoard
(e16fd052…) had logged `checkIn(first): (waits for migration:YES)`, a
database seeding wait and `databaseWasRebuilt`, but no migration completion.

The clock observer was qualified against a synthetic program and its four
sites were authenticated in SpringBoard. No arm was reached, so nothing about
the timer was measured.

The recorder repair held: 48 frames, no errors, no rejected headers. The last
frame (seq 9162) shows the progress bar without the logo.

IconServices, from logs only:
- lsd's lookup spawned iconservicesagent in the user/1000 domain;
- that agent (Darwin 561) exited with SIGSEGV after about 63 s;
- a second instance (636) started;
- lsd's own `systemgroup.com.apple.lsd.iconscache` query succeeded.
SpringBoard's own lookup and container query were not reached. The closing
audit shows zero servers, originals and zombies.

The user watched this run live through a view-only ffplay mirror of the
viewer's Xvfb (`:2`) on the desktop. Future runs put the viewer on the host
desktop.

## Offline: SpringBoard's minute clock is a Mach timer that never re-arms; recorder repaired; r6 composition staged, 2026-11-09

Evidence `.cache/evidence/display-springboard-clock-mechanism-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 8238ce36) and
`.cache/evidence/display-recorder-composition-20261109-r6/report.md` (commit
fb935112). This is offline: no attach and no launch.

Timing. SpringBoard's CA media time advances at 0.9996 of the host rate, and
its logged wall/continuous pair matches every commit's envelope time to within
0.02–9.8 s. The clock is not running slow; the displayed text is stale.

Mechanism. SpringBoard `SBStatusBarStateAggregator` (SpringBoard.framework
388caface…) registers a minute handler on `SBFMachNextMinuteDateProvider`
(SpringBoardFoundation 3d842558…). That provider computes a continuous-time
deadline from `mach_get_times` (0xcde84). It arms an mk_timer through
`mk_timer_arm_leeway` with flags 3 and leeway 0 (0x1f666), and receives the
expiry on the main CFRunLoop (0x1f5c6 → 0xce49c → `_updateHandlers`, which
re-arms). r4's log has one arm at 05:47:49 UTC and no callback or re-arm. The
server's `mk_timer_arm_trap_internal` honours only bit 0 and compares the
deadline with mach_absolute_time, which matches the reference XNU 12377.1.9.
Bit 2's 26.5 meaning is unknown.

Recorder. `tools/capture_display_frames.py` now forwards and parses each chunk
independently, keeps forwarding after a parse error, and saves the rejected
header. Composition `display-recorder-composition-20261109-r6`:
- display 6a2b15f7;
- kernel 0858ed08;
- the IconServices job;
- new prefix `display-recorder-r6-prefix`.
r6 measures the timer live.

## Live (instrument failure): frame recorder crash ends r5 before home; late commits carry no changes, 2026-11-09

Evidence `.cache/evidence/display-springboard-clockstop-20261109-r5/report.md`
(OpenAI gpt-6.1-sol, commits 8b9050d3, 4d8e6695 and 902786ae; brief SHA
ea980bce…).

Offline from r4's retained payloads: all 1,664 SpringBoard commits after the
last presentation decode completely. 1,648 are 80-byte transactions with the
0x20 change flag false; 16 are 108-byte transactions with three 0x01 object
deletions and the flag false. None has a set-object (0x02), layer-update (0x03)
or animation (0x04) command. The original QuartzCore (548b9d4a…)
`Context::did_commit` (0xc7334) skips `mark_changed` when that flag is false,
so backboardd correctly has nothing to render. The stop is upstream, in
SpringBoard.

Live: one replay of the unchanged r4 composition, with three qualified
backboardd capture attempts. 1,841 frames were exported. Then our host recorder
(`tools/capture_display_frames.py:184`) raised `ValueError: oversized stream
frame` and closed the stream. Original backboardd logged "Framebuffer Server
Died" and took SIGILL at 09:52:20 UTC, and SpringBoard exited after its
migration reply failed. The suspected cause is a partial-forward timeout that
drops a chunk from the parser; it is not proven. This is our instrument's
failure, not an original-process blocker, so it is not counted and the
Blocker line does not name it.

The Blocker line is corrected from r4's "backboardd stops presenting" to
SpringBoard, on the offline classification. Clock times in r4: the frame
presented at 05:55:03 UTC shows 5:47, and the one at 06:09:49 shows 5:55. So
the displayed time lags real time, and the lag grows. The closing audit shows
zero servers, originals and zombies. Load averaged 13 (peak 22).

## Live: Qt shows original SpringBoard's home screen; acceptance check 3 passes (coordinator decision), 2026-11-09

Evidence `.cache/evidence/display-springboard-frames-20261109-r4/report.md`
(OpenAI gpt-6.1-sol, commits f0f935ee and 5e8ba955; brief SHA 170bed7a…). The
r3 composition was replayed with frozen display snapshot 6a2b15f7 and kernel
snapshot 816d6820, at warning-level logging, for 12,638 s; the run stopped on the
3.5-hour limit, not a fault. The closing audit shows zero servers, originals and
zombies.

The Qt viewer window `0x200006` ("iOS runtime display", 480×800) received
12,220 presentations from original backboardd. Every one was authenticated by
SFB audit as Darwin 101 = Linux 85891, image SHA f4e3c56c…. The rasterizer is
QuartzCore's own software renderer, the same composition whose
CA::OGL::SWContext entries were traced on 2026-11-03 (display r7); r4 did not
re-trace it. 207 PNG/window-capture
pairs were saved. For every pair, the SFB payload hash, the Qt payload hash and the
decoded RGBA hash match. The images move from the Apple logo, to the
progress bar, to original SpringBoard's (Darwin 102, Linux 85892, SHA
e16fd052…) home screen at 05:55 UTC. That screen shows a status bar,
two widgets marked "Waiting...", eight app labels (Calendar, Photos,
Reminders, News, Maps, Health, Wallet, Settings) on gray placeholder icons, page
dots, "Search" and two dock placeholders. Examples:
`large/frames/000073-12212-periodic.png` and
`large/frames/000207-12220-last.window.png`.

Coordinator decision: acceptance check 3 passes as written. The check requires
three things, and the evidence covers each:
- The window is captured.
- Its originating simulator processes are original backboardd, which presents,
  and original SpringBoard, whose home-screen layers appear.
- The graphics transfer path is CA commit, then QuartzCore software render,
  IOSurface, SFB, and Qt, with matching hashes.

Scope limits:
- The X server was the display container's headless Xvfb; nothing was shown on
  the host desktop.
- The icons are SpringBoard's placeholders, because lookups of
  `com.apple.iconservices` fail.
- Presentations become sparse and stop. After the home screen there are only 13
  presentations: 05:55:00–05:56:08, then 06:09:49 (clock 5:55), then
  06:44:48 and 06:45:17, both with an identical image. The clock never advances
  through the 84 minutes to shutdown.

Acceptance check 4 (input changes the screen, an app opens, rendering
continues, relaunch) stays open, and the presentation stop blocks it.

Darwin 443 from r3 is the original `com.apple.datamigrator`, identified from its
command line only, with no birth-time image authentication. The server log has
exactly one `thread_policy_get` flavor 3 → 46 result and no saved-reply
collision or panic. Load averaged 64 (peak 136) with the user's QEMU VMs
running.
## Offline: CPU IOSurface lookup waits for its worker instead of a 1 s deadline, 2026-11-09

Evidence `.cache/evidence/display-sfb-lookup-deadline-20261109-r3/report.md`
(OpenAI gpt-6.1-sol, commit 9fb22347). This is offline preparation, so no
provider was frozen and no container was used. The runtime's IOSurface.framework
(`19228dac…`) has `IOSurfaceLookupFromMachPort` (0x66e7) going through
`IOSurfaceClientLookupFromMachPort` to `xpc_connection_send_message_with_reply_sync`
(0x8f0d), with no client deadline. It returns null on connection failure, an
error reply or a missing memory object. XNU `osfmk/mach/message.h:1377`:
MACH_RCV_TIMED_OUT means only that no message arrived, not that the peer is
dead. Our lookup now sends once and waits without an overall deadline. Every
1 s it checks the worker port with `mach_port_type` and fails only if that port
is dead or invalid. Real RPC, shm, map and reference errors still return null.
Tradeoff: a live but hung worker blocks the lookup. Host component tests cover
a 3.2 s slow worker (1 send, 4 receives, success), death during the wait, and
dead or invalid destinations. The 2,959 ms send-reference time in r2 is a full
darlingserver round trip (`mach_kernelrpc.c:222-231` →
`ipc_right.c:1381`), not a timeout. The producer-lifetime concern (each surface's
worker keeps its storage) is unchanged and untested. The display owner freezes
this after the live replay ends.

## SpringBoard completes migration, passes thread_policy_get, and keeps committing for over two hours, 2026-11-09

Evidence `.cache/evidence/display-springboard-keepserving-20261109-r3/report.md`
(OpenAI gpt-6.1-sol, stop-criteria commit 0f1a8589). Display snapshot
`6a2b15f7…` on kernel `816d6820…`, reused prefix `display-lookup-r2-prefix`,
warning-level server log, with written stop criteria. Attempt 1 was a staging
error (a symlinked replay overlay broke the Applications bind). Attempt 2 ran
12,756 s and stopped on the 3.5-hour limit, with no fault or server exit. UTC
timeline:
- 00:42:01 check-in starts.
- 01:12:32 `databaseWasRebuilt`.
- 01:26:13 the known lsd CSStore EACCES, then lsd exits and restarts.
- 01:36:18.949 the migration callback returns error 0; shell check-in
  completes at 01:36:19.944.
- 01:44:05 icon precaching starts.
- 01:46:11.211 the server logs `thread_policy_get flavor=3 result=46 count=1
  get_default=0` for SpringBoard's main thread. That is
  THREAD_PRECEDENCE_POLICY with no current-state backend; XNU
  `osfmk/mach/thread_policy.h:178`.
- After that, SpringBoard carries on through icon precaching, window and scene
  setup, notification providers and widgets.

backboardd receives 14,590 commits: 2,238 from SpringBoard (Darwin 99), 2,236
of them after icon precaching, the last at 04:05:09. Darwin 443 sent 12,330 and
backboardd itself 22. Our SFB listener exported all 12,347 presentations, with
no lookup failure (so the refusal path is still unexercised) and no
"Framebuffer Server Died". The last presentation is at about 02:31, and the
Qt viewer's last frame is 1170x2532 BGRA, rgba SHA-256 `c7ad0d17…`. No frame
image was saved, so its content is unknown. Near the end, SpringBoard keeps
retrying `com.apple.chrono.WidgetRenderer-Default` scenes ("remote process
connection not established"), cause unmeasured. The log has no saved-reply
collision. Host one-minute load was mean 59 / max 131 during the run. The
user's QEMU VMs were running at the same time, so load can't be attributed to
our run. The SpringBoard observer logged 349 GDB thread-object exceptions,
which limits its profile evidence. Cleanup: zero servers, original processes
and zombies. No GUI or acceptance claim.

## Keep-serving SFB listener: 10,183 frames, no lookup failure; replay stopped before migration finished, 2026-11-09

Evidence `.cache/evidence/display-sfb-lookup-20261109-r2/report.md`
(OpenAI gpt-6.1-sol, commit 89543a7b). Our CPU IOSurface lookup now names the
failing stage (RPC, reply, shm open, header map/validate, storage
map/validate, send reference) with result, errno and timing. The listener
refuses only an unresolvable presentation, through its existing `refuse` path
(error 5), and keeps serving. Component tests force each stage to fail and
then succeed. Display snapshot `6a2b15f7…` (92 files) runs on kernel
`816d6820…`, new prefix `display-lookup-r2-prefix`, at
`DSERVER_LOG_LEVEL=warning`. One replay, 3,279 s: 10,183 presentations, all
exported, zero lookup failures (sequence 5129 included). Per-stage maxima are
RPC 259 ms and send reference 2,959 ms. Host load was mean 9.9 / max 16.8,
against debug-level mean 18.8. The server log was 3.8 GB against 9.0 GB. The
log has no `thread_policy_get` and no saved-reply dump. backboardd received
no commits from SpringBoard.

SpringBoard starts check-in at 22:41:21 and gets `databaseWasRebuilt` at
23:10:54. At 23:24:19 lsd fails its atomic CSStore replace (Cocoa 513, POSIX
13), logs the save error, exits on languagePrefChanged and restarts. The child
stopped the run at 23:27:41, treating this as a new blocker. It isn't one: the
same lines appear in the threadinfo run (13:40:31) and the mincore run
(16:12:48), and both runs then completed migration about 15 minutes later
(13:55:37, 16:27:07). So the stop came about 12 minutes too early, and this run
names no new blocker. The full suite had one failure and one error, both
observer-timing tests that pass in isolation.

## SFB lookup: no 5,129-frame limit; 6,500-frame component harness passes, 2026-11-08

Evidence `.cache/evidence/display-sfb-lookup-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, harness commit 473e6b07). This is preparation, not a
measured original run. Retained logs show 3,190 / 3,193 / 10,791 / 5,129
presentations in today's threadinfo / mincore / threadpolicy / saved-reply runs,
and the threadpolicy run had passed 5,129 with no lookup failure. Per
presentation, the listener destroys every received descriptor
(`sfb_listener.c:535-550`). Lookup in our CPU-backed IOSurface
(`native/display/iosurface_cpu.m:195-228`) makes an RPC to the surface's
worker with a 1,000 ms reply deadline, then opens, maps and closes the shm. The
listener's CFRelease drops the extra send right and the mapping. A harness on
xsim-display ran the real listener source and the original SFB serializer with
one real 16x16 surface: 6,500 exports, zero failures, a steady 13 port names,
9 fds and 280-281 maps, at host load 2.4-2.8. The failure did not reproduce.
Open hypotheses: the 1 s lookup deadline expiring under the saved-reply run's
host load (mean 18.8), and the surface worker ignoring its reply-send result
(`iosurface_cpu.m:282`). A separate unmeasured lifetime concern is that each
created surface's worker holds its storage until its receive loop ends
(`:266-312`), with no no-senders retirement. The full suite had one HID
observer timeout, which passed alone.

## Our SFB listener's surface lookup fails; backboardd loses its framebuffer server, 2026-11-08

Evidence `.cache/evidence/display-springboard-savedreply-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, launcher commit 9b485902). Provider `816d6820…`
(saved-reply diagnostics on `325aded3…`), new prefix `display-savedreply-prefix`,
same composition. One attempt, 3,105 s (lifecycle exit 0, cleanup only).
SpringBoard starts shell check-in at 20:46:01 UTC, and LaunchServices registers
174 apps and 152 extensions. Our SFB listener (Darwin 27) presents through
sequence 5128. At 5129 it receives surface port 3371, prints `Presented
IOSurface lookup failed` and takes the exit path at
`native/display/sfb_listener.c:495-496` (return 7; the exit status itself
was not captured). A replacement listener starts. backboardd logs `Framebuffer
Server Died` and takes SIGILL at 21:29:33 in a libdispatch-called frame; its
module is unmapped in the snapshot. At 21:29:36-38, SpringBoard's migration
callback receives BSServiceConnectionErrorDomain 3, and SpringBoard exits 0.
The server stays up until the cleanup SIGTERM. Neither the saved-reply
collision nor a `thread_policy_get` appears in the 9.0 GB log, so neither is
measured. backboardd receives 5,120 commits (4 from itself, 5,116 from Darwin
466), none from SpringBoard.

Correction: the previous entry said migration was "much later than in earlier
runs". That is not supported. Earlier runs also spent about 40-80 minutes before
migration completed. This run's sampling shows the host one-minute load during
the wait was 7.5-31.8 (mean 18.8), up from 2.0 at admission. The live gate
checks load only at launch.

## cfprefsd reply collision aborts the server before SpringBoard's policy request, 2026-11-08

Evidence `.cache/evidence/display-springboard-threadpolicy-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, observer commit 74f99a13). Provider `325aded3…`
(thread_policy_get answers instead of aborting), new prefix
`display-threadpolicy-prefix`, same composition as the mincore run's attempt 2.
One attempt, 3,521 s (lifecycle exit 0, cleanup only). SpringBoard starts shell
check-in at 17:40:23 UTC and waits for migration. LaunchServices rebuilds its
database (SpringBoard gets `databaseWasRebuilt` at 18:22:03). At 18:31:58.737 the server logs `interrupt_enter` for
user cfprefsd (Linux 49006, Darwin 143) worker TID 50808. That worker's
`semaphore_wait` reply carries 14 (KERN_ABORTED, a legitimate interrupted-wait
result per XNU `osfmk/kern/sync_sema.c:615`). At 18:31:58.740 the worker
pushes a reply, and the server throws `Client-pushed reply overwriting existing
saved reply` (`src/call.cpp:219-220`) and exits with SIGABRT (status 134, no
cleanup signal). The cfprefsd identity comes from argv and the RPC log; its
image and Apple stack were not captured. The same guard fired in October for
the ELF loader's stale RPC descriptor (docs/mldr-lifecycle-progress.md). No
`thread_policy_get` appears anywhere in the log, so this run measures nothing
about the policy fix. The new backboard observer stayed attached to exit and
recorded 10,788 commit receives, but none were from SpringBoard (owners 100 and
433). The settled audit shows zero servers, original processes, or zombies.

## SpringBoard passes SQLite's mincore checks; thread_policy_get aborts the server, 2026-11-08

Evidence `.cache/evidence/display-springboard-mincore-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, observer commit 66e99e43). Provider `9b5836ea…`
(unaligned mincore rounds to pages), new prefix `display-mincore-prefix`, same
composition, device data from `prepare_device_data` +
`prepare_installd_directories`. Attempt 1 (26 s) was a staging error: the
adapter payloads were installed as absolute symlinks, launchd_sim got signal 6
and registration returned 1102. Not counted. Attempt 2 ran 5,516 s (lifecycle
exit 0, cleanup only). Between 16:35:13 and 16:35:25 UTC, all seven of
SQLite's `mincore` checks in `fts3TokenizerFunc` (length 8, module
0x600003dc4180 and six callback pointers) return 0. At 16:35:26.850,
execution reaches VM 0x13080d, past the last check. SpringBoard goes on to
icon-label precaching (16:37:00), keyboard framework loading and Dashboard
setup. At 16:38:55.174 the server logs `stub (unsafe): thread_policy_get` for
SpringBoard's main thread (P:44432, Darwin 103), then exits with SIGABRT (wait
status 134, no cleanup signal), and SpringBoard and backboardd exit with it.
The flavor, target thread and Apple caller are not captured. XNU's
implementation starts at `osfmk/kern/thread_policy.c:1283`. backboardd
receives two SpringBoard context commits (16:27:45). The backboard observer
lost its thread objects before icon setup, so later commits are unobserved,
not disproved. No pixels are claimed. The settled audit shows zero servers,
original processes, or zombies.

## thread_info no longer stops the server; SpringBoard reaches icon setup, then SIGILL in SQLite, 2026-11-08

Evidence `.cache/evidence/display-springboard-threadinfo-20261108-r1/report.md`
(OpenAI gpt-6.1-sol). Provider `1f87be2e…` (display lineage plus a thread_info
that returns errors instead of aborting), new prefix
`display-threadinfo-prefix`, same composition. Attempt 1 was a staging error
(device data prepared without `prepare_device_data`), stopped and not counted.
Attempt 2 ran 5,202 s (lifecycle exit 0, cleanup only). At 14:01:44.419 UTC
the server logs `thread_info flavor=5 has no extended accounting backend` for
SpringBoard's main thread (P:39737, Darwin 100), which is the
KERN_NOT_SUPPORTED (46) branch. The client-side return value was not
captured. The server stays up until the lifecycle's own SIGTERM. SpringBoard
continues: Control Center window at 14:02:41, icon creation from 14:03:26,
icon-controller listeners at 14:03:48. At 14:03:48.021 a background dispatch
worker takes SIGILL at the ud2 at libsqlite3 `fts3TokenizerFunc+0x55f` (VM
0x13094f) via `sqlite3_step` → `sqlite3VdbeExec`, called from
`ITSRegisterSQLiteICUTokenizer` (InternationalTextSearch, reached from
ProactiveSupport and AppPredictionClient). The decompile shows the
two-argument registration path calling `mincore` (8 bytes) on the module
pointer and its callbacks, then trapping on a nonzero result. The saved
module pointer 0x600002777640 is nonnull. The failing call's arguments and
errno were not captured. backboardd again receives two SpringBoard context
commits (13:56:18-19); no pixels are claimed. The closing audit shows zero
servers, original processes, or zombies.

## SpringBoard passes the CoreAudio dispatch retry; a thread_info flavor aborts the server, 2026-11-08

Evidence `.cache/evidence/display-springboard-workloop-20261108-r1/report.md`
(OpenAI gpt-6.1-sol). Provider `69a39b5b…` (display lineage, role-2 spawn,
no fixed workloop count), new prefix `display-workloop-registry-prefix`, same
composition as before. One original run (lifecycle exit 0, 5,449 s, cleanup
only). SpringBoard does migration check-in at 12:00:16 UTC and starts application
loading at 12:01:24. SystemStatus relaunches at 12:02:26, and
`_loadApplications:remove:` returns at 12:06:34. CoreAudio still logs no system
object (12:07:26), but none of 514 main-thread samples sit at the old errno-12
sleep (libdispatch 0x2486b), and the main thread goes on to configure
notification destinations. The last main sample, at 12:07:29, is
`-[SpringBoard _startBulletinBoardServer]` →
`-[SBBulletinSpokenObserverGateway init]` → `AFSiriAnnouncementRequestCapabilityManager
addObserver:` → `dispatch_channel_async` → `kevent_id`. At 12:07:36.739 the
server logs `stub (unsafe): thread_info:Unimplemented flavor` for P:34832(104)
T:34832(104), SpringBoard's main thread, and darlingserver exits with status 134
(SIGABRT). The flavor, target and exact caller are not captured. The stub is
in the default case of darlingserver's `duct-tape/src/thread.c` thread_info
(about line 1296). XNU `osfmk/kern/thread.c:2068-2254` implements the
supported flavors and returns KERN_INVALID_ARGUMENT otherwise. Live named
workloops were not counted, because the old observer only reads the 64-slot
array. backboardd receives two SpringBoard context commits (message 40002,
owner 104) at 12:01:01-02; no pixels are claimed.

## systemstatusd runs in display; SpringBoard passes its SystemStatus wait and reaches CoreAudio, 2026-11-08

Evidence `.cache/evidence/display-springboard-systemstatus-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commits `9766e26c`, `3730499f`, `95c7f973`, `906b4736`).
Kernel provider `d6144f0a…` (display lineage with the role-2 spawn adapters),
new prefix `display-systemstatus-role2-prefix`, and the original systemstatusd
plist staged unchanged. SIMULATOR_ROOT is stable and the server namespace has
no tracefs. One original run (exit 0, 5,146.8 s). Original systemstatusd
(Darwin 2479) reaches its run loop. SpringBoard completes migration check-in
(09:51:27 UTC) and starts application loading at 09:52:53. SystemStatus logs
`Server launched, resending data if necessary` at 09:53:36, and SpringBoard
activates the publisher. `_loadApplications:remove:` returns at 09:57:51. The
earlier error 3 and the resend wait (0x4918b) do not recur; a matched
SystemStatus reply is not captured. SpringBoard then sets up Siri audio-route
monitoring. CoreAudio logs `HALC_ProxyObjectMap::_CreateSystemObject: there is
no system object` (09:59:02, 09:59:11). The main thread sits in
`HALC_ShellPlugIn::ConnectToServer` → `dispatch_after` →
`_dispatch_event_loop_poke` → `_dispatch_kq_poll` (0x24772): the errno-12
compare at 0x2485d, then `_dispatch_temporary_resource_shortage`. 54 matching
samples over 524 s. The kevent variant and request are not captured. backboardd
receives two QuartzCore transactions (message 40002) from SpringBoard (Darwin
102) at 09:52:29; no pixels are claimed. LaunchServices: the system and main
saves succeed (09:21:01, 09:23:57). The later replacement fails with POSIX 13
(stores root:root 0660). The relaunched lsd (Darwin 1914) shows no
WrongSimulatorHash and does not reseed, so the stable root works; the store
ownership is still to fix.

## Stable simulator root for reused devices; store ownership still unmeasured, 2026-11-08

Evidence `.cache/evidence/display-lsd-store-persistence-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `2689f79c`). The A/B diagnosis
(`.cache/evidence/ab-lsd-store-persistence-20261108/`, Astra and Sol agree) found
two causes. First, restarted lsd rejects its store (-10817) because CoreServices
`GetCurrentSimulatorRootHash` (0xace84) hashes SIMULATOR_ROOT, version, build
and CPU, and display generated a new root path per run; the recomputed digests
match the log. Second, replacements fail with POSIX 13 because the stores are
root:root 0600 and CSI's `accessx_np` write check (0x23195) runs as Darwin 1000.
`tools/measure_display_render_present.py` now keeps `SIMULATOR_ROOT` unchanged
across replays of a reused device. The prepared environment hashes to the
writer's `458edccc…`, which is an offline check only. The live trace of which
operation creates the stores as root was not run: load stayed above 6 during
the round's own full suite, and no qualified observer yet records Linux
fsuid/fsgid together with Darwin credentials. Full suite: 2,766 tests, two
failures outside the change, both passing on isolated retry.

## Without tracefs, lsd registers every app and SpringBoard loads them, 2026-11-08

Evidence `.cache/evidence/display-springboard-tracefs-isolation-20261108-r1/report.md`
(OpenAI gpt-6-astra; commits `9924ebfa` offline probe, `62e6d2d0` follow-up
observer). Offline, the production getfsstat walker and identity registry
return 44 rows without tracefs and -45 (Linux 95 on that row) with tracefs at
`/sys/kernel/tracing`: one unsupported row rejects the whole table. Live, same
provider `02168691…` and prefix, no tracefs in the server namespace: all 174
bundle and 456 extension registrations succeed; SpringBoard `5:4:2:1`. Attempt
2 (exit 0, 5,881.6 s): SpringBoard completes data-migration check-in at
03:39:27 UTC, logs `Loading application library...` at 03:40:17, accepts 161
SBApplicationInfo records including com.apple.springboard (non-null at
0x7f983df12240), and `_loadApplications:remove:` returns at 03:56:12. The
nil-removal crash is cleared. backboardd receives two QuartzCore transactions
(message 40002) whose contexts belong to SpringBoard (Darwin PID 101) at
03:40:04; no SpringBoard pixels or sustained frames are claimed. At 03:56:52
SpringBoard's lookup of `com.apple.systemstatus.publisher` fails (error 3,
"Couldn't communicate with a helper application") and its main thread sits in
`-[STStatusDomainPublisherXPCServerHandle _internalQueue_resendDataIfNecessary]`
(SystemStatus 0x4918b) in a synchronous XPC send for 310 s of samples. The
runtime ships `com.apple.systemstatusd.plist` (conditioned on the
`SystemStatus/EmbeddedDaemon` feature, excluded on `HasFactoryContent`) and
`com.apple.systemstatusd-nonui.plist` (`HasFactoryContent` only); neither is
staged. Separately, lsd's store replacements fail with Cocoa 513 / POSIX 13
(existing store 0:0 mode 0600) and a restarted lsd rejects the old store
(`WrongSimulatorHash`, -10817) and reseeds; this delays but did not stop
application loading. Kernel follow-up: a truthful policy for unsupported
mount rows (tracefs) in getfsstat.

## SpringBoard registration fails in the volume lookup, 2026-11-08

Evidence `.cache/evidence/display-springboard-registration-20261108-r1/report.md`
(OpenAI gpt-6-astra). Staging fix `c090a65c`: the Applications bind target and
its check now come from `IPHONE_SIMULATOR_ROOT`; lsd scans 158 Applications
and 16 CoreServices apps. Registration observer `tools/measure_display_registration.py`
(pin fix `d05f4e19`). Same provider `02168691…` and prefix
`display-installd-identity-r1-prefix`; attempt 1 lost to a malformed observer
pin (zero events), attempt 2 complete (exit 0, 1,549.8 s). In SpringBoard's
transaction (00:29:19.93–00:29:20.71 UTC), `_FSNodeCreateWithURL` 0,
`_LSContextInit` 0, then inside CoreServicesInternal `createVolumeURL`
(0x1eb3f) `MountInfoPrepare` false and `GetStatfsByFSID` (0x1eef5, via
`getmntinfo_r_np`) -1, and `_LSFindOrRegisterBundleNode` -43; transaction
`5:4:2:0`. All 174 registrations fail the same way. The `(null)` in the
createVolumeURL log line is a cached CF field, not a syscall result. Bootstrap
and display providers differ only in darlingserver. Display's lsd namespace
has tracefs at `/sys/kernel/tracing` (mounted for its signal capture);
bootstrap's has none. `native/darlingserver/filesystem-identity.hpp:36-40`
rejects unlisted filesystem types (tracefs 0x74726163 is not listed) and
`native/filesystem_private_dispatch.c:254-283` fails the whole getfsstat
query on one rejected row. That is a strong candidate, not yet a measured
getfsstat return. Full suite: 2,745 tests, 1 error (bootstrap shutdown-tail
ready-file race; passes alone), 41 skipped.

## installd identity accepted; SpringBoard still sees zero apps, 2026-11-07

Kernel provider `02168691…` (v92 plus installd's validated code-signing
identity, 97889f49), setgroups launcher (helper `verified=1`, `groups=[1000]`),
prefix `display-installd-identity-r1-prefix`, fresh `device/data` 1000:1000,
detached capture: one run, exit 0, 4,675.7 s. UTC timeline:
- lsd seeding starts 20:28:04; system and main stores moved into place at
  20:51:09 and 20:53:41; `_LSSessionSave` succeeds and seeding-complete is
  posted at 20:53:41. A later save at 21:13:09 fails with Cocoa 513 / POSIX 13
  and lsd exits on a language-preference notification (relaunched).
- installd's class-1 and class-14 queries succeed; containermanagerd reconciles
  com.apple.installd and returns count 0, error null. No NOT_CODESIGNED in
  installd or either container manager log. installd's staging
  sandbox-extension request still fails with POSIX 78 (ENOSYS); not shown to
  stop anything.
- SpringBoard: 235 enumerations, all zero apps; DataMigrationCompleted
  21:33:38; invalid self proxies 21:34:28; NSInvalidArgumentException from
  `removeObject:nil` at 21:34:30.
- Full 15.6 GB server log (SHA-256 `25db1422…`): no semaphore diagnostic or
  panic.
- 10,143 SFB presentation exports to backboardd; no SpringBoard render commit
  established. No GUI claim.

The NOT_CODESIGNED obstacle is cleared; the zero-app crash remains open,
now with installd excluded as the cause.

## v92 server: no semaphore panic; SpringBoard migrates, then crashes on zero apps, 2026-11-07

Kernel provider `179b5813…` (v92 darlingserver `ff61ae20`, otherwise the
converged set), with the setgroups launcher (helper logs `groups=[1000]`).
Prefix `display-v92-r1-prefix`, cold copy with `device/data` 1000:1000, detached
capture: one run, exit 0, 6,233 s. UTC timeline:
- lsd saves both stores at 19:15:54 and 19:20:38; a later save fails with POSIX
  13 and lsd restarts.
- installd's NOT_CODESIGNED rejection recurs; this provider does not have the
  installd identity fix.
- SpringBoard passes the point where round 4 aborted (about 88 minutes) and
  reaches `FBSServiceMilestoneDataMigrationCompleted` at 20:06:17.995.
- SpringBoard logs zero apps 268 times, then invalid self proxies and
  ApplicationLibrary initialization.
- At 20:07:31.932, `_loadApplications:remove:` throws on `removeObject:nil`, and
  SpringBoard exits about 74 s after migration.

backboardd exported 7,547 SFB frames; no SpringBoard render commit is
established. The complete 17.95 GB server log has zero
`XSIM_SEMAPHORE_WAIT_RESULT_V90` lines. The launchd_sim THREAD_WAITING panic
is cleared again (reopened earlier on 11-07). No GUI claim.

## Setgroups launcher: lsd saves its stores; installd rejected; semaphore panic recurs, 2026-11-07

Converged provider `cd3816b6…` with bootstrap's setgroups launcher (helper
`adc5306b…`; the helper logs `groups_count=1 groups=[1000]`, `verified=1`),
prefix `display-saved-store-r4-prefix`, cold copy with `device/data`
1000:1000. The capture ran detached: one run, exit 0, 5,904 s, no outside
signal. UTC timeline:
- lsd seeds from 16:42:30; the system store move succeeds at 17:22:19; the
  main store move and `_LSSessionSave` succeed at 17:25:10. This is the first
  store save in display's composition.
- At 17:25:05 and 17:25:08, original installd's bundle-container queries return
  NOT_CODESIGNED, and its content scan fails.
- SpringBoard logs "LSEnumerator returned zero apps" 258 times, from 17:25:15
  to 18:10:12.
- At 17:51:25 lsd fails another main-store save with POSIX 13, exits for
  languagePrefChanged, and restarts at 17:52:56.
- At 18:10:21 darlingserver logs `XSIM_SEMAPHORE_WAIT_RESULT_V90 raw=-1
  site=blocking-handoff` for launchd_sim and aborts, before DataMigrationCompleted.

So the converged server (`f4b61528`: v89 rebuilt with the v90 diagnostic and
v91 wait gate) does not prevent the THREAD_WAITING panic. The clear recorded on
2026-11-06 rested on one 97-minute v91 run, so whether it reopens is a ledger
decision. Zero apps now traces to installd's rejected container query, not to
the store save. No render commit, no GUI claim.

## Converged provider: display's lsd store save now denied; display still uses the old launcher, 2026-11-07

R7 on the kernel's converged provider (`cd3816b6…`), prefix
`display-saved-store-r3-prefix`, cold copy with `device/data` 1000:1000. The
first lsd seeds from 15:06:50 to 15:30:16 UTC. Its system and main store moves
fail at 15:26:37 and 15:30:14, and `_LSSessionSave` fails at 15:30:16, now with
Cocoa 513 / POSIX 13 (permission denied); a further save fails at 16:05:25.
SpringBoard enumerates zero apps from 15:30:20 to 16:08:41. Migration did not
complete within the run, and no semaphore diagnostic appeared.

The ENOSYS (78) result is gone, so `access_extended` is now served. Display's
`parent-job.plist` still launches through
`bootstrap-host-rendezvous-numeric-v53-v2`, which sets UID/GID 1000 without a
group list. Bootstrap's run that saved the stores used the setgroups launcher
(`fd5efb5`, helper snapshot `adc5306b…`), and an unknown group list made
`access_extended` deny lsd on 2026-11-04/05. The likely cause is that launcher.

The worker's own Codex app-server ended the run with SIGTERM at 16:21:32
(command timeout; wrapper exit 143), so the window is incomplete. The render
tool's cleanup provenance was fixed with regression tests. The SpringBoard
symptom is unchanged (zero apps), so this is not counted.

## With the fixed client, display's lsd still cannot save: its provider set lacks bootstrap's components, 2026-11-07

Display ran the R7 workload with the kernel's display provider `2bede67f…`
(v91 set, client `7fbd3c0e…` with the listxattr and setattrlist fixes). It
used new prefix `display-saved-store-r2-prefix` and a cold copy with
`device/data` 1000:1000. One run, 3,508 s, exit 0, no wrapper signal.

Both lsd generations still fail both store moves and `_LSSessionSave`, now
with Cocoa 512 / POSIX 78 (ENOSYS):
- first lsd: moves at 14:07:24 and 14:09:49 UTC;
- second lsd: moves at 14:44:06 and 14:44:08 UTC.

SpringBoard then repeats the empty-library crash:
- migration complete at 14:39:19;
- invalid self proxies at 14:44:09 and 14:44:10;
- `removeObject:nil` at 14:44:11.87.

Bootstrap saves the same stores with provider `06ff37a1…`. A file-by-file
comparison shows display's set differs beyond the client:
- `libxsim_kernel.dylib` and `libxsim_kernel_sim.dylib` are different builds
  (display `8f8da2fb`/`adec2cdf`, bootstrap `5118199f`/`c7d2c1d5`). Bootstrap's
  carry the kernel's later components, including `access_extended` (v88),
  which fixed lsd's ENOSYS (78) store failure on 2026-11-04.
- `darlingserver` differs (display v91 `c42bf169`, bootstrap `99d0e2e4`).

The operation returning 78 is not measured here; the missing `access_extended`
is the likely one. The two owners' provider sets have diverged, and SpringBoard
needs both the v91 wait gate and bootstrap's filesystem components. The
SpringBoard symptom is unchanged, so this is not counted.

## The nil is SpringBoard's own application record, 2026-11-06

Offline (evidence
`.cache/evidence/display-springboard-nil-remove-20261106-r1/report.md`;
SpringBoard launcher `e16fd052…`, implementing framework `388caface…`, both
functions decompiled). In `_loadApplications:remove:`, the object removed at
0x2ed624 is `_systemAppInfo` (`self+0x40`); the crash backtrace's return
address 0x2ed627 matches. `_systemAppInfo` is set from the
`com.apple.springboard` lookup at 0x2ea3ca, which comes back nil when
LaunchServices has no installed SpringBoard record; the log matches ("Application
proxy by bundleID is invalid" for com.apple.springboard). A non-zero app count
alone would not avoid the crash; an accepted SpringBoard record in a saved store
would. The signal-sender wrapper's live qualification now uses a disposable
`--rm --network=none` container when host tracefs is not writable, and it passes
the pre-commit hook.

## SpringBoard waits for lsd, then crashes on an empty application library, 2026-11-06

Round 2 of the 60-minute follow-up (v91 provider `517c41c0…`, prefix
`display-r7-wait-gate-v91-prefix`). The run waited 44 minutes for an idle host
and recorded contention every minute; no wrapper signal was received. UTC
timeline:
- **First lsd:** starts 15:01:17 and seeds from 15:04:06. Its store save fails
  (Cocoa 512) and it posts seeding-complete at 15:26:09.
- **SpringBoard, first enumerations:** "LSEnumerator returned zero apps" from
  15:26:11, repeated every 10 s.
- **Second lsd:** starts 15:42:07 and seeds from 15:42:47.
- **SpringBoard migration:** completes 15:53:41; "Loading application
  library..." at 15:54:38.
- **Second lsd's save:** fails again at 16:06:15.967; seeding-complete at
  16:06:16.050.
- **SpringBoard after that:** zero apps again at 16:06:16.35. "Application
  proxy by bundleID is invalid" for `com.apple.springboard` at 16:06:17.59 and
  by bundleURL at 16:06:17.76. "ApplicationLibrary initialized" at 16:06:17.77.
- **Crash:** at 16:06:19.259, `NSInvalidArgumentException: -[__NSSetM
  removeObject:]: object cannot be nil` in `_loadApplications:remove:`.
- **Cleanup:** the framebuffer service's SIGTERM came afterwards, from
  darlingserver and then host launchd during teardown.

So the 11-06 "Loading application library..." stop was a slow wait on lsd's
seeding, not a hang, and it is not counted. SpringBoard's crash is new.
SpringBoard reads the on-disk LaunchServices store, and lsd never manages to
replace it (bootstrap Blocker), so the display path now depends on the
bootstrap store save.

## Long follow-up run ended early by an outside SIGTERM, 2026-11-06

The first attempt at the 60-minute follow-up (evidence
`.cache/evidence/display-springboard-applibrary-20261106-r1/report.md`) used
the same v91 provider and prefix. It ended after 19.5 minutes, before
migration. The host capture wrapper exited 143 (SIGTERM) from an unrecorded
sender, backboardd asserted "Framebuffer Server Died", and SpringBoard left its
migration check-in on an XPC error at 14:03:15 UTC. The bootstrap owner's full
test suite started at 13:44 UTC, the same minute as this run; the display brief
waited only for the bootstrap live run, not for a suite. This is a measurement
failure, not a new symptom. The run adds one fact: at 13:53:22, two seconds
after lsd began seeding, SpringBoard logged "Database was seeding; client will
retry and block. This is not an error." So SpringBoard does block on lsd's
seeding. The render tool now starts the follow-up at
`FBSServiceMilestoneDataMigrationCompleted`, extends it to 3,600 s, and records
lsd's identity.

## v91 server: no semaphore panic; SpringBoard completes migration, 2026-11-06

R7 replay with the kernel's v91 wait-gate darlingserver (94a2cac) in place of
v90. Provider snapshot SHA-256 `517c41c0…`; only `darlingserver` differs from
v90. The prefix is `display-r7-wait-gate-v91-prefix`. The run started at a load
average of 2.3. The full 28.3 GB server log has no V90 diagnostic or panic, and
the server stayed alive until cleanup's SIGTERM, so the launchd_sim
THREAD_WAITING panic is cleared. Original SpringBoard (SHA-256 `e16fd052…`)
logged:
- `checkIn(first): complete` at 12:11:15.742 UTC (81.6 minutes in);
- `FBSServiceMilestoneDataMigrationCompleted` at 12:11:16.096;
- its first CAContext (`0x60000343c5c0`, Backlight inactive environment) at
  12:11:30.773;
- `Loading application library...` at 12:12:14.591.

Four seconds before that last line,
`_LSContextInitClient` failed with "Database not availabile yet" (POSIX 36,
EINPROGRESS). No later main-thread line appears before cleanup at about
12:26. The first post-migration error, the FrontBoard shared-memory
`sandbox_check` returning 78, did not stop SpringBoard. lsd takes about 26
minutes to seed (bootstrap, 2026-11-06), so the 15-minute follow-up may have
ended during a slow wait on lsd. Per the 2026-11-05 lesson, this is not counted
as a new blocker until a longer window rules that out. A render commit to
backboardd is not measured, and no GUI is claimed.

## Semaphore panic caught: launchd_sim's blocking handoff returns THREAD_WAITING, 2026-11-06

Uninterrupted R7 replay with the kernel's frozen diagnostic darlingserver
(snapshot.json SHA-256 `54fe76fb…`), prefix `display-diagnostic-v90-prefix`.
After 72.7 minutes the server logged (dserver.log line 151,434,274):

    XSIM_SEMAPHORE_WAIT_RESULT_V90 raw=-1 site=blocking-handoff semaphore=0x6096ab85af60 waiter=0x6096ab861ff8

for original launchd_sim (SHA-256 `8ec3fd55…`), Linux PID/TID 423/441,
Darwin 36/48. That thread issues `semaphore_wait` and `semaphore_timedwait`
calls throughout the run. The server aborted 0.2 s later (SIGABRT); SpringBoard
had not logged its migration completion. In XNU, `semaphore_wait_internal`
blocks through `thread_handoff_deallocate` and converts its result
(osfmk/kern/sync_sema.c:774-778); a thread that has actually blocked and been
woken never comes back with THREAD_WAITING (-1), and the conversion accepts
only 0..3 (:604-624). So darlingserver's handoff returned without the thread
having been woken. The waiter is launchd_sim, not SpringBoard; this narrows
the 2026-11-03 panic to a process and value, so the Blocker line changes but
the metrics do not count it. The display render tool now writes passive
per-process identity receipts and scans the server log for the diagnostic
line incrementally. Evidence:
`.cache/evidence/display-r7-uninterrupted-20261106-r1/report.md`; the 20 GB
server log is at `large/run1/dserver.log`.

## R7 rerun with the diagnostic server interrupted before the panic, 2026-11-05

The display owner replayed the R7 workload with the kernel's frozen diagnostic
darlingserver (snapshot.json SHA-256 `54fe76fb…`; only the darlingserver bytes
differ from R7). Attempt 1 failed before launch because the frozen paired
executables were mode 0444; attempt 2 used a private receiving copy with R7's
modes and reached original SpringBoard (Linux PID 513, Darwin PID 102).
SpringBoard waited for its migration reply for 5,114 seconds while backboardd
presented 2,927 frames, until the host shutdown at 22:50 UTC stopped the
container. A scan of the full 22 GB server log finds no
`XSIM_SEMAPHORE_WAIT_RESULT_V90`, `duct-tape panic` or `semaphore_block` line,
so the panic did not recur in that window and its raw value is still unknown.
This is an interrupted observation, not a new symptom; the Blocker line stays.
`tools/measure_display_render_present.py` now takes its output and prefix from
`XSIM_RENDER_OUTPUT` and `XSIM_RENDER_PREFIX`. Evidence:
`.cache/evidence/display-r7-diagnostic-server-20261105-r1/report.md`.

## Offline passive presentation comparison prepared, 2026-11-04

`tools/analyze_display_observer_cadence.py` preserves listener timestamps,
sequences, surface/seed, damage and payload provenance, and compares explicit
observer ON/OFF/ON windows only with matching lifecycle and workload receipts.
Thirty focused host tests pass. Reanalysis joins all 2,873 retained R7 listener
transfers; that capture has no authenticated comparison windows or clock receipt,
so rates in seconds and observer-effect attribution remain unproved. This is
offline preparation, with no new original process run or acceptance change.
Evidence and future integration:
`.cache/evidence/display-observer-cadence-prep-20261104-r1/report.md` and
`integration-recipe.md` in the same directory. Keeping original lifetimes through
full debugger detach and restoring steady-state tracing on reattach still need
controller work after the frozen kernel successor is available.

## Original CPU rendering reaches Qt; a server panic aborts SpringBoard, 2026-11-03

[Report](../.cache/evidence/display-render-present-20261103-r7/report.md).
Decompile-first analysis corrects the previous CA claim: QuartzCore 0x11adee
is a static context sweep, with CA::Transaction* in RDI. Its entry does not
prove a context submission. Actual send 0x11ed88, server lookup 0x167c2a,
creation options, display binding, timer callback, renderer and SFB return
sites are now separate qualified observations. No listener/provider change.

Two original lifecycles reuse the display v87 prefix and frozen composition
96b6d43c. The first has an early image-readiness failure and an explicit late
allocation/renderer coverage gap. The replay arms before all three allocations.
Backboardd Linux 1251/Darwin 103 records 2888 updates, 2887 CA::OGL::SWContext
renderer entries and 2873 successful SFB submissions. Every recorded renderer
destination maps to our allocator's pixels at mapping+4096, stride 4864, on
surfaces 1376257–9. All three registered contexts belong to backboardd 103 or
client 430, bind to display 1, and request displayable:true with capabilities 7.
No SpringBoard creation, actual send or migration reply is captured in this replay.

The final 300 seconds before failure contain 158 updates (0.526667/s), 158
renderer entries and 145 successful submit returns, including one call begun
before the window. SFB and Qt join sequence 2873 and payload aeae40e7. The
retained Qt image shows the Apple logo and progress bar. This is other clients' component evidence;
acceptance check 3 remains open.

At 13:57:28.616985 UTC the owned server exits by SIGABRT, raw wait 134, with no
cleanup signal. Its output names semaphore_block at sync_sema.c:635; clients
then report semaphore_timedwait/mach_msg_overwrite internal -111. SpringBoard
delivers SIGABRT before check-in. The triggering wait result and caller are
unmeasured; last neighboring RPCs are not assigned as the panic's cause.
Outcome (d) is a kernel handoff. The requested five minutes after an actual
SpringBoard send cannot be measured because that send is never reached.

SpringBoard's GDB result preserves its process-exit cleanup error despite
command exit 0; backboardd records exited/error:null and retains its warnings.
The terminal-status marker and dead-server cleanup now prevent a stale progress
file from looking active or cleanup from starting another server. Final observer
qualification passes 41 tests, zero skips/failures/errors. The measured run used
the retained earlier qualified bytes; the cleanup correction is offline only.
Final full discovery passes 2322 tests/40 skips, zero failures/errors, in
2018.975 seconds. The first completed 2320-test run has one
unchanged synthetic HID deadline error; its isolated recheck passes. All attempts
remain in the report. Only display is restarted after accepted restoration;
final census has no server, original process, debugger or zombie. No Apple,
other-owner, metrics or push operation.

## Original migration check-in and SpringBoard application records pass, 2026-11-03

[Report](../.cache/evidence/display-migration-complete-20261103-r6/report.md).
The shared generator stages original installd and its directories on the
unchanged display v87 prefix and accepted host services. Lsd reports174 apps,
setSeedingComplete:YES and an actual header getter return1. The first lifecycle
finishes Data Migration in4925.68s; SpringBoard's original log records successful
check-in, followed by more than ten minutes of observation. Its main thread
then waits in CoreServices _LSContextInitCommon's session-lock path. A debugger
rearm gap misses that first completion's registers and is retained explicitly.

One targeted SpringBoard job replay, on the same running parent/backboardd,
then captures the original backboardd reply/error0, BackBoardServices0x5163b
completion/NSError0 and shell status2 at0x51707. Original SpringBoard
Linux5296/Darwin4072 logs161 distinct added application records, including
com.apple.MobileSMS, com.apple.Preferences and com.apple.mobilesafari. This is
the consumed-record count; a raw LSEnumerator batch return is not instrumented.
Its first observed QuartzCore static context-sweep entry is captured at11:39:21.706401UTC;
the later render/present decompile corrects the former context/submission interpretation.

The Qt window and all three allocator surfaces are retained. They show the
boot logo; SFB's last recorded sequence12315 is attributed to backboardd109,
not joined to SpringBoard's commit. Software-renderer writes for that commit
remain unproved. Acceptance check3 stays open, as do all four GUI checks.
The first post-check-in error is SpringBoard's workspace shared-memory
sandbox_check returning ENOSYS78; initialization continues after that error.

Final-source full discovery passes2305 tests/40 skips with zero failures/errors.
An earlier completed run's synthetic getter error and passing isolated recheck
remain recorded. No Apple, other-owner, metrics or push operation is included.

## Original lsd leaves migration blocked on unstaged installd, 2026-11-03

[Report](../.cache/evidence/display-datamigration-checkin-20261103-r5/report.md).
Independent receiving accepts frozen v87 d4d19675 (371 immutable payloads) and
its unchanged stat baseline. New owned display-datamigration-v87-prefix,
complete display provider96b6d43c; overlay is the report's large/overlay.
The unchanged generator and accepted host services are retained. One original
lifecycle, zero replays. Original backboardd receives the DataMigrationCheckIn
connection and looks up com.apple.datamigrator twice with Mach0/decoded0.
The original embedded datamigrator and migrationpluginwrapper launch
automatically; no datamigrator LaunchDaemon is missing and no job is added.
The progress-host request replies; DMPerformMigrationIfNeeded enters and its
migration request remains pending for2304.414seconds at the final sample.

Decompilation and qualified snapshots join backboardd to datamigrator, then
00LaunchServicesMigrator and lsd. Lsd scans Applications158/CoreServices16,
Frameworks28/PrivateFrameworks126/ExtensionKit172 and reports174 apps/456 plugins.
Its containerized-registration lookup of com.apple.mobile.installd returns3;
Foundation reports4099, the builder receives setSeedingComplete:NO, the header
check returns0 and the migrator forces another rebuild. Outcome(a): bootstrap
must stage the original com.apple.mobile.installd.plist (mobile/mobile,
/usr/libexec/installd). This job is distinct from local built-in enumeration.

V87 does not pass original store persistence here. The selected replacement
returns0 with NSError512 before the renamex_np site; system and user-store logs
report underlying ENOSYS78. No rename return or successful persisted catalog is
claimed. Kernel needs the next actual metadata failure; its component probe
remains a separate passing scope. SpringBoard maps7249920bytes with return0,
nonnull store/URL/error0, but its migration completion and CA commit remain
unhit through252.304seconds after store completion. No SpringBoard enumeration,
frame or acceptance pass follows.

Final observer qualification passes32 tests with zero skips; all resumed PIDs
and starts match, and the33-35second detach/reattach gaps are retained. Observers
detach cleanly. The three short standalone profiles leave defunct GDB children
under container PID1 after correct detach; after original/provider cleanup,
only xsim-display is restarted and its read-only runtime mount recovered.
Post-restart audit passes with no server, original, debugger, helper or zombie;
final-source full discovery passes2287 tests/40 expected skips, zero failures or
errors, in2077.470seconds (command2079.543400seconds). The earlier2285-test
run also passes; no R4 startup-trap recurrence or assertion/timeout change.
No other owner's container/prefix, Apple file, metrics or push is involved.


## Original SpringBoard maps the populated store and waits for migration, 2026-11-03

[Report](../.cache/evidence/display-springboard-enumeration-20261103-r4/report.md).
Reuse display-catalog-v86-prefix with unchanged frozen provider b8ed8ab4;
regenerate current jobs and bind original Applications read-only in the owned
server namespace. Info.plist mode0100664/size1946; composition25c958ed.
Two parent lifecycles use one replay; the first fails before UI import on an
authored absolute overlay link, corrected to relative. One SpringBoard lifecycle.
Lsd4775/Darwin183 scans Applications158/CoreServices16, reports numApplications174
and numPlugins456; v86 atomic-store45 persists independently. SpringBoard4661/
Darwin103 maps7278592bytes with return0/non-null store/URL/error0 at06:01:31UTC.
After623.757seconds no LSEnumerator diagnostic or CA commit is captured.
No consumed app count/three identifiers or SpringBoard surface is claimed.

Decompilation and actual endpoint/request sites name com.apple.backboard.system-app-server,
DataMigrationCheckIn and checkInAfterDataMigrationUsingCompletionBlock:.
Final main stack at623.827seconds remains in synchronous XPC receive via
BackBoardServices0x51323/FrontBoard0x6c5ee. Lookup returns nonnull; no matching
migration completion is captured. Backboardd logs com.apple.datamigrator activation;
its actual exchange is next, without attributing a backend cause from that log.
Qualified observers renew on the same PIDs, detach cleanly; closing provider audit
passes and final census has no server/original/debugger/helper/zombie.

Display discovery:2280 tests,1 unchanged synthetic startup-trap failure,40 skips.
Later independent shared-tree discovery passes2281 tests/40 skips; its receipts
and unchanged display source hashes are verified in the report. Both isolated
affected tests and26 display qualification checks pass. Earlier failures remain
explicit; no assertion/timeout is changed.
No PORTING enumeration/GUI gate passes, metrics change, Apple edit or push.


## Original lsd builds sixteen application records, 2026-11-03

[Report](../.cache/evidence/display-catalog-populated-20261103-r3/report.md).
Independently receives frozen v86 bbbbf3c2 (244 payloads) plus the stat baseline
(1267 payloads), all hashes and immutable membership accepted. New owned prefix
`display-catalog-v86-prefix`, composition snapshot b8ed8ab4. Current generator
creates real Applications directories and binds both Simulator roots to this
round's overlay; accepted display host services are unchanged.
One lifecycle, no replay. Lsd scans Applications0/CoreServices16 apps,
Frameworks28/PrivateFrameworks126/ExtensionKit172 items, and reports
numApplications16. Applications now passes bulk enumeration but rejects
BarcodeScanner.app/Info.plist mode0120777 at MICreateCFBundleEnforcingInfoPlistSize.
The later atomic CSStore replacement fails with underlying error45.
SpringBoard2937/Darwin100 maps5402624bytes with return0 and completes with a
nonnull store/URL/error0 after databaseWasRebuilt. Its LSEnumerator count and
first identifiers remain unobserved; no positive enumeration or GUI gate passes.
Qualified recovery observes the same original process without a lifecycle replay.
Full discovery fails:2256 tests,1 synthetic periodic-sampling failure,40 skips;
no stale pins or other owners' product code are changed. Final observation and
restoration receipts are in the report.


## Original SpringBoard maps the lsd store, 2026-11-03

[Report](../.cache/evidence/display-mapdb-store-mapped-20261103-r2/report.md).
Receiving accepts all 140 v85 and 1267 stat-family payloads, including immutable
membership and SHA-256 guards. New owned `display-mapdb-v85-prefix` uses frozen
composition 077ea3e4 and the same generated lsd-ready/display service selection.
Two original lifecycles use one replay; the first returns zero from CoreTypes registration.
Original lsd568/Darwin179 makes the copied memory entry with return0/name0xb00f
and sends a 656-byte store reply, disposition17, Mach0. Its body exactly matches
SpringBoard452/Darwin101's reply with received name0x7913; the 3768320-byte map
returns0 at 1793663545.888302, address0x706b6c0dc000. Completion has nonnull store
and URL, error0. The earlier 612-byte reply also maps successfully (0x6313).

SpringBoard's first subsequent AppDataStore diagnostic is LSEnumerator returning
zero apps at23:52:15.514039UTC; later enumerations repeat zero. No first app record
exists. Store transport passes, but the combined mapped-store/populated-catalog
gate does not pass, so PORTING and all four acceptance checks remain unchanged.
Qt progress is again attributed to backboardd100, not a SpringBoard transaction.
Ghidra decompiles the CA commit function. A duplicate-role observer failure
is corrected and qualified before reattaching to the same replay process;
a clean60.176-second CA observation captures zero commit events. This bounded
interval does not establish absence of an earlier transaction. Exact
qualification, full-suite and restoration results are recorded in the report. No other owner, Apple file, metrics or push.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Original lsd accepts mapdb and sends a store reply, 2026-11-02 (completed November 3)

[Report](../.cache/evidence/display-lsd-mapdb-served-20261102-r1/report.md).
Frozen v84 and stat-family receiving passes all 26/1267 payload and mode checks.
New owned `display-mapdb-v84-prefix` and this report's `large/overlay` retain the
changed providers; complete frozen composition is d7db1e28. Current generation
retains the accepted display adapters, original diagnosticd and Logging directories.
Covering both host FUSE aliases in the private server namespace makes original
lsd return 0 from CoreTypes registration in the fourth lifecycle. SpringBoard's
mapdb lookup returns 0; lsd accepts the connection and enters its read handler.

Four original lifecycles consume the allowed three replays. All composition,
qualification and observer failures remain in the report. The third lifecycle
captures a nonnull server store/node, callback store/URL and error 0, followed
by a 652-byte reply containing a dead port descriptor and Mach send result 0.
SpringBoard still reports 4097 and zero apps, including after the fourth
lifecycle's registration success. No usable mapdb exchange or PORTING gate pass
is claimed. Client transport bytes remain unmeasured; final serializer-site,
callback-lifetime, staging and subreaper corrections are offline preparation.

A Qt progress capture is attributed to backboardd Darwin PID 99. No SpringBoard
CA commit is captured; CA decompilation times out and no new CA probe is armed.
All four acceptance checks remain unchanged. Full discovery passes 2226 tests
with 40 expected skips; final focused checks and staged hook are in the report.
Only the quiescent display container is restarted to clear 11 debugger helper
zombies. Independent closing verifies the prior ten provider hashes, no server,
original, tracer or zombie. The new prefix/overlay remain retained and stopped;
accepted `display-ofd-r7-prefix`/`display-state-control-r3-overlay` remain cold.
No other owner, metrics, Apple file or push is involved.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Installed IOSurface allocations succeed; SpringBoard retries mapdb, 2026-11-02 R32

[Report](../.cache/evidence/display-iosurface-padding-installed-20261101-r32/report.md).
One unchanged frozen-tool replay gets original launchd_sim past startup without the server abort.
Only output and previous-owner receipt paths change; setup refusals are preserved before launch.
IOSurface.Remote method 2 succeeds three times, allocating 12320768 bytes each.
The listener advertises 1170x2532 and creates Apple's swapchain; backboardd reports that size.
Backboardd logs startup complete and no "CAIOSurfaceCreate: failed to allocate".
No "GetMainScreenInfo width: 0" appears; a SpringBoard BKSDisplayServicesStart return is unmeasured.
The existing SpringBoard observer records zero events, an unsigned-conversion overflow, and detaches.
CADisplay mode count and rectangle remain unmeasured; no frame or GUI is claimed.
Original SpringBoard's mapdb connection returns error 4097 and app enumeration returns zero apps.
No second replay or server fix; restoration and test results are in the report.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Corrected IOSurface allocator mapped; launchd_sim return aborts server, 2026-11-01 R31

[Report](../.cache/evidence/display-iosurface-padding-installed-20261101-r31/report.md).
The host launcher selects the frozen padding allocator and its library/framework paths.
All three IOSurface library copies authenticate; the live server maps the addon library.
Original launchd_sim1978/birth5169981 returns push_reply on thread2007 after S2C mmap.
Darlingserver1737 aborts with "Client tried to push reply outside of interrupt".
The sole lifecycle ends before UI import; zero method2 requests reach the allocator.
Allocation, BKSDisplayServicesStart, CADisplay modes and rectangle remain unmeasured.
Generated UI jobs retain Apple's platform7 IOSurface through the Remote adapter.
Qualification passes140/140; six host-service tests pass; lifecycle exits0 in196.593s.
Accepted restoration passes; no replay, geometry success or GUI claim is made.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Corrected listener advertises mode; SpringBoard reports zero main screen, 2026-11-01 R30

[Report](../.cache/evidence/display-corrected-listener-mode-20261101-r30/report.md).
The corrected frozen listener logs 1170x2532, scale3, refresh14388, LCD,
presentation readiness and Apple SFB swapchain creation in one owned lifecycle.
Original SpringBoard806/birth4958252 then reports BKSDisplayServicesStart's
GetMainScreenInfo width0/height0 at BKSDisplayServices.m:118 and dies.
The unchanged qualified observer captures zero selected events and reports
"Couldn't get registers: No such process" during death, then detaches and is reaped.
Request0x9d28, reply0x9d8c, mode count, rectangle and width predicate are unmeasured.
Neither requested swapchain-failure nor unsupported-SimColorSpace log appears.
Qualification passes139/139 with no skips; the lifecycle exits0 in1054.991s.
Automatic and independent accepted restoration and687-asset verification pass.
The three inherited managed-removal errors persist; no replay or GUI claim.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Empty geometry traced to the old listener, 2026-11-01 (static, no run)

[Findings](../.cache/evidence/coordinator-analytics-20261101/static-display-metadata/ghidra-simdisplay-findings.md).
Original QuartzCore's render server builds display 1's mode list in
`SimDisplay::map_surfaces` (file offset `0x2b282e`) only when the device size
is at least 1 by 1 and the current mode's refresh word (`this+0x6450`, mode
offset 28, hundredths of hertz) is nonzero; otherwise it calls
`set_all_modes` with an empty set and `set_size` with zero. That empty set
and zero rectangle are exactly what R29's 488-byte reply carries and what
`CA::Display::Display::update()` faithfully decodes, so transport and the
client validator are not involved. R29's lifecycle launched the listener
from `display-host-bridge-installable-v3` with only `--width 1170 --height
2532`; that binary (`32af78d9`, source `9d3816ad`) predates the 2026-10-19
mode correction (`9e4bdbd`) and cannot advertise a refresh, and its log has
no "SFB configured mode" line. `tools/run_display_host_services.py` had
hard-coded that kit since 2026-10-29 (`9f397e4`), which is how every display
round since then inherited the empty geometry. The tool now launches the
corrected frozen listener (`display-hid-touch-property-host-handoff-20261024-sol-r1/sfb-listener`,
`cd5ed9f7`, built from the current `sfb_listener.c`) with the measured mode
from `display-sfb-iosurface-padding-addon-v2/host-mode-configuration.json`
and `--display-name LCD`; `tests/test_display_host_services.py` pins the
argv. Analysis by Claude Fable 5.1 with Ghidra 12.1.4 through REA on an
unmodified x86_64 slice; no original process ran, the Blocker line stays
until the next measured run.

## Original CADisplay earlier update and immutable publication measured, 2026-11-01 R29

[Report](../.cache/evidence/display-earlier-storage-publication-20261101-r29/report.md).
One owned lifecycle authenticates original SpringBoard3202/birth1354467.
The29-event capture joins constructor storage140203728584832, original update,
immutable-copy destination132665065881728 and returned CADisplay105553162420736
to FrontBoard configuration105553134190832. All three publication/source/return
joins are true. Constructor mode vector and rectangle are empty/zero. Actual
update uses server24583/display1, no callback source, and sends request0x9d28
with36 bytes/options3. Transport returns0; captured reply ID0x9d8c has size488.
The actual reply validator/application branches are unmeasured. Update returns
with the same empty fields and flag byte8. Original immutable-copy loads/stores
the zero rectangle and copies the empty mode vector, publishes flag byte0x28,
and returns the same CADisplay passed into FrontBoard. Original getters and the
same configuration reach the failed width predicate and assertion.43 live sites
authenticate; observer error is null and normal detach is recorded. No host
cause, reply-layout rejection, geometry injection or provider repair is inferred.

Fresh frozen suite-v1 passes138/138 with zero skips before launch. Candidate
server2621 is proven connected through the short socket before original startup:
fresh hello_status0 and successful delay inhibitor, with bridge peer host PID
joined to container PID via NSpid. Original lsd returns positive/error0 persistent
store; UI import exits0. The earlier API helper exit1 remains separate. Source
export, initial synthetic duplicate-site correction and preparation export error
are preserved. No broad suite, provider/Apple edit, new prefix, other-owner action,
staging/commit or acceptance claim. Root owns the shared PORTING gate-row update.
Restoration and final independent checks are recorded in the report.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Original CADisplay skipped-update storage consumption measured, 2026-11-01 R28

[Continuation report](../.cache/evidence/display-cadisplay-storage-update-20261030-r28/continuation-20261101/report.md).
Original SpringBoard1549/birth925457 supplies immutable CADisplay105553166713856
and configuration105553129914848. Both original getters test current _impl
140283839791920: byte+0x2a1 is0x28, update bit0x10 clear and ZF1.
Execution reaches each skip join with the same receiver, pointer and saved caller.
The already-empty mode vector at+0x98 is copied by original available_modes;
the bounded96-byte output has zero begin/end and enumeration returns0.
Original bounds loads16zero bytes from+0x108 into the captured local, returns
four zero doubles, and publishes that same configuration to SpringBoard's
transformer and bounds getter. The21-event capture has29 authenticated live
sites, error null, normal detach and reaped debugger. Original line62 assertion
and natural SIGSEGV follow before controller cleanup. No update, constructor,
immutable-copy execution or responsible request/reply is inferred. The earlier
storage-population boundary remains unmeasured.

Fresh complete suite-v1 passes137/137 with zero skips on the immutable source
actually used. Initial export-fixture linkage and authored helper alias failures
are preserved; the latter stops before original launch and restores successfully.
One original SpringBoard lifetime is attached in the canonical-path attempt.
Original lsd's positive/error0 persistent load permits the existing original UI
import, which exits0. The API launch helper's earlier exit1 remains separate
from its surviving original child and later startup. Existing limits remain.

The measured lifecycle's final verifier exits1 because cold recovery created a
bridge without a connected-server inhibitor: the server's long UNIX socket path
was unusable. This composition limitation is explicit; it does not identify the
producer of empty display storage. After cleanup, the accepted server is restarted
with the short socket path, preserving providers/prefixes; the bridge records
server-connected/hello_status0 and takes its own logind delay inhibitor.
Independent verification then passes: accepted supervisor2195/birth975240,
server2204/birth975253, all ten provider hashes unchanged, accounts,687assets,
protected read-only mounts, bridge/input/Mach checks and no originals/zombies/tracers.
Inherited three managed-removal errors and metadata time deltas remain recorded.
The full host suite result is retained in the report. No Apple/provider/native
source edit, new prefix, other-owner action, staging/commit or acceptance claim.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Original backboardd UI-job send-dead capture, 2026-11-01 r3

[Continuation report](../.cache/evidence/display-senddead-verify-20261101-r3/continuation-1/report.md).
One of three allowed attempts runs original backboardd237/birth597477 under
original launchd_sim210, using unchanged display-ofd-r7-prefix and
display-state-control-r3-overlay. Owner-only recovery passes after the recorded
host-only prerequisite. Original parent-endpoint lookup now returns0 and the
runtime initializer reports ready_mask7. Executable SimFramebuffer readiness
precedes attachment. Mapped inode, complete SHA and live instruction bytes
authenticate backboardd and all three original SFB hardware sites (creation
0xa93b, activation return0xa9d8 after call0xa9d3, handler0xaa00).
The24.864-second bounded observation records zero hits; source registration
and handler remain unobserved. No peer-death trigger is issued without a
measured registration. Two attempts remain; no unchanged replay is performed.

Six focused suite-v1 tests pass, including signal/trap/fault qualification,
helper reaping and original UI job policy preservation. The debugger helper is
reaped; parent unregister/unload return0. The three inherited managed-service
removal errors persist, but server-owner teardown reaches ECHILD without a
missed deadline. Final independent audit has no server/original/zombie/tracer
and identical installed provider hashes. Functional Status, metrics and all
acceptance checks remain unchanged. Next senddead measurement: follow the
original fence initializer's caller/lifecycle after executable SFB readiness,
then observe creation/activation and ordinary peer receive-right death in one
capture. This result is ready for the coordinator's commit before CADisplay R28.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original backboardd send-dead replay, 2026-10-31 r2

[Report](../.cache/evidence/display-senddead-verify-20261031-r2/report.md).
Registration observed **no**; handler observed **no**. Three launch attempts
on recreated `xsim-display` use accepted `display-ofd-r7-prefix` and the new
Expansion cache bind. Attempt1 fails in the host launcher before original
backboardd. Attempts2/3 reach original backboardd but the installed runtime
host initializer fails its original parent-endpoint lookup (result5), then
exits78 before SFB loads. Attempt3 authenticates original backboardd626/birth
4464721 by mapped inode, whole-image SHA and live bytes; its qualified observer
records target-exited with zero SFB sites/hits. This standalone parent-domain
route does not establish an original launchd_sim UI-job run or an SFB callback
failure. No registration was observed, so no peer-death trigger runs.

Named SFB hardware sites and the shared-library signal/trap/fault qualification
pass four focused checks. The actual Mach-O sites remain unarmed in an original
process. Host receivers report ready in all three attempts. Managed removal
returns errors; server-owner teardown still removes live services, originals
and tracers. Capture-final audit retains one new orphan GDB helper zombie638 under
non-reaping PID1; it is not a live debugger. Attempts1/2 finish without zombies.
The follow-up watcher becomes a subreaper and consumes adopted GDB helpers,
with bounded TERM/KILL cleanup. Five focused tests and two synthetic controller
checks on xsim-display pass; no fourth original launch occurs. A display-only
container restart clears the retained zombie, then the existing read-only
FUSE mount is restored with its recorded library path. Final independent audit
has no server/original/zombie/tracer and unchanged provider bytes. The initial
missing-libfuse mount failure is retained alongside successful restoration.
All provider hashes remain unchanged; no prefix/provider or Apple-file edit.
The senddead row stays open and the functional Status/acceptance checks stay
unchanged. Next: use the genuine simulator-parent lifecycle and capture SFB activation/handler
in that domain; the helper-ownership correction still needs an original attach.

## Display send-dead original-process verification, 2026-10-30

[Report](../.cache/evidence/display-senddead-verify-20261030-r1/report.md).
Verdict: unobserved. The observer `tools/display_senddead_observer.py` is
offline-qualified (2 tests pass), but no original SimulatorFramebuffer host
service process was launched or attached this round, so its Mach send-dead
source registration and handler callback were not sampled in an original
process. The authored probe result in
`.cache/evidence/native-manager-priority-v17c/send-dead.json` remains the only
passing evidence. No Blocker/Next change.
"""
## Original CADisplay getter and storage binding measured; producer still unjoined, 2026-10-30

[R27 report](../.cache/evidence/display-zero-bounds-metadata-20261030-r27/report.md).
Original SpringBoard47510/birth12263805 reaches the same failing bounds predicate.
The immutable-display argument105553177559808 is a live CADisplay, with its
original class metadata declaring _impl:^v at offset8. The current pointer is
0x7f862d704080; the original-display argument has a distinct _impl pointer.
Both getters take libobjc's actual uncached dispatch path and enter original
QuartzCore availableModes0xf6cb and bounds0xfbd7, authenticated against current
mapped bytes and image hashes. Receiver, selector, saved caller and thread match
one invocation. Available-modes enumeration returns0, pointScale returns1,
bounds return32zero bytes, and the same configuration reaches the failed lower
width comparison and assertion. The25-event capture finishes without error.

The executed getter bindings identify the next storage boundary: original
QuartzCore reads the _impl metadata mode set at+0x98 and rectangle at+0x108.
Those C++ storage bytes, their construction/update/copy and any metadata query
or host reply were not captured. No authored omission, replacement geometry or
provider repair is established. The functional Blocker stays unchanged because
the actual metadata-population operation remains unjoined.

Three scoped captures across two owned lifecycles are retained. A late producer
capture on automatic replacement48114/birth12336937 records no events before
controller cleanup SIGTERM. A prearmed producer capture on49160/birth12452098
fails with StopIteration before any site validation/arming, then detaches;
original execution continues to line62 and a natural SIGSEGV. Image-readiness
accepted path substrings during loading. Final code requires executable mapping
rows and retains its exact pre-attachment mapping input; fresh suite-v1 passes
136/136, but that final correction has no original attachment this round.
No fourth capture or unchanged timing replay is attempted.

Both UI imports exit0 after current original positive/error0 persistent loads,
joined to prior R25 completed seeding on the same data/provider composition.
No new seeding event or persisted flag is invented. An unused separately
qualified retained-seeding fallback refuses duplicate import before launching
an original and is reverted from the working source. Source generations and
all failures remain separate in the report. The final SpringBoard watcher
allows one attachment, including refusal, while passive capture retains every
automatic replacement. Original job policy and existing limits are preserved.

Both automatic restorations and independent verifications pass. Final accepted
supervisor49708/birth12493646 and server49717/birth12493660 retain ten provider
bytes/stable metadata/companions, accounts,687assets, protected read-only FUSE,
bridge/input/Mach and no originals/zombies/tracers. Access-time and kernel change-time deltas
are recorded separately. The inherited three managed-removal
errors and red broad-suite1684/44/16 history remain unresolved and distinct.
R23's channel-thread and serialized-reply components remain unproved;
diagnosticd3 remains nonfatal toward installation. Fault instructions remain
unmeasured. No provider/Apple/server/native change, new prefix, other-owner
access, review/delegation, shared PORTING/coordination/metrics edit, Git/index/
staging/commit/push, host portability matrix or boot/frame/GUI/input claim.

Runtime: OpenAI gpt-6.1-sol, high reasoning effort, T3 Code Codex harness.
Inherited source includes Claude Opus5.5 work; no new Claude or GLM work.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Original display input and first failing bounds predicate measured, 2026-10-30

[R26 report](../.cache/evidence/display-transformer-input-20261030-r26/report.md).
On original SpringBoard46068/birth12003728, the failed transformer receives
configuration105553117659136, the same pointer created and published by original
FBSDisplayConfiguration. The original immutable display105553179623968 returns
zero bounds and its availableModes enumeration returns0. The selected non-null
mode105553147081856 returns pointScale1; BSFloatIsZero returns0. FrontBoard
computes zero logical bounds and stores them in configuration+0x28. The actual
SpringBoard bounds getter returns those same32zero bytes.

The first comparison against DBL_MAX passes with CF0/ZF0. The next comparison
at SpringBoard0xa93cec fails: width0 is less than the actual epsilon2^-52,
CF1/ZF0. Original execution reaches assertion target0xa93d43. Height is also0,
but its comparisons do not execute. Point scale is not the failing predicate.
The22-event observer returns following-operation/error null and detaches before
the original line62 assertion and separately logged natural SIGSEGV. The fault
instruction is not measured. No authored-host metadata reply is joined to the
zero display values, so no provider/backend defect or geometry repair is claimed.

One original lifecycle/capture attempt uses unchanged candidate202ba975 and
accepted0fe34c85 with reused prefixes. Its lsd45772 loads the persistent store
successfully instead of repeating fresh seeding. The fresh-seeding-only frontend
gate is therefore corrected through a separately tested supervised UI import
in this same run: it records prior R25 completed seeding on the same data and
providers plus this original positive/error0 store load, without inventing a
fresh completion or persisted flag. Original UI import exits0. The completed
lsd observer detaches; the original daemon continues. No timing replay or time
bound extension is used.

Original observers qualify fresh suite-v1 130/130, including composed raw-double
producer/consumer branches, real RT/trap/fault, image/birth refusals and bounded
detach. The corrective controller separately qualifies14/14 before its original
UI launch. Active debugger bytes remain the first frozen generation; only that
new controller uses the second. Four-site, bounded reads,32events and600-second
UI attachment limits remain; the lifecycle stays1800seconds. Initial host-fixture
mapping refusal from its unresolved .cache symlink is corrected before qualification
and before any original attachment. No full discovery is run.

R23's channel-thread and serialized-reply ownership gaps remain unproved
components; diagnosticd3 remains nonfatal toward installation. No provider,
Apple, server or native edit, new prefix, policy change, inferior call,
other-owner access, review/delegation, shared docs/metrics/coordination edit or
Git/index/staging/commit/push. No boot, rendered app, GUI or input claim.
Automatic and independent accepted restoration, inherited three managed-removal
errors and the red broad-suite history are recorded separately in the report.

Runtime: OpenAI gpt-6.1-sol, high reasoning effort, T3 Code Codex harness.
Inherited source includes Claude Opus5.5 work.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Original SpringBoard reaches display transformation and asserts after successful seeding, 2026-10-30

[R25 report](../.cache/evidence/display-springboard-after-seeding-20261030-r25/report.md).
Attempt2 uses the existing display lifecycle and unchanged candidate202ba975/
accepted0fe34c85 compositions with their reused prefixes. A fresh original lsd
successfully completes seeding before the original launchctl UI import is
permitted. The import exits0; original runningboardd44441, backboardd44444 and
SpringBoard44445/birth11715744 are independently authenticated by the existing
passive main-image capture. Original job semantics are preserved by the existing
UI generator; the staged data symlink resolves to the same seeded device data.

SpringBoard's host initializer completes ready_mask7 with its child bootstrap
port unchanged. Original backboardd logs SimulatorHID initialization and window
server startup. At13:28:05.804508UTC, original SpringBoard[436] reports an assertion
in -[SBMainDisplayConfigurationTransformer transformDisplayConfiguration:] at
SBMainDisplayConfigurationTransformer.m:62 and prints its exception stack through
FBSDisplayMonitor, FBSystemShellInitialize and SBSystemAppMain. Original launchd_sim
records its natural SIGSEGV exit at13:28:08.013920UTC, before controller cleanup.
The passive status joins container44445 to Darwin436. Eighteen of nineteen printed
frames project into recorded live mappings; original image hashes accompany the
projection. The assertion input, failed predicate and later fault instruction
are unmeasured, so no backend defect or provider fix is inferred.

RunningBoard's mapdb4097 and other earlier errors, and SpringBoard's backup
exclusion/peer-attribute errors, are recorded separately from the subsequent
display assertion. R24's diagnosticd3 remains a consumed nonfatal logging result;
its persistent-store null did not block seeding. R23's channel-thread and
serialized-reply ownership components remain unproved. No new channel framework,
Apple/provider/server/native change, new prefix, cross-owner action, review,
delegation, shared PORTING/metrics edit, Git/index/staging/commit/push or full-suite
discovery. No boot, rendered screen, GUI or input claim follows.

Fresh suite-v1 passes128/128 before attachment. Attempt1 passes qualification but
fails UI staging on a missing tools import path before the original launchd_sim
run; its automatic accepted restoration passes. A real container-side staging
control verifies the corrected source before attempt2. Existing observer and
controller limits remain, including the1800-second lifecycle ceiling. Final
automatic and independent restoration receipts, inherited three managed-removal
errors and inherited red broad-suite history are scoped in the report.

Runtime: OpenAI gpt-6.1-sol, high reasoning effort, T3 Code Codex harness.
Inherited final R23/R24 code includes Claude Opus5.5 work.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Original lsd passes diagnosticd error 3 and completes installation seeding, 2026-10-30

[R24 report](../.cache/evidence/display-post-diagnosticd-installation-20261030-r24/report.md).
One fresh original lsd42567/birth11416135 consumes diagnosticd transport0/error3/API3
at its saved return on the same main-thread frame. The executed nonzero branch
leaves port0, pipe creation returns null, libtrace takes its null-pipe exit,
and the saved original CoreServices caller continues into persistent-store
creation. That call returns null/error, but execution subsequently dispatches
the same builder into its real seeding worker42762. No filesystem backend cause
or filesystem blocker is inferred from the persistent-store error object.

Original lsd looks up com.apple.mobile.installd with transport0/reply-error0,
gets port38919, and invokes triggerRegistrationForContainerizedContentForOptions:withCompletion:.
Original Apple installd42795 is independently authenticated by the passive
capture. The callback in lsd42877 receives error0; system scan, context save,
and container scan all succeed. The original enumerator returns true, the
same builder receives setSeedingComplete:YES, and its worker returns.
There is no failing operation through this requested installation continuation;
the next operation after successful seeding is outside this capture. This is
component evidence, not a Simulator boot, SpringBoard frame or GUI result.

The R23 server-thread41224/client-thread41438 handoff and serialized reply
ownership remain unproved components, not an established installation defect.
R24 does not attempt those joins. Callback invoke/context and the original
consumer results are recorded; forwarding between stack and copied callback
cell addresses is not measured or claimed.

Fresh strict qualification passes116/116 before attachment; the strengthened
composed caller/branch/next-operation fixture executes real nonzero/null branches
with RT/trap/fault delivery. Three preparation refusals start no controller or
original: duplicate qualification input, absent output directory, and an inherited
wrong-provider fixture reap timeout. R24 uses the existing four-site/128-event
bounds, records76 original events, and detaches without observer error. No broad
suite discovery is run; inherited red1684/44/16 remains separate. Final restoration
receipts and inherited managed-cleanup errors are scoped in the report.

All owner edits remain unstaged and the index is untouched. No provider-source,
Apple, server or native changes, new prefix, other-owner work, delegation,
shared PORTING/metrics edit, Git mutation, staging, commit or push.

Runtime: OpenAI gpt-6.1-sol, high reasoning, T3 Code Codex harness. Reused final
R23 source includes Claude Opus5.5 and OpenAI gpt-6.1-sol contributions.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Diagnosticd copyout traced into the original handler except the reading thread, 2026-10-30

[Report](../.cache/evidence/display-diagnosticd-receiver-handler-20261030-r23/report.md). This is the single user-authorized additional R23 original (overall attempt 4), run by Claude Opus 5.5. Selected lsd 41304's request is copied out (return 0) into channel buffer D=132222230109768, 240 bytes, by a worker impersonating launchd_sim TID 41224. The enclosing fill returns at its single call site with reply `ext` [D,240], port 6159. Original libdispatch `_dispatch_mach_merge_msg` then reads D on TID 41438, after that reply. It creates dispatch_mach_msg 140471602006080 with an inline copy, and that object is not disposed before the handler. The handler on TID 41438 receives that object at +0x58, decodes 804 and sets error 3. lsd consumes 3. Four later fills for TID 41224 rewrite D only after the merge.

The join stops at `merge_owner_thread`. D is the channel's registered receive buffer, not a thread buffer. The server impersonated 41224, and which client thread received the selected fill reply is unmeasured. The serialized reply to lsd was not attempted. Blocker narrowed accordingly.

Fresh strict qualification passed 148/148 before the controller started. Native controls cover the fill return, wrong owner, impersonation handoff, refill, recycled message object, signals, trap, fault and timeout/detach. A first launch was refused at qualification because the generation lacked its `.cache` symlink; no original started, and it is preserved separately. The run exits 0 in 1603.870 s. Automatic and independent restoration pass: supervisor 41882/server 41891, ten providers, 687 assets, retained bridge. The three inherited managed-removal errors and red 1684/44/16 remain. No provider, server or Apple change, no new prefix, no other-owner action and no GUI claim.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>



## Interrupted R23 handler handoff and preservation, 2026-10-30

[Preservation report](../.cache/evidence/display-r23-filter-preservation-20261030/report.md) binds the unchanged [brief](../.cache/evidence/display-diagnosticd-receiver-handler-20261030-r23/brief.md) and [filter stop](../.cache/evidence/display-diagnosticd-receiver-handler-20261030-r23/filter-stop.json), exact Codex gpt-6.1-sol high/priority generation and verbatim rejection. All three R23 attempts are retained: actual installed-layout observer errors in runs1/2 despite strict137, then strict139 run3 with zero selected ownership events and an original lsd fault, cancelled through its existing controller after the filter. The selected handler/serialized-reply chain remains unproved; R22's identified receiver/copyout return0 remains farther measured evidence. No fourth R23 original, technical retry or inferred fault cause follows.

Existing automatic and independent accepted restoration pass; candidate stopped, accepted ten providers/687 assets/retained bridge restored, and three inherited managed-removal errors remain. Exact source generations and raw outputs are read-only; host controls do not retroactively qualify failed original transitions. The known source-final observer/test and isolated installation fixture are preserved in this change without claiming an original handoff success.

The installation-fixture correction uses its own authored configuration, preserves the complete original job semantics/round-trip bytes and verifies existing-job/receipt refusal. A populated authored preimage reproduces the prior failure; seven corrected tests pass with live configuration reads/copying forbidden. The earlier normal R22 run140/1 remains retained, and later normal checks use these corrected bytes as a separate scope. No production installation policy or Apple bytes change.

Claude remains permitted only for blocker updates, the GLM long-capture restriction remains, and the R23 capture cap is exhausted; technical reroute is held rather than silently reset. All four GUI acceptance checks remain false.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Diagnosticd impersonated owner and successful copyout measured, 2026-10-30

Selected original lsd36508/birth9577106 owns Call104034102807440 and consumes
transport0/lower0/getter3/API3/caller3. Seven records follow kmsg128755670547888
through send, queue removal, put, copyout entry/return0 and free. The PID-1 worker
actually impersonates Thread104034102499392, Process104034102409440 owned by
original launchd_sim36387/birth9537779, TID36431/birth9542400, reciprocal dtape
context verified. Impersonated activeCall0; no /proc/-1 identity is invented.

Copyout source128755670484440/destination134422881316424/size240 returns0 with
unchanged worker/owner before free. Original candidate handler TID36642/birth9606811
receives wire140241921929608, decodes804/sets3/demux0/reply0. The transition into
that invocation and serialized reply-to-selected-consumption remain unmeasured.
Blocker unchanged because those missing edges still prevent naming its reply producer.

One original attempt exits0/1014.884s after fresh frozen strict136/136 and native
PID-1 impersonation/copyout/signals/trap/fault/timeout/detach and refusal controls.
Maximum sites3/budget32 remain. Client/receiver following-operation and backend
bounded detach all have null errors; authenticated deliberate controller stop follows
complete consumer return. Original launch helper exits1; later lsd progress is measured
independently. Initial preparation errors retained. No provider/server/Apple changes.

Automatic and independent1 accepted restoration pass supervisor36848/server36857,
ten providers/687 assets, accepted bytes/metadata/accounts/inventory/input/Mach/
mount/quiet/bridge. Empty observer cleanup errors; three inherited managed-removal
errors and red1684/44/16 remain. No broad suite, delegation, shared gate/metrics,
Git/index/staging/commit/push, other-owner action or GUI claim.

Evidence: `.cache/evidence/display-diagnosticd-receiver-copyout-20261030-r22/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Diagnosticd selected Call and request lifetime measured, 2026-10-30

Original lsd35343/birth9250825 consumes transport0/lower0, getter3, API/caller3.
Actual TLS Thread98951283823360 owns Call98951284045728 with the exact selected
user buffer140298142375016 and172-byte send. Five events follow kernel message
134142902129520 through copyin/send, queue removal at the installed queue-list
offset72, delivery entry and executed free boundary. The free observer stays
armed across that life; reused addresses cannot extend it. Bodies remain filters.

Delivery executes on TLS Thread134142901774912, PID/TID-1, active Call0,
impersonating Thread98951283710880. Its destination135234036964936 differs
from candidate original launchd_sim35238's wire buffer140627286184504.
Impersonated ownership and the storage/serialization transition into that receiver,
plus the serialized reply-to-selected-consumption lifetime, remain unmeasured.
Blocker unchanged because those edges still prevent naming a unique reply producer.
The next scope is this worker/impersonation-to-original-receiver boundary.

Two original attempts only. Attempt1 measures selected Call/send/removal then
fails its delivery procfs assumption; its transient final tracer audit/stop error
is retained and independent2 restoration passes. The single continuation records
all five events with null errors; fresh strict135/135 and native real signals,
trap/fault/timeout/detach plus absent-procfs delivery controls pass first.
It exits0/811.089s after complete consumer return and authenticated controller stop.
Maximum simultaneous sites3, budget32 and all existing time/read extents remain.

Automatic and independent3 accepted restoration pass supervisor35667/server35676,
ten providers/687 assets, bytes/metadata/accounts/inventory/processes/input/Mach/
mount/quiet/retained bridge. Observer cleanup errors empty; three inherited
managed-removal errors and red1684/44/16 remain. Provider compositions, prefixes,
overlay and bridge remain unchanged. No new provider/server/Apple changes, GUI
claim, broad suite, shared gate/count edit, delegation, Git/index/staging/commit/push.

Evidence: `.cache/evidence/display-diagnosticd-delivery-ownership-20261030-r21/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Diagnosticd sender lifetime measured; selected delivery remains open, 2026-10-30

Original lsd33061/birth8931248 consumes transport0/lower0, getter RAX3, API/caller3.
Live server32681/birth8886929 reads the actual ipc_space task, enclosing dtape task
and reciprocal Process context: Linux PID/birth/namespace match the selected client;
saved PID130 and audit PID130/pidversion183 match the current receiver trailer.
Original launchd_sim32929/birth8888762 independently receives/decode804/setter3/
demux0/reply-call0. This measures sender-lifetime association, not unique delivery.

Two hardware sites record16 copyins and16 sends using three reused kernel-message
addresses. Adjacent pointer pairs and all send queue/receive-table checks pass;
selected user buffer/Call ownership, allocation lifetime, dequeue/receiver buffer
and serialized reply-to-consumption joins remain unproved. The Blocker retains
its diagnosticd scope because these missing edges still prevent naming the producer.

Fresh frozen strict134/134 and exact host/native signals/trap/fault/timeout/detach
controls pass before one original capture, exit0/1002.204146s. All observers have
null errors; backend reaches its32-event bound, client and receiver finish their
following operations. Authenticated controller SIGTERM follows complete consumer
return. Existing limits, compositions, prefixes/overlay and retained bridge remain.
Automatic and independent1 accepted restoration pass supervisor33524/server33533,
ten providers/687 assets, accounts/inventory/input/Mach/quiet census/bridge.
Three inherited managed-removal errors remain; observer cleanup errors empty.
Inherited red1684/44/16 is separate. No provider/server/Apple changes, GUI claim,
shared gate/count edit, staging, commit, push or delegation.

Evidence: `.cache/evidence/display-diagnosticd-transaction-identity-20261030-r20/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Current diagnosticd candidate inside selected send/consume interval, 2026-10-30

Fresh original lsd31932/birth8726663 consumes transport0/lower0, getter full RAX3,
API/caller3. Receiver readiness precedes selection; original launchd_sim31807/
birth8690553, thread32066/birth8760542 executes current diagnosticd receive,
decode804, backend error setter3, demux0 and reply-call0 inside the selected
send/consume interval. The candidate audit PID125/pidversion169 has no independent
Linux-lifetime association; unique request delivery and serialized reply join are
also absent. This current candidate does not identify the selected producer.

Small atomic generation/readiness receipts exclude earlier candidates, validate
current Linux birth/PID namespace and wait at most two seconds before client send;
there is no stopped-send receive dependency. Fresh frozen strict133/133 precedes
one original run, exit0/915.509588s including qualification. Both observers finish
with null error; authenticated controller SIGTERM follows complete consumer return.
All existing site/read/event/time limits remain; inherited red1684/44/16 is separate.

Automatic and independent accepted restoration pass supervisor32274/server32283,
ten providers/687 assets, accounts/inventory/input/Mach/quiet census/retained bridge.
First independent check's missing socket-link refusal remains; corrected independent2
passes. Three inherited managed-removal errors remain, observer cleanup errors empty.
No provider/service/Apple changes, shared gate/count changes, staging or commit.

Evidence: `.cache/evidence/display-diagnosticd-current-receiver-20261030-r19/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Coordinator R18 blocked-correlation checkpoint and postcapture fixture, 2026-10-29

The [review](../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordinator-review.json) is blocked for complete receiver validation/further producer attachment. Candidate reply precedes selected send by85.625328213s; both messages declare172 bytes, their148-byte bodies match and headers differ. Payload collision is not transaction identity. Neither authentication has the independent Linux-lifetime↔Darwin audit PID/pidversion or unique delivery witness needed to bind that candidate to the selected client. Serializer tracing stays held; no receiver/producer/backend/installation diagnosis follows.

Root added the missing no-setter synthetic execution after the original capture: both setter sites remain distinct and armed while the fixture branches around them, demux/send retire them, exact request/thread/birth/reply joins hold, and hardware-slot/signals/trap/fault assertions remain. Its separate staged-hook receipt validates the changed test; original frozen131 and blocked review remain unchanged and do not cover this added case. Any future attachment still needs fresh exact strict qualification and a concrete sender/delivery interface.

Root parks the incomplete receiver-binding route and requests [read-only FULLPATH relink recovery](../.cache/evidence/coordinator-display-fullpath-relink-recovery-20261029/) for the already measured attribute rejection. This is preparation for a kernel-owned frozen provider handoff and display receiving, not a live round, code repair or gate/count advance.


## Earlier diagnosticd reply and selected-request correlation gap, 2026-10-29

Original lsd28452/birth6016443 again consumes getter RAX3 after transport0/lower0
and returns API/caller EAX3. Original launchd_sim28343/birth5984782 separately
executes diagnosticd receive/decode, error setter RDX3, demux0 and reply-call0.
That reply return precedes the selected client send by85.625328213 seconds.
Their wire bodies are identical, proving payload equality cannot identify the
transaction. Candidate audit Darwin PID177/generation203 is not independently
bound to the selected Linux sender lifetime. The actual receiver and producer
join remains open; no namespace or backend cause follows from error3.

Fresh frozen strict qualification131/131 precedes one bounded capture, exit0/
871.787629s including qualification. Eighteen checks document consumer/object
observations and the precise correlation gap. No retry for more site hits.
Automatic and independent restoration pass supervisor28815/server28824, ten
providers/687 assets, accounts/inventory/input/Mach/quiet census/retained bridge.
Three inherited managed-removal errors remain, observer cleanup errors empty;
red1684/44/16 stays separate and all four acceptance checks stay open. The five
approved paths remain unstaged for parent-only integration.

Evidence: `.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Diagnosticd internal reply and executed error consumer, 2026-10-29

Original lsd27478/birth5796650 returns lower interface0, then passes its internal
reply140302949054608 to the executed `error` getter. Full RAX3/scalar3 reaches
release R14, API return3 and saved endpoint return3. Internal output cell
140737486249552 differs from caller cell140737486249648, which remains null.
Transport0 is separate. No lower-status3 bypass executes in this capture.
Receiver, producer and installation causality remain unassigned.

All18 joins pass with73 events/75 mapped validations and observer error null.
Exact frozen suite-v1 passes128/128 with RT/trap/fault before attachment; focused
preparation failures and unused interrupted source copy are retained. R16's126/127,
normal staged131 and final R17 generation stay separate. One bounded capture,
exit0/920.589253s, ends with authenticated controller SIGTERM after the saved
endpoint return. Existing time/site limits and24-frame engine remain unchanged.

Automatic and independent accepted restoration pass supervisor27808/server27817,
ten providers/687 assets, accounts/inventory/input/Mach/quiet census and retained
bridge3620498/birth3907814. Three inherited managed removal errors persist;
observer cleanup errors are empty. Full discovery remains inherited red1684/44/16;
no broad rerun, shared gate/metric changes, staging or commit.

Evidence: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Actual pending lookup name, wire and return, 2026-10-29

Fresh original lsd26529/birth5610260 requests com.apple.diagnosticd at authenticated
libxpc entry0x3862 after the selected builder call site. Its saved continuation
0x23488 is independently validated. Type7, handle0, lookup-handle0 and flags0
precede routine804. At the authenticated lower mach_msg call0x242a6 it sends172
bytes and receives108 bytes in the same message buffer on the same thread.
Transport EAX0 is distinct from bootstrap/API EAX3 and final endpoint EAX3.
Reply-out remains null; port and optional Boolean outputs are invalid for this
status and are not interpreted. Entry name plus NUL matches request offset100;
this is raw byte equality, with XPC encoding decoding still unsupported.

The observer records68 events/70 mapped validations, error null and natural
return to its saved caller before bounded detach. No inferior calls or guessed
dictionary layout are used. The authenticated trace caller's static literal
agrees with the executed name; symbols alone did not establish it. Builder
callee entry, enclosing causality, installation demand, receiver namespace,
translation/byref/port-transfer/delivery joins remain open. Whole-controller
observation stays false; the pending-stack engine remains at24 frames.

Two launcher attempts use frozen source generations:126 checks then127 checks,
all zero failures/errors/skips. Attempt1 has no authenticated lsd attachment and
is explicitly stopped after discovering the new flag was not forwarded; the
corrected route uses the existing forwarded database-bootstrap gate. Synthetic
fixtures cover wrong-thread exclusion, separate pointers/status, null/unmapped/
truncated reply, four-site bounds, SIGRTMIN+1, int3 redelivery and real SIGSEGV.
Preparation fixture failures and the unused source-copy refusal are retained.
Both controllers are stopped with authenticated SIGTERM after their recorded
observations; this is not natural daemon exit. Startup300/manager900/outer1800
bounds, owned prefixes, overlay and provider snapshots are unchanged.

Both automatic restorations pass; final independent verification passes accepted
supervisor26854/server26863, ten providers/687 assets, accounts/inventory/input,
Mach/quiet census and retained bridge3620498/birth3907814. Preserve two independent
verification refusals for missing copied input receipts, then corrected pass.
Three managed removal errors persist; observer cleanup errors are empty. Every
launch retains passing host/OwnedTree floor receipts. Inherited full discovery
remains red1684/44/16; no broad rerun, ledger/gate/GUI clear, staging or commit.

Evidence: `.cache/evidence/display-pending-lookup-name-wire-20261029-r16/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Saved post-error caller and outer return, 2026-10-29

Original lsd24908/birth5348252 naturally returns from false_query with nonnull raw
value/errno0, executes its saved immediate caller0xcaf62, then returns the same
caller value131305855535424 to dynamically authenticated0x1706ed. The outer return
is in the newly saved stack; no prior pointer is reused. Sync returns Boolean0,
then context/bootstrap and the selected database-builder call site are observed. The earlier directory
error does not establish installation activation causality. No installation endpoint
hook executes. Pre-cleanup SIGINT captures a pending main-thread XPC lookup stack
beneath logging, NSBundle and NSError localization before controller SIGTERM.
Actual endpoint name/request/reply and enclosing builder return remain unmeasured;
24 raw frames stop inside Foundation. Symbolized returns do not prove service demand.

Final frozen125/125 qualification and twelve joins pass; lsd records62 events and
64 mapped validations with error null and bounded detach. Retain the preparation-only
missing receipt-directory refusal and the first live observer's refused undeclared
libdispatch target; the corrected final hook follows the saved outer continuation.
Three launcher attempts/two original-parent captures stay within existing time/site
bounds and preserve the r14 controller, receiver hooks, policy, prefixes and snapshots.
Both automatic restorations and final independent accepted25277/server25286 checks
pass ten providers/687 assets and the bridge. Three managed removal errors persist;
both observer cleanup error lists are empty. Full discovery remains inherited
red1684/44/16; no broad rerun, staging, commit, provider repair or metric/gate change.

Evidence: `.cache/evidence/display-post-error-installation-caller-20261029-r15/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Genuine demand released after fresh installation ownership, 2026-10-29

Original launchd_sim22978/birth4984833 completes import/error0; its genuine host
registration-time sample authenticates the admitted job/service owner and populated
domain bucket. All14 scoped checks pass. Existing original-api-client runs without
requiring installd birth first; original spawn0/child62 and helper exit1 are separate.
Original lsd23084/birth5020878 reaches an earlier var/db/lsd directory failure:
adapter/public gateway raw-45, lower enumeration-1/errno45, Cocoa256 and null result.
Its later pending caller remains unjoined. No installation receive/resolved lookup,
message delivery, activation attempt, authenticated installd birth/check-in or natural
exit is observed. Historical lookup error3 and partial caller/namespace limits remain.

Two qualified captures pass125 checks each; the first's shortened90s follow-up is a
retained limitation, corrected by restoring original startup follow-up for the second.
The second closes by explicit authenticated controller SIGTERM after the measured
upstream dependency; job removal/bucket0 follow controller cleanup. Final observer
error is null, ownership ECHILD true and14 joins/11 mapped validations pass. Independent
accepted supervisor23397/server23406 restoration passes ten providers/687 assets and
retained bridge after correcting a missing link in the first verification directory.
Three managed cleanup errors persist; observer cleanup is empty. Staged127 and frozen
r13/123 remain distinct from r14/125; full discovery remains red1684/44/16. Completed
classifier recurrence does not establish causal exclusion or green baseline. No broad
discovery rerun, shared docs/metrics changes, staging, commit, policy or Apple edits.

Evidence: `.cache/evidence/display-installation-demand-activation-20261029-r14/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Completed installation import and cleanup table removal, 2026-10-29

Original launchd_sim21676/birth4819189 returns job140455111093760 and error0
from the outer import after attachment0. Service133778347416320's owner points
to that job; its populated table belongs to import domain133778206920704.
Root differs and current is0; no namespace label or r11 pointer continuity follows.
Genuine host registration passes. No selected spawn attempt or authenticated
original installd birth is observed during90 seconds; actual activation trigger,
check-in and first dependency remain unmeasured. The LS lookup stays withheld.
During explicit controller cleanup, original service removal returns and the
formerly populated bucket is0. Sixteen scoped joins pass; this is completed
import and cleanup unlink, not original daemon startup or natural shutdown.

Final frozen123 and focused11 pass. Two original-parent captures are retained;
the earlier capture's misnamed removal probe was an Objective-C release wrapper,
corrected before the final capture. Preparation interruptions and fixture-directory
failures remain separate. Normal staged125, predecessor frozen121 and red full
1684/44failures/16skips remain distinct; the read-only classifier is pending and
no broad discovery reruns. Automatic and independent accepted restoration pass
21868/server21877 with ten providers/687 assets and retained bridge; three managed
cleanup errors remain and observer cleanup is empty. Exact seven-path scope,
unchanged snapshots/prefixes and original job policy are preserved. No staging,
commit, metric/gate clear or GUI claim.

Evidence: `.cache/evidence/display-installation-import-activation-20261029-r13/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Installation job constructor and service-table insertion, 2026-10-29

Original launchd_sim20291/birth4521076 parses the authored installation job's
com.apple.mobile.installd label. The original constructor returns nonnull
140493329586688 with error-out0. The same thread20318/birth4525459 then inserts
service140493328531936 into domain136390687943168's bucket at136390687943896;
the bucket contains that service pointer. Root136390704660992 is distinct and
current is0 at all three samples. These are new task-local lifetimes, not r11
pointer continuations or user/system namespace labels. Eleven checks and three
mapped instruction validations pass. Completed job import, relation to the
lookup namespace, original installd birth/check-in/removal remain unmeasured.
The controller withholds both host registration and the LS request after its
constructor-return observation; that ordering limits this run and must be
addressed before claiming an original activation dependency. No lookup retry,
error3 decoding, provider repair, metric or acceptance change follows.

Original plist6374160c and executable44d3f25b verify before reversible generated
adapter staging. Original launch events, services, accounts and transaction
settings are preserved; only authored path/environment adaptation is added.
Baseline receipts preserve actual configuration bytes and stale manifest hash
declarations separately. Two preparation-only controller failures (Python import
path, then Docker environment option placement) precede one original-parent run.
Frozen qualifications120/120/121 remain separate from predecessor117 and
coordinator staged121; focused14/13/8 passes and earlier fixture failures remain.
The final capture returns no observer error; the scoped controller exception
records the deliberately withheld request. Shared-checkout full discovery reports1684 tests/44 failures/16 skips; none of
its named failures are in the allowed modules. The final frozen121-check
qualification covers the final source independently. Automatic and independent
restoration pass accepted20460/server20469 and the retained bridge. Results
are recorded in the [report](../.cache/evidence/display-installation-lifecycle-20261029-r12/report.md).
No staging, commit, shared-doc changes or delegation. Unchanged candidate and
accepted snapshots and existing prefixes are reused.

Evidence: `.cache/evidence/display-installation-lifecycle-20261029-r12/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Installation namespace receiver and empty service bucket, 2026-10-29

Original launchd_sim18305/birth4271670 consumes the selected installation request
from original lsd18435/birth4311412. Process births, original image hashes, mapped
instructions and Linux namespaces authenticate each lifetime independently of
protocol integers. The complete176-byte receiver request matches104 serialized
body bytes sampled by the client. Its original namespace resolver succeeds with
handle1000 and domain140587021945344, also the current namespace. The original
com.apple.mobile.installd lookup uses that domain, lookup-handle0/flags0, finds
bucket4 empty with redirect0, and returns record0/status3. The reply builder
sets error3 on reply138088392182688; demux and send return0. The matching client
pipe returns0 and extracts internal error3 before outer3/port0, the same
Foundation4099 constructor/completion chain and incomplete-seeding worker return.

The [report](../.cache/evidence/display-installation-namespace-20261029-r11/report.md)
retains15 receiver events,125 client events,148 instruction validations and27 joins.
One original attempt follows an interrupted qualification; all fixture and freeze
preparation failures are retained. Frozen qualification passes117 checks; normal
predecessor staged118 and both r10 preparations114 remain separate. The authored
API helper exits1 after successful spawn; its child later reaches main and the
original registration call. Broader observation_qualified remains false. Three
managed-removal errors, candidate cleanup_deadline_missed:true despite eventual
ECHILD, and128MiB backend truncation remain limits. Automatic and independent
restoration pass accepted supervisor18860/server18869, ten providers/687 assets,
Mach/input and retained bridge3620498/birth3907814/socket/inhibitor. No continuity
with the lost r9 bridge is claimed. Client wire remains partial; no kernel
port-object transfer join, numeric decoding of3, exact3-to4099 translation or
initial stack-byref forwarding is claimed. No mapdb/FULLPATH, metric or GUI clear.

## Installation bootstrap pipe and internal reply error, 2026-10-29

Original lsd17363/birth4096252 executes the com.apple.mobile.installd request
with type2/handle1000/lookup-handle0/flags0. The bootstrap pipe returns0 with
a nonnull internal reply; the original error getter returns3 and libxpc
releases that same reply. Outer lookup returns3/port0. The same-request chain
reaches the Foundation4099 constructor/completion and incomplete seeding.
The [report](../.cache/evidence/display-installation-pipe-result-20261029-r10/report.md)
and [read-only review](../.cache/evidence/display-installation-pipe-result-20261029-r10/coordinator-review.json)
retain125 events,132 validations and24 joins.

Both114-check preparations remain separate from coordinator staged tests.
The server namespace/error producer, exact3-to4099 translation and initial
byref forwarding remain unmeasured; wire buffers are sampled partially.
All preparation, attachment and cleanup failures remain retained, including
the candidate cleanup deadline and broader observation_qualified:false.
Automatic and corrected independent restoration authenticate accepted
supervisor17765/server17774, ten providers/687 assets and retained bridge
3620498/birth3907814/socket/inhibitor; older bridge2975466 remains a lost lifetime.
No mapdb/FULLPATH, metric or GUI acceptance clear follows.

## Installation error constructor and failed endpoint lookup, 2026-10-29

The third original attempt authenticates lsd15895/birth3846648 and records111
original events through the worker return. Foundation's original
initWithDomain:code:userInfo: receives NSCocoaErrorDomain and code4099. Its
returned error140516942465536 is the error delivered at InstalledContentLibrary
+0x3d172 and consumed by CoreServices completion, error store, rebuild result,
enumeration false and setSeedingComplete:NO. The constructor and callback share
the original asynchronous Foundation/libxpc call chain. Twenty-five join checks
pass. Reference-count bytes change; authenticated code/domain fields persist.
The executed callback/store cell is joined, without claiming the uncaptured
forwarding operation from the initial stack byref cell.

The actual Foundation connection creates libxpc connection130997679059168 for
com.apple.mobile.installd, flags0. That same connection executes endpoint lookup
with type2, handle1000, lookup-handle0 and flags0. Original bootstrap routine804
returns raw3, its caller's reply-out remains nil, and the lookup returns3 with
port0. This does not distinguish a pipe transport failure from an error field in
an internal reply that libxpc releases. No Mach/POSIX meaning is assigned to3;
no Linux/audit peer identity or mapdb Cocoa4097 causal join is claimed. Built-in
scan and save-context initialization both return true with nil error. The prior
FULLPATH/Cocoa256/POSIX45 scope remains separate.

The final594-file frozen source passes114 pre-attach checks;17 affected tests
pass, including ordinary signal, trap, fault, worker and exact expressions.
All three original attempts and preparation failures are retained. The first
two originals did authenticate lsd14229 and14941 passively, but their instruction
observer configuration depended on a host-only Foundation mount. That flaw,
confirmed by container-side reproduction, prevents claims about their target
calls. The final observer pins the measured original Foundation hash and verifies
live mappings. An interrupted preparation and a later qualification refusal
launched no original. No full discovery, private-index hook, staging or commit.

The final controller has failure null, broader observation_qualified false,
empty observer cleanup errors and candidate ECHILD. The three existing managed
removal errors remain separate. Automatic final verification fails when retained
bridge2975466 is found gone. Its cause is unmeasured. Replacement bridge3620498/
birth3907814 uses the existing frozen executable. After an accepted-only restart,
it connects and holds the real inhibitor. Independent final verification passes
supervisor16405/birth3919531, server16414/birth3919545, ten providers,687 assets,
Mach/input, quiet census and live bridge. Backend retention remains128MiB.
Protected-owner receipts show HID auxiliary's init unchanged, native's init
changed and native auxiliary exited during the round; no mutating operation was
issued to any protected owner. Unchanged202ba975 candidate and425701eb accepted
compositions and existing prefixes were reused; no new provider build or repair.
No shared gate, metric or GUI claim. Saved provider stops and the GLM restriction
through2026-11-02T10:00Z remain in force. Commit pending coordinator.

Evidence: `.cache/evidence/display-installation-error-backend-20261029-r9/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Container registration error and incomplete seed, 2026-10-29

Two qualified original runs isolate the failed container scan after successful
built-in content scan and system save. In the final run, original lsd12924/
birth3323819 requests com.apple.mobile.installd with options0 on worker13118/
birth3375650. The installation connection and proxy are nonnull and their
identities match the actual lower registration request. The asynchronous error
handler runs on thread13130/birth3375942. Its exact error pointer and bytes flow
through the original completion, zero-store, noteRebuildError: and final result.
The same scan cell changes01 to00; enumeration returns0, the original worker
consumes0, calls setSeedingComplete:NO and returns. Seventeen join checks pass.
Foundation's error constructor and lower connection failure remain unmeasured.
No peer audit identity or provider repair is assigned. Mapdb Cocoa4097 text
pids122/125 remain separate from these authenticated Linux identities.

Eight predecessor hashes,593 files and qualification inputs verify. Both new
frozen originals pass111 pre-attach checks;14 affected tests pass with ordinary
signal, trap, fault and separate worker. Both original observers finish without
error. All preparations/refusals are retained, including two synthetic pointer
fixture failures and a missing receipt-directory refusal. No full discovery or
repeated private-index hook. Controllers finish with failure null and broader
observation_qualified false. Five staging reversals and observer cleanup pass;
three existing managed-service removal errors remain recorded separately.

Automatic and independent accepted restoration pass supervisor13338/birth3385666,
server13346/birth3385677, ten providers,687 assets, owner/Mach/input/bridge and
quiet checks. Bridge2975466 remains live. Unchanged202ba975/display-l10-prefix;
no provider repair, new prefix, shared gate or metric edit. Packed-layout30ae81a
remains uninstalled. Changes are unstaged; commit pending coordinator.
Saved provider stops and GLM small-task-only through2026-11-02T10:00Z hold.
Evidence: `.cache/evidence/display-bundle-enumeration-producer-20261029-r8/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Asynchronous seeding worker and completion, 2026-10-29

Original lsd11015/birth3055168 dispatches seeding with output01, then the
copied block executes on worker11194/birth3097628 with identical invoke,
builder and flags9. Original bundle enumeration returns Boolean0; its original
worker consumes that result and calls setSeedingComplete:NO through syncWrite.
The callback has nil error, the context matches synchronous bootstrap, and the
worker reaches group leave and returns to its original caller. Seeding is
incomplete despite the worker finishing. The earlier01 write is preparation.
The lower operation inside enumeration that causes false remains unmeasured.

Original registration again returns Boolean0 with Cocoa4097 and an INVALID
proxy. Its pid124 error text is not joined to Linux lsd identity or attributed
to this enumeration. Full operation and consumer identities, live original
instruction bytes and causal assertions are retained. No GUI claim.

Frozen593-file source passes111 pre-attach checks;14 affected checks pass,
including a separate worker thread, ordinary signal, trap and fault. The
predecessor's final source2, qualification inputs, allowed hashes and115-check
coordinator staged result verify. Only original2 launches originals; preparation
refusals are retained. No full discovery or repeated hook run.
Controller failure is null, observation_qualified false, observer cleanup errors
empty, and five staging reversals pass. Backend128MiB cap stays unchanged.
Automatic and independent restoration pass supervisor11396/birth3103661,
server11404/birth3103673, ten providers,687 assets, owner/Mach/input/bridge
and quiet census checks. Bridge2975466 remains live. No provider repair,
shared gate or metric edit; packed-layout30ae81a remains uninstalled.

Evidence: `.cache/evidence/display-async-seeding-mapdb-20261029-r7/report.md`.
Changes unstaged; commit pending coordinator. Saved provider stops and GLM
small-task-only through2026-11-02T10:00Z remain in force.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## False defaults branch and synchronous database bootstrap, 2026-10-29

Original lsd9996/birth2882368 executes userContainerURL after the measured
isLightweightSystemServer AL0. The defaults receiver is unchanged. Its lower
container query returns a nonnull container and the original path getter returns
the InternalDaemon path. The resulting URL is precisely the object consumed by
original objc_release. The same database execution context flows through setup,
lookup and beginServerDBBootstrap:. The actual lower selector creates the thread
context; the actual callback initializes its builder and calls
createAndSeedLocalDatabase:. That call returns with its output byte changed from
00 to01; callback and synchronous bootstrap both return. Raw RAX is not a status.
Async seeding completion is not measured. Full authenticated calls, returns,
identities, original bytes and lower request/response joins are retained.

The original Preferences client's registerApplication: now logs Boolean0 after
Cocoa4097 database-mapping retries. Its later nonnull application proxy describes
itself as INVALID. The earlier helper exit1 is separate from these API results.
No successful registration or GUI is claimed. Installed getattrlist rejection
and prior shared-memory consumption evidence remain preserved.

Frozen593-file source2 passes111 pre-attach checks;14 affected and115 normal
staged checks pass. The fixture preserves ordinary signal, trap and final fault.
Preparations and refusals are retained; only original2 launches originals.
Controller cleanup ends with failure null, broader observation_qualified false,
five staging reversals, no observer cleanup errors and candidate ECHILD. The
128MiB backend cap is unchanged. Automatic and independent accepted restoration
pass supervisor10391/birth2941476, server10399/birth2941494, ten providers,687
assets and owner/Mach/input/bridge/quiet checks. Bridge2975466 stays live.
No provider repair, shared gate, metric or acceptance change. No full discovery.

Evidence: `.cache/evidence/display-false-branch-database-20261029-r6/report.md`.
Changes unstaged; commit pending coordinator. Saved provider stops and GLM
small-task-only through2026-11-02T10:00Z remain in force.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original defaults branch after the system container URL, 2026-10-29

Original lsd9065/birth2732154 repeats the installed packed-attribute rejection
and Cocoa256 directory failure. Its systemContainerURL return at+0x1706ab is
exactly the object passed to original objc_release at+0x1706b6. No textual getter
executes in this measured continuation, so the URL remains undecoded. The next
actual selector at CoreServices+0x1706ce is isLightweightSystemServer on the
same defaults receiver. It returns AL0 at+0x1706d4 with errno0 before and after.
Full RAX is not an object return. The later false branch and database bootstrap
remain unmeasured. Original Preferences registration logs entry only; helper
exit1 is not API status. This complete next operation ends the narrow round.

Frozen593-file source2 passes111 selected checks before attach;14 affected
checks pass. The synthetic fixture preserves ordinary signal, trap and fault.
Only original2 launches originals. Preparation refusals and the stopped first
qualification are retained. An initial recheck reused predecessor output and
refreshed routine authentication records before refusing an existing Mach output;
published predecessor evidence and independent restoration remain preserved.
Authenticated controller cleanup finishes with failure null, five staging
reversals and candidate ECHILD. Automatic and independent restoration pass
supervisor9360/birth2762673, server9368/birth2762684, ten providers,687 assets
and owner/Mach/input/bridge/quiet checks. Bridge2975466 remains live. Backend
capture retains its128MiB bound. No provider repair, shared gate or metric edit.
Commit6370606 remains preserved. No full discovery or GUI acceptance claim.

Evidence: `.cache/evidence/display-database-bootstrap-20261029-r5/report.md`.
Changes unstaged; commit pending coordinator. Saved provider stops and GLM
small-task-only through2026-11-02T10:00Z remain in force.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Executed getattrlist backend and next original request, 2026-10-29

One qualified original run on unchanged202ba975/display-l10-prefix joins
lsd8088/birth2568751's exact directory path,24-byte attributes, capacity1084
and options41 to the installed adapter. Original isJazz0 skips the filter's
fork-mask rewrite. The tailcall preserves the arguments, reaches public
getattrlist, then xsim_sys_getattrlist and xsim_sys_getattrlistat with dirfd
minus2. The actual attribute read copies24 identical bytes. The FULLPATH route
rejects options0x29 against its supported mask0x25 because of bit0x8,
FSOPT_PACK_INVAL_ATTRS. Adapter and raw public return are minus45 with TSD
errno still2; the original caller receives minus one with errno45 from the
same slot. All1084 output bytes remain unchanged. The private legacy route
does not execute. Frozen installed mapped bytes, rather than current main or
a candidate provider, authenticate each selected site. No backend repair.

The original error producer again creates Cocoa-domain code256 for the same
URL/POSIX45 failure, and the exact error reaches nil directory contents and
the post-log site. After the nonnull autoreleasePoolPush result, the next
actual request is systemContainerURL at CoreServices+0x1706a5; it returns
nonnull at+0x1706ab. The object's contents and later database bootstrap remain
unmeasured. The original client log records registration API entry but no
return; its helper exit1 predates lsd's capture and is not a registration result.
Commit6370606 and all earlier error/restoration evidence remain preserved.

The frozen591-file generation passes109 selected checks before attach.
The new primary-route fixture preserves ordinary signal, breakpoint trap and
final fault. Prelaunch refusals and an incomplete export are retained; only
original3 launches originals. No full discovery. Authenticated controller
SIGTERM ends the narrow capture through existing cleanup, with failure null,
observation_qualified false, five staging reversals and candidate ECHILD.
The128MiB backend bound is unchanged. Automatic and independent restoration
pass accepted supervisor8381/birth2598272, server8389/birth2598286, ten providers,
687 assets and owner/Mach/input/bridge/quiet-census checks. Bridge2975466 remains
live with its inhibitor. No shared gate, metric or acceptance change.

Evidence: `.cache/evidence/display-getattrlist-backend-20261029-r4/report.md`.
Commit pending coordinator. Saved provider stops and GLM small-task-only
through2026-11-02T10:00Z remain in force.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Directory URL and original error producer, 2026-10-29

One qualified original run on unchanged202ba975/display-l10-prefix measures
lsd7141/birth2402895's actual directory failure. Original URL conversion succeeds
and yields the staged device data's var/db/lsd path. The same path reaches
_filtered_getattrlist with options41, capacity1084 and the retained24-byte
attrlist; its actual return is minus one with TSD errno45. The standard error
producer receives that same URL and the named POSIX-domain constant/code45,
then creates Cocoa-domain code256. The resulting object is exactly the error
returned with nil directory contents. Original CFError domain/code getters
independently confirm the same object's domain and256. No private object layout
or logging return register supplies these values. The wrapper's backend reason
remains unmeasured; no provider repair occurred.

That same error reaches LSServerMain+0x1701bf. After directory-object releases,
original objc_autoreleasePoolPush at+0x17068e returns a nonnull token at+0x170693.
This is the next measured operation; registration is still unmeasured. All
selected joins share the sampled main-thread birth. Commit6370606's existing
shared-memory consumption result is preserved.

All107 selected checks pass on the frozen589-file generation before attach.
Two refused/stopped preparations never launch an original and remain recorded.
The new synthetic fixture executes every added expression and transition while
preserving the ordinary signal, breakpoint trap and final fault. No broad suite.
Authenticated controller SIGTERM triggers existing cleanup, with failure null,
observation_qualified false, five reversed staging transactions and candidate
ECHILD. Backend capture retains its128MiB bound. Both automatic and independent
accepted restoration pass supervisor7433/birth2429798, server7441/birth2429808,
ten providers,687 assets and owner/Mach/input/bridge/quiet-census checks.
Fresh bridge2975466 remains live with its inhibitor. Earlier bridge-loss and
restoration failures remain history. No shared gate, metric or acceptance change.

Evidence: `.cache/evidence/display-directory-error-producer-20261029-r3/report.md`.
Commit pending coordinator.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## CoreServices logging return and directory failure, 2026-10-29

Two original runs preserve commit6370606's shared-memory consumption result.
The qualified128-frame walk finds CoreServices at frame37. Original lsd5300/
birth2152565 executes +0x1cb05d in LSServerMain.cold.3 after
__os_log_error_impl. Actual RAX0xe0a306393565d33e is captured; the API returns
void, so this is not a status code. The format reports a directory-contents error.

The second run, lsd6211/birth2261796, captures the actual selector
contentsOfDirectoryAtURL:includingPropertiesForKeys:options:error: at+0x170143,
its nil return and error137321822316128 at+0x170149, then the preferences
lookup inside error formatting, generation10, the logging return and the actual
return into LSServerMain+0x1701bf. That site's contents slot stays nil and its
error slot names exactly the same object. All selected stops have the same
sampled main-thread birth. URL/error object heads are retained; their private
layout, URL text and NSError code/domain are not guessed. The next registration
request remains unmeasured. This directory failure supersedes the32-frame observer
limit without claiming successful preferences application or GUI acceptance.

Both frozen587-file generations pass105 selected checks before attach. Affected
29 checks pass; rejected preparations never attach. Both controllers finish with
failure null, observation_qualified false, bounded backend capture and reversed
staging. Historical bridge39733 disappears for an unmeasured reason; the frozen
bridge is relaunched as display owner2975466, and the accepted server is restarted
to connect it. Intermediate failed restoration checks and corrected frozen import
are retained. Final independent restoration passes supervisor6505/birth2292142,
server6513/birth2292152, ten providers,687 assets, Mach/input/bridge and quiet
census; bridge2975466 remains live with its inhibitor. No provider,
shared gate or metric edit. Commit pending coordinator.

Evidence: `.cache/evidence/display-preferences-core-services-20261029-r2/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Preferences reply consumption through shared memory, 2026-10-29

One original run on unchanged202ba975/display-l10-prefix; lsd3324/birth988297
receives a reply body byte-identical to the previous round's (1404 bytes, 13
entries, 9 shared-memory references, 4 null, no property list). The returned
dictionary is the argument CoreFoundation's search-list reply handler receives
(0x163f89), on the same main thread (birth sampled). Nine plist-source handlers
(0x1b3352) match the nine non-null entries. Original shm_open of
apple.sim.cfprefs.user.daemonv as the user agent role returns fd14 (0x1ca32a).
The read-only16KiB shared mapping is backed by /dev/shm/apple.sim.cfprefs.user.daemonv
(0x1b3534). Each source's shmemEntry equals base+4*its CFPreferencesShmemIndex
inside that mapping (0x1b355e). The volatile-failure branch never runs.
The original generation code loads 0 from nine entries, equal to the reply's
state 0, so they are not stale, and loads the sentinel from two others. It returns generation10
(0x1c5289). The first CoreServices return in the 32-frame chain was not found:
CoreFoundation, Foundation, CoreFoundation, Foundation, then libsystem_trace at
frame32. This exchange runs while lsd formats an os_log message. That bounded
observer error ends the lsd capture; partial evidence is kept. No property-list
content was returned, so this is not proof that preferences were applied.

Frozen587-file generation (HEAD blobs plus the four owned files) passes104
selected checks before attach. GDB17.2 fixture finding: after a stop deletes
its own hardware site, later trap/fault stops are lost until a kept site stops.
The terminal stage therefore stays armed. Scoped controller SIGTERM triggers the
existing cleanup. All five transactions reverse, the candidate stops, backend
capture stays at its128MiB cap, and observation_qualified stays false. The
daemon-side mapping was not joined: both processes had exited in cleanup.
Independent accepted425701eb restoration passes on supervisor3685/birth1018965
and server3693/birth1018976, with ten providers, 687 assets, Mach/input/bridge
checks and a quiet census. Bridge39733 stays live. Provider stops and the Codex
capacity record are preserved. No GUI, metric or gate change. Commit pending
coordinator.

Evidence: `.cache/evidence/display-preferences-consumer-20261029-r1/report.md`.
Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>

## Actual listener and complete preferences reply, 2026-10-29

One original run on unchanged202ba975/display-l10-prefix captures cfprefsd2340/
birth704057 activating com.apple.cfprefsd.daemon through libxpc's actual
_xpc_activate_endpoint operation6, result0/port10243. The matching peer's
parent pointer names that listener. Original lsd2253/birth688800's complete
3404-byte request body and1404-byte reply body each match exactly once, with
zero OOL descriptors. The returned object has authenticated OS_xpc_dictionary
ISA. Shared-memory references are serialized, but referenced contents and later
consumption remain unmeasured. Thread IDs are scoped to authenticated inferior
lifetimes; per-thread birth ticks were not sampled. Transport headers remain
literal; the client send snapshot precedes dispatch's final port installation.

All101 frozen selected checks pass before attachment; the initial six-test
cache-symlink setup failure is retained and attaches to no original. Four-site
and ordinary signal/trap/fault qualification pass. Complete scope triggers an
authenticated controller SIGTERM and existing cleanup, not a legacy whole-run
flag override. Cfprefsd receives cleanup SIGTERM then exits0; lsd terminates
with cleanup SIGKILL. Neither is called a natural exit. All staging reverses,
candidate ECHILD passes, backend capture stays capped at128MiB. Independent
accepted425701eb restoration passes on supervisor2577/birth719901 and
server2585/birth719913 with ten providers,687assets, Mach/input/bridge checks
and quiet terminal census. Bridge39733 stays live. Prior provider stops remain
preserved. No GUI, metric or acceptance change. Commit pending coordinator.

Evidence: `.cache/evidence/display-listener-reply-20261029-r1/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Coordinator integration limits, 2026-10-29

Commit2c7bb71 passes103 selected staged checks. Root verifies17 execution/test
hashes,575 listed frozen inputs and99 pre-capture checks. The request match is
unique across66 receives, but covers1010 bytes of a3428-byte message; the
receiver read stops at1024 bytes. The reply send and client return are separated
by6.597ms; complete reply bytes and the returned object's type/error remain
unproved. An unexecuted watched check-in site does not exclude another actual
listener-registration path, and observer outcome exited alone gives no exit cause.

The final documentation hash predates the note's edit; the actual committed
Git blob is pinned by coordinator verification. The17 tools/tests match frozen
execution. Raw receipts put controller completion at05:51:01UTC and quiet host
census at05:59:40UTC. The handoff's handwritten06:20 cleanup estimate is not
supported. All original receipts and the controller's false whole-run witness
flag stay intact. The GLM continuation is closed during the user's peak window;
the distinct next listener/reply question uses Codex.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: OpenCode zai-coding-plan/glm-5.3 <noreply@opencode.ai>

## Initializer continuation and matching preferences reply measured (2026-10-29)

One original round on frozen202ba975/display-l10-prefix, after the host power-off,
restores everything fresh: runtime DMG remounted read-only (hash equals the pinned
original), entry census quiet, a new authored IOKit power bridge
(pid39733/--owner display/inhibitor) and accepted425701eb owner via the authored
serve path, with audit(10 providers), input-auth(14 hashes) and bridge-auth
passing. Historical supervisor1675/server1683 stay expired, not authority.

suite-v1 qualification ran first: 99 tests, 0 failures, 72.6s, qualifying the
e58c22e continuation expressions' stage transitions, four-site bound, synthetic
signal/trap/fault lifecycle and 6144 caps before attachment; the boundary note's
40-test run stays separate. All three managed services ready with fresh receiver
auth, acquisition exit0, and original register-parent701 measured again:
getuid1000, operation4/flags0/handle1000, policy0, insertion and register_result0.

Original cfprefsd1100/birth296997 continues past its successful parent lookup:
routine207/220-byte send/receive/namespace_return/parent_return all result0, then
the initializer's SFB legacy host lookup of com.apple.CoreSimulator.SimFramebufferServer
(parent2563) returns result0/server2819, the configured-authorities record counts
references1->3, and the initializer completes with phase child_namespace_unchanged,
result0, ready_mask7. The daemon then runs its post-initializer libxpc wire: 66
message receives and 4 reply sends before its natural exit. The armed
bootstrap_check_in site never executes — check-in remains unproved and is now
isolated from the initializer itself.

Original lsd969/birth265629's serialized preferences request is byte-identical to
one of cfprefsd's received messages over the entire comparable extent
(request[102..] == wire[14..], 1010 of 1010 observable bytes), and cfprefsd's
first reply send precedes lsd's prefs_return completion by 6.5ms with a nonnull
reply object. Reply payload byte identity is not claimed: each side's captured
struct head is per-side. Both the domain and backend registration observers stay
attached through their 6144-event caps with no observer error.

The backend-log capture is now bounded (134217728 bytes retained, truncation
recorded in backend-index.json), replacing the unbounded whole-log copy that
blocked the prior round. The controller ends at its own finite deadline with
failure null and ECHILD; observation_qualified stays false as the known witness
limitation. All five staging transactions reverse; the accepted owner is
independently restored (supervisor1445/server1453/birth366967, 687 assets) and the
terminal census is quiet on both sides, with the accepted bridge left live. The
first wrapper launch without PYTHONPATH is preserved as a failed attempt. No
Simulator boot, SpringBoard frame, rendered app or input acceptance is claimed.

Evidence: `.cache/evidence/display-initializer-continuation-20261029-r1/report.md`.
Co-Authored-By: OpenCode zai-coding-plan/glm-5.3 <noreply@opencode.ai>

## Continuation observers prepared at the user cutoff, 2026-10-29

The continuation brief began after the preserved registration result. A
measured entry audit reauthenticates the accepted restoration live on
server1683/birth6032716 under preserved supervisor1675/birth6032705 with zero
originals, zombies or tracers and no container mutation. The cfprefsd
observer now arms the real initializer continuation after a successful parent
lookup: the SFB legacy host lookup (0xac9/0xace), the configured-authorities
record (0xbdb) and the completion phase/result/ready_mask (0x81b), then the
daemon's post-initializer libxpc receive wire (0x14f7) and reply send
(0xdab5), keeping check-in0x16187 armed and never exceeding four hardware
sites. Registration-round domain and backend observer bounds rise
2048->6144 so staged observation continues past the consuming lookup.
Offsets come from read-only disassembly of the frozen initializer dylib and
original libxpc; source hashes and receipts are in the boundary note. Forty
focused offline tests pass and no full discovery runs.

The binding 02:00 Asia/Beirut user stop arrived before any new capture could
start and finish, so no original image, service or controller ran in this
dispatch; the measured results, Status blocker and the unchanged brief stay
with the coordinator.

Evidence: `.cache/evidence/display-managed-host-registration-20261029-r1/boundary-20261029/boundary.md`.
Co-Authored-By: Z.ai GLM-5.3 <noreply@z.ai>

## Preserved managed registration and consuming lookup, 2026-10-29

The stopped child's existing original1 capture is closed without replay. Actual
UID0 managed-service authority passes for IOSurface.Remote, SimFramebufferServer
and IndigoHIDRegistrationPort. Original endpoint registration passes operation4
policy0 with registrar audit euid1000/ruid0 and actual getuid1000. The genuine
host-context right enters the original user-domain endpoint table. Cfprefsd's
later routine207 finds the inserted record and returns0/output2819. All196
request body bytes and76reply body bytes match the server capture; its reply
transfers the same registered host-context object. The partial join remains
unchanged; registration-join.final-preservation.json records the later proof.

Both server observers reach their2048-event caps. Cfprefsd's initializer
continuation and service check-in remain unobserved. Lsd records a nonnull
prefs_return object; matching server consumption and reply content remain
unproved. Original spawn0/child61 is followed by wrapper exit1 without a
captured wait result. No Simulator boot, GUI, app frame or input acceptance.

Validated SIGTERM requests the original controller's existing cleanup. It
finishes with ECHILD and incomplete witnesses after753.907324seconds of
observation. Validated outer SIGINT exits a slow backend-log copy through its
existing finally path. The partial log, exit254, three managed-job removal
failures, all earlier readiness failures and provisional receipts remain.
All five staging changes reverse; candidate shutdown reaches ECHILD.

Accepted425701eb/display-ofd-r7-prefix is restored on supervisor1675/birth6032705
and server1683/birth6032716. Independent source5 provider/input/Mach/bridge
checks pass, with687assets verified by restoration and a quiet terminal census.
Two independent-check setup failures remain separate, including the41-link
socket limit; the final check references the same resolved socket and passes.
All five frozen source manifests, all28inputs per successful qualification,
and qualification log hashes verify. Counts are93/94/95/97 by generation.
All17named tools/tests match both stranded-source and source5; this preservation
changes no source or test. Full discovery, staging and commit remain coordinator
work. No shared gate, metric or acceptance change.

Evidence: `.cache/evidence/coordinator-display-filter-preservation-20261029-r1/integration-report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Host-root acquisition and missing managed services, 2026-10-29

The existing host-context API accepts UID0 and returns a send right. Qualified
backend capture joins its actual MIG518 transferred port object to all three
managed-service requests through right5123. Each returns1102/output0. The same
port object's receive ownership moves from host task1 to the starting UID0
per-user launchd task18, independently joined to Linux4543/birth5811713.
Actual managed authority is absent for IOSurface.Remote, SimFramebufferServer
and IndigoHIDRegistrationPort. No original701 registration, policy, insertion,
consuming207 replay, initializer continuation, check-in or preferences reply is
measured. The prior original cfprefsd blocker remains unchanged.

One acquisition capture follows88 exact qualification checks. Fixture cache-link
errors and the historical backend ready-file failure remain retained. A
trace-free inventory audit mistakenly runs before observer detach and refuses;
finally cleanup detaches and restores accepted bytes. Final controller ordering
and restoration-on-detach-failure are corrected and pass four focused checks,
without another capture. Captured and final source generations stay separate.
Independent supervisor4570/birth5811913 and accepted server4578/birth5811923,
ten providers,687 assets, original/account inputs, host bridge and natural Mach
checks pass. Final census has no originals, tracers or zombies. No shared gate
or metric changes; full discovery and commit remain coordinator work.

Evidence: `.cache/evidence/display-host-root-registration-20261029-r1/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Actual bootstrap domain and endpoint table, 2026-10-29

Original cfprefsd3961/birth5619970 and launchd_sim3771/birth5566076 join
through actual receiving right8451 and matching196-byte request/84-byte reply
bodies. The receiving entry's domain, current global, type7 resolver and actual
table domain all equal0x73d4bf809a00, distinct from root0x73d4c501a600.
The live descriptor is launchd+0x5e8b8, domain handle1000, redirect0.
Bucket14 at0x73d4bf809d28 is0. Actual table and outer helper return record0/
internal3, followed by transport0/dynamic1102/public1102/output0 and natural
cfprefsd exit before check-in. Type7 handle0 is not UID0; dictionary0,
interface2 and derived lookup1 remain distinct flags.

Seven domain events and288 backend events close without observer error.
Original lsd3885/birth5603555's retained object contains the3428-byte serialized
preferences message at offset88; all3404 body bytes at112 match the prior request.
No matching consumption/reply, initializer continuation or service check-in is
proved. Bridge701 selection/policy/insertion and genuine host-root authority
remain unmeasured, so no registration correction runs.

Two original attachment rounds run. First refuses all sites after an address-base
mistake; qualified correction captures the join. Preparation copy/permission
failures, one synthetic ready-file failure, two offline summary offset assertions,
helper exit1 and both deliberate incomplete controller summaries remain retained.
Each used generation passes85 exact checks before attachment; source pins verify.
All five transactions reverse, generated data is retained, and final accepted
supervisor4155/birth5640298/server4163/birth5640310 passes independent owner,
ten-provider/687-asset/input, host-bridge and natural Mach checks. Final census
has no originals, tracers or zombies. No shared gate/index/metric change.
Full discovery and commit remain coordinator work.

Evidence: `.cache/evidence/display-bootstrap-domain-registration-20261028-r1/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Bootstrap receiving task and matching reply, 2026-10-28

Final fresh cfprefsd2797/birth5425647 sends its220-byte routine207 lookup
through actual pipe destination1799. Server copy-in and actual queue-send
retain the same message and matching196-byte body. The destination receive
entry8195 has active port/space, generation3, receive-right type and matching
object/queue. Receiver audit18/generation34 joins independently authenticated
original launchd_sim2627/birth5378001 through the fresh backend log. Matching
reply copy-in/send/body and its audit trailer join back to cfprefsd's actual
receive right4867. Actual transport0, dynamic error1102, public1102/output0
and natural exit78 precede service check-in. Static internal124 is not this run.

This proves the receiving task/right, not the internal manager object or
registration table. Original liblaunch_sim's registration API looks up the
named launchd_sim service then sends bridge-register701 with a real send-right
descriptor. Whether that table supplies type7/handle0 lookup, and the eligible
registrar identity, remain unproved. No registration/staging correction is
justified or applied; required initializer400bbfd7 remains enabled.

Fresh lsd2711/birth5409183 consumes the System URL and serializes preferences;
all3404 body bytes match the prior3428-byte request. No own cfprefsd check-in
or matching preferences consumption/reply occurs. Two original captures run.
The first's512-event server bound misses its target; the narrowed final capture
obtains the join and retains288 events with no observer error. A preceding
Docker-option setup failure has no original attach. All failures are preserved.
Each frozen observer passes70 qualification checks before use. All qualified
source/test hashes reverify; only generated GDB Python bytecaches drift.

Both controllers stop explicitly after measured daemon failure; their incomplete
900-second summaries remain. All observers/controllers reach ECHILD; both sets
of five transactions reverse and generated data is retained. Final supervisor
2982/birth5441416 and accepted server2990/birth5441439 pass ten providers,
687 assets, original/account inputs, host bridge and the natural Mach probe.
Final census has no originals or zombies. Wrong-namespace bridge refusal remains
beside its successful host recheck. Six owned Python files match the final frozen
generation and compile into DATA. No shared source/index, gate or acceptance
change; full-suite integration and commit remain with the coordinator.

Evidence: `.cache/evidence/display-bootstrap-manager-20261028-r1/report.md`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Queued after current work

After the current round, take the next queued question unless a higher-priority
original-process advance remains.

- HID teardown Close: does original backboardd's natural teardown execute the
  diagnosed Close call, or another release path? Capture caller, argument and
  return without injecting the invalid NULL operation.
  [Ledger stale review](metrics/blocker-ledger.md#hid-runloop-wake--notification-port-sigsegv).
- SFB send-dead handlers: does original SFB execute its registration and send-dead
  handlers? Capture the actual consumer's handler entries and results.
  [Ledger stale review](metrics/blocker-ledger.md#send-dead-source-callbacks).

## Static endpoint-table routing guidance (2026-10-28)

Read-only review at
`.cache/evidence/display-bootstrap-routing-static-20261028-r1/report.md`
authenticates the three original images and disassemblies. Both protocols can
reach domain+0x2b8 endpoint buckets, but type7 uses the receiving port's current
domain with root fallback; bridge701/702 selects a user domain using server
real UID, with its own root fallback. Domain+0x3c8 may redirect the table.
The registrar policy distinguishes audit real/effective UID fields.

This supports a conditional shared-table join, not proof that701 repairs207.
The next qualified original capture observes the receiving-port entry/domain,
resolved type7 domain, table redirects and lookup record. A registration trial
then needs the actual selected registration domain, eligible registrar result,
successful insertion and authenticated host-root right. These are static sites
and hypotheses; the receiving-task/right result above remains the live evidence.
No staging change, original replay, Blocker or metric clear follows here.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Actual preferences-daemon bootstrap lookup (2026-10-28)

Two original captures on unchanged frozen202ba975/display-l10-prefix authenticate
cfprefsd577/birth5120245 and1267/birth5217798. Installed initializer400bbfd7
matches its frozen generation/source. Its entry+0x4d0 has caller+0xf1a;
original libxpc+0x161ca receives port1799, the exact name
com.apple.CoreSimulator.host.bootstrap_port and a zero output slot.
Authenticated return at initializer+0x879 records EAX1102/output0.
Both daemons naturally exit78 before service check-in or matching consumption.

The second capture follows actual libxpc routine207/flags2 through its global
bootstrap pipe. The real pipe's send-port field+0x2c is1799 before/after pipe
initialization; actual transport returns0, then public lookup returns1102.
The internal124 conversion is static evidence, not a sampled error register.
The task-local name is joined, but backend receiving ownership and the expected
host endpoint's registration remain unproved. Current parent staging advertises
the device launchd_sim service and runs no canonical host registration. No
selector or namespace repair is assigned; required initialization remains enabled.
Cfprefsd is not proved to own lsd's destination.

Original lsd494 and1180 each record System URL consumption and synchronous
preferences serialization. All3404 bytes after each24-byte Mach header exactly
match the prior3428-byte request. The retained channel is
com.apple.cfprefsd.daemon; operation5/13 entries/no explicit key remain unchanged.
At serialization entry destination/reply are still zero. Prior0x5403/0xa03 names
belong to the prior lifetime. No send, delivery, receive or reply claim follows.
The unrelated diagnosticd lookup stays separate; one fresh receive-buffer read
is zero and is not a request witness.

Each exact frozen observer passes66 qualification checks, including ordinary
signals/trap/fault/detach and the bounded20-second repeated-timeout ECHILD=false
contract. The vanished second preparation wrapper is retained without a receipt
or original attach. Both input sets reverify and three changed Python files
compile into DATA. Both controllers are explicitly stopped after measured daemon
failure, before their900-second boundaries; their incomplete summary remains.
Observers/controllers reach ECHILD. Both sets of five transactions restore with
generated data preserved. First log-copy EOF needs the stopped candidate producer.
Final independent supervisor1424/birth5229735 and server1432/birth5229745,
ten providers,687 assets, original/account inputs, host bridge and natural Mach
probe pass; post-probe census is quiet. Prior snapshot failures, temporary zombies,
deadline miss and wrong-namespace refusal remain failures. No shared gate or
acceptance change. Coordinator integrates and commits.

Evidence: `.cache/evidence/display-cfprefsd-bootstrap-lookup-20261028-r1/report.md`
and `artifacts/attempt2/lookup-summary.json`, `fresh-request-join.json`,
`attempt2/request-join.json`, `final-verification.json`.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Preferences request and daemon initialization boundary (2026-10-28)

One original run, no replay, on frozen202ba975/display-l10-prefix reauthenticates
lsd4029/birth4852820, validator spawn0/child4047/wait4047/status0,
crypto_error0/valid1, two audited IDENTITY0 results, native com.apple.lsd and a
nonnull client. The System caller consumes the same constructed NSURL.
Raw error slots1 remain separate from nonnull results.

Original sync entry captures connection140638216540832 and dictionary140638753409584.
Later observer-owned retained reads join its dispatch channel label to
com.apple.cfprefsd.daemon and preserve a3428-byte serialized request,
destination0x5403/reply0xa03/ID0x40000000. It decodes as operation5 with13
message entries, requesting operation1 for lsd/any-application domains.
No explicit preferences key occurs. The original caller remains
__CFBundleCopyUserLanguages. Retained bytes do not prove send entry or delivery;
the unrelated diagnosticd lookup3 is not the preferences lookup.

Authenticated original cfprefsd4361/birth4917764, argv daemon, naturally exits78
before cleanup. Its syscall trace captures the authored runtime host initializer's
parent endpoint lookup diagnostic child1799/result1102/parent0/ready_mask0.
Read-only source names com.apple.CoreSimulator.host.bootstrap_port; dynamic
lookup arguments/return and the namespace defect remain unmeasured. A matching
preferences consume/reply, own service check-in and ownership of lsd's destination
right are unproved. No provider or staging repair is assigned.

The initial observer refuses an undeclared CoreFoundation return site and detaches.
Qualified same-lifetime raw snapshot2 misses its interrupt deadline; recovery
retains its output and two debugger zombies. Qualified snapshot3 records fallback
signals and reaches ECHILD with its wait owner retained. All failed preparations,
import refusal, prior unwind limits and earlier failed modes remain. Initial62,
snapshot19, receiver8 and final immutable64 affected checks pass; four changed
Python files compile into DATA. Shared read inputs are frozen. No broad mutable
suite, shared gate, metric or GUI acceptance change is claimed.

The controller reaches its unchanged900-second boundary and ECHILD. All five
transactions and generated data restore. Candidate cleanup misses its deadline,
then reaches ECHILD. Accepted bytes restore; the display-only recovery restart
clears the debugger leftovers. Independent supervisor20/birth4990545 and
server28/birth4990554 checks pass with ten providers,687 assets, accounts,
staging metadata, bridge and natural Mach probe; final census is quiet. The missed deadline and temporary zombies remain failures,
separate from the earlier preferences wait. Coordinator integrates and commits.

Evidence: `.cache/evidence/display-user-preferences-request-20261028-r1/report.md`,
`artifacts/selected-baseline-preferences-join.json`, `retained-request-decoded.json`,
`receiver/4361-4917764/`, `pending/`, `pending3/` and restoration receipts.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Lsd waits for user preferences after consuming System URL (2026-10-28)

One original run, no replay, on unchanged frozen202ba975/display-l10-prefix
reverifies validator ACCEPT/spawn0/child3258/wait3258/status0, genuine scoped
validity1, two audited IDENTITY0 replies and native com.apple.lsd/nonnull client.
Lsd3244/birth4703502 receives its concrete System path, constructs a nonnull
NSURL and returns the same object to systemContainerURL's caller at0xc149e.
Raw error slots1 remain distinct from nonnull results.

Before cleanup, qualified raw frame capture finds the main thread in
_CFPREFERENCES_IS_WAITING_FOR_USER_CFPREFSD, synchronous libxpc reply wait,
and __CFBundleCopyUserLanguages. User-container entry is unobserved. This
pending user-preferences call has no captured endpoint/body/receiver/reply;
no backend is assigned. Ordinary GDB unwinding was insufficient, so a tested
bounded raw-frame correction samples the same lifetime. No replay or provider
change. Original mapped-file inode/device/SHA joins support symbolization;
per-frame live instruction authentication is not claimed.

Initial qualification62 passes after a retained synthetic timeout; corrected
snapshot18 and final62 pass, as does DATA compilation. Shared inputs are frozen.
Both snapshots detach/ECHILD before cleanup. Helper's natural exit1 remains
separate. All five transactions and generated-data preservation restore, and
accepted supervisor3555/server3563/birth4753387 passes ten providers,687assets,
independent census, original/account inputs, exact staging metadata and natural
Mach probe, with no originals/tracers/zombies. This candidate reaches ECHILD
without missing its deadline; the previous missed deadline remains preserved.
All failed preparation modes and prior evidence remain. No shared gate, metric,
API witness, own check-in, mapdb or GUI result changes. Coordinator commits.

Evidence: `.cache/evidence/display-lsd-after-system-20261028-r1/report.md`,
`artifacts/selected-baseline-continuation-join.json`, `pending-main-symbolization.json`,
`pending2/3244-4703502/` and restoration receipts.
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Validation directory permits genuine identity and system-container result (2026-10-28)

One original run, no replay, reuses frozen202ba975/display-l10-prefix.
The controller creates its owned validation directory before server startup,
with root ownership, mode0700 and recorded namespace/device/inode metadata.
Unchanged validator child2566 launches successfully; actual waitpid returns2566
with raw status0 after7.952seconds. Output says ACCEPT for original lsd SHA
c80519c2, with empty stderr. Validator/toolchain/policy/provider bytes and all
operation/helper/observer limits remain unchanged.

Lsd2561/birth4570780/process56/epoch2/auditPID103/version125 logs
crypto_error0/valid1. Manager2602/birth4579531/thread2635 makes two IDENTITY
requests whose full audit tokens match its native samples. Both consult genuine
SignedMainValidity1 and return0. Native identifier is com.apple.lsd and native
client is nonnull. Lsd consumes the concrete System container path at
1793215181.9941294, before cleanup1793215256.7574348. Raw error slots remain1;
nonnull results do not establish those slots as errors. Manager's intermediate
errors21/category3 and90/category1 remain separate from the successful path.
Unrelated target124 IDENTITY-22 and scoped TEAMID-2 do not negate these matched
IDENTITY0 results. Bound-image status_authority0/full_image_verdict_match0 stays
separate. No successful user-container result, own check-in, mapdb acquisition,
API witness qualification or GUI acceptance is claimed. Lsd's later fault overlaps
cleanup; the helper's earlier natural exit1 is a separate result.

The early observer setup/readiness cleanup gap is repaired and tested. Every
started observer gets a stop request and wait even when another fails. Namespace
helpers reach ECHILD. Initial qualification58 passes before original attachment;
final60 and DATA compilation pass after rollback-only repairs. Shared dependencies
come from the prior frozen closure; source/source-final preserve both generations.
No mutable full discovery runs, and historical failed observer modes stay failed.

Original execution creates var/db/lsd below the staged warning directory. Initial
rollback removes the warning file/run directory, then refuses the nonempty var
and skips Child/server restoration. That failure is preserved. Tested rollback
now preserves the generated var tree in evidence, records already absent created
entries on retry and restores baseline metadata. The controller attempts all
transactions and server restoration even if one rollback fails. Five transactions
reverse; independent byte/ownership/mode/atime/mtime checks pass with digest before
utime. Two stop-command refusals and one recovery import refusal are retained in
attempts.json; the final explicit controller SIGTERM follows fresh lifetime
verification and the measured original result.

Candidate misses its cleanup deadline, then reaches ECHILD. Accepted425701eb/
report0fe34c85 restores owner2817/birth4610090 and server2825/birth4610152.
Ten providers,687assets, originals/accounts, real bridge, staging metadata,
natural Mach and quiet census pass. No originals/tracers/zombies remain. Previous
owner1683/birth4102936 and server1691/birth4102947 were independently refreshed;
the supervisor birth was never used as the server birth. Coordinator integration
and commit remain pending; no shared notes or gate-table edits occur. The queue
above is preserved verbatim.

Evidence: `.cache/evidence/display-validation-directory-20261028-r2/report.md`.
Next follows the actual operation after the successful System path.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Exact audited identifier rejecting branch measured (2026-10-28)

One original capture on unchanged202ba975/display-l10-prefix samples the exact
backend branch. Manager1552/birth4094063/thread1587 requests lsd target93/op11
twice. Both calls sample target SignedMainValidity=false, identityBytes result22
and computed EAX-22 at Process::codeSigningStatus VM0xcdeea. Both actual call87
replies are-22. Full backend local tokens equal every native audit sample and
bind original lsd1518/birth4088215/process47/epoch2/auditPID93/version105.
Independent original-image/inode authentication agrees. Manager samples platform7,
NULL identifier/client/error98 and factory98/category2/POSIX0. Lsd consumes
NULL/error98 and the actual description, then throws before cleanup. Its later
signal is unmeasured; manager exit is not established as natural before cleanup.

The genuine consulted state is the scoped SignedMainValidity boolean. The same
lsd lifetime logs crypto_error95/valid0 with empty validator output. The authored
controller names a validation subdirectory without creating it. Frozen source
returns ENOTSUP for that missing directory before validator launch; attributing95
to that exact internal check remains a source-and-state inference because its
stat/return instruction is unsampled. No validator outcome after directory
creation is known. Bound-image status_authority0/full_image_verdict_match0 remains
factual and separate. No provider policy, timeout, validity or Apple bytes change.

Candidate installed hashes, actual sender build/source snapshot and live site
bytes authenticate. The stale retained build-provenance file names a different
server and is not used as its source proof. Qualification56 passes with GDB15
matching the container hash, including two-thread signal/trap/fault, detach and
wait-owner checks. The server debugger has exclusive ownership with server-copy
strace disabled. All three debugger controllers adopt/reap their namespace
helpers. Final qualification retains raw synthetic receipts. Preparation refusals
launch no originals. No mutable full discovery is run.

Five transactions reverse with digest-before-utime restoration. Independent
metadata, ten providers,687 assets, originals/accounts, bridge, natural Mach and
quiet census pass. Accepted425701eb/report0fe34c85 is live as owner1683/server1691/
start4102947. Candidate cleanup again misses its deadline and eventually reaches
ECHILD; earlier false ECHILD/zombies and recovery remain historical. No own lsd
check-in, container success, mapdb, API witness qualification or GUI gate passes.
Shared dependencies are frozen through SOURCE_ROOT. No delegation or commit;
coordinator integration remains pending. The queue above is unchanged.

Evidence: `.cache/evidence/display-identity-backend-20261028-r1/report.md`.
Frozen technical handoff: its artifacts/kernel-handoff/snapshot.json. The next
narrow run creates the owned validation directory and samples the actual result.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Container client identity failure and lsd exception caller measured (2026-10-28)

Three original runs, two replays, reuse frozen202ba975/display-l10-prefix.
Final manager878/birth3950427 samples platform7, a null code-sign identifier,
then null from container_client_create_from_audit_token with error98.
MCMClientFactory's _clientIdentityWithClientMessageContext:error: constructs
98/category2/POSIX0. All native audit samples exactly match both backend
CS_OPS_IDENTITY request token copies. Their PID101/version119 binds to original
lsd845/birth3942876/process54/epoch2 and its independently authenticated image.
Both backend calls return-22. The exact rejecting backend branch, public errno
and validity cause remain unsampled; no platform/signing/volume cause is inferred.

Lsd consumes NULL/error98 and actual description NOT_CODESIGNED, then executes
the throw call in _LSDefaultsBaseSystemContainerURL, called by the block for
-[_LSDefaults systemContainerURL]. The final throw1793208914.634152 precedes
cleanup1793208915.916809. Its later kill/signal is not independently sampled.
Manager termination overlaps cleanup. Successful container, own lsd check-in,
mapdb acquisition and API witness qualification remain absent.

Initial qualification refusals and a later zombie census refusal launch no
originals. First-run GDB namespace helpers escape its wait owner; the failed
census disproves that controller's helper ECHILD assertion. Display-only recovery
restores the owner. The corrected subreaper controller passes a synthetic
signal/trap/fault lifecycle test and reaps both later runs' actual helpers.
Second-run manager setup misses a secondary image and records observer-error
with no native samples. The final guard waits for every capture image and
rejects observer-error even with debugger exit0. Final qualification54 and DATA
compilation pass; frozen-source equality is verified. No full discovery runs.
Old failed environment/fault-helper modes remain unqualified and unused.

All five transactions reverse exactly, preserving digest-before-utime order.
Independent bytes/ownership/mode/atime/mtime, data, ten providers,687 assets,
originals/accounts, real bridge, natural Mach and quiet census checks pass.
Accepted425701eb/report0fe34c85 is live as owner1026/server1034/start3965627.
Candidate again misses its cleanup deadline before eventual ECHILD; that
failure remains. No originals/tracers/zombies remain. Helper20/140/25 and finite
observer limits are unchanged. Shared source dependencies are frozen against
concurrent bootstrap edits. No commit/delegation/shared-doc/backend/provider
or GUI gate change occurs. Commit is pending coordinator integration.

Evidence: `.cache/evidence/display-container-error-20261028-r1/report.md`.
Next measures the installed audited identifier rejection branch. The queue
above is preserved verbatim.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Manager selector comparison reaches an error reply (2026-10-28)

One original run, no replay, reuses frozen202ba975/display-l10-prefix. Exact
system-manager job selector0 executes in authenticated manager8666/birth3591725,
above the existing Child/memory/notifyd0/lsd0 transactions. The other three jobs
and environment.json retain1. Lsd8624/birth3568734 sends268 bytes; the complete
body matches manager's selected consuming copyout at1793205444.929083 on
fresh manager-owned KQ148. Manager sends156 reply-body bytes, all matching
lsd's copyout at offset24. Actual manager send and lsd receive return Mach0.
Decoded wire fields are ErrorType98/category2/POSIX0/cacheable true. Their
internal error producer and decoded API result remain unmeasured; no signing,
platform or volume cause is assigned. Lsd's own check-in/mapdb acquisition and
original main remain unproved.

Lsd logs an Objective-C exception at1793205447.601443 and calls
kill(0,SIGSEGV) at1793205448.315167, before cleanup1793205448.651813.
Its exception caller/name/reason remain unsampled. Manager SIGKILL follows
cleanup. Actual copy coverage688.547seconds spans the selected exchange;
manager follow-up starts from its own authenticated image and ends for original
disappearance. Helper deadlines20/140/25 remain unchanged. Controller witness
observation_qualified=false is retained separately from these component results.

Five transactions reverse manager before lsd/notifyd/memory/Child. Final checking
catches access-time changes from post-utime hashing; the failed receipt remains.
Verification now precedes utime, and corrected byte/metadata checks pass.
Accepted425701eb/report0fe34c85 owner8809/server8817/start3616914 passes ten
providers,687assets, accounts/originals, bridge, exact data, natural Mach and
quiet census. Candidate again misses cleanup deadline before ECHILD; prior
failure scope remains unchanged. No originals/tracers/zombies remain.
Qualification19, final ownership6/client4/controller9 and compilation pass.
No discovery, delegation, commit or shared-document/GUI gate change occurs.

Evidence: `.cache/evidence/display-manager-selector-20261028-r1/report.md`.
Next measures the original error producer and exception caller. Queued work is
unchanged.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## System manager naturally exits in injected initialization (2026-10-28)

Original system manager7951/birth3452108/Darwin113 authenticates before narrow
attachment and executes exactly selector1. Its runtime-host initializer records
original_parent_endpoint_lookup result1102/ready_mask0, prints required
initialization failure and naturally calls exit_group78 at1793204014.454526.
No cleanup precedes this outcome. A distinct subsequent manager7978 loads;
its cleanup-overlapped termination does not alter the first result. Service
check-in, selected consuming receive, Apple main and a container reply remain
unmeasured. The manager-only selector comparison is now justified but not run.

Lsd7917/birth3430836 sends the268-byte system request at1793203819.625220,
gets Mach0 and enters its separate receive-only wait on0x1203 at.627981.
That wait remains pending through cleanup1793204100.7558267, over86 seconds
after the manager's natural exit. Own check-in and fresh mapdb acquisition
remain unmeasured; cleanup-period retries are excluded. Fresh client7868 is a
distinct lifetime and no equal-ID or port-name namespace join is inferred.

Only observation limits extend: controller1800, manager-authenticated follow-up900,
passive2100 and attachment1800. Original helper deadlines stay20/140/25.
The client helper hits its timeout and returns1; it is not a natural completion.
The controller receives explicit SIGTERM after measuring the manager result and
following lsd wait, and unload/ownership reach ECHILD. Server copy tracing covers
the selected request and natural result. Nineteen qualification checks pass;
owned-server6, client3, controller9 and extended observer8 pass. No discovery.

All four scoped transactions reverse exactly. Candidate stop misses its initial
cleanup deadline but retains ownership through ECHILD. Accepted425701eb/report
0fe34c85 restores owner8099/server8107/start3486008, ten providers,687 assets,
original/accounts, real bridge, exact data, natural Mach control and quiet census.
No originals, tracers or zombies remain. Prior DATA-writeback owner-stop failure
and later same-owner completion remain preserved in the earlier round.

Evidence: `.cache/evidence/display-container-manager-startup-20261028-r1/report.md`.
No Apple/provider/backend/new-prefix edit, delegation, commit or GUI gate change.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original system-container request remains pending (2026-10-28)

One original run follows a preserved pre-launch preparation failure. Fresh
lsd7160/birth3285795 executes exactly selector0 and sends the268-byte system
container request at1793202370.576880. Its actual Mach send returns0. The
subsequent receive-only call on0x1303 remains pending until after cleanup starts
1793202480.7975006. No matching container result, original main entry, own
bootstrap check-in or mapdb right acquisition is proved.

Original containermanagerd_system7197/birth3307205/Darwin129 authenticates
before attachment and executes exactly selector1 with the correct service name.
It continues original library loading through the final pre-cleanup interval.
Receipt of the selected request and a corresponding reply remain unmeasured.
Its SIGTERM, lsd's later receive return/retry and SIGSEGV overlap cleanup.
No initializer1102/natural exit78 is established, so the conditional manager
selector comparison is not justified. No service configuration broadening or
backend repair follows. Parent and proxy remain untraced.

Fresh mapdb caller7098/birth3260725 targets0x1603 and moves receive0x2903/makes
send0x1703. Exact52-byte reconstruction retains split and resumed copy reads.
Generic handshake IDs and numeric names across namespaces do not join it to
lsd's separate container exchange. The remaining gap is the manager's actual
initializer/service receive and container reply before lsd's service acquisition.

The accepted owner's DATA writeback blocks its shutdown receipt past the original
60-second preparation wait. That failed invocation launches no candidate or
original. The owner later reaches ECHILD; a freshly audited, requalified resume
performs the sole original run. Current exact observer qualification19, host
send3/handshake4, final owned-server6 and client/controller11 pass. Compilation
uses DATA. No full discovery runs; auxiliary immutable validation stays separate.
Original operation/helper deadlines remain unchanged. Client helper return1 is
natural and distinct from the controller's finite-deadline cleanup.

All four transactions reverse exactly in dependency order. Accepted425701eb/
report0fe34c85 owner7310/server7318/start3321787 passes provider/assets/accounts,
bridge, data metadata, natural Mach, quiet census and candidate ECHILD checks.
No originals/tracers/observers/zombies remain. Source generations, commands,
bytes, timings and limits are in the Status evidence report. No Apple/provider/
helper changes, new prefix, delegation, commit or shared-document edit occurs.
Queued work above is unchanged; no GUI acceptance check changes.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original lsd initializer error and scoped comparison (2026-10-28)

Three original runs, two replays, plus one failed pre-load controller invocation,
reuse frozen202ba975/display-l10-prefix. Parent and proxy ancestors remain
untraced. Passive image/exec/environment/lifetime and changing-map coverage arm
before load. Exact authenticated lsd lifetimes precede their qualified strace
attachments. Original helper/operation deadlines remain unchanged; independent
startup follow-up uses the actual authenticated exec boundary.

Original lsd5832/birth3087572 executes selector1. Its actual writes report original
parent endpoint lookup result1102/parent0, initializer completed result1102/
ready_mask0, then required initialization failure. Actual exit_group78 at
1793200355.558031 precedes controller cleanup.5606356; strace completes exit78
without an intervening cleanup signal. The retained controller disappearance
race label is distinct from this natural exit request. Original main and own
service check-in are unsampled. Fresh caller5764/parent5742/KQ90 handshake moves
receive0x2703/makes send0x2803. Actual read32/reply80 has code0/filter-8/
ident-data0x4c07/fflags0/zero extents, proving readiness rather than consumption.

The authorized, tested lsd-job-only selector comparison changes selector0 and
its manifest hash above the existing notifyd-only0 transaction. Original
lsd6354/birth3141067 executes exactly selector0 and continues into a lookup for
com.apple.containermanagerd.system, its separate outgoing52-byte handshake,
and a268-byte system-container request naming com.apple.lsd. These are request
bytes, not a container result or mapdb receive. Main entry and service check-in
remain unmeasured. Fresh caller6296/parent6274/KQ83 handshake moves0x1703/makes
0x2903; read32/reply80 again contains readiness with zero extents. No selected
mapdb handshake copyout is recorded in captured write paths. Equal generic
XPC handshake IDs do not join the container and mapdb messages. Comparison
lsd's later termination and retries overlap recorded cleanup after300 seconds.

The earlier120-second original run ends during framework loading; its SIGTERM
is cleanup. Failed720-second pre-load setup, root-owned marker failure, fixture
qualification refusal and incomplete whole-log copy remain preserved. A source
hash names the affected frozen test fixture to prevent older-source overwrite.
Final focused client/controller11, owned-server6, exact observer13, host send3
and DATA-targeted compilation pass. No broad suite runs; auxiliary discovery
remains separate. Failed environment/GDB/helper modes stay unused.

All transactions reverse in dependency order, including lsd before notifyd.
Accepted425701eb/report0fe34c85 owner6509/server6517/start3175895 passes ten
providers,687assets, original/accounts, bridge/socket/inhibitor, data metadata,
natural Mach control, clean census and candidate ECHILD. Candidate stops, with
no originals/tracers/observers/zombies. No Apple/provider/helper modification,
new prefix, delegation, commit or shared-document edit occurs. Queued work above
is unchanged. Exact commands, timestamps, source pins and cleanup boundaries are
in the Status evidence report and its artifacts directory. No GUI check changes.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Mapdb readiness response and original lsd exec measured (2026-10-28)

Two original runs, one replay, reuse frozen202ba975/display-l10-prefix and the
same three reversible transactions. Fresh replay caller4056/birth2879156 sends
the52-byte handshake with MOVE_RECEIVE0x2903/MAKE_SEND0x1703 to endpoint0x1603.
Parent4035/birth2876605 owns KQ83. Its actual32-byte read request on socket33
gets an80-byte response with code0, ident/data0x330f, filter-8, fflags0 and zero
receive extents. This proves readiness response, not a consuming receive.
No selected handshake copyout appears in captured write paths before cleanup.
Upper instruction/handler/public-return registers remain unmeasured.

Exact-job xpcproxy4167/birth2903154 authenticates with no selector entry. Its
trace records file loading before an explicit, recorded tracer detach. Same
lifetime then executes original lsd, authenticated by original SHA/UUID,
backing/live bytes and executed selector1/XPC_SERVICE_NAME=com.apple.lsd.
The lsd startup ID200 exchange has a copied ID300 reply and Mach0, distinct
from mapdb. Authentication precedes cleanup by only11ms; later dyld_sim loading
and SIGTERM are cleanup-overlapped. No initializer function result, original main,
natural exit78,1102 failure or selected receive-right acquisition is established.
No scoped staging correction or backend repair follows. Bootstrap route references
remain read-only analogies, with no provider import.

Attempt1's missing sendmmsg coverage and corrected late-handshake attribution
are preserved. Replay adds tested batched-send capture and longer follow-up.
Initial/replay container qualification passes10 tests, job/late-lsd5 each,
final host11, client/controller9, owned-server6 and compilation pass. Full discovery
times out at240 seconds with lost partial streams; no full-suite claim follows.
Failed instruction/trap/environment/helper modes remain unused.

Both attempts restore exact staging/manifests/selectors and data metadata.
Final accepted425701eb/report0fe34c85 owner4326/server4334/start2922770 passes
ten providers,687assets, bridge, natural Mach, census and ECHILD. Candidate is
stopped with no originals/tracers/observers/zombies. No Apple/provider change,
new prefix, commit, delegation or shared-document edit. Queued work above is
unchanged. Evidence and exact commands are the Status report and artifacts link.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Fresh notifyd reply reproduces mapdb handshake (2026-10-28)

One original run, no replay, reuses frozen202ba975/display-l10-prefix with the
same three reversible transactions. Passive identity/environment witnesses arm
before load and preserve xpcproxy2998/birth2746209 for com.apple.notifyd, then
fresh original notifyd of the same lifetime with executed selector0. Original
SHA156e4931, UUID, backing/live bytes, loader and read-only mount authenticate.
No parent tracer attaches. Framework loading precedes the reply; no particular
loader operation or causal tracing explanation is established.

Fresh notifyd KQ81 receives92 bytes containing caller2980/Darwin40's ID1023.
Actual reply ID1123/48 bytes carries post-NDR words0,3,58,0. Caller receives56
bytes and first matching Mach return0 at1793196958.644965 before cleanup.
Instruction handler entry and own bootstrap check-in registers remain unsampled.
Notifyd's later SIGTERM and caller268451845 are cleanup, not natural failures.

Caller looks up com.apple.lsd.mapdb and gets endpoint0x1603, then sends52-byte
handshake with moved receive0x1703/made send0x2903 and300-byte XPC request.
Fresh parent2959/Darwin20 owns KQ85, which posts, reads and later closes without
a matched handshake copyout in captured paths. Original lsd presence does not
prove consumption. Earlier right names/queues are not reused as identities.

Container qualification before attachment passes9 tests; fresh host qualification
passes9, client/controller9 and owned-server6 pass, compilation passes. The
qualification wrapper pathname collision and first overwritten host receipt
limitation are retained. No broad-suite claim. All staging/data/manifests restore;
accepted425701eb/report0fe34c85 owner3159/server3167/start2778724 passes
ten providers,687assets, bridge, natural Mach, census and ECHILD. Candidate ends
stopped, no originals/tracers/helpers/zombies. No commit/delegation/provider or
Apple change/shared gate edit. The queue above remains verbatim. Evidence is the
Status report, with exact commands and bytes in its artifacts link.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Handshake replay stops at earlier notification exchange (2026-10-28)

Two original runs, one replay, reuse frozen202ba975/display-l10-prefix and the
same three reversible staging transactions. Fresh caller2109/Darwin40 and
caller2395/Darwin130 each wait in RPC38 ID1023/options0x314003/send24/receive56.
The replay reaches the original CoreServices registration call. Each first
following Mach return268451845 occurs after cleanup; neither is a runtime reply.
No mapdb handshake or300-byte request is selected in the captured paths. Prior
right names and queue identities are not reused. No new consuming receive,
receive-right transfer, upper handler or failing backend operation is proved.

The initial parent selector misses rewritten argv0; corrected mapped-inode
selection is freshly qualified. First parent2082/birth2595383 and replay
parent2372/birth2639599 are independently authenticated. Replay attachment waits
for client main and observes transport plus channel read/write syscalls; both
captures detach/ECHILD before cleanup. Negative searches are bounded to recorded
copy/transport paths and pre-cleanup intervals in the report. Bootstrap r48/r49/
r51 remain analogies only; no instruction observer or failed trap mode is used.

Fresh final host/container qualification passes10 tests each with four threads,
real signals/traps/faults and wrapper arm/detach controls. Final owned/controller
suites pass6/7 tests; DATA-targeted compilation passes after a retained shared
__pycache__ permission failure. No broad-suite claim is made. All staging bytes
and data metadata restore. Accepted425701eb/report0fe34c85 is restored under
owner2559/server2567/birth2674076, with ten providers,687assets, bridge, natural
Mach, census and ECHILD passing and no originals/tracers/helpers/zombies.
No staging, commit, delegation, provider/Apple change or shared gate edit occurs.
The queued work above is unchanged. Evidence is the Status report.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Preceding sends and service binding measured (2026-10-28)

Two original runs, one replay, capture actual server memory copies and transport
frames without Apple/provider edits. Fresh synthetic qualification includes
process_vm_readv/writev, recvmsg/recvmmsg, real ordinary signals and traps,
natural faults/exit, detach and ECHILD. Earlier observation gaps and qualification
failures remain in the evidence. Failed GDB/hardware-trap contracts stay failed.

Replay caller1520/birth2425255/Darwin174 looks up com.apple.lsd.mapdb and
receives descriptor0x2903. It sends a52-byte connection handshake with moved
receive right0x1703 and made send right0x1603 to that service endpoint, followed
by a300-byte XPC getServerStoreNonBlockingWithCompletionHandler: request to
0x1703 with reply port0x1203. Declared send extents52/300 and options0x31/
0x100231 come from actual recvmmsg transport bytes. Exact message headers,
descriptors, body hex, lookup response and hashes are retained in the report.
The later call remains receive-only options0x700420e/send0/receive16384.

The first send directly posts KQ203 owned by authenticated original launchd_sim
1458/birth2421692/Darwin152. Readiness/read processing is observed, but no
matching handshake/request copyout appears in the54.745-second pre-cleanup
window. The moved receive right binds the second endpoint to the handshake;
XNU's move-receive semantics suggest an in-transit right, not a guessed process
receiver. Independently authenticated original lsd1569/birth2439434/Darwin220
is not attributed as consumer. No consuming receive, handler entry, registration
completion, original lsd main entry or acceptance gate changes.

Executed caller/notifyd selectors0 pass; other five services/environment.json
stay1. All three transactions restore exact baseline bytes/data metadata.
Accepted425701eb/report0fe34c85 is restored under owner1648 and server1656;
ten providers,687assets, bridge, natural Mach, data/census/ECHILD pass without
originals/tracers/helpers/zombies. Fresh final host/container qualification passes
six tests each; focused owned-server/controller/parser suites pass6/7/4 tests.
No broad suite, commit or delegation. Commit is pending coordinator integration.
The queued work above is unchanged. Evidence is the Status report.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Later registration receive-only wait measured (2026-10-28)

Two original runs, one replay, reuse frozen candidate202ba975/display-l10-prefix.
Replay caller602/birth2121013/Darwin179 gets56-byte copyout/Mach return0 after
original notifyd621/birth2125750/Darwin198's KQ220 receives92 bytes and replies.
MIG payload/handler and notifyd's own check-in registers remain unsampled.
The later pending call at1793190607.469960 has options0x700420e, send0,
receive16384, receive name0x903, timeout0 and priority0x1603. It sends nothing;
its zero-filled buffer is not a new outgoing header. The first matching return
is cleanup interruption268451845 at1793190661.435443.

Two preceding sends return0 separately. Their dynamic entry options/payloads,
service lookup binding and actual receiver remain unproved. Logged pid-1,
queue readiness and the following lsd launch cannot establish consumption.
The first run's raced sample is excluded from request attribution. All raw
samples and failures remain. No allocator-only message joins are made.

The controller reauthenticates after same-lifetime exec and preserves separate
argv-hashed receipts. Fresh original notifyd SHA/UUID/backing/live bytes and
actual caller/notifyd selector0 environments pass on replay. Other five service
selectors and environment.json stay1. Both observer generations freshly qualify
through suite-v1; latest17 container and17 host/controller tests pass, with
integrated real signals, natural fault/exit and unconditional fixture cleanup.
No notifyd syscall trace, failed hardware trap, old GDB helper or old receipt
is used. Log reads are incremental, inode-checked and bounded. Full discovery
belongs to auxiliary; no full-suite claim follows.

All three staging transactions restore exact bytes/data metadata. Accepted
425701eb/report0fe34c85 is restored on the existing prefix, under owner715/
birth2139379 and server723/birth2139394. Ten providers,687 assets, real bridge,
natural Mach control, data/census and ECHILD pass, with no originals/tracers/
zombies/helpers. No shared gate, metric, Apple/provider byte, registration
return, original lsd main entry or GUI acceptance change follows.

Tracked edits are tools/run_display_owned_server.py, tools/run_display_ls_client.py,
tools/observe_display_registration_request.py,
tests/test_display_registration_request_observer.py,
tests/test_display_ls_client_controller.py and this note. No commit or delegation;
commit remains pending coordinator integration. Evidence and exact commands are
in the Status report and its artifacts link.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Notifyd lifecycle and pending response measured (2026-10-28)

Original notifyd2366/birth1933821/Darwin193 naturally calls exit_group(78)
at1793188816.199270 before cleanup. Its stdout identifies the authored injected
runtime initializer's original parent endpoint lookup returning1102, followed
by _exit(78). This is an initializer failure before original notifyd main is
measured, not a failure of its own bootstrap service check-in.

A reversible comparison changes only generated notifyd's selector1 to0 and
its manifest entry. Original notifyd2615/birth1980173/Darwin312 advances through
notification shared-memory creation and original notify.conf startup. The other
five service selectors and environment.json remain1. Both executed caller
selectors remain exactly one0. All baseline files and metadata are restored.

Caller2597/birth1975576/Darwin294's sampled pending ID1023/call38 receives its
first Mach return0 at1793189272.462931, with56-byte copyout. Original notifyd-owned
KQ316 receives92 bytes just before notifyd sends to Darwin294. Zero intervening
main-thread calls join the pending operation to that response, before cleanup
1793189328.822801. The actual own bootstrap_check_in payload/return, handler entry,
received message and reply bytes remain unsampled. The client's MIG server
check-in and notifyd's own service bootstrap check-in remain distinct. No
registration completion, lookup, original lsd main or GUI acceptance is claimed.
The client later waits in another call; its cleanup interruption is separate.

Three original runs include two replays. The first trace detaches at100 seconds
while loading frameworks, missing its later natural exit. Its second authenticated
lifetime records cleanup SIGTERM. The qualified replay captures exit78; the final
run measures the scoped comparison. No simultaneous ptracers, signal suppression,
Apple edits, new provider semantics or prefix occur. Host/container qualification
covers real SIG35, raised/int3 traps, four-thread counts, natural faults/exit,
detach and ECHILD. Final focused suites pass16 tests and compilation passes.
A fresh unchanged request-observer qualification fails its existing R/S assertion;
its failure is retained and an earlier successful exact-source receipt is used.
The late passive request watcher arms before the request, after parent load;
notifyd and identity watchers arm before load. No entry-time byte claim follows.
No full-suite claim is made; prior broad49 failures and auxiliary scope stay separate.

Coordinator integration corrects the passive fixture's scheduling assertion to
accept a live runnable or sleeping target and registers unconditional child
reaping. The observer source is unchanged; the later test generation receives
the mandatory affected hook check, without an original replay.

Restoration reverses notifyd, Child-selector and memory-warning transactions.
An owned display-container recovery clears the failed synthetic qualification
orphan and remounts the original image read-only. Final accepted425701eb/
report0fe34c85, display-ofd-r7-prefix/state-control-r3-overlay run under owner20/
birth2009027, server28/birth2009039. Ten providers,687 assets, bridge/inhibitor,
natural Mach control/ECHILD, baseline data and clean process census pass.
No original, tracer, zombie or helper remains. Bootstrap's live domain is untouched.

Only tools/run_display_owned_server.py, tools/run_display_ls_client.py,
tools/observe_display_notifyd.py, tests/test_display_notifyd_observer.py,
tests/test_display_ls_client.py and this note are edited. No commit or delegation;
coordinator owns commit and shared-document integration.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Registration request identified (2026-10-28)

One original run retains client1397/birth1798263/Darwin60 entering main-thread
call38 at1793187328.513108. A qualified passive observer reads its live pending
buffer0x7fffffdff660 and one matching retained transport record. Header ID1023,
bits0x1513, size0, remote0x1007/local0xb03/voucher0, send_size24, receive_size56
and options0x314003 identify the libnotify server check-in contract. The provider
reads24+0 bytes and sends kmsg0x7e56340087f0 to original launchd_sim1354/
birth1791274/Darwin19, KQ77, waitq0x56c4498d7a18. These are pending-buffer and
retained transport bytes, not entry-time snapshots. The preceding exchange's
168-byte copyout/result0 is distinct; its unsampled payload does not prove a
service-name lookup reply. No later LaunchServices RPC is inferred.

Original notifyd1473/birth1807754 is authenticated through mapped backing,
full SHA/UUID and live header/load commands, then dies before unload. An earlier
notifyd authentication misses its already-retired lifetime and remains a refusal.
Queue readiness, channel read requests and notifyd's own RPC returns do not join
this exact request to a consuming receive, bootstrap check-in or service reply.
The client remains pending until cleanup1793187570.798522; result268451845 at
1793187571.594215 is cleanup interruption. Helper exit1 has no completed original
client wait and is not an original client exit. Registration, lookup and original
lsd main remain unproved. No provider/backend or service-job fix is made.

The observer never attaches, signals or modifies targets and creates no helper.
Initial and replacement qualifications pass on host/container with four threads'
real SIG35 and raised/int3 trap counts, natural exit/fault and clean child waits.
The initial passive observer captures0 calls and is replaced after qualifying
zero-size header handling; the second captures the caller in the same original
run. A separately qualified passive receiver observer captures0 calls. All attempts
are retained. Finalizer initially fails touching a root-owned stop file from the
host; its failure is retained, existing logs/environment are recovered, and the
controller now uses the root container command for that write. No original replay.
Scoped tests pass17 and compilation; a broad49-test display selection fails7
historical getter/hardware-site assertions, preserved without a full-suite claim.

Both selector and memory-warning transactions restore the exact baseline.
Created var/var/run/empty0644 leaf are removed, existing data device88/inode162563506,
UID/GID1000, mode and nanosecond atime/mtime match the transaction receipt.
Both executed callers retain exactly one selector0; the unchanged six explicit
service selectors1 and environment.json1 are preserved by the two-file transaction.
Accepted425701eb/report0fe34c85, display-ofd-r7-prefix and
state-control-r3-overlay are restored on owner1603/birth1830920,
server1611/birth1830950.
Settled-assets/host-bridge/Mach/data/census and final-assertions verify ten providers,
687 assets, real bridge/socket/inhibitor, successful natural Mach control/ECHILD,
no originals/tracers/zombies/debugger helpers, candidate/controller ECHILD.
All GUI acceptance checks remain false. No other owner's runtime is operated.


Only tools/run_display_owned_server.py, tools/observe_display_registration_request.py,
tests/test_display_registration_request_observer.py and this note are edited.
Commit and shared-document integration remain with the coordinator. No delegation.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Memory-warning producer staging measured (2026-10-28)

The third pre-fix attempt directly records client775/birth1675628 opening the
translated device-data memory_warning_simulation path with Linux O_RDONLY,
returning -1/ENOENT2 and naturally dying at libdispatch VM0x39119. Original
spawn0/wait0/status132 and witness status0 are distinct. Both original main and
registration entry are logged, retaining the correction to the earlier pre-main
attribution. Darwin O_EVTONLY0x8000 is pinned original disassembly, not a newly
sampled argument register. The executed environment supplies the full Darwin
pathname; the syscall directly samples its translated Linux pathname.

The existing CoreSimulator producer contract in prepare_simulator_bootstrap.py
is implemented as a narrow reversible transaction for var, var/run and an empty
0644 memory_warning_simulation. Post-staging client913/birth1707722 opens fd4,
whose live /proc FD stat matches created device88/inode163379981 exactly; original
fstat(fd4) returns0. Feature-flag file lookups follow, without the former SIGILL.
Original registration then remains in main-thread mach_msg_overwrite call38,
received at1793186419.289395, until cleanup starts1793186666.152266 and interrupts
it at1793186666.791822. Its message/options/receiver are unsampled. The original
helper records spawn0 but no wait return and exits1; this is not an original
client status. Registration return, lookup and original lsd main remain unproved.
No receipt116/csops-45 causality, provider repair or GUI acceptance follows.

A new strace observer avoids the old GDB namespace-helper limitation; that old
observer and the guarded failed environment observer remain unchanged. Four
attempts comprise the initial capture plus three replays, all retained. The first
traces loader reads and detaches before the target open; the second narrow trace
still slows Foundation loading and cleanup terminates its client. The third waits
for the Foundation log before attach and captures ENOENT; the fourth measures
staging. Host/container qualifications of each code version precede attachment;
the final version passes four tests including readiness, four-thread real SIG35,
raised/instruction SIGTRAP counts, normal/natural UD2, detach and clean ECHILD.
Two initial host qualification failures are retained separately. No instruction
breakpoint or signal suppression occurs. Passive readiness precedes every load.

All three created device entries are removed only after original unload, and the
existing data directory's inode/owner/mode/atime/mtime are restored exactly.
The two-file selector transaction is restored exactly, with six explicit service
selectors1 and environment.json1 retained. Both measured client selectors are0;
executed-environment receipts retain the comparisons. Accepted425701eb/report0fe34c85,
display-ofd-r7-prefix/display-state-control-r3-overlay is restored on fresh
owner1054/birth1739622/server1062/birth1739631 under this round's accepted-restored.
Settled checks pass ten providers,687 assets, real host bridge and Mach control,
no originals/tracers/zombies, stopped owners/controller ECHILD and no orphan helper.
Final focused validation passes17 tests, zero skips, and compilation. The1009-test
suite remains a prior baseline. Exact commands, timing, outputs, hashes and limits
are in the evidence report. Coordinator owns commit and shared-doc integration.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Registration memory-pressure fault measured (2026-10-28)

One qualified fault-only attachment captures client2428/birth1515755 at
libdispatch PC0x7ad6bc2a7119, slide0x7ad6bc26e000, VM0x39119, bytes0f0b.
Fault-time maps, original universal SHA/UUID, siginfo4/code2, registers and
all-thread stack output agree. The process has one thread. The saved frame-pointer
chain runs from original CoreServices registration through session/database setup,
its memory-warning listener, dispatch_source_create and simulator memory-pressure
initialization. The original branch calls open$NOCANCEL and enters this cold UD2
only on -1; its loaded errno register is2. Exact open arguments/return were not
directly sampled. Executed SIMULATOR_MEMORY_WARNINGS supplies the expected path;
a postflight census finds device/data/var absent. No repair was made.

Both this run and a fresh privileged read of the prior root-owned main log prove
main UID/eUID1000, successful Foundation/CoreServices loads and original
registration entry. The previous pre-main/no-main interpretation was incorrect.
Registration return, lookup and original lsd remain unproved. Header-mapping116
and csops-45 precede main but have no demonstrated causal edge to this file-open
trap. The simulator witness naturally exits0; the client retains natural original
spawn0/child63/wait0/status132 and helper78.

Host and container synthetic qualification pass before attachment, preserving
four threads' ordinary SIG35 and raised/instruction SIGTRAP counts and natural
UD2 death. No instruction breakpoint, replay, backend/provider change, new prefix,
other-owner operation or environment-observer guard change occurs. Passive ready
precedes load; six explicit services remain unsampled. Gdb warns about nested PID
namespaces and its generic backtrace cannot unwind Mach-O reliably; the report
uses saved frame pointers and pinned original disassembly. A second SIGILL stop
is retained before detach, without a second siginfo sample. A debugger namespace
helper exits but becomes a PID1 zombie; display-only recovery is required before
the final clean census. Accepted composition is finally restored under owner19/server28 in
accepted-recovered, with ten providers/687 assets, bridge/Mach control, ECHILD
and zero originals/tracers/zombies. Full details are in the evidence report.
Focused validation passes17 tests, zero skips; the earlier1009-test baseline is
not a new full-suite result. Coordinator owns shared integration and commit.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Finite Child selector correction measured (2026-10-28)

One sequential load/unload session after checkpoint7100049 measures exactly one
executed selector0 for both simulator witness1848 and LS client1877. The witness
reaches main as UID/eUID1000 with natural original spawn0/child41/wait0/status0.
The client reaches original spawn0/child63/wait0/status132 and helper exit78,
before its main witness. Foundation/CoreServices, registration, lookup and
original lsd remain unobserved. Header-mapping receipt116 and csops status-45
precede SIGILL; its instruction and causal connection are unresolved.

The controller omits only the Child key through a reversible two-file generated
staging delta. Environment.json, six explicit service selectors1, libraries,
accounts, stdio, helpers/providers and real Preferences remain. Both observed
xpcproxy one-shots and target exec environments are retained. No explicit
service target or additional dependency is authenticated. The passive watcher
initially fails on the wrong xpcproxy filename, then captures within the same
session; missing pre-load coverage remains a limit. A tested ready gate now
prevents that startup failure from silently permitting another load.

Exact staging bytes/metadata and accepted425701eb/report0fe34c85 are restored
under fresh owner1981/server1989. Ten providers/687 assets, real bridge and Mach
control pass, both owners reach ECHILD, and no originals/tracers/zombies remain.
Thirteen focused tests pass, zero skips. The1009-test checkpoint is not later
certification. No replay, debugger, provider rebuild, new prefix, shared change,
commit or delegation. Coordinator integration and shared gate update are pending.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Read-only staging and trap follow-ups (2026-10-28)

The [environment analysis](display-environment-selection-20261028.md) and
[controller-route audit](display-controller-route-20261028.md) establish static
Child-key precedence and the frozen helper's missing pre-exec controller route.
The finite staging candidate would omit only the Child selector while retaining
all six explicit service selectors and environment.json. Its bounded dynamic
consumer inventory and live validation remain pending; no staging change ran.

The [trap diagnosis](display-trap-diagnosis-20261028.md) finds exactly32 raised
and32 instruction-trap stops in saved strict streams, despite excess non-SI_TKILL
handler deliveries. Exact extra-signal provenance and internal resume decisions
are unrecorded. Its proposed observer change is unverified and original attach
stays guarded. Neither source analysis changes the measured blocker or counts
as an original runtime advance.

## Repeated hardware traps fail qualification; passive original result (2026-10-28)

The fresh passive run authenticates original launchd1031/birth935121 and measures
original spawn0/child39, executed client1052/birth937578 with requested initializer
zero becoming one, and natural wait0/status19968 before cleanup. The selecting
operation remains missing; no correction, executed zero, main witness or original
lsd/API outcome is established. The three earlier attempts remain closed.

The four-thread fixture reproduces extra instruction-trap handler deliveries
under the two-site hardware observer on both host and container. Strict
qualification fails despite exact key/blob stop counts, detach, normal exit and
natural fault controls. The guard remains unconditional; no original attach or
Darling synthetic attach follows failed host qualification. Reporting/regression
checks pass13 tests, separately from the two strict qualification failures. Broad
validation waits for the coordinator. Accepted425701eb/report0fe34c85 is restored
on freshly authenticated server1172 under owner1164, ten providers/687 assets,
real bridge/Mach control and zero originals/tracers/zombies/debuggers. Evidence
and all limitations are in the Status report. No commit or delegation occurs.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Environment-selection capture limit (2026-10-28)

The passive first attempt again measures requested initializer zero becoming exactly
one executed one. Original spawn returns0/child45 and natural wait0/status19968.
The selection operation and a supported client correction remain unknown. The
first observer misses the live launchd argv. Two later original manager captures
terminate with SIGTRAP under the debugger despite passing their offline signal,
trap, fault and key/blob fixtures. The third captures two unrelated import stops
at original launchd0x3696, no target-key value or exec-reply blob, and original
spawn returns-308/PID-1. All three attempts and failed cleanup/unload results
remain. No fourth replay or executed-zero/main/lsd/API result is claimed.

The tested observer's original environment mode now refuses before controller
startup or attachment. Its multi-threaded Darling behavior needs a reproducing
offline test before another round. Static disassembly locates supplied-environment
import and exec-reply packing but does not establish the override. No producer is
assigned outside allowed scope and no provider or speculative API change is made.
Accepted425701eb/report0fe34c85 returns on fresh server801 under owner793, with
ten providers,687 assets, real bridge/socket/inhibitor, passing Mach control and
no originals/tracers/zombies. Candidate ownership reaches ECHILD. Thirteen focused
tests pass, zero skips; broad discovery and shared-fixture repairs are deferred.
The complete result and limits are in the Status evidence path. No commit or
delegation occurs; coordinator integration is pending.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Executed client exit decision (2026-10-28)

Three original replays retain the same candidate prefix/accounts, frozen receiving
composition, default stdio, original APIs and real Preferences. Passive capture
finds exactly one requested/executed mismatch: XSIM_RUNTIME_HOST_INIT=0 in the
request becomes exactly one =1 in the actual client environment. The first
replay returns original spawn0/child40 and wait0/status19968 naturally.

The third replay binds Linux1014/birth751543 to Darwin179 and the mapped frozen
XsimRuntimeHostInitSim binary400bbfd7. At image offset0xea0 the actual getenv
result points to "1". At0xf20 initialization has returned1102 in eax/esi. At0xf35
the executed constructor reaches mov edi,78 followed by its jump to _exit.
Original wait returns0/status19968 before explicit cleanup. This identifies the
project exit decision with high confidence. The exact failed lookup within the
initializer and the environment precedence inside the original manager remain
unjoined. No main witness or original lsd/API result is claimed.

The syscall observer replay slows loading until the unchanged helper alarm
expires, without an exit-site observation. Its failure is retained. The final
breakpoint observer passes real host and container signal/trap/fault tests before
attachment. Earlier qualification failures, including repeated software traps
and the container's absent compiler, remain in receipts. The synthetic fixture
is compiled on the host and source/binary-hash verified in the container.
The observer now owns debugger helpers as a subreaper. The two existing orphan
GDB namespace helpers require recovery of only display's container. The final
report verifies accepted425701eb/report0fe34c85, ten provider hashes,687 assets,
server27/birth780196 under owner19, the real bridge/socket/inhibitor and a passing
Mach control. The final census has no originals, tracers or zombies. Ten focused
tests pass with zero skips; broad discovery is not rerun.

The narrow implemented correction is evidentiary: the controller compares the
executed environment to the serialized request and reports a mismatch rather
than asserting caller scope took effect. No provider/backend or service
configuration changes, commit, delegation, broad discovery or other-owner edits
occur. Coordinator integration is pending. This round's contributor is:

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Caller-only initializer comparison after recovery (2026-10-28)

The serialized caller environment differs from the measured flag-one request
only by exactly one XSIM_RUNTIME_HOST_INIT=0 replacing1. Helper/service
environments, true Darwin1000, corrected accounts, original APIs and real
Preferences remain. A host-platform control writes the exact Darwin log path
as UID/eUID1000. The simulator control itself instead returns natural78 without
a main witness, so identical simulator initialization is not established by that control.
All failed controls and instrumentation differences are retained.

Original launch_sim_spawn returns0/child104, Linux269. Backend execution passes
original xpcproxy and accepts the authored client. The helper's original wait
returns0/status19968 and exits78 after82.004 seconds, before cleanup. No first
main witness, registration/lookup result or authenticated original lsd appears.
Original launchd_sim240/birth551125 is authenticated by mapped original main,
live bytes, UUID and read-only mount. Exit78 is measured; its exact instruction
and failure phase remain unresolved. No constructor exit site is inferred.

Accepted425701eb/report0fe34c85/prefix display-ofd-r7-prefix/overlay
display-state-control-r3-overlay returns with ten hashes and687 assets. Fresh
server371/birth570275 belongs to subreaper363/birth570195. Real bridge599163/
birth529022/socket/inhibitor verifies and accepted Mach control passes. Fresh
census has no originals, tracers or zombies; historical six zombies died with
the container shutdown. Candidate ownership reaches ECHILD. Only display's
container/mount/bridge are recovered, with no new prefix or shared provider.

The seven allowed source/test/note files are authored; the controller is moved
from retained evidence references into tested tools. Six focused tests pass,
zero skips. Full discovery runs968 tests with42 failures,12 errors and2 skips
in existing observer/fixture suites; the full suite is not green and failures
are preserved in the report. Final accepted Mach control and census pass. No commit,
delegation, PORTING/index/service-job/CA change or acceptance claim occurs.
The coordinator owns integration. Retained prior source attribution includes
OpenCode GLM alongside this round's OpenAI executor.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: OpenCode zai-coding-plan/glm-5.3 <noreply@opencode.ai>

## Display preservation verifies no initializer comparison ran (2026-10-28)

The retained display-ls-client-init-scope-20261027-r1 directory contains only
technical-brief.md and brief-record.json. Its brief SHA-256 matches
d781f10c9cc0085d47a04786f38641d95d3a81071dc90c7bae1e837d29f10f03.
There is no comparison report, command receipt, same-identity log-write control
or flag-zero result. The interrupted coordinator records the user's display
pause and says it will not start that task, followed by the user's immediate
stop. This was a user stop, with no capacity or filter rejection found. The
metadata naming Codex gpt-6.1-sol is preparation, not proof of execution.

Offline checks against the preceding report, summary and original receipts
retain the result already committed as 9ef3943. All three actual client
requests contain exactly one XSIM_RUNTIME_HOST_INIT=1. Original spawn returns
0/child79, explicit stdio separately returns45/PID-1, and the logged client
returns0/child192. Authenticated original launchd_sim, the first client's
original Foundation/CoreServices mappings and the logged client's backend
exec expansion establish that limited advance.
Neither a first-main witness nor original lsd execution, registration or
applicationProxyForIdentifier is proved. Later wait3/status-1 supplies no
natural terminal status. The constructor remains a lead; its failure phase
and exit78 are not measured. The missing log also lacks a same-identity
write/open control. No initializer comparison benefit can be claimed.

Historical restoration receipts agree on accepted425701eb/report0fe34c85,
display-ofd-r7-prefix and display-state-control-r3-overlay, ten provider hashes,
687 assets, server20081/start11418177 under subreaper20074/start11418163,
bridge23335/start90527/socket/inhibitor, no originals or tracers, and the same
six zombies. These describe the prior run, not present liveness after shutdown.
The 32-test controller receipt passes with zero skips, exit0, 5.770 seconds
inside a 6.245-second wrapper. Image/provider pins and selected raw-receipt
hashes are retained in the recovery verification.json. No new test or live
operation runs. This preservation changes only this tracked note; source/test
changes belonging to bootstrap remain untouched. No gate or acceptance result
changes, and the coordinator owns the pending integration commit.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: OpenCode zai-coding-plan/glm-5.3 <noreply@opencode.ai>

## Display account correction and original client spawn (2026-10-27)

Display's actual root host getpwuid(1000) returns NULL with immediate errno0;
UID0 resolves. Existing master.passwd/passwd contain duplicate root records but
no UID1000. This differs from bootstrap's absent-file/ENOENT baseline. The numeric
account probe does not return before30-second cleanup. The authored host lookup
returns1099, context0/port5123, then no repeated service-lookup return before
cleanup; the per-user job reports LastExitStatus768, not an independent wait.

The minimal retained candidate-prefix correction appends real display Linux
ubuntu/UID1000/GID1000 account and primary-group records. Existing entries,
permissions0644, root ownership and unrelated bytes remain; Linux sources and
accepted prefix are untouched. The unchanged root and numeric probes now resolve
both records. The unchanged host lookup completes1099, context0/port2563, then
1102 for the same unregistered control. Source contracts, exact commands,
before/after bytes and hashes are in account-result.md and account-applied.stdout.

Frozen87938708, the existing candidate prefix/overlay, true Darwin1000 caller,
corrected finite no-rendezvous controller and real Preferences staging are reused.
All three load/unload pairs return0. The unchanged original liblaunch_sim request
now returns0/child79. Its payload first targets tank60; authenticated original
launchd_sim19662/start11354119/NSpid56 later replies to helper59, with48-byte
copyout and transport0. Child79 joins Linux19746/start11358869, original xpcproxy
and then the authored LS client with original Foundation/CoreServices mappings.
The helper exits1/125.019s without an original wait return. The child continues
past that alarm, then dies before finite cleanup. No terminal status is supplied.

Explicit-stdio diagnostic request2 instead returns45/PID-1, helper78/90.894s;
both ends' fileport conversions succeed, but the exact original failure site
remains unknown. Request3 keeps default stdio and adds logging inside the authored
client main. It returns0/child192, Linux19971/start11398166. That child also
continues beyond helper1/124.582s, then disappears without creating its log.
Its last196-byte-body message targets original launchd_sim169 and receives160
bytes with transport0; semantic reply and exit site remain unproved. A later
original wait returns3/status-1, without a cached terminal status. The three
controllers last215.788s,149.291s and241.215s; all direct waits reach ECHILD.
No original lsd main, registration or applicationProxyForIdentifier result is
proved. Exact raw backend intervals and authenticated snapshots are retained.

Frozen injected XsimRuntimeHostInitSim requires host-bootstrap and framebuffer
endpoints before main, while this finite setup omits those UI services. Its
source and binary hashes match the retained snapshot. This is a concrete lead,
not proof of the failed phase or exit78; the first log open could also fail.
Next is the non-UI client's XSIM_RUNTIME_HOST_INIT=0 comparison only in its own
environment. No such fourth original attempt or provider change runs here.

Accepted425701eb/report0fe34c85/display-ofd-r7-prefix/original overlay is restored,
with ten hashes,687 assets and real bridge23335/start90527/socket/inhibitor.
Fresh server20081/start11418177 belongs to persistent subreaper20074/start11418163.
Earlier19245/19238 are historical after freshly authenticated owned cleanup.
There are no live originals/tracers or new zombies; the same six historical
zombies remain. No PID1 action or restored process-history claim is made.
The candidate account correction is retained stopped. Final accepted Mach
control and post-control census are recorded separately under this evidence root.

The unchanged focused controller suite passes32 tests, zero skips. No broad
suite, debugger framework, delegation or commit runs. This note is the sole
tracked edit by this work; concurrent owner source/test changes are preserved.
The prior CA flags24/Qt pixels remain component-only, with callback completion
and pointer-up unproved. No metric or GUI acceptance clears.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: OpenCode zai-coding-plan/glm-5.3 <noreply@opencode.ai>


## Corrected finite canary and original-library CA component (2026-10-27)

Frozen receiving 87938708 is activated on the existing display-l10-prefix and
its overlay. The prepared finite no-rendezvous controller is reused with
register=None/unregister=None, original on-demand job declarations and exactly
notifyd, both cfprefsd jobs, both container managers and lsd. Historical release
metadata supplies no new execution gate. No approval or budget artifact is made.
A copied payload's executable-mode failure and an authored plist ownership
refusal are corrected and retained before the measured original load.

The actual finite load returns 0 in 1.041 seconds. Original liblaunch_sim records
its client spawn call with verified Darwin UID 1000, but no spawn/PID/wait return
before helper command exit 1 after 123.949 seconds. Unload returns 0 in 1.304
seconds; the controller lasts 141.338 seconds within its 240-second bound.
Independent live authentication verifies original launchd_sim 18627/start11162617/
NSpid23, main hash 8ec3fd55, UUID, map FD/live header, read-only mount and task
births. No lsd main, lsd status/identity/CDHASH, registration or app lookup is
authenticated. Those missing witnesses never become readiness gates. The actual
read-only Preferences app is staged for an authored caller of original
LaunchServices APIs; those calls are not reached in the retained output.
Prior registration -50/POSIX22 remains unproved here. The next operation to
measure is the pending original spawn's receiver and paired reply.

The same original-library CA baseline measures listener126/caller audit131,
generation189, flags8 and refusal45 on a real 16x16 IOSurface, with no Qt frame.
The disproved bbc60de2 AddSurface input-bit rationale remains failed. Read-only
original SFB disassembly identifies the real SFBSwapchainSwapSetCallback API.
An evidence-local caller invokes it after Begin, while AddSurface flags stay0.
Original Submit then generates flags24. Probe6b830573 exits0 with presented1 and
reuse_fence1. Listener194/caller audit200/generation280 exports actual surface
12320769/seed1, payload5e446768, and real Qt paints matching RGBA81f61f2b twice.
The SFB callback invocation is still missing. The broader verifier stays false
because original HID callbacks stop at mask7, without pointer-up, despite four
Qt sends. This is a CALayer component result, not a Simulator GUI acceptance.

Direct finite helper waits reach ECHILD; the server-launched helper's transient
proc exit_code14 zombie is retained separately from returned waits and is absent
at the end. The corrected CA run's eight command trees also reach ECHILD.
The historical accepted subreaper had expired before entry, leaving server8752
parented by PID1. Normal shutdown adds adopted dead lifetimes8752/start1481349
and8767/start1481350 to the four historical7604/7619/8577/8633. No PID1 operation,
zero-zombie claim or natural original terminal wait is made. Candidate server
wait15 and host launchd wait9 are explicit owned cleanup.

Accepted425701eb/report0fe34c85/display-ofd-r7-prefix and its original overlay
are restored. Settled checks verify ten hashes,687 assets, real bridge23335/
start90527/socket/inhibitor, no live originals/tracers and those six zombies.
New accepted server19245/start11202280 belongs to persistent owned subreaper
19238/start11202264. No new helper zombie survives. A final accepted-owner Mach
control and post-control census pass. Bytes/reversible metadata return;
inode/ctime/process history do not. Candidate receiving remains retained/stopped.

Focused controller qualification passes32 tests with zero skips; streaming
wrapper checks pass2. No debugger is attached and no broad suite runs beside
bootstrap. Only this tracked note changes; all authored controls/evidence are
under the Status evidence root. Bootstrap and shared providers' source remain
untouched. No commit, further delegation, runtime metric or GUI clear follows.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Limited original lsd canary and retained rollback (2026-10-26)

Receiver 87938708 freezes the full paired r52 production set, retaining display
Indigo c14b8593 and 687 assets. Independent static review, ten-hash/environment
preflight and frozen f00466f6 rectangle/session controls pass. Three padded
1170x2532 payloads match full/patch/refusal checks and fresh Qt paints. These
manually serialized 24 authored pixels prove no original callback or Apple frame.
The earlier flags 8/refusal 45 component and ad-hoc fixture's expected 22/actual 45
control remain failed. Bit 0x10 requests a callback; the parked bbc60de2 input-bit
rationale is invalid because Submit masks ~0x18, and it remains unexecuted.

One finite original canary selects launchd_sim, notifyd, two cfprefsd jobs, both
genuine managers and lsd, with no UI jobs or debugger. Load exit 0 is followed by
register exit 137 in 63.052 s and unregister exit 137 in 63.083 s: my inherited rendezvous helper
requires the omitted IOSurface.Remote service. Unload exits 0 in 0.644 s completes. The
observation stops at +63.760s, unload at +127.489s, outer controller exits 1 in 132.038 s,
all below 600 s. Its raw stop_reason='not-loaded' is a stale default; load and
attempt receipts prove that original processes did run. Attempt 1/3 and the
one-canary release are closed; remaining numerical slots are not authorized.

Fresh original lsd ACCEPT and backend pid 8600/nspid 314/process 253/epoch 2/audit 550
join a read-only FD/main receipt with error 0/bound and lsd-specific valid 1.
Generic-main join remains 95, with no generic clear. Following operation 0 status copies
four bytes and replies 0/flags 0x20000001 during unregister cleanup, not the clean
observation interval. Positive identity/CDHASH and independent live lsd map/Linux
birth/opaque task witnesses are missing. The passive capture authenticates only
the original parent 8570 and an authored helper. No external userContainerURL,
registration repair, application record or SpringBoard lookup is claimed.

Two timeout helpers escape the server subreaper ancestry and add zombies 8577
and 8633 to prior 7604/7619. All provenance and the earlier PID1 intervention
remain explicit; waitpid used null status pointers and earlier proc 9/9/256 are
not returned wait statuses. No resumed PID1 action occurs. Owned rollback waits
server 7918/raw 15 and host launchd 7933/raw 9 as cleanup, restores 425701eb/report
0fe34c85/display-ofd-r7-prefix and verifies ten hashes/687 assets. New retained
server 8752/start 1481349 belongs to subreaper 8744/start 1481345. Stable census
has zero originals/tracers and four zombies. Inode/ctime/process history is not
restored. Candidate capsule/prefix remain retained and stopped. The real bridge
and inhibitor survive. All four GUI checks and runtime metrics stay unchanged.

Evidence includes report.md, canary-measured-summary.json, terminal rectangle
verification, fresh ACCEPT, selected raw backend interval and final census in
the Status evidence directory. Observer 4/4 and focused OFD 1/1 pass; no broad
suite was run alongside bootstrap and old suite receipts do not qualify this
live combination. Follow-up requires a new release and corrected finite
controller/helper lifecycle before pursuing the missing original witnesses.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Independent r9 closure review

The review accepts exact receiving/observer identities and the paired stateControl,
allObjectsForKeys: and nil installedApplicationWithBundleIdentifier: results on
c2044fa4. Returned-object contents and a lookup defect remain unproved. All three
READY-only sinks are censored-inconclusive for the r8 panic; no source site,
signed fatal result, panic absence or observer causation is established.
All 3/3 r9 attempts are closed, including the unarmed second attempt.

Correct timing scopes are W1 registration 900.043s/controller 956.873s/outer
959.481s; W2 failure at registration +83.729s/controller closure 114.930s; W3
registration 900.004s/observer 416.237s/controller 954.459s. W2 overwrote three
W1 teardown receipt families; earlier versions survive as hashes only. W3's
stale enabled2 cleanup failed; actual enabled3 cleanup succeeded about 162s later
with 30 actions, not immediately. These limits supersede earlier report wording.
All server terminal waits are cleanup SIGTERM/raw15, not natural panic exits.

Recorded rollback 425701eb verifies ten production hashes, server inode, retained
prefix/overlay and 687 assets, with zero originals/tracers/zombies and the real
bridge retained. Diagnostic capsule/prefix are stopped. Because lsd was omitted,
the next measured dependency is genuine LaunchServices registration and lookup,
after independent receiving and bootstrap's registration question. No additional
r9 capture, provider rewrite, metric or GUI acceptance is added by this review.
Full findings and evidence pointers are in the Evidence path above.


## Recorded startups never abort; late FrontBoard chain measured (2026-10-26)

Display r9 receives the frozen semaphore-panic diagnostic (server 59fdac2e on
the OFD composition, capsule c2044fa4, installed report 4ae3b9fa, new short
prefix display-sp9-prefix) after the handoff review verified all 534 diagnostic
payloads and the 23 rollback payloads. Three bounded original SpringBoard
startup windows run with the recorder sink bound to each live server and
mid-run liveness checks. The r8 abort never recurs: window 1 (900.003 s, no
debugger, 12 births) and window 3 (900.004 s, 11 births) both end with healthy
servers and readiness-only sinks; every parse is censored-inconclusive. No
signed wait result, source site or caller PC exists, request/thread/semaphore
owner remain UNKNOWN, and no panic absence is claimed. Window 2 closes early at
+115 s because the prepared controller's gdb argv names a host-repository
observer path invisible inside SpringBoard's mount namespace; the observer
attaches but never arms, detaches cleanly, the server stays healthy, and the
attempt is consumed. All three server terminal waits are owned-cleanup
SIGTERMs (raw 15), not natural results.

Window 3 finally measures the complete r8 late target on genuine startup: the
qualified observer (r8-retained DATA-visible bytes, c6bcfcd1) arms four
authenticated hardware sites on SpringBoard 4173 and records the stateControl
getter call at +417.371 s returning nonnull RAX 0x60000009c820,
allObjectsForKeys: entry at +483.060 s and return at +484.163 s with result
0x76ec4ac765e8, and installedApplicationWithBundleIdentifier: returning nil at
+490.593 s, then self-detaching with outcome following-returned. No frame,
application render or acceptance result follows; returned-object contents stay
unclaimed.

Two controller defects are recorded: window 2's teardown reuses window 1's
receipt names, overwriting those three receipts (window 1's versions survive
only as preservation-inventory hashes), and window 3's finally-block cleanup
keeps a stale enabled2 label and fails silently; the authenticated enabled3
cleanup (30 SIGTERM/SIGKILL actions on this round's own subreaper descendants)
completes it immediately. Three green suite-v1 observer qualifications (four
tests each), fresh prelaunch/preflight audits and the 19/19 parser tests
validate the round; no tracked implementation changes, so the existing 852-test
receipt stands. Rollback restores the prior composition in place: server bytes
f6a7f7d9 from capsule 425701eb with inode retained, installed report 0fe34c85,
retained server 6771/start 563024 on display-ofd-r7-prefix, 687 retained
assets, real power bridge 23335/90527, and a final census with zero originals,
tracers and zombies. All 3 of 3 windows are consumed, all four acceptance
checks remain false, and no PORTING gate or metric changes.

Evidence: `.cache/evidence/display-semaphore-panic-20261026-r9/report.md`.
The open question is whether the r8 abort correlates with the r8 composition
(used display-ofd-r7-prefix startup history, f6 server bytes); reproducing it
needs a separately authorized recorder window under its own qualification.

Co-Authored-By: OpenCode opencode-go/glm-5.3 <noreply@opencode.ai>
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Original server aborts before the getter and late FrontBoard call (2026-10-26)

Display r8 retains OFD capsule 425701eb, display-ofd-r7-prefix, its overlay and
the real r6 power bridge. No provider is installed and no prefix is created.
All ten hashes, 476 retained files, 211 symlinks, power unit/socket/inhibitor,
read-only original mount and parent MachServices keys/values pass preflight.
lsd stays omitted. The auxiliary lsd ticket remains separate.

The final registered interval is 2400.397 seconds. Original SpringBoard
3878591/start 2198101 reaches neither the authenticated stateControl hardware
sites nor the later allObjectsForKeys: entry/return. The actual failure is
Darling server 3203800/start 1923348 ending SIGABRT, raw Linux status 134, with
`semaphore_block` panic at embedded sync_sema.c:635. Its log's last write is
registration +420.591 seconds; that metadata is not an exact exit timestamp.
The triggering thread/request/semaphore state is unmeasured. The controller
misses the abort because it checks owner health only before/after its wait.
No healthy-server startup passage is inferred from its later client snapshots.

After the panic log, the final SpringBoard main snapshot waits in RBSConnection
_connection during assertion acquisition in FBSystemShellInitialize. A worker
waits for a synchronous XPC handshake reply. Queue ownership, payload, receiver
and reply are unproved. Two backboardd snapshots 1643.430 seconds apart show
identical HID-open request 70000 bytes at the same saved frame, ports 16139/5123,
four descriptors and 152-byte properties payload. They are orphan-client states,
not a new HID root cause or the separate LaunchServices/mapdb wait. No reply,
return or continuous call identity is proved. No application-list exception,
late FrontBoard result, original frame or GUI acceptance advances.

Attempts 1 and 2 stop before observer attachment: an orderly interruption during
registration after a generated escape error, then a QuartzCore readiness check
before dyld finishes mapping it. Attempt 3 fixes readiness and runs the bound.
All three attempts are preserved; no fourth runs. The new paired-return observer
passes four signal/int3/fault/decoy-thread/bounded-detach/image-refusal synthetic
cases before attachment. Existing stack/exception bytes stay unchanged; the
exception observer's prerequisite late return is never reached.

The original controller exits 0 in 2453.959 wrapper seconds, but unregister is 1
and unload's 0 accompanies a missing mount-namespace error. Seven exact original
SIGKILLs and later eight authenticated orphan-host SIGTERMs are cleanup, not
natural results. The failed owner audit and panic log are retained. Existing
start_display_native restores the same frozen provider/prefix, with no Apple
replay. Retain server 3884898/start 2474546 and real power
bridge 169321/start 1538949. Final audits prove zero originals, managed display
services and tracers, with all production/assets hashes unchanged.

The final literal suite passes 852 tests in 417.148 seconds,
using the retained private-tmpfs wrapper, fresh display-only roots, explicit host
GDB/SHELL and the coordinated kernel aux fixture fixes without editing/staging
them. The first suite's three new containermanager failures are a symlink-versus-
canonical fixture-root mismatch. Five focused tests pass with an explicit DATA
root before the second complete suite. Exact hashes, all failed attempts and
qualification provenance are retained. R7's WAL/cleanup component stays closed;
PORTING gate outcomes, metrics and all four acceptance checks stay unchanged.

Evidence: `.cache/evidence/display-frontboard-return-20261026-r8/report.md`.
The next question is the real request/thread/semaphore state that triggers the
server abort before the getter, with mid-run server-health checks in the next
controller. No provider/backend rewrite is undertaken here.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Received OFD client passes original WAL and cleanup, later return unmeasured (2026-10-26)

Display receives only bootstrap r40's frozen host kernel client 8a2a96f9 over
98906c79. New capsule 425701eb has 23 fully hashed, read-only payloads,
regenerated current artifact/composition metadata, unchanged loader provenance
and explicit receiving/rollback instructions. All nine other installed hashes
remain unchanged, including server f6a7f7d9 and both simulator adapters.
Startup and each original preflight verify all ten hashes, the read-only mount,
476 retained adapter/bridge files, 211 symlink targets and the real display-owned
r6 power bridge. Only xsim-display is operated on. Retain new short prefix
display-ofd-r7-prefix, the prior overlay and the old prefix/frozen rollback.

The third and last allowed window captures original SpringBoard's FrontBoard
connection preparing PRAGMA journal_mode=WAL;, then the same statement returning
ROW 100 and DONE 101. Both exact cleanup DELETEs return DONE 101 on that same
worker/connection. Both Darwin timed OFD command 93 calls acquire SHM byte 120
and return 0. All 46 captured lock calls return 0. BEGIN TRANSACTION also
completes. The actual header has versions 2/2, WAL and SHM descriptors exist,
and fdinfo records real OFD database and DMS read locks. This is display receiving
of an existing bootstrap fix, with no new backend implementation.

A later allObjectsForKeys: return is not measured. The SQL observer's final
main snapshot catches CoreTelephony _connect_sync doing an XPC endpoint lookup;
2.7 seconds later an all-thread snapshot has advanced to BKSHIDEventObserver
_lock_enableObservation, waiting for a synchronous BackBoardServices reply while
constructing the root window in _prepareBacklightServices. The first wait is
transient and the second is one pending-call snapshot, not a sustained failure
or returned error. No new root cause is assigned. The early stop after cleanup
SQL leaves startup/migration, getter and later FrontBoard return observation
incomplete. Mapdb logs during unload remain separate teardown evidence.

Two preparation mistakes consume the earlier windows. The first generated job
rebases parent-service values but leaves a stale dictionary key, so registration
fails. The second registers and loads original SpringBoard, but its GDB source
uses an unavailable checkout path in the target namespace and detaches unarmed.
The final controller fixes both issues, prechecks the canonical DATA path and
uses unchanged qualified observers. It observes 513.864 seconds after registration,
exits 0 in 579.635 seconds, and records no original fault. All SQL and stopped
observations precede cleanup. Unregister and unload return 0; unload takes
21.404 seconds. Seven exact pidfd SIGKILLs complete the final cleanup, separate
from natural results. Parent terminal status remains unmeasured. No fourth
window runs, no lsd job is restored and no held identity brief is retried.

The full literal unittest suite passes 842 tests in
417.626 seconds, through the existing private-tmpfs
wrapper with display-only synthetic fixtures. Final owner checks pass with zero
live originals, managed display services or tracers, unchanged retained assets
and real power bridge/inhibitor. No frame, GUI acceptance or metric advance is
claimed. Evidence: `.cache/evidence/display-ofd-receiving-20261026-r7/report.md`.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original SpringBoard waits on SQLite after nonnull stateControl (2026-10-26)

One original window starts only xsim-display and its display-owned real power
bridge. It retains provider 8249ce4f, display-state-control-r3-prefix, its overlay
and the generated lsd omission. Original SpringBoard PID 290/start 1556728,
Darwin PID 69, returns stateControl 0x600001063f20 on its main thread. Original
backboardd replies to request 40274 with memory-entry port 125703 and length 6,
after entry creation returns 0 with size 4096. This repeats the bounded getter
result and establishes no frame.

At getter +219.101 and +255.002 seconds, all-thread snapshots place the main
thread in FrontBoard allObjectsForKeys:, waiting through dispatch_sync and
kevent_id during SBApplicationController initialization. Worker 1804 is in
SQLite's busy handler. At +525.800 seconds, hardware capture authenticates SQL
PRAGMA journal_mode=WAL;, connection 0x7f8398f056c0, retry count 530 and queue
com.apple.baseboard.sqlite.database. Its Pager's xLock pointer is original
SQLite dotlockLock at VM 0x4a5d0. The reused unixLock observer refuses its
UnixFile/FD interpretation. Directory path, requested lock, result/errno,
backend and holder remain unproved. This matches bootstrap r38's pre-fix
WAL/dotlock scope on the same canonical provider and host kernel. R38/r40 already measure OFD and timed-OFD
fixes on bootstrap; those fixes are not installed here. Request a coherent frozen
provider for separate display receiving. No new kernel repair or display
host-service defect is assigned.

The window lasts 1165.261 seconds, including 601.643 seconds after the getter,
with all measured tuples preceding cleanup. The exception observer sees zero
throws for 217.478 seconds; no original exception is logged later. The r5
teardown-overlapped exception does not recur. CAContext registration, transaction
transfer and original pixels remain unmeasured. Three SQLite attempts preserve
two pre-arm alias/namespace refusals and the partial capture's layout refusal.
The first stack snapshot survives a command-receipt basename collision; a
separately named second capture exits 0. Qualified observer sources are unchanged.

Controller exits 0 in 1266.118 seconds. Unregister and unload exit 0; unload takes
28.809 seconds. Seven exact cleanup SIGKILLs remain separate from natural outcomes.
The final full suite runs 838 tests in 390.906 seconds, verdict `OK`, with
private tmpfs and display-only synthetic exec. Earlier attempts retain a pre-test
refusal, a fanotify-fixture failure, and a reused-directory error plus two timing
failures. The six preference observer tests and 29 tests in the other affected
modules pass in isolation before the final run with fresh evidence roots.
No production/test source is changed here; unrelated edits remain unstaged.
Final audit verifies ten hashes and 16 inherited log hashes,
with zero live originals or tracers. No second window, provider change, PORTING
gate, metric or acceptance check advances.

Leave xsim-display running with server 107/start 1539722, read-only mount helper
93 and power bridge 169321/start 1538949, unit
xsim-display-post-getter-r6-power, its power/power.sock and logind inhibitor.
The prefix and overlay remain unchanged. Full commands, hashes, failed attempts
and the static analysis of later CA calls are in the evidence report.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Power bridge connected: original stateControl returns nonnull (2026-10-25)

All three r5 windows run on xsim-display with the same prefix, provider 8249ce4f
and server 3227/start 903320. The server was restarted with `--iokit-power-bridge`
pointing at a display-owned copy of the logind bridge (PID 1307869, own unit,
socket and inhibitor). Original backboardd logs "startup complete" in all three
windows, and no SystemWake `_lock_systemPowerConnection` assertion appears. The
bridge records backboardd's IOKit user clients.

Windows 1 and 2 then stall in data migration. Datamigrator's first wrapper
(00LaunchServicesMigrator) never finishes while original lsd respawns about every
70 s. Each lsd generation gets container error 98 for its system container path.
SpringBoard waits in BKSSystemShellService check-in. Window 2's driver died with
a cancelled dispatch, so its originals were cleaned up afterwards with the same
sequence (`attempt2/orphan-cleanup-exit.json`).

Window 3 omits only the generated lsd job. Migration completes in 1755.23 s, and
backboardd releases SpringBoard's check-in. The unchanged getter observer records
mainDisplay 0x600000a1c090 and **stateControl 0x600002b0e030 (nonnull)**. The
server observer folds in the steps before it: request 40274 for display 1, then
mach_make_memory_entry_64 returning 0 with size 4096 and port 64299, then reply
40374 carrying that port with length 6. SpringBoard later throws in
`-[SBApplicationController _loadApplications:remove:]` after com.apple.lsd.mapdb
lookups fail. That happens inside the unload interval, so it is not a clean
post-getter result. The last Qt frame is black. Driver exit 0, unload exit 0, eight
recorded cleanup SIGKILLs. The final owner audit passes with ten provider hashes,
zero tracers and zero live originals. All four acceptance checks remain false.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original backboardd power assertion precedes the getter (2026-10-25)

Three original windows run only on xsim-display, retaining the coherent
8249ce4f provider, display-state-control-r3-prefix and its sibling overlay.
The final driver exits 0 in 482.307705 seconds, with a 429.023515-second
registered window. This is lifecycle completion, not getter passage.
Original SpringBoard 1228/start 821800 and backboardd 1230/start 821840
have authenticated mapped Apple images. The four required SpringBoard images
also match x86_64 UUIDs and live Mach-O headers. CA_FORCE_LOCAL_SERVER is absent.
Both existing qualified observers arm four hardware sites without requalification.

Original backboardd starts its genuine CAWindowServer with LCD geometry
1170x2532 and scale 3, then executes SystemWake's original int3 at VM 0x53d8.
Its log names registerForSystemPowerOnQueue:withDelegate: and the failed
_lock_systemPowerConnection != IO_OBJECT_NULL condition. Saved instruction
bytes, canonical image hash and mapped inode match. The first generation exits
SIGTRAP; its replacement also exits SIGTRAP. First SpringBoard exits 255.
Neither getter nor server observer hits a target site. No current getter,
40274/40374 transaction, memory-entry return or client mapping is measured.
The historical nil stays unresolved, with no newly assigned kernel cause.

The measured display server launch omits XSIM_IOKIT_POWER_BRIDGE. Existing
provider startup source defines that omission as withholding the IOKit main
port. This identifies a missing original-run prerequisite, without claiming a
directly sampled IOKit return or the historical getter's cause. The existing
real logind bridge must be connected before a later server start. No fourth
replay, backend implementation, provider change or new prefix occurs here.

The first two windows fail in collection/setup. The first requests image
proof before QuartzCore is mapped; the second cannot load the getter script
through its host-only path. Their original runs, errors and observer cleanup
remain recorded. Both also inherit old job-log paths. Exactly 446 bytes from
this round's authenticated backboardd are preserved and removed from one old
stdout log, restoring its prior SHA. Final audit verifies all eighteen prior
log hashes; prior metadata times are unproved. The final configuration audits
all job output paths into display ownership. The evidence retains additional
refused helper/recorder commands and all three windows as one exhausted budget.

Final unregister/unload exit 0. Explicit survivor cleanup signals stay separate
from natural exits. The unchanged server 60/start 762177 survives, all ten
provider hashes match, no live original/managed process remains and all task
tracers are zero. Eight live baseline and 21 defunct processes remain, including
GDB helpers. Final explicit-prefix launchctl health exits 0. No production
source or tests change and no test suite is rerun. All four acceptance checks,
PORTING gates and metrics stay unchanged. This round does not meet its getter
target. Full commands, timings, DMG/provider hashes and limitations are in the report.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Current coherent state-control component qualifies; original getter stays open (2026-10-24)

Display adopts coherent production d3e03571 through normalized frozen 8249ce4f,
installed report 6477baad, in display-state-control-r3-prefix and its sibling
overlay. Parent's two original QuartzCore local-CA components return nonnull
stateControl and original displayState 0, client exit 0. Their driver exits
remain 1, in 35.260357 and 37.764085 seconds, because both temporary job removals
report ENOENT. Independent inventories authenticate their absence. The v1
runner, first-attempt artifacts and source-ready pins remain unchanged.

The qualified forwarding observer records task 259, input size 6, address
0x745271e78000, permission 0x500003, parent 0 and initial port 0, then result 0,
output size 4096, port 18947 and errno 0. Separate reply 40374 carries port
0x4a03 and logical length 6; map returns 0 and received bytes are 000100000101.
Requested source address and two read-only aliases share offset 0 and inode
152022, with one writable shared alias and unmap 0. Local server and client are
the same process/task. This is a shared-backing snapshot, without cross-process,
mutation, lifetime or general XNU conformance proof. Source bytes and the
getter's internal reader are not independently sampled. Six wire bytes and
the rounded 4096-byte entry output remain distinct.

The after-observed audit preserves transient per-user launchd 362; the separate
settled audit preserves transient host iokitd 458. Both disappear naturally
without signals. Final-precommit audit passes with eight live processes, no
zombies or new identities, server 89/start4949965, all ten hashes unchanged,
all task tracers zero and runtime mount/log state intact. Explicit-prefix
launchctl health exits 0; host iokitd status -11 remains a baseline observation.
Startup helper 108 also naturally disappears. No exact nine-process baseline
equality is claimed. Both viewers used Qt offscreen and were terminated after
the client; neither attempt has frame.json/frame.png. No visual capture, frame
count, original pixels, app or GUI acceptance is established.

The evidence-only receiving package is
/mnt/DATA/xsim-linux-cache/display-state-control-r3-receiving-v1, manifest
aa02cd00167c90bc0e9271d676950f9bac2e534580674afb48c852a13de324ed. All 312 payload hashes,
exact inventory, 0444 files and 0555 directories verify. It carries the unchanged
88e82b8f getter observer, exact stable source/import closure and qualification,
component evidence, failed audits and preserved contract stops/scope deviation.
It requests no provider installation. Six host getter tests, one forwarding
signal test and three packaging tests pass in their recorded preparation runs;
the coordinator owns the full integration suite. This writer ran no container,
prefix, test suite or commit operation and changed no Apple file.

The four-site getter observer measures the original caller/getter sequence
only. Current original SpringBoard's getter/backend/backing tuple remains
unmeasured. No SpringBoard passage, stopped-work retry, backend fix or
acceptance clearance follows. Parent owns the commit and final postcommit
health audit. All four acceptance checks remain false.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Display-list status corrected; state-control component still fails (2026-10-24)

Bootstrap r28 proves that original Preferences' CASGetDisplays completes. Its
current request 40231 reaches original backboardd's handler, reply 40331 reaches
the client, and the API returns 0 with identical 299-byte server, client and
API-output bytes, SHA 48703ba7. The former Status is stale. Bootstrap r25 also
directly proves original backboardd's named Core Animation check-in and port-set
membership. Neither component proves state control or pixels.

The later original SpringBoard lifecycle in r13/r14/r20 is retained without an
inferred backlight clearance. The earlier direct getter capture remains
SpringBoard 3096012/start 5978537 on bootstrap's provider a365f493, mainDisplay
0x6000035f0250 followed by stateControl 0 at BacklightServicesHost VM 0x683e.
The later application-list exception and scene/control frames do not directly
sample that getter. Bootstrap receives the still-open classification and owns
metrics reconciliation; display edits no inventory, ledger or PORTING file.

Two fresh original-library controls run only on xsim-display's retained
provider 7540acf7, prefix display-handoff-prefix-v3 and server 132/start 885549.
The frozen probe b972d57b calls original QuartzCore 548b9d4a through a genuine
original local CAWindowServer and the real SFB listener. CA_FORCE_LOCAL_SERVER
is explicitly component scope, with no original SpringBoard or backboardd run.
Both controls get one LCD display, then a nonnull mainDisplay and nil
stateControl, client exit 11. Drivers exit 0 in 29.935807 and 28.706826 seconds.
Each freshly authenticates five original mapped images by map_files hash and
canonical fstat identity. The runtime stays read-only.

Before the second control, the unchanged forwarding observer passes its focused
synthetic refusal/errno, SIGRTMIN+1, handled int3 and genuine SIGSEGV test, one
test in 1.251038 seconds command time. Frozen observer cb9a2013 forwards the
original six-byte mach_make_memory_entry_64 request with task 259, permission
0x500003, parent 0 and initial output port 0. It returns KERN_NOT_SUPPORTED 46,
size 6, port 0 and errno 0; original stateControl then returns nil. A separate
40274 request repeats the refusal and receives complex reply 40374, Mach
result 0, one null port descriptor, disposition 17 and length 6. The first
control has no observer and reproduces the same nil getter/null reply.

This measures a kernel-owned refusal on display's older provider, not the
cause on bootstrap's different composition. backend-comparison.json pins full
installed server/kernel/adapter hashes against frozen bootstrap d3e03571 and
the qualified memory-entry release f9badbb4. Display's old adapter forwards
without private-memory conversion. Release f9badbb4 measured a real nonnil
original stateControl and shared six-byte mapping; bootstrap inherits its
conversion/retry contract through integrated v80, with later changes recorded
in the frozen provenance and binary disassembly. The receiving prerequisite is
authentication of the exact current coherent composition and a directly
measured current getter/backend tuple. Display's old refusal assigns no current
bootstrap cause and requests no replay or adoption in this round.
The bounded handoff changes no stopped kernel work. XNU f6217f89,
osfmk/mach/memory_object_types.h:443-445 and
osfmk/vm/vm_memory_entry.c:740-748 identify data-address/shared-range flags and
non-copying extraction. No display-host omission is measured, no fix is made,
and there is no new provider handoff. All five frozen component manifests,
726 payload hashes, read-only modes and exact file inventories verify.

The source-ready set is empty. Existing probe, observer and focused-test hashes
are in source-ready.json. The assigned 608-test integrated baseline is retained;
display does not repeat the full suite while peers edit sources. Post-control
inventory exactly matches entry, nine live baseline processes, one existing
defunct gdb helper, zero tracers and all ten installed hashes unchanged. Both
temporary service jobs, viewers, clients and sockets are removed. Persistent
server, mounts, configuration and provider remain intact. Final explicit-prefix
health and inventory commands are recorded beside the report. No Simulator
acceptance check passes and no original SpringBoard passage is claimed.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original CA startup return-site correction qualifies (2026-10-24)

Evidence is `.cache/evidence/display-ca-startup-site-correction-20261024-r1/report.md`.
Fresh read-only disassembly, original instruction bytes and chained selector
fixups authenticate `_detectSimDisplays` at call `0x268273`, returning to
`testb %al,%al` at `0x268279`. Original QuartzCore remains SHA `548b9d4a`.
Call `0x2682a6` instead sends `_detectDisplays`, an empty method on this image.
Its following `0x2682ac` is a shared join. The helper mislabeled that join as
the sim-display return, and the contract text mislabeled `0x2682a6` as the
sim-display call. The helper now uses `0x268279`; the historical interpretations
are annotated below and their raw evidence is unchanged. Low AL holds the observed Boolean result.

Bootstrap r25 already measured original backboardd in genuine launchd_sim
context returning true from render startup and `_detectSimDisplays`, checking
in `com.apple.CARenderServer` with result 0 and receive name 46087, then
successfully moving that right into its port set. This display correction
consumes that evidence without another original replay or attachment. Current
Preferences' receiver, dispatch and reply remain unjoined.

The unchanged `tests/test_display_ca_startup_observer.py` passes on explicit
xsim-display fixtures, one test with both fault and bounded-interrupt cases,
zero skips, 0.712 seconds inside unittest and 0.768282 seconds command time.
It covers SIGRTMIN+1, SIGUSR1, int3, all fifteen synthetic sites, check-in
failure 1102/success 0, SIGSEGV/SIGINT and clean detach. No literal-offset test
is added. Atomic `source-stable.json` publishes ready=true and corrected source
SHA `06187c5bc8c07baa43639a1f78916105fbbe1a3796e0d4bb4d8b16d9ff2fa499`
before documentation edits. Kernel r2 owns the full-suite run; display does not
repeat it. Static image qualification and synthetic observer qualification
remain separate from original runtime evidence.

Read-only checks retain server 132/start 885549, explicit prefix
`/mnt/DATA/xsim-linux-cache/display-handoff-prefix-v3`, its sibling overlay,
provider snapshot `7540acf7` and installed report `8983064a`. All ten installed
hashes, live executable, pid marker, persistent log FDs and read-only runtime
mount verify. Explicit-DPREFIX `darling shell /bin/launchctl list` exits 0 in
0.264662 seconds. The inventory exactly matches entry, nine live baseline
processes and the existing defunct gdb helper 474/start 921201, with zero
tracers. The first audit's wrong report-path assumption is preserved before
the successful corrected read-only audit. No provider, prefix, server or Apple
file changes. Blocker, Status Evidence, PORTING gates, metrics, all four false
acceptance checks and the kernel signing stop are unchanged.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Original local CASGetDisplays receive and reply control passes (2026-10-24)

Evidence is .cache/evidence/display-casgetdisplays-20261024-r1/report.md and
trace-summary.json. The untraced original-library control exits 0 in 44.124
seconds and returns one LCD CADisplay and the same object as mainDisplay.
One separately qualified four-site hardware capture measures original
QuartzCore request 40231, handler receive/dispatch, reply 40331 and client Mach
result 0. Same-task container PID 435/start 918319, Darwin PID 83, sends from main TID 435 to
receive right 12291 on original render TID 439. The request header changes from observed
size 0 before send to 36 at the handler. Reply send-once 12547 reaches client
receive right 1539 with the same 299-byte OOL binary plist, SHA 48703ba7. Original
CADisplay parsing then succeeds. These are local-control identities, not
Preferences' backend route or a join for its old app-local right 7427.

No display adapter omission is measured and no provider changes. The query
probe only gains real endpoint observations and a default-off authentication
hold. The observer first passes synthetic SIGRTMIN+1, handled int3, four sites,
OOL capture, fault delivery and detach. There are two original-library controls
and one original attachment. The generic raw observer label stays incomplete
on the control's normal exit 0; four authenticated sites and empty scopes are
asserted separately. Live map_files hashes and canonical fstats match. Existing
server debug logs corroborate the thread/RPC sequence but lack message IDs and
port translation. Original Preferences' r23 observer-associated wait change
still proves no natural successful reply.

The evidence/observer handoff is /mnt/DATA/xsim-linux-cache/display-casgetdisplays-evidence-handoff-20261024-r2.
Manifest SHA 7bedeb429d5036d4de06fa82735f4adabe299be1b3dcb935669e74feb58a749f; all 726
payloads verify, every file 0444, directory 0555, no symlinks or extras.
receiving.md has nine numbered steps covering SFB versus CA service routing,
original render-thread/check-in/port-set prerequisites, the current bootstrap
log join, qualified observation and delivery/dispatch/extraction distinctions.
It requests no provider installation or unnecessary new original replay.
The first packaging attempt's root-owned synthetic-file PermissionError and
partial directory are preserved; the second packages as root on xsim-display.

Entry had only sleep PID 1 and read-only FUSE PID 25. The retained .init.pid named absent
PID 162, proved before preservation. After all ten hashes authenticate, one
startup restores server PID 132/start 885549 on display-handoff-prefix-v3 and its
same sibling overlay, provider 7540acf7/report 8983064a. Both server output FDs
have a persistent regular-file sink on DATA; DSERVER_LOG_LEVEL=debug is active.
The server is intentionally retained. All 448 repository tests pass, zero skips,
in 213.711 seconds, with every container fixture confined to xsim-display. One
test's hardcoded bootstrap container now honors the existing owner environment.

Final explicit-DPREFIX darling shell /bin/launchctl list exits 0 in 0.346 seconds.
Final audit has nine live baseline processes and one defunct gdb helper,
PID 474/start 921201 under PID 1. No live round process, original runtime client,
tracer or round socket remains. All ten hashes, server identity 132/start 885549 and live executable hash,
pid marker, persistent output FDs and read-only runtime mount verify. Bootstrap,
aux and their prefixes were not operated. Kernel r6 remains stopped without
retry, rephrasing or adoption. No PORTING gate or metric changes, and all four
Simulator acceptance checks remain false. Executor OpenAI gpt-6.1-sol.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Frozen partial-rectangle handoff is ready for bootstrap (2026-10-23)

All three measured questions pass. The final primary records are
.cache/evidence/display-partial-rect-20261023-r1/synthetic-r3/verification.json
and ca-r1/verification.json beside it. Fourteen focused tests pass without
skips in 3.848 seconds, command 3.918 seconds. The original-process question
remains the accepted listener's refusal of backboardd's fourth nonzero-origin
update followed by backboardd's death. The listener repair is qualified here
as a component; bootstrap must measure its effect on the original processes.

Frozen handoff directory:
/mnt/DATA/xsim-linux-cache/display-partial-rect-host-handoff-20261023-r2

Manifest SHA-256:
4809c9d6aedcd3b14864a31f5ddf853f72ef8046ba201f2c18c3b0fafc4ea844

Listener SHA-256:
020db8282fa251aa65aa50675087fc1d2a87a952eeaa7854a20db027edc14aae

The 103 payloads pass tools/verify_snapshot.py and a separate exact-mode and
file-inventory check. Every payload is 0444 and every directory 0555, with no
symlink or unlisted file. The executable receiving change is display/sfb-listener,
replacing binary 0e2d2771 from source cbcd8e12; its handoff metadata also changes.
XsimIOSurface.dylib remains 076fb4fb. The snapshot includes the exact source,
probe, tests, build commands, raw received frame bytes, Qt paint records,
failed setup attempt, successful controls, original image hashes and inventories.
receiving.md gives six numbered bootstrap steps. The proposed PORTING row is
.cache/evidence/display-partial-rect-20261023-r1/proposed-porting-row.md.

The final audit is final-audit-r3/verification.json in the round evidence. It
retains server 164/start 128354, display-handoff-prefix-v3, all ten installed
hashes, the same ten live processes and ten existing defunct children, no
tracer and no round process or socket. The display provider stays 7540acf7;
bootstrap's chosen newer provider still needs its own replay on a new owned
prefix when it adopts the changed listener. All four Simulator acceptance
checks remain false. The CA control's identical red payloads do not establish
a distinct color update, and this round establishes no cause for backboardd's
exit. Implementation and commits are OpenAI gpt-6.1-sol.

## Complete recorder replay confirms the rectangle gates (2026-10-23)

The inherited first successful synthetic wrapper did not save Xvfb's display
number stdout. That recording gap is explicit in the initial frozen package
b71cb952, which remains read-only and preserved. The corrected recorder saves
the exact Xvfb command, stdout, stderr, exit code and elapsed time, together
with the Qt environment. The primary synthetic-r3 replay exits 0 in 103.058
seconds. Listener 3378 again serves five lifetimes without restarting, rejects
the four unsupported presentations and dead callback truthfully, and exports
the same three payload hashes. Independent byte and Qt paint checks pass again
with zero changed bytes outside either accepted patch. No production source or
binary changed for this repeat. The final audit again matches every live and
defunct baseline identity and all ten installed hashes, with no tracer or
round process/socket. The final handoff uses synthetic-r3 and the unchanged
ca-r1 control. The prior successful synthetic-r2 record stays preserved.

## Original Core Animation identity and Qt paint control passes (2026-10-23)

Question (c) passes in ca-r1 on the same corrected listener bytes 020db828.
The existing original-framework client, Darwin PID 3324/generation 3185, exits
0 in 21.212 seconds. The driver exits 0 in 31.094 seconds. Original rendering
waits return true in 0.129604097 and 0.312819134 seconds, with committed, updated
and rendered counters reaching 1/1/1 and 2/2/2. One listener, PID 3322, accepts
three full presentations and then both tuples (0,0,16,16) on the first actual
surface at seed 2. It exports all four and releases the client's seeded canvas
on death, without restarting.

A passive capture checks all four payloads against the listener's actual source
records and Qt's receives and completed fresh paints. Every payload is 47c34cee
and every decoded RGBA image is b2275b99, the earlier original identity-control
image. The final saved PNG also matches. Both diagnostic draw callbacks run,
requesting red and then blue, but this capture does not receive a distinct blue
endpoint. This control proves identity completion and the Qt paint path only.
The independent synthetic run proves that distinct nonzero-origin updates copy
exactly the requested pixels. No original runtime screen or input result follows.

Evidence is .cache/evidence/display-partial-rect-20261023-r1/ca-r1/verification.json.
Fresh disk hashes retain original QuartzCore 548b9d4a, simulator SimFramebuffer
3e04c243, host SimFramebuffer e0e4c671 and runtime IOSurface 19228dac, with
CoreGraphics and Foundation hashes and loader logs also recorded. The runtime
DMG SHA is inherited from the authenticated read-only mount. No Apple file was
changed. Nine exporter tests now also prove that a refused rectangle writes no
transport bytes, an incomplete payload transfer is terminal, and an unlock
failure returns a terminal failure. The four Qt and one display-mode tests
remain covered. The full suite is intentionally not run while other owners
are live, as the brief requires.

The post-run read-only inventory exactly matches the ten live processes and ten
existing defunct children. Server 164/start 128354, prefix display-handoff-prefix-v3
and all ten installed hashes remain unchanged. Managed removal commands return
1/ENOENT as in the prior accepted control; the raw results are retained and no
managed fixture survives. All three measured questions now pass. The corrected
listener can be frozen for bootstrap's own adoption and original-process replay.

## Captured progress rectangle and listener regressions pass (2026-10-23)

The receiving capsule proves the fourth presentation reuses a full 1170x2532
BGRA surface, stride 4864. The same surface ID appears in its full seed and
its fourth request. The identity helper now copies identical bounded rectangles
from the same source coordinates into the seeded canvas, including nonzero
origins. Full presentations still copy row padding. Different rectangles,
out-of-bounds rectangles, unknown flags and updates before a full seed remain
unsupported. Source and canvas layouts must still match.

Live attempt synthetic-r2 exits 0 in 100.887 seconds on xsim-display. One
listener, Darwin PID 3271, serves five client lifetimes and retires all five.
The synthetic original-framework client, PID 3273/generation 3103, creates an
actual full-size IOSurface through the existing parent host bridge. Its fourth
request carries (226,1230,718,12) twice, flags 24, and exports 0. A passive
byte-for-byte capture records the exact payload forwarded to Qt. Every payload
byte matches the expected canvas. The rectangle changes 25,848 color bytes,
and zero bytes outside it. Alpha stays opaque. The subsequent origin patch
changes 768 bytes and preserves every other byte, including row padding. Qt
records a successful fresh paint for all three accepted transport frames, and
the final saved PNG independently matches the final canvas pixels.

Four unsupported presentations return original SFB error replies carrying
ENOTSUP 45. The same connection then presents and destroys its current
swapchain successfully. A dead callback receives EINVAL 22. Abrupt client exit,
sequential clients, live-client EBUSY, expired sessions and an old swapchain
retain their existing behavior. Received descriptor and fence cleanup stays
with mach_msg_destroy. A rejected validation writes no Qt transport bytes;
a backend failure or failed stream transfer remains terminal. The local XNU
reference defines ENOTSUP at bsd/sys/errno.h:146.

Evidence is .cache/evidence/display-partial-rect-20261023-r1/synthetic-r2/verification.json.
The measured listener SHA is 020db8282fa251aa65aa50675087fc1d2a87a952eeaa7854a20db027edc14aae,
source 826ceaec8c40cd7415bbbcd60414fcada23e22947e8aef97dcc1437de3f23d1b.
The post-run inventory exactly retains the ten live processes, ten existing
defunct children and server 164/start 128354, with all installed provider
hashes unchanged. Questions (a) and (b) pass; question (c), the unchanged
original Core Animation client on this listener, is next. No handoff is frozen
yet, and no original backboardd or SpringBoard ran in this container.

## Indigo model waits for completed registration (2026-10-22)

The unchanged 376-test bootstrap suite failed one Indigo host-model assertion,
ten retired clients expected and eight observed. Its frozen failure manifest
`f6bdc2847eb53156ccb5fac65e3f25d163bc853628baa8ef55866df343f81d7b`
and all 11 read-only payloads verify with no extras. The model fixture,
Python test and production bridge source hashes matched the pre-change tree.
The six isolated tests passed in the supplied record. Its first two sequential
clients were printed as accepted by the model, then refused by the bridge as
no longer live send rights. The original run did not retain its compiled model
or PID/start identity. Its concurrent migration does not establish a scheduler
cause or a production bridge fault.

A model-only barrier after Mach receive copyout and before bridge validation
reproduces the exact eight-versus-ten assertion with unchanged production
source. The driver saw a send name, declared registration accepted and killed
the client before the bridge requested death notification. The production
bridge correctly refused that dead right. There was no accepted client to
retire. XNU makes reply-right names during copyout at
`osfmk/ipc/ipc_kmsg.c:3383-3392`, separately from a dead-name request. Its
`osfmk/ipc/ipc_right.c:587-622` rejects the already-dead name for this request,
and `:710-730` accounts for the notification reference when a watched right
later dies. The user's read-only clone remains clean at
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, tag `xnu-12377.1.9`.

The model now waits for the client's actual death watch and the bridge's next
idle receive. That point follows target replacement and the previous client's
release. The two-second limits stay unchanged and use a monotonic clock.
A forced-copyout subclass pauses all eight sequential registrations before
validation and proves a copied-out name is not completed registration. It then
runs all six lifecycle checks. Both schedules retain ten retirements, 13
accepted registrations, two refusals and two replacements, and require all
send, dead-name, receive and port-set rights to be released on exit.
The separate replaced-client-death discriminator still finds one named
reference in superseded v1 and zero in v2. No production source changed.

The original deterministic reproduction fails with eight retirements. The
new regression before the synchronization fix fails three assertions. After
the fix all 13 focused tests pass. The full command
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display python3 -m unittest discover -s tests`
passes all 383 tests without skips in 139.368 s, wrapper 139.866 s. Its 617-file
source inventory is unchanged before and after. The established `/usr/bin/python3`
3.12.3 interpreter and display-owned synthetic observer fixtures were used.
Bootstrap's observer/getter files remain unmodified by display.

Every model run now retains its source copies, build artifacts, source and
artifact hashes, command, PID/start, exit code, stdout/stderr and elapsed time
under `.cache/large`. `XSIM_INDIGO_MODEL_EVIDENCE` can select its evidence
subdirectory. The early 152-payload test diagnostic is
`/mnt/DATA/xsim-linux-cache/display-indigo-model-sync-diagnostic-v1`, manifest
`44ec83de61cde07dbdadd1cf7564bd13bdf42a82107b9633cfdbb3aac7a5f1c8`.
All files are read-only with verified hashes and no extras. It requires no
provider adoption or receiving installation.

The final measured live control uses the exact frozen production bridge
`58441f0a`, listener `0e2d2771 --display-name LCD`, IOSurface `076fb4fb`, and
unchanged CA/Qt controls in existing `display-handoff-prefix-v3`. Driver exit
0 in 156.675 s. Original SimulatorClient/SimulatorHID registrations reach one
bridge, Linux 3490331/start 5928164, Darwin 3027. Four registrations are accepted,
one replaces a live client and three clients retire, releasing their two real
dead-name references. Two original HID clients receive real Qt key down/up and
touch down/up with callback mask 15. Eight events are delivered and four with
no registered client are truthfully undelivered. All four receive-status
reads find empty queues and the same port table, 13 names, eight sends, six
receives, one port set and zero dead names. Original CA red `b2275b99` and blue
`d4ec48e2` reach Qt with completed paints, diagnostic 0 and stale 0.

Before both the suite and live controls, inventories match the prior terminal
owner. Final cleanup again has the same ten live processes, the same ten
existing defunct children, server 164/start 128354 and TracerPid 0 throughout.
All ten installed hashes match provider `7540acf7`. The two intentional client
SIGKILLs verify PID/start, exact command, mapped image and its hash before the
signal. All three managed removals return 1 with "No such file or directory";
these raw results are retained. Final inventories show no managed fixture
process, and host/container checks show both owned sockets absent. No server
was restarted, provider installed or prefix created. Only xsim-display was
operated, and no original SpringBoard or backboardd ran.

Evidence is `.cache/evidence/display-indigo-model-sync-v1/summary.json`.
No boot gate or PORTING row changes, and no metrics clearance follows from
this test fix. All four acceptance checks remain false. Bootstrap can rerun
its complete suite with the corrected model, while its original getter work
continues independently. No new provider is offered and the unqualified
kernel candidate stays unadopted. Implementation is OpenAI `gpt-6.1-sol`,
with Anthropic `claude-opus-5-5` production bridge code preserved.

The complete 609-payload capture is frozen at
`/mnt/DATA/xsim-linux-cache/display-indigo-model-sync-capture-v1`,
manifest SHA
`0a3975597e8a97437169a9d1920fe705783fa1a7f9ed5ef2f095053e6372925f`.
Every payload SHA and read-only mode verifies, with no unlisted files.

## Original display-state query reaches an unsupported memory-entry call (2026-10-22)

The frozen bootstrap diagnostic capsule was verified first, including its 39
read-only payloads, full hashes and absence of extra files. Its manifest SHA is
`7878beb2820dc67f392201dad5f8f2d92a16d62e4d21b4ea20d7550063e90c41`.
Raw capture 2 and the original selector references confirm the chain
`+[CADisplay mainDisplay]`, `-stateControl`, `-displayState` before the stored
nil control assertion in BacklightServicesHost. The assertion's entitlement
text does not prove an authorization denial. The capsule does not contain a
complete original SpringBoard environment, so this round does not claim to
reproduce its production client path. Its capture 1 debugger failure remains
part of the input evidence.

Only xsim-display ran. Its existing `display-handoff-prefix-v3` keeps provider
`7540acf74a2b6bfc09b67df22f376de60c142974a3cf3eb2bce9546baf5825d1`
and server 164/start counter 128354, executable
`1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4`.
No runtime provider was installed, no prefix was created and no server was
restarted. Bootstrap's provider `a365f493` and server `21c09915` differ, as do
its kernel facade, both adapters and mldr. Full before/after hashes and the
comparison are in the evidence. This old-provider component does not establish
the cause of the assertion on bootstrap's newer provider.

New owned `ca_display_state_probe.c` calls original QuartzCore `548b9d4a` and
records the main display separately from its state control. It never calls
`displayState` on nil. The ordinary client returns nil displays and nil
mainDisplay, exit 10 in 24.414 s. Creating a real original local render server
without forcing the client route also returns nil mainDisplay, exit 10 in
24.813 s. These results do not identify SpringBoard's server route. With the
original `CA_FORCE_LOCAL_SERVER=1` option, the client sees LCD, id 1, device
name `xsim-linux-display`, but stateControl returns nil, exit 11 in 19.610 s.
This is an unentitled owned framework client. No caller policy or entitlement
was changed and the force option is not a proposed SpringBoard fix.

A diagnostic observer forwards `mach_make_memory_entry_64` exactly once and
preserves its arguments, in/out values, result and errno. Before use it passed
a synthetic refusal/errno control, SIGRTMIN+1, an actual breakpoint trap, then
SIGSEGV. It does not attach a debugger or interpose an Apple getter. Two
measured original-framework observations are preserved. In the second, client
Linux 1668060/start 5510615, Darwin 2721, TracerPid 0, the original stateControl
call causes QuartzCore's `Shmem::port()` to call the kernel API with task self
259, size 6, original state address `0x7de02a896000`, permission `0x500003`,
parent 0 and output port initially 0. It returns KERN_NOT_SUPPORTED 46,
size still 6 and port 0. The original stateControl returns nil. The probe
exits 11 in 25.497 s. No unsupported error is converted to success.

A separate read of the original GetDisplayStateShmem wire contract repeats
the same failure. Request `0x9d52`, display id 1, is 36 bytes. `mach_msg`
returns 0, with a 56-byte complex reply `0x9db6`, descriptor count 1, a null
port descriptor with disposition 17 and shared-memory length 6. Transport
success does not supply a usable state object. The raw words, ABI decoding,
original bytes, commands, environment and process maps are retained.

Permission `0x500003` requests shared read/write memory with its data address.
In the user's read-only XNU tag `xnu-12377.1.9`,
`osfmk/mach/memory_object_types.h:443,445` defines MAP_MEM_USE_DATA_ADDR and
MAP_MEM_VM_SHARE. `osfmk/vm/vm_memory_entry.c:88,101-107` preserves the offset
within a page, `:742-748` extracts with copy FALSE, `:848-855` records the real
protection, size and data offset, and `:903-904` returns size minus that offset.
This is a kernel-owned request. Display did not edit kernel source, mask the
flags, supply a control object or change an Apple file.

The isolated 56-payload diagnostic is
`/mnt/DATA/xsim-linux-cache/display-cadisplay-state-memory-entry-diagnostic-v1`,
manifest SHA
`483086bf9ef039025afabcd6f07170af701954e0cbcca35d2e1deba4bee65c5c`.
Every payload is read-only and no unlisted file exists. `receiving.md` includes
the request, limits and XNU contract. The parent assigned it to a separate
kernel owner, which must reproduce on current server `21c09915` before any
patch. A separate bootstrap owner is capturing the actual original caller's
returns on unchanged production bytes. Neither domain was operated here.

The accepted frozen listener `0e2d2771 --display-name LCD`, IOSurface
`076fb4fb`, Indigo bridge `58441f0a` and CA software renderer stay intact.
A focused final control sends original CA red and blue presentations to a
real Qt xcb window. Qt completes both paints, RGBA hashes `b2275b99` and
`d4ec48e2`, diagnostic 0 and stale 0. Two original-framework HID clients get
real Qt key down/up and touch down/up, callback mask 15. One bridge accepts
four registrations, replaces a live client once, retires three dead clients,
delivers eight events and truthfully leaves four undelivered after death.
Its before/after port table is identical: 13 names, eight send rights,
six receive rights, one port set and no dead names. This is original-framework
presentation and input, not an iOS screen or application interaction.

369 tests pass in 124.060 s with `XSIM_OBSERVER_TEST_CONTAINER=xsim-display`.
The 611-file source inventory is unchanged across the run. The covered tree is
commit `edf6a008` plus this round's three source/test files and bootstrap's
uncommitted getter work. The exact hashes and status are recorded, including
source inventory SHA `74d7ad49508ba0a59edc9b78f5db7734b76ec8d7f8d90404fc0d5384d04d72d2`.
The earlier `c6fabea` committed suite had 360 tests; the shared tree had 365
before the new display observer test and three bootstrap getter tests.
Bootstrap's files remain unstaged by display.

Final measured runs use diagnostic probe `b972d57b` and forwarding observer
`cb9a2013` from the verified frozen kit. In `frozen-default-r1`, client Linux
2707605/start 5561482 sees mainDisplay nil and default CA server port 0; no
stateControl call is made, exit 10 in 33.308 s, driver exit 0 in 37.219 s.
In `frozen-forced-r1`, client Linux 2707716/start 5570776 sees original
mainDisplay `0x72141d804a10`, LCD/id1, and nil stateControl. The exact six-byte
request at original state address `0x721454417000` again returns 46 and port 0,
and the wire reply again has a null descriptor and length 6. This third
forwarding-observer run exits 11 in 28.306 s, driver exit 0 in 31.815 s.
Both client samples have TracerPid 0. Cleanup restores the same ten live
processes, the same ten documented defunct children, server 164/start 128354,
all ten installed hashes matching and every TracerPid zero. No live fixture,
debugger or owned frame/input socket remains.

The earlier link failure caused by the diagnostic build interface omitting
getpid and the following missing-binary preflight are preserved. Neither
started a client. The first recording-directory error also preceded container
work. There is no display runtime fix to hand to bootstrap in this round.
All four Simulator acceptance checks remain false, and the historical
startupInterfaceOrientation nil-CADisplay assertion is not declared cleared.
No original backboardd or SpringBoard ran in xsim-display.

The complete 231-payload result is frozen at
`/mnt/DATA/xsim-linux-cache/display-cadisplay-state-control-capture-v1`,
manifest SHA
`5fa9f6887c02272ae6330706bd07f1c20f85de640cc1ad5308331066126b60eb`.
All payloads are read-only and the file set has no extras. It preserves every
attempt, final frozen-byte run, controls, source coverage and cleanup.

Proposed PORTING row and metrics implications are in `proposed-porting-row.md`
under the evidence directory. Bootstrap owns that table, README and metrics;
display did not edit them. This round incorporates the Opus and Sol frozen
original-caller evidence and is implemented by OpenAI `gpt-6.1-sol`.

## Earlier status (before the display-state round)

Blocker: Original backboardd still traps in SystemWake after IORegisterForSystemPower returns no connection on bootstrap's replay, and its HID registration send to the repaired Indigo bridge still needs an original-process replay.
Evidence: `.cache/evidence/display-hid-registration-lifecycle-v1/summary.json`
Next: Bootstrap verifies frozen display handoff `dd585f14`, replaces only the Indigo bridge in a new composition over `4028fec0` and replays original backboardd to see whether its seventh and later generations pass HID start.


## Indigo bridge receives every original HID registration (2026-10-22)

Bootstrap's v69 replay (commit 16f784c, `display-hid-handoff.md` `6308d0a5`) left
original backboardd's seventh generation waiting in `mach_msg_send` from
`-[SimHIDSystem initUsingHIDService:error:]`, SimulatorHID VM `0x55dc`. Its
Indigo bridge sat in `read()` on the Qt input socket. Bootstrap did not read the
registration queue, so saturation was an inference. This round measured it on
xsim-display with nothing installed. No prefix or server was created or restarted.

Apple's host side defines the contract. CoreSimulator's IndigoLegacyHIDServices
(`820d9735`) receives every registration from a dispatch source
(`-[IndigoLegacyHIDDescriptor handleReceive]`, VM `0x5153`). It wraps the
registrant's port with option 1, `+[SimMachPort portWithMachPort:options:error:]`
at VM `0x52de`, and replaces the event port with `setEventSendPort:` at VM `0x5361`.
CoreSimDeviceIO (`56539115`) refuses a null, dead or sendless port
(`-[SimMachPort initWithMachPort:options:error:]`, VM `0x589c`-`0x591f`) and
releases the replaced send right in `-[SimMachPort dealloc]` (VM `0x5c17`). So the
newest live registration takes effect, and an older live client is replaced, not refused.
The annotated disassembly is under `derive/` in the evidence directory.

New owned tool `mach-receive-status` (source `40f14a20`, binary `c7e5c969`) takes
a task with `task_for_pid` and prints each receive right's
`MACH_PORT_RECEIVE_STATUS`. It only queries. The before-run `before-frozen-r2`
exits 0 in 273.8 s with the frozen bridge `c14b8593`, the restart-safe listener
`0e2d2771 --display-name LCD` and real XTEST input. Seven owned clients run one
after another. Each calls original SimulatorClient `IndigoHIDSystemSpawnLoopback`,
which makes original SimulatorHID send its real 24-byte registration.
- The bridge receives G1's registration (audit PID 1246, listener sequence 0 to 1)
  and delivers G1's four real Qt events (key 4 down/up, touch at 0.2/0.75).
- G2 to G6 register and are killed. The listener then holds 1, 2, 3, 4 and 5
  unreceived messages at queue limit 5 (XNU `osfmk/mach/port.h:362-367`).
- G7 does not return from its send in 45 s. Two read-only scans 30 s apart find
  SimulatorHID VM `0x55dc` and SimulatorClient VM `0x2f09` on its main thread's
  stack, the frames bootstrap saw in backboardd [18566]. A plain send to a full
  queue waits (`osfmk/ipc/ipc_mqueue.c:441-475`).
- Qt input after G1's death makes the frozen bridge send to G1's dead port
  (`0x10000003`) and exit. launchd starts a new bridge.
Attempt 1 stopped before any client because the CA probe path under `/home` is not
mounted in the container; its record is kept.

G7 then printed `spawned=1`. This round first treated that as a possible kernel
behavior. `correction-g7-post-teardown.md` corrects it. Original SimHIDSystem tests
the send result (VM `0x55eb`), so the send returned success. XNU returns success to
a sender woken by queue destruction and destroys the message
(`osfmk/ipc/ipc_mqueue.c:509-537,659-663,689-695`), and darlingserver `89751e64`
has the same code. No kernel blocker follows from it.

The bridge now has one Mach thread that owns every client right. It receives from
a port set that holds the registration port and a private input port. A reader
thread only reads whole Qt packets and forwards them to the private port. Each
registration is checked against SimHIDSystem's shape. A live port gets a
dead-name request and replaces the previous client, whose send right is released.
A null, dead or sendless port is refused and released (XNU
`osfmk/ipc/ipc_kmsg.c:3353-3367`, `osfmk/ipc/ipc_right.c:587-622`). A dead-name
notification retires the client only if its right is really dead and releases the
actual references (`osfmk/ipc/ipc_right.c:715-726`). Input with no live client is
logged as not delivered. Port-deleted notifications from replacements are
destroyed (`osfmk/ipc/ipc_right.c:1092-1124`). The queue is not enlarged, and no
registration times out.

Candidate `986fb4e5` (attempt `after-candidate-r1`, exit 0 in 284.9 s), on one
bridge process (Darwin 1482):
- 11 sequential registrations: 10 accepted in order, 1 refused, 9 retired, each
  releasing 2 dead-name references with type-after result 15.
- G10 registered while the bridge was stopped and was killed before it resumed.
  The bridge then refused it as no longer a live send right and released the name.
- G4 was live when G5 registered. G5 replaced it, and G4 got no callback.
- The listener held 0 messages at all 13 reads.
- 20 real Qt events went to the client registered at that moment (G1, G3, G5, G9
  and G11, four each, callback mask 15). 8 events with no live client were logged
  as not delivered.
- The port table was the same at the first and last reads (13 names, no dead
  names). On Qt end of input the bridge logged its cleanup.

The first final bytes, `04457b8d` (v1, source `3418c7c2`), renamed one log field to
`listener_queued` because that count includes notifications. Attempt
`final-frozen-r1` ran them and exited 0 in 224.2 s with 9 registrations on one
process. That result is kept as superseded. Final review then found a race. If a
replaced client dies after the bridge's type check and before the release, XNU
converts the name with the notification's extra reference
(`osfmk/ipc/ipc_right.c:715-726`), and v1 leaves that reference behind. The
authoritative bytes `58441f0a` (v2, source `aa74e307`) release dead names through one
helper and check the replaced client again after releasing its send right.
Attempt `final2-frozen-r1` runs v2 from the frozen snapshot and exits 0 in 215.2 s.
It has 9 sequential registrations on one process (Darwin 2204): all accepted, 8
retired with 2 references each, G8 replaced by G9 with no callback, Qt events only
to G1 and G9, the listener empty at all 7 reads and an unchanged port table.
Original CA red `b2275b99` and blue `d4ec48e2` Qt paints pass in every run.

`tests/test_indigo_bridge_lifecycle.py` compiles the real bridge source on Linux
against `tests/fixtures/indigo_bridge_mach_model.c`. That fixture is a small model of
the XNU rules cited above. The pre-fix source fails it the measured way:
registrations 2 to 6 stay queued, and 7 and 8 would wait at 5 queued
(`model-old-source-r2`). One scenario kills the replaced client inside the bridge's
type check. v1 then leaves the client's name, and v2 leaves no send or dead-name
reference (`model-v1-source-r1`). 360 tests pass with no skips in 113.2 s with
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display`.

Frozen handoff `/mnt/DATA/xsim-linux-cache/display-hid-registration-host-handoff-v2`,
snapshot SHA `dd585f14fc8b11d811b7d65ac43ca18d658b2f59baca20b5901586a53f7a5e7b`, holds
six read-only payloads: the bridge, `mach-receive-status`, both sources, build hashes
and `handoff.json` with receiving steps. It supersedes v1 (`2c4d0b08`), which stays
frozen and unused. `tools/build_indigo_probe.py` rebuilds `58441f0a` byte for byte.
`bootstrap-handoff.md` and `proposed-porting-row.md` are in the evidence directory.
Bootstrap owns PORTING and the metrics, so neither was edited.

Final inventory has the same ten live processes, server 164/starttime 128354,
TracerPid 0 and all ten installed hashes matching provider `7540acf7`. The same ten
defunct Linux children remain, nine under host launchd 179 and one under container
init. This round added none, and no fixture or socket remains. Several limits
apply. The clients are owned processes running original registration code, not
backboardd. A client death here is SIGKILL, not backboardd's SIGTRAP. Delivery is
measured to the owned client's original HID callback only. If the bridge process itself restarts,
a live client stays unregistered, because SimHIDSystem registers once per
initialization. No original backboardd or SpringBoard ran. All four Simulator
acceptance checks remain false. Model Anthropic `claude-opus-5-5`.

## Earlier status (before the HID registration round)

Blocker: Original backboardd traps in SystemWake after IORegisterForSystemPower returns no connection, and its check-in against the repaired framebuffer listener still needs an original-process replay.
Evidence: `.cache/evidence/display-sfb-recheckin-v1/summary.json`
Next: Bootstrap verifies frozen display handoff `239d5448`, composes it over `20b83771`, keeps `--display-name LCD` and replays original backboardd and SpringBoard while kernel owns the real IOKit power endpoint.

## Listener survives sequential original SimFramebuffer clients (2026-10-22)

This continues Anthropic claude-opus-5-5's quota-terminated display round as
OpenAI gpt-6.1-sol. The predecessor was terminal, with no live fixture left.
Its draft and every attempt are retained. Only xsim-display ran; nothing was
installed and no prefix or darlingserver was created or restarted.

The frozen listener `5f34f6ab` reproduces the secondary bootstrap failure.
Original platform-7 SimFramebuffer client A checks in, gets display LCD and
creates a swapchain, then exits while holding both objects. Client B reaches
message 1 on the same listener, which exits on the already held callback.
B reports `(ipc/rcv) invalid data` and "Framebuffer Server Died". A new
listener serves client C. The first raw record has listener 697, A 699,
B 705 and replacement listener 710. Two additional before-runs agree.
Darling's CLI returns 1 for B. Both the nested Darwin shell and the native
fork/waitpid launcher report normal exits but lose the fault status, so no
Darwin wait status 132 is claimed.

Qualified signal-only capture 2 proves B's SIGILL at original SimFramebuffer
`___SFBConnectionConnect_block_invoke_2 + 0x58`, VM `0x1124f`, the `ud2` in
its server-death handler. Its 32 captured bytes match the unchanged Apple
image `3e04c243`. No breakpoint was armed; detach redelivers SIGILL. The
observer first passed the ordinary real-time signal, breakpoint trap and
fault fixture in xsim-display. Capture 1 stopped before attachment because
its non-root process-map read got PermissionError. Both attempts and the
PID-namespace warning are retained.

Listener `0e2d2771`, source `cbcd8e12`, watches the callback for every client.
A dead callback releases its actual dead-name references and clears the old
swapchain and canvas. A new check-in gets a new session UUID, and swapchain
IDs increase across client lifetimes. A second live check-in gets POSIX
EBUSY 16. An expired session or old swapchain gets EINVAL 22; neither takes
away the current client's connection. The error replies use original
SimFramebuffer's serializer. A notification alone never retires a live port.

Measured final candidate run `after-candidate-r2`, exit 0 in 150.072 s:
- One listener, guest PID 946, accepts seven client lifetimes and retires all
  seven without restarting. Six client processes exit 0. The protocol probe
  covers a busy check-in, two expired-session requests and an old swapchain,
  then uses and destroys the current swapchain successfully.
- Every retired callback releases two dead-name references. The subsequent
  real `mach_port_type` returns KERN_INVALID_NAME 15. Abrupt exit clears the
  held swapchain; CA exit also frees its seeded canvas.
- Original CA produces three presentations. Qt completes red `b2275b99` and
  blue `d4ec48e2` paints with diagnostic=0 and stale=0. Original
  `+[CADisplay mainDisplay]` still returns the display named LCD.
An earlier candidate run likewise passed five lifetimes and four presentations.
The final frozen-byte check, `final-frozen-r1`, exits 0 in 50.226 s: two more
original-framework clients use listener 1116 without a restart, including
an abrupt first-client exit. The final owned probe includes a default-off,
30-second-bounded hold for a qualified observer; normal calls have no hold.

XNU reference is the read-only local clone at tag `xnu-12377.1.9`.
`osfmk/ipc/ipc_right.c:704-735` accounts for the notification's extra dead-name
reference. `osfmk/ipc/ipc_right.c:587-622` rejects a dead-name request on an
already dead name, and `osfmk/ipc/mach_port.c:1605-1616` applies sync only to
send-possible requests. Actual reference counts, not an assumed count,
drive cleanup. Notification layout is `osfmk/mach/notify.h:134-139`.

Frozen provider `/mnt/DATA/xsim-linux-cache/display-sfb-recheckin-host-handoff-v1`,
manifest SHA `239d5448f56cc260e2a66ed753ffeda01b02e01e4e9c1d783898b22ba8e13cf9`,
contains four read-only payloads. `XsimIOSurface.dylib` stays `076fb4fb`.
Receiving instructions are in its `handoff.json` and this round's
`bootstrap-handoff.md`. The proposed PORTING row is `proposed-porting-row.md`;
bootstrap owns that table and the metrics, so neither was edited here.

347 tests pass with no skips in 112.261 s, with
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display`. Final inventory has the same ten
live processes, server 164/starttime 128354, TracerPid 0 and all ten installed
hashes matching provider `7540acf7`, on `display-handoff-prefix-v3`. No live
fixture or socket remains. Linux host launchd 179 retains ten defunct mldr
children, three present at recovery and seven left by the before-runs and
observer cleanup. Their identities and raw statuses are recorded separately;
the complete Linux inventory therefore differs even though the live baseline
matches. No server restart or parent wait/reap injection was used to hide them.

This is an original-framework component result. No original backboardd or
SpringBoard ran in this container, and no input was tested. Bootstrap still
must verify the repaired lifecycle on original backboardd and determine
whether SpringBoard passes startupInterfaceOrientation. Kernel's completed
power diagnosis is independent, and the HID restart wait remains unassigned.
All four Simulator acceptance checks remain false.

## Earlier status (before the listener lifecycle round)

Blocker: Original SpringBoard asks original QuartzCore for its main display (`+[CADisplay mainDisplay]`) and gets nil, because the display listener names the screen "Linux CPU display" while QuartzCore only accepts a display named "LCD"; listener `5f34f6ab` with `--display-name LCD` fixes the query on xsim-display, but no SpringBoard has run with it yet.
Evidence: `.cache/evidence/display-cadisplay-main-name-v1/summary.json`
Next: Bootstrap installs frozen handoff `d6b7d963` (`display-main-display-name-host-handoff-v1`) with `--display-name LCD` and replays one original SpringBoard generation to see whether it gets past `startupInterfaceOrientation`.

## Original mainDisplay returns nil because of the display name (2026-10-22)

Bootstrap's v67 handoff places original SpringBoard's SIGTRAP in
BackBoardServices `BKSDisplayServicesGetRenderOverlayForDisplay` on a nil
display. Read-only disassembly of the originals decodes the call.
`-[SpringBoard startupInterfaceOrientation]` (SpringBoard.framework
`388cafac`, VM `0xcd646` to `0xcd676`) sends `+[CADisplay mainDisplay]` and
passes the result to `+[BKSDisplayRenderOverlay existingOverlayForDisplay:]`.
In QuartzCore `548b9d4a`, `query_displays` (VM `0x19393`) sends
`_CASGetDisplays` to the render server and builds one CADisplay per entry. It
sets `_mainDisplay` only when the entry's `kCADisplayName` equals `LCD` (VM
`0x19740` to `0x19777`). The render server names each SimDisplay with
`SFBDisplayGetName` (`_detectSimDisplays` VM `0x25c371`,
`SimDisplay::new_server` VM `0x2b2421`), and `Server::get_displays` returns
that name. Our listener sends `Linux CPU display`. No QuartzCore server or
render code reads the `LCD` string.

The owned CA probe gains a default-off option, `XSIM_CA_CLIENT_DISPLAY_QUERY=1`
(source `ed45accf`, binary `faea4ab0`). After the original `CAWindowServer`
runs `_detectSimDisplays` against the real SFB listener, the probe calls
original `+[CADisplay displays]` and `+[CADisplay mainDisplay]`. QuartzCore's
own `CA_FORCE_LOCAL_SERVER` makes `CARenderServerGetServerPort(0)` return this
process's server port, so the query is the original `_CASGetDisplays` message
answered by the original server thread. The listener gains
`--display-name NAME`. Without it the name stays `Linux CPU display`. The
unchanged source rebuilds byte-identically to `d8ffd59c`, and the new
listener is `5f34f6ab` (source `7d1fd5e4`).

Measured on xsim-display, `display-handoff-prefix-v3`, server 164/starttime
128354, installed provider `7540acf7`, with nothing installed:
- Bootstrap's listener `d8ffd59c`: one display, id 1, named
  `Linux CPU display`, device name `xsim-linux-display`. `mainDisplay` is nil.
  The probe exits 10. The driver exits 0 in 43.6 s.
- `5f34f6ab --display-name LCD`: one display named `LCD`. `mainDisplay` is
  that display, and the probe exits 0. The driver exits 0 in 23.4 s.
- `5f34f6ab` without the option: the same nil result as `d8ffd59c`.

The accepted remote-context presentation path still works with the `LCD`
name. In run r3 the original context commits two rounds, and Qt paints red
`b2275b99` and then blue `d4ec48e2`, matching the frozen `d8ffd59c` control
run. In run r2 the blue round's 16 by 16 partial update exported stale red
bytes. Earlier notes record the same frame-timing variation with unchanged
inputs. The first presentation attempt never started: the runner file was
missing, so python3 exited 2 before any container command ran. Its record is
kept.

Frozen handoff `/mnt/DATA/xsim-linux-cache/display-main-display-name-host-handoff-v1`,
snapshot SHA `d6b7d963f581739e3a7f3eba4dde4a600e17c1d849df03fe8f9cc188029a2464`,
holds the listener, its source, the byte-identical `XsimIOSurface.dylib`
`076fb4fb` and receiving steps. The bootstrap steps and proposed PORTING row
are `bootstrap-handoff.md` and `proposed-porting-row.md` in the evidence
directory.

Inventory, server identity, TracerPid 0 and all ten installed provider hashes
match before and after every attempt. Managed removals return ENOENT after
the jobs exit, and no fixture or socket remains. No debugger attaches. Not
established: whether original SpringBoard gets past
`startupInterfaceOrientation` with this listener (it did not run here), which
host component names the display `LCD` in Apple's CoreSimulator, and what
backboardd's launchd_sim line "pid N not allowed to get properties for
service" means. That line came 16 minutes before the trap for SpringBoard
133, so it is not the display query. This is a component result. All four
Simulator acceptance checks remain false. Model Anthropic `claude-opus-5-5`.

## Earlier status (before 2026-10-22 main display name round)

Blocker: In bootstrap's v65 replay, original backboardd creates its SimFramebuffer swapchain and three surfaces but never presents, which is exactly what an original Core Animation render server sends when no client context has committed, so no SpringBoard content reaches it.
Evidence: `.cache/evidence/display-ca-no-context-signature-v1/summary.json`

## Synthetic stall fixtures now end by themselves (2026-10-21)

The fixture in `tests/test_startup_trap_observer.py` now calls `alarm()` at
the start of `main`, with a 60-second default and an optional fifth argument
that overrides it. A stall fixture whose container-side stop fails therefore
dies by SIGALRM instead of running forever. The 60 seconds exceed the test's
own waits (ready 10 s, gdb 20 s, stop 10 s, exit 10 s), and the default
covers `test_manager_properties_observer.py`, which reuses this source with
four arguments. The `finally` block now reaps the `docker exec` client even
when the stop raises. A new test leaves two stall fixtures unstopped after
the observer detaches, one idle and one with four churn threads, each with a
12-second bound.

Measured in `xsim-display` on `display-handoff-prefix-v3` with server 164,
nothing installed and no darling command. The targeted run (exit 0, 63.1 s)
and the full suite (exit 0, 127.0 s, 342 tests OK, no skips) each pass with
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display`. In both runs the two unstopped
fixtures exit with status 142 (128 + SIGALRM) after 12.03 s, about 9 s after
gdb detaches. Before expiry the churn fixture showed 317% in `ps`. Ordinary
stall fixtures still stop by SIGKILL (137) after 3.1 to 3.2 s. The fault and
unhandled-trap results do not change. After the suite the container has the
same ten baseline processes with the same start times, server 164 keeps
starttime 128354 and TracerPid 0, no fixture process remains on the host or
in the container, the `xsim-display` cgroup uses 0.06% CPU over 10 s, and all
ten installed provider hashes still equal the accepted set. No Apple image
ran this round. The provider and Apple image hashes in the summary are copied
from the accepted health run in the previous entry. Environment fix only. No
Blocker, gate or metric changes, and all four Simulator acceptance checks
remain false. Evidence is
`.cache/evidence/display-stall-fixture-lifetime-v1/summary.json`.
Model Anthropic `claude-opus-5-5`.

## Leaked synthetic stall fixture removed from xsim-display (2026-10-21)

While timing its v66 controls, kernel saw a `signals` process in
`xsim-display` at about 393% CPU. It was not a baseline service. It was host
PID 109884 (container PID 118801, starttime 3037846), the
`handled-stall-churn` fixture from `tests/test_startup_trap_observer.py`, with
four threads looping on `pthread_create`/`pthread_join`. Three idle
`handled-stall` fixtures (host 90987, 91450 and 91996) and four host
`docker exec` clients with PPID 1 had leaked alongside it. All of them start
inside the previous display round's first suite attempt (22:56:44 to
22:58:08, recorded as `unittest-attempt1-no-container-python.*`). Their
environment carries that session's `CLAUDE_PID` 4163425 and
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display`. `xsim-display` had no python3 at
the time, so `stop_fixture` raised `RuntimeError` and never signalled the
stall fixtures, which never exit by themselves. The 23:01 rerun, made after
python3 was installed, leaked nothing.

`cleanup.py` signals a process only if every check passes: the
`xsim-display` cgroup and shim parent, the fixture argv shape, a removed
temporary directory, a start time inside that failed attempt, TracerPid 0,
and a starttime re-read inside the container just before SIGKILL. All four
passed and each kill exited 0. The fixtures and their `docker exec` clients
are gone. Measured over 10 seconds, the `xsim-display` cgroup used 463.8% CPU
before the kill (426.4% from PID 109884) and 0.1% after. The container
inventory again matches the previous round's final inventory, and server
164/starttime 128354 keeps TracerPid 0.

Owner health afterwards comes from the accepted distinct-colors Core Animation
to Qt and HID run, reused unchanged on `display-handoff-prefix-v3` with
installed provider `7540acf7`, with no install. Attempt 1 stopped at the
runner's own source-hash check before starting any process, because the
probe source had changed in `fcaa2b5`. Attempt 2 checks the `e5e12b9` source
through git instead and exits 0 in 45.5 seconds. Original render and HID
exit 0, and the strict verifier passes. Final RGBA `d4ec48e2` and PNG
`15ff34df` are byte-identical to the accepted readiness run. All ten
installed provider hashes match before and after, and the final inventory is
the baseline.

The test file still leaves a stall fixture running whenever its
container-side stop fails. That file is shared observer qualification code,
so this round does not edit it. The narrow fix is to bound the stall in the
fixture source with `alarm(60);` before `while (1) pause();`. Environment
cleanup only. No Blocker, gate, metric, test or code changes, and all four
Simulator acceptance checks remain false. Evidence is
`.cache/evidence/display-signal-fixture-leak-cleanup-v1/summary.json`.
Model Anthropic `claude-opus-5-5`.

## Bootstrap's v65 backboardd shows the no-client-context signature (2026-10-21)

Bootstrap's v65 replay logs show original backboardd (namespace PID 95)
checking in to the SFB listener, receiving the 1170 by 2532 mode and creating
a swapchain. It then allocates three IOSurfaces and never sends a
presentation. This round measures what an original Core Animation render
server sends while no client context exists.

The owned probe gains one default-off option, `XSIM_CA_PRE_CONTEXT_HOLD=1`.
After original `_detectSimDisplays` and the display checks, it waits 20
seconds before creating any context. It draws, commits and sends nothing in
that time. Then the existing remote-context path runs unchanged as a
positive control in the same process. Probe source is `80f461a9` and binary
`204df811`, built with the accepted distinct-colors recipe.

The run uses the exact host bytes from bootstrap's v65 composite, listener
`159493d1` and IOSurface server `2647ea6e`, taken from display's frozen addon
v2 `300c98f1`. It reuses `display-handoff-prefix-v3`, provider `7540acf7` and
server 164/starttime 128354. Nothing is installed. The driver exits 0 in 50.0
seconds; the probe exits 0 in 42.2 seconds.

The runner reads the host logs 18.0 seconds into the window, and the probe's
hold-end line is still absent after the read. In that window:
- SFB sees messages 1, 2 and 9 (check-in, mode, swapchain) and no presentation;
- IOSurface.Remote sees method 0, then three rounds of method 2 followed by
  9, 20, 21, 21, 11 and 20, with 9, 11, 20 and 21 unsupported;
- Qt paints nothing.

Both sequences are line-for-line equal to bootstrap v65's
`sfb-listener.log` and `iosurface-remote-server.log`, including the
allocation counters.

After the window, original remote context 3441748212 commits twice. Both
rendering waits return true, with counters at 1/1/1 and 2/2/2. SFB exports three
full 1170 by 2532 presentations, and Qt receives and paints all three with
RGBA hash `b2275b99`. So the unsupported IOSurface metadata answers do not
prevent presentation. The fourth presentation is a partial update. Listener
`159493d1` rejects it ("Presentation needs rectangle composition"), the job
restarts the listener, and the probe logs the original "Framebuffer Server
Died" assertion. This repeats the earlier geometry result with bootstrap's
exact bytes. Listener `d8ffd59c` in handoff `f006273a` accepts that update.

Bootstrap v65's backboardd host signature therefore matches a server that
has received no client commit. This run does not show whether SpringBoard
created a context in v65, and no backboardd or SpringBoard runs in
`xsim-display`. The kernel blocker in runningboardd stays upstream.

All ten installed provider hashes match before and after. Managed removals
return ENOENT after the jobs exit, the intermediate managed launchd exits by
itself, and the final inventory is the baseline. Server 164 keeps TracerPid
0. No debugger attaches.

The first suite run ran 341 tests with 30 errors. The newer synthetic
observer fixtures run python3 inside `XSIM_OBSERVER_TEST_CONTAINER`, and
`xsim-display` had no python3. Installing `python3-minimal` 3.12.3 in
`xsim-display` (exit 0, no prefix change) fixes it: the rerun passes all 341
tests with no skips in 120.5 seconds. This is a component diagnostic. No gate
or metric changes, and all four Simulator acceptance checks remain false.
Model Anthropic `claude-opus-5-5`.

## Earlier status (before 2026-10-21 display no-context round)

Blocker: Original SpringBoard has not supplied an iOS screen to the Core Animation to Qt presentation path.
Evidence: `.cache/evidence/display-ca-distinct-colors-v1/verification.json`

## Post-reboot readiness rehearsal (2026-10-21)

After the 14:31 host reboot and `tools/recover_environment.sh`,
`tools/start_display_native.py` starts the owned server on the unchanged
`display-handoff-prefix-v3`, installed report `8983064a`, source provider
`7540acf7`. It exits 0 in 19.06 seconds; server 164/starttime 128354. No
provider, prefix, code or Apple file changes. All ten installed provider
hashes and every rehashed original image match the pre-reboot evidence.

The receiver-binding check repeats unchanged. The real Mach callback receives
message 4242 with payload `0xfeed1234` and exits 0 in 0.377 seconds (it took
0.246 seconds before the reboot). The probe hash, the five snapshot
verifications (apart from elapsed time) and the bootstrap binding comparison
are identical to the pre-reboot run.

The distinct-colors Core Animation to Qt and parent-host HID run repeats twice
under Xvfb only. Attempt 1's inner run completes every phase, but its wrapper
exits 1 because its record directory was missing, so the inner exit code was
not recorded. Attempt 2 exits 0 in 98.5 seconds. Both pass the unchanged
strict verifier. Original render and HID exit 0, with callback mask 15, key
usage 4 down/up, and pointer down/up at normalized 0.2,0.75. Four Indigo sends
return 0. The final RGBA hash `d4ec48e2`, PNG `15ff34df` and 256 blue pixels
are byte-identical to the pre-reboot run. The three distinct payload hashes
are also identical. Presentation count varies: 4 in attempt 1, 6 in attempt 2
and 6 before the reboot. The difference comes from how often the original
client repeats a payload. It is not a regression. The server keeps
TracerPid 0 and has no dead tasks.

Evidence is `.cache/evidence/display-post-recovery-readiness-2026-10-21/summary.json`.
This is a component readiness result only. All four Simulator acceptance
checks remain false. Model Anthropic `claude-opus-5-5`.

## Receiver bindings and unchanged owned readiness

A fresh narrow run reuses `display-handoff-prefix-v3`, provider `7540acf7`
and server 55/starttime 162903. The existing real Mach callback receives
message 4242 with payload `0xfeed1234` and exits 0 in 0.245650224 seconds.
All ten installed provider hashes match before and after, the server retains
TracerPid 0, and inventory preserves the same five pre-existing dead tasks.
Nine original image disk hashes and the read-only runtime mount are checked
freshly. The DMG digest is inherited. No original UI process, renderer, HID
consumer, Qt viewer or debugger starts, and no provider or prefix changes.

Five frozen snapshots pass independent payload and mode verification. Offline
comparison finds that bootstrap's preserved composite `24c52c9f` still uses
earlier listener `159493d1`, viewer `6b05a569` and IOSurface dependency
`bade36df`. Its current bindings therefore do not inherit the later restricted
identity-update result from host handoff `f006273a`. Bootstrap keeps that
composition for its first status-provider replay. The receiver note records
the later frozen selection and exact dependency/rpath contract for a future
measured original SFB rejection, along with actual parent endpoints, service
names, child-bootstrap authority and single-Indigo-registrant constraints.
Display changes no bootstrap state or job.

Evidence is `.cache/evidence/display-receiving-readiness-v60-r1/verification.json`.
The exact receiving contract is `bootstrap-handoff.md` beside it. The four-file
read-only capture is
`.cache/large/display-receiving-readiness-v60-r1-capture/snapshot.json`, SHA
`b852330d2cc6a9f3c3b02bd3e0320aa5a495dbd63249c699757f2bd8842706cb`,
and passes `tools/verify_snapshot.py`. The historical observer-container issue
is already repaired in commit `4e841fd`; this dispatch only inspects that
source and repeats no suite or observer qualification. This is readiness and
receiver preparation, with no original-operation gate or metric change.
The Blocker and its original screen evidence remain unchanged. All four
Simulator acceptance checks remain false. Worker OpenAI `gpt-6.1-sol`.

## Distinct original Core Animation diagnostic updates reach Qt

One fresh run on `xsim-display` reuses `display-handoff-prefix-v3`, its live
server 55/starttime 162903, provider `7540acf7` and frozen host handoff
`f006273a`. No provider, prefix or Apple file changes. The owned probe adds
exact opt-in `XSIM_CA_DISTINCT_COLORS=1`. Its existing CALayer delegate sends
red drawing commands for the first round and blue for the second through
original CoreGraphics. A release/acquire atomic controls only that diagnostic
color choice. Original Core Animation performs both commits, remote updates
and rendering waits. This content is a diagnostic layer, not an iOS screen.

The one-attempt driver exits 0 in 76.042 seconds. The original-library renderer
exits 0 in 70.729 seconds with `original_cleanup_return=1 draws=2`; both real
rendering waits return true and commit/update/render counters reach 1/1/1 and
2/2/2. Original remote context 939641861 resolves to the same render-context
pointer in both rounds. Source audit PID/generation 786/792 and passive Linux
identity 5434/starttime 4531909 tie the actual renderer to the observed stream.

Six original SFB exports, six matching Qt receipts and six successful fresh
sequence/hash-specific paints preserve one actual swapchain, genuine surfaces
50397185 through 50397187 and their seed transitions. The first two RGBA hashes
are `b2275b998fb1231d53cf0a230acd206c28a90e4d135458c35bb207e253901b7a`,
matching an independently constructed image with 256 opaque red pixels and
2,962,184 transparent pixels. The final two hashes are
`d4ec48e2c13c8838dc79a56fb8e7beec8fbe8ce6783cdfde6b983acd550df684`,
matching the corresponding blue image. The final saved PNG independently
decodes to those exact blue pixels, with file SHA-256
`15ff34df028cb87cfc2f9f181f2371572d2117ee4a08ffe2b0c4b6a6d13ac6b8`.
This establishes distinct original diagnostic pixels through the Qt paint path.

Presentations 3 and 4 carry intermediate RGBA hash
`03dfea2aab9635262acd33cd0beacfa52f9b4d07c8fb009fb08c0693bdd36047`.
Their actual provenance timestamps, matching payload hashes and successful
paints are retained. Their exact pixels and cause remain unverified. The first
saved-output checker incorrectly required every presentation to equal an
endpoint image and rejected this intermediate hash. The retained corrected
checker verifies exact first and last endpoints and records intermediate
frames as unclassified. A bounded search of 256 uniform opaque red/blue
mixtures finds no match. No original replay follows this analysis correction.

The distinct original-library HID consumer exits 0 in 51.320 seconds with
callback mask 15 and callback removal. Real Qt keyboard usage 4 down/up and
pointer down/up at widget pixel 234,1899 reach original callbacks at normalized
0.2,0.75 while the original CA source remains alive and Qt has freshly painted
sequence 5. The actual context hold lasts 20.1618078 seconds with sleep result 0.
The probe rounds drive the color changes. No input-driven pixel change,
child-domain or BackBoard callback is claimed. Original HID Close stays skipped
under the accepted measured-fault process-lifetime policy.

Fresh disk hashes and mapped Mach-O UUID guards retain original-image scope.
The DMG digest is explicitly inherited; CoreGraphics receives a supplemental
post-run immutable disk hash. There is no fresh mapped-inode/text-byte hash
claim. Candidate `e5b00ebc` freezes exact probe, runner and passive-reader and
viewport controls. All 280 tests pass with no skips in 85.649 seconds, with
85.904 seconds measured for the command. The initial default suite passes
with one skip because host gdb is absent. The rerun selects the display
container where supported. Several existing observer tests ignore that
selection and run only synthetic fixtures in bootstrap; both suites finish
before this original replay and bootstrap receives explicit notifications.
That test-isolation limitation is retained and handed to bootstrap for repair.

Final inventory has no live run task or temporary managed launchd. Server 55
and host launchd 70 survive, server TracerPid is 0 and all ten provider hashes
match before, after and finally. The same five pre-existing dead tasks remain;
this successful run adds none. Managed removals return 1/ENOENT. Qt is
runner-terminated with status -15. No full clean lifecycle is claimed.

Frozen 60-payload capture:
`.cache/large/display-ca-distinct-colors-capture-v1/snapshot.json`, manifest
SHA-256 `96cb12fb88c8f747f920b369c07536350ab41aa7f4a29a81f3bd82ced0f5fcff`.
It passes `tools/verify_snapshot.py`; `bootstrap-handoff.md` states the exact
component scope and unchanged provider paths. Physical compositor visibility,
a SpringBoard or iOS app screen and an input-driven iOS screen change remain
unverified. All four Simulator acceptance checks remain false. Worker and independent
reviewer OpenAI `gpt-6.1-sol`.


## Original remote Core Animation paint and parent-host HID callbacks overlap

The user explicitly resumes the previous filter-stop checkpoint. Fresh
qualification verifies candidate `812aade2` and passes all 209 tests without
skips in 53.820 seconds, plus the exact passive process-reader fixture and
viewport rejection controls. The earlier stopped dispatch's second replay
stays unread and unaccepted. Only `xsim-display` and its existing
`display-handoff-prefix-v3` are used. No provider, prefix or Apple file changes.

Fresh attempt 1 records actual Qt input and original HID callbacks, then its
observer incorrectly rejects a legitimate fifth original frame because its
predicate requires exactly sequence 4. The failure terminates the renderer's
Docker wrapper before its normal cleanup marker. Wrapper zero is not an
original normal-exit result. Frozen failure capture `dfb20714` preserves all
commands and observations, including new dead client 3576. No integration
gate is accepted from that attempt. The predicate now requires a current
sequence of at least 4, matching receipt count, dimensions, stride, format,
RGBA hash and successful fresh actual paint. Sequence 4 and 5 positive
controls and 18 rejection cases pass. Independent review qualifies that exact
revision before the second replay. No rendering or input provider changes.

Fresh attempt 2 passes in 68.261 seconds. The original-library CA probe exits
0 in 64.040 seconds with `original_cleanup_return=1 draws=2`; the distinct
original-library HID consumer exits 0 in 44.877 seconds with callback mask 15
and callback removal. Actual Qt XTEST keyboard usage 4 down/up and pointer
down/up at widget pixel 234,1899 reach original SimulatorClient, SimulatorHID
and IOKit callbacks at normalized 0.2,0.75. HID Close remains skipped under the
accepted process-lifetime policy for the measured original Close fault.

Original frame client audit PID/generation 677/692 exports six presentations
in one actual swapchain. Its three full-surface seeds and three restricted
partial updates preserve actual surface IDs and seeds. Qt matches each
transport payload and each successful `drawImage`/`QPainter::end` observation
with stale=0 and diagnostic=0. All RGBA hashes are
`b2275b998fb1231d53cf0a230acd206c28a90e4d135458c35bb207e253901b7a`.
The independently decoded PNG has 256 opaque red pixels and 2,962,184
transparent pixels; file hash is
`b5bd5999a0e045cd90cc5839d92fd8212bf85b70eaa3439e1a2c1cec240628f8`.
Equal frame hashes do not establish distinct pixel changes or an input-driven
iOS screen response.

Input client audit 676/691 registers once and receives four genuine Indigo
Mach sends with result 0 and matching actual callbacks. After those callbacks
finish, original CA source Linux PID 3829/starttime 1061038 is still alive,
its hold-end is absent, and Qt has painted the matched fresh sequence 5.
The original context ID 3165023767 and original render-context pointer agree
across both real draw/update rounds. Both original waits and counters pass.
The opt-in hold measures 20.1173895 seconds with sleep result 0, then the
original context invalidates and cleanup returns. No direct context ID is
present in the SFB wire; source identity, one swapchain, actual surfaces and
frame audits establish the observed connection. Rendering and HID remain
distinct processes in the parent host domain.

Fresh original disk hashes, read-only mount evidence and checked mapped
Mach-O UUID guards establish the recorded original-image scope. This run has
no fresh saved mapping inode or text-byte hash, and inherits the original DMG
digest explicitly. CoreGraphics receives a supplemental post-run immutable
disk hash, separately labelled. No stronger mapped-identity claim is made.

Final inventory has no live run task or temporary managed launchd. Baseline
server 55/starttime 162903 and host launchd 70 survive; TracerPid is 0 and all
ten production hashes match before, after and finally. Five dead entries
remain, including the failed first attempt's 3576. Successful attempt 2 adds
no dead process. Each managed removal returns 1 with ENOENT, and the temporary
managed launchd later disappears through its ordinary idle path. Qt is
runner-terminated with status -15. No normal Qt exit or full clean lifecycle
is claimed.

Frozen measured capture: `.cache/large/display-remote-ca-qt-hid-resume-capture-v1/snapshot.json`,
manifest SHA-256 `c7c8a444de7adf96a81d9c7db387efa80fa29bafd8d03dc2bdbc8b9b4d642b89`. Reusable receiver contract is
`bootstrap-handoff.md` in that capture; it references unchanged frozen host
handoff `f006273a`, installable bridge `db26af07` and HID probe `986e3133`.
No bootstrap installation or child job is performed. This is an original
library component overlap result. Physical compositor visibility, a
SpringBoard or iOS application screen, child-domain or BackBoard input and an
input-driven iOS screen change remain unverified. All four Simulator
acceptance checks remain false. Worker and independent reviewer OpenAI
`gpt-6.1-sol`.


## Display input integration checkpoint at the global filter stop

The bootstrap agent reports a cybersecurity filter rejection. The user's
commit-and-stop instruction applies globally. Display stops its investigation
immediately. Only exact identity shutdown inventory, cleanup bookkeeping and
this checkpoint commit follow. No retry, fallback, test, build, probe,
observer, replay, new snapshot freeze or installation follows the stop.
Accepted display result `74b8397` remains unchanged. All four Simulator
acceptance checks remain false.

Before the stop, review of the accepted pointer-release capture confirms that
actual Qt keyboard and pointer down/up already reach the original
SimulatorClient/SimulatorHID/IOKit callback in the parent host domain. The next
integration preparation reuses that frozen consumer and continuous Indigo
bridge against the newly qualified remote Core Animation viewport. Renderer
and HID consumer are distinct processes. No child-domain, BackBoard,
application callback or input-driven iOS screen result is claimed.

The pending owned CA probe change is a default-off, opt-in fixed 20-second
pause before its existing context invalidation. It keeps the actual original
context available for overlap measurement and logs the observed pause. It
changes no Apple code, internal field, frame, event or callback argument.
Source SHA-256 is
`e04d6e5556d57abeee5f73e48cf20d4ee2ff3e618d58fc6465a716121ce0ad0f`;
prepared binary is `5a86a02f`. All 208 tests pass without skips before the
stop, in 50.368 seconds. The exact bounded runner, native process-reader
fixture and 13 viewport rejection controls receive independent review before
execution. Current preparation snapshot is `812aade2`, with working records
under `.cache/evidence/display-remote-ca-qt-hid-v1/`. This qualification is
preparation, not an input integration gate.

Attempt 1 reaches original HID registration and four fresh Qt paints, then
fails before sending any XTEST event because the process-reader command
contains an embedded NUL. Its failure and first missing-container-Python
cleanup error are retained in the pre-stop frozen 26-payload capture
`display-remote-ca-qt-hid-attempt1-failure-capture-v1`, SHA-256
`f531eb0a61d4af56cc225c96e4c98450f1b6894ee0c3918186670b9cf866e191`.
Outer Docker wrapper exit zero after requested termination is explicitly not
an original process exit result. The corrected reader uses existing native
`ps` and `cat` through host orchestration and passes its exact native fixture.
No original callback is accepted from this failed attempt.

Attempt 2 starts before the global stop. Its later diagnostic contents and
queued tool output remain unread and unaccepted. When exact cleanup begins,
its driver, Qt viewer, owned Xvfb and live container task processes are already
absent, so no shutdown signal is needed. Both attempts remain preserved.
Final identity inventory retains four dead processes: mldr 1728/start383573,
darling 2810/start566087, mldr 2813/start566089 and mldr 3034/start602283.
There is no baseline-only or clean-lifecycle claim. Baseline server
55/start162903 and host launchd 70 survive; server TracerPid is zero and all
ten installed production hashes still match. No prefix, overlay or provider
is installed or changed. Exact stop and cleanup evidence is
`.cache/evidence/display-remote-ca-qt-hid-v1/filter-stop/summary.json`.

Before the stop, the renderer/Qt handoff metadata correction is independently
accepted as `display-ca-identity-host-handoff-v2`, manifest SHA-256
`f006273aa84126a2d64a5c05815c072ff2abd6cb872faea45b4108df2affa4f6`.
Its exact embedded Darwin LC_RPATH is recorded separately from the host path
alias, and binaries remain identical to the accepted result. Historical v1
metadata remains preserved. No bootstrap installation or runtime adoption is
performed by display. The prepared `child-hid-consumer-handoff.md` in the
input evidence directory describes a future original-child authority check;
it stages no child job and establishes no callback. No gate or metric advances.
Worker and independent reviewer OpenAI `gpt-6.1-sol`.


## Original Core Animation identity update completes and Qt paints all four frames

The next owned run passes the formerly rejected fourth presentation and exits
0 in 45.060 seconds with the original `original_cleanup_return=1` marker.
The exact original-library probe remains source `97f2cb96` and binary
`89cbc125`. Both original waits return true in 1.063700 and 0.525171 seconds;
commit/update/render counters reach 1/1/1 and 2/2/2. The original remote context
is 177100630, backend display ID 1 and sampled flags `0x40420a`. Borrowed
endpoint 12547 retains its real type and one send/receive reference before
creation and after invalidation. No internal field or Apple file changes.

The listener now implements only an explicit restricted identity contract.
Both raw tuples must be identical, zero-origin, positive and bounded by the
fixed actual surface, with presentation flags 24. A complete real-surface
seed must precede any partial update. The canvas belongs to one active
swapchain, clears on destroy/create and rejects a layout change. Read-only
IOSurface locking covers actual source reads and synchronous transfer. Full
updates copy actual source padding too; partial updates copy only the
specified pixel rows and preserve all other canvas bytes. Different tuples,
nonzero origins and other flags remain unsupported. This subset avoids
assuming source/destination ordering or corner/extent conventions. It adds
no scaling, blending or general compositor behavior. Surface, descriptor and
reuse-fence ownership remain unchanged.

The measured listener is binary `d8ffd59c`, source `13b1a0b9`; exporter source
is `7d67745f` and the bounded copy helper is `9f5af606`. Independent review
qualifies the exact sources, binaries, runner and frozen candidate before the
single original replay. The new trace field `identity_canvas=1` identifies
the composed transport payload, rather than asserting a raw source-surface
hash. A failed transfer is terminal and cannot reuse a partial socket stream.

Original client audit PID/generation 324/373 sends four presentations. The
first three are complete 1170x2532 tuples on genuine surfaces 20578305 through
20578307. The fourth has both tuples `(0,0,16,16)` and reuses surface 20578305,
now seed 2. It exports successfully. All four carry flags 24, one received
surface descriptor with raw disposition 17, and no receive-right reuse fence.
The original serializer and pinned XNU disposition citations in the preceding
geometry result remain applicable.

Qt receives all four transport sequences. Each composed payload SHA-256 is
`47c34cee0561b9be0295685c2ff6aefe107994096bd1444ca0ebec8072f188b3`.
The report-only paint observer records each sequence and RGBA hash after
`drawImage` and successful `QPainter::end`, with stale=0 and diagnostic=0.
The hash is `b2275b998fb1231d53cf0a230acd206c28a90e4d135458c35bb207e253901b7a`.
This establishes the widget paint path for the owned original-library
component. Physical compositor visibility, an iOS application or SpringBoard
screen and input remain unverified. The final PNG independently decodes to
the same 256 opaque red pixels and 2,962,184 transparent pixels; file SHA-256
is `786be5a850c13a9accfea04883a5c9e1ea7464c7dc0c90888b6e86e9498b125d`.
The equal hashes do not establish distinct original red-layer changes.
Synthetic successive updates with different contents establish preservation
outside the restricted update rectangle. The viewer is runner-terminated,
exit -15 after 47.769 seconds, and later paints an explicit stale overlay.

Five native synthetic exporter tests pass, including distinct successive
updates, padding/outside preservation, seed/reset, bounds, nonzero-origin and
unknown-flag rejection, layout changes, lock and transport failure. Four Qt
protocol/paint tests pass. All 208 repository tests pass without skips using
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display` in 68.622 seconds. The synthetic
fixture does not establish actual Mach right/fence lifetimes; the measured
request has no transferred reuse fence.

Managed removal commands both return 1 with ENOENT and are preserved. The
intermediate managed launchd 2320 subsequently disappears without signals.
Final inventory has no live task process or new zombie. The inherited dead
client 1728/start383573 remains from the preceding failed run. Baseline
server 55/start162903 and host launchd 70 survive, TracerPid is zero and all
ten before/after/final provider hashes match. No normal Qt exit, baseline-only
inventory or full runtime lifecycle is claimed.

Frozen 58-payload result
`.cache/large/display-ca-identity-rect-capture-v1/snapshot.json`, SHA-256
`24274a0c6db0eccee66784983a51da3a459d605e9e311b288df971abfe2504c5`,
contains the measured binaries/sources, original image/provider identities,
commands, results, actual PNG, paint observations, tests and final inventory.
Working summary is `.cache/evidence/display-ca-identity-rect-v1/verification.json`;
independent closure is `independent-measured-result-review.md` beside it. The existing
owned prefix, overlay and installed production providers remain unchanged.
All four Simulator acceptance checks remain false. Worker and independent
reviewer OpenAI `gpt-6.1-sol`.


## Qt receives original Core Animation pixels and the rejected raw tuples are captured

The next measured run enables the existing frozen Qt viewer's `--report` and
`--save-frame` options, keeping original remote probe source `97f2cb96`
unchanged. The accepted listener is first rebuilt byte for byte as `159493d1`.
A telemetry-only 28-line source change logs bounded raw presentation words,
unnamed `rect0_u32` and `rect1_u32`, descriptors and actual IOSurface metadata
before its existing full-surface predicate. Its source SHA-256 is
`4bf65e4d129df1747a0628ed69d57576c9cbff5aa9e5facdadf6fd11dc51e1c6`,
and the measured listener binary is `796f2945`. Independent review qualifies
its bounds and confirms unchanged validation, protocol, fence and rejection
behavior before the run. No composition algorithm is added.

Qt now reports receiving sequences 1 through 3. Its actual payload SHA-256
matches all three original SFB export records:
`47c34cee0561b9be0295685c2ff6aefe107994096bd1444ca0ebec8072f188b3`.
The saved PNG is 1170x2532, file SHA-256
`786be5a850c13a9accfea04883a5c9e1ea7464c7dc0c90888b6e86e9498b125d`.
Independent decoding matches Qt's RGBA SHA-256
`b2275b998fb1231d53cf0a230acd206c28a90e4d135458c35bb207e253901b7a`.
It contains 256 opaque red pixels within bounds `(0,0,16,16)` and
2,962,184 transparent pixels. This proves receiver receipt and saved content
for the owned original-library rendering component. No widget paint was
observed, and it is not a SpringBoard or iOS application screen. The viewer
is terminated by the runner with exit -15 after 53.085 seconds; a normal Qt
exit or input lifecycle is not claimed.

The original producer audit PID/generation is 262/317. Sequences 1 through 3
carry both raw tuples `(0,0,1170,2532)`. The rejected sequence 4 carries both
raw tuples `(0,0,16,16)`, on the same full-size 1170x2532 surface used by
sequence 1. Its presentation flags are 24, segment length 200 and message
size 292. There is one actual port descriptor, raw received disposition 17
and descriptor type zero. The fence index is `UINT32_MAX`, so this request
transfers no receive-right reuse fence. The raw tuple labels do not yet
assign source/destination or extent/corner semantics.

The original selected runtime SFB serializer at VM `0x7fe0` independently
writes disposition 17 for this surface descriptor. Pinned read-only XNU
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/mach/message.h:341` defines
MOVE_SEND as 17; COPY_SEND is 19 at `:343`. Received PORT_SEND aliases
MOVE_SEND at `:970-972`; send-to-receive normalization is in
`osfmk/ipc/ipc_object.c:483-503`. The sender statement comes from the original
serializer bytes, not a captured live pre-send descriptor.

Both original rendering waits again return true, in 1.271005 and 0.116346
seconds, and counters reach 1/1/1 and 2/2/2. This run then exits 1 in 49.967
seconds after the original `Framebuffer Server Died` assertion; it never
prints the normal-cleanup marker. The unchanged listener rejects sequence 4
at its strict full-surface predicate and its log shows a restarted listener.
That source branch releases the surface and returns 8, while the old
registered endpoint belongs to the exiting process. This is consistent with
the later frame-server-death assertion. Its exact fault PC and the old
listener's wait status were not captured. Receipt and rendering completion
therefore do not establish a clean lifecycle.

The three existing Qt protocol tests pass in 7.256 seconds, and all 202
repository tests pass without skips with
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display` in 68.689 seconds. After managed
removal, the final independent inventory has no live task client, managed
context, graphics job, viewer, wrapper, debugger or synthetic fixture.
One new dead `mldr` zombie, PID 1728/start383573 with parent 70, remains and is
recorded explicitly. Baseline server 55/start162903 and host launchd 70
survive; TracerPid is zero and all ten installed provider hashes match.
No lifecycle-clean or baseline-only inventory result is claimed.

Frozen 49-payload capture
`.cache/large/display-ca-qt-receipt-geometry-capture-v1/snapshot.json`, SHA-256
`89edff45db42979eb48addc9b9a235dc4743409572968a3e9ac331dfd754af25`,
preserves the exact measured source, baseline and telemetry builds, original
image/provider identities, commands, results, Qt report/PNG, pixel analysis,
raw geometry, assertion, final inventory and zombie identity. Working evidence
is `.cache/evidence/display-ca-presentation-geometry-v1/verification.json`.
Final independent review is `independent-measured-geometry-review.md` beside it.
All image files remain under the large cache. No production provider is
installed and the existing owned prefix/overlay is reused. No Apple file or
other owner's container changes, and no debugger attaches to an original.
The prior local-control and remote-registration captures remain distinct.
All four Simulator acceptance checks remain false. Worker and independent
reviewer OpenAI `gpt-6.1-sol`.

## Original remote Core Animation rendering completes and SFB exports three surfaces

The qualified remote-context experiment exits 0 in 41.792 seconds. It uses
original `CARenderServerGetPort` and the original `kCAContextPortNumber`
option, whose value is `port_number`, to connect to the actual original render
thread in this process. The separate `client_port_number` option is untouched.
Independent source review qualifies the factory ABI, seven original symbol
addresses and the five existing layout checks before execution. A first
indentation compile failure and both corrected preparations remain preserved.
The measured source SHA-256 is
`97f2cb96ea874382f886230b1f7cc82b3f2583c5d3f99ef2d21a2a12f4d30901`.

The original server's borrowed endpoint is port 19715, actual type `0x30000`.
Both send and receive reference queries return 0 with one reference each,
before context creation and after invalidation. The probe inserts no right and
never deallocates the borrowed endpoint. Original server shutdown owns its
lifetime. Right types are defined by read-only XNU
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/mach/port.h:254` and `:317`;
reference query behavior is at `osfmk/ipc/mach_port.c:783-866`.

The original remote context has ID 264617955 and a null local-backend pointer.
After each original rendering wait, `CARenderContextById` returns the same
retained original server object with that exact ID. The probe samples it under
original Lock/Unlock and releases only the observation reference with
`CARenderRelease`. Actual flags are `0x40420a` and backend display ID is 1.
The post-creation mask is `0x4200`; original context selection sets the attached
bit `0x200`, so this sampled state is not an entry-time admission comparison.
No internal field is written and no context is destroyed by the diagnostic.

Both original draw callbacks and flushes complete. Rendering waits return true
in 0.500847 and 0.046661 seconds, and committed/updated/rendered reach 1/1/1
and 2/2/2. This advances the remote original-library component beyond the local
fixture's synchronization-only result. It does not establish a SpringBoard
frame, iOS app screen or GUI acceptance.

SFB receives three original message-11 full-surface presentations and writes
their headers and payloads to the Qt socket with `transfer_result=0`.
Transport/SFB sequences are 1 through 3, with surface IDs 12648449 through
12648451, seed 1, dimensions 1170x2532, stride 4864, packed BGRA and
12,315,648 payload bytes each. All three reported payload SHA-256 values are
`47c34cee0561b9be0295685c2ff6aefe107994096bd1444ca0ebec8072f188b3`.
The producer audit PID/generation is 203/263. These are original renderer
presentations and successful socket writes; they are not GUI acknowledgments.
Payload bytes were not saved, so colored pixels remain unverified.

A fourth message-11 request reaches the listener's strict full-surface rectangle
predicate and reports `Presentation needs rectangle composition, not a full-frame copy`.
The managed listener then restarts. Its rejected rectangle values are not
logged, so the required composition semantics remain unmeasured. The viewer
was launched without its existing `--report` and `--save-frame` options and
terminated by the runner. Its empty log establishes neither receipt nor
absence of frames. Qt receipt and paint remain unverified. The next measured
step is those report/capture options plus actual original rectangle values;
no composition fix is selected from this result alone.

Frozen 40-payload capture
`.cache/large/display-ca-remote-context-capture-v1/snapshot.json`, SHA-256
`2c27739f1220e99191496d48de1903625ad40b93db892d613b621987513c27f7`,
passes the manifest and read-only payload verifier. Exact commands, outputs,
exit, timings, original Apple image hashes, inherited original runtime DMG
hash, provider snapshot SHA and host/SFB provenance are in
`.cache/evidence/display-ca-remote-context-v1/verification.json` and referenced
files. The original APIs and measured interpretation are independently reviewed
in `independent-remote-premise-review.md` and `independent-measured-review.md`.

All 202 repository tests pass without skips with
`XSIM_OBSERVER_TEST_CONTAINER=xsim-display` in 71.848 seconds. After normal
original cleanup, managed host removals report ENOENT. The final independent
after-suite inventory has no task client, managed context, graphics host,
viewer, wrapper, debugger or synthetic fixture. Baseline server 55/start162903
and host launchd 70 survive with TracerPid zero, and all ten installed provider
hashes match. This reuses owned `display-handoff-prefix-v3`, provider `7540acf7`,
addon `300c98f1` and IOSurface metadata host `a40cb231` without installation.
No prefix, provider, Apple file or other owner's container changes. No debugger
attaches to an original process. Bootstrap's newer provider and original
SpringBoard lifecycle remain separate, and all four Simulator acceptance
checks remain false. Worker and independent reviewer OpenAI `gpt-6.1-sol`.

## Local Core Animation context fails the display-admission predicate at every sample

The resumed display dispatch completes the interrupted round 6 diagnostic.
Three measured runs establish the original window-server display is enabled,
not disabled, and permits updates. Its original `renderForTime:` method has
ABI `v24@0:8d16`. Both explicit original render calls return normally.
An optional `XSIM_CA_ORDER_ABOVE=1` diagnostic checks the actual
`orderAbove:` ABI `v20@0:8I16` before ordering the local context through
original transaction command 8. That operation also returns. The runs exit
10 in 59.255, 37.450 and 41.031 seconds. Each draws twice and reaches
committed/updated/rendered 1/1/0 and 2/2/0. SFB receives only messages 1, 2
and 9, with no presentation or Qt frame. These observations establish neither
successful context admission nor a compositor failure.

Independent review checks the original QuartzCore SHA and actual selector
bytes. The shared-server `+[CAWindowServer contextWithOptions:]` path uses
`+[CAContext localContextWithOptions:]`. Its local initializer passes three
zero integer arguments to the original Render Context constructor. Original
`Server::context_created` at VM `0x285387` requires
`(render_flags & 0x4200) == 0x4000` before parsing display options.
The client `CAContext.displayId` getter and Render Context's backend display
ID are separate fields. The getter's observed zero does not establish that
the requested original display ID 1 was ignored.

A separate measured admission experiment adds read-only local Render Context
flags and backend-display-ID diagnostics. Before these reads, the probe checks
the original QuartzCore UUID and five exact instruction groups covering the
context pointer, flags, admission predicate and backend display-ID offset.
The independent review matches all five against the unchanged Apple file.
Null pointers or a byte mismatch exit 14 before the new object-field reads.
No internal field is written, and no debugger attaches to an original.

All five live checks pass. Before the transaction and after each of two
original rendering waits, the actual local Render Context flags are `0xa`,
the admission mask is zero, and its backend display ID is zero. These samples
fail the original context-created admission predicate. The client exits 10
in 59.210 seconds after normal original cleanup; ordering and render calls
return, but counters again reach 1/1/0 and 2/2/0 with no presentation. This
qualifies the fixture's limitation. It remains a local synchronization
control. It does not qualify display composition or establish a production
backend defect. No actual context-created callback or context-insert execution
trace was captured, and the result does not explain SpringBoard's failure.

Frozen exclusions capture
`.cache/large/display-ca-display-state-order-capture-v1/snapshot.json`, SHA-256
`a4a19e7bdb410db2a5e8b633a19fe029e202009d0fc86b94b2d518611cda5578`,
preserves 60 read-only payloads. The final 27-payload admission capture is
`.cache/large/display-ca-context-admission-capture-v1/snapshot.json`, SHA-256
`136dda7e6f19a2eedad0a47e003477738fd714daa508ca863e4c78ab2725797e`.
Exact commands, exits, timing, original image hashes, inherited read-only DMG
hash, provider snapshot SHA and final inventory are in
`.cache/evidence/display-ca-context-admission-v1/verification.json` and its
referenced files. Independent source and byte reviews are included in both
captures. Final independent interpretation review is
`.cache/evidence/display-ca-context-admission-v1/independent-frozen-interpretation-review.md`;
it verifies both frozen manifests and preserves the callback and causality limits.

The laptop shutdown required starting only owned `xsim-display` and mounting
its original runtime read-only before Darling. The existing
`display-handoff-prefix-v3`, sibling overlay and installed provider are reused.
All ten installed hashes remain display provider `7540acf7`; the host jobs
reuse the accepted addon `300c98f1` and IOSurface metadata server `a40cb231`
without installation. This does not qualify bootstrap's different provider.
The initial default-container unit-test run fails three readiness tests because
`xsim-native` is stopped. The explicit owned-container rerun passes all 202
with no skips. A final run on the exact final diagnostic source passes all
202 with `XSIM_OBSERVER_TEST_CONTAINER=xsim-display` in 100.311 seconds.
The initial failure and both successful reruns remain preserved.

Managed host removals return ENOENT after their jobs exit. The final independent
inventory contains no task client, managed context, host job, viewer, debugger,
wrapper or synthetic fixture. Baseline server 55 and host launchd 70 survive;
the server start time matches startup and TracerPid is zero. No other owner
container or prefix, server provider or Apple file changes. No gate, metric or
Simulator acceptance check advances. Worker and independent reviewer OpenAI
`gpt-6.1-sol`.

The Status block now names the accepted original SpringBoard handle result
from commit `64a914d`, frozen bootstrap capture `0d41c203`. This reconciles
stale migration/system-shell wording and does not change the runtime gate.

## Round 6 user-requested shutdown checkpoint

The user interrupted this display-only round to shut down the laptop. Work
stopped immediately. No tests, builds, probes or investigation followed the
interrupt. The accepted blocker, PORTING gates, metrics and all four acceptance
checks remain unchanged. Neither stopped investigation was reopened, and no
unaccepted producer capture was read.

Round 5's frozen manifest and all 51 read-only payload hashes were verified.
A fresh unchanged-provider local CA baseline exits 10 in 19.572 seconds;
committed/updated/rendered counters again reach 1/1/0 and 2/2/0. This repeats
the accepted component result without advancing a gate.

Unfinished changes in `native/display/ca_transaction_sync_probe.c` print the
original display's enabled/disabled/update state and render method encoding.
An optional `XSIM_CA_EXPLICIT_RENDER=1` path calls original `renderForTime:`
only after checking its method ABI. That path has not been exercised. An
initial compile failure from a direct function cast is preserved; its corrected
build succeeds. The second attempt submitted the host jobs, but no client
result was persisted before interruption. No new diagnosis or backend fix is
accepted. The full test suite was not run; these changes need validation on
explicit resume.

Identity-checked cleanup stops task managed launchd 4172/start5948387 and its
IOSurface/SFB jobs 4175/start5948412 and 4190/start5948451. Managed removal
returns exit 1; TERM and then KILL clear the exact managed context. Final
inventory has no task original process, host job, wrapper or Qt viewer.
Baseline server 53 survives untouched, and all ten installed provider hashes
match. No other owner container, prefix, server or Apple file was changed.

Evidence is `.cache/evidence/display-ca-render-pass-v1/checkpoint.json`, with
exact cleanup commands/results in `shutdown/commands.json`. Frozen capture
`.cache/large/display-ca-render-pass-shutdown-capture-v1/snapshot.json`
(SHA-256 `b0199f8dd5d499d175df3df2808a77151614524f22b57673729384aeb385f5bf`) preserves the baseline, failed preparation,
interrupted attempt, source, runner and cleanup. Worker OpenAI `gpt-6.1-sol`.

## Original IOSurface values and bulk attachments excluded from the CA render gap

Original CA's three swapchain surfaces each sent IOSurface.Remote methods
9, 11, 20 and 21. The host answered every one with unsupported `0xe00002c7`.
These are surface metadata requests from the unchanged runtime IOSurface client
(x86_64 slice SHA-256 `19228dac`). `_IOSurfaceClientSetValue` at `0x9d5e`
sends method 9 with a binary `IOCFSerialize`d `PropertiesDictionary`, either
`{key, value}` or `{isSetValues: true, value: dictionary}`. Its reply is
ignored. `_IOSurfaceClientCopyAllValues` at `0x9ed5` sends method 10 and
deserializes the reply's `PropertiesDictionary`. `_IOSurfaceClientRemoveValue`
at `0xa41d` sends method 11 with a `PropertyKey` string, or method 12 to
remove all values. Bulk set (method 20, `0xb691`) and get (method 21,
`0xb71a`) return their result to the caller. Their fields, XPC types and exact
data lengths come from the serializers at `0xc71c` and `0xc998`.

`native/display/iosurface_remote_server.c` now stores values and validated
bulk-attachment fields on the shared surface allocation and returns them.
Unknown fields, wrong types and wrong lengths return `BAD_ARGUMENT`. The other
unsupported methods are unchanged. The accepted server recipe reproduces the
accepted `2647ea6e` byte for byte before the change. The new server is
`a40cb231`. It runs only as a launchd job from its own build directory; no
prefix, overlay or installed provider changes.

New `native/display/iosurface_values_probe.c` drives the original client through
set, copy, set-values, remove, remove-all and bulk set/get. On the accepted
server it exits 3 in 19.675 seconds because the value cannot be read back.
On the new server it exits 0 in 19.636 seconds, and every request and the
final surface release succeed.

The unchanged original CA transaction probe, built from accepted source
`6fa48684`, then runs with the new server, the accepted SFB listener and Qt.
All 18 swapchain-surface metadata requests now return 0. The client still
exits 10, in 19.619 seconds. Both draw callbacks run and both flushes commit.
Committed/updated/rendered move to 1/1/0 and then 2/2/0, and each
`waitForRenderingWithTimeout:` returns false in under 1 millisecond. The SFB
listener sees only messages 1, 2 and 9: check-in, mode, swapchain. No
presentation reaches the listener and Qt receives no frame. So the IOSurface
metadata failures do not explain why CA never renders. The next display step
is CA's own SimServer render pass.

Frozen capture `.cache/large/display-iosurface-values-capture-v1/snapshot.json`,
SHA-256 `f92228319dac38dd42a48b50b4cf3adb61ce05cac00afafef0b0df6623643ef2`,
holds 51 read-only payloads: both server builds, sources, scripts, every
attempt and `verification.json`. Two preparation failures are kept: a missing
`_memcmp` link declaration, and a first probe without the accepted host-bridge
parent-port selection. That probe's surface creation failed, exit 2. All
original Apple image hashes match the accepted provenance. The installed
provider hashes are unchanged before and after each run, and the final
inventory returns to baseline with server PID 53 alive. No debugger attached.
SpringBoard and the stopped handle-producer and kernel investigations are not
involved. All 202 repository tests pass with one existing skip in 48.33 seconds.
No Simulator acceptance check or metric advances. Worker Anthropic claude-opus-5-5.

## Original local CA transaction synchronization returns promptly

Frozen 43-payload component capture
`.cache/large/display-ca-transaction-sync-capture-v1/snapshot.json`, SHA-256
`5d71365ff48dc2f1df73311b9484788b747eeea72ee68e72008ef3f64fbfe38c`,
preserves all three probe runs, source, build commands, executable hashes,
host logs, original image/provider identities, timings and cleanup. Working
evidence is `.cache/evidence/display-ca-transaction-sync-v1/`. No debugger
attaches and no production provider, prefix or Apple file changes.

The new owned probe creates original CAWindowServer and CAContext objects,
draws through original CALayer/CoreGraphics callbacks, flushes two actual
transactions and calls original `waitForRenderingWithTimeout:2`. It does not
use the earlier `renderInContext:` diagnostic or manually submit SFB pixels.
The final run exits 10 in 23.963 seconds after normal original cleanup.
Both draw callbacks execute. Flushes return in 32.406 and 0.527 milliseconds;
the actual context commit IDs are 1 and 2.

The original rendering waits each return false promptly, in 1.316 and
1.225 milliseconds. Read-only original context counters change from
committed/updated/rendered 1/0/0 to 1/1/0, then from 2/1/0 to 2/2/0.
The checked original success-reply branch at QuartzCore VM `0x11848a`
updates these counters. These observations support actual local synchronization
reply processing, while rendering completion remains false. They establish
neither a timeout nor successful composition. SFB check-in, mode and swapchain
creation occur, but no presentation or Qt frame arrives.

Original `CA::Context::synchronize` uses its local `CA::Render::Context`
request path here. That original backend sends or queues its own 36-byte
`sync` reply. Its receiver at VM `0xc7f6a` uses 1000-millisecond Mach receive
timeouts. XNU defines the receive and timeout bits in
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/mach/message.h:1008` and
`:1029`; send-once dispositions are at `:342` and `:345`. Original disassembly
is preserved in the earlier runtime-render-boundary evidence. The distinct
remote `CASSynchronize` MIG 40201 path is not exercised by this component.
No host acknowledgement is substituted.

The first nil-options local-context run exits 10 in 20.442 seconds after one
draw and a false rendering result in 0.764 milliseconds. The second run uses
the actual original display ID and exported displayable-context keys, draws
twice and exits 10 in 20.443 seconds. The final source additionally records
the counters immediately after each wait. All preparation failures remain in
the capture, including an initially missing build-only link declaration and
an unavailable container Python command used for final identity metadata.

All runs reuse owned `display-handoff-prefix-v3`, its unchanged v41 display
provider `7540acf7`, and accepted display addon `300c98f1` through frozen paths
with the explicit host library environment contract. They do not qualify
bootstrap's different accepted kernel `9e851811` or reproduce original
datamigrator's remote context. Bootstrap's separate frozen `93d9544d` records
successive migration plugins during 600 seconds; one main-thread CA wait
does not establish a persistent stall or its causal relation to migration.

All 197 repository tests pass with one existing skip in 30.142 seconds.
Managed removal returns ENOENT after the hosts have already exited; final
inventory has no live probe, graphics host or Qt receiver. Server 53/starttime
641914 survives with TracerPid 0, all ten installed production hashes match,
and a following real Mach callback receives message 4242/payload `0xfeed1234`
in 0.227 seconds. No Simulator acceptance check or metric advances.
Worker OpenAI gpt-6.1-sol.

## Explicit IOSurface host library path after bootstrap integration failure

Bootstrap's first combined-addon launch does not reach any original Apple
process. Its host loader cannot find `@rpath/XsimIOSurface.dylib` and reports
`Referenced from: //-bridge/iosurface-remote-server` despite the recorded full
installed executable argument. The display component's successful launch had
an explicit addon directory in its framework search path. Depending on
`@loader_path` was insufficient for the relocated bootstrap host launch.
The exact downstream failure is retained as `bootstrap-remote-loader-failure.log`
and linked in the updated component verification. This changes no original
SpringBoard blocker or Simulator acceptance gate.

The IOSurface host now requires `DYLD_LIBRARY_PATH` set to the full Darwin
path of its actual installed bridge directory, alongside its existing
framework path and other environment. No production bytes change. An owned
original-CA measurement with this explicit host-only library path exits zero
in 22.107 seconds and again reports `(0,0,1170,2532)`. The frozen metadata-only
successor is `.cache/large/display-sfb-iosurface-padding-addon-v2/snapshot.json`,
SHA-256 `300c98f17e7612b89e13752c686276ae222abce1f2c6b4952f2ae6ebd5ca6762`,
with 20 read-only payloads. `addon.json` now records the host environment
contract. All executable/library/framework payloads equal the first addon.
All 192 repository tests pass with one existing skip in 28.991 seconds.
Final contract evidence is `library-contract-summary.json` and
`library-contract-suite.json`. Bootstrap can reuse its installed prefix and
bytes for this environment-only retry. The earlier addon remains preserved; use the successor for new handoffs.

## Original CA padded-allocation component accepted

The user resumed work after the historical filter checkpoint below. No filter
rejection occurred during this display dispatch. The allocator source from
`f802556` remains unchanged. Original CA's actual request needs 1024 bytes of
allocation padding beyond its pixel span. The corrected allocator backs that
extent with real shared memory and retains its existing size and format
limits. Its live control preserves the default 320-byte allocation, reports
the padded 4096-byte allocation, verifies zero-fill and final-byte shared
writeback, and rejects undersized, overflowing and invalid-stride requests.

Four live cross-process controls verify old exporter/new importer, new
exporter/old importer, padded new exporter/old importer and padded new/new.
Each records its actual allocator image with `dladdr`, imports a real surface
Mach port and verifies shared pixel writes and seed 2. The new importer reads
an old header's zero padding correctly. An old importer reports the original
320-byte pixel span for a new 4096-byte padded backing. Its pixel writes reach
the owner and preserve the padded final byte; full allocation-size agreement
between versions is not claimed. The first control exits 9 only after the
successful exchange because legacy unregister returns 1103. The final probe
records that distinct cleanup result. Both the failed attempt and successful
controls remain in evidence. Process exit releases each exporting process.

The rebuilt production host and accepted SFB mode listener run together with
unchanged original QuartzCore. Original CA detects one display and reports
bounds `(0,0,1170,2532)` with local scale 1, exiting zero in 23.157 seconds.
Three genuine IOSurface method-2 allocations succeed with 36962304 mapped
bytes. Methods 9, 11, 20 and 21 retain truthful unsupported results. All 192
repository tests pass with one existing skip in 26.844 seconds. The original
Apple library hashes, inherited read-only runtime-image SHA, ten installed
provider hashes, exact commands, exits, outputs and timings are consolidated
in `.cache/evidence/display-iosurface-padding-r2/verification.json`,
`provenance.json`, `commands.json` and `full-suite.json`.

Frozen combined addon
`.cache/large/display-sfb-iosurface-padding-addon-v1/snapshot.json`, SHA-256
`091916eb47fcb1144fecdbcc5f863971ce9612af12229f8f9f59f118ed12d1d5`, has
20 verified read-only payloads. It includes the corrected CPU library and
IOSurface host, the unchanged accepted SFB listener and mode configuration,
source and qualification evidence. Its install contract replaces all three
library paths: `XsimIOSurface.dylib`, `IOSurface.framework/IOSurface` and
`IOSurface.framework/Versions/A/IOSurface`. The base bridge has regular copies
at its framework paths. Updating only the standalone dylib is insufficient.
It includes no kernel provider or Apple image and retains the bootstrap
accepted kernel reference `108bb9e4`. Bootstrap independently verifies and
installs it in its own new prefix.

A final original-CA run executes the frozen host, library/framework and listener
paths. It again detects one display, reports `(0,0,1170,2532)` and exits zero
in 21.795 seconds. Managed removal returns `No such process` after those jobs
have exited. The final inventory has no live original probe, managed host or
Qt receiver; the existing historical zombies remain. Display server
53/starttime 641914 survives. All ten installed production hashes remain the
existing display provider `7540acf7`; no prefix or installed provider changes.
The display component runs do not establish managed SpringBoard geometry or
combined bootstrap-kernel behavior. No frame, GUI, input, full lifecycle or
Simulator acceptance check advances. Final evidence is `final-summary.json`.

## Unaccepted IOSurface padding checkpoint at filter stop

Work stopped when the bootstrap subagent returned
`This content was flagged for possible cybersecurity risk.`, following the
user's explicit commit-and-stop rule. No retry, rephrasing, model fallback,
build, test, diagnostic capture or callback runs after that stop. Only owned
display cleanup, evidence preservation and this checkpoint commit follow it.
Evidence is `.cache/evidence/display-ca-iosurface-allocation-v1/`, particularly
`filter-stop-summary.json` and `filter-stop-cleanup.json`. Frozen source/debug
checkpoint `.cache/large/display-iosurface-padding-unaccepted-filter-stop-v1`
is explicitly unaccepted and prohibits installation as a provider handoff.

The completed original CA experiment captures its actual 392-byte serialized
IOSurface request and decoded dictionary. It requests width 1170, height 2532,
stride 4864, four bytes per element, packed BGRA and allocation size 12316672.
The pixel span is 12315648 bytes; the requested allocation includes 1024 bytes
of page padding. The host decoder succeeds, but `iosurface_cpu.m` rejects
the allocation because its old validation requires exact equality with the
pixel span. Original CA returns bounds zero; the diagnostic exits 20 in
26.654 seconds. No kernel export is involved.

The unaccepted source change backs the requested extent with real shared
memory, rejects undersized and overflowing requests, and reports the actual
allocation size. A field in the existing 48-byte shared header's former tail
padding records that extent without changing other field offsets. Explicit
mixed-old/new-client interoperability is still untested. A completed live
control exits zero in 0.351 seconds, preserves the default 320-byte allocation,
creates a real 4096-byte padded allocation, observes zero-fill and shared
writeback at its last byte, and rejects undersized, overflowing and invalid
stride requests.

Before the filter stop, the own-container original-library CA retry completes
with exit zero in 28.260 seconds. Original `_detectSimDisplays` returns 1,
enumerates one display and returns bounds `(0,0,1170,2532)`. Three genuine
method-2 allocations succeed with 36962304 mapped bytes. Methods 9, 11, 20
and 21 continue to return unsupported. This measures component progress only.
The complete repository suite has not run after this allocation change, no
allocation addon is accepted, and original managed backboardd/SpringBoard
have not run with these bytes. No gate, metric, frame or Simulator acceptance
check advances. The earlier 192-test result belongs to the separate mode
addon commit.

The completed run removes its managed jobs. Stop cleanup checks that no owned
probe, host service or Qt receiver remains live; dead probe zombies are
retained in the final inventory. The unchanged display server 53/start 641914
survives. Installed kernel/provider bytes are unchanged. No final callback
or test is launched after the filter stop.

## Original SFB mode correction and next allocation boundary

Bootstrap's frozen 237-payload capture `595db370` proves genuine backboardd
CA check-in and port-set insertion, followed by original SpringBoard lookup
and a successful 329-byte display query. The returned list contains one real
host display. Its selected FBS mode is empty, actual bounds are zero and
pointScale is 1.0. The observer's old `fbs_current_mode_return` label actually
follows the rotation getter; it does not measure `CADisplay.currentMode`.

The original SFB consumer now measures the missing host contract directly.
The unchanged listener advertises width 1170 and height 2532 but leaves
preferred UI scale, pixel format, color space and refresh zero. Original
QuartzCore `SimDisplay::map_surfaces` tests its current mode's refresh word at
VM `0x2b28b9` and selects empty modes and zero size when it is zero. Original
`SimFramebufferServer`'s mode constructor at VM `0x37565` identifies the packed
fields. QuartzCore computes seconds as `100.0 / refresh`, so the unit is
hundredths of hertz. Original host server code at `0x10a08-0x10a43` maps named
sRGB to color-space 1. Its pixel-format switch accepts packed BGRA.

The corrected listener requires explicit runtime refresh metadata, reports
the configured mode and supplies those real CPU backend fields. The selected
original iPhone 17e profile, model `iPhone18,5`, hashes `d7aca161` and provides
1170 by 2532 with integer UI scale 3. The same XCB Qt backend used by the viewer
reports actual output `eDP-1`, 143.881735255 Hz, encoded as 14388 centihertz.
No missing physical metadata receives an invented refresh. The original SFB
getter returns the complete configured mode and actual device/canvas sizes.
The old-listener control exits 20 in 21.970 seconds; the corrected run exits
zero in 20.613 seconds. All 192 repository tests pass with one skip in
29.405 seconds.

Frozen listener-only addon `.cache/large/display-sfb-mode-addon-v1`, snapshot
SHA-256 `85e76ca583f3d1c29eb5480cf2134c8f83ea2bd4edbc922ecc8fdbbdcb7fa116`,
contains 15 verified read-only payloads. Its `addon.json` records full host
arguments, source/base hashes and the accepted synchronous-IPC kernel
reference `108bb9e4`. It includes no kernel or server executable. The existing
display prefix and all installed provider bytes remain unchanged. Bootstrap
owns its new-prefix installation and subsequent original-process validation.

Evidence is `.cache/evidence/display-sfb-mode-v1/`. Socket-path, direct-task
namespace and missing enable-environment preparation failures are retained;
none is interpreted as a backend result. The successful component uses the
existing managed host and context-exec launchers. A supplementary original
local CA server explicitly calls its own `_detectSimDisplays`, returns 1 and
enumerates one display, then creates a real SFB swapchain. Actual
IOSurface.Remote method 2 returns `0xe00002c2` with zero allocated bytes;
original CA bounds therefore remain zero. That run exits 20 in 20.581 seconds.
The next task must capture that actual request before changing the allocator.
This is a component correction, not a SpringBoard geometry or frame result;
all Simulator acceptance checks remain false.

## Original CA startup observer preparation

Correction recorded 2026-10-24 in
`.cache/evidence/display-ca-startup-site-correction-20261024-r1/`: the helper
qualified below originally mislabeled shared join `0x2682ac` as the
`_detectSimDisplays` return. That historical synthetic pass proves observer
mechanics, not the selector/return interpretation. Fresh original-image
qualification identifies call `0x268273` and return `0x268279`; the corrected
helper passes the same unchanged synthetic qualification. Historical raw
`display-ca-startup-observer-v1` evidence remains unchanged.

Display-owned `tools/observe_display_ca_startup.py` reuses the existing
`bootstrap_logger_observer.gdb.in` without changing it. Fifteen checked original
QuartzCore sites record render-thread startup, SFB connection creation and
connection, copied display list and count, display-info initialization,
`_detectSimDisplays` return, and the actual CA registration path. Check-in entry
at VM `0x16721d` records the bootstrap right, service string and output address;
return `0x167222` records the raw result and receive-right name. The existing
generic capture calls this field `server_lookup`; here it describes
`bootstrap_check_in`. Return `0x1672e9` records `mach_port_move_member`'s actual
result. Read-only XNU revision `f6217f89`, `osfmk/ipc/mach_port.c:1382-1462`,
requires a genuine receive right and port-set right for that operation.

Evidence is `.cache/evidence/display-ca-startup-observer-v1/`. The synthetic
fixture runs inside the unchanged owned `xsim-display` container and passes
in 1.093 seconds. It survives SIGRTMIN+1 and an `int3`, captures synthetic
check-in failure 1102 with no port and success 0 with port 1799, visits all
fifteen sites, then captures SIGSEGV and detaches. A second fixture captures
bounded SIGINT and detaches. All 191 repository tests pass with one skip in
30.905 seconds. The following genuine Mach callback exits zero in 0.263 seconds
with message 4242 and payload `0xfeed1234`; server 53/start 641914 survives.
All ten installed provider hashes still match the accepted v41 display bundle.
Original backboardd hashes `f4e3c56c` and QuartzCore hashes `548b9d4a` again.

The helper is handed to bootstrap for its own original managed replay using
`--evidence`, `--provider-snapshot` and `--bound-seconds 390`. Display attaches
only to the synthetic fixtures in this preparation. No original process runs,
provider changes, display gate or metric advances. Missed sites cannot prove
an operation was skipped before attachment, and an empty discovery result
cannot identify its cause without the earlier captured return. The Status
block retains the earlier measured original-process failure pending the next
managed capture.

## Original CA server registration contract and managed host diagnostic

Frozen 48-payload capture
`.cache/large/display-carenderserver-contract-v1-capture-r2/snapshot.json`,
SHA-256 `f288aef45065b07ccb7e11690c540510210bdb35beaba50d878311351c49c9e0`,
passes the read-only snapshot verifier. Exact management commands, output,
elapsed times, original image hashes, diagnostic bytes and source disassembly
are in `.cache/evidence/display-carenderserver-contract-v1/`. This result does
not change a Simulator acceptance gate.

Original QuartzCore `CARenderServerRegister` calls `bootstrap_check_in`,
not `bootstrap_register`. Its `register_name` at VM `0x1671d0` uses the default
name `com.apple.CARenderServer`, calls check-in at `0x16721d`, and adds the
returned receive right to its actual server port set at `0x1672e4`.
`CARenderServerStart` starts the actual render thread. In original
`shared_server_init`, thread startup at `0x2681f2`, CAWindowServer initialization
and `_detectSimDisplays` at `0x268273` precede check-in at `0x26849c`.
A true `options["local"]` skips that check-in. Thus observed SFB contact alone
does not establish CA registration. The staged original backboardd job already
declares this Mach service with `ResetAtClose=true`; adding a host stand-in
does not address the unmeasured original initialization boundary.

Correction recorded 2026-10-24: the preceding contract originally called
`0x2682a6` the `_detectSimDisplays` call. Selector authentication now proves that
it calls the empty `_detectDisplays` method; `_detectSimDisplays` is called at
`0x268273` and returns to `0x268279`. The frozen contract capture and raw
`display-carenderserver-contract-v1` evidence retain the old interpretation
unchanged. The current helper and contract text use the corrected site.

New `native/display/ca_render_server_probe.c` loads the unchanged UUID-checked
original QuartzCore in a real host launchd job declaring that Mach service.
On the unchanged display v41 provider, original start returns 1 and running
becomes 1, while original registration returns 0. Actual task bootstrap is
2307 but the linked lazy `bootstrap_port` remains 0. A direct original libxpc
lookup using that actual task right returns `0x10000003` with no port.
Original shutdown returns and running becomes 0. The conditional CADisplay
query is never executed. This host-managed original-library diagnostic does
not reproduce genuine launchd_sim child initialization, prove original
backboardd registration or establish the cause of the managed SpringBoard
failure. No original global, Apple file or provider is modified.

The job records exit 7. Managed load and unload return zero in 0.754 and
0.453 seconds. The asynchronous original child duration was not separately
measured. The initial `/home/sal` rather than `/workspace` path failure is
retained under `attempt-1/`; it launched no original diagnostic. The corrected
run uses the same owned `display-handoff-prefix-v3`; all ten installed
production hashes still match accepted v41 `7540acf7`, report `8983064a`.
No probe survives cleanup; server 53/start 641914 survives. No debugger
observer attaches. The production host bridge is unchanged.

Read-only XNU revision `f6217f89`, `osfmk/ipc/mach_port.c:1382-1462`, defines
real receive-right and port-set checks for `mach_port_move_member`;
`mach_port.c:870-883` defines user-reference lifetime. All 188 repository tests
pass in 35.673 seconds with one skip. The final measured real Mach callback
exits zero in 0.385 seconds and receives message 4242 with payload
`0xfeed1234`. No original runtime frame or Simulator screen is claimed.

## Original display configuration assertion and isolated discovery baseline

Managed bootstrap on the close-errno provider reaches original
`SBMainDisplayConfigurationTransformer transformDisplayConfiguration:` before
throwing an assertion, then faults in `__Unwind_RaiseException`. Its measured
frames are `.cache/evidence/bootstrap-close-errno-validation-r1/springboard-resolved-frames.json`.
Read-only display analysis identifies the earlier assertion as
"We expect a valid bounds for configuration" in original
`SBMainDisplayConfigurationTransformer.m:62`. Width and height must each exceed
`BSCGFloatEpsilon` and remain below `DBL_MAX`; the actual CGRect and its cause
are not yet measured. Evidence and exact original disassembly are under
`.cache/evidence/display-cadisplay-main-v1/`. Frozen 72-payload capture
`.cache/large/display-cadisplay-main-v1-capture/snapshot.json`, SHA-256
`d2e7b959d9cdd61be8b4857148a20eebe0fb6ef314a5d04b3eab6aca2f021929`,
passes the read-only snapshot verifier.

The original transformer obtains the configuration CGRect with x86_64
`objc_msgSend_stret` at SpringBoard.framework VM `0xa93c7c`; the return at
`0xa93c81` leaves four doubles at `rbp-0x58`, with width at `rbp-0x48` and height
at `rbp-0x40`. The framework hashes `388cafac`. Original FrontBoardServices
constructs logical bounds from `CADisplay.bounds` divided by the selected
`FBSDisplayMode.pointScale`; a zero scale deliberately selects
`CGRectInfinite` at VM `0x30167`. That branch is a source-based distinction
for bootstrap's next qualified observer, not an observed scale result.

Original QuartzCore discovers displays through the real
`com.apple.CARenderServer` and `__CASGetDisplays` RPC. Its original backboardd
window server obtains SFB display state through `SFBConnectionCopyDisplays`
and `SimDisplay::update_simdisplay_info`, which calls the original current-mode,
device-size and canvas-size accessors. Our `sfb_listener.c:104` supplies the
SFB properties and mode. Existing CALayer/SFB diagnostics enumerate a display
and create an explicit 16 by 16 swapchain; they do not verify the original
CA/FBS mode, scale or logical bounds contract. The current managed fault and
actual values must determine any change to that bridge.

A separate original-library diagnostic runs twice in the owned unchanged
`display-handoff-prefix-v3`, using accepted v41 `7540acf7` and installed report
`8983064a`. The second run exits 20 in 29.874 seconds with original
`+[CADisplay displays]` nil, count zero, `firstObject` nil and `mainDisplay` nil.
Its frozen five-file probe snapshot is `63637626`; all ten actual installed
provider hashes still match. No original backboardd or CA render server runs
in this isolated namespace, so the result is an expected missing-service
baseline. It does not reproduce the managed startup cause. The extra original
libxpc lookup returns invalid destination through the actual task bootstrap
right, while the lazy global remains zero. Server 53 survives, no probe
process remains and no observer attached. Apple images, providers, production
bridge and all Simulator acceptance checks remain unchanged. The Status block
retains the earlier measured original-process blocker pending bootstrap's
next actual dimensions. All 184 repository tests run in 17.869 seconds, with
183 passing and one skip; a following real Mach callback exits zero in 0.331
seconds.

## Original reconnect metadata uses a separate allocation path

Frozen 46-payload diagnostic capture `display-firehose-reconnect-v1-capture`,
SHA-256 `a01be1a6b908c85bd6185eaff2eec466c65994a23667efb631ac828b88df2c79`,
passes `tools/verify_snapshot.py`. Its `handoff.md` records the narrow kernel
demand, original control flow, measured commands and XNU contracts. The complete
working evidence is `.cache/evidence/display-firehose-reconnect-v1/`.

Read-only disassembly resolves an ambiguity in bootstrap's frozen v46 capture
`9557ddd7`. Original backboardd's measured libdispatch crash at `+0x3a05a`
is `firehose_client_reconnect.cold.4`, reached from the second
`mach_make_memory_entry_64` call at `+0x29e41`, through return `+0x29e46`
and `+0x29fb4/+0x29fb6`. The first call at `+0x29dae` fails through cold.3,
whose trap is `+0x3a040`. The second call's source and size come from the
original libtrace reconnect hook. They are not necessarily the initial
0x40000-byte firehose buffer. This identifies the call by original control
flow; the v46 observer did not measure its full tuple.

New display-owned `native/display/firehose_reconnect_probe.c` calls the actual
original libtrace `__os_trace_get_reconnect_info` at `+0x79fe` after checking
image UUID `411712bb8b373dde87967cb3339575e9` and its instruction prologue.
It then issues the second call's actual operation and compares it with the
initial firehose map/share operation in the same process. Its main is ours;
this is an original-library diagnostic, not a backboardd execution claim.
It uses no debugger observer, stand-in logger or Apple modification.

Two measured executions return 46 in 28.107 and 30.019 seconds on the unchanged
display provider. In the second, the original libtrace callback returns zero
with a real 0x3000-byte private anonymous `rw-p` allocation. Its subsequent
make-entry request uses task259, size0x3000, permission0x400001 and parent0.
The result is 46 with port 0 and unchanged size. The initial-firehose control
maps 0x40000 bytes using flags 0x4e000003, current 3, maximum 7 and inheritance NONE 2;
its actual source is shared `rw-s /memfd:xsim-anonymous`, and map and make-entry
both return 0. All mapping and port cleanup returns 0. The first attempt's maps
scan stopped before these source ranges; the second diagnostic fixes only that
scan, and both attempts are retained.

Original libtrace's own code allocates reconnect metadata with
`mach_vm_allocate(..., VM_FLAGS_ANYWHERE)` at `+0x7f86`, rather than the
memfd-backed `mach_vm_map` route. The original library hashes `7af6b340` and
libdispatch hashes `c8916ca8`. The complete DMG digest is inherited from frozen
v41 as `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`;
the used library is hashed again. The exact backboardd metadata size and mapping
remain unmeasured. This is separate from logd's tolerated private plist-file
sharing request and downstream of v46 logd's earlier workloop EALREADY failure.

XNU reference revision `f6217f89`, `osfmk/vm/vm_user.c:139-163`, defines the
zero-fill allocation. `osfmk/vm/vm_kern.c:1344-1355` uses default protections,
maximum ALL and default inheritance. `osfmk/mach/vm_inherit.h:86,90` defines
that inheritance as COPY 1. Simply routing through the existing firehose
inheritance NONE 2 path, or changing inherited private pages to MAP_SHARED,
would change the contract. `osfmk/vm/vm_memory_entry.c:740-749` extracts the
actual source with copy FALSE and inheritance SHARE. An independent copy of the
bytes does not implement sharing. The real backend belongs to kernel.

Only `xsim-display` is started. The existing `display-handoff-prefix-v3`,
sibling overlay, provider and device are reused without installing anything.
Installed report `8983064a` retains accepted source provider `7540acf7`.
The anonymous-VM adapter source is byte-identical between v41 and v46,
hash `6f68e60f`; the measured server here is v41, not v46. Server 53 with start counter 641914
survives, and a following actual Mach callback returns 0 in 0.211 seconds.
All 183 repository tests pass with one skip in 21.377 seconds. The production
display bridge is unchanged. No frame, original service-readiness result or
Simulator acceptance check advances.

## Qt pointer release reaches the original HID callback

Frozen diagnostic capture `.cache/large/display-pointer-up-v1-capture`, SHA-256
`4a78a4606e479cec118fa751bcf7cd9cb7ae6d127c51f2732af25b2afc84c4a0`, contains
70 verified read-only payloads. The separate nine-file diagnostic probe
snapshot `display-pointer-up-v1-probe` hashes `986e3133`. The production bridge
`6e325cbf`, installed provider `8983064a` and all ten production provider hashes
remain unchanged. The same owned `display-handoff-prefix-v3`, sibling overlay,
device and installed bridge are reused. Checked startup restores its original
read-only runtime mount before the first Darling invocation in 3.921 seconds.

The prior mask-7 probe removed its original HID callback as soon as keyboard
down/up and digitizer down arrived. The new opt-in
`XSIM_UI_BRIDGE_REQUIRE_POINTER_UP=1` waits for a separate release bit and mask
15 before callback removal. The verifier's `--require-pointer-up --qt-input
--xvfb` selects that mode; `--probe` accepts the separately frozen diagnostic
after checking its snapshot and actual in-container hash. It requires an
original digitizer release at x 0.25, y 0.75 with range 0 and touch 0, all four
callbacks, and four successful sends by the unchanged continuous Indigo bridge.

The measured run passes in 31.560 seconds. Original SimulatorClient,
SimulatorHID and IOKit receive keyboard usage 4 down/up, digitizer down with
range 1 and touch 1, then digitizer up with range 0 and touch 0. Both digitizer
callbacks carry x 0.25 and y 0.75. The original-library probe exits zero in
23.867 seconds after mask 15 and normal callback removal. The bridge records
all four actual Mach sends and normal EOF cleanup. No host input encoder,
Apple image or runtime provider was changed.

The existing original CALayer/IOSurface/SFB viewport supplies the input target.
All 256 pixels still match, with payload `5e446768`, RGBA `81f61f2b`, a completed
reuse fence and normal graphics cleanup. Frame sender and HID registrant have
the same audited PID 47 and generation 74. Server 54/start1665097 survives;
the following actual Mach callback exits zero in 0.223 seconds. All 165 tests
run in 14.867 seconds, with 164 passing and one independent observer test
skipped. Exact build, startup, Qt action, original-image hash, command, output,
timing and cleanup records are under `.cache/evidence/display-pointer-up-v1/`.
The complete original DMG SHA-256 is inherited from frozen v41 as
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`; each
original framework used is hashed again.

This closes the parent-domain pointer-release callback gap. Original
backboardd startup, child-domain constructor configuration, a SpringBoard
frame and an input-driven change to the actual iOS screen remain unverified.
The installable production bridge remains `display-host-bridge-installable-v3`;
the diagnostic add-on does not replace it. All four Simulator acceptance checks
and the backboardd frame blocker are unchanged.

## Installable host bridge passes the fresh-prefix component gate

Frozen handoff `.cache/large/display-host-bridge-installable-v3`, snapshot SHA-256
`db26af07da5305af4e86cdc16a571648e99c18b7ede69bd5d064a6cd3ab6db13`, contains
270 hashed, read-only payloads. All files are listed in `snapshot.json`.
Its 68-file bridge is byte-identical to frozen production bridge `6e325cbf`,
including SFB, IOSurface, HID, the CA software renderer, runtime host
constructor, Qt viewer and continuous input bridge. Accepted v41 provider
`7540acf7` and the verifier's frozen Python dependency closure are included
for the display-owned replay. No compiler or mutable build directory is read.

The [installation procedure](display-bridge-handoff.md) takes just the
snapshot path and the destination owner's `DPREFIX`:

```sh
python3 -B "$SNAPSHOT/tools/install_display_handoff.py" "$SNAPSHOT" "$DPREFIX"
```

The installer verifies the complete snapshot, copies the bridge to
`${DPREFIX}-bridge`, verifies the installed copy, and writes
`${DPREFIX}-display-launch-plan.json` with relocated host commands and original
child-job adapter environments. It neither runs a container command nor
replaces kernel providers. Bootstrap can use its own accepted provider and
original liblaunch_sim parent-right rendezvous. That child-domain route and
the constructor's original backboardd execution remain unverified.

Measured evidence is under
`.cache/evidence/display-host-bridge-handoff-v1/`, including `replay-v3.json`,
`summary.json`, `unittest-final.json` and `measured/` with the exact install,
startup, verifier, original-framework hash, Qt, Mach and cleanup records.
The fresh owned prefix is `display-handoff-prefix-v3`; its sibling provider,
overlay, device and installed bridge use that same stem. Only `xsim-display`
was stopped or installed into. Provider installation takes 14.865 seconds,
bridge installation 0.194 seconds and checked startup 2.646 seconds. The
complete frozen replay exits zero in 47.678 seconds. The installed provider
report hashes `8983064a`; all ten production hashes match frozen v41.

The unchanged verifier with `--qt-input --xvfb` passes in 29.707 seconds.
Its original-library probe exits zero in 25.879 seconds. Original CALayer,
IOSurface and SFB report 256 pixels with zero mismatches, a completed reuse
fence and normal graphics cleanup. A separate comparison of all 256 Qt PNG
pixels against the frozen v41 frame also finds zero mismatches. Payload
`5e446768` and RGBA `81f61f2b` are unchanged. Qt keyboard down/up and pointer
down/up produce four successful actual Indigo Mach sends. Original HID
callbacks receive keyboard down/up and digitizer down at 0.25/0.75, reaching
mask 7. Pointer-up callback delivery remains unverified after callback removal.
The frame sender and HID registrant share audit PID 48 and generation 76.
Server 65/start1891591 survives; the next actual Mach callback exits zero in
0.193 seconds. All 163 repository tests pass in 18.973 seconds.

The complete original DMG SHA-256 is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`, inherited
from frozen v41; each original framework actually used is hashed again.
No Apple file changed. The first packaging attempt found a root-owned prefix
write failure. The second showed that staging inside a prefix prevents
Darling's initial setup, which requires an absent directory. Both failed
attempts and their snapshots are retained. The accepted installer stages
beside the prefix and the focused tests cover that initialization constraint.
These are component results; the backboardd frame blocker and all four
Simulator acceptance checks are unchanged.

## Named-memory backend preserves graphics and actual Qt input

Frozen complete composition `display-v41-qt-original-hid-capture-v1`, SHA
`9df7da3b`, contains 305 verified read-only payloads. It includes all 178
payloads from accepted component provider `7540acf7`, the unchanged frozen
production bridge `6e325cbf`, installed-provider metadata and the actual
installation, startup, graphics/input and test evidence. All ten installed
production hashes match the accepted provider, including its 256-byte
signature-reader loader `d4d4ccae`. The earlier 4096-byte loader is not part
of this composition.

The changed provider set uses a fresh owned prefix, overlay and device,
`display-native-prefix-v41`, `display-native-overlay-v41` and
`display-native-device-v41`. Installed report `display-native-provider-v41`
hashes `d9beb64f`. Installation takes 11.355 seconds. Checked startup takes
2.348 seconds, with the original read-only mount ready before Darling
startup and the recorded persistent stderr file.

The unchanged verifier's `--qt-input --xvfb` run passes in 34.245 seconds;
the original-library probe exits zero in 29.890 seconds. Original CALayer,
IOSurface and SFB transfer all 256 component pixels with zero mismatches,
payload `5e446768`, RGBA `81f61f2b`, a completed reuse fence and normal
graphics cleanup. Qt emits keyboard usage 4 down/up and pointer down/up
at 0.25/0.75. The production continuous Indigo bridge sends all four
actual Mach messages successfully. Original HID callbacks receive keyboard
down/up and digitizer down, reaching mask 7. The frame sender and HID
registrant share audit PID 48 and generation 76. Pointer-up callback
delivery remains unverified after callback removal. The bridge records
normal EOF cleanup with four events delivered.

Server 65/start729133 survives; the next actual Mach callback exits zero
in 0.245 seconds. All six display protocol and frozen-boundary tests pass.
The accepted provider's full 159 repository tests, all 18 component gates,
BANK 111/111/0 and out-of-line copy evidence are included as lineage, not
claimed as another display-owned run. The complete DMG digest is inherited
from the previous frozen capture, while actual used-image hashes are
checked again. No production source changes were needed.

This verifies that the new named-entry and maximum-RW backend preserves
the graphics and input component path. Original launchd_sim child endpoint
lookup, constructor configuration, backboardd startup, a SpringBoard frame,
application input and all four Simulator acceptance checks remain unverified.

## Actual Qt input reaches the original HID consumer

Frozen `display-qt-original-hid-capture-v1`, SHA `abd6614f`, contains 48
verified read-only payloads. The existing frozen production handoff
`6e325cbf` and installed display provider `eaf34609` are unchanged. The
owned prefix, overlay and device remain `display-native-prefix-v39-chunk4096`,
`display-native-overlay-v39-chunk4096` and
`display-native-device-v39-chunk4096`. After the container restart, checked
startup restores that same prefix in 4.952 seconds, with actual original
runtime visibility and a read-only mount before the first Darling call.
The server uses the recorded persistent stderr file.

`tools/verify_ui_bridge_handoff.py --qt-input --xvfb` replaces the finite
diagnostic Indigo sender with the unchanged continuous production bridge.
It waits for the original HID consumer to register, checks the Qt window's
actual PID and geometry, then delivers real XTEST keyboard and pointer
events to that window on its own X server. The original 16-by-16 CALayer
component frame supplies the viewport. No replacement pixels are generated.

Qt emits keyboard usage 4 down/up and pointer down/up at normalized
coordinates 0.25/0.75. The continuous bridge sends four actual Indigo Mach
messages successfully. Original SimulatorClient, SimulatorHID and IOKit
receive the keyboard down/up and digitizer down callbacks, reaching mask 7.
Both the original frame sender and HID registrant have audit PID 47 and
generation 74. The original pointer-up callback is not observed after the
probe removes its callback; its Mach send succeeds. The continuous bridge
records normal EOF cleanup with four events delivered before its managed
job restarts and is removed.

The original-library probe exits zero in 18.529 seconds; the complete run
takes 31.197 seconds. Original CALayer, IOSurface and SFB still transfer
all 256 component pixels with no mismatches, payload `5e446768`, RGBA
`81f61f2b`, a completed reuse fence and normal graphics cleanup. Server
113/start508757 survives, and the next actual Mach callback exits zero in
0.243 seconds. All 159 repository tests pass.

This closes the previous gap between the Qt-to-Indigo-decoder proof and
the finite-host-to-original-HID-callback proof. It measures the retained
parent-right adapters planned for backboardd, using the explicit parent
host domain. The original launchd_sim child endpoint lookup and constructor
route are still unverified. The complete DMG digest is inherited from the
earlier frozen capture; actual used-image hashes are checked again here.
No backboardd startup, SpringBoard frame, application input, production
Wayland input or Simulator acceptance check is proved.

## Larger signature reads preserve the original bridge

Frozen complete composition `display-codesign4096-v39-measured-v1`, SHA
`cbe244a7`, contains 141 verified read-only payloads. It combines accepted
kernel provider `6aa07b00` with only the Darling loader from frozen candidate
`bootstrap-codesign-chunk4096-provider-v1`, SHA `3b4f797a`. The loader hash
changes from `d4d4ccae` to `96b882bf`; all nine other production hashes match
accepted v39. The signature reader uses a 4,096-byte buffer instead of 256
bytes. Frozen offline equivalence covers five original images and 88 boundary
and error cases. Display does not rebuild a provider or edit shared source.

The complete provisional composition `ea7d90ca` is installed in the new owned
prefix, overlay and device `display-native-prefix-v39-chunk4096`,
`display-native-overlay-v39-chunk4096` and
`display-native-device-v39-chunk4096`. Installed provider report
`display-native-provider-v39-chunk4096/snapshot.json` hashes `eaf34609`.
The measured successor changes metadata and adds evidence; its production
bytes are identical. Its component acceptance covers the graphics/HID bridge
only. It explicitly records that all18 has not been rerun with the changed
loader; the accepted v39 full-gate records remain under lineage.

Frozen evidence `display-v39-chunk4096-bridge-capture-v2`, SHA `97b07a7f`,
contains 45 verified read-only payloads. The unchanged original-library probe
exits zero in 18.308 seconds, compared with 21.734 seconds for the preceding
v39 loader. The complete run takes 22.159 seconds versus 25.169 seconds.
The observed probe difference is 3.426 seconds in one run per provider, not an
isolated performance benchmark or an original daemon startup measurement.

Original CALayer, IOSurface and SFB still transfer all 256 diagnostic pixels
with zero mismatches, the same payload `5e446768` and RGBA `81f61f2b`, an
actual reuse fence and normal graphics cleanup. Original HID callbacks reach
mask7, and continuous Indigo registers after finite-host removal. Actual
server48/start1139000 survives and the next Mach callback exits zero in
0.197 seconds. Its ephemeral stderr pipe `2283562` is shared with root
launchd63. The original-file barrier precedes Darling startup. The run uses
the independently frozen DMG digest and hashes the actual original frameworks
on the read-only mount, without another full-DMG read.

The first evidence-packaging attempt collided with its own manifest filename.
That failed directory is retained and is not a valid handoff; the verified v2
capture uses a separate payload filename. No runtime or provider bytes changed
for this retry. Original backboardd initialization, a SpringBoard frame,
application input and all four Simulator acceptance checks remain unverified.

## Anonymous mapping hooks preserve the original display bridge

Frozen `display-v39-anonymous-vm-bridge-capture-v1`, SHA `0701bb25`, contains
44 verified read-only payloads. Display installs the complete accepted
`native-anonymous-vm-provider-v39`, SHA `6aa07b00`, after kernel's corrected
18 gates, BANK, out-of-line copy and 159 repository tests pass. The installed
report `display-native-provider-v39/snapshot.json` hashes `d0bd03a5`. Its
three changed clients are kernel `1b9b9468`, host adapter `1351a6fd` and
simulator adapter `4d3641df`; server `44e99f6d`, loader `567cdff9` and the
other production files remain unchanged. The owned prefix, overlay and
device are `display-native-prefix-v39`, `display-native-overlay-v39` and
`display-native-device-v39`.

Display's read-only review found a concurrent fork window between mmap and
MADV_DONTFORK, plus stale purgeable state after public MAP_FIXED replacement.
The corrected provider locks the actual fork entry and retires replaced
mapping records. Independent review of kernel's retained controls confirms
that a forced competing fork waits until DONTFORK is installed, the actual
child lacks the mapping, failed replacement preserves contents and state,
and successful replacement retires the old state. The frozen capture includes
that review and its measured evidence pointers.

The original-file and read-only mount checks precede the first Darling call.
Startup succeeds in 3.557 seconds with the original ephemeral stderr pipe
`1949934`, shared by server48 and root launchd63. No persistent sink is used.
The unchanged frozen display handoff `6e325cbf` then passes in 25.169 seconds.
Its original-library client exits zero in 21.734 seconds. Original CALayer,
IOSurface and SFB transfer all 256 diagnostic pixels with zero mismatches,
payload `5e446768`, RGBA `81f61f2b`, an actual reuse fence and normal graphics
cleanup. Original HID callbacks reach mask7, and continuous Indigo registers
after the finite host is removed. Server48/start996237 survives and the next
actual Mach callback exits zero in 0.221 seconds.

This run references the independently frozen complete DMG digest `e27aaecf`
and verifies the actual original framework hashes on the read-only mount.
It does not reread the full DMG. The first preparation script had an import
path error after installation but before Darling startup; the retained resume
uses that same prefix and provider. No original Apple file changed. These
are component results; original backboardd startup, a SpringBoard frame,
application input and GUI acceptance remain unverified.

## Removing spawn tracing restores the original display handoff

Frozen `display-v38-tracefree-bridge-capture-v1`, SHA `85dbd5b1`, contains
51 verified read-only payloads. Display installed kernel's accepted frozen
`native-spawnattr-stderr-provider-v38`, SHA `470b21d7`, which includes the
measured all18, BANK and out-of-line copy controls. Exactly two production
files change from the preceding set: host `libxsim_kernel.dylib` is
`cb200ce0` and simulator `libxsim_kernel_sim.dylib` is `b3dafab1`. The server
remains `44e99f6d`, and the loader, host launchd and other provider files are
unchanged. The new owned prefix, overlay and device are
`display-native-prefix-v38`, `display-native-overlay-v38` and
`display-native-device-v38`. Installed provider report
`display-native-provider-v38/snapshot.json` hashes `3df3dedc`.

This run keeps the original ephemeral startup stderr. Both the actual server
and root launchd fd2 point to pipe `1329727`; no persistent file sink or
signal-handling change is used. The original frozen handoff `6e325cbf`
launcher's optional manager-PID query now succeeds, returns actual manager
PID27 and completes `list` with exit zero in 10.508 seconds. No separately
updated launcher is selected. Removing the provider diagnostic resolves the
previous per-user startup failure under the same stderr setup.

The complete unchanged handoff then passes in 27.609 seconds. Its original
library probe exits zero in 23.726 seconds. Original CALayer, IOSurface and
SFB produce all 256 diagnostic pixels with zero mismatches, payload
`5e446768`, RGBA `81f61f2b`, a completed reuse fence and normal graphics
cleanup. Original HID callbacks reach mask 7, with Close skipped under the
existing process-lifetime policy. The continuous Indigo host registers after
the finite host is removed. Server47/start715157 survives, the next actual
Mach callback exits zero in 0.223 seconds, and a final callback exits zero in
0.236 seconds. No original backboardd startup, runtime screen, SpringBoard
frame, application input or GUI acceptance is proved.

The original-file readiness barrier still precedes Darling namespace creation.
This run checks every used original framework hash and reuses the complete
DMG digest measured independently in frozen `c50ac545`, with the original
binding and APFS mount read-only. The redundant fresh rehash exceeded its
180-second recorder bound; its retry was stopped after 39.640 seconds to
avoid competing with bootstrap's original UI loading. Both attempts are
retained, and no fresh full-DMG digest is claimed. Use the frozen original
digest and actual used-image hashes for repeated component checks rather
than rereading the 10.6 GB DMG each time.

## Owned startup waits for the original runtime mount

`tools/start_display_native.py` turns the measured startup order into an
owned-container command. It requires the installed provider report, prefix,
overlay, evidence directory and persistent log path. It verifies the frozen
source and all ten installed production hashes, including the loader, and
refuses an existing live server. Before its first Darling invocation it
waits for original `libSystem.B.dylib` and checks that APFS is mounted
read-only. After startup it records the server identity, verifies the actual
stderr file and checks original-file visibility through a real Darwin lookup.
It never stops a server or container.

Frozen `display-startup-tool-capture-v1`, SHA `77f158cd`, contains 22 verified
read-only payloads. The unchanged display provider and existing v37 prefix
start in 2.136 seconds; server 54/start 658602 survives. The frozen managed
context helper then lists the actual per-user domain and exits zero in
0.618 seconds. The refusal control leaves the earlier live server untouched.
All 159 repository tests pass in 18.934 seconds, followed by a successful
actual Mach callback on that same server. This verifies startup ordering and
provider identity, not an original backboardd startup or GUI acceptance.

## Newer provider passes the display bridge with a persistent stderr file

Frozen capture `display-v37-host-startup-capture-v1`, SHA `c50ac545`, contains
132 verified read-only payloads. It preserves the failed host submissions,
client and host frame chains, live Mach queues and host job fields, the exact
respawn strace, both startup attempts and the successful original-library
bridge run. Working evidence is under `.cache/evidence/display-v37-*`.

Display installed the ten production files from kernel's frozen measured
component snapshot `native-s2c-wake-identity-v37-components-v1`, SHA `47de7449`.
Those bytes match provisional `fdf4c805`; the successor changes metadata only.
Compared with display's preceding installed set, the server, loader and host
and simulator adapters change. The new owned prefix, overlay and device are
`display-native-prefix-v37`, `display-native-overlay-v37` and
`display-native-device-v37`. Installed report `display-native-provider-v37`
hashes `fbe9336f`. The production display handoff stays `6e325cbf`.

The first frozen handoff helper stalls in its optional manager-PID query.
Its actual return frame `0x10000067a` maps to `_vproc_mig_swap_integer`.
Bootstrap's newer frozen helper `bac9c5e9`, snapshot `5feffe39`, omits that
query, obtains the real per-user context and execs host `/bin/launchctl`.
That process then stalls in its initial `vproc_swap_integer` request for
`VPROC_GSK_IS_MANAGED`, before processing `list`. The 60-second control exits
137 after 63.100 seconds. Longer startup allowance does not resolve it.

Read-only host state identifies the missing receiver. The real per-user
launchd job has 45 runs, no live child, raw last status 13 and a ten-second
restart throttle. Its service receive port holds three queued messages and
belongs to neither port set while the job is ignored. Two traced respawns
show the cause directly: our `spawnattr.c` diagnostic writes
`xsim_spawnattr event=0x4` to inherited stderr, gets `EPIPE` and kills the
child with `SIGPIPE`. The trace labels children 534/535 and records their
own PID values 89/90. The parent's matching `CLD_KILLED` reports and raw job
status confirm the termination. The strace SHA is `4a9574a6`. This is a
provider diagnostic failure before per-user launchd startup, not failed
Mach port-set readiness. Kernel received the exact evidence and owns the
provider correction.

Restarting the same display prefix with stdout and stderr redirected inside
the container to a persistent regular file lets the per-user launchd and
all three managed hosts start. No signal disposition or mask changes.
The first retry exposes a separate startup race: APFS mounts in container
namespace `4026533803`, but Darling has already created namespace
`4026534159`, which lacks the original runtime mount. Container hashes pass
while an actual Darwin lookup cannot see original `libSystem.B.dylib`.
Waiting for that original file before starting Darling resolves the race.
Both workarounds preserve the installed provider and reuse the same prefix.

Accepted run `display-v37-durable-bridge-v2/verification.json` exits zero in
21.991 seconds, with 25.568 seconds for the complete run. Original
CALayer/IOSurface/SFB renders and transfers all 256 diagnostic pixels with
zero mismatches, payload `5e446768`, RGBA `81f61f2b`, completed reuse fence
and normal graphics cleanup. Original HID callbacks receive keyboard down/up
and digitizer events, mask 7. Existing policy skips HID Close. The continuous
Indigo host then registers successfully. Server 29/start 625063 survives;
the next real Mach callback exits zero in 0.204 seconds. All 159 repository
tests pass in 14.708 seconds, followed by another successful live Mach
callback. These are component results. No backboardd startup, SpringBoard
frame, application input or GUI acceptance is proved.

Display setup now validates and installs a frozen loader/provenance pair
alongside the other providers, uses the container's original read-only
runtime mount for overlay links and accepts the existing `/ios-mount` link.
The bridge runner verifies the installed loader hash, accepts a separately
frozen managed launcher and allows its outer recorder to observe the inner
timeout's actual exit. No original Apple file changed. The original DMG
hash is `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

## HID probe tears down naturally without IOHIDEventSystemClose

The narrowest change from the close-field result is applied: the probe's
default cleanup no longer calls original IOHIDEventSystemClose; it removes
the callback, prints the resolved but uncalled Close address, and lets
CFRelease take `__IOHIDEventSystemRelease`, which NULL-checks the
notification-port field before IONotificationPortDestroy. The Close call
remains only under the default-off `--close-signal-record` diagnostic, so
the frozen fault captures stay reproducible; that diagnostic build still
compiles. Fixture `display-hid-natural-teardown-source-v1b`, snapshot
`2bbb4b87` (77 payloads), runner `display-hid-natural-teardown-runner-v1b`.
The run is frozen in `display-hid-natural-teardown-capture-v1`, snapshot
`5bbc5166`, working copy `.cache/evidence/display-hid-natural-teardown-v1`
(`runtime-v1b` is the accepted run; `runtime` is the identical first build
whose final line still said "closed", replaced only for wording).

On the unchanged ctl-v6 prefix/provider `457ec3fa` and the same display
server 143/start 211390, the original client exits 0 in 21.107 seconds. The
original keyboard down/up and digitizer callbacks reach mask 7, public stop
returns the main runloop, callback removal returns, Close is skipped, original
CFRelease of the event system returns, parent clearing, retained-runloop
release and pool pop return. The observer's actual wait reaps the child with
raw status 0 (exited, code 0, no signal, no core); no signal-context record
is produced and no diagnostic exit is used. Both observer and HID processes
are absent in the final matching metadata sample. The server survives in
state S with the same starttime and the next actual Mach callback exits 0
in 0.187 seconds; managed host removal again reports ENOENT/status 1. The
container-bound original DMG hashed `e27aaecf` for the record. This is a
component result for one probe's lifecycle; it proves no backboardd startup,
Simulator boot, frame or GUI.

## HID close fault cause: the notification-port field is never assigned

One bounded headless replay on the unchanged ctl-v6 prefix/provider
(installed snapshot `457ec3fa`) uses the committed default-off
`--close-field-readback` instrument, frozen fixture
`display-hid-close-field-source-v1` snapshot `b751c3d4` (77 payloads) and
runner `display-hid-close-field-runner-v1`. The run, offline disassembly and
result record are frozen in `display-hid-close-field-capture-v1`, snapshot
`ea3941df`, with the working copy under
`.cache/evidence/display-hid-close-field-v1`. The container-bound original
DMG hashed `e27aaecf` again before the record was frozen. The server was
started by display after the host reboot: PID 143, starttime 211390, the
same `a82c25fb` capability mask and rtprio 63:63 as before; it survives the
run and the next actual Mach callback exits 0 in 0.189 seconds.

Measured field values. The probe reads the pointer at offset 0x60 of the
object returned by original IOHIDEventSystemCreate (`0x7fa5b37125f0`), the
field that original IOHIDEventSystemClose (unslid `0x2fe06`, IOKit UUID
`1bf481cd`) loads at `0x2fe87` and passes to IONotificationPortSetDispatchQueue.
It is `0x0` after create, after open, after the original SimHIDSystem spawn,
after the three original callbacks (mask 7), after callback removal and
immediately before Close. Close then faults as before: signal 11, delivered
RIP at `IONotificationPortSetDispatchQueue+0x11`, RDI 0, `si_addr` 0x18,
diagnostic exit 211; the observer exits 5 after 50.013 seconds. The field is
never assigned.

Static cause, from the full x86_64 disassembly of the original IOKit (SHA
`4cac30af`): IOHIDEventSystemCreate zero-fills object bytes 0x10..0x1c8 with
`rep stosb` at `0x7cc3b` and then stores only offsets 0x10, 0x18, 0x28..0x50,
0x80, 0x90, 0x98, 0xa0, 0xb0, 0x1a8, 0x1b0 and 0x1b8. Neither Create, Open
nor `__IOHIDEventSystemRegister` stores to 0x60 or calls
IONotificationPortCreate. All thirteen `0x60(%reg)` stores in the image
belong to other object types (HIDEvent, IOHIDElement, IOHIDManager,
IOHIDSession, IOHIDUserDevice, IOMIGMachPort, service/session filters and
clients), and all seven IONotificationPortCreate callers are device, manager,
service and power-management paths. So the field is dead on this build.
Close reads it unconditionally and IONotificationPortSetDispatchQueue's first
instruction is `movq 0x18(%rdi), %rdi` with no NULL guard, whereas
`__IOHIDEventSystemRelease` tests the same field before
IONotificationPortDestroy. No kernel call, Mach operation or unsupported
darlingserver answer is involved; the fault is deterministic user-space
behavior of the original IOKit and cannot be changed without editing an
Apple file.

Who calls Close: nothing inside IOKit, and a byte scan of original
backboardd, SpringBoard, BackBoardServices, SimulatorClient and SimulatorHID
finds no reference to the IOHIDEventSystemClose symbol; BackBoardServices
uses only the IOHIDEventSystemClient API. The display probe's cleanup is the
only caller. The narrowest change is therefore to remove Close from the
probe's cleanup, as the combined bridge probe already does under its
process-lifetime policy; CFRelease of the system keeps the guarded release
path. This is a component result about one original function; it proves no
backboardd startup, Simulator boot, frame or GUI. Managed host removal again
reports ENOENT/status 1 and process absence is recorded separately.

## Frozen UI host bridge passes after owned-container recovery

Frozen `display-ui-bridge-handoff-v1`, snapshot `6e325cbf`, contains 68
verified read-only payloads. Its `ui-bridge-manifest.json` records the exact
host commands, platform-7 injection order, real parent-host endpoint contract
and verification probe. Bootstrap received this immutable handoff directly.
The separately authorized handoff and runtime capture do not resume the
earlier rejected notification-port source audit.

The fresh measured run is
`.cache/evidence/display-ui-bridge-handoff-v2/verification.json`, preserved
in `display-ui-bridge-handoff-capture-v2`, snapshot `45bcccec` with 118
verified read-only payloads. On unchanged installed provider
`457ec3fa`, server 22/start 380341 has the original capability mask
`a82c25fb` without CAP_SYS_NICE and rtprio 63:63. The platform-7 probe exits
zero in 30.720 seconds; the complete run takes 36.870 seconds. The software
renderer is selected, real parent-legacy SFB and Indigo lookups succeed,
original IOSurface allocation crosses sim-to-host XPC, and original
CALayer/IOSurface/SFB presents all 256 pixels with zero mismatches and a
completed reuse fence. Qt receives payload `5e446768` and RGBA `81f61f2b`.
Original HID callbacks receive keyboard down/up and digitizer events, mask 7.
The continuous Indigo bridge then registers successfully after the finite
probe host is removed. Public task-bootstrap lookups still return
`0x10000003`; this is an explicit parent-domain component result.

The combined probe deliberately skips original HID Close under its recorded
process-lifetime policy. It proves neither normal HID cleanup nor original
backboardd startup. The finite Indigo host restarted once after a receive
failure before completing its registration and three sends. Managed removal
reports ENOENT/status 1; host absence is checked separately. The same server
survives and the next actual Mach callback exits zero in 0.390 seconds. The
Qt receiver exits zero after its one diagnostic frame. No display-owned GUI
process remains; subsequent measurements in this dispatch are headless.

Recovery records are under
`.cache/evidence/display-ui-bridge-recovery-v2`. Only `xsim-display` was
restarted. Its APFS runtime mount uses read-only `ro,allow_other` and the
existing frozen Linux fuse library. The shared host mount was restored
read-only as its ordinary owner. The first server recovery inherited excess
Docker exec capabilities; this was detected before the measurements, stopped,
and replaced with the exact original capability mask through `setpriv`.
The accepted measurements use that replacement server and unchanged provider
bytes. No original Apple file was changed.

## Richer supplied HID close context records a zero RDI and address 0x18

One bounded headless replay uses frozen fixture `8addc6c3` and runner
`0b26ac78` on that same v6 provider. It compiles the committed default-off
recorder with no new interposer. Exact commands, output, original image and
provider hashes, and 55 process metadata samples are retained in
`.cache/evidence/display-hid-close-signal-v2-runtime` and the frozen
`display-hid-close-signal-capture-v2` capture, snapshot `ad8c3508` with 111
verified read-only payloads. A fresh SHA-256 command confirms that both the
host-mounted image and the container's read-only bound original DMG equal
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

Original keyboard/digitizer callbacks reach mask 7, public Stop returns the
main runloop, and callback removal returns. After close entry, exactly one
complete 339-byte supplied-context record reports signal 11, siginfo signal
11, Linux-origin numeric code 1, machine size 184 and delivered RIP
`0x76305cccb988`. Its supplied RDI, RSI and RAX are zero; RSP is
`0x7fffffdfcc40`, RBP is `0x7fffffdfcc80` and `si_addr` is `0x18`. The
supplied exception fault-address field instead equals the delivered RIP.
These two supplied address fields are retained separately.

The recorded original IOKit UUID and slide map the delivered RIP to unslid
VM `0x7988`, `IONotificationPortSetDispatchQueue+0x11`. Existing frozen
instruction evidence from the prior successful capture identifies bytes
`48 8b 7f 18`, `movq 0x18(%rdi), %rdi`; the supplied zero RDI produces
effective address `0x18`, matching supplied `si_addr`. This adds the missing
register/address observation. It does not identify the dynamic caller,
faulting thread, earlier lifecycle cause or original pre-conversion context.
The register order agrees with the read-only local XNU
`osfmk/mach/i386/_structs.h:717-737`; the exception-address layout is at
`:1253-1259`. No new notification-port source audit was performed.

Observer wait actually reaps Darwin child 116 with raw status 54016, a normal
diagnostic exit 211. The outer command returns 5 in 29.902 seconds. This
deliberately replaces natural signal termination and normal teardown; Close
does not return. Child container PID 315/start 392097 and observer
312/start 392074 are absent in the final matching metadata sample.
Server 22/start 380341 survives and the next real Mach callback exits zero in
0.213 seconds. The managed host removal again reports ENOENT/status 1; its
process absence is recorded separately. No second HID replay follows.
Baseline timed-wait behavior, normal cleanup and all four GUI acceptance
checks remain open.

## Notification-port source audit stopped; incomplete evidence preserved

The source-only audit stopped after the coordinator reported an automatic-review
rejection. The exact rejected action and reason are not available in retained
context. No retry followed. Recovery only copied and hashed existing local files
into `display-notification-lifecycle-audit-v1-incomplete`, snapshot
`fd6ee380`. Its incomplete-status manifest preserves the
limits and does not establish a dynamic null pointer, fault cause, omitted
scheduling prerequisite or complete fixture/API contract.

No runtime probe, provider/container mutation or shared-source edit occurred
during the audit; it created only local evidence. An earlier read-only search
had no retained completion status and was not inspected or resumed in recovery.
The prior verified HID capture `f4898bca` remains unchanged. This recovery adds
only this progress note and the frozen evidence; it makes no new component or
Simulator acceptance claim.

## Original HID supplied signal context maps to IOKit notification-port access

Frozen `display-hid-close-signal-capture-v1`, snapshot `f4898bca`, contains
214 verified read-only payloads. One bounded replay uses exact reviewed
fixture `82ea43f0`, complete frozen runner `8ed15766`, and the unchanged v6
provider/prefix. The original image and provider hashes pass before launch.
Actual keyboard down/up and digitizer callbacks reach mask 7; public stop
follows before-wait and the main runloop returns. Callback removal returns.
Ordinary setup records 190 loaded image UUID/base/slide/text entries, verifies
the prior default disposition and calling thread's unblocked SIGSEGV mask,
and confirms the installed handler with the explicit `0x440` criterion.

After the close-entry marker, exactly one complete record reports supplied
signal 11, siginfo signal 11, Linux-origin numeric code 1 and valid delivered
RIP `0x7cbdb1b59988`. The observer actually reaps child 571 with raw status
54016, normal diagnostic exit 211. This deliberately replaces natural signal
termination and teardown. No close-return or normal cleanup is observed.
The outer command reports 5 in 20.798 seconds. Child container PID
4151/start 2294495 and observer 4148/start 2294475 are absent in the final
matching metadata sample. Server 45/start 1225279 survives and the next
Mach callback exits 0 in 0.187 seconds.

Offline mapping uses the recorded IOKit slide `0x7cbdb1b52000`, UUID
`1bf481cdb4ff359bbeeee9ec17c6ef3c` and immutable original SHA `4cac30af`.
The delivered RIP maps uniquely to unslid VM `0x7988`,
`IONotificationPortSetDispatchQueue+0x11`. Exact bytes `48 8b 7f 18` decode
as `movq 0x18(%rdi), %rdi`. The original close function statically loads
object offset `0x60` at VM `0x2fe87` and calls that function at `0x2fe8d`.
This is consistent with the armed interval. The record does not include RDI,
the fault address, call stack or faulting thread, so it does not establish a
null pointer, the dynamic caller or the original pre-conversion fault context.
The process-wide action can catch another thread, and image enumeration is
not atomic.

Managed host removal returns ENOENT/status 1. The final process list has no
named host/probe/observer matches, and the host log retains a repeated listener
ready line. These observations remain separate from original cleanup, which
is unverified. No debugger, deliberate fault, new interposer, provider change,
privilege change or Apple modification occurs. No retry follows. The original
baseline timed-wait defect and all GUI/application-input checks remain open.

## Caught signal recorder termination control passes

Frozen `display-signal-termination-capture-v1`, snapshot `10e2b823`, contains
100 verified read-only payloads. The compiled source proposal `82ea43f0` and
independent review `6f745db2` precede this one standalone execution. The
source-owned child catches public SIGUSR1, records only its supplied signal
context, then calls process-local Linux exit_group with diagnostic status 211.
It does not trigger a memory fault or fatal signal.

On the unchanged v6 provider/prefix, one complete 129-byte record reports
signal 30, siginfo signal 30, Linux-origin numeric code zero and valid
nonzero delivered RIP `0x76a454455f4b`, with mode `diagnostic_exit211`.
The observer actually reaps child 552 with raw status 54016, WIFEXITED true
and exit code 211. The outer command reports 5 in 20.511 seconds, reflecting
the observer's nonzero-child policy. There is no unexpected survival marker,
second record or diagnostic exit 212.

Child container PID 3738/start 2257597 and observer 3735/start 2257580 are
absent at the last of 39 matching metadata samples. Server 45/start 1225279
remains alive and the subsequent Mach callback exits 0 in 0.183 seconds.
These actual reap and survival checks matter because the raw termination
bypasses ordinary interrupt_exit. No action/mask restoration, natural signal
exit, core behavior or normal cleanup is claimed after the deliberate exit.

The new handler's three indirect call sites are its one raw write and the
process-local exit 211/212 paths. If an exit call unexpectedly returns, it
stays in that local termination path until the external diagnostic deadline;
it cannot fall through to a faulting context. Output may still be partial,
blocked or absent, which would fail the diagnostic. All 91 tests pass.
The prior caught-control object and disabled HID object remain byte-identical.

The separate default-off HID source is compiled but unexecuted. It would
record ordinary dyld image UUID/base/slide/text metadata and arm the public
SIGSEGV action after callback removal, around the existing close call and
its phase logging. The action is process-wide; the queried signal mask is
only the calling thread's. A record alone would not prove that Close or the
main thread faulted. Dyld enumeration is not atomic. This harmless terminating
control does not establish fatal-context parity or authorize a HID replay;
original HID fault locations, cleanup and all four GUI checks remain open.

## Caught public signal context control passes with explicit flag limits

Frozen `display-public-signal-context-capture-v3`, snapshot `385ba7ab`,
contains 279 verified read-only payloads and retains both strict failed
fixtures. Default-off fixture `12093fb5` adds a separately selected v6
criterion: readback flags must equal exactly requested flags OR `0x400`,
and restoration flags must equal exactly saved flags OR `0x400`. Unknown
extra bits still fail. The raw comparisons remain visible and fail as before;
this criterion does not claim full XNU sigaction parity.

One ordinary supervised SIGUSR1 execution on the unchanged v6 prefix/provider
exits 0 in 20.198 seconds. Actual child wait 541 returns raw status zero.
Observer container PID 3344/start 2155357 and child 3347/start 2155373 verify
the existing bridge; the child also verifies original libc and provider
platform bindings. SIGUSR1 is explicitly unblocked before the public self
signal. Exactly one complete 124-byte record reports signal 30, siginfo
signal 30, Linux-origin numeric code zero and valid delivered RIP
`0x7aa054328f4b`. Its byte count matches the handler's single raw write.
The supplied RIP is not claimed as an original fault location; the adapter
and server context-conversion caveat remains.

Installed flags are exactly `0x440`; restored flags are exactly `0x400`.
The original default disposition, action mask zero and thread mask zero
restore correctly. The output explicitly retains `registration_exact=0`,
`restore_flags=0` and `restored_exact=0`, alongside the successful limited
provider criterion. All public setup/restoration calls succeed. Both
processes are absent in the final matching identity sample. Server
45/start 1225279 survives; the next Mach callback exits 0 in 0.186 seconds.

The handler source is unchanged from the audited atomic revision. Strict
compilation, ABI/format bounds and linked object checks pass: default mode
imports nothing, the handler's only call is its verified raw write, and
all signal-shared fields use lock-free atomic storage. The 90 repository
tests passed during this source result. No fatal signal, HID replay,
interposition, debugger, provider change or Apple modification occurred.
This proves the narrow caught-context diagnostic. It does not establish
fatal-signal behavior, general mask fidelity, original HID teardown or
fault locations, application input, or any Simulator GUI acceptance check.

## Public signal registration exposes a private readback flag

Frozen `display-public-signal-registration-capture-v2`, snapshot `a3b25ef0`,
contains 205 verified read-only payloads, including the failed caught-control
capture `ae950fc7`. The first control never requested a signal: its exact
installed-action comparison failed, then the observer reaped child 518 with
raw status 1792, a normal exit 7. That fixture omitted individual readback
values, so its combined restoration mismatch did not establish that the
handler or masks failed to restore.

The separate registration-only fixture `0280e12f` excludes signal requests
and verifies the actual original libc and provider platform UUIDs. Its one
execution records installed function and mask equality, with actual flags
`0x440` against requested `0x40`. Restoration returns the saved default
handler, action mask zero and thread mask zero exactly; returned flags are
`0x400` against saved zero. Every API call returns zero. The observer reaps
child 529 with raw status 1792, normal exit 7, in a command reporting outer
status 5 after 20.873 seconds. Child container PID 2946/start 2123159 and
observer 2943/start 2123144 are absent from the final metadata sample.
Server 45/start 1225279 survives and the subsequent Mach callback passes in
0.194 seconds. No signal is requested and stderr is empty.

This confirms the source prediction. Original Apple libc `a9c74bab` forwards
sigaction to platform `4a6f97ef`; its wrapper ORs private validation bit
`0x400` at VM `0x3fec`. Pinned platform `5a3e5b52`
`src/setjmp/generic/sigaction.c:35-36,60-67` matches those bytes. Actual v6
kernel `2b17a320` stores raw flags at `0x61275-0x61283` and returns them at
`0x6121b-0x61229`, matching pinned Darling XNU `fa29287a`
`sys-sigaction.c:90-101`. The local read-only XNU
`bsd/kern/kern_sig.c:472-474` handles this validation bit separately and
applies `SA_USERSPACE_MASK`, defined at `bsd/sys/signal.h:484`.
The exposed private bit is an adapter discrepancy. It does not establish
failure to restore the disposition or either mask.

Both recorder fixtures remain default off. The revised handler uses only
compile-time-verified lock-free atomic shared fields, a fixed output buffer
and one indirect raw write call. ABI, format and object audits pass, as do
90 repository tests in 11.157 seconds. No handler invocation or delivered
context is verified yet. Any later caught control must state its limited
provider-specific flag criterion explicitly; full XNU readback parity,
original HID fault locations, normal cleanup and GUI acceptance remain open.

## Ordinary observer self-SIGTERM child wait passes

Complete frozen `display-observer-wait-controls-capture-v1`, snapshot
`c387c72c`, contains 158 verified read-only payloads, including the independent
normal-child capture `e72a16a5`. The signal child is a separate compile-time
opt-in of our identity probe. It verifies the loaded bridge, sets SIGTERM's
public disposition to default, uses public `sigemptyset`/`sigaddset` and
`sigprocmask` to unblock it, and queries the actual mask before signaling
only itself. All setup calls return success and the actual mask is zero.
Any unsupported setup or blocked TERM would terminate the control as a
failure before signaling. The default probe object remains byte-identical
to the previously passing object. All 88 tests pass in 10.214 seconds.

One supervised execution on the unchanged v6 provider records observer
Darwin PID 504/container PID 2071/start 1889176 and child Darwin PID
507/container PID 2074/start 1889193. The actual child self-signal request
is followed by observer `waitpid` return 507 with valid raw status 15.
The normal wait record reports signal 15 and no core flag, proving child
reaping. No unexpected self-kill return is observed. The child is absent
from the final metadata sample. The observer then follows its existing
policy of returning 5 for a nonzero child status; its matching retained
single-task zombie has Linux stat field 52 equal to 1280, a normal exit 5.
The outer CLI reports 1 in 21.895 seconds. These three statuses are distinct.

Forty-one dependency-free metadata samples and exact commands preserve that
ordering. Server 45/start 1225279 survives and a subsequent actual Mach
callback exits 0 in 0.218 seconds. This control introduces no HID replay,
memory fault, debugger, interposer, privilege change or Apple modification.

Exact pinned Darling XNU `fa29287a` `wait4.c:40-46` replaces only the low
seven signal bits and preserves the core bit. Retrieved `duct_signals.c:25-26`
and `:33-34` map SIGSEGV and SIGTERM to their Darwin equivalents. The local
read-only XNU `bsd/sys/_types.h:96` and `bsd/sys/signal.h:103,490` supply the
signal-set ABI and TERM/unblock constants. These static facts do not establish
a returned status 139 at runtime. Both ordinary child wait controls pass;
the earlier HID and observer SIGSEGV causes, their relation, normal HID
cleanup and baseline timed wait remain unresolved.

## Ordinary observer normal-child wait passes

Frozen `display-observer-normal-wait-capture-v1`, snapshot `e72a16a5`, contains
77 verified read-only payloads. Opt-in `XSIM_OBSERVER_WAIT_PHASES` adds flushed
markers directly before and after the actual `waitpid`, preserves errno around
logging, reports whether status and errno are valid, and retains the existing
EINTR retry. Default observer behavior is unchanged. Strict compilation passes;
all 88 repository tests pass in 10.278 seconds.

On unchanged v6 provider/prefix, the existing finite identity probe first
passes alone in 22.165 seconds. The dependency-free reader also passes its
live identity and stale-start-time controls. One supervised execution then
exits 0 in 22.517 seconds, with empty stderr. The observer is Darwin PID 493,
container PID 1644/start 1863460; its child is Darwin PID 496, container PID
1647/start 1863478. Both verify the pinned loaded bridge. The child follows
the same `bootstrap-context-exec` route, selects its real context and returns 0.

The observer logs wait entry and an actual return of child PID 496 with valid
raw status 0. Its normal `host_wait` record reports exit 0 and no signal.
This establishes actual child reaping. Forty-two dependency-free metadata
samples include the observer's lifetime; the final read reports ENOENT for
both identities. Server 45/start 1225279 survives and the subsequent actual
Mach callback exits 0 in 0.194 seconds. No HID replay, debugger, interposer,
privilege change or Apple modification occurs.

This control establishes the ordinary normal-child wait path. It does not
establish the signaled-child path or explain the prior HID and observer
SIGSEGV statuses. The HID close fault, baseline timed wait and normal HID
cleanup remain unresolved. No application input or Simulator UI is verified.

## Original HID and observer terminal status identified

Frozen `display-hid-linux-identity-capture-v1`, snapshot `2c35e90c`, contains
114 verified read-only files. The opt-in identity fixture `82dd49b1` resolves
only the already-loaded `__linux_syscall`, checks its pinned UUID,
and records full self stat/status plus the PID namespace. External preflight
verifies installed provider and original image hashes. The standalone entry
control exits 0 in 22.271 seconds. All identity options default off; no
interposition, debugger, privilege change or Apple modification is involved.

The earlier ordinary observer capture `31cd0ce9` recorded successful spawn
but no wait result. Its outer status 1 did not establish the child's cause.
The new single replay again delivers mask 7 and calls public stop after
before-wait. The main runloop reports STOPPED 2, sleep returns, callback
removal returns, and the final marker remains `close_system before`.
The outer command exits 1 in 21.910 seconds without a Darwin wait result.

Actual entry identities map observer Darwin/Linux-inner PID 449 to container
PID 1348, start time 1803086, and HID PID 452 to container PID 1351, start
time 1803106. Both use namespace `pid:[4026534142]`. The initial external
reader fails all 29 attempts because the container lacks Perl `JSON::PP`.
Those failures remain saved; they provide no lifetime samples.

A subsequent dependency-free read captures both retained identities with
matching start times, NSpid pairs and namespace. Each has `Threads: 1`, a
single task directory entry equal to its zombie leader, and leader/task
stat field 52 equal to 139. This is Linux wait-style signal 11 with the core
flag. No surviving tasks are observed. The field is not the outer command's
exit status, and the core flag does not establish an available dump. The
internal fault PCs, any common cause, and normal HID cleanup remain unknown.
Both zombies are now parented by PID 60. Server PID 45/start time 1225279
survives and the subsequent actual Mach callback exits 0 in 0.190 seconds.

Frozen dependency-free reader `33d5533a` passes an ordinary live-shell control
and rejects a deliberately stale start time before task capture. The first
reader's host syntax check was insufficient to establish container module
availability. No additional HID replay was performed to repair that failure.
All 88 repository tests pass in 10.132 seconds.

Pinned Darling XNU `fa29287a` `wait4.c:24-46` forwards the real Linux wait and
then translates signal bits. The saved loader `elfcalls/threads.c:327-376`
retires individual threads and parks a retiring main thread; that source
alone does not explain either observed fault. Local read-only XNU
`bsd/sys/wait.h:136-158` defines Darwin wait decoding, but this run contains
no returned Darwin wait status. Existing generic CF timer/source controls,
original SFB frame/fence/reaping evidence and the unresolved baseline HID
timed wait retain their separate scopes. No application input is verified.

## Original HID explicit stop wakes the runloop; close remains unresolved

Frozen `display-hid-public-stop-capture-v1`, snapshot `11a50ba1`, contains 45
verified read-only payloads. The 20-file fixture `33c90909` adds an opt-in
`--public-stop-control`, requiring the public activity observer and excluding
the Mach trace interposer. The default timed-wait probe is unchanged. Actual
main-runloop retention and the original CF UUID are verified before HID setup.
Only the existing HID host-registration adapter is inserted.

The original keyboard down/up and digitizer callbacks again advance the
actual mask through 1, 3, 7 on non-main Darwin threads 19459, 15619 and 19203.
After mask 7, thread 19203 calls public CFRunLoopStop exactly once. Its entry
reports active RunInMode, one before-wait observation and zero after-wait
observations. The void stop call returns. Main thread 1287 then emits
for the first time after-wait and exit, and RunInMode returns 2, stopped.
The existing usleep returns 0. This establishes the explicit cross-thread
stop/wakeup control through original CoreFoundation; it does not establish
correctness of the unchanged 0.05-second deadline.

Normal cleanup removes the callback and reaches the before marker for
IOHIDEventSystemClose. No close return, system release, parent-reference clear,
retained-runloop release or pool-pop marker follows. The outer darling command
returns status 1 after 22.193 seconds. No raw original-child wait status or
fault PC is captured, so a deliberate exit, signal, crash or specific unsupported
operation is not established. Normal HID cleanup remains false.

The host log records the genuine 24-byte registration and all three event
sends. The after-process listing has no named Indigo host, but managed remove
returns ENOENT and no host wait record proves reaping. Existing defunct processes
remain in the listing; their ownership is not inferred. Server 45/starttime
1225279 survives, and the separate subsequent Mach callback control exits 0 in
0.189 seconds. Provider and original-image hashes match the v6 baseline, and
all 88 repository tests pass. No application input or iOS screen is proved.

Source-only close review `display-hid-close-source-v1`, snapshot `167206dd`,
contains 13 verified read-only payloads and the exact proposed supervisor
command. Original IOKit entry VM 0x2fe06 consumes a system pointer and 32-bit
options, matching the fixture call. Its disassembly calls notification-port
unscheduling at 0x2fe8d, event-server unscheduling at 0x2fe99, session close at
0x2fea7, then locking and asynchronous cleanup. These are static call sites,
not observed failure sites. The [pinned Apple IOKitUser declaration](https://github.com/apple-oss-distributions/IOKitUser/blob/323ead896d04424f87184d8f6ff0cce811aab106/hid.subproj/IOHIDEventSystem.h)
and its adjacent source file are empty and supply no additional signature evidence.

The exact frozen host source matches current `indigo_host_probe.c`: lines
24 through 43 receive one registration, send three events, release the send
right and listener, then exit. It has no close acknowledgement protocol; this
does not make the original close operation unsupported. The smallest next
ordinary diagnostic is the already-tested frozen `host-process-observer`
`--observe` mode around the unchanged context launcher and public-stop probe.
It would record actual posix_spawn and waitpid status without debugger
attachment or another import interposer. This proposal has not been executed.

## Fixture-only Mach transport trace fails its entry control

Frozen `display-mach-transport-trace-capture-v1`, snapshot `b1f64fee`, contains
95 verified read-only payloads. Both builds and exact bounded executions are
preserved alongside baseline snapshot identities. No HID trace replay ran.
The actual production provider, prefix, original Apple hashes and server
45/starttime 1225279 remain unchanged.

The separate diagnostic library wraps public mach_msg, mk_timer_arm and
mach_port_insert_member. Source forwards each call once with unchanged scalar
arguments/results and preserves errno. Logging stays disabled until explicit
fixture enable verifies forwarding UUIDs. Fixed stack buffers and the pinned
Linux syscall bridge avoid allocation and Mach calls in the logging path;
detailed entry/return pairs are capped per API at 64 main-thread calls and 16
other-thread calls. Counts continue beyond those caps. These are source and
build properties; runtime forwarding and hook visibility are unverified.
XNU `osfmk/mach/mach_traps.h:97` documents the seven-argument message trap,
line 675 the timer deadline, and `osfmk/mach/mach_port.defs:486` the port-set
membership parameters.

The first frozen fixture `c0d05301` selects the genuine bootstrap context,
then exits 1 after 21.222 seconds before the CF fixture entry marker, with
empty stderr. Its link interface requests kernel-library current version
1.0.0 while the actual frozen library reports 0.0.0. A corrected fixture
`0423adcd` removes that direct library dependency and instead resolves the
already-loaded syscall bridge during explicit enable, then verifies its UUID.
The single authorized follow-up also selects context, then exits 1 before
fixture entry after 21.283 seconds, again with empty stderr. The dependency
mismatch is not an established cause, and removing it did not restore entry.

Neither execution reaches identity verification, trace enable or any hook
marker. Runtime testing stops at this instrumentation failure. It does not
identify the original HID wait operation or overturn the earlier independent
CF source/timeout/timer/cleanup pass. Both diagnostic builds pass strict
compiler warnings; 88 repository tests pass. No Apple file or live provider
was changed, and no debugger was used.

A separate public-stop fixture could test actual asynchronous callback and
close behavior while preserving the unresolved timed-wait result. Revisiting
import tracing would first require an isolated inserted-library entry and
forwarding control. No receive or timer backend patch follows from these
failed entry controls.

## Original HID public runloop activity boundary

Frozen `display-hid-activity-capture-v1`, snapshot `2970fd00`, contains 33
verified read-only payloads. Fixture snapshot `fbb4555c` records source/build
provenance and original image identities.

Opt-in `--runloop-activity` keeps the original RunInMode arguments, usleep and
iteration limit unchanged. A public observer checks actual installation in the
current runloop and verifies the original CoreFoundation UUID. Logging caps
activity details at 32 and callback identities at 16, retains atomic counts,
and emits aggregate activity counts at powers of two. Default probe builds
do not enable this instrumentation.

One bounded execution exits 137 after 75.063 seconds. Main Darwin thread port
1287, reported by public pthread APIs with main=1, emits exactly entry,
before-timers, before-sources and before-waiting. No after-waiting, exit,
RunInMode-return, usleep or cleanup marker appears. Original keyboard down/up
and digitizer callbacks execute on non-main Darwin thread ports 13827, 18179
and 14595; the actual atomic observed mask advances 1, 3, 7. These are Darwin
thread-port identities, not Linux TIDs.

This locates the conditional main-thread boundary between public before-wait
and after-wait observations. It does not identify an internal receive, port-set,
lock or wakeup operation. The older local CFRunLoop reference places these
activities at lines 2435 and 2509, surrounding port-set insertion, unlocking
and Mach receive; it is not the current original implementation. The passing
independent CoreFoundation control remains evidence against a generic timer
failure. No teardown operation is reached.

Same server 45/starttime 1225279 survives; a subsequent actual Mach callback
control exits 0 in 0.196 seconds. Managed remove returns ENOENT, as recorded.
All 88 repository tests pass. A future separately labelled public-stop control
could invoke CFRunLoopStop after the real callback mask reaches 7 to test
explicit wakeup and cleanup, while preserving this unchanged-wait baseline.
That would not establish correct deadline behavior or application input.

The source-only `display-hid-transport-trace-proposal-v1` records a possible
fixture interposition seam. Actual original CoreFoundation imports mach_msg,
port-set membership and mk_timer functions. The proposal forwards exact
arguments/results once, uses bounded scalar logs, and validates forwarding
identity and trace visibility first on the passing CF control. At that activity
checkpoint, no trace library had been built or run. XNU `osfmk/mach/mach_traps.h:107` and line 118 document
the packed-message and overwrite trap ABIs; native `mach_msg2.c:102` through
line 110 shows the existing adapter's receive-port/options/timeout forwarding.
A wrapper observation would not alone prove a server or transport defect.

## Independent original CoreFoundation timed-runloop control

Frozen `display-cf-runloop-capture-v1`, snapshot `7bb85087` with 18 verified
read-only payloads, records one independent platform 7
execution on the unchanged v6 provider/prefix, with no HID initialization or
inserted adapter. Original CoreFoundation UUID `73bd3cb3` and SHA `ec19d9e0`
are verified. The fixture retains a real source0 and checks valid/contained
state, so the idle test cannot pass through an empty runloop mode.

The signaled source invokes its actual callback once and returns handled-source
4. The same unsignaled retained source then returns timed-out 3 for 0.05 seconds,
with 51,662,193 elapsed Mach ticks. A real one-shot 20 ms timer invokes its
callback, calls public CFRunLoopStop and returns stopped 2. Normal invalidation
and release complete; the process exits 0 in 22.609 seconds including startup.
The fixture is `native/display/cf_runloop_timed_probe.c`; frozen source/binary
kit `757b1b33` includes build commands and Apple's public ABI reference hash.

This rules out a generic failure of timed CFRunLoop operation in this control.
The earlier wait remains conditional on original HID initialization/activity.
The older local CoreFoundation reference describes source callbacks, main-queue
service and timeout wakeups, but does not establish which current original
branch blocks. No broad timer fix follows. A next bounded diagnostic can use
public CFRunLoopObserver activity markers around the unchanged HID runloop
call. A separate async-callback/close fixture could measure cleanup without
that optional call, but must not be presented as runloop acceptance.

## Original HID callbacks and preserved frame on v6

Current owned container `xsim-display` uses `display-native-prefix-ctl-v6`,
`display-native-overlay-ctl-v6` and `display-native-device-ctl-v6` under
`.cache/large`. Source provider `display-workloop-integration-candidate-v6`
snapshot `9fa6d36f` has 1,258 verified read-only payloads. Its nine existing
production artifacts match v5 byte-for-byte; it adds the exact corrected host
launchd SHA `cedfb834` and its frozen v22c source/build provenance. Installed
snapshot `display-native-provider-ctl-v6` SHA `457ec3fa` records that composition.
The earlier v19d accepted frame and v5 lifecycle captures remain intact.
This tested component provider is based on v22c. It does not include kernel's
later boot-session UUID or truthful memory-entry changes and is not the final
combined provider for UI staging.

A finite source-owned diagnostic first acquired the actual bootstrap and
MIG 418 per-user context on v5, then timed out in the manager-PID query.
The 75.113-second result is frozen in `display-context-acquisition-capture-v1`
snapshot `bb554bf5`. Read-only identity showed installed host launchd SHA
`972e2603`, differing from the corrected `cedfb834` optional tenth artifact in
v22c/d. Display's v5 package had omitted that artifact. This resembles the
historical host SETEXEC refusal, but no current child refusal was measured.

After adding that exact host artifact, the identical context probe exits 0
in 0.407 seconds. Actual acquisition, manager query, replacement/restoration
of its own Task4 and right release all succeed. This directly establishes
context-call recovery. The owner container stop exceeded its grace period;
that was recovery, not a clean lifecycle result. Fresh server 45/starttime
1225279 uses actual UID/GID 0, capabilities `a82c25fb` without CAP_SYS_NICE and
rtprio 63:63. Its read-only original runtime mount and Apple hashes were
rechecked before probes. No debugger attachment was used in this sequence.

Managed HID submission now succeeds. The unchanged original SimulatorClient,
SimulatorHID and IOKit path performs its actual 24-byte host registration and
receives three real Mach messages. Original IOHIDEventSystem callbacks report
keyboard page 7/usage 4 down and up, then digitizer x=0.25/y=0.75 with range=1
and touch=1. The client later hits its external timeout with exit 137, so this
is callback delivery evidence only. A cleanup-marker replay repeats the
callbacks but never prints its first cleanup marker, narrowing the wait to
the preceding CFRunLoopRunInMode/usleep loop. It does not establish a cleanup
failure. The final unchanged-call phase probe, frozen kit `001e731c`, prints
`iteration=0 mask=0 runloop before`, then all three original callbacks, but no
runloop-after or usleep marker before exit 137. Thus the first
CFRunLoopRunInMode(default, 0.05, true) does not return within the external
bound. No sleep, loop-condition recheck or cleanup operation is reached.
The same server survives and the next actual Mach callback control passes.

The original IOSurface/CALayer/SFB frame, fence and cleanup diagnostic passes
on this same v6 provider. The original client exits 0 in 25.218 seconds,
renders 256 correct pixels, receives its real reuse fence and completes normal
CF cleanup. Source/audit PID 204, generation 272, SFB sequence 1 and surface
12451841 match the trace. Payload SHA `5e446768` and Qt RGBA SHA `81f61f2b`
match the accepted v19d frame; Qt exits 0. The actual supervisor reaps its
IOSurface child with waitpid(190)=190, raw status 15 and errno 0. Both host
processes are absent afterward; server 45/starttime 1225279 survives.

Two failed frame-readiness attempts are retained. The existing observer first
queried the inherited system namespace and received 1102. Its new explicit
`--lookup-user` mode acquires a real per-user context; ordinary lookup remains
unchanged. The verifier checks that its actual manager PID matches both managed
submissions. The second attempt found IOSurface but queried SFB before its
ready marker. Optional bounded polling now retries only actual unknown-service
replies and records every attempt. The passing run's first lookup succeeds;
manager PID 186 matches both submissions. Frozen observer kit `4496d622`
retains the prior listener and Qt bytes unchanged.

Complete handoff `display-workloop-runtime-capture-v6`, snapshot `587bb046`,
contains 1,507 verified read-only payloads, including the full v6 provider,
compiler inputs, host source/build provenance, exact diagnostic source diffs,
all failed and passing runtime captures, original hashes and execution records.
`result.json` states the component scope and remaining CoreFoundation boundary.

The new replay uses the actual `callbacks mask=7` spelling; earlier archived
scripts remain unchanged. All 88 repository tests pass. The original HID
consumer is a diagnostic callback, not BackBoard or application input. No
SpringBoard frame, real iOS application interaction or Simulator boot is claimed.

## Real ctl530 scheduling and fork lifecycle

Reviewed frozen candidate `display-workloop-integration-candidate-v5`
(snapshot `fa0b46b7`) is installed only in `xsim-display`. Its 41 adapter
objects and five libraries reproduce byte-identically. The current owned
prefix, overlay and device are `display-native-prefix-ctl-v5`,
`display-native-overlay-ctl-v5` and `display-native-device-ctl-v5` under
`.cache/large`. The accepted v19d display prefix and original frame/fence/reaping
capture remain preserved; this candidate has not replaced that acceptance.

The actual typed pthread helper passes invalid-argument and new-thread state
controls. With rtprio 0 and no CAP_SYS_NICE, ctl create returns EPERM and
publishes no queue. With inherited rtprio 63:63, real workers read back Linux
SCHED_RR/63, outside-QoS 1 and the registered TSD4 priority. A real pthread
key destructor observes restoration after the callback returns. Normal workers
restore SCHED_OTHER/0 and outside-QoS 0. A fresh worker created inside a child
forked from an RR callback inherits RR63 and restores that actual prior policy;
the inherited callback thread then restores its original SCHED_OTHER/0 state.

The corrected lifecycle control exits 0 in 0.414 seconds. It forces actual
scheduler denial after successful creation, verifies synchronous error wakeup,
releases the terminal queue and reuses its ID. Live notes survive ctl release,
then final deletion retires the queue. Ordinary fork and fork inside the real
callback both create fresh child queues using inherited callback registration,
return child status 0, and preserve further parent callbacks.

These checks run with genuine Linux UID/GID 0. Effective, permitted and bounding
capabilities are `a82c25fb`; CAP_SYS_NICE is absent. The earlier UID/GID 1000,
zero-capability fixture remains a separate scheduler feasibility result. Live
nonroot startup failed before helper main because host memberd requires root;
those timeout/refusal records remain in the frozen v4 capture. No runtime
zero-capability claim is made.

Kernel review identified terminal manager-error retirement and fork-child
cleanup gaps in v3. V4 corrected those and passed scheduling, error and live-note
controls, but an isolated ordinary-fork test exposed a child NULL map at
`libxsim_kernel + 0x12748`, `map_delete + 0x18`. Existing kqueue child cleanup
cleared the map while retaining a completed pthread_once token. V5 resets the
actual typed token with PTHREAD_ONCE_INIT, as reviewed by kernel. Parent and
child GDB captures, the failed isolated control and passing earlier controls
are preserved in `display-workloop-runtime-capture-v4` (snapshot `a6741aac`).
The corrected control is frozen in `display-workloop-lifecycle-controls-v5`
(snapshot `e2255be9`). Production kernel sources remain unchanged by display;
reviewable source changes are in the frozen candidate.

Root platform 7 startup also required a readable original runtime mount.
`display-root-runtime-environment-capture-v5` (snapshot `caaa588f`) records the
old/new container configuration and identical image, frozen installed provider
bytes, read-only DMG bind, own read-only allow_other APFS mount and overlay link
changes. The same v5 prefix is reused. Original libc SHA `a9c74bab` and
launchd_sim SHA `8ec3fd55` match; no Apple bytes changed. The old container is
stopped as `xsim-display-before-root-mount-v5`. Current server 84 has the same
verified rtprio 63:63 and capability mask. The shared host mount is unchanged.

The original platform 7 workqueue, workloop, posix_spawn and bootargs checks
pass on server 84 in 22.05, 21.35, 86.55 and 20.62 seconds respectively.
The same server survives; exact records are under
`.cache/evidence/display-workloop-v5-spawn-regressions-mounted/`.

The unchanged original libc ctl530 contract passes in 31.59 seconds. Its
32-byte flags 3, priority 63, policy 2 request now creates a real queue;
duplicate, release, absent-ID, recreate and invalid-argument controls return
the expected actual results. This crosses the former errno 78 boundary without
establishing original HID adoption. Public WATCHPORTS modes five, exec, fork,
signal and failed-exec-preserves also pass, with unchanged parent task 4,
zero parent watches and zero remaining transactions.

The subsequent existing host launcher submit and remove commands both time
out with exit 137 after 75.05 and 75.10 seconds. Neither emits its first status
marker. No IndigoProbe log appears and the original HID client never launches.
Saved stacks place the remove process in an adapter RPC receive and host
launchd in receive/select waits. `native/display/bootstrap_managed_launch.c:14`
through line 18 puts special-port retrieval, legacy user-context acquisition,
manager query and special-port replacement before that marker. The saved
capture does not identify which operation blocked or exclude initialization.
The user-context helper sends MIG 418 at `native/display/bootstrap_legacy.c:71`
and requests a real 5-second Mach timeout at lines 39-40.

The last captured state, at 2026-10-15 08:38:44 UTC, has server PID 84 with
starttime 1050880, host launchd 99 and the read-only runtime mount process 47.
The same server then passes the real dispatch/Mach send-and-receive control
in 0.198 seconds. This is a recorded state, not a fresh inspection. Following
the coordinator's read-only restriction, no additional debugger attachment,
runtime probe, process change or container/provider mutation was attempted.

Frozen `display-workloop-runtime-capture-v5` snapshot `622d072f` contains 60
verified read-only payloads: exact commands, outputs, elapsed times, Apple and
provider hashes, saved stacks/maps, executed staging scripts and linked
manifest copies. `result.json` records the next diagnostic proposal: add
before/after markers around those actual context operations in a separate
finite owned probe after review and renewed runtime authorization. Preserve
real errors and timeouts, and establish context acquisition before submitting
a job. The archived replay script's unused callback-success predicate has a
spacing mismatch; no client ran and no success depends on it.

The existing display verifier now accepts optional `--user` so a future replay
can use the genuine Linux identity owning the server. All 88 repository tests
pass. Original HID adoption, the v5 original frame/fence/reaping replay,
SpringBoard rendering, application input and Simulator boot remain unverified.

## Reproducible ctl530 integration build

Frozen `.cache/large/display-workloop-integration-candidate-v3/snapshot.json`
(SHA `6b5e6be3`) combines kernel's frozen WATCHPORTS v22c inputs with the
ctl530 backend and genuine typed pthread bridge. It is a review candidate,
with no installed-provider or runtime acceptance claim. Kernel received it
for review before any owner installation.

The complete source build exits 0 in 4.63 seconds. The existing checked pthread
patcher initially rejected the bridge's insufficient load-command padding.
Relinking our own pthread from the same frozen inputs with `-headerpad 0x400`
provides that space; all four existing workqueue entry redirects then apply.
The patched library retains all 191 installed x86_64 exports plus the helper.
The checked kernel patcher binds syscall-table slot 530 to the actual ctl
implementation, and both host and platform 7 adapters link successfully.

All 41 adapter objects and all five generated provider libraries reproduce
byte-identically from the frozen compiler inputs, six link libraries and
checked patchers, without source headers, SDK or network. The portable replay
exits 0 in 2.74 seconds. Host adapter SHA is `daad0571`, patched pthread
`4150c8d1`, and patched kernel `2b17a320`. The bundle also includes a compiled
helper smoke probe for rejected arguments and real new-thread state changes;
it has not run. The existing original-libc ctl probe and scoped rtprio launcher
are included for the subsequent runtime experiment.

Exact build and replay records are indexed in
`.cache/evidence/display-workloop-integration-v3/verification-commands.json`.
The frozen capture above has SHA `bc66f4cf`; both snapshots pass the shared
verifier. No Apple image ran for this build, and no server, prefix or installed
provider changed. The live display domain remains at v19d, preserving the
accepted original CALayer/IOSurface/SFB frame, fence and host-reaping result.

## Complete typed pthread bridge build

Frozen handoff `.cache/large/display-pthread-outside-qos-candidate-v2/snapshot.json`
(SHA `8fb7d1b6`) contains the complete x86_64 library, its source patch, exact
compiler inputs and a portable rebuild script. The missing headers came from
the recorded Darling pins: Libsystem `84dd2bf7` and dyld `f4df8679`.
All 205 cached pthread source files match the fetched `99902928` archive.
Every consumed source/header and all four link libraries have recorded hashes;
the local read-only XNU reference remains clean at `f6217f89`.

The helper compiles inside actual pthread.c and uses the genuine inline
signature check and private munge token from `src/inline_internal.h:168`.
Its only added export is `int xsim_pthread_workloop_outside_qos(int enabled)`:
0 or 1 changes the current thread's typed field and returns its previous state;
other arguments return -1. It neither schedules the thread nor adopts a
workloop identity. No validator stub or guessed-offset write is used.

The complete library links and retains all 191 installed x86_64 exports, the
exported pthread layout, install name and compatibility version. Every imported
symbol still binds to the same provider. All 13 objects and the complete library
rebuild byte-identically from frozen preprocessed inputs, without the local SDK,
source tree or network. The reproduced library SHA is `61cb4b97`. These are
static compatibility checks; thread lifecycle and original-runtime behavior
remain unverified. No i386 result is claimed.

Exact commands, stdout/stderr, exit codes and elapsed times are indexed in
`.cache/evidence/display-pthread-outside-qos-build-v2/verification-commands.json`.
The frozen capture above has SHA `f41532e6`; both snapshots pass the shared
verifier. The portable replay exits 0 in 1.13 seconds. All 86 repository tests
pass in 9.80 seconds. No Apple image ran for this build result, and no owned
server, live prefix or installed provider changed. Kernel received the frozen
handoff for a separate workloop provider after its WATCHPORTS smoke checks.

## Parameterized HID workloop contract and scheduler feasibility

The focused platform 7 probe replays the observed 32-byte request with flags 3,
priority 63 and policy 2 through original Apple libc. On unchanged accepted
v19d it returns errno 78 and exits 78 after 44.71 seconds. Its malformed requests
also return 78, so no validation or named-control support is claimed. The
original libc UUID is checked in the process; its SHA is `a9c74bab`.
The probe and builder are `native/display/workloop_ctl_probe.c` and
`tools/build_hid_workloop_ctl_probe.py`.

The local read-only XNU reference remains clean at `f6217f89`, tag
`xnu-12377.1.9`. `bsd/kern/kern_event.c:5055` accepts the original 32-byte
request by zero-extending the current 36-byte structure. Create retains an
actual named queue at `:5000`; destroy releases that retain at `:5027`,
without discarding live notes. `bsd/pthread/pthread_workqueue.c:732` applies
the requested priority and policy before its actual worker callback at `:822`.

Linux RR 63 fails with EPERM for both UID 1000 and genuine UID 0 in the existing
container, whose rtprio limits are 0:0. An isolated fixture raises only its own
limit to 63:63, drops to UID/EUID 1000 with no effective capabilities, enters
actual policy 2/priority 63, then restores policy 0/priority 0 and exits 0.
The fixture has a five-second alarm and a 100 ms realtime CPU limit.
`native/display/rtprio_exec.c` preserves that limit across exec after permanently
dropping real/effective/saved UID and GID to 1000 and verifying zero effective
and permitted capabilities. Its actual child inherits 63:63 and repeats the
scheduler check. Unprivileged preparation and absent-program failures return
3 and 126. No server has been restarted through this launcher yet.

The pinned Darling pthread source adds a separate requirement. Its
`src/pthread.c:2397` sets typed `wq_outsideqos` and legacy QoS with FALLBACK
in TSD4; `src/qos.c:243` then suppresses inappropriate scheduler mutations.
The candidate requires an explicit typed helper in that owned pthread build.
It returns ENOTSUP if the helper is absent, rather than writing guessed
private offsets or a fabricated workloop pointer.

Frozen candidate `display-workloop-control-candidate-v1/snapshot.json`, SHA
`db1ebf60`, contains review-only backend and syscall-table patches plus the
pthread helper patch. The backend compiles with warnings treated as errors,
and the patch passes `git apply --check`. It has not been linked into a provider,
installed, or runtime accepted. Frozen diagnostic bundle
`display-workloop-ctl-probe-v1/snapshot.json`, SHA `6200f098`, contains the
probe, launcher, sources and build records. Both pass the shared verifier.
The full contract and remaining lifecycle/callback tests are recorded in
`backend-contract.json` beside the evidence.
The frozen capture at `display-workloop-control-capture-v1/snapshot.json`
preserves exact commands, original/provider hashes and all 86 passing
repository tests. Its shared preflight passes.

Only the owned `xsim-display` container was recovered after reboot. It still
uses `display-native-prefix-v19d` and the recorded v19d overlay/device.
Server 38 survives; all eight checked installed provider hashes match the
frozen v19d installation. The prior original frame, fence and supervised
host-reaping result remains preserved. No unchanged HID crash was repeated,
and no new original HID registration, screen or application input is claimed.


## Accepted v19d original frame, fence and host reaping

Frozen capture `.cache/large/display-v19d-fence-reaping-capture-v1/snapshot.json`
SHA `aa71677d8e2df418131994a53c184a4c021e58e4e0cb4112b69a1ac417626c71`
contains 39 read-only payloads and passes the shared verifier. Source provider
v19d provisional SHA `430c7b9a` was installed coherently into fresh owned
`display-native-prefix-v19d`, `display-native-overlay-v19d`,
`display-native-device-v19d` and `display-native-provider-v19d` under
`/mnt/DATA/xsim-linux-cache`; installed snapshot SHA `43b0a777`.
The prior v18 artifacts remain intact. Server 27/starttime 4465667 survives.
Accepted v19d snapshot SHA `0f38b35b` passes shared verification with 402
read-only files. All nine production files independently match the installed
provisional bytes; no reinstall or rerun was needed. Equivalence is recorded in
`.cache/evidence/display-v19d-install/accepted-equivalence.json`. The frozen
frame capture retains its truthful provisional-at-capture status.

The unchanged original Apple IOSurface/CALayer/SFB client exits 0 after
29.918 seconds, renders 256 correct pixels, receives its real nonzero reuse
fence with production UseFences enabled, and completes normal CF cleanup.
Source/audit PID 61, generation 101, surface 3014657 and original SFB sequence 1
match the captured frame. Payload SHA `5e446768` and Qt RGBA SHA `81f61f2b`
match the prior frame; Qt exits 0.

Frozen diagnostic kit `display-provenance-host-v6` SHA `fcc3a92a` combines
unchanged v4 listener/viewer bytes with the corrected v6 supervisor. In this
same frame run, IOSurface container PID 131/starttime 4480802 (Darwin PID 46)
receives SIGTERM; parent container PID 130 (Darwin PID 45) records actual
`waitpid(46)=46`, raw status 15 and errno 0. The brief observed zombie remains
with its real parent until wait; both child and supervisor are absent from the
final process list. The verifier's early optional host-wait field remains null;
`IOSurface.log` and `joint-cleanup-result.json` capture the later actual wait.
Managed remove still returns ENOENT despite its termination side effects.

This establishes frame/fence/client cleanup and diagnostic-supervised host
reaping together. It does not establish production UI host lifetime, SpringBoard,
continuous rendering or returned application input. HID was not repeated because
the filesystem provider change does not address its measured adoption boundary.

## Original HID adoption discriminator on accepted v18

Frozen observer v1a `95edf421` uses four hardware breakpoints at unchanged
original dispatch offsets: supported-return `0x14845`, setup-call `0x148ce`,
workloop-invoke `0xb256`, and nested serial-drain `0x98cd`. Kernel independently
verified the sites and field layouts. Entire executable text, image UUIDs,
source hashes and exact instruction bytes are checked before observation.
Irrelevant lanes without bit20 are excluded before the256 useful-hit bound.

The actual feature mask is `0xd0`. Original config version2 supplies all three
worker, kevent and workloop callbacks with serial offset64 and label offset72.
On Linux thread578, workloop `0x7bdae07088d0` (`IOHIDEvent Interrupt - Root`)
enters with flags `0x20000`, TSD27 `-4` and BASE_ANON role. It targets private
root `0x7bdae070b7c0`, `com.apple.libdispatch.workloop_fallback`.

Both the original session-dispatch lane and subsequent service lane target
that same workloop and receive flags `0x1100000`, still with TSD27 `-4`.
The workloop retains BASE_ANON and the same private-root target at both
observations. Original dispatch then faults at `+0x9de5`, address `0x38`.
This locates the inconsistent flag/context combination without inventing a
named workloop callback or pointer. It does not establish scheduler causality
or prove a feature-mask change would repair the path.

The client wrapper exits1 after23.84 seconds; debugger exits0 after observing
SIGSEGV and detaching, and the next real Mach source probe exits0. No original
HID registration or application input is established. No Apple byte or inferior
memory/register write was used. Frozen26-file capture
`display-v18-hid-adoption-capture-v1/snapshot.json`, SHA
`3835d29c59052da3ea97e36c630b48d3ccf2a4dcc185bf6af55546fc176b33ea`,
passes shared preflight and preserves exact commands, identities and logs.

## Diagnostic supervisor termination and reaping corrected

Final accepted v18 `58015e6f` passes independent 301-file preflight and matches
all eight installed payloads plus loader from provisional `1a38b916`.
No reinstall or new prefix was needed. The original frame/fence evidence
below remains a component result, not SpringBoard or a booted Simulator.

The earlier host zombie was a limitation of the diagnostic supervisor:
Linux PID118/start4156526 (Darwin33) was spawned by observer117 (Darwin32).
During managed removal at15:22:16 UTC, the still-live host's PPID changes
117→42, followed by SIGTERM death. PID42/start4154552 is Darling namespace
init, Darwin launchd1; container PID1 `sleep` was not its parent. The observer
had no termination handler and disappeared without its `host_wait` record.
The ENOENT remove result did not establish that removal had no side effects.
These observations do not establish an original production host wait failure.

The owned observer now forwards actual TERM/INT/HUP to its spawned child and
stays alive to wait for it. Frozen observer v6 `38572263` builds cleanly.
A bounded changed fixture launches only the real IOSurface host and removes
its managed job: `waitpid(128)` returns128, raw status15, errno0, with no core.
Both new supervisor and child are absent from the final Linux process list;
the old PID118 zombie is preserved. The same v18 server survives. No rendering
or HID run was repeated, and no diagnostic wrapper was added to a UI path.
This proves real signal termination and reaping, not host normal exit0.

Frozen15-file capture `display-host-reaping-capture-v6/snapshot.json`, SHA
`1c98e7ca52fcb6fb85c37b4b768f0fa3cf0bf0eb2c4585b3b2877bba6a30100f`,
passes shared preflight. It contains exact commands, supervisor/child evidence,
provider equivalence and83 passing tests (10.81 seconds).

## Original SFB fence preserved on provisional v18

Independent frozen-source preflight passes all 230 files of provisional v18
`1a38b916`. Installed snapshot `8f80d329` uses fresh prefix, overlay and device
`display-native-*-v18`; v17c remains preserved. Only the host and simulator
adapters changed, to `4eba7f44` and `c51c1656`; loader `0f60496c` is unchanged.
The owned server is PID 27, starttime 4154535, uid 1000. Persistent logs are
`display-v18-server-logs` under `.cache/large`.

The unchanged original component exits 0 after 24.57 seconds: 256 CALayer
pixels, original SFB submission with `UseFences`, actual reuse fence, and
normal CF cleanup. Corrected observer v4 `59b6b6a1` records source/audit PID48,
generation75, SFB sequence1 and transport sequence1. The 1024-byte payload
hash `5e446768` and Qt RGBA hash `81f61f2b` match the earlier verified result;
Qt exits0. This remains a single-frame component result.

The IOSurface host container PID118/NSpid33 remains a zombie with raw status15
(SIGTERM, no core). This older observer cannot establish production host reaping; the corrected
supervisor result above resolves its new-run cleanup.
Both managed remove calls return ENOENT; that return alone does not establish
termination ordering or absence of removal side effects, and
the same server survives. HID was not rerun.

Frozen capture `display-v18-fence-capture-v1/snapshot.json`, SHA
`8d91a21bed8591ce7980762812b21f5463619c05791bb359423b1b98383a349d`,
contains38 read-only payloads and passes shared preflight. Exact commands,
exit codes, elapsed times, original image hashes, installation and lifecycle
evidence are preserved. Full kernel acceptance was pending at capture time.

## Original HID scheduling observed on accepted v17c

The final accepted provider `d82a072f` matches all eight installed display
payloads and the loader from provisional `5137ecea`. Independent equivalence
is recorded in `.cache/evidence/display-v17c-install/accepted-equivalence.json`;
no reinstall or new prefix was needed. The original SFB fence result below
therefore applies to the accepted production bytes.

Frozen capture `display-v17c-hid-scheduling-capture-v1/snapshot.json`, SHA
`eb96cd88a6b20b7ca48fd0a095c481d8bd33119ef145c249d5ae635c59bd2405`,
contains 39 read-only payloads and passes shared preflight. Four hardware
breakpoints observe the unchanged original dispatch and pthread instructions;
full mapped executable text, UUIDs and source hashes are verified first.
The first attempt stopped before attachment because the pthread mapping used
a Darwin path. Frozen observer v1a `f455654c` explicitly attests the installed
Linux source path while retaining full mapped-text verification.

Original Darwin client PID 190 (container PID 538) submits two genuine 32-byte
workloop requests: operation 1, options 0, flags 3, priority 63, policy 2.
Both return -1 with errno 78. The original fallback then calls
`bsdthread_create` with flags `0x0302003f`. Its actual private worker, Linux
TID 640, starts with policy 0 (`SCHED_OTHER`), priority 0, nice 12 and TSD4 0,
despite the requested Darwin round-robin policy and priority 63. This confirms
the scheduling mismatch identified in the pinned loader's plain pthread
creation path; it does not establish that mismatch as the cause of adoption
failure.

That worker subsequently faults in original dispatch at `+0x9de5`, address
`0x38`, with TSD27 `-4` and r13 `0x01100000`. The original anonymous workloop
sentinel is being dereferenced; no fake pointer or errno-only change was used.
Original virtual HID services reach connection, but no real HID registration,
callback, or application input is established. The debugger exits 0 after
observing SIGSEGV and detaching; the client wrapper exits 1 after 22.45 seconds.
The finite host is no longer live and removal returns 1 (no such job).
The next genuine Mach source probe exits 0 on the same server. Client and
debugger zombies remain, so cleanup is not a clean reaping result. The debugger
namespace warning is preserved alongside the actual worker's `/proc` stat.

The next discriminating kernel probe should carry these exact scheduling flags
through the real loader, inspect the actual worker policy before invoking its
start routine, and propagate any real scheduling error. A separate adoption
trace is still needed to explain why original dispatch takes the workloop
pointer path while its thread holds the legitimate anonymous sentinel.

## Original SFB reuse fence passes on provisional v17c

Independent display integration uses frozen provisional source `5137ecea`,
whose 159 payloads pass shared preflight. Installed snapshot `81e3594c`
belongs to fresh `display-native-provider-v17c`; prefix, overlay and device
are `display-native-*-v17c` under `.cache/large`. V15b remains preserved.
The coherent installation includes server `8ee69307`; loader `0f60496c`
is unchanged. Server PID 27, starttime 3856550, uid 1000, survives the run.
Persistent logs are in `display-v17c-server-logs`.

The unchanged original platform7 client exits zero after 27.58 seconds.
It allocates an original IOSurface, renders all 256 expected CALayer pixels,
submits through original SFB with `UseFences`, receives its actual reuse fence,
and completes normal CF cleanup. The corrected frozen v4 observer `59b6b6a1`
records original SFB sequence 1, transport sequence 1, surface 2162689 and
audit PID 47, generation 73, matching the actual client PID. The 1024-byte
payload SHA `5e446768` matches Qt, and PNG RGBA hash `81f61f2b` matches all
256 expected pixels. The actual transferred receive right has type `0x20000`
before `mach_msg_destroy` and returns INVALID_NAME afterward. This time the
original client itself proves fence completion.

The SFB listener records swapchain destruction and client teardown. Qt exits
zero. IOSurface host container PID 124, namespace PID 33, later has actual
Linux zombie status 15, SIGTERM without a core bit. Clean host reaping remains
unproved. The run proves one isolated component presentation and client
cleanup; no SpringBoard, runtime-created screen, application input or full
Simulator lifecycle is claimed. The full kernel acceptance suite was still
pending at installation, so this integration remains explicitly provisional.

Evidence is `.cache/evidence/display-v17c-original-sfb-provenance/` and
`.cache/evidence/display-v17c-install/`. The 43-file read-only capture at
`display-v17c-fence-capture-v1/snapshot.json`, SHA `0bd5e069`, passes shared
preflight. All 83 repository tests pass after the run. The next independent
display action is the distinct HID scheduler/registration observation below,
using the changed provider set rather than repeating this single frame.

## HID scheduling contract review

The bounded read-only review is
`.cache/evidence/display-hid-scheduling-review-v1/verification.json`.
The first observed unsupported operation remains the actual workloop create,
returning 78. Installed pthread builds a 32-byte syscall 530 request. The
recorded attributes request scheduler priority 63 and policy 2, Darwin
`SCHED_RR`. The installed kernel's on-disk syscall-table slot 530 is zero;
the current adapter has no workloop-control backend.

The fallback then copies the pthread attributes into its private root queue.
Pinned pthread source encodes those settings in the actual bsdthread-create
flags. Accepted loader `0f60496c` uses ordinary Linux pthread creation without
translating those scheduling flags. Its patched `threads.c` hash `9d28a5ad`
matches the frozen reproducible manifest, and the binary disassembly confirms
that path. The existing live capture does not contain the transformed request,
the fallback create flags, or the Linux worker's scheduling policy. This static
gap does not establish the cause of the later lane fault.

The evidence records four hardware observation sites to capture those missing
values and correlate the actual fallback worker. No original image or thread
state changes are proposed. Anonymous TSD27 remains `-4`; a named callback
must receive its real workloop identity. No runtime run occurred during this
review. The manager-priority provider and independent SFB fence validation
take priority over this separate investigation.

## Original HID fallback instruction review

Read-only review in
`.cache/evidence/display-hid-fallback-review-v2/verification.json` narrows
the existing HID fault without another runtime run. Original libdispatch
SHA `c8916ca8` compares both return 78 and return 45 after the workloop-create
call. Both select the same original simulator fallback. Changing only that
unsupported return code therefore cannot avoid the captured fallback route.
The original workloop invoke sets flag bit 20 at offset `0xb37a`. The captured
lane flags are `0x01100000`, including bit 20. Original lane instructions
test that bit, read pthread key 27, then dereference its value at `0x9de5`.
The captured anonymous value is `-4`. This identifies the instruction path,
not the first compatibility divergence. Preserve that sentinel and the
actual requested scheduler priority 63 and policy 2.

All 24 payloads in the earlier frozen routing capture still match their
hashes and have no write bits. Shared preflight passes the source queue
handoff `637fb429`, v5a host kit `788cbe2e`, and runtime initializer
`696cbc3c`. The older installed display manifest `bf9dd57f` lacks the modern
`runtime_apple_files_modified` field and fails shared preflight for that
reason. No files in that snapshot were changed, and no installation or
runtime retry occurred. The next provider handoff must pass shared preflight.
Bootstrap confirms the existing host observers suffice for its next genuine
child attempt. Actual HID registration, BackBoard callbacks and application
input remain unproved.

## Astra checkpoint

The user explicitly switched models to Astra. Display work stops at this
checkpoint without a new runtime run, installation or environment restart.
The preserved owned container is `xsim-display`; current prefix, overlay and
device are `/mnt/DATA/xsim-linux-cache/display-native-*-v15b`. Actual server
PID 27, starttime 3349502, uid 1000, still uses that prefix. Its binary remains
`c68f47b9`; loader remains `0f60496c`. Installed snapshot `bf9dd57f` derives
from the provisional 149-file queue handoff `637fb429`. The separate v16
retirement server patch is not installed here. Persistent logs remain under
`/mnt/DATA/xsim-linux-cache/display-v15b-server-logs`. Exact current process
identity, original decoder images, snapshot hashes and next steps are in
`.cache/evidence/display-astra-handoff-v1/checkpoint.json`.

Bootstrap already committed the component frame result as `0f6810c`.
The completed input observer paths, this note,
`native/display/indigo_input_bridge.c`, `tools/build_display_provenance.py`
and `tools/verify_input_provenance.py`, are now included in `d733f6e`.
This additional checkpoint records the preserved owner state; no
implementation file remains pending from display.
The 31-file kit is frozen at `display-provenance-host-v5a/snapshot.json`,
SHA `788cbe2e`; the 22-file input capture is
`display-input-provenance-capture-v1/snapshot.json`, SHA `6a730e90`.
Shared preflight and 83 tests pass. Original frame sequence, reuse fence,
original HID-system registration and application input remain unproved.

The next fence action depends on a frozen kernel change. Its current actual
source arming trace is
`.cache/evidence/native-mach-send-observer-v16-complete2/verification.json`:
the real user manager note requests QoS `0x02000000`, and original callback
instructions select manager draining using TSD4 bit 25. The native default
manager has not set that key. Preserve actual registration metadata when
reviewing that backend; do not replace the anonymous workloop pointer.
The prior HID private-fallback chain is frozen at
`display-v12-hid-routing-capture/snapshot.json`, SHA `f8fa89c5`.

Coordinate the corrected v4 observer or the separately staged v5a input
observer with bootstrap's genuine original child/UI attempt. Its latest
canonical rendezvous passed, but original spawn with default stdio produced
no child within 120 seconds; the earlier helper read actual Task4 zero and
stopped 78. Bootstrap owns the surviving distnoted and its recovery. Compare
future frame audit PIDs with the actual Darwin/NSpid innermost identities,
capture only real runtime frame/input, and preserve the four acceptance
checks. No completed component run needs repetition for this handoff.

## Actual input registration and send observation

The opt-in host bridge flag `XSIM_INDIGO_TRACE_ORIGIN=1` requests the actual
audit trailer on the guest's registration message. It records the returned
PID and generation, actual destination send right, input sequence, Mach
timestamp, targets, message and payload hashes, and real send result.
Absent or zero identity remains explicit. Hashing occurs before the real
send; the payload hash excludes the 24-byte Mach header, which the kernel
translates during delivery. Cleanup releases carry an explicit flag and
the last actual input sequence. Production payloads, targets, Mach send
flags and default behavior remain unchanged. This opt-in belongs only to
the owned host bridge, not an original Apple process.

Frozen kit `display-provenance-host-v5a/snapshot.json`, SHA-256
`788cbe2e10014eb2a32ec598a242146c3e525ae28de8d730e174604671d319a4`,
contains 31 read-only payloads and passes the shared release verifier.
It includes the corrected v4 framebuffer observer and the new continuous
Indigo sender. The original UI attempt already staged with v4 need not
change its selected kit. Bootstrap can select the new input sender and
opt-in flag for a subsequent actual input capture.

`tools/verify_input_provenance.py` uses the existing owned v15b prefix and
the same strict provider and live-server guard before each Darling launch.
Controlled Linux protocol packets reach the actual registered Mach port
and unchanged original SimulatorHID decoder. Its actual audit PID 263,
generation 473, matches the diagnostic launcher's PID 263. All four sends
return zero. The original decoder verifies two keyboard events with target
100 and two touch events with target 50, including both finger records,
coordinates, up/down states and retained timestamps. It exits 0 after
20.76 seconds. Independent Python reconstruction of the existing trace
matches all four full-message and payload hashes. Evidence is
`.cache/evidence/display-input-provenance-v5a/verification.json` and
`independent-payload-verification.json`; no runtime run was repeated for
the hash assessment.

The sender observes four events and completes its local cleanup. Managed
removal returns ENOENT, the final process capture has no input sender or
decoder, and server 27, starttime 3349502, survives. The prior IOSurface
zombie remains, so clean prefix reaping is not claimed. The shared 83-test
suite passes after this change. The frozen result is
`display-input-provenance-capture-v1/snapshot.json`.

This check registers a diagnostic receiver. It does not instantiate original
SimHIDSystem, run Qt user interaction, enter BackBoard's original HID
callback, change an application, or show an iOS screen. Those remaining
gates require the actual runtime child to register its genuine receive
right and dispatch through its original event system. No scheduling or
anonymous-workloop state was replaced to make this observation pass.

## Scoped queue routing and component provenance on v15b

Current owned prefix, overlay and device are `display-native-*-v15b`, under
`.cache/large`. The v14f directories remain intact. Root authorized bounded
independent integration of frozen queue routing, not full kernel acceptance.
All 149 payload hashes and read-only modes match
`native-queue-routing-provider-v15b-handoff/snapshot.json`, SHA-256
`637fb4292b0ee1a2698119646f7b0021749943b7794d372acb0a9e262b8e4e20`.
The installed owned snapshot is `display-native-provider-v15b/snapshot.json`,
SHA-256 `bf9dd57f404c6525e1cd7914d2221c61155160b8c5065cb054657cc9b5354cc0`.
Only the host and simulator xsim adapters changed. The server remains
`c68f47b9`; the separate provisional retirement patch is not installed here.
The loader remains `0f60496c`. The new owned server is PID 27, starttime
3349502, with persistent logs under `display-v15b-server-logs`.
Exact installation records are `.cache/evidence/display-v15b-install/`.
The first handoff omitted a required preservation field and was rejected
before any Docker mutation; its metadata-only replacement preserves all
149 payload bytes.

The unchanged frozen host Mach source now receives its actual message 4242
and payload `0xfeed1234`, then exits 0 in 0.682 seconds. Exact evidence is
`.cache/evidence/display-v15b-actual-host-mach/verification.json`.
This independently confirms the scoped queue-routing correction at the
earlier owned host failure boundary.

The existing bounded original SFB/CA run is preserved at
`.cache/evidence/display-v15b-original-sfb-provenance/`. Actual service lookup
and live mapped-host checks passed before the original client launch.
The original client reports PID 58. Original IOSurface allocates a real
16x16 surface with stride 64, BGRA format and lock seed 1. Original CALayer
compares all 256 pixels successfully. The SFB presentation has actual audit
PID 58, generation 90, surface ID 2818049 and transport sequence 1. Its
1024-byte locked payload SHA-256 `5e446768` matches Qt independently; PNG
RGBA hash `81f61f2b` matches the converted image, and all 256 saved pixels
match the original red and blue layers. These are isolated CALayer component
pixels. No backboardd, SpringBoard, application screen or runtime-created UI
was observed.

The original SFB reuse fence still times out. The client exits 11 after
32.87 seconds, before normal CF and framebuffer cleanup. The host receives
the genuine transferred receive right and destroys it; the public right
type afterward returns INVALID_NAME. That ownership result does not prove
the original send-dead callback. Original sequence provenance is also
unproved in this capture because the v3a observer mislabeled two wire fields.

IOSurface host container PID 153, namespace PID 43, remains live across
33 seconds of actual read-only worker sampling and handles the allocation.
No SIGSEGV occurs during those observations. Later its actual Linux zombie
status is raw 15, SIGTERM, without the core bit. The Darwin supervisor wait
callback was not observed; clean host reaping is not claimed. Managed removal
returns ENOENT for both jobs, the original SFB client teardown was observed,
Qt exits 0, and the same server 27 survives. Host lifetime and server lifetime
are separate results.

The checker initially reported a payload mismatch because its key parser
excluded digits from `payload_sha256`. The parser is corrected. Independent
assessment of the same existing trace, Qt report and PNG proves payload,
sender PID and readback above without a duplicate runtime run. The original
`verification.json` and its failure remain unchanged; corrected assessment
is `independent-frame-verification.json`. The checker now reports frame
provenance and original fence/cleanup as separate gates and records its
source SHA at startup.

Original submit instructions also establish the wire order. `SwapBegin`
writes the actual sequence counter to swapchain offset `0x58` and converted
nanoseconds to `0x50`. `SwapSubmit` copies them to presentation offsets 0
and 8, then writes flags at 16. V3a logged offset 8 as sequence and offset 16
as timestamp. Its old reported sequence therefore represents timestamp,
and its old timestamp represents flags 8. Offset 0 was not logged and cannot
be reconstructed from that capture. The corrected owned listener reads
sequence 0, timestamp 8 and presentation flags 16 while keeping production
frame flags and payload unchanged. Static instruction verification is frozen
with kit `display-provenance-host-v4/snapshot.json`, SHA-256
`59b6b6a151102036cb83eb673a4e3e41d5cf145486c6beb7cf3431dc847c509f`,
27 read-only payloads. Its corrected original sequence has not yet been
observed in a live frame. Bootstrap should select v4 for subsequent captures.

The read-only HID review is frozen separately at
`display-hid-context-review-v1/snapshot.json`, SHA `fec92dd2`. It connects
the prior actual unsupported scheduler request to the original private
pthread fallback fault, and records the installed pthread's static
`__kqueue_workloop_ctl` operation 1, flags 0 and 32-byte request layout.
That transformed request was not captured live. No allocation or input run
was repeated for this review. Independent SHA-256 checks at 14 lengths,
including block boundaries and 1 MiB, match Python hashlib in
`display-frame-hash-check-v1`, SHA `1f629211`; this is an algorithm check.

## Accepted event-engine integration

The preceding owned prefix, overlay and device were `display-native-*-v14f`.
The prior v12 directories remain intact. Root authorized independent testing
of frozen `native-process-events-candidate-v14f/snapshot.json`, SHA-256
`293bcec29790bff9a7c30162217923fc1ca57a669d4373e41ded0d0d493547f7`,
while kernel regression acceptance continued. All 134 source payload hashes
and read-only modes passed before installation. The installed owned snapshot
is `display-native-provider-v14f/snapshot.json`, SHA-256
`0eb6c255ad664042d93e86bdb541385535b28debed2470f8ba90f761ea8bad2b`.
The separately checked loader remains `0f60496c`; the server binary is
unchanged from v12 but now runs as PID 33, starttime 3005531, in the new prefix.
Its persistent logs are under `display-v14f-server-logs`.
Exact commands and source/install checks are in
`.cache/evidence/display-v14f-install/verification.json`.
Kernel subsequently accepted `native-process-events-provider-v14/snapshot.json`,
SHA-256 `a90f98bdaf1cba5e486fb64316cb73a25e85293445f560a56463cf22fd425c70`.
All eight production files match the installed candidate bytes. The same prefix
is retained, with no installation for the manifest revision. Exact equivalence
is recorded in the restoration evidence below. Kernel component acceptance
does not establish host, runtime or UI acceptance.

## Host fault and actual frame provenance boundary

The accepted v14-equivalent provider still misses the original default-target
send-dead source registration callback after 60 seconds following activation.
The real wait returns 49 and the probe exits 9 after 81 seconds. Exact command,
original libdispatch identity and installed hashes are in
`.cache/evidence/display-v14f-send-dead/verification.json`.

The new opt-in SFB `--trace-origin 1` requests an actual audit trailer without
changing production frame flags or the framebuffer protocol. It records the
returned token, actual sender PID and generation, surface ID and lock seed,
original SFB sequence and timestamp, transport sequence, geometry and SHA-256
of the exact locked payload. Missing or zero identity remains explicit.
Qt independently hashes the received payload and converted RGBA image, so
its PNG readback can be checked against the same frame. The payload includes
row padding; the RGBA hash describes the converted image. Frozen kit
`display-provenance-host-v3a/snapshot.json`, SHA-256
`b5ab6fb154bf0a7b3c5a512cf29abdd43b0c7ce3e3f2bd5827354922cd47e400`,
contains 24 read-only payloads. Its metadata-only revision attests that Apple
files remain unchanged; all payload bytes match v3 SHA `73e6c808`.
The diagnostic supervisor in that kit is excluded from production UI jobs.

On the corrected v14 display run, the original component launcher reports
PID 530. Actual SFB control messages 1, 2 and 9 have audit PID 530 and
generation 493. A kernel notification has actual audit PID and generation
zero, which remain zero in the log. This proves control-message identity.
IOSurface.Remote exits before the original allocation lookup, which returns
1102; the original component exits 8. No frame payload, PNG or runtime-created
UI was observed. Evidence is `.cache/evidence/display-v14f-provenance/`.

The source-owned `tools/verify_display_provenance.py` now validates frozen
payloads and read-only modes, exact prefix and overlay ownership, installed
provider hashes, loader and unique live server identity before every Darling
launch. Setup errors stop the dependent launch. It creates fresh evidence and
job names and requires real service lookup plus live mapped hosts before the
original component. The same server PID and starttime are checked separately
from host lifetime. A mismatched historical prefix is rejected before any
Docker or Darling command. Snapshot boundary tests and the full 77-test suite
pass, with commands and timing in
`.cache/evidence/display-v14-verifier-boundary/verification.json`.

The inherited-context diagnostic supervisor starts an unchanged frozen
IOSurface host as uid and euid 1000. Its real child is container PID 1702,
namespace PID 1439, as reported by actual Linux NSpid fields and matched to
the supervisor's child PID. The host prints ready, then dies with Linux raw
exit status 139, signal 11 and the core bit. Live worker state and the
whitelisted actual environment are captured in
`.cache/evidence/display-v14-host-exit-perl/host-workers.json` and
`actual-linux-host-exit.json`. The Darwin supervisor's wait callback was not
observed, so no Darwin wait completion or clean host reaping is claimed.

`tools/verify_display_host_fault.py` stops only our diagnostic parent before
spawn, then follows the actual unchanged child with GDB. It sets no code
breakpoint and changes no worker state. Container child 2109, worker 2110,
receives actual SIGSEGV in installed host `libxsim_kernel.dylib` at mapped
offset `0xdd14`, `_map_lookup`. The instruction `cmpl %esi,(%rdi)` dereferences
RDI 0 with RSI 3. The return address is `_xsim_kevent64_impl` at `0xe84e`;
the frame chain continues through host libsystem_kernel and libdispatch.
Actual GS slot 4 is `0x800008ff`, slot 27 is `-4`. GDB detaches with the fault
passed to the real process. The same owned server 33, starttime 3005531,
survives. Exact registers, stack, mappings, command, output and time are in
`.cache/evidence/display-v14-iosurface-fault/actual-host-fault.json`.
Kernel independently connects descriptor 3 to mixed queue ownership and is
preparing a scoped routing correction. No correction has been installed here.

An earlier failed probe preparation copied a read-only historical runner;
the rewrite failed but its caller continued with the stale v12 commands.
All Darling connections failed before a host or original client launched.
That attempt is preserved separately at
`.cache/evidence/display-v14f-provenance-preflight-failed/`. All 18 mutable
historical v12 evidence files were restored from their immutable capture and
their hashes match exactly, as recorded in
`restoration-and-provider-equivalence.json`. The new source-owned parameterized
verifier replaces that workflow. None of these observations is a Simulator
boot, SpringBoard frame, application screen or acceptance check.

## Actual kernel notification and original source boundary

The display-owned container still uses accepted `display-native-*-v12`.
All eight installed provider hashes match its immutable display snapshot.
No provider or prefix was replaced during these checks. The same server33,
starttime2186642, survives and completes a fresh real Mach callback afterward.

`native/display/mach_send_dead_probe.c` and
`tools/build_mach_send_dead_probe.py` isolate the original framebuffer's
send-dead source contract. The exact platform7 SFB initializer creates
`DISPATCH_SOURCE_TYPE_MACH_SEND`, mask1, with a null target queue. Its event
block leaves the genuine dispatch group at original offset0xaa0d; its later
cancel block releases the actual port and captured references. The earlier
host capture already proves receipt and destruction of the transferred
receive right. No synthetic fence completion or private object rewrite was
introduced.

The new platform7 probe validates loaded original libdispatch UUID
`8948e8b2e9bf3980a7bff8ce51b8768d`. Its raw request uses actual
`MACH_NOTIFY_SEND_POSSIBLE=66`, which the original dispatch source requests,
and destroys the real receive right. The kernel returns notification72,
size36, with a real52-byte audit trailer and all eight kernel-token words
zero. Raw delivery and port cleanup exit0. A separate earlier direct
dead-name request72 also exits0. Original libdispatch's full supplied image
SHA-256 is `c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459`.

Both default-target and explicit serial-target original send-dead sources
activate, then their registration wait returns49 and the client exits9.
Those two modes stop before destroying the receive right. An immediate mode
does destroy it after activation, then its event wait returns49 and exits10.
Neither registration callback nor event callback ran. This excludes the
default target queue alone as the explanation. Source arming, manager
processing and notification delivery through that original source remain
unproved. These failures do not negate the independently passing raw kernel
notification. The kernel owner's event-engine binding correction is still
under acceptance and was not installed here.

The initial15/20-second outer deadlines ended before original main and are
inconclusive. Successful raw startup took20.86/21.51 seconds; the corrected
runs use a70-second outer bound. Three defunct `darling` wrappers from those
initial deadlines remain, alongside the historical HID/debugger zombies, so
clean reaping is not claimed. Exact commands, exits, logs, elapsed times,
original image identity, installed provider hashes, source/build and server
lifecycle are frozen in28 files at
`.cache/large/display-v12-send-dead-capture-v1/snapshot.json`, SHA-256
`35533f5271d58a305d94b24cd4f671eac91f76afa8fa6ca28ddcf4a860e5244c`.
The only rendered pixels remain the earlier isolated CALayer diagnostic,
not a runtime-created iOS UI, SpringBoard or application screen.

A subsequent original-default-target source waits60 seconds after actual
activation, then its registration wait still returns49 and exits9. Total
runtime is82.33 seconds, so the earlier two-second observation was not the
sole limitation. The longer observer changes only its own diagnostic
deadline, through `XSIM_SEND_DEAD_TIMEOUT_MS`, and does not extend or bypass
Apple's original SFB fence deadline. A fresh real Mach callback passes after
this retry, and all installed provider hashes still match accepted v12.
Source, build, exact command/output, original image and provider identities
are frozen in10 files at
`.cache/large/display-v12-send-dead-long-capture-v1/snapshot.json`, SHA-256
`f735d44ccc0274f239b8d91b11e31525f1df84d9f96f1916e76a80558f01b2ec`.

## Original runtime child host initializer staging

Actual backboardd does not make the explicit host-adapter configuration calls
made by our diagnostic main. `native/display/runtime_host_init.c` now provides
an opt-in platform7 constructor for that missing startup boundary. Insert
`XsimRuntimeHostInitSim.dylib` after the frozen shmem, IOSurface-host and
HID-host adapters, and enable `XSIM_RUNTIME_HOST_INIT=1` plus
`XSIM_IOSURFACE_HOST_BRIDGE=1`. `SIMULATOR_FRAMEBUFFER_FRAMEWORK` must name
the unchanged original platform7 SFB executable. The original HID bundle
directory and checked software-renderer selector remain separate prerequisites.

The constructor validates original libxpc UUID and the actual
`bootstrap_look_up` export bytes at0x161ca, selects that same original XPC
provider for the shared-memory adapter, and requests the canonical
`com.apple.CoreSimulator.host.bootstrap_port` through Apple's original modern
bootstrap implementation. It requires a real returned send right, configures
the IOSurface and HID adapters' separately retained parent references, then
performs actual parent-domain SFB lookup and calls original `_SFBSetServerPort`
once. A final Task4 query checks that the child's bootstrap namespace remains
unchanged. Explicitly enabled failures report the actual phase/result and
exit78 before original main. There is no standalone-parent fallback.

Original modern bootstrap uses Apple's initialized process-global XPC pipe.
The nominal bootstrap argument is not a substitute for that process startup
state. Original `_bootstrap_create_request` at0x15ac0 writes type7/handle0;
`_xpc_bootstrap_routine` routes through `_xpc_interface_routine` at0x3254.
The actual parent-domain negative probe encounters its singleton-state guard,
which returns141. Original `bootstrap_look_up3` maps that result to
`0x10000003`. This was not a received missing-service reply, and a helper
that changes only its own Task4 may be insufficient for positive acceptance.
The next probe should execute through the genuine original child startup
protocol without changing Apple's private XPC state.

`tools/build_runtime_host_init.py` compiles the constructor and
`runtime-host-init-probe-sim` with warnings treated as errors. Disabled
initialization reaches diagnostic main and exits0. Missing required adapters
report actual result45 and exit78 before main. In the owned parent-only
domain, all required inserted adapters still produce the original modern
lookup failure above and exit78 before main. No positive original-child
initialization, original HID callback, fence, UI or Simulator boot is claimed.
All73 repository tests pass.

The frozen build/source handoff is
`.cache/large/display-runtime-host-init-v1/snapshot.json`, SHA-256
`97457592292c92d025205aeb958e28d800bad1b6afb3a784a1a65c1f9ea6adc0`,
with13 read-only payloads. Negative run commands, original image hashes,
installed provider SHA, original disassembly, tests and continuing same-server
Mach RPC are frozen in18 files at
`.cache/large/display-runtime-host-init-capture-v1/snapshot.json`, SHA-256
`15c32afc7537a3cbadbd43f62d3ed1a69d9e7f55aaf170a3cd9413c7686529ae`.
Bootstrap owns the canonical endpoint rendezvous and must verify it plus all
managed host services before starting original UI jobs. Its frozen rendezvous
helper is independently staged under `bootstrap-host-rendezvous-v2`;
runtime execution and deferred original UI import remain pending.

## Original HID workloop route correlated on accepted v12

A bounded observer now connects the actual unsupported create to the faulting
worker. The same `IOHIDEvent Interrupt - Root` workloop0x7f8178f07de0 returns78
from `_pthread_workloop_create`, enters the original fallback, and targets
private root0x7f8178f0b560, labeled `com.apple.libdispatch.workloop_fallback`.
Linux thread1347 enters that root and invokes the same workloop twice with
GS27=-4 and GS4=0, then faults at original libdispatch executable offset0x9de5,
address0x38. Provider ready1 and all three original callback registrations are
valid. The separate enumeration workloop also returns78 and enters fallback,
but no invocation of it precedes this captured fault.

The captured dispatch attributes are flags0x23, QoS priority0, scheduler
priority63, scheduler policy2, CPU percent0, refill0 and workgroup0. These are
observed dispatch attributes, not a fabricated successful kernel request.
If workloop creation is implemented, it must preserve the requested scheduling
and lifetime or return a truthful unsupported error. This captured chain does
not prove that implementing creation is required or sufficient: compatibility
with the deliberately selected private-pthread fallback is a separate possible
fix. Pinned dispatch source explicitly adopts the anonymous handle in ordinary
root drain, so GS27=-4 alone is not a provider TSD violation. This source
interpretation is preliminary pending the exact binary control-flow review. The first observed
invalid combination is WORKLOOP_DRAIN with that anonymous handle at the later
field access. No earlier ABI divergence is established by this capture. Merely
replacing the anonymous value or acknowledging unavailable scheduling would
not establish either contract.

Observer v3 first verifies the full source-file SHA as the existing mount user,
then hashes every byte of both mapped executable text ranges while all threads
are stopped:282624 bytes of original libdispatch and81920 provider bytes. Both
match the pinned source-derived text hashes. Their UUIDs, all four observation
sites, PID/starttime and mappings are checked before hardware breakpoints.
The differing source/map filesystem devices remain explicitly recorded; this
proves executable-content identity, not common backing-inode identity. No Apple
file, inferior memory, mount permission or global setting was changed.

Exact source attestation, full-text verification, routing events, commands,
server log and lifecycle observations are frozen in24 files at
`.cache/large/display-v12-hid-routing-capture/snapshot.json`, SHA-256
`f8fa89c505085e3420f7a7e09c3e897fc020237216bca9efa0d87dc67a96084e`.
The source-owned observer is frozen separately in
`spawnattr-helper/hid-routing-review-v3/snapshot.json`, SHA-256
`3e0422009f4c26de5f8a835991d010b9ac61169ead8df348a0a19d74d58d0caa`.

GDB stops the original SIGSEGV, deletes its four hardware points and detaches
with the signal configured to pass. It exits0; the original client exits1.
Normal managed removal returns1/ENOENT, the host is absent, and the same
server33/starttime2186642 completes a new real Mach callback. New defunct
client1244 and debugger1334 remain, so clean reaping is not claimed. No original
HID callback or application input passes. Earlier observer failures are retained
below; no second capture on this provider is needed.

## Accepted v12 independent display integration

Current owned prefix, overlay and device are `display-native-*-v12` under
`.cache/large`. All80 payload hashes and read-only modes were verified against
`native-wait-publication-candidate-v12/snapshot.json`, SHA-256
`65aada401d97f7e72e6b1e793228cd3a3f4fb91d3a25a5bed0f10643175353be`.
The new server SHA is `c68f47b9bd101d95948b9810f705c391f78fbb31542cee17d2f5f7537fa505b5`;
loader and client providers remain identical to provisional v11. The original
runtime was visible before startup. Server33/starttime2186642 uses persistent
file-backed stdout/stderr in `display-wait-v12-logs`.

Original allocation, all256 Qt pixels, actual host absence after normal managed
removal and a subsequent real Mach callback pass. The corrected original SFB
configuration again delivers all256 CALayer pixels to Qt. Its actual transferred
receive right4867 changes from public receive-right type0x20000 to INVALID_NAME
following destruction, but the original reuse fence still times out/exit11.
Later client CF cleanup remains unreached. Managed hosts disappear and a fresh
Mach RPC passes after each test. This server change does not resolve the SFB wait.

The original HID client again exits1 after SIGSEGV in original libdispatch at
executable mapping offset0x9de5. Current Linux process321/thread378 has GS27=-4
and GS4=0. The corrected observer now captures provider ready1 and all three
actual registered callbacks, at original dispatch mapping offsets0x14b57,
0x14f41 and0x14934. Current registration was thus verified. That earlier capture did not explain
which workloop selected the faulting worker route. Raw frame pointers, registers,
image mappings and the full server log are preserved. Root GDB stops at SIGSEGV,
reads state and detaches with the signal configured to pass; it exits0. Defunct
client321 and debugger365 remain after cleanup, so no clean reaping is claimed.

Exact install, allocation, SFB and HID commands/results are frozen as55 files:
`.cache/large/display-wait-v12-capture/snapshot.json`, SHA-256
`797becae43d0bee59f17d13d12ee4484500b3f363b42a1fcd3912d168ebd5ca7`.
The kernel owner subsequently accepted v12. All91 read-only payloads of
`native-wait-publication-provider-v12/snapshot.json`, SHA-256
`b81a9d64066dcd6f68265f401145b67c15fcf60c0702503f017938a9e0effb3e`,
were verified, and all80 candidate payloads match exactly. No reinstall or
prefix change was needed. `display-wait-v12-install/accepted-equivalence.json`
records the comparison; the earlier capture retains its accurate provisional
label at execution time.

The first two bounded observer versions did not produce route evidence.
Its first root-file-hash preflight could not read the user-owned FUSE image.
The corrected attester first encountered a missing `python3` executable, then
ran under the existing mount user's GDB Python interpreter. That attempt
rejected the provider's differing map/stat devices,00:43 versus00:45, despite
matching inode159244213. No hardware points were installed. An already-live
owned launchd48 namespace check found direct/target-root provider paths absent
and exact `map_files` access denied. The identity guard remains intact; no
permission or mount changes were made. These are observer harness failures,
not new original HID routing findings. Each attempted client ended and managed
removal was followed by a successful real Mach callback. The failed observer
and cleanup records are frozen in
`display-wait-v12-hid-route-preflight/snapshot.json` (SHA `9e7b4ea6`) and
`display-wait-v12-routing-preflight-v2/snapshot.json`, SHA-256
`8378bb895847db2d168b40d8468e3b5c71ed93a00efbe9bb6fa3ab23c7c43f95`.


## Fence ownership and current HID fault observations

The source-owned SFB host now logs public right queries in diagnostic mode.
One bounded run received a real MOVE_RECEIVE descriptor, index1 of2, port4355.
`mach_port_type` returned0 with receive-right bit0x20000 before the unchanged
`mach_msg_destroy`; afterward it returned15/INVALID_NAME. Pixels reached Qt,
but the original client's reuse-fence wait still returned timeout/exit11.
The host's destruction of the right is proved; notification delivery and the
original waiter's handling remain unresolved. No completion was synthesized.
The source/build and exact run are frozen in
`.cache/large/display-v11-fence-hid-observation/snapshot.json`, SHA-256
`04b3ec7a4bdf763f3c8f54e3b97df976ccf475371bdb54b87832a4c8e1227a0d`.
All67 unit tests pass after the diagnostic logging change.

An ordinary root-user GDB attach then captured the current original HID fault:
Linux process1931/thread1988, guest process483, SIGSEGV at original libdispatch
executable mapping offset0x9de5. Its observed GS slot27 was -4 and slot4 was0.
The mapped original libdispatch SHA-256 is
`c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459`.
The capture independently establishes these current values; the earlier v5
callback-registration result is not reused. The callback capture script
filtered the snapshot basename instead of the installed provider alias, so it
did not record current registration. GDB lacked Mach symbols and warned about
PID namespaces; raw registers, maps and its incomplete backtrace are retained.
The earlier default-user attach rejection and incorrect PID-selection attempt
remain preserved separately. No system permission settings were changed.
Frozen capture: `.cache/large/display-v11-hid-root-capture/snapshot.json`, SHA-256
`f47eba168c96922862b10ab75c5d921a9ff8fdf345f2d39ea9b36a46c068cbd9`.
Normal host removal and a subsequent real Mach callback completed in each run.

## Original SFB frame on provisional loader v11

The current owned prefix, overlay and device are `display-native-*-v11`
under `.cache/large`. The installed provider snapshot is
`display-native-provider-v11/snapshot.json`, SHA-256
`5ac18be1d43b1a2d5a8f17cf5b5fa78d6d09e1933f722d91129458ec108c1545`.
Its coherent source is `native-mldr-lifecycle-candidate-v11/snapshot.json`,
SHA-256 `de4bde0315179a4e69d012c209e6350b2caa1e0fae030bf35ba9fb2530a1601c`.
The patched source-owned loader SHA is
`0f60496cc889d11d025154f04e4058e356f2e47c5c38a6bc9f08fe6419400bf9`.
Full kernel acceptance is pending a separate BANK survivor timeout.

`display-mldr-v11-install/verification.json` records the coherent install and
read-only runtime visibility. `display-mldr-v11-allocation/verification.json`
records original allocation, all 256 Qt diagnostic pixels, host absence after
normal managed removal, the same live server, and a fresh successful Mach
callback. Removal itself returned 1/ENOENT; that is distinct from observed
host absence and continuing server RPC.

The first SFB attempt and the corrected startup-timeout attempt remain in
`display-v11-original-sfb` and `display-v11-original-sfb-retry`. The listener's
source-owned diagnostic timeout option permits the measured original startup
time without changing the production receive behavior. Both attempts lacked
the previously documented `SIMULATOR_FRAMEBUFFER_FRAMEWORK` prerequisite.
The subsequent configuration-only run used the unchanged original platform7
framework, SHA-256
`3e04c24394bb326e24e1c7fc7d5ce7e2244da0e67c43171e6176fdea9bbe6a09`.
Exact setting, executable hashes and commands are in
`display-v11-original-sfb-framework/configuration.json` and `verification.json`.

That run verifies original IOSurface, SimFramebuffer, QuartzCore and
CoreGraphics UUIDs. Original `CALayer renderInContext:` renders into an original
CoreGraphics bitmap context backed by an original IOSurface. Original SFB
connect, swapchain and Begin/Add/Submit APIs deliver the surface to our host,
which copies it to the real Qt consumer. `pixel-verification.json` independently
checks all 256 PNG pixels: red background, blue central 8-by-8 square, zero
mismatches. This is a 16-by-16 diagnostic component, not a Simulator screen.

The original client exits 11 because its two-second consumer reuse-fence wait
times out. Its later CF cleanup was not reached. The host observes client
teardown, both managed hosts are absent after removal, and the next real Mach
callback succeeds on the same server45. Existing host code destroys the
transferred receive right after the synchronous pixel copy; this run does not
record the exact fence port or notification delivery. No completion is inferred
or synthesized. The passing older 16-presentation control used a different
host client and a cancellation-lifetime adapter; it does not prove this original
platform7 waiter works.

The staged public HID diagnostic ran once with unchanged original images.
`display-v11-original-hid/verification.json` records client exit1 after21.15s,
original event-system create/open and three virtualservice connection logs,
but no host registration handshake or input callback. The saved upstream log
records SIG11 on Linux process597/worker610, guest process275/thread288,
at line269668, followed by default signal effects at270030. Existing logs do
not establish this worker's TSD or callback identity. The host is absent after
removal, a defunct client597 remains unreaped, and the next real Mach callback
passes. Read-only full log: `.cache/large/display-v11-component-logs/dserver.log`,
SHA-256 `da2030d876363638c1fee890a5a920bf2b11858e954ecd020900987077c18cf9`.

## Saved-reply collision during managed host removal

The current owned prefix/overlay/provider is
`display-native-*-replydiag-v1` under `.cache/large`; its snapshot SHA-256 is
`3c92e6e3cd3309dc20a956c391ceec31d6ab7576e4fb9210003a4a65f5d62571`.
It is diagnostic-only: accepted v9 client/provider bytes are unchanged,
while the kernel owner's frozen server adds collision-state logging before
its unchanged invariant. Source snapshot is
`.cache/large/native-saved-reply-diagnostic-v1/snapshot.json`, SHA-256
`c8e49c3be7740ea802da6a2317f7cbf1987a186a5f7355bfcada0f28520a0840`.
All 66 payload hashes and read-only modes were checked before owned install.

One run with exact frozen allocation inputs passed original allocation,
Mach lookup, all256 pixels and Qt again. Linux-only observation proves server27
was alive after the client and Qt exited zero and immediately before normal
managed host removal. It aborted134 during that removal. The actual host
pid87/tid108 (namespace pid28/tid42) pushed reply4 with8 bytes over saved reply38
at frame depth1; pending saved/call, active call and interrupted call were all
absent, with zero queued interrupts and running/interrupted/suspended false.
This narrows the failure to managed host teardown; it does not establish why
the kernel saved-reply state collided.

The immutable capture is
`.cache/large/display-saved-reply-capture-v1/snapshot.json`, SHA-256
`22cc2aee2b03125d191af8b69902fb430c672fa5af1b92b9918e801d7f4dcfbd`.
It contains exact UTC/elapsed phase ordering, persistent internal server logs,
process identities, client RPC tail and unchanged Apple image hashes. The
owned post-fault state is preserved; no repeated run or server fix was made.
The exact allocation/context executables and reproducible sources are frozen
in `display-allocation-inputs-v1a` (snapshot SHA `099babb1`). The source-backed
next SFB/CA/HID plan is `.cache/evidence/display-nextstage-v9/plan.json`;
execution still requires a coherent accepted cleanup fix.

## Original IOSurface allocation through corrected host strings

The additive frozen host string module is
`.cache/large/display-host-string-wire-v1/snapshot.json`, SHA-256
`4057c71b45b436eb24f3abd7a50dffcac03bda51087e8631ce673c405924017a`.
Its 23 payload files are read-only and hash-listed. Dependencies remain the
immutable v2a host bundle and accepted v9 kernel provider listed below.
Append `XsimXPCStringWire.dylib` to a host service's `DYLD_INSERT_LIBRARIES`
and explicitly set `XSIM_HOST_XPC_STRING_WIRE=1`. It corrects Darling's
source-owned `serialize:` method to count the terminating NUL in the wire
length. It is not injected into Apple processes and changes no Apple file.
The adapter refuses an unexpected serializer and is inactive without opt-in.

Both Darling and unchanged original XPC consumers now verify exact public
string bytes, semantic lengths, and termination for byte lengths
0, 1, 3, 4, 7, 8 and 5 (UTF-8), plus nested uint64 and data controls.
`.cache/evidence/display-v9-string-production/` records those checks and
67 passing unit tests. The failing scalar/nested string controls are retained.

The unchanged original IOSurface client then allocates a 16-by-16 surface,
locks it, writes real shared storage, verifies seed 1, creates and looks up a
real Mach port, and reads all 256 matching pixels from the lookup object.
Qt receives that diagnostic surface and an independent PNG check finds zero
mismatches. Both client and Qt exit zero. Exact commands, original image
hashes and pixel checks are under
`.cache/evidence/display-v9-allocation-production/`; the frozen add-on copies
these records. This is an original IOSurface diagnostic, not an iOS app,
SpringBoard frame, or a Simulator screen.

Cleanup is **not accepted**. Host Method3 releases both references and reaches
zero allocated bytes, but the server aborts with Linux exit status 134 and
`Client-pushed reply overwriting existing saved reply`. Persistent logs are
under `.cache/evidence/display-v9-restart-persistent/`; exact process status,
last client RPCs and command ordering are copied into the frozen evidence.
An earlier run exited with SIGPIPE 13 because the server retained Docker exec
pipes. Redirecting stdout/stderr inside the container exposes the exception;
redirecting only the outer subprocess still leaves Docker's internal pipes.
The source-owned host replies only when `xpc_dictionary_create_reply` supplies
a reply port; asynchronous releases do not manufacture replies. The frozen
host was not run with its optional diagnostic exit mode. These facts narrow
the reproduction but do not establish the kernel invariant's cause. The
kernel owner has the reproducer; display has not repeated the failed cleanup.

## Accepted event-manager provider and original host wire

Display now owns `display-native-prefix-v9`, `display-native-overlay-v9` and
`display-native-device-v9` under `.cache/large`. The display snapshot is
`.cache/large/display-native-provider-v9/snapshot.json`, SHA-256
`b3e2d59bd52ac54dca4cb362710d4370bef8161d867ba07fff160d9e3f26f2d7`.
The original installation used the immutable provisional v9 candidate with
root authorization. Its eight installed binaries are byte-identical to the
fully accepted kernel snapshot `native-event-manager-provider-v9`, SHA-256
`c8611ef7f5325553e0aa6ea43a43638bcdf17166c6d0bd829944bd2c316b290f`.
All 64 accepted files passed hash/read-only verification. The equivalence
record is `.cache/evidence/display-v9-install/accepted-equivalence.json`;
no second installation or prefix was needed. Accepted v6 rendering evidence
and its original files remain unchanged.

The public Mac Mach-source callback now receives actual message 4242 with
payload `0xfeed1234`, signals its semaphore and exits zero. The original
failure was a real manager-worker request with priority `0x02000000` returning
unsupported error 45. Matching direct Mach kevent controls already passed.
The public traces and pinned Darling manager-queue source are frozen in
`.cache/large/display-mach-manager-diagnostic-v1/snapshot.json`, SHA-256
`5a871e27bd99b2373ea31a5187db5ff5ae881e7dceaddbcd54a9d420347687fd`.
Kernel v9 supplies that real worker while preserving its callback priority.

The managed frozen v2a IOSurface host now passes both its Mac control and
unchanged original platform-7 XPC client. Original Method0 returns a real
dictionary with 40-byte Limits and ErrorCode zero; unsupported Method999
returns `0xe00002c7`. Exact commands and logs are in
`.cache/evidence/display-v9-original-allocation/verification.json`.

The original allocation client next reaches host Method2. The host returns
zero and creates 8192 bytes of real backing storage, but original
`IOSurfaceCreate` returns null and the client exits 6. The source-instrumented
client confirms the null return before any IOSurfaceLock call in
`.cache/evidence/display-v9-allocation-detail/`. No original allocation,
Qt frame or application input passes. Subsequent instrumentation is isolated
under `.cache/large`; frozen v2a and Apple files remain unchanged.

The unchanged Apple IOSurface image is SHA-256
`19228dac00eb4674bf34878a672c67c62fd1dd5f0e316df877ec3108b1db4127`,
UUID `de6d901187273941ae180012fc708e0f`; original libxpc is SHA-256
`e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313`,
UUID `5c74d94fa65c39d3823c1f19b994db3d`. Image paths and the mounted DMG
hash are recorded with the exact runs.

A uniquely named owned trace library confirms its actual mapped image via
`dladdr` in `.cache/evidence/display-v9-reply-identity/allocation.log`.
The original Method2 reply has ErrorCode zero and 72-byte SurfaceState, but
public `xpc_dictionary_get_value(reply, "MemoryObject")` returns null. The
original client returns null before mapping. Earlier map/reply diagnostics
reused the frozen shim basename and did not prove which image was loaded;
those runs are retained under `display-v9-shmem-map` and
`display-v9-reply-detail` and cannot establish callback non-entry.

The bounded source-owned reply control in
`.cache/evidence/display-v9-codec-fields/verification.json` confirms original
XPC decodes a nested dictionary containing uint64 Value 7 and the 40-byte
Limits data, but returns null for both a scalar string and a dictionary
containing a string. The actual diagnostic image is identified in its log.
This isolates a string wire incompatibility; no serializer or protocol fix
has yet been accepted. All diagnostics remain separate from frozen v2a.

## Managed receive transport diagnosis

The corrected comparison in `.cache/evidence/display-managed-transport-v6/retry/`
queries public `MACH_PORT_RECEIVE_STATUS` on the exact host task and listener.
The Mac handshake increments queued messages from zero to one. The unchanged
original platform-7 request increments it to two. Sequence remains zero and
no listener callback is logged. Both consumers time out after successful
service lookup. The first comparison had an argument-slicing error in its
Mac/status commands and is retained separately as an invalid control.

Removing the diagnostic main-thread pause and using normal `dispatch_main`
produces the same result in the `dispatch-main/` comparison. An immediate
`dispatch_async` on the host's own serial queue does enter, as recorded in
`async/`. This narrows the failure to Mach event delivery before XPC decoding.

An independent public Mac dispatch Mach-receive source reproduces within
five seconds. Real `mach_msg` send returns zero, a serial callback enters,
and the source callback does not enter before semaphore wait returns 49.
The same result occurs without any injected libraries. Commands, source
and executable hashes are in `mach-source-build.json`, `mach-source-run.json`
and `mach-source-no-injection.json` under the transport evidence directory.
The kernel owner has this bounded reproduction. No provider or Apple file
was changed and no original IOSurface allocation is established.

## Production managed host context

`xsim_bootstrap_host_context` now accepts the explicit environment setting
`XSIM_HOST_BOOTSTRAP_CONTEXT=inherited` for normally managed hosts. It obtains
the current task's actual bootstrap send right. Unset or `per-user` preserves
the existing audited MIG418 path; unknown values fail. IOSurface, SFB and both
Indigo host programs share this contract. `launchctl-context` preserves the
real per-user context across the ordinary launchctl exec.

The production IOSurface, SFB and continuous Indigo hosts all register and
pass public/raw lookup, including lookup through each task's transferred
context, immediately and after 22 seconds in the same real manager.
Evidence is `.cache/evidence/display-managed-host-v2a/verification.json`.
The Qt receiver only supplies an idle connection for this lifecycle check;
no frame or input is claimed. All three remove commands report exit 1 and
subsequent process inspection finds none of the three hosts alive.

The first frozen v2 manifest retains a stale SFB framework path in its
service example, although its recorded execution commands correctly select
v2. That unshared snapshot is retained. The corrected 48-file snapshot is frozen
at `.cache/large/display-host-provider-v2a/snapshot.json`, SHA-256
`9299042eed3af67cfb3e16a1876a70f0090f95a97747f3cb03f7e05c81ae77ce`.
Its repeated lifecycle checks pass and every file hash/read-only mode is
verified in `.cache/evidence/display-managed-host-v2a/frozen.json`.
It includes the independent Mac Mach-source probe. All 66 repository unit
tests pass. The installed
v6 prefix and accepted CALayer/window evidence remain unchanged.

The prebuilt original IOSurface allocation client and Apple image hash are
checked in `.cache/evidence/display-original-allocation-ready-v2a/plan.json`.
Its exact managed host, Mac handshake, original handshake, allocation and
Qt commands are staged. Execution waits for a passing Mac Mach-source gate
and accepted provider handoff. No repeated unchanged runtime failure was run.

## Managed namespace lifetime and original lookup

The serving per-user launchd manager changes from PID464 to PID480 while a
paused IOSurface host remains alive. Public read-only `vproc_mig_swap_integer`
manager-PID queries, actual listener references and Linux process observations
are in `.cache/evidence/display-context-peruser-lifecycle-v6/`. The first
manager disappears between the 9.15-second and 11.19-second observations.
Pinned launchd source installs a ten-second idle-exit timer when its normal
busy count is zero. Anonymous service registration does not add a runtime
reference; managed child startup does. This identifies a source-backed
lifecycle policy to test without changing idle behavior or inventing refs.

Ordinary `launchctl submit` in the genuine per-user context keeps both the
manager and the managed IOSurface task alive across the delayed check.
Public and raw lookups remain zero after 22 seconds, and the listener retains
its real send/receive rights. Exact startup, actual job listing and results
are in `.cache/evidence/display-managed-host-v6/verification.json`.
The launcher selects only its own actual task special port, preserves context
using launchctl's normal `LaunchKeepContext` contract and execs `/bin/launchctl`.
The independently named owned host uses inherited task context for
registration. Repeating root-only MIG418 inside this per-user manager
truthfully returns 1100. The source and build records remain under
`.cache/large/display-managed-host-v6/` and the evidence directory.

An original-platform-7 XPC consumer on this surviving managed namespace now
gets a real MIG404 lookup result zero and selects its existing Apple mode0,
wire version5. It receives no Method0 reply before the bounded timeout kills
it with exit137 after 52.05 seconds. The host logs no method callback.
Evidence is `.cache/evidence/display-managed-original-wire-v6/verification.json`.
This crosses the original lookup gate, not the transport or allocation gate.
No original IOSurface allocation, SFB frame or application input is established.

Managed cleanup's public remove command reports ENOENT/exit1. Exact process
inspection afterward finds no host process, while the subsequent label query
returns no job record. These cleanup outcomes are recorded separately in
`.cache/evidence/display-managed-host-v6/cleanup-verification.json`; remove is
not claimed to return zero. Frozen host v1 and installed provider v6 remain
unchanged. A complete frozen managed host v2 does not exist yet.

The next owned diagnostics are built in
`.cache/large/display-managed-transport-v6/`: public
`MACH_PORT_RECEIVE_STATUS` on the exact host task/port and source-level listener
and peer callback logs. Build commands and hashes are in
`.cache/evidence/display-managed-transport-v6/build.json`. These binaries have
not yet run. Compare a Mac handshake with the original caller before adding
more integration. The independent original IOSurface allocation probe is
compiled in `.cache/large/display-original-surface-probe-v6/` and has not run.

## Public bootstrap context and listener lifetime

The accepted original CALayer and actual Qt-window evidence remain unchanged
and read-only. Their preserved SHA-256 values are in
`.cache/evidence/display-v6-preservation.json`. Display still uses its owned
v6 prefix and coherent v6 provider; these diagnostics change no installed
provider, original Apple file, UID or EUID.

Selecting a real per-user context before exec does not resolve the original
lookup. The public `task_get_special_port` / actual MIG418 /
`task_set_special_port` / exec sequence is recorded in
`.cache/evidence/display-context-exec-v6/verification.json`.
The original component also acquires genuine MIG418 immediately inside its
own main, with both the standard UID argument and its real `getuid()` value.
Both attempts still return 1102 before an XPC request. Build and execution
records are in `.cache/evidence/display-context-consumer-v6/`.
Numeric port names across exec alone establish no object identity.

An independently named, source-instrumented IOSurface host registers in a
genuine context and immediately resolves its exact listener right through
both public lookup and our bounded raw MIG404 lookup. A second acquisition
in that same task returns the same context right. The listener initially has
real send and receive rights. Evidence and exact build commands are in
`.cache/evidence/display-registration-context-v6/`.
Frozen host v1 bytes remain unchanged.

The public `task_for_pid` and `task_get_special_port` comparison transfers the
host's actual bootstrap context into a second task on the same Darling
server. The host changes only its own task special port to its acquired
registration context; it does not write the borrowed bootstrap global.
Within the consumer, the transferred context and independently acquired
MIG418 context are the same right. Public `TASK_AUDIT_TOKEN` queries report
the actual UID/EUID 1000, distinct correct PIDs and real generations for both
tasks. Original-platform-7 results are in
`.cache/evidence/display-context-audit-original-v6/verification.json`.
Raw lookup still returns 1102. Original public lookup returns
`MACH_SEND_INVALID_DEST` (268435459). One earlier run also printed
`dserver_rpc_interrupt_enter` error -9; neither error has a verified cause.

A Mac-only lifetime control rejects an original-runtime-only explanation.
Two immediate cross-task lookups succeed. After 22 seconds, public and raw
lookup both return 1102 while the same host task is still alive. A three-second
control succeeds throughout. The stronger public receive-state check in
`.cache/evidence/display-context-receive-lifetime-v6-corrected/verification.json`
queries the exact listener name in the actual host task's IPC space:
`mach_port_type` remains `0x30000`, with one send reference and one receive
reference both initially and after the failed lookup. This rejects loss of
the listener receive right as the immediate explanation. Namespace ownership
or registration lifetime still needs a source-backed diagnosis.

Registering through the actual inherited task context also succeeds initially
and fails after 22 seconds, with the exact listener rights still present.
That result is in
`.cache/evidence/display-context-inherited-registration-v6/verification.json`.
It supplies no accepted host correction. A scheduled host-side dispatch check
does not complete and logs interrupt-enter error -9; its first operation
precedes its print, so the missing print does not establish callback entry.
The external public
receive-state comparison above establishes the listener state independently.

These are public API component diagnostics. They prove no original IOSurface
allocation, SFB frame, HID event, SpringBoard screen or Simulator boot.

## Original CALayer pixels in Qt on accepted v6

The active owned container is `xsim-display`, with explicit DPREFIX
`/mnt/DATA/xsim-linux-cache/display-native-prefix-v6`, overlay
`.cache/large/display-native-overlay-v6` and device state
`.cache/large/display-native-device-v6`. The prefix changed because the accepted
server changed. Installed frozen provenance is
`.cache/large/display-native-provider-v6/snapshot.json`, SHA-256
`6e1abadda3e65754995c8fe83eb536679f8b07486145ea18becb072cf3e7fda9`.
The coherent upstream is `.cache/large/native-aux-provider-v6/snapshot.json`,
SHA-256 `2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
Kernel independently accepted the timer lifecycle, auxiliary workloop path and
full regression on server `7e40f702` before handoff.

The unchanged original CALayer component now creates its real layer tree,
executes original `renderInContext:` and produces all 256 expected pixels.
The actual Darwin socket transfers that bitmap to the Linux Qt receiver.
Both processes exit zero, independent PNG readback has zero mismatches and
original cleanup completes. The exact commands, original QuartzCore and
CoreGraphics SHA-256/UUID identities, adapter hashes, installed provider check
and elapsed time are in `.cache/evidence/original-calayer-v6/verification.json`.
The successful consumer no longer triggers the recorded v5 timer assertion.

A second real-window capture is
`.cache/evidence/original-calayer-v6-window/qt-window.png`. Its verification
records the X11 window id, Qt process id, exact original producer command and
another independent 256-pixel check with zero mismatches. This remains a
framework diagnostic. It proves no original IOSurface allocation, SFB transfer,
render-server SWContext, SpringBoard screen or iOS application input.

The original IOSurface/SFB pipeline starts both frozen host services and checks
all four original framework UUIDs, but its genuine SFB service lookup returns
`1102` before allocating a surface. Evidence is
`.cache/evidence/original-runtime-sfb-v6-coherent/verification.json`.
The first v6 pipeline also exposed the verifier mixing frozen host executables
with its default mutable framework directory. The verifier now uses the
selected host build for all host libraries and frameworks, including frozen
XPC storage adapters when supplied. The repeat has no duplicate IOSurface
class warning. The namespace gate remains unchanged.

The paired v5 namespace capture in
`.cache/evidence/display-namespace-pair-v5/verification.json` records actual
uid/euid 1000 on both sides. The host acquires, registers and self-resolves its
per-user context. The original guest's genuine task-bootstrap lookup returns
1102, as does an explicitly acquired MIG418 user context. Selecting a context
again is insufficient. Bootstrap's original child-to-parent endpoint roundtrip
is the next integration path; no Mach right should cross independent servers.

## Actual HID callback registration contract

`.cache/evidence/hid-v5-workloop-state/provider-state.json` reads the installed
provider's real state before original Spawn. Ready is 1 and its three callbacks
are exactly original libdispatch's kevent worker at `0x14b57`, workloop worker
at `0x14f41` and ordinary workqueue worker at `0x14934`. Named callback setup
succeeded. The recorded fault nevertheless runs through the distinct private
pthread-root `__dispatch_worker_thread` and retains anonymous WLH `-4`.
A setup-failure fallback does not explain that trace.

`.cache/evidence/hid-v5-workloop-contract/contract.json` distinguishes the
actual supplied-image disassembly from the older source reference. It records
original TSD27 setter/getter sites, the 48-byte version-2 callback registration,
actual workloop drain bit `0x00100000`, and the named callback's requirement to
adopt its real workloop id. The anonymous sentinel is genuine. Replacing it
with a guessed pointer would hide the scheduling failure.

The unchanged HID consumer was also repeated on v6 in
`.cache/evidence/indigo-original-system-v6/verification.json`. It still exits 1
after connecting its four original virtual services, before host registration
or callbacks. The server stays alive. The precise SIGSEGV and TSD value were
captured on v5; no new v6 fault-address claim is inferred from this retry.

## Original graphics consumer on auxiliary Mach v5

The active display-owned container remains `xsim-display`. Its explicit DPREFIX
is `/mnt/DATA/xsim-linux-cache/display-native-prefix-v5`, overlay is
`.cache/large/display-native-overlay-v5`, and device state is
`.cache/large/display-native-device-v5`. Installed provenance is
`.cache/large/display-native-provider-v5/snapshot.json`, SHA-256
`2545cbc96df2084a0d029be52e76f8a67002b7128d0c9c6e06bedede0451bfa0`.
The coherent upstream is kernel's frozen `.cache/large/native-aux-provider-v5`,
snapshot SHA-256
`d0148f4deefe2a3e50555a1d11cf2bfe1a9b32e9b9fc628aa74a56834d9c0d46`.
No new prefix was created for these repeated probes.

The recorded earlier v4 graphics failure was original preferences XPC sending a
52-byte complex message with a 40-byte auxiliary vector. Exact bytes and the
rejected adapter branch are in
`.cache/evidence/original-calayer-v4-mach-contract/contract.json`.
The original v5 bitmap consumer advances past that fatal path and creates its
actual `CGBitmapContext` over caller-owned 16 by 16 storage. This is a component
result. It has not rendered CALayer pixels or transferred an original iOS frame
to Qt. The repeat verification is
`.cache/evidence/original-calayer-v5-mounted/verification.json`.

The next original CALayer initialization requests `mk_timer_create`. The live
server aborts in `ipc_kmsg_set_prealloc` at the assertion
`kmsg->ikm_prealloc == IP_NULL`, called by `mk_timer_create_trap`.
The exact original consumer command, server stack and timer allocation state
are preserved in `.cache/evidence/original-calayer-v5-timer-fault/`.
Kernel owns this implementation. Returning a timer name without a functioning
backend would not fix the observed failure.

A container restart initially left the old cache bind hiding the restored
read-only APFS mount. The first retry in
`.cache/evidence/original-calayer-v5-retry/` failed in the loader because the
Apple runtime was unavailable. Bootstrap restored the shared host read-only
mount, and a restart of only `xsim-display` exposed its runtime files again.
The display provider bytes and existing v5 prefix stayed unchanged.

## Original HID consumer beyond process identity

The v5 original HID consumer now creates and opens its actual event system and
connects original gamepad, screen-button, screen-touch and external-keyboard
virtual services. It advances past the prior process-info fatal path.
`.cache/evidence/indigo-original-system-v5/verification.json` records the
unchanged probe against the frozen host sender. The host registration receive
times out; no original HID callback or application input is claimed.

The repeated debug capture in `.cache/evidence/hid-v5-spawn-fault/fault.json`
stops at original `libdispatch+0x9de5`,
`__dispatch_lane_serial_drain+0x518`. After original
`pthread_getspecific(27)` returns the actual sentinel
`0xfffffffffffffffc`, the original instruction dereferences `0x3c(%rax)` and
receives SIGSEGV. The original frames include `__dispatch_workloop_invoke`,
`__dispatch_root_queue_drain` and `__dispatch_worker_thread`. The server
remains alive. Kernel owns the reserved workloop TSD and callback contract.

The capture reuses the earlier copied component probe's gated five-second
pause before original Spawn. No Apple call or runtime bytes changed. The exact
command, exit codes, registers, mappings, original image hashes and symbolized
frames are preserved with the snapshot SHA. Symbolization subtracts the Intel
slice's `0x4000` container-file offset before translating mapped addresses.
This avoids confusing the universal-file offset with the Mach-O VM offset.

## Original host-wire lookup boundary on v5

The frozen IOSurface.Remote host service starts and registers successfully. The
original Apple XPC host-wire probe configures its genuine parent-bootstrap send
right, but its real MIG404 lookup returns `1102` with no service port. It exits
2 before sending Method0. No original IOSurface allocation or XPC request/reply
is inferred. The exact service, client and cleanup commands, output, exit codes,
Apple image hashes and both provider snapshot hashes are in
`.cache/evidence/original-iosurface-host-wire-v5/verification.json`.
The host registration and guest lookup namespace still need a paired identity
capture. The frozen host bundle has no live service automatically installed in
the bootstrap owner's domain.

## Frozen host service handoff

`.cache/large/display-host-provider-v1/snapshot.json` records SHA-256 for all
35 regular handoff files and records its two owned framework symlinks. Its
snapshot SHA-256 is
`254ab1aea64fd8b6fa25c3143835fe72e8bccc8ffae7f4da7d290b26a2b6ee50`.
All files and directories are read-only. The host IOSurface.Remote and SFB
services were rebuilt from the display sources with a snapshot-local dynamic
library search path. The bundle contains the Qt receiver, input bridge,
platform-7 graphics/HID probes and explicitly scoped adapters. It contains no
copied or edited Apple runtime files.

The snapshot supplies concrete host launch arguments and required injections.
A child must call `xsim_iosurface_host_use_parent_port` and
`xsim_hid_host_use_parent_port` with its real parent-host bootstrap send right
before original connections. Merely injecting these libraries does not
configure that right. The finite `indigo-host-probe` is a component sender;
the separate `indigo-input-bridge` owns continuous input transport. Original
child-domain IOSurface allocation and BackBoard/application callbacks remain
unverified. Bootstrap may stage from this frozen directory, without installing
from the display's mutable build outputs.

All three existing Qt protocol tests pass against the actual frozen Qt binary in
`.cache/evidence/display-host-handoff-v1/protocol-verification.json`. They cover
fragmented frames with padded rows and rejection of malformed, partial and
replayed frames. The host load-command check confirms snapshot-local rpaths.
The bitmap verifier now checks both original graphics image hashes and its
software adapter against build manifests and records these hashes in evidence.
`python3 -m unittest discover -s tests` passes all 65 tests.

## Earlier genuine runtime state

Active owned container is `xsim-display`, with DPREFIX
`/mnt/DATA/xsim-linux-cache/display-native-prefix-v3a`, overlay
`.cache/large/display-native-overlay-v3a`, device
`.cache/large/display-native-device-v3a`, and frozen installed provenance
`.cache/large/display-native-provider-v3a/snapshot.json`. Kernel owns
`xsim-native`; reproduction owns `xsim-bootstrap`. Do not install providers
from either mutable build directory into this display domain.

The separately staged platform-7 IOSurface parent-port lifetime test
passed in the prior v3 prefix. Actual send references are `1 -> 2 -> 1`
after 64 configure/clear cycles, with original Apple libxpc UUID and bytes
checked. Evidence is `.cache/evidence/iosurface-parent-contract-v3`.
The accepted v3a bundle retains byte-identical v3 adapters and installs the
tested receive-copyout and wait-timer server. Its exact moved-right, retained
send payload and queue/port cleanup check independently passes in display:
`.cache/evidence/display-v3a-receive/verification.json`. Process-info support
is excluded from this bundle. The original HID consumer now creates and opens
its real event system but stops at the same process-info query as graphics.
Exact original caller evidence is `.cache/evidence/hid-v3a-spawn-fault`.

The current guest checks use the actual platform-7 iOS 26.5 runtime. Original
QuartzCore/CoreGraphics enter main, verify their UUIDs and create named sRGB.
The original bitmap then stops in `__firehose_task_buffer_init` because
`proc_pidinfo(getpid(),17,1,buffer,56)` returns size 1 instead of 56. This is
BSD syscall 336 `proc_info`; syscall 381 diagnostics are separate. Kernel
owns the truthful unique-process-info backend. Exact evidence is
`.cache/evidence/original-calayer-v3-fault/fault.json` and adjacent stack.
No original bitmap pixels have reached Qt yet.

The prior v3 genuine original HID consumer reached `IOHIDEventSystemCreate`
and triggered an actual MOVE_RECEIVE descriptor-copyout assertion in the server's
`filt_machportprocess` route. Actual `kn_status=0` violates the locked and
suppressed processing contract. Full knote, port and `w00t` XPC message dumps
are in `.cache/evidence/hid-system-server-v3/server-stack.txt`. Kernel owns
that source repair and reproduction its server-build integration. Original
HID-system callback, BackBoard input and application input remain false.
The accepted v3a ordinary-Mach receive correction now passes the actual
receive-right regression independently. The original consumer's create/open
route passes without that assertion. Its virtual-service initialization
requires truthful process info before registration or callbacks can run.

The actual per-user host registration boundary now passes real MIG418
context acquisition, service registration, original public self-lookup and
second-task public/raw lookup. Evidence is
`.cache/evidence/host-per-user-register-v3/verification.json` and
`.cache/evidence/per-user-context-refs-v3/verification.json`. Separately named
host binaries are under `.cache/native-display-context-v3`; no actively mapped
shared binary was replaced. The next graphics retry waits for an accepted
coherent snapshot with truthful process info.

## Earlier host framework component proof


The supplied Apple SimFramebuffer client now connects to our Linux-backed
display service, enumerates a display, creates a swapchain, and submits
continuous IOSurface frames. The Darwin listener resolves their Mach ports
and exports pixels to Qt. Sixteen continuous presentations reuse the same
IOSurface with actual Apple reuse fences, followed by normal CF object cleanup.
These checks use diagnostic pixels. No Apple
iOS frame or SpringBoard screen has been produced yet.

## Actual display interface

The supplied Intel `SimFramebuffer.framework` exports `SFBDisplayCreateSwapchain`,
`SFBSwapchainSwapAddSurface`, and `SFBSwapchainSwapSubmit`. Its protocol sends
IOSurface Mach ports with source/destination rectangles and presentation fences.
The bootstrap service string is
`com.apple.CoreSimulator.SimFramebufferServer`.

Meta's [framebuffer source](https://github.com/facebook/idb/blob/main/FBSimulatorControl/Framebuffer/FramebufferSurface.swift)
shows the host callback path. A main display descriptor provides an IOSurface,
and per-present callbacks trigger frame reads. Its
[README](https://github.com/facebook/idb/blob/main/FBSimulatorControl/README.md)
also documents Indigo or DTUHID input transport.

## Chosen storage and transport

`native/display/iosurface_cpu.m` is a CPU IOSurface compatibility
module. It allocates actual POSIX shared memory, stores dimensions/stride/format
in a metadata page, and uses atomic locking and a write seed. Opaque Mach ports
resolve that allocation through an RPC, then another Darwin process maps
the same bytes. This replaces unsupported operations; it does not return
success without allocating storage.

`iosurface_export.c` reads a locked IOSurface after a compositor completion
fence. It sends a 48-byte little-endian header and BGRA/RGBA pixels to a Unix
socket. `xsim-display` is a Linux Qt5 window that validates sizes, strides,
formats, and increasing sequence numbers before displaying the frame. It can
save the received image and a JSON receipt. Diagnostic images carry a distinct
flag/title. The receiver never declares a Simulator boot verified.

The export path is a copy. GPU import, compositor integration, and HID input are
still required. No substitute iOS screen is implemented.

## Current evidence and build state

- Qt builds with `cmake -S native/display -B .cache/native-display-build -G Ninja`
  and `cmake --build .cache/native-display-build`.
- Darwin C and Objective-C files cross-compile with clang19 and ld64.lld against
  `.cache/darling-root/usr/libexec/darling`. Run
  `python3 tools/build_native_display.py` to reproduce both builds.
- The installed Darling IOSurface probe fails at `IOSurfaceCreate` with
  `Cannot obtain IOSurfaceRoot`. `ioreg` confirms the root exists. The official
  iokitd source has unsupported singular matching, lock, lookup, and Mach-port
  methods. Reference source is `.cache/large/iokitd-display-reference`.
- Mach memory entries cannot provide storage yet. The direct memory-entry probe
  aborts Darlingserver at its unsafe `_mach_make_memory_entry` stub. The trace
  is `.cache/native-display/iosurface-server-gdb.txt`; its log is
  `.cache/large/display-debug-prefix/private/var/log/dserver.log`.
- POSIX storage works. A Darwin producer writes a 16x16 diagnostic image, a
  second Darwin process obtains its opaque Mach port through launchd, verifies
  all 256 pixels, changes one pixel, and exports it to Qt. The producer observes
  that change through the shared allocation. All three processes exit zero.
  Independent PNG readback confirms 256 pixels with zero mismatches. Evidence
  is `.cache/native-display/iosurface-mach.png` and
  `.cache/native-display/iosurface-mach-frame.json`. The earlier single-producer
  image is `iosurface-good.png`. Both receipts mark the data as diagnostic and
  keep `simulator_boot_verified=false`.
- Three automated Qt protocol tests pass. They cover fragmented frames with
  padded rows, invalid sizes/strides, incomplete frames, and replayed sequence
  numbers. Run `python3 -m unittest discover -s tests -p test_display.py -v`.
- The original Apple Intel `SimFramebuffer.framework` loads and executes with
  our IOSurface library. `XsimLog.dylib` forwards its missing
  `_os_log_error_impl` call to Darling's existing `_os_log_impl`; it preserves
  the arguments and logging behavior. The diagnostic uses
  `DYLD_FORCE_FLAT_NAMESPACE=1`,
  `DYLD_INSERT_LIBRARIES=<XsimLog.dylib>:<XsimWeakMap.dylib>:<XsimFence.dylib>:<XsimUlock.dylib>`, and
  `DYLD_FRAMEWORK_PATH=<build-output>` to load those adapters. The Apple binary
  is unchanged.
- Apple's `simFramebufferMessageAddSwapchainPresent` and
  `simFramebufferMessageSendOneShot` successfully deliver a genuine Mach
  presentation message. `sfb-listener` resolves its surface descriptor and
  exports it to Qt. Producer, listener, and viewer all exit zero. Independent
  readback checks all 256 received pixels with zero mismatches. Evidence is
  `.cache/native-display/iosurface-sfb.png` and
  `.cache/native-display/iosurface-sfb-frame.json`; the receipt still marks
  diagnostic pixels and an unverified Simulator boot. This check currently
  uses one full-frame presentation with no completion fence.
- Apple's public `SFBConnectionConnect`, `SFBConnectionCopyDisplays`,
  `SFBDisplayCreateSwapchain`, and `SFBSwapchainSwapSubmit` also work against
  the registered `com.apple.CoreSimulator.SimFramebufferServer` service.
  Two continuous presentations pass with producer/listener/viewer exits zero
  and independent PNG readback matching all 256 pixels. Run
  `python3 tools/verify_native_display.py --public-client --frames 2`.
  Evidence is `.cache/evidence/display-continuous/verification.json`.
- A `UseFences` presentation transfers a Mach receive right. The listener
  destroys that right after copying pixels; Apple's
  `SFBSwapchainAcquireSurfaceFence` then succeeds. This is a consumer reuse
  fence, not a GPU rendering-completion fence. Run
  `python3 tools/verify_native_display.py --public-client --fences`.
  Evidence is `.cache/evidence/display-fence-release/verification.json`.
- Repeated use of the same fenced allocation now passes after correcting weak
  object handling and cancellation ordering. Run
  `python3 tools/verify_native_display.py --public-client --cleanup --frames 16 --fences`.
  Evidence is `.cache/evidence/display-fenced-16/verification.json`: all three
  processes exit zero, 16 frames arrive, and all 256 final-frame pixels match.
  Normal object cleanup sends and acknowledges the real swapchain-destroy
  message ID 13; it no longer requires bypassing the Apple finalizer.
- Limited diagnostic runs wait for a real Mach dead-name notification from
  the client's callback port before stopping the display server. Normal
  runtime mode waits continuously and does not exit after an idle timeout.
- Experiments use only `xsim-display` and isolated display prefixes. The kernel
  agent exclusively owns `xsim-native`.

## Runtime integration dependency

The kernel agent must get actual iOS libSystem/Foundation initialization and
then the render server running. The first integration point is a real
IOSurface framebuffer and presentation notification. Call
`xsim_display_send_surface(fd, surface, sequence, 0)` only after rendering has
completed. These symbols use the active runtime's IOSurface operations:
`IOSurfaceLock`, `IOSurfaceUnlock`, `IOSurfaceGetWidth`, `IOSurfaceGetHeight`,
`IOSurfaceGetBytesPerRow`, `IOSurfaceGetPixelFormat`, and
`IOSurfaceGetBaseAddress`.

The compatibility module exports those functions plus `IOSurfaceCreate`,
`IOSurfaceGetTypeID`, `IOSurfaceCreateMachPort`, and
`IOSurfaceLookupFromMachPort`. It builds as `XsimIOSurface.dylib` and also links
into diagnostic executables;
it has not replaced Apple's runtime framework. It implements only packed
32-bit BGRA/RGBA storage. IOSurface XPC objects, planar formats, Metal textures,
attachments, and global ID lookup are not implemented yet.

The current Mach-port service retains the allocation until its owner exits.
No-senders cleanup and crash-time shared-memory cleanup remain to be added.
The source deliberately restricts allocation to packed BGRA/RGBA pixels and
rejects unsupported formats.

## SimFramebuffer ABI and next integration work

The actual library's generated check-in wire is
`.cache/native-display/sfb-checkin.bin`; its Intel disassembly is
`.cache/native-display/sfb-disassembly.txt`. Presentations use message ID 11
and data type 10. The presentation payload is 80 bytes: three 64-bit values
(sequence, timestamp, flags), two 16-byte rectangles, then six 32-bit
values (display, swapchain, surface ID, surface descriptor index, fence
descriptor index, reserved). Descriptor indexes are into the Mach port
descriptor array. The protocol metadata starts after that array and its
alignment padding. The first magic is `0x00ace0ace0face01`; each data segment
starts with `0xfadecafe00007777`, its type, and its total byte count.

The listener supports continuous presentations and basic one-client
check-in/display/swapchain control messages. It rejects cropped/scaled or
multiple-layer presentations and unknown control requests. Display modes and
capability fields still need exact runtime-required values. Input also
remains unimplemented. Current
receiver experiments use `xsim-display` with
`DPREFIX=/mnt/DATA/xsim-linux-cache/display-shm-prefix`.

## Genuine runtime IOSurface integration boundary

The supplied iOS26.5 IOSurface framework implements a Simulator remote client.
Its `_ioSurfaceConnectImpl` creates an XPC connection to
`com.apple.IOSurface.Remote`, calls `xpc_connection_enable_sim2host_4sim`,
activates the connection, then sends a dictionary with `Method=0`. The reply
may include `Limits` as up to 40 bytes. `Method=2` creates or looks up a surface
using `PropertiesDictionary`, `LookupID`, or `MachPort`. A successful reply
contains `MemoryObject`, `ErrorCode=0`, and
`SurfaceState` (up to 72 bytes). Apple's client maps `MemoryObject` using
`xpc_shmem_map`; the pixel pointer is that mapping plus the state's offset.
`Method=3` releases a reference, `4` locks, and `5` unlocks. `Method=14`
returns `MachPort` through `xpc_dictionary_copy_mach_send`. Further property,
use-count, and event methods remain to be decoded/implemented.

The evidence is `.cache/native-display/runtime-iosurface-disassembly.txt`,
generated from the real runtime binary. Keeping this client and implementing
its remote service preserves its Objective-C class and renderer-facing API.
Supported storage layouts still depend on the host implementation. It requires functional
simulator-to-host XPC routing and shared-memory mapping. The current opaque
CPU-port RPC is a compatibility module; it does not implement this Apple XPC
protocol.

`PropertiesDictionary` is the result of `IOCFSerialize(properties, 1)`, not a
CF property-list serializer. Darling exports both this serializer and
`IOCFUnserializeBinary`. The new `iosurface-remote-server` links those real
implementations. It registers an anonymous XPC listener's actual Mach port
under a bootstrap service name, following the same endpoint setup used by the
supplied Intel `SimRenderServer.xpc`. That Apple plugin creates the listener,
enables sim2host, obtains its endpoint port, and calls the host IOSurface class
`initWithListener:options:`. The implementation belongs to macOS IOSurface,
not to the small rendering plugin. Evidence is
`.cache/evidence/sim-render-server-abi.json`.

The service and separate Darwin probe now pass the complete remote allocation
check in `xsim-display`. Run `python3 tools/verify_iosurface_remote.py` after
building display components and `.cache/native-xpc-shmem/XsimXPCShmem.dylib`.
The real XPC handshake returns Limits and an explicit unsupported-control
error. Method 2 parses actual IOCF binary data and allocates shared storage;
Method 4/5 locks, writes, and verifies seed=1. Method 14 returns an actual
opaque Mach port, its lookup maps those bytes, and Qt receives the pixels.
A second remote lookup maps the same storage and verifies all 256 pixels and
a shared write, then both remote references are released. Client/server/Qt
exit zero and independent PNG readback has zero mismatches. Evidence is
`.cache/evidence/iosurface-remote/verification.json` with its logs and image.
The receipt explicitly keeps `genuine_iosurface_client_verified=false` and
`simulator_boot_verified=false`.
It supports packed BGRA/RGBA CPU allocations only. It does not advertise
client-supplied memory, planar/GPU/event capabilities. The current actual
Darling `xpc_shmem_create/map` and `xpc_connection_enable_sim2host_4sim`
implementations are stubs, verified in
`.cache/large/libxpc-display-reference/src/shmem.m` and `connection.m`.

The storage adapter has an explicit compatibility contract. `MemoryObject` is
an XPC dictionary with uint64 `XsimPOSIXSharedMemory=1`, string `Name` naming
the existing `/xsim-iosurface-<pid>-<counter>` allocation, and uint64 `Length`
covering the mapping including its 4096-byte metadata page. This is not
Apple's native XPC shmem wire type. The actual client at Intel `0x8f22`
retrieves `MemoryObject`, checks a nonzero pointer and ErrorCode, then calls
`xpc_shmem_map` at `0x8fcb` without checking that object's XPC type. An active
provider-aware map adapter can therefore preserve Apple's client and map the
real shared bytes. The client owns the resulting mapping and unmaps it in
its normal finalizer; the host owns the allocation's name. Reproduction owns
`native/xpc_shmem.*` and `.cache/native-xpc-shmem`. Its explicit initialization
selects one XPC provider so no Apple objects enter Darling-specific accessors.
The verified macOS diagnostic selects `/usr/lib/system/libxpc.dylib` through
`xsim_xpc_shmem_use_provider` before any map operation. A genuine runtime
process must select the XPC provider actually bound to that process instead.
The CPU module unlinks only its process-generated storage names during normal
exit, including allocations retained by opaque-port workers. Recovery after
a crash and Mach no-senders cleanup are still required.

Decoded remote method callsites are recorded in
`.cache/evidence/iosurface-remote-methods.json`. The unsupported methods include
accelerator binding, attachments, purgeability, use-count categories and
events; genuine renderer traffic must identify which are required next.

The kernel integration needs the platform-7 main executable and original
Apple IOSurface framework to initialize. Register `com.apple.IOSurface.Remote`
and `com.apple.CoreSimulator.SimFramebufferServer` in the host bootstrap
namespace, provide real child-to-host lookup through
`com.apple.CoreSimulator.host.bootstrap_port`, and initialize the XPC memory
adapter with that client's active provider. Routing is still unverified;
the direct same-namespace handshake does not prove sim2host behavior.

`IOSURFACE_REMOTE_EMULATED=1` selects Apple's built-in CPU emulation without
the remote server. However, Apple's emulated `CreateMachPort` and
`LookupFromMachPort` functions return zero, so this mode cannot itself supply
cross-process SFB presentations. Our exporter now also accepts an explicit
`xsim_iosurface_api` function table, allowing genuine runtime surface reads
without replacing its classes or using global interposition.

The original display-container dyld rejects an actual thinned iOS Simulator
IOSurface binary as not built for macOS. A canonical framework `dlopen` can
instead resolve Darling's host IOSurface; `apple-surface-probe` verifies the
unique `IOSurfaceClientCreate_Emulated` symbol and `dladdr` provenance so that
this substitution cannot be mistaken for an Apple runtime load.
The main executable must be tagged for iOS Simulator (Mach-O platform 7),
which selects Apple's original `dyld_sim`. The kernel agent's loader has the
signature-validation adapter, while the supplied `dyld_sim` stays unchanged.
Its runtime overlay is `/mnt/DATA/xsim-linux-cache/ios26-native-overlay`; the
Darwin environment uses
`DYLD_ROOT_PATH=/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-native-overlay`.
The kernel agent has now completed original iOS libSystem/Objective-C/C++
initialization. Simulator-to-host XPC and shared storage remain the integration
dependencies. Original Apple binaries remain unchanged.

`python3 tools/build_apple_surface_probe.py` now stages
`.cache/native-display/apple-surface-probe-sim` and its manifest without
installing either. The main is compiled for platform 7 and uses Apple's
canonical libSystem/CoreFoundation/libobjc install names. Build-only TAPI
declarations provide link interfaces; they implement no functions and do not
replace runtime libraries. The probe checks the loaded IOSurface's unique
Apple emulated-client symbol and exact Intel image UUID
`de6d901187273941ae180012fc708e0f`, then exercises remote creation, lock/write,
seed, real Mach-port lookup, shared pixels, Qt export and normal release. Its
arguments are `<Apple-IOSurface> <viewer-socket> <image-uuid> <active-XPC-provider>`.
It requires the provider-aware memory shim before main. The platform-7
`XsimXPCShmemSim.dylib` has a two-level `__DATA,__interpose` map binding and is
staged in `.cache/native-xpc-shmem`; reproduction owns its manifest. The staged
probe now enters main after original Foundation/Swift/Network initialization,
selects its active Apple XPC provider, and verifies the original IOSurface UUID.
The first genuine create reached Apple XPC, then Apple's dispatch initialization
rejected the host workqueue feature contract before the host received Method 0.
The exact startup failure was `QoS Maintenance support required`, followed by
the kevent capability requirement. Kernel evidence is
`.cache/evidence/ios26-surface-create-symbolized.txt`; actual main/provenance
output is `.cache/evidence/genuine-iosurface/client-fullenv.log`. No genuine
allocation, map, or frame has passed yet. The kernel agent owns the workqueue
fix and the host remote service in its exclusive native prefix. Its actual
installed workqueue probe now passes maintenance workers and pipe/Mach-message
kevent callbacks; the original IOSurface retry is in progress.

## Original XPC parent-host boundary

The original Apple Intel libxpc UUID is
`5c74d94fa65c39d3823c1f19b994db3d`. Its public
`xpc_connection_enable_sim2host_4sim` writes connection field `+0xc0=2`,
before activation. The original serializer already supports three distinct
version-5 formats. Mode 0 uses magic `0x40585043`, mode 1 uses
`0x7870633f`, and sim2host mode 2 uses `0x58504321`. The actual table is at
Intel `0x36ca0`. Darling's host libxpc serializes and accepts only mode 0.
The scalar, string, data, dictionary and Mach-send type tags match; actual
cross-provider port transfer and nested dictionary decoding still require a run.

Original Apple's bootstrap lookup uses an XPC pipe in mode 1 and launchd
routine `0x324`. Darling launchd instead implements legacy `job.defs`
MIG routine 404. The simulator's own modern Apple XPC domain must retain its
original launchd_sim handling. Parent-host service routing is a separate
compatibility boundary.

`native/display/bootstrap_legacy.[ch]` implements only a real, bounded MIG404
lookup, with the generated 188-byte request and checked 40-byte successful
reply. It returns an owned Mach send right. An actual Darwin probe verifies
that this lookup and Darling's public bootstrap lookup return the same real
port; absent services return 1102 with a NULL output and overlong names return
4 with a NULL output. All checks exit zero. Evidence is
`.cache/evidence/iosurface-host/legacy-lookup.txt`. Generated reference MIG
output is `.cache/native-display/bootstrap-abi/jobUser.c`.

The first genuine platform-7 wire run entered main but returned 4 from the
lookup because Apple's `bootstrap_port` global was still zero. Original
libxpc initializes that global lazily in `__xpc_init`. The kernel probe
confirmed that `task_get_special_port(task, 4)` already returns a real send
right with type `0x10000`. Evidence is
`.cache/evidence/bootstrap-port-simulator.txt`. The rebuilt connector obtains
that dedicated right, performs the lookup, then deallocates it. It preserves
Apple's global and initialization. The actual retry obtains task bootstrap
port5123, receives service port2563 from MIG404 with result0, and selects the
checked original mode-0 serializer. It then reaches unimplemented syscall375
before Method0 is received. Evidence is
`.cache/evidence/genuine-iosurface/host-wire-ulock2.json`. The previous
`kevent_id` workloop request was on XPC's failed-connection error path; the
new successful-lookup run requires its own stack classification.

`native/display/iosurface_host_compat.c` uses that lookup only for
`com.apple.IOSurface.Remote`, then constructs the real Apple endpoint with
`xpc_endpoint_create_mach_port_4sim` and its real connection with
`xpc_connection_create_from_endpoint`. It retains the active provider's
object classes, queues, serializer, deserializer and rights. Before activation
it selects the original Apple mode-0 serializer, with an exact image UUID,
platform getter/setter instruction gates and wire-table byte gate. It changes
no live connection. Automatic interposition applies only to the original
IOSurface UUID's creator return offset `0x8afa` and enable return offset
`0x8b05`, with exact call bytes and the same tracked connection. All other
calls forward through the retained original public function.

Build with `python3 tools/build_iosurface_host_bridge.py`. The platform-7
artifact is `.cache/native-display/XsimIOSurfaceHostSim.dylib`; enable it with
`XSIM_IOSURFACE_HOST_BRIDGE=1` and inject it alongside the provider-aware
shared-memory module for the original IOSurface probe. Its manifest records
the original files, UUIDs, instruction gates, hashes and unverified wire/boot
status. The separate `iosurface-host-wire-probe-sim` first checks actual Apple
Method 0 scalar/data reply decoding and unsupported Method 999. Its first run
confirms the real endpoint lookup and mode selection but does not yet reach
the host method handler. These helpers do not replace the child bootstrap namespace,
fabricate endpoints or declare a successful Simulator boot.

Original disassembly is under `.cache/evidence/runtime-render-boundary` in
`runtime-xpc-{symbols,disassembly,strings}.txt`. Host source evidence is
`.cache/large/libxpc-display-reference/src/serialization.m` and
`internal-include/xpc/serialization.h`; legacy source is
`.cache/large/vibedarling/src/launchd/liblaunch/job.defs`.

## Original compositor CPU fallback

The supplied `backboardd` imports QuartzCore's window-server/render-server API,
IOSurface and Metal. The actual runtime's `SimFramebufferClient` is a wrapper.
Its initializer at Intel `0x476f` reads `SIMULATOR_FRAMEBUFFER_FRAMEWORK` and
passes that value to `dlopen` at `0x4789`. Runtime integration must set this
variable to the real host Apple SimFramebuffer binary path. The value `1`
used by our directly loaded host diagnostics does not load the runtime wrapper.

QuartzCore's `CAWindowServer _detectSimDisplays` calls `SFBConnectionCreate` at
`0x25c210`. `SimDisplay::map_surfaces` creates the swapchain at `0x2b290e` and
allocates three original window-server surfaces through `Display::allocate_surface`
at `0x2b2a32`. It does not require a Metal context in that mapping routine.
`SimDisplay::swap` calls Begin/AddSurface/Submit at `0x2b1f6c`, `0x2b2040` and
`0x2b210d`. These are the same host APIs and Mach presentation protocol already
verified against the Linux display service.

Normal `SimServer::renderer` at `0x1a81e0` creates `CAMetalContext` and a Metal
rendering context. However, the unchanged binary has an explicit software path.
If the virtual renderer returns NULL, `SimServer::render_update` branches at
`0x1a8548` to original `Server::render_update` at `0x280574`.
`SimServer::render_surface` also branches at `0x1a8637` to the original base
method at `0x2805b2`. Both call original `Server::sw_renderer` at `0x280648`.
That routine constructs the real `SWContext` and renderer, stores them in
the base object's normal `+0xc0/+0xc8` fields, and applies its renderer flags.
The base render methods set the display's software state bit `0x400` and call
the same original `Display::render_display/render_surface` machinery.
`SWContext::make_buffer_current` at `0x12b9d8` locks the original surface and
passes its mapped bytes/stride into `set_destination` at `0x12bae9`. Its
32-bit BGRA format matches the host CPU storage. This is binary evidence of a
real CPU compositor route; actual layer rendering and cleanup still need a run.

`native/display/ca_software_compat.c` selects only this existing fallback.
Set `XSIM_CA_SOFTWARE_RENDERER=1` and inject the platform-7
`.cache/native-display/XsimCASoftwareSim.dylib`. Its actual two-level
`__DATA,__interpose` record declines `MTLCreateSystemDefaultDevice` only for
the real `CAMetalContextCreate` call's return address at `0x2ed2a7`.
It requires Intel QuartzCore UUID `cfc8fddc7c8a337e85119c201e360279` and exact
instruction bytes for that call, both existing fallback branches, and the
software constructor. All other callers use the retained original Metal
function. It does not modify Apple's image or fabricate a GPU/context.
Build-only TAPI declarations retain canonical original Metal/libSystem IDs.

Build with `python3 tools/build_ca_software.py`. The build verifies those gates
against the original file. `.cache/native-display/ca-software-manifest.json`
records its original hash, instruction gates, ABI, staged hashes and unverified
render/boot status. LLVM confirms platform 7 and the real interpose record.
The `ca-software-probe-sim <original-QuartzCore>` now checks the original
loaded image and invokes its actual private `CAMetalContextCreate`. The
original function is local at `0x2ed293`, so the probe obtains its image base
through exported CALayer and checks the UUID and branch bytes first. Its
Metal call reaches the checked adapter, returns NULL normally and the probe
exits zero. Evidence is
`.cache/evidence/ca-software-policy-fixed/verification.json`, stdout and the
original dyld interposing trace. This verifies the actual selection boundary;
it does not prove original SWContext rendering, display state or pixels.

The first run bypassed our inserted adapter. The installed Darling loader's
`_amfi_check_dyld_policy_self` at `0x1070` returns policy `0x3f`. Its version-10
Simulator syscall table passes that callback to the unchanged Apple
`dyld_sim`. Modern dyld reads bit `0x40` to allow interposition. The missing
bit made QuartzCore bind to original Metal and enter the original XPC/CF
preferences path, which trapped in this unbooted domain. The real binding
and fault evidence is `.cache/evidence/ca-software-interpose-trace` and
`.cache/evidence/ca-software-gdb`. Apple's
[process policy source](https://github.com/apple-oss-distributions/dyld/blob/main/dyld/DyldProcessConfig.cpp)
and [interpose table source](https://github.com/apple-oss-distributions/dyld/blob/main/dyld/DyldRuntimeState.cpp)
confirm this boundary.

`tools/build_display_dyld_policy.py` creates a separate Darling loader copy,
checks the complete callback bytes
`554889e548897df8488975f0488b45f048c7003f00000031c05dc3`, and changes only the
immediate policy byte at `0x1083` to `0x7f`. All other policy bits retain
their existing value. `--install` stops and changes only `xsim-display`.
The original Apple loader and framework files remain untouched. Provenance
and exact byte differences are in `.cache/native-display/dyld-interpose.json`.
The verified original dyld trace now shows QuartzCore's Metal import bound
to the inserted library. Native/bootstrap integration must enable this
Darling policy bit before relying on the IOSurface creator or shared-memory
map interpose records; loading an inserted image alone did not enable them.
It has not executed yet. The current workqueue dependency belongs to the
kernel agent. Display state, surface lifetime, actual rendered frames and input
remain required before any Simulator GUI claim.

The normal GPU alternative is the runtime `MTLSimDriver`. Metal loads it at
`0xdd7d2` and calls its real `MTLCreateSimulatorDevice`. The driver performs
bootstrap lookup and opens the host service `com.apple.metal.simulator` with
a profile/variant suffix, enables sim2host and obtains a host feature profile.
The supplied `SimMetalHost.xpc` links real macOS Metal and IOSurface; its
backend processes serialized GPU operations. The current CPU IOSurface and
SFB service cannot execute those commands. The checked software selector
avoids claiming that this Metal backend is implemented.

Durable original binary evidence, hashes and Intel disassembly are under
`.cache/evidence/runtime-render-boundary`. Named excerpts include
`SimServer-render-update.txt`, `SimServer-render-surface.txt`,
`Server-software-renderer.txt`, `SimDisplay-map-surfaces.txt`,
`SWContext-make-buffer-current.txt`, and `CAMetalContextCreate.txt`.

## Diagnostic object lifetime issue

Before the weak compatibility fix, calling `CFRelease(swapchain)` reached Apple's
`__SFBSwapchainDeallocate` at Intel offset `0xac0c`; at `0xac52` it calls
`_SFBSwapchainGetByIDAndRetain`, finds a nonzero weak table entry, and branches
at `0xac5a` to the assertion at `0xade5`. Exact failure text is
`finalizing with a non-zeroed weak ref`.
The diagnostic ABI uses pointer-sized CF references, correct 8-bit Boolean
returns, two-double CGSize, and stack-passed four-double CGRect. Successful
connection, swapchain creation, and pixel transport validate those calls.

The cause was verified at two compatibility boundaries. Darling's
`NSConcreteMapTable` stores raw pointers for weak entries instead of registering
Objective-C weak slots. Its actual default CF bridge class `__NSCFType` also
lacks `_tryRetain`/`_isDeallocating` and weak-retention overrides; it inherits
NSObject's separate Objective-C side-table behavior. `XsimWeakMap.dylib`
implements the SFB map configurations with `objc_storeWeak` and
`objc_loadWeakRetained`, and adds CF-aware weak hooks to `__NSCFType` using
`_CFTryRetain` and `_CFIsDeallocating`. This does not rebuild CF. The
`weak-map-probe` verifies ordinary NSObject, CFDictionary, and registered custom
CF types, including a nil weak lookup from inside a CF finalizer. Source
evidence is in the official read-only references
`.cache/large/foundation-display-reference` and
`.cache/large/corefoundation-display-reference`.

Apple's `_SFBSwapSurfaceFence` event handler calls `dispatch_group_leave` at
Intel offset `0xaa0a`, then cancels its source. Its cancel handler begins at
`0xaa81` and releases the captured fence later. Darling can wake the producer
before that cleanup, causing the next Submit's weak-map check to find a live
fence. `XsimFence.dylib` retains Apple's original wait and original cancellation
block. After the original wait succeeds, it waits for that block to execute
and be disposed, using the same absolute deadline. The adapter accepts only
the checked supplied Intel SFB offsets. Call
`xsim_sfb_prepare_fences(apple_sfb_dlopen_handle)` after loading the original
library; unsupported versions return -1. This is a lifecycle correction,
not a substitute completion signal. `fence-cancel-probe` and
`fence-object-probe` separately verify real Mach send-dead notifications,
cancel callbacks, and captured Objective-C object disposal.

The negative timeout check exposed a separate Darling host bug. The installed
kernel's `sys_ulock_wait` converts timeout to Darwin errno -60, then its
`ULF_NO_ERRNO` path at Intel `0x60a21` masks it into -2108. The public wrapper at
`0x45420` routes that through `cerror`, violating libdispatch's expected raw
negative errno contract. `XsimUlock.dylib` calls the same original wait/wake
without that flag, recovers its actual Darwin errno, then restores the caller's
errno. No futex wait or timeout is skipped. The standalone
`dispatch-timeout-probe` verifies -60 and unchanged errno, and an incomplete
dispatch group now returns timeout normally. The actual SFB negative check
holds the consumer's receive right for 100ms while the producer requests a
5ms deadline; producer returns the expected timeout exit 10 and listener/Qt
exit zero. Run
`python3 tools/verify_native_display.py --public-client --fences --fence-timeout-check`.
Evidence is `.cache/evidence/display-fence-timeout-fixed/verification.json`.
`python3 tools/verify_native_display_lifetime.py` records all four independent
weak-reference, cancellation, object-disposal, and timeout checks in
`.cache/evidence/display-lifetime`.

## Platform-7 presentation staging

The verified earlier SFB runs use the supplied macOS host image, Intel UUID
`096943d5ef4a38d9ba9cf0ab4574aba4`. The runtime instead needs the original
platform-7 image at
`.cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/PrivateFrameworks/SimFramebuffer.framework/SimFramebuffer`.
Its Intel UUID is `2558e10ed0373bedabcdf81a7285e6c9` and SHA256 is
`3e04c24394bb326e24e1c7fc7d5ce7e2244da0e67c43171e6176fdea9bbe6a09`.
Use its Darwin absolute path as `SIMULATOR_FRAMEBUFFER_FRAMEWORK`. This
image imports the runtime's original Foundation, CoreFoundation and IOSurface.
The macOS weak-reference/fence adapters have no verified contract with it.

The platform-7 image exports `_SFBSetServerPort` at Intel `0x9533`. It copies
the supplied real send right with `MACH_MSG_TYPE_COPY_SEND` and drops its old
right. `_SFBGetServerPort` returns that retained right. This gives the host
forwarding path a direct original API, without replacing the child's modern
bootstrap domain. Avoid setting the same port twice, because this exact
image's equality return precedes its unlock. The probe sets the actual port
once, then clears it only after normal teardown.

`python3 tools/build_runtime_sfb_probe.py` stages
`.cache/native-display/runtime-sfb-probe-sim`. It validates the original
IOSurface, platform-7 SFB, QuartzCore and CoreGraphics UUIDs. It allocates a
real original IOSurface, creates an original CGBitmapContext over its mapped
bytes, then invokes original `CALayer renderInContext:` on a red layer with
a centered blue child. It performs no handwritten pixel writes. All 256
pixels must match before submitting through original SFB with `UseFences`.
It requires the original consumer reuse fence and normal CF teardown.

This probe is built but has not executed. It is an Apple-rendered component
check; it does not prove `Server::SWContext`, backboardd or SpringBoard output.
The manifest explicitly records those unverified states. The kernel agent
must provide genuine IOSurface creation and both host service endpoints in
the same prefix before the run. The listener should use the verified host
SFB message builder, `--diagnostic --frames 1`, width/height16 and the Qt Unix
socket. Independent Qt PNG readback must also match the rendered layer tree.

The same build also stages `runtime-layer-probe-sim`, an independent original
CALayer/CoreGraphics bitmap check over ordinary caller-owned storage.
`python3 tools/verify_runtime_layer.py` sends only pixels produced by original
`renderInContext:` directly from Darwin to Qt and compares the PNG separately.
It sets the component diagnostic flag and does not substitute an IOSurface
object. This probe currently validates both Apple images, then traps before
its first CoreGraphics allocation completes. No pixel-production proof is
recorded. The exact fault is original libxpc `__fetch_self_token.cold.2` at
`0x3418a`, called by original CF preferences during graphics initialization.
Evidence is `.cache/evidence/original-calayer-bitmap-gdb/stack.txt`.

The named-sRGB variant does create an original color space successfully,
then reaches the same token trap in bitmap-context initialization. Its
evidence is `.cache/evidence/original-calayer-srgb-bitmap` and
`.cache/evidence/original-calayer-srgb-gdb`. This keeps the original graphics
implementation and confirms that selecting a standard bitmap color space
does not remove the remaining server identity dependency.

The independent `audit-token-probe-sim` narrows that dependency through real
public `task_info(task, TASK_AUDIT_TOKEN=15, count=8)`. It returns success and
the correct PID, but the token has `val[7]=0`. Original XPC requires a nonzero
process generation. The actual provider is Darling's original task_info
entry at `/usr/lib/system/libsystem_kernel.dylib+0x19390`; getpid binds its
`+0x42ffc` entry. Actual uid/euid/gid/egid are all 1000, while the inherited
token's real UID/GID fields remain zero. Evidence is
`.cache/evidence/display-original-audit-provider/client.log` and its receipt.

This is server identity state, not a compositor ABI issue. The inspected
dtape task constructor inherits the audit token and updates only PID;
TASK_AUDIT_TOKEN returns that token unchanged. Its registry assigns an
EternalID after Process construction, so initial `p_ident.eid` cannot be
assumed to contain the registered identity. Reproduction owns the actual
server lifecycle correction and kernel owns installed provider integration.
No authentication identity values or server patches have been supplied by
the display module. The exact next dependency is a coherent frozen server
snapshot with real token lifecycle semantics, followed by the original
CALayer and IOSurface/SFB runs.

## Original input boundary

The supplied platform-7 SimulatorHID framework is at
`.cache/large/apple-system26/Library/Developer/PrivateFrameworks/CoreSimulator.framework/Versions/A/Resources/Platforms/iphoneos/Library/Frameworks/SimulatorHID.framework/SimulatorHID`.
Its Intel UUID is `61c8520fd96231dea5c480bcd7a4efc4` and SHA256 is
`0647ca27056a253aef4fe0e11b12b346199e064d5513f86944a20111b20e7713`.
Original `-[SimHIDSystem initUsingHIDService:error:]` looks up
`IndigoHIDRegistrationPort`, allocates its real event receive right, and sends
a 24-byte Mach header with bits `0x1413`. The host receives a send right to
that guest port. Subsequent events carry the Indigo header at byte24 and
160-byte data records at byte32. The original receive block decodes those
records into original IOHIDEvent objects. The supplied callback prefers an
original virtual HID service and falls back to its HID event-system client
when the service manager returns no service. A working backboardd HID endpoint
remains necessary for actual input delivery.

Evidence is `.cache/evidence/runtime-input-boundary/inventory.json` and the
SimulatorHID, IndigoLegacyHIDServices and SimulatorKit disassembly files in
that directory. Meta's
[Indigo header](https://github.com/facebook/idb/blob/main/PrivateHeaders/SimulatorApp/Indigo.h)
provides a primary-source layout reference. The supplied image uses record
size `0xa0`; its single-finger event is 352 bytes with a root and child record.
Older hardcoded `0x90` layouts should not be used for this runtime.

`python3 tools/build_indigo_probe.py` stages a macOS host
`indigo-host-probe` and platform-7 `indigo-runtime-probe-sim`. They use actual
Mach rights for the 24-byte registration and then send keyboard down/up and
a two-record finger event. The guest checks the actual SimulatorHID and
IOKit UUIDs and exact decoder prologue, then invokes the original private
decoder at `0x5e3c`. Its ABI is one mutable 160-byte Indigo data record and a
retained IOHIDEvent result. The probe validates keyboard usage/page/down,
finger coordinates/range/touch, timestamps, and normal CF release. The
runtime arguments are the supplied platform-7 SimulatorHID image and
`/System/Library/Frameworks/IOKit.framework/IOKit`.

The original decoder run now passes in the independently owned
`xsim-display` container and `display-native-prefix-v1`. Separate Darwin
processes transfer the actual registration right and deliver the Indigo
events. Supplied SimulatorHID and original IOKit image UUIDs pass. The original
decoder returns the expected keyboard fields, both finger records and exact
timestamps. Both processes exit zero after normal CF and Mach-port cleanup.
Evidence is `.cache/evidence/indigo-original-relative-root/verification.json`
and its logs. The registration sender is our diagnostic program, so this
does not verify original `SimHIDSystem` registration or delivery into
backboardd/apps. Both states remain false. Actual application input still
needs the original runtime HID event-system service.

The continuous Qt input sender now passes through the original decoder.
`python3 tools/verify_qt_indigo.py --xvfb` creates an owned X11 server and
uses XTEST through xdotool to focus the real Qt window, press and release A,
and perform a pointer down, drag and release. It does not use QtTest
injection. `indigo-input-bridge` receives five checked Qt packets, transfers
real Indigo Mach messages, and the platform-7 probe validates two keyboard
events and six original finger records. A click outside the image viewport
produces no input packet. Both Darwin processes exit zero after normal
cleanup. Evidence and artifact hashes are in
`.cache/evidence/qt-indigo-xvfb-final/verification.json`.

`--disconnect-check --xvfb` also passes. XTEST holds A and a finger in the
actual Qt window, then the check terminates Qt. The continuous Darwin sender
detects the real socket EOF and releases both inputs through actual Mach
events. The original decoder validates both finger-up records and key-up;
both Darwin processes exit zero. Evidence is
`.cache/evidence/qt-indigo-disconnect/verification.json`. This independently
checks that a closing GUI cannot leave its verified guest input held.

Qt uses `--input-socket <Unix-path>` alongside the frame socket. Input
packets are 48 bytes with version 1, a monotonic sequence, normalized
coordinates, USB keyboard usage and down/up/move state. The host sender
checks packet order and held state, clamps no invalid coordinates, and
releases held input if Qt disconnects. This verification uses an explicitly
marked viewport transport fixture. It proves no original iOS frame,
backboardd delivery or production Wayland input.

`tools/prepare_display_native.py --install` freezes the kernel agent's
verified workloop providers, signature-adapted host loader and event-link
server. It installs only into stopped `xsim-display` and creates its own
overlay. Snapshot provenance is
`.cache/large/display-native-provider-v1/snapshot.json`. It never alters
`xsim-native`, `xsim-bootstrap` or the shared runtime overlay. The original
initializer bridge's `/Volumes/SystemRoot/ios-mount` path needs a relative
Linux symlink; the first absolute-link experiment failed loading the original
kernel image and is retained under `.cache/evidence/indigo-original`.
The corrected run keeps Apple's read-only runtime untouched.

## Original HID consumer staging

The input route now has a concrete original consumer contract. The original
`BackBoardHIDEventFoundation` Intel UUID is
`0aeeda8634b53c2cba8ea119d7c957c4`. Its `BKHIDSystem` initializer calls original
`IOHIDEventSystemCreate` at `0x2e274`. `startHIDSystem` opens that actual object,
then calls original `IndigoHIDSystemSpawnLoopback` at `0x2e35b` with the same
event-system reference. `_beginHandlingEvents` installs
`__BKIOHIDEventCallback` through original `IOHIDEventSystemSetCallback`.
That original callback at `0x2f406` calls `__BKHandleIOHIDEventFromSender` at
`0x2f419`. These are binary observations, not executed BackBoard evidence.

Original `SimulatorClient` UUID `1a696fea8dad3a52bab993d2c1b75c0f` implements
`IndigoHIDSystemSpawnLoopback` at `0x2e19`. It reads
`SIMULATOR_HID_SYSTEM_MANAGER`, sends `NSBundle bundleWithPath:`, obtains the
bundle's `principalClass`, checks its real protocol conformance, and calls
`initUsingHIDService:error:` with the original event-system reference.
Therefore the environment variable must name the original
`SimulatorHID.framework` bundle directory. An executable path is incorrect.
The supplied `Info.plist` names `SimHIDSystem` as its principal class.
The bootstrap owner received this correction.

The supplied `SimHIDSystem` initializer creates original virtual services
before its host registration. Its receive callback at `0x5883` receives real
Mach messages with a 4096-byte initial buffer. It uses `MACH_RCV_LARGE` and
allocates the reported size before retrying a message that is too large.
After original decoding and child-event attachment, it asks
`serviceForIndigoHIDData:` at `0x5c0b`. A returned original service receives
`dispatchEvent:` at `0x5c2e`; that method calls original
`_IOHIDServiceDispatchEvent` at `0x8185`. If no service is returned, the
callback calls original `IOHIDEventSystemClientDispatchEvent` at `0x5c40`.
The existing Qt proof exercises the decoder only. Neither branch has yet
delivered an event to BackBoard or an application.

Tracing that original service selection exposed a real sender bug that the
decoder check could not catch. Keyboard packets used target 50, which names
the original main-screen touch service. The supplied SimulatorKit keyboard
constructor at `0x11c17` uses target 100. The original SimulatorHID manager
associates its `externalKeyboardService` with NSNumber 100 at `0x9305` and
`mainScreenTouchService` with NSNumber 50 at `0x8f32`. The sender now uses
target 100 for keyboards and 50 for touch. The earlier decoder evidence
remains a decoder-only result; original service selection still requires
the pending consumer run. Build artifacts and the manifest were refreshed.
The updated real Qt/XTEST run passes in
`.cache/evidence/qt-indigo-target100-original-selector/verification.json`.
It also calls the supplied original `IndigoHIDDataTarget` at `0x8240` after
UUID/prologue checks, independently verifying target 100 for keyboard
records and 50 for touch records received through actual Mach messages.
Both Darwin processes exit zero. This still does not execute the virtual
service manager or prove application delivery.

`python3 tools/build_indigo_system_probe.py` stages the platform-7
`indigo-system-probe-sim` and `XsimHIDHostSim.dylib`. Both build with checked
original UUIDs and compiler warnings treated as errors. The probe obtains
real `IOHIDEventSystemCreate/Open/SetCallback` objects and invokes original
`IndigoHIDSystemSpawnLoopback`. Its final callback is our component observer;
it will verify original registration and the original virtual-service
callback route without claiming BackBoard or application delivery. The
probe removes its callback, closes the event system, and releases local
references. Original SimulatorClient retains its manager for process lifetime.
No private manager state is rewritten.

The injected host adapter changes only original SimulatorHID's
`bootstrap_look_up` call returning to `0x5589`, after UUID and 13-byte
instruction checks. It requires explicit
`xsim_hid_host_use_parent_port(real_parent_send_right)` before original HID
initialization and retains its own reference. A real child must first resolve
`com.apple.CoreSimulator.host.bootstrap_port` through its original modern
bootstrap protocol. Only the returned parent-host right receives legacy
MIG404 lookup for `IndigoHIDRegistrationPort`. The child's original
`com.apple.iohideventsystem` lookup/check-in remains unchanged; the actual
backboardd job already declares that Mach service with `ResetAtClose`.
The adapter has no constructor or implicit child-as-parent fallback.
`--parent-host-domain` is explicit standalone-probe use in the owned host
prefix. The verified Darling loader interposition-policy correction is required.

Staging provenance is `.cache/native-display/indigo-system-probe-manifest.json`.
Actual original image hashes, symbols and disassembly are in
`.cache/evidence/runtime-hid-consumer/inventory.json` and adjacent files.
`tools/verify_indigo_system.py` accepts an explicit owned prefix, overlay,
device and frozen snapshot. It has not run yet. Original HID-system
registration, original HID-system callbacks, BackBoard input and application
input remain false. The exact execution dependency is the combined verified
server lifetime/audit-generation snapshot plus the current real workloop
Mach-buffer drain implementation. The existing display prefix stays frozen
until that handoff, then original CALayer/SFB and HID consumer checks can retry.
The kernel owner has now proved actual platform-7 workloop polling with
Mach data through the original Apple libc. The installed proof is
`.cache/evidence/workloop-poll-installed-simulator.json`; the final adapter
is `.cache/native-kernel-workloop-data-final`. Display staging still awaits
the coherent audit/lifetime server snapshot because its semaphore race is
under repair by the server owner.

`tools/prepare_display_native.py --source-snapshot <directory>` can now freeze
a coherent provider/loader/server bundle with checked snapshot hashes into a
fresh display-owned prefix and overlay. It preserves the already-correct
relative `/ios-mount` link on repeat installs. No new provider was installed
while staging this consumer.

## Coherent provider and original presentation staging

The kernel owner accepted the combined lifetime, audit-generation, Mach-buffer
poll and empty-auxiliary-vector snapshot in
`.cache/large/native-audit-workloop-provider-v2/snapshot.json`. Its actual
installed checks pass in `.cache/evidence/native-audit-final-installed/verification.json`.
It is now copied into the independently owned
`.cache/large/display-native-provider-v2/snapshot.json`, with a fresh
`display-native-prefix-v2`, `display-native-overlay-v2` and device directory.
The installer takes the initializer bridge from the same frozen snapshot.
The source bundle removes execute permission from its files; the installer
now restores read/execute mode 0555 on its server copy without changing bytes.
The first failure and retry are retained under `.cache/evidence/display-v2-audit`.

`tools/verify_runtime_sfb.py` stages original CALayer pixels in original
IOSurface storage and presents them through the supplied platform-7 SFB.
Its build and plan-only check pass. It checks the frozen and installed provider
hashes, all original Apple image hashes and UUIDs, actual allocation mapping,
all 256 original-rendered pixels, the original consumer reuse fence, normal
SFB teardown, asynchronous remote release and independent Qt PNG readback.
The original bitmap uses named sRGB, which avoids requiring a device profile.
The host daemon has no original-client exit RPC. Unique copied executable
paths permit termination of only this run's children after observing release.
The report records this explicit daemon shutdown separately from normal
client cleanup. SpringBoard, SWContext and Simulator boot flags remain false.

Original IOKit adds a separate child-bootstrap dependency to HID integration.
`IOHIDEventSystemCreate` at `0x7caea` calls original `bootstrap_look_up2` for
`com.apple.iohideventsystem` with flags 8 at `0x7cbda`. If that service already
exists, it calls original `bootstrap_check_in` at `0x7cf25` before creating its
local event system. `IOHIDEventSystemOpen` schedules the original server and
session. The narrow host adapter leaves these APIs unchanged. The exact
original consumer check will expose this boundary independently of the
already-verified Indigo decoding.


## Accepted activity snapshot and remaining original graphics gates

The owned display container now uses the checked immutable activity v3 bundle
in `.cache/large/display-native-provider-v3/snapshot.json`, a fresh
`display-native-prefix-v3`, its own overlay and device directory. The real
server hash is `587a0c35e7bda805e982b289a86c6d7726c99b570b4c3915ce15af5db0d8bde8`.
The kernel owner's public platform-7 activity proof is
`.cache/evidence/activity-installed-simulator.json`. It allocates actual
server-wide ranges through pinned XNU's activity allocator, including fork
and concurrent threads. Its v3 acceptance does not imply every v2 regression
was repeated. The bitmap verifier now checks all installed provider hashes
against the frozen display snapshot before launching the original client.

The actual v2 original audit query passed in
`.cache/evidence/display-v2-audit/verification.json`: the original API returned
all eight audit-token words, truthful UID/GID 1000, and real process identity.
The v2 original bitmap entered genuine QuartzCore/CoreGraphics and created
named sRGB, then required the missing activity allocator. Its captured original
caller is `.cache/evidence/original-calayer-activity-gdb/symbolized.json`.
The v3 retry passes that earlier gate but still produces no pixels:
`.cache/evidence/original-calayer-bitmap-v3/verification.json`.

The next exact failure is captured in
`.cache/evidence/original-calayer-v3-fault/{stack.txt,fault.json,libdispatch-intel}`.
Original libdispatch `__firehose_task_buffer_init` at VM offset `0x297ec`
executes SIGILL with `BUG IN LIBDISPATCH: Unable to get the unique pid (size)`.
Its actual `proc_pidinfo(getpid(),17,1,buffer,56)` returned size 1; it requires
56. The original chain runs through `CGBitmapContextCreate`, CoreGraphics font
rendering defaults, genuine CoreFoundation preferences and voucher activity.
The actual identity query is BSD syscall 336 `proc_info`. The two syscall 381
`__mac_syscall` diagnostics are separate and are not this fatal gate. The
kernel owner owns the truthful process-identity provider. Rendering,
original IOSurface allocation, original platform-7 SFB and SpringBoard remain
unverified. The prior v2 SFB attempt stopped during host startup after the
HID server died; it never launched the original SFB client and is not protocol
failure evidence.

## Real per-user host registration and lookup

Truthful UID 1000 exposed Darling launchd's actual per-user namespace behavior.
`native/display/bootstrap_legacy.c` now handles genuine `1099`
`VPROC_ERR_TRY_PER_USER` by requesting actual MIG418 per-user context and
retrying MIG404 lookup once. MIG418 request size is 36 bytes and its success
reply is 40 bytes with one checked send-right descriptor. UID zero is the
original API argument; pinned launchd replaces it with the non-root caller's
real audited UID. The helper never changes the borrowed bootstrap right or
Apple's lazy bootstrap global and drops the dedicated context on each path.
The generated reference is `.cache/native-display/bootstrap-abi/jobUser.c`.
The actual v2 64-lookup refcount check passes in
`.cache/evidence/legacy-per-user-v2/client.log`; a separate actual host task
and second Mac client pass in `.cache/evidence/iosurface-cross-task-v2`.

Kernel inspection found different registration and lookup conditions in
pinned launchd `job_mig_register2` and `job_mig_look_up2`. A UID-1000 root
launchd can accept a host service in its root domain while anonymous clients
are directed into their UID-1000 domain. Host service startup therefore now
obtains genuine MIG418 context before `bootstrap_register` and drops that
context afterward. IOSurface.Remote, SFB and Indigo host sources use this
contract. The independently named diagnostic service in
`.cache/native-display-context-v3/iosurface-remote-server-namespace` leaves
existing live mapped binaries unchanged. Actual context acquisition,
registration, original public self-lookup, and a second task's public/raw/owned
lookup all pass in `.cache/evidence/host-per-user-register-v3/verification.json`.
No UID, bootstrap global or endpoint is fabricated.

## Original HID consumer server fault

The original HID-system probe actually entered main with UUID-checked original
SimulatorClient and IOKit under v2. Its real `IOHIDEventSystemCreate` route
triggered an actual Darling server assertion during a Mach MOVE_RECEIVE
port-descriptor copyout. The exact captured stack is
`.cache/evidence/hid-system-server-gdb/server-stack.txt`. The pinned XNU
`filt_machport_turnstile_prepare_lazily` requires both `KN_SUPPRESSED` and
`KN_LOCKED` at `ipc_pset.c:521`, but the delivered knote violates that condition.
The server's subsequent SIGPIPE happens while `panic` flushes its closed
startup output pipe; it is not the underlying fault. The reproduction owner
and kernel owner retain the real knote/event bridge fix. The assertion is not
bypassed. Original registration and callback, BackBoard callback, application
input and SpringBoard remain false. The earlier real Qt/XTEST, Mach transport
and original Indigo decoder proofs still pass at their recorded component
scope.

The original HID fault repeats on the accepted activity v3 server. Full frames,
actual knote, port and message dumps are retained in
`.cache/evidence/hid-system-server-v3/server-stack.txt`. `kn_status` is zero,
`kn_kq_packed` is zero, and the event's saved receive flags are `0x7000a0e`.
The path is `dtape_kqchan_mach_port_fill` at `kqchan.c:106`, then original
`filt_machportprocess`, `mach_msg_receive_results` and typed copyout. The actual
XPC message ID is `0x77303074`, size `0x44`, with two descriptors; the first
carries MOVE_RECEIVE. Kernel owns the genuine filter processing/serialization
repair, and reproduction owns its server build integration. No competing
server edits were made by display. The owned v3 server is now stopped by the
same assertion; its providers remain frozen until the next accepted handoff.

The new host registration helper also passes 64 actual MIG418 acquisitions
and releases without leaking the borrowed bootstrap or context send rights:
`.cache/evidence/per-user-context-refs-v3/verification.json`. Both retained
reference counts stay 1/1 and real UID/EUID stay 1000. The server was restarted
with unchanged frozen v3 bytes only for these bounded host namespace checks.
`verify_runtime_sfb.py` and `verify_indigo_system.py` now accept `--host-build`
to select these independently built host executables without replacing an
actively mapped shared binary. `verify_qt_indigo.py` likewise accepts explicit
owned prefix, overlay, device, snapshot and build paths, and verifies all
installed provider hashes before using the selected binaries.

## Explicit IOSurface parent-port lifetime

The separately staged platform-7 IOSurface host adapter now requires explicit
`xsim_iosurface_host_use_parent_port(real_parent_send_right)` before its host
lookup. It retains one actual send reference and drops it through
`xsim_iosurface_host_clear_parent_port`. Invalid, dead and receive-only names,
and repeated configuration, are rejected. Clear is safe to call twice.
The adapter preserves Apple's lazy bootstrap global. A child must obtain the
host endpoint through its original bootstrap protocol before configuration.

The actual original-provider lifetime probe passed in the frozen v3 display
domain. It checked the original Apple libxpc UUID and instruction bytes and
measured send references `before=1`, `retained=2`, `after64=1` over 64
configure/clear cycles. Evidence is
`.cache/evidence/iosurface-parent-contract-v3/{client.log,verification.json}`.
The completed run report is preserved as `verification-run-original.json`;
the corrected manifest pointer and later artifact/provider hash checks are
recorded separately in the final report. Staging is under
`.cache/native-display-context-v3/iosurface-host-manifest.json`. No canonical
live build or original Apple runtime file was replaced. This checks authority
and lifetime only. Host endpoint lookup, child-to-host resolution, original
IOSurface allocation and a Simulator screen remain unverified.

## Display acceptance of receive and wait-timer correction

The fresh display v3a prefix independently passes the existing platform-7
`mach_receive_right_probe_sim` with real MOVE_RECEIVE transfer, a retained
sender's exact `0xfeed1234` payload, and actual kqueue/port cleanup. Its
received result is `1`, filter `-8`, Mach result `0`, and message size `112`.
The probe exits zero and the display server remains alive. Evidence is
`.cache/evidence/display-v3a-receive/verification.json`; the installer snapshot
as tested is preserved in `provider-snapshot-at-run.json`.

The accepted display snapshot is
`.cache/large/display-native-provider-v3a/snapshot.json`, SHA-256
`b7285b6e26ef581544e1820f82584e2da05d95694e1183f592e9fb25bec8433c`.
Its adapters are byte-identical to accepted v3, and its server is
`3cad4d5672f72bf4f98d323bff5f2704c20a78379f3882a94ae3d07eb379d3e7`.
Reproduction independently checked the public finite-to-infinite receive and
the exact MIG418-to-eight-second infinite receive on that server in
`.cache/evidence/wait-timer-verification.json`. The display snapshot and
copied files have no write permissions. Process-info support is excluded;
no full earlier regression suite is inferred from this acceptance.

The actual original HID consumer retry is
`.cache/evidence/indigo-original-system-v3a/verification.json`. Original
`IOHIDEventSystemCreate` returns a real object and `IOHIDEventSystemOpen`
returns `1`. The original `IndigoHIDSystemSpawnLoopback` reaches
`-[SimHIDSystem initUsingHIDService:error:]`,
`-[SimHIDVirtualServiceManager initWithEventSystem:]` and
`-[SimHIDVirtualService connect]`, then original IOKit adds its service.
That route enters original libdispatch `__firehose_task_buffer_init` and
traps at `libdispatch+0x297ec` because the actual 56-byte unique-process
query returns `1`. This is the same verified process-info gate as CG.
The signal, registers, image UUID/hash, original disassembly and symbolized
frames are in `.cache/evidence/hid-v3a-spawn-fault`.

The first debugger attempt stalled before main and is recorded as
inconclusive under `.cache/evidence/hid-v3a-fault`; its remaining processes
were stopped. The successful capture uses a separate copied probe with a
gated five-second pause after original Open and before original Spawn.
No original Apple call or image is changed. A direct uninstrumented retry
reproduces the same failure in `.cache/evidence/hid-v3a-minimal`.
Host registration and callbacks remain unverified. The server assertion
does not recur, and the server stays alive. Further consumer retries wait
for truthful process-info acceptance.

Original graphics and HID clients are separately staged under
`.cache/native-display-integration-v3a`. The verifiers accept `--client-build`,
and SFB additionally accepts `--iosurface-host-bridge`, so current canonical
client artifacts remain unchanged. The build and SFB plan-only check pass;
the original image and executable hashes are checked before execution.
All three Qt transport protocol tests pass at their existing component
scope. No original rendered iOS frame or Simulator screen is verified.

## GNUstep QuartzCore source reference (2026-10-22)

The read-only checkout `/home/sal/repo/gnustep/libs-quartzcore` is clean at
`25f73e6a8b152dc7dad1ed076a444e7a058775f1`. It is useful for later owned
adapter diagnostics. Concrete references include layer coordinate conversion
and hit testing in
[/home/sal/repo/gnustep/libs-quartzcore/Source/CALayer.m:1444](/home/sal/repo/gnustep/libs-quartzcore/Source/CALayer.m:1444),
bitmap-to-GL uploads in
[/home/sal/repo/gnustep/libs-quartzcore/Source/CABackingStore.m:157](/home/sal/repo/gnustep/libs-quartzcore/Source/CABackingStore.m:157),
and the surfaceless EGL texture-readback test design in
[/home/sal/repo/gnustep/libs-quartzcore/Tests/headless/headless_texture.m:49](/home/sal/repo/gnustep/libs-quartzcore/Tests/headless/headless_texture.m:49).
No GNUstep code was built, run or adopted.

Its renderer takes an in-process layer tree and `NSOpenGLContext`, then
updates presentation layers and draws GL textures. See
[/home/sal/repo/gnustep/libs-quartzcore/Headers/QuartzCore/CARenderer.h:58](/home/sal/repo/gnustep/libs-quartzcore/Headers/QuartzCore/CARenderer.h:58)
and
[/home/sal/repo/gnustep/libs-quartzcore/Source/CARenderer.m:212](/home/sal/repo/gnustep/libs-quartzcore/Source/CARenderer.m:212).
Header, source, build and complete file-layout inspection found no private
CADisplay/stateControl implementation, display-state shared-memory contract,
CARenderServer/MIG protocol, SimFramebuffer or IOSurface transport. The
similarly named `CADisplayLink` files contain comments only. This source does
not resolve the current null display-state memory-port reply. The coordinator's
SpringBoard request and the different backboardd six-byte export failure are
not a matched transaction pair. No kernel-candidate conclusion follows.

Keep this as a secondary rendering and public-API reference when a measured
owned-adapter defect needs it. Apple's original QuartzCore and SpringBoard
remain required. The final read-only inventory on `xsim-display` matches the
previous ten live and ten defunct processes, server 164/start 128354, all
TracerPid values zero, prefix `display-handoff-prefix-v3`, and all ten installed
hashes from accepted provider `7540acf7`. The provider manifest and original
QuartzCore disk hash also match. No Apple process was newly executed, and no
runtime correction, test-suite claim, Status change, gate or metric follows.
Evidence is `.cache/evidence/display-gnustep-quartzcore-reference-20261022-r1/`.
Assessment by OpenAI `gpt-6.1-sol`.


## Nonzero-origin identity presentation plan (2026-10-23)

Display owns one measured round on xsim-display, reusing display-handoff-prefix-v3
and its existing server 164. The verified bootstrap receiving capsule has manifest
SHA 214137a0de1d778dc538bb5fa9014e29bce131e6bf8d4b76a137d7d7682b8902.
Its fourth presentation reuses a full 1170x2532 BGRA surface, stride 4864, with
identical rectangles (226,1230,718,12) and flags 24. The recorded tuple probe
returns -1 after a successful full seed. This round will extend only bounded
identity copying, retain truthful refusal for unsupported presentations, and
measure connection survival, existing listener regressions, exact pixel
preservation and original Core Animation updates through Qt. Evidence and all
commands are under .cache/evidence/display-partial-rect-20261023-r1/. No original
backboardd or SpringBoard replay, acceptance clearance or provider adoption is
claimed by this preparation checkpoint.


## Identity rectangle fixture stops before presentation (2026-10-23)

The bounded same-position copy and terminal transport-failure distinction pass
12 focused exporter, Qt and display-mode tests. Candidate listener 020db828
is built from source 826ceaec. The first live fixture attempt, synthetic-r1,
exits 5 in 20.211 seconds before check-in or any presentation. Its original
IOSurface call reaches the host adapter without a selected parent bootstrap
port and falls back to the original connector. This is a fixture setup failure,
not a measured listener or Qt result. The attempt, exact command, output and
cleanup are preserved under .cache/evidence/display-partial-rect-20261023-r1/.
The complete command exits 1 in 28.579 seconds. The final read-only inventory
again has the same ten live processes and ten existing defunct children, with
server 164/start 128354 and all provider hashes unchanged. No presentation
acceptance, connection-survival result, Core Animation regression result or
handoff follows from this attempt. The fixture must select the parent endpoint
through the same adapter API already used by the accepted Core Animation client.


## Touch-service property investigation starts (2026-10-24)

Display owns one measured round on xsim-display with the existing display-handoff-prefix-v3. The brief and evidence skeleton are .cache/evidence/display-hid-touch-property-20261024-sol-r1/. First authenticate the original SimulatorHID image and inspect its property initialization assertion, then reproduce with the original client against the live bridge. Change only behavior the display backend actually implements, run the existing display regressions and freeze a receiving handoff, or return the exact request to kernel. No gate changes at this preparation checkpoint. Executor OpenAI gpt-6.1-sol.


## Original touch-property failure is a second framebuffer connection (2026-10-24)

Read-only SimulatorHID disassembly identifies GraphicsOrientation, an integer property on com.apple.SimulatorHID.MainScreenTouchService. The dispatch_once block calls SFBConnectionConnect at VM 0x85c0 and raises at return VM 0xdb85 when it returns false. The failed check is not an Indigo property RPC. Exact original backboardd value remains uncaptured; the owned original-client reproduction uses CFNumber integer 0.

The before-r4 original-client run in .cache/evidence/display-hid-touch-property-20261024-sol-r1/ sends a 292-byte SFB message 1, check-in segment 14, name SimulatorHID, while a separate original connection is live. The listener returns a 276-byte segment-17 error, domain 1001 and POSIX EBUSY 16. Original libobjc prints the matching SimulatorHID cold.2+118 assertion stack; the client exits nonzero. The same original property call against an idle listener returns 1 and exits 0 in before-r3. Exact wire bytes and all setup failures are retained.

Fresh map_files authentication passes on the original client. Its mapped-file fstat and canonical-file fstat match device 87, inode 158993061 and full SHA 0647ca27056a253aef4fe0e11b12b346199e064d5513f86944a20111b20e7713. A host-only mmap reproduces maps device 00:56 versus fstat 00:57 on this Btrfs file, resolving the device comparison discrepancy. This does not retroactively capture the first exited backboardd. The display server was absent after reboot; tools/start_display_native.py starts only display's existing prefix, with unchanged provider 7540acf7, server 162/start 2171932. No provider or prefix is replaced.

The next measured change permits independent SFB control sessions while preserving one active swapchain and truthful unsupported-operation errors. No runtime fix or acceptance check passes at this checkpoint. Executor OpenAI gpt-6.1-sol.


## Touch-property framebuffer connection component passes (2026-10-24)

The candidate listener cd5ed9f7 accepts independent session UUIDs and callback lifetimes for up to 16 live SFB connections. It retains one active swapchain for the real display. Another connection can query displays without replacing the presenter; another swapchain gets EBUSY. Unknown operations get ENOTSUP, stale sessions and swapchain handles get EINVAL, duplicate callback registrations get EBUSY, and dead callback names release their actual references. The XNU reference remains f6217f89, osfmk/ipc/ipc_right.c:587-622 and :704-735.

Original SimulatorHID GraphicsOrientation integer 0 now returns 1 with an existing original SFB connection and against an idle listener, both exit 0, without an exception. Each run freshly authenticates the mapped SimulatorHID file. The host answers a real connection check-in with a distinct session, not a fabricated orientation result. The library's later PurpleMain lookup does not match the advertised xsim-linux-display UID; no orientation application is claimed. The original property system retains its own returned result. The unchanged Indigo bridge 58441f0a receives three registrations and delivers real Qt key down/up and touch down/up to the original HID callbacks, mask 15. Its before/after port table remains 13 names, eight sends, six receives, one port set and zero dead names.

The after-r1 run lasts 96.363 seconds and also completes original Core Animation rendering, four matched Qt paints with stale=0 and diagnostic=0. The regressions-r1 run lasts 100.576 seconds. One listener serves four clients, including the exact (226,1230,718,12) partial rectangle with zero changed bytes outside it, truthful refusals, simultaneous query sessions, exclusive swapchains, independent callback death, stale handles and sequential abandon/release. Every client exits 0. All 27 focused Python tests pass, covering Indigo lifetime, identity pixels, display mode and Qt protocol. The full suite is not run while bootstrap is live.

Evidence is .cache/evidence/display-hid-touch-property-20261024-sol-r1/after-verification.json and regressions-r1/verification.json. The unchanged provider and existing display prefix remain installed. No original backboardd or SpringBoard ran in this owner. A frozen receiving handoff and bootstrap's original-process replay remain required. All four Simulator acceptance checks remain false. Executor OpenAI gpt-6.1-sol.


## Frozen touch-property handoff is ready for bootstrap (2026-10-24)

The receiving directory is /mnt/DATA/xsim-linux-cache/display-hid-touch-property-host-handoff-20261024-sol-r1. Its snapshot manifest SHA is b50f3f30aa6bc0b306aea75c4c34bf17fa70ffc406a078c3129977acf31099c0. Its changed listener SHA is cd5ed9f7693b1a158f1901ea0e0aeb7e9adf35bb0e60a453780ddc7d9fefeffc. All 374 payload hashes, the exact file inventory, payload modes 0444 and directory modes 0555 verify, without symlinks or extras. The six numbered steps in receiving.md replace only bootstrap's display/sfb-listener executable and handoff metadata relative to accepted listener 020db828. Indigo 58441f0a and every adapter remain unchanged.

The final frozen-r1 run executes that exact frozen listener on xsim-display. The original touch property with a concurrent framebuffer connection returns 1 and exits 0 without the exception, freshly authenticated against mapped SimulatorHID bytes. The driver exits 0 in 28.728 seconds. Its exact commands, stdout/stderr, image and provider hashes, wire exchange, prior failures and regressions remain under .cache/evidence/display-hid-touch-property-20261024-sol-r1/. final-summary.json joins those records; proposed-porting-row.md is for bootstrap and no PORTING, README or metrics file was edited.

The server was absent at dispatch entry. After measurement, explicit-DPREFIX darling shutdown returns 0 and restores the absence of any live server. Final read-only inventory matches the two original live processes, sleep PID 1 and read-only FUSE PID 25. Stopped server 162 and launchd 177 remain as two zombies under the container's non-reaping sleep PID 1; they are preserved and no clean-reaping result is claimed. All ten installed provider hashes remain unchanged and every TracerPid is zero. No other owner's domain was operated. Bootstrap still owes the original-process replay, and all four acceptance checks remain false. Model OpenAI gpt-6.1-sol.

## Display r9 provider-stop preservation checkpoint (2026-10-26)

Administrative preservation follows the Codex gpt-6.1-sol filter stop recorded
under `.cache/evidence/display-semaphore-panic-20261026-r9/filter-stop/`.
The exact original brief and rejection remain unchanged. No continuation is
dispatched. The first original controller has now closed with exit 0 in
956.873076458 wrapper seconds, after a 900.043419486-second registered interval.
Its result records no server failure. The 165-byte sink contains READY only;
the retained parser exits 2, censored-inconclusive. No fatal result, caller site
or panic-absence proof follows. One of three original attempts is used; two
remain. The prepared second controller never runs.

Existing unregister, unload and descendant cleanup all exit 0. The final
supervisor records server 282/start 183181 raw wait 15 during cleanup and
finishes; all exact cleanup signals remain preserved. Fresh read-only owner
authentication verifies all ten installed diagnostic hashes and only sleep
PID 1/start 90508 plus read-only FUSE PID 63/start 148018. There are no original
processes, servers, managed display services, tracers or zombies. Recorder,
supervisor, controller and viewer are closed. Real power bridge host
23335/start 90527 and its socket remain live; its display inhibitor was released
on server disconnect. Diagnostic capsule c2044fa4 and display-sp9-prefix remain
installed and stopped. Rollback425701eb and display-ofd-r7-prefix remain retained,
with restoration pending. Preservation installs or restarts nothing.

Evidence inventories preserve 1035 existing files/symlinks and 285 command
receipts, including failures. Existing parser, OFD, synthetic-observer and
852-test suite receipts are reused; no new test suite or original operation
runs. The live bootstrap child's untracked test remains unstaged. Status,
PORTING, metrics and acceptance remain unchanged. Operational handoff for the
unchanged next-provider continuation is
`.cache/evidence/display-semaphore-panic-20261026-r9/filter-stop/handoff-next-provider.md`.
Commit/hook and administrative retry receipts are in its
`preservation-codex/` sibling.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Display r10 finite-controller synthetic preparation (2026-10-26)

Preparation only. No candidate activation, original load/retry, PID1 action or
attempt consumption occurred. Canary1 stays a failed-scope-controller attempt,
r10 remains 1/3 used, and every earlier failed/limited control and process-history
receipt remains. Status, gate table, metrics and GUI acceptance do not change.

Frozen controller bundle 96c3a86e at
`.cache/evidence/display-lsd-receiving-20261026-r10/finite-controller-r2/qualified-sources-v5/`
uses r53's no-rendezvous load/unload route for six jobs. It changes no numeric
parent/session credential, Apple image or production byte. Every helper starts
under a container-side ancestor subreaper, including exec failures and setsid
grandchildren. All consuming waits are retained through ECHILD; the old server
stop-drain discarded wait is corrected evidence-locally. Passive main/birth/map,
FD/hash/UUID/live-byte/loader/thread authentication arms before load and remains
independent of helper completion. Opaque task/epoch/audit still require actual
backend witnesses. Fresh completed status/identity/CDHASH request-result joins
and the authenticated following operation must precede cleanup. A lone status
or diagnostic, stale/library-only map, future or cleanup-period result refuses.

The exact frozen sources pass 32 local synthetic checks, exit 0 in 3.810215 s,
with 20 owner reports, 38 distinct raw waits, all ECHILD and no new orphan/zombie.
Initial compile/assertion/timing failures and superseded bundles remain. No
broad suite runs; these tests prove authored controller components only.

Historical canary1's RunAtLoad=true was an authored lsd selection override,
not an original job declaration. Its original-semantic comparison fails and is
preserved. NEW staging snapshot 25cebdb4 at `staging-original-semantics/` omits
that forced field, preserves all six original service/session/nonpath declarations
and argument suffixes, and rebases fresh display data/HOME/TMPDIR/logs/UDID/parent
paths with retained framebuffer/HID settings. Static generation exits 0 and
never runs Darling. The no-rendezvous finite route currently has no authenticated
simulator child-manager on-demand/explicit-start request/result. Source StartJob
support alone does not prove the correct namespace or live result. That concrete
prerequisite stays open; no RunAtLoad substitute or host-manager start runs.

Baseline 425701eb/report 0fe34c85/display-ofd-r7-prefix remains live, with ten
hashes and 687 assets intact. Server 8752/start 1481349 remains owned by subreaper
8744/start 1481345; zero originals/tracers and zombies 7604/1225512,
7619/1225513, 8577/1445237 and 8633/1451562 remain. Read-only hashing changes mldr
atime only; inode/mode/ctime/bytes remain unchanged. Candidate 87938708 stays
stopped with receiver Indigo c14b8593. All 508 prior evidence hashes match.
Rollback cannot restore process history. No owner other than display is touched.

Evidence: `finite-controller-r2/report.md`, `result.json`, frozen source hashes,
`lifecycle-summary.json`, `new-staging-result.json`, `job-start-prerequisite.json`
and `finite-stop-auth-cleanup-plan.json` under the r10 evidence directory.
Next: receive/review the new frozen kernel metadata backend, qualify its paired
display composition/rollback and fresh original-semantic staging plus a genuine
job-start request/result, integrate actual task/epoch/audit evidence, and obtain
an explicit coordinator release. No remaining numerical slot is authorized.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Receive-frame parser integration, 2026-10-28

Coordinator review includes a complete56-byte transport frame at the captured
stack extent boundary and adds a minimum-sized-record regression assertion.
The correction is after the measured source pins; it receives affected hook
checks and needs fresh qualification before future use. No original replay is
claimed. The durable deferred queue above is restored frombb19491.

Coordinator clarification,2026-10-29 before02:00 Beirut: this extension is
offline preparation. The child declined a new original run because its
estimated duration exceeded the remaining time; the binding02:00 stop had not
yet arrived. Its handwritten focused-test timestamp is not a verified execution
timestamp. The orchestration completion is23:47:51.246UTC. Normal staged checks
cover integration; exact new continuation-expression qualification remains
required before original attachment. Larger6144-event caps have no live proof.
The original207 success and unproved initializer/check-in/reply stay unchanged.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
