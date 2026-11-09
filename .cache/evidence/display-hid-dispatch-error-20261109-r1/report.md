# Offline diagnosis of the HID dispatch error

The leading explanation is a **missing server-side HID event queue**. Original
backboardd registered SpringBoard's connection successfully, then logged failure
to create its Mach memory entry with `0x2e` (`KERN_NOT_SUPPORTED`). The original
IOKit dispatch routine returns `0xE00002BC` when that connection has no queue.
The frozen kernel implementation rejects the exact `0x60003` named-create
permission that IOKit requests. This is a strongly supported static/log join,
not a captured queue-pointer value at the tap. The next observer below closes
that remaining gap without changing providers.

The destination's `(null)` name is a separate, likely Sandbox preflight failure.
It does **not** mean SpringBoard failed to register: its HID connection attributes
explicitly contain `bundleID = "com.apple.springboard"` and `pid = 100`.

## Scope and provenance

Brief SHA-256 verified:
`2382ecabe418bfdbdfb856b09d01f0e3e4aa84bc83858a3ce2a7d3c3d7859fc9`.
Offline only: no container invocation, attach, original launch, provider change,
progress-note edit, metrics change, or acceptance claim. The separate SIGILL
investigation's files were not touched. Apple images were read from the read-only
host runtime mount; byte-preserving x86_64 extraction was only for analysis.

`images.sha256` records full original and thin-slice hashes:

| Image | Original universal SHA-256 | x86_64 slice SHA-256 |
| --- | --- | --- |
| IOKit | `4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f` | `1e58b06c4e09a9117a01e73f69a96659e93dfd848e46b1435af5751682a03b69` |
| BackBoardHIDEventFoundation | `34f4c83e38f72963c3274b20be7b2ce2d4100a758d5c92d0934950ba8fa9ad64` | `cb5bc61ee2f2ed8f51c4ec55e9ff35d19cef44a5f47ef7ccda0f69604fbfab5b` |
| BaseBoard | `9e4418b0654caae10395e37a38e937c98fe0183e50673842a96dcecce2d01699` | `b2d44ff06baf92ebb2637a02610858a025275759b505e82e74fdd8d677cd3a4a` |

Addresses below are unslid x86_64 Mach-O virtual addresses, not runtime PCs.
`large/{iokit,bk,baseboard}.asm` retains LLVM 19 disassembly. REA/Ghidra 12.1.4
decompilation requests, complete responses, limitations, stderr and elapsed/exit
receipts are under `*-decompile/`; text extractions are `*-pseudocode.txt`.
These are derived pseudocode, not Apple source. Assembly controls ABI, branch
and return-value conclusions where inferred pseudocode is incomplete.

