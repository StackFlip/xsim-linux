# Mach receive-right copyout

The original HID consumer receives an authentic complex XPC message containing
MOVE_RECEIVE descriptors. XNU's copyout reaches
`filt_machport_turnstile_prepare_lazily`, whose assertion requires a locked and
suppressed XNU kqueue note. Darling supplies a synthetic duct-tape note with
`kn_kq_packed=0`, `kn_status=0` and `kn_flags=0`.

The focused public platform7 reproducer transfers an actual receive right
through the real installed Mach kqueue filter. Its live assertion and fields
are in `.cache/evidence/mach-receive-right-baseline3-server-stack.txt`.
The caller then loses its receive right, retains its actual send right, and
queues a distinct payload through that retained right. The receiving test must
recover the real receive right, receive that payload and close the queue and
ports. It does not claim cross-process rights inheritance or kernel turnstiles.

`native/patches/darlingserver-kqchan-receive.patch` uses the existing ordinary
Mach copyout path only for a note without an actual XNU kqueue or EV_DISPATCH.
That path has a null `ith_knote`. It does not fabricate lock/suppression flags,
remove an assertion, or change the rights or message implementation. Actual
XNU queue/dispatch notes keep their original path. The Linux engine continues
to own its actual queue and dispatch behavior.

The combined server build is
`.cache/large/native-receive-proc-server-build/server/darlingserver`, SHA
`aa2d5358158ddea7e04f5a087e69ac1edde519e59b8eed783aa25bd75e7df012`.
Installed regression evidence will be recorded in
`.cache/evidence/mach-receive-right-installed.json` before a verified handoff.

The installed regression now passes on the accepted receive-only bundle
`.cache/large/native-receive-provider-v3a/snapshot.json`, which combines the
unchanged v3 adapters with server3cad and its verified wait-timer correction.
`.cache/evidence/mach-receive-right-v3a-installed.json` records one actual
complex receive, restored right type0x30000, payload0xfeed1234, and queue/port
cleanup. `.cache/evidence/native-receive-only-handoff.json` records the hashes
and exact acceptance limits. Process-info support remains excluded.
