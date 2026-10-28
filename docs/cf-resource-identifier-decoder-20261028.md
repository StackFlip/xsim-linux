Source evidence: `.cache/evidence/cf-resource-identifier-consumer-20261028-r2/report.md`.

# Original resource identifier consumer, read-only follow-up

The requested CoreFoundation image is available through the authorized existing display mount. Its universal SHA-256 is exactly ec19d9e032c9bb066183cdcc90b40b1519002f5eaf62d264685f423932ecfbc9. Its x86_64 slice starts at fat offset 16384, has text VM zero and UUID 73BD3CB3-FF29-306D-AAE0-6AAE91A1D76D. Slice SHA-256 is a1428fb841154b9ec852e8c2f05a8b88379d552111bc8ef39d8a8341c46f3323.

CoreFoundation delegates the file URL lookup to CoreServicesInternal. That direct consumer is a fresh analysis pin, universal SHA-256 291d08eefd4157b20fc158d860876a90fd31c0e3a1f365be9cdb81e18fe3c9c2, x86_64 UUID 49673356-88A5-3081-957C-4062E234238E, fat offset 16384, text VM zero, slice SHA-256 d093a6eb95d720bc8a3b4b06076fc424b1087de206f456285ee651889b4e1f4e. This export does not authenticate its historical mapped identity in bootstrap's run. Both unchanged universal files and byte-identical slices are mode 0444 under the corresponding large directory. No Foundation export was needed.

## Main finding and confidence

High confidence in the static control/data flow of these exact bytes. The key's constructor consumes the decoded FILEID slot and mount ID or FSID. It has no individual returned-FILEID presence or nonzero test. It does not read PARENTID, LINKID or CLONEID. The shared parser explicitly zero-fills an absent requested FILEID. Thus neither all four returned IDs nor even returned FILEID alone is a mandatory condition at this constructor. This does not prove a useful unique identity when FILEID is absent, or success of the original API on the live provider composition. No original process ran here.

The constructor does require internal attribute flag 0x4, but the decoder sets that flag by comparing the REQUEST masks with its ID-selector table, not by requiring those bits in the RETURNED masks. Keep this distinction when choosing a provider repair. The original API can still fail on the syscall, path conversion, parse error, cache/provider state or later outer value handling. No backend change is proposed.

## Primary evidence and dispatch

All addresses below are unslid x86_64 VM addresses. CF means the pinned CoreFoundation; CSI means the fresh CoreServicesInternal pin. Full LLVM 19 disassembly, sorted symbols and bounded excerpts with original disassembly line numbers are in the large directory. Export receipts contain exact source paths, argv, start UTC, exit status, elapsed time and full output hashes. No open-source Foundation behavior is substituted.

* CF 0xf93d9 is CFURLCopyResourcePropertyForKey. File scheme succeeds at 0xf9410, obtains resource-info at 0xf9423, and calls `_FSURLCopyResourcePropertyForKey` at 0xf9437. `llvm-nm -m` resolves that import to CoreServicesInternal; cf-provider-binding.txt and cf-dependencies.txt preserve the evidence. CF supplies its own local error-out even when its public caller supplied null.
* CSI 0x1349d sets r9d=1 and enters the internal implementation at 0x134ad. At 0x134f3 a dictionary maps the property key to its registered descriptor. A cache copy attempt at 0x13552 can avoid preparation. Otherwise 0x135a3 adds the property/dependencies to the bitmap and 0x135b9 calls prepareValuesForBitmap, whose 0x15327 invokes the provider's prepare callback. After successful preparation, 0x13606 invokes copy-and-cache.
* CSI cold initialization 0x2a136-0x2a163 binds kCFURLFileResourceIdentifierKey to table entry 0x37010. The entry holds flags 1 at +8, selector-group index 5 at +0x10, and createFileResourceIdentifierValue (0x19232) at +0x18. RCX=1 originates at 0x29aca; RDX=5 at 0x29e96. Registration walks these 32-byte entries at 0x12ed2-0x12ef1 and supplies the entry as provider data. No key-specific external Foundation decoder intervenes.
* CopyValues 0x199ec checks generic cache flag 1 at 0x19a22, then calls the entry constructor at 0x19a89. Failure clears output and returns false at 0x19aa9-0x19ab8. After preparation, CopyAndCacheValues instead calls the same constructor at 0x1a26f and checks its integer result at 0x1a2f4. This latter path does not repeat the generic flag-1 guard before construction.

## Literal request producer

