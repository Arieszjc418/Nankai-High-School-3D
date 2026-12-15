"""Inferred street entrances and usable stair returns in the surveyed East Gate frame."""
from math import atan2, ceil, cos, dist, pi, sin, sqrt

from campus_studio.core import STUDIO, atomic, read
from campus_studio.detail import Detail
from campus_studio.inscription import BRUSH_CREDIT, brush


SITE = read(STUDIO / 'survey/LinkSite.json')
CROSS = SITE['crossing']
SPAN, SOUTH, NORTH, LEVEL, EAVE, RISE, PIER = CROSS['values'][:7]
HALF = CROSS['inputs'][8] / 2
N, S = Detail.way(315909339)
ANGLE = atan2(S[0]-N[0], N[1]-S[1])
BRIDGE = ('以 LinkSite.json 的桥面、拱棚与坡折线及 W315909339 为准；参照 Beiyuan-011/work/bridge.py '
          '的回折梯、管栏、拱肋、灯具及 archive/retired-model-20261214T125448Z/north.py landing 组。'
          '不沿用旧位姿或对称复制：两端分别衔接四支路线；地坪、踏步、承重体系及漫游碰撞为推定。')
FENCE = ('按现版 OSM 控制与实证构件，参考 Beiyuan-011/work/rim.py wall、南门段，'
         'archive/retired-model-20261214T125448Z/grounds.py fence 与 entrances 的柱帽、栅间距、门扇。')


class Frame:
    def __init__(self, origin, angle, sign=1):
        self.origin, self.angle, self.sign = origin, angle, sign
        self.c, self.s = cos(angle), sin(angle)

    def __call__(self, x, y, h=0.):
        y *= self.sign
        return self.origin[0]+self.c*x-self.s*y, self.origin[1]+self.s*x+self.c*y, h

    def xy(self, x, y):
        return self(x, y)[:2]

    def along(self, point):
        return (point[0]-self.origin[0])*self.c + (point[1]-self.origin[1])*self.s


def segment(a, b):
    return Frame(a, atan2(b[1]-a[1], b[0]-a[0]))


def plate(d, name, points, role='collision'):
    d.mesh(name, None, points, [list(range(len(points)))], role)


def path(d, name, p, left, right, start, end, z=0.):
    plate(d, name, [p(x,y,z) for x,y in ((left,start),(right,start),(right,end),(left,end))], 'walkable')


def wall_stop(d, name, a, b, height):
    plate(d, name, [a,b,(*b[:2],b[2]+height),(*a[:2],a[2]+height)])


def _bridge_signs(d, p):
    """The reader's right is north on the east face and south on the west face."""
    panel = d.mat('enamel','bcd7da','浅青面板，材质推定',.45,.12)
    rim = d.mat('rim','995f49','铜褐窄边及挂件，材质推定',.46,.36)
    ink = d.mat('ink','30334f','校训深色金属字，材质推定',.4,.24)
    blue = d.mat('seal','36859a','蓝青烤漆徽面，材质推定',.41,.28)
    white = d.mat('porcelain','f2efe6','八角徽浅色衬板，材质推定',.45)
    # Reuse the photographed, traced 開南 cut-outs rather than substitute type.
    seal = next(c['value']['geometry'] for c in read(STUDIO/'evidence/south-east-gate.json')['claims']
                if c['field']=='geometry.open-seal')
    points = [(EAST.along(v),v[2]) for v in seal['vertices']]
    bottom, top = min(z for x,z in points), max(z for x,z in points)
    logo = [(x*.714,(z-(bottom+top)/2)*.714) for x,z in points]
    star = [(r*cos(i*pi/8),r*sin(i*pi/8)) for i in range(16)
            for r in [.838 if i%2==0 else .643]]

    def relief(mat, triangles, start, thick, group):
        # Index shared triangle corners; extrude only exterior and counter edges.
        indices, vertices, faces, edges = {}, [], [], set()
        for triangle in triangles:
            for point in triangle:
                if point not in indices:
                    indices[point] = len(vertices)
                    vertices.extend(at(*point,x) for x in (start,start+thick))
            a,b,c = triangle
            if (b[0]-a[0])*(c[1]-a[1]) < (b[1]-a[1])*(c[0]-a[0]):
                b,c = c,b
            i,j,k = (indices[v] for v in (a,b,c))
            faces.extend(((k,j,i),(i+1,j+1,k+1)))
            for u,v in ((i,j),(j,k),(k,i)):
                if (v,u) in edges:
                    edges.remove((v,u))
                else:
                    edges.add((u,v))
        faces.extend((u,v,v+1,u+1) for u,v in sorted(edges))
        d.solid(mat,vertices,faces,group)

    for side in (-1,1):
        def at(u,z,x):
            return p(side*(HALF+x),SPAN/2+side*u,LEVEL+.61+z)
        for z in (-.575,.545):
            d.block(rim,at(0,z,.064),(.078,29.7,.051),ANGLE,'holder')
        for left,right in ((-14.809,-.961),(-.899,.899),(.961,14.809)):
            d.block(panel,at((left+right)/2,-.524,.078),(.05,right-left,1.069),ANGLE,'sign')
        for u in (-14.84,-.93,.93,14.84):
            d.block(rim,at(u,-.524,.079),(.068,.062,1.069),ANGLE,'stiles')
            for z in (-.422,.422):
                d.rod(white,at(u,z,.113),at(u,z,.127),.017,8,'rivets')
        relief(white,(((0,0),star[i-1],star[i]) for i in range(16)),.103,.053,'octagram')
        relief(blue,([logo[i] for i in face] for face in seal['faces']),.156,.033,'seal')
        for offset,text in ((-7.81,'允公允能'),(7.81,'日新月异')):
            for i,ch in enumerate(text):
                cx = offset+(i-1.5)*2.12
                relief(ink,([(cx+.91*x,.91*z) for x,z in triangle] for triangle in brush(ch)),
                       .103,.032,'motto')


