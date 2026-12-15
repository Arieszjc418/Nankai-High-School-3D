"""North campus: envelopes fitted to the retained eaves and local survey axes."""
from math import atan2, cos, dist, pi, sin

import numpy as np
from shapely import LineString, Polygon
from shapely.geometry.polygon import orient

from campus_studio.core import BUILD, atomic
from campus_studio.detail import Detail
from campus_studio.inscription import TRADITIONAL_CREDIT, traditional


class Frame:
    """Counterclockwise wall run: right, in, up, as viewed from outside."""
    def __init__(self, d, start, end):
        self.d = d
        self.x, self.y = start
        self.span = dist(start, end)
        self.c = (end[0] - self.x) / self.span
        self.s = (end[1] - self.y) / self.span
        self.angle = atan2(self.s, self.c)

    def p(self, x, y, h=0):
        return self.x + self.c*x - self.s*y, self.y + self.s*x + self.c*y, h

    def beam(self, m, x, y, z, width, depth, height, group='trim'):
        return self.d.block(m, self.p(x, y, z), (width, depth, height), self.angle, group)

    def line(self, m, a, b, r, sides=6, group='pipe'):
        return self.d.rod(m, self.p(*a), self.p(*b), r, sides, group)

    def sheet(self, m, *points, group='wall'):
        return self.d.face(m, [self.p(*p) for p in points], group)

    def pane(self, m, a, b, z, top, depth=0, group='wall'):
        return self.sheet(m, (a, depth, z), (b, depth, z), (b, depth, top), (a, depth, top), group=group)

    def wall(self, m, height, openings, reveal, base=0, depth=.16):
        # Each run of stacked windows is a column of actual openings, including returns.
        last = 0
        for a, b, cuts in openings:
            if a > last:
                self.pane(m, last, a, base, height)
            low = base
            for z, head in cuts:
                if z > low:
                    self.pane(m, a, b, low, z)
                for u, v in ((a, b), (b, a)):
                    h1, h2 = (z, head) if u == a else (head, z)
                    self.sheet(reveal, (u, 0, h1), (u, depth, h1), (u, depth, h2), (u, 0, h2), group='jamb')
                    self.sheet(reveal, (u, 0, h1), (v, 0, h1), (v, depth, h1), (u, depth, h1), group='jamb')
                low = head
            if height > low:
                self.pane(m, a, b, low, height)
            last = b
        if self.span > last:
            self.pane(m, last, self.span, base, height)

    def sash(self, glass, frame, sill, a, b, z, head, count, *, bars=(.71,), door=False):
        mid, w = (a+b)/2, b-a
        self.pane(glass, a, b, z, head, .155, 'glazing')
        for i in range(count+1):
            size = .082 if i in (0, count) else (.056 if i % 2 == 0 else .039)
            self.beam(frame, a + .028 + (w-.056)*i/count, .091, z+.049, size, .132, head-z-.098, 'mullion')
        for t in (0, *bars, 1):
            self.beam(frame, mid, .071, z+t*(head-z-.062), w-.018, .116, .062, 'sash')
        if not door:
            self.beam(sill, mid, -.092, z-.107, w+.173, .211, .119, 'sill')
            self.beam(sill, mid, -.066, head-.011, w+.142, .154, .091, 'head')


def outline(poly):
    return list(orient(poly).exterior.coords)[:-1]


def band(d, poly, label, mat, bottom, height, out, inset=.08, doors=()):
    outer = poly.buffer(out, join_style='mitre')
    inner = poly.buffer(-inset, join_style='mitre')
    if not doors:
        d.poly(label, mat, outline(outer), [outline(inner)[::-1]], bottom, height)
        return
    ring = outer.difference(inner)
    for f, span in doors:
        ring = ring.difference(Polygon([f.p((f.span+s*(span+.04))/2,y)[:2] for s,y in ((-1,-1),(1,-1),(1,1),(-1,1))]))
    for i, section in enumerate(ring.geoms if ring.geom_type=='MultiPolygon' else (ring,)):
        d.poly(f'{label}-{i}', mat, outline(section), z=bottom, height=height)


def runs(d, points):
    return [Frame(d, a, b) for a, b in zip(points, points[1:]+points[:1])]


def porch(f, colors, span, depth, height, count, key):
    stone, dark, light, metal, glass, brass, lamp = colors
    mid = f.span/2
    a = mid - span/2
    f.sash(glass, metal, stone, a, a+span, .19, height-.16, count, bars=(.083, .713), door=True)
    for i in range(count):
        x = a + (i + (.81 if i % 2 == 0 else .19))*span/count
        f.line(brass, (x, -.108, 1), (x, -.108, 1.58), .025, 8, 'handle')
        for z in (1.04, 1.54):
            f.line(brass, (x, -.108, z), (x, .15, z), .018, 6, 'handle')
        f.beam(metal, a+(i+.5)*span/count, .06, .192, span/count-.08, .103, .197, 'kick')
    width = span + 1.23
    f.beam(dark, mid, -depth/2, 0, width, depth, .14, 'threshold')
    f.beam(light, mid, -depth/2, .14, width+.03, depth+.03, .05, 'threshold')
    f.beam(stone, mid, -depth-.211, 0, width, .426, .095, 'threshold')
    ceiling = f.beam(stone, mid, -depth/2, height, width+.32, depth+.27, .24, 'portico')
    f.beam(light, mid, -depth/2, height+.24, width+.46, depth+.39, .123, 'portico')
    f.beam(dark, mid, -depth/2, height+.363, width+.28, depth+.21, .082, 'portico')
    samples = []
    for sign in (-1, 1):
        x, y = mid+sign*(width/2-.27), .32-depth
        f.beam(dark, x, y, .19, .411, .411, .38, 'pier')
        f.beam(light, x, y, .57, .277, .277, height-.79, 'pier')
        cap = f.beam(light, x, y, height-.22, .406, .406, .22, 'capital')
        samples.append(f.p(x, y, height))
        f.d.box(f'{key}-pier-{int(sign>0)}', None, (.41, .41, height), f.p(x, y), f.angle, 'collision')
    f.d.contact(ceiling, cap, samples)
    for i in range(count):
        x = a+(i+.5)*span/count
        f.beam(metal, x, -depth*.53, height-.036, .397, .253, .036, 'lamp')
        f.beam(lamp, x, -depth*.53, height-.064, .322, .18, .028, 'lamp')


def scupper(f, mat, x, z):
    f.line(mat, (x, -.263, .31), (x, -.263, z-.091), .068, 10)
    f.line(mat, (x, -.263, .31), (x, -.475, .115), .068, 10)
    f.line(mat, (x, -.263, z-.15), (x, -.263, z), .118, 10)
    for i in range(6):
        h = .614+i*(z-1.01)/5
        f.line(mat, (x, -.263, h), (x, -.263, h+.044), .092, 8)
        f.beam(mat, x, -.105, h+.009, .057, .214, .026, 'pipe')


