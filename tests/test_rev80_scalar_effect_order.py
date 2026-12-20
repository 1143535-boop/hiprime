from pathlib import Path
import subprocess
import pytest
from compiler_lab.own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, compile_program_artifact, run_program_case,
)

ROOT = Path(__file__).resolve().parents[1]
EVALUATORS = (eval_ast_program, eval_semantic_program, eval_cfg_program)


def program(body, vec='Vec(2,3)'):
    src = '''module app
fn pair(a:Int,b:Int)->Int { return a*10+b }
export fn main()->Int { mut xs:Vec<Int> = INIT; BODY }'''
    return compile_own_program({'app':src.replace('INIT',vec).replace('BODY',body)},'app.main')


def check(report, args, expected):
    assert report.accepted, (report.diagnostics, report.unsupported)
    for ev in EVALUATORS:
        assert ev(report,args) == expected
    ccs=available_program_compilers(limit=2)
    assert ccs
    for cc in ccs:
        r=run_program_case(report,args,cc)
        assert r['ok'] and r['executable']==expected,r


@pytest.mark.parametrize('body,expected', [
    ('return pair(xs.pop(),xs.sum())',32),
    ('return pair(xs.sum(),xs.pop())',53),
    ('return pair(xs.pop()+1,xs.sum())',42),
    ('return pair(xs[0],xs.sum())',25),
    ('return pair(xs[xs.count()-1],xs.sum())',35),
    ('return pair(xs.sum(),xs[xs.count()-1])',53),
    ('return xs[xs.count()-1]+xs.sum()',8),
    ('return pair(xs.len(),xs.sum())',25),
    ('n := xs.len(); return pair(n,xs.sum())',25),
    ('xs.push(xs.sum()); return xs.sum()',10),
    ('xs.set(0,xs.sum()); return xs.sum()',8),
    ('s:Slice<Int> = xs.slice(0,xs.count()); return s.len()',2),
    ('s:MutSlice<Int> = xs.sliceMut(0,xs.count()); s.set(0,8); s.release(); return xs.sum()',11),
    ('a:Array<Bool, 2> = [true,false]; if a[xs.count()-1] { return 1 } else { return 0 }',0),
    ('b:Bytes = Bytes(9,8,7); return pair(b.byteAt(xs.count()-1),xs.sum())',85),
])
def test_scalar_context(body,expected):
    check(program(body),{},expected)


@pytest.mark.parametrize('body,code', [
    ('s:Slice<Int> = xs.slice(0,1); return pair(xs.pop(),xs.sum())','VEC_MUTATE_WHILE_BORROWED'),
    ('s:MutSlice<Int> = xs.sliceMut(0,1); xs.push(xs.sum()); return 0','SLICE_BORROW_CONFLICT'),
    ('s:Slice<Int> = xs.slice(0,1); s.release(); return pair(s[0],xs.sum())','SLICE_USE_AFTER_RELEASE'),
])
def test_ownership_checks_preserved(body,code):
    report=program(body)
    assert not report.accepted and code in {d.code for d in report.diagnostics}


@pytest.mark.parametrize('reverse,error,diagnostic',[(False,IndexError,'INDEX_ERROR'),(True,OverflowError,'INT64_OVERFLOW')])
def test_first_failure_order(reverse,error,diagnostic,tmp_path):
    operands='xs.sum(),xs[5]' if reverse else 'xs[5],xs.sum()'
    report=program(f'return pair({operands})','Vec(9223372036854775807,1)')
    assert report.accepted,report.diagnostics
    for ev in EVALUATORS:
        with pytest.raises(error): ev(report,{})
    cc=available_program_compilers(limit=1)[0]
    r=compile_program_artifact(report.artifact,cc,tmp_path)
    assert r['ok'],r
    p=subprocess.run([r['exe']],capture_output=True,text=True,timeout=5,cwd=tmp_path)
    assert p.returncode!=0 and diagnostic in p.stderr and 'RESULT:' not in p.stdout,p


@pytest.mark.parametrize('x,expected',[(0,28),(2,48),(9,118)])
def test_inventory_application(x,expected):
    src=(ROOT/'examples/rev80_apps/inventory.prime').read_text()
    check(compile_own_program({'app':src},'inventory.main'),{'x':x},expected)
