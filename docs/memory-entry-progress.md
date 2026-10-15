## Status
Blocker: Original logd requires an anonymous RW mapping with inheritance NONE, and the backend still truthfully rejects it.
Evidence: .cache/evidence/bootstrap-watchports-v24bwarm-logd/analysis.json
Next: Preserve the proven Linux mapping building blocks while prioritizing the measured original UI SETEXEC failure.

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
