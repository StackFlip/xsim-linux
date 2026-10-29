# Suite failure diagnosis, 2026-10-28

The original report and all diagnostic receipts are retained under
`.cache/evidence/coordinator-suite-failures-20261028-r1/`. This committed copy
preserves the original findings. The stable-source full-suite result below
supersedes the earlier pending validation status.

## Stable-source full validation after 707732a and 70f4727

The literal `python3 -m unittest discover -s tests` passes1009 tests in
714.190seconds, exit0, zero skips. The measured subprocess duration is
714.740100seconds. Evidence is
`.cache/evidence/bootstrap-full-suite-20261028-r1/attempt-2/`: full-suite.json,
full-suite.stdout/stderr, configuration.json, namespace.json, summary.json and
source-before/after.json. All907 pinned program/configuration/test files,
including the two new runner/test sources, are byte-identical before and after
the final run.

The reusable tools/run_bootstrap_test_suite.py supplies canonical fresh DATA
fixture roots, repository/tests imports, explicit xsim-bootstrap routing, pinned
container Python PATH and bytecode suppression. Its private mount namespace
provides short /tmp fixture paths and drops capabilities before discovery.
The semaphore evidence leaf is absent at entry. Five focused runner tests and
22 bootstrap-port fixture tests pass before the final full run.

Attempt1 is an interrupted failed attempt, not a full-suite result. Its initial
Docker guard rejected saved Docker argv inside GDB Python diagnostic data.
Raw fixture GDB stderr, interruption identity/SIGINT receipt, terminal streams,
exit receipts and unchanged source pins are retained. The correction distinguishes
GDB diagnostic data from explicit GDB shell execution; the focused regression
also proves runtime commands remain refused. No production observer or existing
test assertion changes. Earlier150-test/five-failure integration and cleanup
denial remain failed history; the separate corrected190-test integration pass
remains unchanged.

Fresh accepted-owner checks before and after both attempts pass using the current
tested controller, with server7117/start1084543, ten providers,72assets, all22
inventory entries, account data and five expected roles, with no originals or
tracers. Bridge598907/start528859 is freshly authenticated by argv, executable
hash and socket. Accepted85fc6aad/r45/v83 remains intact. No original replay,
provider/staging change, Blocker change, metric advance, commit or delegation.
The guarded display environment observer remains unqualified under its strict
contract; this broad pass does not qualify it. No capacity or filter stop occurred.
The ordinary runner failure and its correction stay on Codex; CLAUDE.md provider
order and all prior stops remain in force. Commit is pending the coordinator.

The coordinator makes one integration-only test correction after that full run:
the source-inventory test creates its own Git index so it also works inside the
hook's metadata-free archive. The production runner bytes are unchanged. The
1009-test receipt predates this test-fixture adjustment; the staged hook checks
the final five runner tests separately. Historical source pins remain verbatim.

High confidence that the broad failure contains several shared fixture-environment defects. No evidence supports a single GDB defect or a display source regression explaining all 54 results. Full qualification has NOT been restored. Two parent-signal timeouts remain unresolved. This is read-only research, no runtime round, original Apple execution, Darling command, container command, delegation or commit.

## Historical evidence and its limits

Display commit 0262281 records 968 tests, 42 failures, 12 errors and 2 skips, exit 1. Its all-tests-result.json records the discovery argv and only PYTHONPYCACHEPREFIX as environment. There is no separate all-tests.json/full inherited environment/launch-duration receipt beside those streams. This is a partial environment receipt, not proof that every unlisted environment variable was absent. Retained individual fixture receipts prove host GDB selection and host /workspace script lookups. all-tests.stderr SHA256 is preserved in input-pins.json. Read report.md and its final suite result without promoting six focused successes to whole-suite success.

The earlier full-suite.exit.json records wrapper exit 0 after 953.764780 seconds. Actual unittest stderr says 954 tests in 951.188 seconds, OK, no skips. Retained stdout/stderr SHA256 match their exit receipt; all four suite-wrapper-pins hashes match current wrapper bytes. The suite used a private tmpfs wrapper, explicit xsim-bootstrap routing, a Docker argv guard injecting a pinned Python PATH, absolute canonical DATA fixture roots, repository/tests PYTHONPATH, a pinned host-GDB wrapper and explicit observer GDB overrides. The Docker wrapper really executes Docker; it is not a host emulation layer. Do not replay it against a live owner.

suite-source-stability.json is passed=false for four documentation files. The recovery review independently verifies the retained observed source/test qualification and terminal receipt but explicitly excludes later hook/launcher changes from that historical whole-tree claim, with 55 manifest entries unreadable. Current 968-test tree and historical 954-test tree are not equivalent. No baseline equivalence is asserted here.

## Demonstrated causes and affected groups

