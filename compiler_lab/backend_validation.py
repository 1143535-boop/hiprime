from __future__ import annotations

from copy import deepcopy
from itertools import product
from pathlib import Path
from typing import Any
import tempfile
import re

from .cfg_ssa import lower_typed_semantic_function, eval_semantic_function, eval_cfg
from .backend import (
    lower_cfg_to_c,
    verify_backend_artifact,
    available_c_compilers,
    compile_c_artifact,
    run_compiled,
)


def _c(v, t="Int"): return {"op": "const", "value": v, "type": t}
def _v(n): return {"op": "var", "name": n}
def _bin(op, a, b, t="Int"): return {"op": op, "args": [a, b], "type": t}


FIXTURES = [
    {
        "id": "const_return",
        "fn": {"name": "f", "params": [], "return_type": "Int", "body": [{"op": "return", "value": _c(7)}]},
        "inputs": [{}],
    },
    {
        "id": "bounded_arithmetic",
        "fn": {"name": "f", "params": [{"name": "x", "type": "Int"}], "return_type": "Int", "body": [
            {"op": "let", "name": "y", "type": "Int", "value": _bin("mul", _v("x"), _c(3))},
            {"op": "return", "value": _bin("sub", _bin("add", _v("y"), _c(5)), _c(2))},
        ]},
        "inputs": [{"x": x} for x in range(-8, 9)],
    },
    {
        "id": "branch_phi",
        "fn": {"name": "f", "params": [{"name": "c", "type": "Bool"}], "return_type": "Int", "body": [
            {"op": "let", "name": "x", "type": "Int", "value": _c(1)},
            {"op": "if", "cond": _v("c"), "then": [{"op": "assign", "name": "x", "type": "Int", "value": _c(11)}], "else": [{"op": "assign", "name": "x", "type": "Int", "value": _c(22)}]},
            {"op": "return", "value": _v("x")},
        ]},
        "inputs": [{"c": False}, {"c": True}],
    },
    {
        "id": "nested_branch_phi",
        "fn": {"name": "f", "params": [{"name": "a", "type": "Bool"}, {"name": "b", "type": "Bool"}], "return_type": "Int", "body": [
            {"op": "let", "name": "x", "type": "Int", "value": _c(0)},
            {"op": "if", "cond": _v("a"), "then": [
                {"op": "if", "cond": _v("b"), "then": [{"op": "assign", "name": "x", "type": "Int", "value": _c(3)}], "else": [{"op": "assign", "name": "x", "type": "Int", "value": _c(4)}]},
            ], "else": [{"op": "assign", "name": "x", "type": "Int", "value": _c(5)}]},
            {"op": "return", "value": _v("x")},
        ]},
        "inputs": [{"a": a, "b": b} for a, b in product((False, True), repeat=2)],
    },
    {
        "id": "bool_equality",
        "fn": {"name": "f", "params": [{"name": "x", "type": "Int"}], "return_type": "Bool", "body": [
            {"op": "return", "value": _bin("eq", _v("x"), _c(2), "Bool")},
        ]},
        "inputs": [{"x": x} for x in range(-4, 5)],
    },
    {
        "id": "effect_boundary",
        "fn": {"name": "f", "params": [{"name": "x", "type": "Int", "ownership": "read", "effects": ["io"]}], "return_type": "Int", "effects": ["async", "io"], "body": [
            {"op": "let", "name": "y", "type": "Int", "ownership": "read", "effects": ["io"], "value": {"op": "add", "args": [_v("x"), _c(1)], "type": "Int", "ownership": "read", "effects": ["io"]}},
            {"op": "return", "value": _v("y")},
        ]},
        "inputs": [{"x": -2}, {"x": 0}, {"x": 7}],
    },
]


def _compile_and_run(artifact, compiler: str, inputs: list[dict[str, Any]]) -> tuple[bool, list[dict[str, Any]]]:
    rows = []
    with tempfile.TemporaryDirectory(prefix="compiler_lab_backend_validation_") as td:
        comp = compile_c_artifact(artifact, compiler, Path(td))
        if not comp["ok"]:
            return False, [{"compile_failed": True, "compiler": compiler, "stderr": comp["stderr"]}]
        for inp in inputs:
            run = run_compiled(comp, artifact, inp)
            rows.append({"input": inp, "run": run})
    return all(x["run"].get("ok") for x in rows), rows


