from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, itertools, json
from pathlib import Path
from typing import Any

from .dynamic_collections import DeterministicAllocator, VecBorrowConflict, VecValue
from .iterator_semantics import IteratorReleased, IteratorState, ReadIterator

CONTRACT='PCR2-05A_ITERATOR_SEMANTIC_LAW_MANUAL_NEXT_R1'

def _load(name: str):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr202','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

def _expect(exc, fn):
    try: fn(); return False
    except exc: return True

def _oracle(actions: tuple[str,...]) -> list[str]:
    # Independent finite model: 2-item collection, one iterator read-borrow.
    pos=0; state='ACTIVE'; items=[1,2]; events=[]
    for a in actions:
        if a=='next':
            if state=='RELEASED': events.append('ERR_RELEASED')
            elif state=='EXHAUSTED': events.append('NONE')
            elif pos < len(items): events.append('SOME:'+str(items[pos])); pos+=1
            else: state='EXHAUSTED'; events.append('NONE')
        elif a=='push':
            if state=='ACTIVE': events.append('ERR_BORROW')
            else: items.append(3); events.append('OK_PUSH')
        elif a=='set':
            if state=='ACTIVE': events.append('ERR_BORROW')
            else: items[0]=9; events.append('OK_SET')
        elif a=='release':
            if state=='ACTIVE': state='RELEASED'; events.append('OK_RELEASE')
            elif state=='EXHAUSTED': events.append('OK_RELEASE')
            else: events.append('ERR_RELEASED')
    return events

