"""Synthetic offline V1 parser fixtures. No original incident is reproduced."""

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "semaphore_panic_record", ROOT / "tools/semaphore_panic_record.py")
reader = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(reader)

# All identities, PCs and fingerprints below are invented test data.
SYNTHETIC_IDENTITY = dict(build="a" * 64, server_pid="123", server_start="456")


def ready_line(**changes):
    row = dict(SYNTHETIC_IDENTITY, max_records="1", max_bytes="2048")
    row.update(changes)
    return wire(reader.READY_HEADER, row)


def record_line(**changes):
    row = dict(SYNTHETIC_IDENTITY, raw="-1", site="continuation", source_line="660",
               caller_pc="0x123abc", linux_tid="789", lifetime="released-reference",
               request="UNKNOWN", owner="UNKNOWN", owner_lifetime="UNKNOWN",
               sink="single-write", censoring="possible-on-write-failure")
    row.update({key: "UNKNOWN" for key in (*reader.POINTER_FIELDS, *reader.TID_FIELDS)})
    row.update(changes)
    return wire(reader.RECORD_HEADER, row)


def wire(header, row):
    return (header + " " + " ".join(f"{key}={value}" for key, value in row.items()) + "\n").encode("ascii")


class SemaphorePanicRecordTests(unittest.TestCase):
    def assert_censored(self, raw):
        result = reader.parse_capture(raw)
        self.assertEqual(result["status"], "censored-inconclusive")
        self.assertTrue(result["censored"])
        self.assertFalse(result["panic_absence_established"])
        self.assertTrue(result["issues"])
        return result

    def test_complete_synthetic_pair(self):
        result = reader.parse_capture(ready_line() + record_line())
        self.assertEqual(result["status"], "fatal-record-observed")
        self.assertFalse(result["censored"])
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["record"]["raw"], -1)
        self.assertFalse(result["panic_absence_established"])
        self.assertEqual(result["censoring"], "possible-on-write-failure")

    def test_signed_int32_is_preserved_without_normalization(self):
        for value in (-(2**31), -111, -1, 0, 1, 2, 3, 10, 2**31 - 1):
            with self.subTest(raw=value):
                self.assertEqual(reader.parse_line(record_line(raw=str(value)))["raw"], value)
        self.assertEqual(reader.parse_line(record_line(raw="+10"))["raw"], 10)
        for value in (str(-(2**31) - 1), str(2**31), "1.0", "0x10", "--1", "1e2", "UNKNOWN"):
            with self.subTest(raw=value), self.assertRaises(reader.ParseError):
                reader.parse_line(record_line(raw=value))

    def test_all_four_sites_are_distinct_and_source_lines_are_external(self):
        for site in sorted(reader.SITES):
            with self.subTest(site=site):
                row = reader.parse_line(record_line(site=site, source_line="999"))
                self.assertEqual(row["site"], site)
                self.assertEqual(row["source_line"], 999)
        with self.assertRaises(reader.ParseError):
            reader.parse_line(record_line(site="semaphore_block"))

    def test_unknown_and_opaque_values_preserved(self):
        row = reader.parse_line(record_line(executor="0x0", executor_task="0xABCDEF",
                                           caller_pc="0xFFFFFFFFFFFFFFFF"))
        self.assertEqual(row["executor"], "0x0")
        self.assertEqual(row["executor_task"], "0xABCDEF")
        self.assertEqual(row["caller_pc"], "0xFFFFFFFFFFFFFFFF")
        for key in ("owner", "owner_lifetime", "request", "impersonated", "wait_thread"):
            self.assertEqual(row[key], "UNKNOWN")
        for lifetime in ("held-reference", "released-reference", "UNKNOWN"):
            self.assertEqual(reader.parse_line(record_line(lifetime=lifetime))["lifetime"], lifetime)

    def test_positive_int32_bounds(self):
        for key in ("server_pid", "linux_tid", "source_line"):
            for value in ("1", str(2**31 - 1)):
                with self.subTest(key=key, value=value):
                    self.assertEqual(reader.parse_line(record_line(**{key: value}))[key], int(value))
            for value in ("0", "-1", str(2**31), "UNKNOWN"):
                with self.subTest(key=key, value=value), self.assertRaises(reader.ParseError):
                    reader.parse_line(record_line(**{key: value}))

    def test_start_tick_uint64_and_unknown_bounds(self):
        for value in ("1", str(2**64 - 1), "UNKNOWN"):
            row = reader.parse_line(ready_line(server_start=value))
            self.assertEqual(row["server_start"], value if value == "UNKNOWN" else int(value))
        for value in ("0", "-1", str(2**64), "1" * 100):
            with self.subTest(value=value), self.assertRaises(reader.ParseError):
                reader.parse_line(ready_line(server_start=value))

    def test_identity_tid_int64_bounds(self):
        for key in reader.TID_FIELDS:
            for value in (str(-(2**63)), "-1", "0", str(2**63 - 1), "UNKNOWN"):
                with self.subTest(key=key, value=value):
                    row = reader.parse_line(record_line(**{key: value}))
                    self.assertEqual(row[key], value if value == "UNKNOWN" else int(value))
            for value in (str(-(2**63) - 1), str(2**63), "none"):
                with self.subTest(key=key, value=value), self.assertRaises(reader.ParseError):
                    reader.parse_line(record_line(**{key: value}))

    def test_hex_bounds_and_unknown_pc_rejection(self):
        for key in ("caller_pc", *reader.POINTER_FIELDS):
            for value in ("0x", "0x10000000000000000", "123", "0x-1", "0xGG"):
                with self.subTest(key=key, value=value), self.assertRaises(reader.ParseError):
                    reader.parse_line(record_line(**{key: value}))
        with self.assertRaises(reader.ParseError):
            reader.parse_line(record_line(caller_pc="UNKNOWN"))

    def test_unknown_request_and_owners_are_mandatory(self):
        for key in ("request", "owner", "owner_lifetime"):
            for value in ("0x1", "0", "held-reference", "none"):
                with self.subTest(key=key, value=value), self.assertRaises(reader.ParseError):
                    reader.parse_line(record_line(**{key: value}))

    def test_required_keys_unknown_keys_duplicates_and_reordering(self):
        for line in (ready_line(), record_line()):
            tokens = line[:-1].split(b" ")
            expected = reader.parse_line(line)
            reordered = b" ".join([tokens[0], *reversed(tokens[1:])]) + b"\n"
            self.assertEqual(reader.parse_line(reordered), expected)
            for token in tokens[1:]:
                with self.subTest(token=token), self.assertRaises(reader.ParseError):
                    reader.parse_line(b" ".join(t for t in tokens if t != token) + b"\n")
            for suffix in (b" unexpected=1\n", b" " + tokens[1] + b"\n", b" owner\n", b" =x\n"):
                with self.subTest(suffix=suffix), self.assertRaises(reader.ParseError):
                    reader.parse_line(line[:-1] + suffix)

    def test_malformed_ascii_spacing_terminator_and_header(self):
        base = record_line()
        for line in (base[:-1], base + b"\n", base.replace(b" ", b"  ", 1), b" " + base,
                     base[:-1] + b" \n", base.replace(b" ", b"\t", 1), base[:-1] + b"\r\n",
                     base.replace(b"raw=-1", b"raw=\x001"), base.replace(b"raw=-1", b"raw=\xff1"),
                     base.replace(b"raw=-1", b"raw="), base.replace(b"raw=-1", b"raw=x=y"),
                     base.replace(b"RECORD_V1", b"RECORD_V2"), b"\n", b""):
            with self.subTest(line=line), self.assertRaises(reader.ParseError):
                reader.parse_line(line)

    def test_fixed_values_and_fingerprint(self):
        for key, value in (("build", "A" * 64), ("build", "a" * 63), ("build", "g" * 64),
                           ("sink", "stdio"), ("censoring", "none"), ("lifetime", "alive")):
            with self.subTest(key=key, value=value), self.assertRaises(reader.ParseError):
                reader.parse_line(record_line(**{key: value}))
        for key, value in (("max_records", "2"), ("max_bytes", "2049"), ("max_records", "01")):
            with self.subTest(key=key), self.assertRaises(reader.ParseError):
                reader.parse_line(ready_line(**{key: value}))

    def test_line_and_capture_bounds(self):
        with self.assertRaisesRegex(reader.ParseError, "2048"):
            reader.parse_line(b"X" * 2048 + b"\n")
        self.assertIn("4096", self.assert_censored(b"X" * 4097)["issues"][0])
        self.assert_censored(ready_line() + record_line() + b"\n")
        self.assert_censored(ready_line() + record_line() + record_line())

    def test_missing_empty_readiness_only_and_fatal_only_are_censored(self):
        for raw in (None, b"", ready_line(), record_line()):
            with self.subTest(raw=raw):
                self.assert_censored(raw)
        result = self.assert_censored(record_line())
        self.assertEqual(result["record"]["raw"], -1)
        self.assertIsNone(result["ready"])

    def test_every_partial_write_prefix_is_censored(self):
        complete = ready_line() + record_line()
        for length in range(len(complete)):
            with self.subTest(length=length):
                self.assert_censored(complete[:length])
        result = self.assert_censored(complete[:-1])
        self.assertIsNotNone(result["ready"])
        self.assertIsNone(result["record"])

    def test_duplicate_reversed_malformed_and_mismatched_pairs_are_censored(self):
        for raw in (ready_line() * 2, record_line() * 2, record_line() + ready_line(),
                    b"bad\n" + record_line(), ready_line() + b"bad\n",
                    ready_line() + record_line(server_pid="124"),
                    ready_line() + record_line(server_start="UNKNOWN"),
                    ready_line() + record_line(build="b" * 64),
                    ready_line() + record_line() + b"partial"):
            with self.subTest(raw=raw):
                self.assert_censored(raw)

    def test_unknown_start_can_match_but_is_not_authenticated(self):
        result = reader.parse_capture(ready_line(server_start="UNKNOWN") + record_line(server_start="UNKNOWN"))
        self.assertEqual(result["status"], "fatal-record-observed")
        self.assertEqual(result["record"]["server_start"], "UNKNOWN")

    def test_path_read_is_bounded_and_missing_is_censored(self):
        stream = mock.MagicMock()
        stream.__enter__.return_value = stream
        stream.read.return_value = b"X" * (reader.MAX_CAPTURE_BYTES + 1)
        with mock.patch.object(Path, "open", return_value=stream):
            result = reader.read_capture("synthetic")
        self.assertTrue(result["censored"])
        stream.read.assert_called_once_with(4097)
        with mock.patch.object(Path, "open", side_effect=FileNotFoundError):
            self.assertTrue(reader.read_capture("synthetic-missing")["censored"])
        with mock.patch.object(Path, "open", side_effect=PermissionError("synthetic denied")):
            result = reader.read_capture("synthetic-unreadable")
        self.assertIn("unreadable", result["issues"][0])

    def test_cli_exit_status_and_json(self):
        with tempfile.TemporaryDirectory(dir=ROOT / ".cache/large") as directory:
            path = Path(directory) / "synthetic.capture"
            for raw, expected in ((ready_line() + record_line(), 0), (ready_line(), 2), (b"bad\n", 2)):
                path.write_bytes(raw)
                run = subprocess.run([sys.executable, str(ROOT / "tools/semaphore_panic_record.py"), str(path)],
                                     capture_output=True, text=True, timeout=5)
                self.assertEqual(run.returncode, expected, run.stderr)
                self.assertFalse(json.loads(run.stdout)["panic_absence_established"])


if __name__ == "__main__":
    unittest.main()
