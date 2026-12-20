"""Independent exact matrix oracle and local analyzer replay."""
from .invariants import require as _require
import json
from math import factorial, comb
from fractions import Fraction
from pathlib import Path
from .punctured_cube import spectrum, multiply, evaluate
from .research_math import execute
from .pcr2_05a_validation import _h, _load
ROOT=Path(__file__).resolve().parents[1]


def matrix_polynomial(n,p):
    # Direct orbit adjacency, then Newton identities from traces of powers.
    mask=(1<<n)-1
    vertices=list(range(1,1<<(n-1)))
    size=len(vertices)
    a=[[int((v^w).bit_count()==1)+(-1)**p*int((v^w^mask).bit_count()==1) for w in vertices] for v in vertices]
    power=[[int(i==j) for j in range(size)] for i in range(size)]
    traces=[0]
    coeff=[1]
    for k in range(1,size+1):
        power=[[sum(row[t]*a[t][j] for t in range(size) if a[t][j]) for j in range(size)] for row in power]
        traces.append(sum(power[i][i] for i in range(size)))
        q,r=divmod(-sum(coeff[k-i]*traces[i] for i in range(1,k+1)),k)
        _require((r==0))
        coeff.append(q)
    return coeff[::-1]


def run():
    matrices=identities=signs=bounds=eisenstein=0
    for n in range(2,33):
        s=spectrum(n); k,l,m=(s[x] for x in ('K','L','M'))
        _require((multiply(*[x['radial_coefficients_ascending'] for x in s['sectors']])==m))
        rhs=multiply(l,l);rhs[0]-=factorial(n)**2
        _require((multiply(k,m)==rhs))
        identities+=2
        for j in range(n+1):
            x=n-2*j
            _require((evaluate(k,x)==0 and evaluate(l,x)==(-1)**j*factorial(n)))
            v=evaluate(m,x)
            _require(((v>0)-(v<0)==(-1)**j*((x>0)-(x<0))))
            signs+=1
        if n<=6:
            for sector in s['sectors']:
                poly=sector['radial_coefficients_ascending']
                for item in sector['integer_part']:
                    for _ in range(item['multiplicity']):poly=multiply(poly,[-item['value'],1])
                _require((poly==matrix_polynomial(n,sector['parity'])))
                matrices+=1
        if n>=4:
            lo,hi=[Fraction(x['numerator'],x['denominator']) for x in s['defect_strict_bounds']]
            def f(d):return -1/d+sum(Fraction(comb(n,j),1)/(2*j-d) for j in range(2,n+1,2))
            _require((0<lo<hi<1 and f(lo)<0<f(hi)))
            bounds+=1
        if 'plus_eisenstein_at_2' in s:eisenstein+=1
    _require((execute({'op':'punctured_cube','dimension':4})['result']['M']==[0,-12,0,1]))
    for bad in (True,1,257,2.0):
        try:spectrum(bad)
        except ValueError:continue
        raise AssertionError('invalid dimension accepted')
    c220,s220=_load('c220_poly_scientific_solver.py')
    selection=c220.solve({'schema':'R305B_CUBE_SELECTION_R1','hypotheses':[_h('H_EXACT_SECULAR_HOST',5,(5,1,5,0,5,1)),_h('H_DENSE_FLOAT',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},ROOT)
    selected=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_design':selected==['H_EXACT_SECULAR_HOST'],'e_matrix':matrices==10,'e_identities':identities==62,'e_signs':signs>0,'e_bounds':bounds==29,'e_eisenstein':eisenstein==4,'e_binding':True}
    c217,s217=_load('c217_dependency_reasoner.py');claim='r_cube_finite'
    reasoner=c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reasoner.status(claim),selected=selected,checks=checks,matrices=matrices,identities=identities,signs=signs,bounds=bounds,eisenstein=eisenstein,c217_sha256=s217,c220_sha256=s220,blockers=reasoner.leaf_blockers(claim))

if __name__=='__main__':print(json.dumps(run(),indent=2))
