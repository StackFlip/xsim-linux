#!/usr/bin/env python3
"""Build M1 symbolic adapters; no live process or installation."""
from pathlib import Path
import sys,re,json,shutil,subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from tools import build_clean_clients as b
from xsim.macho import MachO
import argparse
parser=argparse.ArgumentParser(description="Build symbolic M1 adapters from pinned recipe sources")
parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--evidence',type=Path,required=True)
parser.add_argument('--stage',type=Path,required=True)
parser.add_argument('--build',type=Path,required=True)
args=parser.parse_args()
# Consume headers from the pinned checkout used by this source build.
source_checkout=Path(__import__('json').loads((args.build.parent/'receipt.json').read_text())['checkout'])
b.SDK_INCLUDE=source_checkout/'Developer/Platforms/MacOSX.platform/Developer/SDKs/MacOSX.sdk/usr/include'
b.HEADER_TREE=source_checkout
rpc_defs=source_checkout/'src/external/xnu/darling/src/libsystem_kernel/emulation/include/linux_premigration/resources/dserver-rpc-defs.h'
b.FORK=source_checkout/'src/external/darlingserver'
b.FORK_TAG='HEAD'
root=args.output.resolve().parent;out=args.output.resolve();ev=args.evidence.resolve()
if out.exists():raise SystemExit('output must be new')
out.mkdir();ev.mkdir(parents=True,exist_ok=True)
rec=b.Recorder(ev);ctx=b.prepare_inputs(out,rec);defines=b.image_defines(ctx['system']);old=defines[0];anchor=old.symbols['___linux_syscall'];platform=MachO.open(ctx['system']/'usr/lib/system/libsystem_platform.dylib')
mapping={};special={'XSIM_PROC_INFO_CONTINUATION':'xsim_proc_info_continuation'}
for group in list(defines[1].values())+[defines[2],defines[3]]:
 for d in group:
  m=re.match(r'-D(\w+)=(\d+|-[0-9]+)',d)
  if not m:continue
  key,value=m[1],int(m[2]);addr=anchor+value
  if 'CONTINUATION' in key:continue
  if key.startswith('XSIM_PLATFORM_'):
   if 'PFZ' in key:name='xsim_raw_pfz_setup'
   elif 'UNLOCK' in key:name='xsim_platform_unfair_unlock'
   else:name='xsim_platform_unfair_lock'
  elif key=='XSIM_VOUCHER_POINTER_DELTA':name='xsim_raw__libkernel_voucher_functions'
  else:
   ns=[s[1:] for s,a in old.symbols.items() if a==addr and not s.startswith('ltmp')];assert ns,(key,value)
   name='xsim_raw_'+ns[0]
  mapping[key]=name
