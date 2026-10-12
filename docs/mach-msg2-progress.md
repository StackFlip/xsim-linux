# Mach message vectors

Actual original Apple XPC sends two vectors even when the auxiliary vector has
zero bytes. The live calls used VECTOR|MQ routing and main payload sizes52 and64;
the previous adapter rejected the vector count before transport. Evidence:
`.cache/evidence/ios26-xpc-mach-options-stack.txt` and
`mach-msg2-empty-aux-source.json`.

Apple's pinned [vector validation](https://raw.githubusercontent.com/apple-oss-distributions/xnu/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/ipc/mach_msg.c)
permits a zero auxiliary send size. Its [receive copyout](https://raw.githubusercontent.com/apple-oss-distributions/xnu/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/ipc/ipc_kmsg.c)
writes an eight-byte all-zero EOF header when the received message has no
auxiliary data. The adapter now implements those optional-vector cases over
Darling's real legacy Mach transport. Nonempty auxiliary sends remain explicitly
unsupported and fail before any real send. Guarded self-process memory copying
preserves invalid-pointer errors without dereferencing inaccessible vector or
auxiliary memory.

Ten focused ABI/error checks pass. The installed public platform-7 probe passes
through canonical libSystem in the coherent server/provider snapshot. It checks
real scalar and vector payloads, an empty auxiliary send and receive EOF,
a too-small auxiliary receive buffer that leaves the message queued, and
unsupported nonempty auxiliary data that sends nothing. Actual port destruction
returns0. Evidence:
`.cache/evidence/native-audit-final-installed/mach_msg2_empty_aux.json`.
The build is `.cache/native-kernel-empty-aux/manifest.json`; original Apple code
remains unchanged. This does not establish real auxiliary metadata transport or
newer Mach policy enforcement.
