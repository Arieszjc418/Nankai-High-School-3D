"""Synthetic two-panel material test, independent of any campus data or images."""
import json
from math import isclose, pi
from pathlib import Path
import struct
import zlib

import bpy

from nankai_studio import builder, interchange
from nankai_studio.materials import create_material


# IEC sRGB (0.02, 0.5, 0.75) exercises both branches of the transfer function.
WALL_LINEAR = (.001547988, .21404114, .52252155)
ORM = (59, 168, 26)


def _textures(folder):
    # Write known *encoded* channel values without Blender's color transforms.
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    def png(name, channels, pixel):
        header = struct.pack('>IIBBBBB', 16, 16, 8, 6 if channels == 4 else 2, 0, 0, 0)
        rows = b''.join(b'\0' + b''.join(bytes(pixel(x, y)) for x in range(16)) for y in range(16))
        path = folder / (name + '.png')
        path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header) +
                         chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))
        return path

    return {
        'color': png('color', 4, lambda x, y: (176, 128, 70, 64 if y < 8 else 255)),
        'normal': png('normal', 3, lambda x, y: (128, 204 if x < 8 else 51, 230)),
        'orm': png('orm', 3, lambda x, y: ORM),
    }


def _panels(folder):
    # Two adjacent 1 x 2 m faces sharing a seam, one UV tile per face.
    wall = dict(id='wall', base_color=(.02, .5, .75), alpha=1., metallic=0., roughness=.7, uv_m=(1., 2.))
    tile = dict(wall, id='tile', base_color=(1., 1., 1.), albedo='color', normal='normal',
                orm='orm', use_alpha=True)
    component = dict(id='panels', role='visual', shape='mesh', material_id='wall',
                     geometry=dict(vertices=[(x, y, 0) for x in (-1, 0, 1) for y in (0, 2)],
                                   faces=[[0, 2, 3, 1], [2, 4, 5, 3]]),
                     position=(0, 0, 0), rotation=(0, 0, 0), claim_ids=['synthetic'])
    spec = dict(id='pbr-lab', campus='north', authoring='parametric', components=[component])
    collection = builder.build_asset(spec, {'wall': wall})
    mesh = builder.visuals(collection)[0].data
    mesh.materials.append(create_material(tile, _textures(folder)))
    mesh.polygons[1].material_index = 1
    return collection


def _near(actual, expected):
    assert len(actual) == len(expected) and all(isclose(a, e, abs_tol=1e-6)
                                                for a, e in zip(actual, expected)), (actual, expected)


def _check_mesh(mesh):
    uv = mesh.uv_layers.active.data
    for face in mesh.polygons:
        assert mesh.materials[face.material_index].name == ('wall' if face.center.x < 0 else 'tile')
        for index in face.loop_indices:
            point = mesh.vertices[mesh.loops[index].vertex_index].co
            _near(uv[index].uv, (point.x, point.y / 2))

    def shader(name):
        nodes = mesh.materials[name].node_tree.nodes
        output = next(n for n in nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output)
        node = output.inputs['Surface'].links[0].from_node
        assert node.type == 'BSDF_PRINCIPLED'
        return node

    wall = shader('wall')
    assert not wall.inputs['Emission Strength'].is_linked
    assert wall.inputs['Emission Strength'].default_value == 0
    color = wall.inputs['Base Color'].default_value[:3]
    _near(color, WALL_LINEAR)
    assert wall.inputs['Metallic'].default_value == 0
    tile = shader('tile')
    base = tile.inputs['Base Color'].links[0].from_node
    assert base.image.colorspace_settings.name == 'sRGB'
    assert tile.inputs['Alpha'].links[0].from_socket == base.outputs['Alpha']
    normal = tile.inputs['Normal'].links[0].from_node
    assert normal.type == 'NORMAL_MAP' and normal.space == 'TANGENT'
    normal_image = normal.inputs['Color'].links[0].from_node.image
    assert normal_image.colorspace_settings.name == 'Non-Color'
    split = tile.inputs['Roughness'].links[0].from_node
    assert tile.inputs['Roughness'].links[0].from_socket == split.outputs['Green']
    assert tile.inputs['Metallic'].links[0].from_socket == split.outputs['Blue']
    ao = next(n for n in tile.id_data.nodes if n.type == 'GROUP' and 'Occlusion' in n.inputs)
    # Importer may split occlusion independently, but must reuse the ORM image.
    red = ao.inputs['Occlusion'].links[0]
    assert red.from_socket == red.from_node.outputs['Red']
    packed = split.inputs['Color'].links[0].from_node.image
    assert red.from_node.inputs['Color'].links[0].from_node.image == packed
    assert packed.colorspace_settings.name == 'Non-Color'
    _near(packed.pixels[:3], tuple(v / 255 for v in ORM))
    _near(normal_image.pixels[:3], (128 / 255, 204 / 255, 230 / 255))
    _near(normal_image.pixels[60:63], (128 / 255, 51 / 255, 230 / 255))
    _near(base.image.pixels[:4], (176 / 255, 128 / 255, 70 / 255, 1.))
    _near((base.image.pixels[-1],), (64 / 255,))
    return {'wall_linear': color, 'orm': packed.pixels[:3], 'uv_corners': len(uv)}


