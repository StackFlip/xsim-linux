## Status
Blocker: Original startup and HID adoption remain incomplete despite the accepted named close/delete correction.
Evidence: .cache/evidence/native-vanished-v18/verification.json
Next: Follow bootstrap’s next measured original startup boundary and display’s host-reaping evidence without changing the accepted provider speculatively.

## Current owned installation

Use only `xsim-native-aux`, Linux user `root`, and explicit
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
