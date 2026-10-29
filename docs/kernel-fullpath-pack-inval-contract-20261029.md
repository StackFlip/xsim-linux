# FULLPATH packed-invalid contract and recipient handoff

Offline preparation, 2026-10-29. No implementation, container, build, test, probe,
original round, index, commit, Blocker, PORTING, metric or acceptance change.
Commit pending coordinator. Original lsd SHA is pinned in `image-provider-pins.json` below.

## Verified demand and lineage

Commit `80ebb11692cebb0be31c14a2217446e8d75e05f0` and evidence directory
`.cache/evidence/display-getattrlist-backend-20261029-r4/` establish the demand.
Read `report.md`, `getattrlist-backend-join.json`, `installed-lineage.json` and
`static-sites.txt` together. Original lsd8088/birth2568751 supplies
`050000000a00008800000000000000000000000000000000`, options `0x29`, capacity1084,
and `/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/display-liblaunch-spawn-contract-20261027-r1/device/data/var/db/lsd`.
The unchanged public kernel is `c0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61`.
Mapped simulator adapter `9a475058e95639dd5cb34b23f1e64f5976354c9c7b656186071fe3eec7c91572`
executes getattrlist+0x2c70, getattrlistat+0x2330, copies all24 attribute bytes,
then tests options against complement0x25 at+0x2527 and returns raw-45 at+0x2810.
The legacy call+0x2402 is not taken. No metadata lookup or output copy occurs;
all1084 output bytes remain identical. Original cerror subsequently yields-1/45.
Original lsd continues and systemContainerURL returns nonnull. This failure is
measured demand, not proof of the current registration blocker or API outcome.

`DATA/` means `/mnt/DATA/xsim-linux-cache/`. Recipient `DATA/display-lsd-r10/provider/snapshot.json` hashes to
`202ba9754324eb33ec12ad76b59a994734e4a03e500c5e856c48ff92f5cd9806`;
its capsule snapshot is `87938708d235e7757686ba9a4a90ae27f453d9f095a7efe7f206281125e65e89`.
Capsule `composition.json` traces the unchanged adapters to
`DATA/bootstrap-lsd-user-manager-20261026-r52/capsule/`, snapshot
`8388ea94c4ef89fe79c71a638aa7ed57e3317029e3b550e85a571801419a2c77`.
Server is `b8940fae0ffc5d261b76994967769cb6a342d1286ddbc139faeac158a73ee406`.
Historical `DATA/native-getattrlist-extended-v84-provider-r1/source/native/filesystem.c`
SHA `46fef3989c94d4628169120825c4d2e33b2fdb28da4b9038ab06794f3aabf7ff`
has the matching option rejection at123-150, single-descriptor path at154-196,
and FULLPATH-only mask/12-byte fixed record at198-215. Its snapshot is
`0cb204e014a99b990bec859f682f313c06b9b355cc9f468d0f75ca1738ea7455`;
`evidence/prior-round/v84-build.json:146-148` pins source commit96dcd8f and object.
Provider simulator9812f758 differs from installed9a475058. Historical source
explains the shortcut; authenticated installed code proves execution. Complete
relink provenance through subsequent recipient changes is unproved.

Current `native/filesystem.c`, SHA `274ce58a74ce85d0a3210a74fa955f0ed8ef9ea53d8043ce557ecb5eec31eb92`,
already implements general validity/invalid-slot packing at223-390, including
statx masks, optional descriptor FSID and unavailable fields. FULLPATH bypasses
it at401-408 and retains the old rejection at426, exact-mask guard at479 and
12-byte record at485-492. Merely accepting/stripping0x8 still hits the mask guard;
removing that guard would emit the wrong layout. General packing also lacks
DEVID and FULLPATH in its allowed mask/width table, so rerouting alone fails.
`native/filesystem_private_dispatch.c`, SHA `6cc46d65919259b7c3571d0d0f58adbb61e986f19a3191ff8d4f33faf4664aae`,
pins objects at53-73, gets stat identity at76-91 and filesystem identity at
168-183. It does not implement this attrlist record or prove display receiving.

## Primary-source contract

All XNU citations refer to read-only `/home/sal/repo/apple-oss-distributions/xnu`,
tag `xnu-12377.1.9`, revision `f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`.
This is the local 26.0 reference; exact iOS26.5 kernel equivalence is unverified.
`bsd/sys/attr.h:82-108,413-416,451-460` decodes count5/reserved0,
common0x8800000a: DEVID0x2, OBJTYPE0x8, FULLPATH0x08000000,
RETURNED_ATTRS0x80000000; all other groups zero. It requests no FSID or FILEID.
Options are final-component NOFOLLOW0x1, PACK_INVAL0x8, CMN_EXTENDED0x20;
REPORT_FULLSIZE0x4 is absent (`attr.h:45-56`). Zero fork adds no extended fields.
`bsd/vfs/vfs_attrlist.c:3267,3346-3374` requires RETURNED_ATTRS for PACK_INVAL,
rejects incompatible fork usage with EINVAL and zeros unavailable vnode data.
`:2872-2906` keeps requested slots, fixes a separate validity mask and returns
EINVAL for unsupported required data without RETURNED_ATTRS. `:3096-3105`
marks RETURNED_ATTRS and intersects actual/common validity for packed-invalid.
Invalid values occupy their ABI width with initialized placeholders and clear
validity bits; a zero value alone does not mean unavailable.

