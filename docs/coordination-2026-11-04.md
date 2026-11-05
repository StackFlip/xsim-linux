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
Superseded later the same day: the user's quota-reset continue request and the
explicit Flash trial below took over the preserved R9 correction; the
normal-rate correction itself stands unchanged.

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

## R9 supervision correction completed on the requested GLM-5.3-Flash trial, 2026-11-04

The full `zai-coding-plan/glm-5.3` run of the R9 supervision correction was
confirmed interrupted (activeRunId null, no tracked edits from that resumed
run); its preserved capacity partial
(`run_semaphore_wait_result_v90.py.incomplete`, SHA-256 279d4cd5…b250c6, untested
preparation, `Co-Authored-By: Z.ai GLM-5.3 <noreply@z.ai>`) is now finished into
the current runner at the user's explicit request to trial
`zai-coding-plan/glm-5.3-flash`. The completion keeps the later test-only
fixture-census isolation and corrects the three review defects: (1) the launch
goes through one container-side parent whose waitpid receipt is the only
authority naming a server signal — an actual SIGABRT decodes to -6 while an
ordinary exit(134) stays exit 134, and the docker transport code is recorded
separately via decode_transport_code and never names a signal; (2) a launch
that never reports readiness is refused before the probe; (3) cleanup opens the
pidfd first (os.pidfd_open), rechecks the recorded /proc birth inside that
pinned window and signals only that descriptor (signal.pidfd_send_signal, the
API tools/run_display_owned_server.py uses; os.pidfd_send_signal does not
exist), truthfully refusing an unsupported pidfd API, an unreadable identity, a
reused PID or an already-exited instance instead of signaling a number. Both
console streams, launch identity/status and owned cleanup receipts are
preserved on every refusal path.

