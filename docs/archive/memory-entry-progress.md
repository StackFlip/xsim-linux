## Status
Blocker: Original backboardd exits with SIGSEGV during startup after a successful memory-entry call, but its faulting operation remains uncaptured because the observer detached on SIG35.
Evidence: .cache/large/bootstrap-v42-backboardd-fault-capture-v1/snapshot.json
Next: Use bootstrap's observer correction to capture backboardd's actual faulting operation while retaining truthful unsupported errors for private file-backed memory entries.

## Current private file-backed demand

The logd null-fileport startup crash is cleared by bootstrap's original capture
`ec5463ed`; the raw syscall return was not captured. The current measured
backboardd SIGSEGV remains undiagnosed. The private file-backed make-entry
request remains unsupported with truthful error 46. See the newest section of
[native kernel notes](../native-kernel-progress.md) for the exact diagnostic probe,
XNU contract and same-server evidence. No private-file backend is released.

## Original logd null fileport validation

Accepted-provider original capture `bootstrap-v41-original-passage-capture-v1`,
SHA `d3cbaeb5`, proves the first backboardd memory entry succeeds and all six
original logd maximum-read/write allocations return 0. Original logd also maps
two real client named entries, objects 9475 and 20227, with successful 0x40000
READ mappings. These are original-process component passages; daemon readiness
and all four GUI acceptance checks remain unverified.

The earliest subsequent logd fault is in our compatibility facade, not an
Apple instruction. Its RIP is `_lkm_call+0x20`, facade VM 0x4f150. The captured
stack preserves legacy operation 4159 at rsp+12, a return to
`_sys_fileport_makefd+0x19`, and the null port argument independently at rsp+0
and rsp+36. Original logd's caller returns to VM 0x10000c31b after
`launch_activate_socket("BSDSystemLogger", ...)`. The exact analysis and input
hashes are `.cache/evidence/native-fileport-null-v42/original-fault-analysis.json`.
The earlier private deleted Logging/.plist-cache memory-entry request returns
46, but logd continues to successful client maps afterward. It is not the
immediate cause of this fault and remains truthfully unsupported.

The narrow correction binds BSD syscall 431 to invalid-name validation.
MACH_PORT_NULL and MACH_PORT_DEAD return raw Darwin EINVAL22. Other names
return ENOTSUP45 because no fileport descriptor backend exists. No descriptor
or successful conversion is invented. This follows read-only XNU
`bsd/kern/kern_descrip.c:5984-5987,6035-6049`, where failed typed IKOT_FILEPORT copyin
returns EINVAL. The public `fileport_makefd` and `syscall` wrapper bytes are
unchanged; their existing dispatcher reaches the new checked table entry.

The owned previous-provider public probe reproduces the legacy trap in 0.348 s.
On the corrected frozen candidate, host and platform-7 public wrappers both
return -1 with errno22 for null/dead names and errno45 for unsupported names.
A real send/receive right retains exactly its prior type after unsupported
conversion, and cleanup succeeds. Focused memory-entry lifetime/rollback and
maximum-read/write protection probes also pass. The platform-7 registered-port
handoff probe still reports its unavailable second-task path as 0; the separate
original logd client maps above do not change that component limitation.

The bootstrap-ready accepted component provider is
`native-fileport-null-provider-v42-complete/snapshot.json`, SHA `01272243`,
with 126 verified read-only payloads. All ten production files equal accepted
component `79630a24` and candidate `618a067e`; an existing installation retains
its prefix. The facade is
`75309c0a`, the host adapter `73cae036` and the Simulator adapter `61df4826`.
The other seven production files retain their v41 bytes, including the
256-byte loader and server `16698759`.

