# Boot waits measurement preparation, 2026-11-17

Round 6 did not launch an Apple lifetime. The scheduler observer passed isolated
synthetic timer, socket, and file-descriptor wait qualification, including the
initiating waker and exclusion of an outside container. This kernel's deferred
`sched_wakeup` context reports idle threads; `sched_waking` retains the initiator.

The requested per-call breakdown still needs bounded timing records connecting
caller identity, admission, active service, suspension, and reply delivery.
Existing per-call debug logging writes synchronously. The brief's instruction to
describe that counter and stop was followed; no server change was made. Disk
pressure also remained above the required release threshold, so no live
measurement or icon-agent crash penalty is reported.

Evidence and the proposed counter design:
`.cache/evidence/performance/20261117-boot-waits-r6/report.md`.
The unchanged round-five baseline remains 166.996/166.251 seconds; its icon-manager
prerequisites span 27.009/26.217 seconds, without an isolated crash contribution.
No acceptance or Blocker change.
