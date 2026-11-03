# Sandbox queries for tasks without an installed profile

The compatibility server owns a limited Sandbox policy backend. It answers
whether its own unconfined task has a Sandbox restriction on the measured
`mach-lookup` and filter-free `mach-task-name` operations. It does not install
or evaluate profiles. A successful
query does not perform a Mach service lookup or establish that a service exists.

The original SpringBoard observation motivating this backend is recorded in
`.cache/evidence/bootstrap-rbs-sandbox-check-v53-20261020-r1/`. Its own
`sandbox_check` request for `com.apple.runningboard` reaches syscall 381,
which previously has no table entry and returns Darwin error 78. RunningBoard
then closes that connection. This original-process result is separate from
the new component controls in `.cache/evidence/native-sandbox-v54-r1/`.

The server records one of two actual states. `UNKNOWN` is the default for every
imported process. `NONE` means that this server created the task without an
installed Sandbox profile or accepted an explicit delegation from such a
parent through the actual fork wrapper. A missing parent, a process name,
namespace PID 1 or a current `/proc` parent relationship never establishes
`NONE` by itself.

The initial authority is the child that darlingserver itself creates for
launchd. Before releasing that child from its private startup socket, the server
retains its pidfd and process start time. The matching Process consumes that
seed once. The kernel Process and later parentless imports do not consume it.

Each actual fork can carry delegated state through this protocol:

1. The authenticated `NONE` parent obtains a random, single-use cookie bound
   to its Process lifetime and exec generation. An `UNKNOWN` parent receives
   no cookie and can still fork normally.
2. The client keeps the cookie on the stack across the original raw fork.
   The raw child checks in as `UNKNOWN`. The parent binds the cookie to the
   actual returned child PID, its registered Process and its current generation.
   Registration must follow preparation, and the current real parent must
   still match. Registration order is not a claim about Linux birth time.
3. A private inherited socket carries the binding result. The matching child
   claims its inherited cookie before the wrapper returns and becomes `NONE`.
   This is explicit creation authority delegated by the unconfined parent,
   not an independent observation of biological ancestry.

The VM fork lock protects socket registration, the raw fork and descriptor
cleanup. The child closes unrelated concurrent gate descriptors immediately.
RPCs and waits occur outside that lock. The existing libc fork-wait semaphore
retains its original consumer. Refusal, EOF, timeout or allocation failure
leaves the child `UNKNOWN` and preserves the original fork result.

Cookies expire after five seconds. Binding remains one-shot after a bound
child dies. New preparations prune expired cookies and dead bound children.
Parent exec and death retire its outstanding cookies. An actual exec preserves
the Process's confinement state because all profile installation operations
remain unsupported; it cannot create a profile or promote `UNKNOWN`.

Only original `Sandbox` call 2 is supported, with the exact signed self Darwin
PID and either a null operation, filter 0 and flags 0, or `mach-lookup`, internal
filter 6 and flags 1, or `mach-task-name`, internal filter 0, no argument and
flags 1. Policy, operation and service strings are bounded. The
server copies the request into owned memory and holds the Process generation
lock through validation and scalar copyout. The first implementation requires
an aligned eight-byte result address. Supported `NONE` queries write zero and
return success. `UNKNOWN`, cross-process and unaligned-output requests return
unsupported error 45. An inaccessible aligned output returns error 14.
Unsupported policies, calls, operations and flags retain error 78. No error
path deliberately writes a policy result.

The read-only XNU reference declares syscall 381 at
`bsd/kern/syscalls.master:563`. Its generic dispatcher calls the registered
policy hook at `security/mac_base.c:1564-1617`; absent policy registration
returns `ENOPOLICY`. `security/mac_policy.h:1864-1895` assigns argument copying
and access checks to the policy. Those generic semantics alone do not grant
access. The bounded `NONE` result instead follows from this backend's actual
task state. Original Apple `sandbox.7` describes profile restrictions and
inheritance, and primary WebKit and launchd callsites distinguish Sandbox
permission from actual service lookup. Exact references and the independent
assessment are preserved with the component evidence.

