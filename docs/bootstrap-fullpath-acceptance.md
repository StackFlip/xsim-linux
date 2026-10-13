# Original FULLPATH acceptance plan

This is a prepared plan, not a passing result. Bootstrap owns the original
logd replay; kernel owns the backend and focused component probe. Preserve
accepted v18 and install only a verified readonly changed-provider snapshot,
using a new owned prefix when production bytes change. Do not rerun the
unchanged long startup as a baseline: frozen `bootstrap-v18-getattr-capture-v1`
SHA `5433be03` already records the original failure.

## Original API and packed output

Call unchanged Simulator `getattrlist`, not the adapter entry directly. Match
logd's 24-byte attrlist: bitmapcount5, reserved0, commonattr `0x08000000`,
other masks0; buffer1036 bytes, options0. Record actual return and Darwin errno.
On success, decode the leading uint32 length and the eight-byte attrreference
at offset4. Its signed offset is relative to the attrreference itself, not the
buffer start; length includes the string terminator. Check the complete result
only when the caller's buffer contains it. Keep canaries outside the supplied
buffer and verify four-byte variable-field alignment.

The returned name must use Darling's Darwin namespace. An object inside the
owned prefix returns an absolute guest path with the prefix removed. An
external mounted object returns `/Volumes/SystemRoot` plus its actual Linux
absolute path. Thus original logd's mounted image should resolve to
`/Volumes/SystemRoot/ios-mount-root/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot/usr/libexec/logd`.
A successful lookup must refer to the actual object; echoing the requested
string does not test canonicalization.

## Independent cases

| Case | Required observation |
| --- | --- |
| Exact original logd request | Actual original API returns a valid FULLPATH for the unchanged mounted image; compare its identity and SHA with the image mapped by logd. Then observe original initializer progression with hardware breakpoints. |
| Regular object inside owned prefix | A task-owned temporary regular file returns its canonical absolute guest path, with no host prefix leaked. Include a relative request from a known working directory. |
| External regular object | A file under the owned large-artifact directory returns the canonical `/Volumes/SystemRoot/...` name. |
| Symlink, default options | A symlink to a real task-owned object resolves to the target's canonical guest name. Include an intermediate symlink and `..` component. |
| Symlink, `FSOPT_NOFOLLOW` | Final symlink itself remains the selected object; intermediate traversal still resolves normally. Include a dangling final symlink to distinguish this from target lookup. |
| Directory | A real directory returns its canonical guest name, including the prefix-root case `/`; no file read is required. |
| Nonexistent object and invalid traversal | Real nonexistent final component fails with the actual translated error. A regular-file intermediate component produces the actual ENOTDIR failure. Do not convert either to a plausible path. |
| Access semantics | A non-root fixture with searchable parents and metadata access must not fail solely because the regular file lacks read-data permission. A separately denied parent-search case must retain its real denial. Record credentials; a root run does not establish this case. |
| Buffer bounds | Test sizes0,1,3,4,11,12, required-size-minus1, exact size and1036 with canaries. XNU rejects sizes below4 with ERANGE. For shorter buffers of at least4, inspect lawful truncation and reported length rather than requiring blanket ERANGE. Decode references only if their bytes fit. |
| Report-full-size option | Inspect reported length separately from copied bytes. In the referenced ordinary vnode path, allocation covers the full packed result, so default min(allocated,needed) can still report required length when the user buffer truncates copying. Unsupported option combinations must retain truthful behavior. |
| Existing attribute paths | Requests without FULLPATH retain the prior provider route and results. Mixed unsupported masks must not silently drop attributes or report fabricated success. |

For every executed case retain the exact command, API request/result, raw
buffer, errno, elapsed time, provider SHA and original Apple API image SHA.
Record the baseline and changed result separately. Freeze evidence before
recovery. A component pass authorizes a bounded original logd replay, then
six-job expansion only when observed startup progress supports it. It does
not establish Simulator boot, frame, input or full cleanup.

## Source references and limits

The read-only local XNU reference is
`/home/sal/repo/apple-oss-distributions/xnu`, commit
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, tag `xnu-12377.1.9`.
It is not a pinned provider build input or a claim of exact running-runtime
version equivalence. Relevant `bsd/vfs/vfs_attrlist.c` locations are:

- Lines189–201: attrreference offset and variable length packing.
- Line578: FULLPATH authorization uses READ_ATTRIBUTES.
- Lines2732 onward: full path derives from the selected vnode.
- Lines3090–3108: reported length and bounded copying, including REPORT_FULLSIZE.
- Lines3278–3279: buffer shorter than uint32 returns ERANGE.
- Lines3545–3568: default final-component following and NOFOLLOW lookup.

Darling convention references live under
`.cache/large/vibedarling/src/external/xnu/darling/src/libsystem_kernel/emulation`:
`include/linux_premigration/vchroot_expand.h` defines the fdpath argument
structure. `src/linux_premigration/vchroot_userspace.c:527` reads the real
`/proc/self/fd` path and converts it into the guest namespace;
`:579` contains the inverse string helper. `src/xnu_syscall/bsd/impl/misc/proc_info.c:660`
uses an actual server-reported executable path before inverse conversion.
These source files are mutable references, not proof of installed bytes.
Kernel separately verified accepted `_vchroot_fdpath` at host `+0x4ed10`
and the original raw getattrlist/getattrlistat routes220/476. Any function
pointer used by a candidate must be verified against its exact accepted
binary, including the argument layout and error convention.
