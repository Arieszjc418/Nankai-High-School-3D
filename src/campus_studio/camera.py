"""Native pixels (right, down); metric ENH; CameraSpec columns are right, up, back.

An ideal pinhole CameraSpec is shared by the renderers. A Solution additionally
retains the lens model for measurements on the original, unrectified photo.
"""
import json
import math
from pathlib import Path
import struct
from typing import Annotated, Literal

import cv2
import numpy as np
from PIL import Image
from pydantic import Field, PositiveFloat, PositiveInt

from .core import BUILD, STUDIO, Failure, Strict, ToolResult, atomic, confined, digest, identifier, read, sha
from .evidence import check_source
from .models import CameraSpec, Id, IDs, Mat3, Text, Vec2, Vec3
from .sources import index, source_path

# Blender camera-local -> OpenCV camera-local. Both frames are right-handed.
_CV = np.diag([1., -1., -1.])


class Control(Strict):
    id: Id
    xyz_m: Vec3
    pixel: Vec2
    split: Literal['fit', 'holdout']


class Scale(Strict):
    source_ids: IDs
    locator: Text
    unit: Literal['m']
    relative_sigma: PositiveFloat


class Exif(Strict):
    method: Literal['exif']
    focal_length_mm: PositiveFloat
    sensor_width_mm: PositiveFloat  # active width of this image, not a 35 mm equivalent
    principal_px: Vec2
    locator: Text


class Vanishing(Strict):
    method: Literal['vanishing']
    directions: list[list[tuple[Vec2, Vec2]]]
    principal_px: Vec2 | None = None
    locator: Text


class Facing(Strict):
    forward: Vec3
    tolerance_deg: Annotated[float, Field(gt=0, lt=90)]
    locator: Text


class Vertical(Strict):
    id: Id
    base_m: Vec3
    top_pixel: Vec2
    repeat_photo_ids: list[Id] = []


class PhotoRecord(Strict):
    schema_version: Literal[1] = 1
    photo_id: Id
    asset_id: Id | None = None
    width: PositiveInt
    height: PositiveInt
    scale: Scale
    intrinsics: Annotated[Exif | Vanishing, Field(discriminator='method')]
    distortion: tuple[float, ...] | None  # null: unknown; []: rectified; otherwise OpenCV coefficients
    pick_sigma_px: PositiveFloat
    tolerance_px: PositiveFloat
    controls: list[Control]
    facing: Facing | None = None
    verticals: list[Vertical] = []


class Solution(Strict):
    camera: CameraSpec
    distortion: tuple[float, ...] | None
    method: str
    pick_sigma_px: PositiveFloat
    relative_sigma: PositiveFloat
    pose_covariance: list[list[float]]  # OpenCV Rodrigues vector then translation, fit picks only
    fit: dict
    holdout: dict
    residuals: list[dict]
    candidates: list[dict]


def _rotation(rows):
    r = np.asarray(rows, dtype=float)
    if (r.shape != (3, 3) or not np.allclose(r.T @ r, np.eye(3), rtol=0, atol=1e-6)
            or np.linalg.det(r) < 0):
        raise Failure('INVALID_ROTATION')
    return r


def _intrinsics(f, principal):
    cx, cy = principal
    if not (f > 0 and np.isfinite([cx, cy, f]).all()):
        raise Failure('INVALID_INTRINSICS')
    return np.array([[f, 0., cx], [0., f, cy], [0., 0., 1.]])


def _pinhole(camera):
    k = np.asarray(camera.intrinsics, dtype=float)
    if (k.shape != (3, 3) or k[0, 0] <= 0 or k[1, 1] <= 0 or k[0, 1] or k[1, 0]
            or not np.array_equal(k[2], [0, 0, 1])):
        raise Failure('INVALID_INTRINSICS', 'zero-skew perspective camera required')
    return k


def _lens(coefficients):
    if not coefficients:
        return None
    if len(coefficients) not in (4, 5, 8, 12, 14):
        raise Failure('INVALID_DISTORTION')
    return np.asarray(coefficients, dtype=float)


def _pixels(points, width, height):
    xy = np.asarray(points, dtype=float)
    if not (np.isfinite(xy).all() and (xy >= 0).all() and (xy < (width, height)).all()):
        raise Failure('INVALID_PIXEL', 'use native image coordinates')
    return xy


