## Status
Blocker: Original user-cfprefsd's getcwd stalls scanning cache directories because our simulator shim returns device 3 from fstat but device 85 from fstatat64 for the same filesystem.
Evidence: .cache/evidence/native-kernel-cfprefsd-getcwd-20261102-r1/report.md
Next: Bootstrap should independently receive frozen native-sandbox-posix-shm-v89, retain original lsd access buffers/groups, and measure persistence and FrontBoard self shared-memory checks.









## Offline: process dataless-materialization iopolicy backend; provider cb54fdc0, 2026-11-09

Evidence `.cache/evidence/kernel-dataless-iopolicy-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit cd350313). RunningBoard app jobs (Settings,
WidgetRenderer) carry `MaterializeDatalessFiles=true`, which launchd_sim and
xpcproxy_sim apply as spawn dataless iopolicy 2. `native/spawnattr.c`
rejected any explicit value with 45, because `xsim_sys_iopolicysys` had no
backend.

The server now keeps a per-process and per-thread
IOPOL_TYPE_VFS_MATERIALIZE_DATALESS_FILES value, following XNU:
- the spawn attribute is applied at exec;
- inheritance follows XNU;
- process DEFAULT normalizes to OFF, and thread DEFAULT defers to the
  process;
- `iopolicysys` type 3 get and set answer exactly;
- every other iopolicy type stays unsupported.

Enforcement is vacuous on our Linux backings: they offer no dataless
materialization service, so no access can request it. No cloud-placeholder
support is claimed. 11 focused tests pass.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-dataless-iopolicy-20261109-r1/provider`,
SHA `cb54fdc0e9a4888a0155c55a7eca398c846b4efa9b4578377fbdbf61a6089d75`, parent
7a0725a1. It changes darlingserver and both `libxsim_kernel_base` copies.

## Offline: spawn admission for Darwin roles 1, 3 and 4 with exact observable answers; provider 7a0725a1, 2026-11-09

Evidence `.cache/evidence/kernel-spawn-darwin-roles-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 84ae63ec). Roles map as XNU's
`task_policy.c:1984-1989` does:
- role 1 (UI_FOCAL) → TASK_FOREGROUND_APPLICATION (1);
- role 2 (UI) → TASK_DEFAULT_APPLICATION (7), unchanged;
- role 3 (NON_UI) → TASK_NONUI_APPLICATION (6);
- role 4 (UI_NON_FOCAL) → TASK_BACKGROUND_APPLICATION (2).

They are admitted in the shared spawnattr check, the watched path and the
server metadata. This reverses the earlier WidgetRenderer decision for
role 1, on an observable-answer audit:
- `task_policy_get(TASK_CATEGORY_POLICY)` reports exactly the requested
  role (`task_policy.c:590-607`; ours is `duct-tape/src/task.c:1147-1156`);
- the effective-role accessor returns the stored role;
- every other policy, current-QoS, coalition (syscalls 458/459 are null)
  and proc-info coalition or foreground-hardware query still returns its
  existing unsupported error, not an invented value.

Missing effects, documented: UI urgency and QoS ceilings, tiers, SFI,
coalition focal counts and thread-group UI flags. They stay under the
accepted uniform scheduling model. Other unsupported spawn policy (QoS
clamp, MaterializeDatalessFiles and so on) is still rejected. Six focused
tests pass.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-spawn-darwin-roles-20261109-r1/provider`,
SHA `7a0725a1a1bb8007320571828760b4c88446d1b8fe888c14f12d4559ab38d9c8`, parent
7374b1bc. It changes darlingserver and both `libxsim_kernel_base.dylib`
copies. Held for display after r13.

## Offline: workqueue backend starved busy priority buckets; XNU-like worker growth, provider 7374b1bc, 2026-11-09

Evidence `.cache/evidence/kernel-workqueue-starvation-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit f464fc1b).

The backend defect is confirmed by source and by a host reproduction. Our
`xsim_pthread_workqueue_addthreads` only created workers while
`bucket->workers < count`; further work for that priority waited for the
same resident workers, under a pool cap of 64. XNU instead grows the pool
when workers are blocked.

Its role in r12's unrun FrontBoard bootstrap block is not confirmed. r12's
snapshot symbolizes 161 of 162 SpringBoard threads at `_linux_syscall+9`,
157 of them under `_dserver_rpc_hooks_receive_message`. It holds no bucket
or priority data.

The change:
- busy and pending demand is accounted for, and idle workers in a bucket
  are reused before new ones are created;
- completion redrives pending requests;
- the pool cap is 512, with a conservative 64-callback constrained
  allowance;
- the bucket lock moves to `native/local_mutex.h`.
The per-close event semaphore is unchanged. Focused tests pass.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-workqueue-starvation-20261109-r1/provider`,
SHA `7374b1bc67a7257fb5db7bfb32742a23338827658325185b2561f3da1c1d25ef`, parent
1e85f2cd. Only `libxsim_kernel_base.dylib` (host and overlay) changes. Display
r13 measures it.

## Live: SpringBoard's CPU burn was our workloop spin lock; futex lock plus warning rate limit gives home in 12m47s instead of 34m50s, 2026-11-09

Evidence `.cache/evidence/perf-springboard-cpu-20261109-r1/report.md` (OpenAI
gpt-6.1-sol; commits 46875751, db8cb743 and 5d232927). Two paired display
second-boot runs sampled all SpringBoard threads with a qualified sampler.

In the baseline, 188 of 1,420 stopped-thread PCs were in
`libxsim_kernel_base` 0xd850/0xd858 (6331a706…). That is the named-workloop
manager's atomic exchange-and-test loop on `state_lock`
(`native/workloop.c:119`): our code, not Apple's.

The change:
- `state_lock` becomes `native/local_mutex.h`, which takes the lock with an
  atomic when it is free and sleeps with FUTEX_WAIT_PRIVATE/FUTEX_WAKE_PRIVATE
  under contention. The fork barrier and the non-recursive semantics are
  kept. Unexpected syscall failures trap.
- The server rate-limits three repeated warnings (effective-thread-policy
  flavor, mutex without active thread, PthreadCanceled TODO).
- No answer to Apple code changes.
- The other spin locks (ulock registry, workqueue event semaphore, bootstrap
  action, XPC shared memory) are unchanged; they were not attributed.

Measured, baseline against changed:
- SpringBoard CPU: 643.8 % against 79.7 %;
- home recognized at 2,090 s against 767 s;
- mean host load in the first 5 min after home: 60.2 against 10.0;
- total lifecycle: 2,716 s against 1,305 s.
Both shut down with exit 0. The baseline host also ran Ghidra jobs and the
user's VM, so the two changes are not attributed separately.

Frozen provider
`/mnt/DATA/xsim-linux-cache/perf-springboard-cpu-20261109-r1/provider-lock`,
SHA `1e85f2cdc4ec6044c85f7d90484c1e5b04a5de2a21e78d3ad7a3fb652d76de21`, parent
705d45a9. Display r12 adopts it.

## Offline: SpringBoard's SIGILL was our semaphore RPC failing with ECOMM in the close hook, 2026-11-09

Evidence `.cache/evidence/display-springboard-sigill-20261109-r1/report.md`
(display, commit 00546d89) and `.cache/evidence/kernel-rpc-ecomm-20261109-r1/report.md`
(kernel, commit 1e69856b); both OpenAI gpt-6.1-sol.

In display r10, original SpringBoard's SIGILL is the `ud2` in our provider's
`__simple_abort` (libsystem_kernel 0x48a8a). It was reached from
`semaphore_wait_trap_impl` when `dserver_rpc_semaphore_wait` returned -70
(ECOMM) for semaphore 0x1007. That call came from our
`xsim_workqueue_closed_fd` (`native/workqueue.c:77`) during
`close_nocancel`, inside CFBundle resource enumeration.

ECOMM can come from a reply whose number or length is wrong, which is the
same family as the saved-reply and pending-call cases. The exact cause in r10
is unproved, and two threads failing at once is not established.

Replacing the per-close semaphore RPC with a process-local lock was
rejected for now. The hook has no signal masking and no fork reset, so a
drop-in atomic/futex lock would deadlock or corrupt across signals and fork.
A future change needs that semantics first. This happened once and is not
counted; it is parked behind check 4.

## Offline: named-create memory entries for backboardd's HID event queue; provider 705d45a9 frozen, 2026-11-09

Evidence `.cache/evidence/kernel-memory-entry-named-create-20261109-r1/report.md`
(OpenAI gpt-6.1-sol; commits da9bff29, 1f4d4eca and 20b73361). In display
r10, original IOKit `IOHIDEventQueueCreate` asked for
`mach_make_memory_entry_64(..., 0x60003 = NAMED_CREATE|PURGABLE|RW)`. The
provider (`duct-tape/src/memory.c:687-705`) refused it with
KERN_NOT_SUPPORTED, so SpringBoard's HID connection had no queue and every
tap was dropped (0xE00002BC).

The server now implements MAP_MEM_NAMED_CREATE as XNU does. It creates a new
zero-filled object of the rounded size, owned by a named entry with the
requested protection. The purgeable variant requires WRITE and records
NONVOLATILE; nothing about purging or ledgers is invented.
`mach_vm_purgable_control` and `mach_memory_entry_purgable_control` were
aborting `dtape_stub_unsafe` stubs; they now return KERN_NOT_SUPPORTED.
Other flag combinations are still refused.

10 focused tests pass, including real two-process host sharing of the same
pages. The Mach-message transfer of the handle to SpringBoard is not yet
measured.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-memory-entry-named-create-20261109-r1/provider-final`,
SHA `705d45a9030c32c9f6412170a0d3ff746fd38766d91bf2f6b06c26d5cf48b783`, parent
0faf6d92. Only darlingserver changes. Display r11 measures it.

## Offline: SpringBoard's late startup timer is unattributed; timer-IPC diagnostic f673f19b frozen, 2026-11-09

Evidence `.cache/evidence/kernel-startup-timer-delay-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 072afd05). r9's three samples after the startup
deadline show SpringBoard's main thread doing startup work in RPCs: a Mach
message during backlight `_undimFromSource:` (0xb03668), then pthread-canceled
checks in `SBPrototypeController init` (0xb1679e). It was not asleep on the
run-loop timer port set. But the profiler has a 494.6 s hole covering almost
all of the 497.8 s delay. The split between late expiration, queued delivery
and busy startup is therefore unknown. SpringBoard's own log shows its main
thread busy from 15:01:08 (keyboard and setup) until the callback at
15:01:17.7.

r9's warning-level server log span holds 6.8 M lines in about 30 min:
3.8 M "unsupported effective-thread-policy" warnings, 1.4 M mutex
lock/unlock warnings and 158 K PthreadCanceled stubs. This is a possible
performance cost, not yet measured.

Diagnostic provider
`/mnt/DATA/xsim-linux-cache/kernel-startup-timer-delay-20261109-r1/provider-final`,
SHA `f673f19ba2e42b71fe008455188c06995c48de6af32acc5a19d9616fbe5f5920`, parent
0faf6d92. For mk_timer ports only, it logs at Warning the expiration time
against the deadline, the enqueue path or direct handoff, and the selected
receiver thread. The startup delay is off the check-4 path, so this is held
for a later display round.

## Offline: Mach trap 95 (mk_timer_arm_leeway) routed to the server; provider 0faf6d92 frozen, 2026-11-09

Evidence `.cache/evidence/kernel-mk-timer-arm-leeway-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commits 4457b54b and ad2d2076). In display r7, original
SpringBoardFoundation's minute timer got KERN_FAILURE from
`mk_timer_arm_leeway`. The cause is in our code: the provider
libsystem_kernel's Mach trap table slot 95 is empty. So
`__unknown_mach_syscall` (0x68990) printed "Unimplemented mach trap" and
returned 5 without contacting the server. The server's XNU
`mk_timer_arm_trap_internal` was never reached, and no RPC existed for it.

The fix is an appended RPC 89. It routes to the server's existing
`mk_timer_arm_leeway_trap`, and a new adapter library
(`libxsim_mk_timer.dylib`, host plus sim copy) is bound at slot 95.

Flags pass through unchanged. Published XNU, both 12377.1.9
(`osfmk/kern/mk_timer.c:277-290`) and current main, defines only
NORMAL/CRITICAL, ignores other bits and schedules against absolute time.
The behaviour matches that, and bit 1 gets no invented meaning (the
coordinator's decision). A known limit: with a nonzero sleep offset,
continuous-time deadlines fire late, as they would under that code. r7
measured a continuous base of 0.

Ten focused tests pass. They include flags 3 returning KERN_SUCCESS with an
on-time 48-byte expiration message.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/provider-final`,
SHA `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`, parent
f6b20f0e. Display r8 measures it.

## Live probe: saved-reply collision not reproduced in 9,136 interrupt rounds, 2026-11-09

Evidence `.cache/evidence/kernel-saved-reply-repro-20261109-r3/report.md`
(OpenCode GLM-5.3; commits 157353a2, 72078916, 3dd4f916 and 3f929088. The
attempt-3 analysis is by the coordinator, after GLM hit its 5-hour limit.)

The synthetic Darwin probe ran on xsim-native, provider 816d6820, in three
attempts:
- Attempt 1: a signal flood re-interrupted the probe's own interrupt
  handling, so no round completed.
- Attempt 2: dyld failed to bind `_stdout`, so the probe never ran.
- Attempt 3: barrier-paced rounds at load 3.4. 9,136 rounds completed, with
  6,220 server saved-reply sends, zero stalls and no collision marker. The
  probe was cut short at 128 s by the runner's 420 s timeout; that is
  instrument teardown, not a server abort.

The providers were restored exactly. The collision stays a single natural
occurrence (cfprefsd, load 19–30); provider 816d6820's dump stays in the
display lineage. Not counted.

## Offline: pending-call overwrite abort; diagnostic provider f6b20f0e frozen, 2026-11-09

Evidence `.cache/evidence/kernel-pending-call-overwrite-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 27aa69fc). In display r6 the server (kernel
0858ed08) aborted with `Thread's pending call overwritten while active`
(`src/thread.cpp:278`, `Thread::setPendingCall`). That happens when a second
ordinary call reaches a Thread whose pending slot has not yet been made
active.

The retained log cannot identify the thread or the calls:
- warning level suppresses "Received call" records;
- the guard throws without a diagnostic;
- there is no saved-reply dump after r6's offset.

The source audit lists the routes to the guard:
- two ordinary requests in one inbox batch or before dispatch
  (`server.cpp:544-552`);
- a send retry after an uncertain delivery;
- client reentrancy (signal, cancellation or S2C) issuing an ordinary RPC
  while a request is pending, including after a queued InterruptEnter is
  promoted (`thread.cpp:567-577`);
- an early or misrouted reply releasing a client early.
None is established.

Diagnostic provider `/mnt/DATA/xsim-linux-cache/kernel-pending-call-overwrite-20261109-r1/provider-final`,
snapshot SHA `f6b20f0e0c21a7bb08a6dd22a3b27e768cd9d1e003a4115a740736d8d06a83fa`,
parent 0858ed08. Before the unchanged throw, it logs both calls, the
thread's identities, call ages, interrupt state and the saved-reply rings.
Display r7 runs it.

## Offline: SpringBoard gets its real code-signing identity; provider 0858ed08 frozen, 2026-11-09

Evidence `.cache/evidence/kernel-springboard-csidentity-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit f6dcb044). This is offline plus a freeze: no
install or live run.

This follows installd's 2026-11-07 change, admitting only the pinned original
SpringBoard (e16fd052…) through the same bounded at-load validation (option a).
The generalization was not built because no measured failure needs it yet.
SpringBoard's CodeDirectory references its external Info.plist and
CodeResources (special slots 1 and 3), so a versioned verifier also checks those
two read-only files against their signed hashes. The code-page, CMS, Apple-chain
and revocation checks are retained.

The answers come from the signature:
- identity `com.apple.springboard`, with no team ID (ENOENT);
- cdhash `783fe56d39fce56688e54a442752d4f2227f9896`;
- status `0x20000001`.

Retirement follows installd's lifecycle hooks. Five new tests and the
lsd/installd regressions pass.

Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-springboard-csidentity-20261109-r1/provider-final`,
snapshot SHA `0858ed08508e64339a0834091017e41b6de6a1fbdf3268e13e8ff371d3d672f8`,
parent 816d6820 (saved-reply diagnostics kept). It is for display's next
composition, together with bootstrap's IconServices staging. SpringBoard's
actual csops reply and the container result remain unmeasured.

## Offline: WidgetRenderer spawn returns 45 because role 1 (focal UI) has no backend, 2026-11-09

Evidence `.cache/evidence/kernel-widgetrenderer-spawn-20261109-r1/report.md`
(OpenAI gpt-6.1-sol, commit 34de19b3, tests only). This is offline: no freeze,
install or live run.

Original runningboardd builds a generated WidgetRenderer job: SystemApp,
`InitialTaskRole=1`, MaterializeDatalessFiles. The decompiled launchd_sim
(8ec3fd55…) passes role 1 unchanged to `posix_spawnattr_set_darwin_role_np`
(set at 0x100016e1e). The first rejection the source predicts is
`native/spawnattr.c:42`, `role && role != 2`, which runs before the
ordinary/watched path is chosen. The watched path (`spawn_ports.c:166`) and
the server (`duct-tape/src/task.c:2468-2477`) would reject it again. This
attribution comes from static analysis; it has not been captured live.

Role 1 is PRIO_DARWIN_ROLE_UI_FOCAL, which maps to TASK_FOREGROUND_APPLICATION
(XNU `osfmk/kern/task_policy.c:1984-1989`). Its policy effects are UI-urgent QoS
(`:836-839`) and focal coalition and thread-group state (`:1358-1369`); the
backend implements neither. Admission therefore stays unchanged (rule 5). The
new regression test locks in the -45 rejection with no side effects.
MaterializeDatalessFiles=2 is a later, separate rejection
(`spawnattr.c:48-60`).

Coordinator note: RunningBoard launches ordinary foreground iOS apps through the
same focal role, so acceptance check 4 ("open an actual iOS app") will need a
truthful foreground-role backend, and probably dataless policy 2. This is a
future prerequisite, not a counted blocker yet: no app launch has been measured.

## Saved-reply capture provider 816d6820, 2026-11-08

Evidence `.cache/evidence/kernel-saved-reply-capture-20261108-r2/report.md`
(OpenAI gpt-6.1-sol, commit 76f02e8f). This adds diagnostics only on top of
`325aded3…`. Each server thread keeps a fixed 64-entry ring, plus one global
ring for replies sent with no thread object. The rings record saved-slot
assignments, client pushes, pending transfers, interrupt frame push/pop and
reply enqueues: reply number and code, length, descriptor count and
destination address, under the thread lock. The guard at `src/call.cpp:219`
is unchanged. Before it throws, it logs the existing and incoming reply
headers, resolves the sender socket through `/proc/<pid>/net/unix` and fds,
and dumps the rings at Warning level. A fixture runs the production
record/dump/guard code and shows the dump and the original exception. A
synthetic Darwin program (200 semaphore waits interrupted by a signal whose
handler makes RPCs, fresh prefix) returns 200 KERN_ABORTED and finishes all 200
handlers without a collision. The collision is not reproduced. Frozen
`/mnt/DATA/xsim-linux-cache/kernel-saved-reply-capture-20261108-r2/provider-final`
(snapshot.json SHA-256 `816d6820…`; only darlingserver changes; coordinator
re-verified 29 files). Full suite 2,800 passed, 41 skipped.

## cfprefsd saved-reply collision: offline reconstruction, pushed reply unidentified, 2026-11-08

Evidence `.cache/evidence/kernel-saved-reply-cfprefsd-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, analyzer commit 0efe2bd5). This is preparation, not a
measured run. From display's frozen log and the server source, the occupied
slot in cfprefsd worker 50808's interrupt frame is the interrupted
`semaphore_wait` reply (call 60, result 14). Display routes that reply into the
interrupt frame (`src/thread.cpp:1437-1454`) and sends it only after
interrupt_exit (`src/call.cpp:844-860`). Before any exit, the client pushed an
8-byte reply, and its header and socket are not logged. The loader's push path
(`rpc.c:1785-1787`; mldr 0x40b48d) pushes back any reply received after
interrupt_enter that isn't interrupt_enter's own. The October repair
(signals blocked before checkout, TLS descriptor cleared, filled sigsuspend
mask) is present in mldr `c14abf16…`.

Controls: the failing log also has worker 49023 with the same interrupted wait
and no push. The thread_info run has eight interrupted waits, all KERN_ABORTED,
with no pushes, and three reach interrupt_exit and "Going to send saved reply".
So KERN_ABORTED alone does not cause the collision. There are three candidate
causes:
- a reply for another thread on a shared or reused socket;
- the same wait reply both saved and sent;
- a nested or stale interrupt frame.

Next is a server-side capture of both headers at the guard. The full suite had
two errors, in a HID observer deadline and a filesystem-identity
`/proc/<pid>/exe` race; both pass on focused rerun.

## thread_policy_get no longer aborts the server; provider 325aded3, 2026-11-08

Evidence `.cache/evidence/kernel-thread-policy-get-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, commit df4f84d7). Display's SpringBoard run ended when its
main thread's thread_policy_get hit the unconditional unsafe stub in
darlingserver `duct-tape/src/thread.c:1369-1371`. The retained log tail and
profile do not show the flavor. The replacement follows XNU
`osfmk/kern/thread_policy.c:1283-1582`: a null thread returns 4 and an
inactive one returns 37. With get_default, flavors 1, 3, 7, 8 and 9 return
XNU's documented defaults (timeshare=1; importance 0; packaged zero QoS;
unspecified tier). The scheduler-dependent flavors (2, 10), flavor 4 (affinity),
flavors 6 and 11 (policy state), and every current-state read return 46. The
server's thread_policy_set stores nothing, so there is no state to report.
Unknown flavors (including 5) return 4, and short counts return XNU's error.
The server logs flavor, result, count and get_default at Warning level. A live
Mach probe on xsim-native (48 queries) passed, and the server answered after an
unknown flavor. Remaining unsafe stubs nearby are an inventory, not predictions:
thread_set_policy, thread_wire, thread_getstatus_to_user and
thread_setstatus_from_user (thread.c:1450-1466), act_get/set_state, thread_abort,
thread_create_from_user (1214-1244), and task.c's task_info default (1121).
Frozen `/mnt/DATA/xsim-linux-cache/kernel-thread-policy-get-20261108-r1/provider`
(snapshot.json SHA-256 `325aded3…`, parent `9b5836ea…`, only darlingserver
changes; coordinator re-verified all 29 files). No original Apple process
ran. Full suite 2,791 passed, 41 skipped.

## Unaligned mincore now succeeds; provider 9b5836ea, 2026-11-08

Evidence `.cache/evidence/kernel-mincore-sqlite-20261108-r1/report.md`
(OpenAI gpt-6.1-sol, commit 07fc67c0). Display's SpringBoard run traps in
SQLite's `fts3TokenizerFunc` after a nonzero mincore result. Darling's
`_sys_mincore` (libsystem_kernel 0x5ce20; source
`emulation/src/xnu_syscall/bsd/impl/mman/mman.c:82-91`) forwards addr/len
unchanged to Linux mincore, and Linux rejects a start that isn't page aligned.
XNU rounds the range out to whole pages (`osfmk/vm/vm_sanitize.c:505-566`).
Darwin probe on xsim-native, length 8, before → after: malloc+1, dylib text
and stack+1 change from -1/EINVAL to 0 with vec 01; an aligned pointer stays 0;
a range crossing a page boundary gives 01,00; overflow stays EINVAL. An unmapped
hole still returns ENOMEM, where XNU returns 0 with 0x80, and only Linux's
INCORE bit is reported. Both of these are left unfaked. The replacement
function rounds the start down and extends the length, then makes the same
real syscall. Frozen
`/mnt/DATA/xsim-linux-cache/kernel-mincore-sqlite-20261108-r1/provider-final`
(snapshot.json SHA-256 `9b5836ea…`, parent `1f87be2e…`, only
libsystem_kernel.dylib differs; coordinator re-verified all 28 files). No
original Apple process ran. Which mincore call SpringBoard failed is still
unmeasured. Full suite 2,784 passed, 41 skipped.

## thread_info no longer aborts the server; provider 1f87be2e, 2026-11-08

Evidence `.cache/evidence/kernel-thread-info-flavor-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `a7f2587f`, patch
`native/patches/darlingserver-thread-info-errors.patch`). The server's duct-tape
`thread.c` thread_info implemented only flavors 3 (basic) and 4 (identifier),
and every other flavor fell into `dtape_stub_unsafe`, which aborts. Now flavors
6 and 12 return XNU's own answers: 46 for debug on a release build, and 28
(KERN_INVALID_POLICY) for FIFO. Flavors 5, 10 and 11 (extended, timeshare,
round-robin) return KERN_NOT_SUPPORTED (46), because our Linux scheduling
backend has no real accounting or priority values for them. Unknown flavors
return KERN_INVALID_ARGUMENT, as XNU does, and the server logs the flavor
number. Short buffers return 4 and null arguments are refused. Live probe on
xsim-native: every case returns its expected code and the server answers a
query made after an unknown flavor. Frozen
`/mnt/DATA/xsim-linux-cache/kernel-thread-info-flavor-20261108-r1/provider`
(snapshot.json `1f87be2e…`, display lineage `69a39b5b` with only the server
rebuilt). SpringBoard's actual flavor is not identified: the cold log tail has
no request body, and the host libpthread's call uses flavor 4.

## Named-workloop registry has no fixed count; provider 69a39b5b, 2026-11-08

Evidence `.cache/evidence/kernel-workloop-registry-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `1bb7b411`). `native/workloop.c` replaces the
64-slot named-workloop array with a linked registry under the same lock. The
only ENOMEM left there is a real calloc, semaphore or manager failure,
matching XNU `kern_event.c:3554-3624`. The audit found the old code already
freed slots on retirement, destroy and fork, so the limit was on workloops
alive at once, not a leak. The per-loop 64-note array is unchanged. Frozen
`/mnt/DATA/xsim-linux-cache/kernel-workloop-registry-20261108-r1/provider`
(snapshot.json `69a39b5b…`, display lineage d6144f0a plus this change). Live
probe: 1,000 distinct workloop IDs in batches of 128 held at once, each
reused with MUST_EXIST, no ENOMEM, exit 0. Attempt 1 hit its 90 s inner
timeout at 594 IDs; workloop creation is slow. All nine providers were
restored.

## SpringBoard's dispatch ENOMEM is a kevent_id workloop poke; our registry caps at 64, 2026-11-08

Evidence `.cache/evidence/kernel-dispatch-kevent-enomem-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commits `74426f36`, `510f17d5`). Offline: SpringBoard's
`_dispatch_kq_poll` returns to libdispatch 0x23e40 from **kevent_id** (call at
0x23e3b) with flags 0x403 and one EVFILT_WORKLOOP (-17) change carrying
THREAD_REQUEST. Its state and QoS fields are not captured. In
`native/workloop.c`, `xsim_sys_kevent_id` allocates a missing loop
(1157-1160). `allocate_loop_locked` returns ENOMEM when its 64-slot registry
is full (`workloop.o` compares with 0x40 at 0xe93), and also on calloc or
semaphore failure. XNU `kern_event.c:3554-3624` creates named workloops from a
zone and a hash and has no fixed count limit. Live probe on xsim-native,
provider `d6144f0a…`: the same request shape on 66 distinct workloops gives 64
successes, then errno 12 on the 65th. The cold display log windows show no
server -12, consistent with a client-side adapter limit. SpringBoard's actual
occupancy is not yet sampled. Audio, offline: CoreAudio's `HALC_ProxySystem`
looks up `com.apple.audio.audiohald` (bootstrap_look_up2 at 0x28d6c2); without
it ConnectToServer retries through dispatch_after.

## Display-lineage provider with the role-2 spawn adapters (d6144f0a), 2026-11-08

Evidence `.cache/evidence/kernel-display-role2-provider-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `8d659b83`). Display's lineage `02168691…` gets the
same `native/spawn_ports.c` change, App watch-port admission plus watched
Darwin role 2. The base adapters are rebuilt from display's recorded objects
and link command. The server is byte-identical (`7abceb55…`), and only the
host and simulator base-adapter payloads change. Frozen
`/mnt/DATA/xsim-linux-cache/kernel-display-role2-provider-20261108-r1/provider`
(snapshot.json `d6144f0a…`). Live probe on xsim-native: App with role 2 and
three watch ports spawns, keeps them across exec and transfers them to a
replacement. All nine providers were restored by hash. In bootstrap's graph,
original systemstatusd runs on the equivalent bootstrap-lineage provider.

