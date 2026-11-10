# Initial iOS 26.5 host-kernel ABI inventory

The supplied runtime has a small remaining kernel export gap at this stage.
The static snapshot finds three missing strong imports after the event-link
adapter and seven missing weak imports. This supports continuing with the
supplied iOS 26.5 runtime. It does not prove that the existing exports implement
the behavior the runtime needs.

## Scope and evidence

`tools/inventory_runtime_abi.py` reads the actual x86_64 Mach-O files. It follows
the initial `libSystem.B.dylib` dependency closure under `/usr/lib/system` and
resolves host-kernel exports through the simulator reexport libraries. It scans
38 Apple runtime libraries and two Darling host dependency libraries. The
closure needs 393 distinct host-kernel symbol names, or 395 needs when weak and
strong references to the same name are counted separately.

The tool checks symbol-table imports against LLVM nm with `--no-dyldinfo` and
checks each chained import's symbol, provider ordinal and weak flag independently
against LLVM objdump. Chained
bindings take precedence when present. Undefined symbol-table entries can
remain without a binding, as `libcompiler_rt` demonstrates, so counting every
undefined name as a required dynamic bind would overstate the gap.
The broader framework scan also finds the opposite: Sharing.framework has
936 chained imports absent from its stripped nlist table. They are retained
and verified against the independent chained decoder. The report records both
directions of the discrepancy; matching nlist and chained names is not required.
LLVM 19 rejects Accelerate's empty export root, so the tool verifies its zero
terminal/child bytes and zero padding directly, then follows its reexports.

The report is `.cache/evidence/runtime-host-kernel-abi.json`. The same inventory
against the Simulator-tagged adapter is
`.cache/evidence/runtime-host-kernel-abi-simulator.json`. Both include exact
file hashes, the dependencies and reexports, imported and exported names,
consumer/provider relationships, missing strong/weak names, and the snapshot
time. LLVM's raw export, undefined-symbol and chained-fixup outputs live under
`.cache/evidence/runtime-abi-tools/`.

The original Darling kernel has 1362 x86_64 exports. Its file SHA-256 is
`7c4fb3bdf9093cca7e7e6d6533bf8f3595133b30480740fd29d47f199224f5c6`.
The measured event-link adapter has seven exports and SHA-256
`fb5a56d488f69bb4c7981345bbb03a43dee7b150e8a63734c5e1b40edbbc9fdd`.
Later adapter builds may change the remaining names; rerun the tool to refresh
the snapshot. This inventory does not modify runtime files, containers or
kernel source.

```bash
python3 tools/inventory_runtime_abi.py \
  --runtime-root '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot'
```

`--host-kernel`, `--patched-kernel`, `--adapter`, `--host-root` and `--output`
select other artifacts. The tool requires LLVM 19's objdump and nm by default;
their paths can also be overridden.

## Missing exports in this snapshot

| Strong import | Consumer | Concrete next work |
| --- | --- | --- |
| `_mach_msg2_internal` | `libdispatch.dylib` | Port the packed eight-argument Mach message ABI, its 64-bit options and interruption handling. |
| `_work_interval_instance_set_complexity` | `libdispatch.dylib` | Implement the work-interval instance behavior together with its existing stubbed operations. |
| `_voucher_mach_msg_clear` | `libxpc.dylib` | Restore forwarding through the registered libkernel voucher callback and test voucher ownership. |

The unmodified kernel additionally lacks the four event-link client creation
and association exports. The adapter supplies those names and the three
signal/wait names, whose original Darling implementations enter unsupported
BSD syscall numbers. The private MIG transport now invokes the real server
event-link operations. `.cache/evidence/eventlink-lifecycle-traps-v3.txt`
verifies creation, association, a duplicate-association error, signal, wait
count `1`, disassociation, destruction and send-right cleanup.

Apple's `libsystem_sim_kernel_host.dylib` weakly imports these seven absent
names from the host kernel:

- `_dup3`
- `_pipe2`
- `_fstatfs_ext` and `_statfs_ext`
- `_posix_spawn_file_actions_addchdir` and `_posix_spawn_file_actions_addfchdir`
- `_posix_spawnattr_set_use_sec_transition_shims_np`

