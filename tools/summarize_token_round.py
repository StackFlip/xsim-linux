"""Offline reduction of token diagnostics and existing frame/lifecycle evidence."""
import collections
import json
import re
from pathlib import Path
from tools.summarize_signature_round import summarize

def rows(text):
 result=[]
 for line in text.splitlines():
  if 'XSIM_TOKEN call=' not in line:continue
  match=re.search(r'XSIM_TOKEN call=(\d+) pid=(\d+) birth=(\d+) generation=(\d+) class=(.*?) path=(.*?) flags=(\d+) target=(\d+):(\d+) predicted=(-?\d+) publish=([01])(?: authority=(-?\d+) handle=(\d+))?',line)
  if match:
   fields=['call','pid','birth','generation','class','path','flags','target_pid','target_version','predicted','publish','authority','handle']
   row=dict(zip(fields,match.groups()))
   # Round-one builds logged neither authority nor handle.
   for key in fields:
    if key not in ('class','path') and row[key] is not None:row[key]=int(row[key])
   stamp=re.match(r'\[(\d+\.\d+)\]',line)
   row['unix']=float(stamp.group(1)) if stamp else None
   result.append(row)
 return result

def reduce(root):
 root=Path(root);result=summarize(root)
 path=root/'prefix/private/var/log/dserver.log'
 text=path.read_text(errors='replace') if path.exists() else ''
 result['tokens']=rows(text)
 result['wire_lines']=[line for line in text.splitlines() if 'XSIM_TOKEN_WIRE ' in line]
 counts=collections.Counter((r['call'],r['pid'],r['class'],r['path'],r['flags'],r['predicted'],r['publish']) for r in result['tokens'])
 result['token_table']=[dict(call=k[0],pid=k[1],token_class=k[2],path=k[3],flags=k[4],predicted=k[5],publish=k[6],count=v) for k,v in sorted(counts.items())]
 return result
if __name__=='__main__':
 import sys
 print(json.dumps(reduce(sys.argv[1]),indent=2))
