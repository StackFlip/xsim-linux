# Named-create HID queue delivers both taps to original SpringBoard

Original SpringBoard handles the Settings and Calendar taps, logs both icon
launches, and changes the screen through a blurred transition to black with the
home indicator. The missing HID queue is cleared: original IOKit's enqueue and
its caller return zero, and both processes map and consume the same shared queue.
No Settings or Calendar spawn request reaches runningboardd in the capture.
Their expected role-1/error-45 result is **unmeasured**. No app content or new
acceptance check is claimed.

Brief SHA-256: `075980d4774e5d547b769524fb1e478a48a5e5feaaea538fbfa1a9ba875eabc1`.
Model: OpenAI `gpt-6.1-sol`, high reasoning. All times below are UTC.

## Composition and attempts

The only provider change from r10 is the frozen named-create kernel snapshot
`705d45a9030c32c9f6412170a0d3ff746fd38766d91bf2f6b06c26d5cf48b783`, at
`/mnt/DATA/xsim-linux-cache/kernel-memory-entry-named-create-20261109-r1/provider-final`.
All 779 payload hashes and read-only modes were checked before installation
(`large/provider-verified.json`). The server and complete parent client set,
including both host and simulator timer adapters, were installed from that
snapshot. The unchanged display snapshot is `6a2b15f706b2c7ecee7b8f97d648ae16e451023bae9be3a05e531388d0bef48f`.
The unchanged IconServices configuration is
`50fde17db63eac430435fde88175034998451599e832db5b66103a91062101e1`.

The provider change justified one fresh prefix:
`/mnt/DATA/xsim-linux-cache/display-recorder-r11-prefix`. Both original lifetimes
used it. Each used a fresh reflink of r8's pristine shutdown data; the first copy
was independently compared across all 724 device and 12 UI-device entries
(`verify-device.json`, `verify-ui-device.json`). Apple binaries and persisted
Apple data were never edited. The second output directory has the same depth
as r8 so its generated relative runtime links remain valid.

There were **two original runtime lifetimes** and four launcher invocations:

1. `outer-launch1.json`: qualification passed, but pgrep matched the wrapper's
   own `observe_...` dependency filename. The live gate refused; no original
   process started. Renamed the module to `tools/display_hid_queue.py`.
2. `outer-launch2.json`, outputs under `large`: live gate passed (load 1.665,
   280.7 GiB free), home and a timer callback were reached. The HID observer
   failed with `StopIteration` because IOKit is mapped through
   `IOKit.framework/Versions/A/IOKit`. No tap was sent. Normal runtime cleanup
   restored the accepted providers. The view-only ffplay mirror timed out at
   exit; its and the private Xvfb's exact owned PIDs were checked and killed
   (`private-display-leftover-cleanup.json`).
3. `outer-launch3.json`: replay gate refused load 7.249; no original process
   started. This is preserved in `replay-load-gate.json`.
4. `outer-launch4.json`, outputs under `large-attempt2`: gate passed with empty
   pgrep (exit 1), load 1.487, and 280.7 GiB free. This is the successful capture.
   Original lifetime lasted 1889.366 seconds. Stop was requested at
   **17:05:50.947**, 602 seconds after the Calendar tap, by the existing
   ten-minute condition. Lifecycle exit 0; observer wrapper exit 0.

Preparation refusals are also retained: a wrong census return-shape assumption,
a host permission error on generated files, and a nested-output relative-link
failure before replay preparation. They started no original process. Exact
commands, exit codes, streams and timing are in the `prepare*` receipts and the
per-command receipts under both large directories. Launches used `setsid nohup`.

Both viewers used private Xvfb **`:2`** with a view-only ffplay mirror on `:1`.
Every pointer move and button command used `DISPLAY=:2`. No synthetic input was
sent to `:1`.

## Qualification and original identities

The four hardware sites are IOKit dispatch entry `0x8a358`, CopyQueue return
`0x8a3a2`, enqueue return `0x8a440`, and BackBoardHIDEventFoundation caller result
`0x7d7d`. The original functions and offsets were decompiled in
`display-hid-dispatch-error-20261109-r1`; `provenance.json` pins the reused
pseudocode hashes. No target code or Apple text was patched, and the debugger
made no inferior calls.

The synthetic fixture runs the exact production renderer against connection
and queue fields, raises SIGRTMIN+1 and a real breakpoint trap, then faults. It
verifies pointer joins, bounded capture, signal delivery, fault disposition and
detachment. `qualified-launch4.json` records successful qualification before
attachment. The final mapping correction passed 15 focused/selected tests,
zero skips. A separate one-test passive `/proc` reader qualification checks
shared-memory bytes, lifetime mismatch refusal and mapping-bound refusal.

Fresh successful-run identities (`large-attempt2/original-*.json`):

- backboardd: Linux PID 3719, start ticks 20415675, Darwin PID 99;
  original SHA `f4e3c56c8368e2903fcb032197252e238a0670c716aadc50911b4bd4b0c5a64f`.
- SpringBoard: Linux PID 3720, start ticks 20415716, Darwin PID 100;
  original SHA `e16fd0529d4bc80fe5a8180e8274a6704167cfe241583f6495f0aef5b612aadb`.
- IOKit: `4cac30afd2948d5841b41dee2fc4d9cda63b670efaaee20e98dfc5f2eba9081f`.
- BackBoardHIDEventFoundation:
  `34f4c83e38f72963c3274b20be7b2ce2d4100a758d5c92d0934950ba8fa9ad64`.

