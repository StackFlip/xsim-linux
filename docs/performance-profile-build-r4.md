# Whole-boot profile and opt-in optimisation experiment

Evidence: `.cache/evidence/performance/20261117-profile-and-build-r4/report.md`.
The brief hash was verified. No acceptance or blocker status changed.

The earlier preparation failure was a propagation operation on an ordinary
runtime alias directory. A fresh preparation reproduced error5005; making the
alias a mountpoint with a self-bind in the owned namespace fixes it. The full
profile repeat passed both recognitions (home207.657s, tap-to-list87.690s).

The whole home interval contains12787 server samples. Credential libc calls
getuid/getpid/getgid account for57.66CPU-s; identified SHA256 only0.410CPU-s.
Unoptimised Darling files outside the server account for about354.47CPU-s,
mostly libsystem_platform277.16s, dyld37.55s and libsystem_kernel30.08s.
Frame-pointer unwinding does not recover hash callers; mapped Mach-O functions
remain unnamed. These are on-CPU estimates, not off-CPU waits or removable cost.

`tools/build_xsim.sh SOURCE OUTPUT --optimize` adds O2 without changing the
default build or adding NDEBUG. It covers Darling C/C++/ObjC flags, host launchd
and the Qt viewer. Existing target-local O0 remains effective in1879 commands;
14739 of15409 commands contain O2. The build uses unchanged ip2/b3 source pins
and therefore lacks the server's loader hash reuse change. The complete build
passed in739.856s; Darling configure/build/install took689s versus559s before.

|Run|Home s|Tap to list s|Server CPU-s|SpringBoard CPU-s|backboardd CPU-s|Busy cores|
|---|---:|---:|---:|---:|---:|---:|
|AB1|215.219|78.295|242.725|143.515|66.485|5.005|
|AB2|193.626|87.237|246.343|146.670|70.902|5.838|
|O1|192.707|78.388|234.832|99.063|41.315|4.547|
|O2|195.031|78.270|235.300|99.056|42.027|4.546|

Both optimized lifetimes pass both recognitions and all three ready_mask=7
checks. Only the known iconservicesagent SIGSEGV recurs (13 and12 exits).
Mean home improves5.16%, less than the21.593s AB pair spread. Mean SpringBoard
CPU drops31.73% and backboardd39.34%. This is an experiment, not default adoption.

Next priorities are the platform-library hotspot, repeated server credential
syscalls, then dyld/emulation cost. Hashing is now a small measured budget.
Exact commands, original-image/provider hashes, complete tables, pressure,
failures, caveats and retained artifacts are in the report. Four controller
starts were used; no owned processes remain running. Other owners and fork
branches were not modified. The temporary host runtime mount was removed.
