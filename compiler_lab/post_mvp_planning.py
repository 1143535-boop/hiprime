from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
from pathlib import Path
from typing import Any

ATTACKS = [
    "causal_failure", "confounding", "toxicity_or_safety", "adaptive_resistance",
    "population_heterogeneity", "translation_failure", "off_target_effects",
    "delivery_failure", "manufacturing_or_scaling", "evidence_quality",
    "replication_failure", "alternative_mechanism",
]

FIELD_MAPPING = {
    "evidence_maturity": "readiness of prerequisite compiler layers (higher is better)",
    "translational_distance": "new implementation/conceptual machinery needed before useful programs (lower is better)",
    "falsifiability": "how directly the feature can be verified by deterministic differential tests (higher is better)",
    "toxicity_uncertainty": "risk of hidden semantics / user surprise / unsoundness (lower is better)",
    "specificity": "cross-domain architectural leverage for general-purpose programs (higher is better)",
    "critical_unknowns": "unresolved semantic/runtime assumptions (lower is better)",
}

GOAL_MAPPING = {
    "simplicity": ["translational_distance", "toxicity_uncertainty"],
    "understandability": ["falsifiability", "toxicity_uncertainty"],
    "speed": ["evidence_maturity", "specificity"],
    "universality": ["specificity", "critical_unknowns"],
}


def _attacks(*hits: str) -> dict[str, str]:
    return {x: ("HIT" if x in hits else "CLEAR") for x in ATTACKS}


def _h(hid: str, support: int, scores: tuple[int, int, int, int, int, int], hits: tuple[str, ...] = ()) -> dict[str, Any]:
    em, td, fals, risk, leverage, unknown = scores
    return {
        "id": hid,
        "support": support,
        "attack_checks": _attacks(*hits),
        "dependency_root": "r_own_language_end_to_end_r1",
        "evidence_maturity": em,
        "translational_distance": td,
        "falsifiability": fals,
        "toxicity_uncertainty": risk,
        "specificity": leverage,
        "critical_unknowns": unknown,
    }


