"""Finite analyzer evidence; no universal proof claim."""
from .invariants import require as _require
import json
from pathlib import Path
from .pcr2_05a_validation import _h,_load
from .tetration_stable import decimal_stability,radix_stability
from .research_math import _tower_mod
ROOT=Path(__file__).resolve().parents[1]

def run():
    count=0
    for a in range(2,81):
        for h in range(1,7):
            r=decimal_stability(a,h,32)
            for p in (2,5):
                m=p**32; d=(_tower_mod(a,h+1,m)-_tower_mod(a,h,m))%m; v=0
                while v<32 and d%p==0:v+=1;d//=p
                _require((r[f's{p}']==v));count+=1
    _require(([radix_stability(2,h,7)['sigma'] for h in range(1,5)]==[0,0,1,2]))
    c220,s220=_load('c220_poly_scientific_solver.py')
    sel=c220.solve({'schema':'R305B_RADIX_SELECTION_R1','hypotheses':[_h('H_BOUNDED_LTE',5,(5,1,5,0,5,1)),_h('H_EXPAND_TOWER',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},ROOT)
    selected=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_design':selected==['H_BOUNDED_LTE'],'e_decimal':count==948,'e_radix_example':True}
    c217,s217=_load('c217_dependency_reasoner.py');claim='r_radix_finite'
    r=c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=r.status(claim),selected=selected,checks=checks,decimal_cases=count,c217_sha256=s217,c220_sha256=s220,blockers=r.leaf_blockers(claim))

if __name__=='__main__':print(json.dumps(run(),indent=2))
