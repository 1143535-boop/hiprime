from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from compiler_lab.cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa, eval_cfg
from compiler_lab.cfg_validation import run_cfg_validation


def test_cfg_builds_phi_and_executes_both_branches():
    fn={"name":"f","params":[{"name":"c","type":"Bool"}],"return_type":"Int","body":[
      {"op":"let","name":"x","type":"Int","value":{"op":"const","value":1,"type":"Int"}},
      {"op":"if","cond":{"op":"var","name":"c"},"then":[{"op":"assign","name":"x","type":"Int","value":{"op":"const","value":2,"type":"Int"}}],"else":[{"op":"assign","name":"x","type":"Int","value":{"op":"const","value":3,"type":"Int"}}]},
      {"op":"return","value":{"op":"var","name":"x"}}]}
    r=lower_typed_semantic_function(fn)
    assert r.accepted
    assert verify_cfg_ssa(r.function)["accepted"]
    assert any(i.op=="phi" for b in r.function.blocks for i in b.instructions)
    assert eval_cfg(r.function,{"c":True})==2
    assert eval_cfg(r.function,{"c":False})==3


def test_cfg_rejects_use_before_def():
    fn={"name":"f","params":[],"return_type":"Int","body":[{"op":"return","value":{"op":"var","name":"x"}}]}
    r=lower_typed_semantic_function(fn)
    assert not r.accepted
    assert "USE_BEFORE_DEF" in [d.code for d in r.diagnostics]


def test_cfg_validation_proved():
    r=run_cfg_validation()
    assert r["semantic_ok"] is True
    assert r["interpreter_equivalence"]["proved"] is True
    assert r["mutation_tests_ok"] is True
    assert r["annotation_preservation_ok"] is True
    assert r["proved"] is True
