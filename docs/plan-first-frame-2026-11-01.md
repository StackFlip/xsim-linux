# Plan: first SpringBoard frame (written 2026-11-01, Claude Fable 5.1)

Inputs: `python3 tools/status.py`, the Opus provider scorecard, the Codex
reverse-engineering tool audit and the Codex critical-path map, all under
`.cache/evidence/coordinator-analytics-20261101/`. Acceptance is 0/4 after
1,141 commits since 2026-10-15. This plan replaces "measure the same failure
again" with "decompile, decide, fix, measure once".

## What the numbers say

- Since 2026-10-28: 409 Codex commits, 143 Blocker-line rewrites, 10 ledger
  clears. The three live notes rewrote their Blocker line 28, 28 and 51 times
  since 10-28. The 11-01 coordinator thread ran 38 runs over 5.5 h, produced
  13 owner rounds (6 measuring, 7 preparation) and 10 metrics refreshes, and
  cleared nothing.
- Decompilers were used in 11 evidence directories in a week; none of those
  uses changed a Blocker or Next line. REA refused the universal binaries four
  times ("universal import refused", "xrefs refused", "function analysis
  refused"); the useful static work was LLVM disassembly. Neither
  `docs/coordinator-prompt.md` nor any brief names REA or Ghidra.
- The top blocker needs no new live capture to be understood: SpringBoard's
  `CA::Display::Display::update()` sends request `0x9d28` (36 bytes) to
  server 24583 / display 1 and receives a 488-byte reply with Mach result 0.
  The retained static analysis already shows the reply carries zero modes
  and an empty rectangle. The empty geometry is produced by the server side,
  not lost in transport and not rejected by the client.

## Process changes (coordinator, effective now)

1. A round counts only when the Blocker line names a different original
   process, call or symptom, or a PORTING gate flips. Re-observing an
   unchanged failure is not a round and gets no commit of its own.
2. Decompile-first. When a `Next:` line says "trace", "measure" or "capture"
   a branch inside an Apple binary, the brief first delivers the decompiled
   function (Ghidra headless or Hopper on the x86_64 slice of the original
   file, opened in place; REA for the thin-slice tools it accepts) with the
   exact field offsets and the branch conditions, and only then one live run
   whose breakpoints come from that decompile. Static-only briefs run at
   Codex `xhigh`; they cost no capture window.
3. Metrics once a day, by the daily-review thread, not per round. No more
   "Refresh blocker dependencies" or "Record ... and reconcile" commits from
   the live coordinator. The ledger stays as it is; nobody rewrites it.
4. Add to `docs/coordinator-prompt.md`: "Static analysis tools: see
   docs/host-tooling.md (Ghidra, Hopper, IDA, rizin, ipsw, REA MCP). Use
   them before a live capture of an Apple-binary branch."
5. One live owner at a time on the chain below. Other owners' rounds are
   static-only until the chain needs them.

## The chain (display owner, `xsim-display`)

Goal: a populated CADisplay (modes >= 1, nonzero bounds) so SpringBoard's
shell initialization passes its width assertion, then a first frame through
the CA software renderer into the Qt window (acceptance check 3 evidence).

### Step 1. Identify the server routine behind request 0x9d28 (static, Codex xhigh, no live run)

- Binary: original QuartzCore (SHA `548b9d4a...9561b`), x86_64 slice.
  Function: `CA::Display::Display::update()` at VM `0x11bfc`; the request
  site is VM `0x11f0c`. The retained disassembly is in
  `.cache/evidence/coordinator-display-reply-validation-20261101-r1/`.
- Deliver: the MIG message ID of `0x9d28` (40232) and its reply `0x9d8c`
  (40332), the server routine name in QuartzCore's render-server side
  (`CA::Render::Server`, subsystem base 40200 range: list the whole
  subsystem table from the binary), the reply struct layout for the 488
  bytes (offsets of mode count, mode array, bounds rectangle, flags), and the
  client-side validator branches that lead to "empty modes, zero bounds".
- Pass condition: a table "offset -> field -> value in the R29 reply bytes"
  that shows which fields are zero. Reply bytes are in R29's retained
  868-byte buffer (`display-earlier-storage-publication-20261101-r29`).

### Step 2. Find who answers on server 24583 / display 1 (static, Codex xhigh)

- Determine which process holds the render-server port that SpringBoard
  talks to in this composition: backboardd's `CARenderServer` thread, or the
  display owner's host service. Evidence: the display owner's progress note
  records which bootstrap name SpringBoard looks up for the render server and
  who registered it (`docs/native-display-progress.md`, "server24583").
- Decompile the server routine found in step 1 in the same QuartzCore image
  (the render server lives in QuartzCore, hosted by backboardd). Trace where
  its display list comes from: the `CA::Render::Server` display table is
  filled from the framebuffer/display provider (in the Simulator this is the
  `IOMobileFramebuffer`-compatible surface the host supplies; in xsim that
  is the display owner's SFB/IOSurface host service). Deliver: the exact
  call chain from "display registered with the render server" to "mode list
  populated", and the inputs the registration needs (width, height, scale,
  refresh, display ID, surface).
- Pass condition: a one-page note naming the function that should insert a
  display with modes, and the input that is missing or zero in xsim's host
  service. Compare against the display owner's adapter sources under
  `native/` and the display progress note's "SFB" sections.

### Step 3. One discriminating live run (display owner, Codex high)

Breakpoints come from steps 1 and 2; no exploratory sampling:

1. In the server process, at the routine that builds the reply: dump the
   display table and the outgoing reply bytes before serialization.
2. In SpringBoard, at `0x11f11` after `mach_msg` returns: dump the 488
   received bytes.
3. In SpringBoard, at the validator branch from step 1 that decides empty:
   capture EFLAGS and the compared operands.

Expected outcome: (a) the server's display table is empty or has zero modes
(most likely: the registration from the host service never happened or
carried zeros), or (b) the bytes differ between 1 and 2 (transport bug in
darlingserver's complex-message handling), or (c) the client rejects a
populated reply (ABI mismatch). Each outcome names the fix location:
(a) display owner's host service, (b) kernel owner's darlingserver patch,
(c) QuartzCore expectation vs our provider.

### Step 4. Fix and re-run once

Apply the narrowest change in our adapter or server (never an Apple file),
freeze the provider snapshot, re-run the same observer. Pass condition:
`update` returns modes >= 1 and nonzero bounds, immutable-copy publishes
them, FrontBoard's width predicate passes. Update the Blocker line to the
next distinct symptom.

### Step 5. Frame

With geometry present, SpringBoard proceeds to shell initialization. The
next expected stops are the LaunchServices lookups already recorded in
`docs/display-hid-progress.md` (application enumeration failures). For that,
dispatch bootstrap's lsd work with the same decompile-first rule:
`_LSFindOrRegisterBundleNode` in CoreServices, enumerate its Mach calls
before the nested bundle-copy call, and only then one live run. When
SpringBoard commits its first CA transaction, capture the IOSurface and the
Qt window with the originating PID: that is acceptance check 3 evidence.

## Parked until the chain needs them

filesystem-identity ordinary catalog traversal, native-kernel-aux attribute
adapter, display-hid mapdb lookup, and every scope the critical-path map
lists under (c). They stay on their current Blocker lines without new
rounds.

## Provider assignment

- Steps 1 and 2 are the highest-leverage static work and the one place
  where a scarce high-effort Claude run pays: one Fable 5.1 run at high
  effort producing both notes, or Codex xhigh if Claude usage must be kept.
- Step 3 and 4: Codex high on the display owner's container.
- Step 5: Codex high; bootstrap static work on Codex xhigh.
- GLM-5.3: single-question verification of step 1's offset table against
  the R29 bytes.
