"""Local, metre-based mesh data. Placement belongs to the object, not the mesh."""
from math import acos, ceil, cos, hypot, isclose, pi, sin, tau

from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt


def _positive(*dimensions):
    if not all(d > 0 for d in dimensions):
        raise ValueError('Expected positive dimensions')


def _count(n, minimum=1):
    if n != int(n) or n < minimum:
        raise ValueError(f'Expected an integer >= {minimum}')
    return int(n)


def box_from_base(size_xyz, base_xyz):
    """Box centred in XY on base_xyz; its lower face is at base_xyz.z."""
    w, d, h = size_xyz
    _positive(w, d, h)
    x, y, z = base_xyz
    left, right, near, far = x - w / 2, x + w / 2, y - d / 2, y + d / 2
    base = ((left, near), (right, near), (right, far), (left, far))
    return ([(a, b, k) for k in (z, z + h) for a, b in base],
            [(3, 2, 1, 0), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5),
             (2, 3, 7, 6), (3, 0, 4, 7)])


def _prism(outer, holes, depth):
    """Triangulate a planar domain once, sharing cap and wall boundary vertices."""
    if depth < 0:
        raise ValueError('Negative extrusion')
    points, contours = [], []
    for loop in (outer, *holes):
        if loop and loop[0] == loop[-1]:
            loop = loop[:-1]
        if len(loop) < 3:
            raise ValueError('Incomplete contour')
        area2 = sum(loop[i-1][0] * y - loop[i-1][1] * x for i, (x, y) in enumerate(loop))
        if not area2:
            raise ValueError('Zero area contour')
        contours.append(list(range(len(points), len(points) + len(loop))))
        points.extend(loop if area2 > 0 else reversed(loop))

    # CDT uses CCW constraints. Only the triangles covered by the outer face
    # alone are material. Map its output back to the unrounded input coordinates.
    _, _, triangles, origins, _, coverage = delaunay_2d_cdt(points, [], contours, 1, 1e-7)
    n = len(points)
    if len(origins) != n or any(len(ids) != 1 for ids in origins):
        raise ValueError('Intersecting or coincident contour vertices')
    caps = [tuple(origins[i][0] for i in tri) for tri, ids in zip(triangles, coverage)
            if ids == [0]]
    if len(caps) != n + 2 * len(holes) - 2:
        raise ValueError('Contours must bound one polygon with disjoint interior holes')

    vertices = [(x, y, 0) for x, y in points]
    if not depth:
        return vertices, caps
    vertices.extend((x, y, depth) for x, y in points)
    faces = [(c, b, a) for a, b, c in caps]
    faces.extend((a+n, b+n, c+n) for a, b, c in caps)
    for index, loop in enumerate(contours):
        if index:  # Wall normals point into each courtyard.
            loop.reverse()
        for i, b in enumerate(loop):
            a = loop[i-1]
            faces.append((a, b, b+n, a+n))
    return vertices, faces


def _rect(x, z, w, h):
    _positive(w, h)
    return [(x, z), (x+w, z), (x+w, z+h), (x, z+h)]


def _elevation(profile, depth, holes=()):
    _positive(depth)
    vertices, faces = _prism(profile, holes, depth)
    # Local +Z cap becomes the front (-Y); preserve winding under rotation.
    return [(x, depth-t, z) for x, z, t in vertices], faces


def _quadrant_segments(radius):
    # Bound chord sagitta by 5 mm, retaining at least 12 sides per circle.
    return max(3, ceil(pi / (4 * acos(max(0, 1 - .005 / radius)))))


def _arch(inner, outer, depth):
    _positive(inner, outer-inner)
    n = 2 * _quadrant_segments(outer)
    profile = [(r*cos(pi*i/n), r*sin(pi*i/n) if 0 < i < n else 0)
               for r, indices in ((outer, range(n+1)), (inner, range(n, -1, -1)))
               for i in indices]
    return _elevation(profile, depth)


def _stairs(width, run, rise, count):
    _positive(width, run, rise)
    n = _count(count)
    profile = [(0, 0), (run, 0)]
    for i in range(n, 0, -1):
        z = rise*i/n
        profile.extend(((run*i/n, z), (run*(i-1)/n, z)))
    vertices, faces = _prism(profile, (), width)
    return [(x-width/2, y, z) for y, z, x in vertices], faces


def _beam(start, end, radius, segments):
    _positive(radius)
    n = _count(segments, 3)
    a, b = Vector(start), Vector(end)
    axis = (b-a).normalized()
    if not axis.length_squared:
        raise ValueError('Zero length beam')
    u = axis.orthogonal().normalized() * radius
    v = axis.cross(u)
    vertices = []
    for i in range(n):
        offset = u*cos(tau*i/n) + v*sin(tau*i/n)
        vertices.extend((tuple(a+offset), tuple(b+offset)))
    faces = [tuple(range(2*n-2, -1, -2)), tuple(range(1, 2*n, 2))]
    for i in range(0, 2*n, 2):
        j = (i+2) % (2*n)
        faces.append((i, j, j+1, i+1))
    return vertices, faces


