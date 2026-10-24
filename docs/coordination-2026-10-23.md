# Coordination 2026-10-23: provider record behind the delegated-work rule

Source: T3 Code thread list (455 threads, 304 active and 151 settled, read
2026-10-23 09:30 UTC), the final item of every failed delegated thread,
`docs/coordination-2026-10-17.md` through `-21.md`, `docs/metrics/blocker-ledger.md`
joined to commit trailers, and the filter-stop evidence directories under
`.cache/evidence/`. Thread durations before 2026-10-22 are unreliable because
settlement bumped `updatedAt` three days later; those rows use commit
timestamps instead.

## Stops by cause, 2026-10-17 to 2026-10-23

| Provider, model | Filter stops | Capacity stops | Completed on an unchanged brief another provider had rejected |
| --- | ---: | ---: | --- |
| Anthropic claude-opus-5-5 | 10 | 4 (session limit 17:27 to 20:28 UTC on 10-22, probes at 18:28 and 19:28 failed) | 0 of 0 |
| Anthropic claude-fable-5-1 | 1 (10-21, bootstrap continuation withheld) | 2 (10-17 19:21 UTC, both round-6 fallbacks) | 2 of 4 (10-17 rounds 5; cleared two blockers) |
| OpenAI gpt-6.1-sol | 7 (10-17 four of seven debugging briefs; 10-20 kernel-aux; 10-21 workloop r2 before start; 10-23 call 12 after 37 min of implementation) | 2 (10-23 07:14 and 07:46 UTC) | 5 of 6 (10-22 and 10-23 Sandbox and credential briefs) |
| Z.ai GLM-5.3 via OpenRouter | 0 | 4 (10-19 "exceed your available credits"; three 10-18 mid-run stream ends, cause unrecorded) | 4 of 4 finished tasks were other owners' in-flight work or narrow measurements, 4 to 35 min each |

Claude filter stops cluster on one topic class. All ten Opus stops were
briefs about Sandbox call 12 or sandbox_check, process credentials and
KAUTH, memory entries and private state sharing, code-signing status, or a
server-panic probe. Eight fired inside seven minutes, before any
implementation. Two fired on preservation-only tasks whose prompt inlined
the technical brief (10-22 08:22 and 09:07 UTC). The filter did not fire on
display, Qt, SimFramebuffer, IOSurface, logging-socket, fileport,
Mach-lifetime, migration, or bootstrap staging briefs.

Codex stops are the same class plus debugger-attach briefs (10-17). Codex
also finished the Sandbox subject capture, the Intel Sandbox review, the
parent-authorization round, and the credential corrections after Opus
rejected each one. The one paired stop was Sandbox call 12 on 10-23: Opus
rejected in 50 seconds; Codex implemented a 179-check backend over 37
minutes, then its provider ended the session with the same
cybersecurity-risk message.

## Cost of a filter stop

Each stop produced a Codex preservation task of 10 to 20 minutes, then a
fresh read-in on the next provider. The 10-22 and 10-23 rows put the
overhead at about 30 to 45 minutes per stop, plus the partial work of the
stopped run when it had not committed. The hourly Opus availability probes
on 10-22 added two more failed tasks and no information the limit message
had not already given (it names its reset time).

## Blockers cleared by model

From `docs/metrics/blocker-ledger.md` joined to `Co-Authored-By` trailers.
Rows before 10-19 carry no trailers for most commits.

| Day | Cleared | Attributed |
| --- | ---: | --- |
| 10-17 | 6 | Codex 4 (OOL copyout, firehose map, null fileport, timer); Fable 2 (SIMULATOR_PRODUCT_CLASS staging, memory-warnings file) |
| 10-18 | 2 | Opus 2 (datagram deadlock v45, fileport_makeport v46), both built on GLM's same-day measurement of the 103-byte socket-path truncation |
| 10-19 | 7 | Codex 7 |
| 10-20 | 0 | Codex spent the day on 22 narrowings of one SpringBoard handle blocker, then stopped at its filter at 16:50 UTC |
| 10-21 | 4 | Opus and Codex, mixed trailers |
| 10-22 | 2 | Opus and Codex, mixed trailers |
| 10-23 | 0 | paired stop on Sandbox call 12 |

Completed-thread durations where reliable (10-22 and 10-23): Opus median 79
minutes over 24 threads; Codex median 29 minutes over 47 threads, many of
them short preservation tasks.

## What the rule takes from this

0. Codex is the default dispatch. The user holds more Codex usage than
   Claude usage, and Codex has no five-hour window; Claude's session limit
   ended two productive runs on 10-22 at 17:27 UTC and both Fable fallbacks
   on 10-17 at 19:21 UTC.
1. Briefs in the filtered topic class stay on Codex and GLM-5.3. Claude
   stops them in minutes; Codex has finished most of them.
2. Capacity messages are not filter rejections. The next provider takes
   the brief now and the limited provider becomes eligible at the reset
   time its message names.
3. Preservation tasks point at the brief by path. Inlining it has drawn the
   filter on a task that changed nothing.
4. GLM-5.3 arrives as the third provider through OpenCode Go Plus, which
   removes the OpenRouter credit failures. Its finished work was narrow
   and measured; its lost work was uncommitted when the stream ended.
5. A stopped coordinator launches its replacement. The user told one
   coordinator to spawn a new T3 coordinator thread with the same first
   message when it could do nothing about a blocker; the chain of
   coordinator threads from 10-20 through 10-23 (`mcp:5cbc74c9`,
   `mcp:a70da8b3`, `mcp:4ec0d8e4`) ran the goal for days across paired
   stops without a human restart.

## Coordinator session from 09:33 UTC: GLM-5.3 takes the two paired-stopped kernel briefs

Coordinator: Anthropic claude-fable-5-1, T3 thread `e7d637a6`. Started after
commits `5dcb7e0` and `f455ebf` added GLM-5.3 as the third provider. The
previous coordinator's replacement handoff
(`.cache/evidence/native-sandbox-call12-paired-filter-preservation-20261023-sol-r1/coordinator-handoff.md`)
predates those commits and still says "no GLM"; the `CLAUDE.md` rule
supersedes it.

### Diagnosis

Two blockers sit on the critical path and both are paired-stopped (Opus and
Codex each rejected the unchanged brief), so under the current rule each goes
to GLM-5.3 once, as one narrow measured question, before the stop holds.

1. **Frame blocker.** Original SpringBoard traps in BacklightServicesHost on a
   nil `_displayStateControl`. The cause is measured: QuartzCore's
   `mach_make_memory_entry_64` on its private `vm_allocate` buffer returns
   KERN_NOT_SUPPORTED 46, so `CADisplayStateControl` gets no port. The v74
   memory-entry candidate r2 (manifest `9ae40172`, twelve files committed in
   `0d18753`, unqualified) already made original QuartzCore `stateControl`
   succeed on its r1 bytes; r2 fixed a deallocation/export race and its 18-gate
   regression was never run. The r1 regression's single failure was a workloop
   gate (exit 18) that the later v75 workloop fix (accepted `227055fc`) targets.
   Stop record: Codex r4 filter 10-22 03:27 UTC, Opus v73 filter 10-22 07:40 UTC,
   Codex r5b terminal rejection after authoring the twelve files.
2. **Iteration-cost blocker.** Original cfprefsd's Sandbox call 12 returns
   ENOSYS, so no preference persists, migration re-runs for about 1250 s on
   every replay, and SpringBoard reaches the backlight assertion only at
   1260 s. Codex authored a v79 backend (`f253108`, unqualified) before its
   rejection. Stop record: Opus 10-23 05:xx UTC in 50 s, Codex 10-23 06:32 UTC.

Bootstrap and display have no measured run that advances an original Apple
process until a kernel snapshot changes; they stay idle this round rather than
run test-only work. Containers: aux is idle (four baseline processes, no
server, prefix `wl75b` installed accepted set, `p74b` retained for candidate
r2). Bootstrap server 1313117 and display server 164 are live and untouched.

### Decisions

- GLM-5.3 runs through the T3 `opencode` provider, model `opencode-go/glm-5.3`,
  reasoning option `variant=max`. Its attribution trailer is
  `Co-Authored-By: OpenCode GLM-5.3 <noreply@opencode.ai>`; earlier GLM commits
  carried OpenRouter trailers because they ran through OpenRouter.
- Kernel rounds run one at a time in `xsim-native-aux`. Order: memory-entry
  qualification first (it is the frame blocker and is closest to done), then
  the call-12 v79 backend.
- Each GLM brief points at the stopped brief by path and hash, adds only the
  operational wrapper (commit-before-long-run, narrow question, trailer), and
  changes no technical content.
- `python3 -m unittest discover -s tests` showed 423 tests, 5 failures,
  5 skips on a clean checkout before any dispatch. The five were the two
  `test_cfprefsd_path_observer` cases and the three
  `test_migration_completion_observer` cases. Both tests built their fixture
  under the repo's `.cache/large` symlink and passed that unresolved host path
  to `docker exec`; the container mounts only `/mnt/DATA/xsim-linux-cache`, so
  the fixture never started and `ready` never appeared. Resolving the
  directory through the symlink fixes all five (coordinator commit, bootstrap
  test files, no observer or fixture change). The five skips are
  environment-gated (clang-19, gdb on the host, frozen bridge dylib).

### Dispatches

| # | Owner | Provider | Brief | Measured run |
| --- | --- | --- | --- | --- |
| 1 | kernel-aux | opencode-go/glm-5.3 | memory-entry r4 brief (`6f55c4e8`, checkpoint thread item 0) plus candidate r2 state | 18-gate regression and original QuartzCore stateControl probe on `xsim-native-aux`; freeze a qualified snapshot or report the exact failing gate |
| 2 | kernel-aux, after 1 | opencode-go/glm-5.3 | call-12 technical brief (`aa51f3d8`) plus v79 state | `sandbox_backend_probe` under the v79 server on aux; freeze or report |
| 3 | bootstrap, after 1 qualifies | codex gpt-6.1-sol | adopt the frozen snapshot on a new prefix | one original SpringBoard replay past the backlight assertion |

### Daily review schedule moves to a cheap model

The disabled daily chief-of-staff review was bound to the 2026-10-16
coordinator thread and would have run on Fable. The user re-enables it only on
a cheap fast model (DeepSeek Flash or GLM Flash). A new top-level T3 thread on
`opencode-go/glm-5.3-flash` (reasoning high, full access) now owns the
schedule: daily at 18:00 local, bound to that thread. Its prompt is review-only:
read the Status blocks, the newest coordination note, the ledger and CSV; add
the day's metrics row with a conservative counting rule; append a daily-review
section to the coordination note with proposed next runs marked "for the live
coordinator to decide"; commit docs only. It never dispatches, builds, enters a
container or pushes. Dispatching stays with the live coordinator thread. The
new task is `xsim-cos-daily-review-flash-2026-10-23`, bound to T3 thread
`mcp:936609d2`, first run 2026-10-23 18:00 local; the old disabled task from
2026-10-16 is deleted.

