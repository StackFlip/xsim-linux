# Original home-screen input reaches backboardd, then digitizer delivery fails

Both requested taps reached original backboardd through Qt and Indigo. For each
one, backboardd logged `IOHIDEventSystemConnectionDispatchEvent error:0xE00002BC
-- Digitizer event dropped`. Neither a Settings nor a Calendar launch request
was observed, and the saved screen remained the home content. This is a
component result, not an acceptance or GUI claim.

Brief SHA-256: `5778dff86788d5830b9aa04b4627f85aa7ddeb28498daec9ecb1c4f0a6d579ab`.
Model: OpenAI `gpt-6.1-sol`, high reasoning.

## Composition, safety and attempts

`large` points to `/mnt/DATA/xsim-linux-cache/display-recorder-composition-20261109-r10`.
The reused prefix is `/mnt/DATA/xsim-linux-cache/display-recorder-r8-prefix`.
This is r9's unchanged composition with another reflink copy of r8's pristine
shutdown data, prepared by `tools/prepare_display_secondboot.py`. Generated
paths alone were relocated. No Apple binary or persisted Apple data was edited.
`data-copy-verify.json` verifies all 736 device/ui-device file/link entries before
launch. `snapshot-pristine.json` verifies that the 724-entry original device
snapshot still matches the prelaunch inventory afterward.

`frozen-snapshot-verification.json` verifies the manifests, every payload and
read-only permissions in the receiving container:

- Kernel: `0faf6d9264d0b5e531be8c61d842a3932189fcb5309eef500268dee5d9d1fe6b` (773 files).
- Display: `6a2b15f706b2c7ecee7b8f97d648ae16e451023bae9be3a05e531388d0bef48f` (92 files).
- IconServices configuration: `50fde17db63eac430435fde88175034998451599e832db5b66103a91062101e1` (17 files).

`outer-launch.json` records the exact detached `setsid nohup` launch, environment,
PID and time. `outer-launch.json.preflight1` and its stdout/stderr retain the
preceding qualification import failure (`ModuleNotFoundError: tools`), before
any original process launched. The successful invocation adds the repository to
`PYTHONPATH`. Likewise, `prepare.json` preserves a failed direct-script import;
`prepare2.json` is the successful module invocation. There was **one original
runtime lifetime**, no original replay, and no new prefix.

The live gate records pgrep exit 1 with empty output, 1-minute load **1.116**,
and **280.9 GiB** free. `qualified-launch.json` records nine passing tests,
zero skips, including the production observer engine's synthetic SIGRTMIN+1,
breakpoint trap and final fault, before attaching to either original.

The viewer ran on our private **`:2`**, at 480×800. `large/private-display.json`
records Xvfb and the view-only `ffplay -f x11grab -framerate 2 -video_size 480x800
-i :2+0,0` mirror on `:1`. All four XTEST button events and both pointer moves
used `DISPLAY=:2`. No synthetic input was sent to `:1`.

## Original identities and static review

Fresh primary-image receipts identify:

- backboardd, container PID **11347**, start ticks **19980521**, Darwin PID **99**:
  `f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f`.