* 13 historical results across exception, signal, daemon shutdown, live-stack and preference-write tests use the host fallback selected by tests/observer_fixture.py but retain /workspace script paths. /workspace does not exist on this host. Retained signal GDB stderr warns that the script is absent; retained daemon receipt shows GDB exit 0 and absent script, hence no observation.json. Preference fanotify has the same explicit missing-path error. observer_prefix(environment=...) returns [] on the host and silently drops its supplied configuration environment. The signal test additionally expects Docker-style terminal status 139 where direct host Popen returns -11. A host fallback alone is therefore not a valid fixture backend.
* 11 historical results across lsd receiving and containermanager reply match the lexical fixture path against /proc/PID/maps with endswith(image). The default ROOT/.cache/large path retains a symlink spelling, while Linux maps uses /mnt/DATA/xsim-linux-cache. tools/observe_containermanager_reply.py:126 raises StopIteration before arming. Current same-test A/B reproduces that failure using the permitted lexical output path and passes using its canonical DATA path. Do not weaken mapped inode/hash/instruction authentication to accept this mismatch.
* 26 historical results across CA service/query, display and SpringBoard getters, handle producer, manager properties, process connection, sandbox checking and startup-trap observation are consistent with GDB lacking the repository import path. Historical CA/query stderr directly reports No module named 'tools'; historical startup JSON records the same arm_errors with zero armed sites. Current CA and startup A/B tests fail without PYTHONPATH and pass with repository/tests PYTHONPATH. This is demonstrated for those representatives and source-supported for the common logger import, not a fresh reproduction of all 26 cases.
* PrivateVmShare's one historical failure is an explicit Docker error that the default xsim-native-aux container is stopped. tests/test_private_vm_share.py defaults there; successful-suite config instead selected xsim-bootstrap. No Docker command was run during this research.
* Workloop-priority attach's one historical empty-trace failure is reproduced on the current host. Retained raw shell stderr is strace: attach: ptrace(PTRACE_SEIZE, ...): Operation not permitted. Host ptrace_scope=1 and the fixture grants no PR_SET_PTRACER allowance to its sibling strace. Child exit 132 and shell exit 0 do not qualify the observer. The current permission failure explains the reproduction; historical test did not retain that stderr, so historical cause is an inference.
* Two parent-signal-route results, note-only and badread, remain unresolved. Retained captures authenticate wrapper and parent images and record real create/context progress, not missing Python imports. They exhaust their 8-second driver bounds before stage/unload-armed; badread driver elapsed is 16.935681 seconds including cleanup. Do not label these fixed by PYTHONPATH or simply extend deadlines. Display report acknowledges memory pressure during the preceding run; that is a timing hypothesis, not causal proof.

failure-groups.json lists all 54 entries grouped by module. Counts above include subtest result entries, matching the original list.

## Current discriminating runs

Exact argv, environment, exit, elapsed time and captured unittest streams are in the named JSON/stdout/stderr receipts here. Raw GDB streams and fixture receipts are under the matching DATA directory. Only tempfile destinations were redirected in memory to confine outputs; source and fixture semantics were unchanged. These are current diagnostic invocations, not historical runs or a new complete qualification.

1. container-reply-host-unset and container-reply-host-pythonpath each pass one unchanged ordinary-signal/trap/fault test using canonical outputs. PYTHONPATH is not the cause of its historical StopIteration.
2. container-reply-lexical fails the same test with StopIteration. Only output path spelling differs from the canonical case.
3. cadisplay-host-unset fails one existing client test with missing tools import. cadisplay-host-pythonpath passes that test with four real hardware sites and natural fault.
4. startup-host-unset fails one existing selected-thread test with missing tools import/zero sites. startup-host-pythonpath passes it.
5. signal-host-existing errors with StopIteration while raw GDB stderr reports absent /workspace/tools/bootstrap_signal_observer.py, despite PYTHONPATH being supplied.
6. signal-explicit-host.json directly launches the same unchanged compiled fixture and original observer with an absolute host script path and explicit XSIM_SIGNAL_CONFIG. GDB exits 0, emits fault-observed, and the fixture naturally exits -11. This diagnostic invocation is NOT a passing existing unittest; it distinguishes the path/environment contract and exit-status convention.
7. priority-host fails the existing attach test. Its subprocess-results.json preserves the permission-denied strace output hidden by the test's final assertion.

Nix GDB 17.2 is the current host binary and passes the canonical/qualified cases above. There is no demonstrated need to replace it. The historical pinned GDB remains a different tool selection; tool equivalence is not claimed. Apple image/provider execution hashes are null in these current receipts because no Apple image or provider executed.

## Smallest concrete correction and next check

For an owner-coordinated qualification, first restore the already demonstrated harness contract: canonical DATA paths for fixture roots, repository/tests PYTHONPATH inherited by host GDB, explicit approved synthetic-container selection, and pinned tool/command/environment receipts. Schedule that container-dependent portion only when its owner releases the live child; this research does not change or use either owner's state. Restoring that configuration avoids the broken host fallback and stopped aux default without changing observer security checks. The historical wrappers have embedded output roots and are not reusable verbatim.

Minimal source corrections if host execution is intended: tests/test_containermanager_reply_observer.py should resolve base/output paths before embedding them; inherited tests/test_bootstrap_lsd_receiving.py then shares the correction. tests/observer_fixture.py must expose a host-aware command/path/environment contract rather than returning [] and discarding environment. Migrate callers in tests/test_bootstrap_exception_observer.py, tests/test_bootstrap_signal_observer.py, tests/test_daemon_shutdown.py, tests/test_live_stack_observer.py and tests/test_preference_write_observer.py to that contract, including host return-code expectations. Supply the repository import path centrally to host GDB, or derive it in tools/bootstrap_logger_observer.gdb.in and tools/cadisplay_service_observer.py. For tests/test_workloop_priority_trace.py, grant PR_SET_PTRACER in its synthetic fixture before advertising attach readiness, with an explicit readiness handshake, and preserve strace stderr before checking trace contents. Do not change host ptrace policy or original-process permissions. No source fix was applied.

Before any whole-suite rerun, the next discriminating check is the two existing parent-signal modes alone in an idle host context, retaining their per-event monotonic timings and driver receipts. They use tools/observe_parent_startup.py plus tests/test_parent_signal_route.py and do not require an owner container. Investigate authentication/stop-loop time against the deadline if they recur; no backend repair or timeout increase is justified yet. Existing passing representatives do not certify every affected fixture, resolve skips, or restore complete qualification.

Commit not applicable. No tracked files were written by this research.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Bootstrap fixture recovery, 2026-10-28

