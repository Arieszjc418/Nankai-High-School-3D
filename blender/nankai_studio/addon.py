"""The extension's project bridge and collection-level edit boundary."""
from array import array
import hashlib
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import bpy
from mathutils import Euler, Matrix, Vector
from mathutils.bvhtree import BVHTree

from . import builder

# Only the directory chosen explicitly this session can supply an interpreter.
# Never execute a path read from a .blend property.
project = None


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))


def host(root, *args, body=None):
    python = root / '.venv/bin/python'
    if not python.is_file() or not (root / 'src/campus_studio/cli.py').is_file():
        raise ValueError('请选择已运行 uv sync 的 Campus Studio 项目根目录')
    env = os.environ.copy()
    env.pop('PYTHONHOME', None)
    env['PYTHONPATH'] = str(root / 'src')
    process = subprocess.run([str(python), '-B', '-P', '-s', '-m', 'campus_studio.cli', *args],
                             input=encode(body) if body is not None else '', cwd=root, env=env,
                             capture_output=True, text=True, errors='replace')
    if not process.stdout.strip():
        raise ValueError(process.stderr[-1000:] or f'CLI exit {process.returncode}')
    result = json.loads(process.stdout)
    if process.returncode or not result['ok'] or result['pass'] is not True or result['skipped'] or result['errors']:
        raise ValueError('\n'.join(result['errors'] + result['skipped']) or result['log_tail'] or '检查未通过')
    return result


def file_digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inside(root, path):
    candidate = (root / path).resolve()
    if not candidate.is_relative_to(root) or '..' in Path(path).parts:
        raise ValueError('INVALID_PATH')
    return candidate


def write_native(group, item, verb):
    base = inside(project, '.build/editor')
    base.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='edit-', dir=base) as tmp:
        path = inside(Path(tmp), item.name + '.blend')
        # In a published scene the shared manifest Empty owns the top-level
        # transforms. It must not be serialized into an individual native source.
        parents = [(o, o.parent, o.matrix_parent_inverse.copy()) for o in group.all_objects if o.parent]
        try:
            for obj, _, _ in parents:
                obj.parent = None
            builder.write_collection(group, path)
        finally:
            for obj, parent, inverse in parents:
                obj.parent = parent
                obj.matrix_parent_inverse = inverse
        return host(project, 'editor', verb, '--asset', item.name, '--expected-digest', item.digest,
                    body={'stage': path.parent.name, 'sha256': file_digest(path)})


def _socket(socket):
    value = getattr(socket, 'default_value', None)
    return tuple(value) if hasattr(value, '__len__') and not isinstance(value, str) else value


def _shader(material):
    if material is None or not material.node_tree:
        raise ValueError('UNRESOLVED_EVIDENCE: material')
    tree = material.node_tree
    nodes = []
    for n in tree.nodes:
        image = getattr(n, 'image', None)
        texture = None
        if image:
            if not image.packed_file:
                raise ValueError('UNRESOLVED_EVIDENCE: unpacked texture')
            texture = (hashlib.sha256(image.packed_file.data).hexdigest(), image.colorspace_settings.name)
        nodes.append((n.type, n.mute, texture, tuple(_socket(s) for s in n.inputs),
                      getattr(n, 'space', ''), getattr(n, 'uv_map', ''), getattr(n, 'mode', '')))
    indices = {n: i for i, n in enumerate(tree.nodes)}
    links = sorted((indices[l.from_node], l.from_socket.identifier, indices[l.to_node], l.to_socket.identifier,
                    l.is_muted) for l in tree.links)
    return nodes, links


