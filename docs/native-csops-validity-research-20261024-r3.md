# CS_VALID contract research, 2026-10-24

The self-contained [report](../.cache/evidence/native-csops-validity-20261024-r3/report.md)
and [smallest followup brief](../.cache/evidence/native-csops-validity-20261024-r3/followup-brief.md)
are backed by DATA. Exact commands, original-image hashes, source pins and
closure are indexed by that directory's `summary.json`.

The existing runningboardd crypto proof and actual preguest full-image join
support a load-valid decision. XNU initializes VALID after CodeDirectory and
policy checks, independently of hardened runtime and entitlement trust. Its
later invalid-page path can clear VALID without CS_RUNTIME or enforcement.
V59 rechecks current main association but does not observe or retain those
page invalidations. Adding VALID to current STATUS is therefore not ready.
The next brief measures one post-commit text change and restoration on an
owned synthetic main using the existing binding, with no policy change.

The frozen validator passes in aux in 1.467 seconds after recorded operational
corrections; checks equal the approved original proof. The unchanged policy
control passes in 0.064 seconds and still returns `0x24000000`. Final accepted
aux idle state is verified in the evidence. No provider, prefix, original
process, Blocker, PORTING gate, metric or acceptance check changes. The full
suite and separate sample_thread_nice fix are outside this research dispatch.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
