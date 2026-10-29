## Status
Blocker: Original launchd_sim aborts in host dyld because its simulator-kernel dependency names the absent /ios-mount path before backboardd starts.
Evidence: .cache/evidence/display-backboardd-hid-parent-20261029-r2/
Next: Correct only the auxiliary runtime mount alias required by the frozen adapter, then measure original parent initialization before resuming backboardd HID.

## Auxiliary HID owner, 2026-10-29

User-authorized live container `xsim-display-aux` owns these absolute paths:

- Prefix `/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-prefix`.
- Overlay `/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-overlay`.
- Server artifact and logs `/mnt/DATA/xsim-linux-cache/display-hid-aux-r1-server`.
- Device, generated configuration, production bridge logs and sockets under
  `/mnt/DATA/xsim-linux-cache/display-hid-aux-r1`.
- Power unit `xsim-display-hid-aux-r1-power.service`, its own logind inhibitor,
  executable `iokit_power_bridge`, socket `power.sock` and log `power.jsonl`.
- Qt `frame.sock` and `input.sock`, private Xvfb, and host labels
  `org.xsim.DisplayHIDAux.r1.surface`, `.sfb` and `.hid` belong to this owner.

Protected `xsim-display`, its prefix/server, bridge2975466 and sockets/units
receive no commands. The container uses the existing immutable image
`7e840cb0b503d565efa98bfe6bdad121bbcba203b1d4c0a4de819dde905376b3`.
Its runtime DMG bind and APFS FUSE mount are read-only. The inherited DMG SHA is
`e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29`;
this run does not freshly hash the whole DMG.

The normalized display provider is `8249ce4f5a3f36af1fabf53d6089df72e56df580ab1fc1c2863ab9d5d5300da0`.
Installation reads its coherent frozen source, verifies each manifest payload
hash and read-only mode, and records paired server provenance in
`provider-pair.json` and `snapshots.json`. The server SHA is
`f6a7f7d9a220e52e5dadd3044ddb7700d9039adffd0c7ebc13c5a3b07096de02`.
Production host services come from the existing frozen installable v3 bridge,
padding v2 addon, identity v2 viewer and touch-property handoff. Power uses the
frozen v68 bridge. No mutable display build is an installation source.

Setup preserved the missing-Python failure and initial non-executable installed
server failure. Python was installed only inside this container; installed
server, mldr and host launchd modes were corrected without changing their bytes.
Server PID2545 and host launchd2560 then started on the private prefix.
The first two controllers stopped before original Apple execution because the
generated parent plist had host ownership and then group-write permission.
Their refusal and cleanup receipts remain separate. The third controller removes
group/other write permission from its generated configuration.

Seven focused checks include a synthetic host process that delivers SIGRTMIN+1,
SIGTRAP, a hardware breakpoint and SIGSEGV. The launcher refused its first
qualification because declared dependencies were not all exercised; the expanded
qualification runs all three affected test files. All four Simulator acceptance
checks remain false. A transport viewport fixture is explicitly Linux-generated.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>

## Measured stopping boundary

Controllers at the evidence root and `attempt2/` fail before Apple execution.
`attempt3/`, `attempt4/` and `attempt5/` are the three original-process runs.
Each records native exec expansion of the immutable original trampoline and
launchd_sim with return0 in `measured-original-execs.json`. Each registrar obtains
all three real managed-host service rights, selects and verifies Darwin EUID1000,
then records original_find_before -308 and original_register1102 for
com.apple.CoreSimulator.host.bootstrap_port. The parent is gone before the
post-failure census. Device-data UID1000 staging in attempts4/5 does not change
this result. These are exact registration results, not a diagnosis of the
parent's exit or an unsupported HID operation.

Backboardd startup, live mapped image authentication, Qt pointer generation,
receiver identity and the HID callback/consumer join are all unmeasured. Disk
hashes of original backboardd, launchd_sim and the trampoline are retained in
`retained-original-images.json`. They do not replace live mapped-site proof.
The final parent watcher never finds a matching lifetime and never attaches
GDB. Its predicate currently requires argv[0] to end in launchd_sim as well as
a matching mapping; original argv preservation across SETEXEC may prevent that
match. This is an observer limitation, not an established cause. No original
GDB attachment, fault stack or instruction proof is claimed.

