from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_post_mvp_selection
from .own_language_program import (
    compile_own_program, run_program_case, available_program_compilers,
    eval_ast_program, eval_semantic_program,
)

FIXTURES = [
    {
        "id": "cross_module_compose",
        "entry": "app.main",
        "sources": {
            "math.lang": "module math\nexport fn inc(x: Int) -> Int { return x + 1 }\n",
            "app.lang": "module app\nimport math\nexport fn main(x: Int) -> Int { return math.inc(x) * 2 }\n",
        },
        "inputs": [{"x": x} for x in (-5, 0, 1, 7, 20)],
    },
    {
        "id": "same_module_chain",
        "entry": "calc.main",
        "sources": {
            "calc.lang": "module calc\nfn add2(x: Int) -> Int { return x + 2 }\nfn times3(x: Int) -> Int { return x * 3 }\nexport fn main(x: Int) -> Int { return times3(add2(x)) }\n",
        },
        "inputs": [{"x": x} for x in (-3, 0, 2, 5, 11)],
    },
    {
        "id": "three_module_chain",
        "entry": "app.main",
        "sources": {
            "base.lang": "module base\nexport fn double(x: Int) -> Int { return x * 2 }\n",
            "mid.lang": "module mid\nimport base\nexport fn plus_double(x: Int) -> Int { return base.double(x) + 1 }\n",
            "app.lang": "module app\nimport mid\nexport fn main(x: Int) -> Int { return mid.plus_double(x) * 3 }\n",
        },
        "inputs": [{"x": x} for x in (-2, 0, 1, 4, 9)],
    },
    {
        "id": "branch_and_bool_call",
        "entry": "app.main",
        "sources": {
            "logic.lang": "module logic\nexport fn same(a: Int, b: Int) -> Bool { return a == b }\n",
            "app.lang": "module app\nimport logic\nexport fn main(a: Int, b: Int) -> Int {\n  mut out: Int = 0\n  if logic.same(a, b) { out = a + 10 } else { out = b - 10 }\n  return out\n}\n",
        },
        "inputs": [{"a":0,"b":0},{"a":1,"b":2},{"a":-3,"b":-3},{"a":9,"b":-9},{"a":4,"b":4}],
    },
]

NEGATIVE = [
    ("missing_import_module", {"app":"module app\nimport missing\nexport fn main(x:Int)->Int{return x}\n"}, "app.main", "UNRESOLVED_IMPORT", None),
    ("private_cross_module", {"lib":"module lib\nfn hidden(x:Int)->Int{return x+1}\n", "app":"module app\nimport lib\nexport fn main(x:Int)->Int{return lib.hidden(x)}\n"}, "app.main", "FUNCTION_NOT_EXPORTED", None),
    ("not_imported", {"lib":"module lib\nexport fn f(x:Int)->Int{return x}\n", "app":"module app\nexport fn main(x:Int)->Int{return lib.f(x)}\n"}, "app.main", "MODULE_NOT_IMPORTED", None),
    ("wrong_arity", {"app":"module app\nfn f(x:Int)->Int{return x}\nexport fn main(x:Int)->Int{return f(x, x)}\n"}, "app.main", "CALL_ARITY_MISMATCH", None),
    ("wrong_type", {"app":"module app\nfn f(x:Int)->Int{return x}\nexport fn main(x:Bool)->Int{return f(x)}\n"}, "app.main", "CALL_TYPE_MISMATCH", None),
    ("cycle", {"app":"module app\nfn a(x:Int)->Int{return b(x)}\nfn b(x:Int)->Int{return a(x)}\nexport fn main(x:Int)->Int{return a(x)}\n"}, "app.main", None, "recursive_call_cycle"),
    ("take_call_deferred", {"app":"module app\nfn sink(take x:Int)->Int{return x}\nexport fn main(x:Int)->Int{return sink(x)}\n"}, "app.main", None, "call_ownership_mode"),
    ("effect_call_deferred", {"app":"module app\nfn f(x:Int)->Int with async {return x}\nexport fn main(x:Int)->Int{return f(x)}\n"}, "app.main", "ASYNC_CALL_REQUIRES_SPAWN", None),
]


