import json
import subprocess
import tempfile
from .core import ROOT, STUDIO, BUILD, Failure, confined, read, identifier
from .models import CameraSpec
from .manifest import CampusManifest, Route
from .survey import features, gltf, osm_data
from .evidence import coverage

NOTICE='双院建筑复原。定位和可辨立面以配准图像、照片和文献为准；背立面、屋顶、室内、植被及部分设施参考旧版推定，纹理为自绘。跨区高差未实测。模型内的路线不代表现场通行条件。'
CREDIT='平面 © OpenStreetMap contributors · ODbL 1.0 · openstreetmap.org/copyright ／ 东门题字、门徽据 1969社论 两张照片描摹、着色，改编图形沿用 CC BY-SA 4.0 · creativecommons.org/licenses/by-sa/4.0/'
SHOTS={'plan':'Nankai-Plan.png','campus':'Nankai-Panorama.png','north':'North.png','south':'South.png','xiangyu':'Xiangyu.png','chuanjian':'Chuanjian.png','court':'Court.png','gate':'Gate.png'}


def map_data(refs):
    result=[]
    for f in features(*osm_data(refs)):
        geo=f['geometry'];c=geo['coordinates'];t=geo['type']
        rings=c if t=='Polygon' else [[c]] if t=='Point' else [c]
        result.append({'asset_id':f['properties']['asset_id'],'kind':{'Polygon':'polygon','Point':'point','LineString':'path'}[t],
                       'rings':[[[round(e,3),round(-n,3)] for e,n in path] for path in rings]})
    return result


def public_camera(c):
    x,y,z=c.rotation
    return c.model_copy(update={'position':gltf(c.position),'target':gltf(c.target),'rotation':[x,z,[-u for u in y]]}).model_dump(mode='json',warnings=False)


def cameras(records):
    unavailable={'hall':'翔宇楼中厅缺少平面和净高。','reading':'阅览室没有可定位且可量测的内部资料。',
        'classroom':'课堂照片不能确定教室位置及平面。','arena':'篮球馆屋架有图，但场内尺寸与出入口缺少量测。',
        'compare':'尚无通过同机位核查且可重分发的对照图。'}
    result=[]
    for raw in read(STUDIO/'cameras.json'):
        c=CameraSpec.model_validate(raw)
        if c.asset_id and c.asset_id not in records:
            unavailable[c.id]=c.name+'：缺可配准的外形或米制尺寸，尚未建模。'
        else:
            result.append(c);unavailable.pop(c.id,None)
    return result,unavailable


def routes():
    result=[]
    for r in read(STUDIO/'routes.json'):
        path=confined(STUDIO/'survey',identifier(r['source'])+'.json')
        points=read(path) if path.is_file() else []
        if r.get('reverse'):points.reverse()
        # Anchors are on the treads. Only Navigation can sample between them
        # against the real surface: linear height interpolation invents floating steps.
        result.append(Route(id=r['id'],name=r['name'],points=points,reason=None if points else r['blocked']))
    return result


def route_checks(manifest):
    with tempfile.NamedTemporaryFile(dir=BUILD,suffix='.json') as f:
        f.write(manifest.model_dump_json().encode());f.flush()
        output=subprocess.check_output(['node','tools/routes.mjs',f.name],cwd=ROOT/'web',text=True)
    return json.loads(output)


def assemble_manifest(data,refs,records):
    views,unavailable=cameras(records)
    assets=[]
    for key,(a,e) in data.items():
        row=coverage(a,e)
        assets.append({k:row[k] for k in ['id','name','kind','campus','status']}|{'count':len(row['built']),
                      'missing':[x[:105] for x in row['missing'][:3]],'claim_ids':a.claim_ids})
    media=[dict(id=c.id,view_id=c.id,title=c.name,file=SHOTS[c.id],attribution='本版中性日景 · 模型渲染',url=None,kind='render') for c in views if c.id in SHOTS]
    for c in views:
        if not c.photo_id:continue
        ref=refs[c.photo_id]
        if ref.redistribution!='allowed' or ref.media_type!='image/jpeg':raise Failure('UNLICENSED_MEDIA',ref.id)
        media.append(dict(id=ref.id,view_id=c.id,title=ref.title,file=ref.id+'.jpg',attribution=f'© {ref.author} · {ref.license}',url=refs[ref.id+'-page'].url,kind='reference'))
    public=CampusManifest(schema_version=1,frame=read(STUDIO/'project.json')['frame'],assets=assets,views=[public_camera(c) for c in views],
           unavailable=unavailable,map=map_data(refs),routes=routes(),navigation={'surfaces':[s for rec in records.values() for s in rec['surfaces']]},
           media=media,notice=NOTICE,attribution=CREDIT)
    checks=route_checks(public)
    for r in public.routes:
        if not r.reason and checks[r.id]:r.reason=checks[r.id]
    return public,[c.model_dump(mode='json') for c in views]
