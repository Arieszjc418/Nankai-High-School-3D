"""South teaching buildings. Wall stations follow the original anticlockwise OSM rings."""
from math import atan2, cos, hypot, pi, sin

from campus_studio.detail import Detail
from campus_studio.inscription import BRUSH_CREDIT, brush


SOURCE = ('archive/retired-model-20261214T125448Z/teaching.py；以 studio/survey/south-elevations.json '
          '和现版实证构件为基准，保留原窗位、檐高与分色。')


class School(Detail):
    def __init__(self, name, way, description):
        super().__init__('south-' + name, SOURCE + description + '门匾' + BRUSH_CREDIT)
        self.parts = {c.id: c.geometry for c in self.asset.components}
        self.plan = [tuple(q[:2]) for q in self.way(way)]
        self.edges = [Wall(self, a, b) for a, b in zip(self.plan, self.plan[1:])]
        self.modern = name == 'complex'
        self.brick = self.id + '-brick'
        self.trim = self.id + ('-trim' if self.modern else '-cornice')
        self.light = self.id + ('-facing' if self.modern else '-plaster')
        self.roof = self.id + ('-slate' if self.modern else '-roof')
        self.dark = self.id + '-frame'
        self.glass = self.id + '-glass'
        self.metal = self.mat('metal', 'b4bcb8', '铝合金窗梃与金属压条', .38, .52)
        self.stone = self.mat('granite', '928b81', '磨面花岗石基脚与踏步')
        self.cap = self.mat('zinc', '535f66', '锌灰泛水板与雨水管', .51, .4)
        self.sky = self.mat('sky', '577789', '反射天光的蓝灰色玻璃', .27, .13)
        self.gold = self.mat('gold', 'f2cb79', '匾额金字与拉手', .35, .52)
        self.wood = self.mat('lacquer', '702d24', '红褐漆面')


