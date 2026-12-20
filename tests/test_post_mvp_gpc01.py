from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from compiler_lab.post_mvp_planning import run_post_mvp_selection
from compiler_lab.post_mvp_validation import run_post_mvp_validation
from compiler_lab.own_language_program import compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program


def test_analyzer_selects_composition_first():
    r=run_post_mvp_selection()
    assert r["selection_unique"] is True
    assert r["selected_next"] == "H_TYPED_CALLS_MODULES"
    assert len(r["general_purpose_core_gates"]) == 10


def test_gpc01_validation_is_proved():
    r=run_post_mvp_validation()
    assert r["proved"] is True
    assert r["status"] == "PROVED"
    assert r["semantic_input_cases"] == 20
    assert r["compiled_executions"] >= 40
    assert r["mismatches"] == []
    assert r["negative_cases_ok"] is True
    assert r["mutation_test"]["ok"] is True


def test_cross_file_calls_four_internal_layers_agree():
    sources={
      "math":"module math\nexport fn inc(x:Int)->Int{return x+1}\n",
      "app":"module app\nimport math\nexport fn main(x:Int)->Int{return math.inc(x)*2}\n",
    }
    r=compile_own_program(sources,"app.main")
    assert r.accepted
    args={"x":5}
    assert eval_ast_program(r,args)==12
    assert eval_semantic_program(r,args)==12
    assert eval_cfg_program(r,args)==12
