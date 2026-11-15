#!/usr/bin/env python3
"""Freeze an already prepared, measured source-provider draft without editing binaries."""
import argparse
import hashlib
import json
from pathlib import Path

def freeze(draft, target, comparison):
    draft, target, comparison = Path(draft), Path(target), Path(comparison)
    result = json.loads(comparison.read_text())
    for key in ('differences', 'probe_output_differences', 'probe_exit_differences'):
        if key not in result or result[key]:
            raise ValueError(f'unresolved {key}')
    if not result.get('probe_server_differences') or any(result['probe_server_differences'].values()):
        raise ValueError('missing or unresolved probe comparisons')
    if target.exists():
        raise FileExistsError(target)
    files = {str(p.relative_to(draft)): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in draft.rglob('*') if p.is_file() and p.name != 'snapshot.json'}
    if 'libsystem_c.dylib' not in files:
        raise ValueError('paired libc required')
    manifest = dict(runtime_apple_files_modified=False, files=files,
                    comparison_sha256=hashlib.sha256(comparison.read_bytes()).hexdigest(),
                    attribution='Co-Authored-By: OpenAI gpt-6.1-sol <noreply@openai.com>')
    (draft/'snapshot.json').write_text(json.dumps(manifest,indent=2)+'\n')
    for p in draft.rglob('*'):
        if p.is_file(): p.chmod(0o444)
    draft.rename(target)
    return hashlib.sha256((target/'snapshot.json').read_bytes()).hexdigest()

if __name__ == '__main__':
    p=argparse.ArgumentParser();p.add_argument('draft');p.add_argument('target');p.add_argument('comparison')
    a=p.parse_args();print(freeze(a.draft,a.target,a.comparison))
