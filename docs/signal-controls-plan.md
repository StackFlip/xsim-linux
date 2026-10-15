# Bounded source-owned signal validation plan

This is an unexecuted plan for frozen offline provider `a90bb42c`, independently
reviewed `b84be5dc`. It does not authorize installation or execution. No Apple
program, debugger, interposer or deliberately invalid memory access is part of
these controls. The rejected display audit is outside this work. HID teardown
is neither a prerequisite nor a claimed result.

The review bundle is `.cache/large/native-signal-controls-v4/snapshot.json`; it
supersedes reviewed v3 `c78f7eaa` only in the post-shutdown predicate.
Its `commands-plan.json` contains exact argument arrays for preflight, proposed
installation/startup and all ten single-shot cases. The production provider
snapshot remains unchanged. This bundle contains only the source-owned probes,
Linux metadata/recovery guard, offline build evidence and this plan.

## Ownership and preflight

Only kernel-owned `xsim-native-aux` is proposed. Accepted `xsim-native`,
bootstrap and display containers/prefixes are excluded. The current recorded
auxiliary prefix is `/mnt/DATA/xsim-linux-cache/native-task-special-v27-prefix`,
server3742/start1627192. Authorized read-only v3 preflight confirmed that identity, exact prefix argv, root credentials, caps a82c25fb without SYS_NICE, and RTPRIO63. Recheck them before any later mutation. Before any mutation, capture the planned `docker inspect`,
process/stat/DPREFIX inventory and all ten installed hashes. Require the saved
v27 production identities, no unrelated sessions and the expected mounts.
Record any stopped container or changed server as a preflight discrepancy; do
not silently restart it or use a stale PID. The saved read-only inventory includes persistent host daemons and historical zombies. Those are explicit baseline identities, not evidence that old tasks were reaped. The failed Python and JSON::PP preflights are preserved alongside the successful plain-Perl inventory in `.cache/evidence/native-signal-preflight-v3/`. No provider mutation or signal case ran.

Because three production files change, use one new prefix
`/mnt/DATA/xsim-linux-cache/native-signal-v30-prefix`, overlay
`/mnt/DATA/xsim-linux-cache/ios26-signal-v30-overlay` and data directory
`/mnt/DATA/xsim-linux-cache/native-signal-v30-data`. Reuse them for every case.
The command plan's shutdown is gated on separate authorization and matching
current ownership. Capture the exact old server and all descendant PID/starttime pairs with `gated_transition_identity_capture`. The shutdown command has an internal20-second bound plus3 seconds and an outer25-second bound plus3 seconds. Require exit0 and the separate `gated_post_shutdown_identity` report from `post_shutdown_check`: it compares the full current inventory against the captured complete baseline minus the exact retained old PID/starttime pairs. Every retained old identity, including an owned zombie, must be absent; no old-prefix user may remain; no new identity (live unlabeled helper, orphaned zombie or reused numeric PID with a new starttime) may exist; and no expected survivor may be missing or changed. Historical zombies outside the retained set stay named baseline identities. A timeout, retained identity or any unexpected identity stops before installation and grants no recovery authority; terminating a Docker client is not evidence that its in-container operation ended. Clone only the existing owned overlay, preserving Apple symlinks;
replace its adapter with the frozen platform7 adapter. Install only the frozen
host kernel and host adapter. Hash every companion and all ten final files
against `a90bb42c`; never substitute a mutable build artifact.

The explicit startup command preserves the established real UID0/RTPRIO63
configuration without CAP_SYS_NICE. Capture its actual status/limits and the
new server PID/starttime. Every Darling invocation has explicit DPREFIX.
Startup gets90 seconds plus5 seconds for its wrapper; a failure ends the run.
The truthful nonzero-apptype refusal can expose a startup requirement. Do not
remove that refusal or invent host identity to get past it.

## Cases and claims

