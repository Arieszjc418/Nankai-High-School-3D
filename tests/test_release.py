from pathlib import Path
import tempfile
import pytest
from campus_studio.core import BUILD, Failure, atomic
from campus_studio.release import REQUIRED, STAMP, publish, checksums


def candidate(parent, key, accepted):
    stage = parent / 'candidates' / key
    for name in REQUIRED:
        atomic(stage / name, b'content-specific-to-' + key.encode())
    atomic(stage / STAMP, {'publisher':'campus-studio','input_digest':key,'pass':accepted,
                           'files':checksums(stage),'acceptance':{'visual':'signed' if accepted else None}})
    return stage


def test_reject_unreviewed_without_switch_or_overwrite():
    with tempfile.TemporaryDirectory(dir=BUILD) as path:
        base=Path(path); a,b='a'*64,'b'*64
        stage=candidate(base,a,True); passed=publish(base,stage,a)
        entry=base/'current'
        assert entry.readlink()==Path('versions')/a and entry.resolve()==passed
        unreviewed=candidate(base,b,False)
        with pytest.raises(Failure,match='UNAPPROVED_VERSION'):
            publish(base,unreviewed,b)
        assert entry.resolve()==passed and unreviewed.exists()
        replacement=candidate(base,a,True)
        atomic(replacement/'coverage.json',b'tampering')
        publish(base,replacement,a)
        assert (entry/'coverage.json').read_bytes() == b'content-specific-to-'+a.encode()
        new=candidate(base,b,True)
        atomic(new/'Nankai-Campus.html',b'tampering')
        with pytest.raises(Failure,match='UNAPPROVED_VERSION'):publish(base,new,b)
        assert entry.resolve()==passed
        published=publish(base,candidate(base,b,True),b)
        assert entry.resolve()==published and passed.exists()


@pytest.mark.parametrize('kind',['directory','symlink'])
def test_foreign_current_is_not_removed(kind):
    with tempfile.TemporaryDirectory(dir=BUILD) as path:
        base=Path(path); key='c'*64; entry=base/'current'
        if kind=='directory':entry.mkdir()
        else:entry.symlink_to('not-a-release')
        stage=candidate(base,key,True)
        with pytest.raises(Failure,match='PUBLISH_CONFLICT'):publish(base,stage,key)
        assert stage.exists()
        assert entry.is_dir() if kind=='directory' else entry.readlink()==Path('not-a-release')
