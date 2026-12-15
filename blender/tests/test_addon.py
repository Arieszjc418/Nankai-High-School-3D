"""Run under campus verify fixtures. Never installs an extension or opens a UI."""
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import tomllib
import zipfile

import bmesh
import bpy
from nankai_studio import builder
from nankai_studio.interchange import skill

ROOT = Path(__file__).resolve().parents[2]


def _hash(path):
    with path.open('rb') as src:
        return hashlib.file_digest(src, 'sha256').hexdigest()


def _package(tmp, dest):
    source = ROOT / 'blender/nankai_studio'
    command = [bpy.app.binary_path, '--background', '--factory-startup', '--disable-autoexec', '--command', 'extension']
    for args in (['validate', str(source)], ['build', '--source-dir', str(source), '--output-dir', str(tmp)]):
        done = subprocess.run([*command, *args], capture_output=True, text=True)
        if done.returncode:
            raise RuntimeError((done.stdout + done.stderr)[-1600:])
    archive, = tmp.glob('*.zip')
    with zipfile.ZipFile(archive) as bundle:
        manifest = tomllib.loads(bundle.read('blender_manifest.toml').decode())
        assert manifest['id'] == 'nankai_studio' and set(manifest['permissions']) == {'files'}
        for member in bundle.namelist():
            if member.endswith('.py'):
                compile(bundle.read(member), member, 'exec')
        bundle.extractall(dest)
    return archive


def _project(root):
    # core.ROOT is derived from the module's real path. Copy the small Python
    # package, not the studio data, and run the extracted builder in this tree.
    shutil.copytree(ROOT / 'src/campus_studio', root / 'src/campus_studio', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(ROOT / 'blender/entry.py', root / 'blender/entry.py')
    (root / '.venv').symlink_to(ROOT / '.venv', target_is_directory=True)
    (root / '.omp').mkdir()
    (root / '.omp/skills').symlink_to(ROOT / '.omp/skills', target_is_directory=True)
    studio = root / 'studio'

    def put(path, data):
        path = studio / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data))

    put('project.json', {'campus_identity': 'synthetic', 'observations_through': '2026-01-01'})
    put('inventory.json', {'sample': ['sample', 'fixture'], 'neighbor': ['neighbor', 'fixture']})
    image = studio / 'references/raw/card.png'
    image.parent.mkdir(parents=True)
    card = bpy.data.images.new('Laboratory card', width=8, height=4)
    card.generated_color = (0.5, 0.2, 0.1, 1.)
    card.filepath_raw = str(image)
    card.file_format = 'PNG'
    card.save()
    bpy.data.images.remove(card)
    source = dict(id='card', title='Fixture calibration card', publisher='lab', kind='photo', license='fixture',
                  captured_at=None, published_at=None, accessed_at='2026-01-01', local_origin='card.png',
                  path=str(image.relative_to(root)), campus_identity='synthetic', sha256=_hash(image),
                  media_type='image/png', redistribution='reference_only')
    put('references/index.json', {'schema_version': 1, 'sources': [source]})
    put('survey/card.json', {'sha256': source['sha256'], 'controls': [{'set': 'holdout', 'node': 4, 'px': [6, 1]}]})
    for asset, x in [('sample', 0), ('neighbor', 7)]:
        material = asset + '-paint'
        color = [0.5, 0.2, 0.1]
        put(f'materials/{material}.json', dict(id=material, surface='lab', claim_ids=['paint'], base_color=color,
                                               roughness=.8, uv_m=[1, 1], approximation='lab', license='fixture'))
        # A two-stop laboratory assembly, with an independently licensed finish.
        basis = dict(asset_id=asset, method='observed', source_ids=['card'], status='accepted',
                     locator='synthetic stops 1 and 2', uncertainty='exact lab values')
        body = dict(shape='box', geometry={'size': [1, 2, 1]}, position=[x, 0, 0], rotation=[0, 0, 0],
                    material_id=material, role='visual')
        claims = [dict(**basis, claim_id='paint', field='finish.' + material, value=color, unit='sRGB')]
        for height, key in [(1, 'low'), (2, 'high')]:
            claims.append(dict(**basis, claim_id=key, field='geometry.block', unit='m,rad',
                               value=body | {'geometry': {'size': [1, 2, height]}}))
        put(f'evidence/{asset}.json', dict(asset_id=asset, claims=claims, missing=[], next_source='lab'))
        put(f'assets/{asset}.json', dict(id=asset, name=asset, campus='link', kind='fixture', frame='E,N,H',
                                        components=[dict(**body, id='block', claim_ids=['low', 'paint'])],
                                        claim_ids=['low', 'high', 'paint'], authoring='parametric', contacts=[]))


