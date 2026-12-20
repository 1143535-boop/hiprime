from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
import tempfile
from typing import Any

from .post_mvp_planning import run_gpc09_optimizer_design_selection, run_after_gpc09_selection
from .own_language_program import (
    compile_own_program, eval_ast_program, eval_cfg_program, available_program_compilers,
    compile_program_artifact, run_program_binary, _build_artifact,
)
from .optimizer import optimize_cfg, dynamic_scalar_cost, SCALAR_OPS

CONTRACT = "GPC-09_OPTIMIZER_PERFORMANCE_PROOFS_R1"

FIXTURES = [
    {
        "id": "constant_and_identity",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
export fn main(x:Int)->Int {
  dead:Int = 100 * 20
  a:Int = 2 * 3
  b:Int = x + 0
  c:Int = b * 1
  return c + a
}
'''},
        "inputs": [{"x": x} for x in (-7, 0, 5, 19, 100)],
    },
    {
        "id": "loop_body_simplification",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
export fn main(x:Int)->Int {
  mut i:Int = 0
  mut sum:Int = 0
  while i < x {
    dead:Int = 9 * 9
    sum = sum + (i * 1)
    i = i + 1
  }
  return sum + 0
}
'''},
        "inputs": [{"x": x} for x in (0, 1, 2, 5, 9)],
    },
    {
        "id": "generic_callee",
        "entry": "app.main",
        "sources": {
            "math.lang": '''module math
export fn twice<T:Number>(x:T)->T {
  dead:Int = 4 * 5
  return (x + x) + 0
}
''',
            "app.lang": '''module app
import math
export fn main(x:Int)->Int { return math.twice(x) + 0 }
''',
        },
        "inputs": [{"x": x} for x in (-4, -1, 0, 3, 11)],
    },
    {
        "id": "branch_scalar",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
export fn main(x:Int)->Int {
  threshold:Int = 1 * 1
  if x > threshold {
    return (x * 1) + 0
  } else {
    return 0 + x
  }
}
'''},
        "inputs": [{"x": x} for x in (-5, 0, 1, 2, 8)],
    },
]

NEGATIVE = [
    ("ffi_barrier", {"app.lang": '''module app
extern c fn ext(x:Int)->Int = "ext_i64"
export fn main(x:Int)->Int requires unsafe { return ext(x) + 0 }
'''}, "opaque_call"),
    ("async_barrier", {"app.lang": '''module app
fn f(x:Int)->Int with async { return x+1 }
export fn main(x:Int)->Int { t:=spawn f(x); y:=await t; return y+0 }
'''}, "unsupported_runtime_op"),
    ("adt_barrier", {"app.lang": '''module app
type Maybe { none; some(Int) }
export fn main(x:Int)->Int { v:Maybe=Maybe.some(x); match v { none=>{return 0} some(n)=>{return n+0} } }
'''}, "unsupported_runtime_op"),
]


def _load_reasoner():
    p = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_gpc09", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _optimized_report(report):
    out = deepcopy(report)
    events = []
    static_before = 0
    static_after = 0
    cfgs = {}
    for can, fn in report.cfg_functions.items():
        r = optimize_cfg(fn)
        if not r.accepted:
            return None, {"function": can, "report": r.to_dict()}
        cfgs[can] = r.optimized
        events.extend(r.events)
        static_before += r.static_before
        static_after += r.static_after
    out.cfg_functions = cfgs
    signatures = report.artifact.signature_manifest if report.artifact is not None else {}
    out.artifact = _build_artifact(report.entry, signatures, cfgs, report.type_defs, report.generic_specializations, report.cleanup_manifest)
    return out, {"events": events, "static_before": static_before, "static_after": static_after}


def _contains_runtime_barrier(report) -> tuple[bool, str | None]:
    opaque = False
    for fn in report.cfg_functions.values():
        for b in fn.blocks:
            for ins in b.instructions:
                if ins.op in {"spawn", "await", "task_cancel", "variant", "variant_is", "variant_payload"}:
                    return True, "unsupported_runtime_op"
                if ins.op == "call" and str(ins.literal) not in report.cfg_functions:
                    opaque = True
    return (opaque, "opaque_call" if opaque else None)


def run_gpc09_validation() -> dict[str, Any]:
    design = run_gpc09_optimizer_design_selection()
    next_selection = run_after_gpc09_selection()
    compilers = available_program_compilers(2)
    rows = []
    mismatches = []
    semantic_cases = 0
    native_runs = 0
    dynamic_before = 0
    dynamic_after = 0
    static_before = 0
    static_after = 0
    transform_count = 0

    for fx in FIXTURES:
        report = compile_own_program(fx["sources"], fx["entry"])
        opt, meta = _optimized_report(report) if report.accepted else (None, {"error": "source_rejected"})
        row = {"id": fx["id"], "accepted": report.accepted and opt is not None}
        if opt is None:
            mismatches.append({"fixture": fx["id"], "optimizer": meta})
            rows.append(row); continue
        static_before += meta["static_before"]; static_after += meta["static_after"]
        transform_count += len(meta["events"])
        case_rows = []
        for args in fx["inputs"]:
            semantic_cases += 1
            ast = eval_ast_program(report, args)
            cfg_before = eval_cfg_program(report, args)
            cfg_after = eval_cfg_program(opt, args)
            cost_before_result, cb = dynamic_scalar_cost(report.cfg_functions, report.entry, args)
            cost_after_result, ca = dynamic_scalar_cost(opt.cfg_functions, opt.entry, args)
            dynamic_before += cb; dynamic_after += ca
            if not (ast == cfg_before == cfg_after == cost_before_result == cost_after_result):
                mismatches.append({"fixture": fx["id"], "args": args, "ast": ast, "cfg_before": cfg_before, "cfg_after": cfg_after, "cost_before_result": cost_before_result, "cost_after_result": cost_after_result})
            case_rows.append({"args": args, "result": ast, "cost_before": cb, "cost_after": ca})
        for compiler in compilers:
            with tempfile.TemporaryDirectory(prefix="gpc09_opt_") as td:
                built = compile_program_artifact(opt.artifact, compiler, Path(td))
                if not built.get("ok"):
                    mismatches.append({"fixture": fx["id"], "compiler": compiler, "compile": built})
                    continue
                for args in fx["inputs"]:
                    run = run_program_binary(built, opt, args)
                    native_runs += 1
                    expected = eval_ast_program(report, args)
                    if not run.get("ok") or run.get("result") != expected:
                        mismatches.append({"fixture": fx["id"], "compiler": compiler, "args": args, "expected": expected, "run": run})
        row.update({"static_before": meta["static_before"], "static_after": meta["static_after"], "transforms": len(meta["events"]), "cases": case_rows})
        rows.append(row)

    negative_rows = []
    negative_ok = True
    for nid, sources, expected in NEGATIVE:
        p = compile_own_program(sources, "app.main")
        barrier, kind = _contains_runtime_barrier(p) if p.accepted else (True, "source_rejected")
        ok = barrier and kind == expected
        negative_ok &= ok
        negative_rows.append({"id": nid, "ok": ok, "expected": expected, "observed": kind})

    mutation = {"ok": False}
    base = compile_own_program(FIXTURES[0]["sources"], FIXTURES[0]["entry"])
    opt, _ = _optimized_report(base)
    if opt is not None:
        broken = deepcopy(opt)
        changed = False
        for fn in broken.cfg_functions.values():
            for b in fn.blocks:
                for ins in b.instructions:
                    if ins.op == "add" and len(ins.args) == 2:
                        ins.op = "sub"; changed = True; break
                if changed: break
            if changed: break
        if changed:
            src = eval_ast_program(base, {"x": 5})
            observed = eval_cfg_program(broken, {"x": 5})
            mutation = {"ok": observed != src, "source": src, "mutated_cfg": observed}

    performance_gain = dynamic_before > 0 and dynamic_after < dynamic_before and static_after < static_before
    no_case_regression = all(c["cost_after"] <= c["cost_before"] for r in rows for c in r.get("cases", []))
    evidence = {
        "e_gpc09_c220_verified_local_optimizer_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_ssa_transforms_preserve_verified_cfg": not mismatches and semantic_cases == 20,
        "e_source_cfg_optimized_cfg_equivalence": not mismatches and semantic_cases == 20,
        "e_optimized_native_executable_equivalence": not mismatches and native_runs == 20 * len(compilers) and len(compilers) >= 1,
        "e_deterministic_dynamic_work_reduction": performance_gain and no_case_regression,
        "e_static_scalar_operation_reduction": static_after < static_before,
        "e_opaque_runtime_boundaries_preserved": negative_ok,
        "e_optimizer_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner = _load_reasoner()
    nodes = [{"id": k, "kind": "evidence", "state": "VALID" if v else "UNKNOWN"} for k, v in evidence.items()]
    nodes += [
        {"id": "r_gpc02_loops_block_lifetimes", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc04_constrained_generics", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc07_ffi_abi_layout", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc08_portable_wasm_backend", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc09_optimizer_performance_proofs", "kind": "claim", "deps": ["r_gpc02_loops_block_lifetimes", "r_gpc04_constrained_generics", "r_gpc07_ffi_abi_layout", "r_gpc08_portable_wasm_backend", *evidence.keys()], "rule_valid": True},
    ]
    rr = Reasoner(nodes)
    status = rr.status("r_gpc09_optimizer_performance_proofs")
    return {
        "schema": "GPC09_VALIDATION_R1",
        "contract": CONTRACT,
        "authority_effect": "NONE",
        "claim_scope": "small verified intraprocedural SSA scalar optimizer: constant propagation/folding, exact Int/Bool algebraic identities and dead pure SSA elimination. Calls and runtime/FFI/task/ADT boundaries are opaque; no inlining, CSE, vectorization, LICM, alias analysis, PGO/JIT or universal wall-clock speed claim. Performance evidence is deterministic reduction in executed scalar primitive work on the bounded fixtures, plus native semantic equivalence at -O0.",
        "design_selection": design,
        "next_selection": next_selection,
        "compilers": compilers,
        "fixture_count": len(FIXTURES),
        "semantic_input_cases": semantic_cases,
        "native_executions": native_runs,
        "mismatches": mismatches,
        "rows": rows,
        "static_scalar_ops_before": static_before,
        "static_scalar_ops_after": static_after,
        "dynamic_scalar_work_before": dynamic_before,
        "dynamic_scalar_work_after": dynamic_after,
        "dynamic_reduction": dynamic_before - dynamic_after,
        "transform_count": transform_count,
        "no_case_cost_regression": no_case_regression,
        "negative_cases": negative_rows,
        "negative_cases_ok": negative_ok,
        "mutation_test": mutation,
        "evidence": evidence,
        "status": status,
        "blockers": rr.leaf_blockers("r_gpc09_optimizer_performance_proofs"),
        "witness": rr.witness_path("r_gpc09_optimizer_performance_proofs"),
        "proved": status == "PROVED" and all(evidence.values()),
    }
