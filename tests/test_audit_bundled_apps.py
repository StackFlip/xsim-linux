"""Offline unit tests for tools/audit_bundled_apps.py and custom_interactive_worker hook."""

from __future__ import annotations

import inspect
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import audit_bundled_apps as audit
from tools import run_metal_boot_trace as trace


class AuditBundledAppsTests(unittest.TestCase):
    def test_bundled_app_specs_and_selection(self) -> None:
        p1 = audit.select_app_specs("page1")
        p2 = audit.select_app_specs("page2")
        all_apps = audit.select_app_specs("all")

        self.assertEqual(len(p1), 10)
        self.assertEqual(len(p2), 7)
        self.assertEqual(len(all_apps), 17)
        self.assertEqual(len({a.slug for a in all_apps}), 17)
        self.assertEqual(len({a.bundle_id for a in all_apps}), 17)

        subset = audit.select_app_specs(apps_csv="calendar, safari")
        self.assertEqual([a.slug for a in subset], ["calendar", "safari"])

        for spec in all_apps:
            gx, gy = spec.grid
            self.assertGreater(gx, 0.0)
            self.assertLess(gx, 1.0)
            self.assertGreater(gy, 0.0)
            self.assertLess(gy, 1.0)
            if spec.folder_grid is not None:
                fx, fy = spec.folder_grid
                self.assertGreater(fx, 0.0)
                self.assertLess(fx, 1.0)
                self.assertGreater(fy, 0.0)
                self.assertLess(fy, 1.0)

        with self.assertRaises(ValueError):
            audit.select_app_specs(batch="page3")
        with self.assertRaises(ValueError):
            audit.select_app_specs(apps_csv="does_not_exist")

    def test_frame_thumb_mad_and_inspect_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            black = root / "black.png"
            bright = root / "bright.png"
            Image.new("RGB", (117, 253), (0, 0, 0)).save(black)
            Image.new("RGB", (117, 253), (240, 120, 40)).save(bright)

            t_black = audit.compute_frame_thumb(black)
            t_bright = audit.compute_frame_thumb(bright)
            self.assertAlmostEqual(audit.compute_frame_mad(t_black, t_black), 0.0, places=3)
            self.assertGreater(audit.compute_frame_mad(t_black, t_bright), 100.0)

            m_black = audit.inspect_app_frame(black)
            m_bright = audit.inspect_app_frame(bright)
            self.assertEqual(m_black["mean_luma"], 0.0)
            self.assertEqual(m_black["nonblack_frac"], 0.0)
            self.assertGreater(m_bright["mean_luma"], 120.0)
            self.assertEqual(m_bright["nonblack_frac"], 1.0)
            self.assertGreater(m_bright["color_pixels"], 0)

    def test_resolve_icon_tap_target_ocr_tolerance_and_grid_fallback(self) -> None:
        fake_frame = Path("/tmp/unused-frame.png")

        # OCR miss falls back to norm_to_qt_point(*grid).
        with mock.patch.object(audit.trace, "find_tap_target_point", return_value=None):
            target, src = audit.resolve_icon_tap_target(fake_frame, "Maps", (0.152, 0.465))
        self.assertEqual(src, "grid")
        self.assertAlmostEqual(target["normalized"][0], 0.152, delta=0.01)
        self.assertAlmostEqual(target["normalized"][1], 0.465, delta=0.01)

        # Out-of-tolerance OCR match (e.g. top Maps widget) falls back to grid.
        out_of_box = {"point": [174, 164], "normalized": [0.32, 0.205]}
        with mock.patch.object(audit.trace, "find_tap_target_point", return_value=out_of_box):
            target, src = audit.resolve_icon_tap_target(fake_frame, "Maps", (0.152, 0.465))
        self.assertEqual(src, "grid")

        # In-tolerance OCR match is accepted.
        good_ocr = {"point": [110, 372], "normalized": [0.150, 0.465]}
        with mock.patch.object(audit.trace, "find_tap_target_point", return_value=good_ocr):
            target, src = audit.resolve_icon_tap_target(fake_frame, "Maps", (0.152, 0.465))
        self.assertEqual(src, "ocr")
        self.assertEqual(target["point"], [110, 372])

    def test_analyze_audit_run_log_window_attribution(self) -> None:
        # 2026-12-06 01:17:00.000000 UTC == 1796519820.0 (same synthetic baseline used by container clock tests)
        with tempfile.TemporaryDirectory() as td:
            ev = Path(td) / "evidence"
            tree = Path(td) / "tree"
            (tree / "apps").mkdir(parents=True)
            ev.mkdir(parents=True)

            (tree / "apps" / "calendar-open.png").write_bytes(b"fake-png")
            audit_payload = {
                "phase": "passed",
                "passed": True,
                "error": None,
                "apps": [
                    {
                        "slug": "calendar",
                        "name": "Calendar",
                        "bundle_id": "com.apple.mobilecal",
                        "page": 1,
                        "target_source": "ocr",
                        "opened": True,
                        "mad_from_home": 42.5,
                        "open_metrics": {"mean_luma": 195.0, "nonblack_frac": 1.0},
                        "open_png": str(tree / "apps" / "calendar-open.png"),
                        "open_ocr": ["Calendar", "Today", "December"],
                        "scroll_delta": 14.2,
                        "after_png": None,
                        "returned_home": True,
                        "home_presses": 1,
                        "tap_unix": 1796519820.0,
                        "home_return_unix": 1796519826.0,
                    },
                    {
                        "slug": "maps",
                        "name": "Maps",
                        "bundle_id": "com.apple.Maps",
                        "page": 1,
                        "target_source": "grid",
                        "opened": True,
                        "mad_from_home": 51.0,
                        "open_metrics": {"mean_luma": 180.0, "nonblack_frac": 0.99},
                        "open_png": None,
                        "open_ocr": ["Search", "Maps"],
                        "scroll_delta": 3.0,
                        "after_png": None,
                        "returned_home": True,
                        "home_presses": 1,
                        "tap_unix": 1796519830.0,
                        "home_return_unix": 1796519836.0,
                    },
                ],
            }
            (tree / "app-audit.json").write_text(json.dumps(audit_payload))

            (ev / "dserver.log").write_text(
                "[1796519832.100000](dtape, Error) XSIM_FATAL_SIGNAL sig=11 pid=42\n"
            )
            (ev / "launchd.log").write_text(
                "2026-12-06 01:17:01.000000 (user/1000/UIKitApplication:com.apple.mobilecal[101]) <Notice>: Successfully spawned MobileCal[101] because frontboard\n"
                "2026-12-06 01:17:11.000000 (user/1000/UIKitApplication:com.apple.Maps[202]) <Notice>: Successfully spawned Maps[202] because frontboard\n"
                "2026-12-06 01:17:12.200000 (user/1000/UIKitApplication:com.apple.Maps[202]) <Notice>: exited due to SIGSEGV, ran for 1200ms\n"
                "2026-12-06 01:17:12.300000 (user/1000) <Warning>: failed lookup: name = com.apple.geod, requestor = Maps[202], error = 3: No such process\n"
                "2026-12-06 01:17:15.000000 (user/1000/com.apple.Widget[303]) <Notice>: exited due to SIGKILL, ran for 0ms\n"
            )
            (ev / "metal-sim-server.log").write_text(
                "metal-sim-server submit seq=1 vulkan_rc=0 status=4 error=0\n"
                "metal-sim-server submit seq=2 vulkan_rc=0 status=5 error=1\n"
            )
            (ev / "metal-vulkan-host.log").write_text(
                'metal-vulkan-host err op=16 process_ref=9 msg="unsupported render command 24"\n'
            )

            report = audit.analyze_audit_run(ev, tree=tree)
            self.assertEqual(report["opened_count"], 2)
            self.assertEqual(report["returned_home_count"], 2)
            self.assertEqual(len(report["dserver_fatals"]), 1)
            self.assertEqual(len(report["launchd_crash_exits"]), 1)
            self.assertEqual(report["spawned_count"], 2)
            self.assertEqual(len(report["metal_issues"]), 2)

            cal_row, maps_row = report["apps"]
            self.assertEqual(cal_row["spawned_in_window"], ["MobileCal[101]"])
            self.assertEqual(cal_row["fatals_in_window"], 0)
            self.assertEqual(cal_row["crashes_in_window"], 0)
            self.assertEqual(maps_row["spawned_in_window"], ["Maps[202]"])
            self.assertEqual(maps_row["fatals_in_window"], 1)
            self.assertEqual(maps_row["crashes_in_window"], 1)
            self.assertEqual(maps_row["failed_lookups_in_window"], ["com.apple.geod"])

            self.assertTrue((ev / "apps" / "calendar-open.png").is_file())
            md_text = (ev / "audit-report.md").read_text()
            self.assertIn("| `calendar` | ocr | True |", md_text)
            self.assertIn("MobileCal[101]", md_text)
            self.assertIn("`dserver.log` Fatals", md_text)
            self.assertIn("`launchd.log` Non-SIGKILL Crashes", md_text)

    def test_run_boot_trace_exposes_custom_interactive_worker(self) -> None:
        sig = inspect.signature(trace.run_boot_trace)
        self.assertIn("custom_interactive_worker", sig.parameters)
        self.assertIsNone(sig.parameters["custom_interactive_worker"].default)

    def test_categorize_fd_targets(self) -> None:
        summary = audit.categorize_fd_targets(
            [
                "socket:[12345]",
                "socket:[67890]",
                "/memfd:xsim-named-create (deleted)",
                "memfd:pulseaudio",
                "anon_inode:[eventfd]",
                "pipe:[999]",
                "/System/Library/Frameworks/UIKitCore.framework/UIKitCore",
                "/var/mobile/Library/Preferences/com.apple.springboard.plist",
            ]
        )
        self.assertEqual(summary["total"], 8)
        self.assertEqual(
            summary["counts"],
            {"socket": 2, "memfd": 2, "anon_inode": 1, "pipe": 1, "file": 2},
        )
        top_labels = {item["target"]: item["count"] for item in summary["top_targets"]}
        self.assertEqual(top_labels["socket"], 2)
        self.assertEqual(top_labels["anon_inode:[eventfd]"], 1)

    def test_analyze_audit_run_includes_springboard_peak_fds(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev = Path(td) / "evidence"
            tree = Path(td) / "tree"
            tree.mkdir(parents=True)
            ev.mkdir(parents=True)

            home_snap = {
                "pid": 72,
                "soft_limit": 1024,
                "hard_limit": 524288,
                "thread_count": 30,
                "fd_count": 412,
                "counts": {"socket": 120, "memfd": 200, "anon_inode": 20, "pipe": 10, "file": 62},
                "top_targets": [{"target": "memfd:xsim", "count": 200}, {"target": "socket", "count": 120}],
            }
            app_snap = {
                "pid": 72,
                "soft_limit": 1024,
                "hard_limit": 524288,
                "thread_count": 45,
                "fd_count": 980,
                "counts": {"socket": 300, "memfd": 520, "anon_inode": 40, "pipe": 20, "file": 100},
                "top_targets": [{"target": "memfd:xsim", "count": 520}, {"target": "socket", "count": 300}],
            }
            (tree / "app-audit.json").write_text(
                json.dumps(
                    {
                        "phase": "passed",
                        "passed": True,
                        "error": None,
                        "home_fd_snapshot": home_snap,
                        "apps": [
                            {
                                "slug": "calendar",
                                "name": "Calendar",
                                "bundle_id": "com.apple.mobilecal",
                                "page": 1,
                                "target_source": "grid",
                                "opened": True,
                                "mad_from_home": 25.0,
                                "open_metrics": {"mean_luma": 150.0, "nonblack_frac": 1.0},
                                "returned_home": True,
                                "springboard_fd_snapshot": app_snap,
                            }
                        ],
                    }
                )
            )
            report = audit.analyze_audit_run(ev, tree=tree)
            self.assertEqual(report["peak_springboard_fds"]["fd_count"], 980)
            self.assertEqual(report["peak_springboard_fds"]["stage"], "calendar")
            md = (ev / "audit-report.md").read_text()
            self.assertIn("SpringBoard peak FDs: `980`", md)
            self.assertIn("stage=`calendar`", md)

    def test_worker_marks_interrupted_on_early_stop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            (tree / "frames").mkdir()
            (tree / "frames/manifest.jsonl").write_text("")
            home_png = tree / "home.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_png)

            specs = audit.select_app_specs(apps_csv="calendar,photos")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=0.05, settle_after_open=0.01, scroll_settle=0.0
            )

            def _fake_swipe(*_args, **_kwargs):
                stop_event.set()
                return {"up_unix": 2.0}

            with (
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", return_value={"up_unix": 1.0, "normalized": [0.15, 0.35]}),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", side_effect=_fake_swipe),
                mock.patch.object(audit, "_capture_stable_frame", return_value=(home_png, {"file": "home.png"})),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 3.0}),
                mock.patch.object(audit.trace, "_poll_manifest_predicate", return_value=(home_png, 3.1, {"page": "p1"})),
            ):
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertFalse(state["passed"])
            self.assertEqual(state["phase"], "interrupted_by_stop_event")
            self.assertEqual(state["error"], "Stopped early after 1/2 apps")
            self.assertEqual(len(state["apps"]), 1)

    def test_sample_springboard_fds_uses_root_user(self) -> None:
        proc = subprocess.CompletedProcess(
            args=["docker", "exec"],
            returncode=0,
            stdout=json.dumps(
                [
                    {
                        "pid": 72,
                        "soft_limit": 1024,
                        "hard_limit": 524288,
                        "thread_count": 10,
                        "targets": ["memfd:xsim", "socket"],
                    }
                ]
            ),
            stderr="",
        )
        with mock.patch.object(audit.subprocess, "run", return_value=proc) as run_mock:
            snap = audit.sample_springboard_fds("xsim-display")
        self.assertIsNotNone(snap)
        assert snap is not None
        self.assertEqual(snap["pid"], 72)
        self.assertEqual(snap["fd_count"], 2)
        self.assertEqual(snap["soft_limit"], 1024)
        self.assertEqual(snap["thread_count"], 10)
        argv = run_mock.call_args[0][0]
        self.assertEqual(
            argv,
            ["docker", "exec", "--user", "root", "xsim-display", "python3", "-c", audit._PROC_FD_SCRIPT],
        )

    def test_worker_defaults_and_open_settle_waits_for_sha_stability(self) -> None:
        sig = inspect.signature(audit.make_bundled_apps_worker)
        self.assertEqual(sig.parameters["app_wait"].default, 35.0)
        self.assertEqual(sig.parameters["settle_after_open"].default, 7.5)
        self.assertEqual(audit._APPS_BY_SLUG["shortcuts"].grid, (0.280, 0.350))
        self.assertEqual(audit._APPS_BY_SLUG["passwords"].grid, (0.500, 0.350))

        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_png = tree / "home.png"
            f1_png = frames / "f1.png"
            f2_png = frames / "f2.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_png)
            Image.new("RGB", (117, 253), (240, 120, 40)).save(f1_png)
            Image.new("RGB", (117, 253), (40, 220, 90)).save(f2_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text(
                json.dumps({"file": "f1.png", "saved_unix": 2.0, "payload_sha256": "sha-1"}) + "\n"
            )

            clock = [100.0]
            injected = [False]

            def _fake_monotonic() -> float:
                return clock[0]

            def _fake_wait_manifest(_manifest_path, _stat_key, _stop_event, timeout=0.5, poll_interval=0.05):
                if clock[0] >= 101.55 and not injected[0]:
                    injected[0] = True
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"file": "f2.png", "saved_unix": 2.5, "payload_sha256": "sha-2"})
                            + "\n"
                        )
                clock[0] += 0.4
                return False

            specs = audit.select_app_specs(apps_csv="calendar")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=10.0, settle_after_open=1.0, scroll_settle=0.0
            )

            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", side_effect=_fake_wait_manifest),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Calendar"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(
                    audit.trace, "_send_qt_tap", return_value={"up_unix": 1.0, "normalized": [0.15, 0.35]}
                ),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 3.0}),
                mock.patch.object(audit, "_capture_stable_frame", return_value=(f2_png, {"file": "f2.png"})),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 4.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_png, 4.1, {"page": "p1"})
                ),
            ):
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertEqual((tree / "apps/calendar-open.png").read_bytes(), f2_png.read_bytes())

    def test_worker_reuses_already_open_folder_for_consecutive_folder_apps(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_p1_png = tree / "home1.png"
            home_p2_png = tree / "home2.png"
            util_png = tree / "util.png"
            app_png = frames / "app.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_p1_png)
            Image.new("RGB", (117, 253), (60, 160, 220)).save(home_p2_png)
            Image.new("RGB", (117, 253), (120, 40, 180)).save(util_png)
            Image.new("RGB", (117, 253), (240, 190, 40)).save(app_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            tap_labels: list[str] = []

            def _fake_tap(_tree, _display, target, label):
                tap_labels.append(label)
                up = clock[0]
                with manifest.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps({"file": "app.png", "saved_unix": up + 0.1, "payload_sha256": f"sha-{len(tap_labels)}"})
                        + "\n"
                    )
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label == "Page2-settle-1":
                    return home_p2_png, {"file": "home2.png"}
                if trigger_label.startswith("Folder-"):
                    return util_png, {"file": "util.png"}
                if trigger_label.startswith("Home-settle-"):
                    return util_png, {"file": "util.png"}
                return app_png, {"file": "app.png"}

            def _fake_poll(_tree, _manifest_path, _stop_event, since_unix=0.0, timeout=5.0, trigger_prefix="", predicate=None):
                return util_png, since_unix + 0.1, {"page": "util"}

            specs = audit.select_app_specs(apps_csv="shortcuts,passwords")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
            )

            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Shortcuts"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 2.0}),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", side_effect=lambda *a, **kw: {"up_unix": clock[0]}),
                mock.patch.object(audit.trace, "_poll_manifest_predicate", side_effect=_fake_poll),
            ):
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertEqual(tap_labels, ["Folder-Utilities", "App-shortcuts", "App-passwords"])

    def test_check_home_returned_rejects_mid_animation_home_color_when_ref_exists(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_p1_png = tree / "home1.png"
            mid_anim_png = frames / "mid.png"
            app_cal_png = frames / "App-calendar.png"
            app_photos_png = frames / "App-photos.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_p1_png)
            Image.new("RGB", (117, 253), (240, 220, 40)).save(mid_anim_png)
            Image.new("RGB", (117, 253), (240, 220, 40)).save(app_cal_png)
            Image.new("RGB", (117, 253), (240, 220, 40)).save(app_photos_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            predicate_results: list[tuple[object, object]] = []

            def _fake_tap(_tree, _display, target, label):
                up = clock[0]
                with manifest.open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps({"file": f"{label}.png", "saved_unix": up + 0.1, "payload_sha256": f"sha-{label}"})
                        + "\n"
                    )
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label == "Home-settle-calendar":
                    return mid_anim_png, {"file": "mid.png", "saved_unix": clock[0] + 0.05}
                if trigger_label.startswith("Home-settle-"):
                    return home_p1_png, {"file": "home1.png", "saved_unix": clock[0] + 0.05}
                if "photos" in trigger_label:
                    return app_photos_png, {"file": "App-photos.png"}
                return app_cal_png, {"file": "App-calendar.png"}

            def _fake_poll(_tree, _manifest_path, _stop_event, since_unix=0.0, timeout=5.0, trigger_prefix="", predicate=None):
                mid_match = predicate(mid_anim_png) if predicate is not None else None
                home_match = predicate(home_p1_png) if predicate is not None else None
                predicate_results.append((mid_match, home_match))
                return home_p1_png, since_unix + 0.1, home_match

            specs = audit.select_app_specs(apps_csv="calendar,photos")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
            )

            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "count_home_icon_color_pixels", return_value=900_000),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 2.0}),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 4.0}),
                mock.patch.object(audit.trace, "_poll_manifest_predicate", side_effect=_fake_poll),
            ):
                worker(tree, stop_event, None)

            self.assertEqual(len(predicate_results), 2)
            for mid_match, home_match in predicate_results:
                self.assertIsNone(mid_match)
                self.assertIsNotNone(home_match)
                self.assertEqual(home_match["page"], "p1")

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertTrue(state["apps"][0]["opened"])
            self.assertTrue(state["apps"][1]["opened"])
            self.assertGreater(state["apps"][1]["mad_from_home"], 10.0)

    def test_cli_forwards_diag_stderr_progs_to_run_boot_trace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "ev"
            argv = [
                "audit_bundled_apps.py",
                "--batch",
                "page1",
                "--evidence",
                str(ev_dir),
                "--diag-stderr-progs",
                "MobileSlideShow,Photos,assetsd",
            ]
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(audit.trace, "run_boot_trace") as run_mock,
                mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
            ):
                audit.main()

            run_mock.assert_called_once()
            self.assertEqual(
                run_mock.call_args.kwargs["diag_stderr_progs"],
                "MobileSlideShow,Photos,assetsd",
            )

    def test_seed_sample_content_dir_copies_writable_and_forwards_cli_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            seed = root / "SampleContent"
            photos_db = seed / "Media" / "PhotoData" / "Photos.sqlite"
            jpg = seed / "Media" / "DCIM" / "100APPLE" / "IMG_0001.JPG"
            addr_db = seed / "Library" / "AddressBook" / "AddressBook.sqlitedb"
            photos_db.parent.mkdir(parents=True)
            jpg.parent.mkdir(parents=True)
            addr_db.parent.mkdir(parents=True)
            photos_db.write_bytes(b"SQLite format 3\x00photos")
            jpg.write_bytes(b"\xff\xd8\xff\xe0jpeg")
            addr_db.write_bytes(b"SQLite format 3\x00addr")

            # Simulate read-only runtime DMG permissions on source files and dirs.
            for p in (photos_db, jpg, addr_db):
                p.chmod(0o444)
            for d in (
                photos_db.parent,
                jpg.parent,
                seed / "Media" / "DCIM",
                seed / "Media",
                addr_db.parent,
                seed / "Library",
                seed,
            ):
                d.chmod(0o555)

            tree = root / "tree"
            try:
                info = audit.trace.seed_sample_content_dir(tree, seed)
                self.assertEqual(info["copied_files_total"], 3)
                dst_photos = tree / "device" / "data" / "Media" / "PhotoData" / "Photos.sqlite"
                dst_jpg = tree / "device" / "data" / "Media" / "DCIM" / "100APPLE" / "IMG_0001.JPG"
                dst_addr = (
                    tree / "device" / "data" / "Library" / "AddressBook" / "AddressBook.sqlitedb"
                )
                self.assertEqual(dst_photos.read_bytes(), b"SQLite format 3\x00photos")
                self.assertEqual(dst_jpg.read_bytes(), b"\xff\xd8\xff\xe0jpeg")
                self.assertEqual(dst_addr.read_bytes(), b"SQLite format 3\x00addr")
                self.assertEqual(dst_photos.stat().st_mode & 0o777, 0o644)
                self.assertEqual(dst_addr.parent.stat().st_mode & 0o777, 0o755)
                # Source remains untouched and read-only.
                self.assertEqual(photos_db.stat().st_mode & 0o777, 0o444)
            finally:
                for d in (
                    seed,
                    seed / "Media",
                    seed / "Media" / "PhotoData",
                    seed / "Media" / "DCIM",
                    seed / "Media" / "DCIM" / "100APPLE",
                    seed / "Library",
                    seed / "Library" / "AddressBook",
                ):
                    d.chmod(0o755)

            bad_seed = root / "empty-sample"
            bad_seed.mkdir()
            with self.assertRaises(FileNotFoundError):
                audit.trace.seed_sample_content_dir(tree, bad_seed)

            evidence_dir = root / "evidence"
            argv = [
                "audit_bundled_apps.py",
                "--batch",
                "page1",
                "--tree",
                str(tree),
                "--reuse-tree",
                "--evidence",
                str(evidence_dir),
                "--seed-sample-content",
                str(seed),
            ]
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(
                    audit.trace,
                    "run_boot_trace",
                    return_value={"exit_code": 0, "exec_error": None, "summary": {}},
                ) as run_mock,
                mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
            ):
                audit.main()
            run_mock.assert_called_once()
            self.assertEqual(run_mock.call_args.kwargs["seed_sample_content"], seed)

    def test_is_blank_launch_splash_and_analyze_app_frame(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            black = root / "black.png"
            dark_flat = root / "dark_flat.png"
            white_flat = root / "white_flat.png"
            rendered = root / "rendered.png"
            Image.new("RGB", (117, 253), (0, 0, 0)).save(black)
            Image.new("RGB", (117, 253), (28, 28, 30)).save(dark_flat)
            Image.new("RGB", (117, 253), (255, 255, 255)).save(white_flat)
            Image.new("RGB", (117, 253), (240, 120, 40)).save(rendered)

            for blank_p in (black, dark_flat, white_flat):
                thumb, metrics = audit.analyze_app_frame(blank_p)
                self.assertEqual(thumb.shape, (96, 48, 3))
                self.assertEqual(metrics, audit.inspect_app_frame(blank_p))
                self.assertTrue(audit._is_blank_launch_splash(metrics), f"Expected blank for {blank_p.name}: {metrics}")

            r_thumb, r_metrics = audit.analyze_app_frame(rendered)
            self.assertEqual(r_metrics, audit.inspect_app_frame(rendered))
            self.assertTrue((r_thumb == audit.compute_frame_thumb(rendered)).all())
            self.assertFalse(audit._is_blank_launch_splash(r_metrics))
            self.assertTrue(audit._is_blank_launch_splash({}))

    def test_worker_waits_through_mid_zoom_and_blank_splash_until_post_splash_renders(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_png = tree / "home1.png"
            zoom_png = frames / "f1_zoom.png"
            splash_png = frames / "f2_splash.png"
            splash_dup_png = frames / "f3_splash_dup.png"
            app_png = frames / "f4_app.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_png)
            Image.new("RGB", (117, 253), (35, 130, 185)).save(zoom_png)
            Image.new("RGB", (117, 253), (0, 0, 0)).save(splash_png)
            Image.new("RGB", (117, 253), (0, 0, 0)).save(splash_dup_png)
            Image.new("RGB", (117, 253), (40, 220, 90)).save(app_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text(
                json.dumps({"file": "f1_zoom.png", "saved_unix": 1.2, "payload_sha256": "sha-zoom"}) + "\n"
            )

            clock = [100.0]
            injected_stage = [0]

            def _fake_monotonic() -> float:
                return clock[0]

            def _fake_wait_manifest(_manifest_path, _stat_key, _stop_event, timeout=0.5, poll_interval=0.05):
                clock[0] += 0.4
                if clock[0] >= 100.4 and injected_stage[0] < 1:
                    injected_stage[0] = 1
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"file": "f2_splash.png", "saved_unix": 1.5, "payload_sha256": "sha-splash"})
                            + "\n"
                        )
                elif clock[0] >= 101.2 and injected_stage[0] < 2:
                    injected_stage[0] = 2
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"file": "f3_splash_dup.png", "saved_unix": 2.0, "payload_sha256": "sha-splash"})
                            + "\n"
                        )
                elif clock[0] >= 104.0 and injected_stage[0] < 3:
                    injected_stage[0] = 3
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"file": "f4_app.png", "saved_unix": 3.0, "payload_sha256": "sha-app"})
                            + "\n"
                        )
                return False

            orig_analyze = audit.analyze_app_frame
            decoded_files: list[str] = []

            def _counting_analyze(path: Path, size=(48, 96)):
                decoded_files.append(path.name)
                return orig_analyze(path, size=size)

            specs = audit.select_app_specs(apps_csv="safari")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=15.0, settle_after_open=1.0, scroll_settle=0.0
            )

            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", side_effect=_fake_wait_manifest),
                mock.patch.object(audit, "analyze_app_frame", side_effect=_counting_analyze),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Safari"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(
                    audit.trace, "_send_qt_tap", return_value={"up_unix": 1.0, "normalized": [0.4, 0.85]}
                ),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 4.0}),
                mock.patch.object(audit, "_capture_stable_frame", return_value=(app_png, {"file": "f4_app.png"})),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 5.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_png, 5.1, {"page": "p1"})
                ),
            ):
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertEqual((tree / "apps/safari-open.png").read_bytes(), app_png.read_bytes())
            self.assertEqual(decoded_files, ["f1_zoom.png", "f2_splash.png", "f4_app.png"])

    def test_worker_retries_utilities_folder_when_first_tap_stays_on_home(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_p1_png = tree / "home1.png"
            home_p2_png = tree / "home2.png"
            util_png = tree / "util.png"
            app_png = frames / "app.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_p1_png)
            Image.new("RGB", (117, 253), (60, 160, 220)).save(home_p2_png)
            Image.new("RGB", (117, 253), (120, 40, 180)).save(util_png)
            Image.new("RGB", (117, 253), (240, 190, 40)).save(app_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            tap_labels: list[str] = []

            def _fake_tap(_tree, _display, target, label):
                tap_labels.append(label)
                up = clock[0]
                if label.startswith("App-"):
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps({"file": "app.png", "saved_unix": up + 0.1, "payload_sha256": f"sha-{len(tap_labels)}"})
                            + "\n"
                        )
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            folder_calls = [0]

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label == "Page2-settle-1":
                    return home_p2_png, {"file": "home2.png"}
                if trigger_label.startswith("Folder-Utilities-open-"):
                    folder_calls[0] += 1
                    if folder_calls[0] == 1:
                        return home_p2_png, {"file": "home2.png"}
                    return util_png, {"file": "util.png"}
                if trigger_label.startswith("Home-settle-"):
                    return home_p2_png, {"file": "home2.png"}
                return app_png, {"file": "app.png"}

            specs = audit.select_app_specs(apps_csv="passwords")
            stop_event = threading.Event()
            worker = audit.make_bundled_apps_worker(
                specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
            )

            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Passwords"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 2.0}),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 5.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_p2_png, 5.1, {"page": "p2"})
                ),
            ):
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertEqual(tap_labels, ["Folder-Utilities", "Folder-Utilities-retry", "App-passwords"])
            self.assertEqual((tree / "apps/utilities-folder.png").read_bytes(), util_png.read_bytes())

    def test_cli_forwards_verbose_os_log_to_run_boot_trace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "ev"
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            for extra_args, expected_quiet in (([], True), (["--verbose-os-log"], False)):
                argv = [
                    "audit_bundled_apps.py",
                    "--batch",
                    "page1",
                    "--evidence",
                    str(ev_dir),
                    *extra_args,
                ]
                with (
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(audit.trace, "run_boot_trace") as run_mock,
                    mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
                ):
                    audit.main()
                self.assertEqual(run_mock.call_args.kwargs["quiet_os_log"], expected_quiet)

    def test_cli_forwards_verbose_vulkan_to_run_boot_trace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "ev"
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            for extra_args, expected_verbose in (([], False), (["--verbose-vulkan"], True)):
                argv = [
                    "audit_bundled_apps.py",
                    "--batch",
                    "page1",
                    "--evidence",
                    str(ev_dir),
                    *extra_args,
                ]
                with (
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(audit.trace, "run_boot_trace") as run_mock,
                    mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
                ):
                    audit.main()
                self.assertEqual(run_mock.call_args.kwargs["vulkan_verbose"], expected_verbose)

    def test_cli_forwards_os_activity_debug_to_run_boot_trace(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "ev"
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            for extra_args, expected_debug in (([], False), (["--os-activity-debug"], True)):
                argv = [
                    "audit_bundled_apps.py",
                    "--batch",
                    "page1",
                    "--evidence",
                    str(ev_dir),
                    *extra_args,
                ]
                with (
                    mock.patch.object(sys, "argv", argv),
                    mock.patch.object(audit.trace, "run_boot_trace") as run_mock,
                    mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
                ):
                    audit.main()
                self.assertEqual(run_mock.call_args.kwargs["os_activity_debug"], expected_debug)

    def test_seed_sample_content_dir_writes_upgrade_migration_plist(self) -> None:
        import plistlib

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            seed = root / "SampleContent"
            photos_db = seed / "Media" / "PhotoData" / "Photos.sqlite"
            addr_db = seed / "Library" / "AddressBook" / "AddressBook.sqlitedb"
            photos_db.parent.mkdir(parents=True)
            addr_db.parent.mkdir(parents=True)
            photos_db.write_bytes(b"SQLite format 3\x00photos")
            addr_db.write_bytes(b"SQLite format 3\x00addr")

            tree = root / "tree"
            mig_dev = tree / "device" / "data" / "Library" / "Preferences" / "com.apple.migration.plist"
            mig_ui = tree / "ui-device" / "data" / "Library" / "Preferences" / "com.apple.migration.plist"
            mig_dev.parent.mkdir(parents=True)
            mig_ui.parent.mkdir(parents=True)
            mig_dev.write_bytes(b"old-mig-dev")
            mig_ui.write_bytes(b"old-mig-ui")

            info = audit.trace.seed_sample_content_dir(tree, seed)
            self.assertEqual(info["migration_plists_written"], [str(mig_dev), str(mig_ui)])
            for mig_path in (mig_dev, mig_ui):
                self.assertTrue(mig_path.is_file())
                self.assertEqual(mig_path.stat().st_mode & 0o777, 0o644)
                parsed = plistlib.loads(mig_path.read_bytes())
                self.assertEqual(parsed, {"LastSystemVersion": "20A1"})
                self.assertNotIn("UserDataDisposition", parsed)

            tree2 = root / "tree2"
            info2 = audit.trace.seed_sample_content_dir(tree2, seed)
            mig_dev2 = tree2 / "device" / "data" / "Library" / "Preferences" / "com.apple.migration.plist"
            self.assertEqual(info2["migration_plists_written"], [str(mig_dev2)])
            self.assertTrue(mig_dev2.is_file())
            self.assertEqual(plistlib.loads(mig_dev2.read_bytes()), {"LastSystemVersion": "20A1"})

    def test_dark_mode_ui_opening_and_blank_splash_thresholds(self) -> None:
        fitness_metrics = {
            "mean_luma": 3.4,
            "nonblack_frac": 0.0534,
            "color_pixels": 4615,
            "unique_colors_sample": 132,
        }
        black_metrics = {
            "mean_luma": 0.2,
            "nonblack_frac": 0.001,
            "color_pixels": 0,
            "unique_colors_sample": 2,
        }
        self.assertFalse(audit._is_blank_launch_splash(fitness_metrics))
        self.assertTrue(audit._is_app_frame_opened(24.0, fitness_metrics))
        self.assertFalse(audit._is_app_frame_opened(5.0, fitness_metrics))

        self.assertTrue(audit._is_blank_launch_splash(black_metrics))
        self.assertFalse(audit._is_app_frame_opened(24.0, black_metrics))

        self.assertTrue(audit._is_app_frame_opened(24.0, {"mean_luma": 12.0, "nonblack_frac": 0.1}))
        self.assertFalse(audit._is_app_frame_opened(24.0, {}))

    def test_proc_fd_script_matches_only_springboard_argv0_and_skips_self(self) -> None:
        import io
        from contextlib import redirect_stdout

        self.assertIn("self_pid = os.getpid()", audit._PROC_FD_SCRIPT)
        self.assertIn('argv0 = cmdline.split(b"\\x00", 1)[0]', audit._PROC_FD_SCRIPT)

        fake_entries = {
            "99": (b"/usr/bin/python3\x00-c\x00" + b"...SpringBoard.app/SpringBoard..."),
            "100": b"/usr/libexec/darling/System/Library/CoreServices/SpringBoard.app/SpringBoard\x00--flag",
            "101": b"/Volumes/SystemRoot/.../SpringBoard.app/SpringBoard\x00",
        }

        def _fake_listdir(path: str):
            if path == "/proc":
                return ["self", "99", "100", "101"]
            if path == "/proc/101/task":
                return ["101", "102"]
            if path == "/proc/101/fd":
                return ["0", "1", "2"]
            raise OSError(path)

        def _fake_open(path: str, mode: str = "r", *args, **kwargs):
            if path.endswith("/cmdline"):
                pid = path.split("/")[2]
                return io.BytesIO(fake_entries[pid])
            if path == "/proc/101/limits":
                return io.StringIO("Max open files            16384                16384                files\n")
            raise OSError(path)

        buf = io.StringIO()
        ns = {}
        with (
            mock.patch("os.getpid", return_value=100),
            mock.patch("os.listdir", side_effect=_fake_listdir),
            mock.patch("builtins.open", side_effect=_fake_open),
            mock.patch("os.readlink", return_value="/dev/null"),
            redirect_stdout(buf),
        ):
            exec(compile(audit._PROC_FD_SCRIPT, "_PROC_FD_SCRIPT", "exec"), ns, ns)
        rows = json.loads(buf.getvalue())
        self.assertEqual([r["pid"] for r in rows], [101])
        self.assertEqual(len(rows[0]["targets"]), 3)

    def test_cli_forwards_reseed_lsd_and_home_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            ev_dir = Path(td) / "ev"
            fake_report = {
                "opened_count": 1,
                "apps_count": 10,
                "dserver_fatals": [],
                "launchd_crash_exits": [],
            }
            argv = [
                "audit_bundled_apps.py",
                "--batch",
                "page1",
                "--evidence",
                str(ev_dir),
                "--reseed-lsd",
                "--home-timeout",
                "480",
            ]
            with (
                mock.patch.object(sys, "argv", argv),
                mock.patch.object(audit.trace, "run_boot_trace") as run_mock,
                mock.patch.object(audit, "make_bundled_apps_worker", return_value=lambda *a: None) as worker_mock,
                mock.patch.object(audit, "analyze_audit_run", return_value=fake_report),
            ):
                audit.main()
            self.assertTrue(run_mock.call_args.kwargs["reseed_lsd"])
            self.assertEqual(worker_mock.call_args.kwargs["home_timeout"], 480.0)

    def test_default_step2_build_and_whats_new_continue_target(self) -> None:
        import numpy as np

        self.assertEqual(audit.DEFAULT_STEP2_BUILD.name, "metal-step2-build-wave6_24")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            arr = np.full((200, 100, 3), 255, dtype=np.uint8)
            arr[178:192, 10:90] = (10, 132, 255)  # iOS system blue pill in bottom 20%
            with_pill = root / "with_pill.png"
            Image.fromarray(arr, "RGB").save(with_pill)

            target = audit._detect_whats_new_continue_target(
                with_pill, ["12:58", "What\u2019s", "New", "in", "Photos", "Continue"]
            )
            self.assertIsNotNone(target)
            self.assertAlmostEqual(target["normalized"][0], 0.495, delta=0.02)
            self.assertAlmostEqual(target["normalized"][1], 0.9225, delta=0.02)

            # Non-"What's New" sheet (e.g., Welcome to Reminders) should not trigger.
            self.assertIsNone(
                audit._detect_whats_new_continue_target(
                    with_pill, ["Welcome", "to", "Reminders", "Continue"]
                )
            )

            # "What's New" text without a bottom blue pill should return None.
            no_pill = root / "no_pill.png"
            Image.new("RGB", (100, 200), (255, 255, 255)).save(no_pill)
            self.assertIsNone(
                audit._detect_whats_new_continue_target(
                    no_pill, ["What's", "New", "in", "Photos"]
                )
            )

    def test_detect_location_permission_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "perm.png"
            Image.new("RGB", (1170, 2532), (245, 245, 245)).save(img_path)
            tsv_rows = [
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "Allow", "left": "350", "top": "1400", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "While", "left": "470", "top": "1400", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "Using", "left": "590", "top": "1400", "width": "120", "height": "40"},
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "App", "left": "720", "top": "1400", "width": "90", "height": "40"},
                {"block_num": "1", "par_num": "2", "line_num": "1", "text": "Allow", "left": "420", "top": "1550", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "2", "line_num": "1", "text": "Once", "left": "540", "top": "1550", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "3", "line_num": "1", "text": "Don't", "left": "420", "top": "1700", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "3", "line_num": "1", "text": "Allow", "left": "540", "top": "1700", "width": "110", "height": "40"},
            ]
            with mock.patch.object(audit.trace, "_ocr_tsv_rows", return_value=tsv_rows):
                target = audit._detect_location_permission_target(
                    img_path,
                    ["Allow", "Maps", "to", "use", "your", "location?", "Allow", "While", "Using", "App", "Allow", "Once"],
                )
                truncated_target = audit._detect_location_permission_target(
                    img_path,
                    ["Allow", "\u201cMaps\u201d", "to", "use", "your", "location?", "Your", "position", "is", "used"],
                )
            self.assertIsNotNone(target)
            self.assertEqual(truncated_target, target)
            self.assertAlmostEqual(target["normalized"][0], (350 + 810) / (2.0 * 1170), delta=0.01)
            self.assertAlmostEqual(target["normalized"][1], (1400 + 1440) / (2.0 * 2532), delta=0.01)

            # Non-location screen should not trigger.
            self.assertIsNone(
                audit._detect_location_permission_target(img_path, ["Apple", "Maps", "Search"])
            )

    def test_detect_not_now_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "notnow.png"
            Image.new("RGB", (1170, 2532), (250, 250, 250)).save(img_path)
            tsv_rows = [
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "Not", "left": "485", "top": "2310", "width": "85", "height": "42"},
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "Now", "left": "585", "top": "2310", "width": "100", "height": "42"},
            ]
            with mock.patch.object(audit.trace, "_ocr_tsv_rows", return_value=tsv_rows):
                target = audit._detect_not_now_target(
                    img_path,
                    ["Get", "Notified", "when", "Friends", "Share", "Their", "ETAs", "Not", "Now"],
                )
            self.assertIsNotNone(target)
            assert target is not None
            self.assertAlmostEqual(target["normalized"][0], (485 + 685) / (2.0 * 1170), delta=0.01)
            self.assertAlmostEqual(target["normalized"][1], (2310 + 2352) / (2.0 * 2532), delta=0.01)

            # Fallback from cropped band (0.75, 0.98) to full frame (0.0, 1.0) should still find Not Now.
            with mock.patch.object(
                audit,
                "_load_ocr_tsv_lines",
                side_effect=[
                    (1170, 2532, []),
                    (1170, 2532, [[{"word": "not", "x0": 485, "y0": 2310, "x1": 570, "y1": 2352}, {"word": "now", "x0": 585, "y0": 2310, "x1": 685, "y1": 2352}]]),
                ],
            ):
                fallback_target = audit._detect_not_now_target(
                    img_path,
                    ["Get", "Notified", "when", "Friends", "Share", "Their", "ETAs", "Not", "Now"],
                )
            self.assertIsNotNone(fallback_target)
            assert fallback_target is not None
            self.assertAlmostEqual(fallback_target["normalized"][0], (485 + 685) / (2.0 * 1170), delta=0.01)
            self.assertAlmostEqual(fallback_target["normalized"][1], (2310 + 2352) / (2.0 * 2532), delta=0.01)

            # Normal map screen should return None.
            self.assertIsNone(audit._detect_not_now_target(img_path, ["Maps", "Search", "Directions"]))

    def test_detect_widget_location_alert_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            img_path = Path(td) / "widget_alert.png"
            Image.new("RGB", (1170, 2532), (240, 240, 240)).save(img_path)
            # Same horizontal OCR line holding both "Don't Allow" (left) and "Allow" (right),
            # plus an earlier title fragment containing "Allow widgets...".
            tsv_rows = [
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "Allow", "left": "200", "top": "1160", "width": "130", "height": "40"},
                {"block_num": "1", "par_num": "1", "line_num": "1", "text": "widgets", "left": "350", "top": "1160", "width": "180", "height": "40"},
                {"block_num": "1", "par_num": "2", "line_num": "1", "text": "Don't", "left": "280", "top": "1460", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "2", "line_num": "1", "text": "Allow", "left": "405", "top": "1460", "width": "110", "height": "40"},
                {"block_num": "1", "par_num": "2", "line_num": "1", "text": "Allow", "left": "740", "top": "1460", "width": "120", "height": "40"},
            ]
            with mock.patch.object(audit.trace, "_ocr_tsv_rows", return_value=tsv_rows):
                target = audit._detect_widget_location_alert_target(
                    img_path,
                    ["Allow", "widgets", "from", "Maps", "to", "use", "your", "location?", "Don't", "Allow", "Allow"],
                )
            self.assertIsNotNone(target)
            assert target is not None
            self.assertAlmostEqual(target["normalized"][0], (740 + 860) / (2.0 * 1170), delta=0.01)
            self.assertAlmostEqual(target["normalized"][1], (1460 + 1500) / (2.0 * 2532), delta=0.01)

            # Normal Home screen should return None.
            self.assertIsNone(
                audit._detect_widget_location_alert_target(img_path, ["Maps", "Calendar", "Safari"])
            )

    def test_ensure_page2_retries_and_fails_loudly_when_stuck_on_page1(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_p1_png = tree / "home1.png"
            home_p2_png = tree / "home2.png"
            app_png = frames / "app.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_p1_png)
            Image.new("RGB", (117, 253), (60, 160, 220)).save(home_p2_png)
            Image.new("RGB", (117, 253), (240, 190, 40)).save(app_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            specs = audit.select_app_specs(apps_csv="fitness")

            # Case 1: first two attempts stay on Page 1 (MAD <= 10.0), 3rd succeeds.
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            swipes_ok: list[tuple[int, float]] = []

            def _fake_swipe_ok(_tree, _display, _start, _end, label, steps=14, duration_s=0.22):
                swipes_ok.append((steps, duration_s))
                return {"up_unix": clock[0], "label": label}

            def _fake_stable_ok(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label in ("Page2-settle-1", "Page2-settle-2"):
                    return home_p1_png, {"file": "home1.png"}
                if trigger_label == "Page2-settle-3":
                    return home_p2_png, {"file": "home2.png"}
                return app_png, {"file": "app.png"}

            def _fake_tap_ok(_tree, _display, target, label):
                up = clock[0]
                with manifest.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"file": "app.png", "saved_unix": up + 0.1, "payload_sha256": "s1"}) + "\n")
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            stop_ok = threading.Event()
            with (
                mock.patch.object(stop_ok, "wait", return_value=False),
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Fitness"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap_ok),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", side_effect=_fake_swipe_ok),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable_ok),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 20.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_p2_png, 20.1, {"page": "p2"})
                ),
            ):
                worker = audit.make_bundled_apps_worker(
                    specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
                )
                worker(tree, stop_ok, None)

            state_ok = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state_ok["passed"])
            self.assertEqual(len(swipes_ok), 4)  # 3 Page2 attempts + 1 app scroll
            self.assertEqual(swipes_ok[:3], [(16, 0.30), (20, 0.45), (22, 0.55)])
            self.assertEqual(state_ok["taps"][2]["mad_from_home_p1"] > 10.0, True)

            # Case 2: all 5 attempts stay on Page 1 -> fails loudly with RuntimeError (passed=False).
            (tree / "finish").unlink(missing_ok=True)
            swipes_fail: list[str] = []
            stop_fail = threading.Event()
            with (
                mock.patch.object(stop_fail, "wait", return_value=False),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(
                    audit.record_step6_video,
                    "send_qt_swipe",
                    side_effect=lambda _t, _d, _s, _e, label, **_kw: swipes_fail.append(label) or {"up_unix": 1.0, "label": label},
                ),
                mock.patch.object(
                    audit, "_capture_stable_frame", return_value=(home_p1_png, {"file": "home1.png"})
                ),
            ):
                worker_fail = audit.make_bundled_apps_worker(
                    specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
                )
                worker_fail(tree, stop_fail, None)

            state_fail = json.loads((tree / "app-audit.json").read_text())
            self.assertFalse(state_fail["passed"])
            self.assertEqual(state_fail["phase"], "error")
            self.assertIn("Failed to swipe from Home Page 1 to Page 2 after 5 attempts", state_fail["error"])
            self.assertEqual(len(swipes_fail), 5)

    def test_folder_app_rejects_dismissed_folder_back_on_home_page2(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            home_p1_png = tree / "home1.png"
            home_p2_png = frames / "home2.png"
            util_png = frames / "util.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_p1_png)
            Image.new("RGB", (117, 253), (60, 160, 220)).save(home_p2_png)
            Image.new("RGB", (117, 253), (120, 40, 180)).save(util_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            def _fake_tap(_tree, _display, target, label):
                up = clock[0]
                if label == "App-shortcuts":
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"file": "home2.png", "saved_unix": up + 0.1, "payload_sha256": "h2"}) + "\n")
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label == "Page2-settle-1":
                    return home_p2_png, {"file": "home2.png"}
                if trigger_label.startswith("Folder-"):
                    return util_png, {"file": "util.png"}
                return home_p2_png, {"file": "home2.png"}

            specs = audit.select_app_specs(apps_csv="shortcuts")
            stop_event = threading.Event()
            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(audit.trace, "_ocr_frame_words", return_value=["Fitness"]),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_p1_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 2.0}),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 20.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_p2_png, 20.1, {"page": "p2"})
                ),
            ):
                worker = audit.make_bundled_apps_worker(
                    specs, app_wait=5.0, settle_after_open=0.5, scroll_settle=0.0
                )
                worker(tree, stop_event, None)

            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            self.assertEqual(len(state["apps"]), 1)
            self.assertFalse(state["apps"][0]["opened"])

    def test_safari_url_navigation_types_url_captures_page_and_reports(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tree = Path(td)
            frames = tree / "frames"
            frames.mkdir()
            ev = Path(td) / "evidence"
            (ev / "apps").mkdir(parents=True)
            home_png = tree / "home1.png"
            open_png = frames / "start.png"
            page_png = frames / "example.png"
            Image.new("RGB", (117, 253), (20, 120, 200)).save(home_png)
            Image.new("RGB", (117, 253), (235, 235, 240)).save(open_png)
            Image.new("RGB", (117, 253), (255, 255, 255)).save(page_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text("")
            clock = [10.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.3
                return clock[0]

            taps: list[str] = []
            typed: list[tuple[str, bool]] = []

            def _fake_tap(_tree, _display, target, label):
                taps.append(label)
                up = clock[0]
                if label == "App-safari":
                    with manifest.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"file": "start.png", "saved_unix": up + 0.1, "payload_sha256": "s1"}) + "\n")
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            def _fake_type(_tree, _display, text, step_name, *, submit_return=True, **_kw):
                typed.append((text, submit_return))
                return {"up_unix": clock[0], "text": text, "step": step_name}

            returns: list[str] = []

            def _fake_return(_tree, _display, step_name, **_kw):
                returns.append(step_name)
                return {"up_unix": clock[0], "step": step_name, "kind": "key", "key": "Return"}

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                return page_png, {"file": "example.png"}

            specs = audit.select_app_specs(apps_csv="safari")
            stop_event = mock.Mock()
            stop_event.is_set.return_value = False
            stop_event.wait.return_value = False
            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(
                    audit.trace,
                    "_ocr_frame_words",
                    side_effect=[
                        ["Safari", "Calendar"],
                        ["Start", "Page"],
                        ["Google", "Suggestions", "example.com"],
                        ["Google", "Suggestions", "example.com"],
                        ["Example", "Domain"],
                    ],
                ),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit, "_send_qt_text", side_effect=_fake_type),
                mock.patch.object(audit, "_send_qt_return", side_effect=_fake_return),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", return_value={"up_unix": 2.0}),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", return_value={"up_unix": 20.0}),
                mock.patch.object(
                    audit.trace, "_poll_manifest_predicate", return_value=(home_png, 20.1, {"page": "p1"})
                ),
            ):
                worker = audit.make_bundled_apps_worker(
                    specs,
                    app_wait=5.0,
                    settle_after_open=0.2,
                    scroll_settle=0.0,
                    safari_url="example.com",
                    safari_wait=0.0,
                )
                worker(tree, stop_event, None)

            self.assertEqual(taps, ["App-safari", "Safari-urlbar"])
            self.assertEqual(typed, [("example.com", False)])
            self.assertEqual(returns, ["Safari-return-safari", "Safari-return-retry-safari"])
            state = json.loads((tree / "app-audit.json").read_text())
            self.assertTrue(state["passed"])
            snav = state["apps"][0]["safari_navigation"]
            self.assertEqual(snav["url"], "example.com")
            self.assertEqual(snav["page_ocr"], ["Example", "Domain"])
            self.assertGreater(snav["mad_from_start_page"], 10.0)
            shutil.copytree(tree / "apps", ev / "apps", dirs_exist_ok=True)
            (ev / "app-audit.json").write_text((tree / "app-audit.json").read_text())
            rep = audit.analyze_audit_run(ev)
            self.assertIn("Safari Live Navigation", (ev / "audit-report.md").read_text())
            self.assertEqual(rep["apps"][0]["safari_navigation"]["url"], "example.com")

    def test_ensure_assistant_support_plist_writes_expected_keys(self) -> None:
        import plistlib

        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            (tree / "ui-device/data/Library/Preferences").mkdir(parents=True)
            written = audit._ensure_assistant_support_plist(tree, "xsim-clean-metal-step2")
            self.assertEqual(len(written), 4)
            by_name: dict[str, list[dict]] = {}
            for p_str in written:
                p = Path(p_str)
                by_name.setdefault(p.name, []).append(plistlib.loads(p.read_bytes()))
            self.assertEqual(
                set(by_name),
                {"com.apple.assistant.support.plist", "com.apple.assistant.backedup.plist"},
            )
            self.assertEqual(len(by_name["com.apple.assistant.support.plist"]), 2)
            for loaded in by_name["com.apple.assistant.support.plist"]:
                self.assertEqual(
                    loaded,
                    {
                        "Assistant Enabled": False,
                        "Dictation Enabled": False,
                        "Dictation SLS Enabled": False,
                        "Offline Dictation Status": {},
                        "Session Language": "en-US",
                    },
                )
            self.assertEqual(len(by_name["com.apple.assistant.backedup.plist"]), 2)
            for loaded in by_name["com.apple.assistant.backedup.plist"]:
                self.assertEqual(loaded, {"Session Language": "en-US"})

    def test_maps_zoom_out_and_safari_bt_on_stall_worker_and_cli(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree, ev = root / "tree", root / "ev"
            frames = tree / "frames"
            frames.mkdir(parents=True)
            home_png = frames / "home.png"
            maps_open_png = frames / "maps-open.png"
            maps_globe_png = frames / "maps-globe.png"
            safari_open_png = frames / "safari-open.png"
            safari_blank_png = frames / "safari-blank.png"

            Image.new("RGB", (60, 120), (30, 80, 150)).save(home_png)
            # Maps open = bright green/blue vector map; globe = dark sky corners + center circle
            img_open = Image.new("RGB", (60, 120), (200, 225, 190))
            for x in range(20):
                for y in range(120):
                    img_open.putpixel((x, y), (40, 140, 220))
            img_open.save(maps_open_png)
            img_globe = Image.new("RGB", (60, 120), (10, 12, 18))
            for x in range(12, 48):
                for y in range(30, 90):
                    img_globe.putpixel((x, y), (60, 130, 190))
            img_globe.save(maps_globe_png)

            # Safari open = Start Page colors; Safari page = blank white viewport
            img_sf = Image.new("RGB", (60, 120), (240, 240, 245))
            for x in range(10, 50):
                for y in range(20, 40):
                    img_sf.putpixel((x, y), (20, 120, 240))
            img_sf.save(safari_open_png)
            Image.new("RGB", (60, 120), (255, 255, 255)).save(safari_blank_png)

            manifest = frames / "manifest.jsonl"
            manifest.write_text(json.dumps({"file": "home.png", "saved_unix": 0.5, "payload_sha256": "h"}) + "\n")
            clock = [1.0]

            def _fake_monotonic() -> float:
                clock[0] += 0.2
                return clock[0]

            swipes: list[tuple[tuple[float, float], tuple[float, float], str]] = []
            key_combos: list[tuple[list[str], str, str]] = []
            bt_cmds: list[list[str]] = []

            def _fake_tap(_tree, _display, target, label):
                up = clock[0]
                if label == "App-maps":
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"file": "maps-open.png", "saved_unix": up + 0.1, "payload_sha256": "m1"}) + "\n")
                elif label == "App-safari":
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"file": "safari-open.png", "saved_unix": up + 0.1, "payload_sha256": "s1"}) + "\n")
                return {"up_unix": up, "normalized": target["normalized"], "label": label}

            def _fake_swipe(_tree, _display, start_n, end_n, step_name, **_kw):
                swipes.append((start_n, end_n, step_name))
                return {"up_unix": clock[0], "step": step_name}

            def _fake_key_combo(_tree, _display, modifiers, key, step_name, **_kw):
                key_combos.append((list(modifiers), key, step_name))
                return {"up_unix": 20.0, "step": step_name}

            def _fake_stable(_tree, _manifest_path, _stop_event, wait_seconds=1.4, trigger_label=""):
                if trigger_label == "Maps-globe":
                    return maps_globe_png, {"file": "maps-globe.png"}
                if trigger_label == "Safari-page-safari":
                    return safari_blank_png, {"file": "safari-blank.png"}
                return maps_open_png, {"file": "maps-open.png"}

            def _fake_subproc(cmd, **_kwargs):
                bt_cmds.append(list(cmd))
                out_idx = cmd.index("--output") + 1
                out_path = Path(cmd[out_idx])
                out_path.write_text(json.dumps({"threads": [{"lwp": 10}]}))
                out_path.with_suffix(".txt").write_text("PID: 123\n")
                return mock.Mock(returncode=0, stdout="", stderr="")

            specs = audit.select_app_specs(apps_csv="maps,safari")
            stop_event = mock.Mock()
            stop_event.is_set.return_value = False
            stop_event.wait.return_value = False
            with (
                mock.patch.object(audit.time, "monotonic", side_effect=_fake_monotonic),
                mock.patch.object(audit.trace, "_wait_for_manifest_change", return_value=False),
                mock.patch.object(audit.trace, "find_tap_target_point", return_value=None),
                mock.patch.object(
                    audit.trace,
                    "_ocr_frame_words",
                    side_effect=[
                        ["Maps", "Safari"],
                        ["Lebanon"],
                        ["Start", "Page"],
                        ["stackflip.dev"],
                        ["stackflip.dev"],
                        ["Blank"],
                    ],
                ),
                mock.patch.object(audit, "_wait_for_home_ready", return_value=(":2", home_png)),
                mock.patch.object(audit, "sample_springboard_fds", return_value={"fd_count": 300}),
                mock.patch.object(audit.trace, "_send_qt_tap", side_effect=_fake_tap),
                mock.patch.object(audit, "_send_qt_text", return_value={"up_unix": 5.0}),
                mock.patch.object(audit, "_send_qt_return", return_value={"up_unix": 5.5}),
                mock.patch.object(audit.record_step6_video, "send_qt_swipe", side_effect=_fake_swipe),
                mock.patch.object(audit, "_capture_stable_frame", side_effect=_fake_stable),
                mock.patch.object(audit.record_step6_video, "send_qt_key_combo", side_effect=_fake_key_combo),
                mock.patch.object(audit.trace, "_poll_manifest_predicate", return_value=(home_png, 20.1, {"page": "p1"})),
                mock.patch.object(audit.subprocess, "run", side_effect=_fake_subproc),
            ):
                worker = audit.make_bundled_apps_worker(
                    specs,
                    app_wait=5.0,
                    settle_after_open=0.2,
                    scroll_settle=0.0,
                    safari_url="stackflip.dev",
                    safari_wait=0.0,
                    maps_zoom_out=2,
                    safari_bt_on_stall=True,
                )
                worker(tree, stop_event, None)

            self.assertIn(((0.50, 0.56), (0.50, 0.94), "Maps-collapse-sheet"), swipes)
            zoom_combos = [c for c in key_combos if c[2].startswith("Maps-zoomout-")]
            self.assertEqual(
                zoom_combos,
                [
                    (["Meta_L"], "minus", "Maps-zoomout-1"),
                    (["Meta_L"], "minus", "Maps-zoomout-2"),
                ],
            )
            self.assertEqual(len(bt_cmds), 1)
            self.assertIn("capture_proc_bt.py", bt_cmds[0][1])
            self.assertIn("--prog", bt_cmds[0])
            self.assertEqual(bt_cmds[0][bt_cmds[0].index("--prog") + 1], "MobileSafari")
            self.assertIn("--output", bt_cmds[0])
            state = json.loads((tree / "app-audit.json").read_text())
            self.assertEqual(state["apps"][0]["maps_zoom"]["zoom_steps"], 2)
            self.assertTrue(Path(state["apps"][0]["maps_globe_png"]).is_file())
            self.assertTrue(Path(state["apps"][1]["safari_navigation"]["bt_json"]).is_file())
            ev.mkdir(parents=True, exist_ok=True)
            rep = audit.analyze_audit_run(ev, tree=tree)
            self.assertIn("Maps Globe Zoom", (ev / "audit-report.md").read_text())
            self.assertEqual(rep["apps"][0]["maps_zoom"]["zoom_steps"], 2)
            self.assertTrue((ev / "safari-bt.json").is_file())
            self.assertTrue((ev / "safari-bt.txt").is_file())
            self.assertEqual(rep["apps"][1]["safari_navigation"]["bt_json"], str(ev / "safari-bt.json"))


if __name__ == "__main__":
    unittest.main()
