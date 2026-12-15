"""翔宇楼：以现有屋顶各拐点为控制线，局部右手坐标朝北翼、后楼、上。"""
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin
from pathlib import Path
import json
import subprocess

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
import shapely as shp

from campus_studio.detail import Detail
from campus_studio.inscription import BRUSH_CREDIT, brush


d = Detail('north-xiangyu',
    '按现有 east_detail、arcades、terminal_window_heights、roof 及两内院控制边，'
    '参考 Beiyuan-011/work/xiangyu.py 门廊、八角南開和 courts.py 两翼及后楼开间、屋面机组；'
    '对未见面、侧窗、低橙顶、压顶、雨水管、设备、门扇开启状态作推定。'
    '中厅、教室、阅览室均为推定，依 archive/retired-model-20261214T125448Z/north.py '
    'entrance/hall/classroom 分区重排于新门轴，以自绘几何浮雕代壁画。'
    '门牌、展板、年份及阅览室标题以思源黑体排印；翔宇楼楼名、浮雕题名、柱联、校训及黑板' + BRUSH_CREDIT)
sources, description, uncertainty = d.observation
d.basis([*sources, 'alumni-walk-02', 'profile-1', 'profile-21', 'profile-23', 'poi-n5',
         'north-flag1', 'north-flag8', 'north-cel2', 'north-space31'],
        '按现场口述复方：以门廊台阶中垂线为轴，保留实据层原投影，展示层正交拟合正面及转角、'
        '取成对开口的平均站距。简介图1、poi-n5柱脚至柱头、旗仪图8鼓段接缝与旧版col轮廓'
        '补圆凹槽及线脚。双院底层穿廊及上层窗带见简介图23、校庆图2；拱后深度、门位、'
        '室内环廊、楼梯和层间关系仅为通行推定。' + description, uncertainty)
parts = {c.id: c for c in d.asset.components}
origin = parts['porch-cap'].position
az = parts['porch-cap'].rotation[2]
ca, sa = cos(az), sin(az)
wall, stone, ash, brick, glass, bronze, gold, roof, terrace, tread = [
    'north-xiangyu-' + m for m in ('lime', 'stone', 'groove', 'red', 'pane', 'frame', 'gold', 'roof', 'terrace', 'steps')]
granite = d.mat('granite', '857a70', '深灰花岗石台基')
drum = d.mat('drum', 'd1c3b6', '门廊圆柱与叠涩 · 温灰细粒磨石', .64)
sky = d.mat('sky', '69808c', '映天蓝灰玻璃', .29, .16)
slate = d.mat('slate', '394e5c', '廊下背光玻璃', .37, .14)
tin = d.mat('tin', '82796c', '锌皮雨落管及包边', .5, .32)
iron = d.mat('iron', '424c50', '机组风网及灰绿烤漆钢', .48, .31)
lamp = d.mat('lamp', 'fff4ce', '乳白灯罩', .32)
plaster = d.mat('plaster', 'f5ead6', '象牙白内墙及天花')
marble = d.mat('marble', 'e5d3b6', '米色拼花石地面', .36)
wood = d.mat('oak', '915439', '栗色木护墙及书柜', .49)
lightwood = d.mat('maple', 'd9a36d', '榉木桌面及书架', .48)
chalk = d.mat('chalk', '224f47', '绿黑板及阅览灯罩', .4)
plum = d.mat('plum', '642f40', '紫红漆面和书脊')
leaf = d.mat('leaf', '829555', '天井花池内草坪')
clear = d.mat('clear', '7797a6', '内院连廊浅青透光窗', .25, .06, alpha=.32)


def en(x, y, z):
    return (origin[0] + x*ca - y*sa, origin[1] + x*sa + y*ca, z)


def local(p):
    x, y = p[0]-origin[0], p[1]-origin[1]
    return (x*ca+y*sa, y*ca-x*sa)


def ring(key):
    return [local(p) for p in parts[key].geometry['outer']]


def box(m, x, y, z, w, depth, h, angle=0, group='interior'):
    return d.block(m, en(x,y,z), (w,depth,h), az+angle, group)


def rod(m, a, b, radius, n=8, group='hardware'):
    return d.rod(m, en(*a), en(*b), radius, n, group)


def disk(m, x, y, z, r, h, n=12):
    return rod(m, (x,y,z), (x,y,z+h), r, n)


barriers, edges = [], []


def barrier(a, b, z=0, h=5):
    k = len(barriers)
    barriers.extend([en(*a,z), en(*b,z), en(*b,z+h), en(*a,z+h)])
    edges.append([k,k+1,k+2,k+3])


