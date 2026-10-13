# Preallocated Mach timers

## Status

Blocker: The original timer consumer and CALayer diagnostic pass, while full Simulator service startup and iOS screen rendering remain unverified.
Evidence: .cache/evidence/original-calayer-v6/verification.json
Next: Continue original IOSurface and SFB consumer verification on immutable v6 while kernel work traces the separate original workloop fault.

## Original failure and allocation contract

The unchanged Apple CoreGraphics call creates its original CGBitmapContext on
v5. The later original CALayer call makes the real `mk_timer_create` request,
which aborts the server in `ipc_kmsg_set_prealloc` at its retained assertion
`kmsg->ikm_prealloc == IP_NULL`. Display captured the actual object and stack
in `.cache/evidence/original-calayer-v5-timer-fault/fault.json` and
`server-stack.txt`. The object has `ikm_size=140`, an out-of-line data pointer
aliased through the preallocation union, and no auxiliary allocation.

The v5 auxiliary ownership fields add 16 bytes to `struct ipc_kmsg`. The fixed
256-byte zone therefore has 136 inline payload bytes. The compiled timer
message is 56 bytes, maximum trailer 68, and legacy header expansion 8. Its
132-byte allocation request gains 8 bytes of descriptor expansion and needs
140 bytes. Ordinary allocation correctly chooses out-of-line storage, but
preallocated messages require their union for the actual owning port.

`native/patches/darlingserver-mach-aux-inline-capacity.patch` restores the
pre-auxiliary 152-byte inline capacity by increasing the zone to 272 bytes.
The generic allocator, preallocation assertion, actual timer port, clock,
expiration message and original XNU cancellation behavior are unchanged.

The live compiled-state proof is
`.cache/evidence/native-aux-timer-allocator/verification.json`. In the actual
`mk_timer_create_trap` call on server, PID 673, gdb records metadata 120,
inline payload 152, NULL preallocation union and an actual header inside that
inline allocation. Its compiled type sizes yield timer requirement 140.
The real assertion remains enabled and succeeds.

## Installed lifecycle and handoff

`native/mach_timer_probe.c` uses canonical public platform7 `mk_timer_create`,
`mk_timer_arm`, `mk_timer_cancel`, `mk_timer_destroy`, Mach receive and the
actual clock/timebase. It verifies the live original Apple libc UUID and:

- The created timer owns a real receive right.
- Three actual 48-byte expiration messages arrive after their deadlines with
  the original message id and zero data; rearm reuses the preallocated buffer.
- Cancel returns the actual armed deadline and the receive then times out.
- Cancel after cancellation/expiry returns zero; rearm delivers again.
- Thirty-two armed timer creations/destructions release their real ports.
- Non-timer ports return KERN_INVALID_ARGUMENT and destroyed names return
  KERN_INVALID_NAME. Actual IPC still transports its payload after cleanup.

The installed evidence is
`.cache/evidence/native-aux-timer-acceptance/mach-timer.json`. All 17 kernel
gates pass on this same still-live server, alongside the corrected linear
auxiliary gate and BANK task-death/survivor lifetime. The complete acceptance
summary is `.cache/evidence/native-aux-timer-acceptance/summary.json`.

The immutable 24-file handoff is
`.cache/large/native-aux-provider-v6/snapshot.json`, SHA-256
`2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
Server SHA-256 is
`7e40f7022ba3fe5096428f08490392f19e77106d1c5dea538f589c60412582d3`.
All eight prior loader/kernel/provider/bridge artifacts are byte-identical
to v5. The accepted owned prefix is `native-aux-timer-combined-prefix` in
`xsim-native-aux`, with `ios26-aux-overlay`. A new prefix is required when
installing this changed server set. Other live owners and immutable v5/v4a
remain untouched. These are component results, not Simulator boot evidence.

Display independently installs frozen v6 into `display-native-prefix-v6` and
passes the unchanged original CALayer `renderInContext` call. The actual 256
pixels transfer to Linux Qt with zero independent PNG mismatches, both client
and viewer exit zero, and normal cleanup completes. The evidence is
`.cache/evidence/original-calayer-v6/verification.json`. The diagnostic now
crosses its actual timer consumer; it does not render SpringBoard or an iOS app.
