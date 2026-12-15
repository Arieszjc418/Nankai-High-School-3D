import math
import struct
from datetime import date

import numpy as np
from PIL import Image
import pytest

from campus_studio import camera as cam, core, sources
from campus_studio.core import Failure, atomic, encoded, read, sha
from campus_studio.models import CameraSpec


W, H = 1200, 800
F, CX, CY = 920., 622., 368.
K = np.array([[F, 0, CX], [0, F, CY], [0, 0, 1.]])
EYE = np.array([3., -16., 8.])
POINTS = np.array([[-3, -1, 0], [4, -1, 0], [4, 4, 0], [-3, 4, 0], [0, 2, 3],
                   [-2, 0, 2], [1, 1, 4], [2, 3, 1]], dtype=float)


def orientation(eye):
    forward = [1, 1, 2] - eye
    forward /= np.linalg.norm(forward)
    right = np.cross(forward, [0, 0, 1])
    right /= np.linalg.norm(right)
    return np.column_stack((right, np.cross(right, forward), -forward))


def pixels(xyz, eye=EYE, radial=0.):
    local = (xyz - eye) @ orientation(eye)
    xy = local[..., :2] * [1., -1.] / -local[..., 2:]
    return [CX, CY] + F * xy * (1 + radial * np.sum(xy**2, axis=-1, keepdims=True))


def record(eye=EYE, radial=0., planar=False):
    world = POINTS.copy()
    if planar:
        world[:6, 2] = 0
    observations = pixels(world, eye, radial)
    return dict(photo_id='sample', width=W, height=H, asset_id='tower',
                intrinsics=dict(method='exif', focal_length_mm=23, sensor_width_mm=30,
                                principal_px=[CX, CY], locator='EXIF and active sensor calibration'),
                distortion=[radial, 0, 0, 0] if radial else [],
                scale=dict(unit='m', locator='independent footprint A', source_ids=['metric-plan'], relative_sigma=.02),
                pick_sigma_px=.5, tolerance_px=1.5,
                controls=[dict(id=f'p{i}', xyz_m=xyz.tolist(), pixel=uv.tolist(), split='fit' if i < 6 else 'holdout')
                          for i, (xyz, uv) in enumerate(zip(world, observations))])


def line_families():
    # Three orthogonal directions each at an equal angle to the optical axis.
    offsets = F * np.array([[math.sqrt(1.5), math.sqrt(.5)], [-math.sqrt(1.5), math.sqrt(.5)],
                            [0., -math.sqrt(2.)]])
    starts = np.array([[250., 280.], [920., 210.], [380., 650.]])
    return [[[a.tolist(), (a + .14 * (vp - a)).tolist()] for a in starts] for vp in offsets + [CX, CY]]


@pytest.mark.parametrize('radial', [0., -.15])
def test_pnp_native_and_ideal_pixels(radial):
    solved = cam.solve_camera(record(radial=radial))
    assert solved.holdout['max_px'] < .5
    np.testing.assert_allclose(solved.camera.position, EYE, atol=1e-5)
    np.testing.assert_allclose(solved.camera.rotation, orientation(EYE), atol=1e-6)
    np.testing.assert_allclose(cam.project_points(solved, POINTS), pixels(POINTS, radial=radial), atol=1e-4)
    np.testing.assert_allclose(cam.project_points(solved.camera, POINTS), pixels(POINTS), atol=1e-4)
    with pytest.raises(Failure, match='NON_POSITIVE_DEPTH'):
        cam.project_points(solved.camera, [EYE + orientation(EYE)[:, 2]])


def test_holdout_not_used_in_refinement():
    data = record()
    data['controls'][-1]['pixel'][0] += .8
    fit = cam.solve_camera(data)
    assert fit.fit['max_px'] < 1e-5
    assert fit.holdout['max_px'] == pytest.approx(.8, abs=1e-5)
    data['controls'][-1]['pixel'][0] += 3
    with pytest.raises(Failure, match='REPROJECTION_ERROR'):
        cam.solve_camera(data)


def test_planar_ippe_disambiguated_by_independent_picks():
    solved = cam.solve_camera(record(planar=True))
    assert solved.method == 'IPPE' and solved.holdout['max_px'] < .5
    np.testing.assert_allclose(solved.camera.position, EYE, atol=1e-5)
    assert len(solved.candidates) == 2