def hanying():
    d = Detail('north-hanying', '依据 north-elevations 含英楼及现存 stepped-roof 13.85m、东段檐下和碑后红砖浅柱格窗，按 Beiyuan-011/work/hanying.py 26a–c 的三层、组窗、平顶设备和凹口门廊推定。南长边及北凹槽依现版转折，OSM 低凸段仅取雨篷。')
    stone, shadow, roof = ('north-hanying-'+s for s in ('grey','shadow','roof'))
    cream = d.mat('cream', 'dfd6c4', '浅砂浆线脚')
    ivory = d.mat('cap', 'f4ede0', '浅石压顶及窗台')
    red = d.mat('brick', 'a55740', '棕红砖窗间墙')
    brick = d.mat('rust', '8a4536', '深红砖腰饰')
    metal = d.mat('bronze', '443b34', '深铜色窗格', .46, .42)
    drain = d.mat('zinc', 'adafa7', '镀锌落水管及机罩', .56, .53)
    glass = [d.mat('glass', '425f62', '灰绿窗玻璃', .24, .27), d.mat('sky', '637d7e', '反天光窗玻璃', .3, .2)]
    lamp = d.mat('lamp', 'ffe6b7', '乳色筒灯')
    brass = d.mat('brass', 'bc8d49', '黄铜门拉手', .32, .7)
    original = next(c for c in d.asset.components if c.id == 'stepped-roof')
    points = original.geometry['outer']
    h = original.position[2]
    poly = Polygon(points)
    d.poly('building', None, points, height=h, role='collision')
    walls = runs(d, points)
    doorway = 6.36
    doors = [(walls[2],doorway)]
    band(d, poly, 'skirt', shadow, -.022, .482, .106, doors=doors)
    band(d, poly, 'skirt-cap', stone, .46, .115, .158, doors=doors)
    for i in range(3):
        z = 4.003 + 4.115*i
        band(d, poly, f'string-{i}', ivory, z, .151, .223)
        band(d, poly, f'lintel-{i}', stone, z-.09, .09, .162)
    band(d, poly, 'soffit', cream, 12.384, .196, .267)
    band(d, poly, 'kerb', stone, h, .28, .026, .23)
    band(d, poly, 'coping', ivory, h+.28, .086, .104, .303)
    for i, (f, count) in enumerate(zip(walls, (2,2,3,2,2,3,2,0,2,0,2,12,2,0,3,0,2,3), strict=True)):
        openings = []
        if count:
            # Keep the two projecting pier feet clear at each re-entrant corner.
            setback = .457
            pitch = (f.span-2*setback)/count
            for j in range(count):
                mid = setback + (j+.5)*pitch
                width = min(pitch-.57, 2.62)
                if i == 2:
                    width = pitch-.29
                a, b = mid-width/2, mid+width/2
                cuts = []
                for floor in range(int(i==2), 3):
                    z = (.853 if i==2 else 1.013) + 4.115*floor
                    top = 3.601 + 4.115*floor
                    cuts.append((z,top))
                    f.sash(glass[(j+floor*2+i)%7==1], metal, ivory, a,b,z,top, 4 if width>2.12 else 3)
                    f.beam(brick, mid, -.033, top+.08, width+.08, .128, .117, 'architrave')
                openings.append((a,b,cuts))
            for k in range(count+1):
                if i==2 and k not in (0, count):
                    continue
                x = setback + k*pitch
                f.beam(cream, x, -.047, .909, .32, .202, 11.234, 'pilaster')
                f.beam(ivory, x, -.147, .922, .112, .051, 11.204, 'pilaster')
                f.beam(stone, x, -.086, .575, .414, .212, .334, 'base')
        else:
            for j in range(3):
                for k in range(4):
                    f.beam(brick, f.span/2, -.042, 1.2+j*4.115+.46*k, .89, .087, .086)
        if i==2:
            f.wall(red, 12.58, openings, stone, base=3.82)
            f.wall(red, 3.82, [((f.span-doorway)/2, (f.span+doorway)/2, [(.19,3.34)])], stone)
            porch(f, (cream,shadow,ivory,metal,glass[0],brass,lamp), doorway, 2.86, 3.5, 6, 'north')
        else:
            f.wall(red, 12.58, openings, stone)
        # East-14 through east-19 already have their observed top panels.
        if i < 12:
            f.pane(stone, 0, f.span, 13.6, h)
            f.pane(shadow, 0, f.span, 12.58, 13.6, 0, 'frieze')
        if i in (0, 4, 6, 10, 12, 16):
            scupper(f, drain, .473, 12.55)
    south = walls[11]
    # Clip standing seams to the actual notched outline, including both north wings.
    walkway = poly.buffer(-.42, join_style='mitre')
    for i in range(-1, 23):
        line = LineString([south.p(i*2.08, y)[:2] for y in (-2, 32)])
        piece = walkway.intersection(line)
        if piece.is_empty:
            continue
        for seg in piece.geoms if piece.geom_type=='MultiLineString' else (piece,):
            run = Frame(d, seg.coords[0], seg.coords[-1])
            run.beam(stone, run.span/2, 0, h-.011, run.span, .038, .029, 'roof-joint')
    for x in (3.1, 10.6, 18.4, 26.3, 34.1, 41.7):
        south.beam(shadow, x, 2.1, h, 1.85, 1.36, .174, 'vent')
        south.beam(stone, x, 2.1, h+.174, 1.58, 1.12, .26, 'vent')
        south.beam(drain, x, 2.1, h+.434, 1.72, 1.26, .065, 'vent')
        for k in range(6):
            south.beam(shadow, x, 2.1+(k-2.5)*.162, h+.499, 1.23, .042, .021, 'vent')
    for x in (4.6, 40.7):
        south.beam(cream, x, 19, h, 2.6, 2.1, .78, 'hatch')
        south.beam(roof, x, 19, h+.78, 2.78, 2.29, .122, 'hatch')
        for j in range(5):
            south.beam(metal, x, 17.934, h+.146+j*.105, 1.44, .066, .057, 'hatch')
    d.save()
    return [camera(d, 'hanying', '含英楼 · 凹庭门厅', walls[2].p(2.1,-20,4.2), walls[2].p(5.3,0,5.7), 80)]


def rounded(d):
    # Four straight tangents from W682064889. Resolve each intervening short OSM
    # chain into eight chords of an ellipse, meeting both surveyed tangent lines.
    q = np.asarray(d.way(682064889))
    points = []
    for a, b, c, e in ((0,1,4,5),(4,5,8,9),(8,9,12,14),(12,14,0,1)):
        t, u = q[b]-q[a], q[e]-q[c]
        def cross(v, w):
            return v[0]*w[1]-v[1]*w[0]
        vertex = q[b]+t*cross(q[c]-q[b],u)/cross(t,u)
        points.append(tuple(q[a]))
        for k in range(8):
            angle = pi*k/16
            corner = vertex+(q[b]-vertex)*(1-sin(angle))+(q[c]-vertex)*(1-cos(angle))
            points.append(tuple(corner))
    return points


