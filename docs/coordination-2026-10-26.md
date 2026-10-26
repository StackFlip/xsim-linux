# Coordination 2026-10-26

Coordinator: Claude Fable 5.1 (claude-fable-5-1), chief-of-staff thread. Children:
Codex gpt-6.1-sol, reasoningEffort high, serviceTier priority, via delegate_task.
GLM-5.3 comparison week (2026-10-26 to 11-01): GLM briefs alternate between
`zai-coding-plan/glm-5.3` (odd) and `opencode-go/glm-5.3` (even), through the T3
`opencode` provider; every GLM brief gets a row in the GLM ledger below.

## State at start (coordinator, no measurement)

All xsim containers are stopped (exit 137, about 12 hours) since the user's
urgent shutdown that paused bootstrap r50 (`a10fbd9`, report at
`.cache/evidence/bootstrap-mapdb-carrier-handler-20261025-r50/report.md`). Bootstrap's
power bridge was released. Today's prior commits are host-tooling only (REA,
Hopper, IDA). Steer from `docs/coordination-2026-10-24.md` "User steer: one
original advance per round" still applies. Balance 68 new, 58 cleared, 10 remaining.

## Round 1 dispatch (09:xx UTC)

| Child | Container | Provider | Original process and call | Evidence root |
| --- | --- | --- | --- | --- |
| bootstrap r51 | xsim-bootstrap | Codex gpt-6.1-sol | launchd_sim's source handler after `_dispatch_source_merge_evt` for the mapdb carrier: its consuming receive request/return and what it does with the carrier | `.cache/evidence/bootstrap-mapdb-carrier-handler-20261026-r51/` |
| display r6 | xsim-display | Codex gpt-6.1-sol | SpringBoard's next display-path call after nonnull `stateControl` (lsd job omitted as in r5 window 3) | `.cache/evidence/display-post-getter-20261026-r6/` |
| kernel-aux lsd r1 attempt 3 | xsim-native-aux | GLM-5.3, zai-coding-plan (GLM brief 1) | original lsd, containermanagerd system-container error 98; byte-identical brief SHA `6e0220a8` | `.cache/evidence/native-lsd-container-20261025-r1/` |

Each child starts only its own container and bridge. Children append their own
sections below.

## GLM ledger (comparison week)

| # | Date/time UTC | Route | Brief evidence path | Usage before | Usage after | Outcome |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 2026-10-26 09:xx | zai-coding-plan/glm-5.3 | `.cache/evidence/native-lsd-container-20261025-r1/filter-stop/brief.md` | not readable by coordinator; user to supply | pending | dispatched |

The coordinator cannot read the Z.ai dashboard or opencode.ai/go; readings are
requested from the user at each dispatch and result and filled in here.
