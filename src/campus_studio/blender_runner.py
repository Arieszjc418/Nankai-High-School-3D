import json
from pathlib import Path
import subprocess
import tempfile
from .core import BUILD, ROOT, Failure, ToolResult, confined, encoded

ACTIONS = {'doctor', 'build', 'export', 'review', 'roundtrip', 'fixtures'}


def run_blender(action: str, request_path: Path) -> ToolResult:
    if action not in ACTIONS:
        raise Failure('INVALID_ACTION', action)
    request = confined(BUILD, request_path.resolve())
    args = ['blender', '--background', '--factory-startup', '--disable-autoexec',
            '--python-exit-code', '1', '--python', 'blender/entry.py', '--', action, str(request)]
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, errors='replace')
    out = proc.stdout.splitlines()
    messages = [line[8:] for line in out if line.startswith('@@JSON@@')]
    tail = '\n'.join(line for line in out if not line.startswith('@@JSON@@'))[-2400:]
    if proc.returncode or not messages:
        return ToolResult(ok=False, passed=False, errors=[f'BLENDER_EXIT {proc.returncode}: {tail} {proc.stderr[-1200:]}'], log_tail=tail, stderr=proc.stderr[-2400:])
    return ToolResult(**json.loads(messages[-1]), log_tail=tail, stderr=proc.stderr[-2400:])


def invoke(action, **data):
    BUILD.mkdir(exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=BUILD, suffix='.json') as f:
        f.write(encoded(data))
        f.flush()
        return run_blender(action, Path(f.name))
