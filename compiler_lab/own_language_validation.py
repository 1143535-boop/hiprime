from __future__ import annotations
from .invariants import require as _require

import importlib.util
from pathlib import Path
from typing import Any

from .own_language import parse_own_source, lex_own
from .own_language_design import run_frontend_design_selection
from .cfg_ssa import lower_typed_semantic_function, verify_cfg_ssa, eval_semantic_function, eval_cfg


VALID_FIXTURES = [
    {
        "id":"straight_inferred",
        "source":"""fn calc(x: Int) -> Int {\n  y := x * 2\n  return y + 1\n}\n""",
        "inputs":[{"x":-3},{"x":0},{"x":4}],
        "expected":[-5,1,9],
    },
    {
        "id":"branch_mutation",
        "source":"""fn choose(c: Bool, x: Int) -> Int {\n  mut y: Int = x\n  if c {\n    y = y + 10\n  } else {\n    y = y - 10\n  }\n  return y\n}\n""",
        "inputs":[{"c":True,"x":5},{"c":False,"x":5}],
        "expected":[15,-5],
    },
    {
        "id":"ownership_effect_surface",
        "source":"""module lab.core\nimport math.base\n\nexport fn gate(mut x: Int, take token: Int) -> Bool with async, throw GateError requires clock, gpu.access on gpu {\n  return x == token\n}\n""",
        "inputs":[{"x":1,"token":1},{"x":1,"token":2}],
        "expected":[True,False],
        "surface":{
            "module":"lab.core","imports":["math.base"],"exported":True,
            "modes":["mut","take"],"effects":["async","throw:GateError"],
            "capabilities":["clock","gpu.access"],"domain":"gpu",
        },
    },
    {
        "id":"newline_optional_semicolon",
        "source":"""fn f(x: Int) -> Int {\n  mut y: Int = x; y = y + 1\n  return y;\n}\n""",
        "inputs":[{"x":7}],"expected":[8],
    },
]

INVALID_FIXTURES = [
    {"id":"syntax_missing_colon","source":"fn f(x Int) -> Int { return x }","code":"PARSE_ERROR"},
    {"id":"immutable_assignment","source":"fn f() -> Int {\n  x: Int = 1\n  x = 2\n  return x\n}\n","code":"MUTATE_IMMUTABLE"},
    {"id":"type_mismatch","source":"fn f() -> Int {\n  x: Bool = 1\n  return 1\n}\n","code":"TYPE_MISMATCH"},
    {"id":"unresolved","source":"fn f() -> Int {\n  return missing\n}\n","code":"UNRESOLVED_NAME"},
    {"id":"non_bool_if","source":"fn f() -> Int {\n  if 1 { return 1 } else { return 2 }\n}\n","code":"NON_BOOL_BRANCH"},
    {"id":"bad_domain","source":"fn f() -> Int on magic { return 1 }","code":"PARSE_ERROR"},
]

OUTSIDE_LOWERING = [
    {"id":"generic_deferred","source":"fn id<T>(x: T) -> T { return x }","unsupported":"generic_function_lowering"},
]