Returning zero for an actual `NONE` task is an inference from those documented
restriction semantics and primary API consumers. It is not a success response
derived from XNU's missing-policy error.

## Audit-token operations and the bounded file-read extension (v84)

The v83 backend additionally resolves audit subjects against the registered
task's actual audit PID and pidversion, holding its generation lock through
copyout. Missing, dead, replaced and stale subjects return78; a resolved UNKNOWN
subject or UNKNOWN requester returns45. Null-operation queries accept internal
flags0 or1. Existing user-preference-write requires filter0x1c/flags0x11;
file-write-data requires filter1/flags0x12. Their nonempty path bound is4095
bytes plus the terminating NUL. These v83 operations retain their registered
NONE subject behavior, including resolved foreign subjects; they are separate
from the new self-only read contract.

The v84 extension supports only `file-read-data` through Sandbox request2,
operation0 of the sandbox RPC, with an **audit-token self subject**, internal
filter1 and internal flags3 (`NO_REPORT|CANONICAL`). The original public call
is sandbox_check_by_audit_token(token,"file-read-data",0x60000001,path).
The wire control word is exactly0x40000003. The first five64-bit fields are
result address, PID, operation pointer, filter and path pointer at offsets
0,8,16,24,32. Control at40 is32bits, reserved word at44 must be zero, and
pidversion at48 is32bits. The original allocation is56bytes; the backend
reads48bytes and then the four-byte pidversion, never the final padding word.
The operation string is bounded to31bytes plus NUL; the path must contain
1–4095bytes followed by NUL within the4096-byte read bound. Empty/overlong paths,
other filters/flags, PID-form read queries and unsupported operations return78.
An inaccessible path pointer returns14. No canonicalization or filesystem
access is performed by this policy preflight; callers still perform real file
operations and receive their actual errors.

Both caller and resolved subject must have recorded NONE state, and the read
subject must be the calling Process. A resolved foreign token returns45;
UNKNOWN returns45; an unresolved/stale token retains78. Only a validated query
with an aligned accessible eight-byte output writes zero and succeeds.
Unaligned output returns45, inaccessible aligned output14. Error paths leave
the output untouched. Profile installation remains78 and cannot change state.

In bootstrap's retained six-job run, lsd Linux5793/Darwin83/version93 is NONE:
launchd_sim's cookie preparation/binding is followed by that child's successful
claim (Sandbox RPC0/value1 at1793614922.811162), then exec preserves state.
A later lsd Sandbox query also returns0/value1 at1793615079.007780. These
results are from the retained server log and authenticated original lifetime,
not a conclusion from current parentage. Source also places UNKNOWN's45 gate
before operation dispatch, consistent with the measured file-read-data78.
Exact log offsets, source pins and qualification are recorded in
`.cache/evidence/native-sandbox-file-read-20261102-r3/report.md`.

Measured platform-7 controls exercise actual self queries, public fork and
exec, both ordinary and role/apptype public `posix_spawn` children, concurrent
forks, authenticated delegation, UNKNOWN tasks and truthful failures. The
exec stale-cookie rejection overlaps the five-second expiry; the orphan's
cookie was never bound. Those results establish rejection and no accidental
promotion, while the reviewed lifecycle code establishes retirement rules.

The regression report preserves fifteen default-bound passes and three
default-bound timeouts. Those three gates subsequently exit normally with all
required markers under explicit wider bounds. Functional regression coverage
passes; default timing does not. The final repository suite passes 214 tests
without skips. No original SpringBoard advancement or Simulator acceptance
follows from these component results.

## Task-name preflight and real target authorization

Original RunningBoard's process-wide cached Sandbox preflight uses its own PID,
`mach-task-name` and public flags `0x40000000`, with no target argument. The
original manager receives error78 and later skips SpringBoard's task-name
lookup. This observation is preserved in
`.cache/evidence/bootstrap-lifecycle-v60-r1/actual-sandbox-once-chain.json`;
the once call precedes the selected lifecycle scopes. It does not itself
request a target task right.