class Run:
    """Openings are cut into this elevation; u runs right, v projects outward."""
    def __init__(self, a, b):
        self.x, self.y = a
        dx, dy = b[0]-self.x, b[1]-self.y
        self.w = hypot(dx,dy)
        self.c, self.s = dx/self.w, dy/self.w
        self.angle = atan2(dy,dx)
        self.left = self.right = 0

    def p(self, u, v=0):
        return self.x+u*self.c+v*self.s, self.y+u*self.s-v*self.c

    def xyz(self, u, z, v=0):
        return en(*self.p(u,v), z)

    def face(self, m, a, b, low, high, v=0):
        return d.face(m, [self.xyz(x,z,v) for x,z in ((a,low),(b,low),(b,high),(a,high))], 'elevation')

    def block(self, m, u, v, z, w, depth, h):
        return box(m, *self.p(u,v), z, w, depth, h, self.angle, 'trim')

    def band(self, m, z, h, projection, inset=0, left=0, right=None):
        # Mitre adjoining extrusions around re-entrant as well as external corners.
        end=self.w if right is None else right
        verts=[]
        for high in (z,z+h):
            for v in (-inset,projection-inset):
                verts.extend([self.xyz(left+(self.left*v if not left else 0),high,v),
                              self.xyz(end+(self.right*v if end==self.w else 0),high,v)])
        faces=[(0,1,3,2),(4,6,7,5),(2,3,7,6)]
        if inset:
            faces.append((1,0,4,5))
        if left or not self.left:
            faces.append((0,2,6,4))
        if end!=self.w or not self.right:
            faces.append((3,1,5,7))
        return d.solid(m,verts,faces,'bands')

    def cill(self, u, z, w):
        self.block(stone, u, .045, z-.097, w+.138, .31, .103)

    def sash(self, u, z, w, h, tone, door=False):
        a, b, top = u-w/2, u+w/2, z+h
        # Four deep returns from plaster to the glazing plane.
        corners = [(a,z),(b,z),(b,top),(a,top)]
        for (x1,z1),(x2,z2) in zip(corners,corners[1:]+corners[:1]):
            d.face(ash, [self.xyz(x1,z1),self.xyz(x2,z2),self.xyz(x2,z2,-.11),self.xyz(x1,z1,-.11)], 'reveal')
        self.face(tone,a,b,z,top,-.11)
        n = 2 if w < 2.2 else 3
        for j in range(n+1):
            x = a+(w-.074)*j/n
            self.face(bronze,x,x+.074,z,top,-.052)
        for h0 in ([z,top-.079] if h<1.8 else [z,top-.079,top-.61]):
            self.face(bronze,a,b,h0,h0+.079,-.042)
        if door:
            self.block(bronze,u,-.026,z,w,.12,.24)
            self.block(stone,u,.9,top+.17,w+.96,2,.17)
            self.block(ash,u,1.86,top+.34,w+1.04,.15,.105)
            for sign in (-1,1):
                self.block(gold,u+sign*.15,.045,z+.86,.04,.09,.7)
                self.block(bronze,u+sign*.15,-.012,z+.8,.085,.06,.8)
                rod(iron,(*self.p(u+sign*w*.4),top+.98),(*self.p(u+sign*w*.4,1.7),top+.34),.035)
        else:
            self.cill(u,z,w)

    def bays(self, n, low, high, rows, *, doors=(), pipes=(), axes=None, fraction=.66, base=True,
             passage=None, glazed=()):
        if low == 0 and passage is None:
            barrier(self.p(0), self.p(self.w))
        spacing = self.w/n
        if axes is None:
            axes = [spacing*(i+.5) for i in range(n)]
        prev = low
        for k,(z,top) in enumerate(rows):
            cursor = 0
            for j,u in enumerate(axes):
                through = j == passage and not k
                door = j in doors and not k
                width = min(3.32,spacing*fraction) * (.68 if top-z<1.8 else 1.)
                a,b = u-width/2,u+width/2
                self.face(wall,cursor,a,prev,top)
                if through:
                    barrier(self.p(0),self.p(a))
                    barrier(self.p(b),self.p(self.w))
                    for edge in (a,b):
                        self.block(stone,edge,0,0,.19,.44,3.4)
                    self.block(stone,u,0,3.4,width+.24,.47,.23)
                    self.sash(u,3.63,width,top-3.63,clear)
                else:
                    z0 = .05 if door else z
                    self.face(wall,a,b,prev,z0)
                    tone = clear if k in glazed else (glass,slate,glass,sky,glass)[(j*3+k*k+int(self.w))%5]
                    self.sash(u,z0,width,top-z0,tone,door)
                cursor = b
            self.face(wall,cursor,self.w,prev,top)
            prev = top
        self.face(wall,0,self.w,prev,high)
        if not low and base:
            start = 0
            for j in [*doors,*([passage] if passage is not None else []),n]:
                end = self.w if j==n else axes[j]-min(3.32,spacing*fraction)/2
                self.band(granite,0,.78,.068,left=start,right=end)
                self.band(stone,.78,.13,.138,left=start,right=end)
                start = self.w if j==n else 2*axes[j]-end
        if rows:
            for j,(a,b) in enumerate(zip(axes,axes[1:])):
                x=(a+b)/2
                z=max(low+.12,1.07)
                top=min(rows[-1][1],16.52) if low<14 else rows[-1][1]
                if j%3==2:
                    self.block(stone,x,.037,z,.53,.074,top-z)
                self.face(brick,x-.195,x+.195,z,top,.081 if j%3==2 else .012)
        for j in pipes:
            u = j*spacing
            self.block(tin,u,.185,.2,.144,.16,high-.44)
            self.block(iron,u,.212,.12,.172,.226,.37)
            self.block(tin,u,.154,high-.48,.33,.33,.44)
            for z in (1.5,5.91,10.03,13.53,16.97,21.1):
                if z<high-.46:
                    self.block(tin,u,.143,z,.196,.29,.076)

    def cope(self, z, h=.46):
        self.band(stone,z,h,.23,inset=.187)
        self.band(wall,z+h,.104,.325,inset=.23)
        self.band(ash,z-.21,.21,.252)


def perimeter(points):
    runs=[Run(a,b) for a,b in zip(points,points[1:]+points[:1])]
    for i,w in enumerate(runs):
        prev=runs[i-1]
        prev.right=(prev.c*w.s-prev.s*w.c)/(1+prev.c*w.c+prev.s*w.s)
        w.left=-prev.right
    return runs


# Use a single control grid for the *display* layer. The raw roof polygons
# and projections stay in evidence; even a small rotation between two
# separately digitised lines used to leave a 1.08 m wedge behind the columns.
landing=ring('landing')
axis=(landing[0][0]+landing[1][0])/2
floor,ceiling=2.11,6.99
front_y=2.075
link_y=11.45
deck,bridge_level=7.24,5.94
raw_c,raw_r=ring('central-roof'),ring('u-roof')
raw_s,raw_n=ring('south-gallery-roof'),ring('north-gallery-roof')
half=Run(raw_c[1],raw_c[2]).w/2
left,right=axis-half,axis+half
south_edge,north_edge=raw_r[5][0],raw_r[15][0]
south_y,north_y=6.30,8.65
south_back,north_back=15.20,14.37
c=[(left,south_y),(left,front_y),(right,front_y),(right,north_y),
   (right,north_back),(right,17.3),*raw_c[6:8],(left,17.3)]
r=raw_r.copy()
r[0]=(r[0][0],2.50)
r[3:7]=[(r[3][0],2.50),(south_edge,2.50),(south_edge,south_y),(south_edge,r[6][1])]
r[13:]=[(north_edge,r[13][1]),(north_edge,north_back),(north_edge,north_y),(north_edge,2.50)]
south=[r[5],c[0],(left,south_back),(south_edge,south_back)]
north=[c[3],r[15],r[14],c[4]]
main=Run(c[1],c[2])
wing=perimeter(r)
tower=perimeter(c)
aligned={}


def _paired(u, stations):
    """Reflect paired reveal edges about the stair axis, preserving mean spacing."""
    return np.interp(u,stations,[(a-b)/2 for a,b in zip(stations,reversed(stations))])


def _station(key,u,z):
    if key.startswith('cornice-'):
        return (1 if u>16 else -1)*[18.12,17.845,16.955][int(key[8])]
    if key=='central-badge-outline':
        return u-16.8
    if key=='central-lintel':
        return u-16.725
    if key=='central-brick-side':
        return u-16.90
    if z<6.5 and 11.5<u<21.8:
        # Three 1.78 m openings: translate complete arches, never stretch a fanlight.
        j=round((u-16.65)/3.095)
        return u-(13.55,16.65,19.74)[j+1]+j*3.095
    if u<.01 or u>33.79:
        return u-half
    if z>=24:
        return _paired(u,(3.43,5.25,9.14,10.96,12.33,14.16,15.76,17.59,19.18,21.01,22.38,24.21,28.09,30.15))
    if z>=20:
        return _paired(u,(2.78,6.12,27.91,31.13))
    return _paired(u,(2.44,5.43,7.46,10.91,14.62,15.73,17.76,18.88,22.48,25.58,27.81,31.37))


def _fit_face(prefix,old,new):
    for key,part in parts.items():
        if not key.startswith(prefix) or key in ('central-wall-contact','central-caption'):
            continue
        if prefix=='central-' and key.startswith(('central-return-','central-roof')):
            continue
        verts=[]
        for point in part.geometry['vertices']:
            x,y=local(point)
            dx,dy=x-old.x,y-old.y
            u,v=dx*old.c+dy*old.s,dx*old.s-dy*old.c
            z=point[2]
            if prefix in ('central-','cornice-'):
                u=half+_station(key,u,z)
            elif prefix=='portico-':
                if .01<u<old.w-.01:
                    u=new.w/2+_paired(u,(1.27,2.34,3.82,4.78,6.27,7.22,8.71,9.77,
                                         11.16,12.22,13.60,14.66,16.04,17.10,18.49,19.55))
            else:
                u*=new.w/old.w
            verts.append(new.xyz(u,z,v))
        aligned[key]=verts
        d.omit(key)
        if key.startswith('central-arch-door-'):
            continue
        m=part.material_id if part.role=='visual' else None
        if key.endswith('-link-upper-infill'):
            for face in part.geometry['faces']:
                pts=[verts[i] for i in face]
                d.face(clear if pts[0][2]<10 else m,pts,'link-glazing')
        else:
            d.mesh(key,m,verts,part.geometry['faces'],role=part.role)


