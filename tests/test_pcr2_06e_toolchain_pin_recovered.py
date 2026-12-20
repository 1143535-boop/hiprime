"""PCR2-06E finite local C11 toolchain pin regression checks."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from compiler_lab.module_objects import build_local_package_incremental
from compiler_lab.toolchain_pin import TOOLCHAIN_PIN_SCHEMA, write_native_toolchain_pin


def _compiler() -> str:
    selected = shutil.which("cc")
    if not selected:
        pytest.skip("native C11 compiler required")
    return selected


def _package(folder: Path) -> Path:
    folder.mkdir(exist_ok=True, parents=True)
    (folder / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
    (folder / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
    manifest = folder / "prime-package.json"
    manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                    "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
    return manifest


def _value(exe: Path) -> int:
    result = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10, check=True)
    return int(result.stdout.split("RESULT:I:", 1)[1].splitlines()[0])


def test_pinned_cold_and_warm_incremental_objects(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    pin, exe = tmp_path / "toolchain.json", tmp_path / "main.out"
    captured = write_native_toolchain_pin(compiler, pin)
    assert captured["ok"] and captured["schema"] == TOOLCHAIN_PIN_SCHEMA
    first = build_local_package_incremental(manifest, exe, compiler=compiler, toolchain_pin=pin)
    second = build_local_package_incremental(manifest, exe, compiler=compiler, toolchain_pin=pin)
    assert first["ok"] and second["ok"]
    assert first["rebuilt_modules"] == ["lib", "app"]
    assert second["reused_modules"] == ["lib", "app"] and second["rebuilt_modules"] == []
    assert first["module_keys"] == second["module_keys"]
    assert first["toolchain_pin_sha256"] == captured["identity_sha256"]
    assert _value(exe) == 12


def test_modified_profile_or_compiler_binary_rejected_before_cache_use(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    wrapper = tmp_path / "localcc"
    wrapper.write_text(f'#!/bin/sh\nexec "{compiler}" "$@"\n', encoding="utf-8")
    wrapper.chmod(0o755)
    pin, exe = tmp_path / "pinned.json", tmp_path / "out"
    assert write_native_toolchain_pin(str(wrapper), pin)["ok"]
    first = build_local_package_incremental(manifest, exe, compiler=str(wrapper), toolchain_pin=pin)
    assert first["ok"]
    original_exe = exe.read_bytes()
    snapshot = (tmp_path / ".prime-build-cache" / "last-incremental-build.json").read_bytes()
    record = json.loads(pin.read_text(encoding="utf-8"))
    record["compiler"]["sha256"] = "0" * 64
    pin.write_text(json.dumps(record), encoding="utf-8")
    wrong = build_local_package_incremental(manifest, exe, compiler=str(wrapper), toolchain_pin=pin)
    assert not wrong["ok"] and wrong["error"] == "toolchain_drift"
    assert exe.read_bytes() == original_exe
    pin.write_text(json.dumps(first_pin := write_native_toolchain_pin(str(wrapper), tmp_path / "pristine.json")["identity"]), encoding="utf-8")
    wrapper.write_text(wrapper.read_text(encoding="utf-8") + "# changed compiler wrapper bytes\n", encoding="utf-8")
    wrong_binary = build_local_package_incremental(manifest, exe, compiler=str(wrapper), toolchain_pin=pin)
    assert not wrong_binary["ok"] and wrong_binary["error"] == "toolchain_drift"
    assert exe.read_bytes() == original_exe
    assert (tmp_path / ".prime-build-cache" / "last-incremental-build.json").read_bytes() == snapshot
    assert first_pin["compiler"]["sha256"] != "0" * 64


def test_missing_invalid_and_implicit_compiler_pin_fail_closed(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    exe, missing = tmp_path / "main", tmp_path / "missing.json"
    absent = build_local_package_incremental(manifest, exe, compiler=compiler, toolchain_pin=missing)
    assert absent["error"] == "invalid_toolchain_pin"
    missing.write_text('{"schema":"wrong"}', encoding="utf-8")
    wrong_schema = build_local_package_incremental(manifest, exe, compiler=compiler, toolchain_pin=missing)
    assert wrong_schema["error"] == "invalid_toolchain_pin"
    assert write_native_toolchain_pin(compiler, missing)["ok"]
    implicit = build_local_package_incremental(manifest, exe, toolchain_pin=missing)
    assert implicit["error"] == "toolchain_requires_compiler"
    assert not exe.exists()


def test_cli_pin_create_build_and_nonincremental_rejection(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    pin, exe = tmp_path / "pin.json", tmp_path / "out"
    capture = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-toolchain-pin",
                              "--compiler", compiler, "--pin", str(pin)], text=True,
                             capture_output=True, timeout=20)
    assert capture.returncode == 0, capture.stderr
    assert json.loads(capture.stdout)["ok"]
    build = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-build",
                            str(manifest), "--exe", str(exe), "--compiler", compiler,
                            "--incremental", "--toolchain-pin", str(pin)], text=True,
                           capture_output=True, timeout=40)
    assert build.returncode == 0, build.stderr
    assert json.loads(build.stdout)["ok"] and _value(exe) == 12
    incompatible = subprocess.run([sys.executable, "-m", "compiler_lab.cli", "own-package-build",
                                   str(manifest), "--exe", str(exe), "--compiler", compiler,
                                   "--toolchain-pin", str(pin)], text=True, capture_output=True, timeout=10)
    assert incompatible.returncode != 0 and "require --incremental" in incompatible.stderr


def test_legacy_incremental_and_whole_package_unchanged(tmp_path: Path):
    compiler, manifest = _compiler(), _package(tmp_path)
    incremental = build_local_package_incremental(manifest, tmp_path / "incremental.out", compiler=compiler)
    assert incremental["ok"] and "toolchain_pin_sha256" not in incremental
    assert _value(tmp_path / "incremental.out") == 12
    from compiler_lab.package_build import build_local_package
    normal = build_local_package(manifest, tmp_path / "legacy.out", compiler=compiler)
    assert normal["ok"] and _value(tmp_path / "legacy.out") == 12
