"""Execute the volume packer against real Linux lookup and copyout."""
import ctypes as C
import struct
from test_getattrlist_common import GetattrlistCommonTests, Attrs, RETURNED

class VolumeTests(GetattrlistCommonTests):
    def request(self, common=RETURNED|0x200, volume=0xc0062000, **kw):
        return self.call(self.base/'directory',Attrs(5,0,common,volume,0,0,0),options=kw.pop('options',9),**kw)

    def test_exact_selected_record(self):
        rc,b=self.request();self.assertEqual(rc,0)
        self.assertEqual(struct.unpack_from('<6I',b),(140,RETURNED,0x20000,0,0,0))
        self.assertEqual(b[24:40],bytes(16))
        self.assertEqual(struct.unpack_from('<iI',b,40),(96,1))
        self.assertEqual(b[48:140],bytes(92))
        self.assertEqual(b[140:1024],b'\xa5'*884)

    def test_compact_optional_and_required(self):
        rc,b=self.request(options=1)
        self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<I',b)[0],56)
        self.assertEqual(b[24:56],bytes(32))
        self.assertEqual(self.request(common=0x200,options=1)[0],-22)
        rc,b=self.request(common=0,volume=0x80020000,options=1)
        self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<I',b)[0],36)
        self.assertEqual(self.request(common=0,options=9)[0],-22)
        rc,b=self.request(volume=0x80040000,options=1)
        self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<6I',b),(24,RETURNED,0,0,0,0))

    def test_general_subsets_and_reference_relocation(self):
        for v,width in [(0x2000,8),(0x20000,32),(0x40000,16),(0x40000000,40),(0x4000,4)]:
            with self.subTest(volume=v):
                rc,b=self.request(common=RETURNED,volume=0x80000000|v)
                self.assertEqual(rc,0)
                self.assertEqual(struct.unpack_from('<I',b)[0],24+width+(4 if v==0x2000 else 0))
        rc,b=self.request(common=RETURNED,volume=0x80022000)
        self.assertEqual(rc,0);self.assertEqual(struct.unpack_from('<iI',b,24),(40,1))
        self.assertEqual(struct.unpack_from('<I',b)[0],68)
        # General XNU table order puts FSTYPENAME ahead of NAME, despite bit order.
        rc,b=self.request(common=RETURNED,volume=0x80102001)
        self.assertEqual(rc,0)
        self.assertEqual(struct.unpack_from('<iI',b,28),(16,1))
        self.assertEqual(struct.unpack_from('<iI',b,36),(12,1))

    def test_truncation_fullsize_and_tail(self):
        rc,full=self.request()
        for n in [4,5,12,23,24,39,48,79,135,136,139,140,904]:
            for opt in [9,13]:
                rc,b=self.request(size=n,options=opt);self.assertEqual(rc,0)
                copied=min(n,140)
                self.assertEqual(struct.unpack_from('<I',b)[0],140 if opt&4 else copied)
                self.assertEqual(b[4:copied],full[4:copied])
                self.assertEqual(b[copied:1024],b'\xa5'*(1024-copied))
        self.assertEqual(self.request(size=3)[0],-34)

    def test_bad_inputs_and_real_backend_errors(self):
        a=Attrs(5,0,RETURNED,0x80020000,0,0,0)
        self.assertEqual(self.lib.fixture_call(-2,b'/missing-volume-object',C.byref(a),None,904,9),-2)
        self.assertEqual(self.lib.fixture_call(-2,str(self.base).encode(),C.byref(a),C.c_void_p(1),904,9),-14)
        self.assertEqual(self.lib.fixture_call(-2,str(self.base).encode(),C.c_void_p(1),None,904,9),-14)
        self.assertEqual(self.request(options=0x100)[0],-45)
        self.assertEqual(self.request(volume=0x81000000)[0],-22)
        a.directory=1
        self.assertEqual(self.call(self.base,a,options=9)[0],-22)
        self.assertEqual(self.lib.fixture_call(999999,b'relative',C.byref(a),None,904,9),-9)

    def test_real_closed_descriptor_error_is_not_partial_success(self):
        self.lib.fixture_close_before_statx(1)
        try:
            rc,b=self.request()
            self.assertEqual(rc,-9)
            self.assertEqual(b[:1024],b'\xa5'*1024)
        finally:self.lib.fixture_close_before_statx(0)
