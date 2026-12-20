"""PCR2-06E finite pinning evidence through vendored read-only C220/C217."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .module_objects import build_local_package_incremental
from .package_build import build_local_package
from .pcr2_05a_validation import _h, _load
from .toolchain_pin import write_native_toolchain_pin


def run() -> dict[str, Any]:
    c220, c220_hash = _load("c220_poly_scientific_solver.py")
    selection = c220.solve({
        "schema": "PCR206E_PINNED_NATIVE_TOOLCHAIN_SELECTION_R1",
        "hypotheses": [
            _h("H_EXPLICIT_BINARY_VERSION_TARGET_PIN", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_PATH_ONLY_COMPILER_PIN", 2, (3, 3, 3, 3, 3, 3), ("evidence_quality",)),
            _h("H_UNPINNED_CACHE_ONLY", 1, (2, 2, 4, 5, 2, 4), ("replication_failure",)),
        ],
        "experiments": [], "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"},
                                                {"id": "e_pcr206d", "kind": "evidence", "state": "VALID"}],
    }, Path("."))
    survivors = [k for k, v in selection["status_by_hypothesis"].items() if v == "SURVIVES"]
    checks: dict[str, bool] = {"e_analyzer_selection": survivors == ["H_EXPLICIT_BINARY_VERSION_TARGET_PIN"]}
    cc = shutil.which("cc")
    checks["e_compiler_available"] = cc is not None
    if cc:
        with tempfile.TemporaryDirectory(prefix="prime-pcr206e-") as temp:
            root = Path(temp)
            (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
            (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
            manifest = root / "prime-package.json"
            manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                            "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
            pin, exe = root / "compiler-pin.json", root / "main.out"
            recorded = write_native_toolchain_pin(cc, pin)
            cold = build_local_package_incremental(manifest, exe, compiler=cc, toolchain_pin=pin)
            warm = build_local_package_incremental(manifest, exe, compiler=cc, toolchain_pin=pin)
            checks["e_capture_and_cold"] = bool(recorded.get("ok") and cold.get("ok") and cold.get("rebuilt_modules") == ["lib", "app"])
            checks["e_warm_checked_cache"] = bool(warm.get("ok") and warm.get("reused_modules") == ["lib", "app"]
                                                    and warm.get("toolchain_pin_sha256") == recorded.get("identity_sha256"))
            before = exe.read_bytes() if exe.exists() else b""
            fake = json.loads(pin.read_text(encoding="utf-8"))
            fake["target"] += "-modified"
            pin.write_text(json.dumps(fake), encoding="utf-8")
            rejected = build_local_package_incremental(manifest, exe, compiler=cc, toolchain_pin=pin)
            checks["e_drift_rejected_before_publish"] = (rejected.get("error") == "toolchain_drift"
                                                          and exe.is_file() and exe.read_bytes() == before)
            unpinned = build_local_package_incremental(manifest, root / "unpinned.out", compiler=cc)
            legacy = build_local_package(manifest, root / "whole.out", compiler=cc)
            checks["e_existing_interfaces_preserved"] = bool(unpinned.get("ok") and legacy.get("ok"))
            checks["e_native_result"] = (subprocess.run([str(exe)], text=True, capture_output=True, timeout=10).stdout.find("RESULT:I:12") >= 0)
    c217, c217_hash = _load("c217_dependency_reasoner.py")
    nodes = [{"id": key, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"} for key, flag in checks.items()]
    nodes.append({"id": "r_pcr206e_native_pin", "kind": "claim", "deps": list(checks), "rule_valid": True})
    r = c217.DependencyReasoner(nodes)
    status = r.status("r_pcr206e_native_pin")
    return {"schema": "PCR206E_RECOVERY_VALIDATION_R1", "status": status,
            "proved": status == "PROVED" and all(checks.values()), "evidence": checks,
            "selection": survivors, "c220_sha256": c220_hash, "c217_sha256": c217_hash,
            "blockers": r.leaf_blockers("r_pcr206e_native_pin"),
            "scope": "Explicit same-host native C11 executable path/bytes/version/target and compile flags; opt-in only, not a hermetic build or security attestation"}


def main() -> None:
    print(json.dumps(run(), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
