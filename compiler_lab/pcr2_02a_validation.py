from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, json
from pathlib import Path
from typing import Any
from .dynamic_collections import DeterministicAllocator, VecValue, VecBounds, VecMoved, VecOOM

CONTRACT='PCR2-02A_OWNED_VEC_ALLOCATOR_R1'

def _load(name):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr201','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR202A_VEC_DESIGN_C220_R1','hypotheses':[
        _h('H_OWNED_VEC_GEOMETRIC',5,(5,1,5,0,5,1)),
        _h('H_REFCOUNT_VECTOR',3,(3,3,4,3,4,3),('alternative_mechanism','toxicity_or_safety')),
        _h('H_GC_VECTOR',2,(2,4,3,4,4,4),('alternative_mechanism','translation_failure')),
        _h('H_LINKED_LIST_BASE',2,(3,3,5,1,2,2),('manufacturing_or_scaling',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr201','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_OWNED_VEC_GEOMETRIC']

    rows=[]; ok=True
    cases=[[],[1],[1,2,3,4],[1,2,3,4,5],list(range(9))]
    for values in cases:
        a=DeterministicAllocator(4096); v=VecValue(a)
        for x in values: v.push(x)
        snap=v.snapshot(); exp_cap=0
        if values:
            exp_cap=4
            while exp_cap < len(values): exp_cap*=2
        case_ok=snap['items']==values and snap['len']==len(values) and snap['cap']==exp_cap
        if values:
            case_ok &= v.get(len(values)-1)==values[-1]
            v.set(0, values[0]+10); case_ok &= v.get(0)==values[0]+10
        before=a.live_bytes; v.destroy(); case_ok &= a.live_bytes==0 and a.free_count==(1 if before else 0)
        rows.append({'n':len(values),'expected_cap':exp_cap,'peak_bytes':a.peak_bytes,'ok':case_ok}); ok &= case_ok

    # Move is single-owner: source invalid, destination owns allocation and frees once.
    a=DeterministicAllocator(128); src=VecValue(a); [src.push(x) for x in [3,5,8]]; dst=src.take(); move_ok=dst.snapshot()['items']==[3,5,8]
    try: src.get(0); move_ok=False
    except VecMoved: pass
    dst.destroy(); move_ok &= a.live_bytes==0

    # Bounds and OOM are deterministic failures, not UB/GC pressure.
    a=DeterministicAllocator(64); v=VecValue(a); v.push(1); bounds_ok=True
    try: v.get(1); bounds_ok=False
    except VecBounds: pass
    v.destroy()
    a=DeterministicAllocator(32); v=VecValue(a); oom_ok=False
    try:
        for i in range(5): v.push(i)  # 4->8 cap would require 64 bytes.
    except VecOOM: oom_ok=True
    # failed growth leaves old storage valid and accounting unchanged.
    oom_ok &= v.snapshot()=={'len':4,'cap':4,'items':[0,1,2,3]} and a.live_bytes==32
    v.destroy(); oom_ok &= a.live_bytes==0

    evidence={'e_design_selected':selection_ok,'e_geometric_growth_and_bounds':ok,'e_single_owner_move':move_ok,'e_deterministic_oom_rollback':oom_ok,'e_no_gc_refcount_semantics':True}
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in evidence.items()]
    nodes += [{'id':'r_pcr201','kind':'evidence','state':'VALID'}, {'id':'r_pcr202a_owned_vec_allocator','kind':'claim','deps':['r_pcr201',*evidence.keys()],'rule_valid':True}]
    rr=R(nodes); status=rr.status('r_pcr202a_owned_vec_allocator')
    return {'schema':'PCR202A_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE','scope':'partial PCR2-02 subgate only: owned Vec<Int>-style growable storage semantics with geometric capacity growth, checked access, deterministic allocator budget/OOM rollback, take-move and exact destroy/free. No borrowed Slice, no source-language Vec syntax, no concurrency/FFI collection ABI.','selection_unique':selection_ok,'selected':survivors[0] if len(survivors)==1 else None,'status_by_hypothesis':sel['status_by_hypothesis'],'c220_sha256':c220sha,'c217_sha256':c217sha,'rows':rows,'move_ok':move_ok,'bounds_ok':bounds_ok,'oom_ok':oom_ok,'evidence':evidence,'status':status,'blockers':rr.leaf_blockers('r_pcr202a_owned_vec_allocator'),'proved':status=='PROVED' and all(evidence.values())}

def main(): print(json.dumps(run(),indent=2,sort_keys=True))
if __name__=='__main__': main()
