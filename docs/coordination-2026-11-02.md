# Coordination, 2026-11-02
Display listener and corrected IOSurface allocator are installed on the display owner.
Backboardd publishes 1170x2532 geometry and completes startup in retained R32 evidence.
SpringBoard reaches LaunchServices mapdb, reports Cocoa 4097, and enumerates zero apps.
Bootstrap retains an lsd main-thread receive lasting about 380 seconds until shutdown.
This dispatch is static research by OpenAI gpt-6.1-sol: no container, original, or observer.
Decompile CoreServices registration and mapdb handlers plus Foundation transport errors before the next run.
Retained lsd logs show registration returned -43 before extension points and install-journal handling; the receive may be the normal main run loop.
Next is one bootstrap-owned run joining the registration return, receive stack/port, and a real mapdb request; the shared-defect hypothesis remains unproved.
Evidence: `.cache/evidence/bootstrap-lsd-mapdb-static-20261102-r1/report.md`; no Blocker, gate, metrics, acceptance, or provider changes.
Static cfprefsd research by OpenAI gpt-6.1-sol identifies lsd's AppleLanguages read and decompiles its user-daemon refresh/reply path.
Retained logs show send to the cfprefsd task and kqueue copyout; unload returns Mach0/92 bytes after peer death, with reply content still unknown.
Working hypothesis: post-copyout dispatch stalls; handler lock/file blocking and lost reply delivery remain alternatives, and October28 is not a proved shared mechanism.
Next: one qualified bootstrap-owned request/handleMessage/source/reply capture plus lsd's post-receive bytes, using the static report's authenticated sites and arguments.
Evidence: `.cache/evidence/bootstrap-cfprefsd-reply-static-20261102-r1/report.md`; no live run, observer, Blocker, gate, metrics, acceptance or provider change.

## Shutdown handoff, 2026-11-02 early morning (Claude Fable 5.1)

The user shut the laptop down. The display and bootstrap containers were
stopped cleanly; the cancelled bootstrap child (cfprefsd handler
measurement, brief in the T3 thread of 2026-11-02) left four untracked files
of known Codex gpt-6.1-sol provenance, not staged and not verified:
`tools/measure_bootstrap_cfprefsd.py`, `tools/decode_bootstrap_xpc_wire.py`,
`tests/test_bootstrap_cfprefsd_measurement.py`, `tests/test_bootstrap_xpc_wire.py`.
Tomorrow's first step: run those two tests offline; if they pass and the
observer meets rule 10, re-dispatch the same brief (one run on xsim-bootstrap:
does cfprefsd enter the handler for lsd's AppleLanguages read; if the message
is queued and the dispatch source never fires, hand to the kernel owner as a
kevent/workloop question). After a reboot run `tools/recover_environment.sh
--host-only`, then `--container <owner>` per dispatched owner; MacVM must be
plugged in, the Expansion drive is no longer needed.

Chain state: listener and padding allocator installed in the display
lifecycle (991a443, d3d3017); backboardd publishes 1170x2532 (caf3e00);
SpringBoard stops at lsd mapdb 4097 because lsd waits 397 s on cfprefsd for
AppleLanguages (3b79b44, b33fbcc). Three Blocker-line moves on the display
chain and one on bootstrap since the round-discipline rules (edccfc4).

## Bootstrap cfprefsd handler gate, 2026-11-02 (OpenAI gpt-6.1-sol)

Outcome (b): original user-cfprefsd enters lsd's preferences handler and remains
in current-directory/stat conversion through repeated credential RPCs; callback
delivery is observed, and no matching reply is observed. Two passive stacks
48.491s apart agree. One original lifecycle, preceded by two pre-original
mount refusals; pre-shutdown artifacts are preserved separately. Next is kernel
analysis of the measured current-directory/stat loop, not a kevent repair.
Evidence: `.cache/evidence/bootstrap-cfprefsd-handler-measured-20261102-r1/report.md`.
No metrics or acceptance changes; restoration and validation are in the report.

## Kernel cwd device comparison (OpenAI gpt-6.1-sol)

Retained original user-cfprefsd stacks prove libc compares mapped fstat device 3
with raw fstatat64 device 85 while scanning different cache entries. The one
measured authored native control returns the identical cwd in 3.026 ms; two
pre-main refusals and the owned read-only runtime repair are retained.
Proposed coherent stat-family bridge diff is offline only; bootstrap receives
a frozen qualified provider in a later round. No metrics or acceptance change.
Evidence: `.cache/evidence/native-kernel-cfprefsd-getcwd-20261102-r1/report.md`.

## Kernel stat-family handoff

