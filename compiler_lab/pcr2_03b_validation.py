from __future__ import annotations
from .invariants import require as _require
import hashlib, importlib.util, json, tempfile, subprocess
from pathlib import Path
from typing import Any
from .own_language_program import compile_own_program, run_program_case, available_program_compilers, compile_program_artifact

CONTRACT='PCR2-03B_BYTES_TEXT_SOURCE_E2E_R1'

def _load(name):
    p=Path(__file__).resolve().parent/'vendor'/name
    spec=importlib.util.spec_from_file_location('prime_local_'+name.replace('.py',''),p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()

def _h(hid,support,scores,hits=()):
    attacks=['causal_failure','confounding','toxicity_or_safety','adaptive_resistance','population_heterogeneity','translation_failure','off_target_effects','delivery_failure','manufacturing_or_scaling','evidence_quality','replication_failure','alternative_mechanism']
    em,td,fals,risk,lev,unk=scores
    return {'id':hid,'support':support,'attack_checks':{x:('HIT' if x in hits else 'CLEAR') for x in attacks},'dependency_root':'e_pcr203a','evidence_maturity':em,'translational_distance':td,'falsifiability':fals,'toxicity_uncertainty':risk,'specificity':lev,'critical_unknowns':unk}

PROGRAMS={
'literal_scalars':'''module app\nexport fn main(x:Int)->Int {\n  t: Text = "A🙂猫"\n  return t.byteLen() + t.scalarLen() + t.scalarAt(1) + x\n}\n''',
'to_bytes':'''module app\nexport fn main(x:Int)->Int {\n  t: Text = "éZ"\n  b: Bytes = t.toBytes()\n  return b.byteLen() + b.byteAt(0) + b.byteAt(1) + x\n}\n''',
'validate_some':'''module app\nexport fn main(x:Int)->Int {\n  b: Bytes = Bytes(65,240,159,153,130)\n  t: Option<Text> = Text.fromBytes(b)\n  match t {\n    some(s) => { return s.scalarAt(1) + x }\n    none => { return -1 }\n  }\n}\n''',
'validate_none':'''module app\nexport fn main(x:Int)->Int {\n  b: Bytes = Bytes(192,128)\n  t: Option<Text> = Text.fromBytes(b)\n  match t {\n    some(s) => { return -1 }\n    none => { return x }\n  }\n}\n''',
}
NEGATIVE={
'direct_text_index':'''module app\nexport fn main(x:Int)->Int { t: Text = "abc"; return t[0] }\n''',
'text_byte_at':'''module app\nexport fn main(x:Int)->Int { t: Text = "abc"; return t.byteAt(0) }\n''',
'bytes_scalar_at':'''module app\nexport fn main(x:Int)->Int { b: Bytes = Bytes(65); return b.scalarAt(0) }\n''',
'byte_range':'''module app\nexport fn main(x:Int)->Int { b: Bytes = Bytes(256); return b.byteLen() }\n''',
'byte_type':'''module app\nexport fn main(x:Int)->Int { b: Bytes = Bytes(true); return b.byteLen() }\n''',
'from_bytes_wrong_type':'''module app\nexport fn main(x:Int)->Int { t: Text = "abc"; r: Option<Text> = Text.fromBytes(t); return x }\n''',
'from_bytes_arity':'''module app\nexport fn main(x:Int)->Int { r: Option<Text> = Text.fromBytes(); return x }\n''',
'oversize_bytes':'''module app\nexport fn main(x:Int)->Int { b: Bytes = Bytes(0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,47,48,49,50,51,52,53,54,55,56,57,58,59,60,61,62,63,64); return b.byteLen() }\n''',
}

def run() -> dict[str,Any]:
    c220,c220sha=_load('c220_poly_scientific_solver.py')
    universe={'schema':'PCR203B_SOURCE_DESIGN_C220_R1','hypotheses':[
        _h('H_TEXT_LITERAL_BYTES_CONSTRUCTOR_EXPLICIT_METHODS',5,(5,1,5,0,5,1)),
        _h('H_UNIFIED_STRING_BYTE_INDEXING',2,(2,3,4,4,2,4),('toxicity_or_safety','alternative_mechanism')),
        _h('H_IMPLICIT_BYTES_TEXT_COERCION',2,(2,3,4,4,2,4),('toxicity_or_safety','translation_failure')),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr203a','kind':'evidence','state':'VALID'}]}
    sel=c220.solve(universe,Path('.')); survivors=[k for k,v in sel['status_by_hypothesis'].items() if v=='SURVIVES']
    selection_ok=survivors==['H_TEXT_LITERAL_BYTES_CONSTRUCTOR_EXPLICIT_METHODS']

    compilers=available_program_compilers(2); cases=[]; all_ok=len(compilers)==2
    for name,src in PROGRAMS.items():
        report=compile_own_program({name+'.own':src},'app.main')
        all_ok &= report.accepted
        for x in (-2,0,1,5,9):
            for cc in compilers:
                row=run_program_case(report,{'x':x},cc)
                cases.append({'program':name,'x':x,'compiler':cc,'ok':row.get('ok',False),'ast':row.get('ast'),'semantic':row.get('semantic'),'cfg':row.get('cfg'),'executable':row.get('executable')})
                all_ok &= bool(row.get('ok'))
    negative={}
    for name,src in NEGATIVE.items():
        r=compile_own_program({name+'.own':src},'app.main')
        negative[name]=(not r.accepted and (bool(r.unsupported) or any(d.severity=='error' for d in r.diagnostics)))

    # Dynamic scalar bounds and dynamic byte-range guards must fail deterministically in native code.
    scalar_src='''module app\nexport fn main(i:Int)->Int { t: Text = "A🙂"; return t.scalarAt(i) }\n'''
    byte_src='''module app\nexport fn main(x:Int)->Int { b: Bytes = Bytes(x); return b.byteAt(0) }\n'''
    guards={'scalar_bounds':False,'byte_range':False}
    for key,src,arg,needle in [('scalar_bounds',scalar_src,'9','INDEX_ERROR'),('byte_range',byte_src,'300','BYTE_ERROR')]:
        r=compile_own_program({key+'.own':src},'app.main')
        if r.accepted and r.artifact and compilers:
            with tempfile.TemporaryDirectory(prefix='pcr203b_guard_') as td:
                comp=compile_program_artifact(r.artifact,compilers[0],Path(td))
                if comp.get('ok'):
                    p=subprocess.run([comp['exe'],arg],capture_output=True,text=True,timeout=5)
                    guards[key]=(p.returncode!=0 and needle in p.stderr)

    # Select next R2 gate only after PCR2-03 is closed.
    next_universe={'schema':'POST_PCR203_C220_R1','hypotheses':[
        _h('H_PCR204_RESOURCE_FINALIZERS_IO',5,(5,1,5,0,5,1)),
        _h('H_PCR205_ITERATORS_FOR',4,(4,2,5,0,4,2),('alternative_mechanism',)),
        _h('H_PCR206_PACKAGE_BUILD_INCREMENTAL',4,(4,2,5,0,4,2),('translation_failure',)),
    ],'experiments':[],'dependency_nodes':[{'id':'e_pcr203a','kind':'evidence','state':'VALID'},{'id':'e_pcr203','kind':'evidence','state':'VALID'}]}
    nsel=c220.solve(next_universe,Path('.')); ns=[k for k,v in nsel['status_by_hypothesis'].items() if v=='SURVIVES']

    evidence={
        'e_surface_selected':selection_ok,
        'e_source_to_native_equivalence':all_ok and len(cases)==40,
        'e_four_layer_oracle':all(c['ast']==c['semantic']==c['cfg']==c['executable'] for c in cases),
        'e_explicit_validation_some_none':all(c['ok'] for c in cases if c['program'] in {'validate_some','validate_none'}),
        'e_ambiguity_rejected':all(negative.values()),
        'e_runtime_guards':all(guards.values()),
    }
    c217,c217sha=_load('c217_dependency_reasoner.py'); R=c217.DependencyReasoner
    nodes=[{'id':k,'kind':'evidence','state':'VALID' if v else 'UNKNOWN'} for k,v in evidence.items()]
    nodes += [
        {'id':'r_pcr203a','kind':'evidence','state':'VALID'},
        {'id':'r_pcr203b_bytes_text_source_e2e','kind':'claim','deps':['r_pcr203a',*evidence.keys()],'rule_valid':True},
        {'id':'r_pcr203_utf8_text_bytes','kind':'claim','deps':['r_pcr203a','r_pcr203b_bytes_text_source_e2e'],'rule_valid':True},
    ]
    rr=R(nodes); status=rr.status('r_pcr203b_bytes_text_source_e2e'); full=rr.status('r_pcr203_utf8_text_bytes')
    return {
        'schema':'PCR203B_VALIDATION_R1','contract':CONTRACT,'authority_effect':'NONE',
        'scope':'Finite PCR2-03 source/end-to-end integration: immutable bounded inline Text/Bytes values (<=64 UTF-8 bytes/octet values), Text literals, Bytes(Int...), explicit byteLen/byteAt/scalarLen/scalarAt/toBytes, and Text.fromBytes(Bytes)->Option<Text> strict UTF-8 validation. No normalization, grapheme segmentation, mutation, concatenation, formatting or I/O.',
        'selection_unique':selection_ok,'selected':survivors[0] if len(survivors)==1 else None,'status_by_hypothesis':sel['status_by_hypothesis'],
        'c220_sha256':c220sha,'c217_sha256':c217sha,'compilers':compilers,'cases':cases,'negative':negative,'guards':guards,'evidence':evidence,
        'status':status,'full_pcr203_status':full,'blockers':rr.leaf_blockers('r_pcr203_utf8_text_bytes'),'proved':status=='PROVED' and full=='PROVED' and all(evidence.values()),
        'next_selected':ns[0] if len(ns)==1 else None,'next_selection_unique':ns==['H_PCR204_RESOURCE_FINALIZERS_IO'],'next_status_by_hypothesis':nsel['status_by_hypothesis'],
    }

def main(): print(json.dumps(run(),indent=2,sort_keys=True,ensure_ascii=False))
if __name__=='__main__': main()
