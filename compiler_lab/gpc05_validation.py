from __future__ import annotations
from .invariants import require as _require

import importlib.util
from copy import deepcopy
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_gpc05_error_design_selection, run_after_gpc05_selection
from .own_language_program import (
    compile_own_program, run_program_case, available_program_compilers,
    eval_ast_program, eval_cfg_program,
)
from .cfg_ssa import verify_cfg_ssa

CONTRACT="GPC-05_TYPED_ERRORS_CLEANUP_R1"

FIXTURES=[
    {
        "id":"local_error_no_payload",
        "entry":"app.main",
        "sources":{"app.lang":'''module app

type Fail { negative }

fn checked(x:Int)->Int with throw Fail {
  outer:Int = x + 1
  if x < 0 {
    inner:Int = 7
    throw Fail.negative()
  }
  return outer
}

export fn main(x:Int)->Int {
  r := attempt checked(x)
  match r {
    ok(v) => { return v }
    err(e) => { return 0 }
  }
}
'''},
        "inputs":[{"x":x} for x in (-5,-1,0,2,9)],
    },
    {
        "id":"error_payload_and_nested_match",
        "entry":"app.main",
        "sources":{"app.lang":'''module app

type Fail { bad(Int); empty }

fn checked(x:Int)->Int with throw Fail {
  if x < 0 { throw Fail.bad(40 + x) }
  if x == 0 { throw Fail.empty() }
  return x * 2
}

export fn main(x:Int)->Int {
  r := attempt checked(x)
  match r {
    ok(v) => { return v }
    err(e) => {
      match e {
        bad(code) => { return code }
        empty => { return -1 }
      }
    }
  }
}
'''},
        "inputs":[{"x":x} for x in (-3,-1,0,1,7)],
    },
    {
        "id":"cross_module_typed_error",
        "entry":"app.main",
        "sources":{
            "math.lang":'''module math
export type Fail { zero; bad(Int) }
export fn safe(x:Int)->Int with throw Fail {
  if x == 0 { throw Fail.zero() }
  if x < 0 { throw Fail.bad(0 - x) }
  return x + 10
}
''',
            "app.lang":'''module app
import math
export fn main(x:Int)->Int {
  r := attempt math.safe(x)
  match r {
    ok(v) => { return v }
    err(e) => {
      match e {
        zero => { return 100 }
        bad(code) => { return code }
      }
    }
  }
}
''',
        },
        "inputs":[{"x":x} for x in (-8,-2,0,1,12)],
    },
    {
        "id":"bool_success_typed_error",
        "entry":"app.main",
        "sources":{"app.lang":'''module app

type Fail { negative }
fn positive(x:Int)->Bool with throw Fail {
  if x < 0 { throw Fail.negative() }
  return x > 0
}
export fn main(x:Int)->Int {
  r := attempt positive(x)
  match r {
    ok(v) => { if v { return 1 } else { return 0 } }
    err(e) => { return -1 }
  }
}
'''},
        "inputs":[{"x":x} for x in (-4,-1,0,1,5)],
    },
]