## Watched App spawns carry Darwin UI role 2; provider e7eadcbb frozen and probed, 2026-11-08

Evidence `.cache/evidence/kernel-systemstatusd-role2-20261108-r1/report.md`
(OpenAI gpt-6.1-sol; commit `821532d0`). Bootstrap captured launchd_sim's
systemstatusd request: App 0x100, Darwin role 2, three watch ports. The
watched branch of `native/spawn_ports.c` now admits role 2 and applies it
through the existing raw backend (metadata RPC 6 before exec, consumed by the
server's exec task construction; XNU `resource_private.h:148`,
`task_policy.c:1987-1989`). Every other field check is kept. The rejection
diagnostic that wrote to the caller's Linux fd 2 is removed. Frozen
provider `/mnt/DATA/xsim-linux-cache/kernel-systemstatusd-role2-20261108-r1/provider`
(snapshot.json `e7eadcbb…`): `1ecc5f77` with only the two base adapter dylibs
changed. Live component probe on xsim-native (controller exit 0, 9.1 s): an App
with role 2 and three watch ports spawns. The child asserts role 7, App type
5 and importance bits 11, and keeps three watches across exec and on transfer to
a replacement child. All nine providers were restored by hash. Original launchd
was not run.

## App watch-port spawns admitted; provider 1ecc5f77 frozen for bootstrap, 2026-11-08

Evidence `.cache/evidence/kernel-systemstatusd-spawn45-20261108-r3/report.md`
(OpenAI gpt-6.1-sol; commit `6533c7d5`). `native/spawn_ports.c` now admits App
(0x100) in the watched-spawn branch next to 0x400/0x600, and keeps every other
field check. A rejected watched spawn writes one stderr line with apptype,
flags, role, watch count, action counts and the rejecting check, and still
returns 45. Two earlier Astra rounds tried to capture launchd's request with a
debugger on xsim-native. r1 reproduced the 45 with a host probe; r2 lost all
three attempts to observer setup. Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-systemstatusd-spawn45-20261108-r3-final/provider`
(snapshot.json `1ecc5f77…`): bootstrap's 06ff37a1 with only the two base adapter
dylibs changed. Host component runs on a new kernel prefix:
- App with one watch port now gives the missing-target result (2), not 45.
- A real App child receives 5 watch ports and keeps them across exec.
- The ports transfer to a replacement child.

Original launchd_sim/systemstatusd were not run. A full test discovery run was
interrupted, so no full-suite pass is claimed. The Status line is unchanged
until bootstrap measures the original daemon.

## systemstatusd trampoline spawn 45: App-with-watch-ports rejection reproduced, 2026-11-08

Evidence `.cache/evidence/kernel-systemstatusd-spawn45-20261108-r1/report.md`
(OpenAI gpt-6-astra; probe and fixture `dbf5ed83`). Original launchd_sim's
trampoline (0x100016748, posix_spawnp of xpcproxy_sim at 0x100017184) sets
process type App (0x100) through setprocesstype_np and attaches importance watch
ports (set_importancewatch_port_np at 0x100016e3c). `native/spawn_ports.c:158`
admits watched spawns only for apptype 0x400/0x600 and returns -45 for App
before any RPC. A host probe on xsim-native with the public spawn API:
App with no watch ports gives 2 (missing target, as intended); App with one watch
port gives 45. XNU attaches watch ports for any apptype
(`osfmk/kern/task_policy.c:2151-2153`), so dropping them is not a valid no-op.
Component result only: launchd's full systemstatusd request is not captured,
and the Status line is unchanged.

## installd gets its real code-signing identity, 2026-11-07

Bootstrap found containermanagerd rejecting original installd with
NOT_CODESIGNED because CS_OPS_IDENTITY returned null (9bc261b5). The
2026-10-26 backend answers identity, status and cdhash only after bounded
at-load validation: pinned image bytes, matching mappings, the canonical
read-only path, and signature validation. Its branch admitted only lsd.
`native/installd_load_validity.hpp` and
`native/patches/darlingserver-installd-load-validity.patch` admit original
installd through the same validation, and keep the lifecycle invalidation.
The answers come from installd's CMS-authenticated CodeDirectory:
- identity `com.apple.installd`, with no team ID;
- status `0x20000001` (`CS_SIGNED|CS_VALID`);
- cdhash `8a1432f4317633d7062af0b4c1a49f041cbf36f1`.

No platform, entitlement or ongoing-integrity claim is added. Display's round-4
log shows other processes also querying CS identity (self/peer):
- datamigrator 2/1, migrationpluginwrapper 2/0, SpringBoard 1/0;
- backboardd 3/1, lsd 0/1, runningboardd 6/7;
- containermanagerd 1/10, containermanagerd_system 1/16.

Whether those are answered is not measured; a general rule may be needed if they
stop someone. 46 focused tests, 4 exact-source tests, the mapping harness,
protocol equality and a native smoke pass. The server is rebuilt on v92.
Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-installd-csidentity-20261107-r1/provider`
(snapshot.json SHA-256 `02168691…`; the 179b5813 set with the server
replaced). Evidence:
`.cache/evidence/kernel-installd-csidentity-20261107-r1/report.md`.

## Scheduler entry preserves the semaphore wait gate, 2026-11-07

The converged server retained the complete v91 gate, but every scheduler
resume called `dtape_thread_entering`, which cleared `TH_WAIT` without
publishing a completed wait result. That lets an unrelated resume return
`THREAD_WAITING` (-1) through the gate. The extended synthetic harness
includes that entry hook: the converged source fails and the fixed source
passes for stack and continuation waits. The cumulative v92 patch preserves
waiting bits on entry and keeps the v90 diagnostic; it changes no Apple file.

Display's retained last waiter events have the same sequence as the earlier
catch: timedwait49, pthread_canceled-38, S2C signal, interrupt_enter,
push_reply, s2c_perform, then blocking-handoff-1. The log does not identify
the exact scheduler enqueue; the source path is reproduced, not dynamically
traced. All four compared source files match the earlier v91 build.

Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-semaphore-recurrence-20261107-r1/provider`,
snapshot SHA-256 `179b58138fd62d7dc000f2e77a798dd246d8ffd2041ca61b93f8dc303a1ed9b0`.
It preserves cd3816b6's runtime set except darlingserver; the server is
`ff61ae20c635f34d30dc3100682f7fa6b879511658d4503dfce1b0d4a5e8392d`.
All generated RPC files remain equal. Forty focused checks and the four
exact-source checks pass. A server startup/shutdown smoke on xsim-native
passes on attempt3 after two pre-exec permission failures; no original
Simulator workload is run. Full discovery timed out after180 seconds without reported failures; no
full-suite pass is claimed. Cleanup receipts and the full result are in
`.cache/evidence/kernel-semaphore-recurrence-20261107-r1/analysis.md`.
The Blocker and acceptance checks remain unchanged. Next is independent
display receiving and the original S2C workload on this frozen provider.

## Converged provider: bootstrap's components plus the v91 wait gate, 2026-11-07

Display's lsd could not save its stores (POSIX 78) because the two owners'
provider sets had diverged (display e0fa31bd):
- bootstrap carries the v88 `access_extended` adapters and binding and a v89
  server;
- display carries v87 adapters without `access_extended` and the v91 server.

No other adapter component is missing. The converged set keeps bootstrap's
adapters (`libxsim_kernel` `5118199f…`, `libxsim_kernel_sim` `c7d2c1d5…`) and
bootstrap's client (`libsystem_kernel` `822e78a5…`, which has access_extended,
listxattr and setattrlist). It rebuilds the sealed v89 server with the
cumulative v90 diagnostic and v91 wait gate (`darlingserver` `f4b61528…`). The
three generated RPC files equal both v89 and the earlier v91 build.
Results:
- 54 focused tests, the 2 runner tests and the semaphore harness against the
  exact rebuilt source pass;
- a start/stop smoke on xsim-native passes on its third attempt;
- the user-1000 probes give listxattr 0/20, birth time 0, unsupported security
  45 and malformed 22.

Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-converged-provider-20261107-r1/provider`
(snapshot.json SHA-256 `cd3816b6…`; 21 payload files with sources in
`file-origins.json`). Evidence:
`.cache/evidence/kernel-converged-provider-20261107-r1/report.md`.

## Display client gets the same listxattr and setattrlist fixes, 2026-11-07

Display's v91 provider set (`517c41c0…`) carries a different client build:
`libsystem_kernel.dylib` `46f61604…`. Disassembly shows the relevant functions
match bootstrap's build byte for byte, with the same defects:
- listxattr at 0x68137/0x6816e;
- setattrlist validation at 0x6851f/0x673a7.

`tools/build_listxattr_path.py` and `tools/build_setattrlist_metadata.py` now
pin this base separately, by full-image SHA-256, entry address and exact old
bytes. The patched client is `7fbd3c0e…`. The probes as user 1000 give:
- listxattr on a file with no attributes: 0;
- birth-time setattrlist: 0;
- unsupported security: 45;
- malformed request: 22.

Frozen display provider:
`/mnt/DATA/xsim-linux-cache/kernel-display-client-deltas-20261107-r1/provider`
(snapshot.json SHA-256 `2bede67f…`, the 517c41c0 set with only the client
replaced). Full suite: 2,735 tests, 41 skipped. Evidence:
`.cache/evidence/kernel-display-client-deltas-20261107-r1/report.md`.

## setattrlist answers unsupported metadata the way XNU does, 2026-11-07

Bootstrap's store replacement failed with EINVAL after the listxattr fix
(054832d6). CoreServicesInternal 0x2424f calls
`CFURLSetResourcePropertiesForKeys`, which reaches `setattrlist(…, options=1)`
at 0x1be30. In the frozen Darling client, the path form (0x6851f) and the
descriptor form (0x673a7) reject birth-time and security masks with EINVAL,
following Darling's `setattrlist_generic.c:74-75`. XNU's `vnode_setattr`
returns ENOTSUP when extended security is requested on a volume without it
(`bsd/vfs/kpi_vfs.c:3116-3121`). For attributes the filesystem does not
support, such as birth time, it succeeds after `VNOP_SETATTR` and
`vnode_setattr_fallback` (`:3136-3140`, `:3210-3339`).
`tools/build_setattrlist_metadata.py` replaces only the two client validation
regions:
- birth time is accepted and not stored (Linux cannot set it);
- unsupported security returns ENOTSUP;
- a malformed request still returns EINVAL.

The synthetic probe (`tools/setattrlist_metadata_probe.c`), as user 1000 on a
store copy, gives:
- birth time 22 → 0, in both forms;
- security 45;
- mode-only 0;
- malformed 22.

The exact mask and buffer original lsd passes are not measured yet. Frozen
provider:
`/mnt/DATA/xsim-linux-cache/kernel-setattrlist-einval-20261107-r1/provider-r2`
(snapshot.json SHA-256 `06ff37a1…`), b02c3621's set with only the client
changed. 17 focused tests pass. Evidence:
`.cache/evidence/kernel-setattrlist-einval-20261107-r1/report.md`.

## listxattr passes the translated path to Linux, 2026-11-07

Bootstrap found that lsd's store save fails because the frozen Darling client
`libsystem_kernel.dylib` (SHA-256 `9a1c5116…`) expands the path in
`_sys_listxattr` through vchroot and then passes the original Darwin path to
Linux (bootstrap note, 2026-11-06; evidence
`.cache/evidence/bootstrap-lsd-xattr-transfer-20261106-r1/analysis.md`).
`tools/build_listxattr_path.py` applies a fail-closed delta to that client.
It checks the client SHA-256, the `_sys_listxattr` entry at 0x68080 and the
exact old bytes. At 0x68137 (llistxattr) and 0x6816e (listxattr) it changes
`mov -0x1020(%rbp),%rdi` to `lea -0x1010(%rbp),%rdi`, so both forms hand
Linux the expanded `vc.path`. Four bytes change. A full source rebuild was
avoided because today's Darling source also changes xattr name translation
and other calls. This is our compatibility client, not an Apple image. The
synthetic probe as user 1000 now gets 0 for a file with no attributes and 20
bytes for a file with one, in both forms. `removexattr` and `setxattr` still
have path defects, and the descriptor forms are unaffected; none of these is
on lsd's no-attribute path. Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-listxattr-path-20261107-r1/provider`
(snapshot.json SHA-256 `b02c3621…`; client `85882aba…`). 11 focused tests
pass; the full suite was interrupted. Evidence:
`.cache/evidence/kernel-listxattr-path-20261107-r1/report.md`.

## Semaphore wait gate: a resumed microthread reparks until woken, 2026-11-06

Display caught the semaphore panic (8ac4f0b): original launchd_sim thread
441's semaphore wait came back from the blocking handoff with THREAD_WAITING
(-1). In the v90 server, `duct-tape/src/thread.c:535-568` suspends the
microthread once and then returns whatever wait result is stored, so any
resume that is not a wake (here a signal delivered to thread 441 through
server-to-client `interrupt_enter` → `s2c_perform`, after a `semaphore_timedwait`
returned 49 and a `pthread_canceled` returned -38) reaches
`semaphore_convert_wait_result` with -1. XNU's scheduler returns from
`thread_block_reason` only for a runnable, woken thread
(osfmk/kern/sched_prim.c:2932, 3752-3825). The exact scheduling event that
resumed the thread is not proved.

