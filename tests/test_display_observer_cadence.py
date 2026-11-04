"""Synthetic offline listener/receipt cases, using the retained C trace schema."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from tools import analyze_display_observer_cadence as cadence


def presentation(sequence, timestamp, *, seed=None, payload=None, rect="226,1455,718,12",
                 transfer=0, exported=0, surface=1376257, audit_pid=103):
    """Authored fixture, never an original Apple presentation receipt."""
    seed = sequence if seed is None else seed
    payload = cadence.digest(str(sequence).encode()) if payload is None else payload
    return (
        f"SFB presentation raw: host_pid=27 message_size=292 descriptors=1 segment_length=200 sequence={sequence} timestamp={timestamp} presentation_flags=24 rect0_u32={rect} rect1_u32={rect} words_56_60_64_76=1,1,{surface},0 surface_descriptor_index=0 fence_descriptor_index=4294967295\n"
        f"SFB descriptor raw: host_pid=27 sequence={sequence} index=0 bytes=031300000000000000001100\n"
        f"SFB presentation surface: host_pid=27 sequence={sequence} surface_port=4867 surface_id={surface} width=1170 height=2532 stride=4864 format=0x42475241\n"
        f"SFB frame provenance: host_pid=27 transport_sequence={sequence} sfb_sequence={sequence} timestamp={timestamp} presentation_flags=24 surface_id={surface} seed={seed} width=1170 height=2532 stride=4864 format=0x42475241 flags=0 identity_canvas=1 payload_bytes=12315648 payload_sha256={payload} transfer_result={transfer} audit_available=1 audit_pid={audit_pid} audit_generation=138 audit=4294967295,1000,1000,1000,1000,{audit_pid},0,138\n"
        f"Apple SimFramebuffer presentation exported: {exported}\n"
    )


class ObserverCadenceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.base = Path(self.directory.name)
        self.offset = 2**60  # Absolute ticks must never round through a float.
        self.times = (0, 50, 100, 125, 150, 175, 200, 250, 300)
        self.data = self.stream()
        life = dict(boot_id="synthetic-boot", pid_namespace="pid:[fixture]", provider_sha256="a" * 64,
                    processes={role: dict(pid=100 + i, birth=str(1000 + i), darwin_pid=pid,
                        image_sha256=str(i + 1) * 64, label=role, audit_generation=138)
                        for i, (role, pid) in enumerate(zip(cadence.ROLES, (27, 103, 104, 430)))})
        self.bundle = dict(clock=dict(name="sfb_timestamp", ticks_per_second=10,
            basis="synthetic ten ticks/second clock fixture"), windows=[])
        for i, state in enumerate(("ON", "OFF", "ON")):
            def boundary(tick):
                return dict(timestamp=self.offset + tick, uncertainty_ticks=0,
                    in_flight_presentations=0,
                    debuggers=dict.fromkeys(("springboard", "backboardd"), "detached" if state == "OFF" else "attached"),
                    profile_interrupts=state == "ON", observer_configuration_sha256="b" * 64,
                    lifecycle=copy.deepcopy(life))
            self.bundle["windows"].append(dict(start=boundary(i * 100), end=boundary((i + 1) * 100),
                workload=dict(active_throughout=True, observer_state_constant_throughout=True,
                    capture_gaps=[], capture_start_timestamp=self.offset, capture_end_timestamp=self.offset + 300,
                    workload_id="client430-component-fixture",
                    phase="steady-progress-fixture", display_mode_sha256="c" * 64, configuration_sha256="d" * 64,
                    damage_basis="same raw rectangle words; synthetic x/y/width/height fixture",
                    continuity_basis="synthetic continuous workload receipt",
                    comparability_basis="synthetic same phase, geometry and damage fixture")))

    def stream(self, **kwargs):
        return "".join(presentation(i, self.offset + t, **kwargs) for i, t in enumerate(self.times, 1)).encode()

    def experiment(self, data=None):
        raw = (json.dumps(self.bundle) + "\n").encode()
        (self.base / "receipts.json").write_bytes(raw)
        def ref(pointer):
            return dict(path="receipts.json", sha256=cadence.digest(raw), pointer=pointer)
        return dict(schema="xsim-display-observer-cadence-v1", listener_sha256=cadence.digest(self.data if data is None else data),
                    clock=ref("/clock"), windows=[dict(label=label, observer=state,
                        **{k: ref(f"/windows/{i}/{k}") for k in ("start", "end", "workload")})
                        for i, (label, state) in enumerate(zip(("before", "off", "after"), ("ON", "OFF", "ON")))])

    def run_case(self, data=None):
        data = self.data if data is None else data
        return cadence.analyze(data, self.experiment(data), self.base)

    def inconclusive(self, result, text):
        self.assertEqual(result["assessment"], "inconclusive", result)
        self.assertIn(text, " ".join(result["reasons"]))
        self.assertEqual(result["timer_behavior"], "not assessed")
        self.assertEqual(result["springboard_frame"], "not established")

    def test_same_workload_reversible_rates_are_descriptive_and_boundaries_half_open(self):
        result = self.run_case()
        self.assertEqual(result["assessment"], "assessable", result["reasons"])
        self.assertEqual([w["successful_presentation_count"] for w in result["windows"]], [2, 4, 2])
        self.assertEqual([w["elapsed_seconds"] for w in result["windows"]], [10, 10, 10])
        self.assertEqual([w["successful_presentations_per_second"] for w in result["windows"]], [.2, .4, .2])
        self.assertEqual(result["measured_rate_ratios"], dict(off_over_on_before=2, off_over_on_after=2, on_after_over_on_before=1))
        self.assertTrue(result["off_rate_exceeds_both_on_windows"])
        self.assertEqual(result["records"][0]["timestamp"], self.offset)
        self.assertEqual(result["windows"][0]["intervals"]["ticks"]["median"], 50)
        self.assertEqual(result["windows"][1]["intervals"]["seconds"]["median"], 2.5)
        self.assertEqual(len(result["records"]), 9)  # end==300 retained, excluded from windows

    def test_unchanged_rate_is_assessable_without_timer_claim(self):
        self.times = (0, 50, 100, 150, 200, 250)
        result = self.run_case(self.stream())
        self.assertEqual(result["assessment"], "assessable")
        self.assertFalse(result["off_rate_exceeds_both_on_windows"])
        self.assertEqual(result["measured_rate_ratios"]["off_over_on_before"], 1)
        self.assertEqual(result["timer_behavior"], "not assessed")

    def test_uncontrolled_input_does_not_infer_experiment_or_seconds(self):
        result = cadence.analyze(self.data)
        self.inconclusive(result, "no explicit ON/OFF/ON")
        self.assertEqual(result["windows"], [])
        self.assertEqual(result["retained"]["successful_presentation_count"], 9)
        self.assertIsNone(result["retained"]["elapsed_seconds"])
        self.assertIsNone(result["retained"]["successful_presentations_per_second"])
        self.assertIsNone(result["retained"]["intervals"]["seconds"])
        self.assertEqual(result["retained"]["elapsed_ticks"], 300)

    def test_provenance_rectangle_seed_surface_and_descriptor_are_preserved(self):
        row = cadence.parse_listener(self.data)[0][0]
        self.assertEqual(row["rectangles_u32"], [(226, 1455, 718, 12)] * 2)
        self.assertEqual(row["frame"]["seed"], "1")
        self.assertEqual(row["surface"]["surface_id"], "1376257")
        self.assertEqual(row["raw"]["words_56_60_64_76"], "1,1,1376257,0")
        self.assertEqual(row["descriptors"][0]["fields"]["bytes"], "031300000000000000001100")

    def test_missing_and_failed_transfers_do_not_count_as_successful_presentations(self):
        for kwargs in (dict(transfer=5), dict(exported=9)):
            with self.subTest(kwargs=kwargs):
                data = self.stream(**kwargs)
                result = self.run_case(data)
                self.inconclusive(result, "failed/unjoined presentations")
                self.assertEqual(result["retained"]["request_count"], 9)
                self.assertEqual(result["retained"]["successful_presentation_count"], 0)
        data = self.data.replace(b"Apple SimFramebuffer presentation exported: 0\n", b"", 1)
        result = self.run_case(data)
        self.inconclusive(result, "missing export status")
        self.assertEqual(result["retained"]["successful_presentation_count"], 8)

    def test_update_entries_and_unrelated_lines_are_never_presentations(self):
        data = b'SimFramebuffer presentation listener ready as fixture\nXSIM_REGISTRATION_EVENT {"kind":"update_tick"}\n' + self.data
        result = self.run_case(data)
        self.assertEqual(result["retained"]["request_count"], 9)
        self.assertEqual(result["retained"]["successful_presentation_count"], 9)

    def test_sequence_gap_reset_and_duplicate_remain_inconclusive(self):
        for replacement in (b"sequence=10 ", b"sequence=1 ", b"sequence=0 "):
            with self.subTest(replacement=replacement):
                data = self.data.replace(b"sequence=2 ", replacement)
                self.inconclusive(self.run_case(data), "SFB sequence gap")

    def test_native_timestamp_reversal_or_duplicate_is_not_sorted_away(self):
        for tick in (self.offset, self.offset - 1):
            with self.subTest(tick=tick):
                data = self.data.replace(f"timestamp={self.offset + 50} ".encode(), f"timestamp={tick} ".encode())
                self.inconclusive(self.run_case(data), "native timestamps")

    def test_partial_line_and_mismatched_join_are_inconclusive(self):
        self.inconclusive(self.run_case(self.data.rstrip(b"\n")), "unterminated")
        data = self.data.replace(b"sfb_sequence=2 ", b"sfb_sequence=42 ", 1)
        self.inconclusive(self.run_case(data), "sequence differs")

    def test_changed_pid_birth_provider_image_or_namespace_is_inconclusive(self):
        for key, value in (("pid", 999), ("birth", "999"), ("image_sha256", "f" * 64)):
            with self.subTest(key=key):
                saved = copy.deepcopy(self.bundle)
                self.bundle["windows"][1]["start"]["lifecycle"]["processes"]["workload_client"][key] = value
                self.inconclusive(self.run_case(), "same_lifecycle_and_provider is false")
                self.bundle = saved
        for key, value in (("provider_sha256", "f" * 64), ("pid_namespace", "pid:[other]"), ("boot_id", "other-boot")):
            with self.subTest(key=key):
                saved = copy.deepcopy(self.bundle)
                self.bundle["windows"][2]["end"]["lifecycle"][key] = value
                self.inconclusive(self.run_case(), "same_lifecycle_and_provider is false")
                self.bundle = saved

    def test_unknown_client430_identity_cannot_become_springboard(self):
        self.bundle["windows"][1]["start"]["lifecycle"]["processes"]["workload_client"]["image_sha256"] = None
        self.inconclusive(self.run_case(), "unauthenticated lifecycle role: workload_client")

    def test_record_audit_pid_or_generation_must_match_authenticated_backboardd(self):
        self.inconclusive(self.run_case(self.stream(audit_pid=430)), "source audit identity")
        data = self.data.replace(b"audit_generation=138 ", b"audit_generation=139 ")
        self.inconclusive(self.run_case(data), "source audit identity")

    def test_idle_payloads_or_unadvancing_seeds_are_inconclusive(self):
        for kwargs in (dict(payload="e" * 64), dict(seed=0)):
            with self.subTest(kwargs=kwargs):
                self.inconclusive(self.run_case(self.stream(**kwargs)), "idle or insufficient")

    def test_changed_damage_and_workload_phase_are_inconclusive(self):
        # Only the middle window changes rectangle distribution; rate ratio stays 2.
        data = self.data.replace(presentation(4, self.offset + 125).encode(),
                            presentation(4, self.offset + 125, rect="0,0,1170,2532").encode())
        result = self.run_case(data)
        self.inconclusive(result, "same_damage_distribution is false")
        self.assertEqual(result["measured_rate_ratios"]["off_over_on_before"], 2)
        self.bundle["windows"][1]["workload"]["phase"] = "migration-transition"
        self.inconclusive(self.run_case(), "same_workload_and_phase is false")

    def test_active_workload_receipt_and_gap_free_capture_are_required(self):
        for key, value in (("active_throughout", False), ("capture_gaps", [dict(start=10, end=20)])):
            with self.subTest(key=key):
                saved = copy.deepcopy(self.bundle)
                self.bundle["windows"][1]["workload"][key] = value
                self.inconclusive(self.run_case(), "idle/unknown workload or capture gaps")
                self.bundle = saved

    def test_window_gaps_overlap_and_boundary_uncertainty_are_inconclusive(self):
        for shift in (-1, 1):
            with self.subTest(shift=shift):
                self.bundle["windows"][1]["start"]["timestamp"] = self.offset + 100 + shift
                self.inconclusive(self.run_case(), "window gap, overlap")
        self.bundle["windows"][1]["start"]["timestamp"] = self.offset + 100
        self.bundle["windows"][1]["end"]["uncertainty_ticks"] = 1
        self.inconclusive(self.run_case(), "ambiguous native-time boundary")

    def test_both_debuggers_and_profile_interrupts_must_be_off(self):
        for key in ("debugger", "profile"):
            with self.subTest(key=key):
                saved = copy.deepcopy(self.bundle)
                boundary = self.bundle["windows"][1]["end"]
                if key == "debugger":
                    boundary["debuggers"]["springboard"] = "attached"
                else:
                    boundary["profile_interrupts"] = True
                self.inconclusive(self.run_case(), "debugger states" if key == "debugger" else "profile interrupts")
                self.bundle = saved

    def test_reattach_configuration_must_match(self):
        self.bundle["windows"][2]["start"]["observer_configuration_sha256"] = "e" * 64
        self.inconclusive(self.run_case(), "same_observer_configuration is false")

    def test_on_profile_configuration_must_match_after_reattach(self):
        self.bundle["windows"][2]["start"]["profile_interrupts"] = False
        self.inconclusive(self.run_case(), "same_on_profile_interrupts is false")

    def test_boundary_snapshots_do_not_prove_window_was_debugger_free(self):
        self.bundle["windows"][1]["workload"]["observer_state_constant_throughout"] = False
        self.inconclusive(self.run_case(), "state not constant throughout window")

    def test_listener_coverage_must_include_the_full_window_not_just_presentations(self):
        self.bundle["windows"][2]["workload"]["capture_end_timestamp"] = self.offset + 250
        self.inconclusive(self.run_case(), "coverage does not span the full window")

    def test_boundary_cannot_split_in_flight_presentation(self):
        self.bundle["windows"][1]["start"]["in_flight_presentations"] = 1
        result = self.run_case()
        self.inconclusive(result, "boundary splits")
        self.assertEqual(len(result["windows"]), 3)  # Still retain every measured window.

    def test_missing_descriptor_and_audit_trailer_mismatch_are_inconclusive(self):
        line = "SFB descriptor raw: host_pid=27 sequence=1 index=0 bytes=031300000000000000001100\n"
        self.inconclusive(self.run_case(self.data.replace(line.encode(), b"", 1)), "descriptor records")
        data = self.data.replace(b"audit=4294967295,1000,1000,1000,1000,103,0,138", b"audit=4294967295,1000,1000,1000,1000,104,0,138", 1)
        self.inconclusive(self.run_case(data), "audit trailer identity mismatch")

    def test_empty_damage_and_replaced_surface_are_inconclusive(self):
        self.inconclusive(self.run_case(self.stream(rect="0,0,0,0")), "empty/ambiguous damage")
        data = self.data
        for i, t in enumerate(self.times, 1):
            if 100 <= t < 200:
                data = data.replace(presentation(i, self.offset + t).encode(),
                                    presentation(i, self.offset + t, surface=999).encode())
        self.inconclusive(self.run_case(data), "same_surface_set is false")

    def test_surface_seed_reset_and_clock_boundary_gap_stay_visible(self):
        data = self.data.replace(presentation(4, self.offset + 125).encode(),
                                presentation(4, self.offset + 125, seed=0).encode())
        self.inconclusive(self.run_case(data), "surface seed decreased/reset")
        self.bundle["windows"][1]["start"]["timestamp"] += 1
        result = self.run_case()
        self.inconclusive(result, "window gap, overlap")
        self.assertEqual(len(result["windows"]), 3)

    def test_pseudofiles_are_never_accepted_as_offline_evidence(self):
        for path in ("/proc/self/status", "/sys/kernel/uevent_seqnum"):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "not retained evidence"):
                cadence.retained_bytes(Path(path))

    def test_missing_or_changed_hash_pinned_receipt_is_inconclusive(self):
        experiment = self.experiment()
        (self.base / "receipts.json").write_text("{}")
        self.inconclusive(cadence.analyze(self.data, experiment, self.base), "evidence hash mismatch")
        (self.base / "receipts.json").unlink()
        self.inconclusive(cadence.analyze(self.data, experiment, self.base), "evidence incomplete/invalid")

    def test_native_clock_scale_is_never_guessed(self):
        for value in (0, -1, True, 10.0):
            with self.subTest(value=value):
                self.bundle["clock"]["ticks_per_second"] = value
                self.inconclusive(self.run_case(), "clock identity/scale unproved")

    def test_insufficient_data_and_empty_stream_stay_inconclusive(self):
        for data in (b"", presentation(1, self.offset).encode()):
            with self.subTest(length=len(data)):
                self.inconclusive(self.run_case(data), "no within-window presentation interval")

    def test_cli_reads_only_explicit_retained_inputs_and_emits_records(self):
        listener, experiment, output = [self.base / name for name in ("sfb.log", "experiment.json", "report.json")]
        listener.write_bytes(self.data)
        experiment.write_text(json.dumps(self.experiment()))
        command = [sys.executable, "-B", str(Path(cadence.__file__)), str(listener),
                   "--experiment", str(experiment), "--output", str(output)]
        run = subprocess.run(command, capture_output=True, text=True, timeout=10)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout)["assessment"], "assessable")
        self.assertEqual(len(json.loads(output.read_text())["records"]), 9)


if __name__ == "__main__":
    unittest.main()
