# Coordination, 2026-11-01

Carry-over: [October 30](coordination-2026-10-30.md). There is no separate
October 31 note. That day's work was the cache move (c11c96f), the
recreated containers (3a77d1c), and the quick verification round below.

## Quick verification round (held/unverified rows)

Briefs: `.cache/evidence/coordinator-quickwins-20261031/`. Results are in
[held-blockers](metrics/held-blockers.md), under "Status of the 2026-10-30 order".

- `r8panic`: marked as a **duplicate** of the counted `sem` semaphore_block
  panic (user decision, 2026-11-01). In `.cache/visuals/blocker-tree.html` it
  is now `"s":"dup","dupOf":"sem"`, drawn with a dotted "same obstacle" edge.
  No count changes. Still open on `sem`: does the 2026-10-26 recurrence
  reopen the v80 clear? That clear was scoped as one bounded passage.
- `udata` / `hidwake`: commit 1a9d014 (Codex gpt-6.1-sol), attempt 2 of 3.
  udata is unobserved. hidwake is answered-no: under SIGTERM teardown,
  backboardd makes no Close, HID release or port destroy call.
- `senddead`: commits 56ab3d7 and db877ba (Codex gpt-6.1-sol). Unobserved,
  3/3 attempts used.

These were the first measured original runs on the recreated containers and
the Expansion bind mount. Bootstrap ran a full startup, observation and
teardown cycle. Display reached original backboardd. Owner checks passed on
both. The host analysis mount `host-runtime-mount` does not survive a reboot.
Its absence caused 21 suite failures.

## Queued for the next coordinator: `senddead` round 3 (display, Codex)

Unblocked. Dispatch to Codex when available. One measured question:

> Does original backboardd, launched as a launchd_sim UI job on
> `xsim-display` (not a standalone parent-domain diagnostic launch), load
> SimFramebuffer and execute `-[_SFBSwapSurfaceFence initReturningPort:]`'s
> send-dead source creation and activation (0xa93b, 0xa9d3), and, once the
> peer's receive right dies in the ordinary lifecycle, its event block
> (0xaa00)?

Why round 2 failed: all three attempts were standalone launches through
bootstrap-context-exec. In attempt 1, libdyld aborted before backboardd ran.
In attempts 2 and 3, the installed runtime host initializer's
original-parent endpoint lookup returned 5 and exited 78 before
SimFramebuffer mapped. Report:
`.cache/evidence/display-senddead-verify-20261031-r2/report.md`.

Reuse from round 2, without rebuilding:
- `tools/display_senddead_observer.py` (named hardware sites in the mapped
  Mach-O, offline-qualified)
- `tools/run_display_senddead.py`, the controller (GDB helper reaping qualified in db877ba)
- prefix `display-ofd-r7-prefix`
- overlay `display-state-control-r3-overlay`

The new part is the launch path. Start original backboardd under
launchd_sim's UI-job staging, which bootstrap already does for its
backboardd runs (see the attempt-2 launch in
`.cache/evidence/bootstrap-udata-hidwake-verify-20261030-r1/`). Attach after
SimFramebuffer maps. Up to three attempts. Without a measured original
registration, the `senddead` row stays unverified.

## Running: red full suite (CLAUDE.md rule 8)

Codex gpt-6.1-sol was dispatched with
`.cache/evidence/coordinator-quickwins-20261031/brief-red-suite-r1.md`. Its
evidence goes to `.cache/evidence/coordinator-red-suite-20261101-r1/`. The
suite was already red on 10-29 (`-11 != 139`, coordination-2026-10-29.md:327).
After the host mount was restored, the remaining failures are mostly
signal-status shape (`-N` vs `128+N`).
