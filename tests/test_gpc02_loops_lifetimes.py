from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))

from compiler_lab.gpc02_validation import run_gpc02_validation
from compiler_lab.post_mvp_planning import run_gpc02_loop_design_selection, run_after_gpc02_selection
from compiler_lab.own_language_program import compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program


def test_analyzer_selects_while_as_single_primitive_loop():
    r=run_gpc02_loop_design_selection()
    assert r["selection_unique"] is True
    assert r["selected"] == "H_WHILE_PRIMITIVE"


def test_loop_block_lifetime_internal_layers_agree():
    src={"app":"""module app
export fn main(n:Int)->Int {
  mut i:Int = 0
  mut out:Int = 0
  while i < n {
    local:Int = i * 2
    out = out + local
    i = i + 1
  }
  return out
}
"""}
    r=compile_own_program(src,"app.main")
    assert r.accepted
    for n,expected in [(0,0),(1,0),(4,12),(7,42)]:
        args={"n":n}
        assert eval_ast_program(r,args)==expected
        assert eval_semantic_program(r,args)==expected
        assert eval_cfg_program(r,args)==expected


def test_loop_local_does_not_escape():
    src={"app":"""module app
export fn main(n:Int)->Int {
  mut i:Int = 0
  while i < n { temp:Int = i; i = i + 1 }
  return temp
}
"""}
    r=compile_own_program(src,"app.main")
    assert not r.accepted
    assert "UNRESOLVED_NAME" in [d.code for d in r.diagnostics]


def test_gpc02_validation_proved_and_next_gate_selected():
    r=run_gpc02_validation()
    assert r["proved"] is True
    assert r["status"] == "PROVED"
    assert r["semantic_input_cases"] == 20
    assert r["compiled_executions"] >= 40
    assert r["mismatches"] == []
    assert r["negative_cases_ok"] is True
    assert r["mutation_test"]["ok"] is True
    n=run_after_gpc02_selection()
    assert n["selection_unique"] is True
    assert n["selected_next"] == "H_ADT_OPTION_MATCH"
