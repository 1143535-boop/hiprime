"""Deterministic finite evidence for R3-04A, not a universal lowering proof."""
from __future__ import annotations
import copy
import json
from pathlib import Path
from . import translation_validation as tv, proof_certificates as producer
from .finite_contracts import SCHEMA, MAX_INT
from .pcr2_05a_validation import _h, _load


def run():
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'R304_TRANSLATION_SELECTION_R1','hypotheses':[
        _h('H_EXHAUSTIVE_SOURCE_AND_NATIVE_TRANSLATION_CHECK',5,(5,1,5,0,5,1)),
        _h('H_TRUST_LOWERING_AND_BACKEND_STATUS',1,(1,4,1,5,1,5),('evidence_quality',)),
        _h('H_SAMPLE_ONLY_AND_CLAIM_UNIVERSAL_THEOREM',1,(1,4,1,5,1,5),('translation_failure',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},Path('.'))
    survivors=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    def fixture(body, domains, post, pre=None, params='x:Int', ret='Int'):
        return {'demo.prime':f'module demo\nexport fn f({params})->{ret} {{ {body} }}'}, {'schema':SCHEMA,'entry':'demo.f','domains':domains,'requires':pre or [],'ensures':post}
    src,spec=fixture('if x<0 {return 0} else {return x}',{'x':{'min':-100,'max':100}},['result>=0','result>=x'])
    cert=producer.build_certificate(src,spec)
    results={name:tv.verify_translation(src,spec,name,cert) for name in ('gcc','clang')}
    nested=tv.verify_translation(*fixture('mut y:Int = x; if flag { y = y+1; if x<0 { return y } }; return y',{'x':{'min':-3,'max':3},'flag':[False,True]},['result>=x','result<=x+1'],['x>=-2'],'x:Int,flag:Bool'))
    boolean=tv.verify_translation(*fixture('return flag',{'flag':[False,True]},['result==flag'],params='flag:Bool',ret='Bool'))
    nullary=tv.verify_translation(*fixture('return 42',{},['result==42'],params=''))
    bad=copy.deepcopy(cert); bad['rows'].pop()
    omitted=tv.verify_translation(src,spec,certificate=bad)
    drift=tv.verify_translation({'demo.prime':src['demo.prime']+'\n'},spec,certificate=cert)
    overflow=tv.verify_translation(*fixture('return x+1',{'x':{'min':MAX_INT,'max':MAX_INT}},['result>x']))
    vacuity=tv.verify_translation(*fixture('return x',{'x':{'min':0,'max':1}},['result==x'],['x>2']))
    missing=tv.verify_translation(src,spec,'prime-missing-native-compiler-0000',cert)
    checks={
        'e_design':survivors==['H_EXHAUSTIVE_SOURCE_AND_NATIVE_TRANSLATION_CHECK'],
        'e_gcc':results['gcc']['proved'] and results['gcc']['verified_cases']==201,
        'e_clang':results['clang']['proved'] and results['clang']['verified_cases']==201,
        'e_nested_precondition':nested['proved'] and nested['visited_cases']==14 and nested['verified_cases']==12,
        'e_bool':boolean['proved'] and boolean['verified_cases']==2,
        'e_nullary':nullary['proved'] and nullary['verified_cases']==1,
        'e_omission':not omitted['proved'] and omitted['diagnostic']['stage']=='certificate',
        'e_source_drift':not drift['proved'] and drift['diagnostic']['stage']=='certificate',
        'e_overflow':not overflow['proved'],
        'e_nonvacuity':not vacuity['proved'],
        'e_missing_toolchain':not missing['proved'] and missing['diagnostic']['stage']=='toolchain',
    }
    c217,sha217=_load('c217_dependency_reasoner.py')
    claim='r_r304_finite_translation_validation'
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    nodes.append({'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner=c217.DependencyReasoner(nodes); status=reasoner.status(claim)
    return {'schema':'R304_FINITE_TRANSLATION_VALIDATION_R1','scope':results['gcc']['scope'],'status':status,'proved':status=='PROVED' and all(checks.values()),'selected':survivors,'evidence':checks,'c220_sha256':sha220,'c217_sha256':sha217,'blockers':reasoner.leaf_blockers(claim),'native_reports':results,'nested':nested,'boolean':boolean,'nullary':nullary}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
