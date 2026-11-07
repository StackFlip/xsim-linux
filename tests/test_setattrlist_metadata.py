import ctypes
import mmap
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from tools.build_setattrlist_metadata import REGIONS, region, client_delta

class MetadataTests(unittest.TestCase):
    def test_unknown_client_rejected(self):
        with self.assertRaises(ValueError):client_delta(b'unknown')

    def test_validation_executes_both_frozen_layouts(self):
        # Execute the actual replacement machine code with synthetic stack
        # frames. A 99 sentinel marks arrival at the unchanged backend.
        for start,end,attr,result,size,epilogue in REGIONS:
            code=region(start,end,attr,result,size,epilogue)
            from tools.build_setattrlist_metadata import NEW_REGIONS
            self.assertEqual(code, NEW_REGIONS[REGIONS.index((start,end,attr,result,size,epilogue))])
            with tempfile.TemporaryDirectory() as d:
                p=Path(d)
                (p/'entry.s').write_text(f'''.text
push %rbp
mov %rsp,%rbp
sub $0x1100,%rsp
mov %rdi,{attr}(%rbp)
mov %rsi,{size}(%rbp)
jmp region_start
.org {start}
region_start:
.incbin "{p/'region.bin'}"
movq $99,{result}(%rbp)
jmp finish
.org {epilogue}
finish: mov {result}(%rbp),%rax
leave
ret
''')
                (p/'region.bin').write_bytes(code)
                subprocess.run(['cc','-c',str(p/'entry.s'),'-o',str(p/'o')],check=True,capture_output=True)
                subprocess.run(['objcopy','-O','binary','-j','.text',str(p/'o'),str(p/'bin')],check=True,capture_output=True)
                raw=(p/'bin').read_bytes()
                memory=mmap.mmap(-1,len(raw),prot=mmap.PROT_READ|mmap.PROT_WRITE|mmap.PROT_EXEC);memory.write(raw)
                fn=ctypes.CFUNCTYPE(ctypes.c_long,ctypes.c_void_p,ctypes.c_size_t)(ctypes.addressof(ctypes.c_char.from_buffer(memory)))
                for mask,n,expected in [(0x200,16,99),(0x200,0,-22),(0x1c38200,72,-45),(0x38000,12,-45),(0x20000,4,99),(1,4,-22),(0x20000,0,-22),(0,0,99)]:
                    a=ctypes.create_string_buffer(struct.pack('<HH5I',5,0,mask,0,0,0,0))
                    self.assertEqual(fn(a,n),expected,(hex(start),hex(mask),n))
                memory.close()

    def test_frozen_delta_is_confined_to_validation(self):
        from tools.build_setattrlist_metadata import CLIENT_SHA
        from xsim.macho import MachO
        source=Path('/mnt/DATA/xsim-linux-cache/kernel-listxattr-path-20261107-r1/provider/libsystem_kernel.dylib')
        if not source.exists(): self.skipTest('frozen client unavailable')
        old=source.read_bytes();new=client_delta(old);image=MachO(old)
        regions=[(image.file_offset(a),image.file_offset(b)) for a,b,*_ in REGIONS]
        self.assertEqual(len(old),len(new))
        self.assertTrue(all(any(a<=i<b for a,b in regions) for i,(x,y) in enumerate(zip(old,new)) if x!=y))
        with self.assertRaises(ValueError):client_delta(new)

    def test_probe_compiles(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(['clang-19','--target=x86_64-apple-ios26.5-simulator','-ffreestanding','-std=c11','-Wall','-Wextra','-Werror','-c','tools/setattrlist_metadata_probe.c','-o',d+'/p.o'],check=True,capture_output=True)

    def test_result_validation_rejects_missing_and_false_success(self):
        from tools.measure_setattrlist_metadata import verify_results
        with self.assertRaises(ValueError):verify_results('UID 1000',False)
        rows=['UID 1000']
        for mask,size,error in [(0x200,16,0),(0x200,0,22),(0x1c38200,112,45),(0x38000,12,45),(0x20000,4,0),(1,4,22)]:
            for fd in (0,1):rows.append(f'SET fdform={fd} mask={mask:08x} size={size} options=1 rc={-1 if error else 0} errno={error}')
        text='\n'.join(rows)
        self.assertEqual(verify_results(text,False)['cases'],12)
        with self.assertRaises(ValueError):verify_results(text.replace('errno=45','errno=0'),False)

    def test_owner_scope(self):
        from tools.measure_setattrlist_metadata import command,WORK
        cmd=command(WORK/'probe')
        self.assertIn('xsim-native',cmd)
        self.assertNotIn('xsim-bootstrap',cmd)
        self.assertTrue(cmd[-1].endswith('/scratch/store'))


class DisplayMetadataTests(unittest.TestCase):
    def test_display_delta_preserves_every_other_byte(self):
        from tools import build_listxattr_path as listing
        from tools import build_setattrlist_metadata as setter
        from xsim.macho import MachO
        import hashlib
        source = Path('/mnt/DATA/xsim-linux-cache/display-r7-wait-gate-v91-20261106-r1/provider/libsystem_kernel.dylib')
        if not source.exists(): self.skipTest('display client unavailable')
        direct = setter.client_delta(source.read_bytes())
        direct_image = MachO(direct)
        combined = bytearray(direct)
        for site in listing.SITES:
            offset = direct_image.file_offset(site)
            combined[offset:offset+len(listing.NEW)] = listing.NEW
        old = listing.client_delta(source.read_bytes())
        self.assertEqual(hashlib.sha256(old).hexdigest(), setter.DISPLAY_CLIENT_SHA)
        new = setter.client_delta(old)
        self.assertEqual(bytes(combined), new)
        image = MachO(old)
        ranges = [(image.file_offset(a), image.file_offset(b)) for a,b,*_ in setter.REGIONS]
        self.assertEqual(len(old), len(new))
        self.assertTrue(any(a != b for a,b in zip(old,new)))
        self.assertTrue(all(any(start <= i < end for start,end in ranges)
                            for i,(a,b) in enumerate(zip(old,new)) if a != b))
        with self.assertRaises(ValueError): setter.client_delta(new)

    def test_preimages_checked_even_if_hash_table_corrupted(self):
        from tools import build_setattrlist_metadata as setter
        from unittest.mock import patch
        import hashlib
        source = Path('/mnt/DATA/xsim-linux-cache/kernel-listxattr-path-20261107-r1/provider/libsystem_kernel.dylib')
        if not source.exists(): self.skipTest('bootstrap client unavailable')
        old = bytearray(source.read_bytes())
        from xsim.macho import MachO
        old[MachO(old).file_offset(setter.REGIONS[0][0])] ^= 1
        pin = hashlib.sha256(old).hexdigest()
        with patch.dict(setter.BASES, {pin: (setter.REGIONS, setter.OLD_REGIONS, setter.NEW_REGIONS)}):
            with self.assertRaises(ValueError): setter.client_delta(old)
