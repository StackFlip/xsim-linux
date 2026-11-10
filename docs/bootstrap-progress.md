## Status
Blocker: Original systemstatusd now starts and runs (spawn error 45 cleared on the role-2 provider) and its publisher lookup succeeds; in bootstrap's graph, which has no display host services, original SpringBoard's CARenderServer lookup returns 0x44e and FBDisplayManager finds no main CADisplay, so the next measurement belongs to display.
Evidence: `.cache/evidence/bootstrap-systemstatusd-role2-20261108-r3/report.md`.
Next: Kernel composes display's provider lineage (02168691) with the role-2 spawn adapters; display stages the original systemstatusd job and measures SpringBoard's SystemStatus exchange and next stop.





History before November 8: [archive](archive/bootstrap-progress-before-2026-11-08.md).

## Offline: iconservicesagent SIGSEGV location not retained, 2026-11-09

Evidence `.cache/evidence/bootstrap-iconservices-segv-20261109-r3/report.md`
(OpenAI gpt-6.1-sol, commit d1980d42). In display r7, original iconservicesagent
(e4dc8a60…) ran four times in user/1000. Three runs exited with SIGSEGV after
46, 85 and 180 s; the fourth was terminated at shutdown.

No crash report, core file, fault PC or backtrace was retained:
- DiagnosticReports is empty in both device-data snapshots;
- five directories were unreadable without sudo.

Each crash follows server warnings `proc_get_effective_thread_policy:
unimplemented flavor` from the agent's threads, but causation is unproved.
SpringBoard's NSCocoaErrorDomain 4097 failures coincide with each exit.

A signals-only capture is designed and qualified (4 tests). It is held until
the minute-timer fix is measured, because icons are off the goal path for
check 4.

## Offline: IconServices job staged and frozen; account and error 98 traced, 2026-11-09

Evidence `.cache/evidence/bootstrap-iconservices-stage-20261109-r2/report.md`
(OpenAI gpt-6.1-sol, commit d41bc07a: `tools/stage_iconservices.py` and its test).
This is offline: no container, install or live run.

Staging. The frozen configuration
`/mnt/DATA/xsim-linux-cache/bootstrap-iconservices-stage-20261109-r2/configuration-final`
(snapshot.json SHA 50fde17d…) adds only the original iconservicesagent plist,
as a relative symlink, to the daemon `configuration/jobs`. Both r4 stages
import into the same launchd_sim namespace. Display relocates it into its next
composition.

