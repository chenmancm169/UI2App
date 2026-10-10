"""Exercise real local port leases and offline prompt rendering."""
from contextlib import redirect_stdout
import inspect
import io
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'benchmark'))
sys.path.insert(0, str(ROOT))
from support.ports import PORT_OFFSETS, lease_ports
from prompts import PROMPTS, render_prompt
from support.server import start_server
from stages.generate import generate_code, self_debug, run_generation


class PortAndPromptTests(unittest.TestCase):
    def test_cross_process_lease_and_release(self):
        with tempfile.TemporaryDirectory() as locks:
            with lease_ports(15280, locks) as base:
                script = ('import sys; from support.ports import lease_ports; '
                          'ctx=lease_ports(int(sys.argv[1]),sys.argv[2]); '
                          'print(ctx.__enter__()); ctx.__exit__(None,None,None)')
                import os
                env={**os.environ,'PYTHONPATH':str(ROOT/'benchmark'),'PYTHONDONTWRITEBYTECODE':'1'}
                result=subprocess.run([sys.executable,'-c',script,str(base),locks],env=env,capture_output=True,text=True,check=True)
                other=int(result.stdout.strip())
                self.assertFalse({base+x for x in PORT_OFFSETS} & {other+x for x in PORT_OFFSETS})
            with lease_ports(base, locks) as reused:
                self.assertEqual(reused,base)

    def test_existing_listener_is_skipped(self):
        with tempfile.TemporaryDirectory() as locks:
            with lease_ports(17280, locks) as base:
                pass
            with socket.socket() as listener:
                listener.bind(('127.0.0.1',base+11));listener.listen()
                with lease_ports(base,locks) as other:
                    self.assertNotEqual(base,other)

    def test_release_after_exception_and_invalid_bounds(self):
        with tempfile.TemporaryDirectory() as locks:
            base=None
            with self.assertRaisesRegex(RuntimeError,'synthetic'):
                with lease_ports(19280,locks) as base:
                    raise RuntimeError('synthetic')
            with lease_ports(base,locks) as reused:
                self.assertEqual(base,reused)
        for invalid in (80,65524):
            with self.assertRaises(ValueError), lease_ports(invalid):
                pass

    def test_busy_server_never_launches(self):
        with tempfile.TemporaryDirectory() as temp, patch('support.server._wait_port_free',return_value=False), patch('support.server.start_process') as popen:
            with self.assertRaises(RuntimeError):start_server(Path(temp),5280)
            popen.assert_not_called()

    def test_all_prompt_templates_render(self):
        import string
        for name, template in PROMPTS.items():
            fields={field:'synthetic' for _,field,_,_ in string.Formatter().parse(template) if field}
            self.assertTrue(render_prompt(name,**fields))
        text=render_prompt('plan',num_screenshots=2,screenshot_count=2)
        self.assertIn('given 2 screenshots',text)
        self.assertIn('{"extra_dependencies": {}, "plan": [{"path": "src/App.tsx"',text)

    def test_generation_default_and_prompt_wiring(self):
        responses=[(json.dumps({'plan':[{'path':'src/App.tsx','description':'Root'}]}),'stop'),
                   ('--- src/App.tsx ---\nexport default function App() {}','stop')]
        with patch('stages.generate.load_screenshots_as_content',return_value=([],2)), patch('stages.generate.chat',side_effect=responses) as chat, redirect_stdout(io.StringIO()):
            files,_,_=generate_code(None,'synthetic',Path('/unused'))
        self.assertIn('src/App.tsx',files)
        self.assertEqual([c.kwargs['max_tokens'] for c in chat.call_args_list],[4096,32768])
        for function in (generate_code,self_debug,run_generation):
            self.assertEqual(inspect.signature(function).parameters['max_tokens'].default,32768)


if __name__ == '__main__':unittest.main()
