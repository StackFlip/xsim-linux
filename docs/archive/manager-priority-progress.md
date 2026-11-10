## Status
Blocker: None current; the original launchd import stall recorded here is past, since original launchd_sim now spawns launchctl and lsd, and no measured run has failed in named IOHID workloop scheduling since.
Evidence: .cache/evidence/native-manager-priority-v17c/verification.json
Next: Reopen this note only when a measured original run fails in this component again; live blockers are in docs/metrics/current-blockers.md.

## Actual request and baseline

The unchanged original libdispatch registers a default-workqueue USER event
with QoS `0x02000000`. Its original worker tests TSD slot 4 bit 25 before
draining the manager queue. The frozen platform-7 priority fixture reproduces
that request and triggers the real USER event. On v16, its callback receives
QoS zero and sees TSD4 `0x8ff`; the fixture exits 6. Linux nice is 12.

The measured baseline is
`.cache/evidence/native-manager-priority-baseline-v16/verification.json`.
Original callback instructions and image identity are recorded in
`.cache/evidence/native-mach-send-observer-v16-complete2/callback-disassembly.json`.
The real libdispatch SHA-256 is
`c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459`.

## Default-workqueue correction

`native/workqueue.c` keeps the requested QoS beside registrations in the real
event64 engine. The backend must accept each change before its metadata is
published. A semaphore serializes registration changes with collection, so
an event and its QoS come from the same registration. Delete and one-shot
consumption remove the metadata. Zero-QoS enable, disable and trigger changes
preserve an existing request. Actual backend errors return to the caller.

The default event thread applies the process's actual supported Linux base
nice level before setup succeeds. When the queue has a registered manager
request, that thread sets the actual manager priority in TSD4 before entering
the registered callback. No workloop pointer is invented or substituted.
The anonymous workloop sentinel and the unsupported scheduling modes remain
separate contracts.

## Review found two additional lifecycle faults

The first v17 candidate passed the priority, original Mach-send, explicit
registration lifecycle, all18 component gates and BANK checks. Independent
display review found that setup published the queue before creating its
semaphore, and implicit descriptor close did not remove the QoS sidecar.
That candidate was withheld.

An eight-thread first-use diagnostic created all eight real pthreads, then
exited1 on the old candidate before completing setup. V17b publishes ready
only after semaphore creation and the actual worker startup handshake.
WORKQ acquires that publication before reading queue state. The same frozen
command exits0 on v17c with8589 prepublication EINVAL rejections,16 accepted
registrations and cleanup. This is a concurrent first-use regression, not a
proof of every possible schedule.

The new real pipe-close/reuse diagnostic exits19 on v17 with stale manager
QoS and TSD4 on reused fd4. V17b's table callback correction alone still fails.
Disassembly and actual provider bindings show why: `_sys_close_nocancel`
reaches the redirected `_kqueue_closed_fd` export, which still selected the
raw engine. V17c redirects that export to the serialized metadata-aware
handler as well. The actual close and both engine paths are preserved.
The same diagnostic now sees QoS0/TSD4=0 on reused fd4 and exits0.

The retained failing and corrected commands are under
`.cache/evidence/native-manager-priority-v17b/` and
`.cache/evidence/native-manager-priority-v17c/`. Original Apple files were not
changed. Only our adapter and Darling-provider binding changed.

## Focused v17c results

The frozen priority fixture exits 0 with delivered QoS `0x02000000`, serving
TSD4 `0x02000000`, and actual Linux nice 12. The new lifecycle fixture also
checks enable/disable retention, a real EBADF9 receipt, QoS modification,
delete/re-add clearing, and one-shot/re-add clearing. Both re-add controls
observe QoS and TSD4 zero after the manager registration is gone.

The unchanged original Mach-send source now registers, receives the real
send-dead notification with data 1, runs its cancellation callback, and exits
0. Original platform-7 PROC registration, EXEC and EXIT callbacks,
cancellation, actual child wait status 37, and child cleanup also pass.
The repository suite passes 83 tests.

Exact commands, outputs, elapsed times, original Apple hashes and the frozen
provider identity are in `.cache/evidence/native-manager-priority-v17c/`.
The owned installation is `xsim-native-aux`, prefix
`native-manager-priority-v17c-prefix`, overlay
`ios26-manager-priority-v17c-overlay`, and server PID 15399/starttime 3833517.
Server bytes retain v16 SHA
`8ee693075c1d97eed3c830a8815a57cddf699a5ffd971928d16f04cdd23eef82`.
The provisional provider snapshot SHA is
`5137eceaa30a91444139f3199348bf64009acdc993c8d95681dc9e9655c21f3f`.

These are component results. The effect on the original SFB fence and
bootstrap imports requires independent owner replay. Original launchd's
observed logging wait has not been identified as the import RPC. The IOHID
named-workloop scheduling/adoption failure is a separate remaining contract.
No Simulator screen or GUI acceptance follows from these checks.

## Accepted v17c and independent replay

All 18 component gates pass on server 15399/starttime 3833517 without a
restart. BANK lifetime passes with 111 created records, 111 released, and
zero live. Original PROC and Mach-send lifecycles, the frozen manager fixture,
real fd-close/reuse and concurrent setup checks pass. All 83 repository tests
pass. The full acceptance record is
`.cache/evidence/native-manager-priority-v17c/verification.json`.

The accepted snapshot is
`.cache/large/native-manager-priority-provider-v17c/snapshot.json`, SHA-256
`d82a072f5c0109ba2ec3cfdb6682c7c91d546680299b127cafe76e0193225f3d`.
Its 232 read-only files pass the shared verifier. Production bytes are
identical to provisional `5137ecea`; only acceptance metadata and evidence were
added. The final handoff requires no reinstall or new prefix for owners that
already installed that provisional set.

Display independently runs unchanged original SFB/IOSurface/CoreAnimation
and receives the actual nonzero reuse fence, normal CF cleanup, and all 256
original pixels with matching Qt payload and PNG hashes. Its server survives.
The IOSurface host ends as a SIGTERM zombie, so complete host reaping remains
unproved. Evidence is
`.cache/evidence/display-v17c-original-sfb-provenance/verification.json`.

Bootstrap's original launchd still leaves imports unfinished. Its measured
logging worker blocks sending 215 bytes from fd10 to fd7 in the same original
process. That receiver's registration and delivery require further diagnosis;
this result does not establish that manager priority caused the import stall.
Named IOHID priority/policy translation and adoption are separate unfinished
contracts. No GUI acceptance check passes as a result of this component work.
