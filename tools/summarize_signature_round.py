"""Reduce retained signature-round logs; never attaches to live processes."""
import json
from pathlib import Path
import re


def shadow_rows(text):
    rows=[]
    pending={}
    for line in text.splitlines():
        thread=re.search(r'\[T:([^]]+)\]',line)
        thread=thread.group(1) if thread else ''
        fields=dict(re.findall(r'(\w+)=([^ ]+)',line))
        if 'XSIM_CATALOG_SHADOW ' in line or 'XSIM_CATALOG_REPLY ' in line:
            rows.append(fields)
            pending[thread]=fields
        elif 'XSIM_CSOPS_RAW ' in line and thread in pending:
            row=pending.pop(thread)
            if row.get('op')==fields.get('op') and row.get('caller')==fields.get('caller'):
                row['actual_result']=fields.get('result')
    return rows


def summarize(root):
    root=Path(root)
    launch=(root/'launchd-live.log').read_text(errors='replace') if (root/'launchd-live.log').exists() else ''
    server=''
    for path in (root/'prefix/private/var/log/dserver.log', root/'server.log'):
        if path.is_file():
            server+=path.read_text(errors='replace')
    rows=shadow_rows(server)
    deaths=[line for line in launch.splitlines() if 'iconservices' in line and 'exited due to' in line]
    result=json.loads((root/'fixedroot-result.json').read_text()) if (root/'fixedroot-result.json').exists() else None
    milestones=[]
    log=root/'ui-logs/com.apple.SpringBoard.stderr.log'
    if log.exists():
        milestones=[line for line in log.read_text(errors='replace').splitlines() if 'icon' in line.lower() and any(x in line.lower() for x in ('milestone','finished','load'))]
    times={}
    if (root/'launch.json').exists():
        launch=json.loads((root/'launch.json').read_text())['unix']
        if (root/'home-recognition.jsonl').exists():
            home=[json.loads(l) for l in (root/'home-recognition.jsonl').read_text().splitlines()]
            if home and (root/'tap.json').exists():
                times['home_recognized_elapsed']=home[-1]['unix']-launch
                times['home_frame_elapsed']=home[-1]['frame']['received_unix']-launch
        if (root/'tap.json').exists() and (root/'settings-ocr.jsonl').exists():
            tap=json.loads((root/'tap.json').read_text())['unix']
            for line in (root/'settings-ocr.jsonl').read_text().splitlines():
                row=json.loads(line)
                if {'settings','general','accessibility'}<=set(row['text'].casefold().split()):
                    times['tap_to_settings_recognized']=row['unix']-tap
                    times['tap_to_settings_frame']=row['frame']['received_unix']-tap
                    times['settings_frame']=row['frame']['file']
                    break
    return dict(root=str(root),result=result,times=times,icon_deaths=deaths,queries=rows,icon_milestones=milestones)



if __name__=='__main__':
    import sys
    print(json.dumps(summarize(sys.argv[1]),indent=2))
