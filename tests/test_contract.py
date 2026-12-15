import pytest
from campus_studio.core import Failure, ToolResult
from campus_studio.models import MaterialSpec, CameraSpec
from campus_studio.blender_runner import invoke
from campus_studio.manifest import CampusManifest
from campus_studio.survey import gltf


def test_skipped_check_and_isolation():
    for r in [ToolResult(ok=True),ToolResult(ok=True,passed=False),ToolResult(ok=True,passed=True,skipped=['floating'])]:
        with pytest.raises(Failure):r.require()
    with pytest.raises(Failure,match='INVALID_ACTION'):invoke('exec',code='not allowed')


def test_alpha_ownership():
    m=dict(id='finish',claim_ids=['verified'],surface='墙面',uv_m=[1,1],base_color=[.5,.6,.7],roughness=.8,approximation='展示',license='self')
    for update in [dict(use_alpha=True),dict(use_alpha=True,alpha=.5,albedo='photo'),dict(uv_m=[0,1]),dict(roughness=float('nan'))]:
        with pytest.raises(ValueError):MaterialSpec(**(m|update))


def test_public_manifest_closed():
    with pytest.raises(ValueError):CampusManifest.model_validate({'schema_version':1,'path':'/home'})
    with pytest.raises(ValueError):CameraSpec(id='view',name='view',position=[1,1,1],target=[0,0,0],width=5,height=5,rotation=[[1,0,0],[0,1,0],[0,0,1]])
