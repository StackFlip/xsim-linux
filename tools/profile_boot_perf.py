#!/usr/bin/env python3
"""Collect and report hardware-cycle perf samples for xsim-linux boot processes.

The ``collect`` subcommand runs inside the privileged container and attaches
per-thread ``perf_event_open`` ring buffers (no ptrace stops) to processes
matching ``--match``. The ``report`` subcommand runs on the host and resolves
kernel, ELF, standalone Mach-O, and ``dyld_sim_shared_cache_x86_64`` IPs into
human-readable exclusive and inclusive hotspot tables.
"""
from __future__ import annotations

import argparse
from bisect import bisect_right
import ctypes
import json
import mmap
import os
from pathlib import Path
import re
import struct
import subprocess
import time

SYS_PERF_EVENT_OPEN = 298
PERF_TYPE_HARDWARE = 0
PERF_TYPE_SOFTWARE = 1
PERF_COUNT_HW_CPU_CYCLES = 0
PERF_COUNT_SW_CPU_CLOCK = 0
PERF_SAMPLE_IP = 1 << 0
PERF_SAMPLE_TID = 1 << 1
PERF_SAMPLE_CALLCHAIN = 1 << 5
PERF_FLAG_EXCLUDE_HV = 1 << 6
PERF_FLAG_FREQ = 1 << 10
PERF_RECORD_SAMPLE = 9
PERF_CONTEXT_THRESHOLD = 0xFFFFFFFFFFFFFF00

PAGE_SIZE = 4096
RING_PAGES = 16
RING_SIZE = RING_PAGES * PAGE_SIZE
MMAP_SIZE = (1 + RING_PAGES) * PAGE_SIZE
DATA_HEAD_OFFSET = 0x400
DATA_TAIL_OFFSET = 0x408
KERNEL_ADDR_MIN = 0xFFFF800000000000

DEFAULT_DYLD_CACHE = Path(
    "/mnt/DATA/xsim-linux-cache/dyld-sim-cache-ios26_5-nocmp/dyld_sim_shared_cache_x86_64"
)
DEFAULT_RUNTIME_ROOT = Path(
    "/mnt/DATA/xsim-linux-cache/runtime26-mount/root/Library/Developer/CoreSimulator/"
    "Profiles/Runtimes/iOS 26.5.simruntime/Contents/Resources/RuntimeRoot"
)

_SYM_LINE_RE = re.compile(r"^([0-9a-fA-F]+)\s+([tTwWaAdDbBrR])\s+(.+)$")
_MAPS_LINE_RE = re.compile(
    r"^([0-9a-fA-F]+)-([0-9a-fA-F]+)\s+\S+\s+([0-9a-fA-F]+)\s+\S+\s+\S+\s*(.*)$"
)


class _PerfEventAttr(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_uint32),
        ("size", ctypes.c_uint32),
        ("config", ctypes.c_uint64),
        ("sample_period", ctypes.c_uint64),
        ("sample_type", ctypes.c_uint64),
        ("read_format", ctypes.c_uint64),
        ("flags", ctypes.c_uint64),
        ("wakeup_events", ctypes.c_uint32),
        ("bp_type", ctypes.c_uint32),
        ("ext1", ctypes.c_uint64),
        ("ext2", ctypes.c_uint64),
        ("branch_sample_type", ctypes.c_uint64),
        ("sample_regs_user", ctypes.c_uint64),
        ("sample_stack_user", ctypes.c_uint32),
        ("clockid", ctypes.c_int32),
        ("sample_regs_intr", ctypes.c_uint64),
        ("aux_watermark", ctypes.c_uint32),
        ("sample_max_stack", ctypes.c_uint16),
        ("__reserved_2", ctypes.c_uint16),
    ]


