# Native kernel progress

## Status

Blocker: Original IOHID workloop execution faults when an ordinary root worker retains anonymous TSD27, while full Simulator service startup remains unverified.
Evidence: .cache/evidence/native-aux-timer-acceptance/summary.json
Next: Trace genuine workloop adoption and ordinary worker routing using the captured original IOHID and bootstrap faults.

- Accepted owned `xsim-native` uses `native-memory-copy-fixed-prefix`,
  `ios26-partial-copy-overlay`, and server SHA
  `55de1b8cf774fc05606434d8cec16662a79a0b5bc9770bf6648e4f6aeeeae64c`.
  Its immutable v4a snapshot is `native-memory-copy-provider-v4a`, with passing
  public identity/fork/exec/UUID and protected-page/control evidence.
- The accepted graphics bundle is
  `.cache/large/bootstrap-proc-verified-provider-v4/snapshot.json`, SHA
  `9a07e7906b64d6b68b892df86fdd89169985d6e353afc2a736fb0f18cf92876c`.
  Reproduction's public process-info/main-UUID/fork/exec/cleanup proof passes in
  `.cache/evidence/proc-identity-complete-installed.json`. The actual mapped
  executable header supplies UUID metadata without a dyld-table dependency.
- Receive-right and retained-send payload cleanup pass; finite-to-infinite
  receive timers no longer retain an obsolete deadline. Their accepted
  receive-only handoff remains
  `.cache/evidence/native-receive-only-handoff.json`. Display independently
  passed that handoff and owns its separate graphics v4 installation.
- Exact-length memory-copy success is fixed and verified. A valid 56-byte
  buffer returns56/errno0; the protected-page case copies28 actual bytes but
  returns0/EFAULT14. Cleanup and the unchanged public identity proof pass:
  `.cache/evidence/proc-partial-copy-corrected.json` and
  `.cache/evidence/proc-identity-memory-copy-fixed.json`.
- Auxiliary Mach work is isolated in `xsim-native-aux`, `native-aux-prefix`,
  `ios26-aux-overlay`, and a new recorded server build. The first real public
  vector/right/payload/legacy/error probe is running; see
  [mach-aux-progress.md](mach-aux-progress.md). Accepted bundles, live existing
  domains, and original Apple files remain unchanged. DATA has206GB free,
  root5.2GB. SpringBoard and an actual iOS GUI remain unverified.
- Auxiliary Mach transport is accepted. The full kernel regression (identity,
  exact/partial memory copy, receive-right handoff, wait timers including
  MIG418, mach_msg2 scalar/vector, workqueue, workloop and poll, bootargs,
  activity, voucher trap, dispatch_async, ulock, the aux transport and bank
  voucher lifetime) passed in `xsim-native-aux` on server
  `b01de33033b7528165cade5cc8fd82841ffebb29875d8cf02ccf5c9a3752a5c9`, PID 26,
  with evidence under `.cache/evidence/native-aux-acceptance/`. The display's
  captured 52-byte complex voucher send with 40 auxiliary bytes, the service
  receive and the synchronous reply receive now pass. The immutable snapshot is
  `.cache/large/native-aux-provider-v5/snapshot.json`, SHA
  `d0148f4deefe2a3e50555a1d11cf2bfe1a9b32e9b9fc628aa74a56834d9c0d46`; v4a and
  `xsim-native` are untouched. Details: [mach-aux-progress.md](mach-aux-progress.md).
- The original display retry on v5 now creates its actual CGBitmapContext, then
  exposes a real server assertion in `mk_timer_create`. Auxiliary metadata had
  reduced the fixed kmsg zone's inline capacity from 152 to 136 bytes, while
  the timer allocation needs 140. The separate capacity patch restores the
  zone to 272 bytes and preserves the original preallocation assertion. Live
  gdb observes the actual inline 152-byte buffer, NULL preallocation union,
  and the compiled 140-byte timer requirement. Public platform7 calls deliver
  three actual 48-byte expiry messages, cancel the exact deadline, preserve
  timeout/rearm behavior, destroy 32 armed timers and continue actual IPC.
  Details: [mach-timer-progress.md](mach-timer-progress.md).
- The new linear auxiliary probe also exposed an actual missing required-size
  result when the primary buffer was too small. The follow-up receive patch
  evaluates actual auxiliary size before the primary-capacity condition.
  Zero/short arenas leave the original queued message intact and report 40
  auxiliary bytes. Three bound polls and one automatic callback receive the
  exact 32 opaque bytes, main/trailer 96 plus auxiliary 40, and residual 32632.
- Accepted `xsim-native-aux` now owns `native-aux-timer-combined-prefix`,
  `ios26-aux-overlay`, and server
  `7e40f7022ba3fe5096428f08490392f19e77106d1c5dea538f589c60412582d3`, PID 673.
  All 17 gates and BANK voucher lifetime pass on this same server without
  restart. The read-only 24-file handoff is
  `.cache/large/native-aux-provider-v6/snapshot.json`, SHA
  `2839475304334b77dfed8cb6da9bdf747452069c7fa825793c484cff3ab46529`.
  The eight loader/kernel/bridge artifacts remain byte-identical to v5;
  only the server changes. Display and bootstrap have the immutable pointer.
- Its independent read-only APFS mount is
  `/mnt/DATA/xsim-linux-cache/native-aux-runtime-mount`, reached through this
  container's `/ios-mount` symlink. The byte-for-byte original DMG backing is
  `runtime26-original-readonly.dmg`, mode 0444, original SHA
  `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.
  Actual mount options include `ro`, with uid/gid 1000. Evidence:
  `.cache/evidence/native-aux-runtime-remount/verification.json`.
  Other owners' live prefixes, frozen v5/v4a and Apple files are unchanged.
- Display independently installs this frozen v6 set into its owned fresh
  prefix and passes the unchanged original CALayer `renderInContext` call.
  Its 256 actual pixels reach Linux Qt, with zero independent PNG mismatches,
  both commands exiting zero and normal cleanup. Evidence:
  `.cache/evidence/original-calayer-v6/verification.json`. This is a diagnostic
  rendering component result; SpringBoard and an iOS application remain unverified.
- The next original kernel/client contract is the dispatch workloop fault in
  `.cache/evidence/hid-v5-spawn-fault/` and
  `.cache/evidence/hid-v5-workloop-state/provider-state.json`. Registration
  supplies all three genuine original libdispatch callbacks. The crashing
  private ordinary worker retains the valid anonymous workloop sentinel -4
  while serial drain expects an adopted actual workloop object. Kernel work
  must establish the correct routing and thread state; a guessed TSD pointer
  would not satisfy that contract. Simulator services and GUI remain unverified.
