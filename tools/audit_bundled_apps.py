#!/usr/bin/env python3
"""Audit user-facing bundled iOS 26.5 Simulator apps end-to-end on NVIDIA Vulkan."""

from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Callable

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools import record_step6_video
from tools import run_metal_boot_trace as trace

DEFAULT_TREE = Path("/mnt/DATA/xsim-linux-cache/wave6_19-apps-tree")
DEFAULT_BUILD = Path("/mnt/DATA/xsim-linux-cache/metal-dserver-step6-wave6_19/b-fix")
DEFAULT_STEP2_BUILD = Path("/mnt/DATA/xsim-linux-cache/metal-step2-build-wave6_24")
DEFAULT_HOST_KIT = record_step6_video.DEFAULT_HOST_KIT
DEFAULT_DYLD_SHARED_CACHE_DIR = Path("/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp")
DEFAULT_VK_ICD = (
    record_step6_video.DEFAULT_NVIDIA_VK_ICD
    if Path(record_step6_video.DEFAULT_NVIDIA_VK_ICD).is_file()
    else trace.DEFAULT_VK_ICD
)
DEFAULT_EVIDENCE_DIR = ROOT / ".cache/evidence/metal/20261206-apps-audit"


@dataclass(frozen=True)
class BundledAppSpec:
    """Metadata and SpringBoard layout coordinates for one user-facing bundled app."""

    slug: str
    name: str
    bundle_id: str
    page: int
    grid: tuple[float, float]
    ocr_label: str | None
    folder: str | None = None
    folder_grid: tuple[float, float] | None = None
    ocr_crop_y: tuple[float, float] = (0.05, 0.85)


# Ordered to match /mnt/DATA/xsim-linux-cache/wave6_19-tree IconState.plist and Dock.
BUNDLED_APPS: tuple[BundledAppSpec, ...] = (
    # Page 1: rows 3-4 + Dock (rows 1-2 hold Maps & Calendar/Smart-Stack widgets).
    BundledAppSpec("calendar", "Calendar", "com.apple.mobilecal", 1, (0.152, 0.349), "Calendar", ocr_crop_y=(0.28, 0.43)),
    BundledAppSpec("photos", "Photos", "com.apple.mobileslideshow", 1, (0.384, 0.349), "Photos", ocr_crop_y=(0.28, 0.43)),
    BundledAppSpec("reminders", "Reminders", "com.apple.reminders", 1, (0.616, 0.349), "Reminders", ocr_crop_y=(0.28, 0.43)),
    BundledAppSpec("news", "News", "com.apple.news", 1, (0.848, 0.349), "News", ocr_crop_y=(0.28, 0.43)),
    BundledAppSpec("maps", "Maps", "com.apple.Maps", 1, (0.152, 0.465), "Maps", ocr_crop_y=(0.38, 0.58)),
    BundledAppSpec("health", "Health", "com.apple.Health", 1, (0.384, 0.465), "Health", ocr_crop_y=(0.38, 0.58)),
    BundledAppSpec("wallet", "Wallet", "com.apple.Passbook", 1, (0.616, 0.465), "Wallet", ocr_crop_y=(0.38, 0.58)),
    BundledAppSpec("settings", "Settings", "com.apple.Preferences", 1, (0.848, 0.465), "Settings", ocr_crop_y=(0.38, 0.58)),
    BundledAppSpec("safari", "Safari", "com.apple.mobilesafari", 1, (0.384, 0.915), None),
    BundledAppSpec("messages", "Messages", "com.apple.MobileSMS", 1, (0.616, 0.915), None),
    # Page 2: rows 1-2 + Utilities folder.
    BundledAppSpec("fitness", "Fitness", "com.apple.Fitness", 2, (0.152, 0.117), "Fitness", ocr_crop_y=(0.06, 0.21)),
    BundledAppSpec("watch", "Watch", "com.apple.Bridge", 2, (0.384, 0.117), "Watch", ocr_crop_y=(0.06, 0.21)),
    BundledAppSpec("contacts", "Contacts", "com.apple.MobileAddressBook", 2, (0.616, 0.117), "Contacts", ocr_crop_y=(0.06, 0.21)),
    BundledAppSpec("files", "Files", "com.apple.DocumentsApp", 2, (0.848, 0.117), "Files", ocr_crop_y=(0.06, 0.21)),
    BundledAppSpec("preview", "Preview", "com.apple.Preview", 2, (0.152, 0.233), "Preview", ocr_crop_y=(0.18, 0.34)),
    BundledAppSpec(
        "shortcuts",
        "Shortcuts",
        "com.apple.shortcuts",
        2,
        (0.280, 0.350),
        "Shortcuts",
        folder="Utilities",
        folder_grid=(0.384, 0.233),
        ocr_crop_y=(0.25, 0.72),
    ),
    BundledAppSpec(
        "passwords",
        "Passwords",
        "com.apple.Passwords",
        2,
        (0.500, 0.350),
        "Passwords",
        folder="Utilities",
        folder_grid=(0.384, 0.233),
        ocr_crop_y=(0.25, 0.72),
    ),
)

_APPS_BY_SLUG: dict[str, BundledAppSpec] = {spec.slug: spec for spec in BUNDLED_APPS}

_DSERVER_TS_RE = re.compile(r"^\[(\d+(?:\.\d+)?)\]")
_LAUNCHD_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}\.\d+)")
_FAILED_LOOKUP_RE = re.compile(r"failed lookup:\s+name\s*=\s*([^,\s]+),\s*requestor\s*=\s*([^,\s]+)")
_SPAWNED_RE = re.compile(r"Successfully spawned (\S+\[\d+\])")
_CRASH_SIGNAL_TOKENS = ("SIGSEGV", "SIGILL", "SIGABRT", "SIGBUS", "SIGFPE", "SIGTRAP")


def select_app_specs(batch: str = "all", apps_csv: str | None = None) -> list[BundledAppSpec]:
    """Select ordered BundledAppSpec items for a batch name or comma-separated slug list."""
    if apps_csv:
        selected: list[BundledAppSpec] = []
        for raw in apps_csv.split(","):
            slug = raw.strip().lower()
            if not slug:
                continue
            if slug not in _APPS_BY_SLUG:
                known = ", ".join(sorted(_APPS_BY_SLUG))
                raise ValueError(f"Unknown app slug {slug!r}; expected one of: {known}")
            selected.append(_APPS_BY_SLUG[slug])
        if not selected:
            raise ValueError("--apps produced an empty selection")
        return selected
    if batch == "page1":
        return [spec for spec in BUNDLED_APPS if spec.page == 1]
    if batch == "page2":
        return [spec for spec in BUNDLED_APPS if spec.page == 2]
    if batch == "all":
        return list(BUNDLED_APPS)
    raise ValueError(f"Unsupported batch {batch!r}; expected 'page1', 'page2', or 'all'")


def _metrics_from_rgb_array(arr) -> dict[str, float | int]:
    """Compute image health metrics from a decoded HxWx3 uint8 RGB array."""
    import numpy as np

    h, w = arr.shape[:2]
    luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
    nonblack = (arr.max(axis=2) >= 20)
    chroma = arr.max(axis=2).astype(np.int16) - arr.min(axis=2).astype(np.int16)
    sub = arr[::8, ::8].reshape(-1, 3)
    unique_colors = int(len(np.unique(sub, axis=0)))
    return {
        "width": int(w),
        "height": int(h),
        "mean_luma": round(float(luma.mean()), 2),
        "nonblack_frac": round(float(nonblack.mean()), 4),
        "color_pixels": int((chroma >= 30).sum()),
        "unique_colors_sample": unique_colors,
    }


def analyze_app_frame(
    frame_path: Path,
    size: tuple[int, int] = (48, 96),
) -> tuple[object, dict[str, float | int]]:
    """Decode a PNG frame once and return `(downsampled_thumb, health_metrics)`."""
    from PIL import Image
    import numpy as np

    resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    with Image.open(frame_path) as raw:
        rgb = raw.convert("RGB")
        arr = np.asarray(rgb, dtype=np.uint8)
        thumb = np.asarray(rgb.resize(size, resample=resample), dtype=np.float32)
    return thumb, _metrics_from_rgb_array(arr)


def compute_frame_thumb(frame_path: Path, size: tuple[int, int] = (48, 96)):
    """Return a downsampled float32 RGB thumbnail array for fast frame delta checks."""
    from PIL import Image
    import numpy as np

    resample = getattr(getattr(Image, "Resampling", Image), "BILINEAR")
    with Image.open(frame_path) as raw:
        thumb = raw.convert("RGB").resize(size, resample=resample)
        return np.asarray(thumb, dtype=np.float32)


def compute_frame_mad(thumb_a, thumb_b) -> float:
    """Compute mean absolute channel difference (0..255) between two thumbnails."""
    import numpy as np

    return float(np.abs(np.asarray(thumb_a, dtype=np.float32) - np.asarray(thumb_b, dtype=np.float32)).mean())


def inspect_app_frame(frame_path: Path) -> dict[str, float | int]:
    """Measure basic pixel health metrics (brightness, non-black coverage, color diversity)."""
    from PIL import Image
    import numpy as np

    with Image.open(frame_path) as raw:
        arr = np.asarray(raw.convert("RGB"), dtype=np.uint8)
    return _metrics_from_rgb_array(arr)


def _is_rich_dark_ui(metrics: dict[str, float | int]) -> bool:
    """Return True when a dark-mode frame has rendered UI structure/color."""
    nonblack = float(metrics.get("nonblack_frac", 0.0))
    color_pixels = int(metrics.get("color_pixels", 0))
    unique_colors = int(metrics.get("unique_colors_sample", 0))
    return nonblack >= 0.02 and (color_pixels >= 500 or unique_colors >= 64)


def _is_blank_launch_splash(metrics: dict[str, float | int]) -> bool:
    """Return True for blank/dark or near-empty monochrome launch splash frames."""
    if not metrics:
        return True
    mean_luma = float(metrics.get("mean_luma", 0.0))
    nonblack = float(metrics.get("nonblack_frac", 0.0))
    color_pixels = int(metrics.get("color_pixels", 0))
    unique_colors = int(metrics.get("unique_colors_sample", 0))
    if _is_rich_dark_ui(metrics):
        return False
    if mean_luma < 8.0 or nonblack < 0.05:
        return True
    if mean_luma < 45.0 and color_pixels < 500 and unique_colors <= 16:
        return True
    if unique_colors <= 4 and color_pixels < 200:
        return True
    return False


def _is_app_frame_opened(mad: float, metrics: dict[str, float | int]) -> bool:
    """Return True if a frame differs from Home and shows bright or dark-mode UI content."""
    if mad <= 10.0 or not metrics:
        return False
    if float(metrics.get("mean_luma", 0.0)) >= 8.0:
        return True
    return _is_rich_dark_ui(metrics)


_WHATS_NEW_RE = re.compile(r"\bwhat\W{0,3}s\s+new\b")


def _detect_whats_new_continue_target(frame_path: Path, open_ocr: list[str]) -> dict | None:
    """Detect the bottom blue Continue pill on a 'What's New' splash sheet."""
    from PIL import Image
    import numpy as np

    text = " ".join(open_ocr).lower()
    if not _WHATS_NEW_RE.search(text):
        return None
    with Image.open(frame_path) as raw:
        arr = np.asarray(raw.convert("RGB"), dtype=np.uint8)
    h, w = arr.shape[:2]
    y0 = int(h * 0.80)
    band = arr[y0:, :, :]
    blue = (band[:, :, 2] > 180) & (band[:, :, 0] < 80) & (band[:, :, 1] > 80)
    band_ys, xs = np.where(blue)
    if len(xs) < max(50, int(0.005 * w * h)):
        return None
    ys = band_ys + y0
    mid_x = float(xs.min() + xs.max()) / (2.0 * w)
    mid_y = float(ys.min() + ys.max()) / (2.0 * h)
    return record_step6_video.norm_to_qt_point(mid_x, mid_y)


