## Status
Blocker: Original v32 UI completion remains unverified after a sampled parent Mach-channel read wait, and v33 channel API validation remains unrun.
Evidence: .cache/large/native-machport-read-v33-boundary-capture-v1/snapshot.json
Next: Complete the pending channel API validation and review before a final provider handoff and original UI replay.

## V33 regression boundary

The evidence-only 92-payload capture
`native-machport-read-v33-boundary-capture-v1/snapshot.json`, SHA
`6c50ba1319711f6eb63ba91866b5eb8e6c287e287410ddeddbe44d9644f39200`,
preserves the provisional 22-file provider candidate `cb7baed4`, current source
and completed saved results. Its ordinary kevent complex-message control changes
exit 137 after 103.054s on v32 to exit 0 in 23.234s, with two descriptors and
24,576 exact out-of-line bytes; inline reception passes in 21.966s.

The exact APP_DEFAULT control passes in 70.619s, prior v31 SETEXEC controls in
86.591s, all 18 regressions in 424.296s and BANK with 111 created/111 released/zero
live in 2.205s. Saved continuity records retain server 3001/starttime 1461246 and
executable SHA `7362ec50bc78514ac261b62f027a772beaa26e6f7f8d4d9fb25403e73ebddf04`.
The saved final repository run passes 155 tests in 15.614s. Exact commands,
outputs, source/build inputs, original Apple image and provider hashes are in
the capture; [kernel notes](../native-kernel-progress.md) record the current owned
prefix and component scope.

Channel API/handle-contract validation remains unrun because automated content
filtering interrupted its validation turns before execution. The already-running
standard regression supervisor completed. The capture is not a final release
handoff. No original UI replay with v33 has occurred, and the component result
does not establish the cause of the original v32 parent channel-read wait.
Original UI main/lifecycle, functional host services and all four GUI acceptance
checks remain unverified.

## V32 measured original APP_DEFAULT request

The frozen original witness `bootstrap-ui-v31c-spawn-boundary-capture-v1`
(SHA `cec873206d2ed9a7bbea38f872bab084b187d626c6876893621499bd65af1303`)
contains one validated SpringBoard outer-spawn return. It has the same saved
thread, PC and entry RSP+8; the other 146 nested raw hits are excluded.
Its exact 184-byte attributes request flags 0x400c, APP_DEFAULT 0x100,
Darwin role 2 and zero QoS clamp, with no port actions and three `/dev/null`
open actions. These are ordinary spawn flags, separate from the prior inner
Nano SETEXEC request.

The owned original-libc control first reproduced ENOTSUP45 on v31 in 20.98s,
without publishing a child or changing the PID sentinel. The same exact
attributes now create an actual child and return 0. The final 64.99s control
verifies stored application type 5, public category role 7, Nano count 0,
a real Task4 payload, and actual wait/reaping. It checks app fork inheritance
(type 5, role 0), app-to-Adaptive real exec (type 3, role 7, receiver true,
denap false), and app clamp45/failed-exec ENOENT2 preservation of actual
state and Task4. The prior v31 SETEXEC/Nano/Adaptive/STANDARD/fork/refusal
control also passes in 83.94s.

The mapping follows the read-only `xnu-12377.1.9` clone: `bsd/kern/kern_exec.c:2609`
selects APP_DEFAULT and `osfmk/kern/task_policy.c:1987` maps the original
Darwin role 2 to public role 7. `task_policy.c:2073` marks app live-donor
eligibility and macOS denap state; `task_policy.c:1094` computes effective
live-donor state for the admitted unsuppressed default/UI role. The provider
updates the existing IPC importance object through its real live-donor update,
with no task or importance lock held. Diagnostic bits 11 mean actual donor,
live eligibility and denap, with receiver false. This verifies state; it does
not prove delivery of a donated boost. Explicit daemon replacement clears
inherited denap before enabling Adaptive receiver state. Unsupported
application types, roles and nonzero clamps still reject. Priority and QoS
promotion remain absent under `scheduler_promotion: none`.

The kernel domain is `xsim-native-aux`, explicit prefix
`/mnt/DATA/xsim-linux-cache/native-app-default-v32-prefix` and overlay
`/mnt/DATA/xsim-linux-cache/ios26-app-default-v32-overlay`. Tested candidate
SHA is `7868b3c16e961d2c34bdeef22f52f754ea0b17266580c51c8fcbb4569d3795c3`.
Server 1837/starttime 714237 has SHA
`5f07dd3e5810854388e44d51a2be70136683c81534d95bc1b788bca005da921a`.
The loader is unchanged from v31. Original Apple libc SHA remains
`a9c74bab7c339a1b7402366d89c4632d677151a4938c868595ba4f9085787928`.
No Apple file is modified. Commands, elapsed times, exits, output, original
image and provider identities are under `.cache/evidence/native-app-default-v32/`.

Frozen accepted component `native-app-default-provider-v32/snapshot.json` has SHA
`dedb41cadb34a55b63c5497e494e46726d8bc251dd054f75d2149f849b6d4712` and 352 read-only payloads.
Its ten production files exactly match the tested candidate. All 18 regressions
pass without restarting server 1837; public spawn completes in 84.02s. BANK
finishes with 111 values created, 111 released and zero live on the same
server/starttime. Repository discovery passes 155 tests. Full evidence is under
`.cache/evidence/native-app-default-v32/`,
`.cache/evidence/native-app-default-v32-regression/` and
`.cache/evidence/native-app-default-v32-bank/`.

Bootstrap's v31 original replay established the new APP_DEFAULT refusal and
target executable mappings, then later terminal identities; it did not prove
original UI main entry or GUI acceptance. Subsequent v32 replay measured all
three original outer spawn returns as 0 and target mappings. Later captures
identified an actual RunningBoard request queued at the original parent and
that parent's Mach-channel read wait. [Bootstrap progress](../bootstrap-progress.md)
records the exact identities and limits. Original UI completion, Simulator boot,
SpringBoard frame and all four GUI acceptance checks remain unverified.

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
