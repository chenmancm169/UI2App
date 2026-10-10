"""Exercise pipeline orchestration without API calls or browser processes."""
from contextlib import ExitStack, redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'))
import pipeline
from test_iis import judgment


class PipelineTests(unittest.TestCase):
    def test_generation_visual_and_iis_are_connected(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as stack:
            root = Path(temp)
            app = '01_fashion-ecommerce'
            screenshots = root/'inputs'; screenshots.mkdir()
            (screenshots/'manifest.json').write_text('{"screenshots": [{"filename": "img.png"}]}')
            reference = root/'reference.jsonl'
            reference.write_text(''.join(json.dumps({'app_id':app,'item_id':f'C{i:02}','ref_appl':True,'ref_scope':'S1'})+'\n' for i in range(1,8)))
            run = root/'run'
            def generate(*args, **kwargs):
                self.assertEqual(kwargs['max_tokens'], 32768)
                (run/'generated/src').mkdir(parents=True)
                (run/'generated/src/App.tsx').write_text('export default function App() {}')
                return True, True, 0, [], None
            def visual(*args, **kwargs):
                (run/'eval_screenshots').mkdir()
                (run/'eval_screenshots/home.png').write_bytes(b'synthetic')
                return {'coverage_at1':100,'coverage_at3':100,'vfs_matched_at1':80,'vfs_matched_at3':80,
                        'vfs_per_app_at1':80,'vfs_per_app_at3':80,'vfs_at1':80,'vfs_at3':80,'matched_pairs':[]}
            stack.enter_context(patch.dict(pipeline.PROJECTS, {app:{'screenshot_dir':screenshots}}, clear=True))
            stack.enter_context(patch.object(pipeline,'SOURCES_DIR',root/'sources'))
            stack.enter_context(patch.object(pipeline,'log_attempt'))
            stack.enter_context(patch.object(pipeline,'get_client'))
            stack.enter_context(patch.object(pipeline,'preflight'))
            stack.enter_context(patch.object(pipeline,'run_generation',side_effect=generate))
            stack.enter_context(patch.object(pipeline,'run_evaluation',side_effect=visual))
            judge=stack.enter_context(patch('iis.evaluate.run_judge',return_value=(judgment(),{'model':'synthetic'})))
            with redirect_stdout(io.StringIO()):
                result=pipeline.run_pipeline(app,'synthetic',existing_run_dir=run,reference_path=reference)
            self.assertEqual(result['iis'],100)
            self.assertEqual(result['vfs_at3'],80)
            self.assertEqual(json.loads((run/'result.json').read_text())['iis_status'],'complete')
            judge.assert_called_once()


if __name__ == '__main__':
    unittest.main()