def _load_reasoner():
    p=Path(__file__).resolve().parent/"vendor"/"c217_dependency_reasoner.py"
    spec=importlib.util.spec_from_file_location("prime_c217_post_mvp",p); mod=importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_first_call_target(node: Any) -> bool:
    if isinstance(node, dict):
        if node.get("op") == "call" and isinstance(node.get("callee"), str):
            node["callee"] = "__corrupt__.missing"
            return True
        for v in node.values():
            if _mutate_first_call_target(v): return True
    elif isinstance(node, list):
        for v in node:
            if _mutate_first_call_target(v): return True
    return False


def run_post_mvp_validation() -> dict[str, Any]:
    selection=run_post_mvp_selection(); compilers=available_program_compilers(2)
    rows=[]; semantic_cases=0; compiled_runs=0; mismatches=[]; all_accept=True
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); all_accept &= r.accepted; runs=[]
        if r.accepted:
            for args in fx["inputs"]:
                semantic_cases += 1
                for c in compilers:
                    compiled_runs += 1; one=run_program_case(r,args,c); runs.append(one)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        rows.append({"id":fx["id"],"accepted":r.accepted,"call_graph":r.call_graph,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported],"runs":runs})

    negatives=[]; negative_ok=True
    for nid,sources,entry,diag_code,unsupported_kind in NEGATIVE:
        r=compile_own_program(sources,entry); d=[x.code for x in r.diagnostics]; u=[x.get("kind") for x in r.unsupported]
        ok=(not r.accepted and (diag_code is None or diag_code in d) and (unsupported_kind is None or unsupported_kind in u))
        negative_ok &= ok; negatives.append({"id":nid,"ok":ok,"diagnostics":d,"unsupported":u})

    # Independent source-vs-semantic mutation test: source AST stays unchanged while the linked semantic call target is corrupted.
    base=compile_own_program(FIXTURES[0]["sources"],FIXTURES[0]["entry"]); mutation_ok=False; mutation_detail={}
    if base.accepted:
        args={"x":4}; source_value=eval_ast_program(base,args); mutated=deepcopy(base); changed=_mutate_first_call_target(mutated.semantic_functions["app.main"])
        try:
            sem_value=eval_semantic_program(mutated,args) if changed else source_value
            mutation_ok=changed and sem_value!=source_value
        except Exception as exc:
            sem_value=repr(exc); mutation_ok=changed
        mutation_detail={"changed":changed,"source":source_value,"mutated_semantic":sem_value}

    evidence={
        "e_c220_goal_selection": selection["selection_unique"] and selection["c220_quality_ok"],
        "e_module_resolution_visibility": all_accept and negative_ok,
        "e_typed_calls_lower_to_cfg": all_accept and all(bool(x["call_graph"]) for x in rows),
        "e_real_multi_function_executables": len(compilers)>=2 and compiled_runs==semantic_cases*len(compilers),
        "e_four_way_program_equivalence": semantic_cases==20 and not mismatches,
        "e_negative_boundaries": negative_ok,
        "e_independent_link_corruption_detected": mutation_ok,
    }
    Reasoner=_load_reasoner(); nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_own_language_end_to_end_r1","kind":"evidence","state":"VALID"},
        {"id":"r_gpc01_typed_calls_modules","kind":"claim","deps":["r_own_language_end_to_end_r1",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc01_typed_calls_modules")
    return {
        "schema":"POST_MVP_GENERAL_PURPOSE_CORE_VALIDATION_R1", "contract":"GPC-01_TYPED_CALLS_MODULES_R1", "authority_effect":"NONE",
        "claim_scope":"acyclic pure synchronous host-CPU multi-function programs over Int/Bool/Void with exact typed read-only calls and explicit module-qualified cross-module export resolution",
        "selection":selection,"available_compilers":compilers,"fixture_count":len(FIXTURES),"semantic_input_cases":semantic_cases,"compiled_executions":compiled_runs,
        "mismatches":mismatches,"negative_cases":negatives,"negative_cases_ok":negative_ok,"mutation_test":{"ok":mutation_ok,"detail":mutation_detail},
        "rows":rows,"evidence":evidence,"status":status,"blockers":rr.leaf_blockers("r_gpc01_typed_calls_modules"),"witness":rr.witness_path("r_gpc01_typed_calls_modules"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
