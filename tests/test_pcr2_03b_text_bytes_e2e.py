from compiler_lab.pcr2_03b_validation import run

def test_pcr203b_bytes_text_source_e2e():
    r=run()
    assert r['proved'], r
    assert r['full_pcr203_status']=='PROVED'
    assert len(r['cases'])==40
    assert all(r['negative'].values())
    assert all(r['guards'].values())
    assert r['next_selected']=='H_PCR204_RESOURCE_FINALIZERS_IO'