### Dispatch 1 result: memory-entry r2 on the v75 bytes passes original QuartzCore

GLM-5.3 (`opencode-go/glm-5.3`) finished the memory-entry qualification round
in about 50 minutes with no filter or capacity stop, three commits (`bc3310a`,
`28b9e35`, `b8b1bbf`) and aux returned to its idle baseline. Evidence
`.cache/evidence/native-memory-entry-qualification-20261023-glm-r1/summary.json`.

- Original QuartzCore `548b9d4a` through the owned probe on the composed
  provider (host adapter `33b4bc9e`, simulator adapter `04c534e9`, server
  `61ce632a`, prefix `p74c`): mainDisplay LCD id 1, stateControl non-nil, the
  peer maps the exported six-byte state and reads the same bytes from the same
  memfd backing. Exit 0. This is the component fix for the frame blocker.
- 18-gate regression: 17 pass; the workloop gate exits 18 at its duplicate
  SYNC_WAKE step. The coordinator verified that the accepted v68 bytes and the
  v75 candidate fail that gate with the same exit and stdout
  (`native-workloop-lifecycle-20261022-r1/runs/gates-{accepted,candidate}-r1/workloop.json`),
  so the failure predates the change and bootstrap already runs with it.

Decision: the release criterion is no regression against the accepted bytes.
GLM freezes the measured composition as `native-memory-entry-v76-provider-r1`
with the workloop gate recorded as an identical baseline exception (dispatch
1b). Bootstrap then adopts it on a new prefix and replays original SpringBoard
past migration (dispatch 3). The duplicate-SYNC_WAKE gate becomes a separate
kernel question only if an original process is measured hitting it.

### Dispatch 1b result: memory-entry v76 release frozen

GLM-5.3 froze the measured composition as
`/mnt/DATA/xsim-linux-cache/native-memory-entry-v76-provider-r1` (snapshot
`f9badbb4`, 39 payloads, files 0444, directories 0555), with the workloop gate
exit 18 recorded as a baseline exception identical on the accepted bytes, and
numbered receiving steps in its `receiving.md`. Independent verification is in
`.cache/evidence/native-memory-entry-release-20261023-glm-r2/verify-release-r1.json`.
Commits `bd4aa82`, `b048c0e`. No Apple process, build or server ran; aux idle.

Known integration debt: the v76 server `61ce632a` carries the memory-entry
admission on the pre-v77 server source, while the Sandbox lineage (v77
credentials, v78 subject diagnostic, v79 call-12 backend) is a different
server line. Both are patches on the same darlingserver source; a later
kernel round composes them into one server once both are qualified. Until
then bootstrap adopts v76 alone.

### Dispatches 2 and 3, in parallel

| # | Owner | Provider | Brief | Measured run |
| --- | --- | --- | --- | --- |
| 3 | bootstrap | codex gpt-6.1-sol, max reasoning, standard tier | `.cache/evidence/bootstrap-memory-entry-v76-20261023-r1/coordinator-brief.txt` | adopt v76 over `227055fc` on a new short prefix; one untraced original SpringBoard replay past migration; does SpringBoard pass the backlight int3 at VM 0x7170a and does SFB receive a presentation |
| 2 | kernel-aux | opencode-go/glm-5.3, max | `.cache/evidence/native-sandbox-call12-qualification-20261023-glm-r1/coordinator-brief.txt` pointing at the unchanged call-12 brief `aa51f3d8` | v79 call-12 backend under the v78 server lineage on aux; `sandbox_backend_probe` per-case truth table; freeze or report |

### Dispatch 2 result: Sandbox call-12 v79 backend qualified and frozen

GLM-5.3 qualified the unchanged call-12 brief (`aa51f3d8`) that Opus and Codex
had both rejected, in about 75 minutes with no stop. On aux, with the original
`libsystem_sandbox` driving every request through the real server transport,
the candidate server `7afed176` (v78 source plus the v79 patch) returns 0 for an
unconfined task's real O_RDONLY|O_CREAT descriptor on a writable directory, and
the truthful error for a closed descriptor (EBADF), a negative descriptor
(EINVAL), a read-only directory (EROFS) and an UNKNOWN caller (EOPNOTSUPP); the
call-2 self-query is byte-identical to the baseline. Boundary matrix
187/188/97 with zero failures on both baseline and candidate; subject trace
191 records, none dropped. Release
`/mnt/DATA/xsim-linux-cache/native-sandbox-call12-v79-provider-r1` (manifest
`9924fead`, 23 payloads), verified three ways. Commits `aa4ac9b`, `c217fcb`,
`8292cba`. Aux idle. Component result; the original cfprefsd persistence
replay is bootstrap's to measure.

The third-provider rule has now cleared both paired-stopped briefs on its
first day: two GLM qualification rounds, one release round, zero filter or
capacity stops, eight kernel-aux commits.

### Dispatch 4: integrate both releases into one server line

v76 and v79 replace each other's server. GLM-5.3 now builds one provider
(`native-integrated-v80-provider-r1`): v78 server source plus the v79 call-12
patch plus the memory-entry server patches candidate r2 carried; v78 adapters
plus the r2 `anonymous_vm.c` change. Four gate sets must pass unchanged
(memory-entry probe and test, call-12 truth table and boundary matrix,
18-gate regression with the known workloop exception, v77/v78 credential and
subject regressions). Brief
`.cache/evidence/native-integrated-v80-20261023-glm-r3/coordinator-brief.txt`.
Bootstrap's next replay after the running v76 round adopts v80 if it is ready,
otherwise v79 alone to measure preference persistence.

### Dispatch 3 result: six original progress frames reach Qt; SpringBoard dies by SIGKILL, site uncaptured

Codex adopted v76 as composition `4845be9e` on `bootstrap-v76-prefix` and ran
one untraced 1,576-second original replay (commits `37183f0`, `6588adf`,
`f618337`; evidence `.cache/evidence/bootstrap-memory-entry-v76-20261023-r1/final-summary.json`,
receiving snapshot `214137a0`).

- **Presentation: yes.** Original backboardd, in two lifetimes, sent three
  full SimFramebuffer presentations each; all six payload hashes match Qt's
  receive and paint records. The screen is the boot progress bar, black with a
  gray bar, 1170x2532 BGRA. `current-frame-r1/qt-window.png` is the capture.
  This is scoped acceptance-check-3 evidence for a progress screen only. No
  home screen, app, input or continued rendering is claimed.
