## Status
Blocker: Original backboardd's SimulatorHID fatal exit has no captured sigexc_handler path, and the accepted provider still uses group redelivery until the current signal-only delta is adopted.
Evidence: .cache/evidence/native-signal-isolation-20261024-r1/report.md
Next: Keep restored accepted aux idle and hand off the qualified current signal-only delta for separate adoption without claiming original HID or unload passage.

## Current installed defect reproduced and narrow candidate measured, 2026-10-24

Fresh aux entry authenticates current accepted client `87ed8754`, both facade
bindings, installed8/overlay bytes and original inodes, selected wl75b metadata
and mounts. There are three persistent live processes and 69 old zombies,
including the inherited UNKNOWN GDB tuple. No inherited zombie is reaped.
The actual default-fatal instructions still call Linux kill with PID zero;
the handler entry is not redirected. Live map_files hashes authenticate the
current client/facade and original Apple libc/dyld_sim, and 36 live branch bytes
match. The old source proof alone is not used to establish this current defect.

An authored Darwin child self-delivers default SIGTERM inside a shared Linux
session/group containing only its authored parent, sibling and itself. A full
proc census authenticates each birth tuple and the outside supervisor before
the action. The child terminates with actual parent waitpid raw status 15.
Independent parent and sibling collateral SIGTERM counts are 1 and 1. A direct
per-task Linux control has raw status 15 and counts 0 and 0. Darwin logical PID
and raw Linux TGID/TID are recorded independently, even where their numbers
agree. No host/user/unknown process belongs to the actual container test group.

The new `--with-signal-redelivery --signal-current-library` build route accepts
only the authenticated current client. It compiles the existing reviewed v2
handler and checks its original helper/data bindings. A small separate
`libxsim_signal` dependency, one bound pointer and one checked entry jump
retain the existing facade, server, loader, companions, syscall tables and
prior provider bindings. No stale v27 provider is installed. The earlier v27
capsule described below remains offline and uninstalled.

Frozen current candidate `provider2/snapshot.json`, SHA `857315fb`, produces
client `535629b2`, host helper `a659a4e8` and simulator helper `0e07ecd9`.
Its actual default SIGTERM child terminates with raw wait status 15 and
collateral counts 0 and 0. Its stop control records only the child stopped,
with parent and sibling sleeping; the outside supervisor continues it and
the child exits 0. The accepted stop control had stopped all three fixtures.
Both providers pass actual Darwin fork/wait with child exit 37, raw status
9472, and main exit 0. All eight successful control groups end empty.
The existing SYNC_IPC request/reply regression exits 0 on candidate and restored
accepted bytes. These are component results, not an original HID, original
unload, ledger or GUI clear.

The final 49-payload read-only release is
`.cache/evidence/native-signal-isolation-20261024-r1/qualified-provider/`,
snapshot SHA `c781ba27`. Its HANDOFF.md pins the full accepted `87ed8754`
client/server/adapter composition, host platform1 versus Simulator platform7
helper ABI, and required regular Simulator-helper packaging. Bootstrap's
`d3e03571` composition has client
`98906c79be0171ba5c5f10ed5462ec9083edc0c75898cd311e0d5fb364cc1d69`.
It is not a compatible drop-in target for auxiliary candidate `535629b2`.
A separately rebuilt and qualified bootstrap-base variant is required; no
such adaptation, other-owner install or new run is performed here.


Preserved failures include shellspawn changing session, a missing loader,
checkin refusal before namespace join, a map-suffix mismatch and the first
candidate's dyld bind/weak-stream overlap. The source correction expands the
bind stream in place and relocates later linkedit offsets. Its ordered-range
regression and actual startup pass. The next Simulator setup uses an absolute
helper link that vchroot cannot resolve; before readiness or test delivery,
the outside supervisor reaps all three fixtures with raw status 134. The
pre-main abort sender/path is not inferred. Copying the identical frozen
simulator helper into the overlay corrects packaging without changing provider
bytes. Successful controls use that regular payload. Missing-helper startup
isolation is outside their passing contract.

