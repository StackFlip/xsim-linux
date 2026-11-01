# Held and unverified blockers: why each is not counted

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

## Reconciled through 3b44fa0, 2026-11-01

Current totals:80 new/70 cleared/10 remaining;21 daily rows; GUI0/4. The tables below preserve their dated October30 statements. Current qualifications:

- `kernrecv`: R46 now measures native table/CSI/VolumeID; R53 actual bulk EOF, R55 authored records and R56 genuine runtime records pass in their scoped diagnostic views. This never-counted duplicate adds no clear; unprojected catalog traversal remains unmeasured.
- `enum45` and `auxreturn`: the counted options rejection is passed in native R49, followed by separately measured directory repairs. These are not bootstrap/auxiliary receiving results; retain the duplicate guard without claiming their lower producers equal the native tuple. Auxiliary R37 is static preparation with zero original loads.
- `hidparent`: later R44/R45 genuine dispatch calls and R46 compositor progress in Qt are component successes. R47 still has no completed Home Screen/application UI; service lookup/enumeration failures and sampled receive are not causally joined. R48's filtered preservation does not advance that frontier.
- `/private/preboot` ENOENT (bootstrap R6/native R47) remains within the resource investigation with no registration cause joined; historical FILEID/PARENTID receiving is still unverified. Both `bvpaths` and `logdkill` retain their original limits.
- Four stale cards remain: `udata` unobserved; `hidwake` answered-no only for SIGTERM teardown; `senddead` unobserved before SFB maps, r2 attempts3/3 closed, genuine simulator-parent round queued; `wpeperm` unchanged. No new stale failure or clear is inferred.
- `r8panic` remains a duplicate of `sem`, as decided by the user November1. Whether October26's recurrence reopens the bounded v80 clear is explicitly undecided; retain the recorded count and duplicate edge.