The late passive watcher3339 is stopped explicitly. `retained-identities.json`
records every surviving process's PID, birth, namespace, state, raw exit and
per-thread TracerPid. No original runtime mapping remains in originals-final.
Private server2545 and host launchd2560 survive; the owned power unit remains
active. Four zombies remain, including the initial failed Darling child and
three mldr children. Qt/Xvfb are terminated by the controller, all three host
jobs are removed and the private frame/input sockets are unlinked. Host-job
removal exit status remains in each receipt. No clean original shutdown claim
follows. The power socket/inhibitor intentionally remain with the live server.
`retained-provider-hashes.json` retains all ten installed provider hashes;
`retained-container.json` retains container/mount ownership. Final log archive
is `/mnt/DATA/xsim-linux-cache/display-hid-aux-r1/final-logs.tar`.

The actual next measurement is original launchd_sim's exit operation on this
unchanged composition. No provider semantics change, GUI acceptance clear or
metrics update is justified. The requested backboardd pointer measurement is
incomplete. Return to the coordinator with no fallback or additional original
replay in this dispatch. Changes are unstaged for the coordinator's normal
staged hook and commit.

## Parent capture, 2026-10-29 round 2

Evidence: `.cache/evidence/display-backboardd-hid-parent-20261029-r2/`.
The isolated observer uses the executable mapping rather than argv, opens a
pidfd, stops that lifetime, and verifies birth, namespace, mapped backing inode,
original SHA and 16 mapped bytes. The initial 16 bytes at address 0x100000000
are the Mach-O header at universal-file offset 0x4000, not a main-entry proof.
GDB uses syscall catchpoints and passes the ordinary SIG35 and SIGTRAP.
The synthetic qualification delivers both signals before an actual fault and
also checks a real exit_group. No software instruction breakpoint, return
substitution, Apple edit or provider installation occurs.

The first qualification refused a missing evidence directory. Attempt1 refuses
before Apple loading because its readiness path used the host checkout path
inside the container; the corrected path uses /workspace. Attempt2 authenticates
original parent PID3812, birth3461003, namespace pid:[4026534301], and captures
SIGABRT in the mapped host dyld. Attempt3 loads the parent but the controller's
host loop has overwritten its parsed options; cleanup interrupts observation.
It consumes an original launch allowance and has no mapped parent proof.
Attempt4 authenticates PID4179 and again captures SIGABRT before registration.
These are three load attempts, not three proved original mapped executions.
All attempts and qualification receipts remain separate. The final driver
reserves attempts before launch and refuses a fourth even after interruption.
It runs status.py and the enforced disk floor before every original load.

Attempt4's FAULT_SITE authenticates the abort-stop RIP's 16 bytes against the
mapped host dyld, SHA d4d4ccae837448409615f226290497e8d3ce98f3e64591df07fea67afe1e7f5f.
STACK_STRINGS records dyld's actual missing-library diagnostic. The frozen
simulator-kernel adapter depends on the original image under
/Volumes/SystemRoot/ios-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/;
this container mounts the runtime only under /ios-mount-root. Its attempted paths
all fail. Final mount-alias-state confirms /ios-mount does not exist. This
measured loader stop precedes the original's endpoint registration; the old
-308/1102 results alone were never its diagnosis. The original parent SHA is
8ec3fd5577d59c4b44a0b18c3b60790ea5834ec99a8751254eb94f8e4b7a34c3.
The debugger warns about PID namespaces and the automatic stack unwind is
incomplete. No inferred caller chain or original launchd main-entry is claimed.

No staging correction is applied after the three launch attempts. The next
round can supply an owned mount alias without modifying Apple or frozen adapter
bytes, then measure initialization again. No registration, original backboardd
startup, Qt XTEST input or HID callback is proved here. All four acceptance
checks remain false. Cleanup unloads the owned parent job, removes all three
host jobs, stops the private viewer/Xvfb and observer, and unlinks input/frame
sockets. Original mappings are absent afterward. Retained zombies are reported,
not presented as clean original shutdown. The server2545 and host launchd2560
births/namespaces remain unchanged, with no tracers; power remains active.
Final provider hashes, frozen input/power sources, container mounts, power
process/inhibitor and sockets are verified independently. Large log archives
remain under the owned /mnt/DATA cache. Protected owners receive no commands.
Focused qualification and final verification are retained; no broad discovery,
staging or commit occurs. Commit pending for the coordinator.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
