"""PCR2-06D bounded read-only C220/C217 concurrency evidence on POSIX."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .pcr2_05a_validation import _h, _load


def run() -> dict[str, Any]:
    c220, c220_digest = _load("c220_poly_scientific_solver.py")
    selected = c220.solve({
        "schema": "PCR206D_CACHE_WRITER_SELECTION_R1",
        "hypotheses": [
            _h("H_OS_LOCK_HELD_THROUGH_SNAPSHOT", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_ATOMIC_OBJECT_ONLY_NO_LOCK", 2, (3, 3, 3, 4, 3, 3), ("evidence_quality",)),
            _h("H_EXISTENCE_ONLY_LOCKFILE", 1, (2, 2, 4, 5, 2, 4), ("replication_failure",)),
        ],
        "experiments": [], "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"}],
    }, Path("."))
    survivors = [k for k, v in selected["status_by_hypothesis"].items() if v == "SURVIVES"]
    ev: dict[str, bool] = {"e_analyzer_selection": survivors == ["H_OS_LOCK_HELD_THROUGH_SNAPSHOT"],
                           "e_posix_host": os.name == "posix"}
    if os.name == "posix":
        with tempfile.TemporaryDirectory(prefix="prime-pcr206d-") as temp:
            root = Path(temp)
            (root / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+1}\n", encoding="utf-8")
            (root / "app.prime").write_text("module app\nimport lib\nexport fn main()->Int{return lib.inc(11)}\n", encoding="utf-8")
            manifest = root / "prime-package.json"
            manifest.write_text(json.dumps({"schema":"PRIME_LOCAL_PACKAGE_R1", "entry":"app.main",
                                            "modules":{"lib":"lib.prime", "app":"app.prime"}}), encoding="utf-8")
            exe = root / "app.out"
            script = ("import json,sys; from pathlib import Path; "
                      "from compiler_lab.module_objects import build_local_package_incremental as b; "
                      "print(json.dumps(b(Path(sys.argv[1]), Path(sys.argv[2]))))")
            argv = [sys.executable, "-c", script, str(manifest), str(exe)]
            one = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            two = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            a_out, _ = one.communicate(timeout=50)
            b_out, _ = two.communicate(timeout=50)
            results = [json.loads(a_out), json.loads(b_out)] if one.returncode == two.returncode == 0 else []
            ev["e_concurrent_build_success"] = len(results) == 2 and all(r.get("ok") for r in results)
            ev["e_one_cold_one_warm"] = (ev["e_concurrent_build_success"]
                                        and sorted(len(r["rebuilt_modules"]) for r in results) == [0, 2])
            if ev["e_concurrent_build_success"]:
                final = json.loads((root / ".prime-build-cache" / "last-incremental-build.json").read_text())
                ev["e_snapshot_and_link_consistent"] = (
                    results[0]["module_keys"] == results[1]["module_keys"]
                    and final["source_sha256"] == results[0]["graph"]["source_sha256"]
                    and subprocess.run([str(exe)], text=True, capture_output=True, timeout=10).stdout.find("RESULT:I:12") >= 0
                )
            else:
                ev["e_snapshot_and_link_consistent"] = False
    else:
        ev.update({"e_concurrent_build_success": False, "e_one_cold_one_warm": False,
                   "e_snapshot_and_link_consistent": False})
    c217, c217_digest = _load("c217_dependency_reasoner.py")
    nodes = [{"id": key, "kind": "evidence", "state": "VALID" if flag else "UNKNOWN"} for key, flag in ev.items()]
    nodes.append({"id": "r_pcr206d_posix_writer_lock", "kind": "claim", "deps": list(ev), "rule_valid": True})
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status("r_pcr206d_posix_writer_lock")
    return {"schema": "PCR206D_RECOVERY_VALIDATION_R1", "status": status,
            "proved": status == "PROVED" and all(ev.values()), "evidence": ev,
            "selected": survivors, "c220_sha256": c220_digest, "c217_sha256": c217_digest,
            "blockers": reasoner.leaf_blockers("r_pcr206d_posix_writer_lock"),
            "scope": "Host POSIX two-process same-cache writing and final snapshot; no independent Windows, network filesystem, hostile cache or cross-target proof"}


def main() -> None:
    print(json.dumps(run(), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
