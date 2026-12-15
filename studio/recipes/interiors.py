"""Independent interior interpretations; axes are room right, forward and up, in metres."""
import argparse
import json
from math import atan2, cos, hypot, pi, sin, tau
from pathlib import Path

import cv2
import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont

from campus_studio.detail import Detail


VIEWS = []
SIDES = (-1, 1)
BOLING = (-8.098895, 61.520290, -.255)
FANSUN = (-37.876325, -18.157975, -.085)
GYM = (-72.402987, -171.942103, -.085)
PRIOR = '参照 archive/retired-model-20261214T125448Z/north.py 的 hall、classroom 所用木饰线脚、金属构架、铺地及家具分解方法；房间定位、尺度、陈设与机位均为推定，非实测平面。'


def spread(count, span):
    return [(i / (count - 1) - .5) * span for i in range(count)]


def translate(anchor, x, y):
    ox, oy, a = anchor
    return ox + x * cos(a) - y * sin(a), oy + x * sin(a) + y * cos(a)


class Frame:
    def __init__(self, d, anchor, floor):
        self.d, self.anchor, self.floor = d, anchor, floor

    def p(self, x, y, z):
        return *translate(self.anchor, x, y), self.floor + z

    def at(self, x, y, angle=0, z=0):
        return Frame(self.d, (*translate(self.anchor, x, y), self.anchor[2] + angle), self.floor + z)

    def b(self, mat, x, y, z, w, l, h, group='joinery', angle=0):
        return self.d.block(mat, self.p(x, y, z), (w, l, h), self.anchor[2] + angle, group)

    def r(self, mat, start, end, radius, n=8, group='fittings'):
        self.d.rod(mat, self.p(*start), self.p(*end), radius, n, group)

    def disc(self, mat, x, y, z, radius, h, n=16, group='fittings'):
        self.r(mat, (x, y, z), (x, y, z + h), radius, n, group)

    def face(self, mat, points, group='inlay'):
        self.d.face(mat, [self.p(*p) for p in points], group)

    def tile(self, mat, x, y, z, width, depth, group='inlay'):
        a, b = width/2, depth/2
        self.face(mat, [(x-a,y-b,z),(x+a,y-b,z),(x+a,y+b,z),(x-a,y+b,z)], group)
 
    def strip(self, mat, a, b, z, width, h=.004, group='inlay'):
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.b(mat, (a[0]+b[0])/2, (a[1]+b[1])/2, z, hypot(dx, dy), width, h, group, atan2(dy, dx))

    def ring(self, mat, x, y, z, radius, width, n=48, start=0, sweep=tau, group='inlay'):
        def pair(t):
            return [(x+r*cos(t), y+r*sin(t), z) for r in (radius-width, radius)]
        a = pair(start)
        for i in range(1, n+1):
            b = pair(start + sweep * i / n)
            self.face(mat, [a[0], a[1], b[1], b[0]], group)
            a = b

    def view(self, key, name, eye, target, fov):
        VIEWS.append(dict(id=key, asset_id=self.d.id, name=name+' · 推定',
                          eye=[round(a, 5) for a in self.p(*eye)],
                          target=[round(a, 5) for a in self.p(*target)], fov=fov))


class Room(Frame):
    def __init__(self, asset_id, note, anchor, x, y, floor, width, depth, height, turn=0):
        super().__init__(Detail(asset_id, note+PRIOR), (*translate(anchor, x, y), anchor[2]+turn), floor)
        self.x, self.y, self.h = width/2, depth/2, height
        self.front = self.at(0, self.y)
        self.back = self.at(0, -self.y, pi)
        self.sides = [self.at(i*self.x, 0, -i*pi/2) for i in SIDES]
        self.white = self.d.mat('ivory', 'f5f1e8', '象牙白抹灰与搪瓷')
        self.cream = self.d.mat('stone', 'ddcfb7', '暖灰石材', .42)
        self.dark = self.d.mat('oxide', '302b2c', '深色包边及五金', .48, .25)
        self.light = self.d.mat('milk', 'fffade', '暖白乳光灯罩', .26)
        self.pane = self.d.mat('daylight', 'c9dce2', '柔光玻璃内衬', .22)
        self.steel = self.d.mat('steel', '9faeb2', '拉丝金属', .35, .58)

    def historic(self):
        self.wood = self.d.mat('oak', '71442e', '胡桃色木作', .4)
        self.ebony = self.d.mat('ebony', '442822', '深褐木饰', .39)
        self.gold = self.d.mat('brass', 'd6ad62', '暖黄铜', .33, .52)
        self.red = self.d.mat('velour', '9e202f', '绛红丝绒', .88)
        self.glass = self.d.mat('crystal', 'b0dddf', '展柜玻璃', .16, 0, .19)

    def finish(self, floor, wall, base, top=True, deck=True):
        # All surfaces face inward from the clear dimensions; external façades stay untouched.
        if deck:
            self.b(floor, 0, 0, -.09, 2*self.x, 2*self.y, .09, 'deck')
        if top:
            self.b(self.white, 0, 0, self.h, 2*self.x, 2*self.y, .085, 'soffit')
        for w, half in [(self.front, self.x), (self.back, self.x), *((s, self.y) for s in self.sides)]:
            w.b(wall, 0, .04, 0, 2*half, .08, self.h, 'lining')
            w.b(base, 0, -.017, .006, 2*half-.068, .034, .131, 'skirting')
            if top:
                w.b(self.white, 0, -.04, self.h-.11, 2*half-.16, .08, .11, 'cove')

    def boards(self, cols, colors):
        mats = [self.d.mat('plank-'+str(i), c, '错缝木条地面', .32) for i,c in enumerate(colors)]
        step = self.x*2/cols
        for i in range(cols):
            y0 = -self.y
            for j in range(1+int(self.y/1.4)+2):
                y = min(self.y, -self.y+1.3+(i*7%13)*.16+2.8*j)
                self.tile(mats[(i*11+j*17+i*j)%len(mats)], (i+.5)*step-self.x, (y+y0)/2, .004,
                          step-.003, y-y0-.003, 'planking')
                if y == self.y:
                    break
                y0 = y

    def window(self, w, u, sill, width, height, frame, nx=3, ny=2, arch=False, pane=None):
        r = width/2
        z = sill+height
        pane = pane or self.pane
        w.face(pane, [(u-r,-.049,sill),(u+r,-.049,sill),(u+r,-.049,z),(u-r,-.049,z)], 'diffuser')
        for j in range(nx+1):
            w.b(frame, u-r+width*j/nx, -.062, sill, .062 if j in (0,nx) else .028, .076, height, 'mullion')
        for j in range(ny+1):
            w.b(frame, u, -.069, sill+j*height/ny-.023, width+.075, .084, .046, 'sash')
        if sill > .2:
            w.b(frame, u, -.082, sill-.084, width+.13, .164, .058, 'sash')
        if arch:
            origin = (u, -.038, z)
            for i in range(20):
                def pt(j, y):
                    return (u+r*cos(j*pi/20), y, z+r*sin(j*pi/20))
                w.face(pane, [origin, pt(i,-.038), pt(i+1,-.038)], 'fanlight')
                w.r(frame, pt(i,-.065), pt(i+1,-.065), .038, 6, 'arch')
                if i and i % 4 == 0:
                    w.r(frame, (u,-.066,z), pt(i,-.066), .018, 6, 'arch')

    def door(self, w, u, width, h, frame, arch=False):
        self.window(w,u,.16,width,h-.16,frame,4,2,arch)
        w.b(frame, u,-.126,.01,width+.068,.075,.72,'door')
        for i in SIDES:
            w.b(frame, u+i*.039,-.125,.73,.058,.065,h-.705,'door')
            w.b(self.steel,u+i*.108,-.135,.88,.03,.098,.32,'door')

    def lamps(self, xs, ys, drop=.07, radius=.12):
        for x in xs:
            for y in ys:
                h = self.h-drop
                self.disc(self.dark,x,y,h,.019,drop,8,'drop')
                self.disc(self.cream,x,y,h-.065,radius+.025,.068,16,'lantern')
                self.disc(self.light,x,y,h-.08,radius,.015,16,'lantern')

    def track(self, xs, n):
        for x in xs:
            self.b(self.dark,x,0,self.h-.056,.048,2*self.y-.5,.056,'track')
            for j,y in enumerate(spread(n,2*self.y-1.4)):
                dx = (.16 if x>0 else -.16) * (1 if j%3 else -.4)
                self.r(self.dark,(x,y,self.h-.04),(x+dx,y,self.h-.28),.068,10,'track')
                self.r(self.light,(x+dx,y,self.h-.28),(x+dx*1.05,y,self.h-.292),.055,10,'track')

    def panel(self,w,u,z,width,height,variant=0):
        # Recessed mounts, monochrome miniature façades and archive sheets, no invented text.
        w.b(self.wood,u,-.052,z,width,.103,height,'mount')
        w.b(self.light,u,-.109,z+.05,width-.1,.018,height-.1,'mount')
        w.b(self.ebony,u,-.122,z+height*.83,width*.67,.009,height*.048,'frieze')
        shade = (self.cream,self.steel,self.cream)[variant%3]
        w.b(shade,u,-.123,z+height*.40,width*.8,.008,height*.35,'plate')
        w.b(self.wood,u,-.131,z+height*.43,width*.68,.009,height*.15,'relief')
        w.b(self.ebony,u,-.139,z+height*.58,width*.73,.012,height*.021,'relief')
        for j in spread(5+2*(variant%2),width*.58):
            w.b(self.light,u+j,-.139,z+height*.47,width*.045,.006,height*.07,'relief')
        w.face(self.wood,[(u-width*.19,-.142,z+height*.60),(u+width*.19,-.142,z+height*.60),
                          (u,-.142,z+height*.69)],'relief')
        for i in SIDES:
            w.b(self.cream,u+width*i*.207,-.125,z+height*.115,width*.36,.012,height*.235,'mat')
            for j in range(5):
                w.b(self.wood,u+width*(i*.207-.115+j*.058),-.134,z+height*(.14+.02*(j%2)),
                    .009,.006,height*(.18-.02*(j%2)),'ruling')

    def vitrine(self,w,x,y,width):
        w.b(self.ebony,x,y,0,width-.12,.62,.1,'case')
        w.b(self.cream,x,y,.1,width,.72,.70,'case')
        w.b(self.wood,x,y,.8,width+.035,.755,.058,'case')
        w.b(self.glass,x,y,1.17,width,.72,.018,'glazing')
        for i in SIDES:
            w.b(self.glass,x+i*(width-.014)/2,y,.858,.014,.683,.312,'glazing')
            w.b(self.glass,x,y+.353*i,.858,width-.037,.014,.312,'glazing')
            for j in SIDES:
                w.b(self.gold,x+i*(width/2-.01),y+j*.35,.858,.017,.017,.312,'case')
        for j,u in enumerate(spread(round(width/.46),width-.47)):
            w.b(self.red if j%2 else self.wood,x+u,y,.858,.34,.45,.032,'folio',j*.025)
            w.b(self.light,x+u,y,.89,.31,.42,.01,'folio',j*.025)
            w.b(self.cream,x+u+.097,y+.075,.9,.053,.19,.004,'folio')


