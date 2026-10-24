# Mapdb diagnostic contract v2

The immutable r32 capture still fails its frozen v1 oracle with exit 1 at
lines 2225, 2242 and 2259. Deferred request destruction frees reply-port
objects before the final queue-removal observation. The message recorder
retains their numeric token/object history. That mismatch between the
formatter and oracle does not establish a runtime use-after-free.

V2 applies only to newly emitted JSON rows with `mapdb_schema_version=2`.
The new oracle rejects missing or mixed versions. It does not reinterpret
old captures. The selector remains `mapdb-v1`, with the same exact ID, bits,
300-byte size and NUL-terminated method. The binary state remains version 1
and 64 bytes. Mach messages, generated RPC ABI, outcomes, synchronous writes,
limits, drops, deadlines and shutdown semantics are unchanged.

Common message rows add `destination_reference_object`,
`destination_reference_kind` and `reply_port_reference_kind`. `ACTIVE` means
a current instrumented object snapshot. It does not mean `ip_active`, a
held right or dispatch. `HISTORICAL` means a previously observed exact
token/object pair retained by that message. `UNKNOWN` carries neither.
Translation and posting supply current destination snapshots. Request
translation supplies the current reply-port snapshot. Queue and other
message rows retain history. Historical references may follow actual port
retirement but cannot create or revive a lifetime, replace a message endpoint,
change its object or conceal a stale active snapshot. Concrete reply-right
entry and consumption proof remains required. Task, port and kmsg retirement
remain distinct actual observations.
Task retirement uses its recorded process/task/epoch tuple. Epoch numbers are
local to a process, and a later process can reuse both a task address and an
epoch number. Missing process or epoch provenance remains a conservative
wildcard rather than proof of a new lifetime.

The additive `receive-state` stage records a current port under its existing
lock, after that port has entered the selected recorder's bounded table.
It carries `port_token`, `port_object`, `observation_site`, `receive_active`,
`receive_name_raw`, `receive_kind`, `receive_space`,
`receive_space_task_raw`, `receive_destination_raw`, `receive_kotype` and
`owner_identity="UNKNOWN"`. It carries no message or receiving actor claim.
The oracle treats its port as a current reference, including rejection after
retirement. Raw task and forwarding addresses supply no lifetime or identity
proof.

The classifier checks active state and receive name before interpreting the
port's receive-space/destination union. An inactive union is not interpreted.
An active unnamed port is limbo or in transit according to its destination.
A named port distinguishes kernel, reply, user and null spaces. The raw
`is_task` address is copied only from a named user space and is never
dereferenced. No new space or task lock is acquired under the port lock.
No new owner identity is inferred. Existing process/task/audit/epoch
observations retain their original proof requirements.

Sites cover a separate locked observation after translation, posting,
MOVE_RECEIVE before clearing, backup destruction before clearing, actual
transit linking and receive-right copyout after binding. The translation row
emits before its separate state observation, so the lifetime is already
introduced. The two samples have different observation times. Transfer or
acquisition of a receive right does not deliver any message queued on it.

Only explicitly enabled mapdb diagnostics emit these records. The existing
2048-entry port table bounds selection; the observer creates no entries.
Finite scans and recorder locking add opt-in cost, and translation adds one
port-lock sample. Extra records consume the existing capture budget and may
truthfully censor it. Pre-selection transfer/allocation, uninstrumented state
changes and raw-address reuse remain unknown. Ordinary shutdown may leave
termination 0. An authenticated stopped writer and measured equal hash/size
samples establish quiescence; no final state is invented.

Frozen-source semantics and real qualification evidence are under
`.cache/evidence/native-mapdb-routing-contract-20261024-r2/`. Its report lists
the exact measured states and unqualified branches. The original Preferences
destination, activation path, receiver, dispatch and reply remain unknown
until bootstrap measures a fresh original request. The old unnamed snapshots
already rule out merely losing the process join for an observed nonzero
receive name. Backup forwarding of a naked receive right is source-consistent
with the later unnamed clear and named destruction, but remains an inference
about that original run.

Read-only XNU `xnu-12377.1.9`, `osfmk/ipc/ipc_kmsg.c:1363`, describes cleaning
queued messages before removal. `osfmk/ipc/ipc_port.h:445` gates receive-space
access on port state and locking. `osfmk/ipc/ipc_port.c:757` and `:1202`
describe limbo and backup-notification forwarding. These are semantic
references, not claims that the running compatibility tree uses that revision.
