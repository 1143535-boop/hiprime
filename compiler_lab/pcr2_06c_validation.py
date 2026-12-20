"""PCR2-06C bounded public ABI header/baseline validation using read-only C220/C217."""
from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .module_objects import build_local_package_incremental
from .package_build import build_local_package
from .pcr2_05a_validation import _h, _load


def run() -> dict[str, Any]:
    c220, c220_hash = _load("c220_poly_scientific_solver.py")
    selection = c220.solve({
        "schema": "PCR206C_ABI_HEADER_SELECTION_R1",
        "hypotheses": [
            _h("H_EMITTED_C11_ABI_AND_BASELINE", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_OPAQUE_UNCHECKED_ABI_HASH", 2, (3, 3, 3, 3, 3, 3), ("evidence_quality",)),
            _h("H_SOURCE_HASH_ONLY_INTERFACE", 1, (2, 2, 4, 5, 2, 4), ("replication_failure",)),
        ],
        "experiments": [],
        "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"},
                             {"id": "e_pcr206b", "kind": "evidence", "state": "VALID"}],
    }, Path("."))
    survivors = [k for k, v in selection["status_by_hypothesis"].items() if v == "SURVIVES"]
    checks: dict[str, bool] = {"e_analyzer_selection": survivors == ["H_EMITTED_C11_ABI_AND_BASELINE"]}
    with tempfile.TemporaryDirectory(prefix="prime-pcr206c-") as temp:
        folder = Path(temp)
        lib = folder / "lib.prime"
        app = folder / "app.prime"
        pkg = folder / "prime-package.json"
        exe = folder / "app.out"
        abi_dir = folder / "baseline"
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
        app.write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
        pkg.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                  "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
        first = build_local_package_incremental(pkg, exe, abi_dir=abi_dir)
        abi = json.loads((abi_dir / "prime-abi.json").read_text(encoding="utf-8")) if first.get("ok") else {}
        checks["e_header_manifest_emitted"] = (
            first.get("ok", False) and abi.get("schema") == "PRIME_SCALAR_C11_PUBLIC_ABI_R1"
            and abi["modules"]["lib"]["public_abi_sha256"] == first["module_public_abi"]["lib"]
            and "extern int64_t own_lib_inc(int64_t);" in (abi_dir / "modules" / "lib.h").read_text()
        )
        cc_ok = False
        if first.get("ok"):
            probe = folder / "probe.c"
            probe.write_text('#include "modules/lib.h"\nint main(void){return own_lib_inc(11)==12?0:1;}\n', encoding="utf-8")
            native = folder / "probe.out"
            compile_result = subprocess.run([first["compiler"], "-std=c11", "-Werror", "-I", str(abi_dir),
                                             str(probe), first["module_objects"]["lib"], "-o", str(native)],
                                            capture_output=True, text=True, timeout=30)
            if compile_result.returncode == 0:
                cc_ok = subprocess.run([str(native)], capture_output=True, text=True, timeout=10).returncode == 0
        checks["e_native_header_consumption"] = cc_ok
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n"
                       "export fn added(x:Bool)->Bool{return x}\n", encoding="utf-8")
        additional = build_local_package_incremental(pkg, exe, abi_baseline=abi_dir / "prime-abi.json", abi_dir=folder / "new")
        checks["e_additive_export_compatible"] = additional.get("ok", False)
        baseline_add = folder / "new"
        with_add = additional
        # Force a binary-breaking but otherwise valid exported signature change.
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n"
                       "export fn added(x:Int)->Int{return x}\n", encoding="utf-8")
        before = exe.read_bytes() if exe.exists() else None
        incompatible = build_local_package_incremental(pkg, exe, abi_baseline=baseline_add / "prime-abi.json")
        checks["e_incompatible_export_rejected"] = (
            bool(with_add.get("ok")) and incompatible.get("error") == "abi_incompatible"
            and ("changed signature lib.added" in incompatible.get("incompatibilities", [])
                 or "removed export lib.added" in incompatible.get("incompatibilities", []))
            and exe.read_bytes() == before
        )
        lib.write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
        legacy = build_local_package(pkg, folder / "legacy.out")
        checks["e_legacy_preserved"] = legacy.get("ok", False)

    c217, c217_hash = _load("c217_dependency_reasoner.py")
    nodes = [{"id": key, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"}
             for key, flag in checks.items()]
    nodes.extend([
        {"id": "e_pcr206b", "kind": "evidence", "state": "VALID"},
        {"id": "r_pcr206c_public_abi", "kind": "claim", "deps": ["e_pcr206b", *checks.keys()], "rule_valid": True},
    ])
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status("r_pcr206c_public_abi")
    return {"schema": "PCR206C_RECOVERY_VALIDATION_R1", "status": status,
            "scope": "Same-platform finite scalar C11 public headers, exact signature baseline, native linking; no cross-compiler, general FFI, concurrent writer or full PCR2-06 proof.",
            "c220_selected": survivors, "c220_sha256": c220_hash, "c217_sha256": c217_hash,
            "evidence": checks, "blockers": reasoner.leaf_blockers("r_pcr206c_public_abi"),
            "proved": status == "PROVED" and all(checks.values())}


def main() -> None:
    print(json.dumps(run(), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
