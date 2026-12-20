from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from compiler_lab.effect import check_effect_program
from compiler_lab.effect_adapter import check_source_effects
from compiler_lab.effect_validation import run_effect_validation


def test_effect_core_accepts_explicit_async_chain():
    p={"functions":[
        {"name":"leaf","effects":["async"],"ops":[{"effect":"async"}]},
        {"name":"top","effects":["async"],"calls":[{"callee":"leaf","markers":["await"]}]},
    ]}
    r=check_effect_program(p)
    assert r.accepted
    assert next(x for x in r.functions if x.name=="top").inferred_effects==["async"]


def test_effect_core_rejects_hidden_io():
    p={"functions":[{"name":"f","ops":[{"effect":"io"}]}]}
    r=check_effect_program(p)
    assert not r.accepted
    assert "MISSING_EFFECT_DECL" in [x.code for x in r.diagnostics]


def test_effect_core_requires_explicit_domain_and_capability_transfer():
    p={"functions":[
        {"name":"q","domain":"quantum","capabilities":["quantum-access"]},
        {"name":"top","domain":"cpu","capabilities":["quantum-access"],"calls":[{"callee":"q","transfer":"quantum"}]},
    ]}
    r=check_effect_program(p)
    assert not r.accepted
    assert "CAPABILITY_NOT_TRANSFERRED" in [x.code for x in r.diagnostics]


def test_swift_effect_adapter_matches_simple_async_and_throws():
    ok='func leaf() async -> Int { 1 }\nfunc top() async -> Int { await leaf() }\n'
    bad='func leaf() async -> Int { 1 }\nfunc top() async -> Int { leaf() }\n'
    assert check_source_effects(ok,"swift").accepted
    assert not check_source_effects(bad,"swift").accepted


def test_effect_validation_proved():
    r=run_effect_validation()
    assert r["semantic_ok"] is True
    assert r["independent_oracle"]["proved"] is True
    assert r["swift_reference_ok"] is True
    assert r["swift_adapter_ok"] is True
    assert r["additional_reference_ok"] is True
    assert r["proved"] is True