def _intersection(segments, sigma):
    # Each row is a unit line normal; solve for a finite VP, not an arbitrary
    # point on one line or a direction at infinity masquerading as focal length.
    if len(segments) < 2:
        raise Failure('INSUFFICIENT_LINES')
    delta = segments[:, 1] - segments[:, 0]
    length = np.linalg.norm(delta, axis=1)
    if min(length) <= 2 * sigma:
        raise Failure('DEGENERATE_LINES')
    normals = delta[:, ::-1] * [-1, 1] / length[:, None]
    middle = segments.mean(axis=1)
    rhs = np.sum(normals * middle, axis=1)
    if (np.max(abs(middle @ normals[0] - rhs[0])) <= 2 * sigma
            and np.max(abs(normals @ middle[0] - rhs)) <= 2 * sigma):
        raise Failure('DEGENERATE_LINES', 'need separated lines')
    vp, _, rank, _ = np.linalg.lstsq(normals, rhs, rcond=1e-9)
    if rank < 2:
        raise Failure('DEGENERATE_LINES', 'infinite vanishing point')
    # Error at the selected endpoints, not amplified by extrapolation to VP.
    arm = np.linalg.norm(middle - vp, axis=1)
    if np.any(arm <= sigma) or np.any(abs(normals @ vp - rhs) * length > 6 * sigma * arm):
        raise Failure('INCONSISTENT_LINES')
    return vp


def vanishing_intrinsics(directions, principal_px=None, *, pick_sigma_px=1.):
    """Square-pixel K from two or three mutually orthogonal line families.

    Two finite VPs require an independently located principal point. Three
    determine it as the orthocentre of the VP triangle. Segments are rectified.
    """
    if len(directions) not in (2, 3) or (principal_px is None and len(directions) != 3):
        raise Failure('INSUFFICIENT_INTRINSICS')
    if not (math.isfinite(pick_sigma_px) and pick_sigma_px > 0):
        raise Failure('INVALID_UNCERTAINTY')
    groups = [np.asarray(group, dtype=float) for group in directions]
    if any(g.shape[1:] != (2, 2) or not np.isfinite(g).all() for g in groups):
        raise Failure('INVALID_LINES')
    vps = np.array([_intersection(g, pick_sigma_px) for g in groups])
    if principal_px is None:
        a, b, c = vps
        normals = np.array([b - c, a - c])
        if np.linalg.cond(normals) > 1e9:
            raise Failure('DEGENERATE_LINES', 'collinear vanishing points')
        principal_px = np.linalg.solve(normals, [a @ (b - c), b @ (a - c)])
    centered = vps - principal_px
    i, j = np.triu_indices(len(vps), k=1)
    f2 = -(centered @ centered.T)[i, j]
    if min(f2) <= 0 or np.ptp(np.sqrt(f2)) > 6 * pick_sigma_px:
        raise Failure('INCONSISTENT_INTRINSICS', 'orthogonal directions required')
    return _intrinsics(math.sqrt(f2.mean()), principal_px)


def _calibrate(record, distortion):
    src = record.intrinsics
    if isinstance(src, Exif):
        return _intrinsics(record.width * src.focal_length_mm / src.sensor_width_mm, src.principal_px)
    groups = [_pixels(group, record.width, record.height) for group in src.directions]

    def calibrate(segments):
        return vanishing_intrinsics(segments, src.principal_px, pick_sigma_px=record.pick_sigma_px)

    k = calibrate(groups)
    if distortion is None or not np.any(distortion):
        return k
    # K is needed to remove lens distortion. Seed only from the measured
    # lines and re-rectify the original picks, never an intermediate image.
    for _ in range(30):
        rectified = [cv2.undistortPoints(g.reshape(-1, 1, 2), k, distortion, P=k).reshape(g.shape)
                     for g in groups]
        updated = calibrate(rectified)
        if np.max(abs(updated - k)) < 1e-6:
            return updated
        k = updated
    raise Failure('UNRESOLVED_INTRINSICS', 'vanishing calibration did not converge')


