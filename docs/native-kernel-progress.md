# Native kernel progress

- Owned live container: `xsim-native`; prefix
  `/mnt/DATA/xsim-linux-cache/native-bank-fixed-prefix`. Read-only Apple runtime
  plus our platform-7 provider overlay:
  `/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-native-overlay`.
- Current installed artifacts: `.cache/native-kernel-bootargs3/manifest.json`.
  The builder copies source/header bytes before compiling and hashes those exact
  copies. Original Apple binaries remain unchanged. Frozen installed host/simulator providers, checked Darling interposition policy
  and real BANK server are in `.cache/large/native-bank-provider-v1/snapshot.json`.
  The final dead-task voucher cleanup correction is still under test in the
  isolated server domain; this snapshot supports bounded runtime progress.
- Verified: original iOS `truncate` main changes a real file to 4097 bytes;
  public platform-7 event and named-workloop APIs deliver actual pipe/Mach
  payloads and clean up real descriptors; futex timeout/mismatch/contended wake
  preserve the public errno contract. Actual voucher trap70 now allocates an
  XNU user-data voucher with a real send right and reads back `0xfeed1234`.
  Evidence: `ios26-truncate-main-proof.json`,
  `workloop-installed-simulator-provider.json`, `ulock-simulator-provider.json`
  and `voucher-trap-installed-simulator.json` under `.cache/evidence/`.
- Exact current original-XPC blocker: `BANK_CREATE` key3/command610 returns
  kernel4 on the earlier server without a BANK manager. Original libdispatch then
  executes its documented fatal branch. Live return/stack:
  `.cache/evidence/ios26-xpc-voucher-result-stack.txt`. The actual lookup and
  original Apple host serializer mode0/version5 already pass. Reproduction now proved real BANK recipe/port lifecycle and a two-Darwin-task
  roundtrip; the new server is installed for an original-XPC retry. Accounting
  and persona policy remain unsupported. SpringBoard boot and an iOS GUI are unverified.
- Genuine Apple asynchronous dispatch now executes default, low and background
  callbacks on actual worker threads and completes group wait0
  (`dispatch-async-default-fixed.json`). The documented FALLBACK priority marker
  now preserves its real encoded QoS. Expanded workloop ownership/retirement
  checks also pass (`workloop-final-installed-simulator.json`). Apple libc uses
  numeric `__sysctl` name2oid plus fetch, proven in `apple-libc-disassembly.txt`.
  The new bootargs registry owns OID `1,0x5853494d` and both lookup operations;
  it does not claim this is an existing Apple fixed OID. Other names/MIBs reach
  the original handlers. Public sysctlbyname and the registered numeric namespace pass in
  `bootargs3-installed-simulator.json` and `bootargs3-registry-installed-simulator.json`. Genuine Apple sysctl dereferences the
  MIB before entering its kernel wrapper; the negative invalid-MIB test now uses
  public __sysctl for real EFAULT. The immutable snapshot was handed to bootstrap. Next: actual XPC Method0/999
  (`genuine-iosurface/host-wire-bank.json`) in the new BANK domain.
  All 55 repository tests pass (`native-bootargs-tests.txt`). Earlier milestone
  evidence is retained in [native-kernel-milestones.md](native-kernel-milestones.md).
