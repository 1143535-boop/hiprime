from pathlib import Path
import subprocess
import pytest
from compiler_lab.own_language_e2e import build_own_executable
from compiler_lab.own_language_program import build_own_program_executable, available_program_compilers

@pytest.mark.parametrize('compiler', available_program_compilers())
@pytest.mark.parametrize('program', [False, True])
@pytest.mark.parametrize('op,cases', [('+',[(2**63-1,1),(-2**63,-1)]),('-', [(-2**63,1),(2**63-1,-1)]),('*', [(-2**63,-1),(-1,-2**63),(2**62,2),(-2**62,3),(-2**62,-3)])])
def test_checked_arithmetic(tmp_path, compiler, program, op, cases):
    exe=tmp_path/'app'
    src=f'fn main(x:Int,y:Int)->Int {{ return x {op} y }}'
    result=build_own_program_executable({'app':'module app\nexport '+src},'app.main',exe,compiler=compiler) if program else build_own_executable(src,exe,compiler=compiler)
    assert result['ok'],result
    for a,b in cases:
        p=subprocess.run([str(exe),str(a),str(b)],capture_output=True,text=True,timeout=5)
        assert p.returncode != 0 and 'INT64_OVERFLOW' in p.stderr and 'RESULT:' not in p.stdout,p
    for a,b in [(0,-2**63),(-1,1),(2,3),(-2,-3)]:
        expected={'+':a+b,'-':a-b,'*':a*b}[op]
        if -2**63<=expected<2**63:
            p=subprocess.run([str(exe),str(a),str(b)],capture_output=True,text=True,timeout=5)
            assert p.returncode==0 and f'RESULT:I:{expected}\n' in p.stdout,p