Evidence is `.cache/evidence/bootstrap-lsd-mount-path-20261028-r1/report.md`.
The shared selector now carries configuration and repository/tests PYTHONPATH
through explicit host or container commands, resolves script paths for that
backend, and distinguishes host negative signal status from Docker status.
Container-reply roots are canonicalized before mapping authentication. The
workloop fixture grants ptrace only on its synthetic process before publishing
readiness; attach stderr is checked for permission failure. Authentication and
signal observations remain unchanged.

The first host run records 30 tests with three signal failures and one missing
signal import in the edited live-stack test. That import is corrected. The
three host signal cases authenticate through /proc/PID/root while requiring
map_files in their assertions; those assertions remain intact. Explicit bootstrap
container qualification passes all 11 signal/preference-write/live-stack tests.
The final host affected-module run passes 36 tests with zero skips. Subsequent
controller/staging tests pass 13 tests. The parent-signal groups pass two tests
with all existing modes and unchanged deadlines in 33.277 seconds; event timing
and per-command receipts are retained. This does not establish the cause of the
historical timeouts. The initial parent invocation's wrong class name is retained
separately as a loader error.

CA/startup modules outside the allowed scope still need repository/tests imports
at their GDB launch boundaries; private_vm_share still needs explicit approved
container routing. Their source was not edited. No complete-suite run or new
whole-tree qualification is claimed. Display's concurrent edits are excluded.

## Staged-hook integration correction

The first integration hook runs150 tests in146.391seconds and fails five extended
lsd cases with StopIteration. Their override still embeds a lexical fixture
path, separate from the repaired inherited base class. The coordinator resolves
that root too. Hook cleanup also fails on root-owned container bytecode in the
staged export; the Docker guard now explicitly carries PYTHONDONTWRITEBYTECODE.
A synthetic Docker environment test checks that imports create no staged-tree
bytecode. The failed hook is retained in the coordinator transcript and staged
artifacts under `.cache/large/pacing-improvements-20261025-r1/staged-3qgp1lhz/`.
No assertion or hook is bypassed; the corrected staged check remains pending.

The corrected staged tree passes190 tests, zero skips, in183.444seconds and
commits as707732a. The complete merged command stream, staged tree and command
receipt are in `.cache/evidence/coordinator-bootstrap-integration-20261028-r1/`.
This is the affected-hook result; stable-source full discovery remains pending.


## Auxiliary stable-source validation, 2026-10-28

Fresh guarded discovery passes 1040 tests, zero skips, exit 0, in 1045.412
unittest seconds and 1047.001320 subprocess seconds. Evidence is
`.cache/evidence/native-stable-full-suite-20261028-r1/report.md`, with exact
commands, streams, timings, requested/executed Docker routes, namespace receipt,
export proof and byte manifests under `attempt-12/`. All 1004 tracked files
match committed `6f13efe`; the two added validation files match the export.
All 3837 exported input hashes match before and after discovery. This scope
excludes concurrent bootstrap/display WIP. Program, test and configuration
inputs are read-only; dedicated synthetic scratch leaves remain writable.
Historical binding paths are relocated in copied JSON with original/export
hashes retained. Existing source and test assertions are unchanged.

The new parameterized `tools/run_native_test_suite.py` reuses the bootstrap
runner's guard, namespace, capability-drop and fixture configuration helpers
read-only. Its four tests cover aux routing, export imports, real PID namespace
fixtures, prohibited operations and new-file byte inventory. The final 28-test
preflight includes the real GDB/strace wait fixture, baseline/controller fixtures,
PID-counter test and progress-note checks. The literal xsim-bootstrap observer
label remains for fixture compatibility; all 384 real fixture Docker commands
execute solely on xsim-native-aux, with zero refusals. The combined audit includes
all 390 Docker commands including aux authentication and lifecycle operations.
Host cases have zero inherited/permitted/effective/ambient capabilities and a
private short /tmp. No GDB/strace qualification is replaced with mocks.

The retained ten gc2p provider hashes and census authenticate before and after.
The final census contains only baseline sleep and the read-only authentication
process; aux returns to its initial exited state and ri1p remains stopped.
Kernel/native source and the frozen candidate match their before/after manifests.
No original Apple execution, Darling launch, provider install, runtime mount,
other-owner operation, commit or delegation occurs. This is validation preparation;
no runtime Blocker, metrics count or GUI acceptance changes. Commit pending coordinator.

Attempts 1-9 retain export/preflight failures and two interrupted discoveries.
Attempt 10 completes 1039 tests in 1112.984 seconds, zero skips, exit 1: missing
exported real wait-tracing dependencies, an overbroad synthetic PID namespace
refusal, and an omitted historical evidence directory. Attempt 11 stops at
preflight on the corresponding PID-counter nsenter refusal. These wrapper/export
corrections do not edit existing tests. Attempt 12 passes preflight and full
discovery; no broad run follows that clean pass. All earlier receipts remain.
The historical full1009 green baseline, full1028 two fixture-label setUpClass
refusals and separate 5+6 successes retain their original scopes. The display
guard remains unqualified under its strict contract. The original launchctl
wait question remains open; this suite does not measure it.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Host bootstrap-port signal status correction

Read-only diagnosis reproduces all nine failures from the interrupted host
working-tree discovery. Each fails at tests/test_bootstrap_port_observer.py:1213
with -11 !=139: cancel, checkin-handler, internal-method, listener-callback,
lower-cache, modern-bootstrap, original-process-lookup, peer-activation and
resolver. The frozen18d9851 inputs remain unchanged. The28-test diagnosis gives
19 passes/nine failures with separate verbose tracebacks and receipts. Evidence:
`.cache/evidence/host-suite-failure-diagnosis-20261028-r1/report.md`.

The host observer_prefix returns a nonempty env command to carry imports.
Its truthiness therefore does not indicate Docker routing. The test now uses
observer_fixture.signal_status(SIGSEGV), which explicitly chooses host -11 or
container139. This changes two test lines and no observer behavior or signal
handling. Existing helper contract tests cover both routes. Commit-time checks
exercise the remaining bootstrap-port capture assertions after this correction;
the earlier1040-pass immutable container export remains a separate full-suite
scope. No new full-suite, original runtime gate or failed observer-mode
qualification follows from the correction.

