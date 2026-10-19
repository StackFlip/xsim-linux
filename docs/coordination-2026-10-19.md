# Coordination 2026-10-19

## Current instruction and model rotation

The user asked chief-of-staff to continue the real Linux iOS Simulator GUI
goal, starting this session with Opus 5.5 subagents, then rotating to Codex
and alternating thereafter. GLM has no credit and must not be selected.
The current order is Anthropic `claude-opus-5-5`, then OpenAI `gpt-6.1-sol`.
This supersedes the model policy in `coordination-2026-10-17.md` and the GLM
fallback in `CLAUDE.md` for this session.

The user also said to commit and stop on a filter rejection and try Claude.
A rejected investigation is not retried through model rotation, a downgrade,
rephrasing or another provider. Later rounds must respect the recorded stop
and may consider independent work. Rotation alone does not establish that a
task is independent.

## Round 1 stopped after read-only discovery

The coordinator reports that Anthropic `claude-opus-5-5` performed read-only
discovery, then hit its provider safety filter. It made no file changes,
commits, tests, builds, probes or original replays. The coordinator declined
an automatic model downgrade and ended the attempt. The task's terminal
state is interrupted. There is no accepted new runtime evidence.

T3 task ID:
`node:delegated-task:command%3Amcp%3A4b069f15-413e-4089-ba38-ee0f95c0a23a%3Adelegate-task%3Aios-linux-opus55-round1-20261019`

## Round 2 checkpoint on Codex

OpenAI `gpt-6.1-sol` verified a clean `main` at
`6b73422cff5051035aac128543463114db49d963`, read project policy, progress notes,
the display handoff and accepted checkpoint evidence, and inspected the Qt
viewer source. This round changes only this coordination note and its pointer
in `PORTING.md`. It does not resume the rejected runtime investigation or read
the later unaccepted producer capture contents.

Accepted original SpringBoard behavior remains the nonnull RBSProcessHandle
from `currentProcess` whose `pid` getter returns -1 during FrontBoard
process-source registration. Commit `64a914d` contains that accepted result.
The handle producer and responsible backend remain unknown.

The preceding stopped capture's exact cleanup evidence remains
`.cache/evidence/bootstrap-current-process-v53-resume-r2/filter-stop/summary.json`.
Its final clear inventories and preserved baseline are historical evidence,
not fresh process measurements from this session. No container, prefix,
provider or Apple file changes in this round. No gate or metric advances.
All four Simulator acceptance checks remain false.

No tests, builds, probes, observers, original replays, freezes or installations
run in this round. Verification is limited to repository status, source and
document inspection, and `git diff --check`. Commit hooks are disabled for
this documentation checkpoint to preserve the no-post-stop-test rule.

## Independent GUI follow-up

Read-only source inspection identifies a bounded Qt task unrelated to the
handle producer. `native/display/viewer.cpp:232` caches a received frame and
sets its title to either the diagnostic title or `iOS runtime display`.
The producer disconnect handler at `native/display/viewer.cpp:272` resets
the connection flag but leaves the frame and title unchanged after a complete
frame. A disconnected producer can therefore leave a previous frame visible
without a visible connection-state indication. This is a source observation,
not a reproduced runtime defect or an explanation of the absent SpringBoard
frame.

A future independent task can make the viewer show waiting, connected and
disconnected states, label a retained frame as stale on disconnect, and clear
that state when a new complete frame arrives. Keep existing frame provenance,
diagnostic labeling, protocol and input semantics intact. Verify using only
Linux Qt and a synthetic socket producer with explicitly diagnostic frames,
including disconnect and reconnect. Do not start Darling, access a live
prefix, replay an Apple process or change a provider for that task. Such
component checks cannot establish any Simulator acceptance check.

No GUI code changes in this round. Current stop rules forbid the build and
verification needed for that change. Before a future dispatch, the coordinator
must resolve that restriction for the independent host-only task without
reopening the rejected runtime investigation. Do not repeatedly dispatch the
stopped investigation or create empty checkpoint commits.

Worker: OpenAI `gpt-6.1-sol`. Round 1 identity and outcome were supplied by
the coordinator from the T3 task result. The checkpoint includes no Opus code.
