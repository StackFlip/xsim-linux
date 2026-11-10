## Status
Blocker: None current; original xpcproxy's process-event registration (ENOTSUP45) recorded here was replaced by the process-event backend in docs/process-events-progress.md, and original launchd_sim now spawns launchctl and lsd.
Evidence: .cache/evidence/bootstrap-v13-core/verification.json
Next: Reopen this note only when a measured original run fails in this component again; live blockers are in docs/metrics/current-blockers.md.

## Accepted v13 startup boundary

The accepted dataless attribute and direct I/O-policy result is recorded in
[spawnattr-progress.md](spawnattr-progress.md). All 18 original component gates,
BANK lifetime with 111 created and released records and zero live records,
and 68 repository tests passed. The current owned auxiliary prefix is
`native-spawnattr-iopolicy-prefix`, with `ios26-spawnattr-iopolicy-overlay`.
The accepted v12 loader and server bytes are unchanged.

The unchanged original xpcproxy now passes the former missing-export boundary,
then waits for its parent after process-event registration returns ENOTSUP45.
The original dataless policy request remains unobserved. Historical results
below retain their original scope; no daemon-main or Simulator acceptance is
claimed.

## Accepted v10 fork lifecycle

Frozen `native-kqueue-spawn-provider-v10/snapshot.json`, SHA-256
`de7a968de1998f954d9dee81b6336e2de392ab2843842402b2316878392b6e7b`, contains 65 read-only files.
The auxiliary owner uses `native-kqueue-abi-prefix`,
`ios26-kqueue-abi-overlay`, and unchanged server 6186. All 18 component gates,
BANK lifetime (111 created, 111 released, zero live), and 67 repository tests
pass. The focused probe verifies child exec, both queue aliases closed, and
parent queued and in-flight events preserved; compiler layouts preserve every
preexisting queue field offset. See `kqueue-spawn-progress.md`.

Bootstrap independently confirms unchanged original xpcproxy exec, followed by
the precise missing spawnattr export abort before daemon main. This is a fork
component result, not Simulator boot acceptance.


## Accepted v8

The owned auxiliary container uses `native-proc-credentials-v8a-prefix`,
`ios26-proc-credentials-overlay`, and server PID 3033. The accepted 46-file snapshot is
`.cache/large/native-proc-credentials-provider-v8/snapshot.json`, SHA-256
`33b53528176fc71d92f391c0209c861c06c1a339b9dbe77893d19ea3f1a225b5`.
Every file hash and read-only mode is verified. Its binaries are identical to
the tested v8a candidate. All 18 existing gates pass on server 3033 without a
restart. BANK lifetime returns all 221 cumulative values to zero live values
on that server. The final counter proof is in the regression directory under
`bank-voucher-lifetime-corrected/verification.json`.

The initial v8 implementation left parentless dtape credential storage
uninitialized. The corrected constructor reads actual Linux real, effective,
and saved UID/GID values for processes without a registered Darwin parent.
Fork and exec inherit the parent's distinct Darwin credential state. The
internal kernel task starts with its kernel identity. No sudo exception grants
privilege. Privileged probes run through `docker exec --user root`.

Public host and platform-7 probes pass permission failures, separate effective
IDs, fork inheritance, saved-ID reset on exec, permanent privilege drop, and a
short-BSD query after the target's Linux leader exits while its worker remains
alive. The diagnostic deliberately invokes Linux thread exit 60 for the leader.
It reads the real Linux leader state as Z while public short-BSD reports status
3 for the surviving process. Public pthread_exit alone parks the leader in this
environment, so that earlier fixture did not prove leader exit. Final proofs are
`public-lifecycle-linux-leader-proof.json` and
`public-lifecycle-simulator-linux-leader-proof.json` in the install evidence.
Short-BSD returns 64 bytes and the target's actual IDs. The status query scans
all Linux threads instead of classifying only the exited leader as a zombie.
Darling's host Libc implements `setreuid` as a legacy userspace shim; the probe
uses public syscall 126 to test the real-ID transition backend directly.

The root-readable APFS mount remains read-only. `/ios-mount` must use a relative
symlink to `mnt/DATA/xsim-linux-cache/native-credentials-runtime-mount` so Darwin
paths under `/Volumes/SystemRoot` retain their host-root traversal. An absolute
Linux target made the original-library regression resolve inside the Darling
prefix instead. The corrected original-library regression is recorded in
`.cache/evidence/native-proc-credentials-regression-corrected/`.

All 66 repository unit tests pass. No Simulator boot, SpringBoard, application
frame, or input acceptance check has passed.
