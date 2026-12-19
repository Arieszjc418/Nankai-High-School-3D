import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from .core import BUILD, ROOT, Failure, ToolResult, confined, encoded

ACTIONS = {'doctor', 'build', 'export', 'review', 'roundtrip', 'fixtures'}


def export_device():
    device = os.environ.get('CAMPUS_CYCLES_DEVICE', 'AUTO').upper()
    if device not in {'AUTO', 'CPU', 'OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL'}:
        raise Failure('INVALID_CYCLES_DEVICE', device)
    return device


def run_blender(action: str, request_path: Path) -> ToolResult:
    if action not in ACTIONS:
        raise Failure('INVALID_ACTION', action)
    request = confined(BUILD, request_path.resolve())
    args = ['blender', '--background', '--factory-startup', '--disable-autoexec']
    if action == 'export':
        args.append('--debug-cycles')
    args.extend(['--python-exit-code', '1', '--python', 'blender/entry.py', '--', action, str(request)])
    device = export_device() if action == 'export' else 'AUTO'
    if device != 'AUTO':
        # Native Cycles override also applies when assembly resets user preferences.
        args.extend(['--cycles-device', device])
    proc = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, errors='replace')
    out = proc.stdout.splitlines()
    if action == 'export':
        for line in out:
            detail = line.partition('|')[2].strip()
            if detail.startswith(('Path tracing on:', 'Denoising on:', 'Hardware Ray-Tracing:', 'Saved:')):
                print(detail, file=sys.stderr)
                if device not in {'AUTO', 'CPU'} and detail.endswith('[CPU]'):
                    raise Failure('CYCLES_CPU_FALLBACK', detail)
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
