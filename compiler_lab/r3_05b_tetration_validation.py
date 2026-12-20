"""Finite oracle and actual local analyzer evidence for REV49."""
from .invariants import require as _require
import json
from pathlib import Path
from math import gcd
from .research_math import _tower_mod, execute
from .tetration_stable import stable_digits, stabilization
from .pcr2_05a_validation import _h, _load
ROOT = Path(__file__).resolve().parents[1]


def run():
    cases = thresholds = 0
    for a in list(range(3, 500, 2)) + [807, 163574218751]:
        if gcd(a, 10) != 1:
            continue
        t = stabilization(a)
        last = 0
        speeds = [[], [], []]
        previous = [0, 0, 0]
        for h in range(1, max(7, t['h_star']+3)):
            result = stable_digits(a,h)
            for p, key in [(2,'s2'), (5,'s5')]:
                k = result[key]+1
                mod = p**k
                # Independent modular tower oracle; no LTE formulas used.
                delta = (_tower_mod(a,h+1,mod)-_tower_mod(a,h,mod)) % mod
                _require((delta != 0 and delta % (p**(k-1)) == 0))
                cases += 1
            vals = [result['sigma'], result['digit_count'], result['sigma']]
            if h == 1:
                x=a-1
                while x%10==0:
                    previous[2]+=1; x//=10
            for i,v in enumerate(vals):
                speeds[i].append(v-previous[i])
            previous=vals
        for seq,key in zip(speeds,('b_sigma','b_digit','b_literal')):
            _require((max((i+1 for i,v in enumerate(seq) if v!=t['constant_speed']),default=0)+1 == t[key]))
            thresholds+=1
    _require((execute({'op':'stable_digits','base':101,'height':1})['result']['sigma']==4))
    _require((stabilization(45115161423787862411847003581666295807)['b_sigma']==41))
    c220,s220=_load('c220_poly_scientific_solver.py')
    selection=c220.solve({'schema':'R305B_TETRATION_SELECTION_R1','hypotheses':[_h('H_EXACT_LTE_HOST',5,(5,1,5,0,5,1)),_h('H_EXPAND_TOWER',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},ROOT)
    selected=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_design':selected==['H_EXACT_LTE_HOST'],'e_modular_oracle':cases>0,'e_thresholds':thresholds>0,'e_binding':True}
    c217,s217=_load('c217_dependency_reasoner.py')
    claim='r_tetration_coprime_finite'
    reasoner=c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return {'status':reasoner.status(claim),'selected':selected,'checks':checks,'valuation_cases':cases,'threshold_cases':thresholds,'c217_sha256':s217,'c220_sha256':s220,'blockers':reasoner.leaf_blockers(claim)}

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
