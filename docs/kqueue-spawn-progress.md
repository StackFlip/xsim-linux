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

## Original failure and deterministic reproduction

Bootstrap's unchanged launchd child blocks before xpcproxy exec in
`_xsim_kqueue_dup`, reached through spawn's `dup2` file action. Its copied
`_kq_mtx` belongs to an absent parent thread. The original capture is
`.cache/evidence/bootstrap-v8-core/child-kqueue-lock.json`.

The controlled probe uses public kqueue and posix_spawn calls, plus an explicit
address derived from our own adapter's symbols to hold its actual queue mutex
in a helper thread. `native-kqueue-fork/before-long.json` records main entry,
real mutex acquisition, spawn while held, and successful parent unlock; the
child still waits on its inherited copy. The initial 17-second timeout did not
reach main and is inconclusive. Runtime startup needs a longer allowance.

Calling upstream `xsim_kqueue_atfork` after the genuine libSystem child hooks
allows that simple child to exec, but leaks a duplicated queue descriptor into
the child. `alias-existing-hook.json` records child fd90 still open. Local XNU
`bsd/kern/kern_event.c` marks queues `FG_CONFINED` and `UF_FORKCLOSE`, and
`kern_descrip.c` excludes confined descriptors during fork table copying.

## Spawn-specific lifecycle

The adapter now quiesces the queue map, each unique queue and the listen
registry before genuine libSystem prepare callbacks. Queue creation retains
the same map lock through descriptor allocation and publication; failure
cleanup closes unpublished descriptors before releasing the lock.

The parent restores the genuine libSystem state and releases those locks.
After genuine libSystem child callbacks, the child closes every queue alias
and private watcher descriptor through the internal close primitive. It does
not delete shared epoll registrations or send unregister requests through a
parent's channel. Copied in-flight reference counts do not determine cleanup.
The child drops private queue metadata, whose pages the imminent exec or
_exit reclaims. This path serves posix_spawn's internal child, which does not
return to client code or run client atfork callbacks; it does not claim general
ordinary-fork event-engine support.

The expanded probe checks original and duplicate descriptor closure, real
child execution and fd91 payload, preservation of an already queued parent
USER event, and continued delivery to a parent kevent waiter active across
spawn. It uses a 70-second waiter allowance for original runtime startup.

The first event control exposed an independent backend limitation:
`EV_ADD | NOTE_TRIGGER` does not raise the event in the pinned libkqueue
implementation. Its create function adds an eventfd, while its modify function
handles NOTE_TRIGGER. The revised fork control registers and triggers in
separate calls, verifies delivery, then triggers again before spawning. That
narrows the fork test without claiming the combined public operation works.

## Ownership

The live experimental auxiliary prefix is `native-kqueue-abi-prefix` with
`ios26-kqueue-abi-overlay`. Earlier experimental prefixes are stopped. The
accepted v9 snapshot remains immutable; no other owner's domain was changed.
The server and loader retain the accepted v9 bytes while this adapter gate is
under test.

## Structure layout check

The initial candidate placed spawn bookkeeping before existing queue fields.
No corruption was observed, and the adapter rebuilds common helpers including
knote.c, but that layout raised a compatibility concern. The corrected patch
appends both fields after kq_tofree. Compiler record layouts prove every old
field offset remains identical; sizeof changes from 13896 to 13912 bytes.
The rebuilt kqueue.c owns the allocation with sizeof(*kq). No unchanged helper
allocates or copies a queue by its old size; other source-tree allocators belong
to unbuilt kqlite/kernel variants. Exact commands and layouts are in
`native-kqueue-fork/abi-layout-verification.json`.

The corrected focused probe passes in 45.65 seconds. Its immutable candidate is
`native-kqueue-spawn-candidate-v10-abi/snapshot.json`, SHA-256
`70f49fcb486319e1ce8b1d0e614c1c55a4170ebb2c993e813d8f3207bf5eac73`.
It supersedes the held 6d65d1 candidate. The accepted snapshot is
`native-kqueue-spawn-provider-v10/snapshot.json`, SHA-256
`de7a968de1998f954d9dee81b6336e2de392ab2843842402b2316878392b6e7b`, with identical provider bytes
and 65 read-only files. All 18 original-library component gates pass on the
same server 6186; BANK records 111 created, 111 released, zero live. All 67
repository tests pass. Evidence is `native-kqueue-spawn-abi-regression`.
Bootstrap's independent corrected-provider retry reaches original xpcproxy
exec and the precise missing dataless spawnattr symbol; no daemon main is
claimed. See `bootstrap-v10-abi-core`.
