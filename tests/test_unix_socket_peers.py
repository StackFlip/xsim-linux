"""Offline check of the read-only AF_UNIX peer inventory.

A datagram receiver is bound and never read; a connected blocking sender
fills it until Linux blocks the sender. The inventory
must name the sender's peer, the peer's bound path and its queue length.
"""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Queue-length limit (unix_wait_for_peer) or send-buffer limit, per namespace sysctls.
BLOCKED = ("unix_wait_for_peer", "sock_alloc_send_pskb")

SENDER = r'''
import socket,sys
s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM);s.connect(sys.argv[1])
print('CONNECTED',flush=True)
for i in range(1000):s.send(b'x'*64)
'''


class UnixSocketPeers(unittest.TestCase):
    def test_blocked_dgram_sender_names_full_peer(self):
        with tempfile.TemporaryDirectory() as work:
            path = os.path.join(work, "receiver")
            receiver = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
            receiver.bind(path)
            sender = subprocess.Popen([sys.executable, "-c", SENDER, path], stdout=subprocess.PIPE, text=True)
            try:
                self.assertEqual(sender.stdout.readline().strip(), "CONNECTED")
                for _ in range(100):
                    if Path("/proc/%d/wchan" % sender.pid).read_text() in BLOCKED:
                        break
                    time.sleep(.05)
                self.assertIn(Path("/proc/%d/wchan" % sender.pid).read_text(), BLOCKED)
                out = subprocess.run([sys.executable, str(ROOT / "tools/unix_socket_peers.py"), str(sender.pid)],
                                     capture_output=True, text=True, timeout=20)
                self.assertEqual(out.returncode, 0, out.stderr)
                rows = json.loads(out.stdout)[str(sender.pid)]
                connected = [r for r in rows.values() if r.get("peer_name") == path]
                self.assertEqual(len(connected), 1, rows)
                self.assertEqual(connected[0]["type"], "dgram")
                self.assertGreaterEqual(connected[0]["peer_rqueue"], 1)
                self.assertEqual(connected[0]["peer"], os.fstat(receiver.fileno()).st_ino)
                peer_memory, own_memory = connected[0]["peer_meminfo"], connected[0]["meminfo"]
                # Linux charges queued unix datagrams to the sender (skb_set_owner_w).
                self.assertEqual(peer_memory["rcvbuf"], receiver.getsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF))
                self.assertGreater(own_memory["wmem_alloc"], 0)
                self.assertGreater(own_memory["sndbuf"], 0)
            finally:
                sender.kill(); sender.wait(); receiver.close()


if __name__ == "__main__":
    unittest.main()
