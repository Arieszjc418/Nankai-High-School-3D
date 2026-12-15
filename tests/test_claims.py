from datetime import date
import pytest
from campus_studio.core import Failure
from campus_studio.models import Claim, SourceRecord, AssetSpec, Evidence, ComponentSpec
from campus_studio.evidence import validate, coverage

project={'campus_identity':'本部','observations_through':'2026-12-14'}
ref=SourceRecord(id='main',local_origin='raw',publisher='school',captured_at=None,published_at=None,accessed_at='2026-12-14',campus_identity='本部',license='unknown',redistribution='unknown',kind='photo',title='gate',path='raw',sha256='0'*64,media_type='image/jpeg')
raw=dict(asset_id='gate',claim_id='gate-name',field='name',value='东门',unit=None,source_ids=['main'],locator='全图',method='observed',status='accepted',uncertainty='只有名称')
asset=AssetSpec(id='gate',name='东门',campus='north',kind='gate',claim_ids=['gate-name'],frame='E,N,H',components=[],contacts=[],authoring='parametric')
e=Evidence(asset_id='gate',claims=[Claim(**raw)],missing=['高度'],next_source='图纸')


def test_name_not_height():
    assert coverage(asset,e)['status']=='blocked'
    part=ComponentSpec(id='tower',role='visual',shape='box',geometry={'height':5},position=[0]*3,rotation=[0]*3,material_id='red',claim_ids=['gate-name'])
    with pytest.raises(Failure,match='metric geometry'):
        validate(asset.model_copy(update={'components':[part]}),e,{'main':ref},{},project)
    for changes in [dict(value=5),dict(value=float('inf'),unit='m'),dict(status='unknown'),dict(method='generated'),dict(extra='no')]:
        with pytest.raises(ValueError): Claim(**(raw|changes))


@pytest.mark.parametrize('mod',[dict(campus_identity='生态城'),dict(published_at=date(2027,1,1)),dict(kind='lead'),dict(kind='map')])
def test_scope(mod):
    with pytest.raises(Failure):validate(asset,e,{'main':ref.model_copy(update=mod)},{},project)
    with pytest.raises(Failure):validate(asset,e,{},{},project)


def test_conflict():
    conflict=Claim(**(raw|dict(value=None,status='conflicting',claim_id='alt')))
    with pytest.raises(Failure):validate(asset,e.model_copy(update={'claims':[*e.claims,conflict]}),{'main':ref},{},project)
