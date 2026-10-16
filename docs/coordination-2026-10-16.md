# Coordination 2026-10-16 (evening)

Chief-of-staff diagnosis and decisions. Owners read this before the dispatch
below. It supersedes the `Next:` lines in the three owner notes.

## Diagnosis

- 24 commits today. v31 and v32 passed measured UI spawn-state gates in the
  morning; bootstrap's v35 replay then spawned SpringBoard, RunningBoard and
  backboardd from original launchd_sim. That is the furthest the original UI
  set has ever run.
- The whole critical path is now blocked on one server defect. RunningBoard
  sends a Mach message with out-of-line memory to launchd_sim. To land that
  memory the server performs a server-to-client (S2C) call on a launchd_sim
  thread that is not currently in a server call, so it uses the real-time
  signal path (`darlingserver/src/thread.cpp:1015-1110`). The client thread
  answers with `S2CPerform` (call number 24, `src/call.cpp:979`), which ups
  the thread's interrupt-enter semaphore and waits on interrupt-exit. The
  bootstrap capture shows that up returned, yet the server-side waiter on the
  same enter semaphore never wakes. Both semaphores read count -1.
- Kernel's v36 candidate tried to fix this by skipping thread impersonation
  during the three private S2C waits. It produced the duct-tape panic
  `Failed to lower up-count of duct-taped XNU semaphore` (semaphore_wait
  returned something other than SUCCESS/ABORTED). The follow-up diagnostic
  was abandoned when the agent refused to attach a debugger. That refusal was
  wrong: see the new "Debugging authorization" section in `CLAUDE.md`.
- Nothing in the display workstream is on the critical path until backboardd
  survives launch. The HID close fault remains a real but later blocker.

## Decisions

1. v36 stays HOLD as a patch. The diagnosis resumes with instruments that
   change no provider: `DSERVER_LOG_LEVEL=debug` on a fresh server (the `s2c`
   log category already traces every step), the server log at
   `$DPREFIX/private/var/log/dserver.log`, and gdb/strace attached to the
   owner's own darlingserver.
2. The question to answer is narrow: when `S2CPerform` ups the enter
   semaphore, is it the same semaphore object the `_s2cPerform` caller is
   waiting on, and which XNU thread/microthread does the duct-tape layer wake?
   A yes/no with addresses from a measured run, then the smallest fix.
3. Bootstrap supplies the client-side half from its own v35 prefix: a single
   replay that reproduces the stall, then the Linux thread states of
   launchd_sim and the three UI children at the stall. No server changes.
4. Display resolves the HID close fault cause (RDI zero into
   `IONotificationPortSetDispatchQueue`) on its own container, time-boxed.
   Backboardd will need working HID before any frame.

## Dispatch

- kernel (`xsim-native-aux`): decision 1 and 2. Reproduce the stall with the
  existing same-task OOL control under debug logging; read the semaphore and
  thread identities from the log and from gdb on the live server; name the
  defect in plain words in the `Blocker:` line; implement the narrowest fix
  as a new patch; measure all18 + BANK + the OOL control; freeze.
- bootstrap (`xsim-bootstrap`): decision 3. One replay, one evidence
  snapshot, one `Blocker:` line that says which launchd_sim thread is in
  which syscall with which signals blocked or pending.
- display (`xsim-display`): decision 4. One measured run, time-boxed to the
  single fault.

## Rules added

`CLAUDE.md` gains "Debugging authorization" and the plain-language
`Blocker:` requirement.
