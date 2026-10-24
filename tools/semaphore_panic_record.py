#!/usr/bin/env python3
"""Strict offline reader for the bounded semaphore fatal recorder.

V1 lines contain printable ASCII tokens separated by one space and end in LF.
Every schema key is required; key order is arbitrary. Each line is at most
2048 bytes including LF. A capture contains at most one ready line followed by
at most one fatal record, with identical build/server_pid/server_start fields.

build is a source/build fingerprint, not a recursive binary hash. Binary
identity and source_line mapping must be supplied externally. caller_pc is an
opaque candidate runtime return address, not an authenticated caller. In
particular executor_task and impersonated_task are opaque DarlingServer::Process
association pointers, not dereferenced XNU task IDs. All pointer fields remain
strings; this reader never resolves them or assigns ownership or cause.

The writer records continuation references as released-reference and its two
internal blocking sites as held-reference. The parser preserves lifetime as
reported and does not turn it into proof that an object is still alive.

Missing, partial, malformed and readiness-only captures are censored and
inconclusive. A complete ready/fatal pair establishes only a record observation.
No input establishes an absence of panic. Inspect an offline copy after the
server exits; this tool never attaches to or reads a running process.
"""

import argparse
import json
from pathlib import Path
import re


MAX_LINE_BYTES = 2048
MAX_CAPTURE_BYTES = 2 * MAX_LINE_BYTES
READY_HEADER = "XSIM_SEMAPHORE_PANIC_READY_V1"
RECORD_HEADER = "XSIM_SEMAPHORE_PANIC_RECORD_V1"
SITES = frozenset(("continuation", "signal-semaphore-died", "blocking-handoff",
                   "external-converter"))
IDENTITY_FIELDS = ("build", "server_pid", "server_start")
POINTER_FIELDS = ("executor", "executor_task", "impersonated", "impersonated_task",
                  "wait_thread", "wait_semaphore", "signal_semaphore")
TID_FIELDS = ("executor_tid", "executor_nstid", "impersonated_tid",
              "impersonated_nstid")
READY_FIELDS = frozenset((*IDENTITY_FIELDS, "max_records", "max_bytes"))
RECORD_FIELDS = frozenset((*IDENTITY_FIELDS, *POINTER_FIELDS, *TID_FIELDS,
                          "raw", "site", "source_line", "caller_pc", "linux_tid",
                          "lifetime", "request", "owner", "owner_lifetime",
                          "sink", "censoring"))


class ParseError(ValueError):
    """The input fails the finite V1 wire schema."""


def _integer(value, key, lower, upper, signed=False):
    # Bound digit conversion independently of Python's configurable digit limit.
    if len(value) > 21 or not re.fullmatch(r"[+-]?[0-9]+" if signed else r"[0-9]+", value):
        raise ParseError(f"{key}: invalid decimal integer")
    number = int(value, 10)
    if not lower <= number <= upper:
        raise ParseError(f"{key}: outside [{lower}, {upper}]")
    return number


def _hex(value, key):
    if not re.fullmatch(r"0x[0-9a-fA-F]{1,16}", value):
        raise ParseError(f"{key}: expected 0x hex of at most 64 bits")
    return value


