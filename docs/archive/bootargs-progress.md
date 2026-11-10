# Darwin boot-argument boundary

The original launchd_sim gets past its workloop failure, then aborts with the
actual message `no bootargs string`. The historical observation is recorded in
`.cache/evidence/bootstrap-initial-config-observation.json`; the original
disassembly and earlier fault frames survive, while the old detailed pointer
capture was superseded during a later retry. Its original
configuration function queries `kern.bootargs` at `0x10003caa5`, checks the
returned pointer and branches to that fatal message at `0x10003d4c8`.

`.cache/evidence/bootargs-baseline.json` proves the missing provider behavior:
public sysctlbyname sizing returns -1/ENOENT2/length0; direct raw274 does the
same. sysctlnametomib also returns ENOENT and supplies no numeric OID. This is
not yet a Bootstrap.Self parsing failure.

`native/bootargs.[ch]` supplies a truthful empty Darwin-emulation boot-argument
string on Linux. Linux `/proc/cmdline` is a different interface; its arguments
are not presented as Darwin/iOS boot state. The result requires one byte for
its NUL, supports the sizing query, copies only that byte, reports copied size,
and rejects short buffers, invalid addresses and writes with actual errno.
A query requesting neither old nor new value succeeds without a copy.

The exact raw274 ABI is `long xsim_sysctlbyname_bootargs(const char *, size_t,
void *, size_t *, void *, size_t)`. It returns zero or negative Darwin errno.
Only the exact 13-byte name is recognized. Every other name is passed to the
original raw handler, including its original buffer/value pointers and lengths.
`xsim_bootargs_set_fallback` registers that real callback. A kernel build may
instead define `XSIM_SYSCTL_POINTER_DELTA` to locate the checked untouched
private implementation from the actual __linux_syscall address. Kernel work
owns that checked table binding/build integration. Calling the patched public
__sysctlbyname again from the fallback would recurse and is forbidden.
This module handles the named raw274 route. Actual Apple libc instead resolves
names through raw202 `{0,3}` and then fetches the resulting numeric OID. The
separate kernel-owned `native/bootargs_sysctl.c` therefore registers a new
emulation-owned property at `{1,0x5853494d}` and forwards every other numeric
query to the untouched original implementation. This is a local registry entry,
not a claim that Apple assigns a fixed numeric OID to bootargs (its declaration
uses OID_AUTO).

Official Darling release source and hashes are under
`.cache/evidence/bootargs-source/manifest.json`, using the release's
[darling-xnu fa29287 syscall implementation](https://github.com/darlinghq/darling-xnu/blob/fa29287aa2f0115271e091f1031f53c9e024005d/darling/src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/misc/sysctl.c).
Its actual raw handler takes six arguments. The original kern tree has no
bootargs entry. The checked baseline's private implementation is at 0x5c8a0;
its code bytes and original table entry are preserved by the kernel integration.

Four focused tests use the real Linux memory-copy syscalls, checking untouched
buffer bytes, size/error behavior, invalid pointers and preservation of an
explicitly labeled fallback callback fixture. A separate genuine Darwin direct
probe passes the same boundary and retains the original real
`kern.osrelease=20.6.0`: `.cache/evidence/bootargs-direct-provider.json`.
The installed public platform7 probe is staged as
`.cache/native-bootargs/bootargs_probe_sim`, built by
`tools/build_bootargs_probe.py`. It checks the canonical raw provider and
original Apple libc UUID. The complete installed public platform7 route now
passes against genuine Apple libc:
`.cache/evidence/bootargs3-installed-simulator.json` and
`bootargs3-registry-installed-simulator.json`. Name-to-MIB returns the real local
entry/count2; numeric sizing, NUL copy, short/write/unknown errors and original
kern.osrelease fallthrough pass. An invalid numeric-name pointer is checked
through public __sysctl because Apple libc's sysctl dereferences that pointer
before calling the kernel wrapper. Original launchd's subsequent configuration
and persistent service-domain execution still need verification.