Frozen `.cache/large/native-stat-family-device-v1/snapshot` has snapshot.json
SHA256 `66527e47a87c62b2dd9e9225daa41e5db7330862d6fb072a135c413aa220d9af`.
Bootstrap's installation mappings/hashes are in installation-receipt.json;
receive only within its own guarded composition. Native's single authored probe
returns the exact cfprefsd cwd with st_dev3/3;279 syscalls miss the tens target.
Original cfprefsd receiving is pending. Evidence:
`.cache/evidence/native-kernel-stat-family-device-20261102-r2/report.md`.

Bootstrap stat-family receiving, OpenAI gpt-6.1-sol, 2026-11-02: frozen66527e47
passes1267 payload/mode checks on new owned bsfr2p/composition3189a8dd.
Original user-cfprefsd sends the matching reply; lsd consumes the identical
1284-byte preferences body in2.696s/Mach0, then bundle registration returns-43
for MobileCoreTypes.bundle. Mapdb activation and SpringBoard4097 clearance
remain unproved. Next decompile the registration failure before another run.
Evidence: `.cache/evidence/bootstrap-stat-family-receiving-20261102-r2/report.md`.

Bootstrap bundle-node investigation, OpenAI gpt-6.1-sol, 2026-11-02: outcome(c).
Original lsd's mount enumeration hits statx-13 on the exposed host analysis
FUSE mount; NSURLVolumeURLKey then fails with Cocoa4, converted to-43. An owned
read-only cover in bsfr2p's private server namespace clears the volume-ID/URL
failures, and the sole post-repair lifecycle returns-10817 after
_LSRegisterBundleNode. The cover reverses; frozen providers are unchanged and
accepted owner/Mach/bridge restoration passes. Next statically identify the
new-10817 producer before another lifecycle. No mapdb, metrics or GUI clear.
Evidence: `.cache/evidence/bootstrap-lsd-bundle-node-20261102-r3/report.md`.

Bootstrap registration-stage capture, OpenAI gpt-6.1-sol, 2026-11-02: outcome (b).
Original lsd passes canonical and real-path stages, then Sandbox call 2 for
file-read-data returns raw -78 through dserver_rpc_sandbox, public -1 and helper
false. NULL bundle/data reach the known -10817 rejection; CFBundle creation and
the bundle's Info.plist read are not reached. The kernel handoff records the exact
request for separate backend qualification and a frozen provider. Three attempts are
preserved; providers/prefix and the Blocker line are unchanged. No metrics or
acceptance change. Evidence:
`.cache/evidence/bootstrap-lsd-registration-stage-20261102-r4/report.md`.

Kernel Sandbox read handoff, OpenAI gpt-6.1-sol: original lsd's retained
delegation/query results establish NONE; self file-read-data passes on the
native component, with UNKNOWN/foreign/unaligned45 and unsupported78 preserved.
Frozen `.cache/large/native-sandbox-file-read-v84/snapshot-r2` has snapshot.json
SHA256 `1c4859bba3ae1e97c1cc732b5d490380258a6f2d8ae006a6745cc7e06b20e734`.
Bootstrap receives only its server delta using the sealed installation receipt,
then measures the original read/CFBundle/registration chain in its own prefix.
Evidence: `.cache/evidence/native-sandbox-file-read-20261102-r3/report.md`;
no original replay, Blocker change, metrics or acceptance claim.

Bootstrap v84 receiving R5, OpenAI gpt-6.1-sol: incoming1c4859bb ACCEPT,
server-only composition68103aa7/new bsv84p. Original lsd Sandbox0, nonnull
bundle/data and dictionary type18/18 advance past R4; the next measured wait
is _xpc_look_up_endpoint through _os_trace_diagnosticd_pipe during UT type
registration. Registration return and mapdb listener remain unproved; no
"original lsd registers a bundle" gate pass or metrics update. Six jobs cannot
launch SpringBoard and none is added. Evidence:
`.cache/evidence/bootstrap-sandbox-v84-receiving-20261102-r5/report.md`.

Bootstrap diagnosticd R6, OpenAI gpt-6.1-sol: outcome(d). Two original lsd
CSStore::extend routine804 lookups complete in0.341/0.346s with Mach0/API3.
Original launchd_sim receives each, takes the missing-endpoint path and sends
error3/status0; both staged six-job domains omit diagnosticd. No job repair or
kernel failure is assigned, and R5's indefinite receive remains unexplained.
Lsd now reaches localized-string prewarming; bundle registration has no observed
return before the event bound. Four original lifecycles (three replays) retain
all observer failures; final six-test qualification and independent restoration
pass. No registration/mapdb/metric/acceptance clearance. Evidence:
`.cache/evidence/bootstrap-diagnosticd-lookup-20261102-r6/report.md`.


## Bootstrap registration cost (OpenAI gpt-6.1-sol)

