#!/usr/bin/env python3
"""Observe darlingserver microthread-stack growth and record who holds the stacks.

Subcommands:
  set-log-level  wait for <tree>/server-log-level to appear, then rewrite it.
  watch          poll a server's /proc status until a growth threshold is hit.
  scan           read a stopped server's memory: sample microthread stacks, find
                 the Thread object owning each, its shared_ptr counts, and every
                 other pointer to it.

`scan` reads /proc/<pid>/maps and /proc/<pid>/mem and writes nothing to the
process. It runs inside the server's container as root.
"""
from __future__ import annotations

import argparse
import json
import random
import struct
import sys
import time
from pathlib import Path

STACK_SIZE = 64 * 1024
CHUNK = 32 * 1024 * 1024
WINDOW = 20480


def parse_maps(text: str) -> dict:
    """Classify mappings into microthread stacks, other writable anonymous
    regions, and the server image."""
    stacks, anon, image = [], [], []
    for line in text.splitlines():
        f = line.split()
        if len(f) < 5:
            continue
        a, b = (int(x, 16) for x in f[0].split("-"))
        path = f[5] if len(f) > 5 else ""
        if path.endswith("/darlingserver"):
            image.append((a, b, f[1]))
        if not f[1].startswith("rw"):
            continue
        if not path and b - a == STACK_SIZE:
            stacks.append(a)
        elif not path or path == "[heap]" or path.endswith("/darlingserver"):
            anon.append((a, b))
    return {"stacks": stacks, "anon": anon, "image": image}


def find_aligned(data: bytes, base: int, needles: dict[bytes, int]) -> list[tuple[int, int]]:
    """Return (address, needle value) for each 8-byte-aligned occurrence."""
    hits = []
    for pat, value in needles.items():
        at = data.find(pat)
        while at >= 0:
            if (base + at) % 8 == 0:
                hits.append((base + at, value))
            at = data.find(pat, at + 1)
    return hits


