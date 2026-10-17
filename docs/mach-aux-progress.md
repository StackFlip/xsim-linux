# Auxiliary Mach transport

## Status

Blocker: Original IOHIDEventSystem's timed runloop probe remains in CFRunLoopRunInMode's Mach receive after HID callbacks; the earlier worker-routing SIGSEGV does not reproduce on the current auxiliary provider.
Evidence: .cache/evidence/native-aux-iohid-fault-20261017/summary.json
Next: Trace the timed runloop's timer wakeup on the unchanged auxiliary server before choosing a backend change.

## IOHID fault capture on the current auxiliary installation

The v6 Status was stale. The live kernel-owned `xsim-native-aux` already uses
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-fileport-null-v42-r2-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-fileport-null-v42-r2-overlay`, server PID 3780,
start counter 873790, ELF SHA-256
`1669875979c34d7ba80ba22dbe1284d277467282a83af6f6b62dcb5e2a1624b4`.
These are the accepted bytes recorded in the newer kernel and memory-entry
notes. The provider is the read-only
`native-fileport-null-provider-v42-complete/snapshot.json`, SHA-256
`012722439f47576dc675220928a5f28b2a95bb261708124329553d01c8822cd6`.
This round reuses that prefix without installation or server restart. It does
not roll back to the historical v6 prefix or change another owner's domain.

The existing original-library diagnostic first reproduced a different SIGSEGV.
Fault tuple: Linux PID 4630, RIP `0x7bbee3a09988`, original IOKit UUID
`1bf481cdb4ff359bbeeee9ec17c6ef3c`, image SHA-256
`4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f`,
unslid `0x7988`, `IONotificationPortSetDispatchQueue+0x11`, instruction
`mov 0x18(%rdi),%rdi`; RDI=RSI=RAX=RBX=0,
RSP=`0x7fffffdffcf0`, RBP=`0x7fffffdffd30`,
GS base=`0x7bbee48d8f60`, TSD27=0. The actual frame-pointer chain is
`IONotificationPortSetDispatchQueue+0x11 <- IOHIDEventSystemClose+0x8c <-
main+0x552 <- start_sim+0xa`. All registers, thread stacks, frame chains and
maps are retained in `raw-fault.json`, `symbolized-fault.json` and
`records.json` under the evidence directory. The operation in flight is the
probe's user-space `IOHIDEventSystemClose`, after its incorrectly selected host
domain returned bootstrap lookup 1102 and original Spawn returned 0. No Mach
or kqueue operation is active at the fault instruction. In plain words, the
old probe calls Close with a null notification port. This confirms display's
existing Close diagnosis, not the requested ordinary-worker routing defect.
No Apple bytes were changed, including by debugger breakpoints.

Using the frozen managed host and public per-user context selector inside aux
corrects the reproduction setup. The legacy context-helper manifest lacks the
Apple-preservation metadata required by today's generic verifier, which rejects
it; direct verification confirms all four listed hashes and read-only modes.
The helper contains our source and executable, not an Apple runtime image.
Two runs of the old pre-Spawn-pause probe
then execute original Create/Open/Spawn, register the actual host send right,
and deliver real keyboard down, keyboard up and digitizer callbacks. Neither
reproduces the historical worker SIGSEGV. They time out at 70 seconds and exit
137. Gdb's all-thread wait sample in the second run captures Linux PID 4871,
RIP `0x79385184ff4b`, facade `_linux_syscall+0x9`, RDI=`0x3ff`,
RSI=`0x7fffffdfece0`, RDX=0, RAX=`-0x200`, RSP=`0x7fffffdfeb38`,
RBP=`0x7fffffdfec90`, and TSD27=0. The main-thread chain is
`dserver_rpc_explicit_mach_msg_overwrite+0x2e4 <-
dserver_rpc_mach_msg_overwrite+0x76 <- mach_msg_overwrite_trap_impl+0x52 <-
mach_msg_trap_impl+0x56 <- _darling_mach_syscall+0x39 <-
__CFRunLoopServiceMachPort+0x91 <- __CFRunLoopRun+0x54e <-
_CFRunLoopRunSpecificWithOptions+0x1f0 <- main+0x528`.
The named managers wait in genuine semaphore timed waits; the ordinary worker
waits on its genuine semaphore. `wait-replay/raw-wait.json`,
`symbolized-wait.json` and `wait.json` preserve this sampled wait, not a fault.
A late attach to the already exited first run returned "No such process";
that failed command is retained separately and supplies no diagnostic claim.

The already frozen natural-teardown/public-stop diagnostic also runs in aux.
Its source snapshot is `display-hid-natural-teardown-source-v1b`, SHA-256
`2bbb4b87b7f29967b235c4806d40dee699837d1453402b26a2feedf5fb7e379b`.
It exits 0 in 29.580 seconds after actual callback mask 7, original public
CFRunLoopStop returning the main runloop with result 2, and normal callback
removal, CFRelease and pool cleanup. It never calls the diagnosed Close.
Its source-owned Linux identity diagnostic prints a historical expected bridge
hash; that string is not an attestation of this installation. The actual ten
installed hashes and mapped original image hashes are measured separately.
The host sends actual 192/192/352-byte events. The subsequent managed remove
returns ENOENT, as in the original control; no full managed-host lifecycle pass
is claimed. `natural-control/records.json` contains the exact commands and
complete stdout/stderr. This verifies a diagnostic original HID callback path,
not BackBoard input or a Simulator screen, and does not verify timed-runloop
return or every XNU workloop scheduling mode.

The read-only XNU reference at `/home/sal/repo/apple-oss-distributions/xnu`,
commit `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, binds the real thread and
request together in `bsd/kern/kern_event.c:5604-5635`, updates the workloop's
inheritor in `bsd/kern/kern_event.c:5661-5667`, and takes a real inheritor
reference in `osfmk/kern/turnstile.c:1491-1539`, with completion at
`osfmk/kern/turnstile.c:2818-2835`. A made-up TSD pointer or successful reply
would not implement those semantics. Because the requested worker fault does
not reproduce on the installed provider, this round adds no speculative
server patch and claims no new kernel backend or changed PORTING gate.
The all-gate runner exposed a separate validation defect. The activity probe
exits 0 with `real_range4=92 next_range1=96 result=0`, verifies its child and
32 concurrent non-overlapping ranges, but the checker requires the text
`real_range4=1`. That accidentally accepts only some prefixes of the real
server-wide counter. The checker now requires `real_range4=` and still
requires exit 0 and the complete concurrency/cleanup proof. The probe itself
checks a nonzero first ID and a subsequent ID at least four higher
(`native/activity_probe.c:48-53`). The initial rejected record is retained;
only this affected gate is rerun on the same server. No kernel value changes.