def parse_line(raw):
    """Return a flat dict with kind='ready' or 'record', or raise ParseError.

    Decimal values become integers, including negative raw values. UNKNOWN and
    opaque addresses stay strings. Input must be bytes including its final LF.
    """
    if not isinstance(raw, bytes):
        raise TypeError("parse_line requires bytes")
    if not 1 <= len(raw) <= MAX_LINE_BYTES:
        raise ParseError("line must contain 1..2048 bytes including LF")
    if raw[-1:] != b"\n":
        raise ParseError("missing LF terminator; partial or truncated line")
    if any(byte < 32 or byte > 126 for byte in raw[:-1]):
        raise ParseError("line must contain printable ASCII and one final LF")
    tokens = raw[:-1].decode("ascii").split(" ")
    if "" in tokens:
        raise ParseError("tokens require exactly one separating space")
    header = tokens[0]
    if header == READY_HEADER:
        fields, kind = READY_FIELDS, "ready"
    elif header == RECORD_HEADER:
        fields, kind = RECORD_FIELDS, "record"
    else:
        raise ParseError("unknown V1 header")
    row = {}
    for token in tokens[1:]:
        if token.count("=") != 1:
            raise ParseError("expected key=value token")
        key, value = token.split("=", 1)
        if key not in fields:
            raise ParseError(f"unknown key: {key}")
        if key in row:
            raise ParseError(f"duplicate key: {key}")
        if not value:
            raise ParseError(f"{key}: empty value")
        row[key] = value
    missing = fields - row.keys()
    if missing:
        raise ParseError("missing keys: " + ",".join(sorted(missing)))
    if not re.fullmatch(r"[0-9a-f]{64}", row["build"]):
        raise ParseError("build: expected 64 lowercase hex characters")
    row["server_pid"] = _integer(row["server_pid"], "server_pid", 1, 2**31 - 1)
    if row["server_start"] != "UNKNOWN":
        row["server_start"] = _integer(row["server_start"], "server_start", 1, 2**64 - 1)
    if kind == "ready":
        for key, expected in (("max_records", "1"), ("max_bytes", "2048")):
            if row[key] != expected:
                raise ParseError(f"{key}: expected {expected}")
            row[key] = int(expected)
    else:
        row["raw"] = _integer(row["raw"], "raw", -(2**31), 2**31 - 1, signed=True)
        for key in ("source_line", "linux_tid"):
            row[key] = _integer(row[key], key, 1, 2**31 - 1)
        row["caller_pc"] = _hex(row["caller_pc"], "caller_pc")
        for key in POINTER_FIELDS:
            if row[key] != "UNKNOWN":
                row[key] = _hex(row[key], key)
        for key in TID_FIELDS:
            if row[key] != "UNKNOWN":
                row[key] = _integer(row[key], key, -(2**63), 2**63 - 1, signed=True)
        if row["site"] not in SITES:
            raise ParseError("site: unknown call site")
        if row["lifetime"] not in ("held-reference", "released-reference", "UNKNOWN"):
            raise ParseError("lifetime: unknown reference lifetime")
        for key, expected in (("request", "UNKNOWN"), ("owner", "UNKNOWN"),
                              ("owner_lifetime", "UNKNOWN"), ("sink", "single-write"),
                              ("censoring", "possible-on-write-failure")):
            if row[key] != expected:
                raise ParseError(f"{key}: expected {expected}")
    return dict(kind=kind, **row)


def parse_capture(raw):
    """Assess bytes or None without making an absence or causal claim.

    Syntax errors reject the offending line, retained as an issue. Other valid
    lines remain visible for inspection but are not an accepted complete pair
    when issues exist. No unterminated line is accepted as a record.
    """
    if raw is not None and not isinstance(raw, bytes):
        raise TypeError("parse_capture requires bytes or None")
    result = dict(status="censored-inconclusive", censored=True, ready=None,
                  record=None, issues=[], panic_absence_established=False,
                  censoring="possible-on-write-failure")
    issues = result["issues"]
    if raw is None:
        issues.append("missing-file; disabled state or write failure cannot be inferred")
        return result
    if not raw:
        issues.append("empty-file")
        return result
    if len(raw) > MAX_CAPTURE_BYTES:
        issues.append("capture exceeds 4096-byte bound")
        return result
    # Split only on LF. Other control characters are rejected by parse_line.
    lines = raw.split(b"\n")
    if lines[-1]:
        issues.append("partial or truncated trailing line")
    complete_lines = lines[:-1]
    if len(complete_lines) > 2:
        issues.append("capture exceeds two-line bound")
        return result
    for index, line in enumerate(complete_lines, 1):
        try:
            row = parse_line(line + b"\n")
        except ParseError as error:
            issues.append(f"line {index}: {error}")
            continue
        kind = row["kind"]
        if result[kind] is not None:
            issues.append(f"duplicate {kind} line")
        else:
            if kind == "ready" and result["record"] is not None:
                issues.append("ready line follows fatal record")
            result[kind] = row
    ready, record = result["ready"], result["record"]
    if ready is None:
        issues.append("readiness unobserved")
    if record is None:
        issues.append("complete fatal record unobserved; absence is inconclusive")
    if ready is not None and record is not None:
        for key in IDENTITY_FIELDS:
            if ready[key] != record[key]:
                issues.append(f"ready/fatal identity mismatch: {key}")
    if not issues:
        result.update(status="fatal-record-observed", censored=False)
    return result


def read_capture(path):
    """Read at most 4097 bytes, so an oversized input cannot cause an unbounded read."""
    try:
        with Path(path).open("rb") as stream:
            return parse_capture(stream.read(MAX_CAPTURE_BYTES + 1))
    except FileNotFoundError:
        return parse_capture(None)
    except OSError as error:
        result = parse_capture(None)
        result["issues"] = [f"capture unreadable: {error}"]
        return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path, help="offline recorder sink copy")
    args = parser.parse_args(argv)
    result = read_capture(args.capture)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "fatal-record-observed" else 2


if __name__ == "__main__":
    raise SystemExit(main())