- **Backlight passage: not established.** No SpringBoard SIGTRAP in the whole
  window, but the first SpringBoard exits 0 after backboardd's SIGILL, and its
  two replacements receive SIGKILL at 1,336 s and 1,532 s. Backboardd's three
  lifetimes end SIGILL, SIGSEGV, SIGILL. No debugger attached (the post-window
  observer's selector rejected its own process; GDB never started).
- **Measured new obstacle, display-owned.** After each group of three full
  presentations, the fourth uses rectangles `(226, 1230, 718, 12)` with flags
  24: a partial update of the progress-bar region. The listener's
  `identity_rect.h` guard rejects nonzero origins, the exporter returns -1 and
  the listener restarts; backboardd dies shortly after. Causation is unproved
  but the order is recorded in both lifetimes.
- Staging: new prefixes lack `private/var/tmp`, which launchd_sim needs;
  creating it outside the live overlay left a stale lookup until a same-prefix
  server restart. The new-prefix procedure should create it before first start.

Bootstrap rolled back to `227055fc` on `bootstrap-v75-prefix` (server
2327522/host 2604355/start 17200527), owner checks 20/20, bridge 215275 kept.
Blocker lines, gate rows and metrics unchanged. Decision: display fixes the
partial-rect presentation first (dispatch 5, Codex, not a filtered topic);
bootstrap's next replay adopts the integrated v80 plus the display handoff and
captures SpringBoard's SIGKILL sender if it recurs.

### Dispatch 5: display accepts the nonzero-origin partial presentation

Codex (gpt-6.1-sol, max reasoning, standard tier) extends the listener's
identity contract in `native/display/iosurface_export.c` and
`identity_rect.h` to accept a presentation whose identical rectangles lie
within the surface and seeded canvas at a nonzero origin, copying only those
pixels at the same position; everything else keeps returning the truthful
error, and the round decides from the capsule records whether a rejection must
tear down the listener. Three checks: the captured tuple replayed from
capsule `214137a0` paints with only that rectangle changed; existing listener
regressions pass; the original Core Animation client the display harness
drives on `xsim-display` still paints. Brief
`.cache/evidence/display-partial-rect-20261023-r1/coordinator-brief.txt`.
Display's Status block is stale (it still names the backlight trap) and the
round updates it to the measured partial-rect rejection.

Order of the next bootstrap replay: integrated kernel v80 (dispatch 4) plus
the display handoff from dispatch 5 over `227055fc` on a new prefix with
`private/var/tmp` created before first start; capture SpringBoard's SIGKILL
sender if it recurs.

### Dispatch 5 result: listener accepts the partial rectangle; display handoff frozen

Codex passed all three display checks (commits `d50f293`, `ceb92e2`,
`3137f50`, `5a4db49`, `8dbd95a`, `35847b9`): the captured tuple exports 0 with
no byte outside the rectangle changed, the existing listener regressions pass,
a rejection now returns ENOTSUP 45 and keeps the client connection, and the
original Core Animation client still paints four frames. The captured surface
is full-frame 1170x2532, stride 4864, BGRA. Handoff
`/mnt/DATA/xsim-linux-cache/display-partial-rect-host-handoff-20261023-r2`
(snapshot `4809c9d6`, 103 payloads, listener `020db828`), verified by the
coordinator. Display's Status block now names the measured partial-rect
rejection.

### Dispatch 4 stop: GLM-5.3 capacity limit mid-integration

GLM-5.3 built the integrated v80 candidate (server from the v78 source plus
the v79 call-12 patch plus both memory-entry server patches; v78 adapters with
r2's `anonymous_vm.o`), passed gate set (a) memory-entry (commit `6096057`) and
gate set (b) call-12 (commit `1c83213`), then its provider ended the session
at 12:06 UTC with "Go usage limit exceeded" after 45 minutes, no reset time
named. Capacity stop, not a filter. The 18-gate regression it had started kept
running as an orphan host process against the live candidate server on prefix
`v80a`. Record: `.cache/evidence/native-integrated-v80-20261023-glm-r3/capacity-stop.json`.
Per the rule the next provider takes the unchanged brief now.

### Dispatches 6 and 7, in parallel

| # | Owner | Provider | Brief | Measured run |
| --- | --- | --- | --- | --- |
| 6 | bootstrap | codex gpt-6.1-sol | `.cache/evidence/bootstrap-v76-partial-rect-20261023-r2/coordinator-brief.txt` | v76 plus the display handoff over `227055fc`; one untraced original replay of at least 1600 s: does backboardd survive its fourth presentation, does SpringBoard survive migration and pass the backlight assertion, what does Qt show, who sends any SIGKILL |
| 7 | kernel-aux | codex gpt-6.1-sol (continuation of GLM's unchanged brief) | `.cache/evidence/native-integrated-v80-20261023-sol-r4/coordinator-brief.txt` | wait for the orphan 18-gate run, answer gate sets (c) and (d) from records or by re-running, freeze v80 or stop, restore aux |

GLM-5.3 becomes eligible again when its OpenCode limit resets; the time is
not known. Today it cleared both paired-stopped briefs and two thirds of the
integration before the limit.

### Reasoning-effort policy and the OpenCode limit

The user's OpenCode dashboard at about 12:25 UTC: rolling limit 100% used,
resets in 2 h 28 min (GLM-5.3 eligible again at about 14:55 UTC); weekly 40%
used, resets in 2 days 11 h; monthly 20%; 521 requests and 82.1 M tokens this
period, 99% on GLM-5.3. Today's three completed GLM rounds and the stopped
fourth all ran at reasoning `max`, inherited from the earlier Codex dispatch
convention without a cost check. The user asked why not high or xhigh.

Policy from now on: GLM-5.3 dispatches use `variant=high`; Codex dispatches
use `reasoningEffort=xhigh`; `max` only for a round whose single question is
a hard design or debugging decision (naming a new trap site, choosing a
backend contract), never for release, continuation, replay or gate-running
rounds. The two Codex rounds already running keep their settings. The weekly
OpenCode budget is the next ceiling, so GLM takes filtered-class briefs only
and nothing Codex can do.

### Dispatch 7 result: v80 passes the regression gate; one stale credential assertion stops the freeze

Codex finished the integration gates (commits `c394eb8`, `70d396c`, `686e40a`,
`4552f22`; evidence `.cache/evidence/native-integrated-v80-20261023-sol-r4/`).
Gate set (c): 17 of 18 pass, only the byte-identical accepted workloop exit 18.
Gate set (d): the thread-credential contract probe fails one check of 21 and
one of 8: `native/thread_credential_probe.c:127` asserts that call 12 with
descriptor UINT64_MAX returns ENOSYS 78, and v80 returns EINVAL 22. That
assertion encoded the pre-v79 server, when every call 12 was ENOSYS; the
qualified v79 contract answers an invalid descriptor with EINVAL. Codex
changed no expectation and froze nothing, as its brief required. Aux is
restored and verified.

Decision: dispatch 8 (Codex, xhigh) measures the unchanged frozen probe
against the frozen v79 release first; only if v79 gives the same 22 does the
one assertion move to the v79 contract, the probe is rebuilt and rerun on v80
and v79, and v80 is frozen. Brief
`.cache/evidence/native-integrated-v80-20261023-sol-r5/coordinator-brief.txt`.

### Dispatch 8 result: integrated v80 frozen

Codex (xhigh) showed the frozen v79 release fails the same stale check with
the same `r=-1, errno=22`, moved only that assertion to the v79 contract,
rebuilt the probe (source `0f5e246c` to `9c3c1213`, binary `85606226` to
`ee584ad7`), and reran: `contract` 21/21 and `fork-pressure` 8/8 on both v79
and v80. All four gate sets now pass. Release
`/mnt/DATA/xsim-linux-cache/native-integrated-v80-provider-r1`, snapshot
`ca313a28`, 253 payloads, verified by both verifiers and again by the
coordinator. Commits `f877ad5`, `4dd4c03`, `ea5dcb5`, `fae42f6`. Aux restored
to the accepted bytes. Evidence
`.cache/evidence/native-integrated-v80-20261023-sol-r5/summary.json`.

One provider now carries the memory-entry admission, the per-thread
credentials, the Sandbox subject diagnostic and the call-12 backend over the
accepted v75 base. Bootstrap's next replay (dispatch 9, after the running
v76-plus-listener replay reports) adopts v80 plus the display handoff.

### Dispatch 6 result: partial updates pass; darlingserver panics in semaphore_block at 850 s

Codex adopted v76 plus the display listener as composition `2a9ad2c5` on
`bootstrap-v7p-prefix` (commits `7aad601`, `4b85c27`; evidence
`.cache/evidence/bootstrap-v76-partial-rect-20261023-r2/final-summary.json`).
The fourth nonzero-origin presentation exports 0, and one listener carries
1,427 exports from the same original backboardd, 1,424 of them partial
updates, each matched to a Qt paint: the progress bar fills. The display
obstacle from dispatch 3 is cleared in the measured sense, but the Blocker
line it would have cleared was never promoted, so the ledger counts no clear.

Then darlingserver panics: `semaphore_block` at its build's
`duct-tape/xnu/osfmk/kern/sync_sema.c:635`, the default case of the wait-result
conversion switch (reference `osfmk/kern/sync_sema.c:605-622` in the read-only
XNU clone), about 850 seconds after registration, before datamigrator
completes. The adapter then reports `semaphore_timedwait failed (internally):
-111`, a consequence of the dead server socket. Every active original ends
SIGKILL with no sender named. Bootstrap's Blocker line now names this panic;
PORTING gained its row; today's metrics row is 0 cleared, 1 new. Bootstrap
keeps `2a9ad2c5` on `bootstrap-v7p-prefix` with a recovered server.

Decisions: (9) bootstrap replays v80 plus the listener now, with the panic
context added to its brief, because cfprefsd's first write lands at about
200 s and the persistence answer does not need the full window; (10) kernel
takes the panic as one narrow measured question, a diagnostic server that
logs the actual wait result, semaphore and owning Darwin thread in that
default case before aborting, frozen over v80 for bootstrap. Server panics
are in the class Claude's filter stops; Codex is tried first under the rule,
GLM-5.3 takes the unchanged brief at its 14:55 UTC reset if Codex rejects it.

### Dispatch 10 stop: Codex filter on the semaphore-panic brief, late in the round

Codex (xhigh) worked the panic brief for 34 minutes, committed the v81
diagnostic build (`6310b2c`, `bb37f36`), installed it on aux, reached the
diagnostic through a controlled gdb injection on its own server, and was
running the 18-gate regression when its provider ended the session with
"This content was flagged for possible cybersecurity risk" at 13:29 UTC. Not
an initial-screening stop. Record:
`.cache/evidence/native-semaphore-panic-20261023-sol-r1/filter-stop.json`.
The regression kept running as an orphan on prefix `sem81b`;
`tests/test_semaphore_panic_observer.py` was left modified and uncommitted.

Per the rule: (1) a Codex preservation round (dispatch 11, reasoning high,
brief by path) waits for the orphan run, checkpoints the authorized work as
UNQUALIFIED, restores aux and writes the resume handoff; (2) the unchanged
brief goes to GLM-5.3 at its 14:55 UTC reset (one-shot wake-up scheduled for
17:58 local), skipping Claude for this class; (3) if GLM also rejects it,
the brief stops under the three-provider rule.

### Dispatch 9 interim: the first preference write still does not persist on v80

Bootstrap's v80 replay (composition `b2202604`, `bootstrap-v80-prefix`,
commit `6f96100`) records original cfprefsd creating
`com.apple.PrototypeTools.plist` at 203.8 s and deleting it 23 ms later, no
MODIFY event, no persisted file. So a server that answers call 12 with 0 for
an unconfined task's descriptor is not sufficient on the real path: either
cfprefsd's real request does not get 0, or CoreFoundation fails at a later
site. The replay continues; the call-12 reply and the next site are not
captured in this untraced run. v80 carries the opt-in subject trace from v78,
so the next bootstrap step can read cfprefsd's actual call-12 record without
a debugger.

### Dispatch 11 result: v81 round preserved, aux restored

Codex (high) preserved the stopped round as UNQUALIFIED in `9f02b13`. The
orphan regression ended on its own at 13:30:12 UTC with 17 of 18 gates passed
and the workloop gate at its baseline exit 18, so v81's regression answer is
in hand. No release was frozen; the reproduction attempts and the freeze
remain. Aux is back on the accepted bytes with no server, bridge or tracer.
Resume point:
`.cache/evidence/native-semaphore-panic-preservation-20261023-sol-r1/handoff.md`.
GLM-5.3 resumes from it at its reset.

### Dispatch 9 result: v80 completes migration; backboardd then segfaults, SpringBoard is killed

Codex (xhigh) adopted the integrated v80 plus the listener as composition
`b2202604` on `bootstrap-v80-prefix` and ran one 1,856-second untraced replay
(commits `2ee2ed0`, `6f96100`, `af0ab27`; evidence
`.cache/evidence/bootstrap-v80-20261023-r3/final-summary.json`, handoff
beside it). Findings:

- Preference persistence: no. cfprefsd's first plist is created at 203.8 s
  and deleted 23 ms later; 114 create/delete cycles, no MODIFY; no migration
  plist persists. The call-12 reply for cfprefsd's real request is not
  captured, and neither is any later failing site.
- Datamigrator exits 0 at 1,555 s. The server never panics; the migration-time
  panic obstacle counts as cleared on this one bounded run.
- The listener serves 3,641 exports (3,632 partial) without a restart; the
  first backboardd survives until after migration.
- New blocker: the first backboardd exits SIGSEGV at 1,571.8 s, sixteen seconds
  after migration; Qt shows a black frame; SpringBoard exits SIGKILL at 1,627 s,
  sender unnamed. Launchd restarts both and the progress bar returns.
- Today's metrics row is now 1 cleared, 2 new. Bootstrap retains v80 (server
  436571/host 939615/start 17809395), bridge 215275 kept.

Decisions: (12) bootstrap runs one capture replay on the retained v80 prefix,
no reinstall: a qualified signals-only observer on original backboardd from
late migration to name its post-migration fault site; the v80 subject trace
read for cfprefsd's real call-12 record; the qualified cfprefsd path observer
for the operation that fails after it; and a non-attaching signal-generation
trace for SpringBoard's SIGKILL sender if one qualifies offline first. GLM
finishes the v81 diagnostic at its reset with bounded reproduction so a panic
recurrence is captured in later replays.

### Dispatch 12 stop: Codex filter on the capture brief, replay left running

Codex (xhigh) worked the capture brief for 40 minutes: it qualified the
signals-only observer and both cfprefsd observers on the synthetic cases,
fixed the PID-guard estimate with an authenticated namespace counter
(commits `e20f775`, `307e3bf`), restarted the retained v80 server with the
subject-trace variables, passed the warmup (v80 truthfully answers the
warmup's invalid descriptor with EBADF, so its old ENOSYS expectation is
retired), lost one controller attempt at 138 s to the old PID guard, and
started a second attempt whose detached controller was still replaying when
the provider ended the session at 14:27 UTC with the cybersecurity flag.
Record: `.cache/evidence/bootstrap-v80-capture-20261023-r4/filter-stop.json`.
The coordinator leaves the orphan replay to finish; its records land in the
round directory. A Codex preservation round (dispatch 13, high, brief by
path) then waits for it, reads what it captured, runs the owner checks and
checkpoints it. GLM-5.3 takes whatever remains uncaptured at its reset.