`native/patches/darlingserver-semaphore-wait-gate-v91.patch` reparks the
microthread while `TH_WAIT` remains, on both the stack and continuation paths,
keeping the deadline and the v90 diagnostic. `thread_release` ends a wait that
a suspension interrupted with THREAD_INTERRUPTED, as a signal does in XNU, and
semaphore results now distinguish terminated and timed-out waits. Frozen
server-only provider:
`/mnt/DATA/xsim-linux-cache/kernel-semaphore-thread-waiting-20261106-r1/provider`
(snapshot.json SHA-256 `d33b55f0…`, darlingserver `c42bf169…`). 39 focused
tests pass, and the synthetic harness reproduces -1 on v90 and passes on v91. A
start/stop smoke on xsim-native passes. A clean rebuild did not match byte for
byte (recorded in the evidence's analysis.md). The original workload is
untested. Evidence:
`.cache/evidence/kernel-semaphore-thread-waiting-20261106-r1/report.md`.

## Sandbox POSIX shared-memory component, 2026-11-03

FrontBoard's state-store preflight now has bounded NONE self-PID support for
ipc-posix-shm-read-data and ipc-posix-shm-write-create, internal filter5/flags1.
REA/Ghidra decompiles hasSandboxAccessForIdentifier0x6a366 and name helper0x6a91f
before the component run: sandbox_check(getpid(),operation,0x40000011,name),
names /FBW1:<identifier> and /FBW2:<identifier>. The same list also contains
write-unlink, which remains78; unobserved write-data remains78. Names are1–31
bytes plus NUL. UNKNOWN/foreign-token/unaligned45 and unsupported78 preserve output.

One xsim-native attempt exits0 in60.858s: parent31checks, fork/exec child3checks,
raw UNKNOWN2controls, zero failures. The complete v88 adapters, including
access_extended, stay byte-identical; only the server changes to99d0e2e4.
New owned prefix /mnt/DATA/xsim-linux-cache/nps89p reuses
/mnt/DATA/xsim-linux-cache/ios26-access-extended-v88-overlay; server11473 is live.
Prior nax88p is stopped/preserved. This component result leaves the original
Blocker/Evidence unchanged. Independent original FrontBoard receiving is required.
Frozen `/mnt/DATA/xsim-linux-cache/native-sandbox-posix-shm-v89/snapshot`,
snapshot.json SHA256 `2a5d782f1945fe80ef9e73539ce1a7bb97255cc77c981b5f314b8b5d2c6881e3`, contains747
read-only payloads, complete v88 adapters, corrected current source/build metadata,
install/rollback archives and qualification receipts. Full discovery passes2320
tests/40 expected skips, zero failures/errors (2196.658s). Two existing host-only
qualification races are repaired: bounded GDB load60s and a target-completion
barrier before synthetic detach; production observers remain unchanged.
Evidence: `.cache/evidence/native-sandbox-posix-shm-20261103-r8/report.md`.

## Bulk access permission component, 2026-11-03

The static destination-file WRITE_OK request now passes syscall284 in
xsim-native: one descriptor, offset16, flags0x400, total1040bytes. Original
entries/results were not captured in bootstrap aff8d25. REA/Ghidra and the
original instructions at0x23150-0x23195 derive this shape from
CoreServicesInternal __URLReplaceObject; its path is the existing destination
URL, not a directory/two-file array. The concrete original pathname is unknown.

XNU vfs_syscalls.c:6970,7033-7040 ignores the supplied uid and uses the selected
real credentials. The provider reads those credentials from darlingserver and
uses Linux faccessat2 in an isolated credential worker. Unknown groups and
rights without equivalent Linux semantics retain ENOTSUP. No server change.
The first probe returns per-entry45 for unknown supplementary groups; the
second explicitly establishes its real GID through setgroups, then returns
existing[0], malformed EINVAL22 with unchanged sentinel, and missing[2]. The
third exits3 creating its fixture file before any permission check; no fourth
launch is made and the additional UID-transition control remains unverified.
The frozen probe source is exactly the passing second attempt's source.

Frozen `/mnt/DATA/xsim-linux-cache/native-access-extended-v88/snapshot-r2/snapshot.json`, SHA256
`ea082ecd26f150f13714da958cccd5dc8ade93cbffbc031bfad37b070dc358ad`, includes read-only providers, install/rollback archives,
source/build/qualification receipts and the measured probe. Only the host
libsystem_kernel and paired top adapters change from v87; no other owner is
installed into. Current prefix `/mnt/DATA/xsim-linux-cache/nax88p`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-access-extended-v88-overlay`; server10506 is
live and prior nsr87p is preserved/stopped. Rule9 preserves the original
Blocker/Evidence lines because this is a component result, not an original
lsd replay. Bootstrap must retain actual entries/results and credential groups
on its next lifecycle and measure replacement/persistence independently.
Full discovery passes2305 tests/40 expected skips, zero failures/errors
(2938.895s); the final frozen seal includes its complete receipt and streams.
Evidence: `.cache/evidence/native-access-extended-20261103-r7/report.md`.

## Writable LaunchServices store replacement component, 2026-11-03

The exact metadata request that bootstrap observed returning45 now succeeds on
a writable prefix regular file, and renamex_np(RENAME_SWAP) exchanges two actual
inodes. This is a component result; no original lsd lifecycle is replayed, so
rule9 preserves this note's existing Blocker and Evidence lines.

Before the run, REA/Ghidra decompiles CSI corePropertyProviderPrepareValues at
0x19acb and _URLReplaceObject at0x22b42. The former calls filtered getattrlist
at0x19fe6/options0x25 and turns syscall errors into POSIX errors. The latter's
conditional swap at0x2449b passes the temporary and destination paths with
flags2; its failure branch does not retry with plain rename or copy.
The measured request is count5/reserved0/common0xd7dfde0d/volume0/directory5/
file0x3601/extended0x350/capacity1310. The old producer rejects common bits
0x01c04000 and file bits0x3600 at its allowlist. FULLPATH is not requested;
the options already pass validation, and the FD identity producer serves the
writable prefix without a runtime-only restriction.

V87 recognizes those layouts, supplies held-descriptor data size/allocation,
and omits unavailable Finder info, ACL, GUID and resource-fork metadata with
clear RETURNED_ATTRS bits. PACK_INVAL retains zero invalid slots. Unknown bits,
unavailable non-RETURNED requests and identity failures retain errors. A larger
record buffer covers the new fixed reservations with maximum FULLPATH/NAME.
The existing Darling syscall488 slot is NULL; one checked dyld binding routes
it to Linux renameat2, mapping SWAP to EXCHANGE and EXCL to NOREPLACE. Cross-
filesystem exchange returns actual EXDEV, and unsupported flags remain errors.

One setup attempt stops before the probe because the fresh prefix has no
private/var/tmp. The sole actual probe launch then exits0 in27.413584s from
private/var: 312-byte record, returned masks0x82039e0d/0/0/0x601/0x50,
fileid/linkid178460767, size13/allocation4096, real timestamps/permissions/FSID.
Swap0 exchanges178460767 and178460768, with both probe files removed. Thirty-one
focused tests pass, including production-probe compilation, real EXDEV and
maximum-path/invalid-slot/copyout controls. Final full discovery passes2281 tests/40 expected skips, zero failures/errors
(2637.538s); all implementation/probe/controller sources remain unchanged.

Frozen `.cache/large/native-store-replace-v87/snapshot-r2/snapshot.json` SHA256
`d4d19675f25b19f20a05c45e7ecd652ccac557cbd3de6a19c3a169c499658366`
contains371 read-only payloads, install/rollback archives and build/component
receipts. Only host libsystem_kernel and the paired top adapters change over
v86; server, base adapters, bridge and RPC table stay fixed. Current owned
prefix `/mnt/DATA/xsim-linux-cache/nsr87p`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-store-replace-v87-overlay`, server8635 live.
Previous ncb86p is preserved/stopped. No other owner, metrics or Apple files are
changed; all four acceptance checks remain open. Evidence:
`.cache/evidence/native-store-replace-getattrlist-20261103-r6/report.md`.

## LaunchServices catalog bulk component, 2026-11-03

The exact original catalog scanner request now returns all real runtime entries
in a component probe: CoreServices39/39 and Applications245/245, zero per-entry
errors and actual EOF. Names, types, child counts, inode IDs, modes and mtime
match an independent host listing of the read-only APFS mount. IDs and times
come from supplemental fstatat; the scanner does not request them in bulk.
The shared2250-test discovery finds only two obsolete checks requiring today's
source to equal R54. Both now check the sealed historical source while the
behavioral fixture still compiles today's producer; both reruns pass, as do all
seven historical build checks. The report retains the failing discovery and
corrected qualification separately; no full-discovery rerun is claimed.

Decompilation follows CoreServices0x50f37/0x51153/0x51582 into
InstalledContentLibrary's scanner0x1f804 and traversal0x37ea. Its exact tuple is
bitmapcount5/common0xa0000009/volume0/directory6/file0/fork0/options0/capacity16384.
The call0x3fb4 aborts the directory on syscall error; there is no readdir
fallback. The producer's earlier exact-tuple guard returned45 before opening
or reading the directory. The R54 mixed FULLPATH repair is a separate nonbulk
path and did not cover it. The public bulk bridge already forwards the request.

V86 adds this tuple alongside the existing Foundation tuple. Actual getdents,
held descriptor statx and independent child-directory reads supply metadata;
failed entries retain NAME/ERROR, and unavailable fields keep clear validity
bits. Existing mount/identity/cookie/copyout refusals remain. Baseline object
reproduction, paired links and45 focused checks pass. One component attempt
exits0 in35.791449s; no original lsd or SpringBoard replay occurs. Rule9 leaves
the original Blocker and its evidence unchanged; this is a component result.

Frozen `.cache/large/native-catalog-bulk-v86/snapshot/snapshot.json` SHA256
`bbbbf3c254f1434ad6d8a83c8820df76eb3e1c4139a7ae25304a61d6521c305c`
contains244 verified read-only payloads, installation/rollback receipts and the
measured component result. Only the paired top-level adapters change over v85;
the server, base adapters and RPC table do not change. Current owned prefix:
`/mnt/DATA/xsim-linux-cache/ncb86p`; overlay:
`/mnt/DATA/xsim-linux-cache/ios26-catalog-bulk-v86-overlay`. Previous v85 paths
are preserved and stopped. No other owner is installed or operated. No metrics
or acceptance change. Evidence:
`.cache/evidence/native-catalog-getattrlistbulk-20261103-r5/report.md`.

## LaunchServices store COPY memory-entry component, 2026-11-03

Outcome (a), with the mapping premise corrected by decompilation: the dead
descriptor in display's 652-byte reply is large XPC DATA, not xpc_shmem.
CoreServicesStore copies the store into anonymous vm_allocate memory, wraps it
in dispatch_data, and libdispatch asks for MAP_MEM_VM_COPY|VM_PROT_IS_MASK|RW
(0x200043). Libxpc explicitly substitutes MACH_PORT_DEAD when that returns NULL
and emits MOVE_SEND17. Xpc_shmem would instead emit COPY_SEND19. Exact image
hashes, function offsets and read-only XNU citations are in the report.

Baseline component: make-entry46/nameNULL, send0, receivedDEAD/17, map46.
V85 adds actual task-byte snapshots and independent consumer mappings for COPY;
it does not replace the source mapping or change private-file SHARE's truthful46.
The final two-process run measures make-entry0/sender0xc03, received0x1203/17,
map0 twice with correct bytes and isolated writes. Original libdispatch returns
a valid port; original libxpc sends and decodes the complete1MiB DATA object.
The final replay also verifies shared copy=FALSE mappings, stable older private
maps and a later private copy, following XNU vm_map.c:4451–4508.
An ordinary unallocated MOVE_SEND name returns MACH_SEND_INVALID_RIGHT0x1000000a;
the server did not turn that name into DEAD. One baseline and three replays,
every attempt retained; no original daemon replay and no Blocker change.

Frozen `.cache/large/native-memory-entry-file-v85/snapshot-r2/snapshot.json` SHA256
`784fbf91daa273d9ce76c1f6116ce57243d95c30bc4ebaf345d5d916c2433aba` verifies
all12 installation roles, source/build receipts, executable-mode install and
rollback tars, protocol equality and read-only payloads. Only darlingserver
(`ff664c6d`) and host/Simulator base adapters (`afd5eeb2`/`6a5cbe94`) change.
The original VM adapter object reproduces exactly; its re-linked baseline
differs only in the link UUID. No numbered RPC changes. Nothing is installed
into another owner's container or prefix.

Current owned prefix: `/mnt/DATA/xsim-linux-cache/nme85r2p`; overlay:
`/mnt/DATA/xsim-linux-cache/ios26-memory-entry-copy-v85-r2-overlay`; server6426 is
live. All12 installed hashes match the seal; prior prefix/overlay are preserved.
Full discovery passes2241 tests/40 expected skips with zero failures/errors.
Five focused tests, real Linux snapshot/isolation/lifetime controls, shared-entry
protection/rollback/lifetime,500 concurrent replacements and maximum-RW controls
pass. A stale regression fixture's errno assertion is moved before diagnostic
I/O; the original failure and corrected pass are both retained. Full-suite and
staged-hook results are recorded in the report. No metrics or acceptance change.

Next is display's independent receiving and original libdispatch make-entry,
DATA descriptor, client map and store-completion capture. A component pass does
not clear original SpringBoard's4097. Evidence:
`.cache/evidence/native-memory-entry-store-reply-20261103-r4/report.md`.

## Sandbox self file-read component, 2026-11-02

The bounded `file-read-data` audit-token self query now returns zero only for
recorded NONE tasks, internal path filter1/flags3/control0x40000003. Paths are
nonempty and NUL-terminated within4096bytes. UNKNOWN/foreign-token/unaligned
output controls return45; unsupported operations/shapes and profile installation
remain78. Errors preserve the output. Real file access remains separate.

Retained six-job server logs establish original lsd5793/Darwin83/version93 as
NONE: launchd_sim prepares/binds the cookie, lsd claims0/value1, and a later
Sandbox query succeeds0/value1. A transient pre-registration bind-3 is followed
by successful bind and claim. Exec retains the state; no delegation repair is
needed. Exact offsets and authenticated lifetime/source pins are in the report.

Patch `native/patches/darlingserver-sandbox-file-read-v84.patch` changes only the
operation dispatch in the current71be144d server lineage, preserving later
filesystem, credential and other fixes. The v83 CMake builder is reused with
the frozen current source/wrapper, and the numbered RPC table is identical.
Six focused tests include18 controls compiled from the actual patched handler.
Final repository discovery passes2176tests with zero failures/errors and39
expected host-context/capability skips (2212.021s).
One xsim-native original-library probe exits0 in41.849s: parent31checks and
fork/exec child5checks have zero failures; raw UNKNOWN self45/cookie0 also pass.
All12 installed roles match, with only the server changed to447592a3.

Frozen `.cache/large/native-sandbox-file-read-v84/snapshot-r2/snapshot.json`
has SHA256 `1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734`.
All26payloads and the manifest are read-only. Installation/rollback tars,
installation-receipt.json, handoff.json, sources and build provenance are sealed.
The initial seal is preserved: its tar executable mode was corrected in the
new seal, whose measured server/probe hashes are identical. Bootstrap performs
its own guarded receiving and original lsd replay; kernel installs nowhere else.

The v84 owned prefix was `/mnt/DATA/xsim-linux-cache/nsfr84p`, reusing unchanged
`/mnt/DATA/xsim-linux-cache/ios26-stat-family-device-v1-overlay`; server1855 was
live. The prior stat-family prefix remains preserved with its stopped server.
The Status block stays unchanged because no original process was replayed here.
No metrics or Simulator acceptance changes. Commands, hashes, all preparation
failures, probe outputs and validation:
`.cache/evidence/native-sandbox-file-read-20261102-r3/report.md`.

## Coherent current-directory stat family, 2026-11-02

The canonical stat/lstat/fstatat bridge now uses the same descriptor-backed
producer as fstat. One authored probe in the exact cfprefsd cwd returns the
expected path through Apple's fast branch, with device3/3 and identical inode.
It takes9.695ms and279 scoped syscalls, so the requested tens-of-syscalls target
is not met; per-byte safe path reads explain most calls. No original handler
was replayed, so the original-process Status block is retained.

Frozen `.cache/large/native-stat-family-device-v1/snapshot/snapshot.json` has
SHA256 `66527e47a87c62b2dd9e9225daa41e5db7330862d6fb072a135c413aa220d9af`.
Its installation-receipt.json carries mappings and provider hashes for bootstrap's
independent guarded receiving. Only xsim-native installs it, in new prefix
`/mnt/DATA/xsim-linux-cache/native-stat-family-device-v1-prefix` and overlay
`/mnt/DATA/xsim-linux-cache/ios26-stat-family-device-v1-overlay`; the old accepted
prefix/overlay remain preserved. Candidate server509 is live. The complete
R54-based candidate changes the installed provider set; no Apple files change.
See `.cache/evidence/native-kernel-stat-family-device-20261102-r2/report.md` for
commands, pins, syscall breakdown, qualification and the remaining limit.

## Current-directory device comparison, 2026-11-02

Original user-cfprefsd's retained getcwd stack compares saved device 3 with
raw entry device 85 at libc 0x2662f. Two snapshots 48.491 s apart authenticate
the same output pointer and comparison but different cache-directory entries;
the walk advances, so an infinite retry is not claimed. The frozen receiving
shim overrides fstat with registry IDs while its path stat family still reaches
Darling's raw converter. The saved CFURL buffer identifies the external
bootstrap device-data cwd. Credentials 0/2 supply uid/gid, not device or inode.

Decompiled CoreFoundation and both libc cwd functions precede the single
measured authored probe. On the unchanged native accepted provider, the same
cwd returns in 3.026 ms: raw data device 85/inode172528386, consistent F_GETPATH
verification, one fstat and one fstatat64, four credential RPCs. A pre-main
dyld EACCES refusal and a pre-main loader timeout are preserved separately;
the user explicitly defines the limit by launches executing getcwd. Only
xsim-native's read-only APFS exposure and dead server markers are repaired.
The owned accepted server remains live; no other owner's domain changes.

The proposed 21-line bridge diff routes stat/lstat/fstatat through the same
existing identity producer as fstat. It compiles offline; it is neither
installed nor frozen for receiving. No Apple file, PORTING gate, metrics or
GUI acceptance changes. Report, decompiles, raw comparison offsets, commands,
provider/image hashes, probe output and validation are under the Status evidence.

Previous Status retained from the superseded October 24 handoff:

Blocker: Original SpringBoard waits in FrontBoard's SQLite repository dispatch path before system-application record lookup, with the worker and queue owner still unmeasured.
Evidence: .cache/evidence/bootstrap-springboard-system-record-20261024-r33/report.md
Next: Bootstrap should qualify its all-thread readiness capture and measure the actual worker, queue owner and pending operation in its next owned original SpringBoard window while held mechanisms stay stopped.

## Status reconciliation, 2026-10-24

The former task-name sandbox denial is superseded by
`.cache/evidence/bootstrap-task-name-v61-r1/measured-summary.json`.
Original runningboardd's precheck returns allowed byte 01 and low AL 1.
Its actual task-name query returns 0 and right 31499; TASK_AUDIT_TOKEN returns
PID 91/version 138 matching the check-in. The task-name and audit objects,
addProcess result and forwarded lifecycle result are nonnil. This passage
was already counted on 2026-10-21 and adds no clear here.

That run's later libdispatch ownership-wait EACCES trap does not restore the
old task-name failure. Current r33 authenticates a different original
SpringBoard wait in FrontBoard's SQLite repository before the selected
FBSApplicationLibrary producer sites. Its worker/queue owner, pending operation
and returned system-application record remain unmeasured. No kernel cause is
assigned from the wait alone. All identity, signing, validity and filter stops
remain binding. No PORTING gate, metric, historical count or GUI acceptance
check changes. The previous Status and its evidence remain in the history below.

Former Status:

Blocker: Original runningboardd's taskNameForPID denies SpringBoard at its cached mach-task-name sandbox precheck, leaving the process lookup nil.
Evidence: .cache/evidence/bootstrap-lifecycle-v60-r1/measured-summary.json
Next: Bootstrap is adopting the frozen auxiliary task-name policy snapshot native-task-name-policy-v61-provider-r1 and will replay the original selected lifecycle to measure the actual task-name right and audit result.

## Earlier Status superseded

The previous Status named `processForAuditToken:` returning nil for
SpringBoard's received audit token, with evidence
`.cache/evidence/native-bootstrap-context-boundary-v54-r1/summary.json`.
Bootstrap commit `1f9aa35` narrowed that nil result to the original
runningboardd's cached `mach-task-name` sandbox precheck denial, as recorded
in `docs/metrics/blocker-ledger.md`. This is a documentation synchronization;
no new run backs it.

## Original libxpc properties query comparison

One self-targeted native control mirrors AppServerSupport's dictionary with
signed integer `pid` and private `_xpc_service_routine(712, request, &reply)`.
The C spelling and three-argument ABI match the original caller and exported
Apple libxpc symbol. This uses normal APIs in our probe, without a bootstrap
override, serializer change, inferior call or Apple file edit.

Actual self, task audit and proc_pidinfo agree on PID494/version696; the live
Linux task7182/start3630897 has NSpid494, revalidated after the mapped-image
snapshot. Its original libxpc backing matches SHA `e039e79b` and inode759038.
The resolved routine address matches original VM3414. Task bootstrap4 returns
4867 while the original global bootstrap is zero. The single routine call
returns signed status141 with errno0 and a null reply. No reply dictionary or
attributes are available to inspect. The acquired bootstrap right releases
with zero; the probe exits naturally with1 after35.302s.

Pinned accepted host-launchd sources expose legacy event/process dictionary
dispatch, rather than a numeric712 properties handler. Their required operation
keys are absent from this exact request, and the original modern Mach message
ID lies outside the native MIG dispatch ranges. No mutative alias is found.
These source observations establish the bounded query's scope, not actual
packet delivery. Original libxpc also has an early status141 return path;
the taken branch and whether any request reaches host launchd remain unmeasured.

This UID0 native comparison does not establish the original nested launchd_sim
context or a failure in RunningBoard's actual properties query. No provider,
backend, Blocker, gate, metric or Simulator acceptance changes. Compilation and
linking pass with warnings treated as errors. All ten installed hashes and the
same server359/start1376860 remain intact; no live diagnostic/debugger survives,
and26 existing zombies remain explicit. Evidence is
`.cache/evidence/native-apple-xpc-properties-v54-r1/probe-result.json`.

## Offline host PID-ceiling candidate

A Darling host-launchd candidate is built offline with the original fixed
PID100000 ceiling guarded by `#ifndef DARLING`. The Darling build continues
through real proc_pidinfo, blank-command, credential and process validation;
the zero-PID rejection remains. Darwin builds retain their original ceiling.
No Apple runtime file, XNU source, accepted provider or live manager changes.

The existing builder still archives exact pinned commit `e947f0d5`, checks its
original core SHA, and keeps importance-watch support disabled. All503 accepted
build inputs and dependency archives match before building. The offline build
uses cached pinned dependencies with network access disabled and exits zero.
Candidate SHA is `7cddfb06`; its exact core delta adds only the conditional.
Full-source preprocessing in both modes and accepted/candidate symbol
disassembly confirm the intended guard boundary and retained validation.
All229 repository tests pass without skips. Existing linker minimum-version
and Python ResourceWarning output remains in the raw records.

This is preparation only. The candidate is not installed and genuine high-PID
end-to-end correction remains unproved. Server startup creates CLONE_NEWPID;
a fresh server or prefix resets that namespace even in the same container.
A low-PID restart recovery or future fresh-prefix functional check must not be
reported as high-PID qualification. No supported in-place root reexec or ready
isolated candidate context was established, and no namespace feature is added.

Evidence is
`.cache/evidence/native-host-launchd-pid-ceiling-v55-offline-r1/summary.json`.
The accepted native server359/start1376860, all ten installed hashes and all716
frozen provider payloads remain unchanged; no live diagnostic remains and26
zombies stay explicit. No Blocker, gate, metric or Simulator acceptance advances
from this offline candidate.

## Public cleanup context and caller identity comparison

The current original RunningBoard result is separately accepted in
`.cache/evidence/bootstrap-v54-process-result-r1/independent-result-review.md`.
Its nonnull receiver and opaque argument reach the actual processForAuditToken:
selector, which returns nil before cancellation. This comparison does not
identify that method's underlying cause or advance a Simulator acceptance check.

Bootstrap's normal helper-removal commands separately report actual caller
PIDs102424,102428,102432 with per-user context MIG418 result1105. Their caller
audit tokens and the serving manager's job translation remain uncaptured.
1105 is named BOOTSTRAP_NO_MEMORY, but the host launchd per-user-context and
parent handlers also return it immediately for a NULL job. Host launchd's
anonymous-job constructor rejects new caller PIDs at100000 before querying
libproc. The accepted host-launchd binary independently contains that exact
comparison at VM10001ec93. These are a specific source-consistent cleanup
hypothesis, without a captured server branch or allocation-failure claim.
The observed original SpringBoard audit PID91012 is below this threshold;
the cleanup and original RunningBoard results remain distinct.

The bsexec cleanup attempt's bootstrap_parent1105 and disconnected launch
socket are retained separately. Its final ENOTTY does not prove an ioctl or
terminal dependency. launchctl's fwexec returns-1 for a nonzero child exit
without setting errno, and bsexec then prints the current errno; isatty ran
earlier. Root bootstrap setup can log the parent error before command dispatch,
so the combined stderr also does not prove bsexec never entered its body.
Exact source lines and accepted-binary disassembly are in source-boundary.md
under the evidence directory above. Read-only XNU
`bsd/sys/proc_internal.h:745-753` supplies Darwin's PID_MAX99999;
`bsd/sys/proc_info.h:85-99,760-761` defines short proc info and flavor13.

The unchanged native prefix/provider `2ef48088` passes the existing64-query
MIG418 reference-count control and read-only launchctl list. A new public
caller probe exits zero in1.245 seconds. Actual getpid486 matches self audit PID486/version682 and live NSpid6812/486 at
Linux start3052364. proc_pidinfo(self,13) returns64 bytes with PID486; actual
task bootstrap4, MIG418 and bootstrap_parent succeed. The per-user manager
query reports PID489/UID0 without an independent task audit query. All three
acquired bootstrap/context/parent references release successfully. The probe
sets no task bootstrap, mutates no job and manipulates no PID. Low-PID success
in this native namespace does not reproduce the affected high-PID failure.

The receiving bootstrap owner runs this frozen public diagnostic exactly once
in its unchanged affected prefix. Its actual self/audit PID102541/version1409
and64-byte short proc info agree; acquired task bootstrap4 succeeds. Genuine
MIG418 and bootstrap_parent each return1105 with errno0 and zero output rights.
The diagnostic exits1 as intended for failed required queries, and all acquired
references release successfully. Manager queries are skipped because context
is zero. This strengthens the measured high-PID context-error correlation,
without capturing the serving launchd branch or the original nil cause.
Receiving evidence is
`.cache/evidence/bootstrap-v54-context-identity-r1/caller-public-context.json`.

The probe compiles with -Wall -Wextra -Werror. Its exact source, helper/header,
build commands, executable and measured evidence are frozen read-only at
`.cache/large/native-bootstrap-context-identity-v54-diagnostic-r1/snapshot.json`,
manifest `86d52efd`. This is a diagnostic handoff, not a provider change.
The receiving owner can capture actual self PID/audit/context without a
new debugger observer. The normal public lookup can activate an existing
per-user manager on demand; it submits or removes no job.

Final read-only checks match all ten installed production hashes and all716
accepted frozen payloads. The same server359/start1376860 is untraced. No live
diagnostic or extra manager remains;26 zombies are recorded explicitly. No
production change, other-owner operation, metric, GUI or original acceptance
is claimed. Bootstrap's incomplete helper cleanup remains a real failure.

## Original Apple anonymous XPC transport comparison

Two new diagnostic peers use the original iOS 26.5 Apple libxpc anonymous
listener, endpoint, connection and dictionary APIs. The accepted native prefix,
overlay, server359/start1376860 and frozen provider `2ef48088` stay unchanged.
Discovery alone uses actual Mach rights and unique legacy bootstrap names in
the listener's actual task bootstrap context. No Apple file, private object or
serializer mode is changed.

The final listener exits zero in 80.805 seconds and the client exits zero in
48.580 seconds. The listener actually receives two nonce-bearing dictionaries
from the client, and the client validates two replies including their done
values. All eight message audit words match independently queried live task
tokens in both directions. Printed connection audit comparisons also match.
Actual Darwin listener447/version628 maps to Linux5386/start2368951; client458/
version643 maps to Linux6035/start2372179, matching live NSpid records. Each
peer's mapped original libxpc backing inode, complete SHA-256 and live header
bytes are verified, with library paths also reported by the original APIs.

The discovery registrar imports the exact listener task bootstrap right using
public task APIs. A real 56-byte complex Mach message transfers the copied
endpoint send right, using COPY_SEND19 on send and PORT_SEND17 on receipt.
Its received audit token and nonce match the actual listener task. Only the
registrar's own IPC-space names are compared for equality. Source semantics
are read-only XNU `osfmk/ipc/ipc_object.c:483-503`,
`osfmk/ipc/ipc_kmsg.c:2233-2255,3793-3796` and
`osfmk/mach/message.h:971`.

The whole fixture remains a failure. Registrar exit93 preserves handoff-name
unregister1103 and a still-present lookup before inbox destruction. Endpoint
name unregister returns zero and its next lookup returns1102; endpoint right
release, inbox destruction and bootstrap reference release return zero.
Separate read-only checks after inbox death find both exact names absent via
public, raw legacy and acquired task-bootstrap lookups, all1102/0. Those
existing service-existence probes exit3 as expected for missing names. This
does not replace the registrar's earlier failed cleanup result.

Four earlier attempts remain in separate evidence directories. The initial
registered-array route fails before any client starts; its diagnostic split
records copied send4867 followed by actual public mach_ports_register error
0x1000000f/MACH_SEND_INVALID_TYPE. The public argument ABI and send-right
ownership match XNU `osfmk/mach/task.defs:136-139`,
`osfmk/mach/std_types.defs:101-102` and `osfmk/kern/ipc_tt.c:2168-2178`.
No backend fix is inferred. A later discovery attempt returns4 before
transfer; its registrar needs exact PID/start cleanup, with both exact stale
names subsequently unregistered and missing1102. The following attempt
measures a zero original bootstrap global and acquires a valid actual task
bootstrap right, but cannot see
the registrar's per-user name, returning1102. Its names and rights cleanly
close. The final attempt uses the actual listener context throughout.

This is a native UID0 anonymous endpoint transport result. It does not test
modern named discovery or the original nested launchd_sim user1000 namespace.
Original SpringBoard's successful modern lookup and subsequent send are
separately accepted in
`.cache/evidence/bootstrap-v54-modern-bootstrap-r1/independent-result-review.md`;
original runningboardd receipt remains unproved. No original handshake, frame,
GUI, acceptance check, metric or existing gate advances from this comparison.

All builds use -Werror. The fresh shared repository suite passes219 tests
without skips; its six recorded Python/test source hashes still match. Final
read-only checks match all716 frozen provider files and all ten installed
production hashes. The same untraced server remains, no live diagnostic or
debugger remains, and26 zombies are recorded explicitly, including the stopped
third-attempt registrar. Full commands, source/binary hashes, attempts, audit
records and cleanup limits are under the evidence directory above.

## Unchanged-provider audit and namespace comparison

Original SpringBoard's Sandbox query is now independently proved successful
on the receiving v54 provider. The current original result instead creates
`com.apple.runningboard`, receives genuine XPC_ERROR_CONNECTION_INTERRUPTED
on another worker and returns NULL from the RunningBoard handshake in 57
cycles. Actual modern service registration, lookup and request receipt remain
unproved. A configured MachServices plist and live runningboardd do not
establish them. Original evidence is
`.cache/evidence/bootstrap-v54-rbs-connection-r1/independent-result-review.md`.

This kernel dispatch reuses the accepted `native-sandbox-v54-r1-prefix`,
`ios26-sandbox-v54-r1-overlay` and frozen provider `2ef48088`. No provider,
production source, probe source or other owner's live domain changes. The
existing platform-7 identity control exits zero in 46.800 seconds: actual PID
381 matches its audit token, version518 is stable, actual fork creates PID384
with version519, exec retains PID384 with version520 and waitpid reaps it.

The existing legacy-bootstrap probe passes actual registration and public/raw
lookup of its real port, 64 repeated lookups with unchanged reference counts,
missing-name1102, malformed-name4 and 64 actual per-user context acquisitions.
Those are Darling's legacy MIG404/418 operations, not the original modern
named-XPC protocol. The original libxpc lookup/check-in paths construct XPC
dictionaries and extract actual returned send/receive rights; the existing
IOSurface host bridge explicitly substitutes a legacy endpoint/host-wire route.
That historical success cannot stand in for the RunningBoard operation.

The unchanged cross-task Mach audit probe receives a real platform-7 request
and returns a validated real reply. Actual Darwin listener394 maps to Linux
1974/start2059701 and sender398 to Linux1997/start2059739, matching live NSpid.
Supplied, independently queried and received audit tokens agree on sender
PID398/version549; the client exits zero in 24.111 seconds. Public and audit
UIDs are zero in this native root-owned context, unlike the original job's
user1000 context. Numeric names in different IPC spaces are not compared as
global port identities.

The listener fixture is not a full pass. Its final mach_ports_register restore
returns0x1000000f/MACH_SEND_INVALID_TYPE, inbox destruction returns zero and the
listener exits14. The same historical cleanup failure remains preserved and
is not attributed to RunningBoard. No speculative kernel fix follows.

Read-only XNU `osfmk/kern/task.c:5788-5801` returns the actual task audit token;
`osfmk/ipc/ipc_kmsg.c:539-548` copies sender security/audit tokens into the
trailer. `osfmk/kern/ipc_tt.c:285-286` inherits the actual parent bootstrap right,
with task special-port get/set at1850-1851 and2125-2127. Full source pointers,
original-image hash and measured identity comparison are in `source-boundary.md`
under the evidence directory above.

Final verification matches all716 frozen payloads/read-only modes and all ten
installed production hashes. The same server359/start1376860/SHA3d1582ff
survives with TracerPid zero; no live diagnostic or debugger survives. Normal
server/launchd services remain, and historical zombies are listed separately.
No broad regressions or repository suite repeat is needed for these unchanged
sources and documentation-only result. No original handshake, frame, GUI or
Simulator acceptance is established, and no gate or metric advances.

## Measured Sandbox queries for actual unconfined tasks

The original-process boundary is independently accepted in
`.cache/evidence/bootstrap-rbs-sandbox-check-v53-20261020-r1/`.
Original SpringBoard's self mach-lookup request reaches syscall 381 with the
unchanged Sandbox/call2 header and returns raw -78, then public -1/errno 78;
RunningBoard closes that connection. The old provider has no slot 381 backend.
A measured unchanged-provider platform-7 control confirms truthful unsupported
results before this implementation. Initial owned-container/APFS restoration
failures remain preserved and are not counted as passing controls.

The new backend records actual no-profile state. Only the startup child that
this server creates consumes its retained pidfd/start-time seed. Actual forks
carry explicit authenticated parent delegation through one-shot lifetime and
exec-generation-bound cookies. UNKNOWN imports never become unconfined from
a missing parent, a name or current parent relationship alone. Checked exact
self NULL/mach-lookup queries return zero only for this real state; profile
installation, unknown policy/operation, cross-process and UNKNOWN requests
remain truthful errors. No Mach service-existence shortcut supplies the result.
[The contract](sandbox-none-backend.md) states the supported ABI and limits.

Frozen `.cache/large/native-sandbox-provider-v54-accepted-r1/snapshot.json`,
SHA-256 `2ef48088c042a169450ce9e0dd200f49d5054dd51bc5145f32762280666b3385`,
contains 716 verified read-only payloads. Only darlingserver, host
libsystem_kernel and the host/simulator libxsim_kernel adapters change from
accepted v53. All ten installed production hashes match. The kernel owner
uses `native-sandbox-v54-r1-prefix` and `ios26-sandbox-v54-r1-overlay` in
`xsim-native`; the prior prefix and frozen provider remain available for
rollback. No other owner's live prefix or provider changes in this dispatch.

Genuine original platform-7 Sandbox/libc controls cover self/NULL queries,
failed profile requests with unchanged state/output, raw UNKNOWN self using
its actual syscall PID, live foreign PID refusal, real public fork and exec,
16 concurrent real public forks and checked socket-descriptor closure.
Actual public posix_spawn children using both ordinary and role/apptype
backends query self/NULL zero and reap normally. Real delegation, replay,
expiry and 36 abandoned bound-child cleanup controls pass. The exec stale
cookie overlaps expiry; the orphan cookie was never bound. These negatives
prove rejection/no accidental promotion, while reviewed source establishes
lifecycle retirement rules rather than an isolated runtime retirement claim.

All eighteen functional regressions pass on the same server. Fifteen pass
their default bounds; three original timeouts remain preserved. Separate
uninstrumented wider-bound runs complete with all required markers and exit
zero: spawn 201.193 seconds within 300, bootargs 49.181 within 150 and ulock
45.042 within 150. Default timing is not accepted. Two diagnostic spawn runs
also complete normally in 209.453 and 228.214 seconds. A qualified bounded
observer captures the main's pipe read and the child's initial PC in the
unchanged signature-verifier SHA loop; that one PC does not establish the
cause of all timing increases. Both pre-attach guard refusals and the
unknown outer status from the first aborted recorder remain explicit.
The shared image guard now rejects an unavailable mount alias and requires
full identity/hash/live-byte validation of any fallback; focused fixtures pass.

The final repository suite passes 214 tests without skips in 76.402 seconds.
BANK ownership returns to 111 created/111 released/zero live, anonymous VM
passes actual fork and 140 lifecycles, foreign-servicer IPC cleans up, and
unchanged original truncate grows 19 bytes to 4097 with exit zero. After fresh
frozen verification and installed-hash checks, the final uninstrumented
platform-7 core control exits zero in 61.133 seconds. Server Linux 359,
start time 1376860, SHA `3d1582ff`, survives with TracerPid zero before and after.
Post-run hashes still match all ten providers; no live probe or debugger
survivors remain. The inventory lists historical zombies separately and
preserves the normal server/launchd baseline.
Independent source, component, diagnostic and frozen reviews are preserved.

Read-only XNU `bsd/kern/syscalls.master:563` declares syscall 381;
`security/mac_base.c:1564-1617` dispatches registered policy hooks and returns
ENOPOLICY when absent, and `security/mac_policy.h:1864-1895` assigns copying
and access semantics to the policy. The new NONE result follows documented
Sandbox restriction semantics plus actual server-owned state, not that
missing-policy error. Primary references and the explicit inference are
frozen with the component.

Original SpringBoard has not run on these changed bytes. This is a component
handoff for independent receiving-owner replay. No Simulator boot, frame,
application rendering, GUI or pointer-input acceptance is claimed; all four
Simulator checks remain false.

## Resumed foreign-servicer component accepted handoff

The user's renewed request authorizes resumption after the historical filter
checkpoint. No cybersecurity filter rejection occurs in this kernel dispatch.
No production source or installed provider bytes change. All ten installed
hashes match candidate `0c5024f2`, and the owned server remains Linux
13375/starttime 3436794 with ELF SHA `34c9fad6` and TracerPid 0. The existing
`native-sync-ipc-v53-r1-prefix` and `ios26-sync-ipc-v53-r1-overlay` are reused
with explicit DPREFIX. No other owner's container or prefix changes.

The failed freeze copied the accepted base's directory mode 0555 with
`shutil.copytree`. Its script changed file modes but left copied directories
read-only, so adding the new v53 source failed. The repaired command stages a
new directory with writable copied directories and files, then clears all
write bits after writing and hashing the complete payload. It never changes
the base, candidate or historical partial accepted-r1 snapshot. Exact repaired
script and command are in the evidence directory above.

Frozen `.cache/large/native-sync-ipc-provider-v53-accepted-r2/snapshot.json`,
SHA-256 `9e8518118da0ef06c55b5be6c221922737d25d57cdd000009c5bc0e22f1975ec`,
passes the snapshot verifier with 505 payloads. Every payload and manifest is
mode 0444; all directories are mode 0555. Production hashes match the measured
candidate exactly. Relative to accepted v51, only darlingserver and the host
and simulator libxsim_kernel adapters change. The frozen package preserves
both the original completed controls and the resumed validation evidence.
Historical accepted-r1 remains unaccepted and must not be installed.

The pre-stop evidence remains the complete 18 focused controls, all 18
regression gates on the same server, BANK 111/111/0, two OOL descriptors with
24,576 bytes, repeated wake controls and unchanged original truncate growing
19 to 4097 bytes with exit 0. No fresh regression rerun is needed because the
production bytes and server identity are unchanged. The resumed repository
suite runs 195 tests in 30.017 seconds and exits 0 with one existing skip.
Its exact ResourceWarning output is retained. The historical final suite had
no skips; the new result does not replace that historical record.

Fresh host and genuine platform-7 public foreign-servicer attachment controls
pass. The platform-7 control exits 0 in 20.127 seconds, observes caller Mach
6147 and actual target Mach 10243, attaches the real target inheritor Linux
thread 798 and receives the actual reply. Public queues are absent and backend
loop/note/bound counts return to zero. A final uninstrumented platform-7
control exits 0 in 20.398 seconds after accepted-snapshot and installed-hash
verification, followed by the same server identity check. Its exact output is
in the summary above.

The existing XNU contract remains read-only reference revision
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, tag `xnu-12377.1.9`.
`bsd/kern/kern_event.c:2048-2054` chooses the owner or actual bound worker as
turnstile inheritor; `osfmk/ipc/ipc_pset.c:611-665` validates the real right and
attaches its actual linkage. Required Linux priority promotion still returns
unsupported error 45. The death-race controls cover 16 attachments and zero
refusals each, plus separate dead-target rejection. They do not establish both
race outcomes or the allocation-window interleaving.

This is a component handoff. Original backboardd has not run on these changed
providers in this kernel dispatch; the observed original blocker above stays
unchanged. No frame, Simulator boot, service-lifecycle acceptance or GUI is
claimed, and all four full acceptance checks remain false. Worker OpenAI
gpt-6.1-sol, with complete attribution recorded in the frozen manifest.

## Foreign-servicer component checkpoint at filter stop

The kernel subagent ended with a cybersecurity filter rejection. The parent
coordinator applied the user's commit-and-stop instruction. No retry,
rephrasing, model fallback, build, test, probe, provider freeze, installation
or original replay follows this stop. Only existing evidence inspection,
documentation and the local checkpoint commit follow. Existing artifacts and
the last recorded owned server state remain preserved; this bookkeeping makes
no container changes.

Bootstrap's accepted original capture `8b372c6c` identifies the actual failure:
backboardd's supported synchronous IPC request has owner 0, active 1 and
scheduler priority 0, but bound servicer 76803 differs from the caller's actual
Mach thread 76299. The original request returns 45 and the same worker traps
in libdispatch. That remains the original-process boundary. The changed
candidate has not run original backboardd or SpringBoard. Bootstrap still uses
accepted kernel `108bb9e4` and display addon `300c98f1`; all four Simulator
acceptance checks remain false.

Before the stop, the reviewed candidate retains an authenticated same-task
bound servicer, checks its lifetime and actual donor/target policy, attaches a
real special-reply port to its workloop turnstile, and retains truthful
unsupported priority errors. The client forwards its actual bound servicer.
The independent source review covers reference balance, revalidation and death
cleanup. The read-only XNU reference chooses an owner or bound thread at
`bsd/kern/kern_event.c:2048-2054` and attaches synchronous IPC at
`osfmk/ipc/ipc_pset.c:611-665`. The server and client builds exit 0. Prepared
sources match the reviewed copies; the server binary SHA is `34c9fad6`.

Existing completed focused evidence records nine host and nine genuine
platform-7 controls passing, including actual foreign target identity,
linkage, reply, caller exit, target death, rebind, fork-empty state and final
zero backend state. Missing, non-thread, foreign-task and dead targets return
45 without linkage mutation. Required Linux priority promotion returns 45.
Each 16-iteration death race observes 16 attachments and zero refusals. These
are completion-side cleanup observations plus separate dead-target rejection;
they do not establish both race outcomes or an allocation-window interleaving.
The final probe source SHA is
`823750e3c5aedeba224b23b6dc45a4cb31db7da8526cc89adc502dc36b29ccd8`.
The public probe now requires queue absence and zero backend state rather than
merely printing a cleanup marker. The initial failed cross-task probe and
earlier control attempts remain preserved.

All 18 required regression gates pass on recorded server 13375, totaling
402.633 seconds. The first host wrapper is stopped with exit -15 because its
outer bound is too short for the full batch. Its first three completed gate
records are preserved byte-for-byte; the remaining 15 continue on the same
provider and server. `regression-wrapper-correction.json`, the interrupted
command and the successful continuation retain that history. The latest full
suite runs 195 tests without skips and exits 0 in 30.000 seconds. No tests run
after the filter stop.

Other pre-existing completed records show BANK 111 values created, 111 released
and zero live; two OOL descriptors preserving 24,576 bytes; both repeated-wake
controls passing; and unchanged original truncate exiting 0 in 19.666 seconds
with the output file growing from 19 to 4097 bytes. Its original SHA is
`207563e70d76fe8ffc70265c61f0ce9e400888df4e0c6cbff945552cbd446f54`.
The final uninstrumented platform-7 foreign attachment control exits 0 in
19.619 seconds with a real reply, actual target inheritor and zero final
backend state. Recorded final server identity remains 13375/starttime 3436794,
SHA `34c9fad6`, TracerPid 0. All ten final installed production hashes match
candidate snapshot `0c5024f2`. These results existed before the stop; none was
rerun for this checkpoint.

Kernel's installed candidate prefix is
`/mnt/DATA/xsim-linux-cache/native-sync-ipc-v53-r1-prefix`, with overlay
`ios26-sync-ipc-v53-r1-overlay`. Its candidate snapshot is
`.cache/large/native-sync-ipc-provider-v53-candidate-r1/snapshot.json`, SHA
`0c5024f252dd0b33f2cd5f9b94fb35e0b946e222a19c2ac4cd0c4dc0ee5d1b15`.
The runtime DMG SHA remains
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
No other owner's container or prefix changes.

The attempted accepted freeze fails with PermissionError while copying
`workloop_sync_ipc_backend_v53.c` into
`.cache/large/native-sync-ipc-provider-v53-accepted-r1/`.
`freeze-accepted.log` retains the failure. That partially populated directory
is unaccepted and must not be installed or handed off. The earlier
`component-summary.json` sets `component_acceptance: true` before the failed
freeze; it records completed controls but does not establish a valid frozen
handoff. Its bytes remain preserved. Dispatch acceptance and original replay
remain incomplete, and no accepted provider handoff is announced.

Exact completed command records, outputs, durations and identities are under
`.cache/evidence/native-sync-ipc-foreign-v53-r1/`; the stop summary points to
each result. No acceptance check or metric advances at this checkpoint.
Worker and independent reviewer OpenAI gpt-6.1-sol.

## Backboardd handoff refusal and foreign-servicer control

Bootstrap's third and final capture in its geometry round observes original
backboardd Linux 13568/starttime 2928228, worker 20184, taking SIGILL at original
libdispatch VM 0x38bdf, `__dispatch_sync_ipc_handoff_begin.cold.1`, with error 45
and reply-port name 76043. The original call chain includes
`__dispatch_mach_ipc_handoff_async`, nested Mach lane draining and a workloop
worker. Original SpringBoard exits with status 0 about 0.48 seconds later from
BackBoardServices VM 0x516a6; this is not a measured SpringBoard fault or proof
of the cause of backboardd's failure. Frozen full-round capture
`bootstrap-v51-backboardd-sync-ipc-exit-capture-v1`, SHA `0d20b055`, preserves
the observers, exact original-image identities and server log window.

The retained server window narrows the failure without another original run.
Worker 20184's actual Mach thread name is 75527. Its validation RPC 83 at
1792414532.997994 returns error 45 with state `0x10400040000`, matching the
accepted launchd_sim special-reply send-once right with no linkage. No backend
RPC 84 occurs before its SIGILL at 1792414533.0034444. The remaining refusal
is the client gate at `native/workloop.c:253`, which checks owner, activity,
current servicer and requested scheduler priority. The capture does not tell
which predicate failed. The earlier launchd_sim passage stays accepted.

The new probe-only foreign-servicer mode supplies a narrow measured control.
One real callback holds destination workloop B active while callback A receives
a real special-reply request and applies the same SYNC_IPC kevent to B.
The existing tuple observer measures owner 0, active 1, scheduling priority 0,
bound servicer 10243 and current thread 9987, then return 45. Its current-servicer
control instead measures servicer/current 3075 and return 0. Both original
platform-7 libc runs exit 0 in 24.685 and 24.905 seconds, complete their actual
Mach replies and clean up. The refused port stays unlinked with one send-once
reference, and the destination note count does not change. This reproduces
one exact client refusal; it does not establish that original backboardd used
the same foreign-servicer shape.

These controls reuse the accepted kernel-owned `native-sync-ipc-v51-r3-prefix`,
overlay `ios26-sync-ipc-v51-r3-overlay` and server 11102/starttime 2438785.
All ten installed production hashes match accepted `108bb9e4` before and after.
No provider, Apple file, other owner's prefix or server is changed. The first
observer preparation fails before attachment because the probe's nested Linux
PID is absent from the outer container's procfs. That attempt is preserved;
the measured controls select the actual executable mapping and start time.

Read-only XNU `bsd/kern/kern_event.c:2344-2417,2470-2488` performs debounce and
port attachment without requiring the caller to equal the bound servicer.
Its inheritor is the existing owner, otherwise the workqueue's bound thread,
at `kern_event.c:2048-2054`; `osfmk/ipc/ipc_pset.c:611-665` links the actual
eligible port. If the next original tuple confirms a foreign servicer, a real
extension must retain and validate that target and link donation to its
turnstile. Dropping the client guard or reporting success with no such backend
would be incorrect. No production implementation changes in this result.

The reusable helper `tools/observe_workloop_sync_ipc.py` reuses the existing
observer template. It follows successful requests until return 45, keeps 128
recent tuples and caps the total at 4096 requests. It records each actual loop,
event, debounce comparison, current Mach thread, caller frames and return,
then captures the eventual signal and maps or bounded interrupt and detaches.
Original-file and adapter hashes, process start time and entry bytes are checked
before observation. The synthetic fixture survives SIGRTMIN+1 and int3, checks
fault, interrupt and normal exit, and verifies that a successful return followed
by 45 is retained with bounded history. The original failed tuple remains
unmeasured until bootstrap's distinct next round. No runtime gate, metric,
frame or Simulator acceptance check advances in this kernel diagnosis.

Frozen observer-only handoff
`.cache/large/native-sync-ipc-backboardd-observer-v52-r2/snapshot.json`, SHA
`db436b9c7e9e66c15037f24d437f862de8e9af8b1c40bb0bb79d9834de4dc369`,
contains 18 verified read-only payloads and its exact command in `handoff.json`.
It includes the helper's dependencies and qualified source, with no installed
provider changes. All 195 repository tests pass without skips in 29.868 seconds.
The final uninstrumented platform-7 current-servicer control exits 0 in
20.264 seconds with real attachment, reply and cleanup; the same owned server
survives. Exact commands, statuses, durations, original-image and provider
hashes are retained in the evidence directory above. Worker OpenAI gpt-6.1-sol.

## Original launchd_sim synchronous IPC succeeds

Independent bootstrap replay now closes the original synchronous IPC operation
that returned error 45. Frozen handoff
`.cache/large/bootstrap-v51-original-sync-ipc-success-v1/snapshot.json` has SHA
`5baf61eb24d9f61a98dd7bc778e25176500c2cbca7678e7cd2e35953e2dcb063`.
The kernel owner independently verifies all 12 read-only payloads and reads the
original request, return and retained-note evidence. The accepted provider
manifest remains `108bb9e4e9124a853caddf5b74607f5c7d76e94a877271d9adef0a94bd6e98b4`.
No source, build, prefix or provider bytes change for this note update.

Unchanged original launchd_sim Linux 423/starttime 2523655, worker 6649,
returns 0 from `_workloop_change` at 1792410543.471404. Its actual request uses
port 887047, filter -17, flags 9 and fflags `0x80000100`. A real synchronous
note for that port remains retained after return. Actual loop owner 0,
active 1 and bound servicer 948999 match the observed pthread Mach port
948999, with the full-width debounce equal to its expected value. Original
launchd_sim SHA is
`8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`.
The parent survives the 300-second observation without the previous IPC
SIGILL, then receives unload SIGTERM 15 and the observer detaches.

Driver and master exit 0 after 410.227 and 414.045 seconds. Unload exits 0
after 20.672 seconds, but five daemon survivors still require SIGKILL after
45 seconds. The first original SpringBoard Linux 896/starttime 2525795
raises the display configuration assertion in
`SBMainDisplayConfigurationTransformer transformDisplayConfiguration:` and
then faults in original libunwind `__Unwind_RaiseException`, VM `0x6c8f`.
It restarts automatically. The measured summary records no frame at any
sample. Bootstrap is capturing the actual display configuration next.
This proves the original IPC operation has advanced; service lifecycle and
all four full Simulator acceptance checks remain unproved.

The final genuine platform-7 strict Mach callback exits 0 in 23.274 seconds
on kernel-owned server 11102/starttime 2438785, using the same explicit
`native-sync-ipc-v51-r3-prefix` and unchanged accepted bytes. Actual attachment,
reply, retained-right cleanup and truthful unsupported priority returns pass.
Independent review, exact commands, output, timings and original-image/provider
hashes are in `.cache/evidence/native-sync-ipc-v51-original-note-r1/`. The
server and accepted prefix remain preserved for the next measured kernel
failure. Bootstrap owns the `docs/PORTING.md` gate update and display replay.

## Resumed current-servicer component acceptance

The user renewed authorization after the filter checkpoint below. No filter
rejection occurred during this kernel dispatch. The installed candidate 3
production files remain unchanged. All ten installed hashes match the frozen
candidate before and after the run. Restarting the preserved owned prefix first
found an old `.init.pid` pointing to zombie server 10396 without a mount
namespace. The exact failed start and the verified removal of only that stale
owned PID marker are recorded. No new prefix or provider installation was
needed.

Owned `xsim-native` now runs server Linux 11102, starttime 2438785, ELF SHA
`e2d0bc37685a70f80fbd31d87c2a7a2e3d67177f9564d445519dc9ee11e687bf`.
Every invocation passes explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-sync-ipc-v51-r3-prefix`;
the overlay is `ios26-sync-ipc-v51-r3-overlay`. The read-only runtime mount and
original Apple files are unchanged. No other owner's container or prefix
changed.

The exact process-identity timeout replay exits 0 in 41.305 seconds with real
fork, exec, mapped main UUID and child-reaping markers. Its full regression
repeat exits 0 in 40.620 seconds. The old 90-second timeout did not reproduce;
its exit-stage cause remains unknown, and its exit 124 remains a failed
historical attempt. No source or timeout changed to obtain these passes.
All 18 regression gates pass on this same server without a restart, totaling
445.806 seconds. This replaces the previous incomplete candidate 3 regression
with a complete measured result.

All eight host and genuine platform-7 attachment controls pass. They verify
actual special-reply linkage to a retained knote, the real current-thread
inheritor, joined-owner retirement, empty fork-child registry, retained-donor
revalidation, rebind, detach, actual reply and task-exit cleanup. A real
lower-priority Linux servicer sets nice 19 and receives error 45 without a
linkage mutation; its waiting donor still receives the actual reply. Public
BSD priority changes likewise return 45 without changing Linux nice. Both
preserved repeated-sync-wake controls pass. These results retain the bounded
priority scope documented below.

BANK records 111 values created, 111 released and zero live, including a
recipient retaining its departed donor's actual identity. The OOL control
preserves both descriptors and all 24,576 bytes. Apple's unchanged `truncate`
SHA `207563e70d76fe8ffc70265c61f0ce9e400888df4e0c6cbff945552cbd446f54`
exits 0 in 21.113 seconds and grows a real file from 19 to 4,097 bytes.
The original runtime DMG SHA remains
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
All 190 repository tests pass with one skip in 25.146 seconds. Exact commands,
exits, output, timings, original-image and provider hashes are in the evidence
directory, including the retained failed start and freeze attempt.

The accepted component handoff is
`.cache/large/native-sync-ipc-provider-v51-accepted-r1/snapshot.json`, SHA
`108bb9e4e9124a853caddf5b74607f5c7d76e94a877271d9adef0a94bd6e98b4`.
All 353 payloads are read-only and pass the shared verifier. Production bytes
exactly equal candidate 3, manifest SHA
`b0b618199ed0802b4179156f1fdf3e8464343ea111da5ba5ecf825fe741788bb`.
Acceptance adds evidence and metadata only. A failed initial freeze preserved
the candidate directory's read-only mode before extra evidence could be added;
its incomplete copy remains separately named and is not a handoff.
The completed handoff contains build/source provenance, the old checkpoint,
and all resumed evidence. Owners already using candidate 3 retain their prefix
and production bytes.

No runtime activation environment variable is needed. The adapter is compiled
with `XSIM_SYNC_IPC_VALIDATION` and `XSIM_SYNC_IPC_BACKEND` and routes only the
measured current-servicer shape. Read-only XNU tag `xnu-12377.1.9`, commit
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, provides the right-class and
real attachment contract at `osfmk/ipc/ipc_pset.c:611-668` and real
owner/servicer inheritor selection at `bsd/kern/kern_event.c:2037-2056`.
Unsupported shapes and required Linux priority promotion still return 45.
At this component checkpoint the original replay was still pending. The
independent original proof above now closes that IPC handoff operation. Full
service lifecycle and all four Simulator GUI acceptance checks remain
unresolved. Bootstrap owns the corresponding `docs/PORTING.md` table update.

## Previous safety-filter checkpoint

The bootstrap subagent stopped with the exact error
`This content was flagged for possible cybersecurity risk.` The user explicitly
requires committing and stopping on any filter, without a retry, rephrasing,
Claude or GLM fallback. No further test, capture, build, install or original
replay ran after that stop instruction.

The kernel runner was identity-checked and frozen before another gate could
launch, then terminated. Shutdown of only the owned
`native-sync-ipc-v51-r3-prefix` returned 0. The final cleanup inventory confirms
no live darlingserver, mldr, darling or gdb in `xsim-native`; historical zombies
remain for container PID 1 to reap. The read-only runtime mount remains. The
installed candidate bytes are preserved, but its server is stopped.

Candidate 3 remains **unaccepted**. Eight dedicated host/platform-7 controls,
BANK 111/111/0 and the exact OOL control pass. The new server regression has
11 completed passes, one unresolved process-identity timeout (exit 124 with
all success markers), and six incomplete gates: bootargs registry (interrupted
by stop cleanup), activity, voucher trap, dispatch async, ulock and Mach
auxiliary transport. The isolated timeout replay did not run; its exit-stage
cause remains unverified. Candidate 2's earlier 18/18 result cannot validate
candidate 3's different server. The last completed full repository suite has
189 tests, one skip and exit 0; it precedes the final bootstrap observer
preparation edits. No post-filter suite ran.

Frozen candidate 3 remains
`native-sync-ipc-provider-v51-candidate-r3/snapshot.json`, SHA
`b0b618199ed0802b4179156f1fdf3e8464343ea111da5ba5ecf825fe741788bb`.
No accepted handoff was created or installed by bootstrap, and no original
replay used these bytes. All four Simulator acceptance checks remain false.
Completed source and the fixture-tested observer preparation are checkpointed
without advancing any gate or metric. Exact outcomes and cleanup identities:
`.cache/evidence/native-sync-ipc-v51-preparation/filter-stop-summary.json`,
`filter-stop-cleanup.json`, `filter-stop-survivor-cleanup.json` and
`filter-stop-final-owned-state.json`.

## Current-servicer attachment candidate and measured lifetime repair

The frozen original ownership capture now supplies the missing identity:
`bootstrap-v50-original-sync-ipc-loop-state-v1/snapshot.json`, SHA
`095d13763cc8e9e572da908cb3f7b67f19534ad836656b922e9d5ef25fec3c47`.
Original launchd_sim Linux 6563/start 1926559, worker Linux 11966/Darwin
9634, uses loop 140153380173040 with owner 0, active 1 and servicer 1036295.
That servicer equals the actual pthread Mach port at GS:0 + 0xf8 and the
server's independent thread-self replies. Debounce matches. Actual special
reply port 974091 remains state `0x10400040000` and receives error 45.

An opt-in candidate now creates a real retained XNU knote, real workloop
turnstile and real current-thread inheritor for this measured shape. Ordinary
send-once rights remain ENOENT 2; unsupported ownership, required Linux
priority promotion and other shapes remain ENOTSUP 45. Every BSD
`setpriority` request in this candidate returns 45 without changing Linux
policy, including before and after attachment: there is no process-wide
priority backend. The inherited no-effect `thread_policy_set` path remains
outside this claim. Internal callback scheduling precedes BIND or follows
UNBIND; BIND revalidates each retained actual donor. This is a bounded
current-servicer backend, not a general Linux scheduler or a Simulator boot.

The first candidate crashed in the actual XNU stash path: its 42-bit knote
queue field truncated an ordinary Linux malloc pointer. The provider's
vendored knote representation now preserves all 64 pointer bits. The
read-only XNU reference clone and runtime Apple images remain unchanged.
The full server rebuild changes knote size 128 to 136 and its embedded Mach
channel object 192 to 200; all server translation units agree. This affects
all server knotes and requires the full existing regression suite.

Candidate 2, frozen SHA
`72808ad9581516194c84e3786b03836375b0b85b06408a8f9f169676385cd6ba`,
passes strict real host and platform-7 controls: special-reply state 4 becomes
state 2, the real send-once right retains one reference, actual reply and join
succeed, explicit note removal and queue destruction complete. Public BSD
priority mutations return 45 with actual Linux nice 12 unchanged before,
during and after attachment. Its separate joined-owner control fails: a
retired owner remains the actual inheritor. A fixture-tested read-only trace
shows actual thread checkout reaches `dtape_thread_dying` but does not reach
its retained kernel cleanup. Checkout clears its reply thread before sending
the direct reply, bypassing normal active-call deactivation and preventing
`_scheduleRelease`. Candidate 3 explicitly completes that exact checkout
while retaining both call and thread through the direct reply.

Candidate 3, frozen SHA
`b0b618199ed0802b4179156f1fdf3e8464343ea111da5ba5ecf825fe741788bb`,
runs on owned server Linux 10396/start 2246009, ELF SHA
`e2d0bc37685a70f80fbd31d87c2a7a2e3d67177f9564d445519dc9ee11e687bf`,
with explicit prefix `native-sync-ipc-v51-r3-prefix` and overlay
`ios26-sync-ipc-v51-r3-overlay`. All eight host/platform-7 controls pass:
actual unclean task exit, joined-owner retirement, empty fork-child registry,
new actual-thread binding with retained-donor revalidation, detach before the
real reply, and strict original-shaped callback attachment. The lower-priority
servicer control actually sets its own Linux nice to 19 and receives truthful
45 with state 4 and no retained loop or note; the waiting donor still receives
the real reply. Public BSD mutations return 45 with actual nice 12 unchanged.
BANK proves 111 created/111 released/0 live, including the real recipient of a
departed donor. The explicit OOL control preserves both descriptors and all
24576 bytes. The same-server regression stopped incomplete under the filter rule above.
Its first process-identity attempt printed all required success markers but
reached its 90-second deadline, so it is not counted as passing. Its cause
remains unverified; the isolated replay was not executed.
No original runtime or Simulator acceptance gate advances on these controls.

Build, immutable provider manifests, exact owned-container commands, failed
attempts and observer fixtures are in
`.cache/evidence/native-sync-ipc-v51-preparation/`. The new original ownership
capture is an independent bootstrap handoff, not an additional kernel replay.

## Original synchronous IPC port state and strict attachment control

Bootstrap independently recreates the original request in frozen
`bootstrap-v50-original-sync-ipc-port-state-v1`, manifest SHA
`927ab09b5e7ae659c97e9fa1f289801244b156a17de8552aab0a8c8b2446dd03`.
Its 31 read-only payloads pass the shared verifier. Original launchd_sim Linux
696/start 1850122, Darwin 59, worker Linux 5231/Darwin 4367, requests actual
port 944655. The server observes state `0x10400040000` and returns -45 at
1792403833.1501553; the matching RPC reply carries error 45 at
1792403833.151010. The original faults at 1792403833.1556304 in libdispatch
VM `0x38bdf`, `__dispatch_sync_ipc_handoff_begin.cold.1`, with RAX/RDI 45 and
R12 944655. This establishes the original request's port role, superseding the
previous reproduction limit below. It does not advance that operation.

The literal state means a send-once right, a special-reply port and link state
4, `PORT_SYNC_LINK_NO_LINKAGE`. It does not prove active inheritance. Read-only
XNU tag `xnu-12377.1.9`, commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`,
`osfmk/ipc/ipc_pset.c:611-668` validates right class and rejects link state ANY
0 before a real attachment; it does not reject this state 4 as ENOENT.
`bsd/kern/kern_event.c:2037-2056` chooses the actual workloop owner or bound
servicer as inheritor, and `:2344-2419` requires debounce and turnstile
attachment. The diagnostic RPC carries only the port name. The original
destination loop and its real ownership still need measurement before choosing
that backend. Bootstrap received the exact requested tuple and unchanged
adapter symbol/layout references for a bounded warm capture.

The pinned server has fatal stubs for `kqueue_alloc_turnstile` and
`kqueue_turnstile`, at `duct-tape/src/kqchan.c:288-290` and
`duct-tape/src/stubs.c:150-152`. Merely replacing 45 with success or returning
ENOENT for the measured state would conceal the missing operation. No provider
or scheduling code changed. The source contracts and their hashes are retained
in `.cache/evidence/native-sync-ipc-port-review-r1/source-contract.json`.

`native/workloop_sync_ipc_probe.c` now offers `--require-attachment`. It starts
real request/reply threads and requires the observed initial state 4, a
successful kevent, one retained named note, the actual server's
WORKLOOP_KNOTE state 2, an unchanged send-once reference, the real reply and
terminal note cleanup. A client-side note alone cannot pass it. This is a red
control for future implementation, not a passing attachment gate or a complete
test of inheritance scheduling.

On the unchanged owned `xsim-native`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-sync-ipc-v50-r2-prefix`, overlay
`ios26-sync-ipc-v50-r2-overlay`, host strict mode exits 5 in 0.246 seconds and
genuine platform-7 strict mode exits 5 in 27.125 seconds. Both observe receipt
45, zero retained notes and server link state still 4. Both actual replies
complete, and the send-once reference remains 1 before reply. Default diagnostic
mode still exits 0 on host in 0.244 seconds and platform 7 in 27.128 seconds,
with ordinary send-once ENOENT 2 and special-reply unsupported 45. Platform 7
checks its genuine Apple libc UUID. Exact commands, exits, output, elapsed
times, binary hashes, original image SHA and provider SHA are in the evidence
directory. These controls do not recreate the original destination workloop.

Frozen diagnostic probe handoff `native-sync-ipc-strict-gate-r1`, manifest SHA
`863511452f007b3c557cbf1cc0c719159b8bfd6d17917139dc4d27bb40f96bd8`,
contains 19 read-only payloads and passes the shared verifier. It contains no
new provider and does not authorize installation from a mutable build. Server
5658/start 1728486 and installed diagnostic provider `3b29207a` remain unchanged.
Globally accepted v47 remains the last accepted provider. All four Simulator
acceptance checks remain false. All 188 repository tests pass in 34.648 seconds,
with one skip, including bootstrap's new ownership-observer fixtures. The final
live audit verifies all ten installed production hashes and the same untraced
server. No server restart or new prefix was needed.

## Synchronous IPC port controls and bounded reproduction limit

This dispatch advances no original operation or acceptance gate. Three bounded
kernel-owned original replays did not recreate the captured launchd_sim
`__dispatch_sync_ipc_handoff_begin` request. The original failure remains the
truthful ENOTSUP 45 result in
`.cache/large/bootstrap-v47-sync-ipc-failure-capture-v1/ipc-handoff.md`.
The actual request's port role and inheritance state remain unmeasured. The
read-only validation RPC is diagnostic work, not an attachment backend; v48 and
the diagnostic sets here remain unaccepted. The passing v49 entitlement result
and all four unproved Simulator acceptance checks retain their prior scope.

The kernel owner currently runs diagnostic server 5658/start 1728486 in
`xsim-native`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-sync-ipc-v50-r2-prefix`, overlay
`ios26-sync-ipc-v50-r2-overlay`. The server ELF is
`7e3702112d8157ff063f4d931efc84173a6e275aef0ade11c8ca69591b186c2b`, the
previously prepared v48 validation server, with no new server rebuild. All ten
installed production hashes match frozen unlogged diagnostic snapshot
`native-sync-ipc-v50-diagnostic-r2`, SHA
`3b29207aadf8c6f13378ce525426ae44e24479bb49b2d846b1ea313dd3976b4d`.
The complete frozen handoff is
`.cache/large/native-sync-ipc-v50-diagnostic-handoff-r3/snapshot.json`, SHA
`dd0a364443846ad42cc34414bd31c5a7bbbee3d9b82bada5eb04c406ad3489e0`.
Its 320 read-only payloads pass the shared verifier. Production bytes equal the
measured r2 set; it adds all three captures, generated configurations, exact
install/observer commands and the corrected observer as context for bootstrap.
Only the server and two adapters differ from frozen v49. Both close-notification
source hashes equal v49; its real platform7 close controls also pass on the
first diagnostic set. The v49 prefix/overlay and immutable handoff are preserved.
The globally accepted provider is still v47.

Read-only XNU `osfmk/ipc/ipc_pset.c:611-668`, tag `xnu-12377.1.9`, commit
`f6217f89`, rejects ordinary send-once rights and absent inheritance chains with
ENOENT. A successful handoff requires a real attachment. The debounce and
attach sequence is in `bsd/kern/kern_event.c:2344-2419,2470-2494`. Live host and
genuine platform7 request/reply controls now prove the distinction on the actual
server:

- An ordinary send-once reply right has actual state `0x40000` and returns
  ENOENT 2 through both the validation RPC and public kevent receipt.
- A special reply send-once right has actual state `0x10400040000` and returns
  ENOTSUP 45. This decodes to special-reply bit 1 and link state 4,
  `PORT_SYNC_LINK_NO_LINKAGE` in the pinned server header
  `duct-tape/xnu/osfmk/ipc/ipc_port.h:257-262`. It does not prove an active
  inheritance chain. Diagnostic validation does not claim attachment or
  substitute an invented success.
- Both real reply messages complete, with send/join/sender result zero, one
  send-once reference before replying, and no attached workloop note claimed.

Exact commands, outputs, timings, original image SHA `e27aaecf...` and provider
hashes are under `.cache/evidence/native-sync-ipc-v50/`. The same original
launchd_sim SHA `8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3`
runs in all three attempts:

1. The on-demand replay imports both domains and completes original host-client
   endpoint register/find/unregister, but emits no synchronous IPC event. Its
   separate raw getenv request times out and the original getenv returns null;
   the helper's exit zero does not prove environment lookup. Unload exits zero
   after 20.264 s. Evidence is `original-attempt1/`.
2. Seven original jobs plus the actual root host context run under a fixture-
   tested signal-only observer, which arms no software, watchpoint or syscall
   breakpoints. It reaches its 180 s bound, exits 124 and detaches. The original
   launchd process had closed stderr and reused fd 2 as a kqueue, so the generated
   diagnostic adapter's stderr output cannot establish original port state.
   This attempt is retained as `original-core-attempt2/`; unload exits zero after
   20.453 s. That logged diagnostic set is not the current installation.
3. The final replay uses unlogged adapters and a tested observer on our own
   server's validation function. Original launchd is Linux PID 5756/start
   1732772, Darwin PID 34. The server observer records eight real calls, all from
   control PIDs 41 and 48, and zero from original launchd. Both original domains
   import and original daemon startup activity is logged, but the captured
   synchronous IPC request is not recreated. The original signal observer
   reaches 180.081 s; the server observer reaches 210.105 s. Both exit 124 and
   detach. Unload exits zero after 20.439 s; owned original survivors are cleaned
   up and the same server survives with TracerPid zero and no live debugger.
   Evidence is `original-core-attempt3/`. There is no fourth replay in this round.

The new read-only server observer passes a synthetic host program with two
SIGRTMIN+1 signals, an int3 trap, actual return-state and task-identity reads,
then a fault and detach. A second offline case verifies timeout SIGINT and
detach. The first executed server script labeled SIGINT as `fault-observed`;
its raw capture is preserved. `summary.json` classifies it from actual signal 2
as `bounded-interrupt`, and the committed observer corrects this label. No
server fault is claimed from that timeout. Fixture setup failures and every
capture command remain in the evidence. All 186 repository tests pass, one
skipped, after the outcome correction.

Current bootstrap independently passes the earlier standalone CADisplay setup
and reaches a display-bounds assertion in `_SBSystemAppMain`; that is owned by
bootstrap/display and documented in `docs/bootstrap-progress.md`. Faithful
reproduction of the separate launchd request belongs with that managed setup.
No speculative attachment backend was added on the basis of controls alone.

Work stopped after a delegated task hit a safety filter, as the user requested.
Frozen handoff `dd0a3644` stays immutable. Its "active chain" wording is
superseded by the literal state-4 interpretation above; that handoff does not
authorize an installation or establish an active original inheritance chain.
No runtime work, replay, rebuild or installation followed the stop instruction.

## Measured SpringBoard close-notification errno component

For the measured close component, the kernel owner ran provisional bytes in `xsim-native`,
explicit `DPREFIX=/mnt/DATA/xsim-linux-cache/native-close-errno-v49-prefix`,
overlay `ios26-close-errno-v49-overlay`, server 1190/start 1575319. Server bytes
remain accepted v47 `9db00c1c`. The last globally accepted provider remains v47
`cb4e59d2`; its prefix and overlay are preserved. The incomplete synchronous IPC
candidate below remains disabled and unaccepted. No Simulator or GUI acceptance
check passes from this result.

Frozen handoff `.cache/large/native-close-errno-provider-v49-platform7-r3/snapshot.json`,
SHA `4647ee62e0b2ede04ab2493ec0e7bd39bd36346914757586efcf1ad7cabd688c`,
contains 238 read-only payloads and passes `tools/verify_snapshot.py`. Production
bytes equal measured r2 `ed28ac7d`. Against accepted v47, only the host adapter
`1784085c` and Simulator adapter `72fb3a8e` change. Kernel syscall table, server,
loader and pthread/platform files remain identical. `sync_ipc_validation` is
false. This handoff deliberately records `component_acceptance=false`, with
separate passing platform7 close and original entitlement lookup results.

Bootstrap's original failure capture showed ERANGE 34 becoming ENOENT 2 during
successful close in the original entitlement sizing helper. Public host and
platform7 controls reproduce that exact change on accepted v47 for real files,
registered pipe reads and unregistered pipe writes. Invalid and repeated closes
still report EBADF 9. The correction saves the caller's errno across our exported
workqueue close notification and the modern initializer's wrapper around both
our and the original libc registries. It preserves both cleanup calls and leaves
the error-returning descriptor close route unchanged. Compiled fixtures exercise
the actual C callbacks and fail before the correction, then pass after it.
The public platform7 controls pass with the genuine Apple libc UUID checked.
XNU's close success and invalid-fd contract is at the read-only reference
`bsd/kern/kern_descrip.c:5389-5441`, tag `xnu-12377.1.9`, commit `f6217f89`.
The errno preservation requirement is also directly measured in the original
Apple helper rather than inferred from that reference.

One capture attempt runs unchanged original SpringBoard, SHA
`e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`,
on the kernel-owned container. The existing observer passes its offline signal,
breakpoint, fault and errno-cell fixture before attaching. Original Security's
ops7 sizing call writes `fade7171` and required length 47889, then returns -1 with
actual task errno 34. All 158 observed successful helper closes preserve 34.
Security retries with length 47889, receives the actual Apple entitlement XML
and returns 0 with task errno 0. The original SpringBoardUI entitlement result
is 1, crossing its former assertion. No entitlement or Apple byte is changed.
Original image SHA remains `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
Exact commands, exit codes, stdout/stderr, timings, map identities and observations
are under `.cache/evidence/native-close-errno-v49/original-r2-attempt1/`.

The standalone original run subsequently faults with SIGILL at slice VM
`0xb2da8`, the `ud2` in original FrontBoardServices
`-[FBSDisplayMonitor _initWithBookendObserver:transformer:].cold.5`.
Read-only disassembly and its original literal identify the assertion as
"failed to find the main CADisplay". The original command exits 1 after 77.203 s;
the observer exits 0. This standalone kernel probe has no managed display
services, so bootstrap's full service environment must establish the next
runtime boundary. Server1190/start 1575319 survives and the original process is
retired as a zombie. All 184 repository tests pass, one skipped.

Limits and retained attempts:

- Host public close still changes 34 to 2. Live slot inspection shows its weak
  cleanup binding resolves to the original strong libc callback in libSystem,
  while direct calls to both patched notification exports preserve 34. This
  inherited host path is outside the passing platform7 component; no universal
  close-preservation claim or globally accepted v49 provider is made.
- The first installation script selected the old v47 snapshot accidentally.
  `attempt1-wrong-provider-install.json` and `candidate-r1-after-host.json`
  retain that invalid validation, with actual v47 provenance recorded separately
  from the intended candidate. Corrected `install.json` and `installed-hashes.json`
  verify the r2 bytes before the passing platform7 and original runs. Restart
  initially rejected a stale zombie init PID; its identity and removal are
  retained. The owned prefix was reused for this correction.
- The full 18-gate regression and BANK lifetime were not repeated for this
  provisional narrow handoff. The existing global v47 acceptance remains intact.
  Bootstrap has the frozen snapshot for independent original runtime replay.

## Unverified synchronous IPC checkpoint at credit pause

Work paused by user on 2026-10-19 after the delegated provider rejected work
because of its credit limit. Accepted v47 remains the last accepted provider,
snapshot SHA `cb4e59d2974dd0feadefddd029c708b9167b26dc74333b8d81d7aa2c9c0f17ca`.
The v48 candidate is incomplete, unaccepted and unverified. This checkpoint
advances no gate and proves no Simulator boot, SpringBoard frame or GUI.

Bootstrap's frozen failure capture records original launchd_sim crashing in
`__dispatch_sync_ipc_handoff_begin.cold.1` after an ENOTSUP 45 receipt. Its
fault-time event has filter -17, flags `0x9`, fflags `0x80000100`, ident
1025031 and the original debounce address/value. Exact commands, outcomes,
timings, observer output and original image identity are retained in the
capture. The original Apple image SHA is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

Preserved source adds an opt-in real-port validation RPC, a server patch and
builder, adapter build integration, and host/platform-7 request/reply probes.
The intended validation distinguishes missing or ineligible chains from a
live chain that still lacks a real attachment backend. Its behavior has not
passed live validation and must not replace accepted v47 or be handed to
another owner as an accepted provider.

Existing diagnostics are under `.cache/evidence/native-workloop-sync-ipc-v48/`.
`before-v47.json` retains all three baseline attempts. The corrected host and
platform-7 probes exit 5 after ordinary send-once requests receive 45; actual
request/reply traffic completes. The initial attempt also contains a failed
special-reply exchange and is retained. `build-probes.json` records probe
compilation. `server-build.json` retains two failed preparation/build attempts
and later successful offline server builds, including r3 SHA
`7e3702112d8157ff063f4d931efc84173a6e275aef0ade11c8ca69591b186c2b`.
`build-provider.json` records a failed adapter build whose matching-server-RPC
precondition was unmet. These records are preparation and baseline evidence,
not a passing candidate run. No tests or runtime probes were started for this
stop-and-commit checkpoint.

Read-only process inspection at the pause found no live kernel build, probe
or debugger in `xsim-native`. Accepted darlingserver PID 250 and its host
services remain running against
`/mnt/DATA/xsim-linux-cache/native-workloop-sync-wake-v47-prefix` and
`ios26-workloop-sync-wake-v47-overlay`. No server or container was stopped.
Resume by reviewing the incomplete candidate and matching RPC/build provenance,
then measuring real port state and truthful receipts on the owned container.
Only a passing live result can support a frozen handoff or acceptance change.

## Frozen v47 repeated workloop sync-wake component

Accepted snapshot `.cache/large/native-workloop-sync-wake-provider-v47-r1/snapshot.json`,
SHA `cb4e59d2974dd0feadefddd029c708b9167b26dc74333b8d81d7aa2c9c0f17ca`,
contains 219 read-only payloads and passes `tools/verify_snapshot.py`. Its production
bytes equal measured candidate `c5cca993`. Against accepted v46 only
`libxsim_kernel.dylib` (`9e082ea8` to `0ae558bc`) and
`libxsim_kernel_sim.dylib` (`e0b05271` to `6fae4f97`) change. The server
`9db00c1c`, kernel syscall table, loader, pthread/platform and host launchd
payloads are identical. Pinned host-launchd provenance remains `d35c1252` and
bootstrap's payload preflight passes.

The original v46 bootstrap run reached logd's real socket activation and read
handler, then libdispatch crashed on an EALREADY receipt for its ownership
wake. `native/workloop_sync_wake_probe.c` now reproduces the exact repeated
`SYNC_WAKE|DISCOVER_OWNER` touch through public APIs, with the waiter held
behind a real semaphore before deletion. It fails with receipt 37 on v46,
both host and platform 7. The correction removes that duplicate-wake rejection,
retains the signalled state until deletion, and preserves actual debounce and
owner checks on every touch. XNU's accepted-command retention and touch behavior
are at the read-only reference `bsd/kern/kern_event.c:2166-2177,2654-2760`,
`xnu-12377.1.9` commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`.
See [workloop notes](workloop-progress.md) for the contract and red/green proof.

Measured on owned `xsim-native`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-workloop-sync-wake-v47-prefix`,
overlay `ios26-workloop-sync-wake-v47-overlay`, server 250/start 666569,
original image `e27aaecf...`, evidence `.cache/evidence/native-workloop-sync-wake-v47/`:

- Public repeated-wake probes pass host in 0.276 s and platform 7 in 28.979 s,
  with original Apple libc UUID verified. They also prove owner update to null,
  sticky later SYNC_WAIT, gated deletion, retirement and wake-before-wait.
- All 18 gates pass in 611.953 s with no server restart. The updated baseline
  internally requires duplicate-wake success. BANK is 111 created, 111 released,
  zero live; the complex OOL payload matches all 24,576 bytes; unchanged Apple
  truncate exits 0 and grows a real file from 20 to 4097 bytes.
- Repository tests pass, 183 run and one skipped. The dispatch attaches no
  debugger to an original Apple process. BANK's checker observes our own server.

The first provisional bootstrap run kept the originals alive for 180 s, but
logd activated only after unload began near the observer's detach. That does
not prove original passage of the repeated-wake path. A longer second replay
is pending. No original lifecycle, Simulator boot, SpringBoard frame or GUI
is claimed. Private-anonymous `mach_vm_allocate` sharing remains a separate
unsupported operation, unchanged by this provider.



## Frozen v46 fileport backend component

Accepted frozen snapshot `.cache/large/native-fileport-provider-v46/snapshot.json`,
SHA `860ef609d5d3b5faaa60af71df141d3ffbcaf2d741edf0f29bb77d78720ba25e`, 207
read-only payloads, passes `tools/verify_snapshot.py` and bootstrap's
`host_launchd_payload` preflight (the same pinned `host-launchd-provenance.json`
`d35c1252` as v45). Its production bytes equal measured candidate
`native-fileport-provider-v46-candidate-r2` (`2873db66…`; r1 `a992a280…` had
the same production bytes). Against accepted v45 `be121dac…` exactly four
production files change (`production-comparison.json`): `darlingserver`
`d3ab2acf`→`9db00c1c` (v45's 28 patches plus
`native/patches/darlingserver-fileport-v46.patch`, built by
`tools/build_fileport_v46_server.py`), `libsystem_kernel.dylib`
`d9958c0c`→`3aafe276` (one added load-time binding: BSD table slot 430 to
`_xsim_sys_fileport_makeport`; slot 431 was already bound),
`libxsim_kernel.dylib` `16d96a30`→`9e082ea8` and `libxsim_kernel_sim.dylib`
`fff7f4d1`→`e0b05271` (`native/fileport.c` with `--with-fileport`). The other
six are identical. Rebuilding v45's configuration with the changed tools
reproduces `d9958c0c` exactly; its adapter differs only by embedded libkqueue
build-path strings.

Contract (read-only XNU `xnu-12377.1.9` `f6217f89`): `bsd/kern/syscalls.master:648-649`
numbers 430/431; `bsd/kern/kern_descrip.c:5880-5946` makeport (EBADF, `fg_sendable`
`:390-403` else EINVAL, EAGAIN on port allocation, copyout of the name with EFAULT
deallocating it); `:6026-6049` makefd (failed typed IKOT_FILEPORT send copyin is
EINVAL, the caller's right is copied) and `:5978-6011` (lowest fd, shared
fileglob, FP_CLOEXEC). Darlingserver already compiled XNU's
`osfmk/kern/ipc_misc.c` fileport kobject with `fileport_releasefg` stubbed. The
patch keeps that XNU code unchanged: the fileglob is the server's own
reference to the caller's Linux open file description, received by
SCM_RIGHTS; the no-senders notification closes it. makefd returns a
close-on-exec duplicate of the same open file description. One RPC is
appended after watchports, so no existing call number moves. Linux objects
without a sendable XNU type (anon inodes including epoll, which is Darling's
kqueue, plus pidfd and nsfs) return EINVAL 22.

Live on owned `xsim-native`, server 13458/start 3127086, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-fileport-v46-prefix`, overlay
`ios26-fileport-v46-overlay`, original image `e27aaecf…` (evidence
`.cache/evidence/native-fileport-v46/`, summary `summary.md`). Everything below ran on
that one server without a restart:
- `native/fileport_probe.c` under `tools/fileport_live_probe.py` passes all 11
  checks on host and platform 7 (`live/host.json`, `live/platform7.json`). The
  observer reads darlingserver's and the probes' descriptor tables at each
  checkpoint without attaching to anything. Results: EBADF 9 for bad
  descriptors, EINVAL 22 for a kqueue, EFAULT 14 with no leaked name,
  EINVAL 22 for null names and plain rights, EMFILE 24 when the table is full.
  makeport yields one SEND right; makefd gives the lowest fd, close-on-exec,
  and leaves the right in place. Offset and status flags are shared; an
  independent open is not.
- A forked sender sends a bound datagram socket and a file over a real Mach
  message, closes them and exits. Darlingserver alone then holds them. The
  receiver's makefd yields the same device:inode, the inherited offset 17 and
  the sender's bound name. It then follows logd's sequence: O_NONBLOCK,
  SO_RCVBUF, poll, EVFILT_READ, three byte-exact datagrams, then EAGAIN.
- On platform 7, original libxpc in the exited sender wraps the socket with
  `xpc_array_set_fd` and sends it with `xpc_pipe_simpleroutine`. The
  receiver's `xpc_pipe_receive` and `xpc_array_dup_fd` return that same bound
  socket.
- Lifetimes: recipient death (SIGKILL), an abandoned name, and a copy queued
  in a destroyed port all release correctly. The last right empties the
  server while the descriptor keeps working. Server descriptors go 36 → 36.
- The v42 null-name probe still passes; non-fileport names now return EINVAL
  22. The v45 AF_UNIX path, overflow, stream and 106-byte unlink/rebind
  probes pass on host and platform 7.
- All 18 gates pass in 416.105 s with no restart; BANK 111/111/0, exact OOL
  24,576 bytes, and the original `truncate` exits 0 (19 → 4097). 183 tests
  pass, 1 skipped.

Installation note: old servers here become zombies (the container init does
not reap them). Restarting on the same prefix failed twice with "Cannot open mnt
namespace file" until the stale `.init.pid` naming zombie 2908 was removed
(state Z recorded in `install.json`).

Separate findings, unchanged: Darling's kqueue keeps a duplicate of a socket
registered for EVFILT_READ when the kqueue is closed without EV_DELETE. A
control with no fileport reproduces it. Under the simulator libSystem, the
mach_ports_register rendezvous across fork did not deliver the port.

Limits: descriptor guards and FG_CONFINED are not enforced (Darling records
neither). Type admission is by Linux file type and pseudo-filesystem.
FD_CLOEXEC is set just after SCM_RIGHTS receipt. Transport failures return
EIO 5. Each live fileport holds one server descriptor. PROC_PIDLISTFILEPORTS
and posix_spawn fileport actions are absent. No original launchd_sim run, no
Simulator boot, frame or GUI is claimed.

## Frozen v45 AF_UNIX canonical path and XNU datagram overflow component

Accepted frozen snapshot `.cache/large/native-afunix-provider-v45/snapshot.json`,
SHA `be121dace190e445e4034c876600d23bf437e498528bf333c2c2bd76148f1e75`, 194
read-only payloads, passes `tools/verify_snapshot.py` and bootstrap's
`host_launchd_payload` preflight (pinned `host-launchd-provenance.json`
`d35c1252`, the same file bootstrap completed v44 with). Its production bytes
equal measured candidate `native-afunix-provider-v45-candidate-r1`
(`7d8fe62b…`). Against accepted v44 `fd703e31…` exactly four production files
change: `darlingserver` `16698759`→`d3ab2acf` (v44's 27 server patches, the
auxiliary signal-knote patch still excluded, plus
`native/patches/darlingserver-afunix-prefix-alias-v45.patch`, built by
`tools/build_afunix_v45_server.py`), `libsystem_kernel.dylib`
`75309c0a`→`d9958c0c` (only 15 added BSD syscall-table bindings 27-32, 98,
104, 133, 401-404, 409, 413; redirects unchanged), `libxsim_kernel.dylib`
`070f37fc`→`16d96a30` and `libxsim_kernel_sim.dylib` `eccd0ae3`→`fff7f4d1`
(`native/afunix.c` enabled with `--with-afunix`). The other six are identical.

Path identity: the server patch bind-mounts (non-recursive) the prefix overlay
at `/v` right after the overlay mount, inside the server's slave mount
namespace; failure only warns. The dormant adapter authenticates `/v` by
device/inode and encodes the guest name as `/v` plus one separator per byte of
BSD zero padding, so Linux keeps the original sockaddr length and the full
real node is created; names it cannot represent return ENOTSUP 45 rather than
truncating. Measured: `/v` is mounted only in server mount namespace with the
prefix's dev 182/ino 2; the container namespace sees an empty directory.

Datagram overflow: XNU `uipc_send` SOCK_DGRAM (`bsd/kern/uipc_usrreq.c:565-582`,
xnu-12377.1.9 `f6217f89`) appends with `sbappendaddr`; a full receiver is
refused in `sbconcat_mbufs` (`uipc_socket2.c:1238-1242`) and freed with
ENOBUFS (`:1397-1408`); the sender's `so_snd` is never charged so
`sosendcheck` never waits (`uipc_socket.c:1934-1966`) and `sendit` returns the
error (`uipc_syscalls.c:1371-1381`), for connected, unconnected and
non-blocking senders alike. The adapter makes only AF_UNIX SOCK_DGRAM
`sendto`/`sendmsg` calls non-waiting per call and reports Linux EAGAIN as
ENOBUFS 55 only when `SIOCOUTQ` is below `SO_SNDBUF` (the receiver queue was
full; Linux control `linux-control.json`: 11 queued, outq 14080 < 212992).
Linux sender-buffer exhaustion keeps its previous result. Descriptor flags are
never touched; streams are not affected.

Live on owned `xsim-native`, server 1776/start 2632201, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-afunix-v45-prefix`, overlay
`ios26-afunix-v45-overlay`, original image `e27aaecf…` (evidence
`.cache/evidence/native-afunix-v45/`, summary `summary.md`):
- Before, on accepted v44 server 128: bind returns a wrong 48-byte name and the
  overflow sender waits in sendmsg until the 60 s timeout (`before-v44.json`;
  that prefix's `/private/var/tmp` was still in the deleted-behind-overlay state
  from the previous round, so the control used `/private/tmp`).
- `native/afunix_dgram_probe.c` reproduces launchd_sim's exact contract
  (92-byte guest path, sockaddr 106, unlink-then-bind): first launch unlink
  ENOENT 2, bind 0, getsockname exact 106, live second bind EADDRINUSE 48; a
  concurrent launch while the holder lives gets 48; after the holder exits a
  bind without unlink gets 48 (XNU leaves the node), and unlink 0 plus rebind 0
  succeed on three further launches, each with a new inode
  (`bind-lifecycle.json`).
- Overflow, host and simulator builds: 11 datagrams accepted, then connected
  sendmsg, connected sendto, send, unconnected sendto, unconnected sendmsg,
  MSG_DONTWAIT send and O_NONBLOCK sendto all return ENOBUFS 55 in under 1 ms;
  flags unchanged; all 11 payloads drain byte-exact in order with nothing extra
  queued; resend after drain succeeds. Non-blocking full stream returns EAGAIN
  35; a blocking 1 MiB stream send waits for its reader and delivers exactly
  (`overflow.json`). `native/afunix_path_probe.c` passes host and simulator
  (`path-contract.json`).
- All 18 component gates pass on server 1776 in 417.349 s with no restart
  (`regression/summary.json`), BANK 111/111/0 (`bank/`), exact 24,576-byte OOL
  (`ool.json`), original `truncate` `207563e7…` exits 0 and grows 19→4097
  (`truncate-smoke.json`). `python3 -m unittest discover -s tests` passes 174
  with one independent skip. A closing run of the frozen probe repeats bind,
  rebind and overflow on the same server
  (`.cache/evidence/native-afunix-v45-closing/closing-run.json`).

Separate measured finding, not changed: pinned Darling `sys_recvfrom_nocancel`
computes `linux_flags` but passes the raw Darwin flags (`recvfrom.c:34`), so
`recv(MSG_DONTWAIT)` reaches Linux as MSG_EOR and waits
(`recvfrom-flags-defect/`, syscall 45 flags 0x80). recvmsg translates
correctly. No original process is yet measured depending on it.

Limits: write/writev on datagram sockets keep Linux waiting; Linux holds 11
datagrams per receiver where XNU holds 4096 bytes. This is component evidence
only; no Simulator boot, frame or GUI is claimed and the four acceptance
checks remain unverified.

## Measured system-logger bind lifetime: truncated real node in a server-private overlay, not a bind registry

Frozen read-only diagnostic
`.cache/large/native-syslogsock-bind-lifetime-evidence-v1/snapshot.json`, SHA
`47a66f0e4cc17bd0527856a40fa7e0a64f8a02b734d2986ff48c6a4923041092`, passes
`tools/verify_snapshot.py` with 8 payloads. It preserves the probe source
(`native/syslogsock_lifetime_probe.c`), both round drivers, the three
retained attempt records (attempt 1's qualified guest-path and non-root
failures, attempt 2's case matrix, round 3's root-visible discrimination)
and the live mount-namespace comparison, all on unchanged accepted v44
provider bytes, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix`, server
128/starttime 1708377, ELF `16698759…`, original image SHA `e27aaecf…`.

The probe reproduces original launchd_sim's exact bind contract from
bootstrap's reader contract (`bootstrap-v44-logger-reader-capture-v1`,
manifest SHA `c4549df4…`): AF_UNIX SOCK_DGRAM, BSD sockaddr 106,
service-shaped absolute guest path, guest unlink-then-bind. On one live
server: a unique never-bound service name binds 0 and appears live in
`/proc/net/unix` at a truncated 103-byte host path (inode 4513026); a second
bind while the holder is alive takes the real EADDRINUSE 48; after the
holder's normal exit the kernel binding disappears but the node persists, so
the same name rebinds EADDRINUSE 48; the guest unlink of the full path
returns ENOENT 2 because bind never created that name; and a second unique
name binds 0 on the same server in the same lifetime.

