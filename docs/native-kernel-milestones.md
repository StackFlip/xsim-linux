# Native kernel progress

- Exclusive native container: `xsim-native`; current prefix:
  `/mnt/DATA/xsim-linux-cache/native-voucher-fixed-prefix`. Its Darwin runtime
  overlay is `/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-native-overlay`.
  The overlay symlinks the read-only Apple runtime and adds our simulator-tagged
  adapter. The host uses a separate macOS-tagged adapter. Apple binaries remain
  unchanged.
- Build with `tools/build_native_kernel.py --with-work-interval --with-pthread
  --with-platform --with-filesystem --with-channel --with-kernel-init
  --with-workqueue`.
  Artifacts and source hashes are in
  `.cache/native-kernel/manifest.json`. The kernel redirects event-link traps, all nine existing work-interval
  instance exports, the legacy initializer callback handoff, and its two empty
  unfair-lock exports, then reexports the adapter. Pthread/platform providers also reexport it; the platform copy
  preserves the original PFZ setup through a checked call hook. Details are in
  `.cache/native-kernel/libsystem_kernel.json` and `libsystem_platform.json`.
- Real event-link signal/wait/lifecycle, scalar and vector Mach-message round
  trips, voucher callbacks and allocated work-interval metadata pass through
  installed libraries. Evidence: `.cache/evidence/eventlink-lifecycle-workinterval.txt`,
  `mach-msg2-workinterval.txt`, `voucher-clear-workinterval.txt`,
  `work-interval-installed-kernel.txt` and `work-interval-installed-bindings.txt`.
  Work-interval scheduling remains unsupported, returning Darwin errno 45.
- Additional native checks pass: registered workgroup callbacks create/join a
  real Darwin pthread; zero-memory comparison and formatted stderr logging;
  real `mkfifoat`/`mknodat`, open-directory rename semantics, FIFO read/write,
  EEXIST and EBADF. Channel attribute allocation/set/get/free also passes;
  actual Skywalk channel transport returns unsupported errors. Evidence:
  `.cache/evidence/pthread-compat-installed.txt`,
  `platform-compat-installed.txt`, `filesystem-installed.txt`,
  `channel-installed.txt`. All 39 repository
  tests pass (`native-kernel-init-tests.txt`). Before the workqueue module was installed, the pthread backend feature bitmap
  was zero. Cooperative scheduling and worker signal policy still report unsupported
  errors. Requested unsupported security protections abort explicitly.
- Actual iOS `truncate` passes the discovered strong-import binding failures.
  An 8-second timeout cuts off slow loader work. With a 180-second allowance,
  loading takes about 20 seconds, enters Apple's real `libSystem.B` initializer,
  then exits 1 silently. Evidence:
  `.cache/evidence/ios26-truncate-sampled-initializers.txt`. The initializer's
  fault is proven: the legacy Darling callback at offset 0x68 collides with
  Apple's version-5 typed allocator. `native/kernel_init.c` translates the
  stable callback prefix and retains mldr's actual `elf_calls` handoff. Host
  event-link lifecycle still passes through this installed hook
  (`eventlink-kernel-init-current.txt`). Apple's next Simulator kernel initializer
  consists only of a macOS-version guard. `native/sim_kernel_init.c` replaces
  that guard with a real task-port send-right query, while reexporting the
  unchanged Apple interposition library. Manifest:
  `.cache/native-sim-kernel/manifest.json`. Actual initialization now passes
  platform/pthread/libc/malloc/dyld and enters libdispatch/Objective-C image
  registration. Live tracing proved libobjc's unlock resolves to the kernel's
  empty function while its options-based lock resolves to the real platform
  implementation (`ios26-truncate-unlock-trace.txt`). Both empty kernel exports
  now forward to the checked original platform functions. Installed-library
  ownership/reacquire and cross-thread contention pass: the lock word clears,
  a blocked Darwin pthread acquires after release, and final state is zero.
  Evidence: `platform-unfair-installed.txt` and
  `platform-unfair-contention-installed.txt`. The next actual fault was a missing `IPHONE_SIMULATOR_ROOT`: Apple
  libsystem_darwin calls access(NULL) when absent, and Darling crashes instead
  of EFAULT (`ios26-truncate-unfair-symbolized.txt`). Supplying the required
  source-backed runtime root completes genuine libSystem/Objective-C/C++
  initialization. The unchanged original iOS `truncate -s 4097` exits 0 and
  changes a real disposable file from 19 to exactly 4097 bytes. Evidence:
  `.cache/evidence/ios26-truncate-main-proof.json` and its initializer trace.
  Original iOS main execution is verified; SpringBoard boot and an iOS GUI
  remain unverified. Next: declared parent bootstrap job/trampoline and genuine
  IOSurface remote-client integration. Bootstrap requirements are in `docs/runtime-bootstrap.md`.