def span():
    d = Detail('link-bridge', BRIDGE)
    d.basis(['prior-campus','history-7','history-8','poi-s0','nk-flight-248','alumni-walk-02'],
            BRIDGE+'可见墩身轮廓保留为临街面，补背侧、南墩与板底纵肋。校史图7、8两向可见跨中徽。'
            '2022航拍24.8秒东侧双长匾浅青、褐边、深字，中置八角徽；当时匾文不同，非现状核实。'
            '按校友反馈与本次指定校训从两侧各自左起“允公允能、日新月异”；'
            '借南门poi-s0实描八角開南，尺寸、背面、漆色与安装方式推定。'+BRUSH_CREDIT, None)
    base = Frame(S, ANGLE)
    p = Frame(base.xy(0,SOUTH), ANGLE)
    violet, metal, silver = (d.id+'-'+key for key in ('violet','iron','silver'))
    lamp = d.mat('opal', 'fff1c8', '乳白灯罩', .38)
    trim = d.mat('stripe', 'ebe3d5', '桥缘浅色压条')
    deck = next(c for c in d.asset.components if c.id=='deck-edge').geometry['vertices']
    path(d,'deck-walk',p,-HALF,HALF,-.003,SPAN+.003,LEVEL)
    bottom = deck[0][2]
    # Extrude the exact retained compound silhouette; do not duplicate its front plane.
    profile = next(c for c in d.asset.components if c.id=='visible-pier-profile').geometry
    for tag, y in [('north',PIER), ('south',SPAN-PIER-.95)]:
        vertices = [p(base.along(v),y+dy,v[2]) for dy in (0,.95) for v in profile['vertices']]
        faces = [[i+6 for i in reversed(f)] for f in profile['faces']]
        if tag=='south':
            faces.extend(profile['faces'])
        # Ground and deck already close the bottom and top of the bearing.
        faces.extend((i,i+6,j+6,j) for i,j in ((2,4),(3,5),(5,1),(0,2)))
        pier = d.solid(violet, vertices, faces, 'bearings')
        d.contact(pier, 'deck-edge', [p(x,y+.95,bottom) for x in (-1.8,0.,1.8)])
        d.box(tag+'-pier',None,(1.93,.95,4.59),p(.108,y+.475),ANGLE,'collision')
        d.block(violet,p(.108,y+.475),(2.16,1.22,.36),ANGLE,'footing')
        d.block(trim,p(.108,y+.475,.36),(2.08,1.1,.11),ANGLE,'footing')
        for side in (-1,1):
            for u in (-.53,.1,.73):
                d.block(trim,p(u,y+.475+side*.488,.47),(.052,.026,3.97),ANGLE,'fluting')
    for sign in (-1,1):
        wall_stop(d,'balustrade-'+str(sign+1),p(sign*HALF,0,LEVEL),p(sign*HALF,SPAN,LEVEL),1.23)
        d.block(trim,p(sign*(HALF+.019),SPAN/2,LEVEL-.143),(.038,SPAN,.097),ANGLE,'cornice')
        d.block(violet,p(sign*1.45,SPAN/2,bottom-.18),(.26,2*PIER-SPAN,.18),ANGLE,'joists')
        d.block(silver,p(sign*1.45,SPAN/2,bottom-.224),(.33,2*PIER-SPAN,.044),ANGLE,'joists')
        d.block(silver,p(sign*(HALF-.092),SPAN/2,LEVEL),(.08,SPAN,.051),ANGLE,'kerb')
    for j in range(1,17):
        y = j*SPAN/17
        d.block(silver,p(0,y,LEVEL),(3.94,.024,.004),ANGLE,'joint')
    for y in (.56,4.63,8.96,13.265,17.6,22.325,26.92,31.57):
        d.block(metal,p(0,y,LEVEL+EAVE+RISE-.102),(1.04,.146,.102),ANGLE,'fixtures')
        d.block(lamp,p(0,y,LEVEL+EAVE+RISE-.145),(.98,.118,.043),ANGLE,'fixtures')
    _bridge_signs(d,p)
    d.save()


def railing(d, name, a, b):
    """Posts start within the stringer and meet the continuous top rail."""
    iron, silver = d.id+'-iron', d.id+'-silver'
    length = dist(a[:2],b[:2])
    n = ceil(length/.184)
    for i in range(n):
        t = (i+.5)/n
        x,y,h = (u+(v-u)*t for u,v in zip(a,b))
        d.rod(iron if i%5==0 else silver,(x,y,max(.018,h-.062)),(x,y,h+1.156),.028 if i%5==0 else .014,6,'pickets')
    for h,r in ((.22,.021),(.88,.021),(1.16,.039)):
        d.rod(silver,(*a[:2],a[2]+h),(*b[:2],b[2]+h),r,8,'guard')
    wall_stop(d,name,a,b,1.2)


def barrel(d, a, b, width, crown, stations, *, junction=False, open_side=0):
    """Sheet, ribs and paired posts. At the junction use the measured circular profile."""
    frame = segment(a,b)
    length = dist(a[:2],b[:2])
    half = width/2
    radius = (half*half+crown*crown)/(2*crown)
    sweep = atan2(half,radius-crown)
    count = 18 if junction else 10
    iron, roof = d.id+'-iron', d.id+'-teal'
    def rib(t):
        z = a[2]+(b[2]-a[2])*t+EAVE
        return [frame(length*t,radius*sin(theta),z+crown-radius*(1-cos(theta)))
                for i in range(count+1) for theta in [(2*i/count-1)*sweep]]
    d.solid(roof,rib(0)+rib(1),[(i,i+count+1,i+count+2,i+1) for i in range(count)],'awning')
    for t in stations:
        run = rib(t)
        for u,v in zip(run,run[1:]):
            d.rod(iron,u,v,.031,7,'hoops')
        for side,end in ((-1,run[0]),(1,run[-1])):
            # At a T or U turn the intermediate hoop bears on the eaves.
            # Only the terminal hoop may have legs across an open side.
            if t != stations[-1] and (junction or side == open_side):
                continue
            d.rod(iron,(*end[:2],max(.029,end[2]-EAVE-.111)),(*end[:2],end[2]+.013),.043,8,'uprights')
    for i in (0,count):
        d.rod(iron,rib(0)[i],rib(1)[i],.035,8,'eaves')


