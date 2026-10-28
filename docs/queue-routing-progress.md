## Status
Blocker: None current; the original launchd import stall recorded here is past, since original launchd_sim now spawns launchctl and lsd, and no measured run has failed in named IOHID workloop scheduling since.
Evidence: .cache/evidence/native-manager-priority-v17c/verification.json
Next: Reopen this note only when a measured original run fails in this component again; live blockers are in docs/metrics/current-blockers.md.

## Actual queue ownership

Accepted v14 confined its workqueue/workloop calls to the selected xsim
engine to deliver actual process events. A genuine host legacy manager creates
its descriptor with public guarded_kqueue_np. Its first QoS event registration
then reached the selected engine with an uninitialized queue map and exited1.
An owned diagnostic wrapper that changed only creation to the selected engine
received the exact Mach payload and exited0 in0.265 seconds. The two records
are `native-muxed-manager-v14/host-mach-trace.json` and
`native-muxed-manager-v14/host-mach-selected.json` under `.cache/evidence/`.
Display independently captures the actual IOSurface host fault at map_lookup,
with a NULL map pointer and fd3. Its evidence is
`.cache/evidence/display-v14-iosurface-fault/actual-host-fault.json`.

A global public-entrypoint routing experiment builds and passes74 tests, but
fresh Darling initialization leaves the original host child waiting in its
real liblaunch getsocket RPC and never creates shellspawn. That experiment
is rejected. Its frozen snapshot and initializer frames remain in
`native-public-queue-candidate-v15` and
`.cache/evidence/native-public-queue-initializer-v15/verification.json`.

The scoped candidate checks registry membership under the actual queue
publication mutex. It sends QoS operations to that queue's engine. Public
creation remains in its original route. Host public queues belong to the
coalesced engine; the measured platform7 public queues belong to the selected
engine. The first diagnostic assumed otherwise and failed its own ownership
assertion. The corrected diagnostic measures membership before testing
delivery through both public event ABIs and QoS.

The modern translated kernel table now includes Darling's two trailing queue
callbacks at offsets0x88 and0x90. Queue close selects the owning registry;
ordinary monitored-fd close reaches both registries. The genuine legacy
initialization table remains intact. An uninitialized selected registry
rejects lookup with EBADF9 instead of dereferencing NULL. Unknown features
retain their unsupported errors.

## Focused results and handoff

Fresh Darling initialization passes on server13334. The unchanged frozen
host Mach source receives its exact payload and exits0 without an observer.
Host and platform7 diagnostics each deliver three actual pipe payloads,
clean up monitored descriptors and verify real queue close with EBADF9.
Evidence is `.cache/evidence/native-public-queue-focused-v15b/`.
The same platform7 original Mach-send source still times out during its
registration wait and exits9. Provider trace records the original version2
setup, its three callbacks, queue3 and subsequent real WORKQ operations.

The metadata-only handoff is
`.cache/large/native-queue-routing-provider-v15b-handoff/snapshot.json`, SHA-256
`637fb4292b0ee1a2698119646f7b0021749943b7794d372acb0a9e262b8e4e20`.
Its149 payloads exactly match predecessor `bc321dce`; it adds the explicit
`runtime_apple_files_modified:false` attestation omitted from that manifest.
The shared preflight passes in
`.cache/evidence/native-queue-routing-release-preflight-v15b/verification.json`.
Only the host and simulator xsim adapters differ from accepted v14. This is
a provisional component handoff. It does not prove original source arming,
daemon lifecycle, SpringBoard, an iOS app, input or GUI acceptance.
