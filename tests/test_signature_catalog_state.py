import subprocess
import tempfile
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'native'
PROGRAM=r'''
#include "signature_catalog.hpp"
#include <cassert>
int main() {
    Xsim::CatalogRecord record;record.codeLimit=4096;
    Xsim::StartupIdentity id{42,1,123,17,19};
    Xsim::CatalogBinding state;
    Xsim::MainImageJoin joined;joined.error=0;joined.verdictMatched=true;joined.mountReadonly=true;
    assert(!state.current(id,"generation"));
    state.commitVerified(record,id,"generation",joined,0x1000);
    assert(state.current(id,"generation"));
    auto changed=id;changed.epoch++;
    assert(!state.current(changed,"generation")); // successful exec needs a new binding
    changed=id;changed.process++;
    assert(!state.current(changed,"generation")); // PID reuse/new process birth
    changed=id;changed.task++;
    assert(!state.current(changed,"generation")); // fork cannot inherit a parent binding
    changed=id;changed.auditVersion++;
    assert(!state.current(changed,"generation"));
    assert(!state.current(id,"replacement")); // catalog generation retirement
    assert(state.current(id,"generation")); // failed exec preserving old identity
    state.invalidate();assert(!state.current(id,"generation"));
    assert(!state.current(id,"generation")); // restored bytes cannot revalidate
    state.reset();assert(!state.current(id,"generation"));
    joined.error=116;state.commitVerified(record,id,"generation",joined,0x1000);
    assert(!state.current(id,"generation")); // stale load receipt
    joined.error=0;joined.mountReadonly=false;state.commitVerified(record,id,"generation",joined,0x1000);
    assert(!state.current(id,"generation"));
}
'''

