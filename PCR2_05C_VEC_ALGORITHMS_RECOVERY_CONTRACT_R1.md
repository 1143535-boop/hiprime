# PCR2-05C — `Vec<Int>.sum()` / `.count()` (reconstruction contract R1)

**Provenance.** Implemented on `COMPILER_LAB_RECON_REV31_FROM_VERIFIED_REV30.zip` (2026-12-12). This is an independently developed reconstruction, **not** the historical REV32 byte stream.

## Finite accepted subset

- Methods: `namedLocalVec.sum()` and `namedLocalVec.count()`, exactly zero arguments.
- Receiver: a named function-local `Vec<Int>` binding, including mutable Vec values. No collection ownership crosses function boundaries.
- Expression placement: **the complete RHS** of a declaration, mutable assignment or `return`.
- Both results are `Int`; empty input returns zero. `sum()` adds elements in iteration order; `count()` adds one for every element.
- Operations are rewritten into `mut accumulator:Int = 0`, `for element in vec { accumulator = accumulator + ... }` and a normal use of `accumulator`. Generated names do not collide with original AST bindings.
- The compiler's existing `for` → `iter_start`/`iter_next` → `Option.some/none` → CFG `while`/`match` → C11 lowering is reused, including shared-borrow exclusivity and automatic release on exhaustion.
- The rewrite happens after syntax parsing and before semantic lowering. The `ProgramReport.modules` AST is the desugared AST consumed by `eval_ast_program`, not the original surface syntax tree.

## Explicit boundaries

- No general method call expressions (`sum()` nested inside arithmetic/arguments), no general collection element types, no generic iterator dispatch, no early return/throw/cancel within an active `for`, no break/continue syntax, no promised Wasm path.
- `sum()` on non-`Vec<Int>` local and calls with arguments are errors. An active mutable slice still blocks the read iterator.
- This tests arithmetic for bounded small values. It does not certify overflow behavior for arbitrary signed 64-bit sums.
- Existing module functions such as `import lib; lib.sum()` are not replaced if `lib` is not a local collection binding.

## Validation

- `tests/test_pcr2_05c_collection_algorithms_recovered.py` plus the unchanged PCR2-05A and reconstructed PCR2-05B tests.
- `examples/pcr2_05c_recovery_evidence_r1.json`: 9 accepted finite cases, all four execution levels, 18 native invocations on Clang and cc, 3 deliberately rejected cases, 0 mismatches.
- Source and API compatibility are not extended beyond this finite contract.

**Gate conclusion:** PCR2-05A (REV30), PCR2-05B (reconstructed), and PCR2-05C (reconstructed) collectively close the *finite* PCR2-05 gate. This does not claim that the historical REV32, REV39 or any later compiler code was recovered.
