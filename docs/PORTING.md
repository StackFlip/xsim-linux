# Direct Linux Simulator port

The goal is a real Apple iOS Simulator runtime executing as Linux processes,
with its screen and input connected to a Linux GUI. The user accepts any actual
Apple Simulator version and prefers Qt or Rust for the display bridge. A macOS
VM and a drawn imitation of the iOS screen do not satisfy the goal.

## Verified state on 2026-10-13

The Intel host can read the supplied Xcode 26.6 and iOS 26.5 universal archives.
Xcode 27's supplied host executables have no Intel slice. The working path uses
Darling's Mach-O loader and userspace Mach kernel, with the original Apple
runtime mounted read-only through APFS FUSE.

| Step | Evidence | What it proves |
| --- | --- | --- |
| Archive access | `tools/extract_xcode.py`, archive tests, `.cache/large/xcode26` | Selective extraction with packed-content checksum validation and hard-link handling. |
| Darwin process execution | `.cache/evidence/darling-shell.json` | Darling runs a real Darwin command-line process on Linux. |
| dyld_sim handoff | `.cache/evidence/ios26-truncate-signature-adapter.json` | Apple's dyld_sim advances past file-signature registration and starts loading actual iOS libraries. |
| Event-link server initialization | `native/patches/darlingserver-eventlink-init.patch`, `.cache/evidence/eventlink-lifecycle.txt` | Valid creation no longer crashes the server. Create, associate, disassociate and destroy return their expected kernel results. |
| Event-link signal/wait | `native/patches/darlingserver-eventlink-traps.patch`, `.cache/evidence/eventlink-lifecycle-traps-v3.txt` | The private MIG transport runs the real XNU operations. Signal and wait succeed with an observed count of 1, followed by port cleanup. |
| Isolated kernel-server rebuild | `.cache/large/native-server-rebuild/build-provenance.json`, `.cache/evidence/native-server-reproduction.log` | The recorded patch builds against the pinned official sources in an independent Linux builder container. |
| Mach message ABI and vouchers | `.cache/evidence/mach-msg2-roundtrip.txt`, `.cache/evidence/voucher-clear-callback.txt` | Real scalar/vector message payloads return intact; voucher clearing reaches the registered callback. |
| Work-interval instance state | `.cache/evidence/work-interval-installed-kernel.txt`, [module notes](work-interval-progress.md) | Original kernel exports now allocate real metadata and preserve full-width setters. Unsupported scheduling returns errno 45. |
| pthread and platform adapters | `.cache/evidence/pthread-compat-installed.txt`, [kernel notes](native-kernel-progress.md) | A registered workgroup callback creates and joins a real Darwin pthread. Yield forwards to Linux; cooperative workqueues remain unsupported. |
| Supplied libSystem spawn callbacks | `.cache/evidence/native-spawn-hooks-acceptance/summary.json`, `.cache/evidence/native-spawn-hooks-acceptance/posix-spawn.json`, `.cache/evidence/native-spawn-hooks-acceptance/bank-voucher-lifetime/verification.json`, `.cache/evidence/bootstrap-v7-runningboard/warm/` | Accepted frozen v7 (snapshot SHA `2c60f01d`) observes the genuine libc initializer and forwards its supplied version2 prepare/parent/child hooks with documented flag1. Real public spawn/spawnp, fd actions, multithreaded exec, failure errno, spawn client-atfork suppression and ordinary-fork callbacks pass. All18 gates plus BANK lifetime pass on one server. Original launchd_sim now creates mapped unchanged xpcproxy_sim children for RunningBoard and distnoted; their later SIGABRT leaves both service mains/lifecycles unverified. |
| Spawn kqueue fork lifecycle | `.cache/large/native-kqueue-spawn-provider-v10/snapshot.json`, `.cache/evidence/native-kqueue-spawn-abi-regression/summary.json`, `.cache/evidence/native-kqueue-spawn-abi-regression/bank-voucher-lifetime/verification.json`, `.cache/evidence/native-kqueue-fork/abi-layout-verification.json`, `.cache/evidence/bootstrap-v10-abi-core/verification.json`, [fork notes](kqueue-spawn-progress.md) | Accepted frozen v10 (snapshot SHA `de7a968d`, 65 read-only files) closes inherited queue descriptors and aliases in the spawn child before real fd actions and exec, while preserving queued and in-flight parent events. The creation/publication barrier also covers failure cleanup. Tail bookkeeping preserves every existing structure offset. All 18 component gates and BANK 111 created/released with zero live pass on server 6186; 67 repository tests pass. Bootstrap independently executes unchanged xpcproxy_sim with identical provider bytes, then captures dyld SIGABRT on missing posix_spawnattr_setdataless_iopolicy_np. No original daemon main or lifecycle is proved. |
| Filesystem adapters | `.cache/evidence/filesystem-installed.txt` | Real directory-relative FIFO/node operations work; authenticated-open data protection reports unsupported. |
| Distinct credentials and short-BSD metadata | `.cache/evidence/native-proc-credentials-regression-corrected/summary.json`, `.cache/evidence/native-proc-credentials-regression-corrected/bank-voucher-lifetime-corrected/verification.json`, `.cache/evidence/native-proc-credentials-install/public-lifecycle-linux-leader-proof.json`, `.cache/evidence/native-proc-credentials-install/public-lifecycle-simulator-linux-leader-proof.json`, [credential notes](credentials-progress.md) | Accepted frozen v8 (snapshot SHA `33b53528`, 46 read-only files) initializes parentless tasks from actual Linux real/effective/saved UID/GID and preserves distinct Darwin credentials across fork/exec with truthful permission failures. Public host/platform-7 transitions, saved-ID exec reset and permanent privilege drop pass; privileged actors use genuine Linux root with no sudo exception. Actual target short-BSD returns64 bytes and status3 while its Linux leader is Z and a worker survives. All18 regressions plus BANK221 created/released, zero live, pass on one server3033. Host libc setreuid is a legacy shim; syscall126 verifies that backend. Original core service lifecycle and GUI acceptance remain unverified. |
| Original iOS executable main | `.cache/evidence/ios26-truncate-main-proof.json`, `.cache/evidence/bootstrap-truncate-main-proof.json` | Apple's unchanged truncate exits zero and grows a real file from 19 to 4,097 bytes, repeated in the isolated bootstrap container. |
| Simulator workqueue/kqueue | `.cache/evidence/workqueue-simulator-provider.txt` | Original Apple libc remains loaded while real workers deliver maintenance scheduling, pipe and intact Mach-message events. That bounded proof advertises 0x50 and does not cover named workloops. |
| Named workloop baseline | `.cache/evidence/workloop-installed-simulator-provider.json`, [workloop notes](workloop-progress.md) | Installed public platform7 kevent_id delivers actual keyed callbacks, pipe and Mach payloads, debounce and sync wait/wake. Modern bound-servicer data/poll behavior is being extended. Cooperative scheduling and turnstile IPC remain unsupported. |
| Auxiliary Mach transport | `.cache/evidence/native-aux-timer-acceptance/summary.json`, `.cache/evidence/original-calayer-v6/verification.json`, [aux notes](mach-aux-progress.md) | Nonempty modern auxiliary vectors and complete required-size metadata pass with the real queued message on server `7e40f702`, frozen as `native-aux-provider-v6` (snapshot SHA `28394753`). All seventeen component gates and BANK lifetime pass on one live server. The unchanged original CALayer diagnostic now renders into an actual bitmap and sends all256 pixels to Qt with zero mismatches. SpringBoard, an iOS app and GUI boot remain unverified. |
| Preallocated Mach timers | `.cache/evidence/native-aux-timer-allocator/verification.json`, `.cache/evidence/native-aux-timer-acceptance/summary.json`, `.cache/evidence/original-calayer-v6/verification.json` | V6 restores the original preallocation capacity after auxiliary metadata enlarged ipc_kmsg. Real timer creation, expiration, cancellation and destruction pass alongside the complete provider regression. The original CALayer diagnostic crosses the prior timer assertion and completes normal rendering and cleanup; no Simulator screen is claimed. |
| Boot-argument property | `.cache/evidence/bootargs3-installed-simulator.json`, `bootargs3-registry-installed-simulator.json` | Actual Apple libc resolves the emulation-owned numeric property and reads a truthful NUL-terminated empty Darwin boot-argument string; buffer/errors and original properties pass. |
| BANK routing lifetime | `.cache/evidence/bank-voucher-lifetime/verification.json`, [BANK notes](bank-voucher-progress.md) | Genuine voucher recipes preserve actual donor/recipient task identity; abandoned ports and departed-donor survivor references all release in one live server. Accounting/persona remain unsupported. |
| Original bootstrap main | `.cache/evidence/bootstrap-launchd-sim-main-proof.json`, `.cache/evidence/bootstrap-v6-local-host/verification.json`, [bootstrap progress](bootstrap-progress.md) | Original trampoline parent check-in succeeds and original launchd_sim reaches its actual main. On v6, its original child and same-server frozen host listeners remain alive for a bounded observation exceeding 12 minutes; actual endpoint requests complete. Original daemon startup and full bootstrap completion remain unverified. |
| Host endpoint registration | `.cache/evidence/bootstrap-v8-managed-host/verification.json`, `.cache/evidence/bootstrap-v8-managed-host/original-forwarded.log`, `.cache/evidence/bootstrap-v8-managed-host/original-endpoint.log` | Genuine root accepted v8 runs unchanged liblaunch_sim and launchd_sim. Original register/find/unregister and actual returned-right delivery pass. All three frozen managed v2a services resolve through the original child's returned context with the same rights as direct lookup; endpoint and context refs restore. Focused forwarding exits 0. The retained initial combined probe exits10 solely because its separate bootstrap_register(name,NULL) self-registration cleanup returns1103. |
| Original System and user import | `.cache/evidence/bootstrap-v5-system-only/verification.json`, `.cache/evidence/bootstrap-v7-runningboard/warm/launchd.log` | Both genuine System and iOSUser import phases finish on the v7 warm core retry. Error134 rejects the opposite session's jobs as expected. Earlier v5 on-demand import also passed. This establishes domain import, not an original daemon lifecycle. |
| Dataless spawn attributes and I/O policy | `.cache/large/native-spawnattr-iopolicy-provider-v13/snapshot.json`, `.cache/evidence/native-spawnattr-iopolicy-regression/summary.json`, [attribute notes](spawnattr-progress.md) | Accepted frozen v13 (SHA `b0d52d47`, 118 read-only files) provides real dataless attribute storage while preserving the pinned object layout. Unknown policies reject with EINVAL22 and explicit unsupported process policies with ENOTSUP45 before spawn; direct I/O-policy GET/SET also return truthful errno45 with thread-local checks. Original security-transition resolution remains intact. Host/platform7, default-spawn and SETEXEC checks pass, as do all18 gates and BANK111/111/0 on server9401; 68 tests pass. Original xpcproxy crosses the missing binding, but its requested policy remains unobserved. |
| Original core job scheduling and daemon main | `.cache/large/bootstrap-core-v14-capture/snapshot.json`, `.cache/evidence/bootstrap-core-v14-survivors/main-verification.json`, [bootstrap progress](bootstrap-progress.md) | On accepted v14 production bytes, unchanged RunningBoard and distnoted reach their actual main functions. Original SHA/UUID identities and 336 live main bytes match; actual frame returns are0x10000084a and0x10000369a. Both original executable maps replace xpcproxy. System/iOSUser imports remain unfinished during 90 seconds. Original unload exits 0 after 20.28 seconds, but server 51 receives SIGSEGV/wait 139 and daemon/host survivors remain. The container is not OOM-killed; no dump is recovered. Service lifecycle and clean shutdown remain false. Frozen capture SHA `5f9c41a4` preserves exact reproduction inputs. |
| Process events and actual stale receipts | `.cache/large/native-process-events-provider-v14/snapshot.json`, `.cache/evidence/native-process-events-acceptance/verification.json`, [process notes](process-events-progress.md) | Accepted v14 SHA `a90f98bd` contains137 read-only files with production bytes identical to provisional v14f. Workqueue/workloop modules call their linked engine directly. Real child exec/death and original Simulator libdispatch registration/event/cancel callbacks plus actual wait/reaping pass. Actual ESTALE70 reaches the registered callback, which retries deletion and cleans the manager. Supported EXIT/FORK/EXEC use real process channels; unsupported exit status/details return45 and absent PID returns3. All18 regressions and BANK111/111/0 pass on server11992;74 tests pass. Original daemon lifecycle, muxed Mach-send source and GUI remain unverified; bootstrap separately verifies RunningBoard/distnoted main. |
| Accepted process-event bootstrap installation | `.cache/evidence/bootstrap-process-events-v14f-install/verification.json`, `.cache/evidence/bootstrap-process-events-v14f-install/accepted-equivalence.json`, [bootstrap progress](bootstrap-progress.md) | All nine installed production hashes equal accepted v14 SHA `a90f98bd`, identical to provisional v14f SHA `293bcec2`. Only host/simulator xsim adapters differ from v13; the same owned prefix is reused. Unchanged original truncate exits 0 in 21.92 seconds and grows 19 to 4097 bytes. Original core mains are verified separately; installation does not establish a GUI result. |
| Retired-parent unload crash and server evidence | `.cache/large/bootstrap-core-v14-unload-capture/snapshot.json`, `.cache/evidence/bootstrap-core-v14-unload-trace/core-parent.stdout`, [bootstrap progress](bootstrap-progress.md) | Frozen capture SHA `64ffdda9` contains the real server core and exact accepted ELF. A live child check-in after original launchd_sim parent death calls dtape_semaphore_up(NULL), SIGSEGV at0x8. The parent dead flag is true and its task/fork semaphore are null. Original unload still returns zero; server survival and clean shutdown fail. The runner records raw server stat/status and attributes zombie wait139/signal11 only to the original PID/starttime. The serialized lifecycle correction is pending kernel acceptance. |
| Bounded bootstrap launch and host rendezvous | `tools/run_simulator_bootstrap.py`, `.cache/large/bootstrap-host-rendezvous-v13-capture/snapshot.json`, `.cache/large/bootstrap-on-demand-rendezvous-v13-capture/snapshot.json`, [capture plan](simulator-acceptance-capture.md) | Preflight verifies immutable snapshots, installed provider/Apple hashes, staged plist modes and the owned live server. Qt starts before SFB and its lifetime is recorded. Original on-demand bootstrap imports both domains; unchanged liblaunch_sim registers/finds/unregisters all four real host/context rights. The first20-second unload expires; a120-second container bound permits subsequent original unload 0 after20.25 seconds, runtime/host absence and Qt reaping on unchanged server57. Genuine modern-libxpc child initializer, core daemon main and all four GUI acceptance checks remain unverified. |
| Provisional v16 canonical rendezvous and cleanup | `.cache/large/bootstrap-v16-rendezvous-capture/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen39-file capture SHA `7e0bd7b9` verifies actual canonical registration/find/unregistration and all three current managed service rights with combined provisional provider `08c9b08a`. Original on-demand unload0 completes in20.38 seconds, same server51/starttime survives, runtime/host absence and Qt reaping pass. Original spawn diagnostic exits1 in unsupported fileport_makeport4158 before spawn returns; child logs are empty. Positive initializer, original UI and combined kernel acceptance remain pending. |
| V16 five-job unload survival | `.cache/evidence/bootstrap-core-v16-replay/verification.json`, `.cache/evidence/bootstrap-core-v16-distnoted/verification.json`, `.cache/evidence/bootstrap-v16-owner-checkpoint/verification.json` | Combined provisional provider `08c9b08a` repeats the five original core jobs. System/iOSUser imports remain unfinished during 90 seconds. Original unload completes, managed hosts exit, Qt is reaped and server51/starttime3388333 survives with ELF `8ee69307`. Unchanged distnoted reaches CFRunLoopRun and remains alive after unload, so full cleanup fails. The captured launchd worker waits in original __os_log_simple_send; manager-priority causality is unverified. All GUI acceptance checks remain false. |
| V17c core startup and logging receiver wait | `.cache/large/bootstrap-core-v17-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | All nine installed production hashes from provisional `5137ecea` equal accepted v17c `d82a072f`; original truncate exits0 and grows19 to4097. Fresh original launchd main starts both imports, but neither finishes in120 seconds. A30-second post-main trace captures a215-byte logging send blocked from socket inode3670581 to peer3667805; the live fd-holder scan finds both endpoints in launchd193. Receiver registration and queue state remain unmeasured. Original unload completes and server51/start3855179 survives; distnoted357 remains, so full cleanup and all GUI acceptance checks remain false. Frozen122-file capture SHA `acae0f4d` preserves the result. |
| Original logd and named READ close/delete | `.cache/large/bootstrap-logd-close-v17-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Adding the original SystemLoggingSocket claimant logd to the five core jobs, then isolating logd alone, still leaves original logd main and imports unverified. Actual launchd READ ADD `0x385` succeeds, actual close(9) notification follows, and matching DELETE `0x186` returns one EV_ERROR receipt/data2. This identifies the retained VANISHED/DISPATCH2 lifecycle boundary; kernel owns the fix. Frozen543-file capture SHA `3c52fe39` passes shared verification. Final minimal run unloads with no original or managed survivors, reaps Qt and preserves server51/start3855179. Earlier distnoted survival and all four UI acceptance limits remain. |
| Named VANISHED/DISPATCH2 close lifecycle | `.cache/large/native-vanished-provider-v18/snapshot.json`, [vanished notes](vanished-progress.md) | Accepted301-file v18 SHA `58015e6f` retains real named notes across descriptor close until the required lifecycle completes. Six lifecycle modes, all18 component gates, original Mach-send and PROC cleanup, manager priority, concurrent setup,83 tests and BANK111/111/0 pass on server16211/start4106963. All nine production hashes equal provisional `1a38b916`. Bootstrap independently observes original READ ADD, actual close and matching DELETE return0, advancing the child to original logd loading; service main/import completion and UI remain unverified. |
| FULLPATH backend and original API lifecycle | `.cache/large/native-fullpath-provider-v19d/snapshot.json`, [FULLPATH notes](fullpath-progress.md) | Accepted402-file v19d SHA `0f38b35b` passes all18 component gates,83 tests,BANK111/111/0 and focused original API namespace/buffer/lifecycle controls. All nine production hashes equal provisional `430c7b9a`; no reinstall is needed. Bootstrap independently verifies actual original FULLPATH request and logd main. Original child Task4 returns success with NULL, causing check-in refusal; that later authority-transfer boundary remains separate. Permission-test limits are recorded in the component notes. |
| Original logd FULLPATH initializer | `.cache/large/bootstrap-v19d-logd-main-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional v19d `430c7b9a` passes independent original API namespace, bounds and lifecycle cases. Actual original logd FULLPATH1036/options0 returns0, then hardware observation records LC_MAIN `0x10000739e`; original process subsequently exits1. Frozen129-file capture SHA `c486d9d9` passes verification. Minimal unload is clean and server survives. Full kernel acceptance was pending; original logd readiness/import completion, six-job full cleanup and GUI acceptance remain unverified. |
| Provisional SETEXEC Task4 actions and rollback | `.cache/large/native-spawn-port-provider-v20d-provisional/snapshot.json`, [spawn action notes](spawn-port-actions-progress.md) | Provisional493-file provider `90c88e47` passes real special-port transfer, explicit NULL, ordered actions, rollback/right-lifetime and concurrent-admission controls, all18 component gates, BANK111/111/0 and83 tests. Ordinary nonempty port actions remain unsupported45. Original integration is held at the host per-user context RPC; no accepted-provider or original logd authority-transfer claim is made. |
| Default-signal source and offline integration | `.cache/large/native-signal-redelivery-source-v2/snapshot.json`, `.cache/large/native-signal-offline-provider-v1c/snapshot.json`, [signal notes](signal-redelivery-progress.md) | Reviewed source `5a378447` uses checked raw Linux TGID/TID and tgkill in default-fatal/stop branches, with no group fallback; failure first attempts exit_group(127) without a write. Offline candidate `a90bb42c`, independently reviewed `b84be5dc`, links host/platform7 adapters and a checked redirect of the original registered handler, sharing the original signal state/converters/restorer. Enabled same-path builds reproduce byte-for-byte; option-off outputs match the committed builder. Full source compilations and 91 tests pass. No provider is installed or executed. Signal return/mask restoration, actual fatal/stop isolation, fork/wait and HID causality remain unverified. Nonzero apptype and SETEXEC Nano/role refusals remain; task/thread policy, AF_UNIX, new VM effects and original UI acceptance stay disabled or unverified. |
| Source-only received-descriptor ownership | `.cache/large/bootstrap-message-receive-source-v30-v2/snapshot.json`, [receive notes](message-receive-progress.md) | Reviewed dormant source `cb90bcff` with independent GO `e9e70130` inventories all successful recvmmsg results before any throwable processing, with ownership separate from malformed raw views. Real local socket/pipe UBSan controls cover allocation failures, batch/truncation cleanup, sender-copy survival and sync-pipe-only outbound transfer; both full pinned translation units and 96 repository tests pass. The inherited empty-outbound null-header expression is fixed. No provider is linked or installed. Server continuation after receive exceptions, full Call validation/interrupted-RPC behavior, lifecycle cleanup and registry/ROOT integration remain unverified or absent. No original runtime or GUI acceptance follows. |
| Source-only retained policy operations | `.cache/large/native-policy-admission-source-v29-v2/snapshot.json`, [admission notes](policy-admission-progress.md) | Dormant source `53fe9883`, independently reviewed `41f58752`, retains exact task/thread identities through post-end publication or rejection, cancels observations before mutation invalidation, and rejects invalid eternal IDs. Controlled production-function tests, four full pinned translation units and 92 repository tests pass. No lifecycle callers, helper lease wiring, ROOT admission or scheduling effects are activated. Existing kernelAsync cleanup allocation failure is fatal; allocation-failure recovery and actual concurrent lifecycle remain unverified. The live v27 UI HOLD remains. |
| Source-only fresh-launch provenance | `.cache/large/bootstrap-fresh-launch-source-v29-v1/snapshot.json`, [fresh-launch notes](fresh-launch-progress.md) | Dormant source `f4a18ce6`, independently reviewed `0660e56d`, checks the held-child gate, retained pidfd/chain identity, bounded initial check-in envelope and one-use loader claim. Production-function controls, three full pinned C++ translation units and 91 tests pass. Only the initial loader stage is established by the source contract; pinned vchroot/dyld/init files do not prove execution. No trusted manifest or registry/ROOT consumer exists. Actual Binding provenance, outer record lock order, collision-atomic publication, lifecycle retirement and dtape retention remain required. No provider integration/runtime or scheduling effects are accepted; initproc and nonzero-policy refusals remain. |
| Source-only main-thread policy helper | `.cache/large/bootstrap-thread-policy-v28-source-candidate-v2/snapshot.json`, [thread policy notes](thread-policy-progress.md) | Dormant helper `7cb67536`, reviewed `81a04df1`, fixes exact getter count, static default/dead semantics, stale-cache invalidation and unique-attempt publication. Isolated controls, both full translation-unit compilations and 90 repository tests pass. Actual bounded main-thread observation preserves SCHED_OTHER/inherited nice; stored LEGACY and USER_INITIATED ceiling do not establish scheduling effects. A real retained-identity lease and lifecycle/policy/scheduler epoch invalidation before mutation and publication remain mandatory. No provider activation or runtime acceptance is claimed; the live v27 HOLD remains. |
| Source-only spawn policy refusal and task state | `.cache/large/native-task-policy-source-v28b/snapshot.json`, [spawn policy notes](spawn-policy-progress.md) | Reviewed dormant v28b `bdc3326d` rejects explicit nonzero apptype with ENOTSUP 45 before action reads, Mach references or backend delegation. Task provenance distinguishes requested/effective knowledge and implemented effects; selected XNU inheritance, category/default/count/reference semantics and transient exec-copy publication pass local controls. Full task/process translation units compile and 90 repository tests pass; independent review `b5660d42` approves this source scope. No provider is linked, installed or activated. ROOT, scheduling capabilities and leases remain unavailable; Daemon policy and role/Nano transactions remain unimplemented; actual UI acceptance remains unverified. The live v27 HOLD is unchanged. |
| Combined ctl/core, Task 4 send policy and interrupted fork wait | `.cache/large/native-task-special-provider-v27c-diagnostic/snapshot.json`, `.cache/evidence/native-task-special-v27/verification.json`, [kernel notes](native-kernel-progress.md) | Diagnostic/provisional v27c SHA `5886e9fb` contains 3,617 read-only payloads and the same ten production files as tested `307c9939`. Guarded receive/movable send Task 4 messages, successful/failed SETEXEC and actual send-immovable rejection 17 pass. Nano/nonzero-role SETEXEC returns 45 before mutation. Genuine interrupted fork wait returns -4; withholding actual child check-in prevents parent completion until arrival, then WATCHPORTS bind/claim/exec succeeds. Five finite original-libc exec repetitions, integrated ctl scheduler/fork controls, same-server all 18, BANK 111/111/0 and 88 tests pass. Prior v26 EPERM remains unexplained. WATCHPORTS evidence covers authority/lifetime mechanics, not daemon-interactive donor/receiver/main-thread QoS policy, which remains unimplemented and untracked. **HOLD for actual UI staging:** known ignored DAEMON_INTERACTIVE policy requires genuine implementation or truthful refusal before mutation. No Nano/role implementation, AF_UNIX, VM mapping or original UI/GUI acceptance is established. |
| Original six-job UI Task 4 failure and cleanup | `.cache/large/bootstrap-ui-v24b-port-flags-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 145-file capture `bcca1414` on reviewed v24b `cfbdcf8d` repeats actual SpringBoard SEND retain success, NULL prior Task 4 and Task 4 set failure 17. Guarded server inspection proves the rejected port has immovable receive 1, immovable send 0, guarded/strict flags, active plain type and no kobject. This confirms the old receive-or-send rejection differs from current XNU send-only immovability semantics; kernel correction and original replay are pending. The run exits 0 in 195.48 seconds, unloads without original/managed survivors, reaps Qt and preserves server 57/start 1186992. RunningBoard ENOTSUP 45 and all target-main/frame/GUI limits remain. |
| Original anonymous VM allocation boundary | `.cache/large/bootstrap-memory-entry-v24b-warm-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen 175-file capture `e488211a` on reviewed v24b `cfbdcf8d` observes original logd Task 4, main, check-in and real UUID success. It then traps at original VM 0x1000103c6 with result 46 from a different anonymous mach_vm_map call, size 0x40000/object 0/flags 0x4e000001. The optional cache make-entry site is unhit, so its runtime fallback remains unverified. Normal unload now leaves no original/managed survivors, reaps Qt and preserves server 57/start 1186992. The six-job UI set is staged without making optional logd sharing a prerequisite. Readiness and GUI acceptance remain false. |
| Truthful memory-entry errors | `.cache/large/native-memory-entry-errors-provider-v24b-provisional/snapshot.json`, `.cache/large/native-memory-entry-errors-v24-review-v1b/snapshot.json`, [memory-entry notes](memory-entry-progress.md) | Reviewed provisional v24b `cfbdcf8d` changes only the server from v23b. Actual make-entry and fixed/anywhere map requests return KERN_NOT_SUPPORTED 46; public output sentinels and all 56216 source bytes remain unchanged. A subsequent genuine Mach allocate/destroy succeeds, and server 2211/start 1059794 survives all 18 regressions, BANK 111/111/0 and 88 repository tests. No named object, mapping or genuine shared-memory backend is implemented. Original logd's static error branch logs and returns without an unconditional trap; actual fallback behavior remains unverified. |
| Original UUID passage and memory-entry boundary | `.cache/large/bootstrap-bootsessionuuid-original-capture-v2/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Independently installed v23b `061624c3` records five actual original logd watches, paired check-in success and original libtrace UUID return 0 with the actual Linux boot ID and length 37. Frozen 124-file capture `9fcd5a6e` preserves the later real MIG 4817 request: size 56216, target 259, parent 0, permission 0x400001 and an unlinked read-only private file mapping. The server aborts on unsafe `_mach_make_memory_entry`, wait 134; original parent/logd survive and normal unload fails. Only explicit owned-container recovery clears them. Sustained readiness and all four acceptance checks remain false. |
| Original system-logger pathname | `.cache/large/bootstrap-system-logger-socket-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen `509fe55d` proves silent expanded AF_UNIX truncation to 103 bytes and a stale socket inode that full guest unlink misses. Original v23b bind returns 0, but its reused configuration again returns EADDRINUSE 48. Pinned prior-node removal was recovery only; full pathname mapping and genuine unlink/rebind lifecycle remain pending. |
| Real boot-session UUID backend | `.cache/large/native-bootsessionuuid-provider-v23b-provisional/snapshot.json`, [watchports notes](watchports-progress.md) | Frozen 1,426-file provisional v23b `061624c3` preserves tested candidate `1e268440` production bytes and changes only two adapters from v22d. The read-only kern.bootsessionuuid property uses actual Linux kernel boot_id and passes original libc/public/raw/numeric, fork/exec/error controls, all 18 component regressions, BANK 111/111/0 and 88 repository tests. Existing five-watch spawn also passes. Original libtrace UUID passage now passes independently; later memory-entry abort prevents sustained service readiness. |
| Public boot-session UUID contract | `.cache/large/bootstrap-bootsessionuuid-public-verification-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Frozen public fixture `d84d4a85` passes original platform 7 libc and host ABI on provisional candidate `1e268440`. Name2oid/public/numeric/raw agreement, exact 37-byte string, short-buffer atomicity, EFAULT/EPERM, fork and exec consistency match externally recorded actual Linux boot_id. Independent verification `eb144dd7` pins fixture/candidate hashes and actual host/container boot-ID reads. Independent original logd UUID passage now passes; its later memory-entry request aborts the server. |
| Original WATCHPORTS ownership and logd check-in | `.cache/large/bootstrap-watchports-v22d-checkin-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Same provisional v22d `fe214248`: actual server registry shows five real watches on original logd ns173/Linux1164. Hardware observation records Task 4 return 0/port 1799, original main, and paired com.apple.logd check-in return 0/port 4871. It then traps in original libtrace at VM 0x18a81 because kern.bootsessionuuid fails with ENOENT. Frozen 146-file capture `558ec7f7` passes verification. Minimal unload leaves no original/managed survivors and preserves server 39/start 715210; reused configuration logs system-logger socket EADDRINUSE, so filesystem cleanup remains limited. Service readiness, full imports and GUI acceptance remain unverified. |
| Original WATCHPORTS Task 4 transfer | `.cache/large/bootstrap-watchports-v22d-original-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Independently installed provisional v22d `fe214248` maps untouched original logd PID 331/start 727682. Hardware observation at verified original libxpc bytes records managed Task 4 return 0/port 1799. Main/check-in breakpoints do not fire during the 70-second window; blocked RPC identity, import completion and service readiness remain unverified. Frozen 138-file capture `84aaab17` passes verification. Minimal unload leaves no original/managed survivors, reaps Qt and preserves server 39/start 715210. Full UI cleanup and all four acceptance checks remain unverified. |
| Scoped WATCHPORTS kernel gate | `.cache/large/native-watchports-provider-v22d-provisional/snapshot.json`, [watchports notes](watchports-progress.md) | Frozen 1,290-file provisional v22d `fe214248` preserves the ten production hashes tested in v22c `575e57c6`, including host launchd. Real watch lifetime and authenticated parent/child transactions pass eleven public controls, five admission controls, authentication, EINTR/EFAULT and three allocation-failure cleanup controls, all 18 regressions, BANK delta 111/111/0 (final 219/219/0), and 86 repository tests. Scheduling matches XNU prioritize_launch=0. Original five-watch, Task 4 and logd check-in integration passes in capture `558ec7f7`; full provider acceptance and service readiness remain pending. |
| Public WATCHPORTS lifetime controls | `.cache/large/bootstrap-watchports-public-verification-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional candidate `575e57c6` passes eleven public platform 7 spawn controls: five watches, null/dead/duplicate/invalid names, exec transfer, fork noninheritance, requested SIGDEF, failed-exec preservation, replacement, receive-right destruction and queued receive-right movement. Independent verification `d67327a7` pins each executed fixture and actual child pipe report validation. Parent Task 4 stays unchanged and transactions return to zero. Separate admission verification `9e57e906` adds five passing controls for unsupported apptype/flags/QoS, mixed actions and rejection of binding another transaction to an already watched child. Current v1f adds report logging and is build-verified only. Kernel regression gates and original five-watch/Task 4/check-in integration pass; sustained service readiness remains pending. |
| Original launchd WATCHPORTS spawn boundary | `.cache/large/bootstrap-v21b-original-watch-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Actual original launchd1208 calls xpcproxy_sim spawn with flags0x400c,184-byte attributes and five type3 watch actions. Frozen offline contract `22617971` decodes apptype0x400/Interactive: the adaptive assertion branch is not selected. The October14 scope decision selects real watch lifetime with XNU prioritize_launch=0 scheduling; scheduler donation is a separate gate. The first adjacent same-thread entry/return pair returns-45; later shared-dispatcher return hits are excluded from spawn claims. Frozen121-file capture `1d7e0ec7` passes verification. Original unload leaves no runtime/host survivors and preserves server39/start4986687. A genuine watch backend is required; original logd readiness and coherent acceptance remain pending. |
| Explicit host importance-watch capability | `.cache/large/bootstrap-host-launchd-provider-v21b-provisional/snapshot.json`, `.cache/large/bootstrap-v21b-host-context-capture-v1/snapshot.json` | Pinned Darling host `cedfb834` omits only optional watch-right acquisition/action construction through an explicit unavailable capability; kernel type3 remains unsupported45. Reviewed provisional10-file composition `6cc4374a` keeps all native9 bytes unchanged. Actual host context/submission and original minimal load/unload pass existing bounds, server39/start4986687 survives and no runtime/host survivors remain. Original logd does not map during120 seconds; Task4/check-in and coherent acceptance remain pending. Frozen capture `06db70a8`;86 tests pass. |
| V20d host context request boundary | `.cache/large/bootstrap-v20d-peruser-action-capture-v1/snapshot.json`, [bootstrap progress](bootstrap-progress.md) | Provisional `90c88e47` reaches the host helper's manager PID RPC. The host manager dispatches other requests and forks children. Actual child705 requests `/sbin/launchd` with SETEXEC flags0x40 and one type3/new_port2051 action; the adapter returns-45 and child exits45 before exec. Frozen26-file capture `b9a3c799` passes verification. Kernel owns this measured action contract; original logd replay and provider acceptance remain pending. |
| Original logd Task4 and check-in | `.cache/large/bootstrap-v19d-port-actions-capture-v1/snapshot.json`, `.cache/large/bootstrap-v19d-logd-context-capture-v1/snapshot.json` | Original xpcproxy setter requests Task4 port1799 and returns0. Actual spawn backend receives flags `0x4040` and a32-byte block with one PSPA_SPECIAL action/new_port1799/which4, then same-PID exec succeeds. Separate original child initializer receives Task4NULL and check-in returns141. Frozen246-file action capture SHA `15d7061e` passes verification. Final unload preserves server but leaves respawned logd4037, later a zombie; full cleanup and service/UI readiness remain unverified. Kernel owns real action transfer and right lifetimes. |
| Default workqueue manager priority and original Mach-send lifecycle | `.cache/large/native-manager-priority-provider-v17c/snapshot.json`, [manager notes](manager-priority-progress.md) | Accepted232-file v17c SHA `d82a072f` preserves actual requested QoS and serving TSD4, including the original manager request `0x02000000`. Unchanged original Mach-send registration, real send-dead data1 and cancellation pass. Actual fd-close/reuse metadata cleanup and eight-thread concurrent setup pass, along with all18 component gates, BANK111 created/released and0 live, original PROC lifecycle and83 repository tests on server15399/start3833517. Production bytes equal provisional `5137ecea`; no owner reinstall is needed. Bootstrap import/logging wait and distnoted survivor, display host zombie and original UI acceptance remain separate limits. |
| Local frozen display hosts | `.cache/evidence/bootstrap-v8-managed-host/verification.json`, `.cache/evidence/display-managed-host-v2a/verification.json`, `.cache/evidence/display-managed-original-wire-v6/verification.json` | Frozen managed host v2a (snapshot SHA `9299042e`, 48 read-only files) uses inherited task context and ordinary launchctl submit. Bootstrap independently verifies genuine root v8 manager/host lifetime and public/raw/transferred-context lookup after22 seconds. All three services now also resolve through unchanged liblaunch_sim and the original launchd_sim child's returned context. Those endpoint checks did not prove original allocation, frame or input. Frozen runtime-host-init v1 (SHA `97457592`) stages an opt-in constructor using UUID/byte-checked original modern libxpc, actual parent rights and original platform7 SFB. Disabled and negative checks pass; positive genuine child startup remains unverified. Modern libxpc requires its process-global initialized pipe, so Task4 alone is insufficient evidence. Accepted-v14-equivalent integration then captures an actual owned IOSurface host SIGSEGV in map_lookup at0xdd14, NULL for descriptor3; its callback is absent while server33 survives. Frozen fault/provenance capture SHA `021c1140` preserves exact bytes and environment. Host stability on current v14 is not established. |
| Public dispatch Mach receive | `.cache/evidence/native-event-manager-regression/summary.json`, `.cache/evidence/native-event-manager-regression/frozen-verification.json`, `.cache/evidence/native-event-manager/worker-tsd-linux-nice.json`, `.cache/evidence/native-event-manager/mach-source-simulator.json`, [kernel notes](native-kernel-progress.md) | Accepted frozen v9 (snapshot SHA `c8611ef7`, 64 read-only files) creates the actual event-manager worker with exact manager priority/TSD state and real kevent polling. Public host and platform-7 Mach-receive callbacks run; both delayed-dispatch modes fire after25 seconds. All18 regressions, credential checks and BANK111 created/released with zero live pass on one server. Independent display integration crosses the original IOSurface handshake; the later host string-wire add-on allocation result and teardown failure are recorded below. |
| Loader retirement and wait publication | `.cache/large/native-wait-publication-provider-v12/snapshot.json`, `.cache/evidence/native-wait-publication-regression/summary.json`, [wait notes](wait-publication-progress.md), [loader notes](mldr-lifecycle-progress.md), `.cache/large/display-wait-v12-capture/snapshot.json` | Accepted frozen v12 (SHA `b81a9d64`, 91 read-only files) combines safe retired-main RPC descriptor/signal handling with atomic wait publication and corrected termination lock ordering. Deterministic early-wake and termination fixtures, real 1/10/100/500 ms sleeps and retired-main signal/Mach tests pass. All 18 component gates pass on server8617, with BANK111 created/released and zero live before and after the suite; 67 repository tests pass. Independent display capture (SHA `797becae`) on identical candidate bytes verifies original allocation, 256 correct Qt pixels, managed-host absence and a subsequent same-server Mach RPC. Fence, HID and original daemon entry remain separate blockers. |
| Original IOSurface allocation component | `.cache/large/display-host-string-wire-v1/snapshot.json`, `.cache/evidence/display-v9-allocation-production/server-exit.json`, `.cache/evidence/display-mldr-v11-allocation/verification.json`, `.cache/large/display-wait-v12-capture/snapshot.json` | Frozen host string-wire add-on (SHA `4057c71b`) enables unchanged IOSurface allocation, mapping and 256 diagnostic pixels in Qt with zero mismatches. The historical v9 run aborted134 during teardown with a saved-reply collision. Provisional loader v11 (candidate SHA `de4bde03`) repeats allocation and pixels, then normal managed removal returns1/ENOENT but actual hosts are absent; the same server PID/starttime survives and a subsequent real Mach RPC passes. That provisional v11 acceptance was held for the separate short-sleep/BANK failure. Accepted v12 resolves wait publication and repeats allocation, pixels and cleanup on identical independently tested candidate bytes. No SpringBoard, iOS app, input or Simulator boot is proved. |
| Apple framebuffer protocol | `.cache/large/display-v17c-fence-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | On accepted v17c `d82a072f`, production-identical to provisional `5137ecea`, installed display set `81e3594c`, unchanged original CALayer/IOSurface/SFB transfers all256 diagnostic pixels to Qt. Actual UseFences is true, a nonzero reuse fence completes and normal CF cleanup runs; original client exits0 in27.58 seconds. Corrected v4 observer `59b6b6a1` verifies original SFB sequence1 and audit PID47/generation73, payload `5e446768` and PNG `81f61f2b`. The43-file capture SHA is `0bd5e069`. This supersedes the earlier diagnostic fence timeout; no original iOS screen or application input is proved. |
| Accepted queue display component recovery | `.cache/large/display-v19d-fence-reaping-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Accepted v19d `0f38b35b`, production-identical to provisional `430c7b9a`, installed display set `43b0a777`, preserves original allocation,256 diagnostic pixels, actual reuse fence and normal client CF cleanup. Original client exits0 in29.918 seconds and Qt exits0. Corrected diagnostic supervisor records actual wait child46/raw15, and both host and supervisor are absent afterward; server27/start4465667 survives. Frozen39-file capture SHA `aa71677d` passes shared verification. This joint component result does not establish original UI startup or application input. |
| Qt frame provenance recording | `.cache/large/display-provenance-host-v3a/snapshot.json`, `.cache/large/display-provenance-v14-capture-v1/snapshot.json`, [display notes](native-display-progress.md) | Frozen kit SHA `b5ab6fb1` contains24 read-only payloads, identical to v3 with explicit Apple preservation metadata. Opt-in SFB audit logs real sender identity, surface/lock seed, original and transport sequence, and exact locked payload SHA. Qt independently hashes received payload and converted RGBA output; padded-row protocol tests pass. Production runtime flags and fences remain unchanged. Build/control checks pass; actual frame provenance, original screen and GUI remain unverified. The diagnostic supervisor is excluded from UI jobs. |
| Original HID component | `.cache/large/display-workloop-runtime-capture-v6/snapshot.json`, [display notes](native-display-progress.md) | Historical v18 BASE_ANON/TSD27 = -4 failure and v19d ctl530 ENOSYS are crossed by reviewed v5 scheduling/lifecycle controls, preserved in complete 1,507-file v6 capture `587bb046`. Provider `9fa6d36f` keeps the nine passing v5 artifacts and adds corrected host launchd `cedfb834`; actual context acquisition now passes in 0.407 seconds. Unchanged SimulatorClient/SimHIDSystem/IOKit receives real keyboard page 7/usage 4 down/up and digitizer x 0.25/y 0.75/range 1/touch 1 callbacks. The first CFRunLoopRunInMode(default, 0.05, true) does not return before timeout 137, so normal HID completion and application input remain false. Actual UID/GID 0, capabilities `a82c25fb` without CAP_SYS_NICE and rtprio 63:63 support verified RR63/restoration, scheduler-error retirement, live-note release and ordinary/callback fork. Same v6 passes original 256-pixel CALayer/IOSurface/SFB, real reuse fence, CF cleanup, Qt readback and host reaping; server 45/start 1225279 survives. Accepted v19d frame evidence remains preserved. This v22c-based component requires kernel composition with current UUID/memory-entry providers before UI staging; no SpringBoard frame is claimed. Independent original CoreFoundation control capture `7bb85087` contains 18 verified read-only files and passes an actual source callback (return 4), retained valid source 0.05-second timeout (return 3), real 20-millisecond timer callback and Stop (return 2), and normal release; its one execution exits 0 in 22.609 seconds. The HID-conditioned RunInMode wait remains; a generic CF timer failure is not proved. Frozen public observer capture `2970fd00` records main-thread entry/before-timers/before-sources/before-waiting, with no after-wait or return before the 75-second bound; actual keyboard/digitizer callbacks complete on non-main Darwin threads with masks 1/3/7. No teardown operation is reached, and the exact internal wait remains unmeasured. Separate public-stop capture `11a50ba1` records the actual mask 7 callback invoking CFRunLoopStop after before-wait, followed by main after-wait/exit and RunInMode STOPPED 2. Callback removal returns, but no IOHIDEventSystemClose return marker appears before outer command status 1; actual child status/cause and normal cleanup remain unverified. The same server survives and a subsequent actual Mach callback passes. Baseline timed-wait correctness remains unresolved. Identity capture `2c35e90c` contains 114 verified read-only files and matches observer/HID container PIDs 1348/1351, start times 1803086/1803106 and inner NSpid values 449/452. Each retained identity has one task, state Z and raw Linux stat field 52 equal to 139, establishing terminal SIGSEGV 11 with the core flag. This does not establish an available core, internal fault location, common cause or normal teardown. The initial JSON::PP collector failure is preserved; the dependency-free reader supplies the retained status and passes its identity controls. Baseline timed wait and application input remain unresolved. Frozen wait controls `c387c72c` verify the same observer/context route reaps a normal child with raw status 0 and a source-owned, explicitly unblocked self-SIGTERM child with raw status 15. The latter observer returns its existing normal exit 5, independently matched by retained Linux status 1280; outer CLI status 1 is separate. These controls do not establish handling of status 139, the prior HID/observer fault locations or cause, baseline timeout correctness or normal HID cleanup. Separate close-interval recorder capture `f4898bca` preserves callbacks/public stop and records supplied SIGSEGV 11 and siginfo signal 11. Exact original IOKit UUID/slide maps the delivered RIP to `IONotificationPortSetDispatchQueue+0x11`, VM `0x7988`. Actual wait proves deliberate diagnostic exit 211, not natural cleanup. Pointer value, faulting thread, dynamic caller and original pre-conversion cause remain unknown; the server survives and the next Mach callback passes. Baseline timed wait and GUI/application-input limits remain. |
| XPC/shared storage | [module contract](xpc-shmem-progress.md), `.cache/evidence/iosurface-remote-final/verification.json`, `.cache/evidence/xpc-shmem-installed.txt` | Independent Darwin client/server processes exchange a typed compatibility dictionary and map the same real POSIX allocation; writeback, lifetime, failures and all 256 Qt pixels pass. This is not native SHMEM wire support or an iOS frame. |

No SpringBoard screen or iOS application has rendered. A passing command-line
probe or a compiled display bridge is insufficient evidence of a Simulator boot.

The signature adapter validates SHA-256 page integrity and the covered range.
It does not implement Apple's certificate trust policy. Its patcher checks the
original Darling x86_64 loader prologue and writes a separate binary. The Apple
runtime files remain unchanged.

## Current blockers and ownership

Owners can run `python3 tools/verify_snapshot.py SNAPSHOT_DIRECTORY` before
announcing a frozen handoff. It uses the bootstrap runner's read-only schema,
path confinement, SHA-256 and file-mode checks. The manifest must explicitly
state `runtime_apple_files_modified: false`. A metadata-only correction uses
a new frozen directory with identical payload bytes and preserves the live
prefix. This packaging check does not establish runtime acceptance.

The original iOS command now passes libSystem initialization and performs its
real filesystem operation. The version-5 kernel callback translation,
Simulator host initializer bridge, real unfair locks and required runtime-root
environment resolved the observed initializer failures without changing
Apple's framework files or falsifying a macOS version. The original launchd_sim
also reaches its actual main entry in an isolated bootstrap container. It then
required named-workloop kevent_id behavior beyond the default kqueue/workqueue
backend. The separate [workloop module](workloop-progress.md) now passes the
installed simulator route, and original launchd advances into configuration
initialization. Its captured next fatal message was `no bootargs string` because
the compatibility kernel lacked kern.bootargs. [The boot-argument module](bootargs-progress.md)
and new numeric registry now pass through actual Apple libc. The next bootstrap
attempt passes original configuration parsing after its missing temporary
parent directory was supplied. The scoped host-trampoline SETEXEC adapter now
applies the real bootstrap-port action; the unchanged holding tank receives
MIG 708 and returns complex reply 808. Original launchd_sim reaches
dispatch_main and answers a genuine bridge request 703 with reply 803 and
error `0xc003`. Host endpoint registration (MIG 703, operation 4) into the live
child's iOSUser domain now succeeds through the unchanged `liblaunch_sim`: the
child returns the forwarded host-bootstrap send right and a message round-trips
through it. The `launchd_sim` simulator-domain policy grants operation 4 iff the
caller holds `com.apple.private.xpc.launchd.app-server`/`storage-mounter`
(fetched via `csops` `CS_OPS_ENTITLEMENTS_BLOB`) or its audit uid equals the
child's `getuid()`; Darling implements no `csops` entitlements blob, so the fix
runs the registrar at the same real Darwin uid (0) as the child, satisfying the
uid branch with genuine identity state and no fabricated entitlement. The
entitlement branch, required for the eventual non-root host service, still needs
a Darling `csops` cross-process implementation. Original job staging now uses
the original device geometry, HID bundle directory, explicit Child environment
and RootedSimulatorPath for already rooted executables. Selecting only original
on-demand notifyd/cfprefsd jobs lets both System and iOSUser import phases finish
on v5; error134 is expected rejection of the opposite session's jobs. A separate
RunAtLoad attempt reaches RunningBoard's actual launch transition on a correctly
registered named dispatch callback. V5's Darling _sys_posix_spawn calls its null
posix_spawn_prepare entry at offset0x70 before fork. Accepted v7 now observes the
genuine libc initializer and invokes its supplied callbacks with the documented
libSystem-only flag. All18 component gates plus BANK lifetime pass on one server.
The original v7 warm retry completes both domain imports and logs SPAWNED for
RunningBoard and distnoted. Linux maps identify the unchanged xpcproxy_sim in
both new children. The children later exit with SIGABRT and the original parent
disappears; neither daemon main nor its lifecycle has been verified.

Bootstrap's earlier v6 experiment runs the 35-file frozen display handoff on
one owned server. Its original on-demand child and host tasks survive more than
12 minutes, and the original uid0 endpoint roundtrip completes in0.452s, but
all three anonymous host registrations later return1102. Paired actual manager
queries and Linux process states now establish launchd's genuine ten-second
per-user idle shutdown, including in the UID0 control; the host listener rights
remain alive. Ordinary managed host jobs add the source's normal runtime
references. Display's frozen v2a production IOSurface/SFB/continuous Indigo
hosts and their real per-user manager pass public/raw/transferred-context
lookups immediately and after22 seconds. An unchanged original platform-7
consumer also resolves IOSurface. Accepted v9 now creates a real event-manager worker and delivers the public
Mach-receive callbacks for host and platform-7 clients. Exact manager
priority/TSD state, actual polling and both 25-second delayed-dispatch modes
are verified. Display's frozen host string-wire add-on crosses original IOSurface
allocation and verifies 256 diagnostic pixels in Qt. The historical v9 teardown
aborted with a saved-reply collision. Provisional loader v11 preserved the
same server through managed-host removal and a subsequent Mach RPC, but its
acceptance was held when short sleeps and the BANK survivor stalled. Accepted
v12 corrects the separate wait-publication race and termination lock ordering.
All 18 gates, real short sleeps and BANK111/111/0 pass on one server; independent
display allocation, host absence and continuing Mach RPC also pass. The original CALayer/CoreGraphics/IOSurface/SFB path
also delivers 256 correct diagnostic pixels, but its client exits11 at the
reuse-fence wait before later CF cleanup. Original HID opens virtual services
then faults with SIG11 before any verified input callback. Its current original
dispatch callback registration is captured; the faulting workloop route remains
unresolved. No SpringBoard,
iOS app or input acceptance exists. Bootstrap's genuine-root v8 endpoint roundtrip and all three
managed host lookups through the original child's context passed, with actual
right identity and reference cleanup checked. Its inherited libkqueue mutex
stop is resolved by accepted v10. Accepted v13 now supplies real dataless
attribute storage and truthful unsupported policy errors. The historical v13 RunningBoard xpcproxy waits for its parent's process-filter
registration, which returns ENOTSUP45. Accepted v14 moves both RunningBoard and
distnoted into their actual original main functions, verified by live frame
chains and matching original text. Their lifecycles and the System/iOSUser
imports remain unfinished. Original unload exits 0 after 20.28 seconds but kills
the owned server with SIGSEGV and leaves daemon/host survivors. Exact evidence
and the frozen reproduction inputs are recorded in
[bootstrap progress](bootstrap-progress.md). The receive timer
correction also passes actual finite-to-infinite and MIG418-to-eight-second
receive checks.
[Bootstrap progress](bootstrap-progress.md) records the exact calls, replies
and current isolated state. Original UI jobs remain staged and inactive.
Separately, original XPC now passes BANK_CREATE and requests actual named-workloop
Mach polling with a 32KiB receive region; that richer route now passes its
installed public simulator and combined-lifetime gates. A complete simulator
bootstrap and GUI boot remain unproven.
The native kernel work owns Mach client exports, provider/table integration,
the audit identity patch and live
`xsim-native` container. Apple's dyld_sim needs
an iOS Simulator library;
Darling's host dyld needs a macOS library. Separate builds and the overlay at
`/mnt/DATA/xsim-linux-cache/ios26-native-overlay` now let the actual loader pass
the event-link exports. [The ABI inventory](runtime-abi-inventory.md) records
the historical kernel subset and the broader provider scan. Initial system
coverage excludes Foundation, C++, Swift and bootstrap framework dependencies;
it cannot establish runtime completeness. A separate C++/ABI/unwind snapshot
verifies the ten previously excluded Objective-C imports against the supplied
Apple libraries, with no strong binding gaps in that bounded closure. Native
exception/unwind behavior remains unverified. The recursive Foundation and
bootstrap scan now covers 1,455 images and 822,864 ordinary bindings with no
strong name gaps in the frozen provider model. Seventeen absent weak names,
five unavailable weakly loaded providers with 72 weak imports, and special
namespace bindings remain explicit. [The provider inventory](runtime-provider-inventory.md)
records its scope and image identities. Actual mapped files and implementation
behavior still need runtime verification.

The native display work owns the graphics host services and display/input
bridge. The current Apple IOSurface client needs `com.apple.IOSurface.Remote`
and simulator-to-host XPC routing. Sixteen same-surface SFB presentations now
pass with real consumer reuse fences, normal CF cleanup and exact final
pixel checks; a held fence produces the expected timeout. The result proves transport,
but no runtime or SpringBoard frame exists. [The bootstrap graph](runtime-bootstrap.md)
records launchd_sim configuration, service paths and namespace requirements.
Reproduction work owns execution in the separate `xsim-bootstrap` container,
the BANK manager and task-death IPC patch;
native kernel work retains exclusive ownership of `xsim-native` and its prefixes.
Host CoreSimulator also requires
OSLog and Swift Foundation exports absent from the installed Darling userland.
That is evidence against assuming the extracted host Simulator app can launch
before these interfaces are implemented.

The reproduction work owns this document, README, source preparation, build
containers, the isolated bootstrap configuration/container and their checks.
It freezes proven providers before installing them in its own container and
does not replace another owner's live kernel server. Keep the active runtime and its prefix
under one owner during experiments; do not share a live prefix across containers.

## Rebuild the patched kernel server

`tools/prepare_native_server.py` pins Darling's parent release and the two
component commits that release uses. It retrieves only the required parent
support files, keeps the upstream license, and verifies their SHA-256 hashes.
It refuses a different commit or extra local source changes. Repeated runs
accept the recorded initialization and trap patches and preserve unrelated
modifications by failing.

```bash
docker build -f runtime/NativeBuild.Dockerfile \
  -t xsim-native-builder:24.04 .