All 18 component regressions pass in 417.019 s, BANK 111/111/0 in 2.301 s,
exact 24,576-byte OOL copyout in 20.195 s, and all 159 repository tests pass
in 15.175 s. Final frozen candidate probes pass in 0.208 and 0.244 s;
all ten installed production hashes match. The owned environment is
`xsim-native-aux`, explicit prefix `native-fileport-null-v42-r2-prefix`,
overlay `ios26-fileport-null-v42-r2-overlay`, server 3780/start 873790.
Evidence is `.cache/evidence/native-fileport-null-v42/`, especially
`measure-r2.json`, `regression/summary.json`, `bank/verification.json`,
`final-unittest.json`, `final-live.json` and `final-context.json`.
Post-freeze accepted-provider probes also pass in 0.222 and 0.278 s, with the
same server identity. The read-only live capture is
`native-fileport-null-v42-capture-v2/snapshot.json`.
The original-process replay is separate and has no accepted result here.

The first v42 export omitted the host launchd provenance pair. Bootstrap's
unchanged guard refused the package before any original process started; its
observer deadline therefore measured no original call. The metadata-only
complete successor restores host launchd, mldr and server provenance from
accepted v41, each checked against the unchanged production bytes, and the
conventional manifest.json name. The shared snapshot verifier, bootstrap host
launchd guard, display host/loader provenance guards and artifact manifest
checks all pass in `complete-verification.json`. This packaging correction
changes no production byte, prefix, component result, original blocker or
metric. The failed preflight remains separate evidence.

Preparatory failures are retained in the evidence. Rebuilding into an existing
watchports output directory failed before linking; a fresh build directory
passed. The first regression driver passed a snapshot directory where the
verifier requires snapshot.json and exited before running a gate. The corrected
driver uses the explicit manifest and the same installed server. Neither error
is an original-process result or a failed kernel component gate.

## Real named entries and the original logd read/write ceiling

The authoritative firehose tuple comes from frozen original capture
`bootstrap-v39-make-entry-tuple-capture-v1`, SHA `b1a991dc`. The real call is
libdispatch `+0x29dae`, not `+0x2a40f`. Original backboardd passes task self
259, size 0x40000, its existing anonymous buffer, permission 0x400001 and
parent 0. The earlier call-site diagnosis below is historical and superseded.
Frozen provisional original passage `c844e2c0` proves result 0 and a real
send right on the first implementation, but did not accept that implementation.
The next frozen original failure `407de832` is logd's anonymous allocation:
size 0x40000, flags 0x4e000001, current and maximum protection 3, inheritance
NONE 2. It returns 46 before the original ud2 at VM 0x1000103c6, before unload.

The corrected backend extracts the actual Linux shared backing, without
copying pages or replacing the source mapping. A real IKOT_NAMED_ENTRY port
holds the opened backing descriptor until its no-senders destruction. Mapping
that capability opens the same object in the consuming task. Protection and
size requests are checked against the entry. Private mappings, parent entries,
unsupported memory-entry flavors, COPY and exposed SHARE inheritance, partial
named-alias mutation, and maximum changes remain unsupported.

This follows the user's read-only XNU `xnu-12377.1.9` at
`osfmk/vm/vm_memory_entry.c:742-751`, which extracts with copy FALSE and
VM_INHERIT_SHARE, and `:848-860`, which retains backing and requested
protection. Requested source protection is checked at `:780-786`; named-map
protection and extent checks are at `osfmk/vm/vm_map.c:4182-4199`. Failed
make-entry MIG outputs are cleared as in `vm_memory_entry.c:114-132`.

Existing maximum-ALL allocations keep executable-capable memfd backing and
MADV_DONTFORK. The original logd maximum-read/write tuple instead uses a fresh
unlinked O_TMPFILE on `/dev/shm`. The backend checks the opened descriptor's
actual fstatfs NOEXEC flag before mapping. This enforces the absent EXEC right
in Linux itself. No filesystem-name assumption or false maximum is used.
The source and read-only consumer alias both reject raw Linux executable
upgrades. The read alias also rejects raw Linux WRITE. Maximum-ALL source
aliases enforce EXEC policy through the Darwin protection entries; direct raw
Linux calls bypass that Darwin policy. This limitation is explicit.

A per-process PID/TID barrier covers local extraction, mapping, unmapping,
protection and the actual fork entry. Nested internal allocation can reenter;
each call restores its prior signal mask, and a fork child can retire the
copied parent lock. The adapter realigns its stack because the legacy fork
syscall dispatcher supplies an 8-byte-misaligned stack. Separate per-map
server barriers serialize extraction with remote VM changes. Server and client
retain named-alias maximum protection. Whole named deallocation uses actual
MIG removal, retiring the server policy along with the Linux mapping.

