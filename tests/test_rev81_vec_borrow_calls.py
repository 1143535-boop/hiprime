from pathlib import Path
import pytest
from compiler_lab.own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, run_program_case,
)

ROOT = Path(__file__).resolve().parents[1]
DEFS = '''module app
fn total(v:Vec<Int>)->Int { return v.sum() }
fn duplicate(a:Vec<Int>,b:Vec<Int>)->Int { return a.sum()+b.sum() }
fn add(mut v:Vec<Int>,x:Int)->Int { v.push(x); return total(v) }
fn pop(mut v:Vec<Int>)->Int { return v.pop() }
fn both(mut a:Vec<Int>,b:Vec<Int>)->Int { a.push(9); return a.sum()+b.sum() }
fn forward(mut v:Vec<Int>,x:Int)->Int { return add(v,x) }
'''


def compile_body(body, extra=''):
    return compile_own_program({'app': DEFS+extra+'\nexport fn main()->Int { '+body+' }'}, 'app.main')


def check(report, args, expected):
    assert report.accepted, (report.diagnostics, report.unsupported)
    for ev in (eval_ast_program, eval_semantic_program, eval_cfg_program):
        assert ev(report,args) == expected
    ccs=available_program_compilers(limit=2)
    assert ccs
    for cc in ccs:
        result=run_program_case(report,args,cc)
        assert result['ok'] and result['executable']==expected, result


@pytest.mark.parametrize('body,expected', [
    ('v:Vec<Int> = Vec(1,2); return duplicate(v,v)',6),
    ('mut v:Vec<Int> = Vec(1,2,3,4); y:=add(v,5); return y+total(v)',30),
    ('mut v:Vec<Int> = Vec(1,2,3,4); y:=forward(v,6); return y+v[4]',22),
    ('mut v:Vec<Int> = Vec(1,2); w:Vec<Int> = Vec(5); y:=both(v,w); return y+v.len()',20),
    ('mut v:Vec<Int> = Vec(1,2); s:Slice<Int> = v.slice(0,1); return total(v)+s[0]',4),
    ('mut v:Vec<Int> = Vec(1,2); s:Slice<Int> = v.slice(0,1); s.release(); return add(v,3)+v.len()',9),
    ('mut v:Vec<Int> = Vec(1,2); mut i:Int = 0; while i<3 { y:=add(v,i); i=i+1 }; return total(v)',6),
    ('mut v:Vec<Int> = Vec(1,2); if true { y:=add(v,3) }; return pop(v)+total(v)',6),
    ('mut v:Vec<Int> = Vec(1,2); return pop(v)*10+total(v)',21),
    ('mut v:Vec<Int> = Vec(1,2); return total(v)*10+pop(v)',32),
    ('mut v:Vec<Int> = Vec(); return add(v,2+3)+v[0]',10),
])
def test_vec_calls(body,expected):
    check(compile_body(body),{},expected)


@pytest.mark.parametrize('body,code', [
    ('v:Vec<Int> = Vec(1); return add(v,2)','MUTATE_IMMUTABLE'),
    ('mut v:Vec<Int> = Vec(1); return both(v,v)','VEC_CALL_ALIAS_CONFLICT'),
    ('mut v:Vec<Int> = Vec(1); s:Slice<Int> = v.slice(0,1); return add(v,2)','VEC_CALL_BORROW_CONFLICT'),
    ('mut v:Vec<Int> = Vec(1); s:MutSlice<Int> = v.sliceMut(0,1); return total(v)','VEC_CALL_BORROW_CONFLICT'),
    ('mut v:Vec<Int> = Vec(1); for x in v { y:=add(v,x) }; return 0','VEC_CALL_BORROW_CONFLICT'),
    ('return total(Vec(1,2))','VEC_CALL_REQUIRES_BINDING'),
])
def test_borrow_rejections(body,code):
    r=compile_body(body)
    assert not r.accepted and code in {d.code for d in r.diagnostics}, (r.diagnostics,r.unsupported)


def test_read_parameter_cannot_forward_mutably():
    r=compile_body('return 0','fn illegal(v:Vec<Int>)->Int { return add(v,1) }\n')
    assert not r.accepted and 'MUTATE_IMMUTABLE' in {d.code for d in r.diagnostics}


def test_take_supported_since_rev82():
    r=compile_body('mut v:Vec<Int> = Vec(1); return consume(v)','fn consume(take v:Vec<Int>)->Int { return v.len() }\n')
    check(r,{},1)


def test_effectful_scalar_argument_still_deferred():
    r=compile_body('mut v:Vec<Int> = Vec(1); return add(v,pop(v))')
    assert not r.accepted and 'borrow_call_scalar_argument' in {x['kind'] for x in r.unsupported}


def test_cross_module_mutation():
    sources={'stock':'module stock\nexport fn add(mut v:Vec<Int>,x:Int)->Int { v.push(x); return v.sum() }',
             'app':'module app\nimport stock\nexport fn main()->Int { mut v:Vec<Int> = Vec(1,2,3,4); y:=stock.add(v,5); return y+v[4] }'}
    check(compile_own_program(sources,'app.main'),{},20)


@pytest.mark.parametrize('amount,expected', [(0,22),(5,42),(11,66)])
def test_application(amount,expected):
    src=(ROOT/'examples/rev81_apps/warehouse.prime').read_text()
    check(compile_own_program({'warehouse':src},'warehouse.main'),{'amount':amount},expected)
