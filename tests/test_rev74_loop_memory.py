import shutil
import subprocess
import pytest
from compiler_lab.own_language_program import compile_own_program

@pytest.mark.parametrize('count', [0, 100, 10000])
def test_loop_vec_lifetime(tmp_path, count):
    clang = shutil.which('clang')
    if not clang:
        pytest.skip('clang required for sanitizer regression')
    source = 'module app\nexport fn main(x:Int)->Int { mut i:Int = 0; while i < x { v: Vec<Int> = Vec(10,20); i = i + v[0] }; return i }'
    report = compile_own_program({'app.own': source}, 'app.main')
    assert report.accepted, report.diagnostics
    c = tmp_path / 'program.c'
    exe = tmp_path / 'program'
    c.write_text(report.artifact.source)
    subprocess.run([clang, '-fsanitize=address,undefined', '-g', str(c), '-o', str(exe)], check=True, capture_output=True)
    run = subprocess.run([str(exe), str(count)], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0, run.stderr
    assert f'RESULT:I:{count}\n' in run.stdout
    assert not run.stderr
