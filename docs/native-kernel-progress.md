## Status
Blocker: Original launchd_sim's captured early dynamic-loading abort has no measured recovery with the combined remap and timer provider; Settings General remains unverified.
Evidence: .cache/evidence/kernel-combined-20261110-r2/report.md
Next: Display owner should measure host registration and Settings General with /mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r2/provider, also observing notifyd timer waits.










History before November 8: [archive](archive/native-kernel-progress-before-2026-11-08.md).

## Offline: freeze all four kernel fixes together, 2026-11-10

Evidence `.cache/evidence/kernel-combined-20261110-r2/report.md`.
Frozen `/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r2/provider`,
manifest SHA-256 `a8379c1922bbb82c9543877c5f955a41f93dec79276188a38907ab76eb896e21`,
has 859 read-only payloads. Built from main `18e412cf` with the same pinned
parent and build recipe as r1, plus the builder/test correction in this result.
It combines fixed remap, timer rearm, pending-call/continuation serialization
and kernel-async worker-capacity accounting. The builder now applies all four
patches and checks all touched source hashes again before freezing.

An independent replay from the r1 frozen archive and the two patch blobs in
`18e412cf` matches all seven touched source hashes in the built source, frozen
archive and manifest. The frozen darlingserver matches the linked build output.
The actual frozen overlay passes all 21 dependency edges. Versus `f18f8bed`,
six payloads were added, six changed, none removed and 847 stayed identical;
darlingserver is the only changed runtime binary. All 73 focused tests pass,
including the four fixes and the new freeze rejection regression.
Full discovery ran once: 3,006 tests in 2,672.908 seconds, 41 skips, zero
failures/errors. The evidence retains the initial focused import error and its
corrected passing rerun.
No Apple process ran, and no container, prefix or installation changed.
The measured Blocker, gates, acceptance and metrics stay unchanged. The next
question is whether the display owner's measured run with this provider removes
the notifyd co-expiry pause and lets Settings General advance.

## Offline: prevent expiry work from queuing behind reserved runners, 2026-11-10

Evidence `.cache/evidence/kernel-timer-async-backlog-20261110-r1/report.md`.
The deterministic reproduction proves starvation between timerfd consumption
and `dtape_timer_fired`, at frozen combined source `src/thread.cpp:849-887,904-920`.
`kernelAsyncRunnersAvailable` includes signaled runners until they dequeue;
the old zero-only test can assign another job to a runner already reserved
for a callback that will block. The timer remains queued until that callback
finishes. This is a confirmed component defect, not a proved explanation of
the original r26 pause. No Apple run, container/prefix change, provider freeze,
acceptance decision or Blocker change occurred.

The r26 log SHA remains `25a9eb3b344ced67312fa45559648fe9e58e7b495c7f04f865a1a4bd496e7c2c`.
Line 10066931 logs kernel runner 4194308 destroying process 1211 at
1794337963.019059; its next kernel-context record is line 10297565 at
1794337972.385885. Meanwhile 114,120 incoming calls and 114,106 reply records
occur between .020 and 7972.380: the main loop and ordinary RPC workers are
not globally stopped. The 193 timeouts follow in 8.453 ms, beginning at
7972.386018. These records favor delayed kernel expiry work but contain no
timerfd-read, registered-deadline or queue-entry timestamps. They cannot
distinguish a queued expiry from a blocked expiry callback, prove the passed
timeout, or establish a fixed ten-second period. The report traces every
registration, queue, event-loop, continuation and reply hop with file:line.

`native/patches/darlingserver-kernel-async-backlog.patch` changes only the
dispatch capacity test to compare pending jobs with available runners. Apply
it after the existing pending-continuation patch; both apply with zero fuzz.
It retains the semaphore, FIFO order and permanent/temporary runner policy.
XNU reserves an idle worker at wake time, decrementing `idle_count` and
incrementing `active_count` under the group lock
(`osfmk/kern/thread_call.c:1481-1508`). XNU's wait timer runs in interrupt
context and clears the wait with `THREAD_TIMED_OUT`
(`osfmk/kern/sched_prim.c:748-767`); it does not wait for unrelated work to
complete. Reference: read-only XNU `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`.

