from compiler_lab.r57_resource_validation import run
from compiler_lab.r3_05b_final_validation import residues, factors


def test_resource_contract():
    report = run()
    assert report['status'] == 'PROVED' and not report['blockers'], report
    assert all(report['checks'].values())


def test_cache_eviction_preserves_result():
    residues.cache_clear()
    expected = residues(3, 125, 4)
    for a in range(2, 9000):
        residues(a, 2, 1)
    assert residues.cache_info().currsize == 8192
    assert residues(3, 125, 4) == expected
    assert factors.cache_info().maxsize == 1024
