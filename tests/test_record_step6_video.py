"""Offline unit tests for Step 6 continuous video capture and Back-and-Back gestures."""

from __future__ import annotations

import importlib
import json
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import build_display_home_kit
from tools.record_step6_video import (
    X11VideoRecorder,
    build_xdotool_one_handed_zoom_argv,
    build_xdotool_swipe_argv,
    compute_stage_timestamps,
    compute_trim_start,
    norm_to_qt_point,
    send_qt_key_combo,
    send_qt_one_handed_zoom,
    send_qt_swipe,
)
from tools.run_metal_boot_trace import (
    _interactive_settings_worker,
    _poll_manifest_predicate,
)


class RecordStep6VideoTests(unittest.TestCase):
    def test_norm_to_qt_point_clamping_and_geometry(self):
        mid = norm_to_qt_point(0.5, 0.5)
        self.assertEqual(mid["window_size"], [480, 800])
        self.assertEqual(mid["fitted_size"], [369, 800])
        self.assertEqual(mid["offset"], [55, 0])
        self.assertEqual(mid["point"], [240, 400])

        low = norm_to_qt_point(-0.25, -0.5)
        self.assertEqual(low["point"], [55, 0])

        high = norm_to_qt_point(1.5, 1.5)
        self.assertEqual(high["point"], [423, 799])

    def test_build_xdotool_swipe_argv_chained_steps(self):
        argv = build_xdotool_swipe_argv("98765", (61, 400), (343, 400), steps=4, duration_s=0.20)
        self.assertEqual(
            argv[:8],
            ["xdotool", "mousemove", "--window", "98765", "61", "400", "mousedown", "1"],
        )
        self.assertEqual(argv[-2:], ["mouseup", "1"])
        self.assertEqual(argv.count("sleep"), 4)
        # First motion + 4 interpolated motions = 5 mousemove calls.
        self.assertEqual(argv.count("mousemove"), 5)
        self.assertIn("0.0500", argv)
        # End coordinate appears right before final mouseup.
        self.assertEqual(argv[-6:-2], ["--window", "98765", "343", "400"])

        with self.assertRaises(ValueError):
            build_xdotool_swipe_argv("1", (60, 100), (60, 200), steps=1)
        with self.assertRaises(ValueError):
            build_xdotool_swipe_argv("1", (60, 100), (60, 200), duration_s=0.0)

    def test_build_xdotool_one_handed_zoom_argv_double_tap_and_drag_down(self):
        argv = build_xdotool_one_handed_zoom_argv("98765", (240, 128), (240, 400), steps=4, duration_s=0.20)
        self.assertEqual(
            argv[:14],
            [
                "xdotool",
                "mousemove",
                "--window",
                "98765",
                "240",
                "128",
                "mousedown",
                "1",
                "sleep",
                "0.0400",
                "mouseup",
                "1",
                "sleep",
                "0.0600",
            ],
        )
        self.assertEqual(argv[14:18], ["mousedown", "1", "sleep", "0.0800"])
        self.assertEqual(argv[-4:], ["sleep", "0.0500", "mouseup", "1"])
        # Extract interpolated Y coordinates across the drag and assert monotonic downward motion.
        ys = []
        idx = 18
        while idx < len(argv) - 4:
            if argv[idx] == "mousemove":
                ys.append(int(argv[idx + 4]))
                idx += 5
            else:
                idx += 1
        self.assertEqual(len(ys), 4)
        self.assertTrue(all(ys[i] < ys[i + 1] for i in range(len(ys) - 1)))
        self.assertEqual(ys[-1], 400)
        with self.assertRaises(ValueError):
            build_xdotool_one_handed_zoom_argv("1", (60, 100), (60, 200), steps=1)
        with self.assertRaises(ValueError):
            build_xdotool_one_handed_zoom_argv("1", (60, 100), (60, 200), tap_hold_s=0.0)

    def test_send_qt_swipe_rejects_desktop_display_and_releases_on_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            with self.assertRaises(ValueError):
                send_qt_swipe(tree, ":1", (0.5, 0.98), (0.5, 0.35), "bad-display")

            calls: list[list[str]] = []

            def fake_run(cmd, **_kwargs):
                calls.append(list(cmd))
                if cmd[:2] == ["xdotool", "search"]:
                    return mock.Mock(returncode=0, stdout="4242\n", stderr="")
                if "mousedown" in cmd:
                    raise subprocess.CalledProcessError(1, cmd)
                return mock.Mock(returncode=0, stdout="WIDTH=480\nHEIGHT=800\n", stderr="")

            with mock.patch("tools.record_step6_video.subprocess.run", side_effect=fake_run):
                with self.assertRaises(subprocess.CalledProcessError):
                    send_qt_swipe(tree, ":7", (0.5, 0.98), (0.5, 0.35), "Back-to-Home-swipe")

            self.assertEqual((tree / "input-frame-trigger").read_text(), "Back-to-Home-swipe")
            self.assertEqual(calls[-1], ["xdotool", "mouseup", "1"])

    def test_send_qt_key_combo_rejects_desktop_and_releases_modifiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            with self.assertRaises(ValueError):
                send_qt_key_combo(tree, ":1", ["Meta_L"], "h", "bad-display")

            calls: list[list[str]] = []

            def fake_run(cmd, **_kwargs):
                calls.append(list(cmd))
                if cmd[:2] == ["xdotool", "search"]:
                    return mock.Mock(returncode=0, stdout="4242\n", stderr="")
                if "keydown" in cmd:
                    raise subprocess.CalledProcessError(1, cmd)
                return mock.Mock(returncode=0, stdout="WIDTH=480\nHEIGHT=800\n", stderr="")

            with mock.patch("tools.record_step6_video.subprocess.run", side_effect=fake_run):
                with self.assertRaises(subprocess.CalledProcessError):
                    send_qt_key_combo(tree, ":7", ["Meta_L", "Shift_L"], "h", "Back-to-Home-cmd-h")

            self.assertEqual((tree / "input-frame-trigger").read_text(), "Back-to-Home-cmd-h")
            xmodmap_calls = [c for c in calls if c[0] == "xmodmap"]
            self.assertEqual(len(xmodmap_calls), 1)
            self.assertIn("keycode 133 = Meta_L Meta_L Meta_L Meta_L", xmodmap_calls[0])
            self.assertLess(
                calls.index(xmodmap_calls[0]),
                next(i for i, c in enumerate(calls) if "keydown" in c),
            )
            self.assertEqual(calls[-1], ["xdotool", "keyup", "Shift_L", "keyup", "Meta_L"])

            calls.clear()
            with mock.patch("tools.record_step6_video.subprocess.run", side_effect=fake_run):
                res = send_qt_key_combo(tree, ":7", [], "Home", "Back-to-Home-home-button")

            self.assertEqual(res["step"], "Back-to-Home-home-button")
            self.assertEqual(res["modifiers"], [])
            self.assertEqual(res["key"], "Home")
            self.assertTrue(all(c[0] != "xmodmap" for c in calls))
            self.assertEqual(calls[1], ["xdotool", "windowfocus", "--sync", "4242"])
            self.assertEqual(calls[-1], ["xdotool", "key", "--clearmodifiers", "--delay", "80", "Home"])

    def test_indigo_button_wire_packet_matches_simulator_hid_abi(self):
        c_src = r"""
#include <stdio.h>
#include <stdint.h>
#include "input_protocol.h"
#include "indigo_wire.h"
int main(void) {
    unsigned char down[XSIM_INDIGO_KEYBOARD_SIZE];
    unsigned char up[XSIM_INDIGO_KEYBOARD_SIZE];
    if (XSIM_INPUT_BUTTON != 3u || XSIM_BUTTON_HOME != 0u) return 2;
    xsim_indigo_button(down, 0x1234u, 0x5566778899aabbccULL, XSIM_BUTTON_HOME, 1);
    xsim_indigo_button(up, 0x1234u, 0x5566778899aabbccULL, XSIM_BUTTON_HOME, 0);
    fwrite(down, 1, sizeof(down), stdout);
    fwrite(up, 1, sizeof(up), stdout);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "check_button.c"
            exe = Path(tmp) / "check_button"
            src.write_text(c_src)
            subprocess.run(
                [
                    "cc",
                    "-std=gnu11",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-I",
                    str(ROOT / "native/display"),
                    str(src),
                    "-o",
                    str(exe),
                ],
                check=True,
            )
            out = subprocess.check_output([str(exe)])
        self.assertEqual(len(out), 384)
        for idx, expected_op in ((0, 1), (1, 2)):
            pkt = out[idx * 192 : (idx + 1) * 192]
            msgh_bits, msgh_size, remote_port = struct.unpack_from("<III", pkt, 0)
            inner_size, count = struct.unpack_from("<IB", pkt, 24)
            self.assertEqual((msgh_bits, msgh_size, remote_port), (19, 192, 0x1234))
            self.assertEqual((inner_size, count), (160, 1))
            data = pkt[32:]
            ev_type, ev_ts = struct.unpack_from("<IQ", data, 0)
            ev_src, ev_op, ev_target = struct.unpack_from("<III", data, 16)
            self.assertEqual(ev_type, 2)
            self.assertEqual(ev_ts, 0x5566778899AABBCC)
            self.assertEqual((ev_src, ev_op, ev_target), (0, expected_op, 51))
            self.assertEqual(data[0x91], 0)

    def test_run_display_host_services_host_kit_override(self):
        from tools import run_display_host_services as rhs

        with tempfile.TemporaryDirectory() as tmp:
            custom_kit = Path(tmp) / "custom-host-kit"
            bridge = custom_kit / "bridge"
            bridge.mkdir(parents=True)
            with mock.patch.dict(os.environ, {"XSIM_DISPLAY_HOST_KIT": str(custom_kit)}, clear=False):
                reloaded = importlib.reload(rhs)
                try:
                    self.assertEqual(reloaded.KIT, custom_kit)
                    rebased = reloaded.rebase_host_kit(
                        "/Volumes/SystemRoot/mnt/DATA/xsim-linux-cache/v1/b1/host-kit/bridge/indigo-input-bridge",
                        bridge,
                    )
                    self.assertEqual(rebased, f"/Volumes/SystemRoot{bridge}/indigo-input-bridge")

                    recorded: list[list[str]] = []
                    svc = reloaded.Services(Path(tmp) / "out")
                    with mock.patch.object(
                        reloaded.owner,
                        "record",
                        side_effect=lambda name, cmd: recorded.append(list(cmd)),
                    ):
                        svc._receiver_record("all", metal_snapshot=None)
                    self.assertEqual(len(recorded), 1)
                    self.assertIn(f"XSIM_DISPLAY_HOST_KIT={custom_kit}", recorded[0])
                finally:
                    os.environ.pop("XSIM_DISPLAY_HOST_KIT", None)
                    importlib.reload(rhs)

    def test_build_display_home_kit_guards_and_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_kit = root / "base-kit"
            (base_kit / "bridge").mkdir(parents=True)
            (base_kit / "snapshot.json").write_text('{"files":{}}\n')
            bin_file = base_kit / "bridge/tool"
            bin_file.write_bytes(b"#!/bin/sh\n")
            bin_file.chmod(0o555)
            data_file = base_kit / "bridge/data.txt"
            data_file.write_text("hello")
            link_file = base_kit / "bridge/data-link"
            link_file.symlink_to("data.txt")

            with self.assertRaises(ValueError):
                build_display_home_kit.validate_kit_paths(
                    base_kit,
                    build_display_home_kit.LARGE / "metal-dserver-step6-wave6_18/b-fix/host-kit",
                    root / "build",
                )
            with self.assertRaises(ValueError):
                build_display_home_kit.validate_kit_paths(
                    base_kit,
                    base_kit / "sub",
                    root / "build",
                )
            with self.assertRaises(ValueError):
                build_display_home_kit.validate_kit_paths(
                    base_kit,
                    root / "out",
                    root / "out/build",
                )

            files = build_display_home_kit.freeze_kit_snapshot(base_kit, executables=("tool",))
            try:
                self.assertEqual(
                    set(files),
                    {"bridge/data-link", "bridge/data.txt", "bridge/tool"},
                )
                self.assertFalse(bin_file.stat().st_mode & 0o222)
                self.assertTrue(bin_file.stat().st_mode & 0o111)
                self.assertFalse(data_file.stat().st_mode & 0o222)
                self.assertFalse((base_kit / "snapshot.json").stat().st_mode & 0o222)
                snap = json.loads((base_kit / "snapshot.json").read_text())
                self.assertEqual(snap["files"], files)
            finally:
                build_display_home_kit._make_tree_writable(base_kit)

    def test_x11_video_recorder_start_and_sigint_stop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree = root / "tree"
            tree.mkdir()
            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":9"}))
            raw_mp4 = root / "out" / "raw-recording.mp4"

            xdotool_calls: list[list[str]] = []
            popen_calls: list[list[str]] = []

            def fake_run(cmd, **_kwargs):
                xdotool_calls.append(list(cmd))
                if cmd[:2] == ["xdotool", "search"]:
                    return mock.Mock(returncode=0, stdout="777\n", stderr="")
                return mock.Mock(returncode=0, stdout="WINDOW=777\n", stderr="")

            fake_proc = mock.Mock()
            fake_proc.pid = 54321
            fake_proc.returncode = 0
            state = {"running": True}
            fake_proc.poll.side_effect = lambda: None if state["running"] else 0

            def fake_signal(sig):
                self.assertEqual(sig, signal.SIGINT)
                raw_mp4.parent.mkdir(parents=True, exist_ok=True)
                raw_mp4.write_bytes(b"fake-mp4-bytes")
                state["running"] = False

            fake_proc.send_signal.side_effect = fake_signal
            fake_proc.wait.return_value = 0

            def fake_popen(cmd, **_kwargs):
                popen_calls.append(list(cmd))
                return fake_proc

            rec = X11VideoRecorder(tree, raw_mp4)
            with (
                mock.patch("tools.record_step6_video.subprocess.run", side_effect=fake_run),
                mock.patch("tools.record_step6_video.subprocess.Popen", side_effect=fake_popen),
            ):
                start_info = rec.start(wait_window_seconds=1.0)
                stop_info = rec.stop()
                stop_again = rec.stop()

            self.assertEqual(start_info["display"], ":9")
            self.assertEqual(start_info["window_id"], "777")
            self.assertEqual(
                xdotool_calls[1],
                [
                    "xdotool",
                    "windowsize",
                    "777",
                    "480",
                    "800",
                    "windowmove",
                    "777",
                    "0",
                    "0",
                    "getwindowgeometry",
                    "--shell",
                    "777",
                ],
            )
            self.assertEqual(len(popen_calls), 1)
            ffmpeg_cmd = popen_calls[0]
            self.assertEqual(
                ffmpeg_cmd[:13],
                [
                    "ffmpeg",
                    "-y",
                    "-nostdin",
                    "-f",
                    "x11grab",
                    "-draw_mouse",
                    "0",
                    "-framerate",
                    "30",
                    "-video_size",
                    "368x800",
                    "-i",
                    ":9+56,0",
                ],
            )
            self.assertIn("libx264", ffmpeg_cmd)
            self.assertIn("yuv420p", ffmpeg_cmd)
            fake_proc.send_signal.assert_called_once_with(signal.SIGINT)
            self.assertEqual(stop_info["returncode"], 0)
            self.assertEqual(stop_info["size_bytes"], len(b"fake-mp4-bytes"))
            self.assertEqual(stop_again, stop_info)

    def test_compute_trim_start_from_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            manifest = Path(tmp) / "manifest.jsonl"
            manifest.write_text(
                "\n".join(
                    [
                        "bad-json-line",
                        json.dumps({"sequence": 1, "received_unix": 1004.25, "file": "f1.png"}),
                        json.dumps({"sequence": 2, "received_unix": 1005.00, "file": "f2.png"}),
                    ]
                )
                + "\n"
            )
            self.assertAlmostEqual(
                compute_trim_start(manifest, 1000.0, raw_duration_seconds=60.0),
                4.75,
            )
            # Negative delta clamps to 0.0.
            self.assertEqual(compute_trim_start(manifest, 1020.0, raw_duration_seconds=60.0), 0.0)
            # Too short raw duration clamps to 0.0.
            self.assertEqual(compute_trim_start(manifest, 1000.0, raw_duration_seconds=6.0), 0.0)

        stages = compute_stage_timestamps(
            {
                "started_unix": 1000.0,
                "stopped_unix": 1060.0,
                "trim_start_seconds": 4.0,
            },
            {
                "taps": [
                    {"step": "Settings", "down_unix": 1039.0},
                    {"step": "General", "down_unix": 1046.0},
                    {"step": "Back-to-Settings-tap", "down_unix": 1051.5},
                    {"step": "Back-to-Home-swipe", "down_unix": 1055.0},
                ],
                "back_to_home": {"matched_unix": 1056.2},
            },
        )
        self.assertEqual([s[0] for s in stages], [
            "kf01-apple-logo",
            "kf02-home",
            "kf03-settings",
            "kf04-general",
            "kf05-back-to-settings",
            "kf06-back-to-home",
        ])
        self.assertAlmostEqual(stages[0][1], 0.5)
        self.assertAlmostEqual(stages[1][1], 34.5)
        self.assertAlmostEqual(stages[5][1], 55.65)

    def _run_return_to_home_worker_scenario(self, *, edge_swipe_succeeds: bool) -> tuple[dict, list[str]]:
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp) / "tree"
            frames_dir = tree / "frames"
            frames_dir.mkdir(parents=True)
            (tree / "viewer-command.json").write_text(json.dumps({"DISPLAY": ":12"}))

            home_img = frames_dir / "000001-home.png"
            settings_img = frames_dir / "000002-settings.png"
            general_img = frames_dir / "000003-general.png"
            back_settings_img = frames_dir / "000004-back-settings.png"
            back_home_img = frames_dir / "000005-back-home.png"
            for p in (home_img, settings_img, general_img, back_settings_img, back_home_img):
                Image.new("RGB", (10, 10), (240, 240, 240)).save(p)

            manifest = frames_dir / "manifest.jsonl"
            manifest.write_text(
                json.dumps({"sequence": 1, "file": home_img.name, "saved_unix": 10.0, "payload_sha256": "s-home"})
                + "\n"
            )

            recorded_steps: list[str] = []
            stop_video_calls: list[bool] = []
            clock = {"ts": 100.0}

            def fake_tap(_tree, _display, _target, step_name):
                recorded_steps.append(f"tap:{step_name}")
                clock["ts"] += 10.0
                return {"step": step_name, "down_unix": clock["ts"] - 0.1, "up_unix": clock["ts"]}

            def fake_swipe(_tree, _display, _start, _end, step_name, **_kw):
                recorded_steps.append(f"swipe:{step_name}")
                clock["ts"] += 10.0
                return {"step": step_name, "down_unix": clock["ts"] - 0.1, "up_unix": clock["ts"]}

            def fake_key(_tree, _display, _mods, _key, step_name, **_kw):
                recorded_steps.append(f"key:{step_name}")
                clock["ts"] += 10.0
                return {"step": step_name, "down_unix": clock["ts"] - 0.1, "up_unix": clock["ts"]}

            def fake_inspect(fpath):
                name = Path(fpath).name
                if name == home_img.name:
                    return (900_000, True)
                if name == back_home_img.name:
                    if edge_swipe_succeeds or "swipe:Back-to-Home-swipe" in recorded_steps:
                        return (900_000, True)
                return (5_000, True)

            def fake_find(fpath, label, mode="icon", **_kw):
                name = Path(fpath).name
                if label == "Settings" and mode == "icon" and name in (home_img.name, back_home_img.name):
                    return {"point": [300, 300]}
                if label == "General" and name == settings_img.name:
                    return {"point": [200, 250]}
                if label == "About" and name == general_img.name:
                    return {"point": [200, 300]}
                return None

            def fake_ocr(fpath, **_kw):
                name = Path(fpath).name
                if name == general_img.name:
                    return ["About", "General"]
                if name == back_settings_img.name:
                    if edge_swipe_succeeds:
                        return ["Accessibility", "Camera"]
                    # Only succeed after tap fallback runs.
                    if "tap:Back-to-Settings-tap" in recorded_steps:
                        return ["Accessibility", "StandBy"]
                return ["Other"]

            def fast_poll(*args, timeout=5.0, **kwargs):
                return _poll_manifest_predicate(*args, timeout=min(timeout, 0.12), **kwargs)

            stop_event = threading.Event()
            with (
                mock.patch("tools.run_metal_boot_trace._inspect_home_frame", side_effect=fake_inspect),
                mock.patch("tools.run_metal_boot_trace.find_tap_target_point", side_effect=fake_find),
                mock.patch("tools.run_metal_boot_trace._ocr_frame_words", side_effect=fake_ocr),
                mock.patch("tools.run_metal_boot_trace._send_qt_tap", side_effect=fake_tap),
                mock.patch("tools.run_metal_boot_trace._poll_manifest_predicate", side_effect=fast_poll),
                mock.patch("tools.record_step6_video.send_qt_swipe", side_effect=fake_swipe),
                mock.patch("tools.record_step6_video.send_qt_key_combo", side_effect=fake_key),
            ):
                worker = threading.Thread(
                    target=_interactive_settings_worker,
                    args=(tree, stop_event),
                    kwargs={
                        "home_timeout": 5.0,
                        "settings_timeout": 5.0,
                        "general_wait": 5.0,
                        "pre_tap_wait": 0.01,
                        "adaptive_general": True,
                        "home_stabilize_seconds": 0.01,
                        "settings_hold_seconds": 0.01,
                        "general_hold_seconds": 0.01,
                        "return_to_home": True,
                        "back_hold_seconds": 0.01,
                        "home_end_hold_seconds": 0.01,
                        "on_stop_video": lambda: stop_video_calls.append((tree / "finish").exists()),
                    },
                    daemon=True,
                )
                worker.start()
                try:
                    def wait_for_phase(target_phase: str):
                        end = time.monotonic() + 5.0
                        state_file = tree / "interactive-settings.json"
                        while time.monotonic() < end:
                            if state_file.is_file():
                                try:
                                    cur = json.loads(state_file.read_text()).get("phase")
                                except json.JSONDecodeError:
                                    cur = None
                                if cur == target_phase:
                                    return
                            time.sleep(0.01)
                        self.fail(f"Timed out waiting for phase {target_phase!r}")

                    wait_for_phase("waiting_settings")
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"sequence": 2, "file": settings_img.name, "saved_unix": 115.0, "payload_sha256": "s-set"}) + "\n")

                    wait_for_phase("waiting_general")
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"sequence": 3, "file": general_img.name, "saved_unix": 125.0, "payload_sha256": "s-gen"}) + "\n")

                    wait_for_phase("returning_settings")
                    if not edge_swipe_succeeds:
                        end = time.monotonic() + 5.0
                        while time.monotonic() < end and "tap:Back-to-Settings-tap" not in recorded_steps:
                            time.sleep(0.01)
                        self.assertIn("tap:Back-to-Settings-tap", recorded_steps)
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"sequence": 4, "file": back_settings_img.name, "saved_unix": clock["ts"] + 1.0, "payload_sha256": "s-backset"}) + "\n")

                    wait_for_phase("returning_home")
                    if not edge_swipe_succeeds:
                        end = time.monotonic() + 5.0
                        while time.monotonic() < end and "swipe:Back-to-Home-swipe" not in recorded_steps:
                            time.sleep(0.01)
                        self.assertIn("swipe:Back-to-Home-swipe", recorded_steps)
                    with manifest.open("a") as fh:
                        fh.write(json.dumps({"sequence": 5, "file": back_home_img.name, "saved_unix": clock["ts"] + 1.0, "payload_sha256": "s-backhome"}) + "\n")

                    worker.join(timeout=5.0)
                finally:
                    stop_event.set()
                    worker.join(timeout=5.0)
                self.assertFalse(worker.is_alive())
                self.assertTrue((tree / "finish").exists())
                # Recorder stop ran BEFORE finish was touched.
                self.assertGreaterEqual(len(stop_video_calls), 1)
                self.assertFalse(stop_video_calls[0])
                return json.loads((tree / "interactive-settings.json").read_text()), recorded_steps

    def test_interactive_worker_return_to_home_button_and_fallback(self):
        state_edge, steps_edge = self._run_return_to_home_worker_scenario(edge_swipe_succeeds=True)
        self.assertTrue(state_edge["passed"])
        self.assertEqual(state_edge["phase"], "passed")
        self.assertEqual(state_edge["back_to_settings"]["method"], "edge_swipe")
        self.assertEqual(state_edge["back_to_home"]["method"], "home_button")
        self.assertEqual(
            steps_edge,
            ["tap:Settings", "tap:General", "swipe:Back-to-Settings-swipe", "key:Back-to-Home-home-button"],
        )

        state_fb, steps_fb = self._run_return_to_home_worker_scenario(edge_swipe_succeeds=False)
        self.assertTrue(state_fb["passed"])
        self.assertEqual(state_fb["phase"], "passed")
        self.assertEqual(state_fb["back_to_settings"]["method"], "tap")
        self.assertEqual(state_fb["back_to_home"]["method"], "Back-to-Home-swipe")
        self.assertEqual(
            steps_fb,
            [
                "tap:Settings",
                "tap:General",
                "swipe:Back-to-Settings-swipe",
                "tap:Back-to-Settings-tap",
                "key:Back-to-Home-home-button",
                "swipe:Back-to-Home-swipe",
            ],
        )


if __name__ == "__main__":
    unittest.main()
