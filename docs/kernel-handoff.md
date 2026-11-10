## Status
Blocker: Original UI SETEXEC still requests unsupported Nano/default-role behavior; the earlier v26 WATCHPORTS EPERM remains unexplained.
Evidence: .cache/large/native-task-special-provider-v27c-diagnostic/snapshot.json
Next: Implement the requested daemon policy or refuse it before mutation; actual UI staging remains on hold.

## V27 scoped component handoff

**HOLD for actual UI staging.** The known ignored daemon policy needs a real
backend or truthful rejection before mutation. These completed component
results do not authorize policy-correct runtime use.

Frozen diagnostic/provisional `native-task-special-provider-v27c-diagnostic/snapshot.json`
has SHA-256
`5886e9fb2f4697057dedd278824ef240607f451e80159405d1a98eed8cd08b17`.
All 3,617 read-only payloads pass the shared verifier. Its ten production files
are byte-identical to tested candidate `307c9939` and the recorded installation.
The handoff adds saved evidence and source reviews; it requires no reinstall.

Kernel ownership remains `xsim-native-aux`, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-task-special-v27-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-task-special-v27-overlay`. Recorded server
3742/starttime1627192 has SHA
`9e5c15df65fe2fcc6aaa040ea6582abd9b516d2152c315c28d6a69d46f96eb14`.
Accepted `xsim-native` and the previous v26 prefix remain untouched.

Host and original-libc controls pass real guarded-port Task4 messages,
failed-exec rollback and successful SETEXEC. An independently inspected actual
send-immovable right still returns KERN_INVALID_RIGHT17. Nano-only, role-only
and combined SETEXEC requests return ENOTSUP45 before Task4 mutation or exec.
The narrow setter follows local XNU `osfmk/kern/ipc_tt.c:2043-2049` and
`osfmk/ipc/ipc_policy.c:1083-1085`, which reject immovable send rights without
rejecting a movable send merely because its receive right is immovable.

A genuine signal interruption with no child arrival now returns -EINTR4;
the old server returned false success0. A separate control holds a real fork
child before userspace check-in, delivers a real parent signal and verifies
that the parent does not finish before release. Actual child arrival then
permits WATCHPORTS bind/claim, exec/reexec with five watches and exact reaping.
Five subsequent bounded original-libc exec repetitions pass. These results
verify the corrected wait contract; they do not establish what caused the
initial v26 EPERM. No failure-only tracing variant was built.

The same server passes all 18 regressions and BANK111 created/111 released/zero
live. The integrated ctl control verifies actual RR63, the genuine pthread
outside-QoS state, scheduler restoration, failure wakeup, queue retirement and
both caller/callback fork lifecycles. Actual credentials are root, RTPRIO63,
without CAP_SYS_NICE. UUID, truthful memory errors, WATCHPORTS signal defaults,
failed-exec ownership and fork controls also pass. Repository discovery passed
88 tests. Exact commands, images, provider hashes and retained failed attempts
are indexed by `.cache/evidence/native-task-special-v27/verification.json`.
The all18 and BANK records are in `native-task-special-v27-regression` and
`native-task-special-v27-bank` under the same evidence root.

Composition review `15f46a41`, setter review `1b52550b`, interrupted-wait review
`9d39d449` and the earlier failure review `87f04643` remain in the handoff.
The build keeps the reviewed pthread library and ctl530 implementation together
with the current UUID and memory-error corrections. The v27 source commit
excludes the separate AF_UNIX option; exact tested compiler inputs retain that
inactive option for reproduction. AF_UNIX was disabled in the tested provider.

WATCHPORTS results cover authority and object lifetime under the recorded
scope. They do not establish full daemon-interactive policy. The current
backend leaves the apptype0x400 donor/receiver and main-thread QoS effects
unimplemented and untracked; see local XNU `osfmk/kern/task_policy.c:2086-2098`
and `:2223-2228`. A zero field is not proof of an inherited non-app policy.
Nano/role effects, anonymous/named VM mapping, original UI startup and all four
Simulator acceptance checks remain unimplemented or unverified.

After an automatic review reported possible cybersecurity risk without naming
an operation, no action was retried. The already-launched finite driver wrote
its remaining completion records. Handoff preparation read saved files only
and performed no runtime, debugger, installation or process-control operation.
The rejected operation remains unknown. Preserved setup failures include a
missing container Python before attach and an initial snapshot argument error
before the regression run; neither is the unidentified automatic rejection.

## Previous memory-entry error installation

Kernel-owned `xsim-native-aux` uses explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-memory-entry-errors-v24-prefix` and
the unchanged `ios26-bootsessionuuid-v23-overlay`. Actual server 2211/starttime
1059794 has SHA `d949a86db2e28a05581fb0c5b5be7f5ecbbbdb15c9768493871250a295a38aa8`.
Only that artifact differs from v23b. Frozen provisional handoff `cfbdcf8d`
contains 1,512 read-only payloads and passes shared verification. All ten
production files equal tested diagnostic snapshot `1783b2e2` and the installed
bytes. The measured
public make-entry request and fixed/anywhere map requests return 46, preserve
caller state and all 56,216 source bytes, and allow a subsequent real Mach RPC.
All 88 repository tests and all 18 component regressions pass. BANK ends with
111 values created, 111 released and zero live on that same server. This does not implement memory sharing. See
[memory-entry notes](archive/memory-entry-progress.md).