Two late Codex filter stops in one afternoon, both after 35 to 40 minutes of
real work on debugger and server-panic briefs, cost about an hour of
provider time each but little evidence, because both rounds committed
early and their detached runs completed on their own. Keep the
commit-early rule on every brief.

### Dispatch 13 result: the orphan replay captured both answers

Codex's preservation round (`ce602b5`) read the records the detached replay
left: it ran to its 1,750-second deadline and cleaned up by itself.

- **backboardd's post-migration fault site** is PC `0x7b10863a7c8f`, original
  `libunwind.dylib` VM offset `0x6c8f`, siginfo address 0, captured by the
  qualified signals-only observer attached at 1,400 s. The backtrace is
  unresolved. A fault inside the unwinder after migration points at an
  exception being thrown and unwound in backboardd; what was thrown, from
  where, is the next capture.
- **cfprefsd's real call 12 returns EACCES** on v80, 118 times in the subject
  trace, followed by CoreFoundation's -1, "Path not accessible" and the
  unlink. The coordinator checked the environment: the v42 Preferences
  directory is owned by uid 0 mode 0755, while every simulator process runs as
  Linux uid 0 with Darwin credential 1000. The v79 parent authorization judged
  the Darwin UID against a root-owned directory and denied what the kernel's
  own file operations, performed as uid 0, allow. On a real system the two
  credentials coincide; here they do not.

Bootstrap keeps v80 (server 2917644/host 3561027/start 18127188), owner
checks 20/20, 434 tests pass.

Decisions for GLM-5.3's reset: (14) kernel corrects the call-12 parent
authorization so it uses the credential the file operations use, re-runs the
truth table and credential regressions, and freezes v82 over v80 (brief
`.cache/evidence/native-sandbox-call12-eacces-20261023-glm-r1/coordinator-brief.txt`);
(15) bootstrap captures the exception backboardd throws after migration and
resolves the unwinder backtrace on the retained v80 prefix. The v81 panic
diagnostic drops below both; the panic did not recur in two long windows.

### Dispatches 14 and 15 sent to GLM-5.3 at its reset (14:59 UTC, reasoning high)

| # | Owner | Brief | Measured run |
| --- | --- | --- | --- |
| 14 | kernel-aux | `.cache/evidence/native-sandbox-call12-eacces-20261023-glm-r1/coordinator-brief.txt` | reproduce cfprefsd's EACCES with the probe in a root-owned 0755 directory as a NONE task at Linux uid 0; correct the credential the parent authorization uses; truth table, matrix and credential regressions; freeze v82 server-only over v80 |
| 15 | bootstrap | `.cache/evidence/bootstrap-v80-exception-capture-20261023-glm-r5/coordinator-brief.txt` | one replay on retained v80 with a qualified exception-throw observer on backboardd from the end of migration; name the exception, reason, throw site and the symbolized unwinder backtrace |

The v81 panic brief (dispatch 10) stays preserved at its resume point and is
not re-dispatched while both of these run; the panic has not recurred in two
long windows.

## Daily review (added 18:02 local by the scheduled GLM-5.3-Flash pass)

This is a review-only summary from the daily chief-of-staff task (`task
id` `xsim-cos-daily-review-flash-2026-10-23`); it dispatches nothing, builds
nothing, enters no container and pushes nothing. Counting rule: a clear or a
new blocker counts only when a `Blocker:` line changed in a commit whose
message or note names a measured run on the owner's live container with an
evidence path under `.cache/evidence` (CLAUDE.md rule 9); unsure means zero.

### Commits since yesterday, grouped by workstream (82 total)

- **kernel (xsim-native-aux, 35 + one probe commit `c217fcb`)**: memory-entry
  r2 composed and qualified on the v75 bytes (`bc3310a`, `28b9e35`,
  `b8b1bbf`), frozen as v76 release (`bd4aa82`, `b048c0e`); call-12 v79 backend
  planned, fixed, qualified and frozen on aux (`aa4ac9b`, `c217fcb`,
  `8292cba`); integrated v80 built (`6096057`, `1c83213`, `5bcc4fa`),
  qualification continued after the capacity stop (`c394eb8`, `70d396c`,
  `686e40a`, `4552f22`), stale call-12 assertion re-baselined and v80 frozen
  (`f877ad5`, `4dd4c03`, `ea5dcb5`, `fae42f6`); v81 semaphore diagnostic built
  (`6310b2c`, `bb37f36`) and preserved UNQUALIFIED after the filter stop
  (`9f02b13`, `f253108`); earlier-line preservation from yesterday evening
  (`534fcfd`, `569db31`, `1ace57c`, `2fbaefe`, `7cd819a`, `6801c5c`,
  `7518277`, `f009dd1`, `bc66866`, `d4f27a0`).
- **bootstrap (12 plus the recorded bootstrap-result commits `af0ab27`, `4b85c27`)**: v76
  replay planned, run and recovered (`37183f0`, `6588adf`, `f618337`);
  partial-rectangle replay recorded (`7aad601`, `4b85c27`); v80 adoption and
  cfprefsd persistence recorded (`2ee2ed0`, `6f96100`, `af0ab27`); capture
  gate prep and preservation (`e20f775`, `307e3bf`, `ce602b5`); startup
  preflight refuses retained PID files (`7a97f11`); paired provider-stop
  preservation (`f61bb06`); subject capture and gate lines before dispatch
  (`e51f43b`, `8b341de`, `295ba6c`, `b81f0e8`, `19b460a`, `9d7979a`).
- **display (6)**: partial fixture failure preserved (`ceb92e2`), nonzero-origin
  plan checkpointed (`d50f293`), captured-rectangle and listener-connection
  gates passed (`3137f50`), original Core Animation identity and Qt paint gates
  passed (`5a4db49`), recorder confirmed (`8dbd95a`), handoff r2 frozen
  (`35847b9`).
- **coordination, docs, tests (29)**: dispatch/decision notes (the 12
  `coordination:` commits), delegated-work rule updates (`5dcb7e0`,
  `f455ebf`), the daily-review schedule move (`30681a1`), progress fallback
  preservation (`ea1bab7`), observer fixture path fix (`373af08`).

### Owner `Blocker:` lines verbatim

- bootstrap: `Original backboardd exits with SIGSEGV after data migration
  completes, and original SpringBoard then exits with SIGKILL.`
- kernel (xsim-native-aux): `Original cfprefsd creates a preferences plist,
  but the server still rejects Sandbox call 12 with ENOSYS before validating
  its descriptor or confinement state, and CoreFoundation deletes the empty
  file.`
- kernel (xsim-native): `Original runningboardd's taskNameForPID denies
  SpringBoard at its cached mach-task-name sandbox precheck, leaving the
  process lookup nil.`
- display: `Original backboardd's fourth SimFramebuffer presentation is a
  nonzero-origin partial update rejected by bootstrap's accepted listener,
  after which backboardd dies.`
- mach-aux: `Original logd, notifyd and runningboardd survive launchd_sim
  unload's SIGTERM for more than 45 seconds, and their shutdown has not been
  retried with corrected signal event delivery.`

### PORTING.md rows/tables changed since yesterday

`4b85c27` recorded the partial-rectangle passage row and added the
darlingserver `semaphore_block` panic row; `af0ab27` recorded the integrated
v80 replay (migration completes in 1,555 s server live; backboardd SIGSEGV at
1,571.8 s); the earlier commits in the list recorded the v75 replay,
preference-write, SpringBoard-observation and subject-capture gate rows. The
"Acceptance evidence still needed" list text itself is unchanged; all four
acceptance checks remain unmet.

### Offline-only work and refusals

Preservation-only, UNQUALIFIED, or checkpoint work after provider stops:
`f61bb06`, `f253108`, `f009dd1` (paired stops), `ce602b5` (dispatch-12 stop),
`9f02b13` (v81), `ea1bab7` (docs fallback). No owner note reports a refusal to
debug; the two refusals of the afternoon are provider filter stops below.

### Filter/capacity stops recorded since yesterday

- Opus filter: Sandbox call-12 and process-credential class, 10-22 and 10-23
  (~05:xx UTC, stop in 50 s).
- Codex filter, call-12 brief, 10-23 06:32 UTC, after 37 min of
  implementation; `f253108` preserved it.
- Codex capacity 10-23 07:14 and 07:46 UTC.
- GLM-5.3 capacity 12:06 UTC ("usage limit exceeded" between gate sets a and
  b; reset named ~14:55 UTC from the dashboard).
- Codex filter on the semaphore-panic brief 13:29 UTC (dispatch 10) and on
  the capture brief 14:27 UTC (dispatch 12), both 34–40 min in, both after
  committing early.

### Counting decision for today

The row `1,2,2026-10-23,1,64,51,13` (written by `af0ab27`) is confirmed, not
duplicated: no `Blocker:` line changed since. Dispatch 13's orphan capture
(backboardd fault inside original libunwind.dylib offset `0x6c8f`;
cfprefsd's real call-12 reply EACCES, 118 times, against the root-owned v42
Preferences directory while the kernel's own file operations run as uid 0)
only narrows the two already-counted obstacles: zero clears and zero new on
top of `af0ab27`.

Stale-Status flags for the owners:
- display's Blocker still names the nonzero-origin rejection although the
  measured dispatch-5 fix and the measured replays (`4b85c27`: 1,427 exports;
  `af0ab27`: 3,641 exports, 3,632 partial, one listener) answer it; the
  ledger counts no clear until the line is promoted under rule 9.
- kernel-aux's Blocker still names ENOSYS before descriptor validation, but
  today's capture measured the real reply as EACCES, which did not reach the
  Status block before dispatch 14 started.

### Proposed next measured runs (for the live coordinator to decide)

- **bootstrap**: already dispatched (15) to GLM-5.3 at 14:59 UTC — one replay
  on the retained v80 prefix with the qualified exception-throw observer on
  backboardd from the end of migration; name the exception, reason, throw
  site and symbolized unwinder backtrace; keep the cfprefsd EACCES record
  against the v42 directory ownership. (for the live coordinator to decide)
- **kernel (xsim-native-aux)**: already dispatched (14) to GLM-5.3 — use the
  credential the file operations use in the call-12 parent authorization,
  re-run the truth table, boundary matrix and credential regressions, freeze
  v82 server-only over v80, then bootstrap adopts v82 + the frozen display
  handoff on a new prefix with `private/var/tmp` pre-created. (for the live
  coordinator to decide)
- **display**: no separate owner run; its next live measurement rides on
  bootstrap's v82-plus-handoff replay, which measures the frozen
  `display-partial-rect-host-handoff-20261023-r2` listener end to end and
  would also let display's Blocker line be promoted. (for the live
  coordinator to decide)
