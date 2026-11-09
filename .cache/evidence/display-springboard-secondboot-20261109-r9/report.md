# Migrated-data second boot: five home-screen minute callbacks complete

One live attempt on the unchanged r8 provider set reaches home content and completes five subsequent minute boundaries. Every selected boundary has CF delivery, `_onMachTimer`, `_updateTimeItemsWithDate:`, a successful re-arm, a new SFB presentation, and advancing clock text. The first startup timer is delayed **497.761 s**; its cause remains unresolved. This report makes no Simulator, GUI or acceptance claim. No input was sent.

Brief SHA-256: `0b6d8120374779f7734ac39a46d5c7a4ccb516941c6033c0162494d45567f257`.
Model: OpenAI `gpt-6.1-sol`, high reasoning.

## Composition and data

`large` links to `/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r9`.
The reused prefix is `/mnt/DATA/xsim-linux-cache/display-recorder-r8-prefix`.
No new prefix was created. The three unchanged frozen inputs are:

- Kernel `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b`, 773 payloads.
- Display `6a2b15f706b2c7ecee7b8f97d648ae16e451023bae9be3a05e531388d0bef48f`, 92 payloads.
- IconServices configuration `50fde17db63eac430435fde88175034998451599e832db5b66103a91062101e1`, 17 payloads.

`frozen-snapshot-verification.json` verifies every payload and frozen regular-file permissions in the receiving namespace. The lifecycle's `large/candidate-installed.*` records the installed set. Both timer adapters are included; the previously removed host adapter was restored from the frozen snapshot before launch.

`tools/prepare_display_secondboot.py` reflink-copied both device trees from r8's `data-snapshots/shutdown`. It relocated only our generated configuration, shell paths and overlay links. The relative `ui-device/data -> ../device/data` link needed no repair. The snapshot was never booted or edited. `data-copy-verify.json` proves all 724 device files/links match before launch; `snapshot-pristine.json` proves the original snapshot still matches afterward.

Five copied files contain the r8 tree name: Safari's `com.apple.mobilesafari.plist`, FrontBoard's `applicationState.db-wal`, `mobile_installation.log.0`, and both `SystemDataOnly-com.apple.LaunchServices-20971544-v2.csstore` and `com.apple.LaunchServices-20971544-v2.csstore`. Their Apple-written content was preserved. No Apple file was modified, patched or re-signed. Generated runtime paths in the new SpringBoard log name r9.

## Timing and second boot

The lifecycle began at **14:42:37.239 UTC**, Unix `1794235357.2386165`. Timing below uses this launch origin, not the later passive-observer origin:

| Event | Time after launch | Evidence |
| --- | ---: | --- |
| SpringBoard process birth | 127.086 s | PID 8135/start ticks 19741972; HZ=100 and measured host wall/monotonic pair |
| Original SpringBoard image authenticated | 172.948 s | `large/original-8135-19741972.json` |
| `checkIn(first)` begins, waits for migration | 395.203 s | SpringBoard log 14:49:12.442 |
| `FBSServiceMilestoneDataMigrationCompleted` | 474.433 s | SpringBoard log 14:50:31.672 |
| First recognized home content | 1111.109 s | controller receipt: 15:01:08.347 |
| Five-boundary stop requested | 1408.170 s | `large/minute-boundaries.json`: 15:06:05.409 |
| Controller completed | 1428.989 s | `large/launcher-result.json`, exit 0 |

The passive observer reports migration at 462.634 seconds relative to its own later start. This is the source of the approximately 463-second progress update; the launch-relative value is 474.433 seconds. Home recognition precedes the progress poll at 15:02:09; the actual measured boundaries are **15:02 through 15:06**.

Original datamigrator **did run**: `processes-during-migration.json` records PID 8635 and its original runtime path. No long migration-wrapper/plugin pass is established by this capture. The process snapshot is not continuous process-exec tracing, so it cannot prove that no short-lived plugin ran or give datamigrator's exact exit status. What is proved is the migration barrier completing in 7.91 minutes instead of r8's roughly 77 minutes, followed by the original SpringBoard continuation. This does not reproduce v83's 36.7-second SpringBoard spawn.

## Timer chain and presentations

All seven arms use port **215835**, flags **3**, leeway **0**; all seven raw returns are **0**. `timer-events.json` retains exact register values, deadlines, identities and timestamps. `summary.json` retains callback lateness and the first overdue wait samples.

The first arm is at **14:52:29.390**, deadline `197915361578066`, calibrated to **14:52:59.966666 UTC**. CF first delivers at **15:01:17.727**, **497.761 s late**, then calls the handler, updates time items and re-arms. The initial home image (`000014-10-periodic.png`) visibly still says **2:52**. Thus successful arm did not produce timely startup delivery.

