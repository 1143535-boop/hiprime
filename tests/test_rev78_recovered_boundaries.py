import pytest
from compiler_lab.own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, run_program_case,
)
from compiler_lab.own_language_e2e import compile_own_source, eval_source_ast_function
from compiler_lab.cfg_ssa import eval_semantic_function, eval_cfg

EVALUATORS = (eval_ast_program, eval_semantic_program, eval_cfg_program)


@pytest.mark.parametrize('body,expected', [
    ('if xs.sum()>4 { return 1 } else { return 0 }', 1),
    ('return flag(xs.sum()>4)', 1),
    ('return pair(xs.sum()>4,xs.count())', 12),
    ('return pair(x>0,xs.sum())', 15),
    ('b:Bool = xs.sum()==5; return flag(b)', 1),
    ('return flag((xs.sum()>4)==true)', 1),
    ('if xs.sum()<4 { return 1 } else { return 0 }', 0),
])
def test_collection_comparison_contexts(body, expected):
    source = '''module app
fn flag(b:Bool)->Int { if b { return 1 } else { return 0 } }
fn pair(b:Bool,n:Int)->Int { return flag(b)*10+n }
export fn main(x:Int)->Int { xs:Vec<Int> = Vec(x,3); BODY }
'''.replace('BODY',body)
    r=compile_own_program({'app':source},'app.main')
    assert r.accepted, (r.diagnostics,r.unsupported)
    for ev in EVALUATORS:
        assert ev(r,{'x':2}) == expected
    ccs=available_program_compilers(limit=1)
    assert ccs
    native=run_program_case(r,{'x':2},ccs[0])
    assert native['ok'] and native['executable']==expected,native


@pytest.mark.parametrize('value,error', [(2**63,OverflowError),(-2**63-1,OverflowError),(True,TypeError),(1.5,TypeError)])
def test_int_parameter_bounds(value,error):
    src='fn main(x:Int)->Int { return x }'
    linked=compile_own_program({'app':'module app\nexport '+src},'app.main')
    single=compile_own_source(src)
    assert linked.accepted and single.accepted
    args={'x':value}
    for ev in EVALUATORS:
        with pytest.raises(error): ev(linked,args)
    for ev,fn in [(eval_source_ast_function,single.frontend.module.functions[0]),(eval_semantic_function,single.frontend.semantic_functions[0]),(eval_cfg,single.cfg)]:
        with pytest.raises(error): ev(fn,args)
    for bound in [-2**63,2**63-1]:
        for ev in EVALUATORS: assert ev(linked,{'x':bound})==bound


def test_comparison_does_not_bypass_borrow():
    r=compile_own_program({'app':'''module app
export fn main()->Int { mut xs:Vec<Int> = Vec(1,2); s:MutSlice<Int> = xs.sliceMut(0,2); if xs.sum()>0 { return 1 } else { return 0 } }
'''},'app.main')
    assert not r.accepted and 'SLICE_BORROW_CONFLICT' in {d.code for d in r.diagnostics}
