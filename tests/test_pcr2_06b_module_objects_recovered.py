"""Finite PCR2-06B object-cache recovery tests; not historical REV34."""

import json
import subprocess
import sys
from pathlib import Path

from compiler_lab.module_objects import build_local_package_incremental
from compiler_lab.package_build import build_local_package


def _package(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "lib.prime").write_text(
        "module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8"
    )
    (root / "app.prime").write_text(
        "module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8"
    )
    manifest = root / "prime-package.json"
    manifest.write_text(json.dumps({
        "schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
        "modules": {"lib": "lib.prime", "app": "app.prime"},
    }), encoding="utf-8")
    return manifest


def _result(path: Path) -> int:
    run = subprocess.run([str(path)], capture_output=True, text=True, check=True, timeout=10)
    assert "EFFECTS:" in run.stdout
    return int(run.stdout.split("RESULT:I:", 1)[1].splitlines()[0])


def test_cold_warm_real_per_module_objects(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    cold = build_local_package_incremental(manifest, exe, emit_c=tmp_path / "app.c")
    assert cold["ok"] and cold["cache_kind"] == "module_objects"
    assert cold["rebuilt_modules"] == ["lib", "app"]
    assert cold["reused_modules"] == [] and not cold["main_object_reused"]
    assert _result(exe) == 12
    assert all(Path(path).read_bytes() for path in cold["module_objects"].values())
    warm = build_local_package_incremental(manifest, exe)
    assert warm["ok"] and warm["reused_modules"] == ["lib", "app"]
    assert warm["rebuilt_modules"] == [] and warm["main_object_reused"]
    assert warm["module_keys"] == cold["module_keys"] and _result(exe) == 12


def test_private_body_change_rebuilds_only_library_and_relinks(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    first = build_local_package_incremental(manifest, exe)
    assert first["ok"]
    (tmp_path / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
    changed = build_local_package_incremental(manifest, exe)
    assert changed["ok"] and _result(exe) == 13
    assert changed["rebuilt_modules"] == ["lib"] and changed["reused_modules"] == ["app"]
    assert changed["changed_modules"] == ["lib"]
    assert changed["affected_modules"] == ["lib", "app"]
    assert changed["module_keys"]["app"] == first["module_keys"]["app"]
    assert changed["module_public_abi"]["lib"] == first["module_public_abi"]["lib"]


def test_public_abi_change_invalidates_unchanged_importer(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    first = build_local_package_incremental(manifest, exe)
    assert first["ok"]
    (tmp_path / "lib.prime").write_text(
        "module lib\nexport fn inc(x:Int)->Int{return x+1}\n"
        "export fn added(x:Bool)->Bool{return x}\n", encoding="utf-8"
    )
    updated = build_local_package_incremental(manifest, exe)
    assert updated["ok"] and _result(exe) == 12
    assert updated["changed_modules"] == ["lib"]
    assert updated["rebuilt_modules"] == ["lib", "app"]
    assert updated["module_keys"]["app"] != first["module_keys"]["app"]
    assert updated["module_public_abi"]["lib"] != first["module_public_abi"]["lib"]


def test_corrupt_cached_object_rebuilt_without_trusting_bytes(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    first = build_local_package_incremental(manifest, exe)
    assert first["ok"]
    Path(first["module_objects"]["lib"]).write_bytes(b"corrupt")
    rebuilt = build_local_package_incremental(manifest, exe)
    assert rebuilt["ok"] and rebuilt["rebuilt_modules"] == ["lib"]
    assert rebuilt["reused_modules"] == ["app"] and _result(exe) == 12


def test_failed_frontend_does_not_replace_previous_executable(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    first = build_local_package_incremental(manifest, exe)
    assert first["ok"]
    good = exe.read_bytes()
    (tmp_path / "app.prime").write_text(
        "module app\nimport lib\nexport fn main()->Int{return lib.unknown(11)}\n", encoding="utf-8"
    )
    bad = build_local_package_incremental(manifest, exe)
    assert not bad["ok"] and bad["error"] == "package_compilation_failed"
    assert exe.read_bytes() == good and _result(exe) == 12


def test_rejected_non_scalar_does_not_change_legacy_package_builder(tmp_path: Path):
    manifest = _package(tmp_path)
    (tmp_path / "app.prime").write_text(
        "module app\nimport lib\n"
        "export fn main()->Int {\nxs:Vec<Int> = Vec(2,4,6)\nreturn xs.sum()\n}\n", encoding="utf-8"
    )
    scoped = build_local_package_incremental(manifest, tmp_path / "scoped.out")
    assert not scoped["ok"] and scoped["error"] == "incremental_unsupported"
    assert not (tmp_path / "scoped.out").exists()
    baseline = build_local_package(manifest, tmp_path / "baseline.out")
    assert baseline["ok"] and _result(tmp_path / "baseline.out") == 12


def test_cli_flag_and_legacy_default(tmp_path: Path):
    manifest = _package(tmp_path)
    base = [sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest)]
    new = subprocess.run(base + ["--exe", str(tmp_path / "incremental.out"), "--incremental"],
                         check=True, capture_output=True, text=True, timeout=30)
    result = json.loads(new.stdout)
    assert result["ok"] and result["cache_kind"] == "module_objects"
    assert _result(tmp_path / "incremental.out") == 12
    legacy = subprocess.run(base + ["--exe", str(tmp_path / "old.out")],
                            check=True, capture_output=True, text=True, timeout=30)
    old = json.loads(legacy.stdout)
    assert old["ok"] and old["cache_kind"] == "whole_program"
    assert _result(tmp_path / "old.out") == 12


def test_independent_directories_same_object_keys(tmp_path: Path):
    a = _package(tmp_path / "a")
    b = _package(tmp_path / "b")
    ar = build_local_package_incremental(a, a.parent / "out")
    br = build_local_package_incremental(b, b.parent / "out")
    assert ar["ok"] and br["ok"]
    assert ar["module_keys"] == br["module_keys"]
    assert _result(a.parent / "out") == _result(b.parent / "out") == 12


def test_unrelated_module_api_change_does_not_invalidate_independent_objects(tmp_path: Path):
    manifest = _package(tmp_path)
    (tmp_path / "other.prime").write_text(
        "module other\nexport fn one()->Int{return 1}\n", encoding="utf-8"
    )
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["modules"]["other"] = "other.prime"
    manifest.write_text(json.dumps(data), encoding="utf-8")
    exe = tmp_path / "app.out"
    first = build_local_package_incremental(manifest, exe)
    assert first["ok"] and _result(exe) == 12
    (tmp_path / "other.prime").write_text(
        "module other\nexport fn one()->Int{return 1}\n"
        "export fn two()->Int{return 2}\n", encoding="utf-8"
    )
    updated = build_local_package_incremental(manifest, exe)
    assert updated["ok"] and _result(exe) == 12
    assert updated["rebuilt_modules"] == ["other"]
    assert set(updated["reused_modules"]) == {"app", "lib"}
    assert updated["module_keys"]["app"] == first["module_keys"]["app"]
    assert updated["module_keys"]["lib"] == first["module_keys"]["lib"]
    assert updated["main_object_reused"]


def test_verified_objects_ignore_coordinated_tampering(tmp_path):
    import hashlib
    manifest = _package(tmp_path)
    exe = tmp_path / 'app.out'
    cold = build_local_package_incremental(manifest, exe)
    assert cold['ok']
    obj = Path(cold['module_objects']['lib'])
    meta = obj.with_suffix('.json')
    obj.write_bytes(b'not an object')
    data = json.loads(meta.read_text())
    data['object_sha256'] = hashlib.sha256(obj.read_bytes()).hexdigest()
    meta.write_text(json.dumps(data))
    fresh = build_local_package_incremental(manifest, exe, verify_cache=True)
    assert fresh['ok'] and fresh['cache_verified']
    assert not fresh['cache_candidate_matches'][obj.stem]
    assert len(fresh['fresh_object_sha256']) == 3
    assert _result(exe) == 12
    assert obj.read_bytes() == b'not an object'
