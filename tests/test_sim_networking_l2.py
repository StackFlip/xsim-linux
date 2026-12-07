"""Offline unit tests for Layer 2 Simulator networking (Wave 6.27b)."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import plistlib
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import build_sim_networking_l2 as l2_build
from tools import probe_sim_networking_l2 as l2_probe
from tools import run_metal_boot_trace as trace
from xsim.macho import MachO


def _macho_platforms(image: MachO) -> list[int]:
    platforms = []
    for kind, at, size in image.commands:
        if kind == 0x32 and size >= 24:  # LC_BUILD_VERSION
            platform = struct.unpack_from("<I", image.data, at + 8)[0]
            platforms.append(platform)
    return platforms


class SimNetworkingL2Tests(unittest.TestCase):
    def test_build_and_verify_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_root = Path(td) / "l2-snapshot"
            orig_run = l2_build.subprocess.run

            def _filtered_run(cmd, *args, **kwargs):
                if isinstance(cmd, list) and any("disk_floor.py" in str(c) for c in cmd):
                    return subprocess.CompletedProcess(cmd, 0)
                return orig_run(cmd, *args, **kwargs)

            with mock.patch.object(l2_build.subprocess, "run", side_effect=_filtered_run):
                built = l2_build.build_networking_l2_snapshot(out_root=out_root)

            snap_json = out_root / "snapshot.json"
            self.assertTrue(snap_json.is_file())
            self.assertEqual(stat.S_IMODE(snap_json.stat().st_mode), 0o444)

            bridge_bin = out_root / "xsim_mdns_bridge"
            configd_bin = out_root / "xsim_configd_host"
            self.assertTrue(bridge_bin.read_bytes().startswith(b"\x7fELF"))
            self.assertEqual(stat.S_IMODE(bridge_bin.stat().st_mode), 0o555)
            self.assertEqual(stat.S_IMODE(configd_bin.stat().st_mode), 0o555)

            macho = MachO(configd_bin.read_bytes())
            self.assertEqual(_macho_platforms(macho), [7])

            verified = l2_build.verify_networking_l2_snapshot(out_root)
            self.assertEqual(verified["artifacts"], built["artifacts"])

            # Verify tamper rejection cleanly detects binary modification.
            configd_bin.chmod(0o644)
            configd_bin.write_bytes(b"tampered")
            with self.assertRaises(ValueError):
                l2_build.verify_networking_l2_snapshot(out_root)
            out_root.chmod(0o755)

    def test_probe_build_and_output_parser(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            build_dir = Path(td) / "probe-build"
            built = l2_probe.build_probe(build_dir)
            exe = Path(built["executable"])
            self.assertTrue(exe.is_file())
            macho = MachO(exe.read_bytes())
            self.assertEqual(_macho_platforms(macho), [7])

        good_stdout = "\n".join(
            [
                "CHECK getaddrinfo PASS host=apple.com ip=17.253.144.10 count=1",
                "CHECK dnssd_shared PASS v4=1 v6=0 ip=17.248.199.10 done=1",
                "CHECK sc_dynamic_store PASS primary_if=eth0 proxies=1",
                "CHECK nwi_dns_config PASS resolvers=1 ns0=1 nwi_if=eth0",
                "HTTPS[0] wrc=0 done=1 status=200 bytes=327 err=0 desc=-",
                "HTTPS[1] wrc=0 done=1 status=200 bytes=1024 err=0 desc=-",
                "CHECK https_nsurlsession PASS captive_status=200 captive_bytes=327 config_status=200 config_bytes=1024",
                "SUMMARY failures=0",
            ]
        )
        parsed_ok = l2_probe.parse_probe_output(good_stdout)
        self.assertTrue(parsed_ok["all_required_passed"])
        self.assertEqual(parsed_ok["passed_count"], 5)
        self.assertEqual(parsed_ok["failed_checks"], [])
        self.assertEqual(parsed_ok["missing_required_checks"], [])

        missing_stdout = "\n".join(good_stdout.splitlines()[:4])
        parsed_missing = l2_probe.parse_probe_output(missing_stdout)
        self.assertFalse(parsed_missing["all_required_passed"])
        self.assertEqual(parsed_missing["missing_required_checks"], ["https_nsurlsession"])

        fail_stdout = good_stdout.replace(
            "CHECK https_nsurlsession PASS captive_status=200 captive_bytes=327 config_status=200 config_bytes=1024",
            "CHECK https_nsurlsession FAIL captive_status=0 config_status=0",
        ).replace("SUMMARY failures=0", "SUMMARY failures=1")
        parsed_fail = l2_probe.parse_probe_output(fail_stdout)
        self.assertFalse(parsed_fail["all_required_passed"])
        self.assertEqual(parsed_fail["failed_checks"], ["https_nsurlsession"])

    def test_stage_and_unstage_configd_host_and_writable_dirs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            snap_dir = root / "snap"
            snap_dir.mkdir()
            (snap_dir / "xsim_mdns_bridge").write_bytes(b"mdns")
            (snap_dir / "xsim_configd_host").write_bytes(b"cfgd")
            snap_payload = {
                "artifacts": {
                    "xsim_mdns_bridge": hashlib.sha256(b"mdns").hexdigest(),
                    "xsim_configd_host": hashlib.sha256(b"cfgd").hexdigest(),
                }
            }
            (snap_dir / "snapshot.json").write_text(json.dumps(snap_payload), encoding="utf-8")

            tree = root / "boot-tree"
            cfg_dir = tree / "configuration"
            ui_cfg_dir = tree / "ui-configuration"
            runtime_root = root / "RuntimeRoot"
            daemon_dir = runtime_root / "System/Library/LaunchDaemons"
            daemon_dir.mkdir(parents=True)
            for lbl in trace.NETWORKING_L2_ORIGINAL_JOBS:
                (daemon_dir / f"{lbl}.plist").write_bytes(
                    plistlib.dumps({"Label": lbl}, sort_keys=False)
                )

            for cdir in (cfg_dir, ui_cfg_dir):
                (cdir / "jobs").mkdir(parents=True)
                bp_bytes = plistlib.dumps(
                    {
                        "Bootstrap": {
                            "Self": {"XSIM_RUNTIME_HOST_INIT": "0"},
                            "Child": {
                                "DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/tmp/Xsim.dylib",
                                "XSIM_RUNTIME_HOST_INIT": "0" if cdir == cfg_dir else "1",
                            },
                        }
                    },
                    sort_keys=False,
                )
                (cdir / "launchd_bootstrap.plist").write_bytes(bp_bytes)
                (cdir / "environment.json").write_text(
                    json.dumps({"DYLD_INSERT_LIBRARIES": "/Volumes/SystemRoot/tmp/Xsim.dylib"}),
                    encoding="utf-8",
                )
                manifest = {
                    "runtime_root": str(runtime_root),
                    "receiving_selection": {"labels": []},
                    "generated_files": {
                        "launchd_bootstrap.plist": hashlib.sha256(bp_bytes).hexdigest(),
                    },
                }
                (cdir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            staged_orig = trace.stage_original_jobs_in_tree(
                tree,
                trace.NETWORKING_L2_ORIGINAL_JOBS,
                runtime_root_override=runtime_root,
            )
            self.assertEqual(staged_orig["staged_labels"], list(trace.NETWORKING_L2_ORIGINAL_JOBS))

            staged = trace.stage_configd_host_adapter_in_tree(
                tree,
                snap_dir,
                runtime_root_override=runtime_root,
            )
            plist_path = cfg_dir / f"jobs/{trace.CONFIGD_HOST_ADAPTER_LABEL}.plist"
            self.assertTrue(plist_path.is_file() and not plist_path.is_symlink())
            plist_data = plistlib.loads(plist_path.read_bytes())
            self.assertEqual(plist_data["Label"], trace.CONFIGD_HOST_ADAPTER_LABEL)
            self.assertIs(plist_data["RootedSimulatorPath"], True)
            self.assertEqual(
                plist_data["MachServices"],
                {"com.apple.SystemConfiguration.configd": True},
            )
            self.assertTrue(plist_data["ProgramArguments"][0].endswith("/xsim_configd_host"))
            manifest_after = json.loads((cfg_dir / "manifest.json").read_text(encoding="utf-8"))
            self.assertIn(
                f"jobs/{trace.CONFIGD_HOST_ADAPTER_LABEL}.plist",
                manifest_after["generated_files"],
            )
            self.assertEqual(
                manifest_after["generated_files"][f"jobs/{trace.CONFIGD_HOST_ADAPTER_LABEL}.plist"],
                staged["plist_sha256"],
            )
            self.assertEqual(
                manifest_after["xsim_adapter_labels"],
                [trace.CONFIGD_HOST_ADAPTER_LABEL],
            )

            # Activity and diag helpers must skip the standalone adapter plist.
            trace._apply_activity_env_to_config_dir(
                cfg_dir, manifest_after, quiet_os_log=False, os_activity_debug=True
            )
            trace._inject_diag_stderr_into_config_dir(
                cfg_dir, "/Volumes/SystemRoot/tmp/XsimDiag.dylib", "/Volumes/SystemRoot/tmp/diag", "Maps"
            )
            self.assertNotIn("EnvironmentVariables", plistlib.loads(plist_path.read_bytes()))

            # Validate composition validator script accepts original symlinks + adapter_labels.
            val_payload = {
                "root": str(tree),
                "service_labels": [
                    *trace.NETWORKING_L2_ORIGINAL_JOBS,
                    trace.CONFIGD_HOST_ADAPTER_LABEL,
                ],
                "ui_labels": [],
                "original_labels": list(trace.NETWORKING_L2_ORIGINAL_JOBS),
                "adapter_labels": [trace.CONFIGD_HOST_ADAPTER_LABEL],
                "runtime_job_dirs": ["System/Library/LaunchDaemons"],
                "quiet_os_log": False,
            }
            subprocess.run(
                [sys.executable, "-B", "-c", trace._CONTAINER_VALIDATE_COMPOSITION_SCRIPT, json.dumps(val_payload)],
                check=True,
            )

            # Reconciling with enable_networking_l2=False unstages adapter and optional L2 jobs.
            rec = trace._reconcile_reused_config_dir(
                cfg_dir,
                quiet_os_log=True,
                step6_labels=[],
                enable_networking_l2=False,
                runtime_root_override=runtime_root,
            )
            self.assertIn(trace.CONFIGD_HOST_ADAPTER_LABEL, rec["removed_optional_jobs"])
            self.assertFalse(plist_path.exists())
            for lbl in trace.NETWORKING_L2_ORIGINAL_JOBS:
                self.assertIn(lbl, rec["removed_optional_jobs"])
                self.assertFalse((cfg_dir / f"jobs/{lbl}.plist").exists())

            # Writable dirs check: existing 0755 prefix/{var,private/var}/run must become 0777, plus trustd/Keychains.
            var_run_dir = tree / "prefix/var/run"
            var_run_dir.mkdir(parents=True)
            var_run_dir.chmod(0o755)
            run_dir = tree / "prefix/private/var/run"
            run_dir.mkdir(parents=True)
            run_dir.chmod(0o755)
            (tree / "device/data").mkdir(parents=True)
            (tree / "ui-device/data").mkdir(parents=True)
            created = trace.ensure_networking_writable_dirs(tree, container="unused-in-host-mode")
            self.assertTrue(len(created) >= 8)
            for check_p in (
                var_run_dir,
                run_dir,
                tree / "device/data/private/var/protected/trustd",
                tree / "device/data/private/var/protected/trustd/private",
                tree / "device/data/Library/Keychains",
                tree / "device/data/Library/Keychains/Analytics",
                tree / "device/data/Library/Caches/locationd",
                tree / "device/data/private/var/root/Library/Caches/locationd",
                tree / "device/data/private/var/db/locationd",
                tree / "device/data/Library/Caches/GeoServices/Navd",
                tree / "ui-device/data/private/var/protected/trustd/private",
                tree / "ui-device/data/Library/Keychains/Analytics",
                tree / "ui-device/data/Library/Caches/locationd",
                tree / "ui-device/data/private/var/root/Library/Caches/locationd",
                tree / "ui-device/data/private/var/db/locationd",
                tree / "ui-device/data/Library/Caches/GeoServices/Navd",
            ):
                self.assertTrue(check_p.is_dir())
                self.assertEqual(stat.S_IMODE(check_p.stat().st_mode), 0o777)

            mdns_sock = tree / "mdns.sock"
            expected_target = "/Volumes/SystemRoot" + str(mdns_sock.resolve())
            links = trace.ensure_mdns_socket_symlinks(tree, mdns_sock, container="unused-in-host-mode")
            self.assertEqual(len(links), 2)
            for link_p in (
                var_run_dir / "mDNSResponder",
                run_dir / "mDNSResponder",
            ):
                self.assertTrue(link_p.is_symlink())
                self.assertEqual(os.readlink(link_p), expected_target)

            live_cmd = trace._mdns_live_link_command(mdns_sock)
            self.assertEqual(live_cmd[:2], ["/bin/sh", "-c"])
            self.assertIn("/var/run/mDNSResponder", live_cmd[2])
            self.assertIn("/private/var/run/mDNSResponder", live_cmd[2])
            self.assertEqual(live_cmd[-2:], ["_", expected_target])


if __name__ == "__main__":
    unittest.main()