def dining():
    d = Detail('north-dining', '南檐14.72、北带16.99m来自 north-elevations 单片转投中位数，误差大，按两层餐厅及高侧窗设备带解释。W682064889 圆角；W682064890 为连续屋面上的采光顶边界，不挖天井。参照 Beiyuan-011/work/dining.py 35、35b 双入口、弧窗、排水和风机；沿用局部红墙浅窗线索，名称不另作西楼或金牌楼。')
    red = d.mat('brick', 'a4563f', '红褐砖墙')
    stone = d.mat('stone', 'cfc0a8', '浅砂岩窗台与檐圈')
    white = d.mat('ivory', 'eee8d8', '乳白窗格与转角立梃')
    base = d.mat('base', '807971', '深灰磨石勒脚')
    dark = d.mat('bronze', '464945', '灰铜门窗框', .44, .55)
    zinc = d.mat('zinc','b3b7af','镀锌金属', .38, .58)
    brass = d.mat('brass','b68d51','铜色拉手', .39, .57)
    glass = d.mat('pane', '476775', '蓝灰餐厅窗', .21, .26)
    sky = d.mat('light', '658590', '弧面反光玻璃', .23, .32)
    lantern = d.mat('lantern', '56808a', '顶窗夹层玻璃', .22, .3)
    lamp = d.mat('lamp', 'fff1ce', '入口灯罩')
    roof = d.mat('roof', '888782', '卷材屋面')
    points = rounded(d)
    poly = Polygon(points)
    walls = runs(d, points)
    south = walls[0]
    h, high = 14.72, 16.99
    d.poly('hall', None, points, height=h, role='collision')
    # The whole polygon is roofed. W682064890 only locates the glazed lantern.
    d.poly('membrane', roof, points, z=h)
    doors = [(walls[k], walls[k].span*3/7-.744) for k in (0,27)]
    for name, m, z, thick, out in [('plinth',base,0,.49,.108),('plinth-cap',stone,.49,.125,.156),
                                   ('belt',stone,5.52,.294,.204),('belt-cap',white,5.814,.093,.257),
                                   ('upper',stone,11.147,.335,.207),('upper-cap',white,11.482,.102,.25),
                                   ('cornice',stone,13.916,.341,.241),('drip',white,14.257,.136,.313),
                                   ('coping',white,h,.102,.12)]:
        band(d,poly,name,m,z,thick,out,.28,doors if z<1 else ())
    for i, f in enumerate(walls):
        # The two tall dining levels share a lower spandrel and a clerestory.
        side = i % 9 == 0
        entrance = i in (0,27)
        pitch = f.span/7 if side else f.span
        gap = .615 if side else .079
        upper = []
        lower = []
        for j in range(7 if side else 1):
            a,b = pitch*j+gap/2, pitch*(j+1)-gap/2
            upper.append((a,b,[(6.762,10.759),(12.014,13.551)]))
            if not entrance or abs(j-3)>1:
                lower.append((a,b,[(1.114,5.016)]))
            elif j==3:
                span = pitch*3-.744
                lower.append(((f.span-span)/2, (f.span+span)/2, [(.19,4.44)]))
        for openings, low, top in ((lower,0,5.68),(upper,5.68,h)):
            f.wall(red, top, openings, stone, low)
            for a,b,cuts in openings:
                for z, head in cuts:
                    if z==.19:
                        continue
                    if side:
                        f.sash(glass, white, stone, a,b,z,head, 3, bars=(.26,.75) if z<12 else (.67,))
                    else:
                        f.pane(sky if i%3 else glass, a,b,z,head,.155,'corner')
                        for t in ((0,.26,.75,1) if z<12 else (0,.67,1)):
                            f.beam(white, pitch/2, .076, z+t*(head-z-.078), pitch, .166, .078, 'corner')
        if entrance:
            porch(f, (stone,base,white,dark,glass,brass,lamp), span, 2.68, 4.6, 8, f'entry-{i}')
        if side:
            for j in range(1,7):
                z = 5.907 if entrance and j in (3,4) else .615
                f.beam(stone, j*pitch, -.054, z, .302, .231, 13.916-z, 'pilaster')
                f.beam(white, j*pitch, -.18, z+.045, .126, .062, 13.822-z, 'pilaster')
            scupper(f, zinc, .179, 14.26)
        else:
            f.line(white, (0, -.007, .615), (0, -.007, 13.916), .086, 8, 'bow-window')
    # Low and high roof fields meet behind the skylight. The high field follows
    # the rounded north perimeter rather than replacing it with a square shed.
    inner = d.way(682064890)
    light = Frame(d, inner[1], inner[2])
    w, length = light.span, dist(inner[0], inner[1])
    north = poly.buffer(-.341, join_style='mitre').intersection(Polygon([light.p(x,y)[:2] for x,y in ((-16,length+.51),(32,length+.51),(32,26),(-16,26))]))
    deck = outline(north)
    d.poly('north-deck', roof, deck, z=high)
    band(d, north, 'north-coping', white, high, .11, .125, .23)
    for f in runs(d, deck):
        f.pane(base, 0, f.span, h, high)
        n = max(1,round(f.span/2.42))
        for k in range(n):
            mid = (k+.5)*f.span/n
            width = f.span/n-.143
            f.beam(dark, mid, -.016, h+.332, width, .082, 1.55, 'screen')
            for j in range(7):
                f.beam(zinc, mid, -.075, h+.402+j*.208, width-.062, .107, .061, 'louver')
    # Raised, shallow-pitched skylight with a proper glass return and ridge.
    light.beam(base, w/2, length/2, h, w+.225, length+.19, .223, 'curb')
    light.beam(dark, w/2, length/2, h+.223, w+.126, length+.114, .084, 'curb')
    edge, ridge = h+.307, h+1.22
    for x, order in ((0,1),(w,-1)):
        light.sheet(lantern, *[(x,0,edge),(w/2,0,ridge),(w/2,length,ridge),(x,length,edge)][::order], group='light')
        for k in range(11):
            y = .029+k*(length-.058)/10
            light.line(zinc, (x,y,edge),(w/2,y,ridge),.052,6,'glazing-bar')
        for k in range(1,5):
            u = x+(w/2-x)*k/5
            z = edge+(ridge-edge)*k/5
            light.line(dark, (u,.029,z), (u,length-.029,z), .029,6,'glazing-bar')
    for y, order in ((0,1),(length,-1)):
        light.sheet(glass, *[(0,y,edge),(w,y,edge),(w/2,y,ridge)][::order], group='light')
    light.line(zinc,(w/2,-.074,ridge),(w/2,length+.074,ridge),.089,8,'glazing-bar')
    for side in (-1,1):
        x = w/2+side*11.17
        for k in range(5):
            y = length/2+(k-2)*2.733
            light.beam(base,x,y,h,2.84,1.83,.25,'blower')
            light.beam(zinc,x,y,h+.25,2.71,1.769,.246,'blower')
            for offset in (-.66,.66):
                a = x+offset
                light.line(dark,(a,y,h+.496),(a,y,h+.566),.547,16,'fan')
                for j in range(-3,4):
                    length_bar = (.548**2-(.134*j)**2)**.5
                    light.beam(zinc,a,y+j*.134,h+.566,2*length_bar,.027,.028,'grille')
    for k in range(16):
        x = (k-7.5)*1.42 + w/2
        light.beam(zinc,x,-3.67,h,.027,5.95,.019,'joint')
    d.save()
    return [camera(d,'dining','北区食堂 · 圆窗及采光顶',south.p(-19,-26,27),light.p(w/2,length/2,8.2),64),
            camera(d,'dining-door','北区食堂 · 南门',south.p(5.1,-19,2.1),south.p(south.span/2,0,6.1),78)]


def gateway(f, colors, center, top, name, *, measured=False, back=False):
    brick, stone, wood, paint, clay, glass = colors
    r, spring, rise = (.475,1.53,.46) if measured else (.587,1.665,.562)
    count = 24
    def pt(i, offset=0, depth=0):
        angle = i*pi/count
        return center+(r+offset)*cos(angle),depth,spring+(rise+offset)*sin(angle)
    if not measured:
        # Rectangular head with a curved intrados. The passage is an actual void.
        head = spring+rise+.07
        a,b = center-r, center+r
        openings = [(a,b,[(0,head)])]
        if back:
            openings.insert(0,(1.44,2.84,[(.88,2.55)]))
            f.sash(glass,wood,stone,1.44,2.84,.88,2.55,4,bars=(.25,.5,.75))
        f.wall(brick,top,openings,paint,depth=.244)
        for i in range(count):
            x,y = pt(i)[0],pt(i+1)[0]
            f.sheet(brick,pt(i+1),pt(i),(x,0,head),(y,0,head))
            f.sheet(paint,pt(i),pt(i+1),pt(i+1,0,.244),pt(i,0,.244),group='vault')
        for j,(left,right) in enumerate(((0,a),(b,f.span))):
            f.d.box(f'{name}-wall-{j}', None, (right-left,.244,top),f.p((right+left)/2,.122),f.angle,'collision')
            f.beam(stone,(left+right)/2,-.026,.073,right-left-.128,.217,.277,'base')
    # Radial joints stop at the edge of the retained green lining.
    inner = .073 if measured else .045
    for i in range(count):
        l,t = i+.032,i+.968
        outer = .193 if i not in (11,12) else .227
        # Project the arch bricks just beyond the lime joints, and return
        # the side faces to the wall so the blocks have a solid springing.
        face = [(l,inner),(l,outer),(t,outer),(t,inner)]
        vertices = [f.p(*pt(u,s,v)) for v in (-.023,.006) for u,s in face]
        f.d.solid(stone if i in (11,12) else brick,vertices,
                  [(0,1,2,3),(7,6,5,4),(0,4,5,1),(1,5,6,2),(2,6,7,3),(3,7,4,0)],'wedge')
        if not measured:
            f.sheet(paint,pt(i,0,-.035),pt(i,inner,-.035),pt(i+1,inner,-.035),pt(i+1,0,-.035),group='arch')
    for sign in (-1,1):
        x = center+sign*(r+.133)
        for i in range(10):
            f.beam(brick,x,-.012,.014+i*spring/10,.122,.041,spring/10-.017,'quoin')
        if not measured:
            f.beam(paint,center+sign*(r+.026),-.034,.068,.051,.084,spring-.068,'arch')
        # The two half fans swing inward against the returns, clear of the throat.
        x = center+sign*(r-.012)
        for z in (.124,.774,spring-.075):
            f.beam(paint,x,.25+r/2,z,.055,r,.075,'leaf')
        for k in range(8):
            f.beam(paint,x,.272+k*(r-.044)/7,.199,.046,.037,spring-.274,'leaf')
        fan = [(x,.25+r*(1-cos(t*pi/20)),spring+rise*sin(t*pi/20)) for t in range(11)]
        for a,b in zip(fan,fan[1:]):
            f.line(paint,a,b,.031,6,'leaf')
        for k in (3,6,10):
            f.line(paint,(x,.25+r,spring),fan[k],.022,5,'leaf')
        f.line('north-xizhai-gold',(x-sign*.039,.19+r,.817),(x-sign*.039,.19+r,1.143),.018,6,'handle')


