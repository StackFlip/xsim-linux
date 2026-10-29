# Current blocker index

This index includes committed kernel `4a574b2`, display `5b55edc` and auxiliary
`27cbbf2`, from metrics checkpoint `55bda1e` on 2026-10-29. Committed kernel `f24bb3d` is queued next; live kernel r10, display r7 and auxiliary r8 are excluded.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, the host launchd
demand child and subsequent message-sized receive route on kernel,
the next consumer of the constructed system-container URL before userContainerURL on auxiliary, and the asynchronous seeding/mapdb operation after synchronous database bootstrap
returns on display. Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not four new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

Kernel r8 `4a574b2` has three pre-attach qualifications of 17/18/18 checks,
separate from the coordinator-recorded 18 normal staged checks. All three
attempts and independent stopped restorations remain recorded, including run1's
vdso configuration failure and busy unmount before later stopped restoration.
Run3's server copy-out coverage ends at its 57.723-second event ceiling;
host transport-route coverage lasts 143.258 seconds. No fresh enumeration
follows; retained -13 and receiving-unqualified candidate8f06def6 remain.
Standalone synthetic failure streams were not separately saved. Prior qualification,
provenance and full-suite exclusions persist in the
[r8 history](blocker-ledger.md#kernel-host-demand-event-r8-2026-10-29).

Auxiliary `27cbbf2` retains the142-check fixture error, then142 and143 passing
pre-attach checks, separately from89 coordinator normal staged checks. Three
594-source frozen maps and six returned hashes verify against the committed tree;
older611-entry execution maps include17 incidental Python caches. Three originals
remain: late attachment/zero sites/checked detach; diagnostic error/lost initializer
return/refused clean detach; actual return/checked detach. Three independent
restorations, both restart equalities and separate account/exposure comparisons
pass; auxiliary ends stopped137. No full mutable-prefix or complete R5 DATA-tree
equality is claimed. [Evidence and limits](blocker-ledger.md#auxiliary-system-container-path-r7-2026-10-29).
Display `5b55edc` verifies the593-file source2 generation and eight returned
hashes against the committed tree. Its111 pre-attach,14 affected and115 child
private-index hook checks are distinct from the coordinator's115 normal staged
checks. Preparation refusals precede one original launch. Failure null and
broader qualification false remain separate; backend retention is capped.
Automatic and independent accepted10391/server10399 restoration pass with ten
providers,687 assets and bridge2975466 live. [Evidence and limits](blocker-ledger.md#display-false-branch-database-r6-2026-10-29).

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
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `4a574b2` authenticates filt_machportprocess as the zero-size receive caller and public kevent ident1799/data6667/fflags0. Internal TOO_LARGE is separate from public event status. Actual mportset_callback returns void after successful set enumeration3211/3311 and member attributes0/count10/msgcount1, with nested job dispatch/start/runtime_fork. No backend error is measured. Child136 log/death lacks authenticated executable, birth and exit cause; no consuming message-sized receive, handler or lsd progress follows. Server copy-out absence ends at57.723s; host route coverage ends at143.258s. This observation checkpoint advances no original process or count. Next authenticates the demand child through failure or check-in and joins the first consuming receive. [Evidence and limits](blocker-ledger.md#kernel-host-demand-event-r8-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd constructs a system-container URL, then remains receive-only before userContainerURL. | `27cbbf2` measures original lsd127/birth2988271 calling _container_system_path_for_identifier at0xc0f99/return0xc0f9e for com.apple.lsd, with a nonnull167-byte path. Copy0xc0fbd/0xc0fc2 returns167 and initializer0xc0feb/0xc0ff1 returns nonnull140236402254128 with matching births/stack. The outer bracket contains34 transport returns; the path-bearing reply preserves all4284 declared bytes/full16384-byte buffer, with no service-status decode. Final210 entries/209 returns retain one main-thread receive-only operation. Next URL consumer, userContainerURL entry/complete operation/external return, volume result and backend cause remain unmeasured. No distinct new obstacle or clear. [Evidence and limits](blocker-ledger.md#auxiliary-system-container-path-r7-2026-10-29). |
| Display lsd directory enumeration still hits the installed packed-invalid rejection; original registration returns false after mapdb retries. | `80ebb11` retains the counted FULLPATH rejection. Committed `5b55edc` measures userContainerURL's lower container/path and exact object release, the same database context through setup/lookup/bootstrap, thread-context creation and builder callback. createAndSeedLocalDatabase: changes output00 to01; synchronous bootstrap returns void. Static01 precedes asynchronous dispatch; async completion is unmeasured. Original registerApplication: returns Boolean0 after Cocoa4097 mapdb retries; later nonnull proxy is INVALID. Helper exit1 is separate. Mapping failure remains held against existing mapdb/registration scopes without a joined producer or distinct count;4097 alone diagnoses no backend. No new obstacle or clear. Next joins the asynchronous seeding/mapdb operation to that client failure. [Evidence and counting rationale](blocker-ledger.md#display-false-branch-database-r6-2026-10-29). `6370606` consumption, prior errors/receiving and offline uninstalled contract `30ae81a` remain preserved. |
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
