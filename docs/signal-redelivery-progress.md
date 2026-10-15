## Status
Blocker: The signal correction is linked and independently reviewed offline; live signal return, isolation and lifecycle controls remain outstanding.
Evidence: .cache/large/native-signal-offline-provider-v1c/snapshot.json
Next: Keep the reviewed offline candidate uninstalled while preparing separately authorized signal-return, isolation and lifecycle validation.

## Measured defect and scope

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