Account. `_iconservices` is in neither the prefix's account files nor the
runtime, and no Apple UID was found, so none is invented. Earlier mobile-user
jobs (WidgetRenderer's generated job, the sleep plist) reach spawn without a
mobile record, so whether launchd_sim resolves UserName at all is to be
measured live, not assumed.

Error 98. In the original ContainerManagerCommon (35f7b08f…) client
constructor, 98 can come from a null CS_OPS_IDENTITY (csops op 11, at 0x375c
and 0x4d12) before any group policy runs. For any process other than the
load-validated lsd and installd, the backend truthfully returns EINVAL
without CS_VALID. Kernel is preparing real SpringBoard identity (kernel r1,
2026-11-09).

The full suite passed: 2,826 tests, 41 skipped. It ran for 53 minutes and
held up display's live gate meanwhile. Offline workers now run focused tests
only.

## Offline: SpringBoard's missing services in display r4, 2026-11-09

Evidence `.cache/evidence/bootstrap-iconservices-absent-20261109-r1/report.md`
(OpenAI gpt-6.1-sol). This is offline preparation, with no container or prefix
touched. Display r4 stages only nine base jobs, plus runningboardd, backboardd
and SpringBoard. SpringBoard's log has 44 failed lookup names. 34 of them map
to original RuntimeRoot plists, all absent from both job sets; 10 have no stock
plist owner.

The gray placeholder icons follow two failures:
- The `com.apple.iconservices` lookup returns error 3, because the original
  iconservicesagent job (SHA e4dc8a60…) is not staged.
- A separate container query for `systemgroup.com.apple.lsd.iconscache`
  returns NOT_CODESIGNED (98).

The "Waiting..." widgets follow a different failure: runningboardd's generated
WidgetRenderer job (SystemApp, InitialTaskRole 1) fails to spawn with error 45.
Locationd and sleepd are also unstaged, but their effect on the screen is
unproved.

Next: bootstrap prepares the iconservicesagent staging and the account and
NOT_CODESIGNED analysis offline (r2). Kernel finds the WidgetRenderer branch
that returns 45 offline.

## Original systemstatusd runs on the role-2 provider, 2026-11-08

Evidence `.cache/evidence/bootstrap-systemstatusd-role2-20261108-r3/report.md`
(OpenAI gpt-6.1-sol; commit `7ba0922d`). New prefix `bsr8p` on kernel provider
`e7eadcbb…`, with the original systemstatusd plist staged as before. At
07:45:20 UTC launchd_sim logs `xpcproxy_sim spawned with pid 101` (SPAWNED
code 0); at 07:46:08 it logs `Successfully spawned systemstatusd[101]`. A stack
sample shows original systemstatusd in its NSRunLoop after main initialisation.
Main is at 0x10000127b; `STLocalStatusServer init` resumes the publisher
NSXPCListener. A child of launchd looks up `com.apple.systemstatus.publisher`
while the daemon runs: `lookup=0 port=2307`. No SystemStatus protocol reply
is captured. Regression: fresh seeding at 07:50:32 and SpringBoard registration
`5:4:2:1` at 08:01:55. In this bootstrap graph SpringBoard then logs
CARenderServer lookup 0x44e and FBDisplayManager "failed to find the main
CADisplay". Bootstrap has no backboardd/CARenderServer host services, so this
is a composition gap rather than a new obstacle. One replay was unnecessary
because a case-sensitive search missed the bundle ID.

## systemstatusd's spawn request captured: App, role 2, three watch ports, 2026-11-08

Evidence `.cache/evidence/bootstrap-systemstatusd-spawn-20261108-r2/report.md`
(OpenAI gpt-6.1-sol; commit `cbe1f581`). New prefix `bss8p` on kernel provider
`1ecc5f77…` (App watch-port admission), composition
`bootstrap-systemstatusd-spawn-20261108-r2/prepared` with
`Bootstrap.SimulatorRuntimeRoot` aligned to its own overlay. At 06:35:40 UTC
original launchd_sim still logs `trampoline spawn failed: 45` and retries
every ten seconds. The qualified spawn observer captured two retries, each
returning -45 on the same thread. Each requests flags 0x400c, App 0x100,
`darwin_role` 2 (PRIO_DARWIN_ROLE_UI, XNU
`bsd/sys/resource_private.h:148`), QoS clamp 0, three file actions and three
watch-port actions. `native/spawn_ports.c:218-224` rejects any nonzero
`darwin_role` in the watched branch. That attribution is inferred from source
and matches both measured returns. The adapter's diagnostic line was not
seen: it writes to the caller's Linux fd 2, which in launchd is an eventpoll
descriptor. No systemstatusd mapped; lsd and SpringBoard progress were not
re-measured in this run.

## SystemStatus publisher registered; systemstatusd spawn fails with 45, 2026-11-08

Evidence `.cache/evidence/bootstrap-systemstatusd-20261108-r1/report.md`
(OpenAI gpt-6-astra; commit `c05fe947`). Offline: the Simulator's
`_os_variant_has_factory_content` (libsystem_darwin 0x125a) always returns 0,
and `SystemStatus/EmbeddedDaemon` is FeatureComplete in the runtime's
FeatureFlags with no override, so the normal `com.apple.systemstatusd.plist` is
the one the original conditions select. SystemStatus's error block (0x48c60)
calls resend straight back into the synchronous proxy with no retry limit.
`regenerate_runtime_service(..., original_symlink=True)` stages the original
plist byte-for-byte through a relative symlink (an absolute link gives ENOENT
inside the Darwin namespace). Live on bsa7p (provider 06ff37a1), three
original-parent runs: the publisher lookup succeeds (`lookup=0 port=3075`);
an explicit start makes launchd log `trampoline spawn failed: 45: Operation not
supported` for user/1000/com.apple.systemstatusd at 04:38:14 UTC and retry
every ten seconds; no systemstatusd is mapped. Launchd's
`SimulatorRuntimeRoot` still names the 10-30 overlay while the manifest and
`Child.SIMULATOR_ROOT` name the 11-07 one; that xpcproxy_sim exists with the
original hash, so the stale root is not shown to cause 45. A probe given
stdout/stderr fileports also failed at xpcproxy_sim's posix_spawn with 45
(separate). Display handoff: stage the same original plist with
`regenerate_runtime_service`, link relative to the final jobs directory, keep
`Bootstrap.SimulatorRuntimeRoot` aligned with the composition's overlay.

## lsd's system apps: display registration fails, bootstrap's succeeds, 2026-11-08

Evidence `.cache/evidence/bootstrap-lsd-system-apps-20261107-r1/report.md`
(OpenAI gpt-6-astra). Offline: lsd's builder scans
`$IPHONE_SIMULATOR_ROOT/Applications` and `System/Library/CoreServices` through
InstalledContentLibrary's `MIFilesystemScanner` (getattrlistbulk via
`TraverseDirectory`), not installd's containers. Each app goes through
`_registerApplicationWithDictionary` (CoreServices 0x42518), which fails on the
first of `_FSNodeCreateWithURL`, `_LSContextInit` or
`_LSFindOrRegisterBundleNode`; the TransactionLog's last field is that success
flag, and "registered app bundle" prints either way. Display's saved stores
hold zero Bundle records (structural unit count). Display's log shows
SpringBoard `5:4:2:0` (failed) and 374 `createVolumeURL: no mountpoint for
path: (null)` lines; bootstrap's logs show `5:4:2:1` and none. Display's
Applications bind targets the 11-03 overlay, so its Applications scan finds 0
apps (staging defect in `tools/measure_display_mapdb.py`). Live on bsa7p
(provider 06ff37a1): with a working layout lsd records 129 successful app
registrations; a matched control with the same stale bind reproduces
"Scanned 0 apps" yet registers all 16 CoreServices apps, SpringBoard
included. The stale bind alone does not explain display's failed SpringBoard
registration. The lifecycle allowlist in `tools/measure_containermanager_fate.py`
gains two genuine prior-receipt pins.

