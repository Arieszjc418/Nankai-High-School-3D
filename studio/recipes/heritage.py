"""四座历史建筑：沿现版折线和外立面补筑，不导入旧网格。尺寸均为米。"""
from math import atan2, cos, dist, pi, sin, tan

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely import Polygon, box, constrained_delaunay_triangles, orient_polygons, union_all

from campus_studio.core import STUDIO, read
from campus_studio.detail import Detail


SURVEY = read(STUDIO / 'survey/north-elevations.json')['assets']


def lerp(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def bays(w, count, margin=0):
    return [margin + (w-2*margin)*(i+.5)/count for i in range(count)]


def arch(x, z, r, rise, n=16):
    return [(x+r*cos(pi*j/n), z+rise*sin(pi*j/n)) for j in range(n+1)]


def triangles(poly):
    for tri in constrained_delaunay_triangles(poly).geoms:
        ring = tri.exterior
        yield list(ring.coords)[:3][::1 if ring.is_ccw else -1]


class House:
    def __init__(self, name, script, description, photos):
        self.d = d = Detail('north-'+name, 'Beiyuan-011/work/'+script+'.py；studio/survey/north-elevations.json 既有投影及 OSM 折线。'+description)
        sources,locator,note=d.observation
        d.basis([*sources,'alumni-walk-02',*photos],locator,note)
        self.parts = {p.id:p for p in d.asset.components}
        self.survey = SURVEY[d.id]['facades']
        self.nodes = d.way(next(iter(self.survey.values()))['way'])[:-1]
        self.mitres = {}
        if name in ('fansun','ruiting'):
            for j,b in enumerate(self.nodes):
                a,c = self.nodes[(j+1)%len(self.nodes)],self.nodes[j-1]
                self.mitres[tuple(b)] = tan((atan2(c[1]-b[1],c[0]-b[0])-atan2(b[1]-a[1],b[0]-a[0]))/2)
        self.frame, self.pane, self.stone = (d.id+'-'+key for key in ('frame', 'pane', 'stone'))
        self.pipe = d.mat('zinc', '675f54', '暗锌水管与金属夹箍', .52, .36)
        self.brass = d.mat('brass', 'bf9657', '旧黄铜五金与字边', .45, .52)
        self.shade = d.mat('reveal', '483e39', '深褐窗槽和檐下阴影线')
        self.glint = d.mat('glint', '526574', '蓝灰反光窗玻璃', .24, .17)
        self.trim = d.mat('bevel', 'dbcfb9', '暖白石材收边')
        self.tile = d.mat('cap', '625f59', '铅灰脊瓦和压顶')
        self.lamp = d.mat('opal', 'ffe6b6', '门灯乳白玻璃', .31)

    def side(self, start, end=None):
        return Wall(self, self.nodes[start], self.nodes[start-1 if end is None else end])

    def thicken(self, keys, depth=.215):
        # The original sheet supplies the front. Derive the soffit, reveals and back
        # from its actual boundary loops, including both levels of the 24 arches.
        for key in keys:
            p = self.parts[key]
            xyz = np.asarray(p.geometry['vertices'])
            faces = np.asarray(p.geometry['faces'])
            a,b,c = xyz[faces].transpose(1,0,2)
            n = np.cross(b-a,c-a).sum(axis=0)
            n /= np.linalg.norm(n)
            edge = {}
            for f in faces:
                for i,j in zip(f, np.roll(f,-1)):
                    if (j,i) in edge:
                        del edge[j,i]
                    else:
                        edge[i,j] = True
            size = len(xyz)
            shell = [list(reversed(f+size)) for f in faces]
            # Perpendicular returns meet on the surveyed edge. Leaving off the
            # common end cap avoids laying it over the adjoining exterior face.
            u = xyz @ np.array([-n[1],n[0],0])
            ends = (min(u),max(u))
            low,high = min(xyz[:,2]),max(xyz[:,2])
            for i,j in edge:
                if key=='porch-edge-7-wall' and xyz[i,2]==xyz[j,2]==.49:
                    continue  # the original landing already spans this threshold
                if not key.startswith('crest'):
                    if any(max(abs(u[i]-x),abs(u[j]-x))<.0001 for x in ends):
                        continue
                    if xyz[i,2]==xyz[j,2] and xyz[i,2] in (low,high,12.7,14.54):
                        continue
                shell.append([j,i,i+size,j+size])
            self.d.solid(p.material_id, np.vstack([xyz,xyz-depth*n]).tolist(), shell, 'reveals')

    def soffits(self):
        for p in self.parts.values():
            if p.shape != 'polygon' or p.role != 'visual':
                continue
            h = p.position[2]
            if p.id=='landing':
                # Boling has brick walls below its side arches; only the front
                # opening needs a riser. Fansun is open on three sides.
                if self.d.id=='north-boling':
                    porch=self.side(6)
                    self.d.face(p.material_id,[porch.p(x,.061,z) for x,z in ((.99,0),(6.33,0),(6.33,h),(.99,h))],'riser')
                else:
                    a,b,c,e=p.geometry['outer']
                    for u,v in ((a,b),(b,c),(e,a)):
                        wall=Wall(self,u,v)
                        self.d.face(p.material_id,[wall.p(x,0,z) for x,z in ((0,0),(wall.w,0),(wall.w,h),(0,h))],'riser')
                continue
            for t in triangles(Polygon(p.geometry['outer'])):
                self.d.face(p.material_id, [(x,y,h-.13) for x,y in reversed(t)],'ceiling')


class Wall:
    """Observer's right = +u, towards the room = +v. Depth never flips text."""
    def __init__(self, h, a, b):
        self.h, self.d = h,h.d
        self.a = a[:2]
        self.mitres = (h.mitres.get(tuple(a[:2]),0),h.mitres.get(tuple(b[:2]),0))
        self.w = dist(a[:2],b[:2])
        self.angle = atan2(b[1]-a[1],b[0]-a[0])
        self.i,self.j = cos(self.angle),sin(self.angle)
        self.openings = []

    def p(self,x,y,z):
        return (self.a[0]+x*self.i-y*self.j,self.a[1]+x*self.j+y*self.i,z)

    def segment(self,x0,x1,y=0):
        w=Wall(self.h,self.p(x0,y,0),self.p(x1,y,0))
        if not y:
            w.mitres = (self.mitres[0] if x0==0 else 0,self.mitres[1] if x1==self.w else 0)
        return w

    def b(self,m,x,y,z,w,t,h,g='trim'):
        return self.d.block(m,self.p(x,y,z),(w,t,h),self.angle,g)

    def rod(self,m,a,b,r,n=6,g='metal'):
        return self.d.rod(m,self.p(*a),self.p(*b),r,n,g)

    def outline(self,part):
        # Disjoint connected lights retain their original widths and positions.
        geo = self.h.parts[part].geometry
        v = geo['vertices']
        linked = []
        for f in geo['faces']:
            island = set(f)
            for s in linked[:]:
                if not island.isdisjoint(s):
                    island.update(s)
                    linked.remove(s)
            linked.append(island)
        def bounds(s):
            u = [(v[k][0]-self.a[0])*self.i+(v[k][1]-self.a[1])*self.j for k in s]
            z = [v[k][2] for k in s]
            return ((max(u)+min(u))/2,min(z),max(u)-min(u),max(z)-min(z))
        return sorted(map(bounds,linked))

    def courses(self,*bands):
        for z,height,depth,m in bands:
            if self.h.mitres:
                # Saw the stringcourse ends along the real OSM angle bisectors.
                a,b=self.mitres
                footprint=[(-a*depth,-depth),(self.w+b*depth,-depth),(self.w,0),(0,0)]
                verts=[self.p(x,y,t) for t in (z,z+height) for x,y in footprint]
                self.d.solid(m,verts,[[3,2,1,0],[4,5,6,7],[0,1,5,4],[1,2,6,5],[3,0,4,7]],'course')
            else:
                self.b(m,self.w/2,.008-depth/2,z,self.w+depth,depth+.016,height,'course')

    def teeth(self,z,step=.28,w=.125,h=.16,y=-.092,m=None):
        margin = .257 if self.h.mitres else 0
        for x in bays(self.w,round((self.w-2*margin)/step),margin):
            self.b(m or self.h.trim,x,y,z,w,.052-2*y,h,'dentil')

    def pipe(self,x,top,y=-.2):
        m = self.h.pipe
        self.rod(m,(x,y,.21),(x,y,top-.29),.071,8)
        self.rod(m,(x,y,top-.29),(x,.01,top),.072,8)
        self.rod(m,(x,y,.21),(x,y-.16,.09),.072,8)
        for j in range(1,round(top/2)):
            z = top*j/round(top/2)
            self.b(m,x,y/2,z,.088,.04-y,.075)
            self.rod(self.h.tile,(x,y,z-.02),(x,y,z+.084),.09,8)

    def recut(self,key):
        # Preserve the surveyed outline AND its existing apertures. Replace only
        # the displayed skin; never add a second intact back behind a new light.
        p=self.h.parts[key]
        coords=[(round((x-self.a[0])*self.i+(y-self.a[1])*self.j,6),z)
                for x,y,z in p.geometry['vertices']]
        skin=union_all([Polygon([coords[i] for i in face]) for face in p.geometry['faces']])
        cuts=union_all([Polygon(loop) for loop in self.openings])
        if not skin.contains(cuts):
            raise ValueError((key, cuts.difference(skin)))
        self.d.omit(key)
        self.shell(p.material_id,skin.difference(cuts),.215)

    def fill(self,m,height,key,depth=.23,z=0,collision=True):
        panel = Polygon([(0,z),(self.w,z),(self.w,height),(0,height)],self.openings)
        if not panel.is_valid:
            raise ValueError((self.d.id,key,self.openings))
        self.shell(m,panel,depth)
        if collision:
            self.d.box(key,None,(self.w,depth,height-z),self.p(self.w/2,depth/2,z),self.angle,role='collision')

    def shell(self,m,panel,depth):
        # Skin, inner face and individual reveals in a single indexed mesh.
        pts = {}
        def idx(p):
            return pts.setdefault(p,len(pts))
        front = [[idx(p) for p in t] for t in triangles(panel)]
        side = []
        for hole in orient_polygons(panel).interiors:
            seq = list(hole.coords)
            side.extend((idx(a),idx(b)) for a,b in zip(seq,seq[1:]))
        count = len(pts)
        verts = [self.p(x,y,h) for y in (0,depth) for x,h in pts]
        faces = front + [[k+count for k in reversed(f)] for f in front]
        faces.extend([b,a,a+count,b+count] for a,b in side)
        self.d.solid(m,verts,faces,'shell')

    def stop(self,key,x,y,z,w,t,h):
        self.d.box(key,None,(w,t,h),self.p(x,y,z),self.angle,role='collision')

    def passage(self,key,left,right,z,top,height,depth):
        for j,(a,b,bottom,cap) in enumerate(((0,left,0,height),(right,self.w,0,height),
                                              (left,right,0,z),(left,right,top,height))):
            self.stop(key+str(j),(a+b)/2,depth/2,bottom,b-a,depth,cap-bottom)

    def lobby(self,key,x,z,w,depth,top,wall,arched=False):
        # Usable entrance bay before the independent museum lining. The second
        # glazed screen is set into its own opening, not pasted onto the lining.
        rear=self.segment(x-w/2,x+w/2,depth)
        rear.light(w/2,z,1.72,2.21,cols=4,rows=4,door=True,arched=.602 if arched else 0,
                   glass=self.d.mat('daylight','9daead','内厅采光玻璃',.27,.08))
        rear.fill(wall,top,key+'-inner',.12)
        jamb=.23 if arched else .215
        middle=(depth+jamb)/2
        run=depth-jamb
        self.b(self.h.stone,x,middle,z-.11,w,run,.11,'hall-floor')
        self.d.box(key+'-walk',None,(w,depth,.11),self.p(x,depth/2,z-.11),self.angle,role='walkable')
        self.b(self.h.trim,x,middle,top,w,run,.12,'ceiling')
        self.b(self.h.lamp,x,depth/2,top-.06,.35,.35,.06,'lamp')
        for j,s in enumerate((-1,1)):
            u=x+s*(w/2-.065)
            self.b(wall,u,middle,z,.13,run,top-z,'hall-return')
            self.b(self.h.frame,u-s*.084,middle,z,.038,run-.006,.225,'skirting')
            self.stop(key+'-cheek-'+str(j),u,middle,z,.13,run,top-z)

    def prism(self,m,points,y,depth,g='relief'):
        poly = orient_polygons(Polygon(points))
        seq = list(poly.exterior.coords)[:-1]
        index = {p:i for i,p in enumerate(seq)}
        n = len(seq)
        front = [[index[p] for p in t] for t in triangles(poly)]
        faces = front + [[i+n for i in reversed(f)] for f in front]
        faces.extend([i,i-1 if i else n-1,(i-1)%n+n,i+n] for i in range(n))
        self.d.solid(m,[self.p(x,v,z) for v in (y,y+depth) for x,z in seq],faces,g)

    def ring(self,m,x,z,r,rise,width,y,depth,n=16):
        outer = arch(x,z,r+width,rise+width,n)
        inner = arch(x,z,r,rise,n)
        verts = [self.p(u,v,t) for v in (y,y+depth) for a,b in zip(outer,inner) for u,t in (a,b)]
        b = 2*(n+1)
        faces = [[0,1,b+1,b],[b-1,b-2,2*b-2,2*b-1]]
        for a in range(0,b-2,2):
            faces.extend([[a,a+2,a+3,a+1],[b+a+1,b+a+3,b+a+2,b+a],
                          [a+2,a,b+a,b+a+2],[a+1,a+3,b+a+3,b+a+1]])
        self.d.solid(m,verts,faces,'arch')

    def sill(self,x,z,w,h,m=None,lip=.14):
        m = m or self.h.stone
        self.b(m,x,-.08,z-.11,w+2*lip,.28,.121,'sill')
        self.b(self.h.shade,x,-.048,z-.15,w+lip,min(.17,.08+lip),.04,'sill')
        for s in (-1,1):
            self.b(self.h.frame,x+s*(w/2-.012),-.027,z+.006,.063,.091,h-.01,'sash')

    def light(self,x,z,w,h,*,cols=3,rows=4,arched=0,door=False,glass=None,trim=None,head=None):
        # h measures to the spring, not the apex.
        f = self.h.frame
        trim = trim or self.h.stone
        pane = glass or self.h.pane
        r = w/2
        top = z+h
        back = .098
        face = back-.077
        corners = [(x-r,z),(x+r,z)]
        if arched:
            corners += arch(x,top,r,arched)
        else:
            corners += [(x+r,top),(x-r,top)]
        self.openings.append(corners)
        # Bed glass behind the reveal. The facing stone, timber stop and glass
        # return at different depths rather than sharing the wall's cut plane.
        if arched:
            glass_edge = [(x-r-.012,z-.012),(x+r+.012,z-.012),*arch(x,top,r+.012,arched+.012)]
            self.prism(pane,glass_edge,back,.036,'lights')
            self.ring(trim,x,top,r-.016,arched-.016,.122,-.068,.115)
            self.ring(f,x,top,r-.06,arched-.06,.046,face,.1)
            for j in (2,4,6,8,10):
                a = j*pi/12
                self.rod(f,(x,face,top),(x+r*cos(a),face,top+arched*sin(a)),.019,5,'fan')
        else:
            self.b(pane,x,back+.018,z-.012,w+.024,.036,h+.024,'lights')
            self.b(head or trim,x,-.042,top-.008,w+.25,.177,.145,'head')
        for s in (-1,1):
            self.b(trim,x+s*(r+.032),-.023,z+.006,.094,.117,h-.006,'jamb')
        for j in range(cols+1):
            self.b(f,x-r+j*w/cols,face+.012,z-.005,.063 if j in (0,cols) else .044,.14,h+.022,'sash')
        for j in range(rows+1):
            self.b(f,x,face-.015,z+.012+(h-.075)*j/rows,w-.011,.07,.054,'transom')
        if door:
            self.panels(x,z+.022,w,face-.092)
        else:
            self.b(trim,x,-.062,z-.115,w+.283,.32,.127,'sill')
            self.b(self.h.shade,x,-.034,z-.157,w+.14,.198,.042,'sill')

    def panels(self,x,z,w,y):
        for s in [-1,1]:
            a = x+s*w*.25
            self.b(self.h.frame,a,y+.062,z,w*.48,.145,.83,'joinery')
            self.b(self.h.shade,a,y-.015,z+.104,w*.375,.052,.62,'joinery')
            self.b(self.h.frame,a,y-.042,z+.164,w*.312,.033,.5,'joinery')
            self.handle(x+s*.095,z+1,y)

    def handle(self,x,z,y):
        m = self.h.brass
        self.b(m,x,y+.014,z-.051,.048,.125,.042)
        self.b(m,x,y+.014,z+.209,.048,.125,.042)
        self.rod(m,(x,y-.043,z-.045),(x,y-.043,z+.235),.026,8)

    def canopy(self,x,z,w,reach=1.04):
        self.b(self.h.stone,x,-reach/2,z,w,reach+.035,.166,'awning')
        self.b(self.h.trim,x,-reach/2,z+.166,w+.1,reach+.119,.073,'awning')
        self.b(self.h.pipe,x,-reach,z+.239,w+.119,.124,.035,'awning')
        for s in (-1,1):
            a=x+s*(w/2-.18)
            self.rod(self.h.pipe,(a,-.07,z-.41),(a,-reach+.1,z),.035)
            self.b(self.h.pipe,a,-.047,z-.493,.087,.138,.504)
        self.b(self.h.lamp,x,-.46,z-.049,.34,.24,.05,'light')

    def steps(self,key,x,w,heights,run=.33,landing=0,cheeks=False,*,base=0,tread=None,taper=0):
        for j,h in enumerate(heights):
            y = -landing-run*(len(heights)-j-.5)
            span=w+taper*(len(heights)-1-j)
            self.b(tread or self.h.stone,x,y,base,span,run,h-base-.023,'step')
            self.b(tread or self.h.trim,x,y-.019,h-.023,span+.024,run+.038,.023,'step')
            self.d.box(key+str(j),None,(span,run,h-base),self.p(x,y,base),self.angle,role='walkable')
            if cheeks:
                for s in (-1,1):
                    a=x+s*(w/2+.141)
                    self.b(self.h.tile,a,y,0,.27,run,h+.235,'step')
                    self.b(self.h.stone,a,y,h+.235,.302,run+.022,.068,'step')
        if landing:
            self.b(tread or self.h.stone,x,-landing/2,base,w,landing,heights[-1]-base,'step')
            self.d.box(key+'-top',None,(w,landing,heights[-1]-base),self.p(x,-landing/2,base),self.angle,role='walkable')

    def inscription(self,x,y,z,word,size,pitch):
        # Noto Serif CJK SC Bold (SIL OFL). Traverse each glyph in reading-plane
        # coordinates. Only the order of traditional right-to-left text reverses.
        font = ImageFont.truetype('NotoSerifCJK-Bold.ttc',192,index=2)
        for j,ch in enumerate(word):
            im = Image.new('L',(256,256))
            ImageDraw.Draw(im).text((128,128),ch,255,font,anchor='mm')
            outlines,tree = cv2.findContours((np.asarray(im)>120).astype('uint8'),cv2.RETR_TREE,cv2.CHAIN_APPROX_SIMPLE)
            off=x+(j-.5*(len(word)-1))*pitch
            a,b,c,e=im.getbbox()
            def loop(contour):
                simple = cv2.approxPolyDP(contour,1.55,True)
                return [(off+(u-.5*(a+c))*size/192,z-(v-.5*(b+e))*size/192) for u,v in simple[:,0,:]]
            paths = [loop(q) for q in outlines]
            for i,path in enumerate(paths):
                if len(path)<3 or tree[0,i,3]!=-1:
                    continue
                poly = Polygon(path,[q for k,q in enumerate(paths) if len(q)>=3 and tree[0,k,3]==i]).buffer(0)
                for t in triangles(poly):
                    self.d.face(self.h.brass,[self.p(u,y,v) for u,v in t],'inscription')


def boling():
    h=House('boling','boling','据津云图1、香港交流图1，门廊内为红毯二段阶、单道敞口和后方采光扇，替代旧工程三门。tour24 图27、29–31、33、35：背面拱窗、四扇红门和三面收分台阶。旧工程及折线补北端、开洞后的窗下墙、瓦脊与百叶，后门位置、阶数和门厅深度推定；校额按右起字序用 Noto Serif CJK SC 重排。',
            ['north-yun1','north-hk1','north-cult6','tour24-27','tour24-29','tour24-30','tour24-31','tour24-33','tour24-35'])
    d=h.d
    brick,stone,clay = ('north-boling-'+m for m in ('brick','grey','red'))
    louvre=d.mat('timber','793e32','暗红木百叶')
    h.thicken(['south-gable-wall','porch-wall','porch-edge-7-wall'])
    h.thicken(['crest-wall'],.265)
    h.soffits()
    mid=h.side(8,3)
    south,north,back=h.side(11),h.side(1),h.side(0)
    wings=[h.side(10),h.side(2)]
    returns=[h.side(9),h.side(3)]
    portico=h.side(6)
    x0=22.578-6.864

    def fret(w,top,centre=None):
        w.courses((top-.78,.093,.107,stone),(top-.69,.047,.106,h.tile),
                  (top-.235,.094,.108,stone),(top-.141,.061,.152,h.tile),(top-.08,.08,.19,h.stone))
        for x in bays(w.w,round(w.w/.734)):
            if centre and abs(x-centre)<1.85:
                continue
            for a,b,width,height,depth in ((0,0,.305,.071,.086),(0,0,.069,.297,.112),(-.12,.071,.062,.156,.074),(.12,-.071,.062,.156,.074)):
                w.b(clay,x+a,-.032,top-.439+b-height*.5,width,depth,height,'fret')
        w.teeth(top-.855,.329,.134,.113,-.046,stone)

    def base(w,upper=6.24):
        w.courses((0,.62,.063,h.tile),(.62,.155,.12,stone),(.775,.044,.145,h.stone),
                  (1.19,.083,.068,stone),(4.67,.093,.057,stone),(4.763,.101,.115,stone),
                  (4.864,.039,.127,h.tile),(upper-.239,.068,.081,stone),(upper-.171,.07,.14,h.stone))

    def shutter(w,x,z,width,height):
        # A pair of red shutters under the arched light. The fanlight stays clear.
        for sign in (-1,1):
            a=x+sign*width*.225
            leaf=width*.411
            for side in (-1,1):
                w.b(louvre,a+side*(leaf-.04)/2,-.067,z+.031,.049,.092,height-.063,'shutter')
            for j in range(11):
                w.b(louvre,a,-.079,z+.061+j*(height-.124)/11,leaf-.058,.089,(height-.15)/12,'louvre')
            for t in (z+.043,z+.48*height,z+height-.095):
                w.b(h.frame,a,-.107,t,leaf,.043,.056,'shutter')

    for w,tag in zip(wings,['south','north']):
        base(w,6.62)
        fret(w,10.56)
        for x,z,width,height in w.outline('wing-'+tag+'-lights-infill'):
            w.light(x,1.35,1.01,2.27,cols=2,trim=stone,head=h.stone)
            w.sill(x,z,width,1.5)
            w.ring(clay,x,8.12,width/2+.11,.77,.049,-.077,.109)
            shutter(w,x,z,width,1.49)
        w.recut('wing-'+tag+'-wall')
    for w,i in zip(returns,(9,3)):
        base(w,6.62)
        fret(w,10.56)
        w.light(w.w/2,1.35,.965,2.27,cols=2)
        w.light(w.w/2,6.62,.965,1.5,cols=2,arched=.66)
        w.recut(f'wing-return-{i}-wall')
    for x,z,width,height in mid.outline('middle-windows-infill'):
        spring=7.23 if height<1.7 else 7.65
        mid.ring(clay,x,spring,width/2+.095,.655,.055,-.08,.101)
        if abs(x-x0)>3.85:
            mid.sill(x,z,width,spring-z,lip=.041)
            shutter(mid,x,z,width,spring-z)
    for a,b,n in ((0,12.003,7),(19.264,mid.w,6)):
        w=mid.segment(a,b)
        base(w)
        for j,x in enumerate(bays(w.w,n,.18)):
            mid.light(a+x,1.35,1.018,2.27,cols=2,glass=h.glint if j%4==2 else h.pane,trim=stone)
            w.b(clay,x,-.055,3.765,1.316,.14,.183,'lintel')
            w.b(h.stone,x,-.06,3.948,1.383,.16,.056,'lintel')
    mid.recut('middle-wall')
    fret(mid,9.72,x0)
    for w in (south,north):
        base(w,6.62)
        fret(w,10.56)
        w.pipe(w.w-.46,10.32)
        for x in (.248,w.w-.248):
            w.b(stone,x,-.046,.82,.25,.123,8.56,'corner')
    for row in ('upper','lower'):
        for x,z,width,height in south.outline('south-gable-'+row+'-infill'):
            south.sill(x,z,width,height)
            south.b(clay,x,-.047,z+height-.009,width+.279,.138,.14,'lintel')
    # The western 3 m of the north gable receive the timber link.
    for j,x in enumerate(bays(north.w-3.12,4,.44)):
        for z in (1.35,6.88):
            north.light(x,z,1,1.84,cols=2,trim=stone,head=clay,glass=h.glint if j==1 else h.pane)
    north.fill(brick,10.56,'north-end')
    # Align the changes in eave height with the measured tile-end meshes.
    bands=[0,6.467,36.391,back.w]
    ox=(bands[1]+bands[2])/2
    red=d.mat('mahogany','75363b','背门与拱窗酒红木框')
    for i,n in enumerate((2,11,2)):
        w=back.segment(bands[i],bands[i+1])
        z=6.24 if i==1 else 6.62
        top=9.72 if i==1 else 10.56
        base(w,z)
        fret(w,top)
        for j,x in enumerate(bays(w.w,n,.159)):
            door=i==1 and j==n//2
            width=2.08 if door else 1.51
            sill=1.27 if door else 2.067
            w.light(x,sill,width,3.48-sill,cols=4,rows=3,arched=.955 if door else .749,trim=stone,door=door)
            w.light(x,z,1.47,1.39,cols=4,arched=.68,trim=h.stone,glass=h.glint if j%5==1 else h.pane)
            for t,r,rise in ((3.48,width/2,.955 if door else .749),(z+1.39,.735,.68)):
                w.ring(clay,x,t,r+.12,rise+.12,.055,-.081,.106)
                w.ring(red,x,t-.012,r-.089,rise-.089,.042,-.018,.108)
            if door:
                for side in (-1,1):
                    u=x+side*1.356
                    w.b(clay,u,-.059,1.27,.183,.204,2.237,'brick-jamb')
                    w.rod(h.pipe,(u,-.1,3.105),(u,-.39,3.294),.039)
                    w.rod(h.lamp,(u,-.39,3.245),(u,-.39,3.453),.117,12,'lamp')
                for k in range(4):
                    u=x+(k-1.5)*.52
                    w.b(red,u,-.046,1.312,.494,.12,.794,'panel')
                    w.b(h.frame,u,-.117,1.415,.362,.053,.567,'panel')
                    w.b(red,u,-.148,1.483,.29,.027,.429,'panel')
            else:
                w.b(stone,x,-.038,1.489,1.555,.103,.235,'cartouche')
                w.b(brick,x,-.086,1.533,1.439,.046,.146,'cartouche')
                w.rod(stone,(x,-.062,.652),(x,-.123,.652),.196,16,'vent')
                w.rod(h.shade,(x,-.124,.652),(x,-.129,.652),.143,16,'vent')
        w.fill(brick,top,'rear-'+str(i))
        if i:
            w.pipe(.16,top-.18)
    back.pipe(back.w-.179,10.32)
    back.steps('back-stair',ox,2.39,[1.27*j/8 for j in range(1,9)],.301,.378,base=.004,taper=.584)
    # Front arch already exists. Complete its northern open arcade and the
    # recessed wall beyond it rather than extending a slab across the arch.
    flank=h.side(5)
    flank.openings.append([(1.94-1.42,.482),(1.94+1.42,.482),*arch(1.94,1.91,1.42,1.58)])
    flank.fill(brick,6.30,'porch-return',collision=False)
    flank.ring(stone,1.94,1.91,1.399,1.559,.164,-.09,.135)
    for j,(a,b) in enumerate(((0,.52),(3.36,flank.w))):
        flank.b(stone,(a+b)/2,-.042,.49,b-a+.018,.11,.287,'pier')
        d.box('porch-side-'+str(j),None,(b-a,.215,6.3),flank.p((a+b)/2,.1075,0),flank.angle,role='collision')
    for w in (portico,flank,h.side(7)):
        w.courses((5.40,.096,.11,h.stone),(5.5,.047,.165,h.tile),(6.11,.091,.14,stone),(6.201,.099,.192,h.stone))
        w.teeth(5.29,.26,.113,.113,-.042,h.stone)
        for x in bays(w.w,round(w.w/.644)):
            for j in (-1,0,1):
                w.b(clay,x,-.063,5.753+j*.084,.46-abs(j)*.231,.145,.081,'porch-pattern')
            w.prism(h.stone,[(x-.115,5.792),(x,5.715),(x+.115,5.792),(x,5.869)],-.16,.032)
    portico.steps('entrance',3.66,5.33,[.155,.316,.49])
    for s in (-1,1):
        portico.b(stone,3.66+s*3.036,-.096,0,.67,.24,.62,'pier')
        portico.b(h.stone,3.66+s*3.036,-.112,.62,.77,.284,.104,'pier')
    entrance=mid.segment(12.00322,19.26469)
    x=3.63
    runner=d.mat('runner','a03424','门廊红毯')
    entrance.b(runner,x,-3.182,.49,3.96,1.654,.007,'runner')
    entrance.steps('inner-stair',x,3.11,[.49+.153*i for i in range(1,7)],.296,.576,
                   base=.49,tread=runner,taper=.142)
    threshold=1.408
    spring=3.731
    entrance.openings.append([(x-1.108,threshold),(x+1.108,threshold),*arch(x,spring,1.108,.831)])
    entrance.ring(clay,x,spring,1.115,.838,.211,-.092,.165)
    entrance.ring(h.frame,x,spring-.009,1.028,.751,.093,-.054,.214)
    entrance.prism(h.glint,arch(x,spring+.007,1.051,.773),.068,.045,'fanlight')
    entrance.b(h.frame,x,.025,spring-.061,2.143,.148,.102,'transom')
    for j in range(1,6):
        a=j*pi/6
        entrance.rod(h.frame,(x,.028,spring),(x+1.037*cos(a),.028,spring+.761*sin(a)),.022)
    for s in (-1,1):
        entrance.b(h.frame,x+s*1.067,.047,threshold,.084,.178,spring-threshold,'portal')
        entrance.b(clay,x+s*1.222,-.039,threshold,.214,.189,spring-threshold,'portal')
        entrance.light(x+s*1.714,1.637,.342,1.811,cols=1,rows=3,trim=stone)
        entrance.b(h.trim,x+s*2.628,-.044,2.41,.751,.116,.48,'tablet')
    entrance.fill(brick,5.32,'vestibule',collision=False)
    entrance.passage('portal-',x-1.025,x+1.025,threshold,spring-.061,5.32,.23)
    entrance.lobby('vestibule',x,threshold,2.82,1.216,4.873,h.trim,arched=True)
    # The two freestanding shafts carry a second, recessed arch under the vault.
    portico.ring(stone,3.57,3.721,1.252,.496,.218,.274,.112)
    for u,y in ((2.30,.249),(4.84,.249)):
        portico.b(stone,u,y,3.708,.417,.458,.203,'abacus')
    portico.b(h.trim,3.58,2.023,4.735,6.89,3.864,.147,'soffit')
    portico.rod(h.pipe,(3.58,1.414,4.73),(3.58,1.414,4.582),.152,12)
    portico.rod(h.lamp,(3.58,1.414,4.473),(3.58,1.414,4.585),.208,12,'lamp')
    for w,x in ((flank,1.94),(h.side(7),1.714)):
        w.steps('side-n' if w is flank else 'side-s',x,2.048,[.155,.316,.49],.309)
    # Historic cartouche, disconnected curved crest and pole, not reflected.
    mid.b(h.tile,x0,-.081,8.032,3.932,.18,.808,'plaque')
    for z in (8.052,8.756):
        mid.b(h.stone,x0,-.182,z,3.956,.067,.065,'plaque')
    for s in (-1,1):
        mid.b(h.stone,x0+s*1.922,-.184,8.06,.067,.067,.732,'plaque')
        mid.rod(h.stone,(x0+s*.56,-.065,11.125),(x0+s*.292,-.026,11.798),.051)
        mid.rod(h.stone,(x0+s*1.34,-.065,11.023),(x0+s*.877,-.065,11.778),.064)
        mid.rod(h.stone,(x0+s*.877,-.065,11.778),(x0+s*.406,-.065,11.966),.068)
        for j in range(18):
            def spiral(t):
                r=.24-.0087*t
                return x0+s*(.95+r*cos(t*.524)),-.071,10.485+r*sin(t*.524)
            mid.rod(h.stone,spiral(j),spiral(j+1),.036)
    mid.inscription(x0,-.178,8.438,'校學開南津天',.486,.591)
    mid.b(stone,x0,-.067,10.224,1.085,.181,.656)
    mid.rod(h.stone,(x0,.04,10.55),(x0,-.219,10.55),.27,16)
    mid.rod(clay,(x0,-.21,10.55),(x0,-.24,10.55),.188,16)
    mid.rod(h.stone,(x0,.107,11.083),(x0,.107,11.663),.129,10)
    mid.rod(h.pipe,(x0,.107,11.65),(x0,.107,14.84),.033,8)
    mid.rod(h.brass,(x0,.107,14.8),(x0,.107,14.903),.052,8)
    v=h.parts['pitched-tile'].geometry['vertices']
    d.rod(h.tile,v[3],v[2],.102,10,'ridge')
    for i,j in ((0,1),(5,4)):
        for n in range(89):
            t=(n+.5)/89
            d.rod(stone,lerp(v[i],v[j],t),lerp(v[3],v[2],t),.021,5,'tile')
    for w in wings:
        for x in bays(w.w,13):
            w.b(h.tile,x,5.97,10.56,.024,11.63,.032,'seam')
        for x in (.39,w.w-.39):
            w.b(h.tile,x,5.934,10.56,.107,11.61,.112,'coping')
    d.save()


def _timber_link(h,end):
    """Upper link at the east end of the arcade. Follow both oblique corners."""
    d=h.d
    frame=d.mat('oxblood','703840','骑河楼暗绛木作')
    boards=d.mat('boarding','89474b','骑河楼竖向裙板')
    milk=d.mat('cream','eee4d2','连廊吊顶与灯槽')
    glass=d.mat('link-glass','819398','骑河楼分格玻璃',.2,.11,.41)
    # end.x is northward, end.y westward. The actual gap between the two
    # surveyed corners fixes the short west face and the skew of the reveal.
    b,a=d.way(SURVEY['north-boling']['facades']['east']['way'])[:2]
    c=lerp(b,a,2.89/dist(a,b))
    inside=end.p(2.91,0,0)[:2]
    outside=end.p(2.91,-3.14,0)[:2]
    corners=[b,c,outside,inside,end.a]
    d.poly('link-beam',frame,corners,z=4.19,height=.44)
    d.poly('link-ceiling',milk,corners,z=4.177,height=.013)
    d.poly('link-floor',None,corners,z=4.63,role='walkable')
    d.poly('link-cap',h.tile,corners,z=9.876,height=.183)
    d.poly('link-lining',milk,corners,z=9.793,height=.083)
    # The ground-level opening stays clear. Narrow posts and braces stand
    # only at the edges of the frame, not on the central axis of the arcade.
    for j,(a,b,n) in enumerate(((end.a,corners[0],3),(c,outside,3),(outside,inside,2))):
        w=Wall(h,a,b)
        side=j==2
        w.b(frame,w.w/2,.067,4.57,w.w,.159,.74,'apron')
        for x in bays(w.w,round(w.w/.112)):
            w.b(boards,x,-.024,4.59,.096,.033,.707,'boarding')
        for k in range(n+1):
            x=.073+(w.w-.146)*k/n
            w.b(frame,x,.052,5.291+j*.008,.128,.187,4.505,'stile')
            if not side and (k in (0,n) or j==1 and k==1):
                w.b(frame,x,.077,.008,.159,.167,4.207,'post')
                w.stop(f'link-post-{j}-{k}',x,.077,.008,.159,.167,4.182)
        for z,t in ((3.522,.115),(4.06,.143),(5.268,.117),(6.594,.093),(7.916,.332),(9.68,.161)):
            w.b(frame,w.w/2,.043,z,w.w-.023,.191,t,'rail')
        for x in bays(w.w,n,.073):
            span=(w.w-.146)/n-.115
            for z,top in ((3.637,4.06),(5.385,7.916),(8.248,9.68)):
                if side and z<4:continue
                w.b(glass,x,.075,z,span,.019,top-z,'glazing')
                for k in (-1,0,1):
                    w.b(frame,x+k*span/4,.052,z-.007,.031,.079,top-z+.015,'mullion')
        for z in (4.332,8.082,9.86):
            w.b(milk,w.w/2,-.083,z-.139,w.w+.203,.318,.132,'soffit')
            w.b(boards,w.w/2,-.24,z-.184,w.w+.224,.073,.211,'fascia')
            w.b(h.tile,w.w/2,-.119,z+.025,w.w+.291,.401,.082,'tile')
            for u in bays(w.w,round(w.w/.11)):
                w.rod(boards,(u,-.248,z-.179),(u,-.283,z-.179),.051,8,'drop')
                w.rod(h.tile,(u,-.347,z+.104),(u,.031,z+.122),.049,7,'cover')
    end.b(milk,1.535,-1.532,4.129,.471,.471,.054,'lamp')
    # Light-coloured return where the upper corridor meets the north gable.
    end.b(milk,1.45,-.067,7.984,2.91,.143,1.82,'return')
    for x in (.104,2.788):
        end.b(frame,x,-.049,4.621,.206,.204,3.363,'return')


def north():
    h=House('building','north','据图8、9及 alumni-24 图10/11、tour24 图35，24券取 south.axes，连通后方木门拱窗、灰砖券腹及两侧台阶。旧工程 nk_north 提供廊深、门序及铺地参照。tour24 图22、33–35、tour25 图56：伯苓楼与北楼转角有骑河楼，以现版两角作接点；三组绛色分格窗、木裙板和叠檐，底层沿廊留空。宽深、上层分隔及门位推定。',
            ['north-architect8','north-architect9','north-yun7','north-sina33','alumni-24-10','alumni-24-11','tour24-22','tour24-33','tour24-34','tour24-35','tour25-56'])
    d=h.d
    brick='north-building-grey'
    dark='north-building-dark'
    rusty=d.mat('header','9c5841','暗红砖窗楣')
    slate=d.mat('slate','53575a','灰色瓦垄')
    h.thicken([f'arcade-{j}-wall' for j in range(1,5)],.54)
    front=h.side(1,2)
    rear=h.side(3,0)
    width=front.w
    axes=h.survey['south']['features']['axes']['x_m']
    front.courses((4.62,.093,.113,dark),(4.713,.152,.191,h.stone),(4.865,.048,.204,h.tile),
                  (5.56,.136,.108,h.stone),(8.86,.121,.13,dark),(8.981,.162,.166,h.stone),
                  (9.16,.067,.173,dark),(9.734,.085,.155,h.stone),(9.819,.155,.196,brick),
                  (9.974,.065,.272,dark),(10.039,.091,.31,h.tile))
    front.teeth(9.6,.311,.115,.145,-.063,h.stone)
    # Continuous open loggia, raised from the yard. The ends remain passable.
    gallery=front.segment(0,width,2.91)
    front.b(h.stone,width/2,1.472,.003,width+.016,2.911,.651,'paving')
    d.box('gallery-walk',None,(width+.05,2.91,.65),front.p(width/2+.013,1.455,0),front.angle,role='walkable')
    front.b(h.trim,width/2,1.61,4.307,width,2.699,.323,'soffit')
    front.b(h.tile,width/2,1.664,4.63,width,2.627,.017,'upper-floor')
    for x in axes:
        for u in (x-1.162,x-.568,x+.568,x+1.162):
            front.b(h.tile,u,1.707,.651,.015,2.355,.006,'joints')
    for x in (.776,2.632):
        front.b(dark,width/2,x,.654,width,.057,.005,'paving')
    front.steps('gallery',width/2,width-.32,[.16,.32,.48,.65],.292)
    # Use the measured width of each pier, including the wider first and last.
    gaps=[(0,axes[0]-1.07)]+[(a+1.07,b-1.07) for a,b in zip(axes,axes[1:])]+[(axes[-1]+1.07,width)]
    for j,(a,b) in enumerate(gaps):
        x=(a+b)/2
        for z,t,extra,y,mat in ((.652,.237,.045,.071,h.stone),(.889,.074,.078,.093,dark),
                                (2.548,.134,.051,.088,dark),(2.682,.126,.119,.12,h.stone),
                                (2.808,.058,.157,.13,dark),(2.866,.119,.183,.151,h.stone)):
            front.b(mat,x,.27,z,b-a+extra,.54+2*y,t,'impost')
        front.stop('pier-'+str(j),x,.27,.65,b-a,.54,2.34)
        front.b(brick,x,1.677,4.119,min(.202,b-a),2.494,.19,'joist')
        if j%4==0:
            for z in (1.006,1.268,1.53,1.792,2.054,2.316):
                front.b(dark,x,-.011,z,b-a-.016,.03,.019,'coursing')
    for j,x in enumerate(axes):
        door=j in (1,3,4,8,10,13,17,19,20,23)
        z=.65 if door else 1.431
        gallery.light(x,z,1.412 if door else 1.622,3.034-z,cols=4,rows=4,arched=.697 if door else .791,door=door,glass=h.glint if j%4==1 else h.pane)
        # Brick headers run around the inside edge, exposed from the walkway.
        front.ring(h.stone,x,2.99,1.073,1.104,.081,-.082,.097)
        front.ring(dark,x,2.99,1.071,1.102,.12,.54,.035)
        for k in range(1,24):
            a=pi*k/24
            front.rod(dark,(x+1.069*cos(a),.003,2.99+1.099*sin(a)),
                      (x+1.069*cos(a),.537,2.99+1.099*sin(a)),.008,5,'joint')
        for z0,r,rise,y in ((7.15,1.04,1.10,-.049),(3.034,.706 if door else .811,.697 if door else .791,2.871)):
            for ratio in (.151,.558):
                front.ring(h.frame,x,z0,r*ratio,rise*ratio,.04,y,.06)
        if door:
            for side in (-1,1):
                gallery.b(h.frame,x+side*.338,-.009,1.478,.642,.105,.065,'rail')
                gallery.b(h.frame,x+side*.338,-.009,2.649,.642,.105,.065,'rail')
        else:
            gallery.b(h.stone,x,-.019,1.018,1.526,.081,.208,'cartouche')
            gallery.b(brick,x,-.062,1.051,1.439,.057,.146,'cartouche')
        front.ring(dark,x,7.15,1.21,1.274,.067,-.084,.116)
        front.b(h.stone,x,-.051,5.512,2.323,.211,.099,'sill')
        if j%2==0:
            front.rod(h.pipe,(x,1.668,4.178),(x,1.668,4.313),.157,10)
            front.rod(h.lamp,(x,1.668,4.069),(x,1.668,4.186),.117,10)
    gallery.fill(brick,4.48,'classroom-wall')
    gallery.courses((3.982,.126,.108,h.stone),(4.108,.156,.132,dark))
    for x in (.41,width-.41):
        gallery.pipe(x,4.15,-.137)
    def trim(w):
        w.courses((.009,.611,.074,dark),(.62,.12,.103,h.stone),(4.62,.092,.073,dark),(4.712,.151,.143,h.stone),
                  (4.863,.059,.16,dark),(8.87,.234,.131,h.stone),(9.104,.07,.161,dark),
                  (9.734,.085,.115,h.stone),(9.819,.143,.147,brick),(9.962,.089,.211,dark),(10.051,.079,.25,h.tile))
        w.teeth(9.605,.375,.153,.132,-.053,h.stone)
    trim(rear)
    for j,x in enumerate(axes):
        for z in (1.12,5.69):
            rear.light(rear.w-x,z,1.671,2.117,cols=4,head=rusty,glass=h.glint if j%5 in (1,3) else h.pane)
            rear.b(h.stone,rear.w-x,-.079,z+2.264,2.031,.193,.061,'lintel')
        if j%4==0:
            rear.pipe(rear.w-x+1.243,9.739)
    rear.fill(brick,10.13,'north-wall')
    for j,(a,b) in enumerate(((0,1),(2,3))):
        end=h.side(a,b)
        west=j==0
        edge=end.w-2.91 if west else 2.91
        upper=end.segment(edge,end.w) if west else end.segment(0,edge)
        wall=end.segment(0,edge) if west else end.segment(edge,end.w)
        trim(wall)
        if west:
            upper.light(upper.w/2,5.69,1.327,2.117,cols=4,head=rusty)
            upper.fill(brick,10.13,'gable-gallery-0',z=4.301)
            upper.courses((4.712,.151,.143,h.stone),(8.87,.234,.131,h.stone),(9.962,.089,.211,dark))
        else:
            _timber_link(h,end)
        for x in bays(wall.w,3,.304):
            for z in (1.12,5.69):
                wall.light(x,z,1.414,2.117,cols=4,head=rusty)
        wall.fill(brick,10.13,'gable-'+str(j))
        wall.pipe(.29 if west else wall.w-.29,9.721)
        for x in (.127,wall.w-.127):
            wall.b(brick,x,-.049,.74,.21,.147,8.123,'pier')
        if west:
            end.steps('west',end.w-1.538,1.856,[.16,.32,.48,.65])
        else:
            end.steps('east',1.538,1.856,[.16,.32,.48,.65])
    # Fit the ridge between the actual nonparallel front and back edges.
    l,r=h.nodes[1],h.nodes[2]
    u,v=h.nodes[0],h.nodes[3]
    a,b=lerp(l,u,.49),lerp(r,v,.49)
    def peak(t):
        return (*lerp(a,b,t),11.206)
    for edge,flip in [((l,r),False),((u,v),True)]:
        x,y=edge
        quad=[(*x,10.13),(*y,10.13),peak(1),peak(0)]
        if flip:
            quad.reverse()
        d.solid(slate,quad,[[0,1,2],[0,2,3]],'roofs')
        for j in range(141):
            t=(j+.5)/141
            d.rod(h.tile,(*lerp(x,y,t),10.136),peak(t),.036,5,'seams')
    d.rod(dark,peak(-.002),peak(1.002),.119,10,'ridge')
    for x,y,t in ((u,l,0),(r,v,1)):
        d.face(brick,[(*x,10.13),(*y,10.13),peak(t)],'gable')
        for p in (x,y):
            d.rod(h.stone,(*p,10.13),peak(t),.092,8,'verge')
    for x in (1.86,width-1.86):
        front.b(brick,x,5.137,10.883,2.047,2.01,.785,'lantern')
        front.b(h.stone,x,5.137,11.668,2.198,2.187,.132,'lantern')
        front.b(h.tile,x,5.137,11.8,2.312,2.295,.089,'lantern')
        for y in (4.119,6.155):
            front.b(h.shade,x,y,11.261,1.469,.07,.307,'lantern')
            for j in range(3):
                front.b(h.pipe,x,y,11.292+j*.105,1.521,.105,.038,'lantern')
    d.save()


def fansun():
    h=House('fansun','fansun','香港交流图2、地点照6：保留门洞及四柱，替换闭扇投影，右扇外开。沿实测平台铺面复原廊下和内门厅；按旧工程六级踏步均分已测总高。南面及阁楼推定窗扣除对应墙片；南附翼凹廊仅图3可见浅柱。门匾按现版观察文字用 Noto Serif CJK SC 重排。',
            ['north-hk2','poi-n6','north-architect2','north-architect3','north-yun3'])
    d=h.d
    brick='north-fansun-brick'
    warm='north-fansun-shadow'
    white=d.mat('ivory','f2ebdd','灰白抹灰柱帽和檐板')
    red=d.mat('panel','88372a','深朱色门楣')
    header=d.mat('voussoir','b0674e','绛红竖砌过梁')
    h.thicken([k for k in h.parts if k.endswith('-wall') and k not in
               ('beam-line-wall','south-end-7-wall','south-end-11-wall') and not k.startswith('attic-')])
    h.soffits()
    front=h.side(6,1)
    center=h.side(4)
    def cornice(w,low=False):
        w.courses((8.62,.107,.112,warm),(8.727,.085,.174,white),(8.812,.511,.093,h.stone),
                  (9.323,.117,.182,warm),(9.44,.119,.235,white),(9.559,.414,.154,h.stone),
                  (9.973,.097,.281,warm),(10.07,.119,.356,h.stone),(10.189,.082,.382,warm),
                  (10.271,.091,.41,white))
        w.teeth(9.748,.215,.109,.213,-.111,white)
        if low:
            return
        w.courses((12.41,.122,.117,warm),(12.532,.139,.235,h.stone),(12.671,.119,.313,white),
                  (12.79,.218,.123,h.stone),(13.008,.104,.22,warm),(13.112,.148,.291,white),
                  (14.08,.137,.142,h.stone),(14.217,.114,.19,warm),(14.331,.209,.235,white))
        w.teeth(12.862,.323,.127,.132,-.097,white)

    def base(w):
        w.courses((0,1.099,.053,warm),(1.099,.097,.122,h.stone),(1.196,.423,.071,h.stone),
                  (1.619,.074,.11,warm),(1.693,.057,.161,white))
        for x in bays(w.w,max(1,round(w.w/1.28))):
            w.b(h.tile,x,-.061,.091,.014,.03,.96,'pointing')

    def pier(w,x,width=.532):
        w.b(h.stone,x,-.062,1.814,width,.172,6.74,'pier')
        w.b(warm,x,-.167,2.128,width*.671,.074,5.962,'pier')
        w.b(white,x,-.207,2.204,width*.492,.038,5.81,'pier')
        for z,more,t,m in ((1.75,.209,.147,white),(1.897,.099,.111,warm),(2.008,.15,.1,h.stone),
                           (8.142,.102,.129,white),(8.271,.183,.151,warm),(8.422,.283,.198,white)):
            w.b(m,x,-.119,z,width+more,.321,t,'capital')

    def frieze(w,x,width):
        w.b(warm,x,-.045,4.987,width,.125,.926,'panel')
        w.b(h.stone,x,-.105,5.065,width-.119,.068,.767,'panel')
        w.b(warm,x,-.146,5.146,width-.269,.044,.61,'panel')
        for j in (-1,0,1):
            a=x+width*j*.24
            w.prism(white,[(a-.102,5.435),(a,5.261),(a+.102,5.435),(a,5.609)],-.194,.04)
        w.b(white,x,-.107,5.913,width+.193,.261,.091,'panel')

    floors=((1.94,2.42),(6.44,2.13),(10.37,2.04))
    for w,label in ((h.side(6),'south'),(center,'center'),(h.side(2),'north')):
        if label=='center':
            for a,b in ((0,6.82),(17.15,w.w)):
                base(w.segment(a,b))
            cornice(w.segment(0,6.82))
            cornice(w.segment(17.15,w.w))
            w.segment(6.82,17.15).courses((12.41,.147,.162,h.stone),(12.557,.102,.257,white),
                                         (12.659,.468,.107,h.stone),(13.127,.133,.242,white))
            for a,b in ((6.82,8.68),(15.21,17.15)):
                w.segment(a,b).courses((14.08,.137,.142,h.stone),(14.217,.114,.19,warm),(14.331,.209,.235,white))
            for x in (.459,w.w-.459):
                pier(w,x,.635)
        else:
            base(w)
            cornice(w)
            pier(w,.425 if label=='south' else w.w-.431,.742)
        for row in range(1,4):
            for x,z,width,height in w.outline(label+'-windows-'+str(row)+'-infill'):
                w.sill(x,z,width,height,white)
                if row==1:
                    frieze(w,x,width)
                    w.b(header,x,-.045,z+height-.012,width+.175,.135,.22,'header')
                    w.b(white,x,-.074,z+height+.208,width+.275,.195,.081,'header')
    for w in (h.side(3),h.side(5)):
        base(w)
        cornice(w)
        w.pipe(w.w/2,13.131,-.281)
    # Recessed west stair court and returns, including the low southern bay.
    def wall_bays(w,count,levels=3,door=False):
        for j,x in enumerate(bays(w.w,count,.269)):
            width=min(1.572,(w.w-.538)/count-.488)
            for row,(z,t) in enumerate(floors[:levels]):
                if row==0 and door and j==count//2:
                    w.light(x,.174,width,3.194,cols=4,door=True,trim=warm)
                    w.canopy(x,3.645,width+.727,.97)
                    w.steps('courtyard',x,width+.355,[.174],.659)
                else:
                    w.light(x,z,width,t,cols=3 if width>1.18 else 2,rows=4,trim=warm,
                            head=header if row==0 else h.stone,glass=h.glint if (row+j)%4==0 else h.pane)
            frieze(w,x,width)
    for i,n in ((0,3),(1,8),(12,3),(13,1),(14,2),(15,1),(16,3),(17,1),(18,2),(19,1),(10,1)):
        w=h.side(i)
        low=i==10
        if i==16:
            for a,b in ((0,(w.w-1.748)/2),((w.w+1.748)/2,w.w)):
                base(w.segment(a,b))
        else:
            base(w)
        cornice(w,low)
        wall_bays(w,n,2 if low else 3,door=i==16)
        w.fill(brick,10.37 if low else 14.54,'return-'+str(i))
        if i in (0,1,12,14,18):
            for x in (.41,w.w-.41):
                pier(w,x,.415)
            w.pipe(.694,13.211,-.31)
    for i,n in ((7,2),(11,2)):
        w=h.side(i)
        base(w)
        cornice(w)
        wall_bays(w,n,2)
        w.recut(f'south-end-{i}-wall')
        for x,z,width,height in w.outline('south-end-'+str(i)+'-window-infill'):
            w.sill(x,z,width,height,white)
        w.pipe(w.w-.451,13.097,-.303)
        pier(w,.343)
    raised=h.side(10,7)
    raised.courses((12.41,.215,.133,h.stone),(12.625,.16,.233,white),(13.06,.2,.171,h.stone),
                   (14.08,.203,.116,warm),(14.283,.257,.189,white))
    for x,z,width,height in raised.outline('south-end-10-window-infill'):
        raised.sill(x,z,width,height,white)
    annex=h.side(9)
    east=h.side(8)
    for w in (annex,east):
        base(w)
        cornice(w,True)
        for x in (.566,w.w-.748):
            pier(w,x,.437)
    # Deep shadow between the two surveyed piers, not a bank of floating lights.
    recessed=annex.segment(1.3,7.72,1.194)
    wall_bays(recessed,3,2)
    recessed.fill(brick,8.62,'recess',z=1.75)
    for x in (1.357,7.663):
        annex.b(warm,x,.694,1.75,.114,1.025,6.87,'recess')
    for z in (1.644,8.62):
        annex.b(h.stone,4.51,.704,z,6.42,.978,.106,'recess')
    for j in range(2):
        for x,z,width,height in east.outline('annex-east-light-'+str(j)+'-infill'):
            east.sill(x,z,width,height,white)
    # Existing landing and tall Ionic shafts remain at their original coordinates.
    porch=front.segment(15.11,25.43)
    porch.mitres=(1,1)
    cornice(porch,True)
    for x in (0,porch.w):
        side=Wall(h,porch.p(x,0 if x else 2.002,0),porch.p(x,1.954 if x else 0,0))
        side.mitres=(1,0) if x else (0,1)
        cornice(side,True)
    front.steps('portico',20.225,5.87,[.19,.38,.57,.76,.95,1.14],.337,cheeks=True)
    landing=h.parts['landing'].geometry['outer']
    d.poly('landing-walk',None,landing,z=1.14,role='walkable')
    front.b(white,20.27,-.029,1.046,10.37,.093,.076,'base')
    for x in (15.58,18.09,22.4,24.96):
        front.b(h.stone,x,.285,8.271,.893,.867,.204,'capital')
        front.b(white,x,.285,8.475,1.025,1.036,.145,'capital')
        for s in (-1,1):
            a=x+s*.32
            def coil(t):
                r=.158-t*.0061
                return (a+s*r*cos(t*.516),-.056,8.35+r*sin(t*.516))
            for j in range(21):
                front.rod(warm,coil(j),coil(j+1),.022,5,'scroll')
    for x in (16.78,20.255,23.63):
        front.b(h.pipe,x,1.172,8.488,.522,.4,.133,'lamp')
        front.b(h.lamp,x,1.172,8.439,.413,.326,.062,'lamp')
    axis,z,width,t=center.outline('center-door-infill')[0]
    d.omit('center-door-infill','center-door-board','center-door-lattice','center-wall-contact')
    center.passage('portal-',axis-.995,axis+.995,z,3.22,14.54,.215)
    center.lobby('portico',axis,z,3.847,3.31,4.953,white)
    d.box('threshold',h.stone,(2.62,.134,.09),center.p(axis,-.066,1.14),center.angle)
    d.box('threshold-walk',None,(2.62,.134,.09),center.p(axis,-.066,1.14),center.angle,role='walkable')
    center.b(h.pane,axis,.126,3.234,2.022,.042,1.266,'transom')
    for k in range(7):
        center.b(h.frame,axis+(k-3)*.332,.082,3.231,.042,.098,1.264,'transom')
    for h0 in (3.22,3.851,4.468):
        center.b(h.frame,axis,.079,h0,2.044,.112,.061,'transom')
    center.b(white,axis,.087,4.501,1.999,.258,z+t-4.501,'header')
    for s in (-1,1):
        center.b(white,axis+s*1.145,.083,z,.291,.251,t,'portal')
        start=center.p(axis-.994,.103,0) if s<0 else center.p(axis+.837,-.866,0)
        end=center.p(axis-.012,.103,0) if s<0 else center.p(axis+.994,.103,0)
        leaf=Wall(h,start,end)
        a=leaf.w/2
        leaf.b(h.frame,a,0,z,leaf.w,.091,.75,'leaf')
        leaf.b(h.shade,a,-.046,z+.086,leaf.w-.152,.053,.551,'leaf')
        leaf.b(h.frame,a,-.078,z+.137,leaf.w-.249,.027,.445,'leaf')
        leaf.b(h.pane,a,0,z+.75,leaf.w-.078,.043,1.229,'leaf')
        for i in range(4):
            leaf.b(h.frame,.043+i*(leaf.w-.086)/3,0,z+.747,.062,.094,1.239,'leaf')
        for i in range(5):
            leaf.b(h.frame,a,0,z+.733+.296*i,leaf.w-.01,.102,.059,'leaf')
        leaf.handle(leaf.w-.095 if s<0 else .095,z+.942,-.084)
        leaf.stop('leaf-l' if s<0 else 'leaf-r',a,0,z,leaf.w,.091,1.99)
        center.b(white,axis+s*1.465,-.099,1.14,.212,.281,3.612,'portal')
        center.b(warm,axis+s*2.783,-.148,1.14,.519,.338,3.981,'portal')
    center.b(white,axis,-.157,4.751,3.239,.399,.197,'portal')
    center.b(red,axis,-.194,5.068,3.229,.311,.691,'tablet')
    center.inscription(axis,-.361,5.401,'我是爱南开的',.367,.472)
    for z in (5.061,5.723):
        center.b(h.brass,axis,-.341,z,3.286,.077,.042,'tablet')
    # Projecting crown around, not over, the existing right-to-left name.
    for z,w,t in ((13.817,6.19,.169),(14.973,6.128,.095),(15.068,6.319,.159),(15.227,6.416,.113)):
        center.b(white,axis,-.056,z,w,.266,t,'attic')
    for s in (-1,1):
        for j in range(3):
            center.b(h.stone,axis+s*(2.921-j*.156),-.067,13.986,.123,.202,.987,'attic')
    center.rod(h.pipe,(axis,.572,14.904),(axis,.572,18.192),.052,10)
    center.b(warm,axis,.574,14.54,.387,.388,.447,'flag')
    # Fit the roof rooms to each measured, sometimes oblique, perimeter.
    for i in range(3):
        roof=h.parts['roof-'+str(i)]
        perimeter=roof.geometry['outer']
        top=roof.position[2]
        for j,(a,b) in enumerate(zip(perimeter,perimeter[1:]+perimeter[:1])):
            w=Wall(h,a,b)
            w.courses((top-.284,.164,.114,h.stone),(top-.12,.12,.165,white))
            key=f'attic-{i}-{j}-wall'
            if w.w>3.4:
                for x in bays(w.w,round(w.w/2.7),.212):
                    w.light(x,14.921,1.106,.826,cols=2,rows=2)
                w.recut(key)
            else:
                h.thicken([key])
    # Low vents beside the stair rooms, well inside the surveyed deck.
    for x,y in ((4.2,19.5),(8.2,5.7),(28.1,7.21),(36.8,18.21)):
        front.b(warm,x,y,14.54,1.264,.974,.365,'vent')
        front.b(h.pipe,x,y,14.905,1.092,.841,.259,'vent')
        front.b(h.tile,x,y,15.164,1.296,1.078,.096,'vent')
    d.save()


def _covered_walk(west):
    """Open grey-tile walk: longitudinal run, dining return and plaza crosshead."""
    h,d=west.h,west.d
    paint=d.mat('iron','394448','青灰色方柱、斜撑和挂落',.53,.18)
    underside=d.mat('vermilion','683732','廊下暗红木椽')
    slate=d.mat('pantile','63635e','筒瓦和圆当')
    shadow=d.mat('fascia','242b2a','挂落阴刻和封边')
    paving=d.mat('paver','afa69a','浅灰石板廊面')
    # Distances from the west gable; the side run fits the strip between the
    # dining steps (u=11.26) and the playing court (u=16.01).
    y=-10.1
    junction=13.68
    south=35.6
    radius=1.39
    pitch=.33
    post=1.097
    ridge=3.703
    eave=ridge-pitch*radius

    def run(name,a,b,stations,*,junctions=(),branch=False,cap=False):
        w=Wall(h,a,b)
        length=w.w
        depth=length if cap else length-2.415/2
        w.b(paving,depth/2,0,-.075,depth,2.415,.114,'walk')
        d.box('path-'+name,None,(depth,2.415,.114),w.p(depth/2,0,-.075),w.angle,role='walkable')
        for x in bays(depth,round(depth/.794)):
            w.b(h.tile,x,0,.039,.013,2.415,.002,'joint')
        for j,x in enumerate(stations):
            w.b(paint,x,0,2.764,.154,2.41,.174,'tie')
            for sign in (-1,1):
                v=sign*post
                w.b(paint,x,v,.082,.159,.159,2.769,'column')
                w.stop(f'{name}-post-{j}-{1+sign}',x,v,.039,.159,.159,2.812)
                w.b(shadow,x,v,.035,.207,.207,.047,'foot')
                w.rod(paint,(x,v,2.266),(x,.553*sign,2.801),.042,4,'brace')
                for s in (-1,1):
                    if .06<x+s*.506<length-.06:
                        w.rod(paint,(x,v,2.319),(x+s*.506,v,2.812),.041,4,'brace')

        for sign in (-1,1):
            # The two pitched planes meet in a valley at each perpendicular
            # junction. Shorten the last rafters along the same diagonal.
            def end(x):
                if branch:
                    return min(radius,length-x)
                return min([radius]+[abs(x-u) for u,s in junctions if s==sign])
            breaks=[0,length]
            if branch:
                breaks.append(length-radius)
            for u,s in junctions:
                if s==sign:
                    breaks.extend((u-radius,u,u+radius))
            breaks=sorted({x for x in breaks if 0<=x<=length})
            for l,r in zip(breaks,breaks[1:]):
                strip=[(l,0),(r,0)]
                if end(r)>.0001:strip.append((r,end(r)))
                if end(l)>.0001:strip.append((l,end(l)))
                if sign<0:strip.reverse()
                count=len(strip)
                verts=[w.p(x,sign*v,ridge-pitch*v-z) for z in (0,.102) for x,v in strip]
                faces=[list(range(count)),list(reversed(range(count,count*2)))]
                faces.extend([i,i+count,(i+1)%count+count,(i+1)%count] for i in range(count))
                d.solid(slate,verts,faces,'tiled-roof')
                if min(end(l),end(r))<radius-.001:
                    if not (branch or cap):
                        w.rod(h.tile,(l,sign*end(l),ridge-pitch*end(l)+.018),
                              (r,sign*end(r),ridge-pitch*end(r)+.018),.058,7,'valley')
                    continue
                mid=(l+r)/2
                w.b(paint,mid,sign*1.104,2.832,r-l,.172,.31,'plate')
                w.b(shadow,mid,sign*1.257,eave-.289,r-l,.131,.197,'fascia')
                w.b(paint,mid,sign*1.295,eave-.154,r-l-.024,.163,.076,'fillet')
                for x in bays(r-l,round((r-l)/.114)):
                    x+=l
                    w.b(paint,x,sign*1.332,eave-.285,.098,.036,.148,'valance')
                    w.rod(paint,(x,sign*1.306,eave-.302),(x,sign*1.348,eave-.302),.049,7,'valance')
            for x in bays(length,round(length/.189)):
                reach=end(x)
                if reach<.036:continue
                z=ridge-reach*pitch
                w.rod(slate,(x,0,ridge+.014),(x,reach*sign,z+.014),.061,7,'cover')
                w.rod(underside,(x,.013*sign,ridge-.131),(x,reach*sign,z-.131),.041,5,'rafter')
                if reach>=radius-.001:
                    w.rod(h.tile,(x,sign*(radius-.016),z+.014),(x,sign*(radius+.032),z+.014),.071,8,'disc')
            if not cap:
                w.rod(h.tile,(0,0,ridge+.052),(0,sign*radius,eave+.052),.078,8,'barge')
        w.rod(h.tile,(-.056,0,ridge+.041),(length+.041,0,ridge+.041),.091,9,'ridge')
        if not branch:
            w.rod(underside,(-.029,0,ridge-.154),(length+.029,0,ridge-.154),.072,6,'ridge-pole')
        for x in (0,length) if cap else (0,):
            inset=.061 if not x else length-.061
            face=[w.p(inset,v,z) for v,z in ((-radius,2.89),(radius,2.89),(radius,eave),(0,ridge),(-radius,eave))]
            d.face(paint,face if x else face[::-1],'gable')

    first=-9.48
    spine=west.segment(first,south,y)
    n=junction-first
    stations=[*np.linspace(.31,n-post,8),*np.linspace(n+post,spine.w-post,7)[:-1]]
    run('spine',spine.a,west.p(south,y,0),stations,junctions=[(n,-1),(spine.w,-1),(spine.w,1)])
    run('return',west.p(junction,-38.1,0),west.p(junction,y,0),
        np.linspace(.346,23.45,8),branch=True)
    run('head',west.p(south,y-3.719,0),west.p(south,y+3.719,0),
        [.31,3.719-post,3.719+post,7.128],cap=True,junctions=[(3.719,1)])


def _hall_doors(h,east,west,door,sand,lintel):
    d=h.d
    red=d.mat('lacquer','753036','旧红漆门芯',.46)
    # Source jamb sheets overhang each aperture by 120 mm. The measured holes
    # in the wall and apron already stop on the correct lines; keep both.
    d.omit('east-jamb','east-doors-infill','east-doors-lattice','east-wall-contact')
    start=0
    for j,(x,z,w,t) in enumerate(east.outline('east-doors-infill')):
        left,right=x-w/2,x+w/2
        east.stop(f'entry-wall-{j}',(start+left)/2,.169,0,left-start,.338,13.56)
        east.stop(f'entry-head-{j}',x,.169,z+t,w,.338,13.56-z-t)
        east.stop(f'entry-leaves-{j}',x,.268,z,w,.091,t)
        start=right
        east.b(h.frame,x,.259,3.119,w,.115,.471,'head')
        east.b(door,x,.191,3.078,w-.021,.106,.097,'rail')
        east.b(h.shade,x,.182,3.214,w-.184,.073,.298,'transom')
        east.b(h.brass,x,.119,z+.004,w,.207,.029,'threshold')
        for s in (-1,1):
            u=x+s*w/4
            east.b(sand,x+s*(w/2+.087),-.066,z,.169,.244,t,'jamb')
            east.b(door,u,.268,z,w/2-.006,.091,2.931,'leaf')
            # Two recessed fields per leaf, square shoulders at clipped corners.
            for bottom,span in ((.389,.734),(1.324,1.558)):
                a=w/4-.116
                b=bottom+span
                points=[(u-a+.081,bottom),(u+a-.081,bottom),(u+a-.081,bottom+.081),
                        (u+a,bottom+.081),(u+a,b-.081),(u+a-.081,b-.081),(u+a-.081,b),
                        (u-a+.081,b),(u-a+.081,b-.081),(u-a,b-.081),(u-a,bottom+.081),
                        (u-a+.081,bottom+.081)]
                east.prism(red,points,.191,.04,'panel')
                for p,q in zip(points,points[1:]+points[:1]):
                    extension=.006/dist(p,q)
                    x1,z1=lerp(p,q,-extension)
                    x2,z2=lerp(p,q,1+extension)
                    east.rod(h.frame,(x1,.178,z1),(x2,.178,z2),.015,6,'moulding')
            east.handle(x+s*.132,1.251,.146)
        east.b(h.frame,x,.198,z+.017,.039,.072,2.924,'meeting')
    east.stop('entry-wall-3',(start+east.w)/2,.169,0,east.w-start,.338,13.56)

    # Retain the exact arched outline, red lattice and two glass panels, but
    # recess them as one unit and remove the red backing behind the glass.
    key='west-arched-2-infill'
    x,z,w,t=west.outline(key)[0]
    d.omit(key,'west-wall-contact')
    west.passage('stage-wall-',x-w/2,x+w/2,z,z+t,13.82,.215)
    west.stop('stage-leaves',x,.121,z,w,.062,t)
    for k in ('west-arched-2-lattice','west-door-glass','west-fanlight'):
        p=h.parts[k]
        d.omit(k)
        d.solid(p.material_id,[(a-west.j*.143,b+west.i*.143,c) for a,b,c in p.geometry['vertices']],
                p.geometry['faces'],'stage-sash')
    west.b(red,x,.151,z,w,.064,.851,'bottom')
    west.b(h.frame,x,.148,3.01,w-.016,.059,.09,'rail')
    for s,(u,b,width,height) in zip((-1,1),west.outline('west-door-glass')):
        west.b(red,u+s*(width/2+.036),.151,b,.074,.063,height,'stile')
        west.b(red,u,.102,z+.113,width-.036,.073,.613,'door-panel')
        west.b(door,u,.056,z+.171,width-.168,.036,.485,'door-panel')
    west.b(h.frame,x,.14,z+.839,.098,.062,1.081,'stile')
    for s in (-1,1):
        west.handle(x+s*.111,1.979,.039)
    west.b(h.frame,x,.111,3.056,w,.103,.066,'transom')


def ruiting():
    h=House('ruiting','heritage','据住建图6、7、津云图6与 alumni-24 图15，保留已测门洞、门底及墙裙缺口，替换伸入洞口的门套投影，三樘东门、雨篷前脸和西门格扇分层，南北侧门切断勒脚和配墙；按照片表现闭门。沿礼堂西墙至球场北边补青瓦廊，视频59.9/266.9/277.8秒、anniv24图28与tour25图25/26见横接、方柱、斜撑及挂落；路径、柱距、转折及纵深为推定，非实测。',
            ['north-architect6','north-architect7','north-yun6','north-yun3','alumni-24-15','nk-walk-599','nk-walk-2669','nk-walk-2778','anniv24-28','tour25-25','tour25-26'])
    d=h.d
    brick='north-ruiting-grey'
    lintel='north-ruiting-lintel'
    door='north-ruiting-door'
    metal='north-ruiting-metal'
    sand=d.mat('cement','c9c2b6','浅米灰水刷石线脚')
    shadow=d.mat('course','77716a','青灰砖压缝和勒脚')
    h.thicken([k for k in h.parts if k.endswith('-wall') and k not in
               ('roof-seam-wall','ridge-step-wall','raised-coping-wall','east-wall','south-main-wall','east-return-4-wall')])
    h.thicken(['east-wall'],.338)
    h.soffits()
    east,west=h.side(6),h.side(0)
    south,north=h.side(9),h.side(3)
    backstage=h.side(1)
    back_south=h.side(11)
    def socle(w,z=1.08):
        w.courses((.016,z-.186,.071,h.stone),(z-.17,.08,.103,shadow),(z-.09,.09,.153,sand))

    def tower(w,x,z,top):
        w.b(h.stone,x,-.079,z,.445,.183,top-z-.028,'pier')
        w.b(sand,x,-.171,z+.066,.223,.139,top-z-.143,'pier')
        for j in range(3):
            w.b(h.stone,x,-.221,top-.502+j*.173,.353+j*.053,.201,.104,'key')
        w.b(lintel,x,-.212,top-.671,.329,.094,.111,'key')

    # Tall southern lights and the shorter backstage windows keep their exact
    # individual surveyed heights. New northern bays use the opposite return.
    for w in (south,north):
        exits=(8.925,16.36,23.8) if w is north else (7.391,16.246,23.574)
        last=0
        for x in exits:
            socle(w.segment(last,x-1.046))
            last=x+1.046
        socle(w.segment(last,w.w))
        w.courses((4.32,.101,.074,shadow),(4.421,.148,.129,h.stone),(11.106,.134,.08,h.stone),
                  (11.24,.062,.116,sand),(11.94,.186,.096,h.stone),(12.126,.614,.061,h.stone),
                  (12.74,.103,.109,shadow),(12.843,.147,.15,h.stone),(12.99,.09,.204,sand))
        for x in (.379,w.w-.379):
            w.pipe(x,12.923,-.221)
        if w is north:
            piers=bays(w.w,8,1.48)
        else:
            # Put pilasters on the masonry between lights, not over glass.
            lights=sorted(w.outline('south-main-hall-infill')+w.outline('south-main-upper-infill'))
            piers=[(x+width/2+u-span/2)/2 for (x,_,width,_),(u,_,span,_) in zip(lights,lights[1:])]
        for x in piers:
            tower(w,x,4.569 if any(abs(x-u)<1.36 for u in exits) else 1.08,11.24)
        for x in exits:
            w.light(x,.171,1.899,2.923,cols=4,door=True,glass=h.glint,trim=sand)
            w.canopy(x,3.242,2.574,1.321)
            w.steps('exit-'+('n' if w is north else 's')+str(round(x)),x,2.196,[.171],.88)
    for i,x in enumerate(bays(north.w,7,3.36)):
        north.light(x,5.164,1.384,1.864,cols=2,rows=3,trim=h.stone)
        north.light(x,9.128,1.384,1.237,cols=2,rows=2,trim=h.stone,glass=h.glint if i%3==0 else h.pane)
    north.fill(brick,12.7,'north-wall')
    south.recut('south-main-wall')
    # Flat roof steps down at the surveyed oblique light strip.
    north.b(brick,(north.w-8.27)/2,.115,12.7,north.w-8.305,.23,.369,'attic')
    for key in ('south-main-hall-infill','south-main-upper-infill'):
        for x,z,width,height in south.outline(key):
            south.sill(x,z,width,height,sand)
            south.b(h.stone,x,-.092,z+height-.011,width+.346,.206,.18,'header')
    for j in range(3):
        for x,z,width,height in back_south.outline('south-west-side-'+str(j)+'-infill'):
            back_south.sill(x,z,width,height,sand)
            back_south.b(h.stone,x,-.049,z+height-.011,width+.191,.134,.117,'header')
    for w in (back_south,backstage,h.side(10),h.side(2)):
        socle(w,.82)
        w.courses((4.441,.251,.062,h.stone),(4.692,.125,.146,sand),(11.94,.412,.081,h.stone),
                  (12.352,.089,.121,shadow),(12.441,.166,.145,h.stone),(12.607,.093,.19,sand))
    for x in bays(backstage.w,3,.434):
        for z,t in ((1.082,2.394),(6.295,2.372),(9.861,1.771)):
            backstage.light(x,z,1.12,t,cols=2,rows=3)
    backstage.fill(brick,12.7,'north-stage')
    for w in (back_south,backstage):
        w.pipe(w.w-.174,12.525,-.171)
    for w in (h.side(8),h.side(7),h.side(5),h.side(4)):
        socle(w)
        w.courses((10.738,.61,.08,h.stone),(11.348,.08,.113,sand),
                  (12.338,.594,.113,h.stone),(12.932,.148,.193,sand))
    for w in (h.side(8),h.side(4)):
        for x in (w.w*.181,w.w*.814):
            tower(w,x,1.08,11.341)
    ret=h.side(4)
    ret.light(2.113,8.99,1.104,1.15,cols=2,rows=2)
    ret.recut('east-return-4-wall')
    # Three individually measured projecting awnings and repeated fluted piers.
    east.courses((10.71,.104,.11,h.stone),(11.541,.149,.146,sand),(12.46,.164,.112,h.stone),
                 (13.332,.097,.156,shadow),(13.429,.131,.208,sand))
    for x,z,width,height in east.outline('east-pier'):
        east.b(h.stone,x,-.078,z,width,.175,height,'pilaster')
        east.b(lintel,x-width*.264,-.143,z+.069,.037,.079,height-.137,'pilaster')
    for x in (.63,6.598,12.569,18.413):
        tower(east,x,1.08,11.623)
    for x,z,width,height in east.outline('east-lights-infill'):
        east.sill(x,z,width,height,sand)
        east.b(sand,x,-.091,z+height-.011,width+.241,.241,.158,'header')
    _hall_doors(h,east,west,door,sand,lintel)
    # Place the measured canopy silhouette at its leading edge. The carved
    # meanders and pendant lamps follow the actual three independent widths.
    for k in ('east-canopy-0','east-canopy-1','east-canopy-2','east-shelf','east-canopy-border'):
        p=h.parts[k]
        d.omit(k)
        d.solid(p.material_id,[(a+east.j*1.455,b-east.i*1.455,c) for a,b,c in p.geometry['vertices']],
                p.geometry['faces'],'canopy-front')
    for j in range(3):
        a,_,width,_=east.outline('east-canopy-'+str(j))[0]
        east.b(h.stone,a,-.741,3.59,width,1.513,.306,'canopy')
        east.b(lintel,a,-.745,3.896,width-.133,1.508,.361,'canopy')
        east.b(h.pipe,a,-.754,3.549,.377,.347,.051,'lamp')
        east.rod(h.lamp,(a,-.754,3.459),(a,-.754,3.557),.121,12,'lamp')
        for s in (-1,1):
            east.b(sand,a+s*(width/2-.091),-.738,3.89,.127,1.469,.469,'canopy')
            for z in (4.33,4.408):
                east.rod(sand,(a+s*.528,-1.526,z),(a,-1.526,z+.205),.029,6,'meander')
        for u in bays(width,12,.139):
            motif=[(-.102,0),(.102,0),(.102,.034),(-.069,.034),(-.069,.185),
                   (.069,.185),(.069,.101),(.011,.101),(.011,.147),(-.022,.147),
                   (-.022,.066),(.102,.066),(.102,.22),(-.102,.22)]
            east.prism(sand,[(a+u-width/2+dx,3.969+t) for dx,t in motif],-1.549,.056,'meander')
    east.steps('main-terrace',9.516,18.988,[.042,.084,.127,.17],.367,1.646,True)
    for x in (.142,18.88):
        east.b(shadow,x,-.834,.012,.274,1.69,.427,'terrace')
        east.b(sand,x,-.832,.439,.313,1.736,.083,'terrace')
    # West stepped parapet, high horizontal courses, red door and five arches.
    socle(west.segment(0,11.964),1.47)
    socle(west.segment(14.628,west.w),1.47)
    west.courses((4.458,.091,.083,shadow),(4.549,.427,.075,h.stone),(4.976,.204,.169,sand),
                 (9.28,.098,.103,shadow),(9.378,.644,.071,h.stone),(10.022,.188,.149,sand),
                 (11.01,.11,.091,shadow),(11.12,.654,.089,h.stone),(11.774,.166,.168,sand),
                 (12.568,.132,.188,h.stone))
    for x in (.49,1.72,6.874,19.68,24.933,26.097):
        west.b(shadow,x,-.072,1.47,.101,.206,10.429,'pier')
        west.b(h.stone,x+.096,-.087,1.47,.091,.216,10.429,'pier')
    for x1,x2,z in ((.48,6.34,12.7),(6.85,19.74,13.82),(20.29,26.14,12.7)):
        west.b(sand,(x1+x2)/2,.047,z-.106,x2-x1,.445,.149,'coping')
    for key in ('west-lower-sides-infill','west-middle-infill','west-upper-infill'):
        for x,z,width,height in west.outline(key):
            west.sill(x,z,width,height,sand)
            if key!='west-upper-infill':
                west.b(h.stone,x,-.069,z+height-.011,width+.243,.172,.124,'header')
    for j in range(5):
        x,z,w,t=west.outline('west-arched-'+str(j)+'-infill')[0]
        west.ring(sand,x,3.10,w/2+.137,1.075,.088,-.128,.152)
        for s in (-1,1):
            west.b(h.stone,x+s*(w/2+.102),-.057,z,.179,.138,3.1-z,'jamb')
            west.b(sand,x+s*(w/2+.145),-.121,3.015,.281,.252,.147,'key')
        if j==2:
            west.steps('stage',x,2.133,[.162,.317,.469,.626,.784,.946,1.09],.31,.538,True)
        else:
            west.b(sand,x,-.115,1.339,w+.387,.277,.147,'sill')
    # North shoulder is the missing fourth face of the irregular raised roof.
    p0,p1,p2,p3=h.parts['raised-west-slope'].geometry['vertices']
    d.face(metal,[p1,(*p1[:2],12.7),(*p2[:2],12.7),p2],'hip')
    for a,b in ((p0,p3),(p1,p2),(p2,p3),(p0,p1)):
        d.rod(h.tile,a,b,.094,8,'hip')
    for j in range(1,37):
        t=j/37
        d.rod(h.tile,lerp(p0,p1,t),lerp(p3,p2,t),.031,5,'standing-seam')
    _covered_walk(west)
    for x in bays(30.177,39):
        east.b(h.tile,x-5.727,12.261,13.08,.029,19.973,.041,'roof-joint')
    for y in (5.494,16.682):
        for x in (-3.617,21.43):
            east.b(shadow,x,y,13.067,1.312,1.176,.239,'vent')
            east.b(h.pipe,x,y,13.306,1.134,.973,.319,'vent')
            east.b(metal,x,y,13.625,1.389,1.228,.086,'vent')
    d.save()


if __name__=='__main__':
    boling()
    north()
    fansun()
    ruiting()
