from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab.scope import build_scope_graph
from compiler_lab.scope_validation import run_scope_validation


def test_swift_shadow_resolves_inner():
    src='let x = 1\nfunc f(){ let x = 2; print(x) }\n'
    g=build_scope_graph(src,'swift')
    syms={s.id:s for s in g.symbols}
    refs={r.id:r for r in g.references}
    hits=[]
    for rr in g.resolutions:
        if refs[rr.reference_id].name=='x' and rr.status=='RESOLVED':
            hits.append((refs[rr.reference_id],syms[rr.candidates[0]]))
    assert any(ref.scope_id==sym.scope_id and sym.scope_id!='S0' for ref,sym in hits)


def test_swift_overload_set():
    src='func pick(_ x: Int)->Int{x}\nfunc pick(_ x: String)->String{x}\nlet y=pick(1)\n'
    g=build_scope_graph(src,'swift')
    refs={r.id:r for r in g.references}
    assert any(refs[r.reference_id].name=='pick' and r.status=='OVERLOAD_SET' and len(r.candidates)==2 for r in g.resolutions)


def test_unresolved_name():
    g=build_scope_graph('func f(){ print(missing) }','swift')
    refs={r.id:r for r in g.references}
    assert any(refs[r.reference_id].name=='missing' and r.status=='UNRESOLVED' for r in g.resolutions)


def test_import_representation():
    g=build_scope_graph('import Foundation\nlet x=1\n','swift')
    assert any(s.kind=='import' and s.name=='Foundation' for s in g.symbols)


def test_scope_reference_validation():
    r=run_scope_validation()
    assert r['semantic_ok'], [(x['fixture']['id'],x['semantic_detail']) for x in r['rows'] if not x['semantic_ok']]
    assert r['differential_ok'], [(x['fixture']['id'],x['reference']['stderr']) for x in r['rows'] if not x['differential_ok']]
    assert r['proved']


def test_swift_external_underscore_is_not_unresolved_reference():
    g=build_scope_graph('func f(_ x: Int) -> Int { return x }\n','swift')
    refs={r.id:r for r in g.references}
    assert not [rr for rr in g.resolutions if rr.status=='UNRESOLVED' and refs[rr.reference_id].name=='_']


def test_go_package_name_is_not_value_reference():
    g=build_scope_graph('package p\nvar x int = 1\n','go')
    refs={r.id:r for r in g.references}
    assert not [rr for rr in g.resolutions if rr.status=='UNRESOLVED' and refs[rr.reference_id].name=='p']
