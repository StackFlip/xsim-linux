## Status
Blocker: The reviewed thread-policy helper is dormant because authenticated task leases, scheduling capability and complete lifecycle/policy/scheduler epoch invalidation are absent.
Evidence: `.cache/large/bootstrap-thread-policy-v28-source-candidate-v2/snapshot.json`
Next: Define and independently review the real admission and invalidation contract before linking or activating this helper.

## Reviewed source helper

Frozen candidate `7cb67536` contains 40 verified read-only files. Independent
rereview `81a04df1` approves only this dormant source component. No provider,
container, prefix, original Apple image or shared builder changed. The live
v27 diagnostic remains on HOLD for actual UI staging.

The main patch modifies pinned `thread.c`, its internal header, a new policy
header and a separate Linux observer. The second patch adds only the observer's
friend declarations to the C++ Thread/Process headers. Kernel's task-state
slice `b9bffbb` supplies the declared interfaces but grants no scheduling
capability; its lease operations return KERN_NOT_SUPPORTED.

The bounded helper admits only an authenticated main thread with actual Linux
PID equal to TID, SCHED_OTHER, priority 0 and unchanged inherited nice. It checks
the exact server context, task generation, registry identities, lifetime
descriptor and repeated proc start times/scheduler readback. Namespace initproc
is excluded from actual LEGACY preparation. Requested/effective main QoS is
LEGACY; the distinct task ceiling is USER_INITIATED. No scheduler setter or
artificial priority boost is introduced.

Public policy get/set revalidate supported actual state; unsupported classes,
relative priorities and scheduling flavors reject. The internal IPC getter
uses only an atomic cache, with no Linux lookup, lease or sleepable lock.
Static defaults remain available independently of actual policy admission.

## Four review corrections

Initial candidate `4c639b64` was rejected by review `2319b93c`. Corrected v2:

- Returns exactly two initialized words on getter success; capacity-16 canary
  controls verify the reply boundary and unchanged output/count on errors.
- Returns static UNSPECIFIED defaults for live unknown/initproc/unsupported
  policy without a lease or observer call; inactive threads return error 37.
- Clears known-invalid cached QoS on actual-state mismatch. Later failures
  invalidate only their saved epoch, preserving a newer successful attempt.
- Reserves a unique, nonreused epoch without changing policy fields, then
  publishes only after successful lease release and an exact epoch match.
  Failed attempts have no tentative policy fields to restore. Deterministic
  controls execute B inside A's lease release for all four outcome pairs,
  plus invalidation/reprepare, old-read failure and epoch exhaustion.

Both complete modified translation units compile locally against pinned server
headers and the corrected task headers. Isolated dependency fixtures pass,
including actual read-only Linux scheduler queries by the test process.
All 90 repository tests pass in 10.248 seconds. These fixtures substitute task
leases/server identity classes; they do not prove real server authentication,
Mach reply/reference behavior or concurrent lifecycle safety.

## Activation remains blocked

A real lease must retain task/thread identity, bind the exact operation, reject
busy/reentry, and exclude partial policy/exec mutations during observation.
Every task generation, lifecycle, policy and scheduler mutation must invalidate
the same thread epoch before changing state, serialized with the publication
mutex and admission mechanism. This includes the interval between lease
release and publication. A generation change without that hook permits stale
publication; merely invalidating and later mutating outside admission is
insufficient. Test this interval with replacement/death, capability removal
and scheduling changes before enabling any capability.

Authenticated fresh-root authority, future-thread policy, a generally enforced
task ceiling, dynamic importance/promotion, IO/timer QoS, complete provider
linking and original UI execution remain unimplemented or unverified. Stored
fields do not supply those effects. No Simulator, GUI or application-input
acceptance follows from this source result.

Primary semantics use the read-only XNU `xnu-12377.1.9` clone:
`osfmk/kern/task_policy.c:2223-2238` distinguishes daemon LEGACY and initproc;
`:885-888` defines the ceiling; `osfmk/kern/thread_policy.c:1296-1300` and
`:1544-1562` define dead/default behavior; `:3329-3341` permits the internal
requested-QoS getter in spinlock context.