def _load_ocr_tsv_lines(
    frame_path: Path, *, crop_y_frac: tuple[float, float]
) -> tuple[int, int, list[list[dict]]]:
    """Load OCR TSV word boxes in a vertical band grouped into sorted text lines."""
    from PIL import Image

    try:
        rows = trace._ocr_tsv_rows(frame_path, crop_y_frac=crop_y_frac)
        with Image.open(frame_path) as raw:
            w, h = raw.size
    except Exception:
        return 0, 0, []
    if w <= 0 or h <= 0:
        return 0, 0, []

    lines: dict[tuple[str, str, str], list[dict]] = {}
    for row in rows:
        word = (row.get("text") or "").strip().lower()
        if not word:
            continue
        try:
            x = int(row["left"])
            y = int(row["top"])
            bw = int(row["width"])
            bh = int(row["height"])
        except (KeyError, TypeError, ValueError):
            continue
        if bw <= 0 or bh <= 0:
            continue
        key = (row.get("block_num", ""), row.get("par_num", ""), row.get("line_num", ""))
        lines.setdefault(key, []).append({"word": word, "x0": x, "y0": y, "x1": x + bw, "y1": y + bh})
    return w, h, [sorted(items, key=lambda it: it["x0"]) for items in lines.values()]


def _detect_location_permission_target(frame_path: Path, open_ocr: list[str]) -> dict | None:
    """Detect 'Allow While Using App' or 'Allow Once' button on a location permission sheet."""
    joined = " ".join(open_ocr).lower()
    if "allow" not in joined or ("location" not in joined and "maps" not in joined):
        return None

    w, h, line_groups = _load_ocr_tsv_lines(frame_path, crop_y_frac=(0.35, 0.88))
    if w <= 0 or h <= 0:
        return None

    best: tuple[int, float, float] | None = None
    for items in line_groups:
        line_text = " ".join(it["word"] for it in items)
        if "don't" in line_text or "dont" in line_text:
            continue
        prio: int | None = None
        if "while" in line_text and ("using" in line_text or "allow" in line_text or "app" in line_text):
            prio = 0
        elif "allow" in line_text and "once" in line_text:
            prio = 1
        elif any(it["word"] in ("while", "using") for it in items):
            prio = 2
        elif any(it["word"] == "once" for it in items):
            prio = 3
        if prio is None:
            continue
        mid_x = (min(it["x0"] for it in items) + max(it["x1"] for it in items)) / (2.0 * w)
        mid_y = (min(it["y0"] for it in items) + max(it["y1"] for it in items)) / (2.0 * h)
        if not (0.20 <= mid_x <= 0.80 and 0.35 <= mid_y <= 0.88):
            continue
        if best is None or prio < best[0]:
            best = (prio, mid_x, mid_y)
    if best is None:
        return None
    return record_step6_video.norm_to_qt_point(best[1], best[2])


def _detect_not_now_target(frame_path: Path, open_ocr: list[str]) -> dict | None:
    """Detect a bottom 'Not Now' button on an onboarding sheet (e.g. Maps ETA notifications)."""
    joined = " ".join(open_ocr).lower()
    if "notified" not in joined and "notifications" not in joined and not ("not" in joined and "now" in joined):
        return None

    for crop_y in ((0.75, 0.98), (0.0, 1.0)):
        w, h, line_groups = _load_ocr_tsv_lines(frame_path, crop_y_frac=crop_y)
        if w <= 0 or h <= 0:
            continue

        for items in line_groups:
            words = [it["word"].strip(".,!?:;\"'") for it in items]
            line_text = " ".join(words)
            if ("not" in words and "now" in words) or "not now" in line_text:
                if "enable" in words or "notifications" in words:
                    continue
                mid_x = (min(it["x0"] for it in items) + max(it["x1"] for it in items)) / (2.0 * w)
                mid_y = (min(it["y0"] for it in items) + max(it["y1"] for it in items)) / (2.0 * h)
                if 0.25 <= mid_x <= 0.75 and 0.80 <= mid_y <= 0.98:
                    return record_step6_video.norm_to_qt_point(mid_x, mid_y)
    return None


def _detect_widget_location_alert_target(frame_path: Path, ocr_words: list[str]) -> dict | None:
    """Detect the right-side 'Allow' button on 'Allow widgets from <App> to use your location?'."""
    joined = " ".join(ocr_words).lower()
    if "allow" not in joined or "widgets" not in joined or "location" not in joined:
        return None

    w, h, line_groups = _load_ocr_tsv_lines(frame_path, crop_y_frac=(0.45, 0.72))
    if w <= 0 or h <= 0:
        return None

    gap_px = 0.08 * w
    for items in line_groups:
        clusters: list[list[dict]] = []
        for it in items:
            if not clusters or (it["x0"] - clusters[-1][-1]["x1"]) > gap_px:
                clusters.append([it])
            else:
                clusters[-1].append(it)
        for cluster in clusters:
            cwords = [it["word"].strip(".,!?:;\"'“”") for it in cluster]
            ctext = " ".join(cwords)
            if any(bad in ctext for bad in ("don't", "dont", "widgets", "location", "from")):
                continue
            if "allow" not in cwords:
                continue
            mid_x = (min(it["x0"] for it in cluster) + max(it["x1"] for it in cluster)) / (2.0 * w)
            mid_y = (min(it["y0"] for it in cluster) + max(it["y1"] for it in cluster)) / (2.0 * h)
            if 0.50 <= mid_x <= 0.88 and 0.50 <= mid_y <= 0.70:
                return record_step6_video.norm_to_qt_point(mid_x, mid_y)
    return None


def resolve_icon_tap_target(
    frame_path: Path,
    label: str | None,
    grid: tuple[float, float],
    *,
    crop_y_frac: tuple[float, float] = (0.05, 0.85),
    tolerance: tuple[float, float] = (0.09, 0.08),
) -> tuple[dict, str]:
    """Locate an icon via OCR near expected grid coordinates, falling back to fixed grid."""
    if label:
        for white_mask in (False, True):
            try:
                cand = trace.find_tap_target_point(
                    frame_path,
                    label,
                    mode="icon",
                    prefer_white_mask=white_mask,
                    crop_y_frac=crop_y_frac,
                )
            except Exception:
                cand = None
            if cand is not None:
                nx, ny = cand["normalized"]
                if abs(nx - grid[0]) <= tolerance[0] and abs(ny - grid[1]) <= tolerance[1]:
                    return cand, "ocr"
    return record_step6_video.norm_to_qt_point(grid[0], grid[1]), "grid"


def _write_json_atomic(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2) + "\n")
    tmp.replace(path)


def _poll_latest_frame_since(
    tree: Path,
    manifest_path: Path,
    stop_event: threading.Event,
    *,
    since_unix: float,
    timeout: float,
    trigger_prefix: str,
    poll_interval: float = 0.5,
) -> tuple[Path | None, dict | None]:
    """Wait for any new manifest frame saved >= since_unix, returning the latest one."""
    deadline = time.monotonic() + timeout
    poll_idx = 0
    last_trigger = 0.0
    while not stop_event.is_set() and time.monotonic() < deadline:
        manifest_stat = trace._manifest_stat_key(manifest_path)
        now = time.monotonic()
        if (now - last_trigger) >= poll_interval:
            poll_idx += 1
            (tree / "input-frame-trigger").write_text(f"{trigger_prefix}-{poll_idx}")
            last_trigger = now
        rows = [
            row
            for row in trace._read_manifest_frames(tree)
            if float(row.get("saved_unix", 0.0) or 0.0) >= since_unix
            and row.get("file")
            and (tree / "frames" / row["file"]).is_file()
        ]
        if rows:
            last_row = rows[-1]
            return tree / "frames" / last_row["file"], last_row
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if trace._wait_for_manifest_change(
            manifest_path,
            manifest_stat,
            stop_event,
            timeout=min(poll_interval, remaining),
            poll_interval=0.05,
        ):
            break
    return None, None


def _capture_stable_frame(
    tree: Path,
    manifest_path: Path,
    stop_event: threading.Event,
    *,
    wait_seconds: float,
    trigger_label: str,
) -> tuple[Path | None, dict | None]:
    """Wait wait_seconds, trigger a fresh frame read, and return the latest captured frame."""
    if wait_seconds > 0 and stop_event.wait(wait_seconds):
        return None, None
    since = time.time() - 0.1
    (tree / "input-frame-trigger").write_text(trigger_label)
    fpath, row = _poll_latest_frame_since(
        tree,
        manifest_path,
        stop_event,
        since_unix=since,
        timeout=2.5,
        trigger_prefix=trigger_label,
        poll_interval=0.45,
    )
    if fpath is not None:
        return fpath, row
    rows = [
        r
        for r in trace._read_manifest_frames(tree)
        if r.get("file") and (tree / "frames" / r["file"]).is_file()
    ]
    if rows:
        return tree / "frames" / rows[-1]["file"], rows[-1]
    return None, None


def _normalize_fd_target(target: str) -> tuple[str, str]:
    """Classify one Linux /proc/<pid>/fd symlink target into (category, summary_label)."""
    if target.startswith("socket:"):
        return "socket", "socket"
    if target.startswith("pipe:"):
        return "pipe", "pipe"
    if target.startswith("/memfd:") or target.startswith("memfd:"):
        label = target.lstrip("/").split(" ", 1)[0]
        return "memfd", label
    if target.startswith("anon_inode:"):
        return "anon_inode", target
    parts = [p for p in target.split("/") if p]
    if len(parts) >= 2 and parts[-1]:
        return "file", f".../{parts[-2]}/{parts[-1]}"
    return "file", target or "(empty)"


def categorize_fd_targets(targets: list[str]) -> dict:
    """Summarize Linux /proc/<pid>/fd symlink targets into category counts and top labels."""
    cat_counts: Counter[str] = Counter()
    label_counts: Counter[str] = Counter()
    for raw in targets:
        cat, label = _normalize_fd_target(str(raw))
        cat_counts[cat] += 1
        label_counts[label] += 1
    return {
        "total": len(targets),
        "counts": {
            "socket": cat_counts.get("socket", 0),
            "memfd": cat_counts.get("memfd", 0),
            "anon_inode": cat_counts.get("anon_inode", 0),
            "pipe": cat_counts.get("pipe", 0),
            "file": cat_counts.get("file", 0),
        },
        "top_targets": [
            {"target": label, "count": cnt}
            for label, cnt in label_counts.most_common(6)
        ],
    }


_PROC_FD_SCRIPT = r"""
import json, os, re
out = []
self_pid = os.getpid()
for entry in os.listdir("/proc"):
    if not entry.isdigit():
        continue
    pid = int(entry)
    if pid == self_pid:
        continue
    try:
        cmdline = open(f"/proc/{pid}/cmdline", "rb").read()
    except OSError:
        continue
    argv0 = cmdline.split(b"\x00", 1)[0]
    if not (argv0.endswith(b"/SpringBoard.app/SpringBoard") or argv0 == b"SpringBoard.app/SpringBoard"):
        continue
    soft = hard = None
    try:
        for line in open(f"/proc/{pid}/limits"):
            if line.startswith("Max open files"):
                m = re.findall(r"\S+", line[len("Max open files"):])
                if len(m) >= 2:
                    soft = -1 if m[0] == "unlimited" else int(m[0])
                    hard = -1 if m[1] == "unlimited" else int(m[1])
                break
    except OSError:
        pass
    try:
        thread_count = len(os.listdir(f"/proc/{pid}/task"))
    except OSError:
        thread_count = None
    targets = []
    try:
        for fd in os.listdir(f"/proc/{pid}/fd"):
            try:
                targets.append(os.readlink(f"/proc/{pid}/fd/{fd}"))
            except OSError:
                targets.append("unreadable")
    except OSError:
        pass
    out.append({
        "pid": pid,
        "soft_limit": soft,
        "hard_limit": hard,
        "thread_count": thread_count,
        "targets": targets,
    })
print(json.dumps(out))
"""


