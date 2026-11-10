# Coordination, 2026-11-10

Handoff from the review thread that followed the November 5–9 coordinator
(T3 thread `f5704ebe-b5e2-415c-8cdc-b062282fb109`, Claude Opus 5.5 with Codex
gpt-6.1-sol children). No coordination note was written for November 5–9;
the record for those days is the progress notes, `docs/metrics/blocker-ledger.md`
and that thread. This note is the resume point for the next coordinator.

## Where things stand

- Acceptance: check 3 passed on November 9 (original SpringBoard's home screen
  in the Qt window). Checks 1, 2 and 4 are open.
- Ledger: 110 found / 96 cleared / 14 remaining. November 5–9 cleared 16 and
  found 18; November 9 alone cleared 5 on one chain.
- The screen keeps updating, real pointer taps reach SpringBoard, and a
  second boot from saved device data reaches home in about 13 minutes.
- Nothing is running. `xsim-display` was restarted clean (no leftovers).
  `xsim-native` and `xsim-bootstrap` are up and idle. Both aux containers
  have been stopped for days and stay stopped.
- Current kernel provider on the display chain: `cb54fdc0` (dataless iopolicy),
  installed on `display-dataless-r15-prefix`.

## The one chain: open Settings (acceptance check 4)

Round 15 measured: original xpcproxy_sim's spawn of Settings returns ENOENT
and the proxy exits 78. Evidence:
`.cache/evidence/display-springboard-launch-20261109-r15/report.md`.

The display Status says to bind Apple's Applications folder at round 8's
overlay path. **That alone will not work.** The job that runningboardd builds
has Program
`<r8 overlay>/Applications/Preferences`, but the real executable is
`Applications/Preferences.app/Preferences`. The bundle directory is missing
from the path. Spotlight and WidgetRenderer_Default jobs show the same shape.
Source: `.cache/evidence/display-springboard-launch-20261109-r13/runningboard-preferences.txt`
lines 68–104 and 301–303. So there are two defects, and nobody has yet shown
whether the second follows from the first:

1. The root in the path is round 8's composition, not the running one. Each
   round boots under a new composition directory, and Apple's saved data
   remembers the old one.
2. The path has no `Preferences.app/` component. Two readings:
   - LaunchServices or RunningBoard could not look inside the bundle because
     the round 8 path was empty at lookup time, and fell back to a degraded
     path. Then fixing defect 1 fixes both.
   - The bundle was registered wrongly when the store was first built (a
     path or name answer from our filesystem shims). Then the saved store is
     wrong and needs a first boot on a fixed provider.

Decide between them from the decompile before spending boots: find where
RunningBoard takes the executable path for an application job, and what
LaunchServices returns for `com.apple.Preferences`' bundle and executable
URLs. One static brief answers that while the live round boots.

Preferred fix for defect 1: give every boot the same root path (bind the
current composition at one fixed path inside the display container), so saved
data never goes stale again. Booting at round 8's path is the cheap first
test. Adding a second bind per historical path is the worst option.

Uncommitted work in the tree belongs to the cancelled round 16 child:
`tools/prepare_display_secondboot.py`, `tools/measure_display_mapdb.py`,
`tests/test_prepare_display_secondboot.py`. It implements the bind-only fix;
its two tests pass. Hand it to the next display child to finish, change or
drop. Nobody else should stage it.

After Settings starts, expect in order: the app's own startup (dyld, UIKit,
its container lookups, which take 71–92 s each today), its scene handshake
with SpringBoard, its first frame, then a tap inside it, then shutdown and a
second launch. Each is a round only when it shows a new symptom.

## Checks 1 and 2 ride along

Both ask for evidence that largely exists in every display boot: genuine
process identities, command lines and logs (check 1), and service lifecycle,
startup failures and a clean shutdown (check 2). Add one passive census to the
next display boot (no debugger): every original process with its image
SHA-256, command line, start and exit, plus the shutdown sequence. Then make
the acceptance decision the same way check 3 was decided. No separate lane.

## How many things at once

Three children at most, one of them live:

| Lane | Container | Work |
| --- | --- | --- |
| Display, live | `xsim-display` | The Settings chain above. One boot at a time. |
| Kernel, static | `xsim-native` (no live run unless the chain needs it) | Get ahead of the chain: Spotlight's Darwin role 6, the 71–92 s container-manager replies, the startup timer that arrives 497 s late. Freeze a provider only when display will use it. |
| Tidy, static | none | The list below, then stop. This lane ends. |

Bootstrap's blocker now says its next measurement belongs to display, so
`xsim-bootstrap` has no lane. The machine has 12 cores; a boot loads about 10
of them until home, so a second live boot would slow both.

Two habits from round 15 to drop:

- Attempt 1's launchd log already named the new symptom (access errno 2,
  exit 78). Attempts 2 and 3 cost 75 more minutes to add a raw return value.
  When the log names a new symptom, the round is over.
- Two of three lifetimes were lost to observer defects. Prefer logs and
  `/proc` sampling; attach a debugger only for a question the logs cannot
  answer.

