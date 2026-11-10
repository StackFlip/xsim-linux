# BANK routing and task lifetime

Original iOS libxpc requests voucher key3, BANK_CREATE610. The pinned Darling
server includes XNU's voucher machinery but never builds or initializes its
BANK manager, so that actual recipe originally returned KERN_INVALID_ARGUMENT4.
The adapter trap now reaches genuine host_create_mach_voucher MIG; this server
module registers a bounded routing manager in that original voucher engine.

`native/darlingserver/bank-voucher.c` preserves actual source marker1/PERSIST
for CREATE. SEND_PREPROCESS resolves it to the real current task and retains
strong task references. AUTO_REDEEM assigns the real recipient as merchant;
REDEEM verifies actual merchant ownership. Holder, originator and proximate
roles retain actual task identities, not newly assigned or simulated PIDs.
Original voucher COPY/REMOVE and port reference management remain responsible
for voucher lifetime. Every nonpersistent manager value owns fresh metadata
with made-count1 and releases all four task references when the engine releases
it. Diagnostic extraction clearly describes routing metadata.

This is not bank accounting, persona authentication, ledger billing, thread
groups or priority inheritance. Those unavailable commands return explicit
KERN_NOT_SUPPORTED46. No incomplete bank_task_t is installed in task.bank_context;
metadata lives entirely in the bounded manager's own type.

Actual independent Darwin sender and receiver processes pass payload and BANK
role roundtrips. The lifecycle probe covers CREATE, COPY/REMOVE, self/recipient
REDEEM, unsupported persona operations, short-buffer KERN_NO_SPACE3, one hundred
value creations and checked Mach send-right releases. Host bootstrap unregister
returns NOT_PRIVILEGED1103 in this domain; the probe records that result and
checks receive-right destruction without claiming successful unregister.

The initial manager's strong references exposed an existing server teardown
cycle: an exited process's IPC space owned its voucher, while voucher metadata
retained that task, whose space was terminated only at final task destruction.
`native/patches/darlingserver-task-death-ipc.patch` now runs dtape_task_dying in
the existing kernel microthread before releasing the process's task reference.
It marks the real task inactive and disables task IPC under the task lock,
then destroys synchronizers and terminates the IPC space with no task lock held,
following pinned XNU termination ordering. Strong identities held by another
task remain valid until that recipient releases them.

The decisive same-server check is
`.cache/evidence/bank-voucher-lifetime/verification.json`: serverPID1443 never
restarted; an unclean donor abandoned actual voucher rights and those references
were released. Another departed donorPID59 remained as an actual inactive task
while receiverPID55 retained its voucher. Only after the coordinator observed
both sender exit and task.active=false did the receiver redeem and release the
voucher. Final real manager counters were created325/released325/live0. The
superseded cycle is retained in `bank-voucher-manager-lifetime.json` and
`bank-voucher-task-cycle.txt`, rather than omitted from the record.

That lifetime-tested server's SHA256 is
`a87952a1e034f0803908b8e56add3a2a9b825fee98736ddb7fb196c84067768a`.
The separate [audit identity patch](audit-generation-progress.md) follows the
lifetime patch. A combined-runtime check then exposed queued thread cleanup
destroying semaphores after global task death had already canceled them:
`.cache/evidence/bank-audit-task-death-panic.txt` captures the exact Thread
_scheduleRelease stack. The sixth patch,
`darlingserver-semaphore-task-death.patch`, makes each internal semaphore wrapper
retain its real owning task until destruction. Original XNU semaphore_destroy
consumes its real reference even when prior destroy_all cleared ownership;
KERN_INVALID_ARGUMENT is accepted only when that actual task is inactive.
Unexpected live-owner errors still panic. This preserves cancellation and
queued cleanup without dropping strong task identities or IPC-space termination.

The final combined server SHA256 is
`f0d127b40496fa9368d827dc32cb0beb1845887a121a2d6afa605753407ba3ff`, built at
`.cache/large/native-bank-audit-lifetime-server-build`. It passes the complete
same-server regression, not merely direct voucher calls:
`bank-voucher-final-lifetime/verification.json` ends at212/212/live0 in server2101;
`bootstrap-runtime-lifecycle-smoke/verification.json` verifies unchanged original
iOS truncate19→4097, real forkPID64/generation98→execsamePID64/generation99 with
parent58/generation97 preserved, expanded named events and genuine Mach arena
polling. All four original-runtime probes exit0; the same server remains live.
The coherent immutable provider handoff is
`.cache/large/bootstrap-bank-final-provider-snapshot/snapshot.json`, validated by
`.cache/evidence/bootstrap-provider-validated.json`.

Rebuild and repeat in an explicitly owned, already initialized isolated prefix:

```bash
python3 tools/prepare_native_server.py --build \
  --build-dir .cache/large/native-bank-audit-lifetime-server-build --jobs 6
python3 tools/build_bank_voucher_probe.py
python3 tools/verify_native_bank_lifetime.py \
  --container xsim-bootstrap \
  --prefix /mnt/DATA/xsim-linux-cache/bootstrap-bank-final-prefix \
  --output .cache/evidence/bank-voucher-final-lifetime
```

Preparation applies the recorded init, event-link, BANK, task-death and audit
patch sequence only to managed pinned sources. It rejects unrelated edits and
records exact source, patch, wrapper, compiler and binary provenance. Installing
the output requires stopping only the target owner's old prefix and creating a
fresh isolated one. Reproduction owns source preparation, BANK and task-death;
native kernel work owns the audit identity patch, adapter trap and xsim-native.

Primary contracts are the pinned
[Darling server XNU BANK source](https://github.com/darlinghq/darlingserver/blob/89751e64bc6c2082f7725061824ee0e33395b0de/duct-tape/xnu/osfmk/bank/bank.c),
[original ipc_voucher machinery](https://github.com/darlinghq/darlingserver/blob/89751e64bc6c2082f7725061824ee0e33395b0de/duct-tape/xnu/osfmk/ipc/ipc_voucher.c),
[task termination ordering](https://github.com/darlinghq/darlingserver/blob/89751e64bc6c2082f7725061824ee0e33395b0de/duct-tape/xnu/osfmk/kern/task.c)
and actual original iOS calls. Passing routing recipes and lifecycle does not
prove full XPC service behavior or a simulator bootstrap domain.
