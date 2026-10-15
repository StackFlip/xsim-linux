#!/usr/bin/env python3
"""Compile and test dormant production launch provenance, without process control."""
import argparse, hashlib, json, pathlib, re, shlex, subprocess, time
ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / '.cache/large/native-task-special-v27-sources/darlingserver'
BUILD = ROOT / '.cache/large/native-task-special-v27-server-build'
PATCH = ROOT / 'native/patches/darlingserver-fresh-launch-v29.patch'
PINS = {
 'src/darlingserver.cpp': '3428a41b2edb239373131bc71a2f57b49fab84f22f3a2735623afc7a0d33704b',
 'src/server.cpp': 'da6aa94ee42579c81ec3978fd0a19e275317afe1a4cc3d494d9b8e1555e6cb21',
 'internal-include/darlingserver/server.hpp': '772acee34e8449ce640698f6113b3f43d4029fed474d6d4a3791df311112ff71',
}
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True);args=ap.parse_args()
    out=pathlib.Path(args.output).resolve()
    if not out.is_relative_to((ROOT/'.cache/large').resolve()):raise SystemExit('output must be under .cache/large')
    out.mkdir(exist_ok=False);source=out/'source';source.mkdir();records=[]
    def run(cmd):
        start=time.monotonic();r=subprocess.run(cmd,capture_output=True,text=True)
        records.append(dict(command=list(map(str,cmd)),exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr,elapsed_seconds=time.monotonic()-start))
        (out/'commands.json').write_text(json.dumps(records,indent=2)+'\n')
        if r.returncode:raise RuntimeError(r.stderr or r.stdout)
    for name,expected in PINS.items():
        data=(BASE/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected:raise RuntimeError('source hash mismatch: '+name)
        target=source/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(data)
    run(['patch','--batch','--fuzz=0','-p1','-d',str(source),'-i',str(PATCH)])
    ninja=(BUILD/'build.ninja').read_text()
    def flags(marker):
        block=next(b for b in ninja.split('\n\n') if b.startswith('build ') and marker in b.splitlines()[0]);result=[]
        for tag in ['DEFINES','FLAGS','INCLUDES']:
            result += shlex.split(re.search(r'^  '+tag+r' = (.*)$',block,re.M).group(1))
        mapping={'/build':str(BUILD),'/sources':str(BASE.parent),'/workspace':str(ROOT)}
        for i,v in enumerate(result):
            for old,new in mapping.items():v=v.replace(old,new)
            result[i]=v
        return ['-I'+str(source/'internal-include'),*result]
    common=flags('src/darlingserver.cpp.o:')
    run(['clang++-18',*common,'-Wall','-Wextra','-Werror','-Wno-unused-function','-fsanitize=undefined','-fno-sanitize-recover=all',str(source/'src/fresh-launch.cpp'),str(ROOT/'native/fresh_launch_probe.cpp'),'-o',str(out/'probe')])
    run([str(out/'probe')])
    for name in ['darlingserver','server','fresh-launch']:
        run(['clang++-18',*flags('src/'+('darlingserver' if name=='fresh-launch' else name)+'.cpp.o:'),'-MMD','-MF',str(out/(name+'.d')),'-c',str(source/('src/'+name+'.cpp')),'-o',str(out/(name+'.o'))])
    deps={}
    for p in out.glob('*.d'):
        for name in shlex.split(p.read_text().replace('\\\n',' '))[1:]:deps[name]=hashlib.sha256(pathlib.Path(name).read_bytes()).hexdigest()
    (out/'dependencies.json').write_text(json.dumps(deps,indent=2)+'\n')
    (out/'verification.json').write_text(json.dumps(dict(passed=True,source_only=True,runtime_apple_files_modified=False,provider_linked=False,root_activated=False,source_pins=PINS,patch_sha256=hashlib.sha256(PATCH.read_bytes()).hexdigest()),indent=2)+'\n')
    print(out/'verification.json')
if __name__=='__main__':main()