def effigy(w,mat,standing):
    # Neutral display sculptures: tapered sleeves and garment, blank oval face, no portrait texture.
    def loft(rings):
        vs,fs = [],[]
        n = 16
        for k,(z,rx,ry,cy) in enumerate(rings):
            for j in range(n):
                a = tau*j/n
                vs.append((rx*cos(a),cy+ry*sin(a),z))
                if k:
                    p = (k-1)*n+j
                    q = (k-1)*n+(j+1)%n
                    fs.append((p,q,q+n,p+n))
        fs.extend([list(reversed(range(n))),list(range(len(vs)-n,len(vs)))])
        w.d.solid(mat,[w.p(*v) for v in vs],fs,'sculpture')
    if standing:
        loft([(.08,.225,.16,0),(.27,.234,.18,0),(.78,.17,.14,0),(1.07,.18,.135,0),(1.35,.25,.145,0),(1.43,.13,.104,0)])
        for i in SIDES:
            w.b(mat,i*.118,-.057,0,.136,.27,.1,'sculpture')
            w.r(mat,(i*.192,0,1.34),(i*.244,-.065,1.045),.078,12,'sculpture')
            w.r(mat,(i*.244,-.065,1.045),(i*.069,-.18,.966),.064,12,'sculpture')
        w.r(mat,(.1,-.195,.96),(-.09,-.19,.94),.049,12,'sculpture')
        h = 1.42
    else:
        loft([(.448,.15,.165,.03),(.57,.182,.185,.02),(.87,.176,.124,0),(.99,.227,.136,-.012),(1.057,.12,.09,-.012)])
        for i in SIDES:
            w.r(mat,(i*.115,0,.51),(i*.12,-.405,.47),.092,10,'sculpture')
            w.r(mat,(i*.12,-.405,.47),(i*.122,-.372,.075),.069,10,'sculpture')
            w.b(mat,i*.122,-.448,0,.12,.25,.08,'sculpture')
            w.r(mat,(i*.199,0,.972),(i*.221,-.12,.75),.062,12,'sculpture')
            w.r(mat,(i*.221,-.12,.75),(i*.1,-.43,.804),.051,12,'sculpture')
        h = 1.04
    loft([(h-.03,.064,.063,0),(h+.059,.062,.061,0),(h+.082,.076,.093,-.034),
          (h+.188,.116,.112,-.021),(h+.266,.101,.10,-.008),(h+.308,.061,.067,-.006),(h+.32,.025,.024,0)])


