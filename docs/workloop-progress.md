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
semaphores and reject repeated wakes. Unsupported sync-IPC turnstiles, automatic
stack-data allocation, extra event modes and unavailable filters return errors.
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
fixed an observable teardown race and an unsupported-mode mutation; the final
expanded installed variant is staged for recheck against the matching build.
Original launchd now passes its prior dispatch abort and reaches its separate
[kern.bootargs boundary](bootargs-progress.md).

The public simulator probe is built by `tools/build_workloop_probe.py` into
`.cache/native-workloop/workloop_probe_sim`. It binds public kevent_id and
pthread_workqueue_setup through canonical System imports, checks its platform
and the live original Apple libc UUID, and uses the explicit adapter path only
for diagnostic inspect/destroy. Build-only TAPI declarations do not supply any
runtime behavior. Its JSON manifest records commands and binary/source hashes.

Primary source snapshots and exact commits/hashes are in
`.cache/evidence/workloop-source/manifest.json`:
[Apple XNU's workloop filter](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/kern/kern_event.c)
(`filt_wlupdate`, `filt_wlattach`, `filt_wltouch`, `filt_wlprocess`) and
[Apple libdispatch's event transitions](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/event/event_kevent.c).
The source contract is compared with the supplied original runtime's exact
call and disassembly; the public source version is not asserted to be the
runtime binary's build revision.
