import pytest
from compiler_lab.own_language_program import compile_own_program

@pytest.mark.parametrize('body,code', [
 ('if x > 0 { s.release() } else { v.push(3) }; return 0','VEC_MUTATE_WHILE_BORROWED'),
 ('if x > 0 { s.release() }; v.push(3); return 0','VEC_MUTATE_WHILE_BORROWED'),
 ('if x > 0 { s.release() } else { s.release() }; v.push(3); return v[0]',None),
 ('if x > 0 { s.release() }; return s[0]','SLICE_USE_AFTER_RELEASE'),
 ('while x > 0 { s.release() }; return 0','SLICE_LOOP_STATE_CHANGE'),
 ('s.release(); return s.len()','SLICE_USE_AFTER_RELEASE'),
])
def test_branch_borrows(body,code):
    r=compile_own_program({'app.own':'module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(10,20); s: Slice<Int> = v.slice(0,1); '+body+' }'},'app.main')
    assert r.accepted == (code is None), r.diagnostics
    if code: assert code in str(r.diagnostics)
