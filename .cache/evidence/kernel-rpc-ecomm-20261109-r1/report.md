# Offline RPC ECOMM and workqueue event-lock review

Brief SHA-256: `4f3efb7835b91722b46462765aa425cada508fa7c2d0ecdaf2f63e0bc5114e9c`.
Model ID: OpenAI `gpt-6.1-sol`, high reasoning effort.

## Result

The client generates **-70 / ECOMM for malformed RPC exchanges**, including
wrong reply numbers and lengths. Neither an unsupported semaphore nor a closed
socket is established by the retained -70. The server's saved-reply collision
belongs to SpringBoard Linux thread 14149 / Darwin thread 2145, but its dump
follows the recorded SIGILL. **Two threads failing simultaneously is not
proved.** The two untimestamped stdout diagnostics cannot establish that.

**Do not replace the event semaphore with a bare atomic/futex lock.** Local
synchronization is appropriate for this bookkeeping in principle, but a drop-in
replacement lacks both signal reentrancy and fork lifecycle handling. Those
hazards already affect this critical section; replacing the primitive alone
would not make it correct. Per the brief's conditional instruction, no production
code was changed. No provider was frozen; no container, original process, or
Apple image was run or modified. No progress note, PORTING row, or metric changed.
The other worker's memory-entry and provider files were untouched.

## Source identities

Paths abbreviated below:

- `B`: `/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1`.
- `S`: `B/source/darlingserver` (the source retained for the r10 provider).
- `V`: `/mnt/DATA/xsim-linux-cache/vibedarling` (read-only reference this round).
- `K`: `V/src/external/xnu/darling/src/libsystem_kernel/emulation`.
- `X`: `/home/sal/repo/apple-oss-distributions/xnu`, read-only tag
  `xnu-12377.1.9`.

`source-sha256.txt` pins inspected files. Generated full RPC source is
`B/build/server/src/rpc.c`; `B/client/rpc.c` contains the separately built timer
entry and is not a replacement for the older full client in libsystem_kernel.
Header semantics were checked against `B/client/rpc.i:2058-2267`, the retained
preprocessed hooks, and the prior authenticated libsystem_kernel decompilation
in `.cache/evidence/display-springboard-sigill-20261109-r1/`.
Live source snapshots are not claimed to be a fresh binary/source reproducibility
proof. The previous report independently decompiled the actual failing client.