def sample_springboard_fds(container: str) -> dict | None:
    """Inspect live SpringBoard /proc/<pid>/fd and limits inside container."""
    try:
        res = subprocess.run(
            ["docker", "exec", "--user", "root", container, "python3", "-c", _PROC_FD_SCRIPT],
            capture_output=True,
            text=True,
            timeout=8,
            check=True,
        )
        rows = json.loads(res.stdout or "[]")
    except Exception:
        return None
    if not rows:
        return None
    best = max(rows, key=lambda r: len(r.get("targets") or ()))
    summary = categorize_fd_targets(list(best.get("targets") or ()))
    return {
        "sampled_unix": time.time(),
        "pid": best.get("pid"),
        "soft_limit": best.get("soft_limit"),
        "hard_limit": best.get("hard_limit"),
        "thread_count": best.get("thread_count"),
        "fd_count": summary["total"],
        "counts": summary["counts"],
        "top_targets": summary["top_targets"],
    }


def _wait_for_home_ready(
    tree: Path,
    manifest_path: Path,
    stop_event: threading.Event,
    state: dict,
    flush: Callable[[], None],
    *,
    home_timeout: float = 360.0,
    stabilize_seconds: float = 8.0,
    wait_home_visuals: float = 35.0,
) -> tuple[str | None, Path | None]:
    """Wait for the faded-in full-color SpringBoard Page 1 Home Screen."""
    started = time.monotonic()
    seen_frames: set[tuple[object, str]] = set()
    seen_shas: set[str] = set()
    best_frame: Path | None = None
    best_color_px = 0
    best_visuals: dict | None = None
    first_home_at: float | None = None
    display: str | None = None
    fallback_wait = wait_home_visuals if wait_home_visuals > 0.0 else stabilize_seconds
    ocr_token = trace._OCR_TSV_CACHE_VAR.set({})
    try:
        while not stop_event.is_set() and (time.monotonic() - started) < home_timeout:
            manifest_stat = trace._manifest_stat_key(manifest_path)
            vc_path = tree / "viewer-command.json"
            if vc_path.is_file():
                try:
                    display = json.loads(vc_path.read_text()).get("DISPLAY")
                except json.JSONDecodeError:
                    display = None
            frames = trace._read_manifest_frames(tree)
            if display and frames:
                for row in reversed(frames):
                    fname = row.get("file")
                    frame_key = (row.get("sequence"), fname)
                    if not fname or frame_key in seen_frames:
                        continue
                    fpath = tree / "frames" / fname
                    if not fpath.is_file():
                        continue
                    seen_frames.add(frame_key)
                    p_sha = row.get("payload_sha256")
                    if isinstance(p_sha, str) and p_sha and p_sha in seen_shas:
                        continue
                    color_px, faded_in = trace._inspect_home_frame(fpath)
                    if isinstance(p_sha, str) and p_sha:
                        seen_shas.add(p_sha)
                    if color_px > state["home_color_pixels"]:
                        state["home_color_pixels"] = color_px
                    if color_px < 10000 or not faded_in:
                        continue
                    cand = trace.find_tap_target_point(
                        fpath,
                        "Settings",
                        mode="icon",
                        prefer_white_mask=color_px < 300_000,
                        crop_y_frac=(0.38, 0.58),
                    )
                    if cand is None:
                        continue
                    if first_home_at is None:
                        first_home_at = time.monotonic()
                    vis = trace.check_home_visuals_ready(fpath)
                    prev_ready = bool((best_visuals or {}).get("ready"))
                    cur_ready = bool(vis.get("ready"))
                    if (cur_ready and not prev_ready) or (cur_ready == prev_ready and color_px >= best_color_px):
                        best_frame = fpath
                        best_color_px = max(best_color_px, color_px)
                        best_visuals = vis
                        state["display"] = display
                        state["home_frame"] = str(fpath)
                        state["home_color_pixels"] = best_color_px
                        state["home_visuals_ready"] = vis
                    if cur_ready and color_px >= 500_000:
                        if (time.monotonic() - first_home_at) >= 1.5:
                            flush()
                            return display, best_frame
                    break
            if (
                best_frame is not None
                and first_home_at is not None
                and (time.monotonic() - first_home_at) >= fallback_wait
            ):
                flush()
                return display, best_frame
            wait_cap = 2.0
            if first_home_at is not None:
                wait_cap = min(wait_cap, max(0.05, fallback_wait - (time.monotonic() - first_home_at)))
            if trace._wait_for_manifest_change(
                manifest_path,
                manifest_stat,
                stop_event,
                timeout=wait_cap,
                poll_interval=0.05,
            ):
                break
        if best_frame is not None and display:
            flush()
            return display, best_frame
        return display, None
    finally:
        trace._OCR_TSV_CACHE_VAR.reset(ocr_token)


def _prepare_qt_input_window(
    tree: Path,
    display: str,
    step_name: str,
) -> tuple[dict[str, str], str, str, Path]:
    """Focus and pin the Qt viewer window, save pre-input screenshot, and pulse frame trigger."""
    record_step6_video.validate_private_display(display)
    env = dict(os.environ, DISPLAY=display)
    wid = record_step6_video._find_viewer_window(display)
    subprocess.run(["xdotool", "windowfocus", "--sync", wid], env=env, check=True)
    geom_text = record_step6_video._pin_viewer_geometry(wid, display)
    before_png = Path(tree) / f"input-before-{step_name}.png"
    subprocess.run(
        ["import", "-window", wid, "-quality", "10", str(before_png)],
        env=env,
        check=True,
    )
    (Path(tree) / "input-frame-trigger").write_text(step_name)
    return env, wid, geom_text, before_png


