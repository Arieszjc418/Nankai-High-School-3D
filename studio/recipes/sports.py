"""Sports infill, in the axes of NorthGround and SportsSite (not the retired scene)."""
from math import acos, atan2, ceil, cos, pi, sin, tau

import shapely as sh
from shapely import affinity

from campus_studio.detail import Detail


P = 1 / 3.9  # metres per pixel on the registered south rectification
SIDES = (-1, 1)


class Frame:
    """Local metres: +x down the long line, +y to its right; z above grade."""

    def __init__(self, d, origin, angle):
        self.d, self.origin, self.angle = d, origin, angle
        self.c, self.s = cos(angle), sin(angle)

    def point(self, x, y, z=0):
        return self.origin[0] + x*self.c + y*self.s, self.origin[1] + x*self.s - y*self.c, z

    def offset(self, x, y, angle=0):
        return Frame(self.d, self.point(x, y), self.angle + angle)

    def block(self, mat, x, y, z, w, depth, h, group='trim'):
        return self.d.block(mat, self.point(x, y, z), (w, depth, h), self.angle, group=group)

    def stop(self, key, x, y, w, depth, h):
        self.d.box(key, None, (w, depth, h), self.point(x, y), self.angle, role='collision')

    def tube(self, mat, a, b, r, sides=8, group='steel'):
        return self.d.rod(mat, self.point(*a), self.point(*b), r, sides, group=group)

    def mark(self, mat, x, y, w, depth, z=.009, group='lines'):
        self.d.face(mat, [self.point(x+i*w/2, y+j*depth/2, z)
                          for i, j in ((-1, -1), (-1, 1), (1, 1), (1, -1))], group=group)

    def arc(self, mat, x, y, radius, width, start=0, end=tau, z=.013, segments=48):
        verts, faces = [], []
        for k in range(segments + 1):
            a = start + (end-start)*k/segments
            verts.extend(self.point(x+r*cos(a), y+r*sin(a), z) for r in (radius-width/2, radius+width/2))
            if k:
                n = 2*k
                face = (n-2, n, n+1, n-1)
                faces.append(face if end > start else face[::-1])
        self.d.solid(mat, verts, faces, group='arcs')


def stadium(d):
    # Midpoint and direction of the opposite lane-four tangent points in track-route.
    return Frame(d, (-138.992395, -240.296801), -.1163411226174)


def courts(d):
    return stadium(d).offset(-137*P, -526.5*P, .04)


def north(d):
    # Midpoint and bearing of the straight ends of the two current paint meshes.
    return Frame(d, (-105.54275, 49.788), atan2(-7.614, 27.568))


def basketball_lines(f, chalk, end, shoulder, half_key, half_width, north_court=False):
    rim, wing, radius = end-1.575, 6.6, 6.75
    if north_court:
        f.mark(chalk, end, 0, .065, half_width*2+.065)
        for side in SIDES:
            f.mark(chalk, end/2-.01625, side*half_width, end-.0325, .065)
    f.mark(chalk, shoulder, 0, .06, 2*half_key+.06)
    for side in SIDES:
        f.mark(chalk, (end+shoulder)/2, side*half_key, end-shoulder-.06, .06)
        for j in range(4):
            f.mark(chalk, end-1.52-.90*j, side*(half_key+.14), .06, .22)
        f.mark(chalk, end-8.32, side*(half_width+.14), .06, .22)
    f.arc(chalk, shoulder, 0, 1.8, .06, pi/2, 3*pi/2, segments=28)
    for j in range(9):
        a = -pi/2 + j*pi/9
        f.arc(chalk, shoulder, 0, 1.8, .06, a+.05, a+.26, segments=3)
    f.arc(chalk, rim, 0, 1.25, .06, pi/2, 3*pi/2, segments=20)
    angle = acos(wing/radius)
    f.arc(chalk, rim, 0, radius, .06, pi/2+angle, 3*pi/2-angle, segments=64)
    for y, x, length in ((wing, rim-radius*sin(angle), end), (1.25, rim, rim+.38)):
        for sign in SIDES:
            f.mark(chalk, (x+length)/2, sign*y, length-x, .06)


