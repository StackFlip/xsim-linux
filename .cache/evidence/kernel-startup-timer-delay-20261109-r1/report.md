# Startup minute timer: active initialization, with expiration time still unmeasured

The retained samples do **not** show SpringBoard continuously asleep on its CFRunLoop timer port set. They show startup work and three different RPC call chains. Candidate **(c) is demonstrated at the sampled times**. The exact allocation of the 497.761 seconds between initialization, expiration and IPC remains unknown: there is a **494.595-second hole in the profiler output** covering almost all of the delay. A warning-only diagnostic provider is frozen for the missing expiration/enqueue/wakeup measurement. No fix or live validation is claimed.

Brief SHA-256: `10e33d977acf605e7dd315081b5acee5e81fccd36d927c1724a70531806a5027`.
Model ID: `gpt-6.1-sol` (OpenAI).

## Retained evidence and caller resolution

Inputs are display r9's `summary.json`, `timer-events.json`, `observer-summary.json`, original PID8135/start19741972 authentication and mapping, and `large/application-followup/observe-springboard/stdout`. `resolved.json` retains PCs, relative addresses, symbols and input hashes. The SpringBoard framework is freshly hashed to `388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a`, matching the r9 authentication. Its retained executable mapping starts at `0x7eba7f6c2000`, file offset `0x4000`, equal to the universal file's x86_64 slice offset; its __TEXT VM is zero.

The provider client is taken from frozen parent 0faf6d92. Its base `0x7eba5df07000` is **inferred**, not a newly authenticated live mapping: it makes the syscall PC exactly `_linux_syscall+9` and resolves all five saved provider callers for each sample. The retained early process mapping predates this library's load. The independent LLVM output `kernel-rpc-assembly.stdout` confirms that 0x79314 follows the RPC receive-message call. The original Apple framework and executable identities are authenticated by r9; no live authentication happened here.

| Sample UTC / deadline offset | Top provider chain | Original SpringBoard callers |
| --- | --- | --- |
| 14:53:00.692 / +0.726s | `dserver_rpc_explicit_mach_msg_overwrite+0x2e4` (0x79314), its wrapper, `mach_msg_overwrite_trap_impl`, `mach_msg_trap_impl` | `_undimFromSource:+0x28e` (0xb03668), idle timer coordination, `_completeStartupAfterMainSceneConnect:+0x25c2` (0xd36b0), embedded scene connection |
| 14:53:02.673 / +2.706s | `dserver_rpc_explicit_pthread_canceled+0x2b1` (0x76921), wrapper, `sys_pthread_canceled`, `sys_read+0x19` | `SBPrototypeController init+0xcc` (0xb1679e), sharedInstance, idle timer descriptor creation, same startup completion |
| 14:53:04.671 / +4.704s | same cancellation RPC, then `sys_close+0x12` | same prototype-controller/startup callers |

All three Linux calls are recvmsg on fd1023. The first is a Mach-message RPC during backlight startup; its Mach receive name/options were not captured, so the precise port cannot be named. The latter two are cancellation-check RPCs during read/close, not receives on the minute timer port set. A shared transport FD does not identify the Mach operation. `springboard-init-assembly-corrected.stdout` preserves LLVM's original init-method instructions; the first command used an unsupported architecture spelling and its error is retained separately.

There are 306 profiler records. The last before delivery is 14:53:04.671; the next is **15:01:19.266**, after delivery. Do not extend three samples across that interval or describe this as continuous two-second coverage. The r9 directory contains no supplied `last-profiles.json`; the similarly named artifact is from r8 and was not used as r9 evidence. This investigation's `last-profiles.json` is explicitly extracted from r9's own stdout. The gap might be an observer scheduling/interrupt problem; it does not establish that the target was stopped.

Independent original SpringBoard log entries show its main Darwin thread102 doing work at 15:01:08.046 (keyboard willHide), 15:01:09.841 (setup completion check), 15:01:14.280 and 15:01:15.687 (Assistant preferences), 15:01:16.609 (keyboard didHide), and 15:01:17.326–17.695 (input-view reload). The timer callback enters at15:01:17.727 and logs at17.852. These are concrete intervening activities, not proof of which message woke a receiver. Home recognition at15:01:08.347 is a controller observation, not an IPC wakeup. `selected-springboard.log` preserves the exact selected lines.

## Bounded server log and source analysis

`server-span.json` hashes **only bytes29777355704–30625792833** of the retained server log: SHA-256 `12a9113ca2474e7ce460a9e0c15da32f8bf2f7d52303bbf7fde70e8cde7d2dcf`, 6,835,813 lines. They include 3,803,565 unsupported effective-thread-policy warnings, 1,436,648 lock and 1,436,648 unlock warnings, and 158,129 PthreadCanceled stub warnings. No expiration/enqueue/receiver timing exists in that warning-level span. The warning volume is a possible performance cost, not a measured explanation of497seconds.

