"""Independent miniature interchange lab. No campus files or reference media."""
from array import array
import json
from math import pi
from pathlib import Path
import struct

import bpy
from mathutils import Vector

from nankai_studio import builder, interchange


_PAINT = dict(id='paint', base_color=(.2, .5, .4), metallic=0., roughness=.7, alpha=1., uv_m=(1., 2.))


def _part(name, role, position, shape, **geometry):
    return dict(id=name, role=role, shape=shape, geometry=geometry, position=position, rotation=(0, 0, 0),
                material_id='paint' if role == 'visual' else 'aux', claim_ids=['lab-' + name])


def _asset(name, *components):
    spec = dict(id=name, campus='north', authoring='parametric', components=components)
    return builder.build_asset(spec, {'paint': _PAINT})


def _deck():
    return _asset('base', _part('slab', 'visual', (10, 6, .75), 'box', size=(8, 10, .25)),
                  _part('path', 'walkable', (10, 6, 1), 'polygon', outer=[(-4,-5), (4,-5), (4,5), (-4,5)]))


def _wide_indices(group, material):
    # Minimal independent triangles exceeding 65535 vertices in ONE primitive.
    count = 21846
    verts = [((i % 150 + x) / 16, (i // 150 + y) / 16, 0.) for i in range(count)
             for x, y in ((0, 0), (.5, 0), (0, .5))]
    mesh = bpy.data.meshes.new('tiles')
    mesh.from_pydata(verts, [], [(i, i+1, i+2) for i in range(0, len(verts), 3)])
    mesh.update()
    mesh.materials.append(material)
    mesh.uv_layers.new().data.foreach_set('uv', array('f', [0, 0, 1, 0, 0, 1]) * count)
    obj = bpy.data.objects.new('tiles', mesh)
    obj['asset_id'], obj['component_id'], obj['role'], obj['claim_ids'] = 'base', 'tiles', 'visual', ['lab-tiles']
    group.children['base/Visual'].objects.link(obj)
    obj.location = (-12, 0, 0)


def _scene():
    deck = _deck()
    panel = dict(width=2.5, depth=.2, height=2., openings=[(.5, .25, 1., 1.)])
    frame = _asset('frame', _part('left', 'visual', (.5, 1, 0), 'facade', **panel),
                   _part('right', 'visual', (.5, -1, 0), 'facade', **panel),
                   _part('guard', 'collision', (0, 0, 0), 'box', size=(6, 2, 3)),
                   _part('private-study', 'reference', (0, 0, 0), 'box', size=(3, 3, 3)))
    pivot = bpy.data.objects.new('Pivot', None)
    frame.objects.link(pivot)
    pivot.location, pivot.rotation_euler.z = (10, 6, 1), pi / 2
    for obj in frame.all_objects:
        if obj.type == 'MESH':
            obj.parent = pivot
    mesh = frame.all_objects['frame/left'].data
    mesh.materials.append(builder.create_material(dict(_PAINT, id='trim', base_color=(.8, .3, .1)), {}))
    mesh.polygons[0].material_index = 1
    _wide_indices(deck, deck.all_objects['base/slab'].data.materials[0])
    # Deliberately make the proxies visible, selected, and children of an exported transform.
    for category in ('Collision', 'Reference'):
        frame.children['frame/' + category].hide_viewport = False
    reference = frame.all_objects['frame/private-study']
    reference['source'] = 'private-study.png'
    mat = builder.create_material(dict(_PAINT, id='private-study'), {})
    image = bpy.data.images.new('private-study.png', 4, 4)
    image.pack()
    texture = mat.node_tree.nodes.new('ShaderNodeTexImage')
    texture.image = image
    shader = next(n for n in mat.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    mat.node_tree.links.new(texture.outputs['Color'], shader.inputs['Base Color'])
    reference.data.materials.append(mat)
    _asset('draft', _part('unapproved', 'visual', (40, 0, 0), 'box', size=(1, 1, 1)))
    guard = frame.all_objects['frame/guard']
    bpy.context.view_layer.update()
    reference.select_set(True)
    guard.select_set(True)
    bpy.context.view_layer.objects.active = guard
    groups = [deck, frame]
    manifest = dict(schema_version=1, frame=dict(crs='EPSG:32650', origin_lonlat=[0, 0], origin='lab',
                                                blender='E,N,H', gltf='E,H,-N', unit='m'),
                    assets=[dict(id=aid, name=aid, kind='lab', campus='north', status='complete', count=2,
                                 claim_ids=[cid for o in builder.visuals(group) for cid in o['claim_ids']], missing=[])
                            for aid, group in zip(('base', 'frame'), groups)],
                    views=[dict(id='lab', name='试验机位', asset_id='frame', photo_id=None,
                                position=[10, 2, 4], target=[10, 2, -6], width=640, height=360,
                                rotation=[[1,0,0], [0,1,0], [0,0,1]], ortho_scale=None,
                                intrinsics=[[525,0,305], [0,525,169], [0,0,1]])],
                    navigation={'surfaces': [s for g in groups for s in builder.surfaces(g)]},
                    map=[], routes=[], media=[], unavailable={}, notice='synthetic', attribution='lab')
    return groups, manifest


def _inspect(path, manifest):
    # Inspect metadata only. Blender's standard importer checks the actual buffers.
    with path.open('rb') as stream:
        _, _, _, size, kind = struct.unpack('<4s4I', stream.read(20))
        assert kind == 0x4E4F534A
        raw = stream.read(size)
    doc = json.loads(raw)
    assert b'private-study' not in raw and not doc.get('images')
    root, = [n for n in doc['nodes'] if 'campus_manifest' in n.get('extras', {})]
    assert root['name'] == 'CampusRoot' and json.loads(root['extras']['campus_manifest']) == manifest
    nodes = [n for n in doc['nodes'] if 'mesh' in n]
    assert len(nodes) == 4 and all(n['extras']['role'] == 'visual' for n in nodes)
    meshes = {n['extras']['asset_id'] + '/' + n['extras']['component_id']: n['mesh'] for n in nodes}
    assert meshes.keys() == {'base/slab', 'base/tiles', 'frame/left', 'frame/right'}
    assert meshes['frame/left'] == meshes['frame/right']
    pivot, = [n for n in doc['nodes'] if n.get('name') == 'Pivot']
    assert pivot['translation'] == [10, 1, -6] and len(pivot['children']) == 2
    assert abs(pivot['rotation'][1] * pivot['rotation'][3] - .5) < 1e-6
    for i in pivot['children']:
        node = doc['nodes'][i]
        z = {'left': -1, 'right': 1}[node['extras']['component_id']]
        assert (Vector(node['translation']) - Vector((.5, 0, z))).length < 1e-6
    panels = doc['meshes'][meshes['frame/left']]['primitives']
    assert len(panels) == 2 and len({p['material'] for p in panels}) == 2
    for p in panels:
        assert doc['accessors'][p['indices']]['componentType'] == 5123
    tiles, = doc['meshes'][meshes['base/tiles']]['primitives']
    index = doc['accessors'][tiles['indices']]
    assert index['componentType'] == 5125 and index['count'] == 65538
    return {'meshes': len(doc['meshes']), 'panel_primitives': len(panels), 'wide_indices': index['count'],
            'views': len(manifest['views']), 'surfaces': len(manifest['navigation']['surfaces'])}


def _cache_case(folder):
    # Local caches intentionally have no CampusRoot. Only the delivered navigation
    # surface is wrong, so checking the source collection would falsely pass.
    builder.empty_scene()
    deck = _deck()
    glb, blend = folder / 'cache.glb', folder / 'cache.blend'
    mesh = deck.all_objects['base/slab'].data
    mesh['unpublished'] = 'private-study.png'
    try:
        interchange.export(glb, [deck], {'schema_version': 1})
    except ValueError as error:
        assert 'non-public extras' in str(error), error
    else:
        raise AssertionError('published private mesh metadata')
    del mesh['unpublished']
    assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
    surfaces = builder.surfaces(deck)
    positions = surfaces[0]['positions']
    positions[1::3] = [1.25] * 4
    interchange.export(glb, [deck], dict(schema_version=1, asset_id='base', navigation={'surfaces': surfaces}))
    contact = dict(part_id='base/slab', support_id='base/path', sample_points_local=[[0, 0, .25]], tolerance_m=.002)
    result = interchange.roundtrip(blend, glb, [contact])
    assert not result['pass'] and len(result['errors']) == 1 and 'penetration' in result['errors'][0], result
    distance = result['contacts']['samples'][0]['penetration_m']
    assert abs(distance - .25) < 1e-5
    return distance


def run(folder: Path, resolution: int) -> dict:
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    builder.empty_scene()
    try:
        glb, blend = folder / 'lab.glb', folder / 'lab.blend'
        groups, manifest = _scene()
        interchange.export(glb, groups, manifest)
        metrics = _inspect(glb, manifest)
        assert bpy.ops.wm.save_as_mainfile(filepath=str(blend)) == {'FINISHED'}
        contacts = [dict(part_id='frame/' + part, support_id='base/' + support,
                         sample_points_local=[[.1, .1, 0]], tolerance_m=.002)
                    for part, support in [('left', 'slab'), ('right', 'path')]]
        result = interchange.roundtrip(blend, glb, contacts)
        assert result['pass'] and not result['errors'] and result['components'] == 4, result
        assert len(result['contacts']['samples']) == 2
        objects = interchange.visual_map()
        left, right = objects['frame/left'], objects['frame/right']
        assert left.data == right.data and (left.matrix_world.translation - Vector((9, 6.5, 1))).length < 1e-5
        assert not left.ray_cast((1, -1, .75), (0, 1, 0))[0]
        assert left.ray_cast((.1, -1, .75), (0, 1, 0))[0]
        return result | metrics | {'detected_penetration_m': _cache_case(folder)}
    finally:
        builder.empty_scene()