- The original IOSurface probe completes the Foundation/Swift/Network closure
  and reaches main after adding real `SIMULATOR_ROOT` and device-data/shared
  directory environment. Its unique symbol plus image UUID proves the supplied
  unchanged Apple IOSurface client is loaded (`genuine-iosurface/client-fullenv.log`).
  First create then exposed libdispatch's real mandatory maintenance/default
  kevent requirements (`ios26-surface-create-symbolized.txt`). `native/workqueue.c`
  now registers genuine callbacks, runs a bounded resident Darwin pthread pool
  and delivers real pipe and Mach events using Darling's actual kevent64.
  Maintenance workers apply and verify Linux nice 19; other classes preserve
  the host priority floor. Workloops/cooperative scheduling remain unsupported.
  Direct tests ran with feature advertisement zero before installation. The
  installed public provider and raw syscall route now pass with bits 0x50:
  three callbacks, maintenance scheduling, one pipe event and one intact Mach
  payload. Evidence: `workqueue-backend-original.txt`, `workqueue-backend-direct.txt`,
  `workqueue-installed-provider.txt`. Reproduction received the artifact snapshot
  contract. Next: current original IOSurface retry in
  `.cache/evidence/genuine-iosurface/client-workqueue.log`; its actual host endpoint
  is running in the same owned prefix. No actual IOSurface allocation or GUI
  is claimed until that handshake/map/presentation passes.

- The first retry with workqueue reaches the genuine Apple IOSurface main, then
  exits with `No kqueue implementation?!` before allocation. This distinguishes
  the successful macOS-provider test from the simulator namespace: Darling's
  real `_kqueue_impl` and `_kevent64_impl` live in host libc, while the simulator
  retains Apple's original libc. Kernel weak fallbacks therefore remain active.
  Evidence: `.cache/evidence/genuine-iosurface/client-workqueue.log`. The next
  build isolates the official Darling event engine at commit
  `b0795a2e1dab5331116770139bfea8d832478f5f`, with real Mach-port channels and
  Linux epoll, before repeating pipe/Mach payload and worker tests in platform 7.

- The genuine platform-7 event/worker proof passes through the separate official
  Darling engine. Its main platform and live Apple libc UUID match; three worker
  callbacks, Linux maintenance nice 19, pipe data and intact Mach payload all
  pass (`workqueue-simulator-provider.txt`). A later original IOSurface create
  reaches an XPC connection error, then kevent_id in that error handler. The
  smaller connector probe shows bootstrap global zero before lazy XPC init.
  A real task_get_special_port query returns a send right with type 0x10000
  (`bootstrap-port-simulator.txt`); display is correcting that early lookup.
  Original launchd_sim independently needs genuine named-workloop semantics
  after main; reproduction owns native/workloop.* and its focused proof.