def projection_matrix(camera: CameraSpec, near: float, far: float):
    """OpenGL/Three.js clip transform (row-major; camera looks along -Z)."""
    if not 0 < near < far < math.inf:
        raise Failure('INVALID_CLIPPING')
    w, h, dz = camera.width, camera.height, far - near
    if camera.ortho_scale is not None:
        sx = 2 / camera.ortho_scale
        return np.array([[sx, 0, 0, 0], [0, sx * w / h, 0, 0],
                         [0, 0, -2 / dz, -(far + near) / dz], [0, 0, 0, 1]])
    k = _pinhole(camera)
    return np.array([[2 * k[0, 0] / w, 0, 1 - 2 * k[0, 2] / w, 0],
                     [0, 2 * k[1, 1] / h, 2 * k[1, 2] / h - 1, 0],
                     [0, 0, -(far + near) / dz, -2 * far * near / dz], [0, 0, -1, 0]])


def blender_projection(camera: CameraSpec, *, sensor_width_mm=36.):
    """Equivalent Blender render and camera parameters. Sensor width is a
    rendering gauge, not an estimate of the sensor used to take the photo.
    """
    w, h = camera.width, camera.height
    params = dict(sensor_fit='HORIZONTAL', shift_x=0., shift_y=0.)
    ratio = 1.
    if camera.ortho_scale is not None:
        params.update(type='ORTHO', ortho_scale=camera.ortho_scale)
    else:
        k = _pinhole(camera)
        if not 0 < sensor_width_mm < math.inf:
            raise Failure('INVALID_INTRINSICS')
        ratio = k[0, 0] / k[1, 1]
        params.update(type='PERSP', sensor_width=sensor_width_mm, lens=k[0, 0] * sensor_width_mm / w,
                      shift_x=(w / 2 - k[0, 2]) / w, shift_y=ratio * (k[1, 2] - h / 2) / w)
    return {'camera': params, 'render': dict(resolution_x=w, resolution_y=h, resolution_percentage=100,
                                            pixel_aspect_x=max(1., 1 / ratio), pixel_aspect_y=max(1., ratio))}


def _cv_pose(camera):
    r = _CV @ _rotation(camera.rotation).T
    return cv2.Rodrigues(r)[0].ravel(), -r @ camera.position


def project_points(camera: CameraSpec | Solution, points):
    """ENH -> native photo pixels for Solution, ideal pixels for CameraSpec."""
    distortion = None
    if isinstance(camera, Solution):
        distortion, camera = _lens(camera.distortion), camera.camera
    xyz = np.asarray(points, dtype=float)
    if xyz.ndim != 2 or xyz.shape[1] != 3 or not np.isfinite(xyz).all():
        raise Failure('INVALID_POINTS')
    local = (xyz - camera.position) @ _rotation(camera.rotation)
    if np.any(local[:, 2] >= 0):
        raise Failure('NON_POSITIVE_DEPTH')
    if camera.ortho_scale is not None:
        return local[:, :2] * [1., -1.] * (camera.width / camera.ortho_scale) + [camera.width / 2, camera.height / 2]
    k = _pinhole(camera)
    if distortion is not None:
        rv, t = _cv_pose(camera)
        return cv2.projectPoints(xyz, rv, t, k, distortion)[0].reshape(-1, 2)
    return local[:, :2] * [-k[0, 0], k[1, 1]] / local[:, 2:] + k[:2, 2]


def _errors(errors):
    return {'count': len(errors), 'rms_px': float(np.sqrt(np.mean(errors ** 2))), 'max_px': float(errors.max())}


def _facing(forward, constraint):
    if constraint is None:
        return True
    norm = np.linalg.norm(constraint.forward)
    if not norm:
        raise Failure('INVALID_FACING')
    return forward @ constraint.forward >= math.cos(math.radians(constraint.tolerance_deg)) * norm


