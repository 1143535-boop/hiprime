"""Independent local replay, exact matrix oracle, C220/C217 evidence."""
from collections import Counter
from itertools import product
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import zipfile
import contextlib
import io
from .symbolic_pauli import Pauli, bcc_classes, bcc_certificate, SymbolicQuantumAdapter, execute
from .heterogeneous_runtime import HeterogeneousRuntime, DomainRequest, Transfer
from .pcr2_05a_validation import _h, _load

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT/'research/HINKULOV_PHYSICS_GITHUB_RELEASE_v1.19.zip'
SOURCE_SHA = '6be07bfc24be6e96611a16648049e22a10aebe226a677df496132d443afad43c'


def require(condition, message):
    if not condition: raise AssertionError(message)


def matrix(p):
    # Direct action on computational basis: Z first, then X.
    size = 1 << p.n
    return tuple(tuple((1j**p.phase)*(-1)**((j & p.z).bit_count()) if i == (j ^ p.x) else 0
                       for j in range(size)) for i in range(size))


def matmul(a,b):
    return tuple(tuple(sum(x*y for x,y in zip(row,col)) for col in zip(*b)) for row in a)


def run():
    require(hashlib.sha256(SOURCE.read_bytes()).hexdigest()==SOURCE_SHA,'source zip digest')
    with zipfile.ZipFile(SOURCE) as archive, tempfile.TemporaryDirectory() as td:
        checksums = archive.read('SHA256SUMS.txt').decode().splitlines()
        for row in checksums:
            digest,name = row.split(maxsplit=1)
            require(hashlib.sha256(archive.read(name.strip())).hexdigest()==digest, name)
        stem='code/HINKULOV_BCC_594_GAUSS_CLASS_REPLAY_v1'
        recorded=json.loads(archive.read(stem+'.json'))
        script=Path(td)/'replay.py'; script.write_bytes(archive.read(stem+'.py'))
        with contextlib.redirect_stdout(io.StringIO()): original=runpy.run_path(str(script))
        require(json.loads(script.with_suffix('.json').read_text())==recorded,'original replay mismatch')
    vertices,edges,gauss,terms=bcc_classes()
    require(vertices==original['vertices'] and edges==original['edges'],'graph mismatch')
    key=lambda p:(p.x,p.z)
    require([key(p) for p in gauss]==original['G'],'Gauss list mismatch')
    for kind,items in terms.items():
        require(Counter(map(key,items))==Counter(original['terms'][kind]),kind+' operator multiset mismatch')
    result=bcc_certificate()
    require(all(result[k]==recorded[k] for k in ('vertices','edges','qubits','gauss_generators','classes','pairwise_term_gauss_checks')),'summary mismatch')
    # All one- and two-qubit group elements incl. all phases, with exact Gaussian integer matrices.
    algebra=0; adjoints=0
    for n in (1,2):
        items=[Pauli(n,x,z,p) for x,z,p in product(range(1<<n),range(1<<n),range(4))]
        matrices={p:matrix(p) for p in items}
        for a in items:
            ma=matrices[a]
            require(matrix(a.adjoint())==tuple(tuple(v.conjugate() for v in row) for row in zip(*ma)),'adjoint')
            adjoints+=1
            for b in items:
                ab=matmul(ma,matrices[b]); ba=matmul(matrices[b],ma)
                require(matrix(a.multiply(b))==ab and a.commutes(b)==(ab==ba),'algebra')
                algebra+=1
    require(not Pauli.supports(594,[0]).commutes(gauss[0]),'negative Gauss control')
    bad=0
    for f in (lambda:Pauli(0),lambda:Pauli(1,2),lambda:Pauli(1,True),lambda:Pauli(1,phase=4),lambda:Pauli(1).multiply(Pauli(2)),lambda:Pauli.supports(1,[1]),lambda:execute({'op':'bcc594','extra':0})):
        try: f()
        except ValueError: bad+=1
        else: raise AssertionError('invalid input accepted')
    adapter=SymbolicQuantumAdapter(); runtime=HeterogeneousRuntime([adapter]); cap=frozenset({'quantum-access'})
    req={'op':'commutes','left':Pauli(1,1).to_dict(),'right':Pauli(1,0,1).to_dict()}
    def dispatch(op,value,mode='read',caps=cap,transferred=cap):
        return runtime.run(DomainRequest('quantum',op,(Transfer('input',mode,value),),caps,transferred))
    good=dispatch('pauli.evaluate',req)
    require(good.ok and good.value['result'] is False and good.ownership=={'input':'returned'},'adapter')
    require(not dispatch('pauli.evaluate',req,caps=frozenset()).ok and not dispatch('pauli.evaluate',req,transferred=frozenset()).ok and not dispatch('pauli.evaluate',req,mode='take').ok,'boundary')
    q=adapter.allocate(); require(dispatch('qubit.x',q,'take').ok and dispatch('qubit.measure',q,'take').value==1,'legacy delegation')
    c220,s220=_load('c220_poly_scientific_solver.py')
    selection=c220.solve({'schema':'R306_SELECTION_R1','hypotheses':[
        _h('H_EXACT_SYMBOLIC_HOST',5,(5,1,5,0,5,1)),
        _h('H_EXPONENTIAL_STATE_VECTOR',1,(1,4,1,5,1,5),('translation_failure',)),
        _h('H_UNRECOVERED_FULL_JW_CLAIM',1,(1,4,1,5,1,5),('evidence_quality',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr202','kind':'evidence','state':'VALID'}]},ROOT)
    selected=[k for k,v in selection['status_by_hypothesis'].items() if v=='SURVIVES']
    checks={'e_design':selected==['H_EXACT_SYMBOLIC_HOST'],'e_source_integrity':len(checksums)==5,'e_original_replay':True,'e_exact_graph_and_multisets':True,'e_all_commutations':result['pairwise_term_gauss_checks']==1003104,'e_matrix':algebra==4352,'e_adjoint':adjoints==80,'e_negative':bad==7,'e_adapter_and_boundary':True}
    c217,s217=_load('c217_dependency_reasoner.py')
    claim='r_r306_symbolic_class_certificate'
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in checks.items()]
    nodes.append({'id':claim,'kind':'claim','deps':list(checks),'rule_valid':True})
    reasoner=c217.DependencyReasoner(nodes); status=reasoner.status(claim)
    return {'schema':'R306_SYMBOLIC_CLASS_CERTIFICATE_R1','status':status,'proved':status=='PROVED' and all(checks.values()),'selected':selected,'evidence':checks,'counts':{'matrix_pairs':algebra,'adjoints':adjoints,'invalid_inputs':bad},'certificate':result,'source_zip_sha256':SOURCE_SHA,'source_files':checksums,'source_limitations':recorded['limitations'],'c220_sha256':s220,'c217_sha256':s217,'blockers':reasoner.leaf_blockers(claim)}


if __name__=='__main__':
    report=run(); print(json.dumps(report,indent=2)); raise SystemExit(0 if report['proved'] else 1)
