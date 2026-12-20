from compiler_lab.pcr2_02b_validation import run

def test_pcr2_02b_borrowed_slice_proved():
    r=run()
    assert r['selection_unique']
    assert r['selected']=='H_BORROWED_SLICE_OVER_OWNED_VEC'
    assert r['proved']
    assert not r['blockers']
    assert all(r['evidence'].values())
