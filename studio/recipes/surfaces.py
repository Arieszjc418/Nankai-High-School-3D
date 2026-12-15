"""Original design textures. Lengths inside the generators, including relief, are mm."""
from dataclasses import dataclass
from functools import cache
from math import tau

import numpy as np
from PIL import Image

# Physical size of the repeat in metres, also used by the UV assignment in finishes.
SIZES = {
    'brick': (2, 1.2), 'stone': (3.2, 2.4), 'paving': (4.8, 4.8), 'cement': (6.4, 6.4),
    'tile': (2.4, 2.4), 'zinc': (4.8, 4.8), 'turf': (6, 6), 'grit': (3.2, 3.2),
    'wood': (2, 1.6), 'road': (7, 7), 'plaster': (4, 4), 'granite': (3.2, 2.4),
    'cast': (.42, .42), 'honed': (1.55, 1.55),
}
_PIXELS = {'brick': (512, 256), 'paving': (384, 384), 'stone': (384, 288)}


def _ramp(x, lo, hi):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


class _Field:
    """A periodic patch sampled at texel centres. Each style owns its random stream."""

    def __init__(self, style):
        self.style = style
        w, h = _PIXELS.get(style, (256, 256))
        self.width, self.height = (m * 1000 for m in SIZES[style])
        self.dx, self.dy = self.width / w, self.height / h
        self.x = (np.arange(w, dtype='f') + .5)[None, :] * self.dx
        self.y = (np.arange(h, dtype='f') + .5)[:, None] * self.dy
        self.fx = np.fft.rfftfreq(w, self.dx).astype('f')[None, :]
        self.fy = np.fft.fftfreq(h, self.dy).astype('f')[:, None]
        self.rng = np.random.default_rng(int.from_bytes(style.encode()))
        self.grain = self.rng.standard_normal((h, w), dtype='f')

    def noise(self, sx, sy=None, slope=0):
        """Gaussian-filtered white noise on the torus, optionally sheared along bedding."""
        spectrum = np.fft.rfft2(self.rng.standard_normal(self.grain.shape, dtype='f'))
        k2 = ((self.fx + slope * self.fy) * sx) ** 2 + (self.fy * (sy or sx)) ** 2
        spectrum *= np.exp(-2 * k2)
        spectrum[0, 0] = 0
        a = np.fft.irfft2(spectrum)
        return a / a.std()

    def variation(self, cols, rows, col, row):
        values = self.rng.standard_normal((rows, cols), dtype='f').clip(-2, 2)
        return values[row % rows, col % cols]


@dataclass
class _Layers:
    # Colour offsets in sRGB code values; no directional light baked into the pigment.
    value: np.ndarray
    warmth: np.ndarray
    relief: np.ndarray
    roughness: np.ndarray  # deviation from the material swatch, in 1/255 units
    occlusion: np.ndarray  # fraction occluded
    mortar: np.ndarray | None = None


