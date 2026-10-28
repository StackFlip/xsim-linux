# Runtime mount identity follow-up

Saved mount-table decoding, event joins and source/binary pins are retained under
`.cache/evidence/kernel-runtime-volume-identity-20261028-r1/`. This source analysis
adds no live operation or runtime result.

Read-only preparation following commit 70f472744f2f6622341343ebece6d302a926218d and docs/kernel-lsd-resource-fields-20261028.md. No tests, probes, original execution, container operations, attachment, signals, mounts, tracked edits, commit or delegation. No original runtime advance, gate change, metrics change or complete-suite claim. Bootstrap's stable-source validation is outside this analysis. Only this evidence directory and its corresponding large directory are written.

## Namespace conclusion

High confidence: runtime26-mount is the exposed Linux FUSE mount root. Its staged source/target inode1 is consistent with APFS-FUSE's synthetic parent directory, not the APFS volume's root inode2 and not the RuntimeRoot directory. Those facts do NOT require physical APFS IDs or a different guest volume association before all identity support can be truthful. A compatibility filesystem can expose its own real, stable file IDs, including a synthetic root, if names, mount membership, FSID and file/link/parent relationships consistently describe that filesystem. No read-only evidence proves Apple requires the backing APFS inode numbering. XNU defines va_fileid as the file's unique ID *in its filesystem*, not an APFS-specific identifier (xnu-12377.1.9, f6217f891ac0bb64f3d375211650a4c1ff8ca1ea, bsd/sys/vnode.h:725-728).

The saved evidence does not yet establish that full consistency. Therefore neither unconditional acceptance of inode1 as the intended resource identity nor a mandatory remap to inode2 is warranted. FILEID1 would be truthful for a proved wrapper object in a consistent compatibility namespace; it would be false if represented as the underlying APFS root's file ID. Receipt inode1 is not the original getattrlist statx payload. Do not promote it into an observed STATX_INO value. PARENTID needs separate proof and remains unavailable.

## What APFS-FUSE actually constructs

Pinned APFS-FUSE revision 66b86bd525e8cb90f9012543be89b1f092b75cf3; the four analyzed source files match HEAD (source-revision-checks.json). ApfsLib/DiskStruct.h:703-704 defines ROOT_DIR_PARENT1 and ROOT_DIR_INO_NUM2. apfsfuse/ApfsFuse.cpp:98-111 synthesizes only inode1's stat metadata: directory0755, nlink2, other fields initially zero. :114-132 reads normal inode metadata from the selected volume and retains inode number, with nlink hardcoded1 and optional UID/GID overrides. It does not rewrite root1 into root2.

Lookup is not a hand-written '/root' alias: ApfsFuse.cpp:368-385 calls LookupName on the supplied parent and exposes the directory record's file_id. ApfsLib/ApfsDir.cpp:422-439,454-466 searches the selected volume's filesystem B-tree by parent/name and reads file_id from the value. ListDirectory at :299-335,351-378 likewise searches records belonging to the supplied inode; ApfsFuse.cpp:553-561 exposes their names/IDs. Thus the driver's synthetic stat for parent1 encloses the volume's directory records; the saved /root path is consistent with an APFS root record beneath it. Source alone does not measure this image's root directory record or RuntimeRoot inode. ROOT_DIR_INO_NUM2 is a constant, not a newly observed payload. No runtime-root reparenting or alternate root selection appears in these callbacks.

Volume selection is independent of that wrapper: g_vol_id/g_xid/g_snap_xid default0 at ApfsFuse.cpp:69-77; options vol/xid/snap are consumed at :689-707; -v at :776-778. GPT defaults to first APFS partition at :854-869; :891-900 initializes the container and selects GetVolume(g_vol_id,...,g_snap_xid). ApfsLib/ApfsContainer.cpp:209-226 resolves nx_fs_oid[index] through the object map and initializes a volume or requested snapshot. Saved run5/restored-startup/servers-before.json lists FUSE PID24 at /ios-mount-root and PID38 at runtime26-mount, both '-o ro,allow_other /runtime-image.dmg', without vol/xid/snap overrides. That supports default index0 under this source, not a measured volume UUID, APFS object map or executable-to-source build identity.

Current on-disk FUSE binary SHA256 606cec6994f2539ef6466a1813046a222890b30c7404f759c4a3ccede9bab2b3 is an analysis pin only; no saved historical executable hash was found in the consumed receipts. The saved process argv is not executable-byte authentication. PORTING.md records LZFSE submodule e634ca58b4821d9f3d560cdc6df5dec02ffc93fd. No rebuild or live authentication occurred.

## Mount objects and saved selection