The new host tests compile the actual timer queue, timerfd read/arm bridge and
kernel-async producer/consumer functions with UBSan. Twelve 20 ms timers send
real datagram timeout replies. Baseline idle passes, but a reserved runner
leaves 0/12 replies within 500 ms despite a consumed timerfd. Fixed idle and
reserved-runner cases return 12/12; the recorded fixed worst is 20.260 ms.
The host replaces microthread scheduling and semaphore plumbing; it does not
execute an Apple client or the full Mach trap. All 55 focused tests pass,
including existing rearm and continuation regressions. The complete changed
production C++ file compiles and the server links against the combined parent
objects. Full discovery was not run; this dispatch requested focused tests.

One next question: With this patch, do timestamped timerfd-consume,
kernel-queue start and wait-timer callback records show that r26's original
notifyd co-expiry pause disappears, or locate a remaining blocked callback?

## Offline: serialize a new RPC behind a pending continuation, 2026-11-10

SpringBoard's Darwin thread 1052 (Linux 85106, process 83286 / Darwin 77)
sends a Mach-message RPC while its preceding timed semaphore wait has no
reply. The dispatcher now retains both operations and lets the wait finish
before starting the new RPC. This is a static component fix; no original
process, container, prefix or provider was changed. Status, acceptance and
metrics are unchanged.

