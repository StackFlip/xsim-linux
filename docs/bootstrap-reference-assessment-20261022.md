# Bootstrap reference assessment, 2026-10-22

Bootstrap owns this reference note. Evidence is
`.cache/evidence/bootstrap-reference-assessment-20261022-sol-r1/`.
This round reads documentation and source. It changes no provider or runtime
contract. All four acceptance checks remain false.

## Architecture intent

First make the original Intel iOS 26.5, build 23F77, Simulator work on this
x86-64 Linux machine, with SpringBoard rendered in Qt and real input changing
the screen. Only after that works does the user intend to investigate
Xcode 27 and a newer ARM Simulator on this machine, possibly through ARM-to-x86
translation. The future runtime's actual slices, ABI and translation requirements
still need qualification. ARM64 and ARM64e are distinct targets; an ARM
Simulator must not be assumed to use the device's ARM64e ABI.

Comparative ARM64e research can identify questions for the Intel contract.
It cannot establish identical Intel behavior. No migration, translator setup,
runtime or toolchain download follows from these references. Build and
deployment support alone establishes neither runtime translation nor the
CADisplay/Qt graphics path.

## Sandbox and Apple-internals reading

Adam Taguirov's [iOS sandbox article](https://sigreturn.com/blog/ios-sandbox/),
dated 5 July 2026, is third-party exposition on MACF, profiles and SBPL, with
stock-macOS examples and older research citations. It is useful vocabulary
and a source map. A full reading finds no `sandbox_passthrough_access` call 12
contract, fd/open-mode rules, `0x102` interpretation, parent-vnode authorization
path or selection of the current thread's VFS context. Its general discussion
of credentials does not establish the subject of the measured cfprefsd call.
The saved full text and `sandbox-contract-term-scan.json` document that scope.