- Actual Apple dispatch_group_wait aborts in __dlock_wait.cold.2. Live evidence
  is `ios26-dispatch-async-stack.txt`; Darling's ULF_NO_ERRNO assembly wrapper
  sends a negative encoded error through cerror. native/ulock.c forwards the
  original raw wait/wake with that encoding flag cleared, returns the actual
  negative Darwin error directly when requested, and preserves caller errno.
  The installed simulator test is `ulock-simulator-provider.txt`. Workqueue
  worker startup also now waits for actual Linux priority application and
  propagates its failure before accepting callbacks. Current build artifacts
  are `.cache/native-kernel-ulock/manifest.json`.

- Installed platform-7 wait correction passes actual5ms timeout (`-60`, preserved
  errno), ordinary timeout (`-1`, errno60), value mismatch0 and contended
  Darwin pthread wake0. Evidence: `ulock-simulator-provider.json`. The separate
  genuine Apple async proof now returns normally but times out after3s: low and
  background callbacks complete, default does not (`dispatch-async-simulator-provider.json`).
  This remains unresolved; default-engine regression still delivers actual
  pipe/Mach payloads and maintenance workers (`workqueue-ulock-simulator-provider.json`).
  The bounded genuine XPC connector now proves real bootstrap query0, MIG404
  lookup0 and original Apple mode0/version5 selection, then reaches missing
  raw syscall375 before Method0 (`genuine-iosurface/host-wire-ulock2.json`).
  A separate `--with-workloop` build adds the real named-workloop module,
  registers the supplied callback and binds the validated-null writable375
  table slot; artifacts are `.cache/native-kernel-workloop/manifest.json`.
  Next: installed platform-7 raw375 proof, then genuine XPC Method0/999.

- Public platform-7 `kevent_id` now passes through the actual syscall375 table
  binding. The probe verifies original Apple libc UUID, callback setup0 and
  features0xd0, separate real kqueue descriptors, actual callback threads/nice19,
  intact pipe/Mach payloads, stale/EFAULT receipts, blocking sync wait/wake and
  descriptor/state cleanup. Evidence: `workloop-installed-simulator-provider.json`.
  Reproduction received the immutable `.cache/native-kernel-workloop` snapshot
  for its separate bootstrap domain. Next runtime retry:
  `genuine-iosurface/host-wire-workloop.json`, then original IOSurface allocation.

- Installed genuine Apple dispatch now runs default/low/background callbacks and
  group wait0 after recognizing its documented FALLBACK priority marker
  (`dispatch-async-default-fixed.json`). Final installed workloop edge checks
  pass (`workloop-final-installed-simulator.json`).
- Voucher trap70 forwards the actual existing XNU MIG backend; real user-data
  send right/extraction/cleanup passes (`voucher-trap-installed-simulator.json`).
  Original XPC exposed missing BANK_CREATE, kernel4, captured before the genuine
  libdispatch fatal branch (`ios26-xpc-voucher-result-stack.txt`). Reproduction
  added a task-bound BANK manager and proved independent Darwin-task transport;
  task-death cleanup is still being corrected.
- Public bootargs now works through actual original Apple libc's name2oid and
  numeric __sysctl route, using this emulation's registered OID rather than an
  invented Apple fixed OID. Public copy/size/write/short/error and untouched
  numeric kern.osrelease fallthrough pass (`bootargs3-installed-simulator.json`,
  `bootargs3-registry-installed-simulator.json`). Apple libc sysctl itself reads
  name[0] before the kernel call, so invalid-MIB EFAULT is tested through the
  public __sysctl wrapper. No Apple libc behavior was rewritten for that test.
- Darling-only dyld policy now includes ALLOW_LIBRARY_INTERPOSING bit0x40, with
  a complete byte gate on its real callback. Canonical patch_darling_dyld.py
  supports --allow-interposing and produces the same loader SHA d4d4ccae... as
  display's actual original QuartzCore hook proof. Original Apple dyld_sim and
  all other Apple binaries remain unchanged.