A boot costs 13 minutes. When a change is host-side (a mount, a staged file),
test more than one thing in the same lifetime.

## Tidy-up, in order

1. **Notes.** Of 43 progress notes, 38 were last touched in October, and
   `tools/status.py` prints every one as an open blocker. Move the superseded
   ones to `docs/archive/` and keep three live: display, kernel, bootstrap.
   Split history older than November 8 out of the live notes (display is
   10,418 lines, bootstrap 17,196) and out of `docs/PORTING.md` (keep the
   head, the gate table and the acceptance section). Use `git mv`; lose no
   text. Do this before the first note edit of the day, so it does not
   collide with round commits. Tests and the pre-commit hook stay green.
2. **Ledger.** `docs/metrics/held-blockers.md` was last reconciled on
   November 3 and the 14 "remaining" still include October cards (`sigbc`,
   `lslock`, `fileids`, the held six). For each, record one of: on the path
   to check 1, 2 or 4; passed by a later run (name it); parked. One static
   child, once.
3. **Metrics.** No daily-review thread or watchdog task is scheduled any more,
   whatever CLAUDE.md and the coordinator prompt say. Until the user restores
   one, the coordinator dispatches one metrics child at the end of each day
   and does not refresh metrics itself.
4. **Zombies.** `xsim-bootstrap` holds 61 defunct processes because its PID 1
   is `sleep`. Restart it (it is idle). Add `--init` to the container creation
   in `tools/recover_environment.sh` so the next recreation reaps them.
   Restart `xsim-display` between rounds when gdb leftovers appear.
5. **Cache.** 652 GiB used, 279 GiB free, floor 50 GiB. The last inventory row
   is October 29. Run `python3 tools/cache_inventory.py` and the compression
   plan (`python3 tools/cache_compress_logs.py`). Delete nothing.
6. **Needs the user's yes, do not do it without:** removing the eight dead
   containers from before the cache move (`xsim-*-pre-internal`,
   `xsim-display-before-root-mount-v5`, `xsim-darling`, `xsim-darling26`);
   deleting any cache entry; changing CLAUDE.md's watchdog paragraph.

## Open side items (not counted, not on the chain yet)

- `iconservicesagent` takes SIGSEGV, so home-screen icons are placeholders.
- `savedreply`, `sfblookup`, `pendingcall`: intermittent, each can waste a boot.
- One SpringBoard SIGILL from a semaphore call failing in our close hook.
- Spotlight's Darwin role 6 is refused at spawn.

Pick one up only when it stops a boot on the chain, or when the kernel lane
has nothing nearer.

## Standing orders that changed

- "Wait until the child finishes, then notify me" means stop after it:
  cleanup only, no new dispatch.
- No view-only mirror on the user's display; capture on the private Xvfb.
- Every stop recorded in earlier coordination notes still holds.

## Tidy-up results

Item 1 completed: 40 superseded progress notes moved with `git mv` to
`docs/archive/`; the three live notes retain their existing filenames
`native-display-progress.md`, `native-kernel-progress.md`, and
`bootstrap-progress.md`. History before November 8 was split out of all three
and PORTING. Relative Markdown links were rebased; exact reconstruction against
the parent commit preserves every original byte after reversing those link
adjustments. Receipt: `.cache/evidence/tidy-notes-20261110/preservation.json`.
`tools/status.py` already reads only top-level progress notes and now reports
three live Status blocks without a code change. No blocker or acceptance
decision changed.

Item 4: `xsim-bootstrap` was already stopped (exit 137 at
2026-11-09T22:51:37Z) when inspected on November 10; there was no live PID
namespace in which to remeasure the historical 61 zombies. `docker restart
xsim-bootstrap` succeeded; the fresh namespace has zero zombies. Scoped
recovery restored only bootstrap's read-only mounts, with no original Apple
process or darlingserver launched. Exact commands, outcomes and census:
`.cache/evidence/tidy-bootstrap-zombies-20261110/`.

The requested `--init` edit remains open: `tools/recover_environment.sh`
contains no container-creation command. Creation is implemented by
`tools/recreate_container_mounts.py`, which currently preserves the old
`HostConfig.Init` (null for bootstrap) and adds `--init` only when already true.
Changing that creator and its config-diff expectations is outside this child's
explicit file scope. A restart cannot alter `HostConfig.Init`; no placeholder
creation code or unrelated container recreation was added. The one question is
whether to extend scope to fix `--init` in the actual creator and its tests.

Item 4 follow-up: the user extended scope to the actual creator and its test
file, explicitly forbidding any container recreation now. The creator accepts
`--init`, including init-only plans without bind rewrites, and validates that
the created container really has `HostConfig.Init=true`; unrelated config
drift and missing init still refuse before startup. Dry-run, preflight,
preservation and refusal behavior pass 22 tests against a fake Docker CLI.
No real container was recreated. Future recreation commands must include
`--init`; the existing bootstrap container remains without it.

