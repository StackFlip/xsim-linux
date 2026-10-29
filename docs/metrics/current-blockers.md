# Current blocker index

This index includes committed kernel `47c0d0c`, display `b46688c`, auxiliary
`433b7b8` and HID auxiliary `b0cc0ab` (`xsim-display-aux`), from metrics
checkpoint `0979f06` on 2026-10-29, reconciling auxiliary r9, display r8, HID r2,
kernel r12 and HID r3 in commit order. Committed auxiliary r10 `85ed83f`,
kernel r13 `9faf264` and HID r4 `f11a91b` are queued in commit order. Live kernel
r14, auxiliary r11, display r9 and HID r5 are excluded. None adds a count or acceptance claim here.
Read [PORTING](../PORTING.md) for ownership and the
[four acceptance checks](../PORTING.md#acceptance-evidence-still-needed).
All four GUI acceptance checks remain false. The confirmed ledger balance is
75 new minus 63 cleared, or 12 remaining. It is not a count of the rows here.
October 27 adds no count; October 28 adds five and clears two; October 29 adds
one and clears one. [The ledger](blocker-ledger.md#display-getattrlist-backend-r4-2026-10-29)
explains the newly resolved options-rejection identity and retained holds.
Older daily balances remain unchanged.

Current work follows zero FSID/null VolumeID on bootstrap, request705's
unmeasured return after spawn success on kernel, the unreturned systemContainerURL
caller before userContainerURL on auxiliary, the unmeasured producer of an installd
registration error that leaves seeding incomplete on display, and original
launchd_sim still loading in host dyld while its registrar exits1 on HID auxiliary.
Packed-layout research is offline preparation, with no installed repair.
These are separate measurement scopes, not five new bugs. The FILEID/PARENTID
original receiving scope and two later bv1p preparation failures remain visible
below; no later primary-path success is used to clear them.

## Retained qualification results

Auxiliary `433b7b8` verifies six returned and five owned hashes, report and note.
Its144-check source3 qualification follows one failed144-check run and two
preparation refusals, separate from the coordinator's prior90 staged checks.
Three594-file maps verify; attempt1 never attaches; restorations pass and the
owner ends stopped137. A fresh own-container receipt hashes all66 formerly
unreadable r8 outputs (six per-load,60 store); r8's omission and the no-full-DATA
limit stay historical. [Evidence and count decision](blocker-ledger.md#auxiliary-systemcontainerurl-caller-r9-2026-10-29).

Display `b46688c` verifies eight returned/report hashes and593 frozen files;111
pre-attach checks per original and14 affected tests pass, separate from the
preserved115 staged record. Fixture failures and refusals launch nothing. Both
originals finish failure null, observation_qualified false; three managed removal
errors are preserved; restoration passes supervisor13338/server13346, ten
providers,687 assets and bridge2975466. [Evidence and count decision](blocker-ledger.md#display-installation-registration-error-r8-2026-10-29).

HID r2 `c0fb0c7` verifies seven returned,153 evidence and five archive hashes; four
9-check pre-attach qualifications and a final11-check one pass after a refusal.
HID r3 `b0cc0ab` verifies six returned,170 evidence and five archive hashes;
pre-attach10/10/11/12 (one import-error run) are separate from the coordinator's
12-test staged hook, whose fresh root receipts sit outside `artifacts.json`. Both
keep ten provider hashes, server2545/host launchd2560 and power; zombies remain,
with no clean-shutdown claim. [r2](blocker-ledger.md#hid-auxiliary-parent-abort-r2-2026-10-29) and
[r3](blocker-ledger.md#hid-auxiliary-runtime-alias-r3-2026-10-29) decisions.

Kernel `47c0d0c` verifies five returned hashes, report, patch, event summary,
attempts and qualification. Its25-check qualification ran host GDB17.2; the live
observers ran GDB15.1, and all three active-source manifests match the commit. The
coordinator's23-test staged hook is a separate fresh root receipt. One original
attempt; restorations and independent stopped readbacks pass. [Evidence and count decision](blocker-ledger.md#kernel-exec-isolation-r12-2026-10-29).
Earlier HID r1, kernel r10/r11, auxiliary r8 and display r7 qualification scopes
stay in their ledger sections.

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
| Original lsd's primary runtime mount has zero FSID, so VolumeID is null and FSNode returns a missing-value error. | Bootstrap `84570a8` retains the selected-URL zero-FSID result. Committed `47c0d0c` (one original attempt on fir5p with the staged xsim UID1000 account) measures demand child146 completing exec into mldr, remapping original host launchd, and per-user check-in402 returning a complex502 reply; the helper's final lookup404 is copied out to that child, forwarded to host launchd and answered with reply504, and the helper returns0. The helper's704/804 spawn succeeds with child48, then request705 has no captured return. Original lsd, child48's Linux PID/namespace identity and filesystem receiving are unmeasured. The helper consumption was an uncounted step on this path, so its passage clears nothing; GDB null-exit handoff events are not deaths and child185's register race is an observer limit. No count or clear. Next measure705's consuming operation/reply/return and child48's continuation toward lsd. [Evidence and limits](blocker-ledger.md#kernel-exec-isolation-r12-2026-10-29); r11 history in [the r11 section](blocker-ledger.md#kernel-account-provisioning-r11-2026-10-29). Count this obstacle once across owners. |
| Auxiliary lsd calls systemContainerURL and its system-path function, which do not return before userContainerURL. | `433b7b8` authenticates original lsd132/birth3370259 executing outer call0x16ff9b (selector systemContainerURL, return address0x16ffa1) and nested system-path call0xc0f99 for com.apple.lsd; the pending transport is receive-only (options117457422/receive16384). Outer return, object identity, next path/file operation, userContainerURL entry/external return and volume result are unobserved; attempt1 never attaches. R8's directory creation Boolean1 stays a historical component result. No distinct new obstacle or clear. Next measure the0x16ffa1 return, its object and the next complete operation. [Evidence and limits](blocker-ledger.md#auxiliary-systemcontainerurl-caller-r9-2026-10-29); r8 history in [the r8 section](blocker-ledger.md#auxiliary-url-consumer-r8-2026-10-29). |
| Display lsd's containerized-content registration receives an installd error that makes enumeration return false and leaves seeding incomplete. | `b46688c` authenticates original lsd12924's worker building the com.apple.mobile.installd connection and proxy, sending triggerRegistrationForContainerizedContent, and receiving error140417696859984 in the actual error handler; the same error and context clear the scan cell01 to00, enumeration returns Boolean0, and the worker executes setSeedingComplete:NO and returns (17 causal checks). Built-in scan and save-context succeed. Foundation construction, the XPC backend/installd peer, the error's domain/code and the causal mapdb endpoint join are unmeasured; Cocoa4097/INVALID log text is unjoined. Narrower diagnosis of the held enumeration failure without a joined producer: no new obstacle or clear. Counted `80ebb11` FULLPATH rejection repeats and stays open; `6370606` and receiving scopes remain. Next trace the error to its Foundation or connection producer and authenticate the endpoint. [Full rationale and limits](blocker-ledger.md#display-installation-registration-error-r8-2026-10-29). |
| Auxiliary HID's original launchd_sim stays in host dyld loading without main entry while its registrar exits1. | `c0fb0c7` authenticates the mapped parent aborting SIGABRT in host dyld because the frozen adapter's libsystem_sim_kernel path needs /ios-mount, absent beside this owner's /ios-mount-root. `b0cc0ab` repeats that abort with an absolute alias, then a retained relative alias lets parent loading continue; attempt4's LC_MAIN breakpoint never hits and the registrar process exits1 after121.4 s with no registration return. Exit status1 is not an API errno; the cleanup SIGINT and static pread association are not a fault or file identity. Backboardd startup and Qt pointer delivery are unmeasured. The alias was an uncounted owner-staging omission; the remaining registration scope names no distinct obstacle: no count or clear. Next measure the loader file reads before parent main and the registrar's consuming failure. [r2](blocker-ledger.md#hid-auxiliary-parent-abort-r2-2026-10-29) and [r3](blocker-ledger.md#hid-auxiliary-runtime-alias-r3-2026-10-29) evidence and limits. |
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
