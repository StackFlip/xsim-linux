## Status
Blocker: Original UI SETEXEC still requests unsupported Nano/default-role behavior; the earlier v26 WATCHPORTS EPERM remains unexplained.
Evidence: .cache/large/native-task-special-provider-v27c-diagnostic/snapshot.json
Next: Implement the requested daemon policy or refuse it before mutation; actual UI staging remains on hold.

## V27 wait correction and bounded repetition

**HOLD for actual UI staging.** The known ignored daemon policy needs a real
backend or truthful rejection before mutation. These completed component
results do not authorize policy-correct runtime use.

Diagnostic/provisional handoff `5886e9fb` retains production-identical tested candidate
`307c9939`. Genuine interrupted wait now returns -4. With an actual child held
before check-in, interruption does not let the parent complete; child arrival
then allows real WATCHPORTS bind/claim and exec/reexec with five watches.
Five finite original-libc exec repetitions pass, along with signal defaults,
failed-exec ownership, fork isolation, all18 and BANK111/111/0 on server3742.
The initial v26 EPERM remains unexplained. See the exact saved records in
`.cache/evidence/native-task-special-v27/verification.json` and the current
[native kernel handoff](../kernel-handoff.md).

This is an authority/lifetime result, not full daemon-interactive policy
support. Accepted apptype0x400 currently lacks tracked donor/receiver and
main-thread QoS effects required by local XNU
`osfmk/kern/task_policy.c:2086-2098,2223-2228`. Future role admission must reject
unknown inherited policy instead of treating zeroed fields as authoritative.
Nano/nonzero-role SETEXEC requests remain explicit ENOTSUP45 in v27.

## Historical v26 regression and source diagnosis

Candidate `aaf31e8f` preserves the accepted v24 server and adds the reviewed
ctl530/pthread/fork changes. Same-server all18, BANK111/111/0 and focused
WATCHPORTS signal, failed-exec ownership and fork controls pass. The first
exec-mode spawn returned EPERM before child success was established. A
subsequent debugger-observed repeat passed. Frozen review `87f04643` keeps
the original failure unresolved and identifies the old server's ignored
interrupted semaphore result. Actual signal interruption with no child arrival
returns false success0 in `native-task-special-v27/fork-wait-baseline.json`.
This does not prove that interruption caused the original EPERM.

The earlier fatal memory-entry stub is now a truthful unsupported error; that
separate correction is recorded in [memory-entry progress](memory-entry-progress.md).
The original watch lifetime and logd check-in evidence below remains valid.

## Original integration observed 2026-10-15

Bootstrap's frozen capture `bootstrap-watchports-v22d-checkin-capture-v1` has
SHA `558ec7f715ad3ae99a6a9043af085465138f6e8a5b5ad0948aa745a6f784c4ba`.
Its146 read-only files establish an actual original logd task with five
attached watch elements, unchanged libxpc Task4 acquisition result0/port1799,
original logd main, and paired `bootstrap_check_in2("com.apple.logd")` success
with port4871. This is the original-process integration result for this scoped
WATCHPORTS path. The minimal unload leaves no observed runtime or host-service
survivors and preserves bootstrap server39.

The same original process then traps in libsystem_trace because
`kern.bootsessionuuid` returns ENOENT. Its independent backend is documented in
[boot-session UUID progress](bootsessionuuid-progress.md). The capture also
records a separate long AF_UNIX pathname truncation and stale-node limitation.
Neither daemon readiness nor any of the four Simulator acceptance checks is
established by successful bootstrap check-in.

## Historical provisional handoff

`native-watchports-provider-v22d-provisional/snapshot.json` has SHA-256
`fe21424851375be7ed0a5a79cfbf7bad61c9ba9bca35397a2a0e21fde3138b4f`.
All 1,290 read-only payloads pass `tools/verify_snapshot.py`. The ten production
files are byte-identical to the tested v22c installation; the new snapshot adds
source reviews, probe sources/binaries, exact command records and validation.
That metadata handoff needed no new kernel prefix. The subsequent independent
original integration result is recorded above. Current auxiliary installation
has advanced to the separate UUID provider in the native kernel progress note.

Final admission controls reject adaptive apptype, unsupported spawn flags,
QoS clamp and mixed actions with45 before child creation. A live watched child
with five elements rejects another transaction's bind with EPERM. Every case
preserves parent Task4 and leaves zero pending transactions. The frozen
`validation/native-watchports-v22-runtime/verification.json` indexes all
component results and retained failed attempts.

## Component result 2026-10-15

