## Status
Blocker: Original launchd imports still stall and named IOHID workloop scheduling remains unverified after the accepted v17c manager-priority correction.
Evidence: .cache/evidence/native-manager-priority-v17c/verification.json
Next: Follow bootstrap's actual receive-source trace and display's actual scheduling observations before changing another backend.

## Current owned installation

Only `xsim-native-aux` changed. Use explicit Linux user `root` and
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-manager-priority-v17c-prefix`.
The overlay is `/mnt/DATA/xsim-linux-cache/ios26-manager-priority-v17c-overlay`.
Server PID 15399/starttime 3833517 has SHA-256
`8ee693075c1d97eed3c830a8815a57cddf699a5ffd971928d16f04cdd23eef82`.
No kernel diagnostic or debugger session remains active.

Accepted snapshot:
`.cache/large/native-manager-priority-provider-v17c/snapshot.json`, SHA-256
`d82a072f5c0109ba2ec3cfdb6682c7c91d546680299b127cafe76e0193225f3d`.
All 232 payloads are read-only and pass `tools/verify_snapshot.py`.
Production bytes exactly equal the already shared provisional snapshot
`5137eceaa30a91444139f3199348bf64009acdc993c8d95681dc9e9655c21f3f`.
Final acceptance adds metadata and evidence only. Owners already on that
provisional set should reuse their prefix and installed providers.

Compared with v16, changed production files are `libsystem_kernel.dylib`
SHA `b41b43895d96e1ef758936cdadd2efa27aea67f211552e81299707edd63b2aae`,
host `libxsim_kernel.dylib`
SHA `fde8f5b696fe8bb52d3a855023a764d67a996dffaaf2e0d42a0d53bcf5e1bf6a`,
and simulator `libxsim_kernel_sim.dylib`
SHA `92d0203e7b40ca73439b1adcaff9b9b013b6dea6109880e1a1a489db8b274013`.
The server, loader, pthread/platform providers and simulator kernel bridge
retain their v16 bytes. Original Apple files were never changed.

`xsim-native` was untouched. Its recorded accepted prefix/overlay remains
`native-memory-copy-fixed-prefix` / `ios26-partial-copy-overlay`, with server
SHA `55de1b8cf774fc05606434d8cec16662a79a0b5bc9770bf6648e4f6aeeeae64c`.
Its current PID was not remeasured. Earlier auxiliary prefixes and immutable
snapshots remain preserved; do not restart them or another owner's domain.

## Acceptance and corrected regressions

All 18 component gates, BANK lifetime with 111 created/released and zero live,
original PROC EXEC/EXIT registration/cancellation/child cleanup, and original
Mach-send registration/notification/cancellation pass on the same server.
The original dead-send callback receives actual data 1. All 83 repository
tests pass. The real manager fixture receives QoS/TSD4 `0x02000000` at actual
Linux nice 12. GUI acceptance remains false.

The event64 engine still owns readiness; a serialized sidecar preserves the
successful registration's QoS. Setup publishes ready only after semaphore
creation and successful thread startup. The actual close export and modern
table callback both reach metadata-aware deletion. Explicit deletion,
one-shot consumption, failed registration and real fd-close/reuse are covered.

Withheld v17 reproduced stale QoS on reused fd4 and exited 19. V17b's table
callback alone still failed because the actual close export bypassed it.
V17c fixes that binding and passes the same real fd-reuse probe. The frozen
eight-thread setup command exits 1 on old v17 after creating all eight threads;
v17c exits 0 with 8589 prepublication rejections, 16 accepted registrations and
cleanup. This is measured concurrent coverage, not every possible schedule.
See `docs/manager-priority-progress.md` and the retained failing evidence in
`.cache/evidence/native-manager-priority-v17b/`.

## Independent owner results and remaining work

Display independently passes the original SFB reuse fence and normal client
CF cleanup on these same production bytes. Original CoreAnimation's 256 pixels
match the Qt payload and PNG; sender audit provenance is retained. The server
survives. Its IOSurface host ends as a SIGTERM zombie, so full host reaping is
unproved. Evidence is `.cache/evidence/display-v17c-original-sfb-provenance/`.

Bootstrap's original launchd logging worker blocks sending 215 bytes from fd10
to fd7 in that same original process. Both imports remain unfinished. The
owner is tracing receive registration/delivery. The active manager thread
still makes real dserver calls; the import RPC and causal link remain unproved.
Original unload/server survival does not establish full daemon cleanup.
Distnoted remains a survivor. The v16 retired-parent guard branch was never
observed, even though its actual unload crash no longer reproduced.

Display's independent HID fault remains separate. Original named-workloop
create requests actual priority 63/policy 2, then its private fallback worker
reaches a serial-drain dereference of the legitimate anonymous TSD27 sentinel
-4. Source/disassembly suggest missing scheduling translation in the loader,
but actual incoming flags and Linux thread policy still need measurement.
Do not substitute a guessed workloop pointer or fabricate scheduling success.

Original liblaunch_sim fileport_makeport syscall 4158 also lacks its real
fd-to-Mach capability backend. No implementation began. The fd=-1 alternative
skips that call but does not complete the original launch RPC.

Bootstrap is the sole committer on main. Never push. Preserve the source and
progress work of other owners. Use frozen snapshots for every handoff.
