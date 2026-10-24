"""Offline v2 qualification with newly signed, entirely owned Mach-O images.

The existing Fixture is read-only. Internal image/CMS checks deliberately use
its synthetic root. Public validate() must still reject that root. No Apple
image is opened by this test module, and no runtime authority is exercised.
"""
import datetime as dt
import hashlib
import importlib
import inspect
import struct
import unittest

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from tools import validate_apple_software_signing as v1
from apple_software_signing_fixture import Fixture


LIMIT = 8192
RESERVE = 16384
BASE = 0x100000000
INFO_OFFSET = 1024
INFO = b'<?xml version="1.0"?><plist><dict/></plist>\n\x00\x00 \t\x00'


def sha(data):
    return hashlib.sha256(data).digest()


def section(**changes):
    fields = dict(name=b'__info_plist', segment=b'__TEXT',
                  address=BASE + INFO_OFFSET, size=len(INFO), offset=INFO_OFFSET,
                  align=0, reloff=0, nreloc=0, flags=0, reserved1=0,
                  reserved2=0, reserved3=0)
    fields.update(changes)
    return fields


class SignedImage:
    """Rebuild pages, CodeDirectory and CMS after every structural mutation.

    Fixture.image supplies the certificate/CMS conventions and base blobs;
    Fixture.cms signs each new CodeDirectory. No production signing key is used.
    """
    def __init__(self, fixture):
        self.fixture = fixture

    def make(self, *, metadata=INFO, sections=None, segment_changes=None,
             slot1=None, extra_hashes=None, extra_blobs=None, header_changes=None,
             fat=False, other_slice=None, **cms_options):
        original, original_cd, _, locations = self.fixture.image()
        code = bytearray(original[:LIMIT])
        code[INFO_OFFSET:INFO_OFFSET + len(metadata)] = metadata
        if sections is None:
            sections = [section(size=len(metadata))]
        encoded = []
        for row in sections:
            encoded.append(struct.pack(
                '<16s16sQQ8I', row['name'], row['segment'], row['address'],
                row['size'], row['offset'], row['align'], row['reloff'],
                row['nreloc'], row['flags'], row['reserved1'], row['reserved2'],
                row['reserved3']))
        segment = dict(name=b'__TEXT', vmaddr=BASE, vmsize=12288, fileoff=0,
                       filesize=LIMIT, maxprot=5, initprot=5,
                       nsects=len(sections), flags=0)
        segment.update(segment_changes or {})
        command = struct.pack(
            '<II16s4Q4I', 0x19, 72 + 80 * len(sections), segment['name'],
            segment['vmaddr'], segment['vmsize'], segment['fileoff'],
            segment['filesize'], segment['maxprot'], segment['initprot'],
            segment['nsects'], segment['flags']) + b''.join(encoded)
        commands = command + struct.pack('<4I', 0x1d, 16, LIMIT, RESERVE)
        header = dict(magic=0xfeedfacf, cpu=0x1000007, subtype=3, filetype=2,
                      count=2, command_size=len(commands), flags=0, reserved=0)
        header.update(header_changes or {})
        code[:32] = struct.pack('<8I', *header.values())
        code[32:32 + len(commands)] = commands
        cd = bytearray(original_cd)
        hashoff = struct.unpack_from('>I', cd, 16)[0]
        if slot1 is None:
            # Hash the actual declared extent, including a header-overlap case.
            row = sections[0] if sections else section(size=len(metadata))
            extent = bytes(code[row['offset']:row['offset'] + row['size']])
            slot1 = sha(extent)
        hashes = {1: slot1, **(extra_hashes or {})}
        for slot, value in hashes.items():
            cd[hashoff - slot * 32:hashoff - (slot - 1) * 32] = value
        for index in range(2):
            cd[hashoff + index * 32:hashoff + (index + 1) * 32] = sha(
                code[index * 4096:(index + 1) * 4096])
        cd = bytes(cd)
        cms = self.fixture.cms(cd, **cms_options)
        special = {}
        for slot in (2, 5, 7):
            at = locations[slot]
            length = struct.unpack_from('>I', original, at + 4)[0]
            special[slot] = original[at:at + length]
        blobs = [(0, cd), *special.items(),
                 (65536, struct.pack('>II', 0xfade0b01, 8 + len(cms)) + cms)]
        blobs.extend(extra_blobs or [])
        position = 12 + 8 * len(blobs)
        table, payload = [], []
        for slot, blob in blobs:
            table.append(struct.pack('>II', slot, position))
            payload.append(blob)
            position += len(blob)
        signature = (struct.pack('>III', 0xfade0cc0, position, len(blobs)) +
                     b''.join(table) + b''.join(payload))
        if len(signature) > RESERVE:
            raise AssertionError('synthetic signature exceeds reservation')
        thin = bytes(code) + signature + b'\x00' * (RESERVE - len(signature))
        image = thin
        base = 0
        if fat:
            base = 4096
            count = 2 if other_slice is not None else 1
            table = struct.pack('>II', 0xcafebabe, count)
            table += struct.pack('>5I', 0x1000007, 3, base, len(thin), 12)
            if other_slice is not None:
                other_offset = base + len(thin)
                table += struct.pack('>5I', 0x100000c, 0, other_offset,
                                     len(other_slice), 12)
            image = table + b'\x00' * (base - len(table)) + thin
            if other_slice is not None:
                image += other_slice
        return dict(image=image, thin=thin, cd=cd, cms=cms, base=base,
                    hashoff=hashoff, metadata=metadata)


