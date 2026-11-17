import struct
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from apple_software_signing_fixture import Fixture
from tools import signature_catalog as c


class CatalogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f = Fixture()
        cls.root = cls.f.chain[-1].public_bytes(serialization.Encoding.DER)

    def verify(self, image):
        # Synthetic root is accepted only inside this test's lexical scope.
        with patch.object(c.v, 'ROOT_SHA256', c.sha(self.root)):
            return c.verify(image, self.root)

    def test_valid_and_missing_team(self):
        image, cd, _, _ = self.f.image()
        r = self.verify(image)
        self.assertEqual(r['verdict'], 'ACCEPT')
        self.assertIsNone(r['team'])
        self.assertEqual(r['cdhash'], c.sha(cd)[:40])
        self.assertEqual(r['identifier'], 'org.xsim.owned-signing-fixture')
        self.assertEqual(set(r['checks']['catalog_payload']['blobs']), {'2','5','7'})

    def test_altered_page(self):
        image = bytearray(self.f.image()[0]); image[1024] ^= 1
        self.assertEqual(self.verify(image)['reason'], 'code_page_hash_0')

    def test_altered_identifier(self):
        image, _, _, locations = self.f.image()
        image = bytearray(image); image[locations[0]+88] ^= 1
        self.assertNotEqual(self.verify(image)['verdict'], 'ACCEPT')

    def test_wrong_root(self):
        self.assertEqual(c.verify(self.f.image()[0],self.root)['reason'], 'official_root_pin')

    def test_malformed_offset(self):
        image = bytearray(self.f.image()[0]); struct.pack_into('<I',image,112,0xffffffff)
        self.assertNotEqual(self.verify(image)['verdict'], 'ACCEPT')

    def test_unsupported_directory(self):
        image, _, _, locations = self.f.image()
        image = bytearray(image); struct.pack_into('>I',image,locations[0]+8,0x20500)
        self.assertEqual(self.verify(image)['verdict'], 'UNSUPPORTED')

    def test_cms_and_special_slot_tampering(self):
        self.assertNotEqual(self.verify(self.f.image(tamper_signature=True)[0])['verdict'], 'ACCEPT')
        image, _, _, locations = self.f.image()
        image = bytearray(image); image[locations[5]+8] ^= 1
        self.assertEqual(self.verify(image)['reason'], 'special_slot_hash_5')

    def test_general_raw_bundle_components(self):
        import hashlib
        image, directory, _, locations = self.f.image()
        code = image[:8192]
        cd = bytearray(directory)
        hash_offset = struct.unpack_from('>I', cd, 16)[0]
        bundle = {1: b'raw Info.plist bytes', 3: b'raw CodeResources bytes'}
        for slot, data in bundle.items():
            cd[hash_offset-slot*32:hash_offset-(slot-1)*32] = hashlib.sha256(data).digest()
        cms = self.f.cms(bytes(cd))
        blobs = [(0, bytes(cd))]
        for slot in (2,5,7):
            at = locations[slot]; size = struct.unpack_from('>I',image,at+4)[0]
            blobs.append((slot,image[at:at+size]))
        blobs.append((65536,struct.pack('>II',0xfade0b01,len(cms)+8)+cms))
        offset = 12+8*len(blobs); table=[]; payload=b''
        for slot, blob in blobs:
            table.append(struct.pack('>II',slot,offset));payload+=blob;offset+=len(blob)
        signature = struct.pack('>III',0xfade0cc0,offset,len(blobs))+b''.join(table)+payload
        image = code+signature+bytes(16384-len(signature))
        with patch.object(c.v,'ROOT_SHA256',c.sha(self.root)):
            self.assertEqual(c.verify(image,self.root,bundle)['verdict'],'ACCEPT')
            self.assertNotEqual(c.verify(image,self.root,{1:b'changed',3:bundle[3]})['verdict'],'ACCEPT')