runtime-stage.json SHA256 970d215c2ab465863937a797a8a94b62017a5b190315235abae112e077b61cf6 records mount1425, device0:126, root '/', source /runtime-image.dmg, read-only FUSE. Staged bind1606 has the same device/root/source and source/target stat device126/inode1. Mount object1606 is a different attachment of the same exposed filesystem root. Neither mount number nor Linux device number is a file ID. The containing host DATA filesystem and b54p overlay are separate; the host '..' crossing a mounted root cannot supply its Darwin parent ID.

APFS root2 under '/root' and the nested root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot are distinct directories. RuntimeRoot contains Simulator userland; a directory named RuntimeRoot is not automatically a filesystem mount root. A bind of RuntimeRoot would be another deliberate guest volume presentation, not an evidence-mandated correction and not proof of its APFS identity.

final-request-join.json SHA256 837680e6b561ac293757aa383190d0c95ae0eedb40b0c9d7b161b47c8bedaabd authenticates original lsd6899/start1060742, thread[6899,6899,0]. Events7/11/15 return47 entries. Independent decode uses Darwin statfs64 stride2168, FSID offset48, type72, mount88 and source1112 (XNU bsd/sys/mount.h:110-127). All three tables show:

| Index | Mount | FSID signed words | Type |
| --- | --- | --- | --- |
|39|DATA cache|(1121563980,-324224438)|btrfs|
|40|runtime26-mount|(0,0)|fuse|
|41|b54p/mnt/DATA/xsim-linux-cache/runtime26-mount|(850163694,-174723173)|fuse|
|42|/ios-mount-root|(0,0)|fuse|
|44|b54p|(850163694,-174723173)|overlay|

This is an observed table inconsistency: entry41 retains FUSE names but has the overlay's FSID. It does not prove why, nor does it establish a FUSE collision repair. The staging receipt and table metadata were measured at different moments. Preserve both. A zero FSID cannot distinguish the two separately mounted FUSE instances at40/42, even though their image bytes match. Do not substitute an invented FSID.

Event3 requests NSURLVolumeURLKey; event16 returns true/nonzero value/error0, event17 returns volume node140545270796128. Event18 queries that SAME node for NSURLFileResourceIdentifierKey. Event19 at monotonic10815907556782 requests '/mnt/DATA/xsim-linux-cache/runtime26-mount'; events28/29 expand to b54p's staged path,30/31 open fd14,32/33 statx returns0,36 returns-45,37 resource false/null. The exact CF entry-selection instruction, saved CFURL path bytes and FSID comparison are absent. It is not proved that first-match, longest-prefix, FSID matching, cache reuse or a particular table index caused selection. There are no original statfs events in this join, despite qualified statfs observation sites. No new CF decompilation was performed.

## Name and FSID producers

Local reference revision vibedarling997ce8f4c0dcfedef8bdf28fd2571e745e6304dd, external xnu5bd522c8b47ffa1d82ca75582fc482a07689fddf. Paths below are relative to external xnu/darling/src/libsystem_kernel/emulation/src. They match that revision but are NOT proven the exact frozen client's build source by this analysis.

xnu_syscall/bsd/impl/stat/getfsstat.c:34-76 reads /proc/self/mounts, copies source/mount/type strings verbatim, calls raw Linux statfs on the mount string and converts numeric fields. It does not translate mount names to guest volume paths. statfs.c:41-59 first vchroot-expands its input and obtains Linux stats, then :61-99 picks a longest textual mount prefix for names. fstatfs.c:41-50 obtains numeric fields from the fd, then :52-96 uses fdpath plus a mount-prefix search for names. conversion/stat/common.c:99-109 copies Linux f_fsid without an APFS mapping. These reference functions explain a possible namespace mismatch but do not prove the live selected branch or explain entry41's mixed metadata.

Pinned actual adapter filesystem.c, revision9faec39a33836f558dd8dc9b4c8f17c16b0c548d/source hash e57e18f6aed93ec3f23cf28dd5ca90867ce20c1116e4343689ac722159a3ca59, uses fd Linux fstatfs138 for FSID/REALDEVID at :213-218. Its broad request currently rejects earlier at :187-188. APFS-FUSE ApfsFuse.cpp:602-624 ignores the statfs inode, reports container capacities and f_fsid0; Linux syscall and guest field agreement still must be measured. No claim that Linux preserves every userspace statvfs field unchanged follows from source.

## Truthful attribute boundary