def square_front():
    for name,points in (('central',c),('u',r),('south-gallery',south),('north-gallery',north)):
        key=name+'-roof'
        roof_part=parts[key]
        d.omit(key)
        d.poly(key,roof_part.material_id,[en(x,y,0)[:2] for x,y in points],z=roof_part.position[2])
    for prefix in ('central-','cornice-'):
        _fit_face(prefix,Run(raw_c[1],raw_c[2]),main)
    for prefix,raw,plan,i in (
        ('central-return-7-',raw_c,c,0),('central-return-13-',raw_c,c,2),
        ('south-link-',raw_s,south,0),('north-link-',raw_n,north,0),
        ('south-end-',raw_r,r,3),('north-end-',raw_r,r,16),
        ('wing-return-0-',raw_r,r,4),('wing-return-1-',raw_r,r,15)):
        j=(i+1)%len(raw)
        _fit_face(prefix,Run(raw[i],raw[j]),Run(plan[i],plan[j]))
    apron=Run(landing[0],landing[1])
    _fit_face('portico-',apron,apron)
    apron_loop=[*landing[:2],(landing[1][0],front_y),(landing[0][0],front_y)]
    d.omit('landing','landing-walk','porch-soffit','porch-cap')
    for suffix,role in (('','visual'),('-walk','walkable')):
        d.poly('landing'+suffix,None if suffix else parts['landing'].material_id,
               [en(*p,0)[:2] for p in apron_loop],z=floor,role=role)
    d.box('porch-cap',parts['porch-cap'].material_id,(24.33,front_y-apron.y,1.06),
          en(axis,(front_y+apron.y)/2,23.57),az)
    for j,i in enumerate((0,1)):
        old,new=Run(landing[i],landing[3-i]),Run(apron_loop[i],apron_loop[3-i])
        _fit_face(f'porch-return-{j}-',old,new)
        _fit_face(f'podium-{3-2*j}-',old,new)
    # Re-seat the two upstands on the squared roof, keeping the photographed end positions.
    d.omit('south-cap','north-cap',*(k for k in parts if k.startswith('cap-')))
    for sign,name in ((-1,'south'),(1,'north')):
        x=axis+sign*12.0
        loop=[(x+dx,y) for dx,y in ((-4.03,4.73),(4.03,4.73),(4.03,16.64),(-4.03,16.64))]
        d.poly(name+'-cap',parts[name+'-cap'].material_id,[en(*p,0)[:2] for p in loop],z=29.68)
        for w in perimeter(loop):
            w.face(wall,0,w.w,28.57,29.68)
            w.cope(29.68,.18)
floors = ((1.78,5.23),(6.69,9.41),(10.77,13.07),(14.01,16.21),(18.51,19.97))
upper = ((15.91,18.2),(20.35,21.9),(24,25.83))


def envelope():
    # Long outside elevations. The two end elevations themselves are surveyed.
    for i,n in ((0,12),(1,23),(2,12)):
        w = wing[i]
        w.bays(n,0,22.9,floors,doors=(3,19) if i==1 else (),pipes=range(1,n,3))
        for z,h,pr in ((5.50,.18,.11),(16.66,.21,.16),(18.09,.26,.18),(22.14,.32,.28)):
            w.band(stone,z,h,pr)
        for u in (.24,w.w-.24):
            w.block(stone,u,.062,.91,.444,.124,15.73)
    # Horizontal edges and returns around both courts. Retain the upper photo strips.
    for i in (7,11):
        wing[i].bays(5,0,17.38,floors[:4],pipes=(1,4))
    wing[8].bays(8,0,14.68,floors[:3],doors=(1,),axes=[3.48,6.39,9.14,12.05,14.81,17.57,20.48,23.38],fraction=.58)
    wing[10].bays(6,0,17.4,floors[:4],doors=(4,))
    for i in (6,12):
        wing[i].bays(1,0,22.90,floors)
    for i in (5,14):
        wing[i].bays(2 if i==5 else 1,0,22.90,floors,base=False)
    wing[13].bays(1,0,22.9,())
    for i,w in enumerate(wing):
        if i!=9:
            w.cope(22.9)
        if i in (5,6,7,8,10,11,12,13,14):
            w.band(stone,16.91,.2,.16)
            if i not in (7,8,10,11):
                w.band(stone,22.14,.32,.22)
    # Ground storey cut short by trees in the retained south elevation.
    s=wing[3]
    s.face(wall,0,2.4,0,5.36)
    w=Run(s.p(7.02),s.p(s.w))
    w.bays(2,0,5.36,floors[:1],axes=[4.14,9.32],fraction=.61,base=False)
    barrier(s.p(0),s.p(2.4))
    for i in (3,4,15,16):
        wing[i].band(stone,22.40,.13,.226)
        wing[i].band(stone,18.07,.09,.149)
    # The central lower roof ends at the sill of the existing west clerestory.
    cross=[c[7],c[6],r[10],r[9]]
    d.poly('court-roof',terrace,[en(*q,0)[:2] for q in cross],z=17.4)
    for i in (1,3):
        w=Run(cross[i],cross[(i+1)%4])
        w.bays(5,0,17.4,floors[:4],pipes=(1,4))
        w.cope(17.4,.35)
        w.band(stone,5.4,.21,.147)
    for i in (3,8):
        tower[i].bays(3 if i==8 else 2,0,28.57,((2.92,5.78),(7.44,10.53),(11.75,14.75),*upper),base=False)
    # Terminate the returns in the pier, away from the arcade elevations.
    for w in (wing[5],wing[14],tower[3],tower[8]):
        w.band(granite,0,.78,.068,left=.022,right=w.w-.022)
        w.band(stone,.78,.13,.138,left=.022,right=w.w-.022)
    for i,n in ((4,1),(5,1),(7,2)):
        tower[i].bays(n,0,28.57,((2.92,5.78),(7.44,10.53),(11.75,14.75),*upper))
    tower[6].bays(5,17.4,28.57,upper[1:])
    for i,w in enumerate(tower):
        if i not in (0,1,2):
            w.band(stone,18.57,.23,.17)
            w.band(ash,19.54,.15,.139)
            w.band(stone,22.9,.25,.235)
        if i!=1:
            w.band(stone,26.98,.23,.25)
            w.band(wall,28.33,.24,.40)
    for x in (axis-12,axis+12):
        for n in range(3):
            box(ash,x,7.7+n*2.77,29.68,3.4,1.48,.145,group='plant')
            box(sky,x,7.7+n*2.77,29.825,3.27,1.34,.065,group='plant')
            for j in (-1,0,1):
                box(stone,x+j*.8,7.7+n*2.77,29.89,.058,1.34,.032,group='plant')


