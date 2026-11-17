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
