from io import BytesIO
from pathlib import Path
import pytest
from campus_studio import sources as s
from campus_studio.core import ROOT, Failure, confined
from campus_studio.models import SourceInput


@pytest.mark.parametrize('url',['file:///etc/passwd','http://localhost/','http://[::1]/','https://guest:x@example.org','https://169.254.169.254','http://224.1.1.1','http://0.0.0.0'])
def test_nonpublic(url):
    with pytest.raises(Failure,match='UNSAFE_URL'):
        s.check_url(url)


def test_limits(monkeypatch):
    monkeypatch.setattr(s,'LIMIT',16)
    with pytest.raises(Failure,match='SOURCE_TOO_LARGE'):
        s.transfer(BytesIO(b'1'*17), BytesIO())
    out=BytesIO()
    assert s.transfer(BytesIO(b'123'),out) == 'a665a45920422f9d417e4867efdc4fb8a04a1f3fff1fa07e998e86f7f7a27ae3'
    assert out.getvalue()==b'123'


def test_escape(tmp_path,monkeypatch):
    import campus_studio.core as core
    monkeypatch.setattr(core,'ROOT',tmp_path)
    sub=tmp_path/'allowed';sub.mkdir();(sub/'out').symlink_to(tmp_path)
    for name in ('out/secret','../secret','/etc/passwd'):
        with pytest.raises(Failure,match='INVALID_PATH'):
            confined(sub,name)


def test_archived_registration(tmp_path,monkeypatch):
    import campus_studio.core as core
    from campus_studio.core import atomic
    for mod in (core,s):monkeypatch.setattr(mod,'ROOT',tmp_path)
    monkeypatch.setattr(core,'BUILD',tmp_path/'.build');monkeypatch.setattr(s,'REF',tmp_path/'studio/references');monkeypatch.setattr(s,'INDEX',s.REF/'index.json')
    atomic(s.INDEX,{'schema_version':1,'sources':[]}); atomic(s.REF/'raw/test.json',{'version':5})
    monkeypatch.setattr(s,'LIMIT',4)  # Web transfer cap does not exclude a local archive.
    kw=dict(id='test',local_origin='studio/references/raw/test.json',kind='document',title='test',publisher='test',license='unknown',redistribution='unknown',campus_identity='test',captured_at=None,published_at=None)
    with pytest.raises(ValueError): SourceInput(**kw,sha256='a'*64)
    with pytest.raises(ValueError): SourceInput(**kw,url='https://example.org')
    result=s.reference_register(SourceInput(**kw));saved=s.index()['test']
    assert saved.media_type=='application/json' and saved.sha256==s.sha(s.REF/'raw/test.json')==result.input_digest
    with pytest.raises(Failure,match='STALE_INPUT'):s.reference_register(SourceInput(**kw))
