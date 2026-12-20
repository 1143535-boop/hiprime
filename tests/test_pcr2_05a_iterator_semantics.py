from compiler_lab.pcr2_05a_validation import run

def test_pcr2_05a_iterator_semantic_law():
    r=run()
    assert r['proved'], r
    assert r['selected']=='H_BORROWED_ITERATOR_OPTION_NEXT'
    assert r['state_machine_cases'] == 340
    assert r['mismatches'] == []