The historical worker fault remains archived at
`.cache/evidence/hid-v5-spawn-fault/fault.json`: RIP `0x73205d6b2de5`, original
libdispatch `__dispatch_lane_serial_drain+0x518`, `mov 0x3c(%rax),%ecx`,
RAX/TSD27=`0xfffffffffffffffc`, R13=`0x1100000`, via lane invoke, workloop
invoke, root queue drain and ordinary worker. That is historical v5 evidence,
not this round's fault tuple.

### Same-server measurements and immutable capture

The initial complete run executes all 18 gates in 470.843 seconds. Seventeen
pass; only the activity text checker rejects an otherwise passing probe.
The corrected activity gate passes in 21.340 seconds on the same server, so
all 18 measured component results pass under the corrected checker.
`effective-regression-summary.json` combines those results and retains links
to both original records. BANK adds 111 created and 111 released values,
with live values remaining zero, in 2.519 seconds. The exact complex OOL
control exits 0 in 22.171 seconds with two descriptors and 24,576 matching
bytes. Server PID 3780/start counter 873790 and all ten installed production
hashes remain unchanged through the final live readback.

The initial repository test run passes all 163 tests. The final run after the
checker change passes all 164 tests in 16.319 seconds; the shared tree gained
a concurrent bootstrap test, which is outside this commit. Exact commands,
exit codes, complete output and elapsed times are under
`.cache/evidence/native-aux-iohid-fault-20261017/`, including the initial
rejections. Rehashing the original DMG returns
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

The frozen diagnostic capture is
`.cache/large/native-aux-iohid-fault-20261017-capture/snapshot.json`, SHA-256
`5ee708d5c536cb25f1eed703861f86e2b5bed49d46961f80d52f56773482891f`.
Its 340 payloads include the unchanged accepted provider, exact source-owned
probe inputs, capture scripts, raw faults/waits, original image hashes,
regressions and test records. Every file is 0444 and every directory 0555;
the shared snapshot verifier passes. This is an evidence snapshot, not a new
provider installation or proof of a Simulator boot, BackBoard input,
SpringBoard, an iOS app or a GUI. No bootstrap or display file is included in
this commit. The measured timed-runloop wait remains the next boundary.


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