def _letters(f, mat, text, center, depth, z, size):
    for i,ch in enumerate(text):
        x = center+(i-(len(text)-1)/2)*size
        triangles = traditional(ch)
        index = {}
        faces = [[index.setdefault(pt,len(index)) for pt in tri] for tri in triangles]
        f.d.solid(mat,[f.p(x+u*size,depth,z+v*size) for u,v in index],faces,'lettering')


def room_run(f, rear, colors, eave, row):
    brick, stone, wood, paint, clay, glass = colors
    pitch = f.span/10
    cuts = []
    for i in range(10):
        mid = (i+.5)*pitch
        if rear:
            cuts.append((mid-.456,mid+.456,[(.95,2.502)]))
            f.sash(glass,wood,stone,mid-.456,mid+.456,.95,2.502,2,bars=(.25,.5,.75))
            f.beam(stone,mid,.137,.991,.828,.024,.319,'frosted')
        else:
            x = mid
            for y in (mid-1.102,mid+1.102):
                cuts.append((y-.409,y+.409,[(.807,2.542)]))
                f.sash(glass,wood,stone,y-.409,y+.409,.807,2.542,2,bars=(.25,.5,.75))
                f.beam(stone,y,.137,.846,.749,.024,.368,'frosted')
            cuts.append((x-.511,x+.511,[(.078,2.656)]))
            f.sash(glass,wood,stone,x-.511,x+.511,.078,2.656,2,bars=(.46,.59,.72,.85),door=True)
            f.beam(wood,x,.055,.122,.978,.044,1.152,'door')
            for j in range(2):
                f.beam('north-xizhai-dark',x,.013,.192+j*.529,.786,.054,.44,'panel')
                f.beam(wood,x,-.011,.229+j*.529,.705,.032,.358,'panel')
            f.beam(stone,x,-.074,.072,1.137,.422,.064,'threshold')
            f.line('north-xizhai-gold',(x+.372,-.061,.922),(x+.372,-.061,1.215),.02,8,'handle')
            f.line('north-xizhai-gold',(x+.372,-.06,1.113),(x+.372,.049,1.113),.023,8,'handle')
            # Projecting room tags, not a label stuck above the lintel.
            f.beam(wood,x+.465,-.228,2.425,.044,.472,.152,'tag')
            f.line(wood,(x+.438,-.464,2.501),(x+.492,-.464,2.501),.076,10,'tag')
            if row=='second' and i==1:
                for sign in (-1,1):
                    tag = Frame(f.d,f.p(x+.465+sign*.024,-.239-sign*.21)[:2],
                                f.p(x+.465+sign*.024,-.239+sign*.21)[:2])
                    _letters(tag,stone,'二排九室',.21,0,2.503,.088)
            for left,right in ((i*pitch,x-.519),(x+.519,(i+1)*pitch)):
                f.beam(stone,(left+right)/2,-.031,.064,right-left,.122,.327,'base')
    f.wall(brick,eave,sorted(cuts),clay)
    if rear:
        f.beam(stone,f.span/2,-.021,0,f.span,.19,.442,'base')
        f.beam(clay,f.span/2,-.072,.442,f.span,.132,.074,'base')
    f.beam(paint,f.span/2,-.072,eave-.272,f.span-.042,.167,.194,'plate')


def east_return(d, wall, brick):
    # Keep the surveyed exterior (including the arch and window cutouts) and
    # create the inward-facing wythe and edge returns from its boundary edges.
    source = next(c for c in d.asset.components if c.id == wall+'-wall').geometry
    front = source['vertices']
    roof = next(c for c in d.asset.components if c.id == wall+'-tile-roof').geometry['vertices']
    end = Frame(d,roof[0][:2],roof[4][:2])
    back = [(x-.244*end.s,y+.244*end.c,z) for x,y,z in front]
    faces = source['faces']
    edges = set()
    for tri in faces:
        for a,b in zip(tri,tri[1:]+tri[:1]):
            if (b,a) in edges:
                edges.remove((b,a))
            else:
                edges.add((a,b))
    d.solid(brick,back,[t[::-1] for t in faces],'inside')
    for a,b in sorted(edges):
        if wall=='second' and min(front[a][2],front[b][2]) >= 3.65 and max(front[a][2],front[b][2]) > 5:
            # The inclined edge is already the top plane of the smaller roof.
            continue
        d.face(brick,[front[b],front[a],back[a],back[b]],'returns')
    return end


