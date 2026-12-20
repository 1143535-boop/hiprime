from compiler_lab.pcr2_04c_validation import run


def test_pcr2_04c_proved():
    out=run()
    assert out["proved"] is True
    assert out["status"] == "PROVED"
    assert out["combined_status"] == "PROVED"
    assert out["selected"] == "H_TYPED_FILE_BUILTINS_LEXICAL_FINALIZER"
    assert out["next_selected"] == "H_ITERATORS_FOR_COLLECTION_ALGORITHMS"
    assert all(out["negative_cases"].values())
    assert out["corruption_detected"] is True