- SpringBoard, container PID **11348**, start ticks **19980587**, Darwin PID **100**:
  `e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.
- SimulatorHID, authenticated again by the live hardware observer:
  `0647ca27056a253aef4fe0e11b12b346199e064d5513f86944a20111b20e7713`.

The first startup receipts predate SimulatorHID loading. They are preserved as
`initial-original-*.json`. `refresh-original-mappings.json` records reuse of the
existing passive identity collector to refresh the same original lifetimes;
no process was replaced. Live mapped-image validation proves all three HID
sites separately in `large/hid.stdout`.

Before launch, REA/Ghidra decompiled SimulatorHID at **0x5e3c**, **0x9b91**, and
**0x814d** (`static/*-decompile.log`). Its unmodified x86_64 analysis slice SHA
is `d6d128a0e688e66efcd7d11415bee4affc5964c71f9729e86486c9270c5ae206`.
The dispatch method checks connection state, obtains the HID service and calls
`__IOHIDServiceDispatchEvent`. These are entry observations, not sampled return
values. The minute observer reuses r9's previously reviewed Foundation and
SpringBoard sites; no new timer implementation was installed.

XNU reference: `/home/sal/repo/apple-oss-distributions/xnu`, tag
`xnu-12377.1.9`, `iokit/IOKit/IOReturn.h:136-144` defines `0xE00002BC` as the
general `kIOReturnError`. That name does not identify which backend failed.
`osfmk/kern/mk_timer.c:143-184` and `:246-304` distinguish timer expiration/send
from arm; a delayed CF callback alone does not locate a kernel delay.

The original DMG SHA remains inherited from the verified runtime receipt,
not freshly rehashed: `e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

## Taps and the four requested observations

The lifecycle began at **15:22:24.703 UTC**. Migration completed about 7.8 minutes
later. First CF minute delivery was **15:40:47.561 UTC**, before either tap.
Home recognition and first input occurred at approximately 18.7 minutes.

| Tap | Saved source icon center | XTEST point in 480×800 window | Down UTC | Up UTC | Original packet x/y |
| --- | --- | --- | --- | --- | --- |
| Settings | (989, 1178.5), 1170×2532 frame | (368, 372) | 15:41:05.589703 | 15:41:05.701052 | 0.8482384824 / 0.465 |
| Calendar | (179, 884.5), 1170×2532 frame | (112, 279) | 15:44:43.586997 | 15:44:43.697290 | 0.1544715447 / 0.34875 |

The OCR label boxes and contiguous icon-pixel bounds, source hashes, actual
window geometry, XTEST commands, exits and elapsed times are retained in
`input-progress-calendar.json` and `large/{window,geometry,actual-geometry,move,down,up}-*.json`.
Actual Qt fitting truncates the width to 369 pixels. The first tool revision's
geometry annotation rounded it to 370; the actual emitted coordinates above
come independently from original packet bytes and the bridge log. Both taps
were within the intended icon. The final tool now matches Qt's truncation.

1. **Qt → Indigo → original HID:** `large/viewer.stderr` records sequences
   1–4, down/up/down/up. `large/indigo-input-bridge.log` records all four actual
   Indigo sends with matching coordinates. The qualified original observer
   records **8 decoder entries, 4 service entries and 4 dispatch entries**.
   The service packets contain type 11, the matching coordinates and down
   values 1/0/1/0. `summary.json` retains decoded fields, timestamps, thread
   identities and SHA-256 values for each 328-byte packet. This composition's
   bridge logging does not include the optional full provenance line or raw
   Mach return, so neither is invented.
2. **Delivery to SpringBoard:** backboardd's original log records contact
   presence, hit testing inside the 390×844 exclusive region, and the
   destination `(null).100 contextID C5B4EDC1`. Each tap has four explicit
   `IOHIDEventSystemConnectionDispatchEvent` errors (two destinations for
   each phase), eight total. It then records balanced touch statistics.
   The logs do **not** establish SpringBoard touch/gesture consumption;
   they establish a failed downstream delivery attempt. No matching
   Settings/Calendar launch request was found in SpringBoard/FrontBoard or
   runningboardd logs through the stop.
3. **Spawn:** no Settings or Calendar spawn was reached in the retained
   evidence. A separate **Spotlight** startup request, before the first tap,
   fails with POSIX **45**, `Launchd job spawn failed`; its logged
   `InitialTaskRole` is **4**. This is not a focal-role-1 result for either tap
   and is not attributed to input.
4. **Screen:** there are **30 saved framebuffer/window pairs**, transport
   sequence through **25**, and no recorder errors or rejected headers.
   `large/frames/000014-10-periodic.png` is the Settings source frame;
   sequences 11 and 12 have saved images during the Settings interval.
   `000019-15-periodic.png` is the Calendar source. No new animation frame
   accompanies Calendar. The final `000030-25-last.png` still shows the
   home content and **3:53**. No Settings or Calendar app content or zoom
   animation was observed. Clock callbacks and successful arms continued,
   with delays; the last captured CF delivery is 15:53:56.654, and its
   following arm returns 0 at 15:54:07.057. This is not a claim of timely
   delivery at every minute.

## Continuation, stop and cleanup limitations

At 120 seconds, the first pixel comparison classified the Search control's
startup fade as a screen change. Its raw result is retained in
`large/settings-after120.json`. Visual inspection showed the same home and
icons, with changes confined to the clock and Search control. The final
comparison excludes these regions and has a focused regression test.

To complete the brief without replaying an original, the tested
`tools/continue_display_home_input.py` paused only the Python input frontend,
reused the existing HID observer, sent the single Calendar fallback and
continued the same lifecycle. The original processes, clock observer and
passive stop controller continued. `continuation-launch.json` and
`large/calendar-continuation.json` record the exact command, PID/birth guards
and times. The second tap was later than 120 seconds because it followed
manual inspection; there were exactly two taps total.

At **15:54:16.862 UTC**, the qualified SpringBoard observer captured **SIGILL**,
with a provider/CoreFoundation/Foundation/CoreUI/UIKitCore chain retained in
`summary.json`. No causal link to either tap is established. The passive
controller selected **springboard-fault**, as required by the crash stop
policy. The continuation observed the stop after **574.330 seconds** following
Calendar, 25.670 seconds short of ten minutes. No full ten-minute observation
claim is made.

The runtime lifecycle completed with exit **0**, elapsed **1914.412 seconds**.
The host frontend and continuation separately raised `PermissionError` while
trying to touch the already-existing root-owned finish marker. Their exact
tracebacks remain in `outer.stderr` and `continuation.stderr`; there is no
successful aggregate launcher-result receipt. Both final tools now avoid
rewriting an existing finish marker. These repairs were tested afterward and
were not retroactively applied to this capture.

The normal lifecycle restored the accepted provider snapshot
`0fe34c85b9f9ad8b97a0604a361290a3aeef4ddfc6c2545bb711291d7746f983` on the
accepted display prefix, and its closing audit had no server or originals.
One orphaned GDB zombie remained because the frontend exited before waiting.
The shutdown data snapshot was then taken with the existing tested snapshot
tool, and the extra r8 host timer adapter was hash-checked and removed.
`census-before-reap.json`, `reap-owner-container.json`, `restore-owner-mounts.json`
and `final-census.json` record the restart of **only xsim-display** to reap
that zombie and restore its read-only mount. The final census has only init,
the runtime mount and the census command. Xvfb and the desktop mirror exited
(`large/private-display-cleanup.json`). No other owner's container was touched.

## Validation, commits and proposed Status

- Initial focused check: 18 tests, all pass (`focused.*`).
- Initial normal commit hook: 590 tests, all pass, one explicit context skip.
- Live qualification: 9 tests, all pass, zero skips (`qualified-launch.json`).
- Continuation guard tests: 2 tests, all pass (`continuation-tests.*`).
- Final focused check: 21 tests, all pass (`final-focused.*`).
- Final code commit hook: 12 tests, all pass, zero skips.

Owned code commits: **00fdc14f** (private display, input and frame capture
preparation), **95b0c2e1** (same-lifetime Calendar continuation and the observed
comparison/cleanup repairs). Both used `git commit --only` with OpenAI
attribution. The report is committed separately. No push, PORTING, metrics,
progress-note or other-worker source edit occurred. No full-suite claim is made.

Proposed Status, **not applied**:

Blocker: Original backboardd receives both home-screen taps but IOHIDEventSystemConnectionDispatchEvent drops their digitizer events with error 0xE00002BC; no Settings or Calendar launch is observed.
Evidence: .cache/evidence/display-springboard-input-20261109-r10/report.md
Next: Decompile and trace the failed IOHIDEventSystemConnectionDispatchEvent delivery before changing providers or pursuing the app-spawn path; retain the separate late SpringBoard SIGILL for follow-up.

Model ID: gpt-6.1-sol

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