def roof_tiles(d, roof, colors, tile, trim):
    brick, stone, wood, paint, clay, glass = colors
    eave, peak = roof[0][2], roof[1][2]
    # Follow each measured plane, including the differing ridge offsets.
    def at(start,end,t,dz=0):
        return [start[i]+t*(end[i]-start[i]) for i in range(2)]+[start[2]+dz]
    length = dist(roof[3],roof[0])
    n = round(length/.27)
    for a,b in ((0,3),(4,5)):
        for k in range(n):
            t = (k+.5)/n
            top,foot = at(roof[1],roof[2],t,.023),at(roof[a],roof[b],t,.023)
            d.rod(tile[(k*13+k//7)%len(tile)],top,foot,.071,6,'cover')
            if a==0:
                end = [foot[i]+.022*(foot[i]-top[i]) for i in range(3)]
                d.rod(trim,foot,end,.075,7,'end-tile')
        for j in range(1,12):
            t = j/12
            z = t*(eave-peak)+.012
            p1, p2 = at(roof[1],roof[a],t,z),at(roof[2],roof[b],t,z)
            d.rod('north-xizhai-dark',at(p1,p2,.0018),at(p1,p2,.9982),.016,4,'course')
        d.rod(paint,at(roof[a],roof[b],.0014,-.056),at(roof[a],roof[b],.9986,-.056),.116,8,'eave')
    d.rod(trim,at(roof[1],roof[2],-.002,.093),at(roof[1],roof[2],1.002,.093),.144,10,'crest')
    for j in range(round(length/.653)):
        t = (j+.5)/round(length/.653)
        d.rod(clay,at(roof[1],roof[2],t,.093),at(roof[1],roof[2],t+.048/length,.093),.158,8,'cap')


def _school_plate(f,stone,red):
    ivory = f.d.mat('ivory','f4e6d5','实践基地牌文字')
    wine = f.d.mat('wine','842949','实践基地牌釉红底')
    f.beam(stone,2.556,-.021,1.477,.827,.035,.375,'sign')
    f.beam(wine,2.556,-.046,1.489,.804,.018,.351,'sign')
    for x in (2.183,2.929):
        for z in (1.517,1.813):
            f.line(stone,(x,-.054,z),(x,-.063,z),.012,6,'stud')
    for i,line in enumerate(('南开中学思政课','实践教学基地')):
        _letters(f,ivory,line,2.654,-.0565,1.724-.124*i,.078+i*.012)
    f.line(ivory,(2.268,-.055,1.662),(2.268,-.06,1.662),.096,8,'seal')
    _letters(f,red,'南',2.268,-.0615,1.662,.103)
    for x in (.864,1.406):
        f.line('north-xizhai-gold',(x,-.024,2.381),(x,-.064,2.381),.021,8,'stud')


def _walk(f,key,floor,x0,x1,y0,y1,top):
    base = f.p((x0+x1)/2,(y0+y1)/2)
    slab = f.beam(floor,(x0+x1)/2,(y0+y1)/2,-.05,x1-x0,y1-y0,top+.05,'paving')
    f.d.box(key,None,(x1-x0,y1-y0,top),base,f.angle,'walkable')
    return slab


def _pitch(f,a,b,y0,y1,z0,z1,tile,wood,trim):
    # Downslope edge y0. Round cover tiles alternate over a continuous bed.
    u,v = (a,b) if y1>y0 else (b,a)
    f.sheet(tile[0],(u,y0,z0),(v,y0,z0),(v,y1,z1),(u,y1,z1),group='pitch')
    f.sheet(wood,(v,y0,z0-.033),(u,y0,z0-.033),(u,y1,z1-.033),(v,y1,z1-.033),group='lining')
    n = round((b-a)/.233)
    for i in range(n):
        x = a+(i+.5)*(b-a)/n
        f.line(tile[(i+i//3)%3],(x,y0,z0+.026),(x,y1,z1+.026),.074,6,'runner')
        f.line(trim,(x,y0,z0+.026),(x,y0+(y0-y1)*.032,z0+(z0-z1)*.032+.026),.078,8,'drip')
        f.line(wood,(x,y0,z0-.076),(x,y1,z1-.076),.051,6,'spar')


def _portico(f,key,positions,edges,colors,tile,trim,lamp):
    _,stone,red,paint,_,_ = colors
    span = f.span
    _walk(f,key+'-grade',stone,0,span,-1.07,1.052,.071)
    for side in (-1,1):
        _pitch(f,0,span,side*1.13,0,3.073,3.456,tile,red,trim)
        f.beam(paint,span/2,side*1.045,2.819,span,.141,.185,'fascia')
        count = round(span/.16)
        for i in range(1,count-1):
            x = (i+.5)*span/count
            if all(abs(x-u)>.138 for u in positions):
                f.beam(paint,x,side*1.047,2.752,.091,.142,.076,'dentil')
    f.line(trim,(0,0,3.488),(span,0,3.488),.102,8,'ridge')
    feet = []
    for i,x in enumerate(positions):
        lintel = f.beam(paint,x,0,2.674,.171,2.073,.19,'tie')
        for side in edges[i]:
            y = side*.903
            post = f.beam(paint,x,y,.071,.131,.131,2.603,'canopy-post')
            feet.append(f.p(x,y,2.674))
            f.d.box(f'{key}-{i}-{"a" if side<0 else "b"}',None,(.131,.131,2.603),f.p(x,y,.071),f.angle,'collision')
            f.line(paint,(x,y,2.224),(x,y-side*.47,2.687),.042,4,'bracket')
        f.beam(red,x,0,2.864,.134,1.938,.118,'trimmer')
        for s in (-1,1):
            f.line(red,(x,s*1.008,2.989),(x,0,3.347),.07,4,'collar')
        if i%2:
            f.line(lamp,(x,0,2.606),(x,0,2.674),.116,10,'light')
    f.d.contact(lintel,post,feet)


def _gallery(east,colors,tile,trim,lamp):
    # Keep a shared outer eave in front of BOTH gables. The old southern one
    # sits 2.19 m back; cover that recess without filling either lane.
    d = east.d
    _,stone,red,paint,_,_ = colors
    def run(a,b):
        return Frame(d,east.p(*a)[:2],east.p(*b)[:2])
    main = run((-2.33,-3.24),(18.93,-3.24))
    _portico(main,'entrance',[.23,4.21,8.34,12.71,16.39,18.56],
              [(-1,1)]*3+[(-1,)]*2+[(-1,1)],colors,tile,trim,lamp)
    _walk(east,'return-grade',stone,-2.33,9.826,-2.17,-.002,.068)
    _pitch(east,-2.33,9.852,-2.147,.011,3.098,4.038,tile,red,trim)
    for i,x in enumerate((-2.1,1.88,6.01,9.77)):
        east.beam(paint,x,-.09,.068,.127,.129,2.907,'return-post')
        d.box(f'return-pier-{i}',None,(.127,.129,2.907),east.p(x,-.09,.068),east.angle,'collision')
        east.beam(paint,x,-1.106,2.975,.148,2.253,.174,'return-tie')
        east.line(paint,(x,-.09,2.512),(x,-.583,2.981),.047,4,'bracket')
    east.beam(red,3.763,-.11,3.149,12.136,.193,.172,'return-tie')
    # A perpendicular bay ties the wisteria walk to the long gallery skirting
    # the garden, east of the relief wall. Omit posts on the two inside turns.
    cross = run((20,-10.07),(20,-1.46))
    _portico(cross,'junction',[.27,2.723,5.32,8.37],[(-1,1)]*4,colors,tile,trim,lamp)
    approach = run((21.07,-8.761),(51.31,-8.761))
    _portico(approach,'approach',[.75+i*3.25 for i in range(10)],[(-1,1)]*10,colors,tile,trim,lamp)
    return camera(d,'xizhai-link','广场至西斋 · 折廊',approach.p(29.9,.08,1.63),approach.p(17.2,-.11,1.58),78)


def _trellis(f,wood,stone,dark):
    d = f.d
    slate = d.mat('slate','73736c','藤架空斗砖')
    biscuit = d.mat('biscuit','c6ae79','藤架黄地花砖')
    rouge = d.mat('rouge','b56c5f','藤架红地花砖')
    ivy = [d.mat('ivy','537138','藤叶背'),d.mat('shoot','85974d','向阳嫩叶')]
    # East end aligns with the open end of the cross bay, not its side rail.
    a,b = .31,34.51
    _walk(f,'trellis',slate,a,b,8.9,11.6,.056)
    for i in range(76):
        for j in range(6):
            x,y = a+(i+.5)*.45,8.9+(j+.5)*.45
            m = biscuit if (i+j)%2 else rouge
            f.beam(m,x,y,.056,.444,.444,.012,'inlay')
            # Small relief of a four-lobed rosette, inset in each central tile.
            if 0<j<5:
                outline = []
                for k in range(16):
                    t = k*pi/8
                    r = .126+.026*cos(4*t)
                    outline.extend((f.p(x+r*cos(t),y+r*sin(t),.067),
                                    f.p(x+(r+.012)*cos(t),y+(r+.012)*sin(t),.072)))
                d.solid(slate,outline,[(k,k+1,(k+3)%32,(k+2)%32) for k in range(0,32,2)],'flower')
    z = .068
    pitch = (b-a-.48)/12
    contacts = []
    for j,y in enumerate((9.174,11.326)):
        for end in (a+.12,b-.12):
            f.beam(stone,end,y,2.606,.24,.24,.215,'stringer')
        for i in range(13):
            x = a+.24+pitch*i
            if i<12:
                top = f.beam(stone,x+pitch/2,y,2.606,pitch,.24,.215,'stringer')
            f.beam(slate,x,y,z,.399,.399,.138,'socle')
            for k in range(30):
                for s in (-1,1):
                    dx,dy = (s*.126,0) if k%2 else (0,s*.126)
                    pier = f.beam(slate,x+dx,y+dy,.206+k*.08,.112 if dx else .364,
                                  .112 if dy else .364,.08,'perforated')
            contacts.append(f.p(x+.112,y,2.606))
            d.box(f'vine-pier-{j}-{i}',None,(.364,.364,2.538),f.p(x,y,z),f.angle,'collision')
            if i<12 and i%4!=2:
                mid = x+pitch/2
                f.beam(wood,mid,y,.46,pitch-.364,.34,.068,'bench')
                for s in (-1,1):
                    f.beam(dark,mid+.836*s,y,z,.092,.284,.392,'bench')
                d.box(f'seat-{j}-{i}',None,(pitch-.364,.34,.46),f.p(mid,y,z),f.angle,'collision')
    d.contact(top,pier,contacts)
    for i in range(72):
        x = a+(i+.5)*(b-a)/72
        f.beam(wood,x,10.25,2.821,.119,3.06,.146,'pergola')
    # Twining stems rooted outside the bench line. Faceted leaf pairs follow
    # the hanging shoots, rather than an opaque green ceiling.
    for i in (0,2,4,6,8,10,12):
        x = a+.24+pitch*i
        last = (x,11.585,-.04)
        for k in range(1,10):
            p = (x+.127*sin(1.53*k),11.601+.04*sin(k),k*.326)
            f.line(dark,last,p,.047,6,'vine')
            last = p
        for side in (-1,1):
            branch = last
            if (i==0 and side<0) or (i==12 and side>0):
                continue
            for j in range(1,18):
                point = (x+side*j*.163,11.5-.117*j+.36*sin(i+j*.41),2.996+.03*cos(j))
                f.line(dark,branch,point,.024,5,'vine')
                branch = point
                bud = (point[0],point[1],point[2]-.014)
                for k in range(3):
                    tip = (point[0]+.17*cos(j+k),point[1]+(k-1)*.691,2.59+.26*sin(j+i+k))
                    f.line(dark,bud,tip,.008,5,'tendril')
                    for t in range(1,6):
                        cx,cy,h = (v+(u-v)*t/5 for v,u in zip(bud,tip))
                        yaw = side*(t*2.39+i+k+j*.71)
                        u,v = .191*cos(yaw),.191*sin(yaw)
                        drop = .099+.047*sin(yaw+.32*j)
                        f.sheet(ivy[(i+t+k+j)%2],(cx,cy,h),(cx+.43*u-.3*v,cy+.43*v+.3*u,h-.38*drop),
                                (cx+u,cy+v,h-drop),(cx+.43*u+.3*v,cy+.43*v-.3*u,h-.38*drop),group='leaf')
    return camera(d,'xizhai-wisteria','桃李园 · 藤萝花砖架',f.p(33.89,10.39,1.61),f.p(19.71,10.09,1.49),76)


def _relief(f,x,y,stone):
    # Reverse of the freestanding screen, traced as layered, bevelled relief.
    # Coordinates reference the 756 × 552 field-photo crop (tour24-66).
    bronze = f.d.mat('bronze','89624a','习武浮雕铜棕',.54,.47)
    light = f.d.mat('bronze-light','c09167','浮雕凸线',.42,.56)
    def at(u,v,depth):
        return (x+(.5-u/756)*1.32,y+depth,1.482-v/552*.88)
    def relief(points,h,mat=bronze):
        cx = sum(p[0] for p in points)/len(points)
        cy = sum(p[1] for p in points)/len(points)
        ring = [f.p(*at(u,v,.251)) for u,v in points]
        ring.extend(f.p(*at(.88*u+.12*cx,.88*v+.12*cy,h)) for u,v in points)
        n = len(points)
        faces = [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
        faces.append(tuple(reversed(range(n,2*n))))
        f.d.solid(mat,ring,faces,'relief')
    def stroke(a,b,h,r=.004):
        f.line(light,at(*a,h),at(*b,h),r,6,'chasing')
    for u,v in ((52,49),(704,49),(52,503),(704,503)):
        dx,dy = (95 if u<378 else -95),(95 if v<276 else -95)
        f.sheet(stone,at(u,v,.257),at(u,v+dy,.257),at(u+dx,v,.257),group='spandrel')
        stroke((u,v+dy),(u+dx,v),.26,.007)
    # Long robe and student uniform, extended forearms, two pairs of shoes.
    relief([(177,151),(211,128),(247,129),(280,159),(291,393),(254,446),(170,453)],.271)
    relief([(180,141),(191,170),(153,188),(178,208),(154,218),(126,200),(121,173)],.276)
    relief([(266,150),(331,235),(313,245),(275,210)],.276)
    relief([(279,352),(372,347),(436,384),(470,483),(434,484),(405,416),(331,406),(216,455),(213,407)],.281)
    relief([(168,204),(210,214),(264,252),(319,244),(349,259),(363,350),(387,391),(321,423),(254,419),(249,285),(197,252)],.29)
    relief([(330,251),(375,276),(424,271),(432,283),(414,315),(353,311)],.293)
    for u,v in ((228,108),(298,223)):
        relief([(u+23*cos(i*pi/6),v+30*sin(i*pi/6)) for i in range(12)],.298,light)
        stroke((u-11,v-3),(u-4,v-4),.301,.0025)
        stroke((u+5,v-4),(u+12,v-3),.301,.0025)
        stroke((u,v-2),(u+5,v+6),.301,.003)
        stroke((u-5,v+12),(u+8,v+12),.301,.002)
    for u,v,h in ((229,153,.272),(298,275,.291)):
        stroke((u,v-13),(u,v+94),h)
        for j in range(5):
            stroke((u-10,v+j*19),(u+10,v+j*19),h+.003)
    for u,v,s in ((192,451,-1),(277,428,1),(232,449,-1),(449,475,1)):
        stroke((u,v),(u+34*s,v+19),.282,.014)
    for u,v in ((429,275),(170,207)):
        stroke((u,v),(u-3,v-19),.294,.012)
        for k in range(4):
            stroke((u-7+4*k,v-15),(u-12+6*k,v-35),.294,.0027)


def _screen(f,stone,brick,tile,trim,dark):
    # The 2015 freestanding zhaobi is a small object in the court, NOT an
    # infill across the gap. Leave the north side open to both lines of posts.
    x,y = 7.52,1.074
    f.beam(stone,x,y,-.05,1.889,.636,.171,'screen')
    f.beam(brick,x,y,.121,1.714,.437,1.921,'screen')
    f.d.box('screen',None,(1.714,.437,2.042),f.p(x,y),f.angle,'collision')
    for k,z in enumerate((.163,.37,.465,1.673,1.835,1.993)):
        f.beam(stone,x,y,z,1.818,.518,.084 if k%2 else .055,'screen')
    for side in (-1,1):
        f.beam(dark,x,y+.234*side,.599,1.322,.038,.885,'medallion')
        for sign in (-1,1):
            f.beam(stone,x+.687*sign,y+.225*side,.515,.076,.096,1.148,'screen')
        for h in (.563,1.524):
            f.beam(stone,x,y+.234*side,h,1.356,.066,.056,'screen')
        for k in range(9):
            u = x+(k-4)*.178
            for j in range(6):
                v,w = u+.044*cos(j*pi/3),1.791+.044*sin(j*pi/3)
                f.line(stone,(v,y+.218*side,w),(v,y+.274*side,w),.022,6,'lotus')
        _pitch(f,x-.976,x+.976,y+.346*side,y,2.081,2.274,tile,dark,trim)
    f.line(trim,(x-1.012,y,2.33),(x+1.012,y,2.33),.078,8,'screen')
    _relief(f,x,y,stone)
    for i,text in enumerate(('西斋，本校早期学生寝室。','1907年随新址校舍同期落成，',
                             '砖木结构，由南向北，原建四排，','每排十间，外筑通廊。')):
        _letters(f,'north-xizhai-gold',text,x,y-.2545,1.263-.143*i,.076)


def _cycle(f,key,paint,metal,tyre,base,city):
    # Wheel centres are one metre apart. Build the section as a single swept
    # rim rather than leaving gaps between dozens of little cylinders.
    radius,z = .338,base+.338
    def tube(mat,a,b,r=.016):
        f.line(mat,a,b,r,6,'cycle')
    touches = []
    for x in (-.51,.51):
        profile = [(.283,.011),(.296,.015),(.307,.022),(.329,.019),
                   (radius,0),(.329,-.019),(.307,-.022),(.296,-.015),(.283,-.011)]
        n = 20
        for mat,indices in ((tyre,(2,3,4,5,6)),(metal,(6,7,8,0,1,2))):
            verts,faces = [],[]
            m = len(indices)
            for i in range(n):
                t = 2*pi*i/n
                for j,k in enumerate(indices):
                    r,y = profile[k]
                    verts.append(f.p(x+r*cos(t),y,z+r*sin(t)))
                    if j:
                        a,b = m*i+j,m*((i+1)%n)+j
                        faces.append((a-1,b-1,b,a))
            wheel = f.d.solid(mat,verts,faces,'wheels')
            if mat==tyre:
                rubber = wheel
                touches.append(f.p(x,0,base))
        for i in range(10):
            t = pi*(i+.46)/5
            tube(metal,(x,.027*(-1)**i,z),(x+.291*cos(t),0,z+.291*sin(t)),.0036)
        tube(metal,(x,-.064,z),(x,.064,z),.033)
    crank,seat,neck = (-.105,0,base+.285),(-.218,0,base+.752),(.369,0,base+.806)
    fork = (.409,0,base+.639)
    for a,b in ((crank,seat),(crank,fork),(seat if not city else (-.142,0,base+.439),neck),(fork,neck)):
        tube(paint,a,b,.024)
    for side in (-1,1):
        rear = (-.51,side*.047,z)
        tube(paint,rear,seat,.012)
        tube(paint,rear,crank,.013)
        tube(paint,(.51,side*.047,z),fork,.014)
        tube(metal,(rear[0],-.058,z+side*.035),(-.105,-.058,base+.285+side*.087),.006)
        tube(metal,(-.105,side*.07,base+.285),(-.105,side*.07,base+.285+side*.151),.011)
        f.beam(tyre,-.105,side*.129,base+.27+side*.151,.057,.12,.027,'pedal')
    tube(metal,(-.105,-.078,base+.285),(-.105,.078,base+.285),.028)
    tube(tyre,(-.105,-.071,base+.285),(-.105,-.048,base+.285),.089)
    tube(metal,seat,(-.245,0,base+.865),.018)
    f.beam(tyre,-.257,0,base+.852,.156,.15,.051,'saddle')
    f.beam(tyre,-.151,0,base+.859,.092,.064,.036,'saddle')
    h = base+(.996 if city else .925)
    tube(metal,neck,(.374,0,h),.017)
    for s in (-1,1):
        tube(metal,(.374,0,h),(.337,.187*s,h+.036),.013)
        tube(tyre,(.337,.187*s,h+.036),(.29,.299*s,h+.042),.019)
    if city:
        f.beam(tyre,.545,0,h-.24,.269,.332,.018,'basket')
        for s in (-1,1):
            tube(metal,(.484,.091*s,z),(.545,.127*s,h-.238),.009)
            for k in range(5):
                u = k*.066
                tube(tyre,(.413+u,s*.163,h-.225),(.413+u,s*.163,h-.038),.006)
                tube(tyre,(.545+.132*s,u-.132,h-.225),(.545+.132*s,u-.132,h-.038),.006)
            for dz in (-.139,-.038):
                tube(tyre,(.413,.163*s,h+dz),(.677,.163*s,h+dz),.009)
                tube(tyre,(.545+.132*s,-.163,h+dz),(.545+.132*s,.163,h+dz),.009)
    else:
        for s in (-1,1):
            tube(metal,(-.51,s*.054,z),(-.625,s*.064,base+.704),.009)
            tube(metal,(-.719,s*.064,base+.704),(-.205,s*.064,base+.704),.009)
        for k in range(5):
            tube(metal,(-.714+.097*k,-.064,base+.704),(-.714+.097*k,.064,base+.704),.008)
    tube(tyre,crank,(-.268,.181,base),.01)
    f.d.box(key,None,(1.684,.164,h-base),f.p(0,0,base),f.angle,'collision')
    return rubber,touches


def _shelter(d,stone,red,green,dark):
    # The segmented roof lies parallel to the second-latitude-road boundary,
    # behind the two west exits, not in the alley between them.
    f = Frame(d,(-208.54,-36.445),(-147.627,-52.493))
    steel = d.mat('steel','9ca6aa','车棚镀锌檩条与车轮圈',.39,.52)
    frame = d.mat('frame','44545b','车棚蓝灰钢架',.47,.35)
    canopy = d.mat('canopy','505d68','车棚分缝板面',.44,.21)
    tyre = d.mat('tyre','26282a','胎面、座垫与车把胶套',.88)
    colors = (green,steel,red,frame,dark,d.mat('blue','386186','自行车烤漆蓝',.28,.37))
    base = .059
    floor = _walk(f,'parking',stone,7,43,1.1,10.4,base)
    feet,shoes = [],[]
    ys = [1.1+.775*i for i in range(13)]
    def height(y):
        return 3.731-.043*(y-5.75)**2
    for i,y in enumerate(ys):
        f.line(frame,(7,y,height(y)-.061),(43,y,height(y)-.061),.061,6,'purlin')
        if i:
            a = ys[i-1]
            f.sheet(canopy,(7,a,height(a)),(43,a,height(a)),(43,y,height(y)),(7,y,height(y)),group='shell')
    for j in range(10):
        x = 7.27+3.94*j
        for a,b in zip(ys,ys[1:]):
            f.line(steel,(x,a,height(a)+.013),(x,b,height(b)+.013),.046,6,'rib')
            f.line(frame,(x,a,height(a)-.128),(x,b,height(b)-.128),.067,6,'truss')
            f.line(frame,(x,a if a<5.75 else b,2.578),(x,b if a<5.75 else a,height(b if a<5.75 else a)-.128),.027,5,'truss')
        chord = f.beam(frame,x,5.75,2.462,.117,8.934,.127,'chord')
        for s in (-1,1):
            y = 5.75+4.36*s
            foot = f.beam(steel,x,y,base,.302,.302,.087,'anchor')
            post = f.beam(frame,x,y,base+.087,.129,.129,2.462-base-.087,'upright')
            feet.append(f.p(x,y,2.462))
            shoes.append(f.p(x,y,base+.087))
            f.d.box(f'parking-post-{j}-{1+s}',None,(.129,.129,2.462-base),f.p(x,y,base),f.angle,'collision')
            f.line(frame,(x,y,1.94),(x,y-.631*s,2.477),.049,4,'brace')
            if j in (0,5,9):
                f.line(steel,(x,y+.156*s,base+.087),(x,y+.156*s,2.764),.059,8,'downpipe')
    d.contact(chord,post,feet)
    d.contact(post,foot,shoes)
    for y in (1.207,10.293):
        f.beam(steel,25,y,2.657,36.074,.176,.109,'gutter')
    touches = []
    for side in (-1,1):
        y = 5.75+side*3.587
        for i in range(9):
            x = 9.24+3.94*i
            f.line(frame,(x-1.734,y,.266),(x+1.734,y,.266),.038,7,'stand')
            for sign in (-1,1):
                f.line(frame,(x+sign*1.702,y,base),(x+sign*1.702,y,.266),.041,6,'stand')
            for k in range(4):
                u = x+(k-1.5)*.823
                for sign in (-1,1):
                    a = u+sign*.064
                    f.line(steel,(a,y,.266),(a,y-side*.335,base+.04),.015,5,'rack')
                n = 4*i+k+(36 if side>0 else 0)
                if (n*19+n//5)%11>=5:
                    continue
                # Occupied slots only. Wheels meet their channels; leave big
                # free gaps and a through aisle between the two facing banks.
                r = .033*sin(n*3.1)
                bike = Frame(d,f.p(u-r,y-.776*side)[:2],f.p(u,y+.224*side)[:2])
                rubber,points = _cycle(bike,f'cycle-{n}',colors[(i+3*k+n//7)%len(colors)],steel,tyre,base,n%3==0)
                touches.extend(points)
    d.contact(rubber,floor,touches)
    return [camera(d,'xizhai-shelter','西斋后 · 自行车棚',f.p(46.03,5.66,1.66),f.p(36.33,5.846,1.53),73),
            camera(d,'xizhai-cycle','车棚 · 车列与桁架',f.p(39.58,4.79,1.55),f.p(35.47,2.084,1.13),83)]


def xizhai():
    d = Detail('north-xizhai','沿用 north-elevations 两排东山墙、拱匾和错位屋脊；参 Beiyuan-011/work/west.py 连檐、十间、青柱。')
    sources,locator,note = d.observation
    d.basis(sources+['alumni-walk-02','north','north-yun3','north-cnr3','north-cns15','north-sina36',
                     'nk-walk-2343','nk-walk-2452','nk-walk-5210','nk-walk-5284','nk-walk-5611','nk-visit-740',
                     'nk-walk-2410','tour24-60','tour24-61','tour24-62','tour24-65','tour24-66','tour24-67','tour24-68','tour24-69'],
            locator+' 234.3s一排东拱位于窗墙南侧，不复制匾额；245.2/528.4/561.1s与图67–69吊顶、方窗、二排九室，'
            '521s及图62前廊、实践基地牌，图65影壁铭文节录、图66背面习武浮雕轮廓简绘；241s及图60–61藤架、垂直廊。'
            '按回访西斋相连，推定前廊转接682064902；西出车棚参卫星u735–920/v970–1060分缝长顶和津云航拍左侧。'
            '廊道具体折点、房序、棚位尺寸、桁架形式及车辆数量均为推定。'+TRADITIONAL_CREDIT,note)
    brick, clay, paint, wood, trim = ('north-xizhai-'+s for s in ('brick','clay','green','dark','ridge'))
    stone = d.mat('stone','bcb4a2','磨石门槛与窗台')
    glass = d.mat('glass','475e64','灰蓝色木窗玻璃',.27,.2)
    tile = [d.mat('tile','615957','灰褐筒瓦'),d.mat('tile-light','776f66','浅灰瓦'),clay]
    red = d.mat('red','774234','红褐木门窗')
    floor = d.mat('paver','a59786','廊下方砖')
    pine = d.mat('pine','3a6554','绿漆梁托')
    lamp = d.mat('lamp','ffe2ad','磨砂玻璃灯罩')
    colors = brick, stone, red, paint, clay, glass
    ceiling = d.mat('ceiling','e6dfc6','浅色条板吊顶')
    cameras = []
    for row in ('first','second'):
        roof = next(c for c in d.asset.components if c.id == row+'-tile-roof').geometry['vertices']
        east = east_return(d,row,brick)
        # In the film the first arch looks *straight through* to the rear.
        # Shift its entire gallery to the side of the retained window gable.
        extra = 2.27 if row=='first' else 0
        tail = Frame(d,roof[3][:2],roof[5][:2])
        axis = Frame(d,tail.p(-extra,0)[:2],east.p(-extra,0)[:2])
        west = Frame(d,roof[5][:2],axis.p(0,0)[:2])
        length = axis.span
        w,eave,ridge = west.span,roof[0][2],roof[1][2]
        roof_tiles(d,roof,colors,tile,trim)
        if extra:
            _pitch(axis,0,length,-.062,extra,3.353,eave,tile,red,trim)
            eave = 3.3
        else:
            cameras.append(_trellis(axis,red,stone,wood))
        # The back room line is closed, while the covered lane remains walkable.
        run = Frame(d,axis.p(.244,2.055)[:2],axis.p(length-.244,2.055)[:2])
        rear = Frame(d,axis.p(length-.244,w-.194)[:2],axis.p(.244,w-.194)[:2])
        room_run(run,False,colors,eave,row)
        room_run(rear,True,colors,roof[0][2],row)
        axis.beam(wood,length/2,(w+2.055)/2,eave-.137,length-.488,w-2.078,.137,'soffit')
        axis.beam(ceiling,length/2,1.142,eave-.273,length-.485,1.907,.096,'soffit')
        _walk(axis,row+'-grade',floor,-.022,length+.021,-.016,2.073,.064)
        axis.beam(stone,length/2,.053,.064,length-.501,.172,.021,'walk')
        d.box(row+'-rooms',None,(length-.488,w-2.249,eave),axis.p(length/2,(2.055+w-.194)/2),axis.angle,'collision')
        lintel = axis.beam(paint,length/2,.32,eave-.338,length-.488,.189,.201,'architrave')
        for i in range(10):
            x = .244+(i+.5)*run.span/10
            axis.line(wood,(x,1.13,eave-.298),(x,1.13,eave-.273),.154,12,'lamp')
            axis.line(lamp,(x,1.13,eave-.343),(x,1.13,eave-.298),.134,12,'lamp')
            for j in range(12):
                axis.beam(stone,x+(j-5.5)*run.span/120,1.188,eave-.277,.008,1.703,.005,'joint')
            for j in range(5):
                axis.beam(clay,x+(j-2)*run.span/50,1.056,.064,.015,1.764,.004,'grout')
        post_points = []
        for j in range(11):
            x = .47+j*(length-.94)/10
            axis.beam(stone,x,.32,.052,.263,.266,.269,'pedestal')
            axis.beam(paint,x,.32,.321,.167,.167,eave-.899,'post')
            axis.beam(pine,x,.32,eave-.578,.24,.248,.142,'capital')
            cap = axis.beam(paint,x,.32,eave-.436,.391,.304,.098,'capital')
            post_points.append(axis.p(x,.2255,eave-.338))
            for sign in (-1,1):
                axis.line(paint,(x,.32,eave-.86),(x+sign*.427,.32,eave-.345),.058,4,'brace')
            d.box(f'{row}-post-{j}',None,(.19,.19,eave-.338),axis.p(x,.32),axis.angle,'collision')
        d.contact(lintel,cap,post_points)
        # Both rear gables have deep arched passages and carved timber barge boards.
        gateway(west,colors,west.span-1.126,eave,row+'-west',back=True)
        peak = dist(roof[2][:2],roof[5][:2])
        high = roof[0][2]
        west.sheet(brick,(0,0,high),(tail.span,0,high),(peak,0,ridge))
        if extra:
            west.pane(brick,0,tail.span,eave,high)
            west.sheet(brick,(tail.span,0,eave),(west.span,0,eave),(tail.span,0,high))
        for x in (0,tail.span):
            west.line(wood,(x,-.048,high),(peak,-.048,ridge),.089,7,'barge')
        west.beam(paint,west.span/2,-.062,eave-.237,west.span,.163,.177,'lintel')
        for j in range(4):
            west.beam(wood,peak,-.046,eave+.257+j*.128,.988-.106*j,.097,.071,'vent')
        if row=='first':
            # Unobserved portion of the fire gable behind the tree.
            east.sheet(brick,(5.02,0,4.11),(5.92,0,4.11),(5.92,0,4.89),(5.02,0,5.39))
            east.line(wood,(5.02,-.044,5.39),(5.92,-.044,4.89),.068,6,'barge')
            for a,b,z in ((.88,2.34,5.84),(2.34,3.39,6.37),(3.39,4.42,5.84),(4.42,5.02,5.39),(5.92,6.33,4.89)):
                east.beam(clay,(a+b)/2,.114,z,b-a+.077,.365,.074,'coping')
            east.beam(stone,3.305,-.071,.738,1.346,.314,.124,'sill')
            east.beam(stone,3.305,-.049,2.797,1.335,.268,.127,'head')
            gate = Frame(d,east.p(-2.27,0)[:2],east.p(0,0)[:2])
            gateway(gate,colors,1.135,3.3,'first-side')
            gate.beam(paint,1.135,.063,3.192,2.297,.316,.146,'lintel')
            # A short fixed lattice return south of the first filmed arch.
            for x in (-.93,-.041):
                gate.beam(pine,x,.037,.026,.081,.084,1.812,'lattice')
            for z in (.205,.536,1.681):
                gate.beam(pine,-.484,.04,z,.839,.061,.073,'lattice')
            for k in range(8):
                x = -.845+.103*k
                gate.beam(pine,x,.04,.262,.034,.053,.281,'lattice')
                for s in (-1,1):
                    for j in range(6):
                        y = .04+.017*s
                        z = .581+.184*j
                        gate.line(pine,(x-.051*s,y,z),(x+.051*s,y,z+.184),.018,4,'lattice')
            d.box('first-lattice',None,(.966,.084,1.8),gate.p(-.484,.037),gate.angle,'collision')
            _screen(east,stone,brick,tile,trim,wood)
            cameras.extend([camera(d,'xizhai','西斋 · 两排东山门',east.p(7.2,-15.3,2.9),east.p(6.47,0,2.53),76),
                            camera(d,'xizhai-first','西斋一排 · 直廊',gate.p(1.135,-1.61,1.55),gate.p(1.135,8.82,1.4),74),
                            _gallery(east,colors,tile,trim,lamp)])
        else:
            gateway(east,colors,1.135,eave,'second-east',measured=True)
            _school_plate(east,stone,red)
            # Complete only the unobserved right slope above the original east wall.
            x = 1.831+(w-1.831)*(ridge-3.65)/(ridge-eave)
            east.sheet(brick,(1.831,0,3.65),(x,0,3.65),(1.831,0,ridge))
            east.line(wood,(1.831,-.058,ridge),(w,-.058,eave),.101,7,'barge')
            east.line(wood,(.268,-.058,3.65),(1.831,-.058,ridge),.101,7,'barge')
            for x in (.54,4.22):
                east.beam(paint,x,-.088,.214,.136,.116,2.67,'post')
                east.beam(stone,x,-.099,0,.216,.211,.214,'pedestal')
                east.beam(pine,x,-.107,2.739,.276,.222,.128,'capital')
            east.beam(paint,w/2,-.132,2.867,w,.241,.143,'lintel')
            for x in (.79,1.48):
                east.beam(wood,x,-.025,2.361,.032,.068,.399,'sign')
            for z in (2.338,2.76):
                east.beam(wood,1.135,-.025,z,.724,.068,.023,'sign')
            cameras.extend([camera(d,'xizhai-lane','西斋二排 · 廊下',axis.p(length-2.2,.865,1.61),axis.p(length-10.3,1.61,1.57),82),
                            camera(d,'xizhai-door','西斋二排 · 门下',east.p(3.584,-1.342,1.63),east.p(1.33,.17,1.655),88),
                            camera(d,'xizhai-court','西斋二排 · 小院',axis.p(18,-.92,1.62),axis.p(28,-.26,1.48),78)])
    cameras.extend(_shelter(d,stone,red,paint,wood))
    d.save()
    return cameras


def camera(d, key, name, eye, target, fov):
    return dict(id=key,asset_id=d.id,name=name+' · 推定',eye=eye,target=target,fov=fov)


if __name__=='__main__':
    atomic(BUILD/'west-cameras.json',hanying()+dining()+xizhai())
