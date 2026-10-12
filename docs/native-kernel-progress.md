# Native kernel progress

## Status

Blocker: No original consumer has exercised the accepted auxiliary Mach transport yet; the display's CFPreferences XPC path is proven only by the public probe on v5.
Evidence: .cache/evidence/native-aux-acceptance/summary.json
Next: Hand `native-aux-provider-v5` to the display and bootstrap owners for fresh-prefix installs, then retry the original CGBitmapContextCreate capture on v5.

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
