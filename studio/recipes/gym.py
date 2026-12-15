"""Court-side ensemble. Facade stations increase to the viewer's right, in metres."""
from math import atan2, cos, dist, pi, sin

from campus_studio.detail import Detail


class Kit:
    def __init__(self, asset, note):
        self.d = Detail('south-' + asset, 'archive/retired-model-20261214T125448Z/gym.py · ' + note)
        self.parts = {c.id: c for c in self.d.asset.components}
        prefix = self.d.id + '-'
        self.stone = prefix + ('facing' if asset == 'tower' else 'stone')
        self.trim = prefix + 'trim'
        self.frame = prefix + 'frame'
        self.glass = prefix + 'glass'
        self.joint = prefix + 'joints' if asset != 'gym' else self.d.mat('joint', 'ac9c90', '浅灰褐板缝')
        self.sill = self.d.mat('sill', 'bcaa97', '石质窗台及券脚')
        self.dark = self.d.mat('shadow', '786d67', '阴影线与压顶')
        self.plinth = self.d.mat('plinth', '968980', '磨砂花岗石勒脚')
        self.sash = self.d.mat('sash', '819195', '灰绿烤漆铝框', roughness=.44, metallic=.4)
        self.zinc = self.d.mat('zinc', 'bcc3bf', '镀锌板、管箍及扶手', roughness=.42, metallic=.52)
        self.brass = self.d.mat('brass', 'b99b63', '黄铜五金', roughness=.38, metallic=.6)
        self.light = self.d.mat('light', 'ffe6b8', '门灯乳白玻璃', roughness=.34)
        self.seam = self.d.mat('seam', '345879', '青蓝咬口及包边', roughness=.46, metallic=.38)

    def ring(self, name):
        return self.parts[name].geometry['outer']

    def vertices(self, name):
        return self.parts[name].geometry['vertices']

    def walls(self, points):
        return [Wall(self, a, b) for a, b in zip(points, points[1:] + points[:1])]


