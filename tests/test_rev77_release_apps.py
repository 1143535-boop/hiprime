from pathlib import Path
import subprocess
import pytest
from compiler_lab.own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, compile_program_artifact, run_program_case,
)
from compiler_lab.own_language_e2e import compile_own_source, eval_source_ast_function
from compiler_lab.cfg_ssa import eval_semantic_function, eval_cfg

ROOT = Path(__file__).resolve().parents[1]
EVALUATORS = (eval_ast_program, eval_semantic_program, eval_cfg_program)


def app(name):
    source = (ROOT / 'examples' / 'rev77_apps' / (name + '.prime')).read_text()
    r = compile_own_program({name: source}, name + '.main')
    assert r.accepted, (r.diagnostics, r.unsupported)
    return r


def compilers():
    result = available_program_compilers(limit=2)
    assert result
    return result


def test_inventory_application():
    r = app('stock')
    for x in (-5, 0, 7):
        expected = (2*x+6)*10+4 if x>0 else 4
        for ev in EVALUATORS:
            assert ev(r, {'x':x}) == expected
        for cc in compilers():
            native = run_program_case(r, {'x':x}, cc)
            assert native['ok'] and native['executable'] == expected, native


def test_first_failure_order(tmp_path):
    r = app('order')
    for reverse, error, diagnostic in [(False, IndexError, 'INDEX_ERROR'), (True, OverflowError, 'INT64_OVERFLOW')]:
        for ev in EVALUATORS:
            with pytest.raises(error):
                ev(r, {'index':2,'reverse':reverse})
        for i, cc in enumerate(compilers()):
            directory = tmp_path / f'{int(reverse)}-{i}'
            directory.mkdir()
            c = compile_program_artifact(r.artifact, cc, directory)
            assert c['ok'], c
            p = subprocess.run([c['exe'],'2',str(int(reverse))],cwd=directory,capture_output=True,text=True,timeout=5)
            assert p.returncode != 0 and diagnostic in p.stderr and 'RESULT:' not in p.stdout, p


@pytest.mark.parametrize('expr,expected', [('combine(true,xs.sum())',5),('pair(f(x),xs.sum())',35),('pair(xs.sum(),pair(xs.count(),xs.sum()))',75),('combine(p(xs.sum()),xs.count())',2),('pair(f(xs.sum()),xs.count())',62)])
def test_nested_scalar_prefix(expr,expected):
    source = '''module app
fn f(x:Int)->Int { return x+1 }
fn p(x:Int)->Bool { return x>0 }
fn combine(b:Bool,n:Int)->Int { if b { return n } else { return 0 } }
fn pair(a:Int,b:Int)->Int { return a*10+b }
export fn main(x:Int)->Int { xs:Vec<Int> = Vec(x,3); return EXPR }
'''
    r = compile_own_program({'app':source.replace('EXPR',expr)},'app.main')
    assert r.accepted,(r.diagnostics,r.unsupported)
    for ev in EVALUATORS:
        assert ev(r,{'x':2}) == expected
    for cc in compilers():
        native = run_program_case(r,{'x':2},cc)
        assert native['ok'] and native['executable'] == expected,native


@pytest.mark.parametrize('op,a,b', [('+',2**63-1,1),('-',-2**63,1),('*',-2**63,-1)])
def test_all_executable_evaluators_trap(op,a,b):
    source = f'fn main(x:Int,y:Int)->Int {{ return x {op} y }}'
    linked = compile_own_program({'app':'module app\nexport '+source},'app.main')
    assert linked.accepted
    args={'x':a,'y':b}
    for ev in EVALUATORS:
        with pytest.raises(OverflowError,match='INT64_OVERFLOW'):
            ev(linked,args)
    single = compile_own_source(source)
    assert single.accepted
    for ev, fn in [(eval_source_ast_function,single.frontend.module.functions[0]),(eval_semantic_function,single.frontend.semantic_functions[0]),(eval_cfg,single.cfg)]:
        with pytest.raises(OverflowError,match='INT64_OVERFLOW'):
            ev(fn,args)


def test_borrow_conflict_not_bypassed():
    source = '''module app
fn pair(flag:Bool,n:Int)->Int { return n }
export fn main()->Int { mut xs:Vec<Int> = Vec(1,2); s:MutSlice<Int> = xs.sliceMut(0,2); return pair(true,xs.sum()) }
'''
    r=compile_own_program({'app':source},'app.main')
    assert not r.accepted and 'SLICE_BORROW_CONFLICT' in {d.code for d in r.diagnostics}
