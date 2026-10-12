# Native kernel progress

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