The source-owned `run_signal_control_case.py` runs exactly one chosen case.
Its default mode prints the plan and launches nothing; `--execute` remains
unauthorized here. After a reviewed installation, it requires an owner
`native-signal-controls-v4-runtime/session.json` containing container, prefix,
provider_snapshot_sha256, control_snapshot_sha256, interpreter_snapshot_sha256, observed server_pid/server_starttime and a full process baseline. The exact `gated_session_capture` command records them after separately authorized startup and checks actual root/no-SYS_NICE/RTPRIO63. It verifies the frozen manifests, recorded interpreter binary/module/library hashes, all ten installed hashes and the actual server executable hash/starttime/prefix argv before every launch. No placeholder or historical server PID is valid.
The supervisor command for each case is included in commands-plan.json.
Run each case once on host, then platform7, in the recorded order.
Each case has a90-second wrapper limit and a100-second supervisor deadline.
Do not retry failed cases. Platform7 uses the unchanged runtime through the
owned overlay; the probe verifies the original public sigaction image UUID.
The supervisor hashes the actual read-only original libc file and requires the compiled UUID check plus an allowed public dladdr path report. Term/stop guards also require exact file hashes for mapped kernel/adapter images and original platform7 libc. Caught/exec/policy have installed-image and public UUID/path checks; they do not claim an independently sampled in-flight mapping. Record these distinctions alongside exact
probe/snapshot hashes, command, stdout/stderr, duration and outer status.

- `caught` blocks and queues SIGUSR1, then unblocks it twice on the main thread
  and a real pthread. The worker uses public pthread_kill on itself; main uses
  public kill. The handler queries its mask, requiring SIGUSR1 and its requested
  SIGUSR2 action mask while SIGUSR2 was otherwise unblocked. After each return,
  ordinary code verifies the saved mask and continues; pthread_join completes.
  This tests return/restorer behavior without editing a context or return PC.
- `exec` forks an actual child, verifies inherited caught action and blocked
  mask, then execs the same source-owned executable. The exec child verifies
  caught-action reset, ignored-action preservation, blocked-mask preservation
  and unchanged PID. Its parent checks its own state and exact public reaping.
- `policy` requests SETEXEC with apptype0x400, a Task4 action and a close action.
  It requires ENOTSUP45, unchanged PID/output sentinel, still-open parent fd,
  unchanged Task4 and unchanged send urefs. No child or successful exec is accepted for that refusal. The case then performs a separate ordinary zero-policy posix_spawn of the same source-owned image, reaps its exact child, repeats the caught-signal control and creates/queries/destroys a real Mach receive/send right. These are pending functional gates, not daemon policy support.
- `term` creates one default-SIGTERM target plus a sibling in the parent's own
  process group. Parent/sibling install sentinel handlers and explicitly unblock/read back TERM/TSTP/CONT before the barriers. It requires actual
  target wait status15, sibling response with zero signal counters, sibling
  exit/reap0 and unchanged parent counters.
- `stop` sends catchable SIGTSTP to its default-action target. Direct SIGSTOP
  would bypass the changed handler and is not this control. It requires public
  waitpid stopped status for Darwin SIGSTOP17, continued status for Darwin
  SIGCONT19, a real post-continue child response, exit/reap0 and unaffected
  parent/sibling. An unsupported or differently translated wait result is a
  failure to report, not a value to normalize into a pass.

The fixture logs sigaction's returned flags without claiming exact public flag
parity. The known private0x400 exposure remains separate. It requires the
handler and action mask to match, and checks actual thread masks and return.
There is no raw Linux helper inside either probe. All stimulus, handler,
thread, fork/exec and wait operations use public Darwin interfaces.

## Supervision and recovery

The single-case supervisor remains outside the fixture's new process
group. For term/stop, keep stdin open and capture stdout incrementally. At
`group_ready`, run the exact `group` guard command. It records the unique Linux
process mapping the exact frozen probe, requires it to lead its own group and
rejects any other member. The supervisor immediately sends byte `G` only after that command succeeds.

