## Status
Blocker: Original launchd_sim rejects runningboardd's properties request after csops_audittoken returns flags 1 without the platform-binary bit.
Evidence: .cache/evidence/native-exec-witness-v55-aux-runtime-r2/measured-summary.json
Next: Work stopped under the user's first-filter instruction; preserve this result without further implementation or runs.

## Exec replacement witness passes auxiliary controls; work stopped

A kernel-agent cybersecurity filter rejection ended technical work under the
user's instruction to commit and stop on the first rejection. No fallback,
retry, new test or diagnostic follows that stop. This entry preserves completed
work; the original launchd_sim blocker above remains unchanged.

The new process-owned witness captures a true Linux pidfd, process start time
and a retained old-address-space memory descriptor before Checkout acknowledges.
A successful byte read from an executable-backed mapping establishes its
baseline. Only an EOF read with the same live lifetime proves replacement;
bytes and EIO provide no such proof. Checkin and listener callbacks share a
transaction resolver, reject stale callbacks, and consume replacement once.
Ordinary pthread checkins remain available during an unproved exec transaction;
claimed main-loader checkin returns EAGAIN. The replacement guard spans lock
drops, and thread-map entries are erased before releasing their iterator's lock.
This adds no signing flag, status RPC, trusted main-image record or Apple edit.

Nine real Linux fixture cases cover actual exec, failed exec, copied and shared
address spaces, memory-map failures, dead lifetimes, stale transactions and
resource cleanup. The recorded full suite passes 292 tests without skips in
88.096 seconds, using explicit observer owner `xsim-native`:
`.cache/evidence/native-exec-witness-v55-aux-runtime-r1/repository-tests.json`.
Server, helper and test source hashes match before and after that suite. The
diagnostic binding was corrected afterward, compiled with warnings as errors
and measured in the second attempt; that final diagnostic is not covered by a
subsequent full-suite claim.

Attempt one fails before diagnostic main because local `dserver_rpc_checkin`
is treated as an exported symbol. Its exit is 1 in 39.021 seconds. A missing
`shutil` import also prevents the driver's normal-shutdown path. Stopped rollback
verifies all nine archived host files; neither failure is discarded. Attempt
two reuses the same prefix, fixes the driver import and resolves the local RPCs
against exact owned kernel image `9bab4826`. Before either raw call, the probe
checks the image base, UUID and entry bytes. Both held checkpoints bind the
actual mapped object by full SHA, device 170 and inode 30935240 to Linux PID
59/start4756221, Darwin PID 14. These are diagnostic calls into our provider.

The second attempt's witness control exits 0 in 31.819 seconds. Public failed
exec returns errno 8, preserves audit version 26 and immediately permits a real
pthread; exercised guest descriptor counts stay 10/10. A failure byte with its
writer held open permits pthread progress, ignores actual stale transaction 1
while transaction 2 is current, and preserves audit version 35. EOF without
exec refuses main checkin with raw -11, preserves version 36 and still permits
ordinary pthread. The positive fork/exec control exits 0 in 48.828 seconds:
child PID 43 retains unique identity 32, reports actual parent unique identity
23 and changes audit generation 61 to 62. Actual event order is listener EOF
before checkin. Reverse order has not been measured.

Both controls use auxiliary server 30/start4756114, SHA `2ef8410d`, and frozen
candidate `.cache/large/native-exec-witness-provider-v55-candidate-r2/snapshot.json`,
SHA `19a0361c15a6b74bf195c488efdd39e7028f014feed313fee523d7ad6a4cd5a7`.
Normal shutdown returns 0 in 0.034 seconds but retains marker 30; no complete
reaping claim follows. Final recorded state is stopped, PID 0, exit 137,
OOMKilled false. Existing final archive evidence records the nine expected
host byte/metadata matches. The candidate remains in stopped auxiliary storage
only; accepted native, bootstrap and display state remain unchanged.

The monitor retains its read descriptor until all writers close. The existing
client pipe leak on rejected Checkout is outside this component; the measured
10/10 count applies to the exercised successful-Checkout paths. There is no
actual main-image descriptor binding, signature-status authority, original Apple
main advancement or Simulator acceptance. All four acceptance checks stay false.
Exact commands, output, timing, failed-attempt history, source and build
provenance are preserved in
`.cache/large/native-exec-witness-v55-first-filter-stop-capture-r2/snapshot.json`,
SHA `fc1b2ade6537e3f3583b3efe5597908c2dcbf13b26d6e634a725c68b6aa39119`,
with 248 read-only payloads. The measured summary is the Status evidence above.

