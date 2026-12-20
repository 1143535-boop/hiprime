from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, json, tempfile, subprocess
from pathlib import Path
from typing import Any
from .own_language_program import compile_own_program, run_program_case, available_program_compilers, compile_program_artifact

CONTRACT='PCR2-02C_VEC_SLICE_SOURCE_E2E_R1'

def _load(name):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr202b','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

PROGRAMS={
'push_index':'''module app\nexport fn main(x: Int) -> Int {\n  mut v: Vec<Int> = Vec(x, x + 1)\n  v.push(x + 2)\n  return v[0] + v[2]\n}\n''',
'read_slice_release':'''module app\nexport fn main(x: Int) -> Int {\n  mut v: Vec<Int> = Vec(x, x + 1, x + 2)\n  s: Slice<Int> = v.slice(1, 2)\n  y: Int = s[0] + s[1]\n  s.release()\n  v.push(5)\n  return y + v[3]\n}\n''',
'mut_slice':'''module app\nexport fn main(x: Int) -> Int {\n  mut v: Vec<Int> = Vec(x, x + 1, x + 2)\n  s: MutSlice<Int> = v.sliceMut(1, 2)\n  s.set(0, x * 2)\n  y: Int = s[0]\n  s.release()\n  return y + v[1]\n}\n''',
'pop_len':'''module app\nexport fn main(x: Int) -> Int {\n  mut v: Vec<Int> = Vec(x, x + 1, x + 2)\n  y: Int = v.pop()\n  return y + v.len()\n}\n''',
}
NEGATIVE={
'immutable_push':'''module app\nexport fn main(x:Int)->Int { v: Vec<Int> = Vec(x); v.push(1); return v[0] }\n''',
'push_while_read_slice':'''module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(x,1); s: Slice<Int> = v.slice(0,1); v.push(2); return s[0] }\n''',
'owner_read_while_mut_slice':'''module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(x,1); s: MutSlice<Int> = v.sliceMut(0,1); return v[0] }\n''',
'double_release':'''module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(x); s: Slice<Int> = v.slice(0,1); s.release(); s.release(); return v[0] }\n''',
'use_after_release':'''module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(x); s: Slice<Int> = v.slice(0,1); s.release(); return s[0] }\n''',
'borrow_conflict':'''module app\nexport fn main(x:Int)->Int { mut v: Vec<Int> = Vec(x,1); a: Slice<Int> = v.slice(0,1); b: MutSlice<Int> = v.sliceMut(0,1); return 0 }\n''',
'empty_infer':'''module app\nexport fn main(x:Int)->Int { v := Vec(); return x }\n''',
'bad_receiver':'''module app\nexport fn main(x:Int)->Int { mut y: Int = x; y.push(1); return y }\n''',
}

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR202C_SOURCE_DESIGN_C220_R1','hypotheses':[
        _h('H_METHOD_SURFACE_OVER_PROVED_VEC_SLICE',5,(5,1,5,0,5,1)),
        _h('H_FREE_FUNCTION_COLLECTION_API',3,(4,2,5,0,4,2),('translation_failure',)),
        _h('H_COLLECTION_KEYWORD_ZOO',2,(2,4,4,1,2,4),('alternative_mechanism','evidence_quality')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202b','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_METHOD_SURFACE_OVER_PROVED_VEC_SLICE']

    compilers=available_program_compilers(2)
    cases=[]; all_ok=len(compilers)==2
    for name,src in PROGRAMS.items():
        report=compile_own_program({name+'.own':src},'app.main')
        if not report.accepted: all_ok=False
        for x in (-2,0,1,5,9):
            for cc in compilers:
                row=run_program_case(report,{'x':x},cc)
                cases.append({'program':name,'x':x,'compiler':cc,'ok':row.get('ok',False),'ast':row.get('ast'),'semantic':row.get('semantic'),'cfg':row.get('cfg'),'executable':row.get('executable')})
                all_ok &= bool(row.get('ok'))
    negative={}
    for name,src in NEGATIVE.items():
        r=compile_own_program({name+'.own':src},'app.main')
        negative[name]=(not r.accepted and (bool(r.unsupported) or any(d.severity=='error' for d in r.diagnostics)))

    # Runtime dynamic bounds guard from source, checked on a real binary.
    bounds_src='''module app\nexport fn main(i:Int)->Int { mut v: Vec<Int> = Vec(10,20); return v[i] }\n'''
    br=compile_own_program({'bounds.own':bounds_src},'app.main'); bounds_ok=False
    if br.accepted and br.artifact and compilers:
        with tempfile.TemporaryDirectory(prefix='pcr202c_bounds_') as td:
            comp=compile_program_artifact(br.artifact,compilers[0],Path(td))
            if comp.get('ok'):
                p=subprocess.run([comp['exe'],'9'],capture_output=True,text=True,timeout=5)
                bounds_ok=(p.returncode!=0 and 'INDEX_ERROR' in p.stderr)

    evidence={
        'e_surface_selected':selection_ok,
        'e_source_to_native_equivalence':all_ok and len(cases)==40,
        'e_alias_rules_enforced_in_source':all(negative.values()),
        'e_dynamic_bounds_guard':bounds_ok,
        'e_four_layer_oracle':all(c['ast']==c['semantic']==c['cfg']==c['executable'] for c in cases),
    }
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in evidence.items()]
    nodes += [
        {'id':'r_pcr202a','kind':'evidence','state':'VALID'},
        {'id':'r_pcr202b','kind':'evidence','state':'VALID'},
        {'id':'r_pcr202c_vec_slice_source_e2e','kind':'claim','deps':['r_pcr202a','r_pcr202b',*evidence.keys()],'rule_valid':True},
        {'id':'r_pcr202_dynamic_collections_slices_allocator','kind':'claim','deps':['r_pcr202a','r_pcr202b','r_pcr202c_vec_slice_source_e2e'],'rule_valid':True},
    ]
    rr=R(nodes); status=rr.status('r_pcr202c_vec_slice_source_e2e'); full=rr.status('r_pcr202_dynamic_collections_slices_allocator')
    return {
        'schema':'PCR202C_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE',
        'scope':'Finite source/end-to-end integration for function-local Vec<Int>, Slice<Int>, MutSlice<Int>: method surface, checked index/range, push/pop/set/len, explicit release, native C11 allocator path. Function-signature collection ownership transfer, nested-control-flow borrow lifetimes, general element types and Wasm collection backend remain deferred.',
        'selection_unique':selection_ok,'selected':survivors[0] if len(survivors)==1 else None,'status_by_hypothesis':sel['status_by_hypothesis'],
        'c220_sha256':c220sha,'c217_sha256':c217sha,'compilers':compilers,'cases':cases,'negative':negative,'evidence':evidence,
        'status':status,'full_pcr202_status':full,'blockers':rr.leaf_blockers('r_pcr202_dynamic_collections_slices_allocator'),
        'proved':status=='PROVED' and full=='PROVED' and all(evidence.values()),
    }

def main(): print(json.dumps(run(),indent=2,sort_keys=True))
if __name__=='__main__': main()
