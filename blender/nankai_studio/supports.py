"""Check declared attachment points against their designated evaluated surfaces."""
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def _surface(obj, graph):
    evaluated = obj.evaluated_get(graph)
    if evaluated.type != 'MESH' or not evaluated.data.polygons:
        raise ValueError('no evaluated mesh faces')
    mesh = evaluated.data
    world = evaluated.matrix_world
    determinant = world.to_3x3().determinant()
    if determinant == 0:
        raise ValueError('singular world transform')
    # Keep distances in metres even under a non-uniformly scaled parent.
    # Mirrored placements must still have outward-facing support normals.
    vertices = [world @ v.co for v in mesh.vertices]
    triangles = [t.vertices[:] for t in mesh.loop_triangles]
    if determinant < 0:
        triangles = [t[::-1] for t in triangles]
    return world, BVHTree.FromPolygons(vertices, triangles, all_triangles=True)


def check_supports(contacts, objects):
    """Test local part anchors, never substituting a nearby but unrelated support.

    Signed separation uses the outward normal of the nearest support face.
    For an open sheet its winding therefore defines the supporting side.
    """
    errors, samples = [], []
    if not contacts:
        return {'pass': True, 'errors': errors, 'samples': samples}
    graph = bpy.context.evaluated_depsgraph_get()
    surfaces = {}

    def surface(name):
        if name not in objects:
            raise ValueError(f'missing object {name}')
        obj = objects[name]
        if obj not in surfaces:
            surfaces[obj] = _surface(obj, graph)
        return surfaces[obj]

    for contact in contacts:
        part, support = contact['part_id'], contact['support_id']
        label = f'{part} -> {support}'
        try:
            world, owner = surface(part)
            _, target = surface(support)
        except ValueError as exc:
            errors.append(f'{label}: {exc}')
            continue
        if owner is target:
            errors.append(f'{label}: self support')
            continue
        tolerance = contact['tolerance_m']
        for i, local in enumerate(contact['sample_points_local']):
            anchor = world @ Vector(local)
            point, _, _, offset = owner.find_nearest(anchor)
            # Check the real part surface, not just a claimed point in space:
            # two individually small sample offsets can conceal a larger gap.
            hit, normal, _, distance = target.find_nearest(point)
            penetrating = (point-hit).dot(normal) < 0
            samples.append({'part_id': part, 'support_id': support, 'sample_index': i,
                            'world': tuple(anchor), 'owner_distance_m': offset,
                            'gap_m': 0 if penetrating else distance,
                            'penetration_m': distance if penetrating else 0,
                            'tolerance_m': tolerance})
            if offset > tolerance:
                errors.append(f'{label} [{i}]: sample off part by {offset:.6f} m')
            if distance > tolerance:
                kind = 'penetration' if penetrating else 'gap'
                errors.append(f'{label} [{i}]: {kind} {distance:.6f} m > {tolerance:g} m')
    return {'pass': not errors, 'errors': errors, 'samples': samples}
