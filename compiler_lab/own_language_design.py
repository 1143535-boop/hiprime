from __future__ import annotations
from .invariants import require as _require

import hashlib
import importlib.util
from pathlib import Path
from typing import Any

# R9 uses PRIME C220 only as a bounded deterministic selector. The field names are
# inherited from C220; the mapping below defines their syntax-design meaning.
FIELD_MAPPING = {
    "evidence_maturity": "compatibility with the frozen semantic contract and verified core",
    "translational_distance": "extra lowering complexity introduced by the notation (lower is better)",
    "falsifiability": "deterministic parser/testability of the syntax",
    "toxicity_uncertainty": "risk that notation hides semantic authority or meaning (lower is better)",
    "specificity": "syntactic unambiguity and locality",
    "critical_unknowns": "unresolved parsing/teaching assumptions (lower is better)",
}

ATTACKS = [
    "causal_failure", "confounding", "toxicity_or_safety", "adaptive_resistance",
    "population_heterogeneity", "translation_failure", "off_target_effects",
    "delivery_failure", "manufacturing_or_scaling", "evidence_quality",
    "replication_failure", "alternative_mechanism",
]


def _attacks(*hits: str) -> dict[str, str]:
    return {x: ("HIT" if x in hits else "CLEAR") for x in ATTACKS}


def _h(hid: str, support: int, scores: tuple[int,int,int,int,int,int], hits: tuple[str,...]=()) -> dict[str, Any]:
    em, td, fals, risk, spec, unk = scores
    return {
        "id": hid, "support": support, "attack_checks": _attacks(*hits),
        "dependency_root": "r_language_semantic_contract_r1",
        "evidence_maturity": em, "translational_distance": td, "falsifiability": fals,
        "toxicity_uncertainty": risk, "specificity": spec, "critical_unknowns": unk,
    }


CANDIDATE_GROUPS: dict[str, dict[str, Any]] = {
    "block_structure": {
        "winner": "H_BRACES_BLOCKS",
        "hypotheses": [
            _h("H_BRACES_BLOCKS", 5, (5,0,5,0,5,0)),
            _h("H_INDENT_BLOCKS", 4, (4,2,4,1,4,2), ("replication_failure", "alternative_mechanism")),
            _h("H_END_BLOCKS", 3, (4,1,5,0,4,1), ("alternative_mechanism",)),
        ],
    },
    "binding_syntax": {
        "winner": "H_DEFAULT_BINDING_MUT_MODIFIER",
        "hypotheses": [
            # x: Int = 1 / mut x: Int = 1. Inferred declarations use x := 1 / mut x := 1.
            _h("H_DEFAULT_BINDING_MUT_MODIFIER", 5, (5,0,5,0,5,0)),
            _h("H_LET_VAR_PAIR", 4, (5,1,5,0,4,1), ("alternative_mechanism",)),
            _h("H_MUTABLE_DEFAULT", 2, (2,3,4,3,3,3), ("confounding", "toxicity_or_safety")),
        ],
    },
    "ownership_params": {
        "winner": "H_MODE_PREFIX_READ_IMPLICIT",
        "hypotheses": [
            _h("H_MODE_PREFIX_READ_IMPLICIT", 5, (5,0,5,0,5,0)),
            _h("H_MODE_SUFFIX", 3, (3,2,4,1,3,2), ("translation_failure", "alternative_mechanism")),
            _h("H_LIFETIME_SURFACE", 2, (3,4,4,1,3,4), ("manufacturing_or_scaling", "alternative_mechanism")),
        ],
    },
    "effects_authority_domain": {
        "winner": "H_KEYWORD_CLAUSES",
        "hypotheses": [
            # with async, io, throw E | requires network | on gpu
            _h("H_KEYWORD_CLAUSES", 5, (5,0,5,0,5,0)),
            _h("H_ATTRIBUTE_ANNOTATIONS", 4, (4,2,5,1,4,2), ("confounding", "alternative_mechanism")),
            _h("H_SYMBOL_EFFECT_ROW", 3, (4,1,5,0,4,2), ("evidence_quality", "alternative_mechanism")),
        ],
    },
    "statement_boundary": {
        "winner": "H_NEWLINE_OPTIONAL_SEMICOLON",
        "hypotheses": [
            _h("H_NEWLINE_OPTIONAL_SEMICOLON", 5, (5,0,5,0,5,0)),
            _h("H_MANDATORY_SEMICOLON", 4, (5,1,5,0,5,1), ("alternative_mechanism",)),
            _h("H_WHITESPACE_FREE_INFERENCE", 2, (2,3,2,2,2,4), ("confounding", "replication_failure")),
        ],
    },
}


def _load_c220():
    p = Path(__file__).resolve().parent / "vendor" / "c220_poly_scientific_solver.py"
    spec = importlib.util.spec_from_file_location("prime_c220_readonly_frontend_design", p)
    mod = importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    return mod, hashlib.sha256(p.read_bytes()).hexdigest()


def _universe(group: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": "OWN_LANGUAGE_FRONTEND_C220_UNIVERSE_R1",
        "hypotheses": group["hypotheses"], "experiments": [],
        "dependency_nodes": [
            {"id":"e_language_semantic_contract_r1","kind":"evidence","state":"VALID"},
            {"id":"r_language_semantic_contract_r1","kind":"claim","deps":["e_language_semantic_contract_r1"],"rule_valid":True},
        ],
    }


def run_frontend_design_selection() -> dict[str, Any]:
    c220, sha = _load_c220()
    quality = c220.quality_suite(Path("."))
    groups: dict[str, Any] = {}
    all_ok = True
    for name, group in CANDIDATE_GROUPS.items():
        r = c220.solve(_universe(group), Path("."))
        survivors = [hid for hid, st in r["status_by_hypothesis"].items() if st == "SURVIVES"]
        expected = group["winner"]
        ok = survivors == [expected]
        all_ok &= ok
        groups[name] = {
            "expected_selected": expected,
            "selected": survivors[0] if len(survivors) == 1 else None,
            "selection_unique": ok,
            "status_by_hypothesis": r["status_by_hypothesis"],
            "details": r["details"],
            "dominance_engine": r["dominance_engine"],
            "global_optimum_claim": r["global_optimum_claim"],
        }
    return {
        "schema": "OWN_LANGUAGE_FRONTEND_DESIGN_SELECTION_R1",
        "authority_effect": "NONE",
        "scope": "bounded syntax ranking under the frozen semantic contract; no global aesthetics/optimality claim",
        "c220_sha256": sha,
        "c220_field_mapping": FIELD_MAPPING,
        "groups": groups,
        "all_groups_uniquely_selected": all_ok,
        "c220_quality": quality,
        "c220_quality_ok": quality.get("passed") == quality.get("total"),
    }
