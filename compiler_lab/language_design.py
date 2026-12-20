from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
from pathlib import Path
from typing import Any

# C220 was authored as a generic finite hypothesis/Pareto selector with scientific
# rubric names. Revision 8 uses it only through the explicit mapping below.
C220_FIELD_MAPPING = {
    "evidence_maturity": "compatibility with already verified compiler-core evidence",
    "translational_distance": "distance from the current proven semantic core (lower is better)",
    "falsifiability": "deterministic testability of the semantic rule",
    "toxicity_uncertainty": "risk of hidden/unsafe semantic behavior (lower is better)",
    "specificity": "precision/unambiguity of the semantic contract",
    "critical_unknowns": "number/severity of unresolved semantic assumptions (lower is better)",
}

ATTACK_MAPPING = {
    "causal_failure": "rule does not compose into deterministic program meaning",
    "confounding": "meaning depends on hidden context or implicit behavior",
    "toxicity_or_safety": "memory/data-race/authority safety risk",
    "adaptive_resistance": "poor evolvability under future backends/hardware",
    "population_heterogeneity": "semantics fragment across execution domains/platforms",
    "translation_failure": "cannot lower cleanly into the verified compiler core",
    "off_target_effects": "operation can create untracked side effects",
    "delivery_failure": "requires hidden runtime machinery to preserve meaning",
    "manufacturing_or_scaling": "compiler/runtime complexity scales poorly",
    "evidence_quality": "weak deterministic evidence in the current lab",
    "replication_failure": "meaning is difficult to reproduce across backends",
    "alternative_mechanism": "a simpler candidate preserves the same guarantees",
}


def _all_attacks(*hits: str) -> dict[str, str]:
    return {k: ("HIT" if k in hits else "CLEAR") for k in ATTACK_MAPPING}


def _h(hid: str, *, support: int, scores: tuple[int,int,int,int,int,int], hits: tuple[str,...]=()) -> dict[str, Any]:
    em, td, fals, tu, spec, unk = scores
    return {
        "id": hid,
        "support": support,
        "attack_checks": _all_attacks(*hits),
        "dependency_root": "r_verified_analyzer_core",
        "evidence_maturity": em,
        "translational_distance": td,
        "falsifiability": fals,
        "toxicity_uncertainty": tu,
        "specificity": spec,
        "critical_unknowns": unk,
    }


