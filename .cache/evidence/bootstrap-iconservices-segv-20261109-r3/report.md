# IconServices SIGSEGV: retained evidence and qualified next capture

The retained r7 evidence confirms three SIGSEGV exits but **does not locate the
faulting instruction, fault address, thread backtrace, or faulting image**.
The last attributed server warnings in all three lifetimes concern
`proc_get_effective_thread_policy:unimplemented flavor`. They do not record the
flavor, caller, return value, or a fault. A kernel implementation gap is present
in the logs, but assigning the crash to it would be speculation. Missing service,
missing file/container, and GPU/Metal causes remain unclassified.

This was offline preparation only: no container launch, original-process run,
attach, provider installation, or Apple-file modification. No mk_timer file,
progress note, PORTING row, or metric was changed.

## Identity and scope

Brief SHA-256: `a48288a32633ad4bc258b954da53661a8051e3ebcfd90af207327d786991898c`.
Original universal `System/Library/CoreServices/iconservicesagent` was rehashed
through the read-only host mount:
`e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876`.
The extracted, unmodified x86_64 slice is `large/iconservicesagent.x86_64`, SHA
`d42c37b437b36a23e4c95ba91e5c1fcd42fccf7ac0853e4846c6892dcc4de63e`.
These static identities do not authenticate any historical process mapping.

The original DMG SHA, inherited from display r7 rather than rehashed, is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
That run used kernel manifest
`f6b20f0e0c21a7bb08a6dd22a3b27e768cd9d1e003a4115a740736d8d06a83fa`,
display manifest
`6a2b15f706b2c7ecee7b8f97d648ae16e451023bae9be3a05e531388d0bef48f`,
and IconServices configuration manifest
`50fde17db63eac430435fde88175034998451599e832db5b66103a91062101e1`.
See `../display-springboard-minutetimer-20261109-r7/report.md` and its
`large/composition.json`, `large/verify-snapshots.json` for provenance.

## Three exits, one shutdown

Source: display r7 `iconservices-launchd.log`, joined to server records by Darwin
PID. Linux PIDs below come from the server's `[P:linux(darwin)]` fields, not a
new /proc or mapped-image authentication. Times are UTC on 2026-11-09.

| Darwin / Linux PID | Successfully spawned | Exit | Seconds after successful-spawn line | Last attributed warning |
| --- | --- | --- | --- | --- |
| 2696 / 119518 | 12:28:10.142819 | SIGSEGV 12:28:56.359934 | 46.217115 | 12:28:55.924508, thread 119609(2727), unsupported effective-thread-policy flavor |
| 2741 / 119634 | 12:29:53.107918 | SIGSEGV 12:31:17.753795 | 84.645877 | 12:31:17.125133, thread 119887(2875), same warning |
| 2924 / 119968 | 12:32:40.337860 | SIGSEGV 12:35:39.873787 | 179.535927 | 12:35:38.105737, thread 120310(3120), same warning |
| 3166 / 120373 | 12:37:25.576521 | SIGTERM 12:39:14.389630, shutdown | 108.813109 | 12:35:42.584456, PthreadCanceled TODO, before successful-spawn line |

The third interval is about **180 seconds**, correcting the brief's approximate
45–140 seconds. The launchd text also says “ran for 0ms”; the table uses timestamp
subtraction rather than treating that field as elapsed time. All four lifetimes
have the launchd assertion `launchd_sim + 101033 ... 0x2d` immediately before the
running state; its presence in a lifetime that reaches shutdown does not locate
a SIGSEGV or prove it causal.

SpringBoard reports NSCocoaErrorDomain 4097 at 12:28:56.134056, 12:31:17.43 and
12:35:38.50–.55, near the respective exits. These are client connection failures,
not agent backtraces. Its iconscache container lookup succeeds at
12:28:57.038388. That rules out neither a later agent-specific storage error nor
a different missing dependency, but it does prevent reusing the old blanket
“SpringBoard cannot obtain this container” diagnosis.

## Crash and stderr search

Both retained `migration-complete` and `shutdown` device and ui-device trees were
searched for `*.ips`, `*.crash`, `core`, and `core.*`. No readable match was found.
Both device trees have an empty `Library/Logs/DiagnosticReports` directory.
`snapshot-crashes.stdout`, `.stderr`, and `snapshot-directories.*` retain results.
The search could not traverse five directories (AddressBook in both snapshots,
runningboard temporary data in both, and shutdown DuetExpertCenter/streams).
A sudo read attempt returned “a password is required”; no permissions were
changed and absence is not claimed inside those directories.

`log-inventory.txt` covers the retained standard log directories and final-log
rotations. There is no dedicated iconservicesagent stdout/stderr file. The
original job has no StandardOutPath/StandardErrorPath. The snapshot
`Library/Logs/launchd_sim.{stdout,stderr}.log` files contain the parent numeric
exec and adapter messages, not the agent's diagnostics. No retained agent-owned
message such as “iconservicesagent launched.” was located. The launchd lifecycle
lines and SpringBoard 4097 messages must not be presented as agent stderr.

## What the server actually records

`server-tail-selected.log` preserves every process-attributed warning for these
four Darwin PIDs in the final 500,000,000 bytes of the 25,251,597,560-byte server
log. This range starts mid-line at approximately **12:25:39.673701**, before the
first xpcproxy spawn at **12:27:34.535148**, and ends after shutdown. Its line
numbers are relative to that tail, not the full file. The extraction returned 0,
took 0.68 s, and has 6,989 lines. Earlier full-file scans were interrupted (130)
and are not negative evidence; the bounded tail covers the requested lifetimes.

