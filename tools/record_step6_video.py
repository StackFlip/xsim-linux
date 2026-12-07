"""Continuous Xvfb/Qt MP4 capture and Back-and-Back navigation for Step 6."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DEFAULT_EVIDENCE_DIR = ROOT / ".cache/evidence/metal/20261206-step6-sub60s-video"
DEFAULT_VIDEO_NAME = "ios26_5-boot-settings-general-back.mp4"
DEFAULT_HOST_KIT = Path("/mnt/DATA/xsim-linux-cache/display-host-kit-home-v1/host-kit")
DEFAULT_NVIDIA_VK_ICD = "/usr/share/vulkan/icd.d/nvidia_icd.json"


def validate_private_display(display: str) -> str:
    """Validate that display refers to an owned private Xvfb screen and never :1."""
    if not display.startswith(":") or not display[1:].isdigit() or int(display[1:]) == 1:
        raise ValueError(
            f"Video capture and input require a private Xvfb display, never :1 (got {display!r})"
        )
    return display


def norm_to_qt_point(
    nx: float,
    ny: float,
    *,
    window_size: tuple[int, int] = (480, 800),
    frame_size: tuple[int, int] = (1170, 2532),
) -> dict:
    """Map normalized iOS screen coordinates to clamped Qt DisplayWindow pixels."""
    width, height = window_size
    im_w, im_h = frame_size
    if width <= 0 or height <= 0 or im_w <= 0 or im_h <= 0:
        raise ValueError(f"Invalid dimensions: window={window_size!r} frame={frame_size!r}")
    fitted_h = min(height, int(width * im_h / im_w))
    fitted_w = min(width, int(height * im_w / im_h))
    offset = [(width - fitted_w) // 2, (height - fitted_h) // 2]
    min_x, max_x = offset[0], offset[0] + fitted_w - 1
    min_y, max_y = offset[1], offset[1] + fitted_h - 1
    px = max(min_x, min(max_x, round(offset[0] + nx * fitted_w)))
    py = max(min_y, min(max_y, round(offset[1] + ny * fitted_h)))
    return {
        "point": [px, py],
        "normalized": [(px - offset[0]) / fitted_w, (py - offset[1]) / fitted_h],
        "window_size": [width, height],
        "fitted_size": [fitted_w, fitted_h],
        "offset": offset,
    }


def _find_viewer_window(display: str) -> str:
    """Locate the single owned Qt viewer X11 window ID and pin it to 480x800 at (0, 0)."""
    env = dict(os.environ, DISPLAY=validate_private_display(display))
    search = subprocess.run(
        ["xdotool", "search", "--name", "^iOS runtime display"],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    ids = search.stdout.split()
    if len(ids) != 1:
        raise RuntimeError(f"Expected 1 Qt viewer window on {display}, found {ids!r}")
    return ids[0]


def _pin_viewer_geometry(wid: str, display: str, *, width: int = 480, height: int = 800) -> str:
    env = dict(os.environ, DISPLAY=validate_private_display(display))
    geom = subprocess.run(
        [
            "xdotool",
            "windowsize",
            wid,
            str(width),
            str(height),
            "windowmove",
            wid,
            "0",
            "0",
            "getwindowgeometry",
            "--shell",
            wid,
        ],
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return geom.stdout.strip()


def build_xdotool_swipe_argv(
    wid: str,
    start_xy: tuple[int, int],
    end_xy: tuple[int, int],
    *,
    steps: int = 12,
    duration_s: float = 0.20,
) -> list[str]:
    """Build one chained xdotool command performing press, smooth linear drag, and release."""
    if steps < 2:
        raise ValueError(f"steps must be >= 2, got {steps}")
    if duration_s <= 0:
        raise ValueError(f"duration_s must be > 0, got {duration_s}")
    step_delay = f"{duration_s / steps:.4f}"
    x0, y0 = int(start_xy[0]), int(start_xy[1])
    x1, y1 = int(end_xy[0]), int(end_xy[1])
    argv = [
        "xdotool",
        "mousemove",
        "--window",
        str(wid),
        str(x0),
        str(y0),
        "mousedown",
        "1",
    ]
    for idx in range(1, steps + 1):
        frac = idx / steps
        ix = round(x0 + (x1 - x0) * frac)
        iy = round(y0 + (y1 - y0) * frac)
        argv.extend(["sleep", step_delay, "mousemove", "--window", str(wid), str(ix), str(iy)])
    argv.extend(["mouseup", "1"])
    return argv


def send_qt_swipe(
    tree: Path,
    display: str,
    start_norm: tuple[float, float],
    end_norm: tuple[float, float],
    step_name: str,
    *,
    steps: int = 12,
    duration_s: float = 0.20,
    window_size: tuple[int, int] = (480, 800),
    frame_size: tuple[int, int] = (1170, 2532),
) -> dict:
    """Capture a pre-swipe screenshot and inject a clamped touch swipe into the Qt window."""
    validate_private_display(display)
    env = dict(os.environ, DISPLAY=display)
    wid = _find_viewer_window(display)
    geom_text = _pin_viewer_geometry(wid, display, width=window_size[0], height=window_size[1])
    before_png = Path(tree) / f"input-before-{step_name}.png"
    subprocess.run(
        ["import", "-window", wid, "-quality", "10", str(before_png)],
        env=env,
        check=True,
    )
    (Path(tree) / "input-frame-trigger").write_text(step_name)
    start_target = norm_to_qt_point(
        start_norm[0], start_norm[1], window_size=window_size, frame_size=frame_size
    )
    end_target = norm_to_qt_point(
        end_norm[0], end_norm[1], window_size=window_size, frame_size=frame_size
    )
    argv = build_xdotool_swipe_argv(
        wid,
        (start_target["point"][0], start_target["point"][1]),
        (end_target["point"][0], end_target["point"][1]),
        steps=steps,
        duration_s=duration_s,
    )
    down_unix = time.time()
    try:
        subprocess.run(argv, env=env, check=True)
    finally:
        subprocess.run(["xdotool", "mouseup", "1"], env=env, check=False)
    up_unix = time.time()
    return {
        "step": step_name,
        "kind": "swipe",
        "display": display,
        "window_id": wid,
        "window_geometry": geom_text,
        "before_png": str(before_png),
        "start": start_target,
        "end": end_target,
        "steps": steps,
        "duration_s": duration_s,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


def build_xdotool_one_handed_zoom_argv(
    wid: str,
    start_xy: tuple[int, int],
    end_xy: tuple[int, int],
    *,
    steps: int = 14,
    duration_s: float = 0.35,
    tap_hold_s: float = 0.04,
    tap_gap_s: float = 0.06,
    drag_hold_s: float = 0.08,
) -> list[str]:
    """Build an xdotool double-tap-and-drag sequence for MapKit one-handed zoom."""
    if steps < 2:
        raise ValueError(f"steps must be >= 2, got {steps}")
    if duration_s <= 0:
        raise ValueError(f"duration_s must be > 0, got {duration_s}")
    if tap_hold_s <= 0 or tap_gap_s <= 0 or drag_hold_s < 0:
        raise ValueError("tap_hold_s, tap_gap_s must be > 0 and drag_hold_s >= 0")
    step_delay = f"{duration_s / steps:.4f}"
    x0, y0 = int(start_xy[0]), int(start_xy[1])
    x1, y1 = int(end_xy[0]), int(end_xy[1])
    argv = [
        "xdotool",
        "mousemove",
        "--window",
        str(wid),
        str(x0),
        str(y0),
        "mousedown",
        "1",
        "sleep",
        f"{tap_hold_s:.4f}",
        "mouseup",
        "1",
        "sleep",
        f"{tap_gap_s:.4f}",
        "mousedown",
        "1",
    ]
    if drag_hold_s > 0:
        argv.extend(["sleep", f"{drag_hold_s:.4f}"])
    for idx in range(1, steps + 1):
        frac = idx / steps
        ix = round(x0 + (x1 - x0) * frac)
        iy = round(y0 + (y1 - y0) * frac)
        argv.extend(["sleep", step_delay, "mousemove", "--window", str(wid), str(ix), str(iy)])
    argv.extend(["sleep", "0.0500", "mouseup", "1"])
    return argv


def send_qt_one_handed_zoom(
    tree: Path,
    display: str,
    start_norm: tuple[float, float],
    end_norm: tuple[float, float],
    step_name: str,
    *,
    steps: int = 14,
    duration_s: float = 0.35,
    window_size: tuple[int, int] = (480, 800),
    frame_size: tuple[int, int] = (1170, 2532),
) -> dict:
    """Capture a pre-zoom screenshot and inject a double-tap-and-drag gesture into Qt."""
    validate_private_display(display)
    env = dict(os.environ, DISPLAY=display)
    wid = _find_viewer_window(display)
    geom_text = _pin_viewer_geometry(wid, display, width=window_size[0], height=window_size[1])
    before_png = Path(tree) / f"input-before-{step_name}.png"
    subprocess.run(
        ["import", "-window", wid, "-quality", "10", str(before_png)],
        env=env,
        check=True,
    )
    (Path(tree) / "input-frame-trigger").write_text(step_name)
    start_target = norm_to_qt_point(
        start_norm[0], start_norm[1], window_size=window_size, frame_size=frame_size
    )
    end_target = norm_to_qt_point(
        end_norm[0], end_norm[1], window_size=window_size, frame_size=frame_size
    )
    argv = build_xdotool_one_handed_zoom_argv(
        wid,
        (start_target["point"][0], start_target["point"][1]),
        (end_target["point"][0], end_target["point"][1]),
        steps=steps,
        duration_s=duration_s,
    )
    down_unix = time.time()
    try:
        subprocess.run(argv, env=env, check=True)
    finally:
        subprocess.run(["xdotool", "mouseup", "1"], env=env, check=False)
    up_unix = time.time()
    return {
        "step": step_name,
        "kind": "one_handed_zoom",
        "display": display,
        "window_id": wid,
        "window_geometry": geom_text,
        "before_png": str(before_png),
        "start": start_target,
        "end": end_target,
        "steps": steps,
        "duration_s": duration_s,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


_UNSHIFTED_META_XMODMAP_ARGS = (
    "xmodmap",
    "-e",
    "keycode 133 = Meta_L Meta_L Meta_L Meta_L",
    "-e",
    "keycode 64 = Alt_L Alt_L Alt_L Alt_L",
    "-e",
    "keycode 205 = NoSymbol",
)


def send_qt_key_combo(
    tree: Path,
    display: str,
    modifiers: list[str],
    key: str,
    step_name: str,
    *,
    hold_s: float = 0.08,
) -> dict:
    """Capture a pre-key screenshot and inject a key chord into the focused Qt window."""
    if hold_s <= 0:
        raise ValueError(f"hold_s must be > 0, got {hold_s}")
    validate_private_display(display)
    env = dict(os.environ, DISPLAY=display)
    wid = _find_viewer_window(display)
    subprocess.run(["xdotool", "windowfocus", "--sync", wid], env=env, check=True)
    geom_text = _pin_viewer_geometry(wid, display)
    before_png = Path(tree) / f"input-before-{step_name}.png"
    subprocess.run(
        ["import", "-window", wid, "-quality", "10", str(before_png)],
        env=env,
        check=True,
    )
    (Path(tree) / "input-frame-trigger").write_text(step_name)
    delay = f"{hold_s:.4f}"
    delay_ms = max(1, round(hold_s * 1000))
    if modifiers:
        if "Meta_L" in modifiers:
            subprocess.run(list(_UNSHIFTED_META_XMODMAP_ARGS), env=env, check=True)
        argv = ["xdotool"]
        for mod in modifiers:
            argv.extend(["keydown", mod])
        argv.extend(["sleep", delay, "key", "--delay", str(delay_ms), key])
    else:
        argv = ["xdotool", "key", "--clearmodifiers", "--delay", str(delay_ms), key]
    down_unix = time.time()
    try:
        subprocess.run(argv, env=env, check=True)
    finally:
        if modifiers:
            release_argv = ["xdotool"]
            for mod in reversed(modifiers):
                release_argv.extend(["keyup", mod])
            subprocess.run(release_argv, env=env, check=False)
    up_unix = time.time()
    return {
        "step": step_name,
        "kind": "key_combo",
        "display": display,
        "window_id": wid,
        "window_geometry": geom_text,
        "before_png": str(before_png),
        "modifiers": list(modifiers),
        "key": key,
        "hold_s": hold_s,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


class X11VideoRecorder:
    """Records the fitted iOS viewport region of the private Xvfb Qt viewer via ffmpeg."""

    def __init__(
        self,
        tree: Path,
        raw_output: Path,
        *,
        crop_box: tuple[int, int, int, int] = (368, 800, 56, 0),
        framerate: int = 30,
        crf: int = 17,
        preset: str = "veryfast",
    ) -> None:
        self.tree = Path(tree)
        self.raw_output = Path(raw_output)
        self.crop_box = crop_box
        self.framerate = int(framerate)
        self.crf = int(crf)
        self.preset = str(preset)
        self.log_path = self.raw_output.with_suffix(".ffmpeg.log")
        self.proc: subprocess.Popen | None = None
        self._log_file = None
        self.display: str | None = None
        self.window_id: str | None = None
        self.started_unix: float | None = None
        self.stopped_unix: float | None = None
        self._stop_info: dict | None = None

    def start(self, *, wait_window_seconds: float = 10.0) -> dict:
        """Wait for the private viewer window, pin its geometry, and start ffmpeg x11grab."""
        if self.proc is not None:
            raise RuntimeError("X11VideoRecorder already started")
        self.raw_output.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + wait_window_seconds
        display: str | None = None
        wid: str | None = None
        vc_path = self.tree / "viewer-command.json"
        while True:
            if vc_path.is_file():
                try:
                    cand_disp = json.loads(vc_path.read_text()).get("DISPLAY")
                except json.JSONDecodeError:
                    cand_disp = None
                if isinstance(cand_disp, str) and cand_disp:
                    display = validate_private_display(cand_disp)
                    try:
                        wid = _find_viewer_window(display)
                        break
                    except (RuntimeError, subprocess.CalledProcessError):
                        wid = None
            if time.monotonic() >= deadline:
                raise RuntimeError(
                    f"Timed out waiting for viewer window under {self.tree} (display={display!r})"
                )
            time.sleep(0.05)

        geom_text = _pin_viewer_geometry(wid, display)
        self.display = display
        self.window_id = wid
        w, h, x, y = self.crop_box
        cmd = [
            "ffmpeg",
            "-y",
            "-nostdin",
            "-f",
            "x11grab",
            "-draw_mouse",
            "0",
            "-framerate",
            str(self.framerate),
            "-video_size",
            f"{w}x{h}",
            "-i",
            f"{display}+{x},{y}",
            "-c:v",
            "libx264",
            "-preset",
            self.preset,
            "-crf",
            str(self.crf),
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(self.raw_output),
        ]
        self._log_file = self.log_path.open("wb")
        self.started_unix = time.time()
        self.proc = subprocess.Popen(
            cmd,
            stdout=self._log_file,
            stderr=subprocess.STDOUT,
        )
        return {
            "raw_output": str(self.raw_output),
            "ffmpeg_log": str(self.log_path),
            "display": display,
            "window_id": wid,
            "window_geometry": geom_text,
            "crop_box": list(self.crop_box),
            "framerate": self.framerate,
            "crf": self.crf,
            "preset": self.preset,
            "command": cmd,
            "started_unix": self.started_unix,
            "pid": self.proc.pid,
        }

    def stop(self, *, timeout_seconds: float = 15.0) -> dict:
        """Stop ffmpeg cleanly via SIGINT so the MP4 moov atom flushes; safe to call repeatedly."""
        if self._stop_info is not None:
            return dict(self._stop_info)
        if self.proc is None:
            self.stopped_unix = time.time()
            self._stop_info = {
                "raw_output": str(self.raw_output),
                "ffmpeg_log": str(self.log_path),
                "started_unix": self.started_unix,
                "stopped_unix": self.stopped_unix,
                "returncode": None,
                "size_bytes": 0,
            }
            return dict(self._stop_info)
        try:
            if self.proc.poll() is None:
                self.proc.send_signal(signal.SIGINT)
                try:
                    self.proc.wait(timeout=timeout_seconds)
                except subprocess.TimeoutExpired:
                    self.proc.terminate()
                    try:
                        self.proc.wait(timeout=3.0)
                    except subprocess.TimeoutExpired:
                        self.proc.kill()
                        self.proc.wait(timeout=3.0)
        finally:
            self.stopped_unix = time.time()
            if self._log_file is not None:
                self._log_file.close()
                self._log_file = None
        size_bytes = self.raw_output.stat().st_size if self.raw_output.is_file() else 0
        self._stop_info = {
            "raw_output": str(self.raw_output),
            "ffmpeg_log": str(self.log_path),
            "started_unix": self.started_unix,
            "stopped_unix": self.stopped_unix,
            "returncode": self.proc.returncode,
            "size_bytes": size_bytes,
        }
        return dict(self._stop_info)


def compute_trim_start(
    manifest_path: Path,
    recorder_started_unix: float,
    *,
    raw_duration_seconds: float | None = None,
    lead_margin_seconds: float = 0.50,
) -> float:
    """Compute trim offset past 'Waiting for a runtime framebuffer' to the first Apple logo frame."""
    first_received: float | None = None
    manifest_path = Path(manifest_path)
    if manifest_path.is_file():
        for line in manifest_path.read_text(errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            val = row.get("received_unix")
            if isinstance(val, (int, float)):
                first_received = float(val)
                break
    if first_received is None:
        return 0.0
    trim = max(0.0, first_received - float(recorder_started_unix) + float(lead_margin_seconds))
    if raw_duration_seconds is not None and trim >= float(raw_duration_seconds) - 2.0:
        return 0.0
    return round(trim, 3)


def probe_video(mp4_path: Path) -> dict:
    """Inspect an MP4 container and video stream using ffprobe."""
    mp4_path = Path(mp4_path)
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(mp4_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    streams = [s for s in data.get("streams") or () if s.get("codec_type") == "video"]
    if not streams:
        raise RuntimeError(f"No video stream found in {mp4_path}")
    stream = streams[0]
    fmt = data.get("format") or {}
    return {
        "path": str(mp4_path),
        "codec_name": stream.get("codec_name"),
        "pix_fmt": stream.get("pix_fmt"),
        "width": int(stream.get("width") or 0),
        "height": int(stream.get("height") or 0),
        "avg_frame_rate": stream.get("avg_frame_rate"),
        "duration_seconds": float(fmt.get("duration") or stream.get("duration") or 0.0),
        "size_bytes": int(fmt.get("size") or mp4_path.stat().st_size),
    }


def trim_video_to_apple_logo(
    raw_mp4: Path,
    final_mp4: Path,
    trim_start_seconds: float,
    *,
    crf: int = 17,
    preset: str = "medium",
) -> dict:
    """Re-encode raw capture trimmed cleanly to start on the Apple boot logo."""
    final_mp4 = Path(final_mp4)
    final_mp4.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg",
        "-y",
        "-nostdin",
        "-ss",
        f"{max(0.0, float(trim_start_seconds)):.3f}",
        "-i",
        str(raw_mp4),
        "-c:v",
        "libx264",
        "-preset",
        preset,
        "-crf",
        str(int(crf)),
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(final_mp4),
    ]
    subprocess.run(cmd, capture_output=True, text=True, check=True)
    probe = probe_video(final_mp4)
    return {
        "final_output": str(final_mp4),
        "trim_start_seconds": round(max(0.0, float(trim_start_seconds)), 3),
        "command": cmd,
        "probe": probe,
    }


def extract_keyframes(
    mp4_path: Path,
    out_dir: Path,
    stages: list[tuple[str, float]],
) -> list[dict]:
    """Extract still PNG keyframes at stage timestamps for visual verification."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    duration = probe_video(mp4_path)["duration_seconds"]
    results: list[dict] = []
    for name, raw_t in stages:
        ts = round(max(0.05, min(float(raw_t), max(0.05, duration - 0.08))), 3)
        out_png = out_dir / f"{name}.png"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-nostdin",
                "-ss",
                f"{ts:.3f}",
                "-i",
                str(mp4_path),
                "-frames:v",
                "1",
                str(out_png),
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        results.append(
            {
                "stage": name,
                "timestamp_seconds": ts,
                "path": str(out_png),
                "size_bytes": out_png.stat().st_size,
            }
        )
    return results


