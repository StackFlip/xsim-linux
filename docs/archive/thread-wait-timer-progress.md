# Thread wait timer lifecycle

The stale finite receive deadline is fixed in an isolated server build. An
actual successful 500 ms Mach receive previously left its deadline armed;
the following infinite receive returned MACH_RCV_TIMED_OUT after 397 ms.
The unchanged public probe now waits 1,201 ms and receives the sender's exact
second payload. A deliberately empty 250 ms receive still times out normally.
Both pthread join and actual Mach port destruction succeed.

The display owner's unchanged regression also passes. A real MIG418 request
acquires the parent per-user registration context with a 5,000 ms timeout.
The same thread's later `mach_msg(options=2, timeout=0)` waits eight seconds,
receives the exact delayed message, and exits zero. Server PID 28 remains
alive in `xsim-bootstrap` using `bootstrap-wait-timer-prefix`.

Evidence is `.cache/evidence/wait-timer-verification.json`, with separate
baseline, public-probe and MIG418 logs. This is a receive lifecycle check;
original child-domain responses and UI execution remain separate gates.

## Source contract and reproduction

Pinned XNU `osfmk/kern/sched_prim.c:thread_unblock` cancels `wait_timer` while
holding the thread lock. It decrements `wait_timer_active` only when the
original `timer_call_cancel` removes a pending timer, clears
`wait_timer_is_set`, and clears TH_WAIT, TH_UNINT and TH_WAIT_REPORT before
making the thread runnable. The existing expiration callback decrements its
active count and clears a wait only when that timer remains active.

Darling's `duct-tape/src/thread.c:thread_unblock` previously set the result and
resumed the thread without that lifecycle. The new checked
`native/patches/darlingserver-thread-wait-timer.patch` restores those exact
timer and wait-state operations before the real resume hook. It changes no
timeout argument, receiver result, message, port or authentication value.
The source is the pinned official Darling server/XNU tree already recorded
by `tools/prepare_native_server.py`.

```bash
python3 tools/build_wait_timer_probe.py
python3 tools/prepare_native_server.py --build \
  --build-dir .cache/large/native-wait-timer-server-build --jobs 6
```

The first verified artifact is
`.cache/large/native-wait-timer-server-build/server/darlingserver`, SHA-256
`3cad4d5672f72bf4f98d323bff5f2704c20a78379f3882a94ae3d07eb379d3e7`.
Its `build-provenance.json` records all ten patches, the compiler/container
and wrapper source hashes. It includes the receive-right correction and the
first process-info source; that process-info implementation's UUID scan still
needed the kernel owner's separate correction. A new immutable build includes
that correction. No process-info success is inferred from the timer tests.

Bootstrap work owns this timer patch, probe and preparation/build integration.
Kernel work owns process-info and receive-right adaptation. Only the assigned
bootstrap container was restarted for this check; sibling containers were
unchanged. The original Apple runtime remains read-only and unchanged.
