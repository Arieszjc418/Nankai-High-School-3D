"""Campus ENH terrain. Keep observed paving at the survey datum, with design infill below it."""
from collections import defaultdict
from math import atan2, ceil, cos, dist, floor, hypot, sin, tau
from random import Random

import shapely as sh
from shapely import LineString, Point, Polygon
from campus_studio.core import STUDIO, read, atomic
from campus_studio.detail import Detail
from campus_studio.evidence import load

if __package__:
    from . import field_edge, garden_walks
else:
    import field_edge, garden_walks


def xiangyu_axis(t,h):
    # Orthogonal axis of the retained stair, measured from the portico cap.
    return (-141.26128-.9709199032*t,20.01530+.2394045563*t,h)


INV = read(STUDIO/'inventory.json')
NORTH = [(1.31,3.37),(-.18,3.50),(-2.18,3.68),(-4.67,3.90),(-6.04,.78),(-10.02,.14),
         (-15,.58),(-19.98,1.03),(-24.96,1.47),(-26.93,-7.3),(-28.34,-10.02),
         (-31.24,-11.02),(-36.66,-9.94),(-43.68,-8.25),
         (-57,-5.6),(-67,-7),(-78,-4.8),(-92,-1.4),(-108,5.4),(-116,12.9),
         *(xiangyu_axis(t,0)[:2] for t in (-17.8,-7.88,-7.56))]
LANDING = [xiangyu_axis(t,2.11)[:2] for t in (-1.67,.986,2.075,3.17,9.21)]
SOUTH = [(-24.711028,-244.773067),(-31.56339,-244.623249),(-38.415752,-244.473431),
         (-42.6,-248.85),(-53,-248.9),(-57.4,-248.5),(-56.9,-239),(-55.6,-223.8),(-54.507,-216.205)]


def way(number):
    return [tuple(p[:2]) for p in Detail.way(number)]


def footprint(aid):
    return Polygon(way(INV[aid][2]))


def members(area):
    if isinstance(area, Polygon):
        if area.area > .002:
            yield area
    else:
        for p in getattr(area,'geoms',()):
            yield from members(p)


def pavement(d, key, material, poly, z, role='visual'):
    # A single indexed mesh gives shared, exactly coincident edges at street intersections.
    pts = {}
    faces = []
    for part in members(sh.set_precision(poly, .002)):
        for tri in sh.constrained_delaunay_triangles(part).geoms:
            if tri.area < .000002:
                continue
            ring = sh.orient_polygons(tri).exterior.coords
            faces.append([pts.setdefault((x,y,z),len(pts)) for x,y in ring[:-1]])
    if faces:
        d.mesh(key,material,list(pts),faces,role)


def outline(part):
    g=part.geometry
    if 'outer' in g:
        return Polygon(g['outer'],g.get('holes',()))
    v=g['vertices']
    return sh.union_all([Polygon([v[i][:2] for i in f]) for f in g['faces']])


def sweep(a,b,r):
    return LineString([a,b]).buffer(r,cap_style='flat')


def border(d, nodes, stone, cap, iron, guards):
    for a,b in zip(nodes,nodes[1:]):
        length = dist(a,b)
        yaw=atan2(b[1]-a[1],b[0]-a[0]); c,s=cos(yaw),sin(yaw)
        def slab(m,t,z,w,depth,h,group):
            d.block(m,(a[0]+c*t,a[1]+s*t,z),(w,depth,h),yaw,group)
        if length<.65:
            continue
        n=max(1,round(length/4)); span=length/n
        for i in range(n):
            base=i*span
            slab(stone,base,-.07,.4,.46,2.08,'pier')
            slab(cap,base,2.01,.52,.56,.12,'pier')
            slab(stone,base+span/2,-.05,span-.4,.32,.45,'socle')
            slab(cap,base+span/2,.4,span-.4,.37,.105,'socle')
            for z in (.66,1.76):
                slab(iron,base+span/2,z,span-.4,.075,.055,'rail')
            for j in range(1,ceil(span/.19)-1):
                t=base+.2+j*(span-.4)/(ceil(span/.19)-1)
                slab(iron,t,.505,.026,.037,1.39,'picket')
        guards.append((a,b))


