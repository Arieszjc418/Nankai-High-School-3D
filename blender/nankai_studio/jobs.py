from hashlib import sha256
from pathlib import Path
import importlib.util
import bpy
from . import builder,interchange,shots


def build(p):
    scene=builder.empty_scene()
    spec=p['spec'];folder=Path(p['folder']);aid=spec['id']
    group=builder.build_asset(spec,p['materials'],textures=p['textures'],authored=p['authored'])
    group['asset_id']=aid
    if spec['authoring']=='authored':
        from .addon import validate_native
        validate_native(group,p)
    allowed={c['id']:c for c in spec['components']}
    for o in group.all_objects:
        if o.type=='EMPTY':continue
        c=allowed.get(o.get('component_id'))
        if not c or o.get('asset_id')!=aid or o.get('role')!=c['role'] or list(o.get('claim_ids',[]))!=c['claim_ids']:
            raise ValueError('unregistered component: '+o.name)
    items=builder.visuals(group)
    if not items or len(items)!=sum(c['role']=='visual' for c in allowed.values()):raise ValueError('visual inventory mismatch')
    surfaces=builder.surfaces(group)
    summary={'objects':len(items),'triangles':sum(len(o.data.loop_triangles) for o in items),
             'bounds':builder.bounds(items),'surfaces':surfaces}
    interchange.export(folder/'asset.glb',[group],{'schema_version':1,'asset_id':aid,'navigation':{'surfaces':surfaces}})
    for o in list(group.all_objects):
        if o.parent and o.parent.name=='CampusRoot':o.parent=None
    # Keep cached collections independent; the release attaches its own single root.
    root=bpy.data.objects['CampusRoot']
    bpy.data.objects.remove(root,do_unlink=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(folder/'asset.blend'),compress=True,relative_remap=False)
    return summary


def assemble(records):
    builder.empty_scene()
    groups=[]
    for key,rec in records.items():
        groups.append(builder.append_collection(Path(rec['folder'])/'asset.blend',key,builder.campus_parent(rec['campus'])))
    # Independent libraries can pack the same normal/ORM tile dozens of times.
    # Merge identical packed bytes only within this disposable assembly.
    images={}
    for image in list(bpy.data.images):
        if image.source!='FILE' or not image.packed_file:
            continue
        key=sha256(image.packed_file.data).digest(),image.colorspace_settings.name,image.alpha_mode
        original=images.setdefault(key,image)
        if original!=image:
            image.user_remap(original)
            bpy.data.images.remove(image)
    bpy.context.view_layer.update()
    return groups


def export(p):
    groups=assemble(p['records']);scene=bpy.context.scene;out=Path(p['folder'])
    interchange.export(out/'Nankai-Campus.glb',groups,p['manifest'])
    shots.setup(scene,1800,1200,12)
    cams={v['id']:shots.camera(scene,v) for v in p['cameras']}
    scene.camera=cams['campus'];scene.render.filepath='//Nankai-Panorama.png'
    scene['scope']=p['manifest']['notice']
    bpy.context.view_layer.update()
    shots.save_scene(scene,out/'Nankai-Campus.blend')
    for v in p['cameras']:
        name=p['shots'].get(v['id'])
        if name:shots.render(scene,cams[v['id']],out/name,v['width'],v['height'])
    return {'groups':len(groups),'views':len(cams)}


def fixtures(request):
    folder=Path(request['folder']);result={}
    for case in request['cases']:
        if case not in ('contacts','materials','export','addon'):raise ValueError(case)
        path=Path(__file__).resolve().parents[1]/'tests'/('test_'+case+'.py')
        spec=importlib.util.spec_from_file_location('test_'+case,path)
        test=importlib.util.module_from_spec(spec);spec.loader.exec_module(test)
        dest=folder/case;dest.mkdir(parents=True,exist_ok=True)
        result[case]=test.run(dest,request['resolution'])
        if result[case].get('errors') or result[case].get('skipped') or result[case].get('pass') is False:
            raise RuntimeError(str(result[case]))
    return result


def run(action,request):
    if action=='review':
        from .review import review
        return review(request)
    if action=='roundtrip':
        return interchange.roundtrip(Path(request['blend']),Path(request['glb']),request['contacts'])
    return {'build':build,'export':export,'fixtures':fixtures}[action](request)
