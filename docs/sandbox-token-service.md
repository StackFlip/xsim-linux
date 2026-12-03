# File-access token compatibility service

The round-one candidate implements Sandbox policy calls 5 (issue), 6 (consume)
and 7 (release) with server-owned records. It does not enforce a filesystem
sandbox. Existing no-profile queries continue to report their existing state;
no entitlements or Apple authorization results are invented.

## Issuing rule (temporary)

An issuer needs a current verified executable record in the signature catalog.
Only classes measured being requested in a boot are supported:
`com.apple.sandbox.system-group` (containermanagerd_system for the icon cache
group, targeted at each icon agent) and `com.apple.sandbox.system-container`
(containermanagerd_system for lsd's data container). Also measured but not
supported, so refused: `com.apple.sandbox.container` (user containermanagerd)
and `com.apple.app-sandbox.read` (icon agent, Settings).

The issuer must have read/traverse access to the path using its own Linux
filesystem IDs and groups, not the server's. The conservative path walker
refuses symlinks, `..`, ACLs and any other visible extended attribute. It reads
the attribute list itself: a size-only query is an upper bound and on overlayfs
counts hidden private names (the container root reports 44 bytes with an empty
list), which refused every request in the first shadow run. Unknown classes,
flags and authority return EACCES (13), unmodeled path checks EOPNOTSUPP (45),
and capacity exhaustion ENOMEM (12).

This rule is temporary. When authenticated entitlements are served, an
entitlement-based rule replaces it: the issuer's signed entitlements must
grant the class (and, for containers, the identifier) before issuance. That
needs entitlement query serving with the at-load identity binding, which does
not exist yet; the place for it is the `authority` argument of `issue`.

Tokens have a random service epoch and 256-bit random secret, expire after ten
minutes, and fit the original client's 2048-byte copy limit. Targeted requests
bind the registered process's birth, exec generation, task and audit identity.
Untargeted requests bind on first successful consume. Repeated consumes by that
same generation allocate independent, never-reused positive handles. Release
removes exactly one owned reference. Exec and exit retire references and tokens
targeting that process. Fork children inherit none. Issuer exit alone does not
retire an already issued token for another recipient. Restart invalidates all
records. Bounds are 128 records/handles per process and 4096 of each globally.
Output spanning a page is conservatively refused; failed output publishes no
record/reference. A consumed reference can still be released after token expiry.
These are compatibility semantics, not measured parity with Apple's internals.

## Measured (2026-11-20, one control and one candidate)

With answers published, containermanagerd_system's system-group tokens reached every
icon agent and each consume returned an owned handle; lsd consumed its
system-container token and logged it. The icon agent still crashes after consuming
and icons stay placeholders, so the token was not that gate. Evidence:
`.cache/evidence/robustness/20261120-token-service-race/claude/report.md`.

Round 3 (2026-11-20, six plain lifetimes, two each of Claude's share-mask server,
Neon's server and adapter, and the combination): no `_xpc_retain(NULL)` fault in
any build. Home artwork appeared in two runs (Photos and Reminders with
Claude's build, Photos with the combination) and in no run of Neon's build. In
all six, the runs with artwork were the two where SpringBoard finished
high-priority icon pre-caching within 6 s of home recognition. The builds differ
in what IconFoundation reports on SpringBoard's side: header read failures
without the receiving-side mapping mask, "layer data size zero" with it.
Evidence: `.cache/evidence/robustness/20261120-token-service-race/compare-claude/report.md`.

Adopted (2026-11-20): build C, the combination. Server: Claude's token fix and
sending-side share mask (`sandbox-token-service-race-claude.patch`,
`memory-entry-share-mask-claude.patch`) plus Neon's receiving-side paired masked
`mach_vm_map` (`memory-receive-mask-combined.patch`, server commit `ee1fc19`);
adapters: Neon's `native/anonymous_vm.c`. Pooled over 14 measured lifetimes
from three independent agents (Claude 6, Codex 5, Neon 3; the round was stopped
before Codex's sixth and Neon's fourth to sixth), no build had the
`_xpc_retain(NULL)` fault, and no build showed artwork reliably more often:
A 4 of 5 runs, B 2 of 5, C 3 of 4, always Photos and Reminders or a subset
(once also News). Codex and Neon counts are from `tools/icon_slots.py`, not by
eye. Evidence: `compare-claude/`, `compare-codex/`, `compare/` (Neon) under
`.cache/evidence/robustness/20261120-token-service-race/`.

The artwork that does show is pale because iconservicesagent writes it pale: the
decoded `.isdata` cache file matches the home frame to 0.37/255 mean error
(News `2FD2BF17…`, frame `v1b-compare-codex/r3/home-060.png`, rechecked by the
coordinator), so SFB, IOSurface and Qt are exact. Per the swarm's unverified
decompile, the failed `com.apple.metal.simulator` lookup sends IconRendering to
its software path, which draws glass layers at low alpha. Next blocker: Metal.
Evidence: `.cache/evidence/robustness/20261120-token-service-race/faded/report.md`.

## What is enforced

Nothing. The service keeps token records and handles so the original callers
see real issue/consume/release results. No file operation is checked against
a consumed token, no process is reported as sandboxed, no entitlement is
invented, and the `invalid` sentinel is never returned for ordinary requests.

## Open decisions

- The product's sandbox contract is not decided: unconfined compatibility or
  enforcement remains an owner decision. This service makes no product promise.
- Whether the two measured unsupported classes should be issued.

Round evidence: `.cache/evidence/robustness/20261117-sandbox-token-service-r1/`
(round 1, shadow r1) and
`.cache/evidence/robustness/20261120-token-service-race/claude/` (shadow
reduction, path-walk fix, frozen control and candidate).

Metal follow-up (2026-12-03): see [docs/metal-plan.md](metal-plan.md) for Steps 1–2b component/trace verification and the Step 3a/3b `metal2vulkan` + Mesa `lavapipe` execution path.