def test_planar_ippe_unresolved_then_external_orientation():
    eye = np.array([1., -.3, 120.])
    data = record(eye, planar=True)
    for p in data['controls'][6:]:
        p['xyz_m'][2] = 0
        p['pixel'] = pixels(np.array(p['xyz_m']), eye).tolist()
    with pytest.raises(Failure, match='AMBIGUOUS_POSE'):
        cam.solve_camera(data)
    data['facing'] = dict(forward=(-orientation(eye)[:, 2]).tolist(), tolerance_deg=.1, locator='external survey')
    solved = cam.solve_camera(data)
    np.testing.assert_allclose(solved.camera.position, eye, atol=1e-5)


def test_control_and_scale_rejections():
    data = record()
    data['controls'] = data['controls'][:6]
    with pytest.raises(Failure, match='INSUFFICIENT_CONTROL_POINTS'):
        cam.solve_camera(data)
    data = record()
    data['controls'][-1]['xyz_m'] = data['controls'][0]['xyz_m']
    with pytest.raises(Failure, match='DUPLICATE_CONTROL_POINTS'):
        cam.solve_camera(data)
    data = record()
    for i, p in enumerate(data['controls'][:6]):
        p['xyz_m'] = [1, i, 0]
    with pytest.raises(Failure, match='DEGENERATE_CONTROL_POINTS'):
        cam.solve_camera(data)
    data = record()
    data.pop('scale')
    with pytest.raises(ValueError, match='scale'):
        cam.solve_camera(data)
    data = record()
    data['intrinsics'].pop('principal_px')
    with pytest.raises(ValueError, match='principal_px'):
        cam.solve_camera(data)
    data = record()
    data['controls'][0]['pixel'][0] = W
    with pytest.raises(Failure, match='INVALID_PIXEL'):
        cam.solve_camera(data)


def test_vanishing_constraints():
    lines = line_families()
    np.testing.assert_allclose(cam.vanishing_intrinsics(lines), K, atol=1e-8)
    np.testing.assert_allclose(cam.vanishing_intrinsics(lines[:2], [CX, CY]), K, atol=1e-8)
    with pytest.raises(Failure, match='INSUFFICIENT_INTRINSICS'):
        cam.vanishing_intrinsics(lines[:2])
    with pytest.raises(Failure, match='INSUFFICIENT_LINES'):
        cam.vanishing_intrinsics([lines[0][:1], *lines[1:]])
    with pytest.raises(Failure, match='DEGENERATE_LINES'):
        cam.vanishing_intrinsics([[lines[0][0], lines[0][0][::-1]], *lines[1:]])
    with pytest.raises(Failure, match='DEGENERATE_LINES'):
        cam.vanishing_intrinsics([[[[0, 0], [100, 0]], [[0, 50], [100, 50]]], *lines[1:]])
    with pytest.raises(Failure, match='INCONSISTENT_INTRINSICS'):
        cam.vanishing_intrinsics(lines[:2], [5000, 5000])


def test_distorted_vanishing_segments_recover_rectified_intrinsics():
    radial = -.04
    data = record(radial=radial)
    offsets = np.array(line_families()) - [CX, CY]
    native = [CX, CY] + offsets * (1 + radial * np.sum((offsets / F)**2, axis=-1, keepdims=True))
    data['intrinsics'] = dict(method='vanishing', directions=native.tolist(), locator='native endpoints')
    solved = cam.solve_camera(data)
    np.testing.assert_allclose(solved.camera.intrinsics, K, atol=1e-4)
    assert solved.holdout['max_px'] < .5


