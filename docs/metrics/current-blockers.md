# Current blocker index

This index includes committed kernel `9faf264`, display `b46688c`, auxiliary
`85ed83f` and HID auxiliary `f11a91b` (`xsim-display-aux`), from metrics checkpoint
`4bfb70f` on 2026-10-29, reconciling auxiliary r10, kernel r13 and HID r4 in commit
order. As of this 2026-10-29 pass, kernel r14 and HID r5 returned after `4bfb70f`
but are not integrated, and auxiliary r11 and display r9 have no committed result;
all four are excluded. None adds a count or acceptance claim here.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, a post-spawn lookup
pending before request705 on kernel, the unmeasured system-path request and the
operation after fileExistsAtPath: before userContainerURL on auxiliary, the
unmeasured producer of an installd registration error that leaves seeding incomplete
on display, and an original launchd_sim still loading in host dyld while its
registrar dies awaiting a request38 reply on HID auxiliary.
Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not five new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

Auxiliary `85ed83f` verifies six returned and five owned hashes, report and note.
Qualified1/4/5 pass144 checks for the used and final sources; qualified2/3 pass146
for unused receiver preparations; the coordinator's90 normal staged checks are a
separate scope. Four594-file maps verify. Only attempt1 attaches, with a checked
detach; attempts2/3 never attach. Restorations pass and the owner ends stopped137.
[Evidence and count decision](blocker-ledger.md#auxiliary-system-container-return-r10-2026-10-29).

Kernel `9faf264` verifies three returned hashes, report, patch and ten artifacts.
Qualifications25/26 ran host GDB17.2; nine live GDB15.1 manifests match. The
coordinator's18 normal staged checks are separate. Two transactional and two
independent stopped provider/account restorations pass; the owner is stopped.
[Evidence and count decision](blocker-ledger.md#kernel-spawn-child-identity-r13-2026-10-29).

HID r4 `f11a91b` verifies six returned,108 evidence and six large-artifact hashes.
Qualifications14/14 pre-attach are separate from the coordinator's14-test staged
hook. Full discovery timed out at600.109935 s with no final count: not a full-suite
pass. Ten provider, server, power and input restorations pass; logs are archived and
zombies retained. [Evidence and count decision](blocker-ledger.md#hid-auxiliary-loader-reads-r4-2026-10-29).

Display `b46688c` keeps111 pre-attach checks per original, separate from its115
staged record; both originals finish failure null, observation_qualified false.
[Evidence and count decision](blocker-ledger.md#display-installation-registration-error-r8-2026-10-29).
Earlier auxiliary r9, kernel r12 and HID r1-r3 qualification scopes stay in their
ledger sections.

No current green full suite follows. The completed immutable `44acdea` scope
retains 1160 tests, four failures and zero errors/skips. Later targeted passes do
not explain those failures. HID r4's600-second discovery timeout, the earlier 900-second timeout, kernel r2 interrupted
discovery and signal-observer failures, r3 focused checks, staged fixture failures
and bootstrap helper-cleanup limits remain separate scopes in the
[qualification history](blocker-ledger.md#retained-qualification-and-integration-history).
Saved provider stops and the GLM small-task restriction until 2026-11-02T10:00Z persist.

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `9faf264` runs two originals on fir5p: each demand child completes exec and per-user check-in402/502, the final pre-spawn lookup404 is copied out with reply504, and spawn704/804 returns guest PID50/47, authenticated as Linux173/177 (births, parents63/64, NSpid) holding inherited original launchd_sim mappings. Both helpers then enter a post-spawn lookup404 with no captured copy-out or return and never reach705; r12's705 entry and child48 stay the farthest, separate witnesses. Completed child exec, original lsd and filesystem receiving are unmeasured. Filtered receives and unselected-kmsg reuse are capture limits, and child185's detach without exit is no death. No count or clear. Next recover the post-spawn404's consumer and return, then705's operation/reply/return and the child's exec toward lsd. [Evidence and limits](blocker-ledger.md#kernel-spawn-child-identity-r13-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd returns systemContainerURL and finds its path, but the next operation toward userContainerURL is unobserved. | `85ed83f` authenticates original lsd147/birth3515947 returning the systemContainerURL object at0x16ffa1; its exact path reaches fileExistsAtPath:, which returns Boolean1. The nested system-path call returns a167-byte path after a receive-only4284-byte response. The pointed-to request bytes behind our96-byte auxiliary envelope are unmeasured, the decoder never executes against an original, and userContainerURL and volume receiving are unobserved. No distinct new obstacle or clear. Next capture that request inside the bracket and follow the operation after fileExistsAtPath:. [Evidence and limits](blocker-ledger.md#auxiliary-system-container-return-r10-2026-10-29). |
| Display lsd's containerized-content registration receives an installd error that makes enumeration return false and leaves seeding incomplete. | `b46688c` authenticates original lsd12924's worker building the com.apple.mobile.installd connection and proxy, sending triggerRegistrationForContainerizedContent, and receiving error140417696859984 in the actual error handler; the same error and context clear the scan cell01 to00, enumeration returns Boolean0, and the worker executes setSeedingComplete:NO and returns (17 causal checks). Built-in scan and save-context succeed. Foundation construction, the XPC backend/installd peer, the error's domain/code and the causal mapdb endpoint join are unmeasured; Cocoa4097/INVALID log text is unjoined. Narrower diagnosis of the held enumeration failure without a joined producer: no new obstacle or clear. Counted `80ebb11` FULLPATH rejection repeats and stays open; `6370606` and receiving scopes remain. Next trace the error to its Foundation or connection producer and authenticate the endpoint. [Full rationale and limits](blocker-ledger.md#display-installation-registration-error-r8-2026-10-29). |
| Auxiliary HID's original launchd_sim keeps loading in host dyld without main entry while its registrar dies awaiting a server reply. | `f11a91b` pairs74564 authenticated loader reads by two original parents (dyld_sim, libSystem.B, libobjc.A, libswiftCore) with descriptor identity, hashes and timing; LC_MAIN never hits. Timing includes debugger overhead, so no disk-latency or deadlock claim. Registrar5512 sends a request38 envelope to the owned server, waits119.901653 s in recvmsg and dies by our helper's SIGALRM. Message payload, Apple consuming call, service reply and library return are absent; request38's meaning is a static source reading. Backboardd and Qt pointer delivery are unmeasured. Narrower diagnosis of the held registration scope: no count or clear. Next identify request38's message and consuming call, and test parent main with less tracing. [Evidence and limits](blocker-ledger.md#hid-auxiliary-loader-reads-r4-2026-10-29). |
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
