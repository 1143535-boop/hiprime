from compiler_lab.gpc05_validation import run_gpc05_validation
from compiler_lab.own_language_program import compile_own_program


def test_gpc05_validation_proves():
    r=run_gpc05_validation()
    assert r["proved"]
    assert r["semantic_input_cases"]==20
    assert r["compiled_executions"]>=40
    assert r["mismatches"]==[]
    assert r["negative_cases_ok"]
    assert r["cleanup_specific_reverse_order"]


def test_attempt_is_explicit_and_outcome_is_hidden_adt():
    sources={"app.lang":'''module app
    type E { bad }
    fn f(x:Int)->Int with throw E { if x<0 { throw E.bad() } return x }
    export fn main(x:Int)->Int {
      r := attempt f(x)
      match r { ok(v)=>{return v} err(e)=>{return 0} }
    }
    '''}
    r=compile_own_program(sources,"app.main")
    assert r.accepted
    assert any(k.startswith("Outcome<") for k in r.artifact.type_manifest)
    assert "setjmp" not in r.artifact.source
    assert r.cleanup_manifest["equivalent"]
