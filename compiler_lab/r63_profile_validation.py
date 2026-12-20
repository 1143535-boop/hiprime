"""Finite observation contract, not hermetic toolchain verification."""
import json
from pathlib import Path
from copy import deepcopy
from .toolchain_profile import native_toolchain_profile, verify_native_toolchain_profile
from .package_build import PackageError
from .pcr2_05a_validation import _h, _load


def run(compiler='gcc'):
    profile = native_toolchain_profile(compiler)
    changed = deepcopy(profile)
    changed['environment']['CPATH'] = 'prime-negative-control'
    rejected = False
    try:
        verify_native_toolchain_profile(compiler, changed)
    except PackageError as exc:
        rejected = exc.code == 'toolchain_drift'
    checks = {'replay': verify_native_toolchain_profile(compiler, profile) == profile,
              'drift': rejected, 'partial_scope': profile['coverage'] == 'PARTIAL' and bool(profile['uncovered']),
              'linker_observed': 'prog:ld' in profile['dependencies']}
    c220, _ = _load('c220_poly_scientific_solver.py')
    result = c220.solve({'schema':'REV63_PROFILE','hypotheses':[_h('H_OBSERVED_PROFILE',5,(5,1,5,0,5,1)),_h('H_HERMETIC_CLAIM',1,(1,4,1,5,1,5),('unobserved_dependencies',))], 'experiments':[], 'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID' if all(checks.values()) else 'UNKNOWN'}]}, Path(__file__).resolve().parents[1])
    selected = [k for k,v in result['status_by_hypothesis'].items() if v == 'SURVIVES']
    checks['selection'] = selected == ['H_OBSERVED_PROFILE']
    c217, _ = _load('c217_dependency_reasoner.py')
    claim = 'r_observed_profile'
    reason = c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reason.status(claim), checks=checks, selected=selected, blockers=reason.leaf_blockers(claim), scope='finite R2 observation; no hermetic or authenticity claim')


if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
