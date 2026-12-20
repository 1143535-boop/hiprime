"""REV90: truncating / and %, bitwise & | ^; identical across AST, Semantic IR, CFG, optimized CFG and C11."""
import sys, tempfile
from pathlib import Path
import pytest
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from compiler_lab.own_language_program import (compile_own_program, eval_ast_program, eval_semantic_program,
    eval_cfg_program, compile_program_artifact, run_program_binary, available_program_compilers)
from compiler_lab.optimizer import optimize_program_report
from compiler_lab import research_math as R

MIN = -(1 << 63)
SRC = "module t\nexport fn main(a:Int, b:Int)->Int {\n  return a %s b\n}\n"
CASES = [("/", 7, 2, 3), ("/", -7, 2, -3), ("/", 7, -2, -3), ("%", -7, 2, -1), ("%", 7, -2, 1),
         ("&", -1, 12, 12), ("|", 8, 3, 11), ("^", 5, 3, 6), ("/", MIN, 1, MIN), ("%", MIN, 3, -2),
         ("/", 1, 0, "trap"), ("%", 1, 0, "trap"), ("/", MIN, -1, "trap"), ("%", MIN, -1, "trap"),
         ("<<", 1, 62, 1 << 62), ("<<", 1, 63, MIN), ("<<", -1, 1, -2), ("<<", 3, 64, "trap"), ("<<", 3, -1, "trap"),
         (">>", -8, 1, -4), (">>", -1, 63, -1), (">>", MIN, 63, -1), (">>", 1024, 3, 128), (">>", 5, 64, "trap")]


def _all(rep, args):
    out = []
    for f in (eval_ast_program, eval_semantic_program, eval_cfg_program):
        try: out.append(f(rep, args))
        except ArithmeticError: out.append("trap")
    return out


@pytest.mark.parametrize("op,a,b,want", CASES)
def test_division_and_bitwise_agree(op, a, b, want):
    rep = compile_own_program({"t": SRC % op}, "t.main"); assert rep.accepted, rep.to_dict()["diagnostics"]
    opt, _ = optimize_program_report(rep); assert opt is not None
    args = {"a": a, "b": b}
    assert _all(rep, args) == [want] * 3
    try: oc = eval_cfg_program(opt, args)
    except ArithmeticError: oc = "trap"
    assert oc == want
    cc = available_program_compilers(1)
    if cc:
        with tempfile.TemporaryDirectory() as td:
            for r in (rep, opt):
                comp = compile_program_artifact(r.artifact, cc[0], Path(td)); assert comp["ok"], comp
                bres = run_program_binary(comp, r, args)
                got = bres["result"] if bres["ok"] else "trap"
                assert got == want, (op, a, b, bres)
                if want == "trap":
                    assert ("SHIFT_RANGE" if op in ("<<", ">>") else "DIV_ZERO" if b == 0 else "INT64_OVERFLOW") in bres["stderr"]


def test_constant_division_by_zero_is_not_folded_away():
    src = "module t\nexport fn main(a:Int)->Int {\n  z:Int = 1 / 0\n  return a\n}\n"
    rep = compile_own_program({"t": src}, "t.main"); opt, _ = optimize_program_report(rep)
    with pytest.raises(ArithmeticError):
        eval_cfg_program(opt, {"a": 1})


def test_hypercube_library_matches_research_math():
    files = ["cube", "cubemain"]
    srcs = {m: (ROOT / "examples/rev90_apps" / f"{m}.prime").read_text() for m in files}
    rep = compile_own_program(srcs, "cubemain.main"); assert rep.accepted
    n = 1 << 6; v = [x % 7 - 3 for x in range(n)]
    def chk(w):
        acc = 0
        for t in w:
            x = acc * 31 + t; q = abs(x) // 1000000007; q = q if x >= 0 else -q; acc = x - 1000000007 * q
        return acc
    assert eval_cfg_program(rep, {"d": 6, "mode": 0}) == chk(R.walsh(v))
    assert eval_cfg_program(rep, {"d": 6, "mode": 1}) == chk(R.mobius(v))
    assert eval_cfg_program(rep, {"d": 6, "mode": 2}) == sum(bin(x ^ (x // 3)).count("1") for x in range(n))


def test_nested_generic_closing_still_parses():
    from compiler_lab.own_language import lex_own, _Parser
    toks = lex_own("Option<Option<Int>>")
    assert [t.text for t in toks if t.text] == ["Option", "<", "Option", "<", "Int", ">>"]
    assert _Parser(toks).type_text() == "Option<Option<Int>>"


def test_wasm_matches_native_on_all_edge_cases():
    from compiler_lab.wasm_backend import available_wasm_toolchain, build_own_program_wasm, run_wasm_cases
    tc = available_wasm_toolchain()
    if tc is None:
        pytest.skip("clang/node for wasm32 unavailable")
    with tempfile.TemporaryDirectory() as td:
        for op, a, b, want in CASES:
            out = Path(td) / f"t{abs(hash((op, a, b)))}.wasm"
            built = build_own_program_wasm({"t": SRC % op}, "t.main", out)
            if not built.get("ok"):
                pytest.skip(f"wasm toolchain cannot build here: {str(built)[:200]}")
            r = run_wasm_cases(out, [[a, b]])
            if want == "trap":
                assert not r["ok"], (op, a, b, r)
            else:
                assert r["ok"] and r["results"] == [want], (op, a, b, r)
