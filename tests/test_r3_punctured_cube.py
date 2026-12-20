from compiler_lab.punctured_cube import spectrum
from compiler_lab.r3_05b_cube_validation import run


def test_exact_cube_contract():
    report=run()
    assert report['status']=='PROVED' and all(report['checks'].values())


def test_small_spectra():
    assert spectrum(3)['graph_periodic']
    s=spectrum(4)
    assert not s['graph_periodic'] and all(x['periodic'] for x in s['sectors'])
    assert s['sectors'][0]['radial_coefficients_ascending']==[-12,0,1]
    assert not any(x['periodic'] for x in spectrum(5)['sectors'])
