"""North court detail. Coordinates in each frame are right, back, height (m)."""
from math import atan2, cos, hypot, pi, sin, tau
from pathlib import Path
from random import Random
import json

import cv2
import numpy as np
import shapely as sh

from campus_studio.core import STUDIO, read
from campus_studio.detail import Detail
from campus_studio.sources import index, source_path
from campus_studio.inscription import BRUSH_CREDIT, TRADITIONAL_CREDIT, brush, traditional


survey = json.loads((Path(__file__).parents[1] / 'survey/NorthGround.json').read_text())
C, X, Y, G, T = [np.array(survey['axes'][key]) for key in ('C', 'X', 'Y', 'G', 'T')]


def xy(a, b):
    return C + a*X + b*Y


def triangles(shape):
    for t in sh.get_parts(sh.constrained_delaunay_triangles(shape)):
        if t.area > 1e-10:
            yield list(sh.orient_polygons(t).exterior.coords)[:3]


class Frame:
    def __init__(self, d, origin, right):
        self.d = d
        self.origin = np.asarray(origin)
        self.x = right/np.linalg.norm(right)
        self.y = np.array([-self.x[1], self.x[0]])
        self.angle = atan2(self.x[1], self.x[0])

    def sub(self, x, y, a=0):
        return Frame(self.d, self.p(x, y, 0)[:2], cos(a)*self.x + sin(a)*self.y)

    def p(self, x, y, z):
        return (self.origin[0]+x*self.x[0]+y*self.y[0], self.origin[1]+x*self.x[1]+y*self.y[1], z)

    def local(self, name):
        c = next(c for c in self.d.asset.components if c.id == name)
        pts = np.array(c.geometry['vertices'])
        pts[:,:2] = (pts[:,:2]-self.origin) @ np.array([self.x, self.y]).T
        return pts

    def box(self, m, x,y,z, w,b,h, group='stone', a=0):
        return self.d.block(m, self.p(x,y,z), (w,b,h), self.angle+a, group=group)

    def stop(self, key, x,y,z, w,b,h):
        self.d.box(key, None, (w,b,h), self.p(x,y,z), self.angle, 'collision')

    def bar(self, m, p, q, r, n=8, group='trim'):
        return self.d.rod(m, self.p(*p), self.p(*q), r, sides=n, group=group)

    def line(self, m, points, r, n=6, group='trim'):
        for p,q in zip(points, points[1:]):
            self.bar(m, p, q, r, n, group)

    def face(self, m, v, group='inset'):
        self.d.face(m, [self.p(*pt) for pt in v], group=group)

    def rings(self, m, loops, group, caps=True):
        n = len(loops[0])
        v = [self.p(*pt) for ring in loops for pt in ring]
        faces = []
        for i in range(0, len(v)-n, n):
            for j in range(n):
                a,b = i+j,i+(j+1)%n
                faces.extend(((a,b,b+n), (a,b+n,a+n)))
        if caps:
            faces.extend((list(range(n-1,-1,-1)), list(range(len(v)-n,len(v)))))
        return self.d.solid(m, v, faces, group=group)

    def loft(self, m, levels, n=16, group='turned', phase=0):
        circle = [(cos(phase+i*tau/n), sin(phase+i*tau/n)) for i in range(n)]
        return self.rings(m, [[(x+a*cs,y+b*sn,z) for cs,sn in circle] for z,x,y,a,b in levels], group)

    def turn(self, m, x, y, levels, n=20, group='turned', phase=0):
        return self.loft(m, [(z,x,y,r,r) for z,r in levels], n, group, phase)

    def oval(self, m, x,y,z, a,b,c, n=12, k=6, group='figure'):
        latitudes = [(j/(k-1)-.5)*3.02 for j in range(k)]
        return self.loft(m, [(z+c*sin(l),x,y,a*cos(l),b*cos(l)) for l in latitudes], n, group)

    def lettering(self, m, faces, group='inscription'):
        # Keep shared edges indexed, even at the very small scale of painted numerals.
        index = {}
        mesh = [[index.setdefault(pt,len(index)) for pt in face] for face in faces]
        self.d.solid(m,[self.p(*pt) for pt in index],mesh,group)

    def text(self, m, s, x,y,z, size, step, vertical=False, tilt=0, script=brush):
        cs,sn = size*cos(tilt),size*sin(tilt)
        for j,ch in enumerate(s):
            ofs = step*(j-(len(s)-1)*.5)
            u,h = (x,z-ofs) if vertical else (x+ofs,z)
            self.lettering(m, ([(u+a*cs-b*sn,y,h+a*sn+b*cs) for a,b in tri] for tri in script(ch)))

    def frieze(self, m, x,y,z, w,h,t,b):
        for s in (-1,1):
            self.box(m,x+s*(w-t)/2,y,z,t,b,h,'frame')
            self.box(m,x,y,z+(h-t)*(1+s)/2,w-2*t,b,t,'frame')

    def profile(self, names):
        patches = []
        for name in names:
            c = next(c for c in self.d.asset.components if c.id == name)
            vs = self.local(name)[:,[0,2]].round(5)
            patches.extend(sh.Polygon(vs[f]) for f in c.geometry['faces'])
        return sh.union_all(patches, grid_size=.00001)

    def engrave(self, surface, transcript, letters, depth, script=brush, rectangular=False):
        # The measured elevations are mosaics: the old glyphs are holes in the substrate.
        # Heal those cuts before sinking the new painted strokes below the same plane.
        parts = {c.id:c.material_id for c in self.d.asset.components}
        panel = self.profile([surface,transcript])
        if rectangular:
            panel = panel.convex_hull
        # The font triangles already share vertices. Grid-snapping them separately
        # creates minute slivers where a Bézier outline crosses the snap grid.
        strokes = sh.coverage_union_all([sh.Polygon([(x+size*u,z+size*h) for u,h in tri])
                                         for ch,x,z,size in letters for tri in script(ch)])
        if not panel.contains(strokes):
            raise ValueError(f'{transcript} crosses panel edge or mineral seam')
        self.d.omit(surface,transcript)
        self.lettering(parts[surface], ([(u,0,h) for u,h in tri]
                       for tri in triangles(panel.difference(strokes))), 'tablet')
        # Reverse the reveal so the walls face into the recess, not into the stone.
        self.lettering(parts[transcript], (face for poly in sh.get_parts(sh.orient_polygons(strokes))
                       for face in self.reveals(poly,depth,0)), 'incision')
        self.lettering(parts[transcript], ([(u,depth,h) for u,h in tri] for tri in triangles(strokes)))
        return panel

    def extrude(self, names, m, depth, group='return', front=0, back=True, tolerance=0, inset=None):
        # Union the tessellated frontage before building returns: no mirrored calligraphy.
        shape = self.profile(names)
        if inset is not None:
            shape = shape.union(inset,grid_size=.00001)
        if tolerance:
            shape = shape.buffer(tolerance,join_style='mitre').buffer(-tolerance,join_style='mitre').simplify(tolerance)
        for poly in sh.get_parts(sh.orient_polygons(shape)):
            if poly.geom_type != 'Polygon':
                continue
            for face in self.reveals(poly,front,depth):
                self.face(m,face,group)
            if back:
                for tri in triangles(poly):
                    self.face(m, [(x,depth,z) for x,z in reversed(tri)], group)

    @staticmethod
    def reveals(poly, front, depth):
        for ring in (poly.exterior, *poly.interiors):
            for (x,z),(u,h) in zip(ring.coords, ring.coords[1:]):
                yield [(x,front,z),(x,depth,z),(u,depth,h),(u,front,h)]


