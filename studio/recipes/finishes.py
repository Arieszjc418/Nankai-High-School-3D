"""Self-painted, seamless design tiles. No photograph or map pixels are used as textures."""
from hashlib import sha256
from io import BytesIO
from math import cos, sin, tau
from random import Random
import sys

import numpy as np
from PIL import Image, ImageDraw
from campus_studio.core import STUDIO, ROOT, atomic, locked, read, sha
from campus_studio.evidence import load, materials
from campus_studio.models import SourceInput
from campus_studio.sources import index, reference_register, source_path

if __package__:
    from . import surfaces
else:
    import surfaces

SIZES={**surfaces.SIZES,'spray':(1,1),'bark':(1.22,1.84)}
GROUPS={
    'cast':'north-statue-fx-coat',
    'honed':'north-xiangyu-fx-drum',
    'brick': 'north-boling-brick north-boling-red north-building-grey north-fansun-brick north-ruiting-grey north-xizhai-brick north-hanying-brick north-xiangyu-red north-dining-fx-brick north-boundary-fx-brick north-hanying-fx-brick south-complex-brick south-chuanjian-brick',
    'stone': 'north-xiangyu-stone north-xiangyu-steps north-boling-stone north-fansun-stone north-building-stone north-ruiting-stone north-east-gate-ashlar north-old-gate-stone south-chuanjian-stone south-gym-stone south-dining-stone south-east-gate-stone south-complex-facing south-tower-facing',
    'cement':'north-hanying-roof north-xiangyu-roof north-fansun-roof north-ruiting-roof north-dining-fx-roof south-chuanjian-roof south-dining-deck south-wall-finish',
    'tile':'north-boling-roof north-xizhai-clay south-complex-slate',
    'zinc':'north-ruiting-metal south-gym-barrel south-gym-fx-roof-sheet south-dining-barrel south-stand-shell south-tower-pyramid',
    'grit':'north-basketball-court-field north-basketball-court-end south-track-slate-blue south-track-lagoon south-courts-rose south-courts-wheat south-jump-sand',
    'paving':'north-roads-block north-roads-edge north-east-gate-paving north-plaza-ash north-plaza-grid north-plaza-fringe north-xizhai-fx-paver south-roads-threshold south-roads-walk south-roads-drive link-approach-apron south-pool-fx-apricot',
    'turf':'south-track-sward south-football-spring south-football-forest south-roads-border',
    'road':'north-roads-lane',
    'plaster':'north-xiangyu-lime north-xiangyu-groove north-hanying-grey north-hanying-fx-cream north-ruiting-fx-cement north-boundary-fx-cap south-stand-ivory south-east-gate-pale south-chuanjian-plaster south-chuanjian-cornice',
    'granite':'north-stone-body north-stone-fx-warm north-stone-fx-slate north-stone-vein north-well-stone north-statue-basalt north-statue-platform north-statue-fx-screen north-statue-fx-cap north-memorial-fx-rose north-xiangyu-fx-marble north-plaza-fx-cap north-relief-sill link-approach-fx-flame south-dining-fx-plinth south-gym-fx-plinth south-tower-fx-plinth',
}
TILES={k:style for style,names in GROUPS.items() for k in names.split()}


def motif(key):
    if key in TILES:return TILES[key]
    if '-fx-leaves-' in key:return 'spray'
    if key.endswith(('-fx-bark','-fx-wash')):return 'bark'
    if '-fx-plank-' in key or key.endswith(('-fx-oak','-fx-maple','-fx-seat')) or key.startswith('south-arena-fx-stripe-'):return 'wood'
    if key.endswith(('-fx-granite','-fx-bevel','-fx-stone','-fx-foot')):return 'granite'
    if key.endswith(('-fx-plaster','-fx-ivory')):return 'plaster'
    if key.endswith(('-fx-court','-fx-paths','-fx-clay-pavers')):return 'paving'
    if key.endswith('-fx-asphalt'):return 'road'
    if key.endswith(('-fx-lawn','-fx-warmup')) or key=='north-xiangyu-fx-leaf':return 'turf'
    if key=='south-boundary-fx-town-brick':return 'brick'
    if key=='south-boundary-fx-roof':return 'cement'


