"""Ground-level checks, independent of tree cover and the filming direction."""
import shapely as sh
from campus_studio.evidence import load


def footprint(mesh):
    vertices = mesh['vertices']
    return sh.union_all([sh.Polygon([vertices[i][:2] for i in face]) for face in mesh['faces']])


def test_stepping_stone_branch_meets_plaza_not_statue():
    roads = {c.id: c.geometry for c in load('north-roads')[0].components}
    square = next(c for c in load('north-plaza')[0].components if c.id == 'square-grade')
    steps = footprint(roads['fx-step-grade'])
    mouth = footprint(roads['fx-plaza-lip-grade'])
    # Bridge only a normal grass joint. With the opposite fork, the single
    # file still exists but has no continuous chain to the square by the flag.
    chain = next(p for p in sh.get_parts(steps.buffer(.24)) if p.covers(sh.Point(-72.08, 12.13)))
    assert chain.intersects(mouth)
    assert mouth.distance(footprint(square.geometry)) < .003
    assert steps.disjoint(sh.box(-66.1, 16.1, -63.4, 18.7))
    assert footprint(roads['fx-edging']).intersection(mouth).area < .001


def test_stone_lawn_continues_under_grass_joints():
    roads = {c.id: c.geometry for c in load('north-roads')[0].components}
    turf = footprint(roads['fx-lawn'])
    assert turf.covers(sh.LineString([(-31, 3), (-44, 5.32), (-53.9, 7.3)]).buffer(1.68))
    assert footprint(roads['fx-footways']).covers(sh.LineString([(-65.47, -3.87), (-60.77, 11.7), (-58.28, 16)]))
    assert turf.covers(footprint(roads['fx-step-grade']))


def test_motto_position_between_lawn_edges():
    turf = footprint(next(c.geometry for c in load('north-roads')[0].components if c.id == 'fx-lawn'))
    stone = next(c for c in load('north-stone')[0].components if c.id == 'fx-solid-core')
    a, b = (sh.Point(p) for p in stone.geometry['outer'][:2])
    face = sh.LineString([a, b])
    centre = face.interpolate(.5, normalized=True)
    chord = sh.LineString([(3.5*p.x-2.5*q.x, 3.5*p.y-2.5*q.y) for p, q in ((a, b), (b, a))])
    lawn = next(s for s in sh.get_parts(chord.intersection(turf)) if s.distance(centre) < .001)
    # Independent readings at 6.4, 8.8 and 13.8 s, from the Fansun side.
    assert .435 < lawn.project(centre) / lawn.length < .492
    assert .20 < face.length / lawn.length < .26


def test_fansun_steps_open_onto_paving_not_a_tree_row():
    roads = {c.id: c.geometry for c in load('north-roads')[0].components}
    apron = sh.Polygon([(-12.05,-23), (-6.35,-23), (-9.3,-54), (-13.2,-54)])
    approach = apron.union(sh.box(-13.5,-42.75,-7.6,-37.1))
    assert footprint(roads['fx-yard']).covers(approach)
    for key in ('fx-lawn', 'fx-edging'):
        assert footprint(roads[key]).disjoint(approach)
    trees = next(c.geometry for c in load('north-garden')[0].components if c.id == 'fx-trunks-and-furniture')
    for face in trees['faces']:
        assert approach.disjoint(sh.MultiPoint([trees['vertices'][i][:2] for i in face]).convex_hull)