class AppleSoftwareSigningV2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import here so test collection works before the independent source
        # worker lands. Missing implementation is a visible ERROR, never a skip.
        cls.v2 = importlib.import_module('tools.validate_apple_software_signing_v2')
        cls.fixture = Fixture()
        cls.builder = SignedImage(cls.fixture)
        cls.root = cls.fixture.chain[-1].public_bytes(serialization.Encoding.DER)
        cls.now = dt.datetime(2026, 10, 24, tzinfo=dt.timezone.utc)

    def image_components(self, image, checks):
        # v1 semantics are the default. An explicit representation parameter is
        # supported if the independent implementation makes it necessary.
        fn = self.v2.image_components
        parameter = inspect.signature(fn).parameters.get('representation')
        if parameter is not None and parameter.default is inspect.Parameter.empty:
            return fn(image, checks, representation='standalone-file')
        return fn(image, checks)

    def verify(self, built):
        checks = {}
        cd, cms = self.image_components(built['image'], checks)
        chain = self.v2.cms_components(cms, cd, self.root, checks)
        self.assertEqual(cd, built['cd'])
        self.assertEqual(cms, built['cms'])
        self.assertEqual(chain[0], self.fixture.chain[0])
        self.assertTrue(checks['cms']['signature_math'])
        self.assertEqual(checks['chain_predicates'], 'PASS')
        return checks

    def assert_signed_control(self, built):
        """Independent v1 CMS math and manual page checks isolate the defect."""
        checks = {}
        v1.cms_components(built['cms'], built['cd'], self.root, checks)
        self.assertTrue(checks['cms']['signature_math'])
        for index in range(2):
            expected = built['cd'][built['hashoff'] + index * 32:
                                   built['hashoff'] + (index + 1) * 32]
            self.assertEqual(sha(built['thin'][index * 4096:(index + 1) * 4096]),
                             expected)

    def rejected(self, built, error=None, verdict=None, signed=True):
        if signed:
            self.assert_signed_control(built)
        with self.assertRaises(self.v2.VerificationError) as caught:
            self.verify(built)
        if error:
            self.assertIn(error, str(caught.exception))
        if verdict:
            self.assertEqual(caught.exception.verdict, verdict)
        else:
            self.assertIn(caught.exception.verdict, ('REJECT', 'UNSUPPORTED'))
        return caught.exception

    def test_v1_preserved_and_still_unsupported(self):
        built = self.builder.make()
        self.assert_signed_control(built)
        with self.assertRaises(v1.VerificationError) as caught:
            v1.image_components(built['image'], {})
        self.assertEqual(caught.exception.code, 'external_nonzero_special_slot')
        self.assertEqual(caught.exception.verdict, 'UNSUPPORTED')
        from pathlib import Path
        self.assertEqual(hashlib.sha256(Path(v1.__file__).read_bytes()).hexdigest(),
                         '75f2eb56f89cfce4291f8a2f035dd0d5b21e1e122d4444c998b59c32bbe2a2e9')

    def test_exact_raw_extent_including_padding_and_no_blob_header(self):
        built = self.builder.make()
        checks = self.verify(built)
        row = next(row for row in checks['special_slots'] if row['slot'] == 1)
        self.assertEqual(row['result'], 'MATCH')
        self.assertEqual(row['expected_sha256'], sha(INFO).hex())
        self.assertEqual(row['actual_sha256'], sha(INFO).hex())
        self.assertEqual(len(checks['code_pages']), 2)
        self.assertTrue(all(row['matched'] for row in checks['code_pages']))
        source, = checks['metadata_sources']
        self.assertEqual(source['source_kind'], 'macho_section')
        self.assertEqual(source['representation'], 'standalone-file')
        self.assertEqual((source['segment'], source['section']),
                         ('__TEXT', '__info_plist'))
        self.assertEqual(source['load_command_index'], 0)
        self.assertEqual(source['section_index'], 0)
        self.assertEqual(source['section_header_offset'], 104)
        self.assertEqual(source['section_header_file_offset'], 104)
        self.assertEqual(source['offset'], INFO_OFFSET)
        self.assertEqual(source['file_offset'], INFO_OFFSET)
        self.assertEqual(source['size'], len(INFO))
        self.assertEqual(source['sha256'], sha(INFO).hex())
        self.assertEqual(source['expected_sha256'], sha(INFO).hex())
        self.assertEqual(source['image_sha256'], sha(built['image']).hex())
        self.assertEqual(source['slice_sha256'], sha(built['thin']).hex())
        self.assertTrue(source['code_page_hashes_verified'])
        # Internal primitive completion is deliberately not a public verdict.
        self.assertFalse(source['cms_authenticated'])
        self.assertFalse(source['external_files_used'])
        self.assertFalse(source['runtime_selector_evaluated'])
        self.assertNotEqual(sha(INFO), sha(INFO.rstrip(b'\x00 \t\n')))
        self.assertNotEqual(sha(INFO), sha(struct.pack('>II', 0xfade0b01,
                                                    8 + len(INFO)) + INFO))

    def test_raw_non_plist_bytes_are_not_parsed_or_reserialized(self):
        self.verify(self.builder.make(metadata=b'owned raw component\xff\x00\x80'))

    def test_metadata_crosses_two_authenticated_code_pages(self):
        raw = INFO * 100
        self.assertGreater(INFO_OFFSET + len(raw), 4096)
        checks = self.verify(self.builder.make(metadata=raw))
        source, = checks['metadata_sources']
        self.assertEqual(source['metadata_code_pages'], [0, 1])
        self.assertEqual(source['size'], len(raw))
        self.assertEqual(source['sha256'], sha(raw).hex())

    def test_fat_offset_added_once_and_slice_digest_bound(self):
        built = self.builder.make(fat=True)
        checks = self.verify(built)
        self.assertEqual(checks['slice']['offset'], built['base'])
        self.assertEqual(checks['slice']['size'], len(built['thin']))
        self.assertEqual(checks['slice']['sha256'], sha(built['thin']).hex())
        source, = checks['metadata_sources']
        self.assertEqual(source['file_offset'], built['base'] + INFO_OFFSET)
        self.assertEqual(source['section_header_file_offset'], built['base'] + 104)
        self.assertEqual(source['image_sha256'], sha(built['image']).hex())

    def test_explicit_representation_cannot_select_external_bundle_metadata(self):
        built = self.builder.make()
        for representation in ('bundle', 'auto', '', None):
            with self.subTest(representation=representation):
                with self.assertRaises(self.v2.VerificationError) as caught:
                    self.v2.image_components(built['image'], {},
                                             representation=representation)
                self.assertEqual(caught.exception.verdict, 'UNSUPPORTED')

    def test_zero_slot_cannot_leave_present_info_unsigned(self):
        self.rejected(self.builder.make(slot1=b'\x00' * 32))

    def test_legacy_no_info_positive_remains_supported(self):
        checks = self.verify(self.builder.make(sections=[], slot1=b'\x00' * 32))
        self.assertEqual(checks['metadata_sources'], [])
        self.assertEqual(checks['special_slots'][0]['result'], 'ABSENT')

    def test_other_architecture_metadata_cannot_supply_missing_selected_info(self):
        other = self.builder.make()['thin']
        self.rejected(self.builder.make(sections=[], fat=True, other_slice=other),
                      'external_nonzero_special_slot', 'UNSUPPORTED')

    def test_same_image_digest_mismatch_with_valid_pages_and_cms(self):
        self.rejected(self.builder.make(slot1=sha(b'different metadata')),
                      'special_slot_hash_1', 'REJECT')

    def test_trimming_or_extending_extent_cannot_match(self):
        for wrong in (INFO.rstrip(b'\x00 \t\n'), INFO + b'\x00', INFO[:-1]):
            with self.subTest(wrong=wrong):
                self.rejected(self.builder.make(slot1=sha(wrong)),
                              'special_slot_hash_1', 'REJECT')

    def test_aligned_section_hashes_size_not_alignment_gap(self):
        self.verify(self.builder.make(sections=[section(align=10)]))

    def test_missing_info_has_no_arbitrary_fallback(self):
        for rows in ([], [section(name=b'__other')],
                     [section(segment=b'__DATA')]):
            with self.subTest(sections=rows):
                self.rejected(self.builder.make(sections=rows))

    def test_duplicate_info_sections_rejected_even_when_both_match(self):
        self.rejected(self.builder.make(sections=[section(), section()]))

    def test_overlapping_unrelated_section_cannot_hide_info(self):
        self.rejected(self.builder.make(sections=[section(), section(name=b'__other')]))

    def test_hidden_name_suffix_is_not_a_second_spelling(self):
        self.rejected(self.builder.make(sections=[section(name=b'__info_plist\x00x')]))

    def test_competing_info_superblob_is_rejected(self):
        blob = struct.pack('>II', 0xfade0b01, 8 + len(INFO)) + INFO
        self.rejected(self.builder.make(extra_blobs=[(1, blob)]))

    def test_unrelated_nonzero_external_slots_remain_unsupported(self):
        for slot in (3, 4, 6):
            with self.subTest(slot=slot):
                self.rejected(self.builder.make(extra_hashes={slot: sha(INFO)}),
                              'external_nonzero_special_slot', 'UNSUPPORTED')

    def test_section_count_must_fit_load_command(self):
        for count in (0, 2, 0xffffffff):
            with self.subTest(count=count):
                self.rejected(self.builder.make(segment_changes={'nsects': count}))

    def test_malformed_load_command_extent(self):
        for changes in ({'command_size': 8}, {'command_size': 0xffffffff},
                        {'count': 3}, {'count': 0}):
            with self.subTest(changes=changes):
                self.rejected(self.builder.make(header_changes=changes))

    def test_section_cannot_overlap_header_or_load_commands(self):
        for offset in (0, 31, 32, 100, 199):
            with self.subTest(offset=offset):
                self.rejected(self.builder.make(sections=[section(
                    offset=offset, address=BASE + offset, size=16)]))

    def test_section_extent_must_stay_in_slice_and_signed_region(self):
        for offset, size in ((LIMIT - 1, 2), (LIMIT, 16),
                             (LIMIT + RESERVE, 1), (0xffffffff, 16),
                             (INFO_OFFSET, 0xffffffffffffffff)):
            with self.subTest(offset=offset, size=size):
                self.rejected(self.builder.make(sections=[section(
                    offset=offset, address=BASE + offset, size=size)]))

    def test_section_must_be_file_backed_regular_data(self):
        # S_ZEROFILL, S_GB_ZEROFILL and S_THREAD_LOCAL_ZEROFILL have no raw
        # file data. A regular section is the deliberately narrow v2 format.
        for flags in (1, 12, 18):
            with self.subTest(flags=flags):
                self.rejected(self.builder.make(sections=[section(flags=flags)]))

    def test_section_must_fit_declared_segment_file_range(self):
        self.rejected(self.builder.make(segment_changes={'filesize': 1000}))

    def test_section_vm_bounds_and_mapping_are_checked(self):
        for changes in ({'address': BASE - 1}, {'address': BASE + 12288},
                        {'address': 0xffffffffffffffff},
                        {'address': BASE + INFO_OFFSET + 1},
                        {'align': 64}, {'align': 11}):
            with self.subTest(changes=changes):
                self.rejected(self.builder.make(sections=[section(**changes)]))

    def test_empty_or_relocated_info_is_not_supported(self):
        for changes in ({'size': 0}, {'reloff': 64},
                        {'reloff': 64, 'nreloc': 1},
                        {'reloff': 0xffffffff, 'nreloc': 1},
                        {'reserved1': 1}, {'reserved2': 1}, {'reserved3': 1}):
            with self.subTest(changes=changes):
                self.rejected(self.builder.make(sections=[section(**changes)]))

    def test_unsigned_loaded_segment_still_rejected(self):
        self.rejected(self.builder.make(segment_changes={'filesize': LIMIT + 1}),
                      'unsigned_loaded_segment', 'REJECT')

    def test_changed_page_still_rejected(self):
        built = self.builder.make()
        changed = bytearray(built['image'])
        changed[500] ^= 1
        built['image'] = bytes(changed)
        self.rejected(built, 'code_page_hash', 'REJECT', signed=False)

    def test_changed_cms_signature_still_rejected(self):
        self.rejected(self.builder.make(tamper_signature=True),
                      'signature_math', 'REJECT', signed=False)

    def test_authenticated_agility_failures_still_rejected(self):
        for options, error in (({'agility1': b'x' * 20}, 'cms_agility1_digest'),
                               ({'agility2': b'x' * 32}, 'cms_agility2_digest'),
                               ({'duplicate_attribute': True},
                                'duplicate_cms_attribute')):
            with self.subTest(options=options):
                self.rejected(self.builder.make(**options), error, 'REJECT',
                              signed=False)

    def test_existing_certificate_policy_still_applies(self):
        for options in ({'marker': False}, {'eku': False}, {'leaf_ca': True},
                        {'critical': True}):
            with self.subTest(options=options):
                chain = self.fixture.certificates(**options)
                with self.assertRaises((self.v2.VerificationError,
                                        x509.ExtensionNotFound)):
                    self.verify(self.builder.make(chain=chain))

    def test_ber_envelope_preserves_strict_signed_attributes(self):
        self.verify(self.builder.make(ber_envelope=True))
        self.rejected(self.builder.make(ber_envelope=True, ber_attrs=True),
                      'der_length', 'REJECT', signed=False)

    def test_public_validate_does_not_trust_synthetic_root(self):
        built = self.builder.make()
        self.verify(built)
        report = self.v2.validate(built['image'], self.root, self.now)
        self.assertEqual(report['verdict'], 'REJECT')
        self.assertEqual(report['error'], 'official_root_pin')
        self.assertIsNone(report['classification'])
        self.assertFalse(report['runtime_status_granted'])
        self.assertNotIn('status_mask', report)

    def test_policy_version_and_record_are_distinct_from_frozen_v1(self):
        built = self.builder.make()
        report = self.v2.validate(built['image'], self.root, self.now, evidence=())
        self.assertNotEqual(report['policy_id'], v1.POLICY['id'])
        self.assertGreater(report['policy']['version'], 1)
        self.assertEqual(report['policy_sha256'],
                         sha(self.v2.canonical(self.v2.POLICY)).hex())
        self.assertEqual(report['inputs']['image_sha256'], sha(built['image']).hex())
        self.assertEqual(report['evaluation_time'], self.now.isoformat())
        self.assertFalse(report['policy']['runtime_status_authority'])


if __name__ == '__main__':
    unittest.main()
