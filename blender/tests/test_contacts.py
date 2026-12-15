"""Synthetic assembly only; none of these dimensions describe campus equipment."""
from math import isclose, pi, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

from nankai_studio.components import box_from_base, geometry
from nankai_studio.supports import check_supports


def _near(actual, expected):
    assert isclose(actual, expected, abs_tol=1e-5), (actual, expected)


def _geometry_checks():
    def inspect(data, *, volume=None, area=None, rays=()):
        vertices, faces = data
        mesh = bpy.data.meshes.new('part-test')
        bm = bmesh.new()
        try:
            mesh.from_pydata(vertices, [], faces)
            assert not mesh.validate(), 'Blender had to repair generated geometry'
            bm.from_mesh(mesh)
            bm.normal_update()
            assert all(f.calc_area() > 1e-8 for f in bm.faces)
            if volume is not None:
                assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
                _near(bm.calc_volume(signed=True), volume)
            else:
                assert all(f.normal.z > .999 for f in bm.faces)
                _near(sum(f.calc_area() for f in bm.faces), area)
            if rays:
                tree = BVHTree.FromBMesh(bm)
                for origin, direction, distance in rays:
                    hit, normal, _, measured = tree.ray_cast(origin, direction)
                    if distance is None:
                        assert hit is None, (origin, hit)
                    else:
                        _near(measured, distance)
                        assert normal.dot(direction) < 0, (origin, normal)
        finally:
            bm.free()
            bpy.data.meshes.remove(mesh)

    down, forward = (0, 0, -1), (0, 1, 0)
    inspect(box_from_base((2, 3, 4), (10, 2, 5)), volume=24,
            rays=[((10, 2, 10), down, 1)])
    # Concave outline, two holes, mixed input winding. Check actual empty
    # space as well as net area, edge pairing, cap normals and signed volume.
    footprint = {'outer': [(0, 0), (0, 6), (3, 6), (3, 4), (8, 4), (8, 0)],
                 'holes': [[(1, 1), (2, 1), (2, 2), (1, 2)],
                           [(5, 1), (5, 3), (7, 3), (7, 1)]]}
    voids = [((x, y, 5), down, None) for x, y in [(1.5, 1.5), (6, 2), (6, 5)]]
    inspect(geometry('polygon', footprint), area=33, rays=voids + [((1, 5, 5), down, 5)])
    inspect(geometry('polygon', dict(footprint, height=2)), volume=66,
            rays=voids + [((1, 5, 5), down, 3), ((6, 2, 1), forward, 1)])
    inspect(geometry('facade', dict(width=8, height=4, depth=.5,
                                    openings=[[1, 1, 1, 1], [5, 1, 2, 2]])),
            volume=13.5, rays=[((x, -1, 1.5), forward, d) for x, d in [(1.5, None), (6, None), (4, 1)]])
    inspect(geometry('roof', dict(profile=[(-2, 0), (0, 3), (2, 0)], depth=5)),
            volume=30, rays=[((0, -1, 1), forward, 1)])
    arch = geometry('arch', dict(inner=1, outer=2, depth=1))
    n = len(arch[0]) // 4 - 1
    inspect(arch, volume=1.5*n*sin(pi/n),
            rays=[((0, -1, .7), forward, None), ((0, -1, 1.5), forward, 1)])
    inspect(geometry('stairs', dict(width=2, run=4, rise=2, count=4)), volume=10,
            rays=[((0, i+.5, 3), down, 3-(i+1)*.5) for i in range(4)])
    inspect(geometry('beam', dict(start=[1, 0, 0], end=[1, 3, 4], radius=.5, segments=12)),
            volume=5*6*.25*sin(tau/12))
    ring = geometry('ring', dict(radius=1, tube=.1, segments=24))
    m = len(ring[0]) // 24
    inspect(ring, volume=24*sin(tau/24)*m*.005*sin(tau/m),
            rays=[((0, 0, 2), down, None), ((1, 0, 2), down, 1.9)])
    inspect(geometry('line', dict(points=[[0, 0], [2, 0], [2, 1]], width=.2)), area=.6)
    inspect(geometry('line', dict(points=[[0, 0], [2, 0], [2, 1], [0, 1], [0, 0]], width=.2)), area=1.2)
    inspect(geometry('arc', dict(radius=2, width=.25, start=0, end=tau, segments=24)),
            area=12*sin(tau/24), rays=[((0, 0, 1), down, None)])
    inspect(geometry('arc', dict(radius=2, width=.25, start=1.5*pi, end=0, segments=6)),
            area=3*sin(tau/24), rays=[((-2, 0, 1), down, None)])
    inspect(geometry('mesh', dict(vertices=[[0, 0, 0], [1, 0, 0], [0, 1, 0]], faces=[[0, 1, 2]])), area=.5)


def _contact(part, support, *samples):
    return {'part_id': part, 'support_id': support, 'sample_points_local': samples,
            'tolerance_m': .002}


