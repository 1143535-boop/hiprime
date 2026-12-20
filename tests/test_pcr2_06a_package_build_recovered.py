"""Finite PCR2-06A recovery tests (not historical REV33 evidence)."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

from compiler_lab.package_build import build_local_package, resolve_local_package
from compiler_lab.own_language_program import available_program_compilers, build_own_program_executable


def package(root: Path, *, alternate_order: bool = False) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
    modules = {"app": "app.prime", "lib": "lib.prime"} if alternate_order else {"lib": "lib.prime", "app": "app.prime"}
    manifest = root / "prime-package.json"
    manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main", "modules": modules}), encoding="utf-8")
    return manifest


def native_result(exe: Path) -> int:
    run = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10, check=True)
    assert "EFFECTS:" in run.stdout
    return int(run.stdout.split("RESULT:I:", 1)[1].splitlines()[0])


def test_first_hit_and_transitive_change(tmp_path: Path):
    manifest = package(tmp_path)
    assert resolve_local_package(manifest).order == ("lib", "app")
    output, source = tmp_path / "app.out", tmp_path / "app.c"
    first = build_local_package(manifest, output, emit_c=source)
    assert first["ok"] and not first["cache_hit"] and native_result(output) == 12
    identical = build_local_package(manifest, output, emit_c=source)
    assert identical["ok"] and identical["cache_hit"] and native_result(output) == 12
    (tmp_path / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
    changed = build_local_package(manifest, output, emit_c=source)
    assert changed["ok"] and not changed["cache_hit"] and native_result(output) == 13
    assert changed["changed_modules"] == ["lib"]
    assert changed["affected_modules"] == ["lib", "app"]


def test_same_c_and_cache_key_across_independent_directories(tmp_path: Path):
    a, b = package(tmp_path / "first"), package(tmp_path / "second", alternate_order=True)
    ar = build_local_package(a, a.parent / "out", emit_c=a.parent / "out.c")
    br = build_local_package(b, b.parent / "out", emit_c=b.parent / "out.c")
    assert ar["ok"] and br["ok"]
    assert ar["cache_key"] == br["cache_key"]
    assert (a.parent / "out.c").read_bytes() == (b.parent / "out.c").read_bytes()
    assert native_result(a.parent / "out") == native_result(b.parent / "out") == 12


def test_reject_missing_import_and_import_cycle(tmp_path: Path):
    manifest = package(tmp_path)
    (tmp_path / "app.prime").write_text("module app\nimport absent\nexport fn main()->Int{return 1}\n", encoding="utf-8")
    result = build_local_package(manifest, tmp_path / "missing.out")
    assert result["error"] == "missing_import" and not (tmp_path / "missing.out").exists()
    (tmp_path / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return 1}\n", encoding="utf-8")
    (tmp_path / "lib.prime").write_text("module lib\nimport app\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    result = build_local_package(manifest, tmp_path / "cycle.out")
    assert result["error"] == "import_cycle" and "app -> lib -> app" in result["message"]


def test_wrong_module_and_escape_rejected(tmp_path: Path):
    manifest = package(tmp_path)
    (tmp_path / "lib.prime").write_text("module wrong\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    assert build_local_package(manifest, tmp_path / "wrong.out")["error"] == "module_name_mismatch"
    manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main", "modules": {"app": "../other.prime"}}), encoding="utf-8")
    assert build_local_package(manifest, tmp_path / "escape.out")["error"] == "invalid_source_path"


def test_corruption_forces_rebuild_even_if_binary_was_cached(tmp_path: Path):
    manifest = package(tmp_path)
    output = tmp_path / "out"
    a = build_local_package(manifest, output)
    assert a["ok"]
    cached = tmp_path / ".prime-build-cache" / a["cache_key"] / "program.out"
    cached.write_bytes(b"corrupt")
    b = build_local_package(manifest, output)
    assert b["ok"] and not b["cache_hit"] and native_result(output) == 12
    assert build_local_package(manifest, output)["cache_hit"] is True


def test_legacy_backend_and_cli_remain_usable(tmp_path: Path):
    manifest = package(tmp_path)
    src = {str(tmp_path / "app.prime"): (tmp_path / "app.prime").read_text(),
           str(tmp_path / "lib.prime"): (tmp_path / "lib.prime").read_text()}
    legacy = build_own_program_executable(src, "app.main", tmp_path / "legacy.out", emit_c=tmp_path / "legacy.c")
    assert legacy["ok"] and native_result(tmp_path / "legacy.out") == 12
    cmd = [sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest),
           "--exe", str(tmp_path / "cli.out"), "--emit-c", str(tmp_path / "cli.c")]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=30)
    payload = json.loads(result.stdout)
    assert payload["ok"] and native_result(tmp_path / "cli.out") == 12
    assert (tmp_path / "legacy.c").read_bytes() == (tmp_path / "cli.c").read_bytes()


def test_verified_cache_rejects_coordinated_tampering(tmp_path):
    import hashlib
    manifest = package(tmp_path)
    output = tmp_path / 'out'
    first = build_local_package(manifest, output)
    assert first['ok']
    folder = tmp_path / '.prime-build-cache' / first['cache_key']
    (folder / 'program.out').write_bytes(b'forged')
    meta = json.loads((folder / 'cache.json').read_text())
    meta['executable_sha256'] = hashlib.sha256(b'forged').hexdigest()
    (folder / 'cache.json').write_text(json.dumps(meta))
    result = build_local_package(manifest, output, verify_cache=True)
    assert result['ok'] and result['cache_verified'] and not result['cache_candidate_matches']
    assert native_result(output) == 12
    assert (folder / 'program.out').read_bytes() == b'forged'


def test_verified_cache_cli_and_incremental_boundary(tmp_path):
    manifest = package(tmp_path)
    output = tmp_path / 'verified.out'
    cmd = [sys.executable, '-m', 'compiler_lab.cli', 'own-package-build',
           str(manifest), '--exe', str(output), '--verify-cache']
    run = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=True)
    result = json.loads(run.stdout)
    assert result['ok'] and result['cache_verified']
    assert not result['cache_candidate_matches'] and native_result(output) == 12
    incremental = subprocess.run(cmd + ['--incremental'], capture_output=True, text=True, timeout=30, check=True)
    result = json.loads(incremental.stdout)
    assert result['ok'] and result['cache_verified']
    assert result['module_objects_ephemeral']
    assert result['fresh_object_sha256']
    assert result['toolchain_profile']['coverage'] == 'PARTIAL'
    assert native_result(output) == 12
