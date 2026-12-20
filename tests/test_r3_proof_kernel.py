import copy
import json
from pathlib import Path
import subprocess
import sys
import pytest
from compiler_lab import proof_certificates as producer, proof_kernel as kernel
from compiler_lab.finite_contracts import SCHEMA, MAX_INT
from compiler_lab.verification_conditions import build_verification_plan
ROOT = Path(__file__).resolve().parents[1]


def fixture(body='if x<0 {return 0} else {return x}', domains=None, pre=None, post=None):
    return {'demo.prime':f'module demo\nexport fn f(x:Int)->Int {{ {body} }}'}, {'schema':SCHEMA,'entry':'demo.f','domains':domains or {'x':{'min':-100,'max':100}},'requires':pre or [],'ensures':post or ['result>=0','result>=x']}


def test_independent_replay_and_subprocess(tmp_path):
    src,spec=fixture()
    cert=producer.build_certificate(src,spec)
    expected=kernel.digest(build_verification_plan(src,spec))
    result=kernel.check_certificate(cert,expected)
    assert result['proved'] and result['verified_cases']==201
    script=tmp_path/'kernel.py'; script.write_bytes((ROOT/'compiler_lab/proof_kernel.py').read_bytes())
    p=tmp_path/'cert.json'; p.write_text(json.dumps(cert))
    proc=subprocess.run([sys.executable,'-I',str(script),str(p),'--trusted-plan-sha256',expected],cwd=tmp_path,capture_output=True,text=True,check=True)
    assert json.loads(proc.stdout)==result


@pytest.mark.parametrize('mutation',['value','omit','duplicate','order','bool_int','path','extra'])
def test_untrusted_certificate_rows(mutation):
    src,spec=fixture(); cert=producer.build_certificate(src,spec); expected=kernel.digest(cert['plan'])
    rows=cert['rows']
    if mutation=='value': rows[0]['result']=1
    elif mutation=='omit': rows.pop(0)
    elif mutation=='duplicate': rows.insert(1,copy.deepcopy(rows[0]))
    elif mutation=='order': rows[0],rows[1]=rows[1],rows[0]
    elif mutation=='bool_int': rows[0]['result']=False
    elif mutation=='path': rows[0]['path']=1-rows[0]['path']
    else: rows[0]['unused']=0
    assert not kernel.check_certificate(cert,expected)['proved']


def test_binding_and_precondition():
    src,spec=fixture(pre=['x>=0'])
    cert=producer.build_certificate(src,spec)
    assert producer.verify_certificate(src,spec,cert)['verified_cases']==101
    assert not producer.verify_certificate({'demo.prime':src['demo.prime']+'\n'},spec,cert)['proved']
    assert not producer.verify_certificate(src,{**spec,'ensures':['result>=0']},cert)['proved']
    assert not kernel.check_certificate(cert,'0'*64)['proved']
    altered=copy.deepcopy(cert); altered['plan']['requires']=[]
    assert not producer.verify_certificate(src,spec,altered)['proved']


@pytest.mark.parametrize('body,domains,pre,post',[
    ('return x+1',{'x':{'min':0,'max':2}},[],['result==x']),
    ('return x+1',{'x':{'min':MAX_INT,'max':MAX_INT}},[],['result>x']),
    ('return x',{'x':{'min':0,'max':2}},['x>3'],['result==x']),
])
def test_kernel_rejects_bad_plans_even_with_matching_digest(body,domains,pre,post):
    src,spec=fixture(body,domains,pre,post); plan=build_verification_plan(src,spec)
    cert={'schema':kernel.SCHEMA,'plan':plan,'rows':[]}
    assert not kernel.check_certificate(cert,kernel.digest(plan))['proved']
    with pytest.raises(ValueError): producer.build_certificate(src,spec)


def test_structural_validation_and_json(tmp_path):
    src,spec=fixture(); cert=producer.build_certificate(src,spec)
    for key in ('slot','type','obligation'):
        bad=copy.deepcopy(cert); step=next(s for s in bad['plan']['paths'][0]['steps'] if s['kind']=='evaluate'); step[key]='invalid'
        assert not kernel.check_certificate(bad,kernel.digest(bad['plan']))['proved']
    p=tmp_path/'bad.json'; p.write_text('{"a":1,"a":2}')
    with pytest.raises(ValueError): kernel.read_json(p)


def test_cli_generation_and_replay(tmp_path):
    src=ROOT/'examples/r3_contracts/clamp.prime'; spec=ROOT/'examples/r3_contracts/clamp.contract.json'
    cmd=[sys.executable,'-m','compiler_lab.cli','own-proof',str(src),'--contract',str(spec)]
    r=json.loads(subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,check=True).stdout)
    assert r['proved'] and r['verified_cases']==201
    p=tmp_path/'cert.json'; p.write_text(json.dumps(r['certificate']))
    replay=json.loads(subprocess.run(cmd+['--certificate',str(p)],cwd=ROOT,capture_output=True,text=True,check=True).stdout)
    assert replay['proved'] and 'certificate' not in replay
    cert=r['certificate']; cert['rows'].pop(); p.write_text(json.dumps(cert))
    bad=subprocess.run(cmd+['--certificate',str(p)],cwd=ROOT,capture_output=True,text=True)
    assert bad.returncode==1 and not json.loads(bad.stdout)['proved']


def test_bool_and_nullary_contracts():
    for params,body,ret,domains,post,n in [
        ('flag:Bool','return flag','Bool',{'flag':[True,False]},['result==flag'],2),
        ('','return 42','Int',{},['result==42'],1),
    ]:
        src={'demo.prime':f'module demo\nexport fn f({params})->{ret} {{ {body} }}'}
        spec={'schema':SCHEMA,'entry':'demo.f','domains':domains,'requires':[],'ensures':post}
        cert=producer.build_certificate(src,spec)
        assert producer.verify_certificate(src,spec,cert)['verified_cases']==n


def test_false_postcondition_even_with_correct_execution_row():
    src,spec=fixture('return x+1',{'x':{'min':0,'max':0}},post=['result==x'])
    plan=build_verification_plan(src,spec)
    cert={'schema':kernel.SCHEMA,'plan':plan,'rows':[{'args':{'x':0},'path':0,'result':1}]}
    result=kernel.check_certificate(cert,kernel.digest(plan))
    assert not result['proved'] and result['diagnostic']=='false postcondition'