Focused offline tests run the identical SERVER_PARENT and SERVER_STOP scripts
on the host against authored processes: parent receipt SIGABRT (-6, raw status
0x80|6) versus ordinary exit134, no probe after missing readiness, stale birth
refusal with a live canary untouched, post-pin death reaching no successor,
the identity-mismatch stop going through the verified pidfd helper (via='pidfd'),
and the existing SIGRTMIN+1/trap/fault synthetic coverage. 14 tests pass,
exit 0, elapsed 9.8 s. No container operation, rebuild, install, original
capture, prefix or behavioral patch change occurred; the full unittest discover
suite was not rerun in this child (focused only per brief; no other test file
imports the runner). The Codex bootstrap child's in-progress edit to
tools/measure_bootstrap_installd_seeding.py sits unstaged in the same tree and
was left untouched, as were the five bootstrap witness files.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/resume-capture-flash-r1/`.
The coordinator stages and commits; attribution spans Z.ai GLM-5.3 (preserved
partial) and Z.ai glm-5.3-flash (completion). Parent quota after coordinator
review was 32/2000 five-hour and 6059/10000 weekly; the parent measures again
after completion. The off-peak-only hold is superseded as recorded in
[glm-quota.md](glm-quota.md).

### Coordinator review of the Flash preparation, 2026-11-04

This result is checkpointed as incomplete preparation. The fourteen passing
tests cover a not-ready child that exits on its own; they do not cover a live
child that remains not ready. In that path no launch identity is available
before readiness, and terminating the Docker client does not establish owned
server cleanup. A missing parent wait receipt also must remain unknown when
the server's actual lifetime is unavailable. Duplicate attempt refusal must
precede resetting its startup/status artifacts. These cases need targeted
offline controls before the auxiliary measurement.

The child reports that the first failed test streams were overwritten. That
historical evidence gap remains explicit; the final stable streams survive.
The implementation interval increases both quota counters by112 credits,
from32 to144 in the five-hour counter. This is one scoped coding attempt,
not a matched-model price comparison. Exact quota receipts are under
`.cache/evidence/glm53-flash-usage-trial-20261104-r1/`.

### Refusal contracts completed on GLM-5.3-Flash, 2026-11-04

The three review objections above are now corrected and host-tested in the
same two owned files. (1) `SERVER_PARENT` publishes its owned child's
PID/birth before its waitpid loop (`cfg['publish']`,
`publish_file`/`launch_config` parameters); a fixture that stays alive
without readiness is refused before the probe, stopped through the verified
pidfd helper (`via='pidfd'`, recorded birth rechecked), reaped by its parent
whose receipt decodes SIGTERM as -15, with a no-leftover census; a client
killed after publication leaves the orphan to be stopped by the helper —
killing only the launch client is never counted as cleanup. (2) A missing
waitpid receipt is now an unknown ending: `decode_wait_code(None)` is
`kind='unknown'` (never `alive`), `launch-wait.json` always carries the
decoded wait with receipt and transport separate, tested with a failed
parent (exit 7, stop refused without a recorded birth) and a dead parent
(clean transport 0 recorded, ending still unknown). (3) The occupied-attempt
refusal now precedes the marker/status/publish unlinks and the launch-config
rewrite; the regression proves the prior marker, receipt and config bytes
identical and no new files. All prior controls are preserved: SIGABRT -6
(raw 0x80|6) vs exit134, transport ambiguity, stale-birth canary, post-pin
death, identity-mismatch pidfd stop, pre-existing-server refusal, and the
SIGRTMIN+1/trap/fault synthetic round.

Focused runs on final source:
`python3 -m unittest tests.test_semaphore_wait_result_v90 -v` — 16 tests OK,
exit 0 (green-r5 12.4 s, repeat green-r6 16.4 s). Every attempted run has a
unique retained receipt including two honest failures kept as evidence
(green-r2 census self-match, green-r4 receipt-shell text matching the
census; the census was tightened to `python3 -c` rows). Post-run host
censuses are empty for this task's fixtures; the broad census rows naming
`darlingserver` belong to other owners and were not touched. Final pins:
runner `c8e783d6…631914`, tests `22efdcd4…076c0`. Full receipt set and
limits: `.cache/evidence/native-semaphore-wait-result-20261103-r9/resume-capture-flash-refusals-r1/preparation.md`.
The historical overwritten first streams of the earlier Flash child remain
an explicit gap. No container operation, rebuild, install, original capture,
prefix or behavioral patch change; the unstaged Codex bootstrap edits were
left untouched; nothing staged. The coordinator stages and commits with
`Co-Authored-By: Z.ai glm-5.3-flash <noreply@z.ai>`. The refusal contracts
are host-proven only; live coverage still waits on the auxiliary owner's own
container and the coordinator's go for the single `supervised-control`
round.

### Supervised cleanup escalation after the independent counterexample, 2026-11-04

At `aad0d7d`, an authored child that ignored SIGTERM survived the controller's
cleanup: the controller terminated the waiting parent after fifteen seconds.
The independent review retained the matching birth, successful signal delivery,
surviving adopted child and subsequent harness cleanup in
`.cache/evidence/host-supervision-refusal-review-20261104-r1/control-r2/counterexample-result.json`.
This supersedes the preceding broad host cleanup claim for that case; the
unknown-ending and occupied-attempt contracts had no substantiated blocker.

The coordinator's narrow correction waits for exit readiness on the verified
pidfd, sends SIGKILL through the same descriptor after fifteen seconds if
needed, and waits up to ten further seconds. Signal delivery alone no longer
reports successful cleanup. The controller retains a still-waiting parent and
records incomplete ownership instead of terminating the reaper. A new authored
SIGTERM-ignoring regression requires both signals, observed exit and the
parent's SIGKILL waitpid receipt, with no surviving fixture; the existing
SIGTERM control remains. The staged hook qualifies seventeen focused tests.
Its command, streams and exit receipt are retained under
`.cache/evidence/native-semaphore-wait-result-20261103-r9/pidfd-escalation-fix-20261104-r1/`.
This is host supervision preparation; no auxiliary measurement or original
Apple-process advance is established by it.

## R9 supervised s2c-race control measured on GLM-5.3-Flash, 2026-11-04

At `d875d79` the prepared single supervised control ran on `xsim-native-aux`
(reused owned `nswr90p` and the v90 overlay, diagnostic server
`0585cf9f…17dfe0fc`). The pinned server **survived the entire control**:
launched PID 214/birth 105804 verified against the pinned `/proc` exe hash, it
kept replying to ordinary calls through the probe's whole 240 s window
(dserver.log tail ends with call #38 reply 0 and call #62
semaphore_timedwait received), and it ended only by the controller's owned
pidfd stop — SIGTERM, exit observed, parent waitpid receipt decoded -15 with
docker transport 0. The probe reported internal `-111` on mach_msg_overwrite,
dserver_rpc_interrupt_enter and semaphore_timedwait, then hung until timeout
killed it (exit 124). No panic text on either console sink and zero marker
lines in the retained 256 KiB dserver.log tail. That tail covers only the final
seconds, not the whole control; it does not establish converter branch coverage.
The launched PID has no observed spontaneous ending or ordinary exit134. The
historical recapture server death is neither reproduced nor explained, and its
unknown cause stands. The probe reports interrupt-enter -111 while the launched
server remains alive and other clients still receive replies. This does not
establish every worker's health or the failing request's result. An r1 attempt
was consumed and fully preserved by a real environment
refusal (the aux container has no python3; the runner's container-side launch
parent/identity/stop helpers need it — OCI exec 127 before any server
existed), repaired by the established temporary `/usr/local/bin/python3`
symlink (content-identical replica of the frozen 3.12.3 copy, e50d468e…),
removed with absence verified after the round. Focused runner tests re-run
17 OK on the exact bytes before launch; closing census has no live server
(three explicit init-parented zombies). Quota receipts: five-hour 16/2000
before, 88/2000 after; weekly 6294/10000 before, 6366/10000 after. Evidence
and every command/stream/exit: `.cache/evidence/native-semaphore-wait-result-20261103-r9/supervised-live-flash-r1/report.md`
(attempt outputs under `../diagnostic-supervised-diagnostic-s2c-race-supervised-flash-r{1,2}/`).
Worker: Z.ai glm-5.3-flash; `Co-Authored-By: Z.ai glm-5.3-flash <noreply@z.ai>`.

Coordinator review: the prescribed command ran
`probe-s2c/s2c_target_death_probe_sim`; the historical race used
`probe-s2c-race/semaphore_s2c_death_race_probe_sim`. The coordinator selected
the different probe, so this control is not a same-reproducer replay. Matching
numeric arguments alone do not establish matching workload semantics. The
historical death and the original display blocker remain unchanged; this is a
component result, not a new original-process round. The closing census also
retains a defunct darlingserver worker whose lifetime is not joined to the
launched PID's wait receipt. Next: statically compare the exact two probes and
trace the retained -111 diagnostic to its producer before choosing one corrected
live reproducer. Review:
`.cache/evidence/native-semaphore-wait-result-20261103-r9/supervised-live-flash-r1/coordinator-review.md`.

## Coordinator filter stop and handoff, 2026-11-04 22:00 EET

The Codex coordinator thread
`mcp:launch:66560b91aa709ceac15a638f1a1e0d9649482a7896436a55300ffc3b6534432c`
(OpenAI gpt-6.1-sol) stopped after three consecutive coordinator turns
(runs 30-32, 21:58-22:00 EET) drew "This content was flagged for possible
cybersecurity risk". Each turn was reading finished child results: Flash's
race-reproducer/-111 comparison, full unit discovery on the fixed checkpoint,
and the static GETGROUPS server-identity bridge. Those three child results are
finished but unreviewed and uncommitted by the coordinator; read them from
their delegate threads. The working tree was clean at the stop; last commit
`6feeb20`.

Next unblocked work, in order:
1. Bootstrap live: run the qualified natural GETGROUPS capture (`6feeb20`,
   `tools/measure_bootstrap_group_reply.py`) on original lsd to separate a
   server operation error from client reply rejection.
2. Kernel semaphore race/panic reproducer: per CLAUDE.md the filtered brief
   goes to GLM (Z.ai), not Claude; check `tools/glm_usage.py` first.

Replacement coordinator: Codex gpt-6.1-sol, serviceTier priority at the
user's request (2026-11-04), children also serviceTier priority.

## Kernel static result preserved with attribution limits, 2026-11-04

The supervised semaphore control did not replay the historical server death,
and its retained -111 output still cannot identify the emitting process or
the precise guest-client failure path. This integrates finished evidence at
base `223fda0`; it supplies no new original-process result.

Provenance: Z.ai `zai-coding-plan/glm-5.3-flash`, finished child final155,
`.cache/evidence/native-semaphore-wait-result-20261103-r9/reproducer-static-flash-r1/report.md`;
independent preservation review by OpenAI gpt-6.1-sol:
`.cache/evidence/coordinator-preserved-results-review-20261104-r1/report.md`.
The review rehashed both source/build manifests and probe binaries, and checked
the retained command/stream and server wait receipts. The supervised probe
`s2c_target_death_probe_sim` has `main(void)` and ignores 32/250/16; its source
uses one 4 KiB live allocation, then SIGSTOP/waitpid before a fixed one-second
killer. The historical `semaphore_s2c_death_race_probe_sim` parses those values
as rounds, delay step and allocation MiB, with no preceding SIGSTOP. Retained
supervised output reaches the live allocation print but contains no stop-result
print; this does not independently locate its blocked call. Historical receipts
show the race banner, first killer and server-alive false; the exact ending
remains unknown. The supervised launched PID's separate final wait receipt
records controller SIGTERM, not a spontaneous server death.

In the inspected candidate guest source, 111 is Linux ECONNREFUSED and RPC
hooks return raw sendmsg/recvmsg errors. This supports a transport-error
interpretation, conditional on the missing source/build join for the running
guest `libsystem_kernel.dylib` (`9a1c5116…9595c5a`). Neither that source vintage
nor the generated client has been authenticated as that image's exact build.
The precise producer, syscall, endpoint and failing request therefore remain
unproved. Diagnostic text on both console sinks does not prove two distinct
guest emitters or identify any PID. Missing markers in the final 256 KiB of a
22,535,129-byte log do not establish whole-window branch coverage or exclude a
server-side cause. The child report's stronger exclusions and vintage/emitter
attributions are retained as hypotheses, not adopted conclusions.

Next: recover the exact guest-client source/build receipt before selecting the
corrected historical-race measurement. The proposed runner-choice addition and
full-window log retention remain unapplied preparation; the filtered kernel
technical implementation stays routed to GLM, never Codex or the held Claude
technical lane. Existing technical stops, owner Status blocks, gates and metrics
remain unchanged. Attribution for this result:
`Co-Authored-By: Z.ai glm-5.3-flash <noreply@z.ai>` and
`Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>`.

## Codex dispatch tier correction, 2026-11-04

The user corrected the replacement coordinator's tier choice in this session:
future Codex children use `serviceTier: ultrafast`, superseding this session's
earlier `priority` request. Static work keeps `reasoningEffort: xhigh`; live
work keeps `reasoningEffort: high`. The user reported manually editing the two
already dispatched children. The coordinator does not replace those tasks.
Claude's existing routing restrictions and `fastMode: false` stay in force.

The user also selected `zai-coding-plan/glm-5.3-flash` for GLM work in this
session. The coordinator requested cancellation of the newly dispatched full
GLM-5.3 provenance task and assigned its replacement to Flash. Future GLM
dispatches retain this model choice; the provider-routing stops still apply.

## Bootstrap static dispatch bridge preserved, 2026-11-04

Original lsd's GETGROUPS repair remains unassigned: the server dispatch chain
is statically located, but no retained observation joins this original client's
actual send to the received datagram and specific server Call. Matching request
keys cannot supply that missing causal transfer.

Provenance: OpenAI gpt-6.1-sol, finished child final148,
`.cache/evidence/bootstrap-group-dispatch-join-static-20261104-r1/{report.md,findings.json,followup-brief.md,input-verification.json}`;
independent OpenAI gpt-6.1-sol preservation review at base `223fda0`:
`.cache/evidence/coordinator-preserved-results-review-20261104-r1/report.md`.
The review rehashed 12 sender/received-provider inputs, 98 retained output pins
and 57 archived source members against their pins and build provenance. Sender
manifest `2a5d782f…6881e3`, received manifest `270792d1…bf2b3e`, and server
`99d0e2e4…fa46d7` match; this is no fresh rebuild or all-747-payload validation.

Verified source and retained disassembly distinguish the task target from the
calling thread: MIG converts a TASK CONTROL destination, while the handler
obtains its thread through current_thread (`mach_eventlink.defs:122-130`,
`mach_types.defs:124-130`, archived `thread-credentials.c:324-327`). The ordinary
Call admission checks the kernel-supplied process PID but does not explicitly
check Thread::process against that Process; the future observer must verify
that relation and both lifetimes. IDs, cached reply ports, audit generations,
worker TIDs and recurring pointers do not uniquely identify this invocation.
The original transport's actual binding and the complete Call/request/reply
lifetime chain remain observational requirements, not captured facts.

Under the task lock, archived `thread-credentials.c:219` returns operation -45
for unresolved process credentials before selecting any credential; `:228-230`
also returns -45 after selection when copied ngroups is zero. Thus even a future
valid client -45 selects neither path, proves no UNKNOWN group_origin and
establishes no publication loss. Selected bytes, flags and group_origin must be
observed before classifying the state; state alone would not prove its history.
The read-only XNU reference `bsd/kern/kern_prot.c:419-448` supplies selected-cred
getgroups count/capacity/list semantics, not this invocation's identity or groups.

Next: prepare proof of the proposed datagram-lifetime witness on pinned host
kernel/BTF and authored fixtures, or record the exact unavailable prerequisite.
Its kernel hooks, availability and offline qualification are still unproved;
the saved follow-up brief is preparation only. It does not extend or delay the
separate qualified client-only capture. This integration ran no tests or live
analysis; canonical suite validation belongs to the other child. Existing
provider stops, owner Status blocks, PORTING gates and metrics remain unchanged;
this distinct bootstrap preparation stays on the eligible Codex lane and does
not reopen the filtered kernel brief. Attribution for this result:
`Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>`.

## Measured guest-client bytes located, 2026-11-04

The guest client used by the supervised semaphore control matches retained
immutable images; its compile-time source revision remains unjoined. Flash
rehashed `9a1c5116…9595c5a` in both v88 snapshots and the received bootstrap
provider. The installation receipt maps it to the path hashed by the live run.
Retained v87/v88 build receipts connect `c0639e7f…` through `46f61604…` to
those bytes by authored client bind additions. These are static image and
receipt results, not a new original-process observation.

The retained image contains all three observed error formats and the matching
print-and-abort branches. The semaphore wrapper maps -4 to 14 and prints then
aborts on other negative returns. The interrupt wrapper passes its explicit
helper's result through, apart from its negative-fd guard returning -32. The
saved explicit-helper excerpt lists calls and the common return but omits the
complete branch and assignment flow. It does not yet prove which syscall or
reply field supplies -111. No emitting process, endpoint, request or historical
server ending is identified by this static result.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/client-build-provenance-flash-20261104-r1/report.md`,
`static-pins.txt`, `authenticated-image.sha256` and the disassembly excerpts.
The report's stronger transport and source-vintage exclusions await complete
return-path evidence. The next narrow preparation retains and checks that
function's full control flow and command receipts from the pinned image;
another source-provenance search is deferred. Canonical validation and the
prepared bootstrap capture remain the active original-process path.

