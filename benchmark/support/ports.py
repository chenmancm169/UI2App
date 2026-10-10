"""Cooperative, cross-process leases for a pipeline's server ports (POSIX)."""
from contextlib import contextmanager
import fcntl
from functools import wraps
import inspect
import os
from pathlib import Path
import socket
import tempfile

PORT_OFFSETS = (0, 10, 11, 12)


def port_available(port):
    """Probe wildcard IPv4 and, when supported, IPv6 listeners."""
    for family, address in [(socket.AF_INET, '0.0.0.0'), (socket.AF_INET6, '::')]:
        try:
            sock = socket.socket(family, socket.SOCK_STREAM)
        except OSError:
            if family == socket.AF_INET6:
                continue
            return False
        with sock:
            try:
                sock.bind((address, port))
            except OSError as exc:
                import errno
                if family == socket.AF_INET6 and exc.errno in (errno.EAFNOSUPPORT, errno.EADDRNOTAVAIL):
                    continue
                return False
    return True


@contextmanager
def lease_ports(base_port, lock_dir=None):
    if not 1024 <= base_port <= 65535-max(PORT_OFFSETS):
        raise ValueError('Base port must be between 1024 and 65523')
    lock_dir = Path(lock_dir) if lock_dir else Path(tempfile.gettempdir())/f'ui2app-ports-{os.getuid()}'
    lock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    for candidate in range(base_port, 65536-max(PORT_OFFSETS), 20):
        handles = []
        try:
            available = True
            for offset in PORT_OFFSETS:
                port = candidate+offset
                handle = (lock_dir/f'{port}.lock').open('a')
                handles.append(handle)
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    available = False
                    break
                if not port_available(port):
                    available = False
                    break
            if available:
                yield candidate
                return
        finally:
            # Keep lock files: unlinking creates races between old and new inodes.
            for handle in reversed(handles):
                handle.close()
    raise RuntimeError('No free server port group available; choose a lower base port')


def with_port_lease(function):
    signature = inspect.signature(function)

    @wraps(function)
    def wrapped(*args, **kwargs):
        arguments = signature.bind(*args, **kwargs)
        arguments.apply_defaults()
        requested = arguments.arguments['gen_port']
        with lease_ports(requested) as assigned:
            if assigned != requested:
                print(f'  [Ports] {requested} busy; using server group {assigned}')
            arguments.arguments['gen_port'] = assigned
            return function(*arguments.args, **arguments.kwargs)
    return wrapped