Round 3 discriminated the after-death error with root-visible surveys:
after a container-side `rm -rf prefix/private/var/tmp` verified absent, the
guest `mkdir /private/var/tmp` still returned EEXIST 17 and the same-name
bind still returned EADDRINUSE 48, sixty seconds later no asynchronous
remover existed, and a root removal of the (absent) truncated node changed
nothing. The server lives in mount namespace `mnt:[4026534096]` with the
prefix overlay (`lowerdir=/usr/libexec/darling,upperdir=<prefix>`,
`darlingserver.cpp:600,631-636` after `unshare(CLONE_NEWNS)`) mounted only
there; every `docker exec` — this driver's surveys and `rm`, and bootstrap's
whole staging pipeline including its pre-load stale-node removal — runs in
the container namespace `mnt:[4026533403]`, which has no overlay at the
prefix. Deleting upperdir files behind the server's overlay leaves the
server's kernel dcache presenting the guest directory and stale socket node,
so container-side cleanup cannot clear the error.

The truncation site is pinned in the Darling sources preserved with the v24
scope: `sys_bind` calls `sockaddr_fixup_from_bsd`
(`src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/network/bind.c:29`),
which `vchroot_expand`s the guest path and `strncpy`s it into
`sun_path[104]` with a forced NUL
(`…/bsd/helper/network/duct.c:32-33`, header `…/duct.h:14-24`), cutting the
~141-byte expanded host path at 103 bytes. XNU's `unp_bind` returns
EADDRINUSE whenever namei finds the name
(`bsd/kern/uipc_usrreq.c:1205-1211`) and `unp_detach` releases the vnode
without unlinking (`:1058-1072`); on real Darwin the producer's own unlink
always targets the real bound name, so the original contract works there.