def _planar_pose(world, picks, xyz, pixels, fit, k, distortion, record):
    _, rotations, translations, *_ = cv2.solvePnPGeneric(world, picks, k, distortion, flags=cv2.SOLVEPNP_IPPE)
    candidates, diagnostics = [], []
    for rv, t in zip(rotations, translations):
        rv, t = rv.ravel(), t.ravel()
        r = cv2.Rodrigues(rv)[0]
        depth = xyz @ r[2] + t[2]
        if not np.all(depth > 0) or not np.isfinite(t).all():
            diagnostics.append({'rejected': 'NON_POSITIVE_DEPTH'})
            continue
        if not _facing(r[2], record.facing):
            diagnostics.append({'rejected': 'FACING'})
            continue
        predicted = cv2.projectPoints(xyz, rv, t, k, distortion)[0].reshape(-1, 2)
        err = np.linalg.norm(predicted - pixels, axis=1)
        holdout = _errors(err[~fit])
        diagnostics.append({'fit': _errors(err[fit]), 'holdout': holdout})
        candidates.append((holdout['rms_px'], rv, t))
    if not candidates:
        raise Failure('NO_VALID_POSE', diagnostics)
    candidates.sort(key=lambda item: item[0])
    if len(candidates) > 1 and candidates[1][0] - candidates[0][0] <= record.pick_sigma_px:
        raise Failure('AMBIGUOUS_POSE', diagnostics)
    _, rv, t = candidates[0]
    return rv, t, diagnostics


def solve_camera(record: PhotoRecord | dict) -> Solution:
    """Fit a metric pose from independent ENH controls and native pixel picks."""
    record = PhotoRecord.model_validate(record)
    controls = record.controls
    fit = np.array([p.split == 'fit' for p in controls], dtype=bool)
    if len(controls) < 6 or fit.sum() < 4 or fit.all():
        raise Failure('INSUFFICIENT_CONTROL_POINTS', 'need six or more, including fit and holdout')
    if any(len({getattr(p, field) for p in controls}) != len(controls) for field in ('id', 'xyz_m', 'pixel')):
        raise Failure('DUPLICATE_CONTROL_POINTS')
    xyz = np.array([p.xyz_m for p in controls])
    pixels = _pixels([p.pixel for p in controls], record.width, record.height)
    world, picks = xyz[fit], pixels[fit]
    rank = np.linalg.matrix_rank(world - world.mean(axis=0))
    if rank < 2 or np.linalg.matrix_rank(picks - picks.mean(axis=0)) < 2:
        raise Failure('DEGENERATE_CONTROL_POINTS')
    if rank == 3 and fit.sum() < 5:
        raise Failure('INSUFFICIENT_CONTROL_POINTS', 'nonplanar controls require at least five fit points')
    distortion = _lens(record.distortion)
    try:
        k = _calibrate(record, distortion)
        if rank == 2:
            rv, t, candidates = _planar_pose(world, picks, xyz, pixels, fit, k, distortion, record)
        else:
            ok, rv, t = cv2.solvePnP(world, picks, k, distortion, flags=cv2.SOLVEPNP_SQPNP)
            if not ok:
                raise Failure('CAMERA_SOLVE_FAILED')
            candidates = []
        # Never use validation picks in the nonlinear refinement.
        rv, t = cv2.solvePnPRefineLM(world, picks, k, distortion, rv, t)
        rv, t = rv.ravel(), t.ravel()
        image, jac = cv2.projectPoints(xyz, rv, t, k, distortion)
    except cv2.error as exc:
        raise Failure('CAMERA_SOLVE_FAILED', str(exc)) from exc
    r = cv2.Rodrigues(rv)[0]
    depth = xyz @ r[2] + t[2]
    if not np.all(depth > 0):
        raise Failure('NON_POSITIVE_DEPTH')
    if not _facing(r[2], record.facing):
        raise Failure('INVALID_FACING')
    predicted = image.reshape(-1, 2)
    err = np.linalg.norm(predicted - pixels, axis=1)
    if not np.all(err <= record.tolerance_px):
        raise Failure('REPROJECTION_ERROR', {'fit': _errors(err[fit]), 'holdout': _errors(err[~fit])})
    j = jac[np.repeat(fit, 2), :6]
    if np.linalg.matrix_rank(j) != 6:
        raise Failure('DEGENERATE_CONTROL_POINTS')
    inverse = np.linalg.pinv(j)
    covariance = record.pick_sigma_px ** 2 * (inverse @ inverse.T)
    pos = -r.T @ t
    camera = CameraSpec(id=record.photo_id, name=record.photo_id, asset_id=record.asset_id, photo_id=record.photo_id,
                        position=pos, rotation=r.T @ _CV, width=record.width, height=record.height,
                        intrinsics=k, target=pos + r[2] * depth[fit].mean())
    residuals = [{'id': p.id, 'split': p.split, 'predicted_px': uv.tolist(), 'error_px': float(e), 'depth_m': float(z)}
                 for p, uv, e, z in zip(controls, predicted, err, depth)]
    return Solution(camera=camera, method='IPPE' if rank == 2 else 'SQPNP', distortion=record.distortion,
                    relative_sigma=record.scale.relative_sigma, pick_sigma_px=record.pick_sigma_px,
                    fit=_errors(err[fit]), holdout=_errors(err[~fit]), pose_covariance=covariance.tolist(),
                    residuals=residuals, candidates=candidates)


