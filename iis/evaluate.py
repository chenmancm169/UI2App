#!/usr/bin/env python3
"""Evaluate generated source and rendered screenshots, then compute IIS."""
import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from iis.score import score
from runtime import IIS_MODEL, IIS_EFFORT, IIS_TIMEOUT, run_command, preflight, managed_processes

CATEGORIES = {f'C{i:02}' for i in range(1, 8)}
PROMPTS = Path(__file__).resolve().parent / 'prompts'
SOURCE_MAX_CHARS = 700_000


def collect_source_code(generated_dir):
    generated_dir = Path(generated_dir)
    root = generated_dir / 'src'
    if not root.is_dir():
        root = generated_dir
    chunks, total = [], 0
    for p in sorted(root.rglob('*')):
        if not p.is_file() or p.suffix not in {'.tsx', '.jsx', '.ts', '.js'} or 'node_modules' in p.parts:
            continue
        chunk = f'\n=== {p.relative_to(generated_dir)} ===\n{p.read_text(encoding="utf-8", errors="replace")}'
        if total + len(chunk) > SOURCE_MAX_CHARS:
            chunks.append(f'\n\n=== [TRUNCATED: source exceeded {SOURCE_MAX_CHARS} chars; remaining files omitted] ===\n')
            break
        chunks.append(chunk)
        total += len(chunk)
    if total == 0:
        raise ValueError('No generated JavaScript/TypeScript source found')
    return ''.join(chunks), total


def validate_judgment(value):
    if not isinstance(value, dict) or set(value) != CATEGORIES:
        raise ValueError('Expected exactly C01–C07')
    for category, item in value.items():
        if not isinstance(item, dict) or set(item) != {'applicable', 'result', 'scope', 'confidence', 'reasoning'} or item.get('applicable') not in ('Y', 'N'):
            raise ValueError(f'{category}: invalid applicable value')
        if item['applicable'] == 'Y':
            if item.get('result') not in ('W', 'P', 'F') or item.get('scope') not in ('S1', 'S2', 'S3'):
                raise ValueError(f'{category}: invalid result/scope')
        elif item.get('result') is not None or item.get('scope') is not None:
            raise ValueError(f'{category}: non-applicable items require null result/scope')
        confidence = item.get('confidence')
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            raise ValueError(f'{category}: invalid confidence')
        if not isinstance(item.get('reasoning'), str):
            raise ValueError(f'{category}: missing reasoning')
    return value


def parse_judgment(text):
    text = text.strip()
    if text.startswith('```') and text.endswith('```'):
        text = text.split('\n', 1)[1].rsplit('```', 1)[0].strip()
    return validate_judgment(json.loads(text))


def load_reference(path, app_id):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    selected = [r for r in rows if r['app_id'] == app_id]
    if len(selected) != 7 or {r['item_id'] for r in selected} != CATEGORIES:
        raise ValueError(f'Reference must contain seven unique categories for {app_id}')
    reference = {}
    for r in selected:
        if type(r['ref_appl']) is not bool:
            raise ValueError('Reference applicability must be boolean')
        if r['ref_appl']:
            if r['ref_scope'] not in ('S1', 'S2', 'S3'):
                raise ValueError('Invalid reference scope')
            reference[r['item_id']] = r['ref_scope']
    return reference


def check_events(text):
    events = [json.loads(line) for line in text.splitlines() if line.strip()]
    if not any(e.get('type') == 'turn.completed' for e in events) or any(e.get('type') == 'turn.failed' for e in events):
        raise RuntimeError('Evaluator did not complete successfully')
    for event in events:
        if not event.get('type', '').startswith('item.'):
            continue
        item = event.get('item', {})
        fallback = item.get('type') == 'error' and item.get('message', '').startswith('Falling back from WebSockets to HTTPS transport.')
        if item.get('type') not in ('agent_message', 'reasoning') and not fallback:
            raise RuntimeError('Evaluator attempted a tool action; judgment rejected')


