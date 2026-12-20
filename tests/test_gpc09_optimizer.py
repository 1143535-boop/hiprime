from compiler_lab.gpc09_validation import run_gpc09_validation


def test_gpc09_optimizer_proved():
    r = run_gpc09_validation()
    assert r["proved"], r
    assert r["semantic_input_cases"] == 20
    assert r["mismatches"] == []
    assert r["dynamic_scalar_work_after"] < r["dynamic_scalar_work_before"]
    assert r["static_scalar_ops_after"] < r["static_scalar_ops_before"]
    assert r["no_case_cost_regression"] is True
    assert r["negative_cases_ok"] is True
    assert r["mutation_test"]["ok"] is True