A valid386.6s sample puts diagnostic logging in96.9% of lsd main-thread stacks;
48,001 main-thread Mach RPCs average7.455ms at124.2/s. Bootstrap should test
streaming configuration first. The600s/full counter join remains incomplete:
all three replays return before prewarm and inherit observer-created tracefs
mounts absent from the slow run. Those mounts are removed; no further replay,
provider change, gate clearance or metrics edit. Full receipts and limits:
`.cache/evidence/bootstrap-lsd-registration-profile-20261102-r7/report.md`.


Bootstrap direct stderr, OpenAI gpt-6.1-sol: on unchanged68103aa7/bsv84p,
original lsd registers MobileCoreTypes.bundle in491.238582s/return0, activates
com.apple.lsd.mapdb and reaches its runloop. The component gate passes.
Next original failure is ManagedSettings.framework declaring-framework lookup
ENOENT; later catalog scans report Applications ENOTDIR and getattrlistbulk45.
OS_ACTIVITY_DT_MODE is removed and stderr works, but diagnostic streaming still
appears in periodic stacks; no logging-cost elimination or speedup is claimed.
Two originals and two preflight refusals are retained; the successful capture's
early-stop observer contract fails, with its fix tested offline. No metrics or
GUI claim. Evidence: `.cache/evidence/bootstrap-diagnostic-mode-removal-20261102-r8/report.md`.


Bootstrap stream selection, OpenAI gpt-6.1-sol: original libtrace's deliberate
mask0x0b/control7 fallback selects streaming; live debug stream1 has no activity
flags and already has a cached pipe. Fix(c) stages original diagnosticd on
unchanged68103aa7/bsv84p, composition1ffe9403. Original lsd registers CoreTypes
in239.610s/return0 versus491.239s; pipe samples0/48, stream samples46/48 remain
the cost. One bundle registers in20minutes from parent load; diagnosticd stays
alive and the observer detaches cleanly. ManagedSettings exists on the DMG,
so its recurring absolute-path ENOENT is not an image omission. Independent
restoration passes; validation receipts and limits are in
`.cache/evidence/bootstrap-log-stream-selection-20261102-r9/report.md`.
No metrics, provider, prefix, mapdb-client or GUI acceptance change.


## Bootstrap diagnosticd filter directory (OpenAI gpt-6.1-sol)

Original diagnosticd's startup self-client now writes its own 62-byte filter after
bootstrap creates the missing Logging directory (mkstemp 14, rename 0). Original
lsd reads mask 9/control 7 and registers MobileCoreTypes.bundle in 8.755426 s,
versus 239.610427 s; stream samples fall 46/48 to 0/2. The next traced failure is
openat 257/raw -2 on prefix-rooted System/Library/Frameworks/ManagedSettings.framework,
although the unchanged runtime contains it. Next is bootstrap absolute-path
routing. One bundle registers in1200s; both observers and independent restoration
pass. Validation receipts: `.cache/evidence/bootstrap-diagnosticd-filter-20261102-r10/report.md`.
Seven original jobs, providers and prefix are unchanged; no metrics or GUI claim.

Bootstrap SpringBoard staging, OpenAI gpt-6.1-sol: ManagedSettings ENOENT is
tolerated; fresh decompilation and R10's idle runloop invalidate the proposed
path blocker, so no framework fix is made. Original SpringBoard on bsv84p/
68103aa7 reaches shell initialization, then fails to find the main CADisplay
after CARenderServer unknown-service lookups, before any mapdb request is
observed. Composition c03d5650 adds only the original SpringBoard job. Mapdb
serving and4097 clearance remain unproved; no lsd-ready snapshot is made.
One lifecycle/no replay; debugger refusal, offline correction and independent
owner restoration are retained. Next requires the display owner's real display
prerequisite. Evidence:
`.cache/evidence/bootstrap-springboard-mapdb-20261102-r11/report.md`.


Display v84 receiving, OpenAI gpt-6.1-sol (completed November 3): both frozen
snapshots pass; four lifecycles retain every failed staging/observer attempt.
Covering both private host FUSE aliases makes original lsd registration return0;
SpringBoard lookup0 and lsd accept1/handler entry are measured. A retained server
store reply has one dead port descriptor, 652 bytes and Mach send0, while
SpringBoard still reports4097/zero apps. Mapdb serving and GUI remain unproved;
client transport bytes and SpringBoard CA commit remain unmeasured. Next is the
store memory-right/decoder boundary with the corrected observer, not another
lsd-start claim. Display alone is restored cold after clearing its debugger
helper zombies; full2226/focused/staged validation is recorded in
`.cache/evidence/display-lsd-mapdb-served-20261102-r1/report.md`. No metrics change.
