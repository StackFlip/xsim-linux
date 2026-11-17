# Server thread performance, round 5

Evidence: `.cache/evidence/performance/20261117-server-thread-r5/report.md`.

## Design note (risk order, no design implementation)

The server currently has one event-loop Linux thread and one WorkQueue worker. Server construction binds the worker callback (src/server.cpp:499); WorkQueue constructor starts the permanent worker (internal-include/darlingserver/workers.hpp:131-141). Default DSERVER_SINGLE_THREADED=ON caps it at one (CMakeLists.txt:61). The main loop receives batches, constructs/looks up process and thread records, queues each call, drains replies and dispatches FD/timer events (src/server.cpp:592-719). Worker invokes Thread::doWork (server.cpp:743); its thread-local currentThread and saved contexts implement many logical client threads on one real worker. getcontext at thread.cpp:465 captures the scheduler return point; suspend at635-668 saves the logical thread and returns to it. Resume is queued, not a new Linux thread. This arrangement serializes ingress plus lifecycle work on main, and Mach execution separately on the worker. Main saturation can starve both new work and completed replies despite idle cores.

Blocking risks are specific: process creation in callFromMessage runs under registry registration (call.cpp:60 onward, registry.hpp:59); Process constructor reads /proc/PID/status (process.cpp:56), while startup identity observations open/read process executable metadata. Main-image joins hash files synchronously at process creation (process.cpp:385 onward, xsim/main_image_join.hpp); worker-side later identity queries can contend on the same process locks. Main holds queue/monitor/registry locks, and output sendMany holds its queue lock across nonblocking sendmmsg and completion callbacks. Nonblocking socket flags do not make proc reads, regular-file hashes or logging nonblocking. Log::_log synchronously appends (logging.cpp:104 onward) and optionally writes stderr; formatting happens before its level test. The on-CPU profile cannot measure time sleeping behind these operations. Hashing is only ~0.4CPU-s in the earlier home profile, so moving it alone is unlikely to recover the large main-thread budget.

Newer upstream source: read-only rb1/darlingserver upstream/main300b7e6 (2026-11-15). README.md describes resource savings from cooperative fibers over one host thread per client. The workers.hpp:55 comment assumes main mostly sleeps; the measurements contradict that assumption for this workload. Upstream3f4b4c0 (merged25f6e57) adds tryRunInline, running a call on main only while a worker is idle and queue empty, blocking workers through _inlineActive and draining resulting work serially. This reduces handoffs but adds work to main; it does not provide parallel Mach execution. Newer upstream retains single-worker default. These are observations of the local newer clone, not claims of an exhaustive current issue search.

1. **Batch/allocate less on the event loop (lowest risk).** Reuse receive buffers after proving all per-message credentials, descriptor ownership and lengths reset; coalesce wakeups without changing ordering. Cost: moderate transport refactor plus stress tests for partial batches, EAGAIN/EINTR, FD transfers and dead peers. Risk: stale control data or delayed replies; success target is reducing main CPU while retaining one Mach executor.
2. **Move bounded preparation off main (medium risk).** A worker pool can do immutable file work while a sequencer retains call admission, process lifetime and reply order. Cost: explicit lifecycle state and cancellation, queued references, measured queue latency; avoid holding registry/process locks during I/O. Risk: /proc and executable identity may change between observation and admission; decisions must be revalidated, failures preserved and no fabricated identity introduced. TryRunInline is a separate low-concurrency handoff optimization to benchmark only after main has headroom.
3. **Parallel Mach microthread workers (highest risk).** Enable or redesign multi-worker scheduling with per-logical-thread exclusion and audited shared kernel state. Cost: full lock/TLS/continuation audit, lock-order and signal/cancellation tests, per-process ordering contract. Risk: duct-taped XNU assumes scheduler/preemption/interrupt behavior beyond a mutex; port lifecycle, turnstiles and continuations can race. XNU reference osfmk/kern/locks.c:1071,1112,1156 demonstrates lock waits invoking thread_block; preserving wakeup and continuation semantics is required, not simply removing the one-worker cap.

2026-11-17T04:37:50Z: r1-prepare: exit 0, elapsed 82.599s; receipt r1-prepare.json.

2026-11-17T04:37:50Z: r1 lifetime disk lane busy=False; full avg10=68.20 avg60=51.61 avg300=46.47 total=26957398127

2026-11-17T04:37:50Z: r1-floor-launch: exit 0, elapsed 0.032s; receipt r1-floor-launch.json.

2026-11-17T04:37:50Z: r1 sampler command ['docker', 'run', '--rm', '--name', 'xsim-pf3-cpu', '--pid=host', '--cgroupns=host', '--user', 'root', '--cap-add', 'IPC_LOCK', '--cap-add', 'SYSLOG', '--cap-add', 'PERFMON', '--cap-add', 'SYS_PTRACE', '--cap-add', 'SYS_ADMIN', '--security-opt', 'seccomp=unconfined', '--security-opt', 'apparmor=unconfined', '-v', '/home/sal/dev/xsim-linux:/home/sal/dev/xsim-linux', '-v', '/tmp:/tmp', '-v', '/sys/fs/cgroup:/sys/fs/cgroup:ro', '-v', '/usr/bin/perf:/host-perf:ro', '-v', '/lib/x86_64-linux-gnu:/perf-libs:ro', '-w', '/home/sal/dev/xsim-linux', 'xsim-pf1:patched', 'python3', '-m', 'tools.observe_container_cpu', '/system.slice/docker-09e3107acc8f88617f6c1d4be5db51384b999166236c6d54ef6a7ee7afb339e7.scope', '/home/sal/dev/xsim-linux/.cache/evidence/performance/20261117-server-thread-r5/r1-cpu.jsonl', '/home/sal/dev/xsim-linux/.cache/evidence/performance/20261117-server-thread-r5/r1-stop-observers']

2026-11-17T04:37:59Z: r1-launch: exit 0, elapsed 5.485s; receipt r1-launch.json.

## Final paired comparison

|Run|Home s|Tap→list s|Server CPU-s|Main CPU-s|Worker CPU-s|Main >=90% seconds|
|---|---:|---:|---:|---:|---:|---:|
|ab1|215.219|78.295|242.725|149.455|93.262|87.000|
|ab2|193.626|87.237|246.343|151.043|95.311|96.873|
|r1|166.996|78.141|180.388|96.178|84.210|0.000|
|r2|166.251|67.687|181.016|96.434|84.592|0.000|

Means: home 204.423→166.624 (-18.49%); server 244.534→180.702 (-26.10%); main 150.249→96.306 (-35.90%); settings 82.766→72.914 (-11.90%).
Both lifetimes recognitions passed; all3 ready_mask=7 lines present. No new unexpected fatal process;11 iconservicesagent fatal lines each. Two starts total, no retry. Comparison measures both changes together; cannot assign separate wall-time benefit to memcmp. CPU reduction strongly matches removal of repeated credentials. Different host IO histories limit wall-time causality; baseline pair varies21.593s. No acceptance decision or Blocker change.
