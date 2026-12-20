from compiler_lab.pcr2_01_validation import run_pcr201_validation


def test_pcr201_proved():
    r=run_pcr201_validation()
    assert r["proved"], r
    assert r["case_count"] == 20
    assert r["mismatches"] == []
    assert r["negative_cases_ok"]
    assert r["bounds_ok"]
    assert r["layout_ok"]
    assert r["no_hidden_heap"]
    assert len(r["roadmap_selection"]["production_r2_gates"]) == 8
