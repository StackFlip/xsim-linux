# Current blocker index

This is the authoritative short index of current work through display result
`58bfae8` on 2026-10-29 and metrics checkpoint `132666d`, including owner
results `6370606`, `70bf2e4`, `54434f5`, auxiliary r2 `9447833` and kernel r2
`642f8e1`, plus auxiliary r3 `3f53b82`, display r2 `8c546ec` and committed kernel
parent-operation r3 `5dd7873` and auxiliary receive-owner r4 `cd7871c`, plus display directory-error r3 `58bfae8`.
Kernel bootstrap-request r4 `7b546aa` is committed but queued for the next refresh;
this output retains kernel `5dd7873`. Auxiliary receive-owner r5, display backend r4
and kernel helper-first-send r5 are live/uncommitted and excluded.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
74 new minus 63 cleared, or 11 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 clears
one. [The ledger](blocker-ledger.md#2026-10-28-cleared-2-new-5) records exact
identities and exclusions. Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, filesystem-provider
receiving qualification after launchd_sim's unidentified bootstrap request on kernel,
the actual userContainerURL return on auxiliary,
and the getattrlist backend producer for the authenticated directory failure before
registration on display.
These are separate measurement scopes, not four new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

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
Kernel bootstrap-request r4 `7b546aa` is committed but queued for the next refresh;
this output retains kernel `5dd7873`. Auxiliary receive-owner r5, display backend r4
and kernel helper-first-send r5 are live/uncommitted and excluded. Committed auxiliary r3 verifies 594 frozen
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

## Historical dispatch and integration scopes, 2026-10-28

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

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap's latest selected-URL getattrlist, open/statx, row40 getter/store and null constructor are measured in `.cache/evidence/bootstrap-stat-device-route-20261029-r1/report.md` (`84570a8`). Public getmntinfo interposition passes its scoped original entries, while stat-family dispatch for that URL remains unsampled. Kernel's descriptor registry is diagnostic and receiving-held: `.cache/evidence/native-filesystem-identity-20261029-r1/report.md` (`d49ccb6`). Its direct original lsd run reaches task_self_trap then times out without a selected filesystem request. Recipient-derived paired build `70bf2e4` is preparation. Kernel r2 `642f8e1` executes all46 public table rows and the packed12-byte FSID [1,91493] for an authored URL. Candidate8f06def6 remains receiving-unqualified. Original CSI selected-row copying, VolumeID and FSNode remain unmeasured. Host stat-family calls remain raw156; legacy statfs variants return ENOENT2, with private/extended APIs, other attachments and surviving clients across a real restart outside qualification. Committed parent-operation r3 `5dd7873` reuses the frozen candidate and fir5p. The public46-row component passes with packed12-byte FSID [1,3460063467] in a fresh server epoch; r2's [1,91493] is historical, not a stable identity across epochs. Original launchd_sim87/start2291707 checks in; the helper exits1 after122.150933s with no observed lsd child. Replay2 captures five threads87/118/119/124/125. Main's dispatch/teardown frames are consistent with dispatch_main; event-manager thread119 joins successful operation58 signal and60 wait RPC replies. No sampled initialization caller or failing semaphore backend is established. Attachment is timed12seconds after helper invocation, without acknowledged bootstrap receipt. Payload, destination and original callback entry/return remain unidentified; helper exit1 is not an original API return. Bounded frame-pointer PCs and nearest candidate symbols do not authenticate mapped bytes at every frame; virtual-path hashing fails ENOENT and mapped-provider-hashes.json is empty. Namespace warning and first attach timeout124 remain limits. Eight runner/two final synthetic checks pass, five returned hashes/report verify; full discovery is not repeated. Independent stopped restoration passes for ten providers/accepted marker and the added dependency is absent. No backend diagnosis, receiving, numerical or GUI clear. Next bootstrap-request r4 measures authenticated message destination, bytes and callback before same-URL CSI/getter/VolumeID/FSNode receiving. Evidence: `.cache/evidence/filesystem-identity-parent-operation-20261029-r3/{report.md,finalization.json}`. Count the original zero-FSID obstacle once across owners. |
| Auxiliary lsd userContainerURL external return and volume receiving remain unmeasured. | `.cache/evidence/native-launchctl-start-reply-20261029-r1/report.md` (`f15424f`) measures the original notifyd reply/public Mach return and executed lsd userContainerURL entry. `.cache/evidence/native-parent-entry-readiness-20261029-r1/report.md` (`0fc84c0`) later proves original parent LC_MAIN and event-queue activation; fresh lsd arms the observer with zero events. Historical request704 object/generation34 versus wrapper33 and exact request1023 scope remain bounded observations, without a proved route defect. `54434f5` checkpoints three r1 attempts with no authenticated lsd attachment. Historical r2 `9447833` authenticates and arms lsd154/birth2149310 with zero executed events; its pread64/GeoServices samples prove no read return or atomic fd lineage. Committed r3 `3f53b82`, `.cache/evidence/native-lsd-current-operation-20261029-r3/report.md`, now executes authenticated original LC_MAIN at PC 0x100000718 with lifetime [164,2246020,164,2246020]. Pre-attachment 238.277652s, observer 63.512021s and main-to-final 22.922651s are separate intervals. Initial stack is our mldr image-commit recvmsg; five final tasks sample Linux recvmsg and one epoll_wait. Incomplete stacks identify neither an original caller nor backend cause. Namespace warning and missing worker task-stat births remain limits; the executed leader lifetime is joined. No userContainerURL request/reply, decoded external return, volume continuation or registration completion is measured. All 594 frozen inputs/six returned hashes and 137-check retry qualification verify; independent restoration passes and auxiliary stops, exit 137. No full-suite, numeric or GUI clear follows. Next identifies the receive's original caller and measures actual request/reply/decoded return within unchanged bounds. Live receive-owner r5 is excluded. Earlier spawn/wait setup was excluded from numeric counts; its passages add no clear. Committed r4 `cd7871c` executes original lsd148/birth2358281 main, then the observer fails with OverflowError before a transport event. Three original attempts/one preparation refusal are retained; corrected qualified transport remains unmeasured after the last helper exits1 without attachment. Final138 qualification and84 normal staged checks pass separately; three594-file generations/six returned hashes verify. All restoration comparisons pass and auxiliary ends stopped137. Unvalidated GDB/raw frame candidates prove no caller or request ownership. No external-return, volume, receiving, numeric or GUI clear. Source: `.cache/evidence/native-lsd-receive-owner-20261029-r4/{report.md,final-verification.json,measured-summary.json}`. Next retain corrected post-main transport and join original caller/task births before interpreting the request. |
| Display lsd directory enumeration returns nil after _filtered_getattrlist returns minus one/errno45 and original conversion returns Cocoa256. | Genuine managed registration clears original cfprefsd's host-endpoint1102 once on October29. Initializer result0/ready_mask7, listener operation6 result0 and complete matching preferences request/reply remain measured. `6370606` read-only shared-memory consumption of nine current entries/generation10 remains measured, without preferences application. Display r2 `8c546ec`, `.cache/evidence/display-preferences-core-services-20261029-r2/report.md`, `directory-failure-join.json` and `lifecycle-summary.json`, finds CoreServices at frame37 in a qualified128-frame walk. Original lsd5300/birth2152565 executes +0x1cb05d in __LSServerMain.cold.3 after __os_log_error_impl; actual RAX0xe0a306393565d33e is a void logging return, not a status. Lsd6211/birth2261796 calls contentsOfDirectoryAtURL:includingPropertiesForKeys:options:error: at+0x170143 and returns nil/error137321822316128 at+0x170149. After preferences lookup during error formatting and generation10, the actual helper return at+0x1701bf keeps nil contents and that same error, joined on the main-thread birth. At this r2 checkpoint URL text/domain/code remained unmeasured. Committed r3 `58bfae8` now joins staged var/db/lsd, attrlist/options41, _filtered_getattrlist minus one/errno45, the POSIX45-to-Cocoa256 error object, executed original domain/code getters and a nonnull autorelease-pool push return, as detailed above. Backend producer and registration remain unmeasured. Earlier bootstrap var/db/lsd Cocoa256/POSIX45 scopes (`04ef4fb`, `41d25dc`, `6b23ae9`, `53d26ff`) lack a producer join. The earlier scopes lack the matched backend tuple needed to prove equality or distinctness despite matching path suffix/domain/code; keep this possible duplicate held with zero new/cleared counts. Next joins the backend producer and registration, then compares those held identities. |
| Historical resource-identifier FILEID/PARENTID receiving is still unverified. | `.cache/evidence/bootstrap-lsd-attribute-boundary-20261028-r1/report.md` (`53d26ff`) measures the exact common0x06000000 rejection and resource false/null. `.cache/evidence/native-lsd-resource-identifier-20261028-r1/report.md` (`6f13efe`) implements and tests corrected packing, but the original request's corrected response and external resource return remain unmeasured. Preserve this newly counted October 28 obstacle; the distinct October 26 volume-URL clear and later VolumeID observations do not clear it. Add exact original request/response/consumer evidence to a justified receiving window. |
| Primary runtime MountInfoPrepare passes; two later bv1p-path preparations still fail. | `.cache/evidence/bootstrap-volume-attributes-receiving-20261028-r1/report.md` (`a5513df`) measures raw/public0, the conservative 140-byte record and primary preparation true. Two later requests name bv1p, return -1 and leave preparation false. They remain unresolved receiving scopes with no proved distinct lower cause, so they add no duplicate blocker. Auxiliary's selected host-runtime path exposure is preparation; its own volume receiving still lacks an original consumer result. |

Historical dispatch preservation is in
[the October 29 round close](../coordination-2026-10-29.md#round-close-display-result-codex-usage-limit-coordinator-stop).
The saved Codex capacity stop and GLM small-task restriction remain historical
routing constraints for the coordinator; this offline refresh changes neither.
The saved GLM small-task restriction remains until 2026-11-02T10:00Z.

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