def test_vertical_with_distortion_and_local_surface_offset():
    solved = cam.solve_camera(record(radial=.12, planar=True))
    pixel = pixels(np.array([1., 1., 6.]), radial=.12)
    result = cam.measure_vertical(solved, [1., 1.], pixel, base_h_m=1.5)
    assert result['height_m'] == pytest.approx(4.5, abs=1e-4)
    assert result['top_h_m'] == pytest.approx(6., abs=1e-4)
    assert result['ray_gap_m'] < 1e-4
    assert result['scale_sigma_m'] == pytest.approx(.09, abs=1e-5)
    assert result['conditional_sigma_m'] > .09 and result['pose_pick_sigma_m'] > 0
    assert result['top_pick_sigma_m'] > 0
    assert cam.measure_vertical(solved, [1., 1.], pixel + [20, 0])['ray_gap_m'] > .2
    with pytest.raises(Failure, match='NON_POSITIVE_DEPTH'):
        cam.measure_vertical(solved, [2., -25.], pixel)


@pytest.mark.parametrize('ortho', [False, True])
def test_blender_and_web_projection_with_lens_shift(ortho):
    camera = CameraSpec(id='shift', name='shift', width=W, height=H, position=EYE,
                        rotation=orientation(EYE), target=(1, 1, 2),
                        **({'ortho_scale': 18.} if ortho else {'intrinsics': K}))
    clip = cam.projection_matrix(camera, .1, 100.)
    local = (POINTS - EYE) @ orientation(EYE)
    ndc = np.column_stack([local, np.ones(len(local))]) @ clip.T
    uv = ndc[:, :2] / ndc[:, 3:] * [W / 2, -H / 2] + [W / 2, H / 2]
    np.testing.assert_allclose(cam.project_points(camera, POINTS), uv)
    data = cam.blender_projection(camera)['camera']
    if ortho:
        np.testing.assert_allclose(uv, local[:, :2] * [W / 18., -W / 18.] + [W / 2, H / 2])
        assert data['ortho_scale'] == 18.
    else:
        np.testing.assert_allclose(uv, pixels(POINTS))
        assert W * (0.5 - data['shift_x']) == pytest.approx(CX)
        assert H / 2 + data['shift_y'] * W == pytest.approx(CY)
        assert data['lens'] / data['sensor_width'] * W == pytest.approx(F)


def fspy_state():
    return dict(cameraParameters=dict(imageWidth=800, imageHeight=1200,
                horizontalFieldOfView=math.pi / 2, principalPoint=dict(x=.2, y=-.1),
                cameraTransform=dict(rows=[[1, 0, 0, 10], [0, 1, 0, 0], [0, 0, 1, 5], [0, 0, 0, 1]])),
                calibrationSettingsBase=dict(referenceDistanceUnit='Feet', referenceDistance=10,
                                             referenceDistanceAxis='xPositive'))


def write_fspy(path, state, *, magic=2037412710, version=1, image_len=4):
    body = encoded(state)
    path.write_bytes(struct.pack('<4I', magic, version, len(body), image_len) + body + b'DATA')


def test_fspy_pose_metric_registration_and_portrait_principal(tmp_path):
    path = tmp_path / 'input.fspy'
    write_fspy(path, fspy_state())
    basis = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    camera = cam.import_fspy(path, origin_m=(20, -5, 1), basis=basis)
    np.testing.assert_allclose(camera.position, [20, -1.952, 2.524])
    np.testing.assert_allclose(camera.rotation, basis)
    np.testing.assert_allclose(camera.intrinsics, [[400, 0, 520], [0, 400, 660], [0, 0, 1]])
    np.testing.assert_allclose(cam.project_points(camera, [[20, -1.952, 0]]), [[520, 660]])


@pytest.mark.parametrize('kw', [dict(magic=0), dict(version=2), dict(image_len=0), dict(image_len=5),
                                dict(image_len=2**32 - 1)])
def test_fspy_bad_header_and_lengths(tmp_path, kw):
    path = tmp_path / 'input.fspy'
    write_fspy(path, fspy_state(), **kw)
    with pytest.raises(Failure, match='INVALID_FSPY'):
        cam.import_fspy(path)


@pytest.mark.parametrize('change', [dict(referenceDistanceAxis=None), dict(referenceDistanceUnit='No unit'),
                                    dict(referenceDistance=0), dict(referenceDistanceUnit='Unknown')])
def test_fspy_unscaled(tmp_path, change):
    path = tmp_path / 'input.fspy'
    state = fspy_state()
    state['calibrationSettingsBase'].update(change)
    write_fspy(path, state)
    with pytest.raises(Failure, match='INVALID_SCALE'):
        cam.import_fspy(path)


