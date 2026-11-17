"""Synthetic timer, socket and FIFO waits; delayed until observer is ready."""
import ctypes
import os
from pathlib import Path
import signal
import socket
import threading
import time


def name(value):
    ctypes.CDLL(None).prctl(15, value.encode(), 0, 0, 0)


def sleeper():
    name('r6-timeout'); time.sleep(.8)


def socket_reader(sock):
    name('r6-socket'); sock.recv(1)


def file_reader(fd):
    name('r6-file'); os.read(fd, 1)


name('r6-fixture')
signal.signal(signal.SIGRTMIN + 1, lambda *_: None)
signal.signal(signal.SIGTRAP, lambda *_: None)
while not Path('/tmp/xsim-r6-synthetic-go').exists():
    time.sleep(.05)
a, b = socket.socketpair()
r, w = os.pipe()
threads = [threading.Thread(target=sleeper), threading.Thread(target=socket_reader, args=(a,)), threading.Thread(target=file_reader, args=(r,))]
for thread in threads:
    thread.start()
name('r6-waker'); time.sleep(1.2); b.send(b'x'); time.sleep(.3); os.write(w, b'x')
for thread in threads:
    thread.join()
os.kill(os.getpid(), signal.SIGRTMIN + 1); os.kill(os.getpid(), signal.SIGTRAP)
time.sleep(.2)
os.kill(os.getpid(), signal.SIGSEGV)
