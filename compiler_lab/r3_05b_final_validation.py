"""Independent exact modular oracle: iterate the finite exponent residue chain."""
from .invariants import require as _require
from functools import lru_cache
from math import gcd, lcm
from pathlib import Path
import json
from .tetration_stable import radix_stability
from .pcr2_05a_validation import _h, _load
ROOT = Path(__file__).resolve().parents[1]

@lru_cache(1024)
def factors(n):
    out=[]; p=2
    while p*p<=n:
        e=0
        while n%p==0: n//=p; e+=1
        if e: out.append((p,e))
        p+=1
    if n>1: out.append((n,1))
    return tuple(out)

@lru_cache(8192)
def residues(a,m,h):
    if m==1:return 0
    if h==0:return 1%m
    # CRT over prime powers; nonunits vanish once exponent reaches e.
    result=0
    for p,e in factors(m):
        q=p**e
        if a%p==0:
            t=1
            for _ in range(h-1):
                if t>=e:break
                t=min(e,a**t)
            r=pow(a,t,q)
        else:
            period=q//p*(p-1)
            if p==2 and e>=3:period//=2
            r=pow(a,residues(a,period,h-1),q)
        k=m//q
        result+=r*k*pow(k,-1,q)
    return result%m

def run():
    count=0
    for a in range(2,41):
        for b in list(range(2,41))+[97,127,256,625,1024,9999,10000]:
            if gcd(a,b)!=1:continue
            for h in (1,2,3,4,8,16):
                actual=radix_stability(a,h,b)
                for p,e in factors(b):
                    cap=24; q=p**cap
                    d=(residues(a,q,h+1)-residues(a,q,h))%q
                    v=0
                    while v<cap and d%p==0:v+=1;d//=p
                    _require((min(cap,actual['valuations'][str(p)])==v), lambda: ((a,b,h,p,actual,v)))
                    count+=1
    c220,_=_load('c220_poly_scientific_solver.py')
    sel=c220.solve({'schema':'R305B_FINAL_R1','hypotheses':[_h('H_CRT_ORACLE',5,(5,1,5,0,5,1)),_h('H_SELF_COMPARISON',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},ROOT)
    selected=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_independent_radix':count>0,'e_design':selected==['H_CRT_ORACLE']}
    from . import r3_05b_tetration_validation, r3_05b_cube_validation, r3_05b_radix_validation
    for name, validator in (('r3_05b_tetration_rev49', r3_05b_tetration_validation), ('r3_05b_cube_rev50', r3_05b_cube_validation), ('r3_05b_radix_rev51', r3_05b_radix_validation)):
        evidence=validator.run()
        checks[name]=evidence.get('status')=='PROVED' and not evidence.get('blockers')
    c217,_=_load('c217_dependency_reasoner.py'); claim='r_math_finite'
    reason=c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reason.status(claim),checks=checks,selected=selected,prime_power_comparisons=count,blockers=reason.leaf_blockers(claim))

if __name__=='__main__':print(json.dumps(run(),indent=2))
