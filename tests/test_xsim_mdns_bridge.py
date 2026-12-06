"""Offline host compiler and Unix-socket wire tests for native/xsim_mdns_bridge.c."""
from __future__ import annotations

import array
from pathlib import Path
import socket
import struct
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "native/xsim_mdns_bridge.c"

OP_CONNECTION_REQUEST = 1
OP_QUERY_REQUEST = 8
OP_GETPROPERTY_REQUEST = 13
OP_ADDRINFO_REQUEST = 15
OP_CANCEL_REQUEST = 63
OP_QUERY_REPLY = 68
OP_ADDRINFO_REPLY = 72


def _pack_hdr(datalen: int, op: int, client_context: bytes, ipc_flags: int = 0, reg_index: int = 0) -> bytes:
    assert len(client_context) == 8
    return struct.pack(">IIII", 1, datalen, ipc_flags, op) + client_context + struct.pack(">I", reg_index)


def _recv_exact(sock: socket.socket, n: int) -> bytes:
    chunks = bytearray()
    while len(chunks) < n:
        part = sock.recv(n - len(chunks))
        if not part:
            raise EOFError(f"Short read: expected {n}, got {len(chunks)}")
        chunks.extend(part)
    return bytes(chunks)


def _send_with_scm_rights(primary: socket.socket, packet: bytes, fd_to_pass: int) -> None:
    assert len(packet) > 1
    primary.sendall(packet[:-1])
    primary.sendmsg(
        [packet[-1:]],
        [(socket.SOL_SOCKET, socket.SCM_RIGHTS, array.array("i", [fd_to_pass]))],
    )


def _parse_async_reply(primary: socket.socket) -> dict:
    raw_hdr = _recv_exact(primary, 28)
    version, datalen, ipc_flags, op = struct.unpack(">IIII", raw_hdr[:16])
    ctx = raw_hdr[16:24]
    (reg_index,) = struct.unpack(">I", raw_hdr[24:28])
    payload = _recv_exact(primary, datalen) if datalen else b""
    cb_flags, cb_ifindex, cb_err = struct.unpack(">IIi", payload[:12])
    nul = payload.index(0, 12)
    name = payload[12:nul].decode("utf-8")
    off = nul + 1
    rrtype, rrclass, rdlen = struct.unpack(">HHH", payload[off : off + 6])
    off += 6
    rdata = payload[off : off + rdlen]
    off += rdlen
    (ttl,) = struct.unpack(">I", payload[off : off + 4])
    return {
        "version": version,
        "op": op,
        "ipc_flags": ipc_flags,
        "ctx": ctx,
        "reg_index": reg_index,
        "cb_flags": cb_flags,
        "cb_ifindex": cb_ifindex,
        "cb_err": cb_err,
        "name": name,
        "rrtype": rrtype,
        "rrclass": rrclass,
        "rdata": rdata,
        "ttl": ttl,
    }