def museum():
    s = Room('north-museum','伯苓楼一层；据 north-visit2/3、north-yun5 分置镜廊、放射上亮与校史展墙；north-cns14 镜额按原照片从右至左分列，以 Noto Serif CJK TC Bold（OFL）替排绿色镜箴，非书法复刻。',
             BOLING,4.65,-21,.49,6.15,15,4.19)
    s.historic()
    s.finish(s.ebony,s.white,s.ebony)
    s.boards(35,['51342a','4a2d26','613d31'])
    s.door(s.back,0,2.24,2.46,s.ebony,True)
    s.door(s.front,0,1.94,2.54,s.ebony,True)
    for i,w in zip(SIDES,s.sides):
        s.window(w,-i*1.4,.97,2.32,1.72,s.ebony,5,3,True)
        s.door(w,i*4.8,1.73,2.54,s.ebony,True)
        s.b(s.wood,i*2.53,1.4,.45,.4,2.09,.078,'bench')
        for j in SIDES:
            for k in SIDES:
                s.b(s.ebony,i*2.53+j*.144,1.4+k*.903,0,.066,.069,.45,'bench')
        for j in range(2):
            s.panel(w,-i*(4.13+2.13*j),.57,2.01,2.72,j)
        s.vitrine(w,-i*5.21,-.58,4.04)
    mirror = s.d.mat('mirror','9babb2','整容镜银面',.12,.55)
    w = s.sides[0]
    w.b(s.ebony,-1.02,-.066,.17,1.68,.122,3.23,'mirror')
    w.b(s.gold,-1.02,-.137,.33,1.52,.024,2.15,'mirror')
    w.b(mirror,-1.02,-.154,.36,1.46,.014,2.09,'mirror')
    w.b(s.wood,-1.02,-.149,2.56,1.59,.043,.061,'mirror')
    plaque = s.d.mat('mahogany','5a2823','整容镜额深红漆木',.34)
    enamel = s.d.mat('enamel','70bb88','镜箴绿色填漆',.38)
    w.b(plaque,-1.02,-.146,2.621,1.68,.038,.779,'mirror')
    # north-cns14: each pair of phrases occupies one column, from right to left.
    columns = [('面必淨','髮必理'),('衣必整','鈕必結'),('頭容正','肩容平'),('胸容寬','背容直'),
               ('氣象','勿傲'),('勿暴','勿怠'),('顏色','宜和'),('宜靜','宜莊')]
    font = ImageFont.truetype('/usr/share/fonts/noto-cjk/NotoSerifCJK-Bold.ttc',156,index=3)
    for x,phrases in zip(reversed(spread(8,1.382)),columns):
        for row,text in enumerate(phrases):
            for k,ch in enumerate(text):
                letter(w,enamel,font,ch,x-1.02,-.169,3.306-row*.365-k*.102,.000605)
    w.view('mirror','伯苓楼 · 整容镜镜箴',(-1.02,-2.48,2.23),(-1.02,-.165,2.978),49)
    s.panel(s.sides[1],.99,.64,1.7,2.3)
    # Transverse half-round moulding on flanking pilasters.
    for i in SIDES:
        s.b(s.ebony,i*2.85,2.84,0,.39,.22,2.14,'portal')
        s.b(s.wood,i*2.79,2.84,2.03,.55,.35,.18,'portal')
    for off in (-.105,.105):
        for j in range(32):
            def pt(k):
                return 2.79*cos(k*pi/32),2.84+off,2.16+1.77*sin(k*pi/32)
            s.r(s.ebony,pt(j),pt(j+1),.058,8,'portal')
    s.track([-.85,.85],7)
    s.view('museum','伯苓楼 · 校史镜廊',(1.07,-3.1,1.58),(-.6,1.68,1.65),91)
    s.view('gallery','伯苓楼 · 校史展柜',(-1.43,2.05,1.56),(2.18,5.29,1.56),79)
    s.d.save()


