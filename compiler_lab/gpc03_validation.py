from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_gpc03_data_design_selection, run_after_gpc03_selection
from .own_language_program import compile_own_program, run_program_case, available_program_compilers, eval_ast_program, eval_cfg_program
from .cfg_ssa import verify_cfg_ssa

CONTRACT = "GPC-03_ALGEBRAIC_DATA_OPTION_MATCH_R1"

FIXTURES = [
    {
        "id":"option_some_none",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn maybe(x:Int)->Option<Int> {
  if x > 0 { return Option.some(x) } else { return Option.none() }
}
export fn main(x:Int)->Int {
  v: Option<Int> = maybe(x)
  match v {
    some(n) => { return n + 1 }
    none => { return 0 }
  }
}
'''},
        "inputs":[{"x":x} for x in (-5,0,1,4,9)],
    },
    {
        "id":"custom_sum_payload",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
type Sign {
  negative(Int)
  zero
  positive(Int)
}
fn classify(x:Int)->Sign {
  if x < 0 { return Sign.negative(0 - x) } else {
    if x > 0 { return Sign.positive(x) } else { return Sign.zero() }
  }
}
export fn main(x:Int)->Int {
  s: Sign = classify(x)
  match s {
    negative(n) => { return 0 - n }
    zero => { return 0 }
    positive(n) => { return n }
  }
}
'''},
        "inputs":[{"x":x} for x in (-8,-1,0,2,11)],
    },
    {
        "id":"match_outer_phi",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
export fn main(x:Int, c:Bool)->Int {
  mut out:Int = 0
  v: Option<Int> = Option.some(x)
  match v {
    some(n) => { if c { out = n } else { out = n + 2 } }
    none => { out = 7 }
  }
  return out
}
'''},
        "inputs":[{"x":x,"c":c} for x,c in [(0,False),(0,True),(3,False),(3,True),(9,True)]],
    },
    {
        "id":"empty_variants_no_null",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
type Switch {
  off
  on
}
export fn main(c:Bool)->Int {
  s: Switch = Switch.off()
  if c { s2: Switch = Switch.on(); match s2 { off => { return 0 } on => { return 1 } } }
  match s { off => { return 0 } on => { return 1 } }
}
'''},
        "inputs":[{"c":c} for c in (False,True,False,True,False)],
    },
]

