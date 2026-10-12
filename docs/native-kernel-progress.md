# Native kernel progress

- `xsim-native` is the isolated native runtime container. The live prefix is
  `/mnt/DATA/xsim-linux-cache/native-workinterval-prefix`.
- `native/eventlink.c` supplies the four missing public MIG wrappers and three
  signal/wait wrappers. The latter use a private MIG request into the actual
  XNU event-link trap functions in `native/darlingserver/eventlink-traps.c`.
  `native/patches/darlingserver-eventlink-traps.patch` adds that request to the
  server protocol. Original Apple binaries remain unchanged.
- Real event-link allocation, association, signal/wait and cleanup, scalar and
  vector Mach-message round trips, and registered voucher clear callbacks pass
  through the installed kernel. Evidence is
  `.cache/evidence/eventlink-lifecycle-workinterval.txt`,
  `.cache/evidence/mach-msg2-workinterval.txt` and
  `.cache/evidence/voucher-clear-workinterval.txt`.
- The host uses a macOS-tagged adapter and the simulator uses an iOS-simulator
  adapter. `tools/prepare_native_overlay.py` creates
  `/mnt/DATA/xsim-linux-cache/ios26-native-overlay`, which symlinks the original
  read-only runtime and adds only our adapter. This resolves both loaders'
  platform requirements. A shared file or dual platform tags fail validation.
- `tools/build_native_kernel.py --with-work-interval` builds the adapters and
  redirects the nine existing instance exports as well as event-link traps.
  The final kernel-linked probe allocates real work-interval metadata and
  preserves scheduling failure (`ENOTSUP`, Darwin errno 45). Evidence is
  `.cache/evidence/work-interval-installed-kernel.txt` and
  `.cache/evidence/work-interval-installed-bindings.txt`; build provenance is
  `.cache/native-kernel/manifest.json`.
- Apple's original iOS `truncate` gets past the kernel export gaps and now
  stops at `__pthread_workqueue_add_cooperativethreads` in the host pthread
  provider. Evidence is `.cache/evidence/ios26-truncate-workinterval.json`.
  Next: inspect the genuine pthread work-queue ABI, implement the needed
  operations, then rerun `tools/native_probe.py` with this prefix and overlay.
  No iOS program initialization, SpringBoard boot or iOS GUI is verified.
