from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

import pytest
from compiler_lab.finite_contracts import SCHEMA, MAX_INT, verify_finite_contract, verify_contract_files
from compiler_lab.own_language_program import compile_own_program, run_program_case, available_program_compilers

ROOT = Path(__file__).resolve().parents[1]


def verify(body, domains=None, pre=None, post=None, params='x:Int', ret='Int'):
    sources = {'demo.prime': f'module demo\nexport fn f({params})->{ret} {{ {body} }}\n'}
    contract = {'schema': SCHEMA, 'entry': 'demo.f', 'domains': domains if domains is not None else {'x': {'min': -5, 'max': 5}},
                'requires': pre if pre is not None else [], 'ensures': post if post is not None else ['result >= 0']}
    return verify_finite_contract(sources, contract)


def test_finite_exact_domain_and_deterministic_hashes():
    body = 'if x < 0 {return 0} else {return x}'
    a = verify(body, post=['result >= 0', 'result >= x'])
    assert a['proved'] and a['total_cases'] == a['visited_cases'] == a['admitted_cases'] == a['verified_cases'] == 11
    assert a == verify(body, post=['result >= 0', 'result >= x'])
    assert a['semantic_ir_sha256'] and a['contract_sha256'] and a['source_sha256']


def test_precondition_filter_and_counterexample():
    good = verify('return x+1', pre=['x>=0'], post=['result>x'])
    assert good['proved'] and good['total_cases'] == good['visited_cases'] == 11 and good['verified_cases'] == 6
    bad = verify('return x+1', post=['result>x+1'])
    assert bad['status'] == 'REFUTED' and not bad['proved']
    assert bad['counterexample'] == {'args': {'x': -5}, 'result': -4, 'failed_ensures': [0]}


def test_scalar_locals_branch_and_boolean_product():
    result = verify('mut y:Int = x; if flag {y = y+1}; return y',
                    domains={'x': {'min': -3, 'max': 3}, 'flag': [False, True]}, params='x:Int,flag:Bool',
                    post=['result >= x', 'result <= x+1'])
    assert result['proved'] and result['verified_cases'] == 14, result
    boolean = verify('return flag', domains={'flag':[False,True]}, params='flag:Bool', ret='Bool', post=['result == flag'])
    assert boolean['proved'] and boolean['verified_cases'] == 2


@pytest.mark.parametrize('body,options', [
    ('return x', {'pre':['x>10']}),
    ('return x+1', {'domains':{'x':{'min':MAX_INT,'max':MAX_INT}}}),
    ('return x', {'domains':{'x':{'min':0,'max':4096}}}),
    ('return x', {'post':['x+1']}),
    ('return x', {'pre':['result == 0']}),
    ('return x', {'post':['result == x; true']}),
    ('while x>0 {return x}; return x', {}),
])
def test_blocked_never_proved(body, options):
    result = verify(body, **options)
    assert not result['proved'] and result['status'] == 'BLOCKED' and result['diagnostic']


def test_cli_json_and_exit_status(tmp_path):
    source = ROOT/'examples/r3_contracts/clamp.prime'
    spec = ROOT/'examples/r3_contracts/clamp.contract.json'
    cmd = [sys.executable, str(ROOT/'prime.py'), 'own-verify-contracts', str(source), '--contract']
    r = subprocess.run(cmd+[str(spec)], capture_output=True,text=True,check=True)
    assert json.loads(r.stdout)['verified_cases'] == 201
    bad = tmp_path/'bad.json'; bad.write_text('{"schema": "x", "schema":"y"}')
    result = verify_contract_files([source],bad)
    assert result['status'] == 'BLOCKED' and 'duplicate' in result['diagnostic']['message']
    r = subprocess.run(cmd+[str(bad)],capture_output=True,text=True)
    assert r.returncode == 1 and json.loads(r.stdout)['status'] == 'BLOCKED'


def test_native_independent_existing_build_path():
    report = compile_own_program({'demo.prime':'module demo\nexport fn clamp(x:Int)->Int { if x<0 {return 0} else {return x} }'}, 'demo.clamp')
    assert report.accepted
    compilers = available_program_compilers(2)
    assert compilers
    for cc in compilers:
        for x in (-5, 0, 5):
            result = run_program_case(report, {'x':x},cc)
            assert result['ok'] and result['executable'] == max(x,0), result