# Each universe is intentionally separate: C220 Pareto comparison is only meaningful
# among alternatives solving the same semantic problem.
CANDIDATE_GROUPS: dict[str, dict[str, Any]] = {
    "values_types": {
        "winner": "H_STATIC_VALUE_ADT",
        "hypotheses": [
            _h("H_STATIC_VALUE_ADT", support=5, scores=(5,0,5,0,5,0)),
            _h("H_REFERENCE_MANAGED_DEFAULT", support=3, scores=(4,2,4,2,4,2), hits=("confounding","delivery_failure","off_target_effects")),
            _h("H_DYNAMIC_UNIFIED", support=3, scores=(2,4,3,2,2,4), hits=("translation_failure","evidence_quality","replication_failure")),
        ],
    },
    "ownership": {
        "winner": "H_READ_MUT_TAKE",
        "hypotheses": [
            _h("H_READ_MUT_TAKE", support=5, scores=(5,0,5,0,5,0)),
            _h("H_LIFETIME_SURFACE", support=4, scores=(4,2,5,0,4,2), hits=("manufacturing_or_scaling","alternative_mechanism")),
            _h("H_ARC_GC_DEFAULT", support=4, scores=(4,2,4,1,3,2), hits=("delivery_failure","off_target_effects","alternative_mechanism")),
        ],
    },
    "effects_authority": {
        "winner": "H_EFFECT_CAPABILITY_SPLIT",
        "hypotheses": [
            _h("H_EFFECT_CAPABILITY_SPLIT", support=5, scores=(5,0,5,0,5,0)),
            _h("H_MIXED_ANNOTATION_MODEL", support=3, scores=(3,2,4,2,3,2), hits=("confounding","off_target_effects")),
            _h("H_IMPLICIT_EFFECTS", support=2, scores=(2,4,2,4,1,4), hits=("confounding","toxicity_or_safety","off_target_effects","replication_failure")),
        ],
    },
    "errors": {
        "winner": "H_TYPED_THROW_EFFECT",
        "hypotheses": [
            _h("H_TYPED_THROW_EFFECT", support=5, scores=(5,0,5,0,5,0)),
            _h("H_RESULT_ONLY", support=4, scores=(4,1,5,0,4,1), hits=("alternative_mechanism",)),
            _h("H_UNCHECKED_EXCEPTIONS", support=2, scores=(2,3,3,3,2,3), hits=("confounding","off_target_effects","replication_failure")),
        ],
    },
    "concurrency": {
        "winner": "H_STRUCTURED_ISOLATED",
        "hypotheses": [
            _h("H_STRUCTURED_ISOLATED", support=5, scores=(5,0,5,0,5,0)),
            _h("H_ACTOR_ONLY", support=4, scores=(4,2,4,1,4,2), hits=("translation_failure","alternative_mechanism")),
            _h("H_THREADS_LOCKS", support=3, scores=(4,2,4,4,3,3), hits=("toxicity_or_safety","confounding","replication_failure")),
        ],
    },
    "execution_domains": {
        "winner": "H_EXPLICIT_DOMAIN_TRANSFER",
        "hypotheses": [
            _h("H_EXPLICIT_DOMAIN_TRANSFER", support=5, scores=(5,0,5,0,5,0)),
            _h("H_TRANSPARENT_ACCELERATOR", support=3, scores=(2,3,2,2,2,4), hits=("confounding","translation_failure","replication_failure")),
            _h("H_SEPARATE_DOMAIN_LANGUAGES", support=4, scores=(4,4,5,0,5,2), hits=("population_heterogeneity","manufacturing_or_scaling","alternative_mechanism")),
        ],
    },
    "generics": {
        "winner": "H_PARAMETRIC_CONSTRAINTS",
        "hypotheses": [
            _h("H_PARAMETRIC_CONSTRAINTS", support=4, scores=(4,1,5,0,5,1)),
            _h("H_TEMPLATE_CODE_INJECTION", support=3, scores=(3,3,3,2,3,3), hits=("confounding","manufacturing_or_scaling","replication_failure")),
            _h("H_DYNAMIC_ERASURE", support=3, scores=(2,3,3,1,2,3), hits=("translation_failure","evidence_quality")),
        ],
    },
    "modules": {
        "winner": "H_EXPLICIT_MODULE_BOUNDARY",
        "hypotheses": [
            _h("H_EXPLICIT_MODULE_BOUNDARY", support=4, scores=(4,1,5,0,5,1)),
            _h("H_GLOBAL_NAMESPACE", support=2, scores=(2,3,3,2,2,3), hits=("confounding","manufacturing_or_scaling","replication_failure")),
            _h("H_IMPLICIT_RUNTIME_INIT", support=2, scores=(2,3,2,2,2,4), hits=("confounding","off_target_effects","replication_failure","delivery_failure")),
        ],
    },
}


def _load_c220():
    p = Path(__file__).resolve().parent / "vendor" / "c220_poly_scientific_solver.py"
    spec = importlib.util.spec_from_file_location("prime_c220_readonly_language_design", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()


def _universe(group: dict[str, Any]) -> dict[str, Any]:
    deps = [
        {"id":"e_analyzer_core_r7","kind":"evidence","state":"VALID"},
        {"id":"r_verified_analyzer_core","kind":"claim","deps":["e_analyzer_core_r7"],"rule_valid":True},
    ]
    return {
        "schema":"LANGUAGE_DESIGN_C220_UNIVERSE_R1",
        "hypotheses":group["hypotheses"],
        "experiments":[],
        "dependency_nodes":deps,
    }


def run_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    rows: dict[str, Any] = {}
    all_ok = True
    quality = c220.quality_suite(Path("."))
    for name, group in CANDIDATE_GROUPS.items():
        result = c220.solve(_universe(group), Path("."))
        winner = group["winner"]
        survivor_ids = [hid for hid, st in result["status_by_hypothesis"].items() if st == "SURVIVES"]
        ok = result["status_by_hypothesis"].get(winner) == "SURVIVES" and survivor_ids == [winner]
        all_ok &= ok
        rows[name] = {
            "expected_selected": winner,
            "selected": survivor_ids[0] if len(survivor_ids) == 1 else None,
            "selection_unique": ok,
            "status_by_hypothesis": result["status_by_hypothesis"],
            "details": result["details"],
            "dominance_engine": result["dominance_engine"],
            "global_optimum_claim": result["global_optimum_claim"],
        }
    return {
        "schema":"LANGUAGE_DESIGN_SELECTION_R1",
        "authority_effect":"NONE",
        "scope":"bounded design ranking inside explicit per-problem candidate universes; not a global optimum claim",
        "c220_sha256":sha,
        "c220_field_mapping":C220_FIELD_MAPPING,
        "attack_mapping":ATTACK_MAPPING,
        "groups":rows,
        "all_groups_uniquely_selected":all_ok,
        "c220_quality":quality,
        "c220_quality_ok":quality.get("passed") == quality.get("total"),
    }
