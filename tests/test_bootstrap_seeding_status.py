"""Exercise the read-only selector request with a synthetic Objective-C runtime."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import query_bootstrap_seeding_status as query


FIXTURE = r'''
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#define main probe_main
#define dlopen fixture_open
#define dlsym fixture_symbol
#define dlerror fixture_error
#include "bootstrap_seeding_status.c"
#undef main
static int status_calls;
static void *klass(const char *name) {
    if (strcmp(name,"LSApplicationWorkspace")) abort();
    return (void *)1;
}
static void *selector(const char *name) { return (void *)name; }
static void *message(void *object, void *sel) {
    if (!strcmp(sel,"defaultWorkspace")) {
        if (object!=(void *)1) abort();
        return getenv("NO_WORKSPACE") ? NULL : (void *)2;
    }
    if (object!=(void *)2 || strcmp(sel,"_LSPrivateDatabaseNeedsRebuild")) abort();
    status_calls++;
    return (void *)(uintptr_t)(getenv("INCOMPLETE")!=NULL);
}
void *fixture_open(const char *path,int flags) {
    if (strcmp(path,"/original/CoreServices") || flags!=2) abort();
    return getenv("LOAD_FAIL") ? NULL : (void *)3;
}
char *fixture_error(void) { return "synthetic-load-failure"; }
void *fixture_symbol(void *handle,const char *name) {
    if (handle!=(void *)-2) abort();
    if (!strcmp(name,"objc_getClass")) return klass;
    if (!strcmp(name,"sel_registerName")) return selector;
    if (!strcmp(name,"objc_msgSend")) return message;
    abort();
}
int main(void) {
    char *args[]={"probe","/original/CoreServices"};
    int result=probe_main(2,args);
    if (result==0 && status_calls!=1) abort();
    return result;
}
'''


class SeedingStatusTests(unittest.TestCase):
    def test_true_false_and_startup_refusals_use_only_the_status_selector(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'fixture.c').write_text(FIXTURE)
            source=Path(__file__).resolve().parents[1]/'tools'
            subprocess.run(['cc','-O0','-Wall','-Wextra','-Werror','-I',str(source),
                str(root/'fixture.c'),'-o',str(root/'fixture')],check=True,capture_output=True)
            for extra,code,text in [({},0,'needs_rebuild=0'),({'INCOMPLETE':'1'},0,'needs_rebuild=1'),
                    ({'NO_WORKSPACE':'1'},6,''),({'LOAD_FAIL':'1'},3,'synthetic-load-failure')]:
                result=subprocess.run([str(root/'fixture')],capture_output=True,text=True,
                                      env=dict(os.environ,**extra),timeout=5)
                self.assertEqual(result.returncode,code,result.stderr)
                self.assertIn(text,result.stdout)

    def test_query_command_uses_only_owned_prefix_and_inherited_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/'configuration').mkdir()
            (root/'configuration/environment.json').write_text(json.dumps({'HOME':'/device/data'}))
            with patch.object(query.owner,'PREPARED',root):
                command=query.command(dict(darwin_runtime_root='/original'),Path('/owned/client'))
            self.assertEqual(command[:2],['env','DPREFIX='+str(query.owner.PREFIX)])
            self.assertIn('HOME=/device/data',command)
            self.assertEqual(command[-2:],['/Volumes/SystemRoot/owned/client',
                '/original/System/Library/Frameworks/CoreServices.framework/CoreServices'])


if __name__=='__main__': unittest.main()
