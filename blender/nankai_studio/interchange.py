"""Static, metre-based campus exports and disposable Blender importer checks."""
from array import array
from hashlib import sha256
import json
from math import isclose
from mmap import mmap
from pathlib import Path
import struct
import sys

import bpy
import numpy as np

from .builder import visuals
from .supports import check_supports


def skill(name, module):
    folder = Path(__file__).resolve().parents[2] / '.omp' / 'skills' / ('blender-' + name) / 'scripts'
    paths = sys.path[:]
    sys.path.insert(0, str(folder))
    try:
        return __import__(module)
    finally:
        # The bundled scripts also prepend their own directory to import _bpyx.
        sys.path[:] = paths


def _component(obj):
    return obj['asset_id'] + '/' + obj['component_id']


def _public_extras(scene, members):
    # export_extras also serializes arbitrary custom properties on datablocks.
    # Never send a private source locator or a draft record to the exporter.
    public = {'asset_id', 'component_id', 'role', 'claim_ids'}
    blocks = {scene}
    for obj in members:
        if set(obj.keys()) - public or obj.get('role', 'visual') != 'visual':
            raise ValueError('non-public extras: ' + obj.name)
        if obj.type == 'MESH':
            blocks.add(obj.data)
            blocks.update(slot.material for slot in obj.material_slots if slot.material)
    for block in blocks:
        if block.keys():
            raise ValueError('non-public extras: ' + block.name)