No name-keyred bind registry is needed to explain any measurement: a real
node present in the server's overlay view, created under a truncated name
the guest cannot unlink, produces every observed EADDRINUSE. Bootstrap's
earlier "Darling socket-layer bind registry leak" inference is thereby
refined: the leak is filesystem state in the server-private overlay
namespace, not a synthesized error table, and no staging-side cleanup can
or should clear it. The narrow fix is the committed dormant alias adapter
(`native/afunix.c`, `afunix_prefix_alias`), already wired behind
`tools/build_native_kernel.py --with-afunix` with BSD socket numbers 27-32,
98, 104, 133 and 401-413 bound in `tools/patch_darling_kernel.py`, and gated
by `native/afunix_path_probe.c` (canonical unlink removes the actual bound
inode, `:76-78`, and unrepresentable long forms reject with ENOTSUP 45
before bind, `:141-147`); design scope and the real Linux alias proof are
`.cache/large/native-afunix-v24-scope/contract.json`, SHA `509fe55d…`. The
missing piece before a v45 candidate is a new darlingserver patch bind-mounting
the prefix overlay to `/v` inside the server namespace so `root_alias()`
(`native/afunix.c:49-64`) authenticates dev/inode and guest bind/unlink hit
the same node. That build, its new prefix, the `afunix_path_probe` gate, all
18 regressions, BANK, the exact OOL control and the freeze are the next
kernel dispatch; `python3 -m unittest discover -s tests` passes 166 with
one independent auxiliary-observer skip for this result. No Simulator boot,
frame or GUI acceptance is claimed.

