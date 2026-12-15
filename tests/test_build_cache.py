from pathlib import Path
from tempfile import TemporaryDirectory
import pytest
from campus_studio import build,core,evidence,sources,author,detail
from campus_studio.core import ROOT, BUILD, Failure, atomic, sha, read
from campus_studio.author import Assembly


@pytest.fixture
def isolated(monkeypatch):
    with TemporaryDirectory(dir=BUILD) as d:
        tmp=Path(d);studio=tmp/'studio';ref=studio/'references'
        for mod in (core,build,evidence,author,detail):
            monkeypatch.setattr(mod,'STUDIO',studio)
        for mod in (core,build):monkeypatch.setattr(mod,'BUILD',tmp/'cache')
        monkeypatch.setattr(sources,'REF',ref);monkeypatch.setattr(sources,'INDEX',ref/'index.json')
        atomic(studio/'project.json',dict(campus_identity='fixture',observations_through='2026-12-14'))
        src=ref/'raw/measurement.json';atomic(src,{'fixture':'triangular deck with known profile','vertices':[[0,0],[5,0],[0,3]]})
        atomic(ref/'index.json',{'schema_version':1,'sources':[dict(id='lab',local_origin='measurement.json',publisher='lab',captured_at=None,published_at=None,accessed_at='2026-12-14',kind='document',license='self',redistribution='allowed',campus_identity='fixture',sha256=sha(src),path=str(src.relative_to(ROOT)),title='fixture',media_type='application/json')]})
        for key in ['deck','neighbor','apart']:
            atomic(studio/f'assets/{key}.json',dict(id=key,name=key,campus='link',frame='E,N,H',kind='fixture',components=[],claim_ids=[],contacts=[],authoring='parametric'))
            atomic(studio/f'evidence/{key}.json',dict(asset_id=key,claims=[],missing=[],next_source='lab'))
        yield studio


def test_rebuild_does_not_promote_designs_to_measurements(isolated):
    project=read(isolated/'project.json')
    project['interpretation']={'sources':['prior-campus']}
    atomic(isolated/'project.json',project)
    refs=read(isolated/'references/index.json')
    datum=refs['sources'][0]
    datum['kind']='photo'
    refs['sources'].append(dict(datum, id='prior-campus',kind='lead'))
    atomic(isolated/'references/index.json',refs)
    initial=Assembly('deck')
    mat=initial.material('masonry','masonry','#8a6942',['lab'],'face')
    initial.basis(['lab'],'west wall','height only')
    initial.box('wall',mat,(4,.25,3),(0,0,0))
    initial.save()
    def restore():
        d=detail.Detail('deck','inferred cornice')
        d.block(mat,(0,0,3),(4.2,.4,.1))
        d.save()
        return evidence.load('deck')
    asset,ledger=restore()
    assert evidence.coverage(asset,ledger)['inferred']==['fx-trim-masonry']
    assert restore()==(asset,ledger)
    assert ledger.claims[0].status=='accepted'
    refs=sources.index()
    with pytest.raises(Failure,match='UNRESOLVED_EVIDENCE'):
        evidence.validate(asset,ledger,refs,evidence.materials(),project|{'interpretation':{'sources':[]}})
    asset.components[-1].geometry['blocks'][0][2]=5
    with pytest.raises(Failure,match='metric geometry'):
        evidence.validate(asset,ledger,refs,evidence.materials(),project)

def test_dependency_neighborhood():
    rec={'deck':{'contacts':[]},'neighbor':{'contacts':[{'support_id':'deck/top'}]},'apart':{'contacts':[]}}
    assert build.affected('deck',rec)=={'deck','neighbor'}
    assert build.affected('apart',rec)=={'apart'}


def test_asset_cache(isolated):
    ref=read(isolated/'references/index.json')
    # A synthetic image is a laboratory datum only; it never enters the campus ledger.
    from PIL import Image
    photo=isolated/'references/raw/deck.png';Image.new('RGB',(5,3),'#d38937').save(photo)
    ref['sources'][0].update(path=str(photo.relative_to(ROOT)),sha256=sha(photo),kind='photo',media_type='image/png',local_origin='deck.png')
    atomic(isolated/'references/index.json',ref)
    def make(key,h):
        a=Assembly(key);mat=a.material('paint','paint','#d38937',['lab'],'face')
        a.basis(['lab'],'synthetic lab','exact')
        a.poly('top',mat,[(0,0),(5,0),(0,3)],height=h)
        a.poly('surface',None,[(0,0),(5,0),(0,3)],z=h,role='walkable')
        a.save()
    make('deck',.5);make('apart',.2)
    d=build.inputs('deck')[0];u=build.inputs('apart')[0]
    first=build.asset_build('deck',d).require()
    assert first['bounds']==[[0,0,0],[5,3,.5]] and first['triangles']==8
    atomic(isolated/'cameras.json',[{'id':'new'}])
    assert build.asset_build('deck',d).require()['cached']
    assert read((ROOT/first['blend']).with_name('info.json'))['surfaces'][0]['role']=='walkable'
    with core.locked('deck'),pytest.raises(Failure,match='ASSET_BUSY'):build.asset_build('deck')
    make('deck',.7)
    with pytest.raises(Failure,match='STALE_INPUT'):build.asset_build('deck',d)
    assert build.inputs('apart')[0]==u and build.inputs('deck')[0]!=d
    assert build.asset_build('deck').require()['bounds'][1][2]==pytest.approx(.7)
    make('deck',.5);file=ROOT/first['glb'];file.write_bytes(b'corrupted')
    with pytest.raises(Failure,match='STALE_INPUT'):build.asset_build('deck')
    assert file.read_bytes()==b'corrupted'
