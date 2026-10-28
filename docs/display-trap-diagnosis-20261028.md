# Static trap diagnosis, 2026-10-28

Original stream summaries, copied strict-generation logs and source/manual pins
are retained under `.cache/evidence/display-trap-static-20261028-r1/`. The proposed
observer change below remains unimplemented and unqualified.

The exact duplicating debugger event/resume decision is **not established** by
these recordings. High confidence: the observer overdelivers non-SI_TKILL traps
without an extra Python-visible signal stop. Medium-confidence candidate: a
pending SIGTRAP survives GDB's all-stop breakpoint step-over/resume bookkeeping
and global SIGTRAP pass permits its delivery on a different internal resume.
Whether that trap is the previous genuine int3 or an internal debugger trap is
unproved. No new qualification, original runtime advance, or acceptance credit.

Read-only inspection only. No tests/probes, original execution, debugger attach,
signals, container operations, tracked edits, commit, delegation, or live-state
changes. Outputs are this directory and matching .cache/large directory only.

## Exact evidence and qualification boundaries

The original source pins still match the files inspected:
observer ea9941b4c5804a6f3f92c6e4e838ff6dcf44418e0f2f14188f73c578f4f9aff4;
fixture c8c6e3ac0299b1a953d4404aed419a5efe9035d4346c36fbbb216a03ab0d66d7;
test f8216141530e06462f3ad3485e2863e453a62e15ae44d07e5a46a2be42cadf6c.
source-pins.json pins inspected scripts, stdout, counts, wait receipts, results,
source and local manual. stream-summary.json carries exact retained results.

Strict normal/fault generations are host tmpuuf92x53/tmp964i7v68 and container
tmpqd4ee9dv/tmpk2x9wjg1. Their attached instruction counters are respectively
52/51 and 50/47. All four baselines are exactly rt32/raised32/instruction32.
All four streams expose exactly 32 code=-6 and 32 code=128 signal stops, eight
of each per worker thread 2..5, plus 65 hardware hits and 33 target captures.
There are zero exposed XSIM_SIGNAL code=2 or code=4 stops. All four result
receipts give debugger exit0, detach marker present, helper wait list empty.
Normal child exit78 and fault child -11 are retained in strict qualification
stderr; these are Linux ELF fixtures on the host and inside xsim-display,
not Darling processes or original launchd qualification.

The named host-normal/host-fault mirrors now contain 55/48, unlike the historical
strict report's 52/51 and later report's 51/51. Do not join their counters to the
strict stderr. Their generated script/result observer SHA is the same; they too
expose exactly 32+32 signal stops. Original tmp* generations avoid this mutable
mirror ambiguity. Copied, bounded raw streams and generated scripts are under
.cache/large/display-trap-static-20261028-r1/, alongside compact events.
The compact last_reported_thread/last_switch_lwp fields are textual context,
not the actual selected thread at callback time, which the recording lacks.

## What the saved stops actually show

Strict host normal stdout:16..24 shows thread2/LWP1243782 at pthread_kill
PC0x72cf0789ec0c with code=-6, followed by worker line30 with code=128.
The latter is immediately after the source int3 at fixture:29; no exact numeric
PC or full siginfo is saved for this signal stop. Thread3/LWP1243783 then stops
at pthread_kill with code=-6 at lines26..29. XSIM_ENV_HIT1 appears at line30,
before the switch to LWP1243782 and the thread2 breakpoint report at line33.
Thus assigning the callback marker to the preceding displayed signal thread is
wrong. Container normal:9..25 has the same ordering, with pthread_kill
PC0x730b06e5cc0c and thread2's int3 at worker line30.
Hardware capture register dumps show rip0x401325 at key with RF set; blob is
0x401340. These PCs do not identify the handler's extra trap provenance.
No per-delivery handler PC, si_code histogram, pending siginfo for other threads,
ptrace resume arguments, or internal wait/step-over log is saved.

Observer source:23 globally enables SIGTRAP pass. Lines47..62 reset a global
hit bit, execute one command, then select signal0 for hardware callbacks or
code2/4, otherwise continue. stop events are saved at :28..30 but never used
for this decision. A code=-6/128 stop with no callback bit therefore selects
continue; each hardware hit selects signal0. These are reconstructed branch
choices from script/source, not emitted command logs. Actual selected PTID and
resume signal at each internal resume are unknown. There are no explicit
single-step commands; GDB can single-step internally to pass a breakpoint.

The fixture:12..16 counts *every* non-SI_TKILL SIGTRAP as instruction_count.
Consequently the +20/+19/+18/+15 cannot establish duplicated genuine int3
specifically. It could include debugger trace/hardware traps or other injected
trap provenance. Do not infer extra int3 execution from this counter.

## signal0, continue, and all-stop accounting

Local GDB17.2 manual gdb.info:17894..17921 says signal0 suppresses a signal on
the selected thread, which need not be the last stopped thread. It cannot
itself inject a nonzero trap. set confirm off removes the wrong-thread
confirmation safeguard. No observed command changes threads here, so an actual
wrong-thread suppression is not demonstrated. A global hit bit is nevertheless
not a reliable event/thread identity and should be removed.

