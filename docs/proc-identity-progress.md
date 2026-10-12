# Process identity record

The actual public platform7 probe now passes the exact 56-byte record,
mapped main executable UUID, stable repeat query, fork and exec identity,
buffer errors and real child cleanup. Server `760b9672...` is installed in
the isolated `bootstrap-proc-complete-prefix`. Evidence is
`.cache/evidence/proc-identity-complete-installed.json`; final combined
receive-right/timer checks gate its graphics handoff.

The observed parent PID 18 has registry identity 11 and generation 37. Its
forked child PID 29 has identity 20, parent identity 11 and generation 38.
Exec preserves PID 29 and registry identity 20, while the replaced Darwin task
has generation 39. The probe compares the public main-header getter with its
own linker-defined MH_EXECUTE and compares that header's actual LC_UUID with
the server's copyout. Success is not inferred from a nonzero UUID.

Original Apple libdispatch reaches `__firehose_task_buffer_init`, calls
`proc_pidinfo(getpid(), 17, 1, buffer, 56)`, receives1 and traps with
`Unable to get the unique pid (size)`. The captured call and original disassembly
are in `.cache/evidence/original-calayer-v3-fault/fault.json`. BSD381 reports in
that run concern `__mac_syscall`; process information uses BSD336.

The exact official Darling XNU source returns1 for this query after filling a
zero UUID and Linux-stat-derived identifiers. The native adapter replaces only
this actual current-process query. Other call numbers, flavors and target PIDs
forward to the checked original raw336 implementation. This scope does not
claim complete process inspection or zombie querying.

The server implementation reads the actual registered Process lifetime ID and
its registered parent's ID. It reads the actual per-task audit generation for
`p_idversion`. The registered host dyld table proved insufficient: actual reads
found 46 MH_DYLIB entries and one MH_DYLINKER, with no MH_EXECUTE. New forked
tasks start with no registered dyld table. The failed captures remain in
`.cache/evidence/proc-identity-corrected-read-summary.json` and
`proc-identity-mapped-exec-installed.json`.

The final implementation reads the calling Process's real `/proc/<id>/maps`,
using its registered server-namespace PID, as the existing official
`Process::memoryRegionInfo` does. It requires exactly one readable, file-backed
x86_64 MH_EXECUTE. It then parses that live mapped header's LC_UUID through
the actual task-memory reader. No file-offset-zero assumption is made, so a
universal executable's real architecture slice can be found. Missing,
ambiguous or invalid mapped-image metadata returns ENOTSUP45. It does not
invent or copy an on-disk executable UUID. A too-small
buffer returns ENOMEM12, and the actual memory writer determines EFAULT14.
Success requires copying exactly the published56-byte record.

Private MIG716206 carries the caller's actual task, PID, output address and size.
The public installed probe checks the original API, UUID against the actual main
Mach header, repeat-query stability, fork lifetime identity, parent identity,
same-PID exec generation, errors and ordinary thread-name fallback. Build output
is `.cache/native-kernel-proc-identity/manifest.json`; its canonical adapter is
unchanged by the mapped-header correction. The new server is
`.cache/large/native-proc-complete-server-build`, with full source/patch hashes
in `build-provenance.json`. The stricter passing probe and its source hash are
under `.cache/native-proc-complete-probe`. Bootstrap work owns this final
server/probe correction after the previous kernel worker stopped. Display
owns actual original consumer execution and eventual frame validation.

Pinned sources and hashes are in
`.cache/evidence/proc-identity-source/manifest.json`. The published layout is in
[Apple-derived proc_info.h](https://raw.githubusercontent.com/darlinghq/darling-xnu/fa29287aa2f0115271e091f1031f53c9e024005d/bsd/sys/proc_info.h).
The actual size, identifier and copyout rules come from
[proc_info.c](https://raw.githubusercontent.com/darlinghq/darling-xnu/fa29287aa2f0115271e091f1031f53c9e024005d/bsd/kern/proc_info.c).
The preserved wrapper's return convention is in
[libproc.c](https://raw.githubusercontent.com/darlinghq/darling-xnu/fa29287aa2f0115271e091f1031f53c9e024005d/libsyscall/wrappers/libproc/libproc.c).
