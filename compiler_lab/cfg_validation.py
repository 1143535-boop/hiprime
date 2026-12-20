from __future__ import annotations
from copy import deepcopy
from itertools import product
from typing import Any
from .cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa, compute_dominators, eval_semantic_function, eval_cfg


def _c(v,t="Int"): return {"op":"const","value":v,"type":t}
def _v(n): return {"op":"var","name":n}
def _bin(op,a,b,t="Int"): return {"op":op,"args":[a,b],"type":t}

FIXTURES=[
 {"id":"straight","fn":{"name":"f","params":[],"return_type":"Int","body":[{"op":"let","name":"x","type":"Int","value":_c(2)},{"op":"return","value":_v("x")}]},"inputs":[{}],"accept":True},
 {"id":"branch_phi","fn":{"name":"f","params":[{"name":"c","type":"Bool"}],"return_type":"Int","body":[{"op":"let","name":"x","type":"Int","value":_c(1)},{"op":"if","cond":_v("c"),"then":[{"op":"assign","name":"x","type":"Int","value":_c(2)}],"else":[{"op":"assign","name":"x","type":"Int","value":_c(3)}]},{"op":"return","value":_v("x")}]},"inputs":[{"c":False},{"c":True}],"accept":True},
 {"id":"nested_phi","fn":{"name":"f","params":[{"name":"a","type":"Bool"},{"name":"b","type":"Bool"}],"return_type":"Int","body":[{"op":"let","name":"x","type":"Int","ownership":"owned","effects":["io"],"value":{"op":"const","value":1,"type":"Int","ownership":"owned","effects":["io"]}},{"op":"if","cond":_v("a"),"then":[{"op":"if","cond":_v("b"),"then":[{"op":"assign","name":"x","type":"Int","ownership":"owned","effects":["io"],"value":{"op":"const","value":7,"type":"Int","ownership":"owned","effects":["io"]}}],"else":[{"op":"assign","name":"x","type":"Int","ownership":"owned","effects":["io"],"value":{"op":"const","value":8,"type":"Int","ownership":"owned","effects":["io"]}}]}],"else":[{"op":"assign","name":"x","type":"Int","ownership":"owned","effects":["io"],"value":{"op":"const","value":9,"type":"Int","ownership":"owned","effects":["io"]}}]},{"op":"return","value":_v("x")}]},"inputs":[{"a":a,"b":b} for a,b in product((False,True),repeat=2)],"accept":True},
 {"id":"arithmetic","fn":{"name":"f","params":[{"name":"x","type":"Int"}],"return_type":"Int","body":[{"op":"let","name":"y","type":"Int","value":_bin("mul",_v("x"),_c(2))},{"op":"return","value":_bin("add",_v("y"),_c(1))}]},"inputs":[{"x":x} for x in (-3,0,4)],"accept":True},
 {"id":"use_before_def","fn":{"name":"f","params":[],"return_type":"Int","body":[{"op":"return","value":_v("x")}]},"inputs":[],"accept":False,"code":"USE_BEFORE_DEF"},
 {"id":"partial_branch_def","fn":{"name":"f","params":[{"name":"c","type":"Bool"}],"return_type":"Int","body":[{"op":"if","cond":_v("c"),"then":[{"op":"let","name":"x","type":"Int","value":_c(1)}],"else":[]},{"op":"return","value":_v("x")}]},"inputs":[],"accept":False,"code":"USE_BEFORE_DEF"},
 {"id":"return_type_mismatch","fn":{"name":"f","params":[],"return_type":"Bool","body":[{"op":"return","value":_c(1)}]},"inputs":[],"accept":False,"code":"RETURN_TYPE_MISMATCH"},
 {"id":"non_bool_branch","fn":{"name":"f","params":[],"return_type":"Int","body":[{"op":"if","cond":_c(1),"then":[{"op":"return","value":_c(1)}],"else":[{"op":"return","value":_c(2)}]}]},"inputs":[],"accept":False,"code":"NON_BOOL_BRANCH"},
]


def _all_simple_paths(succ: dict[str,list[str]], start: str, target: str) -> list[list[str]]:
    out=[]
    def dfs(n,path):
        if n==target: out.append(path+[n]); return
        for nx in succ.get(n,[]):
            if nx not in path: dfs(nx,path+[n])
    dfs(start,[])
    return out


def _brute_dominators(fn) -> dict[str,list[str]]:
    ver=verify_cfg_ssa(fn); succ=ver["successors"]
    out={}
    for b in succ:
        paths=_all_simple_paths(succ,fn.entry,b)
        if not paths: out[b]=[b]; continue
        inter=set(paths[0])
        for p in paths[1:]: inter &= set(p)
        out[b]=sorted(inter)
    return out


