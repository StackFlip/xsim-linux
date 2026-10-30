# Post-acceptance work

Work deferred until all four checks in `docs/PORTING.md` "Acceptance evidence
still needed" pass. None of it changes a `Blocker:` line or a metrics row
before then.

## Host filesystem portability

Recorded 2026-10-30. Every measured run so far uses btrfs (`/mnt/DATA`). Most
of `native/filesystem.c` does not depend on the host filesystem, but some
answers are only measured, or only enabled, on btrfs.

### What is btrfs-only today

- `attr_flags()` (`native/filesystem.c`, `ATTR_CMN_FLAGS`) answers flags = 0
  only when `fstatfs` reports btrfs (`0x9123683E`). On any other filesystem the
  attribute is left out of the reply. That is truthful, but the answer is
  missing.
- Device identity: on btrfs, `stat` reports a per-subvolume anonymous device
  (`0:57`) while `/proc/<pid>/maps` reports `00:56`. Observers and fixtures
  record both values (`docs/bootstrap-progress.md` 3578, 3588). Single-device
  ext4 and xfs should show the same number in both places. That is not yet
  measured.
- Teardown flushes through `write_all_supers` → `barrier_all_devices`
  (`docs/observer-suite-diagnosis-20261028.md`). Cleanup timing bounds are
  only measured on btrfs.

### Targets, in priority order

| # | Filesystem | Typical host | `f_type` | `FS_IOC_GETFLAGS` |
|---|---|---|---|---|
| 1 | ext4 (also ext2/3) | Ubuntu, Debian, Mint default | `0xEF53` | yes |
| 2 | xfs | RHEL, Rocky, Alma default | `0x58465342` | yes |
| 3 | btrfs | Fedora, openSUSE default; current host | `0x9123683E` | yes (done) |
| 4 | overlayfs | containers, Darling prefix overlays | `0x794C7630` | passed through to the layer underneath |
| 5 | tmpfs | `/tmp` on many distros, test fixtures | `0x01021994` | limited flag set |
| 6 | ZFS (OpenZFS) | Proxmox, TrueNAS, optional on Ubuntu | `0x2FC12FC1` | partial |
| 7 | f2fs | flash-oriented installs | `0xF2F52010` | yes |

FUSE, NTFS, exFAT and vfat stay unsupported (truthful unavailable) unless a
user needs them.

### Rules for each addition

1. Use a separate allow-list for each filesystem's storage-only bits (for
   example ext4 `EXTENTS` `0x80000`). Never use one shared mask. Any other set
   bit stays unavailable until it is mapped to a Darwin flag with an XNU
   citation.
2. Check overlayfs early. A guest descriptor opened through an overlay reports
   the overlay's `f_type`, so the btrfs-only path may already be skipped for
   overlay-backed files on the current host. Find out which mount the
   measured descriptors were on before deciding what to add first.
3. Measure each filesystem on a real mount. A loopback image is enough
   (`truncate -s 1G img; mkfs.<fs> img; mount -o loop`). Run the
   filesystem-identity and `tests/test_getattrlist_common.py` fixtures with
   `TMPDIR` pointed there, then repeat the four acceptance checks with the
   cache on that filesystem. Record the evidence under
   `.cache/evidence/host-fs-<name>/`.
4. Keep `python3 -m unittest discover -s tests` green on every supported
   filesystem, not only btrfs.