def _masonry(f):
    # Running bond, dry-hung panels, worn square flags and roof control joints.
    # Counts, joint width, bevel, insertion depth, laying irregularity.
    nx, ny, gap, bevel, depth, jitter = {
        'brick': (8, 16, 10, 4, 5, 1.6), 'stone': (4, 6, 6, 4, 6, .45),
        'paving': (8, 8, 7, 8, 8, 1.3), 'cement': (4, 4, 9, 12, 6, 1.5),
    }[f.style]
    brick = f.style == 'brick'
    w, h = f.width / nx, f.height / ny
    warp = f.noise(145, 94)
    y = f.y + .37 * h + jitter * (.55 * warp + .22 * f.grain)
    row = np.floor(y / h).astype(np.int32)
    x = f.x + .29 * w + jitter * f.noise(83, 174)
    if brick:
        x += w * .5 * (row % 2) + f.variation(1, ny, 0, row) * 3 + 2.1 * f.noise(583, 204)
    col = np.floor(x / w).astype(np.int32)
    block = f.variation(nx, ny, col, row)
    batch = f.variation(nx, ny, col, row)
    # Rounded arrises, intermittent edge spalls. Integrate thin joints over one
    # pixel so a 6 mm reveal doesn't turn into a whole missing course in a mip.
    u = .5 * w - np.abs(x % w - .5 * w)
    v = .5 * h - np.abs(y % h - .5 * h)
    d = np.minimum(u, v) - np.maximum(0, 2 * bevel - np.abs(u - v)) ** 2 / (8 * bevel)
    pitch = np.where(u < v, f.dx, f.dy)
    chips = _ramp(f.noise(5 * bevel + 24) + .4 * f.grain, 1.1, 2.8)
    half = gap * .5 + jitter * (.39 * warp + 2.6 * chips)
    joint = np.clip(.5 + (half - d) / pitch, 0, 1) - np.clip(.5 - (half + d) / pitch, 0, 1)
    reveal = _ramp(d - half, bevel + .45 * pitch, -.55 * pitch)
    rim = _ramp(d - half, 3.5 * bevel, 0)
    cloud = f.noise(740, 530)
    pores = _ramp(-f.grain + .38 * warp, 1.5, 3.2)
    ao = .22 * reveal + .07 * pores
    rough = 4 * block + 5 * warp + 3 * cloud + 26 * rim + 13 * pores
    z = (.75 * batch - depth * reveal) - rim * chips * jitter
    if brick:
        # Kiln colour, fine drag marks in the clay and a little lime at the edges.
        drag = f.noise(108, 22, .03)
        lime = _ramp(cloud + .55 * warp, .9, 2.4) * rim
        firing = _ramp(batch + .58 * warp + .3 * drag, -.8, 1.6)
        face = 9 * block + 3 * cloud + 4 * warp + 3 * drag + 4 * f.grain - 18 * pores
        face += 18 * lime - 9 * firing - 7 * rim * chips
        value = face * (1 - joint) + (6 * f.grain + 4 * cloud + 3 * warp) * joint
        warm = (3 * batch + 1.4 * warp - 5 * lime + 2 * firing) * (1 - joint)
        z += .4 * warp + .21 * drag + .14 * f.grain - .8 * pores
        return _Layers(value, warm, z, rough, ao, joint)
    if f.style == 'stone':
        # Bands are cut off at slab edges rather than running through the joints.
        beds = f.noise(910, 112, -.12) + .36 * warp + .8 * batch
        fossil = _ramp(np.abs(beds), .34, .04) * _ramp(cloud, -.55, 1.4)
        value = 4 * block + 2.4 * cloud + 3.2 * beds + 9 * fossil - 13 * pores + 2.6 * f.grain
        warm = 1.6 * batch + 1.1 * beds
        z += .27 * warp - .65 * pores + .12 * f.grain
    else:
        wear = _ramp(cloud + .48 * f.noise(245), -.7, 1.2) * (1 - rim)
        grit = f.noise(68)
        # Walking polishes the crowns; shelter under the bevel retains silt.
        silt = rim * _ramp(warp + .55 * cloud, -1.1, 1.3)
        value = 4 * block + 2.6 * cloud + 3 * warp + (5 - 2 * wear) * f.grain + 3 * grit
        value += 4 * wear - 11 * silt - 15 * pores
        warm = 1.8 * batch + 1.4 * cloud + 2 * silt
        rough -= 22 * wear
        z += .64 * warp + (.55 - .29 * wear) * grit - 1.3 * pores + .24 * f.grain
        if f.style == 'cement':
            # A faint tide mark where water evaporated on the flat roof.
            pool = f.noise(1740) + .26 * warp + .12 * grit
            value -= 6 * _ramp(pool, -.5, -1.4) + 8 * _ramp(np.abs(pool + .8), .31, .03)
    return _Layers(value - 48 * joint, warm, z, rough, ao)


def _granite(f):
    # Unjointed rock: folded mineral bands, quartz lenses and clusters of dark mica.
    fold = f.noise(1540, 468, -.31)
    crystals = f.noise(79, 47, -.21)
    band = fold + .46 * f.noise(470, 129, -.32) + .13 * crystals
    quartz = _ramp(np.abs(band - .3), .3, .025) * _ramp(crystals + .4 * f.grain, -1.4, .9)
    mica = _ramp(.84 * f.grain - .65 * crystals + .24 * fold, 1.15, 2.45)
    feldspar = f.noise(231, 150, -.24)
    value = 4 * band + 4 * feldspar + 5 * crystals + 17 * quartz - 36 * mica + 6 * f.grain
    warm = 2.6 * feldspar + 1.2 * fold - 3 * quartz
    z = 3 * fold + 1.6 * feldspar + .82 * crystals + .52 * f.grain + .95 * quartz - 1.5 * mica
    return _Layers(value, warm, z, 6 * feldspar + 5 * crystals - 17 * quartz - 11 * mica, .05 * mica)


def _honed(f):
    # Flutes and bed joints are modelled. Do not stamp rectangular masonry
    # or an extra grout normal over a turned, honed drum.
    strata = f.noise(820, 193, -.07) + .38 * f.noise(307, 71, .15)
    grain = f.noise(41, 29) + .74 * f.grain
    specks = _ramp(-grain, 1.85, 3.3)
    relief = .24 * strata + .067 * grain - .16 * specks
    return _Layers(2.54 * strata + 1.83 * grain - 9 * specks, .63 * strata,
                   relief, 3 * grain + 6 * specks, .026 * specks)


