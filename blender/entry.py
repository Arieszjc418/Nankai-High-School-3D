"""Background only. Dispatch trusted project operations, never request-supplied code."""
import json
from pathlib import Path
import sys
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'blender'))


def execute(action, request):
    if action == 'doctor':
        import addon_utils
        return {'version': bpy.app.version_string, 'gltf': addon_utils.check('io_scene_gltf2')[1],
                'autoexec': bpy.context.preferences.filepaths.use_scripts_auto_execute,
                'background': bpy.app.background}
    from nankai_studio.jobs import run
    return run(action, request)


if __name__ == '__main__':
    action, path = sys.argv[sys.argv.index('--') + 1:]
    payload = execute(action, json.loads(Path(path).read_text()))
    print('@@JSON@@' + json.dumps({'ok': True, 'pass': not payload.get('errors') and not payload.get('skipped'),
         'errors': payload.get('errors', []), 'skipped': payload.get('skipped', []),
         'warnings': payload.get('warnings', []), 'artifacts': payload}, ensure_ascii=False, allow_nan=False))
