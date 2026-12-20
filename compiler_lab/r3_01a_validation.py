"""Finite read-only C220/C217 evidence replay for sidecar contracts."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .finite_contracts import SCHEMA, MAX_INT, verify_finite_contract
from .pcr2_05a_validation import _h, _load


def run() -> dict[str, Any]:
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selected = c220.solve({'schema':'R301A_FINITE_CONTRACT_SELECTION_R1', 'hypotheses':[
        _h('H_OPT_IN_FINITE_SCALAR_SIDECAR',5,(5,1,5,0,5,1)),
        _h('H_REPURPOSE_EXISTING_REQUIRES_CAPABILITY_KEYWORD',1,(2,4,4,4,1,4),('translation_failure',)),
        _h('H_CLAIM_UNBOUNDED_THEOREM_FROM_TESTS',1,(1,4,1,5,1,5),('evidence_quality',)),
    ], 'experiments':[], 'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]}, Path('.'))
    survivors = [k for k,v in selected['status_by_hypothesis'].items() if v == 'SURVIVES']
    def check(body, requires, ensures, lo=-5, hi=5):
        return verify_finite_contract({'demo.prime': f'module demo\nexport fn f(x:Int)->Int{{ {body} }}'},
            {'schema':SCHEMA,'entry':'demo.f','domains':{'x':{'min':lo,'max':hi}},'requires':requires,'ensures':ensures})
    good = check('if x<0 {return 0} else {return x}', [], ['result>=0','result>=x'], -100,100)
    filtered = check('return x+1',['x>=0'],['result>x'])
    bad = check('return x+1',[],['result>x+1'])
    empty = check('return x',['x>5'],['result==x'])
    overflow = check('return x+1',[],['result>x'],MAX_INT,MAX_INT)
    oversized = check('return x',[],['result==x'],0,4096)
    loop = check('while x>0 {return x}; return x',[],['result==x'])
    checks = {
        'e_design':survivors == ['H_OPT_IN_FINITE_SCALAR_SIDECAR'],
        'e_exhaustive_nonvacuous':good['proved'] and good['total_cases']==good['verified_cases']==201,
        'e_normalized_obligations':good['obligations']['kind']=='finite_exhaustive_implication' and len(good['obligations']['ensures_ir'])==2,
        'e_deterministic':good == check('if x<0 {return 0} else {return x}',[],['result>=0','result>=x'],-100,100),
        'e_pre_filter':filtered['proved'] and filtered['visited_cases']==11 and filtered['verified_cases']==6,
        'e_counterexample':bad['status']=='REFUTED' and bad['counterexample']=={'args':{'x':-5},'result':-4,'failed_ensures':[0]},
        'e_nonvacuity':empty['status']=='BLOCKED' and not empty['admitted_cases'],
        'e_overflow_not_proved':overflow['status']=='BLOCKED' and overflow['diagnostic']['args']=={'x':MAX_INT},
        'e_oversized_not_proved':oversized['status']=='BLOCKED',
        'e_loop_not_proved':loop['status']=='BLOCKED',
    }
    c217, sha217 = _load('c217_dependency_reasoner.py')
    nodes = [{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    claim = 'r_r301a_finite_scalar_sidecar'
    nodes.append({'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status(claim)
    return {'schema':'R301A_FINITE_SCALAR_SIDECAR_VALIDATION_R1','status':status,'proved':status=='PROVED' and all(checks.values()),
        'scope':'finite pure CPU scalar loop-free entry; no unbounded theorem, native preservation proof or implicit runtime enforcement',
        'selected':survivors,'evidence':checks,'c220_sha256':sha220,'c217_sha256':sha217,'blockers':reasoner.leaf_blockers(claim),
        'example':good,'counterexample':bad,'overflow_example':overflow}


if __name__ == '__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
