"""Finite PCR2-05C reconstruction evidence; not the historical REV32."""

from compiler_lab.own_language_program import (
    available_program_compilers,
    compile_own_program,
    eval_ast_program,
    eval_cfg_program,
    eval_semantic_program,
    run_program_case,
)


def make(body: str):
    return compile_own_program({"app": "module app\nexport fn main()->Int {\n" + body + "\n}\n"}, "app.main")


def assert_four_levels(body: str, expected: int, compilers: list[str]) -> None:
    report = make(body)
    assert report.accepted, (report.diagnostics, report.unsupported)
    for evaluator in (eval_ast_program, eval_semantic_program, eval_cfg_program):
        assert evaluator(report, {}) == expected
    for compiler in compilers:
        result = run_program_case(report, {}, compiler)
        assert result["ok"] and result["executable"] == expected, result
    # The operation is only syntax sugar: no new CFG or C11 builtin.
    sem = report.semantic_functions["app.main"]["body"]
    assert any(node["op"] == "for" for node in sem)


def test_sum_count_return_empty_and_signed():
    compilers = available_program_compilers(limit=2)
    assert compilers
    for body, expected in (
        ("xs:Vec<Int> = Vec()\nreturn xs.sum()", 0),
        ("xs:Vec<Int> = Vec()\nreturn xs.count()", 0),
        ("xs:Vec<Int> = Vec(-3,4,9)\nreturn xs.sum()", 10),
        ("xs:Vec<Int> = Vec(-3,4,9)\nreturn xs.count()", 3),
    ):
        assert_four_levels(body, expected, compilers)


def test_collection_algorithms_declarations_assignments_and_after_mutation():
    compilers = available_program_compilers(limit=1)
    assert compilers
    assert_four_levels(
        "mut xs:Vec<Int> = Vec(2, 4)\n"
        "mut total:Int = xs.sum()\n"
        "xs.push(6)\n"
        "total = xs.sum()\n"
        "size:Int = xs.count()\n"
        "return total + size", 15, compilers,
    )


def test_nested_algorithms_with_same_owner_and_no_name_collision():
    compilers = available_program_compilers(limit=1)
    assert compilers
    assert_four_levels(
        "xs:Vec<Int> = Vec(2,3)\n"
        "__pcr2_05c_acc_1:Int = 99\n"
        "mut product:Int = 0\n"
        "for x in xs { y:Int = xs.sum(); product = product + y + x }\n"
        "return product + __pcr2_05c_acc_1", 114, compilers,
    )


def test_negative_cases_keep_borrow_and_type_safety():
    cases = (
        ("n:Int = 5\nreturn n.sum()", "COLLECTION_ALGORITHM_REQUIRES_VEC"),
        ("xs:Vec<Int> = Vec(1)\nreturn xs.count(2)", "METHOD_ARITY"),
        ("mut xs:Vec<Int> = Vec(1,2)\nsl:MutSlice<Int> = xs.sliceMut(0,2)\nreturn xs.sum()", "SLICE_BORROW_CONFLICT"),
    )
    for body, code in cases:
        report = make(body)
        assert not report.accepted, (body, report.diagnostics)
        assert code in {d.code for d in report.diagnostics}, (body, report.diagnostics)


def test_module_named_sum_is_not_rewritten():
    sources = {
        "lib": "module lib\nexport fn sum()->Int {\nreturn 7\n}\n",
        "app": "module app\nimport lib\nexport fn main()->Int {\nreturn lib.sum()\n}\n",
    }
    report = compile_own_program(sources, "app.main")
    assert report.accepted, (report.diagnostics, report.unsupported)
    assert eval_cfg_program(report, {}) == 7