def flight(d, name, foot, head, width, count, grip, finish, *, existing=False):
    """One tread per navigation quad; head/foot describe the two level transitions."""
    line = segment(foot,head)
    run, rise = dist(foot[:2],head[:2]), head[2]-foot[2]
    step, dz = run/count, rise/count
    half = width/2
    assert .13 < dz < .2 and step>.245
    def z(t):
        return foot[2]+rise*t
    def pt(i, side, h):
        return line(i*step,side*half,h)
    verts, faces, stops = [], [], []
    violet = d.id+'-violet'
    centers = []
    for i in range(count):
        lo, hi = z(i/count),z((i+1)/count)
        top = [pt(i,-1,hi),pt(i+1,-1,hi),pt(i+1,1,hi),pt(i,1,hi)]
        tread = d.face(finish,top,'steps')
        d.face(violet,[pt(i,-1,lo),pt(i,-1,hi),pt(i,1,hi),pt(i,1,lo)],'risers')
        if not existing:
            under = max(0,lo-.31)
            next_under = max(0,hi-.31)
            for side in (-1,1):
                profile = [pt(i,side,under),pt(i+1,side,next_under),pt(i+1,side,hi),pt(i,side,hi)]
                d.face(violet,profile if side==-1 else profile[::-1],'cheek')
            soffit = [pt(i,1,under),pt(i+1,1,next_under),pt(i+1,-1,next_under),pt(i,-1,under)]
            if next_under>0:
                d.face(violet,soffit,'soffit')
            stops.extend(soffit)
        else:
            # A triangular filler sits above each retained rake edge, not over its face.
            for side in (-1,1):
                cheek = [pt(i,side,lo),pt(i+1,side,hi),pt(i,side,hi)]
                d.face(violet,cheek if side==-1 else cheek[::-1],'cheek')
        d.block(grip,line(i*step+.049,0,hi),(.047,width-.14,.006),line.angle,'nosings')
        centers.append(line((i+.5)*step,0,hi))
        faces.append([len(verts)+j for j in range(4)])
        verts.extend(top)
    d.mesh(name+'-walk',None,verts,faces,'walkable')
    if existing:
        d.contact(tread,'link-bridge/deck-edge',[pt(count,side,head[2]) for side in (-1,0,1)])
        d.contact(tread,'rake-stringer',[pt(i,side,z(i/count)) for i in (1,count-1) for side in (-1,1)])
        for side in (-1,1):
            wall_stop(d,name+str(side+1),pt(0,side,foot[2]),pt(count,side,head[2]),1.2)
    else:
        d.mesh(name+'-underside',None,stops,faces,'collision')
        for side in (-1,1):
            edge = side*(half-.123)
            railing(d,name+'-rail-'+str(side+1),line(0,edge,foot[2]),line(run,edge,head[2]))
        ribs = max(2,ceil(run/1.9))
        barrel(d,foot,head,width-.08,.55,[(i+.08)/(ribs+.16) for i in range(ribs+1)])
    return centers


def landing(d, name, p, x1, x2, y1, y2, h, finish, feet):
    width, depth = x2-x1,y2-y1
    cx,cy = (x1+x2)/2,(y1+y2)/2
    violet, iron = d.id+'-violet', d.id+'-iron'
    slab = d.block(violet,p(cx,cy,h-.31),(width,depth,.28),ANGLE,'landing')
    skin = d.block(finish,p(cx,cy,h-.03),(width,depth,.03),ANGLE,'paving')
    d.contact(skin,slab,[p(cx,cy,h-.03)])
    path(d,name+'-walk',p,x1-.002,x2+.002,y1-.002,y2+.002,h)
    plate(d,name+'-ceiling',[p(x,y,h-.31) for x,y in ((x1,y1),(x1,y2),(x2,y2),(x2,y1))])
    for i,(x,y) in enumerate(feet):
        cap = d.block(iron,p(x,y,h-.51),(.81,.82,.20),ANGLE,'cap')
        tube = d.rod(violet,p(x,y,.31),p(x,y,h-.51),.268,16,'pier')
        pad = d.block(violet,p(x,y),(.73,.74,.31),ANGLE,'pedestal')
        d.contact(slab,cap,[p(x,y,h-.31)])
        d.contact(cap,tube,[p(x,y,h-.51)])
        d.contact(tube,pad,[p(x,y,.31)])
        d.box(name+'-post-'+str(i),None,(.63,.63,h-.31),p(x,y),ANGLE,'collision')
    return slab


def stairs(north):
    side = 'north' if north else 'south'
    d = Detail('link-'+side+'-stairs', BRIDGE + ('北支 W682064903/904。' if north else '南支 W682064918/919，西折短于东折。'))
    d.basis(['prior-campus','alumni-walk-02'],d.observation[1]+
            '按校友对走道内孤柱的纠正，分叉和回折平台只在栏边落柱；中肋跨过通道，接两侧檐杆。', None)
    p = Frame(N if north else S, ANGLE, 1 if north else -1)
    h = CROSS['profile_XZ'][-1 if north else 0][1]
    run = NORTH if north else SOUTH
    finish = d.mat('tread','d1c9b8','细粒预制踏板和平台面层')
    grip = d.mat('grip','716755','踏步防滑嵌条',.56,.28)
    width = 2.64
    y = width/2
    lower = y+(2.91 if north else 4.12)
    outer = lower+y
    crown = landing(d,'branch',p,-HALF,HALF,0,width,h,finish,[(-1.53,1.66),(1.53,1.66)])
    d.contact(crown,'rake-stringer',[p(x,0,h-.31) for x in (-HALF,HALF)])
    barrel(d,p(0,0,h),p(0,width,h),2*HALF,RISE,[.54,.978],junction=True)
    railing(d,'end-guard',p(-HALF,width-.054,h),p(HALF,width-.054,h))
    rake = flight(d,'rake',p(0,0,h),p(0,-run,LEVEL),2*HALF,9 if north else 10,grip,finish,existing=True)
    branches = CROSS[side]['observed_axis_candidates_EN']
    routes = {}
    for way, axis in branches.items():
        sign = 1 if p.along(axis[1])>0 else -1
        name = 'east' if sign>0 else 'west'
        turn = CROSS['mapped_outward_m'][way]
        start = abs(p.along(axis[-1]))
        n1,n2 = ((16,16) if north else ((15,15) if sign>0 else (16,13)))
        mid = h*n1/(n1+n2)
        # Each return landing spans both flights; do not route across their open slot.
        last = turn+2.17
        x1,x2 = sorted((sign*turn,sign*last))
        xc = sign*(turn+1.085)
        landing(d,name,p,x1,x2,0,outer,mid,finish,[(xc,y),(xc,lower)])
        for v,offset in ((y,-1),(lower,1)):
            barrel(d,p(sign*turn,v,mid),p(sign*last,v,mid),width-.08,.55,[.43,.974],
                   open_side=-sign*offset*p.sign)
            edge = v+offset*(y-.055)
            railing(d,name+'-edge-'+str(offset+1),p(sign*turn,edge,mid),p(sign*(last-.055),edge,mid))
        railing(d,name+'-outer',p(sign*(last-.055),.055,mid),p(sign*(last-.055),outer-.055,mid))
        railing(d,name+'-slot',p(sign*(turn+.055),width-.055,mid),p(sign*(turn+.055),lower-y+.055,mid))
        # The wider south return needs a correspondingly wider valley.
        d.face(d.id+'-teal',[p(x,v,mid+EAVE) for x,v in ((x1,width-.04),(x2,width-.04),(x2,lower-y+.04),(x1,lower-y+.04))],'valley')
        for x in (x1,x2):
            d.rod(d.id+'-iron',p(x,width-.04,mid+EAVE),p(x,lower-y+.04,mid+EAVE),.03,8,'valley')
        foot = p(sign*start,lower)
        low = flight(d,name+'-lower',foot,p(sign*turn,lower,mid),width,n1,grip,finish)
        high = flight(d,name+'-upper',p(sign*turn,y,mid),p(sign*HALF,y,h),width,n2,grip,finish)
        routes[name] = [*low,p(xc,lower,mid),p(xc,y,mid),*high,p(0,y,h),*rake]
    d.save()
    return routes