def parse_perf_ring_records(
    ring_bytes: bytes, head: int, tail: int
) -> tuple[list[tuple[int, int, int, list[int]]], int]:
    """Parse complete PERF_RECORD_SAMPLE records between tail and head offsets."""
    ring_size = len(ring_bytes)
    if ring_size == 0 or head <= tail:
        return [], tail

    # Guard against ring wrap overflow where unread bytes exceed capacity.
    if (head - tail) > ring_size:
        tail = head

    samples: list[tuple[int, int, int, list[int]]] = []
    cur = tail
    while (cur + 8) <= head:
        pos = cur % ring_size
        if pos + 8 <= ring_size:
            hdr = ring_bytes[pos : pos + 8]
        else:
            rem = ring_size - pos
            hdr = ring_bytes[pos:] + ring_bytes[: 8 - rem]
        rec_type, _rec_misc, rec_size = struct.unpack("<IHH", hdr)
        if rec_size < 8 or (cur + rec_size) > head:
            break

        if pos + rec_size <= ring_size:
            rec = ring_bytes[pos : pos + rec_size]
        else:
            rem = ring_size - pos
            rec = ring_bytes[pos:] + ring_bytes[: rec_size - rem]

        if rec_type == PERF_RECORD_SAMPLE and len(rec) >= 32:
            ip, pid, tid, nr = struct.unpack_from("<QIIQ", rec, 8)
            max_frames = (len(rec) - 32) // 8
            nr = min(nr, max_frames)
            raw_chain = struct.unpack_from(f"<{nr}Q", rec, 32) if nr else ()
            chain = [addr for addr in raw_chain if addr < PERF_CONTEXT_THRESHOLD]
            samples.append((ip, pid, tid, chain))
        cur += rec_size
    return samples, cur


def _read_proc_cmdline(pid: int) -> str:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return ""
    return raw.replace(b"\x00", b" ").decode("utf-8", errors="replace").strip()


def _is_zombie(pid: int) -> bool:
    try:
        stat_txt = Path(f"/proc/{pid}/stat").read_text(errors="replace")
    except OSError:
        return True
    rparen = stat_txt.rfind(")")
    if rparen < 0 or rparen + 2 >= len(stat_txt):
        return True
    return stat_txt[rparen + 2] == "Z"


def parse_proc_maps(text: str) -> list[list]:
    """Parse /proc/<pid>/maps lines into [start, end, offset, path] tuples."""
    entries: list[list] = []
    for line in text.splitlines():
        m = _MAPS_LINE_RE.match(line)
        if not m:
            continue
        start = int(m.group(1), 16)
        end = int(m.group(2), 16)
        offset = int(m.group(3), 16)
        path = m.group(4).strip()
        if not path:
            path = "[anon]"
        entries.append([start, end, offset, path])
    return entries


