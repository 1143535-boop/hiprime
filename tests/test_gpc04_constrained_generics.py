from compiler_lab.gpc04_validation import run_gpc04_validation


def test_gpc04_constrained_generics_proved():
    r=run_gpc04_validation()
    assert r["proved"], r
    assert r["semantic_input_cases"] == 20
    assert r["compiled_executions"] >= 40
    assert not r["mismatches"]
    assert r["negative_cases_ok"]
    assert r["mutation_test"]["ok"]
    assert r["evidence"]["e_monomorphized_no_runtime_dispatch"]
