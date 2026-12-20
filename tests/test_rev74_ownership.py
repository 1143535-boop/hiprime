import pytest
from compiler_lab.own_language_program import compile_own_program

@pytest.mark.parametrize('body,code', [
 ('mut v: Vec<Int> = Vec(10,20); w: Vec<Int> = v; return w[0]', 'VEC_COPY_FORBIDDEN'),
 ('mut v: Vec<Int> = Vec(10,20); s: Slice<Int> = v.slice(0,1); t: Slice<Int> = s; return t[0]', 'SLICE_COPY_FORBIDDEN'),
 ('mut v: Vec<Int> = Vec(10,20); w: Vec<Int> = Vec(30); v = w; return v[0]', 'COLLECTION_ASSIGNMENT_UNSUPPORTED'),
])
def test_unsupported_ownership(body,code):
    r=compile_own_program({'app.own':'module app\nexport fn main(x:Int)->Int { '+body+' }'},'app.main')
    assert not r.accepted
    assert code in str(r.diagnostics)