Inherited r10 identity: backboardd original SHA
`f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f`,
SpringBoard `e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.
Kernel snapshot `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`;
display snapshot `6a2b15f706b2c7ecee7b8f97d648ae16e451023bae9be3a05e531388d0bef48f`.
These live identities and DMG hash are inherited from r10's report, not newly
authenticated against a process in this offline task.

## Dispatch branches and transport

BackBoardHIDEventFoundation `-[BKHIDClientConnection sendEvent:]`, `0x7cf3`,
loads and retains the connection at object+`0x10`, rejects a null connection
without calling IOKit, and calls `IOHIDEventSystemConnectionDispatchEvent` at
`0x7d78`. Return is tested at `0x7d7d`; the nonzero return is saved at `0x7d81`
and printed verbatim by the logging path at `0x7dd2`/`0x7de4`. Thus the measured
error is IOKit's return, not a caller's translation of some other status.

IOKit public `IOHIDEventSystemConnectionDispatchEvent`, `0x8a358`, initializes
its result register R15D to `0xE00002BC` at `0x8a388`. Its direct paths retaining
that result are:

| Condition | Decision site | Consequence |
| --- | --- | --- |
| Null connection | `0x8a38e–0x8a391` | Return default error at `0x8a797`. Caller above normally excludes this. |
| `CopyQueue(connection)` returns null | call `0x8a39d`, test `0x8a3a2–0x8a3a5` | Return default error; no enqueue, send, or event-mask test occurs. |
| Installed connection filter returns null | `0x8a3dd–0x8a3e8` | Release queue, return default error. |
| `IsNotificationEvent(event)` returns true | `0x8a3f1–0x8a403` | Call QueueNotify then release queue, retaining default result. This helper requires event type 1 and integer fields `0x10000 & 0xffff == 0xff1c`, `0x10001 & 0xffff == 0x30`; it does not describe the measured type-11 digitizer. |

`__IOHIDEventSystemConnectionCopyQueue`, `0x5a6ae`, locks connection+`0xe4`,
loads connection+`0x18`, retains it if nonnull, unlocks and returns it. An event
type missing from connection+`0x120` increments +`0x128` and returns **zero**
(`0x8a408`); it cannot explain this error. No direct entitlement or connection
type check occurs in the public dispatch routine.

The private wrapper `__IOHIDEventSystemConnectionDispatchEvent`, `0x8a2ca`,
has another null-connection default-error path at `0x8a351`. Its +`0x100`
policy gate may deliberately skip digitizer delivery, increment +`0x128`, and
return zero. Otherwise it tail-calls the public function. The measured caller
imports the public function, so the private wrapper's gate is not the logged
failure site.

The ordinary event path calls `IOHIDEventQueueEnqueue` (`0x87b33`) at
`0x8a43b`; the unmodified result is saved at `0x8a440`. Queue stopped/not started
or its +`0x98` gate returns `0xE00002CD`, not the observed generic error.
`__IODataQueueEnqueue` (`0x9c04`) returns `0xE00002E8` for insufficient room or
oversized input and `0xE00002E7` for invalid head/tail bounds. These paths are
not translated to `0xE00002BC`. They would also enter IOKit's distinct enqueue
error/drop-accounting path, unlike an absent queue.

Actual event bytes use the mapped shared queue. The notification helper
`_IODataQueueSendDataAvailableNotification`, `0x9f1a`, sends `mach_msg` at
`0x9f64`, with options `0x11` (SEND_MSG | SEND_TIMEOUT) and timeout zero.
Missing notification remote port returns zero. Other raw Mach send failures
can propagate through enqueue; `MACH_SEND_TIMED_OUT` (`0x10000004`) is explicitly
converted to zero at `0x87c38–0x87c43`. Invalid-destination
`MACH_SEND_INVALID_DEST` is `0x10000003`, not `0xE00002BC`. There is no conversion
of those failures to the generic IOReturn in this path. Dead/invalid notification
ports and a full queue therefore do not fit the particular logged return.

## Queue creation and frozen provider mismatch

IOKit MIG handler `_io_hideventsystem_queue_create`, `0x8d865`, finds the
connection and calls `IOHIDEventQueueCreate(allocator, 1, requestedSize, 0)` at
`0x8d8da`. A null result at `0x8d8df` skips `SetQueue`; the handler nevertheless
returns zero at `0x8d918`, leaving its output memory handle zero. This explains
how successful registration can coexist with a silently absent delivery queue.

`IOHIDEventQueueCreate`, `0x8769f`, type 1 branch, requests:

```
mach_make_memory_entry_64(mach_task_self(), &roundedSize,
                         0, 0x60003, &queue->memoryHandle, 0)
