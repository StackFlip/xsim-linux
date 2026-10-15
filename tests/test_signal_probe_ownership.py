"""Compile the actual probe ownership/mask functions against local mock syscalls."""
from pathlib import Path
import subprocess
import tempfile
import unittest


class SignalProbeOwnershipTests(unittest.TestCase):
    def test_terminal_waits_echild_and_masks(self):
        source=Path('native/signal_lifecycle_probe.c').read_text()
        functions=source[source.index('static void retire('):source.index('static int returned_case(')]
        fixture=r'''
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#define TERM 15
#define TSTP 18
#define CONT 19
#define BIT(s) (UINT32_C(1)<<((s)-1))
static int owned[2], result, status_value, error_value, sent, stuck_mask;
static uint32_t mask_value;
static int *__error(void){return &error_value;}
static int waitpid(int pid,int *status,int options){(void)pid;(void)options;*status=status_value;return result;}
static int usleep(unsigned n){(void)n;return 0;}
static int kill(int pid,int signal){assert(pid>0);(void)signal;sent++;return 0;}
static int sigprocmask(int how,const uint32_t *mask,uint32_t *out){
 if(out)*out=mask_value;if(how==2&&mask&&!stuck_mask)mask_value&=~*mask;return 0;
}
'''+functions+r'''
int main(void){
 for(int option=2;option<=16;option+=14){
  owned[0]=-1;owned[1]=99;result=99;status_value=256;sent=0;int status;
  assert(wait_event(99,option,&status)==0&&owned[1]==-1);
  assert(cleanup()==0&&sent==0);
 }
 owned[0]=-1;owned[1]=99;result=-1;error_value=10;int status;
 assert(wait_event(99,16,&status)==-1&&owned[1]==-1);assert(cleanup()==0&&sent==0);
 owned[1]=99;result=99;status_value=(17<<8)|127;
 assert(wait_event(99,2,&status)==0&&owned[1]==99);
 status_value=(19<<8)|127;assert(wait_event(99,16,&status)==0&&owned[1]==99);
 status_value=0;assert(reap(1,0)==0&&owned[1]==-1);
 mask_value=BIT(TERM)|BIT(TSTP)|BIT(CONT)|BIT(30);uint32_t actual;
 assert(sentinel_mask(&actual)==0&&actual==BIT(30));
 stuck_mask=1;mask_value=BIT(TERM);assert(sentinel_mask(&actual)!=0);
 return 0;
}
'''
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp);(path/'fixture.c').write_text(fixture)
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-Wno-misleading-indentation',str(path/'fixture.c'),'-o',str(path/'fixture')],check=True,capture_output=True)
            subprocess.run([str(path/'fixture')],check=True,capture_output=True,timeout=5)
