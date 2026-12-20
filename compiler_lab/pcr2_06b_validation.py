"""Finite PCR2-06B object cache replay with read-only local C220/C217."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .module_objects import build_local_package_incremental
from .pcr2_05a_validation import _h, _load

CONTRACT = "PCR2-06B_SCALAR_MODULE_OBJECT_CACHE_RECON_R1"


def run() -> dict[str, Any]:
    c220, c220_hash = _load("c220_poly_scientific_solver.py")
    selected = c220.solve({
        "schema": "PCR206B_OBJECT_BUILD_SELECTION_R1",
        "hypotheses": [
            _h("H_MODULE_OBJECTS_PUBLIC_ABI", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_WHOLE_PROGRAM_REBUILD_ALWAYS", 2, (3, 3, 3, 1, 2, 4), ("translation_failure",)),
            _h("H_REUSE_OBJECTS_ON_SOURCE_HASH_ONLY", 1, (2, 2, 4, 5, 2, 4), ("evidence_quality", "replication_failure")),
        ],
        "experiments": [],
        "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"}],
    }, Path("."))
    survivors = [k for k, v in selected["status_by_hypothesis"].items() if v == "SURVIVES"]
    evidence: dict[str, bool] = {"e_analyzer_selection": survivors == ["H_MODULE_OBJECTS_PUBLIC_ABI"]}
    events: dict[str, Any] = {}
    with tempfile.TemporaryDirectory(prefix="prime-pcr206b-") as temp:
        folder = Path(temp)
        lib, app, manifest, exe = (folder / n for n in ("lib.prime", "app.prime", "pkg.json", "app.out"))
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
        app.write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
        manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                        "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")

        def value() -> int | None:
            if not exe.exists():
                return None
            process = subprocess.run([str(exe)], text=True, capture_output=True, timeout=10)
            if process.returncode or "RESULT:I:" not in process.stdout:
                return None
            return int(process.stdout.split("RESULT:I:", 1)[1].splitlines()[0])

        first = build_local_package_incremental(manifest, exe)
        evidence["e_first_link"] = first.get("ok", False) and first.get("rebuilt_modules") == ["lib", "app"] and value() == 12
        warm = build_local_package_incremental(manifest, exe)
        evidence["e_warm_reuse"] = warm.get("ok", False) and warm.get("reused_modules") == ["lib", "app"] and value() == 12
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
        impl = build_local_package_incremental(manifest, exe)
        evidence["e_body_change_reuses_caller"] = (
            impl.get("ok", False) and impl.get("rebuilt_modules") == ["lib"]
            and impl.get("reused_modules") == ["app"] and value() == 13
            and first.get("module_public_abi", {}).get("lib") == impl.get("module_public_abi", {}).get("lib")
        )
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n"
                       "export fn added(x:Bool)->Bool{return x}\n", encoding="utf-8")
        changed_abi = build_local_package_incremental(manifest, exe)
        evidence["e_public_abi_invalidates_caller"] = (
            changed_abi.get("ok", False) and changed_abi.get("rebuilt_modules") == ["lib", "app"]
            and changed_abi.get("module_public_abi", {}).get("lib") != impl.get("module_public_abi", {}).get("lib")
            and value() == 13
        )
        if changed_abi.get("ok"):
            Path(changed_abi["module_objects"]["lib"]).write_bytes(b"corrupt")
        repaired = build_local_package_incremental(manifest, exe)
        evidence["e_sha256_corruption_rebuilt"] = (
            repaired.get("ok", False) and repaired.get("rebuilt_modules") == ["lib"]
            and repaired.get("reused_modules") == ["app"] and value() == 13
        )
        events = {"cold": first.get("rebuilt_modules"), "warm": warm.get("reused_modules"),
                  "body_edit": impl.get("rebuilt_modules"), "abi_edit": changed_abi.get("rebuilt_modules"),
                  "corruption_repair": repaired.get("rebuilt_modules")}

    c217, c217_hash = _load("c217_dependency_reasoner.py")
    nodes = [{"id": key, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"}
             for key, flag in evidence.items()]
    nodes.extend([
        {"id": "e_pcr206a", "kind": "evidence", "state": "VALID"},
        {"id": "r_pcr206b_scalar_objects", "kind": "claim", "deps": ["e_pcr206a", *evidence.keys()], "rule_valid": True},
    ])
    r = c217.DependencyReasoner(nodes)
    status = r.status("r_pcr206b_scalar_objects")
    return {"schema": "PCR206B_VALIDATION_R1", "contract": CONTRACT,
            "scope": "Only local sequential C11 object caching for scalar Int/Bool/Void CPU functions, no FFI or non-scalar runtime values. Full frontend/CFG replay on every build. No cross-platform, concurrent-cache or full PCR2-06 claim.",
            "selected": survivors, "c220_sha256": c220_hash, "c217_sha256": c217_hash,
            "evidence": evidence, "events": events, "status": status,
            "blockers": r.leaf_blockers("r_pcr206b_scalar_objects"),
            "proved": status == "PROVED" and all(evidence.values())}


def main() -> None:
    print(json.dumps(run(), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
