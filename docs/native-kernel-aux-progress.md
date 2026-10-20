## Status
Blocker: Original runningboardd's processForAuditToken: returns nil for SpringBoard's received audit token and cancels the connection, as measured by bootstrap ownership.
Evidence: .cache/evidence/native-host-pid-ceiling-v55-aux-runtime-r2/summary.json
Next: Keep the auxiliary candidate stopped and design a separate high-PID caller translation proof before receiving-owner adoption.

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
