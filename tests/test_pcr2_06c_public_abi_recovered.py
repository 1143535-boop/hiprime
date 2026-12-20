"""PCR2-06C: bounded native header and ABI baseline contract on reconstructed branch."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from compiler_lab.module_objects import build_local_package_incremental
from compiler_lab.module_abi import ABI_SCHEMA
from compiler_lab.package_build import build_local_package


def _package(root: Path, lib: str | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "lib.prime").write_text(lib or "module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
    p = root / "prime-package.json"
    p.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                             "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
    return p


def _result(exe: Path) -> int:
    res = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10, check=True)
    return int(res.stdout.split("RESULT:I:", 1)[1].splitlines()[0])


def test_emitted_headers_are_compilable_and_match_linked_object(tmp_path: Path):
    manifest = _package(tmp_path)
    abi = tmp_path / "abi"
    exe = tmp_path / "app.out"
    r = build_local_package_incremental(manifest, exe, abi_dir=abi)
    assert r["ok"] and r["abi_contract"] == ABI_SCHEMA and _result(exe) == 12
    meta = json.loads((abi / "prime-abi.json").read_text(encoding="utf-8"))
    assert meta["schema"] == ABI_SCHEMA
    assert meta["modules"]["lib"]["public_abi_sha256"] == r["module_public_abi"]["lib"]
    assert meta["modules"]["lib"]["exports"][0]["symbol"] == "own_lib_inc"
    assert "extern int64_t own_lib_inc(int64_t);" in (abi / "modules" / "lib.h").read_text()
    consumer = tmp_path / "consumer.c"
    consumer.write_text('#include "modules/lib.h"\nint main(void) { return own_lib_inc(11) == 12 ? 0 : 1; }\n', encoding="utf-8")
    app = tmp_path / "consumer.out"
    cc = subprocess.run([r["compiler"], "-std=c11", "-Werror", "-I", str(abi), str(consumer),
                         r["module_objects"]["lib"], "-o", str(app)], text=True, capture_output=True, timeout=30)
    assert cc.returncode == 0, cc.stderr
    subprocess.run([str(app)], check=True, timeout=10)


def test_additive_export_accepted_against_old_baseline(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    old_dir = tmp_path / "old_abi"
    first = build_local_package_incremental(manifest, exe, abi_dir=old_dir)
    assert first["ok"]
    (tmp_path / "lib.prime").write_text(
        "module lib\nexport fn inc(x:Int)->Int{return x+1}\nexport fn extra(x:Bool)->Bool{return x}\n", encoding="utf-8")
    updated = build_local_package_incremental(manifest, exe, abi_baseline=old_dir / "prime-abi.json", abi_dir=tmp_path / "new_abi")
    assert updated["ok"] and updated["rebuilt_modules"] == ["lib", "app"]
    assert _result(exe) == 12
    assert "own_lib_extra" in (tmp_path / "new_abi" / "modules" / "lib.h").read_text()


def test_removed_export_rejected_without_overwriting_previous_executable(tmp_path: Path):
    manifest = _package(tmp_path, "module lib\nexport fn inc(x:Int)->Int{return x+1}\nexport fn unused(x:Int)->Int{return x}\n")
    exe, old_dir = tmp_path / "app.out", tmp_path / "baseline"
    assert build_local_package_incremental(manifest, exe, abi_dir=old_dir)["ok"]
    old_bytes = exe.read_bytes()
    (tmp_path / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    result = build_local_package_incremental(manifest, exe, abi_baseline=old_dir / "prime-abi.json")
    assert not result["ok"] and result["error"] == "abi_incompatible"
    assert result["incompatibilities"] == ["removed export lib.unused"]
    assert exe.read_bytes() == old_bytes and _result(exe) == 12


def test_changed_export_signature_rejected_without_overwriting_executable(tmp_path: Path):
    manifest = _package(tmp_path, "module lib\nexport fn inc(x:Int)->Int{return x+1}\nexport fn unused(x:Int)->Int{return x}\n")
    exe, old_dir = tmp_path / "app.out", tmp_path / "baseline"
    assert build_local_package_incremental(manifest, exe, abi_dir=old_dir)["ok"]
    old_bytes = exe.read_bytes()
    (tmp_path / "lib.prime").write_text(
        "module lib\nexport fn inc(x:Int)->Int{return x+1}\nexport fn unused(x:Bool)->Bool{return x}\n", encoding="utf-8")
    result = build_local_package_incremental(manifest, exe, abi_baseline=old_dir / "prime-abi.json")
    assert not result["ok"] and result["incompatibilities"] == ["changed signature lib.unused"]
    assert exe.read_bytes() == old_bytes


def test_bad_baseline_and_existing_legacy_build(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "app.out"
    invalid = tmp_path / "bad.json"
    invalid.write_text('{"schema":"WRONG","modules":{}}', encoding="utf-8")
    bad = build_local_package_incremental(manifest, exe, abi_baseline=invalid)
    assert not bad["ok"] and bad["error"] == "abi_baseline_invalid" and not exe.exists()
    legacy = build_local_package(manifest, exe)
    assert legacy["ok"] and _result(exe) == 12


def test_opt_in_cli_emits_abi_and_legacy_cli_remains_available(tmp_path: Path):
    manifest = _package(tmp_path)
    exe = tmp_path / "cli.out"
    args = [sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest),
            "--exe", str(exe), "--incremental", "--abi-dir", str(tmp_path / "headers")]
    proc = subprocess.run(args, text=True, capture_output=True, timeout=30)
    assert proc.returncode == 0, proc.stderr
    row = json.loads(proc.stdout)
    assert row["ok"] and row["abi_contract"] == ABI_SCHEMA and _result(exe) == 12
    assert (tmp_path / "headers" / "prime-abi.json").is_file()
    old_cli = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest),
                              "--exe", str(tmp_path / "old.out")], text=True, capture_output=True, timeout=30)
    assert old_cli.returncode == 0 and json.loads(old_cli.stdout)["ok"]
    invalid = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-build", str(manifest),
                              "--exe", str(exe), "--abi-dir", str(tmp_path / "wrong")],
                              text=True, capture_output=True, timeout=15)
    assert invalid.returncode != 0 and "require --incremental" in invalid.stderr
