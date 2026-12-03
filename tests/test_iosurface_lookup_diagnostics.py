"""Execute the production lookup core with each OS boundary forced to fail."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LookupDiagnostics(unittest.TestCase):
    def test_stages_slow_worker_death_and_recovery(self):
        source = (ROOT / 'native/display/iosurface_cpu.m').read_text()
        structs = source[source.index('struct SurfaceStorage {'):source.index('static void *serve_surface')]
        valid = source[source.index('static int storage_valid('):source.index('/* LOOKUP_DIAGNOSTICS_BEGIN')]
        core = source[source.index('static uint64_t lookup_now'):source.index('/* LOOKUP_DIAGNOSTICS_END')]
        harness = r'''
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <pthread.h>
#include <time.h>
#include <errno.h>
extern int usleep(unsigned);
#define XSIM_SURFACE_MAGIC 0x53535358u
#define XSIM_SURFACE_PAGE 4096u
#define XSIM_FRAME_MAX_DIMENSION 16384
#define XSIM_FRAME_MAX_BYTES (256*1024*1024)
#define XSIM_FRAME_BGRA 0x42475241
#define XSIM_FRAME_RGBA 0x52474241
static int failure, map_calls, closes, unmaps, err=5;
static int mode, sends, receives, cleanups, type_checks, ready;
static pthread_mutex_t mutex = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t condition = PTHREAD_COND_INITIALIZER;
static void *slow_worker(void *unused) {
 usleep(3200000);
 pthread_mutex_lock(&mutex);ready=1;pthread_cond_signal(&condition);pthread_mutex_unlock(&mutex);
 return 0;
}
static uint32_t mach_task_self_=1;
static uint64_t mach_absolute_time(void) { static uint64_t t; return ++t; }
static int mach_timebase_info(void *p) { uint32_t *v=p; v[0]=v[1]=1; return 0; }
static int *__error(void) { return &err; }
static uint32_t mach_reply_port(void) { return 42; }
static int mach_port_mod_refs(uint32_t t,uint32_t p,int r,int d) { if(p==42) { assert(r==1 && d==-1);cleanups++; } return p==7 && failure==8 ? 5 : 0; }
static int mach_port_type(uint32_t t,uint32_t p,uint32_t *v) { type_checks++;*v=mode==2 ? 0x100000 : 0x10000;return mode==3 ? 15 : 0; }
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
 assert(ms==1000);assert(port==42);
 if(o & 1) { assert(s==sizeof(struct LookupRequest));sends++; }
 else { assert(s==0);assert(o==(2|0x100)); }
 receives++;
 if(mode==4) return 0x10000003; /* dead before send */
 if(mode==5) return 0x10000003; /* invalid destination */
 if(mode==2 || mode==3) return 0x10004003;
 if(mode==1) {
  struct timespec limit;clock_gettime(CLOCK_REALTIME,&limit);limit.tv_sec++;
  pthread_mutex_lock(&mutex);
  while(!ready) { if(pthread_cond_timedwait(&condition,&mutex,&limit)) break; }
  int done=ready;pthread_mutex_unlock(&mutex);
  if(!done) return 0x10004003;
 }
 if (failure==1) return 0x10000003;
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
 failure=0;mode=1;map_calls=sends=receives=cleanups=type_checks=0;
 pthread_t worker;assert(!pthread_create(&worker,0,slow_worker,0));
 struct timespec begin,end;clock_gettime(CLOCK_MONOTONIC,&begin);
 uint64_t size;char name[100];assert(lookup_storage(7,&size,name));
 clock_gettime(CLOCK_MONOTONIC,&end);assert(!pthread_join(worker,0));
 double elapsed=end.tv_sec-begin.tv_sec+(end.tv_nsec-begin.tv_nsec)/1e9;
 assert(elapsed>=3.0);assert(sends==1 && receives>=4 && cleanups==1 && type_checks>=3);
 printf("slow worker success elapsed=%.3f sends=%d receives=%d\n",elapsed,sends,receives);
 for(mode=2;mode<=5;mode++) {
  map_calls=sends=receives=cleanups=type_checks=0;
  assert(!lookup_storage(7,&size,name));
  assert(sends==1 && receives==1 && cleanups==1 && map_calls==0);
  assert(type_checks>=1); /* failure diagnostics also query the port */
  printf("dead/invalid case=%d rejected; reply right released\n",mode);
 }
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            c=Path(d)/'probe.c';c.write_text(harness);exe=Path(d)/'probe'
            subprocess.run(['cc','-std=c11','-D_GNU_SOURCE','-pthread',str(c),'-o',str(exe)],check=True,capture_output=True)
            result=subprocess.run([str(exe)],check=True,capture_output=True,text=True,timeout=15)
        for stage in ('rpc','reply','shm_open','header_mmap','header_validation','storage_mmap','storage_validation','send_reference'):
            self.assertIn('lookup failed: stage='+stage+' ',result.stderr)
            self.assertIn('lookup maximum: stage='+stage+' ',result.stderr)
        self.assertEqual(result.stderr.count('lookup failed:'),12)
        self.assertIn('slow worker success',result.stdout)
        self.assertIn('deadline_ms=none death_poll_ms=1000',result.stderr)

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

    def test_storage_valid_renderbox_packed_formats(self):
        source = (ROOT / 'native/display/iosurface_cpu.m').read_text()
        structs = source[source.index('struct SurfaceStorage {'):source.index('static void *serve_surface')]
        valid = source[source.index('static int storage_valid('):source.index('/* LOOKUP_DIAGNOSTICS_BEGIN')]
        harness = r'''
#include <stdint.h>
#include <assert.h>
#define XSIM_SURFACE_MAGIC 0x53535358u
#define XSIM_SURFACE_PAGE 4096u
#define XSIM_FRAME_MAX_DIMENSION 16384u
#define XSIM_FRAME_MAX_BYTES (128u * 1024u * 1024u)
''' + structs + valid + r'''
int main(void) {
    assert(xsim_surface_format_bpe(0x52476841u) == 8u);  /* 'RGhA' */
    assert(xsim_surface_format_bpe(0x5231306bu) == 4u);  /* 'R10k' */
    assert(xsim_surface_format_bpe(0x4c303038u) == 1u);  /* 'L008' */
    assert(xsim_surface_format_bpe(0x52476641u) == 16u); /* 'RGfA' */
    assert(xsim_surface_format_bpe(0xdeadbeefu) == 0u);

    struct SurfaceStorage rgha = {
        XSIM_SURFACE_MAGIC, 1, 192, 192, 192 * 8, 0x52476841u,
        4096u + 294912u, 1, 0, 0, 294912u
    };
    assert(storage_valid(&rgha) == 1);

    struct SurfaceStorage rgha_short = rgha;
    rgha_short.stride = 192 * 4;
    assert(storage_valid(&rgha_short) == 0);

    struct SurfaceStorage r10k = {
        XSIM_SURFACE_MAGIC, 1, 194, 194, 832, 0x5231306bu,
        4096u + 163840u, 2, 0, 0, 161408u
    };
    assert(storage_valid(&r10k) == 1);

    struct SurfaceStorage l008 = {
        XSIM_SURFACE_MAGIC, 1, 64, 64, 64, 0x4c303038u,
        8192u, 3, 0, 0, 4096u
    };
    assert(storage_valid(&l008) == 1);

    struct SurfaceStorage bad_fmt = l008;
    bad_fmt.format = 0x58585858u;
    assert(storage_valid(&bad_fmt) == 0);
    return 0;
}
'''
        with tempfile.TemporaryDirectory() as d:
            c = Path(d) / 'fmt_probe.c'
            exe = Path(d) / 'fmt_probe'
            c.write_text(harness)
            subprocess.run(['cc', '-std=c11', str(c), '-o', str(exe)], check=True, capture_output=True)
            subprocess.run([str(exe)], check=True, capture_output=True)
