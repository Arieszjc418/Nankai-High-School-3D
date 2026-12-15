from pathlib import Path
from functools import lru_cache
import numpy as np
from PIL import Image, ImageDraw, UnidentifiedImageError
from pyproj import Transformer, CRS
from .core import STUDIO, BUILD, ROOT, Failure, ToolResult, atomic, confined, digest, identifier, locked, read, sha
from .sources import index, source_path

DIR = STUDIO / 'survey'


@lru_cache
def frame():
    spec = read(STUDIO / 'project.json')['frame']
    projection = Transformer.from_crs('EPSG:4326', spec['crs'], always_xy=True)
    return projection, np.array(projection.transform(*spec['origin_lonlat']))


def enh(lon, lat, height=0.):
    t, origin = frame()
    e,n = t.transform(lon, lat) - origin
    return [float(e), float(n), height]


def gltf(p):
    return [p[0], p[2], -p[1]]


def blender(p):
    return [p[0], -p[2], p[1]]


def calibrate_scale(p0_px, p1_px, distance_m):
    length = np.linalg.norm(np.subtract(p1_px, p0_px))
    if not np.isfinite([length,distance_m]).all() or length <= 0 or distance_m <= 0:
        raise Failure('INVALID_SCALE')
    return float(length/distance_m)


def project_points(transform, points):
    t = np.asarray(transform,dtype=float)
    pts = np.asarray(points,dtype=float)
    return pts @ t[:2,:2].T + t[:2,2]


def invert_transform(transform):
    return np.linalg.inv(transform).tolist()


def fit_registration(record):
    ppm = calibrate_scale(**record['scale'])
    control = record['controls']
    fit = np.array([c['set']=='fit' for c in control],bool)
    if fit.sum()<4 or (~fit).sum()<2:
        raise Failure('INSUFFICIENT_CONTROL_POINTS','need 4 fit + 2 independent holdout')
    if len({c['node'] for c in control}) != len(control) or len({tuple(c['px']) for c in control})!=len(control):
        raise Failure('DEGENERATE_CONTROL_POINTS','duplicate')
    pixels = np.array([c['px'] for c in control],float)
    if record.get('coordinates','native') != 'native':
        if not {'crop_offset','display_scale'} <= record.keys() or min(record['display_scale'])<=0:
            raise Failure('MISSING_CROP_OFFSET')
        pixels = pixels / np.array(record['display_scale']) + record['crop_offset']
    src = pixels * [1/ppm,-1/ppm]
    dst = np.array([c['en'] for c in control],float)
    x,y = src[fit],dst[fit]
    xc,yc = x-x.mean(0),y-y.mean(0)
    if not np.isfinite([src,dst]).all() or min(np.linalg.matrix_rank(xc),np.linalg.matrix_rank(yc))<2:
        raise Failure('DEGENERATE_CONTROL_POINTS','collinear')
    u,_,vh = np.linalg.svd(xc.T @ yc)
    rot = (u @ vh).T
    if np.linalg.det(rot)<0:
        raise Failure('MIRRORED_REGISTRATION')
    matrix = np.eye(3)
    matrix[:2,:2] = rot @ np.diag([1/ppm,-1/ppm])
    matrix[:2,2] = y.mean(0)-rot@x.mean(0)
    residual = np.linalg.norm(project_points(matrix,pixels)-dst,axis=1)
    metrics = {label:{'rms_m':float(np.sqrt(np.mean(residual[mask]**2))), 'max_m':float(max(residual[mask])),
                      'n':int(mask.sum())} for label,mask in [('fit',fit),('holdout',~fit)]}
    if not 0 < record['tolerance_m'] or residual.max()>record['tolerance_m']:
        raise Failure('RESIDUAL_EXCEEDS_UNCERTAINTY', metrics)
    return {'ppm':ppm,'transform':matrix.tolist(),'inverse':invert_transform(matrix),'metrics':metrics,
            'residuals':[{'node':c['node'],'set':c['set'],'m':float(r),'px':float(r*ppm)} for c,r in zip(control,residual)]}


def osm_data(refs):
    entries = read(source_path(refs['osm-map']))['elements']
    nodes = {e['id']:enh(e['lon'],e['lat'])[:2] for e in entries if e['type']=='node'}
    ways = {e['id']:e for e in entries if e['type']=='way'}
    return nodes,ways


