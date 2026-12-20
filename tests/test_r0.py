from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab import analyze_source, audit

def test_swift():
    src=(ROOT/'examples/demo.swift').read_text()
    x=analyze_source(src,'swift','demo.swift')
    names={f.name for f in x.functions}
    assert {'greeting','birthday','load'} <= names
    assert x.capabilities['ownership_surface']
    assert x.capabilities['async_surface']
    assert not [d for d in x.diagnostics if d.severity=='error']

def test_rust():
    src=(ROOT/'examples/demo.rs').read_text()
    x=analyze_source(src,'rust','demo.rs')
    names={f.name for f in x.functions}
    assert {'greeting','birthday','load'} <= names
    assert x.capabilities['ownership_surface']
    assert x.capabilities['async_surface']

def test_self_audit():
    a=audit(run_reference=False)
    assert a['results']['r_frontend_surface']['status']=='PROVED'
    assert a['results']['r_semantic_compiler']['status']=='BLOCKED'
    assert a['results']['r_compiler_grade_language_understanding']['status']=='BLOCKED'

def test_reference_probes():
    from compiler_lab.probes import run_probes, infer_facts
    r=run_probes(['swift','python'])
    f=infer_facts(r)
    assert f['swift']['reference_available']
    assert f['swift']['immutability_enforced_by_compiler'] is True
    assert f['swift']['annotation_or_static_type_mismatch_rejected'] is True
    assert f['python']['annotation_or_static_type_mismatch_rejected'] is False