class XsimMdnsBridgeTests(unittest.TestCase):
    def test_compile_and_wire_protocol(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            exe = tmp_dir / "xsim_mdns_bridge"
            sock_path = tmp_dir / "run/mDNSResponder"
            log_path = tmp_dir / "mdns-bridge.log"

            subprocess.run(
                [
                    "clang-19",
                    "-O2",
                    "-Wall",
                    "-Wextra",
                    "-Werror",
                    "-pthread",
                    str(SOURCE),
                    "-lresolv",
                    "-o",
                    str(exe),
                ],
                check=True,
            )

            proc = subprocess.Popen(
                [str(exe), "--socket", str(sock_path), "--log", str(log_path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            try:
                deadline = time.monotonic() + 10.0
                while time.monotonic() < deadline:
                    if proc.poll() is not None:
                        self.fail(f"xsim_mdns_bridge exited early ({proc.returncode}): {log_path.read_text() if log_path.exists() else ''}")
                    if log_path.is_file() and "xsim-mdns-bridge ready " in log_path.read_text():
                        break
                    time.sleep(0.05)
                else:
                    self.fail("Timed out waiting for xsim-mdns-bridge readiness")

                self.assertEqual(sock_path.stat().st_mode & 0o777, 0o666)

                # 1. Non-shared getproperty_request("DaemonVersion")
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
                    s.settimeout(5.0)
                    s.connect(str(sock_path))
                    payload = b"DaemonVersion\x00"
                    s.sendall(_pack_hdr(len(payload), OP_GETPROPERTY_REQUEST, b"\x11\x22\x33\x44\x55\x66\x77\x88") + payload)
                    err, actual_size, ver = struct.unpack(">iII", _recv_exact(s, 12))
                    self.assertEqual(err, 0)
                    self.assertEqual(actual_size, 4)
                    self.assertEqual(ver, 288112000)

                # 2. Shared primary connection + addrinfo_request + query_request + cancel + unsupported op
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as primary:
                    primary.settimeout(5.0)
                    primary.connect(str(sock_path))
                    primary.sendall(_pack_hdr(0, OP_CONNECTION_REQUEST, b"\x00" * 8))
                    (conn_err,) = struct.unpack(">i", _recv_exact(primary, 4))
                    self.assertEqual(conn_err, 0)

                    # Shared addrinfo_request("localhost", proto=0 -> v4+v6 dual-stack)
                    raw_ctx_addr = bytes.fromhex("0102030405060708")
                    addr_payload = b"\x00" + struct.pack(">III", 0x4000, 0, 0) + b"localhost\x00"
                    sp0, sp1 = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
                    try:
                        _send_with_scm_rights(primary, _pack_hdr(len(addr_payload), OP_ADDRINFO_REQUEST, raw_ctx_addr) + addr_payload, sp1.fileno())
                        sp1.close()
                        (ack,) = struct.unpack(">i", _recv_exact(sp0, 4))
                        self.assertEqual(ack, 0)
                    finally:
                        sp0.close()

                    replies = []
                    while True:
                        rep = _parse_async_reply(primary)
                        replies.append(rep)
                        if (rep["cb_flags"] & 0x1) == 0:
                            break
                    self.assertTrue(all(r["op"] == OP_ADDRINFO_REPLY for r in replies))
                    self.assertTrue(all(r["ctx"] == raw_ctx_addr for r in replies))
                    v4_addrs = [socket.inet_ntop(socket.AF_INET, r["rdata"]) for r in replies if r["rrtype"] == 1 and r["cb_err"] == 0]
                    v4_done = any(r["rrtype"] == 1 and (r["cb_err"] == 0 or r["cb_err"] == -65554) for r in replies)
                    v6_done = any(r["rrtype"] == 28 and (r["cb_err"] == 0 or r["cb_err"] == -65554) for r in replies)
                    self.assertIn("127.0.0.1", v4_addrs)
                    self.assertTrue(v4_done)
                    self.assertTrue(v6_done)
                    self.assertEqual(replies[-1]["cb_flags"] & 0x1, 0)

                    # Shared query_request(rrtype=1 A, "localhost")
                    raw_ctx_q = bytes.fromhex("a1b2c3d4e5f60718")
                    q_payload = b"\x00" + struct.pack(">II", 0x4000, 0) + b"localhost\x00" + struct.pack(">HH", 1, 1)
                    sp0, sp1 = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
                    try:
                        _send_with_scm_rights(primary, _pack_hdr(len(q_payload), OP_QUERY_REQUEST, raw_ctx_q) + q_payload, sp1.fileno())
                        sp1.close()
                        (q_ack,) = struct.unpack(">i", _recv_exact(sp0, 4))
                        self.assertEqual(q_ack, 0)
                    finally:
                        sp0.close()

                    q_replies = []
                    while True:
                        rep = _parse_async_reply(primary)
                        q_replies.append(rep)
                        if (rep["cb_flags"] & 0x1) == 0:
                            break
                    self.assertEqual(q_replies[0]["op"], OP_QUERY_REPLY)
                    self.assertEqual(q_replies[0]["ctx"], raw_ctx_q)
                    self.assertIn("127.0.0.1", [socket.inet_ntop(socket.AF_INET, r["rdata"]) for r in q_replies if r["cb_err"] == 0])

                    # cancel_request (no reply/ack) followed by unsupported op (-65544)
                    primary.sendall(_pack_hdr(0, OP_CANCEL_REQUEST, raw_ctx_q))
                    sp0, sp1 = socket.socketpair(socket.AF_UNIX, socket.SOCK_STREAM)
                    try:
                        _send_with_scm_rights(primary, _pack_hdr(1, 99, b"\x01" * 8) + b"\x00", sp1.fileno())
                        sp1.close()
                        (unsup,) = struct.unpack(">i", _recv_exact(sp0, 4))
                        self.assertEqual(unsup, -65544)
                    finally:
                        sp0.close()
            finally:
                proc.terminate()
                rc = proc.wait(timeout=5)
                self.assertEqual(rc, 0)
                self.assertFalse(sock_path.exists())
