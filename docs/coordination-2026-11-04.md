# Coordination, 2026-11-04

Continues [the November 3 chain](coordination-2026-11-03.md); prior final
checkpoint is 8c60c2c ("Checkpoint semaphore wait-result gate as incomplete
after GLM capacity stop").

## Kernel R9 supervised-capture preparation (GLM-5.3, unchanged brief)

GLM-5.3 (`zai-coding-plan/glm-5.3`) delivered the preparation half of the
continuation decision: the smallest tested extension to
`tools/run_semaphore_wait_result_v90.py` that owns the diagnostic server
launch itself. A new `supervised-control` action refuses any ambiguous
pre-existing live `darlingserver`, launches the pinned diagnostic binary
(`0585cf9f…17dfe0fc`) as one owned process with stdout and stderr captured
separately plus its wait/exit status, records the launched PID/start/exe
identity from `/proc`, reuses the fd-4 readiness byte, and then runs the
unchanged s2c-race control once. The final verdict keeps the probe's own exit
and any `-111` it reports distinct from the server's actual exit signal, and
reports console panic text beside the dserver XSIM markers. Offline tests
(`tests/test_semaphore_wait_result_v90.py`, 9 tests OK) drive a synthetic host
process through the rule-10 signal shape (SIGRTMIN+1, breakpoint trap, then a
probe-armed fault) with both streams checked, plus census and identity
refusals. No live run, rebuild, install or prefix change was made in this
child; `xsim-native-aux` was observed stopped and is started by its owner for
the live step. Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/resume-capture-prep/preparation.md`
(includes the exact next live command and decision table).

The limitation is preserved unchanged: the earlier recapture server death
remains unknown because the dying PID's executable and wait status were not
joined, and absence of retained text alone does not prove a different failure.
Next: coordinator checkpoints this preparation, then one live
`supervised-control` replay (`probe-s2c`, args 32 250 16) on the owned
auxiliary prefix joins them for the first time.

### Coordinator review before live use, 2026-11-04

The preparation is checkpointed as incomplete. The new runner records the
`docker exec` return code; its conversion of 128+signal to a named server
signal is ambiguous without the server parent's actual wait status. The
readiness result also needs an enforced refusal, and cleanup must recheck the
recorded process birth before signaling. These gaps must be corrected and
tested before this runner starts the next live measurement. No semaphore
correction or original-process advance is accepted by this checkpoint.

### Independent static preparation, 2026-11-04

Codex gpt-6.1-sol verified all 747 frozen v89 payloads and prepared the exact
original lsd access, groups and persistence capture sites. Its five-file
observer implementation proceeds offline while the kernel live lane remains
reserved. Evidence:
`.cache/evidence/bootstrap-v89-receiving-plan-20261104-r1/report.md`.

Codex gpt-6.1-sol found 17,305 whole-QuartzCore validations in display R7's
observer records. The measured 0.526667 updates per second cannot establish
Apple's timer cadence. Its decompiled timer and dirty-region chain informs
the next render replay; no display-provider repair follows from this rate.
Evidence: `.cache/evidence/display-update-rate-static-20261104-r1/report.md`.