class CatalogStateTests(unittest.TestCase):
    def test_transitions(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'test.cpp').write_text(PROGRAM)
            subprocess.run(['c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(SOURCE),str(p/'test.cpp'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)

    def test_table_digest_and_bounds(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); table=root/'server.tsv'
            fields=['a'*64,'b'*64,'64','0','64','32','c'*40,'org.xsim.fixture','-','d'*64,'e'*64,'f'*64]
            data='XSIM_CATALOG_V1\t'+'1'*64+'\n'+('\t'.join(fields)+'\n')*2
            table.write_text(data);table.chmod(0o444)
            source=root/'parser.cpp'
            source.write_text(r'''#include "signature_catalog.hpp"
#include <cassert>
int main(){
 const auto& c=Xsim::SignatureCatalog::get(); if(c.records.size()!=1)return 1;
 Xsim::CatalogBinding b;Xsim::StartupIdentity id{1,2,3,4,5};
 assert(!b.publish(id));Xsim::MainImageJoin j;j.error=0;j.verdictMatched=true;j.mountReadonly=true;
 b.commitVerified(c.records.front(),id,c.generation,j,4096);assert(b.publish(id));
 auto stale=id;stale.epoch++;assert(!b.publish(stale));
 b.invalidate();assert(!b.publish(id));b.reset();assert(!b.publish(id));
 auto other=c.records.front();other.image=std::string(64,'b');
 b.commitVerified(other,id,c.generation,j,4096);assert(!b.publish(id));return 0;
}
''')
            subprocess.run(['c++','-std=c++17','-I',str(SOURCE),'-DXSIM_CATALOG_PATH="'+str(table)+'"',
                '-DXSIM_CATALOG_SHA="'+hashlib.sha256(data.encode()).hexdigest()+'"','-DXSIM_CATALOG_PUBLISH_IMAGE="'+'a'*64+'"',str(source),'-o',str(root/'parser')],check=True)
            self.assertEqual(subprocess.run([str(root/'parser')]).returncode,0)
            table.chmod(0o644);table.write_text(data.replace('org.xsim.fixture','org.xsim.changed'));table.chmod(0o444)
            self.assertEqual(subprocess.run([str(root/'parser')]).returncode,1)

    def test_publish_all_flag(self):
        import hashlib
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); table=root/'server.tsv'; unmatched=root/'unmatched.bin'
            unmatched.write_bytes(b'unmatched-binary-payload'*4)
            rec_a=['a'*64,'b'*64,'64','0','64','32','c'*40,'org.xsim.fixture.a','-','d'*64,'e'*64,'f'*64]
            rec_b=['2'*64,'3'*64,'128','16','96','48','4'*40,'org.xsim.fixture.b','TEAMB12345','5'*64,'6'*64,'7'*64]
            data='XSIM_CATALOG_V1\t'+'1'*64+'\n'+'\t'.join(rec_a)+'\n'+'\t'.join(rec_b)+'\n'
            table.write_text(data);table.chmod(0o444)
            digest=hashlib.sha256(data.encode()).hexdigest()
            source=root/'publish_all.cpp'
            source.write_text(r'''#include "signature_catalog.hpp"
#include <cassert>
#include <fcntl.h>
#include <string>
#include <unistd.h>
int main(int argc, char** argv) {
    const auto& c = Xsim::SignatureCatalog::get();
    Xsim::CatalogBinding b;
    Xsim::StartupIdentity id{1, 2, 3, 4, 5};
    Xsim::MainImageJoin j; j.error = 0; j.verdictMatched = true; j.mountReadonly = true;
    assert(!b.publish(id));
    if (argc > 1 && std::string(argv[1]) == "--expect-tampered") {
        if (!c.records.empty() || !c.generation.empty()) return 1;
        Xsim::CatalogRecord dummy; dummy.image = std::string(64, 'a'); dummy.codeLimit = 32;
        b.commitVerified(dummy, id, c.generation, j, 4096);
        assert(!b.publish(id));
        b.commitVerified(dummy, id, std::string(64, '1'), j, 4096);
        assert(!b.publish(id));
        return 0;
    }
    if (c.records.size() != 2) return 1;
    b.commitVerified(c.records[0], id, c.generation, j, 4096);
    assert(b.publish(id));
    auto stale = id; stale.epoch++; assert(!b.publish(stale));
    stale = id; stale.process++; assert(!b.publish(stale));
    stale = id; stale.task++; assert(!b.publish(stale));
    stale = id; stale.auditPid++; assert(!b.publish(stale));
    stale = id; stale.auditVersion++; assert(!b.publish(stale));
    assert(b.publish(id));
    b.invalidate(); assert(!b.publish(id));
    b.reset(); assert(!b.publish(id));
    b.commitVerified(c.records[1], id, c.generation, j, 4096);
#ifdef EXPECT_RECORD_B_TRUE
    assert(b.publish(id));
#else
    assert(!b.publish(id));
#endif
    if (argc > 1) {
        int fd = ::open(argv[1], O_RDONLY);
        assert(fd >= 0);
        b.bind(fd, ::getpid(), 0, 64, 4096, id);
        ::close(fd);
        assert(!b.publish(id));
    }
    return 0;
}
''')
            subprocess.run([
                'c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(SOURCE),
                '-DXSIM_CATALOG_PATH="'+str(table)+'"',
                '-DXSIM_CATALOG_SHA="'+digest+'"',
                '-DXSIM_CATALOG_PUBLISH_ALL','-DEXPECT_RECORD_B_TRUE',
                str(source),'-o',str(root/'publish_all'),
            ], check=True)
            subprocess.run([str(root/'publish_all'), str(unmatched)], check=True)

            subprocess.run([
                'c++','-std=c++17','-Wall','-Wextra','-Werror','-I',str(SOURCE),
                '-DXSIM_CATALOG_PATH="'+str(table)+'"',
                '-DXSIM_CATALOG_SHA="'+digest+'"',
                '-DXSIM_CATALOG_PUBLISH_IMAGE="'+'a'*64+'"',
                str(source),'-o',str(root/'publish_single'),
            ], check=True)
            subprocess.run([str(root/'publish_single'), str(unmatched)], check=True)

            table.chmod(0o644)
            subprocess.run([str(root/'publish_all'), '--expect-tampered'], check=True)
            table.write_text(data.replace('org.xsim.fixture.a','org.xsim.tampered'))
            table.chmod(0o444)
            subprocess.run([str(root/'publish_all'), '--expect-tampered'], check=True)

    @staticmethod
    def _build_v2_bundle(root: Path):
        import hashlib
        import struct

        gen = '1' * 64
        xml_real = b'<plist><dict/></plist>'
        der_real = b'\x70\x06\x02\x01\x01\xb0\x01\x00'
        slot5_real = struct.pack('>II', 0xfade7171, 8 + len(xml_real)) + xml_real
        slot7_real = struct.pack('>II', 0xfade7172, 8 + len(der_real)) + der_real
        empty_slot5 = (
            b'\xfa\xdeqq\x00\x00\x00\xbd<?xml version="1.0" encoding="UTF-8"?>\n'
            b'<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
            b'<plist version="1.0">\n<dict/>\n</plist>\n'
        )
        empty_slot7 = b'\xfa\xdeqr\x00\x00\x00\x0fp\x05\x02\x01\x01\xb0\x00'
        sec_xml = b'<plist><dict><key>com.apple.test</key><true/></dict></plist>'
        sec_der = b'\x70\x08\x02\x01\x01\xb0\x03\x01\x02\x03'

        header = b'XSIM_ENTITLEMENTS_V1\n' + gen.encode('ascii') + b'\n'
        body = bytearray()
        spans = {}
        for name, blob in (
            ('slot5_real', slot5_real),
            ('slot7_real', slot7_real),
            ('empty_slot5', empty_slot5),
            ('empty_slot7', empty_slot7),
            ('sec_xml', sec_xml),
            ('sec_der', sec_der),
        ):
            off = len(header) + len(body)
            body.extend(blob)
            spans[name] = (off, len(blob), hashlib.sha256(blob).hexdigest(), blob)

        pack_bytes = header + bytes(body)
        pack_sha = hashlib.sha256(pack_bytes).hexdigest()

        def row(img_ch: str, ident: str, s5, s7, sx, sd) -> str:
            base = [img_ch * 64, 'b' * 64, '1024', '0', '1024', '512', 'c' * 40, ident, '-', 'd' * 64, 'e' * 64, 'f' * 64]
            for sp in (s5, s7, sx, sd):
                if sp is None:
                    base.extend(['0', '0', '-'])
                else:
                    base.extend([str(sp[0]), str(sp[1]), sp[2]])
            return '\t'.join(base)

        tsv_text = (
            f'XSIM_CATALOG_V2\t{gen}\t{pack_sha}\n'
            + row('1', 'org.xsim.real', spans['slot5_real'], spans['slot7_real'], spans['sec_xml'], spans['sec_der']) + '\n'
            + row('2', 'org.xsim.stub', spans['empty_slot5'], spans['empty_slot7'], spans['sec_xml'], spans['sec_der']) + '\n'
            + row('3', 'org.xsim.absent', None, None, None, None) + '\n'
        )
        table = root / 'server.v2.tsv'
        pack = root / 'entitlements.bin'
        table.write_text(tsv_text)
        pack.write_bytes(pack_bytes)
        table.chmod(0o444)
        pack.chmod(0o444)
        return table, pack, tsv_text, pack_bytes, hashlib.sha256(tsv_text.encode()).hexdigest(), pack_sha, spans

    def test_v2_catalog_parsing_and_guards(self):
        import hashlib
        import struct

        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            table, pack, tsv_text, pack_bytes, tsv_sha, pack_sha, spans = self._build_v2_bundle(root)
            checker = root / 'v2_check.cpp'
            checker.write_text(r'''#include "signature_catalog.hpp"
#include <cassert>
#include <cstring>
#include <iostream>

int main(int argc, char** argv) {
    const auto& c = Xsim::SignatureCatalog::get();
    if (argc > 1 && std::string(argv[1]) == "--expect-invalid") {
        if (!c.generation.empty() || !c.records.empty() || !c.entitlementPack.empty()) {
            std::cerr << "expected invalid catalog, got gen=" << c.generation
                      << " recs=" << c.records.size()
                      << " pack=" << c.entitlementPack.size() << "\n";
            return 1;
        }
        return 0;
    }
    if (c.generation.size() != 64 || c.records.size() != 3 || c.entitlementPack.empty()) return 1;
    assert(c.records[0].identifier == "org.xsim.real");
    assert(c.records[0].slot5.length == 30);
    assert(c.records[0].slot7.length == 16);
    assert(c.records[0].secXml.length > 0);
    assert(c.records[0].secDer.length > 0);
    assert(c.records[1].identifier == "org.xsim.stub");
    assert(c.records[1].slot5.length == Xsim::kEmptySlot5Len);
    assert(c.records[1].slot5.sha256 == Xsim::kEmptySlot5Sha);
    assert(c.records[1].slot7.length == Xsim::kEmptySlot7Len);
    assert(c.records[1].slot7.sha256 == Xsim::kEmptySlot7Sha);
    assert(c.records[2].identifier == "org.xsim.absent");
    assert(c.records[2].slot5.length == 0 && c.records[2].slot5.offset == 0 && c.records[2].slot5.sha256.empty());
    assert(c.records[2].secDer.length == 0);
    return 0;
}
''')
            exe = root / 'v2_check'
            subprocess.run([
                'c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', str(SOURCE),
                f'-DXSIM_CATALOG_PATH="{table}"',
                f'-DXSIM_CATALOG_SHA="{tsv_sha}"',
                f'-DXSIM_ENTITLEMENTS_PATH="{pack}"',
                f'-DXSIM_ENTITLEMENTS_SHA="{pack_sha}"',
                str(checker), '-o', str(exe),
            ], check=True)
            subprocess.run([str(exe)], check=True)

            # Writable entitlements.bin must fail closed.
            pack.chmod(0o644)
            subprocess.run([str(exe), '--expect-invalid'], check=True)
            pack.chmod(0o444)

            # Tampered byte in entitlements.bin must fail SHA check.
            pack.chmod(0o644)
            tampered_pack = bytearray(pack_bytes)
            tampered_pack[-1] ^= 1
            pack.write_bytes(bytes(tampered_pack))
            pack.chmod(0o444)
            subprocess.run([str(exe), '--expect-invalid'], check=True)

            # Restore pack, test V1 header rejection when XSIM_ENTITLEMENTS_PATH is defined.
            pack.chmod(0o644)
            pack.write_bytes(pack_bytes)
            pack.chmod(0o444)
            subprocess.run([str(exe)], check=True)

            bad_cases = []
            # 1. V1 header with V2 build flags
            bad_cases.append(('v1_header', 'XSIM_CATALOG_V1\t' + '1' * 64 + '\n' + tsv_text.split('\n', 1)[1], pack_bytes))
            # 2. Header entitlement SHA mismatch
            bad_cases.append(('header_ent_sha_mismatch', tsv_text.replace(pack_sha, '0' * 64, 1), pack_bytes))
            # 3. Span SHA mismatch in TSV
            bad_cases.append(('span_sha_mismatch', tsv_text.replace(spans['sec_xml'][2], 'a' * 64, 1), pack_bytes))
            # 4. Out-of-bounds span offset/length
            bad_cases.append(('oob_span', tsv_text.replace(f"\t{spans['sec_xml'][0]}\t{spans['sec_xml'][1]}\t", f"\t{len(pack_bytes) - 2}\t8\t", 1), pack_bytes))
            # 5. Absent length with non-zero offset
            bad_cases.append(('absent_nonzero_off', tsv_text.replace('\t0\t0\t-\n', '\t1\t0\t-\n', 1), pack_bytes))
            # 6. Wrong slot5 magic in pack
            bad_slot5 = struct.pack('>II', 0xfade7172, 30) + b'<plist><dict/></plist>'
            bad_p6 = pack_bytes[:spans['slot5_real'][0]] + bad_slot5 + pack_bytes[spans['slot5_real'][0] + 30:]
            bad_t6 = tsv_text.replace(pack_sha, hashlib.sha256(bad_p6).hexdigest()).replace(
                spans['slot5_real'][2], hashlib.sha256(bad_slot5).hexdigest()
            )
            bad_cases.append(('bad_slot5_magic', bad_t6, bad_p6))
            # 7. secDer not starting with 0x70
            bad_der = b'\x30' + spans['sec_der'][3][1:]
            bad_p7 = pack_bytes[:spans['sec_der'][0]] + bad_der + pack_bytes[spans['sec_der'][0] + len(bad_der):]
            bad_t7 = tsv_text.replace(pack_sha, hashlib.sha256(bad_p7).hexdigest()).replace(
                spans['sec_der'][2], hashlib.sha256(bad_der).hexdigest()
            )
            bad_cases.append(('bad_sec_der_byte', bad_t7, bad_p7))
            # 8. secXml exceeding 1 MiB wrapped cap (8 + len > 1024*1024)
            big_xml = b'A' * (1024 * 1024 - 7)
            big_p8 = pack_bytes + big_xml
            big_off = len(pack_bytes)
            big_sha = hashlib.sha256(big_xml).hexdigest()
            bad_t8 = tsv_text.replace(pack_sha, hashlib.sha256(big_p8).hexdigest()).replace(
                f"{spans['sec_xml'][0]}\t{spans['sec_xml'][1]}\t{spans['sec_xml'][2]}",
                f"{big_off}\t{len(big_xml)}\t{big_sha}",
                1,
            )
            bad_cases.append(('oversized_sec_xml', bad_t8, big_p8))

            for label, bad_tsv, bad_pack in bad_cases:
                sub = root / label
                sub.mkdir()
                bt = sub / 'server.v2.tsv'
                bp = sub / 'entitlements.bin'
                bt.write_text(bad_tsv)
                bp.write_bytes(bad_pack)
                bt.chmod(0o444)
                bp.chmod(0o444)
                bexe = sub / 'check'
                subprocess.run([
                    'c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', str(SOURCE),
                    f'-DXSIM_CATALOG_PATH="{bt}"',
                    f'-DXSIM_CATALOG_SHA="{hashlib.sha256(bad_tsv.encode()).hexdigest()}"',
                    f'-DXSIM_ENTITLEMENTS_PATH="{bp}"',
                    f'-DXSIM_ENTITLEMENTS_SHA="{hashlib.sha256(bad_pack).hexdigest()}"',
                    str(checker), '-o', str(bexe),
                ], check=True)
                subprocess.run([str(bexe), '--expect-invalid'], check=True)

            # 9. Oversized entitlements.bin (> 32 MiB) rejected at stat size check.
            big_dir = root / 'oversize_pack'
            big_dir.mkdir()
            big_pack = big_dir / 'entitlements.bin'
            with big_pack.open('wb') as fh:
                fh.truncate(32 * 1024 * 1024 + 1)
            big_pack.chmod(0o444)
            big_pack_sha = '0' * 64
            big_tsv = tsv_text.replace(pack_sha, big_pack_sha, 1)
            big_table = big_dir / 'server.v2.tsv'
            big_table.write_text(big_tsv)
            big_table.chmod(0o444)
            bexe = big_dir / 'check'
            subprocess.run([
                'c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', str(SOURCE),
                f'-DXSIM_CATALOG_PATH="{big_table}"',
                f'-DXSIM_CATALOG_SHA="{hashlib.sha256(big_tsv.encode()).hexdigest()}"',
                f'-DXSIM_ENTITLEMENTS_PATH="{big_pack}"',
                f'-DXSIM_ENTITLEMENTS_SHA="{big_pack_sha}"',
                str(checker), '-o', str(bexe),
            ], check=True)
            subprocess.run([str(bexe), '--expect-invalid'], check=True)

    def test_select_entitlement_span_and_blob_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            table, pack, _, _, tsv_sha, pack_sha, _ = self._build_v2_bundle(root)
            src = root / 'entitlement_ops.cpp'
            src.write_text(r'''#include "signature_catalog.hpp"
#include <cassert>
#include <cstring>
#include <string>
#include <vector>

static uint32_t be32(const unsigned char* p) {
    return (static_cast<uint32_t>(p[0]) << 24) |
           (static_cast<uint32_t>(p[1]) << 16) |
           (static_cast<uint32_t>(p[2]) << 8) |
           static_cast<uint32_t>(p[3]);
}

int main() {
    const auto& c = Xsim::SignatureCatalog::get();
    assert(c.records.size() == 3);
    const auto& realRec = c.records[0];
    const auto& stubRec = c.records[1];
    const auto& absentRec = c.records[2];

    const Xsim::BlobSpan* span = nullptr;
    bool wrap = false;
    const char* source = nullptr;

    // Non-empty slot5/slot7 take precedence over sections regardless of simSectionPolicy.
    for (bool pol : {false, true}) {
        Xsim::selectEntitlementSpan(realRec, 7, pol, span, wrap, source);
        assert(span == &realRec.slot5 && !wrap && std::string(source) == "slot5");
        Xsim::selectEntitlementSpan(realRec, 16, pol, span, wrap, source);
        assert(span == &realRec.slot7 && !wrap && std::string(source) == "slot7");
    }

    // Empty stub + section: policy toggles sec_xml/sec_der vs slot5_stub/slot7_stub.
    Xsim::selectEntitlementSpan(stubRec, 7, true, span, wrap, source);
    assert(span == &stubRec.secXml && wrap && std::string(source) == "sec_xml");
    Xsim::selectEntitlementSpan(stubRec, 16, true, span, wrap, source);
    assert(span == &stubRec.secDer && wrap && std::string(source) == "sec_der");

    Xsim::selectEntitlementSpan(stubRec, 7, false, span, wrap, source);
    assert(span == &stubRec.slot5 && !wrap && std::string(source) == "slot5_stub");
    Xsim::selectEntitlementSpan(stubRec, 16, false, span, wrap, source);
    assert(span == &stubRec.slot7 && !wrap && std::string(source) == "slot7_stub");

    // Empty stub without section falls back to slot5_stub even with policy enabled.
    auto stubNoSec = stubRec;
    stubNoSec.secXml = Xsim::BlobSpan{};
    stubNoSec.secDer = Xsim::BlobSpan{};
    Xsim::selectEntitlementSpan(stubNoSec, 7, true, span, wrap, source);
    assert(span == &stubNoSec.slot5 && !wrap && std::string(source) == "slot5_stub");
    Xsim::selectEntitlementSpan(stubNoSec, 16, true, span, wrap, source);
    assert(span == &stubNoSec.slot7 && !wrap && std::string(source) == "slot7_stub");

    // Absent everything.
    Xsim::selectEntitlementSpan(absentRec, 7, true, span, wrap, source);
    assert(span == nullptr && !wrap && std::string(source) == "absent");
    Xsim::selectEntitlementSpan(absentRec, 16, true, span, wrap, source);
    assert(span == nullptr && !wrap && std::string(source) == "absent");

    // entitlementBlobBytes tests.
    std::vector<unsigned char> out;

    // 1. Invalid (!valid) -> EINVAL (22), empty output.
    Xsim::selectEntitlementSpan(realRec, 7, true, span, wrap, source);
    assert(Xsim::entitlementBlobBytes(false, 0xfade7171U, span, wrap, c.entitlementPack, 4096, out) == 22);
    assert(out.empty());

    // 2. usersize < 8 -> ERANGE (34), empty output (must not copy out 8 bytes).
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, 0, out) == 34);
    assert(out.empty());
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, 7, out) == 34);
    assert(out.empty());

    // 3. Absent span with usersize == 8 -> 0, 8 zero bytes.
    Xsim::selectEntitlementSpan(absentRec, 7, true, span, wrap, source);
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, 8, out) == 0);
    assert(out == std::vector<unsigned char>(8, 0));

    // 4. Non-empty slot5 with usersize == 8 -> ERANGE (34), 8-byte header with BE totalLen.
    Xsim::selectEntitlementSpan(realRec, 7, true, span, wrap, source);
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, 8, out) == 34);
    assert(out.size() == 8 && be32(out.data()) == 0 && be32(out.data() + 4) == realRec.slot5.length);

    // 5. Exact size for non-empty slot5 (wrapHeader = false).
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, realRec.slot5.length, out) == 0);
    assert(out.size() == realRec.slot5.length);
    assert(be32(out.data()) == 0xfade7171U && be32(out.data() + 4) == realRec.slot5.length);
    assert(std::memcmp(out.data(), c.entitlementPack.data() + realRec.slot5.offset, realRec.slot5.length) == 0);

    // 6. Wrapped sec_xml: usersize == 8 -> ERANGE (34) with 8 + secXml.length.
    Xsim::selectEntitlementSpan(stubRec, 7, true, span, wrap, source);
    uint32_t expectedXmlTotal = 8u + stubRec.secXml.length;
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, 8, out) == 34);
    assert(out.size() == 8 && be32(out.data()) == 0 && be32(out.data() + 4) == expectedXmlTotal);
    // Exact size - 1 still returns ERANGE with 8-byte header.
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, expectedXmlTotal - 1, out) == 34);
    assert(out.size() == 8 && be32(out.data() + 4) == expectedXmlTotal);
    // Exact size returns 0xfade7171 + BE(totalLen) + raw XML section.
    assert(Xsim::entitlementBlobBytes(true, 0xfade7171U, span, wrap, c.entitlementPack, expectedXmlTotal, out) == 0);
    assert(out.size() == expectedXmlTotal);
    assert(be32(out.data()) == 0xfade7171U && be32(out.data() + 4) == expectedXmlTotal);
    assert(std::memcmp(out.data() + 8, c.entitlementPack.data() + stubRec.secXml.offset, stubRec.secXml.length) == 0);

    // 7. Wrapped sec_der: op=16 with magic 0xfade7172.
    Xsim::selectEntitlementSpan(stubRec, 16, true, span, wrap, source);
    uint32_t expectedDerTotal = 8u + stubRec.secDer.length;
    assert(Xsim::entitlementBlobBytes(true, 0xfade7172U, span, wrap, c.entitlementPack, expectedDerTotal, out) == 0);
    assert(out.size() == expectedDerTotal);
    assert(be32(out.data()) == 0xfade7172U && be32(out.data() + 4) == expectedDerTotal);
    assert(out[8] == 0x70);
    assert(std::memcmp(out.data() + 8, c.entitlementPack.data() + stubRec.secDer.offset, stubRec.secDer.length) == 0);
    return 0;
}
''')
            exe = root / 'entitlement_ops'
            subprocess.run([
                'c++', '-std=c++17', '-Wall', '-Wextra', '-Werror', '-I', str(SOURCE),
                f'-DXSIM_CATALOG_PATH="{table}"',
                f'-DXSIM_CATALOG_SHA="{tsv_sha}"',
                f'-DXSIM_ENTITLEMENTS_PATH="{pack}"',
                f'-DXSIM_ENTITLEMENTS_SHA="{pack_sha}"',
                str(src), '-o', str(exe),
            ], check=True)
            subprocess.run([str(exe)], check=True)