The supplied [blog index](https://sigreturn.com/blog/) also points to articles
on XNU, signing, IOKit, IPC, PAC and the shared cache. One additional article,
[Mach messages, MIG and XPC](https://sigreturn.com/blog/mach-mig-xpc/), was read
for its IPC source pointers. Its historical macOS case study does not specify
this Simulator's protocols or cfprefsd's authorization subject. No exploit
links or demonstration commands were followed or executed.

The primary public contract remains the read-only XNU checkout at
`/home/sal/repo/apple-oss-distributions/xnu`, revision
`f6217f891ac0bb64f3d375211650a4c1ff8ca1ea`, reference tag `xnu-12377.1.9`.
No Git command ran there. Relevant numbered excerpts and complete file hashes
are in `local-source-excerpts-final.txt` and `local-sources-final.json`:

- `security/mac_base.c:1549-1617` dispatches a named policy's call and argument
  to `mpo_policy_syscall`. `security/mac_policy.h:1864-1895` leaves policy
  argument interpretation and copyin to that policy. Neither defines Sandbox
  call 12's private input mode.
- `bsd/sys/unistd.h:89-92` names POSIX access modes.
  `bsd/sys/kauth.h:889-897,929-936` separately names vnode actions and advisory
  authorization. Numeric `0x102` must not be equated with kauth flags without
  the intervening policy contract.
- `bsd/vfs/kpi_vfs.c:1677-1684` defines the current thread's VFS context.
  `bsd/vfs/vfs_subr.c:8987-9009` passes its credential to vnode authorization.
  These are public helper semantics, not proof that Intel Sandbox call 12
  chooses those helpers. `bsd/sys/errno.h:211` identifies error 78 as ENOSYS.

The earlier [captured cfprefsd result](archive/bootstrap-progress-before-2026-11-08.md#original-cfprefsds-captured-preference-writes-fail-at-sandbox-call-12)
remains the Intel observation: original code sends fd 25 and mode `0x102` to
Sandbox call 12 and receives raw -78. The separately owned, terminal kernel
research is now a verified comparative pointer. Receiving capsule
`/mnt/DATA/xsim-linux-cache/kernel-sandbox-kernelcache-static-20261022-sol-r1-receiving-v1`
has manifest SHA-256
`1c98af15fafae150f696fd824538f03dcb0e4843c0f9108887d7cb32b4288c8c`.
This round verifies all 73 payloads, directory/file sets and read-only modes.

That capsule's `report.md` and `handoff.md` report an authenticated original
macOS 26.5/25F71 ARM64e Sandbox handler. For `0x102`, that build selects the
descriptor vnode's parent and requests ordinary write authorization using the
current thread's context. It has no unconditional unprofiled-caller success
path. Its complete descriptor/downstream authorization path, same-image
gateway crosscheck and exact Intel applicability remain unqualified. It does
not prove every read-only fd succeeds or identify cfprefsd's actual credential
and client state. Keep ENOSYS and the stop on backend implementation.

## ARM64e and PAC references

Thierry Lelegard's supplied [ARM64e-on-macOS note](https://github.com/lelegard/arm-cpusysregs/blob/main/docs/arm64e-on-macos.md)
records M1/macOS 13 Ventura experiments. The author explicitly labels
implementation explanations speculative and warns that later macOS versions
may differ. Its ABI, library-mixing and generated-code comparisons help read
future ARM64e images. Its boot/security-setting recipes are historical examples,
not instructions for this Linux port. The captured page resolves to revision
`9ba5a0a1d989807ea3da5f98fa6de56174bbefe0`; a second request for the
[revision-pinned file](https://github.com/lelegard/arm-cpusysregs/blob/9ba5a0a1d989807ea3da5f98fa6de56174bbefe0/docs/arm64e-on-macos.md)
matches the initial raw file's SHA-256
`b5c11f49ac3b877a7ec2734bee1374c4dc160c9b5b7699ec9adf0f5ecbe5c6f2`.

[Apple's pointer-authentication guidance](https://developer.apple.com/documentation/security/preparing-your-app-to-work-with-pointer-authentication)
is the primary source for PAC behavior and low-level pointer/stack handling.
It explicitly requires supported hardware for testing ARM64e adoption and
says Simulator cannot test it. [Apple's code-signing overview](https://support.apple.com/guide/security/app-code-signing-process-sec7c917bf14/web)
describes source and tamper validation; PAC authenticates pointers during
execution. Reading either mechanism does
not supply an ARM-to-x86 execution engine or diagnose the Intel backlight
assertion.

The official [Theos documentation](https://theos.dev/docs/) describes its
Make-based build system. Its supplied
[ARM64e deployment page](https://theos.dev/docs/arm64e-deployment) documents
the ABI break at iOS 14/Xcode 12 and the older iOS 12.0-13.7 toolchain split.
That is deployment history for matching owned ARM64e products to their target,
not a reason to downgrade this Intel runtime or begin the future stage.

## Local build and deployment references

Both local repositories were read without fetching, pulling, indexing,
building, installing, testing or writing in them. Revision identities came
from direct reads of Git metadata. They do not certify a clean working tree.

Theos is at `/home/sal/repo/theos/theos`, observed HEAD
`304e0799973e8145f32e4ca2de6c747a84b758ce`.
`makefiles/targets/Linux/iphone.mk:5-21` selects the iPhoneOS device SDK and
cross-compilation settings. The separate
`makefiles/targets/Darwin/simulator.mk:3-10,30-33` selects the Simulator
platform and Intel architectures. This Darwin target file is not proof of
working Linux Simulator deployment. Its distinction between device and
Simulator targets can inform future owned test-client builds.
`makefiles/targets/_common/iphone.mk:90-100` implements the documented older
ARM64e warning. `_common/darwin_head.mk:23-43`, under the same targets
directory, distinguishes Simulator `codesign` from device `ldid` settings.
These signing settings do not authorize edits or re-signing of Apple files.

xtool is at `/home/sal/repo/xtool-org/xtool`. Its HEAD changed during these
read-only observations from `d802c719e43fb2d66a7c7879f7dff75bfdd96a27` to
`aa6ba75e7df759a84560885a86822dd119da8c55`. Only `SDKBuilder.swift` changed
among the eight sampled files. Both captures and metadata hashes remain in
evidence; `local-source-drift.json` records the differences. The following
SDKBuilder citations use the later captured SHA-256
`28a62625e405de1f7514f2c4610004d04172dad415af13a808e4ff47c4cd0da4`.

xtool's `README.md:3-13,49-60` covers app building, signing, device deployment
and XKit. `Documentation/xtool.docc/Installation-Linux.md:69-75,124-134`
explicitly names Xcode 27 as an SDK-generation input in that checkout.
This is a source observation, not a verified Xcode 27 runtime requirement.
`Sources/XToolSupport/SDKBuilder.swift:140-161,216-224` separates Linux host
triples from device and ARM64/x86-64 Simulator target triples.
`Sources/XToolSupport/DevCommand.swift:22,140-161` defaults to
`arm64-apple-ios` and accepts a custom target triple.
`Sources/PackLib/BuildSettings.swift:50-71` passes target and toolset settings
to SwiftPM/SwiftBuild. These are useful cross-compilation references, with no
execution or graphics qualification here.

The same SDK builder calls `patchPlatformManifest` at line 585 and rewrites
extracted platform `Info.plist` settings at lines 685-702. Its temporary
`CODESIGN=true` setting explicitly defers signing until after the build.
That transformation conflicts with this project's rule against copy-and-edit
changes to Apple files, so the recipe is not adopted. No credentials were
requested, no Apple file changed and neither toolchain was executed.

## Handoff

Retain the original SpringBoard backlight assertion as the bootstrap blocker.
Source research still needs the relevant authenticated Intel Sandbox
implementation before specifying a backend. Preserve the stopped display-state,
memory-entry and private-sharing briefs. No reference here solves CADisplay.

The evidence records exact fetch/read commands, outcomes, elapsed times, source
hashes and the read-only bootstrap inventory. The inherited inventory helper's
manager probe is omitted under this round's no-probe instruction. Its other
20 comparisons pass at entry, with nine live baseline processes, 72 defunct
and no tracers. Prior manager lookup results remain inherited, not remeasured.
The post-commit inventory and frozen receiving identity are recorded separately
in the completion/seal records. No broad tests or native builds run.

Research and documentation: OpenAI gpt-6.1-sol, max reasoning, Standard tier.
The retained inventory helpers include Anthropic claude-opus-5-5 work.

Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>
Co-Authored-By: Anthropic claude-opus-5-5 <noreply@anthropic.com>