def _plaster(f):
    wash = f.noise(1030)
    trowel = f.noise(460, 154, -.21) + .44 * f.noise(227, 81, .28)
    nap = f.noise(65)
    pinholes = _ramp(-f.grain + .2 * trowel, 2.1, 3.6)
    value = 1.65 * wash + 1.25 * trowel + 1.2 * nap + 1.35 * f.grain - 11 * pinholes
    z = .49 * trowel + .23 * nap + .12 * f.grain - .48 * pinholes
    return _Layers(value, .74 * wash, z, 4.5 * trowel + 3 * nap + 9 * pinholes, .045 * pinholes)


def _aggregate(f):
    rubber = f.style == 'grit'
    patch = f.noise(813) + .66 * f.noise(259)
    clusters = f.noise(53 if rubber else 113)
    flakes = .87 * f.grain + .46 * clusters
    chips = _ramp(flakes, .85, 2.35)
    pits = _ramp(-flakes, 1.1, 2.4)
    value = 7 * flakes + 12 * chips - 13 * pits + 2.2 * patch
    z = .7 * flakes + .63 * chips - 1.4 * pits
    rough = 4 * patch - 10 * chips + 12 * pits + 4 * clusters
    if not rubber:
        # Thin, broken shrinkage cracks; do not draw continuous contour lines.
        fault = f.noise(1890) + .31 * f.noise(478) + .08 * clusters
        cracks = _ramp(np.abs(fault), .16, .01) * _ramp(patch, .1, 1.8)
        value += 2.4 * patch + 6 * chips - 29 * cracks
        pits += cracks
        z = 1.6 * z + 1.1 * patch - 3 * cracks
    return _Layers(value, 1.4 * patch + chips, z, rough, .08 * pits)


def _roof(f):
    sheet = f.style == 'zinc'
    nx, ny = (12, 1) if sheet else (16, 9)
    x = f.x / f.width * nx + .21
    y = f.y / f.height * ny + .32
    col = x.astype(np.int32)
    if not sheet:
        y = y + .032 * f.variation(nx, 1, col, 0)
    row = y.astype(np.int32)
    panel = f.variation(nx, ny, col, row)
    u = np.abs(x % 1 - .5)
    rain = f.noise(135, 1200)
    bloom = f.noise(745) + .52 * f.noise(187)
    if sheet:
        # Rolled standing seam, shallow stiffeners and very slight oil canning.
        rib = _ramp(u, .074, .017)
        groove = _ramp(np.abs(u - .225), .055, .004)
        z = 24 * rib + 3.5 * groove + 1.3 * rain + .23 * f.grain
        value = 3 * panel + 1.6 * rain + 1.4 * bloom + 1.35 * f.grain
        ao = .085 * _ramp(np.abs(u - .075), .07, 0) + .01 * groove
        return _Layers(value, .7 * bloom, z, 6 * rain + 4 * bloom - 9 * rib, ao)
    # Barrel cap over a shallow pan. Each course overlaps the one below.
    v = y % 1
    cap = _ramp(u / (1 + .075 * (v - .5)), .28, .015)
    lap = _ramp(v, .126, .012)
    trough = _ramp(u, .17, .49)
    z = 27 * cap - 9 * trough + 13 * v + .76 * panel + .42 * f.grain
    value = 6 * panel + 3 * rain + 3 * bloom + 4 * f.grain - 15 * lap - 6 * trough
    return _Layers(value, 2 * panel + bloom, z, 4 * bloom + 6 * panel + 11 * trough, .22 * lap + .055 * trough)


def _wood(f):
    sweep = f.noise(1520, 385) + .29 * f.noise(635, 195)
    fibres = f.noise(265, 27, .007)
    phase = 43 * f.y / f.height + .57 * sweep + .05 * fibres
    knots = np.zeros_like(phase)
    for cx, cy, size in f.rng.uniform((0, 0, 15), (f.width, f.height, 34), (6, 3)):
        dx = ((f.x - cx + f.width / 2) % f.width - f.width / 2) / (2 * size)
        dy = ((f.y - cy + f.height / 2) % f.height - f.height / 2) / size
        r2 = dx * dx + dy * dy
        phase -= .78 * dy * np.exp(-.27 * r2)
        knots += np.exp(-1.9 * r2)
    latewood = _ramp(np.cos(tau * phase), .04, .96)
    vessels = _ramp(f.noise(143, 19, -.01), 1.1, 2.6)
    value = 3.6 * sweep + 4 * fibres - 14 * latewood - 16 * vessels - 27 * knots + 2 * f.grain
    z = .09 * fibres - .16 * latewood - .32 * vessels + .055 * f.grain
    return _Layers(value, 1.6 * sweep + 1.4 * fibres, z, 4 * sweep + 5 * fibres + 13 * vessels, .04 * vessels)


