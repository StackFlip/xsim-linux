"""Offline unit tests for tools/build_dyld_sim_cache.py."""

import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest import mock

from tools import build_dyld_sim_cache as cache_tool


class BuildDyldSimCacheTests(unittest.TestCase):
    def test_build_update_cache_argv_and_uncompressed_btrfs(self) -> None:
        cache_dir = Path("/mnt/DATA/xsim-linux-cache/test-cache")
        argv = cache_tool.build_update_cache_argv(cache_dir, force=False)
        self.assertIn("-cache_dir", argv)
        self.assertIn("/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/test-cache", argv)
        self.assertIn("DYLD_INSERT_LIBRARIES=/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/dyld-cache-tools/redirect_host_libs.dylib", argv)
        self.assertNotIn("-force", argv)

        argv_force = cache_tool.build_update_cache_argv(cache_dir, force=True)
        self.assertIn("-force", argv_force)

        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "cache"
            calls = []

            def fake_run(cmd, **_kw):
                calls.append(cmd)
                if cmd[:3] == ["btrfs", "property", "get"]:
                    return subprocess.CompletedProcess(cmd, 0, stdout="compression=none\n", stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with mock.patch("tools.build_dyld_sim_cache.subprocess.run", side_effect=fake_run):
                prop = cache_tool.ensure_uncompressed_cache_dir(target)
            self.assertEqual(prop, "compression=none")
            self.assertEqual(calls[0], ["btrfs", "property", "set", str(target), "compression", "none"])

    def test_parsers_fincore_stat_io_and_maps_overlap(self) -> None:
        fincore_txt = (
            "RES SIZE PAGES FILE\n"
            "909819904 909819904 222124 /mnt/DATA/cache/dyld_sim_shared_cache_x86_64\n"
            "0 766492672 0 /mnt/DATA/cache/dyld_sim_shared_cache_x86_64.01\n"
        )
        rows = cache_tool.parse_fincore_output(fincore_txt)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["residency_ratio"], 1.0)
        self.assertEqual(rows[1]["residency_ratio"], 0.0)

        stat_line = (
            "42 (probe_sim) S 1 42 42 0 -1 4194304 "
            "1200 0 14 0 35 12 0 0 20 0 1 0 999 0 0"
        )
        parsed = cache_tool.parse_proc_stat_sample(stat_line)
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed["minflt"], 1200)
        self.assertEqual(parsed["majflt"], 14)
        self.assertEqual(parsed["utime_ticks"], 35)
        self.assertEqual(parsed["stime_ticks"], 12)

        io_parsed = cache_tool.parse_proc_io("rchar: 1234\nread_bytes: 4096\nsyscr: 10\n")
        self.assertEqual(io_parsed["read_bytes"], 4096)

        maps_ok = (
            "7ff800000000-7ff8266ec000 r-xp 00000000 08:01 12 /cache\n"
            "7ffffffdd000-7ffffffff000 rw-p 00000000 00:00 0 [stack]\n"
            "7fffffdfd000-7fffffdff000 r-xp 00000000 00:00 0 [vdso]\n"
        )
        self.assertFalse(cache_tool.check_maps_shared_cache_overlap(maps_ok)["has_overlap"])

        maps_bad = (
            "7ffc12340000-7ffc12362000 rw-p 00000000 00:00 0 [stack]\n"
            "7fffffdfd000-7fffffdff000 r-xp 00000000 00:00 0 [vdso]\n"
        )
        ov = cache_tool.check_maps_shared_cache_overlap(maps_bad)
        self.assertTrue(ov["has_overlap"])
        self.assertEqual(ov["overlaps"][0]["path"], "[stack]")

    def test_parse_args_and_build_schema_mocked(self) -> None:
        b_args = cache_tool.parse_args(["build", "--force", "--evidence", "/tmp/b.json"])
        self.assertEqual(b_args.subcmd, "build")
        self.assertTrue(b_args.force)

        p_args = cache_tool.parse_args(["probe", "--binary", "/bin/df", "--binary-arg", "/"])
        self.assertEqual(p_args.subcmd, "probe")
        self.assertEqual(p_args.binary, "/bin/df")
        self.assertEqual(p_args.binary_arg, ["/"])

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools_dir = root / "tools"
            cache_dir = root / "cache"
            work_dir = root / "work"
            ev_path = root / "evidence.json"
            for rel in cache_tool.EXPECTED_TOOL_FILES:
                p = tools_dir / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"tool")

            def fake_owned(_ctr, _pfx, owned_dir, _name, _argv, **_kw):
                owned_dir.mkdir(parents=True, exist_ok=True)
                cache_dir.mkdir(parents=True, exist_ok=True)
                (owned_dir / "generate.stderr").write_text("ok\n")
                for fname in cache_tool.EXPECTED_CACHE_FILES:
                    (cache_dir / fname).write_bytes(b"cache")
                return {"result": {"exit_code": 0}, "shutdown": {"exit_code": 0}, "echild": True}

            with (
                mock.patch("tools.build_dyld_sim_cache.disk_floor.summary", return_value=(True, "ok")),
                mock.patch("tools.build_dyld_sim_cache.ensure_uncompressed_cache_dir", return_value="compression=none"),
                mock.patch("tools.build_dyld_sim_cache._run_owned_in_container", side_effect=fake_owned),
                mock.patch("sys.stdout", io.StringIO()),
            ):
                res = cache_tool.build_cache(
                    cache_dir=cache_dir,
                    tools_dir=tools_dir,
                    work_dir=work_dir,
                    evidence_path=ev_path,
                )
            self.assertEqual(res["compression_property"], "compression=none")
            self.assertEqual(len(res["cache_files"]), len(cache_tool.EXPECTED_CACHE_FILES))
            self.assertTrue(ev_path.is_file())
            self.assertEqual(json.loads(ev_path.read_text())["exit_code"], 0)

    def test_resolve_host_provider_install_plan_both_schemas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            bundle_dir = root / "bundle"
            bundle_dir.mkdir()
            dserver_bytes = b"dserver-bin"
            mldr_bytes = b"mldr-bin"
            sim_bytes = b"sim-only"
            (bundle_dir / "darlingserver").write_bytes(dserver_bytes)
            (bundle_dir / "mldr").write_bytes(mldr_bytes)
            (bundle_dir / "libsystem_sim_kernel.dylib").write_bytes(sim_bytes)
            dserver_sha = hashlib.sha256(dserver_bytes).hexdigest()
            mldr_sha = hashlib.sha256(mldr_bytes).hexdigest()
            sim_sha = hashlib.sha256(sim_bytes).hexdigest()

            bundle_snap = bundle_dir / "snapshot.json"
            bundle_snap.write_text(
                json.dumps(
                    {
                        "files": {
                            "darlingserver": dserver_sha,
                            "mldr": mldr_sha,
                            "libsystem_sim_kernel.dylib": sim_sha,
                        }
                    }
                )
            )
            plan = cache_tool.resolve_host_provider_install_plan(bundle_snap)
            by_name = {item["name"]: item for item in plan}
            self.assertEqual(set(by_name.keys()), {"darlingserver", "mldr"})
            self.assertEqual(by_name["darlingserver"]["dst"], "/usr/bin/darlingserver")
            self.assertEqual(by_name["darlingserver"]["mode"], "555")
            self.assertEqual(by_name["mldr"]["dst"], "/usr/libexec/darling/usr/libexec/darling/mldr")

            accepted_snap = root / "accepted.json"
            accepted_snap.write_text(
                json.dumps(
                    {
                        "files": {
                            "darlingserver": {"snapshot": str(bundle_dir / "darlingserver"), "sha256": dserver_sha},
                            "host-launchd-provenance.json": {"snapshot": str(bundle_snap), "sha256": "unused"},
                            "libxsim_kernel_sim.dylib": {"snapshot": str(bundle_dir / "libsystem_sim_kernel.dylib"), "sha256": sim_sha},
                        }
                    }
                )
            )
            acc_plan = cache_tool.resolve_host_provider_install_plan(accepted_snap)
            self.assertEqual([item["name"] for item in acc_plan], ["darlingserver"])

            (bundle_dir / "mldr").write_bytes(b"corrupted")
            with self.assertRaises(ValueError):
                cache_tool.resolve_host_provider_install_plan(bundle_snap)

    def test_validate_prefix_path_length(self) -> None:
        cache_tool._validate_prefix_path_length(Path("/mnt/DATA/xsim-linux-cache/p2c-vimage/probe-prefix"))
        with self.assertRaises(ValueError):
            cache_tool._validate_prefix_path_length(Path("/" + "a" * 71))


if __name__ == "__main__":
    unittest.main()