def stone():
    d = Detail('north-stone', '沿 NorthGround.stone 已定正投影的逐点边界向背侧放样，参考 Beiyuan-011/work/motto.py 肩颈、层理与 profile-3 石脚。按 profile-3 红字位置重排两组校训，字槽深度、石厚、背纹、花带属推定。'+BRUSH_CREDIT)
    f = Frame(d, xy(109.47357,9.85184), Y)
    # profile-3: the two 允 differ in size. The second phrase rises slightly at 新.
    f.engrave('upper-silhouette','motto-transcript',[
        ('允',-1.583,1.144,.429),('公',-1.093,1.125,.421),('允',-.612,1.139,.414),('能',-.127,1.123,.438),
        ('日',.456,1.150,.368),('新',.943,1.183,.442),('月',1.367,1.150,.435),('异',1.820,1.150,.419),
    ],.011)
    rng = Random(1904)
    patina = [d.mat('slate','737564','青灰矿脉'), 'north-stone-body', d.mat('warm','989680','风化石灰'),d.mat('quartz','b2ab90','浅石英')]
    earth = d.mat('soil','514937','土层')
    leaf = [d.mat('leaf','41582b','草叶'),d.mat('sun','74833e','草梢')]
    v = f.local('motto-face')[:,[0,2]]
    c = next(c for c in d.asset.components if c.id=='motto-face')
    outline = sh.orient_polygons(sh.union_all([sh.Polygon(v[face]) for face in c.geometry['faces']]))
    loop = []
    for p,q in zip(outline.exterior.coords,outline.exterior.coords[1:]):
        count = 1+int(hypot(q[0]-p[0],q[1]-p[1])/.17)
        loop.extend([(p[0]+(q[0]-p[0])*i/count,p[1]+(q[1]-p[1])*i/count) for i in range(count)])
    rear = []
    for j,(dep,w,h) in enumerate([(0,1,1),(.09,1.018,1.006),(.27,1.045,1.02),(.49,1.04,1.02),(.75,.99,.983),(1.02,.94,.94),(1.26,.87,.855),(1.40,.77,.76),(1.50,.63,.63),(1.58,.52,.52),(1.62,.38,.37),(1.66,.21,.20),(1.68,.10,.09)]):
        row = []
        for i,(x,z) in enumerate(loop):
            a = min(1,j/2)
            rough = a*(.029*sin(7*x+z+dep)+.023*sin(16*x+dep*12)+rng.uniform(-.028,.028))
            u = x*w+rough+.09*(1-w)
            y = dep+a*(.025*sin(5*x+2*z)+rng.uniform(-.014,.014))
            height = max(0,z*h+max(0,j-7)*.16+(rough if z>.05 else 0))
            row.append((u,y,height))
        if rear:
            for i in range(len(loop)):
                a,b,c,e=rear[i-1],row[i-1],row[i],rear[i]
                tint = sin(7*a[0]+3*a[1]-a[2])+.5*sin(16*a[0]-a[2]+a[1])
                m = patina[0 if tint<-.86 else 2 if tint>.72 else 1]
                f.face(m,[a,b,c],'rock')
                f.face(m if rng.random()<.89 else rng.choice(patina),[a,c,e],'rock')
        rear = row
    for i in range(len(loop)):
        f.face(patina[1],[rear[i],rear[i-1],(.08,1.685,.88)],'rock')
    d.poly('solid-core',None,[f.p(x,y,0)[:2] for x,y in [(-2.66,0),(2.66,0),(2.55,1.02),(1.56,1.53),(-1.67,1.53),(-2.45,1.02)]],height=1.95,role='collision')
    f.loft(earth,[(.002,0,.71,3.31,1.79),(.085,0,.71,3.26,1.76)],48,'bed')
    for i in range(560):
        t = (i%140+.43*(i//140))*tau/140
        r = .772+.071*(i//140)
        x,y = 3.26*r*cos(t),.71+1.76*r*sin(t)
        for j in range(3):
            a = i+j*2.1
            f.face(leaf[(i+j)%2],[(x-.044*cos(a),y-.044*sin(a),.082),(x+.044*cos(a),y+.044*sin(a),.082),(x-.065*sin(a),y+.065*cos(a),rng.uniform(.13,.265))],'sedge')
    d.save()


def well():
    d = Detail('north-well', 'NorthGround.well 平面与 north-tour3 上弧牌右起读字，参考 Beiyuan-011/work/well.py 井圈、卷草与金属节点。小字仅排版分布，未据旧版以井名代刻。'+TRADITIONAL_CREDIT)
    f = Frame(d,xy(128.25663,24.43561),X)
    iron = 'north-well-iron'
    wear = d.mat('wear','69695e','磨亮铸铁边',.45,.42)
    water = d.mat('deep','193036','井底暗水',.25)
    grout = d.mat('joint','827966','井圈石缝')
    f.turn(water,0,0,[(.012,.20),(.064,.20)],24)
    for j in range(8):
        a = j*pi/4
        r = f.sub(0,0,a)
        r.box(grout,1.561,0,.114,.009,1.285,.014)
        for x in [-.42,0,.42]:
            r.box(grout,1.561,x,.004,.01,.01,.108)
        r.box(grout,1.092,0,.165,1.04,.008,.004)
        for z,rad in [(.362,.545),(.624,.412)]:
            r.box(grout,rad,0,z,.006,2*rad*.41,.012)
        x,y = 1.377*cos(a+pi/8),1.377*sin(a+pi/8)
        f.turn(iron,x,y,[(.16653,.112),(.227,.112),(.254,.087),(.308,.087)],8,phase=pi/8)
        f.turn(wear,x,y,[(1.207,.089),(1.233,.089),(1.257,.082)],8,phase=pi/8)
        f.turn(iron,x,y,[(1.275,.09),(1.306,.079),(1.323,.055)],8,phase=pi/8)
    for s in (-1,1):
        for z in (.266,.382,2.377,3.441,3.551):
            f.turn(wear,s*1.282,0,[(z,.111),(z+.016,.113),(z+.041,.097)],14)
        f.turn(iron,s*1.282,0,[(3.912,.043),(4.058,.004)],12)
    f.extrude(['rim','arched-sign'],iron,.079)
    def bow(u):
        return 3.453-.213*u*u
    for dz in (.017,-.49):
        f.line(iron,[(x,-.009,bow(x)+dz) for x in np.linspace(-1.23,1.23,33)],.018)
    for s in (-1,1):
        f.line(iron,[(s*x,0,z) for x,z in [(.01,3.47),(.39,3.751),(.73,3.636),(1.28,3.152)]],.014)
        for x,z,r in [(.19,3.603,.137),(.55,3.536,.129),(.885,3.409,.133),(1.152,3.189,.129)]:
            f.line(iron,[(s*(x+r*(1-.9*t)*cos(t*8.7+pi)),.005,z+r*(1-.9*t)*sin(t*8.7+pi)) for t in np.linspace(0,1,23)],.012)
    title = '光緒三十四年第一班學生畢業紀念'
    for j,ch in enumerate(reversed(title)):
        x = (j-7)*.137
        f.text(iron,ch,x,-.0015,bow(x)-.144,.117,0,tilt=atan2(-.426*x,1),script=traditional)
    rng = Random(1913)
    for x in np.linspace(-1.15,1.15,34):
        for j in range(3):
            for k in range(3):
                f.box(iron,x,-.003,bow(x)-.28-.054*j-.013*k,rng.uniform(.019,.043),.006,.008,'lines')
    d.save()


def plaque_strokes(f):
    # Recover the missing right radical of 津 from the same exposure as the left.
    # Pixel cells preserve the one-pixel cross strokes that a contour can collapse.
    grey = cv2.imread(str(source_path(index()['gate-east-front'])),cv2.IMREAD_GRAYSCALE)
    y,x = np.nonzero(grey[1280:1323,1302:1339] < 125)
    ink = sh.union_all(sh.box(x-.5,y-.5,x+.5,y+.5)).simplify(.51)
    cam = next(c for c in read(STUDIO/'cameras.json') if c['photo_id']=='gate-east-front')
    rays = np.array(cam['rotation']) @ np.diag([1,-1,-1]) @ np.linalg.inv(cam['intrinsics'])
    eye = np.array(cam['position']) - np.r_[G,0.]
    plane = -7*read(STUDIO/'survey/GateBuild.json')['frame']['m_per_q']
    def project(u,v):
        ray = rays @ [1302+u,1280+v,1]
        pt = eye + ray*((plane-eye[:2]@f.y)/(ray[:2]@f.y))
        return (pt[:2]@f.x,plane-.0019,pt[2])
    f.lettering('north-east-gate-strokes',([project(x,y) for x,y in reversed(t)] for t in triangles(ink)),'plaque')


def east_gate():
    d = Detail('north-east-gate','实拍 gate-east-front、gate-east-oblique 与原 GateBuild.json 控制优先。Beiyuan-011/work/entrance.py 的侧室、背檐及石墩作补面参照；不移动正门铭牌和门扇，北跨留空。补左匾“津”右部：正照 [1302,1280:1339,1323] 在原灰度阈值 125 下按像素外缘反投影。')
    sources,locator,uncertainty=d.observation
    d.basis(sources+['gate-east-front','gate-east-oblique'],locator,uncertainty)
    f = Frame(d,G,T)
    plaque_strokes(f)
    m = lambda s:'north-east-gate-'+s
    cornice,stone,frame,roof,glass = map(m,['cornice','ashlar','kiosk-frame','kiosk-roof','kiosk-glass'])
    steel = d.mat('brushed','a2a39e','不锈钢',.36,.57)
    dark = d.mat('groove','5f544b','滴水槽')
    sand = d.mat('granite','89837c','灰花岗岩')
    # The right side passage is the only open bay. All fitments stay outside T=3.58–4.90.
    for i in range(143):
        f.box(cornice,(i-71)*.082,3.219,5.042,.045,.072,.174,'teeth')
    for s in (-1,1):
        for j in range(38):
            f.box(cornice,s*5.977,.017+j*.082,5.042,.07,.044,.174,'teeth')
        f.box(cornice,s*5.412,1.78,4.428,.774,1.63,.034,'soffit')
        for j in range(5):
            f.box(m('joint'),s*5.413,1.056+j*.325,4.419,.735,.012,.011,'soffit')
        for x,w in [(5.35,.859),(3.19 if s<0 else 3.147,.861)]:
            f.frieze(cornice,s*x,.98,1.12,.43,2.485,.042,.026)
            for z in (1.348,1.858,2.368,2.878,3.388):
                for offset in (-.325,0,.325):
                    f.box(m('joint'),s*x+offset,.972,z,.317 if not offset else .192,.01,.009,'courses')
            f.box(cornice,s*x,.994,3.902,w+.168,.066,.132,'courses')
        for x in (3.24,5.36):
            f.box(m('joint'),s*x,.969,.134,1.04,.008,.018,'courses')
    for x,w in [(-4.269,1.164),(-.02,5.36),(4.242,1.19)]:
        f.frieze(cornice,x,.971,4.133,w,.721,.039,.052)
        f.box(m('frame'),x,.96,4.096,w+.012,.034,.037)
        f.box(stone,x,.963,4.048,w-.071,.03,.038)
        for i in range(1,round(w/.67)):
            f.box(m('joint'),x+w*(i/round(w/.67)-.5),.953,4.181,.011,.01,.619,'courses')
    # Rear counter and right slider; frames project clear of the original cladding.
    for t,w in [(f.sub(5.7,-.646,pi),1.223),(f.sub(6.48,-1.35,pi/2),1.095)]:
        t.box(frame,0,-.021,.824,w,.045,1.10,'kiosk')
        t.box(glass,0,-.048,.875,w-.092,.014,1.002,'kiosk')
        t.box(frame,0,-.059,.855,.045,.022,1.039,'kiosk')
        t.box(frame,0,-.061,1.632,w-.05,.022,.037,'kiosk')
        t.box(roof,0,-.058,.786,w+.076,.153,.046,'kiosk')
        t.frieze(roof,0,-.058,.831,w+.007,1.104,.022,.021)
        for z in (2.002,2.055,2.108):
            t.box(frame,0,-.012,z,w*.64,.042,.029,'kiosk')
    for x in (5.145,6.226):
        f.box(frame,x,-2.064,.831,.245,.046,1.107,'kiosk')
        f.box(glass,x,-2.093,.876,.192,.015,1.011,'kiosk')
        f.box(frame,x,-2.104,1.522,.22,.022,.034,'kiosk')
    for x in (4.864,6.558):
        f.box(roof,x,-1.756,2.373,.066,2.32,.035,'flashing')
    for v in (-.588,-2.898):
        f.box(roof,5.711,v,2.373,1.63,.056,.035,'flashing')
    for x in (-5.46,-3.24,3.147):
        f.turn(sand,x,-1.604,[(0,.268),(.082,.268),(.124,.207)],20)
        f.oval(sand,x,-1.604,.357,.264,.264,.264,22,12,'bollards')
        f.stop('ball-'+str(round(x+6)),x,-1.604,0,.492,.492,.62)
    for j,x in enumerate((-2.12,-1.048,0,1.048,2.12)):
        f.turn(steel,x,-1.675,[(0,.168),(.023,.168),(.037,.112),(.648,.112),(.67,.098)],20)
        for z in (.124,.479,.55):
            f.turn(dark if z<.2 else m('reflector'),x,-1.675,[(z,.114),(z+.036,.114)],20)
        f.stop('steel-'+str(j),x,-1.675,0,.223,.223,.67)
    d.save()


def old_gate():
    d = Detail('north-old-gate','按 NorthGround.old-gate 临街四柱线、gate-boling-thumb 的拱门、路桩和灯形；Beiyuan-011/work/oldgate.py 的层叠柱帽、杯顶、转轴和锻铁关系补进深。')
    pts = np.array([next(c for c in d.asset.components if c.id==f'pier-{i}-stop').geometry['vertices'] for i in range(4)])
    centers = pts[:,:,:2].mean(1)
    f = Frame(d,centers[1:3].mean(0),centers[2]-centers[1])
    stone,cap,trim,foot,iron,gold,glass = ['north-old-gate-'+k for k in ('stone','cap','trim','sill','rail','filigree','lamp')]
    steel = d.mat('steel','a3a5a4','钢管立桩',.34,.55)
    stripe = d.mat('band','e4b449','黄环')
    for i,center in enumerate(centers):
        x = (center-f.origin)@f.x
        p = f.sub(x,0)
        w = np.linalg.norm(pts[i,0]-pts[i,-1])
        inner = i in (1,2)
        for z,h,delta,m in [(0,.657,.175,foot),(.657,.0885,.126,cap),(.7455,2.1355,0,stone),(2.881,.0505,.031,trim),(2.9315,.0885,.101,cap),(3.02,.29,0,stone),(3.31,.064,.064,trim),(3.374,.063,.128,stone),(3.437,.063,.201,trim),(3.50,.216,.053,stone),(3.716,.104,.217,trim),(3.82,.059,.295,cap)]:
            b = w+delta
            p.box(m,0,(b+.014)/2,z,b,b-.014,h)
        p.stop('pier-'+str(i),0,.456,0,w,.884,3.5)
        # The elevation's urn is a profile, not a second ornament in front of the carved one.
        d.omit(*(f'pier-{i}-{part}' for part in ('neck','urn','lip')))
        p.turn(stone,0,.425,[(3.879,.25),(3.944,.25),(3.955,.197)],8,phase=pi/8)
        p.turn(foot,0,.425,[(3.955,.102),(3.99,.125),(4.101,.167),(4.29,.19),(4.398,.148),(4.435,.18)],24)
        p.turn(cap,0,.425,[(4.425,.181),(4.454,.213),(4.486,.213)],24)
        for j in range(14):
            a = j*tau/14
            p.bar(cap,(.124*cos(a),.425+.124*sin(a),4.013),(.19*cos(a),.425+.19*sin(a),4.288),.012,5)
        p.frieze(trim,0,w+.014,.902,w*.71,1.846,.036,.041)
        for j in range(5):
            p.box(trim,0,.404,1.04+.39*j,w+.008,.792,.009,'joints')
        for z in (.29,.977,2.55):
            p.turn(iron,(-1 if i>1 else 1)*w/2,.039,[(z,.057),(z+.16,.057)],10)
        if inner:
            p.box(iron,0,-.047,2.226,.116,.139,.112,'mount')
            p.bar(iron,(0,-.072,2.284),(0,-.198,2.503),.029)
            p.turn(iron,0,-.198,[(2.433,.063),(2.48,.078),(2.517,.103)],16)
            p.oval(glass,0,-.198,2.606,.132,.132,.132,20,10,'opal')
            p.frieze(trim,0,-.019,1.721,.506,.443,.024,.051)
    f.extrude(['arch','arch-trim','voussoirs'],stone,.544,tolerance=.002)
    for i in range(3):
        f.extrude([f'leaf-{i}',f'leaf-{i}-accents'],iron,.068,'leaves')
    f.extrude(['openwork'],gold,.042,'scroll')
    f.box(iron,0,.038,.133,.071,.118,2.584,'lock')
    for s in (-1,1):
        f.oval(gold,s*.112,-.036,1.286,.051,.044,.052,group='lock')
        f.bar(iron,(s*.111,-.033,1.286),(s*.111,-.059,1.064),.023)
    for i in range(4):
        x = (i-1.5)*1.23
        f.turn(steel,x,-1.733,[(0,.178),(.033,.178),(.072,.091),(.738,.091),(.765,.082)],20)
        for z in (.538,.632):
            f.turn(stripe,x,-1.733,[(z,.093),(z+.037,.093)],18)
        f.stop('post-'+str(i),x,-1.733,0,.193,.193,.765)
    d.save()


def clock():
    d = Detail('north-clock', 'NorthGround.clock、gate-clock-thumb 正面照；archive/retired-model-20261214T125448Z/north.py memorial() 双面钟体、外张碑架的补深示意。保留正面指针和时标，题牌按照片右起读字，字槽与背盘推定。背面数字同用霞鹜文楷。'+TRADITIONAL_CREDIT)
    f = Frame(d,xy(22.71914,-20.74643),-X)
    m = lambda s:'north-clock-'+s
    stone,face,rim,ink = map(m,['granite','face','rim','ink'])
    copper = d.mat('edge','99784d','铜包边',.38,.42)
    vein = d.mat('fleck','796459','红褐矿带')
    title = '開南繫情'
    plaque = f.engrave('plaque','transcript',[(ch,(j-1.5)*.268-.04,2.453,.257)
                       for j,ch in enumerate(title)],.005,script=traditional,rectangular=True)
    f.extrude(['frame','cross-piece','dial','hour-marks','hands-2023','bezel'],stone,.438,inset=plaque)
    for j,(x,w) in enumerate([(-.872,.585),(.746,.51)]):
        f.stop('leg-'+str(j),x,.224,0,w,.45,1.25)
        f.box(stone,x,.22,.002,w+.104,.612,.074)
        for y in (.042,.383):
            for u in (-.13,.13):
                f.turn(copper,x+u,y,[(.076,.026),(.105,.026)],6)
    # The recorded white disc is the projected outline of this single axial orb.
    d.omit('orb')
    f.turn(stone,.123,.206,[(4.54,.139),(4.621,.169)],20)
    f.oval(m('tablet'),.123,.206,4.733,.145,.145,.145,24,12,'crown')
    f.box(rim,0,.466,3.314,1.39,.056,1.119,'case')
    f.box(face,0,.497,3.357,1.146,.01,.901,'case')
    f.frieze(copper,0,.508,3.331,1.231,.983,.038,.026)
    f.frieze(copper,0,-.014,3.331,1.231,.983,.038,.033)
    back = f.sub(0,.508,pi)
    for j in range(12):
        t = j*pi/6
        x,h = .461*sin(t),3.804+.37*cos(t)
        if j%3 == 0:
            back.text(ink,str(j or 12),x,.004,h,.146,.091,script=traditional)
        else:
            back.bar(ink,(x,.001,h),(x-.072*sin(t),.001,h-.072*cos(t)),.015)
    for t,r in [(1.46*pi,.241),(1.61*pi,.361)]:
        back.bar(ink,(0,-.026,3.804),(r*sin(t),-.026,3.804+r*cos(t)),.018)
    back.bar(copper,(0,.013,3.804),(0,-.044,3.804),.041,16)
    back.box(m('tablet'),-.014,.052,1.944,1.506,.042,1.001,'tablet')
    back.frieze(copper,-.014,.021,1.958,1.48,.969,.017,.022)
    back.text(ink,title,-.014,.029,2.443,.257,.275,script=traditional)
    for i in range(7):
        f.box(ink,.018,.445,.784+i*.05,1.46,.025,.018,'grille')
    rng = Random(2003)
    for s in (-1,1):
        for j in range(48):
            z = .139+.084*j+rng.uniform(-.012,.012)
            x = (rng.uniform(.744,.832) if s<0 else rng.uniform(.669,.791))*s
            if .657<z<1.19 or 1.883<z<2.951:
                continue
            f.face(vein,[(x,-.004,z),(x+.055,-.004,z+.033),(x+.017,-.004,z+.046)],'mottle')
    d.save()


def bell():
    d = Detail('north-bell','依 NorthGround.bell 的两正交拱面、钟形轮廓、north-spring3 与 gate-team-court 补四面拱腹、平顶、花格和悬挂青铜钟；沿用旧版线脚做法，不与 north.py 的钟碑混用。')
    f = Frame(d,xy(26.53671,14.84784),X)
    stone,cap,bronze,ink = ['north-bell-'+k for k in ('stone','cap','bronze','ink')]
    aged = d.mat('aged','796448','古铜磨亮棱',.41,.57)
    shade = d.mat('shade','a99b7e','阴线')
    tile = d.mat('roof','c6bda9','防水层')
    # Keep the two cut-out facades, open the middle and continue each arch into the pier.
    a = 1.0935
    for j in range(4):
        r = f.sub(0,0,j*pi/2).sub(0,-a)
        if j>=2:
            source = f.sub(0,-a)
            for name in ('return-arcade','return-arch-lip','return-rail'):
                c = next(c for c in d.asset.components if c.id==name)
                pts = source.local(name)
                d.solid(c.material_id,[r.p(x,0,z) for x,y,z in pts],c.geometry['faces'],group='back')
        # The corner column has no face across the archway.
        r.stop('corner-'+str(j),-.866,.2275,0,.455,.455,2.79)
        r.box(cap,-.866,.228,0,.508,.504,.119)
        r.box(stone,-.866,.228,.119,.485,.489,.065)
        r.box(cap,-.866,.228,1.687,.492,.486,.077)
        for s in (-1,1):
            r.face(stone,[(s*.6385,y,z) for y,z in [(0,0),(.455,0),(.455,1.765),(0,1.765)]][::-s],'jamb')
            r.box(cap,s*.757,-.019,2.516,.021,.041,.252)
            r.box(ink,s*.569,-.009,2.515,.23,.021,.018,'prism')
            r.box(ink,s*.569,-.009,2.776,.23,.021,.014,'prism')
        arc = [(.6385*cos(t),1.764+.696*sin(t)) for t in np.linspace(0,pi,37)]
        for (u,z),(v,h) in zip(arc,arc[1:]):
            r.face(stone,[(u,0,z),(u,.455,z),(v,.455,h),(v,0,h)],'soffit')
            r.face(stone,[(v,.455,h),(u,.455,z),(u,.455,2.799),(v,.455,2.799)],'soffit')
        r.line(cap,[(x,-.009,z) for x,z in arc],.019,8)
        for s in (-1,1):
            r.frieze(ink,s*.489,-.02,2.527,.344,.25,.01,.018)
            for i in range(3):
                r.line(ink,[(s*(.101+i*.078+.05*cos(t)),-.014,2.65+.079*sin(t)) for t in np.linspace(0,tau,11)],.009,5)
        r.line(ink,[(.096*cos(t),-.017,2.659+.098*sin(t)) for t in np.linspace(0,tau,13)],.012)
        r.oval(aged,0,-.015,2.659,.049,.015,.049,10,5,'rosette')
        r.box(bronze,0,.035,3.358,2.121,.066,.053,'parapet')
        for x in np.linspace(-.87,.87,9):
            r.box(bronze,x,.031,3.0645,.031,.057,.298,'parapet')
        r.box(cap,0,-.028,4.944,2.245,.065,.031,'cap')
        r.box(shade,0,-.01,4.711,2.173,.021,.022,'cap')
        r.box(cap,0,.037,5.1075,2.139,.107,.061,'cap')
        r.box(cap,-.8,.29,4.524,.339,.344,.082,'column')
        r.box(stone,-.8,.29,4.606,.387,.394,.0365,'column')
        r.box(cap,-.8,.29,3.065,.327,.326,.084,'column')
    for z,h,w,m in [(2.799,.113,2.184,stone),(2.912,.086,2.184,cap),(2.998,.0665,2.184,stone),(4.6425,.317,2.184,stone),(4.9595,.097,2.184,cap),(5.0565,.051,2.184,stone)]:
        ring = [(x,y) for x,y in [(-w/2,-w/2),(w/2,-w/2),(w/2,w/2),(-w/2,w/2)]]
        f.rings(m,[[(x,y,t) for x,y in ring] for t in (z,z+h)],'deck',False)
        if z==2.799 or z==5.0565:
            f.face(m,[(x,y,z if z==2.799 else z+h) for x,y in ring][::-1 if z==2.799 else 1],'deck')
    f.box(tile,0,0,5.1075,2,2,.02,'roof')
    for j in range(-4,5):
        f.box(shade,.206*j,0,5.1275,.012,1.989,.008,'roof')
    d.omit('hanging-bell')
    f.box(bronze,0,0,4.521,.189,1.739,.122,'hanger')
    f.turn(bronze,0,0,[(4.171,.058),(4.23,.073),(4.5,.073),(4.521,.097)],16)
    profile = [(3.489,.311),(3.516,.311),(3.546,.274),(3.603,.234),(3.678,.205),(4.011,.189),(4.07,.183),(4.153,.128),(4.199,.076)]
    f.turn(bronze,0,0,profile,32,'bell')
    for z,r in [(3.517,.309),(3.564,.273),(3.694,.214),(3.969,.203),(4.034,.197),(4.202,.091)]:
        f.turn(aged,0,0,[(z,r),(z+.014,r)],32,'bands')
    for j in range(15):
        u = f.sub(0,0,j*tau/15)
        u.oval(aged,0,-.201,3.881,.017,.016,.017,8,4,'stud')
        u.box(aged,0,-.204,3.708,.009,.014,.09,'stud')
    f.oval(bronze,0,0,3.445,.059,.059,.091)
    f.bar(bronze,(0,0,3.456),(0,0,3.547),.024)
    d.save()


def plaza():
    d = Detail('north-plaza','沿用 NorthGround.plaza 原分带，north-yun3 旗尖在(415,192)及 north-flag10 反向视角，结合 Beiyuan-011/work/plaza.py 升旗区估算三阶旗座、旗杆和旗幅。')
    f = Frame(d,C,X)
    grout = d.mat('joint','a8a69f','石板灰缝')
    pale = d.mat('cap','d9d3c9','浅花岗岩踏步')
    grey = d.mat('riser','8a827a','立面磨石')
    steel = d.mat('steel','bcc3c2','不锈钢',.29,.54)
    red = d.mat('silk','d11624','红旗绸面',.55)
    star = d.mat('yellow','ffda3b','黄星旗绸')
    gold = d.mat('brass','edc679','旗杆顶部铜球',.32,.59)
    for u in np.arange(6.6,47.4,1.2):
        f.box(grout,u,.3,.002,.011,27.48,.003,'grout')
    for v in np.arange(-13.2,14.1,.6):
        f.box(grout,26.55,v,.002,41.67,.009,.002,'grout')
    p = f.sub(53.38,0,pi/2)
    p.stop('flag-foot',0,0,0,4.11,3.68,.5)
    for i in range(3):
        w,b = 4.11-.58*i,3.68-.56*i
        p.box(grey,0,0,i*.164,w,b,.118,'tread')
        p.box(pale,0,0,i*.164+.118,w+.035,b+.035,.046,'tread')
        for x in np.linspace(-w/2,w/2,7)[1:-1]:
            for s in (-1,1):
                p.box(grout,x,s*(b/2+.002),i*.164+.004,.009,.006,.11,'tread')
    p.turn(grey,0,0,[(.492,.525),(.643,.525),(.73,.382)],32)
    p.turn(steel,0,0,[(.73,.382),(.802,.382),(.857,.217),(1.446,.186),(1.508,.102),(12.788,.071)],24)
    for z,r in [(.91,.218),(1.38,.201),(4.82,.108),(8.77,.092),(12.693,.105)]:
        p.turn(steel,0,0,[(z,r),(z+.083,r)],20)
    p.oval(gold,0,0,12.934,.146,.146,.151,24,10,'finial')
    p.bar(pale,(-.135,0,1.23),(-.11,0,12.762),.011)
    p.bar(steel,(.112,0,10.414),(.112,0,12.773),.028)
    for h in (10.445,12.672):
        p.bar(steel,(0,0,h),(.16,0,h),.024)
    # The red and yellow sections share mesh boundaries even where the fabric folds.
    def cloth(x,y):
        u,v = x/30,y/20
        return (.109+.113*x,u*(.313*sin(10*u+v*1.19)+.474*u),12.69-.113*y-u*.343+u*.117*sin(9*u+v))
    stars = []
    for x,y,r in [(5,5,3),(10,2,1),(12,4,1),(12,7,1),(10,9,1)]:
        phi = -pi/2 if r==3 else atan2(5-y,5-x)
        stars.append(sh.Polygon([(x+r*k*cos(phi+i*pi/5),y+r*k*sin(phi+i*pi/5)) for i,k in enumerate([1,.381966]*5)]))
    motif = sh.union_all(stars)
    for i in range(48):
        for j in range(24):
            cell = sh.box(i*.625,j*20/24,(i+1)*.625,(j+1)*20/24)
            cuts = [(red,cell)] if not motif.intersects(cell) else [(red,cell-motif),(star,cell&motif)]
            for mat,patch in cuts:
                for tri in triangles(patch):
                    p.face(mat,[cloth(x,y) for x,y in reversed(tri)],'fabric')
    d.save()


def memorial():
    d = Detail('north-memorial','north-martyr-wide、north-martyr2/3/4/7，按含英楼背轴南侧推定位置、碑高及五折板角度，参考 Beiyuan-011/work/memorial.py 环座构造。竖刻按正照释读；肖像与小传用浅深块刻示意，不据历次口径推定姓名和人数。竖刻：'+TRADITIONAL_CREDIT+'侧墙：'+BRUSH_CREDIT)
    f = Frame(d,[-76,-50],np.array([44.918,-4.157]))
    white = d.mat('white','e9e6dc','汉白玉')
    pale = d.mat('lip','f6f2e9','白石阳角')
    ash = d.mat('ash','b4aaa0','石脚')
    vein = d.mat('vein','a9a6a0','玉石脉纹')
    rose = d.mat('rose','b37f70','粉褐石材')
    shadow = d.mat('red','896359','折面石侧')
    copper = d.mat('gilt','b47c35','金色题刻',.41,.39)
    script = d.mat('ink','403b34','刻文')
    ground = d.mat('court','b96338','橙棕场地')
    joint = d.mat('joint','965332','地面分带')
    f.turn(ground,0,0,[(.001,4.52),(.015,4.52)],80,'paving')
    f.turn(joint,0,0,[(.015,1.236),(.023,1.236)],64,'paving')
    f.turn(ash,0,0,[(.023,1.19),(.075,1.19),(.091,1.174)],64,'foot')
    f.turn(white,0,0,[(.091,1.174),(.151,1.036),(.231,.867),(.322,.693),(.429,.56)],64,'foot')
    f.turn(ash,0,0,[(.429,.562),(.449,.562),(.462,.528),(.483,.528)],56,'foot')
    f.turn(pale,0,0,[(.483,.528),(.507,.562),(.563,.562)],56,'foot')
    f.stop('base',0,0,0,1.731,1.731,.43)
    f.stop('column',0,0,.43,.71,.71,3.34)
    for z,w,h,m in [(.563,.743,.079,ash),(.642,.686,.035,pale),(.677,.632,.045,ash),(.722,.596,.042,pale),(.764,.555,.439,white),(1.203,.622,.035,ash),(1.238,.695,.043,pale),(1.281,.61,.026,ash)]:
        f.box(m,0,0,z,w,w,h)
    f.turn(white,0,0,[(1.307,.3818),(3.693,.3394)],4,'shaft',pi/4)
    f.turn(pale,0,0,[(3.693,.344),(3.716,.344),(3.852,.005)],4,'shaft',pi/4)
    # Tapered tablet: each line of text follows the batter of the stone.
    def taper(x,z):
        return x,-.2715+.01256*(z-1.307),z

    for x,text,z,pitch,size in [(.078,'四烈士紀念碑',3.43,.284,.201),(-.113,'周恩來',2.509,.161,.119)]:
        for j,ch in enumerate(text):
            f.lettering(copper, ([taper(x+size*u,z-pitch*j+size*h) for u,h in tri]
                        for tri in traditional(ch)), 'title')
    for j in range(4):
        r = f.sub(0,0,j*pi/2)
        for k in range(3):
            u = -.25+.052*k
            points = [(u+.072*i,1.307+.078*i+.142*k+.021*sin(4*i+k)) for i in range(6)]
            for p,q in zip(points,points[1:]):
                r.face(vein,[(x,-.2727+.01256*(z-1.307),z+dz) for (x,z),dz in [(p,0),(q,0),(q,.005),(p,.005)]],'vein')
    rng = Random(1937)
    for j in range(-2,3):
        a = -j*.488
        r = f.sub(-4.313*sin(a),4.313*cos(a)-.79,a)
        w = 2.105
        r.box(shadow,0,.172,.009,w,.344,2.295)
        r.box(rose,0,-.021,.024,w-.027,.043,2.278)
        r.box(rose,0,.172,2.304,w,.351,.014)
        r.box(shadow,0,-.041,.019,w-.03,.048,.061)
        r.stop('panel-'+str(j+2),0,.149,0,w,.389,2.312)
        # Inclined shelf at the foot of each dedicated panel.
        r.rings(rose,[[(-.744,-.671,.022),(.744,-.671,.022),(.744,-.038,.022),(-.744,-.038,.022)],
                      [(-.744,-.671,.123),(.744,-.671,.123),(.744,-.038,.393),(-.744,-.038,.393)]],'shelf')
        if j==-2:
            r.text(copper,'南开校友英烈',0,-.044,2.081,.19,.252)
        for row in range(3):
            for col in range(4):
                x,z = (col-1.5)*.425,1.925-.443*row-(.166 if j==-2 else 0)
                r.box(ash,x-.12,-.045,z-.104,.093,.007,.121,'cameo')
                r.oval(script,x-.12,-.05,z-.028,.029,.004,.036,7,4,'cameo')
                r.oval(script,x-.12,-.05,z-.087,.041,.004,.016,7,4,'cameo')
                for i in range(7):
                    left = -.055 if i<3 else -.163
                    length = .16-left-rng.uniform(0,.029 if i<6 else .121)
                    for t in (0,.51):
                        l = length*(.479 if t==0 else .49)
                        r.face(script,[(x+left+length*t+u,-.0449,z-.039*i+v) for u,v in [(0,0),(l,0),(l,.015),(0,.015)]],'lines')
        for z in (.586,1.143,1.685):
            r.box(rose,0,.346,z,w-.07,.008,.015,'back')
        if abs(j)==2:
            side = -1 if j<0 else 1
            # End buttresses, sloping from a wide shoe to a narrow cap.
            r.rings(rose,[[(side*1.04+u,y,z) for u,y in [(-.116,-.062),(.116,-.062),(.116,b),(-.116,b)]]
                           for z,b in [(.01,1.192),(2.316,.365)]],'buttress')
    d.save()


def relief():
    d = Detail('north-relief','NorthGround.wall 与 north-exam4 群像、三块斜面铭牌和右侧“发扬南开精神”；以 Beiyuan-011/work/memorial.py 铸铜塑形法重排约15×4米群像，七十个形体为分层示意，不作人物身份认定。'+BRUSH_CREDIT)
    f = Frame(d,xy(33.87601,-20.74643),-X)
    base = 'north-relief-sill'
    brass = 'north-relief-brass'
    wall = 'north-relief-bronze'
    dark = d.mat('dark','543d34','暗铜',.57,.42)
    patina = d.mat('oxidised','936d50','棕铜包浆',.56,.33)
    bronze = d.mat('raised','aa825f','浮雕凸面',.48,.39)
    edge = d.mat('wear','c29c73','铜面高点',.41,.5)
    line = d.mat('incised','41342e','刻线')
    f.stop('wall',0,.312,0,15,.641,4.884)
    f.stop('sill',0,-.383,0,15.72,.764,.64)
    f.box(wall,0,.323,.889,15,.639,4.0,'wall')
    f.box(base,0,.324,0,15,.65,.889)
    # The existing elevation is cut around the three plaques. Project those exact cuts
    # onto the inclined fascia rather than displaying a second flat copy.
    parts = ('base-projection','board-1','board-2','board-3')
    board = f.local('board-3')
    cx,_,cz = (board.min(axis=0)+board.max(axis=0))/2
    for name in parts:
        c = next(c for c in d.asset.components if c.id==name)
        d.solid(c.material_id,[f.p(x,(z-.889)*.949,z) for x,y,z in f.local(name)],c.geometry['faces'],group='slope')
    d.omit(*parts)
    for s in (-1,1):
        f.face(base,[(s*x,y,z) for x,y,z in [(7.5,.002,.889),(7.868,-.844,0),(7.868,.651,0),(7.5,.651,.889)]][::s],'slope')
        f.box(brass,7.403*s,-.037,.901,.108,.092,3.956,'frame')
        f.box(brass,7.304*s,-.064,.977,.031,.055,3.733,'frame')
    for z in (.916,4.711,4.841):
        f.box(brass,0,-.046,z,14.812,.102,.037,'frame')
    f.box(brass,0,.318,4.889,15.074,.762,.093,'coping')
    for j in range(13):
        f.box(brass,(j-6)*1.201,.655,.911,.024,.034,3.923,'back')
        for z in (.872,2.733,4.832):
            f.bar(dark,((j-6)*1.201,.625,z),((j-6)*1.201,.688,z),.026,8)
    for j in range(1,6):
        f.box(patina,0,.645,.889+j*.672,14.988,.019,.019,'back')
    for j in range(1,20):
        t = (j/20-.5)*2
        if abs(t)<.201 or abs(t)>.596:
            continue
        f.bar(patina,(t*7.85,-.849,.009),(t*7.5,-.006,.887),.008)
    motto = '发扬南开精神'
    for j,ch in enumerate(motto):
        x = cx + (j-(len(motto)-1)/2)*.336
        f.lettering(line, ([(x+u*.272,(cz+.235*v-.889)*.949-.002,cz+.235*v)
                    for u,v in tri] for tri in brush(ch)), 'board')
    rng = Random(2024)
    for j in range(6):
        for i in range(18):
            x = -1.322+i*.16
            z = .278+j*.073
            length = rng.uniform(.085,.147)
            f.face(patina,[(x+u,.949*(z+v-.889)-.006,z+v) for u,v in [(0,0),(length,0),(length,.028),(0,.028)]],'legend')
    for j in range(2):
        z = .424+j*.111
        for i in range(6-j):
            x = -7.23+i*.132+.065*j
            f.face(line,[(x+u,.949*(z+v-.889)-.005,z+v) for u,v in [(0,0),(.087,0),(.087,.049),(0,.049)]],'legend')
    # Low relief, not standing figurines. Each shoulder is anchored in the casting,
    # and the depth increases row by row toward the foreground.
    for row,(count,span,top) in enumerate([(20,12.48,4.202),(24,13.28,3.736),(26,13.69,3.24)]):
        for j in range(count):
            x = (j/(count-1)-.5)*span+rng.uniform(-.009,.009)
            h = top+rng.uniform(-.093,.093)-.203*(x/7)**2
            depth = [.074,.163,.275][row] + (-.014 if j%2 else .014)
            head = rng.uniform(.102,.127)
            q = f.sub(x,0)
            coat = rng.choice([patina,bronze,dark])
            y = -depth
            # One-piece jacket, collar, seam and slightly turned, individually scaled heads.
            waist = h-(1.095 if row==2 else .815)
            inset = (.51,.72,.787)[row]
            # The lower rows stand proud of the preceding row rather than extruding
            # every jacket through the full depth of the casting.
            q.loft(coat,[(waist,0,y*inset,.196,(1.08-inset)*depth),(h-.684,0,y*inset,.18,(1.099-inset)*depth),
                         (h-.328,0,y*inset,.222,(1.063-inset)*depth),(h-.205,0,y*inset,.113,(.962-inset)*depth)],10,'jackets')
            lean = rng.uniform(-.036,.036)
            q.loft(bronze,[(h-.235,lean,y*.746,.064,.293*depth),(h-.118,lean,y*.721,head,.439*depth),
                           (h-.008,lean,y*.734,head*.89,.406*depth),(h+.041,lean,y*.67,.067,.325*depth)],11,'portraits')
            if j%5:
                q.oval(dark,lean-.008,-.813*depth,h+.016,head*.989,.413*depth,.066,10,5,'hair')
            q.oval(edge,lean*1.54,y*1.149,h-.143,.024,.019,.039,6,4,'nose')
            for s in (-1,1):
                q.bar(dark,(lean+.022*s,y*1.126,h-.093),(lean+.069*s,y*1.072,h-.102),.012,5,'brow')
                q.bar(edge,(.112*s,y*.939,h-.289),(.015*s,y*1.034,h-.591),.016,6,'lapel')
                bend = -1 if (j+s+row)%3 else 1
                wrist = (.09*s if bend==1 else .199*s,y*1.19,max(h-(.807 if bend==1 else 1.02),waist+.052))
                elbow = (.208*s,y*.897,h-.617)
                q.bar(coat,(.176*s,y*.79,h-.345),elbow,.043,7,'arms')
                q.bar(coat,elbow,wrist,.04,7,'arms')
                q.oval(edge,*wrist,.039,.03,.051,7,4,'hands')
                if row==2:
                    foot = rng.uniform(1.114,1.295)
                    dx = s*rng.uniform(.093,.17)
                    q.loft(coat,[(foot+.014,dx,y*.45,.058,.412*depth),(foot+.373,.11*s,y*.47,.078,.484*depth),
                                 (waist+.047,.098*s,y*.45,.098,.47*depth)],7,'trousers')
                    q.oval(dark,dx,y*.669,foot,.084,.176,.068,8,5,'shoes')
            q.face(dark,[(-.012,y*1.122,waist+.028),(.003,y*1.122,waist+.028),(.017,y*1.122,h-.606),(.002,y*1.122,h-.606)],'seam')
    d.save()


def statue():
    locator = ('沿 NorthGround.plinth 正面与2.96米身高；north-cnr6 [340,80:465,392]、alumni-24-02 '
               '[835,330:970,684] 及 tour25-46 仰视照取偏头、领襟、背手及足位。north-visit5、north-exam1、alumni-24-02 '
               '取弧墙分组、台阶和盆景，参考 Beiyuan-011/work/memorial.py 环台。1986-05-04 人民日报'
               '第1版“周恩来全身铜像在津落成”核题词及信件，1977-01-14 第3版“天津市第十五中学学生会”'
               '起校信转录；按可辨照片分行。肖像细部、侧背、衣褶、墙深、分行标点及金字厚度推定。'
               '日期用霞鹜文楷 Medium（SIL OFL 1.1）。'+BRUSH_CREDIT)
    d = Detail('north-statue',locator)
    d.basis(['prior-campus','archive','north-cnr6','north-exam1','north-visit5','north-zhou-figure',
             'alumni-24-02','tour25-46','north-zhou-wall','north-zhou-letter'],locator,d.observation[2])
    pts = np.array(next(c for c in d.asset.components if c.id=='pedestal-front').geometry['vertices'])
    foot = pts[pts[:,2]<.196,:2]
    right = foot[np.argmax(foot[:,0])]-foot[np.argmin(foot[:,0])]
    f = Frame(d,foot.mean(0),right)
    coat = d.mat('coat','70625d','铸铜大衣',.52,.46)
    fold = d.mat('shadow','3f3836','铜面阴刻',.58,.42)
    trim = d.mat('trim','81726a','衣领磨光',.43,.53)
    face = d.mat('face','827269','暖铜',.46,.51)
    skin = d.mat('skin','8d7c72','铜面棱线',.42,.54)
    shoe = d.mat('shoe','534a46','暗铜（鞋、内领与眉眼）',.48,.48)
    hair = d.mat('hair','635852','发际铜锈',.49,.51)
    marble = d.mat('screen','e6e2d8','弧墙大理石')
    edge = d.mat('cap','f4eee2','白石压顶')
    seam = d.mat('seam','b9b2a4','分格灰缝')
    gild = d.mat('script','a1814e','镏金铭刻',.4,.48)
    patina = d.mat('reveal','644827','铭刻侧壁',.53,.36)
    slate = d.mat('slate','635952','石台阴角')
    pot = d.mat('pot','954f36','陶盆')
    leaf = [d.mat('leaf','384d2e','深色小叶'),d.mat('leaf-tip','576a38','向光叶')]
    basalt = 'north-statue-basalt'
    # The middle character is smaller in the head-on north-cnr6 photograph.
    plinth = f.engrave('pedestal-front','name-transcript',[
        ('周',-.204,1.418,.220),('恩',0,1.410,.176),('来',.196,1.418,.217),
    ],.004)
    f.extrude(['cap'],basalt,1.262,inset=plinth)
    for z,w,m in [(.199,1.518,slate),(.268,1.461,basalt),(2.037,1.437,basalt),(2.176,1.255,'north-statue-ledge')]:
        f.box(m,0,.627,z,w,1.36 if w>1.3 else 1.29,.069 if z<.21 else .038)
    plate = f.box(basalt,0,.63,2.3455,1.138,1.273,.021,'sole-plate')
    for j,ch in enumerate('1898.3—1976.1'):
        # The shared outlines use the ink centre, not a Latin baseline.
        z = 1.196 if ch=='.' else 1.218
        f.text('north-statue-name',ch,(j-6)*.046,-.002,z,.055 if ch=='—' else .071,0,script=traditional)
    for s in (-1,1):
        f.box(slate,s*.465,-.004,.308,.008,.011,1.726,'edges')
        f.box(slate,s*.698,.652,1.959,.01,1.193,.01,'edges')
    for i in range(36):
        a = i*tau/36
        f.sub(0,0,a).box(seam,0,-3.654,.002,.009,1.887,.002,'stone-joints')
    # Preserve the surveyed upper platform and add the two lower stone treads.
    platform = 'north-statue-platform'
    for inside,outside,z in ((2.695,2.961,.114),(2.961,3.178,.041)):
        f.rings(platform,[[(rad*cos(i*tau/96),rad*sin(i*tau/96),h) for i in range(96)]
                 for h,rad in ((.001,outside-.018),(z-.017,outside-.018),(z-.012,outside),
                               (z,outside),(z,inside-.002),(.001,inside-.002))],'treads',False)
        for i in range(24):
            f.sub(0,0,i*tau/24).face(seam,[(x,y,z+.0016) for x,y in
                 ((-.004,inside),(.004,inside),(.004,outside),(-.004,outside))],'joints')
    # Each panel is a chord. Its two ends share the adjacent bisectors, avoiding
    # overlapping caps or gaps on the outer face. Lettering follows the same chords.
    radius = 9.08
    pitch = .063
    def arc(u,depth=0):
        a = u*pitch
        return (radius+depth)*sin(a), 4.63-radius+(radius+depth)*cos(a)
    def height(u):
        return 2.69-.082*u+.0019*u*u
    panels = {}
    for i in range(-12,12):
        x,y = arc(i)
        u,v = arc(i+1)
        r = f.sub((x+u)/2,(y+v)/2,atan2(v-y,u-x))
        panels[i] = r
        def slab(m,z1,z2,front,back,group):
            order = ((i,front),(i+1,front),(i+1,back),(i,back))
            f.rings(m, [[(*arc(k,t),z(k)) for k,t in order] for z in (z1,z2)],group)
        slab(marble,lambda k:.068,height,0,.35,'screen')
        slab(edge,height,lambda k:height(k)+.038,-.012,.363,'cap')
        slab(seam,lambda k:.003,lambda k:.068,-.009,.364,'skirt')
        width = hypot(u-x,v-y)
        r.stop('arc-'+str(i+12),0,.174,0,width,.35,height(i+.5))
        for side,direction in ((-.0018,1),(.3518,-1)):
            left = -width/2 if direction==1 else -width*.519
            r.face(seam,[(x,side,z) for x,z in ((left,.069),(left+.008,.069),
                   (left+.008,height(i)),(left,height(i)))][::direction],'panel')
            for z in np.arange(.594,height(i+1)-.01,.535):
                r.face(seam,[(x,side,h) for x,h in ((left+.008,z),(-left,z),
                       (-left,z+.007),(left+.008,z+.007))][::direction],'panel')

    def raised(frame,ch,x,z,size,depth):
        # The directed edges left after cancelling the triangulation diagonals
        # are the outside strokes and counters. Return every one to the stone.
        glyph = brush(ch)
        edges = set()
        for tri in glyph:
            for p,q in zip(tri,tri[1:]+tri[:1]):
                if (q,p) in edges:
                    edges.remove((q,p))
                else:
                    edges.add((p,q))
        def point(p,y):
            return (x+p[0]*size,y,z+p[1]*size)
        frame.lettering(gild,([point(p,-depth) for p in tri] for tri in glyph),'letter')
        frame.lettering(patina,([point(p,-depth),point(p,0),point(q,0),point(q,-depth)]
                              for p,q in sorted(edges)),'letter-edge')

    def manuscript(start,top,rows,step):
        for row,s in enumerate(rows):
            count = sum(.42 if ch in '，。！：、' else 1 for ch in s)
            u = start + (max(0, 8-count)*.406 if s.startswith(('我','周','于')) else 0)
            for ch in s:
                stop = ch in '，。！：、'
                w = .42 if stop else 1
                center = u+.406*w/2
                panel = int(np.floor(center))
                offset = (center-panel-.5)*width
                z = top-step*row-(.063 if stop else 0)
                raised(panels[panel],ch,offset,z,.208 if not stop else .153,.009)
                u += .406*w

    manuscript(-11.65,3.012,('天津市第十五中学学生会','青年团委员会，并转全体','同学们：',
               '我很高兴地读到','了你们的来信，在你们举','行红五月大联欢的时'),.367)
    manuscript(-6.73,2.599,('候，我衷心地祝贺你','们快乐，并且希望你','们好好学习，加强劳动',
               '观点，热爱祖国，提','高政治思想觉悟，树立'),.353)
    manuscript(-2.02,2.136,('艰苦朴素作风，','为准备做一个有文','化有技术的工人和农','民，做一个体力劳动和'),.354)
    manuscript(2.68,1.785,('脑力劳动相结合的','知识分子而努力。','祝你们三好！'),.35)
    manuscript(7.47,1.012,('周恩来','一九五七、五、四','于北京'),.29)
    for s in (-1,1):
        width_end = 1.66 if s<0 else .415
        x,y = arc(12*s)
        r = f.sub(x,y,-.27*s).sub(width_end*.5*s,-.097)
        h = height(12*s)+.041
        r.box(marble,0,.286,0,width_end,.572,h)
        r.box(edge,0,.286,h,width_end+.014,.586,.035)
        r.stop('end-'+str(1+s),0,.286,0,width_end,.572,h+.035)
        for z in np.arange(.594,h,.535):
            r.face(seam,[(-width_end/2,-.0018,z),(width_end/2,-.0018,z),
                         (width_end/2,-.0018,z+.007),(-width_end/2,-.0018,z+.007)],'panel')
        if s<0:
            for k,ch in enumerate('青年楷模'):
                raised(r,ch,.163,3.047-k*.663,.575,.026)
            for k,ch in enumerate('胡耀邦'):
                raised(r,ch,-.386,1.979-k*.439,.38,.024)
    # A separate low cycad sits at the front of the upper disk. Leave the
    # personal name readable from ground level, above the low tier of fronds.
    pot_y = -2.302
    f.turn(slate,0,pot_y,[(.1955,.198),(.23,.206),(.49,.321),(.507,.343),(.55,.343)],28,'cycad-pot')
    f.turn(fold,0,pot_y,[(.54,.166),(.686,.11),(.778,.124)],14,'cycad-trunk')
    for j in range(23):
        a = 2.39996*j
        r = .818-.018*j
        dx,dy = cos(a),sin(a)
        def frond(t,side=0):
            return (r*t*dx-side*dy,pot_y+r*t*dy+side*dx,.675+.019*j*t+.378*sin(t*2.95))
        f.rings(leaf[0],[[(x+.006*dy*cos(v),y-.006*dx*cos(v),z-.009*sin(v))
                 for v in np.arange(6)*tau/6] for x,y,z in
                 (frond(t) for t in np.linspace(.078,1,11))],'fronds')
        for i in range(16):
            t = .16+i*.052
            for sign in (-1,1):
                side = sign*(.064+.086*sin(pi*t))
                tip = frond(t+.09,side)
                f.face(leaf[(j+i)%2],[frond(t,.002*sign),frond(t+.047,.002*sign),
                       (tip[0],tip[1],tip[2]-.057)][::sign],'leaflets')
    for j in range(14):
        a = pi*(-.172+j*.103)
        x,y = 2.236*cos(a),2.236*sin(a)
        f.turn(pot,x,y,[(.1955,.158),(.239,.164),(.512,.263),(.536,.274),(.586,.274)],12,'planters')
        for i in range(9):
            rad = .29 if i<7 else .104
            angle = i*tau/7 if i<7 else (i-7)*pi
            u,v = x+rad*cos(angle),y+rad*sin(angle)
            h = (1.081+.022*i if i<7 else 1.284+.032*(i-7))+.052*sin(j*2.302)
            stem = np.array([x+.49*(u-x),y+.49*(v-y),.529])
            end = np.array([u,v,h-.035])
            f.bar(fold,stem,end,.014,5,'stem')
            for k in range(26):
                a = angle+k*2.39996
                slope = k/26
                w = .027+.016*sin(a*2)**2
                length = .105+.093*cos(a*3)**2
                dx,dy = cos(a),sin(a)
                px,py,pz = stem+(.26+.74*slope)*(end-stem)
                def blade(t,b,z):
                    reach = length*(1-.73*slope)*t
                    return f.p(px+reach*dx-b*dy,py+reach*dy+b*dx,pz+length*t*(.2+.79*slope)+z)
                verts = [blade(0,0,0),blade(.48,w,.023),blade(1,0,-.024),blade(.48,-w,.023),blade(.49,0,.041)]
                d.solid(leaf[(k+i)%2],verts,[(n,4,(n+1)%4) for n in range(4)],'shrubs')
    # Work in millimetres from the sole, facing -Y. The leaning axis and the
    # turn of the head are independent of the longitudinal axis of the plinth.
    from math import exp, sqrt
    zero = 2.3665
    b = f.sub(0,.599)
    def pos(x,y,h):
        return x/1000,y/1000,zero+h/1000

    def curve(controls,subdiv):
        """Interpolating cubic; each intermediate ring inherits its radii."""
        p = np.asarray(controls,dtype=float)
        tangent = np.gradient(p,axis=0)
        out = []
        for i in range(len(p)-1):
            for t in np.arange(subdiv)/subdiv:
                out.append(p[i]+t*((1-t)**2*tangent[i]+t*((3-2*t)*(p[i+1]-p[i])+(t-1)*tangent[i+1])))
        return [*out,p[-1]]

    def cast(m,rings,group):
        d._batch(m,group)[1]['smooth'] = True
        return b.rings(m,[[pos(*p) for p in ring] for ring in rings],group)

    def sweep(m,points,axis,group,n=12,subdiv=3,folds=None):
        # A continuous section through each bend; rolls are measured along axis.
        rows = np.asarray(curve(points,subdiv))
        loops = []
        for row,w in zip(rows,np.gradient(rows[:,:3],axis=0)):
            w /= np.linalg.norm(w)
            u = axis-w*np.dot(axis,w)
            u /= np.linalg.norm(u)
            v = np.cross(w,u)
            ring = []
            for a in np.arange(n)*tau/n:
                offset = folds(row[2],a) if folds else 0
                ring.append(row[:3]+u*((row[3]+offset)*cos(a))+v*((row[4]+offset)*sin(a)))
            loops.append(ring)
        return cast(m,loops,group)

    def hollow(x,width):
        return exp(-(x/width)**2)

    for s in (-1,1):
        # Splayed shoes: an inset heel, thick sole, raised toe and sloping vamp.
        dx,dy = 234*s+7,44*s
        yaw = .24*s-.072
        def foot(x,y,h):
            return dx+x*cos(yaw)-y*sin(yaw),dy+y*cos(yaw)+x*sin(yaw),h
        last = [(0,-316),(58,-301),(102,-267),(114,-202),(107,-139),(93,-60),
                (97,35),(86,106),(56,139),(0,148),(-60,138),(-86,100),(-94,31),
                (-91,-55),(-108,-143),(-117,-211),(-105,-264),(-62,-299)]
        sole = cast(fold,[[foot(x*k,y*k,h) for x,y in last] for h,k in
                     ((0,.936),(8,.992),(33,1),(41,.967))],'outsole')
        d.contact(sole,plate,[b.p(*pos(*foot(0,y,0))) for y in (-221,60)])
        cast(shoe,[[foot(x*k,y*k-off,h+lift*max(0,1-abs(y+5)/315)) for x,y in last]
                    for h,k,off,lift in ((35,.962,0,0),(57,.979,0,4),(84,.91,6,24),
                                         (98,.79,-10,46),(128,.72,-44,51),(178,.68,-49,18))],'shoes')
        for y,h in ((-188,124),(-159,136)):
            sweep(trim,[(*foot(x,y+abs(x)*.2,h-.004*x*x),4,5) for x in (-76,-45,0,45,76)],
                  (0,0,1),'vamp',8,2)
        # The break over each instep is diagonal. The pressed crease dies out
        # in the folds, not in a rod running through the top of the shoe.
        legs = []
        for z,w,t in curve([(116,122,130),(148,134,148),(178,133,141),(206,121,131),(236,126,137),
                             (280,119,125),(405,126,131),(680,143,143),(902,144,148)],3):
            row = []
            for a in np.arange(38)*tau/38:
                ridge = (10*hollow(sin(a)-yaw, .13)*cos(a)**2 + 6*sin(5*a+s+.003*z)
                         + 13*sin(.073*z+2.8*sin(a)*s)*hollow(z-196,78))
                row.append((dx-s*(z-110)*.044+(w+ridge)*sin(a),
                            dy-17-(t+ridge)*cos(a),z+16*sin(a)*s*hollow(z-164,68)))
            legs.append(row)
        cast(coat,legs,'trousers')

    # Asymmetric shoulders, long broadcloth skirts and a slanting wrap front.
    # The front plane flattens under the lapels; pinched flutes flare at the hem.
    coat_rows = curve([(706,4,10,424,269),(719,3,10,430,273),(744,3,10,428,271),
                       (948,1,8,415,262),(1294,-5,18,389,251),(1583,-6,18,354,224),
                       (1783,-12,13,353,232),(1986,-20,3,369,246),(2171,-32,-1,405,253),
                       (2290,-38,-5,430,238),(2357,-44,-4,415,216),(2402,-51,-4,323,195),
                       (2458,-55,-6,184,159),(2479,-55,-5,137,132)],3)
    def drape(z,c,y,w,t,a):
        x = c+w*sin(a)
        # Fold fan runs from behind the hips into irregular flutes at ankle height.
        pleats = max(0,(1530-z)/824)
        dimple = (sin(7*a+.0018*z)*5 + sin(11*a-.002*z)*3
                  + pleats*(16*sin(8*a+.001*z)+6*cos(15*a-.004*z))
                  + 8*sin(.028*z-7*a)*hollow(z-1650,220)*sin(a)**2)
        dz = (18*sin(3*a+.7)+6*sin(9*a))*pleats + .075*(x-c)*hollow(z-2350,212)
        return x+dimple*sin(a), y-(t+dimple)*cos(a)*(1+.19*sin(a)**2),z+dz
    cast(coat,[[drape(*row,a) for a in np.arange(72)*tau/72] for row in coat_rows],'overcoat')
    heights,*sections = np.asarray(coat_rows).T
    def chest(x,z):
        c,y,w,t = (np.interp(z,heights,col) for col in sections)
        return drape(z,c,y,w,t,np.arcsin((x-c)/w))[1]

    def facing(m,controls,group,wrap=False):
        # Stitched-in underside and an eased roll, not a flat triangle stuck
        # in front of the coat. Sections run left to right in ascending Z.
        loops = []
        for h,l,r,roll in controls:
            row = []
            for t in (0,.06,.29,.54,.83,.97,1):
                x = l+(r-l)*t
                lift = roll*(.68+.32*sin(pi*t))
                if wrap:
                    lift = (1-t)*lift+5 if t<.95 else -7
                row.append((x,chest(x,h)-lift,h))
            loops.append(row+[(r,chest(r,h)+11,h),(l,chest(l,h)+11,h)])
        cast(m,loops,group)

    facing(coat,[(730,-63,145,49),(777,-70,145,48),(980,-109,131,38),(1270,-143,85,26),
                 (1520,-148,72,23),(1740,-150,64,22),(1962,-148,78,25),(2078,-146,66,26)],'fly',wrap=True)
    facing(trim,[(2040,-144,-128,27),(2086,-143,-66,30),(2202,-72,65,40),
                 (2331,12,177,34),(2355,28,126,32),(2376,46,194,33),(2405,67,154,30),
                 (2457,72,95,24)],'lapel')
    facing(trim,[(2118,-97,-82,23),(2195,-206,-57,27),(2285,-313,-105,29),
                 (2316,-246,-134,32),(2325,-296,-145,32),(2372,-252,-167,29),
                 (2425,-201,-173,20)],'lapel')
    facing(shoe,[(2214,-54,-44,14),(2300,-108,27,16),(2376,-156,60,19),
                 (2438,-166,66,19),(2464,-141,50,17)],'tunic')
    cast(coat,[[(-61+w*sin(a),-16-t*cos(a),h-28*cos(a)) for a in np.arange(44)*tau/44]
         for h,w,t in ((2410,168,157),(2484,153,150),(2512,145,149),(2515,124,115))],'collar-stand')
    for s in (-1,1):
        facing(trim,[(2337,-56+min(58*s,64*s),-56+max(58*s,64*s),29),
                     (2375,-56+min(16*s,113*s),-56+max(16*s,113*s),33),
                     (2428,-56+min(2*s,123*s),-56+max(2*s,123*s),38),
                     (2452,-56+min(12*s,100*s),-56+max(12*s,100*s),30)],'collar')
        # Bent elbows and tilted cuffs. The wrists are at different levels
        # so the fingers of one hand can actually close around the other.
        sleeve = [(-54+s*221,5,2281+22*s,84,101),(-42+s*342,17,2267+26*s,133,135),
                  (-39+s*410,58,2120+17*s,126,159),(-27+s*434,121,1940+14*s,129,156),
                  (-18+s*418,185,1771+17*s,125,128),(-15+s*355,260,1662+25*s,117,117),
                  (-10+s*256,320,1571+36*s,100,108),(-9+s*199,347,1530+44*s,91,102)]
        def elbow(h,a):
            # A fan of compression folds on the inside of each elbow, shallow
            # vertical ridges over the deltoid and a clean hem at the cuff.
            bend = h-1788-17*s+38*sin(a)
            return (10*sin(bend*.056)*hollow(bend,135)*(.59-.41*cos(a))
                    + 5*sin(6*a+.004*h+s)*hollow(h-2120,263))
        sweep(coat,sleeve,(0,1,0),'sleeve',32,6,elbow)
        sweep(trim,[(s*211-9,342,1541+42*s,97,106),(s*194-9,349,1526+45*s,96,105),
                    (s*188-9,352,1521+46*s,92,101)],(0,1,0),'cuffs',24,1)
        sweep(face,[(s*209,346,1534+46*s,59,61),(s*148,354,1499+53*s,57,66),
                    (s*78,356+17*s,1466+48*s,47,71),(s*21,358+21*s,1451+46*s,42,56)],
              (0,1,0),'hands',18,3)
        for k in range(4):
            h = 1420+k*27+s*45
            end = 78+22*sin(pi*k/3)
            sweep(face,[(55*s,374+s*23,h+16,18,19),(4*s,396+s*22,h,16,17),
                         (-51*s,415+s*19,h-12,15,15),(-end*s,406+s*14,h-21,13,13),
                         (-(end+9)*s,378+s*8,h-26,8,9)],(0,0,1),'grip',10)
        sweep(skin,[(122*s,381,1534+s*42,23,26),(72*s,403,1525+s*40,25,22),
                    (33*s,421,1500+s*41,19,18),(24*s,421,1487+s*39,9,10)],
              (0,0,1),'thumb',12)
    sweep(face,[(-55,0,2381,114,121),(-63,-16,2477,122,121),(-78,-40,2559,116,120),
                (-83,-52,2634,110,119)],(1,0,0),'neck',36)

    # Portrait in a separate rotated frame. Skull sections are width, depth of
    # the facial plane and occiput. Work the frontal planes directly into the
    # mesh so the eye sockets, cheeks, nose and smile share a single skin.
    def head(x,y,h):
        return (-83+.977*x-.213*y-.024*(h-2700), -49+.213*x+.977*y+.058*(h-2700),
                h+.024*x)
    skull = np.asarray(curve([
        (2516,29,-146,-62),(2527,61,-165,-11),(2545,86,-174,37),(2574,110,-170,78),
        (2606,124,-173,110),(2632,133,-171,132),(2655,138,-171,143),(2674,142,-168,155),(2697,143,-166,163),
        (2735,141,-164,174),(2773,144,-172,176),(2824,143,-167,165),
        (2864,134,-151,153),(2901,111,-119,124),(2925,77,-79,86),(2937,17,-15,24)],5))
    def section(h):
        return tuple(np.interp(h,skull[:,0],column) for column in skull.T[1:])
    def smile(u):
        return 2603+9*(u/64)**2+2.3*hollow(u-17,12)
    def anatomy(x,h):
        u = abs(x)
        # Broad malar planes, a furrow from the nose to the smiling mouth,
        # and the crease between the lower lip and squared chin.
        line = smile(u)
        sculpt = (20*hollow(u-85,43)*hollow(h-2676,37)
                  - 8*hollow(u-104,30)*hollow(h-2622,32)
                  - 11*hollow(u-(50+.48*(2644-h)),9)*hollow(h-2622,39)
                  + 5*hollow(u-84,13)*hollow(h-2631,28)
                  + 9*hollow(u,59)*hollow(h-2619,30)
                  + 8*hollow(u,49)*hollow(h-2549,18)
                  - 5*hollow(u,38)*hollow(h-2576,8)
                  + (10*hollow(h-line-6,6)+13*hollow(h-line+9,8))*hollow(u,46)
                  - 5*hollow(u-61,9)*hollow(h-2610,8)
                  + 3*hollow(u-10,5)*hollow(h-2625,14))
        # Sloping orbital rim, inner brow and bridge, tip and paired alae.
        eye = 2713+.08*(u-60)
        brow = 2746+.1*(u-60)
        sculpt += (-17*hollow(u-62,40)*hollow(h-eye,18)
                   + 16*hollow(u-59,51)*hollow(h-brow,14)
                   + 6*hollow(u-12,11)*hollow(h-2755,20)
                   + 7*hollow(u-62,38)*hollow(h-eye+14,9)
                   - 4*hollow(u-65,33)*hollow(h-eye+24,6)
                   + 7*hollow(u,25)*hollow(h-2747,24)
                   + 28*hollow(u,21)*hollow(h-2696,53)
                   + 31*hollow(u,23)*hollow(h-2660,18)
                   + 19*hollow(u-29,13)*hollow(h-2651,13)
                   - 5*hollow(u-19,7)*hollow(h-2641,5))
        return sculpt

    def profile(x,h):
        w,front,back = section(h)
        t = x/w
        c = sqrt(max(0,1-t*t))
        return (front+back)/2 - (back-front)*.5*c*(1+.246*t*t) - anatomy(x,h)*c

    rings = []
    for h,w,front,back in skull:
        row = []
        for a in np.arange(132)*tau/132:
            x = w*sin(a)
            if cos(a)>0:
                y = profile(x,h)
            else:
                y = (front+back)/2 - (back-front)*.5*cos(a)
            row.append(head(x,y,h))
        rings.append(row)
    cast(face,rings,'portrait')
    def relief_curve(m,path,group,n=9):
        sweep(m,[(*head(x,profile(x,h)-depth,h),t,d) for x,h,depth,t,d in path],
              (0,0,1),group,n,2)
    for s in (-1,1):
        def browline(u):
            return 2744+.063*(u-60)+5*hollow(u-84,24)-4*hollow(u-118,11)
        relief_curve(shoe,[(s*u,browline(u),1,t,t*.87) for u,t in
                      ((13,2),(28,7),(50,8),(79,7.5),(97,5),(119,1.5))],'brows')
        # Almond-shaped recessed eyes, not eyeballs protruding from the skull.
        def lid(u):
            return 2713+.08*(u-60)
        # The convex globe stays within the rim; the upper lid shades a small
        # patinated iris. The two tapered canthi converge at the orbital sides.
        def eye_depth(u):
            return 3+9*hollow(u-62,23)
        relief_curve(face,[(s*u,lid(u),eye_depth(u)-4,r,r*.71) for u,r in
                      ((30,1),(40,6),(51,9),(63,10),(78,9),(86,5),(94,1))],'sclera',14)
        relief_curve(shoe,[(s*u+2,lid(u)+1,eye_depth(u)+2,r,r*.53) for u,r in
                      ((54,1),(58,7),(64,8),(69,6),(73,1))],'iris',12)
        for m,depth,t,z in ((face,6,6,9),(skin,3,4,-7)):
            relief_curve(m,[(s*u,lid(u)+z*max(0,1-((u-62)/33)**2),thick+depth,thick,thick*1.3)
                          for u,thick in ((29,1),(44,.87*t),(62,t),(79,.77*t),(95,1))],'eyes')
        relief_curve(fold,[(s*u,h,1,r,r) for u,h,r in
                      ((10,2640,1),(16,2642,3),(24,2642,3),(32,2643,1))],'nostrils')
        # Sculpted ear, rolled helix and interior concha.
        sweep(face,[(*head(s*x,y,h),p,q) for x,y,h,p,q in
              ((133,-9,2643,9,12),(142,-7,2661,16,21),(148,-4,2696,17,28),
               (151,1,2730,15,29),(147,2,2747,7,16))],(1,0,0),'ear',16)
        sweep(hair,[(*head(x*s,y,h),p,q) for x,y,h,p,q in
              ((158,-8,2679,4,6),(164,-5,2698,6,13),(166,0,2721,4,16),(169,4,2730,2,5))],(1,0,0),'concha')
        sweep(skin,[(*head(s*x,y,h),r,r) for x,y,h,r in
              ((153,-8,2707,5),(159,-22,2725,6),(161,-18,2740,6),(161,5,2745,6),
               (162,24,2727,6),(162,17,2695,6),(156,8,2672,4))],(1,0,0),'helix')
    relief_curve(shoe,[(x,smile(abs(x)),1.3,r,r*1.6) for x,r in
                  ((-60,1),(-50,2),(-22,2.4),(0,2),(22,2.4),(50,2),(60,1))],'mouth')
    # Brushed-back waves. The sculpted hairline retreats at the temples and
    # descends around the ears into the nape. Channels follow the changing part.
    waves = []
    for t in np.linspace(0,1,25):
        row = []
        for a in np.arange(128)*tau/128:
            start = (2741+98*cos(a)+6*sin(3*a)+7*sin(7*a)-54*hollow(abs(a-pi)-1.99,.165)
                     + 24*hollow(abs(a-pi)-1.53,.23)+13*hollow(a-.57,.13))
            h = start+(2937-start)*t
            w,front,back = section(h)
            phase = a+.37*t+.18*sin(pi*t)
            strokes = phase+.025*sin(7*phase)+.013*sin(12*phase)
            crest = (12+5*sin(18*strokes)+3*sin(11*phase)
                     + 2.6*cos(35*strokes+2*t))*sin(pi*t)**.52
            lift = 7+crest+(11*hollow(cos(a)-.91,.35)-10*hollow(a-.57,.096))*sin(pi*t)
            x = (w+lift)*sin(a)-6*t
            y = (front+back)/2-((back-front)/2+lift)*cos(a)*(1+.24*sin(a)**2*max(0,cos(a)))
            Xh,Yh,Zh = head(x,y,h)
            row.append((Xh,Yh,2960 if t==1 else Zh+21*t**3+crest*t*(1-t)))
        waves.append(row)
    # Roll the perimeter into the scalp before capping. The rim crosses the
    # temples and nape at different heights, so a single fan would cut the ear.
    waves.insert(0,[(-83+.79*(x+83),-49+.79*(y+49),h+11) for x,y,h in waves[0]])
    cast(hair,waves,'waves')
    d.save()


if __name__ == '__main__':
    for build in (stone, statue, memorial, relief, plaza, well, clock, bell, old_gate, east_gate):
        build()
