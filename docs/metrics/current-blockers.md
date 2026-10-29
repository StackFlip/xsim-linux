# Current blocker index

This index includes committed HID auxiliary `61862fe` (`xsim-display-aux`, r9), from
metrics checkpoint `e318ecc` on 2026-10-29; kernel r16 `22bfa6c`, auxiliary r13
`bca8dca` and display r10 `c70a61a` stay those owners' latest integrated scopes. This
fixed scope ends at `61862fe`, committed 2026-10-29; every other owner result,
whatever its later status (returned kernel r17, dispatched display r11 and auxiliary
r14 included), and uncommitted working-tree source, are outside it. None adds a count
or acceptance claim here.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap; on kernel, a trampoline
whose receive-only call completes normally (reply0, recvmsg8) and exits0 while
helper704 stays queued on a separate receive right with no consumer (r16), behind the
farther final404 queue selection and launchctl recvmsg wait (r14); on auxiliary, the
operation after the measured system-container exchange and defaultManager caller
return, before userContainerURL (r13); on display, an installd bootstrap pipe that returns0 with an internal
reply error3, so the lookup returns3/port0 and Foundation4099 leaves seeding
incomplete, with the server namespace producer unmeasured; and on HID auxiliary, an
original launchd_sim whose LC_MAIN and backboardd startup stay unobserved across three
r9 parents while each registrar command exits1 before credential-selection or
original endpoint output (r9), with r8's register0 preserved.
Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not five new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

