## Status
Blocker: Original xpcproxy supplies a real SETEXEC Task4 action that the accepted legacy spawn backend ignores.
Evidence: .cache/evidence/native-spawn-port-v20/
Next: Resolve the independent host context RPC hang before accepting the provider or replaying original logd.

## Scoped implementation under test

The accepted v19d provider remains frozen. The kernel owner is testing v20d in
`xsim-native-aux`, with explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-spawn-port-v20d-prefix` and
`ios26-spawn-port-v20d-overlay`. No other owner's installation changed.

The adapter supports SETEXEC actions of type SPECIAL selecting Task4. It copies
and bounds the description, attributes and action array, retains all requested
send rights before mutation, applies ordered actions, and restores the prior
actual Task4 if exec returns an error. Explicit null is supported. Ordinary
spawn with actions, other selectors/types, and DEAD sentinel actions return
unsupported45. No-action spawn retains its original backend and callbacks.

A shared/exclusive admission guard prevents ordinary wrapper calls from seeing
an action transaction's temporary Task4. Ordinary calls may run together;
conflicting calls return EBUSY16. The PID-tagged state lets a fork child discard
inherited admission. This is not a complete XNU exec transaction: raw external
fork and task_set_special_port calls are outside this adapter's guard.

The direct fixture has passed ordered duplicate actions, invalid trailing
rights, real missing-exec errors, prior-right restoration, stable user-reference
counts, and both directions of action/ordinary overlap. A positive parallel
ordinary control also passes: both real backend calls reach the barrier and
return ENOENT, with Task4 and user references unchanged. The first public positive SETEXEC fixture
incorrectly carried an action containing a parent-namespace name across fork;
the adapter returned EINVAL22. The corrected fixture builds that action only
inside the child. The original failing evidence is retained.

Several initial parallel command runs reached the 60-second timeout. A sampled
repeat was in dyld before its first spawn trace. These are not passing controls
or sufficient evidence of a spawn defect. Serial reruns have a bounded
180-second command limit. Ordinary inheritance and positive/null/invalid/failing
SETEXEC controls pass. The ordinary inheritance run took 60.8 seconds. Original
Mach-send, PROC, manager priority/lifetime and concurrent setup controls pass,
as do all 83 repository tests. All ten corrected public modes pass, including ordinary unsupported-action
requests and no-action failure. All18 component gates pass without server restart. BANK passes111 created,
111 released and0live. Independent host context acquisition remains blocked
in a real Mach RPC before the original logd replay, so final acceptance is pending.

## Original evidence

The frozen original capture is
`.cache/large/bootstrap-v19d-port-actions-capture-v1/snapshot.json`, SHA-256
`15d7061ebbd079e4d70232fa2a2eaf6c5f9a295f8032542e355aa815aa6ae2`.
Original xpcproxy calls the public setter with port1799 and selector4, then
passes the raw backend a 184-byte attribute structure, flags0x4040 and a
32-byte action block with one SPECIAL action. The same PID execs original logd.
Independent initializer observation reads actual Task4 successfully as null.
The implementation changes the backend action handling, not the Apple files or
the user-space bootstrap_port global.

The original capture's `logd-live.json` records xpcproxy PID3581, starttime4564452,
parent3443, namespace PID432 and one thread at initial attach. The setter and
raw backend events name thread3581. This is an observed single-thread context,
not proof of atomicity against every possible task operation.
