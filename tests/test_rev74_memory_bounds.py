import shutil
import subprocess
from compiler_lab.own_language_program import compile_own_program, compile_program_artifact


def test_slice_range_overflow(tmp_path):
    src = '''module app
export fn main(x:Int)->Int { mut v: Vec<Int> = Vec(10,20); s: Slice<Int> = v.slice(x,1); y:Int = s[0]; s.release(); return y }
'''
    r = compile_own_program({'app.own':src}, 'app.main')
    assert r.accepted, r.diagnostics
    c = compile_program_artifact(r.artifact, shutil.which('cc'), tmp_path)
    assert c['ok'], c
    for x in ('9223372036854775807', '-1', '2'):
        p = subprocess.run([c['exe'], x], capture_output=True, text=True, timeout=5)
        assert p.returncode != 0 and 'INDEX_ERROR' in p.stderr
    p = subprocess.run([c['exe'], '1'], capture_output=True, text=True, timeout=5)
    assert p.returncode == 0 and 'RESULT:I:20' in p.stdout
