# Original lsd volume-attribute contract

Read-only analysis identifies a narrow repair for lsd's measured mount request.
It changes no provider, Status blocker, ledger count or runtime gate. Evidence:
`.cache/evidence/kernel-volume-attributes-contract-20261028-r1/report.md`.
The report verifies both nine-file bootstrap handoffs and all846 payloads of
composition800519f4, with pinned CoreServicesInternal/CoreFoundation instructions
and file:line citations from the read-only XNU xnu-12377.1.9 clone.

The measured request is common0x80000200, volume0xc0062000, other masks0,
options9 and capacity904. It requests RETURNED_ATTRS/CRTIME plus
VOL_INFO/ATTRIBUTES/UUID/CAPABILITIES/NAME, with NOFOLLOW/PACK_INVAL_ATTRS.
VOL_INFO has no payload; MOUNTFLAGS is absent. The packed fixed region is136
bytes, followed by four-byte-aligned name storage. For unavailable name under
PACK_INVAL, the full minimal record is140 bytes: reference at40 has relative
offset96 and NUL-inclusive length1, pointing to zero bytes136–139.

The pinned MountInfoPrepare decoder requires returned volume CAPABILITIES at
buffer+8 bit17. Creation time, name, UUID and attribute masks are optional.
Capabilities occupy bytes48–79; individual capability validity starts at64.
An explicitly unknown descriptor has all capability values and validity words
zero. Its presence asserts no filesystem feature or interface support. A
candidate response can return common RETURNED_ATTRS and volume CAPABILITIES,
while clearing unavailable optional bits and packing their invalid slots.
Original consumption of that candidate remains unmeasured.

This can advance preparation but does not promise a nonnull VolumeID. On
preparation success, CSI0x1cf4b calls MountInfoGetMountID; getter0x26a4f reads
the first FSID word at selected statfs+0x30, and0x1cf50 stores it at attributes
+0x70. The measured selected row40 has FSID(0,0). Zero takes the constructor's
null branch even if a real APFS UUID is available; UUID does not feed this
getter. Do not replace FSID with a UUID hash, inode, device number, Linux mount
attachment ID or constant.

The implementation plan preserves XNU selector validation, four-byte packing,
returned-mask/invalid-field rules, buffer sizing and real backend errors. C
execution tests should cover the exact140-byte record, general subsets, string
references, truncation/fullsize and untouched tails, invalid requests and
nonvolume behavior. Rebuild only filesystem objects in paired host/simulator
adapters from the complete current composition, retaining diagnostic objects,
then freeze a complete read-only snapshot for separate bootstrap receipt.

The next owned original measurement joins syscall0 and the actual returned
bytes to preparation's true/non-null result, the FSID getter/store, VolumeID
and registration. The selected descriptor's fstatfs bytes and mount association
can establish whether coherent existing identity forwarding is possible. If
the real source is zero, a separately justified mounted-filesystem identity
backend is needed. This analysis authorizes no invented identity or broader
registry implementation.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