- **mach-aux (dormant)**: one corrected signal-termination probe for logd,
  notifyd and runningboardd surviving launchd_sim unload's SIGTERM, run only
  when the coordinator next frees aux. (for the live coordinator to decide)

### Dispatch 14 result: v82 corrects the call-12 credential, frozen server-only over v80

GLM-5.3 (high) reproduced the failure on v80: a NONE task with Darwin
credential 1000 running as Linux uid 0 gets EACCES from call 12 in a
root-owned 0755 directory while its own open-for-write, rename and unlink
there all succeed; v80 failed exactly the 11 DAC cases where the Darwin
credential denied what the Linux-uid-0 operations permit. The correction
makes `authorizeParent` evaluate the operating credential, the Linux thread
credential that performs the file operations, read through the server's
existing process identity, with the Darwin subject kept as request binding
only; XNU evaluates VWRITE with the operating context's credential
(`bsd/vfs/kpi_vfs.c:1676-1684`, `bsd/vfs/vfs_subr.c:9293-9420`). Truth table,
boundary matrix (zero failures in all three subject modes with DAC
expectations derived from the process's own raw opens), EROFS, UNKNOWN,
call-2 preservation and the credential regressions (21/21, 8/8) all pass.
Release `/mnt/DATA/xsim-linux-cache/native-sandbox-call12-v82-provider-r1`,
snapshot `33e0b408`, 25 payloads, only `/usr/bin/darlingserver` changes
(`9ddda22c` to `357ac0ab`), verified by the coordinator. Commits `e0d132a`,
`c7593c9`, `21fda40`, `04622c7`. Aux idle on accepted bytes.

The daily review on GLM-5.3-Flash ran at 18:02 local (`1da0b5b`): it kept
today's row at 1 cleared, 2 new without duplicating it and appended its
section to this note. First run behaved.

Next for bootstrap, after the running exception capture frees the container
(dispatch 16): adopt v82 over the retained v80 composition on a new short
prefix and measure whether `com.apple.PrototypeTools.plist` persists with
bytes and whether the migration-completion plist persists so a second boot on
the same prefix skips the 25-minute migration.

### GLM-5.3 budget after the reset (dashboard at about 16:30 UTC)

Rolling 52% used, resets in 3 h 43 min; weekly 61% used, resets in 2 days
7 h; monthly 30%; 843 requests, 125.4 M tokens, 97% GLM-5.3. Two concurrent
rounds at reasoning high (the v82 correction, 75 min, and the exception
capture, still running) moved the weekly figure from 40% to 61% in about
ninety minutes: roughly 7 to 8 weekly points per round-hour. The weekly
limit, not the rolling one, is now the binding constraint: about five
round-hours remain before Sunday's reset.

Rules from here: GLM-5.3 runs one round at a time, only for briefs in the
class Codex and Claude filter (Sandbox, credentials, memory entries, server
panics, debugger attachment); everything else, including the v82 adoption
replay, goes to Codex at xhigh. Keep roughly a quarter of the weekly budget
in reserve for a filter-stopped brief that nothing else can take. The v81
panic diagnostic stays parked unless the panic recurs.

### Dispatch 15 cancelled after 130 minutes; two replays lost to one symbol name

The GLM-5.3 exception-capture round was cancelled at 17:08 UTC, not by the
coordinator (presumed the user, after the budget reading). Its record:
`.cache/evidence/bootstrap-v80-exception-capture-20261023-glm-r5/cancellation-stop.json`.
It committed `4aaacb7`, `43dfe1f` and `945fd98`, qualified an exception
observer, and ran two full replays (replay-3 and replay-6) in which the
observer attached to original backboardd at 1,400 s, resolved and
authenticated the live `objc_exception_throw` site, then aborted on the same
configuration error both times: the controller asked for `__cxa_throw` while
original libc++abi's symbol key is `___cxa_throw`, and the "fix" between the
attempts did not reach the controller. The fault recurred unobserved both
times, 17.9 s after migration, same signature as before; cfprefsd's call 12
answered EACCES in all 103 new trace records on the unchanged v80. Three
observer files are left modified and uncommitted; the retained v80 server is
gone from the bootstrap container. Replays 4 and 5 stopped before loading an
original (a moved HEAD and a transient iokitd).

Cost: roughly two hours of GLM at reasoning high for a config bug that a
five-second symbol-table check would have caught. Lesson for the next brief:
require the observer's site list to be resolved against the live mapped
images and printed before the long window starts, and fail the attempt there.

Decisions: (16) Codex (xhigh) preserves that round's state first, then adopts
v82 and measures persistence and whether a second boot skips migration
(brief `.cache/evidence/bootstrap-v82-20261023-r6/coordinator-brief.txt`,
addendum). (17) The exception capture resumes only after v82: if the second
boot skips migration, the fault point arrives in a few minutes instead of 27,
and one short GLM round with the corrected symbol key, or
`objc_exception_throw` alone, answers it cheaply. GLM is otherwise idle.

### Host reboot at 17:08 UTC, environment recovered at 17:16 UTC

The host rebooted at 17:08 UTC (`last -x`: system boot 20:08 local). All four
xsim containers exited 255 together, the host runtime mount and the
bootstrap power bridge 215275 died, and the GLM exception-capture round was
marked cancelled by the reboot, not by anyone. The data disk holding the
runtime DMG (`/dev/sda2`) was not remounted automatically; the coordinator
mounted it with `udisksctl` (no root needed) and ran
`tools/recover_environment.sh`: host runtime26-mount restored as a user
systemd unit, four containers started, every in-container APFS mount
restored, no darlingserver started. Codex's running v82 round asked for
recovery authorization; it was told the environment is already restored,
to verify the mounts, start a replacement bootstrap power bridge, treat the
absent servers and stale `.init.pid` files accordingly, and continue. Every
owner's live server is gone: display restarts its own when it next runs;
kernel-aux was idle. Retained prefixes and frozen releases on DATA are
intact. The cancellation record was corrected to a host-reboot record.

### Dispatch 16 result: v82 persists preferences; two plists still vanish after a successful call 12

Codex (xhigh) preserved the reboot-interrupted capture round (`bfda3f1`),
then adopted v82 over the retained v80 composition as `a0fa6129` on
`bootstrap-v82-prefix` (server container 953/host 46317/start 105289, new
power bridge) and ran one 1,750-second replay (commits `647aaf0`, `88a2827`,
`7d6a014`, `d9333b5`, `9266900`; evidence
`.cache/evidence/bootstrap-v82-20261023-r6/final-summary.json`).

- Every one of the 95 cfprefsd call-12 records in the final subject trace
  answers 0. Three preference plists, Accessibility among them, persist with
  verified bytes: the first preferences ever written by an original process
  on this port. One obstacle cleared; today's row is 2 cleared, 2 new,
  remaining 12.
- `com.apple.PrototypeTools.plist` is still created and deleted after 15 ms,
  and the migration-completion plist never persists, so the second boot was
  not run and migration still takes 1,252 s. The deletion now follows a
  successful call 12; the next failing CoreFoundation operation is
  unmeasured.
- After migration the same backboardd SIGSEGV (1,595 s) and SpringBoard
  SIGKILL (1,646 s) recur; Qt shows progress, black, then the replacement's
  progress bar. The Blocker line keeps that failure.

Decision (dispatch 17, GLM-5.3 high, short): one replay on the retained v82
prefix with the qualified cfprefsd preference-write observer attached before
the first write, window at most 450 s, to record the operation or
CoreFoundation decision that deletes PrototypeTools while a persisting write
in the same window succeeds. The brief requires every observer site to be
resolved against the live mapped images and printed before attachment, and
ends the round at the first captured deletion. The backboardd exception
capture waits until a boot skips migration.

### Dispatch 17 result: GLM's short capture lost both attempts to its own controller

GLM-5.3 re-qualified the cfprefsd observer (4/4), resolved all ten sites
statically and live, then lost attempt 1 to a crashed stdout monitor and
attempt 2 to arming the sites on the pre-exec `xpcproxy_sim` stage of the
cfprefsd PID, which then exec'd the real daemon and left the breakpoints
stale. No original was harmed; the window ended at 325 s; commits `39ce6bb`,
`05f3a2a`. Passive records confirm the v82 picture: three PrototypeTools
create/delete cycles at 201 s, a migration.plist cycle at 277 s, two
Accessibility temp-plus-rename writes persisting at 231 and 241 s, all 37
call-12 records answering 0. Its named fix: select cfprefsd only after its
exec, as Codex's r4 controller did.

Coordinator reading: the persisted files are also uid 0 mode 0600, so bare
ownership is not the whole story. Codex's r4 static pass found that after
the sandbox call CoreFoundation reaches `cacheFileInfoForWriting:euid:egid:
didCreate:` and `validateMessage:...fileUID:mode:...`; what those compare the
file's UID and mode against is the question.

Decisions: (18) Codex (xhigh) reruns the short capture with the post-exec
target selection, recording the euid, fileUID and mode values at those
sites; (19) in parallel, Codex (xhigh, read-only, no container) analyses
the unmodified CoreFoundation's post-sandbox checks from the existing
disassembly and the runtime image, listing the kernel-visible conditions the
final-name write path needs, with the XNU owner-of-new-file semantics cited.
GLM has about four round-hours left this week and is held for a capture only
Codex cannot do.

### Dispatch 19 result: CoreFoundation's post-sandbox checks, from the bytes

Codex's read-only analysis (`f862d34`; report
`.cache/evidence/cf-preference-validation-static-20261023-sol-r1/report.md`)
finds no comparison of the created file's owner on the fresh-write path.
After a zero sandbox result, cfprefsd's POSIX validator compares the XPC
connection's EUID with its own EUID or zero (VM `0x19240b`); when neither
holds, a write falls to the access-token alternative, which demands matching
F_GETPATH strings, equal `st_dev` and `st_ino` between the token and a
verification descriptor, and `F_GETFL & 3 == O_RDWR` (VM `0x1c75c8`), which
a placeholder opened O_RDONLY|O_CREAT cannot satisfy. Accepted writes go
temp file, write, fsync, rename; cleanup unlinks a newly created file only
when it is still zero bytes (VM `0x1c6bd3`). "Path not accessible" is result
7 from the sandbox/cache branch and does not come from the later validators.

