## Status
Blocker: Original backboardd's firehose memory-port creation receives the truthful 46 and Apple's DISPATCH_CLIENT_CRASH ud2 kills it during startup; the fault is captured and kernel owns the real memory-port backend. The spawn-attribute diagnostic's host SIGPIPE failure remains cleared.
Evidence: .cache/large/bootstrap-v39-warm-firehose-passage-capture-v1/snapshot.json
Next: Preserve the measured trace-free attribute behavior while the original startup SIGILL is captured.

The warm original capture `2cb9966b` on accepted provider `6aa07b00` verifies
the logging-map correction and metadata callback passage. Its next observed
startup failure is SIGILL, with the exact instruction still unknown. See
[native kernel progress](../native-kernel-progress.md) for the controlled logger
condition and evidence. This is one shared original blocker clearance, not
an additional spawn-attribute gate.

## Independent production bridge replay

Display's frozen `display-v38-tracefree-bridge-capture-v1`, SHA `85dbd5b1`,
passes the unchanged production launcher with the original ephemeral stderr
pipe, with no regular-file sink or helper override. The real managed host
context works. Original CALayer/IOSurface/SFB reproduces all 256 pixels and
HID mask 7, then completes fences and normal cleanup. The probe exits 0 in
23.726 s. Server 47/start 715157 survives, and the next Mach request exits 0
in 0.223 s. This closes the diagnostic regression; SpringBoard and Simulator
GUI acceptance remain open. The original logging-map failure is recorded in
[native kernel progress](../native-kernel-progress.md).

## Removed stderr tracing after measured host startup failure

Accepted provider `native-spawnattr-stderr-provider-v38`, snapshot SHA
`470b21d7416018cd0530a687710338247e688487052e8039e965d4b9d10e2039`, removes the
optional direct stderr writes from this module. Display's frozen cause capture
`c50ac545` observes the real host per-user launchd's diagnostic write returning
EPIPE, followed by SIGPIPE and repeated child deaths. The historical tracing
option described below is retired; the builder rejects it. Policy validation,
attribute storage, errno and ordinary signal behavior are preserved.

The same public control on the previous provider dies with raw Linux status 13
for both setter and spawn. On the new provider, the closed-stderr setter exits
0 with errno 247, policy storage and signal state intact, and actual public
spawn executes and reaps `/usr/bin/true` with status 0. A separate ordinary
write to the same kind of broken pipe still dies by SIGPIPE. Genuine
managed-context list now completes in 0.580 s, compared with the earlier
63.056 s timeout. All 18 gates, BANK 111 created/released with zero live,
exact OOL reception and 159 repository tests pass. See
[native kernel progress](../native-kernel-progress.md) for hashes, live prefix,
server identity and evidence. No dataless filesystem backend or Simulator GUI
is claimed by this correction.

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
