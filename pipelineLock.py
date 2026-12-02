"""Közös Linux-fájlzár a kézi és az automatikus feldolgozásokhoz."""
from contextlib import contextmanager
import fcntl
from pathlib import Path


class AlreadyRunning(RuntimeError):
    pass


@contextmanager
def exclusive_lock(path):
    with Path(path).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise AlreadyRunning(f'Már fut egy feldolgozó: {path}') from None
        try:
            yield
        finally:
            fcntl.flock(lock, fcntl.LOCK_UN)