def _send_qt_text(
    tree: Path,
    display: str,
    text: str,
    step_name: str,
    *,
    submit_return: bool = True,
    char_delay_ms: int = 40,
) -> dict:
    """Capture a pre-text screenshot and type URL/text characters into the focused Qt viewer."""
    if not text:
        raise ValueError("text must be non-empty")
    env, wid, geom_text, before_png = _prepare_qt_input_window(tree, display, step_name)
    down_unix = time.time()
    subprocess.run(
        ["xdotool", "type", "--clearmodifiers", "--delay", str(max(1, int(char_delay_ms))), "--", text],
        env=env,
        check=True,
    )
    if submit_return:
        time.sleep(0.15)
        subprocess.run(
            ["xdotool", "key", "--clearmodifiers", "--delay", "60", "Return"],
            env=env,
            check=True,
        )
    up_unix = time.time()
    return {
        "step": step_name,
        "kind": "text",
        "display": display,
        "window_id": wid,
        "window_geometry": geom_text,
        "before_png": str(before_png),
        "text": text,
        "submit_return": submit_return,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


def _send_qt_key(
    tree: Path,
    display: str,
    key_name: str,
    step_name: str,
    *,
    delay_ms: int = 80,
) -> dict:
    """Capture a pre-key screenshot and send a single key press to the focused Qt viewer."""
    if not key_name:
        raise ValueError("key_name must be non-empty")
    env, wid, geom_text, before_png = _prepare_qt_input_window(tree, display, step_name)
    down_unix = time.time()
    subprocess.run(
        ["xdotool", "key", "--clearmodifiers", "--delay", str(max(1, int(delay_ms))), key_name],
        env=env,
        check=True,
    )
    up_unix = time.time()
    return {
        "step": step_name,
        "kind": "key",
        "display": display,
        "window_id": wid,
        "window_geometry": geom_text,
        "before_png": str(before_png),
        "key": key_name,
        "down_unix": down_unix,
        "up_unix": up_unix,
    }


def _send_qt_return(tree: Path, display: str, step_name: str, *, delay_ms: int = 80) -> dict:
    """Send a Return key press to submit the active text field in the Qt viewer."""
    return _send_qt_key(tree, display, "Return", step_name, delay_ms=delay_ms)


def _tap_and_dismiss_modal(
    tree: Path,
    display: str,
    manifest_path: Path,
    stop_event: threading.Event,
    state: dict,
    *,
    source_frame: Path,
    backup_copy: Path,
    target: dict,
    tap_prefix: str,
    after_prefix: str,
    settle_prefix: str,
    settle_wait: float,
    mad_threshold: float,
    poll_timeout: float = 6.0,
) -> Path | None:
    """Tap a modal/onboarding button and wait until the screen changes and settles."""
    shutil.copy2(source_frame, backup_copy)
    modal_thumb = compute_frame_thumb(backup_copy)
    tap_ev = trace._send_qt_tap(tree, display, target, tap_prefix)
    state["taps"].append(tap_ev)
    matched, _, _ = trace._poll_manifest_predicate(
        tree,
        manifest_path,
        stop_event,
        since_unix=tap_ev["up_unix"],
        timeout=poll_timeout,
        trigger_prefix=after_prefix,
        predicate=lambda f: (
            {"dismissed": True}
            if compute_frame_mad(modal_thumb, compute_frame_thumb(f)) > mad_threshold
            else None
        ),
    )
    if matched is None:
        return None
    settled, _ = _capture_stable_frame(
        tree,
        manifest_path,
        stop_event,
        wait_seconds=settle_wait,
        trigger_label=settle_prefix,
    )
    final_frame = settled if (settled is not None and settled.is_file()) else matched
    return final_frame if final_frame.is_file() else None


def _tap_app_and_wait_open(
    tree: Path,
    display: str,
    manifest_path: Path,
    stop_event: threading.Event,
    state: dict,
    *,
    spec: BundledAppSpec,
    target: dict,
    target_src: str,
    base_thumb,
    app_wait: float,
    settle_after_open: float,
    tap_label: str,
) -> tuple[float, Path | None, float, dict[str, float | int]]:
    """Tap an app icon and wait for its non-blank opened frame to settle."""
    tap = trace._send_qt_tap(tree, display, target, tap_label)
    tap["target_source"] = target_src
    state["taps"].append(tap)
    tap_unix = float(tap["up_unix"])

    first_changed_at: float | None = None
    last_sha_change_at: float | None = None
    post_splash_at: float | None = None
    last_sha: str | None = None
    best_open_frame: Path | None = None
    best_open_mad = 0.0
    best_open_metrics: dict[str, float | int] = {}
    latest_metrics: dict[str, float | int] = {}
    saw_dark_splash = False
    seen_post_splash = False

    deadline = time.monotonic() + app_wait
    last_trigger = 0.0
    poll_idx = 0
    seen_files: set[str] = set()
    while not stop_event.is_set() and time.monotonic() < deadline:
        manifest_stat = trace._manifest_stat_key(manifest_path)
        now = time.monotonic()
        if (now - last_trigger) >= 0.55:
            poll_idx += 1
            (tree / "input-frame-trigger").write_text(f"{tap_label}-open-{poll_idx}")
            last_trigger = now
        for row in trace._read_manifest_frames(tree):
            fname = row.get("file")
            if not fname or fname in seen_files:
                continue
            if float(row.get("saved_unix", 0.0) or 0.0) < tap_unix:
                seen_files.add(fname)
                continue
            fpath = tree / "frames" / fname
            if not fpath.is_file():
                continue
            seen_files.add(fname)
            p_sha = str(row.get("payload_sha256") or "")
            if p_sha and p_sha == last_sha and best_open_frame is not None:
                continue
            if p_sha and p_sha != last_sha:
                last_sha = p_sha
                last_sha_change_at = time.monotonic()
            thumb, metrics = analyze_app_frame(fpath)
            mad = compute_frame_mad(base_thumb, thumb)
            latest_metrics = metrics
            is_blank = _is_blank_launch_splash(metrics)
            if mad > 10.0:
                if first_changed_at is None:
                    first_changed_at = time.monotonic()
                if is_blank:
                    saw_dark_splash = True
                    if not seen_post_splash:
                        best_open_frame = fpath
                        best_open_mad = mad
                        best_open_metrics = metrics
                else:
                    if saw_dark_splash and not seen_post_splash:
                        seen_post_splash = True
                        post_splash_at = time.monotonic()
                    best_open_frame = fpath
                    best_open_mad = mad
                    best_open_metrics = metrics
            elif best_open_frame is None:
                best_open_frame = fpath
                best_open_mad = mad
                best_open_metrics = metrics
        now = time.monotonic()
        latest_is_blank = bool(latest_metrics) and _is_blank_launch_splash(latest_metrics)
        dark_or_zooming = (
            latest_is_blank
            or (saw_dark_splash and not seen_post_splash)
            or float(latest_metrics.get("mean_luma", 0.0)) < 45.0
            or best_open_mad < 25.0
        )
        req_settle = (
            max(settle_after_open, min(max(settle_after_open, app_wait - 2.0), 13.0))
            if dark_or_zooming
            else settle_after_open
        )
        req_quiet = 2.2 if (dark_or_zooming or saw_dark_splash) else 1.8
        post_splash_ready = (
            not saw_dark_splash
            or (
                seen_post_splash
                and post_splash_at is not None
                and (now - post_splash_at) >= min(settle_after_open, 3.5)
            )
        )
        if (
            first_changed_at is not None
            and last_sha_change_at is not None
            and not latest_is_blank
            and post_splash_ready
            and (now - first_changed_at) >= req_settle
            and (now - last_sha_change_at) >= req_quiet
            and trace._manifest_stat_key(manifest_path) == manifest_stat
        ):
            break
        wait_cap = max(
            0.05,
            min(0.55, deadline - time.monotonic(), 0.55 - (time.monotonic() - last_trigger)),
        )
        if trace._wait_for_manifest_change(
            manifest_path,
            manifest_stat,
            stop_event,
            timeout=wait_cap,
            poll_interval=0.05,
        ):
            break

    return tap_unix, best_open_frame, best_open_mad, best_open_metrics


def _ensure_assistant_support_plist(tree: Path, container: str) -> list[str]:
    """Seed assistant preference plists to stop AFPreferences fallback loops on the UI main thread."""
    plists = (
        (
            "com.apple.assistant.support.plist",
            {
                "Assistant Enabled": False,
                "Dictation Enabled": False,
                "Dictation SLS Enabled": False,
                "Offline Dictation Status": {},
                "Session Language": "en-US",
            },
        ),
        (
            "com.apple.assistant.backedup.plist",
            {
                "Session Language": "en-US",
            },
        ),
    )
    written: list[str] = []
    pref_dirs = [tree / "device/data/Library/Preferences"]
    ui_prefs = tree / "ui-device/data/Library/Preferences"
    if ui_prefs.is_dir():
        pref_dirs.append(ui_prefs)
    for pref_dir in pref_dirs:
        for filename, payload in plists:
            path = pref_dir / filename
            trace._write_binary_plist_with_fallback(path, payload, container=container)
            written.append(str(path))
    return written


def make_bundled_apps_worker(
    specs: list[BundledAppSpec],
    *,
    app_wait: float = 35.0,
    settle_after_open: float = 7.5,
    scroll_settle: float = 2.0,
    home_timeout: float = 360.0,
    wait_home_visuals: float = 35.0,
    container: str = trace.DEFAULT_CONTAINER,
    safari_url: str | None = None,
    safari_wait: float = 20.0,
    maps_zoom_out: int = 0,
    safari_bt_on_stall: bool = False,
) -> Callable[[Path, threading.Event, Callable[[dict], None] | None], None]:
    """Create a custom_interactive_worker compatible with run_metal_boot_trace.run_boot_trace."""

    def _worker(
        tree: Path,
        stop_event: threading.Event,
        on_before_finish: Callable[[dict], None] | None = None,
    ) -> None:
        manifest_path = tree / "frames/manifest.jsonl"
        monitor_state_path = tree / "interactive-settings.json"
        audit_path = tree / "app-audit.json"
        apps_dir = tree / "apps"
        apps_dir.mkdir(parents=True, exist_ok=True)
        if any(spec.slug == "safari" for spec in specs):
            _ensure_assistant_support_plist(tree, container)

        state: dict = {
            "phase": "waiting_home",
            "mode": "audit_bundled_apps",
            "started_unix": time.time(),
            "display": None,
            "home_frame": None,
            "home_color_pixels": 0,
            "home_visuals_ready": None,
            "home_fd_snapshot": None,
            "passed": False,
            "error": None,
            "taps": [],
            "pages": {},
            "apps": [],
        }

        def flush() -> None:
            state["updated_unix"] = time.time()
            _write_json_atomic(monitor_state_path, state)
            _write_json_atomic(audit_path, state)

        flush()
        ocr_token = trace._OCR_TSV_CACHE_VAR.set({})
        try:
            display, home_p1_frame = _wait_for_home_ready(
                tree,
                manifest_path,
                stop_event,
                state,
                flush,
                home_timeout=home_timeout,
                wait_home_visuals=wait_home_visuals,
            )
            if home_p1_frame is None or not display:
                state["phase"] = "failed_home_timeout"
                state["error"] = "Full-color Home Screen did not appear before timeout"
                flush()
                return

            home_p1_copy = apps_dir / "home-page1.png"
            shutil.copy2(home_p1_frame, home_p1_copy)
            home_p1_thumb = compute_frame_thumb(home_p1_copy)
            state["pages"]["1"] = str(home_p1_copy)
            state["home_fd_snapshot"] = sample_springboard_fds(container)
            flush()

            home_p2_copy: Path | None = None
            home_p2_thumb = None
            util_copy: Path | None = None
            util_thumb = None
            current_home_page = 1
            current_folder: str | None = None

            def _ensure_page2() -> tuple[Path, object]:
                nonlocal home_p2_copy, home_p2_thumb, current_home_page
                p2_frame = None
                p2_thumb = None
                attempts = (
                    (16, 0.30, 1.8),
                    (20, 0.45, 2.2),
                    (22, 0.55, 2.2),
                    (22, 0.55, 2.5),
                    (24, 0.65, 2.5),
                )
                page2_reached = False
                last_mad = 0.0
                for attempt, (steps, duration_s, wait_seconds) in enumerate(attempts):
                    if attempt > 0 and stop_event.wait(1.0):
                        break
                    swipe = record_step6_video.send_qt_swipe(
                        tree,
                        display,
                        (0.88, 0.55),
                        (0.12, 0.55),
                        f"Home-to-Page2-swipe{'' if attempt == 0 else '-retry'}",
                        steps=steps,
                        duration_s=duration_s,
                    )
                    state["taps"].append(swipe)
                    p2_frame, _ = _capture_stable_frame(
                        tree,
                        manifest_path,
                        stop_event,
                        wait_seconds=wait_seconds,
                        trigger_label=f"Page2-settle-{attempt + 1}",
                    )
                    if p2_frame is None:
                        continue
                    p2_thumb = compute_frame_thumb(p2_frame)
                    last_mad = compute_frame_mad(home_p1_thumb, p2_thumb)
                    swipe["mad_from_home_p1"] = round(last_mad, 2)
                    if last_mad > 10.0:
                        page2_reached = True
                        break
                if not page2_reached and not stop_event.is_set():
                    raise RuntimeError(
                        f"Failed to swipe from Home Page 1 to Page 2 after {len(attempts)} attempts "
                        f"(last MAD={last_mad:.2f})"
                    )
                if p2_frame is None or p2_thumb is None:
                    raise RuntimeError("No frame available after swiping to Home Page 2")
                if home_p2_copy is None:
                    home_p2_copy = apps_dir / "home-page2.png"
                    shutil.copy2(p2_frame, home_p2_copy)
                    home_p2_thumb = compute_frame_thumb(home_p2_copy)
                    state["pages"]["2"] = str(home_p2_copy)
                current_home_page = 2
                return p2_frame, p2_thumb

            cur_home_frame = home_p1_copy
            cur_home_thumb = home_p1_thumb

            for spec in specs:
                if stop_event.is_set():
                    break

                if spec.page == 2 and current_home_page != 2:
                    cur_home_frame, cur_home_thumb = _ensure_page2()

                folder_tap_info: dict | None = None
                target_frame = cur_home_frame
                if spec.folder:
                    if current_folder == spec.folder:
                        target_frame = cur_home_frame
                    else:
                        folder_opened = False
                        for attempt in range(2):
                            folder_target, folder_src = resolve_icon_tap_target(
                                cur_home_frame,
                                spec.folder,
                                spec.folder_grid or spec.grid,
                                crop_y_frac=(0.18, 0.34),
                            )
                            tap_label = (
                                f"Folder-{spec.folder}"
                                if attempt == 0
                                else f"Folder-{spec.folder}-retry"
                            )
                            folder_tap_info = trace._send_qt_tap(tree, display, folder_target, tap_label)
                            folder_tap_info["target_source"] = folder_src
                            folder_tap_info["attempt"] = attempt + 1
                            state["taps"].append(folder_tap_info)
                            util_frame, _ = _capture_stable_frame(
                                tree,
                                manifest_path,
                                stop_event,
                                wait_seconds=4.0,
                                trigger_label=f"Folder-{spec.folder}-open-{attempt + 1}",
                            )
                            if util_frame is None:
                                continue
                            cand_thumb = compute_frame_thumb(util_frame)
                            folder_mad = compute_frame_mad(cur_home_thumb, cand_thumb)
                            folder_tap_info["mad_from_home"] = round(folder_mad, 2)
                            if folder_mad > 12.0:
                                target_frame = util_frame
                                if util_copy is None:
                                    util_copy = apps_dir / "utilities-folder.png"
                                    shutil.copy2(util_frame, util_copy)
                                    state["pages"]["utilities"] = str(util_copy)
                                util_thumb = cand_thumb
                                current_folder = spec.folder
                                folder_opened = True
                                break
                        if not folder_opened:
                            current_folder = None
                elif current_folder is not None and not stop_event.is_set():
                    close_btn = record_step6_video.send_qt_key_combo(
                        tree,
                        display,
                        [],
                        "Home",
                        f"Home-close-folder-{current_folder}",
                    )
                    state["taps"].append(close_btn)
                    close_frame, _, _ = trace._poll_manifest_predicate(
                        tree,
                        manifest_path,
                        stop_event,
                        since_unix=close_btn["up_unix"],
                        timeout=4.5,
                        trigger_prefix=f"Home-close-folder-{current_folder}",
                        predicate=lambda f: (
                            {"page": "p2"}
                            if home_p2_thumb is not None
                            and compute_frame_mad(home_p2_thumb, compute_frame_thumb(f)) < 15.0
                            else (
                                {"page": "p1"}
                                if compute_frame_mad(home_p1_thumb, compute_frame_thumb(f)) < 15.0
                                else None
                            )
                        ),
                    )
                    if close_frame is not None and close_frame.is_file():
                        cur_home_frame = apps_dir / f"home-after-folder-{spec.slug}.png"
                        shutil.copy2(close_frame, cur_home_frame)
                        cur_home_thumb = compute_frame_thumb(cur_home_frame)
                        target_frame = cur_home_frame
                    current_folder = None

                tolerance = (0.14, 0.12) if spec.folder else (0.09, 0.08)
                target, target_src = resolve_icon_tap_target(
                    target_frame,
                    spec.ocr_label,
                    spec.grid,
                    crop_y_frac=spec.ocr_crop_y,
                    tolerance=tolerance,
                )

                if not stop_event.is_set():
                    check_frame, _ = _capture_stable_frame(
                        tree,
                        manifest_path,
                        stop_event,
                        wait_seconds=0.3,
                        trigger_label=f"PreApp-{spec.slug}",
                    )
                    if check_frame is not None and check_frame.is_file():
                        try:
                            pre_ocr = trace._ocr_frame_words(check_frame)
                        except Exception:
                            pre_ocr = []
                        alert_target = _detect_widget_location_alert_target(check_frame, pre_ocr)
                        if alert_target is not None:
                            clean_home = _tap_and_dismiss_modal(
                                tree,
                                display,
                                manifest_path,
                                stop_event,
                                state,
                                source_frame=check_frame,
                                backup_copy=apps_dir / f"home-alert-before-{spec.slug}.png",
                                target=alert_target,
                                tap_prefix=f"Alert-before-{spec.slug}",
                                after_prefix=f"Alert-after-{spec.slug}",
                                settle_prefix=f"Alert-settle-{spec.slug}",
                                settle_wait=1.0,
                                mad_threshold=8.0,
                                poll_timeout=5.0,
                            )
                            if clean_home is not None:
                                cur_home_frame = apps_dir / f"home-after-alert-{spec.slug}.png"
                                shutil.copy2(clean_home, cur_home_frame)
                                cur_home_thumb = compute_frame_thumb(cur_home_frame)
                                target_frame = cur_home_frame

                base_thumb = util_thumb if (spec.folder and util_thumb is not None) else cur_home_thumb
                tap_unix, best_open_frame, best_open_mad, best_open_metrics = _tap_app_and_wait_open(
                    tree,
                    display,
                    manifest_path,
                    stop_event,
                    state,
                    spec=spec,
                    target=target,
                    target_src=target_src,
                    base_thumb=base_thumb,
                    app_wait=app_wait,
                    settle_after_open=settle_after_open,
                    tap_label=f"App-{spec.slug}",
                )

                open_copy = apps_dir / f"{spec.slug}-open.png"
                full_open_ocr: list[str] = []
                open_ocr: list[str] = []
                if best_open_frame is not None and best_open_frame.is_file():
                    shutil.copy2(best_open_frame, open_copy)
                    try:
                        full_open_ocr = trace._ocr_frame_words(open_copy)
                    except Exception:
                        full_open_ocr = []
                    open_ocr = full_open_ocr[:24]
                else:
                    best_open_metrics = {}

                if open_copy.is_file() and not stop_event.is_set():
                    late_alert_target = _detect_widget_location_alert_target(open_copy, full_open_ocr)
                    if late_alert_target is not None:
                        clean_after_alert = _tap_and_dismiss_modal(
                            tree,
                            display,
                            manifest_path,
                            stop_event,
                            state,
                            source_frame=open_copy,
                            backup_copy=apps_dir / f"{spec.slug}-alert-during.png",
                            target=late_alert_target,
                            tap_prefix=f"Alert-during-{spec.slug}",
                            after_prefix=f"Alert-during-after-{spec.slug}",
                            settle_prefix=f"Alert-during-settle-{spec.slug}",
                            settle_wait=1.0,
                            mad_threshold=8.0,
                            poll_timeout=5.0,
                        )
                        if clean_after_alert is not None:
                            cur_home_frame = apps_dir / f"home-after-alert-{spec.slug}.png"
                            shutil.copy2(clean_after_alert, cur_home_frame)
                            cur_home_thumb = compute_frame_thumb(cur_home_frame)
                            base_thumb = (
                                util_thumb if (spec.folder and util_thumb is not None) else cur_home_thumb
                            )
                        tap_unix, best_open_frame, best_open_mad, best_open_metrics = _tap_app_and_wait_open(
                            tree,
                            display,
                            manifest_path,
                            stop_event,
                            state,
                            spec=spec,
                            target=target,
                            target_src=target_src,
                            base_thumb=base_thumb,
                            app_wait=15.0,
                            settle_after_open=settle_after_open,
                            tap_label=f"App-retry-{spec.slug}",
                        )
                        if best_open_frame is not None and best_open_frame.is_file():
                            shutil.copy2(best_open_frame, open_copy)
                            try:
                                full_open_ocr = trace._ocr_frame_words(open_copy)
                            except Exception:
                                full_open_ocr = []
                            open_ocr = full_open_ocr[:24]
                        else:
                            best_open_metrics = {}

                def _maybe_dismiss_app_modal(
                    detector: Callable[[Path, list[str]], dict | None],
                    backup_name: str,
                    tap_prefix: str,
                    after_prefix: str,
                    settle_prefix: str,
                    settle_wait: float,
                    mad_threshold: float,
                ) -> bool:
                    nonlocal full_open_ocr, open_ocr, best_open_mad, best_open_metrics
                    if not (open_copy.is_file() and not stop_event.is_set()):
                        return False
                    modal_target = detector(open_copy, full_open_ocr)
                    if modal_target is None:
                        return False
                    final_frame = _tap_and_dismiss_modal(
                        tree,
                        display,
                        manifest_path,
                        stop_event,
                        state,
                        source_frame=open_copy,
                        backup_copy=apps_dir / backup_name,
                        target=modal_target,
                        tap_prefix=tap_prefix,
                        after_prefix=after_prefix,
                        settle_prefix=settle_prefix,
                        settle_wait=settle_wait,
                        mad_threshold=mad_threshold,
                        poll_timeout=6.0,
                    )
                    if final_frame is None:
                        return False
                    shutil.copy2(final_frame, open_copy)
                    new_thumb, new_metrics = analyze_app_frame(open_copy)
                    best_open_mad = compute_frame_mad(base_thumb, new_thumb)
                    best_open_metrics = new_metrics
                    try:
                        full_open_ocr = trace._ocr_frame_words(open_copy)
                    except Exception:
                        full_open_ocr = []
                    open_ocr = full_open_ocr[:24]
                    return True

                welcome_dismissed = _maybe_dismiss_app_modal(
                    _detect_whats_new_continue_target,
                    f"{spec.slug}-welcome.png",
                    f"Continue-{spec.slug}",
                    f"Continue-after-{spec.slug}",
                    f"Continue-settle-{spec.slug}",
                    1.5,
                    12.0,
                )
                permission_dismissed = _maybe_dismiss_app_modal(
                    _detect_location_permission_target,
                    f"{spec.slug}-permission.png",
                    f"Permission-{spec.slug}",
                    f"Permission-after-{spec.slug}",
                    f"Permission-settle-{spec.slug}",
                    2.0,
                    8.0,
                )
                not_now_dismissed = _maybe_dismiss_app_modal(
                    _detect_not_now_target,
                    f"{spec.slug}-notnow.png",
                    f"NotNow-{spec.slug}",
                    f"NotNow-after-{spec.slug}",
                    f"NotNow-settle-{spec.slug}",
                    2.5,
                    8.0,
                )

                maps_zoom: dict | None = None
                globe_copy = apps_dir / f"{spec.slug}-globe.png"
                if (
                    spec.slug == "maps"
                    and maps_zoom_out > 0
                    and _is_app_frame_opened(best_open_mad, best_open_metrics)
                    and not stop_event.is_set()
                ):
                    if (
                        int(best_open_metrics.get("color_pixels", 0) or 0) < 2000
                        and int(best_open_metrics.get("unique_colors_sample", 0) or 0) < 120
                    ):
                        def _check_maps_ready(fpath: Path) -> dict | None:
                            _, m = analyze_app_frame(fpath)
                            if (
                                int(m.get("color_pixels", 0) or 0) >= 2000
                                or int(m.get("unique_colors_sample", 0) or 0) >= 120
                            ):
                                return m
                            return None

                        ready_frame, _, _ = trace._poll_manifest_predicate(
                            tree,
                            manifest_path,
                            stop_event,
                            since_unix=time.time() - 0.5,
                            timeout=25.0,
                            trigger_prefix=f"Maps-ready-{spec.slug}",
                            predicate=_check_maps_ready,
                        )
                        if ready_frame is not None and ready_frame.is_file() and not stop_event.is_set():
                            settled_ready, _ = _capture_stable_frame(
                                tree,
                                manifest_path,
                                stop_event,
                                wait_seconds=1.5,
                                trigger_label=f"Maps-ready-settle-{spec.slug}",
                            )
                            chosen_ready = (
                                settled_ready
                                if (settled_ready is not None and settled_ready.is_file())
                                else ready_frame
                            )
                            shutil.copy2(chosen_ready, open_copy)
                            ready_thumb, best_open_metrics = analyze_app_frame(open_copy)
                            best_open_mad = compute_frame_mad(base_thumb, ready_thumb)
                            try:
                                full_open_ocr = trace._ocr_frame_words(open_copy)
                            except Exception:
                                full_open_ocr = []
                            open_ocr = full_open_ocr[:24]

                    for pass_idx in range(2):
                        if stop_event.is_set():
                            break
                        dismissed_any = False
                        if not welcome_dismissed and _maybe_dismiss_app_modal(
                            _detect_whats_new_continue_target,
                            f"{spec.slug}-welcome-late{pass_idx}.png",
                            f"Continue-late-{spec.slug}",
                            f"Continue-late-after-{spec.slug}",
                            f"Continue-late-settle-{spec.slug}",
                            1.5,
                            12.0,
                        ):
                            welcome_dismissed = True
                            dismissed_any = True
                        if not permission_dismissed and _maybe_dismiss_app_modal(
                            _detect_location_permission_target,
                            f"{spec.slug}-permission-late{pass_idx}.png",
                            f"Permission-late-{spec.slug}",
                            f"Permission-late-after-{spec.slug}",
                            f"Permission-late-settle-{spec.slug}",
                            2.0,
                            8.0,
                        ):
                            permission_dismissed = True
                            dismissed_any = True
                        if not not_now_dismissed and _maybe_dismiss_app_modal(
                            _detect_not_now_target,
                            f"{spec.slug}-notnow-late{pass_idx}.png",
                            f"NotNow-late-{spec.slug}",
                            f"NotNow-late-after-{spec.slug}",
                            f"NotNow-late-settle-{spec.slug}",
                            2.5,
                            8.0,
                        ):
                            not_now_dismissed = True
                            dismissed_any = True
                        if not dismissed_any:
                            break

                    sheet_swipe = record_step6_video.send_qt_swipe(
                        tree,
                        display,
                        (0.50, 0.56),
                        (0.50, 0.94),
                        "Maps-collapse-sheet",
                        steps=12,
                        duration_s=0.30,
                    )
                    state["taps"].append(sheet_swipe)
                    zoom_steps: list[dict] = []
                    if not stop_event.wait(2.0):
                        for zidx in range(1, maps_zoom_out + 1):
                            if stop_event.is_set():
                                break
                            z_ev = record_step6_video.send_qt_key_combo(
                                tree,
                                display,
                                ["Meta_L"],
                                "minus",
                                f"Maps-zoomout-{zidx}",
                            )
                            state["taps"].append(z_ev)
                            zoom_steps.append(z_ev)
                            if stop_event.wait(0.8):
                                break
                    globe_metrics: dict[str, float | int] = {}
                    mad_from_open: float | None = None
                    if not stop_event.is_set():
                        globe_frame, _ = _capture_stable_frame(
                            tree,
                            manifest_path,
                            stop_event,
                            wait_seconds=18.0,
                            trigger_label="Maps-globe",
                        )
                        if globe_frame is not None and globe_frame.is_file():
                            shutil.copy2(globe_frame, globe_copy)
                            globe_thumb, globe_metrics = analyze_app_frame(globe_copy)
                            if open_copy.is_file():
                                mad_from_open = round(
                                    compute_frame_mad(compute_frame_thumb(open_copy), globe_thumb),
                                    2,
                                )
                    maps_zoom = {
                        "zoom_steps": len(zoom_steps),
                        "globe_png": str(globe_copy) if globe_copy.is_file() else None,
                        "globe_metrics": globe_metrics,
                        "mad_from_open": mad_from_open,
                    }

                safari_navigation: dict | None = None
                page_copy = apps_dir / f"{spec.slug}-page.png"
                if (
                    spec.slug == "safari"
                    and safari_url
                    and _is_app_frame_opened(best_open_mad, best_open_metrics)
                    and not stop_event.is_set()
                ):
                    url_target = record_step6_video.norm_to_qt_point(0.500, 0.930)
                    url_tap = trace._send_qt_tap(tree, display, url_target, "Safari-urlbar")
                    state["taps"].append(url_tap)
                    start_thumb = compute_frame_thumb(open_copy) if open_copy.is_file() else None
                    trace._poll_manifest_predicate(
                        tree,
                        manifest_path,
                        stop_event,
                        since_unix=url_tap["up_unix"],
                        timeout=8.0,
                        trigger_prefix=f"Safari-edit-{spec.slug}",
                        predicate=lambda f: (
                            {"edit": True}
                            if start_thumb is None
                            or compute_frame_mad(start_thumb, compute_frame_thumb(f)) > 8.0
                            else None
                        ),
                    )
                    if not stop_event.is_set() and not stop_event.wait(2.0):
                        type_ev = _send_qt_text(
                            tree,
                            display,
                            safari_url,
                            f"Safari-type-{spec.slug}",
                            submit_return=False,
                            char_delay_ms=90,
                        )
                        state["taps"].append(type_ev)

                        url_lower = safari_url.lower()
                        domain_stem = url_lower.split("/", 1)[0]
                        typed_started = time.monotonic()
                        typed_deadline = typed_started + 26.0
                        prev_typed_thumb = None
                        last_typed_change = typed_started
                        typed_idx = 0
                        while not stop_event.is_set() and time.monotonic() < typed_deadline:
                            typed_idx += 1
                            typed_frame, _ = _capture_stable_frame(
                                tree,
                                manifest_path,
                                stop_event,
                                wait_seconds=min(1.2, max(0.0, typed_deadline - time.monotonic())),
                                trigger_label=f"Safari-typed-{spec.slug}-{typed_idx}",
                            )
                            if typed_frame is None or not typed_frame.is_file():
                                continue
                            try:
                                typed_words = trace._ocr_frame_words(typed_frame)
                            except Exception:
                                typed_words = []
                            joined_typed = " ".join(typed_words).lower()
                            compact_typed = "".join(typed_words).lower()
                            if (
                                url_lower in joined_typed
                                or domain_stem in joined_typed
                                or domain_stem in compact_typed
                            ):
                                break
                            cur_typed_thumb = compute_frame_thumb(typed_frame)
                            if (
                                prev_typed_thumb is None
                                or compute_frame_mad(prev_typed_thumb, cur_typed_thumb) >= 0.5
                            ):
                                prev_typed_thumb = cur_typed_thumb
                                last_typed_change = time.monotonic()
                            elif (
                                (time.monotonic() - typed_started) >= 20.0
                                and (time.monotonic() - last_typed_change) >= 3.0
                            ):
                                break

                        if not stop_event.is_set():
                            ret_ev = _send_qt_return(tree, display, f"Safari-return-{spec.slug}")
                            state["taps"].append(ret_ev)
                            submit_check, _ = _capture_stable_frame(
                                tree,
                                manifest_path,
                                stop_event,
                                wait_seconds=4.0,
                                trigger_label=f"Safari-submit-check-{spec.slug}",
                            )
                            if submit_check is not None and submit_check.is_file() and not stop_event.is_set():
                                try:
                                    submit_words = trace._ocr_frame_words(submit_check)
                                except Exception:
                                    submit_words = []
                                if "suggestions" in " ".join(submit_words).lower():
                                    ret_retry = _send_qt_return(
                                        tree, display, f"Safari-return-retry-{spec.slug}"
                                    )
                                    state["taps"].append(ret_retry)

                        page_frame, _ = _capture_stable_frame(
                            tree,
                            manifest_path,
                            stop_event,
                            wait_seconds=max(1.0, safari_wait - 4.0) if safari_wait > 0.0 else 0.0,
                            trigger_label=f"Safari-page-{spec.slug}",
                        )
                        page_metrics: dict[str, float | int] = {}
                        page_ocr: list[str] = []
                        mad_from_start: float | None = None
                        if page_frame is not None and page_frame.is_file():
                            shutil.copy2(page_frame, page_copy)
                            page_metrics = inspect_app_frame(page_copy)
                            try:
                                page_ocr = trace._ocr_frame_words(page_copy)[:32]
                            except Exception:
                                page_ocr = []
                            if open_copy.is_file():
                                mad_from_start = round(
                                    compute_frame_mad(
                                        compute_frame_thumb(open_copy),
                                        compute_frame_thumb(page_copy),
                                    ),
                                    2,
                                )
                        safari_navigation = {
                            "url": safari_url,
                            "page_png": str(page_copy) if page_copy.is_file() else None,
                            "page_metrics": page_metrics,
                            "page_ocr": page_ocr,
                            "mad_from_start_page": mad_from_start,
                        }
                        if (
                            safari_bt_on_stall
                            and page_metrics
                            and float(page_metrics.get("nonblack_frac", 0.0) or 0.0) >= 0.99
                            and int(page_metrics.get("unique_colors_sample", 0) or 0) < 150
                            and not stop_event.is_set()
                        ):
                            bt_out = tree / "safari-bt.json"
                            try:
                                subprocess.run(
                                    [
                                        sys.executable,
                                        str(ROOT / "tools/capture_proc_bt.py"),
                                        "--container",
                                        container,
                                        "--prog",
                                        "MobileSafari",
                                        "--output",
                                        str(bt_out),
                                    ],
                                    capture_output=True,
                                    text=True,
                                    timeout=35,
                                    check=False,
                                )
                            except Exception:
                                pass
                            if bt_out.is_file():
                                safari_navigation["bt_json"] = str(bt_out)

                # Scroll/interact inside the opened app.
                scroll_swipe = record_step6_video.send_qt_swipe(
                    tree,
                    display,
                    (0.50, 0.72),
                    (0.50, 0.35),
                    f"Scroll-{spec.slug}",
                    steps=12,
                    duration_s=0.25,
                )
                state["taps"].append(scroll_swipe)
                after_frame, _ = _capture_stable_frame(
                    tree,
                    manifest_path,
                    stop_event,
                    wait_seconds=scroll_settle,
                    trigger_label=f"After-{spec.slug}",
                )
                after_copy = apps_dir / f"{spec.slug}-after.png"
                mad_after_scroll: float | None = None
                after_metrics: dict[str, float | int] = {}
                if after_frame is not None and after_frame.is_file():
                    shutil.copy2(after_frame, after_copy)
                    after_metrics = inspect_app_frame(after_copy)
                    scroll_ref = page_copy if page_copy.is_file() else open_copy
                    if scroll_ref.is_file():
                        mad_after_scroll = round(
                            compute_frame_mad(compute_frame_thumb(scroll_ref), compute_frame_thumb(after_copy)),
                            2,
                        )

                # Return to Home via Hardware Home Button (second press if folder/sheet remained open).
                home_refs = [("p1", home_p1_thumb)]
                if home_p2_thumb is not None:
                    home_refs.append(("p2", home_p2_thumb))
                if spec.folder and util_thumb is not None:
                    home_refs.append(("util", util_thumb))

                def _check_home_returned(fpath: Path):
                    thumb = compute_frame_thumb(fpath)
                    best_tag = None
                    best_mad = 999.0
                    for tag, ref_thumb in home_refs:
                        d = compute_frame_mad(ref_thumb, thumb)
                        if d < best_mad:
                            best_mad = d
                            best_tag = tag
                    has_expected_ref = (spec.page == 1) or (home_p2_thumb is not None)
                    if best_mad < 15.0:
                        return {"page": best_tag, "mad": round(best_mad, 2)}
                    # Page 2 has no cached thumb before the first swipe, or minor clock change:
                    if not has_expected_ref and trace.count_home_icon_color_pixels(fpath) >= 750_000:
                        return {"page": "home_color", "mad": round(best_mad, 2)}
                    return None

                home_btn1 = record_step6_video.send_qt_key_combo(
                    tree,
                    display,
                    [],
                    "Home",
                    f"Home-from-{spec.slug}",
                )
                state["taps"].append(home_btn1)
                ret_frame, ret_unix, ret_match = trace._poll_manifest_predicate(
                    tree,
                    manifest_path,
                    stop_event,
                    since_unix=home_btn1["up_unix"],
                    timeout=8.5,
                    trigger_prefix=f"Home-return-{spec.slug}",
                    predicate=_check_home_returned,
                )
                home_presses = 1
                if ret_frame is None and not stop_event.is_set():
                    home_btn2 = record_step6_video.send_qt_key_combo(
                        tree,
                        display,
                        [],
                        "Home",
                        f"Home2-from-{spec.slug}",
                    )
                    state["taps"].append(home_btn2)
                    home_presses = 2
                    ret_frame, ret_unix, ret_match = trace._poll_manifest_predicate(
                        tree,
                        manifest_path,
                        stop_event,
                        since_unix=home_btn2["up_unix"],
                        timeout=4.5,
                        trigger_prefix=f"Home-return2-{spec.slug}",
                        predicate=_check_home_returned,
                    )

                returned_home = ret_frame is not None
                home_return_unix = float(ret_unix) if ret_unix is not None else time.time()
                if ret_frame is not None and ret_frame.is_file():
                    settled_home, settled_row = _capture_stable_frame(
                        tree,
                        manifest_path,
                        stop_event,
                        wait_seconds=2.5 if home_presses >= 2 else 1.2,
                        trigger_label=f"Home-settle-{spec.slug}",
                    )
                    if settled_home is not None and settled_home.is_file():
                        ret_frame = settled_home
                        if isinstance(settled_row, dict) and settled_row.get("saved_unix") is not None:
                            home_return_unix = float(settled_row["saved_unix"])
                    ret_thumb = compute_frame_thumb(ret_frame)
                    d1 = compute_frame_mad(home_p1_thumb, ret_thumb)
                    d2 = compute_frame_mad(home_p2_thumb, ret_thumb) if home_p2_thumb is not None else 999.0
                    du = compute_frame_mad(util_thumb, ret_thumb) if util_thumb is not None else 999.0
                    if (
                        spec.folder
                        and util_thumb is not None
                        and du < 12.0
                        and (home_p2_thumb is None or (du + 5.0) < d2)
                    ):
                        current_folder = spec.folder
                        current_home_page = 2
                    else:
                        current_folder = None
                        if home_p2_thumb is not None:
                            current_home_page = 2 if d2 <= d1 else 1
                    cur_home_frame = apps_dir / f"home-after-{spec.slug}.png"
                    shutil.copy2(ret_frame, cur_home_frame)
                    if min(d1, d2, du) < 15.0:
                        cur_home_thumb = ret_thumb
                    elif current_folder is not None and util_thumb is not None:
                        cur_home_thumb = util_thumb
                    elif current_home_page == 2 and home_p2_thumb is not None:
                        cur_home_thumb = home_p2_thumb
                    else:
                        cur_home_thumb = home_p1_thumb

                opened = _is_app_frame_opened(best_open_mad, best_open_metrics)
                if opened and spec.folder and open_copy.is_file():
                    open_thumb_check = compute_frame_thumb(open_copy)
                    home_page_refs = [home_p1_thumb]
                    if home_p2_thumb is not None:
                        home_page_refs.append(home_p2_thumb)
                    if any(compute_frame_mad(ref, open_thumb_check) <= 10.0 for ref in home_page_refs):
                        opened = False
                fd_snapshot = sample_springboard_fds(container)
                state["apps"].append(
                    {
                        **asdict(spec),
                        "tap_unix": tap_unix,
                        "home_return_unix": home_return_unix,
                        "target_source": target_src,
                        "target_normalized": target["normalized"],
                        "opened": opened,
                        "mad_from_home": round(best_open_mad, 2),
                        "open_metrics": best_open_metrics,
                        "open_png": str(open_copy) if open_copy.is_file() else None,
                        "open_ocr": open_ocr,
                        "welcome_dismissed": welcome_dismissed,
                        "permission_dismissed": permission_dismissed,
                        "not_now_dismissed": not_now_dismissed,
                        "maps_zoom": maps_zoom,
                        "maps_globe_png": (maps_zoom or {}).get("globe_png"),
                        "safari_navigation": safari_navigation,
                        "scroll_delta": mad_after_scroll,
                        "after_metrics": after_metrics,
                        "after_png": str(after_copy) if after_copy.is_file() else None,
                        "returned_home": returned_home,
                        "home_presses": home_presses,
                        "home_match": ret_match,
                        "springboard_fd_snapshot": fd_snapshot,
                    }
                )
                flush()

            if len(state["apps"]) < len(specs):
                state["passed"] = False
                state["phase"] = "interrupted_by_stop_event"
                state["error"] = f"Stopped early after {len(state['apps'])}/{len(specs)} apps"
            else:
                state["passed"] = True
                state["phase"] = "passed"
            state["finished_unix"] = time.time()
            flush()
        except BaseException as exc:
            state["phase"] = "error"
            state["error"] = repr(exc)
            state["finished_unix"] = time.time()
            flush()
        finally:
            if on_before_finish is not None:
                try:
                    on_before_finish(state)
                except Exception:
                    pass
            flush()
            trace._OCR_TSV_CACHE_VAR.reset(ocr_token)
            if not (tree / "finish").exists():
                (tree / "finish").touch()

    return _worker


def _parse_dserver_log(dserver_text: str) -> list[dict]:
    events: list[dict] = []
    for line in dserver_text.splitlines():
        if "XSIM_FATAL_SIGNAL" not in line and "XSIM_DSERVER_FATAL" not in line:
            continue
        ts_m = _DSERVER_TS_RE.match(line)
        ts = float(ts_m.group(1)) if ts_m else None
        events.append({"ts": ts, "line": line.strip()})
    return events


def _parse_launchd_log(launchd_text: str) -> dict:
    crash_exits: list[dict] = []
    other_exits: list[dict] = []
    failed_lookups: list[dict] = []
    spawned: list[dict] = []
    for line in launchd_text.splitlines():
        ts_m = _LAUNCHD_TS_RE.match(line)
        ts: float | None = None
        if ts_m:
            try:
                ts = datetime.strptime(ts_m.group(1), "%Y-%m-%d %H:%M:%S.%f").replace(
                    tzinfo=timezone.utc
                ).timestamp()
            except ValueError:
                ts = None
        spawn_m = _SPAWNED_RE.search(line)
        if spawn_m:
            spawned.append({"ts": ts, "proc": spawn_m.group(1), "line": line.strip()})
            continue
        lookup_m = _FAILED_LOOKUP_RE.search(line)
        if lookup_m:
            failed_lookups.append(
                {
                    "ts": ts,
                    "service": lookup_m.group(1),
                    "requestor": lookup_m.group(2),
                    "line": line.strip(),
                }
            )
            continue
        is_crash_token = any(tok in line for tok in _CRASH_SIGNAL_TOKENS) or "spawn failed" in line
        is_exit_line = "exited due to " in line and "Killed: 9" not in line and "exited due to SIGKILL" not in line and "exited due to exit(0)" not in line
        if is_crash_token or (is_exit_line and "exited due to SIGTERM" not in line):
            crash_exits.append({"ts": ts, "line": line.strip()})
        elif is_exit_line:
            other_exits.append({"ts": ts, "line": line.strip()})
    return {
        "crash_exits": crash_exits,
        "other_exits": other_exits,
        "failed_lookups": failed_lookups,
        "spawned": spawned,
    }


def _parse_metal_logs(server_text: str, vulkan_text: str) -> list[dict]:
    issues: list[dict] = []
    err_num_re = re.compile(r"\b(?:vulkan_rc|error)=(?!0\b)-?\d+")
    for source, text in (("metal-sim-server", server_text), ("metal-vulkan-host", vulkan_text)):
        for line in text.splitlines():
            low = line.lower()
            if (
                "unsupported" in low
                or "err op=" in low
                or "peer_null" in low
                or err_num_re.search(line)
            ):
                issues.append({"source": source, "line": line.strip()})
    return issues


def analyze_audit_run(evidence_dir: Path, tree: Path | None = None) -> dict:
    """Parse captured logs + app-audit.json in evidence_dir and write audit-report.{json,md}."""
    evidence_dir = Path(evidence_dir)
    if tree is not None:
        tree = Path(tree)
        src_audit = tree / "app-audit.json"
        if src_audit.is_file():
            shutil.copy2(src_audit, evidence_dir / "app-audit.json")
        src_apps = tree / "apps"
        if src_apps.is_dir():
            dst_apps = evidence_dir / "apps"
            dst_apps.mkdir(parents=True, exist_ok=True)
            for item in sorted(src_apps.glob("*.png")):
                shutil.copy2(item, dst_apps / item.name)
        for bt_name in ("safari-bt.json", "safari-bt.txt"):
            src_bt = tree / bt_name
            if src_bt.is_file():
                shutil.copy2(src_bt, evidence_dir / bt_name)

    audit_path = evidence_dir / "app-audit.json"
    if not audit_path.is_file():
        audit_path = evidence_dir / "interactive-settings.json"
    audit_data = json.loads(audit_path.read_text()) if audit_path.is_file() else {}

    dserver_text = (evidence_dir / "dserver.log").read_text(errors="replace") if (evidence_dir / "dserver.log").is_file() else ""
    launchd_text = (evidence_dir / "launchd.log").read_text(errors="replace") if (evidence_dir / "launchd.log").is_file() else ""
    metal_text = (evidence_dir / "metal-sim-server.log").read_text(errors="replace") if (evidence_dir / "metal-sim-server.log").is_file() else ""
    vulkan_text = (evidence_dir / "metal-vulkan-host.log").read_text(errors="replace") if (evidence_dir / "metal-vulkan-host.log").is_file() else ""

    dserver_fatals = _parse_dserver_log(dserver_text)
    launchd_parsed = _parse_launchd_log(launchd_text)
    metal_issues = _parse_metal_logs(metal_text, vulkan_text)

    apps_summary: list[dict] = []
    for app in audit_data.get("apps") or ():
        t0 = float(app.get("tap_unix") or 0.0)
        t1 = float(app.get("home_return_unix") or t0) + 0.5
        fatals_win = [e for e in dserver_fatals if e["ts"] is not None and t0 <= e["ts"] <= t1]
        crashes_win = [e for e in launchd_parsed["crash_exits"] if e["ts"] is not None and t0 <= e["ts"] <= t1]
        lookups_win = sorted(
            {
                e["service"]
                for e in launchd_parsed["failed_lookups"]
                if e["ts"] is not None and t0 <= e["ts"] <= t1
            }
        )
        spawned_win = [
            e["proc"]
            for e in launchd_parsed["spawned"]
            if e["ts"] is not None and (t0 - 0.5) <= e["ts"] <= t1
        ]
        open_png = app.get("open_png")
        if open_png:
            rel_open = evidence_dir / "apps" / Path(open_png).name
            if rel_open.is_file():
                open_png = str(rel_open)
        after_png = app.get("after_png")
        if after_png:
            rel_after = evidence_dir / "apps" / Path(after_png).name
            if rel_after.is_file():
                after_png = str(rel_after)
        maps_zoom = app.get("maps_zoom")
        if isinstance(maps_zoom, dict) and maps_zoom.get("globe_png"):
            maps_zoom = dict(maps_zoom)
            rel_globe = evidence_dir / "apps" / Path(maps_zoom["globe_png"]).name
            if rel_globe.is_file():
                maps_zoom["globe_png"] = str(rel_globe)
        safari_nav = app.get("safari_navigation")
        if isinstance(safari_nav, dict):
            safari_nav = dict(safari_nav)
            if safari_nav.get("page_png"):
                rel_page = evidence_dir / "apps" / Path(safari_nav["page_png"]).name
                if rel_page.is_file():
                    safari_nav["page_png"] = str(rel_page)
            if safari_nav.get("bt_json"):
                rel_bt = evidence_dir / Path(safari_nav["bt_json"]).name
                if rel_bt.is_file():
                    safari_nav["bt_json"] = str(rel_bt)
        metrics = app.get("open_metrics") or {}
        apps_summary.append(
            {
                "slug": app.get("slug"),
                "name": app.get("name"),
                "bundle_id": app.get("bundle_id"),
                "page": app.get("page"),
                "target_source": app.get("target_source"),
                "opened": bool(app.get("opened")),
                "mad_from_home": app.get("mad_from_home"),
                "mean_luma": metrics.get("mean_luma"),
                "nonblack_frac": metrics.get("nonblack_frac"),
                "scroll_delta": app.get("scroll_delta"),
                "returned_home": bool(app.get("returned_home")),
                "home_presses": app.get("home_presses"),
                "spawned_in_window": spawned_win,
                "fatals_in_window": len(fatals_win),
                "crashes_in_window": len(crashes_win),
                "crash_lines": [c["line"] for c in crashes_win],
                "failed_lookups_in_window": lookups_win,
                "ocr_preview": " ".join((app.get("open_ocr") or [])[:12]),
                "open_png": open_png,
                "after_png": after_png,
                "maps_zoom": maps_zoom,
                "maps_globe_png": (maps_zoom or {}).get("globe_png") or app.get("maps_globe_png"),
                "safari_navigation": safari_nav,
                "springboard_fd_snapshot": app.get("springboard_fd_snapshot"),
            }
        )

    fd_candidates: list[tuple[str, dict]] = []
    home_fd = audit_data.get("home_fd_snapshot")
    if isinstance(home_fd, dict) and isinstance(home_fd.get("fd_count"), int):
        fd_candidates.append(("home", home_fd))
    for app_row in apps_summary:
        snap = app_row.get("springboard_fd_snapshot")
        if isinstance(snap, dict) and isinstance(snap.get("fd_count"), int):
            fd_candidates.append((str(app_row.get("slug") or "?"), snap))
    peak_fd_summary = None
    if fd_candidates:
        peak_stage, peak_snap = max(fd_candidates, key=lambda item: int(item[1].get("fd_count") or 0))
        peak_fd_summary = {"stage": peak_stage, **peak_snap}

    report = {
        "phase": audit_data.get("phase"),
        "passed": bool(audit_data.get("passed")),
        "error": audit_data.get("error"),
        "apps_count": len(apps_summary),
        "opened_count": sum(1 for a in apps_summary if a["opened"]),
        "returned_home_count": sum(1 for a in apps_summary if a["returned_home"]),
        "dserver_fatals": dserver_fatals,
        "launchd_crash_exits": launchd_parsed["crash_exits"],
        "launchd_other_exits_count": len(launchd_parsed["other_exits"]),
        "failed_lookups_count": len(launchd_parsed["failed_lookups"]),
        "spawned_count": len(launchd_parsed["spawned"]),
        "metal_issues": metal_issues,
        "home_fd_snapshot": home_fd,
        "peak_springboard_fds": peak_fd_summary,
        "apps": apps_summary,
    }
    (evidence_dir / "audit-report.json").write_text(json.dumps(report, indent=2) + "\n")

    lines = [
        f"# Bundled Apps Audit ({evidence_dir.name})",
        "",
        f"- Phase: `{report['phase']}` (`passed={report['passed']}`, `error={report['error']}`)",
        f"- Opened: `{report['opened_count']}/{report['apps_count']}`, Returned Home: `{report['returned_home_count']}/{report['apps_count']}`",
        f"- Global `XSIM_FATAL_SIGNAL`: `{len(dserver_fatals)}`, Non-SIGKILL/SIGTERM `launchd` crashes: `{len(launchd_parsed['crash_exits'])}`, Metal/Vulkan warnings: `{len(metal_issues)}`",
    ]
    if peak_fd_summary is not None:
        top_desc = ", ".join(
            f"{t['target']}:{t['count']}" for t in (peak_fd_summary.get("top_targets") or ())[:4]
        )
        lines.append(
            f"- SpringBoard peak FDs: `{peak_fd_summary['fd_count']}` "
            f"(limit soft={peak_fd_summary.get('soft_limit')}, hard={peak_fd_summary.get('hard_limit')}, "
            f"threads={peak_fd_summary.get('thread_count')}, stage=`{peak_fd_summary['stage']}`, "
            f"cats={peak_fd_summary.get('counts')}, top=[{top_desc}])"
        )
    lines.extend(
        [
            "",
            "| App | Target | Opened | MAD | Luma | Scroll | Home | Fatals/Crashes | Spawned | OCR Preview |",
            "| --- | --- | --- | ---: | ---: | ---: | --- | ---: | --- | --- |",
        ]
    )
    for a in apps_summary:
        fc = f"{a['fatals_in_window']}/{a['crashes_in_window']}"
        ocr = (a["ocr_preview"] or "").replace("|", "/")[:48]
        spawned_str = ", ".join((a["spawned_in_window"] or [])[:3]).replace("|", "/") or "-"
        sd = "-" if a["scroll_delta"] is None else f"{a['scroll_delta']:.1f}"
        luma = "-" if a["mean_luma"] is None else f"{a['mean_luma']:.1f}"
        mad = "-" if a["mad_from_home"] is None else f"{a['mad_from_home']:.1f}"
        lines.append(
            f"| `{a['slug']}` | {a['target_source']} | {a['opened']} | {mad} | {luma} | {sd} | {a['returned_home']} | {fc} | {spawned_str} | {ocr} |"
        )
    maps_zoom_rows = [a for a in apps_summary if isinstance(a.get("maps_zoom"), dict)]
    if maps_zoom_rows:
        lines.extend(["", "## Maps Globe Zoom", ""])
        for a in maps_zoom_rows:
            mz = a["maps_zoom"]
            lines.append(
                f"- zoom_steps=`{mz.get('zoom_steps')}`, mad_from_open=`{mz.get('mad_from_open')}`, "
                f"metrics=`{mz.get('globe_metrics')}`, png=`{mz.get('globe_png')}`"
            )
    safari_nav_rows = [a for a in apps_summary if isinstance(a.get("safari_navigation"), dict)]
    if safari_nav_rows:
        lines.extend(["", "## Safari Live Navigation", ""])
        for a in safari_nav_rows:
            snav = a["safari_navigation"]
            nav_ocr = " ".join((snav.get("page_ocr") or [])[:16]).replace("|", "/")
            lines.append(
                f"- url=`{snav.get('url')}`, mad_from_start_page=`{snav.get('mad_from_start_page')}`, "
                f"metrics=`{snav.get('page_metrics')}`, ocr=`{nav_ocr}`, bt_json=`{snav.get('bt_json')}`"
            )
    if dserver_fatals:
        lines.extend(["", "## `dserver.log` Fatals", ""])
        lines.extend(f"- `{item['line']}`" for item in dserver_fatals[:25])
    if launchd_parsed["crash_exits"]:
        lines.extend(["", "## `launchd.log` Non-SIGKILL Crashes / Spawn Failures", ""])
        lines.extend(f"- `{item['line']}`" for item in launchd_parsed["crash_exits"][:40])
    if metal_issues:
        lines.extend(["", "## Metal / Vulkan Issues", ""])
        lines.extend(f"- `{item['source']}`: `{item['line']}`" for item in metal_issues[:30])

    (evidence_dir / "audit-report.md").write_text("\n".join(lines) + "\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", default="page1", choices=("page1", "page2", "all"))
    parser.add_argument("--apps", default=None, help="Comma-separated app slugs to audit")
    parser.add_argument("--tree", type=Path, default=DEFAULT_TREE)
    parser.add_argument("--build", type=Path, default=DEFAULT_BUILD)
    parser.add_argument("--step2-build", type=Path, default=DEFAULT_STEP2_BUILD)
    parser.add_argument("--host-kit", type=Path, default=DEFAULT_HOST_KIT)
    parser.add_argument("--dyld-shared-cache-dir", type=Path, default=DEFAULT_DYLD_SHARED_CACHE_DIR)
    parser.add_argument("--evidence", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument("--container", default=trace.DEFAULT_CONTAINER)
    parser.add_argument("--vk-icd", default=DEFAULT_VK_ICD)
    parser.add_argument("--target-prog", default="")
    parser.add_argument("--app-wait", type=float, default=35.0)
    parser.add_argument("--settle-after-open", type=float, default=7.5)
    parser.add_argument("--wait-home-visuals", type=float, default=35.0)
    parser.add_argument("--home-timeout", type=float, default=360.0)
    parser.add_argument("--max-seconds", type=float, default=540.0)
    parser.add_argument("--reuse-tree", action="store_true")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--reseed-lsd", action="store_true")
    parser.add_argument("--seed-lsd-store", type=Path, default=None)
    parser.add_argument("--seed-poster-store", type=Path, default=None)
    parser.add_argument("--seed-icons-cache", type=Path, default=None)
    parser.add_argument("--seed-sample-content", type=Path, default=None)
    parser.add_argument(
        "--extra-original-jobs",
        default=None,
        help="Comma-separated original Apple LaunchDaemon labels to stage",
    )
    parser.add_argument(
        "--enable-networking-l2",
        action="store_true",
        help="Enable Layer 2 Simulator networking (mDNS bridge + configd host + configd_sim/trustd/distnoted/geod)",
    )
    parser.add_argument(
        "--networking-l2-snapshot",
        type=Path,
        default=trace.DEFAULT_NETWORKING_L2_SNAPSHOT,
        help="Path to frozen Layer 2 Simulator networking host snapshot",
    )
    parser.add_argument(
        "--diag-stderr-progs",
        default="",
        help="Comma-separated process basenames for XsimDiagStderrSim.dylib stderr/os_log capture",
    )
    parser.add_argument(
        "--verbose-os-log",
        action="store_true",
        help="Disable quiet_os_log so guest os_log forwarding is kept during the audit",
    )
    parser.add_argument(
        "--verbose-vulkan",
        action="store_true",
        help="Disable --quiet on metal-vulkan-host so per-object/per-submit Vulkan logs are kept",
    )
    parser.add_argument(
        "--os-activity-debug",
        action="store_true",
        help="Forward OS_ACTIVITY_MODE=debug to guest daemons/apps for os_log_info/debug output",
    )
    parser.add_argument(
        "--frame-trace",
        action="store_true",
        help="Enable opt-in XSIM_FRAME_TRACE=1 timing attribution logs across host display/Vulkan components",
    )
    parser.add_argument(
        "--safari-url",
        default=None,
        help="Optional URL/domain (unshifted chars e.g. example.com) to navigate inside MobileSafari",
    )
    parser.add_argument(
        "--safari-wait",
        type=float,
        default=20.0,
        help="Seconds to settle after submitting --safari-url before capturing safari-page.png",
    )
    parser.add_argument(
        "--maps-zoom-out",
        type=int,
        default=0,
        help="Number of one-handed zoom-out drags inside Apple Maps after maps-open.png settles",
    )
    parser.add_argument(
        "--safari-bt-on-stall",
        action="store_true",
        help="Capture MobileSafari backtraces via tools/capture_proc_bt.py if --safari-url stays blank",
    )
    args = parser.parse_args()

    specs = select_app_specs(batch=args.batch, apps_csv=args.apps)
    worker = make_bundled_apps_worker(
        specs,
        app_wait=args.app_wait,
        settle_after_open=args.settle_after_open,
        home_timeout=args.home_timeout,
        wait_home_visuals=args.wait_home_visuals,
        container=args.container,
        safari_url=args.safari_url,
        safari_wait=args.safari_wait,
        maps_zoom_out=args.maps_zoom_out,
        safari_bt_on_stall=args.safari_bt_on_stall,
    )
    resolved_host_kit = (
        args.host_kit
        if args.host_kit is not None and (args.host_kit / "snapshot.json").is_file()
        else None
    )
    if (
        args.reuse_tree
        and any(spec.slug == "safari" for spec in specs)
        and (args.tree / "device/data/Library/Preferences").is_dir()
    ):
        _ensure_assistant_support_plist(args.tree, args.container)

    trace.run_boot_trace(
        tree=args.tree,
        build=args.build,
        step2_build=args.step2_build,
        evidence_dir=args.evidence,
        container=args.container,
        target_prog=args.target_prog,
        max_seconds=args.max_seconds,
        clean=args.clean,
        reuse_tree=args.reuse_tree,
        enable_backboardd_metal=True,
        enable_vulkan_host=True,
        vk_icd=args.vk_icd,
        enable_dumps=False,
        tap_settings=False,
        stage_widgets=True,
        stage_wallpaper=True,
        metal_fast=True,
        vulkan_verbose=args.verbose_vulkan,
        frame_trace=args.frame_trace,
        quiet_os_log=not args.verbose_os_log,
        os_activity_debug=args.os_activity_debug,
        host_kit=resolved_host_kit,
        dyld_shared_cache_dir=args.dyld_shared_cache_dir,
        reseed_lsd=args.reseed_lsd,
        seed_lsd_store=args.seed_lsd_store,
        seed_poster_store=args.seed_poster_store,
        seed_icons_cache=args.seed_icons_cache,
        seed_sample_content=args.seed_sample_content,
        extra_original_jobs=args.extra_original_jobs,
        enable_networking_l2=args.enable_networking_l2,
        networking_l2_snapshot=args.networking_l2_snapshot,
        diag_stderr_progs=args.diag_stderr_progs,
        custom_interactive_worker=worker,
    )
    report = analyze_audit_run(args.evidence, tree=args.tree)
    print(json.dumps({"opened": report["opened_count"], "apps": report["apps_count"], "fatals": len(report["dserver_fatals"]), "crashes": len(report["launchd_crash_exits"]), "report": str(args.evidence / "audit-report.md")}, indent=2))


if __name__ == "__main__":
    main()
