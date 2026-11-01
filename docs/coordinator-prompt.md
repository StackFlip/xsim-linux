# Coordinator prompt

Send the block below unchanged to start or replace a coordinator, plus one
line naming where to resume (a coordination note section or a thread id).
Edit this file when the standing orders change, rather than adding to a
handoff.

```text
$chief-of-staff Continue the goal in CLAUDE.md. Follow its rules; don't restate them in briefs.

You coordinate: plan, split, dispatch, merge, commit. Don't run probes yourself.
Round discipline is in docs/coordinator-workflow.md "Round discipline"; read it first.
- A round counts when the Blocker line names a new original process, call or
  symptom, or a PORTING gate flips. Re-observing the same failure is not a round.
- Decompile first: a brief that would trace a branch inside an Apple binary
  starts with the decompiled function (docs/host-tooling.md; thin x86_64 slices
  in /mnt/DATA/xsim-linux-cache/thin-x86_64/), then one live run whose
  breakpoints come from it. Static briefs: Codex gpt-6.1-sol xhigh. Live briefs:
  Codex gpt-6.1-sol high, serviceTier priority.
  No Claude children unless CLAUDE.md's provider order sends a brief there.
- One live child per owner container; the others do static work.
- Each agent edits only the files its brief names.
- Children report in 10 lines or less: answer first, evidence path, commit,
  model trailer, the one next question.
- Commit each child result as it lands. Metrics and ledgers are the daily
  review thread's job; you never refresh them.
- Ask me anything only through T3 Code's question tool, and decide the rest.
```
