# Measured system-logger socket bind lifetime (kernel owner diagnostic)

Frozen read-only evidence for the original launchd_sim system-logger bind
replay failure. No Apple file was modified; the accepted provider bytes
(`native-mach-lifetime-provider-v44`, manifest SHA `fd703e31…`) ran unchanged
on the owned `xsim-native` container, explicit
`DPREFIX=/mnt/DATA/xsim-linux-cache/native-mach-lifetime-v44-prefix`,
server PID 128/starttime 1708377, ELF `16698759…`, original runtime image SHA
`e27aaecf…`. All numbers below come from `attempt-2-commands.json` and
`round-3-commands.json`; attempt 1 is retained as the qualified failure
(guest path resolution of the workspace symlink, exit 127, and a non-root
survey/identity pair that returned EACCES — both fixed for the later rounds).

## What the original process does

From bootstrap's frozen offline reader contract
(`bootstrap-v44-logger-reader-capture-v1/reader-contract.md`, manifest SHA
`c4549df4…`): original launchd_sim early boot does
`mkdir(prefix/private/var/tmp/<parent_service>, 0700)`,
`snprintf("%s/syslogsock")`, `socket(AF_UNIX, SOCK_DGRAM, 0)`,
`unlink(sun_path)` then `bind(fd, sockaddr, 106)` retried once, then stores
the descriptor in the global at `0x10005ec00`. Bootstrap measured the claim
branch `not_opened` (`0x10001440c`) on every replayed run after the first in
a server lifetime.

## Measured case matrix (attempt 2, one live server 128)

Probe `syslogsock_lifetime_probe.c` reproduces the exact contract: AF_UNIX
SOCK_DGRAM, BSD sockaddr length 106, service-shaped absolute guest path
`/private/var/tmp/org.xsim.device.<uuid>.launchd_sim/syslogsock`, guest
unlink-then-bind. `second`/`rebind`/`guestunlink`/`afterdeath` reuse the same
service name; `fresh` uses a second unique service name.

| Case | Result |
| --- | --- |
| `first <uuid1>`, hold 90 s | mkdir 0, unlink ENOENT 2, **bind 0**; getsockname returns the truncated 46-byte host path |
| holder alive survey | `/proc/net/unix` shows the live datagram binding at the truncated 103-byte host path (inode 4513026) |
| `second` while holder alive | bind **EADDRINUSE 48** (real: the socket is bound) |
| holder exits normally | kernel binding disappears from `/proc/net/unix` |
| `afterdeath` (same name) | bind **EADDRINUSE 48** |
| `guestunlink` then bind | guest unlink of the full path ENOENT 2 (bind never created that name), bind **EADDRINUSE 48** |
| host-side `rm` of truncated node (non-root) | EACCES 13 — attempt-2's surveys were blind (0700 root dirs) |
| `fresh <uuid2>` (never-bound name) | **bind 0** on the same server in the same lifetime |

## Round 3 discrimination (root-visible surveys, same server 128)

After a verifiable container-side `rm -rf prefix/private/var/tmp`
(survey confirms absence), on the same live server:

| Step | Result |
| --- | --- |
| `first <uuid1>` (name bound once at 12:36 UTC) | guest `mkdir /private/var/tmp` **EEXIST 17** although the container verifiably has no such directory; bind **EADDRINUSE 48** |
| `afterdeath` | bind **EADDRINUSE 48** |
| root `rm` of the truncated node (no-op: absent) then `afterdeath` | bind **EADDRINUSE 48** |
| 60 s later survey | container view still absent; no asynchronous remover |
| `fresh`-control | (attempt 2, 12:39 UTC) bind 0 on this server after all failures |

## The causal chain (all measured, no registry needed)

1. **Truncation.** The installed original Darling `sys_bind` calls
   `sockaddr_fixup_from_bsd`
   (`src/libsystem_kernel/emulation/src/xnu_syscall/bsd/impl/network/bind.c:29`),
   which `vchroot_expand`s the guest path and then
   `strncpy(out->sun_path, vc.path, sizeof(out->sun_path)-1)` into
   `sun_path[104]` with a forced NUL
   (`…/bsd/helper/network/duct.c:32-33`, header `…/helper/network/duct.h:14-24`).
   The expanded host path (`prefix` + 78-byte guest path, ~141 bytes) is cut
   at 103 bytes: the node is created directly under `var/tmp/` with the
   truncated service name `org.xsim.device.51ab…-2d3`, dropping
   `…launchd_sim/syslogsock`.
2. **The node is real.** The first bind in a server lifetime creates a real
   Linux socket node and binds it (attempt 2 `first` = 0; `/proc/net/unix`
   shows the live binding; bootstrap's a6 stale-node survey measured mode
   `0o140755`, a socket file). XNU's `unp_bind` behaves the same:
   `bsd/kern/uipc_usrreq.c:1205-1211` returns EADDRINUSE whenever namei finds
   the name; on real Darwin the path is never truncated so the producer's own
   unlink removes exactly the bound name.
