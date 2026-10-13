## Status
Blocker: Original startup and HID adoption remain incomplete despite the accepted named close/delete correction.
Evidence: .cache/evidence/native-vanished-v18/verification.json
Next: Follow bootstrap’s next measured original startup boundary and display’s host-reaping evidence without changing the accepted provider speculatively.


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
semaphores and reject repeated wakes. Bound servicers and actual owners may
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
blocked sync-wait/real wake/EALREADY37, state removal and closed descriptors.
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