At `isolation_ready`, run `children`. It requires exactly the previously
recorded parent and two direct children, all mapping the frozen probe in that
same group, with no extra group member. It opens pidfds and rechecks their
starttime/group/parent identity. Both guards record Linux SigBlk and reject blocked TERM15, TSTP20 or CONT18 on any member; public reports independently verify Darwin masks. The guard also records Linux SigCgt and requires the relevant caught bit on
all three members, including the target: Linux SIGTERM15 or SIGTSTP20. The
target independently reports public Darwin SIG_DFL for TERM and TSTP. Together
with the installed handler-image hash checks, this distinguishes the intended
redirected-handler path from direct Linux default disposition. The supervisor
immediately sends byte `H` only after that succeeds; this
is the first point at which either test requests a signal. Each fixture release
wait is bounded to10 seconds. Guard commands have a4-second deadline and run
in the same supervisor, without model/tool round trips. A missed gate is a failed case, not a reason to
feed the next byte late.

The external guard is source-owned Linux supervision. Its `/proc` field52 is
Linux process metadata, not a raw wait result. Probe `darwin_wait` lines are
actual public Darwin wait observations and may translate Linux signal numbers.
Outer Docker/Darling/timeout statuses remain separate fields. No inferred wait
status replaces a missing public child result.

On a term/stop failure after identities are recorded, use only that case's
`recover` command. It selects the saved children record when available, opens
pidfds and validates every recorded starttime/group and source image before
sending anything. It sends SIGCONT through those exact handles, then SIGKILL
to the owned children, gives their parent up to4 seconds to reap within a6-second internal deadline, and terminates a
remaining parent through its retained handle. It never sends to zero, a group,
a guessed Darwin PID or a reused Linux PID. Every effect has a persisted intent/result record, and the internal deadline is checked before each effect. Any mismatch or exception stops recovery and preserves partial events. A pending intent is an unknown effect, not successful completion. A guard Docker-client timeout latches unresolved state and prevents further recovery commands or later cases; it does not prove that the in-container process has stopped. The fixture also has bounded positive-child cleanup on ordinary failure paths. Every consumed terminal Darwin wait result and ECHILD immediately retires the stored child ID. Stopped/continued results retain ownership, so cleanup cannot signal an ID already reaped by a failed stopped/continued assertion.

Recovery does not manufacture wait/reaping evidence. Any surviving or zombie
recorded identity makes cleanup unverified. Before launch, compare a full container PID/starttime/executable/cmdline/DPREFIX inventory to the session baseline. After the wrapper exits, require the same identities with no new helper, zombie, changed image or disappeared persistent process. This includes pre-main shell/env/mldr helpers without a probe mapping. Any new survivor is evidence only and does not grant recovery authority. Then stop the experiment on unresolved state.
A failure before the second guard cannot authorize broad group cleanup.
Caught/exec/policy failures use their public cleanup when available; a stuck
unrecorded child ends the experiment and requires a separately scoped owner
recovery decision. No general container stop or kill-all fallback is proposed.

Do not start a subsequent case unless the preceding command has completed,
its exact children were reaped, no test process remains and the same server
PID/starttime still survives. The supervisor holds an exclusive campaign file lock and durably reserves the next exact case before launch. Its session-bound completed-record hashes enforce ordering across invocations. Active/incomplete and failed cases refuse every subsequent case; a crash cannot silently reset the campaign. Missing, duplicate or out-of-order readiness lines also fail. A failed case never starts another case.
There is no all-cases executor. Supervisor ordering/refusal tests mock all
subprocesses and pipe reads; no container is contacted by these tests.
All proposed guard/install/run commands remain pending the v4 delta review and separate authorization.

## Offline evidence

