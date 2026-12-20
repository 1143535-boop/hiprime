import ast
from pathlib import Path
import subprocess
import sys
import pytest
ROOT=Path(__file__).resolve().parents[1]

def test_no_removable_asserts_in_owned_modules():
    for path in (ROOT/'compiler_lab').rglob('*.py'):
        if 'vendor' not in path.parts:
            assert not any(isinstance(n,ast.Assert) for n in ast.walk(ast.parse(path.read_text()))), path

@pytest.mark.parametrize('flags',[[],['-O'],['-OO']])
def test_false_math_cannot_prove(flags):
    code='''from compiler_lab import r3_05b_final_validation as v
v.radix_stability=lambda *args: {'valuations':{str(p):-999 for p in (2,3,5,7,11,13,17,19,23,29,31,37)}}
try:
    v.run()
except AssertionError:
    print('REJECTED')
else:
    raise RuntimeError('false proof accepted')
'''
    r=subprocess.run([sys.executable,*flags,'-c',code],cwd=ROOT,capture_output=True,text=True,check=True)
    assert r.stdout.strip()=='REJECTED'