def measure_vertical(camera: Solution | CameraSpec, base_xy: Vec2, top_pixel: Vec2, *, base_h_m=0.,
                     pick_sigma_px=None, relative_sigma=None):
    """Closest approach of a forward ray and the ENH vertical through base_xy.

    base_h_m is the local surface elevation, not an assumed campus-wide grade.
    A bare ideal CameraSpec needs explicit pick and relative scale sigmas.
    Propagation is first order, conditional on K and the chosen ground point.
    """
    observation = camera
    covariance = distortion = None
    if isinstance(camera, Solution):
        covariance = np.asarray(camera.pose_covariance)
        distortion = _lens(camera.distortion)
        pick_sigma_px = camera.pick_sigma_px if pick_sigma_px is None else pick_sigma_px
        relative_sigma = camera.relative_sigma if relative_sigma is None else relative_sigma
        camera = camera.camera
    if any(v is None or not 0 < v < math.inf for v in (pick_sigma_px, relative_sigma)):
        raise Failure('INVALID_UNCERTAINTY')
    k = _pinhole(camera)
    pixel = _pixels(top_pixel, camera.width, camera.height)
    base = np.asarray(base_xy, dtype=float)
    if base.shape != (2,) or pixel.shape != (2,) or not np.isfinite(base).all() or not math.isfinite(base_h_m):
        raise Failure('INVALID_VERTICAL')
    rv, t = _cv_pose(camera)
    pose = np.r_[rv, t]

    def intersect(uv, rt):
        r = cv2.Rodrigues(rt[:3])[0]
        origin = -r.T @ rt[3:]
        xy = cv2.undistortPoints(uv.reshape(1, 1, 2), k, distortion).ravel()
        direction = r.T @ np.r_[xy, 1.]
        d = direction[:2]
        if d @ d < 1e-12:
            raise Failure('DEGENERATE_VERTICAL', 'ray parallel to vertical')
        distance = (base - origin[:2]) @ d / (d @ d)
        if distance <= 0:
            raise Failure('NON_POSITIVE_DEPTH')
        return origin + direction * distance

    point = intersect(pixel, pose)
    height = point[2] - base_h_m
    if height <= 0:
        raise Failure('INVALID_VERTICAL', 'top below base')
    pick = np.array([(intersect(pixel + du, pose)[2] - intersect(pixel - du, pose)[2]) / 2
                     for du in np.eye(2) * pick_sigma_px])
    scale_error = height * relative_sigma
    pose_variance = None
    if covariance is not None:
        step = 1e-6
        gradient = np.array([(intersect(pixel, pose + dp)[2] - intersect(pixel, pose - dp)[2]) / (2 * step)
                             for dp in np.eye(6) * step])
        pose_variance = max(0., gradient @ covariance @ gradient)
    gap = np.linalg.norm(point[:2] - base)
    projected = project_points(observation, [[*base, point[2]]])[0]
    return {'height_m': float(height), 'top_h_m': float(point[2]), 'ray_gap_m': float(gap),
            'reprojection_px': float(np.linalg.norm(projected - pixel)),
            'pick_sigma_px': pick_sigma_px, 'top_pick_sigma_m': float(np.linalg.norm(pick)),
            'pose_pick_sigma_m': None if pose_variance is None else math.sqrt(pose_variance),
            'scale_sigma_m': float(scale_error),
            'conditional_sigma_m': math.sqrt(pick @ pick + scale_error ** 2 + (pose_variance or 0.)),
            'limits': 'First order; fixed intrinsics and base. Ray gap is a separate residual, not survey accuracy.'}


_UNIT_M = {'Millimeters': 0.001, 'Centimeters': 0.01, 'Meters': 1., 'Kilometers': 1000.,
           'Inches': 0.0254, 'Feet': 0.3048, 'Miles': 1609.344}


