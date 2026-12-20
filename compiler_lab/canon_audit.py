from __future__ import annotations
from .invariants import require as _require
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from .canon import structural_checks


def _load_reasoner(prime_src: Path | None = None):
    p = (prime_src / "core" / "c217_dependency_reasoner.py") if prime_src is not None else (Path(__file__).resolve().parent / "vendor" / "c217_dependency_reasoner.py")
    spec = importlib.util.spec_from_file_location("prime_c217_readonly_canon", p)
    mod = importlib.util.module_from_spec(spec)
    _require((spec and spec.loader))
    spec.loader.exec_module(mod)
    return mod.DependencyReasoner, hashlib.sha256(p.read_bytes()).hexdigest()


def audit(project_root: Path, prime_src: Path | None = None) -> dict:
    checks = structural_checks(project_root)
    Reasoner, sha = _load_reasoner(prime_src)

    evidence_map = {
        "e_required_packet": checks.get("required_files", False),
        "e_parseable_state": checks.get("parseable_state", False),
        "e_revision_consistency": checks.get("revision_positive", False) and checks.get("revision_consistent", False) and checks.get("revision_log_monotonic", False),
        "e_append_only_identity": checks.get("stable_unique_ids", False) and checks.get("supersedes_resolves", False),
        "e_explicit_claim_states": checks.get("claim_states_valid", False) and checks.get("decision_states_valid", False),
        "e_chat_independent": checks.get("chat_independent", False),
        "e_prime_isolation": checks.get("prime_read_only", False),
        "e_next_task": checks.get("next_task_present", False),
        "e_authority_order": checks.get("authority_order_present", False),
        "e_save_protocol": checks.get("save_prompt_enforces_append_only", False),
        "e_resume_protocol": checks.get("handoff_prompt_has_read_order", False),
        "e_manifest_integrity": checks.get("manifest_integrity", False),
    }
    nodes = [{"id": k, "kind": "evidence", "state": "VALID" if v else "UNKNOWN"} for k, v in evidence_map.items()]
    nodes += [
        {"id": "r_state_reconstructable", "kind": "claim", "deps": ["e_required_packet", "e_parseable_state", "e_revision_consistency", "e_next_task", "e_authority_order"], "rule_valid": True},
        {"id": "r_history_append_protocol", "kind": "claim", "deps": ["e_append_only_identity", "e_explicit_claim_states", "e_save_protocol"], "rule_valid": True},
        {"id": "r_transfer_integrity", "kind": "claim", "deps": ["e_manifest_integrity", "e_resume_protocol", "e_prime_isolation"], "rule_valid": True},
        {"id": "r_cross_chat_continuity", "kind": "claim", "deps": ["r_state_reconstructable", "r_history_append_protocol", "r_transfer_integrity", "e_chat_independent"], "rule_valid": True},
        {"id": "r_canonical_save", "kind": "claim", "deps": ["r_cross_chat_continuity", "e_manifest_integrity"], "rule_valid": True},
    ]
    r = Reasoner(nodes)
    roots = ["r_state_reconstructable", "r_history_append_protocol", "r_transfer_integrity", "r_cross_chat_continuity", "r_canonical_save"]
    return {
        "schema": "LANGUAGE_PROJECT_CANON_AUDIT_V1",
        "authority_effect": "NONE",
        "prime_source_mode": "READ_ONLY_IMPORT",
        "prime_reasoner_sha256": sha,
        "structural_checks": checks,
        "results": {root: {"status": r.status(root), "blockers": r.leaf_blockers(root), "witness": r.witness_path(root)} for root in roots},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--prime")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    report = audit(Path(args.project), Path(args.prime) if args.prime else None)
    Path(args.out).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"schema": report["schema"], "results": report["results"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
