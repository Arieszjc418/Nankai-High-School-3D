"""Printed atlas annotations. This overlay is not a ground model or a navigation surface."""
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .core import ROOT, STUDIO, read

INK = '#29212c'
MUTED = '#635b66'
PURPLE = '#672a68'
RULE = '#bfb5be'
PAPER = '#f6f5f0'


@lru_cache
def font(size, face):
    return ImageFont.truetype(ROOT / 'assets/fonts' / f'Atlas{face}.woff2', size)


def backdrop(render,cam,manifest):
    w,h=render.size;ppm=w/cam['ortho_scale']
    axes=np.array(cam['rotation'])[:,:2]*[ppm,-ppm]
    def pixel(p):
        return tuple(int(round(d)) for d in ((np.subtract(p,cam['target']) @ axes)+[w/2,h/2]))
    plate=Image.new('RGB',(w,h),PAPER);d=ImageDraw.Draw(plate)
    # Show the distinction between the OSM study area and the visible, supported model.
    for feature in manifest.map:
        if not feature.asset_id.endswith('-boundary'):continue
        polygon=[pixel((x,-z,0)) for x,z in feature.rings[0]]
        d.polygon(polygon,fill='#e3e9e3',outline='#869e98',width=2)
    for e in range(-260,60,20):
        for n in range(-400,141,20):
            x,y=pixel((e,n,0))
            if 120<y<h-112:d.rectangle((x-1,y-1,x+1,y+1),fill='#ccd3cf')
    # The empty print margin samples the world colour. A single corner pixel
    # can be an outlier after Cycles denoising and mask the entire map.
    values=np.asarray(render)
    background=np.median(values[:16],axis=(0,1)).astype(np.int16)
    mask=Image.fromarray((np.abs(values-background).max(2)>4).astype(np.uint8)*255)
    plate.paste(render,mask=mask)
    return plate,pixel,ppm


def annotate(path,cam,manifest,records):
    with Image.open(path) as source:
        plate,pixel,ppm=backdrop(source.convert('RGB'),cam,manifest)
    w,h=plate.size
    d=ImageDraw.Draw(plate)
    def text(x, y, s, size, color=INK, face='Serif', anchor='lt'):
        d.text((x, y), s, font=font(size, face), fill=color, anchor=anchor)

    def rule(y):
        d.line((56, y, w - 56, y), fill=RULE, width=2)

    overview = cam['id'] == 'campus'
    text(56, 29, '天津南开中学', 44, PURPLE, 'Wordmark')
    d.line((341, 32, 341, 68), fill=RULE, width=2)
    text(367, 39, '双院建筑图志', 26)
    section = '01   /   AXONOMETRIC' if overview else '02   /   SITE PLAN'
    text(w - 56, 42, 'NANKAI  ATLAS      ·      ' + section, 22, MUTED, anchor='rt')
    rule(97)
    if overview:
        text(56, 147, '南北两院', 76)
        text(59, 251, '南开四马路 22 号与 36 号', 28, PURPLE)
        text(59, 301, '自东向西    /    平行投影', 22, MUTED, 'Sans')
        for x, name, en, caption in [
            (56, '南院', 'SOUTH', '教学楼群、体育馆与田径场'),
            (w - 431, '北院', 'NORTH', '翔宇楼、礼堂与历史建筑群'),
        ]:
            text(x, h - 210, name, 40, PURPLE)
            text(x + 104, h - 198, en, 22, MUTED)
            text(x, h - 148, caption, 27)
        text(w // 2, h - 153, '跨二纬路天桥', 26, MUTED, anchor='mt')
    else:
        x = w - 451
        d.line((x - 50, 145, x - 50, h - 130), fill=RULE, width=2)
        text(x, 151, '校园总图', 58)
        text(x, 234, '北向上   ·   正射投影', 23, MUTED, 'Sans')
        north = w - 112
        text(north, 153, 'N', 24, PURPLE, anchor='mt')
        d.polygon([(north, 189), (north + 15, 250), (north, 237), (north - 15, 250)], fill=PURPLE)
        offset = 316
        counter = 0
        for group in read(STUDIO / 'plate-key.json'):
            name, _, address = group['title'].partition('/')
            text(x, offset, name.strip(), 33, PURPLE)
            if address:
                text(w - 60, offset + 6, address.strip(), 23, MUTED, anchor='rt')
            d.line((x, offset + 48, w - 56, offset + 48), fill=RULE, width=2)
            offset += 71
            for asset, label in group['entries']:
                if asset not in records:
                    continue
                counter += 1
                code = f'{counter:02d}'
                u, v = pixel(np.mean(records[asset]['bounds'], axis=0))
                d.ellipse((u - 24, v - 24, u + 24, v + 24), fill=PURPLE, outline=PAPER, width=3)
                text(u, v - 1, code, 21, 'white', 'Sans', 'mm')
                text(x, offset + 3, code, 22, PURPLE, 'Sans')
                text(x + 59, offset, label, 27)
                offset += 51
            offset += 30

        y = h - 207
        bar = 50 * ppm
        text(x, y - 54, '0', 21, MUTED, 'Sans')
        text(x + bar, y - 54, '50 m', 21, MUTED, 'Sans', 'rt')
        for i in range(5):
            d.rectangle((x + bar*i/5, y - 18, x + bar*(i+1)/5, y - 6),
                        fill=INK if i % 2 == 0 else PAPER, outline=INK)
        text(x, y + 24, '制图基准   EPSG:32650', 22, MUTED, 'Sans')
    rule(h - 83)
    text(56, h - 55, '依据影像与地图定位，参考旧版补绘建筑、植被和设施。含推定细节，非测绘成果。', 21, MUTED, 'Sans')
    text(w - 56, h - 54, '© OpenStreetMap contributors   /   ODbL 1.0', 20, MUTED, 'Sans', 'rt')
    plate.save(path)