| Boundary UTC | CF delivery UTC | Lateness | `_onMachTimer` UTC | Time-item update UTC | Re-arm return UTC / result | Clock text | SFB presentations in minute |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| 15:02 | 15:02:01.853 | 1.886 s | 15:02:01.954 | 15:02:03.291 | 15:02:03.851 / 0 | 3:02 | 1 |
| 15:03 | 15:03:01.605 | 1.638 s | 15:03:01.688 | 15:03:02.321 | 15:03:03.071 / 0 | 3:03 | 1 |
| 15:04 | 15:04:01.249 | 1.283 s | 15:04:01.343 | 15:04:02.495 | 15:04:02.766 / 0 | 3:04 | 1 |
| 15:05 | 15:05:02.087 | 2.120 s | 15:05:02.144 | 15:05:03.421 | 15:05:03.876 / 0 | 3:05 | 1 |
| 15:06 | 15:06:02.212 | 2.245 s | 15:06:02.254 | 15:06:02.982 | 15:06:03.243 / 0 | 3:06 | 1 |

The re-arms target the following minute; the final deadline is `198755361578160` (15:07), beyond the requested stop. The complete pre-boundary arms and return pairs are in `timer-events.json`. Lateness is the observed CF-entry monotonic time minus the armed deadline on the sampled 1/1 timebase, with continuous base zero. It includes observer/scheduling overhead and is not a measurement of kernel expiration time.

The qualified observer samples every two seconds. Its first samples after the startup deadline are at **+0.726**, **+2.706**, and **+4.704 s**, all with the main thread in Linux **recvmsg, fd 1023**; register values and caller chains are retained in `summary.json`. Expiration and queue occupancy remain unmeasured. The r7 queue reader was skipped because its failed C++ type lookup was not repaired and qualified offline; it was not attached again.

There are **17** successful SFB transfers, **20** saved image/window pairs, and changing payloads across all five measured home minutes. `presentations-per-minute.json` counts producer timestamps using the sampled clock pair, not PNG-save times. Counts: 14:49=3, 14:50=2, 15:00=4, 15:01=3, then one each in 15:02–15:06. All other covered minutes have zero. `ocr-*.json` records commands, exit codes and text for the final images; images 15–19 show 3:02–3:06, and final image 20 retains 3:06. Icons remain placeholders. No app was opened and no input was attempted.

The selected functions were reviewed before launch using the prior Ghidra/LLVM decompilation in `../display-springboard-clock-mechanism-20261109-r1/report.md`: Foundation 0x1f666 arm, 0x1f5c6 CF delivery, 0xce49c handler, and SpringBoard 0xacb6c3 update. Read-only XNU reference `/home/sal/repo/apple-oss-distributions/xnu`, tag `xnu-12377.1.9`, `osfmk/kern/mk_timer.c:143-184` separates expiration/message send from the arm path at `:246-304`. The delayed CF callback alone does not locate the delay in either path.

## Qualification, identity and cleanup

`outer-launch.json` records the exact detached **setsid nohup** command and environment, including desktop **:1**. Both gates passed: no unittest/measure/observe match, 1-minute load **1.255**, and more than 280 GiB free. `qualified-launch.json` records **5 tests, zero skips**, including synthetic SIGRTMIN+1, breakpoint trap, and final fault, before any original attach. Initial preparation qualification passed **6 tests**. `focused-final.json` records **8 tests**, zero failures/errors/skips. No full-suite result is claimed.

Original identities:
- SpringBoard PID 8135/start 19741972: `e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.
- backboardd PID 8134/start 19741914: `f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f`.
- The two observed frameworks are freshly hash-checked in `original-image-hashes.json`: Foundation `3d8425581b237f5adcc91cf6a2981d7fff170e6b3ad7c4a2dbe4e764f3e06cae`, SpringBoard `388caface0971705884317126bcfe088da9be8bad013482c18a507afc9dfd32a`.
- The same receipt records the original datamigrator and launchd_sim hashes. Original DMG SHA is inherited, not rehashed: `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

The observer's process exit is 0, but its final structured result is `observer-error: Couldn't get registers: No such process.` during shutdown; do not call it a clean observer completion. All six callbacks and their following successful arms predate shutdown. Managed-service removal commands reported errors while the lifecycle stopped. The final independent census (`final-census.json`) contains only init, the read-only mount and the census itself: no server, original, debugger or zombie survives. No container restart was needed. Accepted providers were restored, then the extra r8 host timer adapter was hash-checked and removed (`remove-added-host-adapter.json`). The reused prefix and overlay remain retained. New migration-complete and shutdown snapshots are under `large/data-snapshots/`.

`large/scan-server.json` scans only bytes 29777355704–30625792833: 6,835,813 appended lines, zero pending-call-overwrite/termination diagnostics. It does not attribute the startup timer delay. The r8 log prefix was not rescanned as current evidence.

## Commits and proposed Status

Preparation commit: `e9f32ecd` — migrated-data copy, generated-path-only relocation, five-boundary/30-minute stop policy, two-second sampling and focused tests. It used `git commit --only`; its normal hook passed 6 tests. The report is committed separately below in the handoff. No push, Status edit, PORTING change, metrics edit or other-owner note change occurred.

Proposed Status, **not applied**:

Blocker: Original SpringBoard first shows home with stale 2:52 clock text and delivers its startup minute timer 497.761 seconds late while its sampled main thread waits in recvmsg; five subsequent minute callbacks and presentations succeed.
Evidence: .cache/evidence/display-springboard-secondboot-20261109-r9/report.md
Next: Locate the startup delay between the armed timer's expiration and SpringBoard's main-run-loop delivery, preserving the measured five-minute clock progression on this migrated-data composition.

Model ID: gpt-6.1-sol

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