def _complete_tangents(raw):
    """Resolve Mikk corners whose acute angle rounded to zero in float32.

    Work on the actual indexed UV seams. At those corners only, solve dP/du
    in float64 across incident triangles and keep Blender's handedness.
    """
    size=struct.unpack_from('<I',raw,12)[0]
    doc=json.loads(raw[20:20+size])
    def attr(index):
        a=doc['accessors'][index]
        v=doc['bufferViews'][a['bufferView']]
        channels={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
        dtype=np.dtype({5121:'u1',5123:'<u2',5125:'<u4',5126:'<f4'}[a['componentType']])
        offset=28+size+v.get('byteOffset',0)+a.get('byteOffset',0)
        stride=v.get('byteStride',channels*dtype.itemsize)
        return np.ndarray((a['count'],channels),dtype,raw,offset,(stride,dtype.itemsize))

    for mesh in doc['meshes']:
        for prim in mesh['primitives']:
            attrs=prim['attributes']
            if 'TANGENT' not in attrs:continue
            t=attr(attrs['TANGENT'])[:,:3]
            missing=np.flatnonzero(np.einsum('ij,ij->i',t,t)==0)
            if not missing.size:continue
            faces=attr(prim['indices']).reshape(-1,3)
            p,uv,n=(attr(attrs[k]) for k in ('POSITION','TEXCOORD_0','NORMAL'))
            for i in missing:
                incident=faces[(faces==i).any(axis=1)]
                xyz=p[incident].astype('d')
                st=uv[incident].astype('d')
                delta=st[:,1:]-st[:,:1]
                du=np.linalg.solve(delta,xyz[:,1:]-xyz[:,:1])[:,0]
                tangent=np.average(du,axis=0,weights=np.abs(np.linalg.det(delta)))
                tangent-=n[i]*np.dot(n[i],tangent)
                length=np.linalg.norm(tangent)
                if not length>0:raise ValueError(f'{mesh["name"]}: undefined UV basis at {i}')
                t[i]=tangent/length


def export(glb: Path, collections: list, manifest: dict):
    export_asset = skill('export-pipelines', 'export_asset')
    scene = bpy.context.scene
    if 'CampusRoot' in bpy.data.objects or any('campus_manifest' in o for o in scene.objects):
        raise ValueError('duplicate CampusRoot')
    payload = json.dumps(manifest, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    members = set()
    tops = set()
    ids = set()
    apply = False
    for col in collections:
        for obj in visuals(col):
            key = _component(obj)
            if key in ids or not obj.get('claim_ids'):
                raise ValueError('duplicate or unclaimed component: ' + key)
            if any(c.get('category') in ('Reference', 'Collision', 'Source') for c in obj.users_collection):
                raise ValueError('non-visual collection: ' + key)
            ids.add(key)
            members.add(obj)
            apply |= bool(obj.modifiers)
            top = obj
            while top.parent:
                top = top.parent
                if top.type != 'EMPTY' or top.instance_type != 'NONE' or top.data is not None:
                    raise ValueError('expected a transform-only parent: ' + top.name)
                members.add(top)
            tops.add(top)
    if not ids:
        raise ValueError('no visual components')
    _public_extras(scene, members)
    root = bpy.data.objects.new('CampusRoot', None)
    scene.collection.objects.link(root)
    root['campus_manifest'] = payload
    scope = bpy.data.collections.new('CampusExport')
    scene.collection.children.link(scope)
    try:
        scope.objects.link(root)
        for obj in sorted(members, key=lambda o: o.name):
            scope.objects.link(obj)
        for top in tops:
            top.parent = root
        bpy.context.view_layer.update()
        result = export_asset.run(preset='gltf', collection=scope.name, out=str(glb), no_anim=True,
                                  set=['export_extras=true', 'export_tangents=true', f'export_apply={apply}'])
        if not result['ok'] or result['warnings'] or not glb.is_file():
            raise ValueError(result)
        with glb.open('r+b') as stream, mmap(stream.fileno(),0) as raw:
            _complete_tangents(raw)
        return result
    finally:
        bpy.data.collections.remove(scope)


def visual_map(root=None):
    by_id = {}
    for obj in root.children_recursive if root else bpy.context.scene.objects:
        if obj.type != 'MESH' or obj.get('role') != 'visual':
            continue
        key = _component(obj)
        if key in by_id:
            raise ValueError('duplicate component: ' + key)
        by_id[key] = obj
    return by_id


def _texture(image, cache):
    if image not in cache:
        pixels = array('f', [0]) * len(image.pixels)
        image.pixels.foreach_get(pixels)
        cache[image] = tuple(image.size), image.colorspace_settings.name, sha256(pixels).digest()
    return cache[image]


def signature(obj, textures):
    """Preserve winding, openings and UV seams despite primitive splits and reindexing."""
    mesh = obj.data
    slots = [slot.material for slot in obj.material_slots]
    # A packed ORM may be restored as two nodes sampling the same image.
    images = {(mat.name, _texture(node.image, textures))
              for mat in slots if mat and mat.node_tree for node in mat.node_tree.nodes
              if node.type == 'TEX_IMAGE' and node.image}
    if not mesh.uv_layers:
        raise ValueError('missing UV: ' + obj.name)
    uv = mesh.uv_layers[0].data
    points = [tuple(v.co) for v in mesh.vertices]
    faces = []
    for tri in mesh.loop_triangles:
        corners = [points[i] for i in tri.vertices]
        start = corners.index(min(corners))
        loops = tri.loops[:]
        faces.append((slots[tri.material_index].name, corners[start:] + corners[:start],
                      tuple(c for k in loops[start:] + loops[:start] for c in uv[k].uv)))
    faces.sort()
    return images, faces


def _snapshot(objects):
    graph = bpy.context.evaluated_depsgraph_get()
    meshes, textures = {}, {}
    result = {}
    for key, obj in objects.items():
        ev = obj.evaluated_get(graph)
        mesh = ev.data, tuple(slot.material for slot in ev.material_slots)
        if mesh not in meshes:
            meshes[mesh] = signature(ev, textures)
        result[key] = ev.matrix_world.copy(), tuple(obj.get('claim_ids', ())), meshes[mesh]
    return result


def _compare(key, old, obj, errors, textures):
    world, claims, (images, faces) = old
    if tuple(obj.get('claim_ids', ())) != claims:
        errors.append(key + ': claim_ids mismatch')
    if not obj.data.uv_layers or not obj.material_slots or any(not slot.material for slot in obj.material_slots):
        errors.append(key + ': missing UV or material')
        return 0.
    imported_images, imported_faces = signature(obj, textures)
    if images != imported_images:
        errors.append(key + ': texture mismatch')
    if len(faces) != len(imported_faces):
        errors.append(key + ': triangle count mismatch')
    for a, b in zip(faces, imported_faces):
        if a[0] != b[0] or a[1] != b[1]:
            errors.append(key + ': triangle geometry, winding or material mismatch')
            break
        # glTF stores 1-v as float32; converting back can round low bits.
        if not all(isclose(x, y, rel_tol=2e-7, abs_tol=1e-6) for x, y in zip(a[2], b[2])):
            errors.append(key + ': UV mismatch')
            break
    # Local corners above match point-for-point, so test actual world placement
    # per component, not just extents or the nearest point on any instance.
    transform = obj.matrix_world
    return max(((world @ v.co - transform @ v.co).length for v in obj.data.vertices), default=0.)


def _contacts(contacts, objects, surfaces):
    """Rehydrate only requested non-rendered supports from the delivered glTF frame."""
    needed = {c['support_id'] for c in contacts} - objects.keys()
    if not needed:
        return check_supports(contacts, objects)
    temporary = {}
    try:
        for surface in surfaces:
            key = _component(surface)
            if key not in needed:
                continue
            if key in temporary:
                raise ValueError('duplicate navigation support: ' + key)
            points = iter(surface['positions'])
            indices = iter(surface['indices'])
            mesh = bpy.data.meshes.new(key)
            obj = bpy.data.objects.new(key, mesh)
            temporary[key] = obj
            mesh.from_pydata([(e, -s, h) for e, h, s in zip(points, points, points, strict=True)], [],
                             list(zip(indices, indices, indices, strict=True)))
            mesh.update()
            bpy.context.scene.collection.objects.link(obj)
        bpy.context.view_layer.update()
        return check_supports(contacts, objects | temporary)
    finally:
        for obj in temporary.values():
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)


def roundtrip(blend: Path, glb: Path, contacts: list[dict]):
    if not bpy.app.background:
        raise RuntimeError('roundtrip replaces the open file; use disposable Blender')
    if bpy.ops.wm.open_mainfile(filepath=str(blend.resolve()), load_ui=False, use_scripts=False) != {'FINISHED'}:
        raise RuntimeError('cannot open source blend')
    bpy.context.view_layer.update()
    source_root = bpy.context.scene.objects.get('CampusRoot')
    before = visual_map(source_root)
    expected = _snapshot(before)
    manifest = source_root['campus_manifest'] if source_root else None
    require = ['uv', 'materials']
    if any(images for _, _, (images, _) in expected.values()):
        require.append('textures')
    check = skill('interchange-qa', 'check_export').run(
        file=str(glb.resolve()), source_objects=[o.name for o in before.values()], require=require)
    # check_export reset Blender and imported the GLB. Only plain values from
    # the source snapshot survive; never dereference the old bpy objects.
    errors = list(check['errors'])
    after = visual_map()
    if expected.keys() != after.keys():
        errors.append('component mismatch: ' + str(sorted(expected.keys() ^ after.keys())))
    if check['imported']['meshes'] != len(after):
        errors.append('unexpected non-visual mesh')
    roots = [o for o in bpy.context.scene.objects if 'campus_manifest' in o]
    surfaces = []
    if len(roots) != 1 or roots[0].name != 'CampusRoot' or roots[0].type != 'EMPTY':
        errors.append('missing or ambiguous CampusRoot')
    else:
        root = roots[0]
        payload = root['campus_manifest']
        doc = json.loads(payload)
        surfaces = doc.get('navigation', {}).get('surfaces')
        if manifest is not None:
            if payload != manifest:
                errors.append('root manifest mismatch')
        elif ({key.split('/')[0] for key in expected} != {doc.get('asset_id')} or not isinstance(surfaces, list)):
            errors.append('cached asset identity or navigation missing')
        if not set(after.values()).issubset(root.children_recursive):
            errors.append('visual outside CampusRoot')
    max_gap = 0.
    textures = {}
    for key in expected.keys() & after.keys():
        gap = _compare(key, expected[key], after[key], errors, textures)
        max_gap = max(max_gap, gap)
        if gap > .0005:
            errors.append(f'{key}: vertex gap {gap} m')
    count = len(after)
    support = _contacts(contacts, after, surfaces or [])
    errors.extend(support['errors'])
    return {'pass': check['pass'] and not errors, 'errors': errors, 'imported': check['imported'],
            'max_gap_m': max_gap, 'components': count, 'contacts': support}
