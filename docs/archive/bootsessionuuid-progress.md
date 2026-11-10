## Status
Blocker: Original logd now reads the real boot UUID, then reaches the separate unsupported shared-memory-entry backend.
Evidence: .cache/large/bootstrap-bootsessionuuid-original-capture-v2/snapshot.json
Next: Implement the measured memory-entry contract while retaining the verified UUID provider behavior.

## Original query passage

Frozen bootstrap capture `9fcd5a6e9dab5391e13e79ae7ce2b2d99d5d2e757bf1a9a9650d904ebea2f400`
contains the paired original libsystem_trace query and successful return. The
actual result is 0, size 37, with Linux boot UUID
`679afeed-e888-46f0-b0ba-5afa513ae787`. Original five-watch ownership and logd
check-in also pass. A later `MAP_MEM_VM_SHARE | VM_PROT_READ` request aborts the
server's unsafe memory-entry stub. This establishes UUID integration, not logd
readiness or clean lifecycle. See [memory-entry notes](memory-entry-progress.md).

## Measured request and contract

Bootstrap observed original `__os_trace_get_boot_uuid_slow` call
`sysctlbyname("kern.bootsessionuuid", output, size37)` at VM0x18a55 in
libsystem_trace. ENOENT2 led to its unchanged UD2 at0x18a81. This occurred after
real five-watch ownership, Task4 acquisition, logd main and a successful
`com.apple.logd` bootstrap check-in. The trace failure is a separate boundary.

The read-only XNU clone at `xnu-12377.1.9` registers this as a read-only string
in `bsd/kern/kern_sysctl.c:2921-2923`. The string includes its NUL through
`bsd/kern/kern_newsysctl.c:496-519`. Its user copyout rejects a short buffer
before copying bytes at `kern_newsysctl.c:1637-1654`; the syscall reports the
zero output cursor through `kern_newsysctl.c:2193-2202`. Unsupported output
pointers and writes retain EFAULT14 and EPERM1.

The authority is the actual Linux kernel's `/proc/sys/kernel/random/boot_id`.
[Linux's kernel documentation](https://www.kernel.org/doc/html/v6.15/admin-guide/sysctl/kernel.html#random)
defines this UUID as fixed after first retrieval for that kernel boot. It is
shared by processes and Darling prefixes using that kernel. The adapter does
not generate a UUID or use a process/prefix lifetime as a kernel boot.

`native/bootargs.c` reads the real proc file through direct Linux openat/read/
close, validates its36 hexadecimal/hyphen characters and newline, then copies
the37-byte C string with XNU's buffer semantics. Read failures remain errors.
There is no adapter UUID cache. `native/bootargs_sysctl.c` registers an owned
numeric OID `{1,0x5853494e}` for genuine libc's name2oid/numeric path and routes
both interfaces to that same backend. The number is an emulation-owned registry
entry, not a claimed fixed Apple OID. Existing bootargs and unrelated original
sysctl behavior remain on their previous paths.

## Diagnostic v23 provider

Frozen candidate `native-bootsessionuuid-provider-v23-candidate/snapshot.json`
has SHA `1e26844003798df07c860733692b199b26d4f49af2e5fea3316dcc4f7591bea6`.
Only two production artifacts differ from WATCHPORTS v22d: host adapter
`73bb0bb4` and simulator adapter `20e93e83`. The server, loader, dyld, host
launchd and remaining libraries are byte-identical. The frozen package retains
the full previous handoff and records it as history, with v23 acceptance false.

Only `xsim-native-aux` changed. The changed provider set required a new explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-bootsessionuuid-v23-prefix` and
`ios26-bootsessionuuid-v23-overlay`. Prior v22c was shut down cleanly and its
snapshot/prefix preserved. The new server is1510. Exact installation commands,
provider differences and the externally recorded Linux boot ID are under the
evidence directory above.

The independent public fixture `bootstrap-bootsessionuuid-probe-v1`, snapshot
`d84d4a85`, passes on both original platform7 libc and host libc. Public
sysctlbyname, dynamically discovered numeric sysctl and raw syscall274 agree
with the externally recorded kernel UUID. The fixture verifies size37, output
guards, atomic short-buffer ENOMEM12/length0, EFAULT14, EPERM1, real fork and
exec identity consistency, and exact child reaps. Original libc's UUID is
checked before platform7 assertions. The platform7 run takes48.98 seconds;
the host run takes0.28 seconds.

The fresh five-watch spawn control also passes on v23. BANK is111 created,
111 released and0live. Repository unittest discovery passes88 tests, including
real host-proc UUID comparison and parallel callers. All18 component regression gates pass without restarting server1510, whose
starttime is843805. Original logd replay remains pending; no Simulator acceptance
is claimed.

## Frozen provisional handoff

`native-bootsessionuuid-provider-v23b-provisional/snapshot.json` has SHA
`061624c3e2f532129d048444f84b58d91575065e504750275978522c5cece582`.
All1,426 read-only payloads pass the shared verifier. Its ten production
artifacts are byte-identical to tested v23 candidate1e268440. It adds the public
fixture, exact compiler source copies and validation records, including final
installed hashes and untraced server identity. The live kernel prefix remains
v23 because this metadata handoff changes no installed bytes.

Bootstrap has the frozen provider for independent original replay. The scope
is the actual host kernel boot identity. The separately measured long AF_UNIX
pathname truncation is not changed by this provider.
