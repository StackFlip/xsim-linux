## Status
Blocker: The composed server links offline, but ordinary builder integration and behavioral validation remain incomplete.
Evidence: .cache/large/native-dormant-server-composition-v30/snapshot.json
Next: Integrate the reviewed receive/Call-envelope boundary and ordinary build inputs while keeping trusted launch configuration, ROOT admission and policy effects disabled.

## Offline composition gate

Frozen snapshot SHA-256
`f5ef86489ed709527192b015f2668fa1b0aaaaa70f38b8406e098260fe368d03`
contains 209 read-only payloads and passes the shared snapshot verifier. The
verification record is
`.cache/evidence/native-dormant-server-composition-v30/verification.json`.

Six reviewed patches apply to the retained v27 server sources with zero fuzz
and no offsets, in this order: task policy state v28, thread policy v28, thread
observer ABI v28, fresh launch v29, retained policy admission v29, and received
message ownership v30. All 120 translation units rebuild, both static archives
are rebuilt, and the complete host server links without an unresolved link
error. No production source correction was needed.

The linked ELF has SHA-256
`28db901cf5373e4f0151e56d8b484f2066d65cbbd16eee903494fc97a1607eff`.
It is preserved as the non-executable payload `offline-output/darlingserver`
inside the snapshot. The complete isolated source and build remain read-only
under `.cache/large/native-dormant-server-composition-v30-work/`.

No server, provider or probe was executed. No live container, prefix,
installation, Apple runtime file or local XNU reference was changed. This is
a compile/link gate, not runtime or UI acceptance. Repository tests were not
rerun for this composition-only task.

## Input and build provenance

All four input snapshots passed shared verification before use: v27c diagnostic
baseline `5886e9fb`, admission v2 `53fe9883`, fresh launch `f4a18ce6`, and
received ownership v2 `cb90bcff`. The report records their complete hashes and
the six patch hashes. Composed admission, fresh-launch and received-ownership
files match the frozen candidates. Task/thread prerequisite input hashes match
the frozen admission record.

The retained v27 server hash `9e5c15df` and all 21 baseline patch identities
match the frozen v27 records. Support and wrapper contents match their recorded
hashes. The generic `server-provenance.json` in the frozen provider describes
historical v16; it is not the v27 build record. The current comparison uses the
retained v27 build provenance, frozen `task-special-sources.json`, and frozen
v27 ELF identity. The complete historical baseline source tree was not itself
packaged in that provider snapshot. Hash inventories now record the retained
inputs used for this build; they do not retroactively establish every source
byte used in the historical v27 build.

The isolated build uses the original Ninja compile definitions, include order,
object order and archive/link flags, with paths remapped into the fresh work
directory. It reuses retained generated MIG, RPC and rt-signal headers without
executing generators. All task/thread header consumers are rebuilt. Five new
units are explicitly compiled and linked: `thread-policy-linux.cpp`,
`fresh-launch.cpp`, `policy-admission.cpp`, `policy-target.cpp`, and
`received-rights.cpp`.

Host clang 18.1.3 and libstdc++ package versions match the recorded compiler
and C++ library packages. This does not reproduce the entire original builder
image or establish identical binary output. The snapshot retains tool hashes,
host package versions, hashes for 1,203 actual compiler dependency paths,
per-command arguments, stdout/stderr, exit codes and elapsed times, plus object
and ELF identities.

## Retained initial failures

The first preparation assertion compared current v27 provenance to the
historical generic v16 record and failed before source copying or patching.
The comparison was corrected to use the current frozen v27 identities.

The first isolated build script remapped `/workspace/native` inside nine
relative object output names. Those compilers could not open their output
files; the other 111 units compiled. Correcting only the output arguments and
recompiling those nine units allowed both archives and the complete link to
finish. Original commands and errors remain in the snapshot.

The first symbol audit searched for nonexistent weak lease symbols. The
corrected audit verifies the actual strong lease functions and their
unsupported bodies. These failures concern preparation/build/audit scripts,
not candidate production changes. Outer script elapsed times were not
captured; substantive verification, patch, compile, archive, link and inspection
commands have individual elapsed records.

## Remaining integration

The configured trusted-chain factory still returns empty. ROOT task creation
still rejects, and task/thread lease begin/end still return
`KERN_NOT_SUPPORTED`. No policy capability or scheduling effect was added.
Received ownership is composed into the receive path, but its behavior in the
complete server has not been exercised by this gate.

The ordinary builder still needs explicit integration of these source units
and verified inputs. The next receive/Call-envelope work must preserve the
reviewed descriptor ownership contract. Fresh-root authentication, atomic
registry publication, private abort, lifecycle/operation ordering and actual
policy effects remain separate work. A successful offline link does not
authorize installation, policy admission, original UI startup or any of the
four Simulator acceptance checks.
