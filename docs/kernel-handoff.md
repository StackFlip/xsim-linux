## Status
Blocker: Default-workqueue delivery loses the actual manager QoS request and services it with TSD4=0x8ff, so original Mach-send source registration remains absent.
Evidence: .cache/evidence/native-manager-priority-baseline-v16/verification.json
Next: Preserve the actual registered request and supported service priority, then pass the frozen priority fixture and original Mach-send lifecycle on a new provider.

## Astra checkpoint

Root requested this model handoff after the bounded measurements. No new
implementation or installation started afterward. All exec, GDB and diagnostic
sessions are complete. No tool restriction occurred. Original Apple files and
other owners' environments remain unchanged. Bootstrap is the sole committer.

The live owned environment is `xsim-native-aux`, explicit user `root` and
DPREFIX `/mnt/DATA/xsim-linux-cache/native-late-checkin-v16-prefix`.
Overlay is `/mnt/DATA/xsim-linux-cache/ios26-public-queue-v15b-overlay`.
Server container PID 13537 has Linux starttime 3337363 and SHA-256
`8ee693075c1d97eed3c830a8815a57cddf699a5ffd971928d16f04cdd23eef82`.
The frozen installed set is
`.cache/large/native-late-checkin-provider-v16-provisional/snapshot.json`, SHA
`08c9b08aea1be1e29895e1798ec38abb6bde03b2327b2b3d46aeec611eb1f231`.
Its 158 read-only files pass `python3 tools/verify_snapshot.py` preflight.
Its provisional manifest has not been replaced by a final accepted snapshot.

`xsim-native` was untouched. Its recorded accepted prefix/overlay is
`native-memory-copy-fixed-prefix` / `ios26-partial-copy-overlay`, server SHA
`55de1b8cf774fc05606434d8cec16662a79a0b5bc9770bf6648e4f6aeeeae64c`.
That container's current PID was not remeasured. Preserved accepted auxiliary
v14 is `native-process-events-v14f-prefix` / `ios26-process-events-overlay`.
Do not restart any preserved or other-owner environment.

## Completed checks

All 18 regression gates pass without restarting server 13537 in
`.cache/evidence/native-queue-checkin-regression-v16/summary.json`.
The same directory's BANK lifetime passes 111 created, 111 released, 0 live.
Original platform 7 PROC EXEC/EXIT, registration, cancellation and child cleanup
pass in `.cache/evidence/native-queue-checkin-process-source-v16/sim-dispatch.json`.
The final repository run passes 81 tests in
`.cache/evidence/native-queue-checkin-unit-final.json` and its stderr file.

Fresh Darling initialization, host Mach payload, and real host/platform 7 queue
ownership/delivery/close pass. Display independently repeats original
IOSurface/CALayer/SFB diagnostic pixels and actual sender/Qt provenance,
without the prior host map_lookup crash. Its fence still times out. See
`.cache/evidence/display-v15b-original-sfb-provenance/independent-frame-verification.json`.

The lifecycle patch passes fresh setup and ordinary real child Checkin/wait.
Bootstrap repeats the same five original core jobs and unload now survives
without server SIGSEGV. Distnoted remains alive, so full cleanup is false.
Its observer did not see the parent-dead guard branch. Preserve that limit.
Evidence is `.cache/evidence/bootstrap-core-v16-replay`,
`bootstrap-core-v16-workers` and `bootstrap-core-v16-distnoted/verification.json`.
The original distnoted reaches CFRunLoopRun. No GUI acceptance is proved.

## Remaining priority boundary

Hardware source observation in
`.cache/evidence/native-mach-send-observer-v16-complete2/verification.json`
captures actual WORKQ USER registration with QoS 0x02000000 / udata -8, actual
Mach receive flags 0x385 / fflags 0x0700080e / QoS 0x83ffffff, then NOTE_TRIGGER.
It does not prove original callback entry. Earlier observer attempts are
retained with their actual timeout or missing-container-Python failures.

The original `__dispatch_kevent_worker_thread` at text offset 0x14b57 tests TSD4 bit 25
before draining its manager queue. Filtered original instructions and image
hash are in `native-mach-send-observer-v16-complete2/callback-disassembly.json`.
Original libdispatch SHA is
`c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459`, UUID
`8948e8b2e9bf3980a7bff8ce51b8768d`.

The frozen platform 7 diagnostic in
`.cache/large/native-manager-priority-probe-v17/snapshot.json` registers the
same genuine manager USER request and triggers it. On the installed v16 set
its actual callback observes QoS 0 and TSD4=0x8ff, Linux nice 12, then exits 6.
This proves both losses and corrects the earlier hypothesis that TSD4 was 0.
Exact command, outputs, elapsed, provider and original libc hashes are in
the status evidence above. Source is `native/workqueue_manager_priority_probe.c`.

`native/workqueue.c` converts through event64, which has no QoS field, and
the default manager never installs the actual requested service priority.
Named workloops already retain their request metadata. Preserve actual
registration and modification/error-receipt semantics in the next fix.
Use supported scheduling backed by the real request. Do not assign an
arbitrary workloop pointer or dereference the legitimate anonymous handle -4.
First pass the frozen priority diagnostic, then unchanged original Mach-send
registration, real notification, cancellation and cleanup.

## Commit and snapshot scope

Main `d733f6e` already records queue routing and late-checkin sources/notes.
The only new pending implementation source is
`native/workqueue_manager_priority_probe.c`. Ask bootstrap to commit it with
this handoff and the status refinements. Do not commit, discard or reset source.
The current workqueue source matches measured v15b source SHA
`901aaea52881c0551488b2569e6eea3f8c359120079ae28b2ee0ab5f0f3400d8`.
Unbuilt extra diagnostic prints were removed before handoff; coherence is
recorded in `.cache/evidence/native-public-queue-source-coherence.json`.

Preserved immutable snapshots under `.cache/large` are:

| Snapshot | SHA-256 |
| --- | --- |
| native-process-events-provider-v14, accepted prior baseline | a90f98bdaf1cba5e486fb64316cb73a25e85293445f560a56463cf22fd425c70 |
| native-queue-routing-provider-v15b-handoff, 149 identical payloads and corrected preservation metadata | 637fb4292b0ee1a2698119646f7b0021749943b7794d372acb0a9e262b8e4e20 |
| native-late-checkin-source-v16, source-only | 1fa2574517dea6e8a5cbda7646236396cf3ad444059b811e9f75aeab9d531265 |
| native-late-checkin-server-candidate-v16, server-only delta | b4b5ad85d450277565267e6e253bdd5a0f4bd5b0d0d40ed224d5d77dc3f17482 |
| native-late-checkin-provider-v16-provisional, active coherent set | 08c9b08aea1be1e29895e1798ec38abb6bde03b2327b2b3d46aeec611eb1f231 |

Use the shared read-only release CLI before every future handoff. A final
accepted snapshot incorporating completed regression/BANK evidence is pending.

Original liblaunch_sim also reaches removed LKM call 4158, fileport_makeport.
The real fd-to-Mach capability backend/release is absent. Bootstrap's fd=-1
alternative skips it but its original launch RPC still waits. No fileport
implementation started. Current priority work is separate from that limit.

Bootstrap's later static review identifies the captured original launchd
worker return PC 0x100038d69 as the logging call after `__os_log_simple_send`
at 0x100038d64, with caller 0x10003875c. That worker has not been identified
as the import RPC. Manager QoS loss is independently measured for the missing
Mach-send callback; its relationship to the import stall remains unproved.
