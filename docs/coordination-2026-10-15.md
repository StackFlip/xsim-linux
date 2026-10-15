# Coordination 2026-10-15 (evening)

Chief-of-staff diagnosis and decisions. Owners read this before the dispatch
below; it supersedes "HOLD for actual UI staging" in the kernel notes.

## Diagnosis

- 44 commits today. `docs/metrics/blockers.csv` records 6 cleared, 10 new.
  Seven progress notes (server-composition, spawn-policy, thread-policy,
  policy-admission, fresh-launch, message-receive, signal-redelivery) now carry
  `Blocker:` lines that describe reviewed-only source and offline links. None
  of that code has executed. It is preparation, not progress.
- The measured UI-stage failure is narrow. The captured SpringBoard xpcproxy
  request (`bootstrap-progress.md` "Original UI SETEXEC and rejected Task 4
  right") carries flags `0x4240` = `POSIX_SPAWN_CLOEXEC_DEFAULT |
  _POSIX_SPAWN_NANO_ALLOCATOR | POSIX_SPAWN_SETEXEC`, apptype 0, Darwin role 2
  (`PRIO_DARWIN_ROLE_UI`), one SPECIAL/Task 4 action whose port is
  receive-immovable and send-movable, and three `/dev/null` OPEN actions.
  v24b (installed in bootstrap) rejects the Task 4 right; v27 (kernel) fixes
  that but returns ENOTSUP for Nano and role.
- The staged six-job UI set (`.cache/large/device26-bootstrap-ui-v24b/ui/configuration/jobs`)
  also uses `POSIXSpawnType=Adaptive` for runningboardd and both cfprefsd jobs
  (apptype `0x600`), which v27's admission controls refuse. Interactive
  (`0x400`: backboardd, notifyd) is already accepted with stored state.

## Decision: v31 UI spawn-attribute contract (kernel)

Same reasoning as the 2026-10-14 WATCHPORTS decision in
`docs/watchports-progress.md`: XNU's behavior for these attributes is stored
task state plus scheduler effects, and the server's accepted uniform no-op
scheduler model already stands in for the scheduler half. Citations are in the
local clone `/home/sal/repo/apple-oss-distributions/xnu` (tag `xnu-12377.1.9`);
the kernel owner re-verifies exact lines before building.

- `_POSIX_SPAWN_NANO_ALLOCATOR` (`bsd/sys/spawn.h:63`): the child's apple
  strings gain `MallocNanoZone=1` exactly as `bsd/kern/kern_exec.c:6406-6414`
  (`NANO_ENGAGE_KEY`, `:6273`). This is loader/apple[] layout work; the
  server has no scheduling role in it.
- `psa_darwin_role != PRIO_DARWIN_ROLE_DEFAULT`: map through
  `osfmk/kern/task_policy.c:1976` (`proc_darwin_role_to_task_role`) and store
  the result as the role of the SETEXEC caller's own task
  (`bsd/kern/kern_exec.c:2643-2650`). Readable through the existing
  task-policy query paths. No priority change. Manifest states
  `scheduler_promotion: none`.
- apptype `0x600` (`DAEMON_ADAPTIVE`) joins `0x400`: store apptype and the
  XNU role/importance-receiver bits as state, no scheduling.
- SPECIAL/Task 4: the v27 narrow setter (`osfmk/kern/ipc_tt.c:2043-2049`,
  `osfmk/ipc/ipc_policy.c:1083-1085`) stands.
- Out of scope for v31 and not a prerequisite: policy admission, ROOT
  admission, task leases, thread policy, fresh launch, message-receive
  ownership, call envelope, signal redelivery. They stay dormant until a
  measured original failure requires one of them. The v26 EPERM is parked:
  capture it only if it recurs.
- Acceptance for v31 on `xsim-native-aux`: all18 and BANK, plus a SETEXEC
  gate that replays the exact captured 184-byte SpringBoard attributes and an
  Adaptive `0x600` variant through original libc `posix_spawn` and verifies
  that exec succeeds, the child's apple[] contains `MallocNanoZone=1`, the role
  query returns the UI mapping and Task 4 is set. Then freeze and hand off.

## Dispatch

- kernel (`xsim-native-aux`): v31 as above.
- bootstrap (`xsim-bootstrap`): a turnkey UI replay that takes a frozen kernel
  snapshot path as its only variable; the spawn-request inventory of every
  staged UI job; one baseline replay on v24b so the replay tooling is proven
  before v31 arrives.
- display (`xsim-display`): a backboardd-ready frozen host-bridge handoff with
  a probe bootstrap can run in its domain to verify SFB lookup, Indigo
  registration, IOSurface.Remote sim-to-host XPC routing and software renderer
  selection; then a time-boxed register/fault-address capture for the HID close
  fault.

## Rule added

`CLAUDE.md` hard rule 9: a dispatch ends with a measured run on the owner's
live container; offline or dormant gates are preparation and change no
`Blocker:` line.