class Wall:
    def __init__(self, kit, a, b):
        self.k = kit
        self.a = a
        self.length = dist(a, b)
        self.angle = atan2(b[1] - a[1], b[0] - a[0])
        self.c, self.s = cos(self.angle), sin(self.angle)

    def p(self, u, z, out=0):
        return self.a[0] + u*self.c + out*self.s, self.a[1] + u*self.s - out*self.c, z

    def centres(self, name, count=8):
        v = self.k.vertices(name)
        for i in range(0, len(v), count):
            x = (v[i][0] + v[i+1][0])/2 - self.a[0]
            y = (v[i][1] + v[i+1][1])/2 - self.a[1]
            yield x*self.c + y*self.s

    def b(self, mat, x, z, w, h, front, back=-.012, group='trim'):
        return self.k.d.block(mat, self.p(x, z, (front+back)/2), (w, front-back, h), self.angle, group)

    def panel(self, mat, x, z, w, h, out, group='coursing'):
        self.k.d.face(mat, [self.p(x+i*w/2, z+j*h, out) for i,j in ((-1,0),(1,0),(1,1),(-1,1))], group)

    def line(self, mat, start, end, r, group='metal'):
        self.k.d.rod(mat, self.p(*start), self.p(*end), r, 8, group)

    def course(self, mat, z, h, depth, start=0, end=None):
        if end is None:
            end = self.length
        if start >= 0 and end <= self.length:
            self.b(mat, (start+end)/2, z, end-start, h, depth, 0)
            return
        # Mitred returns, not two overlapping flat-ended lengths at a corner.
        section = ((start,depth),(end,depth),(min(end,self.length),0),(max(0,start),0))
        verts = [self.p(x,height,d) for height in (z,z+h) for x,d in section]
        faces = [(3,2,1,0),(4,5,6,7)]+[(i,(i+1)%4,4+(i+1)%4,4+i) for i in range(4)]
        self.k.d.solid(mat,verts,faces,'coping')

    def grid(self, bottom, top, step=2.48, skip=()):
        # Flush joints stop at the projecting window and belt courses.
        n = max(1, round(self.length/step))
        for i in range(1, n):
            self.b(self.k.joint, i*self.length/n, bottom+.007, .019, top-bottom-.014, .0038, -.002,'coursing')
        for i in range(1, round(top/.78)+1):
            z = i*.78
            if bottom < z < top-.03 and all(abs(z-a) > .12 for a in skip):
                self.panel(self.k.joint, self.length/2, z, self.length, .024, .0016)

    def cornice(self, top):
        for dz,h,dep,mat in ((-1.04,.12,.18,self.k.dark),(-.92,.51,.14,self.k.sill),
                             (-.41,.21,.26,self.k.trim),(-.20,.2,.37,self.k.dark)):
            self.course(mat, top+dz, h, dep, -dep, self.length+dep)

    def prism(self, mat, contour, front, back, group='arches'):
        # Local coordinates (station, height, outward) are right-handed.
        n = len(contour)
        vertices = [self.p(x, z, d) for d in (front, back) for x,z in contour]
        faces = [[i, n+i, n+(i+1)%n, (i+1)%n] for i in range(n)]
        for i in range(1, n-1):
            faces.extend(((0,i,i+1), (n,n+i+1,n+i)))
        self.k.d.solid(mat, vertices, faces, group)

    def ring(self, x, z, r, thickness, out, base=-.032, n=16):
        for j in range(n):
            def pt(radius, a):
                return x+radius*cos(pi*a/n), z+radius*sin(pi*a/n)
            radius = r+thickness*(1.23 if j in (n//2-1,n//2) else 1)
            self.prism(self.k.trim if j%2 else self.k.sill,
                       [pt(r,j),pt(radius,j),pt(radius,j+1),pt(r,j+1)], out, base)

    def arch(self, x, bottom, spring, r, existing=False, offset=0, large=False):
        k = self.k
        if not existing:
            for rad,mat,back,front in ((r,k.frame,-.01,.12),(r-.079,k.glass,.11,.13)):
                path = [(x-rad,bottom+r-rad),(x+rad,bottom+r-rad)]
                path += [(x+rad*cos(pi*j/16), spring+rad*sin(pi*j/16)) for j in range(17)]
                self.prism(mat, path, offset+front, offset+back)
            self.b(k.frame,x,spring-.03,2*r-.06,.06,offset+.171,offset+.115)
        trim = .26 if large else .14
        self.ring(x,spring,r,trim,offset+.24,offset-.032)
        for side in (-1,1):
            u = x+side*(r+trim/2)
            self.b(k.sill,u,bottom,trim,spring-bottom,.205+offset,offset-.024)
            self.b(k.trim,u,spring-.12,trim+.135,.14,.27+offset,offset-.018)
        self.b(k.sill,x,bottom-.12,2*(r+trim)+.16,.12,.265+offset,offset-.01)
        for i in range(1, 8 if large else 4):
            a = pi*i/(8 if large else 4)
            self.line(k.sash,(x,spring,.15+offset),
                      (x+(r-.04)*cos(a),spring+(r-.04)*sin(a),offset+.15),.029)
        if not large:
            for f in (-.48,.48):
                self.b(k.sash,x+r*f,bottom+.04,.039,spring-bottom-.04,.162+offset,.121+offset)
            self.b(k.frame,x,bottom+.86,2*r-.07,.054,.16+offset,.108+offset)

    def opening(self, x, z, width, h, existing=False, tall=False, offset=0, central=True):
        k = self.k
        if not existing:
            self.b(k.frame,x,z,width,h,.12+offset,offset-.012,'windows')
            self.b(k.glass,x,z+.074,width-.148,h-.148,.13+offset,.116+offset,'windows')
        if central and not (existing and tall):
            self.b(k.frame,x,z+.037,.047,h-.074,.164+offset,.12+offset,'windows')
        for f in ((.14,.37,.55,.87) if tall else (.72,)):
            self.b(k.sash,x,z+h*f,width-.06,.048,.157+offset,.118+offset,'windows')
        for sign in (-1,1):
            self.b(k.sill,x+sign*(width+.085)/2,z,.085,h,offset+.165,offset-.01,'reveals')
            if tall:
                self.line(k.sash,(x,z+h*.87,offset+.151),(x+sign*(width/2-.05),z+h-.05,offset+.151),.023)
        if not (existing and tall):
            self.b(k.sill,x,z-.098,width+.30,.098,.215+offset,offset-.01,'reveals')
        self.b(k.trim,x,z+h,width+.29,.11,.205+offset,offset-.01,'reveals')

    def doors(self, x, width, pairs, offset=0, base=.05, existing=False):
        k = self.k
        if not existing:
            self.b(k.frame,x,base,width+.15,3.15,.138+offset,offset-.012,'doors')
            self.b(k.glass,x,base+.06,width,3.02,.154+offset,.13+offset,'doors')
        for i in range(2*pairs+1):
            self.b(k.zinc,x+width*(i/(2*pairs)-.5),base+.029,.073,3.10,.225+offset,.134+offset,'doors')
        for z,h in ((.008,.17),(2.49,.09),(3.06,.102)):
            self.b(k.zinc,x,base+z,width+.09,h,.234+offset,.126+offset,'doors')
        self.panel(k.zinc,x,base+1.36,width,.053,.1556+offset,'doors')
        for i in range(pairs):
            for sign in (-1,1):
                u = x+width*((i+.5)/pairs-.5)+.118*sign
                self.line(k.brass,(u,base+.79,.29+offset),(u,base+1.52,.29+offset),.025)
                for z in (.83,1.48):
                    self.line(k.brass,(u,base+z,.136+offset),(u,base+z,.29+offset),.021)
        self.b(k.plinth,x,.016,width+.49,base+.018,.52+offset,offset-.025,'doors')

    def canopy(self, x, width, depth, offset=0):
        k = self.k
        self.b(k.frame,x,3.43,width,.14,depth+offset,offset-.018,'porch')
        self.b(k.glass,x,3.57,width-.12,.072,depth+offset-.08,offset-.012,'porch')
        self.b(k.zinc,x,3.49,width+.085,.18,depth+offset+.047,depth+offset-.078,'porch')
        for i in range(7):
            self.b(k.sash,x+(i-3)*(width-.19)/6,3.62,.064,.064,depth+offset-.055,offset-.009,'porch')
        for sign in (-1,1):
            u = x+sign*(width/2-.37)
            self.line(k.frame,(u,3.63,depth+offset-.25),(u,4.5,offset),.046)
            self.b(k.light,x+sign*.22*width,3.34,.46,.1,offset+depth*.56,offset+depth*.44,'porch')

    def drain(self, x, high, low=.26, out=.37):
        k = self.k
        self.line(k.zinc,(x,low+.22,out),(x,high,out),.075,'pipes')
        self.line(k.zinc,(x,low+.22,out),(x,low,out+.21),.078,'pipes')
        self.b(k.sash,x,high-.205,.29,.28,out+.13,-.014,'pipes')
        for z in range(int(low)+1,int(high),3):
            self.b(k.sash,x,z,.186,.062,out+.084,-.015,'pipes')


def mix(a,b,t):
    return tuple(x+(y-x)*t for x,y in zip(a,b))


def roof(k, name, bays):
    """Fold seams along the sampled loft, preserving both unequal end profiles."""
    v = k.vertices(name)
    n = len(v)//2
    start,end = v[:n],v[n:]
    length = dist(start[0],end[0])
    for i in range(bays+1):
        t = (.07+(length-.14)*i/bays)/length
        verts,faces = [],[]
        for j,(a,b) in enumerate(zip(start,end)):
            for shift,rise in ((-.052,-.014),(-.021,.069),(.021,.069),(.052,-.014)):
                x,y,z = mix(a,b,t+shift/length)
                verts.append((x,y,z+rise))
            if j:
                for s in range(4*j-4,4*j-1):
                    faces.extend(((s,s+4,s+5),(s,s+5,s+1)))
        if name == 'roof-vault-barrel':
            faces = [f[::-1] for f in faces]
        k.d.solid(k.seam,verts,faces,'roof-folds')
    for j,(a,b) in enumerate(zip(start,end)):
        k.d.rod(k.seam,mix(a,b,.002),mix(a,b,.998),.105 if j in (0,n-1) else .032,8,'roof-rails')
    for section in (start,end):
        for a,b in zip(section,section[1:]):
            k.d.rod(k.seam,a,b,.10,8,'verge')
        k.d.rod(k.seam,section[0],section[-1],.09,8,'verge')


def plant(w, x, out, base, support):
    k = w.k
    foot = w.b(k.dark,x,base,4.22,.23,out+1.06,out-1.06,'plant')
    k.d.contact(foot,support,[w.p(x,base,out)])
    w.b(k.zinc,x,base+.23,3.96,1.03,out+.93,out-.93,'plant')
    for sign in (-1,1):
        side = out+sign*.93
        for j in range(6):
            w.b(k.sash,x,base+.36+.14*j,3.65,.069,side+.034,side-.034,'plant')
        u = x+sign*.97
        k.d.rod(k.frame,w.p(u,base+1.24,out),w.p(u,base+1.35,out),.716,16,'fans')
        for i in range(5):
            k.d.block(k.sash,w.p(u,base+1.345+i*.007,out),(1.40,.045,.035),w.angle+i*pi/5,'fans')
        k.d.rod(k.zinc,w.p(u,base+1.34,out),w.p(u,base+1.42,out),.129,12,'fans')
    w.line(k.sash,(x,base+.71,out-.88),(x,base+.71,out-1.34),.104,'pipes')
    w.line(k.sash,(x,base+.71,out-1.34),(x,base,out-1.34),.104,'pipes')


def gym():
    k = Kit('gym','_gym、_vault、_entry、_plant；按 south-elevations 立面站距和非对称蓝拱剖面保留南北与西面原窗、分带标高和基脚，改中空外墙；依校史北面门廊、旧版东侧退台补足门窗、檐线、设备与金属分缝。机位外的窗数、构造和退台内缘属推定。')
    d = k.d
    p = k.ring('base')
    main = p[:5] + p[7:]
    link,west,south,short_s,east,short_n,north = k.walls(main)
    bay_s,bay_e,bay_n,_ = k.walls(p[4:8])
    # Keep a single open interior, aligned to the separate pool and basketball kit.
    c,s = cos(-.085),sin(-.085)
    inside = [(p[2][0]+x*c-y*s,p[2][1]+x*s+y*c) for x,y in ((.64,.69),(.64,63.05),(44.88,63.05),(44.88,.69))]
    layers = ('base','ledge','hall','stripe','upper','eave-shade','cornice','cap')
    d.omit(*layers,'envelope','south-bands-trim','south-bands-blush','north-bands-trim','north-bands-blush')
    for name in layers:
        part = k.parts[name]
        d.poly('shell-'+name,part.material_id,main,[] if name=='cap' else [inside],z=part.position[2],height=part.geometry['height'])
    d.poly('perimeter',None,p,[inside],height=17,role='collision')
    d.poly('east-wing',k.stone,p[4:8],height=10.67)
    deck = d.poly('east-deck',k.plinth,p[4:8],z=10.67,height=.13)
    blush = 'south-gym-blush'
    membrane = d.mat('roof-sheet','7d8b93','灰蓝色屋面压型板',roughness=.57,metallic=.32)
    roof(k,'blue-arched-shell',39)
    for w,width in ((west,7.95),(link,7.95),(east,2.16)):
        w.b(membrane,w.length/2,17,w.length,.046,-.04,-width,'roof')
        for i in range(1,round(w.length/1.56)):
            w.b(k.seam,w.length*i/round(w.length/1.56),17.045,.037,.028,-.05,-width,'roof')
    for w in (south,north,west,link,east,short_n,short_s):
        low = 11.9 if w is link else 10.8 if w is east else 0
        w.grid(low,16.75)
        if w is not west:
            w.course(blush,15.19,.15,.157)
            w.course(k.trim,16.78,.22,.32)
        # In-line runs on the slightly kinked flanks get square butt joints.
        left = 0 if w in (east,short_n,west) else 1
        right = 0 if w in (east,short_s,link) else 1
        for z,h,depth,mat in ((16.68,.10,.36,k.dark),(16.46,.22,.225,k.sill),(17,.095,.39,k.dark)):
            w.course(mat,z,h,depth,-depth*left,w.length+depth*right)
        if not low and w not in (north,south):
            if w is not west:
                w.course(k.trim,4.67,.12,.185,.20 if w is short_n else 0,w.length-(.20 if w is short_s else 0))
                w.course(blush,5.76,.08,.077,.20 if w is short_n else 0,w.length-(.20 if w is short_s else 0))
            w.course(k.plinth,.01,.63,.146,.16 if w is short_n else 0,w.length-(.16 if w is short_s else 0))
        if w in (north,south,west,link):
            prefix = {north:'north',south:'south',west:'west',link:'west-link'}[w]
            for x in w.centres(prefix+'-lights-frame'):
                w.opening(x,13.44,.95,1.1,True,central=False)
            if w is link:
                for x in (17.62,19.97,22.32,24.67,27.02,29.37):
                    w.opening(x,13.44,.95,1.1)
                continue
            for x in w.centres(prefix+'-tall-frame'):
                w.opening(x,5.95,1.56,5.99,True,tall=True)
            if w is not north:
                for x in w.centres(prefix+'-base-frame',38):
                    w.arch(x,.82,2.95,1.1,True)
    for w in (short_s,short_n):
        for z,h in ((1.28,2.31),(6.17,4.95),(13.44,1.1)):
            w.opening(w.length/2,z,1.3,h)
    for i in range(23):
        east.opening(east.length*(i+.5)/23,13.44,.95,1.1)
    for w in (bay_s,bay_e,bay_n):
        w.grid(.69,9.78)
        w.cornice(10.8)
        w.course(blush,4.69,.46,.116)
        w.course(k.trim,5.15,.14,.235)
        count = 22 if w is bay_e else 1
        start = 0
        for i in range(count):
            x = w.length*(i+.5)/count
            w.opening(x,6.13,1.23 if count>1 else 1.88,2.56)
            if i in (2,19):
                w.course(k.plinth,.016,.68,.148,start,x-1.06)
                start = x+1.06
                w.doors(x,1.98,1)
                w.canopy(x,2.86,1.31)
            else:
                w.opening(x,1.46,1.21 if count>1 else 1.88,2.11)
        w.course(k.plinth,.016,.68,.148,start)
    for x in (.38,14.0,41.9,bay_e.length-.38):
        bay_e.drain(x,10.78)
    for x in (7,21,35,49):
        plant(bay_e,x,-2.11,10.8,deck)
    for w in (west,south,north):
        for x in (.45,w.length-.45):
            w.drain(x,16.86)
    west.opening(17.45,13.44,.95,1.1)
    west.opening(2.65,5.95,1.25,5.99,tall=True)
    west.doors(16.91,3.52,2)
    west.canopy(16.91,4.66,2.07)
    for x in (28.83,31.32,33.83,36.29,38.74,41.27,43.69):
        south.opening(x,5.95,1.56,5.99,tall=True)
        south.opening(x,13.44,.95,1.1)
    for x in (29.37,34.04,38.64,43.08):
        south.arch(x,.82,2.95,1.1)
    # Street portal stations from history-8, not a reflection of the field end.
    for x in (5.17,10.77,15.97,31.86,37.32,42.63):
        north.arch(x,.82,2.95,1.1)
    for x in (27.18,28.61):
        north.opening(x,13.44,.84,1.1)
        north.opening(x,5.95,.94,5.99,tall=True)
    for w,x in ((south,21.77),(north,22.63)):
        front = w is south
        for a,b in ((0,x-4.11),(x+4.11,w.length)):
            for mat,z,h,dep in ((k.plinth,.012,.65,.146),(k.trim,4.67,.12,.185),(blush,5.76,.08,.077)):
                w.course(mat,z,h,dep,a,b)
        if not front:
            w.b(k.trim,x,.03,8.22,11.8,.135)
            w.b(blush,x,11.81,8.44,.29,.24)
            for u in (19.46,21.05,22.63,23.93,25.49):
                w.opening(u,12.53,.7,1.46)
        else:
            for u in w.centres('south-end-lights-frame'):
                w.opening(u,12.53,.7,1.46,True)
        w.arch(x,.13,5.7,2.35,front,.06,True)
        w.doors(x,4.43,2,.06,.164,True)
        for i in range(-2,3):
            if not front or i:
                w.b(k.sash,x+i*.748,3.31,.058,2.368,.243,.182,'doors')
        w.b(k.frame,x,4.48,4.59,.082,.245,.179,'doors')
        w.b(k.trim,x,8.62,7.75,.227,.42,.095,'porch')
        w.b(k.sill,x,8.85,7.61,.12,.31,.096,'porch')
        for i in range(13):
            w.b(k.sill,x+(i-6)*.49,9.5,.245,1.55,.175,.116,'porch')
        for sign in (-1,1):
            u = x+sign*3.62
            w.b(k.plinth,u,.018,.87,.82,.398,.105,'porch')
            w.b(k.sill,u,.83,.61,10.7,.276,.098,'porch')
            w.b(k.trim,u,11.52,.81,.29,.425,.109,'porch')
            w.b(k.frame,u,2.4,.35,1.1,.368,.251,'porch')
            w.b(k.light,u,2.54,.248,.82,.459,.35,'porch')
    d.save()


def arcade(w, a, b, spring, top, outer, inner):
    """Pierced spandrels; the inner plane is the soffit return, not opaque infill."""
    k = w.k
    x = (a+b)/2
    radius = (b-a)/2
    def pt(n):
        return x+radius*cos(n*pi/16), spring+radius*sin(n*pi/16)
    for j in range(16):
        left,right = pt(j+1),pt(j)
        w.prism(k.stone,[left,right,(right[0],top),(left[0],top)],outer,inner,'spandrel')
    w.ring(x,spring,radius,.16,outer+.106,outer)
    for u,side in ((a,-1),(b,1)):
        # A pair of half-piers meet at each intermediate support. On the
        # tower, where the shaft already provides a reveal, dress only its face.
        u += side*.16
        back = max(0,inner)
        w.b(k.stone,u,0,.32,top,outer,back,'piers')
        w.b(k.plinth,u-side*.031,.012,.358,.66,outer+.12,back-.055,'piers')
        w.b(k.trim,u-side*.047,spring-.17,.392,.20,outer+.15,back-.085,'piers')


def court_canopy(w):
    """Blue fan over the refectory entrance, with curved ribs and a split soffit."""
    k=w.k
    ids,loc,unc=k.d.observation
    k.d.basis(ids+['nk-flight-908'],loc+' 西面蓝色扇形雨篷可见于航拍 90.8 秒，拱高、拉索、分格和材质推定。',unc)
    blue=k.d.mat('blue-glass','237088','扇形雨篷青蓝夹胶玻璃',.29,.19,.79)
    # Axes are registered to the second half of the twelve-window elevation.
    # Keep the whole crown below the sills on the next floor.
    x=23.27
    def point(i,j):
        a=pi*i/24
        t=j/8
        return (x+(4.81+6.25*t)*cos(a),3.47+.88*sin(t*pi)-.14*t,
                1.12+(.79+6.61*t)*sin(a))
    for i in range(25):
        for j in range(8):
            a,b=point(i,j),point(i,j+1)
            w.line(k.zinc,a,b,.045,'fan-ribs')
            if i<24:
                c,h=point(i+1,j),point(i+1,j+1)
                k.d.solid(blue,[w.p(*p) for p in (a,c,h,b)],[(0,1,2),(0,2,3)],'fan')
        if i<24:
            for j in (0,4,8):
                w.line(k.seam,point(i,j),point(i+1,j),.098 if j==8 else .056,'fan-edge')
    for i in (5,9,15,19):
        u,z,v=point(i,7)
        w.line(k.sash,(u,5.57,1.21),(u,z,v),.041,'fan-stays')
        w.b(k.seam,u,5.48,.223,.17,1.46,1.14,'fan-shoes')
    for sign in (-1,1):
        w.b(k.sill,x+sign*7.93,3.30,6.42,.24,1.32,.84,'fan-shoes')


def dining():
    k = Kit('dining','_arcade、_refectory、_plant；按 south-elevations 的 12 列立面、二纬路旧照三拱及小筒顶剖面，延展踏步檐线、玻璃窗扇、底廊石券与退台管线。廊深、屋面设备、连接盲面属推定。')
    d = k.d
    p = k.ring('base')
    north,_,_,south,east,court,join = k.walls(p)
    west = Wall(k,p[1],p[3])
    low = k.walls(k.ring('link'))[0]
    roof(k,'roof-vault-barrel',16)
    for w,bottom in ((north,0),(west,5.22),(south,0),(east,11.9),(court,11.9),(join,17.1)):
        w.grid(bottom,18.95,2.57,(5.24,6.12,9.52,10.58,14.78,16.76))
        # At the concave corner the court wall returns against the east fascia.
        if w is not west:
            if bottom<17:
                w.course(k.joint,17.31,.13,.11,.11 if w is court else 0)
                w.course(k.trim,17.44,.18,.19,.19 if w is court else 0)
            w.course(k.trim,18.97,.30,.41,.41 if w is court else 0)
        for mat,z,h,dep in ((k.sill,18.69,.28,.255),(k.dark,19.27,.11,.44)):
            w.course(mat,z,h,dep,dep if w is court else -dep,w.length if w is east else w.length+dep)
        if bottom<13:
            w.course(k.trim,13.99,.14,.111,.111 if w is court else 0)
    # The western row retains the glass and rail posts located on the field image.
    for x in west.centres('west-small-frame'):
        for z,width,h,bar in ((15.29,.92,1.07,True),(11.21,1.04,2.25,False),(6.43,1.04,2.55,False)):
            west.opening(x,z,width,h,True,central=bar,offset=.006)
        west.b(k.sill,x,9.55,.21,.31,.43,.012,'balcony')
    for z,width,h in ((15.29,.92,1.07),(11.21,1.04,2.25),(6.43,1.04,2.55)):
        west.opening(2.10,z,width,h)
    posts = sorted(west.centres('west-balustrade-frame'))
    for a,b in zip(posts,posts[1:]):
        n = max(2,round((b-a)/.255))
        for i in range(1,n):
            west.b(k.sash,a+(b-a)*i/n,10.15,.026,.94,.376,.349,'balcony')
    for x in (4.36,34.41):
        west.b(k.frame,x,11.045,.06,.06,.36,-.026,'balcony')
    west.b(k.sill,19.385,9.82,30.43,.12,.365,-.01,'balcony')
    for x in west.centres('west-arches-frame',38):
        west.arch(x,.68,2.695,.985,True)
        west.b(k.frame,x,.74,.054,1.95,.17,.119)
    # Ten open bays follow the unequal measured gaps. The recessed doors are
    # behind the arcade; no diagonal or opaque face closes the arch openings.
    axes = (1.57,4.05,6.46,9.32,13.99,17.80,21.15,25.36,29.40,33.20)
    limits = [0]+[(a+b)/2 for a,b in zip(axes,axes[1:])]+[west.length]
    for i,x in enumerate(axes):
        a,b = limits[i]+.32,limits[i+1]-.32
        arcade(west,a,b,3.09,5.21,1.18,.53)
        if i in (1,8,9):
            west.doors(x,1.57 if i==1 else 2.50,1)
        elif i in (0,2):
            west.arch(x,.68,2.695,.76)
        west.b(k.light,(a+b)/2,5.10,.48,.11,.455,.209,'porch')
    west.course(k.stone,5.21,.25,1.18)
    west.course(k.sill,5.46,.13,1.26)
    west.course(k.trim,5.59,.11,1.32)
    court_canopy(west)
    for x in (.48,west.length-.48):
        west.drain(x,19.23,5.7)
    # Upper north portal, set out independently of the long west elevation.
    north.course(k.trim,5.71,.19,.28)
    north.course(k.plinth,.013,.57,.113,0,9.0)
    north.course(k.plinth,.013,.57,.113,12.22)
    for x in (1.82,4.92,17.28,20.71):
        north.opening(x,1.1,1.49,2.65)
        north.opening(x,6.43,1.18,2.55)
        north.opening(x,11.21,1.18,2.25)
        north.opening(x,15.13,1.06,1.48)
    north.b(k.trim,10.65,.03,8.57,18.81,.165,-.038)
    for x in (8.19,10.65,13.07):
        north.arch(x,14.54,16.54,.754,offset=.161)
    for x in (8.00,10.46,13.26):
        north.opening(x,6.23,1.56,6.99,tall=True,offset=.161)
        north.b(k.sill,x,9.19,1.82,1.03,.405,.255)
        north.panel(k.joint,x,9.36,1.37,.69,.411)
        north.b(k.trim,x,9.45,1.20,.51,.439,.401)
    for x in (6.69,14.49):
        north.b(k.sill,x,.032,.51,18.67,.38,.155)
        north.b(k.plinth,x,.014,.68,.94,.443)
    north.doors(10.61,3.95,2,.163)
    north.canopy(10.61,6.84,1.92,.16)
    for x in (8.11,13.17):
        north.opening(x,1.2,.78,1.83,offset=.165)
    north.b(k.trim,10.65,13.31,8.87,.19,.511)
    north.b(k.sill,10.65,18.45,9.14,.33,.571)
    north.b(k.trim,10.65,18.78,9.33,.24,.688,.079)
    for x in (.51,north.length-.51):
        north.drain(x,19.21)
    for w,count in ((east,7),(court,5)):
        for j in range(count):
            x = w.length*(j+.5)/count
            w.opening(x,12.29,1.23,1.13)
            w.opening(x,15.23,1.03,1.25)
        w.drain(.31,19.22,12.02)
    # The tower closes the full short south end. The accessible service entry
    # belongs to the lower perpendicular connector, not the common party wall.
    low.grid(.65,11.21)
    low.course(k.plinth,.012,.61,.135,0,6.11)
    low.course(k.plinth,.012,.61,.135,8.14)
    low.course(k.sill,4.81,.32,.19)
    low.course(k.trim,5.13,.16,.267)
    low.doors(7.125,1.92,1)
    low.canopy(7.125,3.24,1.75)
    for x in (3.25,5.61,7.97,10.33,12.69):
        low.opening(x,6.43,1,2.55,x<6)
    for x in (1.78,4.39,9.86,12.42):
        low.opening(x,1.24,1.36,2.21)
    low.drain(.56,11.82)
    low.drain(low.length-.64,11.82)
    low.course(k.dark,11.9,.24,.17)
    low.course(k.zinc,12.14,.062,.195)
    for y in (5.16,11.76,18.36,24.96):
        plant(low,10.71,-y,11.90,'link-roof')
    for x in (3.32,6.37):
        low.line(k.zinc,(x,12.14,-1.84),(x,12.14,-26.45),.142,'pipes')
        for j in range(11):
            y = 2.15+2.33*j
            if all(abs(y-u)>.72 for u in (3.67,15.74,23.84)):
                low.b(k.dark,x,11.90,.66,.16,-y+.1,-y-.1,'pipes')
        for y in (3.67,15.74,23.84):
            low.b(k.sash,x,11.90,1.21,1.62,-y+.605,-y-.605,'extract')
            low.b(k.frame,x,13.52,1.15,.44,-y+.575,-y-.575,'extract')
            for j in range(4):
                low.b(k.zinc,x,13.57+.10*j,1.23,.032,-y+.615,-y-.615,'extract')
            low.b(k.zinc,x,13.96,1.56,.13,-y+.78,-y-.78,'extract')
    for x in (5.11,12.05,18.96):
        plant(north,x,-13.74,19.30,'cap')
    for y in (20.13,26.34,32.55):
        plant(west,y,-4.98,19.30,'cap')
    d.save()


def bell(k, centre):
    bronze = k.d.mat('bronze','695139','深褐色铸铜钟身',roughness=.48,metallic=.68)
    oak = k.d.mat('oak','54402f','深色吊钟承梁')
    x,y = centre
    k.d.block(oak,(x,y,30.08),(1.02,5.14,.32),-.088,'belfry')
    k.d.rod(k.frame,(x,y,29.18),(x,y,30.13),.141,16,'belfry')
    # 2024 photograph: bell mouth projects to approximately 46% of aperture.
    profile = ((.11,29.53),(.38,29.47),(.56,29.30),(.64,29.13),(.65,29.04),
               (.71,28.23),(.81,27.92),(.96,27.76),(.98,27.63),(.852,27.61),
               (.712,27.88),(.59,28.25),(.51,29.02),(.10,29.26))
    for i,(a,b) in enumerate(zip(profile,profile[1:])):
        verts = [(x+r*cos(j*pi/16),y+r*sin(j*pi/16),z) for r,z in (a,b) for j in range(32)]
        faces = [(j,32+j,32+(j+1)%32,(j+1)%32) for j in range(32)]
        k.d.solid(k.brass if i in (3,7,8) else bronze,verts,faces,'belfry')
    k.d.rod(k.frame,(x,y,27.30),(x,y,29.40),.069,10,'belfry')
    k.d.rod(bronze,(x,y,27.25),(x,y,27.51),.145,12,'belfry')


def gate(k, p, south, west):
    """Open re-entrant passage between the field and tower forecourt."""
    d = k.d
    d.omit('shaft','envelope')
    def point(x,y):
        return tuple(p[0][i]+(p[1][i]-p[0][i])*x/south.length+(p[3][i]-p[0][i])*y/west.length for i in range(2))
    corner = [point(0,0),point(2.55,0),point(2.55,2.34),point(0,2.34)]
    return_wall = [point(6.35,0),p[1],p[2],p[3],point(0,6.45),point(6.35,6.45)]
    for name,shape in (('pier',corner),('jamb',return_wall)):
        d.poly(name,k.stone,shape,height=5.2)
        d.poly(name+'-collision',None,shape,height=5.2,role='collision')
    d.poly('upper-tower',k.stone,p,z=5.2,height=20.48)
    d.poly('vault-ceiling',None,p,z=5.2,height=20.48,role='collision')
    for w,a,b in ((south,2.55,6.35),(west,west.length-6.45,west.length-2.34)):
        arcade(w,a,b,3.02,5.2,.171,-1.11)
        for l,r in ((0,a-.32),(b+.32,w.length)):
            w.course(k.plinth,.012,.78,.235,l,r)
            w.course(k.sill,.792,.11,.284,l,r)
            for j in range(1,7):
                w.panel(k.joint,(l+r)/2,j*.74,r-l,.027,.0016)
        w.course(k.dark,5.19,.15,.245)
        w.course(k.sill,5.34,.34,.184)
        w.course(k.trim,5.68,.12,.307)
    back = Wall(k,point(0,6.45),point(6.35,6.45))
    side = Wall(k,point(6.35,6.45),point(6.35,0))
    back.doors(3.94,3.62,2)
    side.doors(2.04,3.4,2)
    back.opening(1.12,.76,1.28,2.12)
    side.opening(5.1,.76,1.59,2.12)
    for w in (back,side):
        w.b(k.sill,w.length/2,3.57,w.length-.08,.145,.174,-.027)
    for x in (1.75,4.75):
        back.b(k.frame,x,5.075,.60,.125,2.45,1.85,'porch')
        back.b(k.light,x,5.026,.49,.05,2.395,1.905,'porch')


def tower():
    k = Kit('tower','_belfry、_bell；依 south-elevations 原墩、透拱、两面窄窗与攒尖轮廓续作北东面、分层檐线、青瓦垄、尖杆。依据 2024 春运 05 洞宽比推演单悬钟，未确认现状；首层折角门廊和吊梁位置为推定，不作实测结论。')
    d = k.d
    p = k.ring('shaft')
    south,east,north,west = k.walls(p)
    gate(k,p,south,west)
    ids,loc,unc=d.observation
    d.basis(ids+['nk-flight-908'],loc+' 航拍 90.8 秒，西面转角门廊外有浅色悬挑盖板，出挑与拉杆位置推定。',unc)
    mid=west.length/2
    west.b(k.sill,mid,5.24,west.length-.15,.19,4.69,.13,'awning')
    west.b(k.trim,mid,5.43,west.length-.09,.14,4.74,.12,'awning')
    west.b(k.dark,mid,5.57,west.length-.33,.052,4.61,.18,'awning')
    for i in (-1,1):
        u=mid+i*3.4
        west.line(k.brass,(u,5.62,4.35),(u,7.28,.04),.048,'awning-stays')
        west.b(k.trim,u,7.14,.31,.29,.246,-.013,'awning-stays')
        west.b(k.zinc,u,5.088,.28,.152,4.45,.19,'awning-soffit')
        west.b(k.light,mid+i*1.72,5.173,.781,.067,2.73,2.032,'awning-soffit')
    # Asymmetric surveyed pier sizes place the crossing off the shaft centre.
    bell(k,south.p(4.35,0,-4.69)[:2])
    for w,x,r,bottom in ((south,4.35,2.145,5.9),(east,4.69,2.21,11.9),
                         (north,4.56,2.145,19.30),(west,4.16,2.21,5.9)):
        visible = w in (south,west)
        spring = 30.39-r
        if not visible:
            w.ring(x,spring,r,.31,.19,base=0,n=24)
            for sign in (-1,1):
                u = x+sign*(r+.15)
                w.b(k.trim,u,25.68,.30,spring-25.68,.18,0)
                w.b(k.trim,u,spring-.16,.51,.19,.28,-.036)
            w.b(k.trim,x,25.23,2*r+1.64,.45,.5)
            w.b(k.joint,x,25.03,2*r+1.24,.2,.31)
            for z,h in ((26.09,.042),(26.35,.066)):
                w.b(k.frame,x,z,2*r-.089,h,-.08,-.14,'balcony')
            for sign in (-1,1):
                w.b(k.frame,x+sign*(r-.035),25.68,.07,.74,-.07,-.15,'balcony')
            w.course(k.joint,25.0,.13,.19)
            w.course(k.trim,32.73,.17,.21)
            for z in (31.06,31.65,32.24):
                w.course(k.joint,z,.039,.035)
        for j in range(1,16):
            w.b(k.sash,x+r*(j/8-1),25.68,.033,.725,-.091,-.126,'balcony')
        for side in (-1,1):
            u = x+side*(r+.43)
            w.b(k.trim,u,25.6,.31,.14,.29,-.04)
        # Coursed corner pilasters are limited to the masonry widths; the
        # measured central glass, shelf and four open sightlines remain clear.
        for a,b in ((.029,x-r-.38),(x+r+.38,w.length-.029)):
            mid = (a+b)/2
            w.b(k.stone,mid,bottom,b-a,30.88-bottom,.107,-.019,'piers')
            for j in range(1,43):
                z = 30.47-.696*j
                if z > bottom:
                    w.panel(k.joint,mid,z,b-a,.032,.1086)
            w.b(k.joint,mid,bottom+.01,.017,30.86-bottom,.111,.103,'coursing')
        for level,(z,h) in enumerate(((6.43,2.55),(11.0,2.78),(15.18,3.01),(19.81,2.71)),1):
            if z < bottom:
                continue
            if visible:
                face = 'south' if w is south else 'west'
                stations = w.centres(f'{face}-trio{level}-frame',38 if level==4 else 8)
            else:
                stations = (x-1.54,x,x+1.54)
            for u in stations:
                if level==4:
                    if visible:
                        w.ring(u,22.125,.395,.104,.146,n=12)
                        for sign in (-1,1):
                            w.b(k.sill,u+sign*.447,z,.104,2.315,.134)
                    else:
                        w.arch(u,z,22.125,.395)
                elif visible:
                    w.b(k.sill,u,z-.106,1.05,.114,.163,.006)
                    w.b(k.trim,u,z+h-.008,1.06,.104,.143,.004)
                else:
                    w.opening(u,z,.79,h)
                if visible:
                    w.b(k.frame,u,z+.07,.041,h-.45 if level==4 else h-.14,.104,.053,'windows')
                    w.b(k.sash,u,z+h*.69,.698,.044,.095,.055,'windows')
                    if level==4:
                        w.b(k.sill,u,z-.112,1.04,.121,.16,.004)
                elif level<4:
                    w.b(k.joint,u,z+h+.11,.69,.62,.065)
        for z in (9.21,14.02,18.58,22.93,24.84):
            if z > bottom:
                w.b(k.sill,x,z,2*r+.65,.085,.142,-.034)
        w.course(k.sill,30.82,.16,.154)
        for j in range(9):
            w.b(k.trim,(j+.5)*w.length/9,32.38,.31,.35,.243,-.015,'dentils')
        w.course(k.dark,32.90,.1,.31,-.31,w.length+.31)
    for name,base,top in (('shoulder',33,34.47),('lantern',34.6,36.2)):
        for w in k.walls(k.ring(name)):
            w.grid(base,top,1.65)
            w.course(k.sill,base,.13,.121)
            w.course(k.trim,top-.22,.14,.166,-.166,w.length+.166)
            w.course(k.dark,top-.08,.083,.24,-.24,w.length+.24)
            if name=='lantern':
                for j in range(3):
                    u = w.length/2+(j-1)*1.62
                    w.b(k.frame,u,34.96,1.10,.75,.056)
                    for i in range(6):
                        w.b(k.sash,u,35.01+i*.113,1.01,.046,.125,.049,'louvres')
    corners = k.vertices('pyramid')
    apex = corners[-1]
    # Continue the measured roof slopes beyond the wall into a folded eave.
    edge = [mix(apex,pt,1.127) for pt in corners[:4]]
    slate = d.mat('tile','425e77','青灰釉面瓦脊',roughness=.41,metallic=.24)
    for i,a in enumerate(edge):
        b = edge[(i+1)%4]
        ia,ib = corners[i],corners[(i+1)%4]
        d.face('south-tower-pyramid',[a,b,ib,ia],'apron')
        d.face(k.dark,[(pt[0],pt[1],pt[2]-.116) for pt in (ia,ib,b,a)],'apron')
        d.rod(k.seam,a,b,.132,10,'hips')
        d.rod(slate,a,apex,.109,10,'hips')
        for j in range(1,13):
            d.rod(k.seam,mix(a,apex,j/13),mix(b,apex,j/13),.029,6,'tiles')
        for j in range(1,23):
            foot = mix(a,b,j/23)
            ridge_clearance = .56/min(j,23-j)
            d.rod(slate,foot,mix(foot,apex,1-ridge_clearance),.039,6,'tiles')
    x,y,h = apex
    for mat,z1,z2,r in ((k.seam,-.23,.09,.33),(k.brass,.09,.24,.159),(k.sash,.24,1.84,.037)):
        d.rod(mat,(x,y,h+z1),(x,y,h+z2),r,12,'finial')
    d.save()


if __name__ == '__main__':
    gym()
    dining()
    tower()
