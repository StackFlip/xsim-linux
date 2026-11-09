# Coordinator workflow

2026-10-29 user preference: existing `docs/` is the knowledge base; keep
[PORTING.md](PORTING.md) as its authoritative entry point and use dated
coordination notes (e.g. [2026-10-29](coordination-2026-10-29.md)) and the owner's
`*-progress.md` Status block and dated entries for handoffs. Favor context
pointers to those records and evidence over duplicated brief text; scope claims
to their recorded date and commit. Reuse this structure without adding a wiki
directory or duplicate index.

2026-10-29 user routing hold: do not use Claude until the user explicitly
permits it again. This covers live work, reviews, blocker-tree refreshes and
fallbacks, and supersedes the earlier Opus preference while held. No usage reset
or elapsed time lifts it. Codex remains the default; preserve the saved GLM
restriction. The [hold and interrupted-work receipt](../.cache/evidence/coordinator-claude-user-hold-20261029/hold-and-preservation.json)
records cancellation and preserved partial metrics; do not accept or stage those
partial outputs until verification.

Later on2026-10-29 the user permits Claude again **only for updating review
blockers**: blocker ledger/index/CSV and dependency-tree updates, including their
read-only evidence reconciliation. Use Opus at normal speed (fastMode:false).
This narrow exception supersedes the preceding all-Claude hold only for that
category; live owners, general technical reviews and other fallbacks stay on
Codex. The [exact permission](../.cache/evidence/coordinator-claude-blockers-only-20261029/user-permission.json)
records the scope. Do not infer any broader permission or automatic lift.

## Round discipline (2026-11-01, from the analytics in docs/plan-first-frame-2026-11-01.md)

Since 10-28 the live notes rewrote their Blocker lines 143 times for 10
ledger clears, and the 11-01 coordinator ran 38 runs for zero clears. These
rules replace "measure again" with "decide, then measure once".

1. **A round is a new symptom.** It counts when the Blocker line names a
   different original process, call or symptom, or a PORTING gate flips.
   The same symptom with more detail is a note entry, not a round, and gets
   no commit of its own.
2. **Decompile first.** When the Next line says trace, measure or capture a
   branch inside an Apple binary, the brief first delivers the decompiled
   function with field offsets and branch conditions (Ghidra through
   `rea decompile SLICE ADDR --provider ghidra` with
   `GHIDRA_INSTALL_DIR=/opt/ghidra_12.1.4_PUBLIC`; slices in
   `/mnt/DATA/xsim-linux-cache/thin-x86_64/`, made with
   `ipsw macho lipo --arch x86_64`). Then one live run whose breakpoints
   come from that decompile. Two live rounds on one symptom without a
   decompile is the signal that the method, not the capture, is wrong.
3. **One chain.** One live owner at a time on the chain in the current plan
   (today: display geometry, then SpringBoard shell initialization, then the
   first frame). Other owners' rounds are static until the chain needs them.
4. **Metrics once a day.** The daily-review thread writes the ledger row and
   the dependency refresh. The live coordinator never commits a metrics,
   ledger, reconcile or "refresh blocker dependencies" change.
5. **Decide.** When a child's report leaves two readings, pick one, state the
   assumption in the note, and dispatch. A question to the user is for
   choices only the user can make (budget, hardware, scope), through T3's
   question tool, with the recommended option first.

### Writing (how the Fable coordinator wrote, kept because it read well)

- Answer first, then evidence. A note entry opens with what changed for the
  original process, in one sentence a newcomer can read.
- Plain words. "lsd waits 380 s in a Mach receive that never gets a reply"
  beats "R13 receive-boundary remains unjoined". Internal round numbers go
  in evidence paths, not in prose.
- One idea per sentence. Name a file or function only when the reader has to
  go there.
- Independent children launch in the same turn; dependent ones wait. Say
  what each is doing in one line when the user has not heard from you.
- Report outcomes as they are: a timed-out run is "timed out", a skipped
  step is "skipped", a passing gate is stated plainly without hedging.

## Each round

1. Run `python3 tools/status.py` for open blockers, the ledger row and recent
   commits. Provider order, filter stops and ownership are in CLAUDE.md.
2. Dispatch the next original Apple run on each owner's container. A run on an
   owner's own container needs no approval, slot or release.
   Every live brief runs `python3 tools/disk_floor.py` before each launch of
   original Apple processes and stops if it exits nonzero. Below 50 GiB free on
   the cache disk (the external HDD behind `/mnt/DATA/xsim-linux-cache`),
   dispatch no live run; read-only work continues. Logs are kept,
   so free space only by compressing cold logs (`tools/cache_compress_logs.py`).
3. Commit each child's result as soon as it lands. An abrupt stop then loses
   nothing, and the Status blocks plus `git log` are the handoff.
   In a shared checkout, only the coordinator stages and commits. If a child
   needs a checkpoint before a long run, it returns the owned preparation;
   the coordinator commits it before dispatching the continuation. Keep the
   index unchanged while a commit hook qualifies its staged export.
4. A fallback in a brief names the route that follows it ("otherwise continue
   in CLAUDE.md order"), so a capacity stop moves the work along.
5. Ask the user only through T3 Code's question tool.

The fixed resume prompt is [coordinator-prompt.md](coordinator-prompt.md).

## Qualifying a debugger observer

CLAUDE.md rule 10 requires an offline test before an observer attaches to an
original process. Wrap the whole controller with the launcher:

```sh
python3 tools/launch_qualified_observer.py --contract suite-v1 --qualify \
  --receipt NEW.json --observer OBSERVER.py [--dependency ADAPTER.py] \
  --test tests/test_OBSERVER.py -- CONTROLLER ARGS
```

Validation finishes before the controller starts. The receipt schema and its
refusals are defined by the launcher and `tests/test_qualified_observer_launcher.py`.
`--contract r41-v1` only re-reads the historical r41 receipt.

A detached observer's passive handoff is checked with
`tools/observer_readiness.py`; see `tests/test_observer_readiness.py`.

## Pre-commit hook

`python3 tools/check_observers.py --install` sets `core.hooksPath=.githooks`
for this checkout. The hook compiles every staged Python file, then runs the
observer tests selected from the staged tree. Documentation-only commits skip
the test run. Code that runs against an original process lives in `tools/`
with a test, so the hook sees it; evidence directories hold outputs only.
The hook also refuses any staged path under `.cache/`: that tree is
gitignored by design, so never `git add -f` evidence. Reports and receipts stay
on disk under `.cache/evidence/`.