def compute_stage_timestamps(
    video_capture: dict,
    interactive_state: dict,
) -> list[tuple[str, float]]:
    """Derive trimmed-video timestamps for all 6 boot/navigation verification keyframes."""
    started_unix = float(video_capture["started_unix"])
    stopped_unix = float(video_capture["stopped_unix"])
    trim_start = float(video_capture["trim_start_seconds"])
    trim_origin = started_unix + trim_start
    taps = list(interactive_state.get("taps") or ())

    def _find_tap(prefix: str, fallback_idx: int) -> dict | None:
        for row in taps:
            if str(row.get("step") or "").startswith(prefix):
                return row
        return taps[fallback_idx] if fallback_idx < len(taps) else None

    tap_settings = _find_tap("Settings", 0)
    tap_general = _find_tap("General", 1)
    tap_back = _find_tap("Back-to-Settings", 2)
    tap_home = _find_tap("Back-to-Home", 3)

    home_t = (float(tap_settings["down_unix"]) - 0.5 - trim_origin) if tap_settings else 35.0
    settings_t = (float(tap_general["down_unix"]) - 0.5 - trim_origin) if tap_general else (home_t + 8.0)
    general_t = (float(tap_back["down_unix"]) - 0.5 - trim_origin) if tap_back else (settings_t + 5.0)
    back_settings_t = (float(tap_home["down_unix"]) - 0.5 - trim_origin) if tap_home else (general_t + 5.0)
    back_home_info = interactive_state.get("back_to_home") or {}
    if isinstance(back_home_info.get("matched_unix"), (int, float)):
        raw_end = min(
            stopped_unix - 0.15,
            max(float(back_home_info["matched_unix"]) + 0.5, stopped_unix - 0.35),
        )
    else:
        raw_end = stopped_unix - 0.35
    back_home_t = raw_end - trim_origin
    return [
        ("kf01-apple-logo", 0.5),
        ("kf02-home", home_t),
        ("kf03-settings", settings_t),
        ("kf04-general", general_t),
        ("kf05-back-to-settings", back_settings_t),
        ("kf06-back-to-home", back_home_t),
    ]