def plant():
    # Stair heads, louvres, twin-fan condensers, trunking and distribution piping.
    for x,y,z,w in ((-29,46,22.9,6.6),(29.8,46,22.9,6.6),(1,34,17.4,5.6)):
        base=box(ash,x,y,z,w,4.16,2.21,group='plant')
        d.contact(base,'fx-u-roof' if z==22.9 else 'fx-court-roof',[en(x,y,z)])
        box(wall,x,y,z+2.21,w+.54,4.61,.22,group='plant')
        box(roof,x,y,z+2.43,w+.36,4.45,.08,group='plant')
        for side in (-1,1):
            box(iron,x,y+side*2.099,z+.74,3.64,.038,1.13,group='plant')
            for k in range(7):
                box(tin,x,y+side*2.16,z+.81+.147*k,3.62,.098,.063,group='plant')
        box(iron,x+w/2,y,z+.03,.12,1.34,2,group='plant')
        box(gold,x+w/2+.091,y+.48,z+.86,.072,.052,.36,group='plant')
    for sign in (-1,1):
        box(iron,sign*13.6,46.48,22.9,23.3,.44,.28,group='plant')
        for i in range(6):
            x,y=sign*(4.2+3.44*i),44.92
            for a in (-.75,.75):
                box(granite,x+a,y,22.9,.32,1.46,.17,group='plant')
            box(tread,x,y,23.07,2.54,1.31,.84,group='plant')
            box(iron,x,y-.663,23.22,2.27,.04,.49,group='plant')
            for a in (-.6,.6):
                disk(iron,x+a,y,23.91,.476,.052,12)
                disk(tin,x+a,y,23.962,.111,.031,8)
                for k in range(3):
                    box(roof,x+a,y,23.965+k*.005,.92,.045,.016,pi*k/3,'plant')
            rod(tin,(x,y+.64,23.44),(x,y+1.52,23.12),.078)
        for j in range(2):
            x=sign*41.8
            for y in (13,23,33,43):
                xx=x+j*sign*2.32
                box(granite,xx,y,22.9,1.18,1.18,.28,group='plant')
                box(iron,xx,y,23.18,.79,.79,.58,group='plant')
                box(tin,xx,y,23.76,1.05,1.05,.129,group='plant')


def galleries():
    for name,g in (('south',south),('north',north)):
        front=Run(g[0],g[1])
        a,b=g[3],g[2]
        back=Run(a,b)
        rear=Run(b,a)
        rear.bays(3,5.35,14.68,((6.89,9.23),(10.23,12.79)))
        # Recess the end joints against the perpendicular courtyard walls.
        for face in (front,rear):
            ends=dict(left=.014,right=face.w-.014)
            face.band(stone,14.68,.28,.23,inset=.187,**ends)
            face.band(wall,14.96,.104,.325,inset=.23,**ends)
            face.band(ash,14.47,.21,.252,**ends)
        rear.band(stone,5.35,.32,.216,**ends)
        front.band(stone,5.35,.108,.21,**ends)
        front.band(stone,14.31,.105,.245,**ends)
        # Reuse exactly the sampled elliptical spring and crown of each front arch.
        vertices=aligned[name+'-link-wall']
        cloud=[]
        for x,y,z in vertices:
            if z<5.35:
                u,v=local((x,y))
                cloud.append((((u-front.x)*front.c+(v-front.y)*front.s)/front.w,z))
        bounds=sorted(u for u,z in cloud if z==0)
        for i in range(0,8,2):
            left,right=bounds[i:i+2]
            rear.face(wall,(1-right)*rear.w,(1-left)*rear.w,0,5.35)
            barrier(back.p(left*back.w),back.p(right*back.w))
            for w,lt,rt in ((front,left,right),(rear,1-right,1-left)):
                for z,h,m in ((0,.56,granite),(.56,.112,stone),(2.21,.13,stone)):
                    w.block(m,(lt+rt)*w.w/2,.049,z,(rt-lt)*w.w-.024,.142,h)
        for i in range(3):
            l,u=bounds[2*i+1:2*i+3]
            curve=sorted((t,z) for t,z in cloud if l-1e-6<=t<=u+1e-6 and z>=2.34)
            path=[(l,0),*curve,(u,0)]
            for (p,z),(q,h) in zip(path,path[1:]):
                d.face(stone,[front.xyz(p*front.w,z),back.xyz(p*back.w,z),back.xyz(q*back.w,h),front.xyz(q*front.w,h)],'vault')
                if z>0 and h>0:
                    d.face(wall,[back.xyz(q*back.w,h),back.xyz(p*back.w,z),back.xyz(p*back.w,5.35),back.xyz(q*back.w,5.35)],'vault')
                    d.face(stone,[back.xyz(q*back.w,h,-.013),back.xyz(p*back.w,z,-.013),back.xyz(p*back.w,z+.23,-.013),back.xyz(q*back.w,h+.23,-.013)],'vault')
            for t in (.24,.72):
                xy=[a*(1-t)+b*t for a,b in zip(front.p((i+.5)*front.w/3),back.p((i+.5)*back.w/3))]
                high=max(z for _,z in curve)
                disk(tin,*xy,high-.15,.209,.15)
                disk(lamp,*xy,high-.184,.161,.034)
        # Slender ceramic ridges on the low orange gallery roofs.
        for i in range(1,18):
            t=i/18
            rod(terrace,(*front.p(t*front.w,-.18),14.685),(*back.p(t*back.w,.18),14.685),.037,5)


def horizontal(w, x):
    return (x-w.x)/w.c


def _indexed(triangles, start=0):
    index = {}
    faces = [[index.setdefault(p,start+len(index)) for p in tri] for tri in triangles]
    # Interior edges occur in opposite pairs; only outlines and counters
    # get side faces, down to the mounting surface.
    edges = dict.fromkeys((j,k) for face in faces for j,k in zip(face,face[1:]+face[:1]))
    n = len(index)
    faces.extend([k,j,j+n,k+n] for j,k in edges if (k,j) not in edges)
    return index.keys(), faces


def fit_caption():
    # Preserve ink height and centre the caption in the 4.26 m brick pier.
    title=parts['central-caption']
    d.omit(title.id)
    vertices, faces = [], []
    for i,ch in enumerate('翔宇楼'):
        center = half + (i-1)*1.3625
        points, mounted = _indexed(brush(ch),len(vertices))
        faces.extend(mounted)
        for offset in (.035,.005):
            vertices.extend(main.xyz(center+x*1.26,10.64+z*1.26,offset) for x,z in points)
    d.mesh('caption',title.material_id,vertices,faces)


def _turn(x,y,profile,mat,group,segments=56):
    # Ordered (level, radius) samples go upward along the arris, including
    # horizontal returns. Only the mating surfaces of adjoining profiles are open.
    circle=[(cos(2*pi*i/segments),sin(2*pi*i/segments)) for i in range(segments)]
    verts=[en(x+a*r,y+b*r,z) for z,r in profile for a,b in circle]
    faces=[]
    for k in range(0,len(verts)-segments,segments):
        for i in range(segments):
            a,b=k+i,k+(i+1)%segments
            faces.append((a,b,b+segments,a+segments))
    return d.solid(mat,verts,faces,group)


