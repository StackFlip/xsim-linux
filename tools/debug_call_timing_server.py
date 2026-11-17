"""Bounded direct-server startup backtrace; attaches to no Apple process."""
import sys
from pathlib import Path
from tools import run_image_cache_lifetime as common
from tools.build_call_timing_server import EVIDENCE

def arguments(prefix):
    return ['gdb','--batch','-ex','set pagination off','-ex','set follow-fork-mode parent','-ex','set detach-on-fork on','-ex','handle SIGPIPE nostop noprint pass','-ex','break Assert','-ex','run','-ex','x/s $rdi','-ex','p $rsi','-ex','x/s $rdx','-ex','thread apply all bt','-ex','kill','--args','/usr/bin/darlingserver',str(prefix),'0','0','1','0']
def main():
    common.EVIDENCE=EVIDENCE
    common.command('debug-floor',[sys.executable,'tools/disk_floor.py'])
    common.command('debug-assert',['docker','exec','--privileged','--user','root','-e','DSERVER_LOG_LEVEL=debug','xsim-rebase-r7b','timeout','45',*arguments(Path('/mnt/DATA/xsim-linux-cache/v1t/a2/prefix'))],check=False)
if __name__=='__main__':main()
