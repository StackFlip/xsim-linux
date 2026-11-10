# XPC shared-memory compatibility boundary

The separate `native/xpc_shmem.[ch]` module uses real POSIX shared storage and
opaque public XPC accessors. Its wire object is an explicitly typed
compatibility dictionary, not native XPC SHMEM. Apple IOSurface's supplied
client calls `xpc_shmem_map` on `MemoryObject` without first requiring SHMEM
type; the display owner decoded that call and owns the remote service/state
protocol.

The agreed v1 descriptor has uint64 `XsimPOSIXSharedMemory=1`, string `Name`
with safe `/xsim-iosurface-` prefix, uint64 `Length`, and optional uint64
page-aligned `Offset` (default zero). Length is bounded by 128 MiB + 4096 bytes
and checked against the actual POSIX allocation. Offsets and arithmetic must
also fit that allocation; a claimed dictionary length alone is insufficient.

`xsim_xpc_shmem_create_posix(name,length)` borrows existing storage and takes
no unlink ownership. The surface owner must retain that storage until peers
open it. Mapping opens real storage and returns a real shared mmap; the client
owns that mapping and unmaps it. An existing mapping survives owner close or
unlink, while later opens fail normally after unlink. Generic create accepts
registered live allocations only and never copies anonymous pixels into a
different region to imply sharing.

Before using the helpers, call `xsim_xpc_shmem_use_provider(dylib_path)` or
install `xsim_xpc_shmem_api`. Accessors, type identities and original-map
callback must come from one active XPC provider. No Apple object is interpreted
using a Darling layout. The macOS diagnostic uses
`/usr/lib/system/libxpc.dylib`; simulator integration must establish its actual
Apple provider separately. Native SHMEM objects can forward to that provider's
original map function. Wrong types and malformed compatibility descriptors
fail instead of returning fabricated mappings.

The module exports replacements for `xpc_shmem_create/map`; actual interception
still requires checked provider redirection or dyld interposition. The isolated
display experiment uses a macOS shim and flat namespace/injected library
loading. The genuine platform-7 client needs its corresponding provider and
loader integration, owned by native kernel work.

The host module is built at `.cache/native-xpc-shmem/XsimXPCShmem.dylib`, with
source, header, command and artifact hashes in its `manifest.json`. The
original Darling create/map exports print stub messages and return zero;
tool-backed disassembly and provider SHA-256 are recorded in
`.cache/evidence/xpc-shmem-original-stubs.txt` and `xpc-shmem-provenance.json`.

Six focused tests use real POSIX backing with an explicitly labeled opaque
XPC accessor fixture. They verify bidirectional writes, mapping survival after
owner unlink, later-open ENOENT, actual backing size, aligned slices, wrong
types/tag/name, unsupported anonymous create, and fixed provider registration.
They do not establish XPC transport. The complete current test suite passes
45 tests; `tests-xpc-shmem.log` records the run.

The display owner's independent Darwin client/server test passed actual XPC
transport and two mappings of the server's 8192-byte allocation, shared
writeback, seed/Mach-port lookup and 256 Qt pixels. All three processes exited
zero. Final evidence is `.cache/evidence/iosurface-remote-final/verification.json` and its
logs. The standalone real-Darwin `xpc-shmem-probe` additionally verifies the
active provider's object types, size/alignment failures, unsupported anonymous
create, unlink lifetime and cleanup. These are genuine host Darwin processes;
no platform-7 iOS/SpringBoard image is claimed.

A separate platform-7 module is staged as `XsimXPCShmemSim.dylib`. Only our
own ABI-identical integer/pointer code was retagged; the pre-tag linked copy
and hashes are preserved. It imports canonical `/usr/lib/libSystem.B.dylib`
and contains a `__DATA,__interpose` map pair whose target imports the original
provider map. It exports no public replacement map symbol itself. Its original
fallback reads that retained target indirectly, avoiding an interposed symbol
stub. Actual Apple provider selection and execution still require the genuine
client probe. No Apple binary is changed and no native SHMEM wire support is
claimed. Kernel owns staging that module into the simulator overlay.

```bash
python3 tools/build_native_xpc_shmem.py \
  --simulator-root '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
python3 -m unittest tests.test_xpc_shmem -v
```

The reproduction agent owns the new module, build tool and focused probes;
display owns IOSurface.Remote, CPU surface allocation and wire decoding.
`xsim-native` remains exclusive to native kernel work. The module does not
establish simulator-to-host routing, actual iOS initialization or GUI boot.