Manual:5926..5932 says continue passes a pending signal when pass is enabled;
:6064..6085 explains that all threads may run on resume and other threads can
preempt even a single step. :47369..47386 describes internal breakpoint
step-over. This supports investigating pending trap delivery during hidden
resumes, not claiming a particular GDB implementation bug. The absence of
exposed code2/4 stops means the existing siginfo suppression branch never
addresses these extra deliveries. Repeated SignalEvent-only filtering at the
same outer loop cannot account for invisible internal resumes either.

Local host executable resolves to Nix gdb17.2; the installed manual is pinned.
A local source derivation names gdb17.2.tar.xz but the archive is absent. No
matching infrun/linux-nat source was obtained, installed, or downloaded.
Container GDB version/build is not pinned by these result receipts; do not
assign host17.2 to it. Host stderr also reports rejected/mismatched libthread_db;
container stderr differs. Neither diagnostic proves the common failure cause.
No XNU semantics are inferred here; this is Linux ptrace/GDB bookkeeping.

## Concrete minimal candidate patch, not applied or verified

Change tools/observe_display_client_exit.py script/environment_breakpoints:
1. Use `handle SIGTRAP stop print nopass` for debugger-owned internal traps.
   At a genuine SignalEvent explicitly resume its saved stop thread with
   `signal SIGTRAP` once. This command bypasses the handling table per local
   manual:17916..17921. Preserve genuine raised and instruction traps, and
   genuine user/queued trap origins; do not restrict delivery to SI_TKILL.
2. After each gdb.execute returns, save selected thread object/PTID, event
   type, event details where supported, PC, full siginfo and breakpoint IDs.
   Classify registered BreakpointEvent as debugger-owned and use ordinary
   `continue`, letting GDB account for step-over. Remove global hit-bit resume
   policy and blanket code2/4 suppression. Non-debugger SignalEvent(SIGTRAP)
   must be delivered once to its recorded thread. Unexpected ambiguous traps
   invalidate qualification; do not silently discard them or declare success.
3. Log that saved identity and exact action immediately before each resume.
   Keep SIG35 nostop/noprint/pass. Keep detach outside callbacks and retain
   fault capture/detach with pending fault delivery, and the unconditional
   require_environment_capture guard. No manual PC advance or single-step.

This is the smallest candidate that prevents global pass from leaking debugger
trap state while explicitly preserving real traps. It is not a proven fix.
If hidden real signals are lost by nopass, reject it; the missing internal
resume trace is then needed before selecting another design. A pass-policy
variant that only replaces hardware signal0 with continue isolates whether the
manual command, rather than global pass, is necessary to reproduce the failure.
Do not change both policies without keeping those separate controls.

## Discriminating validation for the implementing owner, not executed here

Change tools/display_environment_fixture.c and tests/test_display_environment_fixture.py
only in that owner's implementation round. Preserve the four-worker/eight-loop
baseline and normal/fault variants. In an async-signal-safe fixed array record
handler thread/worker, iteration, signal, si_code and ucontext PC, without
printing from the handler. Assert eight real-time, eight SI_TKILL and eight
post-int3 deliveries per worker, no code2/4/unexpected trap deliveries, exact
rt32/raised32/int3 32 totals, hardware65/target33, debugger0, normal78/fault-11,
clean detach and zero helper survivors. Print records after joins.
Add a separate fault-before-blob variant to verify observer fault handling
while attached; existing fault is raised after blob detachment, so it proves
post-detach natural delivery only. Keep existing exact expectations unchanged.

Future fixture-only comparison: current policy; pass + hardware continue;
nopass + explicit genuine delivery. Retain normal/fault raw logs for each and
repeat the exact-count test under multithread scheduling, without changing
deadlines. Save `set debug infrun 1` and `set debug linux-nat 1` logs if supported
by the pinned GDB. Join every wait PTID, stop_signal, PC, single-step flag and
actual resume signal to handler records. Duplicate code128 at the same worker/
iteration/post-int3 PC identifies real-signal replay; code2/4 at breakpoint or
stepped PCs identifies debugger leakage. An extra delivery with no outer stop
but a nonzero internal resume localizes the missing decision. If signal0
removal alone restores exact counts, prioritize its interaction with internal
step-over; if only nopass+explicit passes, prioritize pending trap pass-through.
All variants must preserve ordinary signals and natural faults.

## Continuation and stops

No capacity/filter stop in this task. Preserve the three original r1 attempts
as closed and original environment attach as unconditionally guarded. Bootstrap
owns its fixture repairs; the other display agent owns original controller-route
analysis. No changes to either. Continue in CLAUDE.md provider order Codex,
Claude if rejected/at capacity, then GLM5.3 after both reject, retaining the
unchanged brief and exact stop evidence; an all-three filter stop remains binding.
This report supplies preparation only. Commit not applicable.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
