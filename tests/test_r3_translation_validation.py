import copy
import json
from pathlib import Path
import shutil
import subprocess
import sys

import pytest
from compiler_lab import translation_validation as tv, proof_certificates as producer
from compiler_lab.finite_contracts import SCHEMA, MAX_INT

ROOT = Path(__file__).resolve().parents[1]


def fixture(body='if x<0 {return 0} else {return x}', params='x:Int', ret='Int', domains=None, pre=None, post=None):
    return {'demo.prime':f'module demo\nexport fn f({params})->{ret} {{ {body} }}'}, {'schema':SCHEMA,'entry':'demo.f','domains':domains if domains is not None else {'x':{'min':-10,'max':10}},'requires':pre or [],'ensures':post or ['result>=0','result>=x']}


@pytest.mark.parametrize('compiler',['gcc','clang'])
def test_native_clamp(compiler):
    if not shutil.which(compiler): pytest.skip('compiler unavailable')
    src,spec=fixture(domains={'x':{'min':-100,'max':100}})
    r=tv.verify_translation(src,spec,compiler)
    assert r['proved'] and r['verified_cases']==r['visited_cases']==201,r
    assert len(r['c11_sha256'])==len(r['binary_sha256'])==64


def test_nested_and_bool():
    src,spec=fixture('mut y:Int = x; if flag { y = y+1; if x<0 { return y } }; return y',params='x:Int,flag:Bool',domains={'x':{'min':-3,'max':3},'flag':[False,True]},pre=['x>=-2'],post=['result>=x','result<=x+1'])
    r=tv.verify_translation(src,spec)
    assert r['proved'] and r['visited_cases']==14 and r['verified_cases']==12,r
    src,spec=fixture('return flag',params='flag:Bool',ret='Bool',domains={'flag':[False,True]},post=['result==flag'])
    assert tv.verify_translation(src,spec)['verified_cases']==2
    src,spec=fixture('return 42',params='',domains={},post=['result==42'])
    assert tv.verify_translation(src,spec)['verified_cases']==1


def test_certificate_drift_and_missing_compiler():
    src,spec=fixture(); cert=producer.build_certificate(src,spec)
    bad=copy.deepcopy(cert); bad['rows'].pop()
    assert tv.verify_translation(src,spec,certificate=bad)['diagnostic']['stage']=='certificate'
    assert not tv.verify_translation({'demo.prime':src['demo.prime']+'\n'},spec,certificate=cert)['proved']
    r=tv.verify_translation(src,spec,'prime-missing-native-compiler-0000')
    assert not r['proved'] and r['diagnostic']['stage']=='toolchain'


def test_undefined_and_vacuous():
    for src,spec in [fixture('return x+1',domains={'x':{'min':MAX_INT,'max':MAX_INT}},post=['result>x']),fixture('return x',pre=['x>100'],post=['result==x']),fixture('return x+1',post=['result==x'])]:
        assert not tv.verify_translation(src,spec)['proved']


def test_cfg_mismatch(monkeypatch):
    src,spec=fixture()
    monkeypatch.setattr(tv,'eval_cfg_program',lambda report,args:999)
    r=tv.verify_translation(src,spec)
    assert not r['proved'] and r['diagnostic']['stage']=='lowering' and r['counterexample']['args']=={'x':-10},r


def test_native_output_and_ubsan(monkeypatch):
    src,spec=fixture()
    real=tv.compile_own_program
    for injected in ['r=999;', 'volatile int64_t max=INT64_MAX; r=max+1;']:
        def changed(s,e):
            report=real(s,e)
            report.artifact.source=report.artifact.source.replace('  printf("RESULT:I:', '  '+injected+'\n  printf("RESULT:I:')
            return report
        with monkeypatch.context() as m:
            m.setattr(tv,'compile_own_program',changed)
            r=tv.verify_translation(src,spec)
            assert not r['proved'] and r['diagnostic']['stage']=='native' and r['verified_cases']==0,r


def test_source_evaluator_detects_wrong_certificate_semantics(monkeypatch):
    src,spec=fixture(); cert=producer.build_certificate(src,spec)
    # Simulate a mutually consistent but wrong upstream result. The source
    # oracle must reject it even if the upstream checker reports success.
    cert['rows'][0]['result']=123
    monkeypatch.setattr(producer,'verify_certificate',lambda *a:{'proved':True,'verified_cases':21})
    r=tv.verify_translation(src,spec,certificate=cert)
    assert not r['proved'] and r['diagnostic']['stage']=='source',r


def test_cli(tmp_path):
    src=ROOT/'examples/r3_contracts/clamp.prime'; spec=ROOT/'examples/r3_contracts/clamp.contract.json'
    out=tmp_path/'out.json'
    cmd=[sys.executable,str(ROOT/'prime.py'),'own-verify-translation',str(src),'--contract',str(spec),'--out',str(out)]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=30)
    assert p.returncode==0 and json.loads(out.read_text())['verified_cases']==201,p.stdout+p.stderr
