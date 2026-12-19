"""North garden in ENH. Steppers sit on turf; only the statue approach cuts it."""
from math import atan2, cos, pi, sin

import shapely as sh
from shapely import LineString, Polygon
from campus_studio.evidence import load

if __package__:
    from .sports import Frame
else:
    from sports import Frame


# April flight, 59.4 s: plaza above, gate below. The single-file path
# forks towards the square to the right of its flag, NOT the statue apron.
FORK = (-72.06,12.61)
TO_SQUARE = LineString([FORK,(-74.52,14.95),(-77.22,17.11),(-79.28,18.78),(-81.3,19.30)])
CENTRAL = (
    (LineString([(-46.35,-4.3),(-46.17,.6),(-45.58,3.85),(-44.27,7.18),
                 (-42.03,10.62),(-39.43,14.13),(-37.58,17.37),(-36.03,21.28)]), 2),
    (LineString([(-74.58,-4.07),(-73.51,1.86),(-72.58,6.2),(-72.2,9.91),FORK,
                 (-71.37,15.35),(-69.76,18.5),(-67.28,21.93),(-65.12,25.7),(-63.97,29.93)]), 1),
    (TO_SQUARE, 1),
)
FORK_NOTE = (' 勘误07及4月航拍8.8、13.8、59.4秒：以东门在下、翔宇广场在上辨向。'
             '59.4秒自左上起约(995,666)经(1020,642)、(1043,600)至(1052,568)，'
             '单列石板岔路开向旗台右侧的广场边，不接铜像前圆台。端点、曲率、板数与交接坡高均为推定。')


ENTRY_SOURCES=['alumni-walk-08','f3-bili-apr-104','f3-bili-choir-599','f5-fansun-steps','f5-fansun-verge']
ENTRY_NOTE=(' 勘误08。海棠节6.4秒沿题石脚等深处两缘约x=821/1132、石面929–997；'
            '8.8秒841/1126、940–1003；13.8秒768/1186、911–1005。自范孙楼侧算石心约46%，石宽占22–24%。'
            '保留题石地图锚点；合唱160.9秒辨白干与外侧尖冠。10.4秒、合唱59.9秒、范孙楼转角及美篇第49、60幅：'
            '分开楼北树带、东阶旁竹池和墙根疏树，阶前通铺。边线、圆角、株数、池宽和树高为比例推定，未经地面实测。')

# Cross section parallel to the inscription, +u towards Boling Hall.
SOUTH_EDGE,NORTH_EDGE,FRONT,RADIUS=-10.6,12.5,3.17,1.7


def perimeter(paths):
    a,b=next(c.geometry['outer'][:2] for c in load('north-stone')[0].components if c.id=='fx-solid-core')
    face=Frame(paths,((a[0]+b[0])/2,(a[1]+b[1])/2),atan2(b[1]-a[1],b[0]-a[0]))
    def pt(u,v):return face.point(u,v)[:2]
    rim=[]
    for side,edge in ((1,NORTH_EDGE),(-1,SOUTH_EDGE)):
        for i in range(7):
            a=(i if side==1 else 6-i)*pi/12
            rim.append(pt(edge+side*RADIUS*(cos(a)-1),FRONT+RADIUS*(sin(a)-1)))
    return face,Polygon([(-86,-2.5),(-77,33),(-35.2,21.65),pt(NORTH_EDGE,-3.4),
                         *rim,pt(SOUTH_EDGE,-4.3),(-52,-3.58),(-67.7,-3.07)])


def fansun_verge(a,b):
    # The survey wall runs south to north. Only plant on its campus side.
    wall=LineString([a,b])
    run=LineString([wall.interpolate(.67),wall.interpolate(-4.55)])
    return run.buffer(2.55,single_sided=True).difference(run.buffer(.24,single_sided=True))


