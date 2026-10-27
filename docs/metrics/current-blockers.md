# Current blocker index

This is the authoritative short index of current work as of 2026-10-27. Read
[PORTING](../PORTING.md) for gate history, ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
69 new minus 60 cleared, or 9 remaining. It is not a count of the rows here.
October 26 records one new obstacle and two measured clears; the later -43
producer and r8 panic identity remain uncounted pending distinctness. This
administrative reconciliation adds no original runtime round.

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original launchd_sim's operation-4 domain policy callback returns EPERM (1) for the genuine launchctl-start request — its audit-token EUID word 0 differs from the receiver's getuid() 1000 — so the MIG704 handler encodes 0xc001 and replies directly without spawning lsd. | Latest r57 corrected-caller window closes 1/1 before GO: the numeric wrapper verifies Darwin UID/GID1000 with Linux root unchanged, but the helper publishes `ready` as Linux owner0 inside the owner1000 gate, and strict authentication refuses. Zero corrected original start requests, policy/getuid-binding results or lsd startup are captured. Original blocker remains; metrics have no delta. Four focused suite-v1 tests pass, with the dual-credential publication gap recorded; exact938 full-suite proof is reused on unchanged tracked source. Accepted85fc6aad/r45/v83, server3809632/start7769871, ten hashes/72assets/full22inventory and no originals/tracers are verified after separately retained transient hostlaunchctl refusals. R57, r56 and r54 are closed; old budgets stay byte-identical. Next is separately scoped genuine helper publication/component proof, with new explicit authority required for any original repeat. See `.cache/evidence/bootstrap-matching-caller-live-20261027-r57/report.md`. R56's explicitly authorized single receiver window (1/1 closed, no replay; r54 stays 3/3 unchanged) measured the selected branch on original launchd_sim `8ec3fd55`: callback result 1 at handler site 0x100027090 with `test/jz/or 0xC000` bytes, audit words euid0/uid0/pid23, capability probe 0, receiver getuid 1000, domain uid 1000, a 36-byte reply id 804 retcode 0xc001 with output PID null; import 0x100027241 and dispatch 0x100027279 not reached; no lsd started (helper exit 78, outer 1/PID -1). GLM7 finalization accounts the three in-round strict-owner refusals as the transient host launchctl bootstrap startup member; the unchanged strict check now passes on restored server 2603670/start 7080333 with 72 assets, the full equal 22-entry inventory and candidate b54p zombie retained. The focused observer test passes; the 935-test zero-skip full suite and qualification-r2 are reused unchanged. The setne-to-return micro-step awaits offline same-image verification; any live remeasure needs new explicit authorization via T3 Code's question tool. See `.cache/evidence/bootstrap-spawn-receiver-20261027-r56/measurement-summary.json` and `glm7-finalization-20261027-r1/`. R55 actual r54 attempt-3 is now3/3closed. A complete qualified same-invocation capture records lookup0, successful mmap, bridge raw0xc001 and outer1/PID-1; no original lsd execution or post-resource measurement is observed. Nested owner/PID authentication and clean detach pass. Accepted85fc6aad/r45/v83 is restored; settled strict owner, ten hashes,72assets and22inventory entries pass. No numerical metric delta, downstream promotion, fourth window or replay follows. See `.cache/evidence/bootstrap-lsd-live-start-20261027-r55/measurement-summary.json`. Historical r53/r54 records follow. R53 measured common-mask raw-22 causing the earlier registration-50; kernel01e0cf3/provider4e946c65 then measured raw0/196bytes, resource true/error0 and a nonnull volume node. Reviewed sender252b3db0/commit9faec39 resolves the separate short-buffer contract. R54 is now 2/3 closed with all releases consumed. The second original capture again records genuine default-stdio launch_sim_spawn return1/PID-1/helper78, then the controller refuses differing helper/observer PID namespaces before observer attachment. No lsd/resource execution, inner-return producer, errno interpretation or metadata regression is established. Receiver6ae15b23/b54p remains held; accepted 85fc6aad/r45 is restored. Current restored strict-owner authentication PASS and full 22-entry inventory retain the same server/providers/72 assets; the historical host launchctl is absent, without a recovered terminal wait or exit cause. Resolver correction preparation independently PASSes only its scoped closure: exact five-file diff, 896 unchanged sources, 45 qualification/98 consumer/907 full-suite tests with zero skips. Required staged-hook and fresh read-only owner/census/inventory checkpoint receipts are under `.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/mount-resolver-correction-20261027-r1/checkpoint-r1/`. Subsequent helper preparation had an actual Codex filter rejection; Claude was skipped by the documented diagnostic-class rule, with no Claude rejection. GLM6 completed the unchanged brief on opencode/zai-coding-plan/glm-5.3, variant high, from 01:31:00.443 to 01:55:49.794 UTC in 1489.351 seconds. Nominal even Go switched to actual Z.ai under the final off-peak rule; eligibility follows the last known capacity stop, with no new quota event. Before: UNKNOWN, after: UNKNOWN; next actual GLM is 7. GLM6's reported prepared/frozen PASS remains evidence-only history. Final Fable 5.1 re-review r2 independently closes F5/F6 within preparation, with F1/F2/F3/F4/F7/F8 inherited unchanged; prior blocked capsules remain blocked history. The final exact five source/test paths are checkpointed without byte changes. All 941 reviewed source hashes match; the clean 933-test zero-skip full-suite receipt is reused. The inner six-test qualification covers 45 synthetic controls, nine complete and 36 intended nonzero; inherited child-binding scope is three successes and 18 refusals. Timeshift wrapper failures and the genuine clean fourth-run canonical-symlink provenance remain retained. Separate registration-observer errors and fault events without a thread conservatively yield incomplete captures. Final correction, exact hashes, authorization accounting, required hook and fresh sampled owner checks are recorded in `final-reviewed-preparation-checkpoint-20261027-r1/` and current coordination. Fable calls 1 and 2 are consumed at high effort within the medium-high preference; one of the three authorized calls remains reserved, with no new task authorized here. General provider/mechanism stops and the actual Codex filter remain binding; GLM next 7 and route/readings stay fixed. No new GLM delta is integrated. At the earlier GLM6 administrative checkpoint, all six source files and 925 source hashes matched the retained 77-test qualification, 21 child controls and 927-test zero-skip full-suite receipt, reused without another test run. Source/helper/capsule snapshot hashes, route/timing and fresh read-only strict-owner/census/full 22-entry inventory/bridge/candidate samples are in `glm6-route-outcome-20261027-r1/` under the r54 root. The frozen root remains unchanged; no runtime advance or activation is accepted. R54 remains 2/3 closed, all releases consumed and the final slot held. No third release, replay, blocker clear or numerical metric change follows. The later-43 producer is unjoined and tolerated inner ENOENTs establish no cause. See `.cache/evidence/bootstrap-lsd-post-getattrlist-20261026-r54/attempt-2-baseline-correction/release-execution/closed-result.json`, `postrestore-owner-auth-20261027-r1/result.json` and `mount-resolver-correction-20261027-r1/independent-review-r1/review.json` under that r54 evidence root, plus [current coordination](../coordination-2026-10-27.md). No carrier replay or automatic display promotion follows. |
| Auxiliary original lsd accepts its system-container path, then its user-container endpoint lookup returns 3 and seven XPC requests return connection-invalid. | Independent runtime review accepts the client return and tolerated extension78 on corrected snapshot `a4dd62c9`, plus the absent original user-manager job. Missing-job causation and a direct launchd error reply remain inferences because the combined lookup return does not reveal its error dictionary. Seven Mach receives return 268451846; their causal role is unknown. SIGABRT delivery/death are observed, but lsd's terminal wait and whole-window lifetime remain unproved. See `.cache/evidence/coordinator-resume-20261026/lsd-runtime-review-result.json`. Bootstrap r52 has since measured a bounded client path exchange after genuine job staging; its independent review permits local registration measurement, with the external API caller return still uncaptured. Automatic promotion remains blocked; the old wrong-cdhash snapshot `3b3a6ed7` stays rejected, and two auxiliary windows remain auxiliary-owned. |
| Original SpringBoard's installed-application lookup returns nil on the r9 diagnostic composition without lsd; genuine application registration and lookup remain unproved. | R9's3/3 windows are closed. Its paired getter/FrontBoard/nil events pass review; READY-only/censored recorder evidence leaves r8's semaphore cause unresolved. Display r10's first limited no-UI canary loaded genuine lsd and preserved fresh ACCEPT/binding evidence, but an inherited IOSurface-dependent helper failed; its scoped status reply completed during cleanup and clears no observation gate. Baseline425701eb/display-ofd-r7-prefix, ten hashes/687 assets/Indigo and real bridge were restored, with four historical zombies preserved. Controller/subreaper/early-auth correction and original-plist staging are synthetic preparation only. New staging removes the forced RunAtLoad field and still needs a genuine child-manager trigger. One of three r10 slots is used; remaining slots have no release. See `.cache/evidence/display-lsd-receiving-20261026-r10/report.md` and `finite-controller-r2/` beneath it. Corrected reviewed sender plus local receiving and explicit coordinator release remain prerequisites. |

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