def _impl(actions: tuple[str,...]) -> list[str]:
    a=DeterministicAllocator(256); v=VecValue(a); v.push(1); v.push(2); it=ReadIterator.from_vec(v); events=[]
    for op in actions:
        try:
            if op=='next':
                r=it.next(); events.append(('SOME:'+str(r.value)) if r.is_some else 'NONE')
            elif op=='push': v.push(3); events.append('OK_PUSH')
            elif op=='set': v.set(0,9); events.append('OK_SET')
            elif op=='release': it.release(); events.append('OK_RELEASE')
        except VecBorrowConflict: events.append('ERR_BORROW')
        except IteratorReleased: events.append('ERR_RELEASED')
    return events

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR205A_ITERATOR_DESIGN_C220_R1','hypotheses':[
        _h('H_BORROWED_ITERATOR_OPTION_NEXT',5,(5,1,5,0,5,1)),
        _h('H_SENTINEL_NEXT',2,(3,2,4,4,3,3),('toxicity_or_safety','alternative_mechanism')),
        _h('H_EXPOSED_INDEX_CURSOR_PAIR',3,(4,2,5,1,3,3),('alternative_mechanism',)),
        _h('H_OWNING_COPY_ITERATOR',2,(3,3,4,1,3,4),('translation_failure','manufacturing_or_scaling')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr201','kind':'evidence','state':'VALID'},{'id':'e_pcr202','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_BORROWED_ITERATOR_OPTION_NEXT']

    next_universe={'schema':'POST_PCR205A_NEXT_C220_R1','hypotheses':[
        _h('H_FOR_DESUGAR_TO_NEXT',5,(5,1,5,0,5,1)),
        _h('H_COLLECTION_ALGORITHMS_FIRST',3,(4,2,4,1,4,3),('alternative_mechanism',)),
        _h('H_MUT_ITERATOR_FIRST',3,(3,3,4,3,4,4),('toxicity_or_safety','evidence_quality')),
        _h('H_LAZY_CHAIN_FIRST',2,(3,4,3,2,5,5),('manufacturing_or_scaling','translation_failure')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr205a','kind':'evidence','state':'VALID'}]}
    for h in next_universe['hypotheses']: h['dependency_root']='e_pcr205a'
    nsel=c220.solve(next_universe,Path('.')); next_survivors=[k for k,v in nsel['status_by_hypothesis'].items() if v=='SURVIVES']
    next_ok=next_survivors==['H_FOR_DESUGAR_TO_NEXT']

    # Canonical sequence and sticky exhaustion.
    alloc=DeterministicAllocator(256); v=VecValue(alloc); [v.push(x) for x in [10,20,30]]
    live0,alloc0=alloc.live_bytes,alloc.alloc_count
    it=ReadIterator.from_vec(v)
    seq=[it.next(),it.next(),it.next(),it.next(),it.next()]
    exhaustion_ok=[(x.is_some,x.value) for x in seq]==[(True,10),(True,20),(True,30),(False,None),(False,None)]
    exhaustion_ok &= it.state is IteratorState.EXHAUSTED
    # First NONE has released the shared borrow, so owner mutation is restored.
    v.push(40); exhaustion_ok &= v.snapshot()['items']==[10,20,30,40]
    zero_alloc_ok=(alloc.live_bytes==live0 and alloc.alloc_count==alloc0)

    # Active iterator is a shared read borrow: owner reads are fine, owner writes/resize/move/destroy are blocked.
    v2=VecValue(DeterministicAllocator(256)); [v2.push(x) for x in [1,2,3]]
    a=ReadIterator.from_vec(v2)
    borrow_ok=(v2.get(1)==2)
    borrow_ok &= _expect(VecBorrowConflict, lambda: v2.set(0,9))
    borrow_ok &= _expect(VecBorrowConflict, lambda: v2.push(4))
    borrow_ok &= _expect(VecBorrowConflict, lambda: v2.pop())
    borrow_ok &= _expect(VecBorrowConflict, lambda: v2.take())
    borrow_ok &= _expect(VecBorrowConflict, lambda: v2.destroy())
    a.release(); borrow_ok &= _expect(IteratorReleased, lambda: a.next())
    v2.set(0,9); borrow_ok &= v2.get(0)==9

    # Multiple read iterators coexist and advance independently.
    v3=VecValue(DeterministicAllocator(256)); [v3.push(x) for x in [4,5]]
    i1=ReadIterator.from_vec(v3); i2=ReadIterator.from_vec(v3)
    multi_ok=(i1.next().value==4 and i2.next().value==4 and i1.next().value==5)
    multi_ok &= _expect(VecBorrowConflict, lambda: v3.push(6))
    i1.release(); multi_ok &= _expect(VecBorrowConflict, lambda: v3.push(6))
    i2.release(); v3.push(6); multi_ok &= v3.get(2)==6

    # Exhaustion has no sentinel ambiguity: empty source returns explicit none and releases immediately.
    ve=VecValue(DeterministicAllocator(64)); ie=ReadIterator.from_vec(ve)
    empty=ie.next(); option_ok=(not empty.is_some and empty.value is None and ie.state is IteratorState.EXHAUSTED)
    ve.push(7); option_ok &= ve.get(0)==7

    # Independent bounded state-machine differential.
    ops=('next','push','set','release'); checked=0; mismatches=[]
    for n in range(1,5):
        for actions in itertools.product(ops, repeat=n):
            checked+=1
            o=_oracle(actions); q=_impl(actions)
            if o!=q:
                mismatches.append({'actions':actions,'oracle':o,'impl':q})
                if len(mismatches)>=3: break
        if mismatches: break
    oracle_ok=not mismatches

    evidence={
        'e_design_selected':selection_ok,
        'e_next_short_cycle_selected':next_ok,
        'e_option_next_and_sticky_exhaustion':exhaustion_ok and option_ok,
        'e_active_iterator_is_shared_read_borrow':borrow_ok,
        'e_multiple_read_iterators_coexist':multi_ok,
        'e_zero_allocation_iterator_view':zero_alloc_ok,
        'e_independent_state_machine_differential':oracle_ok,
    }
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if val else 'UNKNOWN'} for k,val in evidence.items()]
    nodes += [
        {'id':'r_pcr201','kind':'evidence','state':'VALID'},
        {'id':'r_pcr202','kind':'evidence','state':'VALID'},
        {'id':'r_pcr205a_iterator_semantic_law','kind':'claim','deps':['r_pcr201','r_pcr202',*evidence.keys()],'rule_valid':True},
    ]
    rr=R(nodes); status=rr.status('r_pcr205a_iterator_semantic_law')
    return {
        'schema':'PCR205A_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE',
        'scope':'Partial PCR2-05 subgate only: one read-iterator law over existing owned Vec storage; next() returns Option-like some/none, active iterator holds a shared read borrow, first exhausted next releases that borrow, repeated exhausted next stays none, explicit early release invalidates the iterator, and iterator creation allocates no collection storage. Int/Bool copyable element behavior only. No for syntax, mut iterator, iterator adapters, lazy chains, or source-to-native iterator syntax.',
        'selection_unique':selection_ok,'selected':survivors[0] if len(survivors)==1 else None,
        'status_by_hypothesis':sel['status_by_hypothesis'],'next_status_by_hypothesis':nsel['status_by_hypothesis'],'next_selected':next_survivors[0] if len(next_survivors)==1 else None,'c220_sha256':c220sha,'c217_sha256':c217sha,
        'evidence':evidence,'state_machine_cases':checked,'mismatches':mismatches,
        'status':status,'blockers':rr.leaf_blockers('r_pcr205a_iterator_semantic_law'),
        'proved':status=='PROVED' and all(evidence.values()),
    }

def main(): print(json.dumps(run(),indent=2,sort_keys=True))
if __name__=='__main__': main()
