"""Shared run defaults, startup checks and owned-process cleanup."""
from functools import wraps
import os
import shutil
import signal
import subprocess
import threading

import psutil

GENERATION_MAX_TOKENS = 32768
PLAN_MAX_TOKENS = 4096
MAX_CONTINUATIONS = 3
MAX_DEBUG_ROUNDS = 3
IIS_MODEL = 'gpt-6-luna'
IIS_EFFORT = 'medium'
IIS_TIMEOUT = 900
BATCH_TIMEOUT = 7200
BASE_PORT = 5280

_owned = set()
_lock = threading.RLock()


def start_process(command, **kwargs):
    # A separate session prevents terminal interrupts from bypassing cleanup.
    kwargs.setdefault('start_new_session', True)
    with _lock:
        process = subprocess.Popen(command, **kwargs)
        _owned.add(process)
    return process


def stop_process(process):
    """Stop an owned process and its descendants, including separate sessions."""
    try:
        parent = psutil.Process(process.pid)
        children = parent.children(recursive=True)
    except psutil.NoSuchProcess:
        children = []
        parent = None
    # Snapshot before terminating the parent: detached dev servers are descendants too.
    targets = children + ([parent] if parent is not None else [])
    # npm/shell wrappers can exit before their children. Their owned session
    # remains addressable even after its leader exits.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    for target in reversed(targets):
        try:
            target.terminate()
        except psutil.NoSuchProcess:
            pass
    _, alive = psutil.wait_procs(targets, timeout=3)
    for target in alive:
        try:
            target.kill()
        except psutil.NoSuchProcess:
            pass
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    psutil.wait_procs(alive, timeout=2)
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
    with _lock:
        _owned.discard(process)


def run_command(command, *, input=None, capture_output=False, timeout=None, check=False, **kwargs):
    """subprocess.run equivalent that also cleans descendants after timeout."""
    if input is not None:
        kwargs['stdin'] = subprocess.PIPE
    if capture_output:
        kwargs.update(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    process = start_process(command, **kwargs)
    try:
        stdout, stderr = process.communicate(input=input, timeout=timeout)
        result = subprocess.CompletedProcess(command, process.returncode, stdout, stderr)
        if check:
            result.check_returncode()
        return result
    finally:
        # Also clean a tracked parent on exceptions/interrupts.
        stop_process(process)
        for stream in (process.stdin, process.stdout, process.stderr):
            if stream is not None:
                stream.close()


def cleanup_processes():
    with _lock:
        processes = list(_owned)
    for process in processes:
        stop_process(process)


def managed_processes(function):
    """Release owned children on normal completion, errors, Ctrl-C and SIGTERM."""
    @wraps(function)
    def wrapped(*args, **kwargs):
        old_handler = None
        main_thread = threading.current_thread() is threading.main_thread()
        if main_thread:
            old_handler = signal.getsignal(signal.SIGTERM)
            def terminate(signum, frame):
                raise SystemExit(128 + signum)
            signal.signal(signal.SIGTERM, terminate)
        try:
            return function(*args, **kwargs)
        finally:
            if main_thread:
                signal.signal(signal.SIGTERM, signal.SIG_IGN)
            try:
                cleanup_processes()
            finally:
                if main_thread:
                    signal.signal(signal.SIGTERM, old_handler)
    return wrapped


def preflight(*, generation=True, visual=True, iis=True, codex='codex', browser=True):
    """Check local prerequisites before any paid generation call; no model requests."""
    errors = []
    required = ['node', 'npm', 'npx', 'pnpm'] if generation or visual else []
    if visual:
        required.append('tesseract')
    if iis:
        required.append(codex)
    for tool in dict.fromkeys(required):
        if not shutil.which(tool):
            errors.append(f'Missing executable: {tool}')
    if generation and not os.environ.get('OPENAI_API_KEY'):
        errors.append('Set OPENAI_API_KEY in the environment or .env')
    if (generation or visual) and browser:
        try:
            from playwright.sync_api import sync_playwright
            with sync_playwright() as playwright:
                instance = playwright.chromium.launch(headless=True)
                instance.close()
        except Exception as exc:
            errors.append('Chromium cannot launch; run playwright install chromium and install its system dependencies: '+str(exc)[:200])
    if iis and shutil.which(codex):
        try:
            result = run_command([codex, 'exec', '--ignore-user-config', '--strict-config', '--help'], capture_output=True, text=True, timeout=15)
            if result.returncode:
                errors.append('Codex CLI does not support the required evaluator flags')
            result = run_command([codex, 'login', 'status'], capture_output=True, text=True, timeout=15)
            if result.returncode:
                errors.append('Codex CLI is not signed in; run codex login')
        except (OSError, subprocess.TimeoutExpired):
            errors.append('Codex CLI prerequisite check failed')
    if errors:
        raise RuntimeError('Startup checks failed:\n- '+'\n- '.join(errors))
