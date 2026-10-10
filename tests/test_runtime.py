"""Local prerequisite and real subprocess cleanup tests; no model calls."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import psutil
from runtime import preflight, run_command, start_process, stop_process


class RuntimeTests(unittest.TestCase):
    def assert_stopped(self, pid):
        try:
            process=psutil.Process(pid)
            self.assertTrue(not process.is_running() or process.status()==psutil.STATUS_ZOMBIE)
        except psutil.NoSuchProcess:
            pass

    def test_preflight_reports_missing_dependencies_together(self):
        with patch('runtime.shutil.which',return_value=None), patch.dict(os.environ,{},clear=True):
            with self.assertRaises(RuntimeError) as error:
                preflight(browser=False)
        for item in ('pnpm','tesseract','codex','OPENAI_API_KEY'):
            self.assertIn(item,str(error.exception))

    def test_preflight_only_iis_does_not_require_generation_key(self):
        with patch('runtime.shutil.which',return_value='/fake/codex'), patch('runtime.run_command',return_value=subprocess.CompletedProcess([],0,'','')) as command, patch.dict(os.environ,{},clear=True):
            preflight(generation=False,visual=False)
        self.assertEqual(command.call_count,2)

    def test_run_command_capture_and_failure(self):
        result=run_command([sys.executable,'-c','print(input().upper())'],input='hello',text=True,capture_output=True,check=True)
        self.assertEqual(result.stdout,'HELLO\n')
        with self.assertRaises(subprocess.CalledProcessError):
            run_command([sys.executable,'-c','raise SystemExit(7)'],check=True)

    def test_timeout_stops_detached_child(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'child.pid'
            script=('import subprocess,sys,time; from pathlib import Path; '
                    'p=subprocess.Popen([sys.executable,"-c","import time; time.sleep(120)"],start_new_session=True); '
                    'Path(sys.argv[1]).write_text(str(p.pid)); time.sleep(120)')
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    run_command([sys.executable,'-c',script,str(path)],timeout=1)
                self.assert_stopped(int(path.read_text()))
            finally:
                if path.exists():
                    try:psutil.Process(int(path.read_text())).kill()
                    except psutil.NoSuchProcess:pass

    def test_sigterm_cleans_owned_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'child.pid'
            script=('import sys,time; from pathlib import Path; '
                    'from runtime import managed_processes,start_process\n'
                    '@managed_processes\ndef main():\n'
                    ' p=start_process([sys.executable,"-c","import time; time.sleep(120)"])\n'
                    ' Path(sys.argv[1]).write_text(str(p.pid))\n'
                    ' time.sleep(120)\nmain()\n')
            env={**os.environ,'PYTHONPATH':str(ROOT),'PYTHONDONTWRITEBYTECODE':'1'}
            parent=start_process([sys.executable,'-c',script,str(path)],env=env)
            try:
                deadline=time.monotonic()+10
                while not path.exists() and time.monotonic()<deadline:time.sleep(.05)
                self.assertTrue(path.exists())
                parent.send_signal(signal.SIGTERM)
                parent.wait(timeout=10)
                self.assertEqual(parent.returncode,143)
                self.assert_stopped(int(path.read_text()))
            finally:stop_process(parent)


if __name__=='__main__':unittest.main()
