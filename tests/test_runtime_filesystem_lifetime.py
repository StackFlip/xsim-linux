import os
import socket
import unittest
from tools.qualify_runtime_filesystem_lifetime import descriptor,send,receive,keeper

class LifetimeTests(unittest.TestCase):
    def test_real_scm_rights_keeper_outlives_sender_descriptor(self):
        parent,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_SEQPACKET)
        pid=os.fork()
        if pid==0:
            parent.close();keeper(child);os._exit(0)
        child.close()
        try:
            fd=os.open('/proc',os.O_PATH);expected=descriptor(fd)
            send(parent,{'op':'retain'},fd);os.close(fd)
            result,fds=receive(parent)
            self.assertFalse(fds);self.assertEqual(result['pid'],pid)
            self.assertEqual(result['descriptors'][0]['device'],expected['device'])
            send(parent,{'op':'inspect'});result,_=receive(parent)
            self.assertEqual(result['descriptors'][0]['fstatfs']['result'],0)
            send(parent,{'op':'close'});result,_=receive(parent);self.assertEqual(len(result['closed_order']),1)
            send(parent,{'op':'inspect'});result,_=receive(parent);self.assertEqual(result['descriptors'],[])
        finally:
            send(parent,{'op':'stop'});parent.close();os.waitpid(pid,0)

    def test_invalid_descriptor_keeps_errors(self):
        r=descriptor(-1);self.assertEqual(r['fstat_errno'],9);self.assertEqual(r['fstatfs']['errno'],9)
