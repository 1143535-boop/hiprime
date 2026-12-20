"""Exact host spectral data for antipodally twice punctured cubes (v3)."""
from fractions import Fraction
from math import comb, factorial

MAX_SPECTRAL_DIMENSION = 256


def _dimension(n):
    if type(n) is not int or not 2 <= n <= MAX_SPECTRAL_DIMENSION:
        raise ValueError('dimension must be an integer in [2, 256]')
    return n


def multiply(a, b):
    out = [0] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            out[i+j] += x*y
    return out


def evaluate(a, x):
    result = 0
    for c in reversed(a):
        result = result*x+c
    return result


def radial(n, parity):
    n = _dimension(n)
    if type(parity) is not int or parity not in (0, 1):
        raise ValueError('parity must be 0 or 1')
    indices = list(range(parity, n+1, 2))
    out = [0]*len(indices)
    for j in indices:
        term = [comb(n,j)]
        for k in indices:
            if k != j:
                term = multiply(term, [2*k-n, 1])
        for i,c in enumerate(term):
            out[i] += c
    scale = 1 << (n-1)
    if any(c % scale for c in out):
        raise ArithmeticError('nonintegral radial coefficient')
    return [c//scale for c in out]


def radial_quadratic(n, parity):
    """Exact secular polynomial using one product and synthetic division."""
    n = _dimension(n)
    if type(parity) is not int or parity not in (0, 1):
        raise ValueError('parity must be 0 or 1')
    indices = list(range(parity, n+1, 2))
    product = [1]
    for j in indices:
        product = multiply(product, [2*j-n, 1])
    out = [0]*len(indices)
    for j in indices:
        root = n-2*j
        q = [0]*len(indices)
        q[-1] = product[-1]
        for k in range(len(q)-2, -1, -1):
            q[k] = product[k+1]+root*q[k+1]
        if product[0]+root*q[0] != 0:
            raise ArithmeticError('nonzero secular division remainder')
        weight = comb(n,j)
        for k,c in enumerate(q):
            out[k] += weight*c
    scale = 1 << (n-1)
    if any(c % scale for c in out):
        raise ArithmeticError('nonintegral radial coefficient')
    return [c//scale for c in out]


def kac_minor(n, first, last):
    """Continuant for consecutive radial indices, inclusive."""
    prev, cur = [1], [0,1]
    if first > last:
        return prev
    for k in range(first+1,last+1):
        nxt = [0]+cur
        for i,c in enumerate(prev):
            nxt[i] -= k*(n-k+1)*c
        prev,cur = cur,nxt
    return cur


def _ratio(x):
    return {'numerator':x.numerator,'denominator':x.denominator}


def spectrum(n):
    n = _dimension(n)
    sectors = []
    for p in (0,1):
        r = radial_quadratic(n,p)
        indices = list(range(p,n+1,2))
        sectors.append({'parity':p,'radial_coefficients_ascending':r,
                        'integer_part':[{'value':n-2*j,'multiplicity':comb(n,j)-1} for j in indices if 0<j<n],
                        'radial_root_intervals':[[n-2*k,n-2*j] for j,k in zip(indices,indices[1:])],
                        'periodic':n<=4})
    result = {'dimension':n,'sector_size':(1<<(n-1))-1,'sectors':sectors,
              'K':kac_minor(n,0,n),'L':kac_minor(n,1,n),'M':kac_minor(n,1,n-1),
              'graph_periodic':n<=3}
    if n>=4:
        s0=sum((Fraction(comb(n,j),2*j) for j in range(2,n+1,2)),Fraction())
        s1=sum((Fraction(comb(n,j),2*j-1) for j in range(2,n+1,2)),Fraction())
        result['defect_strict_bounds']=[_ratio(1/s1),_ratio(1/s0)]
        result['scaled_defect_strict_bounds']=[_ratio(Fraction((n+1)*(n+2),n*(n+10))),_ratio(Fraction((1<<n)*(n+1),n*((1<<n)-n-1)))]
    if n>=4 and n & (n-1)==0:
        r=sectors[0]['radial_coefficients_ascending']
        shifted=[sum(r[j]*comb(j,k)*2**j for j in range(k,len(r))) for k in range(len(r))]
        lead=shifted[-1]
        if any(c%lead for c in shifted):
            raise ArithmeticError('nonintegral Eisenstein normalization')
        normalized=[c//lead for c in shifted]
        if any(c%2 for c in normalized[:-1]) or normalized[0]%4!=2:
            raise ArithmeticError('Eisenstein certificate failed')
        result['plus_eisenstein_at_2']=normalized
    return result