def features(nodes,ways):
    for key,(name,kind,*ids) in read(STUDIO/'inventory.json').items():
        loops=[]
        for i in ids:
            if i in nodes:
                typ,xy = 'Point',nodes[i]
            else:
                w = ways[i]
                xy=[nodes[n] for n in w['nodes']]
                typ='LineString'
                if xy[0]==xy[-1] and kind!='path':
                    if key in ('north-xiangyu','north-dining'):
                        loops.append(xy)
                        if i!=ids[-1]:continue
                        xy=loops
                    else:xy=[xy]
                    typ='Polygon'
            yield {'type':'Feature','properties':{'asset_id':key,'name':name,'way_or_node':ids if loops else [i],
                   'status':'candidate','versions':[ways[n]['version'] for n in (ids if loops else [i]) if n in ways],
                   'attribution':'© OpenStreetMap contributors · ODbL 1.0'},'geometry':{'type':typ,'coordinates':xy}}


def geodata(shapes):
    from shapely.geometry import shape, mapping
    from shapely.affinity import translate
    _,origin=frame()
    projected=[]
    for f in shapes:
        geom=shape(f['geometry'])
        if not geom.is_valid:raise Failure('INVALID_FOOTPRINT',f['properties']['asset_id'])
        projected.append(f|{'geometry':mapping(translate(geom,*origin))})
    atomic(DIR/'footprints.geojson',{'type':'FeatureCollection','crs':{'type':'name','properties':{'name':'EPSG:32650'}},'features':projected})


def fit_image(image_id, record, refs):
    src=source_path(refs[image_id]); nodes,ways=osm_data(refs)
    if not src.is_file():raise Failure('MISSING_SOURCE',image_id)
    try:
        with Image.open(src) as im:
            if list(im.size)!=record['size']:raise Failure('INVALID_IMAGE',image_id)
            overlay=im.convert('RGB')
    except (UnidentifiedImageError,OSError) as e:
        raise Failure('INVALID_IMAGE',image_id) from e
    if sha(src)!=refs[image_id].sha256:raise Failure('STALE_INPUT',image_id)
    for c in record['controls']:c['en']=nodes[c['node']]
    solution=fit_registration(record)
    inv=solution['inverse'];draw=ImageDraw.Draw(overlay,'RGBA')
    shapes=list(features(nodes,ways))
    for f in shapes:
        geom=f['geometry']; coords=geom['coordinates']
        if geom['type']=='Point':continue
        for line in (coords if geom['type']=='Polygon' else [coords]):
            draw.line([tuple(p) for p in project_points(inv,line)],fill=(80,231,255,185),width=2)
    for rect in record['masks']:draw.rectangle(rect,fill=(24,28,34,80))
    for c in record['controls']:
        x,y=c['px']; color='#59ff80' if c['set']=='fit' else '#ffab20'
        draw.line([(x,y),tuple(project_points(inv,c['en']))],width=3,fill=color)
        draw.ellipse((x-6,y-6,x+6,y+6),outline=color,width=3)
        draw.text((x+8,y+5),str(c['node']),fill='white',stroke_width=2,stroke_fill='black')
    review=BUILD/'reviews'/'survey';review.mkdir(parents=True,exist_ok=True)
    overlay.save(review/(image_id+'.png'))
    m=np.array(solution['transform']);m[:2,2]+=frame()[1]
    world=[m[0,0],m[1,0],m[0,1],m[1,1],m[0,2],m[1,2]]
    atomic(src.with_suffix('.pgw'),''.join(f'{n:.12f}\n' for n in world).encode())
    atomic(src.with_suffix('.prj'),CRS.from_epsg(32650).to_wkt().encode())
    geodata(shapes)
    result=record|solution|{'sha256':refs[image_id].sha256,'osm_sha256':refs['osm-map'].sha256}
    atomic(review/(image_id+'.json'),solution)
    atomic(DIR/(image_id+'.json'),result)
    return ToolResult(passed=True,input_digest=digest(result),artifacts={'ppm':solution['ppm'],'metrics':solution['metrics'],
                      'overlay':str((review/(image_id+'.png')).relative_to(ROOT))})


def survey_fit(image_id: str):
    with locked('survey'):
        p=confined(DIR,identifier(image_id)+'-controls.json')
        if not p.is_file():raise Failure('MISSING_SOURCE',image_id)
        return fit_image(image_id,read(p),index())