The following provider references are under `/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/source/darlingserver/` (the authenticated parent's source inventory). They are distinct from modern XNU:

* `duct-tape/xnu/osfmk/kern/mk_timer.c:166-210` releases the timer lock and sends a real expiration message; its return is discarded. Arm success alone does not observe this execution.
* `src/server.cpp:93-115,596-619` arms an absolute CLOCK_MONOTONIC timerfd, reads its readiness and schedules `dtape_timer_fired` as a kernel microthread. `duct-tape/src/timer.c:53-56` expires the timer queue. `duct-tape/xnu/osfmk/kern/thread_call.c:1918-1970` moves eligible delayed calls to the pending queue; `:705-715` wakes the call group. The timer uses ordinary `thread_call_setup` (`mk_timer.c:97`), so callback-worker scheduling follows that queue. Candidate(a) is possible through late timerfd service, microthread/group scheduling or lock contention; no intentional497second delay is present. This is not evidence that any one happened.
* `duct-tape/xnu/osfmk/ipc/ipc_mqueue.c:775-834` searches for receivers and enqueues if none was selected. `:840-899` handles peek/direct delivery. `duct-tape/xnu/osfmk/kern/waitq.c:2403-2534` checks the queue and walks linked sets; `:2100-2140` selects set waiters or preposts. `ipc_mqueue.c:1117-1147,1227-1236` checks set preposts before asserting a receive wait.
* `waitq.c:3194-3227` identifies and makes the selected thread runnable. `duct-tape/src/thread.c:538-559,576-600` uses TH_WAIT plus the wait-publication lock to coordinate park/resume. Candidate(b) would require a defect in membership, prepost/selection, or the wake/scheduler handoff. Queueing with no receiver is expected while the main thread is doing startup work; it is not itself a missed wake. No specific race is demonstrated by r9.

Read-only reference `/home/sal/repo/apple-oss-distributions/xnu`, tag `xnu-12377.1.9`: `osfmk/kern/mk_timer.c:140-184` separates expiration from arming, but uses a newer keep-alive/preallocated-kmsg implementation than the provider. `osfmk/kern/waitq.c:1177-1243` searches linked port sets and preposts when no waiter is selected; `:834-917` carries selected threads into scheduler wakeup. These support the intended semantics, not byte equivalence to the ported implementation. The clone was not modified or fetched.

## Diagnostic handoff

Frozen provider:
`/mnt/DATA/xsim-linux-cache/kernel-startup-timer-delay-20261109-r1/provider-final`

`snapshot.json` SHA-256: **`f673f19ba2e42b71fe008455188c06995c48de6af32acc5a19d9616fbe5f5920`**.
Parent: `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`.

Only darlingserver runtime bytes change. Of the773 parent payloads, only darlingserver and build provenance differ; the frozen manifest contains777 payloads including the patch, builder and host tests. Files are read-only and the manifest verifies every payload. No owner has received or installed it.

`native/patches/darlingserver-startup-timer-diagnostic.patch` adds Warning records only:

* `expire`: timer port pointer, monotonic now and requested soft deadline, just before releasing the timer lock for send.
* `receiver`: receiver-name, port pointer, monotonic now, linked-set ID, selected thread ID, receive-object pointer and receive state. It executes after the existing identify-and-wake call while queue/thread locks remain held. A zero thread means that search selected none; nonzero has already passed through thread_go. For a Mach receiver, receive-object equal to the logged port denotes a port receive; a different receive object denotes the associated set and can be joined to that set's captured identity.
* `enqueue`, `enqueue-peek`, `handoff`, and `send-return`: the actual selected path, timestamp and return/result, without adding a wake or changing message content.

The IPC records are restricted to IKOT_TIMER destination ports; type is read under the existing mqueue lock. Expiration logs necessarily originate from mk_timer. Deadline arithmetic is left to the reader using raw unsigned nanoseconds. Logging adds overhead and is not timing-neutral; no behavior change beyond diagnostics is intended.

`tools/build_startup_timer_diagnostic.py` verifies the frozen parent and complete source inventory, applies only the two diagnostic-source changes, builds offline, and freezes the result. **Six focused tests pass**, including production mk_timer code with its actual generated trap95 path, production ipc_mqueue_post against controlled host backends (queued, direct, port-set and peek paths; non-timer logging exclusion), client binding preservation and address-resolution bounds. See `focused-final.{json,stdout,stderr}` and `build.{json,stdout,stderr}`. An initial fixture compile exposed an indentation warning and an unused stub parameter; both were corrected before the passing run. No full suite, container operation, Apple process run, prefix change, Apple-file modification, progress-note/PORTING/metrics edit or push occurred.

Next measurement: use the frozen provider to join port215835's successor timer identity across expiration, enqueue/direct handoff and CF delivery. If expiration is punctual but the message queues while startup continues, measure entry into the main run-loop receive; if a selected receiver remains stalled, inspect that specific wake path. The original 497.761seconds remains incompletely attributed.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
