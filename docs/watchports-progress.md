## Status
Blocker: Original launchd's ordinary spawn requests five importance-watch ports, while the backend lacks watch lifetime and effective turnstile promotion.
Evidence: .cache/large/bootstrap-v21b-original-watch-capture-v1/snapshot.json
Next: Kernel implements the prioritize_launch=0 WATCHPORTS contract (decision below) and hands bootstrap a frozen provisional provider for the original logd replay.

## Decision 2026-10-14: supported scope of the WATCHPORTS backend

Chief-of-staff decision after `docs/watchports-scope-review.md`; citations
re-verified in the user's XNU clone (tag `xnu-12377.1.9`):
`osfmk/ipc/ipc_port.c:110` declares `prioritize_launch` as a boot-arg
TUNABLE; `osfmk/ipc/ipc_port.c:1718-1724` uses a watchport as turnstile
inheritor only when it is true; `osfmk/kern/task.c:4886-4893` skips
non-watchable ports silently; `bsd/kern/kern_exec.c:2750-2808` holds the only
spawn failures (more than `TASK_MAX_WATCHPORT_COUNT` actions, invalid non-null
name, ENOMEM). XNU therefore ships a real mode in which watch ports are
accepted, retained with full lifetime, and have no scheduling effect; no
process can observe the difference.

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
Its nine installed files and aux prefix remain unchanged. The ten-file v21b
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
Supporting this request requires actual launch turnstile donation even though
the adaptive assertion branch is not selected.

Resolve every supplied name in the authenticated parent's IPC space and retain
real send rights before forking. Validate the whole array before changing any
port linkage. Match pinned XNU handling of null, dead, duplicate, inactive and
non-watchable ports rather than inventing blanket success or rejection. Those
edge semantics remain an explicit source-review item before implementation.
Watch ownership belongs to the intended child task and its main thread, not
the parent or a server worker. Incoming blocked senders determine promotion;
a watched port with no donor must not create an unconditional boost.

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
and recompute the old target's promotion. No lingering token or donor may act
on a reused PID, TID or port name.

## Existing code and missing scheduler work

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

## Gates before a provisional handoff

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

This is the implementation contract and outstanding work, not a support claim.
