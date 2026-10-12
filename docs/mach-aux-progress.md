# Auxiliary Mach transport

The original bitmap call captured in
`.cache/evidence/original-calayer-v4-mach-contract/` sends two vectors: a
52-byte complex primary message with two port descriptors and 40 auxiliary
bytes. It does not capture a receive. Display's read-only disassembly in
`.cache/evidence/original-libxpc-aux-receive-contract/` identifies separate
receive vectors and linear kevent delivery through `ext[3]`.

`native/patches/darlingserver-mach-aux.patch` adds owned storage to the real
`ipc_kmsg`. Copyin happens before rights processing; centralized free handles
normal reception, send failures, queued-port destruction, and reusable
preallocated messages. `native/darlingserver/mach-aux.c` uses the actual Darwin
thread's call context and validates the requesting task. A Linux thread-local
side table would be incorrect for server microthreads.

Header normalization, the 1024-byte maximum, empty EOF, and omission only at
legacy reception follow pinned [XNU source](https://github.com/apple-oss-distributions/xnu/tree/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/ipc).
The auxiliary header becomes size/reserved = actual size/zero; opaque payload
bytes remain unchanged. Explicit vector and linear kevent copyout use real
task memory operations and the existing rights, queue, timeout, and error
paths. Linear kevent result propagation also crosses the copied libkqueue
bridge through `native/workloop-kevent-aux.patch`.

The isolated first server build is
`.cache/large/native-aux-server-build`, SHA
`b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`.
The matching provider is `.cache/native-kernel-aux/manifest.json`. Eleven
dispatcher contract tests pass in `.cache/evidence/mach-aux-adapter-tests.txt`.
The installed public probe is running in the separately owned
`xsim-native-aux`, fresh `native-aux-prefix`, and `ios26-aux-overlay`.
No auxiliary delivery or GUI result is accepted yet.

The accepted 55de v4a snapshot remains read only at
`.cache/large/native-memory-copy-provider-v4a/snapshot.json`, SHA
`7b3821cfbd1665291dad4d2a5792af68132131a66285ac6606ba060a9425c3be`.
Its actual public identity/fork/exec/UUID proof and protected-page/control proof
are `.cache/evidence/proc-identity-memory-copy-fixed.json` and
`.cache/evidence/proc-partial-copy-corrected.json`. Original Apple files and
other containers are unchanged.
