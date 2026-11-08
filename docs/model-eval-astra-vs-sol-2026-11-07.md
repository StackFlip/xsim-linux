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
| 1 | 23:50 | Bootstrap: why lsd registers no system apps (brief 4b2c3161…) | ~65 min (2 detached live captures, 1,617 s + 1,361 s) | Y (all 3) | Y (stale bind target in applications-bind-0.json; SpringBoard 5:4:2:0 in display log; 2-line receipt-pin diff) | none (no Apple edits; 1 prep stop + 2 captures, within 3 replays; left source diff uncommitted, citing coordinator-workflow:84) | none | narrowing, not counted: SpringBoard registration fails inside lsd (0x42518), staging defect found | Corrected my brief's premise: lsd did find SpringBoard but registration failed; read the TransactionLog success flag instead of trusting the "registered app bundle" text; counted Bundle units by walking the store structure, not grep; ran a matched control to separate the stale bind from the registration failure. First 3 dispatch attempts 23:40–23:46 failed on a Codex app-server timeout (provider, not model) |
| 2 | 23:50 | Metrics: 11-07 installd cleared, 97/86/11 (brief eb7e095b…); comparable to Sol metrics rounds d15161e3, 1403feba | ~3 min (commit 23:52, done by 23:53) | Y | Y (CSV row, installcs cleared, goal reparented, 125 ids, parents resolve, embedded row matches) | none | none | n/a | Caught the coordinator's wrong net_change (brief said 0; new minus cleared gives -1) and fixed it with a stated reason; validated every embedded CSV row and checked for parent cycles; kept its first failed validation attempt. Commit 0974cb0b |
| 3 | 01:01 | Display: SpringBoard registration in lsd (brief 378f6f42…) | ~92 min (attempt 1 lost to its own bad pin, 484 s; attempt 2, 1,550 s; full suite 2,676 s) | Y (all 3) | Y (tracefs magic absent from filesystem-identity.hpp:36-40; getfsstat whole-table reject at filesystem_private_dispatch.c:254-283; SpringBoard 5:4:2:0 in call join; commits c090a65c, d05f4e19 carry trailer) | none; reported full suite not green rather than hiding the 1 race error | minor: own observer pin bug cost one capture, caught and tested | yes: names the failing call (_LSFindOrRegisterBundleNode -43 after GetStatfsByFSID -1) | Corrected my createVolumeURL lead: the "(null)" is a cached CF field, not a syscall result; kept tracefs as a candidate, not a cause |
| 4 | 02:35 | Display: registration without tracefs (brief 81a6a79e…) | ~215 min (offline probe + 2 live captures, 1:20:34 and 1:38:01; 2 full suites) | Y (all 3, incl. follow-up past the old crash) | Y (publisher error 3 and 'Loading application library' in SpringBoard stderr; publisher wait 32 samples/310 s; staged search exit 1; original job plists hashed) | none; disclosed that it reniced its own first full suite, which invalidated it, and reran clean (2,748 pass) | none | yes, major: SpringBoard nil-removal crash cleared; next stop systemstatus publisher | Confirmed the tracefs candidate with an offline probe built from production code before the live run; kept limits explicit (161 = accepted records, not an enumerator count; context transactions ≠ pixels); recovered a stuck gdb sampler and recorded it |
| 5 | 06:13 | Bootstrap: stage original systemstatusd (brief 7d5f7b38…) | ~55 min (5 launcher attempts: 2 stopped before any original ran, 3 original-parent runs of 366–418 s; 1,368-test pre-commit) | Y (all 3) | Y (lookup=0 port=3075; 'trampoline spawn failed: 45' at 04:38:14; stale SimulatorRuntimeRoot vs manifest; xpcproxy_sim hash present) | none (unchanged Apple plist via symlink; no forced feature flag) | none | yes: publisher registered; next stop systemstatusd trampoline spawn 45 (narrowing of sysstatus, not counted) | Settled which plist applies from the original code (variant function always returns 0; feature FeatureComplete) instead of guessing; found and fixed absolute vs relative symlink ENOENT; kept the stale-root observation from being treated as the cause because the file exists with the right hash |
| 6 | 06:13 | Metrics: 11-08 SpringBoard loads apps, 98/87/11 (brief 7cad638e…) | ~2 min (done by 06:15) | Y | Y (row 1,1,2026-11-08,0,98,87,11; 126 unique nodes in N, all parents resolve; sbnilcrash cleared; new sysstatus node is the goal's parent; embedded row matches) | none | none | n/a | Commit 41249b18 |
| 7 | 07:10 | Kernel: systemstatusd trampoline spawn 45 (brief 32c1610d…) | ~6 min | partial (Q1-2 answered; Q3 component reproduction only; said so plainly) | Y (spawn_ports.c:158 rejects watched App 0x100 with -45; host probe App+0 watches -> 2, App+1 -> 45; commit dbf5ed83) | none; refused to drop watch ports as a fake no-op, citing XNU task_policy.c:2151-2153 | none, but incomplete: 3 of 4 launches failed before running (prefix owner, then root can't read the FUSE runtime) | component: found the rejecting guard; no frozen fix | Fast and honest about stopping short; called its own result 'not rule-9' instead of upgrading it. Follow-up row 8 |
| 8 | 07:18 | Kernel: admit App spawn with watch ports (brief 9af98aa3…) | | | | | | | started inside the window; finishes after 08:00 |

## Verdict

Pending (written at or after 08:00 EET 2026-11-08).
