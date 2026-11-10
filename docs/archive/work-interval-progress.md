# Work-interval instance adapter

`native/work_interval.c` now allocates real instance storage and implements all
ten instance operations used by the inspected libdispatch. It preserves the
parent interval identity, thread, flags and Mach port, stores the four 64-bit
values, validates lifecycle ordering, clears metadata and frees its allocation.
It does not claim that the Linux kernel schedules a work interval.

Start, update and finish require an attached backend. An absent backend returns
`-1` and Darwin `ENOTSUP`, value `45`. A failed backend call preserves the last
successful state and generation. Pending setters describe a requested interval;
they are not evidence that the kernel applied it.

## ABI and integration contract

The parent handle is the exact pinned Darling release's
[`work_interval` layout](https://github.com/darlinghq/darling-xnu/blob/fa29287aa2f0115271e091f1031f53c9e024005d/libsyscall/wrappers/work_interval.c).
Its 24 bytes contain thread ID at offset 0, interval ID at 8, creation flags at
16 and Mach port at 20. The module checks those offsets at compile time. A
parent handle must come from the compatible Darling implementation. Its kernel
interval must outlive the instance, and callers must exclude concurrent users
before freeing instance storage.

| Export | C ABI |
| --- | --- |
| `work_interval_instance_alloc` | Opaque instance pointer, accepting an opaque parent pointer. |
| `work_interval_instance_clear`, `work_interval_instance_free` | Void, accepting an instance pointer. |
| `work_interval_instance_set_start`, `set_deadline`, `set_finish`, `set_complexity` | Void, accepting an instance pointer and `uint64_t`. |
| `work_interval_instance_start`, `update`, `finish` | Int, accepting an instance pointer. Errors return `-1` with Darwin errno. |

The official Darling source supplies the existing nine declarations. Apple's
[`workgroup.c`](https://github.com/apple-oss-distributions/libdispatch/blob/2361ffb78a76f7ee488cd052eb0bc5c767118bf9/src/workgroup.c)
confirms that the complexity setter takes an instance and `uint64_t`. It ignores
the result. The module's void return for that setter remains an ABI inference,
because its declaration and implementation are absent from the published files
inspected here. All call sites in the supplied runtime treat it as a setter.

The complete existing instance family must resolve to this module together.
Appending a reexport alone cannot override Darling's locally exported
allocation and lifecycle stubs. `tools/build_native_kernel.py
--with-work-interval` builds the module and asks the checked kernel patcher to
redirect those nine existing exports. The missing complexity name resolves
through the adapter. Host and Simulator builds use separate platform tags.
The module links only `malloc`, `free` and `__error` from the existing userland.

`xsim_work_interval_instance_set_backend` attaches an operation callback and
context to an idle instance. `xsim_work_interval_instance_snapshot` copies its
metadata for diagnostics or backend preparation. The callback receives an
immutable snapshot and one of start, update or finish. It must return a
positive Darwin errno on failure, and zero only after applying the operation.
The module then commits the state transition. Registration and clear fail
with `EBUSY` while running. Reentrant access fails without deadlocking.

The default backend remains unsupported. Apple's published control syscall
implements interval creation, notification, joining and other operations; it
does not provide the complete instance start/update/finish interface inspected
here. A future Linux scheduling backend must map the actual required behavior
and propagate kernel failures. Success-only callbacks used in tests are fixtures
for state transitions, not an implementation of that backend.

## Validation and remaining work

Six focused C-ABI tests verify real storage, full 64-bit values, zero timestamps,
metadata reset, lifecycle ordering, invalid arguments, backend error propagation
without false commits, reentrant calls and cleanup. The module and probe also
cross-compile to x86_64 Mach-O with warnings treated as errors.

```bash
python3 -m unittest discover -s tests -p test_work_interval.py -v
```

`native/work_interval_probe.c` uses an explicitly labeled parent ABI fixture.
It checks allocation, snapshots, clear/free and the honest unsupported result.
It does not create a kernel interval. The native kernel agent owns execution of
this probe and integration into the live `xsim-native` container.

The installed kernel redirects now pass the same probe in Darling. Evidence
is `.cache/evidence/work-interval-installed-kernel.txt`, with binding proof in
`work-interval-installed-bindings.txt`. Allocation and the old setter/lifecycle
names bind through the patched kernel, while complexity and snapshot bind
through the adapter. The output verifies non-null metadata, maximum complexity,
clear/free and start `-1` with errno `45`.

Actual scheduling, thread-group accounting and performance feedback remain
unimplemented. Actual Apple runtime loading and SpringBoard rendering also need
separate evidence. The initial dependency inventory is in
[runtime-abi-inventory.md](../runtime-abi-inventory.md).