class Hoops:
    def __init__(self, d, portable):
        self.portable = portable
        self.green = d.mat('enamel', '29635a' if portable else '438578', '篮架绿釉钢', .4, .26)
        self.pad = d.mat('bumper', '225959' if portable else '266176', '篮架底座软包')
        self.silver = d.mat('pins', 'bdc9c6', '调节脚与连接销', .34, .63)
        self.black = d.mat('grip', '283836', '防滑脚垫')
        self.glass = d.mat('board', 'bbd9d8', '浅青透光背板', .23, alpha=.55)
        self.white = d.mat('target', 'fff7df', '篮板线框及棉网')
        self.orange = d.mat('rim', 'dc572a', '朱橙圈和支座', .43, .23)

    def build(self, f, key, end):
        d = f.d
        x = end + (2.27 if self.portable else .575)
        depth = 2.18 if self.portable else .81
        width = 1.23 if self.portable else .98
        top = .66 if self.portable else .275
        # Four individually lowered threaded feet under a continuous load plate.
        anchors = []
        for i in SIDES:
            for j in SIDES:
                a, b = x + i*(depth/2-.13), j*(width/2-.115)
                foot = f.tube(self.black, (a,b,0), (a,b,.048), .088, 12, group='feet-'+key)
                f.tube(self.silver, (a,b,.048), (a,b,.11), .044, 10, group='jacks')
                f.tube(self.silver, (a,b,.065), (a,b,.091), .062, 6, group='nuts')
                anchors.append(f.point(a,b))
        support = 'north-basketball-court/field' if self.portable else 'central-apron'
        d.contact(foot, support, anchors)
        f.stop('base-'+key, x, 0, depth, width, 2.52)
        f.block(self.green, x,0,.11, depth,width,.073, 'sole')
        f.block(self.pad, x,0,.183, depth-.04,width-.04,top-.183, 'plinth')
        if self.portable:
            for side in SIDES:
                f.block(self.green, x,side*(width/2-.018),.20, depth-.11,.036,.31, 'plinth')
                f.block(self.white, x,side*(width/2-.016),.55, depth-.18,.031,.035, 'piping')
                for j in (-1,0,1):
                    f.tube(self.silver, (x+.8*j,side*.61,.36), (x+.8*j,side*.627,.36), .033, 8)
            f.block(self.green, x,0,top, depth-.115,width-.09,.056, 'lid')
            top += .056
        seat = x - (.5 if self.portable else 0)
        f.block(self.green, seat,0,top, .335,.325,3.375-top, 'mast')
        f.block(self.pad, seat,0,top+.052, .46,.45,1.92-top, 'guard')
        for h in (1.61,1.72):
            f.block(self.white, seat-.229,0,h, .016,.413,.032, 'piping')
        f.block(self.silver, seat,0,2.51, .367,.351,.083, 'sleeve')
        rim = end-1.575
        board = rim+.398
        arm = board+.046
        reach = seat+.29-arm
        f.block(self.green, arm+reach/2,0,3.375, reach,.215,.173, 'boom')
        f.block(self.green, board+.075,0,3.243, .097,1.37,.103, 'cradle')
        f.block(self.green, board+.078,0,3.76, .103,1.34,.076, 'cradle')
        f.block(self.green, board+.086,0,3.346, .084,.175,.414, 'cradle')
        for side in SIDES:
            if self.portable:
                f.tube(self.green, (x+.86,side*.359,top), (seat,side*.13,2.54), .071, 10)
            f.tube(self.green, (seat,side*.12,2.15), (board+.086,side*.57,3.297), .063, 10)
            f.tube(self.green, (seat-.26,side*.069,3.47), (board+.075,side*.61,3.80), .039)
            f.block(self.green, board+.065,side*.62,2.998, .056,.067,.933, 'cradle')
            f.tube(self.silver, (seat,side*.145,2.34), (seat,side*.198,2.34), .053, 10)
        f.block(self.glass, board,0,2.90, .054,1.8,1.05, 'glazing')
        for side in SIDES:
            for y, z, h in ((.882,2.9,1.05),(.278,3.066,.445)):
                f.block(self.white, board-.035,side*y,z, .016,.041,h, 'target')
        for y, z in ((1.723,2.90),(1.723,3.909),(.515,3.066),(.515,3.47)):
            f.block(self.white, board-.035,0,z, .016,y,.041, 'target')
        f.block(self.green, board,0,2.842, .092,1.835,.058, 'cushion')
        f.block(self.orange, board-.058,0,2.955, .074,.162,.149, 'flange')
        f.block(self.orange, rim+.254,0,3.006, .127,.121,.056, 'flange')
        for sign in SIDES:
            f.tube(self.orange, (board-.068,sign*.047,2.974), (rim+.186,sign*.135,3.05), .014, 6)
        # Continuous rolled rim with twelve lacing points. Stagger the knots half
        # a mesh each row, taper the throat, then finish with a level cord.
        verts, faces = [], []
        for i in range(36):
            a = tau*i/36
            for j in range(8):
                b = tau*j/8
                r = .23 + .017*cos(b)
                verts.append(f.point(rim+r*cos(a), r*sin(a), 3.05+.017*sin(b)))
                u, v = 8*i, 8*((i+1)%36)
                l = (j+1)%8
                faces.append((u+j,u+l,v+l,v+j))
        d.solid(self.orange, verts, faces, group='hoop')
        def knot(k, row):
            a = (k+.5*(row%2))*tau/12
            r = (.23,.196,.154,.139,.144)[row]
            return rim+r*cos(a), r*sin(a), 3.039-.098*row
        for i in range(12):
            for row in range(4):
                for k in (i,i+(-1 if row%2==0 else 1)):
                    f.tube(self.white, knot(i,row), knot(k,row+1), .0058, 5, 'knots')
            f.tube(self.white, knot(i,4), knot(i+1,4), .0067, 5, 'selvage')


def north_court():
    d = Detail('north-basketball-court', 'NorthGround 西、东端色块直边及中心白斑定向；参考 Beiyuan-011/work/basketball.py pitch 的边线、罚球、三分区和站位线，随现状两侧色区分别定位。')
    f = north(d)
    chalk = 'north-basketball-court-center'
    f.mark(chalk, 0,0,.065,14.935)
    f.arc(chalk, 0,0,1.8,.06)
    for a, shoulder, half in ((0,9.1,2.45),(pi,8.5,2.4)):
        basketball_lines(f.offset(0,0,a), chalk, 14.3, shoulder, half, 7.5, True)
    d.save()
    d = Detail('north-basketball-support-1', '以 NorthGround 两端现状浅橙区中轴和 field 作为落足基面，参考 Beiyuan-011/work/basketball.py pitch 双端配重绿架、3.05米圈，推定各一套四脚底座、立柱护垫、悬臂拉撑、透光板与编网；非现场型号及数量认定。')
    hoops = Hoops(d, True)
    for name, a in (('west',pi),('east',0)):
        hoops.build(north(d).offset(0,0,a), name, 14.3)
    d.save()


def south_courts():
    d = Detail('south-courts', '沿 SportsSite courts 的六个现状色区及原有边线，套用 archive/retired-model-20261214T125448Z/sport.py 的 _basketball、_hoop、_net_courts、_net 细化三组双端支架、两组排球与东侧网球训练场。')
    field = courts(d)
    chalk = 'south-courts-ivory'
    hoops = Hoops(d, False)
    for n, row in enumerate((0,63,126.5), 1):
        f = field.offset(0,row*P)
        f.arc(chalk, 0,0,1.8,.062)
        for side,a in (('w',pi),('e',0)):
            g = f.offset(0,0,a)
            basketball_lines(g, chalk, 55.5*P, 34.2*P, 9.7*P, 29.8*P)
            hoops.build(g, f'{side}{n}', 55.5*P)
    weave = d.mat('twine','344b49','深青色网绳')
    red = d.mat('antenna','d65c45','排球标志杆')
    for i,(x,y,h,w) in enumerate(((79,18,35,17),(79,113,34,17),(142,93,47,22))):
        f = field.offset(x*P,y*P,-pi/2)
        tennis = i==2
        if tennis:
            f.mark(chalk, 0,0,12.78,.07)
            for side in SIDES:
                f.mark(chalk, side*6.39,0,.07,8.23,.013)
                f.mark(chalk, 0,side*4.115,2*h*P-.08,.07)
                f.mark(chalk, side*(h*P-.15),0,.22,.07)
        else:
            for j in (-1,0,1):
                f.mark(chalk, 3*j,0,.068,2*w*P-.08)
                if j:
                    for side in SIDES:
                        for k in range(3):
                            f.mark(chalk, 3*j,side*(w*P+.2+.23*k),.068,.133)
        top, bottom = (1.07,.052) if tennis else (2.43,1.43)
        length = w*P + (.74 if tennis else .55)
        f.stop(f'net-{i}', 0,0,.15,2*length,top)
        for sign in SIDES:
            y = sign*length
            foot = f.tube(hoops.green,(0,y,0),(0,y,.098),.155,12,'tenon')
            d.contact(foot,'east-apron' if tennis else 'central-apron',[f.point(0,y)])
            f.tube(hoops.pad,(0,y,.098),(0,y,top*.74),.104,10,'pad')
            f.tube(hoops.green,(0,y,top*.74),(0,y,top+.13),.055,10)
            f.tube(hoops.silver,(0,y,top+.13),(0,y,top+.18),.069,10)
            for k in range(10):
                z = bottom+(top-bottom)*k/9
                mid = z-(.155*k/9 if tennis else 0)
                f.tube(chalk if k==9 else weave,(0,0,mid),(0,y,z),.034 if k==9 else .008,6,'tape')
            if not tennis:
                for j in range(8):
                    f.block(chalk if j%2 else red,0,sign*w*P,top+j*.097,.033,.033,.097,'aerial')
        count = ceil(length/.128)
        for j in range(-count+1,count):
            z = top-(.155*(1-abs(j)/count) if tennis else 0)
            f.block(weave,0,length*j/count,bottom,.013,.013,z-bottom,'strings')
        if tennis:
            f.block(chalk,0,0,0,.051,.06,.917,'belt')
    d.save()


