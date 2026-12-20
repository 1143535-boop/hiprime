"""Read-only C220/C217 evidence for the bounded path-plan API and replay."""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from .finite_contracts import SCHEMA, MAX_INT
from .verification_conditions import build_verification_plan, verify_verification_plan
from .pcr2_05a_validation import _h, _load
from .r3_01a_validation import run as prior_run


def run() -> dict[str, Any]:
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'R302_PATH_PLAN_SELECTION_R1','hypotheses':[
        _h('H_TYPED_SOURCE_BOUND_FINITE_PATH_VC',5,(5,1,5,0,5,1)),
        _h('H_TRUST_UNCHECKED_EXTERNAL_PLAN',1,(1,4,2,5,1,5),('evidence_quality',)),
        _h('H_SAMPLE_PATHS_AND_CLAIM_UNIVERSAL_PROOF',1,(1,4,1,5,1,5),('translation_failure',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},Path('.'))
    survivors = [k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    def inputs(body,post,domains=None,pre=None,params='x:Int'):
        return {'demo.prime':f'module demo\nexport fn f({params})->Int {{ {body} }}'}, {'schema':SCHEMA,'entry':'demo.f','domains':domains if domains is not None else {'x':{'min':-5,'max':5}},'requires':pre or [],'ensures':post}
    src,spec=inputs('mut y:Int = x; if flag {y = y+1; if x<0 {return y}}; return y',['result>=x','result<=x+1'],{'x':{'min':-5,'max':5},'flag':[False,True]},params='x:Int,flag:Bool')
    good=verify_verification_plan(src,spec)
    plan=build_verification_plan(src,spec)
    altered=copy.deepcopy(plan); altered['paths'][0]['steps'].pop()
    bad=verify_verification_plan(*inputs('return x+1',['result==x']))
    overflow=verify_verification_plan(*inputs('return x+1',['result>x'],{'x':{'min':MAX_INT,'max':MAX_INT}}))
    pre=verify_verification_plan(*inputs('return x',['result==x'],{'x':{'min':MAX_INT,'max':MAX_INT}},['x<0','x+1>0']))
    post=verify_verification_plan(*inputs('return x',['result<0','result+1>0'],{'x':{'min':MAX_INT,'max':MAX_INT}}))
    dead=verify_verification_plan(*inputs('if flag {return x+1} else {return x}',['result==x'],{'x':{'min':MAX_INT,'max':MAX_INT},'flag':[False]},params='x:Int,flag:Bool'))
    empty=verify_verification_plan(*inputs('return x',['result==x'],pre=['x>5']))
    unsupported=verify_verification_plan(*inputs('while x>0 {return x}; return x',['result==x']))
    malformed=verify_verification_plan(*inputs('return x',['result==']))
    bounded=verify_verification_plan(*inputs('; '.join(['if x>0 {} else {}']*9)+'; return x',['result==x']))
    prior=prior_run()
    checks={
        'e_prior_sidecar':prior['proved'],
        'e_design':survivors==['H_TYPED_SOURCE_BOUND_FINITE_PATH_VC'],
        'e_path_partition':good['proved'] and sorted(good['replay']['path_hits'].values())==[5,6,11] and good['replay']['verified_cases']==22,
        'e_value_agreement':good['agreement'] and good['replay']['value_crosschecks']==22,
        'e_typed_overflow_obligations':any(s.get('obligation')=='defined_i64' and s['type']=='Int' for p in plan['paths'] for s in p['steps']),
        'e_replay_identity':good==verify_verification_plan(src,spec,plan),
        'e_tamper_rejected':verify_verification_plan(src,spec,altered)['status']=='BLOCKED',
        'e_source_contract_binding':verify_verification_plan({'demo.prime':src['demo.prime']+'\n'},spec,plan)['status']=='BLOCKED' and verify_verification_plan(src,{**spec,'ensures':['result>=x']},plan)['status']=='BLOCKED',
        'e_counterexample':bad['status']=='REFUTED' and bad['agreement'] and bad['replay']['counterexample']['args']=={'x':-5},
        'e_executed_overflow':overflow['status']=='BLOCKED' and overflow['agreement'] and overflow['replay']['diagnostic']['args']=={'x':MAX_INT},
        'e_all_clauses_defined':pre['status']=='BLOCKED' and post['status']=='BLOCKED' and pre['agreement'] and post['agreement'],
        'e_guarded_unreachable_arithmetic':dead['proved'] and sorted(dead['replay']['path_hits'].values())==[0,1],
        'e_nonvacuity':empty['status']=='BLOCKED' and empty['agreement'],
        'e_unsupported_bounded_malformed':all(r['status']=='BLOCKED' and not r['proved'] for r in [unsupported,malformed,bounded]),
    }
    c217,sha217=_load('c217_dependency_reasoner.py')
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    nodes.extend([{'id':'r_r301b_compatible_finite_api','kind':'claim','deps':['e_prior_sidecar','e_design','e_replay_identity','e_tamper_rejected','e_source_contract_binding','e_nonvacuity','e_unsupported_bounded_malformed'],'rule_valid':True},
                  {'id':'r_r302_finite_typed_vc','kind':'claim','deps':list(checks)+['r_r301b_compatible_finite_api'],'rule_valid':True}])
    reasoner=c217.DependencyReasoner(nodes)
    claim='r_r302_finite_typed_vc'
    status=reasoner.status(claim)
    return {'schema':'R302_FINITE_TYPED_PATH_VC_VALIDATION_R1','status':status,'proved':status=='PROVED' and all(checks.values()),'scope':'finite scalar sidecar API and typed path replay; shared frontend, no independent proof kernel or compiler preservation theorem',
            'selected':survivors,'evidence':checks,'parent_api_status':reasoner.status('r_r301b_compatible_finite_api'),'c220_sha256':sha220,'c217_sha256':sha217,'blockers':reasoner.leaf_blockers(claim),'example':good,'counterexample':bad,'overflow_example':overflow}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