Contributors: `Co-Authored-By: Z.ai glm-5.3-flash <noreply@z.ai>` and
`Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>`.

## Interrupt error can come from transport or reply, 2026-11-04

The exact measured client can return -111 from either transport or the
interrupt-enter reply field. Complete retained disassembly of image
`9a1c5116…9595c5a` shows raw negative send/receive returns reaching the result
slot, and a second route copying the accepted eight-byte reply's second word
without a sign or range check at `0x700aa`–`0x700b9`. A matching reply carrying
-111 is therefore indistinguishable at this caller from a transport error.
This supersedes the earlier transport-only inference; it does not establish
that the measured server sent such a reply.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/client-return-path-flash-20261104-r1/report.md`;
complete functions, all six result assignments and command receipts are retained
beside it. This proves only the interrupt-enter path. Neither other printed
operations nor an emitting lifetime, endpoint or historical server ending is
assigned. The report's auxiliary syscall-name glossary is not needed for this
result and is not adopted. Next prepare the exact historical workload and retain
the entire measured server-log interval; add a client reply observation only
if the resulting live ambiguity requires it. No original Blocker or gate changes.

Contributors: `Co-Authored-By: Z.ai glm-5.3-flash <noreply@z.ai>` and
`Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>`.

## Canonical host discovery passes, 2026-11-04

Canonical `python3 -m unittest discover -s tests` passes 2,464 tests with zero
failures/errors and 41 skips in 2,302.625 seconds. All 58 focused tests and 30
affected imports also pass. The isolated checkout's missing retained inputs,
ext4 scratch and Git-nested patch context explain its separate failures; those
unchanged affected tests pass on canonical DATA btrfs scratch outside Git.

Evidence: `.cache/evidence/canonical-discovery-20261104-r1/report.md` and its
invocation, source-audit and comparison receipts. During the run HEAD moved from
`223fda0` to `7dd1cef` through coordination-documentation changes only. Production
and test hashes remained stable across 77 samples; an entirely between-sample
change is not excluded. The 41 skipped scopes and all original/GUI acceptance
checks remain unproved. No test or provider was altered. A prerequisite manifest
for isolated checkouts is a proposal, not implemented work. The prepared natural
lsd GETGROUPS capture may now proceed after its fresh host/owner qualification.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Bootstrap root-view refusal before original launch, 2026-11-04

Owner recovery and host/owner qualification each pass 76 tests, but the first
execution refuses while staging the runtime view: default-user access succeeds
and root access to the inherited FUSE mount fails. No original lifecycle or
observer starts. The fixed run1 output is preserved and cannot be reused.
Evidence: `.cache/evidence/bootstrap-group-reply-followup-20261104-r1/continuation-r2/report.md`.

The runtime bind is reversed. Independent owner, Mach and bridge checks pass;
the wrapper still exits 1 because it returns a successful receipt dictionary
through `sys.exit`. The nonzero wrapper results remain recorded as failures.
The accepted owner passes strict settlement with its existing providers and
assets. Next: test root-aware recovery, numeric wrapper success and a fresh
exclusive output selector before another execution. This is environment and
controller preparation; no original Blocker, PORTING gate or metric changes.

### Bootstrap root-readability preparation, 2026-11-04

Recovery now tests the selected bootstrap runtime view as root, repairs it with
the existing private read-only mount when needed, and checks that view after
starting a stopped container. Thirteen offline fake-command tests pass,
including failed repair and unchanged other-owner behavior; shell syntax also
passes. Evidence: `.cache/evidence/bootstrap-root-recovery-prep-20261104-r1/report.md`.
No live repair or original-process advance is established by these tests. The
fresh-output controller preparation remains separate before the next capture.

## Run2 reaches candidate-marker authentication, 2026-11-05

Root runtime staging and both 82-test qualifications pass, but run2 stops at
candidate-marker authentication before candidate startup or any original lsd
launch. The failing boundary did not record the marker value or matching
historical lifetime, so neither is reconstructed. Observer shutdown, runtime
reversal, later strict restoration and independent owner/Mach/bridge checks pass.
Run1 remains unchanged and run2 is preserved as occupied evidence.

Evidence: `.cache/evidence/bootstrap-group-reply-followup-20261104-r1/continuation-r3/report.md`.
Next correct the selected controller's marker preflight: preserve its raw value
and census; an absent PID can use the existing stale-marker archive path, while
a present PID still requires its exact authenticated zombie lifetime. No
original Blocker or acceptance gate changes from this prelaunch refusal.

## Historical-control preparation needs log-contract corrections, 2026-11-05

Flash prepared the historical probe choice and streamed log interval with 29
passing host tests in its isolated worktree. The code remains unmerged: review
found a path-stat/open identity gap, initial unreadability mislabeled as absence,
and an unbounded unfinished-line buffer. Snapshot completeness also needs an
explicit limit on unobserved truncate-and-regrow history.

Evidence and preserved patch:
`.cache/evidence/native-semaphore-wait-result-20261103-r9/historical-control-prep-flash-20261104-r1/report.md`;
correction requirements are in `coordinator-review.md` beside it. The same
GLM-5.3-Flash lane will correct and test this preparation before integration.
No live kernel replay or original Blocker change follows the passing tests.

### Historical-control snapshot corrections prepared, 2026-11-05

The corrected Flash preparation selects the real historical race workload and
streams the measured log range with descriptor device/inode checks, path
rechecks, explicit initial-read errors and bounded marker scanning. Thirty-five
host tests pass in the isolated worktree. Integration additionally preserves a
replacement file from offset zero and marks post-copy path disappearance
incomplete; the integrated staged qualifier covers those boundaries.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/historical-control-correction-flash-20261105-r1/report.md`;
integration checks and commit output are retained beneath that evidence root.
Complete means the recorded file range was copied, not proof of append-only
history. Later appends remain outside the explicit snapshot boundary. No live
kernel control or original-process advance is established by this preparation.

