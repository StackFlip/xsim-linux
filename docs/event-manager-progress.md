## Status
Blocker: None current; the original launchd import stall recorded here is past, since original launchd_sim now spawns launchctl and lsd, and no measured run has failed in named IOHID workloop scheduling since.
Evidence: .cache/evidence/native-manager-priority-v17c/verification.json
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

## Observed request and actual worker

Display's public Mac dispatch source registers a real Mach receive right and
queues its message. A serial callback runs, but the source callback does not.
The frozen diagnostic is `display-mach-manager-diagnostic-v1`, snapshot SHA
`5a871e27bd99b2373ea31a5187db5ff5ae881e7dceaddbcd54a9d420347687fd`.
Matching direct kevent registration and receive controls pass. The trace
identifies `_pthread_workqueue_addthreads(1, 0x02000000)` returning unsupported
45. No manager worker reaches the blocking kevent poll.

The worker backend now recognizes that exact event-manager mode. It starts a
real Darwin pthread at the process's actual Linux base nice level. It passes
`0x02000000` unchanged in the reserved priority TSD slot and the registered
callback argument. Mixed manager/QoS modes remain unsupported. Pinned Darling
libdispatch routes the decoded unspecified-QoS manager request to its manager
queue and then performs the real blocking kevent poll.

`.cache/evidence/native-event-manager/worker-route.json` records the manager
callback, blocking poll, actual Mach event and intact message delivery.
`worker-tsd-linux-nice.json` directly observes TSD and callback priority both
`0x02000000`, and actual Linux nice12 matching the process baseline. The earlier
public getpriority trace used Darwin's returned number; the corrected trace
uses Linux getpriority syscall140 and its documented bias conversion.

The public source probe fails on accepted v8 with wait49/exit5, then passes on
the candidate with receive0, message ID4242 and payload `0xfeed1234`. Both host
and original-library platform7 runs pass. The prior 25-second delayed dispatch
control passes in both wait and dispatch_main modes, recorded separately as
`dispatch-after-wait.json` and `dispatch-after-main.json`.

The provisional frozen provider is
`.cache/large/native-event-manager-candidate-v9/snapshot.json`, SHA
`66032c235fe7e50edd3dd95b56a9fbabd1d1e2051f8790d77cc5c40bc232fa86`.
The owned auxiliary prefix is `native-event-manager-prefix` and the overlay is
`ios26-event-manager-overlay`. The server and loader retain accepted v8 bytes.
The coordinator authorized display to install this immutable candidate in its
own domain while the remaining kernel regression runs. This authorization does
not make the provider accepted or establish a Simulator frame.

## Accepted v9

The accepted snapshot is
`.cache/large/native-event-manager-provider-v9/snapshot.json`, SHA-256
`c8611ef7f5325553e0aa6ea43a43638bcdf17166c6d0bd829944bd2c316b290f`.
All 64 files are hash-verified and read-only. Provider binaries are identical
to the provisional snapshot installed by display; acceptance adds evidence.
All 18 existing original-library component gates pass without restarting
server 4416. BANK lifetime reports 111 created, 111 released and zero live.
Both credential lifecycle modes preserve the exited Linux leader proof.
Repository discovery passes 67 tests.

The frozen snapshot includes the delayed-dispatch diagnostic source, executable,
build manifest and both new runs, plus the exact-priority worker trace source
and executable. `native-event-manager-regression/frozen-verification.json`
records the immutable handoff and byte equivalence.

Bootstrap's separate original launchd child reaches spawn fd-actions but blocks
in `_xsim_kqueue_dup` on inherited `_kq_mtx`; the owning parent thread cannot
release that child copy. Evidence is
`.cache/evidence/bootstrap-v8-core/child-kqueue-lock.json`. This next fork
lifecycle contract is outside the accepted manager-worker change.
