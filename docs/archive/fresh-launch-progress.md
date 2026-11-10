## Status
Blocker: The reviewed fresh-launch component is dormant because no trusted provider-chain manifest, pre-registry consumer or atomic ROOT publication and lifecycle integration exists.
Evidence: `.cache/large/bootstrap-fresh-launch-source-v29-v1/snapshot.json`
Next: Integrate raw message validation and retained identity publication under the reviewed lock order while keeping ROOT policy and scheduling capabilities disabled.

## Reviewed dormant source gate

Frozen source `f4a18ce6` contains 37 verified read-only payloads. Independent
review `0660e56d` approves this source component only. The three owned files
are the fresh-launch patch, production-function fixture and source verifier.
No shared builder, provider, container, prefix or original Apple file changed.

The patch modifies only darlingserver startup, Server storage and a new
launch-record/validator module. The CLOEXEC sequence-packet gate checks exact
H/G bytes, retries EINTR, rejects EOF/short/error results and suppresses SIGPIPE.
A child held after setup waits while the parent captures identity and creates
Server storage. Successful release precedes the server event loop. Failure
closes the endpoint and retires pending state; no unrelated Server constructor
cleanup or ability to retract an already-sent G is claimed.

The record owns a genuine server-opened pidfd, prefix and artifact descriptors.
It privately copies exact expected loader/vchroot/dyld/init bytes and checks
content, path identity, process starttime, namespace, sole actual main thread,
credentials and repeated Linux observations. The default trusted-chain factory
returns nothing. Paths, DSERVER_INIT, client labels and a ROOT enum supply no
authority. Actual configured provider bytes and trusted host ELF dependencies
remain integration prerequisites.

The raw-envelope validator checks complete body/control bounds and truncation,
architecture, initial check-in fields, exactly one SCM_CREDENTIALS and no
received rights. The pidfd-capable pinned loader sends lifetime descriptor -1.
Kernel credentials identify a process, not its sending thread. The sender
argument additionally depends on the known synchronous single-thread loader
phase. In pinned mldr, loader.c:62-68 calls setup_space before Mach-O mapping
or entry; mldr.c:884-887 checks in before argument compaction or user entry.
Only this loader stage is executing. Pinning vchroot, dyld and init files does
not prove those later stages ran.

A noncopyable Claim retains its record. Revalidation and a nonthrowing publisher
consume it once; failure or abandoned Claim retires it. No actual Process,
Thread or dtape object belongs to this component yet. A nonzero Binding and
the early registry_empty boolean cannot establish their provenance.

Controlled production-function tests under UBSan pass. All three changed C++
translation units compile against pinned server headers. The 91 repository
tests pass in 10.405 seconds. The initial generated-header unused-function
warning and subsequent narrowly configured compile are preserved. Host
observations and gate I/O are substitutes in the fixture; Linux proc parsing,
actual startup and real registry/Mach ownership remain untested. Subsequent
offline composition `f5ef8648` rebuilds all 120 translation units and links the
complete server with this dormant component; see
[composition notes](server-composition-progress.md). No server execution,
installation, trusted manifest or ROOT consumer is established.

## Required integration constraints

The record mutex must be outermost relative to publication's registry,
Process, Thread and task locks. No inner-lock path may call begin/state/retire/
commit or destroy the last pending Claim. Allocate and construct privately
before the publisher; its locked callback must reject all collisions, including
EXTERNAL, and atomically publish prepared state without reentry or partial
visibility. Retain exact C++ and dtape objects through the operation lifetime.

Lifecycle retirement and death must serialize against publication before
acquiring those inner locks. A pidfd retains identity but cannot prevent exit.
Processed death must defeat late publication; death after successful publication
must remove that same identity. If current lifecycle lock ordering cannot obey
this rule, redesign commit into explicit reservation and serialized publication.
Dropping the current mutex around its callback is insufficient.

Kernel integration must preserve received lengths/flags and validate before
Message's unchecked credential copy and Call's registry creation. Existing
message ownership must close rejected received rights. Add actual constructor,
allocation and registry unwind, collision and identity/generation controls.
Test teardown/commit in both orders, cancellation during verification, retained
Claim after Server ownership removal, and publisher failure with no visible
entries. Actual child-gate startup and cleanup need separate authorization and
runtime evidence.

ROOT creation provenance implements no initproc QoS, daemon importance, task
ceiling or Linux scheduling effect. Local read-only XNU
`osfmk/kern/task_policy.c:2236-2246` applies initproc's USER_INITIATED exception
and clamp. The LEGACY helper's ns1 refusal and truthful nonzero-apptype refusal
remain. No ROOT activation, original UI, Simulator frame or application-input
acceptance follows from this source gate.
