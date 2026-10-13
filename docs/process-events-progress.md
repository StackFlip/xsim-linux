## Status
Blocker: Original daemon startup and GUI acceptance remain unverified after the process source component passes.
Evidence: .cache/evidence/native-process-events-acceptance/verification.json
Next: Use the accepted provider for original startup and muxed Mach notification source tests in the owned bootstrap and display domains.

## Real process events and engine selection

The unchanged launchd_sim witness in
`.cache/evidence/bootstrap-v13-core/verification.json` stopped at process-filter
registration for its actual xpcproxy child. The named-workloop adapter's filter
list omitted EVFILT_PROC. Darling already has a process channel that queues
actual fork, executable replacement and process-death events.

The adapter now routes that channel. Its libkqueue process modification sends
the requested process flags, updates the note's filter mask and keeps an
internal process-death subscription for descriptor cleanup. The old client
sent EPOLLIN value 1 as the subscription mask, which discarded a real exec
notification. Server debugger evidence is
`.cache/evidence/native-process-events-debug/server-exact.json`.

Only NOTE_EXIT, NOTE_FORK and NOTE_EXEC have backends here. Exit status,
exit details, signals and legacy tracking reject with ENOTSUP 45. A missing
process reports ESRCH 3. Modern fork and exec notifications carry no invented
PID or status in their data field. The flag meanings are documented in
[Apple's event header](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/sys/event.h).

Host public kevent64 reached the older coalesced weak libkqueue implementation
in the captured modification witness. Workqueue and named-workloop code now
call their linked xsim engine and its queue cleanup API directly. Public
kevent_id remains the original entrypoint. The broad host-provider weak-binding
experiment stalled Darling's initial host launch and was removed from source;
its failed installation evidence remains under
`.cache/evidence/native-process-events-install-v14c/`.

## Actual callbacks and the stale receipt

V14e passes real host and platform7 child exec/death through the selected engine
and public named-workloop callbacks. A pipe handshake waits for actual child
main before registering, so the initial loader handoff cannot masquerade as
the requested subsequent exec. The real child finally exits37 and is reaped.
Cold original runtime loads make each platform7 lifecycle take about 61 seconds.
Evidence is `.cache/evidence/native-process-events-focused-v14e/`.

The original Simulator libdispatch process source delivered both EXEC and EXIT
callbacks and its registration handler. Cancellation then failed after an
actual delete/re-enable request with flags 0x1a6. A live debugger read found
manager error 70 and a pending thread request, with its manager reference gone.
The worker's returned changes had raced the actual queue state and produced an
ESTALE receipt. Our worker treated that receipt as terminal instead of passing
it to the registered callback. See
`.cache/evidence/native-process-events-debug/cancel-live.json` and
`.cache/evidence/native-process-events-focused-v14e/sim-dispatch.json`.

V14f queues the real change-error receipts and delivers them in a subsequent
callback on that same workloop. The original callback owns its retry. Pending
receipts also prevent premature empty-queue cleanup. A deterministic public
platform7 fixture changes actual shared state from 0x111 to 0x222, receives the
real ESTALE 70 and observed 0x222 in the registered callback, retries deletion
and verifies manager cleanup. It exits zero in 19.89 seconds on server 11992.
No successful kernel answer is substituted for the raced comparison.

## Current owned installation

Owned `xsim-native-aux` uses `native-process-events-v14f-prefix` and
`ios26-process-events-overlay`, with server 11992. Accepted v13 and its prefix
are preserved; `xsim-native` is unchanged. The server, loader, host kernel,
pthread/platform providers and original simulator kernel bridge keep their
accepted v13 bytes. The host/simulator xsim adapters contain the event-engine
selection, process channel and receipt-delivery changes.

Frozen provisional `native-process-events-candidate-v14f/snapshot.json` has
SHA-256 `293bcec29790bff9a7c30162217923fc1ca57a669d4373e41ded0d0d493547f7`.
Every listed file is read-only. The v14e component regression passed all 18
gates on server 10825 before the receipt fix. Original Simulator libdispatch now
delivers EXEC and EXIT, invokes its registration and cancellation handlers once
and permits real child wait/cleanup. That complete source lifecycle exits zero
in 62.04 seconds on the same server. Evidence is
`.cache/evidence/native-process-events-dispatch-v14f/sim-dispatch.json`.
All 74 repository tests passed after the final code change.

## Accepted v14

Frozen `native-process-events-provider-v14/snapshot.json`, SHA-256
`a90f98bdaf1cba5e486fb64316cb73a25e85293445f560a56463cf22fd425c70`, contains
137 read-only files. All production provider bytes match provisional v14f,
so independently installed bootstrap/display v14f prefixes need no reinstall.
All 18 component gates pass on server 11992 without restart. BANK lifetime passes
on that same server with 111 created, 111 released and zero live records.
The original process source lifecycle and deterministic stale-receipt fixture
also pass on that server. Acceptance evidence is
`.cache/evidence/native-process-events-acceptance/verification.json` and
`.cache/evidence/native-process-events-regression-v14f/`.

The packaged host libdispatch process source diagnostic exits 1 before an
adapter process registration reaches the backend. The accepted source
lifecycle is the actual original platform7 libdispatch result. Host selected
engine and public named-workloop component callbacks passed separately.

Display independently repeats the accepted bytes and still observes a
registration-handler timeout for the original muxed MACH_SEND source. The
process source result does not prove that separate legacy-manager path.
Evidence is `.cache/evidence/display-v14f-send-dead/verification.json`.

The first v14e regression invocation used the container's default user against
a root-owned prefix and ran no components. Its permission failures are retained
under `.cache/evidence/native-process-events-regression-v14e/`. The corrected
run uses explicit genuine Linux root. The regression and BANK tools now accept
an explicit prefix owner, preserving their prior default behavior.

This result establishes component contracts. Original service mains,
SpringBoard, an iOS app, pointer input and a Simulator GUI remain unverified.
