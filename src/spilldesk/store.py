"""Each physical tray has its own crash-safe, process-locked journal."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .wire import Refusal, canonical, name


def fresh(tray):
    return {'tray': tray, 'blueprint': None, 'scans': {}, 'sealed': None, 'reports': {},
            'orders': {}, 'fitting': {'cuts': {}, 'insert': None, 'receipt': {}, 'revision': 0},
            'permits': {}, 'handoffs': {}}


class TrayStore:
    def __init__(self, directory):
        self.root = Path(directory)
        self.root.mkdir(parents=True, exist_ok=True)

    def entries(self):
        return [path.stem for path in sorted(self.root.glob('*.json')) if path.is_file()]

    def read_file(self, path, tray):
        if not path.exists():
            return fresh(tray)
        try:
            with path.open(encoding='utf-8') as handle:
                book = json.load(handle)
            if book.get('tray') != tray:
                raise Refusal('journal identifier disagrees with its file')
            return book
        except (AttributeError, ValueError) as exc:
            raise Refusal('tray journal could not be verified') from exc

    def write_file(self, path, material):
        tmp = None
        try:
            with NamedTemporaryFile('w', dir=self.root, encoding='utf-8', delete=False) as handle:
                tmp = Path(handle.name)
                handle.write(material)
                handle.write('\n')
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp, path)
            tmp = None
            fd = os.open(self.root, os.O_RDONLY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    @contextmanager
    def open(self, tray, *, change=False):
        validated = name(tray, 'tray')
        path = self.root / f'{validated}.json'
        with (self.root / f'{validated}.lock').open('a', encoding='utf-8') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX if change else fcntl.LOCK_SH)
            data = self.read_file(path, validated)
            before = canonical(data) if change else None
            yield data
            if change:
                updated = canonical(data)
                if updated != before:
                    self.write_file(path, updated)
