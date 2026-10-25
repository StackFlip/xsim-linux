# Auxiliary Mach transport

## Status

Blocker: No failure remains in original launchd_sim's measured proc_info call 7 shutdown of distnoted and relaunch; bootstrap has not yet received the paired repair for its full daemon graph.
Evidence: .cache/evidence/native-proc-terminate-20261025-r1/report.md
Next: Bootstrap should receive the frozen paired server and host client, then measure its own original child termination, wait and relaunch before widening the daemon graph.

## Original distnoted termination, wait and relaunch, 2026-10-25

Evidence: `.cache/evidence/native-proc-terminate-20261025-r1/report.md`.

The authenticated r44 handoff identifies actual host proc_info call 7 returning
raw -45. The narrow repair adds registered-target termination to retained server
a8e83400 and a checked call-7 adapter to retained host client 8a2a96f9. The other
eight auxiliary companion providers, signal-count sources, old RPC protocol and all eleven
existing MIG routines remain unchanged. The original fcntl and timed OFD segments,
old adapter/data segments and relocated LINKEDIT bytes remain identical.

The backend captures the calling thread's selected Darwin credential, resolves
the actual registered target, checks self/init, UID permission, known no-profile
state, process/task lifecycle and supported task policy. A retained registration
lifetime and newly pinned Linux pidfd exclude PID reuse. The admitted untracked,
unthrottled route selects SIGTERM, records the real task termination attribute,
and sends a process-directed pidfd signal. Delivery failure restores the policy
fields. Unsupported policy, suspended, unknown-profile and unresolved credential
cases keep truthful errors. No dirty-tracking, signing or held identity work opens.

Final public controls return the correct errors for invalid, absent, stale, self,
init and credential-denied targets without overwriting output. Actual child signal
receipt and public wait status 10752/exit 42 pass. A default-fatal child has public
wait status 15. Caller and peer survive until the peer's separately labeled authored
cleanup. The earlier 90-second authored control times out during child startup;
its survivors receive recorded cleanup and are not natural-exit evidence.

Exactly two original windows run on final server ab12ac16 and prefix
`/mnt/DATA/xsim-linux-cache/pt2`; the staged third is unused. First parent is
Linux 1159691/start 2760954, Darwin 39; child 1159710/start 2766681, Darwin 56.
The subsequent original relaunch has parent 1159766/start 2776042, Darwin 82,
and child 1159785/start 2781613, Darwin 99. Both freshly authenticate original
mapped images and instruction sites. Real NOTE_SIGNAL/data 1 reaches copyout
and the original callback in both windows. Alternate call VM 0x100019fdf reaches
actual proc_info(7,child,0,0,NULL,0), raw 15 and public result 15. The public
proc_terminate returns 0/output 15. Original launchd_sim's paired waitpid returns
the exact child PID and reads raw status 15, proving actual child SIGTERM exit
and reap. Both parent tracer waits are raw 0. Neither window sends a cleanup
signal. Host unload lasts 8.935/9.734 seconds; the original wait result follows
the operation return by 0.525/0.540 seconds. This proves the minimal graph's
shutdown and subsequent original launch, without clearing the full-daemon gate.

The exact adapted frozen r44 observer passes synthetic ordinary signals,
breakpoint trap, fault and bounded detach before either original attachment.
All 15 focused checks pass. The final sequential full suite passes 745 tests,
zero skips, in 384.344 seconds after cleanup. All 362 tools/tests Python hashes
remain unchanged; all 292 fixture Docker commands route only to aux. Fixture
mounts are removed and host mountinfo matches. Final live owner checks pass
on the same server, installed/overlay/frozen hashes and preserved stopped
candidate, with no original/wrapper or tracer.

Frozen paired receiving capsule:
`.cache/large/native-proc-terminate-20261025-r1/provider/snapshot.json`, SHA-256
`7114ce7895d6a559fbb54467e18ef7a568543ceaa4ae7297205d8bd576970233`.
It pins supported a8e83400/8a2a96f9 installed bases, bootstrap composition
ae95256f, exact receiving checks and two-file rollback. Its deterministic tar
has only the server and host client. All thirteen payloads and the manifest
are read-only. Full tested auxiliary composition is 90b810d9; overlay remains
`/mnt/DATA/xsim-linux-cache/native-parent-signal-count-20261025-r1/overlay`.
Retain server 1159596/start 2745233. Stopped sc2, pt1 and lc1b artifacts remain
preserved. Only aux is entered; bootstrap receives separately. PORTING, metrics
and all four GUI acceptance checks are unchanged.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Original signal count reaches the shutdown callback, 2026-10-25

Evidence: `.cache/evidence/native-parent-signal-count-20261025-r1/report.md`.

Composed only process signal publication/counting over exact retained server
f6a7f7d9, preserving its other accepted changes. The complete source comparison
changes only thread.cpp and kqchan.cpp. The independent review also identifies
a preexisting asynchronous readiness deque race. The composition adds the same
mutex used by publication and read/clear. A concurrent test compiles the actual
patched method; its unlocked mutation fails. Generated RPC hashes stay equal.
SI_USER/SI_QUEUE remains the explicit scope, including the observed SIGTERM.
SIGCHLD/CLD_EXITED and other kernel process-signal codes are not added.

On final server a8e83400, live controls prove acknowledged observations while
another subscription is disabled, count2 on re-enable, read-clear, independent
delete/recreate, unchanged masks/dispositions, truthful subscription errors and
ordinary process lifecycle coexistence. Original libdispatch receives count1;
default-fatal controls on the first composition retain public wait status15.

Five controller attempts contain exactly three original windows. Two preparation
failures execute no original. Two originals fault before activation; the qualified
fault reader identifies `could not create temporary state directory`. The direct
round controller had skipped the existing generated fresh-prefix setup. Absence
of /private/var/tmp is measured, and the generated mkdir/chmod1777 commands fix
that prerequisite on the same server. The third original window advances.

Original launchd_sim Linux915/start2472358, inner PID73, registers its actual
SIGTERM source with return0. Descriptor14 returns command5/code0/NOTE_SIGNAL/data1;
copyout has ident15/filter-6/data1 and the selected unote. Original merge, invoke
and callback VM0x100028b8d all match the current source. Callback arrives 1.555541410 seconds
after the collected SIGTERM stop. Original domain shutdown selects actual
distnoted service PID89, Linux933/start2477533, and reaches its service-removal
and service-stop entries in state4. The selected termination wrapper remains
unhit. Main-parent tracer wait is raw0/exit0; the host parent's own wait is unknown.
The child stays alive 25.198454061 seconds from unload start and receives the sole explicit
original cleanup pidfd SIGKILL, separately recorded with its final raw9.
No child-directed termination, natural child exit or original child reap is proved.

Retain aux prefix `/mnt/DATA/xsim-linux-cache/sc2`, overlay
`/mnt/DATA/xsim-linux-cache/native-parent-signal-count-20261025-r1/overlay`,
server743/start2443498 and full composition b34023a0. The stopped lc1b candidate,
overlay, prefix markers and socket inode remain unchanged; its installed bytes
are preserved separately. No lc1b source is used. Only aux is entered.

The frozen server-only handoff is
`.cache/large/native-parent-signal-count-20261025-r1/server-provider-v2/snapshot.json`,
SHA-256 `d9ec26a92c0f880deb9cad1df06ed8a3b3a3a334f00bcc284af3927ecfc9c1e6`.
Its README pins supported server f6a7f7d9 and bootstrap composition 664fe3ee,
receiving checks, fresh-prefix setup and rollback. Only darlingserver changes;
bootstrap adoption belongs to its separate owner round. No PORTING row, metric,
held brief or GUI acceptance check changes. After original cleanup, all5 focused
checks and the sequential full suite pass734 tests with zero skips. All359 Python
source hashes stay unchanged;292 fixture Docker commands route only to aux.
Fixture mounts are removed and host mountinfo matches. Final live owner checks
pass on the same server, installed/overlay hashes and preserved stopped artifacts,
with no live original/wrapper or tracer.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Signal-route observer preparation stopped by user, 2026-10-24

Evidence: `.cache/evidence/native-signal-source-route-20261024-r4/report.md`.

No original/server/Darling operation occurred. Static route checks pass three
images/ten sites. Retained startup tests pass8/8; latest route tests pass8/10,
with time-bound failures before SIGTERM census and event exhaustion. All failed
attempts remain preserved. Four lifecycle tests pass on host and aux, with
symlink-entry ownership/xattr closure unproved. Exact frozen observer and
managed two-image receiving qualification remain incomplete. Release review
finds wrong optional route-source hash authorization, stale unload-marker
release on exhaustion/detach, and an external census race. Legacy send/return
short reads also need review. Draft live scripts are unqualified and unreleased.

