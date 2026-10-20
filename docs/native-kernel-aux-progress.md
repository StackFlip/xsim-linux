## Status
Blocker: Original runningboardd's processForAuditToken: returns nil for SpringBoard's received audit token and cancels the connection, as measured by bootstrap ownership.
Evidence: .cache/evidence/native-host-pid-ceiling-v55-aux-runtime-r1/summary.json
Next: Revise the stopped-container archive ownership and host inventory plan before a separately authorized low-PID qualification.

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