Evidence: `.cache/evidence/kernel-pending-continuation-20261110-r1/`, especially
`thread-1052.log`, `pairing.json`, `baseline.json`, `fixed.json` and `build.json`.
The input is display r26's complete 10,486,102-line server session under
provider `f18f8bed8021698191183d52803746f1a59a4ecbc33ffc80a211c9a14cd42e46`.
Its lines 10485480, 10485515 and 10486092 respectively record the previous
wait's timeout reply at 1794337978.850857, the next `semaphore_timedwait` (#62)
at .851844, and `mach_msg_overwrite` (#38) at .866942. There is no intervening
reply, InterruptEnter, Sigprocess or S2C exchange for this thread. This is the
only ordinary request overlapping an unreplied call in the complete session.
It identifies the continuation-guard interleaving by elimination; the throw
itself has no identity record or core. The client's reason for leaving its
wait remains unknown.

In the frozen source, generated `rpc.internal.h:3785-3786,4131-4136` routes
#62 through `semaphore_timedwait_trap`; `sync_sema.c:938-976,789-796` arms
`semaphore_wait_continue`, returning through `thread_syscall_return`.
`duct-tape/src/thread.c:516-556` bridges that continuation into the C++
microthread. The incoming #38 meets it at `src/thread.cpp:503-505`.
The active operation is a semaphore wait, not a Mach receive or timer callback.
The repeated 20 ms cadence is consistent with `native/workloop.c:926`, but no
client PC or timeout argument was captured. The send-time signal-knote change
from `ae8d794d` is not implicated by this thread's trace. Earlier r6 evidence
and its November 9 kernel audit concern the distinct pending-slot-overwrite
exception; they contain no thread/call identity and do not explain this throw.

`native/patches/darlingserver-pending-continuation.patch` changes only
`src/thread.cpp`: an owned suspended call takes precedence over an ordinary
pending request, including when its continuation re-parks with a live stack.
The existing wait gate still requires a real wake and preserves the actual
result. On completion a fresh dispatch processes the retained request; this
also covers a dispatch consumed while the previous worker was still running.
InterruptEnter's existing save-and-preempt path remains ahead of this choice.
No wait is canceled, reply synthesized, request discarded or general request
queue added; existing pending-slot collision checks remain.

XNU reference `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`:
`osfmk/kern/sched_prim.c:3741-3817,3881-3905` resumes the saved continuation on
a fresh stack, consuming it once; `:1634-1661` clears a registered wait with
its real result and refuses interruption of `TH_UNINT`. Signals use
`bsd/kern/kern_sig.c:2553-2560` and `osfmk/kern/thread_act.c:551-575` to abort
an interruptible wait safely. Signal knotes publish at generation, before
ignore handling (`bsd/kern/kern_sig.c:2124-2135`); publication itself is not
permission to replace an unrelated saved continuation with a new syscall.

The deterministic host datagram client compiles the production dispatcher,
suspend/resume functions, duct-tape wait gate and semaphore-result converter
with UBSan. Baseline reproduces the exact exception in two cases, premature
stack replacement after re-parking, and a lost dispatch after early reply.
All six fixed cases pass: timeout, interrupted wait, re-park, early reply,
ordinary sequential calls and interrupt preemption. The full changed
production translation unit compiles with the frozen build flags. Focused
regressions add nine passes (15 focused tests total); no full discovery or live validation is
claimed. The test's wake source is synthetic, not an original-process signal.

One next question: Why did SpringBoard thread 1052 leave the semaphore RPC
before its server reply, without an InterruptEnter or S2C exchange?

## Offline: combined remap and timer provider, 2026-11-10

Evidence `.cache/evidence/kernel-combined-20261110-r1/report.md`
(OpenAI gpt-6.1-sol). Rebuilt from main `8d3dfccc` plus the builder correction
that applies both existing patches. Frozen candidate
`/mnt/DATA/xsim-linux-cache/kernel-combined-20261110-r1/provider`, manifest
SHA-256 `f18f8bed8021698191183d52803746f1a59a4ecbc33ffc80a211c9a14cd42e46`,
contains 853 read-only payloads. No installation, container change, or original
Apple execution occurred; no blocker clearance or acceptance change is claimed.

The frozen simulator dependency walk passes all 21 edges, including
`usr/lib/system/libxsim_remap.dylib` mapped to the platform-7 helper. The three
timer C/header source hashes match the `ca8f932e` evidence exactly; reversing
only the remap patch makes the shared `server.cpp` hash match too. The frozen
server equals the newly linked output and exports `timer_queue_rearm_locked`.
Against `0a289d0e`, only the server executable changes among runtime payloads;
six payloads change, three source/test payloads are added, none are removed,
and the manifest changes. The evidence lists every path. The 27 focused tests
pass; one full discovery run passes 2,992 tests in 2,443.934 seconds, with
41 skips and no failures or errors.

One next question: Does original launchd_sim complete host registration with
this combined frozen provider?

## Offline: atomic kernel timer queue rearm, 2026-11-10

Evidence `.cache/evidence/kernel-timer-rearm-20261110-r1/report.md`
(OpenAI gpt-6.1-sol), following display's intermittent notifyd research.
The backend race is confirmed by deterministic host reproductions; its causal
role in the original ten-second notify waits remains unmeasured. No original
Apple process ran, no container/prefix changed, and no provider was frozen or
installed. Status and acceptance gates remain for the coordinator.

In the parent source, `duct-tape/src/timer.c:55-70` arms before insertion and
force-arms an expiry result after `duct-tape/xnu/osfmk/kern/timer_call.c:997-1008`
has unlocked the queue. Either path can replace a newer earlier deadline;
`src/server.cpp:613-636` also leaves a consumed one-shot deadline cached.
XNU `osfmk/i386/i386_timer.c:176-240,337-365` requires the earliest deadline
to pull in the hardware timer. Its per-CPU interrupt exclusion is not supplied
by the shared Linux timerfd lock. XNU waitq deadlines (`osfmk/kern/waitq.c:1363-1381`)
and delayed thread calls (`osfmk/kern/thread_call.c:825-865,1323-1325`) use real
timers with the requested deadline and allowed leeway.

`native/patches/darlingserver-timer-rearm.patch` publishes the current hard
queue minimum before releasing its queue lock, covering insertion, same-entry
rearm, removal, cancellation and expiry. It removes both out-of-lock arm paths,
clears the consumed fd cache, and skips redundant identical arms. Lock order
stays entry → queue → timerfd; callbacks execute with entry/queue locks released,
and the event loop releases its timerfd lock before scheduling expiry.
The evidence inventories every arm/rearm/cancel path and its locks.

All four baseline red controls fail as expected. All 17 focused tests pass,
including eight new real-timerfd tests and 40 repeated 20 ms timers under four
concurrent rearm/cancel workers (worst 20.232 ms). The complete production
timer C/C++ files compile and darlingserver links using the parent build's
remaining objects. Full discovery was not run under the focused-only brief;
vm_remap files and its packaging tool are untouched. The coordinator's next
question is whether a merged frozen provider eliminates notifyd's ten-second
co-expiry clusters and SpringBoard's repeated slow notify/log calls.

## Offline: repair the remap helper's simulator packaging, 2026-11-10

Evidence `.cache/evidence/kernel-remap-startup-20261110-r1/report.md`
(OpenAI gpt-6.1-sol), following display r24's measured launchd_sim/tank SIGABRT
on e823a27e and successful registration on eca095f4. No Apple run, container
change, or installation occurred. The Status reflects that existing measured
failure; this static preparation clears no blocker, acceptance gate or metric.

4058971f added a strong libsystem_kernel dependency on libxsim_remap, but
packaged only its macOS host image. The simulator overlay lacks that dependency;
Apple dyld_sim cannot use the macOS fallback at a non-host-support path.
The r24 final launchd sequence ends at successful task_self_trap before signal
delivery, with no intervening VM RPC. The tank receives the group abort while
waiting in mach_msg_overwrite. No changed VM result or exact live abort stack
was captured. Decompiling original dyld_sim's loadDependents, prepare, halt,
path search and platform checks identifies the corresponding dependency-failure
path. Both process helpers are unchanged and the simulator one is mapped.
XNU `osfmk/kern/ipc_tt.c:1261-1280` defines the successful task-port answer;
`osfmk/vm/vm_user.c:956-993` and `osfmk/vm/vm_map.c:19774-19789,19900-19916`
remain the remap contract, unchanged by this repair.

The builder now supplies a platform-7 helper at the exact overlay dependency
path, and checks transitive provider dylib paths, payload existence and platform
tags before freezing. Nine focused tests pass, including the unchanged
AttributeGraph fixed/overwrite sequence and rejection of the broken provider,
a host-only fallback, wrong overlay paths and missing transitive dependencies.
Full discovery ran 2,983 tests in 2,503.948 s with 41 skips and two missing
historical-receipt errors. Restoring the cache links makes both affected tests
pass on their focused rerun; no assertion failed. The raw sweep is not an
all-green claim. Its first interrupted attempt and every receipt are retained.

Frozen `/mnt/DATA/xsim-linux-cache/kernel-remap-startup-20261110-r1/provider`,
SHA `0a289d0e093c00b484e5f41fd99288823158312278431ac1689095cc306c0657`,
is built over eca095f4: 850 payloads plus snapshot.json are hash-verified and
read-only. Native remap sources, patched host kernel, host remap helper and
both process helpers match e823a27e; only the missing simulator helper and
packaging are repaired. Original receiving remains unmeasured.

## Offline: fixed/overwrite shared and copy remap, 2026-11-10

Evidence `.cache/evidence/kernel-remap-fixed-overwrite-20261110-r1/report.md`
(OpenAI gpt-6.1-sol), following display's measured AttributeGraph fault at
17086fad. No original Apple process ran, no container or prefix changed, and
nothing was installed. The Status names that existing measured failure;
this preparation clears no acceptance gate or metric.

Both legacy remap paths now preserve the requested fixed destination,
overwrite only the requested interval, return actual source protections,
and maintain shared descriptor offsets across partial replacements. The
copy path no longer forces executable permissions. Target inheritance is
backed by Linux private/shared mappings and MADV_DONTFORK; NONE preparation
precedes destructive replacement. Unsupported policy combinations fail
explicitly. XNU `osfmk/vm/vm_user.c:956-993`,
`osfmk/vm/vm_map.c:17790-17820,18491-18505,19774-19789,19900-19916`, and
`:2547-2580` define the contract (read-only xnu-12377.1.9).

Six focused host tests cover the real production functions: the baseline
fails on the changed address; the candidate retains a 4 MiB reservation,
shares its first MiB, writes across the boundary and at 0x122008, preserves
partial-overwrite fragments, isolates copies and enforces target inheritance
in fork children. The full sweep exposed an unchanged Qt test's long-worktree
socket path and the same issue in the D-Bus power fixture; resolving the
cache directories fixes both, and all four Qt plus seven power tests pass. The full process had already loaded the old fixture; its raw
result is preserved separately: 2,974 tests / 41 skips in 2,398.185 s,
one Qt failure and five D-Bus errors, all corrected by the focused reruns.
No second full sweep or all-green full-sweep claim is made.

Frozen candidate `/mnt/DATA/xsim-linux-cache/kernel-remap-fixed-overwrite-20261110-r1/provider`,
SHA `e823a27e9461db736f5f2ad8b279a9778cfb47e68dd553f743f25b171d768882`, atop
`eca095f4` (shutdown fixes, ae8d794d): 849 payload files, all hash-verified and
read-only. The unchanged parent server was reproduced first. The new small
Darling client helper preserves S2C wire sizes and changes only its checked
mmap call site. Mixed source VMAs, limited max permissions and shared COPY
inheritance remain unsupported; source-promotion concurrent-writer and
future-fork limitations are pre-existing and remain. Original receiving is
still the next measured question.

## Offline: shutdown signal generation and dirty control, 2026-11-10

Evidence `.cache/evidence/kernel-sigterm-dirty-control-20261110-r1/report.md`
(OpenAI gpt-6.1-sol), based on the retained shutdown research. No original
Apple process ran, no container/prefix changed, and nothing was installed.
The Status block refers to the already measured shutdown; this preparation
clears no blocker or acceptance gate.

Positive registered-PID `kill`, `proc_terminate` and dirty clean-transition
kills publish signal knotes at successful send, preserving Linux pending
signals and masks. The real server sender PID suppresses duplicate handler
publication after unblock; thread-directed signals stay excluded. Existing
per-note counts and disabled retention remain. See read-only XNU
`bsd/kern/kern_sig.c:2124-2135,2162-2183,3254-3351`.

Process-owned dirty flags and independent self/shutdown activity now back
TRACK/SET/GET/CLEAR. Tracked-clean termination sends/returns 9; dirty
termination sends/returns 15, and a later clean transition sends 9. Delivery
failure preserves previous state/policy. CLEAR removes launch/defer flags,
not tracking; duplicate SET returns EALREADY. Credential, registered lifetime
and unsupported-policy checks remain. See XNU
`bsd/kern/proc_info.c:3347-3400,3423-3448` and
`bsd/kern/kern_memorystatus.c:3578-3635,3672-3807`.

Ten focused synthetic/regression tests pass, including actual child wait
statuses, blocked pending SIGTERM, per-note counts/no duplicate on unblock,
state round-trips and client wire validation. Host-built darlingserver and a
small new project-owned client dylib pass; the exact predecessor server was
reproduced first. Full discovery was skipped while the live display boot ran.

Frozen candidate `/mnt/DATA/xsim-linux-cache/kernel-sigterm-dirty-control-20261110-r1/provider`,
SHA `eca095f4f03f6c865f031eab0e18e7d973da0abda80031b06769a353d83a9a87`, atop `3c447d0b`; all 838
files are hash-verified/read-only. Group/broadcast and external Linux signals
retain handler-time publication; deferred flags have no new jetsam/idle-aging
scheduler. Sandboxed/unbacked policy and suspended termination remain
unsupported. The owner must still measure lsd's callback and prompt clean
container-manager termination in the next planned boot.

## Offline: XNU blob-only signature registration; provider 3c447d0b, 2026-11-10

Evidence `.cache/evidence/kernel-codesign-xnu-semantics-20261110/report.md`
(OpenAI gpt-6.1-sol). Static work requested after display's r18 still found
Preferences inside our eager verifier. No Apple process was launched, no
container/prefix was touched, no provider was installed, and no full-suite
sweep was started. The measured Blocker and acceptance gates are unchanged.

XNU does not hash all code pages at registration. Read-only tag
`xnu-12377.1.9`: `bsd/kern/kern_descrip.c:4072-4109` reads only the signature;
`bsd/kern/ubc_subr.c:359-470,504-662` validates its structure and directories;
`:4050-4070` rounds the 32-bit codeLimit to the signature's page size and
computes the selected CodeDirectory's cdhash. `kern_descrip.c:4126-4137`
returns that rounded extent in fs_file_start, relative to the slice.
`ubc_subr.c:5868-5919` hashes actual code pages at page-in, reached from
`osfmk/vm/vm_fault.c:8196-8205`. In dyld-1378,
`dyld/dyldMain.cpp:348-365` and `dyld/DyldDelegates.cpp:644-675` require the
returned extent to reach the signature offset before mapping/using the image.

The adapter now reads only the signature, validates all indexes, selects the
strongest of XNU's four supported hashes, computes the cdhash, validates
auxiliary signed slots 8–11, and returns the rounded end offset. Structural
errors use EBADEXEC (85); missing/corrupt auxiliary data uses EPERM (1); an
oversized blob uses E2BIG (7). EOF zero-fill and read-error precedence follow
the public x86_64 fcntl path. Buffers are bounded; the production payload has
no undefined symbols and its largest frame is 16,800 bytes.

**AMFI trust remains absent (pre-existing):** no CMS/certificate-chain,
revocation, entitlement-policy or Apple-platform trust evaluation is
implemented. XNU delegates that decision at `ubc_subr.c:4795-4810` and
requires Apple-platform signing for command 83 at `:4833-4839`. The user
explicitly approved retaining this gap. Parsing and computing cdhash is not
proof that AMFI would accept it. XML/DER entitlement policy, vnode signature
caching and revalidation are not claimed.

**Deferred page hashes are not enforced by us:** the Linux mapping/page-in
path has no validation hook. Removing eager hashing follows XNU's registration
boundary, but does not implement XNU's later rejection of altered code pages.
The mounted runtime is immutable during a call; the bounded rereader does not
provide an atomic snapshot of concurrently modified input.

Eighteen focused tests pass, including 2,438 comparisons against unchanged
functions compiled from the pinned XNU source with independent OpenSSL digests.
Preferences, Foundation, UIKitCore and libxpc match XNU's returned extent,
cdhash and errors with **zero code-page reads**; synthetic malformed indexes,
directories, scatter tables, strings, special slots, truncations and I/O
errors are covered. No original Apple binary is executed by these host tests.

The test child's first shared full sweep mixed its already-loaded old
codesign tests with the new verifier and failed those expectations; its
stable-source rerun remains pending. This is not a full-suite green claim.
The requested 60-minute commit hold elapsed with no test-fix commits.

Frozen candidate `/mnt/DATA/xsim-linux-cache/kernel-codesign-xnu-semantics-20261110-r2/provider`,
snapshot SHA `3c447d0b0990021609ec4e1a897777e4efd16a7860d36c2d87509e1e9c1adacd`,
parent `16648a8f72abb14f53ece75fc775f96b88d239cd0b8516c965bfebce1a3e467d`.
All 824 files are hash-verified/read-only. Only Darling's injected dyld payload
changes; the trampoline and bytes outside its reserved region are identical.
Source and build receipts are frozen with it. Display's next measured run
must establish whether this reaches Preferences' FrontBoard handshake.

## Offline: batched signature reads preserve verification results; provider 16648a8f, 2026-11-10

Evidence `.cache/evidence/kernel-codesign-read-ahead-20261110-r1/report.md`
(OpenAI gpt-6.1-sol). This is static kernel work requested against the display
owner's r17b measurement; the Status block points to that existing capture.
No new live blocker, acceptance gate or metric is claimed. No Apple process
was launched, no prefix was changed, and the provider was not installed.

`native/codesign.c` now reads ahead in 16 KiB code spans and 1 KiB expected-hash
batches. It retains the original page boundaries, SHA-256 computation,
validation checks, error order and covered range. Failed/short speculative
reads fall back to the original 256-byte/32-byte requests when needed, so an
early bad hash still takes precedence over a later truncation or read error.
The buffers total 17 KiB; the actual freestanding compiler reports an
18,144-byte verifier frame, plus small caller/hash-helper frames. No heap,
file-size-dependent allocation or new runtime dependency is introduced.

The frozen old verifier from `99c446ef` and the new one agree on five signed
Mach-O slices (Preferences, Foundation, UIKitCore, libxpc and MIL), synthetic
malformed signatures, all byte truncations/corruptions of a multi-page small
fixture, page exponents 1/6/8/9/12/14/20, short readers and injected read errors. MIL is
read directly from the read-only universal runtime file because no thin MIL
fixture exists; only its x86_64 slice is verified. It covers 12,899,920 bytes:
53,544 reads become 890 (60.16× fewer, 98.34% reduction), with identical success
and covered output. Thirteen focused verifier/provider tests pass.

Read-only XNU `xnu-12377.1.9`, commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`:
`bsd/kern/kern_descrip.c:3989-3995,4031-4038` sets the simulator policy and
revalidates cached signatures; `:4072-4109` reads the signature blob and adds
it; `:4126-4137` returns its end offset. `bsd/kern/ubc_subr.c:359-470,504-606`
validates directory/blob structure; `:4795-4839` applies MAC signature policy
and requires Apple platform signing for the simulator command;
`:5868-5919` hashes and compares mapped pages, including partial final pages.
XNU rounds its stored end offset to hash-page size at `:4050-4054`; this task
preserves our existing exact `covered` result and integrity-only scope,
including its pre-existing differences from XNU trust/format policy.

Frozen provider
`/mnt/DATA/xsim-linux-cache/kernel-codesign-read-ahead-20261110-r1/provider`,
snapshot SHA `16648a8f72abb14f53ece75fc775f96b88d239cd0b8516c965bfebce1a3e467d`,
parent `cb54fdc0e9a4888a0155c55a7eca398c846b4efa9b4578377fbdbf61a6089d75`.
Only Darling's `dyld` runtime payload changes. The old injected payload is
reproduced byte-for-byte before replacement; its trampoline and every byte
outside the reserved adapter area remain identical. All 814 manifest files
and directories are read-only and every payload hash is verified. Source,
build-command receipts and the full inherited installation maps are retained.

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

