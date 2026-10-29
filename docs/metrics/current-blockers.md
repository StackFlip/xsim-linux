# Current blocker index

This index includes committed kernel `b9ab82e`, display `2166b3e` and auxiliary
`6a66dd6`, from metrics checkpoint `24e85cb` on 2026-10-29. Returned kernel dequeue r7 remains queued; live display r6 and auxiliary r6 are excluded.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, the host launchd
queue's actual dequeue after the helper's authenticated lookup on kernel,
the actual userContainerURL return on auxiliary, and the next operation after
original isLightweightSystemServer returns false on display. Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not four new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

Kernel r6 `b9ab82e` passes 17 pre-capture qualification checks and, separately,
12 staged integration checks. Both current transactions independently restore
ten providers, the accepted marker and stopped owner. Run1's Linux PID attribution
is unqualified; corrected run2 authenticates queue ownership and enqueue without
final copy-out. No fresh enumeration follows; retained result stays -13.
Candidate8f06def6 stays receiving-unqualified. Earlier failed qualifications,
r4's 600-second discovery/missing crash output, all three predecessor restorations,
coverage, timestamp and full-suite limits remain in the
[r6 history](blocker-ledger.md#kernel-lookup-receiver-r6-2026-10-29).

Auxiliary `6a66dd6` passes140 final qualification checks and, separately,86
normal staged checks. [Auxiliary evidence](../../.cache/evidence/native-lsd-receive-owner-20261029-r5/report.md)
retains four594-file generations; the rejected source3
qualification and all three stopped restorations remain in the
[caller-return history](blocker-ledger.md#auxiliary-original-caller-return-r5-2026-10-29).
Display `2166b3e` retains111 pre-attach checks,14 affected checks and115
normal staged checks as separate scopes. Both593-file generations verify.
Five staging reversals and automatic/independent accepted9360/server9368
restoration pass; bridge2975466 stays live. The initial authentication-output
reuse refusal and prior failures remain in the
[display history](blocker-ledger.md#display-database-bootstrap-r5-2026-10-29).

No current green full suite follows. The completed immutable `44acdea` scope
retains 1160 tests, four failures and zero errors/skips. Later targeted passes do
not explain those failures. Earlier 900-second timeout, kernel r2 interrupted
discovery and signal-observer failures, r3 focused checks, staged fixture failures
and bootstrap helper-cleanup limits remain separate scopes in the
[qualification history](blocker-ledger.md#retained-qualification-and-integration-history).
Saved provider stops and the GLM small-task restriction until 2026-11-02T10:00Z persist.

## Current measured dependencies

| Dependency | Owner, evidence and next action |
| --- | --- |
| Original SpringBoard's application enumeration waits on the LaunchServices context lock while its same-task owner waits for a mapdb reply. | Bootstrap r41, `.cache/evidence/bootstrap-ls-context-lock-20261025-r41/report.md`. The owner invokes `getServerStoreNonBlockingWithCompletionHandler:` on authenticated `com.apple.lsd.mapdb` and waits on its matching reply name. No receiver lifetime, send return or lost wake is proved. R48 has received and measured the separate Preferences carrier below; the exact SpringBoard r41 receive/reply scope remains open. The earlier removeObject:nil application-record abort remains unresolved; no genuine system-app record has returned. |
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `b9ab82e` authenticates the helper's fresh lookup destination as a host launchd-owned queue. Copy-in/enqueue returns0 with one message queued, without matching final copy-out before helper SIGALRM. Earlier404/418 copy-outs are controls. Ownership/enqueue do not prove dequeue, actual handler, original parent advancement or lsd. No fresh enumeration follows; retained result stays -13. Next proves queue/receive-set membership and actual dequeue before handler selection. [Exact identities, packet join and retained limits](blocker-ledger.md#kernel-lookup-receiver-r6-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd userContainerURL external return and volume receiving remain unmeasured. | `6a66dd6` retains corrected post-main transport and two authenticated original libxpc call0x289ef/return0x289f4 witnesses. Each brackets two716209/716309 exchanges and caller return0 with matching lifetime/stack. Raw frame candidates remain unvalidated; userContainerURL itself, external return and volume receiving stay unreached. No numerical clear or backend diagnosis follows. Next captures the actual userContainerURL request, response and external return within unchanged bounds. [Evidence and limits](blocker-ledger.md#auxiliary-original-caller-return-r5-2026-10-29). |
| Display lsd directory enumeration fails because its installed adapter rejects packed invalid attributes. | `80ebb11` retains the counted FULLPATH rejection. Committed `2166b3e` joins systemContainerURL result140461107866976 to original objc_release. The same defaults receiver125225172746752 then returns actual AL0 from isLightweightSystemServer. Full RAX is not an object result; errno0 samples are not API status. URL contents, the false branch, database operation and registration return remain unmeasured; helper exit1 is not registration status. No new obstacle or clear. Next follows the false branch into the actual operation and consumers. [Evidence and retained limits](blocker-ledger.md#display-database-bootstrap-r5-2026-10-29). `6370606` consumption remains passed; contract `30ae81a` is offline only, with no installed packed-layout repair. |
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