def _surface_matches(mesh, shape, params):
    vertices, faces = builder.geometry(shape, params)
    if len(vertices) == len(mesh.vertices) and len(faces) == len(mesh.polygons):
        if (all(v.co == Vector(x) for v, x in zip(mesh.vertices, vertices)) and
                all(tuple(p.vertices) == tuple(f) for p, f in zip(mesh.polygons, faces))):
            return True

    # A bounding box alone would let a blocked opening or an extra, interior
    # face bypass its claim. Allow retessellation, not a changed footprint.
    template = bpy.data.meshes.new('Claimed surface')
    try:
        template.from_pydata(vertices, [], faces)
        template.update()
        area = sum(p.area for p in template.polygons)
        if abs(area - sum(p.area for p in mesh.polygons)) > 1e-5 * max(1, area):
            return False
        for source, candidate in ((template, mesh), (mesh, template)):
            tree = BVHTree.FromPolygons([v.co for v in source.vertices],
                                        [t.vertices[:] for t in source.loop_triangles], all_triangles=True)
            if any(tree.find_nearest(v.co, 1e-5)[0] is None for v in candidate.vertices):
                return False
            for tri in candidate.loop_triangles:
                hit, normal, _, _ = tree.find_nearest(tri.center, 1e-5)
                if hit is None or normal.dot(tri.normal) < .99999:
                    return False
        return True
    finally:
        bpy.data.meshes.remove(template)


def validate_native(group, payload):
    """Run in the isolated build process, also for files not saved via the panel.

    Topology and UV refinements are allowed. The claimed assembly, surfaces,
    transforms, and finishes still come from the same accepted component records.
    """
    spec = payload['spec']
    parts = {p['id']: p for p in spec['components']}
    shaders = {}
    seen = {}
    for obj in group.all_objects:
        part = parts.pop(obj.get('component_id'), None)
        if (not part or obj.type != 'MESH' or obj.get('asset_id') != spec['id']
                or obj.get('role') != part['role'] or list(obj.get('claim_ids', [])) != part['claim_ids']
                or obj.parent or obj.animation_data or obj.constraints or obj.modifiers or obj.data.shape_keys
                or not obj.data.polygons or obj.library or obj.data.library):
            raise ValueError('UNRESOLVED_EVIDENCE: ' + obj.name)
        want = Euler(part['rotation']).to_matrix().to_4x4()
        want.translation = Vector(part['position'])
        if (any((a - b).length > 1e-5 for a, b in zip(want, obj.matrix_basis)) or
                not _surface_matches(obj.data, part['shape'], part['geometry'])):
            raise ValueError('UNRESOLVED_EVIDENCE: metric geometry ' + obj.name)
        if part['role'] != 'visual':
            continue
        mid = part['material_id']
        if len(obj.material_slots) != 1 or not obj.data.uv_layers:
            raise ValueError('UNRESOLVED_EVIDENCE: finish ' + obj.name)
        mat = obj.material_slots[0].material
        if mid not in shaders:
            template = builder.create_material(payload['materials'][mid], payload['textures'])
            shaders[mid] = _shader(template)
            bpy.data.materials.remove(template)
        if mat not in seen:
            seen[mat] = _shader(mat)
        if seen[mat] != shaders[mid]:
            raise ValueError('UNRESOLVED_EVIDENCE: finish ' + obj.name)
    if parts:
        raise ValueError('INVENTORY_MISMATCH: ' + ', '.join(parts))


