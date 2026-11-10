## Status
Blocker: None current; original xpcproxy's process-event registration (ENOTSUP45) recorded here was replaced by the process-event backend in docs/process-events-progress.md, and original launchd_sim now spawns launchctl and lsd.
Evidence: .cache/evidence/bootstrap-v13-core/verification.json
Next: Reopen this note only when a measured original run fails in this component again; live blockers are in docs/metrics/current-blockers.md.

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

## Wait-publication acceptance hold

Provisional loader snapshot `native-mldr-lifecycle-candidate-v11` remains
immutable and unaccepted. All 18 original component gates passed on server
6820. Independent display allocation, 256 exact Qt pixels, normal host removal
and a subsequent Mach callback also passed. BANK survivor validation then
stalled in `usleep(10000)` before its post-donor checks; a standalone 1 ms sleep
also stalled without BANK or debugger coordination.

The server capture shows an expired timer queue with a disarmed timerfd and
an unprocessed timer callback. One permanent kernel worker has an awakened
Mach wait result and no wait queue, while its C++ microthread remains suspended.
The pinned `thread_block_parameter` drops the thread lock between testing
`TH_WAIT` and publishing suspension; `Thread::resume` ignores a wake during
that interval. This is a separate unchanged-server race, not evidence that the
loader signal mask blocked the receiver (its Linux signal mask was zero).

`wait-publication-deterministic.json` compiles the actual before/after block
and unblock functions with the pinned libsimple lock implementation. A forced
wake in that interval produces awakened-but-not-resumed before the change and
an actual resumed wait after it. The candidate uses the existing suspend lock
handoff, with death notification after releasing the handed-off lock to avoid
a terminating-thread lock inversion. The new server passes real short sleeps, retired-main signal/Mach and BANK
111/111/0. Independent display v12 repeats original allocation, 256 exact Qt
pixels, normal host removal and continued Mach RPC successfully. The full original
component regression subsequently passed on the same server.

## Observed socket ownership failure

The original display allocation and Qt frame transfer succeed, then normal
managed-host removal aborts darlingserver with `Client-pushed reply overwriting
existing saved reply`. The captured interrupt frame holds MachMsg reply38;
the pushed reply is Kprintf4. Keeping the overwrite check exposed a real
ownership failure rather than a duplicate IOSurface response.

The frozen address capture is
`.cache/large/display-saved-reply-address-capture-v2/snapshot.json`, SHA-256
`26741fa78b3251ccf5fd951238e3be734c1b1ea490fe7cc8d5dd7a9469731853`.
Host main namespace thread28 and worker42 send requests from the same abstract
socket `0100003365623537`. Main sends Kprintf4; worker42 pushes its reply despite
having no Kprintf request of its own. A different worker uses a distinct socket.

The installed ELF loader, SHA-256
`0953a5e6db6f1f9ae2d89124ac9ef1ed65cb734488623eb9a66cd43596be47ea`,
closes the retiring main thread's RPC descriptor without clearing its TLS value.
It then waits in sigsuspend with an empty mask. A later signal runs an RPC using
the stale descriptor after the allocator has reused it for a live worker. The
upstream debug log independently records main checkout and its later return as
a new server thread on interrupt entry. Exact disassembly and findings are in
`.cache/evidence/native-saved-reply/`.

## Source repair and focused check

The build uses Darling revision `e947f0d5a3c6bba27e3631d9bf0da2a9840e6894`.
The patch blocks signals before thread checkout, clears the TLS descriptor
before closing it, and keeps the retired main thread's signals blocked while
it waits. Process-directed signals can reach remaining live threads. The
server's reply ownership checks remain unchanged. No Apple file is altered.

The focused public probe retires main through pthread_exit, starts a receiver
after descriptor reuse becomes possible, delivers SIGUSR1 to the process,
performs a Mach RPC inside the signal handler, and sends a real Mach payload.
It reports one signal callback, zero retired-main callbacks and intact payload
`feedbeef`. The first probe receive buffer lacked trailer capacity; the corrected
buffer records receive result0. The initial payload failure is retained as
fixture evidence and is not attributed to the loader.

The provisional snapshot is
`.cache/large/native-mldr-lifecycle-candidate-v11/snapshot.json`, SHA-256
`de4bde0315179a4e69d012c209e6350b2caa1e0fae030bf35ba9fb2530a1601c`.
It contains accepted v10 providers/server plus the repaired mldr. The auxiliary
owner uses `native-mldr-lifecycle-prefix` with `ios26-kqueue-abi-overlay`.
The accepted v10 prefix and snapshot are preserved. This provisional result
was held for the separate wait-publication failure; the combined acceptance
below supersedes that hold.

## Accepted combined lifecycle result

The loader is accepted together with the independently required wait-publication
correction in `native-wait-publication-provider-v12/snapshot.json`, SHA-256
`b81a9d64066dcd6f68265f401145b67c15fcf60c0702503f017938a9e0effb3e`. All 18 original gates,
BANK 111/111/0, the focused signal/Mach and sleep controls, deterministic wake
and termination tests, and 67 repository tests pass. Independent display repeats
original allocation, 256 exact Qt pixels, host removal and continued Mach RPC on
the same v12 provider bytes. See `wait-publication-progress.md` for the separate
server race and acceptance boundary.