def inscription(g, ink, ivory):
    """Original stroke outlines. In the photograph, screen right is local -y."""
    def poly(*points):
        return sh.Polygon(points)

    def bar(x, y, end):
        return poly((x,y),(end-12,y-1),(end-7,y-6),(end+1,y+3),(x+1,y+4))

    def stem(x, y, end, width=10):
        return poly((x,y),(x+width+2,y+4),(x+width,y+9),(x+width,end-2),(x,end))

    def glyph(*parts):
        return sh.union_all(parts,grid_size=.25)

    def box(x,y,w,h):
        return sh.box(x,y,x+w,y+h)

    # A 100-unit em with narrow, flared horizontals and heavier verticals.
    day = (stem(16,6,97,12),stem(72,6,97,12),bar(19,10,83),
           bar(19,47,80),bar(19,86,80))
    radical = (poly((18,3),(33,10),(30,15),(9,31),(35,28),(31,19),(39,22),
                    (48,33),(44,39),(38,37),(36,32),(5,40),(1,31),(7,29)),
               stem(6,42,96,8),stem(32,42,96,9),bar(9,45,39),
               bar(10,60,38),bar(10,75,38))
    lean = poly((51,16),(61,19),(86,4),(96,12),(62,23),(61,61),(57,80),
                (47,91),(37,97),(47,81),(51,62))
    heart = (bar(3,18,47),bar(2,42,48),bar(4,56,46),
             poly((19,2),(31,6),(32,14),(27,18),(23,14)),
             poly((10,23),(20,27),(22,36),(17,40),(13,37)),
             poly((32,22),(43,26),(30,43),(26,43)),
             poly((20,44),(30,44),(30,88),(25,97),(14,89),(8,86),(20,86)),
             poly((9,63),(19,68),(10,82),(1,88)),poly((32,64),(44,70),(46,80),(41,83)))
    hook = poly((71,5),(86,11),(83,16),(83,89),(75,97),(67,90),(55,85),(71,85))
    lower = (stem(35,36,68,9),bar(20,48,79),bar(25,62,74),stem(56,39,68,9))
    chars = {
        '日':glyph(*day),
        '新':glyph(*heart,lean,bar(55,40,97),stem(72,41,97)),
        '月':glyph(hook,bar(22,9,81),bar(26,33,76),bar(26,57,76),
                  poly((20,5),(33,10),(32,56),(29,72),(22,83),(11,93),(2,97),(14,80),(19,62))),
        '异':glyph(bar(15,8,81),stem(68,6,36,11),bar(17,29,75),
                  poly((13,9),(24,11),(24,41),(28,43),(79,43),(85,41),(89,29),(94,45),
                       (87,51),(21,51),(13,46)),bar(3,68,97),stem(64,53,97),
                  poly((27,54),(40,57),(37,75),(31,85),(18,94),(2,98),(19,87),(25,79))),
        '允':glyph(poly((39,3),(54,10),(24,39),(72,36),(58,22),(74,28),(90,42),(88,51),
                        (81,52),(76,41),(16,48),(10,38),(18,35)),
                  poly((29,50),(43,53),(39,70),(31,83),(16,92),(1,96),(19,84),(26,73)),
                  poly((56,49),(69,52),(67,81),(71,84),(87,84),(92,66),(96,88),(91,93),
                       (64,93),(56,86))),
        '公':glyph(poly((28,6),(43,13),(29,35),(15,48),(2,54),(16,36)),
                  poly((56,6),(63,6),(71,20),(84,32),(99,40),(89,51),(73,40),(65,27)),
                  poly((43,40),(57,46),(27,82),(72,79),(60,61),(79,72),(90,89),
                       (86,97),(78,94),(74,84),(17,93),(11,82),(18,79))),
        '能':glyph(*radical,poly((55,4),(67,7),(66,24),(85,10),(94,18),(66,29),(66,36),
                     (70,38),(87,38),(92,24),(96,43),(90,47),(62,47),(55,41)),
                   poly((55,51),(67,54),(66,69),(86,55),(94,63),(66,74),(66,83),
                        (70,86),(87,86),(92,70),(96,90),(89,95),(61,95),(55,89))),
        '南':glyph(bar(4,14,96),stem(44,1,38),bar(11,30,88),stem(10,28,97),
                  stem(79,28,97),box(30,39,8,11),box(61,39,8,11),
                  bar(22,53,77),bar(22,69,77),stem(45,54,91)),
        '开':glyph(bar(10,12,91),bar(2,48,97),stem(63,14,96),
                  poly((26,13),(38,13),(37,60),(30,79),(19,92),(2,98),(19,78),(26,58))),
        '中':glyph(stem(44,3,98,11),stem(7,22,74),stem(82,22,74),bar(9,25,89),bar(10,62,88)),
        '学':glyph(box(16,7,11,17),box(40,3,11,20),poly((71,4),(85,9),(66,27),(60,26)),
                  box(8,26,84,6),box(6,27,10,16),box(81,27,10,16),bar(24,42,74),
                  poly((64,44),(73,45),(55,58),(55,90),(47,98),(27,86),(44,86),(44,56)),
                  bar(3,63,96)),
        '開':glyph(stem(4,3,98),stem(86,3,98,9),box(8,5,36,6),box(56,5,34,6),
                  box(34,7,10,28),box(56,7,10,28),box(10,18,31,5),box(61,18,31,5),
                  box(10,31,31,5),box(61,31,31,5),*lower,stem(35,61,89,9),stem(56,61,89,9)),
    }

    def relief(shape, face_x, depth, material, group):
        # Triangulate the united strokes, preserving counters and the silhouette.
        verts, faces, index = [], [], {}
        def pair(point):
            if point not in index:
                u,z = point
                index[point] = len(verts)
                verts.extend(g.point(x,4*P-u,z) for x in (face_x,face_x+depth))
            return index[point]
        for flat in sh.get_parts(sh.orient_polygons(shape)):
            for tri in sh.get_parts(sh.constrained_delaunay_triangles(flat)):
                a,b,c = (pair(p) for p in sh.orient_polygons(tri).exterior.coords[:-1])
                faces.extend(((c,b,a),(a+1,b+1,c+1)))
            for ring in (flat.exterior,*flat.interiors):
                r = [pair(p) for p in ring.coords]
                faces.extend((a,b,b+1,a+1) for a,b in zip(r,r[1:]))
        g.d.solid(material,verts,faces,group=group)

    def letter(ch,u,z,w,h,angle=0):
        return affinity.affine_transform(
            chars[ch],(w*cos(angle)/100,h*sin(angle)/100,w*sin(angle)/100,-h*cos(angle)/100,
                       u-.5*(w*cos(angle)+h*sin(angle)),z-.5*(w*sin(angle)-h*cos(angle))))

    wall = -190.5*P
    for sign,text in ((1,'日新月异'),(-1,'允公允能')):
        for i,ch in enumerate(text):
            relief(letter(ch,sign*14.48+(i-1.5)*.951,1.129,.816,.746),wall,.024,ink,'motto')

    z = 1.361
    for r,x,depth,mat in ((.785,0,.037,ink),(.744,.037,.008,ivory),(.719,.045,.009,ink),
                          (.489,.054,.008,ivory)):
        g.tube(mat,(wall+x,4*P,z),(wall+x+depth,4*P,z),r,64,'seal')
    def star(r):
        return sh.Polygon([(r*(1 if i%2==0 else .767)*cos(i*pi/8),
                            z+r*(1 if i%2==0 else .767)*sin(i*pi/8)) for i in range(16)])
    relief(star(.469)-star(.415),wall+.062,.009,ink,'octagram')
    for i,ch in enumerate('開南'):
        relief(letter(ch,(i-.5)*.193,z,.182,.346),wall+.062,.01,ink,'monogram')
    for i,ch in enumerate('南开中学'):
        a=(i-1.5)*.57
        relief(letter(ch,.601*sin(a),z+.601*cos(a),.194,.176,-a),wall+.054,.011,ivory,'school')
    for side in SIDES:
        for a in (1.35,1.59,1.83):
            g.tube(ivory,(wall+.054,4*P+side*.6*sin(a),z+.6*cos(a)),
                   (wall+.062,4*P+side*.6*sin(a),z+.6*cos(a)),.034,12,'beads')
    # Founding year in individual geometric strokes on the bottom arc.
    for i,bars in enumerate(('bc','abcdfg','abcdef','bcfg')):
        a=(i-1.5)*.284
        segments = dict(a=box(-3,5,6,1),b=box(2,0,1,6),c=box(2,-6,1,6),
                        d=box(-3,-6,6,1),e=box(-3,-6,1,6),f=box(-3,0,1,6),g=box(-3,-.5,6,1))
        date = glyph(*(segments[k] for k in bars))
        relief(affinity.affine_transform(date,(.012*cos(a),-.012*sin(a),.012*sin(a),.012*cos(a),
                                              .60*sin(a),z-.60*cos(a))),wall+.054,.011,ivory,'date')