def fansun_bamboo(paths,p,rim,grade):
    # A low stone trough tucked against the north cheek of the east steps.
    angle=1.48706
    frame=Frame(paths,(-14.18,-34.56),angle)
    soil=paths.mat('loam','675338','竹池内露土',.96)
    base=frame.block(rim,0,0,grade,3.62,1.32,.31-grade,'trough')
    paths.contact(base,'fx-footways',[frame.point(u,v,grade) for u in (-1.76,1.76) for v in (-.61,.61)])
    for side in (-1,1):
        frame.block(rim,0,side*.615,.31,3.62,.09,.068,'trough')
        frame.block(rim,side*1.765,0,.31,.09,1.14,.068,'trough')
    bed=frame.block(soil,0,0,.31,3.44,1.14,.026,'fill')
    p.spans.extend((frame.point(-1.81,v)[:2],frame.point(1.81,v)[:2]) for v in (-.66,.66))
    cane=p.d.mat('bamboo','878344','细竹秆',.67)
    leaf=[p.d.mat('blade','586a2d','竹叶背阴面',.81),p.d.mat('flush','929c46','新竹嫩梢',.77)]
    roots=[]
    for i in range(23):
        phase=i*2.39996
        u,v=-1.5+3*i/22,.34*sin(phase)
        height=3.59+.56*cos(phase*1.36)+.17*sin(i)
        def at(t):return frame.point(u+.42*t*cos(phase),v+.33*t*sin(phase),.336+height*t)
        stem=p.d.rod(cane,at(0),at(1),.015,6,'culm')
        roots.append(at(0))
        for j in range(7):
            a=phase+j*2.4
            x,y,z=at(1-.093*j)
            reach=.25+.057*j
            tip=(x+reach*cos(a),y+reach*sin(a),z+.26)
            p.d.rod(cane,(x,y,z),tip,.005,4,'twig')
            for k in range(9):
                t=.44+.07*k
                xx,yy,zz=(x+t*(tip[0]-x),y+t*(tip[1]-y),z+.26*t)
                b=a+(-1)**k*(1.18-.12*k)
                length=.21+.08*sin(k+phase)
                dx,dy=length*cos(b),length*sin(b)
                # Fold a lanceolate blade about the midrib; tips turn down.
                h=.074*cos(phase+k)-.012*j
                pts=[(xx,yy,zz),(xx+dx*.44-dy*.083,yy+dy*.44+dx*.083,zz+h+.035),
                     (xx+dx,yy+dy,zz+h-.045),(xx+dx*.44+dy*.083,yy+dy*.44-dx*.083,zz+h+.035)]
                p.d.solid(leaf[(i+j+k)%5==0],pts,[(0,2,1),(0,3,2)],'foliage')
    p.d.contact(stem,paths.id+'/'+bed,roots)


def lanes(walks, clearance=0):
    return sh.union_all([line.buffer(.535*rows+clearance,cap_style='flat') for line,rows in walks])


def stations(line,row,lawn):
    if line == TO_SQUARE:
        # The spine supplies the fork's first tread. Leave a grass joint at
        # both ends, distributing the run evenly up to the last edging stone.
        start=1.30
        span=line.intersection(lawn).length-.53-start
        intervals=round(span/.84)
        return (start+span*i/intervals for i in range(intervals+1))
    return (.46+i*.84+.17*row for i in range(int(line.length/.84)))


def landing(paths,stone,lawn,plaza,grade):
    # Make the break in the kerb a walkable transition from turf to plaza.
    mouth=LineString(TO_SQUARE.coords[-2:]).buffer(.528,cap_style='flat')
    gap=sh.orient_polygons(mouth.difference(lawn.union(plaza)).simplify(.002))
    ring=gap.exterior.coords[:-1]
    base=[(x,y,grade) for x,y in ring]
    top=[(x,y,.042 if lawn.distance(sh.Point(x,y))<.01 else .004) for x,y in ring]
    n=len(ring)
    sides=[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)]
    slab=paths.solid(stone,base+top,sides+[tuple(range(n,2*n))],'plaza-lip')
    paths.contact(slab,'fx-yard',base)
    paths.mesh('plaza-lip-grade',None,top,[list(range(n))],'walkable')


def steppers(paths,walks,lawn,plaza,grade):
    """Set individual worn stones and small soil lips; leave grass in the joints."""
    stone=paths.mat('stone','c4bead','林下错步浅色石板，侧面外露',.8)
    earth=paths.mat('earth','837058','踏石边缘裸土与落尘',.97)
    feet=[]; crowns=[]; tops=[]; faces=[]
    sh.prepare(lawn)
    sides=[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
    shoulder=[(i+4,j+4,k+4,l+4) for i,j,k,l in sides]
    for line,rows in walks:
        for row in range(rows):
            offset=(row-(rows-1)/2)*1.045
            for t in stations(line,row,lawn):
                q=line.interpolate(t)
                # Average the tangent over the turn so adjacent soil lips do
                # not run into one another on the inside of the bend.
                a,b=line.interpolate(max(t-1.28,0)),line.interpolate(t+1.28)
                angle=atan2(b.y-a.y,b.x-a.x)
                c,s=cos(angle),sin(angle)
                x,y=q.x-offset*s,q.y+offset*c
                def ring(w,d,z):
                    return [(x+c*i-s*j,y+s*i+c*j,z) for i,j in ((-w,-d),(w,-d),(w,d),(-w,d))]
                base=ring(.341,.484,.042)
                if not lawn.covers(Polygon(base)):
                    continue
                joint=ring(.318,.462,.051)
                crown=ring(.305,.449,.079)
                soil=paths.solid(earth,base+joint,sides,'bedding')
                tread=paths.solid(stone,joint+ring(.318,.462,.068)+crown,
                                  sides+shoulder+[(8,9,10,11)],'treads')
                feet.append(base[0]); crowns.append(joint[0])
                faces.append(list(range(len(tops),len(tops)+4)))
                tops.extend(crown)
    paths.contact(soil,'fx-lawn',feet)
    paths.contact(tread,soil,crowns)
    paths.mesh('step-grade',None,tops,faces,'walkable')
    landing(paths,stone,lawn,plaza,grade)