V4 offline validation passes 131 repository tests, recorded in `evidence/validation-v4.json`; v3 recorded 122 in `evidence/validation-v3.json`. No probe runtime result is claimed. The v4 bundle reuses the unchanged v3 probe build; both program hashes are identical. Both Mach-O programs compile and link, and the corrected ownership/mask C functions pass a local mock-syscall executable.
The production snapshot still verifies as `a90bb42c` with4,489 read-only payloads.
Both source-owned Mach-O executables compile and link against the canonical
libSystem install name. Their complete source, compiler commands, dependency
headers and preprocessed inputs are frozen. The guard's tests mock every
pidfd, signal and process observation; no actual signal or process-control
operation runs in those tests. They distinguish stale identity refusal,
unowned group members, exact retained-handle targeting and surviving zombies.

The pinned XNU reference defines public signal numbers in
`bsd/sys/signal.h:105-123` and wait encodings in `bsd/sys/wait.h:122-173`.
Default targeting follows the reviewed `bsd/kern/kern_sig.c:1389-1419` and
`:3061-3092` contract. No signal component result will establish original HID
fault causality, original service shutdown, SpringBoard or any GUI acceptance.

The initial v1 packaging is retained. Historical v2 added the deterministic single-case
supervisor and caught-disposition assertion, and gives executable probe payloads
read-only mode0555. No v1 or v2 probe has been run.


## Interpreter prerequisite and v3 correction scope

The separately authorized interpreter preparation and import/hash-only self-check passed once. Frozen `native-signal-python312-v1/snapshot.json`, SHA `a7a1ff8e7f2d83514c5dd3588975ca70703061993feeb81807cccceecf102931`, retains the exact official Ubuntu3.12.3-1ubuntu0.17 executable package and its preparation records. The package SHA is `d452689b9660845345a4c3e05e4ad82c082d5474e04031b7aa47f1a6d5610a6e`. It was extracted into the kernel cache without package-manager mutation or maintainer scripts. The first packaging attempt found missing documentation symlink targets in the separately installed library package; those documentation links were omitted and the original package retained. No self-check retry occurred.

Every proposed container Python command uses `env PYTHONHOME=/usr PYTHONPATH= PYTHONDONTWRITEBYTECODE=1 /mnt/DATA/xsim-linux-cache/native-signal-python312-v1/root/usr/bin/python3.12 -B -S`. It uses the existing matching `/usr/lib/python3.12` modules and Linux libraries. The interpreter artifact alone does not freeze those existing files: commands-plan.json records and rechecks every loaded module and loader/library hash from the self-check before guards. A further read-only metadata check records the corresponding bytecode cache files or their absence; those identities/presence must also match before invoking guards. No pidfd was opened and no signal or child was created by that self-check.

The independent v2 NO-GO review remains immutable at `bootstrap-signal-controls-review-v2/snapshot.json`, SHA `f10e6eb9a9e1a197083031df5f8344bf9868d93006ad2af7e7329430ac3c8627`. V3 addresses its ownership, masks, cross-invocation latch, identity inventory and bounded procedure findings. Added local controls exercise the actual extracted C ownership/mask functions against mocked syscalls and the Python session/recovery behavior without container actions. Default signal isolation, public waits, stop/continue, fork/exec, zero-policy spawn and post-refusal liveness remain unexecuted acceptance gates.

## V4 post-shutdown predicate correction

The independent v3 review (`bootstrap-signal-controls-review-v3/snapshot.json`)
closed every other v2 finding but returned NO-GO on one predicate: the v3
`gated_post_shutdown_identity` command only refused retained old PID/starttime
pairs or literal old-prefix labels, so a descendant born after capture, or an
unlabeled zombie, could survive shutdown and still yield `shutdown_verified`.
V4 moves the predicate into source-owned `post_shutdown_check` in the guard. It
uses `compare_inventory` semantics over the whole container: expected identities
are the captured baseline minus the exact retained old set. Seven saved-data
controls cover baseline-minus-old success, a new live unlabeled helper, a new
orphaned zombie, a retained old identity, a reused numeric PID with a new
starttime, a changed or disappeared survivor and the kept old-prefix-user check.
The command persists its report as `post-shutdown.json` before asserting. No
probe or supervisor redesign occurred; the probe binaries are the v3 build.
Only the predicate changed; the v4 delta review is pending and nothing has run.
