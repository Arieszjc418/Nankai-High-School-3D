from pathlib import Path
from .core import ROOT, STUDIO, BUILD, Failure, ToolResult, atomic, confined, digest, identifier, locked, read, sha
from .build import inputs, cache_asset, BLENDER, qualify
from .blender_runner import invoke
from .evidence import load


def review_key(records,photos):
    return digest({'geometry':{k:r['digest'] for k,r in records.items()},'photos':photos,
                   'code':[sha(p) for p in (Path(__file__),BLENDER/'review.py',BLENDER/'shots.py')],
                   'skills':[sha(p) for p in sorted((ROOT/'.omp/skills').glob('blender-*/scripts/*.py'))
                             if p.stem in ('qa_check','camera_frame','review_shots','check_export')]})


def neighborhood(key):
    records={}
    a,_=load(key)
    ids={key}|{c['support_id'].split('/')[0] for c in qualify(a)}
    for aid in sorted(ids):
        with locked(aid):
            d,p=inputs(aid,check_files=True)
            folder,_,_=cache_asset(aid,d,p)
            records[aid]={'folder':str(folder),'campus':p['spec']['campus'],'digest':d,'contacts':p['contacts'],'kind':p['spec']['kind']}
    return records


def asset_review(asset_id:str,records=None):
    identifier(asset_id)
    if records is None:records=neighborhood(asset_id)
    target=records[asset_id];contacts=target['contacts']
    keys={asset_id}|{c['support_id'].split('/')[0] for c in contacts}
    batch={k:{s:records[k][s] for s in ['digest','folder','campus']} for k in sorted(keys)}
    cameras=STUDIO/'cameras.json'
    photos=[c for c in read(cameras) if c.get('photo_id') and c.get('asset_id')==asset_id] if cameras.exists() else []
    d=review_key(batch,photos)
    with locked('audit-'+asset_id):
        out=confined(BUILD/'reviews',Path(asset_id)/d)
        report=out/'review.json'
        if report.exists():
            prior=ToolResult.model_validate(read(report))
            if prior.passed is True and all((out/n).exists() and sha(out/n)==h for n,h in prior.artifacts['files'].items()):return prior
            raise Failure('STALE_INPUT',out)
        probe=invoke('review',id=asset_id,out=str(out),records=batch,kind=target['kind'],contacts=contacts,photos=photos,resolution=512)
        if not probe.ok or not probe.passed or probe.skipped:return probe
        folder=Path(target['folder'])
        local=[c for c in contacts if c['support_id'].split('/')[0]==asset_id]
        imported=invoke('roundtrip',blend=str(folder/'asset.blend'),glb=str(folder/'asset.glb'),contacts=local)
        if not imported.ok or not imported.passed:return imported
        atomic(out/'import.json',imported.artifacts)
        if any(inputs(k)[0]!=v['digest'] for k,v in batch.items()):raise Failure('STALE_INPUT',asset_id)
        files={p.name:sha(p) for p in out.iterdir() if p.is_file()}
        if 'neutral.png' not in files or 'geometry.json' not in files:raise Failure('MISSING_REVIEW',asset_id)
        result=ToolResult(input_digest=target['digest'],passed=True,artifacts={'folder':str(out.relative_to(ROOT)),'files':files,
            'review_digest':d,'max_gap_m':imported.artifacts['max_gap_m'],'raw_qa_pass':probe.artifacts['raw_qa_pass'],
            'samples':probe.artifacts['samples'],'detached_islands':probe.artifacts['disjoint']},warnings=probe.warnings)
        atomic(report,result.model_dump(mode='json',by_alias=True))
        return result
