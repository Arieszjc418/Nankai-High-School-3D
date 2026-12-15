from copy import deepcopy
import numpy as np
import pytest
from campus_studio import survey as s
from campus_studio.core import Failure, read


def record(p=3.9):
    return dict(scale=dict(p0_px=[7,14],p1_px=[7+20*p,14],distance_m=20),tolerance_m=.4,
                controls=[{'node':i,'px':[270+x*p,500-y*p],'en':[x,y],'set':'fit' if i<4 else 'holdout'}
                          for i,(x,y) in enumerate([(0,0),(105,0),(100,52),(-12,85),(12,43),(126,72)])])


def test_scales():
    for ppm in (3.9,4.8):
        solution=s.fit_registration(record(ppm))
        assert solution['ppm']==ppm
        observed=s.project_points(solution['transform'],[[7,14],[7+20*ppm,14]])
        assert np.linalg.norm(observed[1]-observed[0])==pytest.approx(20)
        np.testing.assert_allclose(s.project_points(solution['inverse'],observed),[[7,14],[7+20*ppm,14]],atol=1e-6)
    mixed=record();mixed['scale']=record(4.8)['scale']
    with pytest.raises(Failure,match='RESIDUAL_EXCEEDS'):s.fit_registration(mixed)


def test_degenerate():
    for distance in [0,-3,20]:
        with pytest.raises(Failure,match='INVALID_SCALE'):s.calibrate_scale([0,0],[0,0] if distance==20 else [3,4],distance)
    for bad,match in [('crop','MISSING_CROP'),('line','DEGENERATE'),('mirror','MIRRORED'),('fit','INSUFFICIENT')]:
        r=record()
        if bad=='crop':r['coordinates']='display'
        for c in r['controls']:
            if bad=='line':c['px'][0]=0
            if bad=='mirror':c['px'][0]*=-1
            if bad=='fit':c['set']='fit'
        with pytest.raises(Failure,match=match):s.fit_registration(r)


def test_frame():
    assert s.enh(117.1661091,39.1304601)==[0,0,0]
    assert s.gltf((10,0,0))==[10,0,0] and s.gltf((0,10,0))==[0,0,-10]
    assert s.blender(s.gltf([17,14,4]))==[17,14,4]


def test_bad_image_retains_transform(tmp_path,monkeypatch):
    path=tmp_path/'north.json';path.write_text('accepted'); bad=tmp_path/'input.png'
    monkeypatch.setattr(s,'DIR',tmp_path);monkeypatch.setattr(s,'source_path',lambda _:bad)
    monkeypatch.setattr(s,'osm_data',lambda _ : ({},{}))
    for error in ['MISSING_SOURCE','INVALID_IMAGE']:
        with pytest.raises(Failure,match=error):s.fit_image('north',record(),{'north':None})
        assert path.read_text()=='accepted'
        bad.write_bytes(b'not an image')
