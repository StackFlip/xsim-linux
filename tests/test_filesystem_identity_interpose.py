"""Compile both namespaces and check the deliberate host admission limit."""
from pathlib import Path
import subprocess
import struct
import tempfile
import unittest
from tools.build_filesystem_identity import DATA,ROOT
from xsim.macho import MachO
class InterposeTests(unittest.TestCase):
    def test_host_disabled_and_simulator_canonical_objects(self):
        with tempfile.TemporaryDirectory(dir=DATA) as work:
            for name,define,expected in [('host','XSIM_DISABLE_PUBLIC_INTERPOSE',0),('sim','XSIM_SIMULATOR_PUBLIC',144),('host-enabled','UNUSED',256),('host-enumeration','XSIM_ENUMERATION_PUBLIC_ONLY',64)]:
                output=Path(work)/(name+'.o')
                subprocess.run(['clang-19','--target=x86_64-apple-macos11.0','-std=c11','-ffreestanding','-fPIC','-O2','-Wall','-Wextra','-Werror','-D'+define,'-c',str(ROOT/'native/filesystem_api_interpose.c'),'-o',str(output)],check=True,capture_output=True)
                image=MachO.open(output)
                size=0
                for kind,offset,_ in image.commands:
                    if kind!=0x19:continue
                    count=struct.unpack_from('<I',image.data,offset+64)[0]
                    for index in range(count):
                        section=offset+72+index*80
                        if image.data[section:section+16].rstrip(b'\0')==b'__interpose':
                            size+=struct.unpack_from('<Q',image.data,section+40)[0]
                self.assertEqual(size,expected)
