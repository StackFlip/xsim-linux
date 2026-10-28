# Bootstrap gate publication

The helper's prelookup records are a live rendezvous, with no crash-recovery
consumer. Remove only `fsync(fd)` from `xsim_gate_publish` in
`native/bootstrap_runtime_launch_gate.h`. Successful publication still requires
the complete write, successful close and exclusive link. Neither the three-second
fixture ready bound nor the 30-second protocol lifetime changes.

## Contract evidence

`native/bootstrap_runtime_launch.c:30` refuses with exit 78 when the gate fails,
before the launch call. The header binds records to the unpredictable 64-hex
nonce, exact argument checksum and current inner PID. Entry rejects any existing
ready, go, abort, consumed or temporary record. Waiting checks the held directory's
device/inode/owner/mode and monotonic lifetime, checks abort before release and
again before consumption, and exclusively publishes consumed before returning
success. These checks are unchanged.

The retained matching-caller controller is
`/mnt/DATA/xsim-linux-cache/bootstrap-matching-caller-20261027-r1/sources/controller.py`.
Its `new_gate`, `message`, `validate_gate` and `verify_numeric_caller` bind a fresh
directory and nonce to a live PID/start time, current NSpid and exact command.
`exact_record` requires the directory identity, regular file, mode 0600, expected
owner, complete length and exact record bytes. It permits only the bounded
same-inode two-link interval while the helper removes `.publishing`.
`validate_gate` requires a descriptor held by the current target, a current
30-second deadline and no stale release/abort/consumption. Reboot or producer
loss cannot recover that live target or restart the protocol from these records.
Persistent leftover records are refused, not replayed. Lost records therefore
cannot authorize a later process.

The controller's separate publisher still calls fsync. That implementation choice
is not a documented crash-recovery requirement, and changing it is outside this
patch. History e4dba7a introduced the helper fsync; 0405a31 tightened exact byte
comparison; b53b5d1 assigned and verified ownership before writing. None adds a
recovery consumer. XNU's read-only reference at
`/home/sal/repo/apple-oss-distributions/xnu/bsd/vfs/vfs_syscalls.c:8819`
implements fsync through `fsync_common(..., MNT_WAIT)`. That establishes a waiting
synchronization operation, not a requirement of this application's live protocol.

## Preserved publication and failure behavior

The helper exclusively creates `.publishing`, assigns and verifies ownership,
and checks that write returned the full length. Any short or failed write,
owner failure or close failure prevents the link. The exclusive `linkat` cannot
overwrite ready or consumed. Readers can open the published name only after all
bytes were written and the writer closed it. Removing the temporary name leaves
the same complete inode. Link failures still return failure and remove the
temporary name. Existing errno handling, cleanup, identity and consumption checks
are unchanged. Removing fsync removes its durability-only wait and error from
this path; delayed errors reported by write or close still refuse publication.
This does not promise a universal publication latency bound for other filesystem
operations.

## Synthetic verification

Evidence is `.cache/evidence/gate-publication-durability-20261028-r1/`, with DATA
artifacts linked there. Five new tests execute the actual C publisher with real
files and independent reader opens. Pauses after half a write, after close and
after link verify absence before publication and complete same-inode records
afterwards, for ready and consumed. Fault cases cover owner, short/failed write,
close and link refusal, plus exclusive destination/temporary preservation.
Durability interposition either blocks or returns EIO if called. The corrected
publisher completes with zero sync calls. A separate synthetic counterfactual
restores the old fsync expression and proves both injection paths operate: it
holds a complete temporary inode without ready while blocked, and refuses ready
on EIO. No frozen runtime helper is rebuilt.

All 20 affected tests pass: five publication tests, eleven unchanged host
PrelookupGateTests and four unchanged matching-caller controls. Together they
provide the helper-level release, abort, malformed/stale record, directory,
identity, numeric NSpid and real UID controls. Only the matching-caller controls run in aux as root;
no bootstrap or display container is used. Owner receipts preserve ten providers
and retained metadata; the quiet census contains only sleep and census ps, and
aux returns to exited. No original Apple process, provider installation, runtime
helper replacement, admission activation, production prelookup release or full discovery
occurs. Held production stops remain held. The ready-before-try cleanup flaw is
separate and unchanged.

Historical 3.239958711-second latency exceeds the unchanged three-second ready
bound. Its exact blocking syscall remains unrecorded. The two passive replays
capture fsync with `.publishing` present and ready absent, followed by same-inode
publication. These support the correction's mechanism without proving the
historical syscall. All historical evidence and controls remain untouched.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
