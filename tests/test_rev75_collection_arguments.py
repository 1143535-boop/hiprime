import pytest
from compiler_lab.own_language_program import (compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program, available_program_compilers, run_program_case)

@pytest.mark.parametrize('expr,expected', [('foo(xs.sum())',10), ('foo(xs.sum()+xs.count())',14), ('foo(foo(xs.count()))',8)])
def test_single_argument(expr, expected):
    r = compile_own_program({'app': 'module app\nfn foo(x:Int)->Int { return x*2 }\nexport fn main()->Int { xs:Vec<Int> = Vec(2,3); return '+expr+' }'}, 'app.main')
    assert r.accepted, (r.diagnostics, r.unsupported)
    for ev in (eval_ast_program, eval_semantic_program, eval_cfg_program):
        assert ev(r,{}) == expected
    for c in available_program_compilers(limit=2):
        result = run_program_case(r,{},c)
        assert result['ok'] and result['executable']==expected, result

def test_wrong_argument_type():
    r = compile_own_program({'app':'module app\nfn foo(x:Bool)->Int { return 1 }\nexport fn main()->Int { xs:Vec<Int> = Vec(2,3); return foo(xs.sum()) }'}, 'app.main')
    assert not r.accepted
    assert 'CALL_TYPE_MISMATCH' in {d.code for d in r.diagnostics}
