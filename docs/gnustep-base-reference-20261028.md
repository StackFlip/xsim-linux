# GNUstep Base reference review, 2026-10-28

Read-only implementation comparison at `/home/sal/repo/gnustep/libs-base`,
`master`, `9acebf6e1962aa7a5dccac3ce2a65baf84273b91`. Verified with
`git -C /home/sal/repo/gnustep/libs-base rev-parse HEAD`, `branch --show-current`
and `status --short`: commands exited 0, revision/branch matched, status empty.
Pointers below are relative to that root. Sources and tests were read, never
built, modified or executed. No container, provider, gate or acceptance result.

## Useful implementation pointers and limits

| Area | Source pointers and verified behavior |
| --- | --- |
| Construction | `Source/NSURL.m:665` factories; `:756` file initializer rejects nil, expands relative paths against the base's relative path or cwd, checks existing file type and appends a directory slash. Even an explicit directory flag can be overwritten by the filesystem check. `:805` constructs scheme/host/path with file-specific percent encoding; `:891` starts string/base parsing. |
| Paths | `Source/NSURL.m:232` builds absolute/base-relative URLs; `:400` standardizes dot components and repeated slashes. `:1967` decodes paths and strips a trailing slash; `:2212` implements standardizedURL. `:2262` appends/deletes components/extensions through `_URLBySettingPath:` at `:113`; file URLs are reconstructed. `:2286` and `:2296` delegate symlink resolution and file-path standardization to NSString. |
| GNUstep additions | `Headers/GNUstepBase/NSURL+GNUstepBase.h:60` documents fullPath and pathWithEscapes. Implementations at `Source/NSURL.m:2423` and `:2462` preserve trailing slash and optionally percent escapes, useful when distinguishing encoded `%2F` from a separator. `Source/Additions/NSURL+GNUstepBase.m:34` cacheKey lowercases scheme/host and supplies HTTP/HTTPS ports; `:56` builds escaped components. These are GNUstep additions, not evidence for Apple private APIs. |
| Resource values | `Headers/Foundation/NSURL.h:477` declares the getter. `Source/NSURL.m:1781` clears the value, accepts file URLs and handles name, regular/directory/symlink/package/hidden, creation/access/modification/attribute dates and size. `:1829` uses NSFileManager attributes without following symlinks. Package means one of app/bundle/framework/plugin extensions; hidden means a leading dot. At `:1876` access date and `:1886` attribute modification date both reuse NSFileModificationDate. These heuristics/aliases do not prove Apple equivalence. |
| Missing identities | `Headers/Foundation/NSURL.h:537`, `:549`, `:560`, `:575` and `:601` declare volume/type/capacity/persistent-ID/file-identity/UUID keys. `Source/externs.m:130` defines file and volume identifier strings, but the getter ends at `Source/NSURL.m:1896` with NO for unsupported keys and never sets its NSError output. No `_NSURLVolumeIDKey` implementation was found. Exported strings are not implemented getters. |
| File-reference stubs | `Source/NSURL.m:1758` always returns NO for isFileReferenceURL; `:1763` and `:1772` return self for file-reference/path conversion of file URLs. Alias resolution at `:722` is explicitly TODO and returns nil without error construction. This is not persistent identity or bookmark resolution. |
| Filesystem comparison | `Source/NSFileManager.m:2257` dispatches attributes to GSAttrDictionary; `:3879` uses lstat when traversal is off, otherwise stat. `:4289` returns st_ino; `:4294` returns st_dev on Unix. Dictionary wrapping at `:4379` uses unsigned-int NSNumber constructors, a width limit to preserve when comparing. `:2357` implements filesystem attributes via stat plus statvfs/statfs, returning capacity/counts and st_dev at `:2470`. None supplies Apple's CSI volume-value encoding. |
| Errors | URL reachability at `Source/NSURL.m:1582` checks existence/readability and emits literal domain `NSURLError`, code 0, descriptive text. The resource getter ignores error. NSFileManager's modern item API at `:2337` instead calls `_errorFrom:to:` at `:3782`, preserving a saved error or wrapping the last system error with paths. `Source/Additions/NSError+GNUstepBase.m:91` reads errno on Unix; `:139` selects NSPOSIXErrorDomain and `:167` preserves the numeric code. Its Windows branch uses NSOSStatusErrorDomain at `:116`; that is unrelated to Apple's measured -10813 conversion. |

## Bundle languages and preferences

`Source/NSBundle.m:1038` reads NSLanguages from standardUserDefaults when no
localization is specified and searches Resources/language.lproj paths.
`:2965` uses the same preference for preferred localizations; `:2972` performs
exact string matching and falls back to the first supplied localization.
`Source/NSUserDefaults.m:1032` synchronizes persistent data before language
setup; `:1202` exposes userLanguages as NSLanguages. `:465` normalizes the list,
tries system languages and LANGUAGES, and adds English. `Source/NSLocale.m:510`
canonicalizes/deduplicates NSLanguages, defaulting to en if absent.

The Unix defaults path is GNUstep-specific: `Source/NSUserDefaults.m:95` names
`.GNUstepDefaults`; `:1306` appends it to GSDefaultsRootForUser.
`Source/NSPathUtilities.m:2248` resolves that configurable directory against
the user's home. This local implementation does not specify Apple's cfprefsd
endpoint, message, preferences key or synchronous-reply behavior.

## Tests read and next narrow use

`Tests/base/NSURL/basic.m:156` covers temporary-directory file URLs; `:168` nil rejection;
`:291` decoding; `:313` relative resolution; `:329` and `:340` quoting.
`relative-scheme-base.m:9` covers a scheme-bearing child over a scheme-less base.
`resourceValues.m:55` covers basic file/directory/package/hidden/symlink/size/date
values, but neither identity values nor error conversion. Bundle resource tests
at `Tests/base/NSBundle/resources2.m:26` cover localized and nonlocalized results.
These are test expectations read in source, not passing test results.

The [bootstrap evidence](../.cache/evidence/bootstrap-mount-attributes-20261028-r1/report.md)
joins the selected CSI mount request, raw -45, thread errno45, public -1,
failed MountInfoPrepare and zero volume-ID field. GNUstep has no matching
producer to reuse. For the actual kernel contract use the read-only XNU root
`/home/sal/repo/apple-oss-distributions/xnu`: `bsd/sys/errno.h:146` defines
ENOTSUP45; `bsd/vfs/vfs_attrlist.c:1317` packs device ID from fsid.val[0],
and `:1321` packs the full fsid. A GNUstep st_dev value cannot establish that
contract or the private CSI value representation.

The [display evidence](../.cache/evidence/display-lsd-after-system-20261028-r1/report.md)
places original lsd in __CFBundleCopyUserLanguages and a synchronous
user-cfprefsd wait. GNUstep supports comparing why bundle lookup consults
preferences; it cannot identify the uncaptured Apple key/endpoint/receiver.
Next use is limited to checking decoded path/escaping when an original call
needs comparison. Current volume-attribute support and actual preferences
request capture still require original Apple/XNU evidence.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
