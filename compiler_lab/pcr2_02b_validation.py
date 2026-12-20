from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, json
from pathlib import Path
from typing import Any
from .dynamic_collections import (
    DeterministicAllocator, VecValue, VecBounds, VecBorrowConflict,
    SliceReleased, SliceReadOnly,
)

CONTRACT='PCR2-02B_BORROWED_SLICE_ALIASING_R1'

def _load(name):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr202a','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

def _expect(exc, fn):
    try: fn(); return False
    except exc: return True

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR202B_SLICE_DESIGN_C220_R1','hypotheses':[
        _h('H_BORROWED_SLICE_OVER_OWNED_VEC',5,(5,1,5,0,5,1)),
        _h('H_COPY_ON_SLICE',2,(3,3,4,1,3,3),('translation_failure','manufacturing_or_scaling')),
        _h('H_REFCOUNT_SLICE',3,(3,3,4,3,4,3),('alternative_mechanism','toxicity_or_safety')),
        _h('H_RAW_POINTER_VIEW',2,(2,2,5,5,2,5),('toxicity_or_safety','evidence_quality')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202a','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_BORROWED_SLICE_OVER_OWNED_VEC']

    # Multiple read borrows coexist; owner reads remain legal, writes/structural ops do not.
    a=DeterministicAllocator(256); v=VecValue(a); [v.push(x) for x in [10,20,30,40]]
    live_before=a.live_bytes; alloc_before=a.alloc_count
    r1=v.borrow_read(1,2); r2=v.borrow_read(0,1)
    shared_ok=(r1.snapshot()['items']==[20,30] and r2.get(0)==10 and v.get(3)==40)
    shared_ok &= _expect(SliceReadOnly, lambda: r1.set(0,99))
    shared_ok &= _expect(VecBorrowConflict, lambda: v.set(0,99))
    shared_ok &= _expect(VecBorrowConflict, lambda: v.push(50))
    shared_ok &= _expect(VecBorrowConflict, lambda: v.take())
    shared_ok &= _expect(VecBorrowConflict, lambda: v.destroy())
    zero_alloc_ok=(a.live_bytes==live_before and a.alloc_count==alloc_before)
    r1.release(); shared_ok &= _expect(SliceReleased, lambda: r1.get(0))
    # one shared read still keeps owner write blocked
    shared_ok &= _expect(VecBorrowConflict, lambda: v.set(0,11))
    r2.release(); v.set(0,11); shared_ok &= v.get(0)==11

    # Mutable borrow is exclusive; owner data access and all new borrows are blocked.
    m=v.borrow_mut(1,2); mutable_ok=(m.get(0)==20)
    m.set(0,21); mutable_ok &= (m.get(0)==21)
    mutable_ok &= _expect(VecBorrowConflict, lambda: v.get(0))
    mutable_ok &= _expect(VecBorrowConflict, lambda: v.set(2,31))
    mutable_ok &= _expect(VecBorrowConflict, lambda: v.borrow_read())
    mutable_ok &= _expect(VecBorrowConflict, lambda: v.borrow_mut())
    mutable_ok &= _expect(VecBorrowConflict, lambda: v.pop())
    m.release(); mutable_ok &= _expect(SliceReleased, lambda: m.set(0,22))
    mutable_ok &= v.get(1)==21

    # Range checks are deterministic both on borrow creation and slice access.
    bounds_ok=_expect(VecBounds, lambda: v.borrow_read(3,2))
    r=v.borrow_read(1,2); bounds_ok &= _expect(VecBounds, lambda: r.get(2)); r.release()

    # Once all views are released, owner structural operations are restored and allocation stays single-owner.
    restore_ok=True
    v.push(50); restore_ok &= v.snapshot()['items']==[11,21,30,40,50]
    moved=v.take(); restore_ok &= moved.snapshot()['items']==[11,21,30,40,50]
    moved.destroy(); restore_ok &= a.live_bytes==0

    evidence={
        'e_design_selected':selection_ok,
        'e_shared_read_alias_law':shared_ok,
        'e_exclusive_mut_alias_law':mutable_ok,
        'e_slice_bounds_and_release_invalidation':bounds_ok,
        'e_zero_allocation_borrow_view':zero_alloc_ok,
        'e_owner_restored_after_release':restore_ok,
    }
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if val else 'UNKNOWN'} for k,val in evidence.items()]
    nodes += [
        {'id':'r_pcr202a','kind':'evidence','state':'VALID'},
        {'id':'r_pcr202b_borrowed_slice_aliasing','kind':'claim','deps':['r_pcr202a',*evidence.keys()],'rule_valid':True},
    ]
    rr=R(nodes); status=rr.status('r_pcr202b_borrowed_slice_aliasing')
    return {
        'schema':'PCR202B_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE',
        'scope':'partial PCR2-02 subgate only: non-owning Slice<T>-style views over proved Vec storage, many-read/one-mut alias law, deterministic range checks, no owner resize/move/destroy while borrowed, release invalidation, zero allocation. No source-language Vec/Slice syntax or end-to-end backend integration.',
        'selection_unique':selection_ok,'selected':survivors[0] if len(survivors)==1 else None,
        'status_by_hypothesis':sel['status_by_hypothesis'],'c220_sha256':c220sha,'c217_sha256':c217sha,
        'evidence':evidence,'status':status,'blockers':rr.leaf_blockers('r_pcr202b_borrowed_slice_aliasing'),
        'proved':status=='PROVED' and all(evidence.values()),
    }

def main(): print(json.dumps(run(),indent=2,sort_keys=True))
if __name__=='__main__': main()
