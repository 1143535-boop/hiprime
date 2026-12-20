"""Run from a trusted Prime checkout, not from the candidate archive."""
from pathlib import Path
import argparse
import json
import os
from contextlib import contextmanager
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

from .canon import verify_manifest, MANIFEST_EXCLUDE, _strict_object
from .release_signature import verify_archive


# Limits apply only to the opt-in signed distribution installer.
MAX_ARCHIVE_BYTES = 256 * 1024 * 1024
MAX_MEMBER_BYTES = 128 * 1024 * 1024
MAX_EXTRACTED_BYTES = 512 * 1024 * 1024
MAX_MEMBERS = 10000


def _copy_bounded(src, dst, limit: int) -> int:
    total = 0
    while True:
        chunk = src.read(min(1024 * 1024, limit - total + 1))
        if not chunk:
            return total
        total += len(chunk)
        if total > limit:
            raise ValueError('distribution byte limit exceeded')
        dst.write(chunk)


@contextmanager
def _revision_state(path: Path, minimum: int):
    import fcntl
    path = path.expanduser().absolute()
    lock = path.with_name(path.name + '.lock')
    with os.fdopen(os.open(lock, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600), 'r+b') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        if path.is_symlink():
            raise ValueError('revision state must not be a symlink')
        if path.exists():
            value = json.loads(path.read_text(), object_pairs_hook=_strict_object)
            if (type(value) is not dict or set(value) != {'minimum_revision'}
                    or type(value['minimum_revision']) is not int or value['minimum_revision'] < 1):
                raise ValueError('invalid revision state')
            minimum = max(minimum, value['minimum_revision'])
        def persist(revision):
            fd, name = tempfile.mkstemp(prefix='.prime-revision-', dir=path.parent)
            try:
                with os.fdopen(fd, 'w') as out:
                    json.dump({'minimum_revision': max(minimum, revision)}, out)
                    out.flush()
                    os.fsync(out.fileno())
                os.replace(name, path)
                directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            finally:
                if os.path.exists(name):
                    os.unlink(name)
        yield minimum, persist


def install_signed(archive: Path, public_key: Path, signature: Path,
                   prefix: Path, minimum_revision: int, *, revision_state: Path | None = None) -> Path:
    if type(minimum_revision) is not int or minimum_revision < 1:
        raise ValueError('positive trusted minimum revision required')
    if revision_state is not None:
        with _revision_state(revision_state, minimum_revision) as (floor, persist):
            return _install_signed(archive, public_key, signature, prefix, floor, persist)
    return _install_signed(archive, public_key, signature, prefix, minimum_revision, None)


def _install_signed(archive, public_key, signature, prefix, minimum_revision, persist):
    if type(minimum_revision) is not int or minimum_revision < 1:
        raise ValueError('positive trusted minimum revision required')
    with tempfile.TemporaryDirectory(prefix='prime-verified-') as tmp:
        work = Path(tmp)
        snapshot = work / 'release.zip'
        with archive.open('rb') as src, snapshot.open('xb') as dst:
            _copy_bounded(src, dst, MAX_ARCHIVE_BYTES)
        if not verify_archive(snapshot, public_key, signature):
            raise ValueError('release signature rejected')
        root = work / 'source'
        root.mkdir()
        with zipfile.ZipFile(snapshot) as z:
            entries = z.infolist()
            if len(entries) > MAX_MEMBERS:
                raise ValueError('distribution member limit exceeded')
            if any(i.file_size > MAX_MEMBER_BYTES for i in entries) or sum(i.file_size for i in entries) > MAX_EXTRACTED_BYTES:
                raise ValueError('distribution declared byte limit exceeded')
            seen = set()
            files = set()
            tops = set()
            for info in entries:
                name = info.orig_filename
                parts = name.rstrip('/').split('/')
                mode = stat.S_IFMT(info.external_attr >> 16)
                if (name != info.filename or '\\' in name or ':' in name
                        or any(ord(c) < 32 for c in name)
                        or any(p in ('', '.', '..') for p in parts)
                        or mode not in (0, stat.S_IFREG, stat.S_IFDIR)
                        or (mode == stat.S_IFDIR and not info.is_dir())
                        or (mode == stat.S_IFREG and info.is_dir())):
                    raise ValueError('invalid ZIP member: ' + repr(name))
                normalized = '/'.join(parts)
                if normalized in seen:
                    raise ValueError('duplicate ZIP member')
                seen.add(normalized)
                if not info.is_dir():
                    files.add(normalized)
                tops.add(parts[0])
                if len(parts) == 1 and not info.is_dir():
                    raise ValueError('expected one distribution directory')
            if len(tops) != 1:
                raise ValueError('expected one distribution directory')
            for name in seen:
                parts = name.split('/')
                if any('/'.join(parts[:i]) in files for i in range(1, len(parts))):
                    raise ValueError('ZIP file/directory conflict')
            extracted = 0
            for info in entries:
                dest = root.joinpath(*info.filename.rstrip('/').split('/'))
                if info.is_dir():
                    dest.mkdir(parents=True, exist_ok=True)
                else:
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, dest.open('xb') as dst:
                        extracted += _copy_bounded(src, dst, min(MAX_MEMBER_BYTES, MAX_EXTRACTED_BYTES - extracted))
        app = root / next(iter(tops))
        ok, problems = verify_manifest(app)
        if not ok:
            raise ValueError('manifest rejected: ' + '; '.join(problems[:8]))
        manifest = json.loads((app / 'CANON/MANIFEST.json').read_text(), object_pairs_hook=_strict_object)
        if manifest['canon_revision'] < minimum_revision:
            raise ValueError('release revision below trusted minimum')
        expected = {r['path'] for r in manifest['files']} | MANIFEST_EXCLUDE
        actual = {p.relative_to(app).as_posix() for p in app.rglob('*') if p.is_file()}
        if actual != expected or not {'install_prime.py', 'prime.py'} <= expected:
            raise ValueError('unexpected or missing distribution files')
        target = prefix.expanduser().absolute()
        # Reserve the authenticated revision before executing candidate code.
        if persist is not None:
            persist(manifest['canon_revision'])
        subprocess.run([sys.executable, '-E', '-s', str(app / 'install_prime.py'),
                        '--prefix', str(target)], cwd=app, check=True)
        return target / 'bin/prime'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('archive', 'public_key', 'signature', 'prefix'):
        parser.add_argument(name, type=Path)
    parser.add_argument('--minimum-revision', required=True, type=int)
    parser.add_argument('--revision-state', type=Path, help='trusted local state file in a private directory')
    args = parser.parse_args()
    try:
        print(install_signed(args.archive, args.public_key, args.signature,
                             args.prefix, args.minimum_revision, revision_state=args.revision_state))
    except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, subprocess.CalledProcessError) as exc:
        print(f'Installation rejected: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
