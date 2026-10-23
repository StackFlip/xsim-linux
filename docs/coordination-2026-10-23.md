# Coordination 2026-10-23: provider record behind the delegated-work rule

Source: T3 Code thread list (455 threads, 304 active and 151 settled, read
2026-10-23 09:30 UTC), the final item of every failed delegated thread,
`docs/coordination-2026-10-17.md` through `-21.md`, `docs/metrics/blocker-ledger.md`
joined to commit trailers, and the filter-stop evidence directories under
`.cache/evidence/`. Thread durations before 2026-10-22 are unreliable because
settlement bumped `updatedAt` three days later; those rows use commit
timestamps instead.

## Stops by cause, 2026-10-17 to 2026-10-23

| Provider, model | Filter stops | Capacity stops | Completed on an unchanged brief another provider had rejected |
| --- | ---: | ---: | --- |
| Anthropic claude-opus-5-5 | 10 | 4 (session limit 17:27 to 20:28 UTC on 10-22, probes at 18:28 and 19:28 failed) | 0 of 0 |
| Anthropic claude-fable-5-1 | 1 (10-21, bootstrap continuation withheld) | 2 (10-17 19:21 UTC, both round-6 fallbacks) | 2 of 4 (10-17 rounds 5; cleared two blockers) |
| OpenAI gpt-6.1-sol | 7 (10-17 four of seven debugging briefs; 10-20 kernel-aux; 10-21 workloop r2 before start; 10-23 call 12 after 37 min of implementation) | 2 (10-23 07:14 and 07:46 UTC) | 5 of 6 (10-22 and 10-23 Sandbox and credential briefs) |
| Z.ai GLM-5.3 via OpenRouter | 0 | 4 (10-19 "exceed your available credits"; three 10-18 mid-run stream ends, cause unrecorded) | 4 of 4 finished tasks were other owners' in-flight work or narrow measurements, 4 to 35 min each |

Claude filter stops cluster on one topic class. All ten Opus stops were
briefs about Sandbox call 12 or sandbox_check, process credentials and
KAUTH, memory entries and private state sharing, code-signing status, or a
server-panic probe. Eight fired inside seven minutes, before any
implementation. Two fired on preservation-only tasks whose prompt inlined
the technical brief (10-22 08:22 and 09:07 UTC). The filter did not fire on
display, Qt, SimFramebuffer, IOSurface, logging-socket, fileport,
Mach-lifetime, migration, or bootstrap staging briefs.

Codex stops are the same class plus debugger-attach briefs (10-17). Codex
also finished the Sandbox subject capture, the Intel Sandbox review, the
parent-authorization round, and the credential corrections after Opus
rejected each one. The one paired stop was Sandbox call 12 on 10-23: Opus
rejected in 50 seconds; Codex implemented a 179-check backend over 37
minutes, then its provider ended the session with the same
cybersecurity-risk message.

## Cost of a filter stop

Each stop produced a Codex preservation task of 10 to 20 minutes, then a
fresh read-in on the next provider. The 10-22 and 10-23 rows put the
overhead at about 30 to 45 minutes per stop, plus the partial work of the
stopped run when it had not committed. The hourly Opus availability probes
on 10-22 added two more failed tasks and no information the limit message
had not already given (it names its reset time).

## Blockers cleared by model

From `docs/metrics/blocker-ledger.md` joined to `Co-Authored-By` trailers.
Rows before 10-19 carry no trailers for most commits.

| Day | Cleared | Attributed |
| --- | ---: | --- |
| 10-17 | 6 | Codex 4 (OOL copyout, firehose map, null fileport, timer); Fable 2 (SIMULATOR_PRODUCT_CLASS staging, memory-warnings file) |
| 10-18 | 2 | Opus 2 (datagram deadlock v45, fileport_makeport v46), both built on GLM's same-day measurement of the 103-byte socket-path truncation |
| 10-19 | 7 | Codex 7 |
| 10-20 | 0 | Codex spent the day on 22 narrowings of one SpringBoard handle blocker, then stopped at its filter at 16:50 UTC |
| 10-21 | 4 | Opus and Codex, mixed trailers |
| 10-22 | 2 | Opus and Codex, mixed trailers |
| 10-23 | 0 | paired stop on Sandbox call 12 |

Completed-thread durations where reliable (10-22 and 10-23): Opus median 79
minutes over 24 threads; Codex median 29 minutes over 47 threads, many of
them short preservation tasks.

## What the rule takes from this

0. Codex is the default dispatch. The user holds more Codex usage than
   Claude usage, and Codex has no five-hour window; Claude's session limit
   ended two productive runs on 10-22 at 17:27 UTC and both Fable fallbacks
   on 10-17 at 19:21 UTC.
1. Briefs in the filtered topic class stay on Codex and GLM-5.3. Claude
   stops them in minutes; Codex has finished most of them.
2. Capacity messages are not filter rejections. The next provider takes
   the brief now and the limited provider becomes eligible at the reset
   time its message names.
3. Preservation tasks point at the brief by path. Inlining it has drawn the
   filter on a task that changed nothing.
4. GLM-5.3 arrives as the third provider through OpenCode Go Plus, which
   removes the OpenRouter credit failures. Its finished work was narrow
   and measured; its lost work was uncommitted when the stream ended.
5. A stopped coordinator launches its replacement. The user told one
   coordinator to spawn a new T3 coordinator thread with the same first
   message when it could do nothing about a blocker; the chain of
   coordinator threads from 10-20 through 10-23 (`mcp:5cbc74c9`,
   `mcp:a70da8b3`, `mcp:4ec0d8e4`) ran the goal for days across paired
   stops without a human restart.