def _turf(f):
    # At 23 mm per sample the visible units are tufts, not individual blades.
    density = f.noise(951, 648) + .68 * f.noise(275)
    lean = _ramp(f.noise(351), -1.35, 1.35)
    sweep = lean * f.noise(93, 52, -.74) + (1 - lean) * f.noise(97, 49, .83)
    tufts = .73 * f.noise(57, 108) + .61 * sweep
    straw = _ramp(tufts + .59 * f.grain - .39 * density, .9, 2.4)
    value = 4 * density + 8 * tufts + 8 * f.grain + 14 * straw
    warm = -2.6 * density + 7 * straw
    z = 3.9 * tufts + 2.4 * f.grain + 2 * density
    return _Layers(value, warm, z, 5 * tufts + 6 * density, .1 * _ramp(-tufts, .1, 2))


def _cast(f):
    # Chasing marks and sand pits in the bronze, below the sculpted garment folds.
    marks = f.noise(9, 28, -.22)
    oxide = f.noise(128) + .4 * f.noise(35)
    pores = _ramp(f.grain, 1.35, 2.7)
    z = .23 * marks + .083 * f.grain - .32 * pores
    return _Layers(2.7 * oxide + 1.5 * marks - 4 * pores, -1.9 * oxide, z,
                   6 * marks + 8 * oxide + 12 * pores, .065 * pores)


_BUILD = {
    'brick': _masonry, 'stone': _masonry, 'paving': _masonry, 'cement': _masonry,
    'granite': _granite, 'plaster': _plaster, 'grit': _aggregate, 'road': _aggregate,
    'zinc': _roof, 'tile': _roof, 'wood': _wood, 'turf': _turf, 'cast': _cast, 'honed': _honed,
}


def _image(rgb):
    return Image.fromarray(np.rint(rgb).clip(0, 255).astype('uint8'))


@cache
def _tile(style):
    f = _Field(style)
    layers = _BUILD[style](f)
    z = layers.relief
    left, right = np.roll(z, 1, 1), np.roll(z, -1, 1)
    up, down = np.roll(z, 1, 0), np.roll(z, -1, 0)
    # Image rows run down, tangent V runs up. Central differences wrap at both seams.
    nx = (left - right) / (2 * f.dx)
    ny = (down - up) / (2 * f.dy)
    nz = 127.5 / np.sqrt(1 + nx * nx + ny * ny)
    normal = _image(127.5 + np.stack((nx * nz, ny * nz, nz), axis=-1))
    cavity = ((left + right - 2 * z) / f.dx + (up + down - 2 * z) / f.dy) * .055
    ao = 255 - 8 * np.rint(255 / 8 * (layers.occlusion + cavity.clip(0, .12)))
    rough = 5 * np.rint((layers.roughness - layers.roughness.mean()) / 5)
    # Keep the mean close to the swatch even for red bricks with pale mortar.
    tone = np.rint(layers.value - layers.value.mean())
    warmth = np.rint(layers.warmth - layers.warmth.mean())
    pigment = np.stack((tone + warmth, tone, tone - warmth), axis=-1).astype(np.int16)
    return pigment, layers.mortar, normal, ao.astype('uint8'), rough.astype(np.int16)


@cache
def _orm(style, roughness, metallic):
    _, _, _, ao, delta = _tile(style)
    data = np.empty((*ao.shape, 3), dtype='uint8')
    data[..., 0] = ao
    data[..., 1] = np.clip(round(roughness * 255) + delta, 0, 255)
    data[..., 2] = round(metallic * 255)
    return Image.fromarray(data)


def maps(style: str, rgb: tuple, roughness: float, metallic: float) -> tuple[Image.Image, Image.Image, Image.Image]:
    """8-bit sRGB swatch → albedo, OpenGL normal and packed AO/roughness/metal.

    Treat the returned normal and ORM images as read-only: all colourways share them.
    """
    pigment, mortar, normal, _, _ = _tile(style)
    base = np.asarray(rgb, dtype=np.int16)
    colour = pigment + base
    if mortar is not None:
        contrast = np.array((160, 153, 142), dtype='f') - base
        colour += np.rint((mortar - mortar.mean())[..., None] * contrast).astype(np.int16)
    albedo = Image.fromarray(colour.clip(0, 255).astype('uint8'))
    return albedo, normal, _orm(style, roughness, metallic)
