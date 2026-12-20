"""PCR2-05B reconstruction from the verified REV30 snapshot.

This does not assert byte identity with the original, inaccessible REV31.
"""

from compiler_lab.own_language_program import (
    available_program_compilers,
    compile_own_program,
    eval_ast_program,
    eval_semantic_program,
    eval_cfg_program,
    run_program_case,
)


def make(body):
    return compile_own_program({"app": "module app\nexport fn main()->Int {\n" + body + "\n}\n"}, "app.main")


def test_for_basic_four_levels_native():
    compilers = available_program_compilers(limit=1)
    assert compilers
    for data, expected in (("", 0), ("3", 3), ("3, 4, 5", 12)):
        report = make(f"xs:Vec<Int> = Vec({data})\nmut acc:Int = 0\nfor x in xs {{ acc = acc + x }}\nreturn acc")
        assert report.accepted, report.diagnostics
        assert eval_ast_program(report, {}) == expected
        assert eval_semantic_program(report, {}) == expected
        assert eval_cfg_program(report, {}) == expected
        result = run_program_case(report, {}, compilers[0])
        assert result["ok"] and result["executable"] == expected, result


def test_nested_for_and_reuse_after_exhaustion():
    cases = (
        ("xs:Vec<Int> = Vec(1,2)\nys:Vec<Int> = Vec(3,4)\nmut acc:Int = 0\nfor x in xs { for y in ys { acc = acc + x * y } }\nreturn acc", 21),
        ("xs:Vec<Int> = Vec(1,2)\nmut acc:Int = 0\nfor x in xs { for y in xs { acc = acc + x * y } }\nreturn acc", 9),
        ("mut xs:Vec<Int> = Vec(1,2)\nmut acc:Int = 0\nfor x in xs { acc = acc + x }\nxs.push(3)\nreturn acc + xs.len()", 6),
    )
    compilers = available_program_compilers(limit=2)
    assert compilers
    for body, expected in cases:
        report = make(body)
        assert report.accepted, (report.diagnostics, report.unsupported)
        assert eval_ast_program(report, {}) == expected
        assert eval_semantic_program(report, {}) == expected
        assert eval_cfg_program(report, {}) == expected
        for compiler in compilers:
            result = run_program_case(report, {}, compiler)
            assert result["ok"] and result["executable"] == expected, result


def test_for_rejects_unsafe_or_unsupported_forms():
    cases = (
        ("n:Int = 3\nfor x in n { x:Int = 1 }\nreturn 0", "FOR_REQUIRES_VEC"),
        ("mut xs:Vec<Int> = Vec(1,2)\nfor x in xs { xs.push(x) }\nreturn 0", "VEC_MUTATE_WHILE_BORROWED"),
        ("mut xs:Vec<Int> = Vec(1,2)\nfor x in xs { xs = Vec(3) }\nreturn 0", "VEC_MUTATE_WHILE_BORROWED"),
        ("xs:Vec<Int> = Vec(1,2)\nfor x in xs { return x }\nreturn 0", "FOR_EARLY_EXIT_UNSUPPORTED"),
        ("xs:Vec<Int> = Vec(1,2)\nfor x in xs { y:Int = x }\nreturn x", "UNRESOLVED_NAME"),
        ("mut xs:Vec<Int> = Vec(1,2)\nsl:MutSlice<Int> = xs.sliceMut(0,2)\nfor x in xs { }\nsl.release()\nreturn 0", "SLICE_BORROW_CONFLICT"),
    )
    for body, code in cases:
        report = make(body)
        assert not report.accepted, (body, report.diagnostics)
        assert code in {d.code for d in report.diagnostics}, (body, report.diagnostics)


def test_runtime_next_agrees_with_existing_iterator_law():
    from compiler_lab.dynamic_collections import DeterministicAllocator, VecValue
    from compiler_lab.iterator_semantics import ReadIterator
    from compiler_lab.own_language_program import _for_iter_start, _for_iter_next

    for n in range(6):
        owner = VecValue(DeterministicAllocator(256))
        for i in range(n):
            owner.push(i * 3 - 4)
        manual = ReadIterator.from_vec(owner)
        internal = _for_iter_start({"__vec__": True, "data": [i * 3 - 4 for i in range(n)]})
        for _ in range(n + 3):
            actual = _for_iter_next(internal)
            expected = manual.next()
            assert (actual["tag"] == 1, actual["payload"]) == (expected.is_some, expected.value)
        assert internal["state"] == "EXHAUSTED"
