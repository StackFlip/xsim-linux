"""Offline tests for Step 6 Wave 3 darlingserver patch, in-process verification, and builder."""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools import build_dserver_perf_phase1 as p1
from tools import build_step6_wave3_dserver as builder

REPO_ROOT = Path(__file__).resolve().parent.parent
PATCH_PATH = REPO_ROOT / "native/patches/darlingserver-step6-wave3.patch"
STEP6D_PERF_P1_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6d-perf-p1")
WAVE3_SRC = Path("/mnt/DATA/xsim-linux-cache/rb1/server-step6-wave3")
CATALOG_PATH = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog/server.tsv")
VERDICT_HEADER = Path("/mnt/DATA/xsim-linux-cache/rb1/darling/src/startup/mldr/xsim-main-verdict.hpp")
WAVE3_OUT_ROOT = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave3")
LEGACY_PUBLISH_IMAGE = "e4dc8a607cc4f214216a22b858a059922747b322002037dda706df3d1eb9c876"


INPROC_MATCH_TEST_CPP = r"""
#include "signature_catalog.hpp"
#include "springboard_load_validity.hpp"
#ifdef XSIM_MAIN_VERDICT_HEADER
#include XSIM_MAIN_VERDICT_HEADER
#else
namespace Xsim { inline const ApprovedMainVerdict approvedLsdLoadMain{"c80519c237800dbb3e5c06a19f2c8dcd354cff96799ff1166ebf149d95eb66a1","8ff00c4781ee301b5cdc2ee604241815cdeb9f2ea960e6f7171e783a1e652b79","dae32321afdfb845c17c8aac55b571f07cc4deb0e6138e28503d60edb8de08f3","7d7e4c4950af227d2d9e5b7e43e7d16d6b94adde480cf2d423469f3a4e0995c0","16effeae79cd5e2e40cc2e40a87c7a7ebdbd66696037275459e188a8232dcaec",117504,16384,35456}; }
#endif
#include <cassert>

static bool catalogMatchesApproved(
        const Xsim::CatalogRecord* rec,
        const Xsim::ApprovedMainVerdict& approved,
        uint64_t expectedCodeLimit,
        const char* expectedIdentifier,
        const unsigned char (&expectedCdhash)[20]) {
    if (!rec || rec->codeLimit != expectedCodeLimit) return false;
    if (rec->image != approved.imageHash || rec->slice != approved.sliceHash) return false;
    if (rec->fileSize != approved.fileSize || rec->offset != approved.offset || rec->size != approved.size) return false;
    if (rec->identifier != expectedIdentifier || !rec->team.empty()) return false;
    static const char hex[] = "0123456789abcdef";
    if (rec->cdhash.size() != 40) return false;
    for (size_t i = 0; i < 20; ++i) {
        if (rec->cdhash[2 * i] != hex[expectedCdhash[i] >> 4] ||
            rec->cdhash[2 * i + 1] != hex[expectedCdhash[i] & 15]) {
            return false;
        }
    }
    return true;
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

    const auto* sb = findByIdentifier(cat, "com.apple.springboard");
    const auto* inst = findByIdentifier(cat, "com.apple.installd");
    const auto* lsd = findByIdentifier(cat, "com.apple.lsd");
    assert(sb && inst && lsd);

    assert(catalogMatchesApproved(sb, Xsim::approvedSpringBoardLoadMain, 90368,
        Xsim::springboardIdentifier, Xsim::springboardCdhash));
    assert(catalogMatchesApproved(inst, Xsim::approvedInstalldLoadMain, 692480,
        Xsim::installdIdentifier, Xsim::installdCdhash));
    assert(catalogMatchesApproved(lsd, Xsim::approvedLsdLoadMain, 16640,
        Xsim::lsdIdentifier, Xsim::lsdCdhash));

    assert(!catalogMatchesApproved(sb, Xsim::approvedLsdLoadMain, 16640,
        Xsim::lsdIdentifier, Xsim::lsdCdhash));
    auto badLimit = *sb;
    badLimit.codeLimit += 1;
    assert(!catalogMatchesApproved(&badLimit, Xsim::approvedSpringBoardLoadMain, 90368,
        Xsim::springboardIdentifier, Xsim::springboardCdhash));
    auto badCdhash = *inst;
    badCdhash.cdhash[0] = (badCdhash.cdhash[0] == '0') ? '1' : '0';
    assert(!catalogMatchesApproved(&badCdhash, Xsim::approvedInstalldLoadMain, 692480,
        Xsim::installdIdentifier, Xsim::installdCdhash));
    auto badTeam = *lsd;
    badTeam.team = "APPLE";
    assert(!catalogMatchesApproved(&badTeam, Xsim::approvedLsdLoadMain, 16640,
        Xsim::lsdIdentifier, Xsim::lsdCdhash));
    assert(!catalogMatchesApproved(nullptr, Xsim::approvedSpringBoardLoadMain, 90368,
        Xsim::springboardIdentifier, Xsim::springboardCdhash));
    return 0;
}
"""