NEXT_FEATURE_CANDIDATES = [
    _h("H_TYPED_CALLS_MODULES", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_LOOPS_BLOCK_LIFETIMES", 4, (4, 2, 5, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_ADT_OPTION_MATCH", 4, (4, 2, 5, 1, 5, 2), ("translation_failure",)),
    _h("H_CONSTRAINED_GENERICS", 3, (3, 3, 4, 2, 5, 3), ("manufacturing_or_scaling", "evidence_quality")),
    _h("H_TYPED_ERRORS_CLEANUP", 4, (4, 2, 4, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_STRUCTURED_CONCURRENCY", 3, (3, 4, 4, 3, 4, 4), ("confounding", "toxicity_or_safety", "replication_failure")),
    _h("H_FFI_ABI_LAYOUT", 3, (3, 4, 4, 3, 5, 4), ("translation_failure", "off_target_effects", "replication_failure")),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
    _h("H_OPTIMIZER_PERF_PROOFS", 3, (3, 4, 4, 2, 5, 4), ("confounding", "replication_failure")),
    _h("H_GPU_QUANTUM_RUNTIME", 2, (2, 5, 3, 4, 5, 5), ("translation_failure", "delivery_failure", "evidence_quality", "replication_failure")),
]

# This is a deterministic gate set for a useful general-purpose core, not a claim of a
# standards-complete or production-complete language.
GENERAL_PURPOSE_CORE_GATES = [
    {"id": "GPC-01", "name": "typed_calls_and_modules", "depends": [], "goal": "program composition and libraries"},
    {"id": "GPC-02", "name": "loops_and_block_lifetimes", "depends": ["GPC-01"], "goal": "iterative control without hidden lifetime rules"},
    {"id": "GPC-03", "name": "algebraic_data_option_match", "depends": ["GPC-01"], "goal": "safe compact data modeling without null"},
    {"id": "GPC-04", "name": "constrained_generics", "depends": ["GPC-01", "GPC-03"], "goal": "zero-cost reusable abstractions"},
    {"id": "GPC-05", "name": "typed_errors_and_cleanup", "depends": ["GPC-01", "GPC-03"], "goal": "explicit failure/resource semantics"},
    {"id": "GPC-06", "name": "structured_concurrency", "depends": ["GPC-01", "GPC-05"], "goal": "safe scalable async parallelism"},
    {"id": "GPC-07", "name": "ffi_abi_layout", "depends": ["GPC-01", "GPC-03"], "goal": "systems interoperability and stable data layout"},
    {"id": "GPC-08", "name": "portable_wasm_backend", "depends": ["GPC-01"], "goal": "portable execution beyond host C"},
    {"id": "GPC-09", "name": "optimizer_performance_proofs", "depends": ["GPC-02", "GPC-04", "GPC-07"], "goal": "speed without semantic drift"},
    {"id": "GPC-10", "name": "gpu_quantum_runtime_contracts", "depends": ["GPC-05", "GPC-06", "GPC-07"], "goal": "replaceable heterogeneous future backends"},
]


def _load_c220():
    p = Path(__file__).resolve().parent / "vendor" / "c220_poly_scientific_solver.py"
    spec = importlib.util.spec_from_file_location("prime_c220_readonly_post_mvp", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()


def run_post_mvp_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_MVP_C220_UNIVERSE_R1",
        "hypotheses": NEXT_FEATURE_CANDIDATES,
        "experiments": [],
        "dependency_nodes": [
            {"id": "e_own_language_end_to_end_r1", "kind": "evidence", "state": "VALID"},
            {"id": "r_own_language_end_to_end_r1", "kind": "claim", "deps": ["e_own_language_end_to_end_r1"], "rule_valid": True},
        ],
    }
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    selected = survivors[0] if len(survivors) == 1 else None
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "POST_MVP_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feature ordering under explicit simplicity/understandability/speed/universality mapping; not a global optimum claim",
        "c220_sha256": sha,
        "field_mapping": FIELD_MAPPING,
        "goal_mapping": GOAL_MAPPING,
        "selected_next": selected,
        "expected_next": "H_TYPED_CALLS_MODULES",
        "selection_unique": selected == "H_TYPED_CALLS_MODULES",
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "dominance_engine": result["dominance_engine"],
        "global_optimum_claim": result["global_optimum_claim"],
        "general_purpose_core_gates": GENERAL_PURPOSE_CORE_GATES,
        "c220_quality": quality,
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }

AFTER_GPC01_CANDIDATES = [
    _h("H_LOOPS_BLOCK_LIFETIMES", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_ADT_OPTION_MATCH", 4, (4, 2, 5, 1, 5, 2), ("translation_failure",)),
    _h("H_TYPED_ERRORS_CLEANUP", 4, (4, 2, 4, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
]


def run_after_gpc01_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC01_C220_UNIVERSE_R1",
        "hypotheses": AFTER_GPC01_CANDIDATES,
        "experiments": [],
        "dependency_nodes": [
            {"id": "e_gpc01", "kind": "evidence", "state": "VALID"},
            {"id": "r_own_language_end_to_end_r1", "kind": "evidence", "state": "VALID"},
        ],
    }
    # Repoint all candidates to the newly completed gate.
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc01"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC01_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feasible gate selection after GPC-01; not a global optimum claim",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_LOOPS_BLOCK_LIFETIMES",
        "selection_unique": survivors == ["H_LOOPS_BLOCK_LIFETIMES"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

GPC02_LOOP_DESIGN_CANDIDATES = [
    _h("H_WHILE_PRIMITIVE", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_FOR_RANGE_PRIMITIVE", 4, (4, 2, 4, 1, 4, 2), ("alternative_mechanism",)),
    _h("H_ITERATOR_FOR_PRIMITIVE", 3, (3, 4, 3, 2, 5, 4), ("manufacturing_or_scaling", "evidence_quality")),
    _h("H_UNBOUNDED_LOOP_BREAK_PRIMITIVE", 3, (4, 2, 4, 2, 3, 3), ("alternative_mechanism",)),
]


def run_gpc02_loop_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC02_LOOP_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC02_LOOP_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc01", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc01"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC02_LOOP_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded primitive-loop selection for GPC-02 under simplicity/understandability/speed/universality; future for-syntax may desugar only after iterator/generic contracts exist",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_WHILE_PRIMITIVE",
        "selection_unique": survivors == ["H_WHILE_PRIMITIVE"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }


AFTER_GPC02_CANDIDATES = [
    _h("H_ADT_OPTION_MATCH", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_TYPED_ERRORS_CLEANUP", 4, (4, 2, 4, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
    _h("H_CONSTRAINED_GENERICS", 3, (3, 3, 4, 2, 5, 3), ("manufacturing_or_scaling", "evidence_quality")),
]


def run_after_gpc02_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC02_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC02_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc02", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc02"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC02_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feasible gate selection after GPC-02; not a global optimum claim",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_ADT_OPTION_MATCH",
        "selection_unique": survivors == ["H_ADT_OPTION_MATCH"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

GPC03_DATA_DESIGN_CANDIDATES = [
    _h("H_CLOSED_SUM_EXHAUSTIVE_MATCH_OPTION", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_NULLABLE_SENTINEL", 3, (5, 1, 4, 4, 3, 2), ("toxicity_or_safety", "alternative_mechanism")),
    _h("H_CLASS_HIERARCHY_VARIANTS", 3, (3, 4, 3, 3, 4, 3), ("translation_failure", "off_target_effects")),
    _h("H_TAG_ENUM_MANUAL_PAYLOAD_ACCESS", 4, (4, 2, 4, 2, 4, 2), ("alternative_mechanism",)),
]


def run_gpc03_data_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC03_DATA_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC03_DATA_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [
            {"id": "e_gpc01", "kind": "evidence", "state": "VALID"},
            {"id": "e_gpc02", "kind": "evidence", "state": "VALID"},
        ],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc02"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC03_DATA_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded algebraic-data representation selection under simplicity/understandability/speed/universality; not a global language optimum claim",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_CLOSED_SUM_EXHAUSTIVE_MATCH_OPTION",
        "selection_unique": survivors == ["H_CLOSED_SUM_EXHAUSTIVE_MATCH_OPTION"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }


AFTER_GPC03_CANDIDATES = [
    _h("H_CONSTRAINED_GENERICS", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_TYPED_ERRORS_CLEANUP", 4, (4, 2, 5, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_FFI_ABI_LAYOUT", 4, (4, 3, 5, 2, 5, 3), ("translation_failure",)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
]


def run_after_gpc03_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC03_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC03_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc03", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc03"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC03_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feasible gate selection after GPC-03 under project goals; not a global optimum claim",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_CONSTRAINED_GENERICS",
        "selection_unique": survivors == ["H_CONSTRAINED_GENERICS"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

GPC04_GENERIC_DESIGN_CANDIDATES = [
    _h("H_INLINE_CAPABILITY_CONSTRAINT_MONOMORPHIZATION", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_WHERE_TRAIT_MONOMORPHIZATION", 4, (4, 2, 5, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_RUNTIME_DICTIONARY_CONSTRAINTS", 3, (3, 3, 4, 3, 4, 3), ("off_target_effects", "manufacturing_or_scaling")),
    _h("H_ERASED_ANY_DYNAMIC", 2, (4, 2, 3, 4, 3, 3), ("toxicity_or_safety", "alternative_mechanism", "off_target_effects")),
]


def run_gpc04_generic_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC04_GENERIC_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC04_GENERIC_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [
            {"id": "e_gpc01", "kind": "evidence", "state": "VALID"},
            {"id": "e_gpc03", "kind": "evidence", "state": "VALID"},
        ],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc03"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC04_GENERIC_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded constrained-generic design selection under simplicity/understandability/speed/universality; not a global optimum claim",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_INLINE_CAPABILITY_CONSTRAINT_MONOMORPHIZATION",
        "selection_unique": survivors == ["H_INLINE_CAPABILITY_CONSTRAINT_MONOMORPHIZATION"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }


AFTER_GPC04_CANDIDATES = [
    _h("H_TYPED_ERRORS_CLEANUP", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_FFI_ABI_LAYOUT", 4, (4, 3, 5, 2, 5, 3), ("translation_failure",)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
    _h("H_STRUCTURED_CONCURRENCY", 3, (3, 4, 4, 3, 4, 4), ("confounding", "toxicity_or_safety")),
]


def run_after_gpc04_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC04_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC04_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc04", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc04"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC04_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feasible gate selection after GPC-04 under project goals; not a global optimum claim",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_TYPED_ERRORS_CLEANUP",
        "selection_unique": survivors == ["H_TYPED_ERRORS_CLEANUP"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

# GPC-05: keep failure semantics explicit but avoid a second control-flow universe.
# The selected R1 representation lowers typed throw to a closed Outcome value and
# uses `attempt` + the already-proven exhaustive `match` for handling.
GPC05_ERROR_DESIGN_CANDIDATES = [
    _h("H_TYPED_THROW_OUTCOME_ATTEMPT", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_RESULT_ONLY_EXPLICIT", 4, (5, 2, 5, 0, 4, 1), ("alternative_mechanism",)),
    _h("H_STACK_UNWIND_EXCEPTIONS", 3, (3, 4, 3, 3, 4, 4), ("confounding", "delivery_failure", "replication_failure")),
    _h("H_SENTINEL_ERROR_CODES", 2, (4, 2, 4, 3, 2, 3), ("confounding", "toxicity_or_safety", "alternative_mechanism")),
]


def run_gpc05_error_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC05_ERROR_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC05_ERROR_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [
            {"id":"e_gpc03","kind":"evidence","state":"VALID"},
            {"id":"e_gpc04","kind":"evidence","state":"VALID"},
        ],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc03"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"GPC05_ERROR_DESIGN_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded typed-error representation selection under simplicity/understandability/speed/universality; not a global optimum claim",
        "c220_sha256":sha,
        "selected":survivors[0] if len(survivors)==1 else None,
        "expected":"H_TYPED_THROW_OUTCOME_ATTEMPT",
        "selection_unique":survivors==["H_TYPED_THROW_OUTCOME_ATTEMPT"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
        "c220_quality_ok":quality.get("passed")==quality.get("total"),
    }


AFTER_GPC05_CANDIDATES = [
    _h("H_STRUCTURED_CONCURRENCY", 5, (5, 1, 5, 1, 5, 1)),
    _h("H_FFI_ABI_LAYOUT", 4, (4, 2, 5, 1, 5, 2), ("translation_failure",)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 3, 5, 1, 4, 2), ("translation_failure",)),
    _h("H_OPTIMIZER_PERF_PROOFS", 3, (3, 4, 4, 2, 5, 4), ("confounding", "replication_failure")),
]


def run_after_gpc05_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={
        "schema":"POST_GPC05_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in AFTER_GPC05_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[{"id":"e_gpc05","kind":"evidence","state":"VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc05"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"POST_GPC05_NEXT_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded next-feasible gate selection after GPC-05 under project goals; not a global optimum claim",
        "c220_sha256":sha,
        "selected_next":survivors[0] if len(survivors)==1 else None,
        "expected_next":"H_STRUCTURED_CONCURRENCY",
        "selection_unique":survivors==["H_STRUCTURED_CONCURRENCY"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
        "c220_quality_ok":quality.get("passed")==quality.get("total"),
    }

# GPC-06: structured concurrency is intentionally a small lexical task model.
# R1 chooses explicit spawn/await/cancel, non-escaping handles and copied read-only
# primitive arguments. Native execution uses C11 threads; cancellation is cooperative
# at the language contract level and R1 guarantees scope closure, not preemption.
GPC06_CONCURRENCY_DESIGN_CANDIDATES = [
    _h("H_LEXICAL_TASK_SPAWN_AWAIT_CANCEL", 5, (5, 1, 5, 1, 5, 1)),
    _h("H_IMPLICIT_ASYNC_FUTURES", 4, (4, 2, 4, 2, 4, 2), ("alternative_mechanism",)),
    _h("H_ACTOR_FIRST_RUNTIME", 3, (3, 4, 3, 3, 5, 4), ("confounding", "manufacturing_or_scaling")),
    _h("H_RAW_THREADS_LOCKS", 2, (2, 4, 5, 4, 3, 4), ("toxicity_or_safety", "off_target_effects")),
]


def run_gpc06_concurrency_design_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={
        "schema":"GPC06_CONCURRENCY_DESIGN_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in GPC06_CONCURRENCY_DESIGN_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[
            {"id":"e_gpc01","kind":"evidence","state":"VALID"},
            {"id":"e_gpc05","kind":"evidence","state":"VALID"},
        ],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc05"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"GPC06_CONCURRENCY_DESIGN_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded structured-concurrency design selection under simplicity/understandability/speed/universality; not a global optimum claim",
        "c220_sha256":sha,
        "selected":survivors[0] if len(survivors)==1 else None,
        "expected":"H_LEXICAL_TASK_SPAWN_AWAIT_CANCEL",
        "selection_unique":survivors==["H_LEXICAL_TASK_SPAWN_AWAIT_CANCEL"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
        "c220_quality_ok":quality.get("passed")==quality.get("total"),
    }


AFTER_GPC06_CANDIDATES = [
    _h("H_FFI_ABI_LAYOUT", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_WASM_PORTABLE_BACKEND", 4, (4, 2, 5, 1, 5, 2), ("translation_failure",)),
    _h("H_OPTIMIZER_PERF_PROOFS", 4, (4, 3, 5, 1, 4, 3), ("confounding",)),
    _h("H_GPU_QUANTUM_RUNTIME", 3, (3, 4, 3, 3, 5, 4), ("manufacturing_or_scaling", "evidence_quality")),
]


def run_after_gpc06_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={
        "schema":"POST_GPC06_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in AFTER_GPC06_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[{"id":"e_gpc06","kind":"evidence","state":"VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc06"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    return {
        "schema":"POST_GPC06_NEXT_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded next-feasible gate selection after GPC-06; not a global optimum claim",
        "c220_sha256":sha,
        "selected_next":survivors[0] if len(survivors)==1 else None,
        "expected_next":"H_FFI_ABI_LAYOUT",
        "selection_unique":survivors==["H_FFI_ABI_LAYOUT"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
    }


# GPC-07: FFI/ABI is a boundary contract, not a second type universe.
# R1 selects explicit `extern c` declarations, exact-width Int/int64_t scalar layout,
# and an explicit caller-side `unsafe` capability. No header magic, implicit coercion,
# runtime reflection, or user-record ABI is claimed in this finite subset.
GPC07_FFI_DESIGN_CANDIDATES = [
    _h("H_EXPLICIT_EXTERN_C_EXACT_SCALARS_UNSAFE", 5, (5, 1, 5, 1, 5, 1)),
    _h("H_IMPLICIT_C_HEADER_IMPORT", 3, (4, 2, 3, 3, 4, 3), ("translation_failure", "alternative_mechanism")),
    _h("H_AUTOMATIC_ABI_COERCION", 2, (3, 2, 3, 4, 4, 4), ("toxicity_or_safety", "confounding", "off_target_effects")),
    _h("H_DYNAMIC_UNIVERSAL_FFI", 2, (2, 4, 3, 4, 5, 5), ("manufacturing_or_scaling", "evidence_quality", "replication_failure")),
]


def run_gpc07_ffi_design_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={
        "schema":"GPC07_FFI_DESIGN_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in GPC07_FFI_DESIGN_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[
            {"id":"e_gpc01","kind":"evidence","state":"VALID"},
            {"id":"e_gpc03","kind":"evidence","state":"VALID"},
            {"id":"e_gpc06","kind":"evidence","state":"VALID"},
        ],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc06"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"GPC07_FFI_DESIGN_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded FFI/ABI boundary selection under simplicity/understandability/speed/universality; finite R1 proves explicit C ABI Int/int64_t by-value calls only, not general C interoperability",
        "c220_sha256":sha,
        "selected":survivors[0] if len(survivors)==1 else None,
        "expected":"H_EXPLICIT_EXTERN_C_EXACT_SCALARS_UNSAFE",
        "selection_unique":survivors==["H_EXPLICIT_EXTERN_C_EXACT_SCALARS_UNSAFE"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
        "c220_quality_ok":quality.get("passed")==quality.get("total"),
    }


AFTER_GPC07_CANDIDATES = [
    _h("H_WASM_PORTABLE_BACKEND", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_OPTIMIZER_PERF_PROOFS", 4, (4, 2, 5, 1, 5, 2), ("confounding",)),
    _h("H_GPU_QUANTUM_RUNTIME", 3, (3, 4, 3, 3, 5, 4), ("manufacturing_or_scaling", "evidence_quality")),
]


def run_after_gpc07_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={
        "schema":"POST_GPC07_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in AFTER_GPC07_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[{"id":"e_gpc07","kind":"evidence","state":"VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc07"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    return {
        "schema":"POST_GPC07_NEXT_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded next-feasible gate selection after GPC-07; not a global optimum claim",
        "c220_sha256":sha,
        "selected_next":survivors[0] if len(survivors)==1 else None,
        "expected_next":"H_WASM_PORTABLE_BACKEND",
        "selection_unique":survivors==["H_WASM_PORTABLE_BACKEND"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
    }

# GPC-08: portable WebAssembly backend. R1 deliberately selects an independent
# CFG/SSA -> LLVM IR -> wasm32 freestanding path rather than recompiling the
# already-generated C11 backend, so cross-backend equivalence is informative.
GPC08_WASM_DESIGN_CANDIDATES = [
    _h("H_CFG_LLVM_WASM_FREESTANDING", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_C11_RECOMPILE_TO_WASM", 4, (5, 1, 3, 1, 4, 2), ("confounding",)),
    _h("H_WASI_RUNTIME_DEFAULT", 3, (4, 2, 4, 2, 4, 3), ("translation_failure", "alternative_mechanism")),
    _h("H_JS_TRANSLATION_BACKEND", 2, (3, 2, 3, 2, 3, 3), ("confounding", "translation_failure")),
]


def run_gpc08_wasm_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC08_WASM_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC08_WASM_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc07", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc07"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC08_WASM_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded portable-backend selection under simplicity/understandability/speed/universality; R1 proves a freestanding scalar CPU subset, not WASI/browser APIs or a complete Wasm language runtime",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_CFG_LLVM_WASM_FREESTANDING",
        "selection_unique": survivors == ["H_CFG_LLVM_WASM_FREESTANDING"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }


AFTER_GPC08_CANDIDATES = [
    _h("H_OPTIMIZER_PERF_PROOFS", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_GPU_QUANTUM_RUNTIME", 3, (3, 4, 3, 3, 5, 4), ("manufacturing_or_scaling", "evidence_quality")),
]


def run_after_gpc08_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC08_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC08_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc08", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]:
        h["dependency_root"] = "e_gpc08"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC08_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next-feasible gate selection after GPC-08; not a global optimum claim",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_OPTIMIZER_PERF_PROOFS",
        "selection_unique": survivors == ["H_OPTIMIZER_PERF_PROOFS"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

GPC09_OPTIMIZER_DESIGN_CANDIDATES = [
    _h("H_VERIFIED_LOCAL_SSA_SIMPLIFIER", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_TRUST_BACKEND_O2_ONLY", 4, (5, 1, 2, 3, 3, 3), ("confounding", "evidence_quality")),
    _h("H_GLOBAL_INLINING_CSE", 3, (3, 4, 3, 2, 5, 4), ("replication_failure", "alternative_mechanism")),
    _h("H_PROFILE_GUIDED_JIT", 2, (2, 5, 2, 4, 4, 5), ("manufacturing_or_scaling", "replication_failure", "evidence_quality")),
]


def run_gpc09_optimizer_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC09_OPTIMIZER_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC09_OPTIMIZER_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc08", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"] = "e_gpc08"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC09_OPTIMIZER_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded optimizer design selection; R1 prefers small independently verifiable SSA transforms and deterministic work metrics over trusting opaque backend optimization or claiming wall-clock speed universally",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_VERIFIED_LOCAL_SSA_SIMPLIFIER",
        "selection_unique": survivors == ["H_VERIFIED_LOCAL_SSA_SIMPLIFIER"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }


AFTER_GPC09_CANDIDATES = [
    _h("H_GPU_QUANTUM_RUNTIME", 5, (5, 1, 5, 0, 5, 1)),
]


def run_after_gpc09_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC09_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC09_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc09", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"] = "e_gpc09"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC09_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next gate selection after GPC-09",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_GPU_QUANTUM_RUNTIME",
        "selection_unique": survivors == ["H_GPU_QUANTUM_RUNTIME"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

# GPC-10: one explicit heterogeneous boundary rather than separate GPU/quantum
# surface languages or implicit auto-offload. Device-specific behavior lives behind
# replaceable adapters; the language contract owns domain/capability/ownership/effect laws.
GPC10_HETERO_DESIGN_CANDIDATES = [
    _h("H_UNIFIED_EXPLICIT_DOMAIN_CONTRACT", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_SEPARATE_GPU_QUANTUM_LANGUAGES", 3, (3, 4, 3, 2, 4, 4), ("alternative_mechanism", "manufacturing_or_scaling")),
    _h("H_IMPLICIT_AUTO_OFFLOAD", 2, (3, 2, 2, 4, 4, 5), ("confounding", "toxicity_or_safety", "evidence_quality")),
    _h("H_DYNAMIC_DEVICE_MAGIC", 2, (2, 4, 2, 4, 5, 5), ("replication_failure", "delivery_failure", "evidence_quality")),
]


def run_gpc10_heterogeneous_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "GPC10_HETERO_DESIGN_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in GPC10_HETERO_DESIGN_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc09", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"] = "e_gpc09"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    quality = c220.quality_suite(Path("."))
    return {
        "schema": "GPC10_HETERO_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded heterogeneous-runtime contract selection; proves one explicit domain/capability/ownership/effect envelope and deterministic reference adapters, not physical GPU/QPU equivalence, acceleration or vendor runtime support",
        "c220_sha256": sha,
        "selected": survivors[0] if len(survivors) == 1 else None,
        "expected": "H_UNIFIED_EXPLICIT_DOMAIN_CONTRACT",
        "selection_unique": survivors == ["H_UNIFIED_EXPLICIT_DOMAIN_CONTRACT"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }

# After General-Purpose Core R1, select the next production-foundation direction.
# This creates no new completion percentage until a separate finite R2 gate set is frozen.
AFTER_GPC10_CANDIDATES = [
    _h("H_VALUE_RECORDS_COLLECTIONS", 5, (5, 1, 5, 0, 5, 1)),
    _h("H_RESOURCE_FINALIZERS_IO", 4, (4, 2, 4, 1, 5, 2), ("alternative_mechanism",)),
    _h("H_PACKAGE_BUILD_TOOLING", 4, (4, 2, 5, 0, 4, 2), ("translation_failure",)),
    _h("H_ADVANCED_GENERIC_METAPROGRAMMING", 2, (3, 4, 3, 3, 4, 4), ("manufacturing_or_scaling", "evidence_quality")),
    _h("H_PHYSICAL_GPU_QPU_ADAPTERS", 2, (2, 5, 3, 4, 4, 5), ("delivery_failure", "replication_failure", "evidence_quality")),
]


def run_after_gpc10_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe = {
        "schema": "POST_GPC10_C220_UNIVERSE_R1",
        "hypotheses": [dict(x) for x in AFTER_GPC10_CANDIDATES],
        "experiments": [],
        "dependency_nodes": [{"id": "e_gpc10", "kind": "evidence", "state": "VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"] = "e_gpc10"
    result = c220.solve(universe, Path("."))
    survivors = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
    return {
        "schema": "POST_GPC10_NEXT_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded next production-foundation direction after completing General-Purpose Core R1; no R2 completion percentage is implied until a finite gate set is separately frozen",
        "c220_sha256": sha,
        "selected_next": survivors[0] if len(survivors) == 1 else None,
        "expected_next": "H_VALUE_RECORDS_COLLECTIONS",
        "selection_unique": survivors == ["H_VALUE_RECORDS_COLLECTIONS"],
        "status_by_hypothesis": result["status_by_hypothesis"],
        "details": result["details"],
        "global_optimum_claim": result["global_optimum_claim"],
    }

# Production Core R2 is a finite production-readiness foundation, not the end of language evolution.
# C220 compares bounded roadmap shapes; the selected roadmap minimizes user-visible mechanisms while
# preserving explicit runtime/resource boundaries and portable implementation leverage.
PRODUCTION_R2_GATES = [
    {"id":"PCR2-01","name":"value_records_fixed_arrays","depends":[],"goal":"ordinary aggregate data with value semantics, predictable inline layout and checked indexing"},
    {"id":"PCR2-02","name":"slices_dynamic_collections_allocator","depends":["PCR2-01"],"goal":"growable collections and borrowed views with explicit allocation/ownership rules"},
    {"id":"PCR2-03","name":"utf8_text_bytes","depends":["PCR2-01","PCR2-02"],"goal":"portable text/byte data without conflating bytes, scalars and user-visible characters"},
    {"id":"PCR2-04","name":"resource_finalizers_and_io","depends":["PCR2-02"],"goal":"deterministic files/sockets/resources integrated with ownership, effects and typed errors"},
    {"id":"PCR2-05","name":"iterators_for_and_collection_algorithms","depends":["PCR2-01","PCR2-02"],"goal":"one iterator law with for as syntax sugar rather than a second loop semantics"},
    {"id":"PCR2-06","name":"package_build_incremental_compilation","depends":["PCR2-01"],"goal":"reproducible packages, dependency graph and fast incremental builds"},
    {"id":"PCR2-07","name":"diagnostics_debug_metadata_tooling","depends":["PCR2-03","PCR2-06"],"goal":"human-readable errors, source/debug metadata and stable tooling interfaces"},
    {"id":"PCR2-08","name":"cross_platform_hardening_fuzzing_compatibility","depends":["PCR2-04","PCR2-05","PCR2-06","PCR2-07"],"goal":"production hardening across native/Wasm targets with fuzzing and compatibility gates"},
]

R2_ROADMAP_CANDIDATES = [
    _h("H_R2_BALANCED_VALUE_FIRST_8", 5, (5,1,5,0,5,1)),
    _h("H_R2_RUNTIME_FIRST", 3, (3,4,3,3,4,4), ("alternative_mechanism","translation_failure")),
    _h("H_R2_TOOLING_FIRST", 4, (4,2,5,1,3,2), ("translation_failure",)),
    _h("H_R2_METAPROGRAMMING_FIRST", 2, (3,5,3,4,4,5), ("manufacturing_or_scaling","evidence_quality")),
]


def run_production_r2_roadmap_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    universe={
        "schema":"PRODUCTION_R2_ROADMAP_C220_UNIVERSE_R1",
        "hypotheses":[dict(x) for x in R2_ROADMAP_CANDIDATES],
        "experiments":[],
        "dependency_nodes":[{"id":"e_gpc10","kind":"evidence","state":"VALID"}],
    }
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc10"
    result=c220.solve(universe,Path("."))
    survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"PRODUCTION_R2_ROADMAP_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded Production Core R2 roadmap selection under simplicity/understandability/speed/universality; not a production-completeness or global-optimum claim",
        "c220_sha256":sha,
        "selected":survivors[0] if len(survivors)==1 else None,
        "expected":"H_R2_BALANCED_VALUE_FIRST_8",
        "selection_unique":survivors==["H_R2_BALANCED_VALUE_FIRST_8"],
        "status_by_hypothesis":result["status_by_hypothesis"],
        "details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],
        "production_r2_gates":PRODUCTION_R2_GATES,
        "c220_quality_ok":quality.get("passed")==quality.get("total"),
    }

PCR201_DATA_DESIGN_CANDIDATES = [
    _h("H_VALUE_RECORDS_FIXED_INLINE_ARRAYS",5,(5,1,5,0,5,1)),
    _h("H_HEAP_VECTOR_FIRST",3,(3,4,4,3,5,4),("alternative_mechanism","manufacturing_or_scaling")),
    _h("H_REFERENCE_OBJECT_RECORDS",3,(3,3,4,3,3,3),("toxicity_or_safety","alternative_mechanism")),
    _h("H_DYNAMIC_MAP_AS_UNIVERSAL_RECORD",2,(2,4,3,4,4,5),("confounding","replication_failure","evidence_quality")),
]


def run_pcr201_data_design_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={"schema":"PCR201_DATA_DESIGN_C220_UNIVERSE_R1","hypotheses":[dict(x) for x in PCR201_DATA_DESIGN_CANDIDATES],"experiments":[],"dependency_nodes":[{"id":"e_gpc10","kind":"evidence","state":"VALID"}]}
    for h in universe["hypotheses"]: h["dependency_root"]="e_gpc10"
    result=c220.solve(universe,Path(".")); survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    quality=c220.quality_suite(Path("."))
    return {
        "schema":"PCR201_DATA_DESIGN_SELECTION_R1","authority_effect":"NONE",
        "scope":"bounded first Production Core R2 data-foundation selection; value records plus fixed inline checked arrays, not dynamic allocation or a global optimum claim",
        "c220_sha256":sha,"selected":survivors[0] if len(survivors)==1 else None,"expected":"H_VALUE_RECORDS_FIXED_INLINE_ARRAYS",
        "selection_unique":survivors==["H_VALUE_RECORDS_FIXED_INLINE_ARRAYS"],"status_by_hypothesis":result["status_by_hypothesis"],"details":result["details"],
        "global_optimum_claim":result["global_optimum_claim"],"c220_quality_ok":quality.get("passed")==quality.get("total"),
    }

AFTER_PCR201_CANDIDATES = [
    _h("H_SLICES_DYNAMIC_COLLECTIONS_ALLOCATOR",5,(5,1,5,1,5,2)),
    _h("H_UTF8_TEXT_BYTES",4,(4,2,5,1,5,2),("alternative_mechanism",)),
    _h("H_RESOURCE_FINALIZERS_IO",4,(4,3,4,2,5,3),("translation_failure",)),
    _h("H_PACKAGE_BUILD_INCREMENTAL",4,(4,3,4,1,4,3),("translation_failure",)),
]


def run_after_pcr201_selection() -> dict[str, Any]:
    c220,sha=_load_c220()
    universe={"schema":"POST_PCR201_C220_UNIVERSE_R1","hypotheses":[dict(x) for x in AFTER_PCR201_CANDIDATES],"experiments":[],"dependency_nodes":[{"id":"e_pcr201","kind":"evidence","state":"VALID"}]}
    for h in universe["hypotheses"]: h["dependency_root"]="e_pcr201"
    result=c220.solve(universe,Path(".")); survivors=[hid for hid,st in result["status_by_hypothesis"].items() if st=="SURVIVES"]
    return {"schema":"POST_PCR201_NEXT_SELECTION_R1","authority_effect":"NONE","scope":"bounded next Production Core R2 gate selection after value records/fixed arrays; not a global optimum claim","c220_sha256":sha,"selected_next":survivors[0] if len(survivors)==1 else None,"expected_next":"H_SLICES_DYNAMIC_COLLECTIONS_ALLOCATOR","selection_unique":survivors==["H_SLICES_DYNAMIC_COLLECTIONS_ALLOCATOR"],"status_by_hypothesis":result["status_by_hypothesis"],"details":result["details"],"global_optimum_claim":result["global_optimum_claim"]}
