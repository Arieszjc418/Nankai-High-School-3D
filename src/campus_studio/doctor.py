from importlib.metadata import PackageNotFoundError, version
import os
import platform
import shutil
import socket
import subprocess
import tomllib
from .blender_runner import invoke
from .core import ROOT, ToolResult, read


def doctor():
    info = {'python': platform.python_version()}
    issues, warnings = [], []
    packages = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['dependencies']
    for spec in packages:
        name, expected = spec.split('==')
        try:
            info[name] = version(name)
        except PackageNotFoundError:
            info[name] = None
        if info[name] != expected:
            issues.append(f'{spec}: uv sync --locked')
    for exe in ['node', 'npm', 'uv', 'blender', 'fc-list']:
        if not shutil.which(exe):
            issues.append(f'{exe}: install {exe} on PATH')
        elif exe == 'blender':
            info[exe] = invoke('doctor').require()
            if not info[exe]['gltf']:
                issues.append('Blender: enable bundled glTF 2.0 exporter')
        elif exe == 'fc-list':
            info['zh_fonts'] = len(subprocess.check_output([exe, ':lang=zh-cn', 'family']).splitlines())
            if not info['zh_fonts']:
                issues.append('install noto-fonts-cjk')
        else:
            info[exe] = subprocess.check_output([exe, '--version'], text=True).strip()
    web = ROOT / 'web'
    package = read(web / 'package.json')
    info['web'] = {}
    for name, expected in (package['dependencies'] | package['devDependencies']).items():
        path = web / 'node_modules' / name / 'package.json'
        actual = read(path)['version'] if path.exists() else None
        info['web'][name] = actual
        if actual != expected:
            issues.append(f'{name}@{expected}: npm --prefix web ci')
    for name in ['.build', 'outputs/rebuild']:
        info[name] = os.access(ROOT / name, os.W_OK)
        if not info[name]:
            issues.append(f'output not writable: {name}')
    info['blender_mcp'] = shutil.which('blender-mcp') is not None
    try:
        with socket.create_connection(('127.0.0.1', 9876), timeout=1):
            info['live_bridge_tcp'] = True
    except OSError:
        info['live_bridge_tcp'] = False
        warnings.append('Blender MCP live bridge unavailable; production runs in isolated Blender')
    return ToolResult(passed=not issues, artifacts=info, errors=issues, warnings=warnings)
