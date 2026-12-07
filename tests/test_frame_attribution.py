"""Offline unit tests for Step 6g opt-in frame-time attribution tracing & analysis."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import analyze_frame_attribution as afa
from tools.capture_display_frames import HEADER, write_captured_frame


class FrameAttributionTests(unittest.TestCase):
    def test_parse_frame_trace_lines_and_percentile(self):
        ms_log = "\n".join(
            [
                "metal-sim-server submit seq=10 commandBufferRef=3",
                "FRAME_TRACE metal_sim ts_wall_us=1000100000 seq=10 peer=1 client_pid=42 cb_ref=3 queue=2 segs=4 synced_bufs=1 skipped_bufs=3 buf_hash_us=12000 buf_in_us=15000 tex_in_us=2000 sync_in_us=17000 pack_us=500 rpc_us=30000 readback_us=10000 iosurface_copy_us=4000 buf_out_us=1000 status_us=500 total_us=63000 bytes_in=4096 seg_bytes=256 bytes_out=8192 status=4",
            ]
        )
        vh_log = "\n".join(
            [
                "FRAME_TRACE vulkan_host ts_wall_us=1000110000 process_ref=1 queue=2 cb_ref=3 segs=4 passes=2 draws=10 blits=1 dispatches=0 written_tex=1 written_buf=0 lock_wait_us=200 sync_in_us=300 encode_us=4500 wait_us=20000 sync_out_us=100 total_us=25100 status=4",
                "FRAME_TRACE vulkan_get_bytes ts_wall_us=1000130000 process_ref=1 tex_ref=9 lock_wait_us=100 get_bytes_us=7900 total_us=8000 bytes=8192",
                "FRAME_TRACE vulkan_replace_region ts_wall_us=1000105000 process_ref=1 tex_ref=9 lock_wait_us=50 replace_us=1450 total_us=1500 bytes=4096",
                "FRAME_TRACE vulkan_sync_buffer ts_wall_us=1000102000 process_ref=1 buf_ref=4 dir=in lock_wait_us=20 sync_us=280 total_us=300 bytes=1024",
            ]
        )
        sfb_log = "FRAME_TRACE sfb_listener ts_wall_us=1000150000 sfb_seq=1 transport_seq=1 surface_id=7 width=100 height=200 lookup_us=300 export_us=9700 reply_destroy_us=200 cb_us=100 total_us=10300 payload_bytes=80000\n"

        self.assertEqual(len(afa.parse_frame_trace_lines(ms_log, "metal_sim")), 1)
        self.assertEqual(len(afa.parse_frame_trace_lines(vh_log, "vulkan_host")), 1)
        self.assertEqual(len(afa.parse_frame_trace_lines(vh_log, "vulkan_get_bytes")), 1)
        self.assertEqual(len(afa.parse_frame_trace_lines(vh_log, "vulkan_replace_region")), 1)
        sb = afa.parse_frame_trace_lines(vh_log, "vulkan_sync_buffer")
        self.assertEqual(sb[0]["dir"], "in")
        self.assertEqual(len(afa.parse_frame_trace_lines(sfb_log, "sfb_listener")), 1)
        self.assertAlmostEqual(afa.percentile([10.0, 20.0, 30.0, 40.0], 90.0), 37.0)

    def test_analyze_evidence_dir_splits_boot_interactive_and_stages(self):
        with TemporaryDirectory() as tmp:
            ev = Path(tmp)
            (ev / "frames").mkdir()
            (ev / "app-audit.json").write_text(
                json.dumps(
                    {
                        "apps": [
                            {"slug": "settings", "tap_unix": 1000.0, "home_return_unix": 1002.0},
                            {"slug": "maps", "tap_unix": 1002.5, "home_return_unix": 1005.0},
                        ]
                    }
                )
            )
            # 1 boot event (t=950.0) + 4 interactive events (t=1000.2, 1000.5, 1003.0, 1003.25)
            (ev / "metal-sim-server.log").write_text(
                "\n".join(
                    [
                        "FRAME_TRACE metal_sim ts_wall_us=950000000 seq=1 peer=1 client_pid=10 cb_ref=1 queue=1 segs=1 synced_bufs=1 skipped_bufs=0 buf_hash_us=5000 buf_in_us=6000 tex_in_us=0 sync_in_us=6000 pack_us=200 rpc_us=10000 readback_us=5000 iosurface_copy_us=2000 buf_out_us=0 status_us=200 total_us=23400 bytes_in=1024 seg_bytes=64 bytes_out=4096 status=4",
                        "FRAME_TRACE metal_sim ts_wall_us=1000200000 seq=2 peer=1 client_pid=20 cb_ref=2 queue=1 segs=2 synced_bufs=1 skipped_bufs=2 buf_hash_us=10000 buf_in_us=12000 tex_in_us=1000 sync_in_us=13000 pack_us=400 rpc_us=25000 readback_us=12000 iosurface_copy_us=3000 buf_out_us=500 status_us=300 total_us=54200 bytes_in=4096 seg_bytes=128 bytes_out=16384 status=4",
                        "FRAME_TRACE metal_sim ts_wall_us=1003000000 seq=3 peer=2 client_pid=30 cb_ref=3 queue=2 segs=3 synced_bufs=1 skipped_bufs=4 buf_hash_us=20000 buf_in_us=22000 tex_in_us=2000 sync_in_us=24000 pack_us=600 rpc_us=45000 readback_us=14000 iosurface_copy_us=3000 buf_out_us=500 status_us=300 total_us=87400 bytes_in=8192 seg_bytes=256 bytes_out=16384 status=4",
                    ]
                )
                + "\n"
            )
            (ev / "metal-vulkan-host.log").write_text(
                "\n".join(
                    [
                        "FRAME_TRACE vulkan_host ts_wall_us=950005000 process_ref=1 queue=1 cb_ref=1 segs=1 passes=1 draws=2 blits=0 dispatches=0 written_tex=1 written_buf=0 lock_wait_us=50 sync_in_us=100 encode_us=2000 wait_us=5000 sync_out_us=50 total_us=7200 status=4",
                        "FRAME_TRACE vulkan_host ts_wall_us=1000210000 process_ref=1 queue=1 cb_ref=2 segs=2 passes=1 draws=5 blits=1 dispatches=0 written_tex=1 written_buf=0 lock_wait_us=100 sync_in_us=200 encode_us=4000 wait_us=15000 sync_out_us=100 total_us=19400 status=4",
                        "FRAME_TRACE vulkan_host ts_wall_us=1003010000 process_ref=2 queue=2 cb_ref=3 segs=3 passes=2 draws=12 blits=0 dispatches=1 written_tex=1 written_buf=0 lock_wait_us=300 sync_in_us=400 encode_us=8000 wait_us=28000 sync_out_us=200 total_us=36900 status=4",
                        "FRAME_TRACE vulkan_get_bytes ts_wall_us=1000230000 process_ref=1 tex_ref=1 lock_wait_us=20 get_bytes_us=9000 total_us=9020 bytes=16384",
                        "FRAME_TRACE vulkan_get_bytes ts_wall_us=1003030000 process_ref=2 tex_ref=2 lock_wait_us=30 get_bytes_us=10000 total_us=10030 bytes=16384",
                    ]
                )
                + "\n"
            )
            (ev / "sfb-listener.log").write_text(
                "\n".join(
                    [
                        "FRAME_TRACE sfb_listener ts_wall_us=950050000 sfb_seq=1 transport_seq=1 surface_id=1 width=1170 height=2532 lookup_us=100 export_us=11000 export_copy_us=1000 export_send_us=4000 export_sha256_us=5500 reply_destroy_us=100 cb_us=100 total_us=11300 payload_bytes=11850000",
                        "FRAME_TRACE sfb_listener ts_wall_us=1000250000 sfb_seq=2 transport_seq=2 surface_id=2 width=1170 height=2532 lookup_us=200 export_us=12000 export_copy_us=1500 export_send_us=4500 export_sha256_us=5500 reply_destroy_us=100 cb_us=100 total_us=12400 payload_bytes=11850000",
                        "FRAME_TRACE sfb_listener ts_wall_us=1000500000 sfb_seq=3 transport_seq=3 surface_id=2 width=1170 height=2532 lookup_us=200 export_us=12000 export_copy_us=1500 export_send_us=4500 export_sha256_us=5500 reply_destroy_us=100 cb_us=100 total_us=12400 payload_bytes=11850000",
                        "FRAME_TRACE sfb_listener ts_wall_us=1003050000 sfb_seq=4 transport_seq=4 surface_id=2 width=1170 height=2532 lookup_us=200 export_us=12000 export_copy_us=1500 export_send_us=4500 export_sha256_us=5500 reply_destroy_us=100 cb_us=100 total_us=12400 payload_bytes=11850000",
                        "FRAME_TRACE sfb_listener ts_wall_us=1003300000 sfb_seq=5 transport_seq=5 surface_id=2 width=1170 height=2532 lookup_us=200 export_us=12000 export_copy_us=1500 export_send_us=4500 export_sha256_us=5500 reply_destroy_us=100 cb_us=100 total_us=12400 payload_bytes=11850000",
                    ]
                )
                + "\n"
            )
            (ev / "frames/relay-trace.jsonl").write_text(
                "\n".join(
                    json.dumps(row)
                    for row in (
                        {"seq": 1, "ts_wall_us": 950060000, "ts_mono_us": 10000000, "feed_us": 200, "prev_forward_us": 300, "enqueued": True},
                        {"seq": 2, "ts_wall_us": 1000260000, "ts_mono_us": 60200000, "feed_us": 200, "prev_forward_us": 400, "enqueued": True},
                        {"seq": 3, "ts_wall_us": 1000510000, "ts_mono_us": 60450000, "feed_us": 200, "prev_forward_us": 400, "enqueued": False},
                        {"seq": 4, "ts_wall_us": 1003060000, "ts_mono_us": 63000000, "feed_us": 200, "prev_forward_us": 400, "enqueued": True},
                        {"seq": 5, "ts_wall_us": 1003310000, "ts_mono_us": 63250000, "feed_us": 200, "prev_forward_us": 400, "enqueued": False},
                    )
                )
                + "\n"
            )

            report = afa.analyze_evidence_dir(ev)
            self.assertEqual(report["full_run"]["frame_count"], 5)
            self.assertEqual(report["boot"]["frame_count"], 1)
            self.assertEqual(report["interactive"]["frame_count"], 4)
            self.assertEqual(report["interactive"]["submits_count"], 2)
            # Active burst deltas (< 1000ms) are 250ms and 250ms; 2550ms gap excluded from active_median
            self.assertAlmostEqual(report["interactive"]["sfb_cadence"]["active_median_dt_ms"], 250.0)
            self.assertAlmostEqual(report["interactive"]["sfb_cadence"]["median_dt_ms"], 250.0)
            self.assertEqual(len(report["per_app"]), 2)
            self.assertTrue((ev / "frame-attribution.json").is_file())
            md = (ev / "frame-attribution.md").read_text()
            self.assertIn("wait_until_completed", md)
            self.assertIn("buffer_dirty_hashing_128", md)
            self.assertIn("export_rect_copy", md)
            self.assertIn("export_unix_sock_write", md)
            self.assertIn("export_sha256_and_log", md)

    def test_capture_write_frame_trace_opt_in_only(self):
        payload = b"\x10\x20\x30\xff" * 4
        hdr = HEADER.pack(0x46535358, 1, 48, 0, 1, 2, 2, 8, 0x52474241, len(payload))
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "frames"
            out.mkdir()
            with patch("tools.capture_display_frames.window_capture", return_value={"skipped": "env_disabled"}):
                with patch.dict(os.environ, {"XSIM_FRAME_TRACE": "0", "XSIM_SKIP_WINDOW_CAPTURE": "1"}):
                    m_off, _ = write_captured_frame(out, 1, hdr, payload, "milestone", 100.0, None)
                self.assertNotIn("frame_trace", m_off)

                with patch.dict(os.environ, {"XSIM_FRAME_TRACE": "1", "XSIM_SKIP_WINDOW_CAPTURE": "1"}):
                    m_on, _ = write_captured_frame(out, 2, hdr, payload, "milestone", 100.0, None)
                self.assertIn("frame_trace", m_on)
                self.assertGreaterEqual(m_on["frame_trace"]["write_png_us"], 0)
                self.assertEqual(m_on["frame_trace"]["payload_bytes"], len(payload))


if __name__ == "__main__":
    unittest.main()
