"""Reproducible bounded RC1 installer and installed CLI acceptance test."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile
from typing import Any

from compiler_lab.canon import verify_manifest
from compiler_lab.pcr2_05a_validation import _h, _load


def run(root: Path | None = None) -> dict[str, Any]:
    root = (root or Path(__file__).resolve().parent).resolve()
    c220, sha220 = _load("c220_poly_scientific_solver.py")
    selection = c220.solve({
        "schema": "PRIME_RC1_INSTALL_SELECTION_R1",
        "hypotheses": [
            _h("H_FULL_SOURCE_ISOLATED_OFFLINE_INSTALL", 5, (5, 1, 5, 0, 5, 1)),
            _h("H_ARCHIVE_ONLY_WITHOUT_INSTALL_ENTRY", 1, (2, 4, 3, 3, 2, 4), ("translation_failure",)),
            _h("H_REWRITE_COMPILER_FOR_RELEASE", 1, (2, 4, 3, 4, 1, 4), ("replication_failure",)),
        ],
        "experiments": [],
        "dependency_nodes": [{"id": "e_pcr202", "kind": "evidence", "state": "VALID"}],
    }, root)
    selected = [k for k, v in selection["status_by_hypothesis"].items() if v == "SURVIVES"]
    checks = {"e_design": selected == ["H_FULL_SOURCE_ISOLATED_OFFLINE_INSTALL"],
              "e_source_manifest": verify_manifest(root)[0]}
    env = os.environ.copy()
    env.pop("PYTHONHOME", None)
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"

    def proc(args, cwd, *, expect_success=True, run_env=None):
        p = subprocess.run([str(x) for x in args], cwd=cwd, env=run_env or env,
                           text=True, capture_output=True, timeout=60)
        if expect_success and p.returncode != 0:
            raise RuntimeError(f"command failed: {args!r}\n{p.stdout}\n{p.stderr}")
        return p

    with tempfile.TemporaryDirectory(prefix="prime-rc1-") as temp:
        base = Path(temp)
        target = base / "installation with spaces"
        work = base / "workspace"
        shutil.copytree(root / "examples/rc1_quickstart", work)
        install_cmd = [sys.executable, root / "install_prime.py", "--prefix", target]
        proc(install_cmd, work)
        prime = target / "bin/prime"
        checks["e_installed_manifest"] = verify_manifest(target / "source")[0]
        checks["e_isolated_venv"] = proc([
            target / "venv/bin/python", "-I", "-c",
            "import sys,importlib.util; print(sys.prefix != sys.base_prefix and importlib.util.find_spec('pip') is None)"
        ], work).stdout.strip() == "True"
        state = json.loads((root / "CANON/CURRENT_STATE.json").read_text(encoding="utf-8"))
        expected_version = state.get("development_release", {}).get("launcher_version", "Prime 0.1.0rc1 (RECON REV42)")
        checks["e_version_and_help"] = (
            proc([prime, "--version"], work).stdout.strip() == expected_version
            and "own-program-compile" in proc([prime, "--help"], work).stdout
        )
        # A poisoned PYTHONPATH cannot replace the installed compiler under -I.
        poison = base / "poison"
        poison.mkdir()
        (poison / "compiler_lab.py").write_text("raise RuntimeError('wrong compiler')\n", encoding="utf-8")
        poison_env = {**env, "PYTHONPATH": str(poison)}

        def cli(*args):
            return json.loads(proc([prime, *args], work, run_env=poison_env).stdout)

        def native_result(name: str) -> str:
            return proc([work / name], work).stdout

        for compiler in ("cc", "clang"):
            output = "hello-" + compiler
            r = cli("own-program-compile", "hello.prime", "--entry", "hello.main", "--exe", output, "--compiler", compiler)
            checks["e_native_" + compiler] = r.get("ok") is True and "RESULT:I:12\n" in native_result(output)
        lock = cli("own-package-lock", "prime-package.json", "--compiler", "cc", "--lockfile", "prime.lock.json")
        package = ("own-package-build", "prime-package.json", "--exe", "app.out", "--compiler", "cc", "--incremental", "--lockfile", "prime.lock.json")
        cold = cli(*package)
        warm = cli(*package)
        checks["e_package_lock_cold_warm"] = (lock.get("ok") is True and cold.get("ok") is True and warm.get("ok") is True
            and cold.get("rebuilt_modules") == ["lib", "app"] and warm.get("reused_modules") == ["lib", "app"]
            and not warm.get("rebuilt_modules") and "RESULT:I:12\n" in native_result("app.out"))
        before = hashlib.sha256((work / "app.out").read_bytes()).hexdigest()
        (work / "lib.prime").write_text("module lib\nexport fn inc(x:Int)->Int{return x+2}\n", encoding="utf-8")
        drift = cli(*package)
        checks["e_lock_drift_preserves_binary"] = (drift.get("ok") is False and before == hashlib.sha256((work / "app.out").read_bytes()).hexdigest())
        shutil.copy2(root / "examples/rc1_quickstart/lib.prime", work / "lib.prime")
        good = cli("own-diagnostics", "app.prime", "lib.prime", "--entry", "app.main")
        (work / "bad.prime").write_text("module bad\n@", encoding="utf-8")
        bad = cli("own-diagnostics", "bad.prime", "--entry", "bad.main")
        checks["e_diagnostics"] = (good.get("accepted") is True and bad.get("accepted") is False
                                    and bad["diagnostics"][0]["code"] == "LEX_ERROR")
        mapping = cli("own-debug-map", "app.prime", "lib.prime", "--entry", "app.main", "--emit-c", "app.c")
        checks["e_debug_map"] = (mapping.get("complete") is True and len(mapping["functions"]) == 2
            and mapping["generated_c_sha256"] == hashlib.sha256((work / "app.c").read_bytes()).hexdigest())
        wasm = cli("own-program-wasm", "scalar.prime", "--entry", "scalar.main", "--wasm", "scalar.wasm")
        js = 'WebAssembly.instantiate(require("fs").readFileSync("scalar.wasm")).then(x=>console.log(x.instance.exports.own_entry(20n).toString()))'
        checks["e_wasm_node"] = wasm.get("ok") is True and proc(["node", "-e", js], work).stdout.strip() == "41"
        initial = prime.read_bytes()
        refusal = proc(install_cmd, work, expect_success=False)
        checks["e_existing_install_preserved"] = refusal.returncode != 0 and initial == prime.read_bytes() and verify_manifest(target / "source")[0]
        # Modify a disposable copy, not the original source or valid install.
        corrupt = base / "corrupt"
        shutil.copytree(target / "source", corrupt)
        with (corrupt / "examples/rc1_quickstart/hello.prime").open("a", encoding="utf-8") as fp:
            fp.write("\n@\n")
        reject_target = base / "rejected"
        refusal = proc([sys.executable, corrupt / "install_prime.py", "--prefix", reject_target], work, expect_success=False)
        checks["e_tampered_distribution_rejected"] = refusal.returncode != 0 and "manifest verification failed" in refusal.stderr and not reject_target.exists()
        checks["e_source_manifest_after"] = verify_manifest(root)[0]
    c217, sha217 = _load("c217_dependency_reasoner.py")
    nodes = [{"id": k, "kind": "evidence", "state": "VALID" if v else "UNKNOWN"} for k, v in checks.items()]
    claim = "r_prime_rc1_clean_install"
    nodes.append({"id": claim, "kind": "claim", "deps": list(checks), "rule_valid": True})
    reasoner = c217.DependencyReasoner(nodes)
    status = reasoner.status(claim)
    return {"schema": "PRIME_RC1_CLEAN_INSTALL_VALIDATION_R1", "status": status,
            "proved": status == "PROVED" and all(checks.values()), "evidence": checks,
            "selected": selected, "c220_sha256": sha220, "c217_sha256": sha217,
            "blockers": reasoner.leaf_blockers(claim),
            "environment": {"os": platform.system(), "architecture": platform.machine(), "python": platform.python_version(),
                "cc": proc(["cc", "--version"], root).stdout.splitlines()[0],
                "clang": proc(["clang", "--version"], root).stdout.splitlines()[0], "node": proc(["node", "--version"], root).stdout.strip()},
            "scope": "Offline source install in a new local prefix and fresh venv without pip, original compiler API, installed CLI smoke from independent workspace on Linux; not clean OS/VM, Windows/macOS or arbitrary programs."}


if __name__ == "__main__":
    report = run()
    print(json.dumps(report, indent=2, ensure_ascii=False))
    sys.exit(0 if report["proved"] else 1)
