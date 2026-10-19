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

## Round 3 Qt stale-frame state on Opus

Anthropic `claude-opus-5-5` implemented the independent GUI follow-up in
`native/display/viewer.cpp`, starting from `226d7f0`. This round did not
resume or reframe the stopped runtime investigation. It started no container,
Darling prefix, Apple process, replay, observer or provider change, and it
installed nothing.

When a producer disconnects after a complete frame, the viewer keeps the last
frame, dims it and draws "Producer disconnected / Last frame is stale" over it.
It also logs `Producer disconnected; marking the last frame stale` to stderr.
A reconnect before a new frame changes the overlay to "Producer reconnected /
Last frame is stale until a new frame arrives" and logs that state. The next
complete frame clears the overlay. A disconnect with an incomplete frame still
exits with status 3. Window titles do not change. `tools/verify_qt_indigo.py`
selects `^IOSurface transport diagnostic$` after its fixture producer closes,
and `tools/verify_ui_bridge_handoff.py` selects `^iOS runtime display$`. The
stale state therefore appears in the painted window and on stderr, not in the
title. Input forwarding and the `--report` and `--save-frame` outputs are
unchanged.

The disconnect handler now runs with `window` as its context object. The first
test run crashed with SIGSEGV (status -11) after `--exit-after-frame`, because
`server` is destroyed after `window` and its socket teardown emitted
`disconnected` into a handler that now reads `window.frame`. Qt drops the
connection when `window` is destroyed.

Validation, host-only:

- `python3 -m unittest discover -s tests -p test_display.py -v` builds
  `native/display` with CMake and Ninja in a temporary directory and runs the
  viewer under offscreen Qt with synthetic packets. Unchanged baseline: 3 tests
  OK. With the change: 3 tests OK in 2.5 s.
- Manual check under `xvfb-run` with `QT_QPA_PLATFORM=xcb`, using a temporary
  build under `/tmp/xsim-stale-check`. A synthetic 16x16 diagnostic producer
  sent a frame, disconnected, reconnected and sent a new frame. Root-window
  screenshots show waiting text, the live frame, the dimmed disconnected
  overlay, the dimmed reconnected overlay and then the new undimmed frame.
  Stderr showed the disconnected, reconnected and final disconnected lines.
- Under the same Xvfb setup,
  `xdotool search --all --onlyvisible --pid <viewer> --name '^IOSurface transport diagnostic$'`
  found the window (exit 0) after the producer disconnected.
- One earlier attempt inherited the desktop's `QT_QPA_PLATFORM=wayland;xcb`.
  The viewer opened briefly on the user's Wayland session and was terminated.
  The script made no other changes to that session.

Not run: the full `tests` suite, `tools/verify_qt_indigo.py`,
`tools/verify_ui_bridge_handoff.py` and any runtime probe. This change affects
the Linux viewer only. It renders no simulator pixels and does not change any
gate, metric or `Blocker:` line. All four Simulator acceptance checks remain
false.

Worker: Anthropic `claude-opus-5-5`.

## Round 4 Codex review of the Qt stale-frame change

OpenAI `gpt-6.1-sol` reviewed `8ce3d47` and found no correctness regression
in the changed code. The window context disconnects the new callback before
server teardown can access the destroyed window. A complete-frame disconnect
marks the retained frame stale; reconnect keeps that state until a complete
new frame clears it. Partial-frame disconnect still exits 3. The overlay
paints over the cached frame without changing its pixels, saved PNG, report,
input handling or automation title. No code or test changes were needed.

`python3 -m unittest discover -s tests -p test_display.py -v` passed all
three existing host-only tests in 2.572 seconds, exit 0. These tests build
the Qt viewer and use synthetic sockets under offscreen Qt. The command and
captured output are preserved in
`.cache/evidence/viewer-stale-frame-codex-review-20261019/review-test.txt`.

Round 3's five original screenshots, montage and synthetic scripts existed
under `/tmp/xsim-stale-check` and are now copied to that evidence directory.
They are synthetic Linux viewer diagnostics, not Simulator screenshots.
`montage.png` shows waiting, live, disconnected, reconnected and new-frame
states. Representative originals are `2-disconnected.png` and
`3-reconnected.png`. Round 4 inspected the montage and preserved these files;
it did not rerun the manual scripts. `README.txt` records that provenance
and `sha256.json` lists the copied files' hashes.

This review started no container, Darling, Apple process, runtime probe or
provider operation. The full suite and both runtime verification scripts
were not run. Commit hooks are disabled for the documentation commit so
they cannot start additional checks. `git diff --check` passed.

The accepted SpringBoard blocker remains the nonnull `currentProcess`
handle whose `pid` is -1; its producer and responsible backend are unknown.
The stopped investigation remains stopped. All four Simulator acceptance
checks remain false. This review identifies no independent viewer task
that materially advances those checks within the current stop boundary.

Worker: OpenAI `gpt-6.1-sol`.

## Round 5 IOSurface metadata component on Opus

Anthropic `claude-opus-5-5` chose a display task separate from both stopped
investigations. It uses only `xsim-display` and its existing
`display-handoff-prefix-v3`. It involves no SpringBoard, RunningBoard handle,
bootstrap container or kernel synchronous-IPC provider. It reads no unaccepted
capture.

Original CA's swapchain surfaces sent IOSurface.Remote value and
bulk-attachment requests that the host answered with unsupported. The
IOSurface host now implements those methods, using the wire contract decoded
from the unchanged runtime client. An original-client contract probe fails
on the accepted server and passes on the new one. The unchanged original CA
transaction probe then gets success on all 18 metadata requests. Its rendered
counter still stays zero and no presentation or Qt frame arrives. This
excludes IOSurface metadata as the cause of the CA render gap. Evidence is
`.cache/large/display-iosurface-values-capture-v1/snapshot.json`
(`f9222831`); details are in [display progress](native-display-progress.md).
All 202 tests pass with one skip. No filter rejection occurred. All four
Simulator acceptance checks remain false.

Worker: Anthropic `claude-opus-5-5`.

## Round 6 Codex shutdown checkpoint

The user interrupted the independent display render-pass task for laptop
shutdown. Round 5's frozen 51-payload capture verifies. A fresh local CA
baseline repeats exit 10 and rendered counter zero. Unfinished probe changes
add display-state/method-ABI reporting and an unexercised explicit original
render entry point. The interrupted attempt has no persisted client result;
no new diagnosis is accepted. No tests, builds or probes followed the stop.

Exact owned display jobs and their managed context were identity-checked and
stopped. No task work remains live; baseline display server 53 and all ten
installed provider hashes survive unchanged. No other container was touched.
Evidence and resume details are in the round 6 section of
[display progress](native-display-progress.md) and
`.cache/evidence/display-ca-render-pass-v1/checkpoint.json`.
No gate, metric or acceptance check advances. Both stopped investigations
remain stopped. Worker OpenAI `gpt-6.1-sol`.