def foliage(tint):
    """A bough starts at (1/2,0) in UV space. Open edges, lobes and palmate veins."""
    rnd=Random(sum((i+1)*n for i,n in enumerate(tint))).uniform
    img=Image.new('RGBA',(1024,1024),tuple(tint)+(0,))
    pen=ImageDraw.Draw(img)
    def ink(k):
        return tuple(min(255,round(t*k)) for t in tint)+(255,)
    def move(p,angle,length):
        return (p[0]+length*sin(angle),p[1]-length*cos(angle))
    def blade(p,angle,length,tone):
        w=length*rnd(.43,.57)
        def pr(s,t):
            return move(move(p,angle,length*s),angle+tau/4,w*t)
        if not length+4<p[0]<1020-length or not length+4<p[1]<1000-length:return
        vein=rnd(-.15,.15)
        tip=pr(1,vein);base=pr(.18,0)
        pen.line([p,base],ink(.73*tone),width=2)
        for sign,light in ((-1,.88),(1,1.05)):
            rim=[(.13,.30),(.23,.61),(.32,.64),(.32,1.01),(.48,.82),(.5,.89),
                 (.57,.64),(.71,.74),(.84,.82),(.78,.51),(.80,.44),(.65,.30),
                 (.74,.19),(.82,.18)]
            lobe=rnd(.82,1.08)*sign
            pen.polygon([base,*[pr(s,t*lobe) for s,t in rim],tip],ink(light*tone))
            pen.line([base,pr(.66,lobe*.61)],ink(tone*1.12),width=1)
        pen.line([base,pr(.83,.84*vein)],ink(1.2*tone),width=1)
    def shoot(p,angle,length,tone):
        q=move(p,angle,length)
        pen.line([p,q],(102,103,57,255),width=3)
        for i in range(6):
            t=(i+rnd(.18,.76))/6
            a=angle+(-1 if i%2 else 1)*rnd(.64,1.62)*(1.12-.26*t)
            blade(move(p,angle,t*length),a,rnd(42,77)*(1.1-.26*t),tone*rnd(.78,1.21))
        blade(q,angle,54,tone*1.08)
    phase=rnd(-.95,.95)
    def spine(t):
        return (512+105*sin(t*5+phase)*t,996-858*t)
    for i in range(16):
        pen.line([spine(i/16),spine((i+1)/16)],(89,76,55,255),width=round(13-.65*i))
    # Keep gaps between sprays all the way to the silhouette. The lower
    # branches run laterally, the outer twigs reach up towards the light.
    for i in range(11):
        t=(i+rnd(.12,.75))/12+.054
        p=spine(t)
        side=-1 if i%2 else 1
        a=side*rnd(.72,1.49)*(1.13-.36*t)
        long=(219+147*sin(t*4.3))*rnd(.68,1.16)
        q=move(p,a,long)
        pen.line([p,q],(96,88,57,255),width=6)
        value=(.74+t*.37)*rnd(.85,1.14)
        for j in range(4):
            u=(j+rnd(.46,.94))/4
            shoot(move(p,a,long*u),a+(-1 if j%2 else 1)*rnd(.52,1.24),
                  rnd(120,202),value*(.81+.27*u))
        shoot(q,a,rnd(86,143),value*1.13)
    shoot(spine(.88),-.13,136,1.19)
    return img.resize((512,512),Image.Resampling.LANCZOS)


