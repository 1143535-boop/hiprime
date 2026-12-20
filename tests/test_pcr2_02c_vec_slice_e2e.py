from compiler_lab.pcr2_02c_validation import run

def test_pcr2_02c_and_full_pcr202_proved():
    r=run()
    assert r['selection_unique']
    assert r['selected']=='H_METHOD_SURFACE_OVER_PROVED_VEC_SLICE'
    assert r['proved']
    assert r['status']=='PROVED'
    assert r['full_pcr202_status']=='PROVED'
    assert len(r['cases'])==40
    assert all(r['negative'].values())
    assert all(r['evidence'].values())