See [current count decisions](blocker-ledger.md#count-decisions-through-3b44fa0) for separate preparation/component classifications and report pointers. Evidence and nonbrowser validation: `.cache/evidence/coordinator-blockers-20261101-r1/`. All uncommitted owner and rule-8 changes are excluded.

## Historical dated inventory

Written 2026-10-30 from the blocker tree (`.cache/visuals/blocker-tree.html`,
refreshed 2026-10-30 11:19), `docs/metrics/current-blockers.md` and
`docs/metrics/blocker-ledger.md`. Dated claims; add a new line when a status
changes, do not rewrite the old one.

Definitions used by the tree:

- **held**: a measured failure refused its own ledger line because either
  (a) it may be the same obstacle as one already counted and equality or
  distinctness is unproved (duplicate guard), or (b) no failing operation in
  an original Apple process has been joined to the symptom.
- **unverified (stale)**: a node marked cleared earlier whose clearing
  evidence the 2026-10-28 review found to be an authored probe, not an
  original process. It keeps its cleared count and carries one queued
  re-measurement question.

## Held (6)

| Tree id | Title | Owner | Why held (as of 2026-10-30) | What resolves it |
| --- | --- | --- | --- | --- |
| `enum45` | Directory enumeration Cocoa256 / POSIX45 | bootstrap | Duplicate guard against open `dirfailure` (80ebb11): same `var/db/lsd` path and errno 45, no matched options/attrlist/backend tuple. | Merges into or splits from `dirfailure` once that producer is joined. No independent action. |
| `auxreturn` | Aux lsd directory options 0x29 rejected, errno 45 | kernel aux | Same symptom as `dirfailure` on the auxiliary container; R36 has static producer candidates only, no original. | Same as `enum45`. |
| `kernrecv` | Native enumeration -13 / count -1 | kernel | Explicit duplicate of bootstrap's count failure reproduced in the native namespace; bootstrap R5 (7b6cd74) not imported there. | Import R5 into the native composition, re-measure. Follows bootstrap. |
| `bvpaths` | Two later bv1p-path preparations fail | bootstrap receiving | Parent `mountattrs` cleared on the primary path; the two later requests return -1 with zero buffers and no proved distinct lower cause. | Sample those two requests' producer in the next bootstrap lsd run (the same run `fileids` needs). |
| `logdkill` | r46 logd and parent SIGKILL | bootstrap | Sender unknown; a SIGKILL without a sender is not a failing operation. Dated 2026-10-25, nothing built on it. | Rerun r46's configuration under the shutdown-lifecycle observer, or leave parked. |
| `hidparent` | Aux HID backboardd main-thread recvmsg wait | display aux HID | Never-counted startup scope: 40 rounds of narrowing, latest a sampled recvmsg/semaphore/kevent wait with no completed syscall joined. | Live display-aux workstream, not a verification item. |

## Unverified (4)

| Tree id | Title | Owner | Queued question | Cost |
| --- | --- | --- | --- | --- |
| `udata` | backboardd SIGSEGV in `__dispatch_kevent_mach_msg_recv` (udata owner 0) | bootstrap | 2026-10-31 attempt2: **unobserved**, 440 records/51 receives but no disabled DISPATCH2 delete/ack/receive tuple; deletes0x196/0x186 include EV_ENABLE. | Capture the missing lifetime; [attempt2 evidence](../../.cache/evidence/bootstrap-udata-hidwake-verify-20261030-r1/attempt-2-report.md). |
| `hidwake` | NULL-port Close SIGSEGV in IONotificationPortSetDispatchQueue | display | 2026-10-31 bootstrap attempt2: **answered-no for Close during SIGTERM teardown**, all five IOKit sites armed through exit; no HID release/destroy either. Clean release path remains unobserved; no general clearing claim. | Exercise a clean release before claiming Close safety; [attempt2 evidence](../../.cache/evidence/bootstrap-udata-hidwake-verify-20261030-r1/attempt-2-report.md). |
| `senddead` | Send-dead source callbacks | display | Registration/handler unobserved in 2026-10-31 r2: original backboardd exits78 at the runtime host initializer’s parent-endpoint lookup before SFB loads; authored probe alone remains passed. | Replay in the genuine simulator-parent lifecycle; [r2 evidence](../../.cache/evidence/display-senddead-verify-20261031-r2/report.md). |
| `wpeperm` | v26 WATCHPORTS EPERM | kernel aux | Does the unchanged exec still return 1, and from which branch? Two attempts (2026-10-28 replay, 18d9851 fixture) ended before an original executable. | Third attempt with the existing fixture. |

## Duplicates (1)

A duplicate is the same obstacle as a counted blocker. It is linked to that
blocker in the tree (`dupOf`, dotted "same obstacle" edge) and adds no count.

| Tree id | Title | Owner | History | Duplicate of |
| --- | --- | --- | --- | --- |
| `r8panic` | Display r8 semaphore panic | display | Was held as "not proved distinct from the counted `semaphore_block` panic" (ledger line 1277). **Reviewed 2026-10-30 (read-only, claude-opus-5-5): same obstacle.** Both records print the identical `"semaphore_block\n"@…/duct-tape/xnu/osfmk/kern/sync_sema.c:635` line and exit SIGABRT; the fields that could split them (raw wait result, immediate caller, triggering request) are absent from both, so no later measurement can separate them. Differences are environment only (server `61ce632a` vs `f6a7f7d9`, composition, workload phase). Note: `semaphore.c:50` is a different, uncounted panic from 2026-10-22 (ledger 1041-1043), not the counted one. Report: `.cache/evidence/display-r8-panic-identity-review-20261030/report.md`. **2026-11-01: user decision, marked duplicate**; tree has `"s":"dup","dupOf":"sem"`. Still open on `sem`: does this 2026-10-26 recurrence reopen the v80 clear? | `sem` (counted semaphore_block panic) |

## Recommended order, 2026-10-30

1. `r8panic` record comparison (no run).
2. `udata` + `hidwake` in one bootstrap backboardd run with both observers.
3. `senddead` in one original SFB run.
4. `bvpaths` rides on bootstrap's next `fileids` run.
5. `wpeperm` third attempt.
6. `enum45`, `auxreturn`, `kernrecv`: review-only once `dirfailure` joins its producer.
7. `logdkill` parked; `hidparent` is live work.

Numbers do not change from 1-5 unless a stale node fails on re-measurement
(then +1 new). The value is confidence in the 64 cleared.


## Status of the 2026-10-30 order, as of 2026-11-01

1. `r8panic`: duplicate of `sem`, decided 2026-11-01 (no run).
2. `udata` unobserved, `hidwake` answered-no for SIGTERM teardown: commit 1a9d014, attempt 2 of 3.
3. `senddead` unobserved, 3/3 attempts used (backboardd exits 78 before SFB loads): 56ab3d7, db877ba. The next round is queued in `docs/coordination-2026-11-01.md`.