def test_fspy_missing_parameters_and_nonrigid_pose(tmp_path):
    path = tmp_path / 'input.fspy'
    write_fspy(path, {'cameraParameters': None})
    with pytest.raises(Failure, match='MISSING_CAMERA_PARAMETERS'):
        cam.import_fspy(path)
    state = fspy_state()
    state['cameraParameters']['cameraTransform']['rows'][0][0] = -1
    write_fspy(path, state)
    with pytest.raises(Failure, match='INVALID_ROTATION'):
        cam.import_fspy(path)


def test_camera_review_native_reference_and_repeat(tmp_path, monkeypatch):
    for mod in (core, sources):
        monkeypatch.setattr(mod, 'ROOT', tmp_path)
    studio = tmp_path / 'studio'
    monkeypatch.setattr(cam, 'STUDIO', studio)
    monkeypatch.setattr(cam, 'BUILD', tmp_path / '.build')
    monkeypatch.setattr(sources, 'REF', studio / 'references')
    monkeypatch.setattr(sources, 'INDEX', sources.REF / 'index.json')
    atomic(studio / 'project.json', {'campus_identity': 'test', 'observations_through': '2026-01-01'})
    raw = sources.REF / 'raw'
    atomic(raw / 'metric-plan.json', {'unit': 'm', 'controls': POINTS.tolist()})
    for view, eye, color in [('sample', EYE, 'white'), ('repeat', np.array([-4., -18., 5.]), 'gray')]:
        data = record(eye)
        metadata = Image.Exif()
        if view == 'sample':
            data['intrinsics'] = dict(method='vanishing', directions=line_families(), locator='lines')
        else:
            metadata[0x8769] = {0x920A: 23.}
        data.update(photo_id=view,
                    verticals=[dict(id='spire', base_m=[1, 1, 1], top_pixel=pixels(np.array([1, 1, 6]), eye).tolist(),
                                    repeat_photo_ids=['repeat'] if view == 'sample' else [])])
        atomic(studio / f'survey/photo-{view}.json', data)
        Image.new('RGB', (W, H), color).save(raw / f'{view}.png', exif=metadata)
    refs = []
    for path in raw.iterdir():
        photo = path.suffix == '.png'
        refs.append(dict(id=path.stem, path=str(path.relative_to(tmp_path)), sha256=sha(path),
                         local_origin=path.name, kind='photo' if photo else 'document', publisher='test',
                         media_type='image/png' if photo else 'application/json', captured_at=None, published_at=None,
                         campus_identity='test', accessed_at=date(2025, 1, 1).isoformat(),
                         license='test', redistribution='reference_only', title=path.stem))
    atomic(sources.INDEX, {'schema_version': 1, 'sources': refs})
    result = cam.camera_solve('sample')
    artifacts = result.require()
    review = read(tmp_path / artifacts['report'])
    assert review['input_digest'] == result.input_digest
    assert review['verticals']['spire']['spread_m'] < .001
    for view in ['sample', 'repeat']:
        assert review['verticals']['spire']['views'][view]['height_m'] == pytest.approx(5., abs=1e-4)
        assert review['solutions'][view]['holdout']['max_px'] < .5
    with pytest.raises(Failure, match='INVALID_ID'):
        cam.camera_solve('../sample')
    data['verticals'][0]['top_pixel'][0] += 20
    atomic(studio / 'survey/photo-repeat.json', data)
    mismatch = cam.camera_solve('sample')
    assert not mismatch.passed and 'VERTICAL_REPROJECTION_ERROR' in mismatch.errors[0]
    data['intrinsics']['focal_length_mm'] = 22
    atomic(studio / 'survey/photo-repeat.json', data)
    with pytest.raises(Failure, match='EXIF_MISMATCH'):
        cam.camera_solve('sample')
    data['width'] -= 1
    atomic(studio / 'survey/photo-repeat.json', data)
    with pytest.raises(Failure, match='NATIVE_SIZE_MISMATCH'):
        cam.camera_solve('sample')
    atomic(raw / 'metric-plan.json', {'unit': 'cm'})
    with pytest.raises(Failure, match='STALE_INPUT'):
        cam.camera_solve('sample')