class Step6Wave3DserverTests(unittest.TestCase):
    def test_wave3_patch_applies_cleanly_to_step6d_perf_phase1_copy(self) -> None:
        self.assertTrue(PATCH_PATH.is_file(), f"Missing patch {PATCH_PATH}")
        text = PATCH_PATH.read_text(encoding="utf-8")
        for expected in (
            "XSIM_CATALOG_PUBLISH_ALL",
            "catalogMatchesApproved",
            "_signedSpringBoardMain.commit({{actualHeader, actualHeader + 90368}})",
            "_signedInstalldMain.commit({{actualHeader, actualHeader + 692480}})",
            "_signedLsdMain.commit({{actualHeader, actualHeader + 16640}})",
            "source=catalog-inproc",
            "caller->_resolveExecLocked()",
            "target->_resolveExecLocked()",
        ):
            self.assertIn(expected, text)

        if not STEP6D_PERF_P1_SRC.is_dir():
            self.skipTest(f"Source directory absent: {STEP6D_PERF_P1_SRC}")

        with tempfile.TemporaryDirectory() as tmp:
            copy_dir = Path(tmp) / "server-copy"
            for rel in ("src/logging.cpp", "src/process.cpp", "xsim/signature_catalog.hpp"):
                dst = copy_dir / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(STEP6D_PERF_P1_SRC / rel, dst)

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
            if WAVE3_SRC.is_dir():
                self.assertEqual(
                    (copy_dir / "xsim/signature_catalog.hpp").read_bytes(),
                    (WAVE3_SRC / "xsim/signature_catalog.hpp").read_bytes(),
                )
            else:
                catalog_hpp = (copy_dir / "xsim/signature_catalog.hpp").read_text(encoding="utf-8")
                self.assertIn("XSIM_CATALOG_V1", catalog_hpp)
                self.assertIn("class SignatureCatalog", catalog_hpp)
                self.assertIn("class CatalogBinding", catalog_hpp)

    def test_wave3_source_header_retains_v1_api_compatibility(self) -> None:
        native_hpp = (REPO_ROOT / "native/signature_catalog.hpp").read_text(encoding="utf-8")
        for sym in ("XSIM_CATALOG_V1", "class SignatureCatalog", "class CatalogBinding", "struct CatalogRecord"):
            self.assertIn(sym, native_hpp)
        if not WAVE3_SRC.is_dir():
            self.skipTest(f"Wave 3 source directory absent: {WAVE3_SRC}")
        wave3_hpp = (WAVE3_SRC / "xsim/signature_catalog.hpp").read_text(encoding="utf-8")
        self.assertIn("XSIM_CATALOG_V1", wave3_hpp)

    def test_inproc_catalog_matches_approved_against_real_catalog(self) -> None:
        if not CATALOG_PATH.is_file():
            self.skipTest(f"Catalog absent: {CATALOG_PATH}")
        cxx = shutil.which("clang++-18") or shutil.which("c++") or shutil.which("g++")
        self.assertIsNotNone(cxx, "C++ compiler required")
        catalog_sha = p1.sha256_file(CATALOG_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "inproc_match.cpp"
            exe = root / "inproc_match"
            src.write_text(INPROC_MATCH_TEST_CPP, encoding="utf-8")
            compile_cmd = [
                cxx,
                "-std=c++17",
                "-O2",
                "-Wall",
                "-Wextra",
                "-Werror",
                "-I",
                str(REPO_ROOT / "native"),
                f'-DXSIM_CATALOG_PATH="{CATALOG_PATH}"',
                f'-DXSIM_CATALOG_SHA="{catalog_sha}"',
                "-DXSIM_CATALOG_PUBLISH_ALL=1",
            ]
            if VERDICT_HEADER.is_file():
                compile_cmd.append(f'-DXSIM_MAIN_VERDICT_HEADER="{VERDICT_HEADER}"')
            compile_cmd.extend([str(src), "-o", str(exe)])
            res = subprocess.run(compile_cmd, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr)
            run_res = subprocess.run([str(exe)], timeout=20, capture_output=True, text=True)
            self.assertEqual(run_res.returncode, 0, run_res.stderr)

    def test_build_wave3_compile_args_uses_o2_publish_all_and_no_single_image(self) -> None:
        catalog = Path("/mnt/DATA/xsim-linux-cache/v1s/catalog/server.tsv")
        sha = "a" * 64
        cpp_row = {
            "command": "/usr/bin/clang++ -O0 -std=c++17 -o x.o -c process.cpp",
            "output": "src/external/darlingserver/CMakeFiles/darlingserver.dir/src/process.cpp.o",
        }
        rel_cpp, args_cpp = builder.build_wave3_compile_args(cpp_row, catalog=catalog, catalog_sha=sha)
        self.assertEqual(rel_cpp, "CMakeFiles/darlingserver.dir/src/process.cpp.o")
        self.assertIn("-O2", args_cpp)
        self.assertNotIn("-O0", args_cpp)
        self.assertIn(f'-DXSIM_CATALOG_PATH="{catalog}"', args_cpp)
        self.assertIn(f'-DXSIM_CATALOG_SHA="{sha}"', args_cpp)
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", args_cpp)
        self.assertIn("-DXSIM_TOKEN_PUBLISH=1", args_cpp)
        self.assertFalse(any("XSIM_CATALOG_PUBLISH_IMAGE" in item for item in args_cpp))

        dt_row = {
            "command": "/usr/bin/clang -c locks.c -o locks.c.o",
            "output": "src/external/darlingserver/duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/locks.c.o",
        }
        rel_dt, args_dt = builder.build_wave3_compile_args(dt_row, catalog=catalog, catalog_sha=sha)
        self.assertEqual(rel_dt, "duct-tape/CMakeFiles/darlingserver_duct_tape.dir/src/locks.c.o")
        self.assertIn("-O2", args_dt)
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", args_dt)
        self.assertNotIn("-DXSIM_TOKEN_PUBLISH=1", args_dt)
        self.assertFalse(any("XSIM_CATALOG_PUBLISH_IMAGE" in item for item in args_dt))

    def test_built_wave3_dserver_binary_and_receipt_if_present(self) -> None:
        bin_path = WAVE3_OUT_ROOT / "darlingserver"
        receipt_path = WAVE3_OUT_ROOT / "dserver-build-receipt.json"
        if not bin_path.is_file() or not receipt_path.is_file():
            self.skipTest(f"Wave 3 darlingserver artifact absent under {WAVE3_OUT_ROOT}")

        receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
        self.assertEqual(receipt["darlingserver"], str(bin_path))
        self.assertEqual(receipt["darlingserver_sha256"], p1.sha256_file(bin_path))
        self.assertEqual(receipt["catalog"], str(CATALOG_PATH))
        self.assertEqual(receipt["catalog_sha256"], p1.sha256_file(CATALOG_PATH))
        self.assertEqual(receipt["patch_sha256"], p1.sha256_file(PATCH_PATH))
        self.assertEqual(receipt["opt_level"], "-O2")
        self.assertTrue(receipt["publish_all"])
        self.assertTrue(receipt["token_publish"])
        self.assertIsNone(receipt["publish_image"])
        self.assertEqual(receipt["compile_units"], 46)
        flags_joined = " ".join(receipt["compile_flags"])
        self.assertIn("-O2", receipt["compile_flags"])
        self.assertIn("-DXSIM_CATALOG_PUBLISH_ALL=1", receipt["compile_flags"])
        self.assertIn("-DXSIM_TOKEN_PUBLISH=1", receipt["compile_flags"])
        self.assertNotIn("XSIM_CATALOG_PUBLISH_IMAGE", flags_joined)

        blob = bin_path.read_bytes()
        self.assertIn(b"XSIM_CATALOG_REPLY", blob)
        self.assertIn(b"XSIM_SPRINGBOARD_LOAD_VALID", blob)
        self.assertIn(b"XSIM_INSTALLD_LOAD_VALID", blob)
        self.assertIn(b"XSIM_LSD_LOAD_VALID", blob)
        self.assertIn(b"source=catalog-inproc", blob)
        self.assertIn(str(CATALOG_PATH).encode("utf-8"), blob)
        self.assertIn(receipt["catalog_sha256"].encode("utf-8"), blob)
        self.assertNotIn(b"/bin/python3", blob)
        self.assertNotIn(b"validate_springboard_signing.py", blob)
        self.assertNotIn(b"validate_apple_software_signing_v2.py", blob)
        self.assertNotIn(LEGACY_PUBLISH_IMAGE.encode("utf-8"), blob)

    def test_wave3_patch_preserves_production_apple_platform_status_on_op0(self) -> None:
        text = PATCH_PATH.read_text(encoding="utf-8")
        guard = "if (target->_productionAppleMain &&"
        proof = "Xsim::productionApplePlatformStatus(Xsim::approvedStartupPlatformProof, true, platformFlags)"
        self.assertEqual(text.count("flags = 0x20000001U;"), 2)
        self.assertGreaterEqual(text.count(guard), 2)
        self.assertGreaterEqual(text.count(proof), 2)
        self.assertEqual(text.count("flags |= platformFlags;"), 2)

    def test_wave3_patch_logs_fatal_crashes_to_dserver_log(self) -> None:
        text = PATCH_PATH.read_text(encoding="utf-8")
        self.assertIn("src/logging.cpp", text)
        self.assertIn("XSIM_DSERVER_FATAL", text)
        self.assertIn("XSIM_DSERVER_TERMINATE", text)
        self.assertIn("dup2(fd, STDERR_FILENO)", text)


if __name__ == "__main__":
    unittest.main()