## Accepted Mach DISPATCH2 deferred-delete component

Bootstrap's frozen original capture `bootstrap-v44-mach-unote-capture-v1`, SHA
`cc96c4dea24b58e4ad939471e7a9f8e3391c6b55f9da8155001988e4688270a5`,
measures the causal race on original backboardd Linux PID 3224/start
1697837: sequence 341 enters DELETE `0x192` on named loop
140251761776128 with port 26115, udata `0x7f8ee8711ef0` and a live owner
word; sequence 343 enters callback delivery on another thread with the same
port, udata, flags `0x191` and the same live owner; sequence 344 returns the
DELETE successful; sequence 348 then enters original Mach reception with all
64 captured unote bytes zero and faults at address 7. Read-only XNU
`bsd/kern/kern_event.c:4211-4216` instead marks a disabled EV_DISPATCH2 knote
for deferred deletion and returns EINPROGRESS when DELETE lacks EV_ENABLE,
and `:4371-4385,4433-4438` delivers the terminal DELETE through the retained
identity. The verification record is
`.cache/evidence/native-mach-lifetime-v44/original-race-frozen-verification.json`.

The narrow correction lives in `native/workloop.c`: a DELETE without ENABLE
on a disabled DISPATCH2 EVFILT_MACHPORT note now returns truthful EINPROGRESS
36 and marks the note deferred; the subsequent ENABLE removes the real
backend and delivers the terminal DELETE `0x186` acknowledgement without
consuming the still-owned next receive; collection marks a delivered
filter `-8` DELETE|ONESHOT|DISPATCH2 `0x190` event deferred so the udata stays
owned until the terminal acknowledgement. The new
`native/workloop_mach_lifetime_probe.c` exercises six modes. On the prior v43
provider the disabled DELETE returned success with receipt errno 0 where 36
is expected (exit 5, `before-modes.json`); on the candidate every mode passes
(`after-modes.json`, `after-extended.json`), including the exact captured
tuple ADD `0x395`/fflags `0x0700020e`, DELETE `0x192`, which returns receipt
errno 36 and then the terminal `0x192` acknowledgement with the post-ack real
receive preserving message id 1988 (`exact-original-flags.json`,
`captured-flags.json`).

Measured candidate `native-mach-lifetime-provider-v44-candidate-r2`, snapshot
SHA `0050397d3d86e1b3c8a3aa5bb2280a6723a835ea403a7db17f060d814a3d5615`,
changes only `libxsim_kernel.dylib` (`070f37fc`) and
`libxsim_kernel_sim.dylib` (`eccd0ae3`) among the ten production files of
accepted v43 `23e8b2b8`. All ten installed hashes match on the owned
`xsim-native`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix`, overlay
`ios26-mach-lifetime-v44-overlay`, server 128/start counter 1708377 with ELF
`16698759`. All 18 component gates pass in 469.521 seconds cumulative on
that one server (`regression/summary.json`,
`all_selected_passed=true`, no restart), BANK ends 111 created/111
released/0 live (`bank/verification.json`), the exact 24,576-byte OOL
copyout passes in 27.474 seconds (`ool.json`), and
`python3 -m unittest discover -s tests` passes 165 tests with one
independent auxiliary-observer skip in 14.943 seconds (`final-tests.json`).
The independent display reviewer approved the bounded workloop source change,
and the additional live controls it requested passed on this server.

Accepted frozen snapshot
`.cache/large/native-mach-lifetime-provider-v44/snapshot.json`, SHA
`fd703e31d3ada01249d804bfece01ab535bf276df4de506a72ba50f5f758db87`, has 191
read-only payloads, preserves the measured candidate production bytes
exactly, and passes `tools/verify_snapshot.py`. Its evidence tree carries
the before/after controls, build provenance, source contract, the original
race records and all regression/BANK/test outputs. A closing control on the
live server repeats the exact original DELETE tuple: exit 0 in 19.704
seconds with the same receipt, terminal acknowledgement, preserved post-ack
receive and cleanup, and server 128/start 1708377 survives
(`closing-run.json`).

This is component acceptance only. The corrected original replay, service
readiness, clean lifecycle and all four Simulator GUI acceptance checks
remain unverified and are bootstrap's next capture round. Distinct
simultaneous live udata notes for one ident/filter remain unsupported 45,
default-queue vanished delivery and absent-note ADD|DELETE soft deletion
stay outside this correction, and BANK accounting/persona remain unsupported.

## Private file-backed memory-entry demand remains unsupported

Bootstrap's accepted original capture `ec5463ed4d76b328decd981a6689173765339a16ab59483c29874204ba934ef8`
clears the stale logd null-fileport crash named in the previous Status block.
Original logd executes past `launch_activate_socket` with return 0 and survives
the observation window. The syscall's raw null-port return was not captured
in that original run. Backboardd's later startup SIGSEGV has no captured fault
instruction or request tuple, so it is not attributed to memory-entry creation.

Bootstrap updated its note during this dispatch. New frozen original capture
`bootstrap-v42-backboardd-fault-capture-v1`, SHA
`ff4e9f7b352b5817152a94dda8841159a58eee66b75085166287f33e476906a5`,
measures backboardd's first 0x40000 shared-anonymous make-entry returning 0
with real port 3075. Its observer detaches on SIG35 before the later SIGSEGV.
No different faulting operation is named, so there is no replacement backend
demand to switch to. The Status evidence points to this newer measured result.

The open backend request is the earlier measured logd tuple, task self 259,
size 56,216, permission `0x400001`, parent 0, over a read-only private mapping
of an unlinked `.plist-cache` file. Error 46 is `KERN_NOT_SUPPORTED`, not
`KERN_INVALID_ARGUMENT` 4, per read-only XNU
`osfmk/mach/kern_return.h:298`. The new
`native/file_private_memory_entry_probe.c` reproduces that policy and size on
its own unlinked file, with both clean and privately dirtied controls. It does
not reproduce the original address or file contents, or backboardd's uncaptured
reconnect tuple. A successful backend must share private contents, retain source
writes after a protection change, and survive source and port release.

No correct private-file backend was implemented or released in this dispatch.
The truthful 46 remains. Reopening the file exposes clean backing instead of
private dirty pages. A detached copy is not SHARE. XNU
`osfmk/vm/vm_memory_entry.c:742-751` extracts with copy FALSE;
`osfmk/vm/vm_map.c:18314-18321,18505-18546` shadows where needed and marks
both source and extracted object shared. The existing Darling remap composition
in `duct-tape/src/memory.c:905-917` explicitly documents its lost-write race
between copying pages and replacing the source. Reusing it would also require
preserving the original private mapping's fork inheritance. The accepted client
barrier serializes VM calls, not arbitrary stores. These are missing backend
mechanisms, not grounds to invent a successful port. There is no new server
patch or cleared original blocker for this result.

The owned live environment is now `xsim-native`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-file-private-entry-v43-prefix`,
overlay `ios26-file-private-entry-v43-overlay`. Only this container was installed
or restarted. It received the existing accepted frozen provider `01272243`;
all ten live production hashes match. Server 602/start 1887908, ELF `16698759`,
survives all final controls without a restart. No production bytes differ from
accepted v42. The first server retained a root-inaccessible FUSE mount; the
recorded mount correction and same-prefix restart precede the successful gates.
Its failed loader-only runs are retained separately.

The host probe returns truthful 46 for both clean and dirty controls in 0.256 s;
the original platform-7 closure does likewise in 24.834 s. The dirty source's
first byte is 0x33 while the underlying file still contains 0x22. These are
measured refusals, not successful memory-entry gates. All 18 baseline component
gates pass in 451.210 s, BANK ends at 111 created/111 released/0 live in
2.715 s, and the exact OOL control preserves 24,576 bytes in 24.241 s on that
same server. `python3 -m unittest discover -s tests` passes all 163 tests in
17.015 s, command wall time 17.180 s.

Frozen diagnostic package
`.cache/large/native-file-private-entry-v43-diagnostic-r2/snapshot.json`, SHA
`2fe55da43bec15b857401dd6a5790955392f346d585481c336a00f239b192696`,
contains 195 read-only payloads and passes the snapshot verifier. It includes
the unchanged accepted provider, both diagnostic binaries and source, exact
commands, exits, output, timing, original-image hashes, same-server controls,
the observed bootstrap note and XNU source evidence. Its metadata explicitly
sets `backend_implemented=false` and `backend_success=false`. The first frozen
package omitted the explicit unchanged-Apple-runtime field and was rejected;
the metadata-only successor preserves that failed verification. No production
file changed and no component gate was repeated for this packaging correction.
Post-freeze probe and live-hash results are in
`.cache/evidence/native-file-private-entry-v43/final-live.json`. No original
blocker, metrics count or Simulator acceptance check advances.

## Original logd null fileport validation

Frozen original capture `bootstrap-v41-original-passage-capture-v1`, SHA
`d3cbaeb5`, proves the first backboardd entry, all six original logd
maximum-read/write allocations and two original client named-entry maps pass.
The next logd fault is our facade's legacy `_lkm_call` trap for
`fileport_makefd(MACH_PORT_NULL)`, not an Apple fault instruction. Captured
stack arguments independently identify syscall431, legacy request4159 and
port0. The private deleted Logging/.plist-cache entry46 was tolerated and
remains unsupported.

The correction returns XNU EINVAL22 for null/dead names through the existing
public wrappers and ENOTSUP45 for other names, without inventing a descriptor.
Host/platform-7 public call controls and real-right preservation pass alongside
memory-entry and maximum-read/write controls. Read-only XNU
`bsd/kern/kern_descrip.c:5984-5987,6035-6049` defines the invalid-name result. Exact
source, measurements and limits are in [memory-entry notes](memory-entry-progress.md).
Original readiness and all four GUI acceptance checks remain unverified.

Bootstrap-ready accepted component
`native-fileport-null-provider-v42-complete/snapshot.json`, SHA `01272243`,
has 126 verified read-only payloads and all ten production hashes equal
accepted component `79630a24` and measured candidate `618a067e`. All 18 gates pass in 417.019 s,
BANK 111/111/0 in 2.301 s, exact OOL 24,576 bytes in 20.195 s and all 159
tests in 15.175 s. Final frozen probes and all ten live hashes pass on
`xsim-native-aux`, prefix `native-fileport-null-v42-r2-prefix`, overlay
`ios26-fileport-null-v42-r2-overlay`, server 3780/start 873790 with the
unchanged server ELF `16698759`. Evidence is
`.cache/evidence/native-fileport-null-v42/`. A metadata-only correction adds
the omitted provenance files; exact bootstrap/display guards now pass, without
changing any production bytes or repeating gates. Bootstrap's rejected package
started no original process. Original replay remains separate.

## Accepted real memory-entry and read/write allocation components

Frozen `native-named-entry-max-rw-provider-v41/snapshot.json`, SHA `7540acf7`,
contains 178 verified read-only payloads. Real self-task named entries share
the existing Linux backing without copying pages. Original logd's exact
maximum-read/write tuple has an actual NOEXEC backing, confirmed through
fstatfs, with Linux itself denying executable upgrades. Local extraction,
VM operations and fork share a recursive PID/TID barrier with exact signal
mask restoration. Per-map server barriers serialize remote VM mutation;
named aliases retain their protection ceilings and retire server policy
through actual MIG removal. Unsupported policies retain truthful errors.
The measured original firehose request site is libdispatch `+0x29dae`.

Both host and original platform-7 closures pass exact allocation/entry
requests, shared contents, protection controls, 40 source/port/mapping
lifetimes, 140 output-copyout rollback controls, actual fork absence and
500 concurrent source replacements. The host second-task right handoff
passes. The platform-7 handoff remains unavailable and reports 0 truthfully.
Independent review accepts the rollback correction; forced MADV_DONTFORK
failure is source-reviewed rather than separately forced live. Maximum-ALL
source aliases enforce EXEC ceilings through the Darwin protection entries;
raw Linux calls bypass that Darwin policy. Maximum-read/write backing and
its read alias deny EXEC in Linux itself.

All 18 component regressions pass in 440.283 s, BANK 111/111/0 in 2.316 s,
exact 24,576-byte OOL copyout in 28.050 s, and all 159 repository tests pass.
Final frozen-provider probes pass in 0.466 and 0.233 s and verify all ten live
production hashes. Server 2767/start 659129 remains alive with ELF `16698759`.
The owned prefix is `native-named-entry-max-rw-v41-r2-prefix`, and overlay
`ios26-named-entry-max-rw-v41-r2-overlay`, under `.cache/large`.

The host facade and adapters are `33a24621`, `b536eace` and `0b9d90f8`.
Mldr, host launchd, pthread, platform, Simulator bridge and the 256-byte loader
`d4d4ccae` retain their prior bytes. Production is identical to measured
candidate `3874d968`, so an existing installation of it retains its prefix.
Frozen live evidence is `native-named-entry-max-rw-v41-capture-v1/snapshot.json`,
SHA `6f0dd8a1`, with 98 verified read-only payloads. See
[memory-entry notes](memory-entry-progress.md) for exact contracts, full
provenance, preparatory failures and limitations. The original corrected
replay is separate; no original readiness or GUI acceptance is claimed.

## Actual firehose memory-port fault and required capture tuple

Bootstrap's frozen `bootstrap-v39-sigill-fault-capture-v1`, SHA `1a87ecf3`,
on accepted provider `6aa07b00` with the kernel's measured fault observer
`7428ad24` records the real SIGILL as a SignalEvent on original backboardd
7014/guest 636 at 09:24:40.644 UTC. RIP `0x7c43f627c040` is libdispatch
`vm+0x3a040`, a deliberate ud2 crash stub. RAX and RDI hold 46 and RCX points
to Apple's own string "BUG IN CLIENT OF LIBDISPATCH: Unable to make memory
port". Frames run from the stub through libdispatch `+0x2a452`, `+0x29049`,
`+0x29333` and `+0x29357`, called from libsystem_trace `+0x6f10` inside the
dyld_sim initializer chain. The complete causal chain is established: the
anonymous map fix and metadata init pass, then firehose buffer creation
fails to make the memory port, receives the truthful KERN_NOT_SUPPORTED 46,
and Apple's DISPATCH_CLIENT_CRASH executes ud2, killing backboardd,
runningboardd and logd during startup. This is a deliberate client crash,
not a graceful branch.

The fault record retains crash state rather than the request tuple. Its
argument registers already contain the error and crash string. An earlier
offline inference selected libdispatch `+0x2a40f`; the later original hardware
capture proved that this is a firehose push call and is not the request.
The actual request is the call at `+0x29dae`, with return `+0x29db3`, inside
`_firehose_client_reconnect`. Frozen capture `b1a991dc` establishes the complete
same-thread tuple and the later SIGILL. The corrected implementation and live
controls above use that measured tuple.

The server-side building blocks for the real backend already exist in
`duct-tape/src/memory.c` of the pinned server sources: memfd shared
descriptors (lines 99-124), per-map RB-tree shared entries (lines 67-155,
186-205) and the `mach_vm_remap_external_shared` composition using
`task_get_memory_region_info`, `copyinmap` and `task_map_file` (lines
819-959). XNU SHARE semantics require `vm_map_copy_extract` with
`copy=FALSE`, `VM_INHERIT_SHARE` (`osfmk/vm/vm_memory_entry.c:742-751`) with
the entry list and requested protection retained at lines 848-860. The
documented lost-write race in the existing remap composition must be
addressed before any shared-content claim; a narrow firehose-only backend
must still preserve object/capability lifetime and fork/exec inheritance
truthfully, not fake them.

## Original logging allocation and metadata initialization pass

Frozen bootstrap capture `bootstrap-v39-warm-firehose-passage-capture-v1`,
SHA `2cb9966b`, records actual backboardd 2758/start 1100791 on accepted
provider `6aa07b00` with the unchanged 256-byte loader. The original
libdispatch `c8916ca8` issues the same 262,144-byte anonymous mapping request
that previously returned 46. It now returns 0 with real zero-filled backing
at `0x72e4c4e2b000`. Port construction returns 0, and firehose allocation
returns that nonnull address. Original libsystem_trace `7af6b340` receives
the correct metadata pointer, passes the previously faulting store and
returns to its original callback caller. The hardware observer exits 0 in
34.835 seconds. Independent frozen review is
`native-v39-original-passage-review-v1/snapshot.json`, SHA `cf659421`.
This clears one original allocation and metadata blocker. It does not
establish daemon readiness, SpringBoard main or any GUI acceptance check.

This is a controlled warm comparison. The original launchd log records the
system-logger socket bind failing with EADDRINUSE 48 against the retained
socket path, as in the earlier causal baseline. The first v39 cold replay
instead blocked in libXPC before the allocation. Its timed-out observer had
no causal site hits and supplied no mapping proof. Frozen strict observer
`native-v39-strict-observer-v1`, SHA `032dfddb`, checks the actual hardware
breakpoint event, exact PC and same-thread call/return history before
reading results or rotating sites. Timeout SIGINT is explicitly incomplete.

The next measured failure is SIGILL during startup. The observed original
backboardd exits at 09:04:15.784 UTC after metadata passage; its respawn
exits with SIGILL at 09:05:39.606. RunningBoard and logd also report SIGILL.
All precede unload at 09:05:46.718, so these are not shutdown-only faults.
No exact fault instruction or cause is established. Frozen read-only review
`native-v39-original-next-failure-review-v1`, SHA `b8ee3c8d`, retains the
timestamps and earlier logd notification-reply wait and SpringBoard loader
sample. The complete run exits 0 in 266.304 seconds and unload returns 0
in 20.412 seconds, but notifyd still requires SIGKILL after the bounded
cleanup. Server 33/start 990777 survives. All four acceptance checks remain
open. The strict successor `native-v39-fault-observer-v2`, SHA `de0ecab7`,
is prepared to retain the next real signal after metadata passage.

## Original logging allocation and a bounded anonymous mapping backend

Bootstrap's frozen original capture `bootstrap-v38-trace-firehose-causal-capture-v1`,
SHA `8a65aca0`, observes the actual backboardd request. Original libdispatch
`c8916ca8` calls `mach_vm_map` with size 262,144, address hint 4096, flags
`0x4e000003`, object and offset zero, no copy, current protection 3, maximum 7
and inheritance 2. Result 46 leaves the hint unchanged. Firehose allocation
returns null. The original caller adds 2048 and invokes trace metadata
initialization with pointer `0x800`; its store faults at `0x808`.

An earlier frozen derivative `native-original-trace-metadata-capture-v2`,
SHA `be99d503`, maps three actual startup faults to original libsystem_trace
`7af6b340`, VM offset `0x71c3`, `_os_trace_metadata_init+0x98`. The four-site
original observation then proves the pointer is already wrong on entry.
The process-info query returns 56 and preserves RBX. Its exact 56-byte output
matches read-only XNU `bsd/sys/proc_info_private.h:45-55` and
`bsd/kern/proc_info.c:2224-2231`. No process-info change is warranted. The
separate warm libunwind fault occurred after unload and is not a startup cause.

The owned auxiliary baseline `native-anonymous-vm-map-baseline-capture-v1`,
SHA `a66d20de`, reproduces result 46 and unchanged output for inheritance 2.
The corresponding inheritance-1 requests allocate real pages and deallocate
normally. These controls identify the wrapper's different paths; they do not
establish purgeability semantics for the existing inheritance-1 implementation.

The new self-task path uses real Linux anonymous mmap with the requested
current protection and MADV_DONTFORK. It accepts anonymous ANYWHERE mappings
with no copy or mask, inheritance NONE and maximum ALL. Other tasks, objects
and unsupported policies retain truthful unsupported results. A bounded
registry records distinct initially nonvolatile allocations. GET reports that
state; transitions without a reclamation backend return 46 without changing
the caller's state. Whole-object Mach deallocation and successful public
munmap or mmap replacement retire the record. The checked actual fork entry
holds the same lock across clone, covering direct vfork and spawn aliases.

This follows read-only XNU `osfmk/mach/vm_inherit.h:85-87`,
`osfmk/mach/vm_statistics.h:277-278,867`, and
`osfmk/vm/vm_map.c:3322-3383`. Purgeable allocations start NONVOLATILE and
remain distinct. No volatile transition, reclamation queue or ledger support
is claimed. The maximum-protection subset avoids advertising an unavailable
restriction on subsequent protection changes.

Corrected provisional snapshot `807ff309` passes the exact tuple and lifecycle
control on host in 0.222 s and through the original platform-7 closure in
19.588 s. All 262,144 bytes begin zero. Real sentinels, initial state, unsupported
state change, child mapping absence and parent contents pass. Across 140
lifecycles, actual Mach deallocation and public munmap leave no tracked object.
A failed MAP_FIXED request preserves the selected backing and state; a
successful replacement has new zero-filled backing and no stale purgeable
record. Invalid pointers return 1, including read-only output copyout rollback.

The first candidate's review found a fork race between mmap and DONTFORK and
stale records after MAP_FIXED replacement. It was not accepted. The corrected
provider coordinates the actual fork and mapping entries. A hardware-only
forced interleaving holds the allocator after actual mmap, runs a second real
thread into a failed fork-lock CAS before clone, then observes MADV_DONTFORK
return 0 and actual `rw-p`/`dc` mapping flags. After deleting all breakpoints,
the actual child has no mapping and is reaped. Parent sentinels and state
remain intact, and actual deallocation succeeds. The parent and debugger exit
0. Evidence is `.cache/evidence/native-anonymous-vm-v39/forced-fork-commands.json`.
Display independently reviewed both corrections and the measured controls.

Accepted `native-anonymous-vm-provider-v39/snapshot.json`, SHA
`6aa07b00c7255e0c38c664e63a89ae1a8cffaa474eed4f383aca6f601cce2159`, contains
86 verified read-only payloads. Corrected all 18 gates pass in 406.512 s,
BANK lifetime in 2.293 s and exact OOL copyout in 19.779 s. All 159 repository
tests pass in 14.775 s. Auxiliary server 3549/start 915848 survives with hash
`44e99f6d`. The current owned prefix is `native-anonymous-vm-v39-r2-prefix`,
with overlay `ios26-anonymous-vm-v39-r2-overlay` under `.cache/large`.

Only the host kernel facade and host/Simulator native adapters change from
the previous accepted provider. Their hashes are `1b9b9468`, `1351a6fd` and
`4d3641df`. Server, mldr, host launchd, pthread, platform and loader remain
identical. Loader `d4d4ccae` retains its 256-byte signature-read implementation.
The accepted snapshot has identical production bytes to corrected provisional
`807ff309`, so the owned prefix is reused. Bootstrap received this complete
handoff for the controlled original replay described above. All four
Simulator GUI acceptance checks remain unverified.
Frozen live evidence is `native-anonymous-vm-v39-capture-v1/snapshot.json`,
SHA `d50054d11542d8518df1caa5dcf994acd9f04b37527b38a60707a1e3e1cc2a95`,
with 91 verified read-only payloads, including failed preparatory observations
and their qualifications.

Display also independently reproduces the prior trace-free spawn fix with the
unchanged production display handoff and original ephemeral stderr pipe.
Frozen `display-v38-tracefree-bridge-capture-v1`, SHA `85dbd5b1`, contains 51
verified payloads. Manager list and the complete CALayer/IOSurface/SFB bridge
pass, including all 256 pixels, HID mask 7, fences and cleanup. The probe exits
0 in 23.726 s; server 47/start 715157 survives and its next Mach request exits
0 in 0.223 s. This is a component result, with all GUI acceptance still open.

## Trace-free spawn provider and original S2C passage

Accepted `.cache/large/native-spawnattr-stderr-provider-v38/snapshot.json`, SHA
`470b21d7416018cd0530a687710338247e688487052e8039e965d4b9d10e2039`, contains
79 verified read-only payloads. Only the host and Simulator `libxsim_kernel`
adapters change from the measured v37 provider. Their new hashes are
`cb200ce0` and `b3dafab1`. Server `44e99f6d`, loader, host launchd, dyld,
pthread and platform bytes remain identical. The current owned auxiliary
prefix is `native-spawnattr-stderr-v38-prefix`, with overlay
`ios26-spawnattr-stderr-v38-overlay`, under `.cache/large`.

Display's frozen cause capture `c50ac545` records the real per-user host
launchd writing our optional spawn-attribute diagnostic to inherited stderr,
receiving EPIPE, and dying by SIGPIPE. The native adapter now contains no such
write or diagnostic. The builder rejects the retired `--spawnattr-trace` option.
Attribute storage and policy errors retain their previous implementation.
No signal handler, signal mask or global signal policy changes.

Evidence `.cache/evidence/native-spawnattr-stderr-v38/` pins the unchanged
probe `d09644ef`. On the old provider, its setter, real-spawn and ordinary-write
cases each retain raw Linux status 13. On the new provider, the setter exits 0
in 0.207 s with errno 247, policy bytes and signal disposition/mask preserved.
Real public spawn executes `/usr/bin/true`, reaps status 0 and exits 0 in 0.271 s.
The separate ordinary broken-pipe write still dies by SIGPIPE, raw status 13.
This preserves the real broken-pipe behavior described by the user's read-only
XNU `bsd/kern/sys_pipe.c:933-936` and `bsd/kern/sys_generic.c:601-605`.

The same frozen managed-context launcher that timed out in 63.056 s on v37
now lists its actual per-user manager's jobs in 0.580 s. All 18 component gates
pass in 500.947 s, BANK creates and releases 111 vouchers with zero live records
in 3.712 s, and the exact 24,576-byte OOL control passes in 20.828 s. Server
PID 1973, start time 652605, survives all gates with unchanged executable hash.
All 159 repository tests pass in 14.742 s. The accepted snapshot has identical
production bytes to provisional `51a2c534`, so the owned prefix is reused.
The other owners received the frozen handoff for independent replay.

Separately, independent original-runtime review
`native-v37-original-s2c-review-capture-v1/snapshot.json`, SHA `e33c621f`, pins
original launchd_sim `8ec3fd55`, parent PID 132/start 585432, and v37 server
`44e99f6d`. Two real async receive exchanges hand impersonation back, complete
interrupt-enter, S2C reply and interrupt-exit, map and copy out 24,576 and 61,440
bytes, then resume the original client and complete its next RPC. The warm
run's stale logger pathname returns EADDRINUSE 48, unlike the cold queued-log
wait. That condition is explicit and is not a logging fix. Original payload
contents were not compared; full daemon lifecycle and GUI acceptance remain
unverified. Bootstrap records the corresponding original gate and cleanup.

## Public port-set readiness control

Frozen `native-portset-readiness-capture-v1/snapshot.json`, SHA `6d3fa1b1`,
contains ten verified read-only payloads. Source-owned host control
`native/mach_portset_readiness_probe.c` exits 0 in 0.344 s on the same v37
server. A message queued before registration and a message sent after a real
100 ms wait both produce non-consuming EVFILT_MACHPORT readiness with the
actual member name in `data`. Public receive status retains one queued message.
Removing the member leaves that message queued, the empty set polls idle, and
an ordinary Mach receive then obtains the exact original payload. Both cases
clean up normally. The same control passes on v38 in 0.364 s. The Simulator
variant compiles but was not run.

This bounded result matches the read-only XNU
`osfmk/ipc/ipc_pset.c:1020-1032` and `:1064-1070` non-consuming filter path.
It does not establish every port-set race. Display's actual stalled context
port had no demand-set membership because its host child repeatedly died by
SIGPIPE, which led to the measured diagnostic correction above.

## Verified v37 component handoff and same-prefix control

The metadata-only successor
`.cache/large/native-s2c-wake-identity-v37-components-v1/snapshot.json`, SHA
`47de74492eac43f7c82e3bc1e7111a5c3ec745a97a613e226807dbcab73afc05`, contains
26 verified read-only payloads. Its ten production hashes match provisional
`fdf4c805` exactly. It records the existing all18, BANK and OOL component passes
without changing the provisional snapshot or implying original-runtime acceptance.
The original bootstrap replay and final provider release remain pending.