def _load_kallsyms(path: Path = Path("/proc/kallsyms")) -> tuple[list[int], list[str]]:
    pairs: list[tuple[int, str]] = []
    try:
        with path.open("r", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 3:
                    continue
                try:
                    addr = int(parts[0], 16)
                except ValueError:
                    continue
                if addr == 0:
                    continue
                name = parts[2]
                if len(parts) >= 4 and parts[3].startswith("["):
                    name = f"{name} {parts[3]}"
                pairs.append((addr, name))
    except OSError:
        return [], []
    pairs.sort(key=lambda item: item[0])
    return [p[0] for p in pairs], [p[1] for p in pairs]


def resolve_kernel_symbol(
    ip: int, addrs: list[int], names: list[str]
) -> str:
    """Resolve a kernel virtual IP using sorted kallsyms address/name arrays."""
    if not addrs:
        return f"kernel:0x{ip:x}"
    idx = bisect_right(addrs, ip) - 1
    if idx < 0 or (ip - addrs[idx]) > 0x200000:
        return f"kernel:0x{ip:x}"
    return f"{names[idx]}+0x{ip - addrs[idx]:x}"


def _open_perf_fd(libc: ctypes.CDLL, tid: int, freq: int) -> tuple[int, str]:
    attr = _PerfEventAttr()
    attr.size = ctypes.sizeof(_PerfEventAttr)
    attr.sample_period = max(1, freq)
    attr.sample_type = PERF_SAMPLE_IP | PERF_SAMPLE_TID | PERF_SAMPLE_CALLCHAIN
    attr.flags = PERF_FLAG_EXCLUDE_HV | PERF_FLAG_FREQ
    for ev_name, ev_type, ev_cfg in (
        ("hw_cycles", PERF_TYPE_HARDWARE, PERF_COUNT_HW_CPU_CYCLES),
        ("sw_cpu_clock", PERF_TYPE_SOFTWARE, PERF_COUNT_SW_CPU_CLOCK),
    ):
        attr.type = ev_type
        attr.config = ev_cfg
        fd = int(libc.syscall(SYS_PERF_EVENT_OPEN, ctypes.byref(attr), tid, -1, -1, 0))
        if fd >= 0:
            return fd, ev_name
    return -1, ""


def collect_samples(
    matches: list[str],
    *,
    duration: float,
    freq: int,
    out_path: Path,
) -> dict:
    """Attach per-thread perf_event_open ring buffers inside container and write JSON."""
    libc = ctypes.CDLL("libc.so.6", use_errno=True)
    self_pid = os.getpid()
    parent_pid = os.getppid()

    # Track active thread ring buffers: tid -> (fd, mmap_obj, label)
    rings: dict[int, tuple[int, mmap.mmap, str]] = {}
    seen_pids: dict[int, str] = {}
    event_kinds: dict[str, int] = {}
    self_counts: dict[str, dict[str, int]] = {m: {} for m in matches}
    incl_counts: dict[str, dict[str, int]] = {m: {} for m in matches}
    total_samples: dict[str, int] = {m: 0 for m in matches}
    maps_by_label: dict[str, dict[tuple[int, int, int, str], list]] = {m: {} for m in matches}
    kernel_ips: set[int] = set()

    def _snapshot_pid_maps(pid: int, label: str) -> None:
        try:
            txt = Path(f"/proc/{pid}/maps").read_text(errors="replace")
        except OSError:
            return
        bucket = maps_by_label[label]
        for row in parse_proc_maps(txt):
            bucket[(row[0], row[1], row[2], row[3])] = row

    def _attach_matching_threads() -> None:
        try:
            proc_entries = os.listdir("/proc")
        except OSError:
            return
        for entry in proc_entries:
            if not entry.isdigit():
                continue
            pid = int(entry)
            if pid in (self_pid, parent_pid) or _is_zombie(pid):
                continue
            cmd = _read_proc_cmdline(pid)
            if not cmd or "profile_boot_perf.py" in cmd:
                continue
            matched_label = next((m for m in matches if m in cmd), None)
            if matched_label is None:
                continue
            if pid not in seen_pids:
                seen_pids[pid] = matched_label
                _snapshot_pid_maps(pid, matched_label)
            try:
                tids = os.listdir(f"/proc/{pid}/task")
            except OSError:
                continue
            for t_str in tids:
                if not t_str.isdigit():
                    continue
                tid = int(t_str)
                if tid in rings:
                    continue
                fd, kind = _open_perf_fd(libc, tid, freq)
                if fd < 0:
                    continue
                try:
                    mm = mmap.mmap(
                        fd, MMAP_SIZE, mmap.MAP_SHARED, mmap.PROT_READ | mmap.PROT_WRITE
                    )
                except OSError:
                    os.close(fd)
                    continue
                rings[tid] = (fd, mm, matched_label)
                event_kinds[kind] = event_kinds.get(kind, 0) + 1

    def _drain_all() -> None:
        dead_tids: list[int] = []
        for tid, (fd, mm, label) in rings.items():
            try:
                head = struct.unpack_from("<Q", mm, DATA_HEAD_OFFSET)[0]
                tail = struct.unpack_from("<Q", mm, DATA_TAIL_OFFSET)[0]
                if head > tail:
                    ring_bytes = mm[PAGE_SIZE : PAGE_SIZE + RING_SIZE]
                    samples, new_tail = parse_perf_ring_records(ring_bytes, head, tail)
                    struct.pack_into("<Q", mm, DATA_TAIL_OFFSET, new_tail)
                    s_map = self_counts[label]
                    i_map = incl_counts[label]
                    for ip, _pid, _tid, chain in samples:
                        total_samples[label] += 1
                        ip_key = f"0x{ip:x}"
                        s_map[ip_key] = s_map.get(ip_key, 0) + 1
                        if ip >= KERNEL_ADDR_MIN:
                            kernel_ips.add(ip)
                        seen_chain = {ip}
                        seen_chain.update(chain)
                        for frame_ip in seen_chain:
                            fkey = f"0x{frame_ip:x}"
                            i_map[fkey] = i_map.get(fkey, 0) + 1
                            if frame_ip >= KERNEL_ADDR_MIN:
                                kernel_ips.add(frame_ip)
            except OSError:
                dead_tids.append(tid)
                continue
            if not Path(f"/proc/{tid}").exists():
                dead_tids.append(tid)
        for tid in dead_tids:
            fd, mm, _ = rings.pop(tid)
            try:
                mm.close()
            finally:
                os.close(fd)

    started = time.monotonic()
    deadline = started + max(0.1, duration)
    next_scan = 0.0
    try:
        while time.monotonic() < deadline:
            now = time.monotonic()
            if now >= next_scan:
                _attach_matching_threads()
                next_scan = now + 0.5
            _drain_all()
            time.sleep(min(0.04, max(0.0, deadline - time.monotonic())))
        # Snapshot maps one final time for still-live PIDs before teardown.
        for pid, lbl in list(seen_pids.items()):
            _snapshot_pid_maps(pid, lbl)
        _drain_all()
    finally:
        for fd, mm, _ in list(rings.values()):
            try:
                mm.close()
            finally:
                os.close(fd)
        rings.clear()

    k_addrs, k_names = _load_kallsyms() if kernel_ips else ([], [])
    kernel_symbols = {
        f"0x{ip:x}": resolve_kernel_symbol(ip, k_addrs, k_names)
        for ip in sorted(kernel_ips)
    }
    payload = {
        "labels": list(matches),
        "duration_seconds": time.monotonic() - started,
        "freq_hz": freq,
        "event_kinds": event_kinds,
        "matched_pids": seen_pids,
        "total_samples": total_samples,
        "kernel_symbols": kernel_symbols,
        "self_ip_counts": self_counts,
        "incl_ip_counts": incl_counts,
        "maps": {
            lbl: sorted(bucket.values(), key=lambda r: (r[0], r[1]))
            for lbl, bucket in maps_by_label.items()
        },
    }
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def resolve_ip_in_maps(ip: int, maps: list[list]) -> tuple[str, int, int] | None:
    """Resolve IP -> (path, file_offset, rel_vaddr_from_image_base) using parsed maps."""
    hit: list | None = None
    for row in maps:
        if row[0] <= ip < row[1]:
            hit = row
            break
    if hit is None:
        return None
    start, _end, offset, path = hit
    if path.startswith("["):
        return path, offset, ip - start
    same_path = [r for r in maps if r[3] == path]
    zero_bases = [r[0] for r in same_path if r[2] == 0]
    img_base = min(zero_bases) if zero_bases else min(r[0] - r[2] for r in same_path)
    return path, (ip - start) + offset, ip - img_base


def parse_nm_symbols(text: str) -> tuple[list[int], list[str]]:
    """Parse nm -n[C] output into sorted (addrs, names) lists for defined code symbols."""
    pairs: list[tuple[int, str]] = []
    for line in text.splitlines():
        m = _SYM_LINE_RE.match(line.strip())
        if not m:
            continue
        sym_type = m.group(2)
        if sym_type not in ("t", "T", "w", "W"):
            continue
        addr = int(m.group(1), 16)
        if addr == 0:
            continue
        name = m.group(3).strip()
        pairs.append((addr, name))
    pairs.sort(key=lambda item: item[0])
    return [p[0] for p in pairs], [p[1] for p in pairs]


def resolve_symbol_from_table(
    target_addr: int, addrs: list[int], names: list[str]
) -> str | None:
    """Resolve target_addr against sorted symbol addrs/names."""
    if not addrs:
        return None
    idx = bisect_right(addrs, target_addr) - 1
    if idx < 0:
        return None
    return f"{names[idx]}+0x{target_addr - addrs[idx]:x}"


class _SymbolResolver:
    def __init__(self, dyld_cache: Path, runtime_root: Path) -> None:
        self.dyld_cache = dyld_cache
        self.runtime_root = runtime_root
        self._dyld_imgs: tuple[int, list[int], list[str]] | None = None
        self._elf_type_cache: dict[Path, str] = {}
        self._nm_cache: dict[tuple[Path, str], tuple[list[int], list[str]]] = {}
        self._macho_text_cache: dict[Path, int] = {}

    def _map_guest_path(self, raw_path: str) -> Path | None:
        p = raw_path
        if p.startswith("/Volumes/SystemRoot"):
            p = p[len("/Volumes/SystemRoot") :]
        if p.startswith("/ios-mount-root/"):
            rel = p[len("/ios-mount-root/") :]
            p = str(self.runtime_root.parents[5] / rel)
        cand = Path(p)
        if cand.is_file():
            return cand
        return None

    def _load_dyld_images(self) -> tuple[int, list[int], list[str]]:
        if self._dyld_imgs is not None:
            return self._dyld_imgs
        if not self.dyld_cache.is_file():
            self._dyld_imgs = (0, [], [])
            return self._dyld_imgs
        with self.dyld_cache.open("rb") as fh:
            hdr = fh.read(512)
            mapping_off, _mc, img_off, img_cnt = struct.unpack_from("<4I", hdr, 16)
            fh.seek(mapping_off)
            base_addr = struct.unpack_from("<Q", fh.read(8), 0)[0]
            if img_cnt == 0:
                img_off, img_cnt = struct.unpack_from("<2I", hdr, 0x1C0)
            fh.seek(img_off)
            raw_entries = fh.read(img_cnt * 32)
            imgs: list[tuple[int, str]] = []
            for idx in range(img_cnt):
                addr, _mod, _p1, path_off, _p2 = struct.unpack_from(
                    "<QQQII", raw_entries, idx * 32
                )
                fh.seek(path_off)
                name = fh.read(300).split(b"\x00", 1)[0].decode("utf-8", errors="replace")
                imgs.append((addr, name))
        imgs.sort(key=lambda item: item[0])
        self._dyld_imgs = (base_addr, [i[0] for i in imgs], [i[1] for i in imgs])
        return self._dyld_imgs

    def _get_elf_type(self, host_path: Path) -> str:
        cached = self._elf_type_cache.get(host_path)
        if cached is not None:
            return cached
        etype = "DYN"
        try:
            with host_path.open("rb") as fh:
                ident = fh.read(18)
                if ident[:4] == b"\x7fELF" and len(ident) >= 18:
                    e_type = struct.unpack_from("<H", ident, 16)[0]
                    etype = "EXEC" if e_type == 2 else "DYN"
        except OSError:
            pass
        self._elf_type_cache[host_path] = etype
        return etype

    def _get_nm(self, host_path: Path, kind: str) -> tuple[list[int], list[str]]:
        key = (host_path, kind)
        cached = self._nm_cache.get(key)
        if cached is not None:
            return cached
        cmds = (
            [["llvm-nm-19", "-n", str(host_path)]]
            if kind == "macho"
            else [["nm", "-nC", str(host_path)], ["nm", "-DnC", str(host_path)]]
        )
        addrs: list[int] = []
        names: list[str] = []
        for cmd in cmds:
            try:
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=45)
            except (OSError, subprocess.TimeoutExpired):
                continue
            if res.returncode != 0 or not res.stdout.strip():
                continue
            a, n = parse_nm_symbols(res.stdout)
            if a:
                addrs, names = a, n
                break
        self._nm_cache[key] = (addrs, names)
        return addrs, names

    def _get_macho_text_vmaddr(self, host_path: Path) -> int:
        cached = self._macho_text_cache.get(host_path)
        if cached is not None:
            return cached
        vmaddr = 0
        try:
            res = subprocess.run(
                ["llvm-otool-19", "-l", str(host_path)],
                capture_output=True,
                text=True,
                timeout=10,
            )
            lines = res.stdout.splitlines()
            for i, line in enumerate(lines):
                if "segname __TEXT" in line:
                    for nxt in lines[i + 1 : i + 5]:
                        if "vmaddr " in nxt:
                            vmaddr = int(nxt.strip().split()[-1], 16)
                            break
                    break
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
        self._macho_text_cache[host_path] = vmaddr
        return vmaddr

    def resolve_dyld_image(self, ip: int, maps: list[list]) -> tuple[str, int] | None:
        base_addr, img_addrs, img_names = self._load_dyld_images()
        if not img_addrs:
            return None
        cache_maps = [r for r in maps if "dyld_sim_shared_cache" in r[3]]
        if not cache_maps:
            return None
        zero_bases = [r[0] for r in cache_maps if r[2] == 0]
        mapped_base = min(zero_bases) if zero_bases else min(r[0] - r[2] for r in cache_maps)
        cache_va = (ip - mapped_base) + base_addr
        idx = bisect_right(img_addrs, cache_va) - 1
        if idx < 0:
            return None
        return img_names[idx], cache_va - img_addrs[idx]

    def resolve_user_ip(
        self, ip: int, maps: list[list], *, resolve_macho_syms: bool = False
    ) -> str:
        loc = resolve_ip_in_maps(ip, maps)
        if loc is None:
            return f"unmapped:0x{ip:x}"
        path, file_off, rel_vaddr = loc
        if "dyld_sim_shared_cache" in path:
            dimg = self.resolve_dyld_image(ip, maps)
            if dimg is None:
                return f"dyld_cache+0x{rel_vaddr:x}"
            img_path, off_in_img = dimg
            short = Path(img_path).name
            if resolve_macho_syms:
                rt_file = self.runtime_root / img_path.lstrip("/")
                if rt_file.is_file():
                    addrs, names = self._get_nm(rt_file, "macho")
                    text_vm = self._get_macho_text_vmaddr(rt_file)
                    sym = resolve_symbol_from_table(text_vm + off_in_img, addrs, names)
                    if sym is not None:
                        return f"{short}:{sym}"
            return f"{short}+0x{off_in_img:x}"

        host_path = self._map_guest_path(path)
        short = Path(path).name if not path.startswith("[") else path
        if host_path is not None:
            try:
                with host_path.open("rb") as fh:
                    magic = fh.read(4)
            except OSError:
                magic = b""
            if magic == b"\x7fELF":
                addrs, names = self._get_nm(host_path, "elf")
                target = ip if self._get_elf_type(host_path) == "EXEC" else rel_vaddr
                sym = resolve_symbol_from_table(target, addrs, names)
                if sym is not None:
                    return f"{short}:{sym}"
            elif magic in (b"\xcf\xfa\xed\xfe", b"\xbe\xba\xfe\xca"):
                if resolve_macho_syms or "darling" in path or "xsim" in path or "libsystem" in path:
                    addrs, names = self._get_nm(host_path, "macho")
                    text_vm = self._get_macho_text_vmaddr(host_path)
                    sym = resolve_symbol_from_table(text_vm + file_off, addrs, names)
                    if sym is not None:
                        return f"{short}:{sym}"
        return f"{short}+0x{rel_vaddr:x}"


