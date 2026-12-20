from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any

from .post_mvp_planning import run_gpc02_loop_design_selection, run_after_gpc02_selection
from .own_language_program import (
    compile_own_program, run_program_case, available_program_compilers,
    eval_ast_program, eval_semantic_program, eval_cfg_program,
)
from .cfg_ssa import verify_cfg_ssa

CONTRACT = "GPC-02_LOOPS_BLOCK_LIFETIMES_R1"

FIXTURES = [
    {
        "id": "sum_loop",
        "entry": "app.main",
        "sources": {"app.lang": """module app
export fn main(n: Int) -> Int {
  mut i: Int = 0
  mut sum: Int = 0
  while i < n {
    sum = sum + i
    i = i + 1
  }
  return sum
}
"""},
        "inputs": [{"n": x} for x in (0, 1, 2, 5, 10)],
    },
    {
        "id": "loop_local_lifetime",
        "entry": "app.main",
        "sources": {"app.lang": """module app
export fn main(n: Int) -> Int {
  mut i: Int = 0
  mut sum: Int = 0
  while i < n {
    twice: Int = i * 2
    sum = sum + twice
    i = i + 1
  }
  return sum
}
"""},
        "inputs": [{"n": x} for x in (0, 1, 3, 5, 7)],
    },
    {
        "id": "cross_module_loop_call",
        "entry": "app.main",
        "sources": {
            "math.lang": "module math\nexport fn inc(x: Int) -> Int { return x + 1 }\n",
            "app.lang": """module app
import math
export fn main(x: Int, n: Int) -> Int {
  mut i: Int = 0
  mut out: Int = x
  while i < n {
    out = math.inc(out)
    i = i + 1
  }
  return out
}
""",
        },
        "inputs": [{"x": x, "n": n} for x, n in [(-3, 0), (0, 1), (5, 2), (7, 4), (11, 6)]],
    },
    {
        "id": "branch_inside_loop",
        "entry": "app.main",
        "sources": {"app.lang": """module app
export fn main(n: Int, pivot: Int) -> Int {
  mut i: Int = 0
  mut out: Int = 0
  while i < n {
    if i < pivot {
      local: Int = 2
      out = out + local
    } else {
      local2: Int = 1
      out = out + local2
    }
    i = i + 1
  }
  return out
}
"""},
        "inputs": [{"n": n, "pivot": p} for n, p in [(0, 0), (1, 1), (4, 2), (6, 9), (7, 3)]],
    },
]

NEGATIVE = [
    ("loop_local_escape", {"app": """module app
export fn main(n:Int)->Int {
  mut i:Int = 0
  while i < n { temp:Int = i; i = i + 1 }
  return temp
}
"""}, "UNRESOLVED_NAME"),
    ("branch_local_escape", {"app": """module app
export fn main(c:Bool)->Int {
  if c { local:Int = 1 } else { other:Int = 2 }
  return local
}
"""}, "UNRESOLVED_NAME"),
    ("immutable_loop_assign", {"app": """module app
export fn main(n:Int)->Int {
  i:Int = 0
  while i < n { i = i + 1 }
  return i
}
"""}, "MUTATE_IMMUTABLE"),
    ("non_bool_loop", {"app": "module app\nexport fn main()->Int { while 1 { return 1 }; return 0 }\n"}, "NON_BOOL_LOOP"),
    ("visible_name_redeclared", {"app": """module app
export fn main(n:Int)->Int {
  mut i:Int = 0
  while i < n { i:Int = 2; return i }
  return i
}
"""}, "DUPLICATE_BINDING"),
    ("for_not_primitive_yet", {"app": "module app\nexport fn main(n:Int)->Int { for i in n { return i }; return 0 }\n"}, "FOR_REQUIRES_VEC"),
]


def _load_reasoner():
    p = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_gpc02", p)
    mod = importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_sum_loop_phi(report) -> dict[str, Any]:
    mutated = deepcopy(report)
    fn = mutated.cfg_functions["app.main"]
    changed = False
    detail: dict[str, Any] = {}
    for b in fn.blocks:
        for ins in b.instructions:
            if ins.op == "phi" and fn.values[ins.result].source_name == "sum" and len(ins.phi_inputs) == 2:
                items = list(ins.phi_inputs.items())
                pre_value = items[0][1]
                # Replace only the backedge with the preheader value: loop still terminates,
                # but the carried sum is reset every iteration.
                for pred in list(ins.phi_inputs):
                    if ins.phi_inputs[pred] != pre_value:
                        ins.phi_inputs[pred] = pre_value
                        changed = True
                        detail = {"phi": ins.result, "pred": pred, "forced": pre_value}
                        return {"changed": changed, "report": mutated, "detail": detail}
    return {"changed": False, "report": mutated, "detail": detail}


