# Per-call timing, 2026-11-17

The complete timing run reached the lifetime's home recognition in 161.785 s and
Settings-list recognition 107.243 s after the tap. All three required initializer
lines passed. This is a performance measurement, not an acceptance decision.

Evidence and the six answers:
`.cache/evidence/performance/20261117-call-timing-r7b/report.md`.

The recording-off comparison took 323.843/58.597 s (home/tap-to-list). The first
recording-on comparison took 165.310/77.654 s, but exhausted its arena before
home: 2,097,152 records and 3,901,611 overflow/dropped admissions. The last run
used a capacity-only fix, fork commit `5606df2`, and retained 6,315,469 records
with zero overflow/drops. These comparisons do not isolate recorder overhead.

In the complete run, Preferences' main thread accumulated 50.763 s of receive
suspension during Settings; SpringBoard accumulated 71.414 s of receive and
4.486 s of send suspension. Their queue time was 10.672 and 8.170 s. The record
has no peer, per-suspension timeline or wake actor, so it cannot divide receives
into idle and prerequisite waits or explain the historical Settings variability.

The two longest unsuspended services were SpringBoard's main-image commit
(1.843 s) and lsd's (1.632 s), with sampled worker backlog 2–4 and 9. The maximum
construction-observed backlog was 77 at another time. Raw backlog is polluted
by never-constructed vchroot-path admissions with missing caller identity.

All five controller starts are accounted for: an initial wrapper import failure,
a server startup failure from mixed XNU build headers, then three valid full
lifetimes. The header mix was corrected in tooling; only the measured arena
capacity fix changed the timing fork. Raw captures, both failed compositions,
final frozen providers and all run trees remain under
`/mnt/DATA/xsim-linux-cache/v1t`. The owned container is stopped. No Apple file,
acceptance check, Blocker line or metrics was changed; nothing was pushed.
