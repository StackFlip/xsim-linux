# Native kernel progress

- Owned `xsim-native` currently uses
  `/mnt/DATA/xsim-linux-cache/native-proc-partial-copy-prefix` and the separate
  `ios26-partial-copy-overlay`. Server SHA is
  `760b96727c82ba708e89ed9c8665b2d3b7c07e2d106551c543c7505f1b66e916`.
  Original Apple binaries remain read only.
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
- The focused public page-boundary regression finds a real remaining error
  case. A valid56-byte buffer returns56/errno0. An output with28 writable bytes
  followed by28 protected bytes copies exactly28 but still returns56/errno0.
  Expected failure is return0/EFAULT14. Protection and mapping cleanup pass;
  the same server remains live. Evidence is
  `.cache/evidence/proc-partial-copy-verification.json`; the actual local probe
  is `native/proc_partial_copy_probe.c`.
- All15 frozen bundle files remain unchanged and read only. No shared
  Process/server/provider implementation was edited for that regression. Root
  assigns the fix separately. SpringBoard and an actual iOS GUI remain
  unverified; display continues genuine consumers in its own domain.