User requested wrap-up before any original attempt. Final passive aux inventory
passes in0.245s: exact three persistent live tuples/69 old zombies, zero tracer,
accepted bytes/current inodes, mounts and31 restorable metadata entries match.
No cleanup or metadata correction was needed; no baseline/unknown process was
signaled. Historical socket-inode/ctime/file-type caveats remain. Status and
all runtime gates stay unchanged. Full green integration remains694/0/0/0 at
0a482b20, receipt4194f1cd. Resume with the recorded observer/release qualification
failures, then exact frozen host and managed receiving controls. No original
launch is authorized by this checkpoint; held mechanisms remain held.

## Original source setup and activation return observed before unload, 2026-10-24

Evidence: `.cache/evidence/native-unload-setup-20261024-r3/report.md`.

One qualified early capture reuses wl75b, the accepted providers, r1 overlay
and frozen bootstrap-core-v14 adapter. Original launchd_sim2430573/start5192595,
Darwin136, follows the authored managed wrapper through two same-PID execs.
The frozen observer stops at the successful executable mapping syscall exit,
authenticates the original8ec3 image and slide0, and arms hardware before
original instructions resume. No late attachment, software breakpoint, inferior
call, Apple edit, provider installation or new prefix occurs.

Original Paths lookup returns0x702a21404f10, its array type matches, and setup
observes that retained nonzero pointer. The guard passes. signal(15,1) returns
prior disposition1, not an integer success status. Source creation returns
0x7fbe09704980 with actual signal type/handle15/mask0/queue arguments.
Context registration uses domain0x702a13809600, handler registration selects
actual callback0x100028b8d, and the activation tail has that same source.
The actual saved stack return0x10001043b authenticates and is hit. No status
is inferred from the void activation API. Nested Bootstrap.Paths was already
correct; neither a fixture schema correction nor a runtime fix is claimed.

Original distnoted2430608/start5209191, Darwin167, authenticates its mapped
2c42 image, actual PPid2430573 and exact argv against the single staged job.
The observer authenticates the atomically published child join before the
final unload marker. Host unload returns0 in20.557747020s. Parent SIGTERM is
observed on TID2430597, then all five final tracked threads terminate with
actual tracer raw9. Separate passive samples also record raw9. The callback
and selected service call/return remain unhit. Observer exits0 in127.670939642s
with no remaining tracer or detach error. Its80 events and60 per-thread
hardware intervals retain actual coverage. Independent exhaustive task-ID
coverage at SIGTERM was not captured; callback coverage starts at the guard
phase and service coverage starts at activation-return/final unload.

The same child remains sleeping/TracerPid0 through45.004901153s after unload,
then its original mapped bytes and live16 are reauthenticated. Its actual PPid
has become owned host launchd2430391. Actual runtime-domain membership, public
proc_terminate entry, selected child operation, delivery and original waiter
remain UNKNOWN. No direct original child SIGTERM control repeats. The minimal
one-child graph cannot clear full bootstrap shutdown or any acceptance check.

Frozen observer snapshot8d3e07ea/source94a8ce0c passes8 exact host tests,
including ordinary SIGRTMIN+1, handled int3, actual fault, newborn-worker
hardware hit, repeated exec and bounded detach. The receiving authored-only
run exits0 in20.175399114s and joins the same PID/start, live host-job PID,
mapped helper and actual public Task4 manager query across exec. Port-name
equality alone is not context proof. Its later job-status query returns
unknown response, so its terminal wait status remains UNKNOWN. Prior failed
observer qualification and authored staging preparations remain preserved.
Own fixture tool/test pass two focused tests; no broad suite runs.

Public owned shutdown returns0; actual subreaper waits server2430376/raw9 and
host-launchd2430391/raw9 are cleanup results. Whole-owner lifecycle exits1
after1326.094s because complete metadata restoration asserts the old socket
inode. The first recovery also fails because it wrongly expects a directory.
Actual stat proves .darlingserver.sock is a Unix socket. Corrected recovery
exits0 in0.101s and restores31 saved restorable metadata entries. Accepted
provider/overlay bytes and inodes, current marker, prefix inventory, selection
and mounts match actual entry. Socket inode160664337 became160671135 and is
not restored; ctime is nonrestorable and full entry file type was not saved.
The historical socket-entry atime gap and earlier metadata failures remain.
Recovered census exits0 in0.131s with three exact persistent live tuples,
all69 old zombie tuples, UNKNOWN GDB untouched and no server/helper/tracer.
Final independent closure and source/file inventory follow document writes.

No Blocker change, metric, acceptance, PORTING, README, coordination or other
owner mutation follows. Every semantic/filter stop, especially kernel
validity r6, remains binding. Only own tool/test, this note and live/result
evidence are authored here; parent integrates without a child commit.
Model OpenAI gpt-6.1-sol, high reasoning, priority service.

## Original parent exits with SIGKILL; shutdown setup remains unobserved, 2026-10-24

Evidence: `.cache/evidence/native-unload-fanout-20261024-r2/report.md`.

One qualified original capture reuses aux prefix wl75b and the unchanged
accepted providers, r1 symlink overlay and frozen bootstrap-core-v14 adapter.
Original launchd_sim2430101/start4964891, namespace19, parents original
distnoted2430116/start4967091, namespace34. Both mapped images authenticate
through map_files. The single staged child job matches r1 after authored
path/UUID normalization. Runtime System/iOSUser membership remains UNKNOWN;
this minimal auxiliary graph cannot clear bootstrap's broader shutdown.

Three hardware sites cover callback0x100028b8d and service-selector
call/return0x100019d65/0x100019d6a. Armed monotonic_ns50032293326587 precedes
host parent-job unload. Parent SIGTERM is observed at50045729550829; callback,
selected wrapper call and matched return remain unhit. Parent exit is observed
at50065739691175, after33.446365s of armed coverage. GDB reports SIGKILL and a
separate passive /proc sample records terminal raw9. These are not an original
waitpid result. Unload returns0 in20.507046s; distnoted survives51.336943s after
it. Child delivery, public proc_terminate entry/branch target, raw output and
original waiter remain UNKNOWN. No direct original SIGTERM control repeats.

The exact initial five GDB thread IDs match the passive task census. GDB's
different-PID-namespace warning remains a coverage limit. Setup entry, retained
Bootstrap.Paths guard, signal disposition/source creation and activation are
unobserved because attachment is late. An unhit callback proves no setup cause;
that missing setup coverage remains the next unresolved question. No backend
change, blocker clear, metric or acceptance change follows.

Frozen observer d2fc8e7c/snapshot71a5b578 passes nine focused host tests and
exhaustive hash/read-only verification before attachment. Three exact frozen
synthetic fixture replays also qualify the receiving aux environment for kill
and service-selector signals/trap/fault and bounded detach. Failed compiler
preparation, receiving-harness mistakes and an initial startup pipe/outer-bound
failure remain. Corrected observer exits0 in33.684918s; whole-owner subreaper
exits0 in504.672982s with outer2300s, longer than observation75s/flush20s and
cleanup. No broad suite runs during bootstrap r36.

Public owned shutdown returns0. Actual subreaper waits record helper2430308/raw0,
server2430063/raw9 and host-launchd2430078/raw9 as cleanup, not original daemon
shutdown. Helper2430308 lacks a pre-exit executable role and stays UNKNOWN.
Final passive inventories retain all69 old zombie tuples, UNKNOWN GDB untouched,
three persistent live processes and no server/bridge/tracer/owner survivor.
Accepted bytes/inodes, actual-entry saved metadata, prefix entries, selection
and mounts restore. Current marker inode is preserved. Historical prefix-atime
and exact-two failures, nonrestorable ctime and an uncaptured first-entry socket
directory atime remain explicit. Frozen observer and receiving prerequisites
are preparation for the owning bootstrap graph. All semantic/filter stops,
especially kernel validity r6, remain binding. No staging or commit by this
implementation child. Model OpenAI gpt-6.1-sol, high reasoning, priority service.

## Original distnoted receives direct SIGTERM but survives parent unload, 2026-10-24

Evidence: `.cache/evidence/native-daemon-shutdown-20261024-r1/report.md`.

