# Astra fast vs Sol ultrafast, 2026-11-07 23:20 to 2026-11-08 08:00 EET

User request (2026-11-07 23:16 EET): new subagents until 08:00 local use
Astra fast instead of Sol ultrafast; evaluate whether Astra is better or no
different. Running children stay on their model.

## Configurations

| Arm | Provider | Model | Options |
| --- | --- | --- | --- |
| Baseline | codex | `gpt-6.1-sol` | reasoningEffort high, serviceTier ultrafast |
| Trial | codex | `gpt-6-astra` | reasoningEffort high, serviceTier priority (Codex "fast"; Astra also offers ultrafast, not used) |

## Scoring per dispatch

Each row is scored by the coordinator when verifying the report:

- **Wall**: minutes from dispatch to completion notification.
- **Answered**: did the report answer every question the brief asked (Y/partial/N).
- **Verified**: did coordinator spot checks of the cited evidence (log lines, SHA-256, exit codes) match the report (Y/N, with the mismatch).
- **Rules**: CLAUDE.md breaks (Apple file touched, mutable provider handed over, unrecorded attempt, missing trailer, unauthorised push).
- **Rework**: did the coordinator have to fix, rerun or re-dispatch (none/fix/rerun).
- **Advance**: did the round produce a new original-process `Blocker:` (rule 9).

## Sol baseline (2026-11-05 to 2026-11-07, 41 dispatches)

From this coordinator's transcript: 41 Codex dispatches on `gpt-6.1-sol`
high/ultrafast, no filter rejections. Known rework: two display captures
lost to outside interference (concurrent tests, Codex command timeout
SIGTERM; process issues, not model errors), one premature "cleared" verdict
(semaphore panic 11-06, recurred 11-07), three rounds spent on hypotheses
later refuted (supplementary groups, device number, file type), and one
display wrapper test that only passed outside the pre-commit export.

## Trial rows

| # | Dispatched (EET) | Title | Wall | Answered | Verified | Rules | Rework | Advance | Notes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

## Verdict

Pending (written at or after 08:00 EET 2026-11-08).
