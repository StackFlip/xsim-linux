## Status
Blocker: Original logd reaches main, then its separate bootstrap check-in fails with port zero and return 141.
Evidence: .cache/evidence/native-fullpath-v19/verification.json
Next: Inspect original child bootstrap-port inheritance and initialization without changing the accepted FULLPATH provider.

## Accepted component result

Frozen `native-fullpath-provider-v19d/snapshot.json`, SHA
`0f38b35b25616fad5c6556ca8cda50237643bfc184d33ddff300cd70b6ce3f1a`,
contains402 read-only payloads verified by the shared checker and retains all nine production files from
provisional snapshot `430c7b9a`. All 18 component gates, original Mach-send and
PROC callbacks, manager priority/lifetimes, concurrent setup and 83 repository
tests pass. BANK records 111 created, 111 released and zero live, including a
final read after the supplementary permission control. Server17264/start4423322
survives without restart. Original logd FULLPATH returns zero and its genuine
main is reached in bootstrap capture `bootstrap-v19d-logd-main-capture-v1`,
SHA `c486d9d9698852ff6e3aef99f81627c8a44321f2bcc35d5225cdf37ac88dce27`.
Display independently passes original SFB pixels, reuse fence, cleanup and
actual host wait/reaping in capture `display-v19d-fence-reaping-capture-v1`,
SHA `aa71677d8e2df418131994a53c184a4c021e58e4e0cb4112b69a1ac417626c71`.
These are component results, not Simulator or GUI acceptance.

## Original failure

Original logd requested `getattrlist` with bitmapcount 5, common attribute
`ATTR_CMN_FULLPATH` (`0x08000000`), buffer size 1036 and options zero. The real
call returned `-1/EINVAL`; the mapped executable existed and was readable by
its actual UID/GID 0. Frozen bootstrap capture `bootstrap-v18-getattr-capture-v1`
has snapshot SHA `5433be0370875e190f50f44cf6f5ea1bf21bd0a4eab5e8aefddc305fb5ecf95e`.
The accepted Darling kernel masks common attributes with `0x4010`, excluding
FULLPATH. Our platform-7 public-API baseline likewise returns EINVAL on `/tmp`.

## Scoped implementation

Raw syscall slots 220 and 476 route through the adapter for FULLPATH requests;
other attribute sets retain the original backend. The adapter performs actual
Darling path expansion and Linux O_PATH lookup, pins the object, and reads its
procfs path once. The checked inverse namespace helper transforms that same
captured path. Bounded scratch storage accommodates the old helper's unchecked
prefix insertion; a prefix-sibling case is mapped into `/Volumes/SystemRoot`.
Object link counts reject unlinked objects without rejecting live filenames
that literally end in ` (deleted)`. Rename after path capture can change the
namespace, as with other path queries; two different path snapshots are never
combined to manufacture a result.

The supported request is FULLPATH alone, with final-component NOFOLLOW and
REPORT_FULLSIZE options. Other added attribute combinations or options return
unsupported 45. Existing non-FULLPATH requests are forwarded unchanged.
No libc realpath call recurses into getattrlist. No Apple image is edited.

The ABI follows the user's read-only XNU checkout at commit
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, `bsd/vfs/vfs_attrlist.c`:
12 fixed bytes, signed relative string offset 8, NUL-inclusive length,
four-byte alignment and zero padding. Buffers below four bytes return ERANGE;
other short buffers receive a truncated record with the full required length
in the header. File metadata lookup uses O_PATH rather than requiring data-read
permission. The existing Linux/Darling namespace and credential backend still
define access checks; this does not add a separate Darwin ACL implementation.

## Candidate history

The first runtime candidate caught a procfs path-construction typo and returned
ENOENT; the evidence is retained. Candidate v19c passed root, `/tmp`, external
namespace and buffer controls, but independent review found that its separate
readlink and fdpath calls could observe different names during rename. It was
withheld from integration. Candidate v19d uses one checked raw path and the
in-place inverse helper. Accepted v18 files remain unchanged, and no realtime
scheduler or container capability configuration was changed.

## Permission coverage and separate credential limitation

The final raw-adapter fixture sets actual Linux FSUID65534 in its child while
retaining Linux UID0 for transport. FULLPATH metadata succeeds on a mode000
file, opening its real Linux path for data returns EACCES, and lookup beneath
an unsearchable directory returns EACCES. FSUID is restored and the child is
actually waited with status zero. Evidence is
`permissions-raw-adapter-fsuid-corrected.json` in the evidence directory.

This is raw-adapter VFS coverage, not an unprivileged original-runtime proof.
Earlier guest setuid/getuid65534 did not deny ordinary data access under the
Linux root actor. Dropping actual Linux UID or FSUID before a public BSD wrapper
instead encountered dserver RPC access denial and child SIGILL. Those failures
are retained as a separate transport/credential limitation. The initial raw
control also incorrectly passed a Darwin path to Linux open; its corrected
control uses the actual procfs descriptor path. No credential or RPC backend
was changed to conceal these results.
