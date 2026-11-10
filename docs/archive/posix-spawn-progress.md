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


## Original failure and supplied interface

Bootstrap's exact original launchd_sim RunAtLoad attempt reaches a genuine named
workloop callback, then faults at address zero before `sys_fork`.
`.cache/evidence/bootstrap-v5-callback-capture/trace.txt` identifies the caller
as Darling's `sys_posix_spawn`, which calls the private kernel callback at
offset 0x70. `native/kernel_init.c` had left all three private spawn callbacks
NULL while translating Apple's version 5 kernel table. That modern table has
typed allocation functions where Darling appended its private callbacks, so
copying those slots would invoke the wrong interface.

The original Libc initializer receives a separate version 2 function table
with variadic prepare, parent and child callbacks at offsets 0x28/0x30/0x38.
Those genuine Libsystem functions are local symbols; normal dlsym lookup is
not a reliable way to resolve them. Their supplied registration and signatures
are documented in [Apple's Libsystem initialization source](https://github.com/apple-oss-distributions/Libsystem/blob/main/init.c)
and the [pinned Libc callback header](https://github.com/apple-oss-distributions/Libc/blob/71bbe350ab79eef58113991d817ccc6165061a64/darwin/_libc_init.h).
The captured source files and SHA-256 values are in
`.cache/evidence/posix-spawn-hook-contract/sources.json`.

## Owned adapter and public lifecycle

The owned kernel adapter now observes the ordinary `_libc_initializer`
registration through its own Mach-O interpose record. It delegates the original
initializer with its original table and arguments, then publishes that supplied
table after initialization returns. The Apple table and code remain unchanged.
Typed private adapters invoke those exact supplied variadic callbacks.

The documented flag value 1 selects Libsystem internal handlers only. The
original source invokes registered client pthread_atfork handlers when that
flag is clear, while its internal lifecycle hooks run in either case. Spawn
uses the internal-only form; ordinary fork retains its original handler path.
The owned checked syscall 244 table binding forwards to the original Darling
spawn implementation. If modern callback registration is absent, it returns
truthful ENOTSUP 45 rather than making a NULL callback call.

`native/posix_spawn_probe.c` verifies actual original Libc and Libsystem UUIDs
and checks the supplied callback addresses belong to that original Libsystem
image. Its successful public proof is
`.cache/evidence/native-spawn-hooks-acceptance/posix-spawn.json`, exit 0:

- Public posix_spawn and posix_spawnp exec actual platform 7 child processes.
- Genuine file actions duplicate a pipe to fd 91 and deliver the child's actual
  PID, parent PID, original Libc identity and environment marker.
- A separate real pthread also spawns and waits for its child normally.
- Missing executable and invalid fd actions return actual ENOENT 2/EBADF 9.
- A callback observer pipe remains empty during spawn, proving client atfork
  suppression even across child exec. Independent ordinary fork writes all
  three real client handler notifications and the parent continues.

The kernel adapter unit test also checks legacy table passthrough, invalid
registrations, actual supplied callback invocation with flag 1, ENOTSUP before
registration and preservation of the delegated spawn result. All 65 repository
tests pass in `.cache/evidence/native-spawn-hooks-build/unittest.json`.

The accepted immutable 29-file provider is
`.cache/large/native-spawn-hooks-provider-v7/snapshot.json`, SHA-256
`2c60f01dc0baffd21c6b98ed7d1639944ba223b2ccef04648223d7e05bf8d3d4`.
All 18 component gates pass on server PID 1335 without restart. BANK lifetime
then returns all 111 created values to zero live values on that same server:
`.cache/evidence/native-spawn-hooks-acceptance/bank-voucher-lifetime/verification.json`.
The freeze command and complete file-hash/read-only verification are recorded
in that acceptance directory.

Its live owned prefix is `/mnt/DATA/xsim-linux-cache/native-spawn-hooks-prefix`
in `xsim-native-aux`, with `ios26-spawn-hooks-overlay`. Server, loader and
simulator bridge are byte-identical to accepted v6; the owned kernel/adapter
artifacts change. All provider binaries match the provisional candidate v7
already installed by bootstrap, so final acceptance does not require a new
provider installation or prefix. Earlier accepted snapshots remain immutable.

Bootstrap's exact original retry crosses the former null callback and creates
a genuine `xpcproxy_sim com.apple.runningboardd` child, observed alive for
19 seconds. Later both originals terminate; the reparented child has actual
wait status 134, indicating SIGABRT. Its server remains alive. Evidence:
`.cache/evidence/bootstrap-v7-runningboard/verification.json`. This establishes
original child creation, while RunningBoard main and its service lifecycle,
SpringBoard and an actual iOS application remain unverified.
