from __future__ import annotations
from .invariants import require as _require

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from .effect import check_effect_program
from .ownership import check_ownership_events
from .language_design import run_design_selection

CONTRACT_SCHEMA = "LANGUAGE_SEMANTIC_CONTRACT_R1"

REQUIRED_SELECTIONS = {
    "values_types":"H_STATIC_VALUE_ADT",
    "ownership":"H_READ_MUT_TAKE",
    "effects_authority":"H_EFFECT_CAPABILITY_SPLIT",
    "errors":"H_TYPED_THROW_EFFECT",
    "concurrency":"H_STRUCTURED_ISOLATED",
    "execution_domains":"H_EXPLICIT_DOMAIN_TRANSFER",
    "generics":"H_PARAMETRIC_CONSTRAINTS",
    "modules":"H_EXPLICIT_MODULE_BOUNDARY",
}


@dataclass
class ContractDiagnostic:
    code: str
    message: str
    detail: dict[str, Any]


def load_contract(root: Path | None = None) -> dict[str, Any]:
    root = root or Path(__file__).resolve().parents[1]
    return json.loads((root / "LANGUAGE_SEMANTIC_CONTRACT_R1.json").read_text(encoding="utf-8"))


def _shape_checks(c: dict[str, Any]) -> tuple[list[ContractDiagnostic], dict[str, bool]]:
    d: list[ContractDiagnostic] = []
    checks: dict[str, bool] = {}
    checks["schema"] = c.get("schema") == CONTRACT_SCHEMA
    checks["surface_syntax_unfrozen"] = c.get("surface_syntax") == "UNFROZEN"
    checks["immutable_default"] = c.get("values_types",{}).get("binding_default") == "immutable"
    checks["no_null"] = c.get("values_types",{}).get("absence") == "Option<T>"
    checks["ownership_modes"] = c.get("ownership",{}).get("parameter_modes") == ["read","mut","take"]
    checks["read_default"] = c.get("ownership",{}).get("default_mode") == "read"
    checks["effects_caps_separate"] = c.get("effects",{}).get("capabilities_are_effects") is False
    checks["pure_default"] = c.get("effects",{}).get("default") == "pure"
    checks["typed_errors"] = c.get("errors",{}).get("recoverable_model") == "typed throw:E effect"
    checks["structured_concurrency"] = c.get("concurrency",{}).get("default") == "structured"
    checks["domains"] = c.get("execution_domains",{}).get("domains") == ["cpu","gpu","quantum"]
    checks["explicit_domain_transfer"] = c.get("execution_domains",{}).get("cross_domain_transfer") == "explicit"
    checks["parametric_generics"] = c.get("generics",{}).get("model") == "parametric constraints"
    checks["explicit_modules"] = c.get("modules",{}).get("imports") == "explicit" and c.get("modules",{}).get("visibility_default") == "private"
    laws = c.get("laws",[])
    ids = [x.get("id") for x in laws if isinstance(x,dict)]
    checks["law_ids_unique"] = len(ids) >= 16 and len(ids) == len(set(ids)) and all(isinstance(x,str) and x.startswith("LSC-") for x in ids)
    checks["law_statements_present"] = all(isinstance(x.get("statement"),str) and x["statement"].strip() for x in laws if isinstance(x,dict))
    for name, ok in checks.items():
        if not ok:
            d.append(ContractDiagnostic("CONTRACT_SHAPE", f"contract invariant failed: {name}", {"check":name}))
    return d, checks


