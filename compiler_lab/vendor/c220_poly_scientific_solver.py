#!/usr/bin/env python3
import argparse, hashlib, importlib.util, io, json, random, statistics, sys, time, types, zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Set, Tuple

ATTACK_LIBRARY=(
    'causal_failure','confounding','toxicity_or_safety','adaptive_resistance',
    'population_heterogeneity','translation_failure','off_target_effects',
    'delivery_failure','manufacturing_or_scaling','evidence_quality',
    'replication_failure','alternative_mechanism'
)
ATTACK_VALUES={'CLEAR','HIT','UNKNOWN','HARD_FAIL'}
RUBRIC_FIELDS=('evidence_maturity','translational_distance','falsifiability','toxicity_uncertainty','specificity','critical_unknowns')
C217_SOURCE_SHA256='11d028457466095c656c856a5f69478ced05acde70cd8915bf1c52b47e0bb630'
GRID_BASE=6
GRID_K=6
GRID_SIZE=GRID_BASE**GRID_K
GRID_THRESHOLD=192
_C217_CACHE={}

@dataclass(frozen=True)
class Hypothesis:
    hid:str
    support:int
    attacks:Dict[str,str]
    dependency_root:str
    evidence_maturity:int
    translational_distance:int
    falsifiability:int
    toxicity_uncertainty:int
    specificity:int
    critical_unknowns:int

@dataclass(frozen=True)
class Experiment:
    eid:str
    distinguishes:frozenset
    cost:int
    directness:int


def _sha(b:bytes)->str:return hashlib.sha256(b).hexdigest()

def load_c217_reasoner(_lineage_unused=None):
    local=Path(__file__).resolve().parent/'c217_dependency_reasoner.py'
    src=local.read_bytes(); got=_sha(src)
    if got!=C217_SOURCE_SHA256: raise ValueError(f'C217 source hash mismatch: {got}')
    key=str(local.resolve())
    if key in _C217_CACHE:return _C217_CACHE[key]
    mod=types.ModuleType('c217_dependency_reasoner_phone')
    exec(compile(src,'c217_dependency_reasoner.py','exec'),mod.__dict__)
    _C217_CACHE[key]=(mod.DependencyReasoner,got)
    return _C217_CACHE[key]

def rubric_tuple(h:Hypothesis)->Tuple[int,...]:
    vals=(h.evidence_maturity, 5-h.translational_distance, h.falsifiability,
          5-h.toxicity_uncertainty, h.specificity, 5-h.critical_unknowns)
    if any(v<0 or v>=GRID_BASE for v in vals): raise ValueError('rubric values must normalize to 0..5')
    return vals

def dominates(a:Hypothesis,b:Hypothesis)->bool:
    x=rubric_tuple(a);y=rubric_tuple(b)
    return all(i>=j for i,j in zip(x,y)) and any(i>j for i,j in zip(x,y))

def pairwise_dominated(hs:List[Hypothesis])->Set[str]:
    out=set()
    for b in hs:
        for a in hs:
            if a.hid!=b.hid and dominates(a,b): out.add(b.hid);break
    return out

def _grid_index(t):
    idx=0;s=1
    for v in t:idx+=v*s;s*=GRID_BASE
    return idx

def grid_dominated(hs:List[Hypothesis])->Set[str]:
    occ=[0]*GRID_SIZE
    tuples={h.hid:rubric_tuple(h) for h in hs}
    for t in tuples.values():occ[_grid_index(t)]+=1
    suf=occ.copy();stride=1
    for _dim in range(GRID_K):
        block=stride*GRID_BASE
        for start in range(0,GRID_SIZE,block):
            for off in range(stride):
                for v in range(GRID_BASE-2,-1,-1):
                    i=start+v*stride+off;suf[i]+=suf[i+stride]
        stride*=GRID_BASE
    out=set()
    for hid,t in tuples.items():
        i=_grid_index(t)
        if suf[i]-occ[i]>0:out.add(hid)
    return out

def adaptive_dominated(hs:List[Hypothesis]):
    if len(hs)<GRID_THRESHOLD:return pairwise_dominated(hs),'PAIRWISE_EXACT'
    return grid_dominated(hs),'GRID_EXACT'


def parse_input(raw):
    hyps=[]
    for x in raw['hypotheses']:
        amap=dict(x.get('attack_checks',{}))
        for k,v in amap.items():
            if k not in ATTACK_LIBRARY: raise ValueError('unknown attack category '+k)
            if v not in ATTACK_VALUES: raise ValueError('bad attack value '+v)
        hyps.append(Hypothesis(x['id'],int(x['support']),amap,x['dependency_root'],
            int(x['evidence_maturity']),int(x['translational_distance']),int(x['falsifiability']),
            int(x['toxicity_uncertainty']),int(x['specificity']),int(x['critical_unknowns'])))
    exps=[Experiment(x['id'],frozenset(x['distinguishes']),int(x['cost']),int(x['directness'])) for x in raw['experiments']]
    return hyps,exps,raw['dependency_nodes']

