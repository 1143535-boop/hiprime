from pathlib import Path
import pytest
from compiler_lab.own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, run_program_case,
)

ROOT = Path(__file__).resolve().parents[1]
EVALUATORS = (eval_ast_program, eval_semantic_program, eval_cfg_program)


def check(sources, entry, args, expected):
    report = compile_own_program(sources, entry)
    assert report.accepted, (report.diagnostics, report.unsupported)
    for ev in EVALUATORS:
        assert ev(report, args) == expected
    ccs = available_program_compilers(limit=1)
    assert ccs
    native = run_program_case(report, args, ccs[0])
    assert native['ok'] and native['executable'] == expected, native


@pytest.mark.parametrize('target,expected', [(0,10),(1,10),(2,31),(6,73)])
def test_mutating_stock_loop(target, expected):
    source = (ROOT / 'examples/rev79_apps/stock_target.prime').read_text()
    check({'app':source}, 'stock_target.main', {'target':target}, expected)


def test_loop_cleanup_before_recheck():
    source = '''module app
export fn main()->Int {
 mut xs:Vec<Int> = Vec(1,2)
 mut i:Int = 0
 while xs.count()>i {
   s:MutSlice<Int> = xs.sliceMut(0,1)
   i = i+1
 }
 return i
}'''
    check({'app':source}, 'app.main', {}, 2)


def test_nested_loops():
    source = '''module app
export fn main()->Int {
 xs:Vec<Int> = Vec(1,2)
 mut i:Int = 0; mut n:Int = 0
 while i < xs.count() { mut j:Int = 0; while j < xs.sum() { j=j+1; n=n+1 }; i=i+1 }
 return n
}'''
    check({'app':source}, 'app.main', {}, 6)


@pytest.mark.parametrize('body,expected', [
 ('return pair(lib.inc(x),xs.sum())',35),
 ('return pair(lib.id(x),xs.sum())',25),
 ('return lib.inc(xs.sum())+1',7),
 ('if lib.same(xs.sum(),5) { return 1 } else { return 0 }',1),
 ('return pair(lib.inc(xs.sum()),xs.count())',62),
])
def test_imported_scalar_and_generic(body,expected):
    app = '''module app
import lib
fn pair(a:Int,b:Int)->Int { return a*10+b }
export fn main(x:Int)->Int { xs:Vec<Int> = Vec(x,3); BODY }'''.replace('BODY',body)
    lib = '''module lib
export fn inc(x:Int)->Int { return x+1 }
export fn id<T: Value>(x:T)->T { return x }
export fn same<T: Eq>(a:T,b:T)->Bool { return a==b }'''
    check({'a':app,'z':lib}, 'app.main', {'x':2},expected)


@pytest.mark.parametrize('body', [
 'r := attempt checked(xs.sum()); match r { ok(v) => { return v } err(e) => { return 0 } }',
 'match attempt checked(xs.sum()) { ok(v) => { return v } err(e) => { return 0 } }',
 't := spawn worker(xs.sum()); v := await t; return v',
])
def test_wrapped_scalar_calls(body):
    src = '''module app
type Fail { bad }
fn checked(x:Int)->Int with throw Fail { if x<0 { throw Fail.bad() }; return x }
fn worker(x:Int)->Int with async { return x }
export fn main(x:Int)->Int { xs:Vec<Int> = Vec(x,3); BODY }'''.replace('BODY',body)
    check({'app':src}, 'app.main', {'x':2},5)


def test_while_borrow_conflict():
    src = '''module app
export fn main()->Int { mut xs:Vec<Int> = Vec(1); s:MutSlice<Int> = xs.sliceMut(0,1); while xs.sum()>0 { return 1 }; return 0 }'''
    r=compile_own_program({'app':src},'app.main')
    assert not r.accepted and 'SLICE_BORROW_CONFLICT' in {d.code for d in r.diagnostics}


def test_import_visibility_not_bypassed():
    app='''module app
import lib
fn pair(a:Int,b:Int)->Int { return a+b }
export fn main()->Int { xs:Vec<Int> = Vec(1); return pair(lib.hidden(),xs.sum()) }'''
    lib='module lib\nfn hidden()->Int { return 2 }'
    r=compile_own_program({'app':app,'lib':lib},'app.main')
    assert not r.accepted and 'FUNCTION_NOT_EXPORTED' in {d.code for d in r.diagnostics}


def test_terminating_header_rechecks_and_traps(tmp_path):
    import subprocess
    from compiler_lab.own_language_program import compile_program_artifact
    src = '''module app
export fn main(x:Int)->Int {
 mut xs:Vec<Int> = Vec(1)
 while xs.sum()<2 { xs.push(x) }
 return 0
}'''
    r=compile_own_program({'app':src},'app.main')
    assert r.accepted, r.diagnostics
    for ev in EVALUATORS:
        with pytest.raises(OverflowError, match='INT64_OVERFLOW'):
            ev(r,{'x':2**63-1})
    cc=available_program_compilers(limit=1)[0]
    result=compile_program_artifact(r.artifact,cc,tmp_path)
    assert result['ok'],result
    p=subprocess.run([result['exe'],str(2**63-1)],capture_output=True,text=True,timeout=5)
    assert p.returncode != 0 and 'INT64_OVERFLOW' in p.stderr and 'RESULT:' not in p.stdout


def test_outer_slice_release_still_rejected():
    src='''module app
export fn main()->Int {
 xs:Vec<Int> = Vec(1)
 s:Slice<Int> = xs.slice(0,1)
 while xs.count()>0 { s.release() }
 return 0
}'''
    r=compile_own_program({'app':src},'app.main')
    assert not r.accepted and 'SLICE_LOOP_STATE_CHANGE' in {d.code for d in r.diagnostics}
