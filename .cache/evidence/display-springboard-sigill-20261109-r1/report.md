# SpringBoard SIGILL: provider semaphore RPC failure while closing a resource directory

Offline result, 2026-11-09. Brief SHA-256:
`e1e041755af2d65deba19f3c5a6844e30fb93d3814e51fd0593348977ce625d1`.
No container command, original process launch, attach, or Apple-file modification
was performed. No progress note, PORTING gate, metrics, or acceptance changed.

## Finding

The retained SIGILL at **15:54:16.862809 UTC** is the `ud2` at provider
**`libsystem_kernel.dylib:0x48a8a`**, in **`___simple_abort`** (C name
`__simple_abort`, entry `0x48a70`). It is not a trap instruction in an Apple
framework. The containing original process was SpringBoard, Linux PID **11348**,
start ticks **19980587**, Darwin PID **100**, image SHA-256
`e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.

The immediate cause is **a failed provider semaphore RPC returning -70,
Linux ECOMM**, while the workqueue close hook acquired its event lock.
The exact origin of ECOMM inside the RPC exchange remains unknown. This is a
compatibility-provider/transport failure, not evidence that semaphore_wait lacks
a backend, nor proof of a wrong XNU semaphore result. The missing CoreUI catalog
is the surrounding resource lookup; it is not the instruction that crashed.
There is no demonstrated causal link to the dropped HID events.

Three independent retained facts agree:

1. `summary.json` in the r10 evidence records PC `0x7144b8014a8a`; the retained
   process map resolves it to file offset `0x48a8a` in libsystem_kernel.
   The authenticated frozen bytes there are **`0f 0b`** (`ud2`).
2. SpringBoard's stdout, line **23**, says
   **`semaphore_wait failed (internally): -70`**. Line 24 subsequently says
   `mach_msg_overwrite failed (internally): -70`, without a timestamp or thread;
   that second line is not used to explain this stack.
3. The raw stack independently retains the wait result. The caller frame pointer
   is `0x714318565590`; its `rbp-0xc`, address `0x714318565584`, contains
   **`ba ff ff ff`**, signed int **-70**. At `rbp-8`, address
   `0x714318565588`, it retains semaphore argument **0x1007 (4103)**. The offsets
   come from the actual wait implementation's disassembly, not a guessed ABI.

## Trap and caller decompilation

REA/Ghidra **12.1.4** decompiled the frozen provider without executing it.
Full tool evidence, identities and limitations are retained in
`rea-0x48a70.json`, `rea-0x68dc0.json`, and `rea-rpc-explicit.json`.
Evidence IDs respectively:

- `ev_7454bef1fc16088a86b02eba71cfb41286a82ac645f881c2d073be746a077858`
- `ev_b31eda02bbcf888768d0846dc6f8efec04ebb27a38e32a2ef506d155a25d6be8`
- `ev_11ad8e0ac13631f683bc88d82ef2bf81c1e2b4fb88cef5b17e644b5c5709519b`

Equivalent readable pseudocode (the JSON files preserve Ghidra's exact text):

```c
void __simple_abort(void) {                  // 0x48a70
    sys_kill(sys_getpid(), 6, 1);
    __builtin_trap();                       // 0x48a8a: ud2
}
int semaphore_wait_trap_impl(uint32_t name) {// 0x68dc0
    int result = dserver_rpc_semaphore_wait(name);
    if (result < 0) {
        if (result == -4) return 14;        // EINTR -> KERN_ABORTED
        __simple_printf("semaphore_wait failed (internally): %d\n", result);
        __simple_abort();                   // call 0x68e07, return 0x68e0c
    }
    return result;
}
```

`abort-disassembly.txt` and `wait-disassembly.txt` preserve LLVM 19 output,
including the precise calls and bytes. The abort first requests signal 6 and
then traps if that call returns; the retained evidence establishes the SIGILL,
not the result or delivery of that preceding signal request.

## Complete retained stack and authentication

**Every retained entry**, including the two null terminators, is resolved in
`symbols.json`, entries **0–37**. Each nonnull row contains the original absolute
PC, original file offset, unslid x86_64 address, symbol, displacement, instruction
bytes and local image path. Entry 0 is the fault PC; 1–37 are the retained frame
chain. Symbols for return PCs use `PC-1` so a call returning exactly at the next
symbol is not misattributed. These are symbol-table resolutions of a frame-pointer
chain, not a claim of complete unwind information or omitted inlined functions.

The chain is:

```
 0 __simple_abort (fault)
 1 semaphore_wait_trap_impl
 2 _darling_mach_syscall
 3 xsim_workqueue_closed_fd
 4 sys_close_nocancel
 5 _darling_bsd_syscall
 6 _CFBundleReadDirectory
 7 _createQueryTableAtPath
 8 _copyQueryTable
 9 _copyResourceURLsFromBundle
