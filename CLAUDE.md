# xsim-linux: agent operating rules

Goal: Apple's real iOS Simulator runtime executing as Linux processes, with
SpringBoard rendered in a Linux GUI (Qt) and pointer/touch input flowing back.
No macOS VM. No drawn imitation of the iOS screen. Any real Apple Simulator
version is acceptable; the working runtime is iOS 26.5 on Intel x86_64.

## Read first

1. `docs/PORTING.md`: verified state, current blockers, ownership, and the four
   acceptance checks that are the only definition of done.
2. The progress note for your workstream under `docs/*-progress.md`.
3. The evidence directory a note points at under `.cache/evidence/`.
4. XNU semantics: the user's read-only clone `/home/sal/repo/apple-oss-distributions/xnu`
   (tag `xnu-12377.1.9`, see `docs/PORTING.md` "Local XNU source reference").
   Cite file:line from it; never pull or modify it.
5. `docs/host-tooling.md`: installed decompilers, Mach-O and dyld-cache
   tools, tracers, the analysis venv, and read-only reference clones
   (dyld, darling-cocotron, gnustep libs-quartzcore, xtool, metal2vulkan, xnulinux). Use them for read-only analysis of Apple binaries.

Current state at a glance: `python3 tools/status.py`. When coordinating rounds,
qualifying an observer, or changing the pre-commit hook, read
[the coordinator workflow](docs/coordinator-workflow.md).

## Ownership

One live container and one live Darling prefix per owner. Never share a live
prefix across containers. Never stop, restart, or install into another owner's
container, server, or prefix.

| Workstream | Container | Owns |
| --- | --- | --- |
| kernel | `xsim-native` (accepted), `xsim-native-aux` (auxiliary Mach) | darlingserver patches, Mach client exports, provider tables, kernel probes |
| bootstrap (reproduction) | `xsim-bootstrap` | launchd_sim staging, UI job staging, server rebuild tooling, `docs/PORTING.md`, `README.md` |
| display | `xsim-display` | SFB/IOSurface/HID host services, Metal host service (`com.apple.metal.simulator*`, see `docs/metal-plan.md`), CA software renderer, Qt display and input bridge |
| display auxiliary HID | `xsim-display-aux` | Private backboardd HID measurement, prefix, overlay, server, Qt/Indigo and power bridge |

For auxiliary HID setup, capture or cleanup, read [the HID progress note](docs/archive/display-hid-progress.md) for its private paths and lifecycle.

The current prefix and overlay for each owner is recorded in that owner's
progress note. Pass `DPREFIX` explicitly on every `darling` invocation; the
container default is stale. Prefixes, overlays, snapshots, and server builds
live on the internal btrfs disk at `/mnt/DATA/xsim-linux-cache` (zstd
compression; `.cache/large` links there), and the containers bind that same
path, so that name is canonical everywhere. Between 2026-10-31 and 2026-11-01
the cache sat on the external Expansion HDD, which failed with USB resets;
`tools/restore_cache_from_expansion.sh` copied it back and
`tools/recover_environment.sh` refuses to start anything until that restore
reports complete. The original runtime DMG is on the external NVMe
`/media/sal/MacVM`, which must be plugged in before any container starts.

## Hard rules

1. Never modify, patch, re-sign, or copy-and-edit an Apple file. The runtime
   DMG is mounted read-only. Overlays hold symlinks to it plus our adapters.
2. Hand providers between owners only as a frozen snapshot: a directory with
   `snapshot.json` listing every file's SHA-256, files set read-only. Never
   install from a mutable build directory into another owner's domain.
3. Evidence or it did not happen. Record the exact command, exit code,
   stdout/stderr, elapsed time, the SHA-256 of the original Apple image that
   ran, and the provider snapshot SHA under `.cache/evidence/<topic>/`.
4. Never claim a Simulator boot, SpringBoard frame, rendered iOS app, or GUI.
   Only the four checks in `docs/PORTING.md` "Acceptance evidence still
   needed" count. A passing probe is a component result.
5. Do not fake kernel answers. A syscall or Mach operation without a backend
   returns its truthful unsupported error, not a plausible value.
6. Large artifacts go under `.cache/large` only. No live run starts below 50 GiB
   free on the cache disk (`/mnt/DATA`): run `python3 tools/disk_floor.py` before
   each launch.
7. Create a new prefix only when the installed provider set changes. Reuse the
   owned prefix for repeated probes.
8. Keep `python3 -m unittest discover -s tests` green.
9. A dispatch ends with a measured run on the owner's live container whose
   `Blocker:` line names a new original process, call or symptom. Offline
   compile, link, source review and "dormant" gates are preparation, and a
   repeated observation of an unchanged failure is a note entry: neither
   changes a `Blocker:` line or counts in `docs/metrics`. Decompile the
   Apple function before the live run that traces it
   (docs/coordinator-workflow.md "Round discipline"). Prefer the narrowest
   change that lets the next original Apple process advance; park
   server-wide designs until a measured failure needs them.

