#!/usr/bin/env python3
import argparse, json, random, statistics, time
from collections import deque
from pathlib import Path

TERMINAL_BAD={'INVALID','UNKNOWN'}

class DependencyReasoner:
    """Finite AND-dependency reasoner with explicit provenance.

    It deliberately does NOT solve global minimum-proof/minimum-unsat-core
    problems.  It returns a canonical shortest witness path and the complete
    reachable leaf-blocker set; both are polynomial.
    """
    def __init__(self, nodes):
        self.nodes={n['id']:dict(n) for n in nodes}
        self.deps={k:list(v.get('deps',[])) for k,v in self.nodes.items()}
        self.rev={k:[] for k in self.nodes}
        for u,ds in self.deps.items():
            for d in ds:
                if d not in self.nodes: raise KeyError(f'missing dependency {d}')
                self.rev[d].append(u)
        self.scc_id,self.circular=self._tarjan()
        self.memo={}

    def _tarjan(self):
        index=0; stack=[]; on=set(); idx={}; low={}; comps=[]
        def visit(v):
            nonlocal index
            idx[v]=low[v]=index; index+=1; stack.append(v); on.add(v)
            for w in self.deps[v]:
                if w not in idx:
                    visit(w); low[v]=min(low[v],low[w])
                elif w in on: low[v]=min(low[v],idx[w])
            if low[v]==idx[v]:
                comp=[]
                while True:
                    w=stack.pop();on.remove(w);comp.append(w)
                    if w==v:break
                comps.append(comp)
        for v in self.nodes:
            if v not in idx:visit(v)
        sid={}; circular=set()
        for i,c in enumerate(comps):
            for v in c:sid[v]=i
            if len(c)>1: circular.update(c)
            elif c and c[0] in self.deps[c[0]]: circular.add(c[0])
        return sid,circular

    def status(self, node_id):
        if node_id in self.memo:return self.memo[node_id]
        n=self.nodes[node_id]
        if n.get('kind')=='evidence':
            st=n.get('state','UNKNOWN')
            out='PROVED' if st=='VALID' else ('REFUTED' if st=='COUNTEREXAMPLE' else 'BLOCKED')
            self.memo[node_id]=out; return out
        if node_id in self.circular:
            # A proof component with no acyclic discharge is not accepted.
            self.memo[node_id]='CIRCULAR'; return 'CIRCULAR'
        ds=[self.status(d) for d in self.deps[node_id]]
        proof=bool(n.get('rule_valid',True) and ds and all(s=='PROVED' for s in ds))
        attack=bool(n.get('counterexample_valid',False))
        if proof and attack:out='INCONSISTENT'
        elif attack:out='REFUTED'
        elif proof:out='PROVED'
        else:out='BLOCKED'
        self.memo[node_id]=out;return out

    def leaf_blockers(self, root):
        # Complete reachable blocker set, not an NP-hard global minimum core.
        q=deque([root]);seen=set();bad=set()
        while q:
            v=q.popleft()
            if v in seen:continue
            seen.add(v);n=self.nodes[v]
            if v in self.circular:
                bad.add('CYCLE:'+str(self.scc_id[v]));continue
            if n.get('kind')=='evidence':
                if n.get('state','UNKNOWN') in TERMINAL_BAD: bad.add(v)
                continue
            if n.get('counterexample_valid'):bad.add(v+':COUNTEREXAMPLE')
            for d in self.deps[v]:q.append(d)
        return sorted(bad)

    def witness_path(self, root):
        # Canonical shortest path to a blocker/cycle/counterexample.
        q=deque([(root,[root])]);seen={root}
        while q:
            v,path=q.popleft();n=self.nodes[v]
            if v in self.circular:return path+['CYCLE:'+str(self.scc_id[v])]
            if n.get('counterexample_valid'):return path+['COUNTEREXAMPLE']
            if n.get('kind')=='evidence' and n.get('state','UNKNOWN') in TERMINAL_BAD:return path
            for d in sorted(self.deps[v]):
                if d not in seen:seen.add(d);q.append((d,path+[d]))
        return []

class IncrementalDAG:
    def __init__(self, evidence_count=2500, claim_count=7500, seed=217):
        rng=random.Random(seed)
        self.e=evidence_count; self.n=evidence_count+claim_count
        self.deps=[[] for _ in range(self.n)]; self.rev=[[] for _ in range(self.n)]
        self.base=[True]*self.n
        for i in range(evidence_count,self.n):
            width=2+(i%2)
            pool=i
            ds=set()
            while len(ds)<width:ds.add(rng.randrange(pool))
            self.deps[i]=sorted(ds)
            for d in ds:self.rev[d].append(i)
        self.state=[True]*self.n
        self.full_recompute()
    def full_recompute(self):
        st=self.state
        for i in range(self.e,self.n):st[i]=all(st[d] for d in self.deps[i])
    def clone(self):
        x=object.__new__(IncrementalDAG);x.e=self.e;x.n=self.n;x.deps=self.deps;x.rev=self.rev;x.base=list(self.base);x.state=list(self.state);return x
    def update_incremental(self,eid,value):
        self.state[eid]=value
        impacted=set();q=deque(self.rev[eid])
        while q:
            v=q.popleft()
            if v in impacted:continue
            impacted.add(v);q.extend(self.rev[v])
        # IDs are topological because dependencies only point backward.
        for i in sorted(impacted):self.state[i]=all(self.state[d] for d in self.deps[i])
        return len(impacted)
    def update_full(self,eid,value):
        self.state[eid]=value;self.full_recompute()