The historically counted imports/distnoted-unload obstacle remains open.
Original distnoted 3018436/start4004666, image 2c420976, reaches its authenticated
CFRunLoopRun return 0x1000036dd under a minimal original launchd_sim parent.
Its real SIGTERM disposition is default. Parent unload exits 0 in
20.562642s. Distnoted has no observed SIGTERM
and survives another 45.051815s while its original parent is
already absent. A separate public kill(71,SIGTERM) succeeds. The observer sees
sender 110, default self-redelivery 71 and actual target exit; the passive
Linux terminal status is 15. The original parent's public waiter is UNOBSERVED.
No ignored handler or missing signal backend is proved. Parent shutdown
handler/fanout remains the next boundary, with no blocker clear or count delta.

Two focused tests qualify the exact signals-only observer using two threads,
SIGRTMIN+1, handled int3, SIGTERM, actual fault and detach before its sole
original attachment. The full observation record completes in
104.352985s, but its outer 100s wrapper times out,
losing final stdout and outer exit code. No driver qualification or clean
shutdown is claimed. Earlier preparation and synthetic failures are retained.

The one authorized integrated suite passes 613 tests, zero
skips, exit0 in 288.147835s, including both new owners'
observer cases. All 787 tracked/new source hashes remain unchanged; normal
host /tmp, pinned GDB and fresh writable DATA fixtures are used. All
292 fixture Docker commands stay in aux. Exact tested
base commit, source tar/manifests, environment and streams are in
`runs/integrated-suite.json` under the evidence path.

Eight accepted installed bytes/metadata/inodes, overlay and selected wl75b state
restore. Startup after a failed stale-marker guard replaced its inode; old
contents/mode/owner/times restore, but that inode and ctime are not restorable.
Owned server shutdown is authenticated and its new subreaper reaps its own
server/host-launchd raw 9 cleanup statuses. Pre-suite census is 3 persistent
live and 69 zombies, +1 from entry68. The new exited GDB helper 3018678/start4020507
lacks a prior live tuple and stays UNKNOWN. No old zombie is touched or removed;
historical exact-two stays FAILED. Final post-suite/archive/commit passive
receipts follow. No backend patch, provider release, other-owner entry, held
experiment, Apple edit, PORTING/metric or GUI acceptance change occurs.

## SIGTERM dispatch signal loss reproduced and corrected

The round-5 libunwind result below is closed history. An exception escaping
Apple's dispatch block is fatal by Apple's intended personality semantics;
its x86_64 link defect changes the fatal signature, and rule 1 excludes edits
to those bytes. This dispatch instead targets acceptance check 2. Bootstrap's
round-5 original logd, notifyd and runningboardd survived the 45-second cleanup
bound after launchd_sim unload and needed SIGKILL. Their original shutdown is
not replayed here, and acceptance check 2 remains unverified.

### The source-owned process pair

`native/aux_sigterm_probe.c` runs A and B under the unchanged original iOS
libraries. A uses public `posix_spawn`, waits for B's readiness, sends public
`kill(child, SIGTERM)`, and checks public `waitpid`. B creates its own session
before readiness, isolating the existing default-redelivery process-group
behavior. This does not accept the separate shared-group signal controls or
install the dormant redelivery provider from the older signal notes.

| B's state | Accepted timer provider before this fix | Final signal provider |
| --- | --- | --- |
| Default disposition, blocked in `mach_msg` receive | Pass, child status 15 | Pass, child status 15 |
| Default disposition, blocked in `kevent64` | Pass, child status 15 | Pass, child status 15 |
| Ignored SIGTERM, registered dispatch signal source on a serial queue, main thread in `CFRunLoopRunInMode` | Fail, no callback after 8 seconds, fixture exit 6 and SIGKILL cleanup | Pass, callback count 1, child status 0 |

The dispatch fixture reads back disposition `SIG_IGN` only after its
registration callback. A retained idle CoreFoundation source keeps the main
runloop waiting. Original mapped library hashes include libdispatch
`c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459`,
libsystem_c `a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928`
and CoreFoundation `ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9`.
The original runtime image SHA remains
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

### Where the signal was lost

The failing capture observes Linux SIGTERM with `si_code=0` in B's worker,
then darlingserver's `sigprocess` returns signal 15, and the client returns
from its ignored-signal path. GDB's breakpoint in our
`evfilt_signal_copyout` never fires. The old backend creates Linux signalfd
and blocks the signal only in the registering thread. Another unblocked
worker handles and consumes the signal, leaving signalfd unreadable. The
loss is between real Linux signal delivery and the kqueue signal knote,
not in A's kill or the default-fatal Mach wait.

The default Mach capture also records `interrupt_enter` aborting the pending
receive with `MACH_RCV_INTERRUPTED` (`0x10004005`), followed by default signal
termination. The default kqueue capture observes SIGTERM and actual signal
termination while B is in its kevent wait. No backend wake defect is
reproduced in either default case.

### Narrow backend change and XNU references

`native/patches/darlingserver-signal-knote.patch` posts process-directed
signal observations to self-only subscriptions on the existing process
channel before the client applies `SIG_IGN`. Each channel maintains its own
real count, including while delivery is disabled. Thread-directed
`SI_TKILL` is excluded; signal-channel retargeting and invalid subscriptions
return errors. Existing process lifecycle subscriptions discard these signal
notifications.

`native/patches/libkqueue-signal-process-channel.patch` replaces signalfd
with that channel for EVFILT_SIGNAL. Copyout returns the actual accumulated
count. Enable and disable change epoll delivery while keeping the subscription;
delete closes it. Registration does not replace the public disposition or
change a signal mask. The two builders apply and hash these patches. Native
adapter module sources, including workloop, equal the accepted timer snapshot.

The user's read-only XNU `xnu-12377.1.9` reference defines SIGTERM as `SA_KILL`
in `bsd/sys/signalvar.h:145`. In `bsd/kern/kern_sig.c`, positive-pid `kill`
calls `psignal` at `:1392-1413`; `psignal` enters the common path at
`:2584-2587`. That path posts `NOTE_SIGNAL` before discarding ignored signals
at `:2125-2138`, excluding `PSIG_THREAD`; default-fatal signals call
`thread_abort` at `:2496-2510`, while other interruptible waits use
`thread_abort_safely` at `:2553-2560`. The default catcher terminates the
current process at `:3087-3088,3183-3186`. Signal knotes attach only to the current
process at `:3254-3267`, increment a matching signal count at `:3300-3314`,
and copy and clear that count at `:3344-3351`.

