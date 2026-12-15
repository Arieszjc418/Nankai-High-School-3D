"""The two occupied street fronts immediately behind the sports field, in EN metres."""
from math import atan2, cos, dist, sin, tau
from random import Random

import shapely as sh

if __package__:
    from .sports import Frame
else:
    from sports import Frame

# South wall vertices shared with the measured screen and stand returns. The screen
# itself stops at the first point. The next three segments have a 324 mm panel.
BACK = [(-137.8491985,-329.2281594),(-142.9,-330.15),(-153.1,-330.19),
        (-202.42,-326.87),(-203.62,-310.32),(-186.02,-145.18)]


def frontage(d, a, b, depth, floors, bays, flats):
    """Front at y=0, occupied ground behind it; windows face the field."""
    f=Frame(d,a,atan2(b[1]-a[1],b[0]-a[0]))
    width=dist(a,b)
    level=2.94 if flats else 3.33
    h=.45+floors*level
    step=width/bays
    unit=d.id+'-fx-'
    plaster=unit+'plaster'
    trim=unit+'sill'
    frame=unit+'reveal'
    red=unit+'town-brick'
    roof=unit+'roof'
    rnd=Random(str(a))
    f.block(red if flats else plaster,width/2,-depth/2,-.086,width,depth,h+.086,'neighbours')
    f.block(roof,width/2,-depth/2,h,width+.3,depth+.42,.19,'cap')
    for y in (.109,-depth-.095):
        f.block(trim,width/2,y,h+.19,width+.26,.19,.36,'coping')
    for x in (.02,width-.02):
        f.block(trim,x,-depth/2,h+.19,.22,depth,.36,'coping')
    for x in range(6,bays,8):
        f.block(plaster,step*x,-depth*.67,h+.19,4.68,3.61,1.62,'stairhead')
        f.block(roof,step*x,-depth*.67,h+1.81,4.97,3.91,.18,'cap')
        for i in (-1,1):
            f.block(frame,step*x+i*1.36,-depth*.67+1.82,h+.77,.91,.07,.62,'louvres')
    for i in range(bays):
        x=step*(i+.5)
        enclosed=flats and i%5 in (1,2,3)
        projecting=not flats and i%8 in (2,3,4)
        y=.74 if enclosed else .98 if projecting else 0
        if y:
            f.block(plaster,x,y/2,.45,step,y,h-.08,'stack')
            f.block(trim,x,y/2,h+.37,step,y+.15,.12,'coping')
        elif not flats and i%8 in (0,6):
            f.block(trim,x-step*.45,.12,0,.3,.24,h,'pier')
        for j in range(floors):
            z=.45+level*j
            w=step-.16 if enclosed else step*(.43 if flats else .52)
            wh=1.54 if flats else 1.76
            if not flats and i%8==3:
                w,wh=1.82,1.02
            bottom=z+.79
            tint=unit+'pane-'+str(rnd.choices([0,1,2],[4,5,2])[0])
            # Return the jambs and put the glazing behind the projecting stool.
            f.block(frame,x,y+.038,bottom-.08,w+.16,.092,wh+.16,'jamb')
            f.block(tint,x,y+.099,bottom,w,.031,wh,'glass')
            f.block(trim,x,y+.109,bottom-.12,w+.23,.278,.102,'sill')
            for k in ((-.25,0,.25) if enclosed else (0,)):
                f.block(trim,x+k*w,y+.131,bottom-.026,.042,.046,wh+.052,'casements')
            if enclosed:
                f.block(trim,x,y+.155,bottom+1.10,w,.043,.045,'casements')
                f.block(trim,x,y+.075,z+level-.21,step,.15,.146,'belt')
            elif flats and j>0 and rnd.random()<.45:
                f.block(plaster,x+.28,y+.28,bottom-.66,.81,.56,.50,'condenser')
                f.block(frame,x+.18,y+.57,bottom-.60,.49,.03,.36,'fan')
            f.block(frame,x,-depth-.026,bottom,step*.49,.064,1.49,'back-windows')
    for side in (-1,1):
        x=width if side==1 else 0
        for j in range(floors):
            for k in range(3):
                f.block(frame,x+side*.039,-depth*(.25+k*.25),1.29+j*level,.083,1.24,1.38,'end-windows')


def neighbours(d):
    ids,loc,unc=d.observation
    d.basis(ids+['alumni-walk-02','south','sky22-600','nk-flight-517','nk-flight-908','south-spring-04'],
            loc+' 卫片看台以西、跑道南弯以南；航拍60秒左边连续白楼及看台正后两排红砖住宅，51.7秒阳台，90.8秒全场。只补直接构成场边的两段背景街廓，层高、背面与分户属推定。',unc)
    d.mat('plaster','e1e0d8','南弯外相邻楼浅色外墙')
    d.mat('sill','d8d7cd','白色铝框与窗台')
    d.mat('town-brick','9a6654','西看台后住宅赭色砖面')
    d.mat('reveal','4d5151','窗洞与百叶')
    d.mat('roof','707576','临街楼屋面油毡')
    for i,tint in enumerate(('40515b','647880','828886')):
        d.mat('pane-'+str(i),tint,'邻楼窗玻璃及内帘',.32,.12)
    frontage(d,(-112.6,-334.21),(-199.7,-329.06),17.23,8,25,False)
    frontage(d,(-205.68,-308.85),(-198.03,-237.4),13.11,6,21,True)
    frontage(d,(-197.45,-231.8),(-188.57,-148.73),13.11,6,25,True)