The interrupted production-finalization stack identifies the later active test,
not these nine failures; no production finalizer was executed in the diagnosis.
No container or original process was touched by that read-only task.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Committed 6d54399 synthetic full validation after cdb4944

Evidence: `.cache/evidence/native-stable-full-suite-20261028-r2/report.md`.
The literal `python3 -m unittest discover -s tests` completes 1122 tests:
1121 pass, one failure, zero errors/skips, exit 1, 953.346 seconds
(954.351974 seconds subprocess). This is synthetic validation preparation,
not a runtime blocker clear or qualification of later live owner work.

The sole failure is
`test_bootstrap_helper_authentication.MatchingCallerAssemblyTests.test_real_numeric_helper_gate_ownership_and_controller_seams`
at line 930. Its real four-test aux subprocess fails
`Controls.test_host_identity_stays_strict_and_numeric_output_is_bound_to_live_nspid`:
`test_controls.py:102` calls `ready`, whose line 59 finds no ready marker
within the unchanged three-second deadline. The nested four-test run takes
5.333 seconds. This existing fixture failure is retained without repair.
Exact traceback, build/control commands, streams, pins and authored fixture
inputs are linked in the report and `artifacts/attempt-3-receipts/failure-scope.json`.

The export pins commit `6d54399e8336e15ac135b79bcbab22658a1b0e74`
with only the validation wrapper/test copied from this dispatch. All 1044
committed files are inventoried with two explicit validation overrides;
4316 exported inputs match before/after. Both frozen provider trees needed
by the committed platform trace test are included. All 442 frozen provider
origin inputs still match, and 232 additionally inventoried external fixture
inputs are unchanged. Attempts 2/3 have identical product and fixture input
hashes. The three pre-existing live display edits were excluded.

Attempt 1 is an interrupted export, before aux lifecycle or discovery;
the wrapper's new Git comparison needed symlink text rather than target bytes.
Attempt 2 completes 1121 tests in 1200.945 seconds (1202.095499 subprocess),
with seven failures/five errors, zero skips, exit 1. Its D-Bus Unix socket
names exceed the kernel path limit. Other display/observer assertion and timing
failures are also retained verbatim. A validation-only path-length guard
requires the short private DATA work path used by attempt 3. The latter's
real 32-test preflight passes in 23.239 seconds, zero skips. No existing
expectation, signal behavior, observer or timeout was changed.

Each completed attempt records 384 real fixture Docker calls solely on
xsim-native-aux, zero refusals, plus six lifecycle/authentication calls.
The ten installed gc2p providers match retained snapshot 252b3db0 before/after;
owner metadata, protected native sources and frozen candidate bytes match.
Final census contains only baseline sleep and authentication Python, and aux
returns to exited. No other-owner operation, original Apple execution, Darling
server launch, provider install or runtime mount occurs.

A reporting-only change after discovery makes the wrapper select the outer
unittest summary after an embedded failed child summary. All nine final
wrapper tests pass in 0.006 seconds, exit 0. The original generated summary
that incorrectly selects the nested four-test count is preserved alongside
`corrected-summary.json`; executed and final validation-file hashes are in
`artifacts/invariants.json`. No complete-discovery claim covers that later
reporting-only correction. The original 1040-pass 6f13efe export, interrupted
mutable discoveries, nine host signal-status failures and prior scopes remain
unchanged. No progress Status, queue, shared ledger, gate/count, commit or
delegation changes. Remaining question: why did numeric-proof not publish ready?

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Numeric-proof ready publication diagnosis

Two unchanged passive replays pass all four controls within the existing bounds.
They measure helpers blocked in Linux fsync(fd4), stateD, with a complete
.publishing inode and no ready name. The same inode later becomes ready. Their
write-to-publication inode intervals are25.876567ms and26.078129ms. Historical
failure timestamps show a3.239958711-second interval from written data to
publication, exceeding the fixture's unchanged three-second ready bound. This
strongly implicates pre-publication durability latency; the historical blocking
syscall was not recorded, so the entire interval is not proved to be fsync.
Evidence: `.cache/evidence/numeric-proof-readiness-20261028-r1/report.md`.

Attempt1's strace triggers the existing strict foreign-task-tracer refusal and
is not a numeric-proof reproduction. Passive attempts2/3 leave identity and
ownership checks intact, capture real namespace/PID/start and marker inode
transitions, and retain all commands/streams/exits.962 relevant input hashes,
ten providers and retained auxiliary metadata are unchanged; aux restores stopped.
Three passive observer tests pass and final source pins match. No product or
historical fixture file changes, no full replay and no original Apple execution.
The completed1122-test/one-failure result remains failed.

Next review native/bootstrap_runtime_launch_gate.h:127 against the actual live
rendezvous/crash-durability contract before changing publication. Preserve the
exclusive inode/full write/link, ownership, nonce/lifetime and timeout checks.
Historical controls call ready before their cleanup try/finally; lost historical
stdout/exit and that maintenance issue remain documented without editing evidence.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Live gate publication correction

The protocol review finds a fresh-nonce, live PID/start/NSpid-bound, stale-
rejecting one-shot rendezvous, with no crash-recovery consumer. The helper now
omits only pre-publication fsync. Complete write, successful close, exclusive
link/unlink, inode/owner checks and all release/abort/consumption checks remain.
Neither three-second fixture readiness nor30-second protocol lifetime changes.
Contract and code references: [gate publication](bootstrap-gate-publication.md).

