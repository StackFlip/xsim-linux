# Auxiliary Mach transport

## Status

Blocker: Original CALayer passes on v6, but original IOHID workloop execution still faults during ordinary worker routing and auxiliary workloop consumers remain unverified.
Evidence: .cache/evidence/native-aux-timer-acceptance/summary.json
Next: Trace actual workloop adoption and worker routing while display continues original IOSurface and SFB verification on frozen v6.

## Accepted v6 provider

The immutable handoff is `.cache/large/native-aux-provider-v6/snapshot.json`,
SHA-256 `2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
Its 24 listed files are mode 0444 and the directory is 0555. The installed server
is `7e40f7022ba3fe5096428f08490392f19e77106d1c5dea538f589c60412582d3`.
The eight loader/kernel/provider/bridge artifacts inherited from v5 are
byte-identical. Only the server changes, so owners install into a fresh prefix.
The frozen bundle adds both recorded server patches, the actual timer and
linear auxiliary probe sources/binaries, and their build manifests.

The original v5 bitmap retry returns a genuine CGBitmapContext and then hits
the `ipc_kmsg_set_prealloc` assertion during actual `mk_timer_create`.
[The timer module](mach-timer-progress.md) records the capacity regression and
its correction without removing the assertion or changing Apple files.

The new linear receive probe found that an insufficient primary buffer
short-circuited `xsim_mach_aux_too_large`, so the genuine required auxiliary
size was not recorded. `darlingserver-mach-aux-required-size.patch` evaluates
that helper first in all three existing queue-size checks. The original XNU
receive, queue preservation, rights and error paths remain in control.

`native-aux-timer-acceptance/workloop-auxiliary.json` now passes public
platform7 `kevent_id` with the live original Apple libc UUID. A zero arena
reports primary28 and auxiliary40, leaving the message queued. A128-byte
arena fits the actual96-byte primary/trailer receive but cannot fit the40
auxiliary bytes, so it returns real MACH_RCV_TOO_LARGE with residual128.
Three bound polls receive actual96+40 bytes, `ext[3]=40`, normalized size40/
reserved 0, exact 32 opaque bytes and residual 32632. The fourth automatic
callback validates those same bytes before and after a real 20ms wait,
then destroys the named queue, receive port and semaphore normally.

All 17 kernel gates plus BANK lifetime pass in the same owned server, PID 673,
prefix `native-aux-timer-combined-prefix`, without restart. The summary is
`.cache/evidence/native-aux-timer-acceptance/summary.json`; the actual allocator
inspection is `.cache/evidence/native-aux-timer-allocator/verification.json`.
Each gate includes the exact command, exit code, stdout/stderr, elapsed time,
original Apple DMG SHA and immutable candidate snapshot SHA. The accepted
snapshot records the final acceptance summary SHA and every file hash.
The display owner independently passes the original CALayer `renderInContext`
on the accepted v6 installation, with 256 actual pixels transferred to Linux
Qt and zero independent PNG mismatches. Evidence:
`.cache/evidence/original-calayer-v6/verification.json`. This proves that the
original timer consumer now crosses its prior assertion. Original workloop
consumers, full service startup, SpringBoard and an iOS application remain unverified.

## Accepted v5 provider

The frozen snapshot is `.cache/large/native-aux-provider-v5/snapshot.json`,
SHA-256 `d0148f4deefe2a3e50555a1d11cf2bfe1a9b32e9b9fc628aa74a56834d9c0d46`.
All sixteen files are mode 0444 and the directory is 0555. It bundles the
`.cache/native-kernel-aux` artifacts, the isolated server build
`b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`, the
loader `d4d4ccae...` and simulator kernel bridge `ce28a1a2...` inherited
unchanged from v4a, the server wrapper `mach-aux.c`, the server patch, the
probe source and the probe binary `7d3f197b...` that passed.
`tools/freeze_native_provider.py` refused to copy anything until every hash
read from the live `xsim-native-aux` container matched those inputs.

Relative to v4a the installed set changes in `libxsim_kernel.dylib`
(`38236c48...` to `6b0f885f...`), the overlay adapter `libxsim_kernel_sim.dylib`
(`1829a028...` to `194d4d5e...`) and the server (`55de1b8c...` to
`b01de330...`); `libsystem_kernel.dylib` `8901814b...`, pthread, platform,
dyld and the sim kernel bridge are byte-identical. Installing v5 therefore
requires a fresh prefix. The snapshot records `runtime_apple_files_modified:
false` and carries the kernel `manifest.json`, which both installers check.

### Acceptance regression

`tools/verify_native_aux_acceptance.py` ran every v4a gate plus the new
transport gate in `xsim-native-aux` with `DPREFIX` set explicitly, prefix
`native-aux-prefix`, overlay `ios26-aux-overlay`, on server PID 26, which was
never restarted. Each gate under `.cache/evidence/native-aux-acceptance/`
records the command, exit code, stdout, stderr, elapsed time, probe hash, the
installed provider hashes read from the container and the Apple image hash
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
All passed with exit 0: proc-identity, memory-copy (exact 56 and protected
page EFAULT), receive-right-handoff, wait-timer, wait-timer-mig418,
mach-msg2-roundtrip, workqueue, workloop, workloop-poll, bootargs-registry,
activity, voucher-trap, dispatch-async, ulock and mach-aux-transport.
`tools/verify_native_bank_lifetime.py` also passed on the same live server
(`bank-voucher-lifetime/verification.json`: 111 created, 111 released, 0
live; departed donor identity retained by the recipient). It attaches gdb to
the existing server and needs no separate instance.

### Display's failing send shape

`native/mach_aux_probe.c` now replays the captured CFPreferences synchronous
XPC send byte for byte: options `0x500000031`, header bits `0x80130013`
carrying a real user-data voucher with COPY_SEND, a service remote port,
local 0, id `0x77303074`, priority `0x44ff00`, the 52-byte complex primary
with MOVE_RECEIVE and MAKE_SEND descriptors and the exact 40 auxiliary bytes
`2800000000000000face9003...`. On v5 that send returns 0 instead of
`0x10000013`. The service leg's vector receive with MACH_RCV_VOUCHER delivers
the moved receive right, the made send right, the voucher send right and the
auxiliary bytes normalized to size 40, reserved 0, with the 32 opaque bytes
intact. The service answers through the delivered MAKE_SEND right with 40
auxiliary bytes, and the client's synchronous reply receive on its listener
returns id `0x77303075`, the payload and the auxiliary bytes; every right is
then released. Evidence: `native-aux-acceptance/mach-aux-transport.json`.
This is a probe result; the original consumer has not run on v5.

What the display owner must know when installing v5: use a new display
prefix and overlay; the overlay adapter must be v5's `libxsim_kernel_sim.dylib`
and the bridge v5's `libsystem_sim_kernel.dylib`; `darlingserver` is stored
0444 and the installer restores 0555; nonempty auxiliary sends now reach the
real queue, so `0x10000013` from this adapter only remains for unsupported
option bits; auxiliary sends smaller than 8 or larger than 1024 bytes return
`0x10000018`/`0x10000019`; a receive whose auxiliary buffer is too small
returns `0x10004004` with the required size written to the buffer and the
message left queued; legacy `mach_msg` receives omit auxiliary bytes; linear
kevent delivery reports auxiliary length in `ext[3]` and subtracts it from
`ext[1]`, which no original consumer has exercised yet.

## History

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
