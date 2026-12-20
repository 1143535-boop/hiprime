"""Finite PCR2-08A acceptance gate. Requires GCC, Clang+wasm-ld and Node."""
from compiler_lab.pcr2_08a_validation import run


def test_pcr2_08a_bounded_compatibility():
    report = run()
    assert report['proved'], report
    assert report['fuzz']['cases'] == 166
    assert report['malformed']['cases'] == 36
    assert report['matrix']['source_input_cases'] == 20
    assert report['multi3']['cases'] == 96
    assert report['multi3']['mismatches'] == 0