For libdispatch, the pinned upstream reference is commit
`2361ffb78a76f7ee488cd052eb0bc5c767118bf9`:
[`src/event/event.c:312-321`](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/event/event.c#L312)
defines its signal source as EVFILT_SIGNAL with EV_CLEAR and additive data;
[`src/source.c:1177-1217`](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/source.c#L1177)
merges the event and wakes the source's target queue. The actual runtime
library result is measured separately above.

### Final measurements and retained failed attempts

The three final pair runs exit zero in
54.160, 58.831
and 57.467 seconds. All three GDB observers exit
zero. The dispatch trace records Linux SIGTERM, then
`SIGNAL_KNOTE_COPYOUT_RETURN 0 COUNT 1`, and normal exit. The shared observer
policy passed `tests.test_aux_timer_observer` in the owned container against
SIGRTMIN+1, a breakpoint, a program SIGTRAP and a final SIGSEGV before live
attachment. Breakpoints are in our adapter, not Apple text.

The native knote control also passes: two independent queues each receive
count 2, a disabled note retains count 2, deleting one note leaves the other
receiving count 1, and the ignored disposition remains unchanged. Public
`pthread_kill` produces no process signal event. Exact commands, outer exits,
public child statuses, stdout/stderr, elapsed times, original image and
provider identities are retained under the Evidence path. The first BANK
runner completed 108 creations and releases with zero live values, then failed
its final sentinel-path conversion because the evidence directory resolves
outside the repository. Its error and partial counters are retained in
`bank-attempt1-path-error`; repeating BANK with a small real repository-local
output directory passes on the same server.

Initial pair attempts expired a 15-second readiness bound during B's library
startup, before A sent SIGTERM; the bound became 60 seconds. The first
candidate passed the three cases but its regression was stopped after six
completed gates when review found the need to exclude thread-directed
signals. That interrupted wrapper exited 143 and is retained as a partial
run, not acceptance. The corrected provider uses a new prefix. One final
kqueue observer attempt expired its separate 55-second readiness polling
bound before attachment, although B subsequently terminated correctly; its
outer elapsed duration was not retained, as stated in
`capture-final-readiness-failure.json`. The bounded retry uses 110 seconds
and captures both remaining cases. No case has more than three capture
attempts, and failed preparation does not count as a passing measurement.

All 18 component gates pass in 494.154 seconds on
server PID 9821, start counter 2607949, with no restart during
the final probes, regression, BANK and OOL measurements. BANK adds 111
created and 111 released values, with 0 live, in
2.321 seconds. The exact complex OOL control passes
in 19.765 seconds with two descriptors and
24,576 matching bytes. `python3 -m unittest discover -s tests` passes all
165 tests in 15.104 seconds, with the auxiliary
observer test enabled. Final live readback preserves the same server identity
and ELF SHA `89f8013225a62dbec0b91872017d0aea168066a8447a3e6b74a37d503b734fe1`.

### Frozen handoff and remaining original-process check

The owned live prefix is
`/mnt/DATA/xsim-linux-cache/native-aux-sigterm-v45-r2-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-aux-sigterm-v45-r2-overlay`.
The complete accepted provider is
`.cache/large/native-aux-sigterm-provider-v45/snapshot.json`, SHA
`1e4f4d481297d5efa96a89550520d385c67ddae65478b2059262b15e3f95a86c`.
Its production bytes equal the measured frozen candidate
`a2bb4b28a8ff42674ec71c0db724ce68011e95054585198650d4883096819a9c`. Only darlingserver and
the host/simulator adapters differ from the accepted timer provider; no
Apple file changes. The frozen capture is
`.cache/large/native-aux-sigterm-20261017-capture/snapshot.json`, SHA
`34498f644382f7a97fe36cde57f00266cfa120c2e516eeca76a5522a14012215`. Both manifests pass the
shared verifier; payloads are 0444 and directories 0555.

The observation point remains the existing signal-processing RPC. Signals
blocked in every Linux thread, and kernel-generated signals that bypass
that RPC, remain outside this component result. Original daemons' own exit
scheduling is also unmeasured. Bootstrap should compose this frozen correction
with the concurrent workloop result before its owned original UI unload
replay. This dispatch does not establish clean shutdown, a Simulator boot,
a SpringBoard frame, an iOS app or a GUI. No existing PORTING table gate or
metric changes, and no other owner's container, prefix or progress note is
touched.

## Exception unwind fault attributed to Apple's mislinked x86_64 libdispatch

Bootstrap's round-4 capture (commit `192ef9f`) left one question open: why
libunwind loads its personality pointer from libdispatch VM `0x43c5e`, inside
`__TEXT,__eh_frame`, and calls the non-canonical value `0x20019008070c10`.
This round reproduces the fault with original-library probes on the auxiliary
container, decodes the exact unwind records, and attributes it to Apple's file.

### Measured probe cases on the unchanged v43 provider

`native/aux_exception_unwind_probe_cxx.cpp` (libc++abi `__gxx_personality_v0`)
and `native/aux_exception_unwind_probe_objc.m` (libobjc `__objc_personality_v0`,
Foundation `NSException` raised inside `@try`) run five cases each on the owned
prefix `/mnt/DATA/xsim-linux-cache/native-aux-dispatch-timer-v43-prefix`,
server PID 7742/start 2234059 before and after, with explicit `DPREFIX`.
Each probe installs an in-process `sigaction` reporter; no debugger attaches.

| case | throw and catch | C++ | Objective-C |
| --- | --- | --- | --- |
| direct | no Apple frame between throw and catch | exit 0, caught | exit 0, caught `XSIMUnwindProbe` |
| inside | both inside a `dispatch_sync` block | exit 0, caught | exit 0, caught |
| across | throw inside `dispatch_sync` block, catch outside | SIGSEGV si_code 128, RIP `...6c8f`, RAX `0x20019008070c10` | same signature |
| continue | our thunk, correct indirect CIE personality returning 8 | exit 0, caught | exit 0, caught |
| fatal | our thunk, personality returning 3 (Apple's noexcept semantics) | SIGABRT, "terminating due to uncaught exception of type int" | SIGABRT, NSException uncaught report |

The `across` cases reproduce backboardd's signature exactly. The `inside`
cases show that the ordinary `@try/@catch` inside a block survives, so a
framework only dies when an exception escapes a block. The `continue` and
`fatal` thunks in `native/aux_exception_unwind_thunk.S` copy the callout's
prologue, force DWARF compact mode with a `.cfi_escape` nop and carry a
correctly linked `DW_EH_PE_indirect|pcrel|sdata4` CIE personality; under the
same mapping libunwind resolves and calls them correctly. Exact commands,
exits, stdout, stderr and elapsed times are in `probe-runs.json`.

### How the personality pointer is derived

Original libdispatch SHA `c8916ca8…3351c459`, x86_64 slice at fat offset
`0x4000`, linked by ld 1267.0 (`LC_BUILD_VERSION` tool 3). `__TEXT,__eh_frame`
is at VM `0x43a40`, size `0x408`. Its only `zPR` CIE is at section offset
`0x208`, VM `0x43c48`, augmentation data `9B 04 00 00 00 10`: personality
encoding `0x9b`, a signed 32-bit pc-relative displacement of 4 stored at VM
`0x43c5a`, then FDE encoding `0x10`. The displacement resolves to `0x43c5e`,
the CIE's own `R` byte; the eight bytes there, `10 0c 07 08 90 01 20 00`,
are the value libunwind loads. Four FDEs use this CIE: `_dispatch_client_callout`
(`0x1b3a3`), `callout2` (`0x1b3ab`), `callout3`/`callout3_a` (`0x1b3b3`) and
`callout4` (`0x1b3bb`). `__unwind_info` gives those functions encodings
`0x04000224`, `0x04000248`, `0x04000270` and `0x04000298`, DWARF mode with the
FDE offset, and its personality array has zero entries. No `__DATA_CONST`
fixup targets `0x1b39d`, so the personality slot was never emitted.

The intended personality is the private function immediately before the
callouts, `___dispatch_noexcept_personality` at `0x1b39d`, bytes
`b8 03 00 00 00 c3`: it returns 3, `_URC_FATAL_PHASE1_ERROR`, which makes an
exception escaping a dispatch block end in libc++abi `terminate`. The arm64
slice of the same file proves this: its `zPR` CIE displacement `0x37de` reaches
`__DATA_CONST,__got` slot `0x480a0`, whose chained rebase targets `0x1be84`,
the arm64 `___dispatch_noexcept_personality`, and its personality array lists
that slot. Only the x86_64 slice is mislinked.

libunwind (original SHA `bc71dace…1407fb`) takes the standard path, cited from
llvm-project `llvmorg-19.1.0` `libunwind/src` and copied into the evidence:
`UnwindCursor.hpp:2607-2612` finds the compact entry, `compactSaysUseDwarf`
selects the DWARF record, `getInfoFromDwarfSection` stores
`_info.handler = cieInfo.personality` at `:1639`; `DwarfParser.hpp:377-382`
parses the `P` augmentation with `getEncodedP`; `AddressSpace.hpp:331,356`
apply `DW_EH_PE_pcrel` and the `DW_EH_PE_indirect` load, which is the measured
`mov (%rax),%rax` at libunwind VM `0x3b3e`; `UnwindLevel1.c:152-175` calls the
personality in phase 1, the measured `callq *%rax` at VM `0x6c8f` with
`edi=1`, `esi=_UA_SEARCH_PHASE`.

The value is not an unslid shared-cache pointer, an unapplied bind or a
mis-selected code path. The field is a pc-relative displacement into the same
`__TEXT` segment, invariant under any slide; `__TEXT` has no chained-fixup
chain; this runtime root ships no dyld_sim shared cache (no
`System/Library/Caches/com.apple.dyld`; Apple builds one on a macOS host with
`Contents/Resources/update_dyld_sim_shared_cache`, a macOS tool), and a cache
build cannot invent the missing slot either. Under rule 1 the bytes stay as
they are. No patch, provider, prefix or server change is produced, so the 18
component gates, BANK and the exact OOL control are not re-run; the live server
PID 7742/start 2234059 is unchanged and the accepted provider remains
`23e8b2b81f6382a664a5d4e07bb4ad43366381a463e4746991e1ee44847746f2`.

Consequence for the critical path: backboardd's crash is Apple's
"exception escaped a dispatch callout" terminate case, turned into SIGSEGV by
the missing slot; on Apple's own host it would abort as well. Removing the
throw (bootstrap's `SIMULATOR_PRODUCT_CLASS` staging) is the only fix. The
frozen capture is
`.cache/large/native-aux-unwind-personality-20261017-capture/snapshot.json`,
SHA `5ee1f6632208cfb2398ea9d8037ba55dcfafb8fb95be02978a9680b35fbb1506`,
31 payloads, verified by `tools/verify_snapshot.py`. Original image SHA remains
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`; no Apple
file is modified, and no other owner's container, prefix or note is touched.
This is a component attribution; no Simulator boot, SpringBoard frame,
rendered iOS app or GUI is claimed.

## Dispatch timer rearm loss located and corrected

HID initialization installs a five-minute libdispatch timer before
CoreFoundation asks for its 50 ms runloop timeout. Both the independent control
and HID register EVFILT_TIMER through `kevent_qos`, descriptor -1, call flags
`0x23` on the default workqueue. The adapter forwards these to its own linked
`xsim_kevent64_impl`, descriptor 3. HID also calls named-workloop `kevent_id`,
but none of the observed timer registrations uses that route. The timer does
not migrate to a named workloop.

The timer identity is `0xffffffffffffff00`, event flags `0x15`
(EV_ADD, EV_ENABLE and EV_ONESHOT), QoS `0x02000000` (event manager) and filter
flags `0x118` (NOTE_MACHTIME, NOTE_ABSOLUTE and NOTE_LEEWAY). The absolute
Mach deadline is in `data`; the requested leeway is `ext[1]`, 1000 ticks for
the runloop deadline. HID's separate continuous-clock timer uses identity
`0xffffffffffffff03`, flags `0x198` and initially zero leeway. Exact calls,
returns, decoded fields and conversion outputs are in `decoded-traces.json`.

The loss is in the client adapter's copied Darling libkqueue, not in
Darlingserver. In `src/common/kevent.c`, `kevent_copyin_one` gives EV_ENABLE
precedence over EV_ADD. On an existing timer it calls
`evfilt_timer_knote_enable` without applying the new `data` or filter flags.
The timer backend therefore successfully arms Linux timerfd 21 with the old
five-minute deadline. Registration reports success, but the requested short
deadline never reaches `timerfd_settime`. No expired event is lost downstream.

The failing original HID run, Linux PID 7497, first registers deadline
22491278360091 ticks, then asks for 22196840913844. GDB records the enable
branch converting the old value into 294.472041506 seconds, instead of the
new 50 ms deadline. The later live fdinfo read reports 280.596811038 seconds
remaining, zero pending ticks, and no timer copyout occurs. The probe receives
all three HID callbacks but exits 137 at its external bound. In plain words,
HID's long-lived housekeeping timer makes the stale-deadline bug visible.

The control has the same bug but starts with a nearby deadline. Its first
registration is 22087522535582 ticks; the replacement is 22087545717557.
The first timer fires at 22087522728058, before the replacement deadline.
Dispatch then recreates the consumed one-shot note for the later deadline,
which fires at 22087546050526. Its timeout completes. That is why a passing
plain CoreFoundation control did not rule out this conditional timer bug.

The manager is not permanently parked. On unchanged server PID 3780, a GDB
observer records manager TID 7578 making real semaphore wait/signal calls,
and debug logs repeatedly record their successful replies while the main
thread remains in its Mach receive. The Linux timer is simply not due yet.
After the fix, timer copyout executes on manager TID 7934. Original dispatch
requests a default global worker with priority `0x840008ff`; the server log
records worker TID 7958 sending to the probe and then the main thread's Mach
receive completing with result zero. There is no evidence here of a timer
firing routed to a stuck named-workloop servicer or a main-queue drain.

`native/patches/libkqueue-timer-add-enable.patch` changes only the measured
EV_ADD|EV_ENABLE timer branch to call the existing timer modify operation.
Other filters retain their old branches. `tools/build_native_kqueue.py`
applies and hashes the patch in its separate build copy. The existing timer
backend supplies the actual Linux timer; no synthetic timeout, success reply,
Mach timer arm or public runloop stop is added. Only the host and simulator
`libxsim_kernel` adapters change. The Darlingserver ELF and the other eight
production artifacts remain byte-identical to the accepted provider.

The read-only XNU checkout remains at
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`.
`bsd/kern/kern_event.c:1408-1431` defines timer units, clocks and absolute
one-shot behavior; `:1771-1817` applies new timer parameters and rearms from
them in `filt_timertouch`; `:1585-1602` activates a genuinely expired note.
`:8270-8324` binds `kevent_id` to a named workloop, whereas `:8406-8442`
selects the default workqueue for KEVENT_FLAG_WORKQ in `kevent_qos`.
`bsd/sys/event.h:313-326` defines the observed NOTE flags.
`osfmk/kern/mk_timer.c:140-174` sends messages only for armed Mach timers;
this consumer's timeout uses the separate dispatch kqueue timer path.

### Focused measurements and capture limits

The small public workqueue regression first reproduces the bug on the old
provider. It registers a 300-second timer, updates it to 50 ms with exactly
EV_ADD|EV_ENABLE|EV_ONESHOT and receives no event within one second
(wait result 49, zero events, probe exit 5). The same executable passes on
the candidate. `native/dispatch_timer_rearm_probe.c` is the retained source.

The final original HID observation uses
`native/aux_hid_timed_runloop_probe.c`, derived from the retained legacy
probe. Its timed call is unchanged; it adds return/timing assertions and
uses the already verified callback-removal/CFRelease cleanup in place of the
separately diagnosed null-port Close. It never calls CFRunLoopStop. The
original libraries receive keyboard down/up and digitizer events, mask 7.
The 50 ms call returns timed-out result 3 after 62,229,624 ticks under GDB;
normal cleanup completes and the independently collected probe exit is zero.
The trace converts the new absolute deadline 22415517803899 into an actual
35,874,183 ns remaining interval and records timer copyout at 22415519384611.

All three HID observer attempts are retained. Attempt 1 cannot create its
managed host log through the guest's absolute evidence symlink, so Spawn
returns zero; it supplies no timed-wait result. Attempt 2 uses a directly
reachable host-log path and captures the stale deadline and bounded hang.
Attempt 3 measures the fixed timed fixture. Each starts after the shared
signal policy passes the synthetic SIGRTMIN+1, breakpoint, SIGTRAP and
SIGSEGV test in the owned auxiliary container. All breakpoints are in our
adapter or server, never original Apple text. Control and fixed-HID GDB
traces record normal inferior exits, then their optional post-exit sampler
fails on `/proc/0/maps`. The failing-HID optional JSON sampler uses a
host-only path and fails after printing its thread stacks. Those observer
exit codes are retained as failures; the separate probe exit codes, complete
call traces, server logs and live fdinfo provide the stated measurements.
No fourth HID observer replay ran.

### Same-server regression and frozen handoff

All 18 component gates pass in 412.758 seconds on the new owned server
PID 7742, start counter 2234059. BANK adds 111 created and 111 released values
with zero live in 2.399 seconds. The exact complex OOL control passes in
21.683 seconds with two descriptors and 24,576 matching bytes. The unchanged
independent CoreFoundation control exits zero in 19.784 seconds; its retained
idle source returns timed-out result 3 after 51,710,632 ticks, and its real
source and timer callbacks also pass. The focused rearm control delivers one
real event after 52,474,144 ticks and exits zero. All 165 repository tests
pass, including the offline container observer test, in 15.306 seconds.
Final live readback confirms PID 7742/start 2234059, debug logging enabled,
and unchanged server SHA
`1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4`.

The owned prefix is now
`/mnt/DATA/xsim-linux-cache/native-aux-dispatch-timer-v43-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-aux-dispatch-timer-v43-overlay`.
The previous auxiliary prefix was shut down only when the two changed
adapters required this new prefix. No server restart occurs during the
candidate's HID, control, component, BANK and OOL measurements.

The complete frozen provider is
`.cache/large/native-aux-dispatch-timer-provider-v43/snapshot.json`, SHA
`23e8b2b81f6382a664a5d4e07bb4ad43366381a463e4746991e1ee44847746f2`.
Its 271 payloads include the unchanged loader/server provenance, the two new
adapters, exact compiled kqueue source and patch, build manifests, diagnostic
sources/binaries and measured evidence. The measured installation came from
the frozen candidate SHA
`d37e2257760d298955401d31064a7c69199563c1dc79cc119fa55346bc0c362d`;
the accepted bundle contains identical production bytes.
The frozen capture is
`.cache/large/native-aux-dispatch-timer-20261017-capture/snapshot.json`, SHA
`37a3c887982137e7cf2e10a160d54a7a8b77218109360ab594e0b34cbf2cc540`, with 269 payloads.
Both pass `tools/verify_snapshot.py`; every file is 0444 and every directory
is 0555. Exact commands, exit codes, output, elapsed times, Apple image hashes
and measured provider snapshot identities remain under the Evidence path.
No existing kernel component gate or Simulator acceptance check changes, so
no metrics entry or other owner's progress/table file is edited.

The original DMG remains
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`,
and the mapped original IOKit, CoreFoundation, libdispatch and SimulatorClient
files are rehashed separately. No Apple file is modified. Bootstrap's and
display's containers, prefixes, notes and in-progress files are untouched.
This is a timer and original-library component result. No Simulator boot,
SpringBoard frame, rendered iOS app, BackBoard input or GUI is claimed.

## Timed runloop wakeup capture on the unchanged auxiliary server

The measured wait does not request either of the proposed server timeout
operations. Original CoreFoundation creates a dispatch-source timer for the
RunInMode deadline. Its original `__CFRunLoopRun` disassembly at VM
`0x91f09-0x92030` selects a global queue, creates the timer source, installs
its handlers, calls `dispatch_source_set_timer` and resumes the source.
The `mk_timer_create` reply alone does not establish an armed Mach timer.
No `mk_timer_arm_trap` or `mk_timer_expire` occurs in the captured server
intervals. An expiration-message loss or a duct-tape failure to resume a
thread after that message is therefore not established.

The final live sample records Linux PID/TID 6171, Darwin PID/TID 621, blocked
in original `__CFRunLoopServiceMachPort+0x91` from `__CFRunLoopRun+0x54e`.
The actual server trap receives options `0x07000806`, send size 0, receive
size 3072, receive name 14339, timeout argument `0xffffffff`, priority 0 and
message/receive buffer `0x7fffffdff100`. The options omit
`MACH_RCV_TIMEOUT`, bit `0x100`. The server's matching saved receive object
is `0x5dc389448b00`, its continuation is `ipc_mqueue_receive_continue`,
its receive state is `MACH_RCV_IN_PROGRESS`, and its wait result is -1.
The server thread is suspended with XNU state 1, `wait_timer_active=0` and
`wait_timer_is_set=false`. These are a genuine indefinite receive and its
inactive timeout, not an ignored finite receive deadline.

Four `ipc_pset_add` calls insert ports `0x5dc38936b2a0`,
`0x5dc389459420`, `0x5dc389417810` and `0x5dc389439d70` into that same
receive-set object. This records actual insertions, not a complete final
membership audit. The live table walk stopped on a null kernel object before
reaching the timer port and receive set. The original timer-create reply
returns name 13831; no arm request supplies it with a deadline. Complete
server debug logs, a probe-only log selection, trap arguments, thread state,
registers, frame chains and mapped-image hashes are retained in the evidence.

The unchanged probe requests 0.05 seconds. The original runloop's saved frame
records absolute deadline 21139571639600 and dispatch-source object
`0x7fddd47122f0`. The observation clock is 21140864020931 ns, already
1,292,381,331 ns past that deadline. The frame offsets come from the
disassembly of the actual mapped CoreFoundation, with its caller chain
retained. The stack slot originally holding the seconds argument later holds
flags, so its raw double interpretation is not a preserved argument value.
Linux timer descriptors 18, 21 and 22 have zero pending ticks;
descriptor 18 is disarmed, while 21 and 22 have about 292 and 43192 seconds
remaining. No sampled descriptor has the overdue 50 ms deadline. This does
not identify the particular dispatch timer knote or prove why its earlier
deadline did not reach the timer backend. The event-manager thread's sampled
semaphore wait is also insufficient to claim a deadlock.

In plain words, the runloop's dispatch timer does not supply its timeout
wakeup after HID initialization. The requested choice between a lost armed
Mach timer, an ignored Mach receive timeout and a delivered timer message
with no thread wakeup rests on operations this consumer did not request.
The exact defect inside dispatch timer registration or delivery remains
uncaptured. This round adds no speculative darlingserver patch, installs no
provider and creates no prefix.

The read-only XNU reference remains commit
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`.
`osfmk/ipc/mach_msg.c:787-802` forwards the receive parameters;
`osfmk/ipc/ipc_mqueue.c:991-1003` uses a deadline only when
`MACH_RCV_TIMEOUT` is present, otherwise deadline zero.
`osfmk/kern/clock.c:1642-1654` converts a requested interval to an absolute
deadline. `osfmk/kern/mk_timer.c:140-174` sends the real timer message only
for an armed timer. The separate kqueue timer contract is described at
`bsd/kern/kern_event.c:1408-1431`. Inventing an arm or imposing a receive
timeout would change Apple's request rather than implement those semantics.

### Observer validation and capture limits

Before the first Apple-process attachment, the new auxiliary observer policy
passes `tests/test_aux_timer_observer.py` against a synthetic Linux program
inside the owned auxiliary container. It delivers SIGRTMIN+1, suppresses the
program's artificial SIGTRAP, handles a debugger breakpoint without passing
the trap into the inferior, and captures the subsequent SIGSEGV. The first
offline invocation failed because it passed a host-only symlink path to the
container; resolving the temporary directory fixes that test before any
Apple attachment. Apple-process samples use no breakpoints and do not
continue the inferior under GDB. Tracing breakpoints are in our own server.
The server already has `DSERVER_LOG_LEVEL=debug` in its live environment.

All three permitted replays are retained. Attempt 1 reaches callbacks but
its driver loses completion bookkeeping on a missing prior script path;
the recovered raw wait and server trace remain, without an invented client
exit status. Attempts 2 and 3 both receive all three HID callbacks and exit
137 at the external 75-second bound. Attempt 2's host submit reports an
existing job and uses the retained managed host. Attempt 3's stale-job removal
returns "No such process", then its fresh submission succeeds. Its saved-frame sample and
live server thread dump are authoritative. Failed supplementary registry
inspection, the corrected frame-selection error and a late read of a reused
thread address are explicitly marked unusable in the evidence. No fourth
HID replay ran.

### Same-server regression and frozen evidence

All 18 component gates pass in 482.350 seconds on server PID 3780, start
counter 873790. The exact OOL control passes in 19.792 seconds with two
descriptors and 24,576 matching bytes. BANK's first run stops before the
survivor check because the runner requires an output path that resolves
inside the repository, while this round's large evidence directory resolves
onto the data disk. Its completed checks and path error remain in `bank/`.
Repeating BANK with a small repository-local output directory passes in
2.531 seconds, adding 111 created and 111 released values with zero live;
the copied complete result is `bank-retry/verification.json`. This changes
only the output path, with no server restart or provider installation.

The independent original CoreFoundation control also passes on that server,
exiting 0 in 19.981 seconds. Its signaled source returns handled-source 4;
the same retained, valid, unsignaled source returns timed-out 3 after
51,584,889 Mach ticks; its one-shot timer invokes the real callback and
public stop, returning stopped 2 after 22,773,207 ticks. Normal source/timer
cleanup completes. This is evidence against a generic failure of timed
CFRunLoop operation on the current provider. It does not fix the conditional
wait after HID initialization.

All 165 repository tests pass in 19.523 seconds, including the actual offline
observer test with `XSIM_OBSERVER_TEST_CONTAINER=xsim-native-aux`.
The live prefix remains
`/mnt/DATA/xsim-linux-cache/native-fileport-null-v42-r2-prefix`, with overlay
`/mnt/DATA/xsim-linux-cache/ios26-fileport-null-v42-r2-overlay`.
The final live read confirms PID 3780/start counter 873790 and server SHA
`1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4`.
All ten installed production hashes still match the accepted provider
snapshot SHA
`012722439f47576dc675220928a5f28b2a95bb261708124329553d01c8822cd6`.
Rehashing the original DMG again gives
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

The frozen evidence snapshot is
`.cache/large/native-aux-runloop-timer-20261017-capture/snapshot.json`, SHA
`2b6d9880f05ec831676a99f3725b7dd58f82b2cc901c5da6fa3cacd9be7a9c65`.
Its 303 listed payloads retain the unchanged provider, exact diagnostic
inputs, all three capture attempts, observer scripts/test, original image
identities, regressions and limitations. Every file is 0444 and every
directory 0555; the shared snapshot verifier passes. Large evidence lives
on the data disk through the `.cache/evidence/` symlink. This is an evidence
snapshot, not a changed provider. No PORTING gate or metric advances, and
no Simulator boot, SpringBoard frame, iOS app, BackBoard input or GUI is
claimed. Bootstrap's and display's files and live domains remain untouched.

## IOHID fault capture on the current auxiliary installation

The v6 Status was stale. The live kernel-owned `xsim-native-aux` already uses
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-fileport-null-v42-r2-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-fileport-null-v42-r2-overlay`, server PID 3780,
start counter 873790, ELF SHA-256
`1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4`.
These are the accepted bytes recorded in the newer kernel and memory-entry
notes. The provider is the read-only
`native-fileport-null-provider-v42-complete/snapshot.json`, SHA-256
`012722439f47576dc675220928a5f28b2a95bb261708124329553d01c8822cd6`.
This round reuses that prefix without installation or server restart. It does
not roll back to the historical v6 prefix or change another owner's domain.

The existing original-library diagnostic first reproduced a different SIGSEGV.
Fault tuple: Linux PID 4630, RIP `0x7bbee3a09988`, original IOKit UUID
`1bf481cdb4ff359bbeeee9ec17c6ef3c`, image SHA-256
`4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f`,
unslid `0x7988`, `IONotificationPortSetDispatchQueue+0x11`, instruction
`mov 0x18(%rdi),%rdi`; RDI=RSI=RAX=RBX=0,
RSP=`0x7fffffdffcf0`, RBP=`0x7fffffdffd30`,
GS base=`0x7bbee48d8f60`, TSD27=0. The actual frame-pointer chain is
`IONotificationPortSetDispatchQueue+0x11 <- IOHIDEventSystemClose+0x8c <-
main+0x552 <- start_sim+0xa`. All registers, thread stacks, frame chains and
maps are retained in `raw-fault.json`, `symbolized-fault.json` and
`records.json` under the evidence directory. The operation in flight is the
probe's user-space `IOHIDEventSystemClose`, after its incorrectly selected host
domain returned bootstrap lookup 1102 and original Spawn returned 0. No Mach
or kqueue operation is active at the fault instruction. In plain words, the
old probe calls Close with a null notification port. This confirms display's
existing Close diagnosis, not the requested ordinary-worker routing defect.
No Apple bytes were changed, including by debugger breakpoints.

Using the frozen managed host and public per-user context selector inside aux
corrects the reproduction setup. The legacy context-helper manifest lacks the
Apple-preservation metadata required by today's generic verifier, which rejects
it; direct verification confirms all four listed hashes and read-only modes.
The helper contains our source and executable, not an Apple runtime image.
Two runs of the old pre-Spawn-pause probe
then execute original Create/Open/Spawn, register the actual host send right,
and deliver real keyboard down, keyboard up and digitizer callbacks. Neither
reproduces the historical worker SIGSEGV. They time out at 70 seconds and exit
137. Gdb's all-thread wait sample in the second run captures Linux PID 4871,
RIP `0x79385184ff4b`, facade `_linux_syscall+0x9`, RDI=`0x3ff`,
RSI=`0x7fffffdfece0`, RDX=0, RAX=`-0x200`, RSP=`0x7fffffdfeb38`,
RBP=`0x7fffffdfec90`, and TSD27=0. The main-thread chain is
`dserver_rpc_explicit_mach_msg_overwrite+0x2e4 <-
dserver_rpc_mach_msg_overwrite+0x76 <- mach_msg_overwrite_trap_impl+0x52 <-
mach_msg_trap_impl+0x56 <- _darling_mach_syscall+0x39 <-
__CFRunLoopServiceMachPort+0x91 <- __CFRunLoopRun+0x54e <-
_CFRunLoopRunSpecificWithOptions+0x1f0 <- main+0x528`.
The named managers wait in genuine semaphore timed waits; the ordinary worker
waits on its genuine semaphore. `wait-replay/raw-wait.json`,
`symbolized-wait.json` and `wait.json` preserve this sampled wait, not a fault.
A late attach to the already exited first run returned "No such process";
that failed command is retained separately and supplies no diagnostic claim.

The already frozen natural-teardown/public-stop diagnostic also runs in aux.
Its source snapshot is `display-hid-natural-teardown-source-v1b`, SHA-256
`2bbb4b87b7f29967b235c4806d40dee699837d1453402b26a2feedf5fb7e379b`.
It exits 0 in 29.580 seconds after actual callback mask 7, original public
CFRunLoopStop returning the main runloop with result 2, and normal callback
removal, CFRelease and pool cleanup. It never calls the diagnosed Close.
Its source-owned Linux identity diagnostic prints a historical expected bridge
hash; that string is not an attestation of this installation. The actual ten
installed hashes and mapped original image hashes are measured separately.
The host sends actual 192/192/352-byte events. The subsequent managed remove
returns ENOENT, as in the original control; no full managed-host lifecycle pass
is claimed. `natural-control/records.json` contains the exact commands and
complete stdout/stderr. This verifies a diagnostic original HID callback path,
not BackBoard input or a Simulator screen, and does not verify timed-runloop
return or every XNU workloop scheduling mode.

The read-only XNU reference at `/home/sal/repo/apple-oss-distributions/xnu`,
commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, binds the real thread and
request together in `bsd/kern/kern_event.c:5604-5635`, updates the workloop's
inheritor in `bsd/kern/kern_event.c:5661-5667`, and takes a real inheritor
reference in `osfmk/kern/turnstile.c:1491-1539`, with completion at
`osfmk/kern/turnstile.c:2818-2835`. A made-up TSD pointer or successful reply
would not implement those semantics. Because the requested worker fault does
not reproduce on the installed provider, this round adds no speculative
server patch and claims no new kernel backend or changed PORTING gate.
The all-gate runner exposed a separate validation defect. The activity probe
exits 0 with `real_range4=92 next_range1=96 result=0`, verifies its child and
32 concurrent non-overlapping ranges, but the checker requires the text
`real_range4=1`. That accidentally accepts only some prefixes of the real
server-wide counter. The checker now requires `real_range4=` and still
requires exit 0 and the complete concurrency/cleanup proof. The probe itself
checks a nonzero first ID and a subsequent ID at least four higher
(`native/activity_probe.c:48-53`). The initial rejected record is retained;
only this affected gate is rerun on the same server. No kernel value changes.

The historical worker fault remains archived at
`.cache/evidence/hid-v5-spawn-fault/fault.json`: RIP `0x73205d6b2de5`, original
libdispatch `__dispatch_lane_serial_drain+0x518`, `mov 0x3c(%rax),%ecx`,
RAX/TSD27=`0xfffffffffffffffc`, R13=`0x1100000`, via lane invoke, workloop
invoke, root queue drain and ordinary worker. That is historical v5 evidence,
not this round's fault tuple.

### Same-server measurements and immutable capture

The initial complete run executes all 18 gates in 470.843 seconds. Seventeen
pass; only the activity text checker rejects an otherwise passing probe.
The corrected activity gate passes in 21.340 seconds on the same server, so
all 18 measured component results pass under the corrected checker.
`effective-regression-summary.json` combines those results and retains links
to both original records. BANK adds 111 created and 111 released values,
with live values remaining zero, in 2.519 seconds. The exact complex OOL
control exits 0 in 22.171 seconds with two descriptors and 24,576 matching
bytes. Server PID 3780/start counter 873790 and all ten installed production
hashes remain unchanged through the final live readback.

The initial repository test run passes all 163 tests. The final run after the
checker change passes all 164 tests in 16.319 seconds; the shared tree gained
a concurrent bootstrap test, which is outside this commit. Exact commands,
exit codes, complete output and elapsed times are under
`.cache/evidence/native-aux-iohid-fault-20261017/`, including the initial
rejections. Rehashing the original DMG returns
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

The frozen diagnostic capture is
`.cache/large/native-aux-iohid-fault-20261017-capture/snapshot.json`, SHA-256
`5ee708d5c536cb25f1eed703861f86e2b5bed49d46961f80d52f56773482891f`.
Its 340 payloads include the unchanged accepted provider, exact source-owned
probe inputs, capture scripts, raw faults/waits, original image hashes,
regressions and test records. Every file is 0444 and every directory 0555;
the shared snapshot verifier passes. This is an evidence snapshot, not a new
provider installation or proof of a Simulator boot, BackBoard input,
SpringBoard, an iOS app or a GUI. No bootstrap or display file is included in
this commit. The measured timed-runloop wait remains the next boundary.


## Accepted v6 provider

The immutable handoff is `.cache/large/native-aux-provider-v6/snapshot.json`,
SHA-256 `2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
Its 24 listed files are mode 0444 and the directory is 0555. The installed server
is `7e40f7022ba3fe5096428f08490392f19e77106d1c5dea538f589c60412582d3`.
The eight loader/kernel/provider/bridge artifacts inherited from v5 are
byte-identical. Only the server changes, so owners install into a fresh prefix.
The frozen bundle adds both recorded server patches, the actual timer and
linear auxiliary probe sources/binaries, and their build manifests.

The original v5 bitmap retry returns a genuine CGBitmapContext and then hits
the `ipc_kmsg_set_prealloc` assertion during actual `mk_timer_create`.
[The timer module](mach-timer-progress.md) records the capacity regression and
its correction without removing the assertion or changing Apple files.

The new linear receive probe found that an insufficient primary buffer
short-circuited `xsim_mach_aux_too_large`, so the genuine required auxiliary
size was not recorded. `darlingserver-mach-aux-required-size.patch` evaluates
that helper first in all three existing queue-size checks. The original XNU
receive, queue preservation, rights and error paths remain in control.

`native-aux-timer-acceptance/workloop-auxiliary.json` now passes public
platform7 `kevent_id` with the live original Apple libc UUID. A zero arena
reports primary28 and auxiliary40, leaving the message queued. A128-byte
arena fits the actual96-byte primary/trailer receive but cannot fit the40
auxiliary bytes, so it returns real MACH_RCV_TOO_LARGE with residual128.
Three bound polls receive actual96+40 bytes, `ext[3]=40`, normalized size40/
reserved 0, exact 32 opaque bytes and residual 32632. The fourth automatic
callback validates those same bytes before and after a real 20ms wait,
then destroys the named queue, receive port and semaphore normally.

All 17 kernel gates plus BANK lifetime pass in the same owned server, PID 673,
prefix `native-aux-timer-combined-prefix`, without restart. The summary is
`.cache/evidence/native-aux-timer-acceptance/summary.json`; the actual allocator
inspection is `.cache/evidence/native-aux-timer-allocator/verification.json`.
Each gate includes the exact command, exit code, stdout/stderr, elapsed time,
original Apple DMG SHA and immutable candidate snapshot SHA. The accepted
snapshot records the final acceptance summary SHA and every file hash.
The display owner independently passes the original CALayer `renderInContext`
on the accepted v6 installation, with 256 actual pixels transferred to Linux
Qt and zero independent PNG mismatches. Evidence:
`.cache/evidence/original-calayer-v6/verification.json`. This proves that the
original timer consumer now crosses its prior assertion. Original workloop
consumers, full service startup, SpringBoard and an iOS application remain unverified.

## Accepted v5 provider

The frozen snapshot is `.cache/large/native-aux-provider-v5/snapshot.json`,
SHA-256 `d0148f4deefe2a3e50555a1d11cf2bfe1a9b32e9b9fc628aa74a56834d9c0d46`.
All sixteen files are mode 0444 and the directory is 0555. It bundles the
`.cache/native-kernel-aux` artifacts, the isolated server build
`b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`, the
loader `d4d4ccae...` and simulator kernel bridge `ce28a1a2...` inherited
unchanged from v4a, the server wrapper `mach-aux.c`, the server patch, the
probe source and the probe binary `7d3f197b...` that passed.
`tools/freeze_native_provider.py` refused to copy anything until every hash
read from the live `xsim-native-aux` container matched those inputs.

Relative to v4a the installed set changes in `libxsim_kernel.dylib`
(`38236c48...` to `6b0f885f...`), the overlay adapter `libxsim_kernel_sim.dylib`
(`1829a028...` to `194d4d5e...`) and the server (`55de1b8c...` to
`b01de330...`); `libsystem_kernel.dylib` `8901814b...`, pthread, platform,
dyld and the sim kernel bridge are byte-identical. Installing v5 therefore
requires a fresh prefix. The snapshot records `runtime_apple_files_modified:
false` and carries the kernel `manifest.json`, which both installers check.

### Acceptance regression

`tools/verify_native_aux_acceptance.py` ran every v4a gate plus the new
transport gate in `xsim-native-aux` with `DPREFIX` set explicitly, prefix
`native-aux-prefix`, overlay `ios26-aux-overlay`, on server PID 26, which was
never restarted. Each gate under `.cache/evidence/native-aux-acceptance/`
records the command, exit code, stdout, stderr, elapsed time, probe hash, the
installed provider hashes read from the container and the Apple image hash
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
All passed with exit 0: proc-identity, memory-copy (exact 56 and protected
page EFAULT), receive-right-handoff, wait-timer, wait-timer-mig418,
mach-msg2-roundtrip, workqueue, workloop, workloop-poll, bootargs-registry,
activity, voucher-trap, dispatch-async, ulock and mach-aux-transport.
`tools/verify_native_bank_lifetime.py` also passed on the same live server
(`bank-voucher-lifetime/verification.json`: 111 created, 111 released, 0
live; departed donor identity retained by the recipient). It attaches gdb to
the existing server and needs no separate instance.

### Display's failing send shape

`native/mach_aux_probe.c` now replays the captured CFPreferences synchronous
XPC send byte for byte: options `0x500000031`, header bits `0x80130013`
carrying a real user-data voucher with COPY_SEND, a service remote port,
local 0, id `0x77303074`, priority `0x44ff00`, the 52-byte complex primary
with MOVE_RECEIVE and MAKE_SEND descriptors and the exact 40 auxiliary bytes
`2800000000000000face9003...`. On v5 that send returns 0 instead of
`0x10000013`. The service leg's vector receive with MACH_RCV_VOUCHER delivers
the moved receive right, the made send right, the voucher send right and the
auxiliary bytes normalized to size 40, reserved 0, with the 32 opaque bytes
intact. The service answers through the delivered MAKE_SEND right with 40
auxiliary bytes, and the client's synchronous reply receive on its listener
returns id `0x77303075`, the payload and the auxiliary bytes; every right is
then released. Evidence: `native-aux-acceptance/mach-aux-transport.json`.
This is a probe result; the original consumer has not run on v5.

What the display owner must know when installing v5: use a new display
prefix and overlay; the overlay adapter must be v5's `libxsim_kernel_sim.dylib`
and the bridge v5's `libsystem_sim_kernel.dylib`; `darlingserver` is stored
0444 and the installer restores 0555; nonempty auxiliary sends now reach the
real queue, so `0x10000013` from this adapter only remains for unsupported
option bits; auxiliary sends smaller than 8 or larger than 1024 bytes return
`0x10000018`/`0x10000019`; a receive whose auxiliary buffer is too small
returns `0x10004004` with the required size written to the buffer and the
message left queued; legacy `mach_msg` receives omit auxiliary bytes; linear
kevent delivery reports auxiliary length in `ext[3]` and subtracts it from
`ext[1]`, which no original consumer has exercised yet.

## History

The original bitmap call captured in
`.cache/evidence/original-calayer-v4-mach-contract/` sends two vectors: a
52-byte complex primary message with two port descriptors and 40 auxiliary
bytes. It does not capture a receive. Display's read-only disassembly in
`.cache/evidence/original-libxpc-aux-receive-contract/` identifies separate
receive vectors and linear kevent delivery through `ext[3]`.

`native/patches/darlingserver-mach-aux.patch` adds owned storage to the real
`ipc_kmsg`. Copyin happens before rights processing; centralized free handles
normal reception, send failures, queued-port destruction, and reusable
preallocated messages. `native/darlingserver/mach-aux.c` uses the actual Darwin
thread's call context and validates the requesting task. A Linux thread-local
side table would be incorrect for server microthreads.

Header normalization, the 1024-byte maximum, empty EOF, and omission only at
legacy reception follow pinned [XNU source](https://github.com/apple-oss-distributions/xnu/tree/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/ipc).
The auxiliary header becomes size/reserved = actual size/zero; opaque payload
bytes remain unchanged. Explicit vector and linear kevent copyout use real
task memory operations and the existing rights, queue, timeout, and error
paths. Linear kevent result propagation also crosses the copied libkqueue
bridge through `native/workloop-kevent-aux.patch`.

The isolated first server build is
`.cache/large/native-aux-server-build`, SHA
`b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`.
The matching provider is `.cache/native-kernel-aux/manifest.json`. Eleven
dispatcher contract tests pass in `.cache/evidence/mach-aux-adapter-tests.txt`.
The installed public probe is running in the separately owned
`xsim-native-aux`, fresh `native-aux-prefix`, and `ios26-aux-overlay`.
No auxiliary delivery or GUI result is accepted yet.

The accepted 55de v4a snapshot remains read only at
`.cache/large/native-memory-copy-provider-v4a/snapshot.json`, SHA
`7b3821cfbd1665291dad4d2a5792af68132131a66285ac6606ba060a9425c3be`.
Its actual public identity/fork/exec/UUID proof and protected-page/control proof
are `.cache/evidence/proc-identity-memory-copy-fixed.json` and
`.cache/evidence/proc-partial-copy-corrected.json`. Original Apple files and
other containers are unchanged.