def base(zone):
    north=zone=='north'
    d=Detail(zone+'-boundary','双院原总图与 grounds.py / base：按现版地界衔接街道，人行道、标线、北院栏墙及剖切地台为推定。')
    site=footprint(d.id)
    walk=d.mat('granite','bdb7ac','浅米灰人行道板')
    asphalt=d.mat('asphalt','666a70','沥青车道',.88)
    cut=d.mat('section','938a7e','地台剖面')
    line=d.mat('stripe','d6d4c4','反光标线')
    ochre=d.mat('ochre','d6a953','分道黄线')
    if north:
        # Street centre lines meet south of the east gate. The southwest limit matches the south plinth.
        limit=[(-218,-76.45), (24,-96.1), (42,76), (-179.4,123.2), (-221.9,-30.2)]
        streets=[((-222,-63.9),(9,-82.64),10.3,-48), ((8.64,-98.83),(9,-82.64),8,None), ((9,-82.64),(31.2,86),8,0)]
        porch=[((-3,0),(13,-1)),((-49,-57),(-51,-79)),((-2.4,38.96),(14.23,34.48))]
        stone=d.mat('brick','877869','北院围墙灰砖')
        cap=d.mat('cap','c8bca7','浅色水泥压顶')
        iron=d.mat('picket','44474a','铁栅',.52,.36)
        gates=[]; rings=list(site.exterior.coords)
        for chain in (rings[7:15], rings[16:19], rings[19:]):
            border(d,chain,stone,cap,iron,gates)
        blockers(d,'fence',gates)
    else:
        limit=[(-218,-76.45),(24,-96.1),(-5.7,-399.5),(-117.2,-389.3),(-114.5,-354.6),
               (-222.9,-348.3),(-201.8,-139),(-190,-136),(-185,-86),(-217.4,-82.8)]
        streets=[((9,-94.9),(-19,-400),8,-251)]
        porch=[((-38,-247),(-2.2,-249))]
        field_edge.neighbours(d)
    foundation=Polygon(limit)
    d.poly('plinth',cut,limit,z=-1.36,height=1.284)
    pavement(d,'sidewalk',walk,foundation,-.071)
    roads=sh.union_all([sweep(a,b,w) for a,b,w,_ in streets]).intersection(foundation).difference(site.buffer(.45))
    pavement(d,'streets',asphalt,roads,-.052)
    white=[]; yellow=[]
    for a,b,w,cross in streets:
        length=dist(a,b); c=(b[0]-a[0])/length; s=(b[1]-a[1])/length
        def stripe(start,stop,side,r):
            return sweep((a[0]+c*start-s*side,a[1]+s*start+c*side),
                         (a[0]+c*stop-s*side,a[1]+s*stop+c*side),r)
        for side in (-1,1):
            yellow.append(stripe(9,length-4,side*.14,.052))
            white.append(stripe(9,length-4,side*(w-.39),.07))
            if w>5:
                for k in range(12,int(length)-5,8):
                    white.append(stripe(k,k+3,side*w*.51,.073))
        if cross is not None:
            t=(cross-a[0])/c if abs(c)>abs(s) else (cross-a[1])/s
            for k in range(-int(w)+1,int(w)):
                white.append(stripe(t-2.4,t+2.4,k,.265))
    pavement(d,'dashes',line,sh.union_all(white).intersection(roads),-.035)
    pavement(d,'divider',ochre,sh.union_all(yellow).intersection(roads),-.042)
    # Walkable threshold stubs extend just beyond the arch, never across a carriageway.
    for k,(a,b) in enumerate(porch):
        pavement(d,'porch-'+str(k),None,sweep(a,b,4.7).difference(roads),0,'walkable')
    d.save()


def blockers(d,name,spans):
    v=[];f=[]
    for a,b in spans:
        k=len(v); v.extend([(*a,0),(*b,0),(*b,2),(*a,2)]); f.append((k,k+1,k+2,k+3))
    if f:
        d.mesh(name,None,v,f,'collision')


def normal(a,b,c):
    u,v,w=(q-p for p,q in zip(a,b))
    h,k,l=(q-p for p,q in zip(a,c))
    x,y,z=v*l-w*k,w*h-u*l,u*k-v*h
    n=hypot(x,y,z)
    return x/n,y/n,z/n


