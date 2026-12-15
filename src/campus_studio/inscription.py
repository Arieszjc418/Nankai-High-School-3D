"""Lettering in the plane of each inscription. Units are ems; Y points up."""
from functools import cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import shapely as sh

from .core import ROOT

BRUSH = ROOT / 'assets/fonts/MaShanZheng-Regular.ttf'
BRUSH_CREDIT = '题字按马善政楷书（Ma Shan Zheng，SIL OFL 1.1）重排，非原笔迹。'
TRADITIONAL = ROOT / 'assets/fonts/LXGWWenKai-Medium.ttf'
TRADITIONAL_CREDIT = '繁体题字按霞鹜文楷 Medium（SIL OFL 1.1）重排，非原笔迹。'
EM = 448


@cache
def _font(path):
    return ImageFont.truetype(str(path), EM)


def brush(ch):
    return _outline(ch, BRUSH, 0)


def traditional(ch):
    return _outline(ch, TRADITIONAL, 4)


@cache
def _outline(ch, path, weight):
    """Return centred CCW triangles; keep counters, dot strokes and natural character widths."""
    if ch.isspace():
        return ()
    font = _font(path)
    if bytes(font.getmask(ch)) == bytes(font.getmask('\u0378')):
        raise ValueError(f'Missing inscription glyph: {ch}')
    ink = Image.new('L', (EM * 2, EM * 2))
    ImageDraw.Draw(ink).text((EM, EM), ch, 255, font, anchor='mm', stroke_width=weight)
    left, top, right, bottom = ink.getbbox()
    cx, cy = (left + right) / 2, (top + bottom) / 2
    outlines, _ = cv2.findContours(cv2.threshold(np.asarray(ink), 120, 255, cv2.THRESH_BINARY)[1],
                                   cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    shape = sh.Polygon()
    for outline in outlines:
        points = cv2.approxPolyDP(outline, 1.25, True)[:, 0, :]
        if len(points) >= 3:
            shape = shape.symmetric_difference(sh.Polygon(points).buffer(0))
    tris = sh.constrained_delaunay_triangles(shape)
    return tuple(tuple(((x - cx) / EM, (cy - y) / EM)
                       for x, y in sh.orient_polygons(t, exterior_cw=True).exterior.coords[:3])
                 for t in tris.geoms if t.area > .03)
