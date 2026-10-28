# Current blocker index

This is the authoritative short index of current work as of 2026-10-28. Read
[PORTING](../PORTING.md) for gate history, ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
69 new minus 60 cleared, or 9 remaining. It is not a count of the rows here.
October 26 records one new obstacle and two measured clears; the later -43
producer and r8 panic identity remain uncounted pending distinctness. This
administrative reconciliation adds no original runtime round.

Latest completed discovery on immutable `6d54399` plus its executed validation
wrapper/test runs1122 tests:1121 pass, one failure, zero errors/skips, exit1,
953.346seconds. The matching-caller numeric-proof fixture misses its ready marker
within the unchanged three-second deadline. Passive diagnosis strongly implicates
pre-publication fsync latency; the exact historical syscall remains unrecorded.
All4316 exported inputs are stable, with1044 committed files and two explicit
validation overrides. Ten providers and retained auxiliary owner state match;
aux is restored stopped. A later reporting-only parser correction passes nine
wrapper tests and is not a full-suite replay. See
[validation scope](../observer-suite-diagnosis-20261028.md#committed-6d54399-synthetic-full-validation-after-cdb4944)
and `.cache/evidence/native-stable-full-suite-20261028-r2/report.md`.
The passing narrow replays do not change that full-run failure. Readiness evidence
and the completed durability-contract review are in
`.cache/evidence/numeric-proof-readiness-20261028-r1/report.md`.
The live-rendezvous contract supports removing only the helper's publication
fsync;20 affected tests pass, with all current identity/atomic-publication checks
and deadlines preserved. No frozen runtime helper is replaced or held stop lifted.
See [publication correction](../observer-suite-diagnosis-20261028.md#live-gate-publication-correction).
A complete new immutable-source validation is still required.

The earlier1040-pass `6f13efe` export remains its separate historical scope.
Interrupted mutable-tree discoveries remain incomplete. Read-only diagnosis of
the nine host signal-status failures led to cdb4944's explicit host/container
status correction, whose29 affected checks pass. Later live owner changes have
separate affected checks and are excluded from the complete `6d54399` scope.

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original lsd MountInfoPrepare fails after a nested mount-attribute request returns-1; lower syscall/errno remain unmeasured. | _FileCacheInit actually zeroes272 bytes of the selected attributes. MountInfoPrepare gets FSID0; getmntinfo_r_np returns48 entries, and storage matches row40's2168 bytes for runtime26-mount exactly among four FSID0 rows. Nested filtered request asks common0x80000200/volume0xc0062000/other masks0/options9/capacity904 and returns signed-1 with zero buffer unchanged. MountInfoPrepare returns false/null and skips the mount-ID store; constructor receives initialized zero. Errno is not measured, and-1 is not errno1 or proof of ENOTSUP. Frozen nine-file handoff415d35c13ecc4320938d2470a5c0739c79e5ac72587cbf83f788bb65188c1729 verifies read-only.22 qualifications/64 affected checks pass. Both binds reverse; accepted3938175/start3529093 passes settled32/independent checks; candidate3937750/start3463121 remains zombie. Preserve original-command130/outer1 and partial-copy limits. Evidence: `.cache/evidence/bootstrap-mount-info-prepare-20261028-r1/report.md`. Next: attribute that exact request to raw lower return and errno. |
| Auxiliary original lsd waits receive-only after the genuine launchctl spawn/wait completes; corrected attributes remain unmeasured. | Unchanged replay records spawn0/PID38/wait0/status0 in106.77seconds. Attempt1 measures helper SIGALRM14 while parent/launchctl survive; no persistent wait defect or staging repair is proved. Notifyd sends to launchctl and ID1023 transport returns0 with56-byte copyout. Earlier service lookup/handler remain unsampled. Authenticated lsd128 waits options0x700420e/send0/receive16384; preceding send/resource/registration are unmeasured. Ten focused tests pass. Ten historical providers/census restore and aux stops; device bytes/metadata restore with changed inodes, while old stale manifest entries remain unchanged. Evidence: `.cache/evidence/native-launchctl-wait-20261028-r1/report.md`. Bootstrap has now received the raw-platform diagnostic below; original auxiliary resource consumption remains unmeasured. |
| Original display system manager exits78 after injected initialization1102, leaving lsd waiting for its container reply before check-in. | Original manager7951/birth3452108 executes exactly selector1, logs endpoint lookup1102/ready_mask0 and calls exit_group78 before cleanup. A later manager lifetime is separate. Lsd7917's268-byte request sends with Mach0 and its receive-only wait on0x1203 remains pending through cleanup, over86seconds after that natural exit; no container result/check-in/mapdb acquisition follows. Manager-only selector0 is now justified, not yet measured. Qualification19, controller/client/owned18 and extended observer8 pass. Only observation bounds extend; helper deadlines remain20/140/25, and this round's helper1 is timeout. All transactions reverse; accepted8099/server8107/start3486008 verifies providers/assets/accounts/bridge/data/Mach/census. Candidate cleanup misses its deadline, then retains ownership through ECHILD. Evidence: `.cache/evidence/display-container-manager-startup-20261028-r1/report.md`. Next: measure the exact one-job manager0 comparison and selected reply. |

Bootstrap has received the frozen raw-platform diagnostic
`c2b8c013e81652042df7d06f41904eae8cf39dfffd7193ae34d946bf2999dcfe`
as complete composition800519f41d4518ce59237187e47c9b6b52e1530a6235a98aef82e7d9630c5e9a.
The original managers measure raw-45 and continue, without a fabricated platform
backend or change to corrected filesystem/signing semantics. The earlier aux
attempt never reached flavor30. Both scopes remain recorded in
`.cache/evidence/native-proc-platform-trace-20261028-r1/report.md` and
`.cache/evidence/bootstrap-platform-return-20261028-r1/report.md`.

## Deferred measurements

After an owner's current round, take its next queued question unless that owner
has a higher-priority original-process advance.

- **Display (`xsim-display`), HID teardown Close:** does original backboardd's
  natural teardown execute the diagnosed Close call, or another release path?
  Capture caller, argument and return without injecting the invalid NULL call.
  [Ledger stale review](blocker-ledger.md#hid-runloop-wake--notification-port-sigsegv).
- **Display (`xsim-display`), SFB send-dead handlers:** does original SFB execute
  its registration and send-dead handlers? Capture actual handler entries/results.
  [Ledger stale review](blocker-ledger.md#send-dead-source-callbacks).
- **Kernel auxiliary (`xsim-native-aux`), WATCHPORTS:** does the unchanged
  five-watch exec reproduce public result `1`, and which branch returns it?
  [Ledger stale review](blocker-ledger.md#unexplained-v26-watchports-eperm).
  The2026-10-28 replay yields no public result within its bound; identify the
  fixture's current wait before attributing the historical branch. It remains
  Unverified: `.cache/evidence/native-watchports-stale-20261028-r1/report.md`.
  The next unchanged fixture reaches public spawn0/requested_count5 but lacks
  its child's exec/reexec report. This component result does not identify the
  historical result1 branch or clear an original executable. See
  `.cache/evidence/native-watchports-wait-20261028-r1/report.md`.
- **Bootstrap (`xsim-bootstrap`), backboardd unote lifetime:** does original
  backboardd retain its owner through disabled-DISPATCH2 deletion and terminal
  acknowledgement? Capture the matching delete/delivery/receive lifetime.
  [Ledger stale review](blocker-ledger.md#backboardd-zero-owner-unote-receive-sigsegv).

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

## Passed scopes and remaining limits

- SQLite r38 passes WAL initialization; r40 passes both cleanup DELETE statements,
  BEGIN and the application-state SELECT. Evidence is
  `.cache/evidence/bootstrap-sqlite-wal-20261025-r38/wal-result.json` and
  `.cache/evidence/bootstrap-sqlite-delete-20261025-r40/report.md`. R33/r36 SQLite
  narratives are historical. The current downstream dependency is r41 above.
- Display r5 measures original SpringBoard `stateControl` nonnull on its coherent
  power-bridge composition, with a successful six-byte memory-entry export.
  Evidence is `.cache/evidence/display-state-control-20261025-r5/report.md`.
  The lsd job is omitted in that window; the later application-list exception
  overlaps teardown. This passes the scoped getter, not clean post-getter startup
  or the precise historical startupInterfaceOrientation caller. Earlier nil
  getters and display r2's older-provider unsupported result remain history.
- Bootstrap r47 passes two normal bounded six-job shutdown/relaunch windows with
  all actual child waits and parent raw status 0 on retained composition 85fc6aad.
  Evidence is `.cache/evidence/bootstrap-shutdown-tail-20261025-r47/report.md`.
  Its third extended-hold diagnostic is separate. R46's genuine logd/parent
  SIGKILL statuses and their unknown cause remain unresolved. Preserve the
  passing lifecycle controls; no standalone shutdown assignment remains.
- Display r7 receives ordinary/timed OFD support and measures original WAL
  ROW/DONE, both cleanup DELETE DONE results and two successful timed locks.
  Evidence is `.cache/evidence/display-ofd-receiving-20261026-r7/report.md`.
  This is the already implemented bootstrap scope received on display, not an
  additional historical blocker clear. Its later getter/FrontBoard return and
  first sustained following failure remain unmeasured; r8 owns that next target.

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

## Assignment order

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