def main() -> None:
    from tools import run_metal_boot_trace as trace

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", type=Path, default=Path("/mnt/DATA/xsim-linux-cache/wave6_19-tree"))
    parser.add_argument(
        "--build",
        type=Path,
        default=Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_19/b-fix"),
    )
    parser.add_argument(
        "--step2-build",
        type=Path,
        default=Path("/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_10"),
    )
    parser.add_argument(
        "--dyld-shared-cache-dir",
        type=Path,
        default=Path("/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp"),
    )
    parser.add_argument("--evidence-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument(
        "--host-kit",
        type=Path,
        default=None,
        help="Frozen host-kit with Home button support (defaults to DEFAULT_HOST_KIT when present)",
    )
    parser.add_argument("--record-video", type=Path, default=None)
    parser.add_argument("--container", default=trace.DEFAULT_CONTAINER)
    parser.add_argument(
        "--vk-icd",
        default=(
            DEFAULT_NVIDIA_VK_ICD
            if Path(DEFAULT_NVIDIA_VK_ICD).is_file()
            else trace.DEFAULT_VK_ICD
        ),
    )
    parser.add_argument("--pre-tap-wait", type=float, default=2.5)
    parser.add_argument("--settings-hold", type=float, default=2.0)
    parser.add_argument("--general-hold", type=float, default=2.5)
    parser.add_argument("--back-hold", type=float, default=2.0)
    parser.add_argument("--home-end-hold", type=float, default=6.5)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--no-reuse-tree", action="store_false", dest="reuse_tree")
    parser.set_defaults(reuse_tree=True)
    args = parser.parse_args()

    resolved_host_kit = (
        args.host_kit
        if args.host_kit is not None
        else (DEFAULT_HOST_KIT if (DEFAULT_HOST_KIT / "snapshot.json").is_file() else None)
    )
    record_video = args.record_video or (args.evidence_dir / DEFAULT_VIDEO_NAME)
    summary = trace.run_boot_trace(
        tree=args.tree,
        build=args.build,
        step2_build=args.step2_build,
        evidence_dir=args.evidence_dir,
        container=args.container,
        clean=args.clean,
        reuse_tree=args.reuse_tree,
        enable_backboardd_metal=True,
        enable_vulkan_host=True,
        vk_icd=args.vk_icd,
        enable_dumps=False,
        tap_settings=True,
        stage_widgets=True,
        stage_wallpaper=True,
        metal_fast=True,
        quiet_os_log=True,
        adaptive_general=True,
        pre_tap_wait=args.pre_tap_wait,
        settings_hold_seconds=args.settings_hold,
        general_hold_seconds=args.general_hold,
        return_to_home=True,
        back_hold_seconds=args.back_hold,
        home_end_hold_seconds=args.home_end_hold,
        record_video=record_video,
        host_kit=resolved_host_kit,
        dyld_shared_cache_dir=args.dyld_shared_cache_dir,
    )

    vc = json.loads((args.evidence_dir / "video-capture.json").read_text())
    iset = json.loads((args.evidence_dir / "interactive-settings.json").read_text())
    stages = compute_stage_timestamps(vc, iset)
    keyframes = extract_keyframes(record_video, args.evidence_dir / "video-keyframes", stages)
    video_summary = {
        "video_capture": vc,
        "interactive_passed": bool(iset.get("passed")),
        "back_to_settings": iset.get("back_to_settings"),
        "back_to_home": iset.get("back_to_home"),
        "keyframes": keyframes,
        "boot_ready": bool(summary.get("ready")),
    }
    (args.evidence_dir / "video-summary.json").write_text(json.dumps(video_summary, indent=2) + "\n")
    print(json.dumps(video_summary, indent=2))


if __name__ == "__main__":
    main()