For this request, fixed offsets are derived from `attr.h:94-108` and
`vfs_attrlist.c:552-554,1740-1779,2091-2095,3045-3051`:

| Offset | Width | Content |
| --- | --- | --- |
| 0 | 4 | Record length |
| 4 | 20 | Returned common/volume/directory/file/fork masks |
| 24 | 4 | DEVID, zero if unavailable, with bit0x2 clear |
| 28 | 4 | Darwin object type, directory VDIR2 only after actual metadata |
| 32 | 8 | FULLPATH attrreference, signed offset8, NUL-inclusive length L |
| 40 | round4(L) | Canonical guest path including NUL, then zero padding |

Returned common is0x88000008 for type/path, or0x8800000a with proved DEVID; other words are zero.
`vfs_attrlist.c:255-275,290-323` makes offsets relative to each reference,
includes NUL and four-byte alignment. VDIR2 is `bsd/sys/vnode.h:91-95`.
Total T=40+round4(L); the historical12+round4(L) record is wrong here.
`:2948-2953,3045-3051,3094-3112` allocates the full nonbulk record, bounds
copyout to min(capacity,T), and propagates uiomove errors. The actual nonbulk
length expression is min(allocated,needed) without REPORT_FULLSIZE; both equal T
here, even for short output. Do not substitute min(capacity,T) in the header
based on the nearby compatibility comment or the separate volume path.
Capacity0-3 gives ERANGE (`:3278-3279`); capacity4 through T-1 copies a truncated
prefix with success if writable, without guaranteeing a copied path NUL.
Copy faults return EFAULT (`bsd/kern/kern_subr.c:221-237,273-300`); do not promise
atomic output. Preserve lookup/access/path errors (`:2747-2750,3559-3562` above).

## Proposed implementation, uncertainty and future handoff

Extend the recipient's authored FULLPATH producer for this common subset and
options contract. Share existing packing helpers only where their behavior
matches the above. Keep one O_PATH descriptor open through type/path collection;
retain checked inverse namespace conversion, final NOFOLLOW, unlink checks,
descriptor-relative lookup and truthful errors. Never reopen a textual path to
obtain identity or claim wider extended/volume support from a zero fork word.
Existing descriptor fstat supplies mode/type and link count; readlink plus checked
unexpand supplies FULLPATH. Neither value was reached by the measured rejection.
DEVID must remain unavailable here until a consistent backend is proved. XNU's
native vnode path normally obtains it from the mount (`:1742-1745`); the port's
missing guest identity is a compatibility limit. Raw Linux st_dev, mount ID,
APFS IDs or invented IDs cannot fill it. Apple acceptance of partial data is unknown.

If DEVID is later valid, preserve equality with the same object's stat.st_dev
and low word of common FSID/fstatfs, and stable identity across clients/attachments
within the documented domain. Current private dispatch uses the shared registry;
`native/filesystem_identity.c:6-20` checks server epoch/nonzero low word.
The FUSE-only registry cannot silently cover an unproved DATA filesystem type.
Do not transplant it into display or alter unrelated server policy for this fix.
`tools/build_filesystem_identity.py:129-140,166-190` and retained
`DATA/filesystem-identity-recipient-route-20261029-r1/paired-r5/protocol-comparison.json`
preserve main_image_commit86, csops_status87 and append filesystem_identity88.
An adapter using88 requires the matching server and complete generated-table
equality; existing display b8940fae is not evidence of88 support. Adapter-only
partial packing needs no new RPC. Keep identity receiving as a separate scope.

Future kernel brief: authenticate the actual display composition and reconstruct
its source/object/link inputs; change authored filesystem.c plus a reproducible
recipient-derived builder and independent decoder tests. Preserve every unrelated
recipient object/export/interposition and helper offset; prove raw220/476 route
to the new host/simulator producers. Do not rebuild all current main over display.
Freeze both adapters and any required authored dependencies in a new read-only
snapshot with every SHA, source/build/toolchain manifests, exports, exact delta,
protocol comparison and rollback pins. If exact composition reproduction or
safe symbol routing cannot be proved, report that limit and withhold receiving.
Future controls must independently decode the bytes above, verify capacity1084,
0/3/4/23/24/31/32/39/40/T-1/T/T+1 and canaries, relative references, NUL/padding,
PACK_INVAL without RETURNED_ATTRS, with/without0x8, forced unavailable DEVID,
unknown options, no-follow symlinks, bad pointers, lookup/access/unlink/rename,
and unchanged FULLPATH-only/non-FULLPATH routes. Verify valid identity equality
only where its backend is supported; no encoder-derived expected decoder.

Separate display brief: qualify any observer offline under rule10, receive only
the frozen compatible snapshot in display's own prefix, and join authenticated
original lsd arguments to raw/public returns, full output and independent decode,
then original consumer behavior and following request. Record image/provider
hashes, commands/exits/time, every attempt and restoration. Does original lsd
accept valid type/path with DEVID unavailable, and what request/result follows?
No original acceptance, registration success or gate advance follows. Stops return
to coordinator under CLAUDE.md; saved stops and GLM small-task-only restriction
through2026-11-02T10:00Z remain in force.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
