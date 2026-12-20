from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any
import tempfile

from .post_mvp_planning import run_gpc08_wasm_design_selection, run_after_gpc08_selection
from .own_language_program import (
    compile_own_program, eval_ast_program, eval_semantic_program, eval_cfg_program,
    available_program_compilers, compile_program_artifact, run_program_binary,
)
from .wasm_backend import lower_program_to_wasm_llvm, compile_wasm_artifact, run_wasm_cases, available_wasm_toolchain

CONTRACT = "GPC-08_PORTABLE_WASM_BACKEND_R1"

FIXTURES = [
    {
        "id": "arithmetic_calls",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
fn inc(x:Int)->Int { return x + 1 }
fn twice(x:Int)->Int { return x * 2 }
export fn main(x:Int)->Int { return twice(inc(x)) }
'''},
        "inputs": [{"x": x} for x in (-7, -1, 0, 3, 11)],
    },
    {
        "id": "loop_phi",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
export fn main(x:Int)->Int {
  mut i:Int = 0
  mut sum:Int = 0
  while i < x { sum = sum + i; i = i + 1 }
  return sum
}
'''},
        "inputs": [{"x": x} for x in (0, 1, 2, 5, 9)],
    },
    {
        "id": "cross_module_generic",
        "entry": "app.main",
        "sources": {
            "math.lang": '''module math
export fn twice<T:Number>(x:T)->T { return x + x }
export fn dec(x:Int)->Int { return x - 1 }
''',
            "app.lang": '''module app
import math
export fn main(x:Int)->Int { return math.dec(math.twice(x)) }
''',
        },
        "inputs": [{"x": x} for x in (-4, 0, 1, 6, 20)],
    },
    {
        "id": "bool_internal_branch",
        "entry": "app.main",
        "sources": {"app.lang": '''module app
fn positive(x:Int)->Bool { return x > 0 }
export fn main(x:Int)->Int {
  if positive(x) { return x * 3 } else { return 0 - x }
}
'''},
        "inputs": [{"x": x} for x in (-5, -1, 0, 2, 8)],
    },
]

NEGATIVE = [
    ("ffi_host_import", {"app.lang": '''module app
extern c fn ext(x:Int)->Int = "ext_i64"
export fn main(x:Int)->Int requires unsafe { return ext(x) }
'''}, "wasm_host_import"),
    ("async_runtime", {"app.lang": '''module app
fn f(x:Int)->Int with async { return x+1 }
export fn main(x:Int)->Int { t:=spawn f(x); y:=await t; return y }
'''}, "wasm_effect"),
    ("adt_memory", {"app.lang": '''module app
type Maybe { none; some(Int) }
export fn main(x:Int)->Int { v:Maybe=Maybe.some(x); match v { none=>{return 0} some(n)=>{return n} } }
'''}, "wasm_type"),
    ("typed_error", {"app.lang": '''module app
type Fail { bad }
fn f(x:Int)->Int with throw Fail { if x<0 { throw Fail.bad() } return x }
export fn main(x:Int)->Int { r:=attempt f(x); match r { ok(v)=>{return v} err(e)=>{return 0} } }
'''}, "wasm_effect"),
    ("bool_entry_param", {"app.lang": '''module app
export fn main(c:Bool)->Int { if c { return 1 } else { return 0 } }
'''}, "wasm_entry_abi"),
    ("bool_entry_result", {"app.lang": '''module app
export fn main(x:Int)->Bool { return x > 0 }
'''}, "wasm_entry_abi"),
]


def _load_reasoner():
    p = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_gpc08", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _run_native_batch(report, inputs: list[dict[str, Any]]) -> dict[str, Any]:
    compilers = available_program_compilers(1)
    if not compilers or report.artifact is None:
        return {"ok": False, "error": "no_native_compiler"}
    with tempfile.TemporaryDirectory(prefix="gpc08_native_") as td:
        built = compile_program_artifact(report.artifact, compilers[0], Path(td))
        if not built.get("ok"):
            return {"ok": False, "error": "native_compile_failed", "detail": built}
        results = []
        for args in inputs:
            r = run_program_binary(built, report, args)
            if not r.get("ok"):
                return {"ok": False, "error": "native_run_failed", "detail": r}
            results.append(r.get("result"))
    return {"ok": True, "compiler": compilers[0], "results": results}


