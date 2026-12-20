from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab.typecheck import check_types
from compiler_lab.type_validation import run_type_validation


def test_swift_overload_selects_int():
    src='func pick(_ x: Int) -> Int { return x }\nfunc pick(_ x: String) -> String { return x }\nlet y = pick(1)\n'
    r=check_types(src,'swift')
    assert r.accepted
    selected=[c for c in r.calls if c.status=='SELECTED']
    assert selected
    row=next(x for x in selected[-1].ranked if x.get('symbol')==selected[-1].selected_symbol)
    assert row['params']==['Int']


def test_type_mismatch_is_rejected():
    r=check_types('let x: Int = "bad"\n','swift')
    assert not r.accepted
    assert any(d.code=='TYPE_MISMATCH' for d in r.diagnostics)


def test_go_call_constraint():
    src='package p\nfunc inc(x int) int { return x }\nvar y int = inc(1)\n'
    r=check_types(src,'go')
    assert r.accepted
    assert any(c.status=='SELECTED' for c in r.calls)


def test_validation_matrix_proved():
    rep=run_type_validation()
    assert rep['proved'], [(x['fixture']['id'],x['semantic_ok'],x['differential_ok'],x['lab']['accepted'],x['reference']['accepted'],[d['code'] for d in x['lab']['diagnostics']]) for x in rep['rows'] if not (x['semantic_ok'] and x['differential_ok'])]


def test_unsupported_semantics_do_not_silently_pass():
    r=check_types('func id<T>(_ x: T) -> T { return x }\n','swift')
    assert not r.accepted
    assert r.unsupported


def test_typescript_overload_selects_number():
    src='declare function pick(x: number): number;\ndeclare function pick(x: string): string;\nconst y: number = pick(1);\n'
    r=check_types(src,'typescript')
    assert r.accepted
    selected=[c for c in r.calls if c.status=='SELECTED']
    assert selected
    row=next(x for x in selected[-1].ranked if x.get('symbol')==selected[-1].selected_symbol)
    assert row['params']==['Number']