Five new tests exercise real filesystem publication and independent reader opens,
including partial-write/closed/link pauses, same inode and exclusive names,
write/owner/close/link failures, and blocked/EIO durability injection. A separate
synthetic former-expression control validates those injection paths. Eleven
unchanged host gate tests and four unchanged root aux matching-caller controls
also pass:20 affected tests, no skips. No frozen runtime helper is rebuilt or
replaced; held production admission/prelookup stops remain held.

All four delivered file hashes match the final input receipt. Ten providers and
retained auxiliary state remain unchanged; aux restores quiet/stopped. Historical
inputs remain immutable, with only the intended current header differing from
the prior962-input inventory. Evidence:
`.cache/evidence/gate-publication-durability-20261028-r1/report.md`.
The earlier1122-test result remains one failure. Complete validation must use a
new explicit committed scope containing this correction; no later full pass is
claimed here. Exact historical syscall and ready-before-try fixture cleanup are
separate unresolved questions, not required crash-durability assumptions.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Immutable validation after gate publication correction, 2026-10-28

The complete committed export at `44acdea0a27b0c8adb9f8797fb2b1cec2ae897cf`
plus the two pinned validation wrapper/test overrides completes **1160 tests,
1156 pass, four failures, zero errors/skips, exit 1**. Unittest reports
1390.870 seconds; discovery subprocess duration is 1392.878693 seconds.
Evidence is `.cache/evidence/native-stable-full-suite-20261028-r3/report.md`,
with exact commands, configuration, namespace, raw streams and receipts under
`artifacts/attempt-1-receipts/`. This is a failed full-suite result.

The formerly failing numeric-proof case runs first on that exact export and
aux route, passing one test in 2.418 seconds. The remaining preflight passes
33 tests in 24.609 seconds. Nine wrapper tests pass separately. Full discovery
also passes the nested four matching-caller controls in 17.584 seconds. None
of those narrower passes replaces the full-suite result.

The four failures are retained verbatim in
`artifacts/attempt-1-receipts/failure-tracebacks.txt`, with immutable input
scope in `failure-scope.json` and copied raw output indexed by
`artifacts/failure-raw-index.json`:

- `NestedNamespacePrerequisiteTests.test_nested_contract_requires_ambiguous_mount_refusal`
  fails at helper authentication lines 140/134; its worker line 108 times out
  in `child.communicate(timeout=7)` during loader cleanup.
- `OwnedNestedPrelookupTests.test_failed_postattach_owner_guard_detaches_without_arming`
  fails at lines 504/494/436. The exact assertion says
  `failed prearm guard armed hardware`, but the retained observer result
  reports `ValueError('synthetic prearm barrier deadline')`, zero hardware
  sites and zero validations. The assertion text does not prove arming.
- `FrozenGetterHostTests.test_bound_detaches_live_process` fails through
  getter observer line 49 and backlight getter line 110 on `0 != 4` armed
  breakpoints. Its existing TemporaryDirectory cleanup deletes private raw
  logs before the outer result. Its traceback survives; raw cause is unproved.
- `ServerSignalCountTests.test_exact_composed_observer_bounded_detach` fails
  through signal-count lines 72/66 and parent-startup lines 307/251 because
  `capture/phase-3-armed` is absent. Raw driver/GDB files remain in the
  matching startup fixture and the copied failure evidence.

No product change, weaker assertion, skip, deadline extension or full-loop
retry follows. The next diagnostic question is what prevented cleanup and
prearm/getter/phase arming within their unchanged bounds. Sampled filesystem
waits during preparation and finalization are observations, not a proved cause
of these four failures. The historical blocking syscall remains unrecorded.

The fresh short work root is `/mnt/DATA/xsim-linux-cache/nr3s`; `nr2s` and
all prior attempts are preserved. All 1049 committed files verify against Git
objects, with only the two named overrides. All 4321 pinned exported inputs,
274 external inputs, 442 frozen provider-origin inputs and protected native/
frozen bytes match before and after. The wrapper/test hashes also remain
unchanged through execution. Export includes committed fixture inputs and
retained historical inputs; concurrent bootstrap/display WIP is excluded.
Git symlink checks, short socket guard and outer-summary parsing remain.

All 385 real fixture Docker commands route solely to xsim-native-aux, with
zero refusals, plus six lifecycle/authentication commands. Ten gc2p providers
and retained metadata authenticate unchanged against snapshot
`252b3db0759f1df9747014d0e942d255d38ef1700a98c84dc0c3d3d1e7e487c8`.
Before/after censuses contain only baseline sleep and authentication Python;
aux returns to exited. No original Apple execution, Darling launch, runtime
mount, provider install, other-owner operation, frozen runtime helper change
or production-stop change occurs. No shared coordination/index/Status/ledger
edit, delegation or commit occurs.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Four-fixture diagnosis with retained inputs, 2026-10-28

The targeted diagnosis preserves the failed1160-test result. Two host cases
pass once, and two auxiliary cases pass in each of three attempts; these reruns
establish no fix. Evidence:
`.cache/evidence/four-fixture-failures-20261028-r1/report.md`, with exact case
identities and remaining gaps in `artifacts/diagnosis.json`.

- Nested cleanup reaches its refusal artifacts before `communicate(timeout=7)`
  expires. Historical pipe ownership and the blocking syscall are absent, so
  the underlying cleanup cause remains unknown.
- Prearm records zero hardware sites and validations. Publication of `guard-go`
  follows `attached.json` by5.199321343seconds; the controller eventually
  publishes it. The intervening callback/publication operation was not captured.
- Getter's historical refusal reason was deleted. Its passing replay arms four
  sites. Retention-only changes now save fixture context and cleanup streams
  before temporary-directory deletion; bounds and assertions are unchanged.
- Signal-count authenticates phase1 and reaches `signal_call`, then detaches at
  its bound without `signal_return` or phase3. The intervening per-thread
  operation remains uncaptured; no image refusal was recorded.

