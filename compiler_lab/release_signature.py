"""Detached Ed25519 authentication of exact distribution bytes.

The trusted public key must be obtained independently of the distribution.
The caller must verify before extracting or executing the archive.
"""
from pathlib import Path
import hashlib
import argparse
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

DOMAIN = b'Prime release archive SHA256 v1\x00'


def _message(archive: Path) -> bytes:
    digest = hashlib.sha256()
    with archive.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return DOMAIN + digest.digest()


def sign_archive(archive: Path, private_key: Path, signature: Path, password: bytes | None = None) -> None:
    key = serialization.load_pem_private_key(private_key.read_bytes(), password=password)
    if not isinstance(key, Ed25519PrivateKey):
        raise ValueError('Expected Ed25519 private key')
    value = key.sign(_message(archive))
    with signature.open('xb') as stream:
        stream.write(value)


def verify_archive(archive: Path, trusted_public_key: Path, signature: Path) -> bool:
    try:
        key = serialization.load_pem_public_key(trusted_public_key.read_bytes())
        if not isinstance(key, Ed25519PublicKey):
            return False
        with signature.open('rb') as stream:
            value = stream.read(65)
        if len(value) != 64:
            return False
        key.verify(value, _message(archive))
        return True
    except (InvalidSignature, ValueError, TypeError, OSError):
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('trusted_public_key', type=Path)
    parser.add_argument('signature', type=Path)
    args = parser.parse_args()
    valid = verify_archive(args.archive, args.trusted_public_key, args.signature)
    print('VERIFIED' if valid else 'REJECTED')
    return 0 if valid else 1


if __name__ == '__main__':
    raise SystemExit(main())
