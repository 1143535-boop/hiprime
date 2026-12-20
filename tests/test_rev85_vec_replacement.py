"""Stable live-owner replacement and single-argument fresh-owner transfer."""
from pathlib import Path
import shutil
import subprocess
import pytest
from compiler_lab.own_language_program import compile_own_program
from compiler_lab.optimizer import optimize_program_report
from test_rev81_vec_borrow_calls import check
from test_rev84_vec_returns import compile_body

ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('body,x,expected',[
    ('mut v:Vec<Int> = Vec(10,20); v=Vec(30); return v[0]',0,30),
    ('mut v:Vec<Int> = Vec(1); v=Vec(2); return 0',0,0),
    ('mut v:Vec<Int> = make(x); v=make(2); return v.len()',3,2),
    ('mut v:Vec<Int> = Vec(4,5); v=Vec(v[0],v[1]+1); return v.sum()',0,10),
    ('mut v:Vec<Int> = make(x); v=fresh(v); return v.sum()',4,13),
    ('mut v:Vec<Int> = make(x); v=update(v); return v.sum()',4,9),
    ('mut v:Vec<Int> = Vec(1); v=Vec(); return v.len()',0,0),
    ('mut v:Vec<Int> = Vec(1); if x>0 { v=Vec(2) }; return v.sum()',1,2),
    ('mut v:Vec<Int> = Vec(1); if x>0 { v=Vec(2) }; return v.sum()',0,1),
    ('mut v:Vec<Int> = Vec(1); mut i:Int = 0; while i<x { v=Vec(v[0]+1); i=i+1 }; return v[0]',7,8),
    ('mut v:Vec<Int> = Vec(1); s:Slice<Int> = v.slice(0,1); s.release(); v=Vec(7); return v[0]',0,7),
    ('return consume(Vec(1))',0,1),
    ('return consume(make(x))',5,7),
    ('return consume(forward(make(x)))',5,7),
    ('v:=make(x); w:=forward(forward(v)); return w.sum()',5,7),
    ('mut v:Vec<Int> = make(x); v=forward(forward(v)); return v.sum()',5,7),
    ('return consume(Vec())',0,0),
])
def test_accepted(body,x,expected):
    report=compile_body(body)
    check(report,{'x':x},expected)
    optimized,_=optimize_program_report(report)
    check(optimized,{'x':x},expected)

@pytest.mark.parametrize('body,extra,code',[
    ('v:=make(x); v=make(2); return 0','','MUTATE_IMMUTABLE'),
    ('mut v:Vec<Int> = make(x); s:Slice<Int> = v.slice(0,1); v=Vec(2); return 0','','VEC_MUTATE_WHILE_BORROWED'),
    ('mut v:Vec<Int> = make(x); s:MutSlice<Int> = v.sliceMut(0,1); v=Vec(2); return 0','','VEC_MUTATE_WHILE_BORROWED'),
    ('v:=make(x); w:=forward(forward(v)); return v.len()','','VEC_USE_AFTER_MOVE'),
    ('return 0','fn illegal(mut v:Vec<Int>)->Int { v=Vec(1); return 0 }','COLLECTION_ASSIGNMENT_UNSUPPORTED'),
    ('return 0','fn illegal(mut v:Vec<Int>)->Int { return consume(forward(v)) }','VEC_TAKE_REQUIRES_OWNER'),
    ('mut v:Vec<Int> = make(x); for item in v { v=Vec(item) }; return 0','','VEC_MUTATE_WHILE_BORROWED'),
])
def test_rejected(body,extra,code):
    report=compile_body(body,extra+'\n')
    assert not report.accepted and code in {d.code for d in report.diagnostics}, (report.diagnostics,report.unsupported)


def test_sanitized(tmp_path):
    src=(ROOT/'examples/rev85_apps/rolling_batch.prime').read_text()
    r=compile_own_program({'rolling_batch':src},'rolling_batch.main')
    check(r,{'count':12},90)
    optimized,_=optimize_program_report(r)
    clang=shutil.which('clang')
    assert clang
    for tag,report in [('normal',r),('optimized',optimized)]:
        c=tmp_path/(tag+'.c'); exe=tmp_path/tag
        c.write_text(report.artifact.source)
        subprocess.run([clang,'-fsanitize=address,undefined','-g',str(c),'-o',str(exe)],check=True,capture_output=True)
        for count in (0,12,1000):
            run=subprocess.run([str(exe),str(count)],capture_output=True,text=True,timeout=10)
            assert run.returncode==0 and not run.stderr and f'RESULT:I:{count*(count+3)//2}\n' in run.stdout,(run.stdout,run.stderr)


def test_multi_argument_fresh_supported_since_rev86():
    report=compile_body('return pair(make(x),1)','fn pair(take v:Vec<Int>,x:Int)->Int { return v.len()+x }\n')
    check(report,{'x':5},3)
