# Named-create shared memory provider: offline implementation and freeze

Implemented MAP_MEM_NAMED_CREATE and its MAP_MEM_PURGABLE variant on the exact
requested parent. **Ten focused tests pass, zero skips.** The deployable server
build passes. No live run, container operation, install, Apple-process launch,
Apple-file edit, progress-note change, metrics change or push occurred.

The real Mach-message transfer through Darling and the original backboardd /
SpringBoard queue remain **unmeasured**. The host test uses a real two-process
socket/SCM_RIGHTS transport around the production entry/map/destructor functions;
it does not exercise the full Mach IPC machinery. That part of brief item 4 is
not established by this offline result. Display must measure it on receipt.

Brief SHA-256: `9ebd271d2084568bc5aa282f010a1796fe23371e6f4be87a6ba5d7a6dec2adae`.
`scope.json` distinguishes inherited original image hashes from execution: no
Apple image ran here. Inherited IOKit SHA-256 is
`4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f`.
Inherited DMG SHA-256 is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

## Implementation and XNU contract

Read-only XNU: `/home/sal/repo/apple-oss-distributions/xnu`,
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, tag `xnu-12377.1.9`.

- `osfmk/mach/memory_object_types.h:440-441` defines the two flags.
- `osfmk/vm/vm_memory_entry.c:300-321` handles zero size and sanitizes the
  rounded extent; `:337-342` bounds anonymous object size; `:345-359` allocates
  an independent object with true sharing and no copy strategy.
- `:371-395` requires WRITE for purgeability and selects NONVOLATILE.
  `:448-470` installs the entry with zero object/data offsets and the requested
  protections and rounded size. `osfmk/mach/vm_param.h:239-246` limits an object
  to 0xffffffff pages. `osfmk/mach/vm_purgable.h:154-157` defines NONVOLATILE
  and DENY.

`native/darlingserver/named-create.h` creates a fresh sparse Linux memfd, extends
it to the rounded extent (new pages read as zero), and publishes it through the
existing IKOT_NAMED_ENTRY send-right/no-senders lifecycle. It reads no source
mapping. It records NONVOLATILE for purgeable entries and DENY otherwise; there
is no invented purge/ledger result. Ordinary SHARE/COPY entries also record DENY.
Linux file and mapping references keep the actual pages alive independently of
the entry. After the last fd and VMA disappear Linux releases that backing.

The existing `mach_vm_map_external` path applies the entry size and protection
ceiling and maps the same fd with MAP_SHARED into either receiving task. The
existing destructor closes the fd on final entry destruction. Read-only creation
reopens the fd read-only before publishing it, so Linux also refuses a later
raw mprotect upgrade to WRITE. Offset overflow, zero size, the anonymous object
size limit, allocation cleanup and unsupported flag combinations are handled.
Parent entries and additional flags remain unsupported.

The existing purgeable-control functions were aborting `dtape_stub_unsafe`
implementations, not working error returns. Both `mach_vm_purgable_control` and
`mach_memory_entry_purgable_control` now explicitly return KERN_NOT_SUPPORTED
without writing the caller's state. No state transition, query, ownership or
accounting API is claimed implemented.

The retained IOKit disassembly at
`.cache/evidence/display-hid-dispatch-error-20261109-r1/large/iokit.asm` shows
its map call at 0x87760 requests mask 4095, copy false, READ|WRITE current and
maximum protections, inheritance NONE. The inherited client adapter
`native/anonymous_vm.c:85-133` translates NONE to the server's SHARE mapping
and applies MADV_DONTFORK; no adapter change is needed or included here.

## Focused verification and limits

`focused-final2.{json,stdout,stderr}`: 10 tests, zero skips, exit 0,
2.078 seconds (runner wall time). Exact command:

```
python3 -m unittest tests.test_memory_entry_named_create tests.test_memory_entry_store_reply tests.test_mk_timer_leeway -v
```

