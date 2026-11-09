# Kernel: mach_make_memory_entry_64 named-create (+purgable) for backboardd's HID event queue (2026-11-09, r1)

Owner: kernel (`xsim-native`). Offline implementation plus a provider freeze; no
live run (display measures it). Read CLAUDE.md, docs/memory-entry-progress.md,
docs/native-kernel-progress.md (the 2026-11-09 entries), and
`.cache/evidence/display-hid-dispatch-error-20261109-r1/report.md` ("Queue creation
and frozen provider mismatch").

## Measured and decompiled
In display r10, real taps reach original backboardd, but every delivery to
SpringBoard fails: `IOHIDEventSystemConnectionDispatchEvent` returns
0xE00002BC. Display's offline analysis traced the cause:
- Original IOKit (4cac30af…) `IOHIDEventQueueCreate` (0x8769f) calls
  `mach_make_memory_entry_64(mach_task_self(), &size, 0, 0x60003, &handle, 0)`.
  0x60003 is MAP_MEM_NAMED_CREATE | MAP_MEM_PURGABLE | READ | WRITE.
- Backboardd logged that call failing with 0x2e (KERN_NOT_SUPPORTED). The
  queue is then null, `_io_hideventsystem_queue_create` still returns 0 with
  a zero memory handle, and every dispatch to SpringBoard fails.
- Provider source
  `/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/source/darlingserver`,
  `duct-tape/src/memory.c:687-705`, accepts only SHARE/COPY and rejects
  0x60000.
XNU (read-only clone, tag xnu-12377.1.9):
`osfmk/mach/memory_object_types.h:440-445` defines the flags;
`osfmk/vm/vm_memory_entry.c` (or wherever `mach_make_memory_entry_internal`
lives at this tag) is the reference implementation of NAMED_CREATE.

## Task
1. Implement MAP_MEM_NAMED_CREATE truthfully, as XNU does. Create a new
   zero-filled VM object of the rounded size, owned by a named entry with
   the requested protection, and return its handle and the rounded size.
   It must be mappable with `mach_vm_map` by the creator (backboardd), and
   by another task that receives the handle in a Mach message
   (SpringBoard, through the HID queue-create MIG reply). Both mappings must
   share the same pages.
2. MAP_MEM_PURGABLE: follow XNU for the object's initial state, which is a
   purgeable object that starts nonvolatile. If `vm_purgable_control` or
   other purgeable-state operations are not implemented, they must keep
   returning their truthful unsupported error. Never claim a state that
   isn't tracked (rule 5). If XNU requires something here you cannot back
   truthfully, stop and say so.
3. Other unsupported flag combinations keep returning KERN_NOT_SUPPORTED.
4. Host tests:
   - a creator task makes a named entry with 0x60003, maps it, and writes;
   - a second task receives the handle in a Mach message, maps it, and reads
     the same bytes;
   - the rounded size and protection are honoured;
   - unsupported flags are still refused;
   - entry lifetime: the pages survive while either mapping exists, and are
     freed after the last reference is dropped.
5. Freeze a provider on parent
   `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`
   (`/mnt/DATA/xsim-linux-cache/kernel-mk-timer-arm-leeway-20261109-r1/provider-final`),
   keeping everything else. List the install paths, as the trap-95 report
   did.

Run focused tests only. Never modify Apple files. Commit with
`git commit --only <files>`; never push. Do not edit docs/PORTING.md,
docs/metrics or progress notes. Write your report to
`.cache/evidence/kernel-memory-entry-named-create-20261109-r1/report.md`. End
with the snapshot path and SHA, the install paths, your Model ID and your
Co-Authored-By trailer.