Item 5 completed: the unprivileged cache inventory measured 62,761 top-level
entries and 1,025 darlingserver logs, with 276.3 GiB available at completion.
The default command first exceeded the exec argument limit; the unchanged tool
completed under a command-local `ulimit -s 16384`. All three internal collectors
returned 1 with permission/transient-file diagnostics, preserved in
`.cache/evidence/cache-inventory-20261110/summary.json`; the accessible-entry
totals are partial. The inventory program itself exited 0 after 4,683.1 seconds.
The tools-written November 10 ledger row is in `docs/metrics/cache-size.csv`.

The compression plan exited 0 after 39.3 seconds: 170 logs,
1,596,772,342,426 apparent bytes eligible; 1 live, 99 already-done and 755 small
logs skipped. `execute` is false. No existing cache artifact was deleted or
compressed by these maintenance commands. Receipt:
`.cache/evidence/cache-compress-logs-20261110-1213/summary.json`.
Exact commands and completion receipts are under
`.cache/evidence/tidy-recovery-20261110/`.

Validation ownership: six progress-note tests and 22 creator tests passed, and
the three implementation commits passed their hooks. Initial whole-suite
attempts exposed unchanged observer fixtures and were then interrupted by the
harness restart; no passing whole-suite result is claimed for those attempts.
The recovered supervisor had completed inventory/plan and was running a redundant
whole-suite sweep when the user assigned exclusive fixes, post-fix full-suite
and hook work to the dedicated test child. On that request, only this child's
verified recovery service (including sweep PID 297795 and its fixture children)
was stopped. No further full sweeps or hooks are launched by this child.
Stop receipt: `.cache/evidence/tidy-recovery-20261110/exclusive-suite-stop.json`.
Final whole-suite/hook evidence belongs to
`.cache/evidence/test-suite-green-20261110/`. The documentation/cache-only
completion commit suppresses its hook invocation to honor that exclusive
ownership; the repository hook configuration is unchanged.

The one documentation question left outside this child's edit scope is whether
to update `CLAUDE.md:38`, whose HID-note link still points to
`docs/display-hid-progress.md` rather than `docs/archive/display-hid-progress.md`.
CLAUDE.md and its watchdog paragraph remain unchanged. Bootstrap's existing
container still needs `--init` applied on a later recreation; the user explicitly
forbids any container recreation now.

## Coordinator log, 2026-11-10 (Claude Opus 5.5, Codex gpt-6.1-sol children)

- Tidy items 1, 2, 4, 5 done: 54124a0d, 9a2a641e, 00396967, 5691dca9 (notes,
  bootstrap zombies, `--init` option, cache inventory) and 6aaf9f4f (held
  blockers classified: 4 on the check 4 path, 2 passed, 12 parked; the ledger's
  "14 remaining" against 7 open card IDs is left for the metrics child).
- Settings chain: the stale-root and missing `Preferences.app/` defects had one
  cause (Foundation clears the directory bit when `stat` fails); a fixed runtime
  root made original Preferences execute (78bc688e). It then never sent its
  FrontBoard handshake: our injected signature verifier hashed every framework
  page with 256-byte reads (r17b). 60x fewer reads (8c4b3bcb, r18) were not
  enough; XNU hashes only signature metadata at registration and defers page
  hashes to page-in (`bsd/kern/ubc_subr.c:4026`, `:5868`), so the verifier now
  matches that (496ab51a, provider 3c447d0b). r19 boots on it.
- Kernel static results with no defect: container-manager replies (lsd waits on
  cold daemon loading) and the 497 s timer (CF callback lateness, server
  expiry unmeasured). Reports under `.cache/evidence/kernel-*-20261110/`.
- Full suite green after 6be762d3, 3a45fe31, 690b97d4, 1eb0d8db, 8604fdd5
  (2,906 pass, 41 skip). Root causes: Apport core pipe slowing fixture crashes,
  lost futex wakes, non-atomic JSON publication, cache-disk stalls.
- Environment lessons: (1) a child that edits code while another runs a full
  suite in the same checkout broke that run (1,081 failures); give such
  children `isolation: worktree`. (2) Live host processes must be detached from
  the agent shell (594bf0d0); r17 attempt 1 died with its turn. (3) The user
  asked for every Codex child on `serviceTier: ultrafast`.

## Coordinator log, evening 2026-11-10

- Since the last entry: Settings renders (r20b, 758b1620); check 1 passed
  (f3b8d6d8); General tap crashed in AttributeGraph from our vm_remap (r22,
  17086fad); vm_remap fix packaging aborted launchd_sim (r23/r24, fixed
  fec41438); shutdown fixes make all four services exit tracked-clean (r25);
  10 s log pauses traced to timer-expiry worker starvation (4eb41189) and a
  pending-call abort fixed (349838de); provider a8379c19 (e3c3c7d5) boots in r27.
- The r22 live brief drew Codex's cyber filter after launch; its detached run
  finished the capture. Record `.cache/evidence/filter-stops-20261110/r22-attempts.md`.
- User, 2026-11-10 evening: Codex weekly usage is near its limit, with a reset
  at 07:00 local. If Codex runs out before then, stop dispatching, let live
  work finish and clean up, commit, and power the laptop off until 07:00. This
  is a one-night instruction, not a standing order.
