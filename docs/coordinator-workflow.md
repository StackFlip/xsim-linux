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
