"""The one publisher. Assets, sign-off, embedded bytes and the version pointer are content-bound."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import tempfile
from .core import ROOT, BUILD, STUDIO, Failure, ToolResult, atomic, confined, digest, locked, read, sha
from .build import build_all, version
from .blender_runner import export_device, invoke
from .review import asset_review
from .evidence import catalog, coverage_report
from .manifest import CampusManifest
from .presentation import assemble_manifest, SHOTS
from .sources import source_path

OUT=ROOT/'outputs/rebuild'
STAGE=BUILD/'release'
GLB='Nankai-Campus.glb'
BLEND='Nankai-Campus.blend'
HTML='Nankai-Campus.html'
STAMP='build-manifest.json'
REQUIRED={BLEND,GLB,HTML,'coverage.json','evidence-report.html','Nankai-Plan.png','Nankai-Panorama.png'}


def project_digest():
    # Snapshots are checked against their hashes at both ends, not recopied for status requests.
    patterns=('studio/*.json','studio/*/*.json','studio/survey/*.geojson','studio/recipes/*.py','assets/authored/*.blend','assets/fonts/*',
              'src/campus_studio/*.py','blender/*.py','blender/nankai_studio/*.py','blender/nankai_studio/*.toml',
              'pyproject.toml','uv.lock','web/*.json','web/src/*','web/tools/*.mjs','web/tests/*.ts',
              'web/playwright.config.ts','.omp/skills/blender-*/scripts/*.py')
    files={str(p.relative_to(ROOT)):sha(p) for pattern in patterns for p in ROOT.glob(pattern) if p.is_file()}
    return digest({'schema':1,'files':files,'blender':version(),'cycles':export_device()})


def checksums(folder):
    files={}
    for p in folder.iterdir():
        if not p.is_file() or p.is_symlink():raise Failure('INVALID_PATH',p.name)
        if p.name!=STAMP:files[p.name]=sha(p)
    if not REQUIRED<=files.keys():raise Failure('INCOMPLETE_ARTIFACTS',sorted(REQUIRED-files.keys()))
    return files


def check_version(folder,key):
    stamp=read(folder/STAMP)
    if (stamp.get('publisher')!='campus-studio' or stamp.get('input_digest')!=key or stamp.get('pass') is not True
        or stamp.get('files')!=checksums(folder) or not stamp.get('acceptance',{}).get('visual')):
        raise Failure('UNAPPROVED_VERSION',key)
    return stamp


def publish(base,folder,key):
    if not re.fullmatch('[0-9a-f]{64}',key):raise Failure('INVALID_ID',key)
    dest=base/'versions'/key
    if dest.is_symlink() or (base/'versions').is_symlink():raise Failure('INVALID_PATH',dest)
    current=base/'current'
    if current.is_symlink():
        target=os.readlink(current)
        if not re.fullmatch('versions/[a-f0-9]{64}',target):raise Failure('PUBLISH_CONFLICT',target)
        check_version(confined(base/'versions',base/target),Path(target).name)
    elif current.exists():raise Failure('PUBLISH_CONFLICT',current)
    if dest.exists():check_version(dest,key)
    else:
        check_version(folder,key)
        dest.parent.mkdir(parents=True,exist_ok=True)
        folder.rename(dest)
    with tempfile.TemporaryDirectory(dir=base) as tmp:
        pointer=Path(tmp)/'current'
        pointer.symlink_to('versions/'+key)
        os.replace(pointer,current)
    return dest


def public_data(glb):
    # Inspect only the JSON metadata. Mesh decoding belongs to the standard importers.
    with glb.open('rb') as f:
        magic,version_num,total,n,tag=struct.unpack('<4sIII4s',f.read(20))
        if (magic,version_num,total,tag)!=(b'glTF',2,glb.stat().st_size,b'JSON') or n>total-20:
            raise Failure('INVALID_GLB')
        doc=json.loads(f.read(n))
    roots=[o for o in doc['nodes'] if 'campus_manifest' in o.get('extras',{})]
    if len(roots)!=1 or roots[0]['name']!='CampusRoot':raise Failure('INVALID_ROOT')
    for section in ('buffers','images'):
        if any('uri' in b for b in doc.get(section,[])):raise Failure('EXTERNAL_RESOURCE',section)
    manifest=CampusManifest.model_validate_json(roots[0]['extras']['campus_manifest'])
    return manifest,doc


def audit_payload(folder,expected,data,refs):
    m,doc=public_data(folder/GLB)
    if m!=expected:raise Failure('STALE_INPUT','camera / map / route / asset metadata')
    visible={(k,p.id):p.claim_ids for k,(a,_) in data.items() for p in a.components if p.role=='visual'}
    for node in doc['nodes']:
        if 'mesh' not in node:continue
        x=node.get('extras',{})
        k=(x.get('asset_id'),x.get('component_id'))
        if x.get('role')!='visual' or k not in visible or visible.pop(k)!=x.get('claim_ids'):
            raise Failure('UNAPPROVED_COMPONENT',k)
    if visible:raise Failure('MISSING_COMPONENTS',list(visible)[:3])
    html=(folder/HTML).read_bytes()
    for name in [str(ROOT).encode(),b'file:///',b'studio/references/raw/',b'/tmp/nk-campus-']:
        if name in html or name in m.model_dump_json().encode():raise Failure('PRIVATE_METADATA',name)
    def embedded(key,path):
        token=f'<script id="{key}" type="'.encode()
        if html.count(token)!=1:raise Failure('MISSING_EMBED',key)
        start=html.index(b'>',html.index(token))+1
        end=html.index(b'</script>',start)
        content=base64.b64decode(memoryview(html)[start:end],validate=True)
        if hashlib.sha256(content).hexdigest()!=sha(path):raise Failure('EMBED_MISMATCH',key)
    embedded('campus-glb',folder/GLB)
    for media in m.media:
        path=confined(folder,media.file)
        if media.kind=='reference':
            src=refs[media.id]
            if src.redistribution!='allowed' or src.sha256!=sha(path):raise Failure('UNLICENSED_MEDIA',src.id)
        embedded('media-'+media.id,path)
    report=read(folder/'coverage.json')
    if report['assets']!=coverage_report(data)['assets']:raise Failure('COVERAGE_MISMATCH')
    if set(checksums(folder))!=REQUIRED|{x.file for x in m.media}:raise Failure('UNAPPROVED_FILE')
    return m


def command(args,env=None):
    proc=subprocess.run(args,cwd=ROOT,capture_output=True,text=True,env=env)
    if proc.returncode:raise Failure('CHECK_FAILED',' '.join(map(str,args))+'\n'+proc.stdout[-3200:]+proc.stderr[-1400:])
    return proc.stdout


def verify_scene(folder,data,refs,records,expected):
    manifest=audit_payload(folder,expected,data,refs)
    reports=BUILD/'reviews'/'delivery'/folder.name;reports.mkdir(parents=True,exist_ok=True)
    gltf=json.loads(command(['node','web/tools/validate.mjs',str(folder/GLB)]))
    atomic(reports/'gltf.json',gltf)
    issues=gltf['issues']
    if issues['numErrors'] or issues['numWarnings']:
        raise Failure('GLTF_VALIDATION', [m for m in issues['messages'] if m['severity']<2][:6])
    contacts=[c for rec in records.values() for c in rec['contacts']]
    imported=invoke('roundtrip',blend=str(folder/BLEND),glb=str(folder/GLB),contacts=contacts)
    atomic(reports/'import.json',imported.model_dump(mode='json',by_alias=True))
    result=imported.require()
    log=command(['npm','--prefix','web','run','test:browser','--','tests/campus.spec.ts'],
            env={**os.environ,'CAMPUS_DELIVERY_DIR':str(folder.resolve())})
    atomic(reports/'playwright.log',log.encode())
    metrics={p.stem:read(p) for p in (BUILD/'reviews/browser').glob('*.json')}
    return {'glb_sha256':sha(folder/GLB),'embedded_identical':True,'gltf_errors':issues['numErrors'],'gltf_warnings':issues['numWarnings'],
            'components':result['components'],'max_gap_m':result['max_gap_m'],'support_samples':len(result['contacts']['samples']),
            'routes':{r.id:r.reason for r in manifest.routes},'views':len(manifest.views),'offline':True,'performance':metrics}


def verify_delivery(path):
    folder=confined(ROOT,Path(path))
    if folder.parent not in (OUT/'versions',STAGE):raise Failure('INVALID_PATH',folder)
    key=project_digest()
    if folder.name!=key:raise Failure('STALE_INPUT',folder.name)
    if folder.parent==OUT/'versions':check_version(folder,key)
    data,refs,mats=catalog();records=build_all(data,refs,mats)
    expected,_=assemble_manifest(data,refs,records)
    return ToolResult(passed=True,input_digest=key,artifacts=verify_scene(folder,data,refs,records,expected))


def _render(folder, manifest, cameras, records, refs):
    from .plates import annotate
    groups = {k: {'folder': r['folder'], 'campus': r['campus']} for k, r in records.items()}
    invoke('export', folder=str(folder), records=groups, manifest=manifest.model_dump(mode='json'),
           cameras=cameras, shots=SHOTS).require()
    for cam in cameras:
        if cam['id'] in ('plan', 'campus'):
            annotate(folder / SHOTS[cam['id']], cam, manifest, records)
    for media in manifest.media:
        if media.kind == 'reference':
            shutil.copyfile(source_path(refs[media.id]), confined(folder, media.file))


def _bundle(folder):
    command(['npm', '--prefix', 'web', 'run', 'build', '--', '--input', str(folder / GLB),
             '--out', str(folder / HTML)])


def preview():
    """Reconstruct from distributable inputs only. Never create a release stamp or switch current."""
    with locked('preview'):
        data, refs, mats = catalog(check_files=False)
        # The map is loaded directly; material and photo permissions are checked
        # by validate() and assemble_manifest(), respectively.
        if refs['osm-map'].redistribution != 'allowed':
            raise Failure('UNLICENSED_MEDIA', 'osm-map')
        for ref in refs.values():
            if ref.redistribution != 'allowed':
                continue
            path = source_path(ref)
            if not path.is_file():
                raise Failure('MISSING_SOURCE', ref.id)
            if sha(path) != ref.sha256:
                raise Failure('STALE_INPUT', ref.id)
        records = build_all(data, refs, mats)
        manifest, cameras = assemble_manifest(data, refs, records)
        folder = confined(BUILD, 'preview')
        folder.mkdir(exist_ok=True)
        _render(folder, manifest, cameras, records, refs)
        _bundle(folder)
        return ToolResult(artifacts={'mode': 'preview', 'entry': str((folder / HTML).relative_to(ROOT)),
                                     'assets': len(records), 'views': len(cameras)})


def release(expected_digest=None):
    from .report import create_report, validate_visual
    with locked('release'):
        key=project_digest()
        if expected_digest is not None and key!=expected_digest:raise Failure('STALE_INPUT',key)
        stage=confined(STAGE,key)
        dest=confined(OUT/'versions',key)
        data,refs,mats=catalog()
        if not dest.exists():
            records=build_all(data,refs,mats)
            reviews={a:asset_review(a,records).require() for a in records}
            signed=validate_visual(reviews)
            manifest,cameras=assemble_manifest(data,refs,records)
            stage.mkdir(parents=True,exist_ok=True)
            cache=BUILD/'reviews'/'delivery'/key
            cache.mkdir(parents=True,exist_ok=True)
            # A failed web acceptance can be resumed without re-rendering the campus.
            render_stamp=cache/'render.json'
            if render_stamp.exists():
                for name,checksum in read(render_stamp).items():
                    if sha(confined(stage,name))!=checksum:raise Failure('STALE_INPUT',name)
            else:
                if any(stage.iterdir()):raise Failure('PUBLISH_CONFLICT',stage)
                _render(stage, manifest, cameras, records, refs)
                atomic(render_stamp,{p.name:sha(p) for p in stage.iterdir()})
            create_report(stage,data,refs,manifest,reviews,signed)
            _bundle(stage)
            acceptance=verify_scene(stage,data,refs,records,manifest)
            acceptance['visual']=digest(signed)
            acceptance['blender_panel']='not_verified_background_only'
            if project_digest()!=key:raise Failure('STALE_INPUT',key)
            catalog()
            atomic(stage/STAMP,{'publisher':'campus-studio','schema_version':1,'input_digest':key,'pass':True,'files':checksums(stage),
                'assets':{k:r['digest'] for k,r in records.items()},'acceptance':acceptance})
        final=publish(OUT,stage,key)
        return ToolResult(passed=True,input_digest=key,artifacts={'directory':str(final.relative_to(ROOT)),
                 'entry':str((OUT/'current'/HTML).relative_to(ROOT)),**read(final/STAMP)['acceptance']})
