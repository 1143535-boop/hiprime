"""Finite synchronous Vec ownership transfer; no collection escape or reinit."""
from pathlib import Path
import shutil
import subprocess
import pytest
from compiler_lab.own_language_program import compile_own_program
from compiler_lab.optimizer import optimize_program_report
from test_rev81_vec_borrow_calls import check

ROOT = Path(__file__).resolve().parents[1]
DEFS = '''module app
fn total(v:Vec<Int>)->Int { return v.sum() }
fn consume(take v:Vec<Int>)->Int { return total(v) }
fn forward(take v:Vec<Int>)->Int { return consume(v) }
fn both(take a:Vec<Int>,take b:Vec<Int>)->Int { return a.sum()+b.sum() }
fn mixed(take a:Vec<Int>,mut b:Vec<Int>,x:Int)->Int { b.push(x); return a.sum()+b.sum() }
fn inspect(take a:Vec<Int>,b:Vec<Int>)->Int { return a.sum()+b.sum() }
fn flag(take a:Vec<Int>)->Bool { return a.len()>0 }
'''


def compile_body(body, extra=''):
    return compile_own_program({'app': DEFS+extra+'\nexport fn main(x:Int)->Int { '+body+' }'}, 'app.main')


@pytest.mark.parametrize('body,x,expected', [
    ('v:Vec<Int> = Vec(2,3); return consume(v)',0,5),
    ('v:Vec<Int> = Vec(); return forward(v)',0,0),
    ('v:Vec<Int> = Vec(2,3); y:=forward(v); return y+1',0,6),
    ('v:Vec<Int> = Vec(2,3); w:Vec<Int> = Vec(7); return both(v,w)',0,12),
    ('v:Vec<Int> = Vec(2,3); mut w:Vec<Int> = Vec(1,2,3,4); y:=mixed(v,w,x); return y+w[4]',6,27),
    ('mut v:Vec<Int> = Vec(2,3); s:Slice<Int> = v.slice(0,1); s.release(); return consume(v)',0,5),
    ('v:Vec<Int> = Vec(2,3); if x>0 { y:=consume(v); return y } else { return v.sum() }',1,5),
    ('v:Vec<Int> = Vec(2,3); if x>0 { y:=consume(v) }; return 9',1,9),
    ('v:Vec<Int> = Vec(2,3); if x>0 { y:=consume(v) }; return 9',0,9),
    ('mut i:Int = 0; while i<x { v:Vec<Int> = Vec(i); y:=consume(v); i=i+y+1 }; return i',7,7),
    ('v:Vec<Int> = Vec(2,3); b:=flag(v); if b { return 1 }; return 0',0,1),
    ('v:Vec<Int> = Vec(2,3); w:Vec<Int> = Vec(7); y:=inspect(v,w); return y+w[0]',0,19),
])
def test_take_calls(body,x,expected):
    check(compile_body(body),{'x':x},expected)


@pytest.mark.parametrize('body,code', [
    ('v:Vec<Int> = Vec(1); y:=consume(v); return v.len()','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); y:=consume(v); return v[0]','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); y:=consume(v); return v.sum()','VEC_USE_AFTER_MOVE'),
    ('mut v:Vec<Int> = Vec(1); y:=consume(v); v.push(2); return y','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); y:=consume(v); return consume(v)','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); y:=consume(v); return total(v)','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); y:=consume(v); s:Slice<Int> = v.slice(0,1); return y','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); return both(v,v)','VEC_CALL_ALIAS_CONFLICT'),
    ('v:Vec<Int> = Vec(1); return inspect(v,v)','VEC_CALL_ALIAS_CONFLICT'),
    ('mut v:Vec<Int> = Vec(1); return mixed(v,v,2)','VEC_CALL_ALIAS_CONFLICT'),
    ('v:Vec<Int> = Vec(1); s:Slice<Int> = v.slice(0,1); return consume(v)','VEC_CALL_BORROW_CONFLICT'),
    ('mut v:Vec<Int> = Vec(1); s:MutSlice<Int> = v.sliceMut(0,1); return consume(v)','VEC_CALL_BORROW_CONFLICT'),
    ('v:Vec<Int> = Vec(1); if x>0 { y:=consume(v) }; return v.len()','VEC_USE_AFTER_MOVE'),
    ('v:Vec<Int> = Vec(1); while x>0 { y:=consume(v) }; return 0','VEC_LOOP_MOVE_STATE_CHANGE'),
    ('v:Vec<Int> = Vec(1); for i in v { y:=consume(v) }; return 0','VEC_CALL_BORROW_CONFLICT'),
    ('return consume(Vec(1)[0])','VEC_CALL_REQUIRES_BINDING'),
])
def test_rejections(body,code):
    r=compile_body(body)
    assert not r.accepted and code in {d.code for d in r.diagnostics}, (r.diagnostics,r.unsupported)


@pytest.mark.parametrize('mode', ['','mut '])
def test_borrow_cannot_be_consumed(mode):
    r=compile_body('return 0',f'fn illegal({mode}v:Vec<Int>)->Int {{ return consume(v) }}\n')
    assert not r.accepted and 'VEC_TAKE_REQUIRES_OWNER' in {d.code for d in r.diagnostics}


def test_nested_transfer_deferred():
    r=compile_body('v:Vec<Int> = Vec(1); return consume(v)+1')
    assert not r.accepted and 'nested_vec_take' in {x['kind'] for x in r.unsupported}


def test_cross_module():
    sources={'stock':'module stock\nexport fn consume(take v:Vec<Int>)->Int { return v.sum() }',
             'app':'module app\nimport stock\nexport fn main()->Int { v:Vec<Int> = Vec(1,2,3); return stock.consume(v) }'}
    check(compile_own_program(sources,'app.main'),{},6)


def test_application_sanitized(tmp_path):
    clang=shutil.which('clang')
    assert clang
    src=(ROOT/'examples/rev82_apps/batch.prime').read_text()
    r=compile_own_program({'batch':src},'batch.main')
    check(r,{'count':12},78)
    optimized, _=optimize_program_report(r)
    for tag,report in [('normal',r),('optimized',optimized)]:
        c=tmp_path/(tag+'.c'); exe=tmp_path/tag
        c.write_text(report.artifact.source)
        subprocess.run([clang,'-fsanitize=address,undefined','-g',str(c),'-o',str(exe)],check=True,capture_output=True)
        for count,expected in [(0,0),(12,78),(1000,500500)]:
            run=subprocess.run([str(exe),str(count)],capture_output=True,text=True,timeout=10)
            assert run.returncode==0 and not run.stderr and f'RESULT:I:{expected}\n' in run.stdout,run.stderr
