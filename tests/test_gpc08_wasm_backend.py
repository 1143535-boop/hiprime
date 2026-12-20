from pathlib import Path
import tempfile

from compiler_lab.gpc08_validation import run_gpc08_validation
from compiler_lab.wasm_backend import build_own_program_wasm, run_wasm_cases


def test_gpc08_validation_proves_finite_wasm_subset():
    r = run_gpc08_validation()
    assert r["proved"], r
    assert r["semantic_input_cases"] == 20
    assert r["wasm_executions"] == 20
    assert r["mismatches"] == []
    assert r["negative_cases_ok"]
    assert r["mutation_test"]["ok"]


def test_user_wasm_build_path_materializes_real_module():
    src = {"app.lang": """module app
export fn main(x:Int)->Int { return x * 2 + 1 }
"""}
    with tempfile.TemporaryDirectory(prefix="gpc08_cli_") as td:
        wasm = Path(td) / "app.wasm"
        ll = Path(td) / "app.ll"
        out = build_own_program_wasm(src, "app.main", wasm, optimization="0", emit_llvm=ll)
        assert out["ok"], out
        assert wasm.read_bytes()[:4] == b"\x00asm"
        assert ll.is_file()
        run = run_wasm_cases(wasm, [[5]])
        assert run["ok"], run
        assert run["results"] == [11]
        assert run["imports"] == []