The four site validations check mapped-file identity, full SHA and exact live
instruction bytes. Original DMG SHA is inherited, not rehashed here:
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`.

## Queue creation and delivery

Neither original lifetime logs `unable to make mach memory entry`. In the
successful run, SpringBoard's connection was registered at 16:42:54.821.
At the taps, the connection is `0x7fcf417163c0`, its PID field is 100, and
CopyQueue returns **`0x7fcfa1707ac0`**, not null. Its mapping is
`0x73f1d4fc6000`. Every measured SpringBoard enqueue and caller return is **0**.
`springboard-dispatch-events.json` preserves 10 joined entry/queue/enqueue/caller
sets (four for each tap, plus two later events); `summary.json` gives counts.
Other backboardd-owned connections have different results; these are not
attributed to SpringBoard's destination.

The 20 KiB shared mapping has device/inode `00:01 / 1724619`, named
`memfd:xsim-named-create`. SpringBoard maps that same backing at
`0x74d71e201000`. Passive 12-byte header samples in both processes agree:

- At 16:56:42: capacity 16384, head 4784, tail 4784.
- At 17:04:24: capacity 16384, head 5056, tail 5056.

See `queue-headers-after-taps.json` and `queue-headers-late.json`. These were
read-only `/proc/<pid>/mem` reads bounded by authenticated lifetime and mapping,
without ptrace attachment. Equal advancing heads and tails, together with the
SpringBoard touch logs, demonstrate consumer progress. They are not a sample
of the header at every individual breakpoint.

Read-only XNU reference: `osfmk/mach/memory_object_types.h:440-441` defines
NAMED_CREATE/PURGABLE; `osfmk/vm/vm_memory_entry.c:337-359` establishes the
independent, true-shared object; `iokit/IOKit/IOReturn.h:140-141` distinguishes
success from generic error. The clone remains unmodified.

## Both taps and the launch boundary

Settings down/up: **16:53:33.985 / 16:53:34.095**, private window coordinate
**367,372** (normalized 0.84553,0.465). Its four SpringBoard queue dispatches
complete between 16:53:39 and 16:53:51. SpringBoard then logs touch began at
16:54:24.633, `Icon tapped` at 16:54:29.807, and `Launching application
com.apple.Preferences` at **16:54:30.198**.

The two-minute comparison still found the captured home content unchanged, so
Calendar fallback down/up was **16:55:48.869 / 16:55:49.003**, coordinate
**111,279**. Its four queue dispatches complete between 16:55:50 and 16:55:58.
SpringBoard logs Calendar touch began at 16:57:34.184, `Icon tapped` at
16:57:38.761, and `Launching application com.apple.mobilecal` at
**16:57:40.284**. These delayed handlers explain why early log checks did not
yet show the app requests. Both icon handlers identify the intended bundle.

Neither tap produces `Digitizer event dropped`. SpringBoard proceeds into
application/scene launch transactions and initialization contexts. However,
**neither requested app has a runningboardd spawn request, generated job,
role-1 value, or spawn result in this capture**. Do not report the expected 45
as a measured result for either app.

Two distinct Spotlight jobs do reach runningboardd and fail with 45:

- `060AFF67-BB49-451A-B962-2C5123E72D0A`, InitialTaskRole **3**, submit result
  16:53:49.927. Its request began 16:53:29, before the Settings tap.
- `69FACC5E-9693-4338-8CED-657E78CDC6FE`, InitialTaskRole **4**, submit result
  16:57:00.440. Its request is explicitly `Spotlight launch via runningboard`.

`generated-jobs.txt` retains their full logged dictionaries and results.
`com.apple.*.stderr.log.excerpts.txt` gives line-numbered touch, transaction and
job evidence; the complete original logs remain under `large-attempt2/ui-logs`.
No causal connection from a tap to a Spotlight request is asserted.

## Screen, stop and cleanup

There are 27 saved frame/window pairs. Each SFB payload hash equals the Qt
receipt payload hash. Home is visible in `000014-10-periodic.png` through
`000017-13-periodic.png`. Frames `000018-18-periodic.png` through
`000020-18-periodic.png` show a blurred home transition. The screen then becomes
black with the home indicator (`000021-24-periodic.png` and later). No Settings
or Calendar content is visible. Presentation sequence continues to 38 before
cleanup. This is a component input/rendering result, not completed acceptance 4.

No `semaphore_wait failed (internally): -70` appears. The existing ten-minute
stop ran normally. `closing-audit.json` exits 0 after accepted providers were
restored; no darlingserver or original process remains in the display container.
The final Xvfb exits 0 and mirror exits 123, with no owned viewer survivor.
The HID debugger's wrapper exits 0, but its final result reports inability to
get registers after target teardown. This terminal observer error is preserved;
all four validations and the captured event results precede cleanup.

The first commit's hook initially failed on an existing absolute `large`
evidence symlink. The fix retains canonical cache evidence links only after
normal source extraction under the data filter; source absolute links remain
refused. Its 20 focused tests passed. The first successful staged hook ran 162
tests with 13 documented context skips. The final nine-test focused run also passed, zero skips; the passive reader's
staged hook ran its one test successfully. Full repository discovery was not run,
per the focused-tests brief. No PORTING, metrics, status block, or kernel-worker
file was edited. No push occurred.

Implementation commits: `59f43ba0`, `e70bda9f`, `6e0b4243`.

## Proposed Status (not applied)

Blocker: Original SpringBoard handles Settings and Calendar taps and begins their launch transactions, but neither reaches a runningboardd app spawn during the capture and the screen becomes black with the home indicator.
Evidence: .cache/evidence/display-springboard-input-20261109-r11/report.md
Next: Decompile and trace original SpringBoard's application-launch transaction from icon activation to the missing runningboardd spawn request.

Model ID: gpt-6.1-sol

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