```

Call `0x87727`, return/test `0x8772c`, failure target `0x8791f` prints
`unable to make mach memory entry. (%08x)` and returns null after cleanup.
Only success proceeds to `mach_vm_map` at `0x87760`. Thus the observed memory
entry error precedes mapping, queue fullness, and notification sends.

Frozen source root **K** =
`/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/source/darlingserver`.
`K/duct-tape/src/memory.c:687–705` clears output size/handle, then accepts only
the implemented SHARE/COPY flags and rejects this request as
`KERN_NOT_SUPPORTED`. The flag expression at lines 702–703 evaluates
`0x60003 & ~(VM_PROT_ALL | MAP_MEM_USE_DATA_ADDR)` to `0x60000`, which is neither
the accepted SHARE flag `0x400000` nor a COPY request. This happens before the
source-mapping checks at lines 714 onward; offset zero is not the reason here.

Read-only XNU reference root **X** =
`/home/sal/repo/apple-oss-distributions/xnu`, tag `xnu-12377.1.9`:
`osfmk/mach/memory_object_types.h:440` defines MAP_MEM_NAMED_CREATE `0x020000`,
`:441` defines MAP_MEM_PURGABLE `0x040000`, and `:445` defines SHARE `0x400000`.
The request is NAMED_CREATE | PURGABLE | READ | WRITE. `osfmk/mach/kern_return.h:298`
defines KERN_NOT_SUPPORTED 46; `iokit/IOKit/IOReturn.h:141` defines generic error.
This investigation does not implement named creation or recommend pretending
an unsupported operation succeeded.

## Why the name is `(null)`

Do not conflate two different names. The HID connection's `procName` is copied
from its client's properties dictionary by IOKit `0x59a3c–0x59aa0` and read from
connection+`0x98` by `IOHIDEventSystemConnectionGetProcName` (`0x5a64b`). R10
prints that name as **mldr**, not null. Its independent attributes dictionary
has the correct SpringBoard bundle ID.

The human-readable destination description uses BaseBoard
`BSProcessDescriptionForPID`, `0xb642e`, which formats the result of
`BSProcessNameForPID(pid)` with the PID. BackBoardHIDEventFoundation's
`-[BKHIDEventDeliveryManager _lock_processDescriptionForPID:]`, `0x12211`,
calls that helper at `0x12269` and caches the description. A nil name produces
the observed `(null).100` text; no task-name-port failure is implied.

For a foreign PID, `BSProcessNameForPID` first calls
`_BSShortBSDProcessInfoForPID` (`0xb5f23`): Sandbox preflight, then
`proc_pidinfo(pid, 13, 0, buffer, 64)` at `0xb5f6b`. Fallbacks are
`sysctl([CTL_KERN,KERN_PROC,KERN_PROC_PID,pid],...,size=0x288)` at `0xb635f`
and `proc_pidpath` at `0x4520e`. **Each is guarded by the same preflight.**
`BSSandboxCanGetProcessInfo`, `0x44163`, performs a dispatch-once
`sandbox_check(getpid(), "process-info-pidinfo", SANDBOX_CHECK_NO_REPORT)`
at `0x441c1` and caches `return == 0` at `0x441c8`.
The kernel-facing operation is `__sandbox_ms("Sandbox", 2, request)` through
BSD syscall 381, `__mac_syscall` (XNU `bsd/kern/syscalls.master:563`);
the subsequent, normally skipped short-BSD query uses syscall 336,
`proc_info` (`syscalls.master:513`).

`K/src/sandbox.cpp:140–171,208–260` handles Sandbox check request 2. Its
operation whitelist omits `process-info-pidinfo`; line 260 returns raw -78
(unsupported) for an otherwise valid request, with no allow-result copyout.
An unestablished confinement state can return -45 earlier at line 171.
Either is a nonzero preflight, making BaseBoard cache false and skip all three
name probes for a foreign PID. This is the leading explanation for null, based
on exact original branches and the frozen provider source. R10 did not trace
the check's return, so -78 rather than the earlier -45 is not claimed measured.
The absence of a short-BSD/proc-info failure log is compatible with skipping
the probes at the preflight.

## Retained-log join and limits

Source logs: r10 `ui-logs/com.apple.{backboardd,SpringBoard}.stderr.log`.
Line-numbered excerpts are `r10-hid-excerpts.txt` and
`r10-springboard-excerpts.txt` in this directory.

- backboardd lines 733–748, 15:30:25: Passive connection
  `0AA9AA0D-C790-47A5-9B53-3DBDF810DD9F`, PID100, entitlements `0x18`,
  IOHID connection `0x7f90f9f17a90`, task port `0x7B03`, bundle ID
  com.apple.springboard, successfully initialized and added.
- Line 749, 15:30:25.667818: memory-entry failure 0x2e, about 48 ms after
  addition. Similar failures follow other client registrations at lines
  66, 371, 597 and 602, supporting a common queue-creation limitation.
- SpringBoard lines 461 and 591 record HID observer/delivery-manager
  activation. These are real registration/activation logs, not proof of a
  usable mapped event queue.
- backboardd lines 1007–1012 and 1028–1033 contain the eight dispatch errors
  after the Settings and Calendar tap phases. No `Event enqueue error`
  appears in this backboardd log. Null queue is therefore much more consistent
  than a full/stopped queue or failed notification send.
- Notification result `0x10004003` at lines 87–306 belongs to the different
  backboardd PID99 connection UUID786CA075, before SpringBoard registration.
  It is a receive-class Mach code; it is not evidence that SpringBoard's tap
  notification send failed with `MACH_SEND_INVALID_DEST` (`0x10000003`).

R10's candidate ownership server stdout/stderr contain un-timestamped
connection-refused (-111), rlimit/rootless warnings, and
`Client-pushed reply overwriting existing saved reply`. They lack event/thread
correlation here and do not override the queue-creation evidence. They are
not assigned as the cause of the tap error or of the separately investigated
SIGILL. The dispatch-time queue pointer and exact Sandbox-check return remain
unmeasured.

## Narrow next live observer design (not attached here)

Use the same owned display composition and one tap. Freshly authenticate
backboardd's PID/start ticks and the mapped IOKit and
BackBoardHIDEventFoundation hashes; compute each slide from matching Mach-O
segment/file-offset mappings, and verify original instruction bytes at every
site. Never reuse r10's heap pointer or assume its addresses remain mapped.

The decisive observation needs only three sites, armed after home is ready:

1. IOKit `0x8a358` entry: record TID, monotonic timestamp, return PC, RDI
   (connection), RSI (event), and, if nonnull, bounded reads of connection
   +`0x18` (queue), +`0x58` (PID), +`0xb0` (type), +`0xc0` (task-name port),
   +`0xc4` (32-byte audit token), +`0x120` (mask), +`0x1c0` (filter).
2. IOKit `0x8a3a2`, immediately after CopyQueue: record RAX, R14 (same
   connection), R12 (same event), R15D. RAX zero with a nonnull connection
   directly proves the missing-queue branch. If RAX is nonzero, additionally
   observe `0x8a3e2` (filter return), `0x8a3f6` (notification predicate), and
   `0x8a440` (enqueue return) to distinguish the remaining candidates.
3. BackBoardHIDEventFoundation `0x7d7d`: record EAX, RBX (retained connection),
   R14 (event), TID and time. Join to the two preceding sites on the same
   thread and pointer pair, proving the value actually consumed by the caller.

No function calls from the debugger, allocations, expression evaluations that
execute target code, or forced return values. Read failures are explicit, not
zero-filled. Disable after the first complete joined error, detach, and let
the owner's normal cleanup run. If the queue is nonnull, read queue+`0x10`
(mapping), +`0x38` (capacity), +`0x94`/`0x98` (state) and at most its three
header words (capacity/head/tail), with bounds checks; do not dump event data.

For the following startup capture only if needed, add IOKit `0x8d8df`
(connection RBX; queue result RAX) and `0x87727`/`0x8772c` (all six
mach_make_memory_entry_64 inputs, pointed-to size/handle before/after, EAX).
At `0x8d903`, SetQueue receives connection RDI and queue RSI. These sites join
the failure to the correct client instead of relying on 48-ms log proximity.
Optional independent name probe: BaseBoard `0x441c1`/`0x441c6`, recording
preflight arguments and EAX; `0xb6195` and `0xb628c` confirm branch/name return.

Qualification requirement: implement the final sites using the existing
`tools/observe_display_backboardd_hid.py` observer conventions, with its own
focused test in `tests/`. A synthetic host fixture must expose equivalent
connection fields and paths, raise SIGRTMIN+1 and a real breakpoint trap, then
fault; assert branch/caller joins, ordinary-signal delivery, fault disposition,
bounded reads, and detachment. The exact final observer bytes and site selection
must pass before any original attach. This report is a design, not a claim
that those new sites are already qualified. The existing observer's synthetic
signal test and REA receipt tests passed here: 4 tests, zero skips, 3.482 s,
exit 0 (`focused-tests.stderr`). No production observer or analysis code was
added, so no new implementation test was manufactured for prose.

Model ID: gpt-6.1-sol

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
