from __future__ import annotations
from .invariants import require as _require

from copy import deepcopy
import importlib.util
from pathlib import Path
from typing import Any

from .own_language_e2e import compile_own_source, run_end_to_end_case, available_e2e_compilers, eval_source_ast_function
from .cfg_ssa import eval_semantic_function


FIXTURES = [
    {
        "id": "arith_inferred",
        "source": """fn calc(x: Int) -> Int {\n  y := x * 2\n  return y + 1\n}\n""",
        "inputs": [{"x": x} for x in (-5, -1, 0, 4, 9)],
    },
    {
        "id": "branch_phi",
        "source": """fn choose(c: Bool, x: Int) -> Int {\n  mut y: Int = x\n  if c {\n    y = y + 10\n  } else {\n    y = y - 10\n  }\n  return y\n}\n""",
        "inputs": [
            {"c": True, "x": -7}, {"c": False, "x": -7},
            {"c": True, "x": 0}, {"c": False, "x": 0},
            {"c": True, "x": 11}, {"c": False, "x": 11},
        ],
    },
    {
        "id": "bool_equality",
        "source": """fn same(a: Int, b: Int) -> Bool {\n  return a == b\n}\n""",
        "inputs": [{"a": 0, "b": 0}, {"a": 1, "b": 2}, {"a": -3, "b": -3}, {"a": 9, "b": -9}],
    },
    {
        "id": "ownership_parameter_metadata",
        "source": """fn ownership_gate(mut x: Int, take token: Int) -> Bool {\n  return x == token\n}\n""",
        "inputs": [{"x": 1, "token": 1}, {"x": 1, "token": 2}, {"x": -4, "token": -4}, {"x": 0, "token": 5}],
        "modes": ["mut", "take"],
    },
    {
        "id": "constant",
        "source": """module demo.core\nexport fn answer() -> Int {\n  return 42\n}\n""",
        "inputs": [{}],
    },
]

BOUNDARY_REJECTIONS = [
    {
        "id": "async_runtime_deferred",
        "source": "fn f(x: Int) -> Int with async { return x }",
        "unsupported": "runtime_effect_execution",
    },
    {
        "id": "capability_provider_deferred",
        "source": "fn f(x: Int) -> Int requires clock { return x }",
        "unsupported": "runtime_capability_provider",
    },
    {
        "id": "gpu_runtime_deferred",
        "source": "fn f(x: Int) -> Int on gpu { return x }",
        "unsupported": "runtime_execution_domain",
    },
    {
        "id": "cross_file_import_deferred",
        "source": "module demo\nimport other.mod\nfn f(x: Int) -> Int { return x }",
        "unsupported": "runtime_import_resolution",
    },
    {
        "id": "string_backend_deferred",
        "source": "fn f() -> Text { return \"x\" }",
        "unsupported": "runtime_type",
    },
]


def _load_reasoner():
    p = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_own_e2e", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod.DependencyReasoner


def _mutate_first_const(node: Any) -> bool:
    if isinstance(node, dict):
        if node.get("op") == "const" and node.get("type") == "Int":
            node["value"] = int(node["value"]) + 7
            return True
        for v in node.values():
            if _mutate_first_const(v):
                return True
    elif isinstance(node, list):
        for v in node:
            if _mutate_first_const(v):
                return True
    return False