def find_object_base(window: bytes, window_addr: int, hit_addr: int) -> int | None:
    """Locate the make_shared object containing hit_addr.

    enable_shared_from_this stores {object pointer, control block pointer};
    make_shared places the object 16 bytes after its control block, so the
    pair reads (p, p - 16) with p at or below the hit.
    """
    words = struct.unpack(f"<{len(window) // 8}Q", window[: len(window) // 8 * 8])
    best = None
    for i in range(len(words) - 1):
        p, c = words[i], words[i + 1]
        addr = window_addr + i * 8
        if p and c == p - 16 and p <= addr and p <= hit_addr and hit_addr - p < WINDOW:
            if best is None or p > best:
                best = p
    return best


def growth_reason(vm_data_kb: int, rss_swap_kb: int, elapsed: float, *,
                  max_data_kb: int, max_rss_swap_kb: int, max_seconds: float) -> str | None:
    if vm_data_kb >= max_data_kb:
        return "vm-data"
    if rss_swap_kb >= max_rss_swap_kb:
        return "rss-plus-swap"
    if elapsed >= max_seconds:
        return "timeout"
    return None


def read_status(pid: int) -> dict[str, int]:
    out = {}
    for line in Path(f"/proc/{pid}/status").read_text().splitlines():
        k, _, v = line.partition(":")
        if k in ("VmData", "VmRSS", "VmSwap"):
            out[k] = int(v.split()[0])
    return out


def cmd_set_log_level(args) -> int:
    path = Path(args.tree) / "server-log-level"
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        if path.exists():
            path.write_text(args.level + "\n")
            print(json.dumps({"path": str(path), "level": args.level, "unix": time.time()}))
            return 0
        time.sleep(0.1)
    print("server-log-level never appeared", file=sys.stderr)
    return 1


def cmd_watch(args) -> int:
    started = time.time()
    reason = None
    with open(args.out, "a") as log:
        while reason is None:
            try:
                s = read_status(args.pid)
            except (FileNotFoundError, ProcessLookupError):
                reason = "server-exited"
                break
            if len(s) < 3:
                reason = "server-exited"
                break
            elapsed = time.time() - started
            log.write(json.dumps({"unix": time.time(), **s}) + "\n")
            log.flush()
            reason = growth_reason(
                s["VmData"], s["VmRSS"] + s["VmSwap"], elapsed,
                max_data_kb=args.max_data_gib * 1048576,
                max_rss_swap_kb=args.max_rss_swap_gib * 1048576,
                max_seconds=args.max_seconds,
            )
            if reason is None:
                time.sleep(args.interval)
    print(json.dumps({"reason": reason, "elapsed_seconds": time.time() - started}))
    return 0


def scan_regions(mem, regions, needles):
    hits = []
    for a, b in regions:
        pos = a
        while pos < b:
            n = min(CHUNK, b - pos)
            try:
                mem.seek(pos)
                data = mem.read(n)
            except OSError:
                data = b""
            if data:
                hits.extend(find_aligned(data, pos, needles))
            pos += n
    return hits


def read_words(mem, addr: int, count: int) -> list[int]:
    try:
        mem.seek(addr)
        data = mem.read(count * 8)
    except OSError:
        return []
    return list(struct.unpack(f"<{len(data) // 8}Q", data[: len(data) // 8 * 8]))


def cmd_scan(args) -> int:
    maps = parse_maps(Path(f"/proc/{args.pid}/maps").read_text())
    stacks = maps["stacks"]
    stack_set = set(stacks)
    random.seed(args.seed)
    picked = random.sample(stacks, min(args.samples, len(stacks)))
    mem = open(f"/proc/{args.pid}/mem", "rb", 0)
    result = {
        "pid": args.pid,
        "stack_mappings": len(stacks),
        "image": maps["image"],
        "anon_bytes": sum(b - a for a, b in maps["anon"]),
        "objects": [],
    }
    owners = scan_regions(mem, maps["anon"], {struct.pack("<Q", s): s for s in picked})
    objects = {}
    for addr, stack in owners:
        waddr = addr - WINDOW
        mem.seek(waddr)
        window = mem.read(WINDOW + 64)
        base = find_object_base(window, waddr, addr)
        entry = {"stack": stack, "stack_field_at": addr, "object": base}
        if base is not None:
            ctrl = read_words(mem, base - 16, 2)
            if len(ctrl) == 2:
                entry["use_count"] = ctrl[1] & 0xFFFFFFFF
                entry["weak_count"] = ctrl[1] >> 32
                entry["ctrl_vptr"] = ctrl[0]
            entry["object_words"] = read_words(mem, base, args.object_words)
            entry["stack_field_offset"] = addr - base
            objects[base] = entry
        result["objects"].append(entry)
    needles = {}
    for base in objects:
        needles[struct.pack("<Q", base)] = base
    all_regions = maps["anon"] + [(s, s + STACK_SIZE) for s in stacks]
    for addr, base in scan_regions(mem, all_regions, needles):
        if base <= addr < base + 8 * args.object_words:
            where = "self"
        elif (addr & ~(STACK_SIZE - 1)) in stack_set or any(s <= addr < s + STACK_SIZE for s in ()):
            where = "stack"
        else:
            where = "heap"
        stack_base = next((s for s in (addr - addr % 4096 - k * 4096 for k in range(16)) if s in stack_set), None)
        if stack_base is not None:
            where = "stack"
        holder = {
            "at": addr,
            "where": where,
            "stack_base": stack_base,
            "own_stack": stack_base == objects[base]["stack"],
            "context_addr": addr - 64,
            "context": read_words(mem, addr - 64, 20),
        }
        objects[base].setdefault("holders", []).append(holder)
    json.dump(result, sys.stdout)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("set-log-level")
    s.add_argument("tree")
    s.add_argument("level", choices=("debug", "warning"))
    s.add_argument("--timeout", type=float, default=900)
    s.set_defaults(fn=cmd_set_log_level)
    w = sub.add_parser("watch")
    w.add_argument("pid", type=int)
    w.add_argument("out")
    w.add_argument("--max-data-gib", type=float, default=10)
    w.add_argument("--max-rss-swap-gib", type=float, default=6)
    w.add_argument("--max-seconds", type=float, default=1500)
    w.add_argument("--interval", type=float, default=2)
    w.set_defaults(fn=cmd_watch)
    c = sub.add_parser("scan")
    c.add_argument("pid", type=int)
    c.add_argument("--samples", type=int, default=6)
    c.add_argument("--seed", type=int, default=1)
    c.add_argument("--object-words", type=int, default=2200)
    c.set_defaults(fn=cmd_scan)
    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
