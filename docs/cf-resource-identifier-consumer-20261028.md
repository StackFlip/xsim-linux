# CoreFoundation resource identifier consumer preparation

The later [pinned consumer decoding](cf-resource-identifier-decoder-20261028.md)
resolves the offline-image gap below. These earlier availability checks remain
historical. The static constructor consumes FILEID and mount ID/FSID; the live
mapped consumer and its actual decoded output still need authentication.

Original availability checks, retained disassembly excerpts and input hashes are
under `.cache/evidence/cf-resource-identifier-consumer-20261028-r1/`. A later
background-search notification reports exit2/read errors and no additional
pinned image; the consumer-analysis gap remains unchanged.

Key-specific analysis is blocked by missing locally accessible pinned consumer bytes. No conclusion that FILEID, LINKID, PARENTID or CLONEID is required, sufficient or safely absent for NSURLFileResourceIdentifierKey follows. Confidence in that limitation is high. This is preparation only, no original runtime advance.

The requested small evidence-path final-request-join.json is absent. Its actual retained large-path counterpart was read and hashes to 837680e6b561ac293757aa383190d0c95ae0eedb40b0c9d7b161b47c8bedaabd. The request is common0xd61f9e0d/volume0/directory5/file1/fork0x350/options0x25. FILEID0x02000000 and PARENTID0x04000000 are common fields; LINKID0x10 and CLONEID0x100 are extended fork-word fields. Request presence proves selection for broad metadata, not a dependency of this key.

## Missing analysis input

Exact pinned CoreFoundation universal image SHA256 ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9, x86_64 fat offset16384, text VM0. Expected host path:
`/mnt/DATA/xsim-linux-cache/host-runtime-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation`.
That path is absent. The equivalent runtime26-mount and three named auxiliary host mount paths are absent too; availability.json records each. thin-x86_64 contains only logd and its database files. The checked retained analysis filenames supply CoreServices disassembly, not the CoreFoundation returned-mask decoder. Foundation's equivalent host path is also absent; its image hash is not provided by this registration configuration. CoreFoundation/Foundation UUIDs are unavailable from these consumed pins. Do not invent UUIDs or substitute an older open-source CoreFoundation or Darling Foundation consumer. The retained CoreFoundation reference source is not the pinned original image.

## Decoded outer consumer and error sites

These are retained CoreServices x86_64 disassembly, image SHA256 f5c71c6e76b7564fac5342fb7be146862975ee07694aac8bd2c32f0f3e5207be, not a newly disassembled binary. UUID unavailable in consumed receipts. Prior llvm-objdump command and exit0/elapsed4.815543184000489seconds are in the pinned core-disassembly.exit receipt. Extracted instructions and their original line numbers are in the large directory. Historical run5 mappings authenticate FSNode resource entry at VM0xf637. No new mapping read occurred.

* VM0xe636 loads NSURLFileResourceIdentifierKey, 0xe650 sets r8d=1, 0xe656 zeros r9d, 0xe659 calls objc_msgSend; 0xe65f `84 c0 testb %al,%al`, 0xe661 `74 4b je 0xe6ae` rejects false. This is the key-specific outer call, not its attribute decoder.
* FSNode VM0xf6df `41 f6 c7 01 testb $1,%r15b`; 0xf6e3 `0f 85 31 01 00 00 jne 0xf81a`. Option1 selects the uncached property path. The other path calls __CFURLCopyResourcePropertyForKeyFromCache at0xf70e; cache absence here must not be mistaken for a returned-mask fallback.
* VM0xf83e tests the saved error-out pointer. VM0xf845 `48 0f 44 cb cmoveq %rbx,%rcx` passes null when the caller supplied null. VM0xf857 `e8 6a eb 1b 00 callq 0x1ce3c6`, symbol stub CFURLCopyResourcePropertyForKey. VM0xf863 saves AL to rbp-0x41, 0xf866 tests AL. These are the nearest decoded entry/return sites around the unavailable CF consumer.
* With error-out null and AL false, 0xf894 `0f 84 f8 00 00 00 je 0xf992` leads to `31 db xorl %ebx,%ebx`; 0xf9ae moves EBX to EAX. With a nonnull error-out and false result, 0xf87c branches to0xf979, which propagates the CF error object through0xf985 before the same false return. No NSError object continuity from the null-error-out call is established.
* A distinct path reaches0xf8eb, checks the value pointer and option bit2, and if no acceptable value with an error-out supplied, builds NSOSStatusErrorDomain -10813 at0xf924. This is an outer missing-value error path, not evidence that any individual requested ID caused it. The historical later registration -10813 cannot identify an internal CF field dependency.

## Kernel contract versus key requirements

XNU read-only xnu-12377.1.9, HEAD f6217f891ac0bb64f3d375211650a4c1ff8ca1ea. Full source prefix `/home/sal/repo/apple-oss-distributions/xnu/`.
`bsd/vfs/vfs_attrlist.c:2877-2914` attempts alternate data and, with RETURNED_ATTRS and without PACK_INVAL, clears unsupported selectors through getattrlist_fixupattrs; without RETURNED_ATTRS it returns EINVAL. PACK_INVAL has different packing rules. `:3039-3074` reserves the returned attribute set and packs common, applicable directory/file, then extended fields. `bsd/sys/attr.h:449-450,460,565,569` defines the four ID bits and RETURNED_ATTRS. `vfs_attrlist.c:2445-2455` packs LINKID from va_linkid or va_fileid. This kernel fallback does not prove the CoreFoundation key uses LINKID.

Thus unavailable ID fields can be omitted under the syscall's partial-result contract, with returned bits and compact fixed-field decoding consistent. Which omission still permits this key to construct a value remains UNKNOWN. Do not infer that all four requested IDs are mandatory or that FILEID alone succeeds. No provider implementation is proposed.

## Minimal continuation

First make the already pinned image available through an offline analysis copy or an existing host read-only mount, without entering a live owner domain. Verify full universal-image hash, x86_64 slice UUID and fat offset before using any VA. Follow CFURLCopyResourcePropertyForKey's key dispatch for NSURLFileResourceIdentifierKey into the literal request producer and returned-mask decoder. Record the bit test guarding each consumed ID, dynamic cursor advance, value constructor and missing-bit/error target. This is the missing analysis, rather than an instruction to remount now.

For a later separately authorized owner measurement, the nearest currently decoded original result site is CoreServices0xf863, before AL is changed. Capture AL, output at rbp-0x58 and the already scoped request's returned masks/full bytes; pair with caller0xe65f. A truthful differential can compare successful partial results with all four IDs absent versus the same object with proved FILEID only, then FILEID plus LINKID if genuinely supported, retaining PARENTID/CLONEID absent. This is a proposed experiment, not proof that any variant succeeds, not permission to fabricate IDs, and not a replay of the closed mount-path round. Prefer locating the missing original CF branch first; add no provider simply to satisfy the broad request. Bootstrap's volume-selection/statx/rejection round and display's finite-selector round remain independent and untouched.

## Scope and stops

No tests, probes, original execution, container operations, proc sampling, attachment/signals, mounts, builds, installations, tracked edits, commits or delegation. Only this evidence directory and its corresponding large directory were written. No gate, metric or Blocker line changes. No new filter/capacity stop occurred. continuation-rules.txt preserves CLAUDE.md verbatim, including Codex then Claude then GLM-5.3, unchanged-brief filter handling and the persistent all-three-rejection stop. All inherited stops and closed rounds remain binding. No continuation is dispatched here. Commit not applicable.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
