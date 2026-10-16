## Status
Blocker: Original six-job UI startup has not yet been measured with the accepted v31 spawn-state provider.
Evidence: .cache/large/native-ui-spawn-provider-v31/snapshot.json
Next: Replay the original UI jobs in bootstrap and act on their next measured failure.

## V31 measured UI spawn state

Frozen `native-ui-spawn-provider-v31/snapshot.json` has SHA-256
`2b816bdbf5c4a20e2d854eee355d3493191875740795336c6dd092873ab52cee`.
All 374 read-only payloads pass the shared snapshot verifier. The ten production
files equal tested candidate `2bc893b5`; acceptance adds evidence and source
inputs and requires no reinstall in the kernel domain.

The kernel owner uses `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-ui-spawn-v31c-prefix`, and overlay
`/mnt/DATA/xsim-linux-cache/ios26-ui-spawn-v31c-overlay`. Server 1145/starttime
518175 has SHA-256
`0e6085922b6032776130c31d342afb20b8f88d96fa2ad2b8a559497a89746181`.
The accepted `xsim-native` domain and all other owners' domains are unchanged.

The October 15 coordination decision supersedes the earlier v27 UI hold.
The loader now adds exactly one `MallocNanoZone=1` apple string for an actual
Nano SETEXEC. The server stages metadata for the authenticated calling task
immediately before exec and consumes it in that task's same-PID replacement.
Failed exec clears pending metadata. The UI role 2 request maps to
`TASK_DEFAULT_APPLICATION` 7 and the public task-category query reads that role.
The internal effective-role query uses the same stored role.

Daemon STANDARD 0x300, INTERACTIVE 0x400 and ADAPTIVE 0x600 requests select stored
application types and the corresponding real IPC donor/live-donor/receiver
flags. Host startup required STANDARD: its omission caused a missing
shellspawn socket, and final startup tracing records the actual 0x300 request.
A real fork of an unboosted Adaptive task selects Background and clears its
receiver flag; a same-PID exec preserves Adaptive. The stored-boosted branch
selects Interactive, but this dispatch does not prove delivery of a real boost.
The manifest states `scheduler_promotion: none`. Priority and QoS effects stay
at the project's accepted uniform scheduler model.

Nonzero QoS clamps return ENOTSUP45 before Task4, file actions or backend
execution. Unsupported explicit application types and Darwin roles also
return 45. Dormant task/thread policy, admission, fresh-launch, received-message
ownership and call-envelope frameworks remain inactive. The earlier v26
WATCHPORTS EPERM remains unexplained. Anonymous/named VM mapping and AF_UNIX
remain outside this provider's accepted scope.

## Measured controls

The final control uses the captured original SpringBoard 184-byte attributes,
with only the dynamic Task4 pointer replaced by its genuine child send right.
It calls the public posix_spawn wrapper while the original Apple libc UUID and
SHA remain verified. Each of three SETEXEC variants opens `/dev/null` on
fds 0, 1, 2 and creates an actual replacement image. The captured apptype 0 case
inherits the parent's STANDARD type 2 state. Explicit Adaptive and STANDARD variants
report types 3 and 2. All three report Nano count 1, public role 7, a real Task4 message
and child exit0. The Adaptive variant also forks and verifies child type 4,
role 0 and receiver false. A clamp 45 refusal and failed-exec ENOENT 2 preserve the
prior Task4, role and application type. The complete control exits0 in 83.47 seconds.

All 18 regressions pass on server 1145 without restart. The public spawn gate
exits0 in 79.01 seconds. BANK finishes with 111 values created, 111 released and zero
live on that same server. Repository discovery passed 154 tests after the
source-review fixes. Commands, exit codes, stdout/stderr, elapsed times, Apple
image SHA and tested provider SHA are retained under:

- `.cache/evidence/native-ui-spawn-v31c/`
- `.cache/evidence/native-ui-spawn-v31c-regression/`
- `.cache/evidence/native-ui-spawn-v31c-bank/`

Earlier failed controls remain in `native-ui-spawn-v31` and
`native-ui-spawn-v31b` under the evidence root. They include the host STANDARD
admission regression, a wrong image-UUID comparison, a parent's invalid Mach
port name after fork, a cold-child receive deadline and a mistaken apptype 0
expectation. V31b's concurrent public-spawn command hit 120 seconds after printing all
required success fragments, so its result is 17/18. The final controls and full
regression run sequentially and pass. These records do not establish original
SpringBoard/backboardd main, service lifecycle, a rendered iOS screen or input.
All four Simulator acceptance checks remain unverified.

## XNU reference

The read-only checkout is `/home/sal/repo/apple-oss-distributions/xnu`, tag
`xnu-12377.1.9`. The provider builds use the recorded Darling sources; this checkout supplies semantic references.
Exact source hashes and quoted lines are in `xnu-references.json` in the final
evidence directory.

- `bsd/sys/spawn.h:63` defines Nano; `bsd/kern/kern_exec.c:6273` and `bsd/kern/kern_exec.c:6406`
  construct its apple string.
- `bsd/kern/kern_exec.c:2643` and `osfmk/kern/task_policy.c:1976` map Darwin role;
  `task_policy.c:2198` preserves role across exec.
- `task_policy.c:2086` and `task_policy.c:2108` define daemon IPC flags;
  `task_policy.c:736` and `task_policy.c:748` define application-type inheritance and the
  Adaptive real-fork transformation.
- `bsd/kern/kern_exec.c:2621` and `task_policy.c:2175` define QoS-clamp effects,
  which this provider truthfully refuses.
- `osfmk/kern/ipc_tt.c:2043` and `osfmk/ipc/ipc_policy.c:1083` distinguish
  immovable send rights from movable sends to guarded receive rights.