def approaches():
    d = Detail('link-approach', BRIDGE + '沿 W682064905/906/920/921 的桥下出入方向补接两边落地带及缓行铺面。')
    tile = d.mat('flame','b9b09d','火烧面花岗岩')
    edge = d.mat('band','877866','饰带石')
    grate = d.mat('drain','586362','线性排水盖板',.5,.36)
    brass = d.mat('rib','cfab63','防滑触觉提示条')
    for north in (True,False):
        name = 'north' if north else 'south'
        p = Frame(N if north else S,ANGLE,1 if north else -1)
        lower = 4.23 if north else 5.44
        x = p.along(d.way(682064905 if north else 682064920)[1])
        outer = lower+(6.6 if north else 4.6)
        # Slightly raised stone finish is distinct from the site-wide zero-grade surface.
        west,east = sorted(p.along(axis[-1]) for axis in CROSS[name]['observed_axis_candidates_EN'].values())
        a,b = x-west,east-x
        d.block(tile,p(x+(b-a)/2,(outer+lower-1.30)/2),(a+b,outer-lower+1.30,.012),ANGLE,'landing')
        for j in (-1,1):
            u = x-a+.07 if j<0 else x+b-.07
            d.block(edge,p(u,(outer+lower+1.35)/2,.012),(.14,outer-lower-1.35,.009),ANGLE,'border')
        for k in range(1,int(outer-lower)):
            d.block(edge,p(x+(b-a)/2,lower+k,.012),(a+b-.30,.017,.004),ANGLE,'joints')
        for axis in CROSS[name]['observed_axis_candidates_EN'].values():
            u = p.along(axis[-1])
            sign = 1 if u>x else -1
            for i in range(5):
                d.block(brass,p(u-sign*(.12+i*.072),lower,.012),(.036,2.26,.01),ANGLE,'warning')
        d.block(grate,p(x,outer-.23,.012),(1.96,.17,.021),ANGLE,'drain')
        for k in range(-13,14):
            d.block(edge,p(x+.069*k,outer-.23,.033),(.026,.156,.005),ANGLE,'drain')
        path(d,name+'-throat',p,x-a-.12,x+b+.12,lower-1.3,outer+.08)
        if not north:
            path(d,'south-apron',p,-6.3,2.2,outer-.25,outer+9.2)
            # Pass the east turntable on its courtyard side, away from the support column.
            path(d,'dining-bypass',p,.2,10.22,7.12,8.64)
            path(d,'gate-turn',p,9.24,10.21,4.19,7.66)
    d.save()


# Keep the two Erwei Road gates independent: one is in the long southern frontage,
# the other opens west through the short return beside the dining hall.
NORTH_WALL = Detail.way(315909338)
SOUTH_WALL = Detail.way(315909340)
NG = Frame(Detail.node(6387322661),segment(NORTH_WALL[3],NORTH_WALL[5]).angle)
SG = Frame(Detail.node(9861867757),segment(SOUTH_WALL[3],SOUTH_WALL[1]).angle)
PORTAL = SITE['portal']
CX,CY = PORTAL['c_EN_m']
R = PORTAL['radius_m']
EAST = Frame(Detail.node(3220368502),atan2(CX,-CY))


def fence(d, runs, *, stone, coping):
    """Masonry screen or open picket bays, trimmed to their posts, not full-length overlays."""
    iron = d.mat('wrought','354341','墨绿烤漆栅栏',.5,.46)
    base = d.mat('foot','968878','墙脚蘑菇石')
    cap = d.mat('cap','e2dac8','浅石压顶')
    jambs = {tuple(round(u,3) for u in NG.xy(sign*4.91,0)) for sign in (-1,1)} if d.id=='north-south-gate' else set()
    planted = set(jambs)
    for idx,(a,b,solid) in enumerate(runs):
        p = segment(a,b)
        length = dist(a,b)
        bays = ceil(length/(4.7 if solid else 5.25))
        span = length/bays
        high = 3.244 if solid else 2.13
        wall_stop(d,'panel-'+str(idx),(*a,0),(*b,0),high)
        for i in range(bays+1):
            x = span*i
            pos = tuple(round(u,3) for u in p.xy(x,0))
            if pos not in planted:
                planted.add(pos)
                d.block(stone,p(x,0),(.47,.48,high+.052),p.angle,'posts')
                d.block(coping,p(x,0,high+.052),(.51,.52,.073),p.angle,'posts')
                d.block(cap,p(x,0,high+.125),(.58,.58,.111),p.angle,'posts')
            if i==bays:
                continue
            start = x+(.405 if pos in jambs else .235)
            following = tuple(round(u,3) for u in p.xy(x+span,0))
            stop = x+span-(.405 if following in jambs else .235)
            cx,clear = (start+stop)/2,stop-start
            # Leave the invisible ground cap off the battered base at angled returns.
            d.solid(base,[p(u,v,z) for z in (0,.289) for u,v in
                          ((start,-.2055),(stop,-.2055),(stop,.2055),(start,.2055))],
                    [(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)],'socle')
            if solid:
                for z,h,m in ((.289,1.293,stone),(1.582,.158, coping),(1.74,1.504,stone)):
                    d.block(m,p(cx,0,z),(clear,.324,h),p.angle,'screen')
                d.block(cap,p(cx,0,high),(clear,.407,.094),p.angle,'coping')
                continue
            d.block(stone,p(cx,0,.289),(clear,.333,.249),p.angle,'socle')
            d.block(coping,p(cx,0,.538),(clear,.39,.091),p.angle,'coping')
            for z in (.75,1.71,1.91):
                d.block(iron,p(cx,0,z),(clear,.074,.053),p.angle,'rail')
            count = ceil(clear/.235)
            for j in range(count):
                xc = start+(j+.5)*clear/count
                d.block(iron,p(xc,0,.629),(.036,.041,1.401),p.angle,'spindles')
                if j%4==0:
                    d.block(iron,p(xc,0,2.03),(.073,.072,.046),p.angle,'finials')


