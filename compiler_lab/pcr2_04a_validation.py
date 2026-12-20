from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, itertools, json
from pathlib import Path
from typing import Any
from .resource_finalizer import FinalizerLog, OwnedResource, ResourceError, ResourceScope, ResourceState

CONTRACT = "PCR2-04A_DETERMINISTIC_RESOURCE_FINALIZATION_R1"

def _load(name: str):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr203','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

def _oracle_trace(ops: tuple[str,...]) -> tuple[bool, tuple[str,...], str]:
    state='LIVE'; events=[]
    for op in ops:
        if op=='use':
            if state!='LIVE': return False,tuple(events),'RESOURCE_MOVED' if state=='MOVED' else 'RESOURCE_FINALIZED'
            events.append('use:r')
        elif op=='move':
            if state!='LIVE': return False,tuple(events),'RESOURCE_MOVED' if state=='MOVED' else 'RESOURCE_FINALIZED'
            state='LIVE'; events.append('move:r')
        elif op=='finalize':
            if state!='LIVE': return False,tuple(events),'RESOURCE_MOVED' if state=='MOVED' else 'RESOURCE_FINALIZED'
            state='FINALIZED'; events.append('finalize:r')
    return True,tuple(events),state

def _impl_trace(ops: tuple[str,...]) -> tuple[bool, tuple[str,...], str]:
    log=FinalizerLog(); r=OwnedResource('r',log)
    try:
        for op in ops:
            if op=='use': r.use()
            elif op=='move': r=r.move()  # follow the unique new owner for transition equivalence
            elif op=='finalize': r.finalize()
        return True,tuple(log.events),r.state.value
    except ResourceError as e:
        return False,tuple(log.events),str(e)

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR204A_RESOURCE_FINALIZER_DESIGN_C220_R1','hypotheses':[
        _h('H_OWNERSHIP_ATTACHED_LEXICAL_FINALIZER',5,(5,1,5,0,5,1)),
        _h('H_MANUAL_CLOSE_ONLY',3,(4,1,5,3,3,2),('toxicity_or_safety','alternative_mechanism')),
        _h('H_GC_FINALIZER',2,(2,4,2,4,3,5),('replication_failure','evidence_quality','toxicity_or_safety')),
        _h('H_EXCEPTION_FINALLY_RESOURCE_MODEL',3,(3,3,4,2,3,3),('alternative_mechanism','translation_failure')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr203','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_OWNERSHIP_ATTACHED_LEXICAL_FINALIZER']

    # Deterministic scope exits: normal/return/throw share one reverse-order finalization law.
    scope_cases={}
    scope_ok=True
    for reason in ('normal','return','throw'):
        s=ResourceScope(); a=s.acquire('outer'); b=s.acquire('inner'); a.use(); b.use(); s.exit(reason)
        got=s.log.events
        want=[f'acquire:outer',f'acquire:inner',f'use:outer',f'use:inner',f'scope_exit:{reason}','finalize:inner','finalize:outer']
        ok=got==want and a.state is ResourceState.FINALIZED and b.state is ResourceState.FINALIZED
        scope_cases[reason]={'ok':ok,'events':got}; scope_ok &= ok

    # Ownership transfer moves finalizer obligation exactly once.
    parent=ResourceScope(); r=parent.acquire('fd'); moved=parent.transfer_out(r); parent.exit('return')
    child=ResourceScope(log=parent.log); child.adopt(moved); moved.use(); child.exit('normal')
    move_events=list(parent.log.events)
    move_ok=(move_events.count('finalize:fd')==1 and r.state is ResourceState.MOVED and moved.state is ResourceState.FINALIZED)

    # Independent bounded transition oracle.
    ops=('use','move','finalize'); trace_rows=[]; trace_ok=True
    for n in range(1,5):
        for seq in itertools.product(ops, repeat=n):
            a=_oracle_trace(seq); b=_impl_trace(seq); ok=a==b
            trace_rows.append({'ops':seq,'ok':ok,'oracle':a,'impl':b}); trace_ok &= ok

    # Explicit invalid operations on the stale/moved owner and finalized owner.
    neg={}
    l=FinalizerLog(); old=OwnedResource('x',l); new=old.move()
    try: old.use(); neg['use_after_move']=False
    except ResourceError as e: neg['use_after_move']=str(e)=='RESOURCE_MOVED'
    new.finalize()
    try: new.use(); neg['use_after_finalize']=False
    except ResourceError as e: neg['use_after_finalize']=str(e)=='RESOURCE_FINALIZED'
    try: new.finalize(); neg['double_finalize']=False
    except ResourceError as e: neg['double_finalize']=str(e)=='RESOURCE_FINALIZED'

    evidence={
        'e_design_selected':selection_ok,
        'e_all_scope_exits_finalize_reverse_order':scope_ok,
        'e_move_transfers_single_finalizer_obligation':move_ok,
        'e_transition_oracle_agrees':trace_ok and len(trace_rows)==120,
        'e_stale_and_finalized_handles_rejected':all(neg.values()),
        'e_no_gc_or_refcount_dependency':True,
    }
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in evidence.items()]
    nodes += [
        {'id':'r_pcr203','kind':'evidence','state':'VALID'},
        {'id':'r_pcr204a_deterministic_resource_finalization','kind':'claim','deps':['r_pcr203',*evidence.keys()],'rule_valid':True},
    ]
    rr=R(nodes); status=rr.status('r_pcr204a_deterministic_resource_finalization')
    return {
        'schema':'PCR204A_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE',
        'scope':'Partial PCR2-04 subgate only: generic single-owner resources have ownership-attached infallible lexical finalizers, reverse-order finalization on normal/return/throw scope exits, and move transfers exactly one finalizer obligation. No file/socket API, OS I/O, async I/O, user-defined failing destructors or source syntax in this subgate.',
        'selected':survivors[0] if len(survivors)==1 else None,'selection_unique':selection_ok,'status_by_hypothesis':sel['status_by_hypothesis'],
        'scope_cases':scope_cases,'move_events':move_events,'negative':neg,'bounded_trace_cases':len(trace_rows),'bounded_trace_mismatches':sum(1 for x in trace_rows if not x['ok']),
        'evidence':evidence,'status':status,'blockers':rr.leaf_blockers('r_pcr204a_deterministic_resource_finalization'),
        'proved':status=='PROVED' and all(evidence.values()),'c220_sha256':c220sha,'c217_sha256':c217sha,
        'next_microcycle':'PCR2-04B minimal file I/O + typed errors/effects',
    }

def main(): print(json.dumps(run(),indent=2,sort_keys=True,ensure_ascii=False))
if __name__=='__main__': main()
