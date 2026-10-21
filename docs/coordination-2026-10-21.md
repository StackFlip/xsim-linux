# Coordination 2026-10-21

## Instruction and model policy for this session

The user asked chief-of-staff (Anthropic `claude-fable-5-1`) to continue the
real Linux iOS Simulator GUI goal. Owner subagents run on Anthropic
`claude-opus-5-5` (provider `claudeAgent`) until its usage is exhausted, then
on OpenAI `gpt-6.1-sol` (provider `codex`). A task judged hard may run on
Anthropic `claude-fable-5-1`. GLM has no credit and must not be selected.
When a provider's safety filter rejects routine work, the subagent commits
completed work with an honest note and stops; the chief of staff re-dispatches
the unchanged brief on the other provider (Claude and Codex alternate for that
task). This supersedes the policy in `coordination-2026-10-19.md` and the GLM
fallback in `CLAUDE.md` for this session.

## Environment recovery

The host rebooted at 14:31 local. All four owner containers had exited with
status 137 at 00:13-00:42 UTC. The chief of staff ran
`tools/recover_environment.sh` at about 14:40 local: host `runtime26-mount`
created, `xsim-native`, `xsim-native-aux`, `xsim-bootstrap` and `xsim-display`
started, all in-container APFS mounts re-created, exit 0. No darlingserver was
started; each owner starts its own. Owners therefore lost their previous
server identities (bootstrap 87/start 6778591, display 55/starttime 162903).

Root filesystem free space was 5.5 GB at session start; `/mnt/DATA` had 97 GB.

## Round 1 dispatches (all Anthropic `claude-opus-5-5`)

- Bootstrap (`xsim-bootstrap`): adopt the kernel owner's frozen v61 task-name
  policy provider (`.cache/large/native-task-name-policy-v61-provider-r1`,
  SHA `957ec8dd`) over composition `ee66a3dd`, create prefix
  `bootstrap-ui-replay-v61-prefix`, replay the original selected SpringBoard
  lifecycle, and measure whether original runningboardd acquires SpringBoard's
  task-name right and audit token. Evidence target
  `.cache/evidence/bootstrap-task-name-v61-r1/`. This is the critical path.
  T3 task `xsim-20261021-bootstrap-v61-adopt-r1`.
- Kernel auxiliary (`xsim-native-aux`): narrowest truthful backend for
  syscall 440 command 28 (`MEMORYSTATUS_CMD_CONVERT_MEMLIMIT_MB`) per
  `kern_memorystatus.c:8775-8802`, measured against the original runningboardd
  wrapper; freeze as a v62 delta over v61 if qualified. Also correct the stale
  `docs/native-kernel-progress.md` Status block flagged by the blocker ledger.
  T3 task `xsim-20261021-kernel-aux-memorystatus-r1`.
- Display (`xsim-display`): post-reboot readiness rehearsal of the frozen
  renderer, receiver bindings and HID input bridge on
  `display-handoff-prefix-v3`, evidence
  `.cache/evidence/display-post-recovery-readiness-2026-10-21/`. No new design.
  T3 task `xsim-20261021-display-readiness-r1`.

Each owner commits only its own paths on the shared `main` checkout.

## Round 1 kernel auxiliary result (Anthropic `claude-opus-5-5`)

No measured run. The owner read the XNU clone and found that memorystatus
command 28 is compiled only under `CONFIG_JETSAM`
(`bsd/kern/kern_memorystatus.c:9278-9310`), which `config/MASTER.x86_64`
does not enable, so the macOS x86_64 kernel hosting the Intel Simulator never
answers that command with a limit; it returns EPERM without the
`com.apple.private.memorystatus` entitlement or EINVAL. Synthesizing
INT32_MAX would be an invented value under rule 5, so syscall 440 keeps its
truthful unsupported error. Decision recorded at
`.cache/evidence/native-memorystatus-v62-decision-r1/decision.md`, commit
`3f52ede`. The stale `docs/native-kernel-progress.md` Status is corrected in
`edada10`. The chief of staff is having three independent reviewers try to
refute the CONFIG_JETSAM claim before accepting the park; the macOS-truthful
errno variant stays parked until a measured original run shows runningboardd
stopping at or after syscall 440 (rule 9).

## Round 1 display result (Anthropic `claude-opus-5-5`)

The frozen display path repeats unchanged after the reboot on
`display-handoff-prefix-v3`, provider `7540acf7`, new server 164/starttime
128354. Receiver binding (message 4242, payload `0xfeed1234`), the original
Core Animation to Qt distinct-colors verification under Xvfb (final RGBA
`d4ec48e2`, PNG `15ff34df`) and the HID round trip (callback mask 15,
keyboard usage 4, pointer at 0.2/0.75) all match the pre-reboot evidence
value for value; only process, surface and context identities and cold-cache
timings differ. Attempt 1's wrapper lost its inner exit code to a missing
record directory; attempt 2 exited 0 in 98.5 seconds. No code, provider or
prefix changed. Evidence
`.cache/evidence/display-post-recovery-readiness-2026-10-21/summary.json`,
commit `79c60b1`. Component readiness only; all four checks remain false.

## Round 1 bootstrap attempt interrupted; round 2 on Fable

The Opus bootstrap task was interrupted by a harness session restart at about
14:59 local with its observer attached to original runningboardd and nothing
committed. The chief of staff re-dispatched the unchanged brief with a
recovery step on Anthropic `claude-fable-5-1` (judged hard: live partial
replay state must be inspected and cleaned before attempt 2). T3 task
`xsim-20261021-bootstrap-v61-adopt-r2`.

## Verification of the memorystatus park decision

Three independent Anthropic `claude-opus-5-5` reviewers (Claude Code workflow
`wf_2bd3a07e-a76`, lenses: source structure, error-path order for the real
UID 1000 caller, and whether parking is wrong) each tried to refute the
kernel owner's claim and all three failed to, with high confidence. Verified
from the read-only XNU clone: command 28 is handled only at
`bsd/kern/kern_memorystatus.c:9303-9305` inside `#if CONFIG_JETSAM`
(9278-9310); its helper at 8775 also sits inside that guard (8700-8844);
`CONFIG_JETSAM` comes only from the `jetsam` token, present in the arm,
arm64, iPhoneOS, WatchOS and BridgeOS MASTER files and absent from
`config/MASTER.x86_64:64` and `MASTER.arm64.MacOSX:89`; Apple's own test for
the command is disabled on macOS (`tests/vm/memorystatus_convert_limit_bytes.c:15`).
For a UID 1000 caller without `com.apple.private.memorystatus` the x86_64
kernel returns EPERM at 9192-9196; a root or entitled caller falls to
EINVAL at 9404-9406. The original RunningBoard caller
(`-[RBJetsamPropertyManager _taskLimitForProcess:]`, disassembly in
`.cache/evidence/bootstrap-lifecycle-v60-r1/RunningBoard.disassembly.txt:134671-134733`)
tests only result > 0, logs the errno and falls back to `+_taskLimit`, which
reads sysctl `kern.max_task_pmem` once. No capture shows the unsupported
answer stopping or redirecting runningboardd. Decision: parking stands;
syscall 440 keeps its truthful unsupported error. The `kern.max_task_pmem`
sysctl fallback is noted as a possible later boundary, to be built only if a
measured original run stops there.
