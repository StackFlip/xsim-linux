# Kernel: why SpringBoard's first minute timer is delivered 497.8 s late (2026-11-09, r1, offline)

Owner: kernel (`xsim-native`). Offline, plus an optional diagnostic freeze; no
live run. Read CLAUDE.md, docs/native-kernel-progress.md ("Mach trap 95 ...
routed"), docs/mach-timer-progress.md, and
`.cache/evidence/display-springboard-secondboot-20261109-r9/report.md` ("Timer
chain and presentations").

## Measured (display r9, kernel 0faf6d92)
Original SpringBoardFoundation armed its mk_timer at 14:52:29.390 UTC:
port 215835, flags 3, leeway 0, deadline 14:52:59.967 UTC on the 1/1
timebase, continuous base 0. The return was 0. CF delivery came at
15:01:17.727, 497.761 s late, about 9 s after the home screen first appeared.
Through the wait, the main thread sat in Linux recvmsg on fd 1023 (samples
+0.7, +2.7 and +4.7 s after the deadline). The next five minutes' timers were
delivered 1.3–2.2 s after their deadlines. The server log (warning level) is
under `/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r9/`;
the scanned range for r9 is bytes 29777355704–30625792833.

## Question
Where were the 497 s spent? The candidates are:
- (a) the server expired the timer late: the duct-tape thread_call delayed
  list or the timer servicing thread;
- (b) the expiration message was queued on time, but the main thread's
  receive on its port set did not wake: a port-set or waitq wakeup missed
  until another message arrived;
- (c) the main thread wasn't in the run loop's receive at all, but blocked
  in some other RPC on fd 1023.

1. From the retained log and the r9 observer data (`timer-events.json`,
   `summary.json`, `last-profiles.json` and the main-thread caller chains):
   what was the main thread waiting on? Resolve the caller chain against the
   authenticated images: mach_msg on the CFRunLoop port set, or some other
   call. What else happened around 15:01:08–15:01:17 that could have woken
   it?
2. From source (`duct-tape/xnu/osfmk/kern/mk_timer.c:143-184`, the duct-tape
   thread_call implementation, ipc_mqueue/waitq for port sets), say whether
   (a) or (b) is possible and how, with file:line.
3. If it cannot be settled offline, prepare the narrowest diagnostic
   provider on parent 0faf6d92…. It logs at Warning, for mk_timer ports
   only:
   - the expiration time against the deadline;
   - the message enqueue;
   - whether a receiver was waiting on the port or its port set, and which
     thread was woken.
   Add host tests, freeze it, and do not change behaviour.

Run focused tests only. Never modify Apple files. Commit with
`git commit --only <files>`; never push. Do not edit docs/PORTING.md,
docs/metrics or progress notes. Write your report to
`.cache/evidence/kernel-startup-timer-delay-20261109-r1/report.md`. End with your
conclusion, the snapshot path and SHA if you froze one, your Model ID and
your Co-Authored-By trailer.