python3 tools/prepare_native_server.py
python3 tools/prepare_native_server.py --verify-only --build

python3 -m unittest discover -s tests -v
```

The default source directory is `.cache/large/native-server-sources`; the
default output is `.cache/large/native-server-rebuild/server/darlingserver`.
`--source-root`, `--build-dir` and `--jobs` override those choices. Building uses
two temporary Linux containers with the sources mounted read-only. It neither
installs a binary nor starts or stops Darling. The output provenance records the
source and patch hashes, builder image ID, package versions, wrapper hashes and
output hash. The source pins are exact; the output is not promised to be bitwise
identical across compiler updates or different debug paths.

The build cleans its own output before compiling because the pinned upstream
MIG commands omit `.defs` inputs from their dependency lists. This regenerates
the private event-link protocol after a patch changes its definition.

| Component | Pinned commit |
| --- | --- |
| Darling parent release | `e947f0d5a3c6bba27e3631d9bf0da2a9840e6894` |
| darlingserver | `89751e64bc6c2082f7725061824ee0e33395b0de` |
| bootstrap_cmds | `0f300a7a04bb1174a3b7db58b57d738aadc14e13` |

The official packaged loader stays the baseline. Apply
`tools/patch_darling_dyld.py` to a separate copy, stop the target Darling instance
before replacing its loader or server, and use a fresh isolated prefix afterward.
The experimental kernel export adapter has its own patcher and provenance.

## Local XNU source reference

The user-provided checkout `/home/sal/repo/apple-oss-distributions/xnu` is
available for read-only kernel contract research. On 2026-10-13 it is clean,
on branch `main`, at commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`,
tag `xnu-12377.1.9`. This is a reference checkout, not a pinned build input
or proof that its version matches the running Simulator. Do not pull or
modify it as part of provider builds; record the exact revision when using
its semantics as evidence. The build inputs above retain their existing pins.