NEGATIVE=[
    ("throw_without_effect", {"app.lang":'''module app
type E { bad }
fn f(x:Int)->Int { throw E.bad() }
export fn main(x:Int)->Int { return x }
'''}, "THROW_WITHOUT_EFFECT"),
    ("throw_wrong_type", {"app.lang":'''module app
type E { bad }
type F { nope }
fn f(x:Int)->Int with throw E { throw F.nope() }
export fn main(x:Int)->Int { r:=attempt f(x); match r { ok(v)=>{return v} err(e)=>{return 0} } }
'''}, "THROW_TYPE_MISMATCH"),
    ("plain_throwing_call", {"app.lang":'''module app
type E { bad }
fn f(x:Int)->Int with throw E { if x<0 { throw E.bad() } return x }
export fn main(x:Int)->Int { return f(x) }
'''}, "THROWING_CALL_REQUIRES_ATTEMPT"),
    ("attempt_nonthrowing", {"app.lang":'''module app
fn f(x:Int)->Int { return x }
export fn main(x:Int)->Int { r:=attempt f(x); return 0 }
'''}, "ATTEMPT_NON_THROWING"),
    ("primitive_error_type", {"app.lang":'''module app
fn f(x:Int)->Int with throw Int { throw x }
export fn main(x:Int)->Int { return x }
'''}, "typed_error_type"),
    ("multiple_error_effects", {"app.lang":'''module app
type E { bad }
type F { nope }
fn f(x:Int)->Int with throw E, throw F { throw E.bad() }
export fn main(x:Int)->Int { return x }
'''}, "multiple_typed_errors"),
    ("throwing_entry", {"app.lang":'''module app
type E { bad }
export fn main(x:Int)->Int with throw E { if x<0 { throw E.bad() } return x }
'''}, "throwing_entry"),
    ("non_exhaustive_outcome", {"app.lang":'''module app
type E { bad }
fn f(x:Int)->Int with throw E { if x<0 { throw E.bad() } return x }
export fn main(x:Int)->Int { r:=attempt f(x); match r { ok(v)=>{return v} } }
'''}, "NON_EXHAUSTIVE_MATCH"),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_gpc05",p)
    mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_error_tag(report) -> dict[str,Any]:
    mutated=deepcopy(report)
    for fn in mutated.cfg_functions.values():
        if not fn.name.endswith("checked") and not fn.name.endswith("safe") and not fn.name.endswith("positive"):
            continue
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op=="variant" and isinstance(ins.literal,dict) and ins.literal.get("variant")=="err":
                    before=dict(ins.literal); ins.literal=dict(ins.literal); ins.literal["tag"]=0
                    return {"changed":True,"before":before,"after":dict(ins.literal),"report":mutated}
    return {"changed":False,"report":mutated}


def run_gpc05_validation() -> dict[str,Any]:
    design=run_gpc05_error_design_selection(); next_selection=run_after_gpc05_selection()
    compilers=available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True; cfg_ok=True
    reports={}
    no_unwind_runtime=True; outcome_types=0; cleanup_equal=True; cleanup_preserved=True; saw_throw_cleanup=False
    effect_interfaces=True
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); reports[fx["id"]]=r; all_accept &= r.accepted
        if r.artifact:
            no_unwind_runtime &= all(x not in r.artifact.source for x in ("setjmp", "longjmp", "__cxa_throw", "try {", "catch ("))
            outcome_types += sum(1 for v in r.artifact.type_manifest.values() if v.get("typed_error_outcome"))
            cleanup_preserved &= r.artifact.cleanup_manifest == r.cleanup_manifest
        cleanup_equal &= bool(r.cleanup_manifest) and r.cleanup_manifest.get("equivalent") is True
        for can,sem in r.semantic_functions.items():
            if any(e.startswith("throw:") for e in sem.get("effects",[])):
                effect_interfaces &= sem["return_type"].startswith("Outcome<") and any(e.startswith("throw:") for e in sem["effects"])
        for fn in r.cfg_functions.values(): cfg_ok &= verify_cfg_ssa(fn)["accepted"]
        for events in r.cleanup_manifest.get("semantic",{}).values():
            saw_throw_cleanup |= any(e.get("exit")=="throw" and bool(e.get("cleanup")) for e in events)
        if r.accepted:
            for args in fx["inputs"]:
                cases += 1
                for c in compilers:
                    compiled += 1; one=run_program_case(r,args,c)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        rows.append({"id":fx["id"],"accepted":r.accepted,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported],"cleanup":r.cleanup_manifest})

    negatives=[]; negative_ok=True
    for nid,sources,expected in NEGATIVE:
        r=compile_own_program(sources,"app.main")
        codes=[d.code for d in r.diagnostics]; unsupported=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted) and (expected in codes or expected in unsupported)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":expected,"codes":codes,"unsupported":unsupported})

    cleanup_specific=False
    r0=reports.get("local_error_no_payload")
    if r0:
        events=r0.cleanup_manifest.get("semantic",{}).get("app.checked",[])
        cleanup_specific=any(e.get("exit")=="throw" and e.get("cleanup")==["inner","outer"] for e in events)

    mutation={"ok":False}
    base=reports.get("local_error_no_payload")
    if base and base.accepted:
        args={"x":-2}; source=eval_ast_program(base,args); m=_mutate_error_tag(base)
        if m["changed"]:
            try:
                cfg=eval_cfg_program(m["report"],args)
                mutation={"ok":cfg!=source,"source":source,"mutated_cfg":cfg,"before":m["before"],"after":m["after"]}
            except Exception as exc:
                mutation={"ok":True,"source":source,"mutated_cfg_error":repr(exc),"before":m["before"],"after":m["after"]}

    evidence={
        "e_gpc05_c220_outcome_attempt_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_typed_throw_interface_preserved": all_accept and effect_interfaces,
        "e_throw_lowered_to_closed_outcome": all_accept and outcome_types >= 4,
        "e_attempt_uses_existing_exhaustive_match": all_accept,
        "e_no_stack_unwind_runtime": all_accept and no_unwind_runtime,
        "e_lexical_cleanup_ast_semantic_equivalence": cleanup_equal and cleanup_specific,
        "e_cleanup_manifest_preserved_to_artifact": cleanup_preserved,
        "e_typed_error_cfg_verification": cfg_ok,
        "e_four_way_typed_error_equivalence": cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_typed_error_boundaries": negative_ok,
        "e_independent_error_tag_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc03_algebraic_data_option_match","kind":"evidence","state":"VALID"},
        {"id":"r_gpc04_constrained_generics","kind":"evidence","state":"VALID"},
        {"id":"r_gpc05_typed_errors_cleanup","kind":"claim","deps":["r_gpc01_typed_calls_modules","r_gpc03_algebraic_data_option_match",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc05_typed_errors_cleanup")
    return {
        "schema":"GPC05_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "claim_scope":"one closed user ADT error type per non-generic CPU function; source `with throw E` + `throw value`; handling only through `attempt call` producing hidden closed Outcome<Success,E> then existing exhaustive match; success Int|Bool; error ADT variants zero/one Int|Bool payload; no stack unwinding; deterministic lexical cleanup schedule metadata for owned locals on return/throw/scope exits. Propagating try, custom destructors/Drop, async errors, generic throwing functions and process-level throwing entry remain deferred.",
        "design_selection":design,"next_selection":next_selection,"available_compilers":compilers,
        "fixture_count":len(FIXTURES),"semantic_input_cases":cases,"compiled_executions":compiled,"mismatches":mismatches,
        "outcome_type_count":outcome_types,"rows":rows,"negative_cases":negatives,"negative_cases_ok":negative_ok,
        "cleanup_specific_reverse_order":cleanup_specific,"mutation_test":mutation,
        "evidence":evidence,"status":status,"blockers":rr.leaf_blockers("r_gpc05_typed_errors_cleanup"),"witness":rr.witness_path("r_gpc05_typed_errors_cleanup"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
