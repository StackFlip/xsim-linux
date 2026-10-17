# Coordination 2026-10-17 (evening)

Chief-of-staff diagnosis and decisions. Owners read this before the dispatch
below. It supersedes the `Next:` lines in the three owner notes.

## Diagnosis

- The server-to-client out-of-line stall from 2026-10-16 is behind us: the
  accepted v41/v42 providers carry original launchd_sim, logd, runningboardd,
  backboardd and SpringBoard through spawn, and logd now survives its whole
  startup window (capture `ec5463ed`, bootstrap v42).
- The critical path is one uncaptured fault. Original backboardd (guest 200)
  exits with SIGSEGV about 6.8 seconds after logd advances, and no observer
  was attached to it. Nothing downstream (display services in the child
  domain, SpringBoard, a frame) can move until the faulting instruction and
  its original operation are named.
- Kernel's note is stale: its `Blocker:` still names logd's null fileport
  crash, which bootstrap measured as cleared. The remaining measured backend
  demand from the v41 capture is a file-backed private `mach_make_memory_entry`
  returning 46 (KERN_INVALID_ARGUMENT): logd tolerates it, and backboardd
  exited through the firehose reconnect make-entry on v41. It is the best
  candidate cause for backboardd's v42 SIGSEGV, but that is a guess until
  bootstrap's capture lands.
- Display's HID close fault is diagnosed (notification-port field never
  assigned; no NULL guard in `IONotificationPortSetDispatchQueue`). Display
  has nothing on the critical path except getting its frozen host bridge
  into bootstrap's child domain; today no display host is installed there.

## Decisions

1. Bootstrap captures backboardd's SIGSEGV first. Same accepted v42 prefix,
   same provider bytes, observer re-targeted from logd to backboardd. One
   replay, one evidence snapshot, one plain-words `Blocker:` line naming the
   library, symbol+offset, faulting instruction, registers and the Mach or
   syscall operation in flight.
2. Kernel corrects its stale Status to the accepted v42 result, then takes
   the measured make-entry 46 demand: the narrowest backend that lets a
   file-backed private mapping produce a named entry, gated by all 18
   component gates, BANK and the exact OOL control, frozen as a snapshot. If
   bootstrap's capture names a different operation before kernel freezes,
   kernel switches to that operation.
3. Display packages the frozen host bridge (SFB, IOSurface, HID, Qt bridge)
   as an installable snapshot for another owner's child domain, and proves
   the install procedure with a measured run on its own container: fresh
   prefix from the snapshot only, verifier with `--qt-input --xvfb`, same
   pixel and HID results as v41.

## Dispatch

- bootstrap (`xsim-bootstrap`): decision 1.
- kernel (`xsim-native`): decision 2.
- display (`xsim-display`): decision 3.

Each dispatch ends with a measured run on the owner's live container, a
Status block update, and one commit on `main` with full model attribution.

## Schedule

The 18:00 daily review task exists but is disabled; the chief of staff ran
this evening's review by hand. Re-enable it when the user wants unattended
daily dispatches.

## Model policy

For this long-running session every owner subagent runs on Codex
gpt-6.1-sol, no rotation. If Codex rejects routine work with its
cybersecurity filter, that one task is re-dispatched unchanged on Claude
Fable 5.1, and the next dispatch returns to Codex. GLM 5.3 on OpenCode is
the fallback only when Codex is filtered and Fable has no usage left.
Between sessions the user prefers alternating Codex and Claude rounds.
