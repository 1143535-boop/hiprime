"""Independent direct finite oracles and native Q4 execution for R3-05A/B baseline."""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
import itertools
import json
from pathlib import Path
import random
import subprocess
import tempfile
from . import research_math as m
from .own_language_program import build_own_program_executable
from .pcr2_05a_validation import _h, _load


def direct_cube(values):
    size = len(values)
    dim = size.bit_length() - 1
    bits = [tuple((x >> i) & 1 for i in range(dim)) for x in range(size)]
    mob = [sum((-1)**(sum(s)-sum(x))*v for x,v in zip(bits,values)
               if all(a<=b for a,b in zip(x,s))) for s in bits]
    zet = [sum(v for x,v in zip(bits,values) if all(a<=b for a,b in zip(x,s))) for s in bits]
    wal = [sum((-1)**sum(a*b for a,b in zip(x,s))*v for x,v in zip(bits,values)) for s in bits]
    ban = [Fraction(sum(values[x+(1<<i)]-values[x] for x in range(size) if bits[x][i]==0),size//2)
           for i in range(dim)]
    adj = [sum(v for x,v in zip(bits,values) if sum(a!=b for a,b in zip(x,s))==1) for s in bits]
    return mob,zet,wal,ban,adj,[dim*v-a for v,a in zip(values,adj)]


def small_tower_cap(a,h,cap):
    # Iterative saturating exponent, independent of production's logarithmic descent.
    v = min(1,cap)
    for _ in range(h):
        if v == cap:
            break
        value = 1
        for _ in range(v):
            value *= a
            if value >= cap:
                value = cap
                break
        v = value
    return v


def crt_oracle(a,h,modulus):
    @lru_cache(None)
    def residue(height,mod):
        if mod==1: return 0
        if height==0: return 1%mod
        residues=[]
        rest=mod
        for p in (2,5):
            q,k=1,0
            while rest%p==0:
                rest//=p; q*=p; k+=1
            if k==0: continue
            if a%p==0:
                e=small_tower_cap(a,height-1,k)
                r=0 if e==k else pow(a,e,q)
            else:
                # Carmichael exponent on prime power; separate CRT components.
                period=q//p*(p-1)
                if p==2 and k>=3: period//=2
                r=pow(a,residue(height-1,period),q)
            residues.append((r,q))
        if rest!=1: raise AssertionError('unexpected prime')
        return sum(r*(mod//q)*pow(mod//q,-1,q) for r,q in residues)%mod
    return residue(h,modulus)


def native_q4():
    path=Path(__file__).resolve().parents[1]/'examples/r3_math/cube4.prime'
    source={path.name:path.read_text(encoding='utf-8')}
    count=0
    with tempfile.TemporaryDirectory() as td:
        for fn in ('distance','walsh_sign'):
            exe=Path(td)/fn
            build=build_own_program_executable(source,'cube4.'+fn,exe)
            if not build.get('ok'): raise AssertionError(build)
            for x,y in itertools.product(range(-1,17),repeat=2):
                if not (0<=x<16 and 0<=y<16): expected=-1 if fn=='distance' else 0
                elif fn=='distance': expected=sum(a!=b for a,b in zip(f'{x:04b}',f'{y:04b}'))
                else: expected=(-1)**sum(a==b=='1' for a,b in zip(f'{x:04b}',f'{y:04b}'))
                result=subprocess.run([exe,str(x),str(y)],capture_output=True,text=True,timeout=5)
                if result.returncode or f'RESULT:I:{expected}\n' not in result.stdout:
                    raise AssertionError((fn,x,y,expected,result.stdout,result.stderr))
                count+=1
    return count


def run():
    rng=random.Random(305)
    cubes=[[v] for v in (-1,0,1)] + [list(v) for v in itertools.product((-1,0,1),repeat=4)]
    cubes += [[rng.randint(-1000,1000) for _ in range(1<<n)] for n in range(1,8) for _ in range(4)]
    cube_matches=0
    for v in cubes:
        actual=tuple(fn(v) for fn in (m.mobius,m.zeta,m.walsh,m.banzhaf,m.adjacency,m.laplacian))
        if actual!=direct_cube(v): raise AssertionError(('cube',v))
        if m.zeta(m.mobius(v))!=v or m.walsh(m.walsh(v))!=[len(v)*x for x in v]: raise AssertionError('inverse')
        cube_matches+=1
    spectral=0
    for n in range(7):
        for mask in range(1<<n):
            v=[(-1)**((x&mask).bit_count()) for x in range(1<<n)]
            if m.adjacency(v)!=[(n-2*mask.bit_count())*x for x in v]: raise AssertionError('spectrum')
            spectral+=1
    deletion=0
    for n in range(5):
        for x in range(1<<n):
            removed=[y for y in range(1<<n) if y!=x][:2]
            expected={y for y in range(1<<n) if y not in removed and sum(a!=b for a,b in zip(f'{x:0{n}b}',f'{y:0{n}b}'))==1}
            if set(m.neighbors(n,x,removed))!=expected: raise AssertionError('deleted vertices')
            deletion+=1
    tower_cases=0
    for a,h,d in itertools.product((2,3,4,5,6,7,10,11,25,100,999999999,10**9),(0,1,2,3,4,5,10,100,10**9),(1,2,8,32,64)):
        if m.tetration_mod10(a,h,d)!=crt_oracle(a,h,10**d): raise AssertionError((a,h,d))
        tower_cases+=1
    direct=0
    for a,hmax in ((2,5),(3,3),(4,3),(5,3),(6,3),(7,3),(10,2)):
        tower=1
        for h in range(hmax+1):
            if h: tower=a**tower
            for d in (1,8,64):
                if m.tetration_mod10(a,h,d)!=tower%10**d: raise AssertionError('direct tower')
                direct+=1
    suffix=0
    for a,h,d in itertools.product((2,3,5,7,10,11),(0,1,2,5,100),(1,8,64)):
        x=str(crt_oracle(a,h,10**d)).zfill(d); y=str(crt_oracle(a,h+1,10**d)).zfill(d)
        n=next((i for i,(l,r) in enumerate(zip(reversed(x),reversed(y))) if l!=r),d)
        if m.matching_suffix(a,h,d)!={'base':a,'height':h,'digits':d,'left':x,'right':y,'matching_digits':n,'at_least':n==d,'scope':'consecutive tower suffix only'}: raise AssertionError('suffix')
        suffix+=1
    native=native_q4()
    bad=0
    for f,args in [(m.walsh,([],)),(m.mobius,([1,2,3],)),(m.zeta,([True],)),(m.banzhaf,([10**19],)),(m.neighbors,(3,1,[1])),(m.neighbors,(3,0,[1,1])),(m.tetration_mod10,(1,1,1)),(m.tetration_mod10,(3,-1,1)),(m.tetration_mod10,(3,1,65)),(m.matching_suffix,(3,10**9,1))]:
        try: f(*args)
        except ValueError: bad+=1
        else: raise AssertionError(('invalid input',args))
    c220,s220=_load('c220_poly_scientific_solver.py')
    selection=c220.solve({'schema':'R305_SELECTION_R1','hypotheses':[
        _h('H_EXACT_BOUNDED_BASELINE_WITH_INDEPENDENT_ORACLES',5,(5,1,5,0,5,1)),
        _h('H_FLOATING_POINT_HUGE_TOWERS',1,(1,4,1,5,1,5),('translation_failure',)),
        _h('H_ATTRIBUTE_UNAVAILABLE_PAPER_FORMULA',1,(1,4,1,5,1,5),('evidence_quality',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},Path('.'))
    survivors=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_design':survivors==['H_EXACT_BOUNDED_BASELINE_WITH_INDEPENDENT_ORACLES'],'e_cube':cube_matches==112,'e_spectral':spectral==127,'e_deletion':deletion==31,'e_tower_crt':tower_cases==540,'e_direct_tower':direct==87,'e_suffix':suffix==90,'e_native':native==648,'e_invalid':bad==10}
    c217,s217=_load('c217_dependency_reasoner.py')
    claim='r_r305_exact_baseline'
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    nodes.append({'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner=c217.DependencyReasoner(nodes)
    status=reasoner.status(claim)
    return {'schema':'R305_EXACT_BASELINE_R1','status':status,'proved':status=='PROVED' and all(checks.values()),'selected':survivors,'evidence':checks,'counts':{'cube_vectors':cube_matches,'spectral_characters':spectral,'punctured_neighbor_cases':deletion,'towers_crt':tower_cases,'direct_towers':direct,'suffix_cases':suffix,'native_q4':native,'invalid_cases':bad},'c220_sha256':s220,'c217_sha256':s217,'blockers':reasoner.leaf_blockers(claim),'scope':'standard exact baseline only; specific research definitions not recovered'}


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
