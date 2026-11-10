# Original logd port-action acceptance plan

Await kernel's frozen WATCHPORTS candidate. Do not repeat an unchanged live run.
The current baseline is `bootstrap-v21b-original-watch-capture-v1`, SHA
`1d7e0ec7`. Original launchd requests five WATCHPORTS actions for ordinary
spawn, with flags `0x400c` and Interactive apptype `0x400`, and receives errno45.
The October 14 decision in [watchports-progress.md](archive/watchports-progress.md)
selects the real watch lifetime contract with `prioritize_launch=0` scheduling.
The manifest must state `scheduler_promotion: none (prioritize_launch=0 equivalent)`.

Earlier Task4 evidence is frozen in `bootstrap-v19d-port-actions-capture-v1`, SHA
`15d7061e`, and `bootstrap-v19d-logd-context-capture-v1`, SHA `ede6edb1`.
They establish a real nonzero PSPA_SPECIAL action at the backend followed
by original logd receiving NULL Task4. Existing FULLPATH and main results
remain component evidence.

## Installation and unchanged startup inputs

Verify the candidate's manifest SHA, every payload hash and readonly modes.
Compare all ten production files with provisional v21b `6cc4374a`; install
coherently only in `xsim-bootstrap`, using a fresh owned prefix if bytes
change and preserving `bootstrap-host-v21b-prefix` and its overlay. Retain
the frozen Darling host launchd `cedfb834` and its capability/build provenance.
Pass DPREFIX explicitly.
Record the server's PID/starttime and ELF hash before startup.

Use the same original logd-only staging recipe, original plist admission,
account and variant settings, root/environment and established host readiness.
Record any generated device identity/path changes and exact configuration
hashes. Do not add an initializer, alternate bootstrap right, host routing or
extra services. Original Apple bytes remain unchanged. Preserve image hashes
for launchd_sim, xpcproxy_sim, logd and the original libraries observed.

## Capture sequence and result boundaries

1. Observe original launchd's five-action ordinary spawn and the actual result.
   Match the observed flags/apptype/action form above. Kernel evidence must
   establish authenticated attachment to the real child and watch lifetime;
   a successful spawn result alone does not establish either. Then observe
   original xpcproxy's special-port setter and its actual return.
   At the real spawn backend capture attribute size/flags, the full descriptor,
   port-action size/count and action fields, with process PID/starttime and
   task identity. Baseline flags are `0x4040`, one PSPA_SPECIAL action and
   destination Task4. Port names are task-local and may change each run.
2. Correlate that supplied right with the actual backend application and
   replacement-task inheritance using kernel's supported evidence. Preserve
   real errors and send-right lifetime evidence. A matching numeric port name
   across different tasks does not establish destination identity. Successful
   SETEXEC produces an exec event rather than a returning syscall result.
3. In unchanged original libxpc, observe the actual Task4 lookup return and
   output, then the original assignment to bootstrap_port. Verify the child
   environment and managed-process branch. Nonzero alone is insufficient:
   tie the returned right to the requested launchd job context using actual
   endpoint identity and the original service check-in/reply.
4. Observe original logd LC_MAIN and `bootstrap_check_in2` arguments, result
   and returned receive right. Preserve flags8 and the output sentinel on
   failure. A successful service check-in proves only that service boundary;
   a failed check-in must retain its actual result and original fatal message.
5. After any check-in progress, capture actual logd lifetime and its next
   request/refusal or wait. Record original image mappings, thread states and
   service identity. Do not interpret main entry, a nonzero port, an absent
   breakpoint hit or a short surviving process as completed startup.
6. Keep the established bounded observation and unload commands. Record
   original unload result, every remaining original/managed process with
   PID/starttime/command/state/parent identity, Qt reaping if launched, and
   the same server's survival. Freeze evidence before scoped recovery. Avoid
   new six-job or UI expansion until the measured logd boundary advances.

Hardware sites must be checked against the installed candidate's actual
mapped bases and bytes. Prefer original call/result sites and genuine kernel
instrumentation; never modify an Apple instruction, process register, global
or right to make acceptance pass. Exact commands, stdout/stderr, exit codes,
timing and original/provider hashes belong in the capture.

The fixed input recipe is
`.cache/evidence/bootstrap-v21b-launchd-spawn/stage.py`, using only
`com.apple.logd`. Its recorded runner command is in the frozen baseline's
`bootstrap-v21b-launchd-spawn-replay/verification.json`. For the candidate,
change the provider, owned prefix/overlay and output/evidence paths together.
Keep `--observe-seconds 120`, `display-host-provider-v2a` and
`display-provenance-host-v4`. Run the same command without `--execute` first
to verify provider and original image hashes, staged plists, live server and
the complete planned load/unload commands. New evidence paths are required.

## Separate daemon cleanup limit

The accepted-v19d descriptor run left respawned original logd4037 at unload.
Its state was captured before recovery; it became a zombie under namespace
init66 without a recovery signal. This is an original daemon cleanup limit,
separate from the earlier corrected diagnostic host supervisor and separate
from the missing Task4 action. A passing transfer result must not erase it.
The candidate's unload must be assessed with its own exact process identities.

Freeze the completed result, update bootstrap progress and any changed
PORTING row, and commit only owner-ready paths on main. No push. None of
these component checks substitutes for the four Simulator acceptance checks.