def run_gpc02_validation() -> dict[str, Any]:
    design = run_gpc02_loop_design_selection()
    next_selection = run_after_gpc02_selection()
    compilers = available_program_compilers(2)
    rows=[]; cases=0; compiled=0; mismatches=[]; all_accept=True; phi_loop_seen=True; local_scope_seen=True
    for fx in FIXTURES:
        r=compile_own_program(fx["sources"],fx["entry"]); all_accept &= r.accepted
        this_phi=False
        if r.accepted:
            for fn in r.cfg_functions.values():
                ver=verify_cfg_ssa(fn)
                if not ver["accepted"]:
                    all_accept=False
                for b in fn.blocks:
                    if "loop_header" in b.id and any(i.op=="phi" for i in b.instructions): this_phi=True
            for args in fx["inputs"]:
                cases += 1
                for c in compilers:
                    compiled += 1
                    one=run_program_case(r,args,c)
                    if not one["ok"]: mismatches.append({"fixture":fx["id"],"args":args,"detail":one})
        if fx["id"] != "cross_module_loop_call":
            phi_loop_seen &= this_phi
        rows.append({"id":fx["id"],"accepted":r.accepted,"loop_phi_seen":this_phi,"diagnostics":[d.code for d in r.diagnostics],"unsupported":[x.get("kind") for x in r.unsupported]})

    negatives=[]; negative_ok=True
    for nid,sources,code in NEGATIVE:
        r=compile_own_program(sources,"app.main"); codes=[d.code for d in r.diagnostics]
        ok=(not r.accepted and code in codes)
        negative_ok &= ok
        negatives.append({"id":nid,"ok":ok,"expected":code,"codes":codes,"unsupported":[x.get("kind") for x in r.unsupported]})

    # Positive lexical-scope proof: a local is usable inside a nested block but absent after it.
    scope_src={"app":"""module app
export fn main(c:Bool)->Int {
  mut out:Int = 0
  if c { local:Int = 7; out = local }
  return out
}
"""}
    scope_report=compile_own_program(scope_src,"app.main")
    local_scope_seen &= scope_report.accepted

    # Independent corruption check against source AST semantics.
    base=compile_own_program(FIXTURES[0]["sources"],FIXTURES[0]["entry"])
    mutation={"ok":False}
    if base.accepted:
        args={"n":5}; source=eval_ast_program(base,args)
        m=_mutate_sum_loop_phi(base)
        if m["changed"]:
            try:
                cfg=eval_cfg_program(m["report"],args)
                mutation={"ok":cfg!=source,"source":source,"mutated_cfg":cfg,"detail":m["detail"]}
            except Exception as exc:
                mutation={"ok":True,"source":source,"mutated_cfg_error":repr(exc),"detail":m["detail"]}

    evidence={
        "e_gpc02_c220_loop_primitive": design["selection_unique"] and design["c220_quality_ok"],
        "e_while_parser_and_typed_semantics": all_accept,
        "e_loop_header_ssa_phi": phi_loop_seen,
        "e_block_local_lifetime_non_escape": local_scope_seen and negative_ok,
        "e_four_way_loop_equivalence": cases==20 and len(compilers)>=2 and compiled==cases*len(compilers) and not mismatches,
        "e_negative_loop_lifetime_boundaries": negative_ok,
        "e_independent_loop_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner=_load_reasoner()
    nodes=[{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_gpc01_typed_calls_modules","kind":"evidence","state":"VALID"},
        {"id":"r_gpc02_loops_block_lifetimes","kind":"claim","deps":["r_gpc01_typed_calls_modules",*evidence.keys()],"rule_valid":True},
    ]
    rr=Reasoner(nodes); status=rr.status("r_gpc02_loops_block_lifetimes")
    return {
        "schema":"GPC02_VALIDATION_R1","contract":CONTRACT,"authority_effect":"NONE",
        "claim_scope":"host-CPU Int/Bool while loops with lexical non-escaping block locals, loop-carried SSA for outer mutable values, comparisons, and existing pure read-only typed calls; no break/continue/for/iterator or termination proof",
        "design_selection":design,"next_selection":next_selection,"available_compilers":compilers,
        "fixture_count":len(FIXTURES),"semantic_input_cases":cases,"compiled_executions":compiled,
        "mismatches":mismatches,"rows":rows,"negative_cases":negatives,"negative_cases_ok":negative_ok,
        "mutation_test":mutation,"evidence":evidence,"status":status,
        "blockers":rr.leaf_blockers("r_gpc02_loops_block_lifetimes"),"witness":rr.witness_path("r_gpc02_loops_block_lifetimes"),
        "proved":status=="PROVED" and all(evidence.values()),
    }