Those weak imports do not themselves prevent dyld binding. Their actual use
still needs compatible fallback or implementation behavior. The shim strongly
exports its interposition slots and reexports the host kernel. The runtime's
`libsystem_sim_kernel.dylib` supplies its own wrappers and reexports that shim.
Ignoring either layer produces incorrect missing-export counts.

## Source-backed semantic gaps

Apple's published [`mach_msg.c`](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/libsyscall/mach/mach_msg.c)
contains `mach_msg2_internal`. It forwards the packed arguments to
`mach_msg2_trap` and preserves send/receive interruption rules. The corresponding
[`message.h`](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/osfmk/mach/message.h)
defines vector messaging and the upper 32-bit options. A legacy `mach_msg`
wrapper that discards those fields cannot claim equivalent semantics.

The exact XNU source used by Darling's official release already contains
[`voucher_mach_msg_clear`](https://github.com/darlinghq/darling-xnu/blob/fa29287aa2f0115271e091f1031f53c9e024005d/libsyscall/wrappers/_libc_funcptr.c).
The `#ifndef DARLING` guard compiles it out, while `__libkernel_voucher_init`
retains the registered function table. Restoring the callback path is concrete
source work; an unconditional empty clear operation would discard it.

The original work-interval instance exports are insufficient. The official release
[`work_interval.c`](https://github.com/darlinghq/darling-xnu/blob/fa29287aa2f0115271e091f1031f53c9e024005d/libsyscall/wrappers/work_interval.c)
prints stub messages for allocation, clear, finish, free, start, update and the
time setters. Targeted disassembly proves that the installed
`work_interval_instance_alloc` prints its stub message and returns null.
Evidence is `.cache/evidence/runtime-abi-source/work-interval-alloc-disassembly.txt`.
Adding only the missing complexity setter would leave those operations
unimplemented. [work-interval-progress.md](archive/work-interval-progress.md) records the
new allocated metadata implementation, complete stub replacements and honest
unsupported scheduling results. Apple's published work-interval wrapper and kernel control code
are starting points, but the inspected published files do not contain a
complete implementation of the instance API.

Apple's published
[`libdispatch workgroup.c`](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/workgroup.c)
passes a `work_interval_instance_t` and a `uint64_t` complexity to the missing
setter, then calls start, update or finish. Those call sites confirm the two
parameter types and the dependence on real instance state. They ignore the
setter's return, so a void return type remains an inference until its
declaration or implementation is found. That source also validates lifecycle
state, ordering and error returns.

Exact downloaded source hashes and URLs are recorded in
`.cache/evidence/runtime-abi-source/sources.json`, `apple-sources.json` and
`dispatch-sources.json`.
An exported symbol proves availability only. Kernel scheduling, pthread
workqueues, voucher transfer, bootstrap services and graphics still require
independent runtime checks.

## Platform and display integration

Darling's host dyld accepts a macOS-tagged adapter, while Apple's dyld_sim
requires an iOS Simulator-tagged adapter. A binary containing both tags failed
the runtime loader check. The kernel work now builds the host adapter as
`.cache/native-eventlink/libxsim_kernel.dylib` and its Simulator counterpart as
`.cache/native-eventlink/libxsim_kernel_sim.dylib`. The runtime overlay at
`/mnt/DATA/xsim-linux-cache/ios26-native-overlay` contains symlinks to the original
Apple files and installs only the Simulator adapter. The original mount stays
read-only. `.cache/evidence/ios26-truncate-native-overlay.json` verifies that
Apple's actual loader now passes the event-link exports and stops at the next
predicted strong import, `_mach_msg2_internal`.

`tools/prepare_native_overlay.py` constructs a new overlay with an explicit
source runtime, container mount path and adapter. To select an existing overlay
in a probe, pass
`--runtime-root /Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/ios26-native-overlay`
to `tools/native_probe.py`. This command-line loader progress is not a GUI boot
claim.

The native kernel agent owns those implementations and the live `xsim-native`
container. The inventory work owns this tool and document. The separate display
work is recorded in [native-display-progress.md](native-display-progress.md),
and the complete goal and acceptance checks remain in [PORTING.md](PORTING.md).

An older official Apple runtime remains a fallback if measured runtime
semantics make the current one impractical. This export inventory alone does
not justify a large download, and no alternate runtime was downloaded for it.
