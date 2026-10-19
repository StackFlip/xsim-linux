## Status
Blocker: Original launchd_sim crashes in libdispatch after its synchronous IPC handoff kevent returns ENOTSUP 45.
Evidence: .cache/large/bootstrap-v47-sync-ipc-failure-capture-v1/snapshot.json
Next: After the user's credit pause ends, validate the candidate against actual server IPC state and collect live owner-container proof before freezing any provider.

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

## Repeated sync-wake touch on an existing note

Bootstrap's frozen v46 capture `9557ddd7` identifies original logd's
`dispatch_sync` ownership request as `EVFILT_WORKLOOP`, `EV_ADD|EV_DISABLE`,
`NOTE_WL_SYNC_WAKE|NOTE_WL_DISCOVER_OWNER`. Our backend returned EALREADY 37
when that note was already signalled. The original libdispatch treats that
receipt as fatal. The association with this precise backend branch was source
inference in the original capture.

`native/workloop_sync_wake_probe.c` makes that branch reproducible through
public `pthread_workqueue_setup` and `kevent_id`. A real Darwin waiter blocks;
a Mach semaphore gate prevents it deleting its note after the first wake.
The next ownership-discovery wake returns an error receipt with data 37 on
v46, both on host and platform 7, exiting 10. The platform-7 probe verifies the
original Apple libc UUID. See `before-v46.json`, including every attempt and
the initial failed run before the read-only runtime mount was restored.

The correction removes the duplicate-wake rejection. It retains the wake bit
until deletion, continues debounce and real thread-owner validation on every
touch, and avoids accumulating semaphore credits for an already-signalled
note. XNU `xnu-12377.1.9`, commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`,
read-only `/home/sal/repo/apple-oss-distributions/xnu/bsd/kern/kern_event.c:2166-2177`
retains accepted command flags. Its validation and touch at `:2654-2760`
accept another SYNC_WAKE and skip blocking a later SYNC_WAIT after the wake.
EALREADY at `:2445-2451` concerns a second thread-request attachment instead.
No Apple file changes and no unavailable scheduler/turnstile behavior is added.

Live on owned `xsim-native`, server 250/start 666569, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-workloop-sync-wake-v47-prefix`,
overlay `ios26-workloop-sync-wake-v47-overlay`, original runtime image SHA-256
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`:
host exits 0 in 0.276 s and platform 7 exits 0 in 28.979 s. Both prove the
repeated wake before gated deletion, an actual owner update to null, a
nonblocking sticky SYNC_WAIT, deletion/retirement, and wake-before-wait.
`live-host.json` and `live-platform7.json` include exact commands, provider and
program hashes, outputs and elapsed time. This is a component result. The
original logd, SpringBoard and GUI acceptance require bootstrap's separate run.

The final accepted snapshot `native-workloop-sync-wake-provider-v47-r1`, manifest
SHA `cb4e59d2974dd0feadefddd029c708b9167b26dc74333b8d81d7aa2c9c0f17ca`,
contains 219 read-only payloads, verifies, and has the same production bytes as
the measured candidate `c5cca993`. Only the two adapters differ from accepted
v46; the server and syscall table are unchanged. All 18 regression gates pass
in 611.953 s on the same server, including the updated baseline that requires
repeated-wake success. BANK 111/111/0, exact 24,576-byte OOL, original truncate
20 to 4097, and 183 repository tests with one skip pass. See the snapshot's
`evidence/summary.md` and `evidence/handoff.md`.

The first provisional original bootstrap run does not establish passage:
logd activated only after unload began near observer detach. Its 180-second
survival is inconclusive. Bootstrap is observing a longer second run; the
component snapshot records original-runtime acceptance as false.


The current close-driven named registration work is recorded in
[`vanished-progress.md`](vanished-progress.md). It retains requested terminal
notes after real descriptor detachment and distinguishes their user data from
registrations on recycled descriptors. The accepted frozen v18 provider changes only
the host and simulator adapters; no Apple image is changed.

# Named workloop backend

The original iOS launchd_sim reaches main, then its Swift Dispatch queue
requires real `kevent_id`/EVFILT_WORKLOOP behavior. The direct captured contract
is `.cache/evidence/bootstrap-kevent-id-contract.json`; the original abort is
`.cache/evidence/bootstrap-launchd-sim-workloop-failure.json`.

`native/workloop.[ch]` implements a bounded named queue backend over the genuine
Darling kqueue engine. Each ID has separate event storage, real Darwin manager
and callback threads, and Mach semaphore wakeups. Linux nice scheduling and the
actual pthread priority TSD apply to callback threads. The module itself does
not advertise capabilities; the kernel integration controls feature bit 0x80.

The exact integration ABI is:

```c
int xsim_workloop_setup(void (*callback)(uint64_t *, void **, int *),
                       int inherited_nice);
long xsim_sys_kevent_id(uint64_t id, const struct xsim_kevent_qos *changes,
                       int nchanges, struct xsim_kevent_qos *events, int nevents,
                       void *data, unsigned long *available, unsigned int flags);