def _exercise(root):
    api = bpy.ops.nankai_studio
    context = bpy.context

    def settings():
        return context.scene.nankai_studio

    def item():
        return settings().assets['sample']

    def part():
        return item().parts['block']

    def obj():
        return bpy.data.objects['sample/block']

    def check(operation, error=None, **kwargs):
        result = operation(**kwargs)
        expected = {'CANCELLED'} if error else {'FINISHED'}
        if result != expected or (error and error not in settings().error):
            raise AssertionError(f'{operation.idname()} {result}: {settings().error}')

    check(api.load_project, directory=str(root))
    assert set(settings().assets.keys()) == {'neighbor', 'sample'}
    for asset in ('neighbor', 'sample'):
        check(api.select_asset, asset_id=asset)
        check(api.rebuild_asset)
    neighbor = root / 'studio/assets/neighbor.json'
    sample = root / 'studio/assets/sample.json'
    before = _hash(sample)
    other = _hash(neighbor), builder.asset_fingerprint(bpy.data.collections['neighbor'])
    # A new session may already hold a project collection. Reattach using a
    # verified snapshot, not an assumption that the current mesh is pristine.
    check(api.load_project, directory=str(root))
    check(api.select_asset, asset_id='sample')
    check(api.rebuild_asset)
    check(api.show_reference)
    assert json.loads(item().images[0].controls)[0]['px'] == [6, 1]
    assert any(im.size[:] == (8, 4) and not im.packed_file for im in bpy.data.images)
    draft = json.loads(part().text)
    draft['geometry']['size'][2] = 3
    part().text = json.dumps(draft)
    check(api.apply_parameters, 'UNRESOLVED_EVIDENCE')
    assert obj().dimensions.z == 1 and not item().pending and _hash(sample) == before
    draft['geometry']['size'][2] = 2
    draft['claim_ids'][0] = 'high'
    part().text = json.dumps(draft)
    stack = bpy.ops.ed.undo_push.poll()
    if stack:
        assert bpy.ops.ed.undo_push(message='Before campus edit') == {'FINISHED'}
    check(api.apply_parameters)
    assert obj().dimensions.z == 2 and item().pending and _hash(sample) == before
    if stack:
        assert bpy.ops.ed.undo_push(message='After campus edit') == {'FINISHED'}
    undo = 'unavailable: background undo poll'
    if stack and bpy.ops.ed.undo.poll():
        assert bpy.ops.ed.undo() == {'FINISHED'}
        assert obj().dimensions.z == 1 and not item().pending
        assert bpy.ops.ed.redo() == {'FINISHED'}
        assert obj().dimensions.z == 2 and item().pending
        undo = 'undo + redo'
    check(api.rebuild_asset, '草稿')
    check(api.load_project, directory=str(root))
    assert item().pending and obj().dimensions.z == 2
    check(api.run_review)
    assert item().digest in item().review and (root / item().artifact / 'neutral.png').is_file()
    evidence = root / 'studio/evidence/sample.json'
    original = evidence.read_bytes()
    evidence.write_text(json.dumps(json.loads(original) | {'next_source': 'changed by collaborator'}))
    check(api.save_asset, 'STALE_INPUT')
    assert _hash(sample) == before
    evidence.write_bytes(original)
    check(api.save_asset)
    assert json.loads(sample.read_text())['components'][0]['geometry']['size'][2] == 2

    # A topology-only edit is valid in authored mode, not as an untracked
    # parametric change. It must survive both the promotion and the next save.
    bm = bmesh.new()
    bm.from_mesh(obj().data)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bm.to_mesh(obj().data)
    bm.free()
    obj().data.update()
    check(api.rebuild_asset, '网格')
    assert len(obj().data.polygons) == 12
    check(api.promote_authored)
    path = root / 'assets/authored/sample.blend'
    assert path.is_file() and json.loads(sample.read_text())['authoring'] == 'authored'
    check(api.rebuild_asset)
    assert len(obj().data.polygons) == 12
    native_hash = _hash(path)
    obj().location.x += 1
    check(api.save_asset, 'UNRESOLVED_EVIDENCE')
    assert _hash(path) == native_hash
    obj().location.x -= 1
    bm = bmesh.new()
    bm.from_mesh(obj().data)
    bmesh.ops.poke(bm, faces=[next(iter(bm.faces))])
    bm.to_mesh(obj().data)
    bm.free()
    obj().data.update()
    check(api.save_asset)
    check(api.rebuild_asset)
    assert len(obj().data.vertices) == 9 and _hash(path) != native_hash
    # Keep the bounds, claim tags and triangle count. A depressed face centre
    # still changes the documented surface and may not replace the source.
    native_hash = _hash(path)
    center = obj().data.vertices[-1]
    center.co -= center.normal * .1
    obj().data.update()
    check(api.save_asset, 'UNRESOLVED_EVIDENCE')
    assert _hash(path) == native_hash
    assert (_hash(neighbor), builder.asset_fingerprint(bpy.data.collections['neighbor'])) == other
    assert not list((root / '.build/editor').iterdir())
    return undo


def run(folder: Path, resolution: int) -> dict:
    if not bpy.app.background:
        raise RuntimeError('Dedicated background process required')
    builder.empty_scene()
    output = ROOT / '.build/addon'
    output.mkdir(parents=True, exist_ok=True)
    checker = skill('addon-development', 'check_addon')
    with TemporaryDirectory(dir=folder) as tmp:
        root = Path(tmp)
        package = root / 'blender/nankai_studio'
        archive = _package(root, package)
        _project(root)
        before = checker._snapshot()
        files = {p: p.stat().st_mtime_ns for p in root.rglob('*') if p.is_file()}
        scene = bpy.context.scene
        name = 'packaged_nankai_studio'
        spec = importlib.util.spec_from_file_location(name, package / '__init__.py')
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        cache = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec.loader.exec_module(module)
            for _ in range(2):
                module.register()
                assert hasattr(bpy.types.Scene, 'nankai_studio')
                module.unregister()
                assert checker._snapshot() == before
                assert bpy.context.scene == scene and not scene.objects and not scene.keys()
                assert files == {p: p.stat().st_mtime_ns for p in root.rglob('*') if p.is_file()}
            module.register()
            try:
                undo = _exercise(root)
            finally:
                module.unregister()
        finally:
            sys.dont_write_bytecode = cache
            for key in list(sys.modules):
                if key == name or key.startswith(name + '.'):
                    del sys.modules[key]
        dest = output / archive.name
        archive.replace(dest)
        return {'pass': True, 'registration_cycles': 2, 'blender': bpy.app.version_string,
                'archive': str(dest.relative_to(ROOT)), 'sha256': _hash(dest), 'undo': undo,
                'ui_verified': False, 'native_vertices': len(bpy.data.objects['sample/block'].data.vertices)}
