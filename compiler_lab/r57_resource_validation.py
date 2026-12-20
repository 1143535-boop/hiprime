"""Finite resource evidence; timing and allocation measurements are observations."""
import json
from pathlib import Path
from time import perf_counter
import tracemalloc
from .punctured_cube import radial, radial_quadratic
from .research_math import tetration_mod10
from .tetration_stable import decimal_stability, radix_stability
from .symbolic_pauli import Pauli, bcc_certificate
from .r3_05b_final_validation import run as replay, residues, factors
from .pcr2_05a_validation import _h, _load


def run():
    measurements = []
    outputs = []
    for fn in (radial, radial_quadratic):
        tracemalloc.start()
        start = perf_counter()
        try:
            outputs.append([fn(256,p) for p in (0,1)])
            _, peak = tracemalloc.get_traced_memory()
            measurements.append({'algorithm':fn.__name__,'peak_traced_bytes':peak,'seconds':perf_counter()-start})
        finally:
            tracemalloc.stop()
    residues.cache_clear(); factors.cache_clear()
    report = replay()
    caches = {fn.__name__:fn.cache_info()._asdict() for fn in (residues,factors)}
    checks = {'radial_exact':outputs[0]==outputs[1], 'replay':report['status']=='PROVED' and report['prime_power_comparisons']==8946,
              'bounded_cache':all(c['currsize']<=c['maxsize'] for c in caches.values())}
    h=10**9
    checks['tower_boundary']=all(tetration_mod10(a,h,64)==tetration_mod10(a,h-1,64) for a in (2,3,10,999999937))
    checks['decimal_boundary']=decimal_stability(10,h)['sigma_at_least'] and decimal_stability(10,h)['sigma']==10**9
    a=10**256-1
    r=radix_stability(a,h,9973); prev=radix_stability(a,h-1,9973)
    checks['radix_boundary']=r['sigma']>prev['sigma']>=0
    x=Pauli.supports(4096,range(4096)); z=Pauli.supports(4096,z=range(4096))
    checks['pauli_boundary']=x.multiply(z).adjoint().multiply(x.multiply(z))==Pauli(4096)
    bcc=bcc_certificate(); checks['bcc']=bcc['pairwise_term_gauss_checks']==1003104
    c220,_=_load('c220_poly_scientific_solver.py')
    selection=c220.solve({'schema':'REV57_RESOURCE','hypotheses':[_h('H_BOUNDED_EXACT_CACHE',5,(5,1,5,0,5,1)),_h('H_UNBOUNDED_CACHE',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID' if all(checks.values()) else 'UNKNOWN'}]},Path(__file__).resolve().parents[1])
    selected=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks['selection']=selected==['H_BOUNDED_EXACT_CACHE']
    c217,_=_load('c217_dependency_reasoner.py'); claim='r_resource_finite'
    reason=c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reason.status(claim),checks=checks,blockers=reason.leaf_blockers(claim),selected=selected,measurements=measurements,caches=caches,scope='finite boundary checks; traced Python allocations, not RSS or worst-case time')

if __name__=='__main__': print(json.dumps(run(),indent=2))