The minimal selector/layout correction is independent of choosing wrapper versus APFS-root volume presentation. Recognize FILEID/PARENTID/LINKID/CLONEID, reserve their four uint64 slots in requested fixedsize, and omit unavailable fields for RETURNED_ATTRS without PACK_INVAL. PACK_INVAL keeps zero invalid slots with bits clear; without RETURNED_ATTRS, unavailable fields fail EINVAL. XNU vfs_attrlist.c:2877-2914,2948,3039-3074. This can remove premature ENOTSUP without advertising any new IDs. CoreFoundation acceptance remains an original measurement.

FILEID requires a supported STATX_INO on the actual selected fd AND an established filesystem identity domain. LINKID may fall back to that FILEID (XNU :2445-2455). Synthetic root construction alone does not disqualify that fallback. PARENTID remains unavailable at the mounted root until namespace relationships are proved; do not use covering-host '..', substitute2, or choose a self-parent constant (XNU :2590-2628). CLONEID remains unavailable without actual perfect-clone identity (vnode.h:771). No APFS metadata backend or server-wide volume design is indicated.

## Bounded next owner run after full validation

1. Bootstrap alone, xsim-bootstrap/retained b54p, after coordinator confirms stable-source full-suite validation. It can run alongside display in xsim-display with separate prefixes and output paths. Do not restart/remount/install into display or kernel domains. This plan opens no prior closed capture round; mount-path run5's three-original round remains closed. Preserve every prior stop and source/provider restriction. No new prefix unless providers change.
2. Prepare/qualify the minimal observer in tools/tests against SIGRTMIN+1, breakpoint and fault, then ONE fresh original lsd request to the same volume property/resource boundary, stopping after resource/registration result or existing owner timeout. No automatic replay is part of this plan. Reauthenticate original lsd, ASLR mappings, provider and running FUSE executable/argv; retain DMG and effective volume/snapshot options. Use the existing reversible wrapper-root exposure initially; do not remap to /root or RuntimeRoot speculatively.
3. Join the actual CF-selected table slot or the instruction saving its mount pathname to volume-node identity and event19-equivalent request. Capture selected entry's full2168 bytes, associated file's statfs/FSID and resolved pathname. For the same successful O_PATH fd retain all256 bytes of statx with pointer/mask/result before close, fstatfs bytes and mount association via fdinfo/mountinfo. Compare source mount root, staged attachment, /root and RuntimeRoot only as separately named objects. A parent sample is diagnostic data, not permission to advertise PARENTID.
4. Resolve the narrow inconsistency first: show whether entry41's numeric FSID came from the staged FUSE object or the covering overlay, and whether40/42's zero FSIDs affected CF selection. If a selected guest mount path reopens a different filesystem, correct only that owner's staging/mount-name association so the chosen path reopens the selected root with matching FSID. Derive any mapping from measured objects; do not invent an APFS volume UUID/FSID or switch to inode2 by constant. If wrapper-root association is consistent, retain it; no physical-APFS-ID migration is needed for FILEID/LINKID.
5. Independently qualify the partial-result correction under frozen provider handoff rules, then a separate original resource request can measure returned mask/full bytes, CF consumption/fallback, value/error and registration. Only a measured dependency on a missing ID assigns an identity backend. First measurement may end at the unchanged -45 with namespace facts established; raw syscall0 alone is not resource success. Restore staging and accepted owner, retain exact command/exit/stdout/stderr/elapsed/image/provider pins. No GUI or ledger claim follows preparation.

## Pins and continuation

Historical pins inherited from run5/original-pins.json: original lsd c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1; DMG e27aaecf549c957c7f58c0cdf9ed37b5596297ca5a6c1fd29dd8bf6eb5764a29; frozen provider6ae15b23a16a488d344b1f4b42b0d2469725052458fe68f8e247ec7c3b584825. Actual mapped simulator adapter42ce1ad681fdb7cca4457c8a93c4a1c592eb2926337f5a741e2fdbb5eadbc7ec and clientc0639e7f383a6f04caa1111d7aa5ce0b0fc66769e77c6ae1f44fe16cf73cdd61 are retained in the prior scoped pin checks and saved validations. No original image or entire DMG was rehashed here. input-pins.json pins consumed receipts, local sources and analysis binary; decoded-mount-tables.json retains every decoded row; event-join.json retains event identities; the large directory's source-excerpts.txt has numbered excerpts. Exploratory shell reads are analysis, not runtime receipts. Original command/exit/elapsed remain in saved run5/original-run.json.

continuation-rules.txt preserves CLAUDE.md verbatim, including Codex, Claude, GLM-5.3 provider order, unchanged-brief filter handling, capacity versus ordinary failure, and persistent all-three rejection stops. No rejection/new stop occurred here. No prior stop is lifted. Commit not applicable.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
