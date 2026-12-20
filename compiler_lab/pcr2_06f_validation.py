"""PCR2-06F finite lockfile evidence using vendored read-only C220/C217."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .module_objects import build_local_package_incremental
from .package_build import build_local_package
from .package_lock import create_local_package_lock
from .pcr2_05a_validation import _h, _load


def run() -> dict[str, Any]:
    c220, c220_hash = _load("c220_poly_scientific_solver.py")
    selection = c220.solve({
        "schema": "PCR206F_SOURCE_TOOLCHAIN_BACKEND_LOCK_SELECTION_R1",
        "hypotheses": [
            _h("H_LOCAL_SOURCE_DAG_TOOLCHAIN_BACKEND_LOCK", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_BINARY_COMPILER_HASH_ONLY", 2, (3, 3, 3, 3, 3, 3), ("evidence_quality",)),
            _h("H_UNPINNED_SOURCE_DEPENDENCIES", 1, (2, 2, 4, 5, 2, 4), ("replication_failure",)),
        ],
        "experiments": [], "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"},
                                               {"id": "e_pcr206e", "kind": "evidence", "state": "VALID"}],
    }, Path("."))
    survivors = [k for k, v in selection["status_by_hypothesis"].items() if v == "SURVIVES"]
    checks: dict[str, bool] = {"e_analyzer_selection": survivors == ["H_LOCAL_SOURCE_DAG_TOOLCHAIN_BACKEND_LOCK"]}
    cc = shutil.which("cc")
    checks["e_compiler_available"] = cc is not None
    if cc:
        with tempfile.TemporaryDirectory(prefix="prime-pcr206f-") as temp:
            root = Path(temp)
            (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
            (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
            manifest = root / "prime-package.json"
            manifest.write_text(json.dumps({"schema": "PRIME_LOCAL_PACKAGE_R1", "entry": "app.main",
                                            "modules": {"lib": "lib.prime", "app": "app.prime"}}), encoding="utf-8")
            lock, exe = root / "prime.lock.json", root / "app.out"
            captured = create_local_package_lock(manifest, lock, compiler=cc)
            cold = build_local_package_incremental(manifest, exe, compiler=cc, lockfile=lock)
            warm = build_local_package_incremental(manifest, exe, compiler=cc, lockfile=lock)
            checks["e_capture_and_cold"] = bool(captured.get("ok") and cold.get("ok")
                                                  and cold.get("rebuilt_modules") == ["lib", "app"])
            checks["e_pinned_object_reuse"] = bool(warm.get("ok") and warm.get("reused_modules") == ["lib", "app"]
                                                    and warm.get("package_lock_sha256") == captured.get("lockfile_sha256"))
            whole = build_local_package(manifest, root / "whole.out", compiler=cc, lockfile=lock)
            checks["e_pinned_whole_program"] = bool(whole.get("ok") and whole.get("package_lock_sha256") == captured.get("lockfile_sha256"))
            before = exe.read_bytes() if exe.exists() else b""
            (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
            rejected = build_local_package_incremental(manifest, exe, compiler=cc, lockfile=lock)
            checks["e_source_drift_preserves_executable"] = (rejected.get("error") == "package_lock_drift" and exe.read_bytes() == before)
            legacy = build_local_package(manifest, root / "legacy.out", compiler=cc)
            checks["e_previous_legacy_build"] = bool(legacy.get("ok") and "package_lock_sha256" not in legacy)
            checks["e_native_result"] = (subprocess.run([str(exe)], text=True, capture_output=True, timeout=10).stdout.find("RESULT:I:12") >= 0)
    c217, c217_hash = _load("c217_dependency_reasoner.py")
    nodes = [{"id": key, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"} for key, flag in checks.items()]
    nodes.append({"id": "r_pcr206f_local_lockfile", "kind": "claim", "deps": list(checks), "rule_valid": True})
    r = c217.DependencyReasoner(nodes)
    status = r.status("r_pcr206f_local_lockfile")
    return {"schema": "PCR206F_RECOVERY_VALIDATION_R1", "status": status,
            "proved": status == "PROVED" and all(checks.values()), "evidence": checks,
            "selected": survivors, "c220_sha256": c220_hash, "c217_sha256": c217_hash,
            "blockers": r.leaf_blockers("r_pcr206f_local_lockfile"),
            "scope": "Same-host local source/import DAG, exact manifest bytes, native C toolchain and Python/backend identity; not hermetic, cross-host byte-for-byte, signed provenance or general external ABI"}


def main() -> None:
    print(json.dumps(run(), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
