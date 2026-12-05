"""Offline C + Python gate tests for shared-cache-safe display bridges."""
from __future__ import annotations

import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = Path("/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp")
RUNTIME_ROOT = ROOT / ".cache/large/runtime26-mount/root/Library/Developer/CoreSimulator/Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"

XPC_UUID = bytes.fromhex("5c74d94fa65c39d3823c1f19b994db3d")
DRIVER_UUID = bytes.fromhex("1b77a223cc083c90acf2401df0d4b14a")

XPC_LOOKUP_PREFIX = bytes.fromhex("554889e54883ec20488b05")
XPC_LOOKUP_SUFFIX = bytes.fromhex("488b00488945f80f57c04c8d45e0410f29")
XPC_GETTER = bytes.fromhex("8b87c0000000c3")
XPC_SETTER = bytes.fromhex("c783c000000002000000")
XPC_MAGIC = bytes.fromhex("435058403f63707821435058")

DRIVER_LOOKUP = bytes.fromhex("e8590c0200")
DRIVER_CREATE = bytes.fromhex("e8e40c0200")
DRIVER_ENABLE = bytes.fromhex("e8d00c0200")

HARNESS_C = r"""
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

extern int xsim_runtime_host_check_xpc_lookup_gate(const void *base, const unsigned char **lookup_out);
extern int xsim_iosurface_host_check_xpc_image(const void *base);
extern int xsim_metal_host_check_xpc_image(const void *base);
extern int xsim_metal_host_check_driver_image(const void *base);

/* Minimal stubs so the simulator Mach-O bridge translation units link as a host ELF test. */
typedef struct { const char *fname; void *fbase; const char *sname; void *saddr; } xsim_dl_info_t;
uint32_t mach_task_self_ = 1;
uint32_t bootstrap_port = 2;
const unsigned char _xpc_type_dictionary[8] = {0};
const unsigned char _xpc_type_connection[8] = {0};

int *__error(void) { static int e = 0; return &e; }
const char *getprogname(void) { return "gate-test"; }
void _exit(int status) { exit(status); }
void *dlopen(const char *p, int m) { (void)p; (void)m; return 0; }
void *dlsym(void *h, const char *s) { (void)h; (void)s; return 0; }
int dladdr(const void *a, xsim_dl_info_t *i) { (void)a; (void)i; return 0; }
int bootstrap_look_up(uint32_t b, const char *n, uint32_t *p) { (void)b; (void)n; (void)p; return -1; }
int task_get_special_port(uint32_t t, int w, uint32_t *p) { (void)t; (void)w; (void)p; return -1; }
int mach_port_type(uint32_t t, uint32_t n, uint32_t *pt) { (void)t; (void)n; (void)pt; return -1; }
int mach_port_get_refs(uint32_t t, uint32_t n, int r, uint32_t *c) { (void)t; (void)n; (void)r; (void)c; return -1; }
int mach_port_mod_refs(uint32_t t, uint32_t n, int r, int d) { (void)t; (void)n; (void)r; (void)d; return -1; }
int mach_port_deallocate(uint32_t t, uint32_t n) { (void)t; (void)n; return -1; }
void *xpc_endpoint_create_mach_port_4sim(uint32_t p) { (void)p; return 0; }
void *xpc_connection_create_from_endpoint(void *e) { (void)e; return 0; }
void xpc_connection_enable_sim2host_4sim(void *c) { (void)c; }
void *xpc_connection_create_mach_service(const char *n, void *q, uint64_t f) { (void)n; (void)q; (void)f; return 0; }
void xpc_connection_set_target_queue(void *c, void *q) { (void)c; (void)q; }
const void *xpc_get_type(void *o) { (void)o; return 0; }
void xpc_release(void *o) { (void)o; }
int xsim_bootstrap_legacy_lookup(uint32_t b, const char *n, uint32_t *p) { (void)b; (void)n; (void)p; return -1; }
int xsim_metal_tramp_lookup(uint32_t b, const char *n, uint32_t *p) { (void)b; (void)n; (void)p; return -1; }
void *xsim_metal_tramp_create(const char *n, void *q, uint64_t f) { (void)n; (void)q; (void)f; return 0; }
void xsim_metal_tramp_enable(void *c) { (void)c; }

static void *read_blob(const char *path, size_t *out_len)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return 0; }
    long sz = ftell(f);
    if (sz <= 0 || fseek(f, 0, SEEK_SET) != 0) { fclose(f); return 0; }
    void *buf = malloc((size_t)sz);
    if (!buf || fread(buf, 1, (size_t)sz, f) != (size_t)sz) { free(buf); fclose(f); return 0; }
    fclose(f);
    if (out_len) *out_len = (size_t)sz;
    return buf;
}

int main(int argc, char **argv)
{
    if (argc < 3) return 2;
    const char *mode = argv[1];
    size_t len = 0;
    unsigned char *buf = read_blob(argv[2], &len);
    if (!buf) return 3;

    if (mode[0] == 'x') {
        const unsigned char *lookup = 0;
        int r1 = xsim_runtime_host_check_xpc_lookup_gate(buf, &lookup);
        int r2 = xsim_iosurface_host_check_xpc_image(buf);
        int r3 = xsim_metal_host_check_xpc_image(buf);
        int ptr_ok = (r1 == 0) ? (lookup == buf + 0x161ca) : (lookup == 0);
        printf("rhi=%d ios=%d met=%d ptr_ok=%d\n", r1, r2, r3, ptr_ok);
        free(buf);
        return (r1 == 0 && r2 == 0 && r3 == 0 && ptr_ok) ? 0 : 1;
    }
    if (mode[0] == 'm') {
        int r = xsim_metal_host_check_driver_image(buf);
        printf("drv=%d\n", r);
        free(buf);
        return r == 0 ? 0 : 1;
    }
    free(buf);
    return 2;
}
"""


