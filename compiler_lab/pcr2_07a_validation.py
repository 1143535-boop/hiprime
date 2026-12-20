"""Finite read-only C220/C217 replay for reconstructed PCR2-07A diagnostics."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
from typing import Any

from .own_diagnostics import DIAGNOSTICS_SCHEMA, diagnose_own_sources
from .own_language import LexError, lex_own
from .own_language_program import compile_own_program
from .pcr2_05a_validation import _h, _load


def run() -> dict[str, Any]:
    c220, c220_hash = _load("c220_poly_scientific_solver.py")
    selection = c220.solve({
        "schema": "PCR207A_DIAGNOSTICS_SELECTION_R1",
        "hypotheses": [
            _h("H_ADDITIVE_STRUCTURED_SOURCE_DIAGNOSTICS", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_REPLACE_LEGACY_COMPILER_DIAGNOSTIC_FORMAT", 2, (3, 3, 4, 4, 2, 4), ("translation_failure",)),
            _h("H_INFER_LOCATIONS_FROM_MESSAGE_TEXT", 2, (2, 3, 4, 4, 2, 4), ("evidence_quality",)),
        ],
        "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"},
                             {"id": "e_pcr206", "kind": "evidence", "state": "VALID"}],
        "experiments": [],
    }, Path("."))
    survivors = [k for k, v in selection["status_by_hypothesis"].items() if v == "SURVIVES"]
    checks: dict[str, bool] = {"e_design": survivors == ["H_ADDITIVE_STRUCTURED_SOURCE_DIAGNOSTICS"]}

    lex = diagnose_own_sources({"bad.prime": "module app\n@"}, "app.main")
    d = lex["diagnostics"][0]
    checks["e_lexical_exact_location"] = (d["code"] == "LEX_ERROR" and d["span"] == {"line": 2, "column": 1, "end_line": 2, "end_column": 2})
    parse = diagnose_own_sources({"bad.prime": "module app\nexport fn main()->Int{return 1 + }"}, "app.main")
    d = parse["diagnostics"][0]
    checks["e_parser_exact_location"] = (d["code"] == "PARSE_ERROR" and d["span"] == {"line": 2, "column": 34, "end_line": 2, "end_column": 35})
    missing = diagnose_own_sources({"app.prime": "module app\nimport other.lib\nexport fn main()->Int{return 1}"}, "app.main")
    d = missing["diagnostics"][0]
    checks["e_import_token_location"] = (d["code"] == "UNRESOLVED_IMPORT" and d["span"] == {"line": 2, "column": 8, "end_line": 2, "end_column": 17})
    unresolved = diagnose_own_sources({"app.prime": "module app\nexport fn main()->Int{return absent}"}, "app.main")
    d = unresolved["diagnostics"][0]
    checks["e_unique_unresolved_name_location"] = (d["code"] == "UNRESOLVED_NAME" and d["span"] == {"line": 2, "column": 30, "end_line": 2, "end_column": 36})
    mismatch = diagnose_own_sources({"app.prime": "module app\nexport fn main()->Int{return true}"}, "app.main")
    checks["e_no_fabricated_semantic_span"] = any(d["code"] == "RETURN_TYPE_MISMATCH" and d["span"] is None for d in mismatch["diagnostics"])
    legacy = compile_own_program({"bad.prime": "module app\n@"}, "app.main").to_dict()
    checks["e_legacy_schema_stays_exact"] = (legacy["diagnostics"][0] == {"code": "LEX_ERROR", "severity": "error", "message": "unexpected character '@' at 2:1", "detail": {"source": "bad.prime"}})
    good = diagnose_own_sources({"app.prime": "module app\nexport fn main()->Int{return 7}"}, "app.main")
    checks["e_accepted_program_preserved"] = good["schema"] == DIAGNOSTICS_SCHEMA and good["accepted"] and not good["diagnostics"]

    c217, c217_hash = _load("c217_dependency_reasoner.py")
    nodes = [{"id": name, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"} for name, flag in checks.items()]
    nodes += [{"id": "r_pcr207a", "kind": "claim", "deps": list(checks), "rule_valid": True}]
    checker = c217.DependencyReasoner(nodes)
    status = checker.status("r_pcr207a")
    return {
        "schema": "PCR207A_DIAGNOSTIC_RECON_VALIDATION_R1", "status": status,
        "proved": status == "PROVED" and all(checks.values()),
        "evidence": checks, "selected": survivors,
        "c220_sha256": c220_hash, "c217_sha256": c217_hash,
        "blockers": checker.leaf_blockers("r_pcr207a"),
        "scope": "Additive parser/lexer/import/unresolved-name structured locations, stable codes, read-only JSON CLI. Other semantic and type errors may have span=null. No debug info in native/Wasm, no IDE/LSP protocol and no change to legacy compiler schema. Historical REV39 not recovered.",
    }


def main() -> None:
    print(json.dumps(run(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