mapping.update(special)
mapping['XSIM_PROC_INFO_POINTER_DELTA']='sys_proc_info'
real=rec.run
changes=[]
def convert(path):
 p=Path(path)
 if not p.is_relative_to(root):return
 if not p.is_file() or p.suffix not in ('.c','.S','.h','.i'):return
 s=p.read_text();before=s
 s=s.replace('(char*)__linux_syscall + XSIM_LIBKERNEL_FUNCTIONS_DELTA','(char*)&_libkernel_functions')
 if p.suffix=='.S' and 'CONTINUATION_DELTA' in s:
  names=re.findall(r'^(_xsim_original_\w+):',s,re.M)
  s='.text\n'+''.join('.globl '+n+'\n'+n+':\n jmp *'+n+'@GOTPCREL(%rip)\n' for n in [])
  # These original names now resolve directly from kernel, so no forward objects.
  s='.text\n'
 elif p.name=='helpers.S' and ('watchports' in str(p) or '/kernel/rpc/' in str(p)):
  s='.text\n'
 elif p.suffix=='.S' and 'addq $' in s:
  def fix(m):
   delta=int(m[1]);names=[n for n,a in old.symbols.items() if a==anchor+delta and not n.startswith('ltmp')];assert names,delta
   name=names[0][1:];target='xsim_original_'+name if name in ('sys_fork','sys_getuid','sys_getgid','sys_setuid','sys_setgid') else 'xsim_raw_'+name
   return 'movq _'+target+'@GOTPCREL(%rip), %r11\n'
  s=re.sub(r'movq ___linux_syscall@GOTPCREL\(%rip\), %r11\n addq \$(-?\d+), %r11\n',fix,s)
 else:
  # Narrow source expressions only, preserving each function pointer cast.
  for key,target in mapping.items():
   pat=r'\(\((?:u?intptr_t)\)(?:\(void \*\))?\s*&?__linux_syscall\s*\+\s*(?:\(intptr_t\))?'+key+r'\)'
   s=re.sub(pat,'((uintptr_t)&'+target+')',s)
   s=re.sub(r'\((?:u?intptr_t)\)__linux_syscall\+'+key,'(uintptr_t)&'+target,s)
  if p.name.startswith('posix_spawn') and '&_libkernel_functions' in s: s=s.replace('&_libkernel_functions','&xsim_raw__libkernel_functions'); s='extern void *xsim_raw__libkernel_functions;\n'+s
  if p.name=='platform_compat.c':
   for key,target in mapping.items():
    s=s.replace('((uintptr_t)&__libplatform_init + '+key+')','((uintptr_t)&'+target+')')
  if p.name=='afunix.c':
   s=''.join('extern void '+target+'(void);\n#define '+key+' '+target+'\n' for key,target in mapping.items() if key.startswith('XSIM_AF_'))+s
   s=s.replace('#define HELPER(name,type) ((type)((uintptr_t)&__linux_syscall + XSIM_AF_##name))','#define HELPER(name,type) ((type)XSIM_AF_##name)')
  if p.name=='voucher.c':s=s.replace('(uintptr_t)&mach_msg+XSIM_VOUCHER_POINTER_DELTA','(uintptr_t)&xsim_raw__libkernel_voucher_functions')
  if p.name=='kernel_init.c' and '__attribute__((naked)) static void original_init' in s:
   a=s.index('__attribute__((naked)) static void original_init');z=s.index('\nvoid xsim_libkernel_init',a)
   s=s[:a]+'extern void xsim_original___libkernel_init(const struct xsim_kernel_functions *, const char *const *, const char *const *, const void *);\n#define original_init xsim_original___libkernel_init\n'+s[z:]
  used=[n for n in set(mapping.values()) if re.search(r'\b'+re.escape(n)+r'\b',s) and not re.search(r'\b'+re.escape(n)+r'\b',before)]
  if used:s='\n'.join('extern void '+n+'(void);' for n in used)+'\n'+s
  # Guards now test explicit symbol build marker rather than offset presence.
  for key in mapping:
   if not key.startswith('XSIM_AF_'):s=s.replace(key,'XSIM_SOURCE_BINDINGS')
 if s!=before:
  p.write_text(s);changes.append(str(p))
def run(command,label=None,check=True,**kw):
 command=list(map(str,command))
 command=[str(rpc_defs) if v==str(b.SDK_INCLUDE/'darling/emulation/linux_premigration/resources/dserver-rpc-defs.h') else v for v in command]
 if command[0]=='ld64.lld':
  command.insert(1,'-L'+str(out))
  command.insert(1,'-L'+str(args.build/'xsim-link-stubs'))
  # Match the control's weak load plus re-export of the base adapter.
  if label == 'mk-timer-link':
   command.insert(1,str(args.stage/'usr/libexec/darling/usr/lib/system/libdyld.dylib'))
  if label and label.startswith('kernel-link-'):
   i=command.index('-reexport_library');command[i:i]=['-weak_library',command[i+1]]
  # Give base its final install name at link time.
  if label=='base-link':command[command.index('-install_name')+1]='/usr/lib/system/libxsim_kernel_base.dylib'
 if command[0]=='llvm-install-name-tool-19' and label=='base-id':
  return subprocess.CompletedProcess(command,0,b'',b'')
 if command[0].startswith('clang') and ('-c' in command or '-E' in command):
  for v in command:
   if v.endswith(('.c','.S','.i')):convert(v)
  command=[v for v in command if not (v.startswith('-DXSIM_') and ('DELTA=' in v or 'CONTINUATION=' in v or v.startswith('-DXSIM_AF_')))]
  command.insert(1,'-DXSIM_SOURCE_BINDINGS=1')
 return real(command,label,check,**kw)
rec.run=run
# Build recipes still inspect the stock symbols, then links use the new stage.
ctx['system']=args.stage/'usr/libexec/darling'
b.BASE_OBJECTS=[n for n in b.BASE_OBJECTS if n not in ('eventlink','work_interval')]
# Every generated RPC client must use this build's server protocol.
original_watchports=b.build_watchports
def current_watchports(recorder,destination,image,server_source):
 return original_watchports(recorder,destination,image,ctx['fork'])
b.build_watchports=current_watchports
b.build_base(out,ctx,rec,defines)
b.build_kernel(out,ctx,rec,defines)
b.build_small(out,ctx,rec,defines)
b.build_sim_kernel(out,ctx,rec)
(ev/'changes.json').write_text(json.dumps(changes,indent=2)+'\n')
