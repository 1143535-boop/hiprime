import pytest
from compiler_lab.punctured_cube import radial, radial_quadratic

@pytest.mark.parametrize('n',[2,3,4,5,16,32,64,128,256])
def test_exact_radial(n):
    for p in (0,1):
        assert radial(n,p)==radial_quadratic(n,p)

@pytest.mark.parametrize('n,p',[(True,0),(1,0),(257,0),(4,True),(4,2)])
def test_invalid_radial(n,p):
    with pytest.raises(ValueError):
        radial_quadratic(n,p)
