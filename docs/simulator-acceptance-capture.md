# Simulator acceptance capture

All four checks in `PORTING.md` remain unverified. The endpoint-only run below
proves original service registration. It does not start a core daemon or render
an iOS screen. Use a new evidence directory for each bounded run.

## Run the current endpoint gate

```sh
python3 tools/run_simulator_bootstrap.py \
  --configuration .cache/large/device26-bootstrap-rendezvous-v13/ui/configuration \
  --provider-snapshot .cache/large/native-spawnattr-iopolicy-provider-v13 \
  --host-snapshot .cache/large/display-host-provider-v2a \
  --rendezvous-snapshot .cache/large/bootstrap-host-rendezvous-v2 \
  --evidence .cache/evidence/bootstrap-rendezvous-next \
  --observe-seconds 120 --execute
```

The runner owns the Qt process, its two Unix sockets, three managed host jobs
and original bootstrap job. It starts Qt before SFB, records its command,
PID and display environment, and reaps it after host removal. Original endpoint
registration uses unchanged `liblaunch_sim` and actual managed-host send rights.
The successful registration took21.97 seconds in
`.cache/evidence/bootstrap-host-rendezvous-qt-live-v13/commands.json`.
Registration and absence after unregistration both passed. The historical
20-second unload wait timed out even though no mapped original process or
managed host remained afterward. A clean unload is still unverified. A later on-demand run completes original unload in20.25 seconds, with process
absence and Qt reaping, frozen as `bootstrap-on-demand-rendezvous-v13-capture`
SHA `7db8554b`. Current load and unload commands bound the process inside the
container at120 seconds. Full UI clean shutdown remains unverified.

## Prerequisites for the original UI attempt

The accepted v13 installation remains in `xsim-bootstrap`. Install a changed
kernel only from its owner's accepted frozen snapshot after the public original
libdispatch PROC source, cancel completion, all18 regressions and BANK gates
pass. Record engine call evidence as well as installed hashes. Loaded bytes do
not prove which weak binding executes.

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
   and the Qt frame. The existing host does not yet record all sender
   attribution needed for this check. A diagnostic bitmap does not pass it.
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