def run_backend_validation() -> dict[str, Any]:
    compilers = available_c_compilers()
    # Avoid aliases that resolve to the same executable; two independently named toolchains are preferred.
    unique = []
    for c in compilers:
        if c not in unique:
            unique.append(c)
    compilers = unique[:2]

    fixture_rows = []
    semantic_cases = 0
    backend_executions = 0
    mismatches = []
    compile_failures = []
    annotation_ok = True
    effect_boundary_ok = True
    all_lowered = True

    for fx in FIXTURES:
        low = lower_typed_semantic_function(fx["fn"])
        if not low.accepted or low.function is None:
            all_lowered = False
            fixture_rows.append({"id": fx["id"], "lowering_ok": False, "diagnostics": low.to_dict()})
            continue
        backend = lower_cfg_to_c(low.function)
        if not backend.accepted or backend.artifact is None:
            all_lowered = False
            fixture_rows.append({"id": fx["id"], "lowering_ok": True, "backend_ok": False, "backend": backend.to_dict()})
            continue
        art = backend.artifact
        art_verify = verify_backend_artifact(low.function, art)
        annotation_ok &= art_verify["accepted"]
        expected_effects = sorted(low.function.function_effects)
        compiler_rows = []

        expected_rows = []
        for inp in fx["inputs"]:
            semantic_cases += 1
            sem = eval_semantic_function(fx["fn"], inp)
            cfg = eval_cfg(low.function, inp)
            if sem != cfg:
                mismatches.append({"fixture": fx["id"], "stage": "semantic_vs_cfg", "input": inp, "semantic": sem, "cfg": cfg})
            expected_rows.append({"input": inp, "semantic": sem, "cfg": cfg})

        for compiler in compilers:
            ok, runs = _compile_and_run(art, compiler, fx["inputs"])
            if not ok:
                compile_failures.extend([{"fixture": fx["id"], **x} for x in runs if x.get("compile_failed")])
            for expected, row in zip(expected_rows, runs):
                if row.get("compile_failed"):
                    continue
                backend_executions += 1
                run = row["run"]
                if run.get("result") != expected["semantic"]:
                    mismatches.append({"fixture": fx["id"], "stage": "compiled_result", "compiler": compiler, "input": expected["input"], "expected": expected["semantic"], "actual": run.get("result")})
                if run.get("effects") != expected_effects:
                    effect_boundary_ok = False
                    mismatches.append({"fixture": fx["id"], "stage": "effect_boundary", "compiler": compiler, "input": expected["input"], "expected": expected_effects, "actual": run.get("effects")})
            compiler_rows.append({"compiler": compiler, "ok": ok, "runs": runs})
        fixture_rows.append({"id": fx["id"], "lowering_ok": True, "backend_ok": True, "artifact_verification": art_verify, "expected": expected_rows, "compiler_runs": compiler_rows})

    # Independent negative checks: backend must reject invalid CFG and corrupted metadata.
    base_low = lower_typed_semantic_function(FIXTURES[2]["fn"])
    negative = []
    if base_low.function:
        bad_cfg = deepcopy(base_low.function)
        bad_cfg.blocks[0].terminator = None
        r = lower_cfg_to_c(bad_cfg)
        negative.append({"id": "invalid_cfg_rejected", "ok": not r.accepted, "diagnostics": r.to_dict()})

        good = lower_cfg_to_c(base_low.function)
        if good.artifact:
            bad_art = deepcopy(good.artifact)
            first = next(iter(bad_art.annotation_manifest))
            bad_art.annotation_manifest[first]["type"] = "Corrupt"
            vr = verify_backend_artifact(base_low.function, bad_art)
            negative.append({"id": "annotation_corruption_rejected", "ok": not vr["accepted"], "verification": vr})

            bad_eff = deepcopy(good.artifact)
            bad_eff.function_effects = ["corrupt-effect"]
            vr2 = verify_backend_artifact(base_low.function, bad_eff)
            negative.append({"id": "effect_boundary_corruption_rejected", "ok": not vr2["accepted"], "verification": vr2})

            # Semantic corruption test: modify generated C result and prove differential execution detects it.
            mutated = deepcopy(good.artifact)
            mutated.source = re.sub(r"/\* BACKEND_RETURN \*/ return v\d+;", "/* BACKEND_RETURN */ return 999999;", mutated.source, count=1)
            detected = False
            detail = None
            if compilers:
                with tempfile.TemporaryDirectory(prefix="compiler_lab_backend_mutation_") as td:
                    comp = compile_c_artifact(mutated, compilers[0], Path(td))
                    if comp["ok"]:
                        run = run_compiled(comp, mutated, {"c": False})
                        expected = eval_semantic_function(FIXTURES[2]["fn"], {"c": False})
                        detected = run.get("ok") and run.get("result") != expected
                        detail = {"expected": expected, "actual": run.get("result"), "compiler": compilers[0]}
                    else:
                        detail = {"compile_failed": True, "stderr": comp["stderr"]}
            negative.append({"id": "semantic_codegen_corruption_detected", "ok": detected, "detail": detail})

    negative_ok = bool(negative) and all(x["ok"] for x in negative)
    toolchain_ok = bool(compilers)
    proved = all_lowered and toolchain_ok and not compile_failures and not mismatches and annotation_ok and effect_boundary_ok and negative_ok
    return {
        "schema": "BACKEND_EQUIVALENCE_VALIDATION_R1",
        "contract": {
            "name": "PORTABLE_C_BACKEND_SUBSET_R1",
            "input_cfg": "CFG_SSA_SUBSET_R1",
            "target": "C11 executable",
            "types": ["Int", "Bool", "Void"],
            "ops": ["const", "bind", "assign", "add", "sub", "mul", "eq", "phi", "jump", "branch", "return"],
            "integer_semantics": "proof fixtures use bounded values with no signed overflow",
            "observable_semantics": ["return value", "function effect boundary", "accept/reject invalid lowering", "type/ownership/effect annotation manifest"],
            "not_claimed": ["overflow equivalence", "loops", "exceptions/unwind", "memory SSA", "optimizer correctness", "ABI compatibility outside validation process ABI", "GPU/NPU/quantum codegen"],
        },
        "available_compilers": compilers,
        "fixture_count": len(FIXTURES),
        "semantic_input_cases": semantic_cases,
        "compiled_executions": backend_executions,
        "all_lowered": all_lowered,
        "annotation_preservation_ok": annotation_ok,
        "effect_boundary_preservation_ok": effect_boundary_ok,
        "compile_failures": compile_failures,
        "mismatches": mismatches,
        "negative_tests": negative,
        "negative_tests_ok": negative_ok,
        "rows": fixture_rows,
        "proved": proved,
        "authority_effect": "NONE",
    }