def classroom():
    s = Room('north-east-room','北起第二间放入伯苓楼二层东侧；north-cnr2、north-yun4、north-visit4 所见半圆窗、桌凳及文献柜。展像仅作无肖像特征的体量。',
             BOLING,4.65,-11.86,5.07,7.65,9.5,4.12)
    s.historic()
    s.finish(s.ebony,s.white,s.ebony)
    s.boards(45,['412b26','54362e','422725'])
    for i in SIDES:
        w = s.sides[(i+1)//2]
        for j,u in enumerate(spread(5,7.35)):
            if i < 0 and j == 0:
                s.door(w,u,1.36,2.47,s.ebony,True)
                continue
            s.window(w,u,.92,1.22,1.84,s.ebony,3,4,True)
            if i > 0:
                for k in range(15):
                    w.b(s.ebony,u,-.137,1+k*.114,1.21,.052,.066,'shutter')
    s.front.b(s.light,0,-.078,.55,7.06,.154,3.04,'archive')
    for j,u in enumerate(spread(10,6.21)):
        for k in range(5):
            z = .62+k*.577
            s.front.b(s.pane,u,-.17,z,.65,.044,.552,'archive')
            s.front.b(s.cream if (j+k)%4 else s.white,u,-.195,z+.04,.37,.012,.466,'leaf')
            for a in range(5):
                s.front.b(s.steel,u+(a-2)*.054,-.205,z+.113+.018*((j+k+a)%4),.014,.007,.312,'ruling')
    for x in (-2.35,-.82,.82,2.35):
        for k in range(5):
            y=-2.59+1.19*k
            s.b(s.wood,x,y,.744,1.14,.53,.047,'desktop')
            s.b(s.ebony,x,y,.564,1.047,.474,.18,'drawer')
            s.b(s.wood,x,y+.5,.397,.957,.29,.051,'bench')
            for i in SIDES:
                for j in SIDES:
                    s.b(s.ebony,x+i*.46,y+j*.19,0,.065,.064,.564,'trestle')
                s.b(s.ebony,x+i*.387,y+.5,.001,.075,.225,.396,'bench')
                s.b(s.wood,x+i*.455,y,.136,.079,.425,.062,'trestle')
            s.b(s.ebony,x,y+.5,.164,.78,.045,.062,'bench')
    effigy(s.at(.82,-2.09),s.white,False)
    path = [(-.029,-1.56),(-.029,-2.44),(-.029,-3.29),(.811,-3.29),(1.65,-3.29),(1.65,-2.44),(1.65,-1.56)]
    for j,(x,y) in enumerate(path):
        for z,r,h in [(0,.131,.04),(.04,.034,.8),(.84,.069,.105)]:
            s.disc(s.gold,x,y,z,r,h)
        if j:
            u,v = path[j-1]
            def point(i):
                t = i/10
                return u+(x-u)*t,v+(y-v)*t,.84-.78*t*(1-t)
            for i in range(10):
                s.r(s.red,point(i),point(i+1),.022)
    s.lamps([0],[-3,0,3],.37,.235)
    for x in (-2.42,2.42):
        for y in (-2.6,2.6):
            s.b(s.light,x,y,4.034,.176,2.52,.086,'lights')
    s.view('east-room','伯苓楼 · 东四讲室',(-2.38,-4.03,1.68),(.65,-.14,1.35),89)
    s.d.save()


def yan_museum():
    s = Room('north-yan-museum','范孙楼首层；north-archives4/5 的白色立像、窗侧柜、黑轨道与折面展墙；立像非肖像复刻，省去展题。',
             FANSUN,14.29,-11.92,1.14,10.42,9.23,4.03)
    s.historic()
    s.finish(s.cream,s.white,s.wood)
    for i in SIDES:
        x=i*2.32
        s.window(s.front,x,.69,1.96,3.02,s.wood,3,3)
        s.front.b(s.ebony,x-i*1.059,-.11,.07,.191,.22,3.87,'reveal')
        s.vitrine(s,x,s.y-.61,2.07)
        w=s.sides[(i+1)//2]
        s.window(w,-i*2.85,.7,1.98,2.96,s.wood,3,3)
        s.vitrine(w,-i*2.85,-.6,2.24)
        for j in range(3):
            s.panel(w.at(i*(j*1.95-1.01),-.193,i*(1 if j%2 else -1)*.161),0,.195,1.935,3.34,j)
        s.panel(s.front,i*4.19,.23,1.44,3.38,1)
        s.panel(s.back,i*3,.24,2.86,3.41,1)
    s.door(s.back,0,1.96,2.82,s.wood)
    s.front.b(s.light,0,-.083,.21,2.37,.166,3.41,'niche')
    s.b(s.ebony,0,3.55,0,1.15,1.14,.12,'dais')
    s.b(s.white,0,3.55,.12,.91,.91,.44,'dais')
    s.b(s.dark,0,3.55,.56,1.01,.981,.069,'dais')
    effigy(s.at(0,3.55,z=.629),s.white,True)
    for i in SIDES:
        s.b(s.wood,i*3.21,0,.002,.059,8.9,.005,'border')
        s.b(s.gold,i*3.12,0,.002,.021,8.9,.005,'border')
    s.track([-3.35,-1.43,1.43,3.35],6)
    s.lamps([0],[-3,0,3],.05,.143)
    s.view('yan-museum','范孙楼 · 严范孙纪念馆',(-1.24,-3.45,1.58),(.31,3.03,1.72),84)
    s.d.save()


def library():
    s = Room('north-library','仅为 history-12 历史书库场景，借范孙楼二层南段内空展示，不代表现址或现存用途；木框高柜、函套与玻璃分格。',
             FANSUN,12,-33.71,5.53,9.96,9.54,3.81)
    s.historic()
    slate=s.d.mat('slate','858789','旧书库灰地坪')
    blue=s.d.mat('indigo','344561','靛蓝函套')
    s.finish(slate,s.white,s.ebony)
    s.door(s.back,0,1.72,2.53,s.wood)
    for u in (-2.97,0,2.97):
        s.window(s.front,u,.98,1.64,2.24,s.wood)
    for i in SIDES:
        for a in (1.21,3.69):
            w=s.at(i*a,.25,-i*pi/2)
            w.b(s.ebony,0,.31,0,6.81,.65,.21,'plinth')
            w.b(s.wood,0,.65,.21,6.83,.06,2.57,'press')
            for k in range(7):
                w.b(s.wood,0,.31,.21+k*.421,6.81,.62,.043,'press')
            for j,x in enumerate(spread(10,6.732)):
                w.b(s.wood,x,.3,.213,.064,.63,2.568,'stile')
                if j==9:
                    continue
                x += .374
                for z in (.262,1.526):
                    w.b(s.glass,x,-.015,z,.674,.02,1.203,'glazing')
                    w.b(s.gold,x+.269,-.044,z+.517,.021,.042,.154,'handle')
                for k in range(6):
                    z=.253+k*.421
                    for m in SIDES:
                        y = .047+.012*((j+k+m)%4)
                        u=x+m*.159
                        h=.231+((j*11+k*5+m)%4)*.023
                        w.b(s.cream,u,y+.223,z,.281,.446,h,'pages')
                        w.b(blue if (k+j)%4 else s.ebony,u,y+.216,z+h,.303,.468,.033,'folio')
                        w.b(blue,u-.072,y-.005,z,.013,.012,h,'binding')
                        w.b(s.wood,u+.06,y-.005,z,.012,.012,h,'binding')
            w.b(s.wood,0,-.026,1.449,6.825,.093,.079,'stile')
            w.b(s.ebony,0,.29,2.78,6.93,.74,.092,'crown')
    for x in (-2.14,0,2.14):
        for y in (-2.82,0,2.82):
            s.b(s.steel,x,y,3.726,.71,1.26,.084,'lamp')
            for i in spread(5,.51):
                s.b(s.light,x+i,y,3.703,.09,1.18,.023,'lamp')
    s.view('library','范孙楼 · 历史古籍书库（非现状）',(-.46,-4.03,1.56),(.65,-.81,1.41),88)
    s.d.save()


def pleats(w, mat, x, y, z, width, h, count, amplitude):
    for i in range(2*count):
        x0=x-width/2+i*width/(2*count)
        x1=x0+width/(2*count)
        y0=y-amplitude*(i%2)
        y1=y-amplitude*(1-i%2)
        w.face(mat,[(x0,y0,z),(x1,y1,z),(x1,y1,z+h),(x0,y0,z+h)],'velvet')


def stage(s, front, width, rise, tall):
    timber=s.d.mat('maple','bb8354','台板与吸声板',.44)
    screen=s.d.mat('screen','d6d4c9','无内容投影幕')
    depth=s.y-front-.068
    half=width/2
    s.b(s.cream,0,front+depth/2,0,width,depth,rise-.075,'stage')
    s.b(s.wood,0,front+depth/2,rise-.075,width+.045,depth+.126,.075,'stage')
    for j in range(22):
        s.tile(timber,0,front+(j+.5)*depth/22,rise+.006,width-.02,depth/22-.006,'staves')
    for x in spread(5 if tall else 3,width*.55):
        w=width/(8 if tall else 5.2)
        s.b(s.ebony,x,front-.017,.1,w,.034,rise-.27,'vent')
        for i in spread(17,w-.08):
            s.b(s.wood,x+i,front-.042,.104,.034,.027,rise-.279,'vent')
    for i in SIDES:
        n=6 if tall else 3
        for j in range(n):
            s.b(timber,i*(half-.61),front-.063-.286*(n-j-.5),0,1.08,.285,rise*(j+1)/n,'stairs')
    head=8.55 if tall else 3.53
    y=front+1.18 if tall else front+.71
    open_half=half*.811
    for i in SIDES:
        end=s.x-open_half-.04
        s.b(s.white if tall else s.wood,i*(open_half+end/2),y,rise+.006,end,.38,s.h-rise-.006,'portal')
        reveal = .212 if tall else .236
        s.b(s.cream if tall else timber,i*(open_half+.073),y-reveal,rise+.007,.14,.092,head-rise-.007,'portal')
        pleats(s,s.red,i*(open_half-.28),y+.227,rise+.016,.73,head-rise,7,.116)
        s.b(s.dark,i*(open_half+.48),y-.438,rise+.01,.47,.478,1.63 if tall else 1.14,'speaker')
        for z in (.25,.69):
            x=i*(open_half+.48)
            s.r(s.ebony,(x,y-.69,rise+z),(x,y-.667,rise+z),.176,16,'speaker')
    s.b(s.white if tall else s.wood,0,y,head,2*open_half,.38,s.h-head,'portal')
    if tall:
        green=s.d.mat('velvet','1b493c','墨绿内帷',.94)
        pleats(s,green,0,s.y-.32,rise+.01,width,head-rise,98,.16)
        for i in SIDES:
            pleats(s,green,i*(open_half-1.22),y+1.5,rise+.01,1.91,head-rise,12,.153)
        pleats(s,s.red,0,y-.24,head-1.67,2*open_half,2.38,94,.143)
        s.b(s.white,0,y-.32,head+.71,2*open_half+.84,.416,.37,'portal')
    else:
        s.front.b(timber,0,-.08,rise,2*s.x,.16,s.h-rise-.11,'panelling')
        for i in SIDES:
            pleats(s,s.red,i*(open_half-.671),s.y-.34,rise+.01,.39,3.34,4,.088)
    sw=11.55 if tall else 4.96
    sh=sw*.51
    s.b(s.dark,0,s.y-.67,rise+.33,sw+.136,.136,sh+.136,'screen')
    s.b(screen,0,s.y-.75,rise+.398,sw,.044,sh,'screen')
    px=-sw*.48
    s.b(s.ebony,px,front+.6,rise+.007,.76,.48,.105,'lectern')
    s.b(timber,px,front+.6,rise+.112,.671,.418,.928,'lectern')
    s.b(s.wood,px,front+.6,rise+1.04,.828,.558,.082,'lectern')
    s.r(s.dark,(px,front+.49,rise+1.12),(px+.054,front+.732,rise+1.384),.014)
    for j in range(2):
        a=front-1.02*j-.366
        h=s.h-(1.97 if tall else .267)
        s.r(s.dark,(-open_half,a,h),(open_half,a,h),.053,10,'batten')
        for x in spread(4,1.91*open_half):
            s.disc(s.dark,x,a,h,.018,s.h-h,8,'batten')
        for x in spread(15 if tall else 9,open_half*1.88):
            s.r(s.dark,(x,a,h),(x,a+.15,h-.31),.105,10,'spot')
            s.r(s.light,(x,a+.15,h-.31),(x,a+.161,h-.333),.086,10,'spot')


def seats(s, material, xs, y, z, arc, covers=False, frame=None):
    for x in xs:
        a = atan2(2*x*arc,1)
        w = (frame or s).at(x,y+arc*x*x,a,z)
        w.b(s.dark,0,0,0,.19,.271,.417,'pedestal')
        w.b(material,0,0,.405,.486,.44,.116,'cushion')
        w.b(material,0,-.215,.318,.497,.107,.634,'backrest')
        if covers:
            w.b(s.white,0,-.215,.791,.51,.126,.187,'cover')
        for i in SIDES:
            w.b(s.wood,i*.253,-.014,.497,.042,.39,.135,'arm')


def auditorium():
    s=Room('north-auditorium','north-classroom1/11/12，翔宇楼西侧后楼一层内退，折线灯带、横向高窗、双吊杆、白巾座；无临时布景。',
           (-141.2747993,19.9604752,1.3290438),.5,45.8,1.82,10.64,20.6,4.29,-pi/2)
    s.historic()
    cloth=s.d.mat('cloth','743035','暗红软包座椅')
    carpet=s.d.mat('carpet','896858','棕色吸音地毯')
    s.finish(carpet,s.white,s.ebony)
    stage(s,6.15,9.91,.47,False)
    for w in s.sides:
        for x in (-4.1,3.67):
            s.window(w,x,2.46,5.73,.85,s.dark,6,1)
    s.window(s.back,0,2.54,5.5,.86,s.dark,7,1)
    for i in SIDES:
        s.door(s.back,i*4,1.47,2.25,s.ebony)
    for k in range(13):
        y=3.54-.975*k
        z=.05+k*.056
        s.b(carpet,0,y,0,10.54,.974,z,'terrace')
        xs=[i*(.29+j*.56+(1.026 if j>=5 else 0)) for i in SIDES for j in range(7)]
        seats(s,cloth,xs,y,z,0,True)
    for j in range(5):
        y=3.71-j*2.96
        for i in SIDES:
            s.strip(s.light,(3.11*i,y),(s.x*i,y+.75),4.208,.06,.038,'cove')
        s.b(s.light,0,y,4.208,6.23,.06,.038,'cove')
        s.b(s.cream,0,y,4.246,6.29,.11,.044,'cove')
        for i in SIDES:
            s.strip(s.cream,(3.11*i,y),(s.x*i,y+.75),4.246,.11,.044,'cove')
    s.lamps(spread(7,9),[2.43,1.59,-.49,-1.37,-3.45,-4.33,-6.41,-7.29,-9.37],.041,.066)
    for y in spread(10,1.81):
        s.b(s.dark,0,5.53+y,4.116,8.96,.082,.147,'baffle')
    s.view('auditorium','翔宇楼 · 一层报告厅',(2.17,-5.92,2.26),(0,5.38,1.84),72)
    s.d.save()


def ruiting():
    s=Room('north-ruiting-hall','瑞廷东入西台；north-opening10、north-space2/5/10/22、north-grad4 的弧排、中廊、楼座、环灯、红绿幕及木窗。座数是排布推定，不是容量。',
           (-66.295286,67.140346,-.27),19.8,-13.31,.2,24.7,36.7,11.97,pi/2)
    s.historic()
    mat=s.d.mat('seat','392a35','深色软座')
    carpet=s.d.mat('carpet','ac9b87','暖灰走道毯')
    panel=s.d.mat('panel','a36a42','暖棕声学板')
    s.finish(s.cream,s.white,s.wood)
    stage(s,10.88,22.21,.99,True)
    for side,w in zip(SIDES,s.sides):
        for u in spread(7,24.72):
            u += side*2.42
            s.window(w,u,.97,2.74,2.39,panel,4,3)
            w.b(panel,u,-.112,5.53,1.43,.18,5.29,'absorber')
            for i in spread(6,1.2):
                w.b(s.wood,u+i,-.214,5.59,.022,.031,5.16,'fluting')
            w.b(s.cream,u,-.044,.14,3.82,.088,.627,'wainscot')
            for i in spread(6,3.79):
                w.b(s.wood,u+i,-.102,.15,.018,.049,.6,'wainscot')
    for u in (-8.04,0,8.04):
        s.door(s.back,u,2.12,2.97,panel)
        s.window(s.back,u,8.37,2.46,1.64,panel)
    # Arc segments follow the chair banks. Separate flat landings for the cross aisle and balcony.
    for k in range(19):
        y=6.08-k*1.049-(1.46 if k>=9 else 0)
        z=.046*(k+1)
        depth=2.509 if k==8 else 1.049
        for j in range(-10,11):
            x=j*1.016
            s.b(carpet,x,y+.014*x*x-(depth-1.049)/2,0,1.015,depth-.002,z,'terrace')
        xs=[i*(.303+j*.585+(1.21 if j>=8 else 0)) for i in SIDES for j in range(15)]
        seats(s,mat,xs,y,z,.014)
    s.b(s.white,0,-13.495,4.62,24.66,9.71,.54,'gallery')
    s.b(s.wood,0,-8.615,5.05,24.67,.116,.119,'gallery')
    for i in SIDES:
        s.b(s.white,i*10.73,1.66,4.62,3.19,20.58,.54,'gallery')
        s.b(s.wood,i*9.12,1.71,5.05,.105,20.46,.119,'gallery')
        for y in (-8.96,-1.77,5.37,8.67):
            s.b(s.white,i*10.99,y,0,.424,.464,4.62,'column')
        for y in (-8.94,11.03):
            s.b(s.white,i*9.23,y,5.16,.481,.446,6.81,'column')
        for x in (9.85,10.55,11.25):
            w=s.at(i*x,1.01,i*pi/2)
            seats(s,mat,spread(26,17.25),0,5.16,0,frame=w)
    for k in range(7):
        y=-9.69-1.059*k
        h=.168*(k+1)
        s.b(carpet,0,y,5.16,23.69,1.057,h,'upper')
        seats(s,mat,[i*(.31+j*.591+(1.43 if j>=8 else 0)) for i in SIDES for j in range(16)],y,5.16+h,0)
    for w,width in [(s.at(0,-8.58),18.28),*( (s.at(i*9.11,1.67,i*pi/2),20.5) for i in SIDES)]:
        for x in spread(18,width-.26):
            w.disc(s.steel,x,0,5.16,.028,1.06)
        for h in (5.44,5.72,5.99,6.22):
            w.r(s.steel,(-width/2,0,h),(width/2,0,h),.033)
    for x in spread(5,20.0):
        for y in spread(7,30.0):
            if abs(x)<6 and abs(y)<6:
                continue
            w,d=2.27,2.255
            s.face(panel,[(x-w,y-d,11.795),(x-w,y+d,11.795),(x+w,y+d,11.795),(x+w,y-d,11.795)],'coffer')
            for u in spread(7,3.95):
                s.b(s.wood,x+u,y,11.77,.022,4.48,.025,'ribs')
    for x in spread(6,24.3):
        for y in (-12.47,12.47):
            s.b(s.white,x,y,11.55,.307,11.39,.39,'beam')
    for y in spread(8,35):
        if abs(y)>5:
            s.b(s.white,0,y,11.54,24.68,.29,.36,'beam')
    s.disc(panel,0,0,11.57,7.68,.39,8,'octagon')
    s.ring(s.white,0,0,11.55,7.69,.384,8,group='octagon')
    for j in range(48):
        t=tau*j/48
        s.strip(s.wood,(.5*cos(t),.5*sin(t)),(6.9*cos(t),6.9*sin(t)),11.505,.043,.061,'octagon')
    for j,r in enumerate((4.25,3.54,2.81,2.14,1.42,.76)):
        z=11.23-.206*j
        s.disc(s.wood,0,0,z,r,.32,64,'chandelier')
        s.ring(s.light,0,0,z-.005,r-.034,.193,64,group='chandelier')
        s.ring(s.gold,0,0,z-.006,r-.269,.058,64,group='chandelier')
    s.lamps([-10,10],spread(7,30),.481,.225)
    s.view('ruiting','瑞廷礼堂 · 楼座望台口',(-6.18,-9.04,7.03),(1.01,5.83,4.62),87)
    s.view('ruiting-stage','瑞廷礼堂 · 台口望观众厅',(3.02,11.49,2.73),(-1.25,-6.58,4.86),96)
    s.d.save()


def hoop(s,w,reach,practice):
    red,glass,paint=s.rim,s.glass,s.blue
    if practice:
        for i in SIDES:
            w.r(s.steel,(i*.55,0,4.64),(i*.49,-reach,3.64),.054)
            w.r(s.steel,(i*.55,0,3.43),(i*.49,-reach,3.45),.054)
    else:
        w.b(paint,0,-reach+3.53,0,1.16,2.12,.57,'base')
        w.b(paint,0,-reach+2.69,.57,.826,.545,1.44,'pad')
        for i in SIDES:
            w.r(paint,(i*.35,-reach+2.91,.48),(i*.29,-reach+.85,3.56),.118)
            w.r(paint,(i*.35,-reach+4.28,.54),(i*.29,-reach+1.73,3.56),.074)
            w.r(paint,(i*.29,-reach+1.91,3.56),(i*.29,-reach,3.56),.088)
            w.r(s.steel,(i*.29,-reach+1.39,3.56),(i*.68,-reach,3.05),.035)
    w.b(glass,0,-reach,2.91,1.8,.06,1.05,'backboard')
    for width,z,h in [(1.8,2.91,1.05),(.59,3.05,.45)]:
        for i in SIDES:
            w.b(s.white,i*width/2,-reach-.047,z,.042,.041,h,'backboard')
        for v in (z,z+h):
            w.b(s.white,0,-reach-.051,v-.021,width+.038,.047,.042,'backboard')
    w.b(red,0,-reach-.124,3.003,.116,.196,.053,'basket')
    def pt(t,z,r):
        return r*cos(t),-reach-.416+r*sin(t),z
    for i in range(20):
        t=tau*i/20
        w.r(red,pt(t,3.05,.229),pt(t+tau/20,3.05,.229),.013,8,'basket')
        w.r(s.white,pt(t,3.039,.226),pt(t+.32,2.669,.152),.004,6,'net')
    for k in range(1,5):
        w.ring(s.white,0,-reach-.416,3.039-k*.091,.229-k*.0185,.008,32,group='net')


def arena():
    s=Room('south-arena','按 2002 年功能计划作二层解释；south-international-06、south-champs-17/32、south-tigers-03 的弧顶斜撑、端窗、壁挂练习架及木地板多色标线。无赛事旗帜、商标或看台。',
           GYM,25.66,31.86,6.8,33.4,48.4,6.24)
    s.blue=s.d.mat('violet','553967','紫色场区与软垫',.42)
    s.glass=s.d.mat('acrylic','b2d7dc','透明篮板',.23,0,.32)
    s.rim=s.d.mat('hoop','d54e29','橙红漆钢圈',.34,.25)
    green=s.d.mat('green','26665c','深绿色副场线')
    roof=s.d.mat('aluminium','b1b2ad','弧顶灰色条板',.54,.13)
    wood=s.d.mat('oak','b99461','枫木地面底色')
    s.finish(wood,s.cream,s.dark,top=False)
    colors=[s.d.mat('stripe-'+str(i),c,'运动地板木纹分色',.32) for i,c in enumerate(('d9b67f','dbbb87','d1a66f','d9ad76'))]
    for j in range(150):
        x=s.x*((j+.5)/75-1)
        for k in range(6):
            s.tile(colors[(k*13+j*11+j*k)%4],x,(k-2.5)*s.y/3,.004,s.x/75-.002,s.y/3-.003,'maple')
    def outline(w,x,y,width,length,z,mat):
        for i in SIDES:
            w.tile(mat,x+i*width/2,y,z,.053,length-.053,'court')
            w.tile(mat,x,y+i*length/2,z,width+.053,.053,'court')
    outline(s,0,0,15,28,.012,s.white)
    s.tile(s.white,0,0,.012,14.947,.05,'court')
    s.disc(s.blue,0,0,.006,1.81,.003,64,'court')
    s.ring(s.white,0,0,.016,1.8,.05,64)
    s.ring(s.cream,0,0,.017,1.34,.097,8,pi/8)
    s.ring(s.white,0,0,.017,1.14,.038,8,pi/8)
    for i in SIDES:
        s.b(s.blue,0,i*11.1,.006,4.91,5.8,.003,'court')
        s.tile(s.white,0,i*8.2,.012,4.953,.053,'court')
        for j in SIDES:
            s.tile(s.white,2.45*j,i*11.1,.012,.053,5.747,'court')
        s.ring(s.white,0,i*8.2,.018,1.8,.051)
        s.ring(s.white,0,i*12.425,.018,6.754,.051,64,-pi+.17 if i>0 else .17,pi-.34)
        for j in SIDES:
            s.tile(s.white,j*6.63,i*12.637,.014,.055,2.73,'court')
        outline(s,0,i*10.03,28,15,.02,green)
        s.tile(green,0,i*10.03,.02,.042,14.947,'court')
        s.ring(green,0,i*10.03,.025,1.8,.048)
        for j in SIDES:
            s.tile(green,j*8.2,i*10.03,.02,.053,4.953,'court')
            for side in SIDES:
                s.tile(green,j*11.1,i*10.03+side*2.45,.02,5.747,.053,'court')
            s.ring(green,j*8.2,i*10.03,.026,1.8,.047)
    for w in (s.front,s.back):
        hoop(s,w,s.y-12.80,False)
        w.b(s.white,0,-.177,5.82,2*s.x-.848,.354,.42,'header')
        for j,u in enumerate(spread(12,30.36)):
            s.window(w,u,4.45,1.16,1.11,s.dark,2,2)
            s.window(w,u,.56,1.92,2.19,s.dark,3,3,True)
            w.b(s.cream,u+1.31,-.165,.137,.318,.33,5.68,'pier')
    for w in s.sides:
        for j,u in enumerate(spread(15,44.8)):
            s.window(w,u,4.42,1.24,1.16,s.dark,2,2)
            w.b(s.white,u+1.57,-.144,.14,.272,.288,5.67,'pier')
            if j%3==1:
                s.door(w,u,1.74,2.65,s.dark)
            else:
                w.b(s.cream,u,-.088,.32,2.41,.176,2.93,'lining')
        for u in (-10.03,10.03):
            hoop(s,w.at(u,0),3.93,True)
        w.b(s.white,0,-.212,5.81,2*s.y,.424,.42,'header')
    def arc(x):
        return 9.67-3.43*(x/s.x)**2
    for j in range(36):
        x0=s.x*(j/18-1)
        x1=s.x*((j+1)/18-1)
        z0,z1=arc(x0),arc(x1)
        s.face(roof,[(x0,-s.y,z0),(x0,s.y,z0),(x1,s.y,z1),(x1,-s.y,z1)],'vault')
        if j:
            s.r(s.steel,(x0,-s.y+.04,z0-.056),(x0,s.y-.04,z0-.056),.057,6,'seam')
        for w in [s.front,s.back]:
            ps=[(x0,0,s.h),(x1,0,s.h)]
            if j<35:
                ps.append((x1,0,z1))
            if j>0:
                ps.append((x0,0,z0))
            w.face(roof,ps,'tympanum')
            if j:
                w.disc(s.steel,x0,-.02,s.h,.034,z0-s.h,6,'seam')
    for y in spread(10,47.82):
        for j in range(18):
            x0=s.x*(j/9-1)
            x1=s.x*((j+1)/9-1)
            s.r(s.white,(x0,y,arc(x0)-.211),(x1,y,arc(x1)-.211),.238,8,'rib')
            s.r(s.white,(x0,y,arc(x0)-.727),(x1,y,arc(x1)-.727),.054,8,'chord')
            for u,v in [(x0,x1),(x1,x0)]:
                s.r(s.steel,(u,y,arc(u)-.23),(v,y,arc(v)-.728),.024,6,'brace')
        for x in spread(7,26.81):
            z=arc(x)-1.14
            s.disc(s.dark,x,y,z,.019,.926,6,'pendant')
            s.disc(s.white,x,y,z-.161,.205,.16,12,'pendant')
            s.disc(s.light,x,y,z-.178,.186,.017,12,'pendant')
    s.view('arena','奥林匹克体育中心 · 篮球馆',(-6.39,-13.93,2.37),(1.1,4.45,3.26),87)
    s.view('arena-side','篮球馆 · 壁挂练习架与弧梁',(12.53,-5.09,2.1),(-1.16,3.39,3.54),92)
    s.d.save()


def pool():
    s=Room('south-pool','按 2002 年功能计划作首层解释；据 2012 年 south-hd-04/05/08 推定旧景。主池与隔水墙尺度、泳道数、局部浅底、上层廊道均不作现状依据。',
           GYM,25.55,31.86,.36,31.1,45.6,6.05)
    navy=s.d.mat('navy','20536d','池底泳道线')
    blue=s.d.mat('blue','4284ad','顶棚蓝带与泳池收边')
    ceramic=s.d.mat('ceramic','91d0d2','青瓷池底',.25)
    water=s.d.mat('water','37c6cf','透明青碧水面',.13,.03,.44)
    ripple=s.d.mat('wave','c3f2ed','水面碎光',.19,.08,.65)
    tile=s.d.mat('apricot','e1c792','浅黄方砖',.41)
    red=s.d.mat('grille','bc523e','朱红排水栅')
    green=s.d.mat('rubber','66998a','绿色防滑走带')
    glass=s.d.mat('clear','a0ced6','廊栏玻璃',.18,0,.26)
    s.finish(tile,s.white,s.steel,deck=False)
    s.b(ceramic,0,0,-.315,20,33,.068,'basin')
    for i in SIDES:
        s.b(green,i*12.775,0,-.313,5.55,45.6,.313,'apron')
        s.b(tile,0,i*19.65,-.313,20,6.3,.313,'apron')
        s.b(s.white,0,i*16.57,0,19.98,.14,.009,'coping')
        s.b(s.white,10.07*i,0,0,.14,33,.009,'coping')
        s.b(s.dark,0,i*17.97,.005,19.993,.39,.003,'drain')
        for x in spread(219,19.9):
            s.b(red,x,i*17.97,.008,.068,.388,.014,'drain')
        for x in spread(42,19.98):
            s.tile(s.steel,x,i*19.65,.002,.009,6.26,'joints')
        for y in spread(14,6.23):
            s.tile(s.steel,0,i*19.65+y,.003,20,.009,'joints')
    s.b(s.white,0,8.81,-.245,20,.43,.448,'partition')
    s.b(blue,0,8.81,.203,20,.47,.035,'partition')
    for x in spread(8,17.5):
        s.b(navy,x,-3.86,-.247,.242,22.53,.013,'lane')
        for y in (-15.13,7.4):
            s.b(navy,x,y,-.234,1.06,.217,.012,'lane')
        s.b(navy,x,12.78,-.247,.242,5.46,.013,'lane')
    for x in spread(7,15):
        s.r(s.white,(x,-16.49,-.091),(x,8.58,-.091),.022,6,'rope')
        for j in range(51):
            y=-16.44+j*.489
            s.r(red if j%6 in (0,1) else s.white,(x,y,-.089),(x,y+.413,-.089),.053,8,'buoy')
    for start,end in [(-16.5,8.595),(9.025,16.5)]:
        s.face(water,[(-10,start,-.091),(10,start,-.091),(10,end,-.091),(-10,end,-.091)],'water')
        for j in range(int((end-start)*24)):
            x=((j*1289)%1931)/100-9.655
            y=start+.06+(end-start-.12)*(j*155%773)/773
            l=.06+.16*(j%17)/17
            s.face(ripple,[(x-l,y,-.084),(x+.056,y-.017,-.084),(x+l,y+.043,-.084),(x,y+.016,-.084)],'caustic')
    for w in s.sides:
        for x in spread(11,41):
            s.window(w,x,4.49,1.88,1.02,s.steel,2,1)
        for x in spread(6,38):
            s.window(w,x,.44,2.07,1.48,s.steel,3,2,True)
        w.b(s.white,0,-1.423,3.05,45.54,2.846,.311,'gallery')
        for y in spread(31,45):
            w.disc(s.steel,y,-2.792,3.361,.033,1.091,8,'baluster')
        for z in (3.49,4.31,4.46):
            w.r(s.steel,(-22.51,-2.792,z),(22.51,-2.792,z),.037)
        for u in spread(30,43.5):
            w.b(glass,u,-2.792,3.51,1.43,.026,.783,'balustrade')
    for w in (s.front,s.back):
        for x in spread(7,25.38):
            if not x:
                s.door(w,0,2.89,3.41,s.steel)
            else:
                s.window(w,x,.47,3.11,4.74,s.steel,4,5)
    for x in spread(50,30.87):
        s.b(s.steel,x,0,5.928,.034,45.58,.081,'grid')
    for y in spread(74,45.39):
        s.b(s.steel,0,y,5.916,31.08,.034,.134,'grid')
    for x in spread(6,23):
        s.b(blue,x,0,5.795,.224,45.59,.123,'band')
        for y in spread(11,42):
            s.b(s.light,x,y,5.761,.191,1.54,.034,'lamp')
    for i in SIDES:
        for y in (-13,5.75,13.02):
            for j in SIDES:
                path=[(i*x,y+.31*j,z) for x,z in [(9.83,-.217),(9.83,.46),(9.94,.69),(10.16,.79),(10.52,.79),(10.71,.64),(10.71,0)]]
                for a,b in zip(path,path[1:]):
                    s.r(s.steel,a,b,.035)
            s.r(s.steel,(9.83*i,y-.31,-.177),(9.83*i,y+.31,-.177),.034)
    s.view('pool','游泳馆 · 池畔旧景',(-5.22,-19.44,1.63),(.78,-1.5,1.3),87)
    s.view('pool-gallery','游泳馆 · 二层廊道旧景',(13.45,-12.71,4.99),(1.09,-.04,.47),87)
    s.d.save()


def letter(w, mat, font, ch, x, y, z, scale):
    image=Image.new('L',(196,196),0)
    ImageDraw.Draw(image).text((98,98),ch,font=font,anchor='mm',fill=255)
    outlines,_=cv2.findContours((np.asarray(image)>127).astype('uint8'),cv2.RETR_LIST,cv2.CHAIN_APPROX_SIMPLE)
    glyph=shapely.Polygon()
    for loop in outlines:
        points=cv2.approxPolyDP(loop,.97,True).reshape(-1,2)
        if len(points)>2:
            glyph=glyph.symmetric_difference(shapely.Polygon(points).buffer(0))
    for face in shapely.get_parts(shapely.constrained_delaunay_triangles(glyph)):
        poly=shapely.orient_polygons(face,exterior_cw=True)
        w.face(mat,[(x+(a-98)*scale,y,z+(102-b)*scale) for a,b in list(poly.exterior.coords)[:3]],'motto')


def motto(w, mat):
    # Legible words in south-chinese-02; replacement type, not a tracing of the original calligraphy.
    font=ImageFont.truetype('/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc',156,index=2)
    for text,x in [('允公允能',-2.52),('日新月异',2.52)]:
        for ch,u in zip(text,spread(4,2.48)):
            letter(w,mat,font,ch,x+u,-.013,4.003,.0043)


def lobby():
    s=Room('south-lobby','据 south-chinese-02 的双层挑空、旗列、展框、木栏墙和拼花。借综合楼第二翼首层内空安放，归属未定，不作传鉴楼入口。校训仅按已辨句用 Noto Sans CJK SC（OFL）替排，徽面简化。',
           (-64.49,-303.6,-.088),-8.46,-42.9,.41,11.35,14.94,7.11,pi/2)
    s.historic()
    honey=s.d.mat('pear','b5753d','暖梨木挂板')
    pale=s.d.mat('terrazzo','e2d7b7','米色水磨石',.34)
    sienna=s.d.mat('peach','c79571','赤陶石材拼花')
    purple=s.d.mat('plum','62376c','紫色座椅与徽面')
    blue=s.d.mat('blue','517aaa','蓝色窗帘')
    jade=s.d.mat('jade','468768','绿色旗面')
    s.finish(pale,s.white,s.ebony)
    for i in SIDES:
        s.b(honey,i*5.57,0,.142,.206,14.9,4.31,'wall')
        s.b(s.wood,i*5.45,0,4.45,.128,14.91,.135,'trim')
        for u in spread(22,14.72):
            s.b(s.wood,i*5.459,u,.165,.025,.016,4.25,'seam')
        s.b(s.wood,i*5.17,0,.002,.12,14.92,.005,'inlay')
        s.b(honey,i*4.9,1.03,.2,.591,.687,6.905,'pier')
        s.b(s.ebony,i*4.9,1.03,0,.72,.75,.2,'plinth')
    s.door(s.back,0,2.86,2.95,s.wood)
    for x in (-3.34,0,3.34):
        s.window(s.front,x,.67,2.56,2.17,s.wood)
        pleats(s.front,blue,x,-.138,.683,2.49,2.16,24,.047)
    w=s.sides[0].at(0,-.232)
    for x in (-3.42,-1.04,3.38):
        s.window(w,x,.94,2.05,1.92,s.ebony)
    wall=s.sides[1].at(0,-.234)
    wall.b(s.ebony,2.74,-.047,.738,6.27,.12,2.49,'showcase')
    wall.b(s.gold,2.74,-.119,.82,6.11,.037,2.33,'showcase')
    for j,u in enumerate(spread(11,5.62)):
        for k in range(4):
            z=.92+k*.531
            wall.b(s.light,u+2.74,-.151,z,.532,.042,.506,'frame')
            wall.b([s.wood,s.steel,blue,purple,s.cream][(j+2*k)%5],u+2.74,-.186,z+.094,.458,.036,.352,'plate')
            wall.b(s.cream,u+2.74,-.212,z+.103,.411,.039,.156,'scene')
            for dx in (-.126,0,.126):
                wall.b(s.ebony,u+2.74+dx,-.237,z+.14,.068,.025,.082,'scene')
    s.b(honey,0,1.53,3.26,10.84,2.42,1.47,'bridge')
    s.b(s.wood,0,1.53,4.73,10.93,2.51,.093,'coping')
    s.b(s.wood,0,1.53,3.17,10.93,2.51,.09,'coping')
    motto(s.at(0,.32),s.white)
    for r,y,mat in [(.689,.31,s.gold),(.644,.28,purple),(.566,.26,s.gold),(.538,.24,purple)]:
        s.r(mat,(0,y,3.997),(0,y-.032,3.997),r,8,'crest')
    for j in range(8):
        a=tau*j/8
        s.r(s.gold,(.13*cos(a),.201,3.997+.13*sin(a)),(.376*cos(a),.201,3.997+.376*sin(a)),.016,6,'crest')
    for i in range(7):
        w=s.at(-4.62,-5.36+i*.597,-.18)
        w.disc(s.gold,0,0,0,.16,.049)
        w.disc(s.gold,0,0,.049,.024,3.5)
        w.disc(s.gold,0,0,3.549,.056,.097)
        for j,c in enumerate([(s.red,s.white,blue),(jade,s.white,s.red),(blue,s.white,s.red),(s.white,s.red,s.white),
                              (s.red,s.gold,s.red),(jade,s.gold,blue),(s.red,s.red,s.red)][i]):
            z=1.24+j*.718
            w.face(c,[(0,0,z),(.398,-.081,z-.118),(.398,-.081,z+.6),(0,0,z+.718)],'pennant')
            w.face(c,[(.398,-.081,z-.118),(.656,.064,z-.311),(.656,.064,z+.407),(.398,-.081,z+.6)],'pennant')
    for u in (-2.54,0,2.54):
        for i in SIDES:
            w=s.at(u,4.91+i*.887,pi if i==1 else 0)
            w.b(s.ebony,0,0,0,.66,.71,.136,'chair')
            w.b(purple,0,0,.136,.817,.77,.325,'chair')
            w.b(purple,0,-.332,.461,.817,.154,.491,'chair')
            for k in SIDES:
                w.b(purple,k*.351,.049,.461,.109,.608,.18,'chair')
        s.disc(s.ebony,u,4.91,0,.257,.062)
        s.disc(s.steel,u,4.91,.062,.051,.471)
        s.disc(s.wood,u,4.91,.533,.418,.051,24)
    for r,width,n,z,col in [(3.04,.28,8,.007,sienna),(2.71,.041,8,.008,s.gold),(1.97,.59,4,.009,sienna),
                             (1.97,.59,4,.011,sienna),(1.34,.243,48,.013,sienna),(1.04,.052,48,.014,s.gold)]:
        s.ring(col,0,-2.95,z,r,width,n,pi/4 if z==.011 else 0)
    s.lamps(spread(6,9.61),spread(7,12.18),.04,.094)
    for j in range(3):
        y=-4.86+j*3.5
        for k in range(30):
            def pt(i):
                return 5.52*(i/15-1),y+.705*sin(i*pi/30),6.94
            s.r(s.light,pt(k),pt(k+1),.056,8,'arc')
            s.r(s.cream,(*pt(k)[:2],7.063),(*pt(k+1)[:2],7.063),.071,8,'arc')
    s.view('lobby','国际部 · 一楼大厅（楼址未定）',(.13,-6.79,1.61),(0,.92,2.64),96)
    s.d.save()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('asset', nargs='?', choices=['north-museum'])
    args = parser.parse_args()
    museum()
    mirror_views = [view for view in VIEWS if view['id']=='mirror']
    Path('.build/mirror-cameras.json').write_text(json.dumps(mirror_views, ensure_ascii=False, indent=2)+'\n')
    if not args.asset:
        for build in (classroom,yan_museum,library,auditorium,ruiting,arena,pool,lobby):
            build()
        interiors = [view for view in VIEWS if view['id']!='mirror']
        Path('.build/interiors-cameras.json').write_text(json.dumps(interiors, ensure_ascii=False, indent=2)+'\n')
