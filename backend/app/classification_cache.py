import json
import os
import tempfile
import time
from pathlib import Path
from threading import Lock


TTL_SECONDS = 30 * 60
_cache_lock = Lock()


class AmbiguousFilenameError(Exception):
    pass


def _root():
    return Path(os.getenv("LOCAL_STORAGE_DIR", "./storage")) / ".classificacao"


def _read_filenames(file):
    filenames = json.loads(file.readline())
    return [filenames] if isinstance(filenames, str) else filenames


def cache_upload(user_id, sha256, filename, content):
    directory = _root() / str(user_id)
    path = directory / sha256
    with _cache_lock:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        filenames = []
        try:
            if time.time() - path.stat().st_mtime < TTL_SECONDS:
                with path.open("rb") as file:
                    filenames = _read_filenames(file)
        except FileNotFoundError:
            pass
        if filename not in filenames:
            filenames.append(filename)
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as file:
            try:
                file.write(json.dumps(filenames).encode() + b"\n")
                file.write(content)
                file.close()
                Path(file.name).replace(path)
            finally:
                Path(file.name).unlink(missing_ok=True)


def load_upload(user_id, sha256, filename=None):
    path = _root() / str(user_id) / sha256
    with _cache_lock:
        try:
            if time.time() - path.stat().st_mtime >= TTL_SECONDS:
                path.unlink()
                return None
            with path.open("rb") as file:
                filenames = _read_filenames(file)
                if filename is None:
                    if len(filenames) != 1:
                        raise AmbiguousFilenameError
                    filename = filenames[0]
                if filename in filenames:
                    return filename, file.read()
        except FileNotFoundError:
            return None


def purge_expired_uploads():
    cutoff = time.time() - TTL_SECONDS
    with _cache_lock:
        for path in _root().glob("*/*"):
            try:
                if path.stat().st_mtime <= cutoff:
                    path.unlink()
            except FileNotFoundError:
                continue
