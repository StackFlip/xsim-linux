# Foundation and bootstrap provider inventory

The full static scan finds no missing strong names in ordinary provider
bindings against the current redirected libraries. It covers supplied Apple
Foundation, C++/ABI/unwind and bootstrap/UI executables. This supports tracing
actual initialization behavior next; it does not establish that dyld selected
the modeled files or that their implementations are compatible.

## Evidence and limits

The snapshot reads 1,455 x86_64 images and checks 822,864 ordinary bindings.
It resolves load-command and individual symbol reexports, including
Foundation's NSURLSession classes supplied by CFNetwork. Seventeen distinct
weak names remain absent. Five unavailable providers leave 72 imports
unresolved. All 72 imports are weak; all seven dependency edges to those
providers use `LC_LOAD_WEAK_DYLIB`.

Special namespaces remain separate: 19,188 weak-lookup and 164,552 self-image
bindings were not resolved by the ordinary provider model. Their complete
import tables remain in the raw evidence. Export availability does not prove
scheduling, IPC, initialization, exception propagation or graphics behavior.

The compact result is `.cache/evidence/runtime-provider-summary.json`.
It contains weak/unresolved consumer relationships and every physical source
path, SHA-256, Intel UUID, origin and platform tag. Compare these identities
with the actual mapped images. Canonical install names are insufficient, and
UUIDs can survive patching, so include the source hash and build provenance.

Full JSON and raw LLVM output live on DATA at
`.cache/large/runtime-provider-inventory/`; `.cache/evidence` holds symlink
pointers. The gzip is 69,857,225 bytes and reproduced the original
1,108,056,615-byte JSON and its hash after decompression. Checks and paths are
recorded in `.cache/evidence/truncate-foundation-bootstrap-host-provider-evidence.json`.

Native providers were frozen and checked against the build manifest before
scanning, so concurrent builds cannot mix artifacts. Apple files are read from
the read-only runtime. Selection prefers runtime files, explicit native
overrides and Darling fallbacks. Per-image `@rpath` handling does not reproduce
inherited dyld runpath stacks. Actual mappings are the final test.

The parser preserves Sharing.framework's 936 chained imports absent from its
stripped nlist table. LLVM independently checks both tables. It also verifies
Accelerate's empty export root and zero padding directly, because LLVM 19
rejects that root, then follows its reexports. No entries are dropped to make
the counts match.

## Entry scopes

| Entry | Images reachable through ordinary load/reexport edges |
| --- | ---: |
| `/usr/bin/truncate` | 46 |
| `Foundation.framework/Foundation` | 91 |
| `/sbin/launchd_sim` | 92 |
| `/sbin/launchd_sim_trampoline` | 92 |
| `SpringBoard.app/SpringBoard` | 1,357 |
| `/usr/libexec/backboardd` | 322 |
| `/usr/libexec/runningboardd` | 101 |

The scan also follows available weak dependencies. These counts describe
binary edges, not a requirement to launch every service. The startup path is
recorded in [runtime-bootstrap.md](runtime-bootstrap.md).

The separate `.cache/evidence/runtime-cxx-provider-abi.json` verifies all ten
previously excluded Objective-C imports against genuine Apple libc++/ABI,
including termination, exception entrypoints and `__libcpp_verbose_abort`.
Its bounded closure checks 3,824 ordinary bindings across 45 images with no
strong gaps. C++ has 206 checked strong needs, ABI has 39 and unwind has 18.
Actual exception and unwind behavior remains unverified; this snapshot does
not identify a need to rebuild these libraries.

## Ordered next work

1. Match the actual mapped files to the identity manifest and trace genuine
   iOS libSystem initialization. The latest probe enters initialization but
   times out without a missing-symbol diagnostic. It is not yet a proven
   deadlock or successful initialization.
2. Implement behavior required by that trace. Probes verify their own Mach
   messages, event links, callbacks, metadata and filesystem actions. Full
   cooperative workqueues, kernel scheduling, authenticated-open data
   protection and bootstrap/XPC namespace behavior remain unverified or
   unsupported. Preserve actual unsupported results.
3. After the genuine CLI initializes, use the minimal launchd_sim/service
   graph and verify IOSurface simulator-to-host service routing. No additional
   strong-name adapter is identified by this snapshot. Real SFB diagnostic
   pixels prove transport; no iOS or SpringBoard frame exists.
4. Address weak needs when actual call/fallback evidence requires them. Their
   absence alone does not stop ordinary binding.

The seventeen absent weak names, omitting the Mach-O leading underscore, are:

- `dup3`, `pipe2`, `fstatfs_ext`, `statfs_ext`
- `posix_spawn_file_actions_addchdir`, `posix_spawn_file_actions_addfchdir`, `posix_spawnattr_set_use_sec_transition_shims_np`
- `os_script_config_storage`, `os_security_config_get_for_proc`, `os_security_config_get_for_task`
- `os_sync_wait_on_address`, `os_sync_wait_on_address_with_deadline`, `os_sync_wait_on_address_with_timeout`, `os_sync_wake_by_address_all`, `os_sync_wake_by_address_any`
- `os_unfair_lock_lock_with_flags`, `pthread_attr_setworkinterval_np`

The five absent images are IntelligencePlatformLibrary_AppleInternal,
MLCompilerRuntime's `Libraries/libmlc_rt.dylib`, RemoteProcessingBlock,
`/usr/appleinternal/lib/liblinkguard.dylib` and `/usr/lib/libobjc-env.dylib`.
The summary contains their full paths and every weak edge.

The preceding CoreUtils gap had twelve strong channel imports: advance_slot,
attribute create/destroy/get, get_fd, get_next_slot, read_attr, ring_id,
rx_ring, set_slot_properties, sync and tx_ring, all prefixed `os_channel_`.
The current provider supplies their names. Apple's pinned
[`os_channel.h`](https://github.com/apple-oss-distributions/xnu/blob/f6217f891ac0bb64f3d375211650a4c1ff8ca1ea/bsd/skywalk/channel/os_channel.h)
defines their types and ring/lifecycle contracts. Its downloaded source and
hash are under `.cache/evidence/runtime-abi-source/apple-os-channel.h` and
`.source.json`. Compatible packet-channel execution still needs a backend
and real tests if the runtime calls it.

## Reproduce

```bash
python3 tools/inventory_host_providers.py \
  --runtime-root '.cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot' \
  --entry /usr/bin/truncate \
  --entry /System/Library/Frameworks/Foundation.framework/Foundation \
  --entry /sbin/launchd_sim --entry /sbin/launchd_sim_trampoline \
  --entry /System/Library/CoreServices/SpringBoard.app/SpringBoard \
  --entry /usr/libexec/backboardd --entry /usr/libexec/runningboardd \
  --full-closure \
  --output .cache/large/runtime-provider-inventory/providers.json.gz

python3 tools/summarize_runtime_providers.py \
  .cache/large/runtime-provider-inventory/providers.json.gz \
  --output .cache/evidence/runtime-provider-summary.json

python3 -m unittest discover -s tests -v
```

Inventory/reproduction work owns these tools and focused tests, and leaves
active containers and kernel/display implementations to their owners. At the
inventory handoff, 37 tests passed, including stripped imports, independent decoder mismatch,
executable-path resolution, unresolved reexports, immutable snapshots and
bounded Intel UUID reads.
