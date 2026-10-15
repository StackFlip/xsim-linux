## Status
Blocker: Received-descriptor ownership is reviewed source only, with an offline complete server link but no verified server exception boundary, full Call integration or installed runtime.
Evidence: `.cache/large/bootstrap-message-receive-source-v30-v2/snapshot.json`
Next: Review exception handling and implement bounded Call-envelope rejection against the offline composition before any separately authorized runtime or ROOT integration.

## Reviewed receive-ownership source gate

Frozen source `cb90bcff` contains 24 verified read-only payloads. Independent
review `e9e70130` approves the corrected source slice. The three owned source
files are `native/patches/darlingserver-message-receive-ownership.patch`,
`native/message_receive_probe.cpp` and `tools/verify_message_receive_source.py`.
No builder registers the patch. No provider, container, prefix or Apple file
changed, and no original Apple runtime was executed.

The patch changes pinned Message/MessageQueue and adds a separate received-rights
owner. Each receive slot allocates its inventory before recvmmsg. After the
syscall, every successful result acquires ownership before any message resize,
address processing, queue insertion or exception-based rejection can throw.
Actual reported control lengths are bounded by allocated capacity. Complete
headers and SCM_RIGHTS payloads are parsed with bounded memcpy operations.
Truncation rejects the batch after all delivered descriptors have owners.

Only the actual MessageQueue receive path can mint that ownership. RawControlView
is a separate nonowning parser, so malformed synthetic bytes cannot acquire or
close the integers they contain. This supports kernel-normalized SCM_RIGHTS;
future descriptor-bearing ancillary options need their own owner before use.
Arbitrary malformed kernel bytes cannot establish the existence or location of
hidden installed descriptors.

Received moves, enumeration, extraction and destruction use the inventory,
independent of later raw ancillary mutations. Extraction and explicit empty
relinquishment cannot reclaim ownership from stale raw bytes. Rewriting received
ownership or directly retransmitting a received Message is refused. Existing
outbound ownership remains separate. The pinned push_reply transfer constructs
an outbound owner before the received Message relinquishes without allocation
or a throwing operation.

## Local host evidence

The verifier compiles both full pinned translation units and retains their
preprocessed inputs, objects, dependency hashes and exact commands. Its UBSan
fixture executes the production functions on its own Linux socket pairs and
pipes. It creates no child processes and invokes no Darling, container or
provider. Wrappers observe actual kernel receive results and inject allocation
failures; they do not fabricate ownership.

The controls prove actual credentials, CLOEXEC, matching pipe identity and real
byte transfer. Linux normalizes two sent rights headers into one header with
two distinct installed descriptors. Sender-owned copies remain open. Moves,
self-move, replacement of an occupied owner, extraction, raw-view corruption,
failed outbound construction/adoption and successful transfer all preserve
exact-once descriptor cleanup.

Failure at each of 16 Message buffer and 16 inventory allocations occurs before
any receive syscall. Control-buffer allocation failure also leaves the datagram
available for a later receive. Four messages returned in one batch retain all
rights before queue allocation can fail: the first failure leaves zero queued,
and the next leaves one queued. Every unqueued right closes once; queued rights
remain alive until their owners are destroyed. Actual control truncation returns
four installed rights from the first message and one from the second, all closed
on rejection. Payload truncation, no-rights and EAGAIN controls pass. Open-file
descriptor counts return to baseline. An intentional negative compilation proves
external callers cannot invoke the private ownership-adoption method.

Review `fe06b225` found inherited undefined behavior in outbound
replaceDescriptors(empty): it formed CMSG_DATA from a null descriptor header
even for a zero-byte copy. This was a source finding, not a measured Darling
runtime regression. V2 preserves header removal, then skips the copy when empty.
The new sync-pipe-only Call-style control receives one real descriptor, extracts
it, adopts the empty remaining list into an outbound Message and relinquishes
the receiver. The caller's descriptor survives both Message destructions,
transfers a byte and closes exactly once on explicit caller close. Sender copies
survive. This executes the production Message functions, not the full Call
handler.

Both full translation units and all standalone UBSan controls pass. The final
shared repository suite passes 96 tests in 16.390 seconds. V1's initial 92-test
and later 96-test records remain separate; concurrent signal controls expanded
the shared suite. Frozen v1 `91e462ff` is unchanged, and v2 includes the exact
delta. The source review reran no tests and makes no runtime claim.

## Remaining integration limits

Offline composition `f5ef8648` links received-rights.cpp and rebuilds all 120
translation units, including changed Message-layout consumers; see
[composition notes](server-composition-progress.md). This compile/link gate
executes no server and proves no installed runtime behavior. The current receive
code throws on truncated input;
ownership cleanup alone does not prove the server continues after that exception.
Review the actual exception boundary and full Call-envelope rejection before
accepting malformed-input behavior. Interrupted-RPC descriptor handoff and
server lifecycle cleanup need separately authorized runtime evidence.

The general legacy outbound-growth behavior and push_reply synchronization-pipe
failure paths remain outside this slice. There is no registry change, ROOT
consumer, fresh-launch claim publication, task policy or scheduling activation.
The four Simulator/GUI acceptance checks remain unfulfilled.
