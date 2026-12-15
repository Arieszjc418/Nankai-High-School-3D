"""Local-only review. Preserve raw skill outcomes beside the architectural decisions."""
from pathlib import Path
import json
import bpy
from mathutils import Vector
from . import builder, shots
from .interchange import skill
from .supports import check_supports
from .jobs import assemble


def batches(items,limit=300000):
    if sum(len(o.data.loop_triangles) for o in items)<=limit:
        yield items
        return
    # Sweep by world bounds, with a halo for inter-batch checks. Each potentially
    # touching pair must be present together in at least one batch.
    bounds={o:builder.bounds([o]) for o in items}
    pairs=set()
    for obj in sorted(items,key=lambda o:bounds[o][0][0]):
        group=[obj]
        lo,hi=bounds[obj]
        for other in items:
            if other==obj or (other,obj) in pairs:continue
            a,b=bounds[other]
            if all(b[i]>=lo[i]-.002 and a[i]<=hi[i]+.002 for i in range(3)):
                group.append(other);pairs.add((obj,other))
        yield group


def inspect(group,contacts,objects,kind):
    qa=skill('asset-qa','qa_check')
    items=builder.visuals(group)
    target_names=[o.name for o in items]
    for c in contacts:
        support=objects.get(c['support_id'])
        if support and support not in items:items.append(support)
    errors=[];warnings=[];skips=[];reports=[];disjoint=[]
    for batch in batches(items):
        result=qa.run(objects=[o.name for o in batch],profile='render')
        reports.append(result)
        skips.extend(result['skipped']);warnings.extend(result['warnings'])
        # The generic test assumes a single connected prop. Disjoint foundation
        # patches, painted linework and open measured elevations are independent
        # objects; keep these findings, and test every declared mount by BVH.
        for msg in result['errors']:
            if msg.startswith('floating/detached part') and kind not in ('equipment','stairs','bridge'):
                disjoint.append(msg)
            else:errors.append(msg)
        for name,stats in result['objects'].items():
            if stats['degenerate_faces'] or stats['zero_length_edges']:
                errors.append(name+': degenerate mesh')
    mounts=check_supports(contacts,objects)
    errors.extend(mounts['errors'])
    if disjoint:warnings.append(f'{len(disjoint)} isolated islands; review graphic offsets, individual patches and partial envelopes; not evidence of support')
    return {'errors':errors,'warnings':warnings,'skipped':skips,'support':mounts,'checks':reports,
            'raw_qa_pass':all(r['pass'] for r in reports),'disjoint':disjoint,'objects':target_names}


def review(p):
    out=Path(p['out']);out.mkdir(parents=True,exist_ok=True)
    groups=assemble(p['records'])
    group=next(g for g in groups if g['asset_id']==p['id'])
    objects={o.name:o for g in groups for o in g.all_objects}
    info=inspect(group,p['contacts'],objects,p['kind'])
    scene=bpy.context.scene;res=p['resolution']
    shots.setup(scene,res,res)
    frame=skill('camera-framing','camera_frame')
    views=skill('asset-qa','review_shots')
    names=info['objects']
    check=frame.run(objects=names,create='Review',activate=True,projection='ORTHO',azimuth=-48,elevation=30)
    info['framing']=check
    if not check['pass']:info['errors'].append('camera_frame '+str(check['failures']))
    (out/'geometry.json').write_text(json.dumps(info,ensure_ascii=False))
    if not info['errors'] and not info['skipped']:
        cam=scene.camera
        shots.render(scene,cam,out/'neutral.png',res,res)
        if p['kind'] in ('building','gate','stand','bridge','monument','interior'):
            directions=['top','front','back','left','right','three_quarter']
            views.run(objects=names,out=str(out/'sheet.png'),mode='material',res=res,views=directions)
            lo,hi=[Vector(x) for x in builder.bounds(builder.visuals(group))]
            target=(lo+hi)/2; span=max(hi.x-lo.x,hi.y-lo.y,hi.z-lo.z)
            cam.data.type='PERSP';cam.data.lens=38.;cam.data.clip_end=max(1000,span*6)
            cam.location=target+Vector((1.12*span,-.98*span,0))
            cam.location.z=lo.z+1.68
            cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
            shots.render(scene,cam,out/'street.png',res,res)
        for v in p.get('photos',[]):
            photo=shots.camera(scene,v)
            shots.render(scene,photo,out/('photo-'+v['id']+'.png'),res,round(res*v['height']/v['width']))
    return {'errors':info['errors'],'warnings':info['warnings'],'skipped':info['skipped'],'objects':len(names),
            'raw_qa_pass':info['raw_qa_pass'],'samples':len(info['support']['samples']), 'disjoint':len(info['disjoint'])}