Named mapping uses a private local address slot until DONTFORK succeeds and
caller copyout completes. Failed advice or copyout invokes the same MIG
removal and clears its reserved client record. This fixes the review's
exceptional rollback gap. A real control performs 140 failed fixed-address,
read-only output copyouts, observes result 1 and the unchanged hint, then
reuses the exact address and successfully invokes the direct MIG EXEC protect
operation. That final operation would fail if stale READ policy remained.

Owned auxiliary environment is `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-named-entry-max-rw-v41-r2-prefix`,
overlay `ios26-named-entry-max-rw-v41-r2-overlay`. Live server 2767 has start
counter 659129 and ELF SHA `16698759`. Host facade `33a24621` and adapters
`b536eace` and `0b9d90f8` change from accepted v39 along with the server.
Loader `d4d4ccae` retains the unchanged 256-byte implementation. Mldr, host
launchd, Simulator bridge, pthread and platform also retain their exact bytes.

Focused host and original platform-7 closure probes pass the exact make-entry
and consumer tuples, live shared writes, protection errors, 40 source-unmap
before consumer-map lifetimes, entry release before the final consumer read,
140 anonymous lifecycles, actual fork absence and full deallocation. The host
second-task right handoff and mapping passes. The platform-7 registered-port
handoff remains unavailable and reports second_task_mapping 0 truthfully.
It is not counted as a second-task pass. The host registered copy persists
until process exit when Darling rejects replacing that registered set.

Both closures also pass 500 concurrent source replacements, alternating a
shared mapping and a private dirty mapping. Final host results are 308 shared
successes and 192 private unsupported results; platform-7 results are 326 and
174. No successful entry names the clean file behind private dirty pages.
The read/write allocation probes observe actual TMPFS type 0x1021994 and
flags 0x102e, reject raw Linux and Darwin EXEC upgrades with EACCES 13,
preserve read-to-read/write changes, actual fork absence, live named-entry
sharing, descriptor lifetime and the exact prior signal mask. Across 140
read-only anonymous output failures, actual `/dev/shm` map count remains 0.

All 18 existing component gates pass in 440.283 s on the same server without
restart. BANK creates and releases 111 values with zero live references in
2.316 s. Exact OOL copyout preserves 24,576 actual bytes in 28.050 s. All
159 repository tests pass, with command wall time 14.896 s. Independent review
accepts the corrected rollback path. Its MADV_DONTFORK failure branch shares
the reviewed cleanup path but was not separately forced live.

Accepted component provider `native-named-entry-max-rw-provider-v41`, SHA
`7540acf74a2b6bfc09b67df22f376de60c142974a3cf3eb2bce9546baf5825d1`, has
178 verified read-only payloads. All ten production files are byte-identical
to corrected candidate `3874d968`, so a prefix already using that candidate
is reused. Final probes run directly from this frozen provider, pass in
0.466 and 0.233 s, and verify all ten live production hashes. Server
2767/start 659129 remains unchanged, and final BANK counters remain 111/111/0.
The actual read-only original Apple DMG is rehashed in 113.038 s and matches
`e27aaecf`; actual original libc, libdispatch, libsystem_trace, logd and
backboardd hashes are also retained.

Frozen live capture `native-named-entry-max-rw-v41-capture-v1`, SHA
`6f0dd8a1dd21c0fa9c27b9a5da35c70f9af503996124185a437b0bb7aec811ed`, has
98 verified read-only payloads. It includes exact commands, results, streams,
timings, original image and provider hashes, failed preparatory attempts and
their qualifications, and the final live provider check.


Frozen corrected candidate `native-named-entry-max-rw-provider-v41-candidate-r2`,
SHA `3874d968`, contains 84 verified read-only payloads. The corrected original
replay is separate from these component results. No Simulator boot,
SpringBoard frame, rendered iOS application or GUI acceptance is claimed.

