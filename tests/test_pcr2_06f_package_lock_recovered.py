"""PCR2-06F bounded local source+toolchain lockfile tests (reconstruction)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from compiler_lab.module_objects import build_local_package_incremental
from compiler_lab.package_build import build_local_package
from compiler_lab.package_lock import create_local_package_lock


def _compiler() -> str:
    selected = shutil.which("cc")
    if not selected:
        pytest.skip("C compiler required")
    return selected


def _package(root: Path) -> Path:
    root.mkdir(exist_ok=True, parents=True)
    (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
    manifest = root / "prime-package.json"
    manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                    "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
    return manifest


def _value(exe: Path) -> int:
    r = subprocess.run([str(exe)], text=True, capture_output=True, check=True, timeout=10)
    return int(r.stdout.split("RESULT:I:", 1)[1].splitlines()[0])


def test_local_lockfile_cold_and_warm_incremental_and_whole(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    lock = tmp_path / "prime.lock.json"
    record = create_local_package_lock(manifest, lock, compiler=compiler)
    assert record["ok"] and record["modules"] == ["lib", "app"]
    first = build_local_package_incremental(manifest, tmp_path / "incr.out", compiler=compiler, lockfile=lock)
    second = build_local_package_incremental(manifest, tmp_path / "incr.out", compiler=compiler, lockfile=lock)
    assert first["ok"] and second["ok"] and _value(tmp_path / "incr.out") == 12
    assert first["rebuilt_modules"] == ["lib", "app"] and second["reused_modules"] == ["lib", "app"]
    assert first["package_lock_sha256"] == second["package_lock_sha256"] == record["lockfile_sha256"]
    legacy = build_local_package(manifest, tmp_path / "whole.out", compiler=compiler, lockfile=lock)
    assert legacy["ok"] and legacy["package_lock_sha256"] == record["lockfile_sha256"]
    assert _value(tmp_path / "whole.out") == 12


def test_source_and_manifest_drift_rejected_before_publication(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    lock, exe = tmp_path / "prime.lock.json", tmp_path / "out"
    assert create_local_package_lock(manifest, lock, compiler=compiler)["ok"]
    assert build_local_package_incremental(manifest, exe, compiler=compiler, lockfile=lock)["ok"]
    old = exe.read_bytes()
    snapshot = (tmp_path / ".prime-build-cache" / "last-incremental-build.json").read_bytes()
    (tmp_path / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
    bad = build_local_package_incremental(manifest, exe, compiler=compiler, lockfile=lock)
    assert bad["error"] == "package_lock_drift" and "package.source_sha256" in bad["message"]
    assert exe.read_bytes() == old and (tmp_path / ".prime-build-cache" / "last-incremental-build.json").read_bytes() == snapshot
    assert build_local_package(manifest, exe, compiler=compiler, lockfile=lock)["error"] == "package_lock_drift"
    (tmp_path / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    contents = json.loads(manifest.read_text(encoding="utf-8"))
    manifest.write_text(json.dumps(contents, indent=2), encoding="utf-8")
    bad_manifest = build_local_package_incremental(manifest, exe, compiler=compiler, lockfile=lock)
    assert bad_manifest["error"] == "package_lock_drift" and "package.manifest_sha256" in bad_manifest["message"]
    assert exe.read_bytes() == old


def test_toolchain_and_backend_drift_rejected(tmp_path: Path, monkeypatch):
    compiler, manifest = _compiler(), _package(tmp_path)
    lock = tmp_path / "lock.json"
    assert create_local_package_lock(manifest, lock, compiler=compiler)["ok"]
    profile = json.loads(lock.read_text(encoding="utf-8"))
    profile["native_c11_toolchain"]["target"] += "-different"
    lock.write_text(json.dumps(profile), encoding="utf-8")
    bad_target = build_local_package_incremental(manifest, tmp_path / "app", compiler=compiler, lockfile=lock)
    assert bad_target["error"] == "package_lock_drift" and "native_c11_toolchain" in bad_target["message"]
    assert create_local_package_lock(manifest, lock, compiler=compiler)["ok"]
    import compiler_lab.package_lock as locks
    monkeypatch.setattr(locks, "_backend_identity", lambda: "f" * 64)
    bad_backend = build_local_package_incremental(manifest, tmp_path / "app", compiler=compiler, lockfile=lock)
    assert bad_backend["error"] == "package_lock_drift" and "compiler_lab_backend_sha256" in bad_backend["message"]
    assert not (tmp_path / "app").exists()


def test_invalid_missing_and_implicit_compiler_lockfile(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    exe, missing = tmp_path / "app", tmp_path / "lock.json"
    assert build_local_package(manifest, exe, compiler=compiler, lockfile=missing)["error"] == "invalid_package_lock"
    missing.write_text('{"schema":"invalid"}', encoding="utf-8")
    assert build_local_package_incremental(manifest, exe, compiler=compiler, lockfile=missing)["error"] == "invalid_package_lock"
    assert create_local_package_lock(manifest, missing, compiler=compiler)["ok"]
    assert build_local_package_incremental(manifest, exe, lockfile=missing)["error"] == "lockfile_requires_compiler"
    assert not exe.exists()


def test_relocated_equal_local_sources_reuse_same_lock(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path / "original")
    lock = tmp_path / "original" / "prime.lock.json"
    assert create_local_package_lock(manifest, lock, compiler=compiler)["ok"]
    copied = tmp_path / "copy"
    copied.mkdir()
    for name in ("lib.prime", "app.prime", "prime-package.json", "prime.lock.json"):
        shutil.copy2(tmp_path / "original" / name, copied / name)
    native = build_local_package_incremental(copied / "prime-package.json", copied / "app", compiler=compiler, lockfile=copied / "prime.lock.json")
    assert native["ok"] and _value(copied / "app") == 12
    assert native["package_lock_sha256"] == create_local_package_lock(manifest, lock, compiler=compiler)["lockfile_sha256"]


def test_cli_lock_generation_and_backward_compatible_builds(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    lock, exe = tmp_path / "lockfile.json", tmp_path / "app"
    generate = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-lock", str(manifest),
                               "--compiler", compiler, "--lockfile", str(lock)], text=True, capture_output=True, timeout=20)
    assert generate.returncode == 0, generate.stderr
    assert json.loads(generate.stdout)["ok"]
    for extra in ([], ["--incremental"]):
        built = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest),
                                "--exe", str(exe), "--compiler", compiler, "--lockfile", str(lock), *extra],
                               text=True, capture_output=True, timeout=40)
        assert built.returncode == 0, built.stderr
        assert json.loads(built.stdout)["ok"] and _value(exe) == 12
    legacy = build_local_package(manifest, tmp_path / "no-lock.out", compiler=compiler)
    assert legacy["ok"] and "package_lock_sha256" not in legacy
    assert _value(tmp_path / "no-lock.out") == 12
