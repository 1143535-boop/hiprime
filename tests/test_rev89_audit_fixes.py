"""REV89 audit regressions: optimizer must keep trapping arithmetic; threads include is platform-correct."""
import sys
from pathlib import Path
import tempfile
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compiler_lab.own_language_program import (compile_own_program, eval_cfg_program, eval_ast_program,
    compile_program_artifact, run_program_binary, available_program_compilers, _threads_include_lines)
from compiler_lab.optimizer import optimize_program_report

DEAD = "module dead\nexport fn main(x:Int)->Int {\n    unused:Int = x * x\n    return 1\n}\n"


def _trap(fn, rep, args):
    try:
        fn(rep, args); return False
    except OverflowError:
        return True


def test_optimizer_keeps_dead_overflowing_multiplication():
    rep = compile_own_program({"dead": DEAD}, "dead.main"); assert rep.accepted
    opt, info = optimize_program_report(rep); assert opt is not None, info
    big = {"x": 4294967296}
    assert _trap(eval_ast_program, rep, big) and _trap(eval_cfg_program, rep, big)
    assert _trap(eval_cfg_program, opt, big), "optimized CFG dropped an INT64_OVERFLOW trap"
    assert eval_cfg_program(opt, {"x": 3}) == 1
    cc = available_program_compilers(1)
    if cc:
        with tempfile.TemporaryDirectory() as td:
            comp = compile_program_artifact(opt.artifact, cc[0], Path(td)); assert comp["ok"], comp
            b = run_program_binary(comp, opt, big)
            assert not b["ok"] and "INT64_OVERFLOW" in b["stderr"]


def test_optimizer_still_folds_safe_constants():
    src = "module k\nexport fn main(x:Int)->Int {\n    a:Int = 2 * 3\n    unused:Int = 4 + 5\n    return x + a\n}\n"
    rep = compile_own_program({"k": src}, "k.main"); opt, _ = optimize_program_report(rep)
    assert eval_cfg_program(opt, {"x": 1}) == 7


def test_threads_include_is_platform_correct():
    lines = _threads_include_lines(True)
    assert "#include <threads.h>" in lines
    if sys.platform != "darwin":
        assert lines == ["#include <threads.h>"] == _threads_include_lines(False)
    else:
        assert "#include <pthread.h>" in lines and _threads_include_lines(False) == []
        assert not any("pthread_mutex" in x for x in lines)