def _build_synthetic_macho(
    *,
    uuid: bytes,
    segments: list[tuple[str, int, int, int]],
    total_size: int,
    patches: dict[int, bytes],
) -> bytearray:
    buf = bytearray(total_size)
    cmds = bytearray()
    cmds.extend(struct.pack("<2I", 0x1B, 24) + uuid)
    for name, vmaddr, vmsize, initprot in segments:
        seg_name = name.encode("ascii")[:16].ljust(16, b"\x00")
        cmds.extend(
            struct.pack("<2I", 0x19, 72)
            + seg_name
            + struct.pack("<4Q4I", vmaddr, vmsize, 0, vmsize, initprot, initprot, 0, 0)
        )
    ncmds = 1 + len(segments)
    struct.pack_into("<8I", buf, 0, 0xFEEDFACF, 0x01000007, 3, 6, ncmds, len(cmds), 0, 0)
    buf[32:32 + len(cmds)] = cmds
    for off, payload in patches.items():
        buf[off:off + len(payload)] = payload
    return buf


def _make_xpc_image(*, text_vm: int, dc_vm: int, dc_size: int, disp32: int) -> bytearray:
    lookup = XPC_LOOKUP_PREFIX + struct.pack("<i", disp32) + XPC_LOOKUP_SUFFIX
    return _build_synthetic_macho(
        uuid=XPC_UUID,
        segments=[("__TEXT", text_vm, 0x40000, 5), ("__DATA_CONST", dc_vm, dc_size, 3)],
        total_size=0x40000,
        patches={
            0xB541: XPC_GETTER,
            0xE45E: XPC_SETTER,
            0x161CA: lookup,
            0x36CA0: XPC_MAGIC,
        },
    )


def _make_driver_image(*, text_vm: int) -> bytearray:
    return _build_synthetic_macho(
        uuid=DRIVER_UUID,
        segments=[("__TEXT", text_vm, 0x3B000, 5), ("__DATA_CONST", text_vm + 0x39000000 if text_vm else 0x3B000, 0xDA08, 3)],
        total_size=0x3B000,
        patches={
            0x31B2: DRIVER_LOOKUP,
            0x3259: DRIVER_CREATE,
            0x3273: DRIVER_ENABLE,
        },
    )


def _intel_slice(data: bytes) -> bytes:
    if data[:4] == b"\xca\xfe\xba\xbe":
        cnt = struct.unpack_from(">I", data, 4)[0]
        for i in range(cnt):
            cpu, _, off, sz, _ = struct.unpack_from(">5I", data, 8 + i * 20)
            if cpu == 0x01000007:
                return data[off:off + sz]
        raise ValueError("Missing x86_64 slice")
    return data


