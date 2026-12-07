"""Offline tests for Step 6 Wave 4 darlingserver patch, XSIM_CATALOG_V2 entitlements, and builder."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest

from tools import build_dserver_perf_phase1 as p1
from tools import build_step6_wave4_dserver as builder

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave4.patch"
WAVE6_7_PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave6_7.patch"
WAVE3_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave3")
WAVE4_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave4")
WAVE6_6B_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave6_6b")
CATALOG_V2_DIR = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog-v2")
CATALOG_V2_PATH = CATALOG_V2_DIR / "server.v2.tsv"
ENTITLEMENTS_V2_PATH = CATALOG_V2_DIR / "entitlements.bin"
WAVE4_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave4")
LEGACY_PUBLISH_IMAGE = "e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"


REAL_CATALOG_V2_CHECK_CPP = r"""
#include "signature_catalog.hpp"
#include <cassert>
#include <cstring>
#include <string>
#include <vector>

static uint32_t be32(const unsigned char* p) {
    return (static_cast<uint32_t>(p[0]) << 24) |
           (static_cast<uint32_t>(p[1]) << 16) |
           (static_cast<uint32_t>(p[2]) << 8) |
           static_cast<uint32_t>(p[3]);
}

static const Xsim::CatalogRecord* findByIdentifier(const Xsim::SignatureCatalog& cat, const char* id) {
    for (const auto& rec : cat.records) {
        if (rec.identifier == id) return &rec;
    }
    return nullptr;
}