def fingerprint(group):
    # Ignore Blender's name suffixes: comparison may involve a second, detached
    # copy of this collection loaded from a checked cache entry.
    h = hashlib.sha256()
    meshes, materials = {}, {}
    for obj in sorted(group.all_objects, key=lambda o: o.get('component_id', '')):
        if obj.type != 'MESH' or obj.modifiers or obj.animation_data or obj.constraints or obj.data.shape_keys:
            raise ValueError('请先应用修改器并保留静态构件网格')
        if obj.parent and (obj.parent.name != 'CampusRoot' or obj.parent.type != 'EMPTY'
                           or obj.parent.matrix_world @ obj.matrix_parent_inverse != Matrix.Identity(4)):
            raise ValueError('资产存在未保存的父级变换')
        h.update(repr((tuple(tuple(r) for r in obj.matrix_basis), obj.get('role'), obj.get('component_id'),
                       obj.get('asset_id'), list(obj.get('claim_ids', [])), obj.hide_render,
                       [c.get('category') for c in obj.users_collection])).encode())
        me = obj.data
        if me not in meshes:
            signature = hashlib.sha256()
            for data, key, code, width in ((me.vertices, 'co', 'f', 3), (me.edges, 'vertices', 'i', 2),
                                            (me.loops, 'vertex_index', 'i', 1), (me.polygons, 'loop_start', 'i', 1),
                                            (me.polygons, 'material_index', 'i', 1), (me.polygons, 'use_smooth', 'b', 1)):
                buf = array(code, [0]) * (width * len(data))
                data.foreach_get(key, buf)
                signature.update(buf)
            for layer in me.uv_layers:
                signature.update(layer.name.encode())
                buf = array('f', [0]) * (2 * len(layer.data))
                layer.data.foreach_get('uv', buf)
                signature.update(buf)
            meshes[me] = signature.digest()
        h.update(meshes[me])
        for slot in obj.material_slots:
            if slot.material not in materials:
                materials[slot.material] = hashlib.sha256(repr(_shader(slot.material)).encode()).digest()
            h.update(materials[slot.material])
    return h.hexdigest()


def collection(scene, aid):
    matches = [c for c in scene.collection.children_recursive if c.get('asset_id') == aid]
    if len(matches) > 1:
        raise ValueError('资产集合不唯一：' + aid)
    if matches:
        return matches[0]
    if aid in bpy.data.collections:
        raise ValueError('同名集合不属于当前项目：' + aid)
    return None


def clean_target(scene, item):
    group = collection(scene, item.name)
    if group is None:
        if item.baseline:
            raise ValueError('资产集合已移除，请先撤销或重新打开工程')
        return None
    baseline = item.baseline
    if not baseline:
        # A reopened file has no trusted edit baseline. Never assume the mesh
        # is pristine merely because this is the first time it was selected.
        result = host(project, 'build', '--asset', item.name, '--expected-digest', item.digest)
        staging = bpy.data.collections.new('Saved state')
        try:
            ref = builder.append_collection(inside(project, result['artifacts']['blend']), item.name, staging)
            baseline = fingerprint(ref)
        finally:
            _dispose(staging)
    if fingerprint(group) != baseline:
        raise ValueError('网格有未保存改动，请先撤销、转为原生资产或保存')
    if any(c.library or c.users != 1 for c in [group, *group.children_recursive]) or any(
            o.library or not o.is_editable or o.users != 1 for o in group.all_objects):
        raise ValueError('无法替换共享、链接或锁定的资产')
    return group


def _dispose(group):
    objects = list(group.all_objects)
    meshes = {o.data for o in objects if o.type == 'MESH'}
    materials = {m for me in meshes for m in me.materials if m}
    images = {n.image for m in materials if m.node_tree for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image}
    bpy.data.batch_remove([group, *group.children_recursive, *objects])
    for ids in (meshes, materials, images):
        for block in ids:
            if not block.users:
                bpy.data.batch_remove([block])


def replace(context, item, old, *, payload=None, blend=None):
    """Stage a detached candidate and do not touch the prior collection on failure."""
    staging = bpy.data.collections.new('Nankai staging')
    try:
        if blend is not None:
            new = builder.append_collection(blend, item.name, staging)
        else:
            new = builder.build_asset(payload['spec'], payload['materials'], staging, textures=payload['textures'])
        fingerprint(new)
        parent = builder.campus_parent(item.campus)
        parent.children.link(new)
        staging.children.unlink(new)
    finally:
        _dispose(staging)
    if old:
        _dispose(old)
    new.name = item.name
    for child in new.children:
        if 'category' in child:
            child.name = item.name + '/' + child['category']
    for obj in new.all_objects:
        obj.name = item.name + '/' + obj['component_id']
    context.view_layer.update()
    item.baseline = fingerprint(new)
    return new
