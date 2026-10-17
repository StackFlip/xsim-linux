# Frozen display bridge installation

Run the bundled installer on the host with exactly the frozen snapshot path
and your owned Darling prefix. Both must be visible at the same absolute paths
inside your container through the large cache bind mount.

```sh
python3 -B "$SNAPSHOT/tools/install_display_handoff.py" "$SNAPSHOT" "$DPREFIX"
```

The installer verifies every snapshot hash and read-only mode before copying
the frozen `bridge/` to `${DPREFIX}-bridge`. It verifies that copy
again and writes `${DPREFIX}-display-launch-plan.json`. It refuses an
existing bridge destination. It runs no Docker or Darling commands and does
not install kernel providers. Only the caller's display- or bootstrap-owned
prefix under `/mnt/DATA/xsim-linux-cache` is accepted.
The caller must be able to write to the large cache parent directory. The
installer leaves the prefix directory untouched. Darling requires a missing
directory for initial prefix creation and owns its live prefix as root.

The launch plan rebases the frozen manifest's bridge paths to this installed
directory. Its `host_processes_in_order` entries specify the Qt viewer,
IOSurface.Remote server, SFB server and continuous Indigo input bridge, their
environments, arguments and readiness markers. Substitute your socket and log
paths, then submit the host jobs through the included `launchctl-context` in
your own parent host domain with `DPREFIX` explicitly set on every Darling
invocation. Use the continuous `indigo-input-bridge` for actual Qt input.
The finite `indigo-host-probe` is a separate diagnostic and must not own the
Indigo registration at the same time.

For a launchd_sim child, bootstrap must register the actual parent host context
as `com.apple.CoreSimulator.host.bootstrap_port` in its original child domain
using its existing original liblaunch_sim rendezvous procedure. Apply the
plan's `ui_jobs` environment to the staged backboardd and SpringBoard jobs,
preserving the listed insert order and existing runtime-root, device and home
variables. The constructor `XsimRuntimeHostInitSim.dylib` looks up this parent
right, configures IOSurface/HID and pre-seeds SFB. This packaging and parent
domain replay do not verify that original child route or a backboardd frame.

All Apple frameworks remain original read-only inputs. The original
`ui-bridge-manifest.json` records their paths, UUIDs and SHA-256 digests.
They are prerequisites, never copied into this snapshot or modified by its
installer. The host needs Python 3, Pillow, Qt runtime libraries, Xvfb and
xdotool; the replay needs the existing owned Darling container, original
runtime mounts and APFS FUSE installation. No compiler or mutable build
directory is used.

For the display owner's fresh-prefix proof only, run:

```sh
python3 -B "$SNAPSHOT/tools/replay_display_handoff.py" "$SNAPSHOT" \
  /mnt/DATA/xsim-linux-cache/display-handoff-prefix-v3
```

This stops and reinstalls only `xsim-display`, prepares a fresh provider
composition from the included frozen `provider/`, runs the two-argument bridge
installer before Darling initializes the prefix, starts the server after
the original read-only mount is ready,
and executes the byte-identical v41 verifier with `--qt-input --xvfb` against
the installed copy. All Python dependencies come from frozen `tools/`.
The wrapper supplies existing original-data and socket paths under
`/home/sal/dev/xsim-linux`; it reads no repository code. Evidence is written
under the large cache and linked from `.cache/evidence/<prefix-name>/`.
The DMG digest is inherited from the frozen v41 composition; the verifier
hashes each original framework it actually uses again.

Bootstrap installs only the bridge with the first command. Its accepted
kernel providers and live domain remain under bootstrap ownership.
