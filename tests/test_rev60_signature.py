from pathlib import Path
import pytest
from cryptography.hazmat.primitives import serialization as s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from compiler_lab.release_signature import sign_archive, verify_archive


def keys(root, name):
    key = Ed25519PrivateKey.generate()
    private, public = root / (name+'.private'), root / (name+'.public')
    private.write_bytes(key.private_bytes(s.Encoding.PEM, s.PrivateFormat.PKCS8, s.NoEncryption()))
    public.write_bytes(key.public_key().public_bytes(s.Encoding.PEM, s.PublicFormat.SubjectPublicKeyInfo))
    return private, public


@pytest.mark.parametrize('case', ['valid','archive','signature','wrong_key','missing','malformed_key','oversized'])
def test_signature(tmp_path, case):
    private, public = keys(tmp_path, 'issuer')
    archive, signature = tmp_path/'release.zip', tmp_path/'release.sig'
    archive.write_bytes(b'original release bytes')
    sign_archive(archive, private, signature)
    if case == 'archive': archive.write_bytes(b'changed release bytes')
    if case == 'signature': signature.write_bytes(bytes(64))
    if case == 'wrong_key': _, public = keys(tmp_path, 'other')
    if case == 'missing': signature.unlink()
    if case == 'malformed_key': public.write_bytes(b'invalid')
    if case == 'oversized': signature.write_bytes(signature.read_bytes()+b'x')
    assert verify_archive(archive, public, signature) == (case == 'valid')