def format_perf_report(
    data: dict,
    *,
    dyld_cache: Path = DEFAULT_DYLD_CACHE,
    runtime_root: Path = DEFAULT_RUNTIME_ROOT,
    top_n_excl: int = 25,
    top_n_incl: int = 15,
) -> str:
    """Render a symbol-resolved hotspot report for one collect JSON dictionary."""
    resolver = _SymbolResolver(dyld_cache, runtime_root)
    kernel_syms: dict[str, str] = data.get("kernel_symbols", {})
    lines: list[str] = [
        f"=== Perf Report ({data.get('duration_seconds', 0):.2f}s @ {data.get('freq_hz', 0)}Hz, events={data.get('event_kinds')}) ==="
    ]
    for label in data.get("labels", []):
        tot = int(data.get("total_samples", {}).get(label, 0))
        if tot == 0:
            lines.append(f"\n[{label}] total_samples=0")
            continue
        maps = data.get("maps", {}).get(label, [])
        self_map: dict[str, int] = data.get("self_ip_counts", {}).get(label, {})
        incl_map: dict[str, int] = data.get("incl_ip_counts", {}).get(label, {})
        k_samples = sum(c for k, c in self_map.items() if int(k, 16) >= KERNEL_ADDR_MIN)
        u_samples = tot - k_samples
        lines.append(
            f"\n[{label}] total_samples={tot} user={u_samples} ({100.0 * u_samples / tot:.1f}%) "
            f"kernel={k_samples} ({100.0 * k_samples / tot:.1f}%)"
        )

        # Group dyld-cache images quickly first before resolving heavy Mach-O symbol tables.
        agg_self: dict[str, int] = {}
        dso_buckets: dict[str, int] = {}
        for k, cnt in self_map.items():
            ip = int(k, 16)
            if ip >= KERNEL_ADDR_MIN:
                name = "[kernel] " + kernel_syms.get(k, f"0x{ip:x}")
                dso = "[kernel]"
            else:
                name = resolver.resolve_user_ip(ip, maps, resolve_macho_syms=False)
                dso = name.split(":", 1)[0].split("+", 1)[0]
            agg_self[name] = agg_self.get(name, 0) + cnt
            dso_buckets[dso] = dso_buckets.get(dso, 0) + cnt

        top_dsos = {
            dso for dso, _cnt in sorted(dso_buckets.items(), key=lambda kv: kv[1], reverse=True)[:12]
        }
        # Re-resolve IPs inside hottest DSOs with full Mach-O symbols (cached per DSO).
        sym_self: dict[str, int] = {}
        for k, cnt in self_map.items():
            ip = int(k, 16)
            if ip >= KERNEL_ADDR_MIN:
                label_name = "[kernel] " + kernel_syms.get(k, f"0x{ip:x}")
            else:
                coarse = resolver.resolve_user_ip(ip, maps, resolve_macho_syms=False)
                dso = coarse.split(":", 1)[0].split("+", 1)[0]
                if dso in top_dsos:
                    label_name = resolver.resolve_user_ip(ip, maps, resolve_macho_syms=True)
                else:
                    label_name = coarse
            func_key = label_name.rsplit("+0x", 1)[0] if ":" in label_name else label_name
            sym_self[func_key] = sym_self.get(func_key, 0) + cnt

        lines.append("  Top DSOs (exclusive):")
        for dso, cnt in sorted(dso_buckets.items(), key=lambda kv: kv[1], reverse=True)[:10]:
            lines.append(f"    {cnt:5d} ({100.0 * cnt / tot:5.1f}%)  {dso}")

        lines.append(f"  Top {top_n_excl} Exclusive Hotspots:")
        for sym, cnt in sorted(sym_self.items(), key=lambda kv: kv[1], reverse=True)[:top_n_excl]:
            lines.append(f"    {cnt:5d} ({100.0 * cnt / tot:5.1f}%)  {sym}")

        sym_incl: dict[str, int] = {}
        top_incl_raw = sorted(incl_map.items(), key=lambda kv: kv[1], reverse=True)[:200]
        for k, cnt in top_incl_raw:
            ip = int(k, 16)
            if ip >= KERNEL_ADDR_MIN:
                label_name = "[kernel] " + kernel_syms.get(k, f"0x{ip:x}")
            else:
                coarse = resolver.resolve_user_ip(ip, maps, resolve_macho_syms=False)
                dso = coarse.split(":", 1)[0].split("+", 1)[0]
                if dso in top_dsos:
                    label_name = resolver.resolve_user_ip(ip, maps, resolve_macho_syms=True)
                else:
                    label_name = coarse
            func_key = label_name.rsplit("+0x", 1)[0] if ":" in label_name else label_name
            sym_incl[func_key] = min(tot, sym_incl.get(func_key, 0) + cnt)

        lines.append(f"  Top {top_n_incl} Inclusive Callchain Frames:")
        for sym, cnt in sorted(sym_incl.items(), key=lambda kv: kv[1], reverse=True)[:top_n_incl]:
            lines.append(f"    {cnt:5d} ({100.0 * cnt / tot:5.1f}%)  {sym}")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="subcmd", required=True)

    pc = sub.add_parser("collect", help="Collect perf_event_open samples inside container")
    pc.add_argument("--match", action="append", required=True, help="Cmdline substring to match")
    pc.add_argument("--duration", type=float, default=15.0)
    pc.add_argument("--freq", type=int, default=199)
    pc.add_argument("--out", type=Path, required=True)

    pr = sub.add_parser("report", help="Resolve symbols and summarize one or more collect JSONs")
    pr.add_argument("inputs", nargs="+", type=Path)
    pr.add_argument("--out", type=Path, default=None)
    pr.add_argument("--dyld-cache", type=Path, default=DEFAULT_DYLD_CACHE)
    pr.add_argument("--runtime-root", type=Path, default=DEFAULT_RUNTIME_ROOT)

    args = parser.parse_args(argv)
    if args.subcmd == "collect":
        res = collect_samples(
            args.match, duration=args.duration, freq=args.freq, out_path=args.out
        )
        print(
            json.dumps(
                {
                    "out": str(args.out),
                    "total_samples": res["total_samples"],
                    "event_kinds": res["event_kinds"],
                }
            )
        )
        return 0

    sections = []
    for p in args.inputs:
        data = json.loads(p.read_text(encoding="utf-8"))
        sections.append(f"File: {p}\n" + format_perf_report(
            data, dyld_cache=args.dyld_cache, runtime_root=args.runtime_root
        ))
    text = "\n".join(sections)
    if args.out is not None:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
