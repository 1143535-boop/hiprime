"""Ordered independent fresh-owner and scalar argument composition."""
import pytest
from compiler_lab.optimizer import optimize_program_report
from test_rev81_vec_borrow_calls import check
from test_rev84_vec_returns import compile_body

EXTRA = '''
fn pair(take a:Vec<Int>,take b:Vec<Int>)->Int { return a.sum()*10+b.sum() }
fn mix(take a:Vec<Int>,x:Int,take b:Vec<Int>)->Int { return a.sum()*100+x*10+b.sum() }
fn borrow_mix(mut a:Vec<Int>,take b:Vec<Int>,x:Int)->Int { a.push(x); return a.sum()+b.sum() }
fn pop_other(mut a:Vec<Int>)->Int { return a.pop() }
fn scalar(x:Int)->Int { return x+1 }
fn choose(take a:Vec<Int>,flag:Bool)->Int { if flag { return a.sum() }; return 0 }
fn flag(take a:Vec<Int>)->Bool { return a.len()>0 }
'''

@pytest.mark.parametrize('body,x,expected',[
    ('return pair(make(x),Vec(3))',5,73),
    ('return pair(Vec(),Vec())',0,0),
    ('a:=make(x); b:=make(3); return pair(forward(a),forward(b))',5,75),
    ('a:=make(x); return pair(a,make(4))',5,76),
    ('a:=make(x); return pair(make(4),a)',5,67),
    ('return mix(make(x),scalar(3),Vec(5))',5,745),
    ('return mix(make(x),consume(Vec(4)),Vec(5))',5,745),
    ('return choose(Vec(3),flag(Vec(1)))',0,3),
    ('return choose(Vec(3),flag(Vec()))',0,0),
    ('mut v:Vec<Int> = Vec(2,3); return mix(Vec(v.pop()),v.pop(),Vec(4))',0,324),
    ('mut v:Vec<Int> = Vec(2,3); return mix(Vec(4),pop_other(v),Vec(v.pop()))',0,432),
    ('mut a:Vec<Int> = Vec(1); mut b:Vec<Int> = Vec(2,3); r:=borrow_mix(a,Vec(4),pop_other(b)); return r+a.len()+b.len()',0,11),
    ('mut a:Vec<Int> = Vec(1); b:=Vec(3); return borrow_mix(a,forward(b),scalar(4))',0,9),
    ('mut i:Int = 0; mut t:Int = 0; while i<x { t=t+1; y:=pair(make(i),Vec(i)); t=t+y; i=i+1 }; return t',4,150),
])
def test_composed(body,x,expected):
    r=compile_body(body,EXTRA)
    check(r,{'x':x},expected)
    optimized,_=optimize_program_report(r)
    check(optimized,{'x':x},expected)

@pytest.mark.parametrize('body,code',[
    ('v:=make(x); return pair(v,forward(v))','VEC_CALL_ALIAS_CONFLICT'),
    ('v:=make(x); return pair(forward(v),v)','VEC_CALL_ALIAS_CONFLICT'),
    ('v:=make(x); return pair(forward(v),forward(v))','VEC_USE_AFTER_MOVE'),
    ('v:=make(x); return mix(Vec(1),consume(v),forward(v))','VEC_USE_AFTER_MOVE'),
    ('v:=make(x); r:=pair(forward(v),Vec(3)); return v.len()','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = make(x); return borrow_mix(v,Vec(2),pop_other(v))','borrow_call_scalar_argument'),
    ('mut v:Vec<Int> = make(x); return borrow_mix(v,forward(v),1)','VEC_CALL_ALIAS_CONFLICT'),
    ('v:=make(x); s:Slice<Int> = v.slice(0,1); return pair(forward(v),Vec(1))','VEC_CALL_BORROW_CONFLICT'),
    ('v:=make(x); s:Slice<Int> = v.slice(0,1); return mix(v,s[0],Vec(1))','borrow_call_scalar_argument'),
])
def test_conflicts(body,code):
    r=compile_body(body,EXTRA)
    assert not r.accepted and code in ({d.code for d in r.diagnostics}|{d['kind'] for d in r.unsupported}), (r.diagnostics,r.unsupported)


def test_cross_module_composed():
    from compiler_lab.own_language_program import compile_own_program
    sources = {
        'lib': 'module lib\nexport fn make(x:Int)->Vec<Int> { return Vec(x,2) }\nexport fn merge(take a:Vec<Int>,take b:Vec<Int>)->Int { return a.sum()*10+b.sum() }',
        'app': 'module app\nimport lib\nexport fn main(x:Int)->Int { return lib.merge(lib.make(x),lib.make(3)) }',
    }
    report=compile_own_program(sources,'app.main')
    check(report,{'x':5},75)
    optimized,_=optimize_program_report(report)
    check(optimized,{'x':5},75)
