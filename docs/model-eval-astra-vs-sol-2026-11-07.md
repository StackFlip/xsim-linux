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
| 1 | 23:50 | Bootstrap: why lsd registers no system apps (brief 4b2c3161…) | | | | | | | first 3 dispatch attempts 23:40–23:46 failed: Codex app-server status check timed out (provider, not model) |
| 2 | 23:50 | Metrics: 11-07 installd cleared, 97/86/11 (brief eb7e095b…); comparable to Sol metrics rounds d15161e3, 1403feba | ~3 min (commit 23:52, done by 23:53) | Y | Y (CSV row, installcs cleared, goal reparented, 125 ids, parents resolve, embedded row matches) | none | none | n/a | Caught the coordinator's wrong net_change (brief said 0; new minus cleared gives -1) and fixed it with a stated reason; validated every embedded CSV row and checked for parent cycles; kept its first failed validation attempt. Commit 0974cb0b |

## Verdict

Pending (written at or after 08:00 EET 2026-11-08).
