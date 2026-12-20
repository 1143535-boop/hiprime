"""Finite evidence for independent replay; C217 is not the proof kernel."""
from __future__ import annotations
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from . import proof_certificates as producer, proof_kernel as kernel
from .finite_contracts import SCHEMA, MAX_INT
from .verification_conditions import build_verification_plan
from .pcr2_05a_validation import _h, _load


def run():
    c220, sha220 = _load('c220_poly_scientific_solver.py')
    selection = c220.solve({'schema':'R303_FINITE_CERT_SELECTION_R1','hypotheses':[
        _h('H_STANDALONE_FINITE_REPLAY',5,(5,1,5,0,5,1)),
        _h('H_TRUST_PRODUCER_STATUS',1,(1,4,1,5,1,5),('evidence_quality',)),
        _h('H_CERTIFICATE_SUPPLIES_OWN_TRUST_ROOT',1,(1,4,1,5,1,5),('translation_failure',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},Path('.'))
    survivors=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    def fixture(body,post,domain=None,pre=None):
        return {'demo.prime':f'module demo\nexport fn f(x:Int)->Int {{ {body} }}'}, {'schema':SCHEMA,'entry':'demo.f','domains':domain or {'x':{'min':-100,'max':100}},'requires':pre or [],'ensures':post}
    src,spec=fixture('if x<0 {return 0} else {return x}',['result>=0','result>=x'])
    cert=producer.build_certificate(src,spec)
    expected=kernel.digest(build_verification_plan(src,spec))
    good=kernel.check_certificate(cert,expected)
    with tempfile.TemporaryDirectory() as td:
        p=Path(td); script=p/'kernel.py'; script.write_bytes(Path(kernel.__file__).read_bytes())
        f=p/'certificate.json'; f.write_text(json.dumps(cert),encoding='utf-8')
        proc=subprocess.run([sys.executable,'-I',str(script),str(f),'--trusted-plan-sha256',expected],cwd=p,capture_output=True,text=True,timeout=30)
        standalone=proc.returncode==0 and json.loads(proc.stdout)==good
    changed=copy.deepcopy(cert); changed['rows'][0]['result']=1
    omitted=copy.deepcopy(cert); omitted['rows'].pop()
    dup=copy.deepcopy(cert); dup['rows'].insert(1,copy.deepcopy(dup['rows'][0]))
    reordered=copy.deepcopy(cert); reordered['rows'][0],reordered['rows'][1]=reordered['rows'][1],reordered['rows'][0]
    badtype=copy.deepcopy(cert); badtype['rows'][0]['result']=False
    weakened=copy.deepcopy(cert); weakened['plan']['requires']=[]; weakened['plan']['entry']='other.f'
    wrong_path=copy.deepcopy(cert); wrong_path['rows'][0]['path']=1-wrong_path['rows'][0]['path']
    checks={
        'e_design':survivors==['H_STANDALONE_FINITE_REPLAY'],
        'e_replay':good['proved'] and good['visited_cases']==good['verified_cases']==201,
        'e_standalone':standalone,
        'e_rows':all(not kernel.check_certificate(c,expected)['proved'] for c in (changed,omitted,dup,reordered,badtype,wrong_path)),
        'e_trust_root':not kernel.check_certificate(cert,'0'*64)['proved'] and not kernel.check_certificate(weakened,expected)['proved'],
        'e_source_binding':not producer.verify_certificate({'demo.prime':src['demo.prime']+'\n'},spec,cert)['proved'],
        'e_contract_binding':not producer.verify_certificate(src,{**spec,'ensures':['result>=0']},cert)['proved'],
    }
    for name, body, post, domain, pre, result, diagnostic in [
        ('e_false_post','return x+1',['result==x'],{'x':{'min':0,'max':0}},[],1,'false postcondition'),
        ('e_overflow','return x+1',['result>x'],{'x':{'min':MAX_INT,'max':MAX_INT}},[],0,'invalid scalar or Int64 overflow'),
        ('e_nonvacuity','return x',['result==x'],{'x':{'min':0,'max':0}},['x>0'],None,'vacuous or surplus proof rows'),
    ]:
        s,c=fixture(body,post,domain,pre); plan=build_verification_plan(s,c)
        rows=[] if result is None else [{'args':{'x':domain['x']['min']},'path':0,'result':result}]
        r=kernel.check_certificate({'schema':kernel.SCHEMA,'plan':plan,'rows':rows},kernel.digest(plan))
        checks[name]=not r['proved'] and r['diagnostic']==diagnostic
    c217,sha217=_load('c217_dependency_reasoner.py')
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    claim='r_r303_finite_certificate_kernel'
    nodes.append({'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner=c217.DependencyReasoner(nodes); status=reasoner.status(claim)
    return {'schema':'R303_FINITE_CERT_VALIDATION_R1','scope':good['scope'],'status':status,'proved':status=='PROVED' and all(checks.values()),'selected':survivors,'evidence':checks,'c220_sha256':sha220,'c217_sha256':sha217,'blockers':reasoner.leaf_blockers(claim),'example':good}


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2))