def _fluted_drum(x,y):
    # The 0.11 version alternated two radii. Here each flute is a *concave*
    # cut with a narrow uncut fillet. The stone bedding joints follow the cuts.
    flutes=24
    section=[]
    for i in range(flutes):
        for t in (-1,-.75,-.4,0,.4,.75,1):
            phi=(i+.417*t)*2*pi/flutes
            section.append((cos(phi),sin(phi),.043*(1-t*t)))
    rings=[(3.49,0,0),(3.52,0,.45),(3.58,0,1)]
    for j in range(1,15):
        z=3.49+14.87*j/15
        rings.extend(((z-.018,0,1),(z,.012,1),(z+.018,0,1)))
    rings.extend(((18.275,0,1),(18.335,0,.45),(18.36,0,0)))
    verts,faces=[],[]
    n=len(section)
    for z,joint,cut in rings:
        k=len(verts)
        h=(z-3.49)/14.87
        radius=.795-.046*h+.023*sin(pi*h)-joint
        for i,(a,b,depth) in enumerate(section):
            r=radius-depth*cut
            verts.append(en(x+a*r,y+b*r,z))
            if k:
                p,q=k+i,k+(i+1)%n
                faces.append((p-n,q-n,q,p))
    d.solid(drum,verts,faces,'fluted-drums')


def orders():
    for i,u in enumerate((-9.186168,-4.245,4.245,9.186168),1):
        key=f'order-{i}'
        d.omit(key,key+'-flutes',key+'-contact')
        x,y=axis+u,-.537076
        base=box(stone,x,y,floor,2.4486,2.4486,.42,group='plinth')
        d.contact(base,'fx-landing',[en(x,y,floor)])
        d.box(key+'-contact',None,(2.4486,2.4486,.42),en(x,y,floor),az,role='collision')
        # A rounded collision envelope below the main shaft keeps the walk
        # surface clear of the projecting torus, without a square phantom wall.
        for j in range(20):
            a,b=2*pi*j/20,2*pi*(j+1)/20
            barrier((x+1.065*cos(a),y+1.065*sin(a)),(x+1.065*cos(b),y+1.065*sin(b)),2.53,.42)
        _turn(x,y,((2.53,.995),(2.558,1.038),(2.624,1.083),(2.719,1.105),
                   (2.809,1.097),(2.887,1.069),(2.943,1.019),(2.98,.950),(3.01,.891),
                   (3.06,.891),(3.08,.926),(3.157,.926),(3.182,.903),(3.182,.863),
                   (3.30,.818),(3.41,.798),(3.49,.795)),drum,'torus')
        _fluted_drum(x,y)
        _turn(x,y,((18.36,.749),(18.36,.832),(18.403,.86),(18.428,.86),
                   (18.456,.832),(18.456,.80),(18.513,.80),(18.513,.897),
                   (18.556,.914),(18.605,.914),(18.626,.874),(18.848,.866),
                   (18.876,.883),(18.909,.951),(18.93,.951),(18.933,.913),
                   (18.989,.913),(19.036,.955),(19.080,1.016),(19.157,1.065),
                   (19.237,1.091),(19.285,1.091),(19.305,1.065),(19.331,1.065),
                   (19.331,1.123),(19.391,1.123),(19.413,1.151),(19.445,1.151)),
              drum,'echinus')
        box(stone,x,y,19.445,2.365,2.365,.085,group='abacus')
    # Only two small columns divide the three arches in profile-1 and poi-n5.
    for index,sign in ((15,-1),(18,1)):
        key=f'door-post-{index}'
        d.omit(key,key+'-contact')
        x,y=axis+sign*1.638,front_y-.35
        base=box(stone,x,y,floor,.953,.953,.334,group='plinth')
        d.contact(base,'fx-landing',[en(x,y,floor)])
        d.box(key+'-contact',None,(.953,.953,5.38),en(x,y,floor),az,role='collision')
        _turn(x,y,((2.444,.445),(2.485,.469),(2.55,.469),(2.59,.408),(2.72,.408),
                   (2.789,.374),(2.807,.356),(2.833,.356),(2.858,.333),(7.03,.312),
                   (7.03,.364),(7.072,.379),(7.101,.323),(7.211,.336),(7.222,.374),
                   (7.264,.374),(7.29,.4),(7.348,.442),(7.389,.442),(7.401,.416),
                   (7.418,.462),(7.44,.462)),drum,'door-orders',36)
        box(stone,x,y,7.44,.97,.97,.05,group='abacus')
    for x in (axis-3.095,axis,axis+3.095):
        # Moulded archivolts, not concentric painted arcs.
        profile=((.89,0),(.89,.126),(.92,.15),(.947,.147),(.971,.103),
                 (1.042,.103),(1.052,.137),(1.087,.137),(1.10,.108),(1.10,0))
        n=len(profile)
        verts=[en(x+r*cos(i*pi/32),front_y-v,5.31+(r+.02)*sin(i*pi/32))
               for i in range(33) for r,v in profile]
        d.solid(stone,verts,[(k,k+n,k+n+1,k+1) for k in range(32*n) if (k+1)%n],'archivolt')
        for sign in (-1,1):
            box(stone,x+sign*.986,front_y-.042,2.125,.19,.116,3.185,group='archivolt')


def front_trim():
    # Continue the surveyed shallow cornices out in relief, including their end returns.
    for z,h,t in ((18.55,.18,.33),(19.51,.18,.47),(22.86,.19,.43),
                  (24.01,.12,.46),(27.13,.18,.52),(28.42,.17,.68)):
        span=main.w+.19 if z<20 else (35.69 if z<26 else 36.22)
        main.block(stone,main.w/2,t/2-.19,z,span,t+.38,h)
    for w in (main,wing[3],wing[16]):
        w.band(granite,0,.68,.109)
        w.band(stone,.68,.14,.158)
    for name,w in (('south-end',wing[3]),('north-end',wing[16]),('central',main),
                   ('south-link',Run(south[0],south[1])),('north-link',Run(north[0],north[1]))):
        for key,part in parts.items():
            if not (key.startswith(name+'-') and key.endswith('-infill')) or 'arch-door' in key:
                continue
            geom=aligned[key]
            for j in range(0,len(geom),4):
                bank=geom[j:j+4]
                stations=[horizontal(w,local(v)[0]) for v in bank]
                left,right=min(stations),max(stations)
                low=min(v[2] for v in bank)
                high=max(v[2] for v in bank)
                inner='inner-side' in key
                w.cill((left+right)/2,low,right-left-(.33 if inner else 0))
                if high-low>1.86:
                    for x in (left+.036,right-.036):
                        w.block(bronze,x,.041,low+.006,.072,.083,high-low-.006)
                    w.block(stone,(left+right)/2,.058,high,right-left+(-.24 if inner else .18),.116,.098)
    orders()
    box(stone,axis,.052,19.53,21.4,4.04,.284,group='trim')
    box(ash,axis,.072,19.814,21.02,4.0,.182,group='trim')
    box(stone,axis,0,23.415,21.8,4.15,.155,group='trim')
    box(ash,axis,.104,24.63,24.46,3.97,.136,group='trim')
    box(wall,axis,.052,24.766,24.73,4.13,.19,group='trim')
    for x in (axis-6.72,axis,axis+6.72):
        box(ash,x,.485,19.454,4.13,.083,.056,group='trim')
        for sign in (-1,1):
            box(ash,x+sign*2.024,-.37,19.451,.082,1.63,.059,group='trim')
        disk(tin,x,-.15,19.36,.365,.15,16)
        disk(lamp,x,-.15,19.308,.304,.052,16)
    for i in range(14):
        y=-7.411376+i*5.65/14
        z=(i+1)*2.11/14
        width=12.22-i*.139
        for j in range(2):
            d.face(granite,[en(axis+x,b,z+.004) for x,b in ((-width+.24,y+.046+j*.055),(width-.24,y+.046+j*.055),
                                                        (width-.24,y+.064+j*.055),(-width+.24,y+.064+j*.055))],'stair')
        for j in range(-6,7):
            x=axis+j*1.585+.35*(i%2)
            d.face(ash,[en(x,y+.13,z+.003),en(x+.011,y+.13,z+.003),
                        en(x+.011,y+.395,z+.003),en(x,y+.395,z+.003)],'stair')
    for side in (-1,1):
        u=half+side*16.26
        main.block(stone,u,.082,.84,1.03,.164,17.52)
        for j in range(-3,4):
            main.block(wall,u+.117*j,.177,1.41,.052,.03,16.43)
        for z in (1.18,17.92,18.19):
            main.block(ash,u,.14,z,1.19,.29,.145)
    # Seal script built in the interior of the existing eight-point outline, seen from east.
    cx=half
    def mark(x0,z0,x1,z1):
        main.face(gold,cx+x0*.00635,cx+x1*.00635,13.43+z0*.00635,13.43+z1*.00635,.048)
    for x in (-118,-57):
        for t in (x,x+32):
            mark(t,18,t+19,119)
        for z in (18,59,100):
            mark(x+19,z,x+32,z+19)
    for x in (-118,-25):
        mark(x,-119,x+19,18)
    for z in (-52,-9):
        mark(-99,z,-25,z+19)
    for x in (-86,-55):
        for a,b in ((-119,-52),(-33,-9)):
            mark(x,a,x+19,b)
    mark(7,84,119,104)
    mark(52,104,74,120)
    mark(52,66,74,84)
    mark(7,47,119,66)
    for x in (7,99):
        mark(x,-119,x+20,47)
    for z in (-54,-10):
        mark(27,z,99,z+19)
    for a,b in ((-119,-54),(-35,-10)):
        mark(52,a,72,b)
    for poly in (((29,47),(46,47),(62,9),(52,9)),((95,47),(72,9),(62,9),(78,47))):
        d.face(gold,[main.xyz(cx+x*.00635,13.43+z*.00635,.05) for x,z in poly[::-1]],'elevation')