CSI corePropertyProviderPrepareValues 0x19acb marks the selected entry's group index at 0x19b36-0x19b3e. Group 5 selects 0x19bf7-0x19c57. Unless internal flag 0x4 already exists, it ORs the attrlist at VM 0x36278: bitmapcount 5, common 0x06000000, volume/directory/file zero, extended fork 0x110. Those are broad FILEID|PARENTID and LINKID|CLONEID selections. The base attrlist at 0x36200 supplies common 0x501f9e0d, volume 0, directory 5, file 1, fork 0x240. At 0x19ee3-0x19f20 the producer merges the base fields; 0x19fa0 adds RETURNED_ATTRS. Together these yield the historical literal request common 0xd61f9e0d / volume 0 / directory 5 / file 1 / fork 0x350. See literal-attribute-table.json for exact bytes.

0x19fe0 sets options 0x25; 0x19fe6 calls filtered_getattrlist. At 0x261cf that wrapper tail-calls original getattrlist. Its 10.15 compatibility branch can mask the fork word at 0x261a9; initialization also masks table fields according to kern.osproductversion at 0x12c98-0x12d2b. These are static branches, not measurements of current sysctl output. The observed historical 0x350 selects the wider branch. Syscall failure at 0x19fed goes through POSIX standard error construction at 0x1a009-0x1a033 and returns false. There is no missing-ID retry there.

Success checks the returned length at 0x1a0aa. An oversized result causes one larger-buffer call with options 0x21 at 0x1a0ea. Both successful sizes converge on parseAttributeBuffer at 0x1a140. A nonzero parser result becomes an OSStatus standard error via 0x1a149-0x1a17a; zero permits copy-and-cache construction. Path representation failure produces Cocoa 258 at 0x1a03c-0x1a06c.

## Returned masks, layout and missing fields

CSI parseAttributeBuffer begins at 0x1c485. RDX is the request attrlist, RCX the raw buffer, R9 the mutable _FileAttributes. R9D and R10D become requested common/fork masks; R13D and R15D are their effective returned counterparts. With request common bit31 set, 0x1c500-0x1c513 loads returned common/directory/file/fork from buffer +4/+12/+16/+20 and starts the packed field cursor at +24. Without that request bit the masks remain the request masks and the cursor starts at +4. Returned common bit29 adds an extra four-byte ERROR field skip at 0x1c540-0x1c588. Every subsequently described missing-field branch preserves compact packing rather than reserving the omitted field's width.

Generic validity is separate: 0x1c520-0x1c53e sets flags 0 and 1 if all returned common bits 0x00079c0d exist, or generic validity was already set. This is not an ID-mask predicate. At 0x1c549 and 0x1c556 it loads table common 0x06000000 from VM0x3627c and fork 0x110 from VM0x3628c. The AND/XOR comparisons at 0x1c551-0x1c565 use REQUEST R9D/R10D. If both selector groups are included, 0x1c56e sets internal flag 0x4. The missing-request-group boolean remains at rbp-0x51 for later root/link handling. It is not a missing-returned-ID boolean.

| Field | Returned test and load | Missing branch / cursor | Constructor use |
| --- | --- | --- | --- |
| FSID common 0x4 | 0x1c615, load qword at 0x1c625 into attributes+0x68 | requested but absent writes zero qword at 0x1c61b; present advances 8 at 0x1c62c | Two 32-bit FSID words if mount ID is zero |
| FILEID common 0x02000000 | requested bit25 at 0x1ca58, returned bit25 at 0x1ca5f; qword load/store at 0x1ca70/+0x78 | absent writes zero at 0x1ca66; present advances 8 at 0x1ca78 | First 8 bytes of value |
| PARENTID common 0x04000000 | request/return bit26 at 0x1ca7c/0x1ca83; qword into +0x88 at 0x1ca97 | absent zero at 0x1ca8a; present advances 8 at 0x1caa2 | Not read |
| LINKID extended 0x10 | requested/returned bit4 at 0x1cdc0/0x1cdc7; qword into temporary RDI at 0x1cdd6 | either absent sets RDI=0 at 0x1cdd2; present advances 8 at 0x1cdda | Not read; later link slot +0x80 handling is separate |
| CLONEID extended 0x100 | requested/returned bit8 at 0x1ce07/0x1ce0f; qword into +0x90 at 0x1ce1d | missing skips store/advance at 0x1ce1b; present advances 8 at 0x1ce27 | Not read |

The parser walks all earlier common and applicable directory/file fields before these extended fields. Its cursor arithmetic uses actual returned bits, including ignored fields. After LINKID, returned extended NOFIRMLINKPATH bit5 adds 8 at 0x1cdde-0x1cde7. REALDEVID bit6 conditionally consumes 4 at 0x1cdea-0x1ce03. CLONEID follows, then EXT_FLAGS bit9 at 0x1ce2b-0x1ce4b. Exact earlier-field cursor instructions remain in the bounded full-parser excerpt, so this table must not be used as fixed absolute offsets into a partial response.