def _extract_shared_cache_text(cache_dir: Path, image_path: str) -> bytes:
    files = sorted(
        p for p in cache_dir.iterdir()
        if p.is_file() and p.name.startswith("dyld_sim_shared_cache_x86_64") and not p.name.endswith(".map")
    )
    main = (cache_dir / "dyld_sim_shared_cache_x86_64").read_bytes()
    segs = []
    for idx, p in enumerate(files):
        with p.open("rb") as f:
            hdr = f.read(0x400)
        mo, mc = struct.unpack_from("<2I", hdr, 16)
        for i in range(mc):
            addr, sz, foff, _, _ = struct.unpack_from("<3Q2I", hdr, mo + i * 32)
            segs.append((addr, addr + sz, files[idx], foff))

    def read_vm(addr: int, length: int) -> bytes:
        for start, end, fp, foff in segs:
            if start <= addr and addr + length <= end:
                with fp.open("rb") as f:
                    f.seek(foff + (addr - start))
                    return f.read(length)
        raise KeyError(f"VM range {addr:#x}+{length:#x} missing from shared cache")

    img_off, img_cnt = struct.unpack_from("<2I", main, 0x1C0)
    target_addr = None
    for i in range(img_cnt):
        addr, _, _, path_off, _ = struct.unpack_from("<3Q2I", main, img_off + i * 32)
        end = main.index(b"\x00", path_off)
        if main[path_off:end].decode("utf-8", "replace") == image_path:
            target_addr = addr
            break
    if target_addr is None:
        raise FileNotFoundError(f"{image_path} not in shared cache")

    hdr = read_vm(target_addr, 0x4000)
    ncmds = struct.unpack_from("<I", hdr, 16)[0]
    cur = 32
    text_vmsize = None
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<2I", hdr, cur)
        if cmd == 0x19 and sz >= 72:
            segname = hdr[cur + 8:cur + 24].split(b"\x00", 1)[0].decode("ascii", "replace")
            if segname == "__TEXT":
                text_vmsize = struct.unpack_from("<Q", hdr, cur + 32)[0]
                break
        cur += sz
    if not text_vmsize:
        raise ValueError(f"Missing __TEXT in {image_path}")
    return read_vm(target_addr, text_vmsize)


class SharedCacheBridgeGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp = tempfile.TemporaryDirectory()
        tmp = Path(cls._tmp.name)
        src_dir = ROOT / "native/display"
        objs = []
        for name in ("runtime_host_init.c", "iosurface_host_compat.c", "metal_host_compat.c"):
            raw = (src_dir / name).read_text(encoding="utf-8")
            # Keep Mach-O C gate logic bit-for-bit identical; only translate section("__DATA,__interpose") for ELF.
            adapted = raw.replace('section("__DATA,__interpose")', 'section("xsim_test_interpose")')
            src_out = tmp / name
            src_out.write_text(adapted, encoding="utf-8")
            obj_out = tmp / (Path(name).stem + ".o")
            subprocess.run(
                [
                    "clang-19",
                    "-ffreestanding",
                    "-fblocks",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(src_dir),
                    "-c",
                    str(src_out),
                    "-o",
                    str(obj_out),
                ],
                check=True,
            )
            objs.append(obj_out)

        harness_c = tmp / "harness.c"
        harness_c.write_text(HARNESS_C, encoding="utf-8")
        cls.runner = tmp / "gate_runner"
        subprocess.run(
            ["clang-19", "-O2", "-Wall", "-Wextra", "-Werror", str(harness_c), *map(str, objs), "-o", str(cls.runner)],
            check=True,
        )

    @classmethod
    def tearDownClass(cls) -> None:
        cls._tmp.cleanup()

    def _run_gate(self, mode: str, payload: bytes) -> subprocess.CompletedProcess[str]:
        with tempfile.NamedTemporaryFile(dir=self._tmp.name, delete=False) as tf:
            tf.write(payload)
            path = Path(tf.name)
        try:
            return subprocess.run(
                [str(self.runner), mode, str(path)],
                capture_output=True,
                text=True,
            )
        finally:
            path.unlink(missing_ok=True)

    def test_synthetic_standalone_and_shared_cache_xpc_gates(self) -> None:
        standalone = _make_xpc_image(text_vm=0, dc_vm=0x44000, dc_size=0x7000, disp32=0x2E29F)
        res_st = self._run_gate("x", bytes(standalone))
        self.assertEqual(res_st.returncode, 0, res_st.stdout + res_st.stderr)

        shared = _make_xpc_image(
            text_vm=0x7FF8027A3000,
            dc_vm=0x7FF840006640,
            dc_size=0x6720,
            disp32=0x3D84D8DF,
        )
        res_sc = self._run_gate("x", bytes(shared))
        self.assertEqual(res_sc.returncode, 0, res_sc.stdout + res_sc.stderr)

    def test_synthetic_standalone_and_shared_cache_driver_gates(self) -> None:
        standalone = _make_driver_image(text_vm=0)
        res_st = self._run_gate("m", bytes(standalone))
        self.assertEqual(res_st.returncode, 0, res_st.stdout + res_st.stderr)

        shared = _make_driver_image(text_vm=0x7FFC07C90000)
        res_sc = self._run_gate("m", bytes(shared))
        self.assertEqual(res_sc.returncode, 0, res_sc.stdout + res_sc.stderr)

    def test_rejects_corrupted_uuid_segments_disp32_and_gate_bytes(self) -> None:
        # 1. disp32 pointing outside __DATA_CONST fails runtime_host_init check.
        bad_disp = _make_xpc_image(
            text_vm=0x7FF8027A3000,
            dc_vm=0x7FF840006640,
            dc_size=0x6720,
            disp32=0x100,
        )
        res = self._run_gate("x", bytes(bad_disp))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("rhi=-1", res.stdout)
        self.assertIn("ptr_ok=1", res.stdout)

        # 2. Flipped prefix byte fails runtime_host_init check.
        bad_prefix = _make_xpc_image(text_vm=0, dc_vm=0x44000, dc_size=0x7000, disp32=0x2E29F)
        bad_prefix[0x161CA] ^= 0x01
        res = self._run_gate("x", bytes(bad_prefix))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("rhi=-1", res.stdout)

        # 3. Flipped suffix byte fails runtime_host_init check.
        bad_suffix = _make_xpc_image(text_vm=0, dc_vm=0x44000, dc_size=0x7000, disp32=0x2E29F)
        bad_suffix[0x161CA + 20] ^= 0x01
        res = self._run_gate("x", bytes(bad_suffix))
        self.assertNotEqual(res.returncode, 0)
        self.assertIn("rhi=-1", res.stdout)

        # 4. Missing __TEXT rejects all three xpc checks cleanly.
        no_text = _build_synthetic_macho(
            uuid=XPC_UUID,
            segments=[("__DATA_CONST", 0x44000, 0x7000, 3)],
            total_size=0x40000,
            patches={0xB541: XPC_GETTER, 0xE45E: XPC_SETTER, 0x36CA0: XPC_MAGIC},
        )
        res = self._run_gate("x", bytes(no_text))
        self.assertIn("rhi=-1 ios=-1 met=-1", res.stdout)

        # 5. Short __TEXT below magic/lookup offsets rejects all checks.
        short_text = _build_synthetic_macho(
            uuid=XPC_UUID,
            segments=[("__TEXT", 0x7FF8027A3000, 0x10000, 5), ("__DATA_CONST", 0x7FF840006640, 0x6720, 3)],
            total_size=0x40000,
            patches={
                0xB541: XPC_GETTER,
                0xE45E: XPC_SETTER,
                0x161CA: XPC_LOOKUP_PREFIX + struct.pack("<i", 0x3D84D8DF) + XPC_LOOKUP_SUFFIX,
                0x36CA0: XPC_MAGIC,
            },
        )
        res = self._run_gate("x", bytes(short_text))
        self.assertIn("rhi=-1 ios=-1 met=-1", res.stdout)

        # 6. Wrong driver UUID fails MTLSimDriver check.
        bad_drv = _make_driver_image(text_vm=0x7FFC07C90000)
        bad_drv[40] ^= 0xFF
        res = self._run_gate("m", bytes(bad_drv))
        self.assertIn("drv=-1", res.stdout)

    def test_real_runtime_root_and_shared_cache_images(self) -> None:
        if not (RUNTIME_ROOT / "usr/lib/system/libxpc.dylib").is_file():
            self.skipTest("Mounted iOS 26.5 RuntimeRoot unavailable")
        if not (CACHE_DIR / "dyld_sim_shared_cache_x86_64").is_file():
            self.skipTest("Uncompressed dyld_sim shared cache unavailable")

        xpc_disk = _intel_slice((RUNTIME_ROOT / "usr/lib/system/libxpc.dylib").read_bytes())
        self.assertEqual(self._run_gate("x", xpc_disk).returncode, 0)
        mtl_disk = _intel_slice((RUNTIME_ROOT / "System/Library/PrivateFrameworks/MTLSimDriver.framework/MTLSimDriver").read_bytes())
        self.assertEqual(self._run_gate("m", mtl_disk).returncode, 0)

        xpc_cache = _extract_shared_cache_text(CACHE_DIR, "/usr/lib/system/libxpc.dylib")
        res_xc = self._run_gate("x", xpc_cache)
        self.assertEqual(res_xc.returncode, 0, res_xc.stdout + res_xc.stderr)
        mtl_cache = _extract_shared_cache_text(CACHE_DIR, "/System/Library/PrivateFrameworks/MTLSimDriver.framework/MTLSimDriver")
        res_mc = self._run_gate("m", mtl_cache)
        self.assertEqual(res_mc.returncode, 0, res_mc.stdout + res_mc.stderr)


if __name__ == "__main__":
    unittest.main()