def street_gate(north):
    d = Detail('north-south-gate' if north else 'south-north-gate',FENCE+(
        'N6387322661 定入口中点，补北院南面连续墙、石柱和内开侧扇。' if north else
        'N9861867757 定入口中点，按天桥东梯与食堂之间的余宽布置内开侧扇与遮雨门楣。'))
    p = NG if north else SG
    half = 3.27 if north else 2.72
    stone = d.mat('stone','d6c7ae' if north else 'd9d6ca','浅色石垛及围墙')
    coping = d.mat('course','ad987f','勒脚腰线')
    bronze = d.mat('metal','414c47','深色门扇',.47,.48)
    brass = d.mat('gold','bd9b63','铜扣与滚边',.38,.66)
    light = d.mat('globe','ffebc8','乳白灯具')
    plum = d.mat('lintel','624753','深紫色金属饰板',.57,.26)
    if north:
        a = NORTH_WALL[:4]+[p.xy(-half-1.64,0)]
        # Clear the projecting south bay of Fansun; its footprint approaches the parcel line.
        b = [p.xy(half+1.64,0),(-37.14,-65.65),NORTH_WALL[7]]
        fence(d,[(u,v,i<2) for i,(u,v) in enumerate(zip(a,a[1:]))]+[(u,v,False) for u,v in zip(b,b[1:])],
              stone=stone,coping=coping)
    height = 4.16 if north else 3.55
    for sign in (-1,1):
        x = sign*half
        for z,width,thick,m in ((0,1.24,.29,coping),(.29,1.04,.49,stone),(.78,1.1,.1,coping),
                               (.88,.94,height-1.17,stone),(height-.29,1.02,.103,coping),
                               (height-.187,1.19,.187,stone),(height,1.26,.109,coping)):
            d.block(m,p(x,0,z),(width,width,thick),p.angle,'pier')
        d.box('jamb-'+str(sign+1),None,(1.1,1.1,height),p(x,0),p.angle,'collision')
        for face in (-1,1):
            d.block(coping,p(x,face*.49,1.05),(.57,.04,height-1.53),p.angle,'relief')
            d.block(stone,p(x,face*.52,1.11),(.47,.02,height-1.65),p.angle,'relief')
        d.rod(bronze,p(x,0,height+.109),p(x,0,height+.31),.127,12,'lantern')
        d.rod(light,p(x,0,height+.31),p(x,0,height+.68),.204,12,'lantern')
        d.rod(bronze,p(x,0,height+.68),p(x,0,height+.74),.24,12,'lantern')
        for i in range(4):
            u,v = x+.201*cos(i*pi/2), .201*sin(i*pi/2)
            d.rod(bronze,p(u,v,height+.298),p(u,v,height+.695),.016,7,'lantern')
        # Gate leaves fold along the inside edge. Separate rails, hinge barrels and collars.
        # The first collision vertex is the hinge axis. Recess the south
        # hinge towards the street to keep the dining bypass clear at 90°.
        leaf = sign*(half-.70)
        hinge = .39 if north else -.39
        length = abs(leaf)-.004
        end = hinge+length
        wall_stop(d,'leaf-'+str(sign+1),p(leaf,hinge),p(leaf,end),2.397)
        for z in (.211,.68,1.94,2.16):
            d.block(bronze,p(leaf,hinge+length/2,z),(.083,length,.07),p.angle,'leaf')
        for i in range(16):
            v = hinge+.059+(length-.10)*i/15
            d.rod(bronze,p(leaf,v,.205),p(leaf,v,2.34),.024,8,'leaf')
            d.rod(brass,p(leaf,v,2.34),p(leaf,v,2.397),.037,8,'buttons')
        for z in (.45,1.86):
            d.rod(brass,p(leaf,hinge,z),p(leaf,hinge,z+.16),.064,10,'hinge')
            d.block(bronze,p(leaf+sign*.138,hinge,z+.047),(.19,.081,.066),p.angle,'strap')
        if north:
            x = sign*(half+1.64)
            d.block(stone,p(x,0),(.81,.8,3.17),p.angle,'wicket')
            d.block(coping,p(x,0,3.17),(.96,.94,.114),p.angle,'wicket')
            for i in range(6):
                u = sign*(half+.532+i*.127)
                d.rod(bronze,p(u,0,.254),p(u,0,2.81),.025,7,'wicket')
            for z in (.23,2.36,2.64):
                d.block(bronze,p(sign*(half+.85),0,z),(.87,.08,.078),p.angle,'wicket')
            wall_stop(d,'wicket-'+str(sign+1),p(sign*half,0),p(x,0),3.)
    if not north:
        d.block(plum,p(0,0,2.83),(2*half-.94,.44,.31),p.angle,'lintel')
        for z in (2.844,3.09):
            d.block(brass,p(0,0,z),(2*half-1,.49,.042),p.angle,'lintel')
        d.block(stone,p(0,0,3.45),(2*half-1.23,.91,.11),p.angle,'brow')
        d.block(coping,p(0,0,3.14),(2*half-1.26,.27,.31),p.angle,'brow')
        for i in range(-4,5):
            d.block(brass,p(i*.43,0,3.15),(.047,.56,.24),p.angle,'brow')
    for v in (-.25,.25):
        sill = d.block(coping,p(0,v),(2*half-1.24,.134,.013),p.angle,'threshold')
        d.contact(sill,'fx-pier-fx-course',[p(sign*(half-.62),v,.0065) for sign in (-1,1)])
    path(d,'threshold',p,-half+.77,half-.77,-4.7,4.7 if north else 2.47)
    d.save()