Two relevant fallbacks are explicit. Directory MOUNTSTATUS at 0x1cd12-0x1cd58 can normalize FILEID and LINKID slots to 2 and PARENTID to 1 when its low two status bits are nonzero and the request-ID group is complete. The path with internal flag bit14 set at 0x1ceb4-0x1cee8 similarly sets mount ID zero, IDs 2/2/1 and clone zero when the request-ID group is complete. These are the original consumer's branches, not values to fabricate in the backend. Normal mount preparation stores MountInfoGetMountID at +0x70 (0x1cf4b-0x1cf50). At 0x1d022-0x1d02d a capability/returned-LINKID condition stores the link slot +0x80 from either the actual link value or FILEID; neither path changes which slot this key's constructor reads. MountInfoPrepare failure follows 0x1d098 and copies FILEID to the link slot. It does not itself impose returned LINKID on this key.

## Exact value and errors

CSI constructor 0x19232 tests attributes.flags & 4 at 0x19242. If clear, the branch logs conditionally and returns zero at 0x192ee, without a replacement value. If set, 0x192ac reads the 32-bit mount ID from +0x70. A nonzero mount ID supplies the next 4 bytes and leaves the last word zero. A zero mount ID branches through 0x192b5-0x192b8 to use the two FSID words at +0x68/+0x6c instead. 0x192bb always reads FILEID from +0x78. 0x192c3-0x192ca writes the native little-endian 16-byte layout:

    uint64 fileid; uint32 mountID_or_fsid0; uint32 zero_or_fsid1;

0x192e1 calls CFDataCreate with length16, stores its result at 0x192e6 and returns integer1 at 0x192e9. No test rejects zero FILEID, absent returned FILEID, absent returned PARENTID/LINKID/CLONEID or a null CFDataCreate result. Such a null result remains distinguishable from constructor false in outer consumers.

CSI false after preparation can create generic Cocoa256 at 0x13755-0x13777 when an error-out exists but no error was supplied. CF 0xf9442-0xf9487 then handles false with/without an error object. If false has no error object, CF zeroes output and retains its success indicator at 0xf9479. If an error object exists, CF propagates or releases it and returns false. The previously decoded outer CoreServices call/AL-save at 0xf857/0xf863 and null-error-out false branch to0xf992 remain the next known external consumption sites; their historical identity comes from r1, not from a new CoreServices export here.

## Minimal next validation, not performed

The narrow next original measurement is constructor entry/exit CSI0x19232/0x192e6 paired with post-parser attributes flags and +0x68..+0x98, exact returned masks/bytes and outer CoreServices0xf863. Authenticate the freshly pinned CSI against the actually mapped image before using its VAs. Compare a truthful successful partial reply with all four returned IDs absent against the same object with supported FILEID present, keeping other returned fields and mount/root status equal. Check actual CFData bytes, especially zero versus the root-normalized value2, AL and the output pointer. If needed, vary real LINKID separately to demonstrate its effect on +0x80 without assuming it changes this key. A successful statx alone or broad requested-mask match cannot replace this consumption evidence. No provider should manufacture an ID to make the differential pass.

XNU field names and RETURNED_ATTRS contract are from the read-only clone at f6217f891ac0bb64f3d375211650a4c1ff8ca1ea, bsd/sys/attr.h:449-450,460,565,569 and bsd/vfs/vfs_attrlist.c:2877-2914,3039-3074. These define the syscall layout and permitted partial result, not Apple's key semantics, which the original instructions above establish.

## Scope, stops and attribution

Only the two authorized r2 output directories were written. The only display-container commands were stat, sha256sum and cat of the two exact framework files under the fixed RuntimeRoot. Existing local named mount/thin-copy availability was checked first; the broader filename search supplied no matching local pin. No /proc, prefix or server reads, original execution, attachment, signals, tests, probes, mount/restart/install, tracked edit, observer change, commit or delegation occurred. Bootstrap's volume/statx/rejection work and display's unchanged attach guard remain independent. This preparation counts no original runtime advance, acceptance check, metric or gate clear.

continuation-rules.txt preserves CLAUDE.md verbatim and its full provider order/stops, including Codex then Claude then GLM-5.3, exact unchanged-brief filter handoff and the persistent stop when all three reject. No new filter or capacity stop occurred. No continuation is dispatched. Commit not applicable.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