A new passive `/proc` sampler preserves the synthetic command's signals and
fault in its qualification test. The first two auxiliary monitor startup
failures are retained; the third records148 samples across16 PIDs and19
PID/argument combinations. All4323 derived input hashes and retained historical
raw hashes match. The three delivered source/test hashes match the executed
derived copies. Ten auxiliary providers and retained metadata match the prior
baseline after every attempt, with a quiet census and stopped container.
There is no original Apple execution or new full discovery.

Next, measure callback entry/exit and publication separately, plus the operation
between `signal_call` and its missing return. Preserve cleanup pipe ownership on
failure. Passing reruns and file timestamps alone cannot assign a cause.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


## Instrumented arming intervals, 2026-10-28

No historical failure reproduces, and no behavioral correction is demonstrated.
The failed1160-test discovery remains failed. Evidence:
`.cache/evidence/fixture-arming-intervals-20261028-r1/report.md` and
`delivery.json`; operation-level joins are retained in each measured attempt.

Final prearm callback takes0.426ms; publication takes35.362ms, including
30.398ms inside fsync. The prior replay measures0.318ms/32.118ms/28.632ms.
Those passing timelines do not explain the historical5.199321343-second gap.
Final bounded signal-count resumes56.984ms after signal_call and reaches
signal_return after79.509ms; the fault control takes82.135ms. Both reach the
return/create/phase3 sequence with unchanged deadlines and assertions.
Observer emit/flush/JSON replacement stays synchronous; one replay measures a
306.196ms replacement. This does not identify a historical blocking operation.

The opt-in recorder buffers Python/C call boundaries until close or normal
exit, and the passive sampler now includes per-thread syscall context. Nested
cleanup retains a timeout census and partial streams before re-raising. Frozen
controllers remain unchanged. Final qualification passes three tests, and both
measured exports pass host fault/bound and auxiliary cleanup/prearm pairs.
The initial setup failure from a missing import path remains, with its precise
elapsed time unavailable. No broad discovery or original Apple run occurs.

Root verifies all six delivered/executed source hashes. Final4325 derived inputs,
parent4323 inputs and retained historical raw copies verify unchanged. Both
attempts restore ten auxiliary provider hashes and retained metadata, finishing
quiet/stopped. Instrumentation changes scheduling and samples can miss short
syscalls. The next unchanged failure must distinguish time spent in publication,
JSON replacement, authentication and target execution; current passes cannot.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


Integration's first staged hook runs125 tests with20 failures in175.174seconds.
All failures shown are nested child imports of helper_auth: the hook's evidence
symlink names a host-only checkout path. The test now passes its canonical DATA
retained-source root and baseline module path explicitly into both container
worker routes, including the namespace/prelookup source selection. Frozen source
bytes, deadlines and assertions are unchanged. This is a fixture-path correction;
it does not explain or clear the four historical full-suite failures. The child's
six delivered/executed hashes were verified before this separate review edit.


The second hook uses canonical sources and passes the nested import cases,
but fails three of125 tests in232.757seconds: BootstrapServiceStop bounded
phase3, BootstrapServiceStop fault stage, and BootstrapShutdownLifecycle bounded
phase3. No failure is relabeled as a pass. The hook removes its temporary raw
export at exit, so the tracebacks survive only in the tool transcript. Code
integration remains pending; this documentation checkpoint records the verified
diagnosis, child source pins and later path correction separately. Bootstrap's
next child must retain a failing export and determine the overdue operation
before claiming corrected qualification, then take its queued unote measurement.


## Observer publication checkpoints and remaining helper exit waits, 2026-10-28

Evidence: `.cache/evidence/bootstrap-unote-qualified-20261028-r1/report.md`.
A profiled failing service-stop capture spends5442.882ms in40 saves versus
21.750ms in ptrace calls. Another missing-stage capture samples rename82 and
blk_mq_get_tag across two intervals spanning7.883/8.286seconds while the target
is ptrace-stopped; operands and continuous blocking are unproved. This measures
publication overhead, without attributing the earlier125/three-failure run.

The observer now buffers intermediate events and saves at authenticated release
markers and final detach. The regression fails before the change and passes
afterward: all40 ordered events persist before a marker; failed publication
prevents the marker. Fixed profiled captures use10 saves. Twelve startup and
12 profiled service-stop/shutdown controls pass, plus25 other controls. Failed
hook exports now retain commands, streams and receipts instead of disappearing.
Profiler line tracing is explicitly opt-in to reduce diagnostic perturbation.

The baseline125-case run passes in262.397seconds. An invalid profiling attempt
is interrupted after a permission error; the corrected profiled125-case run has
22 failures in590.930seconds. Final affected126-case run has two helper cleanup
timeouts in241.063seconds. No bound, assertion or skip changes, retry-to-green
claim, full discovery or original backboardd attachment occurs. The exact queued
unote tuple stays Unverified. Root verifies six final source/test hashes and the
unchanged parent/derived inputs and staged provenance.

Both final failures are nested_baseline_worker communicate(timeout=7). Retained
cleanup-timeout.json records only the server, no remaining descendant pipe
holder, with empty cmdline and exit_group231 in progress. One samples
blk_mq_get_tag, the other wait_for_commit. This narrows current cleanup diagnosis;
it does not independently identify the kernel teardown operation or explain
earlier historical failures. Keep the helper waits separate from observer event
publication and from the original unote measurement.

Accepted server3939881/start3743529, ten providers/72assets/22inventory/accounts,
five roles, bridge and Mach checks pass.264 global zombies are retained without
birth attribution; these scoped accepted checks do not prove global cleanliness.
The wrong-container bridge lookup remains exit1 before host verification passes.
A fresh exact unote observer still needs its own passing signal/trap/fault/detach
qualification; unrelated historical suite failures grant no original result.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>


