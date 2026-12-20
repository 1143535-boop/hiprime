from test_pcr2_05c_collection_algorithms_recovered import assert_four_levels, make
from compiler_lab.own_language_program import available_program_compilers


def test_nested_arithmetic():
    assert_four_levels('xs:Vec<Int> = Vec(2,3)\nreturn (xs.sum()+xs.count())*2-xs.count()', 12, available_program_compilers(limit=2))


def test_nested_borrow_and_arity():
    for body, code in [('mut xs:Vec<Int> = Vec(1,2)\nsl:MutSlice<Int> = xs.sliceMut(0,2)\nreturn xs.sum()+1', 'SLICE_BORROW_CONFLICT'), ('xs:Vec<Int> = Vec(1)\nreturn 1+xs.count(2)', 'METHOD_ARITY')]:
        report = make(body)
        assert not report.accepted
        assert code in {d.code for d in report.diagnostics}
