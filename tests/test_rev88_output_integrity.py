"""Regression: colliding output and input paths must not be modified."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import pytest
from compiler_lab.own_language_e2e import build_own_executable
from compiler_lab.own_language_program import build_own_program_executable
from compiler_lab.optimizer import build_optimized_program_executable
from compiler_lab.wasm_backend import build_own_program_wasm
from compiler_lab.package_build import build_local_package
from compiler_lab.module_objects import build_local_package_incremental
from compiler_lab.package_lock import create_local_package_lock

ROOT = Path(__file__).resolve().parents[1]
SRC = 'module app\nexport fn main()->Int{return 7}\n'


def package(tmp_path):
    folder = tmp_path / 'package'
    shutil.copytree(ROOT / 'examples/rc1_quickstart', folder)
    return folder / 'prime-package.json'


@pytest.mark.parametrize('kind', ['e2e', 'native', 'optimized', 'wasm', 'package', 'incremental'])
@pytest.mark.parametrize('alias_kind', ['same', 'hardlink', 'symlink', 'absent'])
def test_direct_output_collision(tmp_path, kind, alias_kind):
    target = tmp_path / 'output'; alias = target
    if alias_kind != 'absent':
        target.write_bytes(b'old artifact')
    if alias_kind == 'hardlink':
        alias = tmp_path / 'alias'; alias.hardlink_to(target)
    elif alias_kind == 'symlink':
        alias = tmp_path / 'alias'; alias.symlink_to(target)
    if kind == 'e2e':
        result = build_own_executable(SRC, target, emit_c=alias)
    elif kind == 'native':
        result = build_own_program_executable({'app.prime': SRC}, 'app.main', target, emit_c=alias)
    elif kind == 'optimized':
        result = build_optimized_program_executable({'app.prime': SRC}, 'app.main', target, emit_c=alias)
    elif kind == 'wasm':
        result = build_own_program_wasm({'app.prime': SRC}, 'app.main', target, emit_llvm=alias)
    else:
        build = build_local_package if kind == 'package' else build_local_package_incremental
        result = build(package(tmp_path), target, emit_c=alias)
    assert result['ok'] is False and result['error'] == 'conflicting_output_paths'
    if alias_kind == 'absent':
        assert not target.exists()
    else:
        assert target.read_bytes() == alias.read_bytes() == b'old artifact'


def cli(*args):
    run = subprocess.run([sys.executable, str(ROOT / 'prime.py'), *map(str, args)],
                         capture_output=True, text=True, check=True, timeout=30)
    return json.loads(run.stdout)


@pytest.mark.parametrize('flag', ['--exe', '--emit-c', '--out'])
def test_cli_preserves_source(tmp_path, flag):
    source = tmp_path / 'app.prime'; source.write_text(SRC)
    alias = tmp_path / 'alias'; alias.hardlink_to(source)
    exe = alias if flag == '--exe' else tmp_path / 'exe'
    args = ['own-program-compile', source, '--entry', 'app.main', '--exe', exe]
    if flag != '--exe':
        args += [flag, alias]
    assert cli(*args)['error'] == 'conflicting_input_output_paths'
    assert source.read_text() == alias.read_text() == SRC
    if flag != '--exe':
        assert not exe.exists()


@pytest.mark.parametrize('incremental', [False, True])
@pytest.mark.parametrize('verify_cache', [False, True])
def test_package_preserves_source(tmp_path, incremental, verify_cache):
    manifest = package(tmp_path)
    source = manifest.parent / 'app.prime'; original = source.read_bytes()
    build = build_local_package_incremental if incremental else build_local_package
    assert build(manifest, source, verify_cache=verify_cache)['error'] == 'conflicting_input_output_paths'
    assert source.read_bytes() == original
    assert not (manifest.parent / '.prime-build-cache').exists()


def test_cli_package_report_preserves_source(tmp_path):
    manifest = package(tmp_path)
    source = manifest.parent / 'app.prime'; original = source.read_bytes()
    exe = tmp_path / 'exe'
    assert cli('own-package-build', manifest, '--exe', exe, '--out', source)['error'] == 'conflicting_input_output_paths'
    assert source.read_bytes() == original and not exe.exists()


@pytest.mark.parametrize('verify_cache', [False, True])
def test_incremental_abi_output_collision(tmp_path, verify_cache):
    manifest = package(tmp_path)
    abi = tmp_path / 'abi'; abi.mkdir()
    target = abi / 'prime-abi.json'; target.write_bytes(b'old')
    result = build_local_package_incremental(manifest, target, abi_dir=abi, verify_cache=verify_cache)
    assert result['error'] == 'conflicting_output_paths' and target.read_bytes() == b'old'
    assert not (manifest.parent / '.prime-build-cache').exists()


def test_cli_abi_report_collision(tmp_path):
    manifest = package(tmp_path)
    abi = tmp_path / 'abi'; exe = tmp_path / 'exe'
    assert cli('own-package-build', manifest, '--exe', exe, '--incremental', '--abi-dir', abi,
               '--out', abi / 'prime-abi.json')['error'] == 'conflicting_output_paths'
    assert not exe.exists() and not abi.exists()


def test_lock_destination_preserves_manifest(tmp_path):
    manifest = package(tmp_path); original = manifest.read_bytes()
    assert create_local_package_lock(manifest, manifest, compiler='cc')['error'] == 'conflicting_input_output_paths'
    assert manifest.read_bytes() == original


def test_native_link_input_preserved(tmp_path):
    link = tmp_path / 'foreign.c'; link.write_bytes(b'int f(void){return 1;}')
    result = build_own_program_executable({'app.prime': SRC}, 'app.main', link, link_inputs=[link])
    assert result['error'] == 'conflicting_input_output_paths' and link.read_bytes() == b'int f(void){return 1;}'
