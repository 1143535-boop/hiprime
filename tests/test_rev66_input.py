from pathlib import Path
import subprocess
import pytest
from compiler_lab.own_language_e2e import build_own_executable
from compiler_lab.own_language_program import build_own_program_executable, available_program_compilers

@pytest.mark.parametrize('compiler', available_program_compilers())
@pytest.mark.parametrize('program', [False, True])
def test_integer_process_abi(tmp_path, compiler, program):
    exe = tmp_path / 'app'
    src = 'fn main(x:Int)->Int { return x }'
    if program:
        result = build_own_program_executable({'app': 'module app\nexport '+src}, 'app.main', exe, compiler=compiler)
    else:
        result = build_own_executable(src, exe, compiler=compiler)
    assert result['ok'], result
    for arg in ['', ' ', '+', '-', 'abc', '1x', '9223372036854775808', '-9223372036854775809']:
        p = subprocess.run([str(exe), arg], capture_output=True, text=True, timeout=5)
        assert p.returncode == 65, (arg,p)
        assert 'RESULT:' not in p.stdout
    for arg, expected in [('0',0), ('-1',-1), ('+42',42), ('9223372036854775807',9223372036854775807), ('-9223372036854775808',-9223372036854775808)]:
        p = subprocess.run([str(exe),arg],capture_output=True,text=True,timeout=5)
        assert p.returncode == 0 and f'RESULT:I:{expected}\n' in p.stdout, p