Coordinator integration's staged treeede4f75415a223bb40f331b9969ed3b777ae0d96
passes153 affected tests in199.261seconds, with no failures/skips. This integrates
the buffered diagnostics, canonical source paths, checkpoint publication and
failed-export retention after the child's126-case result. It does not attribute
the earlier helper timeouts or replace complete discovery's1160/four-failure
scope. Original backboardd capture and the queued lifetime proof remain absent.

## Focused prelookup failure retention replay, 2026-10-28

The later immutable staged tree17ce9945 runs 278 tests with three failures.
Two OwnedNestedPrelookupTests reach the seven-second loader cleanup timeout;
the bounded case observes exited before its go marker. Read-only triage verifies
the same fixture/module bytes as a prior passing scope, without establishing
complete environment equivalence, a source regression or a shared cause with
the older 126-case and full-discovery failures.

Retention-only instrumentation records the active exception, partial timeout
streams, server/descendant pipe holders and per-thread syscall/wait context,
plus gate bytes and monotonic deadline/cleanup timestamps. The C fixture,
seven-second bound and assertions remain unchanged. The three named cases then
pass in39.619seconds. No timeout is reproduced, so no lifecycle repair or cause
is claimed. The profiler's final flush PermissionError is retained separately;
it does not invalidate worker receipts or establish a test failure. Instrumented
timing is not evidence of equivalence with the failed staged run.

Evidence is `.cache/evidence/prelookup-fixture-replay-20261028-r1/report.md`;
completed staged failure and triage are under
`.cache/evidence/coordinator-staged-suite-triage-20261028-r1/`.
This focused scope neither replaces full discovery nor gates the independently
qualified original volume observer. Retention source is integrated separately
before another pending-code/full-discovery validation.

The integration hook subsequently refused tree84989ecc932c5c6b729665dc4630e733e2585fc4.
It ran115 tests in231.995seconds with one failure in
NestedNamespacePrerequisiteTests.test_nested_contract_requires_ambiguous_mount_refusal.
This is the baseline worker's seven-second cleanup bound, separate from the
three prelookup cases above. Retained cleanup-timeout.json records loader3948394
in exit_group, disk sleep at barrier_all_devices, with no file descriptors and
no sampled descendants. That sample identifies the observed exit wait; it does
not establish its kernel cause or equivalence with the earlier cleanup failures.
The failed export is
/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1/staged-j5ul54w7.
Retention source remains uncommitted pending diagnosis and ordinary hook checks.

Read-only review in
`.cache/evidence/coordinator-baseline-teardown-review-20261028-r1/report.md`
verifies stable process and mount identities through the pre-stop capture and
the final authentication collision-refusal receipt. The C fixture leaves kill
and waitpid results unchecked; the timeout lacks a kernel stack and terminal
census. A late exit wait is measured, but successful cleanup and its kernel
cause remain unproved. The next bootstrap-owner replay adds phase, exception,
checked kill/wait and terminal receipts while preserving the existing bounds
and authentication assertions. It runs only the failing case after the active
original round. No namespace, backing-store or deadline repair is justified yet.

The auxiliary predecessor checkpoint then fails its ordinary hook on immutable
tree2092defab91e4e2097452abcb7bfd3d8dfd4670b. The export at
/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1/staged-sbudelaw
retains the exact command, environment and streams. It runs 346 tests in
553.851 seconds with nine failures: two prelookup cleanup timeouts, a bounded
observer returning exited, two missing SIGCHLD observations, two missing armed
markers and two parent-signal-route durations exceeding twelve seconds.
This broader result supplies no common cause or auxiliary source attribution.
The baseline teardown review does not explain these additional failures.
No hook is bypassed and no broad retry is queued without new evidence. The
single-case bootstrap-owner diagnostic remains the next measured maintenance
step. Exact source checkpoints remain pending; earlier exports stay retained.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Checked baseline teardown replay

Evidence is
`.cache/evidence/baseline-namespace-teardown-replay-20261028-r1/report.md`.
Three focused baseline replays pass in 2.864, 2.608 and 3.466 seconds. Each
records body success, kill-init0, actual init wait/status9, loader raw exit0 and
a final absent census for the original recorded process lifetimes. All original
pipe identities and phase timestamps are retained. The original seven-second
cleanup and outer25-second bounds and authentication assertions remain intact.

Actual same-PID/start kernel stacks during these successful exits show
write_all_supers calling barrier_all_devices under Btrfs synchronization,
ovl_sync_fs and deferred mount cleanup in do_exit. This measures a real release
path. No timeout recurs, so its historical duration, every historical frame and
a safe backing or lifecycle repair remain unproved. Two sampler tests pass;
there is no broader suite or original-process pass in this maintenance.

The four returned files match the frozen replay pins. Inherited prelookup
retention keeps its prior provenance. Source routing preserves executed frozen
bytes through both interpreters. Independent accepted85fc6aad/r45/v83 owner,
Mach and real bridge checks pass without provider/prefix change. The previous
346-test/nine-failure export remains unresolved; new integration checks use
these diagnostics without reclassifying those failures.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Instrumented integration reproduces post-reap writeback wait

The diagnostic checkpoint hook runs128 tests in287.943 seconds with two
baseline namespace cleanup timeouts. Exact export is
/mnt/DATA/xsim-linux-cache/pacing-improvements-20261025-r1/staged-mh44w0vo,
tree287d8b8781347c6ddd17858c2a49f11c8e6cece2. Both cases record body-success
and kill-init0/wait-init status9 before the seven-second timeout. Loaders
3950408/start5323729 and3950421/start5324534 are still in exit_group at timeout,
with actual wb_wait_for_completion, __writeback_inodes_sb_nr, sync_filesystem,
ovl_sync_fs and deferred mount-release frames. Original descendant lookups
return ENOENT; sampled pipe holders are the worker's own read ends.

