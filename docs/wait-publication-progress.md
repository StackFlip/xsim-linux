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

## Captured failure

While validating the provisional loader retirement fix, BANK's surviving
recipient received its voucher but stalled in the coordinator's `usleep(10000)`
loop before post-donor redemption. Its main thread had a zero Linux signal
mask and waited in the real semaphore-timedwait RPC. A standalone 1 ms sleep
also stalled without BANK or debugger coordination. The old accepted loader
and server in `xsim-native` passed the same sleep control; that comparison alone
does not isolate a loader regression because the server state differs.

The decisive auxiliary server capture shows an expired timer queue, a disarmed
timerfd and a queued timer callback. One permanent kernel worker was already
awakened in dtape, with no wait queue, but remained suspended in the C++
scheduler. The other worker was genuinely waiting. Exact captures are
`native-saved-reply/server-timer-stall.json`, `server-timer-workers.json` and
`server-runner-state.json` under `.cache/evidence/`.

The pinned `thread_block_parameter` tested `TH_WAIT` while holding the thread
lock, dropped it, then called the suspension hook. A wake between those steps
was discarded by `Thread::resume` because `_suspended` was still false. The
worker subsequently suspended without a remaining wake to resume it.

## Correction and evidence boundary

The internal dtape thread gains a tail lock. Blocking acquires it under the
existing thread lock and hands it to the existing `suspend(unlockMe)` mechanism.
Wake acquires that same lock before resuming the worker. The scheduler releases
the handed-off lock only after `_running` is false and `_rwlock` is released.
Death notification now follows that release, avoiding a reviewed cycle where
a waker holds the XNU thread lock while waiting for publication and death cleanup
tries to acquire the same thread lock. Existing XNU and dtape field offsets are
preserved; this server-private tail allocation is rebuilt with its consumers.

`tools/verify_wait_publication.py` compiles actual extracted production
block/unblock functions and the scheduler epilogue with the pinned libsimple
locks. The forced early wake produces awakened-but-not-resumed before the fix,
and an actual resumed wait afterward. A concurrent termination/wake fixture
reproduces the initial handoff's old-epilogue deadlock and passes with the
corrected death ordering. The hooks model scheduler boundaries; these fixtures
do not claim to execute the full server or its continuation paths.

The new owned `native-wait-publication-prefix` runs server 8617, SHA-256
`c68f47b9bd101d95948b9810f705c391f78fbb31542cee17d2f5f7537fa505b5`,
with the provisional loader SHA-256
`0f60496cc889d11d025154f04e4058e356f2e47c5c38a6bc9f08fe6419400bf9`.
Real 1, 10, 100 and 500 ms sleeps pass; the retired-main signal/Mach payload
probe passes; BANK creates and releases 111 values with zero live values on
that same server. Providers and Apple files are unchanged from the prior
candidate except for the recorded server correction. The prior prefix and
immutable snapshots remain preserved.

Provisional `native-wait-publication-candidate-v12/snapshot.json`, SHA-256
`65aada401d97f7e72e6b1e793228cd3a3f4fb91d3a25a5bed0f10643175353be`,
contains 80 read-only files. It was the provisional handoff used for independent display validation;
the accepted result below preserves all candidate payloads. No Simulator boot, SpringBoard, app or input acceptance
is claimed.

## Accepted v12

Frozen `native-wait-publication-provider-v12/snapshot.json`, SHA-256
`b81a9d64066dcd6f68265f401145b67c15fcf60c0702503f017938a9e0effb3e`, contains
91 read-only files. All 18 original component gates pass on server 8617. BANK
creates and releases 111 values with zero live values; the post-regression
counter capture remains 111/111/0. All 67 repository tests pass.

Independent display validation on identical candidate bytes confirms real
original IOSurface allocation, 256 exact Qt pixels, actual managed-host absence
after removal, and a subsequent real Mach callback. Frozen display evidence is
`display-wait-v12-capture`, SHA-256
`797becae43d0bee59f17d13d12ee4484500b3f363b42a1fcd3912d168ebd5ca7`.
The original SFB reuse fence still times out and HID still faults; those results
are not covered by this accepted loader/wait component gate.