def bark(rgb,roughness):
    """Plane bark: patches of exposed pale wood beneath peeling olive scales."""
    n=384
    rng=np.random.default_rng(1915)
    y,x=np.indices((n,n),dtype=float)/n
    def noise(cells,sy=None):
        sy=sy or cells
        field=rng.normal(size=(sy,cells));a=x*cells;b=y*sy
        i,j=a.astype(int),b.astype(int);t=a-i;u=b-j
        return ((1-u)*((1-t)*field[j,i]+t*field[j,(i+1)%cells])+
                 u*((1-t)*field[(j+1)%sy,i]+t*field[(j+1)%sy,(i+1)%cells]))
    x=(x+.014*noise(11,8)+.004*noise(52,34))%1
    y=(y+.018*noise(9,12)+.005*noise(33,42))%1
    signal=noise(10,12)+.46*noise(20,22)+.22*noise(44,51)+.12*noise(73,88)
    ring=noise(14,16)+.36*noise(42,48)
    grain=rng.normal(size=x.shape)
    crack=np.maximum(0,noise(86,17)-.55)
    layers=np.select([signal<-.51,signal<.22,ring<.18],[0,1,2],3)
    stone=np.asarray([[188,177,144],[150,144,113],[116,114,92],[98,91,76]])[layers]
    if rgb[0]>175:
        stone=stone*.24+np.array(rgb)-np.array([34,32,26])
    variation=noise(18,7)*7+noise(61,21)*5+grain*5-19*crack
    color=stone+variation[...,None]
    depth=layers*.38+variation*.016
    u=(np.roll(depth,1,axis=1)-np.roll(depth,-1,axis=1))*.46
    v=(np.roll(depth,-1,axis=0)-np.roll(depth,1,axis=0))*.31
    normal=np.stack((u,v,np.ones_like(u)),axis=-1)
    normal=127.5+127.5*normal/np.linalg.norm(normal,axis=2,keepdims=True)
    orm=np.stack((255-crack*21,roughness*255-15+layers*6-grain*2,np.zeros_like(x)),axis=-1)
    return tuple(Image.fromarray(np.clip(ch,0,255).astype('uint8')) for ch in (color,normal,orm))


def register(art,mat,refs,channel):
    stream=BytesIO();art.save(stream,format='PNG');payload=stream.getvalue()
    checksum=sha256(payload).hexdigest(); id='pattern-'+checksum[:16]
    if id in refs:
        assert refs[id].sha256==checksum==sha(source_path(refs[id]))
        return id
    path=STUDIO/'references/raw'/(checksum+'.png')
    if not path.exists():atomic(path,payload)
    source=SourceInput(id=id,local_origin=str(path.relative_to(ROOT)),publisher='双院建筑图志 · 程序纹样',
        captured_at=None,published_at=None,campus_identity='天津市南开中学本部',license='项目自绘，可随工程使用与分发',
        redistribution='allowed',kind='document',title=f'自绘{channel}（不作现场证据） · {mat.surface}')
    reference_register(source).require()
    refs[id]=index()[id]
    return id


def apply(keys):
    refs=index(); palette=materials(); painted={}; count=0
    for aid in keys:
        with locked(aid):
            asset,_=load(aid)
            for key in sorted({p.material_id for p in asset.components if p.role=='visual'}):
                style=motif(key)
                if not style:continue
                mat=palette[key]
                if mat.albedo and mat.albedo!=mat.design_source:continue
                # Keep the source swatches; temper the very yellow aerial turf in the display artwork only.
                tint={'south-football-spring':(113,151,78),'south-football-forest':(73,113,65)}.get(key,
                      tuple(round(v*255) for v in mat.base_color))
                spec=style,tint,mat.roughness,mat.metallic
                if spec not in painted:
                    if style=='spray':maps=(foliage(tint),None,None)
                    elif style=='bark':maps=bark(tint,mat.roughness)
                    else:maps=surfaces.maps(*spec)
                    painted[spec]=tuple(register(a,mat,refs,ch) if a else None
                        for a,ch in zip(maps,('底色','切线法线','遮蔽·粗糙·金属度'),strict=True))
                mat.albedo,mat.normal,mat.orm=painted[spec]
                mat.design_source=mat.albedo;mat.use_alpha=style=='spray';mat.uv_m=SIZES[style]
                mat.license=refs[mat.albedo].license
                data=mat.model_dump(mode='json');path=STUDIO/'materials'/(key+'.json')
                if data!=read(path):atomic(path,data)
                count+=1
    print(len(painted),'design tiles,',count,'finishes')


if __name__=='__main__':apply(sys.argv[1:] or read(STUDIO/'inventory.json'))