def arc(x):
    return sqrt(R*R-x*x)-R


def perimeter():
    d = Detail('south-wall',FENCE+'沿 W315909340 分段补齐。保留南弯原分带；于看台后缘及跑道南端向外避让，接两门侧垛。')
    if __package__:
        from .field_edge import BACK, mural
    else:
        from field_edge import BACK, mural
    ids,loc,unc=d.observation
    d.basis(ids+['alumni-walk-02','sky22-125','sky22-600','south-spring-04'],
            loc+' 航拍12.5秒可辨西南墙蓝红环带与两排运动剪影；依可见项目和分格重绘，非原画翻印。',unc)
    stone,band = d.id+'-finish',d.id+'-band'
    wall = SOUTH_WALL
    runs = []
    def chain(points,solid=False):
        runs.extend((a,b,solid) for a,b in zip(points,points[1:]))
    chain([wall[0],wall[1],SG.xy(3.32,0)])
    chain([SG.xy(-3.32,0),(-70.9,-105.20),*wall[4:7],EAST.xy(15.32,arc(15.32)+.56)])
    chain([EAST.xy(-15.32,arc(15.32)+.56),*wall[12:16]])
    a,b = SITE['wall']['wall_EN'][0]
    chain([wall[15],b],True)
    # The observed wall face is the *inside* of the screen. Return its two ends
    # and cap it without placing a second skin on top of the photograph transfer.
    end = segment(a,b)
    length = dist(a,b)
    h = SITE['wall']['height_m']
    d.face(stone,[end(x,-.324,z) for x,z in ((0,0),(length,0),(length,h),(0,h))],'back')
    d.block(band,end(length/2,-.341,1.5824),(length,.034,.1582),end.angle,'back')
    d.block(stone,end(length/2,-.162,h),(length,.41,.103),end.angle,'coping')
    for x in (0,length):
        d.face(stone,[end(x,y,z) for y,z in ((0,0),(-.324,0),(-.324,h),(0,h))],'return')
    for i in range(1,7):
        d.block(band,end(i*length/7,-.362),(.286,.076,h),end.angle,'buttress')
    chain([a,*BACK[1:],*wall[19:23]],True)
    mural(d)
    chain([*wall[22:24],wall[0]])
    fence(d,runs,stone=stone,coping=band)
    d.save()


def _portal_returns(d, observed, openings, depth):
    """Close the edges of surveyed faces without moving or duplicating the fronts."""
    p = EAST
    def sides(key, finish, backing):
        mesh = observed[key]
        edges = set()
        for face in mesh['faces']:
            for a,b in zip(face,face[1:]+face[:1]):
                if (b,a) in edges:
                    edges.remove((b,a))
                else:
                    edges.add((a,b))
        # Only boundary edges receive a return, including counters in the lettering.
        verts, index, faces = [], {}, []
        for a,b in sorted(edges):
            for i in (a,b):
                if i in index:
                    continue
                index[i] = len(verts)
                v = mesh['vertices'][i]
                x = p.along(v)
                y = (v[1]-p.origin[1])*p.c-(v[0]-p.origin[0])*p.s
                verts.extend((v,backing(x,y,v[2])))
            i,j = index[a],index[b]
            faces.append((j,i,i+1,j+1))
        d.solid(d.id+'-'+finish,verts,faces,'returns')

    for key,finish,station in (('name-blade','outline',-.026),('vertical-name','inscription',-.040),
                               ('open-seal','outline',-.012),('name-cn','bronze',depth-.012),
                               ('name-en','bronze',2*depth-.012)):
        sides(key,finish,lambda x,y,z: p(x,arc(x)+station,z))
    for i,width in enumerate(openings):
        def bed(x,y,z):
            station = arc(x)+i*depth
            if y < station-.004:
                return p(x,station,z)
            return p(width if x>0 else -width,y,z)
        sides(f'arc-{i+1}-courses','seams',bed)

    def jamb(x,y,z):
        width = min(openings,key=lambda w: abs(w-abs(x)))
        return p(width if x>0 else -width,y,z)
    sides('booth-sashes','grille',jamb)


