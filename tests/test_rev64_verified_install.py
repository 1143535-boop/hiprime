import zipfile
from pathlib import Path
import pytest
from compiler_lab.verified_install import install_signed
from compiler_lab.release_signature import sign_archive
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

@pytest.mark.parametrize('case', ['traversal','duplicate','symlink','invalid_zip','tampered','two_roots','conflict','archive_limit','member_limit','total_limit','count_limit'])
def test_rejected_archive(tmp_path, case, monkeypatch):
    key = Ed25519PrivateKey.generate()
    private, public, sig, archive = [tmp_path / n for n in ('private','public','sig','archive.zip')]
    private.write_bytes(key.private_bytes(s.Encoding.PEM,s.PrivateFormat.PKCS8,s.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(s.Encoding.PEM,s.PublicFormat.SubjectPublicKeyInfo))
    if case == 'invalid_zip':
        archive.write_bytes(b'not a zip')
    else:
        with zipfile.ZipFile(archive,'w') as z:
            z.writestr('release/prime.py','')
            if case == 'traversal': z.writestr('release/../../escape','')
            if case == 'duplicate':
                with pytest.warns(UserWarning): z.writestr('release/prime.py','')
            if case == 'symlink':
                info = zipfile.ZipInfo('release/link'); info.create_system=3; info.external_attr=0o120777 << 16; z.writestr(info,'/etc/passwd')
            if case == 'two_roots': z.writestr('other/file','')
            if case == 'conflict': z.writestr('release/prime.py/child','')
            if case in ('member_limit','total_limit'): z.writestr('release/data','12345')
    from compiler_lab import verified_install as vi
    limits = {'archive_limit': ('MAX_ARCHIVE_BYTES', 1), 'member_limit': ('MAX_MEMBER_BYTES', 4), 'total_limit': ('MAX_EXTRACTED_BYTES', 4), 'count_limit': ('MAX_MEMBERS', 0)}
    if case in limits:
        monkeypatch.setattr(vi, *limits[case])
    sign_archive(archive,private,sig)
    if case == 'tampered': archive.write_bytes(b'changed')
    with pytest.raises((ValueError,zipfile.BadZipFile)):
        install_signed(archive,public,sig,tmp_path/'target',63)
    assert not (tmp_path/'target').exists()


def test_bounded_copy():
    from io import BytesIO
    from compiler_lab.verified_install import _copy_bounded
    dst = BytesIO()
    assert _copy_bounded(BytesIO(b'abc'), dst, 3) == 3
    assert dst.getvalue() == b'abc'
    with pytest.raises(ValueError, match='byte limit'):
        _copy_bounded(BytesIO(b'abcd'), BytesIO(), 3)


def test_persistent_revision_floor(tmp_path):
    from compiler_lab.verified_install import _revision_state
    state = tmp_path / 'revision.json'
    with _revision_state(state, 63) as (floor, persist):
        assert floor == 63
        persist(65)
    with _revision_state(state, 64) as (floor, persist):
        assert floor == 65
        persist(64)
    with _revision_state(state, 1) as (floor, _):
        assert floor == 65
    state.write_text('{"minimum_revision":true}')
    with pytest.raises(ValueError):
        with _revision_state(state, 1):
            pytest.fail('invalid state accepted')