Preparatory failures are retained under
`.cache/evidence/native-memory-entry-share-v40/`. Revision 6 deadlocked on
recursive host VM allocation. Revision 7 advanced to a real host launchd fork,
then its compiler-generated movaps faulted on the legacy dispatcher's stack
alignment. The corrected adapter's normal host startup exits 0 in 3.583 s.
The earlier full regressions were explicitly interrupted when the original
logd tuple and then the reviewed rollback fix superseded their providers;
they are not counted as complete regressions.

## Subsequent original anonymous mapping request

Warm original replay reaches a different `mach_vm_map` call at logd VM
`0x100010232`: object0, size0x40000, mask0, flags0x4e000001, offset0, copy0,
current/max protection3 and inheritance2. Its actual return46 reaches original
SIGILL at `0x1000103c6`, with the original diagnostic "BUG IN LIBTRACE:
Allocating buffer failed". The server survives and normal unload completes.
The optional cache make-entry callback was not observed on this run; its
static nonfatal branch is not an observed fallback result.

XNU `osfmk/vm/vm_user.c:769-803` identifies a null object as anonymous memory
and validates user flags. `osfmk/mach/vm_inherit.h:86-90` identifies value2 as
NONE, rather than private fork-copy. The existing allocation hook produces a
real Linux mmap but cannot alone enforce this request's maximum RW protection
or absent-child inheritance, so it cannot truthfully implement this request.

A bounded Linux-only proof in the owned auxiliary container passes at
`.cache/evidence/native-anon-map-v26-scope/linux-proof.json`: an unlinked
O_TMPFILE on actual noexec `/dev/shm` supplies zero-filled private RW pages;
closing the fd preserves contents; actual executable mprotect fails EACCES;
READ then RW protection works; MADV_DONTFORK leaves the range absent in a real
fork child; normal unmap and forced-advice-failure rollback remove the range.
This is a building-block result, not a Mach backend. Mapping creation and
DONTFORK advice still require serialization against every actual fork path,
including raw posix_spawn, before the transaction can be accepted. That design
is deferred while the measured UI SETEXEC error and combined ctl provider are
resolved. Full private-mapping shared entries remain separate and unsupported.

## Original request after UUID passage

Bootstrap's frozen `bootstrap-bootsessionuuid-original-capture-v2` has snapshot
SHA `9fcd5a6e9dab5391e13e79ae7ce2b2d99d5d2e757bf1a9a9650d904ebea2f400`.
Unchanged logd owns five WATCHPORTS, completes its bootstrap check-in and reads
the actual Linux boot UUID through original libsystem_trace. A later worker
requests MIG 4817, `mach_make_memory_entry_64`, with target task port 259,
parent entry 0, source address `0x7c4cb3a66000`, size `0xdb98` (56,216 bytes),
and permission `0x400001`, `MAP_MEM_VM_SHARE | VM_PROT_READ`.

The captured server log identifies `_mach_make_memory_entry` as an unsafe stub.
Server 45/starttime 901715 aborts with signal 6. Bootstrap records surviving
original processes before stopping only its owned container. UUID passage is
proved, but logd readiness, normal cleanup and Simulator acceptance are not.

The original allocation path is visible in the unchanged logd disassembly:
`mkostemp` at VM `0x100014e36`, unlink at `0x100014e56`, write at `0x100014e74`,
`mmap(PROT_READ, MAP_PRIVATE)` at `0x100014e9e`, then close. The mapping is an
unlinked `.plist-cache` file, inode 159372772, with actual `r--p` permissions.
Bootstrap opened its real `/proc/1218/map_files/7c4cb3a66000-7c4cb3a74000`
backing file and read 56,216 bytes. That container has `CAP_SYS_ADMIN` configured;
this is not an unprivileged access claim.

## Original error branch

Static original control flow supports continued execution after a truthful
unsupported result. At logd VM `0x100001340`, a nonzero result branches to
`0x100001369`, calls `__dispatch_bug(0x40f, result)`, then jumps to `0x100001344`
and invokes the optional completion callback before returning. Original
libdispatch's `__dispatch_bug` either returns directly or logs through
`__dispatch_log`, whose normal path also returns. There is no unconditional
trap on this path. Evidence and original image hash are in
`.cache/evidence/native-memory-entry-v24-scope/error-branch.json`. This is a
static finding; the next original replay must establish actual progress.