The compiled backend implements the scoped `prioritize_launch=0` contract.
Server patch `native/patches/darlingserver-watchports.patch` ports actual watch
containers and IPC release hooks into the compiled duct-tape task code. The
appended RPC reserves storage and copies real parent send rights before fork.
It authenticates the parent task generation, actual registered child and main
thread, rejects sibling/replay/stale-generation claims, and reserves attachment
until successful exec check-in. Failed exec leaves an earlier live watch owner
unchanged. The child error pipe carries bind, claim and fd/exec failures.

The new raw-spawn patch retains genuine fork callbacks and fd actions. It also
implements requested signal-default reset, needed by the original flags
`0x400c`; see local XNU `bsd/kern/kern_exec.c:4523-4539`. Unsupported policies,
actions and attribute extensions remain errors. The existing SETEXEC Task4
route remains separate.

The diagnostic v22c snapshot is
`.cache/large/native-watchports-provider-v22c-candidate/snapshot.json`, SHA-256
`575e57c6e5e5793296f098d010e181c91c6604074846edcb0adcd718028e323b`.
Its 1,026 read-only payloads pass the shared verifier. Only the kernel-owned
auxiliary container changed. It runs explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-watchports-v22c-prefix`, overlay
`ios26-watchports-v22c-overlay`, server PID88/starttime529184. The ten production
files include unchanged host launchd `cedfb834`; exact hashes and original DMG
hash are in `installed-hashes-final.json` under the evidence directory above.
This is a component provider, with no integrated-runtime acceptance claim.

Eleven public platform7 controls pass: five ports, null/dead sentinels,
duplicate replacement, invalid-name error, exec transfer, fork isolation,
requested signal defaults with an unchanged parent, failed exec preserving an
old owner, replacement between live owners, port destruction, and queued
MOVE_RECEIVE. Independent bootstrap verification records the exact frozen
probe versions; every successful exec checks the original Apple libc UUID.
The authority fixture additionally proves sibling/replay rejection, stale
child and parent exec generations, rejection of preexisting children, real
bind failure through the error pipe, and retained-send release on pending
child death through an actual MACH_NOTIFY_NO_SENDERS message.

Three actual allocation failures return ENOMEM and release references: first
watch-set allocation, prepared watch-element allocation, and transaction-map
node allocation after port copyin. Debugger backtraces identify each production
allocation; no-senders notification and zero pending transactions check cleanup.
The executable-local error-pipe fixture injects EINTR on reads/writes and an
unexpected EFAULT read result around real fork/RPC/exit. Both return the actual
error, reap the failed child and leave no pending transaction. It uses a copied,
hash-checked preprocessed raw implementation; production files are unchanged.

All18 existing component regressions pass without restarting server88.
BANK retry adds111 created/111 released values and ends at219/219/0 live.
The first BANK attempt could not attach its counter debugger because the
allocation fixture already held ptrace; that failed instrumentation remains
recorded. The initial EFAULT fixture exited without a report when intentional
early pipe closure raced the child write. Its correction ignores SIGPIPE for
this fault experiment and passes with the child exiting127. Neither failure
is omitted from the evidence. Repository unittest discovery passes86 tests.

Build evidence is `.cache/evidence/native-watchports-v22-build/`; component
regressions are `native-watchports-v22-regression/summary.json`; final BANK
counters are `native-watchports-v22-bank-retry1/verification.json`. The two
source reviews in `bootstrap-watchports-seam-review-v1` and `v2` record the
pre-build identity, allocation and error-pipe corrections. Raw/RPC compiler
identity, exact generator/patch bytes, dependency hashes and final preprocessed
translation units are frozen with the candidate.

## Decision 2026-10-14: supported scope of the WATCHPORTS backend

Chief-of-staff decision after `docs/watchports-scope-review.md`; citations
re-verified in the user's XNU clone (tag `xnu-12377.1.9`):
`osfmk/ipc/ipc_port.c:110` declares `prioritize_launch` as a boot-arg
TUNABLE; `osfmk/ipc/ipc_port.c:1718-1724` uses a watchport as turnstile
inheritor only when it is true; `osfmk/kern/task.c:4886-4893` skips
non-watchable ports silently; `bsd/kern/kern_exec.c:2750-2808` holds the only
spawn failures (more than `TASK_MAX_WATCHPORT_COUNT` actions, invalid non-null
name, ENOMEM). XNU therefore ships a real mode in which watch ports are
accepted, retained with full lifetime, and have no scheduling effect. The
compatibility provider explicitly selects that mode.

The supported backend is that `prioritize_launch=0` contract:
- Resolve every supplied name in the authenticated parent's IPC space before
  fork; fail the whole spawn with XNU's errors; skip non-watchable ports as
  XNU does.
- Attach retained watch elements to the child task's main thread with XNU
  lifetime: exec transfers them, fork does not clone them, exit, port death,
  receive-right movement and replacement release them.
- Turnstile promotion follows the server's existing uniform no-op model
  (`duct-tape/src/thread.c:1161-1189`), which every other turnstile inheritor
  already uses. The provider manifest must state
  `scheduler_promotion: none (prioritize_launch=0 equivalent)`.
- The authentication and transaction rules in "Child transaction and failure
  path" stand unchanged.

Linux priority donation (nice/CAP_SYS_NICE experiments, "Existing code and
missing scheduler work", and the scheduler bullets of the gate list) is a
separate server-wide gate and no longer a prerequisite for this spawn path.
This is not a fake answer under CLAUDE.md rule 5: the operation has a real
backend with real lifetime, and its only unimplemented effect is one XNU
itself makes optional.

## Observed request and unchanged baseline

Original launchd requests xpcproxy_sim with flags 0x400c, 184 attribute bytes,
3128 file-action bytes and five type-3 watch actions. The 128-byte action block
has capacity eight and count five. The first paired wrapper return is -45.
Capture `1d7e0ec7` and the independent complete attribute decode `22617971`
are frozen and verified. All 74 captured entries have daemon-interactive
apptype 0x400, not adaptive 0x600. Port names are caller-space names; their
individual service identities have not been established.

Native v20d remains a component pass, not an accepted integrated provider.
Its nine-file snapshot remains immutable as history; the current auxiliary
installation is v22c above. The ten-file v21b
composition additionally contains the explicitly limited Darling host launchd
artifact. That owned caller omits an unavailable optional watch request; it
does not supply watch semantics for the unchanged Apple caller. Future frozen
provider packages must retain the host artifact and its build/capability
provenance. No Apple binary change or caller bypass is proposed here.

## Required supported contract

The initial target is ordinary spawn with only WATCHPORTS actions and the
observed interactive daemon policy. Adaptive importance assertions and mixed
unsupported action forms remain errors until separately implemented. The
existing SETEXEC SPECIAL/Task4 behavior remains a separate supported route.
The accepted scope uses real watch ownership with scheduling promotion disabled,
matching prioritize_launch=0. Adaptive assertions remain unsupported.

Resolve every supplied name in the authenticated parent's IPC space and retain
real send rights before forking. Validate the whole array before changing any
port linkage. Match pinned XNU handling of null, dead, duplicate, inactive and
non-watchable ports rather than inventing blanket success or rejection. Those
edge semantics remain an explicit source-review item before implementation.
Watch ownership belongs to the intended child task and its main thread. This
scoped mode adds no priority boost.

## Child transaction and failure path

Use a server transaction holding the parent's task generation and retained port
objects. A transaction identifier alone is insufficient authentication. Bind
it to the actual child identity reported by the parent after the real fork,
and cross-check the child's kernel-supplied SCM_CREDENTIALS process identity,
registered parent, main-thread identity and lifetime generation. Reject a
sibling, replay, mismatched parent or recycled PID. The child may reach check-in
before the parent's bind; defer attachment until both identities agree.

Do not reinterpret parent numeric port names in the child's fresh IPC space.
Do not temporarily change the parent's Task4. Do not use the existing void
libc child callback as a fallible attachment API. Add the narrow prepare/bind/
claim/abort seam to the owned raw spawn implementation, retaining its existing
fork, callback, fd-action and error-pipe behavior. Child attachment failure
must use that real error pipe and exit path so the parent receives the failure.
The precise reproducible source patch and RPC ABI must be reviewed before a
build; the mutable source tree is not an accepted build input.

The transaction owns temporary references until attachment or abort. Parent
failure, fork failure, child death before claim, failed fd actions and failed
exec must release them. A successfully attached watch set must transfer across
the real exec replacement before the old task/thread is released. Ordinary
fork must not clone watch ownership. Port destruction, receive-right movement,
replacement by another watch and task exit must use the IPC lock/refcount rules
without priority promotion. No lingering token may act
on a reused PID, TID or port name.

## Historical scheduler proposal, superseded by the 2026-10-14 decision

The accepted server source is
`.cache/large/native-late-checkin-v16-sources/darlingserver`. Its CMake build
includes IPC/turnstile code, but uses duct-tape task/thread implementations.
Full XNU task policy functions existing elsewhere in the tree are not evidence
that they run. `duct-tape/src/task.c` watch-element deallocation and boost
updates are stubs. `duct-tape/src/thread.c` promotion recomputation returns
false and promotion/unpromotion is a no-op. The current requested-QoS helpers
also return defaults. These must not remain behind a successful watch API.

Retain the compiled IPC turnstile graph and implement its actual task-watch
lifetime hooks. Audit donor base/scheduling priority initialization and updates;
zero or constant fields cannot represent observed sender priority. Recompute
from all surviving donors and the current baseline. Apply the supported mapped
priority to the actual guest Linux TID identified by the server's Thread object,
not the Linux worker executing that object's RPC fiber. Baseline changes during
a donation must be incorporated when the donation ends.

A proposed bounded mapping uses Linux SCHED_OTHER nice/weight donation. This is
an explicit compatibility subset, not exact XNU scheduling equivalence or the
separate HID fixed-policy request. Define a monotonic mapping for the supported
Darwin priority classes before enabling the API. The accepted workqueue mapping
collapses some higher classes and is insufficient by itself. The mapping must cover every donor admitted to the supported graph, including
future donors and priority changes after spawn. Unsupported spawn policy is an
error, but rejecting unknown future classes at spawn is impossible. Define
bounded mapping or donor-admission failure explicitly before enabling watches.

Capability preflight cannot prevent later scheduler errors. An exited target
requires identity-checked cleanup; a live target whose promotion fails must not
be reported as promoted. There is no spawn reply available after successful
spawn. The contract for failed donor admission or later priority updates must
therefore be designed and tested in the actual Mach blocking path. This remains
an open implementation prerequisite, including credential/limit changes and
TID reuse.

Read-only inspection of aux server18311 found actual Linux UID0,
CapEff/CapBnd a82c25fb without CAP_SYS_NICE, and RLIMIT_NICE 0/0. A proposed
feasibility experiment gives only owned test actors inherited NICE 20/20,
allowing promotion down to nice0. No realtime allowance is needed. No container
configuration has changed. First prove actual priority, same-UID target access,
maximum-donor ordering, restoration after baseline changes and denial below the
supported floor. Preserve old/new configuration if a container recreation is
necessary. The current provider/prefix remains immutable during that experiment.

## Historical scheduler gates, superseded by the 2026-10-14 decision

- Genuine object retention and authenticated single-use child attachment,
  including sibling/replay/recycled-identity negatives and all five watches.
- Parent Task4 and scheduling unchanged; no-donor child remains at baseline.
- Actual blocked Mach send creates a turnstile donation to the correct child
  main thread. Record queue state, donor priority and Linux TID priority, plus
  receiver progress under a lower-priority CPU competitor.
- Two priorities across multiple ports select the maximum. Removing one donor
  preserves the other; timeout, cancellation, queue drain and port death remove
  the corresponding donation and restore the current baseline.
- Real exec transfers watches; fork does not duplicate them. Failed spawn/exec,
  child exit, receive-right transfer and replacement release rights and boosts.
- Unsupported scheduler capability and unsupported action/policy combinations
  return real errors without a child or leaked transaction.
- Existing Task4 controls, callback/fd-action regressions, all18 and BANK remain
  green; independent original launchd spawn then establishes integration.

These historical scheduler gates do not define the scoped WATCHPORTS contract.

## Current implementation gates

- Resolve and retain all caller-space names before fork, with atomic validation
  and the pinned XNU count and invalid-name errors. Null and dead sentinels
  create no watch element; duplicate ports follow actual replacement lifetime.
- Bind a single-use transaction to the authenticated parent generation, actual
  child Process identity, child task generation and main thread. Test sibling,
  replay and stale identity rejection.
- Keep the parent Task4 and scheduler state unchanged. Record
  `scheduler_promotion: none (prioritize_launch=0 equivalent)` in the provider.
- Attach all watchable ports and preserve port-destroyed notification state.
  Real exec transfers ownership, ordinary fork does not copy it, and exit,
  receive-right movement, port death and replacement release references.
- Parent death, fork failure, attachment failure, failed fd actions and failed
  exec release pending state and use the existing error pipe where applicable.
- Review the exact source patch and RPC ABI before building. Pass existing Task4
  and spawn lifecycle controls, all18 component regressions, BANK and repository
  tests before independent unchanged launchd integration.

Linux priority donation remains a separate server-wide fidelity gate. The
historical scheduling proposal above does not add a requirement to this path.
