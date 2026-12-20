"""Finite differential evidence and analyzer selection for exact radial spectra."""
import json
from pathlib import Path
from time import perf_counter
from .punctured_cube import radial, radial_quadratic
from .pcr2_05a_validation import _h, _load


def run():
    dims = list(range(2,65))+[96,128,192,256]
    timings = []
    comparisons = 0
    for n in dims:
        start = perf_counter()
        old = [radial(n,p) for p in (0,1)]
        middle = perf_counter()
        new = [radial_quadratic(n,p) for p in (0,1)]
        end = perf_counter()
        if old != new:
            raise ArithmeticError(f'radial mismatch at {n}')
        comparisons += 2
        if n in (32,64,128,256):
            timings.append(dict(n=n, reference_ms=(middle-start)*1000, quadratic_ms=(end-middle)*1000))
    checks = {'e_equivalence': comparisons == 2*len(dims), 'e_boundary': dims[-1]==256}
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'REV56_RADIAL_SELECTION','hypotheses':[
        _h('H_QUADRATIC_EXACT',5,(5,1,5,0,5,1)),
        _h('H_FLOAT_APPROXIMATION',1,(1,4,1,5,1,5),('translation_failure',))],
        'experiments':[], 'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID' if all(checks.values()) else 'UNKNOWN'}]},Path(__file__).resolve().parents[1])
    selected = [k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks['e_selection'] = selected == ['H_QUADRATIC_EXACT']
    c217, sha217 = _load('c217_dependency_reasoner.py')
    claim = 'r_radial_quadratic_finite'
    reasoner = c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reasoner.status(claim),checks=checks,comparisons=comparisons,timings=timings,selected=selected,blockers=reasoner.leaf_blockers(claim),c217_sha256=sha217,c220_sha256=sha220)

if __name__=='__main__':
    print(json.dumps(run(),indent=2))