The preceding static-loader result has a metadata-only verified successor:
`.cache/large/native-static-mldr-v55-aux-runtime-r3-verified/snapshot.json`,
SHA `36666de09bcb938efa117269116fbde2bae3cc6010ae695803bb1729fad6611c`.
Its same 200 payloads retain all three controls and add the required Apple-file
preservation attestation; it does not change the measured result below.

## Static loader passes three auxiliary controls

The same owned static-loader prefix now passes actual callback, original
LibXPC and real fork/exec identity controls on one server. This qualifies the
loader component prerequisite. The current original blocker above is inherited
from bootstrap's accepted manager-properties measurement; it does not advance.
No signing-status backend, original RunningBoard improvement or Simulator
acceptance follows from this result.

Only an owned overlay symlink resolves the frozen bridge's embedded original
`/Volumes/SystemRoot/ios-mount/.../libsystem_sim_kernel.dylib` dependency to the
same read-only DATA runtime object. No Apple byte or provider binary changes.
The existing prefix `native-static-mldr-v55-aux-r1-prefix`, overlay
`ios26-static-mldr-v55-aux-r1-overlay` and runtime mount are reused. Stopped
baseline, intended Linux UID/GID/groups and exact runtime-library reads pass;
root's separate FUSE refusal remains explicit. Both prior install and rollback
stages are reverified before the same frozen one-file static-loader install.

The second attempt reaches callback main and passes in 56.299 seconds. Its
original LibXPC functional control also exits zero in 34.611 seconds, but the
required live snapshot arrives after that target exits. The third control is
not run, and the full qualification fails. Exact stopped rollback restores all
nine byte and metadata archives. This failed attempt is preserved in
`.cache/large/native-static-mldr-v55-aux-runtime-r2/snapshot.json`, SHA
`286173d56ca474ffb211a255c446fba503487f090c61eb7eeeb1161891eaae63`.

The third attempt changes only capture timing. The frozen fileport probe's
existing `checkpoints` argument holds its actual baseline while an ordinary
`/proc` snapshot captures the live process. The recorded 32 newline tokens then
release its existing checkpoints. No debugger or new observer is introduced.
The three commands return zero in 46.989, 38.078 and 63.875 seconds. Static
loader ELF `0afb657c`, actual applep callback ABI, host dlopen/dlsym/error/close,
allocation and public pthread/TLS behavior pass with live identity and shared
library backing proof. Shared-library errno 9 and static callback errno 22
remain separate observations, as the frozen probe requires.

The held LibXPC target is Linux PID 330/start 4546462 and Darwin PID 30.
Original libxpc SHA `e039e79b`, device 149 and inode 759038 match its live maps
and unchanged before/after full backing hashes. Real child PID 61 retains
unique identity 52 through exec, changes generation 100 to 101, and reports
actual parent identity 40. Loaded UUID, short-buffer/invalid-pointer controls
and child wait/cleanup pass. The same darlingserver PID 108/start 4541721,
SHA `3d1582ff`, serves all three controls.

Normal shutdown returns zero in 0.050 seconds but leaves marker 108 and zombie
server/root-launchd records. Docker stop returns zero in 10.231 seconds; no
graceful-reaping claim is made. All nine final raw archives match expected
SHA, mode, UID/GID, mtime and PAX metadata. The candidate stays only in stopped
owned auxiliary storage; accepted native, bootstrap and display remain
unchanged. Existing static-prefix markers 54 and 109 are retained under exact
preserved names. The older host PID-ceiling prefix identity is unchanged.

The shared final repository suite passes 283 tests with no skips in 91.567
seconds, and its 16 observer-source hashes still match. No kernel source
changes in this result. Exact commands, exits, stdout/stderr, elapsed times,
original library hashes, composition `b730ff8a` and input manifests are frozen
in `.cache/large/native-static-mldr-v55-aux-runtime-r3/snapshot.json`, SHA
`b79e2816844ac7269ac118bd04a63857c9908349290e7380bfd53264674d0012`,
with 200 read-only payloads.

