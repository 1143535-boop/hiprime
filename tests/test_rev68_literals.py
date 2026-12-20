import subprocess
import pytest
from compiler_lab.own_language_e2e import build_own_executable
from compiler_lab.own_language_program import build_own_program_executable
from compiler_lab.wasm_backend import _const_value
from compiler_lab.c11_checked_int import c11_int_literal

@pytest.mark.parametrize('program',[False,True])
@pytest.mark.parametrize('n',[-2**63,2**63-1,2**63,-2**63-1])
def test_native_literal(tmp_path,program,n):
    src=f'fn main()->Int {{ return {n} }}'
    exe=tmp_path/'app'
    out=build_own_program_executable({'app':'module app\nexport '+src},'app.main',exe) if program else build_own_executable(src,exe)
    if not -2**63<=n<2**63:
        assert not out['ok'],out
    else:
        assert out['ok'],out
        p=subprocess.run([str(exe)],capture_output=True,text=True,timeout=5)
        assert p.returncode==0 and f'RESULT:I:{n}\n' in p.stdout,p

@pytest.mark.parametrize('n',[-2**63,2**63-1,2**63,-2**63-1])
def test_wasm_literal(n):
    if -2**63<=n<2**63:
        assert _const_value(n,'Int')==str(n)
    else:
        with pytest.raises(ValueError): _const_value(n,'Int')
        with pytest.raises(ValueError): c11_int_literal(n)