def run_judge(code, images, model=IIS_MODEL, effort=IIS_EFFORT, executable='codex', timeout=IIS_TIMEOUT):
    """Run the static evaluator with no tools or repository instructions."""
    binary = shutil.which(executable)
    if not binary:
        raise RuntimeError('Codex CLI is required for IIS evaluation; install it and sign in first')
    instruction = (PROMPTS/'prompt_system.md').read_text() + '\n\n' + (PROMPTS/'prompt_task.md').read_text()
    prompt = 'Source code (concatenated .tsx/.jsx/.ts/.js files):\n```\n' + code + '\n```\n\nNow output the JSON judgment for C01-C07.'
    settings = {
        'model': model, 'model_reasoning_effort': effort,
        'project_doc_max_bytes': 0, 'web_search': 'disabled',
        'include_environment_context': False, 'include_apps_instructions': False,
        'include_collaboration_mode_instructions': False, 'include_permissions_instructions': False,
        'tools.update_plan.enabled': False, 'skills.include_instructions': False,
        'skills.bundled.enabled': False, 'check_for_update_on_startup': False,
    }
    for feature in ['shell_tool', 'view_image', 'apps', 'plugins', 'memories', 'multi_agent',
                    'browser_use', 'browser_use_external', 'computer_use', 'image_generation',
                    'hooks', 'skill_search', 'tool_suggest', 'workspace_dependencies', 'goals', 'shell_snapshot']:
        settings['features.'+feature] = False
    errors, transport_failures, schema_failures = [], 0, 0
    with tempfile.TemporaryDirectory(prefix='ui2app-iis-') as work:
        work = Path(work)
        (work/'instructions.md').write_text(instruction)
        settings.update(model_instructions_file=str(work/'instructions.md'),
                        sqlite_home=str(work/'db'), log_dir=str(work/'logs'))
        empty = work/'empty'
        empty.mkdir()
        attachments = []
        for i, image in enumerate(images):
            target = work/f'image_{i:03}.png'
            shutil.copy2(image, target)
            attachments.append(target)
        while True:
            answer = work/'answer.json'
            answer.unlink(missing_ok=True)
            command = [binary, 'exec', '--ignore-user-config', '--strict-config', '--ephemeral',
                       '--skip-git-repo-check', '--sandbox', 'read-only', '--json',
                       '--output-last-message', str(answer), '-C', str(empty)]
            for key, value in settings.items():
                command += ['-c', key+'='+json.dumps(value)]
            for image in attachments:
                command += ['--image', str(image)]
            command += ['-']
            try:
                result = run_command(command, input=prompt, text=True, capture_output=True,
                                        cwd=empty, timeout=timeout)
                if result.returncode:
                    raise RuntimeError(f'Evaluator exited with code {result.returncode}: {result.stderr[-1000:]}')
                check_events(result.stdout)
            except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
                errors.append(str(exc))
                transport_failures += 1
                if transport_failures >= 3:
                    raise RuntimeError('IIS evaluation failed: '+errors[-1]) from exc
                continue
            try:
                judgment = parse_judgment(answer.read_text())
                return judgment, {'model': model, 'reasoning_effort': effort,
                                  'transport_retries': transport_failures, 'schema_retries': schema_failures}
            except (ValueError, OSError) as exc:
                errors.append(str(exc))
                schema_failures += 1
                if schema_failures >= 2:
                    raise RuntimeError('IIS judgment did not pass schema validation: '+errors[-1]) from exc


@managed_processes
def evaluate_run(run_dir, reference_path, model=IIS_MODEL, effort=IIS_EFFORT, codex='codex', timeout=IIS_TIMEOUT):
    run_dir = Path(run_dir).resolve()
    result_path = run_dir/'result.json'
    result = json.loads(result_path.read_text())
    app = result['project']
    if type(result.get('exec_at3')) is not bool:
        raise ValueError('result.json must contain a boolean exec_at3')
    reference = load_reference(reference_path, app)
    result.update(iis=None, iis_status='pending')
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    if not result['exec_at3']:
        record = {'project': app, 'score': 0.0, 'status': 'exec_failed', 'evaluation': None}
    else:
        code, chars = collect_source_code(run_dir/'generated')
        images = sorted((run_dir/'eval_screenshots').glob('*.png'))
        if not images:
            raise ValueError('Successful application has no rendered screenshots; run visual evaluation first')
        evaluation, config = run_judge(code, images, model, effort, codex, timeout)
        record = {'project': app, 'score': score(evaluation, reference), 'status': 'complete',
                  'evaluation': evaluation, 'evaluator': config,
                  'source_chars': chars, 'source_truncated': '[TRUNCATED:' in code,
                  'num_screenshots': len(images)}
    (run_dir/'iis.json').write_text(json.dumps(record, ensure_ascii=False, indent=2)+'\n')
    result.update(iis=record['score'], iis_status=record['status'])
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n')
    return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-dir', required=True, type=Path)
    parser.add_argument('--reference', required=True, type=Path)
    parser.add_argument('--model', default=IIS_MODEL)
    parser.add_argument('--reasoning-effort', default=IIS_EFFORT)
    parser.add_argument('--codex', default='codex')
    parser.add_argument('--timeout', default=IIS_TIMEOUT, type=int)
    args = parser.parse_args()
    preflight(generation=False, visual=False, iis=True, codex=args.codex)
    record = evaluate_run(args.run_dir, args.reference, args.model, args.reasoning_effort, args.codex, args.timeout)
    print(json.dumps({'project': record['project'], 'iis': record['score'], 'status': record['status']}))