class Planting:
    # Width, height of the first fork, height of the lower crown, number of leaders.
    forms={'vault':(.404,.235,.466,10),'vase':(.353,.257,.498,9),'column':(.205,.296,.474,8)}

    def __init__(self,d,seed,walls):
        self.d,self.rng=d,Random(seed)
        self.walls=walls.buffer(.42)
        sh.prepare(self.walls)
        self.bark=d.mat('bark','91886e','梧桐灰绿片状斑驳树皮和分枝',.91)
        self.white=d.mat('wash','c9c6b6','根颈白灰刷层',.87)
        self.leaf=[d.mat('leaves-'+str(i),col,'梧桐掌状阔叶与庭园杂树 · 枝梢基部锚点',.93)
                   for i,col in enumerate(['557d47','819c53','416b4b','688645'])]
        self.tip=[d.mat('inner-'+str(i),col,'枝端翻叶',.89)
                  for i,col in enumerate(['688345','92a55c','537949','80924a'])]
        self.spans=[]
        self.boughs=[]
        self.iron=d.mat('lamp','454444','庭园灯铜灰铸铁',.43,.4)
        self.globe=d.mat('milk','fff0cb','乳白灯球',.25)
        self.seat=d.mat('seat','a9673d','长椅木条')

    def stem(self,mat,profile,sides,group,parent=()):
        # A continuous sweep: the trunk flares at grade and each limb tapers to a twig.
        a,b=profile[0],profile[-1]
        dx,dy,dz=(b[k]-a[k] for k in range(3))
        phi=atan2(dy,dx); tilt=atan2(hypot(dx,dy),dz)
        c,s,u,v=cos(phi),sin(phi),cos(tilt),sin(tilt)
        phase=self.rng.uniform(0,tau)
        # Rotate the cross-section away from a parent facet at the crotch.
        def rings(angle):
            points=[]
            for x,y,z,r in profile:
                for i in range(sides):
                    t=angle+tau*i/sides
                    w,l=r*cos(t),r*sin(t)
                    points.append((x+w*c*u-l*s,y+w*s*u+l*c,z-w*v))
            return points
        faces=[]
        for j in range(1,len(profile)):
            for i in range(sides):
                p=(j-1)*sides+i; q=(j-1)*sides+(i+1)%sides
                faces.extend(((p,q,q+sides),(p,q+sides,p+sides)))
        for step in range(7):
            points=rings(phase+.186*step)
            normals=[normal(points[i],points[j],points[k]) for i,j,k in faces[::2]]
            if not any(abs(x*u1+y*v1+z*w1)>.997 for x,y,z in normals for u1,v1,w1 in parent):
                break
        faces.append(range(sides-1,-1,-1))
        faces.append(range(len(points)-sides,len(points)))
        self.d.solid(mat,points,faces,group)
        return normals

    def fan(self,root,az,tilt,length,col,shrub=False):
        # Attach the foot of each painted branch to a fork, not the centre of a crossed plane.
        rnd=self.rng.uniform
        roll=rnd(-1.35,1.35)
        c,s,u,v=cos(az),sin(az),cos(tilt),sin(tilt)
        a,b=cos(roll),sin(roll)
        side=(-s*a-c*v*b,c*a-s*v*b,u*b)
        axial=(c*u,s*u,v)
        def at(t,w):
            return tuple(x+length*(t*d+w*n) for x,d,n in zip(root,axial,side))
        w=rnd(.37,.56)
        quad=[at(-.035,-w),at(-.035,w),at(1,w),at(1,-w)]
        if not shrub and self.near_wall and self.walls.intersects(Polygon([p[:2] for p in quad])):
            return
        tip=None
        if shrub or self.rng.random()<.26:
            # Folded leaves catch light edge-on, particularly on the low hedges.
            t=rnd(.54,.75); q=rnd(.042,.065)
            mid=at(t+.55*q,0)
            normal=(s*b-c*v*a,-c*b-s*v*a,u*a)
            crest=tuple(p+.17*q*length*n for p,n in zip(mid,normal))
            tip=[at(t,0),at(t+.45*q,.28*q),at(t+q,0),at(t+.45*q,-.28*q),crest]
        self.boughs.append((col,quad,tip))

    def shrub(self,x,y,base,h):
        rnd=self.rng.uniform
        phase=rnd(0,tau)
        for i in range(12):
            self.fan((x,y,base),phase+2.39996*i,rnd(.28,1.47),h*rnd(.58,1.02),i%3,True)

    def tree(self,x,y,h,form):
        # The schedule fixes survey-frame roots independently of branching and leaf density.
        self.rng.seed(f'{x}:{y}')
        rnd=self.rng.uniform
        spread,fork,skirt,count=self.forms[form]
        spread*=rnd(.91,1.13)
        fork+=rnd(-.034,.037)
        skirt+=rnd(-.037,.024)
        phase=rnd(0,tau)
        radius=h*rnd(.015,.019)
        self.near_wall=self.walls.distance(Point(x,y))<.8*h
        wash=min(1.34,h*.17)*rnd(.81,1.)
        self.spans.extend([((x-radius,y),(x+radius,y)),((x,y-radius),(x,y+radius))])
        self.stem(self.white,[(x,y,-.07,radius*1.70),(x,y,.16,radius*1.18),(x,y,wash,radius*1.02)],9,'trunk')
        lean=h*rnd(.016,.042)
        direction=phase
        if self.near_wall:
            (xx,yy)=sh.shortest_line(Point(x,y),self.walls).coords[-1]
            direction=atan2(y-yy,x-xx)+rnd(-.52,.52)
        def centre(t):
            a=(t-wash/h)*lean*2.1
            return x+a*cos(direction),y+a*sin(direction),h*t
        self.stem(self.bark,[(x,y,wash-.023,radius),
                    (*centre(fork),radius*.86),(*centre(.51),radius*.66),
                    (*centre(.69),radius*.41),(*centre(.83),radius*.14)],8,'trunk')
        family=self.rng.choice((0,0,2,3,3,1))
        for i in range(count):
            k=i/(count-1)
            angle=phase+i*2.39996+rnd(-.32,.32)
            ax,ay,az=centre(fork+(.735-fork)*k**1.68)
            z=h*(skirt+(.856-skirt)*k+rnd(-.041,.048))
            reach=h*spread*(1-k**2.7*.86)*rnd(.68,1.02)
            # Mature boughs overhang the pavement, but turn at an adjacent facade.
            for _ in range(6):
                a=angle+rnd(-.46,.46)
                elbow=(ax+.45*reach*cos(a),ay+.45*reach*sin(a),az+(z-az)*rnd(.37,.72))
                tip=(ax+reach*cos(angle),ay+reach*sin(angle),z)
                if not self.near_wall or not self.walls.intersects(LineString([(ax,ay),elbow[:2],tip[:2]])):
                    break
                angle+=1.08
                reach*=.90
            else:
                continue
            r=radius*(.64-k*.39)
            sides=self.stem(self.bark,[(ax,ay,az,r),(*elbow,r*.72),(*tip,r*.31)],5,'limbs')
            for j in (-1,0,1):
                b=angle+j*rnd(.64,1.33)
                if j:
                    # A pair of woody forks split below the end of every scaffold limb.
                    pos=.53 if j<0 else .74
                    root=tuple(p+pos*(q-p) for p,q in zip(elbow,tip))
                    length=h*spread*rnd(.20,.39)
                    end=(root[0]+length*cos(b),root[1]+length*sin(b),root[2]+h*rnd(.006,.096))
                    if self.near_wall and self.walls.intersects(LineString([root[:2],end[:2]])):
                        continue
                    self.stem(self.bark,[(*root,r*.31),(*end,r*.095)],4,'fork',sides)
                else:end=tip
                for m in range(5):
                    t=b+1.24*m+rnd(-.39,.39)
                    pitch=rnd(-.67,.53)+.56*k if m<4 else rnd(.71,1.55)
                    tone=family if self.rng.random()<.73 else (1 if k>.55 else 0)
                    self.fan(end,t,pitch,h*rnd(.147,.218),tone)

    def lamp(self,x,y,angle):
        c,s=cos(angle),sin(angle); d=self.d
        for z,h,r in [(-.045,.38,.172),(.38,.82,.12),(.82,4.41,.074)]:
            d.rod(self.iron,(x,y,z),(x,y,h),r,8,'standard')
        for j in (-1,1):
            u,v=x+j*c*.45,y+j*s*.45
            d.rod(self.iron,(x,y,3.94),(u,v,4.37),.047,6,'standard')
            for z,h,r,mat in [(4.33,4.44,.147,self.iron),(4.44,4.81,.18,self.globe),(4.81,4.89,.21,self.iron)]:
                d.rod(mat,(u,v,z),(u,v,h),r,8,'lantern')
        self.spans.append(((x-.1,y),(x+.1,y)))

    def bench(self,x,y,a):
        d=self.d;c,s=cos(a),sin(a)
        def pt(i,j,z):return (x+c*i-s*j,y+s*i+c*j,z)
        for i in (-.8,.8):
            d.block(self.iron,pt(i,0,-.047),(.09,.5,.52),a,'feet')
            d.block(self.iron,pt(i,.238,.481),(.08,.068,.572),a,'feet')
        for i in range(4):
            d.block(self.seat,pt(0,.13*i-.195,.473),(2.1,.104,.06),a,'slats')
            d.block(self.seat,pt(0,.183,.595+.118*i),(2.1,.055,.10),a,'slats')
        self.spans.append((pt(-1,0,0)[:2],pt(1,0,0)[:2]))

    def prune(self,zone):
        # Trim sprays at stair canopies, not the trees high above them. Do this
        # after branching so the seed still yields the same limbs and leaf colours.
        clear=[]
        for c in load('link-'+zone+'-stairs')[0].components:
            if c.id not in ('arched-cover','fx-awning-teal','fx-valley-teal'):continue
            pts=c.geometry['vertices']
            area=sh.MultiPoint([v[:2] for v in pts]).convex_hull.buffer(.2)
            clear.append((area,max(v[2] for v in pts)+.2))
        if zone=='south':
            for c in load('south-track')[0].components:
                if c.id=='fx-pedestal-fx-foot':
                    clear.extend((Point(x,y).buffer(hypot(w,d)*.5+.07),19)
                                 for x,y,_,w,d,_,_ in c.geometry['blocks'])
                if c.id=='fx-bollard-fx-foot':
                    clear.extend((Point(a[:2]).buffer(r+.07),9.5) for a,_,r,_ in c.geometry['rods'])
        index=sh.STRtree([p for p,_ in clear])
        def clashes(quad):
            p=Polygon([a[:2] for a in quad])
            return any(min(v[2] for v in quad)<clear[i][1] for i in index.query(p,predicate='intersects'))
        self.boughs=[entry for entry in self.boughs if not clashes(entry[1])]

    def thin(self):
        # Index stem, leaf and spray planes by orientation. Thin a bough with its
        # folded leaves whenever it lies flush against wood or another bough.
        planes=defaultdict(lambda:defaultdict(list))
        def add(a,b,c):
            n=normal(a,b,c)
            planes[a[1]//5][tuple(floor(abs(v)*15) for v in n)].append((*a,*n))
        tip_faces=[(i,(i+1)%4,4) for i in range(4)]
        for group in ('limbs','fork','trunk'):
            batch=self.d._batch(self.bark,group)[1]
            points=batch['vertices']
            for f in batch['faces']:
                add(*(points[i] for i in f[:3]))
        for _,_,tip in self.boughs:
            if tip:
                for f in tip_faces:add(*(tip[i] for i in f))
        def admit(a,b,c,d):
            m,n,o=normal(a,b,d)
            x,y,z=((p+q)/2 for p,q in zip(a,c))
            i,j,k=(floor(abs(v)*15) for v in (m,n,o))
            row=floor(y/5)
            for band in range(row-1,row+2):
                nearby=planes[band]
                for u in range(i-1,i+2):
                    for v in range(j-1,j+2):
                        for w in range(k-1,k+2):
                            for xx,yy,zz,s,t,r in nearby.get((u,v,w),()):
                                if abs(x-xx)>5 or abs(y-yy)>5 or abs(z-zz)>5:continue
                                if abs(m*s+n*t+o*r)>.9985 and abs(m*(x-xx)+n*(y-yy)+o*(z-zz))<.14:
                                    return False
            planes[row][i,j,k].append((x,y,z,m,n,o))
            return True
        for col,quad,tip in self.boughs:
            if admit(*quad):
                mat=self.leaf[col]
                self.d._batch(mat,'spray')[1]['uv_quads']=True
                self.d.face(mat,quad,'spray')
                if tip:self.d.solid(self.tip[col],tip,tip_faces,'tips')
        self.boughs.clear()

    def finish(self):
        self.thin()
        blockers(self.d,'trunks-and-furniture',self.spans)


def structure_envelope(asset,part=None):
    # Include rotated steps, seating risers and gate awnings as well as mesh faces.
    coords=[]
    for c in load(asset)[0].components:
        if c.role!='visual' or (part and c.id!=part):continue
        coords.extend(v[:2] for v in c.geometry.get('vertices',[]))
        for x,y,z,w,d,h,a in c.geometry.get('blocks',[]):
            coords.extend((x+i*cos(a)-j*sin(a),y+i*sin(a)+j*cos(a))
                          for i in (-w/2,w/2) for j in (-d/2,d/2))
    return sh.MultiPoint(coords).convex_hull


def gallery_clearance(zone):
    # Keep the ground beneath the covered walks free of tree wells and kerbs.
    if zone=='north':
        return sh.union_all([
            Polygon([(-201.49,-37.16),(-166.68,-46.34),(-164.31,-37.34),(-199.12,-28.17)]),
            Polygon([(-117.50,-54.36),(-112.47,-36.37),(-114.38,-35.83),(-116.12,-42.15),(-121.50,-53.24)]),
            sweep((-121.15,-52.07),(-160.03,-41.32),1.25),
            sweep((-147.07,-23.09),(-114.08,-32.08),1.62),
            Polygon([(-113.81,-33.47),(-106.08,-35.63),(-97.33,-4.33),(-99.86,-3.62),(-107.99,-32.69),(-113.18,-31.24)]),
            LineString([(-73.31,79.58),(-79.81,56.27),(-85.4,36.0)]).buffer(2.1),
            sweep((-79.81,56.27),(-106.78,63.8),2.1),
            sweep((-89.42,37.11),(-81.38,34.89),2.1)])
    return sh.union_all([
        Polygon([(-72,-210),(-37,-213.2),(-37,-220.1),(-72,-216.8)]),
        Polygon([(-71,-295),(-58,-296),(-58,-288),(-71,-286.9)]),
        Polygon([(-98,-310),(-92,-310),(-91,-292),(-96.6,-292)]),
        LineString([(-85,-179),(-84.31,-194),(-86.5,-214.4),(-86.9,-222)]).buffer(2.21)])


def tree_sites(zone,lawn,road,canopies,walls):
    # The image constrains clusters, not individual heights. In the mature
    # belts, vary the old planting schedule around a 4–5 storey canopy.
    sport=None
    if zone=='south':
        sport=sh.union_all([structure_envelope('south-track','rubber'),structure_envelope('south-stand')])
    inner=lawn.buffer(-.76)
    belts=canopies.buffer(2.4)
    sh.prepare(belts)
    edge=lawn.boundary
    for x,y,h,form in read(STUDIO/'planting.json')[zone]:
        if zone=='south' and y<-296 and x<-110:
            continue
        q=Point(x,y)
        dense=belts.contains(q)
        if dense and form=='column':form='vase'
        if zone=='north':
            h=6.7+1.08*h if dense else 4.8+.98*h
        else:
            h=6.2+1.01*h if dense else 3.8+1.04*h
        if q.distance(edge)<h*.033+.24:
            shifted=sh.shortest_line(q,inner)
            if shifted.length>=3:continue
            x,y=shifted.coords[-1]
            q=Point(x,y)
        if sport is not None and q.distance(sport)<1.60:continue
        if walls.distance(q)<h*.033+.24:continue
        if road.intersects(q):raise ValueError(('tree in road',x,y))
        yield x,y,h,form


def planter_borders(p):
    grass=next(c for c in load('north-xiangyu')[0].components if c.id=='fx-garden-fx-leaf')
    for x,y,z,w,d,h,a in grass.geometry['blocks']:
        for sign in (-1,1):
            for j in (-1,0,1):
                u,v=sign*(w/2-.8),j*d*.31
                p.shrub(x+u*cos(a)-v*sin(a),y+u*sin(a)+v*cos(a),z+h,p.rng.uniform(.56,.9))


def gardens(zone):
    north=zone=='north'
    paths=Detail(zone+'-roads','原双院 ground / walks 与旧版建筑间街巷：按 OSM 道路中心线连接原有铺面，补庭园、步道与通行面。')
    site=footprint(zone+'-boundary')
    paths_mat=paths.mat('paths','aaa69d','灰米色庭院铺装')
    rim=paths.mat('border-stone','cec5b3','浅米色侧石')
    turf=paths.mat('lawn','829555','园内草坪')
    courtyard=paths.mat('court','b8afa2','院落浅灰砖地')
    garden=Detail('north-garden','北院原总图林苑、卫星图树冠轮廓：用树簇替代平涂冠幅，推定树干、分枝、行道树和庭院家具。') if north else paths
    buildings=[footprint(k) for k,(_,kind,*ids) in INV.items() if k.startswith(zone+'-') and kind in ('building','stand') and ids]
    if north:buildings.append(Polygon(way(682064895)))
    mass=sh.union_all(buildings)
    corridors=gallery_clearance(zone)
    ids,loc,unc=paths.observation
    garden_ids=[*garden_walks.ENTRY_SOURCES,'f3-trees-bark','alumni-walk-06','alumni-walk-07',
                'f3-bili-apr-64','f3-bili-apr-88','f3-bili-apr-138',
                'f3-bili-apr-594','f3-bili-choir-1609','f3-trees-slabs','f3-trees-autumn']
    garden_note=(' 据现场勘误06、4月航拍6.4及13.8秒与合唱160.9秒，校训石草地连到铜像主路，背后不设分隔路缘。'
                 ' 林间单列与双列石板的错缝、尺寸和树位参照春秋照片推定。'+garden_walks.FORK_NOTE+garden_walks.ENTRY_NOTE)
    paths.basis(ids+['alumni-walk-02']+(['nk-walk-2452','tour24-60','tour24-61','tour25-26',*garden_ids] if north
                else ['nk-flight-635','nk-flight-908','sky22-125','sky22-600','south-spring-04']),
                loc+(' 按西斋巷道及北楼与礼堂间折廊衔接。'+garden_note if north else
                ' 西南弯道外的热身草皮接实墙，标绘操场侧通廊及教学楼前铺面。'),unc)
    if north:
        garden.omit('visible-canopy','lighter-leaf')
        extra=[NORTH,[(-96,-2),(-89,13),(-84,24)],
               [way(682064917)[-1],(-56.8,19.8)],[(-92,-45),(-92,-54)],
               [(-114.7,-43.79),(-158.04,-31.67),(-165.49,-41.84)],
               [(-147.7,-25.30),(-115.08,-34.32)]]
        _,central=garden_walks.perimeter(paths)
        lanes=garden_walks.lanes(garden_walks.CENTRAL)
        seats=[(-66.27,4.56,-62.94,3.56),(-57.78,9.92,-61.09,10.92)]
        bays=sh.union_all([sweep((x,y),(u,v),1.27).buffer(.45,quad_segs=2) for x,y,u,v in seats])
        statue=structure_envelope('north-statue')
        plaza=outline(next(p for p in load('north-plaza')[0].components if p.id=='square-grade'))
        reserve=sh.union_all([footprint('north-basketball-court'),statue.buffer(.36),bays,plaza,
            sweep((-121,-6),(-104,-10),2),sweep((-103,-52),(-82,-54),4),
            *[Point(x,y).buffer(r) for x,y,r in [(-9,12,3),(-56.8,19.8,6),(-87.7,6.9,4.5),
              (-110,28,4),(-122,-6,3.3),(-76,-50,5.5),(-5,0,10),(4,37,5),(-47,-60,5)]]])
        beds=sh.union_all([Polygon(way(682064894)),sweep((-37.65,-16.77),(-14.65,-18.43),1.21),
            Polygon([(-153,85),(-171,89),(-165,109),(-133,101),(-137,87)]),
            Polygon([(-27,17),(-18,16),(-5,62),(-18,65)]),
            Polygon([(-51,-59),(-102,-54),(-99,-48),(-52,-52)])])
    else:
        canopies=sh.union_all([outline(p) for p in paths.asset.components if p.material_id=='south-roads-border'])
        extra=[SOUTH,[(-82,-179),(-84.42,-195),(-85.95,-213),(-85.89,-228)],
               [(-85.95,-213),(-77,-219),(-55,-222)],[(-99,-99),(-108,-124),(-114,-150)],
               [(-146,-94),(-148,-143)],[(-38,-287),(-89,-281)],[(-40,-323),(-91,-322)]]
        reserve=sh.union_all([footprint('south-stand'),footprint('south-track').buffer(3.9),
             *[Polygon(way(n)) for n in INV['south-courts'][2:]],sweep((-182,-121),(-185,-147),4),
             sweep((-94,-97),(-112,-142),4),sweep((-178,-145),(-112,-150),3.9),
             sweep((-32,-235),(-33,-264),5),Point(-90,-145).buffer(7),Point(-89,-245).buffer(4)])
        beds=sh.union_all([canopies,Polygon([(-93,-351),(-62,-354),(-64,-376),(-95,-373)]),
             Polygon([(-54,-231),(-35,-233),(-39,-247),(-55,-245)]),
             Polygon([(-88,-313),(-63,-315),(-63,-319),(-88,-317)])])
    street=sh.union_all([LineString(way(i)).buffer(1.97,quad_segs=3) for i in INV[paths.id][2:]]+
                         [LineString(x).buffer(2.25,quad_segs=3) for x in extra]).intersection(site)
    hardscape=sh.union_all([reserve,street.buffer(.27),mass.buffer(.48),corridors.buffer(.36)])
    lawn=beds.difference(hardscape).buffer(-.35,quad_segs=2).buffer(.35,quad_segs=2).simplify(.11)
    if north:
        wall_bed=garden_walks.fansun_verge(*way(INV['north-boundary'][2])[12:14])
        lawn=sh.union_all([lawn,central.difference(hardscape),wall_bed])
    pavement(paths,'yard',courtyard,site,-.044)
    pavement(paths,'footways',paths_mat,street,-.022)
    if not north:
        field_edge.apron(paths,load,outline,pavement)
        # Warm, worn clay plazas outside the two school entrances (flight, 63.5 s).
        clay=paths.mat('clay-pavers','af8b78','教学楼前陶砖铺地')
        chalk=paths.mat('stall','dfd2b7','白漆停车位')
        for x,y,az,sign in ((-55.0,-222.2,-.094,1),(-64.2,-284.16,-.087,-1)):
            c,s=cos(az),sin(az)
            def xy(t,v):return (x+c*t-s*v,y+s*t+c*v)
            area=Polygon([xy(t,v) for t,v in ((-23,-4.85),(23,-4.85),(23,4.85),(-23,4.85))])
            patio=area.difference(lawn.buffer(.25)).intersection(site)
            pavement(paths,'entry-'+str(sign+1),clay,patio,.004)
            strokes=[]
            for side in (-1,1):
                for i in range(6):
                    t=side*(8.16+i*2.57)
                    strokes.append(sweep(xy(t,-4.35*sign),xy(t,.31*sign),.039))
                strokes.append(sweep(xy(side*8.16,-4.35*sign),xy(side*21.01,-4.35*sign),.039))
            pavement(paths,'stalls-'+str(sign+1),chalk,sh.union_all(strokes).intersection(patio),.018)
    pavement(paths,'lawn',turf,lawn.segmentize(5) if north else lawn,.042)
    outer=lawn.buffer(.20,quad_segs=2)
    edging=outer.difference(lawn)
    if north:
        garden_walks.steppers(paths,garden_walks.CENTRAL,lawn,plaza,-.044)
        pavement(paths,'garden-grade',None,lawn.intersection(central),.042,'walkable')
        edging=edging.difference(lanes)
        for run in sh.get_parts(sh.orient_polygons(lawn).boundary.intersection(lanes)):
            for a,b in zip(run.coords,run.coords[1:]):
                if dist(a,b)>.005:paths.face(turf,[(*a,-.048),(*b,-.048),(*b,.042),(*a,.042)],'sod')
    pavement(paths,'edging',rim,edging,.068)
    for part in members(sh.orient_polygons(edging,exterior_cw=True) if north else outer):
        for ring in (part.exterior,*part.interiors):
            for a,b in zip(ring.coords,ring.coords[1:]):
                if dist(a,b)>.005:paths.face(rim,[(*a,-.048),(*a,.068),(*b,.068),(*b,-.048)],'kerb')
    # Preserve entrance and stair sheets as the only walkable faces inside the footprints.
    pavement(paths,'circulation',None,site.buffer(-.15).difference(mass.buffer(-.1,join_style='mitre')),0,'walkable')
    # Keep the two actual open courts, not the map's solid building rectangle.
    walls=mass
    if north:
        roofs=[outline(c) for c in load('north-xiangyu')[0].components
               if c.shape=='polygon' and c.id.endswith('-roof')]
        walls=sh.union_all([mass.difference(footprint('north-xiangyu')),corridors,*roofs])
        claim=next(c for c in garden.evidence.claims if c.field=='geometry.visible-canopy')
        coords=claim.value['geometry']['vertices']
        canopies=sh.union_all([Polygon([coords[i][:2] for i in face]) for face in claim.value['geometry']['faces']])
    else:
        # A leaf-free gap is insufficient: turn the load-bearing bough and its
        # woody forks before they reach a floodlight shaft.
        shafts=[Point(a[:2]).buffer(r) for c in load('south-track')[0].components
                if c.id=='fx-masts-fx-aluminium' for a,_,r,_ in c.geometry['rods']]
        walls=sh.union_all([mass,corridors,structure_envelope('south-east-gate'),*shafts])
    sources,locator,uncertainty=garden.observation
    garden.basis(sources+(['north','gate-aerial-front','gate-aerial-wide','nk-walk-5611','tour24-68','tour25-26',*garden_ids] if north else ['south']),
                 locator+' 对照两院卫星图的冠斑，依现场反馈补高大梧桐及杂树；按场地和屋面轮廓避让，株高与树种分布为推定。'+(garden_note if north else ''),uncertainty)
    p=Planting(garden,317 if north else 701,walls)
    boundary=load(zone+'-boundary')[0]
    road=outline(next(c for c in boundary.components if c.id=='fx-streets')).buffer(.45)
    schedule=list(tree_sites(zone,lawn,road,canopies,walls))
    if north:
        clear=sh.union_all([LineString(NORTH).buffer(1.85),lanes.buffer(1.13),statue.buffer(.97),bays.buffer(.76),
                            LineString(way(682064917)).buffer(3.22),
                            LineString([(-63.12,-5.72),(-56.57,20.37)]).buffer(3.48),
                            structure_envelope('north-stone').buffer(.83)])
        schedule=[tree for tree in schedule if not sh.contains_xy(clear,*tree[:2])]
        # The outer spires and inner pair in the choir shot frame the inscription.
        schedule.extend([(-20.73,-5.02,8.65,'column'),(-18.16,6.85,9.26,'column'),
                         (-33.30,-3.79,15.7,'vase'),(-29.15,11.30,16.4,'vase'),
                         (-14.83,-46.05,5.6,'column')])
        garden_walks.fansun_bamboo(paths,p,rim,-.022)
        for i,(x,y) in enumerate([(-122.75,-42.86),(-130.45,-40.71),(-138.15,-38.55),(-145.86,-36.39)]):
            schedule.append((x,y,9.5+i*.46,'column'))
            paths.block(rim,(x,y,-.046),(1.14,1.14,.079),-.273,'tree-well')
            paths.block(turf,(x,y,.033),(.95,.95,.028),-.273,'tree-well')
    for tree in schedule:p.tree(*tree)
    print(garden.id,len(schedule),'trees; design height range',min(t[2] for t in schedule),max(t[2] for t in schedule))
    if north:
        planter_borders(p)
        for x,y in [(-41.18,-2.22),(-54.22,-2.3),(-67,-11.9),(-93,-5.1),(-105,-2.8),
                    (-124,1.4),(-124,30.7),(-103,25.3),(-77,28),(-68,33),(-49,28),(-31,24)]:p.lamp(x,y,-.25)
        for x,y,u,v in seats:p.bench(x,y,atan2(u-x,y-v))
    else:
        seats=[(-43,-254),(-69,-252),(-77,-251),(-67,-242),(-77,-241),(-44,-245),(-74,-285),(-43,-286)]
        for x,y in [(-45,-246.2),(-68,-243.5),(-79,-242.9),(-47,-252.4),(-69,-250.7),(-79,-249.9),
                    (-74,-229),(-45,-231),(-79,-277),(-46,-277),(-64,-180)]:p.lamp(x,y,-.095)
        for x,y in seats:p.bench(x,y,-.095)
        x,y=-57.6,-266.15
        for r,z,h,m,key in [(3.46,-.05,.52,rim,'basin'),(3.57,.47,.135,courtyard,'lip'),(3.24,.605,.068,turf,'bed')]:
            paths.rod(m,(x,y,z),(x,y,z+h),r,40,key)
        for j in range(24):p.shrub(x+2.65*cos(tau*j/24),y+2.65*sin(tau*j/24),.67,.75)
        for i in (-1,0,1):
            x,y,z=-89.73+i*.175,-245.33+i*1.86,14.75 if not i else 14.25
            silk=paths.mat('flag-'+str(i+1),'b03532' if not i else '6d426c','旗幅色泽推定')
            for j in range(14):
                def point(k,v):return (x-2.47*k/14,y+.214*sin(.55*k),z-.17*k/14-1.49*v+.06*sin(.85*k))
                paths.face(silk,[point(j,1),point(j+1,1),point(j+1,0),point(j,0)],'banner')
    for part in members(lawn.buffer(-.44)):
        for i in range(0,int(part.length/1.6),2):
            q=part.exterior.interpolate(i*1.6)
            if north and (central.covers(q) or wall_bed.covers(q)):continue
            p.shrub(q.x,q.y,.044,p.rng.uniform(.67,.96))
    p.prune(zone)
    p.finish()
    if garden is not paths:garden.save()
    paths.save()


def routes():
    atomic(STUDIO/'survey/north-route.json',[[x,0,-y] for x,y in NORTH]+[[x,2.11,-y] for x,y in LANDING])
    approach=[[-54.604,0,216.84],[-54.536,.075,216.564],[-54.507,.15,216.205]]
    atomic(STUDIO/'survey/south-route.json',[[x,0,-y] for x,y in SOUTH[:-1]]+approach)


if __name__=='__main__':
    routes()
    for zone in ('north','south'):
        base(zone);gardens(zone)
