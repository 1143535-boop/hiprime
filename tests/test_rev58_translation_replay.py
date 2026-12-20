import copy
import shutil
import pytest
from compiler_lab import translation_validation as tv, translation_replay as replay
from compiler_lab.finite_contracts import SCHEMA

@pytest.fixture(scope='module')
def sample():
    if not shutil.which('gcc'):
        pytest.skip('gcc unavailable')
    sources = {'demo.prime': 'module demo\nexport fn f(x:Int)->Int { return x+1 }'}
    contract = {'schema': SCHEMA, 'entry': 'demo.f', 'domains': {'x': {'min': -2, 'max': 2}}, 'requires': [], 'ensures': ['result==x+1']}
    report = tv.verify_translation(sources, contract, 'gcc')
    assert report['proved'], report
    return sources, contract, report


def test_fresh_replay(sample):
    s,c,r = sample
    assert replay.replay_translation(s,c,r,'gcc')['proved']

@pytest.mark.parametrize('field', ['source_sha256','contract_sha256','certificate_sha256','plan_sha256','semantic_ir_sha256','cfg_sha256','c11_sha256','verified_cases','toolchain'])
def test_tampering(sample, field):
    s,c,r = sample
    bad = copy.deepcopy(r)
    bad[field] = 'forged'
    assert not replay.replay_translation(s,c,bad,'gcc')['proved']


def test_stale_source(sample):
    s,c,r = sample
    assert not replay.replay_translation({k:v+'\n' for k,v in s.items()},c,r,'gcc')['proved']