def import_fspy(path: str | Path, *, camera_id='fspy', origin_m: Vec3 = (0., 0., 0.),
                basis: Mat3 = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))) -> CameraSpec:
    """Read fSpy v1 without loading the embedded image or changing scene units.

    origin_m and basis register the source world in ENH. Identity is only
    appropriate for an fSpy project already aligned to the campus axes/origin.
    """
    with Path(path).open('rb') as f:
        size = f.seek(0, 2)
        f.seek(0)
        header = f.read(16)
        if len(header) != 16:
            raise Failure('INVALID_FSPY_LENGTH')
        magic, version, state_len, image_len = struct.unpack('<4I', header)
        if magic != 2037412710 or version != 1:
            raise Failure('INVALID_FSPY_HEADER')
        if (not 0 < state_len <= 4 << 20 or not 0 < image_len <= 100 << 20
                or size != 16 + state_len + image_len):
            raise Failure('INVALID_FSPY_LENGTH')
        try:
            state = json.loads(f.read(state_len).decode('utf-8'))
        except (ValueError, RecursionError) as exc:
            raise Failure('INVALID_FSPY_STATE') from exc
    if not isinstance(state, dict) or not isinstance(state.get('cameraParameters'), dict):
        raise Failure('MISSING_CAMERA_PARAMETERS')
    settings = state.get('calibrationSettingsBase')
    if not isinstance(settings, dict):
        raise Failure('INVALID_SCALE')
    # New fSpy projects have a distance and a metric unit even when no
    # reference is active. Only a selected axis applies that scale to the pose.
    axis, distance = settings.get('referenceDistanceAxis'), settings.get('referenceDistance')
    unit = settings.get('referenceDistanceUnit')
    if (not isinstance(unit, str) or unit not in _UNIT_M
            or axis not in ('xPositive', 'xNegative', 'yPositive', 'yNegative', 'zPositive', 'zNegative')
            or type(distance) not in (float, int) or not 0 < distance < math.inf):
        raise Failure('INVALID_SCALE', 'active fSpy reference and known unit required')
    params = state['cameraParameters']
    try:
        w, h = params['imageWidth'], params['imageHeight']
        angle = params['horizontalFieldOfView']
        pp = params['principalPoint']
        principal = np.array([pp['x'], pp['y']], dtype=float)
        transform = np.asarray(params['cameraTransform']['rows'], dtype=float)
    except (KeyError, ValueError, TypeError, OverflowError) as exc:
        raise Failure('INVALID_CAMERA_PARAMETERS') from exc
    if (type(w) is not int or type(h) is not int or not 0 < w <= 2**31 - 1 or not 0 < h <= 2**31 - 1
            or type(angle) not in (float, int) or not 0 < angle < math.pi or principal.shape != (2,)
            or transform.shape != (4, 4) or not np.isfinite(transform).all()
            or not np.allclose(transform[3], [0, 0, 0, 1], atol=1e-8, rtol=0)):
        raise Failure('INVALID_CAMERA_PARAMETERS')
    axes = _rotation(basis)
    rotation = axes @ _rotation(transform[:3, :3])
    position = origin_m + axes @ transform[:3, 3] * _UNIT_M[unit]
    # fSpy image-plane y points up; its coordinates use half the longer side.
    pixel = (np.array([w, h]) + principal * [1, -1] * max(w, h)) / 2
    k = _intrinsics(w / (2 * math.tan(angle / 2)), pixel)
    return CameraSpec(id=camera_id, name=Path(path).stem, width=w, height=h, position=position,
                      rotation=rotation, intrinsics=k, target=position - rotation[:, 2])