def apron(paths,load,outline,pavement):
    # The warm-up turf reaches the actual panel and bottom step. Do not fit it
    # to the old parcel: the controlled track apex overhangs that line.
    pieces={c.id:c for c in load('south-track')[0].components}
    border=sh.Polygon([*BACK[:5],(-196.08,-307.97),(-186.4,-291.5),(-137.8,-302)])
    rubber=sh.Polygon(outline(pieces['loop-walk']).exterior)
    green=border.difference(sh.union_all([rubber,outline(pieces['outer-strip']),outline(pieces['channel'])]))
    turf=paths.mat('warmup','577744','南弯及短跑道尽头墨绿色人造草坪')
    pavement(paths,'warmup',turf,green,-.006)
    pavement(paths,'warmup-landing',None,green,0,'walkable')
    # Same height as the field. Flush drainage covers at the foot of the wall.
    a,b=BACK[2:4]
    f=Frame(paths,a,atan2(b[1]-a[1],b[0]-a[0]))
    iron=paths.mat('drain','636863','场边盖板及黑色单杠支架',.63,.36)
    for i in range(40):
        f.block(iron,.66+i*1.21,.373,-.033,1.194,.25,.048,'drain')
    yellow=paths.mat('exercise','d6b457','场边横梯黄色烤漆')
    for start,n,h in ((17.6,4,2.01),(29.35,3,2.31),(39.0,3,2.67)):
        for i in range(n+1):
            x=start+i*2
            f.tube(iron,(x,1.6,-.02),(x,1.6,h+.074),.067,10,'posts')
            if i<n:
                f.tube(yellow,(x,1.6,h),(x+2,1.6,h),.027,10,'bars')
        for i in range(1,7):
            f.tube(iron,(start-1.08,1.6,i*.286),(start,1.6,i*.286),.026,8,'ladder')
        f.tube(iron,(start-1.08,1.6,-.02),(start-1.08,1.6,1.79),.056,10,'posts')


def mural(d):
    """Two ranks of original athletic figures, fitted inside the panel joints."""
    a,b=BACK[2:4]
    f=Frame(d,a,atan2(b[1]-a[1],b[0]-a[0]))
    width=dist(a,b)/11
    red=d.mat('sports','8a3640','体育剪影墙暗红釉饰')
    poses=[((-.54,-.33),(.13,.09),(.24,.25),(-.08,.06),(.08,.38),(-.34,.05),(.54,.19)),
           ((-.43,-.40),(.28,-.39),(.06,.12),(-.05,.08),(-.04,.38),(-.49,.34),(.42,.53)),
           ((-.17,-.49),(.48,.02),(.28,.18),(.02,.05),(.09,.37),(-.52,.1),(.32,.65)),
           ((-.47,-.29),(.12,-.46),(.13,-.24),(-.03,.02),(-.11,.37),(-.52,.47),(.46,.35)),
           ((-.40,-.12),(.49,-.28),(.06,-.11),(-.12,.11),(.24,.37),(-.55,.24),(.63,.33))]
    def applied(mat,points,depth,ring=False):
        # Return each enamel silhouette into the wall, including the inside rim
        # of a ring. No hovering decals or hidden coplanar back caps.
        m=len(points)
        n=m//2 if ring else m
        verts=[f.point(x,y,z) for y in (depth,.156) for x,z in points]
        pairs=[(i,(i+1)%n) for i in range(n)]
        faces=[(i,j,n+j,n+i) for i,j in pairs] if ring else [tuple(range(n))]
        faces.extend((j,i,m+i,m+j) for i,j in pairs)
        if ring:
            faces.extend((n+i,n+j,m+n+j,m+n+i) for i,j in pairs)
        d.solid(mat,verts,faces,'rings' if ring else 'figures')
    def circle(cx,z,r,mat,depth,inner=0):
        pts=[(cx+rad*cos(tau*i/24),z+rad*sin(tau*i/24)) for rad in (r,inner) if rad for i in range(24)]
        applied(mat,pts,depth,bool(inner))
    for i,tone in enumerate(('34658a','424146','a4423f','b4943f','4d7656')):
        cx=width/2+((i if i<3 else i-2.5)-1)*1.09
        circle(cx,2.022 if i<3 else 1.31,.617,d.mat('ring-'+str(i),tone,'运动场墙绘环带'),.179+i*.005,.55)
    for i in range(1,11):
        for row in range(2):
            x,z=(i+.5)*width,(.86,2.33)[row]
            foot,toe,knee,hip,neck,left,right=poses[(i+row*3)%len(poses)]
            def line(p,q,r,s,depth):
                u,v=q[0]-p[0],q[1]-p[1]
                u,v=u/dist(p,q),v/dist(p,q)
                applied(red,[(x+1.38*(c[0]-v*w),z+c[1]+u*w) for c,w in ((p,r),(p,-r),(q,-s),(q,s))],depth)
            line(hip,neck,.091,.062,.187)
            line(hip,foot,.059,.031,.189)
            line(hip,knee,.061,.044,.191)
            line(knee,toe,.047,.028,.193)
            for j,(u,v) in enumerate((left,right)):
                elbow=(.65*u,(v+neck[1])/2-.105)
                line(neck,elbow,.058,.040,.195+.004*j)
                line(elbow,(u,v),.044,.027,.197+.004*j)
            circle(x+1.38*neck[0],z+neck[1]+.125,.102,red,.208)
