from pathlib import Path
from copy import deepcopy
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))

from compiler_lab.cfg_ssa import lower_typed_semantic_function
from compiler_lab.backend import lower_cfg_to_c, verify_backend_artifact, available_c_compilers
from compiler_lab.backend_validation import run_backend_validation


def test_backend_lowers_verified_cfg_and_preserves_manifest():
    fn={"name":"f","params":[{"name":"x","type":"Int","ownership":"read"}],"return_type":"Int","effects":["io"],"body":[{"op":"return","value":{"op":"add","args":[{"op":"var","name":"x"},{"op":"const","value":1,"type":"Int"}],"type":"Int"}}]}
    low=lower_typed_semantic_function(fn)
    assert low.accepted
    b=lower_cfg_to_c(low.function)
    assert b.accepted
    assert "compiled_fn" in b.artifact.source
    assert b.artifact.function_effects == ["io"]
    assert verify_backend_artifact(low.function,b.artifact)["accepted"]


def test_backend_rejects_invalid_cfg():
    fn={"name":"f","params":[],"return_type":"Int","body":[{"op":"return","value":{"op":"const","value":1,"type":"Int"}}]}
    low=lower_typed_semantic_function(fn)
    bad=deepcopy(low.function)
    bad.blocks[0].terminator=None
    b=lower_cfg_to_c(bad)
    assert not b.accepted
    assert any(d.code=="INVALID_CFG" for d in b.diagnostics)


def test_backend_validation_proved_when_c_compiler_available():
    assert available_c_compilers(), "backend proof requires at least one local C compiler"
    r=run_backend_validation()
    assert r["semantic_input_cases"] >= 30
    assert r["compiled_executions"] >= r["semantic_input_cases"]
    assert r["mismatches"] == []
    assert r["negative_tests_ok"] is True
    assert r["proved"] is True
