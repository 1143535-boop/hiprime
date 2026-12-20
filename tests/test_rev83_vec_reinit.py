"""Bounded post-take constructor reinitialization of a single owner slot."""
from pathlib import Path
import shutil
import subprocess
import pytest
from compiler_lab.own_language_program import compile_own_program
from compiler_lab.optimizer import optimize_program_report
from test_rev81_vec_borrow_calls import check
from test_rev82_vec_take_calls import compile_body

ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('body,x,expected', [
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); v=Vec(y+2); return v.sum()',0,3),
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); v=Vec(); return v.len()',0,0),
    ('mut v:Vec<Int> = Vec(1); if x>0 { y:=consume(v) }; v=Vec(2); return v.sum()',0,2),
    ('mut v:Vec<Int> = Vec(1); if x>0 { y:=consume(v) }; v=Vec(2); return v.sum()',1,2),
    ('mut v:Vec<Int> = Vec(1); mut i:Int = 0; while i<x { y:=consume(v); v=Vec(y+1); i=i+1 }; return v.sum()',5,6),
    ('mut v:Vec<Int> = Vec(1); mut i:Int = 0; while i<x { y:=consume(v); v=Vec(y+1); i=i+1 }; return v.sum()',0,1),
    ('mut v:Vec<Int> = Vec(2); y:=consume(v); v=Vec(1,2,3,4); v.push(5); return consume(v)',0,15),
    ('mut v:Vec<Int> = Vec(2); y:=consume(v); v=Vec(4); s:Slice<Int> = v.slice(0,1); return s[0]',0,4),
    ('mut v:Vec<Int> = Vec(2); s:Slice<Int> = v.slice(0,1); s.release(); y:=consume(v); v=Vec(4); t:Slice<Int> = v.slice(0,1); return t[0]',0,4),
    ('mut v:Vec<Int> = Vec(2); mut y:Int = 0; y=consume(v); v=Vec(y+1); return v[0]',0,3),
    ('mut v:Vec<Int> = Vec(2); mut b:Bool = false; b=flag(v); v=Vec(3); if b { return v[0] }; return 0',0,3),
    ('mut v:Vec<Int> = Vec(2); y:=consume(v); if x>0 { v=Vec(3) } else { v=Vec(4) }; return consume(v)',0,4),
    ('mut v:Vec<Int> = Vec(2); y:=consume(v); if x>0 { v=Vec(3) } else { v=Vec(4) }; return consume(v)',1,3),
    ('mut v:Vec<Int> = Vec(2); y:=consume(v); mut i:Int = 0; while i<x { v=Vec(i); z:=consume(v); i=i+1 }; v=Vec(7); return v[0]',5,7),
])
def test_reinit(body,x,expected):
    r=compile_body(body)
    check(r,{'x':x},expected)
    optimized,_=optimize_program_report(r)
    check(optimized,{'x':x},expected)

@pytest.mark.parametrize('body,code', [
    ('v:Vec<Int> = Vec(1); y:=consume(v); v=Vec(2); return 0','MUTATE_IMMUTABLE'),
    ('mut v:Vec<Int> = Vec(1); w:Vec<Int> = Vec(2); v=w; return 0','COLLECTION_ASSIGNMENT_UNSUPPORTED'),
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); w:Vec<Int> = Vec(2); v=w; return 0','COLLECTION_ASSIGNMENT_UNSUPPORTED'),
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); v=Vec(v[0]); return 0','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); if x>0 { v=Vec(2) }; return v[0]','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = Vec(1); if x>0 { y:=consume(v) }; s:Slice<Int> = v.slice(0,1); v=Vec(2); return 0','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = Vec(1); s:Slice<Int> = v.slice(0,1); v=Vec(2); return 0','VEC_MUTATE_WHILE_BORROWED'),
    ('mut v:Vec<Int> = Vec(1); mut y:Int = 0; y=consume(v); return v.len()','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = Vec(1); while x>0 { y:=consume(v); if y>0 { v=Vec(2) } }; return 0','VEC_LOOP_MOVE_STATE_CHANGE'),
])
def test_reinit_rejections(body,code):
    r=compile_body(body)
    assert not r.accepted and code in {d.code for d in r.diagnostics}, (r.diagnostics,r.unsupported)


def test_reusable_batch_sanitized(tmp_path):
    clang=shutil.which('clang')
    assert clang
    src=(ROOT/'examples/rev83_apps/reusable_batch.prime').read_text()
    r=compile_own_program({'reusable_batch':src},'reusable_batch.main')
    check(r,{'count':12},78)
    optimized,_=optimize_program_report(r)
    for tag,report in [('normal',r),('optimized',optimized)]:
        c=tmp_path/(tag+'.c'); exe=tmp_path/tag
        c.write_text(report.artifact.source)
        subprocess.run([clang,'-fsanitize=address,undefined','-g',str(c),'-o',str(exe)],check=True,capture_output=True)
        for count,expected in [(0,0),(12,78),(1000,500500)]:
            run=subprocess.run([str(exe),str(count)],capture_output=True,text=True,timeout=10)
            assert run.returncode==0 and not run.stderr and f'RESULT:I:{expected}\n' in run.stdout,run.stderr


def test_conditional_reinit_sanitized(tmp_path):
    clang=shutil.which('clang')
    assert clang
    r=compile_body('mut v:Vec<Int> = Vec(1,2,3,4); if x>0 { y:=consume(v) }; v=Vec(7); return v[0]')
    assert r.accepted
    c=tmp_path/'conditional.c'; exe=tmp_path/'conditional'
    c.write_text(r.artifact.source)
    subprocess.run([clang,'-fsanitize=address,undefined','-g',str(c),'-o',str(exe)],check=True,capture_output=True)
    for x in (0,1):
        run=subprocess.run([str(exe),str(x)],capture_output=True,text=True,timeout=10)
        assert run.returncode==0 and not run.stderr and 'RESULT:I:7\n' in run.stdout,run.stderr