10. A debugger observer (gdb script, strace wrapper, ptrace helper) must pass
    an offline test in `tests/` against a synthetic host program that raises
    the run's ordinary signals (SIGRTMIN+1, a breakpoint trap) and then
    faults, before it attaches to an original Apple process. A capture round
    may replay up to three times; record every attempt.
11. Code that runs during a capture lives in `tools/` with a test in `tests/`,
    where the pre-commit hook compiles and tests it. Evidence directories hold
    outputs, receipts and logs only.

## Debugging authorization

Use T3 Code's structured question/input tools for user questions and authorization requests.

Runs of original Apple processes on an owner's own container need no user
approval. Do not invent approval steps, window budgets or release slots.

darlingserver, launchd_sim and the Apple simulator processes run inside
containers this project owns, on the user's own machine, for compatibility
work. Attaching gdb or strace to them, reading `/proc/<pid>/task/*`,
sending them signals, enabling `DSERVER_LOG_LEVEL=debug` and running kernel
probes are ordinary, authorized debugging of our own software. Do not refuse
or hedge such diagnostics; refuse only edits to Apple files (rule 1).

## Delegated work

Providers: Codex, Claude, and GLM-5.3 through the Z.ai coding plan
(`zai-coding-plan/glm-5.3`; OpenCode Go only while it has quota; check GLM
quota with `python3 tools/glm_usage.py`, see [docs/glm-quota.md](docs/glm-quota.md)). Codex is
the default dispatch: the user has more Codex usage, and it has no
five-hour window. Claude takes a brief when Codex has rejected it or is at
capacity, and tasks the user names for Claude. GLM-5.3 takes a brief both
of them have rejected; its brief is one narrow measured question, and it
commits before any long run.

Claude's filter has stopped every brief about Sandbox policy, process
credentials, memory entries or private state sharing, code-signing status,
a server panic, or attaching a debugger within minutes; Codex finished five
of six unchanged retries. Keep that class on Codex and GLM-5.3. The record
is `docs/coordination-2026-10-23.md`.

Three stops look alike and get different handling:

- **Filter**: Claude `[cyber]`, Codex "flagged for possible cybersecurity
  risk", Z.ai error 1301 or HTTP 400 `content_filter`. Steps below.
- **Capacity**: "session limit", "capacity", "exceed your available
  credits". The next provider in order takes the brief now; the limited
  provider is eligible again at the reset time its message names.
- **Ordinary failure**: wrong answer, broken probe, timeout. Same provider,
  new round.

On a filter rejection:

1. Preserve completed authorized work, exact evidence, and the attempt
   record: provider, model ID, brief SHA-256, verbatim rejection, elapsed
   time.
2. Commit known owned progress on `main` as a checkpoint with exact model
   attribution. State what is verified, incomplete, or untested. Preserve
   work of unknown provenance without staging it.
3. Re-dispatch the brief, unchanged, to the next provider in order.

A preservation or checkpoint task names the technical brief by its evidence
path and runs on Codex or in the coordinator; an inlined brief has drawn the
filter on a task that changed nothing.

If all three providers reject the same brief, stop that work. The brief
stays as written and the stop holds across retries and coordinators.

A coordinator that has stopped its last live brief hands off instead of
ending: it commits, writes the stop record and the next unblocked work
into the day's coordination note, then launches a replacement coordinator
thread with `t3_thread_launch`, sending the prompt in
[docs/coordinator-prompt.md](docs/coordinator-prompt.md) unchanged plus one
line pointing at that note. The replacement inherits
ownership, evidence, and every stop, and picks the next original Apple
process to advance. This handoff has kept the goal running for days.
A coordinator that dies at its provider's limit cannot hand off; the
watchdog task on the daily-review thread (T3 `mcp:936609d2`, free-tier GLM
Flash) checks every 30 minutes and launches the same replacement, on the
other provider when the dead one hit a limit.

## Progress notes

Every `docs/*-progress.md` begins with a `## Status` block of three lines:
`Blocker:` (one sentence), `Evidence:` (one path), `Next:` (one sentence).
A `Blocker:` line names the original process, the call or operation, and the
observed symptom in plain words a newcomer can read; no version tags or
internal nicknames without the thing they stand for. Keep history below it. When a gate in the `docs/PORTING.md` table changes,
update that row in the same change.

## Commits

Commit on `main` when a gate passes or a note changes, one commit per
workstream result, with a message that names the gate. Never push.

AI attribution is mandatory on every AI-created commit. End the message with
one `Co-Authored-By: Provider Exact Model <attribution-email>` trailer for the
model making the commit and each other model whose work is included, including
subagents. Take the exact model name or ID from runtime or orchestration
metadata; record `model unknown` when that metadata is unavailable. Use the
provider's noreply address or a configured AI attribution address.

Subagent handoffs must include their model identity and complete attribution
trailer. Integrators preserve those trailers. Before committing, verify that
every contributing model has exactly one trailer in the final message, e.g.:

```text
Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
```
