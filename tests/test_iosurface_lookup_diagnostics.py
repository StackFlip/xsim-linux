"""Execute the production lookup core with each OS boundary forced to fail."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LookupDiagnostics(unittest.TestCase):
    def test_each_stage_and_recovery(self):
        source = (ROOT / 'native/display/iosurface_cpu.m').read_text()
        structs = source[source.index('struct SurfaceStorage {'):source.index('static void *serve_surface')]
        valid = source[source.index('static int storage_valid('):source.index('/* LOOKUP_DIAGNOSTICS_BEGIN')]
        core = source[source.index('static uint64_t lookup_now'):source.index('/* LOOKUP_DIAGNOSTICS_END')]
        harness = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#define XSIM_SURFACE_MAGIC 0x53535358u
#define XSIM_SURFACE_PAGE 4096u
#define XSIM_FRAME_MAX_DIMENSION 16384
#define XSIM_FRAME_MAX_BYTES (256*1024*1024)
#define XSIM_FRAME_BGRA 0x42475241
#define XSIM_FRAME_RGBA 0x52474241
static int failure, map_calls, closes, unmaps, err=5;
static uint32_t mach_task_self_=1;
static uint64_t mach_absolute_time(void) { static uint64_t t; return ++t; }
static int mach_timebase_info(void *p) { uint32_t *v=p; v[0]=v[1]=1; return 0; }
static int *__error(void) { return &err; }
static uint32_t mach_reply_port(void) { return 42; }
static int mach_port_mod_refs(uint32_t t,uint32_t p,int r,int d) { return p==7 && failure==8 ? 5 : 0; }
static int mach_port_type(uint32_t t,uint32_t p,uint32_t *v) { *v=0x10000;return 0; }
static int mach_port_get_refs(uint32_t t,uint32_t p,int r,uint32_t *v) { *v=1;return 0; }
static int shm_open(const char *n,int f,unsigned m) { return failure==3 ? -1 : 5; }
static int close(int fd) { closes++;return 0; }
static int munmap(void *p,unsigned long n) { unmaps++;return 0; }
'''+structs+r'''
static struct SurfaceStorage good={XSIM_SURFACE_MAGIC,1,16,16,64,XSIM_FRAME_BGRA,8192,1,0,0,1024}, maps[2];
static void *mmap(void *a,unsigned long n,int p,int f,int fd,int64_t o) {
 int i=map_calls++; if ((failure==4 && i==0)||(failure==6 && i==1)) return (void*)-1;
 maps[i]=good; if ((failure==5 && i==0)||(failure==7 && i==1)) maps[i].magic=0;
 return &maps[i];
}
static int mach_msg(void *p,uint32_t o,uint32_t s,uint32_t r,uint32_t port,uint32_t ms,uint32_t n) {
 assert(ms==1000); if (failure==1) return 0x10004003;
 struct LookupReply *reply=p; memset(reply,0,sizeof(*reply));
 reply->header.size=sizeof(*reply);reply->header.id=failure==2?0:0x58534965;
 reply->magic=XSIM_SURFACE_MAGIC;reply->length=4;memcpy(reply->name,"/foo",5);return 0;
}
'''+valid+core+r'''
int main(void) {
 for(int i=1;i<=8;i++) {
  failure=i;map_calls=0;closes=unmaps=0;uint64_t size=0;char name[100];
  assert(!lookup_storage(7,&size,name));
  if(i>=4) assert(closes==1);
  failure=0;map_calls=0;
  assert(lookup_storage(7,&size,name));assert(size==8192);assert(!strcmp(name,"/foo"));
 }
 for(int i=0;i<1000;i++) { uint64_t size;char name[100];map_calls=0;assert(lookup_storage(7,&size,name)); }
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            c=Path(d)/'probe.c';c.write_text(harness);exe=Path(d)/'probe'
            subprocess.run(['cc','-std=c11','-D_GNU_SOURCE',str(c),'-o',str(exe)],check=True,capture_output=True)
            result=subprocess.run([str(exe)],check=True,capture_output=True,text=True)
        for stage in ('rpc','reply','shm_open','header_mmap','header_validation','storage_mmap','storage_validation','send_reference'):
            self.assertIn('lookup failed: stage='+stage+' ',result.stderr)
            self.assertIn('lookup maximum: stage='+stage+' ',result.stderr)
        self.assertEqual(result.stderr.count('lookup failed:'),8)

    def test_listener_refuses_and_continues_with_and_without_reply(self):
        source=(ROOT/'native/display/sfb_listener.c').read_text()
        start=source.index('            if (!surface) {')
        end=source.index('            uint32_t width',start)
        branch=source[start:end]
        harness=r'''
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
static int destroyed, refused_count, api;
static uint64_t xsim_read_u64(void *p) { return 99; }
static void mach_msg_destroy(void *p) { destroyed++; }
static void refuse(void *a,void *b,int r,int e,const char *s) { assert(e==5);refused_count++;destroyed++; }
int main(void) {
 for(int reply=0;reply<2;reply++) {
 int accepted=0, refused=0, canvas=123, connection=456;
 for(int iteration=0;iteration<2;iteration++) {
 int surface=iteration, surfacePort=7;void *data=0,*bytes=0;
 do {
'''+branch+r'''
 accepted++;
 } while(0);
 if(refused) { refused=0;continue; }
 }
 assert(accepted==1);assert(canvas==123 && connection==456);
 }
 assert(refused_count==1 && destroyed==2);return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            c=Path(d)/'probe.c';c.write_text(harness);exe=Path(d)/'probe'
            subprocess.run(['cc',str(c),'-o',str(exe)],check=True,capture_output=True)
            subprocess.run([str(exe)],check=True,capture_output=True)
