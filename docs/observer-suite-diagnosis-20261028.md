# Suite failure diagnosis, 2026-10-28

The original report and all diagnostic receipts are retained under
`.cache/evidence/coordinator-suite-failures-20261028-r1/`. This committed copy
preserves the findings while the live capture children finish. Fixture repairs
and complete-suite validation remain pending.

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