The new fixture compiles the actual creation helper and extracts the unchanged
production mapping/destructor functions and both changed control functions.
AddressSanitizer and UndefinedBehaviorSanitizer are enabled. Host scaffolding
stands in for Mach port allocation, locks and the remote task mapping hook.
It verifies 0x60003, 4097 -> 8192 rounding, zero-fill, creator writes observed by
a forked receiver that first discards all inherited entry/mapping references,
receiver writes observed by creator, survival after creator drops entry and
mapping, receiver last unmap, no descriptor leak, read-only entry/max-protection
rejection, kernel mprotect denial, bad flags, overflow, zero size, anonymous
size cap, initial state and allocation failure rollback. Control calls return
46 and preserve a sentinel state. This is real Linux backing/lifetime evidence,
not a test of full Mach-message rights delivery, a live task, or an iOS queue.

The existing five COPY/store tests and three trap-95 tests pass unchanged.
No full suite was run, per brief. The final CMake/clang-18 server build is
recorded by `configure.*` and `build-server.*`; final incremental build exit 0,
0.769 seconds. `frozen-symbols.*` records the compiled helper and control routes.
`protocol-check.json` in the work tree matches all parent RPC numbers.

The first host run exposed a read-only fd protection hole and failed one
assertion (`focused.*`). The fix is the read-only reopen described above;
`focused-final.*` and `focused-final2.*` pass. The first freeze stopped before
creating a manifest because the new protocol receipt collided with the
read-only parent receipt. It is retained under
`large/provider-incomplete-attempt1`, and `freeze.*` records that failure.
The final freeze gives the additional receipt a unique name and preserves the
parent receipt unchanged. Only `large/provider-final` is a handoff.

## Frozen provider and installation

Snapshot path:
`/mnt/DATA/xsim-linux-cache/kernel-memory-entry-named-create-20261109-r1/provider-final`

snapshot.json SHA-256:
`705d45a9030c32c9f6412170a0d3ff746fd38766d91bf2f6b06c26d5cf48b783`

Parent snapshot SHA-256:
`0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`.

779 payload files are listed and verified. Every payload, directory and manifest
is read-only. `freeze-verification.json` and `independent-verification.json`
verify hashes, parent preservation and equality to the built server. Only
`darlingserver` and `build-provenance.json` change among existing parent files;
all parent client libraries, diagnostics and verifier assets remain byte-identical.
The snapshot includes the patch, helper, builder and focused fixture/tests.

New server SHA-256: `36ee669520c605b82d8577b6e331d52870103db19fc67e0cafa7bec8e8b38e18`.

Install paths (instructions only; nothing installed here):

| Snapshot file | Receiving owner's destination |
| --- | --- |
| `darlingserver` | `/usr/bin/darlingserver` |
| `libsystem_kernel.dylib` (unchanged parent) | `/usr/libexec/darling/usr/lib/system/libsystem_kernel.dylib` |
| `libxsim_mk_timer.dylib` (unchanged parent dependency) | `/usr/libexec/darling/usr/lib/system/libxsim_mk_timer.dylib` |
| `libxsim_mk_timer_sim.dylib` (unchanged parent dependency) | `<owned-overlay>/usr/lib/system/libxsim_mk_timer.dylib` |

For a receiver already on the exact pinned parent, only the server changes.
Otherwise retain/install the complete pinned parent composition as well,
including its other existing adapters. The additional host/overlay dependency
paths remain explicit in snapshot.json. Receiver lifecycle and changed-provider
prefix creation belong to display; no owner's prefix was changed here.

## Commits

- `da9bff292df5473a40ba5af6078bb679e7ac2456`: implementation, builder and focused tests.
- `1f4d4eca58598388f6c2e68f31e9d08a408470dd`: preserve the inherited protocol receipt during freeze.

Both are on main, committed with `git commit --only`; both hooks passed and
reported no affected observer tests. `commits.txt` retains full metadata.
The evidence report and receipts are committed separately. Display worker files
were neither edited nor staged by this worker.

Model ID: **gpt-6.1-sol**

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
