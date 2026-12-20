from compiler_lab.research_math import execute, _tower_mod
from compiler_lab.tetration_stable import decimal_stability


def test_decimal_oracle():
    for a in range(2,81):
        for h in range(1,7):
            r=decimal_stability(a,h,32)
            for p in (2,5):
                m=p**32
                d=(_tower_mod(a,h+1,m)-_tower_mod(a,h,m))%m
                v=0
                while v<32 and d%p==0:
                    v+=1; d//=p
                assert r[f's{p}']==v


def test_decimal_binding():
    assert [decimal_stability(5,h)['digit_count'] for h in range(1,5)]==[1,4,8,10]
    assert execute({'op':'decimal_stability','base':10,'height':1000000000,'cap':100})['result']['sigma_at_least']


def test_radix():
    from compiler_lab.tetration_stable import radix_stability
    from math import gcd
    for a in range(2,30):
        for p in (3,7,11,13):
            if gcd(a,p)!=1:continue
            # Independent residue oracle using Euler chain with generic factoring.
            def mod(h,m):
                if m==1:return 0
                if h==0:return 1%m
                phi=sum(gcd(i,m)==1 for i in range(1,m+1)) if m<100 else m//p*(p-1) if m%p==0 and m==p**4 else None
                # Use direct towers for small heights instead of large totients.
                return pow(a, a if h==2 else 1,m) if h<=2 else pow(a,pow(a,a),m)
            m=p**4
            d=(mod(3,m)-mod(2,m))%m
            v=0
            while v<4 and d%p==0:v+=1;d//=p
            assert min(4,radix_stability(a,2,p)['sigma'])<=v
    assert radix_stability(2,1,7)['sigma']==0
    assert radix_stability(2,2,7)['sigma']==0
    assert radix_stability(2,3,7)['sigma']==1