NEGATIVE = [
    ("non_exhaustive", {"app":"""module app
export fn main(x:Int)->Int { v:Option<Int> = Option.some(x); match v { some(n) => { return n } } }
"""}, "NON_EXHAUSTIVE_MATCH"),
    ("duplicate_arm", {"app":"""module app
export fn main(x:Int)->Int { v:Option<Int> = Option.some(x); match v { some(n) => { return n } some(m) => { return m } none => { return 0 } } }
"""}, "DUPLICATE_MATCH_ARM"),
    ("unknown_arm", {"app":"""module app
export fn main(x:Int)->Int { v:Option<Int> = Option.some(x); match v { some(n) => { return n } missing => { return 2 } none => { return 0 } } }
"""}, "UNKNOWN_MATCH_VARIANT"),
    ("payload_not_bound", {"app":"""module app
export fn main(x:Int)->Int { v:Option<Int> = Option.some(x); match v { some => { return 1 } none => { return 0 } } }
"""}, "MATCH_PAYLOAD_NOT_BOUND"),
    ("bind_empty_variant", {"app":"""module app
export fn main()->Int { v:Option<Int> = Option.none(); match v { some(n) => { return n } none(x) => { return 0 } } }
"""}, "MATCH_BIND_ON_EMPTY_VARIANT"),
    ("constructor_type_mismatch", {"app":"""module app
type Box { value(Int) }
export fn main()->Int { b:Box = Box.value(true); match b { value(x) => { return x } } }
"""}, "CONSTRUCTOR_TYPE_MISMATCH"),
    ("none_without_context", {"app":"""module app
export fn main()->Int { v := Option.none(); return 0 }
"""}, "OPTION_NONE_NEEDS_CONTEXT"),
    ("generic_user_data_deferred", {"app":"""module app
type Box<T> { value(T) }
export fn main(x:Int)->Int { return x }
"""}, "generic_data_type"),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_gpc03",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_variant_tag(report) -> dict[str,Any]:
    mutated=deepcopy(report)
    for fn in mutated.cfg_functions.values():
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op=="variant" and isinstance(ins.literal,dict):
                    before=int(ins.literal["tag"]); ins.literal["tag"]=99
                    return {"changed":True,"before":before,"after":99,"report":mutated,"function":fn.name}
    return {"changed":False,"report":mutated}


def run_gpc03_validation() -> dict[str,Any]:
    design=run_gpc03_data_design_selection(); next_selection=run_after_gpc03_selection()
    compilers=available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True; sum_manifest=True; match_phi_seen=False
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); all_accept &= r.accepted
        if r.accepted:
            sum_manifest &= all(row.get("kind")=="sum" for row in r.artifact.type_manifest.values())
            for fn in r.cfg_functions.values():
                ver=verify_cfg_ssa(fn); all_accept &= ver["accepted"]
                match_phi_seen |= any("match_merge" in b.id and any(i.op=="phi" for i in b.instructions) for b in fn.blocks)
            for args in fx["inputs"]:
                cases+=1
                for c in compilers:
                    compiled+=1; one=run_program_case(r,args,c)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        rows.append({"id":fx["id"],"accepted":r.accepted,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported],"types":sorted(r.type_defs)})

    negatives=[]; negative_ok=True
    for nid,sources,expected in NEGATIVE:
        r=compile_own_program(sources,"app.main")
        codes=[d.code for d in r.diagnostics]; unsupported=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted) and (expected in codes or expected in unsupported)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":expected,"codes":codes,"unsupported":unsupported})

    base=compile_own_program(FIXTURES[0]["sources"],FIXTURES[0]["entry"]); mutation={"ok":False}
    if base.accepted:
        args={"x":4}; source=eval_ast_program(base,args); m=_mutate_variant_tag(base)
        if m["changed"]:
            try:
                cfg=eval_cfg_program(m["report"],args)
                mutation={"ok":cfg!=source,"source":source,"mutated_cfg":cfg,"before":m["before"],"after":m["after"]}
            except Exception as exc:
                mutation={"ok":True,"source":source,"mutated_cfg_error":repr(exc),"before":m["before"],"after":m["after"]}

    evidence={
        "e_gpc03_c220_closed_sum_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_closed_sum_and_option_single_representation": all_accept and sum_manifest,
        "e_exhaustive_typed_match": all_accept and negative_ok,
        "e_match_ssa_join": match_phi_seen,
        "e_four_way_adt_equivalence": cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_adt_match_boundaries": negative_ok,
        "e_independent_variant_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc02_loops_block_lifetimes","kind":"evidence","state":"VALID"},
        {"id":"r_gpc03_algebraic_data_option_match","kind":"claim","deps":["r_gpc01_typed_calls_modules","r_gpc02_loops_block_lifetimes",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc03_algebraic_data_option_match")
    return {
        "schema":"GPC03_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "claim_scope":"closed tagged sums with zero/one Int|Bool payload, predeclared Option<Int|Bool>, explicit constructors, exhaustive match with one optional payload binding, pure host-CPU executable path; user generic data, recursive data, wildcard/or-patterns and cross-process ADT ABI deferred",
        "design_selection":design,"next_selection":next_selection,"available_compilers":compilers,
        "fixture_count":len(FIXTURES),"semantic_input_cases":cases,"compiled_executions":compiled,"mismatches":mismatches,
        "rows":rows,"negative_cases":negatives,"negative_cases_ok":negative_ok,"match_phi_seen":match_phi_seen,
        "mutation_test":mutation,"evidence":evidence,"status":status,
        "blockers":rr.leaf_blockers("r_gpc03_algebraic_data_option_match"),"witness":rr.witness_path("r_gpc03_algebraic_data_option_match"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
