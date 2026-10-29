# Current blocker index

This index includes committed kernel `2bc9eaf`, display `ce6e239`, auxiliary
`9447687` and HID auxiliary `c5c5340` (`xsim-display-aux`), from metrics
checkpoint `b769ddb` on 2026-10-29. Committed auxiliary r9 `433b7b8`, display r8
`b46688c`, HID r2 `c0fb0c7`, kernel r12 `47c0d0c` and HID r3 `b0cc0ab`
are queued for reconciliation in that order. Live kernel r13, auxiliary r10,
display r9 and HID r4 are excluded. None adds a
count or acceptance claim here.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, the pending helper
lookup's consuming receive after the provisioned demand child enters spawn on kernel,
the executed outer return of the earlier systemContainerURL caller before userContainerURL on auxiliary, the lower bundle-enumeration operation after its asynchronous worker returns
with incomplete seeding on display, and original launchd_sim's unmeasured exit before backboardd on HID auxiliary.
Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not five new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

HID r1 `c5c5340` verifies nine owned-file hashes, report and final log archive;
its two live server logs keep point-in-time hashes only. Seven read-only snapshot
manifests/payloads and ten installed provider hashes match frozen 8249ce4f/server
f6a7f7d9. Qualification r6's seven pre-attach checks match every committed input
and are separate from the coordinator's four normal staged checks. Two
configuration refusals precede the three original runs. Private server2545, host
launchd2560 and the power unit stay live with no tracer; four zombies remain.
No clean-shutdown claim. [Evidence and count decision](blocker-ledger.md#hid-auxiliary-parent-startup-r1-2026-10-29).

Kernel r11 `2bc9eaf` verifies eight returned hashes, report, event summary,
attempts and patch. Its 24/25/25-check pre-attach qualifications are separate;
only the third matches every committed input. All three runs restore account
data and providers with independent stopped readbacks. Helper SIGALRM, request
exits 1/1/124 (the last from the command's own 130-second timeout), attempt1's
log-copy stall and the finite 64 MiB tails stay distinct. The child ran no normal
staged hook; coordinator commit qualification is separate. No full suite or
receiving qualification. [Evidence and count decision](blocker-ledger.md#kernel-account-provisioning-r11-2026-10-29).

Kernel r10 `f5aafb8` verifies six returned hashes, report and summary. Its two
21-check pre-attach qualifications are separate from the coordinator's19 normal
staged checks. Run1 hits its150-second teardown timeout without a clean host
detach claim; run2 records real detach with a longer teardown and the same
140-second capture. Run2 has eleven complete child-exit chains and a final unmeasured fork. The
immutable report/finalization count ten; reconciliation corrects that undercount. Two independent stopped restorations pass. No fresh enumeration,
retained -13, full suite or receiving qualification. [Evidence and count decision](blocker-ledger.md#kernel-account-lookup-r10-2026-10-29).

Auxiliary `9447687` verifies six returned hashes, report and note. Two144-check
pre-attach qualifications (source2, source3) are separate from the coordinator's90
normal staged checks; earlier missing-helper and synthetic-selector fixture
failures remain. Three594-source frozen maps verify. All three originals pass
checked detach; r7's failed second-capture detach stays pinned. All three
restorations, restart equalities and the independent comparison pass; auxiliary
ends stopped137. Hashing covers5153 accessible outputs; 66 root-owned outputs
stay unreadable without host sudo, so no full DATA-tree hash or mutable-prefix
equality is claimed. [Evidence and limits](blocker-ledger.md#auxiliary-url-consumer-r8-2026-10-29).
Display `ce6e239` verifies eight allowed/report hashes and 593 frozen source
files. Its 111 pre-attach and 14 affected checks are separate from preserved
115 coordinator staged checks. Preparation refusals precede one original launch.
Controller failure is null; broader qualification is false; backend log is capped.
Automatic and independent accepted11396/server11404 restoration passes ten
providers, 687 assets and bridge2975466. [Evidence and limits](blocker-ledger.md#display-async-seeding-mapdb-r7-2026-10-29).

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
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `2bc9eaf` stages the configured xsim UID/GID 1000 account consistently in owned fir5p passwd/master.passwd/group and measures the demand child's actual `getpwuid(1000)` returning a matching nonnull record (xsim, 1000/1000, `/home/xsim`, `/bin/sh`) in all three attempts; each then enters original `posix_spawn` for `/sbin/launchd`, and attempts 2/3 reach Linux exec entry for mldr. Stale parent GDB raw-address sites break the exec capture, so completed exec, check-in, the pending helper lookup's consuming copy-out/caller return and lsd remain unmeasured. Account data is restored after every run. The r10 miss was the uncounted October 27 account-data setup class, so its passage clears nothing; the observer failure is no runtime obstacle. No count or clear. Next isolate parent and exec-child debugger address spaces, then measure exec/check-in and the consuming receive. [Evidence and limits](blocker-ledger.md#kernel-account-provisioning-r11-2026-10-29); r10 history in [the r10 section](blocker-ledger.md#kernel-account-lookup-r10-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd creates its container directory, then remains receive-only before userContainerURL. | `9447687` measures, in two original attempts, consumer0xc149e taking the exact initializer result, URLByAppendingPathComponent:isDirectory: at0xc14bf/0xc14c5, and createDirectoryAtURL:withIntermediateDirectories:attributes:error: on that returned URL at0xc1519, returning Boolean1 at0xc151c. Each directory call brackets two complete same-thread transport exchanges returning0; service status, NSURL internals and backend are undiagnosed. Frame bytes select earlier outer caller0x16ffa1; attempt3 stops earlier, so that return and the following path/file operations stay unmeasured. user_entry0xc15ac is the userContainerURL prologue; display `5b55edc` transfers no passage. userContainerURL entry/external return, volume result and backend cause remain unreached. No distinct new obstacle or clear. [Evidence and limits](blocker-ledger.md#auxiliary-url-consumer-r8-2026-10-29); r7 history in [the r7 section](blocker-ledger.md#auxiliary-system-container-path-r7-2026-10-29). |
| Display lsd bundle enumeration returns false; its asynchronous worker returns with incomplete seeding. | `ce6e239` authenticates dispatch/copy identity and worker11194/birth3097628 distinct from main. Enumeration0x50f37/0x510ac returns Boolean0 to consumer0xb7bb3. syncWrite retains context/builder, nil callback error and setSeedingComplete:NO, then group leave and worker return. Output01 at dispatch is preparation. Lower enumeration cause and causal mapdb endpoint join remain unmeasured; pid124 log text authenticates no Linux/audit endpoint. Registration false/Cocoa4097/INVALID proxy repeats. Compare existing enumeration/directory/mapdb holds without a joined producer: no new obstacle or clear. Counted `80ebb11` FULLPATH rejection, `6370606` consumption and all receiving scopes remain. Next measure the lower enumeration producer and endpoint join. [Full rationale and limits](blocker-ledger.md#display-async-seeding-mapdb-r7-2026-10-29). |
| Auxiliary HID's original launchd_sim parent is gone before backboardd starts; host endpoint lookup returns -308 and registration 1102. | `c5c5340` on private `xsim-display-aux` executes the original trampoline and launchd_sim three times (exec expansion return0). Each frozen registrar holds the real managed-host rights and verified EUID1000, then the original liblaunch_sim client returns -308 from lookup and 1102 from registration for `com.apple.CoreSimulator.host.bootstrap_port`. Parent exit cause, live mapped parent, backboardd startup and Qt pointer delivery are unmeasured; the watcher's argv predicate never attaches. Disk hashes are not mapped proof. This repeats the existing host endpoint registration/bootstrap setup class against an absent parent, not a HID delivery bug: no count or clear. Next measure the parent's exit operation right after exec. [Evidence and limits](blocker-ledger.md#hid-auxiliary-parent-startup-r1-2026-10-29). |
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
