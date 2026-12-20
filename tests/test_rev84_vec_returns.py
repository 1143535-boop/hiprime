"""Finite synchronous owned Vec results across linked AST/IR/CFG/C11."""
from pathlib import Path
import shutil
import subprocess
import pytest
from compiler_lab.own_language_program import compile_own_program
from compiler_lab.optimizer import optimize_program_report
from test_rev81_vec_borrow_calls import check

ROOT=Path(__file__).resolve().parents[1]
DEFS='''module app
fn make(x:Int)->Vec<Int> { return Vec(x,2) }
fn empty()->Vec<Int> { return Vec() }
fn forward(take v:Vec<Int>)->Vec<Int> { return v }
fn relay(x:Int)->Vec<Int> { return make(x) }
fn fresh(v:Vec<Int>)->Vec<Int> { return Vec(v[0],9) }
fn update(mut v:Vec<Int>)->Vec<Int> { v.push(5); return Vec(v[0],v[2]) }
fn select(x:Int)->Vec<Int> { if x>0 { v:=Vec(3); return v } else { return Vec(4) } }
fn consume(take v:Vec<Int>)->Int { return v.sum() }
'''

def compile_body(body, extra=''):
    return compile_own_program({'app':DEFS+extra+'\nexport fn main(x:Int)->Int { '+body+' }'},'app.main')

@pytest.mark.parametrize('body,x,expected',[
    ('v:=make(x); return v.sum()',4,6),
    ('v:=empty(); return v.len()',0,0),
    ('v:=relay(x); return v.count()',4,2),
    ('v:=make(x); w:=forward(v); return w.sum()',4,6),
    ('v:=make(x); w:=fresh(v); return w.sum()+v.sum()',4,19),
    ('mut v:Vec<Int> = make(x); w:=update(v); return w.sum()+v.sum()',4,20),
    ('v:=select(x); return v.sum()',0,4),
    ('v:=select(x); return v.sum()',1,3),
    ('mut v:Vec<Int> = make(x); y:=consume(v); v=relay(y); return v.sum()',4,8),
    ('mut v:Vec<Int> = make(x); v=forward(v); return v.sum()',4,6),
    ('mut i:Int = 0; mut total:Int = 0; while i<x { v:=make(i); total=total+v.sum(); i=i+1 }; return total',5,20),
    ('mut v:Vec<Int> = make(1); mut i:Int = 0; while i<x { v=forward(v); v.push(i); i=i+1 }; return v.sum()',5,13),
    ('v:=make(x); w:=with_other(v); return w.sum()',4,6),
])
def test_owned_returns(body,x,expected):
    r=compile_body(body,'fn with_other(take v:Vec<Int>)->Vec<Int> { other:=Vec(10,20); return v }\n')
    check(r,{'x':x},expected)
    optimized,_=optimize_program_report(r)
    check(optimized,{'x':x},expected)

@pytest.mark.parametrize('body,extra,code',[
    ('return 0','fn invalid(v:Vec<Int>)->Vec<Int> { return v }','VEC_RETURN_REQUIRES_OWNER'),
    ('return 0','fn invalid(mut v:Vec<Int>)->Vec<Int> { return v }','VEC_RETURN_REQUIRES_OWNER'),
    ('return 0','fn invalid()->Vec<Int> { v:=Vec(1); s:Slice<Int> = v.slice(0,1); return v }','VEC_RETURN_BORROW_CONFLICT'),
    ('return 0','fn invalid()->Vec<Int> { mut v:Vec<Int> = Vec(1); s:MutSlice<Int> = v.sliceMut(0,1); return v }','VEC_RETURN_BORROW_CONFLICT'),
    ('v:=make(x); w:=forward(v); return v.len()','','VEC_USE_AFTER_MOVE'),
    ('v:=make(x); w:=v; return w.len()','','VEC_COPY_FORBIDDEN'),
    ('mut v:Vec<Int> = make(x); w:=make(2); v=w; return v.len()','','COLLECTION_ASSIGNMENT_UNSUPPORTED'),
    ('return consume(consume(Vec(1)))','','VEC_CALL_REQUIRES_BINDING'),
])
def test_rejections(body,extra,code):
    r=compile_body(body,extra+'\n')
    assert not r.accepted and code in {d.code for d in r.diagnostics}, (r.diagnostics,r.unsupported)


def test_module_return():
    r=compile_own_program({'lib':'module lib\nexport fn make(x:Int)->Vec<Int> { return Vec(x,4) }', 'app':'module app\nimport lib\nexport fn main(x:Int)->Int { v:=lib.make(x); return v.sum() }'},'app.main')
    check(r,{'x':5},9)


def test_native_factory_sanitized(tmp_path):
    clang=shutil.which('clang')
    assert clang
    src=(ROOT/'examples/rev84_apps/batch_factory.prime').read_text()
    r=compile_own_program({'batch_factory':src},'batch_factory.main')
    check(r,{'count':12},252)
    optimized,_=optimize_program_report(r)
    for tag,report in [('normal',r),('optimized',optimized)]:
        c=tmp_path/(tag+'.c'); exe=tmp_path/tag
        c.write_text(report.artifact.source)
        subprocess.run([clang,'-fsanitize=address,undefined','-g',str(c),'-o',str(exe)],check=True,capture_output=True)
        for count in (0,12,1000):
            run=subprocess.run([str(exe),str(count)],capture_output=True,text=True,timeout=10)
            assert run.returncode==0 and not run.stderr and f'RESULT:I:{count*(count+9)}\n' in run.stdout,(run.stdout,run.stderr)
