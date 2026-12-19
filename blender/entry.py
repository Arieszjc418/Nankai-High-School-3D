"""Background only. Dispatch trusted project operations, never request-supplied code."""
import json
from pathlib import Path
import sys
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'blender'))


def _configure_export(requested):
    if requested == 'CPU':
        return
    prefs = bpy.context.preferences.addons['cycles'].preferences
    available = {item[0] for item in prefs.get_device_types(None)}
    candidates = ('OPTIX', 'HIP', 'ONEAPI', 'METAL', 'CUDA') if requested == 'AUTO' else (requested,)
    for backend in candidates:
        if backend in available and any(d.type == backend and d.meets_driver_requirement
                                        for d in prefs.get_devices_for_type(backend)):
            break
    else:
        if requested != 'AUTO':
            raise RuntimeError(f'No compatible Cycles device for {requested}')
        return  # Headless builders without a GPU use the neutral CPU setting.

    if requested != 'AUTO':
        prefs.compute_device_type = backend
        if not (prefs.has_oidn_gpu_devices() or prefs.has_optixdenoiser_gpu_devices()):
            raise RuntimeError(f'No GPU denoiser for {backend}')


    # Assembly calls read_factory_settings. Bind the new scene after lighting
    # setup but before saving, so the delivered .blend and its renders agree.
    @bpy.app.handlers.persistent
    def bind_device(_):
        settings = bpy.context.preferences.addons['cycles'].preferences
        settings.compute_device_type = backend
        for device in settings.get_devices_for_type(backend):
            device.use = device.type == backend and device.meets_driver_requirement
        cycles = bpy.context.scene.cycles
        cycles.device = 'GPU'
        cycles.denoising_use_gpu = True
        if not settings.has_oidn_gpu_devices() and settings.has_optixdenoiser_gpu_devices():
            cycles.denoiser = 'OPTIX'

    bpy.app.handlers.save_pre.append(bind_device)


def execute(action, request):
    if action == 'doctor':
        import addon_utils
        return {'version': bpy.app.version_string, 'gltf': addon_utils.check('io_scene_gltf2')[1],
                'autoexec': bpy.context.preferences.filepaths.use_scripts_auto_execute,
                'background': bpy.app.background}
    from nankai_studio.jobs import run
    return run(action, request)


if __name__ == '__main__':
    action, path, *options = sys.argv[sys.argv.index('--') + 1:]
    if action == 'export':
        _configure_export(options[options.index('--cycles-device') + 1] if '--cycles-device' in options else 'AUTO')
    payload = execute(action, json.loads(Path(path).read_text()))
    print('@@JSON@@' + json.dumps({'ok': True, 'pass': not payload.get('errors') and not payload.get('skipped'),
         'errors': payload.get('errors', []), 'skipped': payload.get('skipped', []),
         'warnings': payload.get('warnings', []), 'artifacts': payload}, ensure_ascii=False, allow_nan=False))