def quality_suite(seed=217):
    cases=[]
    def ck(name,got,exp):cases.append({'name':name,'ok':got==exp,'got':got,'expected':exp})
    nodes=[
      {'id':'e1','kind':'evidence','state':'VALID'},
      {'id':'e2','kind':'evidence','state':'VALID'},
      {'id':'c1','kind':'claim','deps':['e1','e2'],'rule_valid':True},
    ]
    r=DependencyReasoner(nodes);ck('basic_proof',r.status('c1'),'PROVED')
    nodes[1]['state']='UNKNOWN';r=DependencyReasoner(nodes);ck('missing_premise',r.status('c1'),'BLOCKED');ck('witness',['c1','e2'] in [r.witness_path('c1')],True)
    nodes[1]['state']='VALID';nodes[2]['counterexample_valid']=True;r=DependencyReasoner(nodes);ck('proof_attack_collision',r.status('c1'),'INCONSISTENT')
    cyc=[{'id':'a','kind':'claim','deps':['b']},{'id':'b','kind':'claim','deps':['a']}];r=DependencyReasoner(cyc);ck('cycle',r.status('a'),'CIRCULAR')
    # Metamorphic renamed chains + blocker localization.
    rng=random.Random(seed)
    for i in range(180):
        prefix='N'+str(rng.randrange(10**12))
        bad=(i%4==0)
        ns=[{'id':prefix+'e0','kind':'evidence','state':'VALID'},
            {'id':prefix+'e1','kind':'evidence','state':'UNKNOWN' if bad else 'VALID'},
            {'id':prefix+'c0','kind':'claim','deps':[prefix+'e0',prefix+'e1']},
            {'id':prefix+'c1','kind':'claim','deps':[prefix+'c0']}]
        rr=DependencyReasoner(ns)
        ck('rename_status:'+str(i),rr.status(prefix+'c1'),'BLOCKED' if bad else 'PROVED')
        if bad:ck('rename_blocker:'+str(i),rr.leaf_blockers(prefix+'c1'),[prefix+'e1'])
    # Direct attacks on otherwise complete chains.
    for i in range(120):
        p='A'+str(i)
        ns=[{'id':p+'e','kind':'evidence','state':'VALID'},
            {'id':p+'c','kind':'claim','deps':[p+'e'],'counterexample_valid':i%2==0}]
        rr=DependencyReasoner(ns);ck('attack:'+str(i),rr.status(p+'c'),'INCONSISTENT' if i%2==0 else 'PROVED')
    # Cycles under arbitrary renaming.
    for i in range(80):
        p='Z'+str(rng.randrange(10**12));ns=[{'id':p+'0','kind':'claim','deps':[p+'1']},{'id':p+'1','kind':'claim','deps':[p+'2']},{'id':p+'2','kind':'claim','deps':[p+'0']}]
        rr=DependencyReasoner(ns);ck('cycle_transfer:'+str(i),rr.status(p+'0'),'CIRCULAR')
    failed=[c for c in cases if not c['ok']]
    return {'total':len(cases),'passed':len(cases)-len(failed),'failed':failed[:20],
            'dimensions':['dependency_closure','circularity_detection','counterexample_collision','blocker_localization','canonical_witness_path','metamorphic_rename_transfer']}

def perf_suite(seed=217):
    base=IncrementalDAG(seed=seed)
    rng=random.Random(seed);updates=[(rng.randrange(base.e), bool(rng.randrange(2))) for _ in range(350)]
    full=base.clone();inc=base.clone()
    full_times=[];inc_times=[];imp=[]
    for eid,val in updates:
        t=time.perf_counter();full.update_full(eid,val);full_times.append(time.perf_counter()-t)
        t=time.perf_counter();imp.append(inc.update_incremental(eid,val));inc_times.append(time.perf_counter()-t)
    assert full.state==inc.state
    fm=sum(full_times);im=sum(inc_times)
    return {
      'nodes':base.n,'evidence_nodes':base.e,'updates':len(updates),
      'total_s':{'full_recompute':fm,'incremental':im},
      'median_update_s':{'full_recompute':statistics.median(full_times),'incremental':statistics.median(inc_times)},
      'speedup_total_x':fm/im if im else None,
      'impacted_nodes':{'median':statistics.median(imp),'max':max(imp),'mean':sum(imp)/len(imp)},
      'equivalent_final_state':True,
      'complexity':{'initial_build':'O(V+E)','cycle_detection':'O(V+E)','full_recompute':'O(V+E)','incremental_update':'O(V_impacted+E_impacted) worst-case O(V+E)','classification':'STRICT_FINITE_P'}
    }

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--out',required=True);a=ap.parse_args()
    out={'schema':'C217_DEPENDENCY_REASONING_BENCHMARK_2026-09-24',
         'scope':'structural dependency reasoning; no human-IQ/consciousness/general-intelligence claim',
         'quality':quality_suite(),'performance':perf_suite()}
    out['status']='PASS' if out['quality']['passed']==out['quality']['total'] and out['performance']['equivalent_final_state'] else 'FAIL'
    Path(a.out).write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False))
if __name__=='__main__':main()