Fresh measured control `.cache/evidence/native-v37-continuation/summary.json`
reuses the current auxiliary prefix and server PID 815, start time 341653,
SHA `44e99f6d`. The unchanged fixture `f6b7fdaa`, hashed before and after,
receives both descriptors and all 24,576 exact OOL bytes, exits 0 in 20.396 s,
and leaves that server alive.
`commands.json` records every command, exit code, stdout/stderr and elapsed time;
`provenance.json` pins the original Apple image SHA and prior measured hash record.
Frozen capture `native-v37-continuation-capture-v1/snapshot.json`, SHA
`316c5eab711a9c8df0663b1a84b81750bfcfd8268a7bd1915bd23455082ccb49`,
retains these records and both measurement and packaging scripts.
An explicit-DPREFIX shutdown retires the leftover v35 prefix in 0.039 s, leaving
only the v37 server live in `xsim-native-aux`. No provider changes or new prefix
are involved. Accepted `xsim-native` and the other owners' domains are untouched.

## Measured S2C wake identity and the v37 impersonation handoff

Frozen capture `native-s2c-wake-identity-v37-capture-v1/snapshot.json`, SHA
`62504e918c4ccac9712a6958c0d22d79939f56fe0ba5f8eaf0cb034b6660350d`, holds 56
read-only payloads: every command with exit code, output and elapsed time, the
v35 and v37 server logs at `DSERVER_LOG_LEVEL=debug`, two gdb captures of the
live stall, the control records and the all18/BANK records. The original Apple
image was rehashed for this run: `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`
in 209.2 s. The fixture is the unchanged `probe-sim` `f6b7fdaa`, hashed before
and after each control.

Answer to the dispatch question: yes, both sides use the same semaphore object,
and the duct-tape layer wakes the wrong microthread. On the v35 server
`08626d98` (pid 609/start 311862, prefix `native-s2c-target-v35-prefix`) the
ordinary same-task OOL control exits 137 in 103.120 s (first run pid 303:
137/103.056 s). gdb attached five seconds after the `s2c` log line "Sending
S2C signal" reads, with zero script errors: the kernel async runner Thread
`0x5fd170c8d910` (nstid 4194304) is `_suspended=1` and `_impersonating=0x5fd170cb8880`;
its saved fiber context unwinds through `Thread::suspend` (thread.cpp:610),
`dtape_hook_thread_suspend` (server.cpp:59 via :50, the impersonation redirect),
`thread_block_parameter` (duct-tape/src/thread.c:539), `semaphore_wait_internal`
(sync_sema.c:787), `dtape_semaphore_down_simple` (semaphore.c:67),
`Thread::_s2cPerform` (thread.cpp:1036, the interrupt-enter down), `Thread::_mmap`,
`Process::allocatePages`, `vm_map_copyout_kernel_buffer`,
`ipc_kmsg_copyout_ool_descriptor`, `mach_msg_receive_results`,
`filt_machportprocess`, `dtape_kqchan_mach_port_fill` and the
`Kqchan::MachPort::_read` lambda (kqchan.cpp:393) that impersonates the client.
The runner's own XNU thread `0x5fd170c8ebd8` has state 0 and `waitq=0x0`: it is
registered nowhere. The client thread Thread `0x5fd170cb8880` (tid 680, nstid 22)
owns `_s2cInterruptEnterSemaphore` dtape `0x5fd170ca19a0`, XNU semaphore
`0x5fd170cb7160`, count -1, and the only thread on that semaphore's waitq
`0x5fd170cb7170` is the client's own XNU thread `0x73c1e0024668` (state TH_WAIT,
`waitq=0x5fd170cb7170`). The identity comes from `dtape_hook_current_thread`
(server.cpp:79-88), which substitutes the impersonated thread; `thread_unblock`
(duct-tape/src/thread.c:557-578) then resumes that waiter's context, and
`Thread::resume()` (thread.cpp:646-654) returns at once because the client Thread
is not suspended. XNU registers `current_thread()` as the waiter with count -1
(`osfmk/kern/sync_sema.c:661-700`) and keeps -1 after a successful wakeup
(`:339-401`), which is the "both -1" bootstrap reads when a sibling launchd_sim
thread answers call 24.

In this one-thread control the client never reaches call 24: the impersonation
also defers the impersonated thread (`Thread::impersonate` thread.cpp:706-735,
`doWork` thread.cpp:402-406). The log shows "Received call #14
(dserver_callnum_interrupt_enter)" followed by "680(22): execution was deferred";
gdb reads `_deferralState=DeferredPending`, `_pendingCall` = that call,
`_running=1`, exit semaphore count 0, and the client thread sits in `recvfrom`
inside the SIGRTMIN+1 handler (sigexc.c:195 sends interrupt_enter before :227
s2c_perform). v36 changed only the wait identity and therefore still stalled;
its later panic was the destroyed semaphore returning KERN_TERMINATED
(`sync_sema.c:140-190`, `:605-620`) at client death.

Patch `native/patches/darlingserver-s2c-impersonation-handoff-v37.patch`, SHA
`1b8d958612b4a99a6bdc1b1c4e5fd9d37d8b0bc814ec7d5e41eed77600a5bcd8`, 102 lines
over the v35 tree: `_s2cPerform` hands the executor's impersonation back for the
S2C exchange (the runner waits as itself and the client thread is undeferred) and
takes it back before the interrupt-exit up, so the client stays deferred while
the runner finishes the receive; `_pickS2CThread` prefers the impersonated
receiver, which is the thread XNU copies out from (`osfmk/ipc/mach_msg.c:279-294`,
`osfmk/ipc/ipc_kmsg.c:3803-3874`); `dtape_semaphore_down` ends a wait whose
semaphore was destroyed as interrupted instead of panicking. Build
`native-s2c-wake-identity-v37-server-build1` (16.1 s) gives server
`44e99f6d2730c7180ab694d5c63cb9ab04ff99ea7996499e5ed5782155407aec`. Provisional
`native-s2c-wake-identity-v37-provisional`, snapshot SHA
`fdf4c80576c4ff845806125c298442de88f64ff45a23dd64fd59348e9e7ac25d`, changes only
the server among the ten v35 production files.

Measured on `xsim-native-aux`, new prefix `native-s2c-wake-identity-v37-prefix`,
overlay `ios26-s2c-wake-identity-v37-overlay`, server 815/start 341653 with debug
logging: the same OOL control exits 0 in 19.894 s with
`complex_ool_exact=1 descriptors=2 bytes=24576`; the log shows "handing back
impersonation", call #14, call #24, "Got green light", "Received S2C reply",
"taking back impersonation", `_mmap returned ... errno_result=0`, call #15.
Inline reception passes 0/20.157 s; all18 passes 402.167 s with 18 of 18 gates
on the same server; BANK passes 2.346 s with 111 created, 111 released, 0 live;
server identity and SHA are unchanged before and after. 159 repository tests
pass in 14.301 s. This is a component result: no original launchd_sim replay,
Simulator boot, SpringBoard frame or GUI is claimed.

## Archived unfinished Caller copyout gate work

The unchanged `native/mach_ool_ready_thread_probe.c` (SHA `4cff8cd2`) is
preserved as unfinished, unreviewed, unbuilt and unrun source after the task
was stopped. The retained v35 selector patch (SHA `f7ebeabe`) is also committed
without changing its bytes. These are inactive artifacts; archiving them does
not change the default builder, installed providers, runtime gates or metrics.

## Recovery audit after the stopped follow-up

Frozen read-only audit `native-private-wait-v36-recovery-audit-v1/snapshot.json`,
SHA `1de388d6c07ffb17a8f0ab4b9cf5bb3796a7d079ddfc0c532bd5998cfce62bcd`,
contains eight verified read-only payloads. At base commit `b214261`,
`xsim-native-aux` remains running with host init 979088 and OOMKilled=false.
Exact server 49/start 2838530 remains Z/raw Linux wait 13/TracerPid 0, with one
terminal leader thread. Docker top omits this zombie; direct read-only stat
and status establish it remains unreaped. Known tracer 214 is absent, and no
active debugger, tracer, control, timeout or server appears in the container
process listing. Existing records retain control 137/105.049s and tracer 0/105.613s.

The audit verifies trace capture `4cfeb36d` with 47 read-only payloads, failure
capture `b721c2a9` with 74, and independent source review `10edfdfd` with 18.
The panic occurs 103.051s after control start, near the configured 100+3s bound.
It proves that run's terminal panic-write/EPIPE/SIGPIPE path, not the cause of
the initial receive stall. The timeout signal dispatch, raw semaphore return
and actual waiter remain unmeasured. The saved 159-test result is the earlier
Python unit suite only; 15.967s comes from unittest stderr, not an independently
timed outer wall clock. No test, component control or regression was rerun.

The follow-up server diagnostic was stopped by the automated cybersecurity
filter. This audit neither prepares nor retries it. It performs no debugger
attach, control execution, source patch, server/container/prefix recovery or
Apple mutation. It changes no runtime gate or Simulator acceptance result;
candidate `9d5ae369` remains HOLD and the existing v35 patch is untouched.

## Measured panic stdout EPIPE and server SIGPIPE

Frozen `native-private-wait-v36-io-trace-capture-v1/snapshot.json`, SHA
`4cfeb36dfe7229d54e76e91b9c9b70c79b955916365a34feaaa9b3937c69d825`,
contains 47 verified read-only payloads. One ordinary same-task OOL control runs
under passive server-only strace. It exits137 in105.049s after registration and
send, with no receive completion. No provider or source changes occur.

The actual trace identifies TID65 at epoch1792157180.856682 writing138 bytes to
fd1, `pipe:[6116843]`. Its text begins `darlingserver duct-tape panic:` followed
by `Failed to lower up-count of duct-taped XNU semaphore`. The write returns-1
EPIPE. The next recorded signal is SIGPIPE with si_code SI_USER, si_pid49 and
si_uid0, and both server TIDs terminate. A before-control descriptor snapshot
maps stdout to that exact pipe; stderr is the distinct pipe6116844. The last
recorded channel sendmmsg succeeds. This qualifies the immediate death path in
this run as a panic stdout write to a broken pipe. It does not establish that
the preceding untraced server4397 died through the same path.

Exact candidate `duct-tape/src/semaphore.c:54-63` maps semaphore_wait results
other than KERN_SUCCESS and KERN_ABORTED to a generic error. Its simple wrapper
panics in that error case at `:73`. `duct-tape/src/stubs.c:79-86` prints the panic
to stdout and flushes before aborting. The actual kernel result, semaphore,
caller stack and reason for that error remain unmeasured. Guard execution and
actual waiter/selected-thread identity also remain unproved. The panic write
occurs103.051s after the control command starts and1.998s before its wrapper
returns. The configured bound is100+3s; the timeout's own signal dispatch was
not traced. No global signal-policy or transport correction is justified by
this result.

The exact current fixture is `f6b7fdaa`, source `01ad3f19`, independently
qualified for argc2 with the lone `complex` argument. That path uses same-task
allocation and ordinary kevent64 reception; it selects neither the handle nor
RPC branch. Read-only SHA, inode, size and timestamp records immediately before
and after this run match. This newly pinned interval does not repair the missing
fixture hashes in the earlier four controls described below.

Preparatory plan `04c385cf` refuses its inherited probe pin before any live
operation. The next attempt refuses a missing container Python interpreter.
Host Python with existing container tools then verifies the portable metadata
helper against actual processes. Standard same-prefix startup next exits1 with
`Cannot open mnt namespace file`. Exact old server4397 and init4412 are zombies;
the old init namespace is absent. Authorized recovery stops/starts only
`xsim-native-aux` and remounts the same Apple image read-only. The same prefix,
overlay, provider `9d5ae369` and ELF `dacee2c1` remain. All partial handles and
preparatory refusals are retained; none runs an OOL control.

Final portable/recovery plan `889a63a1` starts server49/start2838530 through the
original explicit-DPREFIX startup command and capture-pipe behavior. Both TIDs49
and65 attach to strace214 before the single control; the current fixture pin,
tracer aliveness and remaining-budget guards pass. Tracer exits0 in105.613s.
Final raw server stat is Z/start2838530/exit_code13 with TracerPid0 and an empty
server log. No debugger or simultaneous observer is used. All original Apple
bytes, accepted xsim-native, bootstrap and display domains remain unchanged.
No all18/BANK expansion or redundant repository test run occurs; the prior159
Python tests remain the only repository result. This is measured I/O evidence,
not OOL completion, provider acceptance, original replay or a Simulator GUI.

## Measured private S2C wait-identity candidate failure

Frozen evidence-only `native-private-wait-v36-failure-capture-v2/snapshot.json`,
SHA `b721c2a917de81057c2a90a160b7d8418170b33079a1a17ff7c8d1298597a9a7`,
contains 74 verified read-only payloads. It preserves exact command records,
source bytes, build provenance, the internal candidate and the measured failure.
Its v1 predecessor omitted the top manifest's explicit Apple-preservation field;
v2 corrects that metadata while preserving every payload byte. Neither capture
is an accepted provider handoff.

The three-file source patch `15f1966e` is retained as an inactive failed-experiment
artifact. The default server builder uses an explicit patch list and does not
include or discover this patch. It was independently reviewed before build.
Frozen source review `a22bf4b9` permits compile and ordinary controlled validation.
The patch appends a default-false flag to the executing Thread and uses a
previous-value RAII guard only around the three private `_s2cPerform` semaphore
downs. It retains the executor across suspension and restores state on return or
C++ exception. Only the current-thread hook bypasses impersonation inside those
waits. The logical impersonation reference, deferral lease, current-task hook,
private posts, Call24 and global suspend/resume paths remain unchanged. The
compiled old Thread member layouts match exactly; the flag is at offset3440,
and total size changes from3440 to3448.

Build server SHA is
`dacee2c19a41de61cfd7c1d87d91fe8e239d9e1a5c16e867ed28280108db0970`.
Every v35 source revision, support input, wrapper and patch hash is preserved,
with only the reviewed wait patch appended. The untracked v35 selector patch
`f7ebeabe` remains intact. Internal candidate `9d5ae369` contains 24 verified
read-only payloads, including the required host-launchd provenance `d35c1252`.
Only darlingserver differs among its ten production files from provisional v35
`da255168`. This internal candidate is held from bootstrap replay and release.

Before installation, the ordinary same-task command on v35 passes
inline receive0 in32.919s, then complex OOL reception times out137 in103.053s
following actual registration and send. The new provider set is installed only
in owned `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-private-wait-v36-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-private-wait-v36-overlay`. The prior v35 server
is shut down first; its prefix and provider remain preserved. Darwin true exits0
in3.522s. New server4397/start2658067 runs the candidate. Inline receive passes0
in20.500s. The same one-thread OOL command still times out137 in103.188s after
registration and send. No new RPC, cross-task allocation, task-for-pid memory
probe or original-runtime replay is used. No OOL completion or causal correction
is established.

Later pre-start validation finds that these four control records inherited the
historical probe SHA `d0078364` without hashing the actual executable at run
time. Their exact fixture bytes are therefore unproved; they cannot establish
a controlled same-binary comparison. Commands, observed output, exits, elapsed
times and recorded server identities remain retained. Frozen provenance
correction `native-private-wait-v36-probe-provenance-qualification-v1`, SHA
`1107570c`, preserves the current executable `f6b7fdaa`, matching build record
and source `01ad3f19`. The file timestamp predates the runs, but that only
supports an inference of unchanged bytes. It does not repair the missing
contemporaneous hash. The subsequent passive trace plan `04c385cf` refuses at
this stale pin before any server start, tracer attachment or control. Its
partial handle and frozen plan remain preserved.

The subsequent all18 and BANK supervisors stop in preflight because server4397
is already a zombie with the same starttime and raw process exit_code13. This
records termination by signal13, SIGPIPE. The exact send path, wake sequence and
causal relation to the candidate remain unproved. The server log is empty.
No substantive regression gate or BANK operation runs, and no retry/restart is
performed. Independent retained-output review `native-private-wait-v36-failure-source-review-v1`,
SHA `f1d7fd32`, returns NO-GO for original replay and release. Its 18 read-only
payloads retain the narrow static review. Probe stdout does not establish guard execution, actual waiter
identity or the selection shape. Source alone exposes several possible SIGPIPE
sources, including socket message flushing, a reply-notification pipe and stderr
logging. No retained syscall, descriptor or siginfo evidence selects among them
or excludes an externally delivered signal. All159 repository tests pass in15.967s. That Python result does not
establish server preservation. The accepted `xsim-native`, bootstrap and display
domains remain untouched.

The user's read-only XNU `osfmk/kern/sync_sema.c:687` assigns sentinel count-1,
and `:689-697` registers the supplied actual waiter in the semaphore waitq.
This contract supports selecting an executor identity for a private wait; it
does not prove the candidate resolves the original captured startup stall.
Original daemon lifecycle, functional hosts and all four Simulator acceptance
checks remain unverified.

## Provisional v35 original-startup experiment scope

Frozen scope `native-s2c-target-v35-provisional-original-replay-scope-v1`, SHA
`b359afe1eeae0a3a1c2b062df6c6799c0bf5672a59e4406af4c523cd74abaaaf`,
contains four verified read-only payloads. Read-only provenance inspection
revalidates accepted v32 `dedb41ca`, candidate `fe53b0c3` and recovery `787ca17c`,
including every file hash, mode and complete file inventory. Nine of ten
candidate production files equal accepted v32 exactly. Only darlingserver
changes, from `5f07dd3e` to `08626d98`. Its build provenance preserves every
previous source revision, support input, wrapper and patch hash, adding only
reviewed selector patch `f7ebeabe`. The recorded build output and installation
match those frozen bytes, and Apple-preservation metadata is explicit.

The internal candidate lacked the host-launchd provenance required by the
existing installer. Clean successor `native-s2c-target-v35-provisional`, SHA
`da2551686ed228b4715a2cf3c2c326970af26f655fda8c2de3cb096c567d6ab6`,
adds the exact accepted v32 `host-launchd-provenance.json`, SHA `d35c1252`, and
source-manifest/scope lineage. All 19 payloads and modes verify, the existing
host-launchd guard passes unchanged, and all ten production hashes remain
identical to internal `fe53b0c3`. Both earlier snapshots remain unchanged.

This successor can be offered for one provisional, bounded direct original
six-job startup and normal unload by `xsim-bootstrap`, using its own new prefix
and explicit DPREFIX. The existing unchanged-Apple truncate installation smoke
is included as original-executable preflight. The scope requires original image/provider hashes, exact
process identities, outputs, elapsed time and actual progress or failure. It
does not authorize the interrupted allocation validation, a reformulation of
that validation, kernel probes or GUI expansion. V32 debugger binary guards and
offsets cannot be reused against v35 without separate qualification.

This original-runtime experiment measures the next genuine startup boundary.
It is not component acceptance, final provider release or evidence for any of
the four Simulator acceptance checks. No substantive v35 lifecycle or full
regression result has appeared. Source-review lifetime and causality limits
remain unchanged. This assessment performs filesystem reads and evidence
packaging only; it changes no live environment.

## V35 selector source review and installation recovery

Frozen `native-s2c-target-v35-recovery-capture-v1/snapshot.json`, SHA
`787ca17ce67428d7709d2e5aabdf1b61f1727b12d2aa002acf6da248e282a3ff`,
contains 55 read-only payloads. It preserves the source-reviewed selector patch,
build provenance, the internal candidate, completed installation records, earlier
controls and read-only recovery. This is an incomplete experiment capture, not
a provider handoff or acceptance result.

The active auxiliary environment is `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-s2c-target-v35-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-s2c-target-v35-overlay`. Internal candidate
`fe53b0c34a7ecb793b64600d6fde8f0f157cd8dddf39730dfecdb7ad6de6d232`
contains 14 verified read-only payloads. It restores accepted v32 client bytes
and changes only the production server to SHA
`08626d98852201bba0ed504b113ca844d001686ac5186b9b5d38ddb3404d8202`.
The held v33 RPC and failed v34 receive helper are absent. Bootstrap retains
its separate unchanged v32 environment.

Source patch `f7ebeabe950608e5de804b4fff434ece6bbbf6e841e0d5f84c92350176f2a980`
filters known dead, terminating and active/pending Checkout Threads in the
existing allocation-target selector, including its current-thread path. It
retains candidate objects under the Process lock, then releases that lock before
checking Thread state. This avoids destroying a rejected last Thread reference
while holding the Process lock that its destructor needs. No Thread lock spans
an S2C wait. Source review is GO for this selection-time policy; it does not
establish safety for every death after selection or the original wait's cause.
The no-eligible path preserves the existing null result and truthful failure.

Before installation, the ordinary cross-task allocation control on the prior
server times out 137 in 73.087 seconds. Its actual live target retains a dead
Checkout worker while a live main Thread remains. A separate retained-task
control returns the actual error `0x10000003` with address 0 after target
departure and finishes cleanup, exit 0 in 21.293 seconds. That is a departed-task
control, not coverage of a live process with no eligible Thread.

The v35 server build artifact and owned installation completed. The installation
invocation of Darwin `/usr/bin/true` exits 0; no substantive v35 allocation,
lifecycle or regression result is present. Automated content-filter interruption
stopped the subsequent validation. It was not retried or rephrased. Runtime
release remains HOLD, and the uncommitted candidate patch remains at
`native/patches/darlingserver-s2c-live-target-v35.patch`.

Read-only recovery observes server 4185/start 2004433 with the exact installed
ELF above. Both server threads are sleeping and have TracerPid 0. No live probe,
debugger, stopped process or matching host build/install/control task remains.
Recovery changes no running domain. The preserved 155-test green record predates
the v35 server and does not validate it; no new suite was run for this
documentation-only closeout. Original receive completion, full lifecycle,
functional hosts and all four Simulator acceptance checks remain unverified.

## Measured normal-client receive candidate failure

Frozen `native-channel-receive-v34-failure-capture-v1/snapshot.json`, SHA
`0d22eef0472b93d1e3e8bb7a4168d7480be8ae902162b8416b0f3010adb192ff`,
contains 85 read-only payloads. This is a failed experiment capture, not a
provider handoff. Its exact source, generated decoder, preprocessed source,
internal candidate and command records remain reproducible. Only this dispatch's
three builder edits and two new source files were then removed from main.

The owned internal candidate `70674199` keeps the accepted v32 server unchanged,
SHA `5f07dd3e5810854388e44d51a2be70136683c81534d95bc1b788bca005da921a`.
It changes the private channel receive to poll its channel and existing normal
thread socket, servicing the existing S2C decoder one request at a time. It adds
no server operation. The held v33 RPC is absent from this build. Original Apple
libc and image hashes remain `a9c74bab` and `e27aaecf` in the exact records.

Ordinary inline reception passes in 20.017 seconds with the original message
and payload intact. The unchanged ordinary complex-message control times out
twice with exit 137 in 103.060 and 103.055 seconds, after actual registration and
send. Neither run proves receive completion or a provider gate. A narrow raw
trace samples `recvmsg(1023, ...)`. The second saved stack contains address
candidates for the unchanged kernel's `dserver_rpc_explicit_interrupt_enter`,
`dserver_rpc_interrupt_enter` and `sigrt_handler`. Its decoded Linux signal
context saves a two-descriptor raw poll with timeout -1 and result -EINTR.
This supports interrupted helper execution and an RT interrupt-entry wait.
A late hardware breakpoint on our helper establishes no absence of execution.

Pinned v32 `src/thread.cpp:1030-1041` sends the RT signal and waits for the
interrupt-enter semaphore before sending the S2C request at line 1063. Masking
that signal during the entire wait therefore cannot complete this protocol.
The reviewer also identified that `src/process.cpp:614-638` may choose a
thread other than the impersonated caller. The actual original allocation
destination needs its own qualified evidence; the failed component does not
establish the original UI's cause. No new server design or selected-thread
correction was installed. XNU's `osfmk/ipc/ipc_pset.c:1070-1074` requires the
Mach filter to avoid waiting, while `osfmk/ipc/ipc_kmsg.c:3874` still performs
real OOL copyout. Both citations refer to the user's read-only XNU clone.

The failed v34 run used explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-channel-receive-v34-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-channel-receive-v34-overlay`. Server
3775/starttime 1888052 survives both controls with unchanged accepted v32 ELF.
This prefix holds only the failed internal candidate and is not approved for
bootstrap use. The accepted `xsim-native` domain is untouched. All 155 repository
tests pass in 15.254 seconds. Full regressions were not run for this failed
candidate. Original UI completion, functional hosts and all four GUI acceptance
checks remain unverified.

## V33 provisional Mach-port copyout component

Evidence-only capture `native-machport-read-v33-boundary-capture-v1/snapshot.json`,
SHA `6c50ba1319711f6eb63ba91866b5eb8e6c287e287410ddeddbe44d9644f39200`,
contains 92 read-only payloads. It preserves completed component and regression
records, nine source files, build manifests and the separate provisional
22-file provider candidate `cb7baed4a642dbb20d5410d77549d855bce2fb8db7d2bc7b845754e45548d745`.
This capture is not a final release handoff.

With an explicit 32 KiB receive buffer, the v32 complex-message control times
out with exit 137 after 103.054s. The provisional v33 caller I/O RPC lets the
real caller receive loop service server-to-client allocation during copyout.
The ordinary kevent control now exits 0 in 23.234s, reports two descriptors
and verifies all 24,576 out-of-line bytes. Inline reception exits 0 in 21.966s. The probe's
`via_actual_rpc=0` records its ordinary kevent mode; the adapter uses the new
caller RPC internally. This isolates a component failure under the reproduction's
state. It does not establish the cause of the original v32 parent wait.

The existing regression supervisor finished. Exact APP_DEFAULT control passes
in 70.619s, prior v31 SETEXEC controls in 86.591s, all 18 regressions in 424.296s,
and BANK in 2.205s with 111 created, 111 released and zero live. Saved continuity
records retain server 3001/starttime 1461246, executable SHA
`7362ec50bc78514ac261b62f027a772beaa26e6f7f8d4d9fb25403e73ebddf04`,
without restart. The explicit owned aux prefix is
`/mnt/DATA/xsim-linux-cache/native-machport-read-v33-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-machport-read-v33-overlay`. The saved final
repository run passes 155 tests in 15.614s; no repeat test run was performed for
this documentation capture.

Saved records contain exact commands, exits, output, elapsed times and provider
hashes. Original Apple libc SHA is
`a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928`;
original image SHA is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
No Apple file changed. A separately preserved ordinary channel-handle control
in `native-machport-read-v33-channel-measurement-capture-v1/snapshot.json`, SHA
`59489c6cb512ac3fb470ed70b64f160e127ffd973368134aa0245a9e36c07316`,
passes in 21.141 seconds on candidate `cb7baed4`; its failed server-precheck is
also retained. Caller-identity validation and release review remain incomplete
after automated content-filter interruptions. This dispatch did not retry that
work, run the held RPC or install v33 into bootstrap.
The already-running standard regression supervisor completed independently.
There is no final reviewed v33 provider handoff or original UI replay with v33.
The measured original v32 channel-read blocker, its unknown completion cause,
functional host-service gap and all four GUI acceptance checks remain as recorded
in [bootstrap progress](bootstrap-progress.md).

## V32 measured original APP_DEFAULT spawn state

Frozen `native-app-default-provider-v32/snapshot.json`, SHA
`dedb41cadb34a55b63c5497e494e46726d8bc251dd054f75d2149f849b6d4712`, contains 352 read-only
payloads and the ten tested production files. The exact original SpringBoard
outer request (184-byte attributes, flags 0x400c, APP_DEFAULT 0x100, Darwin
role 2, clamp 0, no port actions) now creates a real child; the same control
first reproduced ENOTSUP45 on v31. Stored application type 5 remains separate
from public task role 7. Actual IPC donor/live eligibility/denap flags are 11,
with receiver false. App fork, app-to-Adaptive exec, clamp45 and failed-exec2
state/Task4 preservation pass. Scheduling promotion remains none.

The final control passes in 64.99s and the unchanged prior v31 control in
83.94s. All18 regressions and BANK111/111/0 pass on unchanged owned aux server
1837/starttime714237; 155 repository tests pass. Explicit prefix is
`/mnt/DATA/xsim-linux-cache/native-app-default-v32-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-app-default-v32-overlay`. Full source
citations, original frozen request and before/after evidence are in
[UI spawn notes](ui-spawn-state-progress.md) and
`.cache/evidence/native-app-default-v32/`. Subsequent original v32 replay
reached target mappings and the parent Mach-channel read described in
[bootstrap progress](bootstrap-progress.md). Original UI completion and all four
GUI acceptance checks remain unverified.

## V31 measured UI spawn state

Frozen accepted component `native-ui-spawn-provider-v31/snapshot.json`, SHA
`2b816bdbf5c4a20e2d854eee355d3493191875740795336c6dd092873ab52cee`,
contains 374 read-only payloads and the exact ten tested production files.
The original 184-byte SpringBoard attribute control passes real Nano apple[],
UI role 7, Task4 messages, inherited STANDARD and explicit Adaptive/STANDARD
SETEXEC. Actual IPC flags, Adaptive fork transformation, pre-mutation clamp 45
and failed-exec preservation also pass. All 18 regressions and BANK 111/111/0
pass on unchanged server 1145/starttime518175. Kernel repository discovery
passed 154 tests after review fixes. [UI spawn notes](ui-spawn-state-progress.md)
record exact scope, source citations, earlier failures and the frozen handoff.

Owned `xsim-native-aux` now uses explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-ui-spawn-v31c-prefix` and overlay
`ios26-ui-spawn-v31c-overlay`. Server SHA is
`0e6085922b6032776130c31d342afb20b8f88d96fa2ad2b8a559497a89746181`.
The accepted `xsim-native` domain is unchanged. Scheduler promotion is none;
dormant server frameworks stay inactive. The October 15 coordination decision
supersedes the historical v27 UI hold below. Original UI services and all four
Simulator GUI acceptance checks remain unverified.

