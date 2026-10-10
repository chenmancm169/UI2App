#!/usr/bin/env python3
"""Download reference application sources using the dataset attribution manifest."""
import argparse
import csv
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urlparse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--dataset', type=Path, default=Path(__file__).resolve().parents[2]/'dataset')
    parser.add_argument('--dest', type=Path, default=Path(__file__).resolve().parent/'sources')
    parser.add_argument('--app', help='One exact application ID; default: all applications')
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    with (args.dataset/'reference_apps_manifest.csv').open() as f:
        rows = list(csv.DictReader(f))
    if args.app:
        rows = [r for r in rows if r['app_id'] == args.app]
    if not rows:
        parser.error('No matching applications')
    for row in rows:
        app, url = row['app_id'], row['github_url']
        parsed = urlparse(url)
        if Path(app).name != app or app in ('.', '..') or parsed.scheme != 'https' or parsed.netloc != 'github.com':
            parser.error('Invalid application ID or GitHub source URL')
        subdir = Path(row.get('subdir') or '.')
        if subdir.is_absolute() or '..' in subdir.parts:
            parser.error('Invalid source subdirectory')
        target = args.dest/app
        if target.exists():
            print('Exists:', app)
            continue
        print(app, url)
        if args.dry_run:
            continue
        args.dest.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.source-', dir=args.dest) as work:
            repo = Path(work)/'repo'
            subprocess.run(['git', 'clone', '--filter=blob:none', url, str(repo)], check=True)
            source = repo/subdir
            if not source.is_dir():
                raise RuntimeError(f'{app}: expected subdirectory {subdir} is missing')
            shutil.move(str(source), target)
            (target/'.ui2app-source.json').write_text(json.dumps(row, indent=2)+'\n')


if __name__ == '__main__':
    main()