This is new timeout-time evidence, distinct from the three successful replays'
barrier_all_devices stacks. Verification and exact output pointers are in
`.cache/evidence/coordinator-baseline-writeback-timeout-20261028-r1/verified-timeouts.json`.
The next bootstrap maintenance task removes the synthetic fixture's unnecessary
dependency on backing-filesystem writeback during overlay teardown, with real
namespaces, authentication assertions, init reaping, loader joining and deadlines
preserved. It must demonstrate actual cleanup and the changed release behavior;
recording body success alone remains insufficient. No original-runtime mount,
provider or accepted prefix is changed by that fixture repair. Other historical
suite failures remain separate until their own checks pass.

## Fixture-local volatile overlay passes affected checks

Evidence is
`.cache/evidence/baseline-overlay-teardown-fix-20261028-r1/report.txt`.
The authored owner-tree fixture requests volatile, and actual kernel mountinfo
reports fsync=volatile. This omits the backing sync dependency measured at the
two timeout points. Linux documents this option for recreatable overlays at
https://docs.kernel.org/filesystems/overlayfs.html#volatile-mount . Live namespace,
image identity and joined cleanup remain the fixture contract; crash durability
is not an assertion. Each fixture uses fresh upper/work trees.

All lower/upper/work paths and Btrfs backing remain. Mode receipts verify the
actual overlay, and the baseline worker now checks joined loader return0. The
seven-second cleanup, outer25-second bound and every prior authentication
assertion remain. Six retained successful baseline executions prove init reap
status9, loader raw wait0, absent original process lifetimes and no final pipe
holders. Cleanup communicate takes 0.069 to 0.144 seconds. Root verifies these
raw joins and all four final returned/frozen source hashes.

Two focused baseline, ten prelookup and two sampler tests pass. The final entire
helper module passes20 tests with no skips. Preparation/import/alias-spelling
failures remain recorded separately; no timeout is swallowed or lucky-pass
retry substituted. The existing diagnostic code and inherited retention remain
included with provenance. Independent accepted owner/Mach/bridge checks pass
without provider/prefix change. Ordinary staged integration and full discovery
remain pending. This fixes the demonstrated synthetic teardown dependency, not
all earlier timing or numeric-proof failures.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Preserved-base full discovery passes with one closure limit

The literal discovery command passes1381 tests with zero skips and exit0 on
committed base abf07269df092ffd7ece9d6930ae0e079067d463, tree
4903f2daa0834f819bcd386ac0dca06d7cbe9fd9, plus two explicit harness overrides.
The runner now requires a full commit ID and routes synthetic Python imports
to frozen source; genuine historical external inputs are copied and routed
explicitly. Root verifies1078 Git blob hashes, both override hashes, raw result
streams,4350 recorded stable export inputs and274 recorded stable external
inputs. The child runs one complete discovery and no tests after its pass.

A historical registration-config.json read by the auxiliary volume test was
found only during execution. Its supplementary pin proves sample-to-end
stability, not launch-to-end immutability. Complete immutable dependency
closure remains unqualified. Future exports must add that genuine config to
the launch-time frozen external map. This pass covers the named base and
overrides, not later HEAD. No historical failure receives a new inferred cause.

Aux returns stopped with all ten providers, retained metadata and protected
bytes unchanged. All385 fixture routes target auxiliary. Evidence is
`.cache/evidence/coordinator-current-immutable-discovery-20261028-r1/report.txt`;
root verification is
`.cache/evidence/coordinator-immutable-discovery-integration-20261029-r1/verification.json`.
This maintenance changes no original-process Blocker or metric.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Final October29 host-suite failures remain open

Auxiliary's later host discovery finishes1504tests with44failures and2skips;
bootstrap's separate discovery times out124 after900seconds. Exact receipts
remain in native-user-container-reply-20261029-r1 and
bootstrap-filesystem-interposition-20261029-r1 evidence. Neither result is
replaced by the passing scoped119/74 observer checks or old1381-test export.
Read-only triage and file:line pointers are in
`.cache/evidence/coordinator-final-suite-triage-20261029-r1/report.md`.
It classifies34 host status mismatches, three authenticated proc/root fallback
assertions, one malformed host argv and one unavailable-container case; four
getter arming cases and one fanotify actor PID remain unresolved. No source
regression is demonstrated, and a green current suite is not established.
Recover existing setup/namespace receipts before new bounded controls, then
qualify a current immutable export with complete launch-time external pins.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Retained getter and fanotify review after explicit resumption

The read-only review is
`.cache/evidence/coordinator-getter-fanotify-review-20261029-r1/report.md`.
Root verifies its 90 retained input hashes and ten source comparisons against
both recorded generations. This review runs no tests or runtime operations.
All five causes remain unresolved; no repair or current-suite pass follows.

The four failed getter assertions default an absent armed count to zero.
Their GDB result, setup errors, rendered configuration and failed image pins
are missing from the searched archives. Passing frozen controls arm four
authenticated sites, but do not identify the failed host setup's cause.
Some retained measured-device paths are inaccessible; they are not declared
empty. A new single host chain control must retain its complete setup and
cleanup receipts within the existing bounds if no further archive is found.

The fanotify failure's actual host argv and actor birth, credentials and
namespace receipts are recovered. Its decoded target events have PID zero,
while retained samples show the actor alive during the file cycle. The
watcher's privilege/namespace receipts and raw event buffers are missing.
The actor's credentials do not establish the watcher's. Neither metadata
decoding nor kernel PID suppression is assigned as the cause. A separately
owned single synthetic fault control must retain both identities, init/mark
results, raw read bytes and offsets, and the reap timeline, preserving the
existing PID/birth/order assertions and deadlines.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
