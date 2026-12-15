from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
from pydantic import BaseModel, ConfigDict, Field

ROOT = Path(__file__).resolve().parents[2]
STUDIO = ROOT / 'studio'
BUILD = ROOT / '.build'


class Failure(ValueError):
    def __init__(self, code, detail=''):
        self.code = code
        super().__init__(f'{code}: {detail}' if detail else code)


class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False, populate_by_name=True)


class ToolResult(Strict):
    ok: bool = True
    passed: bool | None = Field(default=None, alias='pass')
    input_digest: str = ''
    artifacts: dict = {}
    errors: list[str] = []
    warnings: list[str] = []
    skipped: list[str] = []
    log_tail: str = ''
    stderr: str = ''

    def require(self):
        if not self.ok or self.passed is not True or self.skipped or self.errors:
            raise Failure('CHECK_FAILED', ' '.join(self.errors + self.skipped) or self.log_tail)
        return self.artifacts


def identifier(value):
    if not re.fullmatch('[a-z][a-z0-9-]{0,79}', value):
        raise Failure('INVALID_ID', value)
    return value


def confined(root, path):
    if '..' in Path(path).parts or not root.resolve().is_relative_to(ROOT):
        raise Failure('INVALID_PATH', path)
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise Failure('INVALID_PATH', path)
    return resolved


def read(path):
    return json.loads(Path(path).read_text())


def encoded(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode()


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def digest(obj):
    return hashlib.sha256(encoded(obj)).hexdigest()


def atomic(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        try:
            f.write(data if isinstance(data, bytes) else encoded(data) + b'\n')
            f.flush()
            os.fsync(f.fileno())
            os.replace(f.name, path)
        finally:
            Path(f.name).unlink(missing_ok=True)


@contextmanager
def locked(name):
    locks = BUILD / 'locks'
    locks.mkdir(parents=True, exist_ok=True)
    with confined(locks, identifier(name)).open('a') as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Failure('ASSET_BUSY', name) from exc
        yield
