# Boot waits measurement, 2026-11-17

Round 6 continued with one traced lifetime and an untraced comparison. Home
recognition passed at 557.214 seconds traced and 225.189 seconds untraced, with
all three required initializer lines in both. The earlier baseline was
166.996/166.251 seconds. A middle controller start failed before original Apple
launch because the first run left its input socket behind; all three attempts
are retained. No acceptance decision or Blocker change.

The traced main-thread partitions, in seconds:

| Thread | Running | Runnable | Asleep | Before birth/unobserved |
|---|---:|---:|---:|---:|
| SpringBoard | 118.182 | 25.674 | 400.165 | 13.194 |
| backboardd | 32.920 | 24.720 | 486.424 | 13.150 |
| launchd_sim | 1.484 | 0.074 | 554.853 | 0.803 |

All ten longest completed main-thread sleeps ended through the server's main
thread in a Linux datagram receive. Their durations range from 10.507 to
12.577 seconds. This identifies the wake sender, not the Mach call or whether
the sleep gates home. SpringBoard has 327.366 seconds of completed sleeps ended
by the server and 25.937 seconds ended by the APFS helper. Boundary sleeps and
unresolved attribution remain explicit in the evidence tables.

The icon prerequisite lasted 65.944 seconds traced and 41.934 seconds untraced,
versus 26–27 seconds previously. In the traced span SpringBoard's main thread
ran 15.873 seconds, was runnable 3.973 seconds and slept 46.098 seconds. Its long
receives ended through the server; its long futex waits ended through its own
threads. No main-thread Linux timeout return of at least 5 ms was found. The
crash loop's recoverable cost remains unknown; request/reply identity is needed
to distinguish a service dependency from idle receive or a Darwin timer.

The observer passed synthetic qualification but consumed about 86% of a core
and produced a 2.743 GB trace. User-stack symbolization hit file limits;
main-thread kernel wait sites remained available. The untraced run was also
slower than the prior baseline, so the 332.024-second difference is not a clean
observer-cost estimate. No lost-event warning was emitted; unresolved time is
not silently assigned to a cause.

The cache-disk gate resolves the actual block device through Btrfs/autofs and
measures diskstats busy time over 30 seconds, with 60/40 percent hysteresis.
System and container I/O pressure are informational. All preparation, commands,
provider and original-image hashes, disk windows, timeout groups, ten-wait table,
respawn intervals, and cleanup receipts are under
`.cache/evidence/performance/20261117-boot-waits-r6/`. The detailed report is
`report.md`; chart inputs are `waits-timeline.json` and
`icon-respawn-timeline.json`.

Next investigations, in order: lower-overhead server request identity; icon
prerequisite dependency and the existing icon-agent fault; file-path attribution;
and runnable delay under lighter observation. These are measured exposure
windows, not promised savings. No fork source, provider or Apple file changed.
All round-owned containers and controllers stopped. Raw trace and synthetic
files remain in `/tmp` (2,742,703,880 bytes total); fresh trees remain under
`/mnt/DATA/xsim-linux-cache/pf6/{r1,r2,r3}`. Nothing was pushed.