10 _CFBundleCopyFindResources
11 CFBundleCopyResourceURL
12 -[NSBundle URLForResource:withExtension:subdirectory:]
13 -[NSBundle pathForResource:ofType:inDirectory:]
14 __RunTimeThemeRefForBundleIdentifierAndName_block_invoke
15 PerformBlockWithThemeRefCache
16 +[CUIThemeFacet themeNamed:forBundleIdentifier:error:]
17 -[CUICatalog initWithName:fromBundle:error:]
18 -[_UIAssetManager _initWithName:inBundle:idiom:lock:allowMissingCatalog:type:]
19 +[_UIAssetManager assetManagerForBundle:]
20 +[UIImage imageNamed:inBundle:variableValue:withConfiguration:]
21 +[UIImage imageNamed:inBundle:compatibleWithTraitCollection:]
22 +[UIImage imageNamed:inBundle:]
23 -[BBSectionIcon(UserNotificationsUIKit) nc_imageForFormat:scale:userInterfaceStyle:usedUserInterfaceStyle:]
24 +[NCNotificationSectionSettings(Bulletin) notificationSectionSettingsForBBSectionInfo:]
25 -[NCBulletinNotificationSource observer:updateSectionInfo:]
26 __32-[BBObserver updateSectionInfo:]_block_invoke
27 _dispatch_call_block_and_release
28 _dispatch_client_callout
29 _dispatch_lane_serial_drain
30 _dispatch_lane_invoke
31 _dispatch_root_queue_drain_deferred_wlh
32 _dispatch_workloop_worker_thread
33 worker
34 _pthread_start
35 thread_start
36 null
37 null
```

Apple images are read from the existing read-only host runtime mount. Their
universal-file and x86_64-slice SHA-256 values are both recorded under `images`
in `symbols.json`. Each Apple universal file starts its x86_64 slice at **0x4000**;
the recorded Linux mapping offsets include that displacement. For example,
CoreFoundation file offset **0x2a4e3** is x86_64 address **0x264e3**,
`_CFBundleReadDirectory+0x181`, not a character-set routine at 0x2a4e3.

Provider files are read from frozen
`/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/provider-final`,
and each used provider's hash is checked against its manifest. The script does
not trust the restored live prefix, whose installed files can change after r10.
Manifest SHA-256 **`0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`**.
Key full-file hashes:

| Image | SHA-256 |
| --- | --- |
| libsystem_kernel.dylib | `635a2432a336446d7d8893e51e271fc99df88720b359c7901f9bfea54ab17617` |
| libxsim_kernel_base.dylib | `8fe422abb39f6d4f0ee9529729fec96ee5c868fa3e530a3deeba10920010f91b` |
| CoreFoundation | `ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9` |
| Foundation | `1cb3f62a9e8ccfb1b01e456beefb6affc2f6d1ba22c7c8c401f5c7b76e1618c6` |
| CoreUI | `a91330f4743fc7548fce0eac8def86a2be3b6a043a4c765b84e7c3fd447a070a` |
| UIKitCore | `ab72dd34f415e282c64676b8b15656ea4a8138bc49019cfe9ddf36cd19408ae8` |
| UserNotificationsUIKit | `ae8ea4775ef56df27bafcbdcc53f9d535665d074d7683808cba53b032f672c64` |
| BulletinBoard | `9be06d2c1e16917f1b0f9eb45c610894852ea321b06ac6417fa9e7b4af5a5b88` |
| libdispatch.dylib | `c8916ca8cc53d106df692b89a087324a6ce0b7b74e0772d95b6f1fbf3351c459` |
| libsystem_pthread.dylib | `4150c8d1a39a0c5c54268c1fff5cefcee62b275ebb3e008e2a26dc9f74c01209` |

Original DMG hash is inherited from r10's authenticated runtime provenance,
not remeasured: `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
Original process/map receipt:
`/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r10/original-11348-19980587.json`.

## Cause boundaries and kernel contract

The provider close hook at `0x8d80` reaches its semaphore call at **0x8db8**,
return **0x8dbd**, before `xsim_workloop_closed_fd`. It acquires the global
`event_lock`; the retained 4103 argument is consistent with that call.
Repository source `native/workqueue.c:64-66,77-90` describes this gate.
The measured trap is in the lower-level provider, before the close hook could
receive a nonzero Mach result and reach its own separate trap at **0x8e91**.