The auxiliary public API control records the unmodified Apple Sandbox library
marshalling that call as Sandbox request2, signed self PID, internal filter0,
argument0 and flags1. A fixture-only transparent interposer records the header
and forwards the original provider's result unchanged. The existing provider
returns public -1/errno78; the new provider returns0/errno0 for an actual NONE
task. UNKNOWN, foreign subject and unsupported request shapes remain refused.
The interposer runs only with our probe; no original manager is attached or
changed.

Actual task-name acquisition remains separate. The existing backend already
creates a real name send right, but previously omitted the UID condition. The
new task-name path additionally requires live caller and target credential
snapshots and self, caller effective UID0, or equality of both effective and
real UIDs. The real task lookup, name-right conversion, copyout and release
remain necessary. The task-for-pid path is unchanged. No entitlement exception
is granted. The current bounded public controls pass `mach_task_self_` as the
receiving task; nonself receiving-task behavior is outside this qualification.

Read-only XNU `bsd/kern/kern_proc.c:5889-5895` defines the nonzombie and
self/root/effective-plus-real-UID conditions and its optional name-safe
entitlement. There is no group-membership condition on this path.
`:5896-5910` holds the actual target task and calls the MAC policy with
TASK_FLAVOR_NAME. `:5911-5920` creates the real name right and copies it into
the caller's IPC space. The generic MAC hook supplies no permission by itself.
This compatibility policy's supported no-profile state and lack of entitlement
exception remain the explicit bounds. The checkout revision and full contract
are in `.cache/evidence/native-task-name-policy-v61-r1/contract.md`.

The measured component evidence is
`.cache/evidence/native-task-name-policy-v61-candidate-run-r7/public-header.json`.
Its actual uid0 parent, uid1001 target and callers reached through public
credential transitions exercise root and matching-UID grants, different-UID
and independently mismatched-real/effective-UID refusals. Successful rights
return the actual target audit PID/version through public task_info and are
deallocated. Missing/dead targets and an invalid receiving port fail.
These are component results. Receiving-owner replay is still required before
claiming original RunningBoard or SpringBoard progress.

## POSIX shared-memory self preflight (v89)

FrontBoard x86_64 `+[FBWorkspaceConnectionsStateStore hasSandboxAccessForIdentifier:]`
at0x6a366 calls `sandbox_check(getpid(),operation, SANDBOX_CHECK_NO_REPORT|0x11,name)`
at0x6a634. Its constant array at0xee1d0 contains `ipc-posix-shm-read-data`,
`ipc-posix-shm-write-unlink`, `ipc-posix-shm-write-create`. V89 supports only
read-data and write-create. Write-unlink and write-data remain78. Public filter
0x11 maps through original libsystem_sandbox's table0x10f0 to0xfa8, which writes
internal filter5. NO_REPORT sets internal flags1. FrontBoard builds names
`/FBW%d:%@` (constant0xde6b8) with buffer numbers1/2 and1–25-character identifiers.

These operations accept **PID self only**, Sandbox call2/RPC operation0,
internal filter5/control1. The header copy is exactly48bytes: eight-byte result,
signed self PID, operation pointer, filter and name pointer at0/8/16/24/32;
control at40 and reserved32bits at44. PID form never reads pidversion at48.
Operation strings remain bounded to31bytes plus NUL; names must contain1–31
bytes plus NUL within32bytes, matching XNU's PSHMNAMLEN+1 name-copy bound
(`bsd/kern/posix_shm.c:315-326`, `bsd/sys/posix_shm.h:53`). No prefix-based policy rule or object existence
is inferred from the fixture names. The backend answers only whether an actual
NONE task has a Sandbox restriction; real shm operations remain separate.

UNKNOWN and foreign subjects return45; a resolved foreign audit token returns45,
while audit-self form is unsupported78. Other filters/flags, empty/overlong names,
unsupported operations and nonzero reserved words return78. Unreadable names
return14. Unaligned output returns45; inaccessible aligned output14. Only a
validated NONE query writes an aligned eight-byte zero and reports success.
Errors preserve the output. State, delegation, audit validation, profile refusal
and earlier file/Mach queries are unchanged. Evidence and decompile:
`.cache/evidence/native-sandbox-posix-shm-20261103-r8/report.md`.