def _portal_stones(d, observed, openings, outer, depth, dims, wings):
    """Fit the relief to the actual joint strips, not a regular planar grid."""
    p = EAST
    stone = d.id+'-stone'
    rings = [(i,i//4*4+(i+1)%4) for i in range(12)]
    faces = [(3,2,1,0)] + [(a,b,b+4,a+4) for a,b in rings[:8]] + [(a,b,12) for a,b in rings[8:]]

    def block(at, left, right, low, high, limit=.048):
        # A bed, a short return, four bevels and a lightly split face.
        # Each corner and the ridge are evaluated on the local arc.
        u,z = (left+right)/2,(low+high)/2
        grain = sin(u*71.82+z*19.53)
        proud = min(limit,.038+.004*grain+.003*cos(u*27.3-z*54.1))
        bevel = min(.012,proud*.42)
        points = [at(x,h,out) for inset,out in ((0,-.0015),(0,proud-bevel),(bevel,proud))
                  for x,h in ((left+inset,low+inset),(right-inset,low+inset),
                              (right-inset,high-inset),(left+inset,high-inset))]
        points.append(at(u+.11*(right-left)*grain,z+.07*(high-low)*grain,proud+.0025))
        d.solid(stone,points,faces,'ashlar')

    def spans(start, end, seams):
        for a,b in seams:
            if b<=start or a>=end:
                continue
            if a-start>.046:
                yield start+.003,a-.003
            start = max(start,b)
        if end-start>.046:
            yield start+.003,end-.003

    # The blade, the badge and the two lintel inscriptions stand just
    # millimetres off the original skin. Dress down the stones behind them.
    def bounds(key):
        vertices = observed[key]['vertices']
        xs = [p.along(v) for v in vertices]
        zs = [v[2] for v in vertices]
        return min(xs),max(xs),min(zs),max(zs)

    blade = bounds('name-blade')
    recess = bounds('right-recess')[:2]
    for i,(width,soffit,key) in enumerate(zip(openings,dims['soffits'],('open-seal','name-cn','name-en'))):
        joints = observed[f'arc-{i+1}-courses']
        beds, perps = set(),set()
        for face in joints['faces']:
            points = [joints['vertices'][k] for k in face]
            zs = [v[2] for v in points]
            xs = [p.along(v) for v in points]
            if max(zs)-min(zs)>.1:
                perps.add((min(xs),max(xs)))
            elif max(xs)-min(xs)>.001:  # exclude the orthogonal reveal strips
                beds.add((min(zs),max(zs)))
        if not i:
            # Continue only the grid beyond the south crop, not the plaque or recess.
            perps.update((-b,-a) for a,b in perps.copy() if a>width)
        cols,rows = sorted(perps), sorted(beds)
        a = i*depth
        ext = openings[i-1] if i else outer
        peak = bounds(f'arc-{i}-lintel')[2] if i else dims['height']
        inscriptions = [(bounds(key),.015)]
        if i==0:
            inscriptions.append((blade,.029))

        def front(u,z,out):
            return p(u,arc(u)+a-out,z)

        def back(u,z,out):
            return p(-u,arc(u)+a+.62+out,z)

        for x0,x1,z0,z1 in ((-ext,ext,soffit,peak),(-ext,-width,0,soffit),(width,ext,0,soffit)):
            cuts = sorted([*cols,recess]) if i==0 and x0==width else cols
            for low,high in spans(z0,z1,rows):
                for left,right in spans(x0,x1,cuts):
                    limit = min((cap for (l,r,b,t),cap in inscriptions
                                 if right>l-.012 and left<r+.012 and high>b-.012 and low<t+.012),
                                default=.048)
                    block(front,left,right,low,high,limit)
            if z0==soffit:
                for low,high in spans(soffit+(.116 if i==2 else 0),peak,sorted([*rows,(peak-.158,peak-.10)])):
                    for left,right in spans(-ext,ext,cols):
                        block(back,left,right,low,high)

        if i==0:
            for left,right in wings:
                for low,high in spans(0,7.348,rows):
                    block(front,left,right,low,high)
        if i<2:
            # Return up to the next opening, leaving the entire glazed bay clear.
            for sign in (-1,1):
                def reveal(u,z,out):
                    return p(sign*(width-out),arc(width)+a-sign*u,z)
                start,end = sorted((0,-sign*depth))
                joints_y = [(start+depth*j/4-.009,start+depth*j/4+.009) for j in (1,2,3)]
                window = (1.16-i*.114,3.0-i*.114)
                for low,high in spans(0,soffit,sorted([*rows,window])):
                    for left,right in spans(start,end,joints_y):
                        block(reveal,left,right,low,high,.016)


def east_gate():
    d = Detail('south-east-gate',FENCE)
    d.basis(['prior-campus','poi-s0','poi-s1','nk-flight-635','sky22-600','alumni-walk-02'],
            FENCE+'以 N3220368502 及现版三阶弧门洞、铭牌、门扇为准，补齐南端截断处、背檐、进深与两侧传达室；'
            'poi-s0/1的横竖砖缝和题字边界、航拍63.5秒内弧、sky22-600外弧顶面与校友对凸起石砖的说明。'
            '保留原弧面和分缝，逐块补凸面、倒角；凸出量、石面凿痕、字边、侧返和内侧排砖推定。'
            '不复制文字，折扇以闭门原姿态交接，北侧人行缝及开门后通行面按推定。', None)
    p = EAST
    stone,pale,metal,glass,trim,bronze = (d.id+'-'+m for m in ('stone','pale','grille','glazing','seams','bronze'))
    lamp = d.mat('lights','f8e4b6','门厅下嵌灯')
    dims = PORTAL['dimensions_m']
    depth = dims['depth_station_span']/2
    openings = [R*sin(w/(2*R)) for w in dims['opening_widths']]
    outer = R*sin(dims['arc_length']/(2*R))
    observed = {c.id:c.geometry for c in d.asset.components}

    def curved(x0,x1,y,z0,z1,mat,group):
        n = ceil((x1-x0)/.36)
        xs = [x0+(x1-x0)*i/n for i in range(n+1)]
        points = [p(x,arc(x)+y,z) for x in xs for z in (z0,z1)]
        return d.solid(mat,points,[(i,i+2,i+3,i+1) for i in range(0,2*n,2)],group)

    def lid(x0,x1,y0,y1,z,mat,group):
        n = ceil((x1-x0)/.36)
        xs = [x0+(x1-x0)*i/n for i in range(n+1)]
        d.solid(mat,[p(x,arc(x)+y,z) for x in xs for y in (y0,y1)],
                [(i,i+2,i+3,i+1) for i in range(0,2*n,2)],group)

    def end(x,y1,y2,z1,z2,mat):
        d.face(mat,[p(x,y,z) for y,z in ((y1,z1),(y2,z1),(y2,z2),(y1,z2))],'jamb')

    # Trace actual transom breaks rather than a second, nearly coincident front arc.
    clip = -min(p.along(v) for v in observed['arc-1-stone']['vertices'])
    curved(-outer,-clip,0,0,dims['height'],stone,'extension')
    for i,(w,z,peak) in enumerate(zip(openings,dims['soffits'],(dims['height'],8.751997,6.836466))):
        ext = (outer,*openings[:2])[i]
        a = depth*i
        b = a+.62
        curved(-ext,ext,b,z,peak,stone,'backs')
        lid(-ext,ext,a,b,peak,pale,'roof')
        lid(-w,w,a,b,z,pale,'soffit')
        curved(-ext,ext,b+.008,peak-.158,peak-.10,trim,'reglet')
        lid(-ext,ext,b,b+.008,peak-.10,trim,'reglet')
        lid(-ext,ext,b+.008,b,peak-.158,trim,'reglet')
        for sign in (-1,1):
            x = sign*ext
            end(x,arc(x)+a,arc(x)+b,z,peak,stone)
        if i==2:
            curved(-w,w,b+.014,z,z+.116,pale,'crown')
            for j in range(-5,6):
                x = j*1.19
                d.block(metal,p(x,arc(x)+a+.31,z-.074),(.49,.17,.085),p.angle,'downlight')
                d.block(lamp,p(x,arc(x)+a+.31,z-.1),(.41,.133,.026),p.angle,'downlight')

    # Missing returns beside the layered apertures and their rear service elevations.
    rear = 5.24
    wings = []
    for sign in (-1,1):
        out = sign*outer
        inner = sign*openings[2]
        mid = sign*openings[1]
        first = sign*openings[0]
        end(out,arc(out),rear,0,dims['soffits'][0],stone)
        end(inner,arc(inner)+2*depth,rear,0,dims['soffits'][2],stone)
        d.box('room-'+str(sign+1),None,(abs(out-inner),rear-2.94,5.46),p((inner+out)/2,(rear+2.94)/2),p.angle,'collision')
        d.box('outer-'+str(sign+1),None,(outer-openings[0],rear-arc(out),9.01),p((first+out)/2,(rear+arc(out))/2),p.angle,'collision')
        d.box('offset-'+str(sign+1),None,(openings[0]-openings[1],rear-.92,7.1),p((first+mid)/2,(rear+.92)/2),p.angle,'collision')
        for j,(x0,x1) in enumerate(((out,first),(first,mid),(mid,inner))):
            x = (x0+x1)/2
            width = abs(x0-x1)
            high = dims['soffits'][j]
            a,b = sorted((x0,x1))
            d.face(stone,[p(u,rear,z) for u,z in ((b,0),(a,0),(a,high),(b,high))],'back-wall')
            d.block(trim,p(x,rear+.025),(width,.050,.454),p.angle,'plinth')
            for k in range(1,ceil((high-.2)/.54)):
                d.face(trim,[p(u,rear+.012,k*.54+dz) for u,dz in ((x0,0),(x1,0),(x1,.017),(x0,.017))],'band')
            # Roof from curved front plane up to rectilinear rear wall.
            z = high
            n = ceil(width/.23)
            xs = [a+(b-a)*k/n for k in range(n+1)]
            d.solid(pale,[p(q,v,z) for q in xs for v in (arc(q)+j*depth,rear)],
                    [(k,k+2,k+3,k+1) for k in range(0,2*n,2)],'side-roofs')
            d.block(pale,p(x,rear+.026,high-.164),(width,.052,.164),p.angle,'fascia')
            if j<2:
                end(x1,arc(x1)+(j+1)*depth+.62,rear,dims['soffits'][j+1],high,stone)
        # Service door, transom and paired casements. Existing security windows
        # face into the passage; the added rear openings face into the campus.
        for k,(x,w,z,h) in enumerate(((8.01,1.12,.014,2.76),(10.38,2.78,1.014,1.76),(10.38,2.78,4.35,1.6))):
            x *= sign
            d.block(pale,p(x,rear+.067,z),(w+.26,.166,h+.13),p.angle,'surround')
            d.block(metal,p(x,rear+.178,z),(w,.056,h),p.angle,'frames')
            d.block(glass,p(x,rear+.223,z+.075),(w-.128,.034,h-.142),p.angle,'glass')
            for t in (-1,0,1) if k else ():
                d.block(metal,p(x+t*w/4,rear+.265,z+.058),(.049,.05,h-.116),p.angle,'mullions')
            d.block(metal,p(x,rear+.274,z+h-.46),(w-.08,.055,.062),p.angle,'mullions')
            if k:
                d.block(pale,p(x,rear+.186,z-.089),(w+.31,.372,.089),p.angle,'sills')
            else:
                d.block(bronze,p(x,rear+.266,z+.04),(w-.106,.052,.626),p.angle,'door')
                d.rod(bronze,p(x+.384,rear+.269,.92),p(x+.384,rear+.269,1.48),.032,10,'door')
                d.block(trim,p(x,rear+.506,3.08),(1.76,1.012,.108),p.angle,'awning')
                for dx in (-.65,.65):
                    d.rod(metal,p(x+dx,rear+.019,3.84),p(x+dx,rear+.912,3.18),.025,8,'awning')
        # Close the depth of the photographed northern fins; on the cropped
        # side the continuation is inferred independently, with no copied plaque.
        fins = [(13.159,13.765),(14.136,14.783),(14.967,15.318)] if sign==1 else [(13.11,13.67),(14.02,14.56),(14.93,15.32)]
        for j,(a,b) in enumerate(fins):
            a,b = sorted((sign*a,sign*b))
            wings.append((a,b))
            if sign<0:
                curved(a,b,0,0,7.348,stone,'wing')
            else:
                curved(a,b,.004,5.945,6.589,stone,'wing')
            curved(a,b,.71,7.348,0,stone,'wing')
            for x in (a,b):
                end(x,arc(x),arc(x)+.71,0,7.348,stone)
            lid(a,b,0,.71,7.348,pale,'wing')
        a,b = sorted((out,15.32*sign))
        for z in (1.25,4.67,6.19):
            curved(a,b,.424,z,z+.16,pale,'links')
            curved(a,b,.54,z+.16,z,pale,'links')
            lid(a,b,.424,.54,z+.16,pale,'links')
        wall_stop(d,'fin-stop-'+str(sign+1),p(out,arc(out)+.37),p(sign*15.32,arc(15.32)+.37),7.348)
        for j in (0,1):
            x = sign*(openings[j]-.068)
            v = arc(openings[j])+depth*(j+.5)
            z = 1.27-j*.114
            d.block(pale,p(x,v,z-.106),(.24,1.61,.106),p.angle,'counter')
            for delta in (-.625,0,.625):
                d.block(metal,p(x,v+delta,z+.075),(.087,.042,1.511),p.angle,'mullion')
    _portal_stones(d,observed,openings,outer,depth,dims,wings)
    _portal_returns(d,observed,openings,depth)
    # The surveyed leaf/column collision remains separate from the grade:
    # the full opening is usable when folded, the northern wicket even when closed.
    path(d,'wicket',p,-6.96,6.96,-6.3,8.6)
    for x in (5.9,6.92):
        d.block(trim,p(x,1),(.095,9.05,.016),p.angle,'crossing')
    d.save()


def route(north,south):
    a,b = Frame(N,ANGLE),Frame(S,ANGLE,-1)
    points = [a(.99,10.41),a(.99,4.23),*north['east'],*reversed(south['west']),
              b(.4,5.44),b(.4,8.09),b(-4.45,16.68),b(-5.4,18.78)]
    atomic(STUDIO/'survey/bridge-route.json',[[round(x,6),round(z,6),round(-y,6)] for x,y,z in points])


if __name__=='__main__':
    span()
    north = stairs(True)
    south = stairs(False)
    approaches()
    street_gate(True)
    street_gate(False)
    perimeter()
    east_gate()
    route(north,south)
