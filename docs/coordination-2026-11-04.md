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

## Kernel correction capacity stop, 2026-11-04 10:04 EET

GLM-5.3 stopped before completing or testing its correction. The provider
returned: "Usage limit reached for 5 hour. Your limit will reset at
2026-11-04 20:04:38". The quota API reports 2006/2000 five-hour credits and
6026/10000 weekly credits, with reset at 14:04 EET (20:04 UTC+8). This is a
capacity stop; the original Codex rejection and technical Claude routing
hold remain in force.

The child left only a partial runner edit. Its exact bytes are preserved
read-only under
`/mnt/DATA/xsim-linux-cache/native-semaphore-wait-result-v90/capacity-preservation-20261104-r1/`,
SHA-256 `279d4cd523d21aef309b7b3cd9b1a0ea6429d16618a189188c1e631550b250c6`.
The partial adds a wait-status parent and helper functions but leaves the
controller and tests unfinished. It was not compiled, qualified or run.
The coordinator restored that known-owned runner to checkpoint 1aab6f6's
bytes so partial imports cannot contaminate bootstrap's validation.
The runner remains unaccepted for live use because its recorded review
objections have not been resolved. No original run or gate change occurred.
Exact brief, diff, quota streams and preservation receipt:
`.cache/evidence/native-semaphore-wait-result-20261103-r9/capacity-stop-20261104-r1/`.

Bootstrap preparation landed in 9f115f4, with 43 focused tests and 19 staged
checks passing. Its Codex gpt-6.1-sol high/priority receiving dispatch owns
the sole live lane, beginning with runtime preflight and full discovery.
The coordinator sent it the partial-import provenance and restoration
receipt. Next kernel work after GLM reset remains completing and qualifying
the three supervisor corrections, then one measured auxiliary replay.

## Offline supervised-fixture census isolation, 2026-11-04

Offline discovery now passes with the synthetic supervisor's real process
census limited to its unique fixture executable path in both launch paths.
The regression excludes an unrelated synthetic server visible in the enclosing
host census and still refuses a pre-existing server inside the measured census.
Existing assertions, deadlines and the injected ambiguity-refusal test are
unchanged; the production census and runner are unchanged.

`python3 -m unittest discover -s tests -p test_semaphore_wait_result_v90.py -v`
passes all 10 tests, exit 0, command elapsed 5.181811 seconds.
`python3 -m unittest discover -s tests` passes 2,354 tests with 40 skips,
zero failures/errors, exit 0, command elapsed 2,287.258505 seconds. The initial
discovery recorder exited 143 without a final verdict; its partial streams and
unknown child wait status are preserved separately from the completed repeat.
Exact commands, streams, timings, red/green regression evidence and source pins:
`.cache/evidence/supervised-fixture-census-isolation-20261104-r1/report.md`.

Original lsd still has zero capture attempts for v89 receiving. No original
launch or container operation occurred in this host-test task. The saved kernel
technical brief and the production runner's deferred review corrections were
not resumed. The coordinator stages and commits these two owned files.

### Later GLM budget correction, 2026-11-04

The user's normal-rate usage correction and the resulting dispatch policy
are recorded in [glm-quota.md](glm-quota.md), commit d90a439. That policy
supersedes the earlier reset-only kernel continuation above: GLM stays idle
until off-peak eligibility and its timezone are verified separately. Eligible
Codex work continues. The saved technical brief's provider constraints remain.

## Original lsd store access reaches unavailable group state, 2026-11-04

Bootstrap's original lsd now executes access_extended on both initial and
matched seeded store writes. Syscall284 returns raw0 and per-entry45; its
actual supplementary-group query returns typed-45 at UID/GID1000. Both
replacement and enclosing write return false before rename. Installd replies
nil and seeding completes; no swap, persisted bytes or natural header-getter
return is measured. This advances the original blocker from the empty syscall
slot to the unavailable group state, on the same frozen v89 composition.

Two original captures include one observer-error attempt and one qualified
replay. Final qualification passes78 tests. Complete discovery runs2361 tests
with41 skips and one owned Evidence-path syntax failure; the corrected note
passes all6 progress-note tests. No later full-suite pass is claimed. Runtime
views reverse and strict accepted restoration plus independent closing pass.
Evidence: `.cache/evidence/bootstrap-v89-receiving-20261104-r1/report.md`.

Kernel next determines the minimum truthful permission/credential behavior
required by the actual request before selecting a provider change. The
separate semaphore brief and GLM hold remain intact.
