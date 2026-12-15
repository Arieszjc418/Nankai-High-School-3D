from datetime import date
from .core import STUDIO, BUILD, Failure, ToolResult, atomic, confined, digest, identifier, read, sha
from .models import AssetSpec, Evidence, MaterialSpec
from .sources import index, source_path


def load(asset_id):
    name = identifier(asset_id) + '.json'
    return (AssetSpec.model_validate(read(confined(STUDIO / 'assets', name))),
            Evidence.model_validate(read(confined(STUDIO / 'evidence', name))))


def materials():
    return {p.stem: MaterialSpec.model_validate(read(p)) for p in sorted((STUDIO / 'materials').glob('*.json'))}


def check_source(s, project, *, interpretation=False):
    if s.campus_identity != project['campus_identity']:
        raise Failure('WRONG_CAMPUS', s.id)
    limit = min(s.accessed_at, date.fromisoformat(project['observations_through']))
    if any(d and d > limit for d in [s.captured_at, s.published_at]) or (s.captured_at and s.published_at and s.captured_at > s.published_at):
        raise Failure('CONFLICTING_DATE', s.id)
    if interpretation and s.id in project['interpretation']['sources'] and s.kind == 'lead' and s.local_origin:
        return
    if s.kind == 'lead' or s.media_type == 'application/zip':
        raise Failure('UNRESOLVED_EVIDENCE', s.id)


def validate(asset, evidence, refs, mats, project):
    def require(condition, detail):
        if not condition:
            raise Failure('UNRESOLVED_EVIDENCE', f'{asset.id}/{detail}')
    claims = {}
    contested = {c.field for c in evidence.claims if c.status == 'conflicting'}
    permitted = set(project.get('interpretation', {}).get('sources', []))
    observed = {c.field for c in evidence.claims if c.status == 'accepted'}
    require(evidence.asset_id == asset.id, 'identity')
    for c in evidence.claims:
        require(c.asset_id == asset.id and c.claim_id not in claims, c.claim_id)
        require(all(i in refs for i in c.source_ids), c.claim_id + ': source')
        if c.status in ('unknown','conflicting'):
            continue
        require(c.field not in contested, c.field)
        sources = [refs[i] for i in c.source_ids]
        if c.status == 'inferred':
            require(c.field.startswith(('geometry.fx-', 'finish.' + asset.id + '-fx-')) and c.field not in observed, c.field)
            require(any(s.id in permitted and s.kind == 'lead' and s.local_origin for s in sources), c.field)
            for s in sources:
                check_source(s, project, interpretation=True)
            claims[c.claim_id] = c
            continue
        for s in sources:
            check_source(s, project)
        require(any(s.kind in ('photo','document') and s.transport_authenticated is not False for s in sources), c.field)
        if c.field.startswith(('geometry.', 'finish.')):
            require(any(s.kind == 'photo' or (s.kind == 'document' and c.method == 'documented') for s in sources), c.field)
        claims[c.claim_id] = c
    require(set(asset.claim_ids) <= claims.keys(), 'claims')
    ids = set()
    approved = set(asset.claim_ids)
    for part in asset.components:
        require(part.id not in ids and set(part.claim_ids) <= approved, part.id)
        ids.add(part.id)
        by_field = {claims[i].field: claims[i] for i in part.claim_ids}
        geo = by_field.get('geometry.' + part.id)
        expected = part.model_dump(mode='json', include={'position','rotation','shape','geometry','role','material_id'})
        if geo and geo.status == 'inferred':
            expected = {'sha256': digest(expected)}
        require(geo and geo.unit == 'm,rad' and geo.value == expected, part.id + ': metric geometry')
        if part.role == 'visual':
            mat = mats.get(part.material_id)
            finish = by_field.get('finish.' + part.material_id)
            require(mat and mat.id == part.material_id and finish and finish.claim_id in mat.claim_ids and
                    finish.value == list(mat.base_color) and finish.unit == 'sRGB', part.id + ': material')
            require(geo.status == 'inferred' or finish.status == 'accepted', part.id + ': observed finish')
            if mat.design_source:
                require(mat.design_source == mat.albedo, 'design colour mismatch')
            for image in filter(None, (mat.albedo, mat.normal, mat.orm)):
                ref = refs.get(image)
                require(ref and ref.redistribution == 'allowed'
                        and ref.license not in ('unknown','未声明','未知'), 'texture license')
                if image not in finish.source_ids or image == mat.design_source:
                    # Do not append generated normal/ORM data to an observational claim.
                    require(mat.design_source and ref.kind == 'document' and ref.local_origin
                            and ref.publisher == '双院建筑图志 · 程序纹样'
                            and image == 'pattern-' + ref.sha256[:16], 'unregistered design')
    if asset.kind == 'equipment' and 'basketball-support' in asset.id and ids:
        require(asset.contacts and any('court' in c.support_id for c in asset.contacts), '承托关系')
    for contact in asset.contacts:
        require(contact.part_id.split('/')[-1] in ids, 'contact part')
    return claims


def coverage(asset, evidence):
    parts = [p.id for p in asset.components if p.role == 'visual']
    inferred = {c.claim_id for c in evidence.claims if c.status == 'inferred'}
    additions = [p.id for p in asset.components if p.role == 'visual' and inferred.intersection(p.claim_ids)]
    conflicts = {c.field: c.source_ids for c in evidence.claims if c.status == 'conflicting'}
    unresolved = evidence.missing + [c.field for c in evidence.claims if c.status == 'unknown' and c.field not in evidence.missing]
    return {'id':asset.id,'name':asset.name,'campus':asset.campus,'kind':asset.kind,
            'status':('partial' if unresolved or conflicts or additions else 'complete') if parts else 'blocked',
            'built':parts,'inferred':additions,'missing':unresolved,'conflicts':conflicts,'next_source':evidence.next_source}


def catalog(check_files=True):
    project = read(STUDIO / 'project.json')
    refs, mats = index(), materials()
    inv = read(STUDIO / 'inventory.json')
    if not inv:
        raise Failure('EMPTY_INVENTORY')
    if check_files:
        verified = set()
        for s in refs.values():
            path = source_path(s)
            if not path.is_file():
                raise Failure('MISSING_SOURCE', s.id)
            if (path,s.sha256) not in verified and sha(path) != s.sha256:
                raise Failure('STALE_INPUT', s.id)
            verified.add((path,s.sha256))
    for sub in ('assets','evidence'):
        diff = set(inv) ^ {p.stem for p in (STUDIO / sub).glob('*.json')}
        if diff:
            raise Failure('INVENTORY_MISMATCH', sorted(diff))
    data = {}
    for key, (name, kind, *_) in inv.items():
        a, e = load(key)
        if (a.id, a.name, a.kind) != (key, name, kind):
            raise Failure('INVENTORY_MISMATCH', key)
        validate(a, e, refs, mats, project)
        data[key] = (a,e)
    return data, refs, mats


def coverage_report(data):
    rows = [coverage(*pair) for pair in data.values()]
    return {'schema_version':1, 'technical_pass':True, 'scope':'evidence',
            'coverage_complete':all(x['status']=='complete' for x in rows), 'assets':rows}


def evidence_check():
    data, refs, _ = catalog()
    report = coverage_report(data)
    atomic(BUILD / 'coverage.json', report)
    return ToolResult(passed=True, input_digest=digest(report), artifacts={'sources':len(refs),'inventory':len(data),
                      'visible':sum(bool(x['built']) for x in report['assets']), 'coverage_complete':report['coverage_complete'],
                      'coverage':'.build/coverage.json'})