def _engine_compatibility() -> dict[str, Any]:
    # Ownership laws: immutable mutation is rejected; explicit take consumes; use-after-take is rejected.
    own_immutable = check_ownership_events([
        {"op":"declare","name":"x","mutable":False},
        {"op":"mutate","name":"x"},
    ], "semantic-contract-immutable")
    own_take = check_ownership_events([
        {"op":"declare","name":"x","mutable":True},
        {"op":"read","name":"x"},
        {"op":"take","name":"x"},
        {"op":"read","name":"x"},
    ], "semantic-contract-take")
    own_codes_imm = [x.code for x in own_immutable.diagnostics]
    own_codes_take = [x.code for x in own_take.diagnostics]

    # Effect laws: pure cannot hide IO; typed throw can be handled; cross-domain authority must transfer.
    pure_hidden_io = check_effect_program({"functions":[
        {"name":"leaf","effects":["io"],"capabilities":[],"domain":"cpu","ops":[{"effect":"io"}],"calls":[]},
        {"name":"top","effects":[],"capabilities":[],"domain":"cpu","ops":[],"calls":[{"callee":"leaf"}]},
    ]}, "semantic-contract-pure")
    handled_error = check_effect_program({"functions":[
        {"name":"leaf","effects":["throw:E"],"capabilities":[],"domain":"cpu","ops":[{"effect":"throw:E"}],"calls":[]},
        {"name":"top","effects":[],"capabilities":[],"domain":"cpu","ops":[],"calls":[{"callee":"leaf","handles":["throw:E"]}]},
    ]}, "semantic-contract-error")
    q_missing = check_effect_program({"functions":[
        {"name":"q","effects":[],"capabilities":["quantum-access"],"domain":"quantum","ops":[],"calls":[]},
        {"name":"top","effects":[],"capabilities":["quantum-access"],"domain":"cpu","ops":[],"calls":[{"callee":"q","transfer":"quantum"}]},
    ]}, "semantic-contract-domain-missing")
    q_ok = check_effect_program({"functions":[
        {"name":"q","effects":[],"capabilities":["quantum-access"],"domain":"quantum","ops":[],"calls":[]},
        {"name":"top","effects":[],"capabilities":["quantum-access"],"domain":"cpu","ops":[],"calls":[{"callee":"q","transfer":"quantum","transfer_capabilities":["quantum-access"]}]},
    ]}, "semantic-contract-domain-ok")

    checks = {
        "immutable_mutation_rejected":"MUTATE_IMMUTABLE" in own_codes_imm,
        "take_consumes_and_use_after_move_rejected":"USE_AFTER_MOVE" in own_codes_take,
        "hidden_io_rejected":not pure_hidden_io.accepted and any(x.code == "MISSING_EFFECT_DECL" for x in pure_hidden_io.diagnostics),
        "typed_error_handler_eliminates_propagation":handled_error.accepted,
        "cross_domain_capability_must_transfer":not q_missing.accepted and any(x.code == "CAPABILITY_NOT_TRANSFERRED" for x in q_missing.diagnostics),
        "cross_domain_explicit_transfer_accepted":q_ok.accepted,
    }
    return {
        "checks":checks,
        "proved":all(checks.values()),
        "ownership_diagnostics":{"immutable":own_codes_imm,"take":own_codes_take},
        "effect_diagnostics":{
            "hidden_io":[x.code for x in pure_hidden_io.diagnostics],
            "handled_error":[x.code for x in handled_error.diagnostics],
            "domain_missing":[x.code for x in q_missing.diagnostics],
            "domain_ok":[x.code for x in q_ok.diagnostics],
        },
    }


def validate_language_semantic_contract(root: Path | None = None) -> dict[str, Any]:
    from .self_audit import verify_analyzer_core
    return _validate_language_semantic_contract(root, verify_analyzer_core())

def _validate_language_semantic_contract(root: Path | None, analyzer_core_ok: bool) -> dict[str, Any]:
    root = root or Path(__file__).resolve().parents[1]
    contract = load_contract(root)
    diagnostics, shape = _shape_checks(contract)
    selection = run_design_selection()
    selected = {k:v.get("selected") for k,v in selection["groups"].items()}
    selection_ok = selection["all_groups_uniquely_selected"] and selection.get("c220_quality_ok") and selected == REQUIRED_SELECTIONS
    engine = _engine_compatibility()

    # C217 dependency proof for the contract freeze itself.
    import importlib.util
    reasoner_path = Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py"
    spec = importlib.util.spec_from_file_location("prime_c217_language_contract", reasoner_path)
    mod = importlib.util.module_from_spec(spec); _require((spec and spec.loader)); spec.loader.exec_module(mod)
    evidence = {
        "e_contract_shape": all(shape.values()),
        "e_bounded_design_selection": selection_ok,
        "e_engine_compatibility": engine["proved"],
        "e_analyzer_core": analyzer_core_ok,
    }
    nodes = [{"id":k,"kind":"evidence","state":"VALID" if v else "UNKNOWN"} for k,v in evidence.items()]
    nodes += [
        {"id":"r_language_semantic_contract_r1","kind":"claim","deps":list(evidence),"rule_valid":True},
    ]
    r = mod.DependencyReasoner(nodes)
    status = r.status("r_language_semantic_contract_r1")
    if not selection_ok:
        diagnostics.append(ContractDiagnostic("DESIGN_SELECTION", "bounded C220 selection did not uniquely match the frozen choices", {"selected":selected,"required":REQUIRED_SELECTIONS}))
    if not engine["proved"]:
        diagnostics.append(ContractDiagnostic("ENGINE_COMPATIBILITY", "frozen semantic laws are inconsistent with an already verified core engine", engine))
    if not analyzer_core_ok:
        diagnostics.append(ContractDiagnostic("ANALYZER_CORE", "Fresh analyzer-core proof is not PROVED", {}))

    return {
        "schema":"LANGUAGE_SEMANTIC_CONTRACT_VALIDATION_R1",
        "authority_effect":"NONE",
        "claim_scope":"internal consistency and project-constraint fit of the frozen semantic contract; not proof of global language optimality or full implementation",
        "contract_status":status,
        "proved":status == "PROVED" and not diagnostics,
        "shape_checks":shape,
        "bounded_design_selection":selection,
        "engine_compatibility":engine,
        "prior_analyzer_core_proved":analyzer_core_ok,
        "dependency_blockers":r.leaf_blockers("r_language_semantic_contract_r1"),
        "dependency_witness":r.witness_path("r_language_semantic_contract_r1"),
        "diagnostics":[asdict(x) for x in diagnostics],
    }
