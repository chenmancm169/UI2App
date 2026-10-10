"""Offline tests using synthetic judgments and a fake evaluator; no model calls."""
import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT/'benchmark'))
from iis.evaluate import evaluate_run, parse_judgment, run_judge, collect_source_code, load_reference
from iis.score import score
from run_all import summarize


def judgment():
    return {f'C{i:02}': {'applicable': 'Y', 'result': 'W', 'scope': 'S3',
                        'confidence': 0.9, 'reasoning': 'Synthetic test judgment.'}
            for i in range(1, 8)}


class EvaluationTests(unittest.TestCase):
    def test_capped_scope_and_execution_gate(self):
        self.assertEqual(score(judgment(), {'C01': 'S1', 'C07': 'S3'}), 100)
        j = judgment()
        j['C07'].update(result='P', scope='S1')
        self.assertEqual(score(j, {'C01': 'S1', 'C07': 'S3'}), 37.5)
        self.assertEqual(score(j, {'C01': 'S1'}, False), 0)

    def test_invalid_judgments(self):
        variants = []
        for key, value in [('scope', 'S9'), ('confidence', float('nan')), ('applicable', 'N')]:
            j = judgment(); j['C01'][key] = value; variants.append(j)
        j = judgment(); del j['C07']; variants.append(j)
        j = judgment(); del j['C01']['result']; variants.append(j)
        for j in variants:
            with self.assertRaises(ValueError):
                parse_judgment(json.dumps(j))

    def test_reference_duplicate_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)/'reference.jsonl'
            p.write_text(''.join(json.dumps({'app_id':'app', 'item_id':'C01', 'ref_appl':True, 'ref_scope':'S1'})+'\n' for _ in range(7)))
            with self.assertRaises(ValueError):
                load_reference(p, 'app')

    def test_source_assembly(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root/'src').mkdir()
            (root/'src/App.tsx').write_text('export default function App() {}')
            text, count = collect_source_code(root)
            self.assertEqual(text, '\n=== src/App.tsx ===\nexport default function App() {}')
            self.assertEqual(count, len(text))

    def test_cli_transport_and_schema_retries(self):
        calls = []
        def fake_run(command, **kwargs):
            calls.append(command)
            self.assertIn('--ignore-user-config', command)
            self.assertIn('features.shell_tool=false', command)
            self.assertIn('model_reasoning_effort="medium"', command)
            self.assertNotIn('reference', kwargs['input'])
            from subprocess import CompletedProcess
            if len(calls) == 1:
                return CompletedProcess(command, 1, '', 'temporary transport error')
            answer = Path(command[command.index('--output-last-message')+1])
            answer.write_text('{}' if len(calls) == 2 else json.dumps(judgment()))
            return CompletedProcess(command, 0, '{"type":"turn.completed"}\n', '')
        with patch('iis.evaluate.shutil.which', return_value='/fake/codex'), patch('iis.evaluate.run_command', side_effect=fake_run):
            j, config = run_judge('source code', [])
        self.assertEqual(j, judgment())
        self.assertEqual(config['transport_retries'], 1)
        self.assertEqual(config['schema_retries'], 1)

    def test_tool_use_rejected(self):
        def fake_run(command, **kwargs):
            from subprocess import CompletedProcess
            Path(command[command.index('--output-last-message')+1]).write_text(json.dumps(judgment()))
            return CompletedProcess(command, 0, '{"type":"item.completed","item":{"type":"command_execution"}}\n{"type":"turn.completed"}\n', '')
        with patch('iis.evaluate.shutil.which', return_value='/fake/codex'), patch('iis.evaluate.run_command', side_effect=fake_run), self.assertRaises(RuntimeError):
            run_judge('source code', [])

    def test_end_to_end_scoring_and_failure_gating(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root/'generated/src').mkdir(parents=True)
            (root/'generated/src/App.tsx').write_text('export default function App() {}')
            (root/'eval_screenshots').mkdir(); (root/'eval_screenshots/gen_home.png').write_bytes(b'synthetic')
            ref = root/'reference.jsonl'
            ref.write_text(''.join(json.dumps({'app_id':'app', 'item_id':f'C{i:02}', 'ref_appl':True, 'ref_scope':'S1'})+'\n' for i in range(1,8)))
            (root/'result.json').write_text(json.dumps({'project':'app','exec_at3':True}))
            with patch('iis.evaluate.run_judge', return_value=(judgment(), {'model':'synthetic'})) as judge:
                self.assertEqual(evaluate_run(root,ref)['score'],100)
                judge.assert_called_once()
            (root/'result.json').write_text(json.dumps({'project':'app','exec_at3':False}))
            with patch('iis.evaluate.run_judge') as judge:
                self.assertEqual(evaluate_run(root,ref)['score'],0)
                judge.assert_not_called()

    def test_judge_failure_does_not_reuse_old_score(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); (root/'generated/src').mkdir(parents=True)
            (root/'generated/src/App.tsx').write_text('export default function App() {}')
            (root/'result.json').write_text(json.dumps({'project':'app','exec_at3':True,'iis':100,'iis_status':'complete'}))
            ref = root/'reference.jsonl'
            ref.write_text(''.join(json.dumps({'app_id':'app','item_id':f'C{i:02}','ref_appl':False,'ref_scope':None})+'\n' for i in range(1,8)))
            with self.assertRaises(ValueError):evaluate_run(root,ref)
            result=json.loads((root/'result.json').read_text())
            self.assertIsNone(result['iis']);self.assertEqual(result['iis_status'],'pending')

    def test_incomplete_batch_has_no_misleading_mean(self):
        ok = {'success':True, 'exec_at1':True, 'exec_at3':True, 'vfs':80, 'iis':50}
        failed_app = {'success':True, 'exec_at1':False, 'exec_at3':False, 'vfs':0, 'iis':0}
        self.assertEqual(summarize([ok,failed_app])['means']['iis'],25)
        self.assertNotIn('means',summarize([ok,{'success':False}]))


if __name__ == '__main__':
    unittest.main()
