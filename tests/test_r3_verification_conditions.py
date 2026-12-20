from __future__ import annotations

import copy
import json
from pathlib import Path
import subprocess
import sys

import pytest
from compiler_lab.finite_contracts import SCHEMA, MAX_INT, MIN_INT
from compiler_lab.verification_conditions import verify_verification_plan, build_verification_plan

ROOT = Path(__file__).resolve().parents[1]


def fixture(body, *, params='x:Int', ret='Int', domains=None, pre=None, post=None):
    src = {'demo.prime': f'module demo\nexport fn f({params})->{ret} {{ {body} }}\n'}
    spec = {'schema':SCHEMA,'entry':'demo.f','domains':domains if domains is not None else {'x':{'min':-3,'max':3}},
            'requires':pre or [],'ensures':post or ['result == x']}
    return src,spec


def test_path_coverage_nested_branch_mutation_and_original_args():
    src,spec=fixture('mut y:Int = x; if flag { y = y+1; if x<0 { return y } }; return y',
        params='x:Int,flag:Bool',domains={'x':{'min':-3,'max':3},'flag':[False,True]},
        post=['result>=x','result<=x+1'])
    r=verify_verification_plan(src,spec)
    assert r['proved'] and r['agreement'] and r['replay']['verified_cases']==14,r
    assert sorted(r['replay']['path_hits'].values()) == [3,4,7]
    assert any(s.get('obligation')=='defined_i64' for p in r['plan']['paths'] for s in p['steps'])
    assert r==verify_verification_plan(src,spec,r['plan'])


def test_dead_branch_overflow_does_not_block_safe_domain():
    src,spec=fixture('if x>0 {return x+1} else {return x}', domains={'x':{'min':MAX_INT,'max':MAX_INT}},pre=['x<0'],post=['result>=x'])
    assert verify_verification_plan(src,spec)['status']=='BLOCKED'  # no admitted input
    src,spec=fixture('if x>0 {return x} else {return x-1}',domains={'x':{'min':1,'max':3}})
    r=verify_verification_plan(src,spec)
    assert r['proved'] and sorted(r['replay']['path_hits'].values())==[0,3]
    src,spec=fixture('if flag {return x+1} else {return x}',params='x:Int,flag:Bool',domains={'x':{'min':MAX_INT,'max':MAX_INT},'flag':[False]})
    assert verify_verification_plan(src,spec)['proved']


@pytest.mark.parametrize('body,domains,pre,post,expected',[
    ('return x+1',{'x':{'min':MAX_INT,'max':MAX_INT}},[],['result>x'],'BLOCKED'),
    ('return x-1',{'x':{'min':MIN_INT,'max':MIN_INT}},[],['result<x'],'BLOCKED'),
    ('return x*2',{'x':{'min':MAX_INT,'max':MAX_INT}},[],['result>x'],'BLOCKED'),
    ('return x',{'x':{'min':MAX_INT,'max':MAX_INT}},['x<0','x+1>0'],['result==x'],'BLOCKED'),
    ('return x',{'x':{'min':MAX_INT,'max':MAX_INT}},[],['result<0','result+1>0'],'BLOCKED'),
    ('return x+1',{'x':{'min':0,'max':2}},[],['result==x'],'REFUTED'),
    ('return x',{'x':{'min':0,'max':2}},['x>3'],['result==x'],'BLOCKED'),
])
def test_exact_failure_semantics(body,domains,pre,post,expected):
    r=verify_verification_plan(*fixture(body,domains=domains,pre=pre,post=post))
    assert r['status']==expected and not r['proved'] and r['agreement'],r
    if expected=='REFUTED': assert r['replay']['counterexample']=={'args':{'x':0},'result':1,'failed_ensures':[0]}


def test_plan_tampering_source_and_contract_drift():
    src,spec=fixture('return x')
    p=build_verification_plan(src,spec)
    tampered=copy.deepcopy(p); tampered['paths'][0]['steps'].pop()
    for plan,sources,contract in [(tampered,src,spec),(p,{'demo.prime':src['demo.prime']+'\n'},spec),(p,src,{**spec,'ensures':['result>=x']})]:
        r=verify_verification_plan(sources,contract,plan)
        assert r['status']=='BLOCKED' and 'differs' in r['diagnostic']['message']


def test_bool_and_empty_parameter_domain():
    r=verify_verification_plan(*fixture('return flag',params='flag:Bool',ret='Bool',domains={'flag':[False,True]},post=['result==flag']))
    assert r['proved'] and r['replay']['verified_cases']==2
    r=verify_verification_plan(*fixture('return 42',params='',domains={},post=['result==42']))
    assert r['proved'] and r['replay']['verified_cases']==1


def test_unsupported_loop_path_bound_and_invalid_predicate():
    for body,post in [('while x>0 {return x}; return x',['result==x']),('return x',['result==']),
                      ('; '.join(['if x>0 {} else {}']*9)+'; return x',['result==x'])]:
        r=verify_verification_plan(*fixture(body,post=post))
        assert r['status']=='BLOCKED' and not r['proved'],r


def test_cli_replay_and_original_command(tmp_path):
    src=ROOT/'examples/r3_contracts/clamp.prime'; spec=ROOT/'examples/r3_contracts/clamp.contract.json'
    cmd=[sys.executable,str(ROOT/'prime.py'),'own-verify-vc',str(src),'--contract',str(spec)]
    first=subprocess.run(cmd,capture_output=True,text=True,check=True)
    report=json.loads(first.stdout)
    plan=tmp_path/'plan.json'; plan.write_text(json.dumps(report['plan']))
    assert json.loads(subprocess.run(cmd+['--plan',str(plan)],capture_output=True,text=True,check=True).stdout)==report
    plan.write_text('{"a":1,"a":2}')
    bad=subprocess.run(cmd+['--plan',str(plan)],capture_output=True,text=True)
    assert bad.returncode==1 and json.loads(bad.stdout)['status']=='BLOCKED'
    cmd[2]='own-verify-contracts'
    assert json.loads(subprocess.run(cmd,capture_output=True,text=True,check=True).stdout)['verified_cases']==201


def test_per_input_value_disagreement_cannot_pass_even_if_postcondition_true(monkeypatch):
    from compiler_lab import verification_conditions as vc
    original=vc._evaluate
    def corrupt(step,slots):
        original(step,slots)
        if step['op']=='add': slots[step['slot']]+=1
    monkeypatch.setattr(vc,'_evaluate',corrupt)
    r=vc.verify_verification_plan(*fixture('return x+1',post=['result>=x']))
    assert r['status']=='BLOCKED' and not r['proved'] and not r['agreement']
    assert 'differs' in r['replay']['diagnostic']['message']