The remaining signing contract is in the capture's `signing-contract.md`.
Read-only XNU `bsd/kern/kern_proc.c:3584-3606,3623-3647` requires actual target
identity/audit generation and actual status. `bsd/kern/kern_cs.c:923-931` and
`bsd/kern/ubc_subr.c:4801-4830` derive platform state from validated executable
signature policy. The qualified SoftwareSigning verdict grants no runtime
status itself. The reviewed integration plan still requires a genuine Linux
exec witness, a mandatory pre-guest actual-main-descriptor commit, immutable
mapped backing and a closed task/audit epoch before any signing record can
answer. All four Simulator and GUI checks remain false.

## Static loader attempt stops before simulator probe main

One independently reviewed static-loader attempt fails at an existing bridge
reexport path before the callback probe enters main. The callback ABI remains
unqualified; the original-LibXPC fileport and public fork/exec identity controls
were not run. The inherited original RunningBoard blocker above does not change.

Composition `b730ff8a` derives all ten provider SHA values from accepted
`2ef48088`, with explicit existing host-launchd `7cddfb06` and static loader
`0afb657c` deltas. Only mldr is installed. Fresh normal Linux UID/GID 1000 and
supplementary groups read exact original libxpc/dyld_sim/libsystem_c hashes;
root's separate FUSE refusal is preserved. Both exact root GNU-tar install-stage
and stopped no-a restore-stage controls pass before production. All eight host
files and the unchanged 04755/root launcher match expected SHA and metadata.

Frozen three-control plan `7e52bc96` uses reviewed callback package `4f1a38e8`,
then the existing accepted fileport and process-identity probes. The first
command exits 1 in 4.575 seconds: dyld cannot load the bridge's embedded
`/Volumes/SystemRoot/ios-mount/.../libsystem_sim_kernel.dylib`. Aux has DATA and
workspace binds. Direct DATA original-file visibility did not qualify that
second embedded path. No public identity, applep-table or callback marker is
printed. No second control or retry occurs. Exact warnings and abort output
remain in `direct-callback.json`; a static callback failure is not inferred.

The failed attempt creates the separately owned prefix
`/mnt/DATA/xsim-linux-cache/native-static-mldr-v55-aux-r1-prefix` and overlay
`/mnt/DATA/xsim-linux-cache/ios26-static-mldr-v55-aux-r1-overlay`.
Server 54/start 4403222 and host launchd 69/start 4403251/NSpid 69,1 are recorded;
the host launchd Linux executable is the actual static loader. This is host
startup evidence, not entry into the simulator callback main. Normal shutdown
returns zero but leaves marker 54 and server/root-launchd zombies. Only sleep
and snapshot helpers remain live before Docker stop; graceful reaping is not
claimed. Docker stop and the planned stopped loader rollback return zero.
All nine final raw archives match baseline bytes/mode/UID/GID/mtime/PAX;
mldr `567cdff9` is restored, host launchd `7cddfb06` remains, aux is stopped with
PID 0/exit 137/OOMKilledfalse, and the old prefix/marker 40 stays unchanged.

The immutable failure capture is
`.cache/large/native-static-mldr-v55-aux-runtime-r1/snapshot.json`.
The new static prefix, regular marker 54, overlay, data and stages are retained
forensic evidence. The next reviewed preparation will resolve the frozen bridge's
exact first-search path through an owned overlay symlink to the same original
runtime object, without changing provider or Apple bytes or mounts. Reuse the
static prefix for the same provider set; any stale-marker backup/rename needs
exact identity and no-live-server checks. No new prefix or retry is authorized
by this failure result alone. High-PID end-to-end, status authority, original
process advancement and all four Simulator/GUI checks remain false.

The new `native/elf_callbacks_probe.c` diagnostic source is frozen and compiled
with warnings as errors; its simulator main remains unentered in this attempt.
The earlier offline signature validator is separately committed as `30f4921`:
original host/aux image-policy validation accepts, 38 generated controls pass on
each, and the final suite has 280 tests OK with one existing gdb-environment skip.
Its third source file is a generated fixture helper, not this progress note.
It grants no runtime status. Its full frozen result is
`.cache/large/native-apple-software-signing-v55-validator-r1/snapshot.json`,
SHA `360b2719a521275597abd6cf44ae30a553c8c121313cadf40829ce77634dcf36`.
No repository suite repeat is needed for this unchanged-source receiving attempt.