Same-path real option-off builds have identical complete manifests/artifact
hashes before and after the edits. Five focused tests pass, including actual
Linux containment/counters/waits/reaping, binding relocation and the reviewed
failure paths. The sole coordinated integrated suite passes 623 tests with zero skips and
zero source drift across 792 archived source files, exit 0 in 268.276559 seconds.
All 292 guarded Docker fixture calls execute only in aux, with normal /tmp,
pinned host GDB and fresh writable roots. Both source manifests stay exact.
Complete streams, source archive, protected effective environment and command
audit are in runs/integrated-suite.json. No competing broad suite runs.

Authenticated server shutdowns and authored subreapers remove every new live
server/helper. Accepted bytes restore in their original inode and the added
host helper is removed. Twelve saved restorable metadata records, accepted
overlay inodes, selected wl75b entries/config and mounts match before the suite.
The old marker is set aside and returned by rename; this round has no pre-move
marker-inode receipt, so exact entry-marker inode equality is unproved. The
prior shutdown's inode loss and nonrestorable ctime remain explicit. The
pre-suite passive census retains all 69 old zombie tuples, adds zero, and has
only the three persistent live processes. The post-suite passive census also retains exactly three live processes and
69 zombies, delta zero; every old tuple remains and no server, bridge, tracer
or round helper survives. The final post-commit receipt follows in the same
evidence directory. No Apple file, PORTING row or metric changes.

## Earlier source proof and causal limit

Display's frozen contract `6c4f4428` matches the original pinned Darling source
and installed client instructions. Both the default-fatal branch and the
SIGTSTP/SIGSTOP branch in `sigexc.c` use Linux `kill(0, signal)`. That operation
targets the process group. The earlier HID and observer processes shared a
group and both later had terminal SIGSEGV status, but no recorded instruction
pointer proves this branch executed in that run. The cause of the original
HID fault remains unknown.

The user's read-only XNU `xnu-12377.1.9` reference distinguishes individual
process and group delivery in `bsd/kern/kern_sig.c:1389-1419`. Default signal
handling uses the current process and thread at `:3061-3092`; trap delivery is
thread/task scoped at `:1781-1801`.

## Dormant source correction

`native/patches/darling-sigexc-default-redelivery.patch` applies to the exact
Darling XNU revision `fa29287aa2f0115271e091f1031f53c9e024005d`, source SHA
`c35005cefca7143bd9079420952f01ad16391c9a684bff2070114dca29fec07c`.
It is not registered with a builder or installed in a provider.

Both branches obtain actual Linux TGID and TID through raw getpid/gettid,
reject nonpositive or out-of-range identities, and use tgkill with those
positive identities. A thread-directed SIGSTOP still stops that process; it
does not select other members of its process group. The stop branch preserves
the intercepted disposition. The ordinary default branch preserves the existing
default-disposition flags/mask and checks the rt_sigaction return before delivery.
Neither branch falls back to kill, a Darwin logical PID, or a group target.
Existing signal blocking and interrupt-exit ordering remain unchanged.

Identity, disposition or delivery failure immediately attempts raw exit_group
with status 127. No diagnostic or other syscall precedes this attempt. It
does not call __simple_abort, which would re-enter Darwin signal handling.
If a syscall filter refuses exit_group itself, the loop remains fail-closed
and may consume CPU; no successful return or wider destination is claimed.
This exceptional behavior is an explicit review point, not tested live.

## Local validation and remaining gates

The unit test extracts the actual new helper from the patch and compiles it
with warnings as errors and undefined-behavior sanitization. All syscalls are
mocks. Controls distinguish PID from TID, check identity-before-mutation and
disposition-before-delivery ordering, verify both branches, and inject invalid
IDs, sigaction/tgkill failures, refused process exit, and the absence of any write before the exit attempt.
No real signal, process exit or process-control syscall is executed by this
fixture. The revised suite passes all 91 tests in 10.139 seconds.

Both complete patched and unchanged pinned sigexc.c translation units compile
locally for x86_64 Darwin using retained headers and generated RPC declarations.
The first attempt lacked the generated RPC header; the next exposed existing
pointer-to-integer RPC argument warnings. Both source versions compile with
the established `-Wno-error=int-conversion` flag. Those attempts and warnings
remain in `.cache/evidence/native-signal-redelivery-v1/`. No existing warning
was corrected or hidden as a change to signal behavior. Preprocessed compiler
input, dependency hashes and objects are retained for review.

