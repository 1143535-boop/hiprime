import pytest
from compiler_lab.own_language_program import compile_own_program, available_program_compilers, run_program_case

@pytest.mark.parametrize('body,expected', [
 ('if x > 0 { s: Slice<Int> = v.slice(0,1) }; v.push(3); return v.len()',3),
 ('if x > 0 { s: MutSlice<Int> = v.sliceMut(0,1) }; v.push(3); return v.len()',3),
 ('mut i:Int = 0; while i < x { s: Slice<Int> = v.slice(0,1); i = i + s[0] }; v.push(3); return v.len()',3),
 ('for n in v { if n > 0 { s: Slice<Int> = v.slice(0,1) } }; v.push(3); return v.len()',3),
 ('for n in v { if n > 0 { s: Slice<Int> = v.slice(0,1) }; v.push(3) }; return 0',None),
])
def test_scope_borrows(body,expected):
    r=compile_own_program({'app.own':'module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(10,20); '+body+' }'},'app.main')
    if expected is None:
        assert not r.accepted and 'VEC_MUTATE_WHILE_BORROWED' in str(r.diagnostics)
    else:
        assert r.accepted, (r.diagnostics,r.unsupported)
        for x in (0,20):
            result=run_program_case(r,{'x':x},available_program_compilers(limit=1)[0])
            assert result['ok'] and result['executable']==expected,result
