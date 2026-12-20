from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_gpc04_generic_design_selection, run_after_gpc04_selection
from .own_language_program import compile_own_program, run_program_case, available_program_compilers, eval_ast_program, eval_cfg_program
from .cfg_ssa import verify_cfg_ssa

CONTRACT = "GPC-04_CONSTRAINED_GENERICS_R1"

FIXTURES = [
    {
        "id":"identity_int_bool",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn id<T: Value>(x:T)->T { return x }
export fn main(x:Int, c:Bool)->Int {
  a:Int = id(x)
  b:Bool = id(c)
  if b { return a } else { return 0 }
}
'''},
        "inputs":[{"x":x,"c":c} for x,c in [(0,False),(1,True),(7,False),(9,True),(-3,True)]],
    },
    {
        "id":"eq_constraint",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn same<T: Eq>(a:T, b:T)->Bool { return a == b }
export fn main(x:Int, y:Int, c:Bool)->Int {
  if same(x,y) { return 1 } else { if same(c,true) { return 2 } else { return 3 } }
}
'''},
        "inputs":[{"x":x,"y":y,"c":c} for x,y,c in [(1,1,False),(1,2,True),(0,0,True),(5,4,False),(-2,-2,True)]],
    },
    {
        "id":"generic_option_algorithm",
        "entry":"app.main",
        "sources":{"app.lang":'''module app
fn orElse<T: Value>(v:Option<T>, fallback:T)->T {
  match v { some(x) => { return x } none => { return fallback } }
}
export fn main(x:Int, c:Bool)->Int {
  vi:Int = orElse(Option.some(x), 9)
  vb:Bool = orElse(Option.some(c), false)
  if vb { return vi } else { return orElse(Option.none(), 4) }
}
'''},
        "inputs":[{"x":x,"c":c} for x,c in [(0,False),(1,True),(8,False),(11,True),(-2,True)]],
    },
    {
        "id":"cross_module_number",
        "entry":"app.main",
        "sources":{
            "math.lang":'''module math
export fn twice<T: Number>(x:T)->T { return x + x }
export fn inc(x:Int)->Int { return x + 1 }
''',
            "app.lang":'''module app
import math
export fn main(x:Int)->Int { return math.twice(x) + 1 }
''',
        },
        "inputs":[{"x":x} for x in (-5,0,1,4,12)],
    },
]