class Wall:
    """Positive x runs to the viewer's right; offset is positive out of the wall."""
    def __init__(self, school, a, b):
        self.d = school
        self.a = a
        dx, dy = b[0] - a[0], b[1] - a[1]
        self.angle = atan2(dy, dx)
        self.length = hypot(dx, dy)
        self.u, self.v = dx / self.length, dy / self.length

    def pt(self, x, offset, h):
        return (self.a[0] + self.u*x + self.v*offset, self.a[1] + self.v*x - self.u*offset, h)

    def station(self, p):
        return (p[0] - self.a[0])*self.u + (p[1] - self.a[1])*self.v

    def block(self, m, x, offset, z, w, depth, h, group='trim'):
        return self.d.block(m, self.pt(x, offset, z), (w, depth, h), self.angle, group)

    def face(self, m, depth, pairs, group='skin', rebate=0):
        pts = [self.pt(x, depth, z) for x, z in pairs]
        if not rebate:
            self.d.face(m, pts, group)
            return
        # Fold the lower edge back to the support instead of leaving a detached decal.
        n = len(pts)
        pts.extend(self.pt(x, depth-rebate, z) for x,z in pairs[:2])
        self.d.solid(m,pts,[range(n),[1,0,n,n+1]],group)

    def panel(self, m, x, offset, z, w, h, group='skin'):
        a, b = x-w/2, x+w/2
        self.face(m, offset, [(a,z), (b,z), (b,z+h), (a,z+h)], group, .032)

    def strip(self, m, offset, start, end, width):
        dx, dz = end[0]-start[0], end[1]-start[1]
        f = width / (2*hypot(dx,dz))
        self.face(m, offset, [(x+dz*s*f, z-dx*s*f) for (x,z),s in
                             [(start,1), (end,1), (end,-1), (start,-1)]], rebate=.031)

    def tube(self, m, a, b, radius, sides=8, group='rail'):
        return self.d.rod(m, self.pt(*a), self.pt(*b), radius, sides, group)

    def profile(self, m, pairs, front, back, group='joinery'):
        # CCW elevation extruded inwards. The wall-local (x, offset, h) basis is left-handed.
        n = len(pairs)
        pts = [self.pt(x, y, z) for y in (front,back) for x,z in pairs]
        faces = [list(range(n)), list(reversed(range(n,2*n)))]
        faces.extend([j,i,i+n,j+n] for i,j in ((i,(i+1)%n) for i in range(n)))
        return self.d.solid(m, pts, faces, group)

    def course(self, m, z, height, out, margin=None):
        # Shorten at reentrant corners so that courses butt against the next reveal.
        inset = .004+.1*out
        a = b = .032 if margin is None else margin
        if margin is None and self in self.d.edges:
            i = self.d.edges.index(self)
            if sin(self.angle-self.d.edges[i-1].angle)<-.5:
                a = out+.035
            if sin(self.d.edges[(i+1)%len(self.d.edges)].angle-self.angle)<-.5:
                b = out+.035
        self.block(m, (a+self.length-b)/2, (out-inset)/2, z, self.length-a-b, out+inset, height, 'courses')

    def measured(self, key, count=8):
        pts = self.d.parts[key]['vertices']
        for i in range(0, len(pts), count):
            vs = pts[i:i+count//2]
            xs = [self.station(v) for v in vs]
            yield (min(xs)+max(xs))/2, max(xs)-min(xs), vs[0][2], vs[2][2]


def stations(length, count, margin=0):
    return [margin + (i+.5)*(length-2*margin)/count for i in range(count)]


def pipe(f, x, top):
    d = f.d
    f.tube(d.cap, (x,.34,.26), (x,.34,top), .082, 10)
    f.tube(d.cap, (x,.34,.26), (x,.56,.13), .082, 10)
    for h in (.65,4.32,8,11.65,15.45,top-.25):
        f.block(d.metal, x, .21, h, .21, .46, .067)


def window(f, x, z, top, width, seed, off=0, casing=False):
    d = f.d
    h = top-z
    f.block(d.dark, x, off+.054, z, width, .134, h, 'casements')
    f.panel(d.glass if seed % 5 else d.sky, x, off+.125, z+.075, width-.15, h-.15, 'panes')
    f.panel(d.dark, x, off+.135, top-.52, width-.09, .06)
    for dx in ((-width/6,width/6) if width>2.05 else (0,)):
        f.panel(d.dark, x+dx, off+.14, z+.04, .065, h-.08)
    if seed%7 == 3:
        # Top-hung light with a projecting lower sash.
        a, b = x-width/2+.075, x-width/6-.03 if width>2.05 else x-.034
        d.face(d.sky, [f.pt(a,off+.34,top-.48), f.pt(b,off+.34,top-.48),
                       f.pt(b,off+.15,top-.075), f.pt(a,off+.15,top-.075)], 'panes')
        f.block(d.metal, (a+b)/2, off+.34, top-.5, b-a, .05, .05)
    f.block(d.trim, x, off+.098, z-.115, width+.27, .245, .115)
    if casing:
        f.block(d.light, x, off+.082, top, width+.28, .19, .124)
        for sign in (-1,1):
            f.block(d.trim, x+sign*(width/2+.061), off+.063, z, .12, .148, h)


def arch(f, x, width, z, spring, off=0, existing=False, fan=True):
    d = f.d
    r = width/2
    def point(radius, i):
        return x+radius*cos(i*pi/12), spring+radius*sin(i*pi/12)

    if not existing:
        f.profile(d.dark, [(x-r,z),(x+r,z)]+[point(r,i) for i in range(13)], off+.119, off-.01)
        f.face(d.glass, off+.123, [(x-r+.085,z+.085),(x+r-.085,z+.085)]+
               [point(r-.085,i) for i in range(13)], 'panes', .017)
        f.panel(d.dark, x, off+.136, spring-.044, width-.09, .078)
    if fan:
        f.panel(d.dark, x, off+.155, z+.035, .06, spring-z-.015)
        for i in (3,6,9):
            f.strip(d.dark, off+.163, (x,spring), point(r-.045,i), .041)
    for side in (-1,1):
        f.block(d.trim, x+side*(r+.064), off+.067, z, .128, .16, spring-z)
        f.block(d.light, x+side*(r+.066), off+.106, spring-.09, .228, .255, .105)
    for i in range(12):
        f.face(d.trim, off+.147, [point(r,i),point(r+.133,i),point(r+.133,i+1),point(r,i+1)], 'arches')
    f.block(d.trim, x, off+.108, z-.12, width+.42, .26, .125)
    f.profile(d.light, [(x-.103,spring+r-.045),(x+.103,spring+r-.045),
                        (x+.178,spring+r+.24),(x-.178,spring+r+.24)], off+.224, off-.023)


def condenser(f, x, z):
    d = f.d
    f.block(d.light, x, .295, z, .86, .455, .52, 'services')
    f.tube(d.cap, (x-.115,.519,z+.261), (x-.115,.542,z+.261), .204, 12, 'services')
    for i in range(-2,3):
        f.panel(d.metal, x-.115, .547, z+.25+i*.067, .39-.035*abs(i), .021)
    for dx in (-.307,.307):
        f.block(d.cap, x+dx, .247, z-.048, .047, .532, .048, 'services')


def lettering(f, text, center, y, z, size, relief=.009):
    # Brush coordinates are already right/up and centred on the ink, not the em box.
    for i,ch in enumerate(text):
        cx = center + (i-(len(text)-1)/2)*size*1.33
        index = {}
        faces = [[index.setdefault(p,len(index)) for p in tri] for tri in brush(ch)]
        edges = dict.fromkeys((j,k) for face in faces for j,k in zip(face,face[1:]+face[:1]))
        n = len(index)
        faces.extend([k,j,j+n,k+n] for j,k in edges if (k,j) not in edges)
        vertices = [f.pt(cx+u*size,depth,z+v*size) for depth in (y,y-relief) for u,v in index]
        f.d.solid(f.d.gold,vertices,faces,'sign')


def doors(f, x, width, leaves, head, base=.3, y=.21):
    d = f.d
    f.block(d.dark, x, y/2, base, width+.23, y+.018, head-base, 'portal')
    step = width/leaves
    for i in range(leaves):
        cx = x + (i+.5-leaves/2)*step
        f.panel(d.glass, cx, y+.014, base+.08, step-.078, 2.24)
        f.panel(d.sky, cx, y+.015, base+2.42, step-.078, head-base-2.52)
        f.panel(d.metal, cx, y+.023, base+.065, step-.068, .2)
        f.panel(d.wood, cx, y+.024, base+1.12, step-.074, .09)
        hx = cx+(step/2-.135)*(1 if i%2==0 else -1)
        f.tube(d.gold, (hx,y+.125,base+.81), (hx,y+.125,base+1.62), .025)
        for dz in (.87,1.56):
            f.block(d.metal, hx, y+.06, base+dz, .048, .15, .048, 'portal')
    f.block(d.metal, x, y+.023, base+2.33, width+.08, .075, .08, 'portal')
    for s in (-1,1):
        f.block(d.trim, x+s*(width/2+.207), y*.52, base, .187, y*1.37, head-base, 'portal')
    f.block(d.light, x, y*.53, head, width+.72, y*1.33, .14, 'portal')


def landing(f, x, w, reach, z=.30, rail=True):
    d = f.d
    for i in range(3):
        step_x = reach/2 if i==0 else reach+.19+.38*(i-1)
        depth = reach if i==0 else .38
        top = z*(3-i)/3
        f.block(d.stone, x, step_x, .002, w+i*.23, depth, top-.002, 'stairs')
        f.block(d.light, x, step_x+depth/2, top-.036, w+i*.23+.024, .055, .032, 'stairs')
    if rail:
        for s in (-1,1):
            cx = x+s*(w/2-.13)
            pts = [(.31,z), (reach-.055,z), (reach+.61,z/3)]
            for y,h in pts:
                f.tube(d.metal, (cx,y,h), (cx,y,h+.88), .029)
            for (y,h),(v,k) in zip(pts,pts[1:]):
                for height in (.43,.88):
                    f.tube(d.metal, (cx,y,h+height), (cx,v,k+height), .035 if height>.8 else .017)
    f.block(d.wood, x, .86, z, w*.52, .82, .016, 'stairs')


def terrace(f, key, left, right, start, end, height, steps=0, run=.34, setback=0):
    """The stair solids and their walking surfaces share the same treads."""
    d = f.d
    x,w = (left+right)/2,right-left
    for i in range(steps+1):
        depth = run if i else end-start
        y = end+(i-.5)*run if i else (start+end)/2
        h = height*(steps+1-i)/(steps+1)
        f.block(d.stone,x,y,-.045,w,depth,h+.045,'paving')
        f.block(d.trim,x,y+depth/2,h-.034,w-.052,.027,.029,'nosing')
        d.box(f'{key}-{i}',None,(w,depth,h),f.pt(x,y,0),f.angle,'walkable')
    end -= setback
    for side in (-1,1):
        f.block(d.cap,x+side*(w/2-.17),(start+end)/2,height,.049,end-start-.38,.004,'paving')
    f.block(d.cap,x,end-.119,height,w-.4,.052,.004,'paving')


def recess(f, left, right, depth, base, envelope):
    """Replace only the ground-storey mass and collision at the open vestibule."""
    d = f.d
    footprint = d.parts[base]['outer']
    i = min(range(len(footprint)),key=lambda j:hypot(footprint[j][0]-f.a[0],footprint[j][1]-f.a[1]))+1
    inset = [f.pt(x,y,0)[:2] for x,y in ((left,0),(left,-depth),(right,-depth),(right,0))]
    height = d.parts[base]['height']
    material = next(p.material_id for p in d.asset.components if p.id==base)
    d.omit(base,envelope)
    cut = footprint[:i]+inset+footprint[i:]
    d.poly('recessed-base',material,cut,height=height)
    d.poly('recessed-core',None,cut,height=d.parts[envelope]['height'],role='collision')
    d.box('lobby-header',None,(right-left,depth,.2),f.pt((left+right)/2,-depth/2,height),f.angle,'collision')
    return Wall(d,inset[1],inset[2])


def soffit_lamp(f, x, y, z):
    f.tube(f.d.cap,(x,y,z-.067),(x,y,z),.234,16,'lamps')
    f.tube(f.d.light,(x,y,z-.084),(x,y,z-.067),.189,16,'lamps')


def chuan_roof(d):
    f = d.edges[7]
    # Coping follows the surveyed, slightly skewed returns rather than an ideal rectangle.
    for i,wall in enumerate(d.edges):
        wall.course(d.light,19.30,.45,.07,.015)
        wall.course(d.trim,19.75,.088,.154,-.055)
        if i in (5,7,9,15):
            for a,b in ([(.56,13.98),(19.9,33.17)] if i==7 else [(.42,wall.length-.42)]):
                for z in (19.97,20.16):
                    wall.block(d.metal,(a+b)/2,.012,z,b-a,.065,.053,'parapet')
                count = round((b-a)/.63)
                for j in range(count+1):
                    wall.block(d.metal,a+j*(b-a)/count,.012,19.838,.045,.046,.324,'parapet')
    # Both aerial directions show a flat roof and a short stair head with three side lights.
    # Its front is the surveyed semicircular crown; there is no large glazed ridge.
    f.block(d.light,16.95,-4.56,19.30,5.02,8.32,2.07,'stairhead')
    f.block(d.trim,16.95,-4.56,21.37,5.27,8.51,.133,'stairhead')
    f.block(d.roof,16.95,-4.56,21.503,5.14,8.43,.08,'stairhead')
    for s in (-1,1):
        for y in (-2.61,-4.85,-7.09):
            f.block(d.dark,16.95+s*2.525,y,19.87,.048,1.17,1.12,'stairhead')
            f.block(d.glass,16.95+s*2.553,y,19.95,.023,1.02,.96,'stairhead')
            f.block(d.metal,16.95+s*2.574,y,19.94,.043,.049,.98,'stairhead')
            f.block(d.trim,16.95+s*2.59,y,19.77,.18,1.37,.10,'stairhead')
    # The photographed disc is retained behind the new radial glazing bars.
    for i in range(16):
        a,b = pi*i/16,pi*(i+1)/16
        def pt(t, r):
            return (16.95+r*cos(t),.16,21.29+r*sin(t))
        f.tube(d.trim,pt(a,2.5),pt(b,2.5),.098,6)
        if i%2==0:
            f.strip(d.metal,.188,(16.95,22.44),(16.95+.875*cos(2*a),22.44+.875*sin(2*a)),.049)


def chuan_entry(f):
    d = f.d
    # The paired short colonnades follow the measured arches, not the regular upper grid.
    # Move the doors back, not the four measured freestanding columns or the upper walls.
    shafts = [d.parts[f'porch-{i}-shaft']['start'] for i in range(4)]
    axes = [f.station(p) for p in shafts]
    left,right = axes[0]-.55,axes[-1]+.55
    hall = recess(f,left,right,2.14,'plinth','envelope')
    d.omit('south-center-bands-cornice')
    terrace(f,'vestibule',left,right,-2.14,0,.15)
    terrace(f,'colonnade',.032,f.length-.018,0,3.25,.15)
    terrace(f,'approach',left-1.12,right+1.12,3.25,4.34,.15,steps=1,run=.44)
    for a,b in zip(axes,axes[1:]):
        x = (a+b)/2
        doors(hall,x-left,b-a-.81,2,3.53,.15)
        soffit_lamp(f,x,-.91,3.97)
        soffit_lamp(f,x,1.64,4.87)
        f.block(d.wood,x,-1.11,.15,b-a-.68,.85,.012,'threshold')
    for p in shafts:
        for z,r in ((.204,.535),(.335,.501),(4.52,.51),(4.62,.542)):
            d.rod(d.trim,(*p[:2],z),(*p[:2],z+.061),r,20,'portal')
    # The tall front fascia is plain on film. Keep the inferred name over the doors instead.
    f.block(d.cap,17.6,1.408,5.81,12.36,2.77,.071,'portal')
    x = (left+right)/2
    f.block(d.wood,x,.05,3.945,3.46,.15,.616,'portal')
    lettering(f,'传鉴楼',x,.135,4.25,.49)
    for a,b in ((.026,left-.027),(right+.027,f.length-.016)):
        for z,h,y in ((.024,.281,.098),(.35,.09,.071),(3.77,.11,.087)):
            f.block(d.trim if z>.3 else d.stone,(a+b)/2,(y-.018)/2,z,b-a,y+.018,h,'courses')
    for side,(a,b,posts) in enumerate(((.028,11.44,(2.63,5.71,8.69,11.23)),
                                      (23.74,f.length-.03,(23.99,26.43,29.19,31.71)))):
        mid,w = (a+b)/2,b-a
        f.block(d.light,mid,1.502,3.41,w,3.026,.255,'loggia')
        f.block(d.trim,mid,2.927,3.665,w,.347,.124,'loggia')
        f.block(d.light,mid,1.494,3.789,w,3.018,.207,'loggia')
        f.block(d.trim,mid,1.543,3.996,w,3.131,.092,'loggia')
        f.block(d.roof,mid,1.541,4.088,w-.048,2.957,.048,'loggia')
        for j,cx in enumerate(posts):
            # Thin Tuscan shafts, astragals and square abaci under the low projecting eaves.
            for z,h,r in ((.15,.16,.338),(.31,.083,.308),(.393,.072,.277),(.465,2.661,.233),
                          (3.126,.051,.26),(3.177,.061,.284),(3.238,.062,.317)):
                f.tube(d.trim if r>.255 else d.light,(cx,2.637,z),(cx,2.637,z+h),r,16,'loggia')
            f.block(d.light,cx,2.637,3.30,.698,.698,.11,'loggia')
            d.box(f'loggia-{side}-{j}',None,(.52,.52,3.26),f.pt(cx,2.637,.15),f.angle,'collision')
            f.block(d.trim,cx,1.144,3.336,.21,2.288,.074,'loggia')
            if j:
                soffit_lamp(f,(cx+posts[j-1])/2,1.36,3.41)


def chuan_east(f, rows):
    # Reverse aerial: broad pale panel in the south red field, then three vertical stacks.
    d = f.d
    f.block(d.brick,3.32,.042,4.187,6.62,.10,9.865,'piers')
    panel = [(3.34+sx*2.19+.32*cos(t*pi/8),8.85+sz*3.38+.32*sin(t*pi/8))
             for i,(sx,sz) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
             for t in range(4*i,4*i+5)]
    f.profile(d.trim,panel,.125,.072,'blind')
    for x in (6.94,10.05,13.13,f.length-.24):
        f.block(d.brick,x,.041,4.187,.56,.10,9.865,'piers')
    for i,x in enumerate((8.47,11.57,14.83)):
        for j,(z,t) in enumerate(rows[:3]):
            window(f,x,z,t,1.78,i+j)
        arch(f,x,1.55,.51,1.92)
    for i,x in enumerate(stations(f.length,4,1.33)):
        window(f,x,*rows[-1],1.68,i,casing=True)


def chuanjian():
    d = School('chuanjian',682064900,'参照 _chuanjian_entrance、_bays，推定背面遮挡窗、门扇及匾额。')
    sources,locator,note = d.observation
    d.basis(sources+['alumni-walk-02','history-6','south-military-24','poi-s4','nk-flight-635',
                     'nk-flight-908','sky22-600'],
            locator+' 校史图6南门两侧拱窗前细柱、军训24图檐口，航拍63.5秒宽阶、90.8秒及反角60秒平屋顶、梯间与东端盲墙。'
            '保留四柱及窗轴；展示层将首层实心基座、碰撞和下通线脚在门厅处退入2.14m，按侧翼约3m凹深补两侧柱廊。净深、柱径及台阶均为推定。',note)
    rows = [(4.62,6.68),(8.36,10.30),(11.98,13.93),(15.63,17.58)]
    for i,f in enumerate(d.edges):
        if i!=7:
            f.course(d.stone,.024,.281,.098)
            f.course(d.trim,3.782,.111,.133)
        if i in (1,4,5,7,9,10,12,13,15):
            pipe(f,.286,18.54)
        if i in (0,3,6,8,11,14):
            for j,(z,t) in enumerate(rows):
                window(f,f.length/2,z,t,min(1.22,f.length-.65),j+i,.086 if i in (6,8) else 0)
            if f.length>2.85:
                arch(f,f.length/2,1.33,.51,1.982)
    # Follow each observed opening, not an averaged pitch. Do not add windows to the west blind panels.
    for i,name in ((2,'west-north'),(4,'west-south'),(5,'south-west'),(7,'south-center'),
                   (9,'south-east'),(13,'north-east'),(15,'north-center'),(1,'north-west')):
        f = d.edges[i]
        for j in range(2,6):
            key = f'{name}-row{j}-frame'
            if key not in d.parts:
                continue
            for k,(x,w,z,top) in enumerate(f.measured(key)):
                f.block(d.trim,x,.109,z-.115,w+.191,.257,.112)
                if j==5:
                    f.block(d.light,x,.076,top+.01,w+.248,.195,.118)
                elif j in (3,4) and (k+i+j)%4==1:
                    condenser(f,x,z-.79)
        if name+'-arcs-frame' in d.parts:
            for x,w,z,s in f.measured(name+'-arcs-frame',38):
                arch(f,x,w,z,s,existing=True,fan=i not in (2,4))
    # New end and rear bays align to the west end heights and the observed fourth-storey row.
    chuan_east(d.edges[10],rows)
    for i,n in ((12,3),(13,3),(15,7)):
        f = d.edges[i]
        xs = stations(f.length,n)
        if i in (13,15):
            xs = [x for x,*_ in f.measured('north-east-row5-frame' if i==13 else 'north-center-fourth-frame')]
        if i!=15:
            for x in [.25]+[(a+b)/2 for a,b in zip(xs,xs[1:])]+[f.length-.25]:
                f.block(d.brick,x,.035,4.187,.486 if x in (.25,f.length-.25) else .781,.09,9.865,'piers')
        for k,x in enumerate(xs):
            for j,(z,t) in enumerate(rows):
                if (i==15 and j>=2) or (i==13 and j==3):
                    continue
                window(f,x,z,t,1.646 if i==15 else 1.796,2*i+k+3*j,casing=j==3)
                if j==2 and k%3==1:
                    condenser(f,x,z-.79)
            if i==15:
                f.block(d.trim,x,.111,11.86,1.9,.26,.11)
                f.block(d.dark,x,.134,12.03,.056,.061,1.853,'casements')
            arch(f,x,1.553,.51,1.912)
    for x in stations(d.edges[1].length,3):
        arch(d.edges[1],x,1.59,.51,1.895)
    window(d.edges[1],1.27,4.62,6.68,1.15,8,.087)
    for x in (1.412,25.12,32.52):
        arch(d.edges[7],x,1.432,.51,1.974)
    chuan_entry(d.edges[7])
    chuan_roof(d)
    d.save()


def modern_bay(f, x, south, seed, partial=False, width=1.4, ground=True):
    d = f.d
    rows = ([(6.09,7.98),(9.42,11.38),(12.71,14.71),(16.32,17.93)] if south else
            [(5.96,7.66),(9.09,11.06),(12.37,14.21),(15.79,17.50)])
    if ground:
        arch(f,x,1.667,.36,2.348 if south else 2.265,off=.075 if south else 0)
    for i,(z,t) in enumerate(rows[:2] if partial else rows):
        window(f,x,z,t,width-.051 if i==3 else width,seed+i*3)
    h0 = rows[0][0]-.153
    h1 = 12.54 if partial else rows[2][1]+.071
    for side in (-1,1):
        f.block(d.trim,x+side*(width/2+.131),.05,h0,.191,.137,h1-h0,'jambs')
    if not partial:
        f.block(d.trim,x,.084,h1,width+.731,.206,.185,'jambs')
        f.block(d.trim,x,.117,h1-.089,.458,.228,.395,'jambs')


def pier(f, x, south, partial=False):
    d = f.d
    z = 5.8 if south else 5.6
    top = 12.332 if partial else (15.125 if south else 14.58)
    f.block(d.trim,x,.141,z,.564,.321,top-z,'piers')
    f.block(d.light,x,.192,z-.307,.764,.402,.31,'piers')
    if not partial:
        f.block(d.light,x,.18,top,.798,.395,.258,'piers')


def modern_wall(f, n, south=True):
    xs = stations(f.length,n,.18)
    for i,x in enumerate(xs):
        modern_bay(f,x,south,i)
        if i:
            pier(f,(xs[i-1]+x)/2,south)


def eastern_extension(d):
    # Two disjoint extrusions: wing2 ends at the surveyed working section 2618–2621.
    # Continue southwards along the real west setback; the rear court stays open.
    plan = [d.plan[i] for i in (0,1,2,3,16,17,18)]
    d.poly('east-wall',d.brick,plan,height=15.52)
    d.poly('east-belt',d.trim,plan,z=15.52,height=.25)
    d.poly('east-attic',d.light,plan,z=15.77,height=2.84)
    d.poly('east-soffit',d.trim,plan,z=18.61,height=.38)
    d.poly('east-eave',d.light,plan,z=18.99,height=.277)
    d.poly('east-envelope',None,plan,height=19.267,role='collision')
    for i in (0,1,2,3,16,17):
        f = d.edges[i]
        f.course(d.trim,15.524,.235,.23)
        f.course(d.trim,18.612,.373,.326)
        f.course(d.light,18.992,.272,.556)
    # Join the original hip's east triangular section exactly, instead of doubling its slopes.
    q0,_,_,q3,tip,_ = [tuple(v) for v in d.parts['wing2-hip']['vertices']]
    e = d.edges[2]
    a,b = [e.pt(x,.65,19.27) for x in (-.65,e.length+.65)]
    c,t = [e.pt(x,-17.535,19.27) for x in (e.length+.65,-.65)]
    lo,mid,hi = [e.pt(x,-8.44,22.11) for x in (5.93,e.station(tip),e.length-5.93)]
    # Arrange all slopes CCW from above, with hips to the two short ends and two valley flashings.
    pts = [t,a,b,c,q0,q3,lo,mid,hi,tip]
    faces = [[0,1,6],[1,2,8,7,6],[2,3,8],[3,4,8],[4,7,8],[4,9,7],
             [9,5,7],[5,6,7],[5,0,6],[5,9,4],[5,4,3,2,1,0]]
    d.solid(d.roof,pts,faces,'east-hip')
    for p,q in ((lo,hi),(lo,a),(lo,t),(hi,b),(hi,c),(tip,mid),(q0,mid),(q3,mid)):
        d.rod(d.cap,p,q,.077,8,'ridges')
    for j in (1,2):
        corners = d.parts[f'wing{j}-hip']['vertices']
        for a,b in ((4,5),(0,4),(1,5),(2,5),(3,4)):
            d.rod(d.cap,corners[a],corners[b],.074,8,'ridges')


def dormer(f, x, z):
    d = f.d
    # The cheek walls extend to the main pitch. A narrower back slope meets it behind the ridge.
    f.profile(d.trim,[(x-.943,z-.021),(x+.943,z-.021),(x+.943,z+1.43),
                      (x,z+2.056),(x-.943,z+1.43)],-.281,-4.62,'dormer')
    for side in (-1,1):
        a,b = (x-1.082,x) if side<0 else (x,x+1.082)
        p,q = (1.405,2.051) if side<0 else (2.051,1.405)
        f.profile(d.roof,[(a,z+p),(b,z+q),(b,z+q+.143),(a,z+p+.143)],-.126,-4.847,'dormer')
        f.strip(d.trim,-.117,(a,z+p+.013),(b,z+q+.013),.066)
    r = .458
    def span(radius):
        return [(x-radius,z+.156),(x+radius,z+.156)] + [
            (x+radius*cos(i*pi/8),z+1+radius*sin(i*pi/8)) for i in range(9)]
    f.face(d.dark,-.275,span(r),'dormer',.018)
    f.face(d.glass,-.267,[(a,h+.023) for a,h in span(r-.07)],'dormer',.016)
    f.panel(d.metal,x,-.255,z+.175,.046,1.202,'dormer')
    f.panel(d.metal,x,-.248,z+.946,.831,.054,'dormer')


def stone_turning(f, x, y, z, profile, sides=10):
    vertices = [f.pt(x+r*cos(2*pi*j/sides),y-r*sin(2*pi*j/sides),z+h)
                for h,r in profile for j in range(sides)]
    end = len(vertices)-sides
    faces = [list(reversed(range(sides))),list(range(end,end+sides))]
    for i in range(0,end,sides):
        for j in range(sides):
            a,b = i+j,i+(j+1)%sides
            faces.append([a,b,b+sides,a+sides])
    f.d.solid(f.d.trim,vertices,faces,'turnings')


def balustrade(f, a, b, y, z):
    for h,depth in ((0,.23),(.716,.28)):
        f.block(f.d.trim,(a+b)/2,y,z+h,b-a,depth,.105,'parapet')
    count = round((b-a)/.292)
    for i in range(count):
        stone_turning(f,a+(i+.5)*(b-a)/count,y,z,
                      ((.105,.092),(.154,.092),(.235,.055),(.352,.094),(.445,.091),
                       (.57,.052),(.661,.071),(.716,.084)),8)


def west_gallery(f):
    # Four shallow openings on the track end. Retain the surveyed windows on the inner wall.
    d = f.d
    axes = [x for x,*_ in f.measured('wing1-west-arches-frame',38)]
    posts = [3.06]+[(a+b)/2 for a,b in zip(axes,axes[1:])]+[16.12]
    a,b = posts[0]-.313,posts[-1]+.313
    y = 2.755
    terrace(f,'arcade',a,b,0,y+.313,.48,steps=3,run=.293,setback=.626)
    f.block(d.light,(a+b)/2,(y+.313)/2,4.347,b-a,y+.313,.352,'arcade')
    for z,h,reach,m in ((4.699,.131,3.17,d.trim),(4.83,.102,3.251,d.light), (4.932,.065,3.187,d.cap)):
        f.block(m,(a+b)/2,reach/2,z,b-a+.183,reach,h,'arcade')
    for i,x in enumerate(posts):
        f.block(d.trim,x,y,.48,.626,.626,2.449,'arcade')
        f.block(d.light,x,y,2.929,.749,.752,.121,'arcade')
        for s in (-1,1):
            f.block(d.light,x+s*.19,y+.316,.601,.159,.057,2.31,'arcade')
        d.box(f'arcade-pier-{i}',None,(.626,.626,2.57),f.pt(x,y,.48),f.angle,'collision')
        if 0<i<len(posts)-1:
            f.block(d.trim,x,1.221,4.198,.343,2.442,.149,'arcade')
        else:
            # Open end returns have the same spring as the track-facing ones.
            s = -1 if not i else 1
            wall = Wall(d,f.pt(x+s*.313,1.221,0)[:2],f.pt(x+s*.313,1.221-s,0)[:2])
            arcade_head(wall,-1.221,1.221)
        if i:
            left = posts[i-1]
            mid = (left+x)/2
            arcade_head(f,left,x,y+.313)
            soffit_lamp(f,mid,1.365,4.347)
            balustrade(f,left,x,y,4.997)
            if i in (1,4):
                balustrade(f,left+.313,x-.313,y,.48)
                d.box(f'arcade-rail-{i}',None,(x-left-.626,.25,.821),f.pt(mid,y,.48),f.angle,'collision')


def arcade_head(f, left, right, face=0):
    d = f.d
    x = (left+right)/2
    r = (right-left)/2-.313
    curve = [(x-r*cos(pi*i/12),3.05+.414*sin(pi*i/12)) for i in range(13)]
    f.profile(d.light,[(left,3.05),*curve,(right,3.05),(right,4.347),(left,4.347)],face,face-.626,'arcade')
    f.profile(d.trim,curve+[(u,z+.126) for u,z in reversed(curve)],face+.073,face,'archivolt')
    f.profile(d.trim,[(x-.113,3.422),(x+.113,3.422),(x+.162,3.754),(x-.162,3.754)],
              face+.124,face+.054,'archivolt')


def north_entry(f):
    d = f.d
    x = 30.19
    for cx,w,z,t in f.measured('wing1-north-lancets-frame'):
        for i in range(1,6):
            f.block(d.metal,cx,.807,z+(t-z)*i/6,w-.062,.076,.076,'portal')
    hall = recess(f,x-3.23,x+3.23,1.47,'wing1-base','wing1-envelope')
    terrace(f,'hall',x-3.23,x+3.23,-1.47,0,.84)
    terrace(f,'porch',x-5.35,x+5.35,0,4.13,.84,steps=5,run=.36)
    doors(hall,3.23,5.37,6,4.03,.84)
    for cx in (x-1.78,x+1.78):
        soffit_lamp(f,cx,2.04,4.21)
    for sign in (-1,1):
        cx = x+sign*4.093
        f.block(d.stone,cx,1.963,.84,1.752,3.926,4.34,'portal')
        d.box(f'porch-pier-{sign+1}',None,(1.752,3.926,3.37),f.pt(cx,1.963,.84),f.angle,'collision')
        for i in range(10):
            for dx in (-.453,.453):
                f.block(d.trim,cx+dx,3.933,.852+i*.434,.885,.132,.416,'ashlar')
            f.block(d.trim,cx+sign*.896,1.94,.852+i*.434,.062,3.842,.416,'ashlar')
        f.block(d.cap,cx,3.041,5.18,1.931,2.083,.133,'portal')
        f.block(d.light,cx,3.041,5.313,1.664,1.762,.105,'portal')
        stone_turning(f,cx,3.041,5.418,((0,.377),(.124,.38),(.181,.235),(.318,.203),
                                        (.462,.346),(.655,.424),(.724,.452),(.81,.452)),20)
    f.block(d.trim,x,1.949,4.21,6.454,3.898,.82,'portal')
    f.block(d.cap,x,2.004,5.03,6.39,3.761,.116,'portal')
    f.block(d.light,x,3.923,4.684,6.381,.102,.376,'portal')
    # The arched shell and oculus sit in front of the existing estimated roof envelope.
    arc = [(x+2.013*cos(i*pi/24),21.27+2.29*sin(i*pi/24)) for i in range(25)]
    f.profile(d.light,[(x-2.013,18.63),(x+2.013,18.63),*arc],1.021,.571,'frontispiece')
    for i in range(1,12):
        t = i*pi/12
        f.strip(d.trim,1.045,(x,21.27),(x+1.88*cos(t),21.27+2.12*sin(t)),.064)
    for (u,h),(v,k) in zip(arc,arc[1:]):
        f.tube(d.trim,(u,1.02,h),(v,1.02,k),.115,8,'frontispiece')
    f.block(d.trim,x,1.001,21.12,4.456,.483,.215,'frontispiece')
    f.tube(d.trim,(x,.98,20.014),(x,1.223,20.014),.927,32,'frontispiece')
    f.tube(d.dark,(x,1.223,20.014),(x,1.244,20.014),.703,32,'frontispiece')
    stone_turning(f,x,.977,23.423,((0,.19),(.28,.19),(.44,.285),(.61,.21),(.82,.046)),16)
    for a,b in ((10.14,23.96),(36.38,50.97)):
        balustrade(f,a,b,.239,5.054)


def rounded_lobby(d):
    # Round the outside of each measured facet, instead of circumscribing the vestibule in a box.
    # Narrow curved returns between successive outward normals keep the photographed footprint.
    edges = d.edges[11:15]
    center = d.edges[12]
    x = center.length/2
    ring = [d.plan[i] for i in (4,5,10,11,12,13,14,15,16)]
    d.poly('link-envelope',None,ring,height=18.437,role='collision')
    d.poly('link-plinth',d.light,ring,height=5.042)
    d.poly('link-wall',d.brick,ring,z=5.042,height=10.31)
    d.poly('link-attic',d.trim,ring,z=15.352,height=2.92)
    d.poly('link-slab',d.cap,ring,z=18.272,height=.165)
    for i,n in ((4,5),(10,1),(15,1)):
        f = d.edges[i]
        f.course(d.stone,.025,.312,.117)
        f.course(d.trim,4.961,.202,.205)
        f.course(d.trim,15.25,.171,.208)
        f.course(d.light,18.134,.29,.313)
        modern_wall(f,n,False)
    # Raised lantern and roof returns.
    east = d.edges[4]
    lantern = [d.plan[i] for i in range(11,16)] + [east.pt(t,-.47,0)[:2] for t in (5.02,13.423)]
    d.poly('lantern',d.cap,lantern,z=18.437,height=2.905)
    d.poly('lantern-top',d.roof,lantern,z=21.342,height=.127)
    for a,b in zip(lantern[4:],lantern[5:]+lantern[:1]):
        wall = Wall(d,a,b)
        wall.course(d.trim,21.121,.31,.217)
        for u in stations(wall.length,3):
            wall.panel(d.sky,u,.017,18.767,wall.length/3-.148,2.014)
    sweep = []
    for k,f in enumerate(edges):
        # Offset curtain wall with contrast spandrels and a segmented round at each corner.
        strips = [Wall(d,f.pt(0,.294,0)[:2],f.pt(f.length,.294,0)[:2])]
        if k+1<len(edges):
            nextwall = edges[k+1]
            turn = (nextwall.angle-f.angle) % (2*pi)
            corner = nextwall.a
            arc = [(corner[0]+.294*sin(f.angle+turn*i/4),corner[1]-.294*cos(f.angle+turn*i/4)) for i in range(5)]
            strips += [Wall(d,a,b) for a,b in zip(arc,arc[1:])]
        for j,s in enumerate(strips):
            for i,(low,high) in enumerate(((.343,4.166),(4.166,7.71),(7.71,11.25),
                                           (11.25,14.78),(14.78,18.46),(18.46,21.34))):
                if i==0 and k==1 and j==0:
                    continue
                s.panel(d.sky if i%3==2 else d.glass,s.length/2,0,low,s.length,high-low,'curtain')
                s.panel(d.cap,s.length/2,.009,high-.281,s.length,.274,'curtain')
                s.panel(d.metal,s.length/2,.014,high-.932,s.length,.075,'curtain')
            sweep.append(s)
        divisions = 3 if f.length>3 else 2
        for i in range(divisions):
            z = 4.207 if k==1 and i else .332
            f.block(d.metal,f.length*i/divisions,.181,z,.089,.36,21.191-z,'curtain')
    # Shared section rings avoid overlaps between radial pieces on the rounded nose.
    stations_xy = [s.a for s in sweep] + [sweep[-1].pt(sweep[-1].length,0,0)[:2]]
    for z,h,m in ((.01,.333,d.stone),(4.069,.174,d.metal),(18.29,.19,d.metal),(21.18,.27,d.trim)):
        verts,faces = [],[]
        for i,(px,py) in enumerate(stations_xy):
            left,right = sweep[max(0,i-1)],sweep[min(i,len(sweep)-1)]
            scale = 1/(1+left.u*right.u+left.v*right.v)
            dx,dy = (left.v+right.v)*scale,-(left.u+right.u)*scale
            for offset,t in ((.052,z),(.052,z+h),(-.187,z+h),(-.187,z)):
                verts.append((px+dx*offset,py+dy*offset,t))
            if i:
                a = (i-1)*4
                for j in range(4):
                    b,c = a+j,a+(j+1)%4
                    faces.append([b,b+4,c+4,c])
        faces.extend(([0,1,2,3],list(reversed(range(len(verts)-4,len(verts))))))
        d.solid(m,verts,faces,'curtain')
    for wall,u in ((edges[0],0),(edges[-1],edges[-1].length)):
        wall.block(d.trim,u,.17,.012,.197,.451,21.342,'curtain')
    landing(center,x,7.567,2.712)
    doors(center,x,2.634,4,3.78,y=.335)
    for sign in (-1,1):
        cx = x+sign*2.838
        center.block(d.stone,cx,1.44,.30,.51,.51,.263,'portal')
        center.tube(d.metal,(cx,1.44,.563),(cx,1.44,3.895),.132,12)
        for dx in (-.518,.518):
            center.tube(d.metal,(cx,1.44,2.83),(cx+dx,1.44-dx,3.896),.055)
    # Radial steel ribs and a glazed half-oval canopy with a separate soffit and rolled leading edge.
    setback, reach, rim = 1.441, 5.012, .068
    hub = center.pt(x,-setback,4.193)
    for i in range(24):
        a,b = pi*i/24,pi*(i+1)/24
        p,q = [center.pt(x+4.398*cos(t),reach*sin(t)-setback,3.865) for t in (a,b)]
        d.face(d.sky,[hub,q,p],'canopy')
        d.face(d.metal,[(*hub[:2],4.063),(*p[:2],3.735),(*q[:2],3.735)],'canopy')
        d.face(d.cap,[(*q[:2],3.735),(*p[:2],3.735),p,q],'canopy')
        if i%2==0:
            d.rod(d.metal,hub,p,.046,8,'canopy')
        d.rod(d.metal,p,q,rim,8,'canopy')
    # Seat the board over the rolled rim, with 27 mm of wood in front of it.
    face = reach-setback+rim+.027
    center.block(d.wood,x,face-.099,3.62,4.115,.198,.94,'portal')
    center.block(d.gold,x,face-.095,4.56,4.186,.223,.064,'portal')
    lettering(center,'综合楼',x,face+.012,4.09,.74,relief=.012)


def complex_school():
    d = School('complex',682064901,'参照 _ZONGHE、_west_lobby、_north_hall、_hipped_roof、_bays，推定回廊及门厅、东翼体量与接脊、背面坡窗、内院及树后开间。')
    sources,locator,note = d.observation
    d.basis(sources+['alumni-walk-02','south-fall-12','south-spring24-06','nk-flight-182',
                     'nk-flight-540','sky22-600'],
            locator+' 北翼西端秋运12图、春运6图可见四道浅拱、方柱和瓶栏，按原窗轴与低檐推定廊深和端部回拱；'
            '航拍18.2、54、反角60秒核对宽阶、砌块门廊、顶饰与圆窗。首层基座与碰撞在北门洞处局部退入，原楼身、上层坡顶和窗位不动。',note)
    eastern_extension(d)
    for i in (0,1,2,3,5,6,7,8,9,16,17,18,19,20):
        f = d.edges[i]
        south = i in (0,1,2,3,16,17,18,19,20)
        if south:
            f.course(d.light,.315,4.565,.07)
            f.course(d.light,4.984,.183,.07)
        if i!=7:
            f.course(d.stone,.022,.293,.149)
        else:
            for a,b in ((.03,26.96),(33.42,f.length-.03)):
                f.block(d.stone,(a+b)/2,.068,.022,b-a,.162,.293,'courses')
        f.course(d.trim,5.167 if south else 4.938,.21,.229)
        f.course(d.light,4.88 if south else 4.646,.104,.161)
        if f.length>7:
            pipe(f,.691,18.87 if south else 18.31)
        if f.length>18 and i not in (9,18,20):
            pipe(f,f.length-.698,18.87 if south else 18.31)
    for i,n in ((0,5),(2,12),(3,2),(5,2),(6,5),(9,12),(16,1),(17,2),(20,11)):
        modern_wall(d.edges[i],n,i not in (5,6,9))
    # Fill only the lower rows beneath the raised south wing's surveyed top lights.
    f = d.edges[18]
    for k,(x,*_) in enumerate(f.measured('wing2-north-windows0-frame')):
        modern_bay(f,x,True,k,partial=True)
    for x,*_ in f.measured('wing2-north-piers-trim'):
        pier(f,x,True,partial=True)
    for k,x in enumerate((1.989,5.26,8.49,11.756,37.996)):
        modern_bay(f,x,True,k)
        if k<4:
            pier(f,x+1.629,True)
    west = d.edges[19]
    for x,*_ in west.measured('wing2-west-side0-frame'):
        modern_bay(west,x,True,5,partial=True,width=1.44,ground=False)
    for x in (3.32,6.97,10.39,13.47):
        arch(west,x,1.666,.36,2.348,.075)
    for x,*_ in west.measured('wing2-west-piers-trim'):
        west.block(d.trim,x,.178,5.807,.889,.397,6.69,'piers')
    window(west,8.68,6.09,12.705,1.613,4)
    for z in (7.56,9.251,10.94):
        west.block(d.metal,8.68,.137,z,1.55,.077,.065,'casements')
    # Northern entrance and extant courtyard arches keep all their original bay positions.
    for i,key in ((7,'wing1-north-arch-frame'),(8,'wing1-west-arches-frame')):
        f = d.edges[i]
        for x,w,z,s in f.measured(key,38):
            arch(f,x,w,z,s,existing=True)
    for x,*_ in d.edges[7].measured('wing1-north-windows0-frame'):
        if x<24:
            arch(d.edges[7],x,1.687,.34,2.265)
    north_entry(d.edges[7])
    west_gallery(d.edges[8])
    # South end stair: continuous glazing is set between two framed classroom stacks.
    end = d.edges[1]
    for i,x in enumerate((2.095,5.12,11.76,14.789)):
        modern_bay(end,x,True,i)
    cx = end.length/2
    end.block(d.trim,cx,.185,5.44,4.19,.407,13.11,'stairs')
    end.block(d.dark,cx,.401,5.925,3.26,.131,12.034,'stairs')
    for i in range(7):
        end.panel(d.glass if i%2 else d.sky,cx,.475,6.026+1.686*i,3.091,1.579)
    for dx in (-.51,.51):
        end.block(d.metal,cx+dx,.491,6.018,.084,.072,11.79,'stairs')
    landing(end,cx,5.067,1.812)
    doors(end,cx,3.82,4,3.806)
    end.block(d.trim,cx,1.083,4.099,5.11,2.31,.313,'portal')
    end.block(d.cap,cx,1.09,4.412,5.319,2.43,.129,'portal')
    for s in (-1,1):
        end.tube(d.metal,(cx+s*1.936,.34,5.865),(cx+s*1.936,2.02,4.54),.053)
    for i,n,margin,z in ((9,9,4.47,18.69),(20,8,3.47,19.27),(2,9,4.732,19.27),(0,3,3.04,19.27)):
        wall = d.edges[i]
        for x in stations(wall.length,n,margin):
            dormer(wall,x,z)
    for i in (7,18):
        name = 'wing1' if i==7 else 'wing2'
        f = d.edges[i]
        for x,w,z,s in f.measured(name+'-north-dormer-frame',38):
            f.panel(d.metal,x,-.136,z+.033,.044,s-z+w/2-.09,'dormer')
    rounded_lobby(d)
    d.save()


if __name__ == '__main__':
    chuanjian()
    complex_school()
