from compiler_lab.pcr2_02a_validation import run

def test_pcr202a_owned_vec_allocator():
    r=run()
    assert r['proved'], r
    assert r['selected']=='H_OWNED_VEC_GEOMETRIC'
    assert r['move_ok'] and r['bounds_ok'] and r['oom_ok']