def _ring(radius, tube, segments):
    _positive(tube, radius-tube)
    n = _count(segments, 3)
    m = 4 * _quadrant_segments(tube)
    profile = [(radius + tube*cos(tau*j/m), tube*sin(tau*j/m)) for j in range(m)]
    vertices, faces = [], []
    for i in range(n):
        c, s = cos(tau*i/n), sin(tau*i/n)
        vertices.extend((r*c, r*s, z) for r, z in profile)
        a, b = i*m, ((i+1) % n)*m
        for j in range(m):
            k = (j+1) % m
            faces.append((a+j, b+j, b+k, a+k))
    return vertices, faces


def _strip(vertices, closed):
    # Consecutive (right, left) edge pairs in the direction of travel.
    faces = []
    for i in range(0, len(vertices) if closed else len(vertices)-2, 2):
        j = (i+2) % len(vertices)
        faces.append((i, j, j+1, i+1))
    return vertices, faces


def _arc(radius, width, start, end, segments):
    _positive(width, radius - width/2)
    n = _count(segments)
    angle = end - start
    closed = isclose(abs(angle), tau)
    if not angle or (abs(angle) > tau and not closed):
        raise ValueError('Arc must sweep up to one full turn')
    step = (tau if closed else angle % tau) / n
    if step >= pi:
        raise ValueError('Too few arc segments')
    vertices = [(r*cos(start+i*step), r*sin(start+i*step), 0)
                for i in range(n if closed else n+1) for r in (radius+width/2, radius-width/2)]
    return _strip(vertices, closed)


def _line(points, width):
    _positive(width)
    if len(points) < 2:
        raise ValueError('Stroke needs at least two points')
    closed = points[0] == points[-1]
    normals = []
    for i in range(1, len(points)):
        x, y = points[i-1]
        dx, dy = points[i][0]-x, points[i][1]-y
        length = hypot(dx, dy)
        _positive(length)
        normals.append((-dy/length, dx/length))
    vertices = []
    for i in range(len(points)-int(closed)):
        x, y = points[i]
        a, b = normals[i-1 if closed or i else 0]
        c, d = normals[min(i, len(normals)-1)]
        # Intersect consecutive offsets for a single, non-overlapping miter.
        denom = 1 + a*c + b*d
        if denom < 1e-10:
            raise ValueError('Reversing stroke')
        scale = width / (2*denom)
        u, v = (a+c)*scale, (b+d)*scale
        vertices.extend(((x-u, y-v, 0), (x+u, y+v, 0)))
    return _strip(vertices, closed)


def _assembly(g):
    """Batch repeated details by finish and function without losing their parameters."""
    vertices = list(g.get('vertices', ()))
    faces = list(g.get('faces', ()))

    def append(points, loops):
        base = len(vertices)
        vertices.extend(points)
        faces.extend(tuple(i + base for i in f) for f in loops)

    for x, y, z, w, depth, height, yaw in g.get('blocks', ()):
        points, loops = box_from_base((w, depth, height), (0, 0, z))
        c, s = cos(yaw), sin(yaw)
        append(((x + c*u - s*v, y + s*u + c*v, h) for u, v, h in points), loops)
    for start, end, radius, n in g.get('rods', ()):
        append(*_beam(start, end, radius, n))
    return vertices, faces


def geometry(shape: str, g: dict):
    """Return (vertices, faces) in local Blender coordinates without scene edits."""
    if shape == 'box':
        return box_from_base(g['size'], (0, 0, 0))
    if shape == 'polygon':
        return _prism(g['outer'], g.get('holes', ()), g.get('height', 0))
    if shape == 'facade':
        w, h = g['width'], g['height']
        holes = []
        for x, z, dx, dz in g['openings']:
            if not (0 < x < x+dx < w and 0 < z < z+dz < h):
                raise ValueError('Opening must be internal to facade')
            holes.append(_rect(x, z, dx, dz))
        return _elevation(_rect(0, 0, w, h), g['depth'], holes)
    if shape == 'roof':
        return _elevation(**g)
    if shape == 'arch':
        return _arch(**g)
    if shape == 'stairs':
        return _stairs(**g)
    if shape == 'beam':
        return _beam(**g)
    if shape == 'ring':
        return _ring(**g)
    if shape == 'arc':
        return _arc(**g)
    if shape == 'line':
        return _line(**g)
    if shape == 'assembly':
        return _assembly(g)
    if shape == 'mesh':
        vertices, faces = g['vertices'], g['faces']
        if not vertices or not faces or any(len(v) != 3 for v in vertices):
            raise ValueError('Incomplete mesh')
        if any(len(f) < 3 or any(not isinstance(i, int) or not 0 <= i < len(vertices) for i in f)
               for f in faces):
            raise ValueError('Invalid mesh face')
        return vertices, faces
    raise ValueError(f'Unknown component shape: {shape}')
