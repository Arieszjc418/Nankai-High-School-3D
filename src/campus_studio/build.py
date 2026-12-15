from functools import lru_cache
from pathlib import Path
import subprocess
import tempfile
from .core import ROOT, STUDIO, BUILD, Failure, ToolResult, atomic, confined, digest, identifier, locked, read, sha
from .evidence import load, materials, validate
from .sources import index, source_path
from .blender_runner import invoke

BLENDER=ROOT/'blender/nankai_studio'
AUTHORED=ROOT/'assets/authored'


@lru_cache
def version():
    return subprocess.check_output(['blender','--version'],text=True).splitlines()[0]


def generation_key():
    return digest({s:sha(BLENDER/(s+'.py')) for s in ('components','materials','builder','interchange','jobs','supports')})


def qualify(a):
    result=[]
    for contact in a.contacts:
        c=contact.model_dump(mode='json')
        for name in ['part_id','support_id']:
            if '/' not in c[name]:c[name]=a.id+'/'+c[name]
        result.append(c)
    return result


def inputs(asset_id,*,refs=None,mats=None,check_files=False,draft=None):
    a,e=load(asset_id)
    if draft is not None:a=draft
    if asset_id!=a.id:raise Failure('INVALID_ID',asset_id)
    if not any(p.role=='visual' for p in a.components):
        raise Failure('UNRESOLVED_EVIDENCE',asset_id+' · '+'; '.join(e.missing[:2]))
    refs=refs if refs is not None else index()
    mats=mats if mats is not None else materials()
    validate(a,e,refs,mats,read(STUDIO/'project.json'))
    material_ids={p.material_id for p in a.components if p.role=='visual'}
    used={k:mats[k] for k in sorted(material_ids)}
    images={s for m in used.values() for s in (m.albedo,m.normal,m.orm) if s}
    sources=sorted({sid for c in e.claims if c.status in ('accepted','inferred') for sid in c.source_ids} | images)
    if check_files:
        for i in sources:
            file=source_path(refs[i])
            if not file.is_file():raise Failure('MISSING_SOURCE',i)
            if sha(file)!=refs[i].sha256:raise Failure('STALE_INPUT',i)
    authored=confined(AUTHORED,a.id+'.blend') if a.authoring=='authored' else None
    payload={'spec':a.model_dump(mode='json'),'materials':{k:m.model_dump(mode='json') for k,m in used.items()},
             'textures':{i:str(source_path(refs[i])) for i in images},'authored':str(authored) if authored else None,
             'contacts':qualify(a)}
    key=digest({'asset':payload['spec'],'evidence':e.model_dump(mode='json'),'materials':payload['materials'],
                'sources':[refs[i].model_dump(mode='json') for i in sources],
                'native':[sha(authored),sha(BLENDER/'addon.py')] if authored else None,
                'generator':generation_key(),'blender':version()})
    return key,payload


def dependencies(asset_id,records):
    return sorted({c['support_id'].split('/')[0] for c in records[asset_id]['contacts']} - {asset_id})


def affected(asset_id,records):
    changed={asset_id}
    for k in records:
        if asset_id in dependencies(k,records):changed.add(k)
    return changed | set(dependencies(asset_id,records))


def read_cache(folder,key):
    path=folder/'cache.json'
    if not path.is_file():raise Failure('STALE_INPUT',path)
    stamp=read(path)
    if stamp.get('input_digest')!=key or set(stamp['files'])!={'asset.blend','asset.glb','info.json'}:
        raise Failure('STALE_INPUT',folder)
    for name,checksum in stamp['files'].items():
        if not (folder/name).is_file() or sha(folder/name)!=checksum:raise Failure('STALE_INPUT',folder/name)
    return read(folder/'info.json')


def cache_asset(asset_id,key,payload,*,expected_digest=None):
    if expected_digest is not None and key!=expected_digest:raise Failure('STALE_INPUT',asset_id)
    base=confined(BUILD/'assets',identifier(asset_id));folder=confined(base,key)
    base.mkdir(exist_ok=True,parents=True)
    if folder.exists():return folder,read_cache(folder,key),True
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        out=Path(tmp)/'asset';out.mkdir()
        data=invoke('build',folder=str(out),**payload).require()
        atomic(out/'info.json',data)
        stamp={'input_digest':key,'files':{p.name:sha(p) for p in out.iterdir()}}
        atomic(out/'cache.json',stamp)
        if inputs(asset_id)[0]!=key:raise Failure('STALE_INPUT',asset_id)
        out.rename(folder)
    return folder,read_cache(folder,key),False


def asset_build(asset_id:str,expected_digest:str|None=None):
    with locked(asset_id):
        key,payload=inputs(asset_id,check_files=True)
        path,info,cached=cache_asset(asset_id,key,payload,expected_digest=expected_digest)
        return ToolResult(passed=True,input_digest=key,artifacts={'asset_id':asset_id,'cached':cached,'blend':str((path/'asset.blend').relative_to(ROOT)),
             'glb':str((path/'asset.glb').relative_to(ROOT)), 'bounds':info['bounds'],'objects':info['objects'],'triangles':info['triangles']})


def build_all(data,refs,mats):
    records={}
    for key,(a,e) in data.items():
        if not any(c.role=='visual' for c in a.components):continue
        with locked(key):
            d,payload=inputs(key,refs=refs,mats=mats)
            folder,info,_=cache_asset(key,d,payload)
            records[key]={'folder':str(folder),'digest':d,'contacts':payload['contacts'],'campus':a.campus,'kind':a.kind,**info}
    if not records:raise Failure('UNRESOLVED_EVIDENCE','empty project')
    return records
