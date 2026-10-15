## Status
Blocker: The retained admission module has no lifecycle callers or policy lease integration, so policy effects and ROOT admission remain disabled.
Evidence: .cache/large/native-policy-admission-source-v29-v2/snapshot.json
Next: Wire and review explicit lifecycle mutation and publication hooks while keeping policy effects and ROOT admission disabled.

## Identity sentinel review correction

Independent review `acaa6ecd` found that nonzero identity checks accepted the
pinned registry's `EternalIDInvalid` value. Revised capture rejects that sentinel
for both Process and Thread before retaining either dtape object. Current-state
validation also rejects an invalid retained identity; changed live identities
still fail exact comparison. Focused controls test each sentinel separately,
unchanged reference counts and no queued cleanup on capture refusal, plus
rejection after a valid binding. The original v1 snapshot remains preserved.
Independent delta review `41f58752` gives GO for this dormant source slice.
It confirms the sentinel correction and preserves every integration limit below.
This review does not approve lifecycle activation or runtime use.

## Dormant retained-operation slice

`native/patches/darlingserver-policy-admission-v29.patch` applies after the
reviewed task-state, thread-policy and thread-observer ABI patches. No builder
registers this patch. Subsequent offline composition `f5ef8648` rebuilds all
120 translation units and links the complete server with this dormant module;
see [composition notes](server-composition-progress.md). No installed/runtime
provider, public RPC, policy capability or ROOT consumer is established.

An internal observation owns an explicit target and nonreused cookie. `end`
releases logical admission while the target remains retained. `finish` releases
that ownership after the caller's final publication or rejection. A mutation
reserves the domain, cancels pending and post-end observations, and invalidates
their thread epochs before returning control for state changes. The state mutex
is released before target locks, Linux observation, invalidation and reference
release. An abandoned partial mutation retires its domain. Saturated cookie
allocation fails without changing the caller's output or current reservation.

The target adapter retains both C++ owners and the exact dtape task/thread.
Replacing a Process pointer therefore cannot free an object still needed by an
older operation. Only the future Process integration can construct this target.
It checks actual main-thread membership, eternal IDs, task generation and a
server-opened pidfd. The Process stores that separate lifetime reference only
for its existing real pidfd path; a client-provided lifetime pipe supplies no
policy authority. This binding does not establish requested QoS or effective
Linux scheduling.

Destruction queues both dtape releases in the existing kernel microthread
mechanism, retaining owners and the pidfd through the callback. Allocation
failure in that cleanup queue is fatal under the existing `kernelAsync` API;
this slice does not claim allocation-failure recovery. Future integration must
call capture and invalidation from a valid kernel context and must not hold
inner Process/Thread/task locks when reserving admission. Caller-owned handles
are not concurrently finished or destroyed by multiple callers.

## Validation

The complete new admission and target translation units, modified Process
translation unit and prerequisite thread-policy translation unit compile with
the pinned server definitions and headers. Exact commands, diagnostics and
preprocessed inputs are retained. The thread build retains its existing
MAXPRI macro-redefinition warning.

The local fixture compiles the actual admission and target source with
controlled dtape, lifetime-poll and cleanup dependencies and UBSan. It checks
busy/foreign/double operations, post-end retention, old-object retention across
replacement, stale completion against a newer operation, both sequential
publication/mutation orderings, cancellation inside the final identity check,
generation/identity/death refusal, abandoned mutation and cookie exhaustion.
The cleanup fixture verifies release occurs only in its modeled kernel context.
These deterministic controls do not execute a real server, pidfd, kernel
microthread or scheduler and do not establish concurrent runtime acceptance.
The repository suite passes 92 tests in 13.787 seconds.

The first fixture compile failed because glibc's write-only `poll` annotation
conflicted with inspecting mock arguments. The fixture now supplies a narrow
controlled declaration; the full production translation unit still compiles
against the real Linux header. No production behavior was changed for that
fixture issue.

## Integration still required

The domain has no installed Process member or lifecycle caller. A mutator must
supply all affected live threads, including threads with no current operation.
Every supported task, thread, generation and scheduling mutation must reserve
admission and invalidate the same thread epoch before changing state. The
helper's final publication must check that epoch under its own thread mutex;
a cancellation flag alone does not close the post-end publication interval.
The existing task-only lease API still returns unsupported and is not replaced
by this module. Fork read reservations, task/exec/death/new-thread hooks,
explicit-token checkout/check-in synchronization and authenticated fresh ROOT
publication remain separate work. The fresh-record mutex must remain outermost
as required by review `0660e56d`; no record callback is introduced here.

Read-only local XNU `osfmk/kern/thread.c:3379-3391` implements thread reference
retention, and `osfmk/kern/task.c:2102-2128` describes task deallocation ownership.
The pinned Darling retain/release API is
`duct-tape/include/darlingserver/duct-tape.h:85-98`; the reviewed admission
contract `968bf4a7` identifies replacement and kernel-context cleanup paths.
Policy inheritance and effects remain governed by the existing task/thread
source reviews, not by this Linux-side ownership module.

No original runtime, debugger, provider installation or process-control action
was performed. Apple files and the read-only XNU clone remain unchanged.
