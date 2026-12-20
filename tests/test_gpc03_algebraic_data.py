from compiler_lab.gpc03_validation import run_gpc03_validation
from compiler_lab.own_language_program import compile_own_program, run_program_case, available_program_compilers


def test_gpc03_validation_proved():
    r=run_gpc03_validation()
    assert r["proved"], r
    assert r["semantic_input_cases"] == 20
    assert r["compiled_executions"] >= 40
    assert not r["mismatches"]


def test_option_is_tagged_sum_not_null():
    src='''module app
export fn main(x:Int)->Int {
  v:Option<Int> = Option.some(x)
  match v { some(n) => { return n } none => { return 0 } }
}
'''
    r=compile_own_program({"app":src},"app.main")
    assert r.accepted, r.to_dict()
    assert r.artifact.type_manifest["Option<Int>"]["kind"] == "sum"
    assert [v["name"] for v in r.artifact.type_manifest["Option<Int>"]["variants"]] == ["none","some"]


def test_match_exhaustiveness_rejects_missing_variant():
    src='''module app
export fn main(x:Int)->Int {
  v:Option<Int> = Option.some(x)
  match v { some(n) => { return n } }
}
'''
    r=compile_own_program({"app":src},"app.main")
    assert not r.accepted
    assert "NON_EXHAUSTIVE_MATCH" in [d.code for d in r.diagnostics]