## Runtime container requirements

Build `runtime/Dockerfile` with the official 20260608 release's Debian package
directory as the Docker context. It includes `fuse3` and `libfuse3-3`. The Linux
container needs `/dev/fuse`, `SYS_ADMIN` for Darling's namespaces and mounts,
and `SYS_PTRACE` for debugger experiments. The current experiments disable the
container's seccomp and AppArmor profiles. These privileges belong to the Linux
compatibility container, which contains no macOS installation.

Bind the repository at `/workspace`, the cache at its absolute host path, and
the original iOS DMG read-only at `/runtime-image.dmg`. Mount APFS inside the
container at `/ios-mount` as the same UID that runs Darling. A host FUSE mount
does not automatically work as a Docker bind source for another UID.

The working APFS reader uses `sgan81/apfs-fuse` commit
`66b86bd525e8cb90f9012543be89b1f092b75cf3`, with its LZFSE submodule at
`e634ca58b4821d9f3d560cdc6df5dec02ffc93fd`. Its CMake build requires FUSE 3,
zlib and bzip2 development headers. Run its read-only mount again after a
container restart. The resulting Darwin runtime path is:

```text
/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot
```

`tools/native_probe.py` requires an explicit `--prefix` or
`XSIM_DARLING_PREFIX`; stale prefix names are not baked into the tool. It records
the actual command, exit code, output and elapsed time under `.cache/evidence`.
It always treats GUI completion as unproven.

## Acceptance evidence still needed

1. Apple's simulator processes load and initialize through the Linux
   compatibility layer with the required Mach, syscall and library behavior.
   Capture command lines, process identities and logs that distinguish genuine
   Apple runtime execution from host test programs.
2. Runtime bootstrap starts the services required by SpringBoard and an iOS
   application. Verify their lifecycle, startup failures and clean shutdown.
3. The actual rendered iOS screen appears in a Linux GUI. Capture the window,
   its originating simulator process and the graphics transfer path.
4. Pointer or touch input changes that iOS screen. Open an actual iOS app,
   interact with it and record the result. Confirm that rendering continues
   and that another launch succeeds after shutdown.

Keep the full goal active until these checks pass. Loader, kernel and display
unit tests verify their own scope; they do not replace these runtime checks.
Preserve the supplied archives and the stopped VM experiment artifacts. The
native work does not resume VM downloads or builds.