Inherited original SpringBoard image SHA-256:
`e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.
Inherited runtime DMG SHA-256:
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
Frozen provider manifest SHA-256:
`0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`.
These identities come from the prior SIGILL report; no new original run occurred.

## 1. ECOMM producers and transport behavior

`K/include/linux_premigration/resources/dserver-rpc-defs.h:269-277` maps bad
message to **-EBADMSG**, communication error to **-ECOMM**, missing socket to
**-EPIPE**, and selects `mach_driver_get_fd`. That function returns the current
thread's socket (`K/src/other/mach/lkm.c:169-170`), via the ELF bridge
(`K/src/linux_premigration/elfcalls_wrapper.c:109-114`).

The generated semaphore wait is at `B/build/server/src/rpc.c:7009-7109`.
It sends a 20-byte request, expects reply number 60 and an 8-byte reply (also
verified in the frozen binary by the previous SIGILL report). It:

- Propagates a negative send or receive status unchanged. Send EINTR returns;
  receive EINTR retries. EINTR itself is not converted to ECOMM.
- Returns ECOMM for a nonnegative send length other than `sizeof(call)`.
- Returns ECOMM for a receive shorter than the 8-byte reply header.
- Returns ECOMM for any other reply number, even a well-formed reply to a
  different RPC. Semaphore wait has no unexpected-reply push/retry branch.
- Returns ECOMM for a matching number with a total size other than 8 bytes.
- Returns a valid reply's `header.code` unchanged. A negative code, including
  -70 if supplied by a backend, is structurally possible; the saved -70 alone
  cannot exclude that path. XNU's normal semaphore outcomes do not use ECOMM.

The common generator is `S/scripts/generate-rpc-wrappers.py:1458-1525`.
`mach_msg_overwrite` has the same envelope checks (`rpc.c:4479-4585`, reply
number 38, header-only reply). Thus a wrong-call reply can fail either call.
There is no per-invocation sequence token in the reply validation: a reply with
the expected number and size is accepted even if it belongs to an earlier
instance. “Wrong type” here means wrong number/size, not a separate runtime
schema validator. Ancillary FD validation is separate: generator
`:1530-1545` returns **EBADMSG**, not ECOMM, for missing/wrong SCM_RIGHTS when
reply fields indicate descriptors. These two calls return no FDs.

The libkernel hooks use raw Linux sendmsg/recvmsg with flags zero
(`K/include/.../dserver-rpc-defs.h:78-101`), propagating negative errno.
They consume S2C magic `0x52cca11` messages inline (`:101-261`), execute real
mmap/munmap/mprotect/msync operations, send S2C results and retry receive.
Malformed mmap descriptor metadata or an unknown S2C operation aborts directly;
it does not return ECOMM. mmap's received FD is closed with `close_internal`
(`:112-139`), bypassing the public close callback. S2C reply-send errors are
propagated. These details also match the retained preprocessed hooks.

Socket creation is AF_UNIX **SOCK_DGRAM**, not a stream
(`V/src/startup/mldr/mldr.c:879-934`). The TLS selector is
`V/src/startup/mldr/elfcalls/threads.c:429-443`; normal workers have their own
socket, while nested signal/RPC activity on the same thread shares that socket.
Postfork resets TLS and refresh can install a new socket (`:458-478`). A
locally closed/invalid FD normally yields EBADF (or wrapper EPIPE when no socket
is available), not ECOMM. A zero-length datagram would hit the short-header
ECOMM check; a missing datagram peer is not stream EOF and may produce a send
error or leave receive waiting. The retained evidence does not select any of
these cases. A raw syscall returning -ECOMM would be propagated as such.

mldr's parallel hooks (`V/src/startup/mldr/resources/dserver-rpc-defs.h:49-119`)
use libc sendmsg/recvmsg and negate errno, explicitly return -EBADF for negative
FDs, define the same ECOMM/EBADMSG/EPIPE constants, abort on S2C, and abort on
push_reply. Its atomic region masks normal signals but leaves the two internal
realtime signals enabled. This is distinct from the running libkernel's real
push implementation. `K/src/linux_premigration/resources/dserver-rpc-defs.c:17-84`
forwards the unexpected reply bytes and descriptors plus a synchronization pipe,
then waits for the server acknowledgement. Failures there abort; they do not
return ECOMM. Its internal FD closes also bypass the workqueue callback.

### Relation to saved replies

Only interrupt_enter pushes an unexpected reply and retries instead of returning
ECOMM (`rpc.c:1621-1816`, specifically `:1794-1796`). Its receive can consume an
outer call's reply on the same thread socket. The server must save it and replay
it when that interrupt exits. Ordinary RPC receive loops are not general-purpose
reply demultiplexers.

In this source revision, frames are created at `S/src/thread.cpp:489-499`;
queued interrupts drain at `:596-602`; reply routing is at `:1467-1485`;
pending reply transfer and signal state are at `:1637-1647,1686`.
`S/src/call.cpp:208-225` tests only `_pendingCall` for interrupt_enter before
using the top saved-reply slot; it does not inspect queued `_pendingInterrupts`.
Interrupt exit replays saved replies at `:861-865`.

The earlier r3 `offline-interleavings.md` therefore remains relevant, with these
updated line numbers: a queued nested interrupt can leave a push targeting an
older occupied frame; two stray replies can fill then collide with a frame;
S2C deferral can introduce another reply arrival. Those are candidate lifecycle
failures, not proof of the r10 ECOMM branch. A receive racing a replay can see a
wrong number or size and generate ECOMM; merely receiving a replay is not itself
an error if it matches the expected call. The ring does not retain the failed
client receive buffer. No server-wide fix is justified by this offline result.

XNU `X/osfmk/kern/sync_sema.c:605-618` converts awakened, timed-out, interrupted,
and restarted waits to KERN_SUCCESS, KERN_OPERATION_TIMED_OUT, KERN_ABORTED,
and KERN_TERMINATED. `:840-855` resolves the name and performs the real wait.
Nothing in this review changes or fabricates these answers.

## 2. What r10 actually records

Read only the final **8,000,000 bytes**, offset **31,613,492,155**, of the
31,621,492,155-byte retained server log:
`/mnt/DATA/xsim-linux-cache/display-recorder-r8-prefix/private/var/log/dserver.log`.
`server-read.json` records the span hash, elapsed time and successful exit;
`server-selected.txt` preserves matching lines with original byte offsets.
`server-second-16.txt` is the four PID-tagged lines in second 15:54:16 UTC.
Epoch 1794239656 corresponds to that UTC second.

After the recorded SIGILL at **15:54:16.862809**, server warnings show:

| UTC | Byte offset | Linux / Darwin thread | Message |
| --- | ---: | --- | --- |
| 15:54:16.958966 | 31621437781 | 14391 / 2387 | PthreadCanceled TODO |
| 15:54:16.959061 | 31621438062 | 14374 / 2370 | PthreadCanceled TODO |
| 15:54:16.982900 | 31621438594 | 14320 / 2316 | PthreadCanceled TODO |
| 15:54:16.983038 | 31621438730 | 14069 / 2065 | PthreadCanceled TODO |

Those messages are stub warnings, **not four failed transport calls**.
At 15:54:17.048445 onward the server dumps thread **14149 / 2145**, lifetime
2151, Darwin PID 100 / Linux PID 11348. Retained ring order ends with:

- seq 10495064: send number 60, code 0, 8 bytes;
- seq 10534326: interrupt-push, depth 1, pending_call 14;
- seq 10534327: send number 14, code 0, 8 bytes;
- seq 10534405: save-client number 4, code 0, 8 bytes;
- seq 10534450/10534451: collision-existing number 4 / incoming number 35,
  code 0 in both, lengths 8 / 12. Pending-interrupt count is zero at the dump.

The collision rows are at offsets **31621472018** and **31621472327**, printed
at 15:54:17.049733 and .049763, approximately 187 ms after SIGILL. Ring records
receive timestamps when dumped, not when their recorded events happened
(`S/src/thread.cpp:1693-1715`); only sequence order is retained. The last
successful semaphore reply in that ring cannot be identified as the failed
semaphore call. The address changes in the retained ring; its reason is not
measured here. Neither socket corruption nor a particular interrupt nesting
history is inferred from it.

No BAD SEND/RECEIVE line was found in this bounded server span. Client diagnostic
printing can instead use `/tmp/dserver-client-rpc.log`
(`K/src/linux_premigration/resources/dserver-rpc-defs.c:87-106`); neither that
file under the retained prefix's tmp nor private/tmp exists now. The stdout
lines “semaphore_wait failed (internally): -70” and “mach_msg_overwrite failed
(internally): -70” lack timestamps and thread IDs. Consequently **there is one
authenticated crashing stack and one identified thread's saved-reply collision;
two simultaneous failing threads cannot be asserted or excluded**.

## 3. Local-lock decision and caller audit

`native/workqueue.c:64-66` uses the semaphore for the QoS sidecar critical
section. Every published close takes it (`:77-99`), even if no default kevent
manager was configured, provided the semaphore exists. This cost is real, but
the lock covers more than pointer manipulation:

- Close calls `xsim_workloop_closed_fd` / `xsim_kqueue_closed_fd` while holding it,
  then unlinks and frees matching READ/WRITE sidecar entries.
- The event manager holds it across `kevent64` with a 1 ms timeout and traversal,
  delivery conversion and one-shot deletion (`:153-175`). The application
  kevent callback is correctly invoked after unlocking (`:182-184`).
- Workqueue `xsim_sys_kevent_qos` holds it across allocation, individual backend
  changes, receipts and frees (`:330-362`). Its error exit unlocks.

Named close takes another local lock, calls the backend, changes named notes,
and can signal a Mach semaphore (`native/workloop.c:205-225`). Thus replacing
the outer lock does not remove every close-path RPC. Backend/internal descriptor
closes use `close_internal` / `__close_for_kqueue`, which intentionally avoid
callback recursion (`K/src/.../unistd/close.c:49-65`). This rules out that
specific synchronous recursion, not asynchronous signal reentry.

There is **no default-workqueue atfork registration or child reset** in
`native/workqueue.c`. In contrast, `native/workloop.c:121-163` provides named
queue fork handlers. The internal spawn hooks in `native/kernel_init.c:61-83`
quiesce the named and kqueue registries, not the default workqueue event/state
locks or its ready flag, list, worker counts and vanished manager. If another
thread forks while event_lock is held, an atomic/futex word is copied locked
into the child with no surviving owner to release it. A subsequent child close
blocks forever. Clearing only that word is also insufficient: the copied
sidecar/backend state must have been consistent at fork, and the child lacks
the parent manager. Existing semaphore behavior is not proof that this
lifecycle is safe today.

There is also **no signal masking around event_enter/event_leave**. The real
signal adapter enters interrupt RPC, then forwards registered application
handlers (`K/src/linux_premigration/signal/sigexc.c:424-427,544-560`). A handler
that closes an FD can reach `sys_close_nocancel:42-43` and this same hook while
the interrupted thread owns the lock. Both spinning and futex waiting prevent
that owner resuming. A recursive lock is insufficient because the handler can
mutate/free entries while an outer traversal retains them. Deferring normal
signals plus explicit fork quiescence/reset is one design direction, but must
also account for internal realtime RPC/S2C activity and lock ordering with the
named and kqueue registries. It is beyond an unqualified primitive swap.

Decision: **no lock implementation commit**. This follows the brief's “If it
is not correct, explain why” branch. A future change should first supply fork
and signal semantics with host tests for child close while another thread owns
the lock, close from a handler interrupting traversal, normal concurrent close
versus delivery/registration, and callback reentry after unlock. It should not
claim this removes the independently observed reply-lifecycle failure.

## Validation and limits

Eight focused existing saved-reply tests pass, exit 0, 1.603 seconds of unittest time:
`python3 -m unittest discover -s tests -p 'test_saved_reply*.py'`.
`tests.json`, `tests.stdout`, and `tests.stderr` retain the command and receipt.
They cover the collision guard/ring and probe preparation; they are not an
end-to-end r10 diagnosis or validation of a new lock. No broad suite was run,
as directed by the brief. No live acceptance result is claimed.

One exploratory filename search mistakenly traversed `.cache/large`; it was
terminated. Subsequent accesses used named trees and explicit bounded offsets.
It made no file changes or container calls.

The commit for this result contains only this report and its offline receipts.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