3. **The guest cannot clean it.** launchd_sim's `unlink(sun_path)` targets the
   full path; bind created the truncated name; unlink returns ENOENT and the
   stale node persists (measured `guestunlink` unlink_errno 2).
4. **Holder death does not unlink.** XNU `unp_detach`
   (`bsd/kern/uipc_usrreq.c:1058-1072`) releases the vnode usecount without
   unlinking; Linux likewise leaves the node. Every replayed bind hits the
   stale node → real EADDRINUSE 48 (attempt-2 afterdeath/rebind).
5. **Container-side removal cannot reach it.** `darlingserver.cpp:600`
   `unshare(CLONE_NEWNS)` gives the server a private mount namespace; the
   prefix overlay
   (`overlay lowerdir=/usr/libexec/darling,upperdir=<prefix>,workdir=<prefix>.workdir`,
   `darlingserver.cpp:631-636`) exists **only inside mnt:[4026534096]**. Every
   `docker exec` (this driver's surveys and `rm`, bootstrap's staging and
   pre-load stale-node removal) runs in the container namespace
   mnt:[4026533403], which has **no overlay at the prefix** — see
   `mount-namespace-comparison.txt`. Deleting the upperdir files behind the
   server's overlay leaves the server's kernel dcache presenting the guest
   directory and the stale socket node: round 3 measured guest `mkdir`
   EEXIST and bind EADDRINUSE while the container survey verified the
   directory and node absent.
6. **No name-keyed bind registry is required.** A never-bound unique service
   name binds successfully on the same server after prior EADDRINUSE failures
   (attempt 2 `fresh` = 0, bootstrap a3 first-use = 0), and the EADDRINUSE is
   fully explained by a real node present in the server's overlay view.
   Bootstrap's earlier "Darling bind registry leak" hypothesis is thereby
   refined: the leak is a *filesystem node in the server-private overlay
   namespace*, unreachable from staging, created under a truncated name the
   guest cannot unlink — not a synthesized error table.

## Consequences for the fix (next kernel dispatch)

The boundary defect is the truncation in `sockaddr_fixup_from_bsd`, and the
narrow fix already exists as dormant committed source: `native/afunix.c`
(`afunix_prefix_alias`), wired end-to-end behind
`tools/build_native_kernel.py --with-afunix` (helper offsets resolved from
the pinned kernel image; BSD socket syscall numbers 27-32, 98, 104, 133,
401-413 bound to the `_xsim_sys_*` adapters in
`tools/patch_darling_kernel.py`), with its public contract gate
`native/afunix_path_probe.c` (canonical unlink removes the actual bound
inode and a new socket rebinds the same name while the old socket stays
live; unrepresentable long forms rejected with ENOTSUP 45 before bind —
`afunix_path_probe.c:76-78,141-147`). Design scope and real Linux alias
proof are preserved in `.cache/large/native-afunix-v24-scope/contract.json`
(SHA `509fe55d…`).

What is missing before a v45 candidate:

1. A new darlingserver patch bind-mounting the prefix overlay to `/v`
   inside the server's namespace (after `mount_ok`,
   `darlingserver.cpp:636`), so `root_alias()` in `native/afunix.c:49-64`
   authenticates dev/inode and guest bind/unlink hit the same node. No
   such patch exists in `native/patches/` yet.
2. Build the kernel adapters with `--with-afunix`; the `/v` name keeps the
   translated sockaddr within the BSD 104-byte `sun_path` limit
   (5 + separator padding + guest path ≤ 104) and rejects the remainder
   truthfully (ENOTSUP 45), never truncating silently.
3. New prefix (rule 7: installed provider set changes), `afunix_path_probe`
   as the new gate, all 18 component regressions, BANK 111/111/0, exact OOL
   copyout, `python3 -m unittest discover -s tests`, freeze
   (`tools/verify_snapshot.py`) and the closing control on the live server,
   then the frozen handoff to bootstrap for the original seven-job replay:
   with the alias, launchd_sim's own unlink removes the real bound node, so
   `launchd.log` should record no bind error, logd's
   `launch_activate_socket("BSDSystemLogger")` returns the real descriptor
   and its READ source is armed.

## Cross-owner handoff (bootstrap)

Bootstrap's pre-load stale-node removal (`a6`, `removed=true`) and every
staging-side cleanup necessarily run in the container mount namespace and
cannot invalidate the server's overlay dcache; no staging change can clear
the bind error, and none is needed. The stale `var/tmp` socket nodes under
the truncated names may also be removed from inside the guest (a Darling
process unlinking the truncated 103-byte name) — but the durable fix is the
kernel provider above. After the kernel v45 handoff, replay the unchanged
staged jobs and expect `launchd.log` free of the bind error, a real logd
reader and drained producers. The runtime-host constructor state remains
unverified as before; this diagnostic makes no claim about it.

## Server preservation

Server 128/starttime 1708377, ELF `16698759…`, survived every step of every
round with the same identity (identity records in each commands.json).
`python3 -m unittest discover -s tests` result for this dispatch is in the
dispatch record in docs/native-kernel-progress.md.