def entrance():
    # A single centre leaf pair opens inward. Keep both flanking door panels, the
    # original fanlights, posts and arch stones; the closed pose remains in evidence.
    mid=horizontal(main,axis)
    for suffix in ('infill','lattice'):
        key='central-arch-door-'+suffix
        part=parts[key]
        verts=aligned[key]
        for face in part.geometry['faces']:
            points=[verts[i] for i in face]
            if abs(local(points[0])[0]-axis)<.93 and min(p[2] for p in points)<5.275:
                continue
            d.face(part.material_id,points,'door')
    d.omit('central-wall-contact')
    for sign in (-1,1):
        a=mid+sign*.89
        barrier(main.p(a),main.p(0 if sign<0 else main.w),0,28.57)
        main.block(bronze,a,-.062,floor,.104,.278,5.264-floor)
        main.block(bronze,a-sign*.082,-.58,2.127,.078,.721,.201)
        main.block(glass,a-sign*.082,-.58,2.328,.053,.86,2.93)
        for b in (-.146,-.989):
            main.block(bronze,a-sign*.082,b,2.122,.099,.08,3.138)
        for z in (2.32,3.15,4.22,5.21):
            main.block(bronze,a-sign*.082,-.58,z,.084,.831,.07)
        for z in (2.84,3.54):
            d.rod(gold,main.xyz(a-sign*.12,z,-.87),main.xyz(a-sign*.216,z,-.87),.026,8,'door')
        d.rod(gold,main.xyz(a-sign*.216,2.81,-.87),main.xyz(a-sign*.216,3.57,-.87),.026,10,'door')
        barrier(main.p(a-sign*.082,-.14),main.p(a-sign*.082,-1.034),floor,3.15)
    main.block(bronze,mid,-.035,5.264,1.978,.239,.091)
    for x in (axis-3.095,axis+3.095):
        u=horizontal(main,x)
        main.block(bronze,u,.032,2.11,1.786,.064,.232)
        for sign in (-1,1):
            for z in (2.34,5.17):
                main.block(gold,u+sign*.424,.051,z,.824,.042,.035)
            for z in (2.61,4.65):
                main.block(gold,u+sign*.806,.04,z,.083,.099,.218)
            main.block(bronze,u+sign*.127,.032,2.73,.118,.065,1)
            for z in (2.9,3.59):
                d.rod(gold,main.xyz(u+sign*.127,z,.061),main.xyz(u+sign*.127,z,.203),.025,8,'door')
            d.rod(gold,main.xyz(u+sign*.127,2.86,.203),main.xyz(u+sign*.127,3.63,.203),.031,10,'door')
    main.block(stone,mid,.204,7.49,9.76,.415,.17)
    main.block(ash,mid,.138,7.66,9.57,.29,.118)
    main.block(stone,mid,.181,8.556,9.51,.37,.154)


@lru_cache(None)
def characters():
    font_path=subprocess.check_output(['fc-match','-f','%{file}','Source Han Sans CN:style=Bold'],text=True)
    # Sample finely enough to keep nearby strokes separate on the relief.
    return ImageFont.truetype(font_path,192)


