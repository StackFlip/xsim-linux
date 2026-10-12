# Native display progress

The supplied Apple SimFramebuffer client now connects to our Linux-backed
display service, enumerates a display, creates a swapchain, and submits
continuous IOSurface frames. The Darwin listener resolves their Mach ports
and exports pixels to Qt. Apple's surface reuse fence release also works in
a single-presentation check. These checks use diagnostic pixels. No Apple
iOS frame or SpringBoard screen has been produced yet.

## Actual display interface

The supplied Intel `SimFramebuffer.framework` exports `SFBDisplayCreateSwapchain`,
`SFBSwapchainSwapAddSurface`, and `SFBSwapchainSwapSubmit`. Its protocol sends
IOSurface Mach ports with source/destination rectangles and presentation fences.
The bootstrap service string is
`com.apple.CoreSimulator.SimFramebufferServer`.

Meta's [framebuffer source](https://github.com/facebook/idb/blob/main/FBSimulatorControl/Framebuffer/FramebufferSurface.swift)
shows the host callback path. A main display descriptor provides an IOSurface,
and per-present callbacks trigger frame reads. Its
[README](https://github.com/facebook/idb/blob/main/FBSimulatorControl/README.md)
also documents Indigo or DTUHID input transport.

## Chosen storage and transport

`native/display/iosurface_cpu.m` is a CPU IOSurface compatibility
module. It allocates actual POSIX shared memory, stores dimensions/stride/format
in a metadata page, and uses atomic locking and a write seed. Opaque Mach ports
resolve that allocation through an RPC, then another Darwin process maps
the same bytes. This replaces unsupported operations; it does not return
success without allocating storage.

`iosurface_export.c` reads a locked IOSurface after a compositor completion
fence. It sends a 48-byte little-endian header and BGRA/RGBA pixels to a Unix
socket. `xsim-display` is a Linux Qt5 window that validates sizes, strides,
formats, and increasing sequence numbers before displaying the frame. It can
save the received image and a JSON receipt. Diagnostic images carry a distinct
flag/title. The receiver never declares a Simulator boot verified.

The export path is a copy. GPU import, compositor integration, and HID input are
still required. No substitute iOS screen is implemented.

## Current evidence and build state

- Qt builds with `cmake -S native/display -B .cache/native-display-build -G Ninja`
  and `cmake --build .cache/native-display-build`.
- Darwin C and Objective-C files cross-compile with clang19 and ld64.lld against
  `.cache/darling-root/usr/libexec/darling`. Run
  `python3 tools/build_native_display.py` to reproduce both builds.
- The installed Darling IOSurface probe fails at `IOSurfaceCreate` with
  `Cannot obtain IOSurfaceRoot`. `ioreg` confirms the root exists. The official
  iokitd source has unsupported singular matching, lock, lookup, and Mach-port
  methods. Reference source is `.cache/large/iokitd-display-reference`.
- Mach memory entries cannot provide storage yet. The direct memory-entry probe
  aborts Darlingserver at its unsafe `_mach_make_memory_entry` stub. The trace
  is `.cache/native-display/iosurface-server-gdb.txt`; its log is
  `.cache/large/display-debug-prefix/private/var/log/dserver.log`.
- POSIX storage works. A Darwin producer writes a 16x16 diagnostic image, a
  second Darwin process obtains its opaque Mach port through launchd, verifies
  all 256 pixels, changes one pixel, and exports it to Qt. The producer observes
  that change through the shared allocation. All three processes exit zero.
  Independent PNG readback confirms 256 pixels with zero mismatches. Evidence
  is `.cache/native-display/iosurface-mach.png` and
  `.cache/native-display/iosurface-mach-frame.json`. The earlier single-producer
  image is `iosurface-good.png`. Both receipts mark the data as diagnostic and
  keep `simulator_boot_verified=false`.
- Three automated Qt protocol tests pass. They cover fragmented frames with
  padded rows, invalid sizes/strides, incomplete frames, and replayed sequence
  numbers. Run `python3 -m unittest discover -s tests -p test_display.py -v`.
- The original Apple Intel `SimFramebuffer.framework` loads and executes with
  our IOSurface library. `XsimLog.dylib` forwards its missing
  `_os_log_error_impl` call to Darling's existing `_os_log_impl`; it preserves
  the arguments and logging behavior. The diagnostic uses
  `DYLD_FORCE_FLAT_NAMESPACE=1`, `DYLD_INSERT_LIBRARIES=<XsimLog.dylib>`, and
  `DYLD_FRAMEWORK_PATH=<build-output>` to load those adapters. The Apple binary
  is unchanged.
- Apple's `simFramebufferMessageAddSwapchainPresent` and
  `simFramebufferMessageSendOneShot` successfully deliver a genuine Mach
  presentation message. `sfb-listener` resolves its surface descriptor and
  exports it to Qt. Producer, listener, and viewer all exit zero. Independent
  readback checks all 256 received pixels with zero mismatches. Evidence is
  `.cache/native-display/iosurface-sfb.png` and
  `.cache/native-display/iosurface-sfb-frame.json`; the receipt still marks
  diagnostic pixels and an unverified Simulator boot. This check currently
  uses one full-frame presentation with no completion fence.
- Apple's public `SFBConnectionConnect`, `SFBConnectionCopyDisplays`,
  `SFBDisplayCreateSwapchain`, and `SFBSwapchainSwapSubmit` also work against
  the registered `com.apple.CoreSimulator.SimFramebufferServer` service.
  Two continuous presentations pass with producer/listener/viewer exits zero
  and independent PNG readback matching all 256 pixels. Run
  `python3 tools/verify_native_display.py --public-client --frames 2`.
  Evidence is `.cache/evidence/display-continuous/verification.json`.
- A `UseFences` presentation transfers a Mach receive right. The listener
  destroys that right after copying pixels; Apple's
  `SFBSwapchainAcquireSurfaceFence` then succeeds. This is a consumer reuse
  fence, not a GPU rendering-completion fence. Run
  `python3 tools/verify_native_display.py --public-client --fences`.
  Evidence is `.cache/evidence/display-fence-release/verification.json`.
  Immediate reuse of the same fenced allocation currently fails Apple's
  outstanding-fence assertion; investigation continues. The successful
  single-fence check does not establish repeated fenced-buffer reuse.
- Limited diagnostic runs wait for a real Mach dead-name notification from
  the client's callback port before stopping the display server. Normal
  runtime mode waits continuously and does not exit after an idle timeout.
- Experiments use only `xsim-display` and isolated display prefixes. The kernel
  agent exclusively owns `xsim-native`.

## Runtime integration dependency

The kernel agent must get actual iOS libSystem/Foundation initialization and
then the render server running. The first integration point is a real
IOSurface framebuffer and presentation notification. Call
`xsim_display_send_surface(fd, surface, sequence, 0)` only after rendering has
completed. These symbols use the active runtime's IOSurface operations:
`IOSurfaceLock`, `IOSurfaceUnlock`, `IOSurfaceGetWidth`, `IOSurfaceGetHeight`,
`IOSurfaceGetBytesPerRow`, `IOSurfaceGetPixelFormat`, and
`IOSurfaceGetBaseAddress`.

The compatibility module exports those functions plus `IOSurfaceCreate`,
`IOSurfaceGetTypeID`, `IOSurfaceCreateMachPort`, and
`IOSurfaceLookupFromMachPort`. It builds as `XsimIOSurface.dylib` and also links
into diagnostic executables;
it has not replaced Apple's runtime framework. It implements only packed
32-bit BGRA/RGBA storage. IOSurface XPC objects, planar formats, Metal textures,
attachments, and global ID lookup are not implemented yet.

The current Mach-port service retains the allocation until its owner exits.
No-senders cleanup and crash-time shared-memory cleanup remain to be added.
The source deliberately restricts allocation to packed BGRA/RGBA pixels and
rejects unsupported formats.

## SimFramebuffer ABI and next integration work

The actual library's generated check-in wire is
`.cache/native-display/sfb-checkin.bin`; its Intel disassembly is
`.cache/native-display/sfb-disassembly.txt`. Presentations use message ID 11
and data type 10. The presentation payload is 80 bytes: three 64-bit values
(sequence, timestamp, flags), two 16-byte rectangles, then six 32-bit
values (display, swapchain, surface ID, surface descriptor index, fence
descriptor index, reserved). Descriptor indexes are into the Mach port
descriptor array. The protocol metadata starts after that array and its
alignment padding. The first magic is `0x00ace0ace0face01`; each data segment
starts with `0xfadecafe00007777`, its type, and its total byte count.

The listener supports continuous presentations and basic one-client
check-in/display/swapchain control messages. It rejects cropped/scaled or
multiple-layer presentations and unknown control requests. Display modes and
capability fields still need exact runtime-required values. Input also
remains unimplemented. Current
receiver experiments use `xsim-display` with
`DPREFIX=/mnt/DATA/xsim-linux-cache/display-shm-prefix`.

## Genuine runtime IOSurface integration boundary

The supplied iOS26.5 IOSurface framework implements a Simulator remote client.
Its `_ioSurfaceConnectImpl` creates an XPC connection to
`com.apple.IOSurface.Remote`, calls `xpc_connection_enable_sim2host_4sim`,
activates the connection, then sends a dictionary with `Method=0`. The reply
may include `Limits` as up to 40 bytes. `Method=2` creates or looks up a surface
using `PropertiesDictionary`, `LookupID`, or `MachPort`. A successful reply
contains `MemoryObject` (an XPC shared-memory object), `ErrorCode=0`, and
`SurfaceState` (up to 72 bytes). Apple's client maps `MemoryObject` using
`xpc_shmem_map`; the pixel pointer is that mapping plus the state's offset.
`Method=3` releases a reference, `4` locks, and `5` unlocks. Further property,
use-count, and event methods remain to be decoded/implemented.

The evidence is `.cache/native-display/runtime-iosurface-disassembly.txt`,
generated from the real runtime binary. Keeping this client and implementing
its remote service will preserve Apple's metadata, Objective-C classes,
planar layout, and renderer-facing surface API. It requires functional
simulator-to-host XPC routing and shared-memory mapping. The current opaque
CPU-port RPC is a compatibility module; it does not implement this Apple XPC
protocol.

`IOSURFACE_REMOTE_EMULATED=1` selects Apple's built-in CPU emulation without
the remote server. However, Apple's emulated `CreateMachPort` and
`LookupFromMachPort` functions return zero, so this mode cannot itself supply
cross-process SFB presentations. Our exporter now also accepts an explicit
`xsim_iosurface_api` function table, allowing genuine runtime surface reads
without replacing its classes or using global interposition.

The original display-container dyld rejects an actual thinned iOS Simulator
IOSurface binary as not built for macOS. A canonical framework `dlopen` can
instead resolve Darling's host IOSurface; `apple-surface-probe` verifies the
unique `IOSurfaceClientCreate_Emulated` symbol and `dladdr` provenance so that
this substitution cannot be mistaken for an Apple runtime load. The next
dependency on the kernel agent is its iOS-platform-capable loader artifact,
then the shared-memory/XPC route. Original Apple binaries remain unchanged.

## Diagnostic object lifetime issue

The public SFB check keeps its CF objects until explicit process exit.
Calling `CFRelease(swapchain)` directly reaches Apple's
`__SFBSwapchainDeallocate` at Intel offset `0xac0c`; at `0xac52` it calls
`_SFBSwapchainGetByIDAndRetain`, finds a nonzero weak table entry, and branches
at `0xac5a` to the assertion at `0xade5`. Exact failure text is
`finalizing with a non-zeroed weak ref`. This may reflect Darling's weak CF
object/table behavior; it has not yet been proven to require a CF rebuild.
The diagnostic ABI uses pointer-sized CF references, correct 8-bit Boolean
returns, two-double CGSize, and stack-passed four-double CGRect. Successful
connection, swapchain creation, and pixel transport validate those calls.