For source citations below, `SOURCE` means
`/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/source/darlingserver`.
`SOURCE/scripts/generate-rpc-wrappers.py:467-469` assigns semaphore_wait a real
XNU trap path and permits interruptions; the source generates invocation of
that trap, not an unsupported-call stub. Its RPC checks at **1476–1522** return
the communication error for short sends, short replies, a mismatched reply
number, or a wrong reply size. The exact frozen binary's explicit RPC decompile
expects send length **20**, reply number **60 (0x3c)** and reply length **8**;
failed checks return **0xffffffba (-70)**. Negative send/receive results are also
propagated, and a structurally valid reply's code is returned unchanged. Thus
**the saved -70 alone cannot select one check or establish the wire reply**.

XNU reference (read-only tag `xnu-12377.1.9`):
`/home/sal/repo/apple-oss-distributions/xnu/osfmk/kern/sync_sema.c:605-618`
converts awakened/interrupted/timed-out/restarted waits into Mach result codes;
`:841-855` resolves a named semaphore and returns the actual wait result.
The observed internal negative ECOMM is not evidence of one of those wait
outcomes. No change to XNU answers is proposed.

At **15:53:24.631546**, SpringBoard thread Darwin **2145** logs that
`com.apple.RPUserNotificationAppSignIn` lacks `Assets.car`; at **15:53:27.101681**
and **15:53:29.871732**, that thread reports no theme registered with id 0.
`asset-excerpt.txt` preserves those lines. The image-loading stack is consistent
with this work, but no retained path argument proves that the final directory
close concerns that same bundle. The last stderr line is **15:54:14.236824**;
it contains no exception/assertion reason for the fault.

The bounded last **4,000,000 bytes** of the existing 30 GB server log are retained
at `large/server-tail.txt` (first partial line around **15:54:12.35**, last
**15:54:17.116709**). In addition to unrelated unsupported-thread-policy warnings,
it records a saved-reply collision for this process and thread **Linux 14149 /
Darwin 2145**, at **15:54:17.049733**, after the observed fault. The existing
reply is number **4**, code 0, length 8; incoming is number **35**, code 0,
length 12. See `server-collision-excerpt.txt`.
`SOURCE/src/thread.cpp:1694-1715` identifies these as the saved-reply ring dump,
not a fresh chronological receive trace. The dump timestamp follows the fault
by about **187 ms**; older ring events inherit the dump time. This is a concrete
related RPC-lifecycle symptom, but it does not prove which message semaphore_wait
received, or that this collision caused the earlier ECOMM. Neither missing
catalog nor HID failure is established as the transport failure's cause.

## Narrow next capture (design only)

Reuse the owned display prefix/composition and a single original SpringBoard
lifetime. Authenticate the original and provider hashes and load maps again.
Qualify the observer offline against a host program that raises SIGRTMIN+1,
a breakpoint trap, then a fault; keep its implementation in tools/ with tests.

Capture only the failing worker's **semaphore_wait RPC 60** for semaphore
**4103 if unchanged**. At `_dserver_rpc_explicit_semaphore_wait`, retain thread,
socket FD and identity, request header, and the caller chain. At its existing
bad-send/receive branches retain raw signed send/receive result, returned byte
count, reply number/code and actual 8-byte header; at return retain EAX.
Correlate server request/reply and saved-reply transitions by thread, socket
address and ring sequence. Arm the terminal capture at
`semaphore_wait_trap_impl+0x36` (**0x68df6**) before printing/abort, with locals,
then the fault PC. Disassemble/decompile these exact frozen sites before the
live run. Do not replace results or change scheduling to turn the failure into
success. Normal-signal handling, at most three recorded attempts, disk floor,
and owner cleanup follow the repository rules. This report does not launch that
capture or supply a new unqualified debugger.

## Reproduction and validation

`tools/analyze_display_sigill.py` reads only retained files; its exact command,
input hashes, elapsed time (**10.404324503 seconds**), exit code **0**, frozen
manifest hash and complete output are in `symbols.json`. It verifies all 35
nonnull retained return entries plus the fault PC against the original maps,
including the already-recorded offsets. `commands.txt` records the remaining
offline commands. Stdout/stderr and elapsed time for **3 focused passing tests**
are in `tests.stdout` / `tests.stderr`. These cover fat-file offset translation,
the return-PC symbol boundary, and rejecting unbacked offsets. No full-suite or
live-validation claim is made. The REA session was closed after preserving its
decompilation evidence. No changes were made to the parallel HID worker's files.

Model ID: **gpt-6.1-sol** (OpenAI, high reasoning effort).

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