| Darwin PID | PthreadCanceled TODO | Unsupported effective-thread-policy flavor | task_update_boost_locked stub | task_policy_update_complete_unlocked stub |
| --- | ---: | ---: | ---: | ---: |
| 2696 | 335 | 173 | 0 | 0 |
| 2741 | 966 | 1416 | 2 | 2 |
| 2924 | 966 | 3108 | 2 | 2 |
| 3166 | 17 | 0 | 0 | 0 |

These are all message categories in the selected rows (`server-warning-counts.txt`).
No selected line records ENOSYS, -38, a missing file, Metal/GPU failure, or a
requested service name. The last policy warnings precede launchd's crash notices
by 0.435426, 0.628662 and 1.768050 seconds. They are **not demonstrated last calls**:
the server was at warning level, and successful operations need not log at all.
The many PthreadCanceled lines similarly do not establish cancellation as cause.

Read-only XNU reference is commit
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, tag `xnu-12377.1.9`.
`osfmk/kern/thread_policy.c:2355–2441` implements
`proc_get_effective_thread_policy` as an internal policy-flavor switch. Thus this
warning is not itself the name of an unimplemented user syscall, nor enough to
choose one. `bsd/uxkern/ux_exception.c:68–73` maps bad-access/invalid-address to
SIGSEGV in XNU, but the Linux-hosted launchd exit notice supplies neither that
Mach exception nor its code/subcode. SIGSEGV alone cannot identify an image.

## Static preparation, not a fabricated faulting frame

Ghidra 12.1.4 decompiled the original x86_64 entry at **0x1000015de**;
`decompile-main.stdout`, `.stderr`, `.time` retain output (exit 0, 27.58 s).
LLVM disassembly is `iconservices-disassembly.txt`. The entry conditionally emits
“iconservicesagent launched.” (call 0x100001626) and the service-start message
(call 0x1000016bc), creates the service object using `com.apple.iconservices`,
then calls `_dispatch_main` at **0x10000173b** (stub **0x10000738e**).
Ghidra merges subsequent code into the entry after this nonreturning call; only
the entry prefix through 0x10000173b is used here. The next independent prologue
is at 0x100001740. No branch in this static output is claimed to have faulted.

A faulting function cannot responsibly be decompiled until a captured PC and
mapping identify it. Linking Metal, IconRendering and RenderBox does not show
execution in any of them. This report supplies entry decompilation as preparation
and explicitly leaves the faulting-function requirement unresolved.

## Narrowest qualified next capture — designed, not run

Use existing `tools/bootstrap_signal_target.py` to select a fresh executable
mapping ending `/RuntimeRoot/System/Library/CoreServices/iconservicesagent`.
Require one candidate with TracerPid 0; record /proc stat birth ticks, cmdline,
status and maps, the original mapped image SHA above, and provider manifests.
Do not use these historical numeric PIDs as attachment targets. The live owner
must reproduce on its own prefix; bootstrap must not attach to display's domain.
Check the disk floor before that future launch.

Attach **only that process** with existing `tools/bootstrap_signal_observer.py`,
passing its recorded birth ticks in XSIM_SIGNAL_CONFIG and repository imports
in PYTHONPATH. This inserts zero breakpoints and does not need a guessed Apple
fault address. It passes SIGRTMIN+1, records SIGTRAP then redelivers a caught trap,
and records SIGSEGV/SIGBUS/SIGILL before detaching with the fault signal pending.
Bound one attachment to 360 seconds from agent-image selection, enough for the
179.5-second observed interval. On a bound, interrupt the observer using the
existing owner-controlled observer lifecycle, preserve its output and detach.
At most three attempts; retain every attempt, including setup failure.

Its fault record includes si_addr/si_code text, PC and registers, faulting-thread
backtrace, raw stack, instruction bytes, maps, authenticated mapped-file SHA,
and Mach-O image VM when available. These resolve the exact missing facts without
server-wide debug logging or a tracer on all tasks. Preserve surrounding server
warnings and launchd timestamps concurrently. Then decompile the **actual** image
and captured image VM, inspect the faulting operand and caller, and design a
second targeted call/return observation only if needed. The signals-only capture
does not promise to reconstruct a successful preceding syscall or XPC request.

The exact existing observer/selector passed host qualification here:
`env -u XSIM_OBSERVER_TEST_CONTAINER XSIM_OBSERVER_FIXTURE_EVIDENCE=.../qualification PYTHONPATH=.:tests python3 -m unittest -v test_bootstrap_signal_observer`.
**4 tests passed, zero skips, 6.663 s test time (6.76 s wall)**. Fixtures raise
SIGRTMIN+1 twice, `int3`, then fault; checks verify handler count 3, mapping hash,
backtrace, zero breakpoints, SIGSEGV delivery, unhandled-trap detach, and bounded
interrupt with thread churn. Receipts and fixture outputs are under
`large/qualification`; `qualification.stdout` lists each directory.
Observer SHA: `5cee11923bb2600a3d8cdc805bdf4ab97e590168428eda50246ad59ad22efac3`.
Selector SHA: `415f5daadeba2731d774285672230843c38a61197dbb428a8a5dfe80ea1027c0`.
Requalify if either or a dependency changes before use. No capture code was added
and no full suite was run; the brief requests focused tests only.

Model ID: gpt-6.1-sol (high reasoning)

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
