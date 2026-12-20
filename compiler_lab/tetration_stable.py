"""Exact decimal stability, Hinkulov v4, Theorem 3.1 and Corollary 3.3."""
from math import gcd
from .research_math import _integer, MAX_HEIGHT

MAX_STABLE_BASE = 10**256 - 1


def valuation(n: int, p: int) -> int:
    if type(n) is not int or n == 0 or p not in (2, 5):
        raise ValueError('nonzero integer and prime 2 or 5 required')
    count = 0
    while n % p == 0:
        n //= p
        count += 1
    return count


def parameters(base: int) -> tuple[int, int, int, int]:
    a = _integer(base, 'base', 3, MAX_STABLE_BASE)
    if gcd(a, 10) != 1:
        raise ValueError('base must be coprime to 10')
    r2 = valuation(a*a-1, 2)-1
    r5 = valuation(a**4-1, 5)
    b2 = valuation(a-1, 2)
    b5 = 0 if a % 20 in (3, 7) else r5 + valuation(a-1, 5)
    return r2, r5, b2, b5


def stable_digits(base: int, height: int) -> dict:
    h = _integer(height, 'height', 1, MAX_HEIGHT)
    r2, r5, b2, b5 = parameters(base)
    s2, s5 = h*r2+b2, (h-1)*r5+b5
    sigma = min(s2, s5)
    return {'s2': s2, 's5': s5, 'sigma': sigma,
            'digit_count': min(sigma, len(str(base))) if h == 1 else sigma}


def stabilization(base: int) -> dict:
    r2, r5, b2, b5 = parameters(base)
    c = min(r2, r5)
    def ceildiv(a, b):
        return -(-a//b)
    h = (max(1, ceildiv(b2-b5+r5, r5-r2)) if r2 < r5 else
         max(1, ceildiv(b5-b2-r5, r2-r5)) if r5 < r2 else 1)
    first = stable_digits(base, 1)
    sigma = first['sigma']
    bs = h+1 if h >= 2 else (1 if sigma == c else 2)
    return {'constant_speed': c, 'h_star': h, 'b_sigma': bs,
            'b_digit': 3 if h == 1 and sigma > first['digit_count'] else bs,
            'b_literal': bs if h >= 2 else (1 if sigma-min(valuation(base-1,2),valuation(base-1,5)) == c else 2)}


def decimal_stability(base: int, height: int, cap: int = 10**9) -> dict:
    """All decimal bases; exact counts below cap, explicit lower bounds at cap."""
    from .research_math import _capped_tower
    a = _integer(base, 'base', 2, MAX_STABLE_BASE)
    h = _integer(height, 'height', 1, MAX_HEIGHT)
    limit = _integer(cap, 'cap', 1, 10**9)
    def component(p):
        if a % p == 0:
            v = valuation(a, p)
            return min(limit, v * _capped_tower(a, h-1, (limit+v-1)//v))
        if p == 2:
            return min(limit, h*(valuation(a*a-1,2)-1)+valuation(a-1,2))
        o = next(i for i in (1,2,4) if pow(a,i,5)==1)
        r = valuation(a**4-1,5)
        v1 = r+valuation(a-1,5) if (a-1)%o==0 else 0
        v2 = r+v1 if (pow(a,a,o)-a)%o==0 else 0
        return min(limit, v1 if h==1 else (h-2)*r+v2)
    s2,s5 = component(2),component(5)
    sigma = min(s2,s5)
    # T_h has at least sigma digits except at small heights. Compare
    # against powers of ten only when needed; avoid materializing T_h.
    # For nonmultiples of ten, sigma <= linear unit valuation; for
    # multiples of ten, T_h >= 10**sigma, so no truncation is needed.
    if h == 1:
        digits = min(sigma,len(str(a)))
    elif h == 2:
        # Exact comparison by bounded exponentiation, with an explicit
        # resource ceiling for the rare ambiguous case.
        if sigma <= a*(len(str(a))-1):
            digits = sigma
        elif a <= 10000:
            power = a**a
            lo,hi = 0, min(sigma, power.bit_length())+1
            while lo+1<hi:
                mid=(lo+hi)//2
                if power>=10**mid: lo=mid
                else: hi=mid
            digits=min(sigma,lo+1)
        else:
            raise ValueError('digit comparison exceeds resource domain')
    else:
        digits = sigma
    return {'s2':s2,'s5':s5,'sigma':sigma,'digit_count':digits,
            's2_at_least':s2==limit,'s5_at_least':s5==limit,
            'sigma_at_least':sigma==limit,'digit_count_at_least':digits==limit,'cap':limit}


def radix_stability(base: int, height: int, radix: int) -> dict:
    """Remark 4.2, coprime radices <= 10000; exact leading-zero count."""
    a = _integer(base,'base',2,MAX_STABLE_BASE)
    h = _integer(height,'height',1,MAX_HEIGHT)
    b = _integer(radix,'radix',2,10000)
    if gcd(a,b)!=1:
        raise ValueError('radix must be coprime to base')
    from .research_math import _capped_tower
    def factors(n):
        out={}; p=2
        while p*p<=n:
            while n%p==0: out[p]=out.get(p,0)+1; n//=p
            p+=1
        if n>1: out[n]=1
        return out
    def vp(n,p):
        v=0
        while n%p==0: v+=1; n//=p
        return v
    def mod(k,m):
        if m==1:return 0
        if k==0:return 1%m
        phi=m
        for p in factors(m):phi=phi//p*(p-1)
        e=_capped_tower(a,k-1,phi)
        if e==phi:e=mod(k-1,phi)+phi
        return pow(a,e,m)
    values={}
    for p,e in factors(b).items():
        if p==2:s=h*(valuation(a*a-1,2)-1)+valuation(a-1,2)
        else:
            o=next(i for i in range(1,p) if pow(a,i,p)==1)
            # Modular lifting avoids constructing a**o.
            q=p; r=0
            while pow(a,o,q)==1:r+=1; q*=p
            j=0
            while mod(j+1,o)!=mod(j,o):j+=1
            # Before persistence starts, a later valuation is zero.
            if h<j:s=0
            else:
                v=vp(a-1,p)
                for k in range(1,min(h,j+1)+1):
                    v=r+v if mod(k,o)==mod(k-1,o) else 0
                s=v+max(0,h-j-1)*r
        values[str(p)]=s
    return {'radix':b,'valuations':values,'sigma':min(values[str(p)]//e for p,e in factors(b).items())}