def grandstand():
    d = Detail('south-stand', '按 SportsSite 现有六阶紫色踏面、九联拱的梁柱和三跨格窗定位；参考 archive/retired-model-20261214T125448Z/sport.py _stand、_locker_rooms、_seating、_rostrum、_canopy 推定台后分间、开窗、座椅、主席桌椅、梯级与檐灯；保留露天段现状色。校徽八角和右壁“日新月异”参考 south-fall20-01 中下及右下、紫底取 south-military-30 中下；左壁“允公允能”按旧版推定。笔画、年款、徽内排版均自绘示意。')
    g = stadium(d)
    ivory, sill, rail = 'south-stand-ivory', 'south-stand-trim', 'south-stand-rail'
    trim = d.mat('lattice','c4cccd','银灰铝合金',.43,.46)
    glass = d.mat('blue','476075','后房蓝灰窗')
    glint = d.mat('sky','678398','浅灰蓝反射')
    reveal = d.mat('reveal','343e4a','窗套和风孔')
    plinth = d.mat('base','8e908d','勒脚和踏步')
    oak = d.mat('timber','80523e','主席桌胡桃色木饰面')
    amber = d.mat('ochre','eac26e','防滑警示与装饰线')
    seat = d.mat('seats','7750a8','紫塑看台座椅',.54)
    seat2 = d.mat('violet','604188','深紫座椅和软背')
    lamp = d.mat('lamp','fff1c8','乳白灯罩')
    level, stage, rise = 1.7505921, 2.5908763, .3968009
    rear = -216*P
    # Infill behind the measured *open* riser surfaces, leaving real gaps for
    # the panes rather than hanging a new box outside the wall.
    for lo, hi, n, roof in ((-264,-222,2,level+4*rise),(-222,-35,10,level+6*rise),
                             (-35,43,4,stage),(43,282,13,level+6*rise)):
        pitch = (hi-lo)*P/n
        for i in range(n):
            y = lo*P+(i+.5)*pitch
            door = (i-n//2)%4==0
            w,z,h = (1.83,.04,2.20) if door else (pitch-.93,1.01,1.19)
            for side in SIDES:
                g.block(ivory,rear+.102,y+side*(w+pitch)/4,0,.18,(pitch-w)/2,roof-.008,'piers')
            g.block(sill,rear+.085,y,0,.17,w,z,'sills')
            g.block(ivory,rear+.093,y,z+h,.174,w,roof-z-h-.008,'lintels')
            g.block(reveal,rear+.083,y,z,.06,w,h,'frames')
            panes = 2 if door else 4
            for j in range(panes):
                t = y + (j-(panes-1)/2)*w/panes
                g.block(glint if (j+i)%4==1 else glass,rear+.037,t,z+.051,.032,w/panes-.065,h-.102,'windows')
                if door:
                    g.block(plinth,rear+.013,t,.124,.016,w/panes-.094,.46,'kick')
            g.block(trim,rear+.011,y,1.842,.034,w-.025,.062,'transom')
            if door:
                for side in SIDES:
                    g.block(trim,rear-.018,y+side*.115,.82,.092,.036,.445,'handles')
                g.block(trim,rear-.22,y,2.333,.55,w+.46,.098,'hood')
            else:
                g.block(sill,rear-.022,y,z-.105,.184,w+.198,.094,'cills')
            for dy in (-.29,.29):
                g.block(plinth,rear-.018,y+dy*pitch,.013,.082,.19,.297,'plinth')
            g.block(sill,rear-.028,y,roof-.145,.245,pitch-.026,.133,'cornice')
    g.stop('backstage',-203.5*P,9*P,25*P,546*P,2.36)
    # End returns and intermediate grade changes, following the stepped profile.
    for v,rows in ((-264,4),(282,6)):
        g.block(ivory,-204.5*P,v*P,.028,23*P-.017,.123,level-.028,'ends')
        for i in range(rows):
            x = (-193-(i+.5)*23/6)*P
            g.block(sill,x,v*P,level,23*P/6-.012,.132,(i+1)*rise-.011,'cheeks')
        if rows==4:
            g.block(ivory,-212.16667*P,v*P,level,23*P/3-.021,.095,4*rise-.007,'cheeks')
    for i in (4,5):
        g.block(sill,(-193-(i+.5)*23/6)*P,-222*P,level+4*rise,23*P/6-.015,.117,(i-3)*rise-.011,'step-end')
    for v in (-35,43):
        for i in range(6):
            x = (-193-(i+.5)*23/6)*P
            g.block(ivory,x,v*P,.01,23*P/6-.016,.118,level+(i+1)*rise-.031,'cheeks')
    # North entry ascends along the otherwise open strip; the short southern
    # return turns the stair across the depth of the stand.
    for f,run,width in ((g.offset(-203*P,-289*P,-pi/2),25*P,24.7*P),
                        (g.offset(-191*P,285*P,pi),24.9*P,5.96*P)):
        for k in range(12):
            h = (k+1)*level/12
            f.block(sill,(k+.5)*run/12,0,0,run/12,width,h-.008,'stairs')
            f.block(amber,k*run/12+.05,0,h-.008,.042,width-.09,.011,'nosing')
        for sign in SIDES:
            y = sign*(width/2-.117)
            for k in (0,3,6,9,11):
                f.block(rail,(k+.5)*run/12,y,(k+1)*level/12-.008,.055,.055,.934,'entry-rail')
            for h in (.47,.91):
                f.tube(rail,(run/24,y,level/12+h),(23*run/24,y,level+h),.034)
    # Each injection-moulded seat has a continuous inclined seat/back profile.
    sections = ((-264,-222,4),(-222,-173,6),(-167,-106,6),(-100,-41,6),
                (49,108,6),(114,166,6),(172,282,6))
    cols = (-103,-80,-59,-35,-9,18,43,67,88,111)
    for a,b,rows in sections:
        n = int(((b-a)*P-.63)/.526)
        center = (a+b)*P/2
        for row in range(rows):
            h = level+(row+1)*rise
            x = (-193-(row+.5)*23/6)*P
            start, end = center-n*.263, center+n*.263
            for column in cols:
                if row==5 and start < column*P < end:
                    stop = column*P-.325
                    g.block(rail,x,(start+stop)/2,h,.248,stop-start,.08,'bench')
                    start = column*P+.325
            g.block(rail,x,(start+end)/2,h,.248,end-start,.08,'bench')
            for i in range(n):
                y = center+(i-(n-1)/2)*.526
                if row==5 and min(abs(y-k*P) for k in cols)<.62:
                    continue
                color = seat2 if (row+i//6)%4==1 else seat
                profile = ((.225,.08),(.24,.17),(-.143,.166),(-.239,.39),(-.29,.39),(-.206,.08))
                pts = [g.point(x+u,y+v,h+z) for v in (-.242,.242) for u,z in profile]
                faces = [[0,1,2,5],[2,3,4,5],[11,8,7,6],[11,10,9,8]]
                faces.extend((j,j+6,(j+1)%6+6,(j+1)%6) for j in range(6))
                d.solid(color,pts,[face[::-1] for face in faces],group='chairs-'+('n' if a<0 else 's'))
    # Top of open terraces: raised protective screen, continuous parapet below.
    for a,b in ((-221,-105),(113,281)):
        length = (b-a)*P
        y = (a+b)*P/2
        count = ceil(length/3)
        for j in range(count+1):
            g.block(trim,rear,a*P+j*length/count,5.122,.071,.065,2.424,'screen')
        for j in range(14):
            g.block(trim,rear,y,5.14+j*.181,.022,length,.044 if j in (0,13) else .011,'screen-wire')
        for j in range(1,count*14):
            if j%14:
                g.block(trim,rear-.011,a*P+j*length/(count*14),5.144,.015,.013,2.364,'mesh')
    for y in cols:
        g.tube(trim,(-214*P,y*P,6.67),(-206*P,y*P,7.53),.069,8,'bracket')
    for a,b in zip(cols,cols[1:]):
        y=(a+b)*P/2
        pitch=(b-a)*P
        if b<=-35 or a>=43:
            g.block(ivory,rear+.074,y,level+6*rise,.13,pitch-2.4*P,1.0024,'back')
            g.block(sill,rear+.074,y,level+6*rise+1.0024,.188,pitch-2.4*P,.052,'cap')
        # Hang the luminaires from the middle bow of each unequal span.
        for sign in SIDES:
            g.tube(trim,(-201.8*P,y+sign*.505,7.188),(-201.8*P,y+sign*.505,7.655+.21*pitch),.021,6)
        g.block(reveal,-201.8*P,y,7.117,.28,1.37,.12,'fixtures')
        g.block(lamp,-201.8*P,y,7.072,.229,1.26,.045,'fixtures')
    # Stairs inside the measured triangular cheeks, not across the concourse.
    for side in SIDES:
        for k in range(15):
            y=(4+side*(39-(k+.5)*14/15))*P
            h=(k+1)*stage/15
            g.block(sill,-194*P,y,0,6*P,14*P/15,h,'dais-stair')
            g.block(amber,-194*P,y+side*.085,h,5.7*P,.042,.012,'dais-edge')
        g.block(ivory,-197*P,(4+side*32)*P,.014,.135,14*P-.018,stage-.035,'apron')
        g.block(ivory,-194*P,(4+side*25)*P,.021,5.98*P,.119,stage-.034,'apron')
    g.block(rail,-213.98*P,4*P,5.301,.201,77*P,1.122,'frieze')
    for h in (5.344,6.343):
        g.block(amber,-213.55*P,4*P,h,.047,75.6*P,.046,'fascia')
    for y in (-22,4.5,30.5):
        g.block(sill,-214.53*P,y*P,2.921,.255,5.34,.102,'shelf')
    for k in (-1,0,1):
        y = 4*P + k*3.98
        g.block(oak,-199*P,y,stage,.566,3.68,.746,'desks')
        g.block(amber,-197.89*P,y,stage+.548,.014,3.54,.026,'inlay')
        g.block(oak,-199*P,y,stage+.746,.743,3.79,.097,'top')
        for j in range(4):
            t = y+(j-1.5)*.946
            g.block(reveal,-202.5*P,t,stage,.351,.346,.414,'office')
            g.block(seat2,-202.5*P,t,stage+.414,.54,.536,.097,'office')
            g.block(seat2,-203.42*P,t,stage+.511,.093,.501,.503,'office')
            g.block(ivory,-197.91*P,t,stage+.843,.053,.324,.127,'plates')
            g.block(reveal,-199.3*P,t+.2,stage+.843,.123,.185,.043,'audio')
            g.tube(reveal,(-199.3*P,t+.2,stage+.88),(-200.2*P,t+.2,stage+1.149),.014)
            g.tube(reveal,(-200.2*P,t+.2,stage+1.149),(-200.6*P,t+.2,stage+1.203),.03)
    for i in range(-16,17):
        if abs(i)<3:
            continue
        y = 4*P+i*4.264
        g.block(reveal,-190.49*P,y,.403,.027,.882,.222,'vents')
        for j in range(3):
            g.block(trim,-190.43*P,y,.422+j*.071,.034,.817,.032,'louvres')
    inscription(g, d.mat('script','532953','主席台紫色浮字与徽章',.57), ivory)
    d.save()


def nets():
    d = Detail('south-nets', '依据 SportsSite 西网两实测柱、球场与直道外缘，参照 archive/retired-model-20261214T125448Z/sport.py _net_courts 的端网和边柱做法，分段加网并留场间、楼前及北弯通道。')
    ids,loc,unc=d.observation
    d.basis(ids+['alumni-walk-02','south','nk-flight-908','sky22-430','sky22-600'],
            loc+' 对照楼西步道及场地线位，东网贴直道并随南北弯转折，留开旗台和两处廊道；退界为推定。',unc)
    paint = 'south-nets-posts'
    wire = 'south-nets-weave'
    cement = d.mat('shoe','a2a49c','预制柱脚')
    zinc = d.mat('cap','93b1a7','网柱端盖',.48,.32)
    # The post datum is the apron level. Continue concrete through the
    # lower pavers (-22 mm) and the outer yard (-44 mm), never the mesh.
    for part in d.asset.components:
        if part.id in ('west-post-1','west-post-2'):
            x,y,_=part.geometry['start']
            foot=d.block(cement,(x,y,-.056),(.23,.221,.056),group='footing')
            d.contact(part.id,foot,[(x,y,0)])
    def fence(f, key, length, height, first=True):
        n = ceil(length/3.45)
        f.stop(key, length/2,0,length+.096,.117,height)
        for i in range(0 if first else 1,n+1):
            x = i*length/n
            f.block(cement,x,0,-.056,.23,.221,.211,'pier')
            f.tube(paint,(x,0,.155),(x,0,height),.049,8,'post')
            f.tube(zinc,(x,0,height),(x,0,height+.048),.053,8,'caps')
        for z in (.157,height/2,height-.06):
            f.tube(paint,(0,0,z),(length,0,z),.031,8,'longitudinal')
        # Alternate the clearance of the two wire directions. The bars rest
        # on the rails, and the cross wires terminate inside the end posts.
        count = ceil(length/.177)
        for j in range(1,count):
            x = length*j/count
            if abs(x-round(x*n/length)*length/n)>.05:
                f.block(wire,x,.003,.157,.009,.012,height-.217,'pickets')
        for j in range(1,18):
            z = .157+(height-.217)*j/18
            f.block(wire,length/2,-.007,z,length,.009,.011,'wires')
    s, c = stadium(d), courts(d)
    for key, x, a, b in (('north-west',-199,-553,-409.05),('south-west',-199,-381.99,-364)):
        fence(s.offset(x*P,a*P,-pi/2),key,(b-a)*P,3.3300617)
    # Stay just off the outside lane. The former straight tangents cut across
    # the approaches to both the south portico and the four-arch gallery.
    radius=181.5*P+.43
    for key,side,start,count in (('east-bend',-1,104,6),('east-return',1,92,5)):
        knots=[(radius,side*start*P)]
        for j in range(count+1):
            t=j*.071
            knots.append((radius*cos(t),side*(166*P+radius*sin(t))))
        for i,((x,y),(u,v)) in enumerate(zip(knots,knots[1:])):
            fence(s.offset(x,y,atan2(y-v,u-x)),f'{key}-{i}',((u-x)**2+(v-y)**2)**.5,3.3300617,first=i==0)
    for key,x,y,end in (('court-back',-58,160,57),('court-side',-57,-35,55),
                       ('tennis-n',107,24,177),('tennis-s',107,152,177)):
        fence(c.offset(x*P,y*P),key,(end-x)*P,3.75)
    d.save()


def bars():
    d = Detail('south-bars', '保留 SportsSite pull-ups 的两对黄杠、红帽、蓝柱；根据同段运动会照片和 archive/retired-model-20261214T125448Z/sport.py _oval 的器械软垫工艺，推定紧邻低杠、抱箍、基脚、拼垫。')
    f = stadium(d)
    blue, red, yellow = 'south-bars-blue','south-bars-vermilion','south-bars-yellow'
    steel = d.mat('bolts','bec9c8','基脚压片及螺母',.43,.56)
    pu = d.mat('vinyl','2f6367','防护垫包边')
    teal = d.mat('cushion','498681','绿色拼垫')
    def fittings(x,y,z):
        f.tube(steel,(x,y,.009),(x,y,.038),.132,12,'shoe')
        f.tube(blue,(x,y,.038),(x,y,.177),.066,12,'sleeve')
        f.tube(blue,(x,y,z-.075),(x,y,z+.075),.057,12,'clamp')
        for s in SIDES:
            f.tube(steel,(x+s*.048,y,z),(x+s*.069,y,z),.018,6,'nut')
            f.tube(steel,(x+s*.096,y,.038),(x+s*.096,y,.068),.014,6,'nut')
    for i,(x,a,b,h) in enumerate(((-221.685,-394.403,-385.519,1.591),
                                  (-221.67,-383.964,-376.266,1.833),
                                  (-221.68,-414,-405.6,1.35),(-221.68,-404,-395.9,1.49),
                                  (-221.68,-374.7,-366.3,2.15))):
        x,a,b = x*P,a*P,b*P
        for j,y in enumerate((a,b)):
            if i>1:
                post=f.tube(blue,(x,y,0),(x,y,h+.165),.035,12,'standards')
                f.tube(red,(x,y,h+.165),(x,y,h+.21),.039,12,'finial')
                f.stop(f'post-{i}-{j}',x,y,.122,.122,h+.165)
                d.contact(post,'pad',[f.point(x,y)])
            fittings(x,y,h)
        if i>1:
            f.tube(yellow,(x,a+.035,h),(x,b-.035,h),.018,10,'bar')
        center=(a+b)/2
        l=b-a-.38
        mat=f.block(pu,x,center,0,1.676,l,.072,'mat')
        d.contact(mat,'pad',[f.point(x,center)])
        for sign in SIDES:
            f.block(teal,x+sign*.412,center,.072,.81,l-.034,.045,'mat')
    d.save()


def jump():
    d = Detail('south-jump', '沿 SportsSite sand 与 boards 的两处沙池及斜向助跑道，参考 archive/retired-model-20261214T125448Z/sport.py _oval 起跳板、砂床边衬和测距标示，补齐拦砂条、泄水口与东侧复板。')
    f = stadium(d)
    border = d.mat('curb','817264','防滑橡胶挡砂沿')
    drain = d.mat('slots','3e494d','排水格栅')
    chalk = 'south-jump-takeoff'
    for sign,x0,x1,y0,y1 in ((-1,-112,-89,217.5,229),(1,82,113,217.5,235)):
        w, l = (x1-x0)*P, (y1-y0)*P
        x, y = (x0+x1)*P/2, (y0+y1)*P/2
        for side in SIDES:
            edge=y+side*(l/2-.076)
            f.block(border,x,edge,0,w,.152,.036,'curb')
            for i in range(1,int(w/.165)):
                f.block(drain,x-w/2+i*.165,edge,.036,.029,.085,.006,'grate')
        f.block(border,x+sign*(w/2-.058),y,0,.116,l-.304,.036,'curb')
        for j in range(1,int(w*2)-1):
            depth = .1 if j%2 else .198
            f.block(chalk,x+sign*(j*.5-w/2),y+l/2-.152-depth/2,0,.042,depth,.021,'scale')
    for x in (39.5,74):
        y = (222.9+(x+89)*3.2/171)*P
        if x==74:
            f.block(chalk,x*P,y,0,.21,1.174,.013,'takeoff')
        f.block('south-jump-reveal',x*P+.16,y,0,.097,1.174,.014,'clay')
    d.save()


def football():
    d = Detail('south-football', '沿 SportsSite pitch 的实测底线、边线及军训31可辨的两大两小球门，参照 archive/retired-model-20261214T125448Z/sport.py _football、_goal 生成双撑白框、渐收网兜和角旗，补东侧角弧。')
    g = stadium(d)
    white = 'south-football-white'
    net = d.mat('cord','dddccd','白色编结球网')
    flag = d.mat('pennant','e19939','橙黄色角旗')
    def goal(f, key, width, high, back):
        half,top = width/2,back*.464
        gauge = .059 if width>6 else .046
        f.stop(key,back/2,0,back+.095,width+.125,high)
        for side in SIDES:
            y=half*side
            f.tube(white,(0,y,0),(0,y,high),gauge,12,'posts')
            f.tube(white,(0,y,high-.04),(top,y,high-.04),.034,8,'return')
            f.tube(white,(top,y,high-.04),(back,y,.041),.036,8,'return')
            f.tube(white,(0,y,.041),(back,y,.041),.038,8,'shoe')
            for i in range(1,11):
                f.tube(net,(back*i/11,y,.041),(top*i/11,y,high-.04),.007,4,'gusset')
        f.tube(white,(0,-half,high),(0,half,high),gauge,12,'header')
        f.tube(white,(back,-half,.041),(back,half,.041),.041,8,'shoe')
        count=ceil(width/.154)
        for i in range(1,count):
            y=-half+width*i/count
            f.tube(net,(0,y,high-.029),(top,y,high-.04),.007,5,'roof')
            f.tube(net,(top,y,high-.04),(back,y,.041),.007,4,'net')
        for i in range(1,17):
            z=.041+(high-.081)*i/16
            x=back+(top-back)*i/16
            f.tube(net,(x,-half+.014,z),(x,half-.014,z),.007,7,'cross')
            if i<16:
                for side in SIDES:
                    f.tube(net,(0,side*half,z),(x,side*half,z),.007,4,'side')
        for k in range(1,7):
            x = top*k/7
            z = high-.029-.011*k/7+.008
            f.tube(net,(x,-half+.014,z),(x,half-.014,z),.007,7,'roof')
    for side in SIDES:
        goal(g.offset(0,side*205.5*P,-side*pi/2),'end-'+str(side+2),7.32,2.50,1.9)
        goal(g.offset(-133.1*P,side*111*P,pi),'side-'+str(side+2),5.56,2.05,1.72)
        g.arc(white,133.1*P,side*205.5*P,.98,.109,pi,pi+side*pi/2,segments=14)
        for edge in SIDES:
            x,y=edge*133.1*P,side*205.5*P
            g.tube(white,(x,y,0),(x,y,1.58),.022,8,'pennant')
            d.face(flag,[g.point(x,y,1.565),g.point(x+.42,y-.17,1.413),g.point(x,y,1.25)],'pennant')
    d.save()


def track():
    d = Detail('south-track', '沿 SportsSite loop 切点、实测道距和 finish 七个号码，参考 archive/retired-model-20261214T125448Z/sport.py _oval、_digits、_floodlights，补弯道起跑与接力标、八号、北弯田赛设施、四角高灯与台前双臂灯；不替换原有跑道。')
    g = stadium(d)
    white = 'south-track-chalk'
    amber = d.mat('relay','e9b659','交接区标识与横杆')
    red = d.mat('signal','c95e49','训练标识')
    grass = d.mat('sector','477c62','田赛区绿色铺面')
    mat = d.mat('mat','364768','跳高垫深蓝罩面')
    case = d.mat('skirt','818580','跳高垫底衬')
    steel = d.mat('iron','4b6170','灯具边框和连接件',.43,.42)
    silver = d.mat('aluminium','c7d0d2','灰白灯杆',.37,.55)
    lens = d.mat('frost','fff0d5','暖白扩散片')
    concrete = d.mat('foot','bab7ae','灯座混凝土')
    inside, lane, half = 143*P, 4.8125*P, 166*P
    def number(f, i):
        for n in ('bc','abdeg','abcdg','bcfg','acdfg','acdefg','abc','abcdefg')[i]:
            if n in 'adg':
                f.mark(white,{'a':.309,'d':-.309,'g':0}[n],0,.081,.48)
            else:
                f.mark(white,.155 if n in 'bf' else -.155,.201 if n in 'bc' else -.201,.226,.078)
    number(g.offset(-inside-7.5*lane,164*P,-pi/2),7)
    for x in (half-100,half-110):
        g.mark(white,-inside-4*lane,x,lane*8,.084)
        for i in range(8):
            number(g.offset(-inside-(i+.5)*lane,x-.674,-pi/2),i)
    for side in SIDES:
        for i in range(8):
            r=inside+(i+.5)*lane
            a=(tau if side==1 else pi)*max(0,i*lane-.1)/(r-.5*lane+.2)
            for j,delta in enumerate((0,.33,.534)):
                if side==1 and not j and i<3:
                    continue
                theta=a+delta
                x,y=-side*r*cos(theta),side*(half+r*sin(theta))
                f=g.offset(x,y,theta if side==1 else pi+theta)
                if not j:
                    f.mark(white,0,0,lane-.057,.071,.016)
                else:
                    d.face(amber if j==1 else red,
                           [f.point(-.246,0,.011),f.point(-.216,.576,.011),f.point(.216,0,.011)],'relay')
        for j in range(9):
            for i in range(8):
                g.mark(amber,side*(inside+(i+.24)*lane),-35+j*8.5,.173,.06)
    # North D: throws circle and fan; jump mat to the west of the fan.
    f = g.offset(19,-58,pi-.21)
    fan = [f.point(0,0,.006)]
    for j in range(25):
        a = .31-j*.62/24
        fan.append(f.point(17.50*cos(a),17.50*sin(a),.006))
    d.solid(grass,fan,[(0,k,k+1) for k in range(1,25)],'sector')
    f.arc(white,0,0,1.075,.063,segments=44,z=.021)
    for j in (8,12,16):
        f.arc(white,0,0,j,.054,-.31,.31,.013,26)
    f.tube(concrete,(0,0,0),(0,0,.015),1.22,44,'throw')
    for side in SIDES:
        f.offset(0,0,side*.31).mark(white,9.36,0,16.28,.061,.018)
    f=g.offset(-5.7,-63)
    f.stop('landing',0,.133,6.3,4.11,.76)
    f.block(case,0,0,0,6.23,3.51,.509,'landing')
    for j in (-1,0,1):
        f.block(mat,j*2.062,0,.509,2.048,3.47,.24,'pad')
        f.block(steel,j*2.062,-1.73,.563,.49,.043,.065,'loops')
    for sign in SIDES:
        x=sign*2.09
        f.block(steel,x,1.989,0,.45,.445,.113,'stand')
        f.block(silver,x,1.989,.113,.061,.056,2.23,'mast')
        f.block(steel,x,1.964,1.474,.091,.185,.051,'clip')
    f.tube(amber,(-2.134,1.91,1.55),(2.134,1.91,1.55),.025,10,'pole')
    for j in (-1,0,1):
        f.tube(red,(j-.21,1.91,1.55),(j+.21,1.91,1.55),.029,10,'band')
    for sign in SIDES:
        for side in SIDES:
            # Outside the bend, not on the sprint extension or track-route.
            x,y=(-185.5 if sign<0 else 164)*P,side*279*P
            f=g.offset(x,y,atan2(y,-x))
            f.stop(f'tower-{sign+2}-{side+2}',0,0,.97,.97,2.32)
            base=-.056 if sign>0 else 0.
            f.block(concrete,0,0,base,.958,.958,.72-base,'pedestal')
            for lo,hi,r in ((.72,2.3,.29),(2.3,10,.214),(10,17.44,.158)):
                f.tube(silver,(0,0,lo),(0,0,hi),r,12,'masts')
                f.tube(steel,(0,0,lo+.084),(0,0,lo+.157),r+.036,12,'bands')
            for j in range(8):
                a=j*tau/8
                u,v=.361*cos(a),.361*sin(a)
                f.tube(steel,(u,v,.72),(u,v,.81),.038,6,'bolts')
            f.block(steel,0,0,17.44,.54,4.87,.194,'beam')
            for k in (-1,0,1):
                f.block(steel,0,k*2.32,17.634,.084,.092,1.862,'upright')
            for k in (0,1):
                z=17.765+k*.89
                f.block(steel,.074,0,z+.247,.117,4.78,.119,'mount')
                for j in range(-2,3):
                    v=j*.928
                    f.block(steel,.321,v,z,.389,.828,.67,'light')
                    f.block(lens,.537,v,z+.044,.043,.736,.579,'reflector')
                    f.block(silver,.381,v,z+.67,.593,.871,.055,'hood')
                    for l in (-1,0,1):
                        f.block(silver,.122,v+.179*l,z+.048,.045,.028,.556,'fins')
    for i in (-1,1):
        x,y=-185.6*P,i*123*P
        g.stop(f'twin-{i+2}',x,y,.424,.424,1.8)
        g.tube(concrete,(x,y,0),(x,y,.343),.215,12,'bollard')
        g.tube(silver,(x,y,.343),(x,y,8.851),.094,10,'lamp-post')
        for side in SIDES:
            g.tube(silver,(x,y,8.537),(x+.825,y+side*.325,9.087),.053,8,'fork')
            g.block(steel,x+1.19,y+side*.325,9.012,.832,.292,.147,'lamp')
            g.block(lens,x+1.19,y+side*.325,8.98,.681,.203,.032,'shade')
    d.save()


if __name__ == '__main__':
    north_court()
    south_courts()
    grandstand()
    nets()
    bars()
    jump()
    football()
    track()