Coordinator reading, marked inference until the live capture lands: the
discriminator between the persisting writes and the deleted ones is most
likely the client's EUID as cfprefsd sees it through the connection's audit
token, which our server produces. If PrototypeTools' and migration's writers
present an EUID that is neither cfprefsd's 1000 nor 0, their writes drop to
the token alternative and fail on the read-only placeholder. The running
capture records the euid and egid passed to cacheFileInfoForWriting for the
deleted and the persisting cycle, which decides this. If confirmed, the fix
is kernel-owned: the audit-token credential of those writers.

### Dispatch 18 result: capture stopped at live resolution before attaching

Codex's r8 (`88c1930`, `9c23384`) qualified the observer (4/4) and resolved
all ten sites statically, then resolved the live mappings once at 168.7 s and
hit StopIteration: the exec'd cfprefsd had not yet mapped the image it
looked for, and the brief's stop-on-unresolved rule ended the round before
any attachment. Three windows have now gone to target timing (r7 twice,
r8 once), none to the observer itself. The coordinator's rule was the wrong
one: a single miss must retry, not stop.

Dispatch 20 (Codex xhigh) carries a mandatory target-selection algorithm:
poll from 90 s every 0.5 s for a post-exec cfprefsd whose maps already hold
both hooked images, save raw maps on every miss, resolve and attach at once,
first attachment by 230 s, a second instance if another cfprefsd appears
before 300 s, fanotify running throughout to match writer PIDs, window at
most 450 s. Brief
`.cache/evidence/bootstrap-v82-prefs-delete-capture-20261023-sol-r9/coordinator-brief.txt`.

### Dispatch 20 result: the deleting decision is captured

Codex's r9 (`fb222cd`, `aea3ab0`, `150368d`) attached to the right cfprefsd
at 172.9 s and 200.5 s and recorded three complete PrototypeTools deletions.
For each: cache helper entered with EUID 1000, EGID 1000, placeholder
created O_CREAT read-only; F_GETPATH 0; Sandbox call 12 raw 0; cache return
0; POSIX comparison connection EUID 1000 against daemon EUID 1000, write
access; then the sandbox-message validator at CF VM `0x192631` returns 3
and acceptMessage selects result 3 with the diagnostic "setting these
preferences requires user-preference-write or file-write-data sandbox
access"; cleanup fstatat shows Darwin st_uid 1000, size 0; unlinkat 0. No
write, fsync or rename. Between the passthrough reply and the POSIX
comparison the record also shows a successful O_CREAT|O_RDWR reopen (fd 26).
The persisting comparison stalled on existing-file tracing and is
incomplete. Kernel handoff:
`/mnt/DATA/xsim-linux-cache/bootstrap-v82-prefs-delete-capture-20261023-sol-r9-kernel-receiving-v1/evidence/kernel-handoff.md`.

So the EUID hypothesis is wrong and the cause is one step later: cfprefsd
asks the Sandbox about the client, through the sandbox-message validator,
whether the sender is sandboxed and whether its audit token has
user-preference-write or file-write-data access, and our server's answer
makes it take the sandboxed path and refuse. The inner Sandbox request is
not yet observed; the static report (steps 7 to 9) and the NONE backend
document (only mach-lookup and mach-task-name are answered for call 2) point
at it. Decision (dispatch 21, GLM-5.3 high, the Sandbox lineage owner):
determine the exact Sandbox requests cfprefsd's validator issues for a
client write, measure what v82 answers, extend the NONE backend to answer
them truthfully for an unconfined sender, re-run the truth table, freeze v83
server-only over v82.

### Dispatch 21 sent: GLM-5.3 (high) on the audit-token Sandbox check, v83

Brief `.cache/evidence/native-sandbox-audit-token-check-20261023-glm-r1/coordinator-brief.txt`:
measure the four audit-token and PID Sandbox requests cfprefsd's validator
issues (null-operation "is sandboxed", user-preference-write,
file-write-data) against v82 from a NONE task through the original
libsystem_sandbox, extend the NONE backend so a registered unconfined sender
receives 0, keep every other answer unchanged, re-run the call-12 truth
table and the credential regressions, freeze v83 server-only over v82.
Bootstrap then adopts v83 for the persistence and second-boot measurement
(a v83 variant of the v82 adoption brief), which, if migration completion
persists, turns every later replay into a few minutes and makes the
backboardd exception capture cheap.

### Dispatch 21 stop: GLM capacity after step 1; Codex continues v83

GLM-5.3 completed step 1 in 79 minutes (`da25d4c`, `d49f3f6`): a new probe
driving the original libsystem_sandbox with CoreFoundation's exact validator
calls decoded the wire contract (call 2, 0x38-byte request, audit-token
marker 0x40000000 in the control word, pidversion at +0x30) and measured
that v82 answers 78 to all four audit-token shapes while every existing
contract and the UNKNOWN and unregistered controls stay as documented. It
prepared the v83 correction, then its provider ended the session with "Go
usage limit exceeded" at 21:20 UTC. Capacity stop, not a filter; record
`.cache/evidence/native-sandbox-audit-token-check-20261023-glm-r1/capacity-stop.json`.
Its baseline server is still live on aux. Dispatch 22: Codex (xhigh)
continues the unchanged brief from step 2 and cleans up
(`.cache/evidence/native-sandbox-audit-token-check-20261024-sol-r2/coordinator-brief.txt`).
GLM has reached its limits for the night; it is not re-dispatched before
the user shows a reset.

### OpenCode weekly limit reached (dashboard about 21:40 UTC)

Rolling 60% used, weekly over 99% used and resetting in 2 days 2 hours
(about 2026-10-25 23:40 UTC), monthly 50%. GLM-5.3 is unavailable until
that reset; capacity, not a filter. Today GLM completed four rounds
(memory-entry qualification and release, call-12 qualification, the v82
credential correction) and two step-one checkpoints (the v80 integration
and the v83 baseline), and lost one round to the host freeze and one to its
own controller. Until the reset, filtered-class briefs go to Codex first
and, if Codex rejects, to Claude as the rule orders, with GLM eligible again
at the reset; a brief all three reject stops. The daily review thread is
moved from `opencode-go/glm-5.3-flash` to the free-tier
`opencode/glm-5.3-flash-free`, which is outside the Go budget, so the 18:00
review keeps running.

### Coordinator watchdog

The relaunch rule only works while the dying coordinator can still act; a
provider limit ends it before that. At the user's request a second
scheduled task on the daily-review thread (`mcp:936609d2`, now on free-tier
GLM Flash) runs every 30 minutes: it finds the newest unsettled top-level
thread titled "Run iOS Simulator with GUI on Linux", treats it as alive if
it is active, younger than 30 minutes, updated within 120 minutes, or has an
active child thread, and otherwise launches one replacement with the user's
original first message plus a pointer to the newest coordination note,
switching provider when the dead coordinator hit a limit. `CLAUDE.md`
records the watchdog beside the relaunch rule.

### Dispatch 22 result: v83 builds and answers every audit-token shape; one fixture-order gate failure

Codex (xhigh, `0d77e18`, `ef7dc9a`, `5c1c4ce`, `4a8d747`) completed the v83
correction GLM had prepared: the server `f6a7f7d9` answers all six NONE
shapes with 0, UNKNOWN with 45, stale and unregistered tokens with 78
(audit probe 62/62). The call-12 truth table's unknown group then failed its
two EROFS checks because the round mounted the read-only fixture after the
server started, the mount-namespace pitfall GLM recorded on v80; the known
and threads groups and the credential regressions did not run, nothing was
frozen, and aux is restored. Dispatch 23 (Codex xhigh, short) reinstalls
the same server with the fixture mounted first, reruns every gate and
freezes v83 (`.cache/evidence/native-sandbox-audit-token-check-20261024-sol-r3/coordinator-brief.txt`).

### Dispatch 23 result: v83 qualified and frozen

Codex (xhigh, `364c3d4`) reran every gate with the read-only fixture mounted
before the server and proved it visible from the server's namespace: call-12
truth table unknown 197/197, known 198/198, threads 106/106 including EROFS
30 and the root-owned preferences case 0; audit probe 62/62; call-2
preservation unchanged; credentials 21/21 and 8/8. Release
`/mnt/DATA/xsim-linux-cache/native-sandbox-audit-token-v83-provider-r1`,
snapshot `f88a802d`, 92 payloads, server-only over v82 (`357ac0ab` to
`f6a7f7d9`), verified by both verifiers and the coordinator. Aux idle on
accepted bytes.

Today's kernel line, all over the accepted v75 base: v76 memory-entry, v79
call-12, v80 integration, v82 operating-credential authorization, v83
audit-token Sandbox answers for unconfined senders. Dispatch 24 (Codex
xhigh) adopts v83 in bootstrap for the persistence and second-boot
measurement (brief `.cache/evidence/bootstrap-v83-20261023-r10/coordinator-brief.txt`).

### Dispatch 24 result: v83 persists preferences and the second boot skips migration

Codex (xhigh, `20882a5`, `b69e64b`, `905ffcb`, `ea69bd0`) adopted v83 as
composition `255d73dc` on `bootstrap-v83-prefix` (server container
1736292/host 2343219/start 1651494). First replay: `com.apple.PrototypeTools.plist`
persists with 146 bytes and call 12 authenticated at 0; the migration
metadata persists with 7,285 bytes (its stored success flag is false);
migration took 1,227 s. Second boot on the same shared data: no plugin
wrappers, two datamigrator checks of 60 s and 48 s, SpringBoard spawned at
36.7 s, backboardd still faulted at 292.9 s and SpringBoard was killed at
343.4 s; Qt showed only its waiting text (no migration, so no progress
screen, zero original exports). Status, PORTING and metrics updated by
bootstrap: one more obstacle cleared, 11 remaining; the 2026-10-24 row is
1 cleared, 0 new. The Blocker line now names backboardd's fault after the
short datamigrator check on the second boot.

Every later replay now reaches the frame blocker in about five minutes
instead of thirty. Dispatch 25 (Codex xhigh) uses that: the original
Objective-C runtime's documented OBJC_PRINT_EXCEPTIONS and
OBJC_PRINT_EXCEPTION_THROW switches, carried by our generated backboardd
and SpringBoard job plists with a stderr path, log every throw with a
backtrace, no debugger needed; one short boot names what backboardd throws
and from where (brief
`.cache/evidence/bootstrap-backboardd-exception-log-20261024-r11/coordinator-brief.txt`).
The watchdog has ticked three times and reported the coordinator alive.

### Dispatch 25 result: switches proven, window lost to the old PID guard; rerun as dispatch 26

Codex (`69a6aa3`, `3dc5811`) proved the two libobjc switches print through an
owned probe and that both original jobs inherited them with stderr paths,
then its controller ended the window at 160 s on the inherited PID-guard
estimate (313,465 against a direct counter of 88), before backboardd's
fault at about 293 s; both logs were still empty. The previous v83
configuration was restored. That guard was replaced in r4 by an
authenticated namespace-counter read; dispatch 26 (Codex xhigh) reruns the
same configuration with that guard and a 600 s window
(`.cache/evidence/bootstrap-backboardd-exception-log-20261024-r12/coordinator-brief.txt`).
Lesson for every future bootstrap brief: name the namespace-counter PID
guard explicitly; the old estimate has now cost three windows.