Display `dcda070`: final source5 passes114 pre-attach checks and17 affected tests;
the coordinator's118 normal staged tests are separate. Original2/3 (112/113-check
sources) authenticate lsd only passively; original6 supplies the target calls and
exits1 after988.141 s on final automatic restoration. Independent restoration passes
with a replacement bridge, without old-lifetime continuity.
[Evidence and count decision](blocker-ledger.md#display-installation-error-lookup-r9-2026-10-29).

Kernel `8675e6c`: pre-attach27/28 are separate from the coordinator's25 normal staged
tests; no final qualification or full discovery ran. Both outer controllers exit0,
ten disk-floor checks exit0 and both stopped restorations pass.
[Evidence and count decision](blocker-ledger.md#kernel-trampoline-receive-wait-r15-2026-10-29).

Auxiliary `a96f29a`: zero originals. Used qualified1/148 and corrected unused
qualified2/155 are separate from the coordinator's23 normal staged tests. One cleanup
stdout receipt disagrees with its retained46-byte stream; r11's two host-unreadable
outputs stay unrevalidated. Stopped137.
[Evidence and count decision](blocker-ledger.md#auxiliary-export-dependency-refusal-r12-2026-10-29).

Kernel r16 `22bfa6c`: pre-attach29/29/29 each precede their own original attempt.
The failed offline qualification3 survives only as `qualified3.stdout`/`.stderr`; the
`qualified3.json` named by finalization is absent. The coordinator's normal staged29
(tree552931c6) is a separate scope. Run1's source comparison is a later revision
check. Callback timing assigns no overhead or timeout; three stopped restorations pass.
[Evidence and count decision](blocker-ledger.md#kernel-trampoline-rpc-completion-r16-2026-10-29).

Auxiliary r13 `bca8dca`: qualification2 passes155 before both originals; qualification1
(exit2) is retained. The coordinator hook was documentation-only. Candidate-start and
r12 cleanup stdout disagree with their receipts; the full1936-output rescan was
interrupted after100 targeted streams verified; host-unreadable outputs keep their
limits. Stopped137.
[Evidence and count decision](blocker-ledger.md#auxiliary-pointed-system-container-exchange-r13-2026-10-29).

Display r10 `c70a61a`: both114-check preparations pass before attach; original1 launches
no lsd and original2 is the sole capture (host exit0,1005.448 s). The coordinator's
normal staged118 is a separate scope. Broader observation stays false; two independent
restoration refusals precede corrected independent3, which passes.
[Evidence and count decision](blocker-ledger.md#display-installation-pipe-internal-reply-r10-2026-10-29).

HID r9 `61862fe`: qualification1 (verifier2624c0bf, historical for attempts1/2) and
qualification2 (final119a5c3d, before attempt3) each pass exactly27 tests with zero
failures/errors/skips and no expected failure; the coordinator's normal staged23 is a
separate scope and no full discovery ran. Both r9 receiver tests are r8's post-capture
fix a29598cf; frozen strict26 b92ab47a stays mode0444. Independent idle checks after
each attempt keep server6816/host6831; unregister1/unload0/label-removal1 and zombies
are retained. Preparation failures lack saved raw transcripts.
[Evidence and count decision](blocker-ledger.md#hid-auxiliary-parent-continuation-r9-2026-10-29).

HID r8 `330fe3c`: strict qualification2 passes26 frozen checks (rt4/trap4, no skip or
expectedFailure) before one original; qualification1's source-drift refusal and
delivery1-3 failures stay retained. The first normal staged hook ran8 and failed on a
mock baseline outside the staged ROOT; a post-capture test-only two-line fix follows,
the final staged8 passes, and the committed test was never used live. Independent idle
checks reauthenticate current server6816/host6831; lost2545/2560 lifetimes stay history.
[Evidence and count decision](blocker-ledger.md#hid-auxiliary-qualified-registration-r8-2026-10-29).

HID r7 `0e4b885`: zero originals. Strict multithread qualification exits2 three times
(rt=4 trap=12 against4/4); focused21 and the coordinator's15 normal staged tests pass
only with one expectedFailure and runner9 is a separate length check, so none
qualifies. Independent idle checks during r7 authenticate server6816/host6831;
lost2545/2560 lifetimes stay history.
[Evidence and count decision](blocker-ledger.md#hid-auxiliary-multithread-qualification-refusal-r7-2026-10-29).

Earlier display r8-r9, auxiliary r9-r12, kernel r12-r15 and HID r1-r7 qualification
scopes stay in their ledger sections; the kernel `8675e6c` and auxiliary `a96f29a`
entries above are retained history.

No current green full suite follows. The completed baseline, `44acdea` plus two
explicit validation overrides, retains 1160 tests, four named failures and zero
errors/skips. The read-only
[classification](../../.cache/evidence/coordinator-full-suite-classification-20261029/report.md)
names them; HID r4's600-second timeout and kernel r14's interrupted `F.FF` discovery
cannot identify a named regression. Kernel r2's signal-observer failures, the earlier
900-second timeout, staged fixture failures and bootstrap helper-cleanup limits
remain separate scopes in the
[qualification history](blocker-ledger.md#retained-qualification-and-integration-history).
Saved provider stops and the GLM small-task restriction until 2026-11-02T10:00Z persist.

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `060a7a6` (r14) stays the farthest kernel witness: host launchd43 selects the exact queue for the helper's final post-spawn lookup404 (saved state0x10004004, msize188, null kmsg) with no copy-out, reply or helper return, and guest48 (Linux176/parent68) later maps original launchctl and waits in recvmsg; 705 and original lsd are unproved. Committed `8675e6c` (r15) attaches in attempt2 to the authenticated704 destination, trampoline73/birth3962088/guest25, already pending in recvmsg on fd1023; raw-512/-38/-512 are interrupted syscall states, not a normal receive, and its preceding request and reply owner are uncaptured. Attempt1's selector missed the trampoline argv. No normal reply, final404 replay, 705 or lsd follows; observer latency is unmeasured, so no backend is assigned. Committed `22bfa6c` (r16) joins attempt3's trampoline Linux86/birth4171510/guest25 receive-only call38 (local receive-name2563) to server reply0 after27.553 s, a normal fd1023 recvmsg of8 bytes (call38/result0), a following send whose40-byte body matches the server entry, and exit0 before teardown. Helper704 stays queued on receive-right4867 in the trampoline's space; names2563/4867 in different spaces are not interchangeable, and no initial send, public API return, 704 consumption, helper return, final404, 705 or lsd is captured. R12's705/child48 and r13's guest50/47 → Linux173/177 identities remain separate witnesses. No count or clear. Next authenticate who creates or transfers right4867 and who should consume704, then capture that receive and the original caller continuation; final404 and launchctl stay later transactions. [r16](blocker-ledger.md#kernel-trampoline-rpc-completion-r16-2026-10-29); [r15](blocker-ledger.md#kernel-trampoline-receive-wait-r15-2026-10-29); [r14](blocker-ledger.md#kernel-post-spawn-queue-selection-r14-2026-10-29); [r13](blocker-ledger.md#kernel-spawn-child-identity-r13-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd completes the system-container exchange and the defaultManager caller return, but the following userContainerURL operation is unobserved. | Committed `bca8dca` (r13) authenticates original lsd139/birth4174038 after qualification2/155: pointed send24 captures the complete292-byte request (com.apple.lsd, destination10243/local2563) and receive27 returns0 with a complete4284-byte message carrying the system path at offset384 of its16384-byte buffer, joined as separate send and receive operations in one system-path operation. The outer URL's path feeds fileExistsAtPath: (Boolean1) and the post-exists and defaultManager caller-side call/return pairs execute; no method-body entry, defaults branch, userContainerURL or registration completion is measured, and pending sequence148 stays unassigned. Stdout discrepancies, unreadable outputs and the interrupted full rescan stay limits. Earlier, `85ed83f` (r10) was the frontier: original lsd147/birth3515947 returns the systemContainerURL object at0x16ffa1 and its exact path reaches fileExistsAtPath:, which returns Boolean1. `9b92ed2` (r11) is an incomplete, earlier capture with zero checked detach passes. Committed `a96f29a` (r12) launches no original: the frozen594-file export lacked `tools/disk_floor.py`, so the guard exits2 before candidate-start; corrected source2/596 qualifies155 checks unused. No distinct new obstacle or clear. Next follow lsd after the defaultManager return and pending transport to the next branch and actual userContainerURL call. [r13](blocker-ledger.md#auxiliary-pointed-system-container-exchange-r13-2026-10-29); [r12](blocker-ledger.md#auxiliary-export-dependency-refusal-r12-2026-10-29); [r11](blocker-ledger.md#auxiliary-incomplete-pointed-request-r11-2026-10-29); [r10](blocker-ledger.md#auxiliary-system-container-return-r10-2026-10-29). |
| Display lsd's installation-daemon bootstrap pipe returns0 with an internal reply error3, so the lookup returns3 without a port; the resulting Foundation error4099 makes enumeration return false and leaves seeding incomplete. | `c70a61a` (r10) authenticates original lsd17363/birth4096252: the same com.apple.mobile.installd request (type2, handle1000, lookup-handle0) passes routine804 into the bootstrap pipe, which returns0 with internal reply137266635754800; the executed `error` getter returns3 and libxpc releases that reply, then outer consumers return3 with nil reply-out and the lookup returns3/port0, so nil outer reply is not transport failure. The same connection/request joins Foundation's NSCocoaErrorDomain/4099 constructor, callback, store, scan01 to00, enumeration Boolean0 and setSeedingComplete:NO, as r9 (`dcda070`) first measured. The server namespace lookup writing error3, its peer, the exact3-to4099 instruction, byref forwarding and the mapdb Cocoa4097 endpoint join are unmeasured; only128 request bytes are sampled. Narrower diagnosis of the held enumeration failure: no new obstacle or clear. Counted `80ebb11` FULLPATH rejection stays open; `6370606` and receiving scopes remain. Next authenticate the receiving bootstrap server and namespace lookup producing this request's error3. [r10](blocker-ledger.md#display-installation-pipe-internal-reply-r10-2026-10-29); [r9](blocker-ledger.md#display-installation-error-lookup-r9-2026-10-29); [r8](blocker-ledger.md#display-installation-registration-error-r8-2026-10-29). |
| Auxiliary HID's original launchd_sim LC_MAIN and backboardd startup stay unobserved, while the registrar command exits1 before reporting original endpoint operations. | Committed `61862fe` (r9) runs three original parents (7942/4246851, 8222/4266192, 8507/4293878; launchd_sim8ec3fd55, load exit0 each) after exact27 qualifications1/2. The LC_MAIN hardware breakpoint at0x10000ffc3 never hits and no backboardd is authenticated; attempt3's112 passive censuses start after registration returns. Each registrar command exits1 (121.411/121.409/123.226 s) after four actual_right_type receipts and before credential-selection or original find/register output; that is our helper command's status, not an endpoint API status, wait status or proved signal, and the helper-owned alarm120 is compatible timing only. Intentional SIGINT stops sample successful host-dyld preads (AppleAccount12/12, vImage256/256, LocalAuthenticationCore256/256), not latency or loader failure. R9 neither reproduces nor invalidates r8, so no regression is inferred; the three-attempt allowance is exhausted. No count or clear. Next measure the registrar's credential-selection entry and return before its alarm while keeping the qualified parent LC_MAIN observation. [r9](blocker-ledger.md#hid-auxiliary-parent-continuation-r9-2026-10-29). Earlier, `330fe3c` (r8) passes strict26 qualification (rt4/trap4, no expectedFailure) before one original attempt: registrar7417's two160-byte Mach702 requests reach server ipc_kmsg_copyout entries (first destination audit257 = trampoline7430, second audit253 = parent7402/birth4122925), and the registrar exits0 in106.841 s with find-before3/register0/find-after0, without r5's alarm120. No copyout return, Apple handler or transfer mechanism is inferred. A targeted SIGINT samples the parent in host dyld at a Network.framework pread (rax256/count256/offset12236288), an intentional bound, not storage latency or loader failure; LC_MAIN does not hit before detach. Controller254 is our bound; label-removal1 and zombies remain. Independent idle checks reauthenticate server6816/host6831 without proving functionality; r6's lost2545/2560 lifetimes and r7's refusal (`0e4b885`) stay history. The registrar wait was held, never counted, inside the host endpoint registration class cleared October13, so its passage clears nothing; no count. R8's next step, the parent's continuation and main entry after the pread, is r9 above. [r8](blocker-ledger.md#hid-auxiliary-qualified-registration-r8-2026-10-29); [r7](blocker-ledger.md#hid-auxiliary-multithread-qualification-refusal-r7-2026-10-29); [r5](blocker-ledger.md#hid-auxiliary-registrar-message702-r5-2026-10-29). |
| Historical resource-identifier FILEID/PARENTID receiving is still unverified. | `.cache/evidence/bootstrap-lsd-attribute-boundary-20261028-r1/report.md` (`53d26ff`) measures the exact common0x06000000 rejection and resource false/null. `.cache/evidence/native-lsd-resource-identifier-20261028-r1/report.md` (`6f13efe`) implements and tests corrected packing, but the original request's corrected response and external resource return remain unmeasured. Preserve this newly counted October 28 obstacle; the distinct October 26 volume-URL clear and later VolumeID observations do not clear it. Add exact original request/response/consumer evidence to a justified receiving window. |
| Primary runtime MountInfoPrepare passes; two later bv1p-path preparations still fail. | `.cache/evidence/bootstrap-volume-attributes-receiving-20261028-r1/report.md` (`a5513df`) measures raw/public0, the conservative 140-byte record and primary preparation true. Two later requests name bv1p, return -1 and leave preparation false. They remain unresolved receiving scopes with no proved distinct lower cause, so they add no duplicate blocker. Auxiliary's selected host-runtime path exposure is preparation; its own volume receiving still lacks an original consumer result. |

Historical dispatch preservation is in
[the October 29 round close](../coordination-2026-10-29.md#round-close-display-result-codex-usage-limit-coordinator-stop).
The saved Codex capacity stop and GLM small-task restriction remain historical
routing constraints for the coordinator; this offline refresh changes neither.
The saved GLM small-task restriction remains until 2026-11-02T10:00Z.

Primary preparation and the raw-platform diagnostic pass only their measured
scopes. Zero FSID, two later bv1p preparation failures and receiving holds remain.
See [contract and platform history](blocker-ledger.md#contract-and-platform-history).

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

## Received diagnostic limits

The received carrier diagnostic proves readiness and merge, while its exact
consuming receive and SpringBoard r41 reply remain unmeasured. R51 separately
observes original service launch. Frozen snapshot identities, receiving scopes
and older inconclusive controls remain in the
[receiving history](blocker-ledger.md#received-r4-diagnostic).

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

## Historical limits and stops

The [historical reconciliation](blocker-ledger.md#historical-reconciliation)
retains exact-clear uncertainties, duplicate Status classifications and October26
assignment history. Later component successes do not clear those original scopes.
All signing/validity/filter and receiving holds remain binding; this refresh
resumes none of them. Stops return to the coordinator under CLAUDE.md, with the
saved GLM small-task restriction until 2026-11-02T10:00Z.
