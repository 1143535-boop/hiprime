from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from compiler_lab.own_language_e2e import compile_own_source, eval_source_ast_function
from compiler_lab.own_language_e2e_validation import run_own_language_e2e_validation


def test_e2e_validation_is_proved():
    r = run_own_language_e2e_validation()
    assert r["proved"] is True
    assert r["status"] == "PROVED"
    assert r["semantic_input_cases"] == 20
    assert r["compiled_executions"] >= 40
    assert r["mismatches"] == []
    assert r["ownership_metadata_preservation_ok"] is True
    assert r["boundary_rejections_ok"] is True
    assert r["lowering_corruption_test"]["ok"] is True


def test_ast_source_semantics_is_independent_entrypoint():
    src = """fn f(c: Bool, x: Int) -> Int {\n  mut y: Int = x\n  if c { y = y + 2 } else { y = y - 3 }\n  return y\n}\n"""
    r = compile_own_source(src, "ast_eval")
    assert r.accepted
    fn = r.frontend.module.functions[0]
    assert eval_source_ast_function(fn, {"c": True, "x": 5}) == 7
    assert eval_source_ast_function(fn, {"c": False, "x": 5}) == 2


def test_runtime_boundaries_do_not_false_pass():
    for src in [
        "fn f(x: Int) -> Int with async { return x }",
        "fn f(x: Int) -> Int requires clock { return x }",
        "fn f(x: Int) -> Int on quantum { return x }",
    ]:
        r = compile_own_source(src, "boundary")
        assert not r.accepted
        assert r.unsupported


def test_materialized_executable_builds_and_runs(tmp_path):
    import subprocess
    from compiler_lab.own_language_e2e import build_own_executable
    src = "fn plus(x: Int) -> Int { return x + 2 }"
    exe = tmp_path / "plus.out"
    c = tmp_path / "plus.c"
    result = build_own_executable(src, exe, source_name="plus.lang", emit_c=c)
    assert result["ok"] is True
    assert exe.is_file() and c.is_file()
    run = subprocess.run([str(exe), "5"], capture_output=True, text=True, timeout=10)
    assert run.returncode == 0
    assert "RESULT:I:7" in run.stdout