## V27 scoped component handoff

**HOLD for actual UI staging.** The known ignored daemon policy needs a real
backend or truthful rejection before mutation. These completed component
results do not authorize policy-correct runtime use.

Frozen diagnostic/provisional `native-task-special-provider-v27c-diagnostic/snapshot.json`
has SHA-256
`5886e9fb2f4697057dedd278824ef240607f451e80159405d1a98eed8cd08b17`.
All 3,617 read-only payloads pass the shared verifier. Its ten production files
are byte-identical to tested candidate `307c9939` and the recorded installation.
The handoff adds saved evidence and source reviews; it requires no reinstall.

Kernel ownership remains `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-task-special-v27-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-task-special-v27-overlay`. Recorded server
3742/starttime1627192 has SHA
`9e5c15df65fe2fcc6aaa040ea6582abd9b516d2152c315c28d6a69d46f96eb14`.
Accepted `xsim-native` and the previous v26 prefix remain untouched.

Host and original-libc controls pass real guarded-port Task4 messages,
failed-exec rollback and successful SETEXEC. An independently inspected actual
send-immovable right still returns KERN_INVALID_RIGHT17. Nano-only, role-only
and combined SETEXEC requests return ENOTSUP45 before Task4 mutation or exec.
The narrow setter follows local XNU `osfmk/kern/ipc_tt.c:2043-2049` and
`osfmk/ipc/ipc_policy.c:1083-1085`, which reject immovable send rights without
rejecting a movable send merely because its receive right is immovable.

A genuine signal interruption with no child arrival now returns -EINTR4;
the old server returned false success0. A separate control holds a real fork
child before userspace check-in, delivers a real parent signal and verifies
that the parent does not finish before release. Actual child arrival then
permits WATCHPORTS bind/claim, exec/reexec with five watches and exact reaping.
Five subsequent bounded original-libc exec repetitions pass. These results
verify the corrected wait contract; they do not establish what caused the
initial v26 EPERM. No failure-only tracing variant was built.

The same server passes all 18 regressions and BANK111 created/111 released/zero
live. The integrated ctl control verifies actual RR63, the genuine pthread
outside-QoS state, scheduler restoration, failure wakeup, queue retirement and
both caller/callback fork lifecycles. Actual credentials are root, RTPRIO63,
without CAP_SYS_NICE. UUID, truthful memory errors, WATCHPORTS signal defaults,
failed-exec ownership and fork controls also pass. Repository discovery passed
88 tests. Exact commands, images, provider hashes and retained failed attempts
are indexed by `.cache/evidence/native-task-special-v27/verification.json`.
The all 18 and BANK records are in `native-task-special-v27-regression` and
`native-task-special-v27-bank` under the same evidence root.

Composition review `15f46a41`, setter review `1b52550b`, interrupted-wait review
`9d39d449` and the earlier failure review `87f04643` remain in the handoff.
The build keeps the reviewed pthread library and ctl530 implementation together
with the current UUID and memory-error corrections. The v27 source commit
excludes the separate AF_UNIX option; exact tested compiler inputs retain that
inactive option for reproduction. AF_UNIX was disabled in the tested provider.

WATCHPORTS results cover authority and object lifetime under the recorded
scope. They do not establish full daemon-interactive policy. The current
backend leaves the apptype 0x400 donor/receiver and main-thread QoS effects
unimplemented and untracked; see local XNU `osfmk/kern/task_policy.c:2086-2098`
and `:2223-2228`. A zero field is not proof of an inherited non-app policy.
Nano/role effects, anonymous/named VM mapping, original UI startup and all four
Simulator acceptance checks remain unimplemented or unverified.

After an automatic review reported possible cybersecurity risk without naming
an operation, no action was retried. The already-launched finite driver wrote
its remaining completion records. Handoff preparation read saved files only
and performed no runtime, debugger, installation or process-control operation.
The rejected operation remains unknown. Preserved setup failures include a
missing container Python before attach and an initial snapshot argument error
before the regression run; neither is the unidentified automatic rejection.

## Previous combined ctl and kernel installation

Kernel-owned `xsim-native-aux` previously used explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-ctl-core-v26-prefix` and
`ios26-ctl-core-v26-overlay`. Server 2880/starttime 1379290 retains v24
SHA `d949a86db2e28a05581fb0c5b5be7f5ecbbbdb15c9768493871250a295a38aa8`.
The old v24 server was shut down normally and its prefix is retained. Accepted
`xsim-native` is untouched. Frozen diagnostic candidate `aaf31e8f` combines the
reviewed display ctl530, typed pthread helper and fork lifecycle changes with
the real boot UUID and truthful memory-entry errors. All ten installed hashes
match; host launchd remains `cedfb834`. Actual root credentials, rtprio63 and
capabilities without SYS_NICE are recorded in installation and lifecycle
controls. AF_UNIX is disabled and anonymous/named mapping remains unsupported.

The helper, real scheduler/fork lifecycle, original-libc public ctl, UUID,
truthful memory-entry errors and WATCHPORTS signal/failed-exec/fork controls
pass. All 18 and BANK 111/111/0 pass on the same server. The initial WATCHPORTS
exec control returned EPERM; one observed repeat passed, but does not explain
or replace the failure. Frozen review `87f04643` confirms an independent
interrupted fork-wait defect in the actual server ELF. A real signal control
with no child arrival reproduces false result0; the narrow correction and
fixture are frozen as `bb32a5fb` for review. This provider remains unaccepted
and is not a final handoff or UI acceptance. The portability correction
keeps weak_import on Apple and uses ELF weak symbols for the Linux host tests;
all 88 repository tests pass in 9.743 seconds.

## Previous memory-entry error installation

Kernel-owned `xsim-native-aux` uses explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-memory-entry-errors-v24-prefix` and
the unchanged `ios26-bootsessionuuid-v23-overlay`. Actual server 2211/starttime
1059794 has SHA `d949a86db2e28a05581fb0c5b5be7f5ecbbbdb15c9768493871250a295a38aa8`.
Only that artifact differs from v23b. Frozen provisional handoff `cfbdcf8d`
contains 1,512 read-only payloads and passes shared verification. All ten
production files equal tested diagnostic snapshot `1783b2e2` and the installed
bytes. The measured
public make-entry request and fixed/anywhere map requests return 46, preserve
caller state and all 56,216 source bytes, and allow a subsequent real Mach RPC.
All 88 repository tests and all 18 component regressions pass. BANK ends with
111 values created, 111 released and zero live on that same server. This does not implement memory sharing. See
[memory-entry notes](memory-entry-progress.md).

## Historical boot-session UUID v23 installation

Kernel-owned `xsim-native-aux` previously used explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-bootsessionuuid-v23-prefix` with
`ios26-bootsessionuuid-v23-overlay`, server1510/starttime843805. The previous
v22c server was cleanly shut down and its prefix/snapshot preserved. The
accepted `xsim-native` environment remains untouched.

Frozen `native-bootsessionuuid-provider-v23b-provisional/snapshot.json` has SHA
`061624c3e2f532129d048444f84b58d91575065e504750275978522c5cece582`.
All1,426 read-only payloads verify. Only host/simulator adapters differ from
v22d. The actual Linux boot UUID is shared by public/raw/numeric sysctl paths,
with read-only, buffer/error and fork/exec controls passing against external
kernel authority. All 18 regressions pass on one server, BANK 111/111/0 and88
repository tests pass. Fresh five-watch spawn remains green. Original UUID query passage now passes in frozen bootstrap capture `9fcd5a6e`; see [UUID progress](bootsessionuuid-progress.md).

Bootstrap independently proved the original v22d five-watch, Task4, main and
logd check-in sequence in frozen capture558ec7f7. That is a bounded original
integration result; it does not establish daemon readiness or any Simulator
acceptance check. The subsequent original UUID trap motivated v23.

## Historical v22d provisional handoff

`native-watchports-provider-v22d-provisional/snapshot.json` has SHA-256
`fe21424851375be7ed0a5a79cfbf7bad61c9ba9bca35397a2a0e21fde3138b4f`.
All 1,290 read-only payloads pass `tools/verify_snapshot.py`. The ten production
files are byte-identical to the tested v22c installation; the new snapshot adds
source reviews, probe sources/binaries, exact command records and validation.
No new kernel prefix is needed. Bootstrap has the provisional handoff for an
independent original replay. Original integration was pending at handoff; the subsequent bounded result is recorded above.

Final admission controls reject adaptive apptype, unsupported spawn flags,
QoS clamp and mixed actions with45 before child creation. A live watched child
with five elements rejects another transaction's bind with EPERM. Every case
preserves parent Task4 and leaves zero pending transactions. The frozen
`validation/native-watchports-v22-runtime/verification.json` indexes all
component results and retained failed attempts.

## Historical WATCHPORTS v22c installation

Only `xsim-native-aux` changed. Use explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-watchports-v22c-prefix` with
`ios26-watchports-v22c-overlay`; server PID88/starttime529184 has not restarted.
Frozen diagnostic candidate `native-watchports-provider-v22c-candidate` has
snapshot SHA `575e57c6e5e5793296f098d010e181c91c6604074846edcb0adcd718028e323b`.
All ten installed production files match, including the host launchd artifact.
The accepted `xsim-native` baseline remains untouched.

Actual retained watches, authenticated child attachment and release on exec,
fork, child exit, port death, replacement and receive-right movement pass their
focused controls. The documented scope disables scheduling promotion exactly
as XNU's `prioritize_launch=0` mode. All 18 regression gates pass on the same
server; BANK ends219 created/219 released/0live after a successful111-value
retry. All86 repository tests pass. Original integration and the four Simulator
acceptance checks remain open. Source, fault controls, failed attempts and
build provenance are detailed in [WATCHPORTS progress](watchports-progress.md).

## Historical v20d installation

Only the kernel-owned auxiliary environment changed. Explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-spawn-port-v20d-prefix` uses
`ios26-spawn-port-v20d-overlay`, server PID18311. The provisional snapshot is
`native-spawn-port-provider-v20d-provisional/snapshot.json`, SHA-256
`90c88e47d0cba9a41434280a40d305cecdf66ef8f5812da3a3581f206dd7ca80`.
All 493 read-only payloads pass the shared verifier. Only host adapter
`e3da8ec9` and simulator adapter `387130c4` differ from accepted v19d.

All ten public action/no-action controls, real-right rollback/reference-count
checks, deterministic action/ordinary exclusion, positive parallel ordinary
calls, original callback/manager controls and83 tests pass. All 18 gates pass without server restart, and BANK is111 created/111 released/0live.
Independent host context acquisition is blocked in a real Mach RPC before the
original logd replay; integration and final acceptance remain pending. Ordinary spawn with port actions and
unsupported action kinds/selectors return 45. Raw external task setters and
fork calls are outside wrapper admission. See
[spawn port action notes](spawn-port-actions-progress.md).

## Current accepted v19d installation

Owned `xsim-native-aux` uses explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-fullpath-v19d-prefix` and
`ios26-fullpath-v19d-overlay`; server PID17264/starttime4423322.
Frozen `native-fullpath-provider-v19d/snapshot.json` has SHA-256
`0f38b35b25616fad5c6556ca8cda50237643bfc184d33ddff300cd70b6ce3f1a`.
All 402 read-only payloads pass the shared verifier. All nine production files
exactly equal provisional snapshot `430c7b9a`: owners already installed on
that set must retain their prefix and bytes. Acceptance adds metadata/evidence
only. Host kernel `fd49fb89`, host adapter `6483f767`, and simulator adapter
`672b6ffb` are the only production changes from v18.

Focused namespace/buffer and real file lifecycle controls, original Mach-send
and PROC callbacks, manager priority/lifetimes, concurrent setup, all 18 component
gates and 83 tests pass. BANK is111 created/111 released/0live on the same
server, including the final counter read after the supplementary permission
fixture. Original logd FULLPATH and LC_MAIN pass independently; its subsequent
check-in uses an actual null Task4 port and returns141. Display independently
passes original SFB pixels/fence/cleanup and actual host wait/reaping.

Raw-adapter coverage under real Linux FSUID65534 proves metadata access without
data-read permission and actual search denial. Public BSD wrapper RPC rejects
actual UID/FSUID drops in this environment, so that result is not an
unprivileged original-runtime claim. Guest credential metadata alone does not
prove Linux VFS enforcement. See [full-path notes](fullpath-progress.md).
No scheduler configuration changed. Earlier prefixes remain preserved; their
servers were stopped before each changed provider set was installed in aux.

## Previous accepted v18 installation

Owned `xsim-native-aux` now uses `native-vanished-v18-prefix` and
`ios26-vanished-v18-overlay`, server PID 16211/starttime 4106963.
The frozen accepted provider is
`native-vanished-provider-v18/snapshot.json`, SHA-256
`58015e6f23fd7c221a35a0946f463235513e69045f9cb41139ea436cb27e209a`.
Its 301 read-only payloads pass the shared verifier. All nine production files
exactly equal provisional `1a38b916`; acceptance adds evidence and metadata
only. No reinstall or new prefix is needed for owners already on that set.
Six named lifecycle modes, original Mach-send/PROC callbacks, manager lifetime,
concurrent setup, all 18 component gates and 83 repository tests pass.
BANK creates/releases 111 values with zero live values; the server survives.
Bootstrap independently confirms original ADD/close/DELETE now returns zero;
full startup remains incomplete. Only host and simulator adapters changed
from accepted v17c.
See `docs/vanished-progress.md` for the actual close/delete evidence and limits.
The prior prefix and provider below are preserved, but its server was stopped
before installing this changed provider set in the owned auxiliary container.

## Previous accepted v17c installation

The owned auxiliary prefix is `native-manager-priority-v17c-prefix`, with
`ios26-manager-priority-v17c-overlay` and server15399/starttime3833517.
Server bytes retain v16 SHA `8ee69307`. Frozen accepted provider
`native-manager-priority-provider-v17c/snapshot.json` has SHA
`d82a072f5c0109ba2ec3cfdb6682c7c91d546680299b127cafe76e0193225f3d`.
Its 232 read-only files pass the shared snapshot verifier. All production
bytes equal provisional `5137ecea`, which display and bootstrap installed.
Acceptance adds evidence and metadata only; it requires no new prefix.
The original v16 prefix and overlay are preserved; no other owner's live
environment changed.

The real manager priority fixture, concurrent setup, and registration lifecycle
including actual fd close/reuse pass. Unchanged
original Mach-send registration, actual notification and cancellation pass,
as do original PROC EXEC/EXIT callbacks and child cleanup. All 83 repository
tests, all 18 component gates, and BANK lifetime with 111 created/released
records and zero live pass on the same server without a restart. See
[manager priority notes](manager-priority-progress.md).

V16 previously passed all 18 gates, original PROC and BANK 111/111/0. Its exact
five-job unload survives, while distnoted remains alive and no retired-parent
guard branch was observed. That independent lifecycle limit remains. See
[queue ownership notes](queue-routing-progress.md) and
[check-in notes](checkin-lifetime-progress.md).

## Accepted v14 process-event provider

The preserved accepted auxiliary installation is `native-process-events-v14f-prefix`
with `ios26-process-events-overlay` and its recorded server11992. Accepted v13 is preserved.
Real platform7 process exec/death callbacks pass; an original libdispatch
source also receives both events, then exposes an actual ESTALE receipt that
our manager treated as terminal. V14f delivers that real receipt to the
registered callback, and a deterministic retry/deletion fixture passes.
The original Simulator source lifecycle completes, including its registration
and cancellation handlers and actual child wait/cleanup. All 18 regressions and
BANK with 111 created, 111 released and zero live records pass on the same server; 74 repository tests pass.
Frozen `native-process-events-provider-v14/snapshot.json`, SHA-256
`a90f98bdaf1cba5e486fb64316cb73a25e85293445f560a56463cf22fd425c70`, contains
137 read-only files. Its production bytes match provisional v14f exactly.
See [process-event notes](process-events-progress.md).

## Accepted v13 startup boundary

The accepted dataless attribute and direct I/O-policy result is recorded in
[spawnattr-progress.md](spawnattr-progress.md). All 18 original component gates,
BANK lifetime with 111 created and released records and zero live records,
and 68 repository tests passed. The current owned auxiliary prefix is
`native-spawnattr-iopolicy-prefix`, with `ios26-spawnattr-iopolicy-overlay`.
The accepted v12 loader and server bytes are unchanged.

The unchanged original xpcproxy now passes the former missing-export boundary,
then waits for its parent after process-event registration returns ENOTSUP45.
The original dataless policy request remains unobserved. Historical results
below retain their original scope; no daemon-main or Simulator acceptance is
claimed.

## Accepted v12 loader and wait publication

Owned `xsim-native-aux` now uses `native-wait-publication-prefix`, unchanged
`ios26-kqueue-abi-overlay`, and server 8617. The accepted v10 snapshot and old
prefix are preserved. The loader retirement fix passes real original display
allocation/removal and continued RPC; a separately captured server lost wake
required atomic wait publication. Deterministic ordering, real short sleeps,
retired-main signal/Mach and BANK 111/111/0 pass. All 18 original gates and
67 repository tests pass; post-regression BANK counters remain zero-live.
Frozen `native-wait-publication-provider-v12/snapshot.json`, SHA-256
`b81a9d64066dcd6f68265f401145b67c15fcf60c0702503f017938a9e0effb3e`, contains 91 read-only files.
See `mldr-lifecycle-progress.md` and `wait-publication-progress.md`.

## Accepted v10 fork lifecycle

Frozen `native-kqueue-spawn-provider-v10/snapshot.json`, SHA-256
`de7a968de1998f954d9dee81b6336e2de392ab2843842402b2316878392b6e7b`, contains 65 read-only files.
The auxiliary owner uses `native-kqueue-abi-prefix`,
`ios26-kqueue-abi-overlay`, and unchanged server 6186. All 18 component gates,
BANK lifetime (111 created, 111 released, zero live), and 67 repository tests
pass. The focused probe verifies child exec, both queue aliases closed, and
parent queued and in-flight events preserved; compiler layouts preserve every
preexisting queue field offset. See `kqueue-spawn-progress.md`.

Bootstrap independently confirms unchanged original xpcproxy exec, followed by
the precise missing spawnattr export abort before daemon main. This is a fork
component result, not Simulator boot acceptance.


- Accepted auxiliary v9 uses `native-event-manager-prefix`,
  `ios26-event-manager-overlay`, and server 4416 with accepted v8 server bytes.
  Frozen `native-event-manager-provider-v9/snapshot.json` SHA
  `c8611ef7f5325553e0aa6ea43a43638bcdf17166c6d0bd829944bd2c316b290f`
  contains 64 read-only files. Real event-manager workers preserve exact
  priority/TSD and base Linux nice; host/platform-7 Mach-source callbacks and
  both delayed-dispatch controls pass. All 18 original component gates,
  credential lifecycle and BANK lifetime pass. See `event-manager-progress.md`.

- Accepted owned `xsim-native` uses `native-memory-copy-fixed-prefix`,
  `ios26-partial-copy-overlay`, and server SHA
  `55de1b8cf774fc05606434d8cec16662a79a0b5bc9770bf6648e4f6aeeeae64c`.
  Its immutable v4a snapshot is `native-memory-copy-provider-v4a`, with passing
  public identity/fork/exec/UUID and protected-page/control evidence.
- The accepted graphics bundle is
  `.cache/large/bootstrap-proc-verified-provider-v4/snapshot.json`, SHA
  `9a07e7906b64d6b68b892df86fdd89169985d6e353afc2a736fb0f18cf92876c`.
  Reproduction's public process-info/main-UUID/fork/exec/cleanup proof passes in
  `.cache/evidence/proc-identity-complete-installed.json`. The actual mapped
  executable header supplies UUID metadata without a dyld-table dependency.
- Receive-right and retained-send payload cleanup pass; finite-to-infinite
  receive timers no longer retain an obsolete deadline. Their accepted
  receive-only handoff remains
  `.cache/evidence/native-receive-only-handoff.json`. Display independently
  passed that handoff and owns its separate graphics v4 installation.
- Exact-length memory-copy success is fixed and verified. A valid 56-byte
  buffer returns56/errno0; the protected-page case copies28 actual bytes but
  returns0/EFAULT14. Cleanup and the unchanged public identity proof pass:
  `.cache/evidence/proc-partial-copy-corrected.json` and
  `.cache/evidence/proc-identity-memory-copy-fixed.json`.
- Auxiliary Mach work is isolated in `xsim-native-aux`, `native-aux-prefix`,
  `ios26-aux-overlay`, and a new recorded server build. The first real public
  vector/right/payload/legacy/error probe is running; see
  [mach-aux-progress.md](mach-aux-progress.md). Accepted bundles, live existing
  domains, and original Apple files remain unchanged. DATA has206GB free,
  root5.2GB. SpringBoard and an actual iOS GUI remain unverified.
- Auxiliary Mach transport is accepted. The full kernel regression (identity,
  exact/partial memory copy, receive-right handoff, wait timers including
  MIG418, mach_msg2 scalar/vector, workqueue, workloop and poll, bootargs,
  activity, voucher trap, dispatch_async, ulock, the aux transport and bank
  voucher lifetime) passed in `xsim-native-aux` on server
  `b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`, PID 26,
  with evidence under `.cache/evidence/native-aux-acceptance/`. The display's
  captured 52-byte complex voucher send with 40 auxiliary bytes, the service
  receive and the synchronous reply receive now pass. The immutable snapshot is
  `.cache/large/native-aux-provider-v5/snapshot.json`, SHA
  `d0148f4deefe2a3e50555a1d11cf2bfe1a9b32e9b9fc628aa74a56834d9c0d46`; v4a and
  `xsim-native` are untouched. Details: [mach-aux-progress.md](mach-aux-progress.md).
- The original display retry on v5 now creates its actual CGBitmapContext, then
  exposes a real server assertion in `mk_timer_create`. Auxiliary metadata had
  reduced the fixed kmsg zone's inline capacity from 152 to 136 bytes, while
  the timer allocation needs 140. The separate capacity patch restores the
  zone to 272 bytes and preserves the original preallocation assertion. Live
  gdb observes the actual inline 152-byte buffer, NULL preallocation union,
  and the compiled 140-byte timer requirement. Public platform7 calls deliver
  three actual 48-byte expiry messages, cancel the exact deadline, preserve
  timeout/rearm behavior, destroy 32 armed timers and continue actual IPC.
  Details: [mach-timer-progress.md](mach-timer-progress.md).
- The new linear auxiliary probe also exposed an actual missing required-size
  result when the primary buffer was too small. The follow-up receive patch
  evaluates actual auxiliary size before the primary-capacity condition.
  Zero/short arenas leave the original queued message intact and report 40
  auxiliary bytes. Three bound polls and one automatic callback receive the
  exact 32 opaque bytes, main/trailer 96 plus auxiliary 40, and residual 32632.
- Accepted `xsim-native-aux` now owns `native-aux-timer-combined-prefix`,
  `ios26-aux-overlay`, and server
  `7e40f7022ba3fe5096428f08490392f19e77106d1c5dea538f589c60412582d3`, PID 673.
  All 17 gates and BANK voucher lifetime pass on this same server without
  restart. The read-only 24-file handoff is
  `.cache/large/native-aux-provider-v6/snapshot.json`, SHA
  `2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
  The eight loader/kernel/bridge artifacts remain byte-identical to v5;
  only the server changes. Display and bootstrap have the immutable pointer.
- Its independent read-only APFS mount is
  `/mnt/DATA/xsim-linux-cache/native-aux-runtime-mount`, reached through this
  container's `/ios-mount` symlink. The byte-for-byte original DMG backing is
  `runtime26-original-readonly.dmg`, mode 0444, original SHA
  `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
  Actual mount options include `ro`, with uid/gid 1000. Evidence:
  `.cache/evidence/native-aux-runtime-remount/verification.json`.
  Other owners' live prefixes, frozen v5/v4a and Apple files are unchanged.
- Display independently installs this frozen v6 set into its owned fresh
  prefix and passes the unchanged original CALayer `renderInContext` call.
  Its 256 actual pixels reach Linux Qt, with zero independent PNG mismatches,
  both commands exiting zero and normal cleanup. Evidence:
  `.cache/evidence/original-calayer-v6/verification.json`. This is a diagnostic
  rendering component result; SpringBoard and an iOS application remain unverified.
- The next original kernel/client contract is the dispatch workloop fault in
  `.cache/evidence/hid-v5-spawn-fault/` and
  `.cache/evidence/hid-v5-workloop-state/provider-state.json`. Registration
  supplies all three genuine original libdispatch callbacks. The crashing
  private ordinary worker retains the valid anonymous workloop sentinel -4
  while serial drain expects an adopted actual workloop object. Kernel work
  must establish the correct routing and thread state; a guessed TSD pointer
  would not satisfy that contract. Simulator services and GUI remain unverified.
- Bootstrap's original RunAtLoad null call is a separate, now identified
  initializer contract. The supplied named callback and all three original
  libdispatch registration pointers are correct. Darling's `sys_posix_spawn`
  instead dereferences the missing private callback at kernel table offset
  0x70. The owned adapter now captures the original supplied Libc version2
  table through normal initializer interposition and invokes its actual typed
  callbacks. Public spawn/spawnp, real child exec/fd actions, a pthread spawn,
  real error returns, client-atfork suppression and independent ordinary-fork
  handlers all pass. [Spawn notes](posix-spawn-progress.md) record the source
  interface and exact probe. All 18 gates and BANK lifetime pass on the same
  server PID 1335 without restart. The accepted read-only 29-file handoff is
  `.cache/large/native-spawn-hooks-provider-v7/snapshot.json`, SHA
  `2c60f01dc0baffd21c6b98ed7d1639944ba223b2ccef04648223d7e05bf8d3d4`.
  The owned active prefix is `native-spawn-hooks-prefix`, with
  `ios26-spawn-hooks-overlay`; its server, loader and simulator bridge retain
  the accepted v6 bytes. Original bootstrap now creates an actual
  `xpcproxy_sim com.apple.runningboardd` child, then both original processes
  terminate and the child reports SIGABRT. That later abort is the next
  service-startup blocker; no RunningBoard lifecycle is claimed.

- Accepted v8 adds distinct real/effective/saved credentials, permission-aware
  setters and target short-BSD64 metadata. Actual Linux identity initializes
  parentless tasks, while fork/exec use Darwin state. Public host and platform7
  lifecycle probes pass, including a real Linux leader in state Z with a live
  worker reported as process status3. All 18 existing gates and BANK lifetime
  pass on server3033 without restart. The owned root prefix is
  `native-proc-credentials-v8a-prefix`, overlay `ios26-proc-credentials-overlay`,
  and server SHA `ce212140fe3d88b31da5224f7e28edba8338007fd6268a548a84abd7d408266b`.
  The readonly46-file snapshot `native-proc-credentials-provider-v8` has SHA
  `33b53528176fc71d92f391c0209c861c06c1a339b9dbe77893d19ea3f1a225b5`.
  Genuine privileged actors use `docker exec --user root`; no sudo privilege
  exception exists. [Credential notes](credentials-progress.md) record exact
  scope, evidence and the separate Mac receive-source blocker.