def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_own_frontend",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def run_own_language_validation() -> dict[str,Any]:
    design=run_frontend_design_selection()
    rows=[]; valid_ok=True; cases=0; mismatches=[]; surface_ok=True
    for fx in VALID_FIXTURES:
        r=parse_own_source(fx["source"],fx["id"])
        codes=[d.code for d in r.diagnostics]
        cfg_ok=False; per=[]
        if r.accepted and len(r.semantic_functions)==1:
            fn=r.semantic_functions[0]
            low=lower_typed_semantic_function(fn)
            ver=verify_cfg_ssa(low.function) if low.function else {"accepted":False,"diagnostics":[]}
            cfg_ok=low.accepted and ver["accepted"]
            if cfg_ok:
                for inp,exp in zip(fx["inputs"],fx["expected"]):
                    cases+=1
                    sem=eval_semantic_function(fn,inp); cfg=eval_cfg(low.function,inp)
                    ok=(sem==cfg==exp)
                    if not ok: mismatches.append({"fixture":fx["id"],"input":inp,"expected":exp,"semantic":sem,"cfg":cfg})
                    per.append({"input":inp,"expected":exp,"semantic":sem,"cfg":cfg,"ok":ok})
        if "surface" in fx and r.module:
            f=r.module.functions[0]; s=fx["surface"]
            actual={"module":r.module.name,"imports":r.module.imports,"exported":f.exported,"modes":[p.mode for p in f.params],"effects":f.effects,"capabilities":f.capabilities,"domain":f.domain}
            this_surface=actual==s; surface_ok &= this_surface
        else: this_surface=True; actual=None
        ok=r.accepted and cfg_ok and not codes and all(x["ok"] for x in per) and this_surface
        valid_ok &= ok
        rows.append({"id":fx["id"],"accepted":r.accepted,"cfg_accepted":cfg_ok,"ok":ok,"diagnostic_codes":codes,"execution":per,"surface_ok":this_surface,"surface_actual":actual})

    negative=[]; negative_ok=True
    for fx in INVALID_FIXTURES:
        r=parse_own_source(fx["source"],fx["id"]); codes=[d.code for d in r.diagnostics]
        ok=(not r.accepted) and fx["code"] in codes
        negative_ok &= ok; negative.append({"id":fx["id"],"expected_code":fx["code"],"codes":codes,"rejected":not r.accepted,"ok":ok})

    outside=[]; outside_ok=True
    for fx in OUTSIDE_LOWERING:
        r=parse_own_source(fx["source"],fx["id"]); kinds=[x.get("kind") for x in r.unsupported]
        # The important property is parse succeeds but proof-domain acceptance is denied.
        parsed=r.module is not None and not any(d.severity=="error" for d in r.diagnostics)
        ok=parsed and not r.accepted and fx["unsupported"] in kinds
        outside_ok &= ok; outside.append({"id":fx["id"],"parsed":parsed,"accepted":r.accepted,"unsupported":kinds,"ok":ok})

    token_probe=lex_own("fn f(x: Int) -> Int {\n return x + 1\n}\n")
    token_ok=any(t.text=="->" for t in token_probe) and any(t.kind=="NEWLINE" for t in token_probe) and token_probe[-1].kind=="EOF"

    evidence={
        "e_frontend_design_selection": design["all_groups_uniquely_selected"] and design["c220_quality_ok"],
        "e_real_lexer_parser": token_ok and valid_ok and negative_ok,
        "e_semantic_lowering": valid_ok and not mismatches,
        "e_surface_contract_preservation": surface_ok,
        "e_proof_boundary_honesty": outside_ok,
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes.append({"id":"r_own_language_frontend_r1","kind":"claim","deps":list(evidence),"rule_valid":True})
    rr=Reasoner(nodes); status=rr.status("r_own_language_frontend_r1")
    return {
        "schema":"OWN_LANGUAGE_FRONTEND_VALIDATION_R1",
        "contract":"OWN_LANGUAGE_FRONTEND_R1",
        "authority_effect":"NONE",
        "claim_scope":"real lexer/parser plus deterministic lowering for the explicitly stated executable frontend subset; not standards-complete generics/modules implementation",
        "design_selection":design,
        "valid_fixture_count":len(VALID_FIXTURES),
        "invalid_fixture_count":len(INVALID_FIXTURES),
        "outside_lowering_fixture_count":len(OUTSIDE_LOWERING),
        "execution_equivalence":{"cases":cases,"mismatches":mismatches,"proved":not mismatches},
        "valid_rows":rows,"negative_rows":negative,"outside_rows":outside,
        "evidence":evidence,
        "status":status,"blockers":rr.leaf_blockers("r_own_language_frontend_r1"),"witness":rr.witness_path("r_own_language_frontend_r1"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