## Fresh low-PID host component qualification

The separately authorized second attempt passes all four bounded host controls
once on frozen provider `e04650bb`. Independent review accepts this component
result. It does not reproduce the affected high-PID boundary or change the
original RunningBoard blocker above.

The revised frozen plan `6fa18561` addresses both measured infrastructure
failures. Explicit root GNU tar first extracts the exact candidate archive into
an absent DATA staging directory. A separate stopped-container `docker cp`
stdin extraction without `-a` tests the exact original rollback archive. Both
controls preserve all eight SHA/mode/UID/GID/mtime/PAX values, including the
mixed root and dyld ownership. Production originals and the launcher remain
unchanged until both controls pass. The actual installation then uses the
immutable candidate tar directly, with explicit root and ownership-preserving
GNU tar flags. No provider is installed from staging or a mutable build.

Linux inventory uses existing shell/coreutils and a frozen host Python parser.
It checks PID/starttime before and after each row, status/NSpid consistency,
actual executable SHA and nonempty maps for selected live identities. Six
offline parser controls pass before the run. No Python package, debugger,
observer attachment, namespace manipulation or PID churn is added.

The explicit new prefix is
`/mnt/DATA/xsim-linux-cache/native-host-pid-ceiling-v55-aux-r2-prefix`.
The caller exits zero in 4.877 seconds. Actual getpid 18, audit PID 18/version 23,
64-byte short proc info PID 18 and live Linux PID 600/start 3391638/NSpid 600,18
agree. Task bootstrap 1799, MIG418 context 2563 and bootstrap_parent 1799 all
succeed. The context reports manager PID 22/UID 0; its task audit token is not
independently queried. All three acquired references release with zero.

The existing 64-query context control exits zero in 0.305 seconds with context
and borrowed-bootstrap references both 1/1. The unique missing-name control
exits 3 in 0.226 seconds with public/raw/owned lookups all 1102/0. Read-only
launchctl list exits zero in 0.233 seconds. No job is submitted or removed.
The same server 40/start 3391498, ELF SHA `3d1582ff`, survives every control.
Root host launchd 169/start 3391533/NSpid 169,1 and the per-user manager 1108/
start 3391752/NSpid 1108,22 have recorded maps, loader SHA `567cdff9` and
TracerPid 0. Their mapped Mach launchd backing bytes are not independently
hashed; the separate installed host-launchd SHA is `7cddfb06`.

Normal prefix shutdown returns zero, but `.init.pid` retains 40 and the next
snapshot records server 40, root launchd 169 and iokitd 348 as zombies. No live
guest remains; baseline sleep and the snapshot's own timeout/shell are explicit.
This does not establish graceful reaping. Docker stop returns zero; final aux
state is stopped, PID 0, exit 137 and OOMKilledfalse. All eight stopped candidate
hashes, modes, owners, mtimes and PAX values match the frozen package, and the
Linux launcher remains 04755/root with SHA `3b1522ee`. Candidate files remain
only in stopped aux; the original backup remains available. The failed prefix
and both staging directories are preserved under DATA.

The immutable accepted component capture is
`.cache/large/native-host-pid-ceiling-v55-aux-low-pid-qualified-r2/snapshot.json`,
SHA `816daa536b03e8e99f9f5e8c56ce5b62125bd7c44efc7a50a1d84abc0a599e7f`,
with 285 read-only payloads. It includes exact commands, stdin identities,
exits, stdout/stderr, elapsed times, actual process evidence, byte archives and
the independent result review. No broad test repeat occurs; the earlier
229-test pass with one unavailable-gdb skip remains explicitly scoped.

The accepted native container, bootstrap and display receive no operation.
Genuine high-PID end-to-end behavior, receiving-owner adoption, original Apple
process advancement and all four Simulator acceptance checks remain unproved.
No original blocker, metric, GUI, SpringBoard frame or input result advances.

## Auxiliary installation failure and exact rollback

This separately assigned owner operated only `xsim-native-aux`. The original
RunningBoard blocker above comes from bootstrap's accepted
`.cache/evidence/bootstrap-v54-process-result-r1/independent-result-review.md`;
this auxiliary result does not investigate its cause or change that gate.

