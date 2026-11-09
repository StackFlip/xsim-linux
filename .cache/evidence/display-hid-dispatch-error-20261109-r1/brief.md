# Display: which branch of IOHIDEventSystemConnectionDispatchEvent returns 0xE00002BC (2026-11-09, offline)

Owner: display. Offline only: no container, no attach, no live run. Read
CLAUDE.md, docs/native-display-progress.md (Status and the r10 entry), and
`.cache/evidence/display-springboard-input-20261109-r10/report.md`. For HID
history, see docs/display-hid-progress.md.

## Measured (r10)
Original backboardd (f4e3c56c…) received real taps through Qt, Indigo and
original SimulatorHID, and hit-tested them to destination `(null).100
contextID C5B4EDC1`, where 100 is SpringBoard's Darwin PID. Then it logged
`IOHIDEventSystemConnectionDispatchEvent error:0xE00002BC -- Digitizer event
dropped`, four times per tap. No launch followed. The logs are under
`/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r10/`.

## Questions
1. In this runtime's original images, decompile
   `IOHIDEventSystemConnectionDispatchEvent` and what it calls to deliver an
   event to a client connection. The IOKit/IOHIDFamily HID event system
   code that runs inside backboardd is the place to look, together with
   backboardd/BackBoardHIDEventFoundation's
   caller that logs "Digitizer event dropped". Cite image SHA-256 and
   addresses. List every branch that yields 0xE00002BC: a dead or invalid
   client port, a failed mach_msg send (which return code), a send timeout,
   a queue that is full or not mapped (shared-memory event queue, IODataQueue
   or mach_vm), a missing entitlement or connection type, or a connection
   that is not yet activated.
2. Why is the destination's name `(null)`? Find where the connection gets
   its name or bundle ID (audit token → proc name, task_name_for_pid,
   proc_pidinfo or similar). Name the kernel call it depends on and what our
   provider returns for it, with file:line in the provider source
   `/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/source/darlingserver`.
3. From r10's retained logs (backboardd, SpringBoard, server warnings), which
   branch is most consistent? For instance: did SpringBoard ever create its
   HID event system client connection, and did backboardd log the
   registration?
4. Design the narrowest qualified live observer (rule 10) that records the
   failing branch's inputs and return in backboardd at the next tap. Give
   the function addresses and fields. Do not attach in this task.

Write your report to
`.cache/evidence/display-hid-dispatch-error-20261109-r1/report.md`. Any analysis
code goes in tools/ with a test; run focused tests only and commit with
`git commit --only`. Never modify Apple files and never push. Do not edit
docs/PORTING.md, docs/metrics or progress notes. Avoid broad recursive greps
over /mnt/DATA. End with your Model ID and Co-Authored-By trailer.
