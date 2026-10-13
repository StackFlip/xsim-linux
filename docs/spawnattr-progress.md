## Status
Blocker: Original xpcproxy crosses the missing binding but waits for its parent, whose process-event registration returns ENOTSUP45; daemon main remains unverified.
Evidence: .cache/evidence/bootstrap-v13-core/verification.json
Next: Implement the observed process-event contract and preserve truthful unsupported policy errors; the original dataless policy request remains unobserved.

## Missing original binding and real attribute storage

The staged original xpcproxy has a strong libSystem dependency on
`posix_spawnattr_setdataless_iopolicy_np`. The bounded seven-entrypoint audit
found this single missing strong binding among 954 direct imports. The
security-transition setter already resolves through the original Simulator
kernel and its original weak-host fallback; it is preserved, not replaced.

The new setter uses four existing alignment bytes at offset 0x84 in the pinned
184-byte Darling attribute object, guarded by option bit 0x4 at offset 0x80.
All existing field offsets, allocation size, extension pointers and destruction
remain unchanged. The build rejects an unaudited host provider hash. Source
validation covers 31 offsets, the original initializer/destructor and 13
setters; the helper's ASan/UBSan run exercised 1,000 lifecycles and 6,000 frees.
The frozen source handoff is `spawnattr-helper/review-v1`, manifest SHA-256
`1ff685f4b7eecd4db3c77770c692234874f1ac7dab32429e3553c4519735560d`.

Like Apple's setter, attribute construction stores every integer. The spawn
guard validates the actual descriptor before the original backend, file actions,
fork or SETEXEC. Unknown policies return EINVAL22; explicit DEFAULT0, OFF1 and
ON2 return ENOTSUP45 because there is no process/filesystem materialization
backend. DEFAULT at process scope means OFF; it is distinct from an absent
attribute, which retains the original inherited path. No process policy is
claimed merely because attribute storage succeeds.

## Direct I/O-policy correction

The pinned `sys_iopolicysys` returned zero unconditionally. A real installed
host GET control confirmed fabricated policy0 with errno unchanged. The
checked BSD322 table entry now binds to an unsupported backend: GET/SET return
negative Darwin ENOTSUP45 without reading or writing the request; unknown
commands return EINVAL22. No policy state is invented. This unavailable-operation
boundary does not reproduce Apple's copyin, MAC or invalid-argument precedence.

The pinned host GET wrapper also overwrote errno with -1 after the normal
syscall stub converted a kernel error to -1/errno45. An owned GET wrapper now
preserves that standard failure; SET retains its original wrapper. The original
platform7 reexport closure reaches this owned host implementation. Source and
binary review are in `.cache/evidence/iopolicy-unsupported-review/`.

## Installed public evidence

Both host and original platform7 probes pass on the corrected provider:

- Actual spawn descriptors have size 0xb8; untouched and destroyed/reinitialized
  attributes create real children that enter main and exit with the expected status.
- Explicit recognized policies return45 and unknown integers return22;
  the caller's errno and PID output remain unchanged. SETEXEC rejection leaves
  the current process running.
- Apple's original security resolver image UUID is verified; its null errors
  and original no-write fallback pass without modifying the Apple image.
- Direct GET/SET for process and thread scopes return -1/errno45. Separate real
  secondary pthreads verify their own TLS errno on both platforms.
- Request-canary and no-backend-delegation source tests pass; all 68 repository
  tests pass. No dataless materialization support is advertised.

Owned `xsim-native-aux` uses `native-spawnattr-iopolicy-prefix` and
`ios26-spawnattr-iopolicy-overlay`. Accepted v12 loader/server bytes remain
unchanged. The old prefixes and immutable snapshots are preserved. Frozen
`native-spawnattr-iopolicy-candidate-v13/snapshot.json`, SHA-256
`006f9a6e19cb278df56e0ca139c498cfeb12543fb62b0749faa445b7275124be`,
contains 116 read-only files. Trace is explicitly enabled to record the setter's
actual policy argument and the descriptor size/options; its Linux PID is the
caller's namespace PID. This permits bounded original xpcproxy observation
without Apple edits. The candidate passed the full regression and was promoted with identical installed provider bytes.

## Accepted v13 and original startup boundary

Accepted `.cache/large/native-spawnattr-iopolicy-provider-v13/snapshot.json`
has SHA-256 `b0d52d47624e59409dfab9874ff80ff5af0dddbbe49995a47ee161f0a9e28dbe`
and 118 read-only files. All 18 original component gates and BANK lifetime
passed on the same server 9401; BANK created and released 111 vouchers with
zero live records. All 68 repository tests passed. Evidence is under
`.cache/evidence/native-spawnattr-iopolicy-regression/` and
`.cache/evidence/native-spawnattr-integration/`.

`accepted-equivalence.json` verifies every hash and read-only mode. Of the
candidate's 116 files, 113 remain identical; three historical evidence files
were replaced with current acceptance, BANK and unit-test results, and two
verification files were added. All installed provider bytes are identical,
so bootstrap's candidate installation needs no reinstall.

Bootstrap's single unchanged original launch crossed the missing export.
The RunningBoard xpcproxy then waited in `__xpc_pipe_routine` for its parent.
The parent logged process-filter registration ENOTSUP45 for process 82 and
handler `0x100018910`. See `.cache/evidence/bootstrap-v13-core/verification.json`
and `parent-log-message.txt`. No actual requested dataless policy was observed;
the captured parent descriptors had options zero. This does not establish
daemon main, a Simulator boot, a SpringBoard frame, an app, or working input.