### Dispatch 26 result: the throw is named, and it is display's

Codex (`1af8d34`, `cb57e2d`) captured it with the runtime's own logging on a
600 s boot: backboardd's persistent HID property update calls SimulatorHID's
`setProperty:value:service:` for the main-screen touch service, our Indigo
HID host answers, and the library raises an NSException inside its
dispatch block at SimulatorHID VM `0xdb85` (cold.2+0x76); the unwinder then
faults as the mach-aux note predicted. Timeline on that boot: datamigrator
exit 352 s, backboardd SIGSEGV 384 s, SpringBoard SIGKILL 438 s. 31 frames
symbolized; the exception's name and reason were not printed; a strict
mapped-image identity discrepancy for the SimulatorHID image is recorded.
Bootstrap's Blocker line and PORTING row now name this. The logging
configuration stays on `bootstrap-v83e-prefix`.

Dispatch 27 (Codex xhigh, display): what the touch-service property set
sends, what our bridge replies today, what reply the original library
expects; reproduce with the original SimulatorHID client against the live
bridge on `xsim-display`; make the smallest truthful bridge change; rerun
the registration, key-event and partial-rectangle regressions; freeze a
handoff, or hand to kernel if the property needs a backend display does not
own (`.cache/evidence/display-hid-touch-property-20261024-sol-r1/coordinator-brief.txt`).

### Dispatch 27 result: the touch-service failure is a second SimFramebuffer connection our listener refused

Codex (display, `2aa813c`, `a345be0`, `2899741`, `c140a48`, `2e4ced7`) read
the SimulatorHID image and reproduced the assertion with the original client
on `xsim-display`: `setProperty:value:service:` sets the integer
`GraphicsOrientation` on `com.apple.SimulatorHID.MainScreenTouchService`,
and the call that fails under it is `SFBConnectionConnect` at SimulatorHID VM
`0x85c0`: SimulatorHID opens its own SimFramebuffer connection named
"SimulatorHID" (292-byte SFB message 1, segment 14), the accepted listener,
which tracked a single connection, answered segment 17 EBUSY, and the library
expects segment 18 with a connection UUID. The corrected listener tracks
independent connections while keeping one presentation swapchain; Indigo is
unchanged; the original client, registration, key and touch, Core Animation,
partial-rectangle and session regressions pass with 27 focused tests.
Whether the orientation value is then applied is not yet verified. Handoff
`/mnt/DATA/xsim-linux-cache/display-hid-touch-property-host-handoff-20261024-sol-r1`
(manifest `b50f3f30`, listener `cd5ed9f7`, 374 payloads), verified by the
coordinator. Display left no live server.

Dispatch 28 (Codex xhigh, bootstrap): adopt it over 255d73dc on a new
prefix, throw logging kept, namespace-counter PID guard, one 900 s fast
boot: does backboardd survive, how far does SpringBoard get, what reaches
Qt (`.cache/evidence/bootstrap-hid-touch-property-20261024-r13/coordinator-brief.txt`).

### Dispatch 28 result: backboardd survives; SpringBoard reaches application loading

Codex (`c7ee7b5`, `67c3274`) adopted the connection-tracking listener as
composition `a3ad1953` on `bootstrap-v84-prefix` and ran one 900 s fast
boot: SimulatorHID's second SimFramebuffer connection received segment 18
with its own UUID, backboardd survived the whole window with no throw, and
original SpringBoard advanced through SBMainWorkspace and FBSystemService
setup into `SBApplicationController _loadApplications:remove:`, where it
raised NSInvalidArgumentException "-[__NSSetM removeObject:]: object cannot
be nil" at VM `0x2ed627` and exited SIGABRT at +421 s. Qt received no export
(black). Metrics for 2026-10-24: 2 cleared, 1 new, 11 remaining. The Blocker
line names the nil application-load input.

Dispatch 29 (Codex xhigh, bootstrap, no debugger): which application record,
from which service, produces the nil: static read of the loader's inputs,
the retained boot's daemon states and the LaunchServices data under the
shared data directory, then one short boot with stderr paths on the lsd,
installd and SpringBoard jobs
(`.cache/evidence/bootstrap-springboard-app-load-nil-20261024-r14/coordinator-brief.txt`).

### Dispatch 29 result: the nil is SpringBoard's own LaunchServices record, and no lsd is staged

Codex (`2f6b501`, `442d3d8`): SpringBoard's init asks FBSApplicationLibrary
for the system application record of com.apple.springboard (VM `0x2ea3ca`),
caches it, and later removes it from a set; it is nil because the lookup
goes to LaunchServices and our configuration stages no lsd or installd job.
The retained boot shows 44 failed lookups of the com.apple.lsd.mapdb and
com.apple.lsd.xpc endpoints (error 3), no LaunchServices database under the
shared data, empty FrontBoard application tables. No kernel failure is
established. This is the first blocker in days whose fix is pure staging:
dispatch 30 (Codex xhigh) stages the original com.apple.lsd and
com.apple.mobile.installd jobs through the existing generator with stderr
paths, boots once for 900 s, and measures lsd and installd lifecycle,
endpoint resolution, the LaunchServices database, SpringBoard's progress
past application loading and what reaches Qt
(`.cache/evidence/bootstrap-lsd-installd-staging-20261024-r15/coordinator-brief.txt`).
Two new original daemons may surface new kernel obstacles; the brief asks
for each one's first failing operation and a kernel handoff.

### Dispatch 30 result: lsd runs and dies on a missing containermanagerd

Codex (`d08c715`, `19e7a52`) staged lsd and installd (nine jobs,
configuration `device26-bootstrap-v85-r15`, prefix `bootstrap-v85-prefix`,
server 644353/start 2619281). lsd reached running thirteen times and died
SIGSEGV each time: its first failing operation is the lookup of
com.apple.containermanagerd.system (error 3, seven times), after which its
system-container path throws at CoreServices VM `0xc1153`. installd never
spawned, no LaunchServices database appeared, SpringBoard's endpoint
lookups no longer fail but its passage through application loading is
unproved; it neither threw nor exited in 900 s. No kernel operation is
established as unsupported. Dispatch 31 (Codex xhigh) stages both original
containermanagerd jobs the same way and reruns the same measurement
(`.cache/evidence/bootstrap-containermanagerd-staging-20261024-r16/coordinator-brief.txt`).
This is the service-graph bring-up: each new original daemon either runs or
names the next one, and the brief asks for the first failing operation of
whichever daemon dies.

### Dispatch 31 result: the user-domain containermanagerd was offered to the wrong launchd session

Codex (`6f71852`, `8c24c1b`; configuration `device26-bootstrap-v86-r16`,
eleven jobs, prefix `bootstrap-v86-prefix`, server 1913721/start 2799027):
the system containermanagerd starts in the system domain, asks launchd to
activate the user-domain agent 66 s later, gets EPERM and exits 0, nine
generations over; the agent itself was offered to the system session and
launchd refused it with error 134 ("cannot load in requested session"), so
it never spawned in user/1000 where the other UI jobs live. lsd still
throws at its container path; installd and the database do not appear;
SpringBoard and backboardd run without throwing. One server-answered
request is noted for later: the system daemon's csops_audittoken
CS_OPS_IDENTITY gets ENOTSUP from the frozen server, but its exit followed
the activation denial, not that reply. Dispatch 32 (Codex xhigh) routes the
agent into the user/1000 domain through the generator and reruns the same
measurement, recording whether the CS_OPS_IDENTITY reply becomes the first
failing operation once the agent loads
(`.cache/evidence/bootstrap-containermanagerd-domain-20261024-r17/coordinator-brief.txt`).

### Dispatch 32 result: moving jobs between Paths entries breaks the user domain; withdrawn

Codex (`43ff326`, `0a59204`) split the jobs directory into system and user
paths; original launchd_sim's user/1000 domain then scanned only the
System-only entries, every import returned error 134, no user job started
and SpringBoard never spawned. The candidate was withdrawn within the round
and r16 is restored (server 3192451/start 3079278). The lesson is recorded:
one jobs directory feeds both domains, and session membership comes from
the job plists, not from the path list. The agent's non-spawn in r16 is
consistent with an on-demand job awaiting activation, so the open question
is the activation itself: why original launchd_sim answers EPERM to the
system daemon. Dispatch 33 (Codex xhigh, read-only, no boot) answers it
from r16's launchd and server logs, the two daemons' entitlements and
launchd_sim's own activation check, and routes to kernel if a
server-answered operation such as a code-signing query is what launchd
refuses on, or to staging otherwise
(`.cache/evidence/bootstrap-activation-eperm-analysis-20261024-r18/coordinator-brief.txt`).

### Dispatch 33 result: the EPERM is a symptom; the daemon's real error is in os_log

Codex (`042adf7`, read-only) read launchd_sim's check: the "activation" is a
listener check-in in the system domain, and launchd refuses it because the
system job owns `com.apple.containermanagerd.system` but asked for
`com.apple.containermanagerd`; its policy helper queries no entitlement, and
both binaries carry empty entitlements. ContainerManagerCommon only tries
both names on its permanent-startup-error path, so the daemon had already
failed to initialize, about 66 s after spawn, for a reason nothing captured:
its messages go to os_log, our stderr files hold only stderr, and the server
saw three signing-status queries and one identity query answered ENOTSUP 41
ms after the EPERM. The identity query is therefore not the cause and the
drafted kernel brief for it stays parked.

Dispatch 34 (Codex xhigh): the original libsystem_trace honours the
developer-tool variables Xcode uses to mirror os_log to stderr
(OS_ACTIVITY_DT_MODE and relatives are in its strings). Prove it with a
probe, put it on every staged job through the generator, boot once for 600
s, and read containermanagerd.system's and lsd's own first errors
(`.cache/evidence/bootstrap-oslog-stderr-containermanagerd-20261024-r19/coordinator-brief.txt`).
If it works it is a permanent diagnostic gain: every daemon's own complaint
becomes readable without a debugger.

### Dispatch 34 result: os_log mirrored; the first error is a getattrlist option our adapter refuses

