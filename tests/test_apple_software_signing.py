"""Cryptographic negatives use only owned generated inputs, never Apple copies."""
import datetime as dt
import hashlib
import unittest
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa,ec
from tools import validate_apple_software_signing as validator
from apple_software_signing_fixture import Fixture


class AppleSoftwareSigningTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture=Fixture()
        cls.root=cls.fixture.chain[-1].public_bytes(serialization.Encoding.DER)
        cls.now=dt.datetime.now(dt.timezone.utc)+dt.timedelta(seconds=30)

    def verify_owned(self,image,root=None):
        checks={}
        cd,cms=validator.image_components(image,checks)
        chain=validator.cms_components(cms,cd,root or self.root,checks)
        return checks,chain

    def rejected(self,image,error=None,verdict=None,root=None):
        with self.assertRaises((validator.VerificationError,ValueError,x509.ExtensionNotFound,x509.DuplicateExtension))as caught:
            self.verify_owned(image,root)
        if error:self.assertIn(error,str(caught.exception))
        if verdict:self.assertEqual(caught.exception.verdict,verdict)

    def test_generated_crypto_positive_is_not_public_apple_classification(self):
        image,_,_,_=self.fixture.image();checks,chain=self.verify_owned(image)
        self.assertEqual(len(checks['code_pages']),2)
        self.assertEqual(len(checks['special_slots']),7)
        self.assertTrue(checks['cms']['signature_math'])
        self.assertEqual(chain[0],self.fixture.chain[0])
        report=validator.validate(image,self.root,self.now)
        self.assertEqual(report['verdict'],'REJECT')
        self.assertEqual(report['error'],'official_root_pin')
        self.assertIsNone(report['classification'])
        self.assertFalse(report['runtime_status_granted'])

    def test_observed_ber_envelopes_preserve_der_signature_math(self):
        checks,_=self.verify_owned(self.fixture.image(ber_envelope=True)[0])
        self.assertTrue(checks['cms']['signature_math'])
        self.assertTrue(checks['cms']['signed_agility1'])

    def test_ber_envelope_bounds_and_der_signed_attrs(self):
        image,cd,cms,_=self.fixture.image(ber_envelope=True)
        for bad in [cms[:-2],cms+b'\0\0',b'\x04\x80payload\0\0',b'\x31\x80\0\0']:
            with self.assertRaises(validator.VerificationError):validator.cms_components(bad,cd,self.root,{})
        self.rejected(self.fixture.image(ber_envelope=True,ber_attrs=True)[0],'der_length')
        self.rejected(self.fixture.image(ber_envelope=True,ber_certset=True)[0],'unsupported_indefinite_certificate_set')
        for bad in [b'\x30\x80'*10+b'\0\0'*10,b'\x30\x80'+b'\x05\0'*4097+b'\0\0']:
            with self.assertRaises(validator.VerificationError):validator.cms_envelope_tlv(bad)

    def test_changed_code_page(self):
        image,*_=self.fixture.image();changed=bytearray(image);changed[500]^=1
        self.rejected(bytes(changed),'code_page_hash')

    def test_changed_directory(self):
        image,_,_,locations=self.fixture.image();changed=bytearray(image);changed[locations[0]+100]^=1
        self.rejected(bytes(changed),'cms_authenticated_digest')

    def test_changed_embedded_special_slot(self):
        image,_,_,locations=self.fixture.image();changed=bytearray(image);changed[locations[5]+8]^=1
        self.rejected(bytes(changed),'special_slot_hash')

    def test_external_signed_slot_is_unsupported(self):
        self.rejected(self.fixture.image(external=True)[0],'external_nonzero_special_slot','UNSUPPORTED')

    def test_alternate_directory_is_unsupported(self):
        self.rejected(self.fixture.image(extra_slot=0x1000)[0],'unsupported_superblob_slot','UNSUPPORTED')

    def test_duplicate_directory(self):self.rejected(self.fixture.image(duplicate_slot=True)[0],'duplicate_superblob_slot')
    def test_overlapping_blobs(self):self.rejected(self.fixture.image(overlap=True)[0],'superblob_overlap_bounds')
    def test_executable_extent_beyond_signed_pages(self):self.rejected(self.fixture.image(exec_size=8193)[0],'unsigned_loaded_segment')
    def test_changed_cms_signature(self):self.rejected(self.fixture.image(tamper_signature=True)[0],'signature_math')
    def test_authenticated_wrong_agility1(self):self.rejected(self.fixture.image(agility1=b'x'*20)[0],'cms_agility1_digest')
    def test_authenticated_wrong_agility2(self):self.rejected(self.fixture.image(agility2=b'x'*32)[0],'cms_agility2_digest')
    def test_duplicate_authenticated_attribute(self):self.rejected(self.fixture.image(duplicate_attribute=True)[0],'duplicate_cms_attribute')

    def test_wrong_root_binding(self):
        image,*_=self.fixture.image()
        with self.assertRaisesRegex(validator.VerificationError,'root_der_binding'):self.verify_owned(image,b'owned wrong root')

    def test_missing_production_marker(self):self.rejected(self.fixture.image(chain=self.fixture.certificates(marker=False))[0])
    def test_wrong_eku(self):self.rejected(self.fixture.image(chain=self.fixture.certificates(eku=False))[0],'codesigning_eku')
    def test_unknown_critical_extension(self):self.rejected(self.fixture.image(chain=self.fixture.certificates(critical=True))[0],'unsupported_critical_extension','UNSUPPORTED')
    def test_ca_path_length(self):
        chain=self.fixture.certificates(path_length=0)
        self.rejected(self.fixture.image(chain=chain)[0],'ca_usage_or_path_length',root=chain[-1].public_bytes(serialization.Encoding.DER))
    def test_leaf_ca_constraints(self):self.rejected(self.fixture.image(chain=self.fixture.certificates(leaf_ca=True))[0],'basic_constraints_ca')

    def test_weak_rsa_key(self):
        key=rsa.generate_private_key(public_exponent=65537,key_size=1024)
        self.rejected(self.fixture.image(chain=self.fixture.certificates(leaf_key=key))[0],'weak_rsa_key')

    def test_weak_ec_key(self):
        key=ec.generate_private_key(ec.SECP192R1())
        self.rejected(self.fixture.image(chain=self.fixture.certificates(leaf_key=key))[0],'weak_ec_key')

    def test_duplicate_certificate_extension(self):
        chain=list(self.fixture.chain);chain[0]=self.fixture.resign(chain[0],self.fixture.keys[1],duplicate_extension=True)
        self.rejected(self.fixture.image(chain=chain)[0])

    def test_nonself_md5_signature_rejected(self):
        chain=list(self.fixture.chain);chain[0]=self.fixture.resign(chain[0],self.fixture.keys[1],'1.2.840.113549.1.1.4',hashes.MD5())
        self.rejected(self.fixture.image(chain=chain)[0],'weak_certificate_signature')

    def test_legacy_digest_oids_are_rejected_before_unsupported_math(self):
        for oid in ['1.2.840.113549.1.1.2','1.2.840.113549.1.1.3']:
            chain=list(self.fixture.chain);chain[0]=self.fixture.resign(chain[0],self.fixture.keys[1],oid,hashes.MD5())
            self.rejected(self.fixture.image(chain=chain)[0],'weak_certificate_signature')

    def test_invalid_issuer_signature(self):
        wrong=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        chain=list(self.fixture.chain);chain[1]=self.fixture.resign(chain[1],wrong)
        self.rejected(self.fixture.image(chain=chain)[0],'signature_math')

    def test_duplicate_certificate_cannot_select_a_different_signer(self):
        self.rejected(self.fixture.image(chain=[*self.fixture.chain,self.fixture.chain[-1]])[0],'chain_length_or_duplicates')

    def test_sha1_is_evaluated_under_selected_not_weak_signature_rule(self):
        chain=list(self.fixture.chain);chain[0]=self.fixture.resign(chain[0],self.fixture.keys[1],'1.2.840.113549.1.1.5',hashes.SHA1())
        checks,_=self.verify_owned(self.fixture.image(chain=chain)[0]);self.assertEqual(checks['chain_predicates'],'PASS')
        self.assertTrue(checks['cms']['signature_math'])

    def test_unknown_formats_fail_closed(self):
        image,*_=self.fixture.image();changed=bytearray(image);changed[:4]=b'NOPE'
        self.rejected(bytes(changed),'macho_format','UNSUPPORTED')
        with self.assertRaises(validator.VerificationError):validator.one(b'\x30\x80\x00\x00')
        with self.assertRaises(validator.VerificationError):validator.one(b'\x02\x02\x00\x01')

    def test_missing_revocation_stays_unknown(self):
        result=validator.revocation(self.fixture.chain,[],self.now)
        self.assertEqual(result['state'],'UNKNOWN');self.assertTrue(result['unknown_is_accepted']);self.assertFalse(result['network_performed'])

    def test_fresh_issuer_crls_can_establish_good(self):
        evidence=[('crl',self.fixture.crl(index,self.now))for index in [0,1]]
        self.assertEqual(validator.revocation(self.fixture.chain,evidence,self.now)['state'],'GOOD')

    def test_authenticated_crl_revocation_rejects(self):
        evidence=[('crl',self.fixture.crl(0,self.now,revoked=True))]
        self.assertEqual(validator.revocation(self.fixture.chain,evidence,self.now)['state'],'REVOKED')

    def test_stale_and_delta_crls_are_unknown(self):
        for options in [dict(stale=True),dict(delta=True)]:
            result=validator.revocation(self.fixture.chain,[('crl',self.fixture.crl(0,self.now,**options))],self.now)
            self.assertEqual(result['state'],'UNKNOWN')

    def test_tampered_or_wrong_issuer_revocation_cannot_establish_good(self):
        data=self.fixture.crl(0,self.now);bad=data[:-1]+bytes([data[-1]^1])
        for evidence in [[('crl',bad)],[('crl',self.fixture.crl(1,self.now))]]:
            self.assertEqual(validator.revocation(self.fixture.chain,evidence,self.now)['certificates'][0]['state'],'UNKNOWN')

    def test_issuer_ocsp_good_and_revoked(self):
        evidence=[('ocsp',self.fixture.ocsp(index,self.now))for index in [0,1]]
        self.assertEqual(validator.revocation(self.fixture.chain,evidence,self.now)['state'],'GOOD')
        result=validator.revocation(self.fixture.chain,[('ocsp',self.fixture.ocsp(0,self.now,revoked=True))],self.now)
        self.assertEqual(result['state'],'REVOKED')

    def test_ocsp_single_response_critical_extension_never_good(self):
        result=validator.revocation(self.fixture.chain,[('ocsp',self.fixture.ocsp(0,self.now,single_critical=True))],self.now)
        self.assertEqual(result['state'],'UNKNOWN')
        self.assertTrue(any('extensions_unsupported'in row['reason']for row in result['certificates'][0]['responses']))

    def test_record_binds_bytes_policy_validator_and_time(self):
        image,*_=self.fixture.image();report=validator.validate(image,self.root,self.now)
        self.assertEqual(report['inputs']['image_sha256'],hashlib.sha256(image).hexdigest())
        self.assertEqual(report['policy_sha256'],hashlib.sha256(validator.canonical(validator.POLICY)).hexdigest())
        self.assertEqual(report['evaluation_time'],self.now.isoformat())
        self.assertNotIn('status_mask',report)
        self.assertEqual(report['policy_id'],'darling-production-software-signing-v1')


if __name__=='__main__':unittest.main()
