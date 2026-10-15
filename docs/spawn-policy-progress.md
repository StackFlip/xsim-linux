## Status
Blocker: Daemon application policy, authenticated exec metadata and actual role transitions lack a complete backend; current v27 remains on hold for actual UI staging.
Evidence: .cache/large/native-task-policy-source-v28b/snapshot.json
Next: Integrate only independently reviewed source slices while keeping policy admission disabled until scheduling and exec transaction requirements are implemented.

## Revised inheritance and publication slice

Review `404e29c3` identified whole-structure inheritance and permanent exec-copy
state in v28a. Revised v28b copies only XNU's selected inherited request fields.
Suppression, timer overrides, boost and the parent's effective policy are not
copied. Requested-field knowledge is restricted to the inherited categories;
effective-field knowledge is separate, and only the deterministic role field
is computed here. The unsupported adaptive-daemon fork transformation clears
application-type knowledge. It cannot authorize later policy admission.

A separate transient `exec_copy` flag is set before construction-time IPC
importance inheritance. `dtape_task_publish` clears it immediately before
completed check-in clears `_pendingReplacement` and releases the Process lock.
Immutable creation provenance remains EXEC. No scheduling effect or lease is
added. Local XNU `bsd/kern/kern_exec.c:5208` and `osfmk/kern/task.c:869-871`
define the corresponding transient flag clear.

Distinguishing local controls use the exact pinned XNU requested/effective
bitfield structures and verbatim production importance-inheritance function.
They verify inherited clamp/background values, reset suppression/boost/timer
fields, unknown effective ceiling, construction-time receiver inheritance,
fork receiver reset, publication-time false and retained immutable provenance.
IPC primitive storage is a test boundary; this is not live IPC acceptance.

## Source-only v28 first slice

No provider has been built, linked, installed or activated for this slice. No
original runtime, debugger or process-control command was run. The installed
v27 diagnostic and its HOLD remain unchanged.

`native/spawnattr.c` now rejects every explicit nonzero application type with
ENOTSUP45 before file/port-action reads, Mach references, WATCHPORTS reservation
or backend delegation. This includes the measured apptype0x400 request. The
prior positive WATCHPORTS evidence remains a result about authority/lifetime
mechanics; it is not proof of daemon policy. The retained WATCHPORTS branch is
dormant behind this refusal until the requested policy has a real backend.
Existing Nano/nonzero-role SETEXEC refusals remain.

Dormant `native/patches/darlingserver-task-policy-state-v28.patch` is deliberately
absent from `tools/prepare_native_server.py`'s patch list. It adds explicit
KERNEL, EXTERNAL, ROOT, FORK and EXEC creation reasons and a nonreused 64-bit
policy generation. Existing parentless process discovery uses EXTERNAL and
establishes no inherited policy. ROOT is rejected until a server launch record
can authenticate it. Fork resets requested/effective role to unspecified;
exec preserves tracked role. Transient exec-copy state is present before IPC
importance inheritance and is cleared at completed check-in publication, and credential exec reset uses the explicit reason.
Parent task construction holds the parent process read lock so a replacement
cannot change the source generation during inheritance.

The dormant getter implements TASK_CATEGORY_POLICY with the real MIG task
reference, locked requested role and explicit default0 behavior. Unknown actual
role returns KERN_NOT_SUPPORTED without output mutation; a requested default
can return0 independently of unknown actual role. Invalid task/count/pointers
are rejected and terminated tasks return KERN_TERMINATED. Only the initialized
one-word result is returned through CountInOut. The matching MIG deallocator
releases its retained task reference. Generic policy setters return unsupported
instead of false success. The internal effective-role consumer reads tracked
state; unknown role is the invalid sentinel-1, which cannot pass the compiled
mach_port TASK_GRAPHICS_SERVER check. This does not implement other internal
policy flavors.

The shared `native/xsim-task-policy.h` distinguishes known requested fields, known effective fields
and implemented scheduling effects. New tasks do not inherit scheduling or
importance capabilities merely by copying field values. A scheduling snapshot
requires both known application/scheduler state and implemented ceiling effects.
Thread-policy leases return KERN_NOT_SUPPORTED in this slice, preserving caller
outputs. Therefore the separate thread helper cannot publish supported policy
until real admission and enforcement are integrated.

The XNU reference is the user's read-only `xnu-12377.1.9` tree. Relevant lines:

- `osfmk/kern/task_policy.c:250-254` defines background I/O tier2 initialization.
- `:582-600` defines category default and requested-role readback.
- `:734-764` initializes inherited fork policy; `:2198-2205` preserves exec role.
- `:2086-2098` defines daemon-interactive donor/live-donor/receiver effects;
  `:2223-2228` selects LEGACY primordial QoS.
- Pinned Darling `duct-tape/xnu/osfmk/kern/ipc_tt.c:2480-2531` converts the
  authenticated policy port and retains the task released by the getter's
  MIG deallocator.

## Local validation and limits

The actual patched task.c and process.cpp compile locally with the pinned
build's definitions and complete XNU/generated headers. Source patch application
checks without mutation. The initial90-test suite passed in10.514 seconds; revised results are retained
in `unittest-revised.stderr` under the evidence directory. Added
controls compile the actual changed task functions and verify category defaults,
unknown/dead/error outputs, count/canary behavior, deallocation balance, fork
reset, exec preservation and generation exhaustion without reuse. A direct
spawn_ports control supplies invalid file/port action addresses and proves
apptype0x400 rejects before those reads or any Mach/RPC/backend call. These are
local unit results, not live task-port or scheduler acceptance.

One initial test extraction omitted unchanged patch-context declarations and
failed to compile. Including the actual post-patch context corrected the test;
that failure and the passing results remain in
`.cache/evidence/native-task-policy-v28/`. No production workaround was made.
Independent review `b5660d42728e3aee0bd1dcb83d3b2eb27c89cb7a06eafd9c36afc2a3479242ae`
closed both lifecycle findings without a new blocker in the reviewed delta.
The report is `.cache/large/native-task-policy-review-v28b/review.md`. Its GO
covers the source refusal and dormant state only; it does not authorize policy
admission or runtime use. The revised suite passed all 90 tests in 10.831 seconds.
Thread policy, daemon importance effects, fresh-root admission and exec metadata
remain separate.

## Concrete next integration seams

Pinned `src/darlingserver.cpp:693` obtains the real `launchdGlobalPID` from
CLONE_NEWPID. The child waits before loader exec at:724; the parent constructs
the server at:748 and releases the child at:751. A fresh-root record can be
created while that actual child is held, with its pidfd, PID/starttime and
ordinary scheduler observation, then consumed only by matching authenticated
check-in and revalidated identity. A client-supplied label, arbitrary parentless
process or historical zero field cannot substitute for this record. This path
is planned, not implemented by the dormant ROOT enum.

The next transaction slice must reserve a nonreusable operation token before
policy or Task4 effects, stage retained Task4 rights for the replacement task,
and pass the token explicitly through raw spawn/exec and checkout. Ordinary
exec needs its own admission and cannot consume another reservation, including
same-thread signal-handler reentry. Resolve the exact checkout outcome before
check-in publishes task generation, role or Nano metadata. Failed exec, stale
callbacks and death must release only their own transaction. No Nano getter
may interpret an unresolved EOF callback as an unflagged successful exec.