## Historical boot-session UUID v23 installation

Kernel-owned `xsim-native-aux` previously used explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-bootsessionuuid-v23-prefix` with
`ios26-bootsessionuuid-v23-overlay`, server1510/starttime843805. The previous
v22c server was cleanly shut down and its prefix/snapshot preserved. The
accepted `xsim-native` environment remains untouched.

Frozen `native-bootsessionuuid-provider-v23b-provisional/snapshot.json` has SHA
`061624c3e2f532129d048444f84b58d91575065e504750275978522c5cece582`.
All1,426 read-only payloads verify. Only host/simulator adapters differ from
v22d. The actual Linux boot UUID is shared by public/raw/numeric sysctl paths,
with read-only, buffer/error and fork/exec controls passing against external
kernel authority. All18 regressions pass on one server, BANK111/111/0 and88
repository tests pass. Fresh five-watch spawn remains green. Original UUID query passage now passes in frozen bootstrap capture `9fcd5a6e`; see [UUID progress](archive/bootsessionuuid-progress.md).

Bootstrap independently proved the original v22d five-watch, Task4, main and
logd check-in sequence in frozen capture558ec7f7. That is a bounded original
integration result; it does not establish daemon readiness or any Simulator
acceptance check. The subsequent original UUID trap motivated v23.

## Historical v22d provisional handoff

`native-watchports-provider-v22d-provisional/snapshot.json` has SHA-256
`fe21424851375be7ed0a5a79cfbf7bad61c9ba9bca35397a2a0e21fde3138b4f`.
All 1,290 read-only payloads pass `tools/verify_snapshot.py`. The ten production
files are byte-identical to the tested v22c installation; the new snapshot adds
source reviews, probe sources/binaries, exact command records and validation.
No new kernel prefix is needed. Bootstrap has the provisional handoff for an
independent original replay. Original integration was pending at handoff; the subsequent bounded result is recorded above.

Final admission controls reject adaptive apptype, unsupported spawn flags,
QoS clamp and mixed actions with45 before child creation. A live watched child
with five elements rejects another transaction's bind with EPERM. Every case
preserves parent Task4 and leaves zero pending transactions. The frozen
`validation/native-watchports-v22-runtime/verification.json` indexes all
component results and retained failed attempts.

## Historical WATCHPORTS v22c installation

Only `xsim-native-aux` changed. Use explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-watchports-v22c-prefix` with
`ios26-watchports-v22c-overlay`; server PID88/starttime529184 has not restarted.
Frozen diagnostic candidate `native-watchports-provider-v22c-candidate` has
snapshot SHA `575e57c6e5e5793296f098d010e181c91c6604074846edcb0adcd718028e323b`.
All ten installed production files match, including the host launchd artifact.
The accepted `xsim-native` baseline remains untouched.