The reviewed preparation envelope `a29d597c` and all referenced payloads match
before mutation. Auxiliary Docker state is stopped, exit 137, OOMKilledfalse.
Its effective command is `sleep infinity`, represented by Entrypoint=null,
Cmd=[sleep,infinity] and Path=sleep. Root accepts that representation without
a configuration change. All eight installed baseline hashes and metadata match
the frozen actual backup, including host launchd `cedfb834`, kernel `75309c0a`
and server `89f80132`. This baseline differs from the accepted native stack.

The exact frozen eight-file installation into the running sleep container
returns zero. Immediate verification finds darlingserver owned by 1000:1000
instead of required 0:0 and stops execution before any functional control.
Candidate host launchd `7cddfb06` never executes. No caller identity, audit,
proc, bootstrap, MIG418, parent, manager, reference or missing-name control runs.
The planned Linux inventory also fails because this auxiliary image has no
python3. These are installation and inventory-plan failures, not runtime passes.

The prescribed normal shutdown returns 1 with "Darling container is not running"
and creates the new prefix during setup. The preserved prefix is
`/mnt/DATA/xsim-linux-cache/native-host-pid-ceiling-v55-aux-prefix`; it has no
`.init.pid` and no Darling server has started. The auxiliary container stops.
The frozen restoration tar returns zero and restores all eight original bytes,
modes, mtimes and PAX values, but seven required root owners remain 1000:1000.
Dyld remains 0444/1000:1000 and the untouched Linux launcher remains 04755/root.

Root separately authorizes a reviewed ownership repair. Only the same sleep
container starts. Explicit UID 0, regular-file and no-symlink checks precede
`chown --no-dereference 0:0` on the seven recorded original root-owned files.
No chmod is needed. All nine files retain their fresh pre/post inodes and
mtimes; this does not claim historical inode preservation across installation.
Independent review verifies final original bytes, modes, owners, mtimes and
PAX metadata against the backup. Before stopping, the process inventory contains
only sleep. Final auxiliary state is stopped, exit 137, OOMKilledfalse, PID 0.
No candidate reinstall or functional retry follows the failure.

Docker Engine 29.9.0 reports daemon commit `a5b58c9`. Its exact
[archive implementation](https://github.com/moby/moby/blob/a5b58c9/daemon/archive_unix.go#L140-L147)
applies container-user ownership options when copyUIDGID is enabled. The saved
source and actual owner measurements explain why the plan's `docker cp -a`
stream did not preserve mixed UID 0/UID 1000 archive metadata in this container.
A revised transfer method needs its own preflight. Read-only XNU reference
`bsd/sys/proc_internal.h:745-753`, at `f6217f89`, retains Darwin PID_MAX 99999;
neither this failure nor a future fresh low-PID control proves high-PID behavior.

`python3 -m unittest discover -s tests` exits 0 in 63.101 seconds: 229 tests,
one skip for unavailable host gdb without a configured observer-test container.
No observer runs in this dispatch. Existing ResourceWarnings remain in the raw
output. Accepted `xsim-native` server 359, bootstrap and display domains receive
no operation. No original-process blocker, metric, Simulator acceptance check,
SpringBoard frame, application rendering, GUI or input result advances.

The immutable failure capture is
`.cache/large/native-host-pid-ceiling-v55-aux-failure-r1/snapshot.json`, SHA
`926f5933603be752e1c26fd89c780c59d94cf0309b81b7ba6ea1c0983bf607bf`,
with 72 read-only payloads. It preserves commands, exits, outputs, elapsed times,
provider identities, failed-owner raw archives, final stopped raw archives,
the exact repair helper and independent failure/rollback reviews. The original
Apple DMG identity remains recorded but no Apple image executes. Candidate
provider `e04650bb` and backup `3e609585` remain frozen; the installed auxiliary
files are the restored originals. The unused new prefix is preserved under DATA.

## First-filter stop checkpoint

The first cybersecurity-filter rejection triggered the user's instruction to
commit and stop. Goal work is paused; no retry or fallback was performed. The
flagged alias/runtime task remains stopped.

The administrative recheck at 2026-10-20 16:50:56 UTC found `xsim-native-aux`
exited, with PID 0, exit code 137 and OOMKilled false. No container start, Apple
run, attachment, alias preparation or provider change followed the stop. The
measured blocker and evidence above remain unchanged. Exact rejection text,
commands, results and timing are recorded in
`.cache/evidence/chief-filter-stop-20261020/administrative-stop-record.json`.