def run_own_language_e2e_validation() -> dict[str, Any]:
    compilers = available_e2e_compilers(2)
    rows = []
    semantic_cases = 0
    executable_runs = 0
    mismatches = []
    all_compiled = True
    ownership_metadata_ok = True

    for fx in FIXTURES:
        report = compile_own_source(fx["source"], fx["id"])
        per = []
        if not report.accepted:
            all_compiled = False
        if report.accepted and report.cfg and report.backend and report.frontend.module:
            if "modes" in fx:
                source_modes = [p.mode for p in report.frontend.module.functions[0].params]
                sem_modes = [p.get("ownership") for p in report.frontend.semantic_functions[0]["params"]]
                cfg_modes = [report.cfg.values[vid].ownership for vid in report.cfg.params]
                backend_modes = [report.backend.annotation_manifest[vid]["ownership"] for vid in report.cfg.params]
                this_modes = source_modes == sem_modes == cfg_modes == backend_modes == fx["modes"]
                ownership_metadata_ok &= this_modes
            else:
                this_modes = True

            for args in fx["inputs"]:
                semantic_cases += 1
                source_fn = report.frontend.module.functions[0]
                sem_fn = report.frontend.semantic_functions[0]
                source_result = eval_source_ast_function(source_fn, args)
                semantic_result = eval_semantic_function(sem_fn, args)
                if source_result != semantic_result:
                    mismatches.append({"fixture": fx["id"], "args": args, "stage": "source_vs_semantic", "source": source_result, "semantic": semantic_result})
                for compiler in compilers:
                    executable_runs += 1
                    run = run_end_to_end_case(report, args, compiler)
                    if not run["ok"]:
                        mismatches.append({"fixture": fx["id"], "args": args, "stage": "four_way", "detail": run})
                    per.append(run)
        else:
            this_modes = False if "modes" in fx else True
        rows.append({
            "id": fx["id"],
            "accepted": report.accepted,
            "unsupported": report.unsupported,
            "diagnostics": [d.code for d in report.diagnostics],
            "ownership_metadata_ok": this_modes,
            "runs": per,
        })

    boundary = []
    boundary_ok = True
    for fx in BOUNDARY_REJECTIONS:
        report = compile_own_source(fx["source"], fx["id"])
        kinds = [x.get("kind") for x in report.unsupported]
        ok = not report.accepted and fx["unsupported"] in kinds
        boundary_ok &= ok
        boundary.append({"id": fx["id"], "accepted": report.accepted, "unsupported": kinds, "expected": fx["unsupported"], "ok": ok})

    # Independent source-vs-lowering corruption test: mutate the Semantic IR after parsing.
    base = compile_own_source(FIXTURES[0]["source"], "lowering_corruption_probe")
    mutation_detected = False
    mutation_detail: dict[str, Any] = {}
    if base.frontend.module and base.frontend.semantic_functions:
        args = {"x": 4}
        source_value = eval_source_ast_function(base.frontend.module.functions[0], args)
        mutated = deepcopy(base.frontend.semantic_functions[0])
        changed = _mutate_first_const(mutated)
        mutated_value = eval_semantic_function(mutated, args) if changed else source_value
        mutation_detected = changed and source_value != mutated_value
        mutation_detail = {"changed": changed, "source": source_value, "mutated_semantic": mutated_value}

    evidence = {
        "e_frontend_to_cfg_backend_chain": all_compiled and len(rows) == len(FIXTURES),
        "e_real_executable_toolchains": len(compilers) >= 2 and executable_runs > 0,
        "e_four_way_observable_equivalence": not mismatches and semantic_cases == 20 and executable_runs == semantic_cases * len(compilers),
        "e_ownership_metadata_preserved": ownership_metadata_ok,
        "e_runtime_scope_boundary_honest": boundary_ok,
        "e_independent_lowering_corruption_detected": mutation_detected,
    }
    Reasoner = _load_reasoner()
    nodes = [{"id": k, "kind": "evidence", "state": "VALID" if v else "UNKNOWN"} for k, v in evidence.items()]
    nodes.append({"id": "r_own_language_end_to_end_r1", "kind": "claim", "deps": list(evidence), "rule_valid": True})
    rr = Reasoner(nodes)
    status = rr.status("r_own_language_end_to_end_r1")
    return {
        "schema": "OWN_LANGUAGE_END_TO_END_VALIDATION_R1",
        "contract": "OWN_LANGUAGE_END_TO_END_R1",
        "authority_effect": "NONE",
        "claim_scope": "single-function pure synchronous host-CPU own-language programs over Int/Bool/Void and the already verified acyclic arithmetic/branch CFG subset; not async/capability/device/module-linking/generic/call/loop execution",
        "available_compilers": compilers,
        "fixture_count": len(FIXTURES),
        "semantic_input_cases": semantic_cases,
        "compiled_executions": executable_runs,
        "mismatches": mismatches,
        "ownership_metadata_preservation_ok": ownership_metadata_ok,
        "boundary_rejections": boundary,
        "boundary_rejections_ok": boundary_ok,
        "lowering_corruption_test": {"ok": mutation_detected, "detail": mutation_detail},
        "rows": rows,
        "evidence": evidence,
        "status": status,
        "blockers": rr.leaf_blockers("r_own_language_end_to_end_r1"),
        "witness": rr.witness_path("r_own_language_end_to_end_r1"),
        "proved": status == "PROVED" and all(evidence.values()),
    }