Actual retained watches, authenticated child attachment and release on exec,
fork, child exit, port death, replacement and receive-right movement pass their
focused controls. The documented scope disables scheduling promotion exactly
as XNU's `prioritize_launch=0` mode. All18 regression gates pass on the same
server; BANK ends219 created/219 released/0live after a successful111-value
retry. All86 repository tests pass. Original integration and the four Simulator
acceptance checks remain open. Source, fault controls, failed attempts and
build provenance are detailed in [WATCHPORTS progress](archive/watchports-progress.md).

## Historical v20d installation

Only the kernel-owned auxiliary environment changed. Explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-spawn-port-v20d-prefix` uses
`ios26-spawn-port-v20d-overlay`, server PID18311. The provisional snapshot is
`native-spawn-port-provider-v20d-provisional/snapshot.json`, SHA-256
`90c88e47d0cba9a41434280a40d305cecdf66ef8f5812da3a3581f206dd7ca80`.
All 493 read-only payloads pass the shared verifier. Only host adapter
`e3da8ec9` and simulator adapter `387130c4` differ from accepted v19d.

All ten public action/no-action controls, real-right rollback/reference-count
checks, deterministic action/ordinary exclusion, positive parallel ordinary
calls, original callback/manager controls and83 tests pass. All18 gates pass without server restart, and BANK is111 created/111 released/0live.
Independent host context acquisition is blocked in a real Mach RPC before the
original logd replay; integration and final acceptance remain pending. Ordinary spawn with port actions and
unsupported action kinds/selectors return45. Raw external task setters and
fork calls are outside wrapper admission. See
[spawn port action notes](archive/spawn-port-actions-progress.md).

## Current accepted v19d installation

Owned `xsim-native-aux` uses explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-fullpath-v19d-prefix` and
`ios26-fullpath-v19d-overlay`; server PID17264/starttime4423322.
Frozen `native-fullpath-provider-v19d/snapshot.json` has SHA-256
`0f38b35b25616fad5c6556ca8cda50237643bfc184d33ddff300cd70b6ce3f1a`.
All 402 read-only payloads pass the shared verifier. All nine production files
exactly equal provisional snapshot `430c7b9a`: owners already installed on
that set must retain their prefix and bytes. Acceptance adds metadata/evidence
only. Host kernel `fd49fb89`, host adapter `6483f767`, and simulator adapter
`672b6ffb` are the only production changes from v18.

Focused namespace/buffer and real file lifecycle controls, original Mach-send
and PROC callbacks, manager priority/lifetimes, concurrent setup, all18 component
gates and 83 tests pass. BANK is111 created/111 released/0live on the same
server, including the final counter read after the supplementary permission
fixture. Original logd FULLPATH and LC_MAIN pass independently; its subsequent
check-in uses an actual null Task4 port and returns141. Display independently
passes original SFB pixels/fence/cleanup and actual host wait/reaping.

Raw-adapter coverage under real Linux FSUID65534 proves metadata access without
data-read permission and actual search denial. Public BSD wrapper RPC rejects
actual UID/FSUID drops in this environment, so that result is not an
unprivileged original-runtime claim. Guest credential metadata alone does not
prove Linux VFS enforcement. See [full-path notes](archive/fullpath-progress.md).
No scheduler configuration changed. Earlier prefixes remain preserved; their
servers were stopped before each changed provider set was installed in aux.

## Previous accepted v18 installation