def run_cfg_validation() -> dict[str,Any]:
    rows=[]; semantic_ok=True; interp_cases=0; interp_mismatches=[]; phi_seen=False; annotation_ok=True
    for fx in FIXTURES:
        low=lower_typed_semantic_function(fx["fn"])
        codes=[d.code for d in low.diagnostics]
        if low.function:
            ver=verify_cfg_ssa(low.function)
            codes += [d["code"] for d in ver["diagnostics"]]
        else: ver={"accepted":False,"diagnostics":[],"dominators":{}}
        actual=low.accepted and ver["accepted"]
        ok=actual==fx["accept"] and (fx.get("code") is None or fx["code"] in codes)
        semantic_ok &= ok
        oracle_ok=True
        if low.function and ver["accepted"]:
            brute=_brute_dominators(low.function)
            algo={k:sorted(v) for k,v in compute_dominators(low.function).items()}
            oracle_ok=(brute==algo); semantic_ok &= oracle_ok
            phi_seen |= any(i.op=="phi" for b in low.function.blocks for i in b.instructions)
            for vid,m in low.function.values.items():
                if m.kind in {"instruction","phi"}:
                    ins=next((i for b in low.function.blocks for i in b.instructions if i.result==vid),None)
                    if ins:
                        annotation_ok &= (ins.annotations.get("type")==m.type and ins.annotations.get("ownership")==m.ownership and ins.annotations.get("effects",[])==list(m.effects))
            for inp in fx.get("inputs",[]):
                interp_cases += 1
                a=eval_semantic_function(fx["fn"],inp); b=eval_cfg(low.function,inp)
                if a!=b: interp_mismatches.append({"fixture":fx["id"],"input":inp,"semantic":a,"cfg":b})
        rows.append({"id":fx["id"],"expected_accept":fx["accept"],"actual_accept":actual,"ok":ok,"codes":codes,"dominance_oracle_ok":oracle_ok,"lowering":low.to_dict(),"verification":ver})

    # Mutation tests prove verifier rejects malformed SSA independently of the lowerer.
    base=lower_typed_semantic_function(FIXTURES[1]["fn"]).function
    mutation=[]
    m=deepcopy(base); merge=next(b for b in m.blocks if any(i.op=="phi" for i in b.instructions)); phi=next(i for i in merge.instructions if i.op=="phi"); phi.phi_inputs.pop(next(iter(phi.phi_inputs)))
    r=verify_cfg_ssa(m); mutation.append({"id":"phi_pred_removed","rejected":not r["accepted"],"codes":[x["code"] for x in r["diagnostics"]]})
    m=deepcopy(base); target=next(b for b in m.blocks if b.id!=m.entry); target.terminator=None
    r=verify_cfg_ssa(m); mutation.append({"id":"terminator_removed","rejected":not r["accepted"],"codes":[x["code"] for x in r["diagnostics"]]})
    m=deepcopy(base); ins=next(i for b in m.blocks for i in b.instructions if i.result and i.annotations); ins.annotations["type"]="Corrupt"
    r=verify_cfg_ssa(m); mutation.append({"id":"annotation_corrupt","rejected":not r["accepted"],"codes":[x["code"] for x in r["diagnostics"]]})
    mutations_ok=all(x["rejected"] for x in mutation)
    proved=semantic_ok and not interp_mismatches and mutations_ok and phi_seen and annotation_ok
    return {"schema":"CFG_SSA_VALIDATION_R1","contract":{"structured_typed_semantic_ir":True,"basic_blocks":True,"terminators":["jump","branch","return"],"ssa_single_definition":True,"branch_phi_join":True,"iterative_dominance":True,"use_before_def_check":True,"type_annotation_preserved":True,"ownership_annotation_preserved":True,"effect_annotation_preserved":True,"loops":False,"exceptions_as_cfg_edges":False,"memory_ssa":False},"fixture_count":len(FIXTURES),"semantic_ok":semantic_ok,"phi_seen":phi_seen,"annotation_preservation_ok":annotation_ok,"interpreter_equivalence":{"cases":interp_cases,"mismatches":interp_mismatches,"proved":not interp_mismatches},"independent_dominance_oracle":"all simple entry-to-block path intersection","mutation_tests":mutation,"mutation_tests_ok":mutations_ok,"rows":rows,"proved":proved,"authority_effect":"NONE"}
