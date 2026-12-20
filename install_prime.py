"""Offline source installer for the Linux/POSIX Prime distribution."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import os
import shlex
import shutil
import sys
import venv

from compiler_lab.canon import MANIFEST_EXCLUDE, verify_manifest


def install(prefix: Path) -> Path:
    root = Path(__file__).resolve().parent
    target = prefix.expanduser().absolute()
    if os.name != "posix":
        raise ValueError("Prime installer is for POSIX; only Linux x86_64 is verified")
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"installation target already exists: {target}")
    target = target.resolve()
    if target == root or root in target.parents or target in root.parents:
        raise ValueError("installation prefix must be outside the source tree")
    if not target.parent.is_dir():
        raise ValueError(f"create the parent directory first: {target.parent}")
    ok, problems = verify_manifest(root)
    if not ok:
        raise ValueError("source manifest verification failed: " + "; ".join(problems[:8]))
    manifest = json.loads((root / "CANON/MANIFEST.json").read_text(encoding="utf-8"))
    paths = sorted({row["path"] for row in manifest["files"]} | MANIFEST_EXCLUDE)
    for rel in paths:
        p = root / rel
        if not p.is_file() or p.is_symlink() or not p.resolve().is_relative_to(root):
            raise ValueError(f"invalid distribution file: {rel}")
    # Own only a new directory. Never overwrite an existing installation.
    target.mkdir()
    try:
        app = target / "source"
        app.mkdir()
        for rel in paths:
            dst = app / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / rel, dst)
        verified, problems = verify_manifest(app)
        if not verified:
            raise ValueError("installed source manifest verification failed: " + "; ".join(problems[:8]))
        try:
            venv.EnvBuilder(with_pip=False, symlinks=False).create(target / "venv")
        except Exception as exc:  # REV89: e.g. Apple Command Line Tools Python 3.9 refuses copy-venvs
            raise RuntimeError(
                f"this Python ({sys.executable}, {sys.version.split()[0]}) cannot create the private venv: {exc}. "
                "Use another Python 3.12+ (for example Homebrew python3.12) to run install_prime.py"
            ) from exc
        bindir = target / "bin"
        bindir.mkdir()
        launcher = bindir / "prime"
        python = target / "venv/bin/python"
        launcher.write_text(
            "#!/bin/sh\nexec " + shlex.quote(str(python)) + " -I "
            + shlex.quote(str(app / "prime.py")) + ' "$@"\n', encoding="utf-8"
        )
        launcher.chmod(0o755)
        # REV90: public release name HiPrime; same launcher under both names.
        alias = bindir / "hiprime"
        alias.write_text(launcher.read_text(encoding="utf-8"), encoding="utf-8")
        alias.chmod(0o755)
        return launcher
    except BaseException:
        shutil.rmtree(target)
        raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", type=Path, required=True, help="new absolute or relative installation directory")
    args = parser.parse_args()
    try:
        launcher = install(args.prefix)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"Prime installation failed: {exc}", file=sys.stderr)
        return 1
    print(f"Installed Prime: {launcher}")
    print("Add this directory to PATH: " + str(launcher.parent))
    return 0


if __name__ == "__main__":
    sys.exit(main())
