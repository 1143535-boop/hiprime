"""Finite binary identity checks; supplied binaries are never executed."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from . import translation_validation as tv, translation_replay as replay
from .finite_contracts import SCHEMA
from .pcr2_05a_validation import _h, _load


def run():
    sources = {'demo.prime': 'module demo\nexport fn f(x:Int)->Int { return x+1 }'}
    contract = {'schema': SCHEMA, 'entry': 'demo.f', 'domains': {'x': {'min': -2, 'max': 2}}, 'requires': [], 'ensures': ['result==x+1']}
    checks = {}
    for cc in ('gcc', 'clang'):
        exe = shutil.which(cc)
        if not exe:
            checks[cc+'_available'] = False
            continue
        report = tv.verify_translation(sources, contract, cc)
        checks[cc+'_proved'] = report['proved']
        if not report['proved']:
            continue
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            artifact = tv.compile_own_program(sources, contract['entry']).artifact
            (p/'program.c').write_bytes(artifact.source.encode('utf-8'))
            subprocess.run([exe, *tv.FLAGS, 'program.c', '-o', 'program.out'], cwd=p, check=True, capture_output=True, timeout=30)
            binary = p/'program.out'
            checks[cc+'_identity'] = replay.replay_binary(sources, contract, report, binary, cc)['proved']
            bad = dict(report, binary_sha256='0'*64)
            checks[cc+'_report_tamper'] = not replay.replay_binary(sources, contract, bad, binary, cc)['proved']
            binary.write_bytes(binary.read_bytes()+b'changed')
            checks[cc+'_binary_tamper'] = not replay.replay_binary(sources, contract, report, binary, cc)['proved']
    c220,_ = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'REV59_BINARY','hypotheses':[_h('H_FRESH_BINARY_IDENTITY',5,(5,1,5,0,5,1)),_h('H_TRUST_SAVED_HASH',1,(1,4,1,5,1,5),('translation_failure',))],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID' if all(checks.values()) else 'UNKNOWN'}]},Path(__file__).resolve().parents[1])
    selected = [k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks['selection'] = selected == ['H_FRESH_BINARY_IDENTITY']
    c217,_ = _load('c217_dependency_reasoner.py')
    claim = 'r_binary_identity'
    reason = c217.DependencyReasoner([{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]+[{'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True}])
    return dict(status=reason.status(claim), checks=checks, blockers=reason.leaf_blockers(claim), selected=selected, scope='local finite GCC/Clang binary identity, not publisher authentication')

if __name__ == '__main__':
    print(json.dumps(run(), indent=2))