def _load_photo(photo_id, refs, project):
    path = confined(STUDIO / 'survey', f'photo-{identifier(photo_id)}.json')
    if not path.is_file():
        raise Failure('MISSING_SOURCE', photo_id)
    record = PhotoRecord.model_validate_json(path.read_bytes())
    if record.photo_id != photo_id:
        raise Failure('PHOTO_ID_MISMATCH', photo_id)
    checksums = {}
    for key in dict.fromkeys([photo_id, *record.scale.source_ids]):
        source = refs.get(key)
        if source is None:
            raise Failure('MISSING_SOURCE', key)
        check_source(source, project)
        raw = source_path(source)
        if not raw.is_file():
            raise Failure('MISSING_SOURCE', key)
        if sha(raw) != source.sha256:
            raise Failure('STALE_INPUT', key)
        checksums[key] = source.sha256
    if refs[photo_id].kind != 'photo':
        raise Failure('INVALID_PHOTO', photo_id)
    if not any(checksums[key] != checksums[photo_id] for key in record.scale.source_ids):
        raise Failure('INVALID_SCALE', 'independent metric reference required')
    with Image.open(source_path(refs[photo_id])) as image:
        if image.size != (record.width, record.height):
            raise Failure('NATIVE_SIZE_MISMATCH', photo_id)
        if isinstance(record.intrinsics, Exif):
            exif = image.getexif()
            focal = exif.get_ifd(0x8769).get(0x920A, exif.get(0x920A))
            if not focal or not math.isclose(float(focal), record.intrinsics.focal_length_mm, rel_tol=1e-6):
                raise Failure('EXIF_MISMATCH', 'missing or inconsistent native FocalLength')
    return record, checksums


def camera_solve(photo_id: str) -> ToolResult:
    """Solve one photo, retaining native observations and separate repeat views."""
    key = identifier(photo_id)
    refs, project = index(), read(STUDIO / 'project.json')
    record, checksums = _load_photo(key, refs, project)
    inputs = {key: {'record': record.model_dump(mode='json'), 'sources': checksums}}
    solutions = {key: solve_camera(record)}
    rows, errors = {}, []
    warnings = ['Metric uncertainties are conditional on the supplied scale, camera calibration and base.']
    for pick in record.verticals:
        if pick.id in rows:
            raise Failure('DUPLICATE_VERTICAL', pick.id)
        measurements = {}
        seen = set()
        for view in [key, *pick.repeat_photo_ids]:
            if view not in solutions:
                other, hashes = _load_photo(view, refs, project)
                inputs[view] = {'record': other.model_dump(mode='json'), 'sources': hashes}
                solutions[view] = solve_camera(other)
            source_hash = inputs[view]['sources'][view]
            if source_hash in seen:
                raise Failure('DUPLICATE_VIEW', view)
            seen.add(source_hash)
            matches = [p for p in inputs[view]['record']['verticals'] if p['id'] == pick.id]
            if (len(matches) != 1 or tuple(matches[0]['base_m']) != pick.base_m
                    or solutions[view].camera.asset_id != record.asset_id):
                raise Failure('VERTICAL_MISMATCH', view)
            measurements[view] = measure_vertical(solutions[view], pick.base_m[:2], matches[0]['top_pixel'],
                                                  base_h_m=pick.base_m[2])
            if measurements[view]['reprojection_px'] > inputs[view]['record']['tolerance_px']:
                errors.append(f'VERTICAL_REPROJECTION_ERROR: {view}/{pick.id}')
        heights = [m['height_m'] for m in measurements.values()]
        rows[pick.id] = {'views': measurements, 'spread_m': max(heights) - min(heights) if len(heights) > 1 else None}
    for view, result in solutions.items():
        if result.distortion is None:
            warnings.append(f'{view}: unknown distortion, pinhole residuals only')
        elif any(result.distortion):
            warnings.append(f'{view}: use a rectified photo for comparison with the ideal CameraSpec')
        if sum('holdout' in candidate for candidate in result.candidates) > 1:
            warnings.append(f'{view}: holdout participates in planar disambiguation, not independent pose accuracy')
    checksum = digest(inputs)
    report = confined(BUILD / 'reviews', f'camera/{key}/{checksum}.json')
    atomic(report, {'schema_version': 1, 'input_digest': checksum, 'inputs': inputs, 'warnings': warnings, 'errors': errors,
                    'solutions': {i: s.model_dump(mode='json') for i, s in solutions.items()}, 'verticals': rows})
    primary = solutions[key]
    return ToolResult(passed=not errors, input_digest=checksum, warnings=warnings, errors=errors,
                      artifacts={'report': str(report.relative_to(BUILD.parent)), 'fit': primary.fit,
                                 'holdout': primary.holdout, 'camera': primary.camera.model_dump(mode='json'),
                                 'verticals': rows})
