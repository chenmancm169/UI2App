#!/usr/bin/env python3
"""Stage local UI2App screenshots. Remote download requires explicit --repo."""
import argparse
import filecmp
import json
import shutil
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--source', type=Path, help='Local dataset repository root')
    group.add_argument('--repo', help='Explicit HF dataset ID, e.g. UI2App/UI2App')
    parser.add_argument('--app', help='One exact app ID')
    parser.add_argument('--dest', type=Path, default=Path(__file__).resolve().parent/'apps')
    args = parser.parse_args()
    if args.repo:
        from huggingface_hub import snapshot_download
        source = Path(snapshot_download(repo_id=args.repo, repo_type='dataset',
                      allow_patterns=['screenshots/*', 'annotations/rii.jsonl']))
    else:
        source = args.source or Path(__file__).resolve().parents[2]/'dataset'
    root = source/'screenshots'
    apps = sorted(p for p in root.iterdir() if p.is_dir() and (p/'manifest.json').is_file())
    if args.app:
        apps = [p for p in apps if p.name == args.app]
    if not apps:
        parser.error('No matching apps with manifests in '+str(root))
    plan = []
    for app in apps:
        manifest = json.loads((app/'manifest.json').read_text())
        names = ['manifest.json']+[s['filename'] for s in manifest['screenshots']]
        names += [s['filename'] for s in manifest.get('nav_hints', [])]
        for name in dict.fromkeys(names):
            if Path(name).name != name:
                parser.error('Expected a plain filename: '+name)
            src, dst = app/name, args.dest/app.name/name
            if not src.is_file():
                parser.error('Missing source file: '+str(src))
            if dst.exists() and not filecmp.cmp(src, dst, shallow=False):
                parser.error('Refusing to overwrite different file: '+str(dst))
            plan.append((src, dst))
    reference = source/'annotations/rii.jsonl'
    if not reference.is_file():
        parser.error('Missing reference labels: '+str(reference))
    reference_dst = args.dest.parent/'annotations/rii.jsonl'
    if reference_dst.exists() and not filecmp.cmp(reference, reference_dst, shallow=False):
        parser.error('Refusing to overwrite different reference labels: '+str(reference_dst))
    plan.append((reference, reference_dst))
    for src, dst in plan:
        dst.parent.mkdir(parents=True, exist_ok=True)
        if not dst.exists():
            shutil.copy2(src, dst)
    print(f'Staged {len(apps)} apps, {len(plan)} files at {args.dest}')


if __name__ == '__main__':
    main()