Previous prefix, no longer active: `xsim-native-aux`, Linux user `root`, and explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-vanished-v18-prefix`.
Overlay: `/mnt/DATA/xsim-linux-cache/ios26-vanished-v18-overlay`.
Server PID 16211/starttime 4106963 retains SHA `8ee69307`.
No kernel probe or debugger remains active. The accepted `xsim-native`
container was never touched; earlier auxiliary prefixes are preserved.

Accepted frozen snapshot:
`.cache/large/native-vanished-provider-v18/snapshot.json`, SHA-256
`58015e6f23fd7c221a35a0946f463235513e69045f9cb41139ea436cb27e209a`.
All 301 payloads are read-only and pass `tools/verify_snapshot.py`.
All nine production files exactly equal provisional snapshot `1a38b916`.
Owners already using that set should keep their prefix and installed bytes.

Compared with v17c, only host `libxsim_kernel.dylib` (`4eba7f44`) and
simulator `libxsim_kernel_sim.dylib` (`c51c1656`) changed. Server, loader,
dyld, host kernel, pthread/platform and simulator bridge remain unchanged.

## Accepted gate and evidence

Original launchd registered READ with EV_VANISHED, really closed the fd,
then deleted its udata-specific note. The old engine erased the note at
close and returned ENOENT. The adapter now retains a terminal registration
after actual backend detachment, implements disabled/deferred terminal
notification, and preserves identity across descriptor reuse.

Evidence: `.cache/evidence/native-vanished-v18/verification.json`.
All six focused modes, original Mach-send and PROC EXEC/EXIT/wait37/cleanup,
manager priority/lifetimes, concurrent setup, 18 component gates and 83 tests
pass. BANK counts are 111 created, 111 released, zero live. The server remains
the same process. See `docs/vanished-progress.md` for source contracts and
concrete before/after failures.

Bootstrap independently observed original ADD → real close → DELETE now
succeeding without an error receipt in
`.cache/evidence/bootstrap-v18-logd-observer/events.stdout`.
Display independently passed original SFB fence and exact 256-pixel Qt
comparison; frozen capture `display-v18-fence-capture-v1` has SHA `8d91a21b`.
The initial display observer left its host as a SIGTERM zombie. A corrected
owned supervisor subsequently forwarded real TERM and waited for the actual
child (raw status 15); child and supervisor disappeared while the server
survived. Evidence: `.cache/evidence/display-v18-host-reaping-v6`.
The old zombie is preserved; no wait backend patch was justified.

## Remaining boundaries

Original startup is still incomplete. Distinct simultaneous live udata notes
for one ident/filter return unsupported 45; default-queue vanished delivery
and absent-note ADD|DELETE soft deletion are outside this scoped correction.

HID scheduling/adoption remains unresolved. Frozen original capture
`display-v17c-hid-scheduling-capture-v1` (`eb96cd88`) shows unsupported
workloop attribute creation followed by private-root fallback and an
anonymous TSD27 dereference. Darwin RR63 means fixed user-band scheduling,
not numeric Linux realtime RR63. Policy setter statuses are ignored by
original thread creation; Linux EPERM does not justify a new create failure.
The private root deliberately adopts anonymous context. Do not invent a
workloop pointer or redirect it through the named callback.

The numeric scheduler diagnostic in
`.cache/evidence/native-thread-scheduling-v18/interpretation.json` is explicitly
not a Darwin conformance test. No loader or scheduler patch was made.

## Source and observation pointers

Changed sources: `native/workloop.c`, `native/workloop.h`,
`native/workqueue.c`, `native/workloop_vanished_probe.c`.
The simulator adapter’s named entry is `+0x4820`, its actual return is
`+0x4acc`, close wrapper `+0x2ea0`, named close transition `+0x46b0`,
and named callback pointer storage `+0x191d0`. Attest mapped text before
hardware observation; do not reuse offsets from v17c.

Bootstrap is the sole committer on main. Coordinate explicit ready paths and
the PORTING gate row; never push. No Simulator screen or GUI acceptance.
