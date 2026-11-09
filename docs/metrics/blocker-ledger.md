# Blocker ledger

## 2026-11-09: 5 cleared, 6 new (110 new / 96 cleared / 14 remaining)

**Cleared: `threadpolicy`.** In r3, original SpringBoard's
`thread_policy_get` flavor 3 (THREAD_PRECEDENCE_POLICY) receives the server's
KERN_NOT_SUPPORTED (46), count 1, get_default 0. Darlingserver stays up and
SpringBoard continues committing. The server-abort gate is cleared; policy
support and a separately sampled client return are not established. Migration
completes with error 0, which is not another counted clear. Evidence:
`.cache/evidence/display-springboard-keepserving-20261109-r3/report.md`
(note `37265809`).

**New and cleared: `sfbpresentstop`.** R3 exposed stopped presentations while
SpringBoard kept committing; r4 captured the home screen but the clock stayed
at 5:55. R5's retained-payload analysis shows the later commits change no
layers, so backboardd has nothing new to render. R7 measured the minute-timer
arm returning KERN_FAILURE (5). Kernel provider `0faf6d92` fixes the root
cause: missing Mach trap 95 (`mk_timer_arm_leeway`) in our client library.
R8 measures successful arms but its controller stops before delivery, so it
clears nothing. R9 then measures the complete timer/update/presentation chain
at every minute from 15:02 through 15:06 UTC; the frames show 3:02–3:06.
The screen keeps updating. The second boot on migrated data reaches home in
1,111 s (18.5 min). This clears the presentation-stop blocker. Evidence:
`.cache/evidence/display-springboard-secondboot-20261109-r9/report.md` and
`.cache/evidence/kernel-mk-timer-arm-leeway-20261109-r1/report.md`.

**New, open, intermittent: `pendingcall`.** In r6, at 3,258 s, darlingserver
aborts with "Thread's pending call overwritten while active" while original
SpringBoard waits for migration. The guard in `Thread::setPendingCall` sees a
second ordinary call while an undispatched call already occupies the pending
slot. The thread, the calls and the cause remain unmeasured. Kernel diagnostic
provider `f6b20f0e` logs the calls and thread state before the unchanged throw.
Non-recurrence in r7–r9 does not establish a fix; `pendingcall` remains a
counted intermittent side prerequisite, like `savedreply`. Evidence:
`.cache/evidence/display-springboard-minutetimer-20261109-r6/report.md` and
`.cache/evidence/kernel-pending-call-overwrite-20261109-r1/report.md`.

**Still open: `savedreply` and `sfblookup`.** The kernel's 9,136-round
synthetic interrupt probe does not reproduce `savedreply`, so the original
cfprefsd collision remains open. The listener's failed-lookup refusal
(`89543a7b`) has no measured backboardd response to an actual failed lookup.
Absence of these intermittent failures is not a clear. Evidence:
`.cache/evidence/kernel-saved-reply-repro-20261109-r3/report.md`.

**New and cleared: `hiddrop`.** R10 real taps reach backboardd but are dropped
with 0xE00002BC because the named-create memory entry for the HID queue is
refused. On kernel `705d45a9`, r11 measures successful queue returns, the same
20 KiB shared mapping and advancing queue head/tail in backboardd and
SpringBoard. SpringBoard handles Settings and Calendar taps and logs both
launches. Evidence:
`.cache/evidence/display-springboard-input-20261109-r10/report.md` and
`.cache/evidence/display-springboard-input-20261109-r11/report.md`.

**New and cleared: `bootstrapstall`.** R11's launches never reach
`Bootstrapping` or runningboardd. R12 observes FrontBoard enqueue the bootstrap
block but no entry in 180 s; its manager/process locks are not held. Kernel
`7374b1bc` fixes workqueue worker growth. R13 reaches `Bootstrapping
app<com.apple.Preferences>` and the RBS launch request reaches runningboardd.
Evidence: r11 above, `.cache/evidence/display-springboard-launch-20261109-r12/report.md`
and `.cache/evidence/display-springboard-launch-20261109-r13/report.md`.

**New and cleared: `role1spawn`.** R13 runningboardd constructs the Settings
job with InitialTaskRole=1 and reports spawn error 45. Kernel `7a0725a1`
admits the Darwin roles with their stored policy answers. R14's Settings
trampoline spawn succeeds (SPAWNED code 0), starting original xpcproxy_sim.
This clears the role-1 trampoline rejection, not the app launch. Evidence:
r13 above and `.cache/evidence/display-springboard-launch-20261109-r14/report.md`.

**New, open: `xpcproxyexec`.** In r14 original xpcproxy_sim's `posix_spawn` of
`Applications/Preferences` fails with 45 and the proxy exits 78. No Settings UI
appears. The job's MaterializeDatalessFiles / dataless iopolicy 2 is the
predicted refused attribute; the exact refused attribute was not traced.
Kernel `cb54fdc0` is being measured in r15; its offline backend is not a clear.
Evidence: r14 above and `.cache/evidence/kernel-dataless-iopolicy-20261109-r1/report.md`.

**Acceptance: check 3 stays passed; checks 1, 2 and 4 stay open.** Coordinator
`2c5cf03c` accepted the r4 captured Qt window and original-process graphics path,
within the headless-Xvfb and placeholder-icon scope. R9 displays on the user's
desktop and keeps updating. Real taps now reach SpringBoard and start app
launches, progressing through runningboardd to xpcproxy. No app content or new
acceptance decision follows.

**Uncounted side items:**

- R9's startup minute timer was delivered 497.8 s late. The split between
  expiration, queueing and busy startup is unmeasured; later callbacks succeed.
- `iconservicesagent` SIGSEGV leaves placeholder icons (r6/r7).
- R10's one SpringBoard SIGILL was semaphore RPC ECOMM in the close hook;
  the exact cause and relation to other RPC failures remain unproved. Evidence:
  `.cache/evidence/kernel-rpc-ecomm-20261109-r1/report.md`.
- Spotlight Darwin role 6 (DARWIN_BG) is not admitted in r14.

**Performance, not a blocker count:** the futex workloop lock and warning
rate-limiting take SpringBoard from about 644 % to 80 % CPU, and home from
34m50s to 12m47s in the paired run. The baseline host also ran Ghidra and a VM;
the individual contributions are not separated. R13/r14 second boots reach
home in about 13–14 min. Evidence:
`.cache/evidence/perf-springboard-cpu-20261109-r1/report.md`.

R2's repeated lsd EACCES, recorder/controller failures and offline preparation
add no counts. Migration completion and acceptance decisions are not clears.

Tree placement: the cleared branch `hiddrop` → `bootstrapstall` → `role1spawn`
records the preceding measured progression under check 4. The current goal
path is check 4 → `xpcproxyexec` (open). `savedreply`, `sfblookup` and
`pendingcall` remain open sibling side prerequisites with dashed inferred
links into check 4, expressing measurement dependencies rather than execution
order or causality. The four side items and performance change add no counts.

Day: 5 cleared (`threadpolicy`, `sfbpresentstop`, `hiddrop`, `bootstrapstall`,
`role1spawn`) / 6 new (`sfbpresentstop`, `pendingcall`, `hiddrop`,
`bootstrapstall`, `role1spawn`, `xpcproxyexec`), net +1 (new minus cleared).
November 8 ended at 104 new / 91 cleared / 13 remaining: 104 + 6 = 110,
91 + 5 = 96, 110 − 96 = 14 (also 13 + 1). The proposed arithmetic is correct.
CSV: `5,6,2026-11-09,1,110,96,14`.

## 2026-11-08: 5 cleared, 7 new (104 new / 91 cleared / 13 remaining)

**New (open): `sfblookup`.** On the saved-reply diagnostic provider, our host
SFB listener's `IOSurfaceLookupFromMachPort` returns null for presentation 5129
(surface port 3371), after 5,128 successful presentations. The listener exits;
original backboardd then asserts "Framebuffer Server Died" and takes SIGILL.
SpringBoard's pending migration check-in receives an XPC error and SpringBoard
exits normally (code 0). The lookup's cause remains unmeasured. Source explains
an exit-7 path, but the first listener's exact wait status was not captured.
Darlingserver stays alive until the lifecycle's cleanup SIGTERM.

**No clear:** Neither the cfprefsd saved-reply collision (`savedreply`) nor
SpringBoard's `thread_policy_get` (`threadpolicy`) occurs in this run. Both stay
open and unmeasured; absence in one attempt does not demonstrate a fix. Display
owns the SFB/IOSurface lookup investigation and the next replay.

Tree placement: `sfblookup` and `savedreply` are sibling prerequisites ahead of
`threadpolicy`, using the tree's branching and dashed inferred-link convention.
The shared downstream policy gate also has an inferred link from `sfblookup`;
both prerequisites belong to the goal path. Either can end a run before the
policy query, with the first observed stop depending on timing. This expresses
measurement dependencies, not an execution order or a claim that the cleared
SQLite stage ran in this attempt.

Evidence: `.cache/evidence/display-springboard-savedreply-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `69b34174`.
Day: 5 cleared / 7 new, net +2 (new minus cleared). Totals: 104 new / 91 cleared /
13 remaining. This run clears nothing. All four GUI acceptance checks remain
false; no SpringBoard-owned commit, post-icon frame or input response is established.

The earlier same-day decisions below are retained as history.



**New (open): `savedreply`.** On frozen provider `325aded3`, an original user
cfprefsd worker's semaphore wait is interrupted (result 14), then its reply push
hits darlingserver's "Client-pushed reply overwriting existing saved reply"
guard. The server aborts with SIGABRT (raw wait status 134 / decoded -6), without
a cleanup signal, before SpringBoard finishes migration. The earlier saved
reply's contents and the reason it was already occupied remain unknown.
Worker attribution comes from process argv and RPC logs; no live mapped-image
authentication or Apple stack was captured for that worker.

**No clear:** SpringBoard never reaches `thread_policy_get` on this provider;
`threadpolicy` stays open, with its flavor, get_default, return value, caller and
continuation unmeasured. Result 14 is an allowed interrupted-wait answer, not a
new semaphore-result error. Kernel owns the saved-reply state investigation;
display measures the continuation after a frozen provider handoff.

Tree placement: insert `savedreply` immediately ahead of `threadpolicy` on the
goal path, retaining both as open. As with the tree's inferred dependency links,
this marks the prerequisite for the next measurement, not a claim that the
cleared SQLite stage ran before the collision on this attempt. The run ended
before migration completed; no earlier cleared gate is reopened by this record.

Evidence: `.cache/evidence/display-springboard-threadpolicy-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `7bdf30f1`.
Day: 5 cleared / 6 new, net +1 (new minus cleared). Totals: 103 new / 91 cleared /
12 remaining. This run clears nothing. All four GUI acceptance checks remain
false; no SpringBoard-owned commit, post-icon frame or input response is established.

The earlier same-day decisions below are retained as history.



**Addendum: cleared, `sqlitemincore`.** Original SpringBoard passes all seven
SQLite tokenizer `mincore` checks, each returning 0 for length 8, and executes
VM 0x13080d past the last pointer validation. It continues through icon-label
caching, keyboard prewarming and Dashboard initialization. Sampled errno 2 is
stale after successful returns, not a failed check.

**New (open): `threadpolicy`.** SpringBoard's main-thread `thread_policy_get`
request reaches darlingserver's unsafe stub, and the server aborts with SIGABRT
(raw wait status 134 / decoded -6) without a cleanup signal. The policy flavor,
target thread and exact Apple caller were not captured. This is distinct from
the cleared `thread_info` flavor-5 abort. Kernel owns truthful policy handling;
display measures the continuation. The goal now follows `threadpolicy`.

Evidence: `.cache/evidence/display-springboard-mincore-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `3711ecfd`.
Day: 5 cleared / 5 new, net 0 (new minus cleared). Totals: 102 new / 91 cleared /
11 remaining. All four GUI acceptance checks remain false; no post-icon frame
or input response is established by this run.

The earlier same-day decisions below are retained as history.


**Addendum: cleared, `threadinfo`.** Original SpringBoard requests `thread_info`
flavor 5 (THREAD_EXTENDED_INFO). The live diagnostic selects the frozen server's
KERN_NOT_SUPPORTED (46) branch; the client return register and MIG result body were
not captured. Darlingserver stays alive, and SpringBoard continues through
bulletin-board startup, Control Center and icon setup. This clears the server-abort
blocker; extended thread accounting remains unsupported.

**New (open): `sqlitemincore`.** SpringBoard takes SIGILL at the original libsqlite3
`fts3TokenizerFunc+0x55f` ud2 while InternationalTextSearch registers its ICU tokenizer
for AppPredictionClient. The retained decompile identifies mincore validation of the
nonnull module pointer and callbacks, length 8. The exact failing call, arguments
and errno were not captured; no alignment, mapping or backend cause is assigned.
Kernel investigates mincore; display measures. The goal now follows `sqlitemincore`.

Evidence: `.cache/evidence/display-springboard-threadinfo-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `f55d5bc5`.
Day: 4 cleared / 4 new, net 0 (new minus cleared). Totals: 101 new / 90 cleared /
11 remaining. All four GUI acceptance checks remain false.

The earlier same-day decisions below are retained as history.

**Addendum: cleared, `kqenomem`.** Kernel `1bb7b411` removes the adapter's fixed
64 named-workloop limit (provider `69a39b5b`). Original SpringBoard continues past
CoreAudio's sustained libdispatch errno-12 retry and reaches bulletin-board startup.
Named-workloop occupancy was not measured; the clear rests on original-process
continuation, not a measured count above 64 or proof that every kevent succeeded.

**New (open): `threadinfo`.** A `thread_info` request from SpringBoard's main thread
hits darlingserver's "Unimplemented flavor" stub and the server aborts (SIGABRT).
The numeric flavor, target and exact Apple caller at the abort are not captured.
Kernel owns this blocker; the goal now follows `threadinfo`.

**Not counted:** CoreAudio's missing `com.apple.audio.audiohald` system object is
logged and retried in the background, without a demonstrated stop. Lsd store
replacement POSIX 13 remains unchanged and uncounted.

Evidence: `.cache/evidence/display-springboard-workloop-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `9b2b3232`.
Day: 3 cleared / 3 new, net 0 (new minus cleared). Totals: 100 new / 89 cleared /
11 remaining. All four GUI acceptance checks remain false.

The earlier same-day decisions below are retained as history.


**Addendum: cleared, `sysstatus`.** Original systemstatusd now runs in display's graph.
SystemStatus logs "Server launched, resending data if necessary", and SpringBoard
completes application loading. The old sampled resend wait no longer occurs; an exact
matched SystemStatus protocol reply was not captured. The systemstatusd spawn error 45
(App watch ports, then Darwin role 2) was a narrowing inside this node, fixed by kernel
`6533c7d5` and `821532d0`, not a separate obstacle.

**New (open): `kqenomem`.** SpringBoard's main thread loops on libdispatch's ENOMEM
retry (`_dispatch_kq_poll`, errno 12) under CoreAudio's
`HALC_ShellPlugIn::ConnectToServer`, after "there is no system object". Display measured
54 matching samples over 524 seconds. Kernel owns the next investigation; display
measures. The kevent variant and request are not captured, and the missing audio system
object is context rather than an established cause. The goal now follows `kqenomem`.

**Not counted:** lsd's later store replacement fails with POSIX 13 (stores root:root),
a delay not shown to stop progress. The stable-root fix `2689f79c` removed the
WrongSimulatorHash reseed; it does not repair store ownership.

Evidence: `.cache/evidence/display-springboard-systemstatus-20261108-r1/report.md`
and `docs/native-display-progress.md` Status at `f4eb82e0`.
Day: 2 cleared / 2 new, net 0 (new minus cleared). Totals: 99 new / 88 cleared /
11 remaining. All four GUI acceptance checks remain false.

The initial same-day decision below is retained as history.

Coordinator-decided reconciliation from the tracefs-isolation report and display Status at `57a26b1f`.

**Cleared: `sbnilcrash`, SpringBoard's nil removal in `_loadApplications:remove:`.**
SpringBoard accepts 161 application records, including its own; the non-null self record
is joined to method entry and the caller return. This clears the nil-removal stop.
The 161 count is accepted application records, not a sampled raw enumerator batch size.

**New (open): `sysstatus`, SpringBoard waits for a synchronous SystemStatus reply.**
After lookup of `com.apple.systemstatus.publisher` fails with error 3, SpringBoard waits
in `_internalQueue_resendDataIfNecessary`, with no observed return in 32 matching samples
over 310.004 seconds. No systemstatusd job is staged. Bootstrap owns staging after resolving
the original job's variant and feature conditions; display owns measurement. This is a
pending reply, not a proved permanent deadlock. The goal node now follows `sysstatus`.

**Not counted:** lsd registration failure (-43) caused by display's own tracefs mount is
a composition artifact; kernel follow-up concerns unsupported mount rows. Display's stale
Applications bind is a staging defect fixed by `c090a65c`. Lsd store replacement EACCES
and WrongSimulatorHash reseeding cause delays but are not shown to stop this progress.
These remain notes on the relevant tree nodes, with no new obstacles or clears.

Evidence: `.cache/evidence/display-springboard-tracefs-isolation-20261108-r1/report.md`,
with `attempt2-application-records.json`, `attempt2-springboard-events.json`,
`attempt2-after-applications-stack.json`, `attempt2-publisher-wait-samples.json`,
`systemstatus-original-jobs.json` and `systemstatus-staged-search.json` in that directory.
The applied display status is in `docs/native-display-progress.md` at `57a26b1f`.

Day: 1 cleared / 1 new, net 0 (new minus cleared). Totals: 98 new / 87 cleared /
11 remaining. All four GUI acceptance checks remain false.

## 2026-11-07: 4 cleared, 3 new (97 new / 86 cleared / 11 remaining)

**Addendum: cleared, `installcs`.** Original containermanagerd accepts installd's class-1/class-14
bundle-container queries, returning count 0 and error null; there are zero NOT_CODESIGNED lines.
Evidence: `.cache/evidence/display-springboard-installd-identity-20261107-r1/report.md`. SpringBoard still enumerates zero apps and
crashes passing nil to `-[NSMutableSet removeObject:]` in `_loadApplications:remove:`. This is the
existing open `sbnilcrash` obstacle, with installd's identity rejection excluded as its cause; no new
obstacle is counted. Installd's staging sandbox-extension ENOSYS 78 and lsd's later POSIX 13 save
are not shown to stop anything and are not counted. The day becomes 4 cleared / 3 new, net -1;
totals are 97 new / 86 cleared / 11 remaining. All four GUI acceptance checks remain false.

**Addendum (after `c97015e8`): cleared again, `iosurf`.** Display's R7 run on the v92 server (`025969c6`, provider
`179b5813`) passes the earlier ~88-minute abort, reaches DataMigrationCompleted at 20:06:18 UTC, and the complete
17.95 GB server log has zero V90 diagnostics. The reopening counted new today is cleared the same day. Evidence:
`.cache/evidence/display-springboard-v92-20261107-r1/report.md`. Row corrected from 2/3 to 3/3.

Coordinator-decided review through `97889f49`, recorded by OpenAI gpt-6.1-sol. All four GUI acceptance checks remain false.

**Cleared: original lsd's store replacement reports "file doesn't exist" (Cocoa 4 / POSIX 2) (`storeenoent`).** Narrowed on 11-06 to TransferExtendedAttributes (`40366da`) and our libsystem_kernel listxattr passing the untranslated path (`332a9da4`); kernel `a448b2d9` fixes it, and bootstrap `054832d6` measures the missing-file error gone. Evidence: `.cache/evidence/bootstrap-lsd-store-save-listxattr-20261107-r1/report.md`.

**New and cleared the same day: original lsd's store replacement fails with EINVAL (Cocoa 512 / POSIX 22), with security and creation-date properties unset (`storeeinval`).** Opened by bootstrap `054832d6`. Kernel `0dabdafb` implements setattrlist per XNU vnode_setattr: unsupported security returns ENOTSUP; birth time is accepted unstored. Bootstrap `ff58cdd9` measures both stores and _LSSessionSave succeeding, and a restarted lsd reuses them. Evidence: `.cache/evidence/bootstrap-lsd-store-save-setattrlist-20261107-r1/report.md`.

**New (open): original installd's bundle-container queries are rejected with NOT_CODESIGNED while SpringBoard enumerates zero apps (`installcs`, display `27063e2a`).** Bootstrap `9bc261b5` identifies a null CS_OPS_IDENTITY: the 10-26 identity fix covered lsd only. Kernel fix `97889f49` is committed but untested on the original workload, so no clear is counted. This is a distinct original process from the 10-25 lsd NOT_CODESIGNED count. Evidence: `.cache/evidence/display-springboard-saved-store-20261107-r4/report.md`, `.cache/evidence/bootstrap-installd-notcodesigned-20261107-r1/report.md`.

**Reopened, counted new (open): darlingserver's semaphore THREAD_WAITING (-1) panic in original launchd_sim (`iosurf`).** Display `27063e2a` measures the panic recurring on the converged server after the 11-06 clear rested on one v91 run. Kernel `025969c6` finds that scheduler entry cleared TH_WAIT and supplies v92, untested on the original workload. The 11-06 row and historical clear are retained; the HTML reopens the existing `iosurf` node and keeps its history text. Evidence: `.cache/evidence/display-springboard-saved-store-20261107-r4/report.md`.

**Not counted: lsd's later log errors.** InstallJournal Cocoa 260, FileCoordination 3 and staging 1000000 are not shown to block progress.

**Not counted: display's lsd ENOSYS (`e0fa31bd`) and permission denied (`0499984f`).** These are provider/launcher composition gaps for obstacles already cleared in bootstrap.

**Not counted: provider divergence and the converged provider (`2421ae7d`), or display client deltas (`f8f2244e`).** These are engineering work, not new measured obstacles or clears.

**Not counted: display round-3 worker timeout/SIGTERM.** This is a measurement limit.

## 2026-11-06: 2 cleared, 2 new (94 new / 82 cleared / 12 remaining)

Coordinator-decided review through `150cb62`, recorded by OpenAI gpt-6.1-sol. All four GUI acceptance checks remain false.

**Cleared: original lsd's store replacement denied with permission denied (13) (`groups45`).** Giving the device data tree the Simulator user's ownership (1000:1000, as CoreSimulator does) clears the write-access check (`c6f72f3`). The earlier `fd5efb5` setgroups([1000]) change did not change the failure (`bb7ded9`); `f2b5f70` decompilation showed `_URLReplaceObject` calls accessx_np(_WRITE_OK) before rename. Evidence: `.cache/evidence/bootstrap-lsd-store-ownership-20261106-r2/report.md`.

**Cleared: darlingserver's semaphore wait-result panic that aborted original SpringBoard before its migration reply (`iosurf`).** `8ac4f0b` narrowed the panic to raw -1 THREAD_WAITING at the blocking handoff, with original launchd_sim waiter 423/441. The kernel's v91 wait-gate server (`94a2cac`) fixes it; display `affa133` measures no panic in 28.3 GB of server log and original SpringBoard reaching DataMigrationCompleted after 81.6 minutes. Evidence: `.cache/evidence/display-r7-wait-gate-v91-20261106-r1/report.md`.

**New (open): original lsd's store replacement reports "file doesn't exist" (Cocoa 4 / POSIX 2) although both files exist (`storeenoent`, `c6f72f3`).** Evidence: `.cache/evidence/bootstrap-lsd-store-ownership-20261106-r2/report.md`. Same-day narrowings are not additional blockers: `200c1e8` and `c55deea` find no failing filesystem call; `8f68326` locates the synthesized error at a file-type check at 0x24802/0x2481f; `150cb62` shows the syscalls report types correctly.

**Not counted: original launchd_sim's THREAD_WAITING (`8ac4f0b`).** This narrows the already-counted 2026-11-03 semaphore panic; it is not a new obstacle.

**Not counted: the supplementary-groups explanation (`bb7ded9`).** The refuted explanation was dropped from the Blocker line, but the process, call and permission-denied symptom were unchanged.

**New (open): original SpringBoard crashes on an empty application library (`applib`, recorded after `8296a94`).** Display round 2 (60-minute follow-up) shows the "Loading application library..." stop of `affa133` was a slow wait on lsd's seeding (not counted). After lsd's second seeding and failed store save, SpringBoard's LSEnumerator returns zero apps, its own application proxy is invalid, it initializes ApplicationLibrary and throws `-[__NSSetM removeObject:]: object cannot be nil` in `_loadApplications:remove:` at 16:06:19 UTC. Likely downstream of `storeenoent`, but a distinct original process and symptom. Evidence: `.cache/evidence/display-springboard-applibrary-20261106-r2/report.md`. Row corrected from 2/1 to 2/2.

**Not counted: measurement failures.** `47187b1` ended at host shutdown; the live part of `f2b5f70` timed out starting lsd under load; `4e7507a` ended at an outside SIGTERM during a concurrent suite. These failed measurements establish no new blocker or clear.

**Not counted: test fixture clock fix (`23419fb`).** The 59 suite failures after a reboot with uptime below 1000 seconds were a test-fixture problem, not a runtime blocker.

## 2026-11-05: 0 cleared, 0 new (92 new / 80 cleared / 12 remaining)

Review by Claude Opus 5.5 (coordinator, at the user's request) over commits `a4dff0a`..`3be49f2`, local date 2026-11-05. Owner work by OpenAI gpt-6.1-sol and Z.ai glm-5.3-flash. All four GUI acceptance checks remain false.

**Not counted: original lsd's startup system-container wait (`51f40a3`, narrowed by `615a807`).** It replaced the open group-lookup Blocker at 11:25 local. Bootstrap `9814292` showed launchd_sim spawning original containermanagerd_system, which answered lsd's class-12 query after 75 s, after the earlier captures' deadlines. Nothing was repaired; the earlier runs stopped watching too soon. Under the counting rule an observer limit is not an obstacle, so it is neither new nor cleared. Evidence: `.cache/evidence/bootstrap-containermanagerd-fate-20261105-r1/report.md`.

**Not counted: lsd's class-10 user-container query with no reply (`9814292`).** Bootstrap `dd0c470` gave it 535 s: original user-domain containermanagerd answers after 80 s. Same reason: a slow reply cut by the capture window, with no repair. Evidence: `.cache/evidence/bootstrap-lsd-class10-receiver-20261105-r1/report.md`.

**Not counted: unfinished seeding at the window end (`dd0c470`).** This was a measurement limit. Bootstrap `3be49f2` ran 30 minutes: lsd finishes seeding in 978 s and posts LSNotificationDatabaseSeedingComplete.

**Not counted (still open, counted 2026-11-04): store replacement fails with permission denied 13 (`3be49f2`).** This is the 2026-11-04 group-lookup obstacle, now reached naturally after full seeding. The coordinator traces the unknown group list to `native/bootstrap_numeric_exec.c`, which sets UID/GID without setgroups. A fix is in flight.

Also not counted: the launchd port-table reader, trap fixtures, owner-restoration qualifications and endpoint-state decoding (`a4dff0a`..`99ea36c`, `a47154e`, `3f4a1c2`), which were preparation for the startup-wait artifact. The kernel original-workload harness (`dfd4e3d`, `13c2ff9`) made four attempts, none reaching SpringBoard. Hook repair `1b02dd2`. Performance note, uncounted: each containermanagerd query takes 71-92 s, and lsd makes 1,094 during seeding.

## 2026-11-04: 1 cleared, 1 new (92 new / 80 cleared / 12 remaining)

Review by Claude Opus 5.5 over commits dated 2026-11-04 (`9f115f4`..`7630520`).

**Cleared: original lsd's store replacement stopping at access_extended Function not implemented (78).** It was counted new on 2026-11-03 (late, below). The kernel's access_extended v88 provider answers the call. Bootstrap `3618989` measures original lsd reaching syscall 284 with raw 0.

**New (open): original lsd's access_extended returns per-entry 45 because its supplementary-group lookup returns -45, so both store replacements fail with permission denied 13 (`3618989`).** Evidence: the 2026-11-04 section of docs/bootstrap-progress.md, "Original lsd reaches access checks but cannot obtain groups".

Not counted: semaphore reproducer and historical-race preparation (`1aab6f6`, `666a0ec`, `efa7957`, `a2e98a4`, `d875d79`), GETGROUPS capture qualification (`ae25771`, `6feeb20`, `f092a75`, `0f647f6`, `3f75557`, `7dd1cef`), preservation checkpoints and provider-tier records.

## 2026-11-03 addendum: late-day results after `01123ba` (row corrected from 3/4 to 5/6)

The 2026-11-03 review ran at 08:46 and counted through `01123ba`. Commits later that day are counted here, on their own date. The CSV row changes from `3,4,...,89,77,12` to `5,6,...,91,79,12`.

**Cleared: original lsd's store replacement stopping at getattrlist unsupported 45** (new earlier the same day). Bootstrap `aff8d25` measures it passing getattrlist and stopping at the next operation.

**New, cleared 2026-11-04: original lsd's store replacement fails when access_extended returns 78 (`aff8d25`).**

**Cleared: original SpringBoard's DataMigrationCheckIn wait on backboardd** (new earlier the same day). Display `6f51f33` passes the migration check-in gate after bootstrap staged original installd (`aff8d25`). `d71e812`'s installd lookup-3 explanation was a narrower diagnosis and is not counted separately.

**New (open): original backboardd presents no fresh IOSurface while SpringBoard commits (`6f51f33`); narrowed by `7fca608` to SpringBoard aborting before its migration reply when darlingserver panics in semaphore_convert_wait_result.** The narrowing is not counted separately. Evidence: `.cache/evidence/display-render-present-20261103-r7/report.md`.

## 2026-11-03: 3 cleared, 4 new (89 new / 77 cleared / 12 remaining)

Daily review by Claude Opus 5.5 over commits `8f14372`..`01123ba` (local date 2026-11-03). Owner work by OpenAI gpt-6.1-sol; coordinator notes by Claude Fable 5.1. All four GUI acceptance checks remain false.

**Cleared: SpringBoard's LaunchServices store connection (mapdb error 4097, dead store port).** Found 2026-11-02 (below). Display R1 (`8f14372`) narrowed it: original lsd's 652-byte store reply carried MACH_PORT_DEAD where the store memory right belonged. Kernel R4 (`57bc0fa`) supplied the anonymous COPY memory entry (v85). Display R2 (`0aac1f1`) measured original SpringBoard receiving the right and mapping a 3,768,320-byte store with return 0 and a non-null completion. Evidence: `.cache/evidence/display-mapdb-store-mapped-20261103-r2/report.md`.

**New: original SpringBoard's application enumeration returns zero apps because original lsd's catalog is empty.** Display R2 (`0aac1f1`) recorded it after the store mapped. Display R3 (`0d3ee73`) narrowed it to MICreateCFBundleEnforcingInfoPlistSize rejecting every Applications Info.plist as not a regular file (overlay symlink, mode 0120777); that narrowing is not a second count. Evidence: `.cache/evidence/display-mapdb-store-mapped-20261103-r2/report.md`, `.cache/evidence/display-catalog-populated-20261103-r3/report.md`.

**New and cleared the same day: original lsd's first getattrlistbulk on a catalog directory fails with unsupported error 45.** Bootstrap R12 (`ecd7f9f`) fixed the Applications ENOTDIR open in the overlay and measured getattrlistbulk failing at entry 0 with zero application records. Kernel R5 (`73f2752`) implemented the scanner's exact attribute tuple (v86). Display R3 (`0d3ee73`) measured original lsd scanning CoreServices 16, Frameworks 28, PrivateFrameworks 126 and ExtensionKit 172 with v86. Evidence: `.cache/evidence/bootstrap-applications-scan-20261103-r12/report.md`, `.cache/evidence/display-catalog-populated-20261103-r3/report.md`.

**Cleared: the empty catalog (symlinked Info.plist rejection).** Bootstrap R13 (`7df0e49`) replaced per-file symlinks with a read-only directory view (Info.plist mode 0100664). Original lsd registers com.apple.MobileSMS, scans 158 Applications and reports numApplications 174. Display R4 (`01123ba`) measured the same 174 apps and original SpringBoard mapping the populated 7,278,592-byte store. Evidence: `.cache/evidence/bootstrap-applications-regular-files-20261103-r13/report.md`, `.cache/evidence/display-springboard-enumeration-20261103-r4/report.md`.

**New (open): original lsd's atomic LaunchServices store replacement stops when getattrlist on the existing store returns unsupported error 45.** Bootstrap R13 (`7df0e49`) traced getattrlist(options 0x25, capacity 1310) returning -45 before renamex_np. Kernel R6 (`3e1bdff`) passes a component probe with frozen v87, but no original lsd has run on it yet, so it stays open. Evidence: `.cache/evidence/bootstrap-applications-regular-files-20261103-r13/report.md`.

**New (open, current stop): original SpringBoard's DataMigrationCheckIn call to backboardd waits for a synchronous reply.** Display R4 (`01123ba`): after mapping the populated store, SpringBoard's shell initialization sends checkInAfterDataMigration to backboardd's com.apple.backboard.system-app-server and waits more than 600 s in recvmsg; backboardd is in DMPerformMigrationIfNeeded talking to com.apple.datamigrator. No CA commit in 623.757 s. Display R5 is in flight. Evidence: `.cache/evidence/display-springboard-enumeration-20261103-r4/report.md`.

Not counted: the dead-port narrowing (`8f14372`), the Info.plist narrowing of zero apps (`0d3ee73`), the Applications ENOTDIR overlay fix (no Blocker line of its own), kernel component probes and provider freezes v85/v86/v87 (`57bc0fa`, `73f2752`, `3e1bdff`), PORTING component-row changes, and the stale kernel Blocker line (cfprefsd getcwd, cleared 2026-11-02).

## 2026-11-02: 4 cleared, 5 new (85 new / 74 cleared / 11 remaining)

Daily review by Claude Opus 5.5 over commits dated 2026-11-02, `2660117`..`8891576`. The user-named range `461da65..HEAD` is extended back to midnight so that `caf3e00` and `3b79b44`, also dated 2026-11-02, are counted on their own date. The 2026-11-01 evening display moves (`2be7e12` zero main-screen geometry, `d3d3017` launchd_sim push_reply abort) were never counted, and the 2026-11-01 row is frozen. So the clear of those blockers by `caf3e00` is not counted either.

**New: original SpringBoard's LaunchServices connection to com.apple.lsd.mapdb fails with error 4097 and enumerates zero apps.** Display R32 (`caf3e00`) measured it once backboardd started with a 1170x2532 display. Cleared 2026-11-03 (above). Evidence: `.cache/evidence/display-iosurface-padding-installed-20261101-r32/report.md`.

**New and cleared: original user-cfprefsd never answers lsd's preferences read because its getcwd loops.** Bootstrap `3b79b44` narrowed lsd's 380 s main-thread receive (recorded 2026-11-01, never counted) to a 397 s wait on cfprefsd for AppleLanguages. Bootstrap `ba837d4` showed cfprefsd enters the handler and loops in __CFGetCurrentDirectory. Kernel `e551194` found the cause: our shim returned device 3 from fstat but 85 from fstatat64. Counted once, at the first line that named cfprefsd's failing call. Kernel `f7f60da` froze the coherent stat-family provider. Bootstrap `297d977` measured cfprefsd replying and lsd consuming the 1,284-byte preferences body in 2.696 s. Evidence: `.cache/evidence/bootstrap-cfprefsd-handler-measured-20261102-r1/report.md`, `.cache/evidence/native-kernel-cfprefsd-getcwd-20261102-r1/report.md`, `.cache/evidence/bootstrap-stat-family-receiving-20261102-r2/report.md`.

**New and cleared: original lsd returns -43 from _LSFindOrRegisterBundleNode for MobileCoreTypes.bundle.** Found by bootstrap `297d977`. Bootstrap R3 (`c24ae84`) traced statx EACCES on the host analysis FUSE mount inside lsd's private namespace (volume URL lookup, Cocoa 4, converted to -43). A read-only cover there let the volume-ID and volume-URL lookups succeed. Evidence: `.cache/evidence/bootstrap-lsd-bundle-node-20261102-r3/report.md`.

**New and cleared: original lsd returns -10817 because its Sandbox file-read-data check gets raw -78.** Found by `c24ae84`. Bootstrap R4 (`5d1037a`) traced sandbox_check_by_audit_token reaching our dserver_rpc_sandbox, which only answered two operations. Kernel R3 (`008cb76`) added file-read-data for unconfined tasks (v84). Bootstrap R5 (`c9b1188`) measured Sandbox 0 and a non-null bundle. Evidence: `.cache/evidence/bootstrap-lsd-registration-stage-20261102-r4/report.md`, `.cache/evidence/bootstrap-sandbox-v84-receiving-20261102-r5/report.md`.

**New and cleared: original lsd's bundle registration stalls in diagnostic log streaming.** Found by `c9b1188` (wait in _xpc_look_up_endpoint for the diagnosticd pipe). Bootstrap `edbcdc1` and `48c3f7a` showed that the lookup itself answers in 0.34 s and 96.9% of lsd's time goes to streaming every log line. Bootstrap R8 (`e6982c9`) dropped our OS_ACTIVITY_DT_MODE. That run was **the first completed lsd bundle registration in the project**: MobileCoreTypes.bundle returned 0 in 491 s, and lsd activated com.apple.lsd.mapdb. Bootstrap R9 (`808a45e`) staged original diagnosticd (240 s). Bootstrap R10 (`90532e8`) let diagnosticd write its own filter, after which registration took 8.76 s with 0/2 streaming samples. Counted cleared at `90532e8`. Evidence: `.cache/evidence/bootstrap-diagnostic-mode-removal-20261102-r8/report.md`, `.cache/evidence/bootstrap-diagnosticd-filter-20261102-r10/report.md`.

Not counted: the narrowings `3b79b44`, `ba837d4`, `e551194`, `edbcdc1` and `48c3f7a`; the ManagedSettings.framework ENOENT (`e6982c9`/`90532e8`), which decompilation in `8891576` showed lsd tolerates; and bootstrap `8891576`'s SpringBoard "no main CADisplay", a staging artifact of a composition without backboardd, already passed on the display owner. Also not counted: kernel component gates and provider freezes (`f7f60da`, `008cb76`), static research briefs, and the old open nodes `lslock` and `fileids`, which these runs may have passed but which no Blocker line moved off (left for a reconciliation decision).

Fixed-scope preservation reconciliation, 2026-11-01 R10: exact boundary `2013c2ec0beb366933d45e12b31bf0b206736c7d`; baseline metrics `1a86415d4392523f29293994cd9967fda5a03967` (R60 r9). Newly include auxiliary R42 `175f2a9`, display R29 `23bcb17`, kernel R61 `342dfd8` and bootstrap R13 `2013c2e`, using their committed progress notes, PORTING rows and internal reports. Later commits and in-flight work are excluded. Offline file-only reconciliation; commit pending root.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 remains 0 cleared / 0 new; GUI acceptance remains 0/4. CSV bytes are unchanged. These checkpoints supply no new counted obstacle or clear. All107 hover cards, inferred/stale/duplicate markings and the `r8panic` duplicate edge to `sem` remain. Whether October26's semaphore recurrence reopens the bounded v80 clear is recorded, not decided; the historical clear remains counted.

## User-requested outage checkpoints: preservation is not integration

The user explicitly requested committing during the Expansion outage. [commits.json](../../.cache/evidence/coordinator-user-checkpoints-20261101-r1/commits.json) and [result.json](../../.cache/evidence/coordinator-user-checkpoints-20261101-r1/result.json) record four code commits using per-command `git -c core.hooksPath=/dev/null commit` after staged syntax checks:14 Python blobs pass syntax (R42:2, R29:5, R61:4, R13:3). Permanent hook configuration remains `.githooks`; R60 metrics used the ordinary documentation-only hook. Ordinary integration and the full suite remain incomplete. Historical focused/strict receipts are separate scopes, not fresh integration. No new original, provider/cache operation or storage recovery accompanied these commits. The cache move to DATA is tentative and unexecuted. No such operation is performed by this reconciliation.

## Auxiliary R42: independent held-descriptor consumer candidate, release closed

[Report](../../.cache/evidence/native-target-identity-consumer-20261101-r42/report.json) retains one installed host launchd182/birth1342304 diagnostic on unchanged fp28p/AUX48/snapshot764cbe71. Independent consumer and producer hold exact map_files descriptors through checks: inode30934196, fstat device0:176/mount2117, target VMA/mount device0:160; full installed host-image digest `cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9`. This is not an Apple Simulator image pin. Helper fd closes before parent consumption; its receipt is context, not a held accepting descriptor. The candidate validates the relation but production acceptance, authentication, executed ABI, semantic continuation and acknowledgements remain absent. Original-release guard and legacy held_child_backing are unchanged and closed.

Real target-only distinct-mount mismatch, ambiguity/fallback, unmap/remap/copy-up, exec/birth and namespace-change controls remain incomplete. Host map_files EPERM is distinct from owner positives; forged lifetime input is supplemental. Host10/owner10 final checks, earlier failed unlinked-fixture generation and nine premeasurement source matches remain historical. Shutdown ESRCH leads to outer exit1 and scoped rollback/recovery; providers/trees/quiet/untraced match, final owner stopped/PID0/exit137, **raw mount equality remains FALSE**. Fresh/recovered raw tables and R41's failed equality are not relabeled; atime exclusion, irreversible ctime and forced-shutdown limits persist. No accepting production branch or original job release is claimed.

## Kernel R61: qualified source preparation, no fresh input or original request

[Report](../../.cache/evidence/kernel-pending-mach-request-20261101-r61/report.md) records public/explicit RPC ABI separation, bounded24-byte SEND-only header capture, distinct sizes, caller/backing/site checks and matched return sites. Two historical exact strict53/zero-skip qualifications (198.246s,155.953s) are source preparation, separate from R60 strict49 and staged56. One controller attempt pm61 on unchanged R54/mfp54 starts after disk floor3017.7GiB then fails external I/O. No actual-input pin, attachment, Apple execution, original caller/header, public return or migration result is evidenced. Expected e27aaecf DMG digest is inherited, not fresh. Owner stop0/15.196s and Docker configuration comparison do not verify provider/prefix/account readback on the failed disk. Controller93687 remains recorded D/filename_create with pending SIGTERM and unknown exit; wrapper exit143 is separate. No replay or backend repair follows.

R60 retains three attempts/two360s zero-hit bounds, pending receive/static raw-frame join versus missing independent live kernel authentication, and stopped RAX-512 is not a backend return. Its pre-original raw APFS mount exit22/invalid superblock from the suffix-less held descriptor remains failed history; later identity-checked held-input.dmg success does not erase it. R58's startup207b versus expectede27aaecf digest discrepancy is unresolved by later matches; R59's measured-versus-final-source provenance distinction remains intact. Ordinary catalog, recovery/migration predicate, entitlement and request execution remain unmeasured, with no false predicate or backend cause inferred.

## Display R29: successful update transport, immutable empty geometry

[Report](../../.cache/evidence/display-earlier-storage-publication-20261101-r29/report.md) retains original SpringBoard3202/birth1354467,29 events/43 live authenticated sites. Constructor storage140203728584832, update, immutable destination132665065881728, returned CADisplay105553162420736 and FrontBoard configuration105553134190832 join. Server24583/display1/source0 sends request0x9d28 with36bytes/options3; transport returns0 and complex reply0x9d8c has size488. Update leaves modes empty/rectangle zero/flag8; immutable-copy preserves zero geometry, flag0x28 and the same failing width/assertion configuration. **Executed reply validation/application is unmeasured**; no layout rejection, provider cause or geometry repair is inferred. Natural exit signal is unclaimed.

Historical exact138/138 zero-skip qualification, pre-original short-socket hello_status0/inhibitor and peer NSpid join, positive lsd store/error0 and UI import0 remain separate from integration. Automatic and independent restoration/687assets pass, while cleanup_deadline_missed, three managed removals exit1, pre-cleanup observer refusal, atime/ctime deltas and cold-export I/O remain limits. Export worker98724 may remain pending I/O, not an Apple process. R28's earlier getter-only capture, disconnected power socket, later accepted restoration and historical red full-suite limits remain; later R29 connection does not authenticate R28's earlier startup or resolve its suite.

## Bootstrap R13: one call-entry hit, return and receive peer unknown

[Report](../../.cache/evidence/bootstrap-post-canonical-registration-20261030-r13/continuation-20261101/report.md) retains setup run1 with no original and reversed refused staging; run2 is the single original lsd521/birth1231310 (inner0/884.9s, outer1/985.4s). One hit at CoreServices0xabfdb enters _LSFindOrRegisterBundleNode near+174s/flags0x11000001; the nested frame-matched bundle-copy call0x15939d stays unobserved for306s. Bounded480.1s/error-null/live-detach/TracerPid0 is **completed:false**. Scalar -length191 at0x13264/0x132a3, C string only0x132c0 and116 strict checks correct the prior observer ABI, but the fixed ABI site is unexercised live. No path-probe/sandbox/registration result follows.

A receive-only mach_msg_overwrite waits about380s; its only return0x10004005/MACH_RCV_INTERRUPTED is during shutdown. Call return, receive port/peer and whether the wait is inside the call are unknown; no reused-prefix cause is assigned. Automatic transient-membership refusal then final-settled0/41.4s do not replace absent independent provider/account/asset/inventory/mount/protected-FUSE/bridge/retirement closing checks. Fresh original pins were written but not re-read under the storage hold. The consumed single-original Claude exception grants no unchanged retry.

## Storage and frozen-suite status: incomplete environmental failure

[Host audit](../../.cache/evidence/coordinator-cache-io-recovery-20261101-r1/report.md) retains raw failure: Btrfs write_all_supers:4174 errno=-5 IO failure, `forced readonly`, skipped aborted transaction; UAS resets/180s Read(16)/Write(16) timeouts and Not Ready/becoming ready. Mount73/Expansion and canonical bind636 share source/dev0:58, superblock ro despite per-mount rw; disk free space is not readiness. Device/power/cable/bridge/media cause remains unresolved. [R2 metadata assessment](../../.cache/evidence/coordinator-storage-resume-assessment-20261101-r2/report.md) records stopped owners while D-state consumers/FUSE references/outstanding I/O remain; this is not cache recovery or independent owner restoration. No repair, remount, disconnect or cache move is claimed.

[Exact frozen discovery report](../../.cache/evidence/coordinator-frozen-full-suite-20261101-r1/report.md) supersedes r9's then-running status: one attempt at8728f9e/tree38809939 is **INCOMPLETE environmental failure; no pass**. Partial291 dots/15 skips/1 error/0 failures (307 markers) are not final testsRun or subcase counts. Final exit/elapsed/traceback/skip identities and post-run source/helper readback are unknown; PID39079 D/filename_create has signals pending, not a completed exit. Attribution of the error to the departed worker remains unproved. Historical R28 red failures remain unresolved; neither historical focused/strict passes nor14 staged syntax checks repair this failed frozen-suite status.

Next question: after storage readiness and independent owner-state readbacks are actually established, can a fresh qualified capture identify the pending original Mach caller/request and R13 call return/receive port/peer, while the distinct R29 reply-validation and R42 target-only controls remain queued? Independently, does October26's semaphore recurrence reopen v80? That count decision remains pending.

Reconciliation, internal source pins, offline structure/arithmetic/preservation checks and exact five owned SHA-256 hashes: `.cache/evidence/coordinator-blockers-after-preservation-20261101-r10/`. Commit pending root. No tests, containers, external/cache-large reads, storage/source/Git/index changes or subagents in this refresh. Prior dated narratives follow unchanged.

## Historical R60 r9 reconciliation at metrics1a86415

Fixed-scope incremental reconciliation, 2026-11-01: baseline metrics `6fd7f2627e17c9f662ab2b76c796c18a6f20f0cf` through auxiliary R41 `5d41ca8558caa610bda90e46d1bcff10f2434b13`; newly include only committed kernel R60 `8728f9e216ec89f0f9aae0f83079bdd55031c473`, its [report](../../.cache/evidence/kernel-migration-catalog-request-20261101-r60/report.md) and [coordinator receipt](../../.cache/evidence/kernel-migration-catalog-request-20261101-r60/coordinator-commit.json). Working R61/R42/R29/R13 and all later commits are excluded. Offline file-only refresh; commit pending root.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 remains 0 cleared / 0 new; GUI acceptance remains 0/4. CSV bytes are unchanged. R60 narrows the existing held ordinary catalog dependency; it adds no counted blocker and clears no backend, Status, receiving, migration or acceptance gate.

## Kernel R60: SpringBoard waits before observed recovery dispatch

Two original SpringBoard lifetimes, PID100/birth1098115 and PID100/birth1167300, reuse mfp54/prefix on unchanged R54 provider snapshot SHA-256 `83d46f4827e1e3f4dee86036922e6bda08a98e88db3f3775db98e4f291022cab`. Each 360-second bound records zero authenticated recovery0xba38a5, DMPerformMigration tail-dispatch0xba38c7 or exception/personality events. Both observers exit0/bounded/error null and detach; immediate same-birth readback is live/S with TracerPid0. Original executable SHA-256 is `e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`; framework SHA-256 is `388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a`. Original launch_sim_spawn returns0/child45 in each run; helper exit1 without a wait result identifies no SpringBoard failure.

The final main-thread boundary is a pending Mach-message backend receive: post-detach samples show Linux syscall47, fd1023 and `__skb_wait_for_more_packets`. The captured raw saved-frame return slot joins statically to sealed installed kernel VM0x79314, `dserver_rpc_explicit_mach_msg_overwrite+0x2e4`; immediate syscall return VM0x6a8dc associates with `dserver_rpc_hooks_receive_message+0x3c`. This installed-image/static raw-frame RPC join is distinct from independent live mapped-kernel authentication: the later live-image hash attempt exits1 after the process is gone. Direct original caller, outgoing request/header and reason for waiting remain missing; later GDB words establish no original framework caller chain. **Stopped RAX-512 is a stopped syscall register, not a public return or backend error.** The observed pending operation establishes no cause or failing backend.

No recovery or migration dispatch is observed within either bound. Plugin scheduling, needs-rebuild predicate, selected endpoint/domain, entitlement result, request execution and original lsd catalog0x50f37 remain unmeasured. An unmeasured predicate is not false. Historical datamigrator argv/environment, shipped dispatch/branch sites, defaultServiceDomain/modifydb and wrapper entitlement remain preparation, supplying no fresh execution result.

Retain the first pre-original APFS failure: attempt1/mc60 gets mount exit22/invalid superblock because the held `/proc/13/fd/3` lacks the `.dmg` suffix selecting decoding. The authored `held-input.dmg` alias points to that same retained descriptor with device/inode checks and occupied-alias refusal; Apple/provider bytes are unchanged. The archived marker is restored byte-for-byte before retry, with no stale PID signalled. Fresh input pins read10597197700 bytes and match SHA-256 `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29` before each subsequent attempt; initial guard exit0/28.317932s. Attempts2/mc60b and3/mc60c mount the held input and run originals. All three attempts restore accepted providers/accounts and stop xsim-native, with independent stopped readbacks and Docker configuration matching entry. Original2/3 outer exits0 in650.257629s/644.580289s do not erase attempt1's inner failure1/mount22.

**Qualification scopes stay separate:** three fresh exact strict suite-v1 runs each pass49 tests with zero failures/errors/skips (123.267475s,159.992541s,109.612894s), including seven real input guard cases and ordinary signal/trap/fault/detach controls. Normal staged56 passes separately with zero failures/errors/skips in182.950s; it is not replacement live qualification or a whole-suite pass. The frozen full suite at `8728f9e` is **running, not a pass** at this refresh; R28's historical red suite remains unresolved. The initial synthetic four-site overflow was corrected before qualification/attachment. mc60b's measured-source2 export remains distinct from final snapshot-enabled qualified3/measured-source3; R58's207b digest discrepancy and R59's measured-versus-final-source limit remain unrepaired.

Next question: can the pending Mach operation's direct original caller and outgoing request/header be captured with independent live mapped-kernel authentication before assigning a repair? Independently, does October26's `sem` recurrence reopen the bounded v80 clear? Record that question without deciding it. The recorded clear, `r8panic` duplicate edge, all107 hover cards and inferred/stale/duplicate markings remain unchanged.

Reconciliation, offline structural/arithmetic/preservation checks and exact five owned SHA-256 hashes: `.cache/evidence/coordinator-blockers-after-kernel60-20261101-r9/`. Commit pending root. Prior dated narratives follow unchanged.

## Historical metrics6fd7f26 reconciliation through auxiliary5d41ca8

Fixed-scope incremental reconciliation, 2026-11-01: baseline metrics `ab50b259b9e43ea7d2e6365ce898d53b677f3288` through display `b869676d71cb5b447e41335a74c7eeb5f430f4f4`, newly including only committed auxiliary R41 `5d41ca8558caa610bda90e46d1bcff10f2434b13` and its report/coordinator receipt. Working R42/R29/R60/R13 and every later technical commit are excluded. Offline file-only reconciliation; commit pending root.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 remains 0 cleared / 0 new; GUI acceptance remains 0/4. CSV bytes are unchanged. Complete diagnostic association narrows a dependency within the existing held auxiliary scope; it adds no blocker and clears no counted obstacle, Status, receiving, backend, semantic or acceptance gate.

## Auxiliary R41: complete target-view association remains diagnostic only

Committed `5d41ca8`, the [R41 report](../../.cache/evidence/native-complete-target-view-20261101-r41/report.json) and [coordinator receipt](../../.cache/evidence/native-complete-target-view-20261101-r41/coordinator-commit.json) retain one installed host launchd174/birth1136016 measurement on unchanged fp28p/AUX48, provider snapshot SHA-256 `764cbe7135508d92b0fd6eb54af0c0685d944724b77f68204e29dbcffb42e06d`. The EOF-corrected helper reads complete6093-byte mountinfo and22206-byte maps matching the parent's held before/after captures. The shared15-second deadline retains14.98seconds; reads have a16MiB ceiling and deadline checks. Producer, independent reopen and held-target-proc/map_files descriptors pin inode30934196/full274232-byte SHA-256 `cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9`. This is the installed **host-launchd hash, not Apple Simulator identity**. fstat device0:185/mount2269 uniquely associates with the target overlay row/device0:182 and exact VMA0x100000000–0x100036000/file0; the mount is absent in the observer view. setns0/errno0 and root adoption succeed. All descriptors close and three tasks detach with tracer0. This measures the previously incomplete capture interface; it supplies no generic device translation or accepting identity.

Authentication and executed ABI remain false. Positive target-only accepted identity, real equal-content different-object/mount mismatch, ambiguity/fallback refusal, unmap/remap/copyup/exec/birth/namespace/deadline controls between producer and consumer, independent accepting consumer and live instruction pins remain incomplete. No client-connection/message-to-selected-SubmitJob-item join, semantic attach, controlled authored job, original Apple Simulator run/load, release or acknowledgement follows. The strict legacy `held_child_backing` route is unchanged and the separate original-release guard stays unconditionally closed.

Initial host8/owner8 pass; bounded-reader host9 first fails a missing test import, retained and fixed before measurement. Final **host9/owner9 pass with zero skips**, qualifying this diagnostic's bounded capture controls. Fresh nine-path premeasurement host/owner hashes match; final owner readback/export matches, with only the progress note following measured source. The separate root **normal staged686, zero failures/errors, 13 context skips, 805.955s** is integration context, not replacement live qualification, identity acceptance or a green whole-suite result. R28's historical red suite and pending full frozen validation remain unresolved.

**Raw mount equality explicitly fails:** normal shutdown leaves untraced mldr survivors, the quiet barrier refuses provider writes and the outer command exits1 despite diagnostic success. Scoped owner stop/restart and hash-pinned backup recovery match providers, protected trees, traced and active state, but full mount comparison is **false**: runtime alias `native-aux-runtime-mount` changes from mount2207/device0:192 to mount2154/device0:180 on recovery. Both raw mount tables are retained; no byte-exact mount restoration or graceful shutdown follows. Atime exclusion, irreversible ctime and all earlier R40/R39/R35/R34/R31 provenance, failure and restoration limits remain historical limits.

Next question: can the measured live exact-VMA/unique target-mount association qualify an independent accepting consumer under every required real positive, mismatch, ambiguity and changed-lifetime control before semantic continuation? Independently, does October26's `sem` recurrence reopen the bounded v80 clear? Record that question without deciding it; the recorded clear, `r8panic` duplicate edge, all107 hover cards and inferred/stale/duplicate markings remain unchanged.

Reconciliation, committed/evidence pins, offline structure/arithmetic/preservation checks and exact five owned hashes: `.cache/evidence/coordinator-blockers-after-aux41-20261101-r8/`. Commit pending root. Prior dated narratives follow unchanged.

## Historical metricsab50b25 reconciliation through displayb869676

Fixed-scope incremental reconciliation, 2026-11-01: committed technical boundary `b869676d71cb5b447e41335a74c7eeb5f430f4f4`, starting from metrics `4d5b857f9614460d3cf407dd5095af0a170816c5` (through auxiliary `a34aa0d`). Include committed display R28 owner note and PORTING row plus its retained continuation evidence. In-flight R41/R60/R13 and all later commits are excluded. Offline file-only reconciliation; no live/container/browser/source/test/index/commit/subagent action.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 stays 0 cleared / 0 new; GUI acceptance stays 0/4. CSV bytes and daily arithmetic remain unchanged. R28 narrows the existing zero-bounds obstacle; it is no new obstacle or counted clear. The October19 passage remains dated, and `displaybounds` remains a duplicate of `bounds` with its inferred investigation-order parent.

## Display R28: getters skip update and consume existing empty storage

Committed `b869676` and the [R28 report](../../.cache/evidence/display-cadisplay-storage-update-20261030-r28/continuation-20261101/report.md) with [measured joins](../../.cache/evidence/display-cadisplay-storage-update-20261030-r28/continuation-20261101/measured-summary.json) authenticate original SpringBoard1549/birth925457, CADisplay105553166713856, _impl140283839791920 and configuration105553129914848. The21 original events/29 live sites show both getters test flag byte+0x2a1=0x28 (update bit0x10 clear/ZF1), reach their skip joins with unchanged receiver/storage/caller, copy the already-empty mode vector at+0x98 (enumeration0), and load16 zero rectangle bytes at+0x108. Original bounds returns four zero doubles into the same published configuration consumed by SpringBoard. Observer error is null, normal detach/reap completes, and original line62 assertion/natural SIGSEGV precede controller cleanup. Getter-side ModeSet copy is measured; constructor, earlier update/immutable-copy publication and any responsible host request/reply remain unmeasured. No earlier producer/host cause or geometry repair follows.

Fresh complete suite-v1 **137/137, zero failures/errors/skips** qualifies the exact immutable pre-attach source; root's **normal staged168** checks are a separate integration scope (dispatch metadata), not replacement original qualification. Retain initial32 fixture-linkage errors and the authored executable-alias exit127 before any original launch. The separate API launch helper exits1 despite its surviving original child and later startup; original lsd persistent load/error0 and UI import exit0 are narrower successes. Only the canonical-path lifecycle attaches one original SpringBoard lifetime; no extra replay or relaxed limit is inferred.

**Measured composition versus later accepted restoration:** the capture uses an overlong disconnected power socket, with no server-connected delay inhibitor; final controller verification exits1/1135.556s. This limits equivalence to the earlier connected composition and proves no empty-storage cause. Baseline readiness, initial bridge recreation and independent verification failures remain retained; an external inhibitor wrapper alone is insufficient. Later accepted restoration restarts the owned server through a short socket, records server-connected/hello_status0 and the bridge's own delay inhibitor/result0/fd8, then independently verifies supervisor2195/birth975240, server2204/birth975253, ten unchanged provider hashes,687 assets/accounts, protected read-only mounts and bridge/input/Mach checks with no originals/zombies/tracers. Retain three inherited managed-removal errors, process_exits[0,-15], explicit atime/ctime deltas, the extra owned block-inhibitor wrapper and backend-log cap/truncation limits. Later restoration does not repair measurement-time disconnection.

**Whole-suite status remains red/unresolved:** R28's shared-tree discovery runs2114 tests, exit1, **2 failures/1 error/39 skips**. Exact methods are `test_native_exec_path.DirectStopControls.test_actual_fault_and_attach_birth_and_busy_refusals` and `test_native_launchctl_request_observer.HardwareSiteTests.test_real_fork_and_thread_refuse_restore_and_detach` (fork/thread subcases). Source changed during that shared run; no source-at-import pin or cause is established. The [later frozen triage](../../.cache/evidence/coordinator-suite-r28-triage-20261101-r2/report.md) passes both exact methods once with no skips on committed `a34aa0d` (including fork/thread), with1204 exported files unchanged. This targeted success establishes no stable reproduced defect, cause, repair or green whole suite. Full frozen validation remains pending; neither strict137 nor staged168 resolves the historical red suite.

Next question: which earlier original CADisplay update/immutable-copy publication supplies this same display's empty storage with the recovered short power socket connected? Independently, does October26's `sem` recurrence reopen the bounded v80 clear? Reopening remains undecided; `r8panic` remains its duplicate. All107 hover cards and inferred/stale/duplicate markings are retained; display47 receiving and all four acceptance checks do not advance.

Reconciliation, committed/evidence pins, offline structural/arithmetic verification and owned hashes: `.cache/evidence/coordinator-blockers-after-display28-20261101-r7/`. Commit pending root. Prior dated narratives follow unchanged.

## Historical metrics4d5b857 reconciliation througha34aa0d

Fixed-scope incremental reconciliation, 2026-11-01: committed technical boundary `a34aa0db7d24a316fa27f8e874b7bfb3e301ac14`, starting from metrics `f53f373` (through kernel `22b81b5`). Include auxiliary R40 only as three installed host-daemon diagnostics and subsequent EOF-read preparation. All in-flight owner results and later commits are excluded. R41 is future work, not progress. Offline file-only reconciliation; no live/container/browser/source/test/index/commit/subagent action.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 stays 0 cleared / 0 new; GUI acceptance stays 0/4. CSV bytes and daily arithmetic are unchanged. No original-process, semantic, receiving/backend, Status or acceptance clear follows.

## Auxiliary R40: exact-VMA access succeeds; target mount acceptance remains unqualified

Committed `a34aa0d` and the [R40 report](../../.cache/evidence/native-target-backing-20261101-r40/report.json) retain all three installed host launchd diagnostics on unchanged fp28p/AUX48, provider snapshot SHA-256 `764cbe7135508d92b0fd6eb54af0c0685d944724b77f68204e29dbcffb42e06d`. Attempt1 is launchd191/birth1019156; attempt2 is159/birth1025677; attempt3 is158/birth1029707. Each holds exact VMA0x100000000–0x100036000/file0, maps device0:163/inode30934196, with producer and independent-reopen descriptors reporting device0:176/mount2117 and full274232-byte SHA-256 `cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9`. Target mount namespace entry returns setns0/errno0 and root adoption succeeds. Attempts2/3 additionally reopen the exact map_files object through the held target proc directory, with stable matching hash/inode. Access is available; neither unavailable-interface proof nor accepted backing identity follows.

Attempt1 records the two opens and namespace/root entry while the target-only relation remains unqualified. Attempts2/3 refuse `target-view descriptor mount absent/ambiguous`. Attempt3 retains raw helper texts showing a single proc seq_file read returned partial4055-byte mountinfo versus6093bytes in the complete parent target capture. **Empty helper mount joins are invalid as absence evidence.** Full parent before/after/failed target and observer maps/mountinfo remain retained; helper attempt3 raw texts are explicitly partial and untrusted. Complete parent context does not repair the helper's join.

The EOF correction follows the third and final installed attempt; no fourth attempt or installed final-code measurement occurs. Final host8/owner8 pass with zero skips (5.479967s/3.103188s), qualifying diagnostic hold/detach, ordinary signals/int3/fault/reap, deadline, existing hardware/topology and provider recovery. Complete helper-versus-parent maps/mountinfo fixture comparisons qualify preparation only. Real target-only accepting identity controls remain incomplete: positive identity, equal-content different-object/overlay mismatch, ambiguous fallback, unmap/remap/copyup/exec/namespace/deadline during producer-consumer association, semantic live-site pins and an independently accepting consumer. No identity exception is added; authentication stays false and the strict `held_child_backing` route is unchanged.

**Provenance and failed generations remain explicit:** all three premeasurement owner-source hash receipts match host, and final owner/host readback matches, but the final observer's EOF change and final tests/notes postdate the installed measurements. First direct compile hits an existing root-owned pycache permission, then temporary-output compile passes before measurement. Initial owner fixture selects two executable Python VMAs and fails again on reproduction before explicit VMA selection corrects it. Attempt3 helper raw-capture access requires owner chmod644. The final-state wrapper first collides with a root-owned payload filename (streams only), then a distinct receipt filename succeeds. Final narrow8 checks erase none of these failures and supply no broad-suite result. Earlier R39 missing premeasurement provenance, untimed transcript-only failures and missing raw context remain historical limits, not repaired by R40.

Every normal shutdown leaves untraced mldr survivors and quiet barriers refuse provider writes. Scoped owner stop/restart and per-attempt hash-pinned backup recovery restore providers, protected trees, mounts, traced and active state against each attempt's own baseline; all five comparisons pass for each attempt. Final owner state is stopped/PID0/forced137, not graceful shutdown. Atime exclusion, irreversible ctime, historical R34/R35 mount/device differences, thirteen unreadable receipts and R31 original ENOENT persist.

Three diagnostic holds consume **zero original Apple runs, semantic attaches, controlled authored loads, original loads, releases or acknowledgements**. No executed ABI, qualified live instruction pins or client-connection/message-to-selected-SubmitJob-item join follows. The separate original-release guard stays unconditionally closed. Kernel R59 input preparation and its measured-versus-final-source limit remain as recorded below; no catalog or acceptance result is added.

Next question: does the EOF-corrected helper provide complete unique target-mount association for the held exact VMA, followed by real target-only accepting identity controls before semantic continuation? R41 supplies no result here. Independently, does October26's `sem` recurrence reopen the bounded v80 clear? That question remains undecided; `r8panic` stays its duplicate, the recorded clear stays recorded, and all107 hover cards and inferred/stale/duplicate markings are preserved.

Reconciliation, committed/evidence pins, offline structural/arithmetic verification and owned hashes: `.cache/evidence/coordinator-blockers-after-aux40-20261101-r6/`. Prior dated narratives follow unchanged.

## Historical metricsf53f373 reconciliation through22b81b5

Fixed-scope incremental reconciliation, 2026-11-01: committed technical boundary `22b81b50372002447348aaeed130ce8e4125e7b5`, starting from metrics `3502cf3` (through auxiliary `7714fd4`). Include kernel R59 only as source preparation and an actual-input guard measurement. All live working owner results, including display R28, and every later technical commit are excluded. Later static migration-caller analysis and R60 are context/future work, not committed execution. Offline file-only reconciliation; no live/container/browser/source/test/index/commit/subagent action.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 stays 0 cleared / 0 new; GUI acceptance stays 0/4. CSV bytes and daily arithmetic are unchanged. No original launch, catalog/backend result, Status change or acceptance clear follows from R59.

## Kernel R59: actual-input guard only; ordinary catalog request still missing

`22b81b5` retains the [R59 report](../../.cache/evidence/kernel-unprojected-catalog-traversal-20261101-r59/report.md). The runner holds the actual O_RDONLY/O_NOFOLLOW/CLOEXEC descriptor for the recipient lifetime, records open-file identity, readonly mount/namespace, counted bytes, digest and hashing implementation, explicitly compares the expected size/hash before launch, and hands APFS the held `/proc/<controller>/fd/<fd>` object instead of reopening the pathname. Changed, writable, short, long or mismatching inputs refuse. This is implemented handoff preparation: the guard-only measurement does not execute APFS or an original Apple process, and a writable source alias is not made immutable.

Seven real private-mount input cases pass, including cross-process descriptor reopening/closure, wrong digest, short/long input, writable mount, mutation during reads and post-pin drift (exit0/0.676s). Separate focused runner29 and final strict47/zero failures/errors/skips qualify preparation; the first qualification's missing-PYTHONPATH refusal remains retained. The [actual readonly-bind receipt](../../.cache/evidence/kernel-unprojected-catalog-traversal-20261101-r59/container-actual-input-pin.json) records exactly10597197700 bytes at expected SHA-256 `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`, device2082/inode440465452/mount2169, exit0/46.902268s. The held descriptor survives its final identity check, then closes. No provider/prefix change, Darling server, launchd_sim or lsd launch occurs; the owner is stopped with unchanged Docker configuration. Intended R54 snapshot83d46f48/mfp54 is unchanged, without a fresh provider-tree validation claim.

**Measured versus final source remains explicit:** the measured runner hashes `1a346a97756f70cdca0845982411c4e38c74cebfa017eba5858527fcc4aa9671`; final runner `e72a2c5a1e8e99348732cf4e9c04c93dcf68b8ef2b16e0b2dc06fd382c3e2ce2` additionally places identity revalidation at the direct-original branch and is separately qualified. Strict47 and the seven actual input cases remain separate from root's [normal staged54 checks](../../.cache/evidence/kernel-unprojected-catalog-traversal-20261101-r59/coordinator-commit.json), zero failures/errors in132.208s. Neither final qualification nor staged integration retroactively measures that added placement.

R58's historical startup digest `207b47369085d60096dbe5e66b7bb1a7e2f1dddc8634632ded09fd47e3e0862d` still differs from expected e27aaecf. Later full readbacks and this contemporaneous R59 guard success do not explain or authenticate the earlier input; startup hashed length/open identity and separately pinned historical helper remain absent. R58 supports only its independently authenticated original query call/nonnull return, with no later ordinary catalog operation or backend cause/repair.

The R59 caller-selector search times out at120.028s/exit124 with host-runtime-mount I/O errors and incomplete coverage. ClipViewService's rebuildappdatabases entitlement-metadata match proves no selector invocation, argv, service/domain or request. Static CoreServices rebuild/modifydb candidates remain preparation. No genuine ordinary caller is authenticated and no original launch follows. Later static migration-caller analysis and proposed R60 execution are context/future only and supply no result in this fixed boundary.

Next question: which genuine shipped caller/ordinary API selects the actual native service/domain and issues the catalog-driving request after the nonnull query, with a fresh contemporaneous actual-input pin for its own original lifetime? The separate `sem` question remains undecided: does October26's recurrence reopen the bounded v80 clear? `r8panic` stays its duplicate; the recorded clear, all107 hover cards and inferred/stale/duplicate markings are retained.

Reconciliation, committed/evidence pins, offline structural/arithmetic verification and owned hashes: `.cache/evidence/coordinator-blockers-after-kernel59-20261101-r5/`. Prior dated narratives follow unchanged.

## Historical metrics3502cf3 reconciliation through7714fd4

Fixed-scope incremental reconciliation, 2026-11-01: committed boundary `7714fd495a16ca94b970d5d56c16772e34329a7a`, starting from metrics `ee0f58c` (through kernel `0640f9f`). Include R39 only as preparation and an owned installed host-daemon backing refusal. All in-flight owner work, including display R28's working note, kernel R59 and later commits, is excluded. R40 is future work, not accepted progress. Offline file-only reconciliation; no live/container/browser/source/test/index/commit/subagent action.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 stays 0 cleared / 0 new; GUI acceptance stays 0/4. CSV bytes and daily arithmetic are unchanged. No Status, receiving/backend gate, semantic readiness or original-release clear follows.

## Auxiliary R39: real controls, strict installed-daemon backing refusal

`7714fd4` retains [R39 report](../../.cache/evidence/native-executed-request-import-20261101-r39/report.json) and [read-only findings](../../.cache/evidence/coordinator-aux-r39-review-20261101-r1/findings.md). Final host23/owner23 pass actual fork/thread topology refusal, all-eight debug-register exact readback with a deliberately nonzero dormant baseline, mapped-instruction mutation refusal and complete detach. The discovered task baseline is deliberately restored from the parent's saved state; this establishes neither uniform debug-state inheritance nor request identity. These five selected classes are not broad discovery or suite-v1 semantic qualification. The separate staged682/zero failures/errors/13 context skips in705.325s is root's integration result (user-supplied dispatch metadata), not retroactive live-source qualification.

Two installed host-daemon startups consume **zero original Apple runs, controlled authored loads or semantic attaches**; original loads/releases/acknowledgements are also zero. Actual host launchd157/birth904581 maps VMA0x100000000–0x100036000/file0, device0:163/inode30934196. Exact map_files and process-root opens succeed with full-image SHA-256 `cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9`; descriptor fstat reports device0:176/inode30934196 and mount2117. That mount is a target-only overlay, absent from the observer's joined view. The strict verifier refuses before selected site0x100004ba9 authentication, executed ABI or client-connection/message-to-SubmitJob-item join. Equal hash/inode and target overlay text do not independently establish the cross-namespace backing relation. The original-release guard stays unconditionally closed; R31's original ENOENT remains farther.

**Receipt/provenance limits remain:** complete raw backing context (both full mountinfo texts and links) is lost on exception; the retained descriptor tuples and joined rows establish only the narrow refusal. No separate full observer mountinfo capture repairs that gap. No premeasurement owner-source hash receipt exists; final nine-source owner/host readback matches, executable observer/controller sources are reported unchanged after attempt2, and final test edits are separately qualified. Invocation receipts do not independently hash invocation-time source. Two early host failures have transcript-only, untimed records; later failed generations, including owner35 inheritance assertions and FUSE/initially-stopped fixture errors, remain retained rather than erased by final23.

Attempt1 selected the installed inode instead of the prefix mapping, then corrected selection precedes attempt2. Both normal shutdowns leave untraced mldr tasks, so quiet barriers refuse provider writes; scoped stop/restart recovery uses hash-pinned backups (accepted R29 backup for attempt1, its own backup for attempt2). Accepted per-attempt and overall provider/tree/raw-mount/traced/active comparisons pass. This is recovery, not graceful shutdown: final owner stop is forced137/PID0. Atime exclusion, irreversible ctime, historical R34/R35 mount/device differences, thirteen unreadable receipts and R31 ENOENT persist. Later matches do not repair early receipt gaps or missing measurement-time provenance.

Next question: For one pinned live launchd VMA, can an independently bound exact map_files descriptor establish the VMA-to-file and authenticated target-mount relation across maps0:163/fstat0:176, or what exact interface is unavailable? R40 must retain complete failure context and real identity/topology/cleanup controls; its proposed contract supplies no accepted result here. The independent `sem` recurrence/reopening question stays undecided, `r8panic` remains its duplicate, and the dated v80 bounded clear stays recorded. All107 hover cards and inferred/stale/duplicate markings are preserved.

Reconciliation, committed-source/evidence pins, offline structural/arithmetic verification and owned hashes: `.cache/evidence/coordinator-blockers-after-aux39-20261101-r4/`. Prior dated narratives follow unchanged.

## Historical metricsee0f58c reconciliation through0640f9f

Fixed-scope incremental reconciliation, 2026-11-01: committed boundary `0640f9f934caf4b7ff6bca434e9e1a07b7f3c0bc`, starting from metrics `a49e548` (through display `917a567`). Include auxiliary `7442649` as source preparation only and kernel `0640f9f` only within the reviewed execution limits below. Exclude every later commit and all in-flight owner work. This is offline file-only reconciliation; no live/container/browser/source/test/index/commit/subagent activity.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 stays 0 cleared / 0 new and GUI acceptance stays 0/4. CSV bytes and daily arithmetic are unchanged. Neither preparation nor the bounded query return passes the held ordinary-catalog obstacle.

## Kernel R58: original query return, catalog still unmeasured

`0640f9f` retains two original lsd lifetimes without authored entries or runtime-directory projection. Attempt1 (lsd140/birth624385) mistakenly follows the ordinary empty DB directory because the exclusion omits its actual `/Volumes/SystemRoot` spelling; its nonnull directory return supplies no catalog result. The correction excludes only the two exact owned DB spellings, with a real regression before attempt2. Attempt2 (lsd135/birth680253) authenticates the actual CoreServices call0xc166e/stub and pinned libsystem_containermanager target0x16ed6 (`container_query_get_single_result`), returning nonnull140584202301936 to0xc1673 after51.868s. The six-event capture ends bounded at359.744s, within the existing360s deadline, without a later runtime-directory request or catalog entry. No pointer contents/class, backend failure or repair is established. Fresh strict46 before each attachment and staged53 passing checks are separate scopes, recorded rather than rerun here. The original-process Blocker and acceptance gates stay unchanged.

[Owner report](../../.cache/evidence/kernel-unprojected-catalog-traversal-20261101-r58/report.md) and [read-only integration audit](../../.cache/evidence/coordinator-kernel-r58-review-20261101-r1/report.md) preserve **attempt2's startup whole-DMG digest discrepancy**: recorded207b47369085d60096dbe5e66b7bb1a7e2f1dddc8634632ded09fd47e3e0862d versus expected e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29. Later host and stopped-container full readbacks match the expected pin, but do not authenticate the earlier input or explain the discrepancy. Startup hashed length/open-file identity and a separately pinned historical helper implementation are absent. Independently pinned original lsd/CoreServices/containermanager images and site bytes support only the narrow call/return; launchd_sim is separately authenticated. No attempt2 startup whole-image pin match is claimed. Both live detaches and independent stopped restorations remain separate; protected host mounts match while full tables differ in Docker rows. The duplicate full suite was stopped partial, not passed.

## Auxiliary R38: source preparation only

`7442649` adds bounded hardware-site and reference-layout wire/message framing preparation. [Owner report](../../.cache/evidence/native-executed-request-import-20261101-r38/report.json) and [source review](../../.cache/evidence/coordinator-aux-r38-review-20261101-r1/review.json) record zero controlled authored loads, semantic original attaches, original loads, releases or acknowledgements. The installed client connection/message-to-selected-SubmitJob-item semantic join remains unmeasured; mapped ABI/slide, peer identity, exact debug-register readback and inherited-task/topology controls remain unqualified. The original-release guard stays closed. Host33/owner19 and review40 are separate from staged677 passing/zero failures/errors/13 named-context skips. The interrupted broad suite retains four unresolved error markers; staged677 does not resolve those causes. Same-run raw state matches, but restart raw mounts differ; providers/trees/quiet state match and final stop is forced137, with atime/ctime limits retained. No count, receiving qualification or gate clear follows.

Next question: after contemporaneous actual-input open-file identity, hashed length/digest and explicit expected-pin comparison before launch, which genuine ordinary native request reaches the runtime application catalog after the nonnull container query? The earlier discrepancy remains unresolved. The separate `sem` recurrence/reopening question stays undecided; `r8panic` remains its duplicate and the bounded v80 clear remains recorded. All 107 hover cards and inferred/stale/duplicate markings remain preserved.

Reconciliation, consulted-source hashes, offline structural/arithmetic verification and owned manifest: `.cache/evidence/coordinator-blockers-after-kernel-20261101-r3/`. Prior dated narratives follow unchanged.

## Historical metricsa49e548 reconciliation through917a567

Fixed-scope incremental reconciliation, 2026-11-01: committed boundary `917a567eb93ea90ef25e4e3d6e2e128936ea45e9`, starting from metrics `45be378` and `.cache/evidence/coordinator-blockers-20261101-r1/reconciliation.md`. Include `b71b1af` solely as host-suite/tooling scope; `0268d47` is unrelated quota tooling. All in-flight owner sources/results and every commit after `917a567` are excluded. This refresh runs no live process, container, browser, source/tooling preparation or test and leaves the index/commit to root.

**No count change:** 80 new / 70 cleared / 10 remaining across 21 daily rows; November1 remains 0 cleared / 0 new, and GUI acceptance remains 0/4. CSV bytes and daily arithmetic are unchanged. Preparation and host-suite restoration supply no counted original-process result.

## Display senddead R3: startup advances, callback gate stays unverified

Committed `917a567` measures original launchd_sim210 starting backboardd237/birth597477 as a UI job: original parent lookup returns0 and readiness is7, passing the earlier standalone lookup5/exit78 boundary. Executable original SimFramebuffer maps before attachment. Mapped identity, whole-image SHA and instruction bytes authenticate and arm creation0xa93b, activation return0xa9d8 (after call0xa9d3) and handler0xaa00. The bounded24.864s observation has zero initializer/handler site hits. Registration and handler remain unobserved; no ordinary peer-death trigger occurs. One R3 attempt is used, two remain; no unchanged replay follows. This is startup progress inside the existing unverified `senddead` scope, neither a new counted failure nor a clear. Display's functional Status blocker and all GUI acceptance checks stay unchanged.

[Continuation report](../../.cache/evidence/display-senddead-verify-20261101-r3/continuation-1/report.md) and [root raw integration receipt](../../.cache/evidence/display-senddead-verify-20261101-r3/continuation-1/coordinator-integration.json) retain the evidence boundary. The report cites **missing `measurement-summary.json`**; that citation is not evidence. The integration receipt and retained `live/attempt1/` runtime-initializer log, `gdb.stdout`, `debugger-helper-waits.json`, `managed-cleanup.json` and `final.stdout` independently support only the stated narrow result. Three managed-removal errors remain; helper314/status0 is reaped, and final inventories show no server/original/zombie with installed providers unchanged. Successful final teardown does not erase the removal errors. Six focused qualification tests are recorded by the owner, not rerun here.

## Host-suite scope and retained questions

`b71b1af017247b2e2e5790e15e902b50d8dfb149` restores rule8 host-suite/tooling scope: the retained result reports2087 tests, zero failures/errors,39 explicit skips, then17 hook and8 recovery checks; final staged446/zero failures/errors/15 skips. These are host checks, not a new original-process measurement or blocker clear. Direct observer qualification remains strict about skips. `0268d47` quota tooling supplies no technical gate result. Source/tooling preparation in the coordination note, including auxiliary R38, kernel R58 and CADisplay R28 material not committed within this incremental boundary, is excluded.

Next senddead question: which original fence-initializer caller/lifecycle executes after executable SFB readiness, and can one capture join creation/activation to ordinary peer receive-right death? The separate `sem` question stays open: does the October26 recurrence reopen the v80 bounded `semaphore_block` clear? `r8panic` remains its duplicate; the recorded clear is retained pending that decision. All inferred/stale/duplicate markings and historical hover evidence remain preserved.

Reconciliation, source hashes and offline structural/arithmetic verification: `.cache/evidence/coordinator-blockers-after-display-20261101-r2/`. Prior dated narratives follow unchanged.

## Historical metrics45be378 reconciliation through3b44fa0

Current reconciliation, 2026-11-01: committed main through `3b44fa0` only, superseding the prior `4ba6479` boundary. Uncommitted owner work and rule-8 suite changes, all commits after this boundary, and technical results not accepted by the committed notes are excluded. This is offline evidence reconciliation; no live process, container, browser, build or suite run occurs here. Historical dated narratives below retain their original scope and source pointers.

The October30 row is revised from 1 clear/0 new to **7 cleared/5 new**, yielding **80 new / 70 cleared / 10 remaining**. October31 and November1 each add **0 cleared/0 new**, giving 21 daily rows. These zero rows follow the dated verification results below, rather than assuming a date change clears anything. All four full GUI acceptance checks remain false. Source selection, report hashes, committed Status history and nonbrowser validation receipts: `.cache/evidence/coordinator-blockers-20261101-r1/`.

## Count decisions through 3b44fa0

The existing counting rule applies once per distinct original-process obstacle, including obstacles both discovered and passed on October30. Different measured operations after a successful predecessor are separate; a narrower explanation, observer failure, preparation or missing causal join is not a new obstacle.

| Recorded date | Decision | Original evidence and scope |
| --- | --- | --- |
| 2026-10-30 | Clear existing `dirfailure` (1) | `bb8f8f4` R48 authenticates the same common0x8800000a/options0x29 FULLPATH/PACK_INVAL rejection counted October29. `5d8de35` R49 receives producer/public0 and the identical116-byte packet in original native lsd. This passes that options rejection on native only; auxiliary/display receiving is not qualified. |
| 2026-10-30 | New and clear: zero DEVID (1/1) | `5d8de35` R49's successful packet reaches CSI's zero-device branch and POSIX2/null directory result. `86e99d1` R50 measures checked descriptor-backed DEVID1 and the actual nonzero successor. This is a consumer decision, not a pathname ENOENT. |
| 2026-10-30 | New and clear: directory-root attributes (1/1) | `86e99d1` R50's next GetattrlistRetry common0xa004000d/directory4/cap822/options0x25 returns raw-45/errno45/public-1. `f1b582b` R51 receives the60-byte root packet, parser AL1/error0, nonnull DirEnumOpen and actual directory open. This different request is downstream of the cleared initializer request. |
| 2026-10-30 | New and clear: public fstat identity mismatch (1/1) | `f1b582b` R51 measures fstat device58 versus root FSID1 and the executed mismatch/error18. `0036200` R52 binds the canonical fstat bridge, consumes identical144 bytes, compares device3 to3 and executes the matching successor. No historical descriptor identity is borrowed. |
| 2026-10-30 | New and clear: bulk entry backend unsupported (1/1) | `0036200` R52 reaches the first getattrlistbulk common0xa004000d/directory4/cap16440/options0x20; actual base producer returns-45 and public-1. `535e2b7` R53 executes real getdents-backed EOF0 and original DirEnumRead status2, with nonnull outer result/error0. Empty EOF clears unsupported entry reading; nonempty content remains a separate measurement. |
| 2026-10-30 | New and clear: mixed canonical FULLPATH (1/1) | `26590f9` R10 and `8d95d02` R11 join the failed NSURLCanonicalPathKey on the selected MobileCoreTypes.bundle URL to common0xd81f9e0d/directory5/file1/extended0x240/options0x25/cap1962, actual successful open/stat and the adapter's mixed-mask refusal. Native `9784f75` R54 supplies a component pass only. Bootstrap `e53eecc` R12 measures the same retained URL, producer/public0, identical396 bytes and actual CF/NSURL true/nonnull. This clears the exact canonical request, not historical FILEID/PARENTID receiving, provider-wide qualification or following registration. |
| 2026-10-30 | Recurrence, no new count: zero-width display configuration | `a57c565` R25 authenticates original SpringBoard's transform assertion at line62 and natural SIGSEGV after successful seeding; `6059c80` R26 joins the zero width and failed epsilon predicate; `97215ce` R27 binds original CADisplay getters and storage offsets. Upstream metadata population remains unmeasured. This recurs in the zero-bounds/valid-bounds obstacle counted and cleared October19 (`bounds`, `2333acc`/capture `a536386f`), so adds no new count; the historical passing composition remains dated. The native directory/options scope is separate. |
| 2026-10-31 | Zero new/clear | `1a9d014`: udata unobserved (51 receives, no disabled-DISPATCH2 delete/ack/receive); hidwake answered-no only for SIGTERM teardown with all five sites armed, no Close/release/destroy. `56ab3d7` senddead r2 exhausts3/3 attempts before SFB loads (original parent-endpoint lookup5/exit78); `db877ba` adds authored helper reaping qualification, no fourth original. No stale node has a new original failing callback or a measured passage of its historical failing operation. Cache/container relocation `3a77d1c`/`c11c96f` is infrastructure preparation, not a clear. |
| 2026-11-01 | Zero new/clear | `3b44fa0` records the user's `r8panic` duplicate decision and queues senddead's genuine simulator-parent launch path. No new original result. The duplicate adds no count and makes no semaphore reopening decision. |

### Current dependencies and classification

- Bootstrap R6 `983ffd9` and native R47 `b3c65c6` measure `/private/preboot` ENOENT with no registration causal join; native proves the absent leaf and no demonstrated existing required backing. Keep this in the held resource-identifier investigation, without identifying it with October28's FILEID/PARENTID producer or counting a second path-exposure obstacle. R7 `3024b16`, R8 `00d0c74`, R9 `bb2841a` and R10 `26590f9` narrow registration-10817 through NSError conversion, null data, bundle read check and canonical lookup; they are not four new blockers. R12 passes the actual canonical request; its later observer read0xbf and controller refusal are capture limitations, not an Apple failure. Next: qualify the raw/opaque CoreServices0x13264 boundary before following registration. R13 preparation `cec3366` supplies no original result.
- Kernel R46 `31fdf10` independently consumes its own46-row table into nonnull VolumeID, a component replication of bootstrap's already counted clear. R48-R54 are distinguished above. R55 `c9477d8` consumes two authored entries; R56 `2979a5a` consumes four genuine SystemIntents.app entries through an explicit readonly diagnostic projection. These strengthen bulk consumption, adding no extra clear or unprojected catalog result. R57 `3f0a8c4` is partial preparation. Next: an ordinary unprojected catalog operation.
- Display R23 `ebdf2a0` measures selected copyout/fill into the original message and error3 handler, with reply-thread and serialized ownership unjoined. R24 `2c63a29` follows the same original lsd beyond diagnosticd3 into installd lookup, callback error0 and successful seeding; diagnosticd3 is a nonfatal logging result, not an additional counted defect or clear. R25-R27 establish the recurring display assertion above. R28 `65a8cbc` is partial observer preparation, not metadata-population evidence. Next: original CADisplay _impl construction/update/copy and any actual request/reply.
- HID R43 `d4432ef` measures one QuartzCore verifier return, R44/R45 (committed in `79ce2af`) measure genuine balanced Qt/Indigo down/up dispatch and matched caller returns, R46 `79ce2af` authenticates compositor progress output reaching Qt during original SpringBoard startup. R47 `f244fb8` retains progress output through the longer window and records LaunchServices lookup/application-enumeration failures; its sampled main recvmsg has no return or proved causal connection. All are component results in the never-counted startup investigation, not boot, direct SpringBoard drawing, Home Screen, interactive app or full acceptance. R48 `ae8e4a1` is filtered-source preservation; no new accepted technical result. Next: the owned service prerequisite of the application-enumeration failure, respecting the R48 hold.
- Auxiliary R37 `9693c9b` supplies static receiving ABI pins, bounded decoder controls and a guarded refusal with zero original loads; the actual client-send/daemon-import edge remains unmeasured. It is preparation, and native directory passage does not qualify this receiving composition. Bootstrap `e54f3ae`/`1b9b49e` and HID `ae8e4a1` preserve filtered attempts and restoration separately from later explicitly scoped measurements. Infrastructure, local reference documentation, `5715daf`/`477a210` classification and `4a62d72` offline senddead qualification add no counts. No preserved or uncommitted technical output is accepted by this refresh.

### Open semaphore recurrence question

`r8panic` remains `dupOf: sem` with the dotted same-obstacle edge (user decision recorded `3b44fa0`). The October26 display recurrence and the v80 bounded datamigrator passage remain dated facts. **Open, not decided here:** does that recurrence reopen the v80 bounded `semaphore_block` clear? Keep `sem`'s recorded cleared count pending that decision; duplicate classification alone neither reopens nor clears it. Read-only comparison: `.cache/evidence/display-r8-panic-identity-review-20261030/report.md`.

### Source pointers for the new reconciliation

All owner notes above are read at `3b44fa0` or their named intervening commits, not the live working tree. Concrete counted sources:

- `.cache/evidence/kernel-directory-enumeration-producer-20261030-r48/report.md`
- `.cache/evidence/kernel-fullpath-packed-invalid-repair-20261030-r49/report.md`
- `.cache/evidence/kernel-truthful-device-identity-20261030-r50/report.md`
- `.cache/evidence/kernel-directory-root-attributes-20261030-r51/report.md`
- `.cache/evidence/kernel-public-fstat-identity-20261030-r52/report.md`
- `.cache/evidence/kernel-bulk-directory-enumeration-20261030-r53/report.md`
- `.cache/evidence/bootstrap-canonical-resource-receiving-20261030-r11/report.md`
- `.cache/evidence/bootstrap-mixed-fullpath-repair-receiving-20261030-r12/report.md`
- `.cache/evidence/display-springboard-after-seeding-20261030-r25/report.md`
- `.cache/evidence/display-transformer-input-20261030-r26/report.md`
- `.cache/evidence/display-zero-bounds-metadata-20261030-r27/report.md`

## Historical reconciliation through 4ba6479

The following labels, exclusions and balances are preserved as dated claims, not current state.

Current reconciliation, 2026-10-30 (after metricsd82f5b8): Fixed scope ends4ba64797b7e5867a942ae80265b97fd2b20b1d2a. In actual commit order integrate twenty-two owner results, applying the counting rule once: ba6996a (auxiliary R36) and53ea9a5 (HID R33), committed before metrics based82f5b8, which excluded them; then after metrics based82f5b8 (not owner progress) c95e951 through4ba6479, listed in the count decision below. One clear, zero new: bootstrap R5 (7b6cd74) measures original lsd past the zero-FSID/null-VolumeID obstacle counted on October28, on the same selected URL. Every other Blocker: change in the range is a narrower diagnosis, a cross-note duplicate, a recurrence of an already-cleared scope or a step inside a held, never-counted scope. October30 becomes1 cleared/0 new; totals75 new/64 cleared/11 remaining across19 daily rows; GUI0/4. Excluded: in-flight bootstrap R6, kernel R46, all HID R41-R43 working output, every commit after4ba6479 and all uncommitted owner source/output.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, normal speed, fastMode:false) performs this single blocker-only milestone refresh under the user's restriction permitting Claude only for updating review blockers; it grants no technical owner round, review or fallback. Technical owners and reviews stay Codex; the saved GLM long-capture restriction, the display R23 filter hold and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through4ba6479, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Bootstrap selected URL | 7b6cd74 R5 clears the October28 zero-FSID/null-VolumeID obstacle for the selected prepared-overlay MobileCoreTypes.bundle URL (decision below). The later FileResourceIdentifier AL0/value0/error0 is held in the open October28 resource-identifier scope; registration is unobserved at the1024-event bound. Next (committed Status at7b6cd74): Measure the file-resource-identifier producer and actual registration return on the unchanged receiving composition with a narrower observation window. Bootstrap R6 output is excluded here. |
| Kernel native enumeration | b97c38d, 436136b, 60aacbd and4ba6479: native system-container NOT_CODESIGNED, then restored System path, then native count-1, then count46/fill46 after initial private cache projection on unchanged373d7d57. Native CSI/VolumeID remain unmeasured; bootstrap R5 is not imported into the native namespace. The no805 frontier stays held, not passed. Next (committed Status at4ba6479): Preserve the initial private cache projection and unchanged provider while joining native CSI consumption separately from bootstrap's receiving evidence. Kernel R46 output is excluded here. |
| Display diagnosticd | 51d22cc, 297a1e4, 88f3bfd and52ee303 narrow the existing diagnosticd error3 obstacle to R22's measured launchd_sim owner and copyoutmsg return0/free; handler and serialized reply-to-consumption stay unjoined. R23 is held at its exhausted three-attempt filter bound. Next (committed Status at52ee303): Keep the filtered receiver-handoff investigation held at its exhausted three-attempt bound while preserving the measured copyout frontier and exact source generations. |
| HID startup | 53ea9a5 and cc2df33 through5529ba1 (HID R33, R35-R40) move inside the held, never-counted backboardd-startup scope from the receive comparison to Apple main and a sampled recvmsg/semaphore/kevent wait, with no completed syscall, startup, input or GUI. Next (committed Status at5529ba1): Join the sampled original main-thread semaphore wait to its request or observe a fresh main-display continuation before assigning a startup cause. HID R41-R43 output is excluded here. |
| Auxiliary directory | ba6996a R36 static request-producer candidates and refusal receipts; Blocker: and Next: unchanged since8a5c89e. The80ebb11 PACK_INVAL directory rejection stays open. |
| Receiving and goal | FILEID/PARENTID resource identifier, 80ebb11 directory PACK_INVAL, directory POSIX45, both bv1p-path preparations, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, container, observer test, build, browser or broad suite executed for this reconciliation. |

## 2026-10-30 (cleared 1, new 0)

Count decision through4ba6479; the CSV row for October30 becomes1 cleared, 0 new, net -1, cumulative75/64, remaining11.

Cleared (1): the bootstrap obstacle counted new on 2026-10-28: "original lsd's getter reads the selected mount's zero FSID, stores zero, and VolumeID returns null before FSNode's missing-value error and registration -10813". That run's selected URL is the prepared overlay `System/Library/CoreServices/MobileCoreTypes.bundle` (`.cache/evidence/bootstrap-zero-fsid-consumer-20261028-r1/report.md`, `.cache/evidence/bootstrap-volume-attributes-receiving-20261028-r1/report.md`). 7b6cd74 measures the same primitive on the same selected URL. Original lsd28414/birth9849547 (image c80519c2, DMG e27aaecf) runs on frozen recipient373d7d57, received as composition87bb4885. Signed and public count and fill each return47 twice. The first fill and CSI share all101896 bytes (SHA d0b84725). The URL's packed FSID[13,1700611636] matches table row41, and the actual MountInfoGetMountID getter reads that pair and stores13. The constructor returns AL1 with the nonzero opaque value0x81b54b36eef537ad; CF and FSNode `_NSURLVolumeIDKey` return AL1 with the same value and error0 (events765-768, repeated1020-1023). Each counted element (zero FSID read, zero store, null VolumeID, FSNode missing-value error) is replaced by a measured nonzero or nonnull result, so a measured run gets past it. The composition's "experimental" label is not a counting criterion: the October24 v83, October25 w38/w40 and October26 r3 clears were also measured on frozen owner compositions. Limits kept: the value's type/tag is undecoded; the pathname-visible attachment view is narrower than XNU mount-object enumeration; the later explicit runtime bundle URL is unobserved. This clears one selected-URL obstacle. It is not provider-wide receiving qualification, a native-namespace result or any GUI check. Evidence: [report.md](../../.cache/evidence/bootstrap-covered-mount-repair-receiving-20261030-r5/report.md); [selected-table-volume-join.json](../../.cache/evidence/bootstrap-covered-mount-repair-receiving-20261030-r5/selected-table-volume-join.json).

New (0): R5's later FSNode `NSURLFileResourceIdentifierKey` (event976) returns AL0/value0/error0. Its producer and errno are unsampled, and registration is not sampled within the1024-event bound. A false/null result for the resource-identifier request is already the open receiving scope counted on October28 (FILEID/PARENTID mask0x06000000 rejection, adapter -45). With no joined producer, this result is not a distinct obstacle. It is held in that scope without asserting the same producer, and it neither clears that scope nor adds a count. An unobserved registration is not an obstacle.

Not cleared: the October29 FSOPT_PACK_INVAL_ATTRS directory-enumeration rejection (80ebb11) is a different request, so a successful volume property does not pass it. Held directory POSIX45, both bv1p-path preparations and the SpringBoard mapdb wait are unchanged.

Zero for the rest of the range, in commit order:

- Auxiliary ba6996a R36: static candidates and exclusive refusal receipts, no original; Status unchanged.
- HID53ea9a5 R33, cc2df33 R35, a4c406e R36, 46d3887 R37, 540f56b R38, cde049d R39 and5529ba1 R40: narrower diagnoses inside the held, never-counted backboardd-startup scope.
- Kernel c95e951 R39: Evidence only. b97c38d R40-R42 moves the kernel Blocker: from the held no805 frontier to original lsd's system-container NOT_CODESIGNED rejection. That is a recurrence, on the native composition, of the system-container error98 ("not code-signed") counted October25 and cleared October26, the precedent already applied on October28; no805 is not passed. 436136b R43 restores that path through existing validation (normal28) and exposes var/db/lsd operation-not-supported (errno45). With no joined distinct producer, that stays held against the counted80ebb11 and held POSIX45 directory scopes. 60aacbd R44 (native count still -1, normal268) duplicates bootstrap's count failure across notes. 4ba6479 R45 (statx-13 -> producer/errno13/public -1, then count46/fill46 after initial private nonrecursive cache projection) is native passage of an uncounted step; native CSI/VolumeID are unmeasured.
- Display51d22cc R19, 297a1e4 R20, 88f3bfd R21 and52ee303 R22/R23: narrower diagnoses of the existing diagnosticd error3 obstacle.
- Bootstrap3cb529e R1 (packed FSID3 unmatched), cee277f R2 (base getfsstat64 binding supplies zero FSIDs), 21ff80a R3 (newly bound count -1, registration -43) and ce13929 R4 (covered-mount descriptor ESTALE70/public -1): narrower diagnoses of the same counted zero-FSID/null-VolumeID obstacle that R5 then clears. None is a measured passage, so none adds a separate clear.

Verification scope: this refresh freshly checked only the R5 report and selected join (count, table SHA, FSID, constructor/CF/FSNode values and event976), the two October28 reports' selected-URL path, the7b6cd74 integration hashes against exact git blobs (six paths, tree16a3f49a, staged-hook commit/tree match), and the Status lines of all twenty-two commits from git refs. Old pins, historical manifests and their unconsulted contents were not freshly rehashed; no working-tree owner note, tool or test was read.

## Historical metricsd82f5b8 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain; the October28 zero-FSID/null-VolumeID entries below record what was open then.

Current reconciliation, 2026-10-30 (after metrics592393b): Fixed scope ends2b6e4e0886a20d3f7ac69860fd58d5dcbf7f99c3. In actual commit order integrate six owner checkpoints, each zero new/zero cleared: 31f60a2 (kernel R37 current-child authentication, then stopped whole-map refusal), committed before metrics base592393b, which excluded it; then after metrics base592393b (not owner progress) c5790fc (auxiliary R34 authored owner transfer), 044f56c (HID R31 preparation and strict-launcher refusal), 8a5c89e (auxiliary R35 note-only qualification and missing SubmitJob producer), 86e5837 (kernel R38 stopped-map diagnostic loss and composed control) and 2b6e4e0 (HID R32 no-CALL timeout). No committed Blocker: line changes in this range; Next: changes only at31f60a2 (kernel) and8a5c89e (auxiliary). Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Readiness, qualified producers, static/source preparation and unjoined absences add no count. Excluded: pending auxiliary R36, kernel R39, HID R33, every later commit and all uncommitted owner source/output.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; technical Claude stays held, the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through2b6e4e0, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). c5790fc and8a5c89e (sections below): authored owner transfer passes host144/all28 and owned3 methods/15 variants, then unchanged-code146/all28 and owned7 methods/15 variants, with the production load-request-to-pre-open-child join still absent and originals0; R31 ENOENT farther. Next (committed Status at8a5c89e): Supply authenticated SubmitJob batch-item acceptance through the host daemon's job object and fork PID before binding the production pre-open child. Display47 is no automatic recipient. Auxiliary R36 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | 044f56c and2b6e4e0 (sections below): R31 preparation ran four focused tests and a strict-launcher refusal with zero originals; R32's qualified original times out without a selected CALL, and its attach row lacks ptid, stack, caller and arming coverage. R30's first comparison stays the furthest measured point. Next (committed Status, unchanged since ca2c61f): Qualify the comparison successor and receive-hook return to an authenticated caller in the same invocation. HID R33 output is excluded here. |
| Kernel no805 | 31f60a2 and86e5837 (sections below): R37 authenticates current child179/birth8036072 then refuses on whole-map inequality before publication; R38's child178/birth8243701 hits diagnostic truncation and an emitter field collision that loses the exact stopped maps; corrected v5/70 has no original. transaction_join=false; R35 ingress farther. Next (committed Status at31f60a2): Retain and authenticate the selected child’s changed mapping extent at stopped pre-send, then measure its Message-to-Call handoff and owned continuation result. Kernel R39 output is excluded here. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## Kernel R37 current-child authentication and stopped whole-map refusal, 2026-10-30

31f60a2, measured 2026-10-30: kernel R37 closes1/3; no replay. Exact-debugger-final, native controls4 and native rendezvous pass in order, then strict suite-v1 65/all14 (zero failures/errors/skips, 83.768s) qualifies the owner's source5 before controller entry. One original authenticates current child179/birth8036072 (PPid82, NSpid179,48, tracer0) in99.068s, candidate-to-configuration0.147s, inside the130s ceiling; these times do not reconstruct R36's139.759s overrun. Stopped pre-send revalidation then refuses on whole-map inequality before publication; the failing read was discarded, so the changed extent and any harmlessness are unknown and later readbacks cannot repair it. No selected Message-to-Call/TLS ownership, handoff, result, reply, retirement or805 follows; transaction_join=false; R35's selected raw ingress stays farther. Root adds, prospectively, the exact rejecting buffers, hashes, bounded row differences and required-row/site references before the unchanged refusal: one focused regression fails before (exit1) and passes after (exit0); required-row equality is backing-unverified and qualifies no original readiness, and no R36 cause is reconstructed. The later normal staged66 on root-changed bytes is a separate scope from strict65/all14. The selected child is independently live and untraced after detach; later zombie server/lookup readbacks and forced stopped restoration are separate; owner stopped137. 346 manifest files match (run1/receiver/backend-ready.json is root-owned and unreadable); the incomplete42-entry census and the64MiB tail of the2885947073-byte log remain limits. Blocker: line unchanged; Next moves to retaining and authenticating the changed mapping extent at stopped pre-send. Count0/0: a component authentication plus a refusal inside the held no805 frontier.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-bounded-child-auth-20261030-r37/coordinator-staged-hook.json).

## Auxiliary R34 authored owner transfer and prospective consumer retention, 2026-10-30

c5790fc, measured 2026-10-30: auxiliary R34 makes no original attempt. Reviewed host qualification4 passes144/all28 (zero skips, 82.160s) and owned-authored2 on xsim-native-aux passes3 methods/15 variants (3 positive, 12 negative or tamper; all15 detached and reaped) with held-descriptor identity, ordered parent/client/worker progress and a separate post-detach fault wait status. The measured backing join links maps device00:56 (decimal0:86) to stat device00:3a through one held descriptor's full hash, fstat before/after, fdinfo mnt_id1851 and a unique mount row0:86; this resolves the authored route's strict identity mismatch, separately from R33's missing tuples, and grants no Btrfs or path-only exception. Failed generations stay retained (qualification1 import failure, qualification2 stream overwrite, qualification3 two migration failures, owner generation1 migration detach and private-namespace unshare EPERM); owner private namespaces stay unqualified while the final route uses existing namespaces. The production load-request-to-pre-open-child join remains absent; originals0. Root fixes, prospectively, empty material backing contracts and per-attempt consumer rejection retention before acknowledgement: before1 fails on a missing os import in the new test, before2 exposes both gaps (exit1) and after2 passes; the later normal staged96 is a separate scope and no owner measurement ran on root bytes. Independent compare-only restoration passes with the owner stopped137. R31's original openat ENOENT stays farther. Blocker: and Next: lines unchanged. Count0/0: authored preparation and prospective root fixes before any original.

Evidence: [report.json](../../.cache/evidence/native-child-backing-contract-20261030-r34/report.json); [coordinator-review.json](../../.cache/evidence/native-child-backing-contract-20261030-r34/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-child-backing-contract-20261030-r34/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-child-backing-contract-20261030-r34/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-child-backing-contract-20261030-r34/coordinator-staged-hook.json).

## HID R31 successor/caller preparation and strict-launcher refusal, 2026-10-30

044f56c, 2026-10-30: HID R31 preparation; zero originals. Four focused authored tests (prep-tests1, exit0, 15.965s) cover both jne successors, epilogue/ret and the saved caller. The strict launcher refused exit2 before any test because the wrapper preopened its reserved qualification1 stdout/stderr (qualification output already exists); no strict all18, production controls or originals ran. This is an invocation collision, not target behavior, an observer defect or original progress. All168 retained entries match; independent owner configuration17, server6816/host6831, provider10 and power restoration pass with census and zombie limits. Root preserves the failure files and supplies the prospective R32 command with disjoint wrapper qualification-launch1.* and launcher qualification1.* paths, unexecuted in this commit; the later normal staged70 on the root-changed note is a separate scope. R30's executed first comparison stays farther. Blocker: and Next: lines unchanged. Count0/0: preparation and a launcher refusal before any original.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-compare-successor-return-20261030-r31/coordinator-staged-hook.json).

## Auxiliary R35 note-only qualification and missing SubmitJob producer, 2026-10-30

8a5c89e, measured 2026-10-30: auxiliary R35 is a note-only checkpoint on unchanged c5790fc code and tests. The first qualification generation146 ended exit2 with two errors (mapped_files five-second wait timeout; wrong-child cleanup incomplete events JSON) that remain unexplained; all29 of its children were detached and reaped. Final unchanged-code qualification2 passes146/all28 with zero skips (83.550s) and no timer or assertion weakening, and owned authored controls pass7 methods/15 variants, keeping failed-consumer input/validation/no-ack receipts separate from repaired successes. Same-run raw state matches; after restart the raw and strict-semantic mount comparisons are unequal and only the weaker topology/options comparison excluding IDs and device is equal; the provider st_dev moves75->77 versus R34 while immutable bytes, mode, uid, gid and tree are preserved; the final exit137 is a forced stop. Thirteen owner consumer receipts were not directly readable and are authenticated only through embedded copies whose reserialization matches their recorded hashes; the retained qualified-input copies are writable (0664) though hash-equal. The exact missing producer is SubmitJob batch item -> accepted daemon job object -> same-object runtime_fork/j->p -> independent Linux child birth/namespaces; cited launchd source lines are candidates, not installed-image ABI/site or dynamic proof. Originals0; R31 ENOENT stays farther. The staged hook was documentation-only with no tests. Next moves to supplying authenticated SubmitJob batch-item acceptance through the host daemon's job object and fork PID; Blocker: line unchanged. Count0/0: note-only qualification and a named missing dependency before any original.

Evidence: [report.json](../../.cache/evidence/native-production-request-seam-20261030-r35/report.json); [coordinator-review.json](../../.cache/evidence/native-production-request-seam-20261030-r35/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-production-request-seam-20261030-r35/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-production-request-seam-20261030-r35/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-production-request-seam-20261030-r35/coordinator-staged-hook.json).

## Kernel R38 stopped-map diagnostic loss and composed rejection control, 2026-10-30

86e5837, measured 2026-10-30: kernel R38 closes1/3; no replay. Original generation v4 qualifies69/all14 (zero failures/errors/skips, 86.742s) after failed preparation generations that stay retained: two68-pass launcher exit2 source-change refusals and one69 run with a receiver rendezvous fixture failure, cause unclassified and assertion unchanged. One original selects child178/birth8243701 (guest47, parent82) in105.802s; stopped revalidation raises selected mapping diagnostic truncated, and the truncation callback's thread keyword then collides with the emitter's reserved thread field (TypeError) before the JSONL write, so the exact stopped maps are lost again; no stopped required backing is authenticated and nothing publishes. The owner renames the callback field to selected_thread and qualifies v5 70/all14 (84.827s) after the original; no corrected original runs. Same-birth child/parent live detach and independent stopped provider/account/marker/dependency/namespace restoration pass; later server absence across namespaces is not live detach or natural death. Root routes a real stopped-child21-case validation/publication fixture through the actual capture callback and emitter AST: an overlong renamed real mapping triggers truncation yet keeps full buffers, hashes, metadata and incomplete-summary flags with no publication, while unchanged complete publication stays one-use/no-clobber; that focused1 passes (test-only change; runtime observer and receiver bytes unchanged), and the later normal staged70 is a separate scope. 1035 of1036 retained entries verify (822 files hashed, 213 symlink targets read; run1/receiver/backend-ready.json is root-owned and unreadable). transaction_join=false; R35's raw ingress stays farther. Blocker: and Next: lines unchanged. Count0/0: a diagnostic-loss refusal plus a prospective control inside the held no805 frontier; no weakening or cause claim.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-stopped-mapping-20261030-r38/coordinator-staged-hook.json).

## HID R32 qualified no-CALL timeout and attach coverage dependency, 2026-10-30

2b6e4e0, measured 2026-10-30: HID R32 is a note-only checkpoint on unchanged044f56c code. The corrected wrapper runs strict77/all18 (zero failures/errors/skips, 92.225s) and production controls5 (success, signals, fault, timeout, client-loss) before one fresh original backboardd63129/birth8253245 (f4e3c56c, host dyld d4d4ccae, provider6477baad). The observer arms only the host CALL0x105087 and times out with no selected CALL, entry, return, branch, successor or caller hit (debugger exit124, controller exit1). The mapped attach row (host0xea74b, _linux_syscall+9, orig_rax257, RAX4) carries no selected ptid, raw stack, caller or pre-arming invocation coverage, so neither a missed call nor a broken observer is established. R32 closes1/3 incomplete under the old R31 attempt path; R30's executed first comparison stays farther. Independent same-birth30-task live detach and group reap complete239.375572s after registration, leaving0.624s (a measured example, not a guarantee); seven forced original kills follow and are not natural shutdown. Retained server6816/host6831, providers10, configuration17 (zero changes), power provider/socket, read-only mounts and the relative alias pass, and all80 saved observer births are absent in each host/container view; census, namespace and zombie limits remain. The staged hook was documentation-only with no tests; parent normal70 is separate. Blocker: and Next: lines unchanged. Count0/0: a bounded no-CALL timeout and a named attach/arming coverage dependency inside the held, never-counted backboardd-startup scope.

Evidence: [report.md](../../.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/report.md); [coordinator-review.json](../../.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/coordinator-hid-qualified-successor-return-20261030-r32/coordinator-staged-hook.json).

No new clear follows from a current-child authentication or diagnostic-loss refusal inside the no805 frontier, an authored owner transfer, a note-only qualification naming the missing SubmitJob producer, a launcher refusal, or a bounded no-CALL HID timeout inside never-counted startup. Display47 receiving and GUI acceptance do not advance.

## Historical metrics592393b scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metrics9b6d0a1): Fixed scope endsca2c61fff814e281fd3278b5a35e4b086ffa8786. In actual commit order integrate three owner results, each zero new/zero cleared: 80040c5 (kernel R36 qualified local Call-ownership observer; one original's selection authentication overran its ceiling, 139.759s against130s, with no current-child publication), committed before metrics base9b6d0a1, which excluded it; then after metrics base9b6d0a1 (not owner progress) fed0f65 (auxiliary R33 host143/all28 child-only preparation; owned native controls refuse backing identity before selection; no original attempt) and ca2c61f (HID R30 same-invocation length fallthrough and executed first four-byte comparison; next jne and enclosing return unobserved). The committed HID Blocker: line changes once (ca2c61f); the change is a narrower diagnosis inside the held, never-counted backboardd-startup scope and counts zero under the counting rule. Kernel R36 and auxiliary R33 change Next only. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded: kernel R37, auxiliary R34, HID R31, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies throughca2c61f, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). fed0f65, measured 2026-10-30: auxiliary R33 makes no original attempt. Reviewed host qualification4 passes143 checks/all28 inputs with zero skips on source5 (qualification1 source drift and qualification2 fixture-order errors are not accepted), and authored host fixtures (visible, missing, symlink) show ordered parent/client/worker progress while a held child sits between selected-open entry and return. Owned native ChildOnlyControls on xsim-native-aux run3 tests with six failing subcases (exit1, 4.965s): all three positive variants and the missing-handshake, early-exit and group-stop controls refuse with child mapping backing identity mismatch before selection-ready, so those negative controls are masked, not owner-qualified. No numeric mismatch tuple or held backing descriptor was retained, so no Btrfs, root, alias, namespace or parent-delay cause is assigned, and positive owner trace directories were lost. The production selected-open route still refuses before startup because no authenticated load-request-to-pre-open-child join exists; no Apple process is attempted. Root retains all five reviewed source preimages and adds, prospectively, a backing-mismatch diagnostic event at the unchanged refusal and retained large fixture directories; these are not historical identity proof. The later normal staged hook93 on those root-changed bytes is a separate scope from reviewed host143 and the native failure. Independent provider/tree/raw-mount/quiet/tracer restoration passes with the owner stopped137. R31's actual trampoline openat ENOENT remains farther; R34 outputs are excluded. Blocker: line unchanged; Next moves to resolving the strict backing-identity refusal with held-descriptor evidence, qualifying the transfer and binding the production load request. Count0/0: preparation and an owned control refusal before any original; no original Apple execution, receiving, count or GUI change. Next (committed Status): resolve the owned child's strict backing-identity refusal with held-descriptor evidence, qualify the transfer, and bind the production load request before observing the original pre-open child; display47 is no automatic recipient. Auxiliary R34 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | ca2c61f, measured 2026-10-30: HID R30 closes1/3 adequate; no replay. Qualification1 passes76 tests/all18 inputs (zero failures/errors/skips, 87.999s) with frozen read-only exports before the original; five production supervised controls (success, signals, fault, timeout, client-loss) are a separate scope, and the later normal staged hook69 is distinct from strict76/18. The review verifies1249 manifest entries. In one invocation, original backboardd60465/birth7771880/NSpid6179 (f4e3c56c, host dyld d4d4ccae, provider6477baad) executes host CALL0x105087, SYSCALL0xea749 with RAX47, caller return0x10508c with RAX12, jge0x105095 to0x1050a8, the actual length fallthrough0x1050b3 and the four-byte comparison at0x1050c6; the stop at nextPC0x1050cc proves the comparison executed, before the following jne executes. Operand21000000 equals the first four of the raw12 returned bytes210000000000000003010000 through entry/post/current msghdr/iovec and the consumer RAX. Neither raw sample gains protocol, status, backend or startup meaning, and the historical R29 bytes stay separate. Descriptor-count limit4, actual buffer capacity48, return sampling cap32 and operand width4 are distinct bounds. Legacy selected_return and branch_successor labels mark completion and last phase; they prove neither the enclosing receive-hook return nor the next branch. Retained identities/providers/configuration and independent detach/reap/restoration pass; forced cleanup of four originals, the one-task census, PID-namespace warnings, timing margins (measured examples, not guarantees) and the other restoration limits are kept. The Blocker: line moves from the same12-byte return taking its nonnegative branch with the header consumer unobserved to the first four returned bytes being compared, with the chosen branch and enclosing receive-hook return unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes. HID R31 is future work, not progress. Next (committed Status): qualify the comparison successor and receive-hook return to an authenticated caller in the same invocation. HID R31 output is excluded here. |
| Kernel no805 | 80040c5, measured 2026-10-30: kernel R36 closes1/3 on a concrete selection refusal; no replay. Fresh ordered native qualification precedes controller entry: the exact native frozen-ELF debugger/type/site/refusal check, native lifecycle controls4 and native rendezvous pass in that order, then strict suite-v1 59/all14 (zero failures/errors/skips, 78.331s), verified current before the controller starts. The final-byte receiver observer implements typed receive-Message move/constructor lifetime, actual active/interrupted TLS Call ownership and address-reuse refusal; synthetic Message/Call/TLS controls qualify that mechanism only. The one original ends with null selection: after1958 no-joined-spawn/705 polls, one selection-authentication-exhausted refusal and one /proc/205/stat ENOENT, elapsed139.759s against the130s ceiling, with no current-child publication, selected pre-send, ingress, handoff, owned result, reply or retirement. Fresh child179/birth7761214/PPid83/NSpid179,49 differs from the historical log hint205; 205's absence is not the current child's outcome, and without per-phase times no cause, process, phase or read is assigned to the overrun. R35's selected56-byte ingress stays the farther frontier; transaction_join=false. Four scopes stay separate: strict 59/all14 with native controls; the first normal staged59, which failed only the shared_worker fixture with KeyboardInterrupt (tree6055c02); the exact unchanged focused shared_worker case, which passed1/1.772s in that retained export; and the final normal staged59, which passed on identical observer/test bytes after root's note-only failure qualification (tree56657d8). This implies no fixed race and no weakened assertion. The owner stopped137; stopped archive/provider/account and namespace restoration pass. 328/329 manifest entries match (backend-ready.json permission-denied); the incomplete42-entry census and the64MiB tail of the2871054702-byte server log remain limits. Blocker: line unchanged; Next moves to authenticating the actual returned child within the existing ceiling. Count0/0: a component observer plus a selection-ceiling refusal inside the held no805 frontier; not a distinct runtime obstacle or a counted clear. Next (committed Status): authenticate the actual returned original child within the existing selection ceiling, then measure its Message-to-Call handoff and owned continuation result. Kernel R37 output is excluded here. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## Kernel R36 Call-ownership observer and selection-ceiling refusal, 2026-10-30

80040c5, measured 2026-10-30: kernel R36 closes1/3 on a concrete selection refusal; no replay. Fresh ordered native qualification precedes controller entry: the exact native frozen-ELF debugger/type/site/refusal check, native lifecycle controls4 and native rendezvous pass in that order, then strict suite-v1 59/all14 (zero failures/errors/skips, 78.331s), verified current before the controller starts. The final-byte receiver observer implements typed receive-Message move/constructor lifetime, actual active/interrupted TLS Call ownership and address-reuse refusal; synthetic Message/Call/TLS controls qualify that mechanism only. The one original ends with null selection: after1958 no-joined-spawn/705 polls, one selection-authentication-exhausted refusal and one /proc/205/stat ENOENT, elapsed139.759s against the130s ceiling, with no current-child publication, selected pre-send, ingress, handoff, owned result, reply or retirement. Fresh child179/birth7761214/PPid83/NSpid179,49 differs from the historical log hint205; 205's absence is not the current child's outcome, and without per-phase times no cause, process, phase or read is assigned to the overrun. R35's selected56-byte ingress stays the farther frontier; transaction_join=false. Four scopes stay separate: strict 59/all14 with native controls; the first normal staged59, which failed only the shared_worker fixture with KeyboardInterrupt (tree6055c02); the exact unchanged focused shared_worker case, which passed1/1.772s in that retained export; and the final normal staged59, which passed on identical observer/test bytes after root's note-only failure qualification (tree56657d8). This implies no fixed race and no weakened assertion. The owner stopped137; stopped archive/provider/account and namespace restoration pass. 328/329 manifest entries match (backend-ready.json permission-denied); the incomplete42-entry census and the64MiB tail of the2871054702-byte server log remain limits. Blocker: line unchanged; Next moves to authenticating the actual returned child within the existing ceiling. Count0/0: a component observer plus a selection-ceiling refusal inside the held no805 frontier; not a distinct runtime obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-call-continuation-20261030-r36/coordinator-staged-hook.json).

## Auxiliary R33 child-only preparation and owned backing-identity refusal, 2026-10-30

fed0f65, measured 2026-10-30: auxiliary R33 makes no original attempt. Reviewed host qualification4 passes143 checks/all28 inputs with zero skips on source5 (qualification1 source drift and qualification2 fixture-order errors are not accepted), and authored host fixtures (visible, missing, symlink) show ordered parent/client/worker progress while a held child sits between selected-open entry and return. Owned native ChildOnlyControls on xsim-native-aux run3 tests with six failing subcases (exit1, 4.965s): all three positive variants and the missing-handshake, early-exit and group-stop controls refuse with child mapping backing identity mismatch before selection-ready, so those negative controls are masked, not owner-qualified. No numeric mismatch tuple or held backing descriptor was retained, so no Btrfs, root, alias, namespace or parent-delay cause is assigned, and positive owner trace directories were lost. The production selected-open route still refuses before startup because no authenticated load-request-to-pre-open-child join exists; no Apple process is attempted. Root retains all five reviewed source preimages and adds, prospectively, a backing-mismatch diagnostic event at the unchanged refusal and retained large fixture directories; these are not historical identity proof. The later normal staged hook93 on those root-changed bytes is a separate scope from reviewed host143 and the native failure. Independent provider/tree/raw-mount/quiet/tracer restoration passes with the owner stopped137. R31's actual trampoline openat ENOENT remains farther; R34 outputs are excluded. Blocker: line unchanged; Next moves to resolving the strict backing-identity refusal with held-descriptor evidence, qualifying the transfer and binding the production load request. Count0/0: preparation and an owned control refusal before any original; no original Apple execution, receiving, count or GUI change.

Evidence: [report.json](../../.cache/evidence/native-child-only-open-20261030-r33/report.json); [coordinator-review.json](../../.cache/evidence/native-child-only-open-20261030-r33/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-child-only-open-20261030-r33/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-child-only-open-20261030-r33/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-child-only-open-20261030-r33/coordinator-staged-hook.json).

## HID R30 executed first returned-byte comparison, 2026-10-30

ca2c61f, measured 2026-10-30: HID R30 closes1/3 adequate; no replay. Qualification1 passes76 tests/all18 inputs (zero failures/errors/skips, 87.999s) with frozen read-only exports before the original; five production supervised controls (success, signals, fault, timeout, client-loss) are a separate scope, and the later normal staged hook69 is distinct from strict76/18. The review verifies1249 manifest entries. In one invocation, original backboardd60465/birth7771880/NSpid6179 (f4e3c56c, host dyld d4d4ccae, provider6477baad) executes host CALL0x105087, SYSCALL0xea749 with RAX47, caller return0x10508c with RAX12, jge0x105095 to0x1050a8, the actual length fallthrough0x1050b3 and the four-byte comparison at0x1050c6; the stop at nextPC0x1050cc proves the comparison executed, before the following jne executes. Operand21000000 equals the first four of the raw12 returned bytes210000000000000003010000 through entry/post/current msghdr/iovec and the consumer RAX. Neither raw sample gains protocol, status, backend or startup meaning, and the historical R29 bytes stay separate. Descriptor-count limit4, actual buffer capacity48, return sampling cap32 and operand width4 are distinct bounds. Legacy selected_return and branch_successor labels mark completion and last phase; they prove neither the enclosing receive-hook return nor the next branch. Retained identities/providers/configuration and independent detach/reap/restoration pass; forced cleanup of four originals, the one-task census, PID-namespace warnings, timing margins (measured examples, not guarantees) and the other restoration limits are kept. The Blocker: line moves from the same12-byte return taking its nonnegative branch with the header consumer unobserved to the first four returned bytes being compared, with the chosen branch and enclosing receive-hook return unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes. HID R31 is future work, not progress.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-header-consumer-20261030-r30/coordinator-staged-hook.json).

No new clear follows from an ownership observer with a selection-ceiling refusal inside the no805 frontier, an owned identity refusal before any original, or an executed byte comparison inside never-counted startup. Display47 receiving and GUI acceptance do not advance.

## Historical metrics9b6d0a1 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metrics055bcfa): Fixed scope ends44ffe15f1b91065b716966123ba38aaad7e36f96. In actual commit order integrate three owner results, each zero new/zero cleared: c779ce2 (kernel R35 ordered native qualification then59/all14, selected56-byte ingress with credentials202/0/0 and a matching Call entry, transaction unjoined) and d373709 (HID R29 executed jge target and bounded12 raw returned bytes, consumer unobserved), both committed before metrics base055bcfa, which excluded them; then after metrics base055bcfa (not owner progress) 44ffe15 (auxiliary R32 direct selected-open observer deadline before the selected open, with root's event-snapshot fix). The committed HID Blocker: line changes once (d373709); the change is a narrower diagnosis inside the held, never-counted backboardd-startup scope and counts zero under the counting rule. Kernel R35 changes Evidence/Next and auxiliary R32 changes Next only. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded: kernel R36, auxiliary R33, HID R30, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through44ffe15, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). 44ffe15, measured 2026-10-30: auxiliary R32 makes two controller invocations, one candidate start and one parent load (load-original exit0, 30.340292s) on unchanged fp28p/frozen764cbe71 after final qualification6 passes137 checks/all28 inputs with zero skips. The opt-in direct selected-open observer's30-second deadline expires after ready, three descendant and two Linux exec events, before any selected open entry or return; the observer exits1 and is reaped. Direct30s is an implementation limit, not a user window or a proven delay cause. No missing component, failure-time namespace/root visibility or original Apple execution is measured; the fixture qualifies a selected open in its attached parent, not the busy-parent/worker/selected-descendant handoff. All17 tracked task identities detach independently; immediate equality fails only on the active-process list, then the settled independent comparison passes providers/metadata, protected trees (compare-only), raw mounts, tracers and active state (host7c5938c5), with the owner stopped137. Historical ready.tasks aliased the live tracking dictionary and gained later descendants; root deep-copies nested event payloads at emission, prospectively only, and its one regression fails before (failures=1) and passes after; old events and source5 remain and no original used the fix. Strict137/all28 on source5, the root snapshot regression before-fail/after-pass and the later normal staged hook88 are distinct scopes. R31's actual trampoline openat ENOENT remains the farther frontier. Blocker: line unchanged; Next moves to a qualified child-only selected-open handoff with measured parent and worker progress. Count0/0: an observer deadline failure before the selected boundary; no original Apple execution, receiving, count or GUI change. Next (committed Status): qualify a child-only selected-open handoff with measured parent and worker progress, then capture the issuing child's failure-time path visibility; display47 is no automatic recipient. Auxiliary R33 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | d373709, measured 2026-10-30: HID R29 closes1/3 adequate; no replay. Fresh qualification2 passes75 tests/all18 inputs (zero failures/errors/skips, 88.695128202s) with frozen read-only exports; production supervised container-controls (success, ordinary signals/trap, attached fault, timeout, client loss) are a separate scope, and normal staged hook68 is distinct from strict75/18. Original backboardd58221/birth7646007/NSpid6006 (f4e3c56c, host dyld d4d4ccae, provider6477baad) executes matched hardware CALL0x105087, SYSCALL0xea749 with RAX47, caller return0x10508c with RAX12, actual signed jge0x105095 and target0x1050a8; the last two hardware hits witness the branch independently of RAX's sign, and capture stops at the target before its instruction executes. The returned extent is12 raw bytes240000000000000003020000, bounded by the same msghdr/iovec entry/post capacity48 and the32-byte sampling cap (short is relative to that cap, not a known header length); control capacity24 becomes0 and no ancillary content is read. No byte format, status, rights, error or backend meaning, next length-check successor, first payload consumer, Apple main/startup, HID or GUI result is claimed. Entry-SP return-cell and CALL/stub bytes are now emitted prospectively; they do not fill R28's checked-but-not-retained gap. Independent all-task detach, worker/supervisor reap and group/provider/configuration/power/mount/alias restoration pass with forced-kill, census and timing limits. The Blocker: line moves from the receive-message return12 with the following loader operation unobserved to the same12-byte return taking its nonnegative branch, with the header-consuming operation and main/startup unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes. Next (committed Status): qualify the next length-check successor and same-invocation header consumer without assigning meaning to the raw bytes. HID R30 output is excluded here. |
| Kernel no805 | c779ce2, measured 2026-10-30: kernel R35 closes1/3; no replay. Ordered exact-native qualification finishes before controller entry: the exact native frozen-server debugger check (1), native signal/trap/fault/backend lifecycle fixtures (2) and native selected-client rendezvous pass in that order, then strict suite-v1 59/all14 (zero failures/errors/skips), and the ordered receipt manifest is verified current before the controller starts. Source59 is prior qualified bytes: the four code/test files are unchanged from4f3e966 and the commit is documentation-only, so its staged hook ran no tests. Original launchctl guest46/Linux202/birth7622315 publishes a complete one-use pre-send and its sendmsg returns56. One of2067 backend ingress events (server24/birth7613913) carries those56 bytes with header38/46/46/2 and SCM_CREDENTIALS202/0/0, and a matching selected MachMsgOverwrite Call entry records option3227651/send24/receive56/name2563 with no result. The401 raw dtape pairs and1347 syscallReturn samples are unbound; no queue-to-Call or TLS ownership, selected result/reply/retirement,805 or helper completion; transaction_join=false. Root corrects the report's live-readback wording: same-birth server24 and lookup39 were StateZ/TracerPid0 and client202/parent108 absent, which is neither independent live-detach nor natural-death proof. Stopped archive/provider/account/marker/dependency and namespace restoration pass; the incomplete42-entry attachment census and the64MiB tail of the2.8GB (2834400779-byte) server log remain limits. Blocker: line unchanged; Evidence/Next move to R35 and the missing Message-to-Call handoff. Count0/0: a narrower component inside the held no805 frontier with no selected result; not a distinct runtime obstacle or a counted clear. Next (committed Status): bind the authenticated incoming Message to its Call lifetime and observe that Call's continuation, result and reply or retirement. Kernel R36 output is excluded here. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## Kernel R35 native-qualified selected raw ingress and unjoined Call entry, 2026-10-30

c779ce2, measured 2026-10-30: kernel R35 closes1/3; no replay. Ordered exact-native qualification finishes before controller entry: the exact native frozen-server debugger check (1), native signal/trap/fault/backend lifecycle fixtures (2) and native selected-client rendezvous pass in that order, then strict suite-v1 59/all14 (zero failures/errors/skips), and the ordered receipt manifest is verified current before the controller starts. Source59 is prior qualified bytes: the four code/test files are unchanged from4f3e966 and the commit is documentation-only, so its staged hook ran no tests. Original launchctl guest46/Linux202/birth7622315 publishes a complete one-use pre-send and its sendmsg returns56. One of2067 backend ingress events (server24/birth7613913) carries those56 bytes with header38/46/46/2 and SCM_CREDENTIALS202/0/0, and a matching selected MachMsgOverwrite Call entry records option3227651/send24/receive56/name2563 with no result. The401 raw dtape pairs and1347 syscallReturn samples are unbound; no queue-to-Call or TLS ownership, selected result/reply/retirement,805 or helper completion; transaction_join=false. Root corrects the report's live-readback wording: same-birth server24 and lookup39 were StateZ/TracerPid0 and client202/parent108 absent, which is neither independent live-detach nor natural-death proof. Stopped archive/provider/account/marker/dependency and namespace restoration pass; the incomplete42-entry attachment census and the64MiB tail of the2.8GB (2834400779-byte) server log remain limits. Blocker: line unchanged; Evidence/Next move to R35 and the missing Message-to-Call handoff. Count0/0: a narrower component inside the held no805 frontier with no selected result; not a distinct runtime obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-native-qualified-ingress-20261030-r35/coordinator-staged-hook.json).

## HID R29 executed receive branch and bounded raw bytes, 2026-10-30

d373709, measured 2026-10-30: HID R29 closes1/3 adequate; no replay. Fresh qualification2 passes75 tests/all18 inputs (zero failures/errors/skips, 88.695128202s) with frozen read-only exports; production supervised container-controls (success, ordinary signals/trap, attached fault, timeout, client loss) are a separate scope, and normal staged hook68 is distinct from strict75/18. Original backboardd58221/birth7646007/NSpid6006 (f4e3c56c, host dyld d4d4ccae, provider6477baad) executes matched hardware CALL0x105087, SYSCALL0xea749 with RAX47, caller return0x10508c with RAX12, actual signed jge0x105095 and target0x1050a8; the last two hardware hits witness the branch independently of RAX's sign, and capture stops at the target before its instruction executes. The returned extent is12 raw bytes240000000000000003020000, bounded by the same msghdr/iovec entry/post capacity48 and the32-byte sampling cap (short is relative to that cap, not a known header length); control capacity24 becomes0 and no ancillary content is read. No byte format, status, rights, error or backend meaning, next length-check successor, first payload consumer, Apple main/startup, HID or GUI result is claimed. Entry-SP return-cell and CALL/stub bytes are now emitted prospectively; they do not fill R28's checked-but-not-retained gap. Independent all-task detach, worker/supervisor reap and group/provider/configuration/power/mount/alias restoration pass with forced-kill, census and timing limits. The Blocker: line moves from the receive-message return12 with the following loader operation unobserved to the same12-byte return taking its nonnegative branch, with the header-consuming operation and main/startup unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-receive-branch-20261030-r29/coordinator-staged-hook.json).

## Auxiliary R32 direct selected-open observer deadline, 2026-10-30

44ffe15, measured 2026-10-30: auxiliary R32 makes two controller invocations, one candidate start and one parent load (load-original exit0, 30.340292s) on unchanged fp28p/frozen764cbe71 after final qualification6 passes137 checks/all28 inputs with zero skips. The opt-in direct selected-open observer's30-second deadline expires after ready, three descendant and two Linux exec events, before any selected open entry or return; the observer exits1 and is reaped. Direct30s is an implementation limit, not a user window or a proven delay cause. No missing component, failure-time namespace/root visibility or original Apple execution is measured; the fixture qualifies a selected open in its attached parent, not the busy-parent/worker/selected-descendant handoff. All17 tracked task identities detach independently; immediate equality fails only on the active-process list, then the settled independent comparison passes providers/metadata, protected trees (compare-only), raw mounts, tracers and active state (host7c5938c5), with the owner stopped137. Historical ready.tasks aliased the live tracking dictionary and gained later descendants; root deep-copies nested event payloads at emission, prospectively only, and its one regression fails before (failures=1) and passes after; old events and source5 remain and no original used the fix. Strict137/all28 on source5, the root snapshot regression before-fail/after-pass and the later normal staged hook88 are distinct scopes. R31's actual trampoline openat ENOENT remains the farther frontier. Blocker: line unchanged; Next moves to a qualified child-only selected-open handoff with measured parent and worker progress. Count0/0: an observer deadline failure before the selected boundary; no original Apple execution, receiving, count or GUI change.

Evidence: [report.json](../../.cache/evidence/native-open-visibility-20261030-r32/report.json); [coordinator-review.json](../../.cache/evidence/native-open-visibility-20261030-r32/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-open-visibility-20261030-r32/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-open-visibility-20261030-r32/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-open-visibility-20261030-r32/coordinator-staged-hook.json).

No new clear follows from a raw-ingress component with no selected Call result inside the no805 frontier, a nonnegative receive branch with raw bytes inside never-counted startup, or an observer deadline before the selected open. Display47 receiving and GUI acceptance do not advance.

## Historical metrics055bcfa scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metrics2d02dc4): Fixed scope ends1782a32064a2eb6366b9d926a02c4e00f4de20e2. In actual commit order integrate five owner results, each zero new/zero cleared: fd37277 (kernel R33 exact debugger readback, selected send56 and boundary JSON read failure before ingress) and5f512d6 (auxiliary R30 restoration controls and self-symlink observer refusal before any parent load), both committed before metrics base2d02dc4, which excluded them; then after metrics base2d02dc4 (not owner progress) 4f3e966 (kernel R34 partial qualification stopped at absent native gcc, controller stopped before any original),8e19c6a (HID R28 selected receive-message syscall47 and caller return12),1782a32 (auxiliary R31 Linux child trampoline open ENOENT then exit126). The committed HID Blocker: line changes once (8e19c6a); the change is a narrower diagnosis inside the held, never-counted backboardd-startup scope and counts zero under the counting rule. Kernel R33 changes Evidence/Next, auxiliary R31 changes Next only, auxiliary R30 and kernel R34 change no Status line. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded: kernel R35, HID R29, auxiliary R32, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through1782a32, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). 5f512d6, measured 2026-10-30: auxiliary R30 makes three controller invocations. The first fails before installation on a cross-filesystem (EXDEV) device rename, the second before container start on artifact-directory permissions; the third passes candidate-start on unchanged fp28p/snapshot764cbe71, authenticates installed host candidate1f9d559c and original trampoline793d78bf in the private same-DMG exposure, attaches the qualified strace route, then fails before load-original because its trace-directory symlink destination equals its existing source. Candidate-start1, parent loads0, genuine-start0, authenticated receiving lsd0: an authored observer interface failure, not the wrapper's errno2 producer; no Linux trampoline exec, missing component, packed reply or directory result. Prefix-mapped adapter/dyld hashes were not captured and cannot be supplied retroactively. Detach/reap and stopped provider bytes/metadata, protected-tree (compare-only) and quiet equality pass; immediate equality fails on retained server23/mldr38 zombies; raw mount equality is false across container restart (recreated pseudo-filesystem device minors) while the explicitly pinned mount-semantics comparison passes; Docker exit137 is forced cleanup. Capture qualification5 (126) and final qualification6 (127, self-symlink fix, never used live) are separate from normal staged hook78; root's later prefix-mapped witness filter fix and its one regression are preparation that needs fresh qualification. Status unchanged. Count0/0: an observer setup failure before any parent load; nothing original runs or passes. 1782a32, measured 2026-10-30: auxiliary R31 makes one controller invocation after strict qualification128 (28 declared/used, zero failures/errors/skips); its staged hook is documentation-only and ran no tests. Candidate-start1 and load-original exit0 give one parent load, but Linux child63 (birth7540791, NSpid63/18; the Linux mldr hosting the numeric wrapper, not Apple launchd_sim or lsd) calls openat(AT_FDCWD) on the expanded absolute trampoline path with O_RDONLY, which returns-1/ENOENT at1793324792.226212, then exits126. No issuing-PC/callsite provenance, failure-time child mount/pid namespace, root or component visibility, Darwin sys_open/read, mldr_path output or helper construction is measured, so no missing component or namespace cause is assigned; original launchd_sim/lsd execution0, genuine-start0, receiving lsd0. Raw and semantic mount equality, providers/metadata, protected trees (compare-only) and quiet state pass in R31 only; this does not retroactively change R30's raw mount inequality. Root's live exact5/note-only scoped diff closes only the review's artifact-only diff gap. Blocker: line unchanged; Next moves to failure-time child namespace/root/component visibility. Count0/0: a host Linux open refusal before any original Apple start, on no committed Blocker: line; nothing passes. Next (committed Status): measure the issuing child's namespace, root and component visibility at its failing original-trampoline open before directory receiving; display47 is no automatic recipient. Auxiliary R32 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | 8e19c6a, measured 2026-10-30: HID R28 exhausts3/3; no replay. Attempt1 (qualification2, 73/18) fails before arming on a shared constant-name collision and attempt2 (qualification3, 74/18) on GDB's missing xsim import path; both raw attachment states remain unknown and both restore configuration17 with idle checks. Attempt3 (final qualification6, 74 tests/all18 inputs, zero failures/errors/skips, read-only exports) authenticates original backboardd55816/birth7399271/NSpid5715 (f4e3c56c) and mapped Darling host dyld d4d4ccae: actual hardware CALL0x105087, SYSCALL0xea749 and caller return0x10508c join by thread, SP/RBP and lifetime. Entry RAX47 (recvmsg) has RDI1023/RSI0x7fffffdff9f8 and RDX/R10/R8/R9 zero; the caller observes RAX12. The entry-SP return cell was checked by qualified code but its bytes were not retained, and full pre-syscall stub bytes are not emitted; the .018645658s interval includes debugger stops and is not latency. No reply/header decode, executed branch, following loader operation, Apple main/startup, HID or GUI result. Container-controls7 and normal staged hook67 are separate scopes from final74/18; four forced survivor kills remain forced cleanup. The Blocker: line moves from the Apple-loader isUniversal sample to the host receive-message syscall returning12, with the following loader operation and main/startup unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes. Next (committed Status): qualify the receive-message caller's next branch and matched reply header before another original capture. HID R29 output is excluded here. |
| Kernel no805 | fd37277, measured 2026-10-30: kernel R33 closes1/3; no replay. Exact owned container GDB15.1 reproduces R32's unquoted nested-type error under explicit C; whole-name quoting, cached Type objects and explicit C++ succeed (R32's unsaved language state is not recovered). Frozen server71be144d passes the exact Call/MachMsgOverwrite/Message layouts, method/D2 symbols and recvmmsg/syscallReturn sites; strict suite-v1 52/all14 (zero skips) and actual-container exact-debugger fixtures3 pass. In the one original attempt, server24/birth7369268 authenticates the layouts and eight live sites and arms; selected original launchctl guest47/Linux177/birth7378681 publishes a one-use pre-send receipt naming fd1023/socket13801560 and its sendmsg returns56. The receiver's boundary readback then fails JSON decoding at line1/column1 and detaches at140.385153s; the failed-read bytes, exception class and traceback were not retained, and non-atomic publication is a source-supported inference only. No raw backend ingress, returned credentials, selected Call operation/return/reply, transaction join (false), queue-to-Call or TLS binding,805 or helper completion. Root later adds closed-temporary plus atomic no-clobber publication for readiness and pre-send, one-read byte/digest provenance, failed-JSON retention and a configured-container/host-symbol test portability fix: preparation no original used. Both failed normal52 hooks (configured-container bypass; then native nm absence and the real rendezvous JSON failure) are retained; normal staged hook57 on the root-fixed bytes is separate from strict52/all14 and fixture3. Blocker: line unchanged; Evidence/Next move to R33. Count0/0: a repeated selected send with the observer's boundary reader failing before ingress, inside the held no805 frontier; not a distinct runtime obstacle or a counted clear. 4f3e966, measured 2026-10-30: kernel R34 closes as a stopped partial qualification; no replay. On committed fd37277 bytes, strict suite-v1 57/all14 (zero failures/errors/skips), the exact native debugger file-only check and two native signal/trap/fault/backend fixtures pass; the required selected native rendezvous fails because the selected client fixture invokes gcc, which is absent in the native container. The controller was started before that final required check (an ordering error) and stopped during candidate startup; the candidate-start receipt is absent and its result unknown. Original parent launches0 and attachments0; no backend readiness, complete readiness/pre-send publication or raw ingress. Inner measurement137 and outer restoration0 are separate. Independent stopped provider/account/marker/dependency restoration passes; the incomplete42-entry attachment census and temporary installation remain explicit limits. Root later routes the selected client through the host-built source/binary-pinned fixture cache with host symbol metadata (two FixtureCacheTests regressions): preparation that requires every qualification to finish on final bytes before any controller. Strict57 and normal staged hook35 are separate scopes. Status unchanged. Count0/0: a qualification/readiness failure before any original; not a runtime obstacle or a counted clear. Next (committed Status): qualify complete one-use pre-send boundary publication and receiver readback after the receiver's JSON decode failure, then measure the original child's raw backend ingress. Kernel R35 output is excluded here. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## Kernel R33 exact debugger readback and boundary reader failure, 2026-10-30

fd37277, measured 2026-10-30: kernel R33 closes1/3; no replay. Exact owned container GDB15.1 reproduces R32's unquoted nested-type error under explicit C; whole-name quoting, cached Type objects and explicit C++ succeed (R32's unsaved language state is not recovered). Frozen server71be144d passes the exact Call/MachMsgOverwrite/Message layouts, method/D2 symbols and recvmmsg/syscallReturn sites; strict suite-v1 52/all14 (zero skips) and actual-container exact-debugger fixtures3 pass. In the one original attempt, server24/birth7369268 authenticates the layouts and eight live sites and arms; selected original launchctl guest47/Linux177/birth7378681 publishes a one-use pre-send receipt naming fd1023/socket13801560 and its sendmsg returns56. The receiver's boundary readback then fails JSON decoding at line1/column1 and detaches at140.385153s; the failed-read bytes, exception class and traceback were not retained, and non-atomic publication is a source-supported inference only. No raw backend ingress, returned credentials, selected Call operation/return/reply, transaction join (false), queue-to-Call or TLS binding,805 or helper completion. Root later adds closed-temporary plus atomic no-clobber publication for readiness and pre-send, one-read byte/digest provenance, failed-JSON retention and a configured-container/host-symbol test portability fix: preparation no original used. Both failed normal52 hooks (configured-container bypass; then native nm absence and the real rendezvous JSON failure) are retained; normal staged hook57 on the root-fixed bytes is separate from strict52/all14 and fixture3. Blocker: line unchanged; Evidence/Next move to R33. Count0/0: a repeated selected send with the observer's boundary reader failing before ingress, inside the held no805 frontier; not a distinct runtime obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-exact-debugger-readback-20261030-r33/coordinator-staged-hook.json).

## Auxiliary R30 restoration controls and pre-parent observer refusal, 2026-10-30

5f512d6, measured 2026-10-30: auxiliary R30 makes three controller invocations. The first fails before installation on a cross-filesystem (EXDEV) device rename, the second before container start on artifact-directory permissions; the third passes candidate-start on unchanged fp28p/snapshot764cbe71, authenticates installed host candidate1f9d559c and original trampoline793d78bf in the private same-DMG exposure, attaches the qualified strace route, then fails before load-original because its trace-directory symlink destination equals its existing source. Candidate-start1, parent loads0, genuine-start0, authenticated receiving lsd0: an authored observer interface failure, not the wrapper's errno2 producer; no Linux trampoline exec, missing component, packed reply or directory result. Prefix-mapped adapter/dyld hashes were not captured and cannot be supplied retroactively. Detach/reap and stopped provider bytes/metadata, protected-tree (compare-only) and quiet equality pass; immediate equality fails on retained server23/mldr38 zombies; raw mount equality is false across container restart (recreated pseudo-filesystem device minors) while the explicitly pinned mount-semantics comparison passes; Docker exit137 is forced cleanup. Capture qualification5 (126) and final qualification6 (127, self-symlink fix, never used live) are separate from normal staged hook78; root's later prefix-mapped witness filter fix and its one regression are preparation that needs fresh qualification. Status unchanged. Count0/0: an observer setup failure before any parent load; nothing original runs or passes.

Evidence: [report.json](../../.cache/evidence/native-parent-exec-path-20261030-r30/report.json); [coordinator-review.json](../../.cache/evidence/native-parent-exec-path-20261030-r30/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-parent-exec-path-20261030-r30/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-parent-exec-path-20261030-r30/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-parent-exec-path-20261030-r30/coordinator-staged-hook.json).

## Kernel R34 partial qualification and native readiness stop, 2026-10-30

4f3e966, measured 2026-10-30: kernel R34 closes as a stopped partial qualification; no replay. On committed fd37277 bytes, strict suite-v1 57/all14 (zero failures/errors/skips), the exact native debugger file-only check and two native signal/trap/fault/backend fixtures pass; the required selected native rendezvous fails because the selected client fixture invokes gcc, which is absent in the native container. The controller was started before that final required check (an ordering error) and stopped during candidate startup; the candidate-start receipt is absent and its result unknown. Original parent launches0 and attachments0; no backend readiness, complete readiness/pre-send publication or raw ingress. Inner measurement137 and outer restoration0 are separate. Independent stopped provider/account/marker/dependency restoration passes; the incomplete42-entry attachment census and temporary installation remain explicit limits. Root later routes the selected client through the host-built source/binary-pinned fixture cache with host symbol metadata (two FixtureCacheTests regressions): preparation that requires every qualification to finish on final bytes before any controller. Strict57 and normal staged hook35 are separate scopes. Status unchanged. Count0/0: a qualification/readiness failure before any original; not a runtime obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-complete-publication-20261030-r34/coordinator-staged-hook.json).

## HID R28 selected receive-message syscall and caller return, 2026-10-30

8e19c6a, measured 2026-10-30: HID R28 exhausts3/3; no replay. Attempt1 (qualification2, 73/18) fails before arming on a shared constant-name collision and attempt2 (qualification3, 74/18) on GDB's missing xsim import path; both raw attachment states remain unknown and both restore configuration17 with idle checks. Attempt3 (final qualification6, 74 tests/all18 inputs, zero failures/errors/skips, read-only exports) authenticates original backboardd55816/birth7399271/NSpid5715 (f4e3c56c) and mapped Darling host dyld d4d4ccae: actual hardware CALL0x105087, SYSCALL0xea749 and caller return0x10508c join by thread, SP/RBP and lifetime. Entry RAX47 (recvmsg) has RDI1023/RSI0x7fffffdff9f8 and RDX/R10/R8/R9 zero; the caller observes RAX12. The entry-SP return cell was checked by qualified code but its bytes were not retained, and full pre-syscall stub bytes are not emitted; the .018645658s interval includes debugger stops and is not latency. No reply/header decode, executed branch, following loader operation, Apple main/startup, HID or GUI result. Container-controls7 and normal staged hook67 are separate scopes from final74/18; four forced survivor kills remain forced cleanup. The Blocker: line moves from the Apple-loader isUniversal sample to the host receive-message syscall returning12, with the following loader operation and main/startup unobserved. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-selected-syscall-20261030-r28/coordinator-staged-hook.json).

## Auxiliary R31 Linux trampoline open refusal, 2026-10-30

1782a32, measured 2026-10-30: auxiliary R31 makes one controller invocation after strict qualification128 (28 declared/used, zero failures/errors/skips); its staged hook is documentation-only and ran no tests. Candidate-start1 and load-original exit0 give one parent load, but Linux child63 (birth7540791, NSpid63/18; the Linux mldr hosting the numeric wrapper, not Apple launchd_sim or lsd) calls openat(AT_FDCWD) on the expanded absolute trampoline path with O_RDONLY, which returns-1/ENOENT at1793324792.226212, then exits126. No issuing-PC/callsite provenance, failure-time child mount/pid namespace, root or component visibility, Darwin sys_open/read, mldr_path output or helper construction is measured, so no missing component or namespace cause is assigned; original launchd_sim/lsd execution0, genuine-start0, receiving lsd0. Raw and semantic mount equality, providers/metadata, protected trees (compare-only) and quiet state pass in R31 only; this does not retroactively change R30's raw mount inequality. Root's live exact5/note-only scoped diff closes only the review's artifact-only diff gap. Blocker: line unchanged; Next moves to failure-time child namespace/root/component visibility. Count0/0: a host Linux open refusal before any original Apple start, on no committed Blocker: line; nothing passes.

Evidence: [report.json](../../.cache/evidence/native-parent-exec-path-20261030-r31/report.json); [coordinator-review.json](../../.cache/evidence/native-parent-exec-path-20261030-r31/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-parent-exec-path-20261030-r31/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-parent-exec-path-20261030-r31/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-parent-exec-path-20261030-r31/coordinator-staged-hook.json).

No new clear follows from a repeated selected send whose observer boundary read fails before ingress, an observer setup failure before any parent load, a qualification stop before any original, a host receive-message return inside never-counted startup, or a Linux trampoline open refusal before original start. Display47 receiving and GUI acceptance do not advance.

## Historical metrics2d02dc4 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metrics96e5111): Fixed scope ends70b9a02274a3748cebabdd4e8851a23545f5e036. In actual commit order integrate four owner results, each zero new/zero cleared: 029d5b5 (kernel R31 qualified receive continuation with the original receive pending; committed before metrics base96e5111, which excluded it), then after metrics base96e5111 (not owner progress) c96e483 (HID R27 Apple loader PC, host syscall unobserved),0ea8e96 (auxiliary R29 private runtime exposure and parent exec errno2),70b9a02 (kernel R32 selected backend debugger readiness failure). The committed HID Blocker: line changes once (c96e483); the change is a narrower diagnosis inside the held, never-counted backboardd-startup scope and counts zero under the counting rule. Kernel R31 and R32 change Evidence/Next only; auxiliary R29 changes no Status line. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded: kernel R33 (strict52 and later), auxiliary R30, HID R28, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through70b9a02, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). 0ea8e96, measured 2026-10-30: auxiliary R29 uses one parent load: candidate-start0/load-original0, original launchd_sim is absent at the inherited two-second check, and the fresh numeric wrapper's751-byte stdout suffix ends exec_failed errno=2 after the server log shows successful vchroot expansion of the private trampoline path. Genuine-start0 and authenticated receiving lsd0 (receiving runs0/3 used). The raw failing operation, missing path component, installed-live and mapped-candidate hashes remain unmeasured; no packed reply, directory return or continuation follows. The private same-DMG apfs-fuse ro,allow_other exposure (daemon19) and its unwind are scoped successes; immediate restoration equality fails only on darlingserver23/mldr38 entries, while final settled accepted equality passes (gc2p/host7c5938c5, distinct from rollback65425a4d). The historical inner restore write has a server/loader quiet guard but no all-write gdb/tracer barrier, and independent recovery repairs metadata only when content differs: unqualified restoration gaps, not evidence of a live overwrite. Capture qualification6 (121, controller efe45497/test a54e63a1), final qualification7 (122, e834a04b/594e0c3a) and normal staged hook130 are separate scopes; none proves a broad suite. Root corrections: owner note preimage4054221a gains the review section; owner test594e0c3a loses one EOF blank line. Status unchanged. Count0/0: the exec errno2 is a host wrapper/loader path refusal before any genuine original start, its failing operation is unlocated and it is on no committed Blocker: line; nothing passes. Next (committed note): isolate the numeric wrapper's fresh ENOENT resolving/executing the private original trampoline, after qualifying the strict restoration barrier and metadata-only recovery, before another receiving original; display47 is no automatic recipient. Auxiliary R30 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | c96e483, measured 2026-10-30: HID R27 closes1/3 with no replay; R26 stays closed2/3. After qualification2 (71 tests/all18 inputs, zero failures/errors/skips/unused; the first launcher's output-name collision refusal and a preliminary31-test targeted run are preparation), original backboardd49418/birth7170678/NSpid5336 is sampled at Apple dyld_sim (45e2b52a) PC0x75fa63776897, preferred VM0x4f897 = mach_o::Universal::isUniversal+19, with orig_rax-1 and RAX0: not the requested host _linux_syscall boundary, so no syscall number, arguments, result or normal return is identified. RSP=RBP and [rbp+8] maps to compatibleSlice+71 (VM0x2fb55), whose static CALL targets isUniversal: a frame-consistent caller candidate without live caller-site bytes or authenticated unwind. Remote group reap is registration+38.893976s (independent live detach/reap check39.053792s/240); four forced survivor kills remain forced cleanup, not natural shutdown; configuration17 equality, providers10 and idle restoration pass in retained receipts. Normal staged hook64 is separate from strict71/18. The Blocker: line moves from host dyld sampling to the process sampled in Apple's simulator loader at Universal::isUniversal with no host syscall or authenticated caller identified. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; no failing original operation, Apple main/startup, HID or GUI result is measured and nothing passes. Next (committed Status): qualify a site-selected syscall-entry observer with known argument and caller controls before another original sample. HID R28 output is excluded here. |
| Kernel no805 | 029d5b5, measured 2026-10-30: kernel R31 closes2/3; no unchanged timing replay. Fresh strict suite2 (47 tests/all14 inputs) qualifies attempt1, which selects original launchctl guest45/Linux173/birth7063988, but child GDB never launches: the169232-byte image configuration hits E2BIG before attachment (controller exit0 is not a client return). A SHA-256-checked configuration file replaces the oversized environment; fresh strict suite3 (48/all14, zero skips) qualifies attempt2, which selects original launchctl guest45/Linux173/birth7101750 (Apple image def78b103; Linux mldr c14abf16 is separate) at notify API37/transport38. Authenticated sendmsg46 returns signed56 on fd1023; the same-fd recvmsg47 is pending24.003657s at detach (child observation37.316450s is separate). No receive/transport/API return, received payload/control, server transaction/delivery, backend cause or805 follows; the qualified saved-return handoff is a fixture capability, not an original completion. Strict47/48/all14 differ from normal staged hook43; strict1 (47) refused after sources changed and was never used to launch; initial qualification source drift and preparation provenance remain limits. Blocker: line unchanged; Evidence/Next move to R31. Count0/0: a repeated send component with the receive still pending inside the held no805 frontier, not a distinct obstacle or a counted clear. 70b9a02, measured 2026-10-30: kernel R32 closes1/3; no replay. Fresh strict suite1 (51 tests/all14 declared and used, zero skips/errors/failures) qualifies synthetic multithread Unix-datagram backend/client fixtures, not this container's debugger. The receiver attaches to owned xsim-native server PID24/birth7279433/image71be144d, verifies five legacy sites and the base Call layout, then container GDB refuses `ptype /o DarlingServer::Call::MachMsgOverwrite` with `No type "Call" within class or namespace "DarlingServer".` (17 receiver events); it detaches after1.111289s, never armed or backend-ready. Inner measurement exits1 (observer exited before arming); outer restoration exit0/113.490126s is not observation success. No selected original child is launched or attached; no fresh send, backend ingress, Call operation, return, completion or805. The exception's cause is undiagnosed; exact ELF static layouts (base Call208, MachMsgOverwrite264) and synthetic fixtures do not authenticate the live debugger interface, queue-to-Call ownership, TLS active-Call binding or ingress. Strict51/all14 and normal staged hook51 are separate scopes despite equal counts; backend-tests1..7 preparation failures are retained. Blocker: line unchanged; Evidence/Next move to R32. Count0/0: an observer readiness failure before any original capture, not a runtime obstacle or a counted clear. Next (committed Status): qualify the container debugger's nested MachMsgOverwrite type readback before the selected backend observer can arm and measure original ingress. Kernel R33 (strict52 and later) is excluded here. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## Kernel R31 qualified continuation and pending original receive, 2026-10-30

029d5b5, measured 2026-10-30: kernel R31 closes2/3; no unchanged timing replay. Fresh strict suite2 (47 tests/all14 inputs) qualifies attempt1, which selects original launchctl guest45/Linux173/birth7063988, but child GDB never launches: the169232-byte image configuration hits E2BIG before attachment (controller exit0 is not a client return). A SHA-256-checked configuration file replaces the oversized environment; fresh strict suite3 (48/all14, zero skips) qualifies attempt2, which selects original launchctl guest45/Linux173/birth7101750 (Apple image def78b103; Linux mldr c14abf16 is separate) at notify API37/transport38. Authenticated sendmsg46 returns signed56 on fd1023; the same-fd recvmsg47 is pending24.003657s at detach (child observation37.316450s is separate). No receive/transport/API return, received payload/control, server transaction/delivery, backend cause or805 follows; the qualified saved-return handoff is a fixture capability, not an original completion. Strict47/48/all14 differ from normal staged hook43; strict1 (47) refused after sources changed and was never used to launch; initial qualification source drift and preparation provenance remain limits. Blocker: line unchanged; Evidence/Next move to R31. Count0/0: a repeated send component with the receive still pending inside the held no805 frontier, not a distinct obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-receive-continuation-20261030-r31/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-receive-continuation-20261030-r31/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-receive-continuation-20261030-r31/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-receive-continuation-20261030-r31/coordinator-staged-hook.json).

## HID R27 Apple loader PC without host syscall, 2026-10-30

c96e483, measured 2026-10-30: HID R27 closes1/3 with no replay; R26 stays closed2/3. After qualification2 (71 tests/all18 inputs, zero failures/errors/skips/unused; the first launcher's output-name collision refusal and a preliminary31-test targeted run are preparation), original backboardd49418/birth7170678/NSpid5336 is sampled at Apple dyld_sim (45e2b52a) PC0x75fa63776897, preferred VM0x4f897 = mach_o::Universal::isUniversal+19, with orig_rax-1 and RAX0: not the requested host _linux_syscall boundary, so no syscall number, arguments, result or normal return is identified. RSP=RBP and [rbp+8] maps to compatibleSlice+71 (VM0x2fb55), whose static CALL targets isUniversal: a frame-consistent caller candidate without live caller-site bytes or authenticated unwind. Remote group reap is registration+38.893976s (independent live detach/reap check39.053792s/240); four forced survivor kills remain forced cleanup, not natural shutdown; configuration17 equality, providers10 and idle restoration pass in retained receipts. Normal staged hook64 is separate from strict71/18. The Blocker: line moves from host dyld sampling to the process sampled in Apple's simulator loader at Universal::isUniversal with no host syscall or authenticated caller identified. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; no failing original operation, Apple main/startup, HID or GUI result is measured and nothing passes.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-syscall-state-20261030-r27/coordinator-staged-hook.json).

## Auxiliary R29 private exposure and parent exec errno2, 2026-10-30

0ea8e96, measured 2026-10-30: auxiliary R29 uses one parent load: candidate-start0/load-original0, original launchd_sim is absent at the inherited two-second check, and the fresh numeric wrapper's751-byte stdout suffix ends exec_failed errno=2 after the server log shows successful vchroot expansion of the private trampoline path. Genuine-start0 and authenticated receiving lsd0 (receiving runs0/3 used). The raw failing operation, missing path component, installed-live and mapped-candidate hashes remain unmeasured; no packed reply, directory return or continuation follows. The private same-DMG apfs-fuse ro,allow_other exposure (daemon19) and its unwind are scoped successes; immediate restoration equality fails only on darlingserver23/mldr38 entries, while final settled accepted equality passes (gc2p/host7c5938c5, distinct from rollback65425a4d). The historical inner restore write has a server/loader quiet guard but no all-write gdb/tracer barrier, and independent recovery repairs metadata only when content differs: unqualified restoration gaps, not evidence of a live overwrite. Capture qualification6 (121, controller efe45497/test a54e63a1), final qualification7 (122, e834a04b/594e0c3a) and normal staged hook130 are separate scopes; none proves a broad suite. Root corrections: owner note preimage4054221a gains the review section; owner test594e0c3a loses one EOF blank line. Status unchanged. Count0/0: the exec errno2 is a host wrapper/loader path refusal before any genuine original start, its failing operation is unlocated and it is on no committed Blocker: line; nothing passes.

Evidence: [report.json](../../.cache/evidence/native-fullpath-private-runtime-20261030-r29/report.json); [coordinator-review.json](../../.cache/evidence/native-fullpath-private-runtime-20261030-r29/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-fullpath-private-runtime-20261030-r29/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-fullpath-private-runtime-20261030-r29/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-private-runtime-20261030-r29/coordinator-staged-hook.json).

## Kernel R32 selected backend debugger readiness failure, 2026-10-30

70b9a02, measured 2026-10-30: kernel R32 closes1/3; no replay. Fresh strict suite1 (51 tests/all14 declared and used, zero skips/errors/failures) qualifies synthetic multithread Unix-datagram backend/client fixtures, not this container's debugger. The receiver attaches to owned xsim-native server PID24/birth7279433/image71be144d, verifies five legacy sites and the base Call layout, then container GDB refuses `ptype /o DarlingServer::Call::MachMsgOverwrite` with `No type "Call" within class or namespace "DarlingServer".` (17 receiver events); it detaches after1.111289s, never armed or backend-ready. Inner measurement exits1 (observer exited before arming); outer restoration exit0/113.490126s is not observation success. No selected original child is launched or attached; no fresh send, backend ingress, Call operation, return, completion or805. The exception's cause is undiagnosed; exact ELF static layouts (base Call208, MachMsgOverwrite264) and synthetic fixtures do not authenticate the live debugger interface, queue-to-Call ownership, TLS active-Call binding or ingress. Strict51/all14 and normal staged hook51 are separate scopes despite equal counts; backend-tests1..7 preparation failures are retained. Blocker: line unchanged; Evidence/Next move to R32. Count0/0: an observer readiness failure before any original capture, not a runtime obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-selected-backend-20261030-r32/coordinator-staged-hook.json).

No new clear follows from a repeated send component with the receive pending, an Apple-loader PC without a host syscall, a host wrapper exec errno2 before genuine original start, or a debugger readiness failure. Display47 receiving and GUI acceptance do not advance.

## Historical metrics96e5111 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metrics17a98bb): Fixed scope endscd187fc0b8134a71a2399fd8147967c7bff80d88. In actual commit order integrate six owner results, each zero new/zero cleared: ebedb92 (auxiliary R26 partial map comparison, preparation),8c83502 (HID R25 original marker absence), then after metrics base17a98bb (not owner progress) e535dce (kernel R30 send56/pending receive),e4e682c (auxiliary R27 complete offline comparison and AUX48 freeze, preparation),b97a0c7 (auxiliary R28 receiving preflight refusal, zero originals),cd187fc (HID R26 authenticated startup current PC). The committed HID Blocker: line changes twice (8c83502, cd187fc); each change is a narrower diagnosis inside the held, never-counted backboardd-startup scope and counts zero under the counting rule. Kernel R30 and auxiliary R27 change Evidence/Next only; ebedb92 and b97a0c7 change no Status line. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded: kernel R31 (029d5b5, committed after this fixed scope and not ingested), auxiliary R29 and HID R27 outputs, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception; it grants no broader fallback. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies throughcd187fc, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). Through cd187fc only preparation: R26 partial map comparison (ebedb92), R27 complete offline comparison and frozen AUX48 764cbe71 without installed clear (e4e682c), R28 receiving preflight EACCES13 with zero originals (b97a0c7). Next: the root-granted private same-DMG read-only runtime exposure, then the qualified frozen-provider receiving transaction and original lsd consuming the packed reply; display47 is no automatic recipient. Auxiliary R29 output is excluded here. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | 8c83502, measured 2026-10-30: HID R25 closes1/3 as a bounded absence. Original backboardd36225/birth6883850 is present in the owned container census; its fresh suffix has starting/setiopolicy/workq diagnostics but no main-display marker, so no original attachment or current-PC capture occurs. The final census hits the absolute deadline; cleanup starts registration+240.003855270s, a scheduling overrun retained as failure, not grace; controller exit1 in300.255529s inside410. Original qualification3 (68 tests/18 inputs, observer082ff4b4) and final corrected qualification4 (68/18, observer a930bc2f) are different sources; the final complete real-container intervals0.809379/2.157343/2.773599s (smallest margin0.044239s, no worst-case guarantee) are later scope and ran on no original. Normal staged hook61 is separate. Unregister0/unload0; six forced survivor kills/zombies are not natural shutdown; independent idle/provider/configuration restoration passes. The Blocker: line moves from no startup-complete diagnostic to process present without a fresh main-display marker and uncaptured current PCs (root correction: present, not started). Count0/0: a narrower bounded absence inside the held, never-counted backboardd-startup scope; no failing original operation or backend is measured and nothing passes. This reconciliation rehashes all5826 evidence-hash entries once (the root review had rehashed5423 selected). cd187fc, measured 2026-10-30: HID R26 closes2/3. Attempt1 under qualification5 (68/18) refuses before attachment because the gate wrongly equated the container observer namespace with Darling's nested original namespace; no PCs. Corrected qualification6 (68/18, zero failures/errors/skips) precedes attempt2, whose authenticated original backboardd47182/birth7036145/NSpid5154 samples one current thread at RIP0x70693eb0874b in Darling host dyld d4d4ccae, file/VM0xea74b =_linux_syscall+9, the ret after syscall: a syscall boundary, not a normal return; no syscall number, arguments, latency, cause, Apple main/startup, HID or GUI follows. The raw stack word maps to static receive-message call0x105087/return0x10508c with stored number0x2f (47): a static recvmsg candidate, not a measured recvmsg. Independent same-live-birth one-task detach/reap completes40.188131s after registration; each attempt keeps four forced kills. Normal staged hook61 is separate. The Blocker: line moves to the authenticated process sampling Darling host dyld with Apple main/startup and its next operation unmeasured. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes. |
| Kernel no805 | e535dce, measured 2026-10-30: kernel R30 closes2/3. Attempt1 exhausts the existing145-second child selection bound (145.229029s,1999 no-joined-spawn/705 samples) and attaches no returned child. Attempt2, after fresh strict suite6 (47 tests/all14 inputs; suite5 likewise preceded attempt1), selects original launchctl guest46/Linux173/birth6933658 (Apple image def78b103; Linux mldr c14abf16 is separate). Authenticated sendmsg46 enters0x6a85c at1793318797.335145 on fd1023/socket13073884 with a raw56-byte RPC (first fields38/46/46/2) to the110-byte named peer fir5p/.darlingserver.sock; the paired0x6a861 return at1793318797.3359048 is signed56. Same-fd recvmsg47 enters0x6a8d7 at1793318797.3644187 with48-byte iovec and24-byte control capacity and is pending at detach1793318816.7998316: entry-to-detach19.435413s versus full capture36.424139s. No server delivery/transaction, received payload, receive/transport/API return or805 follows. Strict47/all14 fresh before each attempt differs from normal staged hook42. The overwritten first strict diagnostics (outer-output basename collision) and the reconstructed initial observer/test identity remain preparation gaps. Blocker: line unchanged; Evidence/Next move to R30. Count0/0: a completed send component inside the held no805 frontier, not a distinct obstacle or a counted clear. Kernel R31 receive-to-continuation (029d5b5) is committed after this fixed scope and is excluded. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## HID R25 original marker absence, 2026-10-30

8c83502, measured 2026-10-30: HID R25 closes1/3 as a bounded absence. Original backboardd36225/birth6883850 is present in the owned container census; its fresh suffix has starting/setiopolicy/workq diagnostics but no main-display marker, so no original attachment or current-PC capture occurs. The final census hits the absolute deadline; cleanup starts registration+240.003855270s, a scheduling overrun retained as failure, not grace; controller exit1 in300.255529s inside410. Original qualification3 (68 tests/18 inputs, observer082ff4b4) and final corrected qualification4 (68/18, observer a930bc2f) are different sources; the final complete real-container intervals0.809379/2.157343/2.773599s (smallest margin0.044239s, no worst-case guarantee) are later scope and ran on no original. Normal staged hook61 is separate. Unregister0/unload0; six forced survivor kills/zombies are not natural shutdown; independent idle/provider/configuration restoration passes. The Blocker: line moves from no startup-complete diagnostic to process present without a fresh main-display marker and uncaptured current PCs (root correction: present, not started). Count0/0: a narrower bounded absence inside the held, never-counted backboardd-startup scope; no failing original operation or backend is measured and nothing passes. This reconciliation rehashes all5826 evidence-hash entries once (the root review had rehashed5423 selected).

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-material-controls-20261030-r25/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-material-controls-20261030-r25/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-material-controls-20261030-r25/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-material-controls-20261030-r25/coordinator-staged-hook.json).

## Kernel R30 selected send56 and pending receive, 2026-10-30

e535dce, measured 2026-10-30: kernel R30 closes2/3. Attempt1 exhausts the existing145-second child selection bound (145.229029s,1999 no-joined-spawn/705 samples) and attaches no returned child. Attempt2, after fresh strict suite6 (47 tests/all14 inputs; suite5 likewise preceded attempt1), selects original launchctl guest46/Linux173/birth6933658 (Apple image def78b103; Linux mldr c14abf16 is separate). Authenticated sendmsg46 enters0x6a85c at1793318797.335145 on fd1023/socket13073884 with a raw56-byte RPC (first fields38/46/46/2) to the110-byte named peer fir5p/.darlingserver.sock; the paired0x6a861 return at1793318797.3359048 is signed56. Same-fd recvmsg47 enters0x6a8d7 at1793318797.3644187 with48-byte iovec and24-byte control capacity and is pending at detach1793318816.7998316: entry-to-detach19.435413s versus full capture36.424139s. No server delivery/transaction, received payload, receive/transport/API return or805 follows. Strict47/all14 fresh before each attempt differs from normal staged hook42. The overwritten first strict diagnostics (outer-output basename collision) and the reconstructed initial observer/test identity remain preparation gaps. Blocker: line unchanged; Evidence/Next move to R30. Count0/0: a completed send component inside the held no805 frontier, not a distinct obstacle or a counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-selected-send-route-20261030-r30/coordinator-staged-hook.json).

## HID R26 startup current PC in host dyld, 2026-10-30

cd187fc, measured 2026-10-30: HID R26 closes2/3. Attempt1 under qualification5 (68/18) refuses before attachment because the gate wrongly equated the container observer namespace with Darling's nested original namespace; no PCs. Corrected qualification6 (68/18, zero failures/errors/skips) precedes attempt2, whose authenticated original backboardd47182/birth7036145/NSpid5154 samples one current thread at RIP0x70693eb0874b in Darling host dyld d4d4ccae, file/VM0xea74b =_linux_syscall+9, the ret after syscall: a syscall boundary, not a normal return; no syscall number, arguments, latency, cause, Apple main/startup, HID or GUI follows. The raw stack word maps to static receive-message call0x105087/return0x10508c with stored number0x2f (47): a static recvmsg candidate, not a measured recvmsg. Independent same-live-birth one-task detach/reap completes40.188131s after registration; each attempt keeps four forced kills. Normal staged hook61 is separate. The Blocker: line moves to the authenticated process sampling Darling host dyld with Apple main/startup and its next operation unmeasured. Count0/0: a narrower diagnosis inside the held, never-counted backboardd-startup scope; nothing passes.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/coordinator-review.json); [dyld-site-analysis.md](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/dyld-site-analysis.md); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-startup-census-20261030-r26/coordinator-staged-hook.json).

## Auxiliary preparation after5e007ba, 2026-10-30

Zero originals and zero count each; none is original runtime progress.

- ebedb92 auxiliary R26: partial object-qualified map comparison, preparation only, zero originals. Two diagnostic same-input links reproduce old f2ef2d5f and candidate1f9d559c; 462 atoms from47 byte-identical objects,1300 changed relocation fields,337 pointer records and104 unwind entries pass scoped checks, but complete_pair_passed=false: whole-image load-command/linkedit/residual coverage, the changed filesystem contract and the freeze API remained unimplemented. No freeze, snapshot, install or receiving; no wrong target or unrecoverable mapping was observed. Targeted66 and normal staged hook81 are separate scopes. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-map-comparison-20261030-r26/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-map-comparison-20261030-r26/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-map-comparison-20261030-r26/coordinator-staged-hook.json).
- e4e682c auxiliary R27: complete offline paired comparison e50056d1 with zero unknown spans:462 atoms/3991 relocation fields,542 section spans per image,337 pointers,104 unwind entries and dyld streams187 rebases/16 binds/104 lazy/0 weak/180 exports. Frozen AUX48 snapshot764cbe71 holds846 read-only payloads with exactly five replacements (pair1f9d559c/7f2e377b, filesystem source8dde88bb/object cdb2e2cd/build record); the other841 equal rollback65425a4d. Offline preparation only: no original, no installed clear, no display47 handoff, no guest FSID. Builder28, packing/common/volume9/9/24 and ten real refusals are separate from normal staged hook81. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-complete-comparison-20261030-r27/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-complete-comparison-20261030-r27/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-complete-comparison-20261030-r27/coordinator-staged-hook.json).
- b97a0c7 auxiliary R28: originals0/3. The root receiving preflight gets EACCES13 opening original lsd through the existing UID1000 host-runtime FUSE connection mounted without allow_other, before any original launch, provider install or prefix creation (fp28p uncreated): a host runtime-exposure prerequisite refusal, not an obstacle an original Apple binary hit. Accepted gc2p/host adapter7c5938c5 is captured and independently restored, distinct from candidate rollback65425a4d. Preflight observer qualification4 (103 component tests) and normal staged hook110 are separate scopes and qualify no complete receiving transaction. Root's later private same-DMG read-only FUSE fallback grant is context, not original progress; the original packed reply remains unmeasured. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-receiving-20261030-r28/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-receiving-20261030-r28/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-receiving-20261030-r28/coordinator-staged-hook.json).

No new clear follows from an uncounted bounded absence, a component send, a host-dyld current PC, an offline freeze or a host-exposure preflight refusal. Display47 receiving and GUI acceptance do not advance.

## Historical metrics17a98bb scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30 (after metricsb1f6fa7): Fixed scope ends5e007ba9bc2b94a23bf92feb69ba62ebbfb4b62e. In commit order integrate three measured results:0ccf412 (HID R22),a583b1b (kernel R27),5e007ba (kernel R29), each zero new/zero cleared. Eight intervening commits are preparation or context only, with zero originals and zero count:1cf1d8e (auxiliary FULLPATH R22 source),3a90ffd (capacity record),6376c5c (auxiliary R23 sealed inputs),4280653 (HID R23 host deadline),1943758 (auxiliary R24 offline baseline),ab94149 (kernel R28 static boundaries),a8394de (HID R24 synthetic container timing),1e651f0 (auxiliary R25 offline baseline). No committed Blocker: line changed. Counts stay75/63/12 across19 daily rows; October30 stays0/0, CSV unchanged, GUI0/4. Excluded from this fixed scope: later auxiliary R26 preparation ebedb923 and HID R25 result8c83502, returned kernel R30, every later owner result and all uncommitted owner source/output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Claude Opus5.5 (claude-opus-5-5, high effort, normal speed, fastMode:false) performs this blocker-only update under the user's narrow exception. The2026-10-29T23:30Z capacity reset has elapsed and grants nothing broader. Technical owners and reviews stay Codex; the saved GLM restriction and all provider stops remain. Historical routing below is retained as dated history.

## Current dependencies through5e007ba, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0 R21 count decision is unchanged (history below). Since852e0a6 only preparation: R22 source, R23 sealed inputs, R24 failed offline full-byte gate explained by basename UUIDs, R25 byte-identical historical-basename baseline with candidate1f9d559c/7f2e377b unfrozen (54 gaps/329 unknown spans/522 proved fields). Later R26 comparison preparation ebedb923 remains outside this fixed scope. Next: complete typed comparison and an independently verified AUX48 snapshot before any separate receiving grant; display47 is no automatic recipient. |
| Display diagnosticd | No display result after06706c7; the R18 payload-collision hold and its count0/0 are unchanged (history below). |
| HID startup | 0ccf412, measured 2026-10-30: HID R22 closes1/3 as a failure checkpoint. One original attempt registers0 with both genuine flags1; the prelaunch cursor (device58/inode168040485/offset10154) yields a fresh8858-byte main-display suffix cd5318d7 joining backboardd f4e3c56c Linux32937/birth6368117/NSpid3976/namespace4026534025. Only2.817838347s of the unchanged240s window remain; the production gate reaches GDB, which times out, and the container command exits1 in3.120682604s. Original partial output is lost; no complete all-thread snapshot, selected operation, log writer, startup or input is proved, and live same-birth all-task detach is unproved (post-cleanup zombie/TracerPid0 is no substitute). Cleanup starts240.306155013s after registration: a recorded overrun, not grace. Strict qualifications64/18 ×3 (qualification2 = original source b21593f1; final qualification3 = 87c83563, host-only) differ from normal staged hook57. Configuration17, image hashes and retained6816/6831 idle checks pass within scope; forced cleanup, zombies and historical red suites remain. Count0/0: an observer deadline failure inside the held, never-counted startup scope, not a new runtime obstacle or a passage. Next: a deadline-carrying PC-first durable capture with real attached-timeout qualification before any original; no identical replay for an earlier marker. HID R23: host deadline/PC-first preparation, 65 tests/18 inputs and host0.490s/2.132s timings; zero originals and no container or original-scale proof. HID R24: synthetic real-container success0.628363s/timeout1.939067s and owner qualification67/18, zero originals. Two failed normal60 hooks and their preimages remain; the root unit-retention fix and the publication fix use different final sources; the final normal60 hook passes but replaces neither owner67/18 nor the remote0.628363/1.939067 timings. Fresh strict qualification precedes any original. |
| Kernel no805 | a583b1b, measured 2026-10-30: kernel R27 closes2/3. Attempt1 (child45/Linux173/birth6414464) wrongly refuses an earlier ID200 API; that observer failure remains. Attempt2, after fresh strict44/14, selects child45/Linux173/birth6464050. Original libnotify call0x1c4e/saved return0x1c53 enters _mach_msg (API occurrence37) at1793314100.9746594 with ID1023, options0x314003, send24/receive56, raw size0, remote4611/COPY_SEND19 and local2307/MAKE_SEND_ONCE21; the same thread and stack enter _dserver_rpc_mach_msg_overwrite (occurrence38, parent37) at1793314101.0314167. Observer-local38 is not wire RPC38. Both entries are pending at detach1793314122.039181: no API/transport return, reply bytes, exact server transaction,805 or helper wait completion. Later numeric-PID call38/reply0 at1793314171.444683 is post-detach and joins nothing. Strict44/14 ×2 differs from normal staged hook39; live40/41/42 and returned43 stay separate. Count0/0: a component entry join inside the held no805 frontier, not a backend failure or counted clear. 5e007ba, measured 2026-10-30: kernel R29 closes1/3. Fresh child45/Linux173/birth6755320 reaches ID1023 API occurrence37 and nested transport38. Original recvmsg47 enters on fd1023 (socket12825904) with one48-byte iovec and24-byte control capacity at1793317012.2846267 and is still pending at detach1793317033.678305. Entry-to-detach is21.393678s; the full selected capture36.566581s is not the pending duration. No send entry, primitive return, received frame, API/transport return, server reply or805 follows; RIP0x4df4b/RAX-512 is restart state. c14abf16 is Linux mldr; original Apple launchctl is def78b103 (additive correction; immutable report retained). Static c063 bytes show selected call0x791c6 targets the duplicate sendmsg46 wrapper0x6a830 with call/return0x6a85c/0x6a861, unlike configured0x4c9dc/0x4c9e1: a static route, not an observed original send. Strict46/14 and normal staged hook41 are separate scopes. Count0/0: a pending component receive inside the held no805 frontier. Next (R30 granted): correct and qualify the send route, then one bounded client-only original; server alignment stays a limit, not a prerequisite. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No runtime, observer test, build, browser or broad suite executed for this reconciliation. |

## HID R22 late-marker snapshot timeout, 2026-10-30

0ccf412, measured 2026-10-30: HID R22 closes1/3 as a failure checkpoint. One original attempt registers0 with both genuine flags1; the prelaunch cursor (device58/inode168040485/offset10154) yields a fresh8858-byte main-display suffix cd5318d7 joining backboardd f4e3c56c Linux32937/birth6368117/NSpid3976/namespace4026534025. Only2.817838347s of the unchanged240s window remain; the production gate reaches GDB, which times out, and the container command exits1 in3.120682604s. Original partial output is lost; no complete all-thread snapshot, selected operation, log writer, startup or input is proved, and live same-birth all-task detach is unproved (post-cleanup zombie/TracerPid0 is no substitute). Cleanup starts240.306155013s after registration: a recorded overrun, not grace. Strict qualifications64/18 ×3 (qualification2 = original source b21593f1; final qualification3 = 87c83563, host-only) differ from normal staged hook57. Configuration17, image hashes and retained6816/6831 idle checks pass within scope; forced cleanup, zombies and historical red suites remain. Count0/0: an observer deadline failure inside the held, never-counted startup scope, not a new runtime obstacle or a passage. Next: a deadline-carrying PC-first durable capture with real attached-timeout qualification before any original; no identical replay for an earlier marker.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-post-marker-operation-20261030-r22/coordinator-staged-hook.json).

## Kernel R27 selected API and nested transport entries, 2026-10-30

a583b1b, measured 2026-10-30: kernel R27 closes2/3. Attempt1 (child45/Linux173/birth6414464) wrongly refuses an earlier ID200 API; that observer failure remains. Attempt2, after fresh strict44/14, selects child45/Linux173/birth6464050. Original libnotify call0x1c4e/saved return0x1c53 enters _mach_msg (API occurrence37) at1793314100.9746594 with ID1023, options0x314003, send24/receive56, raw size0, remote4611/COPY_SEND19 and local2307/MAKE_SEND_ONCE21; the same thread and stack enter _dserver_rpc_mach_msg_overwrite (occurrence38, parent37) at1793314101.0314167. Observer-local38 is not wire RPC38. Both entries are pending at detach1793314122.039181: no API/transport return, reply bytes, exact server transaction,805 or helper wait completion. Later numeric-PID call38/reply0 at1793314171.444683 is post-detach and joins nothing. Strict44/14 ×2 differs from normal staged hook39; live40/41/42 and returned43 stay separate. Count0/0: a component entry join inside the held no805 frontier, not a backend failure or counted clear.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-selected-notify-20261030-r27/coordinator-staged-hook.json).

## Kernel R29 pending physical receive, 2026-10-30

5e007ba, measured 2026-10-30: kernel R29 closes1/3. Fresh child45/Linux173/birth6755320 reaches ID1023 API occurrence37 and nested transport38. Original recvmsg47 enters on fd1023 (socket12825904) with one48-byte iovec and24-byte control capacity at1793317012.2846267 and is still pending at detach1793317033.678305. Entry-to-detach is21.393678s; the full selected capture36.566581s is not the pending duration. No send entry, primitive return, received frame, API/transport return, server reply or805 follows; RIP0x4df4b/RAX-512 is restart state. c14abf16 is Linux mldr; original Apple launchctl is def78b103 (additive correction; immutable report retained). Static c063 bytes show selected call0x791c6 targets the duplicate sendmsg46 wrapper0x6a830 with call/return0x6a85c/0x6a861, unlike configured0x4c9dc/0x4c9e1: a static route, not an observed original send. Strict46/14 and normal staged hook41 are separate scopes. Count0/0: a pending component receive inside the held no805 frontier. Next (R30 granted): correct and qualify the send route, then one bounded client-only original; server alignment stays a limit, not a prerequisite.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-client-wire-20261030-r29/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-client-wire-20261030-r29/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-client-wire-20261030-r29/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-client-wire-20261030-r29/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-client-wire-20261030-r29/coordinator-staged-hook.json).

## Preparation and context after852e0a6, 2026-10-30

Zero originals and zero count each; none is original runtime progress.

- 1cf1d8e auxiliary FULLPATH R22: source preparation only. The existing packer covers the measured tuple; snapshot65425a4d has846 payloads/48 objects and the dyld/libc/malloc direct libraries are retained at historical hashes. No install, baseline or candidate. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-pack-inval-preparation-20261030-r22/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-pack-inval-preparation-20261030-r22/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-pack-inval-preparation-20261030-r22/coordinator-staged-hook.json).
- 3a90ffd Opus normal-speed capacity stop with a named reset, not a filter; no partial metrics accepted. Count0/0. [capacity.json](../../.cache/evidence/coordinator-blocker-after-2153c20-20261030-r1/capacity-preservation/capacity.json); [coordinator-integration.json](../../.cache/evidence/coordinator-blocker-after-2153c20-20261030-r1/capacity-preservation/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/coordinator-blocker-after-2153c20-20261030-r1/capacity-preservation/coordinator-staged-hook.json).
- 6376c5c auxiliary R23: sealed-input preparation, review ready:false. Optimized-Python refusal added; transitive corpus97846d7b with161 payloads recovered; scanner and interpreter-startup seals stay open. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-sealed-baseline-20261030-r23/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-sealed-baseline-20261030-r23/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-sealed-baseline-20261030-r23/coordinator-staged-hook.json).
- 4280653 HID R23: host deadline/PC-first preparation, 65 tests/18 inputs and host0.490s/2.132s timings; zero originals and no container or original-scale proof. Count0/0. [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-deadline-pc-first-20261030-r23/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-deadline-pc-first-20261030-r23/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-deadline-pc-first-20261030-r23/coordinator-staged-hook.json).
- 1943758 auxiliary R24: one offline link failed the full-byte gate on eight UUID bytes per image; the static audit predicts both UUIDs from baseline.dylib versus libxsim_kernel.dylib. The old basename UUID mismatch stays preserved; later source-seal lineage is not retroactive. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-empirical-baseline-20261030-r24/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-empirical-baseline-20261030-r24/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-empirical-baseline-20261030-r24/coordinator-staged-hook.json).
- ab94149 kernel R28: static boundary note, originals0/3; unchanged regression18 qualifies no capture. Count0/0. [report.md](../../.cache/evidence/filesystem-identity-notify-wire-occurrence-20261030-r28/report.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-notify-wire-occurrence-20261030-r28/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-notify-wire-occurrence-20261030-r28/coordinator-staged-hook.json).
- a8394de HID R24: synthetic real-container success0.628363s/timeout1.939067s and owner qualification67/18, zero originals. Two failed normal60 hooks and their preimages remain; the root unit-retention fix and the publication fix use different final sources; the final normal60 hook passes but replaces neither owner67/18 nor the remote0.628363/1.939067 timings. Fresh strict qualification precedes any original. Count0/0. [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-container-deadline-20261030-r24/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-container-deadline-20261030-r24/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-container-deadline-20261030-r24/coordinator-staged-hook.json).
- 1e651f0 auxiliary R25: the historical-basename old host f2ef2d5f/simulator94f59b4f baseline matches every byte without UUID normalization. One filesystem-object candidate1f9d559c/7f2e377b stays unfrozen with54 gap records/329 unknown spans/522 proved relocation fields. Normal hook81 and final60 targeted executions are separate scopes. Count0/0. [coordinator-review.json](../../.cache/evidence/native-fullpath-historical-basename-20261030-r25/coordinator-review.json); [coordinator-integration.json](../../.cache/evidence/native-fullpath-historical-basename-20261030-r25/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-fullpath-historical-basename-20261030-r25/coordinator-staged-hook.json).

No new clear follows from an uncounted observer gate, host qualification or byte-identical offline baseline. Display47 receiving and GUI acceptance do not advance.

## Historical metricsb1f6fa7 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds, corrections and count decisions remain.

Current reconciliation, 2026-10-30: From committed metrics2153c20, integrate a588951 (auxiliary R20),6c49193 (HID R19),06706c7 (display R18),e6e50e4 (HID R20),809b5b0 (auxiliary R21),852e0a6 (kernel R26), in that order. Six measured results, each zero new/zero cleared. Counts75/63/12 across19 daily rows; October30 adds0/0, GUI0/4. R21 authenticates the same packed-invalid-attribute options rejection already counted at display80ebb11. d822e020 HID static caller preparation is context only, zero originals. All results after852e0a6, later1cf source preparation, FULLPATH R22/source/builder, HID R22 WIP, later kernel work and all uncommitted owner source/output are excluded. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-30: Codex gpt-6.1-sol high priority resumes this blocker-only update after Opus5.5's five-hour API capacity stop, not a filter rejection. Original brief/grant/provider permission records remain unchanged. Claude permission remains blocker updates only, normal speed/fastMode:false; all live technical owners/reviews stay Codex and the saved GLM restriction persists. Historical routing below is retained as dated history.

## Current dependencies through852e0a6, 2026-10-30

| Scope | Current evidence and next action |
| --- | --- |
| Auxiliary directory | 809b5b0, measured 2026-10-29 and corrected 2026-10-30: R21 closes1/3. R21 also pairs two explicit16-byte iovecs/56-byte envelopes/pointed40-byte records declaring31370, Linux send56/RPC0/adapter0, independent higher _mach_msg returns0 (events20/173) and System-path event291 nonnull; malformed declared extent validates no complete effective Mach request. This held System-path passage was never counted, so adds no numerical clear. Original lsd146/birth6109492 events318–329 authenticate directory→getattrlist/getattrlistat for staged var/db/lsd, attrlist050000000a00008800000000000000000000000000000000, capacity1084/options0x29/dirfd-2→installed94f59b4f unsupported branch0x2626→0x29cb rejecting bit0x8→signed64 raw-45→same TLS errno2→45→public signed32-1 at CoreServicesInternal0x21064→directory null. Output1084 bytes unchanged. XNU /home/sal/repo/apple-oss-distributions/xnu/bsd/sys/attr.h:46–56 names FSOPT_PACK_INVAL_ATTRS; supported mask0x25. This is the same options-rejection primitive already counted under display80ebb11: its directory/options0x29/1084/dirfd-2/installed FULLPATH route rejects bit0x8, raw-45/public-1/errno45, unchanged output. Domain duplication and the formerly missing auxiliary join add no class. Count0/0; no packing repair installed or counted passage. NSError construction/domain/code/causal conversion remain unproved; R18 nil-retain remains farther execution. Original report/note preimages and root correction are retained. Strict167x2 differs from normal106;22 unreadable outputs, incomplete same-birth detach, registration-completion refusal, malformed Mach header and red suites remain. Next truthful FULLPATH/PACK_INVAL packing preparation and immutable provider handoff before receiving; error-constructor brief is deferred. |
| Display diagnosticd | 06706c7, measured 2026-10-29: R18 closes1/3. Candidate launchd_sim reply predates selected lsd send by85.625328213s. Both messages declare172 bytes; their148-byte bodies match while headers differ. This temporal payload collision cannot join transactions. Selected lsd consumes getter full RAX3/low32 3→release→API3→endpoint3 with null caller reply-out, separately from candidate key error3/demux0/send0. Independent Linux lifetime↔Darwin audit PID/pidversion and unique delivery remain absent: R18-F2 HELD; no receiver, producer, serializer, backend or installation diagnosis. Original ready:false review/addendum and frozen strict131 remain unchanged. Root's real postcapture no-setter fixture closes only synthetic R18-F1 under separate normal hook136; no retrospective qualification or original replay. Restoration passes within scope, three managed cleanup errors and red1684/44/16 persist. Count0/0: correlation gap in the existing diagnosticd obstacle, not a new backend failure or passage. Next requires sender lifetime and unique delivery before any separately qualified capture; FULLPATH repair remains preparation, uninstalled. |
| HID startup | e6e50e4, measured 2026-10-29 and reviewed 2026-10-30: R20 closes1/3 with parent and early backboardd observers withheld throughout measurement. Fresh main-display text joins configured-log cursor/NSpid/canonical maps but no actual log-writer caller, live instruction, fd destination or continuous lifetime. No startup-complete diagnostic within240s. Final archive has940 bytes beyond the measured cursor; later containermanagerd errors select no next operation. Strict56/16 differs from normal hook38;389 witnesses and independent provider6477baad/config17/6816/6831 idle checks pass within scope. Rotation/lifetime, forced-cleanup/zombie, broad300 incomplete/red-suite, child-commit/index limits remain. Count0/0: bounded observation inside the held uncounted startup scope, no proved startup or causal observer interference. d822e020 static xref/call0x100025d91/return0x100025d96 is context only, zero originals; it adds no seventh result. Next original caller/FD/process identity capture is conditional on real qualification and independent current-process identity; no retrospective-emitter requirement, third passive control or input/GUI proof. |
| Kernel no805 | 852e0a6, measured 2026-10-29 and reviewed 2026-10-30: R26 closes3/3. Attempt1 selects no child; attempt2 fails E2BIG before GDB; attempt3 authenticates child46/Linux174/birth6128396. Post-refusal stopped snapshot joins original libnotify call0x1c4e/saved return0x1c53 to host API entry, options0x314003/send24/receive56/headerID1023/rawsize0. It is no authored entry/return pair or exact server RPC38 join; no805/helper wait completion. Baseline ABI9bab4826 differs from livec0639e7f: matching entry bytes prove no whole-image ABI equality. Live strict40/41/42 precede attempts; returned43 is offline only; normal hook38 is separate. Pure selected-mode refusal checks and the real eight-argument nested shim do not qualify the exact seven-argument receive-buffer contract. Five inner floors plus one outer/controller floor per attempt pass; earlier output collision permanently lost exact refused assertions (preparation-limit.json is a limit, not recovery). Preserve suite3/returned failures, finite tails, terminal signals, timestamp/atime/ctime limits and historical red suites. Provider/account and stopped readbacks pass within scope. Count0/0: narrower snapshot and observer qualification gap inside held no805 frontier, not a backend failure or counted clear. Next requires exact installed-image ABI and real selected1023 success/refusal fixtures before separately granted original observation. |
| Receiving and goal | Bootstrap zero-FSID/null VolumeID, SpringBoard mapdb wait and all source/protocol/receiving/signal/identity/global-red-suite holds remain; all four acceptance checks false. No new full-suite or runtime tests executed for this reconciliation. |

## Auxiliary R20 issuing caller, 2026-10-30

a588951, measured 2026-10-29: R20 closes1/3. Original lsd148/birth5972768 executes System-path call0xc0f99; installed c0639e7f and actual call0x68bfd→0x795d0 authenticate the issuer. Events93–97 pair sequence19, options3/send40/receive48/port1539 and identical bytes with transport/immediate0x68c02/adapter0x68c98 returns0. The public=True label is an adapter return, not higher _mach_msg completion. Captured40 bytes declare31048/ID3418: parsed fields, not a valid effective request or endpoint. Higher API/System-path return remains absent; R19 size29822/lookup18 is separate. Later stale/reused-stack refusal and controller1 survive strict167; normal hook106 is separate. Forty raw paths remain unreadable. Independent provider/account/device/exposure and six-task stopped readbacks pass; completed automatic final-restoration and whole process/mountinfo equality are unproved. Count0 new/0 cleared: issuer/partial return inside the held directory/userContainerURL scope, no distinct failure or counted passage; R18 nil-retain remains farther. Next: actual send-record/iovec/pointed buffer and separately paired higher completion.

Evidence: [report.md](../../.cache/evidence/native-system-path-issuer-20261029-r20/report.md); [coordinator-review.json](../../.cache/evidence/native-system-path-issuer-20261029-r20/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-system-path-issuer-20261029-r20/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-system-path-issuer-20261029-r20/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-system-path-issuer-20261029-r20/coordinator-staged-hook.json).

## HID R19 startup-first control, 2026-10-30

6c49193, measured 2026-10-29: R19 closes1/3 with successful registration, early backboardd observer withheld, and no startup-complete diagnostic within240s. Parent stop/attach remains active. Original executable mappings and S/R/D census samples establish no original main, blocked syscall or latency. Configured-log suffixes are empty; actual fd routing, rotation freshness and continuous process lifetime remain unproved. Authentication/container success paths are mocked in fixtures. Strict53/16 and normal hook53 are separate;390 R19 and prior271/258 manifest witnesses are retained. Provider6477baad/config17 and independent6816/6831 idle readbacks pass within scope; forced cleanup, zombies, historical broad300 incomplete/red suites and ownership/index overlap remain. Count0/0: bounded absence within the held, never-counted startup scope; no new runtime obstacle or counted clear. Next control withholds the remaining parent observer, without assuming interference; result-sign proposal stays deferred. No input/GUI proof.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-startup-first-20261029-r19/coordinator-staged-hook.json).

## Display R18 payload collision, 2026-10-30

06706c7, measured 2026-10-29: R18 closes1/3. Candidate launchd_sim reply predates selected lsd send by85.625328213s. Both messages declare172 bytes; their148-byte bodies match while headers differ. This temporal payload collision cannot join transactions. Selected lsd consumes getter full RAX3/low32 3→release→API3→endpoint3 with null caller reply-out, separately from candidate key error3/demux0/send0. Independent Linux lifetime↔Darwin audit PID/pidversion and unique delivery remain absent: R18-F2 HELD; no receiver, producer, serializer, backend or installation diagnosis. Original ready:false review/addendum and frozen strict131 remain unchanged. Root's real postcapture no-setter fixture closes only synthetic R18-F1 under separate normal hook136; no retrospective qualification or original replay. Restoration passes within scope, three managed cleanup errors and red1684/44/16 persist. Count0/0: correlation gap in the existing diagnosticd obstacle, not a new backend failure or passage. Next requires sender lifetime and unique delivery before any separately qualified capture; FULLPATH repair remains preparation, uninstalled.

Evidence: [report.md](../../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/report.md); [coordinator-review.json](../../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-diagnosticd-reply-producer-20261029-r18/coordinator-staged-hook.json).

## HID R20 parent-withheld control, 2026-10-30

e6e50e4, measured 2026-10-29 and reviewed 2026-10-30: R20 closes1/3 with parent and early backboardd observers withheld throughout measurement. Fresh main-display text joins configured-log cursor/NSpid/canonical maps but no actual log-writer caller, live instruction, fd destination or continuous lifetime. No startup-complete diagnostic within240s. Final archive has940 bytes beyond the measured cursor; later containermanagerd errors select no next operation. Strict56/16 differs from normal hook38;389 witnesses and independent provider6477baad/config17/6816/6831 idle checks pass within scope. Rotation/lifetime, forced-cleanup/zombie, broad300 incomplete/red-suite, child-commit/index limits remain. Count0/0: bounded observation inside the held uncounted startup scope, no proved startup or causal observer interference. d822e020 static xref/call0x100025d91/return0x100025d96 is context only, zero originals; it adds no seventh result. Next original caller/FD/process identity capture is conditional on real qualification and independent current-process identity; no retrospective-emitter requirement, third passive control or input/GUI proof.

Evidence: [report.md](../../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/report.md); [coordinator-review.json](../../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/display-backboardd-hid-parent-withheld-20261029-r20/coordinator-staged-hook.json).

## Auxiliary R21 directory attribute rejection, 2026-10-30

809b5b0, measured 2026-10-29 and corrected 2026-10-30: R21 closes1/3. R21 also pairs two explicit16-byte iovecs/56-byte envelopes/pointed40-byte records declaring31370, Linux send56/RPC0/adapter0, independent higher _mach_msg returns0 (events20/173) and System-path event291 nonnull; malformed declared extent validates no complete effective Mach request. This held System-path passage was never counted, so adds no numerical clear. Original lsd146/birth6109492 events318–329 authenticate directory→getattrlist/getattrlistat for staged var/db/lsd, attrlist050000000a00008800000000000000000000000000000000, capacity1084/options0x29/dirfd-2→installed94f59b4f unsupported branch0x2626→0x29cb rejecting bit0x8→signed64 raw-45→same TLS errno2→45→public signed32-1 at CoreServicesInternal0x21064→directory null. Output1084 bytes unchanged. XNU /home/sal/repo/apple-oss-distributions/xnu/bsd/sys/attr.h:46–56 names FSOPT_PACK_INVAL_ATTRS; supported mask0x25. This is the same options-rejection primitive already counted under display80ebb11: its directory/options0x29/1084/dirfd-2/installed FULLPATH route rejects bit0x8, raw-45/public-1/errno45, unchanged output. Domain duplication and the formerly missing auxiliary join add no class. Count0/0; no packing repair installed or counted passage. NSError construction/domain/code/causal conversion remain unproved; R18 nil-retain remains farther execution. Original report/note preimages and root correction are retained. Strict167x2 differs from normal106;22 unreadable outputs, incomplete same-birth detach, registration-completion refusal, malformed Mach header and red suites remain. Next truthful FULLPATH/PACK_INVAL packing preparation and immutable provider handoff before receiving; error-constructor brief is deferred.

Evidence: [report.md](../../.cache/evidence/native-explicit-send-record-20261029-r21/report.md); [coordinator-review.json](../../.cache/evidence/native-explicit-send-record-20261029-r21/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/native-explicit-send-record-20261029-r21/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/native-explicit-send-record-20261029-r21/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/native-explicit-send-record-20261029-r21/coordinator-staged-hook.json).

## Kernel R26 selected-child snapshot, 2026-10-30

852e0a6, measured 2026-10-29 and reviewed 2026-10-30: R26 closes3/3. Attempt1 selects no child; attempt2 fails E2BIG before GDB; attempt3 authenticates child46/Linux174/birth6128396. Post-refusal stopped snapshot joins original libnotify call0x1c4e/saved return0x1c53 to host API entry, options0x314003/send24/receive56/headerID1023/rawsize0. It is no authored entry/return pair or exact server RPC38 join; no805/helper wait completion. Baseline ABI9bab4826 differs from livec0639e7f: matching entry bytes prove no whole-image ABI equality. Live strict40/41/42 precede attempts; returned43 is offline only; normal hook38 is separate. Pure selected-mode refusal checks and the real eight-argument nested shim do not qualify the exact seven-argument receive-buffer contract. Five inner floors plus one outer/controller floor per attempt pass; earlier output collision permanently lost exact refused assertions (preparation-limit.json is a limit, not recovery). Preserve suite3/returned failures, finite tails, terminal signals, timestamp/atime/ctime limits and historical red suites. Provider/account and stopped readbacks pass within scope. Count0/0: narrower snapshot and observer qualification gap inside held no805 frontier, not a backend failure or counted clear. Next requires exact installed-image ABI and real selected1023 success/refusal fixtures before separately granted original observation.

Evidence: [report.md](../../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/report.md); [coordinator-review.json](../../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/coordinator-review.json); [coordination-addendum.md](../../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/coordination-addendum.md); [coordinator-integration.json](../../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/coordinator-integration.json); [coordinator-staged-hook.json](../../.cache/evidence/filesystem-identity-selected-child-mach-20261029-r26/coordinator-staged-hook.json).

## Historical metrics2153c20 scope and retained history

Earlier current labels, tables and exclusions below describe their dated checkpoints and are superseded by the scope and table above only for this fixed batch. Full narratives, holds and corrections remain.

Current reconciliation, 2026-10-29: From committed metrics0c2541a, integrate 4205546 (auxiliary R19),3189397 (display R17),c9e7b4c (HID R18),76b40bf (kernel R25), in that order. Four measured results, one counting decision each, all zero new/zero cleared. Counts75/63/12 across18 rows; GUI0/4; CSV unchanged. Granted next work (auxiliary issuing caller, display receiver/producer, HID R19 startup-first control, kernel R26 selected-child call38), the deferred HID branch proposal and observer preparation add no count. Exclude auxiliary R20, HID R19, display R18, kernel R26, every later owner result and all uncommitted owner work, source and output. Contract30ae81a remains offline/uninstalled.

Routing, 2026-10-29 (76b40bf): the user permits Claude only for updating review blockers (ledger, index, CSV, dependency tree and their read-only evidence reconciliation) on Opus at normal speed (fastMode:false). This narrowly supersedes the ae56d22 all-Claude hold for that category alone; live owners, technical reviews and other fallbacks stay on Codex, with no broad lift and no automatic or usage-reset expiry. The ae56d22 hold, earlier permissions and Opus attribution below remain dated history. Permission: `.cache/evidence/coordinator-claude-blockers-only-20261029/user-permission.json`.

## Auxiliary directory-producer R19 exhausted, 2026-10-29

Auxiliary R19 4205546 exhausts3/3 without the directory→actual attrlist→installed producer join; R18's directory-null/nil-retain stays the farther frontier and the Status Blocker line is unchanged. Attempt1 has no lsd match; its automatic restoration is false at the live-owner overwrite refusal, then separate stopped recovery and independent provider/account/device/exposure readbacks pass. Attempt2 executes original lsd166/birth5826589 LC_MAIN and the System-container path caller with19 transport entries/18 returns, bounded at40 events before that call returns; same-birth detach and automatic/independent restoration pass. Attempt3 fails candidate-start (no mnt namespace file) before original startup and restores; final stopped readback shows exited137/PID0. Two frozen exact-input strict generations each pass163/0/0/0, separate from normal hook102. Source1's wrong simulator lower-image mapping never executes; corrected source2 (overlay libxsim_kernel.dylib) never attaches. Pending19 holds40 of a declared29822 bytes; its issuer, effective request and completion stay unjoined, and lookup18 transport0 is a separate exchange. Two root-owned raw validation files (run/attempt2/validation/load-166-2.stdout.json and its .stderr) stay unreadable here as in review, so no complete raw-tree rehash; whole process/mountinfo equality is not claimed. Historical red1705/41/16 and 1684/44/16, R15 owner assertion, R13/R14 lifetimes, pending89 and receiving holds remain. Count0/0: no fresh directory call, no new authenticated obstacle, no passage. Next (granted, uncounted): the selected System-path transport's immediate installed issuing caller, effective request and paired completion; no attempt4 or replay.

Evidence: report: `.cache/evidence/native-directory-attribute-producer-20261029-r19/report.md`; review: `.cache/evidence/native-directory-attribute-producer-20261029-r19/coordinator-review.json`; addendum: `.cache/evidence/native-directory-attribute-producer-20261029-r19/coordination-addendum.md`; integration: `.cache/evidence/native-directory-attribute-producer-20261029-r19/coordinator-integration.json`; qualification: `.cache/evidence/native-directory-attribute-producer-20261029-r19/qualified.json`; qualification2: `.cache/evidence/native-directory-attribute-producer-20261029-r19/qualified2.json`; restoration: `.cache/evidence/native-directory-attribute-producer-20261029-r19/stopped-recovery1.json`; stopped readback: `.cache/evidence/native-directory-attribute-producer-20261029-r19/independent-stopped-readback.json`; hook: `.cache/evidence/native-directory-attribute-producer-20261029-r19/coordinator-staged-hook.json`.

## Display diagnosticd internal error getter R17, 2026-10-29

Display R17 3189397 closes1/3: in one fresh same-thread chain original lsd27478/birth5796650 returns lower interface0 (transport0 separate) and passes its distinct internal reply140302949054608 to the executed int64 error getter, whose full RAX3/low32 3 reaches release, API return3 and saved endpoint return3. Internal output cell140737486249552 differs from caller reply-out cell140737486249648, which stays null; no lower-status3 bypass executes. All18 joins pass (73 events/75 mapped validations, observer error null). The key string error matches original bytes but is no separate raw-key event or wire decode, and no general full64/low32 equality is inferred. Exact frozen strict128/128 is separate from R16 126/127, normal staged131 and hook132; the interrupted unused source copy (exit130), focused duplicate-birth failure (5 tests/2 errors), focused2 5 and focused-final 6 are retained. Capture exit0/920.589253s ends with authenticated controller SIGTERM after the saved endpoint return; whole-controller observation stays false. Automatic and independent accepted restoration pass (supervisor27808/server27817, ten providers/687 assets, bridge3620498/birth3907814); three inherited managed removal errors persist, observer cleanup errors are empty and full discovery stays inherited red1684/44/16. Actual receiver, namespace/delivery, reply producer, builder and installation causality remain absent. Count0/0: the Blocker line moves from lookup status3 to consumed error3, a narrower diagnosis of the same diagnosticd lookup obstacle within the open display scope; no passage. Next (granted, uncounted): current routine804 request→authenticated receiver→executed reply producer→consumed reply join.

Evidence: report: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/report.md`; review: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/coordinator-review.json`; addendum: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/coordination-addendum.md`; integration: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/coordinator-integration.json`; qualification: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/run1-qualification.json`; restoration: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/independent1-final-verification.json`; hook: `.cache/evidence/display-diagnosticd-error-consumer-20261029-r17/coordinator-staged-hook.json`.

## HID auxiliary selected loader header R18, 2026-10-29

HID R18 c9e7b4c closes1/3 on the unchanged registration-first composition: original backboardd28705/birth5839502 has authenticated host dyld read original dyld_sim offset656340/count64, returning64 at actual caller1048714 (entry/return/caller58443.075358337/58443.107647715/58443.153617353) before cleanup58637.575069929; four earlier actual caller returns precede arming. Descriptor SHA45e2b52a/inode758713/device189 is hashed at entry; the return checks inode/device only, without a return-time rehash. Host code reading original data proves no original dyld_sim execution, main/startup, signing status, latency, backend, input or GUI result. Strict50/16 (all16 used, zero failures/errors/skips) passes on final exact inputs; normal hook50 is a separate run. Two preparation failures (fixture attachment race, stale watcher assertion) are retained. All271 R18 and258 R17 manifest witnesses match; independent before/final idle checks on births6816/6831, provider6477baad and exact configuration bytes pass; unregister0/unload0 coexist with forced cleanup and zombies. Historical strict45/16 vs hook45, broad300 incomplete, child-issued commit and overlap/index-lock limits remain. Count0/0: a component read result inside the held unobserved-startup scope; Blocker line unchanged. The prepared result-sign branch proposal is deferred for the R19 startup-first observer-placement control: proposed, unmeasured and uncounted.

Evidence: report: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/report.md`; review: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/coordinator-review.json`; addendum: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/coordination-addendum.md`; integration: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/coordinator-integration.json`; qualification: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/qualification-exact.json`; hook: `.cache/evidence/display-backboardd-hid-selected-header-20261029-r18/coordinator-staged-hook.json`; deferral grant: `.cache/evidence/coordinator-hid-startup-first-20261029-r19/grant.json`.

## Kernel selected event5 submission unobserved R25, 2026-10-29

Kernel R25 76b40bf closes1/3 on fir5p/frozen8f06def6/server71be144d: fresh same-image bytes authenticate direct call0x100018891 to dispatcher0x10001654e (RDI=RBX, ESI5, EDX0), armed after fresh705 retain. Original launchd_sim78/birth5857232 stores3091 in object135447179224064; generation19/type4/urefs1 active128103506714128 equals the copyout LOCAL send-once reply object at an unlocked point sample, with no continuous lifetime. Of47 authenticated site records, selected submission/dispatcher/return/branch observations are zero before parent SIGINT1793308109.597227: bounded, object-filtered silence, not proof of non-execution. Operation35/output0 and handler-305 remain; no805 send, helper completion or wait return. Helper138/birth5858142 SIGALRM stops1793308092.0198824/1793308092.0646532 follow readback by19.076150417s; no exact death instant, trigger or backend cause. Retained child49 joins Linux176/original launchctl; its 24+0-byte header-only call38 gets a later RPC reply result0 at1793308206.518417, after parent coverage and the helper alarm. That is server RPC coverage, not an Apple caller or API return; header ID, options and destination right are absent. First exact14-input strict39 fails the unchanged Demand terminal-register race (exit2, no originals); the unchanged retry passes39 with zero skips; strict39 is separate from normal hook34. Parent145/outer160 ends124 without final detach; provider/account restore and independent stopped readbacks pass. R24/R23 stay stopped1/3; red-suite, finite-tail and R18/R22 limits remain. Count0/0: bounded absence inside the held no805 scope; Blocker line unchanged. Next (R26 grant, uncounted): the actual returned child's header-only Mach entry/return.

Evidence: report: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/report.md`; review: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/coordinator-review.json`; addendum: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/coordination-addendum.md`; integration: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/coordinator-integration.json`; failed qualification: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/qualification-receipt.json`; qualification: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/qualification2-receipt.json`; restoration: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/owner-stopped.json`; hook: `.cache/evidence/filesystem-identity-event5-submission-20261029-r25/coordinator-staged-hook.json`; R26 grant: `.cache/evidence/coordinator-kernel-selected-child-mach-20261029-r26/grant.json`.

The display frontier is now committed R17 internal error getter3→API3/endpoint3. Bootstrap zero-FSID/null VolumeID and all receiving, cleanup, red-suite, clock and ownership limits and GUI holds remain per their authoritative pointers. Normal hooks aux102/display132/HID50/kernel34 stay separate from strict163x2/128/50/39.

## Historical metrics0c2541a scope and retained history

The scope exclusions, routing and next grants below describe that earlier checkpoint; the current reconciliation above supersedes them only for the four integrated results and the dated blocker-only routing exception. Its 'Claude remains prohibited' line is retained as dated ae56d22 history. Display R16 run2 ownership.json stays a point-time witness: rewritten live, unpinned and not revalidated.

Current reconciliation, 2026-10-29: From committed metrics87cf1ac, integrate ad8cb5a (auxiliary R18),39d2ba1 (HID R17),2b1b2c2 (same HID result: shared gate/ownership correction),9fa9297 (kernel R24), in that order. Three measured results, each zero new/zero cleared. Counts75/63/12 across18 rows; GUI0/4. ae56d22 Claude hold is already-active routing context. Exclude auxiliary R19, display R17, HID R18, kernel R25, every later owner result and all uncommitted source/output. Contract30ae81a remains offline/uninstalled.

Claude remains prohibited until explicit user lift. Historical Opus work below is attribution, not permission.

## Auxiliary directory-null and nil-retain R18, 2026-10-29

Auxiliary R18 ad8cb5a closes2/3: original lsd3987/birth5510624 returns directory-null at0x170149, then _objc_retainAutoreleasedReturnValue caller0x17014c/return0x170151 receives RDI0 and returns RAX0 (nil, not errno);17 joins hold. No independent retain-body entry, defaults branch, NSError/backend, userContainerURL or registration completion. Fresh strict161/16 differs from normal100 and shell42/48 OK summaries (pipelines are not independent unittest exits). First retained argv census182.788s is not exec/start/first mapping; matching-map to ARMED267.566ms is one monotonic interval, with no overall bottleneck, latency or causal exclusion. Out-of-brief discovery stays red1705/41/16,exit1,1615.247s: recovered command/cwd, incomplete full-source/environment/timing provenance, mutable checkout, no HEAD comparison or causal exclusion from other-module/no-direct-import claims. Scoped provider/account restoration, same-birth untraced tasks and stopped137 pass; pending89 unassigned, R15 URL-owner failure and R13/R14 separation retained. Historical Claude Opus5.5 capture and Codex corrections are attributed; current Claude hold remains. Count0/0: narrower nil-result continuation, no new authenticated lower obstacle or passage of held userContainerURL/receiving scope. Next: exact directory lower arguments and installed producer before comparing display options rejection.

Evidence: `.cache/evidence/native-post-directory-null-20261029-r18/claude-continuation/report.md`; review: `.cache/evidence/native-post-directory-null-20261029-r18/claude-continuation/coordinator-review.json`; corrections: `.cache/evidence/native-post-directory-null-20261029-r18/claude-continuation/coordination-addendum.md`.

## HID auxiliary registration-first R17 and root ownership correction, 2026-10-29

HID R17 39d2ba1 closes1/3: fresh registration exits0/27.565106365s with actual_managed_services_verified=1 and original_endpoints_verified=1 before deferred parent watcher/stop/read/attach. Completion57170.913911872 anchors240s; cleanup57411.209359094 includes final poll, no added grace. Mapped original backboardd27355/birth5716860/NSpid2665 joins imagef4e3c56c; four pre-cleanup host-dyld read/actual-caller pairs read original dyld_sim data at0/16384/656304/656316, returning4096/4096/12/8. Original dyld_sim code execution, main and startup remain unproved; descriptor hashed at entry, not rehashed at return. Unpaired cleanup pread snapshot proves no latency/cause. Strict45/16 differs from hook45 on equal staged/commit tree; superseded/source-drift refusals and broad300.111s incomplete remain. Independent6816/6831 idle checks/configuration/provider6477baad pass; unregister0/unload0, forced cleanup, SIGTERM and zombies do not prove natural shutdown. R16 gap remains. 2b1b2c2 integrates the same result: child issued39d2 contrary to root-only instruction, original report Root commit label inaccurate; exact parentad8cb5a/tree/six paths verify, complete overlap/index-lock exclusion unproved. Late review was permission-skipped rg --files, not another unittest discovery. Count0/0 once for R17: registration belongs to hostreg already cleared10-13; no new failing operation or startup passage. Root integration/correction adds no second measured/count decision. Next: selected CodeDirectory-header read/caller at656340/count64.

Evidence: `.cache/evidence/display-backboardd-hid-registration-first-20261029-r17/report.md`; review: `.cache/evidence/display-backboardd-hid-registration-first-20261029-r17/coordinator-review.json`; corrections: `.cache/evidence/display-backboardd-hid-registration-first-20261029-r17/coordination-addendum.md`.

## Kernel selected wake-entry absence R24, 2026-10-29

Kernel R24 9fa9297 closes1/3 on fir5p/provider8f06def6/server71be144d: fresh705 ordinal45/store object140494696907264 joins parent80/birth5759689 and actual ipc_space104528368133360. Name7435/index29/gen11/type4/send-once/urefs1 active134433147537168 equals local copyout object, at unlocked stable double read; no continuous lifetime. Static caller0x100016648 to entry0x100022c38 is authenticated but unexecuted. Operation35/output0 and handler-305 remain, no consume/clear/status/805/helper wait completion. Readback1793307094.5299535 precedes two helper126/birth5760583 SIGALRM stops1793307116.2648256/1793307116.380383 (21.734872103/21.850429535s); terminal records follow at1793307116.2980747/1793307116.3808165. Field store_to_first_terminal_stop_seconds actually labels readback-to-terminal-record21.768121243s, distinct from store1793307094.4040415 to signal stop. No exact death/redelivery cause. First37 passes tests but refuses unused floor input; final strict38/14 differs from normal33, root historical staged36 and R23 frozen36. Parent145/outer160 ends124 without final detach; finite64MiB tail, red-suite limits, R18 unexplained49305/153 and R22 forwarding scope retained. Scoped eleven-provider/marker and three-account stopped readbacks pass; atime/ctime unproved. Count0/0: bounded absence narrows held no805 scope without new backend diagnosis or clearance. Next: selected-object event5 producer0x100018891 to dispatcher0x10001654e, still static/unexecuted.

Evidence: `.cache/evidence/filesystem-identity-wake-entry-20261029-r24/report.md`; review: `.cache/evidence/filesystem-identity-wake-entry-20261029-r24/coordinator-review.json`; corrections: `.cache/evidence/filesystem-identity-wake-entry-20261029-r24/coordination-addendum.md`.

## Historical metrics87cf1ac scope and retained history

The scope exclusions and next grants below describe that earlier checkpoint; the current reconciliation above supersedes them only for the three integrated results. Earlier routing preferences remain historical under ae56d22. Display R16 run2 ownership.json was rewritten live: the old review hash is a point-time witness, unequal to the later live file. It is not pinned or revalidated as a frozen result.

2026-10-29 routing hold (ae56d22): Claude is blocked indefinitely for all work until the user explicitly lifts the hold; no reset or elapsed time lifts it. Codex gpt-6.1-sol completes the interrupted Claude Opus 5.5 partial metrics. All earlier normal-Opus routing, permissions and trailers below are historical, not current authorization. The hold is dated routing context only; measured scope remains f314b88, 2d80be4, 27837e6 in commit order, based on metrics8007393.
Hold receipt: `.cache/evidence/coordinator-claude-user-hold-20261029/hold-and-preservation.json`.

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

The [current inventory](current-blockers.md) includes, from metrics checkpoint
`8007393` on 2026-10-29 and in commit order, HID R16 `f314b88`, kernel R23 `2d80be4`
and display R16 `27837e6`, each zero new and zero cleared. HID R16 stops1/3 with no
selected parent MediaToolbox read entry, return or caller return, spawn-hook event or
proxy observation; the hooks arm after readiness, so an operation already pending
before arming stays uncovered, and the late libboringssl snapshot is a different
unpaired operation. Kernel R23 stops1/3 with one stopped point sample of the
selected705 reply right (name9739, generation11, send-once, urefs1, active object
equal to the copyout's local reply object), without the server IPC lock, continuous
liveness, a later consumer or805; the review's missing generation-mismatch and
negative-index controls are added by the root after capture and staged separately.
Display R16 measures original lsd's pending call as a com.apple.diagnosticd lookup
that sends172 and receives108 bytes with transport0, returns API3 and leaves the
caller reply-out null; the Blocker line moves there, with no decoded XPC name or
error, receiver, error getter or installation causal join. This fixed owner scope ends
at `27837e6`, committed 2026-10-29. The routing correction `a9630b1` (Opus normal
speed, `fastMode:false`) and the one-brief auxiliary permission `de01f86` stay dated
context. The registration-first HID R17 grant, the kernel R24 wake-entry brief, the
display R17 consumer grant and the FULLPATH receiving plan linked from `f314b88` are
proposed next work or context only, and the root's post-capture Next updates and
kernel review controls are observer corrections; none adds a count. The coordination
checkpoint `a9ba373`, the auxiliary R18 final result `ad8cb5a`, HID R17 (`39d2ba1`,
`2b1b2c2`), kernel R24 (`9fa9297`), display R17, any later commit, their outputs,
returned but uncommitted owner work and uncommitted working-tree source are outside
it. The previous refresh `8007393` integrated HID R15 `891a17f`, display R15
`3cd3ac7`, kernel R22 `4042946` and the startup-recipe comparison `3c7af4b`, each
zero/zero.
The audit
[`9c2a461`](../../.cache/evidence/coordinator-display-r12-suite-classification-20261029/report.md)
finds all44 failure entries of display r12's red discovery (exit1, 1684 tests, 44
failures, 16 skips in 2164.014 s) recurring in an earlier completed host run
(1504/44/2) on matching relevant retained source; that is bounded existing-failure
evidence, not complete executed-input or environment equivalence, exclusion of an
additional r12 contribution, or a green suite. The audit
[`b5117ba`](../../.cache/evidence/coordinator-host-fixture-status-contract-20261029/report.md)
demonstrates one CADisplay host-prefix caller mismatch; the shared helper's
`signal_status` is already correct; HID r13's fixture amendment applies that test-only
repair on the host, which with no measured discovery clears none of the44 entries. The
earlier read-only [full-suite
classification](../../.cache/evidence/coordinator-full-suite-classification-20261029/report.md)
still names the four failures of the older1160-test baseline (`44acdea` plus two
explicit overrides), a different population; r18's separate full discovery timed out
incomplete at1200 s and HID r12's at300 s. Contract `30ae81a` remains
offline/uninstalled. Counts stay 75 new, 63 cleared, 12 remaining across 18 daily
rows. October 29 adds one and clears one; GUI acceptance stays 0/4. See the decisions
for [HID
r16](#hid-auxiliary-selected-parent-operation-coverage-gap-r16-2026-10-29),
[kernel
r23](#kernel-retained705-send-once-point-sample-and-postcapture-controls-r23-2026-10-29)
and [display
r16](#display-diagnosticd-lookup-transport0-and-api3-return-r16-2026-10-29);
earlier scopes are in [HID
r15](#hid-auxiliary-cleanup-time-proxy-post-read-pread64-r15-2026-10-29),
[display
r15](#display-saved-caller-outer-return-and-pending-xpc-stack-r15-2026-10-29),
[kernel
r22](#kernel-final404-forwarding-and-selected705-reply-name-store-r22-2026-10-29),
the [startup-recipe
comparison](#hid-backboardd-startup-recipe-comparison-context-2026-10-29),
[kernel
r21](#kernel-pending-last404-lookup-before705-r21-2026-10-29),
the [Demand fixture
audit](#kernel-demand-fixture-terminal-lifetime-audit-and-retry-wording-correction-2026-10-29),
[auxiliary
r18](#auxiliary-preserved-late-zero-event-lsd-attachment-r18-2026-10-29),
[HID
r14](#hid-auxiliary-cleanup-time-proxy-dyld_sim-reads-r14-2026-10-29),
[HID
r13](#hid-auxiliary-backboardd-proxy-spawn-returns-and-fixture-status-correction-r13-2026-10-29),
[kernel
r20](#kernel-selected705-operation-raw35-and-deferred-no-reply-r20-2026-10-29),
[auxiliary
r17](#auxiliary-early-lsd-watcher-and-missed-attachments-r17-2026-10-29),
[display
r14](#display-permitted-installation-demand-and-unobserved-lookup-r14-2026-10-29), [kernel
r19](#kernel-successful-original704-spawns-and-705-consumption-r19-2026-10-29),
[auxiliary
r16](#auxiliary-unexecuted-post-null-caller-and-owner-pc-qualification-r16-2026-10-29),
[display
r13](#display-completed-installation-import-and-cleanup-unlink-r13-2026-10-29), [HID
r12](#hid-auxiliary-missing-backboardd-candidate-and-qualified-loader-hooks-r12-2026-10-29),
[auxiliary
r15](#auxiliary-post-defaultmanager-directory-contents-return-r15-2026-10-29),
[display
r12](#display-installation-job-constructor-and-service-insertion-r12-2026-10-29),
[kernel r18](#kernel-parent704-reply-status-r18-2026-10-29), [HID
r11](#hid-auxiliary-lower-parent-lookup-and-backboardd-loader-return-r11-2026-10-29),
[HID r10](#hid-auxiliary-parent-main-and-backboardd-mapping-r10-2026-10-29),
[kernel r17](#kernel-parent704-consumption-r17-2026-10-29),
[display r11](#display-installation-namespace-bucket-r11-2026-10-29),
[auxiliary r14](#auxiliary-pending-system-container-receive-r14-2026-10-29),
[HID r9](#hid-auxiliary-parent-continuation-r9-2026-10-29),
[kernel r16](#kernel-trampoline-rpc-completion-r16-2026-10-29),
[auxiliary r13](#auxiliary-pointed-system-container-exchange-r13-2026-10-29),
[display r10](#display-installation-pipe-internal-reply-r10-2026-10-29),
[HID r8](#hid-auxiliary-qualified-registration-r8-2026-10-29),
[display r9](#display-installation-error-lookup-r9-2026-10-29),
[kernel r15](#kernel-trampoline-receive-wait-r15-2026-10-29),
[auxiliary r12](#auxiliary-export-dependency-refusal-r12-2026-10-29),
[HID r7](#hid-auxiliary-multithread-qualification-refusal-r7-2026-10-29),
[HID r5](#hid-auxiliary-registrar-message702-r5-2026-10-29),
[kernel r14](#kernel-post-spawn-queue-selection-r14-2026-10-29),
[auxiliary r11](#auxiliary-incomplete-pointed-request-r11-2026-10-29),
[HID r6](#hid-auxiliary-receiver-observer-incident-r6-2026-10-29),
[auxiliary r10](#auxiliary-system-container-return-r10-2026-10-29),
[kernel r13](#kernel-spawn-child-identity-r13-2026-10-29),
[HID r4](#hid-auxiliary-loader-reads-r4-2026-10-29),
[display r8](#display-installation-registration-error-r8-2026-10-29),
[auxiliary r9](#auxiliary-systemcontainerurl-caller-r9-2026-10-29),
[kernel r12](#kernel-exec-isolation-r12-2026-10-29),
[HID r3](#hid-auxiliary-runtime-alias-r3-2026-10-29) and
[HID r2](#hid-auxiliary-parent-abort-r2-2026-10-29).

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

## 2026-10-29 (cleared 1, new 1)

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

New: the installed display adapter rejects FSOPT_PACK_INVAL_ATTRS on the
original directory-enumeration request, before metadata or copyout (`80ebb11`).
The newly authenticated producer resolves one previously held identity on this
date. Count one new, zero additional clears. See the
[backend reconciliation](#display-getattrlist-backend-r4-2026-10-29) for the
comparison with common-mask, volume-attribute and held POSIX45 scopes.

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
Balance: 75 new, 63 cleared, 12 remaining. All four GUI checks remain false.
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
request, reply and decoded caller return within unchanged bounds. Auxiliary receive-owner r5 and display backend r4 retain their integrated scopes.
Kernel r6 `b9ab82e` supersedes r5 as the latest observer component. Live
kernel dequeue r7, display database r5 and auxiliary continuation r6 stay excluded. The historical r3 balance was 74 new, 63 cleared and 11 remaining; all four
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
Auxiliary receive-owner r5 and display backend r4 retain their integrated scopes.
Kernel r6 `b9ab82e` supersedes r5 as the latest observer component. Live
kernel dequeue r7, display database r5 and auxiliary continuation r6 stay excluded.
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

### Kernel bootstrap-request r4, 2026-10-29

Committed `7b546aa` supersedes the current parent-operation measurement, while
retaining r2/r3 history above. The complete frozen candidate SHA256 is
`8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053`;
fir5p is reused without rebuilding or editing Apple images. Original DMG SHA256 is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`,
launchd_sim is `8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`
and lsd is `c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1`.
The report/finalization hashes and all five returned file hashes verify against
the committed result. Receipt commit_pending describes its pre-integration state.

The initial qualified-controller2 preflight refuses before installation because
of a copied historical receipt; outer exit0 does not erase inner exit1.
Independent stopped readback passes. Three original windows remain distinct.
Run1 fails parent selection before issuing the helper and restores. Run2 passes
12 qualification checks and attaches parent64/birth2383410 before the helper.
The armed marker precedes request staging, not acknowledged request receipt.
It captures248 entries/248 returns,247 zero and one raw268451843 receive-only
result, no configured callback hits. Timeout124 after160.105136 seconds has no
detach receipt; helper exit1 is not a public API return. Earlier r3's two
observer attempts and mapped-provider-hash gap remain historical limits.

Run3 authenticates parent64/birth2420835, armed at1793273596.7268953 before helper
invocation. Its244 executed entries have244 matching returns,243 zero and one
raw receive result268451843. Final tasks64/114/115/120/121 retain individual birth
ticks. SIGINT stops the observer and real detach completes at1793273742.1491714.
No executed entry remains pending in its dictionary. This does not exclude a
previously entered or uninstrumented receive. Claimed sites authenticate executable
mapping device/inode, complete backing SHA256, file offset and16 live bytes.
Immediate transport caller is c063 provider offset0x68c02; the Btrfs descriptor
mount-device check passes with the differing subvolume device retained.

Helper92/birth2421318 arms at1793273598.677547 after its first current receive
has begun. It retains an initial stack and no new transport entry. Debugger
exit0 after120.033084 seconds prints termination by SIGALRM, without function
return or detach; helper command exits1 after121.721784 seconds. Provider PCs
and authored helper caller0x100000cc9 authenticate against complete provider/helper
hashes and live bytes. Intermediate liblaunch/liblaunch_sim/libdyld frames remain
unconfigured with authentication errors. The256-byte stack is not a complete RPC
request. Outgoing helper payload/destination and current receive arguments remain
unmeasured. Namespace warnings persist; passive task births cannot exclude
short-lived tasks. No original lsd is observed.

Authenticated original libxpc sites0xe875/0xe890/0x1b41b are generic connection
reply/event callouts. Zero hits covers those sites only, not all MIG/bootstrap
callbacks. No actual original handler target entry/return is joined to the helper.
Parent IDs/raw buffers remain evidence; receive-capacity bytes beyond header size
are memory, not payload, and zero header size remains zero. Static helper
launch_mig_bridge_spawn at VM0x1d1d constructs message704 with send92/receive48;
this does not identify the pending request. Earlier auxiliary1023/1123 controls
do not prove this composition. Successful semaphore replies justify no repair.

Current descriptor identity and packed FSID agree, but complete public enumeration
truthfully returns -13 on the current table. No inaccessible row is omitted.
Earlier46-row success and epoch-dependent FSID pairs are historical component
results, not current coverage or evidence of a new original backend failure.
Public stat remains raw. Legacy/private/extended dispatch, other attachments and
clients surviving real restart remain outside qualification. Candidate stays
receiving-unqualified; no selected original URL/CSI/VolumeID/FSNode/registration
or acceptance advance. XNU `bsd/vfs/vfs_attrlist.c:1317-1323` remains only the
packed-FSID reference, not receiving evidence.

Final qualified5.json binds13 passing zero-skip qualification checks, including
executed synthetic callback/transport pairs, SIGRTMIN+1, int3, real SIGSEGV and
timed detach. Separately,13 normal staged checks pass at integration. Compilation
passes. Earlier qualification failures, GDB breakpoint-deletion crash and failed
timed-detach test remain preserved. The original preparation-crash output exists
only in the tool transcript, not a separately saved DATA file. Full discovery
ends124 after600.015231 seconds with two failure markers and no summary; no
whole-suite green or unrelated repair follows. Independent final restoration
passes all ten provider hashes/modes/owners and accepted prefix marker; added
base dependency is absent and xsim-native ends stopped. Historical atime/ctime
limits and earlier failed attempts remain. Restoration is separate from outer
controller exit codes.

Sources: committed `7b546aa:docs/filesystem-identity-progress.md` and
`.cache/evidence/filesystem-identity-bootstrap-request-20261029-r4/` files
`report.md` and `finalization.json`. Next trigger is a committed helper-first-send
capture authenticating its liblaunch/liblaunch_sim caller chain, actual destination
and payload, joined to original launchd_sim handler entry/return before same-URL
filesystem receiving. The r5 observer continuation is recorded below. Live kernel dequeue r7, display
backend r4 and auxiliary receive-owner r5 remain excluded. Retain display58bfae8 and auxiliarycd7871c.
October29 still clears one and adds zero:74 new,63 cleared,11 remaining.
All four GUI checks remain false. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist; stops return to the coordinator under
CLAUDE.md without resuming a stopped brief.

### Kernel helper-first-send r5, 2026-10-29

Committed `148d857` captures the first actual helper lookup404 to helper-local1799,
reply504/raw1099 with transport0, request418/reply518 transferring helper-local4867,
and the unmatched next lookup404 to4867 with the same bounded service label.
The receiver, actual original handler entry/return, spawn704 and lsd remain
unqualified. Host liblaunch/libdyld and original liblaunch_sim caller sites
authenticate separately. This is an observer component with no original receiving
passage, numerical clear or GUI acceptance advance.

The unchanged Darling command follows owned shellspawn into helper105 before main
and first send, after two credential-related ID716209 calls. Lookup404 sends188/
receives108 to1799 with reply port1543 and label
`org.xsim.device.cf147007-324f-4105-8197-3b6723d1e046.launchd_sim`.
Request418 sends36/receives48; subsequent lookup404 sends188/receives108.
Numeric port names across tasks do not prove the same object. Generic libxpc
callout zero hits do not cover actual MIG handlers. XNU's read-only
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/mach/mig.h:105-129`
distinguishes implementation, unmarshalling stub and subsystem demux pointers.

The executed chain authenticates provider c063, host-prefix liblaunch b5cc4b46,
host libdyld0fb6eb43, original runtime liblaunch_sim fc04f193 at return
PC0x7c91f3237e0b, and authored helper1a178156. Full hashes, executable mapping
device/inode, offsets and live bytes remain in per-site proofs. Host liblaunch
has no inferred Apple provenance. Unconfigured startup callers and invalid final
frame0x21 establish no caller. Header size words remain raw, not validated payload
bounds. Receive memory beyond returned size and trailing bytes after the first
bounded NUL are not service fields. R4's static704 construction remains static.

Attempts remain distinct. qualified-controller1 refuses before controller start
because filename invocation lacks the module path. qualified-controller2 passes14
checks and runs run1, whose helper launch construction and selected-thread parent
observer fail. Outer controller0 does not qualify that capture.
qualified-controller3 passes15 checks and runs run2, a direct-loader control
without inherited shellspawn bootstrap context. Lookup404 destination0 returns
raw268435459; helper reports child minus one and exit0116. GDB0 is not the helper
result. Only run3 restores the unchanged command and reaches the pending lookup.
Helper105/birth2554721 ends by SIGALRM; command exit1 after126.923224 seconds is
not an original function return. Five helper entries/four returns leave lookup404
unmatched. Parent64/birth2554146 records255 pairs and real timed detach, without
a join to that request. Passive samples observe no lsd but cannot exclude
short-lived tasks. Final controller0 takes316.375607 seconds.

Final qualified4.json binds16 passing affected qualification checks, including
synthetic launch/attach, fork following, first send, transport/callback pairs,
SIGRTMIN+1, breakpoint trap, real SIGSEGV and timed detach. Separately,16 normal
staged checks pass at integration. No broad discovery/full-suite run repeats.
All three server-component invocations fail127 because the per-run authored
probe was not staged. There is no fresh complete-enumeration result. Latest
retained enumeration is r4's -13 with no omitted rows; old46-row successes are
not current coverage. R4's failed600-second discovery, missing separately saved
preparation-crash output, earlier qualification failures and all receiving holds
remain. Public stat, legacy/private/extended dispatch, other attachments and
restart-surviving real clients retain their exclusions.

All three owner transactions independently restore ten provider hashes,
modes/owners, accepted prefix marker, absent added base dependency and stopped
xsim-native. Historical atime/ctime limitations remain. Frozen candidate8f06def6,
fir5p and original DMG/launchd_sim/lsd pins from r4 are unchanged. No rebuild,
new prefix, snapshot edit or Apple edit occurs. Seven returned hashes and report
SHA256 verify against committed bytes and finalization.json; receipt commit_pending
is historical. Exact commands, streams, exits and timings remain in run receipts.

Sources: `148d857:docs/filesystem-identity-progress.md`,
[report](../../.cache/evidence/filesystem-identity-helper-first-send-20261029-r5/report.md)
and [finalization](../../.cache/evidence/filesystem-identity-helper-first-send-20261029-r5/finalization.json).
Next trigger is committed evidence authenticating helper-local4867's receiver
and joining lookup404 to its actual handler entry/return before unreached spawn704
and same-URL filesystem receiving. Live kernel dequeue r7, display backend r4
and auxiliary receive-owner r5 remain excluded. Historical r5 balance74 new/63 cleared/11
remaining and all four false GUI checks persist. Stops return to the coordinator
under CLAUDE.md with the saved GLM small-task restriction until2026-11-02T10:00Z.

### Display getattrlist backend r4, 2026-10-29

Committed `80ebb11:docs/native-display-progress.md` supersedes the r3 producer
hold above. Original lsd8088/birth2568751 on unchanged frozen202ba975 and
owned display-l10-prefix supplies the same staged var/db/lsd path, attrlist
`050000000a00008800000000000000000000000000000000`, capacity1084 and
options41/0x29. Original isJazz0 skips the fork-mask rewrite. The executed
tailcall preserves arguments through public getattrlist and xsim_sys_getattrlist
to xsim_sys_getattrlistat, dirfd minus2. The actual attribute read copies24
identical bytes. Installed adapter SHA256
`9a475058e95639dd5cb34b23f1e64f5976354c9c7b656186071fe3eec7c91572`
takes the FULLPATH options check at+0x2527 and rejects extra bit0x8 against
supported mask0x25, returning at+0x2810 before expansion/open/metadata/copyout.
The private legacy route is not executed. Installed public kernel SHA256
`c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61`
and frozen mapped instruction bytes authenticate the route, independently of
current source or queued candidates. Provider snapshot SHA256 is
`202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806`.

Adapter and raw public return are -45 with the same TSD errno slot still2.
The existing public cerror path yields caller -1/errno45; its errno-store
instruction was not sampled. All1084 output bytes remain unchanged at adapter
and original wrapper returns. The same URL/POSIX45 produces the exact Cocoa256
error returned with nil directory contents and retained after logging.
Read-only XNU tag xnu-12377.1.9, rooted at
`/home/sal/repo/apple-oss-distributions/xnu`, names FSOPT_PACK_INVAL_ATTRS at
`bsd/sys/attr.h:50`, FULLPATH at451 and RETURNED_ATTRS at460; ENOTSUP45 is
`bsd/sys/errno.h:146`, and errno slot1 is `libsyscall/os/tsd.h:37`.

Counting decision: add one distinct, uncleared obstacle on October29, the day
its producer establishes identity. This follows the held ENOENT precedent:
October26's unidentified -43 stayed held until October28 authenticated the
missing-path producer, then counted it on October28. Here the directory failure
was held because no distinct producer was proved. The measured options rejection
now proves one. It is distinct from October26's counted/cleared common-attribute
raw-22 rejection, October28's FILEID/PARENTID common0x06000000 raw-45 rejection,
and the nested common0x80000200/volume0xc0062000 request with failed MountInfoPrepare.
This request has common0x8800000a, no volume attributes, and fails on an options
bit before metadata, not any of those attribute predicates. Equal errno45 alone
never establishes equality. Earlier bootstrap enumeration scopes `04ef4fb`,
`41d25dc`, `6b23ae9`, `53d26ff` still lack their backend tuple. They remain
held, possibly the same obstacle, with no separate count or retroactive date.
Promote the existing display directory node, not an additional duplicate node.
R2/r3 path/error refinements add no counts beyond this one resolved hold.
Two later bv1p failures and FILEID/PARENTID receiving stay unresolved.

Original continuation: after nonnull autoreleasePoolPush, CoreServices+0x1706a5
calls systemContainerURL; +0x1706ab returns nonnull object140527990227120.
Its contents are not decoded. The independent client log records registration
API entry+0x1bcaa2, no return. Helper exit1 predates the capture and supplies no
registration outcome. Nonnull systemContainerURL neither repairs directory
enumeration nor clears registration. Database bootstrap and app-registration
return remain unmeasured. Kernel packed-attribute qualification is queued after
current receiver work, not installed or measured as a repair.

One live original3 attempt follows retained incomplete export/prelaunch refusals
and six fixture-cache setup errors. The frozen591-file source3 generation passes
109 selected checks before attach, with ordinary signal, trap and final fault
preserved. No broad discovery or current green full suite. Authenticated SIGTERM
runs cleanup: failure null, observation_qualified false, five reversals0,
candidate ECHILD true and host run3 exit0. Backend128MiB truncation remains.
Automatic and independent restoration pass supervisor8381/birth2598272,
server8389/birth2598286, ten providers/687 assets and owner/Mach/input/bridge/
quiet census. Bridge2975466/birth2197502 stays live. Cleanup is not natural exit;
earlier failed attempts/restorations and unexplained bridge loss remain history.

Sources: [report](../../.cache/evidence/display-getattrlist-backend-20261029-r4/report.md),
[join](../../.cache/evidence/display-getattrlist-backend-20261029-r4/getattrlist-backend-join.json),
[lineage](../../.cache/evidence/display-getattrlist-backend-20261029-r4/installed-lineage.json).
Their hashes, installed lineage and join-source GDB stream are checked in the
tree metadata. Report's commit-pending/no-metric-change wording describes the
owner dispatch before this reconciliation. Balance75 new/63 cleared/12 remaining;
October29 adds one and clears one. All four GUI acceptance checks remain false.
Kernel r5 retains its historical scope; kernel r6 `b9ab82e` is integrated below.
Auxiliary `6a66dd6` is integrated below. Live kernel
dequeue r7, display database r5 and auxiliary continuation r6 stay excluded.
Packed-layout research is offline preparation, with no installed repair. Stops
return to coordinator under CLAUDE.md; the saved GLM small-task restriction
through2026-11-02T10:00Z persists.

### Auxiliary original caller return r5, 2026-10-29

Committed `6a66dd6` measures the corrected post-main transport path. The unchanged
corrected R4 source observes original lsd167/birth2477431 execute main and
68 transport entries/67 returns with one pending receive. Its raw frame
candidates remain unvalidated and establish no original caller ownership.

Two qualified source4 captures authenticate executed original libxpc call
VM0x289ef and return0x289f4. Run2 lsd155/birth2564690 and run3
lsd154/birth2595582 each bracket two joined request716209/response716309
exchanges, each returning0. Both original callers return0 with matching
process/thread births and stack pointer. Backing image/inode/device, full image
hash and live instructions authenticate both sites. Requests declare44 bytes;
responses declare44 within retained128-byte buffers; options3 select send and
receive. No packet-body or argument semantics are inferred. XNU reference is
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/ipc/mach_msg.c:834` and `:865`.
Raw frame candidates remain unvalidated even though the selected executed sites
now authenticate. Run2 records9 entries/8 returns, run3 records126/125, each
with one pending receive. The report corrects an earlier armed-only progress
claim with the complete executed log.

All three parents execute main and activation call/return. Helper exits1 at
120.975922/122.400523/122.209185seconds lack public spawn/wait returns and
supply no errno or backend diagnosis. Pre-attachment intervals are
225.435497/258.403048/205.713114seconds; debugger intervals are
75.603073/43.848475/96.711204seconds. Bounded detach validates TracerPid0;
registration completion refusals remain. userContainerURL itself, its external
return, volume receiving and registration completion remain unreached. No
numerical clear, backend diagnosis, new count or GUI acceptance follows.

All four frozen generations verify594 files each. Source1 passes138 focused
checks; source2 passes140. Source3's140-check qualification fails because the
synthetic fixture removes all remaining sites before its final fault, producing
exited instead of fault. That rejected generation never attaches to Apple.
Source4 preserves production re-arming and passes140 checks with zero skips
before both later captures. Separately, the normal staged hook passes86 checks.
These scopes establish no green full suite; historical discovery failures and
all earlier attempts remain. All six returned source/test hashes match source4
and the committed6a66dd6 bytes, rather than current WIP.

All three transaction restorations pass independently and end stopped. Both
owned restart/setup recoveries and final provider/device/exposure/account
metadata/byte equality with quiet tracer-free census pass; final owner exit137.
Full mutable-prefix equality is not claimed. All three prior R4 frozen
generations, its failed attempts and preparation refusal remain unchanged.
Existing va1p/provider65425a4d/serverb8940fae is reused, with fresh full DMG,
ten-provider, snapshot and exact server provenance authentication. The retained
mount permission warning accompanies the actual existing read-only FUSE row.

Original lsd SHA256 is
`c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1`;
libxpc is `e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313`;
DMG is `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`;
provider snapshot is
`65425a4d23c7bcc2255bdfab0426b8f5ba32c003f27e59810b4915099df43f18`.

Sources: committed `6a66dd6:docs/native-kernel-aux-progress.md`,
[report](../../.cache/evidence/native-lsd-receive-owner-20261029-r5/report.md),
[final verification](../../.cache/evidence/native-lsd-receive-owner-20261029-r5/final-verification.json),
[final caller witness](../../.cache/evidence/native-lsd-receive-owner-20261029-r5/original-caller-witness.json)
and [run2 caller witness](../../.cache/evidence/native-lsd-receive-owner-20261029-r5/data/attempt2-original-caller-witness.json).
The tree hashes these receipts and retained qualification inputs. Report and
receipt commit-pending language describes the pre-commit handoff now committed
as6a66dd6. Kernel r6 is integrated below. The auxiliary measured trigger is a qualified, authenticated userContainerURL
request, complete response and actual external return in one lifetime within
unchanged bounds, preserving these caller witnesses. Stops return to coordinator
under CLAUDE.md with the saved GLM restriction through2026-11-02T10:00Z.

### Display async seeding mapdb r7, 2026-10-29

Offline reconciliation from metrics `093685a` integrates committed display
`ce6e239` only. Kernel `f24bb3d` and auxiliary `27cbbf2` remain pinned. Live
kernel r10/display r8/auxiliary r8 and uninstalled contract `30ae81a` are excluded.
The entry HTML SHA-256 is
`58c4c2e98915fa670bd32e12f9bf34b6e7d75426658fef7f25cc85ed1bb5db84`.
This is an offline evidence reconciliation, with no original run or gate change.

Committed ce6e239 authenticates original lsd11015/birth3055168 dispatch at CoreServices+0xb7a46 with queue140362046795136, block140737486256800, invoke134392331008800, builder140362046797968 and flags0900. Output01 at dispatch is preparation. Copied block134391450853088 executes at+0xb7b20 on worker11194/birth3097628, distinct from main11015/birth3055168, retaining invoke/builder/flags. Enumeration entry0x50f37 with nil argument/flags9 returns Boolean0 at0x510ac to consumer0xb7bb3 with matching entry/return caller, block and builder. syncWrite0xb7c58 retains synchronous context140360973053696 and completion00; callback0xb7d2b has nil error and the same context/builder. Tailcall0xb7d47 executes setSeedingComplete:NO; syncWrite returns0xb7c5d, group leave0xb7cb1 and complete worker return0xb7cce match the original caller. The worker finishes with incomplete seeding. Lower enumeration cause and causal mapdb endpoint join remain unmeasured. Registration Boolean0/Cocoa4097/INVALID proxy repeats; pid124 log text is not Linux/audit endpoint authentication. Helper exit1 is separate.

No distinct new blocker or clear without a joined producer. Hold the lower enumeration failure against the counted80ebb11 FULLPATH options rejection, earlier held Cocoa256/POSIX45 directory enumeration, registration-43/Cocoa260/POSIX2, SpringBoard r41 context-lock/mapdb reply and r48/r49/r51 carrier readiness/merge/service launch without its selected consuming receive. No identity equality, distinct lower cause or endpoint authentication follows from matching log errors. Preserve6370606 consumption, zero FSID/retained-13, FILEID/PARENTID and both bv1p receiving scopes. Balance75/63/12,18 daily rows,October29 one new/one clear,GUI0/4 unchanged.

The prior r6 statement that asynchronous completion was unmeasured is historical.
R7 measures the worker's complete return with incomplete seeding. Nil callback
error and the earlier output01 do not establish successful enumeration or seeding.
The false enumeration operation is joined across dispatch/copy/worker/consumer;
its internal producer and the client mapping failure are not causally joined.
Pid124 in the error text cannot be equated with Linux lsd11015 or an audit identity.

Eight returned allowed/report hashes verify, seven source/note hashes against git ce6e239 and the report against its raw receipt;593 frozen source files verify.111 frozen pre-attach checks and14 affected checks pass separately from preserved115 coordinator staged checks and predecessor115 private-index checks; no new hook/full-suite run. Fixture preparation, two entry-auth refusals and missing-cache qualification refusal precede one original launch. Controller failure null, broader qualification false, observer cleanup errors empty, backend128MiB capped. Five staging reversals pass; managed service-removal errors remain recorded separately. Automatic and independent restoration pass accepted11396/birth3103661, server11404/birth3103673, ten providers/687 assets and bridge2975466/birth2197502.

The run receipt records exit0 and 936.5876443249981 seconds. The raw operation
log SHA-256 is `9d8b690bd46e9e5f222ffe6246dba66d8d96815ef3e15a8d342a317435ac6df1`;
all fourteen join assertions verify against retained raw state. Original
CoreServices SHA-256 is `f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be`;
provider snapshot is `202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806`.
No Apple/provider changes or installed repair follow. The frozen source and
qualification receipts, rather than live display r8, define this scope.

Evidence: `.cache/evidence/display-async-seeding-mapdb-20261029-r7/`
(`report.md`, `returned-hashes.json`, `database-operation-join.json`,
`allattempts.json`, `source-manifest.json`, `qualification.json`,
`predecessor-pins.json`, `predecessor-qualification-verified.json`,
`run2-command.json`, `run2-host.json`, `lsd-authentication.json`,
`installed-lineage.json`, `lifecycle-summary.json`, `registration-log.stdout`,
`observer-cleanup.json`, `managed-cleanup.json`, `restoration.json`,
`final-verification.json`, `independent-restoration.json`,
`independent-final-verification.json`). Linked original2 receipts preserve
command/environment, original image authentication, capped backend log and
restoration checks. The report is untracked evidence pinned by returned-hashes;
seven source/note paths are verified directly against git `ce6e239`.

All 100 nodes and their inferred/stale markers and prior history remain.
Source hashes are refreshed after the ledger/index edits. Offline validation
covers raw and committed joins, links/anchors, dates/arithmetic/chart equality,
JavaScript, rooted DAG and all 100 hovercards; it makes no browser/layout claim.
The final HTML digest belongs only in the research report/coordinator commit.
Saved stops and the GLM restriction through 2026-11-02T10:00Z remain binding.
Next authenticate the lower enumeration operation producing Boolean0 and join its producer/consumer to the actual mapdb endpoint before reconsidering held identities or counts.

### Display false branch database r6, 2026-10-29

Offline reconciliation from4be94b5 integrates committed display5b55edc source
and note only. Kernel4a574b2 and auxiliary1f1ed47 retain their scopes. Live
kernel r9/display r7/auxiliary r7 are excluded. Contract30ae81a remains offline
and uninstalled. Entry HTML SHA256 is
`6983ea6342e85e2e4573437d9bf2a5c74aa9e28bddaa05b252fabb27b72eacd4`.

Original lsd9996/main-thread birth2882368 repeats the installed FULLPATH
rejection, nil directory and Cocoa256 on provider202ba975/display-l10-prefix.
Original CoreServices SHA256 is
`f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be`;
provider snapshot SHA256 is
`202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806`.
Frozen provider/capsule snapshot bytes and four capsule files verify offline.
After actual isLightweightSystemServer AL0, CoreServices+0x1706e7 calls
userContainerURL on the same defaults receiver140266617993968. At+0xc166e
container_query_get_single_result receives query124966398871744 and returns
container124966394682880 at+0xc1673. Authenticated intervening instructions
preserve that result in R15 and pass it to container_get_path. Its return at
+0xc1687 supplies this actual path:
`/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1/device/data/Containers/Data/InternalDaemon/2E2E636F-5076-4DB0-8CDE-98D15D03E69F`.
The getter entry is not a separate stop; no lower wire payload is decoded.
userContainerURL returns140263933630576 at+0x1706ed; objc_release at+0x1706f8
consumes exactly that object after retain-autoreleased-return. URL private
contents remain undecoded; lower errno0 samples are not API results.

sharedServerInstance returns context140266618001248, SetDatabaseExecutionContext
consumes it and DatabaseExecutionContext returns it. That exact context is the
beginServerDBBootstrap: receiver at+0x170815 and entry+0x37407, with block
140737486257264 and output140737486257416 initially00. The actual selector
_perThreadContextsLock_createPerThreadContextForThisThread at+0x3744d uses
that receiver and returns140263933630008 at+0x37453. At+0x3746a the same block
calls original invoke124967279791304. Callback initWithIOQueue: uses builder
140265275813408 and queue140265275815520 and returns the same builder.
createAndSeedLocalDatabase: executes at+0x170d35 with that builder/output;
its actual return at+0x170d38 has output01. Callback returns at+0x3746d;
synchronous bootstrap returns void at+0x17081a retaining01. Raw RAX samples
4612230909487289737,0,124967250624552 respectively are not API status.
All new sites have original mapped-image hashes, live byte authentication and
matching main-thread birth. Identity assertions pass. Static disassembly pins
the01 write at+0xb79dc before asynchronous seeding dispatch. Async completion
remains unmeasured; a synchronous return/flag proves no completed seeding.

Original Preferences registerApplication: at CoreServices+0x1bcaa2 now returns
Boolean0, measured as unsigned-char objc_msgSend by the committed helper at
`tools/display_ls_client.c:40`. Logs show mapdb mapping retries0 through9 and
Cocoa4097 for com.apple.lsd.mapdb. The later applicationProxyForIdentifier:
returns0x7a44e97054c0 but its original description is INVALID. This is false
registration, not OSStatus success. The earlier helper exit1 remains separate.
The late API return occurs within unchanged bounds before controller cleanup.

Counting decision: no new blocker and no clear. Compare SpringBoard r41's
context-lock owner waiting for a mapdb reply, r48/r49/r51's carrier readiness/
merge/service-launch scopes without selected consuming receive, held registration
-43 and earlier enumeration Cocoa256/POSIX45. No producer/transport/consumer
join proves this display mapping failure equal to or distinct from those waits
or the installed rejection. Error4097 alone supplies no backend cause. Follow
the earlier held-ENOENT precedent: count only after a distinct producer is
joined, as80ebb11 did for options0x29/0x25 and FULLPATH. A newly observed API
return or01 flag clears no obstacle. Keep mapping failure held, preserve the
80ebb11 count,6370606 shared-memory consumption, earlier error conversions,
FILEID/PARENTID receiving and every other receiving hold. The ledger remains
75 new/63 cleared/12 remaining over18 daily rows, October29 one new/one clear,
GUI0/4; CSV is byte-identical to4be94b5. No extra tree blocker is counted.

The593-file source2 manifest and all eight returned hashes verify against
frozen bytes and git5b55edc, including unchanged allowed files and report.
Qualification pins36 inputs plus stdout/stderr. Source/qualification SHA pins
are distinct from actual result evidence.111 pre-attach and14 affected checks
pass. The child separately ran115 hook checks with its private index; the
coordinator's115 normal staged checks are a separate scope, never summed.
The fixture preserves SIGRTMIN+1, int3 and final SIGSEGV. No full suite ran.
Missing PYTHONPATH/image/bridge inputs, interrupted symlink-following copy,
corrected fixture-key failure and missing original1 output directory are
preparation refusals, not original attempts. Only original2 launches originals.
Command/environment, exit0 and1059.305s remain recorded. Fresh entry-auth4
verifies accepted9360/server9368 and bridge2975466; no prior output or published
receipt was overwritten. Predecessor report/returned hashes/join/static pins verify.

Observer ends following-operation/error null and detaches. Authenticated
controller SIGTERM uses existing cleanup, ending failure null but broader
observation_qualified false for incomplete readiness witnesses. Five reversals
exit0, candidate ECHILD and error-free observer cleanup remain separate facts.
Backend128MiB cap/truncation persists. Automatic and independent restoration
pass accepted supervisor10391/birth2941476 and server10399/birth2941494,
ten providers,687 assets and owner/Mach/input/quiet census. Live bridge2975466
retains its inhibitor. Prior restoration failures and bridge loss remain history.
Saved stops and GLM small-task-only through2026-11-02T10:00Z persist.

Evidence: `.cache/evidence/display-false-branch-database-20261029-r6/`
`report.md`, `returned-hashes.json`, `database-operation-join.json`,
`source-manifest.json`, `qualification.json`, `registration-log.stdout`,
`restoration.json`, `final-verification.json`, `analysis-inputs.json`,
`predecessor-pins.json`, `preparation-history.json`, `staged-hook.json`,
`affected-tests2.stderr`, `run2-command.json`, `run2-host.json`,
`lifecycle-summary.json`, `independent-restoration.json`, `installed-lineage.json`
and linked receipts. No containers, source edits, browser or full-suite tests
are part of this refresh. Index/staging and commit remain coordinator-owned.
Offline validation passes593 frozen source files, eight committed-file/report
hashes,36 qualification inputs and both output pins, five linked result-file
hash pairs, four predecessor pins, disassembly/source-log joins and frozen
provider lineage. Independent restoration receipt and its five command exits
verify. All18 dates/daily/cumulative arithmetic and embedded chart rows match;
67 Markdown links/anchors resolve. Node VM executes the actual JavaScript with
a synthetic DOM:100 unique nodes/99 rooted acyclic edges,15 inferred links,
four stale markers, all100 hovercards/ancestry, search, critical/open filters,
collapse/expand, chart toggle, Start/Now/Fit, zoom and pan pass. This is offline
logic validation, with no browser rendering or layout claim. The coordinator
commit records the refreshed HTML digest. No previous outputs are rewritten.
The scoped HTML correction also updates the goal and owner hovercards, entry
and owner commits, exclusions, committed display-note reference and counting
rationale. Embedded result pins now include the r6 report, operation join,
qualification outputs, lineage, restoration, source manifest, affected tests,
private-index hook and committed source/note bytes. Historical pins and scopes
remain available. All 100 nodes and their inferred/stale markings are retained.
Auxiliary r7 has returned but remains queued for later reconciliation.
Next trigger is committed original asynchronous seeding/mapdb endpoint evidence
joining the post-bootstrap operation to the client's mapping failure and false
registration, or separately returned owner evidence. Recompare held identities
before any numerical change.

### Display database bootstrap r5, 2026-10-29

Offline reconciliation from metrics `24e85cb` integrates only committed display
`2166b3e`. Source files are read from that git tree, never concurrent display
work. Kernel `b9ab82e` and auxiliary `6a66dd6` retain their prior scopes.
Returned kernel dequeue r7 is queued for separate reconciliation; live display
r6 and auxiliary r6 are excluded. Contract `30ae81a` is offline preparation,
with no installed packed-layout repair. No new distinct obstacle or clear is
measured. The balance stays75 new/63 cleared/12 remaining across18 daily rows;
October29 remains one new and one clear, and GUI acceptance remains0/4.

Original lsd9065/main-thread birth2732154 repeats the installed FULLPATH
options0x29 rejection, raw minus45/caller errno45, nil directory contents and
Cocoa256 error on unchanged provider202ba975/display-l10-prefix. The next
systemContainerURL call at CoreServices+0x1706a5 uses defaults receiver
125225172746752. Its actual return at+0x1706ab is140461107866976. Following
retain-autoreleased-return, original objc_release at+0x1706b6 consumes exactly
140461107866976. No textual URL getter executes; path and contents remain
undecoded. The next selector at+0x1706ce is isLightweightSystemServer on that
same receiver125225172746752. At+0x1706d4 its actual boolean AL is0. Full RAX
125225172746752 is not a returned object or status. TSD errno0 samples before
and after the call are not API error results. All five continuation events
share the same original main-thread birth, with authenticated image hashes,
live instruction bytes, registers and bounded caller chain.

The later false branch, user-container request, database operation and
beginServerDBBootstrap call/response remain dynamically unmeasured. Static
next instructions are preparation. Original Preferences logs registration
entry at CoreServices+0x1bcaa2 without a return. Its helper exits1 after121.6s
before the lsd capture, which supplies no registration status. The observer
detaches with following-operation/error null; controller cleanup is not a
natural lsd exit or API completion. Commit6370606 consumption, the counted
80ebb11 rejection and every earlier error/receiving scope remain preserved.

Both593-file frozen generations and all six returned hashes verify against
the evidence and git2166b3e. Source2 passes111 selected checks before attach;
14 affected checks and115 normal staged checks are separate scopes. The fixture
executes the new expressions/transitions with SIGRTMIN+1, int3 and final SIGSEGV.
No full discovery follows. Original1 qualification was stopped before controller
launch for environment forwarding, with empty output; only original2 launches
originals. Exact command/environment, exit0 and786.22s are retained.

The initial authentication recheck reused predecessor original3 output and
refused its existing final-mach-owned directory. Routine final-input, bridge
and owner records there were refreshed before refusal. Published predecessor
report/join/lineage/lifecycle and independent restoration remain preserved.
Corrected fresh entry-auth verifies supervisor8381/birth2598272,
server8389/birth2598286 and bridge2975466/birth2197502 before the run.
Controller-directed authenticated SIGTERM after defaults_branch_result uses
existing cleanup, ending failure null/observation_qualified false. Five staging
reversals exit0 and candidate final ECHILD is true. Backend retention is128MiB
and explicitly truncated. Automatic and independent restoration pass accepted
supervisor9360/birth2762673, server9368/birth2762684, ten provider hashes,
687 assets and owner/Mach/input/bridge/quiet census. Bridge2975466 remains live
with its inhibitor. Earlier bridge loss and restoration failures remain history.
Saved stops and GLM small-task-only through2026-11-02T10:00Z remain binding.

Evidence: `.cache/evidence/display-database-bootstrap-20261029-r5/`
`report.md`, `returned-hashes.json`, `database-bootstrap-join.json`,
`source-manifest.json`, `source2-manifest.json`, `qualification.json`,
`affected-tests.stderr`, `preparation-history.json`, `entry-auth.json`,
`entry-auth2.json`, `entry-auth.stderr`, `entry-authenticated.json`,
`lifecycle-summary.json`, `independent-restoration.json`, `installed-lineage.json`
and linked frozen/restoration receipts. No container or original-process tests
run for this refresh. Offline validation passes all source/result SHA-256 joins,
18 CSV dates and daily/cumulative arithmetic, embedded chart equality,0/4 GUI
flags and40 Markdown links/anchors. Headless Chromium passes JavaScript syntax,
100 unique nodes/99 acyclic parent edges, dates,15 inferred links and4 stale
markers, render, hover cards/ancestry, search, critical path, open filtering,
collapse/expand, chart toggle, Start/Now/Fit, zoom and pan. Entry HTML SHA-256
is `6e4896eed3a5687061fbbdd0155dccb3c3fffac9ea19c6b23d281b1e25df5ef2`.
CSV remains byte-identical to24e85cb. Index and commit remain coordinator-owned. Next trigger is a committed authenticated false-branch
operation/consumer or registration return, or separately returned owner evidence.

### Kernel lookup receiver r6, 2026-10-29

Committed `b9ab82e` authenticates the helper's fresh lookup destination and its
queued request in host launchd. This narrows the existing helper dispatch gap;
it establishes no distinct new obstacle or numerical clear. The balance remains
75 new/63 cleared/12 remaining, with October 29 one new and one clear. Display
`80ebb11` and auxiliary `6a66dd6` retain their integrated scopes. Live kernel
dequeue r7, display database r5 and auxiliary continuation r6 stay excluded.

Final run2 helper Linux118/birth2653839, audit27/version46, executes authenticated
main. Task0x7de5dc037c90 and its Process/dtape back-pointer authenticate Linux
identity separately from audit identity. Initial lookup404 to local1799 returns
504/raw1099; request418 transfers fresh local2307. Local2307 is index9,
generation3, right type1, object0x7de5dc030470. That object's receiver task
0x7de5dc00b0d0 has audit1/version2. Independent Process/dtape back-pointer,
Linux38/birth2649376, command `/sbin/launchd` and mapped host image authenticate
host launchd in fir5p. Its receive6663 is index26, generation7, right type3.
Both namespaces and raw entry bits come from this run, not r5's local4867.

The complete helper188-byte and server196-byte packets have identical bodies
after their respective24-byte and32-byte headers. The independent transport send
length bounds the raw helper packet, whose apparent header size is retained
verbatim. The exact parent service label ends at the first bounded NUL; trailing
bytes have no inferred meaning. Copy-in and enqueue return0. The resulting
queue has this kmsg at its head, msgcount1 and sequence0. No matching final
copy-out is observed before helper SIGALRM. First404 and418 actual copy-out
entry/return in the host launchd task are delivery controls on a different
receive name. Queue ownership/enqueue prove neither actual dequeue nor actual
handler entry/return, original parent advancement or lsd. Missing copy-out does
not exclude every alternate receive path or identify a backend defect.

The server records61 copy-ins,61 sends and60 copy-outs, with their returns and
no errors, then detaches after140.338seconds. The parent records254 transport
pairs and detaches without joining the pending request. The unchanged command
exits1 after124.263681seconds; final helper transport return, spawn704, lsd,
original CSI/VolumeID/FSNode and receiving acceptance stay unobserved.

Run1 retains its raw port/task evidence but incorrectly used audit PID for a
Linux `/proc` read, so its Linux process attribution is unqualified. Run2 corrects
the join using dtape context, Process `_dtapeTask` back-pointer, `_nspid` against
audit PID and `_pid` for Linux identity. The fixture separates Linux/audit PIDs,
exercises copy-in/send/copy-out and returns, then raises SIGRTMIN+1, breakpoint
trap and a fault. Final pre-capture suite-v1 qualification passes17 affected
checks. The normal staged integration passes12 checks separately; the report's
no-hook/commit-pending statements describe the pre-commit handoff. Neither is a
full-suite pass. Retain initial missing-PYTHONPATH qualification, missing observer
mock, root-owned pycache compile failure and successful DATA-pycache retry.

Both current transactions and independent stopped readbacks restore all ten
provider hashes/modes/owners, accepted marker and absent added base dependency.
All three predecessor stopped restorations and seven predecessor file hashes
also verify. Candidate snapshot is
`8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053`;
original DMG SHA256 is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`;
original launchd_sim SHA256 is
`8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`.
The server executable SHA256 is
`71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da`.
No rebuild, new prefix, Apple edit or installed repair occurs. The per-run authored
enumerator is not invoked; no fresh enumeration follows and retained result is
-13 without omitted rows. Earlier46-row successes remain historical. Public
stat/private/extended/attachment/restart coverage and original receiving remain
unqualified. Earlier timestamp gaps and no atime/ctime restoration claim, r4's
missing crash output and600-second failed discovery, r3 mapped-provider hashing
gap, r5 direct-loader control/staging failures and every earlier full-suite and
provenance exclusion remain. Read-only auxiliary sources do not qualify this
candidate. XNU `osfmk/ipc/ipc_entry.h:153-155` describes its own generation
contract; candidate debug types/raw bits supply this run's proof. XNU
`osfmk/ipc/ipc_kmsg.c:4257` is a regular copy-out reference, not delivery evidence.

Sources: committed `b9ab82e:docs/filesystem-identity-progress.md`,
[report](../../.cache/evidence/filesystem-identity-lookup-receiver-20261029-r6/report.md),
[finalization](../../.cache/evidence/filesystem-identity-lookup-receiver-20261029-r6/finalization.json)
and [event summary](../../.cache/evidence/filesystem-identity-lookup-receiver-20261029-r6/large/event-summary.json).
Five returned hashes match the committed result; the tree pins these evidence
hashes and the committed progress note, excluding WIP. Next measured trigger is
current queue/receive-set membership and actual dequeue, before handler selection
or any backend change. Stops return to the coordinator under CLAUDE.md with the
saved GLM small-task restriction through2026-11-02T10:00Z.

### Kernel zero-size receive r7, 2026-10-29

Offline refresh from `a011b91` integrates committed `bc7f30d` only. Display
`2166b3e` and auxiliary `6a66dd6` retain their scopes. Separately committed
auxiliary `1f1ed47` is queued next; live kernel r8/display r6/auxiliary r7 are
excluded. Contract `30ae81a` remains offline and uninstalled. This observation
checkpoint establishes no original-process advancement, blocker clear or new
obstacle. Counts stay75 new/63 cleared/12 remaining, October29 one new/one clear,
18 daily rows, and0/4 GUI acceptance checks.

Corrected run2 helper Linux118/birth2772114, audit27/version46, task0x7f308c03a5c0,
local2563/index10/generation3/right1 joins object0x7f308c035cd0. Receiver task
0x7f308c00b0d0 authenticates host `/sbin/launchd` Linux38/birth2767578,
audit1/version2, via Process/dtape back-pointer; receive6151 is index24/gen7/right3.
Helper188/server196 packet bodies match after24/32-byte headers. Copy-in/send
return0, with pending kmsg0x6141658d3190 on queue0x7f308c035cf8.

Fresh waitq full ID262146 resolves through index2/generation1 to a valid leaf
with matching ID and set0x6141658cc8e8/wqset_id262146. Host launchd port-set
right1799/index7/gen7/type8 names enclosing ipc_pset0x6141658cc8c0. Executed
ipc_mqueue_add on that pair returns0; membership after return matches. No matching
remove is observed. Initial404/418 copy-out controls use a different host set5123,
leaf262145; they do not deliver this pending request.

Actual ipc_mqueue_receive_on_thread on set0x6141658cc8e8 has option0x104,
max_size0, timeout0, interruptible1 and thread0x7f308c00ca08. Nested selector
executes on the pending queue with that set and saves0x10004004,
MACH_RCV_TOO_LARGE, msize188, receiver_name6151, seqno0, kmsgNULL. The snapshot
after selection retains msgcount1/seqno0 and the same head0x6141658d3190.
The selector returns void; raw RAX is retained separately, not a function result.
Outer wait_result10 is THREAD_NOT_WAITING with the same saved state. A second
receive returns10 with saved0x10004003/MACH_RCV_TIMED_OUT; stale union bytes are
not delivery. This is executed selection without removal, not an inferred
membership or a delivered handler.

Final capture detaches without observer errors after140.094 seconds:193 receive
and55 select pairs,57 copy-in/send pairs and56 copy-out pairs. No copy-out matches
the pending lookup after enqueue. Helper SIGALRM ends unchanged command exit1
after124.546 seconds. Handler entry/return, lsd birth, message704, original parent
advancement attributable to lookup, CSI/VolumeID/FSNode receiving and backend
cause remain unproved. Filtered run2 covers authenticated host launchd set
receives and their selectors; no exhaustive direct-port or alternate-API absence
is claimed. Missing ordinary copy-out is not proof about every handler/backend.

Run1 separately records membership/add/zero-size selection, but hits its2000-event
ceiling after34.864 seconds, records an observer error and detaches. Its short
interval is not the final140-second interval. Replay narrows receive logging and
adds a snapshot after selection; no runner staging defect or runner correction
was measured. Only two original attempts occurred. Each has its own successful
suite-v1 17-test pre-attach qualification, exercising add/remove, receive/select,
copy-out, distinct Linux/audit PIDs, SIGRTMIN+1, breakpoint trap and fault.
12 normal staged integration checks pass separately, per the coordinator's
committed round close. Report/finalization no-hook/commit-pending fields describe
the earlier handoff. Compilation/affected whitespace pass; no repeated broad
discovery or green full-suite claim follows.

Both transactions and both independent stopped readbacks pass, preserving ten
provider hashes/modes/owners, accepted prefix marker, absent temporary dependency
and stopped owner. All five r6 returned hashes/report and both predecessor
restorations verify. No atime/ctime restoration is claimed. Each original-pins
receipt records DMG `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`,
launchd_sim `8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`,
lsd `c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1`,
and frozen snapshot `8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053`.
Server SHA is `71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da`.
No fresh enumeration runs; retained-13 is not replaced by earlier46-row successes.
Candidate8f06def6 stays receiving-unqualified. R6's initial PID attribution limit,
r5 staging/direct-loader failures, r4 missing crash output/failed600-second
discovery, r3 mapped-provider hashing gap, initial timestamp gaps, earlier
qualifications/restorations/full-suite failures, private/extended/attachment/
restart and host-stat routing exclusions remain in the preceding history.

Candidate retained source supplies ipc/ipc_mqueue.c:1087-1168,1301-1350,
mach/message.h:848,866,1090, kern/kern_types.h:81 and kern/ltable.c:103-112,
kern/ltable.h:65-112. Installed debug layouts supply offsets. Read-only user XNU
`osfmk/ipc/ipc_mqueue.c:1118-1134` independently returns from its large-message
branch before removal; its different layout is not asserted as candidate input.

Sources: committed `bc7f30d:docs/filesystem-identity-progress.md`,
[report](../../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/report.md),
[finalization](../../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/finalization.json),
[event summary](../../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/large/event-summary.json),
[qualification1](../../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/large/qualified1.json),
[qualification2](../../.cache/evidence/filesystem-identity-lookup-dequeue-20261029-r7/large/qualified2.json)
and [committed staged-check record](../coordination-2026-10-29.md).
Returned source/test/note hashes match `bc7f30d`; mutable r8 source is excluded.
Next measured trigger is the zero-size caller, host launchd event receipt and
subsequent message-sized receive route before helper SIGALRM. No backend repair
is justified yet. Saved stops and GLM small-task-only restriction through
2026-11-02T10:00Z remain unchanged. Refresh commit remains pending coordinator.

### Kernel host demand event r8, 2026-10-29

Offline refresh from `2cbf0e3` integrates committed `4a574b2` source only.
Display `2166b3e` and auxiliary `1f1ed47` retain their scopes. Committed display
`5b55edc` is queued next; live kernel r9, display r7 and auxiliary r7 are excluded;
contract `30ae81a` remains offline
and uninstalled. Observation checkpoint only: no original-process advancement,
new obstacle or clear. Counts remain 75/63/12 across 18 daily rows; October29
adds one and clears one; GUI acceptance remains 0/4. CSV bytes are unchanged.

Final run3 authenticates helper133/birth2915366, audit27/version47, lookup404
through local2307/index9/generation3 into port0x79f1d8034d60. Host launchd38/
birth2910394, audit1/version2, owns receive6667/set1799. Server task/process
back-pointers, namespaces, maps, original pins, live bytes and installed debug
layouts join them. Helper188/server196 packet bodies match after24/32-byte
headers. Original parent62/birth2914550 is separate from the demand child.

The executed zero-size caller is filt_machportprocess through
dtape_kqchan_mach_port_fill and Kqchan::MachPort::_read. Recorded ABI registers
and installed types establish arguments; textual GDB function-entry parameter
values can be stale before the prologue. The selector returns void: raw RAX
is not a success result. Saved MACH_RCV_TOO_LARGE0x10004004/msize188,
receiver6667/null kmsg/sequence0 leaves the message queued. Public kevent64
and kevent actually deliver ident1799/filter-8/flags0x61/fflags0/data6667/
udata0x100037348. Internal TOO_LARGE is not the public event status.

Actual _mportset_callback at0x1000280b0 completes at1793278549.629627 with
void return, receipt result null. Real mach_port_get_set_status request3211/
reply3311 succeeds with an OOL member list. Real mach_port_get_attributes on
member6667/flavor2 returns0 with input/output count10. Output words are
[1,0,1,5,1,0,1,0,0,0]; installed word4 is mps_msgcount1. Other member queries
also succeed. The independent read-only XNU reference is
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/mach/port.h:347-357`,
with mps_msgcount at352; it does not replace the installed layout.
Authenticated nested callers enter _job_callback, _job_dispatch, _job_start
and _runtime_fork. Two request3410/reply3510 pairs return transport0/MIG0.
Pinned static disassembly explains job-start-before-receive behavior; alternative
branches remain static, not claimed executed. No backend error is measured.

Server lines4713168,4713194-4713195 record new child136/audit29 and fork-wait
reply0. The extracted491 child-tagged lines end with death1793278551.407176.
The debugger did not follow it: executable, birth and exact exit cause remain
unauthenticated. Last pthread-canceled replies-38 do not establish that cause.
No original lsd birth or consuming handler is observed. Host transport-route
capture sees no message-sized receive on set1799/receive6667 through143.258s;
this does not cover every alternate API. Server copy-out absence covers only
57.723s, when its2000-event ceiling ends observation. Helper SIGALRM/command
exit1 after130.005s is not an original API return. No CSI/VolumeID/FSNode
receiving, registration or lsd progression follows.

Three attempts are retained, with no fourth replay. Run1 stages the parent but
fails host configuration on [vdso] before helper invocation. Busy unmount exit32
is retained; no successful live alias reversal is claimed. Later teardown and
stopped provider restoration pass. Run2 fixes executable-file filtering and
captures public event/set status/job-start. Run3 adds actual attributes and
void callback return; its wider direct-port receive filter reaches the57.723s
ceiling. R7's first34.864s ceiling and final140.094s scope remain historical.
Controller1 import failure and controller2 mocked-future test failure retain
exact streams/exits. Controller3/4/5 qualify17/18/18 checks before run1/2/3.
Synthetic coverage includes event extents, attribute-error output refusal, void
return, transport/fork/receive/select/copy-out, SIGRTMIN+1, trap, fault and timed
detach. The standalone event-extent failure/correction is recorded, but its raw
streams were not separately saved. Complete later qualification receipts remain.
The coordinator-recorded18 normal staged checks are separate from pre-attach
qualification. The pre-commit report/finalization correctly still say staged
hook pending at handoff. Final compile/whitespace pass; no fresh full discovery
or green full-suite claim. Prior receiving, timestamp/provenance, failed staged
fixtures and immutable1160-test/four-failure scope remain unchanged.

Same fir5p/frozen candidate8f06def6, paired server71be144d; no provider rebuild,
repair, Apple edit or new prefix. All three transaction restorations and their
independent stopped readbacks pass for ten provider hashes/modes/owners, accepted
marker, absent added dependency and stopped xsim-native. No atime/ctime claim.
No fresh enumeration: retained-13 and candidate receiving hold remain. R7
predecessor hashes and both stopped restorations verify without erasing earlier
r3/r4/r5/r6 limits. Original pins and frozen provider SHA-256:

- DMG `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
- launchd_sim `8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`.
- lsd `c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1`.
- Provider `8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053`.
- Server `71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da`.

Sources: committed `4a574b2:docs/filesystem-identity-progress.md`,
[report](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/report.md),
[finalization](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/finalization.json),
[event summary](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/event-summary.json),
[predecessor verification](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/predecessor-verification.json),
[preparation failure](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/preparation-failure.json),
[qualification3](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/qualified3.json),
[qualification4](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/qualified4.json),
[qualification5](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/qualified5.json).

The three independent stopped readbacks are retained separately:
[run1](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/run1/independent-stopped-verification.json),
[run2](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/run2/independent-stopped-verification.json),
[run3](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/run3/independent-stopped-verification.json).
The [first controller failure](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/qualified-controller1/receipt.json),
[second controller failure](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/qualified-controller2/receipt.json)
and [run1 final receipt](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/run1/controller-final.json)
retain the failed scopes. The [child log](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/run3-demand-child136.log)
and [pinned static disassembly](../../.cache/evidence/filesystem-identity-host-event-route-20261029-r8/large/host-launchd-disassembly.txt)
retain their attribution limits.

Report SHA-256 `bd5d1f0f886b318569f8c7fc023900a1f04a00044ab82016b254ce1f356819ce`;
event-summary SHA-256 `5797f8301225ef679c5fb702e902ac11246474fdff1d7236308e2397ad190667`.
All seven returned source hashes verify against committed `4a574b2`:

| Committed file | SHA-256 |
| --- | --- |
| `tools/observe_filesystem_identity_receiver.py` | `2017b8ae14e1c5e5c464c4a84c45c7ef87a80f28ee0e6f9c97ff4721c834f6ab` |
| `tests/test_filesystem_identity_receiver.py` | `1a08707c1ae9e9bf5a88a85b744453d3ab3de1482b814c74107e1193e4c1f5a5` |
| `tools/run_filesystem_identity_kernel.py` | `699ec8f280d92d76cd1c0085745635972bf6d0ad1ee227d8df09418291dad571` |
| `tests/test_filesystem_identity_kernel.py` | `1669b4da3f83b94c3061a556f7769a763161cba8e29f846df74cca926c477827` |
| `tools/observe_filesystem_identity_bootstrap.py` | `bb94ff1de2382f2eb242890071470314daf2882bdd2eef814c79ae994c4e6b2c` |
| `tests/test_filesystem_identity_bootstrap.py` | `f2f0357681c12b199ba0de32871f557e3bf7119083086df981ee092157bbd767` |
| `docs/filesystem-identity-progress.md` | `435be759a306d355c67d4a571eb99d4ea47ead543bbf229aa9e784e21c5e8bfb` |

The tree embeds result hashes for linked receipts, including all three original
pins, restorations and independent stopped readbacks. Entry HTML SHA-256 is
`d4a34e52cc5de92d22ece6f225d2cfa49904b5ac3265e0b7016a76eacc7c0853`.
Offline validation passes all embedded source/result hashes, relative links and
Markdown anchors, continuous daily dates, cumulative arithmetic and equality of
all18 CSV/chart rows. The100-node rooted DAG retains every parent, status and
inferred flag. JavaScript parses and executes in an offline DOM harness; all100
hovers, evidence text, inferred/stale markings, collapse/expand, search,
critical/open filters, chart toggle,36 bars/18 line points, Start/Now/Fit and
pan/zoom pass. No browser visual inspection or full-suite rerun is claimed.
Whitespace validation passes. CSV bytes and the Git index remain unchanged.

Next trigger: authenticate the demand job/child through actual failure, exit or
check-in, then join the pending lookup's first consuming message-sized receive.
No backend repair is assigned. Saved provider stops and GLM small-task-only
restriction through2026-11-02T10:00Z persist. Commit pending coordinator;
this offline child does not stage, commit, delegate or touch containers/source.

### Auxiliary next libxpc caller r6, 2026-10-29

Committed `1f1ed47` advances the measured auxiliary caller scope from `6a66dd6`.
Kernel `bc7f30d` and display `2166b3e` retain their scopes. This offline refresh
starts at metrics `dd4e350`; live kernel r8, display r6 and auxiliary r7 remain
excluded. Contract `30ae81a` stays offline and uninstalled. No distinct new
obstacle or clear: 75 new/63 cleared/12 remaining across 18 daily rows; October29
one new/one clear and all four GUI acceptance checks false.

Original lsd127/birth2786624 executes the retained libxpc call0x289ef/return0x289f4,
then 36 authenticated next call0x237ef/return0x237f4 pairs in __xpc_pipe_routine.
Each brackets one transport return with matching process/thread births and stack.
Thirty-four caller returns are0; two are raw268451844. Twenty-eight requests
carry com.apple.diagnosticd. The selected pair retains the exact172-byte request,
all108 declared response bytes and extra bytes in its172-byte receive buffer,
without OOL descriptors. Transport and original caller return0. Response service
status remains undecoded; no lookup success is claimed. The final pair requests
com.apple.cfprefsd.daemon. All212 transport entries/211 returns retain a final
receive-only main-thread operation. No request is invented for that receive.
No userContainerURL entry, request, response or external return, volume receiving,
registration completion or backend diagnosis follows. CoreServices0xc0f99 remains
a static stack/byte candidate, not an executed external return.

Three original attempts and one preparation refusal remain separate. Attempt1
lsd189/birth2734236 executes main and the retained libxpc pair, then48 transport
entries/47 returns. The authenticated, armed Foundation symlink-resolution site
at0xa3a3e8 never executes. Attempt2 fails namespace preparation before an original
launch. Attempt3 launchd_sim66/birth2766442 receives SIGFPE before main; its
optional parent observer refuses completion, with no fault cause assigned.
Attempt4 succeeds with unchanged qualified source3 and omits that optional parent
observer. No fourth original replay occurs. Attempt1 attach/observer intervals
are242.009726/60.389614 seconds; attempt4 intervals143.638648/155.671910 seconds.
Helpers return1/122.238932 seconds and0/119.260769 seconds respectively. Final
public spawn0/child38/wait0/status0 and both lsd TracerPid0 detaches are retained;
the exited parent is not a successful detach. Four hardware sites, one lsd
debugger, helper/180-second continuation/cleanup bounds remain unchanged. User
entry, readiness transport and next caller entry are unfiltered across threads;
the caller return selects its actual entry thread. No backend absence is inferred.

The initial missing-import-path invocation refuses before tests. Source1 runs141
checks with one mock-path error; its actual synthetic signal/trap/call/transport/
return/fault test passes. Corrected source2 and final source3 each pass141 checks,
zero skips, before original use. The normal staged hook's87 checks are separate.
All three594-file frozen generations and six returned code/test hashes verify
against committed `1f1ed47`, not auxiliary r7 WIP. No broad discovery follows.
All four transaction restorations, two restart equalities and independent final
provider/device/exposure metadata/bytes/account equality pass. Auxiliary ends
stopped137 with quiet census. R5's four594-file generations remain verified;
no complete R5 DATA-tree or full mutable-prefix equality is claimed. Existing
va1p/provider65425a4d/serverb8940fae are reused; no provider/backend repair.

Original lsd SHA is `c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1`;
libxpc `e039e79b5d2ab833472a0c0b091117b83c8ce30104e83dc2e3d17dbbe4d3a313`;
DMG `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`;
provider snapshot `65425a4d23c7bcc2255bdfab0426b8f5ba32c003f27e59810b4915099df43f18`;
server `b8940fae0ffc5d261b76994967769cb6a342d1286ddbc139faeac158a73ee406`.
Send/receive bits follow the read-only XNU reference
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/ipc/mach_msg.c:834` and `:865`.

Sources: committed `1f1ed47:docs/native-kernel-aux-progress.md` and observer/test;
[report](../../.cache/evidence/native-user-container-continuation-20261029-r6/report.md),
[verification](../../.cache/evidence/native-user-container-continuation-20261029-r6/final-verification.json),
[returned hashes](../../.cache/evidence/native-user-container-continuation-20261029-r6/returned-hashes.json),
[packet join](../../.cache/evidence/native-user-container-continuation-20261029-r6/diagnosticd-join.json),
[next callers](../../.cache/evidence/native-user-container-continuation-20261029-r6/data/next-caller-witnesses.json),
[original witness](../../.cache/evidence/native-user-container-continuation-20261029-r6/data/attempt4-original-witness.json),
qualification receipts `qualified2.json`/`qualified3.json`, all three execution
manifests, `launch.json`/`launch2.json`/`launch3.json`/`launch4.json`, `data/run/attempt1-4/independent-restoration.json`,
`recovery-equality.json`, `recovery2-equality.json` and `independent-final.json`.
Next trigger is committed evidence of the container-system-path caller's actual
execution/return after the completed libxpc pairs and before userContainerURL,
with the pending receive and caller witness retained within the same bounds.
Saved stops and GLM small-task restriction until2026-11-02T10:00Z persist.

## Retained qualification and integration history

The following history was moved from the current index to keep that index short.
Its dated scopes remain unchanged; r8 above supplies the latest kernel observer component result.


The following dated full/affected-suite results remain separate evidence scopes.
They are not certification of the current tree. Committed October 29 filesystem
interposition discovery times out at 900 seconds after failure markers; the
recipient and auxiliary checkpoints establish no green full suite. Committed
kernel r2 passes56 focused executions with14 lifecycle skips and7 staged runner
checks; full discovery is interrupted after1039.778s, exit-15. Separate discovery
reproduces three signal-observer failures in4 tests over map_files versus the
/proc/PID/root hash-source fallback. All933 candidate files and eight returned
hashes verify; independent provider/dependency restoration passes and the owner
is stopped. Candidate8f06def6 remains receiving-unqualified. Committed r3 adds8 runner and2
final observer checks without repeating full discovery. Its two original attaches
retain first timeout124 and successful replay2 snapshot/detach. The r3 receipt
commit_pending is historical; `5dd7873` commits the five returned files. See
`.cache/evidence/filesystem-identity-recipient-route-20261029-r2/report.md` and
`finalization.json`; their pre-commit handoff is now committed as `642f8e1`.
Auxiliary receive-owner r5 and display backend r4 retain their integrated scopes.
Kernel r6 `b9ab82e` supersedes r5 as the latest observer component. Live
kernel dequeue r7, display database r5 and auxiliary continuation r6 stay excluded. Committed auxiliary r3 verifies 594 frozen
inputs and six returned code/test hashes. An unchanged retry passes 137 focused
checks with zero skips after an incomplete launcher and two synthetic arm-check
failures; all failed attempts remain recorded. Independent restoration passes
and auxiliary ends stopped, exit 137. No broad discovery follows. Sources:
`.cache/evidence/native-lsd-current-operation-20261029-r3/report.md`,
`measured-summary.json`, `final-verification.json` and
`docs/native-kernel-aux-progress.md`. The earlier interposition scope is in
`.cache/evidence/bootstrap-filesystem-interposition-20261029-r1/report.md`.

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

Committed display r2 `8c546ec` passes109 normal hook checks, separately from
105 tests before each of two original captures and29 affected checks. Both
587-file frozen generations verify. Rejected preparations attach to no original.
Both controllers finish with failure null and observation_qualified false;
cleanup signals are not natural exits. Five staging transactions reverse per run;
backend capture is capped/truncated at128MiB. Historical bridge39733 loss has no
measured cause. Replacement2975466 and server reconnection retain intermediate
restoration failures. Final independent restoration passes supervisor6505/
birth2292142, server6513/birth2292152, ten providers,687 assets, Mach/input/bridge
and quiet census. These are scoped results, with no green full-suite claim.
Source: `.cache/evidence/display-preferences-core-services-20261029-r2/`
`report.md`, `directory-failure-join.json` and `lifecycle-summary.json`.

Display r3 `58bfae8` joins the staged var/db/lsd URL, retained attrlist/options41,
_filtered_getattrlist minus-one/errno45, and the same Cocoa256 error confirmed by
original getters. Backend producer and registration remain unmeasured; comparison
with earlier held enumeration scopes establishes no new blocker or clear.
Qualification passes107 checks before the one original run; the normal hook
passes111. Both589-file generations and six returned hashes verify. Independent
accepted restoration passes with bridge2975466 live; earlier failed preparations,
bridge loss and restoration limits remain in
`.cache/evidence/display-directory-error-producer-20261029-r3/report.md`.
The ledger retains the full joins. Next measures the backend producer and
registration before revisiting distinctness. Saved stops and the GLM restriction
until2026-11-02T10:00Z persist; no receiving, full-suite or GUI clear follows.

Latest completed discovery on immutable `44acdea` plus two pinned validation
overrides runs1160 tests:1156 pass, four failures, zero errors/skips, exit1,
1390.870seconds. Numeric-proof passes first and during discovery after the live
publication correction. Remaining failures concern nested cleanup timeout,
prearm barrier deadline, getter armed-count0 and absent signal phase marker;
causes remain unproved. Getter cleanup deleted its private raw logs. All4321
export inputs,274 external inputs,442 frozen-origin inputs and protected native/
frozen bytes are stable. Ten providers/metadata match; aux is restored stopped.
See [complete scope](../observer-suite-diagnosis-20261028.md#immutable-validation-after-gate-publication-correction-2026-10-28)
and `.cache/evidence/native-stable-full-suite-20261028-r3/report.md`.

Older1040-pass `6f13efe`,1122-test/one-failure `6d54399` and interrupted mutable
runs remain separate scopes. The publication fix preserves current identity and
atomic-publication checks/deadlines, without replacing frozen runtime helpers or
lifting held stops. Later owner WIP has affected checks and is excluded from the
completed `44acdea` scope. Next validation work diagnoses those four failures
with raw evidence preserved, before another complete run.
The 2026-10-29 [read-only classification](#full-suite-classification-2026-10-29)
names those four and finds no named failure in later discoveries.

Targeted diagnosis retains the failed full result: two host cases pass once and
two auxiliary cases pass three times, with no behavioral fix. Prearm publication
follows attachment by5.199seconds; signal-count stops after `signal_call` without
its return. The intervening operations and historical cleanup cause remain
unknown. Getter now retains fixture context and cleanup streams. See
[targeted diagnosis](../observer-suite-diagnosis-20261028.md#four-fixture-diagnosis-with-retained-inputs-2026-10-28)
and `.cache/evidence/four-fixture-failures-20261028-r1/report.md`.

Later instrumented pairs also pass without reproducing a historical failure.
Final callback/publication/fsync take0.426/35.362/30.398ms; signal return follows
its call by79.509ms, within the unchanged bound. Opt-in buffered operation
records and timeout/per-thread retention are integrated. The current staged
integration passes153 affected checks; earlier causes remain unresolved. Full discovery still
has four failures. See [instrumented intervals](../observer-suite-diagnosis-20261028.md#instrumented-arming-intervals-2026-10-28)
and `.cache/evidence/fixture-arming-intervals-20261028-r1/report.md`.

Later bootstrap maintenance reduces startup event publication from40 saves to10,
with ordered-event/release-marker/failure controls and12 profiled startup cases
passing. The child's final affected126-case run still has two nested-helper cleanup timeouts;
retained samples show server exit_group with filesystem wait channels, without
a joined kernel teardown cause. No original backboardd attachment occurred.
See [publication and exit waits](../observer-suite-diagnosis-20261028.md#observer-publication-checkpoints-and-remaining-helper-exit-waits-2026-10-28)
and `.cache/evidence/bootstrap-unote-qualified-20261028-r1/report.md`. Full
discovery's four failures remain a separate unresolved scope.

#### Historical dispatch and integration scopes, 2026-10-28

Codex child dispatch recovers with gpt-6.1-sol, high reasoning and priority
service. Recovered partial files are verified and committed in 879d414/65a0e82;
47/5 staged checks pass. Original owner continuations resume with disjoint
files and containers. Auxiliary mount exposure is integrated as 75e6b21 with 56
staged checks, but its original volume continuation remains unreached after two
helper command exits 1. Display's fresh validator/identity/System-path result is
recorded below. Bootstrap's original unote round and auxiliary's earlier startup
boundary continue independently. These scoped checks do not replace the failed
full-discovery scope above.

GLM's historical five-hour stop remains until its reported reset
`2026-10-29 06:56:55`, timezone unspecified. The usage image records 100% five-hour
and 68% weekly usage. Exact preservation, failed/recovered dispatches and current
briefs are linked from the [coordination note](../coordination-2026-10-28.md#recovered-codex-owner-rounds-prepared).

The later staged integration tree `17ce9945` runs 278 tests with three
failures. Two OwnedNestedPrelookupTests hit the seven-second loader cleanup
bound; a third observes exited instead of bounded before its go marker. The
fixture/module bytes match a prior passing scope, but neither a source regression
nor a shared historical cause is established. Raw export and read-only triage
are retained in `.cache/evidence/coordinator-staged-suite-triage-20261028-r1/`.
Auxiliary's five code/test changes remain staged after the refused commit;
measured notes are checkpointed in1ecfc52. Bootstrap owns the focused retention
and replay alongside independent frozen-volume receiving. Display continues
its original preferences request. These remain separate from full discovery.

The focused replay of the three newly observed prelookup failures passes3/3
in39.619seconds with retention only. Bounds/assertions and the C fixture remain
unchanged; timing/environment equivalence and the failure cause are unproved.
The profiler's final flush permission failure remains recorded. This replay is
separate from full discovery and from original volume qualification. See
`.cache/evidence/prelookup-fixture-replay-20261028-r1/report.md`.

### Receiving and reconciliation history retained from the index

## Received r4 diagnostic

Bootstrap r48 received `/mnt/DATA/xsim-linux-cache/native-mapdb-carrier-lifetime-20261025-r4/provider`,
snapshot SHA256 `7d2c4fec2bf2034ff74cc488f52925a3104b0f3a4ae01baf8c85b92fa913e301`.
Its exhaustive read-only inventory, server-only tar82a7f8e, paired rollback
ab12ac16/c0639e7f and complete bootstrap85fc6aad base verify. Real modern vectors,
MOVE_RECEIVE, same-lifetime kernel backup69 delivery, cross-task acquisition,
retained transport and actual public call7 signal/wait controls pass locally.
Complete receiving composition is
`729f9654589b0e60eb74ed5b0f2dd91450778ddbfbc731391a79351cb70cc3a6`,
on new owned `bootstrap-r48-prefix`, with all other companions/bridge bytes equal.

The bounded final original window joins fresh Preferences request140/right71 to
carrier139/ID0x77303074 and original launchd_sim's current receive name0x3e8b.
The parent's mach_port_construct and four channel registrations succeed.
Four matching immediate ordinary Mach-port polls return1, fflags0, data=name,
ext[0,0], after input fflags0x8000 without MACH_RCV_MSG. This is readiness;
carrier and mapdb remain queued until cleanup. No exact missing kernel operation
or backend patch follows. Higher kevent_id/qos inputs, upper copyout and original
libdispatch continuation are the next measured question. Membership/direct receive
absence is scoped to the observed client hooks, not all APIs. Backup233/69 has a
raw inactive sample; its formatter is unqualified and recipient UNKNOWN.

The whole 28,651-row diagnostic has zero drops; complete-input lifetime integrity
passes only its carrier/owner scope, runtime_clear=false. Two pre-execution errors
and three original windows remain separate, including startup timeout and recorder
cap/detach failure. The final 731,868-row observer detaches cleanly; final unload0
sends no explicit cleanup signals and leaves no original or tracer. Accepted
bootstrap85fc6aad, bootstrap-r45-prefix/v83 and the real power bridge/startup state
are restored; the diagnostic prefix stays stopped. See
`.cache/evidence/bootstrap-mapdb-carrier-receive-20261025-r48/report.md` and its
frozen handoff for exact arguments/results, coverage and limits. No runtime clear
or count change is made. Current identities above are historical after closure.

Bootstrap r49 now follows a new exact-name event through public kevent_id return 1,
with raw 72-byte copyout, flags 0x181/fflags 0/ext[0,0,0,0] and the same udata/QoS.
Original libdispatch executes its actual drain, Mach/merge branches and indirect
callee _dispatch_source_merge_evt at VM 0x1915c. The final observer retains 212
rows, counts 13,514 suppressed non-Mach RPC records and observes 44 receive-bit
RPC pairs for other names. No consuming request for the selected carrier name
is recorded; its actual receive request/return and delivery remain UNKNOWN.
Per-thread intervals, image boundary, pre-arm/detached tail and unrecorded cleanup
stops limit negative conclusions. Earlier helper-return and capped-window limits
remain separate. All three whole-input lifetime/owner analyses pass with zero
trace drops; ordinary unloads, authenticated restoration and final owner checks
pass. Composition 729f9654 and existing bootstrap-r48-prefix are reused; accepted
bootstrap-r45-prefix/v83 and the real power bridge are restored. No provider,
backend, runtime count, SpringBoard r41 Status or GUI acceptance changes.
R49 left the actual source/queue/handler route after the observed merge for
later measurement. R51's positive service-launch result is summarized below;
the selected consuming receive remains unmeasured. R49 evidence is
`.cache/evidence/bootstrap-mapdb-carrier-consume-20261025-r49/report.md`.
Frozen compact handoff SHA256 is `a8250ba73276a3506f70d5b5e026387f37fadb515960d18cc1e64ecaae06427f`.

Bootstrap r51 follows a fresh original event through source wakeup, source invoke,
the original parent block/endpoint callback and service launch for com.apple.lsd.
Its paired call returns 0 and the service PID changes from 0 to a new authenticated
original lsd. That lifetime logs container error 98, throws and disappears before
cleanup; terminal wait status is not captured. The closed 17,106-row trace has
zero drops and passes its lifetime scope, with the exact carrier and mapdb still
queued. No selected consuming receive or failed backend return is recorded.
All three r51 windows and their observer limits are retained. Accepted bootstrap
85fc6aad/bootstrap-r45-prefix and its real bridge are restored. Evidence is
`.cache/evidence/bootstrap-mapdb-carrier-handler-20261026-r51/report.md`.

The older r3 capsule `/mnt/DATA/xsim-linux-cache/native-mapdb-receive-route-20261025-r3/provider`,
SHA256 `47d95c8cf6634d464c14d063b9e5527be0e76d8038f8fdbd9716d3c9fee219ff`,
its oracle exit2/inconclusive and the older r32 exit1/fail stay immutable history.
The older qualified release97454e10 and its r2 receiving instructions remain
preserved and must not replace the retained call7/OFD composition. R4's source,
formatting and finite-recorder limits remain those of its frozen README.

## Historical reconciliation

The r33 audit retains every progress note's input Status, ledger and hashes in
`.cache/evidence/bootstrap-springboard-system-record-20261024-r33/inventory-inputs/`.
The earlier application-record abort and producer captures remain in
`.cache/evidence/bootstrap-hid-touch-property-20261024-r13/final-summary.json` and
`.cache/evidence/bootstrap-springboard-app-load-nil-20261024-r14/final-summary.json`.
The tables below are historical classification, not fresh assignments. Ownership,
held stops and exact uncertainties remain as recorded.

## Historical scopes that still lack an exact original clear

These are retained uncertainties, not a second assignment of the current
obstacles above. No count is removed because a newer process reached a later
stage or because old Status text disappeared.

| Historical obstacle | Last direct scope and present classification | Next useful independent action |
| --- | --- | --- |
| SpringBoard `startupInterfaceOrientation` receives nil CADisplay. | Counted 2026-10-22 in `bootstrap-sync-ipc-relink-v67-r1/measured-summary.json`; `bootstrap-main-display-name-v68-r1/measured-summary.json` still does not reach the exact caller. Later backlight/mainDisplay observations do not clear that caller. | Add its exact original call/return to a future justified SpringBoard window. Do not count the standalone LCD-name fix twice. |
| v26 WATCHPORTS EPERM. | `native-ctl-core-v26-runtime/watchports-exec.json` records the public exec fixture using original libc returning 1, exit 5. The same-provider retry and five v27 repeats pass; its cause stays unknown. Nano/default-role separately passed on v32 and already clears on 2026-10-16. | Kernel auxiliary can run the unchanged finite five-watch exec control on its retained provider and capture an actual failing ownership/wait branch. No policy change is justified. |
| Default-signal redelivery targets a process group. | `signal-redelivery-progress.md` proves the source defect; the reviewed candidate remains held and uninstalled. Shared HID/observer status 139 does not prove this branch executed. | Kernel auxiliary can measure child-only default SIGTERM and parent/sibling collateral counts in a shared group on the installed provider, with the actual child wait status. Candidate installation and stop/continue work stay separate. |
| Backboardd receives a Mach-port kevent with zero unote owner. | v44's `original-udata-timeline.json` joins successful DELETE, a copied callback, 64 zero unote bytes and the address-7 fault. The corrected-provider original replay in `bootstrap-v44-mach-lifetime-replay-capture-v1/resumed-run/verification.json` survives 30/90/180 s and exits 0 after 349.253 s. That bounded survival does not join exact original DELETE/delivery/receive lifetime passage. | Bootstrap and kernel should capture the current original disabled DISPATCH2 DELETE, owner and terminal acknowledgment tuple in a justified backboardd window before another backend design. |
| Early send-dead source callbacks. | Superseded isolated contract: identical probe SHA 1a17d979 fails on v12, then v17c records registration, real data 1, cancellation and exit 0 in `native-manager-priority-v17c/send-dead.json`. This is not a new Simulator clear. | No separate broad callback assignment. Reconcile historical count identity before arithmetic changes. |
| Composite early core startup. | Duplicate scopes: original v7 crosses the null hook and completes imports; v5 already completes both imports with expected cross-session error 134. The null-hook label overlaps the separately counted prepare/fork clear. Later logging waits retain their separate count; r47 clears the original distnoted unload-survival scope once. | No broad core-startup dispatch. Preserve r47's bounded lifecycle controls. |

The private file-backed memory-entry demand, libunwind personality-target
observations, unsupported service requests and partial startup waits that the
ledger explicitly marked uncounted remain uncounted. They need an actual
current failing consumer before a new blocker is recorded.

The independent read-only audit is
`.cache/evidence/bootstrap-springboard-system-record-20261024-r33/historical-audit/report.md`
and `facts.json`. It verifies 32 archived source hashes and proposes no numerical
adjustment. The source-confirmed signal distinction follows the user's XNU
`bsd/kern/kern_sig.c:1392`, `:1418` and `:3061`; disabled DISPATCH2 deferred
deletion is at `bsd/kern/kern_event.c:4211`, tag `xnu-12377.1.9`.

The separate `unload-fanout-prep/report.md` pins the historical shutdown command
to host `/bin/launchctl unload` of the launchd_sim parent-job plist, with no explicit
unload of child `com.apple.distnoted.xpc.daemon`. R47 now passes this bounded original
scope: its first normal window records seven actual terminal waits, and its retained
relaunch joins all six original child waits before parent terminal status 0.
The third r47 diagnostic is separate from that normal-gate proof. R46's genuine
logd/parent status 9 and its unknown sender/cause remain preserved. No new backend
failure is assigned from that historical timing.

## Stale and duplicate Status lines

This historical table classifies the Status blocks captured by the r33 audit.
Later current results are indexed above; these rows retain their earlier scope.

| Progress notes | Reconciliation |
| --- | --- |
| `native-display` | Its CASGetDisplays wait is stale. `.cache/evidence/bootstrap-display-api-result-20261024-r28/analysis-live/wire-summary.json` joins current Preferences 2558481/start1865041, request 40231, original backboardd `__XGetDisplays`, reply 40331 and original CASGetDisplays VM 0x19409 status 0. The two 299-byte outputs have equal SHA 48703ba7. This diagnostic was never counted as a distinct new obstacle, so its passage adds no clear. Display owns its Status correction. |
| `native-kernel-aux` | The fcntl F_SETPROTECTIONCLASS EINVAL directory failure is stale after original r21 handles requests and reaches the identity rejection. The newer mapdb Next line describes a different diagnosis. Kernel owns its correction; no extra clear here. |
| `native-kernel` | The task-name sandbox precheck is stale. `bootstrap-task-name-v61-r1/measured-summary.json` directly passes the original query, task-name right, audit and lifecycle result. Its clear was already counted on 2026-10-21. |
| `credentials`, `kqueue-spawn`, `mldr-lifecycle`, `posix-spawn`, `wait-publication` | Five copies of the v13 process-event/startup boundary. The process-event obstacle already clears on 2026-10-13; subsequent original daemon-main evidence is in v14. No five independent bugs. |
| `event-manager`, `manager-priority`, `queue-routing` | Duplicate v17c import/HID uncertainty. The datagram logging blockage is measured passed on v45 and counted on 2026-10-18. Current HID and shutdown scopes must be named separately. |
| `fullpath`, `spawn-port-actions` | Their null Task4 check-in / ignored SETEXEC actions are historical. The original check-in and Task4 corrections already have counted clears on 2026-10-15 and 2026-10-16. |
| `workloop`, `ui-spawn-state` | Their synchronous-IPC/parent-channel status is superseded by measured v37/v47 passages already counted. They do not describe current SpringBoard failure. |
| `bootsessionuuid`, `spawnattr`, `memory-entry` | Old startup memory/fault symptoms are superseded by the original firehose, camera-model, memory-warning and later HID captures. Preserve private-backed unsupported scope and exact old fault uncertainties above. |
| `checkin-lifetime`, `mach-aux` | The surviving-daemon issue belongs to the one shutdown scope above, cleared by r47's original lifecycles. Component signal correction alone did not establish that clear. |
| `mach-timer`, `process-events`, `vanished` | Broad startup/GUI-acceptance limits following component success. These do not add distinct measured obstacles. |
| `fresh-launch`, `message-receive`, `policy-admission`, `server-composition`, `spawn-policy`, `thread-policy` | Dormant source/integration gates, not newly measured runtime obstacles. Existing admission, identity, signing and provider-filter stops remain binding. |
| `audit-generation`, `bank-voucher`, `bootargs`, `mach-msg2`, `mach-receive-right`, `proc-identity`, `thread-wait-timer`, `work-interval`, `xpc-shmem` | These nine historical notes have no first Status block. Their scoped component results and unsupported limits supply context, not nine current blockers. |

No other owner's note is edited by bootstrap. The relevant stale Status
corrections were sent to the display and kernel leads. The kernel validity r6
Codex/Claude rejections, earlier semantic stops and signing/validity holds stay
as recorded in `docs/coordination-2026-10-24.md`; this inventory resumes none of
them.

## Historical assignment order, October 26

This retained receiving order predates the current measured dependencies above.

Ready permitted receiving or measurement takes the next appropriate owner slot
before optional model evaluations. Display r7 has received the frozen OFD client;
r8 uses the same prefix/provider for the later post-getter FrontBoard call/return.
Bootstrap r51 positively observes original service launch and awaits a corrected,
reviewed and validated auxiliary candidate before another carrier replay. R3
owns the concrete cdhash/test corrections and next user-container query; the
completed GLM candidate is not approved for receiving. No consuming-kernel design is
assigned from its queued-message observation. A future SpringBoard r41 selection
must be authenticated independently. Preserve r47's lifecycle controls and the
accepted bootstrap composition. Existing lsd provider routing and all separate
validity/signing/filter stops remain binding.
See [the coordinator workflow](../coordinator-workflow.md).
### Contract and platform history

Read-only [volume-contract analysis](../kernel-volume-attributes-contract-20261028.md)
identifies CAPABILITIES as the nested preparation decoder's only required
returned volume field. A conservative unknown descriptor with truthful partial
packing was originally proposed to advance preparation. Its primary original
receiving result is now measured above. The
mount-ID getter separately reads row40's zero FSID word, so preparation success
alone does not promise nonnull VolumeID. Bootstrap now measures that exact
conservative record and successful preparation in original lsd, while the actual
zero getter/store and null constructor remain separate. The two later bv1p-path
requests still fail. No identity substitute or registry is included.

Bootstrap has received the frozen raw-platform diagnostic
`c2b8c013e81652042df7d06f41904eae8cf39dfffd7193ae34d946bf2999dcfe`
as complete composition800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a.
The original managers measure raw-45 and continue, without a fabricated platform
backend or change to corrected filesystem/signing semantics. The earlier aux
attempt never reached flavor30. Both scopes remain recorded in
`.cache/evidence/native-proc-platform-trace-20261028-r1/report.md` and
`.cache/evidence/bootstrap-platform-return-20261028-r1/report.md`.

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

## Auxiliary system-container path r7, 2026-10-29

Committed `27cbbf2` supersedes the current auxiliary r6 boundary, preserving its
historical scope above. Evidence is
`.cache/evidence/native-container-system-path-20261029-r7/report.md`,
`final-verification.json`, `returned-hashes.json`, `frozen-source-manifests.json`
and `data/attempt3-{system-path-operation,original-witness}.json` in that directory.
Original lsd127/birth2988271 executes CoreServices call0xc0f99/return0xc0f9e,
_container_system_path_for_identifier for com.apple.lsd. It returns a nonnull
167-byte path ending B7037FE9-CCA8-45C9-A4E1-75B7712FA774. Actual copy
call0xc0fbd/return0xc0fc2 returns167 with the same path. URL initializer
call0xc0feb/return0xc0ff1 consumes that path and returns nonnull140236402254128.
All call/return births and stacks match; the object's raw128 bytes are retained,
without decoding NSURL internals. The outer bracket contains34 transport returns.
The path-bearing reply retains all4284 declared bytes and its full16384-byte
buffer. Service status is undecoded. Final210 entries/209 returns retain one
main-thread receive-only operation. XNU `osfmk/ipc/mach_msg.c:834` and `:865`
distinguish send and receive options. No userContainerURL entry, complete operation
or external return, volume receiving result or backend cause follows.

Exactly three original attempts remain. Attempt1 attaches late and executes zero
sites, then passes checked detach. Attempt2 records the path and copy but loses
the initializer return when its optional diagnostic raises "Selected thread is
running"; raw detach and the refusal of clean completion remain. Attempt3 retains
the actual initializer return and passes checked detach with TracerPid0. R6's
SIGFPE remains unassigned. There is no fourth replay or broad parent trace.
Source1 has one fixture error among142 checks; the real synthetic execution passes.
Source2 passes142 and source3 passes143 with zero skips before original use.
The coordinator's89 normal staged checks are a separate committed qualification.
Three594-source frozen maps in `frozen-source-manifests.json` verify. Older
execution maps have611 entries including17 incidental Python cache files; they
are not594-source maps. Six returned hashes match committed `27cbbf2` and source3;
report and committed note hashes verify. All three independent restorations,
both restart equalities and separate provider/device/exposure/account equalities
pass. Auxiliary ends stopped137. These checks claim neither full mutable-prefix
nor complete R5 DATA-tree equality. Original image, DMG, provider65425a4d and
serverb8940fae provenance remain pinned; existing va1p is reused.

This component result adds no distinct obstacle or clear. Counts remain75 new,
63 cleared,12 remaining across18 daily rows; October29 has one new and one clear.
GUI acceptance stays0/4. Next authenticate the constructed URL object's actual
consumer and its next complete operation before userContainerURL. Kernel `4a574b2`
and display `5b55edc`, counted packed-invalid rejection and held Cocoa4097 mapping
failure remain. Live kernel r9/display r7/auxiliary r8 are excluded; contract
`30ae81a` stays offline/uninstalled. All receiving holds, saved provider stops and
the GLM small-task restriction until2026-11-02T10:00Z remain.

## Kernel demand child r9, 2026-10-29

Evidence: `.cache/evidence/filesystem-identity-demand-child-20261029-r9/{report.md,finalization.json,large/event-summary.json}` and linked receipts. Source and note are pinned to `f24bb3d`, not the live r10 tree.

Committed `f24bb3d` authenticates demand job `com.apple.launchd.peruser.1000`, UID 1000 and intended program `/sbin/launchd`. Ten fresh children have authenticated births, mappings, ABI `__exit(3)` at caller `0x10001d509`, and actual debugger exit 3 on the getpwuid-null branch of `_job_postfork_become_user`. Intended program is no completed exec. Linux executable mldr and the mapped host launchd image are separately pinned. The actual getpwuid return and backing account lookup cause remain unmeasured. No consuming lookup receive, handler return or lsd advancement follows, and absent receives establish no backend defect.

Run1 preserves child135/birth3004873's producer result before unrelated iokitd exec invalidates inherited breakpoints. Its host observer errors and detaches after 8.713689 seconds; server coverage is 140.306575 seconds/1720 events. Run2 narrows retention to the per-user job, records pre-exec identity and authenticates sites by PID/address. Its ten child PID/birth pairs are 136/3040259, 138/3041322, 140/3042458, 142/3043530, 150/3044723, 158/3045890, 162/3047038, 165/3048181, 167/3049400 and 169/3050676. Helper133/birth3039295, audit27/version46, lookup404 joins host launchd38 receive9227 in actual set1799. Helper188/server196 packet bodies match after24/32-byte headers; earlier3075 is another transaction and original launchd_sim62 is separate. Run2 host coverage is142.975800 seconds; server140.305166 seconds/1358 events stays below2000. No pending copy-out or message-sized receive occurs on the configured host/server routes. Other APIs and times remain outside that absence. Helper command exit1 after127.307339 seconds is no function return.

The two pre-attach suites pass20 and21 checks, separately from the coordinator-recorded21 normal staged checks. Three initial standalone failures retain combined streams but lack separate elapsed receipts; corrected standalone qualification passes without claiming Linux child syscall-stop completeness. Launcher1 fails imports before a controller; launcher2 passes20 checks then refuses an unused input; launcher3/4 qualify before run1/2. Final compilation first fails on root-owned pycache, then passes with DATA pycache; whitespace passes. The child's finalization records no normal staged hook or broad discovery; the later coordinator qualification does not erase those limits or establish a green full suite. Prior provenance, discovery and receiving exclusions persist.

Both independent stopped restorations pass for ten providers' hashes/modes/owners, the accepted marker, absent added dependency and stopped xsim-native. No atime/ctime equality is claimed. Both runs reuse fir5p and frozen provider8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053/server71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da. Image pins are DMGe27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29, launchd_sim8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3, lsdc80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1. Linux mldr SHA c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106 differs from mapped host launchd SHA cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9. No fresh enumeration; retained -13 and receiving-unqualified candidate remain. XNU bsd/sys/wait.h:144-158 distinguishes actual exit from signal status; actual debugger exit3 is used here. Predecessor verification preserves r8 pins/restorations and historical event ceilings.

Count decision: zero new and zero cleared. This is a pre-exec producer checkpoint within the pending helper-lookup investigation, with no original Apple process advancement. Compare the October 27 account-staging/launchctl explicit-start scope, the October 13 postfork/null-prepare and inherited-kqueue scopes, the duplicate credentials/kqueue-spawn/mldr-lifecycle/posix-spawn/wait-publication classifications, and the October 25 numeric-credential AccessibilityUtilities clear. None joins this child's backing getpwuid lookup to an existing producer or proves a distinct lower obstacle. Retain that lower cause as held, without assigning equality, a backend defect or another count. Ten children repeating this branch are one observation scope. Preserve zero FSID, retained -13, FILEID/PARENTID and bv1p receiving holds. Counts remain 75 new, 63 cleared, 12 remaining across 18 daily rows; October 29 has one new and one clear, GUI 0/4.

Next measure the actual getpwuid(1000) return and its backing account lookup before a separate compatible repair, then join the pending consuming receive. Display5b55edc and auxiliary27cbbf2 remain integrated; Cocoa4097 stays held and packed-invalid stays counted. Live kernelr10/displayr7/auxr8 are excluded; contract30ae81a stays offline/uninstalled. Saved provider stops and the GLM small-task restriction until2026-11-02T10:00Z persist.

## Kernel account lookup r10, 2026-10-29

Offline reconciliation from metrics `8442571` integrates committed kernel
`f5aafb8` only. Display `ce6e239` and auxiliary `27cbbf2` remain pinned. Live
kernel r11, display r8, uninstalled contract `30ae81a` and auxiliary r8
`9447687` (committed after this refresh began, queued next) are excluded. The entry HTML SHA-256 is
`efff772d417e88899c272425dc1dee13a4ea0ba2da3bc5582d6234171ce175de`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/filesystem-identity-account-lookup-20261029-r10/{report.md,finalization.json,large/event-summary.json}`
and linked receipts. Source and note are pinned to git `f5aafb8`, not the live r11 tree.

Joined producer. Host launchd dispatches `com.apple.launchd.peruser.1000`, target
UID 1000, intended program `/sbin/launchd`. Run2 child135/birth3150322 enters the
job; its mapped host launchd SHA is cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9.
Actual `getpwuid` entry receives RDI1000 from saved caller0x10001d4c5. The libinfo
search calls the cache, directory-service and file modules. Cache returns null.
Directory `__od_running` returns0 and `_ds_user_byuid` returns null; within the same
interval lookup404 for `com.apple.system.opendirectoryd.libinfo` returns Mach0
with reply504 carrying raw status1102 at byte32. That is a service-discovery miss
before availability0, not a failed directory account-query reply: no account
query request is observed. A module with a null user-by-UID slot also returns null.
The file module calls `__fsi_get_user` with number1000/selection2; guest
`geteuid()` returns0. Imported fopen requests `/etc/master.passwd` mode `r` and
returns a nonnull FILE. Its descriptor census has FD3 at
`/mnt/DATA/xsim-linux-cache/fir5p/private/etc/master.passwd`, device177,
inode166597585, size106. The same FILE reaches `__fsi_get_line`, whose two nonnull
results are the two root records, each UID0. The parser receives each line with
requested UID1000/selection2 and returns null twice; the third get-line returns
null at end of file. File, search and actual `getpwuid(1000)` then return null.
The same child executes `__exit(3)` at caller0x10001d509 and GDB records actual
exit3. The successful open is not a file-access failure, and no Linux open/read
gateway execution is claimed. The pre-run inventory SHA of that 106-byte file is
00dd6d5f9c21b2e771edf827ea13454965069bd8315cb62c740a3d504af45746; libsystem_info
d81e0be993215907cf8e23c0b44d1178d4d6ea70bc4ace4139d8fe1d0ac72af3 compares the
requested and parsed UID at0x232b5-0x232be. These raw joins were re-verified
offline against the retained run2 producer records.

Identities stay distinct. The child's Linux `/proc` UIDs/GIDs are all0 (NSpid135/28).
The helper's server audit identity is UID/GID1000, audit PID27/version46, Linux
PID133. Host launchd is audit PID1/version2, Linux PID38, guest UID0. Job target
UID1000 is none of these. Container Linux passwd has UID1000 rows; the guest file
actually consumed has only UID0 rows. No child audit token is inferred from NSpid.
XNU `bsd/kern/kern_prot.c:286-307` returns credential UIDs, not account records;
`bsd/sys/wait.h:144-158` separates exit status from signals.

Attempts and limits. Exactly two original transactions ran, each after21 passing
launcher checks; the initial standalone six checks pass. Run1 records ten complete
account/exit chains plus a final partial lookup, but its150-second outer timeout
expires after the140-second interrupt and before verified detach: no clean host
detach is claimed, and its producer checkpoint stays valid. Run1 qualified an
earlier source generation; run2's qualification matches the committed observer
hashes. Run2 details only its first child, permits175 seconds for teardown and
keeps the140-second capture; server last event is140.250662 seconds after its
first, host SIGINT140.283393 and real detach154.876784 seconds. Raw run2 holds
eleven job-child/exit3 records: detailed child135 plus ten further children. A
final runtime fork near the deadline has no job-child or terminal record; that
eleventh further child's outcome is unmeasured.

Reconciliation corrects the immutable owner report/finalization undercount of ten
run2 exits: raw job entries, authenticated ABI exit calls and actual debugger exits
join eleven distinct PID/birth chains. The later fork remains unmeasured. The
[coordinator count receipt](../../.cache/evidence/coordinator-kernel-r10-metrics-review-20261029/raw-count-verification.json)
records the join; this reporting correction changes no blocker total. The helper's 188-byte send and
196-byte server message bodies match after24/32-byte headers and join host
receive9223/set1799; no matching copy-out or message-sized receive is observed
on those routes. Helper command exit1 after126.101116 seconds is no function return.
Four offline summary-preparation failures and their corrections are retained in attempts.

Six returned files verify against git `f5aafb8`, with report, event summary and
returned patch hashes. Both21-check pre-attach qualifications are separate from
the coordinator's19 normal staged checks for `f5aafb8`. Compilation and whitespace
pass; no broad discovery, full suite or child normal staged hook ran. Both
restorations and both independent stopped readbacks pass for ten provider
hashes/modes/owners, accepted marker and absent dependency; no atime/ctime claim.
Both runs reuse stopped fir5p, frozen candidate8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053
and server71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da;
DMG e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29, launchd_sim
8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3 and lsd
c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1 are unchanged.
No rebuild, new prefix, fresh enumeration (retained -13) or receiving qualification follows.

Count decision: zero new and zero cleared. Under the counting rule, a clear needs
a measured original run past the obstacle; this run installs no account repair,
and the child still exits3 before exec with no original lsd, receiving or
enumeration advance. It is pre-exec producer preparation that narrows the held
r9 lower cause. A new count needs a distinct runtime obstacle. Compared scopes:
the October 27 account-data staging published root and UID1000 records into
bootstrap's own b54p master.passwd/passwd/group
(`.cache/evidence/bootstrap-lsd-account-data-validation-20261027-r1/proposed-account-recipe.json`)
and advanced explicit-start setup that was excluded on October 26, without a count.
Kernel fir5p never received that staging; its missing UID1000 guest record is the
same unstaged account-data setup class in another owner's prefix, not a new
runtime obstacle. The October 13 null-prepare/fork-hook clear and the duplicate
credentials/kqueue-spawn/mldr-lifecycle/posix-spawn/wait-publication
classifications are passed here: the child forks and reaches its postfork lookup.
The October 25 numeric-credential AccessibilityUtilities clear concerns credential
values; this lookup consumes truthful credential answers (geteuid0) and fails on
account data. The 1102 discovery miss does not reopen the October 13 host-lookup
1102 clear; it precedes availability0 and the file module still runs. Ten repeating
children are one observation scope. Preserve zero FSID, retained -13, FILEID/PARENTID
and bv1p receiving holds. Counts remain 75 new, 63 cleared, 12 remaining across
18 daily rows; October 29 has one new and one clear, GUI 0/4.

The r9 next question (measure the actual getpwuid return and backing lookup) is
answered here and is historical. Display `ce6e239` and auxiliary `27cbbf2` remain
integrated; Cocoa4097 stays held and packed-invalid stays counted; the lower
enumeration producer stays held. All 100 nodes, inferred/stale markers and
receiving holds remain. Source hashes are refreshed after the ledger/index edits;
the final HTML digest belongs only in the research report/coordinator commit.
Saved provider stops and the GLM small-task restriction until 2026-11-02T10:00Z persist.
Next provision the intended UID1000 guest account in fir5p through owned account-data
setup, with consistent passwd/master.passwd/group, name, home and shell, without
altering credential answers. Then remeasure the same child's lookup returning a
record, its intended exec/check-in and the queued lookup's consuming receive.

## Auxiliary URL consumer r8, 2026-10-29

Offline reconciliation from metrics `6c8ce53` integrates committed auxiliary
`9447687` only. Kernel `f5aafb8` and display `ce6e239` remain pinned. Kernel r11
returned uncommitted and is queued separately; live display r8, auxiliary r9 and
HID auxiliary r1 are excluded, as is any separate verification a later owner
produces. The entry HTML SHA-256 is
`bf43a1d4fa4e7492e37483f533e92f5d35080c00df6bd957d113a56914d4e28b`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/native-url-consumer-continuation-20261029-r8/{report.md,final-verification.json,returned-hashes.json,identity-checks.json,attempt-summary.json}`,
`data/attempt{1,2}-consumer-operation.json` and `data/attempt{1,2,3}-original-witness.json`
in that directory, with linked receipts. Source and note are pinned to git
`9447687`, not the live r9 tree.

Measured chain, twice. Attempts1 (lsd150/birth3107384) and2 (lsd127/birth3138538)
each retain the r7 path/copy/initializer sequence, then CoreServices consumer
0xc149e receives exactly the initializer result from0xc0ff1 (140532150979360 and
140668415525232). The executed0xc14bf/0xc14c5 selector is
URLByAppendingPathComponent:isDirectory: with that same receiver; its return is
exactly the URL argument at0xc1519, where the executed selector is
createDirectoryAtURL:withIntermediateDirectories:attributes:error: with
intermediates1 and attributes/error pointer0. Return0xc151c is Boolean1.
`identity-checks.json` records initializer-to-base, base-to-append and
append-to-directory identity with matching consumer lifetimes in both attempts.
Call/return pairs match process/thread births and stack pointers. Each directory
invocation brackets two complete same-thread transport exchanges, transport
return0, with complete request/response buffers; the append bracket has none.
Service status, NSURL internals and the backend behind the directory call are
not decoded or diagnosed. Optional all-thread diagnostics report "Selected thread
is running" without deleting operation events.

Route. The configured user_entry0xc15ac matches the original userContainerURL
prologue and its named lazy block in read-only disassembly. Display `5b55edc` and
its r6 database-operation join authenticate the same CoreServices hash and later
display sites; they transfer no receiving or operation passage to auxiliary.
Auxiliary base-consumer frame bytes select earlier outer caller0x16ffa1 (preceding
call0x16ff9b, following calls0x16ffb6/0x16ffff), which remains a candidate. Source2
watched display return0x1706ab and never executed it. Final source3 watches
0x16ffa1 and the following path/file-operation pairs; its synthetic execution
passes, but original attempt3 (lsd129/birth3174834) stops at the system-path call
with70 entries/69 returns and no path return. The corrected outer return and
following path/file operations remain unmeasured. No userContainerURL entry,
complete operation or external return, volume result, backend cause, database
bootstrap or acceptance is claimed.

Attempts. Exactly three originals ran, without a fourth replay. Attempt1 attaches
189.493053 seconds after readiness, observes112.218159 seconds, retains144
entries/143 returns and ends with pending options3/send_size44/receive_size128.
Attempt2 attaches after150.317768 seconds, observes150.794431 seconds, retains
212/211 and ends receive-only, options117457422/send_size0/receive_size16384.
Attempt3 attaches after175.862366 seconds, observes125.323952 seconds and ends
with the same receive-only operation. Helper exits1 follow after121.564098,
121.117549 and121.357304 seconds and are no function returns. Every attempt has
error null and checked TracerPid0 detach; helper bounds and the180-second
continuation are unchanged. XNU `osfmk/ipc/mach_msg.c:834` and `:865` distinguish
send and receive options; no request is invented for receive-only work. The r7
receive-only witness and its failed second-capture detach stay separately pinned
in `prior-pending-receive.json` and `prior-second-capture-diagnostic.json`
(r7 attempt2 witness 86a88eca131a991f0c59dc318c6c1fb6e97af3b1a8f74fbed79e24fbee7c6bc2,
"Selected thread is running", raw detach, checked detach false). No prior failure
becomes a pass.

Qualification and hashes. The first local qualification fails on a missing
evaluation helper (34 tests run) and the next focused fixture on a synthetic
selector register holding3; both stay in `preparation-limitations.json`. The
corrected focused run passes. Source2 and source3 each pass144 pre-attach checks,
zero failures/errors/skips, before original use; source3 adds the new
path/file-operation fixture. These are separate from the coordinator's90 normal
staged checks for `9447687`; no broad discovery, private-index hook or full suite
ran. Three594-source frozen maps verify byte-for-byte against the frozen trees.
Six returned hashes match git `9447687` (user-container observer/test changed;
volume-attributes observer, runner and their tests unchanged), and the report and
committed note hashes verify. R7's three594-file maps, report, note, six hashes
and final143 qualification inputs/outputs re-verify. All three transaction
restorations, both restart equalities and the independent provider/device/
exposure/account comparison pass with a quiet tracer-free census; auxiliary
starts and ends stopped, exit137. No full mutable-prefix equality is claimed.
Final host hashing covers5153 accessible outputs; 66 root-owned outputs (six
per-load validation outputs and60 measured-device `var/db/lsd` store files) are
unreadable, host sudo requires a password and none was requested, so no complete
DATA-tree hash is claimed. lsd c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1,
CoreServices f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be,
DMG e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29, provider
65425a4d23c7bcc2255bdfab0426b8f5ba32c003f27e59810b4915099df43f18 and server
b8940fae0ffc5d261b76994967769cb6a342d1286ddbc139faeac158a73ee406 are unchanged;
va1p is reused.

Count decision: zero new and zero cleared. Under the counting rule a clear needs a
measured original run past a recorded obstacle. The held auxiliary obstacle is the
external userContainerURL return and volume receiving; no run reaches
userContainerURL, so it stays held. The successful directory creation is a
component result inside that investigation, not a recorded blocker, and it measures
neither display's counted `80ebb11` FULLPATH options rejection on another prefix
nor the held Cocoa256/POSIX45 enumeration, registration -43, Cocoa4097 mapping or
receiving scopes. Attempt3's earlier stop is a measurement limit, not a distinct
runtime obstacle. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds and the kernel r10 raw-count correction receipt. Counts remain75
new,63 cleared,12 remaining across18 daily rows; October29 has one new and one
clear, GUI0/4.

The r7 next question (the URL object's consumer and next complete operation) is
answered here and is historical. A fourth owner stream, display HID auxiliary
(`xsim-display-aux`), is being set up by its own child, which alone edits its
ownership rows and progress note; its setup and first original backboardd HID
measurement are pending, with no count or acceptance claim. All100 nodes,
inferred/stale markers, saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z remain. Next measure the earlier systemContainerURL
caller0x16ffa1's executed outer return and its complete following operation
toward userContainerURL on the qualified source3 observer.

## Kernel account provisioning r11, 2026-10-29

Offline reconciliation from metrics `ee16edf` integrates committed kernel
`2bc9eaf` only. Display `ce6e239` and auxiliary `9447687` remain the integrated
scopes. Committed HID auxiliary `c5c5340`, auxiliary r9 `433b7b8`, display r8
`b46688c` and HID r2 `c0fb0c7` are queued for separate refreshes. Live kernel
r12, auxiliary r10, display r9 and HID r3 are excluded. The entry HTML SHA-256 is
`e306669bca15fd0e80016b6b262a65eafc4cbecc407e5be5a7f612fe013bf176`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/filesystem-identity-account-provisioning-20261029-r11/{report.md,finalization.json,large/event-summary.json,large/attempts.json}`
with the `qualified{1,2,3}.json` and per-run restoration receipts. Source and note
are pinned to git `2bc9eaf`, not the live r12 tree.

Measured result, three times. Owned staging appends consistent passwd,
master.passwd and group records for the configured named account under
fir5p `private/etc`; root/wheel rows stay byte identical and every run restores
the baseline. The resolver selects the unique configured name xsim, not the first
UID 1000 row (inherited ubuntu is retained in evidence). In each attempt host
launchd's demand child (Linux PID136, births3247840/3303894/3337671) enters
`getpwuid` with RDI1000 from caller0x10001d4c5 in mapped host launchd
cedfb834296afea8cc194933f8bfc8f3c530be97463e8266f6fcc990f676b0e9, through
libsystem_info d81e0be993215907cf8e23c0b44d1178d4d6ea70bc4ace4139d8fe1d0ac72af3 site
file offset183248. Each returns a nonnull record decoded as xsim,
UID/GID1000/1000, `/home/xsim`, `/bin/sh`. The same child then enters original
`posix_spawn` for `/sbin/launchd` from caller0x10001cd36. Attempts2/3 record a
transition at Linux exec entry with executable mldr
c14abf16b844692ddb1f63d5ce4fd9367fbbddaafff40b22b54d02a03aff4106 and cmdline
`/sbin/launchd`; attempt1 records none. No spawn return, completed exec,
per-user check-in, child exit, original lsd birth or acceptance is established.
No home directory is created and no home-access failure is measured. Credential
answers are unchanged; XNU `bsd/kern/kern_prot.c:286-307` returns credential UIDs,
not account records.

Observer limit. Attempt1 retains its sites through spawn and fails inserting
raw-address breakpoints after mappings change. Attempts2/3 retire child sites and
attempt3 adds separate exec-inferior mode, but GDB still re-inserts parent raw
addresses (0x100005ad0, 0x10001c600, 0x100026bb0, 0x1000280b0 and libsystem
sites) into the replaced address space. These are debugger errors, not a
diagnosed failing original operation; every producer record survives. Each
helper's final lookup404 (helper births3246933/3302928/3336763) joins one
same-body server send after its entry; three earlier same-body transactions per
attempt are retained separately. No consuming copy-out or caller return is
proved; receiver observers stop at their event ceiling in all three attempts.

Attempts and limits. Exactly three originals ran, with no fourth replay.
Pre-attach qualifications pass24/25/25 checks with zero failures/errors/skips;
only qualification3's observer, dependency and test inputs all match `2bc9eaf`
(qualification1 and2 cover earlier source generations). Four failed focused
preparations stay in `attempts.json`: scoped breakpoints not cloned at the parent
fork stop, the fork/exec/signal/trap/fault fixture failure, catchpoint inferior
attribute refusal and GDB's internal error creating a catchpoint inside a
breakpoint callback. Helper launch observers record "Program terminated with signal
SIGALRM" in all three attempts. Original request commands exit1, 1 and124 after
126.924712, 128.282278 and130.363095 seconds: attempt3's124 is the command's
own `timeout 130`, inside the controller's150-second bound, so the report's
"150-second outer timeout" wording is corrected here without changing a count.
None is an original function return. Attempt1's live server-log copy stalls; the
owned-container stop ends its inner command137 and the outer controller returns0
after restoration. Attempts2/3 copy a finite64MiB tail (extents
925802282/956565520 bytes, complete false), so no complete server log is
claimed. Bootstrap observers detach after about145.5/145.8/145.9 seconds.

Verification. Eight returned files hash-match git `2bc9eaf`; report, event
summary, attempts and returned patch hashes match `finalization.json`; all three
qualification stdout/stderr hashes match their receipts. Each attempt's
restored, account-restored, independent stopped provider, independent stopped
account and controller-final receipt hashes verify (15 receipts), as does the
independent alias/profile receipt (etc alias absent, owner stopped). No ctime or
post-read atime restoration is claimed. Pins are unchanged: DMG
e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29, launchd_sim
8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3, lsd
c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1 (pin, not an
executed lsd result), frozen candidate
8f06def6b2bdbfe612063700327814ac25fd4976fbeefa5f92789c5ac7bd0053 and server
71be144d94ad318d0a9167bdf69cdc5b3eb127f19dbf24df2478601fe74459da on reused fir5p.
No rebuild, new prefix, fresh enumeration (retained -13), broad discovery, full
suite or receiving qualification follows. The child ran no normal staged hook;
coordinator commit qualification is separate.

Count decision: zero new and zero cleared. The kernel r10 account-data miss was
classified with the uncounted October 27 account-data setup class, so passing it
clears no recorded blocker. The held runtime obstacle on this path, the queued
helper lookup's consuming receive before original lsd, is not reached: no
consuming copy-out, caller return, exec or lsd advance is measured. The stale
parent-breakpoint failure is an observer repair target, not an original-process
obstacle, and fixture or qualification repairs count as nothing. October 13
null-prepare/fork-hook and posix-spawn/mldr-lifecycle classifications are not
reopened, because no original spawn result is measured. Preserve zero FSID,
retained -13, FILEID/PARENTID, both bv1p receiving holds and the kernel r10
raw-count correction receipt (eleven complete raw exit3 chains against the
immutable report's ten). Counts remain 75 new, 63 cleared, 12 remaining across
18 daily rows; October 29 has one new and one clear, GUI 0/4.

The r10 next question (provision the guest account and remeasure the lookup) is
answered for the lookup and is historical. Next qualify an observer that isolates
parent and exec-child address spaces, then measure the child's exec/check-in and
the queued lookup's consuming request/reply/return. The next metrics refresh
takes HID auxiliary r1 (`c5c5340`), then auxiliary r9 and display r8 in commit
order. Saved provider stops and the GLM small-task restriction until
2026-11-02T10:00Z persist.

## HID auxiliary parent startup r1, 2026-10-29

Offline reconciliation from metrics `b769ddb` integrates committed HID auxiliary
`c5c5340` only. Kernel `2bc9eaf`, display `ce6e239` and auxiliary `9447687`
remain the other integrated scopes. Committed auxiliary r9 `433b7b8`, display r8
`b46688c`, HID r2 `c0fb0c7`, kernel r12 `47c0d0c` and HID r3 `b0cc0ab`
are queued for reconciliation in that order;
`c0fb0c7` is committed and its newer report is not read into this scope. Live
kernel r13, auxiliary r10, display r9 and HID r4 are excluded. The entry HTML
SHA-256 is `4ba6b1d03d36cded068194d2c6427611c5f0e6e9f61a8e2e0265846f2ade4e47`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-backboardd-hid-20261029-r1/{report.md,artifacts.json,provider-final-verification.json,snapshots.json,qualification-r6.json,retained-identities.json,retained-original-images.json,measured-original-execs.json}`
and the root and `attempt{2,3,4,5}/` receipts. Source, ownership and the progress
note are pinned to git `c5c5340`, not the live HID r4 tree.

Owner setup. R1 creates the fourth owner, `xsim-display-aux`, with private
`display-hid-aux-r1-prefix`, `display-hid-aux-r1-overlay`,
`display-hid-aux-r1-server` and power unit
`xsim-display-hid-aux-r1-power.service` under `/mnt/DATA/xsim-linux-cache`. It
installs from the existing coherent frozen snapshot
8249ce4f5a3f36af1fabf53d6089df72e56df580ab1fc1c2863ab9d5d5300da0 with paired
server f6a7f7d9a220e52e5dadd3044ddb7700d9039adffd0c7ebc13c5a3b07096de02; no
mutable build is an installation source. Setup's missing-Python and
non-executable installed-server failures are preserved; mode corrections change
no bytes. Protected `xsim-display`, its prefix/server, bridge2975466 and sockets
receive no commands.

Measured result. The root controller (18.33 seconds) and `attempt2/` (17.41
seconds) stop at `launchctl load` before any Apple execution: "Dubious
permissions" refuses the generated parent plist, first for host ownership, then
for group write. These are our authored staging, not original-process results.
`attempt3/`, `attempt4/` and `attempt5/` each record native exec expansion of the
original trampoline (twice) and launchd_sim with return0: nine
`measured-original-execs.json` lines for Darling PIDs 112/115, 157/161 and
197/201. In each, the frozen registrar (`bootstrap-host-rendezvous-numeric-v53-v2`,
c8330269) obtains the real managed-host bootstrap, IOSurface.Remote,
SimFramebufferServer and IndigoHIDRegistrationPort rights, verifies Darwin
EUID1000 by proc bytes and audit, then the original liblaunch_sim client returns
-308 from original_find_before and 1102 from original_register for
`com.apple.CoreSimulator.host.bootstrap_port`. Register-parent exits1 after
5.992, 6.357 and 5.949 seconds; the controllers return after 24.06, 24.80 and
25.21 seconds. The parent is gone before the post-failure census. Device-data
UID1000 staging in attempts4/5 does not change the result. These are exact
registration results, not a diagnosed parent exit.

Limits. No parent exit cause, live mapped parent authentication, backboardd
startup, Qt XTEST pointer down/up, receiver identity or HID callback/consumer
join is measured in this scope. The final parent watcher never matches a
lifetime and never attaches GDB; its argv-name predicate is an observer
limitation, not a cause. Disk hashes in `retained-original-images.json`
(backboardd f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f,
launchd_sim 8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3,
trampoline 793d78bfdb8897256fc6161227af4d1de2e194a431082fa96d7eba0192b7e5c3) are
not mapped-image proof. The DMG digest
e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29 is inherited,
not freshly measured. Retained mldr zombies 2969/3169/3358 carry raw status134
in `retained-identities.json`; r1 joins none of them to launchd_sim's exit
operation, so no exit cause is claimed here.

Retained state. Private server2545 and host launchd2560 stay live, with every
per-thread TracerPid0; the power unit stays active with its own socket and
inhibitor. Qt/Xvfb are terminated, the three host jobs removed and the private
frame/input sockets unlinked. Four zombies remain (initial failed Darling child
2488 and the three mldr children above); the late passive watcher is stopped
explicitly. This is not clean-original-shutdown proof. All four GUI acceptance
flags remain false.

Verification. Nine owned files in `artifacts.json` hash-match git `c5c5340`; the
report (95ca92dc5072bd910781d06c5c55b8cd7947983550c47ea2ac957e77c73a04cf) and
`final-logs.tar` (8a8dc411cf727e4d091555ad146cccc728ba99f129d745dd8c04407d41463747)
still match. The two server logs in `artifacts.json` are live and have grown;
their recorded hashes are point-in-time values and are not required to match
current bytes. `snapshots.json` lists seven read-only handoffs (coherent
8249ce4f, installable bridge v3 db26af07, padding addon v2 300c98f1, CA identity
v2 f006273a, touch-property b50f3f30, rendezvous v53-v2 c8330269, power v68
8f2a2150); each manifest hash and every payload hash verify with no write bit.
All ten installed hashes in `retained-provider-hashes.json` equal
`provider-final-verification.json` and the coherent snapshot's payloads.
Qualification r6 passes seven checks (0 failures/errors/skips, 3.446 seconds)
and is the only one whose observer, dependency and test inputs all match
`c5c5340`; it starts before the final original run. The initial qualification
refused at two checks because declared dependencies were not exercised; r2-r5
cover earlier source generations. These seven pre-attach checks are distinct from
the coordinator's four normal staged checks. No full suite or staged hook ran in
the child.

Count decision: zero new and zero cleared. The registrar outcome is the existing
host endpoint registration and bootstrap setup class: host endpoint registration
into live launchd_sim (new October 12, cleared October 13 at `af1d8a0`) and host
lookup 1102 (cleared October 13 at `7acf687`), whose display host-initializer
variant was counted October 28 and cleared October 29. Here the registration
target is a parent that is already gone, on a newly created private composition,
so no failing registration backend or lower producer is joined and no cleared
class is reopened. The parent's exit is unexplained in r1: without a measured
exit operation it names no distinct obstacle. Nothing reaches original
backboardd, so this is not a new HID delivery bug. Configuration refusals,
the watcher predicate and setup repairs count nothing. Preserve zero FSID,
retained -13, FILEID/PARENTID, both bv1p receiving holds, the kernel r10
eleven-versus-ten correction and the r11 timeout130 correction. Counts remain
75 new, 63 cleared, 12 remaining across 18 daily rows; October 29 has one new and
one clear, GUI 0/4.

Next for this owner: measure original launchd_sim's exit operation immediately
after exec without an argv-name predicate, then resume Qt pointer down/up into
authenticated original backboardd. The next metrics refreshes take auxiliary r9
`433b7b8`, display r8 `b46688c`, HID r2 `c0fb0c7`, kernel r12 `47c0d0c`
and HID r3 `b0cc0ab`. Saved provider stops and
the GLM small-task restriction until 2026-11-02T10:00Z persist.

## Auxiliary systemContainerURL caller r9, 2026-10-29

Offline reconciliation from metrics `0979f06` integrates five committed results in
commit order, one section each: auxiliary r9 `433b7b8` (this section), display r8
`b46688c`, HID r2 `c0fb0c7`, kernel r12 `47c0d0c` and HID r3 `b0cc0ab`. Live
kernel r13, auxiliary r10, display r9 and HID r4 are excluded; their dispatches
are in `.cache/evidence/coordinator-four-owner-continuations-20261029-r1/`. The
entry HTML SHA-256 is
`e76b84005459a10b5e76c80009c7e91129fb50bea4cf4908925dab0c00afc696`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/native-system-url-outer-continuation-20261029-r9/{report.md,final-verification.json,identity-checks.json,attempt-summary.json,returned-hashes.json,returned-owned-hashes.json,predecessor-verification.json,prior-witness-pins.json,r8-new-root-output-verification.json,run-output-verification.json}`
and `data/attempt3-{original-witness,caller-operation}.json` in that directory.
Source and note are pinned to git `433b7b8`, not the live r10 tree.

Measured. Attempt3's original lsd132/birth3370259 executes CoreServices outer
call0x16ff9b (authenticated bytes ff153f311000, following return address
0x16ffa1) with actual selector systemContainerURL on receiver131621648875776,
then, in the same process/thread lifetime, the nested system-path call0xc0f99
for com.apple.lsd. The 0x16ffa1 address is in the raw internal frame walk; other
raw frames remain candidates. Neither call returns inside the capture. The final
pending transport belongs to the system-path call and is receive-only
(options117457422, send_size0, receive_size16384; 70 entries/69 returns). The
outer return, returned object identity, following path/file operation,
userContainerURL and volume result are unobserved; `identity-checks.json` records
each as false.

Attempts. Exactly three originals ran, with no fourth replay. Attempt1 never
attaches to lsd (helper exit1 after123.650854 s) and is no detach pass. Attempt2
lsd133/birth3334783 executes main and39/38 transport entries/returns with no
outer-caller event, ending at options3/send40/receive48. Attempts2/3 attach
243.174562/216.415152 s after watcher readiness and observe59.750511/
85.801507 s, with error null, bounded outcome and checked TracerPid0 detach.
Helper exits1 (122.887047/122.380964 s) are no function returns.

Qualification and hashes. The first144-check qualification fails two checks
(synthetic expression, parent-fault arming deadline); two preparation refusals
follow (path substitution, fixture quote). Frozen source3 then passes144 checks,
zero skips, before attachment, separate from the coordinator's prior90 normal
staged checks. Three594-file maps verify. The six returned and five owned hashes
(including the note) match git `433b7b8`, and report/note hashes match
`final-verification.json`. R8's maps, hashes, qualifications and witness pins
re-verify. New `r8-new-root-output-verification.json` is a fresh own-container
root read (exit0, 7.737 s) of all66 r8 outputs formerly unreadable on the host:
six per-load validation outputs and60 measured-device `var/db/lsd` store files.
Its retained stdout matches the receipt hash and records count66. R8's5153-file
accessible hashing and its omission statement stay historical and unchanged; no
full DATA-tree or mutable-prefix equality is claimed. All three transaction
restorations, both restart equalities and the independent provider/device/
exposure/account comparison pass; auxiliary ends stopped137. Lsd, CoreServices,
DMG, provider65425a4d and serverb8940fae pins equal r8.

Count decision: zero new and zero cleared. The held auxiliary obstacle is the
external userContainerURL return and volume receiving, which no run reaches. The
authenticated caller and nested call are progress inside that held scope; the
receive-only pending operation has no measured failing operation or backend, so
it names no distinct obstacle. Attempt1's missing attachment and the
qualification failures are measurement or preparation limits. The66-file receipt
is evidence completeness without runtime meaning. Counts remain75 new,63
cleared,12 remaining across18 daily rows; October29 has one new and one clear,
GUI0/4. Next measure the outer return at0x16ffa1, its object identity and the
next complete path/file operation toward userContainerURL.

## Display installation-registration error r8, 2026-10-29

Second of the five queued results. Evidence:
`.cache/evidence/display-bundle-enumeration-producer-20261029-r8/{report.md,returned-hashes.json,enumeration-operation-join1.json,enumeration-operation-join2.json,predecessor-verification.json,allattempts.json,lifecycle-summary.json,managed-cleanup.json,independent-final-verification.json,installed-lineage.json}`
with `registration{1,2}.stdout` and the run receipts. Source and note are pinned
to git `b46688c`, not the live r9 tree.

Measured. Two qualified originals reuse candidate202ba975/display-l10-prefix.
Run1 lsd12015/birth3208113 measures built-in content enumeration and
save-context initialization each returning Boolean1 with nil error; final
system-scan/system-save flags are01 and container-scan00, and the outer result
cell's Boolean0 reaches the worker before setSeedingComplete:NO. Run2
lsd12924/birth3323819 (mapping, image hash, UUID, birth, pid:[4026534093],
mnt:[4026534092]) runs the seeding block on worker13118/birth3375650:
initWithTargetUID:1000, then triggerRegistrationForContainerizedContentWithOptions:completion:
at CoreServices+0x51a4d. InstalledContentLibrary+0x3cdc1 initializes a
connection for com.apple.mobile.installd, options0; connection140416891555552
is nonnull at initializer and wrapper return, with nil wrapper error. Its proxy
134144079321232 receives triggerRegistrationForContainerizedContentForOptions:withCompletion:
at+0x3d07a; the outer request returns at+0x51a53. The error handler at ICL+0x3d172
then runs on thread13130/birth3375942 with error140417696859984. The same pointer
and128 bytes reach the CoreServices completion+0x51a9a, cold store+0x1beef8,
noteRebuildError:+0x1bce99 and final rebuild result+0x51429 with context
140416086206320; forwarded cell134144079312704 is the executed zero-store cell,
01 before and00 at the container-scan check. Enumeration stores Boolean0 there
at+0x514a6, returns0 at+0x510ac to consumer+0xb7bb3; syncWrite's callback has nil
error, setSeedingComplete: receives0, group leave runs and the worker returns.
`enumeration-operation-join2.json` holds104 events and17 passing checks.

Limits. The handler is an error carrier. Foundation's NSError construction, the
lower XPC transport/backend, the installd peer and the error's domain/code are
unmeasured; a nonnull connection/proxy proves no peer reachability. Registration
Boolean0, Cocoa4097 mapdb retries and INVALID proxies repeat in log text (pids
122/125), unauthenticated and not joined to this error; the causal mapdb endpoint
join is absent. The installed FULLPATH request again rejects
FSOPT_PACK_INVAL_ATTRS (XNU `bsd/vfs/vfs_attrlist.c:1030` read-only).

Verification. Eight returned/report hashes match git `b46688c`; predecessor
verification covers eight hashes,593 files,36 inputs,111 checks and the115
staged record; source2's593 files verify. Fourteen affected tests and111 frozen
pre-attach checks per original pass. Two synthetic pointer-fixture failures, a
missing receipt-directory refusal, scoped stops and diagnostic refusals stay in
`allattempts.json`. Runs exit0 after961.751/1129.291 s with failure null and
observation_qualified false; five reversals pass, three managed-service removal
errors are preserved, and automatic/independent restoration passes
supervisor13338/birth3385666, server13346/birth3385677, ten providers,687 assets,
Mach/input and quiet census, with bridge2975466 live and the128MiB bound unchanged.

Count decision: zero new and zero cleared. R8 narrows the held lower enumeration
failure to an installd registration error with seventeen causal joins. A new
count needs a measured producer proving a distinct obstacle, as with the held
October 26 registration -43; unlike `80ebb11`, which authenticated our adapter's
rejection, no host producer is joined. An unlaunched installation daemon (the
uncounted service-staging class), a lower transport failure or the cause behind
held Cocoa4097/INVALID-proxy and SpringBoard r41 mapdb scopes all remain possible.
The measured successful built-in scan keeps this failure separate from counted
FULLPATH, which repeats and stays open. Enum45, registration -43, Cocoa4097,
mapdb and `6370606` holds are preserved; counts remain75/63/12. Next trace the
error into its Foundation constructor or connection backend and authenticate the
installd endpoint; keep the mapdb join separate.

## HID auxiliary parent abort r2, 2026-10-29

Third of the five queued results. Evidence:
`.cache/evidence/display-backboardd-hid-parent-20261029-r2/{report.md,artifacts.json,mount-alias-state.json,provider-final-verification.json,retained-identities.json,qualification-final.json}`
with `qualification{,-v2,-v3,-v4,-first-refusal}.json` and `attempt{1,2,3,4}/`.
Source and note are pinned to git `c0fb0c7`.

Measured. Attempts2 and4 authenticate original launchd_sim (mapped inode,
PID/birth/namespace, image8ec3fd55 and16 mapped header bytes) and capture SIGABRT
before endpoint registration. Attempt4 (PID4179/birth3478037) stops in mapped host
dyld d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f with the
live-stack diagnostic "Library not loaded:
/Volumes/SystemRoot/ios-mount/root/.../usr/lib/system/libsystem_sim_kernel.dylib",
the frozen simulator-kernel adapter's dependency. This owner's runtime is mounted
at /ios-mount-root, and `mount-alias-state.json` shows /ios-mount absent (ls exit2).
Attempt1 stops before loading on container readiness; attempt3 loads, then cleans
up after a controller variable-shadowing error without mapped proof. Three loads
are consumed and no alias repair follows the cap. No whole-image byte identity,
main entry or complete caller chain is claimed; unwinding is incomplete.

Verification. Seven returned files match git `c0fb0c7`; all153 evidence hashes and
five archived log tars verify. A missing-directory qualification refusal launches
nothing; four9-check pre-attach qualifications (v2/v4 precede their original
runs) and the final11-check qualification pass. Ten installed hashes, server2545/
host launchd2560 births and namespaces, frozen inputs and power verify; jobs,
sockets, Qt/Xvfb and tracers are gone, zombies retained, no other owner touched.

Count decision: zero new and zero cleared. The abort is a runtime-path alias that
this newly created private composition never staged: the frozen adapter assumes
/ios-mount. That is owner setup, the same uncounted staging and configuration class
as r1's refusals and the October 26-28 omissions, not an obstacle on a correctly
staged composition. It explains r1's unexplained parent exit, so r1's
classification (registrar -308/1102 against an absent parent) stands and nothing
reopens. Nothing reaches backboardd. Counts remain75/63/12.

## Kernel exec isolation r12, 2026-10-29

Fourth of the five queued results. Evidence:
`.cache/evidence/filesystem-identity-exec-isolation-20261029-r12/{report.md,finalization.json,returned.patch,coordinator-staged-hook.json}`
and `large/{event-summary.json,attempts.json,qualified1.json,active-source-verification.json,predecessor-verification.json,gdb-capability/receipt.json}`
with the `large/run1` restoration receipts. Source and note are pinned to git
`47c0d0c`, not the live r13 tree.

Measured, one original attempt on xsim-native (fir5p, candidate8f06def6, server
71be144d). Demand child146/birth3481778 resolves xsim/1000, enters spawn, completes
Linux exec into mldr c14abf16 at1793284203.5003, remaps original host launchd
cedfb834 and rearms fresh sites. Its per-user check-in402 for
com.apple.launchd.peruser.1000 returns transport0 with a complex502 reply carrying
a port descriptor; it later calls exit(0) and GDB records exit0. Helper142's final
lookup404 joins exact normalized request bytes to server kmsg101336480745696
copy-in/send, successful copy-out to child146 and child receive return0; the child
forwards to host launchd39, whose reply504 (kmsg101336480849216) is copied out to
helper142 before its transport return0. The helper then sends704, receives804
(transport0) with spawn output child48, performs another lookup and enters705
without a captured return. Helper exit1 is not a705 result. No original lsd,
child48 Linux PID/namespace identity or filesystem receiving is measured.

Interpretation. `demand_exit` events with exit_code null at the exec handoffs are
GDB detach/new-inferior events, not process death; child146's death is its later
exit0. Later demand child185's exit races register access ("Couldn't get
registers: No such process", breakpoint-removal warnings), an observer race not
qualified by146's result.

Qualification and hashes. Qualified1 passes25 checks (14.678 s) on the host
fixture's GDB17.2, whose inferior breakpoint keyword is unsupported per
`gdb-capability/receipt.json`; the live observers ran GDB15.1. All three
active-source manifests (parent, exec-child146, exec-child185) match git
`47c0d0c`. Five preliminary fixture failures are retained. The coordinator's
normal staged hook passes23 tests at commit; `coordinator-staged-hook.{json,stdout,stderr}`
are fresh root receipts whose hashes verify, not child manifest entries. Five
returned files match git `47c0d0c`; report, patch, event summary, attempts and
qualification hashes match `finalization.json`. Restored, account-restored and
both independent stopped receipts verify (ten providers, accepted marker, absent
dependency, three account files; mtime only, no ctime/atime); the owner is stopped.

Count decision: zero new and zero cleared. R12 supersedes r11's held claim: the
queued helper lookup's consuming receive is now measured end to end, followed by
original spawn success. That consumption was an uncounted step inside the zero-FSID
path, counted once across owners, and never a ledger row, so its passage clears no
number. The counted zero-FSID/VolumeID obstacle needs original lsd, which is not
born here. The October 13 posix-spawn/mldr-lifecycle and null-prepare clears agree
with the measured spawn success. Request705's missing return has no failing
operation; child185's race and the GDB17.2/15.1 split are observer limits. Retained
-13 (no fresh enumeration), FILEID/PARENTID, bv1p holds and the r10/r11 corrections
are unchanged. Counts remain75/63/12. Next measure705's consuming operation,
reply and return and child48's continuation toward original lsd.

## HID auxiliary runtime alias r3, 2026-10-29

Fifth of the five queued results. Evidence:
`.cache/evidence/display-backboardd-hid-alias-20261029-r3/{report.md,artifacts.json,measurement-summary.json,live-parent-operation.json,mount-alias-state.json,mount-alias-final.json,dyld-caller-disassembly.json,qualification-final.json,coordinator-staged-hook.json}`
with `qualification{,2,3,5}.json`, `qualification4.stderr` and `attempt{1,2,3,4}/`.
Source and note are pinned to git `b0cc0ab`, which also updates the PORTING HID
row and the coordination note.

Measured. Attempt1 stops before any load (container root cannot read the host
user's FUSE mount; 0.422 s, exit1). Attempt2's absolute /ios-mount symlink lets
parent4496 load, then repeats the SIGABRT missing-library abort (35.026 s).
Attempt3 replaces only that receipted symlink with relative
/ios-mount -> ios-mount-root; parent4682 keeps loading runtime frameworks until
the45-second controller timeout (56.786 s, exit1). Attempt4, the third and final
load, authenticates parent4875/birth3536129 (pid:[4026534301], mapped inode,16
header bytes, 8ec3fd55); its LC_MAIN-derived hardware breakpoint0x10000ffc3 is
armed with no hit. The registrar obtains managed-host, IOSurface, SFB and Indigo
rights, then its process exits1 after121.432664 s with no parent-registration
return. Our cleanup SIGINT stops the parent in host dyld d4d4ccae at file offset
0xea74b, the _linux_syscall return; static disassembly associates caller0x10008a
with _sys_pread_nocancel after Linux syscall17.

Limits. Registrar process exit1 is not errno1 or a decoded API error. The cleanup
SIGINT is not a fault despite the legacy FAULT_SITE label, and the static pread
association authenticates no caller chain, file descriptor or file identity. No
parent main, initialization, registration, backboardd, Qt input or HID consumer is
measured. Guest-root resolution of the absolute alias is inferred, not traced.

Verification. Six returned files match git `b0cc0ab`; all170 evidence hashes and
five archives verify. Pre-attach qualifications pass10/10/11/12 checks
(qualification4 runs12 with one import error before any controller); the final12
add xsim/macho.py with SIGRTMIN+1, SIGTRAP, fault and exit. The coordinator's
normal staged hook runs12 tests on staged tree e5dde0db; equal in number, it is a
separate scope, and `coordinator-staged-hook.{json,stdout,stderr}` are fresh root
receipts outside `artifacts.json`. The original kernel image2bac7f99 matches
container, server2545 and launchd2560 views. Ten provider hashes, births,
namespaces, power, inhibitor and frozen inputs verify; the relative alias stays in
this owner only; zombies are retained, with no clean-shutdown claim.

Count decision: zero new and zero cleared. The relative alias repairs r2's
uncounted staging omission, so its passage clears nothing. The new boundary, a
parent still in host dyld with no main entry while the registrar exits1, names no
measured failing operation: the exit status is no API result, the cleanup stop is
no fault and the pread sample is unattributed. It continues the unexplained
registration scope r1 classified, not a HID delivery bug. Across all five
sections: zero new and zero cleared; counts remain75 new,63 cleared,12 remaining
across18 daily rows; October29 has one new and one clear, GUI0/4. Preserve zero
FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten and r11 timeout130 corrections, and every prior hold. Next for
HID: the loader file/read lifetime before parent main and the consuming operation
behind register-parent exit1, on the retained alias. The next metrics refresh
takes committed auxiliary r10 `85ed83f`, kernel r13 `9faf264` and HID r4
`f11a91b` in commit order; display r9 remains live and excluded.
Saved provider stops and the GLM small-task restriction until2026-11-02T10:00Z
persist.

## Auxiliary system-container return r10, 2026-10-29

Offline reconciliation from metrics `4bfb70f` integrates three committed results in
commit order, one section each: auxiliary r10 `85ed83f` (this section), kernel r13
`9faf264` and HID r4 `f11a91b`. Kernel r14 and HID r5, returned after `4bfb70f` but
not integrated, and auxiliary r11 and display r9, without a committed result on
2026-10-29, are excluded; their dispatches are in
`.cache/evidence/coordinator-four-owner-continuations-20261029-r1/`. The entry HTML
SHA-256 is `0d588e7f83ba7e77231cc3616af8df7582e0623b4ea2bb92d0b70b71e51d1e03`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/native-system-container-response-20261029-r10/{report.md,final-verification.json,identity-checks.json,attempt-summary.json,returned-hashes.json,returned-owned-hashes.json,attempt1-detach-verification.json,frozen-verification.json,predecessor-pins.json,r8-witness-verification.json,independent-final.json,final-state-after3.json,qualified{1,2,3,4,5}.json,coordinator-staged-hook.json}`
and `data/attempt1-{operation,original-witness}.json` in that directory. Source and
note are pinned to git `85ed83f`, not later r11 work.

Measured. Attempt1's original lsd147/birth3515947 executes systemContainerURL at
0x16ff9b and returns object140408553227936 at0x16ffa1. Its exact path result
140408553229376 reaches fileExistsAtPath:, which returns Boolean1 at0x170005; the
outer object equals the appended directory URL and all paired stack, lifetime and
CoreServices image joins pass (`identity-checks.json`). The nested com.apple.lsd
system-path call returns its167-byte path after34 transport returns; a receive-only
call (send_size0) returns a4284-byte path-bearing response in its16384-byte buffer.
The witness retains97 entries/94 returns and three final pending operations.

Limits. The actual system-path request bytes behind our96-byte auxiliary MIG
envelope are unmeasured, and the read-only decoder for `native/mach_msg_aux.c` never
executes against an original: it is synthetically qualified preparation only.
Service status is undecoded; userContainerURL, registration and volume receiving
are unobserved (`final-verification.json` records the request and decoder false).

Attempts. Exactly three originals ran, with no fourth replay; helpers exit1 after
121.394635/122.618151/121.804195 s. Attempt1 attaches201.869810 s after readiness,
observes99.647808 s, ends bounded with error null and an independently checked
all-task TracerPid0 detach. Attempts2 and3 (source4) never attach: missing-attachment
outcomes, not detach passes.

Qualification and hashes. Four594-file source maps verify (`frozen-verification.json`,
source4 manifest d7e9106f). Qualified1/4/5 each pass144 checks for the used and final
sources; qualified2/3 each pass146 for receiver preparations that went unused and were
removed from the diff; all have zero skips. The coordinator's normal staged hook ran
90 tests on staged tree bbb950d4, a separate scope; `coordinator-staged-hook.{json,stdout,stderr}`
are fresh receipts whose hashes verify. Six returned and five owned hashes (with the
note) match git `85ed83f`; report/note and all five qualification hashes match
`final-verification.json`. R9 pins and r8 witnesses re-verify, keeping r8's
historical omissions. All three transaction restorations, restart comparisons and the
independent provider/device/exposure/account comparison pass; auxiliary ends
stopped137. DMG/provider/server pins equal r9; no full DATA-tree or mutable-prefix
equality is claimed.

Count decision: zero new and zero cleared. The outer return and Boolean1 existence
check are progress inside the held external userContainerURL/volume-receiving scope,
which no run reaches; they clear no counted row. The receive-only response and the
missing pointed-to request bytes name no failing operation or backend, and the
unexecuted decoder plus attempts2/3's missing attachments are measurement or
preparation limits. Next capture the pointed-to request inside the authenticated
bracket and follow the operation after fileExistsAtPath: toward userContainerURL.

## Kernel spawn-child identity r13, 2026-10-29

Second of the three queued results. Evidence:
`.cache/evidence/filesystem-identity-runtime-start-20261029-r13/{report.md,finalization.json,coordinator-staged-hook.json}`
and `large/{returned.patch,run1-event-summary.json,run2-event-summary.json,qualified1.json,qualified2.json,active-source-verification.json,predecessor-verification.json}`
with the eight `large/run{1,2}` restoration receipts. Source and note are pinned to
git `9faf264`, not the later returned r14 tree.

Measured, two original attempts on xsim-native (fir5p, candidate8f06def6, server
71be144d). In each, demand child138 (births3575805/3607854) completes exec, rearms
authenticated host launchd sites, completes per-user check-in402/502 and exits0. Fresh
helper135/136 lookup404 transactions join complete request bodies after24/32-byte
header normalization; the final pre-spawn lookup reaches child138 with copy-out0,
then reply504 and helper transport0. Fresh704 reaches launchd_sim63/64 and reply804
copies out to the helper before transport0, decoding guest spawn output PID50/47.
The birth census authenticates NSpid173/50 as Linux PID173/birth3581579/parent63 and
NSpid177/47 as PID177/birth3614024/parent64, each holding inherited original
launchd_sim mappings at the sampled fork continuation.

Limits. Inherited mappings prove namespace join, not completed exec into launchctl or
original lsd (XNU `bsd/kern/kern_exec.c:2335-2365` defines image activation
separately). Both helpers then complete404/504 and418/518 and enter a later
post-spawn404 whose body joins server kmsgs98144268706880/104855135574720, with no
selected copy-out or return captured; neither attempt reaches705. R12's705 entry and
returned child48 remain the farthest, separate and unauthenticated witnesses.
Filtered receive/select capture (attempt2 caps each route at four events until705) and
unselected-message kmsg reuse are outside the selected-ID scope, so absent events
assign no failing backend. Attempt1's later child185 rearms and detaches without an
exit record: not process death and not a terminal-race fix; r12's185 race is
unchanged. Candidate-id startup times out in both attempts before authenticated launch
follows. Server capture detaches with1812/318 events over140.6/140.1 s.

Qualification and hashes. Qualified1/2 pass25/26 checks (12.845/12.985 s) on host
GDB17.2 before attempts1/2; nine active GDB15.1 manifests match their qualification.
R12's25 pre-attach and coordinator23 staged checks stay historical. The coordinator's
normal staged hook ran18 tests at commit; `coordinator-staged-hook.{json,stdout,stderr}`
are fresh receipts whose hashes verify. Three returned files match git `9faf264`;
report, patch and ten artifact hashes match `finalization.json`. Both transactional
and account restorations and both independent stopped provider/account readbacks
verify (ten providers, accepted marker, absent dependency, three account files); the
owner is stopped.

Count decision: zero new and zero cleared. Authenticating the spawn children's
Linux identity resolves r12's child48 identity gap as a component, not a counted
row. The post-spawn404 stop has no measured failing operation and falls short of
r12's705, so it is a measurement position inside the zero-FSID path, counted once
across owners, which still needs original lsd. Next recover that post-spawn404's
consumer and return so the same helper reaches705, then705's operation/reply/return
and the authenticated child's exec toward lsd.

## HID auxiliary loader reads r4, 2026-10-29

Third of the three queued results. Evidence:
`.cache/evidence/display-backboardd-hid-loader-20261029-r4/{report.md,artifacts.json,qualification1.json,qualification2.json,qualified-source.json,full-discovery.json,independent-final.json,provider-final-verification.json,r3-preservation.json,owned-logs-archive.json,mount-alias-final.json,coordinator-staged-hook.json}`
with `attempt{1,2}/read-summary.json` and `attempt2/registrar-observer.stdout`. Source
and note are pinned to git `f11a91b`.

Measured. Two originals, parents5213 and5497, authenticate image8ec3fd55,
PID/birth/namespace and16 mapped header bytes (finite mapping-site proofs). The
syscall observer pairs31807 and42757 Linux pread64 entries/returns (74564; one more
attempt2 entry is cut by cleanup) with descriptor, request, offset, count,
returned-byte hash and prefix, joined by fstat device/inode to /proc maps with no
identity mismatch. Files are dyld_sim (whose first read precedes its mapping),
libSystem.B, libobjc.A and libswiftCore; offsets advance through libswiftCore while
the registrar waits. The LC_MAIN breakpoint0x10000ffc3 never hits. Attempt2 attaches
directly to registrar5512/birth3641990 (frozen helper acc4be92): it sends a56-byte
request38 envelope (send160/receive48, receive name1543) on the owned darlingserver
socket, enters recvmsg, receives no reply and after119.901653 s gets SIGALRM, resets
it to default and dies by it; the outer command exits1 after124.238841 s.

Limits. Median resume-to-return times0.000563/0.000405 s include debugger overhead;
they are not disk latency or a loader deadlock, and no load error is measured. The
Mach payload, Apple consuming call, service reply and library return are absent; the
ERESTARTSYS indication is internal, not an errno. Request38 as mach_msg_overwrite
comes from a static read of the reference darlingserver source, not proof of the
installed server; alarm(120) is our helper's `native/bootstrap_host_rendezvous.c:77`.
Parent main, backboardd and HID delivery are unmeasured; attempt1's strace missed the
server-spawned registrar.

Verification. Six returned files match git `f11a91b`; all108 evidence and six large
artifact hashes verify, and the qualified source snapshot's ten files verify.
Qualifications1/2 each pass14 pre-attach checks; an earlier direct-attach fixture
race failed offline only. The coordinator's normal staged hook ran14 tests, a separate
scope; `coordinator-staged-hook.{json,stdout,stderr}` are fresh receipts whose hashes
verify. Full discovery timed out at600.109935 s with no final count or completion: no
full-suite pass. `r3-preservation.json` verifies all170 r3 files. Ten provider hashes,
server2545/host launchd2560, power and input/frame restorations pass independently;
logs are archived; zombies stay retained with no clean-shutdown claim.

Count decision: zero new and zero cleared. R4 narrows r3's registrar exit1 to our own
helper's120-second alarm while its request38 waits for a reply, during a parent still
loading under heavy tracing. No Apple operation, failing service reply or backend is
joined, so this continues the held registration scope that r1 classified rather than
naming a distinct obstacle. Across all three sections: zero new and zero cleared;
counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one
new and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both
bv1p receiving holds, the r10 eleven-versus-ten and r11 timeout130 corrections, and
every prior hold. Next for HID: request38's message identity and consuming Apple call,
and whether the parent reaches main with less tracing overhead. Saved provider stops
and the GLM small-task restriction until2026-11-02T10:00Z persist.

## HID auxiliary registrar message702 r5, 2026-10-29

Offline reconciliation from metrics `3608b9e` integrates four committed results in
commit order, one section each: HID r5 `008027a` (this section), kernel r14
`060a7a6`, auxiliary r11 `9b92ed2` and HID r6 `1675957`. Display r9 `dcda070` and kernel r15
`8675e6c` are committed and queued as of `edc9fb4`; returned auxiliary r12 and HID
r7 preparations remain under review. All four are excluded from this pass. The entry HTML SHA-256
`b026ef7be7defd086c9a3f1d021955f2ab92f7ac25fb8a045a00eb25f1a62943` is preserved
read-only at `.cache/large/coordinator-blocker-entry-3608b9e/entry.html`, with
receipt `.cache/evidence/coordinator-next-blocker-pass-20261029-r1/entry-receipt.json`,
so this pass compares markers against the actual entry tree. This is an offline
evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-backboardd-hid-registrar-20261029-r5/{report.md,artifacts.json,coordinator-review.json,qualification1.json,qualification2.json,qualification-final.json,final-offline-qualification.json,qualified-controller1.json,qualified-controller2.json,independent-final.json,independent-host-jobs-final.json,independent-supplement.json,coordinator-staged-hook.json}`
with `attempt{1,2}/pending-message-summary.json`. Source and note are pinned to git
`008027a`, not the later r6 tree.

Measured. Two originals under reduced parent tracing (LC_MAIN watch0x10000ffc3 and
exit catchpoints, no per-read stops): parents5866/birth3727009 and6152/birth3750780
authenticate launchd_sim8ec3fd55, namespace and mapped header bytes; neither reports
PARENT_MAIN, and cleanup SIGINT finds host dyld at a Linux syscall return. Registrars
5880/birth3727047 and6167/birth3750839 (helper acc4be92) each send the56-byte
request38 envelope and return56. The pointed-to message is captured before send:
options3, send160, receive48, receive_name1543, header words
[5395,0,4867|4355,1543,0,702], body naming com.apple.CoreSimulator.host.bootstrap_port,
payload SHA-256 `ba8102c9…99a2`/`680e4344…115c`. Attempt2's bounded saved-frame-pointer
chain authenticates16 mapped bytes at each call site: original liblaunch_sim
(fc04f193) calls its mach_msg stub from launch_sim_find_endpoint, reached from the
helper's find call at0x100000fc3. The installed libsystem_kernel (98906c79) stores
request0x26 and calls `_dserver_rpc_mach_msg_overwrite`, authenticating the executed
client route that r4 only read from source.

Limits. Receive owner, server consumption, request38 reply, endpoint-find return,
registration completion, parent main, backboardd and HID input are unmeasured. Both
live observers record CAPTURE_ERROR when the interrupted receive returns
nonpositive; no reply bytes or errno are inferred. The SIGALRM intervals
119.193743/117.041962 s include observer overhead on our helper's unchanged
alarm(120); registrar exit1 and the restart indication are not API errno1. Missing
credential-selection stdout proves no credential failure. The ordinary GDB unwind is
incomplete; only the retained frame-pointer chain is joined.

Verification. Five returned files and the two shared docs match git `008027a`; all162
evidence and12 large-output hashes in `artifacts.json` verify (rechecked this pass).
Pre-attach qualification1/2 pass16/17 tests; the final reporting fix passes18
offline-only tests with /bin/true and never ran against an original. The
coordinator's normal staged hook ran12 tests on staged tree ea86ae18 (exit0,
40.429 s); `coordinator-staged-hook.{json,stdout,stderr}` hashes verify. These three
scopes are separate. No full discovery repeats; r4's600.109935-second timeout stands.
Independent restoration passes for ten providers, server2545/host launchd2560 births,
power bridge and absent frame/input sockets; zombies are retained, with no clean
shutdown claim.

Count decision: zero new and zero cleared. Message702 and the Apple caller join
narrow r4's registrar wait inside the held registration scope that r1 classified. No
failing operation, service reply or backend is joined, and reduced tracing still
leaves the parent in host dyld without a measured fault, so no distinct obstacle or
clear follows. Next join message702's destination to its server receive owner and
measure the parent's remaining loader work without per-read stops.

## Kernel post-spawn queue selection r14, 2026-10-29

Second of the four queued results. Evidence:
`.cache/evidence/filesystem-identity-post-spawn-lookup-20261029-r14/{report.md,finalization.json,coordinator-review.json,returned.patch,coordinator-staged-hook.json}`
and `large/full-suite-interrupted.json`. Source and note are pinned to git `060a7a6`.

Measured, two original attempts on xsim-native (fir5p, candidate8f06def6, server
71be144d); original requests exit1 after128.025/125.488 s. In attempt1, helper line42
is the final post-spawn404 (body7dd2fad5), joined to server kmsg104580209262784; the
equal-body line38 completes and is a different transaction. Its send authenticates
host launchd43/birth3703179 (mldr c14abf16), port receive-name6663 and queue
131548070305592 with live membership in set1799, send0. Server lines535-538 capture
receive, select, selection return and receive return through
`Kqchan::MachPort::_read`/`dtape_kqchan_mach_port_fill`/`filt_machportprocess`:
option260/max-size0 saves state0x10004004, msize188, receiver-name6663, null kmsg;
raw RAX10 is a separate field, not a Mach return. Attempt1's704 send names
trampoline-tank73, but selection and copy-out0 authenticate original launchd_sim68 as
consumer; reply804 returns guest48. The census joins NSpid176/48 to Linux176/
birth3714605/parent68; twelve later samples show original RuntimeRoot/bin/launchctl
mappings (inode758640), changed argv and recvmsg in `__skb_wait_for_more_packets`.

Limits. No selected copy-out, reply or helper return follows the final404 selection
before SIGALRM; selected-ID logging cannot see unselected-kmsg reuse, so consumption
and a backend defect are unassigned. The launchctl mappings improve on r13's
inherited mappings but capture no exec syscall/return, launchctl instruction or lsd
birth; the launchctl file pin (def78b10) is attempt2's, not a per-mapping hash. R12's
unauthenticated child48 is not this freshly joined48. Attempt2 stops earlier, at a704
sent to trampoline-tank74/birth3761027 with no selection, reply or child fork: a
separate boundary, not the final404. Attempt2's outer controller was interrupted; its
exit and elapsed time are unknown, and recovery used only the tested restoration path.
Both runs keep a per-user child143 register-read error; no terminal-lifetime fix.

Qualification and hashes. Pre-attach qualifications pass26/26 and the final source
passes26 again; r13's25/26 stay historical. The coordinator's normal staged hook ran
26 tests on staged tree 7530b45e (exit0, 75.095 s), a separate scope whose receipt
hashes verify. Full discovery started before the final revision and was interrupted
with `F.FF` markers and no named traceback or summary: no full-suite pass, failures
unclassified (see the classification below). Six returned files and the patch match
git `060a7a6`/`finalization.json`; both transactional and independent stopped
provider/account restorations pass and the owner is stopped.

Count decision: zero new and zero cleared. Queue selection and the launchctl wait
are measurement positions inside the zero-FSID path, counted once across owners,
which still needs original lsd. No measured failing operation, unsupported backend
or distinct lower obstacle appears, and 705 is not reached, so nothing clears. Next
measure the receive after the final404 selection and the launchctl child's pending
recvmsg toward lsd, keeping trampoline704 distinct, then705 if reached.

## Auxiliary incomplete pointed request r11, 2026-10-29

Third of the four queued results. Evidence:
`.cache/evidence/native-pointed-container-request-20261029-r11/{report.md,coordinator-review.json,attempts-final.json,final-verification.json,launch1.json,launch2.json,launch3.json,qualified2.json,qualified5.json,source2-manifest.json,source4-manifest.json,scoped-output-hashes.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `9b92ed2`.

Measured. Exactly three originals; helpers exit1 after122.499770/122.497593/
121.106133 s. In attempt2, original lsd148/birth3747828 reaches LC_MAIN and records27
transport entries and26 returns; the pending sequence27 is receive-only
(options67109122, send0, receive108, port2819), separate from the preceding send26
(options51462663, send172). Parent observers in attempts2/3 record launchd_sim entry,
activation call and return, bounded with error null.

Limits. This capture is earlier than r10: no system-path bracket, pointed-to request
or same-operation response, decoder execution against an original, post-exists
continuation, userContainerURL or service status. R10's outer systemContainerURL
return, path call/return and fileExistsAtPath: Boolean1 (`85ed83f`) remain the
frontier and are not replaced. Attempts1/3 are missing attachments; attempt2's raw
GDB result is bounded and says detached, but its passive stack read then raises
StopIteration before checked validation: zero checked lsd detach passes. Source2
(qualified2,145 checks) ran originals1/2; source4 (qualified5, final146 checks) ran
original3, which never attached, so its attachment-path changes have no original
execution. Failed source3/source4 qualifications and unawaited or interrupted
preparations authorize nothing and stay recorded.

Verification. Four owned files match git `9b92ed2`; four594-file source manifests
verify. The review rehashes3411 of3413 scoped outputs with zero mismatches; two
root-owned validation outputs are host-unreadable and rest on the owner's retained
`scoped-output-hashes.json` receipt, not independent revalidation. The coordinator's
normal staged hook ran92 tests on staged tree 00f6e6b0 (exit0, 77.834 s), separate
from the145/146 qualifications; its receipt hashes verify. All three transaction
restorations, both restart comparisons and independent comparisons pass; auxiliary
ends stopped137. No full DATA or mutable-prefix equality is claimed.

Count decision: zero new and zero cleared. Missing attachments, the unchecked
detach and the earlier stopping point are observer and capture limits, not an
original obstacle; the held userContainerURL/volume-receiving scope is unchanged.
Next measure lsd from its observed entry and pending receive into the system-container
bracket, capture its pointed-to request/response, then follow the post-exists call.

## HID auxiliary receiver observer incident r6, 2026-10-29

Fourth of the four queued results. Evidence:
`.cache/evidence/display-backboardd-hid-receiver-20261029-r6/{report.md,artifacts.json,coordinator-review.json,incident-inventory.json,qualification2.json,qualification-final.json,qualified-controller1.json,qualified-controller2.json,restoration-summary.json,independent-final-historical-verifier.json,independent-restored-identities.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `1675957`.

Measured. One original reservation, attempt1, after a passing disk floor. Our
receiver observer authenticates server2545 (f6a7f7d9) and arms hardware breakpoints
at ipc_kmsg_send and ipc_kmsg_copyout; the trace records LWP2561 exit, then terminal
SIGTRAP kills the server. No SERVER_MESSAGE, authenticated parent, LC_MAIN hit,
registrar payload or Apple return is captured. The load command was interrupted
before its own receipt; `qualified-controller2.json` keeps outer exit254 after
63.618184 s. No registrar or unregister launches and no replay follows.

Limits. The exact SIGTRAP delivery defect is unknown. Qualification1 refused after
19 checks on a fixture assertion, leaving no JSON; qualification2 passes19 on a
single-thread receiver fixture only, which did not predict the live multithread
failure. The final source passes20 offline-only checks with /bin/true and
unconditionally refuses live attachment until multithread signal qualification and
current-lifetime verification pass; synthetic entrypoints must not bypass it. The
2026-10-29 server2545/host launchd2560 lifetimes recorded through r5 ended here.
Restoration reuses the same prefix, provider and power composition with unchanged
installed bytes and records new server6816/host launchd6831, but the historical
verifier and alias helper fail their old lifetime gates. That readback is not an
unchanged restoration and proves no Apple functionality. Cleanup failures and
zombies remain.

Verification. Six returned files match git `1675957`; all96 evidence and five large
outputs in `artifacts.json` verify (rechecked this pass), with three read-only source
snapshots. The coordinator's normal staged hook ran8 tests on staged tree 31e47086
(exit0, 18.890 s), separate from the19 and20 qualifications; its receipt hashes
verify. The prepared r7 brief explicitly grants `tools/run_display_hid_aux.py` and
`tests/test_display_hid_aux.py` to replace the hardcoded2545/2560 assumptions, and
requires multithread qualification before any live use.

Count decision: zero new and zero cleared. Our own observer stopped our own server
before any original process was authenticated, so this is an observer/setup incident,
not an Apple or backend failure, and the round does not advance. R5's message702
and caller join stay the frontier.

Across all four sections: zero new and zero cleared; counts remain75 new,63 cleared,
12 remaining across18 daily rows; October29 has one new and one clear, GUI0/4.
Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten and r11 timeout130 corrections, and every prior hold. Saved
provider stops and the GLM small-task restriction until2026-11-02T10:00Z persist.

### Full-suite classification, 2026-10-29

The read-only
[classification](../../.cache/evidence/coordinator-full-suite-classification-20261029/report.md)
confirms the completed baseline is `44acdea` plus two explicit validation overrides
(`tests/test_native_test_suite.py` and `tools/run_native_test_suite.py`), not that
commit alone: 1160 tests, four named failures, exit1, 1390.870 s. It names those four
unittest IDs with their proved conditions and causal limits. HID r4's600.109935-second
discovery and kernel r14's interrupted `F.FF` discovery have no named traceback or
final count, so neither can identify a named regression or match the baseline four.
Kernel r2's three signal-observer failures and the staged `17ce9945` triage's three
prelookup failures are different IDs. This pass links that report and runs no suite;
there is no new full-suite claim and no green full suite.

## Display installation error lookup r9, 2026-10-29

Offline reconciliation from metrics `d348fa4` integrates four committed results in
commit order, one section each: display r9 `dcda070` (this section), kernel r15
`8675e6c`, auxiliary r12 `a96f29a` and HID r7 `0e4b885`. Results of the display r10,
kernel r16 and auxiliary r13 rounds dispatched by 2026-10-29, and any later HID round,
have no commit in this scope through `0e4b885` and are excluded. The entry HTML
SHA-256 `5c07f018e68defc28d3665dbf9992374212c1e8b4e956458bd38265cf4af258d` is
preserved read-only at `.cache/large/coordinator-blocker-entry-d348fa4/entry.html`,
with receipt `.cache/evidence/coordinator-blocker-next-four-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-installation-error-backend-20261029-r9/{report.md,coordinator-review.json,installation-error-join.json,allattempts.json,lifecycle-summary.json,final-verification.json,bridge-recovery.json,source5-manifest.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `dcda070`.

Measured. Original6 authenticates original lsd15895/birth3846648 (image c80519c2) and
retains111 events with25 passing checks. Foundation (1cb3f62a) executes
initWithDomain:code:userInfo: with actual NSCocoaErrorDomain and code4099; the
identical returned error enters the installation error callback, CoreServices
completion, error store, noteRebuildError: and rebuild result, joined through the
original libxpc asynchronous reply frames. The store clears01 to00, enumeration
returns Boolean0, setSeedingComplete:NO runs and the worker returns. The same
Foundation connection creates the com.apple.mobile.installd xpc connection (flags0)
whose proxy receives the registration request; its lookup (type2, handle1000,
lookup-handle0, flags0) calls routine804, which returns raw3 with a nil reply-out, and
the connection's lookup returns3 with port0.

Limits. Static libxpc+0x3254 distinguishes a pipe return from an internal reply's
error field; this capture does not, so raw3 has no Mach or POSIX meaning, a nil
reply-out does not prove no wire reply, and no authenticated peer is assigned. The
mapdb Cocoa4097 endpoint join is unmeasured; FULLPATH/Cocoa256/POSIX45 stays separate.
Original2 (exit0, 614.37 s) and original3 (exit0, 1624.70 s) authenticate lsd14229/
14941 only passively: their qualified sources (112/113 checks) depended on a host-only
Foundation mount, so they support no target-call claim. Original6's outer controller
exits1 after988.141 s because final automatic restoration found the old bridge gone;
its inner exit0 does not replace that. Controllers keep failure null and
observation_qualified false; three managed-service removal errors and the128 MiB
backend truncation remain.

Verification. Five staged files and the report match git `dcda070` and the review's
hashes; five frozen manifests (593/593/593/594/594) verify. Final source5 passes114
checks before attach and17 affected tests pass; the coordinator's normal staged hook
ran118 tests on staged tree 450d5578 (exit0, 86.296 s): three separate scopes, and
`coordinator-staged-hook.{json,stdout,stderr}` hashes verify. Independent restoration
verifies supervisor16405/server16414, ten providers,687 assets, Mach/input, a quiet
census and replacement bridge3620498; old bridge2975466's death cause is unmeasured, so
no lifetime continuity is claimed.

Count decision: zero new and zero cleared. The lookup raw3/port0 and Foundation4099
join narrow the held enumeration/seeding failure that r8 already scoped; its lower
producer (pipe transport or internal reply error) is not measured and no backend is
joined, so no distinct obstacle or clear follows. Counted `80ebb11` FULLPATH stays
open. Next measure routine804's actual bootstrap pipe request/reply and the executed
reply-error consumer for com.apple.mobile.installd.

## Kernel trampoline receive wait r15, 2026-10-29

Second of the four results. Evidence:
`.cache/evidence/filesystem-identity-post-selection-receive-20261029-r15/{report.md,finalization.json,coordinator-review.json,returned.patch,coordinator-staged-hook.json}`
and `large/{receiver-join.json,run1-event-summary.json,run2-event-summary.json,qualified1.json,qualified2.json}`.
Source and note are pinned to git `8675e6c`.

Measured, two original attempts on xsim-native (fir5p, candidate8f06def6, server
71be144d); outer controllers exit0 after409.295/360.192 s and original requests exit1
after124.259/125.306 s; all ten disk-floor checks exit0. Attempt1's selector searched
a hyphenated name and missed Apple's launchd_sim_trampoline_tank argv; the server
authenticates its704 receiver74/birth3921039, but no receiver capture, copy-out804,
final404, 705 or lsd follows. Attempt2 corrects the selector: server line156 names
destination receiver73/birth3962088/guest25, which the observer independently
authenticates by birth and PID namespace before attaching to an already pending
recvmsg on fd1023 (one iovec, capacity48). The PC maps to frozen client c0639e7f
`_linux_syscall+9`, its caller to `_dserver_rpc_hooks_receive_message+0x3c`.

Limits. Raw RAX-512/-38/-512 at attach, resumed entry and the80-second timer are
interrupted or restarted Linux syscall states, not a completed receive, an ENOSYS
result or an Apple return. The request that put the trampoline into recvmsg and its
server reply owner are uncaptured; later call38 replies during teardown are not
joined. Host stops rise from16999 to51364 and attempt2's send-to-attach delay is
1.561176 s; observer overhead is unmeasured, so the timeout assigns no backend. No
normal reply, final404 replay, 705, launchctl receive or lsd follows. R14's final404
queue selection and authenticated launchctl wait, r12's705/child48 and r13's
guest50/47 identities remain the farther, separate witnesses.

Qualification and hashes. Pre-attach suite-v1 passes27 (attempt1) and28 (attempt2);
the coordinator's normal staged hook ran25 tests on staged tree 902f9c72 (exit0,
124.512 s), a separate scope whose receipt hashes verify. No final qualification or
full discovery ran; r14's interrupted `F.FF` stays unclassified. Four staged files
match git `8675e6c`; eight restoration receipts verify and the owner ends stopped.

Count decision: zero new and zero cleared. An authenticated pending receive inside
the zero-FSID path, counted once across owners, without a failing operation, is not a
distinct obstacle; nothing passes 705, so nothing clears. Next capture the preceding
request and server reply owner with only the needed hooks and measured observer cost,
then replay final404 and the launchctl continuation toward705/lsd.

## Auxiliary export dependency refusal r12, 2026-10-29

Third of the four results. Evidence:
`.cache/evidence/native-pointed-container-request-20261029-r12/{report.md,coordinator-review.json,launch1.json,disk-floor1.json,qualified1.json,qualified2.json,frozen-source-verification.json,scoped-output-hashes.json,independent-after1.json,state-after1.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `a96f29a`.

Measured. Zero original launches and zero debugger attachments. One preparation
transaction exits1 after36.630981 s because its in-container disk-floor guard exits2
in0.037180 s: the frozen594-file export omitted `tools/disk_floor.py`. Host DATA
checks had passed, so this is a missing export dependency, not low disk and not an lsd
or backend result. No replay follows.

Limits. Source/594 with qualified1 (148 checks) was the used preparation, after an
initial missing-receipt refusal; corrected source2/596 adds the disk-floor tool and
test from `9b92ed2` and passes qualified2 (155 checks), unused. Cleanup receipt
`unload-original.json` records empty stdout while the retained46-byte stdout
(`semaphore_timedwait failed (internally): -111`) matches the later scoped manifest;
timing and cause are unproved, so not every immediate receipt matches its final
stream. R11's two host-unreadable outputs (`attempt2/validation/load-148-2.stdout.json`
and its `.stderr`) remain unrevalidated.

Verification. Three staged files match git `a96f29a`; both frozen sources (1190
entries) and45 scoped run outputs verify, and19 of20 nested streams match. The
coordinator's normal staged hook ran23 tests on staged tree df65601f (exit0,
18.812 s), separate from the148/155 qualifications; its receipt hashes verify.
Restoration comparisons pass and the owner ends stopped137.

Count decision: zero new and zero cleared. Preparation without an original run
changes no count. R10's outer systemContainerURL return and fileExistsAtPath: Boolean1
(`85ed83f`) stay the frontier and the held userContainerURL/volume-receiving scope is
unchanged. Next run the corrected596-file export to the system-container bracket.

## HID auxiliary multithread qualification refusal r7, 2026-10-29

Fourth of the four results. Evidence:
`.cache/evidence/display-backboardd-hid-receiver-20261029-r7/{report.md,artifacts.json,coordinator-review.json,attempts.json,final-qualification-refusal.json,final-offline.json,final-runner-tests.json,current-lifetime-baseline.json,independent-before.json,independent-before2.json,independent-final.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `0e4b885`.

Measured. Zero original reservations, launches or live attachments. The synthetic
pthread receiver fixture runs eight hooks across two workers, but handlers report
rt=4 trap=12 against the required4/4 and the fixture exits42 before its intended
fault: qualification1 (6.430 s), qualification2 (6.409 s) and the final strict
launcher (6.376 s) each exit2 and publish no success receipt. The production attach
guard stays unconditional. Independent idle checks against a distinct read-only
baseline authenticate server6816/birth3894010 (darlingserver f6a7f7d9) and its child
host launchd6831/birth3894019 (mldr c14abf16), untraced and running: before2 exit0
(4.111 s) and final exit0 (10.548 s); independent-before's in-container placement
exits1 and stays recorded.

Limits. The excess traps coincide with eight hardware hooks but do not prove r6's
server-death cause; multithread fault handling and detach stay unqualified. The idle
checks are resource and identity readback, not original functionality, same-lifetime
restoration or clean shutdown. The lost server2545/host launchd2560 lifetimes, r6's
failed restoration1 and legacy alias refusal remain history; zombies remain.

Verification. Five staged files match git `0e4b885`; the review verifies52 evidence
and23 large outputs and four read-only source snapshots. The focused21 tests exit0
with one expectedFailure and the runner's9 tests are separate checks; the
coordinator's normal staged hook ran15 tests on staged tree 79fd619d (exit0, 29.109 s)
including the same expectedFailure, whose output again shows rt=4 trap=12 and
fixture42. None is a qualification pass; its receipt hashes verify.

Count decision: zero new and zero cleared. Our observer's qualification failure is
setup, not an Apple or backend obstacle, and no original runs. R5's message702 and
launch_sim_find_endpoint caller join stay the frontier. Next correct trap delivery
without relaxing the4/4 assertions, then qualify the exact controller before
measuring message702's receive owner and the parent's remaining loader work.

Across all four sections: zero new and zero cleared; counts remain75 new,63 cleared,
12 remaining across18 daily rows; October29 has one new and one clear, GUI0/4.
Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten and r11 timeout130 corrections, the full-suite baseline correction,
and every prior hold. Saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z persist.

## Display installation pipe internal reply r10, 2026-10-29

Offline reconciliation from metrics `5735a39` integrates two committed results in
commit order, one section each: display r10 `c70a61a` (this section) and HID r8
`330fe3c`. At `330fe3c` on 2026-10-29, the returned kernel r16 and auxiliary r13
results are under review without a commit, and the later HID r9 and display r11 rounds
have no commit; all four are excluded, as is uncommitted working-tree source. The entry
HTML SHA-256 `7e28bab6e5a4baab66ac33f51ae525b7c5d17c9ae562012f14bf39752f783db4` is
preserved read-only at `.cache/large/coordinator-blocker-entry-5735a39/entry.html`,
with receipt `.cache/evidence/coordinator-blocker-live-results-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-installation-pipe-result-20261029-r10/{report.md,coordinator-review.json,coordinator-integration.json,installation-pipe-join.json,allattempts.json,coordinator-staged-hook.json}`.
Source and note are pinned to git `c70a61a`.

Measured. One original capture, original2 (host exit0 after1005.448 s), authenticates
original lsd17363/birth4096252 (image c80519c2) and retains125 events,132 instruction/
image validations and24 joins. Foundation connection140666796526896 creates the XPC
connection that selects com.apple.mobile.installd/type2/handle1000/lookup-handle0/
flags0; executed dictionary setters join request140667870483088 through routine804,
the pipe call/entry/pack and the wire exchange (176-byte request, message ID
0x40000324; return0 with a108-byte reply). The pipe returns0 with internal reply
137266635754800; the executed int64 getter for `error` returns3 and libxpc releases
that same reply with saved3. Outer consumers return3 with nil reply-out and the
lookup returns3/port0, so nil outer reply is not pipe transport failure. The same
connection's proxy/completion joins Foundation's NSCocoaErrorDomain/4099 constructor,
the installation callback, store, scan01 to00, enumeration Boolean0 and
setSeedingComplete:NO before the worker returns.

Limits. The bootstrap server's namespace lookup that writes error3, its peer and
backend are unmeasured; no numeric protocol field authenticates a peer and3 is not
decoded. The exact3-to4099 translation instruction and initial stack-byref forwarding
are not sampled. Only128 bytes of each wire buffer are retained. The mapdb Cocoa4097
endpoint join stays unmeasured; FULLPATH/Cocoa256/POSIX45 stays separate. Original1
launches no lsd (authored acquire exit1). Broader observation_qualified stays false;
three managed removal errors, the candidate cleanup-deadline miss despite eventual
ECHILD,29 discovery refusals and the128 MiB backend truncation remain. Two independent
restoration refusals (reused final-mach directory; missing socket link) are retained.

Verification. Both owned sources and the progress note match git `c70a61a` and the
review/integration hashes; the three returned evidence hashes, the raw gdb output and
both114-check pre-attach receipts verify. The coordinator's normal staged hook ran118
tests on staged tree b55c7e5e (exit0, 86.178 s), a separate scope from the114-check
preparations and the three affected tests; its stdout/stderr hashes verify. Automatic
and corrected independent3 restoration authenticate supervisor17765/server17774, ten
providers,687 assets and bridge3620498/birth3907814; this is r10's retained bridge
lifetime, not continuity with r9's lost2975466.

Count decision: zero new and zero cleared. R10 moves the held enumeration/seeding
failure's error into the server's reply, but its producer is unmeasured and no backend
is joined, so it is a narrower diagnosis of the obstacle r8/r9 scoped, not a distinct
one; the lookup still fails, so nothing clears. Counted `80ebb11` FULLPATH stays open.
Next authenticate the receiving bootstrap server and namespace lookup that produce this
request's internal reply error3.

## HID auxiliary qualified registration r8, 2026-10-29

Second of the two results. Evidence:
`.cache/evidence/display-backboardd-hid-receiver-20261029-r8/{report.md,artifacts.json,coordinator-review.json,coordinator-integration.json,measurement-summary.json,qualification2.json,coordinator-test-portability-fix.json,coordinator-staged-hook-attempt1.json,coordinator-staged-hook.json}`
and `attempt1/`. Source and note are pinned to git `330fe3c`.

Qualification. Baseline reproduces r7's expected failure; delivery1-3 fail and
delivery4 passes. Qualification1 passes25 tests but refuses for source drift (its
source reconstruction is labelled reconstructed, not contemporaneous). Qualification2
passes26 frozen checks in31.843 s without skips or expectedFailure: exact rt4/trap4,
eight hooks across two workers, receiver/copyout joins, thread create/exit, SIGSEGV
and detach. SIGTRAP stays nopass; only stopped user traps with nonpositive si_code are
redelivered and positive-code traps refuse.

Measured, one original attempt with no replay or observer incident. Parent launchd_sim
7402/birth4122925 maps the authenticated original image. Registrar7417 sends two
160-byte Mach702 requests for com.apple.CoreSimulator.host.bootstrap_port from mapped
liblaunch_sim call sites (fc04f193). Both kmsgs reach server ipc_kmsg_copyout entries;
the first destination's audit PID257 joins the original trampoline7430, the second's
audit253 joins parent7402. The registrar exits0 in106.841341 s with find-before3/port0,
register0/port2307 and find-after0/port2307, without r5's alarm120; EUID1000 and
restoration0 verify.

Limits. No port-transfer mechanism, copyout return or Apple handler is inferred. A
targeted SIGINT samples the parent in host dyld at a Network.framework pread (rax256,
count256, offset12236288), an instrumented bound rather than storage latency or loader
failure; LC_MAIN does not hit before the intentional detach, so parent main, backboardd
startup and HID delivery stay unproved. Controller exit254/KeyboardInterrupt is our
bound. Unregister/unload0 coexist with label-removal1 and retained zombies, with no
clean-shutdown claim. Independent before/final idle checks reauthenticate current
server6816/birth3894010 and host launchd6831/birth3894019, ten provider hashes,
power/inhibitor, alias and read-only mounts: resource readback, not functionality. Lost
server2545/host2560 lifetimes, r6's failed restoration1 and r7's nonqualifying
expectedFailure stay history.

Verification. Three owned files and the note match git `330fe3c` and the review; all
137 evidence and43 large outputs in `artifacts.json` verify. The test differs by
design: the coordinator's first normal staged hook ran8 tests on staged tree 9c53c10e
and exits1 (19.783 s) because the mock baseline resolved through the shared `.cache`
outside the staged ROOT. That attempt1 receipt is preserved. A post-capture test-only
two-line fix moves the mock baseline under ROOT (b92ab47a to a29598cf); before/after
focused receipts and1361 unchanged preservation hashes verify. The final hook ran8 on
staged tree 20795004 (exit0, 20.129 s). The frozen26 qualification and its original test
remain the live scope; the committed test was never used live. Receipt hashes verify.

Count decision: zero new and zero cleared. R1-r7 held the registrar wait, never
counted, inside the host endpoint registration class that cleared October13
(`af1d8a0`), so its passage here is no numerical clear. The bounded pread is our
sampling bound, not a failing operation, so nothing new. Next measure the parent's
continuation and main entry after the pread, then backboardd startup.

Across both sections: zero new and zero cleared; counts remain75 new,63 cleared,
12 remaining across18 daily rows; October29 has one new and one clear, GUI0/4.
Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten and r11 timeout130 corrections, the full-suite baseline correction,
and every prior hold. Saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z persist.

## Kernel trampoline RPC completion r16, 2026-10-29

Offline reconciliation from metrics `a142e8e` integrates two committed results in
commit order, one section each: kernel r16 `22bfa6c` (this section) and auxiliary r13
`bca8dca`. Their fixed scope ends at `bca8dca`, committed 2026-10-29; any owner result
committed after it, and uncommitted working-tree source, are outside this
reconciliation. The entry HTML SHA-256
`a1646d941c6af5627c8af2a0c33166da8957dd484b30e51f399b63071f720548` is preserved
read-only at `.cache/large/coordinator-blocker-entry-a142e8e/entry.html`, with receipt
`.cache/evidence/coordinator-blocker-kernel-aux-20261029-r1/entry-receipt.json`. This
is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/filesystem-identity-trampoline-rpc-owner-20261029-r16/{report.md,rpc-join.json,coordinator-review.json,coordination-addendum.md,finalization.json,artifact-hashes.json,coordinator-staged-hook.json}`.
Six owned sources and the progress note are pinned to git `22bfa6c`.

Measured, three original attempts on xsim-native (fir5p, snapshot8f06def6, server
71be144d, DMG e27aaecf). Attempt1 (outer exit0/387.701 s, request exit1/128.781 s)
starts server observation after parent load and misses the outstanding RPC entry.
Attempt2 captures an unreplied call38 wait on local name4867 in a different lifetime,
then misses host-observer readiness before any helper launch (inner exit1/384.394 s;
busy-alias unmount32 retained). Attempt3 (outer exit0/376.317 s, request exit1/
127.037 s) joins server RPC entry50 and reply175 by call, body, server thread and
trampoline Linux86/birth4171510/guest25 in pid:[4026534230]: a receive-only call38
mach_msg_overwrite (options0x03000006, send0, rcv324, receive-name2563) replies0 after
27.553402 s. The client's fd1023 recvmsg then returns8 bytes, `2600000000000000`
(call38/result0), a normal Linux return unlike r15's raw-512/-38 states. The following
56-byte sendmsg matches all40 body bytes of server entry176 (send40, option1), reply177
and a second recvmsg8 follow, and exit_group(0)/demand_exit0 lands at
1793291127.364117, before helper timeout and not a teardown-only reply.

Limits. The initial client send predates attachment; only its server entry is captured.
No public Mach API return, received Mach header/dispatch or full caller chain is
validated. Helper704 (event173) is a separate transaction: helper124's send-right2563
and the trampoline's receive-right4867 resolve one port/queue (root0, no nodes,
msgcount1 after send0), while the trampoline's completed receive-name2563 is a
different name in its own IPC space with no object resolution. Local numbers across
spaces are not interchangeable; no704 consumption, copyout804, helper return, final404,
705 or lsd birth follows. R14's final404 queue selection and authenticated launchctl
wait, its earlier equal-body404, r12's705/child48 and r13's fresh50/47 stay farther,
separate witnesses. Selection-to-attach0.956472 s, server callbacks20.289009 s over
21543 stops and receiver callbacks0.013094 s exclude trap/scheduling/resume costs, so
no observer overhead, timeout cause or backend is assigned. Candidate-start wrappers
exit124 despite printed uid0 and are not launch evidence.

Qualification and hashes. Pre-attach suite-v1 passes29/29/29 (qualified1,2,3b), each
before its own attempt. The failed offline qualification3 (one stale host-observer
assertion) survives as `large/qualified3.stdout` and `.stderr`; the `large/qualified3.json`
named by `finalization.json` is absent and is not a fourth original attempt.
`run1-source-verification.json` is a later comparison against the run2 revision: its
qualified column and the reconstructed attempt1 patch match qualified1, not a
contemporaneous run1 rehash. The coordinator's normal staged hook ran29 tests on staged
tree 552931c6 (exit0, 41.401 s), a separate scope from the pre-attach suites, r15's
27/28 and the coordinator's earlier staged25; its stderr also carries a synthetic exit7
receipt line, and its stdout/stderr hashes verify. Six staged files and the note match
git `22bfa6c`, the review and integration; all154 artifact hashes,14 disk-floor receipts
and three stopped provider/account restorations verify. No full discovery ran.

Count decision: zero new and zero cleared. The new Status wording names a queued request
inside the zero-FSID path, counted once across owners, without a failing operation, so
it is a narrower diagnosis, not a distinct obstacle. R15's pending receive was never
counted, so its normal completion clears nothing, and nothing passes705. Next
authenticate who creates or transfers right4867 and who should consume704, then
capture that receive and the original caller continuation before any backend change.

## Auxiliary pointed system-container exchange r13, 2026-10-29

Second of the two results. Evidence:
`.cache/evidence/native-pointed-container-request-20261029-r13/{report.md,measured-joins.json,coordinator-review.json,coordination-addendum.md,final-verification.json,scoped-output-hashes.json,unreadable-output-retrieval.json,coordinator-staged-hook.json}`.
The progress note is pinned to git `bca8dca`; the four owned source/test files are
unchanged from `a96f29a`.

Measured, two original attempts on xsim-native-aux (va1p, provider65425a4d, server
b8940fae, DMG e27aaecf), both after the corrected596-file export passes qualification2
(155 tests, zero failures/errors/skips; qualification1's three synthetic failures and
exit2 are retained). Attempt1 has no lsd attachment (helper exit1/122.058 s; controller
exit0/208.033 s is transaction completion, not an lsd pass). Attempt2 authenticates
original lsd139/birth4174038 (image c80519c2, CoreServices f5c71c6e,26 site
validations,148 transport entries/147 returns, bounded, error null). Pointed send24
captures the complete292-byte inner request (SHA-256 bc6f1858, com.apple.lsd,
destination10243/local2563, options1049137) inside the distinct96-byte MIG716207
envelope; receive27 (options117457422, receive16384, port2563) returns0 with a
complete4284-byte message, ID536870912 (SHA-256 ae282e80), which is exactly the prefix
of its16384-byte buffer (SHA-256 13362949) and carries the system path at offset384.
Twenty-seven joins tie both to one system-path operation as separate send and receive
operations, not one mach_msg transaction. The outer systemContainerURL returns nonnull
at0x16ffa1, its exact path feeds fileExistsAtPath: (Boolean1 in AL at0x170005), and
the post-exists call/return (0x17000b/0x170011) and defaultManager caller-side
call/return (0x1700c7/0x1700cd, nonnull) execute.

Limits. No method-body entry is independently sampled; no defaults branch,
userContainerURL or user entry executes, and registration completion refuses
(`observer did not finish registration`). Pending sequence148 (options3, send44,
receive128, port1539) has no owner and is not assigned to userContainerURL or a backend.
No service status is decoded. Detach passes only detach, with TracerPid0 checked on
every task (139,167-170). Attempt2's `candidate-start.stdout` hashes 935170b3 against
its receipt's ac352e0f, and r12's cleanup stdout keeps its empty-receipt versus
46-byte mismatch; both contain `semaphore_timedwait failed (internally): -111` and
their timing/cause stays unproved. R13's two host-unreadable load-139-2 outputs are
hashed only through read-only retrieval copies; r11's two historical unreadable outputs
stay unrevalidated. The recorded1936-output manifest is not freshly rescanned: the
review's whole rehash was interrupted under host I/O contention, after it verified100
targeted immediate streams with only the candidate-start mismatch.

Verification. The note matches git `bca8dca` and the review; all four owned source/test
files equal `a96f29a` and the returned hashes; six predecessor pins, the three binary
exports, the raw-copied joins and17 command receipts verify, and six immediate disk
guards pass. The coordinator's staged hook was documentation-only (exit0, 0.666 s, no
tests), a separate scope from qualification2/155 and r12's used148, unused155 and
staged23. Independent restorations and stopped exited137 states pass for both attempts.

Count decision: zero new and zero cleared. The pointed request was unobserved, never a
counted failure, and userContainerURL is still unmeasured, so nothing clears; no
failing operation is measured, so nothing new. R10's outer URL/path/Boolean1
(`85ed83f`) stays its own proof, and the userContainerURL and volume-receiving holds
stay. Next follow lsd after the defaultManager return and pending transport to the next
branch and the actual userContainerURL call within unchanged bounds.

Across both sections: zero new and zero cleared; counts remain75 new,63 cleared,
12 remaining across18 daily rows; October29 has one new and one clear, GUI0/4.
Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten and r11 timeout130 corrections, the full-suite baseline correction,
and every prior hold. Saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z persist.

## HID auxiliary parent continuation r9, 2026-10-29

Offline reconciliation from metrics `e318ecc` integrates one committed result, HID
auxiliary r9 `61862fe`. Its fixed scope ends at `61862fe`, committed 2026-10-29; every
other owner result, whatever its later status (returned kernel r17 under review,
dispatched display r11 and auxiliary r14 included), and uncommitted working-tree
source, are outside this reconciliation. The entry HTML SHA-256
`7282b2bba9e8ec3195f73fc271193c76903e774d704b2493b96503190c8a174f` is preserved
read-only at `.cache/large/coordinator-blocker-entry-e318ecc/entry.html`, with receipt
`.cache/evidence/coordinator-blocker-hid-continuation-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-backboardd-hid-continuation-20261029-r9/{report.md,artifacts.json,coordinator-review.json,coordination-addendum.md,coordinator-integration.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
Five owned sources and the progress note are pinned to git `61862fe`; with the
`docs/PORTING.md` row and the coordination addendum, all eight changed files follow
`e318ecc` directly.

Measured, three original parent attempts on xsim-display-aux. Each original load
exits0 and authenticates launchd_sim 8ec3fd55 (parents7942/birth4246851,
8222/birth4266192, 8507/birth4293878). The observer arms a persistent hardware
breakpoint at LC_MAIN0x10000ffc3, from the unique load command; it never hits, and no
backboardd candidate is authenticated. Every registrar command exits1 (121.411310,
121.409421 and123.226056 s) after four actual_right_type receipts and before any
credential-selection or original find/register output. Attempts1/2 end observation
on that failure; attempt3 keeps a 240-second passive window with112 censuses that
start only after registration returns. Intentional SIGINT stops sample successful
host-dyld (offset960331, d4d4ccae) preads: AppleAccount12/12 at3235952, vImage256/256
at3858432 and LocalAuthenticationCore256/256 at68608.

Limits. Exit1 belongs to the launched helper command, not an original endpoint API
status, raw wait status or proved signal. Credential-selection entry and return are
unmeasured; the helper-owned alarm120 inside the outer timeout130/kill-after5 is
compatible timing only. The pread samples are successful-read snapshots, not latency,
deadlock or loader failure, and different replay lifetimes do not continue r8's
parent. Registration-time gaps, intervals between censuses and execution after detach
are unmeasured; main, backboardd startup, HID delivery, pixels and input stay
unproved and all four acceptance checks stay false. R8's register0/find-after
right2307 and both message702 copyout-entry witnesses are preserved: its137 evidence
and43 large artifacts rehash unchanged, and r9 neither reproduces nor invalidates
them, so no regression is inferred. Independent idle checks after each attempt keep
server6816/birth3894010 and host6831/birth3894019, ten installed hashes, power,
alias and read-only mounts as recorded resource state. Unregister1, unload0,
label-removal1 and zombies are retained, with no clean-shutdown claim. The
three-attempt allowance is exhausted; a further round is a new r10 topic.

Qualification and hashes. Qualification1 (`Ran 27 tests in 28.563s`, receipt
28.601 s, verifier2624c0bf) precedes attempts1/2 and is historical; qualification2
(`Ran 27 tests in 30.705s`, receipt30.785 s, final verifier119a5c3d) precedes
attempt3. Both record zero failures/errors/skips, no expected failure, matching
stdout/stderr hashes and16 inputs. Both r9 receiver tests are a29598cf, the r8
post-capture portability fix; the frozen r8 strict26 test b92ab47a stays mode0444
and is not replaced. The coordinator's normal staged hook ran23 tests (exit0,
27.242 s) and committed `61862fe`, a separate scope from both qualifications; no full
discovery ran. All six owned hashes match the review, the integration and git
`61862fe`; `owned.patch` equals the git diff from `330fe3c`; all308 evidence and43
large artifacts, three review outputs, nine disk-floor exits0 and the staged-hook
streams verify.

Count decision: zero new and zero cleared. The registrar exit is our helper's command
status with no measured failing original operation, so it is no distinct new
obstacle; main, backboardd startup and HID delivery remain unmeasured, so nothing
clears. The new Status wording narrows the same held, never-counted parent-continuation
scope inside the host endpoint registration class cleared October13 (`af1d8a0`). Next
measure the registrar's credential-selection entry and return before its alarm, while
keeping the qualified parent LC_MAIN observation.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one
new and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both
bv1p receiving holds, the r10 eleven-versus-ten and r11 timeout130 corrections, the
full-suite baseline correction, and every prior hold. Saved provider stops and the
GLM small-task restriction until2026-11-02T10:00Z persist.

## Kernel parent704 consumption r17, 2026-10-29

Offline reconciliation from metrics `6271c7b` integrates three committed results in
commit order, one section each: kernel r17 `28e7048` (this section), display r11
`f89457c` and auxiliary r14 `e6b13f6`. Their fixed scope ends at `e6b13f6`, committed
2026-10-29; any owner result committed after it (the later HID auxiliary commit
`cc6ed6c` included) and uncommitted working-tree source are outside this
reconciliation. The entry HTML SHA-256
`be80d5fc8ae6c6f66324cf0b3a43c372f32a251ac946f24edbbb21622650d485` is preserved
read-only at `.cache/large/coordinator-blocker-entry-6271c7b/entry.html`, with receipt
`.cache/evidence/coordinator-blocker-three-owned-results-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/filesystem-identity-704-consuming-receive-20261029-r17/{report.md,coordinator-review.json,coordinator-integration.json,coordination-addendum.md,coordinator-correction.md,coordinator-pid-correction.json,measured-joins.json,coordinator-staged-hook.json}`.
Three owned sources and the progress note are pinned to git `28e7048`; with the
`docs/PORTING.md` row and the coordination addendum, all six changed files follow
`61862fe` directly.

Measured, two original attempts on xsim-native (fir5p, snapshot8f06def6, server
71be144d, DMG e27aaecf, launchd_sim 8ec3fd55). Run1: helper130/birth4290296/guest28
sends704 on right4611; event253 joins that kmsg to the trampoline92/birth4289634/
guest25 receive right4355, queued with msgcount1 (event254 return0), while the
trampoline waits on a distinct local4867. The trampoline receives707 carrying one
receive descriptor for4355, then708 on4867; MOVE_RECEIVE(16) for4355 returns0 with
the local entry cleared (event260), and actual copyout704 returns0 in original
launchd_sim86/birth4289223/guest22 in pid:[4026534230] (event263), authenticated by
its original executable mappings, not host per-user launchd. Run2 repeats it
independently: helper124 right2819, trampoline86/birth4331886 local2563 (a
transferred destination in this lifetime; r16's receive-name2563 is not equated),
MOVE_RECEIVE return0 at event261 and copyout704 return0 at event264 in parent79/
birth4331314/guest21, pid:[4026534231]. In both, the helper's704 receives804 with
transport return0 and body status0 at helper event34, and original helper stdout
prints `launch_sim_spawn result=0`. The helper's later lookup404 returns504/0, it
sends705, and each parent copies out705 with result0 (server events395/396).

Limits. No805 reply, helper705 return, fresh child Linux identity or exec, or
original lsd birth is captured; each command exits124 after130.009781/130.268761 s.
The initial client send precedes attachment; public trampoline Mach API return,
complete caller dispatch, original destination allocation, the parent's receive-right
copyout during transfer and the parent handler's internal dispatch/return are not
hooked, so MOVE_RECEIVE plus same-kmsg copyout proves movement and consumption, not an
allocation history. Run2's right hooks arm at the first authenticated RPC. Callback
time (54.534385 s over28017 stops; 46.900802 s over26928) excludes trap, condition,
scheduling and resume costs and assigns no timeout cause. R12's farther705/child48
witness, r13's fresh-namespace joins, r14's final404 selection and r16's failed
qualified3 streams stay separate dated evidence.

Correction. The coordinator review is `ready:false` only for finding R17-1: the
report's "response body return code0 and PID48" merges both attempts.
`coordinator-pid-correction.json` independently decodes the804 reply at zero-based
event34 of each `large/runN/bootstrap-helper/events.jsonl`: bytes36..39 are
`30000000` (run1 guest48) and `2f000000` (run2 guest47), and the original
`original-request/stdout` prints `actual_child_pid=48` and `=47`; the raw and stdout
hashes match. `coordinator-correction.md` supersedes the immutable report's identity
wording and the post-capture owner-note wording; the report (SHA-256 `ab9282dd`) and
every raw hash are unchanged. The integration review is ready with R17-1 resolved;
only the note changed after review (fa1bb731 to17845eb9), and the committed
`docs/PORTING.md` row carries the correction link, while `porting-gate-row.md` keeps
its pre-correction "awaits correction" wording as evidence. The correction is
recorded in the tree's `resultCorrections`; the original review is preserved.

Qualification and hashes. Focused receiver suites pass4/4 before each launcher; both
complete pre-attach suites pass29 tests (qualified1b40.533 s, qualified2 20.005 s;
zero failures/errors/skips; stream hashes verify), and qualification2's13 inputs
match final source. An initial launcher refusal (exit2, 0.084 s) on reserved
qualified1 paths launches no original; its streams are retained. The coordinator's
normal staged hook ran19 tests on staged tree d212dcca (exit0, 84.730 s; `Ran 19 tests
in 75.591s`) and committed `28e7048`, a separate scope; its stderr again carries a
synthetic exit7 receipt line. No full discovery ran. All108 artifact hashes and six
historical references verify; `returned.patch` matches the review's fc07c69b and
contains the git `22bfa6c..28e7048` code diff; the owned files are unchanged from
`22bfa6c` through `61862fe`.

Count decision: zero new and zero cleared. R16's queued704 Status was a narrower
diagnosis inside the zero-FSID path counted once across owners, never a separate
count, so its consumption clears nothing; the missing805 names no measured failing
operation, so nothing new, and zero FSID stays open. Next observe the original
parent handler after it consumes705 and authenticate each fresh returned child
(run1 guest48, run2 guest47) through exec.

## Display installation namespace bucket r11, 2026-10-29

Second of the three results. Evidence:
`.cache/evidence/display-installation-namespace-20261029-r11/{report.md,coordinator-review.json,coordination-addendum.md,installation-namespace-join.json,allattempts.json,qualification.json,coordinator-staged-hook.json}`.
Four owned sources and the progress note are pinned to git `f89457c`; the observer
and its test are new files, and the other owned files are unchanged from `c70a61a`
through `28e7048`.

Measured, one original attempt (run2, host exit0 after1177.567 s). Original
launchd_sim18305/birth4271670 (image 8ec3fd55) consumes original lsd18435/
birth4311412's (image c80519c2) com.apple.mobile.installd request, both authenticated
in pid:[4026534031]/mnt:[4026534030]; the complete176-byte receiver message matches
all104 body bytes in the client's128-byte sample. The actual namespace resolver
returns domain140587021945344 with error0, equal to the current namespace. Service
lookup of com.apple.mobile.installd (lookup-handle0/flags0/instance0) reaches bucket4,
which is empty, with redirect0; the table and service lookup both return record0/
status3. The reply builder at launchd_sim+0x2e980 sets `error` to3 on reply
138088392182688; demux and the pipe reply send return0. On the client, pipe0, getter3
and release join outer3/port0, Foundation NSCocoaErrorDomain4099 (error
140210590482208), callback/store cell01 to00, enumeration0 and setSeedingComplete:NO
before the worker returns. All27 joins pass with15 receiver and125 client events and
16+132 mapped instruction validations.

Limits. Integer3 is not decoded as Mach, POSIX or unsupported. The full client wire,
kernel port-object transfer/copyout, the exact3-to4099 translation, stack-byref
forwarding and any mapdb/FULLPATH causal join are unmeasured. The review notes that
the retained original manifest names the com.apple.mobile.installd job and same-name
MachService while r11's configuration stages no installd job; that omission is only a
staging hypothesis for r12, with no original-job lifecycle proof of why the bucket is
empty. The authored helper exits1 after121.815 s following launch_sim_spawn0/child63.
Broader observation_qualified:false, three managed-removal errors, the candidate
cleanup-deadline miss despite ECHILD and the128 MiB backend truncation remain.
Automatic and independent restoration pass supervisor18860/server18869, ten
providers and687 assets; bridge3620498/birth3907814 has no continuity with r9's lost
2975466. Candidate snapshot202ba975 and accepted0fe34c85/composition425701eb are
unchanged.

Qualification and hashes. Suite-v1 passes117 pre-attach checks (38 used inputs,
zero failures/errors/skips, stream hashes verify) on a frozen596-file read-only tree;
affected runs1-4 fail and5/6 pass eight tests each; an interrupted qualification
(-2, 58.195 s), a freeze-copy failure and an early FileNotFoundError launch no
original. The coordinator's normal staged hook ran121 tests on staged tree e2f37f99
(exit0, 84.696 s; `Ran 121 tests in 73.596s`) and committed `f89457c`, a separate
scope from the117 pre-attach checks, the two passing eight-test affected runs, the
predecessor staged118 and r10's two114-check preparations. No full discovery ran.
The five owned hashes match the review and git; seven evidence hashes, both raw gdb
outputs and the four capture hashes verify.

Count decision: zero new and zero cleared. The producer is now joined, but under the
held-ENOENT precedent a joined producer counts only as a distinct obstacle, and this
one, a lookup miss for a service whose job r11 does not stage, cannot be separated
from that setup omission: the October26 launch-omission precedent
([ledger](#2026-10-26-cleared-2-new-1)) counts missing job staging as no obstacle,
as display r9's nil lookup with lsd omitted proved no lookup defect. The lookup still
fails, so nothing clears; the enumeration/seeding failure stays held and counted
`80ebb11` FULLPATH stays open. Next determine which original installation-daemon job
and endpoint lifecycle should populate this namespace before changing providers.

## Auxiliary pending system-container receive r14, 2026-10-29

Third of the three results. Evidence:
`.cache/evidence/native-post-default-manager-20261029-r14/{report.md,coordinator-review.json,coordinator-integration.json,coordination-addendum.md,measured-joins.json,qualified3.json,historical-limitations.json,coordinator-staged-hook.json}`.
The observer, its test and the progress note are pinned to git `e6b13f6`; the volume
controller and its test equal the review's unchanged references, and the owned files
are unchanged from `bca8dca` through `6271c7b`.

Measured, exactly three original attempts on xsim-native-aux (va1p, provider
65425a4d, server b8940fae, DMG e27aaecf). Attempts1/2 attach launchd_sim88/
birth4321046 and62/birth4344533 but record no program entry or activation and miss
lsd. Attempt3 records launchd_sim62/birth4365937 entry and activation, then original
lsd146/birth4385442 (image c80519c2) entry, the outer systemContainerURL call and the
internal system-path call: 60 events,29 transport entries and28 returns. Sequence26
is a receive-only call (options117457422, send0, receive16384, port4611) whose
lifetime, original-call owner and outer call match the executed system-path and
systemContainerURL brackets; it has no matching return, and no system-path return,
outer URL return, defaultManager, added post-default site or userContainerURL
executes. Eight joins pass against raw `volume.stdout` (SHA-256 350faed9).

Limits. The preceding send24 and its raw zero return are separate transport events,
not a completed response or service success; no backend or causal assignment to
userContainerURL follows. R13's completed exchange and defaultManager caller return
stay the farther frontier and are not revalidated. Attempt3's detach is checked
(TracerPid0 on tasks146,176-180); `volume-completion-refusal.json` keeps
`observer did not finish registration`, and attempts1/2 have no lsd detach. Helpers
exit1 (122.395/122.424/122.897 s); controller exits0 are transaction completion. The
added caller/return pairs (CoreServices0x1700d0/d5,0x1700dc/e1,0x1700ee/f4,
0x17010d/113,0x170143/149) pass synthetic qualification but execute on no original
lsd, so they are preparation. R12's cleanup and r13's candidate-start stdout
discrepancies, r11's unreadable outputs and the bounded148-stream rescan keep their
limits in `historical-limitations.json`. Independent stopped states are exited137.

Qualification and hashes. Qualification1 (exit2, 141.958 s) fails two parent
armed-timeout assertions and qualification2 (exit2, 0.041 s) is an export-copy race
with no tests; neither authorizes an original. Qualified3 passes155 tests (zero
failures/errors/skips, stream hashes verify) on the frozen596-file source2 before
every attachment. The coordinator's normal staged hook ran94 tests on staged tree
ebe2609a (exit0, 74.309 s; `Ran 94 tests in 61.657s`) and committed `e6b13f6`, a
separate scope from qualified3/155. No full discovery ran. The report, returned-hash
receipt, five returned hashes, three review artifacts and the raw capture verify.

Count decision: zero new and zero cleared. The pending receive is an unfinished
bounded capture of an exchange r13 completed, not a measured failing operation, so
nothing new; userContainerURL is still unmeasured, so nothing clears, and the
userContainerURL and volume-receiving holds stay. Next complete the bounded
system-container receive and authenticate the next post-defaultManager caller/return,
keeping r13's frontier separate.

Across all three sections: zero new and zero cleared; counts remain75 new,63 cleared,
12 remaining across18 daily rows; October29 has one new and one clear, GUI0/4.
Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p receiving holds, the r10
eleven-versus-ten, r11 timeout130 and r17 guest47 corrections, the full-suite baseline
correction, and every prior hold. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist.

## HID auxiliary parent main and backboardd mapping r10, 2026-10-29

Offline reconciliation from metrics `8d087cd` integrates one committed result, HID
auxiliary r10 `cc6ed6c`. Its fixed scope ends at `cc6ed6c`, committed 2026-10-29;
kernel r17 `28e7048`, display r11 `f89457c` and auxiliary r14 `e6b13f6` were committed
before it and integrated at `8d087cd`, and any owner result committed after it
(kernel r18 `cca1509`, committed during this refresh, and dispatched display r12 and auxiliary r15 included) and uncommitted
working-tree source are outside this reconciliation. The entry HTML SHA-256
`3703945fe8cb6e968aa5f7116e26b6edb2276175f5302f5753cc1c87c2e0f74c` is preserved
read-only at `.cache/large/coordinator-blocker-entry-8d087cd/entry.html`, with receipt
`.cache/evidence/coordinator-blocker-hid-main-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-backboardd-hid-credential-selection-20261029-r10/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-integration.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json}`.
The registrar observer, its test, the verifier and the progress note are pinned to git
`cc6ed6c`; `tests/test_display_backboardd_hid.py` is a reviewed, qualified unchanged
input that keeps its `61862fe` pin. With the `docs/PORTING.md` row and the
coordination addendum, all six changed files follow `e6b13f6` directly. The
working-tree versions of four of these owner files differ and are not read.

Measured, one original parent load on xsim-display-aux, no replay. Registrar9625/
birth4406641 in pid:[4026534025] runs the frozen authored helper acc4be92: hardware
hooks authenticate its seteuid call at0x100000ef7 with RDI1000, entry into mapped
Darling libsystem_kernel98906c79 and caller return EAX0 at0x100000efc. That is the
helper's Darwin ABI call, not an Apple-authored seteuid implementation. The following
geteuid returns1000, getuid0, the print getter1000 and verify_identity1. The helper's
next indirect call at0x100000fc3 resolves to authenticated original liblaunch_sim
fc04f193 (image0xc7f), launch_sim_find_endpoint for
com.apple.CoreSimulator.host.bootstrap_port. Independent parent9604/birth4406619
executes original LC_MAIN0x10000ffc3: launchd_sim8ec3fd55, backing inode758676, file
offset81859 and16 live instruction bytes match. Passive censuses (59 during
registration,114 after) authenticate original backboardd10592/birth4437839 in the same
namespace, image f4e3c56c, backing inode759517 and16 mapped header bytes at universal
offset16384; SpringBoard10561, runningboardd10591 and logd10599 appear by argv and
mappings only.

Limits. The `__error` cell holding22 is sampled after geteuid, not on selection return,
and is not a failure status. The endpoint-find caller return at0x100000fc6 is absent;
original callee entry and the static lower bootstrap_look_up call at image0xca5 are
uninstrumented, so neither lower entry nor return is proved. Actual SIGALRM receipts
(si_code128, then si_code0/si_pid733, the helper's printed Darwin PID) and GDB's
SIGALRM termination follow; the unchanged helper alarm120 and the wrapper's exit1 after
123.345491 s are our command status, not an endpoint API errno, and identify no failed
backend. The parent's later Linux syscall60/status0 stop is worker thread10541 in mldr
start_thread, not a whole-process exit; the generic FAULT_SITE label does not make it a
fault. Backboardd's header bytes prove a mapping, not executed main or startup; no
startup-complete receipt exists within the240-second post-registrar window, and the
controller exits1 (433.064384 s including qualification and cleanup, inner
395.812781 s) for that bounded absence. The
censuses are bounded samples, not continuous execution proof; GDB namespace warnings
and incomplete unwinding stay limits. No original frame, Qt/Indigo input or HID
delivery is measured, and all four acceptance checks stay false. All three disk floors
pass (222.8 GiB). Unregister1, unload0 (21.341892 s), four birth-checked survivor
kills, observer exits0, viewer-15, Xvfb0 and zombies are retained, with no clean
shutdown claim. Immediate and independent idle receipts keep server6816/birth3894010
and host6831/birth3894019, ten installed hashes, power, alias and read-only mounts as
recorded resource state; idle original_launches0 describes only its own subdirectory.
R8's register0 and both message702 copyout-entry witnesses are preserved: all158
r8-preserved hashes rehash unchanged, and r10 neither reproduces nor invalidates them,
so no regression is inferred.

Qualification and hashes. Qualification1 (suite-v1, `Ran 28 tests in 35.396s`,
launcher35.438785 s) passes exactly28 tests over16 exact hashed inputs with zero
failures/errors/skips and no expected failure, finishing before the parent load
receipt; its stream hashes verify and its owned inputs equal git `cc6ed6c`. Two failed
preparations (a missing SELECTION_SIGNAL assertion and a plain GDB StopEvent for a user
trap) precede the passing third and authorize no attachment. The coordinator's normal
staged hook ran14 tests (exit0,26.591 s; `Ran 14 tests in 16.729s`) and committed
`cc6ed6c`, a separate scope from qualification1/28, r9's two exact27, r8's strict26 and
the prior normal staged23. No full discovery ran. The four reviewed changed hashes and
the unchanged test hash match the review, the integration, the returned-hash receipt
and git `cc6ed6c`; `owned.patch` (f9a77438) equals the git diff `61862fe..cc6ed6c` of
the four owned files; all278 evidence and26 large artifacts, the three review outputs
and the staged-hook streams verify; the addendum is the committed coordination section.
Receipt joins are in
`.cache/evidence/coordinator-blocker-hid-main-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The parent's LC_MAIN execution passes part
of the held, never-counted parent-continuation scope inside the host endpoint
registration class cleared October13 (`af1d8a0`), so it clears nothing. The missing
endpoint return and the missing backboardd startup receipt are bounded absences: the
lower bootstrap_look_up entry and return are unhooked static preparation, SIGALRM comes
from the helper's own alarm, and exit1 is our command's status, so no failing original
operation or backend is measured and no distinct new obstacle counts. A mapping is not
startup, so nothing about backboardd startup clears. The new Status wording narrows the
same held scope. Next measure the original endpoint lookup's lower call and return and
backboardd's first executed initialization boundary, keeping parent main observation;
production Qt/Indigo input follows only after startup is proved.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one
new and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both
bv1p receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist.

## Kernel parent704 reply status r18, 2026-10-29

Offline reconciliation from metrics `8029b72` integrates two committed results in
commit order: kernel r18 `cca1509`, then HID auxiliary r11 `3cc307a` (next section).
This fixed scope ends at `3cc307a`, committed 2026-10-29; display r11 `f89457c` and
auxiliary r14 `e6b13f6`, integrated at `8d087cd`, stay those owners' latest scopes, and
any owner result committed after `3cc307a` (auxiliary r15 `c2e754a`, committed during
this refresh, and dispatched display r12 included) and uncommitted working-tree source
are outside this reconciliation. The entry HTML SHA-256
`d2f284681d22f0e5de1fefb74f8869ef52ca62c761fa6968fc68e4d6dc898124` is preserved
read-only at `.cache/large/coordinator-blocker-entry-8029b72/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-kernel-hid-boundaries-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/filesystem-identity-parent-705-operation-20261029-r18/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,finalization.json,returned-hashes.json,measured-joins.json}`.
The five owned files are pinned to git `cca1509`; with the `docs/PORTING.md` row and
the coordination addendum, all seven changed files follow `8d087cd` directly, and the
five owned files are unchanged from the review's predecessor `28e7048` to `8d087cd`.
The working-tree bootstrap observer and its test differ (uncommitted later work) and
are not read.

Measured, two original attempts on xsim-native with owned fir5p, frozen snapshot
8f06def6 and server71be144d. In each run server event178 copies out the selected
helper704 into original launchd_sim with return0: run1 Linux80/birth4456998/guest22
in pid:[4026534158], run2 Linux81/birth4516606/guest22 in pid:[4026534159]. These are
independent lifetimes, not joined through guest22. Event181 sends804 and helper
event41 receives804 with transport0; in server, parent and helper bodies the status
word reads unsigned49305 (0xc099) and the PID word signed-1. Separately, original
helper stdout prints `launch_sim_spawn result=153 actual_child_pid=-1`, and the
commands exit78 after45.346993/66.266107 s. Run2 also records18 authenticated
original dispatch callbacks and wait4 request53/return53 on parent thread161/birth
4524117 before the804 send.

Limits. Wire49305 and API153 are reported separately: no decoding into a named error,
conversion mechanism, producing branch, backend or regression is established, no public
API return register is sampled, and PID-1 may be the helper's initialized output. Both
complete helper traces contain42 events with no705 entry, and both server traces188
events with no705 or805, so the parent operation after705, the805 reply, caller
completion, a fresh returned child and lsd stay unmeasured. The dispatch callbacks are
generic selection, not an identified704 or705 handler; the wait4 status pointee is
unsampled, and server-logged Linux166/guest53 has no independent birth sample, mapped
image or completed exec, so it is not a returned spawn child. Callback times exclude
trap, scheduling, resume and parent costs; no performance or timeout cause follows.
Corrected r17 (`28e7048`: run1 guest48, run2 guest47, body0/transport0, then705
copyout0) stays the farther witness and is neither replaced nor combined with these
lifetimes; r12/r13/r14 witnesses and r16/r17 limits stay historical.

Qualification and hashes. Qualified1b and qualified2b each pass exact30 tests (zero
failures/errors/skips) before their own attempt, on distinct pinned source revisions,
and each matches its own manifest; their stream hashes verify. The focused fixture
receive-buffer ABI failure, the missing sampler-sha qualification, and qualified2's
passing streams without a valid receipt are retained, as are controller attempts1/2,
which exit2 before any original launch. The coordinator's normal staged hook ran26 tests (exit0,
27.126 s; `Ran 26 tests in 16.446s`, OK) and committed `cca1509`; its stderr also
carries one synthetic command-receipt line printed by a test. That is a separate scope
from exact30/30, the historical staged19 and pre-attach29/29. Full discovery exits124
after1200.121314 s with one unidentified failure marker, no final summary and no named
traceback; its receipt equals the finalization record and its stream hashes verify.
It is incomplete, whole-suite green is unproved, and no cause, ownership or regression
is assigned. The review hashmap, returned hashes and finalization equal git
`cca1509`; `returned.patch` (f401ce6d) equals the git diff `28e7048..cca1509` of the
five owned files; the six review input evidence hashes, the porting row and the
addendum (as the committed coordination section) verify; both stopped restorations
and five disk floors per run pass, and outer controllers exit0 after
414.433839/529.203952 s, separate from the helper's exit78. Receipt joins are in
`.cache/evidence/coordinator-blocker-kernel-hid-boundaries-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The progress note's `Blocker:` line is
unchanged; only its Evidence and Next lines move. Wire49305/API153 at704 is an earlier
stop inside the same held spawn-and-705 scope that r17 passed farther: no producer,
decoding or failing operation is joined, so under the held-ENOENT precedent no
distinct new obstacle counts, and no regression is inferred from distinct sources and
an unexplained status. Nothing passes705, so nothing clears. Next reproduce a
successful spawn704 after wire49305/API153 by measuring that request's first
dependency, then observe the original parent after705 and authenticate each fresh
returned child through exec.

## HID auxiliary lower parent lookup and backboardd loader return r11, 2026-10-29

Second result in the same reconciliation from metrics `8029b72` (scope, exclusions
and entry HTML in the previous section).

Evidence: `.cache/evidence/display-backboardd-hid-initialization-20261029-r11/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json,artifacts.json,registrar-measurement.json,registrar2-measurement.json,initialization-measurement.json}`.
The six owned files are pinned to git `3cc307a`; with the `docs/PORTING.md` row and
the coordination addendum, all eight changed files follow `cca1509` directly, and the
six owned files are unchanged from the review base `cc6ed6c` to `cca1509`. The
working-tree versions of five owned source and test files differ (uncommitted later
work) and are not read.

Measured, two original parent loads on xsim-display-aux; the third allowance is
unused. In both, original liblaunch_sim fc04f193 launch_sim_find_endpoint executes
call0xca5/return0xcaa around the lower bootstrap_look_up, resolved to executed Darling
liblaunch b5cc4b46 at symbol file offset11472, with static symbol and live bytes in
agreement. Call, entry and return share the thread and keep caller RSP (entry RSP is
eight lower); the arguments are bootstrap port1799, the generated parent launchd_sim
service name and a stack output cell initially0; ABI EAX returns0 and the cell holds
port4611 (attempt1) and2819 (attempt2). Mapped Darling seteuid98906c79 again returns0
for argument1000, with getters1000/0 and verify_identity1. Parents11106/12507 each
execute original LC_MAIN0x10000ffc3 (8ec3fd55) with mapped-byte proof. Attempt1's60
during-registration and114 later censuses find no backboardd; attempt2's59/114
authenticate original backboardd13382/birth4576956 in pid:[4026534025] (f4e3c56c,
inode759517). Its own initialization observer arms LC_MAIN0x10000d802, which has no
hit. At attach and at final SIGINT authenticated host dyld d4d4ccae has PC at file
offset960331 after Linux pread64 (orig_rax17) returning RAX256 on fd4/count256, with
different buffers.

Limits. The lower lookup names the parent launchd_sim service, not
com.apple.CoreSimulator.host.bootstrap_port; it is not the enclosing endpoint-find
result, which has no observed caller return before actual SIGALRM. The next static
launch_mig_bridge_look_up entry, return and consumer are unmeasured, and no backend is
diagnosed. Registrar wrapper exit1 (126.028712/123.532672 s) is our command status;
errno22 is read after a getter. Later syscall60/status0 stops are worker exits, not
parent process exit. The backboardd attach is late and cannot exclude earlier main
execution, so the missing hit proves neither that main never ran nor startup. The two
host-dyld observations are loader-return snapshots, not a timed read pair, latency, a
stuck read or a failed backend; fd4's backing file, the read offset and an
authenticated caller chain are missing, and the incomplete unwind is not caller proof.
No executed Apple initialization routine, backboardd main or startup, frame, Qt/Indigo
input, HID delivery or acceptance follows. Both controllers exit1 for bounded missing
startup; unregister1/unload0, forced survivor cleanup, GDB namespace and unwind limits
and zombies are retained. Independent after-attempt1 and final idle receipts keep
server6816/birth3894010 and host6831/birth3894019, ten installed hashes, provider
descriptor6477baad, frozen input/power, inhibitor, alias and read-only mounts, with no
original mappings, tracers or frame/input sockets; idle original_launches0 describes
only its own subdirectory, and no clean shutdown or restored historical2545/2560
lifetime is claimed. The DMG digest e27aaecf is inherited, not recomputed; fresh
initial and final executed-image hashes agree. R10's parent, credential and mapping
witnesses and r8's register0 and both message702 copyout-entry witnesses keep their
scope: all158 r8-preserved hashes rehash unchanged, so no regression is inferred.

Qualification and hashes. Suite-v1 qualification1 passes strict30 tests over16 exact
frozen inputs (zero failures/errors/skips, 44.274748 s) before both parent loads,
with verified stream hashes; attempt2 reuses the receipt without relaxation. Failed
pretests1/2, the passing pretest3, the replay-preparation refusal before any launch
and two missing-path static-analysis failures stay visible and authorize nothing. The
coordinator's normal staged hook ran30 tests (exit0, 45.102 s; `Ran 30 tests in
35.552s`, OK) and committed `3cc307a`, a separate scope from strict30/16, r10's
strict28/16, r9's two strict27 and r8's strict26. No full discovery ran. The review
hashmap and returned hashes equal git `3cc307a`; `owned.patch` (f069e237) equals the
git diff `cc6ed6c..3cc307a` of the six owned files; all550 evidence and29 large
artifacts, the three review outputs and the staged-hook streams verify; the per-attempt
registrar and initialization measurements carry the joined values above; the porting
row and the addendum (as the committed coordination section) are committed. Receipt
joins are in
`.cache/evidence/coordinator-blocker-kernel-hid-boundaries-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The lower lookup's ABI0 return is progress
inside the held, never-counted parent-continuation scope within the host endpoint
registration class cleared October13 (`af1d8a0`), so it clears nothing; the enclosing
endpoint-find return is still absent. The backboardd loader snapshots and the missing
main hit are bounded observations with no measured failing original operation or
backend, so no distinct new obstacle counts, and a mapping plus a loader return is not
startup, so nothing about backboardd startup clears. The new Status wording narrows
the same held scope. Next identify the image, file and caller that backboardd's
observed loader pread serves before an observed original main, then continue
initialization within unchanged bounds; the enclosing bridge lookup stays an
independent open boundary, and production Qt/Indigo input follows only after startup
is proved.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one
new and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both
bv1p receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist.

## Auxiliary post-defaultManager directory-contents return r15, 2026-10-29

Offline reconciliation from metrics `d948f92` integrates two committed results in
commit order: auxiliary r15 `c2e754a`, then display r12 `9ebeb0b` (next section). This
fixed scope ends at `9ebeb0b`, committed 2026-10-29; kernel r18 `cca1509` and HID
auxiliary r11 `3cc307a`, integrated at `d948f92`, stay those owners' latest scopes,
and any result committed after `9ebeb0b` (the full-suite classification `9c2a461`,
committed during this refresh, included) and uncommitted working-tree source are
outside this reconciliation. The entry HTML SHA-256
`1d750f1bdb05b54acb8ab58ad19baeaf7dade5c91044500f761cd88e2a9d640b` is preserved
read-only at `.cache/large/coordinator-blocker-entry-d948f92/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-aux-display-lifecycle-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation, with no original run or gate change. The
distinct-runtime-obstacle rule and the setup precedents are applied to each result
independently.

Evidence:
`.cache/evidence/native-post-default-manager-20261029-r15/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-final-integration.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,measured-joins.json,qualified1.json,historical-limitations.json,immediate-stream-verification.json,unreadable-output-retrieval.json}`.
The progress note is pinned to git `c2e754a`; with the `docs/PORTING.md` row and the
coordination addendum, all three changed files follow `8029b72` directly, and the note
is unchanged from the review base `e6b13f6` to `8029b72`. The four unchanged
allowlisted source and test files equal git `e6b13f6` and `c2e754a`; the working-tree
observer and its test differ (uncommitted later work) and are not read.

Measured, exactly three original attempts on xsim-native-aux (va1p, provider 65425a4d,
server b8940fae, DMG e27aaecf, lsd c80519c2, launchd_sim 8ec3fd55), with no fourth
replay. Attempt1's parent93/birth4546914 has no entry event and attempt2's
parent62/birth4562990 executes program entry and activation call/return; both miss
lsd. Attempt3's parent62/birth4581994 executes those events and original
lsd144/birth4598839 attaches. Send24 carries the complete292-byte com.apple.lsd
request (local port4867); separate receive26 (options117457422, send0, receive16384,
port4867) returns0 with a 4284-byte message holding the167-byte system path at
offset384 of its16384-byte buffer, both transport results0 and service status
undecoded. This completes a fresh r15 exchange, not r14's pending invocation. The
system-path, URL, directory-creation (AL1), outer systemContainerURL, path and
fileExistsAtPath: (AL1) returns join, then defaultManager0x1700c7/cd
returns140655228634000 and five new caller/return pairs execute: retain0x1700d0/d5
(same manager), shared-defaults0x1700dc/e1 (140656570810688),
databaseContainerDirectoryURL0x1700ee/f4 (140656839249552), array0x17010d/113
(124146665637304) and
contentsOfDirectoryAtURL:includingPropertiesForKeys:options:error:0x170143/149, which
returns RAX0 with the manager, database URL, array, options0 and a nonnull error-out
address140737486257192 in its argument registers. All14 caller pairs share owner,
process/thread lifetime and stack restoration, and the five new saved return PCs
match. The final debugger result has149 events (59 transport entries,58 returns,32
original-site events) and equals raw `volume.stdout` (SHA-256 46dc1d65).

Limits. Null contents alone diagnoses neither an NSError nor a filesystem or backend
failure: the error-out pointee is uncaptured. The later defaults branch and
userContainerURL stay unobserved; caller/return events are executions, not
independently sampled method-body entries, and the thirty-six recorded site
validations include unexecuted later sites. The inherited URL initializer's saved
owner PC is call+5, one byte short of the six-byte instruction0xc0feb/return0xc0ff1;
the failed strict assertion is preserved, independent instruction-length, owner,
lifetime and stack joins pass, and no universal saved-return-PC equality is claimed.
Final pending59 (options3/send44/receive128/port1539) has null outer and original
owners and stays causally unassigned; earlier nonzero transport15 and all raw failures
stay. The event parser KeyError (kind versus stage) and an incorrect first URL-return
prefix assertion are retained analysis failures. Helpers exit1
(121.937/121.246/121.379 s) and controllers exit0 (478.712/148.076/326.802 s);
transaction completion is not original-operation success. The interim state-after1
precedes stop completion and independent-after3 overlaps the stop wrapper, so no
atomic or full-owner equality is claimed; final stopped receipts are
exited/Runningfalse/137 three times. Historical r11 unreadable/unrevalidated outputs,
r12 cleanup and r13 candidate-start stdout discrepancies, r13's interrupted
full1936-output rescan and r14's qualification and review rehash limits persist in
`historical-limitations.json`.

Qualification and hashes. Fresh suite-v1 qualified1 passes155 tests (zero
failures/errors/skips, receipt84.143 s, launcher84.246 s) over16 exact inputs on the
frozen596-file source2 (manifest35b1b319) before attachment; all three launches name
that receipt, and the review rehashes all16 inputs and596 frozen files. The
coordinator's staged hook that committed `c2e754a` (exit0, 1.056 s) was
documentation-only and ran no tests: a separate scope from the fresh155, the normal
staged94 and the retained155 preparation. No full discovery ran. The review hashmap,
the four unchanged references and the returned and final-verification hashes equal
git; the report, returned-hash file and three review artifacts verify; 97 measured
checks, twelve caller-site checks and three byte exports (request, full buffer,
message) verify; all138 accessible immediate and validation streams rehash to their
recorded values and the two read-only retrievals of host-unreadable load-144-2 outputs
match their sizes and hashes, while the original host paths stay unreadable and the
empty stop marker stays unparsed; no recursive output, DATA or mutable-prefix rehash
is claimed. Nine launch-floor guards and checked same-birth detach (nine tasks,
TracerPid0) pass; registration completion is explicitly refused. Receipt joins are in
`.cache/evidence/coordinator-blocker-aux-display-lifecycle-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The progress note's new `Blocker:` line
names the null directory-contents return, but no failing operation, producer or
backend is joined (error-out pointee, NSError and backend unmeasured), so under the
held-ENOENT precedent no distinct runtime obstacle counts; it narrows the held
userContainerURL scope. R14's pending receive was an unfinished capture that was never
counted, so completing it clears nothing, and userContainerURL is still unmeasured, so
nothing clears. The inherited owner-PC mismatch is a metadata limit with independent
caller proof, not an obstacle. Next authenticate the caller/return after the null
directory-contents result toward the defaults branch and userContainerURL within
unchanged bounds, keeping pending59 unassigned.

## Display installation job constructor and service insertion r12, 2026-10-29

Second result in the same reconciliation from metrics `d948f92` (scope, exclusions and
entry HTML in the previous section).

Evidence:
`.cache/evidence/display-installation-lifecycle-20261029-r12/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-final-integration.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json,lifecycle-join.json,raw-lifecycle-result.json,qualification.json,full-suite-summary.json,full-suite.stderr}`.
The seven owned files are pinned to git `9ebeb0b`; with the `docs/PORTING.md` row and
the coordination addendum, all nine changed files follow `d948f92` directly (which
changes only metrics files). The lifecycle observer and its test are new; the other
five owned files are unchanged from the review base `f89457c` to `d948f92`. The
working-tree lifecycle observer, its test and the host-endpoint staging tool and test
differ (uncommitted later work) and are not read.

Measured, three host runs on xsim-display with one original parent. Run1 and run2 each
pass120 frozen qualification tests but stop on preparation errors (a Python module
path and a misplaced Docker environment option) before any original launch and restore
accepted. Run3 passes121 and launches one authenticated original parent. Original
launchd_sim20291/birth4521076, on thread20318/birth4525459 for all three events,
parses the selected com.apple.mobile.installd label, returns nonnull constructor
140493329586688 with error-out0, then inserts service140493328531936 into table domain
136390687943168, whose bucket136390687943896 holds the inserted pointer; the service
record's owner at +0x60 equals the constructor. Eleven joins in `lifecycle-join.json`
pass and three mapped-instruction validations match original launchd_sim 8ec3fd55 file
bytes; raw gdb stdout (53841d99) equals the copied result. Original plist6374160c and
installd44d3f25b are read unchanged; the generated job is an owned launch adapter that
preserves the original label, MachServices, mobile user/group, disk-image LaunchEvent
and transaction/pressure policies and adapts only the executable root,
RootedSimulatorPath and existing owned environment. Candidate snapshot202ba975 and
accepted0fe34c85 are unchanged; no provider build or semantic change.

Limits. This is constructor and table-publication evidence only. The current namespace
is0 and root136390704660992 differs from the insertion domain, so no user/system
namespace label and no relation to r11's lookup domain is inferred. The controller
deliberately raises after constructor return (or its60-second bound), before host
registration and the LS helper; parent launchctl load completion is not installd
job-import completion, and the observer's process_exit0 follows cleanup SIGTERM, not a
natural original exit. Completed import, original installd birth/image, activation,
check-in and service removal stay unmeasured, no LS lookup repeats, and r11's empty
bucket/error3 stays the last measured installation lookup failure, with integer3
undecoded and caller/ABI, partial-wire, Mach transfer, translation, byref,
mapdb/FULLPATH and GUI limits retained. Automatic and independent restoration pass
accepted supervisor20460/birth4526514 and server20469/birth4526549, ten providers/687
assets and retained bridge3620498/birth3907814; three managed service-removal errors,
cleanup_deadline_missed:true despite eventual ECHILD, broader
observation_qualified:false and backend retention limits remain.

Qualification and hashes. Final frozen qualification passes121 tests (zero
failures/errors/skips, 68.281 s) over40 used inputs on source3 before the original
parent; three598-file manifests match and all598 source3 files rehash. Run1/run2's
120/120, focused14/13/8, the failed observer, import and stale-manifest preparations
and two interrupted source freezes stay distinct, as do the predecessor117 and normal
staged121. The coordinator's normal staged hook ran125 tests (exit0, 112.957 s; `Ran
125 tests in 98.987s`, OK) and committed `9ebeb0b`, a separate scope from the
frozen121. The review hashmap equals git `9ebeb0b`; `returned-hashes.json` carries
twenty entries (seven owned, thirteen evidence), all equal to the review, while the
review records `returned_hashes_match`21, a retained discrepancy that is not
reconciled here. The thirteen review evidence hashes, both qualification streams, the
raw gdb stdout and the staged-hook streams verify; the porting row and the addendum
(as the committed coordination section) are committed. Receipt joins are in
`.cache/evidence/coordinator-blocker-aux-display-lifecycle-20261029-r1/verify-receipts.json`.

Full suite. The retained shared-checkout full discovery exits1: `Ran 1684 tests in
2164.014s`, `FAILED (failures=44, skipped=16)`, with forty-four named failures and no
errors. No failing name is in the allowlisted test modules, but source outside the
allowlist establishes neither unrelatedness nor a baseline; within this scope the
classification is a separate, pending read-only scope, and no rerun, regression, cause
or whole-suite green is claimed. The full run began before the final Docker guard
correction, which the final frozen121 covers independently. The earlier baseline
classification and r18's incomplete1200-second discovery keep their own scopes.

Count decision: zero new and zero cleared. The progress note's `Blocker:` line is
unchanged; only its Evidence and Next lines move. R11's no-count rested on the
October26 launch-omission precedent; r12 stages the job through an owned adapter that
keeps the original policy, and under the staging-repair precedent ([HID
r3](#hid-auxiliary-runtime-alias-r3-2026-10-29)) repairing an uncounted setup omission
clears nothing. Constructor and insertion are progress, but the controller stops
before import, activation and the LS lookup, so r11's lookup failure is neither
repeated nor passed and stays held, and the enumeration/seeding failure and counted
`80ebb11` FULLPATH stay open. The authored early stop is our controller's ordering,
not an original failure, so no distinct obstacle counts. Next remove that stop
narrowly, keep the genuine host-registration prerequisite, and measure completed
import and original installd activation, check-in and removal with fresh table
ownership before repeating lsd's lookup.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist.

## HID auxiliary missing backboardd candidate and qualified loader hooks r12, 2026-10-29

Offline reconciliation from metrics `aeb7208` integrates one committed owner result,
HID auxiliary r12 `e479d59`, with two dated read-only audits committed before it,
`9c2a461` (full-suite classification) and `b5117ba` (CADisplay host fixture status
contract), as qualification context only. This fixed owner scope ends at `e479d59`,
committed 2026-10-29; kernel r18 `cca1509` (integrated at `d948f92`), auxiliary r15
`c2e754a` and display r12 `9ebeb0b` (integrated at `aeb7208`) stay those owners'
latest scopes, and owner results committed after `e479d59` (kernel `148c815` and
auxiliary `a3a51fb`, committed during this refresh) and uncommitted working-tree
source are outside this reconciliation. The entry HTML SHA-256
`544dbf2ab3ecda0e064987be73b5b9ec03ead9c7abdd542efb4fcbd7d5050fb5` is preserved
read-only at `.cache/large/coordinator-blocker-entry-aeb7208/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-hid-candidate-audits-20261029-r1/entry-receipt.json`.
It differs from the returned HTML `1931f3ed` of the previous refresh only by the root
correction record
(`.cache/evidence/coordinator-metrics-integrations-20261029/aux-display-lifecycle.json`
and
`.cache/evidence/display-installation-lifecycle-20261029-r12/coordinator-returned-hash-count-correction.json`),
which states that display r12's returned manifest holds twenty entries where the
review wording says twenty-one; the original review is preserved unchanged. This is an
offline evidence reconciliation, with no original run or gate change.

Evidence: `.cache/evidence/display-backboardd-hid-loader-identity-20261029-r12/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-final-integration.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json,finalization.json,artifacts.json,measurement-summary.json,qualification1.json,qualified-snapshot.json,full-suite.json,r8-preserved.json}`.
The six owned files are pinned to git `e479d59`; with the `docs/PORTING.md` row and
the coordination addendum, all eight changed files follow `b5117ba` directly, and the
six owned files are unchanged from the review base `3cc307a` to `b5117ba`. The
working-tree `tools/verify_display_backboardd_hid.py` differs (uncommitted later work)
and is not read.

Measured, exactly three original attempts on xsim-display-aux, with no fourth. A
pre-launch watcher polls for backboardd every10 ms before each original parent starts
and finds none; the during-registration and later raw censuses (58/114, 59/114,
58/114) hold no matching backboardd argv, all early stdout files are empty, no
original initialization observer attaches and none of the new loader hooks runs on an
original. Attempts2/3 authenticate original launchd_sim parents15391/16763 executing
LC_MAIN 0x10000ffc3 (8ec3fd55, live bytes); their later syscall60/status0 stops are
worker threads16446/17878, not whole-parent exits. Attempt1's parent14021/birth4652912
arms main without a hit and, at final controller SIGINT, sits in original dyld_sim
45e2b52a at file offset213068 with orig_rax-1/RAX28; its numerical RDI is not proved
to be a descriptor, and no operation or backend is assigned. In all three, original
liblaunch_sim's lower parent-service bootstrap_look_up keeps same-thread call, entry
and return, caller RSP and output-cell joins against resolved Darling liblaunch and
returns ABI0 with ports3075, 3331 and2307; it names the generated parent launchd
service, not the host bootstrap endpoint, and the enclosing endpoint-find return stays
absent before actual SIGALRM (registrar wrappers exit1 in123.261/124.704/122.686 s).

Limits. A missing candidate under10 ms mapping polls proves neither that backboardd
never ran nor that main never executed; it is an absent observation, not an incomplete
identity of a failing operation. R11's authenticated backboardd13382/birth4576956 and
host dyld d4d4ccae at file offset960331 after pread64 return256 (fd4/count256, attach
and final SIGINT) stay the farther witness; its descriptor file, read offset, caller
chain, original main, initialization and startup remain unjoined, its late attach
still cannot exclude earlier main, and r12's absence proves no regression. The new
hardware-breakpoint hooks at the pinned host-dyld syscall and return (file
offsets960329/960331) with a bounded caller-return breakpoint pass only synthetic
controls (four read/return/caller pairs out of six reads, RT/trap handlers, terminal
SIGSEGV); they trace neither all syscalls nor all loader reads. Controllers exit1 for
missing startup (420.878/398.550/401.948 s outer), with alarm120, wrapper130,
registration160, post-registrar240 and watcher410 bounds unchanged; attempt1's watcher
expires and attempts2/3 end on controller cleanup. The bytecode-compilation permission
failure and two optional static pathname-read failures are preparation only.
Unregister1/unload0, birth-checked forced survivors15164/16461, background exits
(including attempt3's parent observer254) and zombies are retained. Independent
before, after1, after2 and final idle receipts keep server6816/birth3894010 and
host6831/birth3894019, ten provider hashes, power/inhibitor/frozen inputs, alias and
read-only mounts, with no original mappings, tracers or frame/input sockets; idle
original_launches0 describes only its own subdirectory, and neither clean shutdown nor
the historical2545/2560 lifetimes are restored. Initial and final executed-image
hashes agree, but backboardd's disk hash is not r12 execution; the DMG digest e27aaecf
is inherited. No frame, Qt/Indigo input, HID delivery or acceptance follows.

Qualification and hashes. Suite-v1 qualification1 passes strict32 tests over16 exact
frozen inputs (zero failures/errors/skips, 48.065 s) before all three launches; its
read-only snapshot.json (c4b35aac) and all sixteen payloads are hash-equal, and the
current inputs still match. Pretest1 passes7. The coordinator's staged hook that
committed `e479d59` ran32 tests (exit0, 54.174 s; `Ran 32 tests in 35.982s`, OK), a
separate scope from strict32/16, as are r11's strict30/16 and normal staged30, r10's
strict28/16, r9's two strict27 and r8's strict26. Full discovery times out after
300.006 s with no exit code: incomplete and separate, with no green or regression
claim, and it is not combined with any staged or strict result. The review hashmap,
returned hashes, finalization and coordinator integration equal git `e479d59`;
`owned.patch` (ebf1c970) equals the git diff `3cc307a..e479d59` of the six owned
files; all822 manifest artifacts (38 under `/mnt/DATA`) rehash with no mismatch or
unreadable entry; both qualification streams, the staged-hook streams and the
full-discovery streams verify; all158 r8-preserved hashes match; the porting row and
the addendum (as the committed coordination section) are committed. Receipt joins are
in
`.cache/evidence/coordinator-blocker-hid-candidate-audits-20261029-r1/verify-receipts.json`.

Read-only audit context, dated 2026-10-29 and committed before `e479d59`; neither
changes a count. The [suite
classification](../../.cache/evidence/coordinator-display-r12-suite-classification-20261029/report.md)
(`9c2a461`) keeps display r12's discovery red (exit1, 1684 tests, 44 failure entries
including subtests, 16 skips, 2164.014 s) and finds all44 entries and assertion
conditions recurring in an earlier completed host run (exit1, 1504 tests, 44 failures,
2 skips, 1764.304 s) on matching relevant retained test and shared fixture-helper
bytes. That is bounded existing-failure evidence: complete executed-input and
environment equivalence, exclusion of an additional r12 contribution and a green suite
stay unproved, and no directly demonstrated r12-caused regression follows. The older
baseline (`44acdea` plus two explicit overrides, 1160 tests, four failures) is a
different population and route; subtracting four from44 proves nothing. The [fixture
status-contract
audit](../../.cache/evidence/coordinator-host-fixture-status-contract-20261029/report.md)
(`b5117ba`) demonstrates one CADisplay host-prefix caller mismatch: a nonempty host
`env` prefix is treated as container selection, expecting139, while the retained
fixture returns -11. The shared helper's `signal_status()` already gives the correct
host expectation, so no helper change or blanket normalization follows; the narrow
test-only repair is queued for an owner, and the current uncommitted working-tree
edits to the two named test files are neither audited nor read. Report,
classification, fix brief and amendment hashes match their coordinator receipts.

Count decision: zero new and zero cleared. The progress note's `Blocker:` line is
unchanged; only its Evidence and Next lines move. The missing backboardd candidate,
initialization attachment and loader-hook execution are absent observations inside the
held, never-counted parent-continuation and backboardd-startup scope within the host
endpoint registration class cleared October13 (`af1d8a0`), with no measured failing
original operation or backend, so under the held-ENOENT precedent no distinct obstacle
counts; attempt1's dyld_sim stop is our controller's SIGINT bound. Nothing passes
r11's loader frontier or the enclosing endpoint-find return, so nothing clears, and
the repeated parent main and lower lookup ABI0 restate r10/r11 witnesses. The audits
are test contract and provenance evidence, not original-process obstacles, so they
change no count. Next re-establish an authenticated backboardd lifetime from the
parent's bounded continuation, then join the qualified loader descriptor and caller
hooks to original main and startup; the registrar's enclosing endpoint-find return
stays an independent open boundary.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16, and every prior hold. Saved provider stops and the GLM
small-task restriction until2026-11-02T10:00Z persist.

## Kernel successful original704 spawns and 705 consumption r19, 2026-10-29

Offline reconciliation from metrics `839ec55` integrates three committed owner results
in commit order: kernel r19 `148c815`, then auxiliary r16 `a3a51fb` and display r13
`5f0fdbe` (next two sections). This fixed owner scope ends at `5f0fdbe`, committed
2026-10-29; HID r12 `e479d59` and the dated audits `9c2a461` and `b5117ba` (integrated
at `839ec55`) stay HID's latest integrated scope and qualification context. The user
routing correction `a9630b1` (Claude Opus at normal speed, `fastMode:false`; the
earlier fast-mode refresh dispatch was a coordinator error) is dated context, with no
count. Owner results committed after `5f0fdbe` (HID r13 `7899ecb`, kernel r20
`7a20ab7` and auxiliary r17 `3b95147`, committed during this refresh), returned but
uncommitted owner work and uncommitted working-tree source are outside this
reconciliation. The entry HTML SHA-256
`f99034232c8723c4a696d77530e8df32545d740ac2fa378667e43cd292415e07` equals the cached
HTML recorded by `839ec55`; it is preserved read-only at
`.cache/large/coordinator-blocker-entry-839ec55/entry.html` (created with
`O_CREAT|O_EXCL`, then mode0444, by the interrupted fast-mode attempt, receipt
`.cache/evidence/coordinator-blocker-kernel-aux-import-20261029-r1/entry-receipt.json`).
This normal-speed resumption verified and kept that entry and the interrupted
attempt's `verify-receipts.json` unchanged, without recreating either; its own outputs
are under
`.cache/evidence/coordinator-blocker-kernel-aux-import-20261029-r1/normal-resume/`.
This is an offline evidence reconciliation, with no original run or gate change. The
distinct-runtime-obstacle rule and the setup precedents are applied to each result
independently.

Evidence: `.cache/evidence/filesystem-identity-spawn704-result-producer-20261029-r19/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,finalization.json,measured-summary.json,returned-hashes.json,returned.patch,restoration.json,source-provenance.json,historical-references.json}`.
The observer, its test and the progress note are pinned to git `148c815`; with the
`docs/PORTING.md` row and the coordination addendum, all five changed files follow
`aeb7208` directly (which changes only metrics files), and the three owned files are
unchanged from the review base `cca1509` to `aeb7208`. `returned.patch` equals the git
diff of those three files. The working-tree observer, test and note differ
(uncommitted later work) and are not read.

Measured, exactly three original attempts on xsim-native (replay ceiling3/3 closed).
Original launchd_sim parents79/birth4650115, 80/birth4700927 and80/birth4743633, in
distinct namespaces, consume the helper's spawn704 request whose out-of-line payload
bytes equal the helper's; server copyout returns0. In each, the first indirect
dependency at0x100027089 (authenticated target0x100020af7) returns0, creation returns
nonnull with output0 and start returns0; the prepared nonzero and null branch hooks
are not hit. The704 handler returns EAX-305 with a temporary36-byte reply header,
distinct from the later40-byte804 body0 the helper receives with transport0 and
PIDs45, 46 and46. Runs2/3 also authenticate the deferred sender (0x10003f7aa,
caller0x10002301b) returning0 with the same parent's saved reply name; run1 has no
sender hook. The authored helper's call into original liblaunch_sim launch_sim_spawn
returns EAX0 and its PID output changes from initialized-1 to45/46/ 46, agreeing with
stdout and the wire body. Independent samples join returned guest45 to
Linux157/birth4654962, guest46 to Linux158/birth4705290 and the separate guest46 to
Linux158/birth4748413 with original launchctl backing (def78b10) and matching32-byte
mapped samples; runs1/3 also sample original xpcproxy_sim. Each parent later consumes
705; no805 reply or helper launch_sim_waitpid return is captured. Helper commands exit
1 after125.616/125.999/126.573 s and outer controllers exit0 after452.713/399.100/
459.578 s; these statuses are not interchangeable.

Limits. R18's wire49305/printed-API153 branch is not reproduced: its producer,
conversion and cause stay unmeasured, and the unhit branch hooks and synthetic153
fixtures do not measure it. No error-name, backend repair, causal regression or
observer-overhead conclusion follows. The returned-child samples are sampled mapping
authentications, not exec interception, whole-mapping hashes, main entry or an lsd
birth. Pointer-argument meanings are unassigned, and only run3 samples the seventh
stack argument. Corrected r17 (run1 guest48, run2 guest47) stays an independent705
witness relative to r18. Fifteen per-launch disk-floor checks pass; every attempt
restores providers and accounts with independent stopped-archive readbacks, and the
inherited timestamp limits are unchanged.

Qualification and hashes. Exact qualifications qualified1b, qualified2 and qualified3
each pass30 tests (zero failures/errors/skips, exit0) over thirteen hash-matched
inputs on three distinct source revisions before their own attachment; only qualified3
covers the returned bytes. The first six-test fixture run fails four checks on
overlapping synthetic slots; corrected offline2 and extended offline3 pass six each,
and qualification1 is terminated before any original launch (exit-15, 19.654 s). These
pre-attach30x3 results are separate from the coordinator's normal staged hook that
committed `148c815` (exit0, 48.046 s; `Ran 26 tests in 35.935s`, OK), and both are
separate from r18's normal staged26, the historical30/30 and r18's incomplete 1200.121
s discovery (exit124, one unidentified failure marker); no broad discovery reran and
whole-suite green stays unproved. The review hashmap, returned hashes and finalization
equal git `148c815`; all three runs' recorded receipt streams (234) rehash with no
mismatch. Receipt joins are in
`.cache/evidence/coordinator-blocker-kernel-aux-import-20261029-r1/verify-receipts.json`
and its normal-resume re-run.

Count decision: zero new and zero cleared. The progress note's `Blocker:` line is
unchanged; only its Evidence and Next lines move. Successful spawn704 replies and705
consumption reproduce r17's frontier on three new lifetimes; the missing805 reply,
helper wait return and lsd birth are the same held obstacle, not a distinct one, and
no measured run passes it, so nothing clears. R18's unreproduced49305/API153 branch
was never counted and stays a separate unresolved question, not a clear or regression.
Next measure the original parent's operation after consuming705 and its missing805
reply, preserving r18's branch separately.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Auxiliary unexecuted post-null caller and owner-PC qualification r16, 2026-10-29

Second result in the same reconciliation from metrics `839ec55` (scope, exclusions,
routing context and entry HTML in the kernel r19 section above).

Evidence: `.cache/evidence/native-post-directory-null-20261029-r16/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-owned-hashes.json,qualified3.json,source3-manifest.json,historical-limitations.json,predecessor-pins.json,attempts-summary.json,immediate-stream-verification.json}`.
The observer, its test and the progress note are pinned to git `a3a51fb`; with the
`docs/PORTING.md` row and the coordination addendum, all five changed files follow
`148c815` directly, and the owned files are unchanged from the review base `c2e754a`
to `148c815`. The two unchanged allowlisted volume-attribute files equal git. The
note's `Blocker:`, Evidence and Next lines are unchanged (Evidence still names r15).
The working-tree observer, its test, the volume-attribute runner and test, and the
note differ (uncommitted later work) and are not read.

Measured, exactly three original attempts on xsim-native-aux (va1p, provider 65425a4d,
server b8940fae, lsd c80519c2, launchd_sim 8ec3fd55), with no fourth. Attempt1's
original launchd_sim68/birth4714438 executes program entry and activation call/return;
a late lsd candidate157/birth4739143 yields zero events and one main-image validation,
with no original lsd instruction execution or new URL return, and its same-birth
detach check passes. Attempts2/3 (parents62/birth4754120 and 62/birth4791615) execute
the same parent events and miss lsd attachment. Helpers exit1
after121.570/122.089/120.883 s; controllers exit0 after408.256/367.577/173.116 s,
which is transaction completion, not original-operation success. All three stop
exited/137 after independent comparisons.

Owner-PC correction and limits. The observer now records the inherited URL initializer
owner as `owner_begin(r,6)`, matching authenticated indirect bytes ff15ef201b00
at0xc0feb and return0xc0ff1, and adds the direct retain caller pair at
CoreServices0x17014c/0x170151 after the null return. Both are offline-validated
against original bytes and qualified on the signal/trap/fault fixture, but the new
pair never executes on an original. The correction does not retroactively repair r15:
its failed strict owner-PC assertion and independent six-byte caller-return, lifetime
and stack proof stay preserved. R15's null contentsOfDirectoryAtURL return stays the
measured frontier; pending59 stays unassigned, and the NSError output, backend cause,
defaults branch and userContainerURL stay unmeasured. Historical stdout,
unreadable-output, rehash, parser and namespace limits remain by reference.

Qualification and hashes. Three preparation sources are retained: source1 fails three
checks and source2 still fails, and launchers exit2 without success receipts. Fresh
qualified3 passes155 tests (zero failures/errors/skips, exit0, 88.491 s) over sixteen
exact inputs on the frozen596-file source3 (manifest941ed0b4) before every original
attachment. That is separate from the coordinator's normal staged hook that committed
`a3a51fb` (exit0, 78.806 s; `Ran 94 tests in 66.698s`, OK), from r15's fresh155 and
documentation-only hook, and from earlier staged94 scopes; no full discovery ran. The
review hashmap equals git `a3a51fb`; 596 frozen files, sixteen inputs and130 immediate
receipt streams verify with no mismatch, and42 top-level stream receipts rehash.

Count decision: zero new and zero cleared. The `Blocker:` line, Evidence and Next are
unchanged. No original operation after the null return executes, so no distinct
obstacle is measured and nothing passes r15's frontier; the owner-PC correction and
the unexecuted caller pair are qualified preparation. Next authenticate lsd early
enough to reproduce r15's directory-null return and execute its immediate retain
caller/return, keeping pending59, NSError, backend and userContainerURL unmeasured.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Display completed installation import and cleanup unlink r13, 2026-10-29

Third result in the same reconciliation from metrics `839ec55` (scope, exclusions,
routing context and entry HTML in the kernel r19 section above).

Evidence: `.cache/evidence/display-installation-import-activation-20261029-r13/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json,lifecycle-join.json,raw-lifecycle-result.json,qualification.json,source4-manifest.json,receiver-authentication.json,installation-before-lookup.json,independent-final-verification.json,managed-cleanup.json,helper-ownership.json,restoration.json}`.
The six changed owned files are pinned to git `5f0fdbe`; with the `docs/PORTING.md`
row and the coordination addendum, all eight changed files follow `a3a51fb` directly,
the owned files are unchanged from the review base `9ebeb0b` to `a3a51fb`, and the
unchanged allowlisted `tests/test_display_ls_client.py` stays at `9ebeb0b`. The
working-tree lifecycle observer, its test, the host-endpoint staging tool and test,
and the note differ (uncommitted later work) and are not read.

Measured, five host attempts on xsim-display with two original-parent captures and no
third replay. In the final run, original launchd_sim21676/birth4819189 completes the
outer selected-job import beyond constructor and insertion: attachment returns0, the
outer caller receives job140455111093760 with error-out0, and service133778347416320
has owner+0x60 equal to that job, its populated bucket in import domain133778206920704
(root differs, current0). Import thread21706/birth4822553 spans those events, and all
sixteen joins and nine mapped-instruction checks pass. Genuine host registration
succeeds; during a90-second observation no selected spawn attempt, authenticated
original installd birth or image, or check-in is recorded. The controller then
withholds the LS request, and during our explicit cleanup original removal0x2237c
consumes the same job and domain on thread21722/birth4831713 and returns with the
former bucket0.

Limits. Cleanup removal proves table unlink only, not natural shutdown or activation.
Absence within finite0.5 s polling and this bounded composition does not exclude a
transient installd lifetime and is not evidence that a genuine trigger was delivered;
no failing activation dependency or backend is diagnosed. The original plist
(6374160c) keeps MachServices com.apple.mobile.installd and the disk-image LaunchEvent
with no RunAtLoad or KeepAlive, so on-demand service traffic is a candidate trigger,
not a measured one. No lookup repeats, no namespace label or r11 pointer continuity is
inferred, and r11's empty bucket/error3 stays the last lookup failure; caller wire,
Mach transfer, 3-to4099 translation, mapdb/FULLPATH and whole-controller
observation_qualified:false stay limits. Run3's probe named removal was an
objc_release wrapper (0x12e6b) and is invalid lifecycle evidence. Restorations pass;
three managed service-removal errors are retained beside empty observer cleanup errors
and helper ECHILD with no missed deadline.

Qualification and hashes. Run1 stops in qualification, run2 runs123 tests with six
fixture-directory failures (missing cache symlink) and launches no original, run3
qualifies123 but carries the invalid removal label, and run4 is interrupted in
qualification. Final frozen123 (source4, 605 entries, zero failures/errors/skips,
62.142 s) precedes run5's capture; the final focused11 pass and the earlier focused
runs, including a hardware-site failure, are retained separately. That frozen123 is
separate from the coordinator's normal staged hook that committed `5f0fdbe` (exit0,
115.584 s; `Ran 127 tests in 101.638s`, OK) and from the historical staged125 and r12
frozen121. Full discovery is not rerun: display r12's retained red1684/44/16 stays,
and the completed read-only classification `9c2a461` supersedes the report's
pending-classifier wording with bounded recurrence, not causal exclusion or green.
All79 returned hashes and605 frozen entries verify, and the merge receipt equals the
review.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged; only
Evidence and Next move. Completed import and cleanup unlink extend r12's uncounted
staging repair (HID r3 staging-repair precedent), and the missing activation, birth
and check-in are absent observations under a controller that withholds the demand
request, with no failing original operation, so no distinct obstacle counts. The
lookup is neither repeated nor passed, so nothing clears and the counted `80ebb11`
FULLPATH stays open. Next allow the existing original LSd/XPC demand after fresh
admission and ownership checks, then join lookup, actual demand delivery and any
installd spawn, without unconditional startup or synthesized event success.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## HID auxiliary backboardd proxy spawn returns and fixture status correction r13, 2026-10-29

Offline reconciliation from metrics `449be72` integrates four committed owner results
in commit order: HID auxiliary r13 `7899ecb`, then kernel r20 `7a20ab7`, auxiliary r17
`3b95147` and display r14 `ddf0367` (next three sections). This fixed owner scope ends
at `ddf0367`, committed 2026-10-29; the user routing correction `a9630b1` stays dated
context, and later commits `e528112`, `1eab603` and `23e1fe4` (coordination and
auxiliary preservation records committed during this refresh), returned but
uncommitted owner work and uncommitted working-tree source are outside this
reconciliation. The entry HTML SHA-256
`2a6823fd91099efc806b3a2a2ef57af8c3f40156c868e5216a8f0f5082b90cb4` equals the cached
HTML recorded by `449be72`: the previous refresh's returned HTML `0b0ded83` after the
root correction
(`.cache/evidence/coordinator-metrics-integrations-20261029/kernel-aux-import-normal-resume.json`)
removed three trailing spaces from this ledger and refreshed the embedded ledger hash,
with the original returned files preserved. It is preserved read-only at
`.cache/large/coordinator-blocker-entry-449be72/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-four-owner-results-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation at normal speed (`fastMode:false`), with no
original run or gate change. The distinct-runtime-obstacle rule and the setup
precedents are applied to each result independently.

Evidence: `.cache/evidence/display-backboardd-hid-parent-continuation-20261029-r13/{report.md,coordinator-review.json,coordinator-handoff.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,owned.patch,returned-hashes.json,artifacts.json,attempt1-summary.json,attempt1-child-joins.json,attempt2-summary.json,qualification1.json,qualified-snapshot.json,normal-staged.json,normal-check.json,static-boundaries.json,r8-preserved-final.json}`
and `.cache/evidence/cadisplay-fixture-status-20261029-hid-r13/{report.md,red.json,targeted.json,normal-check.json,status-summary.json,artifacts.json}`.
The four changed primary files and the two fixture tests are pinned to git `7899ecb`;
with the `docs/PORTING.md` row and the coordination addendum, all eight changed files
follow the routing correction `a9630b1` directly. The primary files are unchanged from
the review base `e479d59` to `a9630b1`, the backboardd observer and its test stay
unchanged, the read-only `tests/observer_fixture.py` stays `b50f3e2c`, and
`owned.patch` equals the git diff `e479d59..7899ecb` of the primary paths. The
working-tree parent observer and test, backboardd observer and test and verifier
differ (uncommitted later work) and are not read.

Measured, two original attempts on xsim-display-aux (two of three permitted, no
fourth), on the unchanged prefix, overlay, provider composition, server6816 and
host6831. Attempt1's original launchd_sim parent18232/birth4858610 executes
LC_MAIN0x10000ffc3 (8ec3fd55), then four posix_spawnp call/actual-return pairs
at0x100017184/0x100017189 keep thread, RSP, mapped bytes and output cell and return
ABI0. Their output namespace PIDs1545-1548 join Linux19299/19312/19313/19314
(births4892981/4893207/4893236/4893313, PPid18232, pid:[4026534025]) through
separately timed censuses, and argv identifies xpcproxy_sim for SpringBoard,
runningboardd, backboardd and logd, so the backboardd proxy is19313/birth4893236. That
is a namespace, parent and identity join, not sampled child instructions or an
original backboardd executable, main or startup; direct /proc lookups by API PID fail
and are retained. At final controller SIGINT attempt1 sits in the authenticated
Darling kernel shim (98906c79, offset319307) in epoll_wait. Attempt2 arms main without
a recorded hit or spawn pair; at final SIGINT the parent sits in host dyld d4d4ccae at
offset960331 after pread64 returns256 (fd0, count256, read offset11791872, a SiriTTS
framework path), with no descriptor, sample or caller join and no latency claim. Both
early backboardd watchers are empty and the censuses (59/114, 59/113) hold no original
backboardd candidate, so the qualified loader descriptor/caller hooks do not run on
backboardd. Both lower parent-service bootstrap_look_up joins return ABI0 (ports4355,
2563), and the enclosing endpoint-find returns stay absent before actual SIGALRM
(registrar wrappers exit1 at123.911/124.304 s; controllers exit1 at401.252/402.916 s).

Limits. The proxy joins do not show exec of original backboardd, and absence of a
candidate under bounded censuses proves neither non-execution nor a regression. R11's
backboardd13382/birth4576956 mapping and host-dyld return256 stay the farther
backboardd witness, with r12's missing-candidate and late-main scopes preserved.
Unregister1/unload0, background exits and zombies are retained; cleanup survivor lists
are empty. Independent before, after1 and final idle checks keep server6816/host6831,
ten provider hashes, power, alias and read-only mounts, with no tracers, original
mappings or frame/input sockets; idle original_launches0 counts only its own
subdirectory, and neither clean shutdown nor functional startup follows. All six
internal and two controller disk floors pass. Fresh image hashes agree with the
inherited hashes; backboardd's disk hash is not execution and the DMG digest e27aaecf
is inherited. No frame, Qt/Indigo input, HID delivery or acceptance follows.

Fixture correction. The separate host-only amendment changes only
`tests/test_cadisplay_service_observer.py` and `tests/test_observer_fixture.py`: the
CADisplay caller resolves the existing `signal_status(SIGSEGV)` beside prefix
selection, the repair the `b5117ba` audit queued, keeping raw statuses and every prior
assertion, with the shared helper unchanged. The pinned red reproduces -11 != 139
(exit1, one failure); targeted8 and normal-runner8 pass on the final bytes;
independent fork/exec/waitpid executions record raw139 (WIFSIGNALED, SIGSEGV11) versus
raw35584 (WIFEXITED, exit139). Live container signal mapping stays unqualified, the
historical suite-directory and parent-image provenance gaps stay gaps, and no
discovery reran, so the correction clears none of display r12's44 global failure
entries and red1684/44/16 stays.

Qualification and hashes. Suite-v1 qualification1 passes strict32 tests over16 exact
frozen inputs (zero failures/errors/skips, 46.452 s) before both launches, and the
launcher revalidates before each controller. The fresh affected normal32 and the
private-index primary staged32 (shared index SHA unchanged) pass as separate scopes,
as do fixture targeted8 and normal-runner8. The coordinator's combined normal staged
hook that committed `7899ecb` ran37 tests (exit0, 49.468 s; `Ran 37 tests in 40.156s`,
OK), separate from strict32/16, private-index32, fixture8 and r12's strict32/16 and
staged32; no broad discovery reran and no global green is claimed. The review hashmap
and handoff equal git `7899ecb`; all547 primary and12 fixture manifest entries and
the14 external receipt/source hashes rehash with no mismatch; the158 r8-preserved
hashes match; the porting row and the addendum are committed. Receipt joins are in
`.cache/evidence/coordinator-blocker-four-owner-results-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The progress note's `Blocker:` line changes
to name the parent's successful backboardd proxy spawn with no original backboardd
executable or startup. That is a narrower diagnosis inside the held, never-counted
parent-continuation and backboardd-startup scope within the host endpoint registration
class cleared October13 (`af1d8a0`), with no measured failing original operation or
backend, so under the held-ENOENT precedent no distinct obstacle counts. The spawn
returns pass a step of that held scope but no counted obstacle, and backboardd's main
and the enclosing endpoint-find return stay unobserved, so nothing clears. The fixture
correction is a test-contract repair, not an original-process obstacle, and with no
measured discovery it clears none of the44 entries. Next measure the namespace-joined
backboardd proxy's next exec or loader operation, preserving the missing backboardd
main and the enclosing endpoint-find return.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Kernel selected705 operation raw35 and deferred no-reply r20, 2026-10-29

Second result in the same reconciliation from metrics `449be72` (scope, exclusions,
routing context and entry HTML in the HID r13 section above).

Evidence: `.cache/evidence/filesystem-identity-parent-705-completion-20261029-r20/{report.md,coordinator-review.json,coordinator-merge-receipt.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,finalization.json,measured-summary.json,integration.json,returned-hashes.json,returned.patch,restoration.json,offline-receipt.json,analysis-attempts.json,source-provenance.json,historical-references.json}`.
The observer and its test are pinned to git `7a20ab7` and equal the review hashmap;
the progress note equals the merge receipt's final note (`28b76c21`), a post-capture
wording clarification of the reviewed note `0d8dd361` ("missing805 does not establish
backend failure"), with no runtime or test source change. With the `docs/PORTING.md`
row and the coordination addendum, all five changed files follow `7899ecb` directly,
and the three owned files are unchanged from the review base `148c815` to `7899ecb`.
`returned.patch` (`08546a6b`) contains the git diff of the observer and test. The
working-tree observer and test differ (uncommitted later work) and are not read.

Measured, one original attempt on xsim-native (fir5p, frozen8f06def6, server71be144d).
The helper's original launch_sim_spawn returns EAX0 with PID output47, agreeing with
the804 body0 and stdout; fresh child47 joins
Linux159/birth4923659/parent80/namespace4026534399 through fresh server log lines and
independent mapped samples of original xpcproxy_sim and launchctl, which is not exec
interception, main entry or lsd birth. The helper then enters the real indirect
launch_sim_waitpid call0x100000d3a for child47 (authenticated liblaunch_sim fc04f193
target). Server copyout705 (index322) returns0 into original launchd_sim
parent80/birth4918374/guest22 with NDR/PID bytes equal to the helper's;
thread174/birth4929112 enters handler0x10003e088 and calls operation0x10002737e
(RDX47): context0x100027394 returns0x10005f978, the child lookup0x10002739e returns
nonnull, call0x1000273e8 returns, and the final call0x1000273f6 to0x10001a07c returns
raw35. Wrapper and handler return EAX-305, MIG_NO_REPLY (read-only XNU
`osfmk/mach/mig_errors.h:87`); the temporary reply has size36, ID805 and body-305 and
is not sent. No deferred sender0x10003f821 entry, server805 send, helper705 transport
return or launch_sim_waitpid return is captured. The helper exits1 after125.993 s, the
parent observer0 after146.276 s and the qualified controller0 after567.626 s; these
are distinct boundaries.

Limits. Raw35 is a selected internal call's result, not a syscall number, errno or
backend failure; static code at0x100027402/407/416/41d suggests retained reply-name
state on that branch, but the store, the right's owner and the child's later
completion are unhooked. Missing805 establishes neither backend failure nor health,
and no error name, repair, regression or observer-overhead cause follows. R18's
wire49305/printed-API153 producer stays unmeasured; r19's separate45/46/46 (closed3/3)
and corrected r17 guest48/47 stay independent history. Six disk floors pass; provider
and account restoration and independent stopped-archive checks pass, with inherited
timestamp and readback limits. One post-capture assertion and one archive recheck with
a wrong label failed before writing and are retained beside their corrected passes.

Qualification and hashes. Focused4 (exit0, `Ran 4 tests in 4.150s`) and exact
pre-attach30 (qualified1, zero failures/errors/skips over thirteen hash-matched
inputs, 98.273 s) pass before the attachment. Both are separate from the coordinator's
normal staged hook that committed `7a20ab7` (exit0, 21.318 s; `Ran 26 tests in
10.735s`, OK), from r19's three pre-attach30, r18's staged26 and the historical
incomplete1200 s discovery; no broad discovery reran and whole-suite green stays
unproved. All41 finalization receipts and their82 streams rehash with no mismatch.

Count decision: zero new and zero cleared. The `Blocker:` line changes to name
MIG_NO_REPLY after the selected operation returns35; that narrows r17's held no-805
frontier inside the zero-FSID path counted once across owners. A deferred reply is the
handler's design, and raw35 joins no failing operation or backend, so under the
held-ENOENT precedent no distinct obstacle counts; no deferred805 send or wait return
is measured, so nothing clears. Next measure reply-right retention and the same
returned launchctl child's completion before the deferred805 sender, preserving
r18's49305/153 separately.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Auxiliary early lsd watcher and missed attachments r17, 2026-10-29

Third result in the same reconciliation from metrics `449be72` (scope, exclusions,
routing context and entry HTML in the HID r13 section above).

Evidence: `.cache/evidence/native-post-directory-null-20261029-r17/{report.md,coordinator-review.json,coordinator-merge-receipt.json,coordination-addendum.md,integration-text.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-owned-hashes.json,qualified.json,qualification.json,source-manifest.json,final-verification.json,attempts-summary.json,immediate-stream-verification.json,immediate-stream-verification-first-parser.json,historical-limitations.json,predecessor-pins.json}`.
The observer, its test, the volume-attribute runner and its test and the progress note
are pinned to git `3b95147` and equal the merge receipt and returned hashes; with the
`docs/PORTING.md` row and the coordination addendum, all seven changed files follow
`7a20ab7` directly, and the owned files are unchanged from the review base `a3a51fb`
to `7a20ab7`. The note's `Blocker:`, Evidence and Next lines are unchanged (Evidence
still names r15). The final verification's `next-owned-brief.md` hash is the
superseded brief the addendum names; the file now holds the requested r18 brief. The
working-tree note differs (uncommitted later work) and is not read.

Measured, exactly three original attempts on xsim-native-aux (va1p, provider65425a4d,
server b8940fae, lsd c80519c2, launchd_sim 8ec3fd55), with no fourth. The early lsd
watcher now arms after immutable configuration and before load-original, and its saved
ready time precedes the load-floor receipt in all three; attachment candidates recheck
/proc birth before configuration and before debugger execution. No lsd lifetime is
attached: all three missing-attachment receipts record ptrace_attached false, and no
lsd detach result exists. Parent69/birth4923114 has zero events;
parents62/birth4952027 and63/birth4969594 execute program entry and the activation
call/return; checked after-detach tasks (1/5/5) have TracerPid0. Helpers exit1
after123.946/124.275/124.999 s; controllers exit0 after220.198/266.992/171.013 s,
cleanup completion only. All three scoped restorations, independent baseline
comparisons and stopped exited/137 receipts pass.

Limits. Readiness ordering is a receipt and source-order check, not atomic timing or
authenticated lsd entry, and the new birth checks run on no lsd lifetime. Directory
null is not reproduced and the retain pair0x17014c/0x170151 does not execute;
pending59 stays unassigned, and NSError, backend, defaults branch, userContainerURL
and registration completion stay unmeasured. R15's failed strict owner assertion and
its independent proof stay preserved. The first immediate-stream parser misresolved
the qualification streams and is retained; the corrected scan matches136 accessible
streams, and historical stdout, unreadable-output and rehash limits remain by
reference. The DMG digest e27aaecf is inherited.

Qualification and hashes. Fresh exact frozen suite-v1 passes159 tests over16 exact
inputs (zero failures/errors/skips, 92.399 s) before attachment eligibility, on the
frozen596-file source (manifest `3e6ada42`), including the synthetic signal/trap/fault
fixture and the new watcher readiness, stop, refusal and PID-reuse checks. It is
separate from the coordinator's normal staged hook that committed `3b95147` (exit0,
78.903 s; `Ran 98 tests in 65.282s`, OK), from r16's and r15's fresh155 and the
earlier staged94; no full discovery ran. Final verification reports no owned, input,
frozen, source or predecessor-pin mismatch.

Count decision: zero new and zero cleared. The `Blocker:` line, Evidence and Next are
unchanged. Missed attachments are absent observations, the watcher timing is qualified
preparation, and no original operation after the null return executes, so no distinct
obstacle is measured and nothing passes r15's frontier. Next authenticate original lsd
early enough to reproduce directory null and execute its retain caller/return within
unchanged bounds.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Display permitted installation demand and unobserved lookup r14, 2026-10-29

Fourth result in the same reconciliation from metrics `449be72` (scope, exclusions,
routing context and entry HTML in the HID r13 section above).

Evidence: `.cache/evidence/display-installation-demand-activation-20261029-r14/{report.md,coordinator-review.json,coordinator-merge-receipt.json,coordination-addendum.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,returned-hashes.json,measurement-summary.json,raw-lifecycle-result.json,raw-lsd-result.json,lsd-observer.stdout,qualification.json,source1-manifest.json,source2-manifest.json,source2-verification.json,controller-stop-identity.json,controller-stop-signal.json,restoration.json,final-verification.json,independent-final-verification.json,managed-cleanup.json}`.
The five changed owned files are pinned to git `ddf0367` and equal the review hashmap
and merge receipt; with the `docs/PORTING.md` row and the coordination addendum, all
seven changed files follow `3b95147` directly, the owned files are unchanged from the
review base `5f0fdbe` to `3b95147`, and the unchanged allowlisted
`tools/run_display_ls_client.py` and `tests/test_display_ls_client.py` keep their
pins. The working-tree display files equal git.

Measured, two original-parent captures on xsim-display, with no third. Genuine host
registration returns0; original launchd_sim22978/birth4984833 completes import with
error0 and, during the genuine registrar call, freshly samples the job, service, owner
equality and populated bucket in domain140341999081984 (fourteen checks). After
authenticating the same live birth, original image and fresh ownership, the controller
permits the existing original API client without requiring installd birth. Original
launch_sim_spawn returns0 with child64 (run1) and child62 (run2); the helper exits1,
separately from its continuing child. In run2 original lsd23084/birth5020878 and the
original system container manager are image-authenticated, and the qualified capture
records the var/db/lsd directory request through the adapter and public gateway
(raw-45), lower enumeration return0xffffffff/errno45, POSIX45 producer and Cocoa256
constructor, then null directory contents with a nonnull matching error; the raw
capture continues through directory_next, the system URL return and release, the
defaults branch and false_query/false_response. No installation receive, resolved
lookup namespace or table result, message delivery, activation attempt, authenticated
installd lifetime, check-in or natural exit is observed. Run1 shortens the follow-up
to90 s in error (preserved); run2 restores300 s and ends with an authenticated
explicit SIGTERM to the owned controller (exit0), not a natural Apple exit, and raw
lsd false_response0 and SIGABRT follow that stop.

Limits. "Demand permitted" is controller policy; demand delivery and lookup execution
are not established, and the lookup hooks are qualified preparation with no dynamic
lookup claim. The directory error is an earlier measured resource failure whose
post-error caller and pending operation stay unjoined, so neither causality toward
installation nor an installation-blocking claim follows. Domain values are task-local
pointers with no namespace label or r11 continuity, and r11's error3 stays the last
lookup result. Finite0.5 s polling cannot exclude a transient lifetime; partial wire,
translation, byref and namespace limits and whole-controller
observation_qualified:false remain. Both automatic restorations pass; the first
independent check omitted power.sock and failed, and the corrected independent2 passes
(supervisor23397, server23406, ten providers, 687 assets); three managed removal
errors persist and observer cleanup is empty. Selected job removal and the empty
bucket follow our controller cleanup.

Qualification and hashes. Frozen suite-v1 passes125 tests over40 inputs before each
capture (run1 84.226 s, run2 68.313 s; zero failures/errors/skips) on two
read-only599-file exports; focused13 passed after two import-path test errors were
corrected, and the initial read-only frozen-copy failure precedes any launch. These
frozen125x2 results are separate from the coordinator's normal staged hook that
committed `ddf0367` (exit0, 108.010 s; `Ran 129 tests in 92.703s`, OK), the inherited
staged127 and r13's frozen123. Full discovery is not rerun: display r12's
red1684/44/16 stays with the bounded `9c2a461` classification. All7 source and76
evidence hashes verify.

Count decision: zero new and zero cleared. The `Blocker:` line changes to name the
unobserved lookup and the earlier errno45/Cocoa256 directory enumeration. That
enumeration repeats the symptom of the counted `80ebb11` FULLPATH options rejection
(same var/db/lsd path, errno45 and Cocoa256), but r14 joins no adapter options tuple
and equal errno45 alone never establishes equality, so it stays held against that open
count, possibly the same obstacle, with no separate count; no causality toward
installation is established. The permitted demand is our controller policy, a setup
change rather than an Apple passage, and the missing lookup, delivery, installd birth
and check-in are absent observations with no failing original operation. The lookup is
neither repeated nor passed, so nothing clears and `80ebb11` stays open. Next join
original lsd's post-directory-error caller and pending operation before diagnosing
installation activation.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Auxiliary preserved late zero-event lsd attachment r18, 2026-10-29

Offline reconciliation from metrics `3972021` integrates, in commit order, auxiliary
r18 preservation `1eab603`, the read-only timing audit `23e1fe4`, the user's one-brief
provider permission `de01f86` and HID auxiliary r14 `81f34cb` (next section). This
fixed scope ends at `81f34cb`, committed 2026-10-29; the coordination-only `e528112`
precedes `1eab603` and enters only through its coordination pin; the routing
correction `a9630b1` (Opus normal speed, `fastMode:false`) is dated context only, and
the later coordination record `ae8f76f` (committed during this refresh), the
uncommitted auxiliary claude-continuation outputs, returned but uncommitted owner work
and uncommitted working-tree source are outside it. The entry HTML SHA-256
`30df56ae3db680ae8835f624d02877ac92b1cc7e338831e5e5a05d246cd181b4` equals the cached
HTML recorded by `3972021` and by its result receipt; it is preserved read-only at
`.cache/large/coordinator-blocker-entry-3972021/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-aux-preservation-hid-loader-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation at normal speed (`fastMode:false`), with no
original run or gate change. The distinct-runtime-obstacle rule and the setup
precedents are applied to each measured result independently; the audit and the
permission are context, not original-process results.

Evidence: `.cache/evidence/native-post-directory-null-20261029-r18/preservation/{report.md,handoff.json,source-verification.json,stream-verification.json,stream-verification-initial-parser.json,completion-analysis.json,completion-analysis-interim.json,parent-detach-analysis.json,final-owner-state.json,final-retained-output-manifest.json,original-preservation-verification.json}`,
`.cache/evidence/coordinator-aux-r18-retained-timing-20261029/{report.md,timeline.json,coordinator-integration.json}`
and `.cache/evidence/coordinator-auxiliary-r18-filter-20261029/{attempt.json,rejection.txt,delegated-task.txt,preservation-integration.json,claude-user-exception.json,claude-handoff.md,claude-dispatch-context.json}`.
Only `docs/native-kernel-aux-progress.md`, the `docs/PORTING.md` row and the
coordination note change at `1eab603`; the note equals the handoff's `5431a675` and
the report its `a624464b`. The four owned source and test files are unchanged from
`3b95147` through `81f34cb`. The timing audit's report, timeline and staged note
hashes equal its integration receipt and git `23e1fe4`; the permission's exception,
handoff and dispatch context pin the unchanged technical brief `d925ba0b` and dispatch
text `19ff1aee`, both rehashed. The continuation's `claude-continuation` evidence and
large directories are uncommitted, appear in no retained manifest and are not read.

Measured, preservation of r18's only original attempt on xsim-native-aux (one of
three; no replay, probe or new launch). The controller exits0 after336.951 s and the
helper exits1 after122.848 s. Original parent69/birth5173836 records program_entry and
the activation call/return; its same-birth all-task check (eight tasks) has TracerPid0
after detach. Late original lsd157/birth5199022 is attached and its authenticated
entry breakpoint armed, but the bounded capture records zero events and no traps
(error null, owner-cleanup end), with explicit detach and a one-task TracerPid0 check;
registration completion is explicitly refused. Scoped restoration and the existing
wrapper's independent provider, device, exposure and account comparisons pass; unload
and shutdown exit0, and a fresh inspect records exited, Runningfalse, Pid0,
ExitCode137 with no restart.

Limits. Attachment and arming do not prove lsd entry; directory null is not
reproduced, the retain caller0x17014c/return0x170151 does not execute, and NSError,
backend, defaults branch, userContainerURL and registration completion stay
unmeasured; pending59 stays unassigned. The timing audit `23e1fe4` reads the retained
clocks: ready precedes the first scan by source order, started_unix is the
debugger-wrapper start before Popen rather than attachment completion, ARMED has no
timestamp, the ready-to-wrapper span includes target creation and loading plus
unmeasured observer work, and process ticks lack Unix calibration, so no attachment
latency, loader bottleneck, prior entry or blocking backend is assigned; its
phase-accounting proposal is not implemented. The initial stream parser errors and the
interim no-attachment analysis are retained beside the final files that correct them;
output manifests do not recursively rehash passive, device, DATA or prefix contents.
R15's failed strict URL-owner assertion and independent proof stay preserved.

Provider record. The original Codex dispatch (gpt-6.1-sol) was filtered after247.504 s
with the verbatim rejection retained; this is not an all-three-provider rejection. The
user's dated choice "Allow Claude for this brief, normal speed" (`de01f86`) routes
only the unchanged brief to claudeAgent claude-opus-5-5 with effort high and
`fastMode:false`; one R18 attempt is used and at most two remain, new outputs go to a
separate claude-continuation namespace, generic routing is unchanged and no GLM
override follows. That continuation is running and uncommitted at this refresh and is
excluded.

Qualification and hashes. The retained fresh exact frozen suite-v1159 over16 inputs
(zero failures/errors/skips) and all596 frozen source files verify; preservation
itself ran no tests and claims no hook or discovery result. All17 report hash
anchors,48 immediate receipt streams and the129 final retained outputs rehash, and
the14 entry evidence files are unchanged; the timing audit's39 consulted inputs
rehash. Receipt joins are in
`.cache/evidence/coordinator-blocker-aux-preservation-hid-loader-20261029-r1/verify-receipts.json`.

Count decision: zero new and zero cleared. The `Blocker:` line, Evidence and Next are
unchanged through `1eab603`, `23e1fe4` and `de01f86`. A zero-event capture is an
absent observation with no failing original operation, so no distinct obstacle counts,
and no operation after the null return executes, so nothing passes r15's frontier. The
clock audit and the provider permission are context with no count input. Next
authenticate original lsd entry and the immediate retain caller/return after directory
null within unchanged bounds, on the permitted continuation.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## HID auxiliary cleanup-time proxy dyld_sim reads r14, 2026-10-29

Second result in the same reconciliation from metrics `3972021` (scope, exclusions,
routing context and entry HTML in the auxiliary r18 section above).

Evidence: `.cache/evidence/display-backboardd-hid-proxy-exec-20261029-r14/{report.md,coordinator-review.json,coordinator-merge-receipt.json,coordinator-handoff.json,coordination-addendum.md,porting-gate-row.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr,owned.patch,returned-hashes.json,artifacts.json,attempt3-loader-joins.json,attempt1-identity-join.json,attempt2-identity-join.json,attempt2-interrupt.json,qualification1.json,qualification3.json,normal-staged.json,normal-staged-final.json,normal-check.json,r8-preserved-final.json,preparation-command-failures.json}`.
The five changed tools and tests and the progress note are pinned to git `81f34cb` and
equal the returned hashes, the review hashmap, the handoff and the merge receipt; they
are unchanged from the review base `7899ecb` to `3972021`, and `owned.patch` equals
the git diff `7899ecb..81f34cb` of those six paths. With the `docs/PORTING.md` row and
the coordination note, all eight changed files follow the metrics-only `3972021`. The
merge receipt pins `returned-hashes.json` as `59ca705e` and `artifacts.json` (708
entries) as `68c7f43e`: the root's preflight metadata first applied the
artifact-manifest SHA to the returned-hashmap filename and corrected it before
staging, with all originals preserved. The manifested `porting-gate-row.md`
(`3652771f`) stays unchanged; the committed row comes from the coordination addendum.
The working-tree HID files are not read.

Measured, three original attempts on xsim-display-aux (three of three; no fourth), on
unchanged server6816/host6831, prefix, overlay and provider snapshot `6477baad`.
Attempt1 joins parent21181/birth5144775 and proxy22296/birth5182433, but its initial
hook assumes every use of Darling dyld's shared syscall stub is a read: a zero-count
entry is mislabelled and a MemoryError prevents a valid return pair. Attempt2, already
started, is deliberately interrupted with SIGINT through an authenticated pidfd and
repeats the error; both remain failures. The corrected hook requires syscall17 before
a descriptor read and records other operations separately. After strict
qualification3, attempt3 joins original parent22879/birth5205760 and the
backboardd-labelled proxy23897/birth5244451 (NSpid23897/2083, PPid22879,
pid:[4026534025]). Authenticated Darling dyld `d4d4ccae` executes its shared syscall
instruction (file offset960329, return960331): four non-read operations (39/2083,
186/2083, 14/0, 46/16, Linux numbers) and four syscall17 preads on fd3 of original
dyld_sim `45e2b52a` (inode758713, device189) at offsets0/16384/656304/656316 with
counts and actual returns4096/4096/12/8. Descriptor hash, inode, device, offset and
sample, mapped instruction bytes, same-thread RSP-saved caller and actual caller
return join for each.

Limits. All four reads occur after cleanup begins, while unregister and unload
proceed; they measure cleanup-time host loading of Apple bytes, not execution of
original dyld_sim or xpcproxy_sim instructions, exec into backboardd, original
backboardd LC_MAIN, natural startup or HID input. No exec event or parent main/spawn
hit is captured; R13's spawn0 and the late-main ambiguity stay historical. The
registrar wrappers in attempts1 and3 exit1 at123.374/125.799 s; lower lookups return0
and the enclosing endpoint-find has no return before SIGALRM. Every unregister exits1
and unload0; attempt3's proxy is killed in cleanup and later GDB no-register/proc0
diagnostics are retained, not a detach claim. Bounds stay alarm120, wrapper130,
registration160, post-registration240 and watcher410; all nine internal and three
controller disk floors pass, and independent before, after1, after2 and final checks
keep server6816/host6831 births, providers, power, alias and read-only mounts, with no
original mappings, tracers or frame/input sockets. R8's158 hashes and the R11/R12/R13
report hashes are preserved. No frame, Qt/Indigo input, HID delivery or acceptance
follows.

Qualification and hashes. Strict suite-v1 qualification3 passes34 tests over16 exact
inputs (zero failures/errors/skips, 58.575 s) before attempt3; qualification1
passed34/16 on earlier bytes, and qualification2 is a retained output-path refusal
with no original launch. The final-source private-index staged34 passes with
shared-index equality; the earlier private34 (concurrent shared-index drift, no
equality claim) and affected normal34 apply to pre-correction bytes. The coordinator's
normal shared staged hook that committed `81f34cb` ran34 tests (exit0, 58.411 s; `Ran
34 tests in 47.542s`, OK). These are separate from each other and from the inherited
combined37, fixture8, primary32, strict32/16 and staged32; no broad discovery reran
and no global green is claimed. All708 artifact-manifest entries and the review's317
receipt hashes rehash with no mismatch, as do its read-only dependency hashes.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to r14). Cleanup-time host-loader reads lie inside the held,
never-counted parent-continuation and backboardd-startup scope within the host
endpoint registration class cleared October13 (`af1d8a0`) and join no failing original
operation or backend, so no distinct obstacle counts; attempts1/2's misclassified
reads are observer failures, not original obstacles. Backboardd exec, main and the
enclosing endpoint-find return stay unobserved, so nothing clears. Next measure, in a
fresh joined proxy lifetime before cleanup, the operation that follows the dyld_sim
reads toward backboardd exec or LC_MAIN.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, red1684/44/16 and its bounded audits, and every prior hold. Saved provider
stops and the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree
refreshes run on Claude Opus at normal speed (`fastMode:false`) per the dated user
correction `a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Kernel pending last404 lookup before705 r21, 2026-10-29

Offline reconciliation from metrics `5261c18` integrates, in commit order, kernel r21
`63fb7dd` and the read-only Demand fixture audit `639ab3e` (next section). This fixed
owner scope ends at `63fb7dd`, committed 2026-10-29; `639ab3e` is dated context only,
with no implementation or runtime advance. The coordination-only `ae8f76f` and
`a2a7930` (kernel R22 dispatch and hook-retry record) enter only through the `63fb7dd`
and `639ab3e` coordination pins; the routing correction `a9630b1` (Opus normal speed,
`fastMode:false`) and the one-brief permission `de01f86` stay dated context; live
kernel R22, display R15, the one-brief normal-Claude auxiliary R18 continuation and
HID R15 with their outputs, the HID R15 `891a17f` and display R15 `3cd3ac7` commits
(committed during this refresh), returned but uncommitted owner work and uncommitted
working-tree source are outside it. The entry HTML SHA-256
`071b1327c0d39df198263f75e11d99b7a137b071ba046fd544dec992f0d42ed4` equals the cached
HTML recorded by `5261c18` and by its result receipt; it is preserved read-only at
`.cache/large/coordinator-blocker-entry-5261c18/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-kernel-r21-demand-context-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation at normal speed (`fastMode:false`), with no
original run or gate change. The distinct-runtime-obstacle rule is applied to r21 on
its own; the audit is context, not an original-process result.

Evidence: `.cache/evidence/filesystem-identity-reply-right-child-completion-20261029-r21/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,finalization.json,source-provenance.json,coordinator-staged-hook.json,coordinator-staged-hook-attempt1.json,coordinator-staged-hook-attempt1.stdout,coordinator-staged-hook-attempt1.stderr,coordinator-staged-hook-attempt2.json,coordinator-staged-hook-attempt2.stdout,coordinator-staged-hook-attempt2.stderr,coordinator-hook-retry.json}`.
The observer, its test and the progress note are pinned to git `63fb7dd` and equal the
returned hashes, the review hashmap, the integration receipt and the merge receipt's
staged hashes; they are unchanged from the review base `7a20ab7` to `ae8f76f`, and
`returned.patch` (`88d316c0`) equals the git diff `7a20ab7..63fb7dd` of those three
paths. The merge receipt's `docs/PORTING.md` and coordination hashes equal git
`63fb7dd`, and the committed row equals `porting-gate-row.md`. All212 review evidence
hashes match: 199 retained files rehash and the13 repository inputs equal git
`63fb7dd` blobs. Each revision's13 qualified inputs equal `source-provenance.json`,
whose revision3 equals git `63fb7dd`. The working-tree kernel files differ
(uncommitted later work) and are not read.

Measured, three original runs on xsim-native (fir5p, frozen8f06def6, server71be144d)
close the round's3/3 ceiling. In run1, original parent78/birth5169297 consumes704
(events18/19, temporary36-byte804/body-305) and its later real producer reply returns0
(33/34); helper137/birth5170096 receives the actual40-byte804 (body0, PID49,
transport0; events44/45), the original indirect launch_sim_spawn returns EAX0 with PID
output49 (event46; liblaunch_sim `fc04f193`) and the real launch_sim_waitpid call is
entered (event49). The helper's next transports are404/return0 and418/return0, then a
last404 entry (event55) with no return; no705 send is captured in any run. Fresh
child49 joins Linux161/birth5176372/parent78/namespace4026534402 through fresh server
PID pairs and independent samples61/65 of original xpcproxy_sim and launchctl (32-byte
mapped/backing equality); its next recorded server call, task_self_trap
at1793301282.807965, returns0/port259. Run2 captures704's temporary804/handler-305
only; run3 captures the deferred704 producer reply returning0 but no helper delivery
or API return. Request commands end1/124/1 after127.903/130.548/129.660 s and the
controllers exit0; these are request boundaries, not child completion statuses.

Limits. The pending last404 is a missing transition toward705, not a diagnosed failing
backend. No selected parent705 handler, retention store0x100027416,
readback0x10002741d, consumer0x100022e14, deferred805 sender, server805 send or helper
wait return is captured, and all child selectors are null. Mapping samples and the
server RPC prove neither the child's original instruction, its first next operation,
exec, main, lsd birth nor completion; samples are nonatomic. No backend error, repair,
regression, timing or observer-overhead cause follows. R20's
selected705/raw35/wrapper-handler-305 stays the farther witness (report `b46e13d5`
unchanged); r18's unexplained49305/153, r19's separate45/46/46 (closed3/3) and
corrected r17 guest48/47 stay independent history. The read-only XNU references
`osfmk/mach/mig_errors.h:87` and `libsyscall/mach/mach_msg.c:637-639,658` describe
reference semantics only, not a live retained right.

Qualification and hashes. Every new hook passes synthetic SIGRTMIN+1, breakpoint-trap
and real-fault fixtures. Exact pre-attach suites pass31,32 and32 tests (qualified1,
qualified2, qualified3-retry; zero failures/errors/skips, exit0) for three pinned
source revisions, each over13 hash-matched inputs. Before run3, one32-test
qualification fails the existing Demand fork/exec fixture
(`test_fork_exec_exit_signals_trap_fault`, "Couldn't get registers: No such process");
its streams are retained, no `qualified3.json` exists because the launcher writes
success JSON only, the controller exits2 and no Apple launch follows, and the
identical source revision's retry passes32 before run3. The coordinator's first normal
staged hook for `63fb7dd` ran28 and failed the same fixture (exit1, 42.520 s); the
sole identical-tree retry passed28 (exit0, 41.058 s; `Ran 28 tests in 17.509s`, OK).
Both name staged tree `39fd53c100bbccdbad32a18fa80d406583f472a4`, the commit's tree,
and the canonical receipt equals attempt2. Pre-attach31/32/32, the failed32 with its
identical-source retry and staged failed28 then passed28 are separate scopes from each
other and from r20's pre-attach30 and staged26; no broad discovery reran and
whole-suite green stays unproved. All125 finalization receipts and their streams
rehash; all19 disk floors exit0 (helper floors276.3/276.2/276.2 GiB), and the three
provider/account restorations and independent stopped-archive checks pass, with
historical atime/ctime limits.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to r21). The pending last404 sits before705 inside r17's held no-805
frontier within the zero-FSID path counted once across owners and joins no failing
original operation or backend, so no distinct obstacle counts; no705, retained
right,805 send or wait return is measured and r20 stays farther, so nothing clears.
Next join original liblaunch_sim's pending404 name lookup to its reply owner before
measuring705 reply retention and deferred805 completion.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, red1684/44/16 and its bounded
audits, and every prior hold. Saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus at normal
speed (`fastMode:false`) per the dated user correction `a9630b1`, and earlier
fast-mode refresh receipts stay unchanged history.

## Kernel Demand fixture terminal-lifetime audit and retry-wording correction, 2026-10-29

Dated read-only context in the same reconciliation from metrics `5261c18` (scope,
exclusions, routing context and entry HTML in the kernel r21 section above). Commit
`639ab3e` changes only the coordination note; it records no original-process result,
implementation or runtime advance.

Evidence: `.cache/evidence/coordinator-kernel-demand-exit-race-20261029/{report.md,fix-brief.md,coordinator-interpretation.json}`.
The interpretation receipt pins the report (`b8f75e9b`) and fix brief (`14421476`).
The audit's13 frozen input hashes equal source-provenance revision3 and git `63fb7dd`,
and all18 retained evidence files it lists rehash, including the staged export receipt
(exit1, tree `39fd53c1`), the failed32 streams and `coordinator-hook-retry.json`
(`860430d2`). Demand source and test are unchanged from `7a20ab7` to `639ab3e`.

Finding. The pre-attach failed32 and the normal staged failed28 share a
terminal-lifetime signature after a successful exec-child handoff and fault
observation: second child exit_group(37), parent exit_group(0), the second child's
exit notification, then "Couldn't get registers: No such process" attributed to the
selected parent thread, with GDB unable to remove software breakpoints from the
no-longer-writable program. This is a host multi-inferior debugger lifecycle failure
in a synthetic fixture, not an Apple process failure. The exact Python callback or
instruction that requests the unavailable registers is not established (no traceback,
no post-error parent sample), and a selected GDB thread is not proof of a live stopped
thread.

Correction. Failed32 has no independent success-only qualification JSON, so its
executed source identity is provenance-supported rather than directly authenticated;
the staged and successful32 bytes are cryptographically identical. The root's
`coordinator-hook-retry.json` wording "exact same ... failure" is therefore stronger
than the evidence supports. That receipt and the original retry records stay
immutable; this dated correction (recorded in the cached tree's `resultCorrections`)
rewrites no file and claims no identical callback. The identical staged tree across
failed28 and passed28 remains cryptographically established.

Proposal and limits. The fix brief proposes retiring only the exiting inferior's
authored software breakpoints at its caught exit syscall entry, while the address
space is still stopped and writable, verifying per-program-space ownership, and
strengthening the existing test's child/parent wait-status and debugger-terminal
assertions without suppressing errors. It is unimplemented and unvalidated and is
deferred to the next kernel handoff; Demand source and test stay read-only in the
active R22 scope and no implementation child runs beside it. No Demand implementation,
test rerun or whole-suite green follows.

Count decision: context only, zero new and zero cleared; the synthetic fixture failure
is a qualification scope, not an original runtime obstacle.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, red1684/44/16 and its bounded
audits, and every prior hold. Saved provider stops and the GLM small-task restriction
until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus at normal
speed (`fastMode:false`) per the dated user correction `a9630b1`, and earlier
fast-mode refresh receipts stay unchanged history.

## HID auxiliary cleanup-time proxy post-read pread64 r15, 2026-10-29

Offline reconciliation from metrics `5c909e5` integrates, in commit order, HID R15
`891a17f`, display R15 `3cd3ac7` and kernel R22 `4042946` (next sections), then the
read-only startup-recipe comparison `3c7af4b` as context. This fixed owner scope ends
at `4042946`, committed 2026-10-29; `3c7af4b` is dated context only, with no
implementation or runtime advance. The routing correction `a9630b1` (Opus normal
speed, `fastMode:false`) and the one-brief auxiliary permission `de01f86` stay dated
context; current kernel R23 and its scoped Demand implementation, display R16, HID
R16, the auxiliary R18 continuation and its interim full-suite reports, with their
outputs, any later commit, returned but uncommitted owner work and uncommitted
working-tree source are outside it. The entry HTML SHA-256
`12e2e81c5155d46fb351f36d382a8fd267036767601cae4a24c057810548b40e` equals the cached
HTML recorded by `5c909e5` and by its result receipt; it is preserved read-only at
`.cache/large/coordinator-blocker-entry-5c909e5/entry.html`, created with
`O_CREAT|O_EXCL` and then mode0444, with receipt
`.cache/evidence/coordinator-blocker-hid-display-kernel-results-20261029-r1/entry-receipt.json`.
This is an offline evidence reconciliation at normal speed (`fastMode:false`), with no
original run or gate change. The distinct-runtime-obstacle rule is applied to each
owner result on its own; the comparison is context, not an original-process result.

Evidence: `.cache/evidence/display-backboardd-hid-post-read-20261029-r15/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,coordinator-clock-correction.json,returned-hashes.json,owned.patch,qualification.json,phase-attributed-events.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The five changed sources equal the review hashmap, the merge receipt and git
`891a17f`, and `owned.patch` (30492 bytes) carries the review base `81f34cb` pre-image
blobs. The returned progress note (`51a21a3c`) differs from the committed note
(`4ae6143b`) only by the root's dated clock correction, recorded with the original
report hash `757d657b`; the original report and manifests stay unchanged. The merge
receipt's `docs/PORTING.md` and coordination hashes equal git `891a17f`, and the
committed row equals `porting-gate-row.md`. All293 review raw/receipt hashes rehash;
the R14708, R8158 and R15293 manifest checks are recorded clean by the review. The
working-tree HID files differ (uncommitted later work) and are not read.

Measured, one fresh attempt on the auxiliary HID owner stops the round at1/3 after a
bounded observation. Registration begins at monotonic53290.434824, post-registration
at53416.228123 and cleanup at53656.455543; the registrar command exits1
after125.792662 s (not errno1), with the enclosing endpoint-find return still missing
before SIGALRM. Proxy25301/birth5367552 is first observed and joined to original
mapped parent24242/birth5329010 (PPid24242, NSpid25301/2250, namespace4026534025)
at53675.821869, after cleanup began. Authenticated host dyld `d4d4ccae` completes four
syscall17 read/caller pairs on fd3 (inode758713/device189, original dyld_sim
`45e2b52a`) at offsets0/16384/656304/656316 returning4096/4096/12/8; after the fourth
caller return the one-operation hook arms and records the next shared-stub operation,
Linux pread64 (fd3, offset656340, requested64) returning64 at53678.008562.

Limits. The original report's "Its own birth is after cleanup begins" is corrected by
`coordinator-clock-correction.json`: the proxy is first observed and joined after
cleanup, but its birth relative to cleanup lacks retained tick/clock calibration and
stays unproved; the selected parent operation is not an established cause or immediate
predecessor. The following pread64's receipt has no fresh descriptor hash, output
sample or actual caller-return event, and the preceding reads carry entry-time
descriptor hashes and bounded prefix joins only. No Apple proxy, dyld_sim or
backboardd instruction, exec success, LC_MAIN, natural startup, HID delivery or GUI
follows; this is one shared-stub observation, not exhaustive tracing.
Unregister1/unload0, terminal GDB no-register/proc0/detach errors, early watcher
expiry410 and retained zombies remain; idle checks on server6816/host6831 prove idle
resources, not clean shutdown. The read-only XNU reference
`bsd/kern/kern_exec.c:5322-5335` gives static Darwin exec semantics only.

Qualification and hashes. Strict suite-v1 passes35 tests over16 exact inputs (zero
failures/errors/skips, 56.055 s); its inputs equal git `891a17f` blobs (including
`xsim/macho.py`). Preparations1/2 failed terminal GDB handling and are retained;
preparation3 passes4 after an explicit proxy SIGSEGV catch. The coordinator's normal
staged hook that committed `891a17f` ran35 tests on staged tree `ed5c5423`, the
commit's tree (exit0, 57.142 s; `Ran 35 tests in 46.788s`, OK), a separate scope from
strict35/16 and from R14's strict34/16 and normal34; no broad discovery reran. All
five disk floors pass, including the new floor before unload.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to R15). The cleanup-time proxy join and host-loader pread64 are not an
original Apple operation passing or failing, so nothing is new; backboardd exec, main,
startup and the endpoint-find return stay unobserved, so nothing clears. R15 is
stopped1/3 with no budget reset. Next measure the selected parent MediaToolbox
read/caller return and its ordering to cleanup, first proxy observation and original
spawn, without assuming causal precedence.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, red1684/44/16 and
its bounded audits, and every prior hold. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus
at normal speed (`fastMode:false`) per the dated user correction `a9630b1`, and
earlier fast-mode refresh receipts stay unchanged history.

## Display saved caller outer return and pending XPC stack r15, 2026-10-29

Second result in the same reconciliation from metrics `5c909e5` (scope, exclusions,
routing context and entry HTML in the HID R15 section above).

Evidence: `.cache/evidence/display-post-error-installation-caller-20261029-r15/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,coordinator-callsite-clarification.json,returned-hashes.json,measurement-summary.json,pending-frame-join.json,pending-symbols.json,run2-qualification.json,run3-qualification.json,independent-final-verification.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The changed observer and test equal the returned hashes, the review hashmap, the merge
receipt and git `3cd3ac7`, unchanged from the review base `ddf0367` to `891a17f`. The
returned progress note (`dce4fdfd`) differs from the committed note (`af9e09c8`) only
by the root's dated call-site clarification, recorded with the original report hash
`c067f7c7`. The merge receipt's `docs/PORTING.md` and coordination hashes equal git
`3cd3ac7`, and the committed row equals `porting-gate-row.md`. All91 evidence and495
large returned hashes rehash, as do the32 per-spawn floor receipts, the three
pending-symbol outputs and both frozen qualification source sets.

Measured, three launcher attempts and two original-parent captures on xsim-display,
with no further replay. Run1 refuses with exit2 after86.960 s because its receipt
directory was absent, before any controller or attach; run2 (frozen source, 125/125)
captures the natural false_response and immediate caller but its next dynamic hook is
correctly refused because the return lies in undeclared libdispatch, retained as an
observer refusal; run3 (source2, saved rip+6 outer target, 125/125) completes. Final
original lsd24908/birth5348252: false_query0xc166e returns raw140176943777904/errno0
after75.491 s (a pointer, not a status), the saved immediate caller0xcaf62 executes
and returns raw131305855535424, the same value reaches the dynamically armed outer
continuation0x1706ed (saved from the six-byte call at0x1706e7 and present in the
query's stack), sync0x170731/0x170736 returns Boolean AL0, and context/bootstrap and
the builder call site0x170d35 follow. 64 mapped validations are recorded and all40
CoreServices byte sequences match the authenticated original. At121.895 s after
builder_request, an authenticated SIGINT to the tracer captures pending registers
and24-frame chains before an authenticated controller SIGTERM closes the capture.

Limits. `coordinator-callsite-clarification.json` records that builder_request is an
authenticated indirect call-site observation (selector createAndSeedLocalDatabase:),
not an authenticated builder callee entry/return or a causal join to the pending
stack; the original report and manifests stay unchanged. The pending main-thread
frames symbolize XPC returns beneath `_os_trace_diagnosticd_pipe`, logging, NSBundle
localizedStringForKey and NSError localization, but the actual endpoint name,
request/reply bytes, wire status, receiver, service demand and builder frame are
unmeasured, the24 frames stop inside Foundation and pending instruction bytes were not
freshly validated, so no diagnosticd demand or installation activation follows. No
installation lookup, namespace, port transfer, delivery, installd birth, check-in or
natural exit is observed; r11's error3 stays the last lookup result. Whole-controller
observation_qualified:false,0.5 s polling and partial wire/translation/byref/namespace
limits persist. Automatic restorations for run2 and run3 and the independent final
verification (supervisor25277/birth5400675, server25286/birth5400697, ten
providers,687 assets) pass; three managed removal errors (indigo-input-bridge,
sfb-listener, iosurface-remote-server) persist and both observer cleanup lists are
empty.

Qualification and hashes. Frozen suite-v1 passes125 tests over40 inputs before each
capture (run2 72.856 s, run3 69.473 s; zero failures/errors/skips) on two
read-only599-file exports that differ from r14 only in the observer and test; focused3
passes in2.130 s, and the initial missing-directory fixture failure, the corrected3
pass and an aborted symlink-following export preparation are retained. These are
separate from the coordinator's normal staged hook that committed `3cd3ac7` on staged
tree `cd58e2e9`, the commit's tree (exit0, 87.048 s; `Ran 129 tests in 77.756s`, OK),
r14's frozen125x2 and normal129, the inherited staged127 and r13's frozen123. Full
discovery is not rerun: display r12's red1684/44/16 stays with the bounded `9c2a461`
classification.

Count decision: zero new and zero cleared. The `Blocker:` line changes from the
unobserved lookup after the errno45/Cocoa256 enumeration to a pending XPC pipe wait
after the selected database-builder call site, with installation lookup still
unobserved. That wait is a narrower location of r14's later wait, with no measured
endpoint, request, failing original operation or backend, so nothing is new. The saved
caller, outer return and sync executing past the directory error show that error is
not established as an installation-activation obstacle, but the enumeration is not
repeated without error, so it stays held against the counted `80ebb11` FULLPATH
rejection and nothing clears. Next measure the pending lookup's actual endpoint name
and request/return before diagnosing installation activation.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, red1684/44/16 and
its bounded audits, and every prior hold. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus
at normal speed (`fastMode:false`) per the dated user correction `a9630b1`, and
earlier fast-mode refresh receipts stay unchanged history.

## Kernel final404 forwarding and selected705 reply-name store r22, 2026-10-29

Third result in the same reconciliation from metrics `5c909e5` (scope, exclusions,
routing context and entry HTML in the HID R15 section above).

Evidence: `.cache/evidence/filesystem-identity-last404-owner-completion-20261029-r22/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,coordinator-helper-termination-correction.json,finalization.json,selected-joins.json,returned-hashes.json,owned.diff,focused-first-interrupted.json,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The receiver, runner and their tests equal the returned hashes, the review hashmap,
the merge receipt and git `4042946`, unchanged from the review base `63fb7dd` to
`3cd3ac7`; the granted bootstrap observer and test are unchanged. The returned
progress note (`4166c7da`) differs from the committed note (`8d717835`) only by the
root's dated helper-termination correction, recorded with the original report hash
`f9e4a0f0`. The merge receipt's `docs/PORTING.md` and coordination hashes equal git
`4042946`, and the committed row equals `porting-gate-row.md`. All128 raw and120
receipt hashes rehash; of the28 review source hashes, the13 repository inputs equal
git `4042946` blobs and the retained source1 copies and two read-only XNU references
rehash. All40 finalization receipts and their streams rehash, and the selected joins
equal the review.

Measured, one original attempt on xsim-native (fir5p, frozen8f06def6, server71be144d)
stops the round at1/3. Helper141/birth5395062's spawn API returns EAX0/output48 and
enters launch_sim_waitpid; it executes404/0 and418/0, then final404
(entry55/return56). Request55's188-byte buffer joins server copyin
ordinal29/kmsg103429062754128 rather than earlier equal-body transactions, with
the164-byte body equal across helper, kernel header and host receive.
Linux185/birth5404370 copies out ordinal29 and forwards it as
ordinal43/kmsg103429062689856 into host39/birth5389443 with the same body and
reply-port object0x752b70014710; host39's actual transport receive returns0 and
delivers404 to receive-name4611. The real504 producer send (owner1494/1495) returns0
and reaches the helper through ordinal44 (response504, transport0), after which the
helper sends705 (ordinal45) to original launchd_sim79/birth5393805, whose selected705
executes result call0x1000273f6 with raw35, then store0x100027416/readback0x10002741d
change object+0x13c from0 to9487, and the wrapper and handler return-305 with
temporary805.

Limits. Retained-right table liveness, the later selected consumer, an actual805
producer or server send, the helper's705 return, wait completion, exec, main and lsd
are not captured; stored name9487 and disposition18 do not prove a live right. The
copyout space103429062786240 associates task185 while the actual delivery executes in
host39; that attribution discrepancy stays explicit with no space or task backend
defect assigned, and185's Apple handler entry/return is unmeasured.
`coordinator-helper-termination-correction.json` records that the helper's SIGALRM
termination with no final helper detach event is not a successful detach and that the
parent observer's outer timeout124/160.076 s has no final snapshot/detach;
host/receiver detach and the independent stopped restoration are separate receipts,
and the original report, returned note hash, manifests and raw evidence stay
unchanged. The original request exits1 after128.751 s. The read-only XNU references
`osfmk/mach/mig_errors.h:87` and `osfmk/mach/message.h:178-181,342` give reference
semantics only, not a diagnosis of raw35. R20's historical705 result, r21's closed3/3
and r18/r19/corrected r17 scopes stay independent.

Qualification and hashes. Strict suite-v1 passes35 tests over13 exact inputs in29.571
s (signals SIGRTMIN+1, int3 and real fault, the retained Demand fixture, two
equal-body404s with reused kmsg storage); the inputs equal git `4042946` blobs and
three active-source proofs agree. A preliminary focused run was terminated after its
mocked fixture stranded a worker, with no original launch after it; it is retained and
is not a Demand failure. The coordinator's normal staged hook that committed `4042946`
ran35 tests on staged tree `80e16316`, the commit's tree (exit0, 33.479 s; `Ran 35
tests in 19.146s`, OK), a separate scope from strict35, r21's pre-attach31/32/32 and
staged failed28/passed28 and r20's staged26; no broad discovery reran and whole-suite
green stays unproved. All five disk floors pass; provider/account reversal and
independent stopped readbacks pass for eleven provider/marker archives and three
account files, and the new dependency is absent; historical atime/ctime limits
persist. The `639ab3e` Demand fix proposal stays unimplemented in this scope.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to R22). Final404's forwarding, delivery and the selected705 store pass
r21's uncounted pending last404 inside r17's held no-805 frontier within the zero-FSID
path counted once across owners; no805 send, retained right, later consumer or helper
wait return is measured, so nothing clears, and the copyout-space discrepancy joins no
failing original operation or backend, so nothing is new. R22 is stopped1/3 with no
budget reset. Next measure the selected stored reply right's actual table ownership,
liveness and later805 completion, preserving the final404 copyout-space attribution
discrepancy.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, red1684/44/16 and
its bounded audits, and every prior hold. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus
at normal speed (`fastMode:false`) per the dated user correction `a9630b1`, and
earlier fast-mode refresh receipts stay unchanged history.

## HID backboardd startup-recipe comparison context, 2026-10-29

Dated read-only context in the same reconciliation from metrics `5c909e5` (scope,
exclusions, routing context and entry HTML in the HID R15 section above). Commit
`3c7af4b` changes only the coordination note; it records no original-process result,
implementation or runtime advance.

Evidence: `.cache/evidence/coordinator-hid-startup-recipe-comparison-20261029/{report.md,comparison.json,coordinator-integration.json}`.
The integration receipt pins the report (`e43229aa`) and comparison (`6617ae66`). The
root checked the three historical log lines and both outputs without repeating the
full payload rehash; this refresh finds the three lines at their recorded line numbers
and rehashes all95 consulted inputs, with the two repository docs checked at git
`3c7af4b`.

Finding. Saved display r5 logs record original backboardd "startup complete" in all
three 2026-10-25 windows (199.553, 212.356 and207.698 s elapsed), and window3 joins
backboardd to its original mapped image. The ten installed kernel/loader payload
hashes equal the auxiliary's coherent8249ce4f lineage, and twelve plist/environment
reconstructions match, while three wrapper/command reconstructions and fresh
per-launch configuration provenance remain gaps. This supports the historical startup
diagnostic only: not full composition, configuration, host-service mapping, device or
filesystem equivalence, a Simulator boot, GUI acceptance or a causal diagnosis of R15.

Proposal and limits. The only supported control candidate is startup observer
placement: r5 attaches its observers after successful registration, while R15's parent
observer stops the mapped launchd_sim and enters GDB during startup. Deferring that
attachment until after registration is a future control question, after the active HID
R16 completes and under separate live-run authorization; no experiment, source change,
provider transfer or run follows from this audit.

Count decision: context only, zero new and zero cleared.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, red1684/44/16 and
its bounded audits, and every prior hold. Saved provider stops and the GLM small-task
restriction until2026-11-02T10:00Z persist; blocker-tree refreshes run on Claude Opus
at normal speed (`fastMode:false`) per the dated user correction `a9630b1`, and
earlier fast-mode refresh receipts stay unchanged history.

## HID auxiliary selected parent-operation coverage gap r16, 2026-10-29

Offline reconciliation from metrics `8007393` integrates, in commit order, HID R16
`f314b88`, kernel R23 `2d80be4` and display R16 `27837e6` (next sections). This fixed
owner scope ends at `27837e6`, committed 2026-10-29. The routing correction `a9630b1`
(Opus normal speed, `fastMode:false`) and the one-brief auxiliary permission `de01f86`
stay dated context. The registration-first HID R17 grant, the kernel R24 wake-entry
brief, the display R17 consumer grant and the FULLPATH receiving plan linked from
`f314b88` are proposed next work or context only, and the root's post-capture Next
updates and kernel review controls are observer corrections; none adds a count. The
coordination checkpoint `a9ba373`, the auxiliary R18 final result `ad8cb5a`, HID R17
(`39d2ba1`, `2b1b2c2`), kernel R24 (`9fa9297`), display R17, any later commit, their
outputs, returned but uncommitted owner work and uncommitted working-tree source are
outside it. The entry HTML SHA-256
`ca54672981145cc25f7c0732d7dd97029fde7a14b84aff36d078fd0049c988a3` equals the final
HTML recorded by the `8007393` refresh result; it is preserved read-only (mode0444) at
`.cache/large/coordinator-blocker-entry-8007393/entry.html`, with receipt
`.cache/evidence/coordinator-blocker-new-three-results-20261029-r1/entry-html-receipt.json`.
This is an offline evidence reconciliation at normal speed (`fastMode:false`), with no
original run or gate change. The distinct-runtime-obstacle rule is applied to each
owner result on its own.

Evidence: `.cache/evidence/display-backboardd-hid-parent-operation-20261029-r16/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-merge-receipt.json,returned-hashes.json,artifacts.json,owned.patch,qualification.json,measured-summary.json,readiness-receipt.json,pending-state-receipt.json,phase-attributed-events.json,census-proxy-absence.json,next-owned-brief.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The five changed sources equal the returned hashes, the review hashmap, the merge
receipt and git `f314b88`, and `owned.patch` matches the review diff hash. The
returned progress note (`93489f42`) differs from the committed note (`ec99f3d1`) only
by the root's post-capture Next update recorded in the merge receipt (attach-time
coverage replaced by the registration-first control); the report and manifests stay
unchanged. The merge receipt's eight staged hashes equal git `f314b88` and its four
review-artifact hashes rehash; the committed `docs/PORTING.md` row carries the
returned row's title and links with the root's plan-wording clarification. All303
review raw/receipt hashes and all303 `artifacts.json` entries rehash, and the
frozen14, R14 658 and R15 303 preserved sets report no mismatch. The working-tree HID
files differ (uncommitted later work) and are not read.

Measured, one fresh attempt on the auxiliary HID owner stops the round at1/3 after a
bounded absence. Readiness at monotonic54954.958104 and registration at54957.962637
precede hook arming at54959.719428 on authenticated parent25710 (two spawn and two
read slots); post-registration begins at55081.035418 and cleanup at55321.271986. The
registration command exits1 after123.072 s (not errno1 or an endpoint-find return),
both watchers expire at410 s and the controller exits1 after499.206 s. No selected
MediaToolbox pread64 (offset7230720, request256) entry, return or caller return, no
parent spawn-hook event and no proxy or backboardd candidate is recorded; the final
selected-read receipt at55443.877189 reports completed false, caller_done false and
pending null.

Limits. Mapping, authentication, stop and attach precede hook arming, so an operation
already pending before arming is not excluded; no blocking, latency, ordering or
causal precedence is inferred, and R15's clock correction still governs. SIGINT
delivery exits0 as a command but is not a prompt stop; GDB later stops on cleanup
SIGTERM, emits its final receipt and detaches. The cleanup snapshot (host dyld960331,
fd0 original libboringssl, RAX256, orig_rax-1) is an unpaired different operation, not
a substituted selected return. No parent LC_MAIN watch is installed in this mode, and
no original backboardd mapping, exec, main, startup, HID delivery or GUI follows.
Unregister1/unload0, watcher timeouts and zombies remain; the independent6816/6831
idle checks (ten hashes, provider6477baad, power3357922) prove idle resources, not
clean shutdown. The read-only XNU reference `bsd/kern/kern_exec.c:5322-5335` gives
static Darwin exec semantics only.

Grant and context. The root grants the R17 brief's distinct registration-first mode
within the same six paths, deferring the startup parent watcher, stop, memory read and
attachment until fresh genuine registration succeeds on unchanged composition; that is
preparation only, with no run in this scope. The FULLPATH plan linked from the same
coordination entry
(`.cache/evidence/coordinator-fullpath-next-receiving-plan-20261029/`) is context
only: the auxiliary nil directory result is not display r4's exact
attrlist/options/producer rejection, so it is neither display0x29 nor producer
evidence, and it grants no run, build, count or adapter change.

Qualification and hashes. Strict suite-v1 passes38 tests over16 exact inputs (zero
failures/errors/skips, 58.719 s) before attachment; its inputs equal git `f314b88`
blobs. Qualification1 (38 passes on a superseded10-byte wrapper assumption, relocated)
and preparation1 (5 focused) are retained, and the inherited R15 preparation1/2
failures stay. The coordinator's normal staged hook that committed `f314b88` ran38
tests on the commit's tree `c330a9cc` (exit0, 58.094 s; `Ran 38 tests in 48.164s`,
OK), a separate scope from strict38/16; no broad discovery reran. All disk floors
pass.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to R16). A bounded absence of the selected operation is no original
Apple operation passing or failing, so nothing is new; backboardd exec, main, startup
and the endpoint-find return stay unobserved, so nothing clears. R16 is stopped1/3,
R15 stays stopped1/3 and R14 exhausted3/3, with no budget reset. Next test fresh
genuine registration before startup parent stop/attachment, then attribute original
backboardd initialization and startup on the unchanged composition.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, the dated HID R16
and display R16 root Next updates and the kernel R23 post-capture review controls,
red1684/44/16 and its bounded audits, and every prior hold. Saved provider stops and
the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree refreshes
run on Claude Opus at normal speed (`fastMode:false`) per the dated user correction
`a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Kernel retained705 send-once point sample and postcapture controls r23, 2026-10-29

Second result in the same reconciliation from metrics `8007393` (scope, exclusions,
routing context and entry HTML in the HID R16 section above).

Evidence: `.cache/evidence/filesystem-identity-retained-right-805-20261029-r23/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-controls-resolution.json,coordinator-controls-preimage.json,returned-hashes.json,owned.diff,finalization.json,selected-records.json,qualified-inputs.json,manifest.json,next-owned-brief.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The seven changed paths equal the returned hashes, the review hashmap and the preimage
receipt; four (bootstrap observer, Demand observer and test, runner) equal git
`2d80be4`, while the receiver, its test and the progress note differ only by the
root's post-capture controls. `coordinator-controls-resolution.json` pins the original
review (`488ef9d5`, ready:false), resolves F1 (generation-mismatch selection
classification and control) and F2 (negative-index refusal and control), records
postcapture true, live replay false and original qualification unchanged, and its
nine-path hashmap equals git `2d80be4`; the two pre-control files preserved read-only
under `.cache/large/coordinator-kernel-r23-review-controls-20261029/preimage` rehash
to the review hashes. The two unchanged granted tests equal git `4042946` and
`2d80be4`. All228 raw,40 receipt,16 evidence and10 retained-source hashes rehash;
the13 repository sources equal git `2d80be4`, the preimage or (two docs) git
`3c7af4b`. All40 finalization receipts and their80 streams rehash. The committed
PORTING row carries the returned row's title and links with the root's post-capture
wording.

Measured, one distinct original attempt on xsim-native (frozen8f06def6,
server71be144d) stops the round at1/3. Fresh helper705 ordinal45 reaches original
launchd_sim79/birth5562989 (ipc_space102208154176960). At the stopped store readback
(UNIX1793305097.697) table index38 holds name9739 with generation11 equal to its name
generation, type4 (send-once), urefs1 and object102208154158576 with io_bits0x80000000
(active), equal to this copyout's local reply object; two identical reads give a
stable sample while the consumer is stopped. Operation35/output0 and wrapper/handler
-305 repeat. Fresh final404 forwarding stays distinct: helper125's ordinal29 copies
out in task181's space, 181 forwards ordinal43 into host39, then504 ordinal44 and705
ordinal45 follow.

Limits. The server IPC lock is not held, so this is a point sample, not continuous
liveness or consumption. No later completion consumer,805 producer or server send,
helper705 return or launch_sim_waitpid return is captured; armed805 sites are not an
executed producer. The exact helper SIGALRM time is unmeasured: the store falls
between the helper's last event (1793305096.377) and its terminal-output publication
(1793305145.394), before cleanup (1793305241.280), so its order against the alarm is
unproved, and the historical Demand callback and its cause stay unproved. The parent
window is145/outer160 and ends124 without final detach; helper SIGALRM is not detach.
No backend failure or repair is assigned. The read-only XNU reference
`osfmk/ipc/ipc_entry.h:141-156` gives reference layout only.

Qualification and hashes. Frozen final suite-v1 passes36 tests over13 exact inputs
before attachment, with three matching active proofs; those inputs are the pre-control
sources (receiver `d2ef3bf7`, equal to the preimage) and equal git `2d80be4`
elsewhere. Preparation1's integer-group failure, the first final36's zero-body
receiver failures and retirement35 are retained. The F1/F2 controls were added after
capture and are not covered by that qualification: the coordinator's normal staged
hook that committed `2d80be4` ran36 tests on the commit's tree `49434a84` (exit0,
27.264 s; `Ran 36 tests in 17.793s`, OK), a separate scope from the frozen
pre-attach36 and every failed preparation, and any future attachment needs fresh
strict qualification. No broad discovery reran; red1684/44/16 stays. All five disk
floors pass, and eleven provider/marker and three account readbacks pass with the
owner stopped; timestamp limits persist.

Count decision: zero new and zero cleared. The `Blocker:` line is unchanged (Evidence
and Next move to R23). The point sample passes r22's stored reply name inside r17's
held no-805 frontier within the zero-FSID path counted once across owners, but no805
send, later consumer or helper wait return is measured, so nothing clears; the review
controls are observer corrections and the forwarding/copyout attribution assigns no
backend defect, so nothing is new. R23 is stopped1/3, R22 stopped1/3 and R21/R19
closed3/3, with no budget reset. The root-granted R24 wake-entry/caller brief is
proposed next work only. Next measure the selected send-once right's later consumer
and805 completion relative to exact helper termination.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, the dated HID R16
and display R16 root Next updates and the kernel R23 post-capture review controls,
red1684/44/16 and its bounded audits, and every prior hold. Saved provider stops and
the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree refreshes
run on Claude Opus at normal speed (`fastMode:false`) per the dated user correction
`a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.

## Display diagnosticd lookup transport0 and API3 return r16, 2026-10-29

Third result in the same reconciliation from metrics `8007393` (scope, exclusions,
routing context and entry HTML in the HID R16 section above).

Evidence: `.cache/evidence/display-pending-lookup-name-wire-20261029-r16/{report.md,coordinator-review.json,coordination-addendum.md,coordinator-integration.json,returned-hashes.json,exact-hashes.json,fresh-join-matrix.json,source2-verification.json,measurement-summary.json,independent-final-verification.json,next-owned-brief.md,coordinator-staged-hook.json,coordinator-staged-hook.stdout,coordinator-staged-hook.stderr}`.
The observer and test equal the returned hashes, the review hashmap, the integration
receipt and git `27837e6`. The returned progress note (`94a0f85c`) differs from the
committed note (`17855b22`) only by the root's Next update recorded in
`coordinator-integration.json` (authenticating the status3 receiver/producer replaced
by first joining the executed internal reply and error getter); the integration pins
the review (`4b5c7e5b`), its five-path hashmap equals git `27837e6`, and the committed
PORTING row equals `porting-gate-row.md`. The four returned evidence, three output
and95 existing-evidence hashes and the80 frozen qualification inputs of both599-file
generations rehash. Of148 large receipts147 rehash;
`run2/accepted-restored/ownership/ownership.json` was rewritten at22:49:43, after the
commit, in the accepted-restored owner directory, so it is recorded with both hashes
and not pinned. The post-commit `coordinator-r17-dispatch-status.txt` is later
dispatch work and is not pinned.

Measured, two launcher attempts on xsim-display. Attempt1 has no authenticated lsd
attachment because the new flag was not forwarded, and is explicitly stopped and
restored; attempt2 uses the existing forwarded database-bootstrap gate. Fresh original
lsd26529/birth5610260, after the selected builder call site, enters authenticated
libxpc0x3862 with the ASCII name com.apple.diagnosticd (type7, handle0,
lookup-handle0, flags0, routine804). At the authenticated lower mach_msg call0x242a6
it sends172 bytes and receives108 in the same buffer on the same thread; transport
EAX0 is distinct from the bootstrap/API EAX3 and the endpoint EAX3, and the caller
reply-out stays null. The entry name plus NUL equals the request bytes at offset100.
The call returns to its validated saved continuation0x23488 39.238 s before cleanup,
with68 events,70 mapped validations and observer error null.

Limits. Raw byte equality is not an XPC decode: no XPC name encoding, reply dictionary
or error is decoded, and the port and Boolean outputs are invalid for status3. No
receiver, namespace, translation, byref, port transfer or delivery is joined, no
internal error getter or producer of status3 is measured, and the builder observation
stays a call site with no callee entry or installation causality; no installation
lookup, demand or installd birth is observed. Both controllers stop by authenticated
SIGTERM, not natural daemon exit, and whole-controller observation stays false with
the24-frame engine. Both automatic restorations and the corrected independent3
verification pass (supervisor26854/server26863, ten providers,687 assets, retained
bridge3620498); the independent1/2 refusals for missing copied receipts are retained,
three managed removal errors persist and both observer cleanup lists are empty. The
read-only XNU reference `osfmk/mach/message.h:1452-1459` gives the mach_msg contract
only.

Qualification and hashes. Frozen suite-v1 passes126 tests on generation source before
attempt1 (78.939 s) and127 on source2 before attempt2 (76.265 s), zero
failures/errors/skips; preparation fixture failures and the source-copy refusal are
retained. The coordinator's normal staged hook that committed `27837e6` ran131 tests
on the commit's tree `fcb1d027` (exit0, 99.173 s; `Ran 131 tests in 89.172s`, OK),
separate from the pre-attach126/127, r15's frozen125x2 and normal129. Full discovery
is not rerun: red1684/44/16 stays with the bounded `9c2a461` classification.

Count decision: zero new and zero cleared. The `Blocker:` line changes from a pending
XPC pipe wait to the diagnosticd lookup returning API status3 after Mach transport
succeeds, with its receiver and cause unobserved. That is a narrower diagnosis of the
same uncounted wait after the builder call site: status3 has no authenticated
receiver, producer, error getter or installation-activation join, unlike the counted
`80ebb11` adapter rejection, so nothing is new. The call returning shows the wait was
not a hang, but that wait was never counted, and installation lookup and the held
directory enumeration remain, so nothing clears and `80ebb11` stays open. The
root-granted R17 consumer join is proposed next work only. Next join the executed
internal interface reply and error getter to the diagnosticd lookup return before
assigning its receiver or producer.

Counts remain75 new,63 cleared,12 remaining across18 daily rows; October29 has one new
and one clear, GUI0/4. Preserve zero FSID, retained -13, FILEID/PARENTID, both bv1p
receiving holds, the r10 eleven-versus-ten, r11 timeout130 and r17 guest47
corrections, the full-suite baseline correction, the display r12 returned-hash-count
correction, the dated r21 hook-retry wording correction, the dated HID R15 clock,
display R15 call-site and kernel R22 helper-termination corrections, the dated HID R16
and display R16 root Next updates and the kernel R23 post-capture review controls,
red1684/44/16 and its bounded audits, and every prior hold. Saved provider stops and
the GLM small-task restriction until2026-11-02T10:00Z persist; blocker-tree refreshes
run on Claude Opus at normal speed (`fastMode:false`) per the dated user correction
`a9630b1`, and earlier fast-mode refresh receipts stay unchanged history.
