#!/usr/bin/env python3
"""Run generation, EXEC, VFS and IIS across applications."""
import argparse
import concurrent.futures
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))
sys.path.insert(0, str(ROOT))
from runtime import IIS_MODEL, IIS_EFFORT, BASE_PORT, BATCH_TIMEOUT, run_command, cleanup_processes, preflight, managed_processes
from support.projects import discover_projects, RUNS_DIR


def run_one(project, args, port, stamp):
    run_dir = RUNS_DIR/project/args.model.replace('/', '_')/f'run_{stamp}'
    run_dir.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, str(SCRIPT_DIR/'pipeline.py'), '--project', project,
               '--model', args.model, '--port', str(port), '--run-dir', str(run_dir),
               '--iis-model', args.iis_model, '--iis-effort', args.iis_effort,
               '--codex', args.codex]
    if args.reference:
        command += ['--reference', str(args.reference.resolve())]
    if args.generation_max_tokens is not None:
        command += ['--generation-max-tokens', str(args.generation_max_tokens)]
    if args.skip_iis:
        command += ['--skip-iis']
    row = {'project': project, 'result_path': str(run_dir/'result.json'), 'success': False}
    try:
        with (run_dir/'pipeline.log').open('w') as log:
            proc = run_command(command, stdout=log, stderr=subprocess.STDOUT,
                                  cwd=ROOT, timeout=args.timeout)
        if proc.returncode:
            raise RuntimeError(f'Pipeline exited {proc.returncode}; see pipeline.log')
        result = json.loads((run_dir/'result.json').read_text())
        if result['project'] != project or result['model'] != args.model:
            raise ValueError('Unexpected project/model in result')
        for name in ('exec_at1', 'exec_at3'):
            if type(result.get(name)) is not bool:
                raise ValueError(f'Missing {name}')
        if result.get('vfs_at3') is None:
            raise ValueError('Visual evaluation incomplete')
        if not args.skip_iis and result.get('iis_status') not in ('complete', 'exec_failed'):
            raise ValueError('IIS evaluation incomplete')
        row.update(success=True, exec_at1=result['exec_at1'], exec_at3=result['exec_at3'],
                   vfs=result['vfs_at3'], iis=result.get('iis'))
    except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired) as exc:
        row['error'] = str(exc)
    return row


def summarize(rows, require_iis=True):
    complete = bool(rows) and all(r['success'] for r in rows)
    summary = {'complete': complete, 'num_apps': len(rows),
               'completed_apps': sum(r['success'] for r in rows), 'results': rows}
    # Infrastructure/judge errors are not execution failures and must not be silently zeroed.
    if complete:
        summary['means'] = {
            'exec_at1': 100*sum(r['exec_at1'] for r in rows)/len(rows),
            'exec_at3': 100*sum(r['exec_at3'] for r in rows)/len(rows),
            'vfs': sum(r['vfs'] for r in rows)/len(rows),
        }
        if require_iis:
            summary['means']['iis'] = sum(r['iis'] for r in rows)/len(rows)
    return summary


@managed_processes
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True)
    parser.add_argument('--concurrency', type=int, default=5)
    parser.add_argument('--projects', nargs='*', help='Application ID prefixes; default: all imported apps')
    parser.add_argument('--base-port', type=int, default=BASE_PORT)
    parser.add_argument('--reference', type=Path)
    parser.add_argument('--iis-model', default=IIS_MODEL)
    parser.add_argument('--iis-effort', default=IIS_EFFORT)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--skip-iis', action='store_true')
    parser.add_argument('--generation-max-tokens', type=int)
    parser.add_argument('--timeout', type=int, default=BATCH_TIMEOUT)
    args = parser.parse_args()
    if args.generation_max_tokens is not None and args.generation_max_tokens <= 0:
        parser.error('--generation-max-tokens must be positive')
    if args.concurrency < 1:
        parser.error('--concurrency must be positive')
    projects = sorted(discover_projects())
    if args.projects:
        projects = [p for p in projects if any(p.startswith(x) for x in args.projects)]
    if not projects:
        parser.error('No matching applications; import the dataset first')
    if args.base_port < 1024 or args.base_port + (len(projects)-1)*20 + 12 > 65535:
        parser.error('Port range is outside 1024–65535')
    preflight(iis=not args.skip_iis, codex=args.codex)
    stamp = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        tasks = [pool.submit(run_one, p, args, args.base_port+i*20, stamp)
                 for i, p in enumerate(projects)]
        try:
            for future in concurrent.futures.as_completed(tasks):
                row = future.result()
                rows.append(row)
                print(row['project'], 'complete' if row['success'] else row['error'], flush=True)
        except BaseException:
            for future in tasks:
                future.cancel()
            cleanup_processes()
            raise
    summary = summarize(sorted(rows, key=lambda r:r['project']), not args.skip_iis)
    summary['model'] = args.model
    summary_dir = RUNS_DIR/'batches'
    summary_dir.mkdir(parents=True, exist_ok=True)
    target = summary_dir/f'{args.model.replace("/", "_")}_{stamp}.json'
    target.write_text(json.dumps(summary, indent=2)+'\n')
    print('Summary:', target)
    if 'means' in summary:
        print(json.dumps(summary['means']))
    return 0 if summary['complete'] else 1


if __name__ == '__main__':
    sys.exit(main())
