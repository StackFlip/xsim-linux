# Simulator acceptance capture

All four checks in `PORTING.md` remain unverified. Accepted v14 separately
proves unchanged RunningBoard and distnoted main functions. Their service
lifecycles and an original UI remain incomplete. Use a new evidence directory
for each bounded run.

## Prepare the bounded capture

The current owned prefix and overlay are `bootstrap-process-events-v14f-prefix`
and `bootstrap-process-events-v14f-overlay`. Accepted v14 production bytes are
installed; the current server has received SIGSEGV during original unload.
Recover only the bootstrap-owned domain after preserving its state. If the
provider set changes, stage the selected jobs against its new owned prefix and
overlay before running the preflight.

The current baseline command performs read-only preflight:

```sh
python3 tools/run_simulator_bootstrap.py \
  --configuration .cache/large/device26-bootstrap-core-v14-trace/ui/configuration \
  --provider-snapshot .cache/large/native-process-events-provider-v14 \
  --host-snapshot .cache/large/display-host-provider-v2a \
  --display-provenance-snapshot .cache/large/display-provenance-host-v3a \
  --evidence .cache/evidence/bootstrap-next-launch-plan
```

The preflight requires the correct live server and rejects another owner,
stale prefix, changed installed provider, changed Apple image or mutable
snapshot. The frozen provenance plan was verified independently at
`.cache/evidence/bootstrap-display-provenance-plan/plan.json`.
Its complete live launch preflight is pending owned recovery and the next
coherent queue/lifecycle provider. Add `--observe-seconds 120 --execute` only
after those prerequisites change. The shown baseline stage starts core jobs;
the audited original UI jobs are activated through the genuine child after
rendezvous readiness.

The runner owns Qt, its two Unix sockets, three managed host jobs and original
bootstrap job. It starts Qt before SFB, records command, PID and display
environment, and reaps it after host removal. The optional frozen provenance
kit selects only `sfb-listener` and `xsim-display`, preserving production
`--runtime`, geometry, Apple framework and fence arguments. It adds
`--trace-origin 1` and records both selected payload hashes. The diagnostic
supervisor is excluded from UI jobs.

## Prerequisites for the original UI attempt

Accepted v14 passes original libdispatch PROC registration, genuine exec/exit,
cancel completion, all18 regressions and BANK. The bounded bootstrap run now
proves actual RunningBoard/distnoted main. Current blockers are coherent public
queue ownership and serialized late check-in after parent death. The latter
is identified in an actual server core at
`bootstrap-core-v14-unload-capture`, SHA `64ffdda9`. The next production
provider must arrive as a frozen handoff; its source-only candidate does not
establish an installed result. Record real engine call evidence as well as
installed hashes.

The historical v13 on-demand registration/find/unregistration passes with
unchanged `liblaunch_sim` and actual managed-host rights. Its later unload
completes in20.25 seconds with process absence and Qt reaping, frozen as
`bootstrap-on-demand-rendezvous-v13-capture`, SHA `7db8554b`. On v14,
IOSurface host restarts and canonical lookup hangs. Repeat canonical lookup
only after a changed prerequisite establishes actual host/core responsiveness.
Current load/unload commands bound the process inside the container at120
seconds; the runner records original server identity and zombie exit status
separately from the unload command result.

Canonical registration must precede UI job activation. First run the frozen
`display-runtime-host-init-v1/runtime-host-init-probe-sim --expect-ready` as a
genuine source-owned job through original `launchd_sim` and `xpcproxy_sim`.
Require the original modern libxpc lookup, ready mask7, real IOSurface/HID
parent references, original platform7 SFB setter, unchanged Task4 and quiescent
cleanup. Add `XsimRuntimeHostInitSim.dylib` last after the existing shmem,
IOSurface and HID adapters, with `XSIM_RUNTIME_HOST_INIT=1` and
`XSIM_IOSURFACE_HOST_BRIDGE=1`. Keep the original framebuffer executable and
HID framework bundle paths from the staged environment.

The exact original child job activation command is still a dependency. The
runner currently loads its staged bootstrap at startup and does not import
deferred jobs into an existing child. A host-domain probe or merely changing
its Task4 cannot establish original libxpc process-global initialization.
Capture the actual failed prerequisite if the genuine job does not reach main;
do not rewrite Apple's private XPC state.

The inactive seven-job stage is
`.cache/large/device26-bootstrap-ui-acceptance/ui/configuration`.
`.cache/evidence/bootstrap-ui-staging-audit/verification.json` verifies original
source dictionaries, executable paths, session policies and account names.
It preserves on-demand notifyd/cfprefsd and original RunAtLoad policies for
RunningBoard, backboardd and SpringBoard. Host `/usr/bin/id mobile` exits1;
that establishes host account absence only. Record original launchd's actual
account lookup and child's real Darwin/Linux IDs before changing account data.

## Capture the four checks

1. Capture original execution. Save the runner's hashes, commands, `/proc`
   maps, status and start times, plus original logs. The static Intel image
   UUIDs and LC_MAIN addresses for launchd_sim, the six daemon executables,
   SpringBoard and Preferences are in
   `.cache/evidence/bootstrap-ui-staging-audit/acceptance-entrypoints.json`.
   Obtain debugger or equivalent control-flow evidence at each required
   original main using the actual loaded slide. Save the attach command,
   breakpoint stop, registers and stack. A mapped xpcproxy or executable
   does not pass this check.
2. Capture service lifecycle. Require original RunningBoard, notifyd,
   cfprefsd, distnoted, backboardd and SpringBoard to initialize and perform
   their observed required work. Record System/iOSUser import completion,
   readiness and startup errors. At shutdown record successful original
   unload, endpoint absence, actual host/runtime absence, Qt reaping and
   continuing same-server RPC. A timeout, unreaped child or forced kill
   leaves clean shutdown unverified.
3. Capture the actual screen. The Qt command in `plan.json` saves `frame.png`
   and `frame.json`. Save a Linux window screenshot as well. Require
   `diagnostic=false`, the staged device dimensions and continuing frame
   sequences. Correlate actual Mach sender audit identity, original
   SpringBoard/backboardd process identity, original IOSurface/SFB transfer
   and the Qt frame. Frozen provenance kit `b5ab6fb1` records actual sender
   audit identity and exact locked payload SHA; Qt independently records
   received payload SHA and converted RGBA SHA. Match the PNG readback to
   the latter, preserving row-padding and pixel-format evidence. Actual
   original-frame provenance remains unverified. A diagnostic bitmap does
   not pass this check.
4. Capture real input and repeat launch. Open `com.apple.Preferences` from
   the actual SpringBoard icon using the owned Qt window. Save the pointer
   down/move/up coordinates and times, host Indigo messages, original HID
   callback and original Preferences main. Its unchanged executable SHA is
   `3503b3e6d657e1ec13ca823921106121cdeefc05e5b3f597d6a2ddbffaea6786`.
   Save before/after window and framebuffer images, changed app state and
   later frame sequences. Use measured window/device coordinate mapping.
   After clean shutdown, repeat the same original launch, app interaction
   and frame capture in a new evidence directory.

Record exact command, exit status, stdout/stderr, elapsed time, unchanged Apple
SHA and every provider snapshot SHA for each capture. Freeze large maps,
debugger dumps and frame sequences under `.cache/large`. Set each acceptance
boolean only after its corresponding evidence exists.