## Historical race runs without the server panic, 2026-11-05

The actual historical workload runs, but the pinned diagnostic server does not
reproduce the spontaneous ending. The probe exits1 in45.806 seconds after -111
diagnostics; server PID156/birth419085 survives until the controller's verified
SIGTERM, with a complete parent wait. The checked58,839,724-byte log interval
has no selected panic marker. It is a bounded byte-range capture, not proof of
append-only history or every worker's health. Defunct worker192 remains unjoined.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/historical-control-live-flash-20261105-r1/report.md`
and its `coordinator-review.md`, which preserves the final wait distinction and
corrects the post-copy growth to1,980,419bytes. All36 focused tests pass before
the run. No source/provider change or original-process gate follows; the original
display panic remains unexplained. Next inspect this retained interval for a
matched request/reply before assigning the probe error, without another replay.

## Retained probe error remains unjoined, 2026-11-05

Static inspection finds no authenticated client invocation/reply pair for the
first printed semaphore-timedwait -111. The retained log has a killer-thread
timedwait result49 and a signal result15; neither is the printed error without
a client join. Shared stdout does not identify each printing PID/TID.

Evidence: `.cache/evidence/native-semaphore-wait-result-20261103-r9/historical-control-rpc-join-flash-20261105-r1/report.md`
and its `coordinator-review.md`. The proposed silent negative reply is a
hypothesis: no such frame was captured, and missing diagnostics cannot prove
it while print delivery and log-history coverage remain unproved. No sender,
backend repair or new original-process result is assigned. Further synthetic
replays on this unchanged symptom are deferred; run5 remains the original lsd
capture in progress.