Codex (`2888d54`, `ceee2ff`; configuration `device26-bootstrap-v88-r19`,
prefix `bootstrap-v88-prefix`, server 267895/start 3236804) proved
`OS_ACTIVITY_DT_MODE=YES` mirrors all four os_log levels to stderr
(`ACTIVITY_LOG_STDERR=1` too), put it on every staged job, and read the
daemons' own words on a 600 s boot: containermanagerd.system's first error
is `container_realpath(<data root>) failed: [45: Operation not supported]`,
then startup error 91; lsd's fatal complaint is the same error 91 from
`_LSDefaultsBaseSystemContainerURL`, after a nonfatal `setiopolicy_np failed
(45)`. The container-path error precedes launchd's EPERM by 172 ms. The
original code requests getattrlist ATTR_CMN_FULLPATH with
FSOPT_ATTR_CMN_EXTENDED (0x20); our simulator adapter's accepted FULLPATH
contract refuses any option outside NOFOLLOW and REPORT_FULLSIZE locally,
before any lookup. Per XNU `bsd/vfs/vfs_attrlist.c:3347-3358` that option
only reinterprets the fork word, so a FULLPATH-only request is answered
exactly as without it. Every daemon's own complaint is now readable without
a debugger; this is the diagnostic gain of the day.

Dispatch 35 (Codex xhigh, kernel-aux): measure the exact request on aux,
serve the option for a FULLPATH-only request as XNU does, keep every other
refusal, relink the adapters as the v80 round did, rerun the fullpath,
memory-entry, audit-token and credential regressions, freeze v84
adapter-only over v83
(`.cache/evidence/native-getattrlist-extended-20261024-sol-r1/coordinator-brief.txt`).

### Dispatch 35 result: the extended getattrlist request now answers; one fixture omission stops the freeze

Codex (`bee273e`, `b125a1a`, `96dcd8f`, `d8336bd`) measured the exact
request (count 5, FULLPATH, other words zero, capacity 0x40f, options 0x20),
widened the adapter's option mask from 0x5 to 0x25 with only filesystem.o
recompiled, and showed both getattrlist and the original container_realpath
go from errno 45 to 0 with the canonical path, byte-identical to the plain
record; 69 extended checks, the fullpath probes, the host regression and
the credential regressions pass. It then failed the v83 audit-token probe
on 12 of 62 checks because it omitted that probe's root-owned fixture
directory, and stopped as told; the memory-entry test was not run. Dispatch
36 (Codex xhigh, short) reinstalls the same adapters with the fixtures
prepared as the v83 round did, reruns every gate on one installation, and
freezes v84; its brief lets a proven fixture mistake be fixed and rerun once
(`.cache/evidence/native-getattrlist-extended-20261024-sol-r2/coordinator-brief.txt`).
Second time today a release waited on a fixture omission; the kernel briefs
now name the fixture preparation explicitly.

### Dispatch 36 result: v84 frozen

Codex (`ddc54f6`, seven minutes) prepared the fixtures before the server,
proved them from its namespace, and passed every gate on one installation:
extended FULLPATH 69/69 with the original container_realpath returning the
canonical path, the accepted fullpath, lifecycle and permission gates, the
audit-token probe 62/62, credentials 21/21 and 8/8, the call-12 matrices
197/197, 198/198 and 106/106, and both test modules. Release
`/mnt/DATA/xsim-linux-cache/native-getattrlist-extended-v84-provider-r1`,
snapshot `0cb204e0`, 109 payloads, adapter-only over v83 (host adapter
`c9840869` to `53375799`, overlay adapter `fae770af` to `9812f758`),
verified by the coordinator. Aux idle on accepted bytes.

Dispatch 37 (Codex xhigh, bootstrap): adopt v84 over `a3ad1953` with the
eleven-job logging configuration on a new prefix, one 900 s fast boot,
measure the service graph from containermanagerd through lsd, installd and
the LaunchServices database to SpringBoard's application loading, each
job's first own error, and what reaches Qt
(`.cache/evidence/bootstrap-v84-20261024-r20/coordinator-brief.txt`).

### Dispatch 37 result: containermanagerd passes its container path and stops at a protection-class fcntl

Codex (`eb2f5f2`, `cfd7505`; composition `b83b52a8`, prefix
`bootstrap-v89-prefix`, server 1534285/start 3510920) booted v84 for 900 s:
containermanagerd.system passes container_realpath, logs its canonical
user details, then fails directory setup because its fcntl
F_SETPROTECTIONCLASS (command 64, class 4) on
Library/Caches/com.apple.containermanagerd gets EINVAL from our installed
fcntl emulation, which maps the unsupported command to EINVAL before any
dispatch; the original method tolerates ENOTSUP, which is what XNU's path
yields on a filesystem without data protection
(`bsd/kern/kern_descrip.c:4401` onward). Eight generations, startup error
91, user agent never starts, lsd still error 91, no installd, no database;
SpringBoard reaches scene-workspace setup without throwing; Qt shows the
waiting text. Each job's first own error is now on record: jetsam elevation,
I/O-policy ENOTSUP in lsd, backboardd and cfprefsd, SpringBoard's backup
metadata ENOENT, runningboardd's unknown domain file; the system-domain
cfprefsd is never started. Those are parked as ancillary.

Dispatch 38 (Codex xhigh, kernel-aux): make commands 63 and 64 follow XNU's
order (EBADF, EBADF, then ENOTSUP), rebuild only the file that changes,
rerun every gate with the fixtures prepared first, freeze v85 over v84; the
round also rewrites the stale kernel-aux Blocker line
(`.cache/evidence/native-fcntl-protectionclass-20261024-sol-r1/coordinator-brief.txt`).

### Dispatch 38 result: the EINVAL is in our kernel library; the candidate image did not load

Codex (`3aaebb4`, `da876c6`, `33e9f0c`, `6db7283`) found the source: the
pinned Darling fcntl in our project-built libsystem_kernel maps unknown
commands to EINVAL before descriptor validation, confirmed by 14 of 14
baseline controls. Its candidate library added an executable segment whose
memory size differed from its file size, and dyld refused it ("vmsize !=
filesize and is executable"), so no gate ran and nothing was frozen; aux is
restored and the stale kernel-aux Blocker line is rewritten. Dispatch 39
(Codex xhigh, continuation) produces a loadable image, preferably rebuilt
from the pinned source as the credential rounds did, proves the loader
accepts it, reruns every gate with the fixtures prepared first, and freezes
v85 (`.cache/evidence/native-fcntl-protectionclass-20261024-sol-r2/coordinator-brief.txt`).

### Dispatch 39 result: v85 frozen

Codex (`b6d4f1b`, `33e9498`, `7c8d3c6`, `8efdad9`) reproduced the installed
kernel library byte for byte from the pinned procedure, placed the fcntl
helper in a page-aligned, file-backed 8 KB segment before `__LINKEDIT`,
proved the simulator loader accepts it, and passed every gate on one
installation: fcntl 14/14 (files and directories ENOTSUP; closed
descriptors, pipes and unauthorized setters EBADF, XNU
`kern_descrip.c:4371`, `:4420`, `:4393`), FULLPATH 69/69 with the lifecycle
and permission controls, audit-token 62/62, credentials 21/21 and 8/8, the
call-12 matrices and all 443 repository tests. Release
`/mnt/DATA/xsim-linux-cache/native-fcntl-protectionclass-v85-provider-r1`,
snapshot `bd342f25`, 176 payloads, kernel library `276cff0b` to `98906c79`,
verified by the coordinator. Dispatch 40 (Codex xhigh, bootstrap) adopts it
over `b83b52a8` for the service-graph fast boot
(`.cache/evidence/bootstrap-v85-20261024-r21/coordinator-brief.txt`).

## Planned stop on 2026-10-24 (user shutting the laptop down)

The user asked to commit and stop after the running v85 fast boot reports.
State at the stop and how to resume:

- **Coordinator**: this thread (T3 `e7d637a6`) ends by choice, not by a
  stop or a limit. The coordinator watchdog on the daily-review thread is
  disabled so nothing relaunches a coordinator when the machine comes back;
  the daily review stays enabled (docs only, free-tier GLM Flash, 18:00
  local). To resume: re-enable the watchdog task
  `xsim-coordinator-watchdog-2026-10-23` with `update_scheduled_task`, or
  start a new thread with the user's original first message and a pointer
  to this note.
- **Environment after a power-off**: all containers exit, the host runtime
  mount and the bootstrap power bridge die, and every live darlingserver is
  gone. Recovery is `udisksctl mount -b /dev/sda2` (the DMG's disk is not
  auto-mounted) then `tools/recover_environment.sh`; owners start their own
  servers on their retained prefixes (bootstrap's current retained
  composition, prefix and configuration are in its Status block and newest
  section; stale `.init.pid` files must be proved zombie and set aside).
- **Frozen releases** (all under `/mnt/DATA/xsim-linux-cache`, verified):
  memory-entry v76 `f9badbb4`; call-12 v79 `9924fead`; integrated v80
  `ca313a28`; operating-credential v82 `33e0b408`; audit-token v83
  `f88a802d`; extended getattrlist v84 `0cb204e0`; protection-class fcntl
  v85 `bd342f25`; display partial-rectangle listener `4809c9d6`; display
  connection-tracking listener `b50f3f30`.
- **Provider budget**: GLM-5.3 weekly limit reached on 2026-10-23, resets
  about 2026-10-25 23:40 UTC; Codex is the working default at xhigh; Claude
  filters the Sandbox, credential, memory-entry, panic and debugger class.
- **Parked**: the v81 semaphore-panic diagnostic (no recurrence in six
  long windows); the csops CS_OPS_IDENTITY draft brief; the ancillary first
  errors from r20 (jetsam elevation, I/O-policy ENOTSUP, SpringBoard backup
  metadata ENOENT, runningboardd domain file, system-domain cfprefsd not
  staged).
- **Next measured question** is whatever the v85 fast boot names; its
  result is recorded in the section that follows.

### Dispatch 40 result (last of this session): containermanagerd survives; lsd now fails on code-signing identity

Codex (`d65ab0a`, `0ea3d55`; composition `d3e03571`, prefix
`bootstrap-v90-prefix`, server 2782000/start 3862962) booted v85 for 900 s:
the system containermanagerd finished directory setup, served requests and
survived until cleanup, with new MobileContainerManager directories on
disk; startup error 91 did not recur. The next link is named: lsd fails
with NOT_CODESIGNED (error 98) because the container daemon, serving lsd's
request, queries the client's code-signing identity with csops_audittoken
CS_OPS_IDENTITY, which our server answers ENOTSUP; twelve lsd generations
died, installd and the user container agent did not spawn, no
LaunchServices database appeared. SpringBoard reached its scene, workspace
and wallpaper logs without throwing; Qt shows the waiting text. Today's
row stays 2 cleared, 1 new, 11 remaining; the Blocker line is unchanged
and bootstrap's Next names the identity query.

The kernel brief for that query was drafted when the query first appeared
and is now final at
`.cache/evidence/native-csops-identity-20261024-r1/coordinator-brief.txt`:
answer CS_OPS_IDENTITY for a registered target with the signing identifier
read from the original binary's own Apple signature, as XNU does for a
validly signed process, everything else keeps its truthful error. It is the
first dispatch for the next session, on Codex at xhigh, then a bootstrap
fast boot on the resulting v86. Session ends here by the user's request.