def _assembly_checks(objects, meshes):
    def add(name, position, data=None, parent=None):
        mesh = None
        if data is not None:
            mesh = bpy.data.meshes.new(name)
            meshes.append(mesh)
            mesh.from_pydata(data[0], [], data[1])
        obj = bpy.data.objects.new(name, mesh)
        objects[name] = obj
        bpy.context.scene.collection.objects.link(obj)
        obj.parent = parent
        obj.location = position
        return obj

    def box(name, position, size, parent=None):
        return add(name, position, geometry('box', {'size': size}), parent)

    def check(contacts, expected_error=None):
        result = check_supports(contacts, objects)
        if expected_error is None:
            assert result['pass'] and not result['errors'], result
            assert len(result['samples']) == sum(len(c['sample_points_local']) for c in contacts)
        else:
            assert not result['pass'] and any(expected_error in e for e in result['errors']), result
        return result['samples']

    box('court/floor', (0, 0, -.2), (20, 20, .2))
    root = add('stand/root', (2, -1, 0))
    root.rotation_euler.z = .5
    root.scale = (1.5, .75, 1.25)
    contacts = []
    for i, (x, y) in enumerate([(-.55, -.4), (.55, -.4), (.55, .4), (-.55, .4)]):
        foot = f'stand/foot-{i}'
        box(foot, (x, y, 0), (.24, .24, .12), root)
        contacts.extend([_contact(foot, 'court/floor', (0, 0, 0)),
                         _contact('stand/base', foot, (x, y, 0))])
    box('stand/base', (0, 0, .12), (1.5, 1.1, .2), root)
    box('stand/post', (0, -.3, .32), (.18, .18, 2.2), root)
    box('stand/arm', (0, .08, 2.52), (.18, .94, .12), root)
    box('stand/board', (0, .57, 2.18), (1.2, .04, .82), root)
    add('stand/hoop', (0, .83, 2.4), geometry('ring', dict(radius=.225, tube=.015, segments=24)), root)
    contacts.extend([_contact('stand/post', 'stand/base', (0, 0, 0)),
                     _contact('stand/arm', 'stand/post', (0, -.38, 0)),
                     _contact('stand/board', 'stand/arm', (0, -.02, .4)),
                     _contact('stand/hoop', 'stand/board', (0, -.24, 0))])
    check(contacts)
    for z, problem in [(.25, 'gap'), (-.05, 'penetration')]:
        # Only the parent changes. Local transforms and all internal contacts
        # remain correct, so a local or island-only check would falsely pass.
        root.location.z = z
        samples = check(contacts, problem)
        for sample in samples:
            expected = abs(z) if sample['support_id'] == 'court/floor' else 0
            _near(sample[problem + '_m'], expected)
    root.location.z = 0
    objects['stand/foot-0'].location.z = .004
    check(contacts, 'stand/foot-0 -> court/floor')
    objects['stand/foot-0'].location.z = 0
    check([_contact('stand/foot-0', 'court/floor', (0, 0, 0), (1, 0, 0))], 'off part')
    check([_contact('stand/base', 'stand/base', (0, 0, 0))], 'self support')
    check([_contact('stand/base', 'court/missing', (0, 0, 0))], 'missing object')

    deck = box('bridge/deck', (6, 0, 2.8), (3, 2, .2))
    deck.scale.x = -1
    box('bridge/above', (6, 0, 3), (.3, .3, .5))
    box('bridge/below', (6, 0, 0), (.3, .3, .5))
    hanging = box('bridge/pendant', (6, 0, 2.15), (.2, .2, .65))
    pendant = _contact('bridge/pendant', 'bridge/deck', (0, 0, .65))
    check([_contact('bridge/above', 'bridge/deck', (0, 0, 0)),
           _contact('bridge/below', 'court/floor', (0, 0, 0)), pendant])
    check([_contact('bridge/above', 'court/floor', (0, 0, 0))], 'gap')
    check([_contact('bridge/below', 'bridge/deck', (0, 0, 0))], 'gap')
    hanging.location.z += .05
    _near(check([pendant], 'penetration')[0]['penetration_m'], .05)

    # Both sampled surfaces exist only in evaluated geometry.
    for name, z, height in [('platform/support', -1.2, .2), ('platform/load', 1, .4)]:
        obj = box(name, (-6, 0, z), (1, 1, height))
        mod = obj.modifiers.new('copy', 'ARRAY')
        mod.use_relative_offset = False
        mod.use_constant_offset = True
        mod.constant_offset_displace = (0, 0, 1 if z < 0 else -1)
        mod.count = 2
    check([_contact('platform/load', 'platform/support', (0, 0, -1))])
    return len(contacts)


def run(folder: Path, resolution: int) -> dict:
    _geometry_checks()
    objects, meshes = {}, []
    try:
        count = _assembly_checks(objects, meshes)
        return {'pass': True, 'errors': [], 'stand_contacts': count}
    finally:
        for obj in objects.values():
            bpy.data.objects.remove(obj, do_unlink=True)
        for mesh in meshes:
            bpy.data.meshes.remove(mesh)
