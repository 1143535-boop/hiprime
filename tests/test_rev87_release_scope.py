"""CLI output collision regression and installed cross-module release example."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]


def invoke(args, cwd):
    return subprocess.run([str(x) for x in args], cwd=cwd, text=True,
                          capture_output=True, timeout=60, check=True)


@pytest.mark.parametrize('kind', ['report', 'c_source', 'optimized', 'wasm', 'hardlink', 'symlink'])
def test_output_collision_preserves_existing_artifact(tmp_path, kind):
    source = ROOT / 'examples/rc1_quickstart/hello.prime'
    target = tmp_path / 'existing'
    target.write_bytes(b'previous artifact')
    alias = tmp_path / 'alias'
    if kind == 'hardlink':
        alias.hardlink_to(target)
    elif kind == 'symlink':
        alias.symlink_to(target)
    else:
        alias = tmp_path / '.' / 'existing'
    if kind == 'wasm':
        args = ['own-program-wasm', source, '--entry', 'hello.main', '--wasm', target, '--out', alias]
    else:
        args = ['own-program-compile', source, '--entry', 'hello.main', '--exe', target]
        args += ['--emit-c' if kind == 'c_source' else '--out', alias]
        if kind == 'optimized':
            args += ['--optimize']
    result = json.loads(invoke([sys.executable, ROOT / 'prime.py', *args], tmp_path).stdout)
    assert result['ok'] is False and result['error'] == 'conflicting_output_paths'
    assert target.read_bytes() == alias.read_bytes() == b'previous artifact'


def test_new_output_collision_does_not_create_file(tmp_path):
    target = tmp_path / 'new'
    result = json.loads(invoke([sys.executable, ROOT / 'prime.py', 'own-program-compile',
        ROOT / 'examples/rc1_quickstart/hello.prime', '--entry', 'hello.main',
        '--exe', target, '--out', target], tmp_path).stdout)
    assert result['error'] == 'conflicting_output_paths' and not target.exists()


def test_installed_warehouse(tmp_path):
    target = tmp_path / 'installed prime'
    work = tmp_path / 'work'
    shutil.copytree(ROOT / 'examples/rev87_apps', work)
    invoke([sys.executable, ROOT / 'install_prime.py', '--prefix', target], work)
    prime = target / 'bin/prime'
    for compiler in ('cc', 'clang'):
        for optimize in (False, True):
            exe = work / f'warehouse-{compiler}-{optimize}'
            report = work / 'build.json'
            args = [prime, 'own-program-compile', 'stock.prime', 'warehouse.prime',
                    '--entry', 'warehouse.main', '--exe', exe, '--compiler', compiler,
                    '--out', report]
            if optimize:
                args += ['--optimize']
            result = json.loads(invoke(args, work).stdout)
            assert result['ok'] is True and json.loads(report.read_text()) == result
            for count in (0, 12, 1000):
                expected = 5 * count * (count - 1) // 2 + 10 * count
                run = invoke([exe, count], work)
                assert run.stdout == f'EFFECTS:\nRESULT:I:{expected}\n'