def classify(h:Hypothesis, dep_status:str):
    missing=[a for a in ATTACK_LIBRARY if a not in h.attacks]
    hard=[a for a,v in h.attacks.items() if v=='HARD_FAIL']
    hits=[a for a,v in h.attacks.items() if v=='HIT']
    unknown=[a for a,v in h.attacks.items() if v=='UNKNOWN']
    blockers=[]
    if hard:return 'REFUTED',{'missing_attack_classes':missing,'hard_falsifiers':hard,'hits':hits,'unknown_attacks':unknown,'blockers':['HARD_FALSIFIER']}
    if missing:blockers.append('INCOMPLETE_ATTACK_COVERAGE')
    if dep_status!='PROVED':blockers.append('DEPENDENCY_'+dep_status)
    if h.support<=0:blockers.append('NO_SUPPORT')
    if len(hits)>h.support+2:blockers.append('ATTACK_PRESSURE_EXCEEDS_SUPPORT')
    return ('UNKNOWN' if blockers else 'SURVIVES'),{'missing_attack_classes':missing,'hard_falsifiers':hard,'hits':hits,'unknown_attacks':unknown,'blockers':blockers}

def choose_experiment(experiments:List[Experiment],active:Set[str]):
    best=None;best_key=None
    for e in experiments:
        covered=len(active.intersection(e.distinguishes))
        if not covered:continue
        key=(covered*1000//max(1,e.cost),e.directness,covered,-e.cost,e.eid)
        if best_key is None or key>best_key:best=e;best_key=key
    return best

def solve(raw,c219_zip:Path):
    t0=time.perf_counter();hyps,exps,nodes=parse_input(raw)
    DependencyReasoner,c217_hash=load_c217_reasoner(c219_zip)
    dep=DependencyReasoner(nodes)
    dep_status={h.hid:dep.status(h.dependency_root) for h in hyps}
    status={};details={}
    for h in hyps:
        status[h.hid],details[h.hid]=classify(h,dep_status[h.hid])
        details[h.hid]['dependency_status']=dep_status[h.hid]
        if dep_status[h.hid]!='PROVED':
            details[h.hid]['dependency_witness']=dep.witness_path(h.dependency_root)
            details[h.hid]['dependency_blockers']=dep.leaf_blockers(h.dependency_root)
    survivors=[h for h in hyps if status[h.hid]=='SURVIVES']
    dominated,engine=adaptive_dominated(survivors)
    for hid in dominated:status[hid]='DOMINATED';details[hid]['blockers'].append('PARETO_DOMINATED')
    active={hid for hid,st in status.items() if st in {'SURVIVES','UNKNOWN'}}
    exp=choose_experiment(exps,active)
    elapsed=time.perf_counter()-t0
    return {
      'status_by_hypothesis':status,'details':details,'active':sorted(active),
      'next_experiment':None if exp is None else exp.eid,
      'attack_library_processed':list(ATTACK_LIBRARY),
      'dependency_engine':'C217_CANONICAL_DEPENDENCY_REASONER','c217_source_sha256':c217_hash,
      'dominance_engine':engine,'runtime_s':elapsed,
      'complexity':'O(V+G + H*A + min(H^2*K, GRID_K*6^GRID_K+H) + X*H); STRICT_FINITE_P with fixed signed rubric bins',
      'global_optimum_claim':False,'authority_effect':'NONE','research_sandbox_only':True,
      'scope':'best-supported result inside declared finite candidate/evidence/attack universe'
    }

def pdac_fixture():
    def attacks(hits=()):
        return {a:('HIT' if a in hits else 'CLEAR') for a in ATTACK_LIBRARY}
    hs=[
      {'id':'H_CHEMO_COMBO','support':4,'attack_checks':attacks({'toxicity_or_safety','adaptive_resistance','population_heterogeneity'}),'dependency_root':'r_chemo','evidence_maturity':4,'translational_distance':1,'falsifiability':4,'toxicity_uncertainty':3,'specificity':3,'critical_unknowns':2},
      {'id':'H_CTLA4_WINDOW','support':4,'attack_checks':attacks({'toxicity_or_safety','population_heterogeneity','translation_failure','evidence_quality'}),'dependency_root':'r_ctla4','evidence_maturity':3,'translational_distance':2,'falsifiability':5,'toxicity_uncertainty':4,'specificity':5,'critical_unknowns':3},
      {'id':'H_FERROPTOSIS','support':4,'attack_checks':attacks({'toxicity_or_safety','population_heterogeneity','translation_failure','evidence_quality'}),'dependency_root':'r_ferro','evidence_maturity':2,'translational_distance':3,'falsifiability':4,'toxicity_uncertainty':5,'specificity':3,'critical_unknowns':5},
    ]
    nodes=[]
    for h in hs:
        es=[]
        for j in range(4):
            eid=h['id']+'_e'+str(j);es.append(eid);nodes.append({'id':eid,'kind':'evidence','state':'VALID'})
        nodes.append({'id':h['dependency_root'],'kind':'claim','deps':es,'rule_valid':True})
    exps=[
      {'id':'E_HUMAN_PAIRED_BIOMARKER_PANEL','distinguishes':['H_CTLA4_WINDOW','H_FERROPTOSIS'],'cost':2,'directness':5},
      {'id':'E_CONTROLLED_INCREMENTAL_EFFICACY','distinguishes':['H_CHEMO_COMBO','H_CTLA4_WINDOW'],'cost':5,'directness':5},
      {'id':'E_SELECTIVITY_WINDOW','distinguishes':['H_FERROPTOSIS'],'cost':3,'directness':4},
    ]
    return {'schema':'C220_SCIENTIFIC_UNIVERSE_V1','hypotheses':hs,'experiments':exps,'dependency_nodes':nodes}

def make_synthetic(n,seed=220):
    rng=random.Random(seed+n);nodes=[];hs=[]
    for i in range(n):
        eid=f'e{i}';rid=f'r{i}';nodes.append({'id':eid,'kind':'evidence','state':'VALID'});nodes.append({'id':rid,'kind':'claim','deps':[eid],'rule_valid':True})
        hits=set(rng.sample(list(ATTACK_LIBRARY),rng.randrange(0,5)))
        hs.append({'id':f'H{i}','support':rng.randrange(1,6),'attack_checks':{a:('HIT' if a in hits else 'CLEAR') for a in ATTACK_LIBRARY},'dependency_root':rid,
                   'evidence_maturity':rng.randrange(0,6),'translational_distance':rng.randrange(0,6),'falsifiability':rng.randrange(0,6),
                   'toxicity_uncertainty':rng.randrange(0,6),'specificity':rng.randrange(0,6),'critical_unknowns':rng.randrange(0,6)})
    exps=[]
    for j in range(max(4,n//16)):
        cover=sorted({f'H{rng.randrange(n)}' for _ in range(8)})
        exps.append({'id':f'E{j}','distinguishes':cover,'cost':rng.randrange(1,10),'directness':rng.randrange(1,6)})
    return {'schema':'C220_SYNTHETIC','hypotheses':hs,'experiments':exps,'dependency_nodes':nodes}

def benchmark_dominance(seed=220):
    rows=[]
    for n in (128,256,512,1024,2048,4096):
        rng=random.Random(seed+n)
        hs=[]
        clear={a:'CLEAR' for a in ATTACK_LIBRARY}
        for i in range(n):
            hs.append(Hypothesis(f'H{i}',4,clear,f'r{i}',rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6)))
        pt=[];gt=[]
        reps=3 if n<=2048 else 2
        for _ in range(reps):
            t=time.perf_counter();p=pairwise_dominated(hs);pt.append(time.perf_counter()-t)
            t=time.perf_counter();g=grid_dominated(hs);gt.append(time.perf_counter()-t)
            assert p==g
        adaptive='PAIRWISE_EXACT' if n<GRID_THRESHOLD else 'GRID_EXACT'
        chosen=statistics.median(pt if adaptive=='PAIRWISE_EXACT' else gt)
        rows.append({'H':n,'pairwise_median_s':statistics.median(pt),'grid_median_s':statistics.median(gt),'adaptive_engine':adaptive,'adaptive_median_s':chosen,'equivalent':True,'speedup_vs_pairwise_x':statistics.median(pt)/chosen})
    return rows

def quality_suite(c219_zip):
    cases=[]
    def ck(name,cond):cases.append({'name':name,'ok':bool(cond)})
    raw=pdac_fixture();r=solve(raw,c219_zip)
    ck('pdac_one_pass_statuses',r['status_by_hypothesis']=={'H_CHEMO_COMBO':'SURVIVES','H_CTLA4_WINDOW':'SURVIVES','H_FERROPTOSIS':'DOMINATED'})
    ck('pdac_next_test',r['next_experiment']=='E_HUMAN_PAIRED_BIOMARKER_PANEL')
    ck('all_attack_classes',len(r['attack_library_processed'])==len(ATTACK_LIBRARY))
    ck('c217_exact_source',r['c217_source_sha256']==C217_SOURCE_SHA256)
    ck('no_authority',r['authority_effect']=='NONE' and r['research_sandbox_only'])
    ck('no_global_optimum',r['global_optimum_claim'] is False)
    # hard falsifier
    x=pdac_fixture();x['hypotheses'][0]['attack_checks']['toxicity_or_safety']='HARD_FAIL';rr=solve(x,c219_zip);ck('hard_falsifier',rr['status_by_hypothesis']['H_CHEMO_COMBO']=='REFUTED')
    # missing attack class => UNKNOWN rather than fake certainty
    x=pdac_fixture();del x['hypotheses'][0]['attack_checks']['confounding'];rr=solve(x,c219_zip);ck('missing_attack_unknown',rr['status_by_hypothesis']['H_CHEMO_COMBO']=='UNKNOWN')
    # dependency cycle uses C217 semantics and blocks certainty
    x=pdac_fixture();x['dependency_nodes']=[n for n in x['dependency_nodes'] if n['id']!='r_chemo']+[{'id':'r_chemo','kind':'claim','deps':['loop']},{'id':'loop','kind':'claim','deps':['r_chemo']}];rr=solve(x,c219_zip);ck('dependency_cycle_unknown',rr['status_by_hypothesis']['H_CHEMO_COMBO']=='UNKNOWN')
    # dependency blocker
    x=pdac_fixture();
    for n in x['dependency_nodes']:
        if n['id']=='H_CTLA4_WINDOW_e0':n['state']='UNKNOWN'
    rr=solve(x,c219_zip);ck('dependency_blocker_unknown',rr['status_by_hypothesis']['H_CTLA4_WINDOW']=='UNKNOWN')
    # dominance engines exact equivalent
    rng=random.Random(220);clear={a:'CLEAR' for a in ATTACK_LIBRARY};hs=[Hypothesis(f'Q{i}',4,clear,f'r{i}',rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6),rng.randrange(0,6)) for i in range(900)]
    ck('dominance_exact_equivalence',pairwise_dominated(hs)==grid_dominated(hs))
    ck('adaptive_large_uses_grid',adaptive_dominated(hs)[1]=='GRID_EXACT')
    # unknown attack value is represented but does not mint authority
    x=pdac_fixture();x['hypotheses'][1]['attack_checks']['alternative_mechanism']='UNKNOWN';rr=solve(x,c219_zip);ck('unknown_attack_preserved', 'alternative_mechanism' in rr['details']['H_CTLA4_WINDOW']['unknown_attacks'])
    failed=[c for c in cases if not c['ok']]
    return {'total':len(cases),'passed':len(cases)-len(failed),'failed':failed}

def benchmark_integrated(c219_zip):
    # First call includes canonical bridge load; subsequent calls represent warm production runtime.
    _=solve(make_synthetic(8,999),c219_zip)
    rows=[]
    for n in (64,256,1024,4096):
        raw=make_synthetic(n,220)
        samples=[]
        for _ in range(3):
            t=time.perf_counter();r=solve(raw,c219_zip);samples.append(time.perf_counter()-t)
        rows.append({'H':n,'median_s':statistics.median(samples),'max_s':max(samples),'dominance_engine':r['dominance_engine'],'status_counts':{s:list(r['status_by_hypothesis'].values()).count(s) for s in ('REFUTED','DOMINATED','UNKNOWN','SURVIVES')}})
    return rows

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--parent',required=True);ap.add_argument('--input');ap.add_argument('--out',required=True);ap.add_argument('--benchmark',action='store_true');a=ap.parse_args()
    raw=json.loads(Path(a.input).read_text(encoding='utf-8')) if a.input else pdac_fixture()
    result=solve(raw,Path(a.parent))
    out={'schema':'C220_ONE_PASS_POLY_SCIENTIFIC_SOLVER_2026-09-24','canonical_status':'CANONICAL_A_CYCLE','result':result,'quality':quality_suite(Path(a.parent))}
    if a.benchmark:
        out['dominance_benchmark']=benchmark_dominance()
        out['integrated_scaling']=benchmark_integrated(Path(a.parent))
    out['status']='PASS' if out['quality']['passed']==out['quality']['total'] else 'FAIL'
    Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'status':out['status'],'quality':out['quality'],'result':out['result']},ensure_ascii=False))
if __name__=='__main__':main()