def run_gpc08_validation() -> dict[str, Any]:
    design = run_gpc08_wasm_design_selection()
    next_selection = run_after_gpc08_selection()
    toolchain = available_wasm_toolchain()
    rows = []
    cases = 0
    wasm_executions = 0
    mismatches = []
    all_accept = True
    no_imports = True
    export_ok = True
    magic_ok = True
    native_cross_backend_ok = True
    reports = {}

    for fx in FIXTURES:
        report = compile_own_program(fx["sources"], fx["entry"])
        reports[fx["id"]] = report
        lowered = lower_program_to_wasm_llvm(report)
        all_accept &= report.accepted and lowered.accepted
        row = {"id": fx["id"], "program_accepted": report.accepted, "wasm_accepted": lowered.accepted, "unsupported": [x.get("kind") for x in lowered.unsupported]}
        if lowered.accepted and lowered.artifact is not None and toolchain:
            expected = []
            case_rows = []
            entry_fn = report.cfg_functions[report.entry]
            for args in fx["inputs"]:
                cases += 1
                ast = eval_ast_program(report, args)
                sem = eval_semantic_program(report, args)
                cfg = eval_cfg_program(report, args)
                if not (ast == sem == cfg):
                    mismatches.append({"fixture": fx["id"], "args": args, "ast": ast, "semantic": sem, "cfg": cfg})
                expected.append(ast)
                case_rows.append([int(args[entry_fn.values[v].source_name]) for v in entry_fn.params])

            native = _run_native_batch(report, fx["inputs"])
            if not native.get("ok") or native.get("results") != expected:
                native_cross_backend_ok = False
                mismatches.append({"fixture": fx["id"], "native": native, "expected": expected})

            with tempfile.TemporaryDirectory(prefix="gpc08_wasm_") as td:
                td = Path(td)
                wasm = td / "program.wasm"
                comp = compile_wasm_artifact(lowered.artifact, wasm, optimization="0", clang=toolchain["clang"])
                if not comp.get("ok"):
                    mismatches.append({"fixture": fx["id"], "compile": comp})
                else:
                    magic_ok &= wasm.read_bytes()[:4] == b"\x00asm"
                    run = run_wasm_cases(wasm, case_rows, node=toolchain["node"])
                    wasm_executions += len(case_rows)
                    if not run.get("ok"):
                        mismatches.append({"fixture": fx["id"], "run": run})
                    else:
                        no_imports &= run.get("imports") == []
                        exports = {x.get("name"): x.get("kind") for x in run.get("exports", [])}
                        export_ok &= exports.get("own_entry") == "function"
                        if run.get("results") != expected:
                            mismatches.append({"fixture": fx["id"], "expected": expected, "wasm": run.get("results")})
            row["expected"] = expected
        rows.append(row)

    negative_rows = []
    negative_ok = True
    for nid, sources, expected_kind in NEGATIVE:
        p = compile_own_program(sources, "app.main")
        w = lower_program_to_wasm_llvm(p)
        kinds = [x.get("kind") for x in w.unsupported]
        codes = [d.code for d in w.diagnostics]
        ok = (not w.accepted) and (expected_kind in kinds or expected_kind in codes)
        negative_ok &= ok
        negative_rows.append({"id": nid, "ok": ok, "expected": expected_kind, "unsupported": kinds, "diagnostics": codes})

    mutation = {"ok": False}
    base = reports.get("arithmetic_calls")
    if base and base.accepted and toolchain:
        lowered = lower_program_to_wasm_llvm(base)
        if lowered.accepted and lowered.artifact is not None:
            expected = eval_ast_program(base, {"x": 4})
            broken = deepcopy(lowered.artifact)
            # Corrupt a concrete arithmetic lowering while preserving syntactic validity.
            before = " = call i64 @prime_checked_mul("
            after = " = call i64 @prime_checked_sub("
            if before in broken.llvm_ir:
                broken.llvm_ir = broken.llvm_ir.replace(before, after, 1)
                with tempfile.TemporaryDirectory(prefix="gpc08_mut_") as td:
                    wasm = Path(td) / "broken.wasm"
                    comp = compile_wasm_artifact(broken, wasm, optimization="0", clang=toolchain["clang"])
                    run = run_wasm_cases(wasm, [[4]], node=toolchain["node"]) if comp.get("ok") else {"ok": False}
                    observed = run.get("results", [None])[0] if run.get("ok") else None
                    mutation = {"ok": run.get("ok") and observed != expected, "source": expected, "mutated_wasm": observed}

    evidence = {
        "e_gpc08_c220_independent_wasm_path_selected": design["selection_unique"] and design["c220_quality_ok"],
        "e_cfg_to_llvm_wasm_lowering": all_accept,
        "e_freestanding_zero_host_imports": no_imports,
        "e_stable_wasm_entry_export": export_ok and magic_ok,
        "e_native_vs_wasm_cross_backend_equivalence": native_cross_backend_ok and cases == 20 and wasm_executions == 20 and not mismatches,
        "e_negative_wasm_runtime_boundaries": negative_ok,
        "e_independent_wasm_lowering_corruption_detected": mutation.get("ok") is True,
        "e_next_gate_selected_by_analyzer": next_selection["selection_unique"],
    }
    Reasoner = _load_reasoner()
    nodes = [{"id": k, "kind": "evidence", "state": "VALID" if v else "UNKNOWN"} for k, v in evidence.items()]
    nodes += [
        {"id": "r_gpc01_typed_calls_modules", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc02_loops_block_lifetimes", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc04_constrained_generics", "kind": "evidence", "state": "VALID"},
        {"id": "r_gpc08_portable_wasm_backend", "kind": "claim", "deps": ["r_gpc01_typed_calls_modules", "r_gpc02_loops_block_lifetimes", "r_gpc04_constrained_generics", *evidence.keys()], "rule_valid": True},
    ]
    rr = Reasoner(nodes)
    status = rr.status("r_gpc08_portable_wasm_backend")
    return {
        "schema": "GPC08_VALIDATION_R1",
        "contract": CONTRACT,
        "authority_effect": "NONE",
        "claim_scope": "freestanding wasm32-unknown-unknown backend for pure CPU scalar Int-entry programs with internal Bool, arithmetic/comparisons, branches, loops/phi, internal calls/modules and monomorphized constrained generics; CFG/SSA lowers independently to LLVM IR then WebAssembly. No WASI/browser APIs, host imports, FFI, threads/async, ADT memory representation, typed-error runtime, pointers or general Wasm ABI claim.",
        "design_selection": design,
        "next_selection": next_selection,
        "toolchain": toolchain,
        "fixture_count": len(FIXTURES),
        "semantic_input_cases": cases,
        "wasm_executions": wasm_executions,
        "mismatches": mismatches,
        "rows": rows,
        "negative_cases": negative_rows,
        "negative_cases_ok": negative_ok,
        "mutation_test": mutation,
        "evidence": evidence,
        "status": status,
        "blockers": rr.leaf_blockers("r_gpc08_portable_wasm_backend"),
        "witness": rr.witness_path("r_gpc08_portable_wasm_backend"),
        "proved": status == "PROVED" and all(evidence.values()),
    }