NEGATIVE = [
    ("constraint_required", {"app.lang":'''module app
fn id<T>(x:T)->T { return x }
export fn main(x:Int)->Int { return id(x) }
'''}, "GENERIC_CONSTRAINT_REQUIRED"),
    ("unknown_constraint", {"app.lang":'''module app
fn id<T: Magic>(x:T)->T { return x }
export fn main(x:Int)->Int { return id(x) }
'''}, "UNKNOWN_GENERIC_CONSTRAINT"),
    ("constraint_violation", {"app.lang":'''module app
fn twice<T: Number>(x:T)->T { return x + x }
export fn main(c:Bool)->Int { b:Bool = twice(c); if b { return 1 } else { return 0 } }
'''}, "GENERIC_CONSTRAINT_VIOLATION"),
    ("inference_conflict", {"app.lang":'''module app
fn first<T: Value>(a:T,b:T)->T { return a }
export fn main(x:Int,c:Bool)->Int { return first(x,c) }
'''}, "GENERIC_INFERENCE_CONFLICT"),
    ("not_inferable", {"app.lang":'''module app
fn make<T: Value>()->T { return 1 }
export fn main()->Int { return make() }
'''}, "GENERIC_TYPE_NOT_INFERABLE"),
    ("operation_exceeds_constraint", {"app.lang":'''module app
fn twice<T: Value>(x:T)->T { return x + x }
export fn main(x:Int)->Int { return twice(x) }
'''}, "GENERIC_OPERATION_NOT_ALLOWED"),
    ("generic_entry", {"app.lang":'''module app
export fn main<T: Value>(x:T)->T { return x }
'''}, "generic_entry"),
    ("generic_data_deferred", {"app.lang":'''module app
type Box<T> { value(T) }
export fn main(x:Int)->Int { return x }
'''}, "generic_data_type"),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_gpc04",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_specialized_call(report) -> dict[str,Any]:
    mutated=deepcopy(report)
    # cross_module_number contains a concrete math.inc with the same Int -> Int ABI.
    for fn in mutated.cfg_functions.values():
        if fn.name != "app.main":
            continue
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op=="call" and str(ins.literal).startswith("math.twice$g$"):
                    before=str(ins.literal); ins.literal="math.inc"
                    return {"changed":True,"before":before,"after":"math.inc","report":mutated}
    return {"changed":False,"report":mutated}


def run_gpc04_validation() -> dict[str,Any]:
    design=run_gpc04_generic_design_selection(); next_selection=run_after_gpc04_selection()
    compilers=available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True
    specialization_count=0; all_mono=True; no_runtime_dispatch=True; cfg_ok=True
    saw_int=False; saw_bool=False; saw_option_algo=False; saw_cross_module=False

    reports={}
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); reports[fx["id"]]=r; all_accept &= r.accepted
        specs=r.generic_specializations
        specialization_count += len(specs)
        all_mono &= bool(specs) and all(x.get("strategy")=="monomorphized" for x in specs.values())
        no_runtime_dispatch &= all(x.get("runtime_dispatch") is False for x in specs.values())
        saw_int |= any(x.get("type_args",{}).get("T")=="Int" for x in specs.values())
        saw_bool |= any(x.get("type_args",{}).get("T")=="Bool" for x in specs.values())
        saw_option_algo |= fx["id"]=="generic_option_algorithm" and any(x.get("origin")=="app.orElse" for x in specs.values())
        saw_cross_module |= fx["id"]=="cross_module_number" and any(x.get("origin")=="math.twice" for x in specs.values())
        if r.artifact:
            no_runtime_dispatch &= "void *" not in r.artifact.source and "(*" not in r.artifact.source
        for fn in r.cfg_functions.values(): cfg_ok &= verify_cfg_ssa(fn)["accepted"]
        if r.accepted:
            for args in fx["inputs"]:
                cases += 1
                for c in compilers:
                    compiled += 1; one=run_program_case(r,args,c)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        rows.append({"id":fx["id"],"accepted":r.accepted,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported],"specializations":specs})

    negatives=[]; negative_ok=True
    for nid,sources,expected in NEGATIVE:
        r=compile_own_program(sources,"app.main")
        codes=[d.code for d in r.diagnostics]; unsupported=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted) and (expected in codes or expected in unsupported)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":expected,"codes":codes,"unsupported":unsupported})

    mutation={"ok":False}
    base=reports.get("cross_module_number")
    if base and base.accepted:
        args={"x":4}; source=eval_ast_program(base,args); m=_mutate_specialized_call(base)
        if m["changed"]:
            try:
                cfg=eval_cfg_program(m["report"],args)
                mutation={"ok":cfg!=source,"source":source,"mutated_cfg":cfg,"before":m["before"],"after":m["after"]}
            except Exception as exc:
                mutation={"ok":True,"source":source,"mutated_cfg_error":repr(exc),"before":m["before"],"after":m["after"]}

    evidence={
        "e_gpc04_c220_inline_constraints_mono_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_explicit_constraint_validation": negative_ok,
        "e_deterministic_argument_inference": all_accept and saw_int and saw_bool,
        "e_option_generic_algorithm": all_accept and saw_option_algo,
        "e_cross_module_generic_specialization": all_accept and saw_cross_module,
        "e_monomorphized_no_runtime_dispatch": all_mono and no_runtime_dispatch and specialization_count >= 7,
        "e_generic_cfg_verification": cfg_ok,
        "e_four_way_generic_equivalence": cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_generic_boundaries": negative_ok,
        "e_independent_specialization_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc03_algebraic_data_option_match","kind":"evidence","state":"VALID"},
        {"id":"r_gpc04_constrained_generics","kind":"claim","deps":["r_gpc01_typed_calls_modules","r_gpc03_algebraic_data_option_match",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc04_constrained_generics")
    return {
        "schema":"GPC04_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "claim_scope":"one explicit type parameter per generic function; inline Value/Eq/Order/Number capability constraint; type inference from call arguments; Option<T> patterns over T=Int|Bool; pure read-only CPU templates; on-demand monomorphization; no runtime generic dispatch. Generic data families, generic entry ABI, multiple type params, nested generic-template calls, associated types and user-defined constraints remain deferred.",
        "design_selection":design,"next_selection":next_selection,"available_compilers":compilers,
        "fixture_count":len(FIXTURES),"semantic_input_cases":cases,"compiled_executions":compiled,"mismatches":mismatches,
        "specialization_count":specialization_count,"rows":rows,"negative_cases":negatives,"negative_cases_ok":negative_ok,
        "mutation_test":mutation,"evidence":evidence,"status":status,
        "blockers":rr.leaf_blockers("r_gpc04_constrained_generics"),"witness":rr.witness_path("r_gpc04_constrained_generics"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