@lru_cache(None)
def glyph(ch):
    # Contour the typeset character, preserving counters. No external textures.
    font=characters()
    half=font.size*2//3
    im=Image.new('L',(2*half,2*half))
    ImageDraw.Draw(im).text((half,half),ch,font=font,fill=255,anchor='mm')
    contours,hierarchy=cv2.findContours((np.asarray(im)>126).astype('uint8'),cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
    rings=[]
    for path in contours:
        p=cv2.approxPolyDP(path,2.7,True)[:,0,:]
        if len(p)>=3:
            rings.append(shp.Polygon(p).buffer(0))
    shape=rings[0]
    for other in rings[1:]:
        shape=shape.symmetric_difference(other)
    triangles=shp.constrained_delaunay_triangles(shape)
    x0,y0,x1,y1=shape.bounds
    return [[((x-(x0+x1)/2)/font.size,((y0+y1)/2-y)/font.size)
             for x,y in shp.orient_polygons(tri,exterior_cw=True).exterior.coords[:3]]
            for tri in triangles.geoms]


def lettering(msg, m, x, y, z, size, angle=0, *, face=glyph, relief=.003):
    c,s = cos(angle),sin(angle)
    dx,dy = size*c,size*s
    for i,ch in enumerate(msg):
        if ch==' ':
            continue
        center = i-(len(msg)-1)/2
        points, faces = _indexed(face(ch))
        vertices = [en(x+(center+u)*dx-s*r,y+(center+u)*dy+c*r,z+size*v)
                    for r in (0,relief) for u,v in points]
        d.solid(m,vertices,faces,'type')


def indoor_shell():
    xl,xr=axis-15.97,axis+15.97
    depth=16.18
    plan=[main.p(horizontal(main,xl)),main.p(horizontal(main,xr)),(xr,depth),(xl,depth)]
    loop=[en(*p,0)[:2] for p in plan]
    d.poly('inlay',marble,loop,z=floor)
    d.poly('floor',None,loop,z=floor,role='walkable')
    d.face(plaster, [en(*p,ceiling) for p in reversed(plan)], 'lid')
    box(plaster,axis,depth+.096,floor,32.05,.192,ceiling-floor)
    barrier((xl,depth),(xr,depth),floor)
    for sign in (-1,1):
        x=axis+sign*15.88
        y0=main.p(horizontal(main,x))[1]+.009
        box(plaster,x,(depth+y0)/2,floor,.18,depth-y0,ceiling-floor)
        barrier((x,y0),(x,depth),floor)
        # Broad lighting windows behind the desks; paired transoms and stools.
        for i in range(4):
            y=4.22+3.28*i
            box(sky,x-sign*.116,y,2.91,.058,2.78,2.97)
            for j in (-1.39,-.46,.46,1.39):
                box(wall,x-sign*.16,y+j,2.88,.132,.068,3.035)
            for z in (2.82,5.17,5.88):
                box(stone,x-sign*.18,y,z,.203,2.87,.089)
            box(marble,x-sign*.204,y,2.74,.315,3.03,.08)
            for u in (7.97,11,14.13):
                xx=axis+sign*u
                box(tin,xx,y,6.84,.346,1.85,.15)
                box(lamp,xx,y,6.807,.296,1.78,.033)
        # The inside and outside reveals share the corrected window stations.
        for u in (7.4225,12.8275):
            xx=horizontal(main,axis+sign*u)
            w=3.275
            main.block(sky,xx,-.038,2.44,w,.048,3.29)
            for t in (-.5,0,.5):
                main.block(stone,xx+t*w,-.09,2.402,.065,.074,3.36)
            for z in (2.4,4.84,5.75):
                main.block(wall,xx,-.116,z,w+.13,.081,.081)
        # Side partitions leave a 2.05 m opening clear from the hall.
        x=axis+sign*6.17
        start=main.p(horizontal(main,x))[1]+.009
        for y0,y1 in ((start,4.07),(6.27,depth)):
            y=(y0+y1)/2
            box(plaster,x,y,floor,.21,y1-y0,ceiling-floor)
            barrier((x,y0),(x,y1),floor)
            for z,h,w,m in ((floor+.005,.175,.285,bronze),(2.29,.84,.239,wood),(3.13,.092,.281,bronze)):
                box(m,x,y,z,w,y1-y0-.025,h)
            for j in range(1,round(y1-y0)+1):
                yy=y0+(y1-y0)*(j-.5)/round(y1-y0)
                box(lightwood,x-sign*.126,yy,2.325,.014,.031,.771)
        box(plaster,x,5.17,5.176,.21,2.2,1.814)
        for y in (4.07,6.27):
            box(bronze,x,y,floor+.015,.328,.142,2.915)
        box(bronze,x,5.17,5.04,.349,2.35,.136)
        box(wood,x-sign*.148,5.17,5.34,.091,1.77,.576)
        lettering('教 室' if sign>0 else '阅览室',gold,x-sign*.199,5.17,5.63,.364,-sign*pi/2,relief=.0055)
        for i,(year,msg) in enumerate((('1904','创办学堂'),('1907','迁入南开洼'),('1919','创设大学部'),('1997','翔宇楼落成'))):
            y=7.65+2.377*i
            box(bronze,x-sign*.148,y,3.65,.086,1.84,1.83)
            box(marble,x-sign*.2,y,3.73,.038,1.68,1.67)
            lettering(year,plum,x-sign*.222,y,4.87,.321,-sign*pi/2)
            lettering(msg,wood,x-sign*.222,y,4.275,.246,-sign*pi/2)
            box(gold,x-sign*.223,y,4.578,.018,1.24,.027)


def hall():
    for sign in (-1,1):
        for dx,w,m in ((3.67,.153,bronze),(3.51,.044,gold),(5.57,.29,wood)):
            x=axis+sign*dx
            y0=main.p(horizontal(main,x))[1]+.09
            box(m,x,(y0+16)/2,floor,w,16-y0,.009)
        x=axis+sign*4.64
        for y in (3.43,8.81,14.35):
            foot=disk(bronze,x,y,floor,.49,.215,16)
            d.contact(foot,'fx-inlay',[en(x,y,floor)])
            for z,radius,h,m in ((2.325,.42,.09,gold),(2.415,.362,.06,wood),(2.475,.319,3.963,marble),
                                 (6.438,.36,.089,gold),(6.527,.419,.188,plaster),(6.715,.482,.275,stone)):
                disk(m,x,y,z,radius,h,16)
            for side in (-1,1):
                barrier((x+side*.33,y-.33),(x+side*.33,y+.33),floor)
                barrier((x-.33,y+side*.33),(x+.33,y+side*.33),floor)
        for dx in (4.64,3.17):
            x=axis+sign*dx
            start=main.p(horizontal(main,x))[1]
            box(bronze,x,(start+16.18)/2,6.766,.181,16.154-start,.237)
    for y in (3.43,6.16,8.81,11.58,14.35,15.94):
        box(wood,axis,y,6.814,12.12,.143,.201)
    for y in (2.83,4.78,7.47,10.18,12.96,15.16):
        for dx in (-3.87,0,3.87):
            radius=.284 if dx else .563
            disk(bronze,axis+dx,y,6.72,radius+.053,.27,12)
            disk(lamp,axis+dx,y,6.672,radius,.048,12)
    for i,(radius,m) in enumerate(((2.36,bronze),(2.261,gold),(2.169,plum),(1.96,marble))):
        d.face(m,[en(axis+radius*cos(j*pi/4+pi/8),8.81+radius*sin(j*pi/4+pi/8),floor+.007+i*.004)
                  for j in range(8)],'mosaic')
    for i in range(8):
        arc=i*pi/4
        d.face(wood,[en(axis+r*cos(arc+off),8.81+r*sin(arc+off),floor+.023)
                     for r,off in ((.452,-.219),(1.72,0),(.452,.219),(.25,0))],'mosaic')
    # A purpose-made modelled relief in a walnut and brass frame, not a mural or scan.
    for y,w,h,m in ((16.10,7.66,4.09,bronze),(15.983,7.49,3.955,gold),(15.88,7.31,3.84,wood),(15.8,7.14,3.66,plum)):
        box(m,axis,y,4.556-h/2,w,.146,h)
    for sign in (-1,1):
        x=axis+sign*4.66
        box(wood,x,16.016,2.53,.955,.328,4.064)
        for dx in (-.396,.396):
            box(gold,x+dx,15.833,2.651,.022,.034,3.826)
        for j,ch in enumerate('允公允能' if sign>0 else '日新月异'):
            lettering(ch,gold,x,15.839,5.874-j*.882,.691,face=brush,relief=.013)
    for z,w,m in ((3.039,6.45,gold),(3.158,6.05,lightwood),(3.263,5.73,marble)):
        box(m,axis,15.664,z,w,.163,.084)
    for sign in (-1,1):
        for i in range(3):
            x=axis+sign*(1.221+.64*i)
            box(lightwood,x,15.682,3.347,.592,.148,1.37)
            for z in (3.52,4.125):
                for dx in (-.119,.119):
                    box(plum,x+dx,15.594,z,.174,.038,.411)
        box(marble,axis+sign*1.87,15.663,4.717,2.124,.198,.137)
        for dx in (.49,.817):
            x=axis+sign*dx
            box(gold,x,15.55,3.347,.145,.367,1.765)
            box(marble,x,15.533,5.112,.22,.392,.117)
    box(lightwood,axis,15.668,3.334,1.84,.151,1.995)
    box(marble,axis,15.506,5.229,2.156,.454,.15)
    box(gold,axis,15.49,5.379,2.342,.498,.098)
    lettering('南 开',gold,axis,15.58,4.701,.325,face=brush,relief=.0125)
    box(bronze,axis,15.543,3.347,.643,.172,.992)
    lettering('1904',marble,axis,15.713,5.921,.454,relief=.014)


def classroom():
    mid=axis+11
    box(wood,mid,14.976,floor,8.73,2.25,.21)
    box(lightwood,mid,14.976,2.32,8.76,2.275,.052)
    d.box('dais',None,(8.76,2.275,.262),en(mid,14.976,floor),az,role='walkable')
    box(bronze,mid,16.056,2.916,7.44,.235,2.495)
    box(chalk,mid,15.902,2.993,7.25,.073,2.33)
    box(ash,mid,15.786,2.966,7.36,.288,.061)
    for i in range(4):
        box(plaster,mid+1.8+i*.137,15.754,3.027,.094,.03,.026,.18)
    lettering('允公允能  日新月异',plum,mid,16.166,6.032,.516,face=brush,relief=.014)
    lettering('渤海之滨  白河之津',plaster,mid,15.8625,4.66,.395,face=brush)
    lettering('巍巍我南开精神',plaster,mid,15.8625,3.862,.397,face=brush)
    box(wood,mid,14.57,2.372,1.634,.761,.957)
    box(lightwood,mid,14.57,3.329,1.818,.854,.089)
    box(bronze,mid,14.172,2.504,1.307,.05,.68)
    box(wood,mid,14.14,2.569,1.19,.031,.553)
    barrier((mid-.91,14.12),(mid+.91,14.12),floor,1.31)
    for col,dx in enumerate((-3.404,-2.319,-.537,.537,2.319,3.404)):
        x=mid+dx
        for row in range(7):
            y=7.043+row*1.034
            box(lightwood,x,y,2.842,.793,.532,.062)
            box(iron,x,y,2.677,.686,.447,.165)
            box(wood,x,y-.445,2.548,.465,.375,.063)
            box(lightwood,x,y-.63,2.815,.455,.06,.193)
            for sign in (-1,1):
                for offset,dy,h in ((.302,.162,.567),(.302,-.16,.567),(.18,-.603,.774),(.18,-.32,.438)):
                    box(iron,x+sign*offset,y+dy,floor,.038,.038,h)
            if (row+col*2)%4==0:
                box(plaster,x-.064,y,2.904,.297,.211,.03,.139)
                box(plum,x-.064,y,2.934,.303,.221,.006,.139)
        for offset in (-.401,.401):
            barrier((x+offset,6.35),(x+offset,13.54),floor,1.1)
        for y in (6.35,13.54):
            barrier((x-.401,y),(x+.401,y),floor,1.1)


def library():
    mid=axis-11
    colors=(slate,wood,plum,marble,chalk,brick,lightwood)
    for i in range(3):
        x=mid+(i-1)*2.62
        box(wood,x,15.929,floor,2.586,.497,3.487)
        box(bronze,x,15.82,5.597,2.613,.72,.108)
        for dx in (-1.221,1.221):
            box(bronze,x+dx,15.631,floor+.016,.108,.402,3.463)
        for k in range(6):
            z=2.288+k*.521
            box(lightwood,x,15.574,z,2.347,.351,.05)
            for j in range(19):
                xx=x+(j-9)*.119
                h=.286+.035*((j*7+k*3+i)%5)
                m=colors[(j*j+k+j//4+i)%len(colors)]
                box(m,xx,15.524,z+.05,.107,.279,h)
                if j%3==0:
                    box(gold,xx,15.38,z+h-.03,.097,.011,.013)
        barrier((x-1.31,15.35),(x+1.31,15.35),floor)
    lettering('校 史 阅 览 室',wood,mid,16.17,6.282,.381,relief=.01)
    for row,y in enumerate((4.13,8.35,12.714)):
        for x in (mid-2.16,mid+2.16):
            box(lightwood,x,y,2.855,1.357,2.451,.087)
            for sign in (-1,1):
                box(wood,x,y+sign*1.052,floor,1.16,.118,.745)
                for dy in (-.61,.61):
                    box(bronze,x+sign*.881,y+dy,2.543,.453,.426,.061)
                    box(wood,x+sign*1.067,y+dy,floor,.067,.429,.893)
                    box(wood,x+sign*.702,y+dy,floor,.073,.421,.433)
                yy=y+sign*.691
                disk(gold,x,yy,2.942,.118,.038)
                disk(gold,x,yy,2.98,.018,.346,8)
                rod(chalk,(x,yy-.191,3.338),(x,yy+.191,3.338),.098,12)
                box(lamp,x,yy,3.24,.109,.32,.018)
                if sign>0 or row==1:
                    for s in (-1,1):
                        box(plaster,x+.389+s*.078,yy,2.942,.143,.229,.015)
                barrier((x+sign*1.12,y-1.24),(x+sign*1.12,y+1.24),floor,1.12)
                barrier((x-1.12,y+sign*1.24),(x+1.12,y+sign*1.24),floor,1.12)


def courts():
    for x in (-22.64,23.44):
        for y in (22.65,32.27):
            box(granite,x,y,.002,8.84,5.352,.258,group='garden')
            box(leaf,x,y,.26,8.54,5.052,.184,group='garden')
            # The planting schedule supplies the trees and border shrubs in both courts.
            for sign in (-1,1):
                barrier((x+sign*4.42,y-2.676),(x+sign*4.42,y+2.676),0,3)
                barrier((x-4.42,y+sign*2.676),(x+4.42,y+sign*2.676),0,3)
        for sign in (-1,1):
            box(ash,x+sign*5.775,27.49,.008,.192,22.49,.01,group='garden')


def cameras():
    views=[]
    for key,label,x,y,h,tx,ty,tz,fov in (
        ('xiangyu-stone',' · 柱身与门券',axis-6.62,-1.36,3.78,axis-3.08,.84,4.48,88),
        ('xiangyu-porch',' · 柱础与浮雕',axis+1.08,-6.14,2.04,axis+4.42,-.4,5.51,75),
        ('xiangyu-south',' · 南穿廊',(left+south_edge)/2,1.72,1.67,(left+south_edge)/2,17,2.22,77),
        ('xiangyu-north',' · 北穿廊',(right+north_edge)/2,4.87,1.67,(right+north_edge)/2,17,2.22,77),
        ('hall','中厅',axis,3.82,3.81,axis,13,4.04,79),
        ('classroom','教室',axis+9.38,4.29,3.94,axis+11,14.72,3.966,76),
        ('reading','阅览室',axis-11.11,5.84,3.94,axis-11,14.4,3.751,82)):
        views.append(dict(id=key,asset_id=d.id,name='翔宇楼'+label+' · 推定',eye=en(x,y,h),target=en(tx,ty,tz),fov=fov))
    folder=Path('.build/revision')
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'Portico-views.json').write_text(json.dumps(views,ensure_ascii=False,indent=2)+'\n')


if __name__=='__main__':
    square_front()
    envelope()
    plant()
    galleries()
    front_trim()
    fit_caption()
    entrance()
    indoor_shell()
    hall()
    classroom()
    library()
    courts()
    d.mesh('barriers',None,barriers,edges,role='collision')
    d.save()
    cameras()
