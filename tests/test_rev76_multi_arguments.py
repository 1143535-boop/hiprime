import pytest
from compiler_lab.own_language_program import compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program, available_program_compilers, run_program_case

@pytest.mark.parametrize('expr,expected', [('foo(xs.sum(),xs.count())',52),('foo(xs.count()+1,xs.sum())',35),('foo(7,xs.count())',72)])
def test_multiple(expr,expected):
    r=compile_own_program({'app':'module app\nfn foo(a:Int,b:Int)->Int { return a*10+b }\nexport fn main()->Int { xs:Vec<Int> = Vec(2,3); return '+expr+' }'},'app.main')
    assert r.accepted,(r.diagnostics,r.unsupported)
    for ev in (eval_ast_program,eval_semantic_program,eval_cfg_program):
        assert ev(r,{})==expected
    for c in available_program_compilers(limit=2):
        result=run_program_case(r,{},c)
        assert result['ok'] and result['executable']==expected,result

@pytest.mark.parametrize('outer,expected', [('twice',104), ('positive',1)])
def test_multiple_nested_in_single_argument(outer,expected):
    source = '''module app
fn foo(a:Int,b:Int)->Int { return a*10+b }
fn twice(a:Int)->Int { return a*2 }
fn is_positive(a:Int)->Bool { return a>0 }
fn as_int(a:Bool)->Int { if a { return 1 } else { return 0 } }
export fn main()->Int { xs:Vec<Int> = Vec(2,3); return EXPR }
'''
    expr = 'twice(foo(xs.sum(),xs.count()))' if outer == 'twice' else 'as_int(is_positive(foo(xs.sum(),xs.count())))'
    r=compile_own_program({'app':source.replace('EXPR',expr)},'app.main')
    assert r.accepted,(r.diagnostics,r.unsupported)
    for ev in (eval_ast_program,eval_semantic_program,eval_cfg_program):
        assert ev(r,{})==expected
    compilers=available_program_compilers(limit=2)
    assert compilers
    for c in compilers:
        result=run_program_case(r,{},c)
        assert result['ok'] and result['executable']==expected,result
