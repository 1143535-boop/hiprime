from pathlib import Path
import sys
import json
import subprocess
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab import research_math as m
from compiler_lab.r3_05_validation import direct_cube, crt_oracle, native_q4


def test_exact_cube_and_fraction():
    v = [0,-1,2,4,0,9,-2,7]
    assert tuple(fn(v) for fn in (m.mobius,m.zeta,m.walsh,m.banzhaf,m.adjacency,m.laplacian)) == direct_cube(v)
    assert m.zeta(m.mobius(v)) == v
    assert m.walsh(m.walsh(v)) == [8*x for x in v]
    assert m.execute({'op':'banzhaf','values':[0,0,0,1]})['result'] == [{'numerator':1,'denominator':2}]*2


def test_large_exact_values_and_dimension_boundary():
    n = 1<<m.MAX_DIMENSION
    v = [m.MAX_COEFFICIENT]*n
    w = m.walsh(v)
    assert w == [n*m.MAX_COEFFICIENT]+[0]*(n-1)
    assert v == [m.MAX_COEFFICIENT]*n
    assert m.neighbors(12,0,[1,2]) == [1<<i for i in range(2,12)]
    assert m.adjacency([1]*n) == [12]*n
    assert m.laplacian([1]*n) == [0]*n


@pytest.mark.parametrize('base,height,digits', [(2,5,64),(3,100,64),(10,0,8),(10,2,64),(5,100,64),(999999999,10**9,64)])
def test_tetration(base,height,digits):
    assert m.tetration_mod10(base,height,digits)==crt_oracle(base,height,10**digits)


def test_consecutive_suffix_is_censored():
    assert m.matching_suffix(3,100,8)['at_least'] is True
    assert m.matching_suffix(2,0,8)['matching_digits'] == 0
    assert m.matching_suffix(3,100,8)['scope'] == 'consecutive tower suffix only'


def test_cli_and_invalid_requests(tmp_path):
    p=tmp_path/'request.json'
    p.write_text('{"op":"walsh","values":[0,1,1,2]}')
    cmd=[sys.executable,str(ROOT/'prime.py'),'research-math',str(p)]
    r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
    assert r.returncode==0 and json.loads(r.stdout)['result']==[4,-2,-2,0]
    for payload in ('{"op":"walsh","values":[1,2,3]}','{"op":"walsh","op":"zeta","values":[1]}','{"op":"walsh","values":[true]}','{"op":"tetration_mod10","base":3,"height":1,"digits":65}'):
        p.write_text(payload)
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=10)
        assert r.returncode==1 and json.loads(r.stdout)['ok'] is False
    p.write_text(' '*262145)
    assert m.request_file(p)['ok'] is False


def test_native_q4():
    assert native_q4()==648