## Required semantics

In the read-only XNU clone at `xnu-12377.1.9`, the flag is defined in
`osfmk/mach/memory_object_types.h:445`. The share operation extracts actual VM
backing with `copy=FALSE` and `VM_INHERIT_SHARE` in
`osfmk/vm/vm_memory_entry.c:742-751`, then retains the entry list and requested
protection at lines 848-860. The kernel must preserve shared contents, source
protection, receiver protection limits, object lifetime and source fork
inheritance. A file descriptor reopened from a private mapping does not by
itself establish these properties. Private dirty pages and later source writes
may differ from the original file.

The existing Darling shared-remap implementation copies bytes then replaces the
source mapping with a shared memfd. Its own comment documents a lost-write
race. Task suspension is also insufficient evidence: `task_wait_locked` is a
no-op, and individual suspension has interrupt/acknowledgement gaps. A new
backend must address concurrent VM mutation, thread creation, fork and exec.
The xhigh review remains separate from the small error correction below.

## Diagnostic error correction

`native/patches/darlingserver-memory-entry-errors.patch` replaces the unsafe
make-entry abort with `KERN_NOT_SUPPORTED` (46), clearing only the MIG-local
size and output port as XNU's failure cleanup does at
`vm_memory_entry.c:114-132`. It also replaces the existing fake-success
`mach_vm_map_external` stub with 46. Neither operation creates a named object
or a mapping. Failed MIG replies leave public caller output sentinels intact.

The source review approved this isolated correction before its build. The
resulting server is `d949a86db2e28a05581fb0c5b5be7f5ecbbbdb15c9768493871250a295a38aa8`.
Frozen diagnostic provider `native-memory-entry-errors-provider-v24-candidate`
has snapshot SHA `1783b2e2a41238499079c4d7358b7eddd86249219058753c8ded4fb0a85ba754`.
Only the server differs from the UUID v23b provider. Shared snapshot verification
passes; all ten installed production hashes match.

Kernel owns `xsim-native-aux` with explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-memory-entry-errors-v24-prefix` and
the unchanged `ios26-bootsessionuuid-v23-overlay`. Actual server 2211 has
starttime 1059794. The previous v23 prefix is preserved; accepted `xsim-native`
remains untouched.

The original-libc public fixture recreates a deleted private file mapping of
56,216 bytes. Make-entry and both fixed/anywhere map requests return 46,
outputs remain unchanged, every mapped byte remains intact and a subsequent
real Mach port allocate/destroy succeeds. Evidence is
`.cache/evidence/native-memory-entry-v24-runtime/errors.json`. All 88 repository
tests and all 18 component regressions pass. BANK ends with 111 values created,
111 released and zero live on the same server. Final verification is
`.cache/evidence/native-memory-entry-v24-runtime/verification.json`. This is an
error-handling component result, not a shared-memory backend result.

## Frozen provisional handoff

`native-memory-entry-errors-provider-v24b-provisional/snapshot.json` has SHA
`cfbdcf8d29d1baf5664be9dc3c6ae8751022fbfabb2766e08cd7733455585a94`.
All 1,512 read-only payloads pass the shared verifier. All ten production files
are byte-identical to the tested diagnostic candidate. Owners already using
those bytes retain their prefix; installing the changed server over v23
requires a new owned prefix.

The bundle includes the independent error review `e085e2cd`, the archived
sharing review `50df17d7`, exact runtime commands and all component validation.
The first review-only manifests omitted the required Apple-preservation field;
metadata-only v1b bundles preserve their payload bytes and pass the shared
verifier. The unsupported-error handoff is ready for original fallback replay.
It does not claim successful memory sharing or original daemon readiness.

## Deferred AF_UNIX pathname work

The separate long-path truncation defect remains open. Its source scope and
real Linux bind-mount/pathname proof are preserved in
`.cache/evidence/native-afunix-v24-scope/contract.json`. No AF_UNIX provider
change was installed. Memory-entry work takes priority because the measured
request aborts the shared server.