def _check_glb(path):
    with path.open('rb') as stream:
        magic, version, _, length, kind = struct.unpack('<4sIII4s', stream.read(20))
        assert magic == b'glTF' and version == 2 and kind == b'JSON'
        data = json.loads(stream.read(length))
    mesh, = data['meshes']
    primitives = mesh['primitives']
    assert len(primitives) == 2 and all('TEXCOORD_0' in p['attributes'] for p in primitives)
    materials = {data['materials'][p['material']]['name']: data['materials'][p['material']] for p in primitives}
    assert not any(materials['wall'].get('emissiveFactor', ())) and 'emissiveTexture' not in materials['wall']
    wall = materials['wall']['pbrMetallicRoughness']
    _near(wall['baseColorFactor'], (*WALL_LINEAR, 1))
    assert wall['metallicFactor'] == 0
    tile = materials['tile']
    assert tile['alphaMode'] == 'BLEND'
    pbr = tile['pbrMetallicRoughness']
    assert pbr.get('metallicFactor', 1) == pbr.get('roughnessFactor', 1) == 1
    assert tile['normalTexture'].get('scale', 1) == 1

    def source(slot):
        index = data['textures'][slot['index']]['source']
        image = data['images'][index]
        assert 'bufferView' in image and image['mimeType'] == 'image/png'
        return index

    orm = source(pbr['metallicRoughnessTexture'])
    assert source(tile['occlusionTexture']) == orm
    assert len({orm, source(tile['normalTexture']), source(pbr['baseColorTexture'])}) == 3
    return {'primitives': len(primitives), 'alpha_mode': tile['alphaMode']}


def _render(folder, size):
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 8
    scene.cycles.use_denoising = False
    scene.world = None
    scene.render.resolution_x = scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    scene.view_settings.view_transform = 'Khronos PBR Neutral'
    camera = bpy.data.cameras.new('Top')
    camera.type = 'ORTHO'
    camera.ortho_scale = 2.2
    scene.camera = bpy.data.objects.new(camera.name, camera)
    scene.collection.objects.link(scene.camera)
    scene.camera.location = (0, 1, 3)

    def render(name):
        scene.render.filepath = str(folder / name)
        result = bpy.ops.render.render(write_still=True)
        assert result == {'FINISHED'}, result
        image = bpy.data.images.load(scene.render.filepath, check_existing=False)
        assert tuple(image.size) == (size, size)
        return image.pixels

    def pixel(offset):
        return round((.5 + offset / camera.ortho_scale) * size)

    def sample(pixels, x, y):
        start = 4 * (pixel(y - 1) * size + pixel(x))
        return pixels[start:start+4]

    dark = render('unlit.png')
    wall = sample(dark, -.5, 1)
    assert max(wall[:3]) < .01 and wall[3] > .99, wall
    sun = bpy.data.lights.new('Grazing +Y', 'SUN')
    sun.energy = 3.
    light = bpy.data.objects.new(sun.name, sun)
    scene.collection.objects.link(light)
    light.rotation_euler.x = -pi / 3
    lit = render('grazing.png')
    positive = sample(lit, .25, .5)
    negative = sample(lit, .75, .5)
    # At eight samples transparency is stochastic. Average over the interior of
    # the translucent patch; the imported texel's alpha is checked separately.
    x0, x1 = pixel(.1), pixel(.9)
    rows = range(pixel(.25), pixel(.75))
    alpha = sum(sum(lit[4*(j*size+x0)+3:4*(j*size+x1):4]) for j in rows) / (len(rows)*(x1-x0))
    assert positive[0] > negative[0] + .2 and positive[3] > .99, (positive, negative)
    assert isclose(alpha, 64 / 255, abs_tol=.02), alpha
    assert sample(lit, -.5, 1)[2] > .2
    return {'resolution': size, 'unlit_wall': wall, 'positive_y': positive, 'negative_y': negative, 'alpha': alpha}


def run(folder: Path, resolution: int) -> dict:
    builder.empty_scene()
    folder = folder.resolve() / 'materials'
    folder.mkdir(parents=True, exist_ok=True)
    try:
        collection = _panels(folder)
        source = _check_mesh(builder.visuals(collection)[0].data)
        glb = folder / 'materials.glb'
        interchange.export(glb, [collection], {'schema_version': 1})
        export = _check_glb(glb)
        builder.empty_scene()
        result = bpy.ops.import_scene.gltf(filepath=str(glb))
        assert result == {'FINISHED'}, result
        obj, = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        imported = _check_mesh(obj.data)
        return {'pass': True, 'errors': [], 'source': source, 'glb': export, 'imported': imported,
                'render': _render(folder, resolution)}
    finally:
        builder.empty_scene()