```

The event layout comes from `native/workqueue.h` (72 bytes). Setup receives the
actual callback supplied to public pthread_workqueue_setup, never a guessed
private Apple entry point. The syscall handler returns counts or negative
Darwin errno. Registered callback results are validated and applied as actual
kevent changes. Kernel work owns the checked raw syscall375 table binding,
workqueue setup integration, build flag and `xsim-native` execution.

Async thread requests preserve their full metadata, check the original
64-bit debounce word against mask/expected value and return the loaded value.
ESTALE returns 70; IGNORE_ESTALE does not attach, delete or wake. Owner discovery
validates real Mach thread rights. SYNC_WAIT/SYNC_WAKE use real blocking/wake
semaphores and retain the signalled state across repeated wake touches. Bound
servicers and actual owners may
perform IMMEDIATE polls with their caller-owned data arena; unbound output,
unsupported stack-down allocation/parking modes, sync-IPC turnstiles and
unavailable filters return errors.
This is not a complete XNU scheduling/priority-inheritance implementation.
Manager failures remain observable through subsequent calls and inspection.
Last-note removal retires unused named storage; diagnostic destroy waits for
real callbacks and closes backing descriptors and semaphores.

The first standalone real Darwin probe passed in isolated `xsim-bootstrap`:
separate keyed kqueues, callback thread identity, maintenance nice19, exact
pipe byte and Mach payload, stale/ignored debounce, invalid address EFAULT14,
blocked sync-wait/real wake and the historical EALREADY37 before the correction
above, state removal and closed descriptors.
No mocked XPC/kqueue result is used in this probe. The installed public
platform7 route also passed with the live original Apple libc UUID, real
syscall375 binding and feature bitmap 0xd0:
`.cache/evidence/workloop-installed-simulator-provider.json`.
Expanded final-source direct tests additionally validate real Mach owner
discovery/end, automatic last-note retirement and unsupported calls without
registration side effects (`workloop-direct-provider.json`). These checks
fixed an observable teardown race and an unsupported-mode mutation. The
expanded installed baseline passes against the final copied-engine build in
`bootstrap-runtime-lifecycle-smoke/workloop_baseline.json`.
Original launchd now passes its prior dispatch abort and reaches its separate
[kern.bootargs boundary](bootargs-progress.md).

Original Apple XPC supplied a richer captured contract:
`.cache/evidence/ios26-xpc-workloop-sequence.json`. It registers Mach filter-8
with flags0x385, priority0x840008ff (OVERCOMMIT|FALLBACK), actual XPC udata,
receive options0x07000a0e and zero explicit buffer. A thread request invokes
the real callback, which polls flags0x20401 with nevents16 and a real 32768-byte
arena. Its captured change flags0x186 include DELETE|ENABLE|DISPATCH2, so this
also acknowledges deletion rather than merely rearming a receive note.

The optional `native/workloop-kevent-data.patch` changes only the copied pinned
libkqueue Mach receive source. It obtains the active workloop arena through
`int xsim_workloop_get_mach_data(uint64_t *address, uint64_t *length)`:
return1 supplies the actual arena, including zero length; return0 preserves
ordinary kevent64 defaults. The hook is active only on the actual polling
thread while queue state is locked. Existing server/XNU code receives into that
real range, supplies actual message/trailer lengths, and leaves overlarge
messages queued. No fabricated pointers or copied already-consumed messages
substitute for this path. Polls report remaining bytes after genuine receives.
Automatic callback storage belongs to the manager's stack and stays alive
through the real callback-thread join. External-owner readiness remains in the
engine until ownership ends, avoiding stale temporary-arena pointers.

The installed public platform7 poll probe passes in
`.cache/evidence/workloop-poll-installed-simulator.json`: genuine Apple libc
UUID, true zero-arena MACH_RCV_TOO_LARGE0x10004004 with the original message
preserved, payloads0x11/0x22/0x33, actual96-byte receives and residual32672,
DELETE0x186 acknowledgement0 with unchanged empty-poll residual32768, a fourth
manager-arena payload and normal cleanup. That first proof used the bounded
prior BANK server. The final combined-server regression also passes at
`.cache/evidence/bootstrap-runtime-lifecycle-smoke/workloop_poll.json`, in the
same still-live server as original iOS main, fork/exec and BANK lifetime checks.

The public simulator probe is built by `tools/build_workloop_probe.py` into
`.cache/native-workloop/workloop_probe_sim`. It binds public kevent_id and
pthread_workqueue_setup through canonical System imports, checks its platform
and the live original Apple libc UUID, and uses the explicit adapter path only
for diagnostic inspect/destroy. Build-only TAPI declarations do not supply any
runtime behavior. Its JSON manifest records commands and binary/source hashes.
`--poll` builds the separate `native/workloop_poll_probe.c` variant with the
same canonical provider/provenance checks. The native-kqueue builder snapshots
official source and records input, patch and compiled hashes; the original
cached source remains unchanged.

Primary source snapshots and exact commits/hashes are in
`.cache/evidence/workloop-source/manifest.json`:
[Apple XNU's workloop filter](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/kern/kern_event.c)
(`filt_wlupdate`, `filt_wlattach`, `filt_wltouch`, `filt_wlprocess`) and
[Apple libdispatch's event transitions](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/event/event_kevent.c).
The source contract is compared with the supplied original runtime's exact
call and disassembly; the public source version is not asserted to be the
runtime binary's build revision.