No provider has been linked or installed, and no original-runtime, debugger or
process-control action was performed. Future separately authorized live gates
must check child default SIGTERM with zero parent/sibling collateral signals,
process-scoped stop/continue, and normal fork/wait behavior. No memory-fault
test is needed. Actual HID cleanup, public sigaction flag readback and broader
signal parity remain separate, unverified contracts.

## Independent review correction

Review `24a93ecf` found that the v1 stderr diagnostic could block before the
exit syscall. V2 removes that write and message. Its first failure-path syscall
is exit_group(127); the mocked control refuses the first attempt and requires
only a second exit_group attempt, with no write or broader signal target.
The v1 snapshot and review remain unchanged. Target selection, default/stop
behavior and interrupt ordering are unchanged from the reviewed v1 source.
The coordinator then reviewed the exact v1-to-v2 production and fixture deltas,
confirmed exit_group is the first failure operation and granted scoped source
GO. This was a coordinator delta review following independent review `24a93ecf`,
not a separate independent-agent artifact. Provider integration and runtime
acceptance remain unauthorized by this source result.

## Offline client integration candidate

The offline candidate is `.cache/large/native-signal-offline-provider-v1c/`,
snapshot SHA `a90bb42c5d43780f40f93409370a1412f818bba53d50055f136000405cc237b9`.
All 4,489 payloads are read-only and pass the shared verifier. No provider was
installed or launched. The server, loader, dyld, host launchd and three retained
companion libraries match the frozen v27 diagnostic. Task/thread-policy patches,
AF_UNIX and new VM features remain disabled. The committed explicit application
policy refusal is compiled into both adapters; unsupported daemon startup must
return an error before effects.

New `--with-signal-redelivery` defaults off. The helper builder verifies the
reviewed v2 snapshot, patch, exact original client and dependency hashes. It
extracts only the reviewed handler and new redelivery helpers. It uses checked
original addresses for mutable signal arrays, conversion functions and the
restorer, so it does not introduce a second signal registry or alternate stack.
The sole added public symbol is `_xsim_sigexc_handler`; the patched client adds
one checked prologue redirect and binding. Existing client signal setup still
registers its original handler address, whose entry now redirects to the adapter.

Both host and platform7 adapters link successfully. Their SHA-256 values begin
`7c3763d8` and `5cd88b32`; the patched kernel is `dc2e72c5`. Exact hashes and
binding/prologue audits are in the snapshot's `evidence/verification.json` and
`evidence/signal-binding-audit.json`. Enabled outputs reproduce byte-for-byte at
the same build path. Option-off outputs match the committed builder byte-for-byte
at that path. The first cross-directory comparison differed because three
existing libkqueue objects embed their build path in __FILE__ strings; the failed
comparison and object identities are preserved. No unrelated kqueue code changed.

The first packaging attempt encountered an unused dangling libkqueue
`test/configure` symlink. A second attempt mismatched repository-symlink and
resolved build paths in the command index. Both incomplete directories and
errors remain; the completed v1c excludes only the unused dangling test entry.
Its compiler/link commands, input files, dependency hashes, generated sources,
objects, binaries, prior v27 provenance and comparison artifacts are frozen.
The repository suite passes 91 tests in 10.313 seconds. No generated provider or probe binary was executed.

The mixed working-tree builders still contain a separate disabled AF_UNIX
workstream. `evidence/signal-only-builders.patch` isolates only this candidate's
builder changes for review and later scoped staging. Independent review `b84be5dcd99413c1e7292149ee4c8b2c0bf4e83ecd3e90d33d566b9b32c8ce26`
approves this static integration scope. It checked all 14 private helper targets,
three shared arrays, exact handler body, jump/binding ABI and same-path artifact
comparisons. The review is `.cache/large/native-signal-offline-review-v1/`.
All runtime signal isolation, stop/continue,
fork/wait, original HID cleanup and GUI acceptance claims remain unavailable.