int main() {
    const auto& cat = Xsim::SignatureCatalog::get();
    assert(!cat.generation.empty());
    assert(!cat.records.empty());
    assert(!cat.entitlementPack.empty());

    const auto* sb = findByIdentifier(cat, "com.apple.springboard");
    const auto* lsd = findByIdentifier(cat, "com.apple.lsd");
    const auto* inst = findByIdentifier(cat, "com.apple.installd");
    const auto* bbd = findByIdentifier(cat, "com.apple.backboardd");
    const auto* icon = findByIdentifier(cat, "com.apple.iconservicesagent");
    assert(sb && lsd && inst && bbd && icon);

    // Simulator section policy true: SpringBoard, lsd, installd, backboardd, iconservicesagent resolve sec_xml / sec_der.
    for (const auto* rec : {sb, lsd, inst, bbd, icon}) {
        const Xsim::BlobSpan* span = nullptr;
        bool wrap = false;
        const char* source = nullptr;
        std::vector<unsigned char> out;

        Xsim::selectEntitlementSpan(*rec, 7, true, span, wrap, source);
        assert(span && wrap && std::string(source) == "sec_xml");
        uint32_t expectedXml = 8u + span->length;
        assert(Xsim::entitlementBlobBytes(false, 0xfade7171U, span, wrap, cat.entitlementPack, 131072, out) == 22);
        assert(out.empty());
        assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, cat.entitlementPack, 7, out) == 34);
        assert(out.empty());
        assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, cat.entitlementPack, 8, out) == 34);
        assert(out.size() == 8 && be32(out.data()) == 0 && be32(out.data() + 4) == expectedXml);
        assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, cat.entitlementPack, expectedXml, out) == 0);
        assert(out.size() == expectedXml && be32(out.data()) == 0xfade7171U && be32(out.data() + 4) == expectedXml);
        assert(std::string(reinterpret_cast<const char*>(out.data() + 8), out.size() - 8).find("<plist") != std::string::npos);

        Xsim::selectEntitlementSpan(*rec, 16, true, span, wrap, source);
        assert(span && wrap && std::string(source) == "sec_der");
        uint32_t expectedDer = 8u + span->length;
        assert(Xsim::entitlementBlobBytes(true, 0xfade7172U, span, wrap, cat.entitlementPack, expectedDer, out) == 0);
        assert(out.size() == expectedDer && be32(out.data()) == 0xfade7172U && be32(out.data() + 4) == expectedDer);
        assert(out[8] == 0x70);

        // Policy off falls back to embedded empty stub slot5_stub / slot7_stub.
        Xsim::selectEntitlementSpan(*rec, 7, false, span, wrap, source);
        assert(span && !wrap && std::string(source) == "slot5_stub");
        Xsim::selectEntitlementSpan(*rec, 16, false, span, wrap, source);
        assert(span && !wrap && std::string(source) == "slot7_stub");
    }

    // Binary with genuine non-empty slot5/slot7 uses slot5/slot7 directly without wrapping.
    const auto* barcode = findByIdentifier(cat, "com.apple.BarcodeScanner");
    assert(barcode);
    {
        const Xsim::BlobSpan* span = nullptr;
        bool wrap = false;
        const char* source = nullptr;
        std::vector<unsigned char> out;
        Xsim::selectEntitlementSpan(*barcode, 7, true, span, wrap, source);
        assert(span && !wrap && std::string(source) == "slot5");
        assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, cat.entitlementPack, span->length, out) == 0);
        assert(out.size() == span->length && be32(out.data()) == 0xfade7171U && be32(out.data() + 4) == span->length);

        Xsim::selectEntitlementSpan(*barcode, 16, true, span, wrap, source);
        assert(span && !wrap && std::string(source) == "slot7");
        assert(Xsim::entitlementBlobBytes(true, 0xfade7172U, span, wrap, cat.entitlementPack, span->length, out) == 0);
        assert(out.size() == span->length && be32(out.data()) == 0xfade7172U && be32(out.data() + 4) == span->length);
    }
    return 0;
}
"""


class Step6Wave4DserverTests(unittest.TestCase):
    def test_wave4_patch_structure_and_clean_apply_to_wave3(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing patch {PATCH_PATH}")
        text = PATCH_PATH.read_text(encoding="utf-8")
        for expected in (
            "XSIM_ENTITLEMENT_SIM_SECTION_POLICY",
            "operation != 7 && operation != 16",
            "XSIM_CSOPS_ENTITLEMENTS",
            "selectEntitlementSpan",
            "entitlementBlobBytes",
            "if (!catalogRecord) return -45;",
            "if (!signedValid) return -22;",
            "if (operationError && identityOutput.empty()) return -operationError;",
            "XSIM_CATALOG_V2",
            "XSIM_ENTITLEMENTS_PATH",
        ):
            self.assertIn(expected, text)

        if not WAVE3_SRC.is_dir():
            self.skipTest(f"Wave 3 source directory absent: {WAVE3_SRC}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-copy"
            for rel in ("src/process.cpp", "xsim/signature_catalog.hpp"):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(WAVE3_SRC / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(
                (copy_dir / "xsim/signature_catalog.hpp").read_bytes(),
                (REPO_ROOT / "native/signature_catalog.hpp").read_bytes(),
            )
            proc_text = (copy_dir / "src/process.cpp").read_text(encoding="utf-8")
            # Both fast path and slow path call selectEntitlementSpan and entitlementBlobBytes and log XSIM_CSOPS_ENTITLEMENTS.
            self.assertEqual(proc_text.count("XSIM_CSOPS_ENTITLEMENTS"), 2)
            self.assertGreaterEqual(proc_text.count("selectEntitlementSpan("), 3)
            self.assertGreaterEqual(proc_text.count("entitlementBlobBytes("), 3)
            self.assertIn("if (!catalogRecord) return -45;", proc_text)
            self.assertIn("if (!signedValid) return -22;", proc_text)

    def test_wave4_source_synced_with_native_and_keeps_wave3_fixes(self) -> None:
        if not WAVE4_SRC.is_dir():
            self.skipTest(f"Wave 4 source directory absent: {WAVE4_SRC}")
        self.assertEqual(
            (WAVE4_SRC / "xsim/signature_catalog.hpp").read_bytes(),
            (REPO_ROOT / "native/signature_catalog.hpp").read_bytes(),
        )
        proc_text = (WAVE4_SRC / "src/process.cpp").read_text(encoding="utf-8")
        log_text = (WAVE4_SRC / "src/logging.cpp").read_text(encoding="utf-8")
        for wave3_token in (
            "XSIM_CATALOG_PUBLISH_ALL",
            "catalogMatchesApproved",
            "caller->_resolveExecLocked()",
            "target->_resolveExecLocked()",
        ):
            self.assertIn(wave3_token, proc_text)
        self.assertIn("XSIM_DSERVER_FATAL", log_text)

    def test_prepare_wave4_source_deterministic(self) -> None:
        if not WAVE3_SRC.is_dir():
            self.skipTest(f"Wave 3 source directory absent: {WAVE3_SRC}")
        with tempfile.TemporaryDirectory() as tmp:
            dst = Path(tmp) / "wave4-src"
            res = builder.prepare_wave4_source(
                base_source=WAVE3_SRC,
                source=dst,
                patch_path=PATCH_PATH,
                force=False,
            )
            self.assertEqual(res, dst)
            self.assertEqual(
                (dst / "xsim/signature_catalog.hpp").read_bytes(),
                (REPO_ROOT / "native/signature_catalog.hpp").read_bytes(),
            )
            if WAVE4_SRC.is_dir():
                self.assertEqual(
                    (dst / "src/process.cpp").read_bytes(),
                    (WAVE4_SRC / "src/process.cpp").read_bytes(),
                )

    def test_real_catalog_v2_and_entitlement_lookup_if_present(self) -> None:
        if not CATALOG_V2_PATH.is_file() or not ENTITLEMENTS_V2_PATH.is_file():
            self.skipTest(f"Catalog v2 absent under {CATALOG_V2_DIR}")

        manifest_path = CATALOG_V2_DIR / "snapshot.json"
        self.assertTrue(manifest_path.is_file(), f"Missing {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for required_name in ("catalog.json", "server.tsv", "server.v2.tsv", "entitlements.bin"):
            self.assertIn(required_name, manifest["files"])
            self.assertEqual(
                manifest["files"][required_name],
                p1.sha256_file(CATALOG_V2_DIR / required_name),
            )
        self.assertLess(CATALOG_V2_PATH.stat().st_size, 4 * 1024 * 1024)
        self.assertLessEqual(ENTITLEMENTS_V2_PATH.stat().st_size, 32 * 1024 * 1024)

        cxx = shutil.which("clang++-18") or shutil.which("c++") or shutil.which("g++")
        self.assertIsNotNone(cxx, "C++ compiler required")
        cat_sha = p1.sha256_file(CATALOG_V2_PATH)
        ent_sha = p1.sha256_file(ENTITLEMENTS_V2_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "check_v2.cpp"
            exe = root / "check_v2"
            src.write_text(REAL_CATALOG_V2_CHECK_CPP, encoding="utf-8")
            res = subprocess.run(
                [
                    cxx,
                    "-std=c++17",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(REPO_ROOT / "native"),
                    f'-DXSIM_CATALOG_PATH="{CATALOG_V2_PATH}"',
                    f'-DXSIM_CATALOG_SHA="{cat_sha}"',
                    f'-DXSIM_ENTITLEMENTS_PATH="{ENTITLEMENTS_V2_PATH}"',
                    f'-DXSIM_ENTITLEMENTS_SHA="{ent_sha}"',
                    "-DXSIM_CATALOG_PUBLISH_ALL=1",
                    str(src),
                    "-o",
                    str(exe),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)
            run_res = subprocess.run([str(exe)], timeout=30, capture_output=True, text=True)
            self.assertEqual(run_res.returncode, 0, run_res.stderr)

    def test_build_wave4_compile_args(self) -> None:
        catalog = CATALOG_V2_PATH
        entitlements = ENTITLEMENTS_V2_PATH
        cat_sha = "a" * 64
        ent_sha = "b" * 64
        cpp_row = {
            "command": "/usr/bin/clang++ -O0 -std=c++17 -o x.o -c process.cpp",
            "output": "src/external/darlingserver/CMakeFiles/darlingserver.dir/src/process.cpp.o",
        }
        rel_cpp, args_cpp = builder.build_wave4_compile_args(
            cpp_row,
            catalog=catalog,
            catalog_sha=cat_sha,
            entitlements=entitlements,
            entitlements_sha=ent_sha,
        )
        self.assertEqual(rel_cpp, "CMakeFiles/darlingserver.dir/src/process.cpp.o")
        self.assertIn("-O2", args_cpp)
        self.assertNotIn("-O0", args_cpp)
        self.assertIn(f'-DXSIM_CATALOG_PATH="{catalog}"', args_cpp)
        self.assertIn(f'-DXSIM_CATALOG_SHA="{cat_sha}"', args_cpp)
        self.assertIn(f'-DXSIM_ENTITLEMENTS_PATH="{entitlements}"', args_cpp)
        self.assertIn(f'-DXSIM_ENTITLEMENTS_SHA="{ent_sha}"', args_cpp)
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", args_cpp)
        self.assertIn("-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1", args_cpp)
        self.assertIn("-DXSIM_TOKEN_PUBLISH=1", args_cpp)
        self.assertFalse(any("XSIM_CATALOG_PUBLISH_IMAGE" in item for item in args_cpp))

        dt_row = {
            "command": "/usr/bin/clang -c locks.c -o locks.c.o",
            "output": "src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/locks.c.o",
        }
        rel_dt, args_dt = builder.build_wave4_compile_args(
            dt_row,
            catalog=catalog,
            catalog_sha=cat_sha,
            entitlements=entitlements,
            entitlements_sha=ent_sha,
        )
        self.assertEqual(rel_dt, "duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/locks.c.o")
        self.assertIn("-O2", args_dt)
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", args_dt)
        self.assertIn("-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1", args_dt)
        self.assertNotIn("-DXSIM_TOKEN_PUBLISH=1", args_dt)
        self.assertFalse(any("XSIM_CATALOG_PUBLISH_IMAGE" in item for item in args_dt))

    def test_build_wave4_compile_args_startup_loader_sha256_override(self) -> None:
        cat_sha = "a" * 64
        ent_sha = "b" * 64
        loader_sha = "c" * 64
        cpp_row = {
            "command": "/usr/bin/clang++ -O0 -std=c++17 -include /build/xsim-loader-hash.h -o x.o -c process.cpp",
            "output": "src/external/darlingserver/CMakeFiles/darlingserver.dir/src/process.cpp.o",
        }
        _, args_cpp = builder.build_wave4_compile_args(
            cpp_row,
            catalog=CATALOG_V2_PATH,
            catalog_sha=cat_sha,
            entitlements=ENTITLEMENTS_V2_PATH,
            entitlements_sha=ent_sha,
            startup_loader_sha256=loader_sha,
        )
        self.assertIn("/out/xsim-loader-hash.h", args_cpp)
        self.assertNotIn("/build/xsim-loader-hash.h", args_cpp)

        args = builder.parse_args(["--startup-loader-sha256", loader_sha])
        self.assertEqual(args.startup_loader_sha256, loader_sha)

        with self.assertRaises(ValueError):
            builder.build_wave4_compile_args(
                cpp_row,
                catalog=CATALOG_V2_PATH,
                catalog_sha=cat_sha,
                entitlements=ENTITLEMENTS_V2_PATH,
                entitlements_sha=ent_sha,
                startup_loader_sha256="not-a-sha256",
            )

    def test_built_wave4_dserver_binary_and_receipt_if_present(self) -> None:
        bin_path = WAVE4_OUT_ROOT / "darlingserver"
        receipt_path = WAVE4_OUT_ROOT / "dserver-build-receipt.json"
        if not bin_path.is_file() or not receipt_path.is_file():
            self.skipTest(f"Wave 4 darlingserver artifact absent under {WAVE4_OUT_ROOT}")

        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["darlingserver"], str(bin_path))
        self.assertEqual(receipt["darlingserver_sha256"], p1.sha256_file(bin_path))
        self.assertEqual(receipt["catalog"], str(CATALOG_V2_PATH))
        self.assertEqual(receipt["catalog_sha256"], p1.sha256_file(CATALOG_V2_PATH))
        self.assertEqual(receipt["entitlements"], str(ENTITLEMENTS_V2_PATH))
        self.assertEqual(receipt["entitlements_sha256"], p1.sha256_file(ENTITLEMENTS_V2_PATH))
        self.assertEqual(receipt["patch_sha256"], p1.sha256_file(PATCH_PATH))
        self.assertEqual(receipt["opt_level"], "-O2")
        self.assertTrue(receipt["publish_all"])
        self.assertTrue(receipt["token_publish"])
        self.assertTrue(receipt["sim_section_policy"])
        self.assertIsNone(receipt["publish_image"])
        self.assertEqual(receipt["compile_units"], 46)
        flags_joined = " ".join(receipt["compile_flags"])
        self.assertIn("-O2", receipt["compile_flags"])
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", receipt["compile_flags"])
        self.assertIn("-DXSIM_TOKEN_PUBLISH=1", receipt["compile_flags"])
        self.assertIn("-DXSIM_ENTITLEMENT_SIM_SECTION_POLICY=1", receipt["compile_flags"])
        self.assertNotIn("XSIM_CATALOG_PUBLISH_IMAGE", flags_joined)

        blob = bin_path.read_bytes()
        for callnum in range(0x58530001, 0x5853000A):
            self.assertIn(struct.pack("<I", callnum), blob, f"Missing RPC callnum {hex(callnum)}")
        self.assertEqual(builder.verify_rpc_callnums(bin_path), [hex(n) for n in range(0x58530001, 0x5853000A)])
        self.assertIn(b"XSIM_CATALOG_V2\t", blob)
        self.assertIn(b"XSIM_CSOPS_ENTITLEMENTS", blob)
        self.assertIn(b"XSIM_CATALOG_REPLY", blob)
        self.assertIn(b"XSIM_SPRINGBOARD_LOAD_VALID", blob)
        self.assertIn(b"XSIM_INSTALLD_LOAD_VALID", blob)
        self.assertIn(b"XSIM_LSD_LOAD_VALID", blob)
        self.assertIn(str(CATALOG_V2_PATH).encode("utf-8"), blob)
        self.assertIn(str(ENTITLEMENTS_V2_PATH).encode("utf-8"), blob)
        self.assertIn(receipt["catalog_sha256"].encode("utf-8"), blob)
        self.assertIn(receipt["entitlements_sha256"].encode("utf-8"), blob)
        self.assertNotIn(LEGACY_PUBLISH_IMAGE.encode("utf-8"), blob)

    def test_wave6_7_patch_structure_and_clean_apply_to_wave6_6b(self) -> None:
        self.assertTrue(WAVE6_7_PATCH_PATH.is_file(), f"Missing patch {WAVE6_7_PATCH_PATH}")
        text = WAVE6_7_PATCH_PATH.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "duct-tape/src/psynch.c",
                "duct-tape/src/thread.c",
                "src/process.cpp",
                "src/sandbox.cpp",
            },
        )
        for expected in (
            'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=5',
            'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=6',
            'tokenLog.debug()<<"XSIM_TOKEN_WIRE call=7',
            "if(result!=0 || authorityBit==0) logToken(tokenLog.warning());",
            "else logToken(tokenLog.debug());",
            'processLog.debug() << "XSIM_CATALOG_BIND pid="',
            'dtape_log_warning("stub: thread_guard_violation fatal=1',
            'dtape_log_debug("stub: thread_guard_violation fatal=0',
            "#include <darlingserver/duct-tape/log.h>",
            'dtape_log_debug("stub: shim___pthread_testcancel")',
            'dtape_log_debug("stub: shim_uthread_is_cancelled")',
        ):
            self.assertIn(expected, text)

        if not WAVE6_6B_SRC.is_dir():
            self.skipTest(f"Wave 6.6b source directory absent: {WAVE6_6B_SRC}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_7"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(WAVE6_6B_SRC / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(WAVE6_7_PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(WAVE6_7_PATCH_PATH)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_7_source(copy_dir)

    def test_wave6_7_cli_and_defaults_preserve_wave4(self) -> None:
        self.assertEqual(builder.DEFAULT_PATCH, PATCH_PATH)
        self.assertEqual(builder.DEFAULT_SOURCE, WAVE4_SRC)
        self.assertEqual(builder.DEFAULT_BASE_SOURCE, WAVE3_SRC)
        self.assertEqual(builder.DEFAULT_OUT_ROOT, WAVE4_OUT_ROOT)
        self.assertEqual(builder.WAVE6_7_PATCH, WAVE6_7_PATCH_PATH)
        self.assertEqual(builder.WAVE6_6B_SOURCE, WAVE6_6B_SRC)
        self.assertNotEqual(builder.WAVE6_7_OUT_ROOT, Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_6b"))

        default_args = builder.parse_args([])
        self.assertFalse(default_args.wave6_7)
        self.assertFalse(default_args.wave6_8)
        self.assertFalse(default_args.wave6_9)
        w67_args = builder.parse_args(["--wave6-7"])
        self.assertTrue(w67_args.wave6_7)
        w68_args = builder.parse_args(["--wave6-8"])
        self.assertTrue(w68_args.wave6_8)
        w69_args = builder.parse_args(["--wave6-9"])
        self.assertTrue(w69_args.wave6_9)
        with self.assertRaises(ValueError):
            builder.main(["--wave6-8", "--wave6-9"])

    def test_wave6_8_patch_structure_and_clean_apply_to_wave6_7(self) -> None:
        w68_patch = builder.WAVE6_8_PATCH
        self.assertTrue(w68_patch.is_file(), f"Missing patch {w68_patch}")
        text = w68_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "duct-tape/src/locks.c",
                "internal-include/darlingserver/message.hpp",
                "src/message.cpp",
                "src/sync-ipc-linux.cpp",
            },
        )
        for expected in (
            "_recvScratch",
            "donor->isDead()",
            "SCHED_RR",
            "SCHED_FIFO",
            "dtape_log_debug(\"Trying to lock mutex without an active thread!\")",
        ):
            self.assertIn(expected, text)

        w67_src = builder.WAVE6_7_SOURCE
        if not w67_src.is_dir():
            self.skipTest(f"Wave 6.7 source directory absent: {w67_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_8"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/sync-ipc-linux.cpp",
                "internal-include/darlingserver/message.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w67_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w68_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w68_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_8_source(copy_dir)

    def test_wave6_9_patch_structure_and_clean_apply_to_wave6_8(self) -> None:
        w69_patch = builder.WAVE6_9_PATCH
        self.assertTrue(w69_patch.is_file(), f"Missing patch {w69_patch}")
        text = w69_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/src/kqchan.c",
                "src/logging.cpp",
            },
        )
        for expected in (
            "callback_lock",
            "kqchan_invoke_callback",
            "caller_at_rsp=0x",
        ):
            self.assertIn(expected, text)

        w68_src = builder.WAVE6_8_SOURCE
        if not w68_src.is_dir():
            self.skipTest(f"Wave 6.8 source directory absent: {w68_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_9"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/sync-ipc-linux.cpp",
                "internal-include/darlingserver/message.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w68_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w69_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w69_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_9_source(copy_dir)

    def test_wave6_11_patch_structure_cli_and_clean_apply_to_wave6_9(self) -> None:
        w611_patch = builder.WAVE6_11_PATCH
        self.assertTrue(w611_patch.is_file(), f"Missing patch {w611_patch}")
        text = w611_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"src/call.cpp"})
        for expected in (
            "XSIM_DSERVER_CALLNUM_ADDFILESIGS = 0x5853000AU",
            "handleAddFileSigsCall",
            "g_fileSigCache",
            "xsim_validate_file_signature",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-11", "--force"])
        self.assertTrue(args.wave6_11)
        self.assertTrue(args.force)

        with tempfile.TemporaryDirectory() as tmp:
            fake_bin = Path(tmp) / "bin"
            fake_bin.write_bytes(
                b"".join(struct.pack("<I", num) for num in builder.EXPECTED_WAVE6_11_RPC_CALLNUMS)
            )
            found = builder.verify_rpc_callnums(
                fake_bin, expected=builder.EXPECTED_WAVE6_11_RPC_CALLNUMS
            )
            self.assertIn("0x5853000a", found)

        w69_src = builder.WAVE6_9_SOURCE
        if not w69_src.is_dir():
            self.skipTest(f"Wave 6.9 source directory absent: {w69_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_11"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "internal-include/darlingserver/message.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w69_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w611_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w611_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_11_source(copy_dir)

    def test_wave6_12_patch_structure_cli_and_clean_apply_to_wave6_11(self) -> None:
        w612_patch = builder.WAVE6_12_PATCH
        self.assertTrue(w612_patch.is_file(), f"Missing patch {w612_patch}")
        text = w612_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "src/thread.cpp",
                "internal-include/darlingserver/server.hpp",
                "src/server.cpp",
                "src/message.cpp",
                "src/process.cpp",
                "src/call.cpp",
            },
        )
        for expected in (
            "lookupEntryByID",
            "_wakeupArmed",
            "_wakeupFired",
            "wasEmpty",
            "parseMapsLine",
            "XSIM_DSERVER_CALL_STATS",
            "recordCallStat",
            "dumpCallStats",
        ):
            self.assertIn(expected, text)
        self.assertNotIn("_wakeupPending", text)

        args = builder.parse_args(["--wave6-12", "--force"])
        self.assertTrue(args.wave6_12)
        self.assertTrue(args.force)

        w611_src = builder.WAVE6_11_SOURCE
        if not w611_src.is_dir():
            self.skipTest(f"Wave 6.11 source directory absent: {w611_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_12"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w611_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w612_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w612_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_12_source(copy_dir)

    def test_xsim_fiber_context_stress_x86_64(self) -> None:
        patch_text = builder.WAVE6_13_PATCH.read_text(encoding="utf-8")
        # Extract the exact fiber struct + asm + make definitions from Wave 6.13 patch so test stays pinned.
        asm_start = patch_text.index('.globl xsim_fiber_save')
        self.assertIn('.globl xsim_fiber_jump', patch_text[asm_start:])
        self.assertIn('xsim_fiber_make', patch_text)

        cpp_src = r'''
#include <atomic>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <thread>
#include <vector>

struct XsimFiberContext {
	uint64_t rbx;
	uint64_t rbp;
	uint64_t r12;
	uint64_t r13;
	uint64_t r14;
	uint64_t r15;
	uint64_t rsp;
	uint64_t rip;
	uint32_t mxcsr;
	uint16_t fcw;
	uint16_t pad;
};
static_assert(sizeof(XsimFiberContext) == 72, "XsimFiberContext layout");
extern "C" int xsim_fiber_save(XsimFiberContext* ctx) __attribute__((returns_twice, noinline));
extern "C" [[noreturn]] void xsim_fiber_jump(const XsimFiberContext* ctx) __attribute__((noinline));

extern "C" {
__asm__(
".text\n"
".p2align 4\n"
".globl xsim_fiber_save\n"
".type xsim_fiber_save, @function\n"
"xsim_fiber_save:\n"
"  movq %rbx, 0(%rdi)\n"
"  movq %rbp, 8(%rdi)\n"
"  movq %r12, 16(%rdi)\n"
"  movq %r13, 24(%rdi)\n"
"  movq %r14, 32(%rdi)\n"
"  movq %r15, 40(%rdi)\n"
"  leaq 8(%rsp), %rax\n"
"  movq %rax, 48(%rdi)\n"
"  movq (%rsp), %rax\n"
"  movq %rax, 56(%rdi)\n"
"  stmxcsr 64(%rdi)\n"
"  fnstcw 68(%rdi)\n"
"  xorl %eax, %eax\n"
"  ret\n"
".size xsim_fiber_save, .-xsim_fiber_save\n"
"\n"
".p2align 4\n"
".globl xsim_fiber_jump\n"
".type xsim_fiber_jump, @function\n"
"xsim_fiber_jump:\n"
"  movq 0(%rdi), %rbx\n"
"  movq 8(%rdi), %rbp\n"
"  movq 16(%rdi), %r12\n"
"  movq 24(%rdi), %r13\n"
"  movq 32(%rdi), %r14\n"
"  movq 40(%rdi), %r15\n"
"  ldmxcsr 64(%rdi)\n"
"  fldcw 68(%rdi)\n"
"  movq 48(%rdi), %rsp\n"
"  movq 56(%rdi), %rcx\n"
"  movl $1, %eax\n"
"  jmp *%rcx\n"
".size xsim_fiber_jump, .-xsim_fiber_jump\n"
);
}

static inline void xsim_fiber_make(XsimFiberContext* ctx, void* stackBase, size_t stackSize, void (*entry)()) {
	memset(ctx, 0, sizeof(*ctx));
	uintptr_t top = (reinterpret_cast<uintptr_t>(stackBase) + stackSize) & ~uintptr_t(15);
	top -= sizeof(uint64_t);
	*reinterpret_cast<uint64_t*>(top) = 0;
	ctx->rsp = static_cast<uint64_t>(top);
	ctx->rip = reinterpret_cast<uint64_t>(entry);
	ctx->mxcsr = 0x1F80u;
	ctx->fcw = 0x037Fu;
}

struct FiberState {
	XsimFiberContext resume{};
	XsimFiberContext intrReturn{};
	alignas(16) uint8_t stack[65536];
	alignas(16) uint8_t contStack[65536];
	volatile bool returning = false;
	bool suspended = false;
	bool inInterrupt = false;
	uint64_t checksum = 0;
	int tid = 0;
};

static thread_local XsimFiberContext tlsTop{};
static thread_local FiberState* tlsFiber = nullptr;

__attribute__((noinline))
static XsimFiberContext* getTopCtx() {
	asm volatile("" ::: "memory");
	return &tlsTop;
}

__attribute__((noinline))
static FiberState*& getTlsFiber() {
	asm volatile("" ::: "memory");
	return tlsFiber;
}

__attribute__((noinline))
static void checkSseAlignmentAndMath(uint64_t seed) {
	alignas(16) float vec[4] = {float(seed & 15) + 1.5f, 2.25f, 3.5f, 4.75f};
	double d = 0.0;
	__asm__ __volatile__(
		"movaps (%1), %%xmm0\n"
		"addps %%xmm0, %%xmm0\n"
		"movaps %%xmm0, (%1)\n"
		: "+m"(vec)
		: "r"(vec)
		: "xmm0", "memory"
	);
	for (int i = 0; i < 4; ++i) d += vec[i];
	assert(std::fabs(d - (2.0 * (float(seed & 15) + 12.0f))) < 1e-3);
}

__attribute__((noinline))
static void fiberSuspend() {
	FiberState* st = getTlsFiber();
	st->suspended = true;
	int r = xsim_fiber_save(&st->resume);
	if (r == 0) {
		assert(st->suspended);
		xsim_fiber_jump(getTopCtx());
	}
	assert(!st->suspended);
}

static void fiberWorkerSuspendTest() {
	FiberState* st = getTlsFiber();
	register uint64_t rbx_v __asm__("rbx") = 0x1111222233334444ULL + st->tid;
	register uint64_t r12_v __asm__("r12") = 0x5555666677778888ULL ^ st->tid;
	register uint64_t r13_v __asm__("r13") = 0x9999aaaabbbbccccULL + st->tid * 3;
	register uint64_t r14_v __asm__("r14") = 0xddddeeeeffff0001ULL ^ (st->tid * 7);
	register uint64_t r15_v __asm__("r15") = 0x0123456789abcdefULL + st->tid;
	asm volatile("" : "+r"(rbx_v), "+r"(r12_v), "+r"(r13_v), "+r"(r14_v), "+r"(r15_v));

	uint64_t localBuf[8];
	for (int i = 0; i < 8; ++i) localBuf[i] = 0xA000ULL + st->tid * 17 + i;
	checkSseAlignmentAndMath(st->checksum + st->tid);
	fiberSuspend();
	checkSseAlignmentAndMath(st->checksum + st->tid + 1);
	for (int i = 0; i < 8; ++i) assert(localBuf[i] == 0xA000ULL + st->tid * 17 + i);

	assert(rbx_v == 0x1111222233334444ULL + st->tid);
	assert(r12_v == (0x5555666677778888ULL ^ st->tid));
	assert(r13_v == 0x9999aaaabbbbccccULL + st->tid * 3);
	assert(r14_v == (0xddddeeeeffff0001ULL ^ (st->tid * 7)));
	assert(r15_v == 0x0123456789abcdefULL + st->tid);

	st->checksum += rbx_v ^ r12_v ^ r13_v ^ r14_v ^ r15_v;
	if (getTlsFiber()->inInterrupt) {
		getTlsFiber()->inInterrupt = false;
		xsim_fiber_jump(&getTlsFiber()->intrReturn);
	}
	xsim_fiber_jump(getTopCtx());
}

static void fiberSimpleWorker() {
	checkSseAlignmentAndMath(getTlsFiber()->checksum);
	getTlsFiber()->checksum += 1;
	xsim_fiber_jump(getTopCtx());
}

static void fiberContinuationEntry() {
	FiberState* st = getTlsFiber();
	checkSseAlignmentAndMath(st->checksum);
	st->checksum += 100;
	xsim_fiber_jump(getTopCtx());
}

static void fiberInterruptWrapper() {
	FiberState* st = getTlsFiber();
	st->inInterrupt = true;
	int r = xsim_fiber_save(&st->intrReturn);
	if (r == 0) {
		XsimFiberContext inner{};
		xsim_fiber_make(&inner, st->contStack, sizeof(st->contStack), fiberWorkerSuspendTest);
		xsim_fiber_jump(&inner);
	}
	assert(!st->inInterrupt);
	st->checksum += 7;
	xsim_fiber_jump(getTopCtx());
}

static void runOne(FiberState& st, void (*entry)(), bool resumeSuspended, bool contSwap) {
	getTlsFiber() = &st;
	st.returning = false;
	int r = xsim_fiber_save(getTopCtx());
	if (!st.returning) {
		st.returning = true;
		if (contSwap) {
			st.suspended = false;
			xsim_fiber_make(&st.resume, st.contStack, sizeof(st.contStack), fiberContinuationEntry);
			xsim_fiber_jump(&st.resume);
		} else if (resumeSuspended) {
			st.suspended = false;
			xsim_fiber_jump(&st.resume);
		} else {
			XsimFiberContext ctx{};
			xsim_fiber_make(&ctx, st.stack, sizeof(st.stack), entry);
			xsim_fiber_jump(&ctx);
		}
	} else {
		assert(r == 1);
	}
}

int main() {
	// 1) 10,000 simple worker switches
	{
		FiberState st{};
		for (int i = 0; i < 10000; ++i) runOne(st, fiberSimpleWorker, false, false);
		assert(st.checksum == 10000);
	}
	// 2) Suspend/resume preserving callee-saved GPRs, stack locals, SSE
	{
		FiberState st{};
		st.tid = 5;
		runOne(st, fiberWorkerSuspendTest, false, false);
		assert(st.suspended);
		runOne(st, nullptr, true, false);
		assert(!st.suspended);
		assert(st.checksum != 0);
	}
	// 3) Continuation stack swap
	{
		FiberState st{};
		runOne(st, nullptr, false, true);
		assert(st.checksum == 100);
	}
	// 4) Nested interrupt save/return + suspend/resume across cycles
	{
		FiberState st{};
		st.tid = 9;
		runOne(st, fiberInterruptWrapper, false, false);
		assert(st.suspended);
		runOne(st, nullptr, true, false);
		assert(!st.suspended);
		assert(st.checksum != 0);
	}
	// 5) 12 threads x ~8,400 switches (>100k switches total) + cross-thread fiber handoff check
	{
		FiberState cross{};
		cross.tid = 42;
		std::thread t1([&]() { runOne(cross, fiberWorkerSuspendTest, false, false); });
		t1.join();
		assert(cross.suspended);
		std::thread t2([&]() { runOne(cross, nullptr, true, false); });
		t2.join();
		assert(!cross.suspended);

		std::atomic<uint64_t> total{0};
		std::vector<std::thread> threads;
		for (int t = 0; t < 12; ++t) {
			threads.emplace_back([&, t]() {
				FiberState st{};
				st.tid = t + 1;
				for (int i = 0; i < 2800; ++i) {
					runOne(st, fiberSimpleWorker, false, false);
					runOne(st, fiberWorkerSuspendTest, false, false);
					runOne(st, nullptr, true, false);
				}
				total.fetch_add(st.checksum);
			});
		}
		for (auto& th : threads) th.join();
		assert(total.load() > 0);
	}
	return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            cpp_path = Path(tmp) / "fiber_stress.cpp"
            bin_path = Path(tmp) / "fiber_stress"
            cpp_path.write_text(cpp_src, encoding="utf-8")
            subprocess.run(
                ["clang++-18", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror", "-pthread", str(cpp_path), "-o", str(bin_path)],
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run([str(bin_path)], check=True, capture_output=True, text=True, timeout=30)

    def test_wave6_13_patch_structure_cli_and_clean_apply_to_wave6_12(self) -> None:
        w613_patch = builder.WAVE6_13_PATCH
        self.assertTrue(w613_patch.is_file(), f"Missing patch {w613_patch}")
        text = w613_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/message.hpp",
                "src/thread.cpp",
                "src/stack-pool.cpp",
                "src/message.cpp",
                "src/server.cpp",
            },
        )
        for expected in (
            "XsimFiberContext",
            "xsim_fiber_save",
            "xsim_fiber_jump",
            "xsim_fiber_make",
            "IDLE_THREAD_STACK_COUNT 1024",
            "_stacks.reserve(_idleStackCount)",
            "sharedLock",
            "trySendDirect",
            "hasQueuedFast",
            "kBatchSize = 64",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-13", "--force"])
        self.assertTrue(args.wave6_13)
        self.assertTrue(args.force)

        w612_src = builder.WAVE6_12_SOURCE
        if not w612_src.is_dir():
            self.skipTest(f"Wave 6.12 source directory absent: {w612_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_13"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w612_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w613_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w613_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_13_source(copy_dir)

    def test_wave6_14_patch_structure_cli_and_clean_apply_to_wave6_13(self) -> None:
        w614_patch = builder.WAVE6_14_PATCH
        self.assertTrue(w614_patch.is_file(), f"Missing patch {w614_patch}")
        text = w614_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "duct-tape/src/misc.c",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/sync-ipc-backend.c",
                "internal-include/darlingserver/thread.hpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/sandbox.cpp",
                "src/process.cpp",
                "internal-include/darlingserver/message.hpp",
                "src/message.cpp",
                "internal-include/darlingserver/workers.hpp",
                "src/kqchan.cpp",
            },
        )
        for expected in (
            "dtape_min_log_level",
            "RunningWaiterGuard",
            "_syncDtapeCurrentCache",
            "refreshCurrentDtapeCache",
            "if (_canWrite && _outbox.hasQueuedFast())",
            "descriptorCount",
            "memchr(buf,0,want)",
            "_threadsAvailable > 0",
            "_outbox.setMessageArrivalNotificationCallback([this]()",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-14", "--force"])
        self.assertTrue(args.wave6_14)
        self.assertTrue(args.force)

        cc_path = builder.DEFAULT_BASE / "darling/build/compile_commands.json"
        if cc_path.is_file():
            srv_rows, dt_rows, ls_rows = builder.collect_wave6_14_all_rows(cc_path)
            self.assertEqual(len(srv_rows), 17)
            self.assertEqual(len(dt_rows), 106)
            self.assertEqual(len(ls_rows), 1)

        w613_src = builder.WAVE6_13_SOURCE
        if not w613_src.is_dir():
            self.skipTest(f"Wave 6.13 source directory absent: {w613_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_14"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w613_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w614_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w614_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_14_source(copy_dir)

    def test_wave6_15_patch_structure_cli_and_clean_apply_to_wave6_14(self) -> None:
        w615_patch = builder.WAVE6_15_PATCH
        self.assertTrue(w615_patch.is_file(), f"Missing patch {w615_patch}")
        text = w615_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "src/call.cpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "src/message.cpp",
                "internal-include/darlingserver/logging.hpp",
                "src/logging.cpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/workers.hpp",
                "src/server.cpp",
                "src/thread.cpp",
            },
        )
        for expected in (
            "xsimTranslateFilesystemErrno",
            "_inlineControl[64]",
            "_controlInline",
            "drainTo(",
            "_cachedMinLevel",
            "_flushEnabled()",
            "pushMany(",
            "localBatch",
            "isInlineSafeCall",
            "inlineCallActive",
            "Attempt to suspend during inline call",
            "dtape_hook_current_thread_syscall_return returned during inline call",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-15", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_15)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_15_OUT_DIR, builder.WAVE6_15_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_15_SRC_DIR, builder.WAVE6_15_SOURCE)

        w614_src = builder.WAVE6_14_SOURCE
        if not w614_src.is_dir():
            self.skipTest(f"Wave 6.14 source directory absent: {w614_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_15"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w614_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w615_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w615_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_15_source(copy_dir)

    def test_wave6_16_patch_structure_cli_and_clean_apply_to_wave6_15(self) -> None:
        w616_patch = builder.WAVE6_16_PATCH
        self.assertTrue(w616_patch.is_file(), f"Missing patch {w616_patch}")
        text = w616_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"src/call.cpp", "src/thread.cpp"})
        for expected in (
            "if (!kprintfLog.isEnabled(Log::Type::Info))",
            "case Number::PsynchMutexdrop:",
            "case Number::PsynchCvsignal:",
            "case Number::PsynchCvbroad:",
            "case Number::Kprintf:",
            "case Number::ThreadGetSpecialReplyPort:",
            "case Number::CsopsStatus:",
            "case Number::MachPortRequestNotification:",
            "case Number::MachPortType:",
            "case Number::MachPortAllocate:",
            "case Number::MachPortInsertRight:",
            "case Number::MkTimerCreate:",
            "case Number::MkTimerArmLeeway:",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-16", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_16)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_16_OUT_DIR, builder.WAVE6_16_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_16_SRC_DIR, builder.WAVE6_16_SOURCE)

        w615_src = builder.WAVE6_15_SOURCE
        if not w615_src.is_dir():
            self.skipTest(f"Wave 6.15 source directory absent: {w615_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_16"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w615_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w616_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w616_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_16_source(copy_dir)

    def test_wave6_18_patch_structure_cli_and_clean_apply_to_wave6_16(self) -> None:
        w618_patch = builder.WAVE6_18_PATCH
        self.assertTrue(w618_patch.is_file(), f"Missing patch {w618_patch}")
        text = w618_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"src/proc-short-bsd.cpp"})
        for expected in (
            "read_proc_fd",
            "parse_stat_buf",
            "read_stat_fd",
            "openat(",
            "opendir(",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-18", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_18)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_18_OUT_DIR, builder.WAVE6_18_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_18_SRC_DIR, builder.WAVE6_18_SOURCE)

        w616_src = builder.WAVE6_16_SOURCE
        if not w616_src.is_dir():
            self.skipTest(f"Wave 6.16 source directory absent: {w616_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_18"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w616_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w618_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w618_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_18_source(copy_dir)

    def test_wave6_19_patch_structure_cli_and_clean_apply_to_wave6_18(self) -> None:
        w619_patch = builder.WAVE6_19_PATCH
        self.assertTrue(w619_patch.is_file(), f"Missing patch {w619_patch}")
        text = w619_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"duct-tape/src/sync-ipc-backend.c"})
        for expected in ("UPDATE_INHERITOR=9", "if(op==UPDATE_INHERITOR)", "bind_thread(loop,supplied);"):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-19", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_19)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_19_OUT_DIR, builder.WAVE6_19_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_19_SRC_DIR, builder.WAVE6_19_SOURCE)

        w618_src = builder.WAVE6_18_SOURCE
        if not w618_src.is_dir():
            self.skipTest(f"Wave 6.18 source directory absent: {w618_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_19"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w618_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w619_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w619_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_19_source(copy_dir)

    def test_wave6_24_patch_structure_cli_and_clean_apply_to_wave6_22(self) -> None:
        w624_patch = builder.WAVE6_24_PATCH
        self.assertTrue(w624_patch.is_file(), f"Missing patch {w624_patch}")
        text = w624_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"src/sandbox.cpp"})
        for expected in (
            "isAllowedUnconfinedOp",
            "file-read-metadata",
            "user-preference-read",
            "distributed-notification-post",
            "sysctl-read",
            "XSIM_SANDBOX_CHECK_FAIL",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-24", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_24)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_24_OUT_DIR, builder.WAVE6_24_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_24_SRC_DIR, builder.WAVE6_24_SOURCE)

        w622_src = builder.WAVE6_22_SOURCE
        if not w622_src.is_dir():
            self.skipTest(f"Wave 6.22 source directory absent: {w622_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_24"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "xsim/sandbox_tokens.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w622_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w624_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w624_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_24_source(copy_dir)

    def test_wave6_25_patch_structure_cli_and_clean_apply_to_wave6_24(self) -> None:
        w625_patch = builder.WAVE6_25_PATCH
        self.assertTrue(w625_patch.is_file(), f"Missing patch {w625_patch}")
        text = w625_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(modified, {"src/sandbox.cpp", "xsim/sandbox_token_path.hpp"})
        for expected in (
            '"file-write-mode"',
            '"network-outbound"',
            '"syscall-unix"',
            "header.filter==0x13",
            "header.filter==65",
            "header.filter==0xf0",
            "bool missingLeaf=false;",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-25", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_25)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_25_OUT_DIR, builder.WAVE6_25_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_25_SRC_DIR, builder.WAVE6_25_SOURCE)

        w624_src = builder.WAVE6_24_SOURCE
        if not w624_src.is_dir():
            self.skipTest(f"Wave 6.24 source directory absent: {w624_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_25"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "xsim/sandbox_tokens.hpp",
                "xsim/sandbox_token_path.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/src/misc.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w624_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w625_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w625_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_25_source(copy_dir)

    def test_wave6_26_patch_structure_cli_and_clean_apply_to_wave6_25(self) -> None:
        w626_patch = builder.WAVE6_26_PATCH
        self.assertTrue(w626_patch.is_file(), f"Missing patch {w626_patch}")
        text = w626_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "duct-tape/src/semaphore.c",
                "duct-tape/xnu/osfmk/kern/exception.c",
                "duct-tape/xnu/osfmk/kern/ipc_host.c",
                "duct-tape/xnu/osfmk/kern/ipc_tt.c",
                "duct-tape/xnu/osfmk/mach/exception_types.h",
                "internal-include/darlingserver/process.hpp",
                "src/call.cpp",
                "src/process.cpp",
                "src/sandbox.cpp",
                "xsim/sandbox_tokens.hpp",
            },
        )
        for expected in (
            "tbits!=0x10000ULL",
            "isTccServiceClass",
            "bool auditTargeted=(tbits==0x30000ULL);",
            "bool genericTcc=(tccClass && w.type==3);",
            '<<" control=0x"<<control<<std::dec',
            "if(!subjectProcess)code=-3;",
            "Process::verifyExtendedId(",
            "XSIM_DSERVER_CALLNUM_PROC_VERIFY_ID",
            "handleProcVerifyIdCall",
            "result != KERN_TERMINATED || !cancelled",
            "EXCEPTION_IDENTITY_PROTECTED",
            "xsim_mach_exception_raise_identity_protected",
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-26", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_26)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_26_OUT_DIR, builder.WAVE6_26_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_26_SRC_DIR, builder.WAVE6_26_SOURCE)
        self.assertIn(0x5853000B, builder.EXPECTED_WAVE6_26_RPC_CALLNUMS)

        w625_src = builder.WAVE6_25_SOURCE
        if not w625_src.is_dir():
            self.skipTest(f"Wave 6.25 source directory absent: {w625_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_26"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/process.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "xsim/sandbox_tokens.hpp",
                "xsim/sandbox_token_path.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/xnu/osfmk/kern/exception.c",
                "duct-tape/xnu/osfmk/kern/ipc_host.c",
                "duct-tape/xnu/osfmk/kern/ipc_tt.c",
                "duct-tape/xnu/osfmk/mach/exception_types.h",
                "duct-tape/src/misc.c",
                "duct-tape/src/semaphore.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w625_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w626_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w626_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_26_source(copy_dir)

    def test_wave6_27c_patch_structure_cli_and_clean_apply_to_wave6_26(self) -> None:
        w627c_patch = builder.WAVE6_27C_PATCH
        self.assertTrue(w627c_patch.is_file(), f"Missing patch {w627c_patch}")
        text = w627c_patch.read_text(encoding="utf-8")
        modified = {
            line.split(" b/", 1)[1]
            for line in text.splitlines()
            if line.startswith("+++ b/")
        }
        self.assertEqual(
            modified,
            {
                "src/sandbox.cpp",
                "xsim/main_image_join.hpp",
                "xsim/sandbox_tokens.hpp",
            },
        )
        for expected in (
            "512 * 1024 * 1024",
            "com.apple.webkit.extension.mach",
            "com.apple.webkit.extension.iokit",
            "bool iokitClass=isIokitClass(klass);",
            ": iokitClass ? (w.type==2)",
            '"dynamic-code-generation"',
            '"mach-register"',
            '"network-inbound"',
        ):
            self.assertIn(expected, text)

        args = builder.parse_args(["--wave6-27c", "--container", "xsim-clean-metal-step2", "--force"])
        self.assertTrue(args.wave6_27c)
        self.assertEqual(args.container, "xsim-clean-metal-step2")
        self.assertTrue(args.force)
        self.assertEqual(builder.DEFAULT_WAVE6_27C_OUT_DIR, builder.WAVE6_27C_OUT_ROOT)
        self.assertEqual(builder.DEFAULT_WAVE6_27C_SRC_DIR, builder.WAVE6_27C_SOURCE)

        w626_src = builder.WAVE6_26_SOURCE
        if not w626_src.is_dir():
            self.skipTest(f"Wave 6.26 source directory absent: {w626_src}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-wave6_27c"
            for rel in (
                "src/sandbox.cpp",
                "src/process.cpp",
                "src/logging.cpp",
                "src/message.cpp",
                "src/stack-pool.cpp",
                "src/sync-ipc-linux.cpp",
                "src/call.cpp",
                "src/thread.cpp",
                "src/server.cpp",
                "src/kqchan.cpp",
                "src/proc-short-bsd.cpp",
                "internal-include/darlingserver/logging.hpp",
                "internal-include/darlingserver/process.hpp",
                "internal-include/darlingserver/saved_reply_ring.hpp",
                "internal-include/darlingserver/server.hpp",
                "internal-include/darlingserver/message.hpp",
                "internal-include/darlingserver/thread.hpp",
                "internal-include/darlingserver/registry.hpp",
                "internal-include/darlingserver/workers.hpp",
                "xsim/signature_catalog.hpp",
                "xsim/sandbox_tokens.hpp",
                "xsim/sandbox_token_path.hpp",
                "xsim/main_image_join.hpp",
                "duct-tape/internal-include/darlingserver/duct-tape/kqchan.h",
                "duct-tape/xnu/osfmk/kern/waitq.c",
                "duct-tape/xnu/osfmk/kern/exception.c",
                "duct-tape/xnu/osfmk/kern/ipc_host.c",
                "duct-tape/xnu/osfmk/kern/ipc_tt.c",
                "duct-tape/xnu/osfmk/mach/exception_types.h",
                "duct-tape/src/misc.c",
                "duct-tape/src/semaphore.c",
                "duct-tape/src/thread.c",
                "duct-tape/src/psynch.c",
                "duct-tape/src/locks.c",
                "duct-tape/src/kqchan.c",
                "duct-tape/src/sync-ipc-backend.c",
            ):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(w626_src / rel, dst)

            subprocess.run(["git", "init", "-q"], cwd=copy_dir, check=True)
            subprocess.run(["git", "add", "-A"], cwd=copy_dir, check=True)
            subprocess.run(
                ["git", "apply", "--check", str(w627c_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            subprocess.run(
                ["git", "apply", str(w627c_patch)],
                cwd=copy_dir,
                check=True,
                capture_output=True,
                text=True,
            )
            builder._verify_wave6_27c_source(copy_dir)


if __name__ == "__main__":
    unittest.main()
